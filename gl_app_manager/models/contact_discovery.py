"""Opt-in, contact-only account discovery. No raw address book, attendance
or unmatched hashes are retained. Matching is not proof of phone ownership."""
from datetime import timedelta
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
    friends_contact_enabled=fields.Boolean(default=True,string='Freiwilligen Telefonkontakt-Abgleich erlauben')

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
    # Legacy independently verified number stays distinct from a Phone Hint.
    verified_key=fields.Char(index=True,copy=False,groups='base.group_system')
    hint_selected=fields.Boolean(default=False,copy=False)
    hint_account_match=fields.Boolean(default=False,copy=False)
    _unique_verified=models.Constraint('UNIQUE(verified_key)','Telefonnummer bereits verifiziert.')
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

class ContactVerification(models.Model):
    _name='gl.app.contact.verification'
    _description='Kurzlebige SMS-Nummernverifizierung'
    partner_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    phone_key=fields.Char(required=True,index=True)
    code_mac=fields.Char(required=True)
    expires_at=fields.Datetime(required=True,index=True)
    attempts=fields.Integer(default=0)
    consumed=fields.Boolean(default=False)

    @api.model
    def _purge_expired(self):
        self.sudo().search([('create_date','<',fields.Datetime.now()-timedelta(days=1))],limit=10000).unlink()

class ContactConfirmation(models.Model):
    _name='gl.app.contact.confirmation'
    _description='Beidseitige Freigabe eines automatischen Kontakttreffers'
    a_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    b_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    a_approved=fields.Boolean(default=False)
    b_approved=fields.Boolean(default=False)
    rejected=fields.Boolean(default=False)
    expires_at=fields.Datetime(required=True,index=True)
    _pair=models.Constraint('UNIQUE(a_id,b_id)','Kontakttreffer bereits vorhanden.')
    _ordered=models.Constraint('CHECK(a_id < b_id)','Ungültiger Kontakttreffer.')

    @api.model
    def _purge_expired(self):
        self.sudo().search([('rejected','=',False),('expires_at','<=',fields.Datetime.now())],limit=10000).unlink()

def verified_profile(env,p):
    return env['gl.app.contact.profile'].sudo().search([('partner_id','=',p.id),('verified_key','!=',False)],limit=1)

def active_profile(env,p):
    return env['gl.app.contact.profile'].sudo().search([('partner_id','=',p.id),'|',('verified_key','!=',False),('hint_selected','=',True)],limit=1)

def normalize_account_phone(raw,country):
    if not isinstance(raw,str):return None
    raw=re.sub(r'[\s().-]','',raw)
    if raw.startswith('00'):raw='+'+raw[2:]
    if raw.startswith('0') and country=='DE':raw='+49'+raw[1:]
    return raw if PHONE.fullmatch(raw) else None

def account_phone_keys(env,partner,key):
    # Compare against a number already recorded for the signed-in customer.
    # This is corroboration only, NOT an independent verification.
    country=partner.country_id.code or 'DE'
    result=set()
    for raw in (partner.phone,getattr(partner,'mobile',False)):
        number=normalize_account_phone(raw,country)
        if number:result.add(keyed_digest(key,phone_digest(number)))
    return result

def contact_devices(env,p,now):
    return env['gl.app.visit.device'].sudo().search([('partner_id','=',p.id),('auto_contacts','=',True),
        ('contact_scan_at','>=',now-timedelta(days=14)),('last_seen','>=',now-timedelta(days=14))])

def unambiguous_profile(env,p):
    row=active_profile(env,p)
    if not row:return False
    if row.verified_key:return row
    model=env['gl.app.contact.profile'].sudo()
    # Existing verified owner wins; otherwise duplicate hints are ambiguous
    # and are never turned into a suggestion or an accepted match.
    if model.search_count([('verified_key','=',row.phone_key)],limit=1):return False
    if model.search_count([('phone_key','=',row.phone_key),('hint_selected','=',True)],limit=2)!=1:return False
    return row

