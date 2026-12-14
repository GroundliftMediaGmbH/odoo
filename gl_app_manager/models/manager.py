import json
from datetime import timedelta
from urllib.parse import urlparse
import requests
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError

CATEGORIES=[('events','Veranstaltungen'),('cinema','Kino'),('live','Livestream & TV'),('offers','Aktionen')]
ACTIONS=[(x,x) for x in ('home','events','cinema','live','tickets','event_ticket','cinema_ticket','voucher','video')]

def media_available(kind, published, url, start, end, publish_from, publish_until, now):
    return bool(kind in ('live','video') and published and url
                and (not publish_from or publish_from <= now)
                and (not publish_until or now < publish_until)
                and (not end or now < end)
                and (kind != 'live' or not start or start <= now))


def media_text(template, title):
    return (template or '').replace('{title}', title or '')


def media_payload(category, content_id=None, kind=None):
    data={'category':category}
    if content_id and kind in ('live','video'):
        data.update(media_id=f'odoo-{content_id}',media_kind=kind)
    return data


def check_https(value):
    if value:
        u=urlparse(value)
        if u.scheme!='https' or not u.hostname or u.username or u.password:
            raise ValidationError(_('Nur HTTPS-URLs ohne Zugangsdaten sind zulässig.'))

class Content(models.Model):
    _name='gl.app.content'
    _description='Groundlift App Inhalt'
    _order='sequence, id'
    name=fields.Char(required=True, string='Titel')
    sequence=fields.Integer(default=10)
    kind=fields.Selection([('banner','Startseitenbanner / Werbeaktion'),('feature','Event hervorheben (Ticket-URL)'),('film','Filmhinweis'),('live','Kostenloser Livestream'),('video','Kostenloses Mediathekvideo')],required=True,default='banner')
    category=fields.Char(string='Kategorie')
    description=fields.Text(string='Beschreibung')
    image_url=fields.Char(string='Öffentliche Bild-URL')
    url=fields.Char(string='Öffentliche Ziel-/Stream-URL')
    embed_url=fields.Char(string='Offizielle Player-/Embed-URL (optional)', help='Für freigegebene Senderplayer die offizielle HTTPS-Embed-URL eintragen, nicht den gesamten iframe-Code. Bei YouTube/Vimeo reicht meist die normale Video-URL.')
    source=fields.Selection([('browser','In-App-Player (YouTube/Vimeo/Website)'),('direct','Direktvideo (HLS/MP4)')],default='browser',required=True)
    date_label=fields.Char(string='Anzeige Datum / Spielzeit')
    start=fields.Datetime(string='Beginn des Streams / Termins')
    end=fields.Datetime(string='Ende des Streams / Termins')
    publish_from=fields.Datetime(string='Sichtbar ab')
    publish_until=fields.Datetime(string='Sichtbar bis')
    published=fields.Boolean(default=False,string='Veröffentlicht')
    media_push_queued=fields.Boolean(default=False, readonly=True, copy=False, string='Auto-Push bereits eingeplant / Altbestand')
    def _media_available(self, now):
        self.ensure_one()
        return media_available(self.kind,self.published,self.url,self.start,self.end,self.publish_from,self.publish_until,now)

    @api.model
    def _queue_media_pushes(self, cfg):
        if not cfg or not cfg.push or not cfg.live:
            return
        kinds=[]
        if cfg.live_push_auto: kinds.append('live')
        if cfg.video_push_auto: kinds.append('video')
        if not kinds: return
        now=fields.Datetime.now()
        domain=[('kind','in',kinds),('published','=',True),('url','!=',False),('media_push_queued','=',False),
                '|',('publish_from','=',False),('publish_from','<=',now),
                '|',('publish_until','=',False),('publish_until','>',now),
                '|',('end','=',False),('end','>',now),
                '|',('kind','=','video'),'|',('start','=',False),('start','<=',now)]
        for r in self.sudo().search(domain,limit=100,order='id'):
            # Keep flag and queue creation in the same transaction. Competing cron jobs skip locked rows.
            self.env.cr.execute('SELECT id FROM gl_app_content WHERE id=%s FOR UPDATE SKIP LOCKED',(r.id,))
            if not self.env.cr.fetchone(): continue
            r.invalidate_recordset()
            if r.media_push_queued or r.kind not in kinds or not r._media_available(now): continue
            title=cfg.live_push_title if r.kind=='live' else cfg.video_push_title
            body=cfg.live_push_body if r.kind=='live' else cfg.video_push_body
            default_title='Groundlift ist live - schau rein' if r.kind=='live' else 'Neuer Content für dich!'
            self.env['gl.app.push'].sudo().create({'name':media_text(title or default_title,r.name),
                'body':media_text(body or '{title}',r.name),'category':'live','scheduled':now,'state':'queued',
                'media_content_id':r.id,'media_kind':r.kind})
            r.media_push_queued=True
    @api.constrains('url','embed_url','image_url','start','end','publish_from','publish_until','kind','source','published')
    def _validate_content(self):
        for r in self:
            check_https(r.url);check_https(r.image_url);check_https(r.embed_url)
            if r.start and r.end and r.end<=r.start: raise ValidationError(_('Ende muss nach Beginn liegen.'))
            if r.publish_from and r.publish_until and r.publish_until<=r.publish_from: raise ValidationError(_('Sichtbarkeit: Ende muss nach Beginn liegen.'))
            if r.published and r.kind in ('film','feature','live','video') and not r.url: raise ValidationError(_('Ziel-URL erforderlich.'))
            if r.source=='direct' and r.kind not in ('live','video'): raise ValidationError(_('Direktvideo nur für Stream oder Mediathek.'))
    def _public_data(self):
        self.ensure_one()
        iso=lambda v: v.isoformat()+'Z' if v else ''
        return {'id':f'odoo-{self.id}','title':self.name,'kind':self.kind,'category':self.category or '', 'description':self.description or '', 'image':self.image_url or '', 'url':self.url or '', 'source':self.source, 'embed_url':self.embed_url or '', 'date':self.date_label or '', 'start':iso(self.start), 'end':iso(self.end)}

