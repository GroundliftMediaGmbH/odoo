# -*- coding: utf-8 -*-
from odoo import models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def action_pos_order_paid(self):
        # Only perform the check-in after Odoo has validated the payment.
        result = super().action_pos_order_paid()
        orders = self.filtered(lambda order: (
            order.state in ('paid', 'done', 'invoiced')
            and order.config_id.gl_anonymous_event_tickets
        ))
        lines = orders.mapped('lines').filtered(lambda line: (
            line.event_ticket_id and line.qty > 0 and not line.refunded_orderline_id
        ))
        registrations = lines.mapped('event_registration_ids').filtered(lambda reg: (
            reg.active and reg.state == 'open'
        ))
        if registrations:
            registrations.action_set_done()
        return result
