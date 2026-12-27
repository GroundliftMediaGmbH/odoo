import json
import math
import re
import secrets
from datetime import timedelta
from html import escape
from odoo import http, fields, Command
from odoo.http import request
from odoo.exceptions import ValidationError
from werkzeug.exceptions import Forbidden, NotFound, BadRequest
from .location import NO_STORE, reply, local, MAPS
from .moments import hashed, HEX
from .paywall import MediaPayment
from ..models.preorder import settings, ticket_domain, slot_open, slot_end, available_slots, SLOTS
from ..models.preorder_display import DISPLAY_REVISION
from ..models.preorder_bars import bar_menus, menu_for_bar, order_bar_name, next_number, KITCHEN_GROUPS

BASE='/groundlift/app/visit'
API='/groundlift/app/v1/visit/device'

def valid_pairing_proof(expected,proof):
    # Legacy pending codes require the old explicit POST. Automatic pending
    # codes require the independent verifier, with constant-time comparison.
    if not expected:return proof is None
    return isinstance(proof,str) and bool(HEX.fullmatch(proof)) and secrets.compare_digest(expected,hashed(proof))

def esc(s): return escape(str(s or ''),quote=True)
def cfg(): return settings(request.env)
def require_customer():
    if request.env.user._is_public():raise Forbidden()
    return request.env.user.partner_id

def regs(event=None):
    return request.env['event.registration'].sudo().search(ticket_domain(require_customer(),event)).filtered(lambda r:r._gl_gift_ticket_valid())

def owned_event(eid):
    r=request.env['event.event'].sudo().browse(eid).exists()
    if not r or not regs(r):raise NotFound()
    return r

def own_order(oid):
    o=request.env['sale.order'].sudo().browse(oid).exists()
    partner=require_customer()
    if not o or not ((o.gl_preorder_event_id and not o.gl_gift_kind and o.partner_id==partner) or
        (o.gl_gift_pickup_requested and o.gl_gift_kind=='bar' and o.gl_gift_recipient_id==partner)):raise NotFound()
    return o

def html_page(title,body,refresh=False,embedded=False):
    seconds=15 if refresh is True else int(refresh)
    markup='<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>'+esc(title)+'</title><link rel="stylesheet" href="/gl_app_manager/static/src/visit.css?v=19.0.1.11.2">'+('<meta http-equiv="refresh" content="'+str(seconds)+'">' if seconds else '')+'</head><body><main><h1>'+esc(title)+'</h1>'+body+'</main></body></html>'
    # Staff kitchen actions keep operational wording/controls.
    if not request.httprequest.path.startswith(BASE+'/kitchen'):
        from .app_copy import app_markup
        markup=app_markup(markup)
    return request.make_response(markup,headers=NO_STORE+[('Content-Type','text/html; charset=utf-8'),('X-Frame-Options','SAMEORIGIN' if embedded else 'DENY'),('Content-Security-Policy',"default-src 'self'; style-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors "+("'self'" if embedded else "'none'"))])

def csrf():return '<input type="hidden" name="csrf_token" value="'+esc(request.csrf_token())+'">'
def link(href,label):return '<a class="button" href="'+esc(href)+'">'+esc(label)+'</a>'
def form(action,label,body=''):return '<form method="post" action="'+esc(action)+'">'+csrf()+body+'<button type="submit">'+esc(label)+'</button></form>'
def money(amount,currency):return ('{:,.2f}'.format(amount).replace(',','X').replace('.',',').replace('X','.'))+' '+('€' if currency.name=='EUR' else esc(currency.name))
def when(event):return local(event.date_begin).strftime('%d.%m.%Y · %H:%M Uhr') if event.date_begin else ''
def product_price(product,company,partner):
    p=product.with_company(company); taxes=p.taxes_id.filtered(lambda t:t.company_id==company)
    # Match the order's customer fiscal position, not website pricelist; fixed listed price.
    fiscal=request.env['account.fiscal.position'].sudo().with_company(company)._get_fiscal_position(partner)
    if fiscal:taxes=fiscal.map_tax(taxes)
    return company.currency_id.round(taxes.compute_all(p.lst_price,currency=company.currency_id,quantity=1,product=p,partner=partner)['total_included'])

def products(event):
    return any(items for bar,items in bar_menus(event))

def parse_bar_id(value):
    return int(value) if isinstance(value,str) and re.fullmatch(r'[1-9][0-9]{0,9}',value) else None

def pick_menu(event,raw):
    return menu_for_bar(event,parse_bar_id(raw))

def allocate_number(model,event,bar,now):
    from ..models.credits import allocate_pickup_number
    return allocate_pickup_number(model,event,bar,now)

def pickup_label(bar):
    return '<p class="pickup-location"><strong>Abholung: '+esc(bar.name)+'</strong>'+('<br>'+esc(bar.pickup_hint) if bar.pickup_hint else '')+'</p>'

def order_pickup_label(order):
    return '<p class="pickup-location"><strong>Abholung: '+esc(order_bar_name(order))+'</strong>'+('<br>'+esc(order.gl_preorder_bar_hint) if order.gl_preorder_bar_hint else '')+'</p>'


def return_credit_link(o):
    from ..models.credits import can_return_to_credit
    if not can_return_to_credit(o,fields.Datetime.now()):return ''
    if o.company_id!=request.website.company_id:return ''
    kind='pickup' if o._name=='gl.app.credit.pickup' else 'sale'
    return link(BASE+'/credit/return/'+kind+'/'+str(o.id),'Ins Guthaben zurücklegen')