class Settings(models.Model):
    _name='gl.app.settings'
    _description='Groundlift App Konfiguration'
    name=fields.Char(default='App-Konfiguration',required=True)
    events=fields.Boolean(default=True); cinema=fields.Boolean(default=True); live=fields.Boolean(default=True); vouchers=fields.Boolean(default=True)
    analytics=fields.Boolean(default=False,string='Freiwillige Statistik aktivieren')
    push=fields.Boolean(default=False,string='Push-Versand aktivieren')
    live_push_auto=fields.Boolean(default=True,string='Livestream-Start automatisch ankündigen')
    live_push_title=fields.Char(default='Groundlift ist live - schau rein',string='Livestream: Push-Titel')
    live_push_body=fields.Text(default='Jetzt live: {title}',string='Livestream: Push-Text')
    video_push_auto=fields.Boolean(default=True,string='Neue Mediathekvideos automatisch ankündigen')
    video_push_title=fields.Char(default='Neuer Content für dich!',string='Mediathek: Push-Titel')
    video_push_body=fields.Text(default='{title} – jetzt in der Mediathek ansehen.',string='Mediathek: Push-Text')

class Metric(models.Model):
    _name='gl.app.metric'
    _description='Anonyme App-Aufrufe'
    _order='create_date desc'
    action=fields.Selection(ACTIONS,required=True,readonly=True)
    @api.model
    def _purge(self):
        self.sudo().search([('create_date','<',fields.Datetime.now()-timedelta(days=90))],limit=10000).unlink()

