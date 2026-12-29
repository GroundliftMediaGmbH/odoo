"""Mutual, revocable friendship. Address book data never reaches Odoo."""
import hashlib
from datetime import timedelta
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from .preorder import settings, ticket_domain
from .preorder_bars import bar_menus

def digest(token):return hashlib.sha256(token.encode()).hexdigest()

def norm(value):return ' '.join((value or '').strip().casefold().split())

def self_registration(r,p):
    # A purchaser may have bought tickets for other people. Never infer their
    # attendance from a group order or from a name alone.
    return bool(r._gl_gift_ticket_valid() and r.partner_id==p and norm(p.email) and norm(r.email)==norm(p.email) and norm(r.name)==norm(p.name))

def own_attendance(env,p,e,checked=False):
    return env['event.registration'].sudo().search(ticket_domain(p,e,checked=checked)).filtered(lambda r:self_registration(r,p))

def public_event(e,now):
    return bool(e.active and e.kanban_state!='cancel' and e.website_published and e.website_visibility=='public' and not e.is_multi_slots and e.date_begin and e.date_end and e.date_end>now)

def friend_offers(env,e,now):
    c=settings(env)
    if not c or not c.gift_enabled:return env['gl.app.gift.offer'].sudo().browse()
    company=e.company_id or env.company
    menus=bar_menus(e)
    return env['gl.app.gift.offer'].sudo().search([('kind','=','bar'),('company_id','=',company.id)]).filtered(lambda o:o._gl_available(now) and any(o.bar_id==bar and o.product_id in items for bar,items in menus))

class FriendSettings(models.Model):
    _inherit='gl.app.settings'
    friends_enabled=fields.Boolean(default=True,string='Freunde-Funktion aktiv')
    friends_interest_title=fields.Char(default='Deine Crew hat was vor!')
    friends_interest_body=fields.Char(default='{friend} hat sich {event} gemerkt. Auch Lust?')
    friends_plan_title=fields.Char(default='Zusammen zu Groundlift!')
    friends_plan_body=fields.Char(default='{friend} hat ein Ticket für {event} – komm mit!')
    friends_join_title=fields.Char(default='Deine Crew ist da!')
    friends_join_body=fields.Char(default='{friend} ist bei {event} – komm dazu!')
    friends_gift_title=fields.Char(default='Eine Runde für deine Crew?')
    friends_gift_body=fields.Char(default='{friend} ist gleich bei {event} – spendier einen Drink!')
    friends_gift_arrival_body=fields.Char(default='{friend} ist bei {event} – spendier einen Drink!')
    friends_gift_minutes=fields.Integer(default=60)
    @api.constrains('friends_gift_minutes')
    def _check_friend_minutes(self):
        for c in self:
            if not 1<=c.friends_gift_minutes<=180:raise ValidationError('Der Vorlauf muss zwischen 1 und 180 Minuten liegen.')

class Partner(models.Model):
    _inherit='res.partner'
    gl_friend_share=fields.Boolean(default=False,copy=False,groups='base.group_system')
    gl_friend_favorites_share=fields.Boolean(default=False,copy=False,groups='base.group_system',string='Merkliste und Ticketpläne mit bestätigten Freunden teilen')

class Device(models.Model):
    _inherit='gl.app.visit.device'
    friend_join=fields.Boolean(default=False)
    friend_gift=fields.Boolean(default=False)
    friend_interest=fields.Boolean(default=False)
    friend_plan=fields.Boolean(default=False)
    friend_interest_since=fields.Datetime(copy=False,readonly=True)
    friend_plan_since=fields.Datetime(copy=False,readonly=True)
    auto_contacts=fields.Boolean(default=False)
    contact_scan_at=fields.Datetime(copy=False)
    contact_partner_ids=fields.Many2many('res.partner','gl_app_device_contact_rel','device_id','partner_id',copy=False,groups='base.group_system')
    last_favorite_sync_at=fields.Datetime(copy=False,readonly=True,string='Merkliste synchronisiert')
    has_push_token=fields.Boolean(compute='_compute_has_push_token',string='Push-Token vorhanden')

    @api.depends('token')
    def _compute_has_push_token(self):
        for row in self:
            row.has_push_token=bool(row.token)

    manual_favorite_event_ids=fields.Many2many('event.event','gl_app_device_manual_favorite_rel','device_id','event_id',copy=False,groups='base.group_system',string='Merkliste (Einladungen)')
    manual_favorite_sync_at=fields.Datetime(copy=False,readonly=True,string='Merkliste (Einladungen) synchronisiert')
    manual_favorites_enabled=fields.Boolean(compute='_compute_manual_favorites_enabled',string='Freigabe per Einladung')

    @api.depends('partner_id.gl_friend_share','partner_id.gl_friend_favorites_share')
    def _compute_manual_favorites_enabled(self):
        for row in self:
            row.manual_favorites_enabled=bool(row.partner_id.gl_friend_share and row.partner_id.gl_friend_favorites_share)

    favorite_event_ids=fields.Many2many('event.event','gl_app_device_favorite_rel','device_id','event_id',copy=False,groups='base.group_system')

