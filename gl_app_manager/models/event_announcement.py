import logging
from datetime import timezone
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)
BERLIN = ZoneInfo('Europe/Berlin')
DEFAULT_TITLE = 'Neue Veranstaltung bei Groundlift!'
DEFAULT_BODY = '{title} am {date} – jetzt entdecken und Tickets sichern.'


def announcement_eligible(enabled, stage_id, actual_stage_id, active, end, now):
    return bool(enabled and stage_id and stage_id == actual_stage_id and active and end and end > now)


def announcement_text(template, title, start):
    local = start.replace(tzinfo=timezone.utc).astimezone(BERLIN) if start else None
    date = local.strftime('%d.%m.%Y') if local else ''
    time = local.strftime('%H:%M') if local else ''
    # Single pass: placeholder-like text in the event title is not expanded.
    import re
    values = {'title': title or '', 'date': date, 'time': time}
    return re.sub(r'\{(title|date|time)\}', lambda m: values[m.group(1)], template or '')


class Settings(models.Model):
    _inherit = 'gl.app.settings'

    event_push_auto = fields.Boolean(default=False, string='Neue Veranstaltungen automatisch ankündigen')
    event_push_stage_id = fields.Many2one('event.stage', string='Auslösende Veranstaltungsphase', ondelete='set null',
        help='Bitte die für öffentliche Veranstaltungen verwendete Phase Angekündigt auswählen.')
    event_push_title = fields.Char(default=DEFAULT_TITLE, required=True, string='Ankündigung: Push-Titel')
    event_push_body = fields.Text(default=DEFAULT_BODY, required=True, string='Ankündigung: Push-Text')

    @api.constrains('event_push_auto', 'event_push_stage_id', 'event_push_title', 'event_push_body')
    def _check_event_push(self):
        for cfg in self:
            if cfg.event_push_auto and not cfg.event_push_stage_id:
                raise ValidationError('Bitte zuerst die auslösende Veranstaltungsphase auswählen (Angekündigt).')
            if not (cfg.event_push_title or '').strip() or not (cfg.event_push_body or '').strip():
                raise ValidationError('Bitte Titel und Text für die Veranstaltungsankündigung eingeben.')

    def _event_announcement_enabled(self):
        return bool(self and self.push and self.events and self.event_push_auto and self.event_push_stage_id)


class Event(models.Model):
    _inherit = 'event.event'

    gl_app_announcement_queued = fields.Boolean(default=False, copy=False, readonly=True,
        string='App-Ankündigung bereits eingeplant', help='Verhindert erneute automatische Push-Nachrichten bei Phasenwechseln.')

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        events._gl_queue_announcement()
        return events

    def write(self, vals):
        # React only to a genuine phase change, not other event edits.
        if 'stage_id' not in vals or not self:
            return super().write(vals)
        before = {event.id: event.stage_id.id for event in self}
        result = super().write(vals)
        self.filtered(lambda event: before[event.id] != event.stage_id.id)._gl_queue_announcement()
        return result

    def _gl_queue_announcement(self):
        if not self:
            return
        cfg = self.env['gl.app.settings'].sudo().search([], order='id', limit=1)
        if not cfg._event_announcement_enabled():
            return
        now = fields.Datetime.now()
        for event in self.sudo().sorted('id'):
            if not announcement_eligible(True, cfg.event_push_stage_id.id, event.stage_id.id, event.active and event.kanban_state != 'cancel', event.date_end, now):
                continue
            try:
                # Queue and durable per-event flag are transactional; no network call during the stage change.
                with self.env.cr.savepoint():
                    event.flush_recordset(['gl_app_announcement_queued'])
                    self.env.cr.execute('UPDATE event_event SET gl_app_announcement_queued=TRUE '
                        'WHERE id=%s AND gl_app_announcement_queued IS NOT TRUE RETURNING id', (event.id,))
                    if not self.env.cr.fetchone():
                        continue
                    event.invalidate_recordset(['gl_app_announcement_queued'])
                    event.modified(['gl_app_announcement_queued'])
                    title = event.with_context(lang='de_DE').name if self.env['res.lang'].sudo().search_count([('code','=','de_DE'),('active','=',True)],limit=1) else event.name
                    self.env['gl.app.push'].sudo().create({
                        'name': announcement_text(cfg.event_push_title, title, event.date_begin),
                        'body': announcement_text(cfg.event_push_body, title, event.date_begin),
                        'category': 'events', 'scheduled': now, 'state': 'queued',
                        'event_announcement': True, 'announcement_event_id': event.id,
                    })
            except Exception:
                # A failure to create a marketing notification must not abort an event phase change.
                _logger.exception('Groundlift: Veranstaltung %s konnte nicht für App-Push eingeplant werden.', event.id)


class Push(models.Model):
    _inherit = 'gl.app.push'

    event_announcement = fields.Boolean(default=False, readonly=True, copy=False, string='Automatische Veranstaltungsankündigung')
    announcement_event_id = fields.Many2one('event.event', readonly=True, copy=False, ondelete='set null',
        index=True, string='Angekündigte Veranstaltung')

    def _gl_announcement_available(self, cfg, now):
        self.ensure_one()
        if not self.event_announcement:
            return True
        event = self.announcement_event_id.exists()
        return bool(event and announcement_eligible(cfg._event_announcement_enabled(), cfg.event_push_stage_id.id,
            event.stage_id.id, event.active and event.kanban_state != 'cancel', event.date_end, now))