def reciprocal(env,a,b,now):
    from .preorder import settings
    c=settings(env)
    if not c or not c.friends_enabled or not c.friends_contact_enabled or not unambiguous_profile(env,a) or not unambiguous_profile(env,b):
        return False
    return any(b in d.contact_partner_ids for d in contact_devices(env,a,now)) and any(a in d.contact_partner_ids for d in contact_devices(env,b,now))

def approved_reciprocal(rel,p,now):
    other=rel.other(p)
    if not other or rel.blocked:return False
    # A SIM hint, even matching Odoo data, must NEVER become verified_key.
    # Explicit bilateral confirmation applies to the actual account pair.
    if not rel.contact_confirmed and not (verified_profile(rel.env,p) and verified_profile(rel.env,other)):return False
    return reciprocal(rel.env,p,other,now)

def has_interest(env,p,e,now):
    return any(e in d.favorite_event_ids for d in contact_devices(env,p,now))

def reconcile_contacts(device,hashes,now):
    env=device.env
    p=device.partner_id
    key=discovery_secret(env)
    keys=[keyed_digest(key,h) for h in hashes]
    peers=env['gl.app.contact.profile'].sudo().search([('phone_key','in',keys),('partner_id','!=',p.id),'|',('verified_key','!=',False),('hint_selected','=',True)])
    peers=peers.filtered(lambda r:bool(unambiguous_profile(env,r.partner_id)))
    device.write({'contact_partner_ids':[(6,0,peers.mapped('partner_id').ids)],'contact_scan_at':now})
    relations=env['gl.app.friendship'].sudo()
    confirmations=env['gl.app.contact.confirmation'].sudo()
    for other in peers.mapped('partner_id'):
        if not reciprocal(env,p,other,now):continue
        a,b=sorted((p.id,other.id))
        env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)',(a,b))
        rel=relations.search([('a_id','=',a),('b_id','=',b)],limit=1)
        if rel and (rel.blocked or rel.contact_confirmed):continue
        if verified_profile(env,p) and verified_profile(env,other):
            if not rel:relations.create({'a_id':a,'b_id':b,'automatic':True})
            elif not rel.automatic and not (p.gl_friend_share and other.gl_friend_share):rel.automatic=True
            continue
        suggestion=confirmations.search([('a_id','=',a),('b_id','=',b)],limit=1)
        if suggestion and suggestion.rejected:continue
        if suggestion and suggestion.expires_at<=now:
            suggestion.write({'a_approved':False,'b_approved':False,'expires_at':now+timedelta(days=14)})
        elif not suggestion:
            confirmations.create({'a_id':a,'b_id':b,'expires_at':now+timedelta(days=14)})


def interest_counts(device,now):
    """Authenticated device's count of distinct confirmed friends per future event."""
    from .friends import public_event
    from collections import Counter
    p=device.partner_id
    if not p or not device.auto_contacts or not device.contact_scan_at or device.contact_scan_at<now-timedelta(days=14):
        return {}
    counts=Counter()
    links=device.env['gl.app.friendship'].sudo().search([('blocked','=',False),'|',('a_id','=',p.id),('b_id','=',p.id)])
    seen=set()
    for rel in links:
        other=rel.other(p)
        if not other or other.id in seen or not rel.permitted(p) or not approved_reciprocal(rel,p,now):
            continue
        seen.add(other.id)
        favorites=contact_devices(device.env,other,now).mapped('favorite_event_ids')
        ids={e.id for e in favorites if public_event(e,now) and e.date_begin>now}
        counts.update(ids)
    return dict(counts)



def manual_share_enabled(p):
    return bool(p and p.gl_friend_share and p.gl_friend_favorites_share)


def manual_relationship(rel,p):
    return bool(not rel.automatic and not rel.blocked and manual_share_enabled(p) and manual_share_enabled(rel.other(p)))


def auto_device_active(device,now):
    return bool(device and device.auto_contacts and device.contact_scan_at and device.contact_scan_at>=now-timedelta(days=14)
                and device.last_seen>=now-timedelta(days=14))