class FriendBookmark(models.Model):
    _name='gl.app.friend.bookmark'
    _description='Zeitpunkt einer neu hinzugefügten App-Merkliste'
    partner_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    event_id=fields.Many2one('event.event',required=True,index=True,ondelete='cascade')
    added_at=fields.Datetime(required=True)
    _unique_pair=models.Constraint('UNIQUE(partner_id,event_id)','Merkliste bereits erfasst.')


def friend_push_watermarks(row,vals,now):
    """Start a new notification window on enablement, binding or token recovery."""
    for flag in ('friend_interest','friend_plan'):
        field=flag+'_since'
        on=vals.get(flag,bool(row and row[flag]))
        if not on or not vals.get('token'):
            vals[field]=False
        elif not row or not row[flag] or not row.token or not row[field]:
            vals[field]=now
    return vals


def friend_push_is_new(device,kind,occurred_at,relationship_created=None):
    if kind not in ('friend_interest','friend_plan'):return True
    cutoff=device[kind+'_since']
    return bool(cutoff and occurred_at and occurred_at>cutoff and
                (not relationship_created or occurred_at>relationship_created))


class Friendship(models.Model):
    _name='gl.app.friendship'
    _description='Freiwillig bestätigte App-Freundschaft'
    a_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    b_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    automatic=fields.Boolean(default=False)
    contact_confirmed=fields.Boolean(default=False,copy=False)
    blocked=fields.Boolean(default=False)
    _unique_pair=models.Constraint('UNIQUE(a_id,b_id)','Freundschaft besteht bereits.')
    _ordered_pair=models.Constraint('CHECK(a_id < b_id)','Ungültige Freundschaft.')

    def other(self,p):
        self.ensure_one()
        return self.b_id if self.a_id==p else self.a_id if self.b_id==p else self.env['res.partner'].browse()

    def permitted(self,p):
        other=self.other(p)
        if not other or self.blocked:return False
        if self.automatic:
            from .contact_discovery import approved_reciprocal
            return approved_reciprocal(self,p,fields.Datetime.now())
        return bool(p.gl_friend_share and other.gl_friend_share)

    def signal_allowed(self,recipient,e,kind,now,device=None):
        if not self.permitted(recipient) or not public_event(e,now):return False
        friend=self.other(recipient)
        if kind in ('friend_interest','friend_plan'):
            from .contact_discovery import share_modes,shared_favorite_events
            if not any(share_modes(self,recipient,now,device)) or e.date_begin<=now:return False
            if kind=='friend_plan':return bool(own_attendance(self.env,friend,e))
            return e in shared_favorite_events(self,recipient,now,device)
        if kind=='friend_join':return bool(own_attendance(self.env,friend,e,True))
        if kind=='friend_gift':return bool(own_attendance(self.env,friend,e) and (own_attendance(self.env,friend,e,True) or now<e.date_begin<=now+timedelta(minutes=max(1,min(180,settings(self.env).friends_gift_minutes or 60)))) and friend_offers(self.env,e,now))
        return False

    @api.model
    def _notification_candidates(self,now,cfg):
        if not cfg.friends_enabled:return
        links=self.sudo().search([('blocked','=',False)])
        # Bookmarks are independent of ticket sales, and get processed first.
        from .contact_discovery import share_modes,shared_favorite_events
        for rel in links:
            for recipient,friend in ((rel.a_id,rel.b_id),(rel.b_id,rel.a_id)):
                for e in shared_favorite_events(rel,recipient,now):
                    if rel.signal_allowed(recipient,e,'friend_interest',now):
                        yield e,rel,recipient,friend,'friend_interest'
        horizon=now+timedelta(minutes=max(1,min(180,cfg.friends_gift_minutes or 60)))
        events=self.env['event.event'].sudo().search([('active','=',True),('kanban_state','!=','cancel'),('website_published','=',True),('website_visibility','=','public'),('date_begin','<=',horizon),('date_end','>',now),('is_multi_slots','=',False)])
        for e in events:
            if not public_event(e,now):continue
            for rel in links:
                if not rel.exists():continue
                for recipient,friend in ((rel.a_id,rel.b_id),(rel.b_id,rel.a_id)):
                    if not rel.permitted(recipient):continue
                    checked=bool(own_attendance(self.env,friend,e,True))
                    if friend_offers(self.env,e,now) and (checked or (now<e.date_begin<=horizon and own_attendance(self.env,friend,e))):
                        yield e,rel,recipient,friend,'friend_gift'
                    if checked and rel.automatic:
                        yield e,rel,recipient,friend,'friend_join'
                    elif checked and not self.env['event.registration'].sudo().search_count(ticket_domain(recipient,e),limit=1):
                        # Don't advertise sold-out events.
                        from .gift_catalog import catalog_pairs
                        websites=self.env['website'].sudo().search([('company_id','=',(e.company_id or self.env.company).id)],limit=1)
                        website=e.website_id or websites
                        if website and catalog_pairs(e,website,now):yield e,rel,recipient,friend,'friend_join'

        # Booked and bookmarked public future events, independently of the
        # short arrival/gift window. Query only relevant event IDs per friend.
        for rel in links:
            for recipient,friend in ((rel.a_id,rel.b_id),(rel.b_id,rel.a_id)):
                if not any(share_modes(rel,recipient,now)):continue
                booked=self.env['event.registration'].sudo().search(ticket_domain(friend)).filtered(lambda r:self_registration(r,friend)).mapped('event_id')
                for e in booked.filtered(lambda e:public_event(e,now) and e.date_begin>now):
                    kind='friend_plan'
                    if not rel.signal_allowed(recipient,e,kind,now):continue
                    yield e,rel,recipient,friend,kind

