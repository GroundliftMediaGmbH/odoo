import json
import re
import unicodedata
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import requests
from odoo import api, fields, models
from odoo.exceptions import ValidationError

BERLIN=ZoneInfo('Europe/Berlin')

def hashtag(name):
    return '#'+(''.join(c for c in unicodedata.normalize('NFKC',name or '') if c.isalnum())[:70] or 'GroundliftMoment')

class Settings(models.Model):
    _inherit='gl.app.settings'
    moments_enabled=fields.Boolean(string='Groundlift Moment: Nachfass-Push aktivieren',default=False)
    moments_title=fields.Char(default='Teile Deinen Groundlift Moment',required=True,string='Moment-Push: Titel')
    moments_body=fields.Text(default='Danke, dass du dabei warst! Teile deine schönsten Bilder mit uns auf Social Media.',required=True,string='Moment-Push: Nachricht')
    moments_hour=fields.Integer(default=10,string='Versandstunde am Folgetag (MEZ/MESZ)')
    @api.constrains('moments_hour','moments_title','moments_body')
    def _check_moments(self):
        for r in self:
            if not 0<=r.moments_hour<=23 or len(r.moments_title or '')>120 or len(r.moments_body or '')>500:
                raise ValidationError('Versandstunde 0–23, Titel max. 120, Nachricht max. 500 Zeichen.')

class Event(models.Model):
    _inherit='event.event'
    gl_moment_hashtag=fields.Char(string='Groundlift Moment: Hashtag',help='Optional, z. B. #Jamaram. Ohne Angabe wird der Veranstaltungsname verwendet.')
    gl_moment_excluded=fields.Boolean(string='Kein Groundlift Moment nach dieser Veranstaltung')
    @api.constrains('gl_moment_hashtag')
    def _check_moment_hashtag(self):
        for r in self:
            if r.gl_moment_hashtag and not re.fullmatch(r'#?[\w]{1,70}',r.gl_moment_hashtag):raise ValidationError('Hashtag ohne Leer- oder Sonderzeichen eingeben.')

class Device(models.Model):
    _name='gl.app.moment.device'
    _description='Freiwillig verknüpftes App-Gerät (nur Serverzugriff)'
    secret_hash=fields.Char(required=True,index=True,copy=False)
    token=fields.Char(required=True,copy=False)
    partner_id=fields.Many2one('res.partner',ondelete='cascade',index=True,copy=False)
    pairing_hash=fields.Char(index=True,copy=False)
    pairing_until=fields.Datetime(copy=False)
    last_seen=fields.Datetime(required=True,index=True)
    _unique_device=models.Constraint('unique(secret_hash)','Gerät bereits vorhanden.')
    @api.model
    def _purge(self):
        self.sudo().search([('last_seen','<',fields.Datetime.now()-timedelta(days=90))],limit=10000).unlink()
        self.env['gl.app.moment.delivery'].sudo().search([('create_date','<',fields.Datetime.now()-timedelta(days=90))],limit=10000).unlink()
        self.sudo().search([('partner_id','=',False),('pairing_until','<',fields.Datetime.now()-timedelta(days=1))],limit=10000).unlink()

class MomentDelivery(models.Model):
    _name='gl.app.moment.delivery'
    _description='Nachfass-Push Versandstatus (pro Konto und Event)'
    event_id=fields.Many2one('event.event',required=True,ondelete='cascade',index=True)
    partner_id=fields.Many2one('res.partner',required=True,ondelete='cascade',index=True)
    state=fields.Selection([('sending','Versand unklar'),('sent','An FCM übergeben'),('error','Fehler')],default='sending',required=True)
    _unique_delivery=models.Constraint('unique(event_id,partner_id)','Nachricht bereits angelegt.')
    @api.model
    def _send_moments(self):
        cfg=self.env['gl.app.settings'].sudo().search([],order='id',limit=1)
        if not cfg or not cfg.push or not cfg.moments_enabled:return
        now=fields.Datetime.now(); local=now.replace(tzinfo=timezone.utc).astimezone(BERLIN)
        if local.hour<cfg.moments_hour:return
        yesterday=local.date()-timedelta(days=1)
        utc=lambda day:datetime.combine(day,time.min,BERLIN).astimezone(timezone.utc).replace(tzinfo=None)
        params=self.env['ir.config_parameter'].sudo();project=params.get_param('gl_app.firebase_project');raw=params.get_param('gl_app.firebase_service_account')
        if not project or not raw:return
        dev=self.env['gl.app.moment.device'].sudo(); ledger=self.sudo()
        regs=self.env['event.registration'].sudo(); events=self.env['event.event'].sudo().search([('date_end','>=',utc(yesterday)),('date_end','<',utc(local.date())),('gl_moment_excluded','=',False)])
        if not events:return
        try:
            from google.oauth2 import service_account
            from google.auth.transport.requests import Request
            creds=service_account.Credentials.from_service_account_info(json.loads(raw),scopes=['https://www.googleapis.com/auth/firebase.messaging']);creds.refresh(Request())
        except Exception:return
        remaining=50
        for event in events:
            base=[('event_id','=',event.id),('active','=',True),('state','=','done'),('sale_status','=','sold'),('sale_order_id.state','=','sale'),('sale_order_line_id.price_total','>',0)]
            # Exact purchasing account, never fuzzy name/email dedupe for authorization or delivery.
            ordinary=regs.search(base+[('gl_gift_order_id','=',False)])
            gifted=regs.search([('event_id','=',event.id),('active','=',True),('state','=','done'),('gl_gift_order_id','!=',False)]).filtered(lambda r:r._gl_gift_ticket_valid())
            partners=ordinary.mapped('sale_order_id.partner_id')|gifted.mapped('gl_gift_order_id.gl_gift_recipient_id')
            sent=set(ledger.search([('event_id','=',event.id)]).mapped('partner_id').ids)
            devices=dev.search([('partner_id','in',partners.ids),('last_seen','>=',now-timedelta(days=90))],order='last_seen desc,id desc')
            for d in devices:
                pid=d.partner_id.id
                if pid in sent:continue
                if remaining<=0:return
                self.env.cr.execute('SELECT pg_try_advisory_xact_lock(%s,%s)',(event.id,pid))
                if not self.env.cr.fetchone()[0]:continue
                if ledger.search_count([('event_id','=',event.id),('partner_id','=',pid)]):continue
                row=ledger.create({'event_id':event.id,'partner_id':pid});sent.add(pid);remaining-=1
                self.env.flush_all();self.env.cr.commit()
                try:
                    tag=event.gl_moment_hashtag or hashtag(event.name); tag='#'+tag.lstrip('#')
                    # No personal ticket data in push payload. Recipient explicitly opted in.
                    resp=requests.post(f'https://fcm.googleapis.com/v1/projects/{project}/messages:send',headers={'Authorization':'Bearer '+creds.token},json={'message':{'token':d.token,'notification':{'title':cfg.moments_title,'body':cfg.moments_body},'data':{'category':'moment','hashtag':tag,'handle':'@groundliftstudio'}}},timeout=10)
                    row.state='sent' if resp.ok else 'error'
                    if resp.status_code==404 and 'UNREGISTERED' in resp.text:d.unlink()
                except requests.RequestException:pass # uncertain delivery: do not automatically duplicate
                self.env.flush_all();self.env.cr.commit()