def share_modes(rel,p,now,device=None):
    """Manual and automatic permissions are independent; never trust a Phone Hint as proof."""
    from .preorder import settings
    c=settings(rel.env)
    if not c or not c.friends_enabled or not rel.permitted(p):
        return False,False
    if device is not None and device.partner_id!=p:
        return False,False
    manual=manual_relationship(rel,p)
    auto=(device is None or auto_device_active(device,now)) and approved_reciprocal(rel,p,now)
    return manual,auto


def shared_favorite_events(rel,p,now,device=None):
    """Union across authorized paths, but never leak a contact-only share to a manual-only recipient."""
    manual,auto=share_modes(rel,p,now,device)
    env=rel.env
    result=env['event.event'].sudo().browse()
    other=rel.other(p)
    if manual:
        result |= env['gl.app.visit.device'].sudo().search([
            ('partner_id','=',other.id),('manual_favorite_sync_at','>=',now-timedelta(days=14)),
            ('last_seen','>=',now-timedelta(days=14))]).mapped('manual_favorite_event_ids')
    if auto:
        result |= contact_devices(env,other,now).mapped('favorite_event_ids')
    return result


def shared_interest_by_friend(device,now):
    """Single authorization path for badge totals and on-demand names."""
    p=device.partner_id
    if not p:return
    seen=set()
    links=device.env['gl.app.friendship'].sudo().search([('blocked','=',False),'|',('a_id','=',p.id),('b_id','=',p.id)])
    for rel in links:
        other=rel.other(p)
        if not other or other.id==p.id or other.id in seen:continue
        seen.add(other.id)
        yield other,shared_favorite_events(rel,p,now,device)


def combined_interest_counts(device,now):
    """Distinct confirmed friend count across both approved paths for this authenticated device."""
    from .friends import public_event
    from collections import Counter
    counts=Counter()
    for other,events in shared_interest_by_friend(device,now):
        counts.update({e.id for e in events if public_event(e,now) and e.date_begin>now})
    return dict(counts)


def interested_friend_names(device,event,now):
    """Return display names only, for the selected public future event and consenting friends."""
    from .friends import public_event
    if not event or not public_event(event,now) or event.date_begin<=now:
        return []
    names=[]
    for other,events in shared_interest_by_friend(device,now):
        if any(e.id==event.id for e in events):
            names.append(other.name or '')
    return sorted(names,key=str.casefold)


def clear_manual_favorites(env,p):
    env['gl.app.visit.device'].sudo().search([('partner_id','=',p.id)]).write({
        'manual_favorite_event_ids':[(5,0,0)],'manual_favorite_sync_at':False})

def record_new_friend_bookmarks(device,events,previous,initialized,now):
    """The first snapshot is a baseline, never a set of new notifications.
    Do not re-date the same bookmark when another device or share mode syncs.
    Called under the community advisory lock before writing the snapshot.
    """
    new_ids=set(events.ids)-set(previous)
    if not initialized or not new_ids:return
    env=device.env
    manual=env['gl.app.visit.device'].sudo().search([
        ('partner_id','=',device.partner_id.id),
        ('manual_favorite_sync_at','>=',now-timedelta(days=14)),
        ('last_seen','>=',now-timedelta(days=14))])
    new_ids-=set(manual.mapped('manual_favorite_event_ids').ids)
    new_ids-=set(contact_devices(env,device.partner_id,now).mapped('favorite_event_ids').ids)
    model=env['gl.app.friend.bookmark'].sudo()
    for eid in new_ids:
        old=model.search([('partner_id','=',device.partner_id.id),('event_id','=',eid)],limit=1)
        if old:old.added_at=now
        else:model.create({'partner_id':device.partner_id.id,'event_id':eid,'added_at':now})


def trigger_community(env):
    # Queue after transaction commit; no FCM HTTP calls in the app request.
    cron=env.ref('gl_app_manager.cron_community_delivery',raise_if_not_found=False)
    if cron:
        cron=cron.sudo()
        if cron.active:cron._trigger()
