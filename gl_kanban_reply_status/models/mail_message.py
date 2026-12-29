from collections import defaultdict
from email.utils import getaddresses

from odoo import api, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import email_normalize


DIRECT_MODELS = frozenset({'crm.lead', 'helpdesk.ticket', 'project.project', 'project.task'})
ALLOWED_MODELS = DIRECT_MODELS | {'helpdesk.team'}
MAX_REQUESTS = 150


def _addresses(value):
    return {normalized for _, address in getaddresses([value or ''])
            if (normalized := email_normalize(address))}


def _aggregate(states):
    return 'incoming' if 'incoming' in states else ('outgoing' if 'outgoing' in states else 'neutral')


class MailMessage(models.Model):
    _inherit = 'mail.message'

    @api.model
    def gl_kanban_reply_states(self, requests):
        """Read-only RPC: only return states of documents readable by the caller."""
        if not self.env.user._is_internal():
            raise AccessError('Internal users only.')
        if not isinstance(requests, list) or len(requests) > MAX_REQUESTS:
            raise ValidationError('Invalid Kanban status request.')
        wanted = defaultdict(set)
        for item in requests:
            if (not isinstance(item, dict) or item.get('model') not in ALLOWED_MODELS
                    or type(item.get('id')) is not int or not 0 < item['id'] < 2147483648):
                raise ValidationError('Invalid Kanban status record.')
            wanted[item['model']].add(item['id'])
        allowed = {}
        for model, ids in wanted.items():
            try:
                allowed[model] = self.env[model].with_context(active_test=False).search([('id', 'in', list(ids))])
            except AccessError:
                continue
        result = {f'{model}:{rec.id}': 'neutral' for model, records in allowed.items() for rec in records}
        # Team cards aggregate only accessible, active, open tickets, with magenta taking precedence.
        team_tickets = self.env['helpdesk.ticket'].browse()
        if allowed.get('helpdesk.team'):
            try:
                team_tickets = self.env['helpdesk.ticket'].with_context(active_test=True).search([
                    ('team_id', 'in', allowed['helpdesk.team'].ids), ('stage_id.fold', '=', False),
                ])
            except AccessError:
                pass
        ids_by_model = {model: set(records.ids) for model, records in allowed.items() if model in DIRECT_MODELS}
        if team_tickets:
            ids_by_model.setdefault('helpdesk.ticket', set()).update(team_tickets.ids)
        if not any(ids_by_model.values()):
            return result
        # All internal user identities, including archived users; no exposure of addresses via RPC.
        users = self.env['res.users'].sudo().with_context(active_test=False).search([('share', '=', False)])
        internal_partners = set(users.partner_id.ids)
        internal_emails = set()
        for user in users:
            internal_emails |= _addresses(user.partner_id.email)
            internal_emails |= _addresses(user.login)
        for company in self.env['res.company'].sudo().search([]):
            internal_emails |= _addresses(company.email)
        # Optional system parameters for shared sender aliases and automation accounts.
        params = self.env['ir.config_parameter'].sudo()
        internal_emails |= _addresses(params.get_param('gl_kanban_reply_status.internal_emails', ''))
        ignored = _addresses(params.get_param('gl_kanban_reply_status.ignored_emails', ''))
        bot = self.env.ref('base.partner_root', raise_if_not_found=False)
        bot_id = bot.id if bot else False
        all_states = {}
        for model, ids in ids_by_model.items():
            if not ids:
                continue
            states = self._gl_reply_states_for_documents(model, ids, internal_partners, internal_emails, ignored, bot_id)
            all_states[model] = states
            for rid in allowed.get(model, self.env[model].browse()).ids:
                result[f'{model}:{rid}'] = states.get(rid, 'neutral')
        if team_tickets:
            grouped = defaultdict(list)
            for ticket in team_tickets:
                grouped[ticket.team_id.id].append(all_states.get('helpdesk.ticket', {}).get(ticket.id, 'neutral'))
            for team_id, states in grouped.items():
                result[f'helpdesk.team:{team_id}'] = _aggregate(states)
        return result

    @api.model
    def _gl_reply_states_for_documents(self, model, ids, internal_partners, internal_emails, ignored, bot_id):
        states = {}
        # Batched reads; no body/attachments. Use normal message search access checks before
        # reading notification metadata with sudo (as Odoo's chatter does).
        for start in range(0, len(ids), 200):
            chunk = list(sorted(ids))[start:start + 200]
            messages = self.search([
                ('model', '=', model), ('res_id', 'in', chunk),
                ('message_type', 'in', ['email', 'comment']),
                ('is_internal', '=', False), ('subtype_id.internal', '=', False),
            ], order='date desc, id desc').sudo()
            messages.fetch(['res_id', 'message_type', 'author_id', 'email_from', 'subtype_id'])
            # Sent email notifications are retained for external partners in standard Odoo.
            # In-app notifications, queued mail and failures cannot turn a card green.
            notifications = self.env['mail.notification'].sudo().search_fetch([
                ('mail_message_id', 'in', messages.ids), ('notification_type', '=', 'email'),
                ('notification_status', 'in', ['sent', 'pending']),
            ], ['mail_message_id', 'res_partner_id', 'mail_email_address']) if messages else self.env['mail.notification'].browse()
            external_sent = set()
            for notif in notifications:
                partner = notif.res_partner_id
                addresses = _addresses(notif.mail_email_address or partner.email)
                if (addresses and addresses - internal_emails - ignored
                        and partner.id not in internal_partners):
                    external_sent.add(notif.mail_message_id.id)
            unresolved = set(chunk)
            # Newest qualifying inbound is neutral until an older qualifying outbound
            # establishes that we have already communicated with the customer.
            latest_inbound = set()
            for message in messages:
                rid = message.res_id
                if rid not in unresolved:
                    continue
                author = message.author_id
                sender = _addresses(message.email_from or author.email)
                if (author.id and author.id == bot_id) or sender & ignored:
                    continue
                internal = author.id in internal_partners or bool(sender & internal_emails)
                if message.message_type == 'email' and sender and not internal:
                    latest_inbound.add(rid)
                    continue
                elif message.message_type == 'comment' and internal and message.id in external_sent:
                    # Standard chatter "Send message" is type comment, not email_outgoing.
                    states[rid] = 'incoming' if rid in latest_inbound else 'outgoing'
                else:
                    continue
                unresolved.remove(rid)
                if not unresolved:
                    break
        return states