def order_card(o,customer=True,actions=True):
    if getattr(o,'_name',None)=='gl.app.credit.pickup':
        return credit_card(o,customer,actions)
    is_paid=o._gl_preorder_paid()
    credit=customer and o._gl_preorder_is_credit()
    state='Abgeholt' if is_paid and o.gl_preorder_collected_at else 'Guthaben für deinen nächsten Besuch' if credit else 'Deine Bestellung ist abholbereit' if is_paid and o.gl_preorder_ready else 'In Vorbereitung' if customer and is_paid and o._gl_preorder_preparable() else 'Bezahlt' if is_paid else 'Storniert / keine gültige Zahlung' if o.state=='cancel' else 'Zahlung noch nicht bestätigt'
    lines=''.join('<li><strong>'+esc('%g'%l.product_uom_qty)+' ×</strong> '+esc(l.product_id.display_name)+'</li>' for l in o.order_line if not l.display_type and not l.is_downpayment)
    slot=SLOTS.get(o.gl_preorder_slot,'Abholung')
    event_name=o.gl_preorder_event_id.name or 'Geschenk'
    number='' if credit else '<div class="number">'+esc(o.gl_preorder_number)+'</div>'
    notice='<p>Deine Bestellung bleibt gültig – löse sie bei deinem nächsten Besuch ein. Wähle deine Produkte unter Meine Vorbestellungen.</p>' if credit else order_pickup_label(o)
    if not credit and o.gl_preorder_transfer_count:notice+='<p>Aus deiner früheren Bestellung übernommen – bereits bezahlt.</p>'
    return '<article>'+number+'<h2>'+esc(state)+'</h2><p>'+esc(event_name)+' · <span>'+esc(slot)+'</span></p>'+notice+'<ul>'+lines+'</ul><p>'+money(o.amount_total,o.currency_id)+'</p>'+((link(BASE+'/order/'+str(o.id),'Bestellung öffnen')+return_credit_link(o)) if customer and actions else '')+'</article>'

def credit_card(o,customer=True,actions=True):
    counts={}
    for l in o.line_ids:
        p=l.product_id;counts[(p.id,p.display_name)]=counts.get((p.id,p.display_name),0)+l.quantity
    state='Abgeholt' if o.gl_preorder_collected_at else 'Deine Bestellung ist abholbereit' if o.gl_preorder_ready else 'In Vorbereitung' if customer and o._gl_preorder_preparable() else 'Bereits bezahlt'
    lines=''.join('<li><strong>'+str(q)+' ×</strong> '+esc(name)+'</li>' for (_,name),q in counts.items())
    return '<article><div class="number">'+esc(o.gl_preorder_number)+'</div><h2>'+esc(state)+'</h2><p>'+esc(o.gl_preorder_event_id.name)+'</p>'+order_pickup_label(o)+'<ul>'+lines+'</ul>'+ (link(BASE+'/credit/pickup/'+str(o.id),'Bestellung öffnen')+return_credit_link(o) if customer and actions else '')+'</article>'


def credit_html(partner,now):
    from ..models.credits import credit_balance, redemption_events
    balance=credit_balance(request.env,partner,now)
    if not balance:return ''
    totals={}
    for l,q in balance:
        if l.order_id.company_id==request.website.company_id:
            p=l.product_id;totals[p]=totals.get(p,0)+q
    if not totals:return ''
    body='<h2>Dein Guthaben</h2><p>Deine Bestellung bleibt gültig – löse sie bei deinem nächsten Besuch ein.</p>'
    choices=[]
    c=cfg()
    for e in redemption_events(request.env,partner,now):
        if (e.company_id or request.env.company)!=request.website.company_id or not c or not available_slots(e,now,c):continue
        for bar,items in bar_menus(e):
            if any(p in items for p in totals):
                choices.append('<option value="'+str(e.id)+':'+str(bar.id)+'">'+esc(e.name+' · '+bar.name+' · '+when(e))+'</option>')
    fields_html=''
    for p,q in sorted(totals.items(),key=lambda x:x[0].display_name.casefold()):
        fields_html+='<article><label class="credit-choice"><input type="checkbox" name="check_'+str(p.id)+'" value="1"> <strong>'+esc(p.display_name)+'</strong> · '+str(q)+' verfügbar</label><label>Menge <select name="qty_'+str(p.id)+'">'+''.join('<option value="'+str(i)+'">'+str(i)+'</option>' for i in range(1,min(q,40)+1))+'</select></label></article>'
    if not choices:
        return body+''.join('<article>'+str(q)+' × '+esc(p.display_name)+'</article>' for p,q in totals.items())+'<p>Du kannst dein Guthaben bei einer passenden gebuchten Veranstaltung einlösen.</p>'
    return body+form(BASE+'/credit/redeem','Jetzt bestellen',fields_html+'<label>Veranstaltung und Abholort<select name="destination" required>'+''.join(choices)+'</select></label><p>Nur angehakte Produkte werden bestellt. Der Rest bleibt im Guthaben.</p><input type="hidden" name="checkout_key" value="'+secrets.token_hex(32)+'">')


def board_payload(bar,orders):
    from collections import Counter
    orders=[o for o in orders if re.fullmatch(r'[0-9]{4}',o.gl_preorder_number or '')]
    counts=Counter(o.gl_preorder_number for o in orders)
    waiting=[];ready=[]
    for o in orders:
        row={'number':o.gl_preorder_number}
        if counts[o.gl_preorder_number]>1:row['event']=o.gl_preorder_event_id.name or 'Geschenk'
        (ready if o.gl_preorder_ready else waiting).append(row)
    return {'bar':bar.name,'waiting':waiting,'ready':ready}


