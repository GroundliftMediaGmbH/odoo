# -*- coding: utf-8 -*-
import uuid

import pytz
from urllib.parse import quote

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


QUANTITY_SELECTION = [(str(i), str(i)) for i in range(1, 21)]
ORDERED_BY_SELECTION = [
    ('email', 'E-Mail'),
    ('phone', 'Telefon'),
    ('personal', 'Persönlich'),
]

SOLD_OUT_SUFFIX = ' (Ausverkauft)'


class EventEvent(models.Model):
    _inherit = 'event.event'

    guestlist_line_ids = fields.One2many(
        'gl.event.guestlist.line',
        'event_id',
        string='Gästeliste',
        copy=False,
    )
    guestlist_price_option_ids = fields.One2many(
        'gl.event.guestlist.price.option',
        'event_id',
        string='Gästelisten-Preisoptionen',
        copy=False,
    )
    guestlist_access_token = fields.Char(
        string='Gästelisten-Zugriffstoken',
        default=lambda self: uuid.uuid4().hex,
        copy=False,
        readonly=True,
    )
    guestlist_public_url = fields.Char(
        string='Gästelisten-Link',
        compute='_compute_guestlist_public_url',
        readonly=True,
    )
    guestlist_qr_html = fields.Html(
        string='QR-Code',
        compute='_compute_guestlist_qr_html',
        sanitize=False,
        readonly=True,
    )
    guestlist_total_qty = fields.Integer(
        string='Personen auf Gästeliste',
        compute='_compute_guestlist_stats',
        readonly=True,
    )
    guestlist_reserved_qty = fields.Integer(
        string='Noch nicht in Tickets übernommene Gästelistenplätze',
        compute='_compute_guestlist_stats',
        readonly=True,
    )
    guestlist_waitlist_qty = fields.Integer(
        string='Warteliste',
        compute='_compute_guestlist_stats',
        readonly=True,
    )
    guestlist_checked_in_qty = fields.Integer(
        string='Eingecheckt',
        compute='_compute_guestlist_stats',
        readonly=True,
    )
    guestlist_remaining_qty = fields.Integer(
        string='Verfügbar nach Gästeliste',
        compute='_compute_guestlist_stats',
        readonly=True,
    )
    guestlist_capacity_info = fields.Char(
        string='Kapazitätsstatus',
        compute='_compute_guestlist_stats',
        readonly=True,
    )
    guestlist_sold_out_with_guestlist = fields.Boolean(
        string='Ausverkauft inkl. Gästeliste',
        compute='_compute_guestlist_stats',
        readonly=True,
    )

    guestlist_attendee_display = fields.Char(
        string='Teilnehmer',
        compute='_compute_guestlist_attendee_display',
        compute_sudo=True,
        readonly=True,
        help='Reguläre Registrierungen und noch nicht in Tickets übernommene kostenpflichtige Gästelistenplätze + Gratisplätze (ohne Warteliste).',
    )

    @api.depends(
        'seats_taken',
        'guestlist_line_ids.quantity_int',
        'guestlist_line_ids.gl_remaining_qty',
        'guestlist_line_ids.active',
        'guestlist_line_ids.is_waitlist',
        'guestlist_line_ids.price_option_id',
        'guestlist_line_ids.price_option_id.is_free',
    )
    def _compute_guestlist_attendee_display(self):
        for event in self:
            # Odoo's event-level seats_taken counts active, confirmed and
            # checked-in registrations, not the technical guestlist ticket.
            # Add only guest places not already represented by a registration.
            lines = event._guestlist_counted_lines()
            free_qty = sum(lines.filtered(lambda line: line.price_option_id.is_free).mapped('quantity_int'))
            paid_qty = event.seats_taken + event._get_guestlist_counted_qty() - free_qty
            event.guestlist_attendee_display = _(
                '%(paid)s + %(free)s = %(total)s Teilnehmer',
                paid=paid_qty,
                free=free_qty,
                total=paid_qty + free_qty,
            )

    @api.depends('guestlist_access_token')
    def _compute_guestlist_public_url(self):
        for event in self:
            if event.id and event.guestlist_access_token:
                event.guestlist_public_url = '%s/event/guestlist/%s/%s' % (
                    event.get_base_url().rstrip('/'),
                    event.id,
                    event.guestlist_access_token,
                )
            else:
                event.guestlist_public_url = False

    @api.depends('guestlist_public_url')
    def _compute_guestlist_qr_html(self):
        for event in self:
            if not event.guestlist_public_url:
                event.guestlist_qr_html = Markup('<span class="text-muted">QR-Code wird nach dem Speichern erzeugt.</span>')
                continue
            qr_src = '/report/barcode/QR/%s?width=220&height=220&humanreadable=0' % quote(event.guestlist_public_url, safe='')
            event.guestlist_qr_html = Markup(
                '<div class="o_gl_guestlist_qr" style="display:flex;gap:16px;align-items:center;flex-wrap:wrap;">'
                '<img src="%s" alt="Gästeliste QR-Code" style="width:180px;height:180px;border:1px solid #ddd;border-radius:12px;padding:8px;background:#fff;"/>'
                '<div><strong>QR-Code für den Einlass</strong><br/>'
                '<span class="text-muted">Öffnet die abhakbare Gästeliste für dieses Event.</span><br/>'
                '<small style="word-break:break-all;">%s</small></div>'
                '</div>'
            ) % (escape(qr_src), escape(event.guestlist_public_url))

    @api.depends(
        'guestlist_line_ids.quantity',
        'guestlist_line_ids.gl_remaining_qty',
        'guestlist_line_ids.checked_in',
        'guestlist_line_ids.active',
        'guestlist_line_ids.is_waitlist',
        'guestlist_line_ids.price_option_id.is_waitlist',
        'seats_limited',
        'seats_max',
        'seats_available',
    )
    def _compute_guestlist_stats(self):
        for event in self:
            lines = event.guestlist_line_ids.filtered('active')
            counted_lines = lines.filtered(lambda line: not line.is_waitlist)
            waitlist_lines = lines.filtered(lambda line: line.is_waitlist)
            total_qty = sum(lines.mapped('quantity_int'))
            counted_qty = sum(counted_lines.mapped('gl_remaining_qty'))
            waitlist_qty = sum(waitlist_lines.mapped('quantity_int'))
            checked_qty = sum(lines.filtered('checked_in').mapped('quantity_int'))
            event.guestlist_total_qty = total_qty
            event.guestlist_reserved_qty = counted_qty
            event.guestlist_waitlist_qty = waitlist_qty
            event.guestlist_checked_in_qty = checked_qty
            event.guestlist_sold_out_with_guestlist = event._is_sold_out_with_guestlist()
            if event.seats_limited and event.seats_max:
                remaining = event.seats_available - counted_qty
                event.guestlist_remaining_qty = remaining
                event.guestlist_capacity_info = _(
                    '%(remaining)s von %(available)s aktuell verfügbaren Plätzen bleiben nach verbindlicher Gästeliste verfügbar. Warteliste: %(waitlist)s.',
                    remaining=remaining,
                    available=event.seats_available,
                    waitlist=waitlist_qty,
                )
            else:
                event.guestlist_remaining_qty = 0
                event.guestlist_capacity_info = _('Diese Veranstaltung hat keine globale Teilnehmerbegrenzung. Wartelistenplätze werden nicht auf die Kapazität angerechnet.')

    def _guestlist_counted_lines(self):
        self.ensure_one()
        return self.guestlist_line_ids.filtered(lambda line: line.active and not line.is_waitlist)

    def _guestlist_waitlist_lines(self):
        self.ensure_one()
        return self.guestlist_line_ids.filtered(lambda line: line.active and line.is_waitlist)

    def _get_guestlist_counted_qty(self):
        self.ensure_one()
        return sum(self._guestlist_counted_lines().mapped('gl_remaining_qty'))

    def _get_guestlist_waitlist_qty(self):
        self.ensure_one()
        return sum(self._guestlist_waitlist_lines().mapped('quantity_int'))

    def _get_remaining_seats_after_guestlist(self):
        self.ensure_one()
        if not self.seats_limited or not self.seats_max:
            return False
        return (self.seats_available or 0) - self._get_guestlist_counted_qty()

    def _is_sold_out_with_guestlist(self):
        self.ensure_one()
        remaining = self._get_remaining_seats_after_guestlist()
        return remaining is not False and remaining <= 0

    def _clean_sold_out_suffix(self, name):
        clean_name = name or ''
        while clean_name.endswith(SOLD_OUT_SUFFIX):
            clean_name = clean_name[:-len(SOLD_OUT_SUFFIX)].rstrip()
        return clean_name

    def _sync_guestlist_sold_out_status(self):
        if self.env.context.get('gl_guestlist_skip_sold_out_name'):
            return True
        for event in self.sudo().exists():
            clean_name = event._clean_sold_out_suffix(event.name)
            target_name = clean_name + SOLD_OUT_SUFFIX if event._is_sold_out_with_guestlist() else clean_name
            if target_name and target_name != event.name:
                event.with_context(gl_guestlist_skip_sold_out_name=True).write({'name': target_name})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        events._sync_guestlist_price_options()
        events._sync_guestlist_summary_ticket()
        events._sync_guestlist_sold_out_status()
        return events

    def write(self, vals):
        res = super().write(vals)
        if 'event_ticket_ids' in vals:
            self._sync_guestlist_price_options()
            self._sync_guestlist_summary_ticket()
        capacity_fields = {'seats_max', 'seats_limited'}
        if capacity_fields.intersection(vals):
            self._check_guestlist_capacity()
        self._sync_guestlist_sold_out_status()
        return res

    @api.model
    def _sync_guestlist_summary_ticket_for_all(self):
        events = self.search([])
        events._sync_guestlist_price_options()
        events._sync_guestlist_summary_ticket()
        events._sync_guestlist_sold_out_status()
        return True

    def _sync_guestlist_summary_ticket(self):
        EventTicket = self.env['event.event.ticket'].sudo().with_context(
            active_test=False,
            gl_guestlist_sync=True,
        )
        for event in self.sudo():
            if not event.id:
                continue

            summary_tickets = EventTicket.search([
                ('event_id', '=', event.id),
                ('gl_is_guestlist_summary_ticket', '=', True),
            ], order='id')
            summary_ticket = summary_tickets[:1]
            extra_summary_tickets = summary_tickets[1:]
            if extra_summary_tickets:
                extra_summary_tickets.unlink()

            max_sequence = 0
            real_tickets = event.event_ticket_ids.filtered(lambda ticket: not ticket.gl_is_guestlist_summary_ticket)
            if real_tickets:
                max_sequence = max(real_tickets.mapped('sequence') or [0])

            vals = {
                'name': _('Gästeliste'),
                'event_id': event.id,
                'sequence': max_sequence + 100,
                'seats_max': 0,
                'gl_is_guestlist_summary_ticket': True,
                'start_sale_datetime': False,
                'end_sale_datetime': False,
            }
            if 'price' in EventTicket._fields:
                vals['price'] = 0.0
            if 'product_id' in EventTicket._fields and not EventTicket._fields['product_id'].required:
                vals['product_id'] = False
            if 'limit_max_per_order' in EventTicket._fields:
                vals['limit_max_per_order'] = 0
            if 'color' in EventTicket._fields:
                vals['color'] = '#6c757d'

            if summary_ticket:
                summary_ticket.write(vals)
            else:
                EventTicket.create(vals)
        return True

    @api.depends(
        'event_ticket_ids.start_sale_datetime',
        'event_ticket_ids.end_sale_datetime',
        'event_ticket_ids.is_expired',
        'event_ticket_ids.gl_is_guestlist_summary_ticket',
    )
    def _compute_start_sale_date(self):
        super()._compute_start_sale_date()
        for event in self:
            real_tickets = event.event_ticket_ids.filtered(lambda ticket: not ticket.gl_is_guestlist_summary_ticket)
            start_dates = [ticket.start_sale_datetime for ticket in real_tickets if not ticket.is_expired]
            event.start_sale_datetime = min(start_dates) if start_dates and all(start_dates) else False

    @api.depends(
        'date_tz',
        'event_registrations_started',
        'date_end',
        'seats_available',
        'seats_limited',
        'seats_max',
        'event_ticket_ids.sale_available',
        'event_ticket_ids.gl_is_guestlist_summary_ticket',
        'guestlist_line_ids.quantity_int',
        'guestlist_line_ids.gl_remaining_qty',
        'guestlist_line_ids.active',
        'guestlist_line_ids.is_waitlist',
        'guestlist_line_ids.price_option_id.is_waitlist',
    )
    def _compute_event_registrations_open(self):
        super()._compute_event_registrations_open()
        for event in self:
            real_tickets = event.event_ticket_ids.filtered(lambda ticket: not ticket.gl_is_guestlist_summary_ticket)
            event_tz = pytz.timezone(event.date_tz or 'UTC')
            event_in_tz = event._set_tz_context()
            current_datetime = fields.Datetime.context_timestamp(event_in_tz, fields.Datetime.now())
            date_end_tz = event.date_end.astimezone(event_tz) if event.date_end else False
            remaining_after_guestlist = event._get_remaining_seats_after_guestlist()
            capacity_open = (remaining_after_guestlist is False or remaining_after_guestlist > 0)
            base_open = (
                event.kanban_state != 'cancel'
                and event.event_registrations_started
                and (date_end_tz >= current_datetime if date_end_tz else True)
                and capacity_open
            )
            if not real_tickets:
                event.event_registrations_open = base_open
            elif not event.is_multi_slots:
                event.event_registrations_open = base_open and any(ticket.sale_available for ticket in real_tickets)
            else:
                multi_slot_open = bool(event.event_slot_count and any(
                    ticket.is_launched and not ticket.is_expired and any(
                        availability is None or availability > 0
                        for availability in event._get_seats_availability([
                            (slot, ticket) for slot in event.event_slot_ids
                        ])
                    )
                    for ticket in real_tickets
                ))
                event.event_registrations_open = bool(base_open and multi_slot_open)

    @api.depends(
        'event_slot_ids',
        'event_ticket_ids.sale_available',
        'event_ticket_ids.gl_is_guestlist_summary_ticket',
        'seats_available',
        'seats_limited',
        'seats_max',
        'guestlist_line_ids.quantity_int',
        'guestlist_line_ids.gl_remaining_qty',
        'guestlist_line_ids.active',
        'guestlist_line_ids.is_waitlist',
        'guestlist_line_ids.price_option_id.is_waitlist',
    )
    def _compute_event_registrations_sold_out(self):
        super()._compute_event_registrations_sold_out()
        for event in self:
            real_tickets = event.event_ticket_ids.filtered(lambda ticket: not ticket.gl_is_guestlist_summary_ticket)
            global_sold_out = event._is_sold_out_with_guestlist()
            if not real_tickets:
                event.event_registrations_sold_out = bool(global_sold_out)
            elif event.is_multi_slots:
                event.event_registrations_sold_out = bool(global_sold_out) or not any(
                    availability is None or availability > 0
                    for availability in event._get_seats_availability([
                        (slot, ticket)
                        for slot in event.event_slot_ids
                        for ticket in real_tickets
                    ])
                )
            else:
                event.event_registrations_sold_out = bool(global_sold_out) or all(ticket.is_sold_out for ticket in real_tickets)

    def action_sync_guestlist_price_options(self):
        self.ensure_one()
        self._sync_guestlist_price_options()
        self._sync_guestlist_summary_ticket()
        self._sync_guestlist_sold_out_status()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Gästeliste'),
                'message': _('Preisoptionen wurden aktualisiert.'),
                'type': 'success',
                'sticky': False,
            },
        }

    def action_regenerate_guestlist_token(self):
        for event in self:
            event.guestlist_access_token = uuid.uuid4().hex
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Gästeliste'),
                'message': _('Der QR-Link wurde neu erzeugt. Alte Links funktionieren nicht mehr.'),
                'type': 'warning',
                'sticky': False,
            },
        }

    def _guestlist_ticket_option_name(self, ticket):
        self.ensure_one()
        label_parts = []
        if ticket.name:
            label_parts.append(ticket.name)
        product = getattr(ticket, 'product_id', False)
        if product:
            label_parts.append(product.display_name)
        if 'price' in ticket._fields:
            currency = ticket.currency_id if 'currency_id' in ticket._fields else self.company_id.currency_id
            label_parts.append('%s %s' % (ticket.price, currency.name or ''))
        return ' – '.join([part for part in label_parts if part]) or _('Ticket')

    def _sync_guestlist_price_options(self):
        Option = self.env['gl.event.guestlist.price.option'].sudo().with_context(active_test=False)
        for event in self.sudo():
            if not event.id:
                continue

            free_option = Option.search([
                ('event_id', '=', event.id),
                ('is_free', '=', True),
            ], limit=1)
            if free_option:
                free_option.write({
                    'name': _('gratis'),
                    'active': True,
                    'sequence': 0,
                    'ticket_id': False,
                    'product_id': False,
                    'is_waitlist': False,
                })
            else:
                Option.create({
                    'name': _('gratis'),
                    'event_id': event.id,
                    'is_free': True,
                    'is_waitlist': False,
                    'sequence': 0,
                })

            waitlist_option = Option.search([
                ('event_id', '=', event.id),
                ('is_waitlist', '=', True),
            ], limit=1)
            if waitlist_option:
                waitlist_option.write({
                    'name': _('Warteliste'),
                    'active': True,
                    'sequence': 1,
                    'ticket_id': False,
                    'product_id': False,
                    'is_free': False,
                })
            else:
                Option.create({
                    'name': _('Warteliste'),
                    'event_id': event.id,
                    'is_waitlist': True,
                    'is_free': False,
                    'sequence': 1,
                })

            sellable_tickets = event.event_ticket_ids.filtered(lambda ticket: not ticket.gl_is_guestlist_summary_ticket)
            active_ticket_ids = set(sellable_tickets.ids)
            existing_ticket_options = Option.search([
                ('event_id', '=', event.id),
                ('is_free', '=', False),
                ('is_waitlist', '=', False),
            ])

            for ticket in sellable_tickets:
                option = existing_ticket_options.filtered(lambda opt: opt.ticket_id.id == ticket.id)[:1]
                vals = {
                    'name': event._guestlist_ticket_option_name(ticket),
                    'event_id': event.id,
                    'ticket_id': ticket.id,
                    'product_id': ticket.product_id.id if getattr(ticket, 'product_id', False) else False,
                    'is_free': False,
                    'is_waitlist': False,
                    'active': True,
                    'sequence': ticket.sequence or 10,
                }
                if option:
                    option.write(vals)
                else:
                    Option.create(vals)

            obsolete_options = existing_ticket_options.filtered(lambda opt: opt.ticket_id.id not in active_ticket_ids)
            obsolete_options.write({'active': False})

    def _check_guestlist_capacity(self):
        for event in self:
            lines = event._guestlist_counted_lines()
            guest_qty = sum(lines.mapped('gl_remaining_qty'))

            if event.seats_limited and event.seats_max and guest_qty > event.seats_available:
                raise ValidationError(_(
                    'Die Gästeliste für "%(event)s" ist überbucht.\n'
                    'Auf der Gästeliste stehen %(guest_qty)s Personen, aktuell verfügbar sind aber nur %(available)s Plätze.\n'
                    'Bitte reduziere die Gästeliste oder erhöhe die Kapazität.',
                    event=event.display_name,
                    guest_qty=guest_qty,
                    available=event.seats_available,
                ))

            for ticket in event.event_ticket_ids.filtered(lambda ticket: not ticket.gl_is_guestlist_summary_ticket):
                if not ticket.seats_max:
                    continue
                ticket_guest_qty = sum(lines.filtered(lambda line: line.price_option_id.ticket_id == ticket).mapped('gl_remaining_qty'))
                if ticket_guest_qty > ticket.seats_available:
                    raise ValidationError(_(
                        'Die Gästeliste überbucht die Ticketart "%(ticket)s".\n'
                        'Für diese Ticketart stehen %(guest_qty)s Gästelistenplätze, aktuell verfügbar sind aber nur %(available)s Plätze.',
                        ticket=ticket.display_name,
                        guest_qty=ticket_guest_qty,
                        available=ticket.seats_available,
                    ))


