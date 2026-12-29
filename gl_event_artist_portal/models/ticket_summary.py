# -*- coding: utf-8 -*-
import secrets

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class EventEvent(models.Model):
    _inherit = 'event.event'

    artist_portal_ticket_summary_ids = fields.One2many(
        'gl.artist.portal.ticket.summary', 'event_id',
        string='Ticket-Summenlinks', copy=False,
    )


class ArtistPortalTicketSummary(models.Model):
    _name = 'gl.artist.portal.ticket.summary'
    _description = 'Künstlerportal: Ticket-Summenlink'
    _order = 'id desc'

    event_id = fields.Many2one(
        'event.event', string='Zugehörige Veranstaltung',
        required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company', related='event_id.company_id',
        store=True, readonly=True, index=True,
    )
    name = fields.Char(
        string='Bezeichnung (öffentlich)', required=True,
        default=lambda self: _('Ticket-Summe'),
        help='Diese Bezeichnung erscheint zusammen mit der Gesamtzahl auf der freigegebenen Seite.',
    )
    enabled = fields.Boolean(string='Link aktiv', default=True, copy=False)
    access_token = fields.Char(
        required=True, readonly=True, copy=False,
        default=lambda self: secrets.token_urlsafe(32),
    )
    line_ids = fields.One2many(
        'gl.artist.portal.ticket.summary.line', 'summary_id',
        string='Ausgewählte Tickets',
    )
    ticket_total = fields.Integer(
        string='Summe verkauft', compute='_compute_ticket_total',
    )
    public_url = fields.Char(
        string='Freigabelink', compute='_compute_public_url',
    )

    def _selected_tickets(self):
        """Return distinct real tickets, even if a ticket was later reassigned."""
        self.ensure_one()
        return self.line_ids.filtered(
            lambda line: line.ticket_id
            and not line.ticket_id.gl_is_guestlist_summary_ticket
            and line.ticket_id.event_id == line.event_id
            and (not line.event_id.company_id
                 or line.event_id.company_id == self.company_id)
        ).mapped('ticket_id')

    @api.depends(
        'line_ids.ticket_id', 'line_ids.ticket_id.seats_taken',
        'line_ids.ticket_id.gl_is_guestlist_summary_ticket',
        'line_ids.ticket_id.event_id', 'line_ids.event_id',
        'line_ids.event_id.company_id', 'company_id',
    )
    def _compute_ticket_total(self):
        for summary in self:
            # Same source as the existing Artist Portal's "Verkauft" column.
            # Do not add guest-list reservations or synthetic summary tickets.
            summary.ticket_total = sum(
                ticket.seats_taken or 0 for ticket in summary._selected_tickets()
            )

    @api.depends(
        'enabled', 'access_token', 'event_id', 'company_id',
        'line_ids.ticket_id', 'line_ids.ticket_id.gl_is_guestlist_summary_ticket',
        'line_ids.ticket_id.event_id', 'line_ids.event_id',
        'line_ids.event_id.company_id',
    )
    def _compute_public_url(self):
        for summary in self:
            if (summary.id and summary.enabled and summary.access_token
                    and summary._selected_tickets()):
                summary.public_url = '%s/event/artist-ticket-summary/%s/%s' % (
                    summary.event_id.get_base_url().rstrip('/'),
                    summary.id,
                    summary.access_token,
                )
            else:
                summary.public_url = False

    def action_regenerate_access_token(self):
        for summary in self:
            summary.write({'access_token': secrets.token_urlsafe(32)})
        return True

    @api.constrains('event_id')
    def _check_summary_event(self):
        for summary in self:
            summary.event_id.check_access('read')
            summary.line_ids._check_ticket_selection()


class ArtistPortalTicketSummaryLine(models.Model):
    _name = 'gl.artist.portal.ticket.summary.line'
    _description = 'Künstlerportal: ausgewähltes Ticket für Summenlink'
    _order = 'id'

    summary_id = fields.Many2one(
        'gl.artist.portal.ticket.summary', required=True,
        index=True, ondelete='cascade',
    )
    event_id = fields.Many2one(
        'event.event', string='Veranstaltung', required=True,
        ondelete='cascade', index=True,
    )
    ticket_id = fields.Many2one(
        'event.event.ticket', string='Ticketkategorie', required=True,
        ondelete='cascade', index=True,
    )
    seats_taken = fields.Integer(
        string='Verkauft', related='ticket_id.seats_taken', readonly=True,
    )

    _unique_summary_ticket = models.Constraint(
        'UNIQUE(summary_id, ticket_id)',
        'Diese Ticketkategorie ist in diesem Summenlink bereits ausgewählt.',
    )

    @api.onchange('event_id')
    def _onchange_event_id(self):
        if self.ticket_id and self.ticket_id.event_id != self.event_id:
            self.ticket_id = False

    @api.constrains('summary_id', 'event_id', 'ticket_id')
    def _check_ticket_selection(self):
        for line in self:
            line.event_id.check_access('read')
            line.ticket_id.check_access('read')
            if line.ticket_id.event_id != line.event_id:
                raise ValidationError(_('Das Ticket gehört nicht zur ausgewählten Veranstaltung.'))
            if line.ticket_id.gl_is_guestlist_summary_ticket:
                raise ValidationError(_('Gästelisten-Sammeltickets können nicht ausgewählt werden.'))
            if (line.event_id.company_id
                    and line.event_id.company_id != line.summary_id.company_id):
                raise ValidationError(_('Bitte wähle Tickets derselben Firma aus.'))
