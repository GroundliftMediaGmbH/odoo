"""Gross entry for opted-in events. The native price remains the whole
customer price before tax, including the fee. No product or order is repriced.
"""
import math
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.addons.gl_event_ticket_revenue_sync.models.deal_math import vvk_fee


class EventTicket(models.Model):
    _inherit = 'event.event.ticket'

    gl_deal_gross_price = fields.Monetary(
        string='Brutto Preis', currency_field='currency_id', compute='_gl_deal_compute_prices',
        inverse='_gl_deal_inverse_gross',
        help='Kunden-Endpreis einschließlich USt. und ggf. VVK-Gebühr. '
             'Der technische Odoo-Ticketpreis enthält weiterhin den gesamten Kundenpreis ohne USt.',
    )
    gl_deal_net_price = fields.Monetary(
        string='Netto Preis', currency_field='currency_id', compute='_gl_deal_compute_prices',
        help='Ticketpreis ohne USt. und VVK-Gebühr. Der technische Odoo-Verkaufspreis enthält die Gebühr weiterhin.',
    )
    gl_deal_vvk_fee = fields.Monetary(
        string='VVK Gebühr', currency_field='currency_id', compute='_gl_deal_compute_prices',
        help='Vorverkaufsgebühr im Brutto-Endpreis. Bei Abendkasse und Freikarten 0.',
    )

    def _gl_deal_ticket_currency(self):
        self.ensure_one()
        company = self.event_id.company_id or self.env.company
        return self.currency_id or company.currency_id

    def _gl_deal_tax_excluded(self, gross):
        self.ensure_one()
        company = self.event_id.company_id or self.env.company
        taxes = self.product_id.taxes_id._filter_taxes_by_company(company)
        if not taxes or not gross:
            return gross
        result = taxes.with_company(company)._get_tax_details(
            gross, 1.0, precision_rounding=self._gl_deal_ticket_currency().rounding,
            rounding_method='round_globally', product=self.product_id,
            special_mode='total_included',
        )
        # Odoo's native ticket price is already tax-exclusive in GL's catalogue.
        return result['total_excluded']

    def _gl_deal_fee_amount(self, gross):
        self.ensure_one()
        if not gross or self._gl_deal_is_ak():
            return 0.0
        company = self.event_id.company_id or self.env.company
        currency = self._gl_deal_ticket_currency()
        eur = self.env.ref('base.EUR')
        date = fields.Date.context_today(self)
        unit_eur = currency._convert(gross, eur, company, date)
        return eur._convert(vvk_fee(unit_eur), currency, company, date)

    @api.depends('price', 'product_id', 'product_id.name', 'product_id.taxes_id',
                 'product_id.taxes_id.amount', 'product_id.taxes_id.price_include',
                 'name', 'gl_deal_sale_channel', 'event_id.company_id')
    def _gl_deal_compute_prices(self):
        for ticket in self:
            gross = ticket._gl_tax_included_amount_precise(ticket.price) if ticket.product_id and ticket.price else 0.0
            ticket.gl_deal_gross_price = gross
            fee = ticket._gl_deal_fee_amount(gross)
            ticket.gl_deal_net_price = ticket._gl_deal_tax_excluded(gross - fee) if ticket.product_id else 0.0
            ticket.gl_deal_vvk_fee = fee

    def _gl_deal_apply_gross(self, gross):
        self.ensure_one()
        if not math.isfinite(gross) or gross < 0:
            raise ValidationError(_('Der Brutto-Ticketpreis muss eine endliche, nicht negative Zahl sein.'))
        if self.gl_is_guestlist_summary_ticket or not self.product_id:
            if gross:
                raise ValidationError(_('Bitte zuerst ein verkaufbares Ticketprodukt auswählen.'))
            return
        company = self.event_id.company_id or self.env.company
        taxes = self.product_id.taxes_id._filter_taxes_by_company(company)
        # GL's existing sale/POS implementation expects tax-exclusive ticket
        # prices; price-included taxes require a different native price basis.
        # Keep the correct native basis for all-included taxes, reject an
        # ambiguous mixture rather than silently sell at a wrong price.
        included = taxes.filtered('price_include')
        if included and included != taxes:
            raise ValidationError(_('Bruttoeingabe bei gemischten Inklusiv-/Exklusivsteuern bitte zuerst in Staging prüfen.'))
        self.price = gross if included else self._gl_deal_tax_excluded(gross)

    def _gl_deal_inverse_gross(self):
        for ticket in self:
            if ticket.event_id.gl_calc_deal_enabled:
                ticket._gl_deal_apply_gross(ticket.gl_deal_gross_price)

    @api.onchange('gl_deal_gross_price')
    def _gl_deal_onchange_gross(self):
        for ticket in self:
            if ticket.event_id.gl_calc_deal_enabled or not ticket.event_id.id:
                gross = ticket.gl_deal_gross_price
                ticket._gl_deal_apply_gross(gross)
                fee = ticket._gl_deal_fee_amount(gross)
                ticket.gl_deal_net_price = ticket._gl_deal_tax_excluded(gross - fee) if ticket.product_id else 0.0
                ticket.gl_deal_vvk_fee = fee

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get('gl_guestlist_sync') and {'gl_deal_sale_channel', 'name', 'product_id'} & vals.keys():
            events = self.filtered(lambda t: not t.gl_is_guestlist_summary_ticket).mapped('event_id').filtered('gl_calc_deal_enabled')
            if events:
                events._gl_sync_sale_price_total_to_studio_field()
        return result
