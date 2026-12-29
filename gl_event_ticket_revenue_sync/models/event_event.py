# -*- coding: utf-8 -*-
from odoo import fields, models
from .deal_math import line_fee, allocation_adjustment

PAID = ('paid', 'done', 'invoiced')

class EventEvent(models.Model):
    _inherit = 'event.event'

    gl_ticket_gross_source = fields.Float(copy=False, readonly=True)
    gl_ticket_net_source = fields.Float(copy=False, readonly=True)
    gl_ticket_source_known = fields.Boolean(copy=False, readonly=True)
    gl_ticket_vvk_gross_source = fields.Float(copy=False, readonly=True, groups='base.group_user')
    gl_ticket_ak_gross_source = fields.Float(copy=False, readonly=True, groups='base.group_user')
    gl_ticket_vvk_fee_source = fields.Float(copy=False, readonly=True, groups='base.group_user')
    gl_ticket_deal_adjustment_source = fields.Float(copy=False, readonly=True, groups='base.group_user',
        help='Differenz zwischen regulärer Gagenbasis und individueller Gagenbasis (brutto, ohne VVK).')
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
        # The calculation module owns the opt-in. The revenue module also works standalone.
        split = bool(getattr(event, 'gl_calc_deal_enabled', False))
        vvk = ak = fees = adjustment = 0.0
        # The calculation addon owns the optional rules; revenue sync remains
        # usable on its own. Invalid/moved ticket references cannot leak into
        # another event. Explicit zero is a valid contractual amount.
        allocations = {
            rule.ticket_id.id: rule.gross_amount
            for rule in getattr(event, 'gl_calc_deal_ticket_share_ids', ())
            if rule.ticket_id.event_id == event
            and not getattr(rule.ticket_id, 'gl_is_guestlist_summary_ticket', False)
        } if split else {}
        eur = self.env.ref('base.EUR') if split else None
        for line in sale:
            amount = event._gl_ticket_currency(line.price_total, line.currency_id, line.order_id.date_order)
            gross += amount
            if split:
                fee = 0.0
                if line.event_ticket_id and line.event_ticket_id._gl_deal_is_ak():
                    ak += amount
                else:
                    vvk += amount
                    # Tariff refers to actual gross per ticket in EUR. Convert the
                    # fee at the same historical date as the related proceeds.
                    date = fields.Date.to_date(line.order_id.date_order) or fields.Date.today()
                    amount_eur = line.currency_id._convert(line.price_total, eur, company, date, round=False)
                    fee_eur = line_fee(amount_eur, line.product_uom_qty)
                    fee = event._gl_ticket_currency(fee_eur, eur, date)
                    fees += fee
                adjustment += allocation_adjustment(amount, line.product_uom_qty, fee,
                    allocations.get(line.event_ticket_id.id) if line.event_ticket_id else None)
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
            amount = event._gl_ticket_currency(line.price_subtotal_incl, line.currency_id, line.order_id.date_order)
            gross += amount
            if split:
                ak += amount
                adjustment += allocation_adjustment(amount, line.qty, 0.0, allocations.get(ticket.id))
            net += event._gl_ticket_currency(line.price_subtotal, line.currency_id, line.order_id.date_order)
            count += 1
        currency = event.currency_id or company.currency_id
        result = {'gl_ticket_gross_source': currency.round(gross), 'gl_ticket_net_source': currency.round(net), 'gl_ticket_source_known': True,
                'gl_ticket_source_note': f'{len(sale)} bestätigte Verkaufspositionen + {count} eigenständige POS-Positionen (inkl. Erstattungen); {linked} bereits im Verkauf erfasste Positionen ausgeschlossen; {ambiguous} nicht eindeutig verknüpfte POS-Positionen zur Vermeidung von Doppelzählung ausgeschlossen. Keine unbezahlten Gästelistenreservierungen.'}

        if split:
            # Currency rounding can differ by one cent after conversions. Allocate
            # that residual to the last nonzero channel so both displays agree.
            vvk_rounded = currency.round(vvk)
            ak_rounded = currency.round(ak)
            if ak:
                ak_rounded = currency.round(result['gl_ticket_gross_source'] - vvk_rounded)
            else:
                vvk_rounded = result['gl_ticket_gross_source']
            # Reconcile the rounded contractual basis independently from
            # financial revenue if rules are present (FX/cent residuals).
            rounded_fees = currency.round(fees)
            adjusted = currency.round(currency.round(gross - fees + adjustment) -
                                       (vvk_rounded + ak_rounded - rounded_fees)) if allocations else 0.0
            result.update(gl_ticket_vvk_gross_source=vvk_rounded,
                          gl_ticket_ak_gross_source=ak_rounded,
                          gl_ticket_vvk_fee_source=rounded_fees,
                          gl_ticket_deal_adjustment_source=adjusted)
        return result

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