class Visit(http.Controller):
    @http.route(API,type='http',auth='public',methods=['POST'],csrf=False,sitemap=False,save_session=False)
    def device(self,**kw):
        req=request.httprequest
        if req.mimetype!='application/json' or not req.content_length or req.content_length>8192:return reply({'ok':False},400)
        try:d=json.loads(req.get_data()); secret=d['secret']; action=d['action']
        except (ValueError,TypeError,KeyError):return reply({'ok':False},400)
        if not isinstance(secret,str) or not HEX.fullmatch(secret) or action not in ('pair','sync','stop'):return reply({'ok':False},400)
        dev=request.env['gl.app.visit.device'].sudo(); now=fields.Datetime.now()
        request.env.cr.execute('SELECT pg_try_advisory_xact_lock(%s)',(613728437,))
        if not request.env.cr.fetchone()[0]:return reply({'ok':False},429)
        row=dev.search([('secret_hash','=',hashed(secret))],limit=1)
        if action=='stop':row.unlink();return reply({'ok':True})
        token=d.get('token')
        if token is not None and (not isinstance(token,str) or not 20<=len(token)<=4096 or not re.fullmatch(r'[A-Za-z0-9_:\-\.]+',token)):return reply({'ok':False},400)
        vals={k:d.get(k) is True for k in ('arrival','preorder','ready','friend_join','friend_gift')}
        for k in ('friend_interest','friend_plan'):
            if k in d:vals[k]=d[k] is True
        vals.update(token=token or False,last_seen=now)
        from ..models.friends import friend_push_watermarks
        friend_push_watermarks(row,vals,now)
        if action=='sync':
            if not row:return reply({'ok':False,'paired':False},404)
            # Never move ownership using a token; only explicit authenticated pairing.
            if token and dev.search_count([('token','=',token),('id','!=',row.id),('partner_id','!=',False)],limit=1):return reply({'ok':False},409)
            row.write(vals);return reply({'ok':True,'paired':bool(row.partner_id)})
        if not row and dev.search_count([('create_date','>=',now-timedelta(minutes=1))],limit=100)>=100:return reply({'ok':False},429)
        if row and row.partner_id:return reply({'ok':True,'paired':True})
        code=secrets.token_hex(32)
        proof=secrets.token_hex(32) if d.get('auto_connect') is True else None
        vals.update(secret_hash=hashed(secret),partner_id=False,pairing_hash=hashed(code),pairing_proof_hash=hashed(proof) if proof else False,pairing_until=now+timedelta(minutes=10))
        if row:row.write(vals)
        else:dev.create(vals)
        return reply({'ok':True,'paired':False,'code':code,**({'proof':proof} if proof else {})})

    def _pending_device(self,code):
        if not isinstance(code,str) or not HEX.fullmatch(code):raise NotFound()
        dev=request.env['gl.app.visit.device'].sudo()
        row=dev.search([('pairing_hash','=',hashed(code)),('pairing_until','>',fields.Datetime.now()),('partner_id','=',False)],limit=1)
        if not row:raise NotFound()
        return dev,row

    def _bind_device(self,dev,row,code,proof=None):
        # Serialize with device sync and pairing-code rotation; only a POST
        # from the signed-in customer may change ownership.
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(613728437,))
        request.env.cr.execute('SELECT id FROM gl_app_visit_device WHERE id=%s FOR UPDATE',(row.id,))
        if not request.env.cr.fetchone():raise NotFound()
        row.invalidate_recordset()
        now=fields.Datetime.now()
        if not row.exists() or row.partner_id or row.pairing_hash!=hashed(code) or not row.pairing_until or row.pairing_until<=now:raise NotFound()
        if not valid_pairing_proof(row.pairing_proof_hash,proof):raise Forbidden()
        if row.token and dev.search_count([('token','=',row.token),('id','!=',row.id),('partner_id','!=',False)],limit=1):raise Forbidden()
        row.write({'partner_id':require_customer().id,'pairing_hash':False,'pairing_proof_hash':False,'pairing_until':False,'last_seen':now,
                   'friend_interest_since':now if row.friend_interest and row.token else False,
                   'friend_plan_since':now if row.friend_plan and row.token else False})

    @http.route(BASE+'/connect-app/<string:code>',type='http',auth='user',website=True,methods=['GET','POST'],csrf=True,sitemap=False)
    def connect_app(self,code,proof='',**kw):
        dev,row=self._pending_device(code)
        # A browser link alone never pairs a device, even for an authenticated
        # user. The separate one-use proof lives only in the initiating native app.
        if not row.pairing_proof_hash:raise NotFound()
        if request.httprequest.method=='POST':
            self._bind_device(dev,row,code,proof=proof)
            return request.redirect(BASE+'/onboarding-complete',code=303)
        # The WebView reads only the CSRF token from this dedicated page.
        # Nothing auto-submits in a normal browser; no proof is present in HTML.
        markup='<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Groundlift</title><link rel="stylesheet" href="/gl_app_manager/static/src/visit.css?v=19.0.1.11.2"></head><body><main><p>Anmeldung wird abgeschlossen …</p><input type="hidden" id="gl-app-connect-csrf" value="'+esc(request.csrf_token())+'"></main></body></html>'
        return request.make_response(markup,headers=NO_STORE+[('Content-Type','text/html; charset=utf-8'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'none'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")])

    @http.route(BASE+'/connect',type='http',auth='user',website=True,methods=['GET','POST'],sitemap=False)
    def connect(self,code='',**kw):
        # Keep the explicit confirmation for old APKs only. They have no
        # separate proof and must never be permitted to pair from a GET.
        dev,row=self._pending_device(code)
        if row.pairing_proof_hash:raise NotFound()
        if request.httprequest.method=='POST':
            self._bind_device(dev,row,code)
            return request.redirect(BASE+('/onboarding-complete' if kw.get('onboarding')=='1' else '/friends' if kw.get('community')=='1' else '/events'),code=303)
        if kw.get('onboarding')=='1':
            return html_page('Kundenkonto','<p>Du bist als <strong>'+esc(request.env.user.name)+'</strong> angemeldet.</p>'+form(BASE+'/connect','Weiter zu Groundlift','<input type="hidden" name="code" value="'+esc(code)+'"><input type="hidden" name="onboarding" value="1">')+link(BASE+'/onboarding-complete','Ohne Verbindung weiter'))
        return html_page('Konto verbinden','<p>Du bist als <strong>'+esc(request.env.user.name)+'</strong> angemeldet. Verbinde dein Handy, um Tipps zu deinen Events und Bestellungen zu bekommen.</p>'+form(BASE+'/connect','Gerät verbinden','<input type="hidden" name="code" value="'+esc(code)+'"><input type="hidden" name="community" value="'+('1' if kw.get('community')=='1' else '0')+'">')+link(BASE+'/events','Ohne Verbindung weiter'))

    @http.route(BASE+'/onboarding-complete',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def onboarding_complete(self,**kw):
        return html_page('Willkommen bei Groundlift','<p>Du kannst jetzt zur App zurückkehren.</p>')

    @http.route(BASE+'/availability',type='http',auth='public',methods=['GET'],sitemap=False,save_session=False)
    def availability(self,**kw):
        if request.env.user._is_public():return reply({'schema':1,'events':[]})
        now=fields.Datetime.now(); c=cfg()
        rows=[]
        if c and c.preorder_enabled:
            events=regs().mapped('event_id').filtered(lambda e:e.date_end and e.date_end>now)
            for e in events:
                if not products(e) or not available_slots(e,now,c):continue
                # Latest deadline for any currently open ordering option.
                until=max(slot_end(e,key,c) for key in SLOTS if slot_end(e,key,c))
                rows.append({'id':e.id,'until':until.isoformat()+'Z'})
        return reply({'schema':1,'events':rows})

    @http.route(BASE+'/arrival',type='http',auth='public',methods=['GET'],sitemap=False)
    def arrival(self,**kw):
        c=cfg()
        from ..models.location import DEFAULT_PARKING_NOTICE
        notice=c._public_parking_notice() if c else DEFAULT_PARKING_NOTICE
        body='<p>'+esc(notice)+'</p>'+link(MAPS,'Navigation starten')+'<h2>Alternative Parkmöglichkeiten</h2>'
        for label,url in [('5 Minuten Fußweg','https://maps.app.goo.gl/F4ZzRPUjrym64dtC9'),('3 Minuten Fußweg','https://maps.app.goo.gl/DJyKkFLKyrcTKFp17'),('10 Minuten Fußweg','https://maps.app.goo.gl/N1LDHQees4AtmPzN9')]:
            body+=link(url,label)
        return html_page('Anreise & Parken',body+link(BASE+'/events','Zurück'))

    @http.route(BASE+'/events',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def my_events(self,q='',**kw):
        now=fields.Datetime.now(); c=cfg(); events=regs().mapped('event_id').filtered(lambda e:e.date_end and e.date_end>now).sorted(lambda e:(e.date_begin,e.id))
        if q:events=events.filtered(lambda e:str(q).casefold() in e.name.casefold())
        body=''
        for e in events:
            body+='<article><h2>'+esc(e.name)+'</h2><p>'+esc(when(e))+'</p>'
            if regs(e).filtered(lambda r:(r.sale_order_id and r.sale_status=='sold' and r.sale_order_line_id.price_total>0) or r.gl_gift_order_id):body+=link('/groundlift/app/my-tickets?event_id='+str(e.id),'Meine Tickets')
            body+=link(BASE+'/arrival','Anfahrt')
            if products(e) and available_slots(e,now,c):
                body+=link(BASE+'/event/'+str(e.id),'Getränke/Snacks vorbestellen')
            elif request.env['sale.order'].sudo().search_count([('gl_preorder_event_id','=',e.id),('partner_id','=',require_customer().id),('gl_credit_detached','=',False),('state','!=','cancel'),('gl_preorder_collected_at','=',False)],limit=1):
                body+=link(BASE+'/event/'+str(e.id),'Meine Vorbestellungen')
            body+='</article>'
        return html_page('Meine Events',(body or '<p>Keine kommenden Veranstaltungen mit bestätigten Tickets in diesem Kundenkonto.</p>')+link(BASE+'/orders','Meine Vorbestellungen'),refresh=60)

    @http.route(BASE+'/orders',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def my_orders(self,**kw):
        partner=require_customer()
        t=fields.Datetime.now()
        orders=request.env['sale.order'].sudo().search([('state','!=','cancel'),('gl_preorder_collected_at','=',False),'|','&','&',('gl_preorder_event_id','!=',False),('gl_gift_kind','=',False),('partner_id','=',partner.id),'&',('gl_gift_pickup_requested','=',True),('gl_gift_recipient_id','=',partner.id)],order='id desc')
        active=orders.filtered(lambda o:not o.gl_gift_kind and not o.gl_credit_detached and not o._gl_preorder_is_credit(t) and (o.gl_gift_pickup_requested or (o.gl_preorder_event_id.active and o.gl_preorder_event_id.kanban_state!='cancel' and o.gl_preorder_event_id.date_end and o.gl_preorder_event_id.date_end>t)))
        pickups=request.env['gl.app.credit.pickup'].sudo().search([('partner_id','=',partner.id),('gl_preorder_collected_at','=',False)],order='id desc').filtered(lambda o:o._reserves(t) and o._gl_preorder_paid())
        credit=credit_html(partner,t)
        returned=request.session.pop('gl_credit_returned_for',False)==partner.id and bool(credit)
        body=('<p>Deine Produkte sind wieder in deinem Guthaben.</p>' if returned else '')+credit+link(BASE+'/preorder','Getränke/Snacks vorbestellen')+(''.join(order_card(o) for o in list(active)+list(pickups)) or '<p>Keine offenen Vorbestellungen.</p>')
        return html_page('Meine Vorbestellungen',body+link(BASE+'/orders','Aktualisieren')+link(BASE+'/gifts','Geht auf mich!')+link(BASE+'/events','Meine Events'),refresh=False if credit else 15)

    @http.route(BASE+'/credit/return/<string:kind>/<int:oid>',type='http',auth='user',website=True,methods=['GET','POST'],csrf=True,sitemap=False)
    def credit_return(self,kind,oid,**kw):
        from ..models.credits import return_target, can_return_to_credit, return_to_credit
        partner=require_customer();company=request.website.company_id
        o=return_target(request.env,partner,company,kind,oid)
        if not o:raise NotFound()
        if request.httprequest.method=='POST':
            try:
                with request.env.cr.savepoint():
                    changed=return_to_credit(request.env,partner,company,kind,oid)
            except ValidationError:
                return html_page('Übertragung nicht möglich','<p>Diese Bestellung kann nicht zurückübertragen werden.</p>'+link(BASE+'/orders','Meine Vorbestellungen'))
            if changed:request.session['gl_credit_returned_for']=partner.id
            return request.redirect(BASE+'/orders',code=303)
        if not can_return_to_credit(o,fields.Datetime.now()):
            return html_page('Übertragung nicht möglich','<p>Diese Bestellung kann nicht zurückübertragen werden.</p>'+link(BASE+'/orders','Meine Vorbestellungen'))
        body='<p>Du löst diese Bestellung von der Veranstaltung. Alle enthaltenen Getränke und Snacks bleiben bezahlt und können bei einem nächsten Besuch aus deinem Guthaben bestellt werden. Die bisherige Abholnummer wird ungültig.</p>'
        if o.gl_preorder_ready:body+='<p>Deine Bestellung ist bereits zubereitet. Bitte hole sie nicht mehr mit der alten Nummer ab, wenn du sie zurücklegst.</p>'
        body+=(credit_card(o,True,actions=False) if kind=='pickup' else order_card(o,True,actions=False))
        body+=form(BASE+'/credit/return/'+kind+'/'+str(o.id),'Jetzt ins Guthaben übertragen')+link(BASE+'/orders','Abbrechen')
        return html_page('Bestellung ins Guthaben zurücklegen',body)

    @http.route(BASE+'/credit/redeem',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def redeem_credit(self,destination='',checkout_key='',**kw):
        from ..models.credits import credit_balance, redemption_events
        partner=require_customer();now=fields.Datetime.now()
        if not re.fullmatch(r'[0-9a-f]{64}',checkout_key or '') or not re.fullmatch(r'[1-9][0-9]{0,9}:[1-9][0-9]{0,9}',destination or ''):raise BadRequest()
        eid,bid=map(int,destination.split(':'))
        try:
            with request.env.cr.savepoint():
                balance=credit_balance(request.env,partner,now,lock=True)
                model=request.env['gl.app.credit.pickup'].sudo()
                previous=model.search([('checkout_key','=',checkout_key),('partner_id','=',partner.id)],limit=1)
                if previous:return request.redirect(BASE+'/credit/pickup/'+str(previous.id),code=303)
                e=redemption_events(request.env,partner,now).filtered(lambda e:e.id==eid)
                if not e or (e.company_id or request.env.company)!=request.website.company_id:raise ValidationError('Diese Veranstaltung ist nicht für dein Guthaben verfügbar.')
                bar,allowed=menu_for_bar(e,bid)
                if not bar or not available_slots(e,now,cfg()):raise ValidationError('Diese Ausgabestelle ist momentan nicht verfügbar.')
                wanted={}
                for k,v in kw.items():
                    if k.startswith('check_') and v=='1':
                        if not re.fullmatch(r'check_[1-9][0-9]{0,9}',k):raise BadRequest()
                        pid=int(k[6:]);raw=kw.get('qty_'+str(pid),'')
                        if not re.fullmatch(r'[1-9][0-9]?',raw) or int(raw)>40:raise ValidationError('Bitte eine gültige Menge wählen.')
                        wanted[pid]=int(raw)
                if not wanted or sum(wanted.values())>40 or not set(wanted).issubset(set(allowed.ids)):
                    raise ValidationError('Bitte 1–40 Produkte wählen, die an dieser Ausgabestelle angeboten werden.')
                allocations=[]
                for l,q in balance:
                    if l.order_id.company_id!=request.website.company_id:continue
                    pid=l.product_id.id;take=min(q,wanted.get(pid,0))
                    if take:
                        allocations.append(Command.create({'source_line_id':l.id,'quantity':take}))
                        l.order_id.gl_credit_detached=True
                        wanted[pid]-=take
                if any(wanted.values()):raise ValidationError('Dein Guthaben hat sich geändert. Bitte erneut auswählen.')
                number=allocate_number(request.env['sale.order'].sudo(),e,bar,fields.Datetime.now())
                if e not in redemption_events(request.env,partner,fields.Datetime.now()) or not available_slots(e,fields.Datetime.now(),cfg()):raise ValidationError('Die Veranstaltung ist nicht mehr verfügbar.')
                o=model.create({'partner_id':partner.id,'company_id':request.website.company_id.id,'gl_preorder_event_id':e.id,'gl_preorder_bar_id':bar.id,'gl_preorder_bar_name':bar.name,'gl_preorder_bar_hint':bar.pickup_hint,'gl_preorder_number':number,'checkout_key':checkout_key,'line_ids':allocations})
                return request.redirect(BASE+'/credit/pickup/'+str(o.id),code=303)
        except ValidationError as ex:
            return html_page('Guthaben einlösen','<p>'+esc(str(ex))+'</p>'+link(BASE+'/orders','Erneut auswählen'))

    @http.route(BASE+'/credit/pickup/<int:oid>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def credit_pickup(self,oid,**kw):
        o=request.env['gl.app.credit.pickup'].sudo().browse(oid).exists()
        if not o or o.partner_id!=require_customer():raise NotFound()
        if o.gl_preorder_collected_at or not o._reserves(fields.Datetime.now()) or not o._gl_preorder_paid():return request.redirect(BASE+'/orders',code=303)
        return html_page('Deine Bestellung',credit_card(o,True,actions=False)+return_credit_link(o)+'<p>Bitte zeige diese Bestätigung mit deiner Abholnummer vor. Die Ausgabe bestätigt deine Abholung im Live-Display.</p>'+link(BASE+'/orders','Meine Vorbestellungen')+link(BASE+'/events','Meine Events'),refresh=15)

    @http.route(BASE+'/preorder',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def preorder_events(self,**kw):
        t=fields.Datetime.now(); c=cfg()
        events=regs().mapped('event_id').filtered(lambda e:e.date_end and e.date_end>t and products(e) and available_slots(e,t,c)).sorted(lambda e:(e.date_begin,e.id))
        if len(events)==1:return request.redirect(BASE+'/event/'+str(events.id),code=303)
        body=''.join('<article><h2>'+esc(e.name)+'</h2><p>'+esc(when(e))+'</p>'+link(BASE+'/event/'+str(e.id),'Getränke/Snacks vorbestellen')+'</article>' for e in events)
        return html_page('Getränke/Snacks vorbestellen',(body or '<p>Für deine gebuchten Veranstaltungen sind momentan keine neuen Vorbestellungen möglich.</p>')+link(BASE+'/orders','Meine Vorbestellungen'))

    @http.route(BASE+'/event/<int:eid>',type='http',auth='user',website=True,methods=['GET','POST'],sitemap=False)
    def event(self,eid,**kw):
        e=owned_event(eid); c=cfg(); now=fields.Datetime.now(); partner=require_customer(); company=e.company_id or request.env.company
        order_model=request.env['sale.order'].sudo().with_company(company); domain=[('gl_preorder_event_id','=',e.id),('partner_id','=',partner.id),('gl_preorder_collected_at','=',False)]
        if request.httprequest.method=='POST':
            slot=kw.get('slot')
            if not c or not c.preorder_enabled or not slot_open(e,slot,now,c):raise ValidationError('Vorbestellung für diesen Zeitpunkt nicht mehr möglich.')
            bar,allowed=pick_menu(e,kw.get('bar_id'))
            if not bar:raise ValidationError('Bitte eine verfügbare Ausgabestelle auswählen.')
            quantities=[]
            for p in allowed:
                raw=kw.get('p_'+str(p.id),'0')
                if not isinstance(raw,str) or not re.fullmatch(r'[0-9]{1,2}',raw) or int(raw)>20:raise ValidationError('Menge muss zwischen 0 und 20 liegen.')
                if int(raw):quantities.append((p,int(raw)))
            if any(k.startswith('p_') and k not in {'p_'+str(p.id) for p in allowed} and str(v) not in ('','0') for k,v in kw.items()):
                raise ValidationError('Dieses Produkt ist an der gewählten Ausgabestelle nicht verfügbar.')
            if not quantities or sum(q for p,q in quantities)>40:raise ValidationError('Bitte 1–40 Produkte auswählen.')
            request.env.cr.execute('SELECT id FROM event_event WHERE id=%s FOR UPDATE',(e.id,))
            e.invalidate_recordset(); c.invalidate_recordset()
            previous_bar_id=bar.id
            bar,allowed=pick_menu(e,str(previous_bar_id))
            if not regs(e) or not slot_open(e,slot,fields.Datetime.now(),c) or not bar or any(p not in allowed for p,q in quantities):
                raise ValidationError('Vorbestellung ist nicht mehr verfügbar. Bitte aktualisieren.')
            # Reuse exact unpaid quotation; block a second checkout while payment is pending.
            drafts=order_model.search(domain+[('gl_preorder_slot','=',slot),('gl_preorder_bar_id','=',bar.id),('state','in',['draft','sent'])])
            pending=drafts.filtered(lambda o:o.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done')))
            if pending:return request.redirect(pending[0].get_portal_url(query_string='&allow_payment=yes'),code=303)
            target={p.id:q for p,q in quantities}
            old=drafts.filtered(lambda o:not o.is_expired and {l.product_id.id:l.product_uom_qty for l in o.order_line if not l.display_type}==target)[:1]
            if old:return request.redirect(old.get_portal_url(query_string='&allow_payment=yes'),code=303)
            number=allocate_number(order_model,e,bar,fields.Datetime.now())
            if not slot_open(e,slot,fields.Datetime.now(),c):raise ValidationError('Der Bestellzeitraum ist beendet.')
            vals={'partner_id':partner.id,'company_id':company.id,'require_signature':False,'require_payment':True,'prepayment_percent':1.0,'gl_preorder_event_id':e.id,'gl_preorder_slot':slot,'gl_preorder_number':number,'gl_preorder_bar_id':bar.id,'gl_preorder_bar_name':bar.name,'gl_preorder_bar_hint':bar.pickup_hint,'origin':'GROUNDLIFT App Vorbestellung','order_line':[Command.create({'product_id':p.id,'product_uom_qty':q,'price_unit':p.with_company(company).lst_price,'discount':0}) for p,q in quantities]}
            o=order_model.create(vals)
            if o.currency_id!=company.currency_id or o.amount_total<=0:raise ValidationError('Vorbestellung: Bitte Produktpreis und Kundenpreisliste prüfen.')
            return request.redirect(o.get_portal_url(query_string='&allow_payment=yes'),code=303)
        body='<p>'+esc(when(e))+'</p>'
        existing=order_model.search(domain+[('state','!=','cancel'),('gl_preorder_collected_at','=',False)],order='id desc',limit=100)
        menus=bar_menus(e)
        slots=available_slots(e,now,c)
        if menus and slots:
            selected=parse_bar_id(kw.get('bar_id'))
            matching=next(((bar,items) for bar,items in menus if bar.id==selected),None)
            if len(menus)==1 and selected is None:matching=menus[0]
            if matching:
                bar,allowed=matching
                body+='<h2>Getränke &amp; Snacks vorbestellen</h2>'+pickup_label(bar)
                if len(menus)>1:body+=link(BASE+'/event/'+str(e.id),'Ausgabestelle ändern')
                select='<input type="hidden" name="bar_id" value="'+str(bar.id)+'"><label>Abholzeit <select name="slot">'+''.join('<option value="'+key+'">'+label+'</option>' for key,label in slots)+'</select></label>'
                items=''.join('<label class="product"><span>'+esc(p.display_name)+'<small>'+money(product_price(p,company,partner),company.currency_id)+' inkl. MwSt.</small></span><input aria-label="Menge '+esc(p.display_name)+'" type="number" min="0" max="20" step="1" value="0" name="p_'+str(p.id)+'"></label>' for p in allowed)
                body+=form(BASE+'/event/'+str(e.id),'Weiter zur Zahlung',select+items)
            else:
                body+='<h2>Wo möchtest du abholen?</h2>'
                for bar,items in menus:
                    names=', '.join(p.display_name for p in items)
                    body+='<article><h2>'+esc(bar.name)+'</h2>'+('<p>'+esc(bar.pickup_hint)+'</p>' if bar.pickup_hint else '')+'<p>'+esc(names)+'</p>'+link(BASE+'/event/'+str(e.id)+'?bar_id='+str(bar.id),'Hier abholen')+'</article>'
        else:
            if e.date_end and now>=e.date_end:body+='<p>Die Veranstaltung ist beendet. Neue Bestellungen sind nicht mehr möglich.</p>'
            elif e.gl_preorder_open_from and now<e.gl_preorder_open_from:body+='<p><span>Vorbestellbar ab</span> '+esc(local(e.gl_preorder_open_from).strftime('%d.%m.%Y um %H:%M Uhr'))+'.</p>'
            else:body+='<p>Für diese Veranstaltung sind momentan keine neuen Bestellungen möglich.</p>'
        existing=existing.filtered(lambda o:not o.gl_credit_detached and not o._gl_preorder_is_credit(now))
        if existing:body+='<h2>Deine Bestellungen</h2>'+''.join(order_card(o) for o in existing)
        return html_page(e.name,body+link(BASE+'/events','Meine Events'))

    @http.route(BASE+'/order/<int:oid>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def order(self,oid,**kw):
        o=own_order(oid)
        if o.gl_preorder_collected_at:
            return html_page('Deine Bestellung','<p>Diese Bestellung wurde bereits abgeholt.</p>'+link(BASE+'/orders','Meine Vorbestellungen')+link(BASE+'/preorder','Getränke/Snacks vorbestellen'))
        if o.gl_credit_detached or o._gl_preorder_is_credit():
            return request.redirect(BASE+'/orders',code=303)
        paid=o._gl_preorder_paid(); body=order_card(o,True,actions=False)
        if paid:
            body+=return_credit_link(o)
            body+='<p>Bitte zeige diese Bestätigung mit deiner Abholnummer vor. Die Ausgabe bestätigt deine Abholung im Live-Display.</p>'
        elif o.state in ('draft','sent') and slot_open(o.gl_preorder_event_id,o.gl_preorder_slot,fields.Datetime.now(),cfg()):
            bar,allowed=menu_for_bar(o.gl_preorder_event_id,o.gl_preorder_bar_id.id)
            if bar and all(l.product_id in allowed for l in o.order_line if not l.display_type):
                body+=link(o.get_portal_url(query_string='&allow_payment=yes'),'Zahlungsstatus / Zahlung')
            else:body+='<p>Die Ausgabestelle oder das Angebot wurde geändert. Bitte neu bestellen.</p>'+link(BASE+'/event/'+str(o.gl_preorder_event_id.id),'Neu bestellen')
        return html_page('Deine Bestellung',body+link(BASE+'/orders','Meine Vorbestellungen')+link(BASE+'/events','Meine Events'),refresh=not o.gl_preorder_collected_at and o.state!='cancel' and bool(o.gl_gift_pickup_requested or (o.gl_preorder_event_id.date_end and o.gl_preorder_event_id.date_end>fields.Datetime.now())))

    def _staff_bars(self):
        if not any(request.env.user.has_group(g) for g in KITCHEN_GROUPS):raise Forbidden()
        companies=request.env.companies.ids
        return request.env['gl.app.preorder.bar'].sudo().with_context(active_test=False).search(
            ['|',('company_id','=',False),('company_id','in',companies)])

    def _staff_bar(self,raw):
        bars=self._staff_bars()
        bid=parse_bar_id(raw)
        bar=bars.filtered(lambda b:b.id==bid)
        if not bar:raise NotFound()
        return bar

    def _pickup_scope(self,bar,now,companies=None):
        scope=[('gl_preorder_bar_id','=',bar.id),('state','=','sale'),('gl_preorder_collected_at','=',False),'|',('gl_gift_pickup_requested','=',True),'&','&','&',('gl_preorder_event_id','!=',False),('gl_preorder_event_id.date_end','>',now),('gl_preorder_event_id.active','=',True),('gl_preorder_event_id.kanban_state','!=','cancel')]
        if companies is not None:scope.append(('company_id','in',companies))
        if bar.company_id:scope.append(('company_id','=',bar.company_id.id))
        return scope

    def _visible_orders(self,bar,now,companies=None,waiting_only=False):
        scope=self._pickup_scope(bar,now,companies)
        if waiting_only:scope.append(('gl_preorder_ready','=',False))
        sales=request.env['sale.order'].sudo().search(scope,order='date_order,id').filtered(lambda o:o._gl_preorder_preparable(now))
        domain=[('gl_preorder_bar_id','=',bar.id),('gl_preorder_collected_at','=',False),('gl_preorder_event_id.date_end','>',now)]
        if waiting_only:domain.append(('gl_preorder_ready','=',False))
        if companies is not None:domain.append(('company_id','in',companies))
        if bar.company_id:domain.append(('company_id','=',bar.company_id.id))
        credits=request.env['gl.app.credit.pickup'].sudo().search(domain,order='id').filtered(lambda o:o._gl_preorder_preparable(now))
        return list(sales)+list(credits)

    @http.route(BASE+'/kitchen/bars',type='http',auth='user',methods=['GET'],sitemap=False)
    def kitchen_bars(self,**kw):
        bars=self._staff_bars()
        return reply({'revision':DISPLAY_REVISION,'bars':[{'id':b.id,'name':b.name+(' (archiviert)' if not b.active else ''),'active':b.active} for b in bars]})

    @http.route(BASE+'/kitchen/count',type='http',auth='user',methods=['GET'],sitemap=False)
    def kitchen_count(self,**kw):
        bar=self._staff_bar(kw.get('bar_id'))
        orders=self._visible_orders(bar,fields.Datetime.now(),request.env.companies.ids,waiting_only=True)
        return reply({'ids':['credit-'+str(o.id) if o._name=='gl.app.credit.pickup' else o.id for o in orders]})

    @http.route(BASE+'/kitchen',type='http',auth='user',methods=['GET','POST'],sitemap=False)
    def kitchen(self,**kw):
        bars=self._staff_bars()
        model=request.env['sale.order'].sudo()
        embedded=kw.get('embedded')=='1'
        raw=kw.get('bar_id')
        if not raw and request.httprequest.method=='GET':
            # Existing generic URL remains valid, but never mixes multiple stations.
            body='<p>Bitte wähle deine Ausgabestelle.</p>'
            for bar in bars:
                name=bar.name+(' (archiviert)' if not bar.active else '')
                body+=link(BASE+'/kitchen?bar_id='+str(bar.id)+('&embedded=1' if embedded else ''),name)
            return html_page('Ausgabestellen · Zubereitung',body,embedded=embedded)
        bar=self._staff_bar(raw)
        url=BASE+'/kitchen?bar_id='+str(bar.id)+('&embedded=1' if embedded else '')
        companies=request.env.companies.ids
        now=fields.Datetime.now()
        scope=self._pickup_scope(bar,now,companies)
        if request.httprequest.method=='POST':
            try:oid=int(kw.get('oid',''))
            except (TypeError,ValueError):raise BadRequest()
            if kw.get('kind')=='credit':
                o=request.env['gl.app.credit.pickup'].sudo().browse(oid).exists()
                if not o or o.gl_preorder_bar_id!=bar or o.company_id.id not in companies or (bar.company_id and o.company_id!=bar.company_id):raise NotFound()
                from ..models.credits import lock_credit_customer
                lock_credit_customer(request.env,o.partner_id)
                request.env.cr.execute('SELECT id FROM gl_app_credit_pickup WHERE id=%s FOR UPDATE',(o.id,));o.invalidate_recordset()
                if o.gl_preorder_collected_at:return html_page('Bereits abgeholt','<p>Bitte nicht erneut ausgeben.</p>'+link(url,'Zurück'),embedded=embedded)
                if kw.get('pickup_version')!=str(o.gl_preorder_number) or not o._gl_preorder_preparable(fields.Datetime.now()):raise NotFound()
                if kw.get('action')=='ready' and not o.gl_preorder_ready:o.write({'gl_preorder_ready':True,'gl_preorder_ready_at':fields.Datetime.now()})
                elif kw.get('action')=='collect' and o.gl_preorder_ready:o.gl_preorder_collected_at=fields.Datetime.now()
                return request.redirect(url,code=303)
            # Include already-collected rows only for this authorized station so
            # a repeated/stale click gives an unmistakable warning.
            action_scope=[d for d in scope if d[0]!='gl_preorder_collected_at']
            o=model.search(action_scope+[('id','=',oid)],limit=1)
            if not o:raise NotFound()
            request.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE',(o.id,));o.invalidate_recordset()
            now=fields.Datetime.now()
            if o.gl_preorder_bar_id!=bar or o.company_id.id not in companies or (bar.company_id and o.company_id!=bar.company_id):
                raise NotFound()
            if kw.get('pickup_version')!=str(o.gl_preorder_transfer_count)+':'+str(o.gl_preorder_number):
                return html_page('Bestellung aktualisiert','<p>Bitte die aktuelle Bestellung im Display öffnen.</p>'+link(url,'Zurück zum Zubereitungsdisplay'),embedded=embedded)
            if o.gl_preorder_collected_at:
                return html_page('Bereits abgeholt','<p>Diese Bestellung wurde bereits abgeholt. Bitte nicht erneut ausgeben.</p>'+link(url,'Zurück zum Zubereitungsdisplay'),embedded=embedded)
            if o._gl_preorder_preparable(now):
                if kw.get('action')=='ready' and not o.gl_preorder_ready:
                    o.write({'gl_preorder_ready':True,'gl_preorder_ready_at':now})
                elif kw.get('action')=='collect' and o.gl_preorder_ready:
                    o.write({'gl_preorder_collected_at':now})
            return request.redirect(url,code=303)
        orders=self._visible_orders(bar,now,companies)
        def card_action(o,action,label):
            if getattr(o,'_name',None)=='gl.app.credit.pickup':
                return credit_card(o,False)+form(url,label,'<input type="hidden" name="oid" value="'+str(o.id)+'"><input type="hidden" name="kind" value="credit"><input type="hidden" name="action" value="'+action+'"><input type="hidden" name="pickup_version" value="'+esc(o.gl_preorder_number)+'">')
            return order_card(o,False)+form(url,label,'<input type="hidden" name="oid" value="'+str(o.id)+'"><input type="hidden" name="action" value="'+action+'"><input type="hidden" name="pickup_version" value="'+esc(str(o.gl_preorder_transfer_count)+':'+str(o.gl_preorder_number))+'">')
        waiting=[o for o in orders if not o.gl_preorder_ready];ready=[o for o in orders if o.gl_preorder_ready]
        body='' if embedded else link(BASE+'/kitchen','Andere Ausgabestelle')+link(BASE+'/board/'+bar.display_key,'Abholanzeige (TV) öffnen')
        body+='<h2>In Vorbereitung ('+str(len(waiting))+')</h2>'+(''.join(card_action(o,'ready','Zubereitet / abholbereit') for o in waiting) or '<p>Keine bezahlten, freigegebenen Vorbestellungen.</p>')
        if ready:body+='<h2>Abholbereit ('+str(len(ready))+')</h2>'+''.join(card_action(o,'collect','Abgeholt') for o in ready)
        return html_page(bar.name+' · Zubereitung',body,refresh=10,embedded=embedded)

    def _board_bar(self,key):
        if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',key):raise NotFound()
        bar=request.env['gl.app.preorder.bar'].sudo().with_context(active_test=False).search([('display_key','=',key)],limit=1)
        if not bar:raise NotFound()
        return bar

    @http.route(BASE+'/board/<string:key>',type='http',auth='public',methods=['GET'],sitemap=False,save_session=False)
    def board(self,key,**kw):
        bar=self._board_bar(key)
        # Read-only capability URL, no personal information, no form or staff action.
        markup='<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer"><title>'+esc(bar.name)+' · Abholanzeige</title><link rel="stylesheet" href="/gl_app_manager/static/src/pickup_board.css?v=2"><script defer src="/gl_app_manager/static/src/pickup_board.js?v=2"></script></head><body><header><span id="bar">'+esc(bar.name)+'</span><span id="connection" role="status">Wird geladen …</span></header><main><section><h1>In Vorbereitung</h1><div id="waiting" class="numbers" aria-live="polite"></div><footer id="waiting-page"></footer></section><section class="ready"><h1>Abholbereit</h1><div id="ready" class="numbers" aria-live="polite"></div><footer id="ready-page"></footer></section></main></body></html>'
        return request.make_response(markup,headers=NO_STORE+[('Content-Type','text/html; charset=utf-8'),('X-Frame-Options','DENY'),('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")])

    @http.route(BASE+'/board/<string:key>/state',type='http',auth='public',methods=['GET'],sitemap=False,save_session=False)
    def board_state(self,key,**kw):
        bar=self._board_bar(key)
        now=fields.Datetime.now()
        orders=self._visible_orders(bar,now)
        # Only numbers are displayed. Legacy concurrent event numbers can collide
        # (pre-1.7.2); show the event title only for such duplicates.
        return reply(board_payload(bar,orders))

class VisitPayment(MediaPayment):
    @http.route()
    def portal_order_transaction(self,order_id,access_token,**kwargs):
        order=request.env['sale.order'].sudo().browse(order_id).exists()
        if order and order.gl_preorder_event_id:
            if request.env.user._is_public() or order.partner_id!=request.env.user.partner_id:raise Forbidden()
            event=owned_event(order.gl_preorder_event_id.id); c=cfg()
            request.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR NO KEY UPDATE',(order.id,));order.invalidate_recordset();event.invalidate_recordset()
            if c:c.invalidate_recordset()
            if not regs(event) or not c or not c.preorder_enabled or not slot_open(event,order.gl_preorder_slot,fields.Datetime.now(),c) or order.state not in ('draft','sent') or order.is_expired or order.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done')):raise ValidationError('Vorbestellung ist nicht mehr zahlbar oder eine Zahlung läuft bereits.')
            bar,allowed=menu_for_bar(event,order.gl_preorder_bar_id.id)
            if not bar or not order.order_line.filtered(lambda l:not l.display_type) or any(l.product_id not in allowed for l in order.order_line if not l.display_type):
                raise ValidationError('Die Ausgabestelle oder das Produktangebot wurde geändert. Bitte neu bestellen.')
            try:amount=float(kwargs.get('amount'))
            except (TypeError,ValueError):raise ValidationError('Ungültiger Zahlungsbetrag.')
            if not math.isfinite(amount) or order.amount_total<=0 or order.currency_id.compare_amounts(amount,order.amount_total)!=0:raise ValidationError('Der vollständige Betrag ist erforderlich.')
            kwargs['landing_route']=BASE+'/order/'+str(order.id)
        return super().portal_order_transaction(order_id,access_token,**kwargs)
