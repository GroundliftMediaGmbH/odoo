# -*- coding: utf-8 -*-
import math
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class EventDealTicketShare(models.Model):
    _name = 'gl.event.deal.ticket.share'
    _description = 'Individuelle Gagenbasis je Veranstaltungsticket'
    _rec_name = 'ticket_id'
    _order = 'id'

    event_id = fields.Many2one('event.event', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', related='event_id.company_id', store=True, index=True)
    currency_id = fields.Many2one('res.currency', related='event_id.currency_id', readonly=True)
    ticket_id = fields.Many2one('event.event.ticket', string='Ticketkategorie', required=True,
                                index=True, ondelete='cascade',
                                domain="[('event_id', '=', event_id), ('gl_is_guestlist_summary_ticket', '=', False)]")
    gross_amount = fields.Monetary(string='Gagenbasis je Ticket (brutto)', required=True,
                                   currency_field='currency_id', default=0,
                                   help='Fester Bruttobetrag ohne VVK-Gebühr, auf den der Doordeal angewendet wird. '
                                        '0 € schließt bezahlte Tickets dieser Kategorie von der variablen Gage aus.')

    _unique_event_ticket = models.Constraint(
        'UNIQUE(event_id, ticket_id)',
        'Für diese Ticketkategorie ist bereits eine individuelle Gagenbasis hinterlegt.',
    )

    @api.constrains('event_id', 'ticket_id', 'gross_amount')
    def _check_ticket_share(self):
        for line in self:
            line.event_id.check_access('write')
            line.ticket_id.check_access('read')
            if line.ticket_id.event_id != line.event_id:
                raise ValidationError(_('Das Ticket muss zu dieser Veranstaltung gehören.'))
            if line.ticket_id.gl_is_guestlist_summary_ticket:
                raise ValidationError(_('Gästelisten-Sammeltickets können nicht ausgewählt werden.'))
            if not math.isfinite(line.gross_amount) or line.gross_amount < 0:
                raise ValidationError(_('Die Gagenbasis muss eine endliche, nicht negative Zahl sein.'))

    @api.model
    def _refresh_deal_events(self, events):
        # Parent one2many edits are recalculated once after all commands finish.
        if self.env.context.get('gl_deal_rules_parent_write'):
            return
        for event in events.sudo().exists().filtered('gl_calc_deal_enabled'):
            event.with_context(gl_calc_defer=True)._gl_sync_sale_price_total_to_studio_field()
            event._gl_calc_recalculate(refresh=False)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._refresh_deal_events(records.mapped('event_id'))
        return records

    def write(self, vals):
        old = self.mapped('event_id')
        old.check_access('write')
        result = super().write(vals)
        self._refresh_deal_events(old | self.mapped('event_id'))
        return result

    def unlink(self):
        events = self.mapped('event_id')
        events.check_access('write')
        result = super().unlink()
        self._refresh_deal_events(events)
        return result
