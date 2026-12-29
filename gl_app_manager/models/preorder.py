import json
import logging
from datetime import timedelta
import requests
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from .preorder_bars import bar_menus, order_bar_name, ready_text

_logger=logging.getLogger(__name__)


def settings(env):
    return env['gl.app.settings'].sudo().search([],order='id',limit=1)


def ticket_domain(partner=None, event=None, checked=False):
    # Standard purchases belong to their exact payer; gifts belong only
    # to the accepting account, regardless of the native sale order payer.
    domain=[('active','=',True),('state','in',['done'] if checked else ['open','done']),
        '|','&',('gl_gift_order_id','=',False),'&',('sale_status','in',['sold','free']),
            '|',('sale_order_id.state','=','sale'),'&',('sale_order_id','=',False),('sale_status','=','free'),
        '&',('gl_gift_order_id.state','=','sale'),('gl_gift_order_id.gl_gift_recipient_id','!=',False)]
    if partner:
        domain += ['|','&',('gl_gift_order_id','=',False),'|',('sale_order_id.partner_id','=',partner.id),
            '&',('sale_order_id','=',False),('partner_id','=',partner.id),
            ('gl_gift_order_id.gl_gift_recipient_id','=',partner.id)]
    if event:domain.append(('event_id','=',event.id))
    return domain


def paid_amount(txs,currency,allow_test=False):
    return sum((-abs(t.amount) if t.operation=='refund' else t.amount) for t in txs if t.state=='done' and t.operation!='validation' and t.currency_id==currency and (allow_test or t.is_live))


SLOTS = {
    'before': 'Vor der Veranstaltung',
    'pause': 'Für die Pause',
    'during': 'Jetzt / während der Veranstaltung',
}


def slot_end(event, slot, cfg):
    """Last permitted instant is exclusive, including the final event boundary."""
    if not (cfg and cfg.preorder_enabled and event.active and event.kanban_state!='cancel'
            and not event.is_multi_slots and event.date_begin and event.date_end):
        return None
    if slot=='before':
        return min(event.date_begin,event.date_end)
    policy=event.gl_preorder_during or 'inherit'
    during=policy=='allow' or (policy=='inherit' and cfg.preorder_during_enabled)
    if slot=='pause' and event.gl_preorder_break:
        return min(event.gl_preorder_break,event.date_end) if during else min(event.date_begin,event.date_end)
    if slot=='during' and during:
        return event.date_end
    return None


def slot_open(event,slot,now,cfg):
    end=slot_end(event,slot,cfg)
    if not end or now>=end or (event.gl_preorder_open_from and now<event.gl_preorder_open_from):
        return False
    # Orders placed months ahead may target entry or the planned intermission.
    # Immediate collection is only offered while the event is actually running.
    return slot!='during' or now>=event.date_begin


def available_slots(event,now,cfg):
    return [(key,label) for key,label in SLOTS.items() if slot_open(event,key,now,cfg)]


class Settings(models.Model):
    _inherit='gl.app.settings'
    arrival_push_enabled=fields.Boolean(default=False,string='Anreise-Push 3 Stunden vor Beginn')
    arrival_push_title=fields.Char(default='Navigation zu Groundlift',required=True)
    arrival_push_body=fields.Text(default='{title} – Anreise & Parken',required=True)
    preorder_enabled=fields.Boolean(default=False,string='Getränke-/Snack-Vorbestellung aktivieren')
    preorder_during_enabled=fields.Boolean(default=True,string='Bestellungen während laufender Veranstaltungen',help='Standard für Events ohne abweichende Einstellung. Nur bis Veranstaltungsende.')
    preorder_push_enabled=fields.Boolean(default=False,string='Vorbestell-Push 2 Stunden vor Beginn')
    preorder_push_title=fields.Char(default='Getränk vorbestellen',required=True)
    preorder_push_body=fields.Text(default='Bestelle jetzt für {title}.',required=True)
    preorder_ready_push=fields.Boolean(default=True,string='Abholbereit-Push aktivieren')
    preorder_ready_title=fields.Char(default='Deine Bestellung ist abholbereit',required=True)
    preorder_ready_body=fields.Text(default='Abholung: {bar} · Bestellung {number} · {title}',required=True)

    @api.constrains('arrival_push_title','arrival_push_body','preorder_push_title','preorder_push_body','preorder_ready_title','preorder_ready_body')
    def _check_visit_templates(self):
        for r in self:
            for k in ('arrival_push','preorder_push','preorder_ready'):
                title=r[k+'_title'] or '';body=r[k+'_body'] or ''
                if not title.strip() or not body.strip() or len(title)>120 or len(body)>500:
                    raise ValidationError('Push-Titel: 1–120 Zeichen; Nachricht: 1–500 Zeichen.')


