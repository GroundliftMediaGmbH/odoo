# -*- coding: utf-8 -*-
from odoo import fields, models

PAID = ('paid', 'done', 'invoiced')

class EventEvent(models.Model):
    _inherit = 'event.event'

    gl_ticket_gross_source = fields.Float(copy=False, readonly=True)
    gl_ticket_net_source = fields.Float(copy=False, readonly=True)
    gl_ticket_source_known = fields.Boolean(copy=False, readonly=True)
    gl_ticket_source_note = fields.Text(copy=False, readonly=True)

    def _gl_ticket_currency(self, amount, currency, date):
        self.ensure_one()
        company = self.company_id or self.env.company
        return currency._convert(amount, self.currency_id or company.currency_id, company, fields.Date.to_date(date) or fields.Date.today(), round=False)

    def _gl_ticket_values(self):
        self.ensure_one()
        event = self.sudo()
        company = event.company_id or self.env.company
        sale = self.env['sale.order.line'].sudo().search([('event_id', '=', event.id), ('state', '=', 'sale'), ('company_id', '=', company.id)])
        gross = net = 0.0
        for line in sale:
            gross += event._gl_ticket_currency(line.price_total, line.currency_id, line.order_id.date_order)
            net += event._gl_ticket_currency(line.price_subtotal, line.currency_id, line.order_id.date_order)
        Pos = self.env['pos.order.line'].sudo()
        pos = Pos.search([('order_id.state', 'in', PAID), ('order_id.company_id', '=', company.id), '|', ('event_ticket_id.event_id', '=', event.id), ('refunded_orderline_id.event_ticket_id.event_id', '=', event.id)])
        count = linked = ambiguous = 0
        for line in pos:
            origin = line.refunded_orderline_id or line
            ticket = line.event_ticket_id or origin.event_ticket_id
            if ticket.event_id != event:
                continue
            sale_line = line.sale_order_line_id or origin.sale_order_line_id
            if sale_line and sale_line.id in sale.ids:
                linked += 1
                continue
            order = line.sale_order_origin_id or origin.sale_order_origin_id
            if order and order.state == 'sale' and any(s.order_id == order and s.event_ticket_id == ticket for s in sale):
                ambiguous += 1
                continue
            gross += event._gl_ticket_currency(line.price_subtotal_incl, line.currency_id, line.order_id.date_order)
            net += event._gl_ticket_currency(line.price_subtotal, line.currency_id, line.order_id.date_order)
            count += 1
        currency = event.currency_id or company.currency_id
        return {'gl_ticket_gross_source': currency.round(gross), 'gl_ticket_net_source': currency.round(net), 'gl_ticket_source_known': True,
                'gl_ticket_source_note': f'{len(sale)} bestätigte Verkaufspositionen + {count} eigenständige POS-Positionen (inkl. Erstattungen); {linked} bereits im Verkauf erfasste Positionen ausgeschlossen; {ambiguous} nicht eindeutig verknüpfte POS-Positionen zur Vermeidung von Doppelzählung ausgeschlossen. Keine unbezahlten Gästelistenreservierungen.'}

    def _gl_compute_sale_price_total_direct(self):
        return {event.id: event._gl_ticket_values()['gl_ticket_gross_source'] for event in self.sudo()}

    def _gl_sync_sale_price_total_to_studio_field(self):
        for event in self.sudo():
            vals = event._gl_ticket_values()
            changed = {k: v for k, v in vals.items() if event[k] != v}
            if changed:
                event.with_context(gl_event_revenue_sync=True).write(changed)
        return True

    def _cron_gl_sync_sale_price_total_to_studio_field(self):
        # Full reconciliation remains available; main calculation cron refreshes recent events too.
        self.sudo().search([])._gl_sync_sale_price_total_to_studio_field()
