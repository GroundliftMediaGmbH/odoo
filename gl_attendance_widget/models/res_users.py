from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from datetime import timezone
from .week_ranges import week_ranges


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def _gl_widget_employee(self):
        user = self.env.user
        if not user.has_group('base.group_user'):
            raise AccessError(_('An internal user account is required.'))
        # Never accept an employee ID from the caller. Use the user's default
        # company, not a caller-provided allowed_company_ids context.
        company = user.company_id
        employee = self.env['hr.employee'].sudo().with_context(
            {}, allowed_company_ids=[company.id]
        ).search([('user_id', '=', user.id), ('company_id', '=', company.id),
                  ('active', '=', True)], limit=2)
        if len(employee) != 1:
            raise UserError(_('Exactly one active employee must be linked to your user in your default company.'))
        if not company.sudo().attendance_from_systray:
            raise AccessError(_('Personal check-in/out is disabled for this company.'))
        return employee

    @api.model
    def _gl_widget_weeks(self, employee, now):
        ranges = week_ranges(now)
        Attendance = self.env['hr.attendance'].sudo().with_context(
            {}, allowed_company_ids=[employee.company_id.id]
        )
        records = Attendance.search([
            ('employee_id', '=', employee.id),
            ('check_in', '<', now),
            '|', ('check_out', '=', False), ('check_out', '>', ranges[-1][1]),
        ])
        totals = [0.0] * len(ranges)
        for attendance in records:
            start = attendance.check_in
            end = min(attendance.check_out or now, now)
            if end <= start:
                continue
            # A virtual record lets Odoo's native hours calculation handle an
            # open attendance up to now without writing a checkout to the DB.
            calculation = attendance if attendance.check_out else Attendance.new({
                'employee_id': employee.id, 'check_in': start, 'check_out': end,
            })
            for i, (_, lower, upper) in enumerate(ranges):
                left, right = max(start, lower), min(end, upper)
                if right <= left:
                    continue
                if attendance.check_out and left == start and right == attendance.check_out:
                    totals[i] += attendance.worked_hours
                else:
                    totals[i] += calculation._get_worked_hours_in_range(left, right)
        return [{
            'start': day.isoformat(),
            'worked_seconds': max(0, int(round(hours * 3600))),
        } for (day, _, _), hours in zip(ranges, totals)]

    @api.model
    def _gl_widget_snapshot(self, employee):
        last = employee.last_attendance_id
        now = fields.Datetime.now()
        checked_in = employee.attendance_state == 'checked_in'
        def epoch(dt):
            return int(dt.replace(tzinfo=timezone.utc).timestamp() * 1000) if dt else 0
        return {
            'employee': employee.name,
            'checked_in': checked_in,
            'attendance_id': last.id or 0,
            'check_in_ms': epoch(last.check_in),
            'check_out_ms': epoch(last.check_out),
            'server_ms': epoch(now),
            'weeks': self._gl_widget_weeks(employee, now),
        }

    @api.model
    def gl_widget_status(self):
        return self._gl_widget_snapshot(self._gl_widget_employee())

    @api.model
    def gl_widget_set_attendance(self, desired, expected_id, expected_in):
        if type(desired) is not bool or type(expected_in) is not bool or type(expected_id) is not int or expected_id < 0:
            raise UserError(_('Invalid attendance request.'))
        employee = self._gl_widget_employee()
        # Serialize requests from widgets for this employee. Updating the same
        # row forces a conflicting repeatable-read transaction to retry rather
        # than allowing two widget requests to act on the same stale snapshot.
        self.env.cr.execute('UPDATE hr_employee SET id = id WHERE id = %s', (employee.id,))
        employee.invalidate_recordset(['last_attendance_id', 'attendance_state'])
        snap = self._gl_widget_snapshot(employee)
        if snap['attendance_id'] != expected_id or snap['checked_in'] != expected_in:
            return dict(snap, conflict=True)
        if snap['checked_in'] != desired:
            # Native Odoo business logic; no caller-supplied time or location.
            employee._attendance_action_change({'mode': 'systray'})
        employee.invalidate_recordset(['last_attendance_id', 'attendance_state'])
        return dict(self._gl_widget_snapshot(employee), conflict=False)
