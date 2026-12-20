# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..models.inbox_filter_prompt import CATEGORY_SELECTION_ITEMS


class InboxFilterMoveWizard(models.TransientModel):
    _name = 'inbox.filter.move.wizard'
    _description = 'CRM-Eingang manuell verschieben'

    lead_id = fields.Many2one('crm.lead', required=True, readonly=True, ondelete='cascade')
    destination = fields.Selection(selection='_selection_destination', string='Verschieben in', required=True)
    category = fields.Char(compute='_compute_category')
    helpdesk_team = fields.Selection(selection='_selection_helpdesk_team', string='Kundendienst-Team')
    project_id = fields.Many2one('project.project', string='Projekt')
    event_id = fields.Many2one('event.event', string='Veranstaltung')
    task_id = fields.Many2one('project.task', string='Projektaufgabe')
    employee_id = fields.Many2one('hr.employee', string='Mitarbeiter', domain=[('user_id', '!=', False)])
    reason = fields.Text(string='Begründung / Hinweis für die KI')
    locked_history = fields.Boolean(string='Bisher als perfekt erkannt', readonly=True)
    override_lock = fields.Boolean(string='Bisherige Bestätigung bewusst korrigieren')
    previous_category = fields.Char(string='Bisheriger Filter', readonly=True)

    @api.model
    def _selection_helpdesk_team(self):
        if 'helpdesk.team' not in self.env.registry.models or 'helpdesk.ticket' not in self.env.registry.models:
            return []
        try:
            teams = self.env['helpdesk.team'].search([], order='name, id')
            if not self.env['helpdesk.ticket'].has_access('create'):
                return []
            return [(str(team.id), team.display_name) for team in teams]
        except AccessError:
            return []

    @api.model
    def _selection_destination(self):
        choices = []
        teams = self._selection_helpdesk_team()
        for code, label in CATEGORY_SELECTION_ITEMS:
            if code == 'support':
                choices.extend(('support:%s' % team_id, _('Kundendienst: %s') % name) for team_id, name in teams)
            elif code == 'ticket_order':
                if teams:
                    choices.append((code, label))
            elif code == 'production':
                choices.extend([('project', _('Projekt')), ('event', _('Veranstaltung')), ('task', _('Projektaufgabe'))])
            elif code in ('qualified', 'band_request', 'review'):
                choices.append((code, _('CRM: %s') % label))
            else:
                choices.append((code, label))
        return choices

    @api.depends('destination')
    def _compute_category(self):
        for wizard in self:
            choice = wizard.destination or ''
            wizard.category = ('support' if choice.startswith('support:') else
                               'production' if choice in ('project', 'event', 'task') else choice)

    def action_apply(self):
        self.ensure_one()
        if not self.lead_id.exists():
            raise UserError(_('Der CRM-Datensatz existiert nicht mehr.'))
        return self.env['inbox.filter.service']._manual_move_from_crm(self)
