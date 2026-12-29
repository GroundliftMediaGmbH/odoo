# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import AccessError


class PosConfig(models.Model):
    _inherit = "pos.config"

    gl_anonymous_event_tickets = fields.Boolean(
        string="Anonyme Abendkassen-Tickets",
        default=False,
        help=(
            "Nur in dieser Kasse: Bei Veranstaltungs-Tickets ohne ausgewählten "
            "Kunden und ausschließlich Kontaktfragen wird die Teilnehmerabfrage "
            "automatisch übersprungen. Es werden keine erfundenen E-Mail-Adressen "
            "angelegt. Für andere Pflichtfragen bleibt der Odoo-Standard bestehen."
        ),
    )

    @api.model
    def gl_guestlist_candidates(self, config_id, event_id):
        if not self.env.user.has_group('point_of_sale.group_pos_user'):
            raise AccessError('Kein Kassenzugriff.')
        config = self.browse(config_id).exists()
        if not config:
            raise AccessError('Unbekannte Kasse.')
        config.check_access('read')
        if (not config.gl_anonymous_event_tickets or config.company_id not in self.env.companies
                or not config.current_session_id or config.current_session_id.state != 'opened'):
            return []
        event = self.env['event.event'].sudo().browse(event_id).exists()
        if not event or (event.company_id and event.company_id != config.company_id):
            return []
        lines = event.guestlist_line_ids.filtered(lambda line: line.active and line.checked_in
            and line.price_option_id and not line.price_option_id.is_free and not line.is_waitlist)
        result = []
        for line in lines.sorted(lambda line: (line.name.lower(), line.id)):
            reserved = len(line.gl_registration_ids.filtered(lambda reg: reg.active and reg.state != 'cancel'))
            remaining = line.quantity_int - reserved
            if remaining > 0:
                result.append({'id': line.id, 'name': line.name, 'remaining': remaining,
                               'category': line.price_option_id.name, 'ticket_id': line.price_option_id.ticket_id.id})
        return result
