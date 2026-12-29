import logging
from odoo import api, models

_logger=logging.getLogger(__name__)

class HrAttendance(models.Model):
    _inherit='hr.attendance'

    def _gl_service_attendance_targets(self):
        ShiftLine=self.env['gl.service.shift.line'].sudo()
        shifts=self.env['gl.service.shift'].sudo().browse()
        for attendance in self.sudo():
            if not attendance.employee_id or not attendance.check_in:
                continue
            lines=ShiftLine.search([('employee_id','=',attendance.employee_id.id),('role','=','desired'),('state','=','accepted'),('shift_id.active','=',True)])
            for line in lines:
                start=line.planned_start_datetime or line.shift_id.start_datetime
                end=line.planned_end_datetime or line.shift_id.end_datetime
                if start and end and attendance.check_in<end and (attendance.check_out>start if attendance.check_out else attendance.check_in>=start):
                    shifts|=line.shift_id
        return shifts._gl_service_staff_cost_target_events()

    def _gl_service_refresh_attendance_events(self,events):
        try:
            with self.env.cr.savepoint():
                self.env['gl.service.shift'].sudo()._gl_write_service_staff_event_costs(events)
        except Exception:
            _logger.exception('Servicekosten nach Anwesenheit nicht aktualisiert; Cron wiederholt.')

    @api.model_create_multi
    def create(self,vals_list):
        records=super().create(vals_list)
        if any(v.get('check_out') for v in vals_list):
            records._gl_service_refresh_attendance_events(records._gl_service_attendance_targets())
        return records

    def write(self,vals):
        watched={'check_in','check_out','employee_id'}&set(vals)
        old=self._gl_service_attendance_targets() if watched else self.env['event.event'].browse()
        result=super().write(vals)
        if watched:
            self._gl_service_refresh_attendance_events(old|self._gl_service_attendance_targets())
        return result

    def unlink(self):
        old=self._gl_service_attendance_targets()
        result=super().unlink()
        self._gl_service_refresh_attendance_events(old)
        return result