class EventEventTicket(models.Model):
    _inherit = 'event.event.ticket'

    gl_is_guestlist_summary_ticket = fields.Boolean(
        string='Gästelisten-Summenzeile',
        default=False,
        copy=False,
        index=True,
        readonly=True,
        help='Technische Summenzeile: zeigt die Anzahl der Gästelistenplätze im Ticket-Tab an, ohne ein verkaufbares Produkt zu sein.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        tickets = super().create(vals_list)
        if not self.env.context.get('gl_guestlist_sync'):
            affected_events = tickets.mapped('event_id')
            affected_events._sync_guestlist_price_options()
            affected_events._sync_guestlist_summary_ticket()
            affected_events._sync_guestlist_sold_out_status()
        return tickets

    def write(self, vals):
        events = self.mapped('event_id')
        res = super().write(vals)
        affected_events = events | self.mapped('event_id')
        if not self.env.context.get('gl_guestlist_sync'):
            affected_events._sync_guestlist_price_options()
            affected_events._sync_guestlist_summary_ticket()
            capacity_fields = {'seats_max', 'seats_limited', 'event_id'}
            if capacity_fields.intersection(vals):
                affected_events._check_guestlist_capacity()
            affected_events._sync_guestlist_sold_out_status()
        return res

    def unlink(self):
        events = self.mapped('event_id')
        res = super().unlink()
        if not self.env.context.get('gl_guestlist_sync'):
            events._sync_guestlist_price_options()
            events._sync_guestlist_summary_ticket()
            events._sync_guestlist_sold_out_status()
        return res

    @api.depends(
        'seats_max',
        'registration_ids.state',
        'registration_ids.active',
        'gl_is_guestlist_summary_ticket',
        'event_id.guestlist_line_ids.quantity_int',
        'event_id.guestlist_line_ids.gl_remaining_qty',
        'event_id.guestlist_line_ids.checked_in',
        'event_id.guestlist_line_ids.active',
        'event_id.guestlist_line_ids.is_waitlist',
        'event_id.guestlist_line_ids.price_option_id.is_waitlist',
    )
    def _compute_seats(self):
        super()._compute_seats()
        for ticket in self.filtered('gl_is_guestlist_summary_ticket'):
            lines = ticket.event_id._guestlist_counted_lines()
            total_qty = sum(lines.mapped('gl_remaining_qty'))
            ticket.seats_reserved = total_qty
            ticket.seats_used = 0
            ticket.seats_taken = total_qty
            ticket.seats_available = 0

    @api.depends('end_sale_datetime', 'event_id.date_tz', 'gl_is_guestlist_summary_ticket')
    def _compute_is_expired(self):
        super()._compute_is_expired()
        for ticket in self.filtered('gl_is_guestlist_summary_ticket'):
            ticket.is_expired = True

    def _get_guestlist_counted_qty_for_ticket(self):
        self.ensure_one()
        lines = self.event_id._guestlist_counted_lines().filtered(lambda line: line.price_option_id.ticket_id == self)
        return sum(lines.mapped('gl_remaining_qty'))

    @api.depends(
        'seats_limited',
        'seats_available',
        'event_id.event_registrations_sold_out',
        'gl_is_guestlist_summary_ticket',
        'event_id.guestlist_line_ids.quantity_int',
        'event_id.guestlist_line_ids.gl_remaining_qty',
        'event_id.guestlist_line_ids.active',
        'event_id.guestlist_line_ids.is_waitlist',
        'event_id.guestlist_line_ids.price_option_id',
        'event_id.guestlist_line_ids.price_option_id.ticket_id',
    )
    def _compute_is_sold_out(self):
        super()._compute_is_sold_out()
        for ticket in self.filtered('gl_is_guestlist_summary_ticket'):
            ticket.is_sold_out = True
        for ticket in self.filtered(lambda t: not t.gl_is_guestlist_summary_ticket):
            if ticket.seats_limited and ticket.seats_max and (ticket.seats_available or 0) - ticket._get_guestlist_counted_qty_for_ticket() <= 0:
                ticket.is_sold_out = True

    @api.depends(
        'is_expired',
        'start_sale_datetime',
        'event_id.date_tz',
        'seats_available',
        'seats_max',
        'gl_is_guestlist_summary_ticket',
        'event_id.guestlist_line_ids.quantity_int',
        'event_id.guestlist_line_ids.gl_remaining_qty',
        'event_id.guestlist_line_ids.active',
        'event_id.guestlist_line_ids.is_waitlist',
        'event_id.guestlist_line_ids.price_option_id',
        'event_id.guestlist_line_ids.price_option_id.ticket_id',
    )
    def _compute_sale_available(self):
        super()._compute_sale_available()
        for ticket in self.filtered('gl_is_guestlist_summary_ticket'):
            ticket.sale_available = False
        for ticket in self.filtered(lambda t: not t.gl_is_guestlist_summary_ticket):
            if ticket.seats_limited and ticket.seats_max and (ticket.seats_available or 0) - ticket._get_guestlist_counted_qty_for_ticket() <= 0:
                ticket.sale_available = False


class EventRegistration(models.Model):
    _inherit = 'event.registration'

    gl_guestlist_line_id = fields.Many2one(
        'gl.event.guestlist.line', string='Zugeordneter Gästelistenplatz',
        copy=False, index=True, ondelete='restrict',
    )
    gl_guestlist_ref = fields.Integer(string='Gästelisten-Referenz (POS)', copy=False)

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + ['gl_guestlist_ref']

    @api.model
    def _gl_normalize_guestlist_vals(self, vals):
        vals = dict(vals)
        if 'gl_guestlist_line_id' in vals:
            vals['gl_guestlist_ref'] = vals['gl_guestlist_line_id'] or 0
        elif vals.get('gl_guestlist_ref'):
            vals['gl_guestlist_line_id'] = vals['gl_guestlist_ref']
        # A stale POS payload with 0 must not undo a manual backend correction.
        else:
            vals.pop('gl_guestlist_ref', None)
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [self._gl_normalize_guestlist_vals(vals) for vals in vals_list]
        self.env['gl.event.guestlist.line']._gl_lock_ids(
            [vals.get('gl_guestlist_line_id') for vals in vals_list])
        registrations = super().create(vals_list)
        registrations._gl_validate_guestlist_links()
        affected_events = registrations.mapped('event_id')
        affected_events._check_guestlist_capacity()
        affected_events._sync_guestlist_sold_out_status()
        return registrations

    def write(self, vals):
        vals = self._gl_normalize_guestlist_vals(vals)
        events_before = self.mapped('event_id')
        capacity_fields = {'event_id', 'event_ticket_id', 'event_slot_id', 'state', 'active', 'gl_guestlist_line_id', 'pos_order_line_id'}
        affected = bool(capacity_fields.intersection(vals))
        if affected:
            self.env['gl.event.guestlist.line']._gl_lock_ids(
                self.sudo().mapped('gl_guestlist_line_id').ids + [vals.get('gl_guestlist_line_id')])
        res = super().write(vals)
        if affected:
            self._gl_validate_guestlist_links()
            affected_events = events_before | self.mapped('event_id')
            affected_events._check_guestlist_capacity()
            affected_events._sync_guestlist_sold_out_status()
        return res

    def _gl_validate_guestlist_links(self):
        linked = self.sudo().filtered('gl_guestlist_line_id')
        for reg in linked.filtered(lambda reg: reg.active and reg.state != 'cancel'):
            line = reg.gl_guestlist_line_id
            pos_line = reg.pos_order_line_id
            if not (line.event_id == reg.event_id and line.price_option_id
                    and not line.price_option_id.is_free and not line.is_waitlist
                    and pos_line and pos_line.event_ticket_id == reg.event_ticket_id
                    and pos_line.qty > 0 and not pos_line.refunded_orderline_id
                    and pos_line.price_unit > 0 and pos_line.discount < 100):
                raise ValidationError(_('Nur kostenpflichtige Abendkassentickets derselben Veranstaltung können einem zahlenden Gästelisteneintrag zugeordnet werden.'))
        linked.mapped('gl_guestlist_line_id')._gl_check_link_capacity()

    def unlink(self):
        events = self.mapped('event_id')
        self.env['gl.event.guestlist.line']._gl_lock_ids(self.sudo().mapped('gl_guestlist_line_id').ids)
        res = super().unlink()
        events._check_guestlist_capacity()
        events._sync_guestlist_sold_out_status()
        return res


class GuestlistPriceOption(models.Model):
    _name = 'gl.event.guestlist.price.option'
    _description = 'Event-Gästeliste Preisoption'
    _order = 'sequence, name, id'

    name = fields.Char(required=True)
    event_id = fields.Many2one('event.event', string='Veranstaltung', required=True, ondelete='cascade', index=True)
    ticket_id = fields.Many2one('event.event.ticket', string='Ticketart', ondelete='set null', index=True)
    product_id = fields.Many2one('product.product', string='Produkt', ondelete='set null')
    is_free = fields.Boolean(string='Gratis')
    is_waitlist = fields.Boolean(string='Warteliste')
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)

    @api.constrains('event_id', 'ticket_id')
    def _check_ticket_belongs_to_event(self):
        for option in self:
            if option.ticket_id and option.ticket_id.event_id != option.event_id:
                raise ValidationError(_('Die Ticketart muss zur Veranstaltung der Preisoption gehören.'))