class Content(models.Model):
    _inherit='gl.app.content'
    kind=fields.Selection(selection_add=[('home_tile','Startseiten-Kachel / Special')],ondelete={'home_tile':'set default'})
    home_target=fields.Selection([('detail','Information / Link'),('events','Events'),('cinema','Kino'),('live','Mediathek / Live'),('tickets','Tickets'),('voucher','Gutscheine')],default='detail',required=True,string='Kachel-Ziel')
    def _public_data(self):
        data=super()._public_data()
        if self.kind=='home_tile': data['home_target']=self.home_target
        return data


class Event(models.Model):
    _inherit='event.event'
    gl_arrival_push_excluded=fields.Boolean(string='Keine Anreise-Erinnerung')
    gl_preorder_products=fields.Many2many('product.product','gl_event_preorder_product_rel','event_id','product_id',string='App-Vorbestellprodukte',domain="[('sale_ok','=',True),('type','=','consu')]")
    gl_preorder_open_from=fields.Datetime(string='Vorbestellbar ab (optional)',help='Leer: unmittelbar nach der Ticketbuchung. Die 2-Stunden-Erinnerung bleibt davon unabhängig.')
    gl_preorder_during=fields.Selection([('inherit','Globale Einstellung'),('allow','Erlauben'),('deny','Nicht erlauben')],default='inherit',required=True,string='Bestellungen während der Veranstaltung',help='Erlaubt neue Bestellungen ab Beginn bis Veranstaltungsende (auch für eine noch bevorstehende Pause). Bereits bezahlte Vorbestellungen bleiben gültig.')
    gl_preorder_break=fields.Datetime(string='Pause: Beginn',help='Optional. Bis zu diesem Zeitpunkt können Kunden für die Pause bestellen.')
    gl_preorder_break_prepare=fields.Datetime(string='Pause: Zubereitung ab',help='Optionaler früherer Zubereitungszeitpunkt. Ohne Angabe beginnt die Zubereitung zum Pausenbeginn.')
    gl_preorder_push_excluded=fields.Boolean(string='Keine Vorbestell-Erinnerung')
    @api.constrains('gl_preorder_break','gl_preorder_break_prepare','gl_preorder_open_from','date_begin','date_end')
    def _check_gl_preorder_break(self):
        for r in self:
            if r.gl_preorder_open_from and r.date_end and r.gl_preorder_open_from>=r.date_end:
                raise ValidationError('Der Bestellstart muss vor dem Veranstaltungsende liegen.')
            if r.gl_preorder_break and (not r.date_begin or not r.date_end or not r.date_begin<r.gl_preorder_break<r.date_end):
                raise ValidationError('Die Pause muss zwischen Veranstaltungsbeginn und -ende liegen.')
            if r.gl_preorder_break_prepare and (not r.gl_preorder_break or not r.date_begin<=r.gl_preorder_break_prepare<=r.gl_preorder_break):
                raise ValidationError('Zubereitung für die Pause muss zwischen Veranstaltungsbeginn und Pausenbeginn liegen.')


class Order(models.Model):
    _inherit='sale.order'
    gl_preorder_event_id=fields.Many2one('event.event',index=True,copy=False,ondelete='restrict',readonly=True)
    gl_preorder_slot=fields.Selection([('before','Vor der Veranstaltung'),('pause','Pause'),('during','Während der Veranstaltung')],copy=False,readonly=True)
    gl_preorder_number=fields.Char(copy=False,readonly=True,index=True)
    gl_preorder_ready=fields.Boolean(copy=False,readonly=True)
    gl_preorder_ready_at=fields.Datetime(copy=False,readonly=True)
    gl_preorder_collected_at=fields.Datetime(copy=False,readonly=True)
    _gl_preorder_number_unique=models.Constraint('UNIQUE(gl_preorder_event_id,gl_preorder_number)','Abholnummer bereits vergeben.')

    def _gl_preorder_paid(self):
        self.ensure_one()
        if not self.gl_preorder_event_id or not self.gl_preorder_number or self.state!='sale' or self.amount_total<=0:return False
        lines=self.order_line.filtered(lambda l:not l.display_type and not l.is_downpayment)
        if not lines or any(l.product_uom_qty<=0 for l in lines):return False
        allow_test=self.env['ir.config_parameter'].sudo().get_param('gl_app.preorder_allow_test_payments','0')=='1'
        txs=self.transaction_ids
        txs |= txs.mapped('child_transaction_ids').filtered(lambda t:t.operation=='refund')
        if self.invoice_ids.filtered(lambda m:m.state=='posted' and m.move_type=='out_refund'):return False
        return self.currency_id.compare_amounts(paid_amount(txs,self.currency_id,allow_test),self.amount_total)>=0

    def _gl_preorder_preparable(self,now=None):
        self.ensure_one(); now=now or fields.Datetime.now(); event=self.gl_preorder_event_id
        if not event or not event.active or event.kanban_state=='cancel' or not event.date_end or now>=event.date_end or not self._gl_preorder_paid():return False
        if self.gl_preorder_slot=='pause' and (not event.gl_preorder_break or now<(event.gl_preorder_break_prepare or event.gl_preorder_break)):return False
        if self.gl_preorder_slot=='during' and (not event.date_begin or now<event.date_begin):return False
        if self.gl_preorder_slot not in SLOTS:return False
        return bool(self.env['event.registration'].sudo().search(ticket_domain(self.partner_id,event,checked=True)).filtered(lambda r:r._gl_gift_ticket_valid()))


