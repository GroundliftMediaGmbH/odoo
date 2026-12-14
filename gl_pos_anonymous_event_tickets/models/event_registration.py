# -*- coding: utf-8 -*-
from odoo import api, models


class EventRegistration(models.Model):
    _inherit = 'event.registration'

    @api.depends('pos_order_id.state', 'pos_order_id.currency_id', 'pos_order_id.amount_total')
    def _compute_registration_status(self):
        # pos_event recomputes the registration status when an order changes
        # from paid to done/invoiced. Preserve existing check-ins/cancellations
        # on box-office tickets, but allow cancellation of the order itself.
        box_office = self.filtered(lambda reg: (
            reg.pos_order_id
            and reg.pos_order_id.config_id.gl_anonymous_event_tickets
            and reg.pos_order_id.state in ('paid', 'done', 'invoiced')
        ))
        attended = box_office.filtered(lambda reg: reg.state == 'done')
        cancelled = box_office.filtered(lambda reg: reg.state == 'cancel')
        super()._compute_registration_status()
        for reg in attended:
            reg.state = 'done'
        for reg in cancelled:
            reg.state = 'cancel'