class GuestlistLine(models.Model):
    _name = 'gl.event.guestlist.line'
    _description = 'Event-Gästelisten-Eintrag'
    _order = 'is_waitlist, checked_in, name, id'

    active = fields.Boolean(default=True)
    event_id = fields.Many2one('event.event', string='Veranstaltung', required=True, ondelete='cascade', index=True)
    name = fields.Char(string='Vor-/Nachname', required=True)
    quantity = fields.Selection(QUANTITY_SELECTION, string='Anzahl', required=True, default='1')
    quantity_int = fields.Integer(string='Anzahl numerisch', compute='_compute_quantity_int', store=True)
    employee_id = fields.Many2one(
        'hr.employee',
        string='Bearbeiter',
        default=lambda self: self.env.user.employee_id.id if self.env.user.employee_id else False,
    )
    price_option_id = fields.Many2one(
        'gl.event.guestlist.price.option',
        string='Kategorie / Preis',
        domain="[('event_id', '=', event_id), ('active', '=', True)]",
    )
    is_waitlist = fields.Boolean(
        string='Warteliste',
        related='price_option_id.is_waitlist',
        store=True,
        readonly=True,
    )
    ordered_by = fields.Selection(ORDERED_BY_SELECTION, string='Bestellt per', default='email', required=True)
    ordered_by_label = fields.Char(string='Bestellt per', compute='_compute_ordered_by_label')
    contact_data = fields.Char(string='Kontaktdaten')
    note = fields.Text(string='Bemerkung')
    checked_in = fields.Boolean(string='Da')
    checked_in_datetime = fields.Datetime(string='Eingecheckt am', readonly=True)
    checked_by_user_id = fields.Many2one('res.users', string='Eingecheckt von', readonly=True)

    gl_registration_ids = fields.One2many('event.registration', 'gl_guestlist_line_id', copy=False)
    gl_linked_qty = fields.Integer(string='Zugeordnete Tickets', compute='_gl_compute_link_quantities', compute_sudo=True)
    gl_paid_qty = fields.Integer(string='Davon bezahlt', compute='_gl_compute_link_quantities', compute_sudo=True)
    gl_remaining_qty = fields.Integer(string='Noch nicht zugeordnet', compute='_gl_compute_link_quantities', compute_sudo=True)
    gl_linked_open_qty = fields.Integer(compute='_gl_compute_link_quantities', compute_sudo=True)
    gl_linked_done_qty = fields.Integer(compute='_gl_compute_link_quantities', compute_sudo=True)

    @api.depends('quantity_int', 'gl_registration_ids', 'gl_registration_ids.state',
                 'gl_registration_ids.active', 'gl_registration_ids.pos_order_id.state')
    def _gl_compute_link_quantities(self):
        for line in self:
            regs = line.gl_registration_ids.filtered(lambda reg: reg.active and reg.state in ('open', 'done'))
            line.gl_linked_open_qty = len(regs.filtered(lambda reg: reg.state == 'open'))
            line.gl_linked_done_qty = len(regs.filtered(lambda reg: reg.state == 'done'))
            line.gl_linked_qty = len(regs)
            line.gl_paid_qty = len(regs.filtered(lambda reg: reg.pos_order_id.state in ('paid', 'done', 'invoiced')))
            line.gl_remaining_qty = max(line.quantity_int - len(regs), 0)

    @api.model
    def _gl_lock_ids(self, ids):
        ids = sorted(set(int(i) for i in ids if i))
        if ids:
            # A real row update serializes competing assignments even under
            # PostgreSQL repeatable-read. Odoo can retry serialization failures.
            for line_id in ids:
                self.env.cr.execute("UPDATE gl_event_guestlist_line SET write_date = write_date WHERE id = %s", [line_id])

    def _gl_check_link_capacity(self):
        Registration = self.env['event.registration'].sudo().with_context(active_test=False)
        for line in self.sudo():
            # Include draft POS records in the assignment limit as well.
            regs = Registration.search([('gl_guestlist_line_id', '=', line.id),
                                        ('active', '=', True), ('state', '!=', 'cancel')])
            if regs and (len(regs) > line.quantity_int or not line.active):
                raise ValidationError(_('Für %(name)s sind bereits %(qty)s Tickets zugeordnet. Bitte prüfe die Gästeliste bzw. löse zuerst die Zuordnung.', name=line.name, qty=len(regs)))

    @api.depends('ordered_by')
    def _compute_ordered_by_label(self):
        labels = dict(ORDERED_BY_SELECTION)
        for line in self:
            line.ordered_by_label = labels.get(line.ordered_by, '')

    @api.depends('quantity')
    def _compute_quantity_int(self):
        for line in self:
            try:
                line.quantity_int = int(line.quantity or 0)
            except ValueError:
                line.quantity_int = 0

    @api.onchange('event_id')
    def _onchange_event_id(self):
        for line in self:
            if not line.event_id:
                line.price_option_id = False
                continue
            line.event_id._sync_guestlist_price_options()
            free_option = line.event_id.guestlist_price_option_ids.filtered(lambda opt: opt.active and opt.is_free)[:1]
            if free_option and not line.price_option_id:
                line.price_option_id = free_option

    @api.onchange('checked_in')
    def _onchange_checked_in(self):
        for line in self:
            if line.checked_in and not line.checked_in_datetime:
                line.checked_in_datetime = fields.Datetime.now()
            elif not line.checked_in:
                line.checked_in_datetime = False
                line.checked_by_user_id = False

    @api.model_create_multi
    def create(self, vals_list):
        event_ids = {vals.get('event_id') for vals in vals_list if vals.get('event_id')}
        events = self.env['event.event'].browse(event_ids)
        events._sync_guestlist_price_options()

        for vals in vals_list:
            event_id = vals.get('event_id')
            if event_id and not vals.get('price_option_id'):
                free_option = self.env['gl.event.guestlist.price.option'].search([
                    ('event_id', '=', event_id),
                    ('is_free', '=', True),
                    ('active', '=', True),
                ], limit=1)
                if free_option:
                    vals['price_option_id'] = free_option.id
            if vals.get('checked_in') and not vals.get('checked_in_datetime'):
                vals['checked_in_datetime'] = fields.Datetime.now()

        lines = super().create(vals_list)
        affected_events = lines.mapped('event_id')
        affected_events._sync_guestlist_summary_ticket()
        affected_events._check_guestlist_capacity()
        affected_events._sync_guestlist_sold_out_status()
        return lines

    def write(self, vals):
        events_before = self.mapped('event_id')
        if {'event_id', 'quantity', 'price_option_id', 'active'}.intersection(vals):
            self._gl_lock_ids(self.ids)
        if vals.get('checked_in') and 'checked_in_datetime' not in vals:
            vals = dict(vals, checked_in_datetime=fields.Datetime.now())
        elif vals.get('checked_in') is False:
            vals = dict(vals, checked_in_datetime=False, checked_by_user_id=False)
        res = super().write(vals)
        capacity_fields = {'event_id', 'quantity', 'price_option_id', 'active'}
        affected_events = events_before | self.mapped('event_id')
        if capacity_fields.intersection(vals):
            self._gl_check_link_capacity()
            self.sudo().mapped('gl_registration_ids')._gl_validate_guestlist_links()
            affected_events._sync_guestlist_summary_ticket()
            affected_events._check_guestlist_capacity()
            affected_events._sync_guestlist_sold_out_status()
        elif 'checked_in' in vals:
            affected_events._sync_guestlist_summary_ticket()
        return res

    def unlink(self):
        events = self.mapped('event_id')
        res = super().unlink()
        events._sync_guestlist_summary_ticket()
        events._check_guestlist_capacity()
        events._sync_guestlist_sold_out_status()
        return res

    @api.constrains('event_id', 'price_option_id')
    def _check_price_option_belongs_to_event(self):
        for line in self:
            if line.price_option_id and line.price_option_id.event_id != line.event_id:
                raise ValidationError(_('Die Preisoption muss zur Veranstaltung gehören.'))

    @api.constrains('event_id', 'quantity', 'price_option_id', 'active')
    def _check_capacity_constraint(self):
        self.mapped('event_id')._check_guestlist_capacity()