class VisitDevice(models.Model):
    _name='gl.app.visit.device'
    _description='App-Gerät für persönliche Event- und Abholhinweise'
    _rec_name='partner_id'
    secret_hash=fields.Char(required=True,index=True,copy=False)
    token=fields.Char(copy=False,index=True)
    partner_id=fields.Many2one('res.partner',ondelete='cascade',index=True,copy=False)
    pairing_hash=fields.Char(index=True,copy=False)
    pairing_proof_hash=fields.Char(copy=False,groups='base.group_system')
    pairing_until=fields.Datetime(copy=False)
    last_seen=fields.Datetime(required=True,index=True)
    arrival=fields.Boolean(default=False)
    preorder=fields.Boolean(default=False)
    ready=fields.Boolean(default=False)
    _unique_secret=models.Constraint('UNIQUE(secret_hash)','Gerät bereits vorhanden.')


class VisitDelivery(models.Model):
    _name='gl.app.visit.delivery'
    _description='Persönliche Push-Versandhistorie'
    event_id=fields.Many2one('event.event',required=True,ondelete='cascade',index=True)
    device_id=fields.Many2one('gl.app.visit.device',required=True,ondelete='cascade',index=True)
    key=fields.Char(required=True,index=True)
    state=fields.Selection([('sending','Versand unklar'),('sent','An FCM übergeben'),('error','Fehler')],default='sending',required=True)
    attempts=fields.Integer(default=1,readonly=True,string='Versandversuche')
    error_detail=fields.Char(readonly=True,string='Versanddiagnose')
    _unique_key=models.Constraint('UNIQUE(device_id,event_id,key)','Nachricht bereits angelegt.')

    @api.model
    def _send_visit(self,community_only=False):
        cfg=settings(self.env); now=fields.Datetime.now()
        dev=self.env['gl.app.visit.device'].sudo(); ledger=self.sudo()
        if not cfg or not cfg.push:return
        if community_only:
            if not cfg.friends_enabled:return
        elif not (cfg.arrival_push_enabled or cfg.preorder_enabled and (cfg.preorder_push_enabled or cfg.preorder_ready_push)):return
        params=self.env['ir.config_parameter'].sudo(); project=params.get_param('gl_app.firebase_project'); raw=params.get_param('gl_app.firebase_service_account')
        if not project or not raw:
            _logger.warning('Groundlift personal push: Firebase project or service account missing')
            return
        try:
            from google.oauth2 import service_account
            from google.auth.transport.requests import Request
            creds=service_account.Credentials.from_service_account_info(json.loads(raw),scopes=['https://www.googleapis.com/auth/firebase.messaging']);creds.refresh(Request())
        except Exception:
            _logger.warning('Groundlift personal push: Firebase authentication failed (configuration / google-auth)')
            return
        # At most 100 sends per run; retry explicitly rejected community pushes only. Never retry ambiguous sends.
        remaining=100
        def send(event,partner_ids,key,flag,title,body,data,ttl,require_auto=False,validate=None,validate_device=None):
            nonlocal remaining
            if not partner_ids or remaining<=0:return
            devices=dev.search([('partner_id','in',partner_ids),('last_seen','>=',now-timedelta(days=90)),(flag,'=',True),('token','!=',False)])
            history=ledger.search([('event_id','=',event.id),('key','=',key),('device_id','in',devices.ids)])
            def retryable(r):
                return community_only and r.state=='error' and r.attempts<3 and r.write_date and r.write_date<=now-timedelta(minutes=2)
            already=history.filtered(lambda r:not retryable(r)).mapped('device_id')
            for d in devices-already:
                if remaining<=0:return
                self.env.cr.execute('SELECT id FROM gl_app_visit_device WHERE id=%s FOR UPDATE SKIP LOCKED',(d.id,))
                if not self.env.cr.fetchone():continue
                d.invalidate_recordset()
                if not d[flag] or d.partner_id.id not in partner_ids or not d.token or require_auto and not d.auto_contacts:continue
                if validate and not validate():continue
                if validate_device and not validate_device(d):continue
                row=ledger.search([('event_id','=',event.id),('device_id','=',d.id),('key','=',key)],limit=1)
                if row:
                    row.invalidate_recordset()
                    if not retryable(row):continue
                    row.write({'state':'sending','attempts':row.attempts+1,'error_detail':False})
                else:
                    row=ledger.create({'event_id':event.id,'device_id':d.id,'key':key})
                remaining-=1
                token=d.token
                self.env.flush_all();self.env.cr.commit()
                try:
                    resp=requests.post(f'https://fcm.googleapis.com/v1/projects/{project}/messages:send',headers={'Authorization':'Bearer '+creds.token},json={'message':{'token':token,'notification':{'title':title,'body':body},'data':data,'android':{'priority':'HIGH','ttl':f'{max(0,int(ttl))}s'}}},timeout=10)
                    row.write({'state':'sent' if resp.ok else 'error',
                               'error_detail':False if resp.ok else 'FCM HTTP %s' % resp.status_code})
                    if resp.status_code==404 and 'UNREGISTERED' in resp.text and d.exists() and d.token==token:d.token=False
                except requests.RequestException:row.error_detail='Netzwerkfehler – Zustellung unklar'
                self.env.flush_all();self.env.cr.commit()
        if community_only:
            for e,rel,recipient,friend,kind in self.env['gl.app.friendship'].sudo()._notification_candidates(now,cfg):
                if remaining<=0:break
                # Check permissions again after each FCM transaction commit.
                if not rel.exists():continue
                rel.invalidate_recordset();recipient.invalidate_recordset();friend.invalidate_recordset()
                if not rel.signal_allowed(recipient,e,kind,fields.Datetime.now()):continue
                # A new device must see current interests but never receive their backlog.
                from .friends import friend_push_is_new,own_attendance
                occurred_at=None
                if kind=='friend_interest':
                    clock=self.env['gl.app.friend.bookmark'].sudo().search([('partner_id','=',friend.id),('event_id','=',e.id)],limit=1)
                    occurred_at=clock.added_at if clock else None
                elif kind=='friend_plan':
                    dates=[d for d in own_attendance(self.env,friend,e).mapped('create_date') if d]
                    occurred_at=min(dates) if dates else None
                if kind in ('friend_interest','friend_plan') and not occurred_at:continue
                def format_msg(s):return (s or '').replace('{friend}',friend.name or '').replace('{event}',e.name or '')
                title={'friend_join':cfg.friends_join_title,'friend_interest':cfg.friends_interest_title,'friend_plan':cfg.friends_plan_title,'friend_gift':cfg.friends_gift_title}[kind]
                # Do not evaluate ticket lookups for bookmark notifications.
                body={'friend_join':cfg.friends_join_body,'friend_interest':cfg.friends_interest_body,'friend_plan':cfg.friends_plan_body,'friend_gift':cfg.friends_gift_body}[kind]
                if kind=='friend_gift':
                    from .friends import own_attendance
                    if own_attendance(self.env,friend,e,True):body=cfg.friends_gift_arrival_body
                send(e,[recipient.id],f'{kind}-{rel.id}-{recipient.id}',kind,format_msg(title),format_msg(body),{'category':kind,'relation_id':str(rel.id),'event_id':str(e.id)},min(3600,max(0,(e.date_end-now).total_seconds())),require_auto=rel.automatic and kind not in ('friend_interest','friend_plan'),validate=lambda:rel.exists() and rel.signal_allowed(recipient,e,kind,fields.Datetime.now()),validate_device=lambda d:rel.signal_allowed(recipient,e,kind,fields.Datetime.now(),device=d) and friend_push_is_new(d,kind,occurred_at,rel.create_date))
            return
        regs=self.env['event.registration'].sudo()
        events=self.env['event.event'].sudo().search([('active','=',True),('kanban_state','!=','cancel'),('is_multi_slots','=',False),('date_begin','>',now),('date_begin','<=',now+timedelta(hours=3)),('date_end','>',now)])
        for event in events:
            if remaining<=0:break
            dt=(event.date_begin-now).total_seconds()
            buyers=list({p.id for r in regs.search(ticket_domain(event=event)) if r._gl_gift_ticket_valid() and (p:=(r.gl_gift_order_id.gl_gift_recipient_id if r.gl_gift_order_id else (r.sale_order_id.partner_id or r.partner_id)))})
            # No stale reminder: allow a 30-minute scheduler recovery window.
            if cfg.arrival_push_enabled and not event.gl_arrival_push_excluded and 9000<dt<=10800:
                send(event,buyers,'arrival','arrival',cfg.arrival_push_title.replace('{title}',event.name),cfg.arrival_push_body.replace('{title}',event.name),{'category':'arrival','event_id':str(event.id)},dt)
            if cfg.preorder_enabled and cfg.preorder_push_enabled and bar_menus(event) and available_slots(event,now,cfg) and not event.gl_preorder_push_excluded and 5400<dt<=7200:
                send(event,buyers,'preorder','preorder',cfg.preorder_push_title.replace('{title}',event.name),cfg.preorder_push_body.replace('{title}',event.name),{'category':'preorder','event_id':str(event.id)},dt)
        if cfg.preorder_enabled and cfg.preorder_ready_push and remaining>0:
            orders=self.env['sale.order'].sudo().search([('gl_preorder_event_id','!=',False),('gl_preorder_ready','=',True),('gl_preorder_collected_at','=',False),('gl_preorder_ready_at','>=',now-timedelta(hours=6)),('gl_preorder_event_id.date_end','>',now),('state','=','sale')],order='gl_preorder_ready_at desc',limit=500)
            for o in orders:
                if remaining<=0:break
                if not o._gl_preorder_preparable(now):continue
                event=o.gl_preorder_event_id; bar=order_bar_name(o)
                fmt=lambda s,append=False:ready_text(s,event.name,o.gl_preorder_number,bar,append)
                send(event,[o.partner_id.id],f'ready-{o.id}','ready',fmt(cfg.preorder_ready_title),fmt(cfg.preorder_ready_body,True),{'category':'preorder_ready','event_id':str(event.id),'order_id':str(o.id)},max(0,(event.date_end-now).total_seconds()))

        if cfg.preorder_enabled and cfg.preorder_ready_push and remaining>0:
            pickups=self.env['gl.app.credit.pickup'].sudo().search([('gl_preorder_ready','=',True),('gl_preorder_collected_at','=',False),('gl_preorder_ready_at','>=',now-timedelta(hours=6)),('gl_preorder_event_id.date_end','>',now)],limit=500)
            for o in pickups:
                if remaining<=0:break
                if not o._gl_preorder_preparable(now):continue
                e=o.gl_preorder_event_id;bar=order_bar_name(o)
                send(e,[o.partner_id.id],f'credit-ready-{o.id}','ready',ready_text(cfg.preorder_ready_title,e.name,o.gl_preorder_number,bar),ready_text(cfg.preorder_ready_body,e.name,o.gl_preorder_number,bar,True),{'category':'credit_ready','pickup_id':str(o.id)},max(0,(e.date_end-now).total_seconds()))

    @api.model
    def _purge_visit(self):
        now=fields.Datetime.now()
        self.env['gl.app.visit.device'].sudo().search([('last_seen','<',now-timedelta(days=90))],limit=10000).unlink()
        self.sudo().search([('create_date','<',now-timedelta(days=90)),('event_id.date_end','<',now)],limit=10000).unlink()
        self.env['gl.app.friend.invite']._purge_expired()
        self.env['gl.app.friend.bookmark'].sudo().search([('event_id.date_end','<',now)],limit=10000).unlink()
        self.env['gl.app.contact.match']._purge_expired()
        self.env['gl.app.contact.verification']._purge_expired()
        self.env['gl.app.contact.confirmation']._purge_expired()
        self.env['gl.app.visit.device'].sudo().search([('manual_favorite_sync_at','<',now-timedelta(days=14))],limit=10000).write({'manual_favorite_event_ids':[(5,0,0)],'manual_favorite_sync_at':False})
        self.env['gl.app.visit.device'].sudo().search([('contact_scan_at','<',now-timedelta(days=14))],limit=10000).write({'auto_contacts':False,'contact_partner_ids':[(5,0,0)],'favorite_event_ids':[(5,0,0)],'contact_scan_at':False})