class FriendInvite(models.Model):
    _name='gl.app.friend.invite'
    _description='Einmalige Einladung zur App-Freundschaft'
    partner_id=fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    token_hash=fields.Char(required=True,index=True)
    valid_until=fields.Datetime(required=True)
    _unique_token=models.Constraint('UNIQUE(token_hash)','Einladung existiert.')
    @api.model
    def _purge_expired(self):
        self.sudo().search([('valid_until','<=',fields.Datetime.now())],limit=10000).unlink()

class DirectGift(models.Model):
    _inherit='sale.order'
    gl_gift_intended_partner_id=fields.Many2one('res.partner',ondelete='restrict',copy=False,readonly=True,groups='base.group_system')
    gl_gift_friendship_id=fields.Many2one('gl.app.friendship',ondelete='set null',copy=False,readonly=True)
    def _gl_deliver_direct_gift(self):
        for o in self:
            if o.gl_gift_kind!='bar' or not o.gl_gift_intended_partner_id or o.gl_gift_recipient_id:continue
            self.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE',(o.id,));o.invalidate_recordset()
            if o.gl_gift_recipient_id or not o._gl_gift_paid():continue
            rel=o.gl_gift_friendship_id
            if rel and rel.permitted(o.partner_id) and rel.other(o.partner_id)==o.gl_gift_intended_partner_id:
                o.write({'gl_gift_recipient_id':o.gl_gift_intended_partner_id.id,'gl_gift_claimed_at':fields.Datetime.now()})
    @api.model
    def _cron_gl_gifts(self):
        super()._cron_gl_gifts()
        self.sudo().search([('gl_gift_kind','=','bar'),('gl_gift_intended_partner_id','!=',False),('gl_gift_recipient_id','=',False),('state','=','sale')],limit=500)._gl_deliver_direct_gift()
