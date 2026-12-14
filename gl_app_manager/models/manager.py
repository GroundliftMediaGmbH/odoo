import json
from datetime import timedelta
from urllib.parse import urlparse
import requests
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError

CATEGORIES=[('events','Veranstaltungen'),('cinema','Kino'),('live','Livestream & TV'),('offers','Aktionen')]
ACTIONS=[(x,x) for x in ('home','events','cinema','live','tickets','event_ticket','cinema_ticket','voucher','video')]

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
            r.state='sending'; self.env.flush_all(); self.env.cr.commit()
            try:
                resp=requests.post(f'https://fcm.googleapis.com/v1/projects/{project}/messages:send',headers={'Authorization':'Bearer '+creds.token},json={'message':{'topic':'gl_'+r.category,'notification':{'title':r.name,'body':r.body},'data':{'category':r.category}}},timeout=15)
                r.write({'state':'sent' if resp.ok else 'error','error':False if resp.ok else f'FCM HTTP {resp.status_code}'})
            except requests.RequestException:
                r.write({'state':'sending','error':'Netzwerkfehler: Zustellung unklar; nicht automatisch erneut senden.'})
            self.env.flush_all(); self.env.cr.commit()
