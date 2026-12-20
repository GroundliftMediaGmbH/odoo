"""Opt-in, contact-only account discovery. No raw address book, attendance
or unmatched hashes are retained. Matching is not proof of phone ownership."""
import hashlib
import hmac
import re
import secrets
from odoo import api, fields, models

PHONE=re.compile(r'\+[1-9][0-9]{6,14}')
HASH=re.compile(r'[0-9a-f]{64}')

def phone_digest(value):
    return hashlib.sha256(('groundlift-contact-v1:'+value).encode()).hexdigest() if isinstance(value,str) and PHONE.fullmatch(value) else None

def keyed_digest(secret,digest):
    return hmac.new(secret.encode(),digest.encode(),hashlib.sha256).hexdigest()

def discovery_secret(env):
    params=env['ir.config_parameter'].sudo()
    key_name='gl_app.contact_discovery_key'
    row=params.search([('key','=',key_name)],limit=1)
    if row:return row.value
    env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(706284,))
    row=params.search([('key','=',key_name)],limit=1)
    if row:return row.value
    key=secrets.token_hex(32)
    params.create({'key':key_name,'value':key})
    return key

def valid_hashes(raw):
    if not isinstance(raw,list) or len(raw)>1500 or any(not isinstance(x,str) or not HASH.fullmatch(x) for x in raw):return None
    return set(raw)

class ContactSettings(models.Model):
    _inherit='gl.app.settings'
    friends_contact_enabled=fields.Boolean(default=False,string='Freiwilligen Telefonkontakt-Abgleich erlauben')

class ContactPartner(models.Model):
    _inherit='res.partner'
    gl_friend_scan_day=fields.Date(copy=False,groups='base.group_system')
    gl_friend_scan_count=fields.Integer(copy=False,default=0,groups='base.group_system')

class ContactProfile(models.Model):
    _name='gl.app.contact.profile'
    _description='Freiwillig auffindbares App-Konto'
    partner_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    phone_key=fields.Char(required=True,index=True,groups='base.group_system')
    last_scan=fields.Datetime()
    _unique_partner=models.Constraint('UNIQUE(partner_id)','Kontaktprofil bereits vorhanden.')

class ContactMatch(models.Model):
    _name='gl.app.contact.match'
    _description='Kontaktvorschlag / Freundschaftsanfrage'
    sender_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    recipient_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    state=fields.Selection([('suggested','Vorschlag'),('pending','Anfrage'),('declined','Abgelehnt')],default='suggested',required=True)
    expires_at=fields.Datetime(required=True,index=True)
    _unique_pair=models.Constraint('UNIQUE(sender_id,recipient_id)','Kontaktvorschlag bereits vorhanden.')
    _different=models.Constraint('CHECK(sender_id != recipient_id)','Ungültiger Kontaktvorschlag.')

    @api.model
    def _purge_expired(self):
        self.sudo().search([('expires_at','<=',fields.Datetime.now())],limit=10000).unlink()
