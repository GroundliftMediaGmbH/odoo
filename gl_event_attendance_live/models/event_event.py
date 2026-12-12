from odoo import models


class EventEvent(models.Model):
    _inherit = 'event.event'

    def gl_live_attendance_counts(self):
        """Return current counts for one event, using the caller's access rights."""
        self.ensure_one()
        self.check_access('read')
        registration_rows = self.env['event.registration']._read_group(
            [
                ('event_id', '=', self.id),
                ('active', '=', True),
                ('state', 'in', ['open', 'done']),
            ], ['state'], ['__count'],
        )
        registrations = dict(registration_rows)
        # The guestlist addon has separate line records; its synthetic ticket
        # has no generated registrations. Count actual registration records,
        # never the computed seats_taken of the synthetic ticket.
        guest_rows = self.env['gl.event.guestlist.line']._read_group(
            [('event_id', '=', self.id), ('active', '=', True)],
            ['checked_in', 'is_waitlist'], ['quantity_int:sum'],
        )
        present = registrations.get('done', 0)
        missing = registrations.get('open', 0)
        for checked_in, is_waitlist, quantity in guest_rows:
            if checked_in:
                # A checked-in waiting-list guest is physically present.
                present += quantity or 0
            elif not is_waitlist:
                missing += quantity or 0
        return {'present': present, 'missing': missing}