class Push(models.Model):
    _name='gl.app.push'
    _description='Groundlift Push Nachricht'
    _order='scheduled desc, id desc'
    name=fields.Char(required=True,string='Titel'); body=fields.Text(required=True,string='Nachricht')
    category=fields.Selection(CATEGORIES,required=True,default='events')
    scheduled=fields.Datetime(required=True,default=fields.Datetime.now,string='Senden am')
    state=fields.Selection([('draft','Entwurf'),('queued','Geplant'),('sending','Versand läuft / unklar'),('sent','An FCM übergeben'),('error','Fehler'),('cancel','Abgebrochen')],default='draft',readonly=True,required=True)
    error=fields.Char(readonly=True)
    media_content_id=fields.Many2one('gl.app.content',string='Auto-Push: Medieninhalt',readonly=True,copy=False,ondelete='set null')
    media_kind=fields.Selection([('live','Livestream'),('video','Mediathekvideo')],readonly=True,copy=False,string='Auto-Push: Inhaltstyp')
    def action_queue(self):
        for r in self:
            if r.state in ('draft','error','cancel'): r.write({'state':'queued','error':False})
    def action_cancel(self):
        for r in self:
            if r.state in ('draft','queued','error'): r.state='cancel'
    @api.model
    def _send_due(self):
        cfg=self.env['gl.app.settings'].sudo().search([],order='id',limit=1)
        if not cfg or not cfg.push: return
        self.env['gl.app.content'].sudo()._queue_media_pushes(cfg)
        if not self.sudo().search_count([('state','=','queued'),('scheduled','<=',fields.Datetime.now())],limit=1): return
        params=self.env['ir.config_parameter'].sudo()
        project=params.get_param('gl_app.firebase_project')
        raw=params.get_param('gl_app.firebase_service_account')
        if not project or not raw:
            self.sudo().search([('state','=','queued'),('scheduled','<=',fields.Datetime.now())],limit=10).write({'state':'error','error':'Firebase-Projekt oder Service Account fehlt.'})
            return
        try:
            from google.oauth2 import service_account
            from google.auth.transport.requests import Request
            creds=service_account.Credentials.from_service_account_info(json.loads(raw),scopes=['https://www.googleapis.com/auth/firebase.messaging'])
            creds.refresh(Request())
        except Exception:
            # Never include secrets in logs or in the public API.
            self.sudo().search([('state','=','queued'),('scheduled','<=',fields.Datetime.now())],limit=10).write({'state':'error','error':'Firebase-Authentifizierung fehlgeschlagen (google-auth / Zugangsdaten prüfen).'} )
            return
        for r in self.sudo().search([('state','=','queued'),('scheduled','<=',fields.Datetime.now())],limit=10,order='scheduled,id'):
            self.env.cr.execute('SELECT id FROM gl_app_push WHERE id=%s AND state=%s FOR UPDATE SKIP LOCKED',(r.id,'queued'))
            if not self.env.cr.fetchone(): continue
            r.invalidate_recordset()
            if r.media_kind:
                c=r.media_content_id
                auto_enabled=cfg.live and (cfg.live_push_auto if r.media_kind=='live' else cfg.video_push_auto)
                if not auto_enabled or not c or c.kind!=r.media_kind or not c._media_available(fields.Datetime.now()):
                    r.write({'state':'cancel','error':'Medieninhalt nicht mehr verfügbar oder Auto-Push deaktiviert.'})
                    continue
            r.state='sending'; self.env.flush_all(); self.env.cr.commit()
            try:
                message={'topic':'gl_'+r.category,'notification':{'title':r.name,'body':r.body},
                         'data':media_payload(r.category,r.media_content_id.id,r.media_kind)}
                if r.media_kind:
                    # No late notifications for ended streams; the client revalidates the catalog on tap.
                    c=r.media_content_id
                    ttl=3600 if r.media_kind=='live' else 86400
                    for deadline in (c.end,c.publish_until):
                        if deadline: ttl=min(ttl,max(0,int((deadline-fields.Datetime.now()).total_seconds())))
                    message['android']={'priority':'HIGH','ttl':f'{ttl}s'}
                resp=requests.post(f'https://fcm.googleapis.com/v1/projects/{project}/messages:send',headers={'Authorization':'Bearer '+creds.token},json={'message':message},timeout=15)
                r.write({'state':'sent' if resp.ok else 'error','error':False if resp.ok else f'FCM HTTP {resp.status_code}'})
            except requests.RequestException:
                r.write({'state':'sending','error':'Netzwerkfehler: Zustellung unklar; nicht automatisch erneut senden.'})
            self.env.flush_all(); self.env.cr.commit()
