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
        present = registrations.get('done', 0)
        missing = registrations.get('open', 0)
        for line in self.guestlist_line_ids.filtered('active'):
            if line.checked_in:
                # Presence is the union of reception check-in and ticket check-in.
                present += line.quantity_int - line.gl_linked_done_qty
                missing -= line.gl_linked_open_qty
            elif not line.is_waitlist:
                missing += line.gl_remaining_qty
        return {'present': present, 'missing': missing}
