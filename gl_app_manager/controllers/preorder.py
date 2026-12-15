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

BASE='/groundlift/app/visit'
API='/groundlift/app/v1/visit/device'

def esc(s): return escape(str(s or ''),quote=True)
def cfg(): return settings(request.env)
def require_customer():
    if request.env.user._is_public():raise Forbidden()
    return request.env.user.partner_id

def regs(event=None):
    return request.env['event.registration'].sudo().search(ticket_domain(require_customer(),event))

def owned_event(eid):
    r=request.env['event.event'].sudo().browse(eid).exists()
    if not r or not regs(r):raise NotFound()
    return r

def own_order(oid):
    o=request.env['sale.order'].sudo().browse(oid).exists()
    if not o or not o.gl_preorder_event_id or o.partner_id!=require_customer():raise NotFound()
    return o

def html_page(title,body,refresh=False,embedded=False):
    seconds=15 if refresh is True else int(refresh)
    markup='<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>'+esc(title)+'</title><link rel="stylesheet" href="/gl_app_manager/static/src/visit.css?v=1">'+('<meta http-equiv="refresh" content="'+str(seconds)+'">' if seconds else '')+'</head><body><main><h1>'+esc(title)+'</h1>'+body+'</main></body></html>'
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
    return event.gl_preorder_products.filtered(lambda p:p.active and p.sale_ok and p.type=='consu' and p.lst_price>0 and (not p.company_id or p.company_id==event.company_id))

def order_card(o,customer=True):
    is_paid=o._gl_preorder_paid()
    state='Abgeholt' if is_paid and o.gl_preorder_collected_at else 'Deine Bestellung ist abholbereit' if is_paid and o.gl_preorder_ready else 'Bezahlt' if is_paid else 'Storniert / keine gültige Zahlung' if o.state=='cancel' else 'Zahlung noch nicht bestätigt'
    lines=''.join('<li><strong>'+esc('%g'%l.product_uom_qty)+' ×</strong> '+esc(l.product_id.display_name)+'</li>' for l in o.order_line if not l.display_type and not l.is_downpayment)
    slot=SLOTS.get(o.gl_preorder_slot,'Abholung')
    return '<article><div class="number">'+esc(o.gl_preorder_number)+'</div><h2>'+esc(state)+'</h2><p>'+esc(o.gl_preorder_event_id.name)+' · '+esc(slot)+'</p><ul>'+lines+'</ul><p>'+money(o.amount_total,o.currency_id)+'</p>'+((link(BASE+'/order/'+str(o.id),'Bestellung öffnen')) if customer else '')+'</article>'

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
        vals={k:d.get(k) is True for k in ('arrival','preorder','ready')}
        vals.update(token=token or False,last_seen=now)
        if action=='sync':
            if not row:return reply({'ok':False,'paired':False},404)
            # Never move ownership using a token; only explicit authenticated pairing.
            if token and dev.search_count([('token','=',token),('id','!=',row.id),('partner_id','!=',False)],limit=1):return reply({'ok':False},409)
            row.write(vals);return reply({'ok':True,'paired':bool(row.partner_id)})
        if not row and dev.search_count([('create_date','>=',now-timedelta(minutes=1))],limit=100)>=100:return reply({'ok':False},429)
        if row and row.partner_id:return reply({'ok':True,'paired':True})
        code=secrets.token_hex(32)
        vals.update(secret_hash=hashed(secret),partner_id=False,pairing_hash=hashed(code),pairing_until=now+timedelta(minutes=10))
        if row:row.write(vals)
        else:dev.create(vals)
        return reply({'ok':True,'paired':False,'code':code})

    @http.route(BASE+'/connect',type='http',auth='user',website=True,methods=['GET','POST'],sitemap=False)
    def connect(self,code='',**kw):
        if not isinstance(code,str) or not HEX.fullmatch(code):raise NotFound()
        dev=request.env['gl.app.visit.device'].sudo(); row=dev.search([('pairing_hash','=',hashed(code)),('pairing_until','>',fields.Datetime.now()),('partner_id','=',False)],limit=1)
        if not row:raise NotFound()
        if request.httprequest.method=='POST':
            request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(613728437,))
            request.env.cr.execute('SELECT id FROM gl_app_visit_device WHERE id=%s FOR UPDATE',(row.id,));row.invalidate_recordset()
            if row.partner_id or row.pairing_hash!=hashed(code) or row.pairing_until<=fields.Datetime.now():raise NotFound()
            if row.token and dev.search_count([('token','=',row.token),('id','!=',row.id),('partner_id','!=',False)],limit=1):raise Forbidden()
            row.write({'partner_id':require_customer().id,'pairing_hash':False,'pairing_until':False,'last_seen':fields.Datetime.now()})
            return request.redirect(BASE+'/events',code=303)
        return html_page('Konto verbinden','<p>Du bist als <strong>'+esc(request.env.user.name)+'</strong> angemeldet. Verbinde dieses Gerät für persönliche Anreise-, Vorbestell- und Abholhinweise. Die einzelnen Hinweise sind in der App abschaltbar.</p>'+form(BASE+'/connect','Gerät verbinden','<input type="hidden" name="code" value="'+esc(code)+'">')+link(BASE+'/events','Ohne Verbindung weiter'))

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
            if regs(e).filtered(lambda r:r.sale_order_id and r.sale_status=='sold' and r.sale_order_line_id.price_total>0):body+=link('/groundlift/app/my-tickets?event_id='+str(e.id),'Meine Tickets')
            body+=link(BASE+'/arrival','Anfahrt')
            if products(e) and available_slots(e,now,c):
                body+=link(BASE+'/event/'+str(e.id),'Getränke/Snacks vorbestellen')
            elif request.env['sale.order'].sudo().search_count([('gl_preorder_event_id','=',e.id),('partner_id','=',require_customer().id)],limit=1):
                body+=link(BASE+'/event/'+str(e.id),'Meine Vorbestellungen')
            body+='</article>'
        return html_page('Meine Events',(body or '<p>Keine kommenden Veranstaltungen mit bestätigten Tickets in diesem Kundenkonto.</p>')+link(BASE+'/orders','Meine Vorbestellungen'),refresh=60)

    @http.route(BASE+'/orders',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def my_orders(self,**kw):
        orders=request.env['sale.order'].sudo().search([('gl_preorder_event_id','!=',False),('partner_id','=',require_customer().id),('state','!=','cancel')],order='id desc',limit=100)
        return html_page('Meine Vorbestellungen',(''.join(order_card(o) for o in orders) or '<p>Keine Vorbestellungen.</p>')+link(BASE+'/events','Meine Events'))

    @http.route(BASE+'/event/<int:eid>',type='http',auth='user',website=True,methods=['GET','POST'],sitemap=False)
    def event(self,eid,**kw):
        e=owned_event(eid); c=cfg(); now=fields.Datetime.now(); partner=require_customer(); company=e.company_id or request.env.company
        order_model=request.env['sale.order'].sudo().with_company(company); domain=[('gl_preorder_event_id','=',e.id),('partner_id','=',partner.id)]
        if request.httprequest.method=='POST':
            slot=kw.get('slot')
            if not c or not c.preorder_enabled or not slot_open(e,slot,now,c):raise ValidationError('Vorbestellung für diesen Zeitpunkt nicht mehr möglich.')
            allowed=products(e); quantities=[]
            for p in allowed:
                raw=kw.get('p_'+str(p.id),'0')
                if not isinstance(raw,str) or not re.fullmatch(r'[0-9]{1,2}',raw) or int(raw)>20:raise ValidationError('Menge muss zwischen 0 und 20 liegen.')
                if int(raw):quantities.append((p,int(raw)))
            if not quantities or sum(q for p,q in quantities)>40:raise ValidationError('Bitte 1–40 Produkte auswählen.')
            request.env.cr.execute('SELECT id FROM event_event WHERE id=%s FOR UPDATE',(e.id,))
            e.invalidate_recordset(); c.invalidate_recordset()
            if not regs(e) or not slot_open(e,slot,fields.Datetime.now(),c) or any(p not in products(e) for p,q in quantities):
                raise ValidationError('Vorbestellung ist nicht mehr verfügbar. Bitte aktualisieren.')
            # Reuse exact unpaid quotation; block a second checkout while payment is pending.
            drafts=order_model.search(domain+[('gl_preorder_slot','=',slot),('state','in',['draft','sent'])])
            pending=drafts.filtered(lambda o:o.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done')))
            if pending:return request.redirect(pending[0].get_portal_url(query_string='&allow_payment=yes'),code=303)
            target={p.id:q for p,q in quantities}
            old=drafts.filtered(lambda o:not o.is_expired and {l.product_id.id:l.product_uom_qty for l in o.order_line if not l.display_type}==target)[:1]
            if old:return request.redirect(old.get_portal_url(query_string='&allow_payment=yes'),code=303)
            last=order_model.search([('gl_preorder_event_id','=',e.id),('gl_preorder_number','!=',False)],order='gl_preorder_number desc',limit=1)
            num=int(last.gl_preorder_number or '0')+1
            if num>9999:raise ValidationError('Alle Abholnummern für diese Veranstaltung sind vergeben.')
            vals={'partner_id':partner.id,'company_id':company.id,'require_signature':False,'require_payment':True,'prepayment_percent':1.0,'gl_preorder_event_id':e.id,'gl_preorder_slot':slot,'gl_preorder_number':f'{num:04d}','origin':'GROUNDLIFT App Vorbestellung','order_line':[Command.create({'product_id':p.id,'product_uom_qty':q,'price_unit':p.with_company(company).lst_price,'discount':0}) for p,q in quantities]}
            o=order_model.create(vals)
            if o.currency_id!=company.currency_id or o.amount_total<=0:raise ValidationError('Vorbestellung: Bitte Produktpreis und Kundenpreisliste prüfen.')
            return request.redirect(o.get_portal_url(query_string='&allow_payment=yes'),code=303)
        body='<p>'+esc(when(e))+'</p>'
        existing=order_model.search(domain+[('state','!=','cancel')],order='id desc',limit=100)
        if existing:body+='<h2>Deine Bestellungen</h2>'+''.join(order_card(o) for o in existing)
        allowed=products(e)
        if c and c.preorder_enabled and allowed:
            slots=available_slots(e,now,c)
            if slots:
                select='<label>Abholung <select name="slot">'+''.join('<option value="'+key+'">'+label+'</option>' for key,label in slots)+'</select></label>'
                items=''.join('<label class="product"><span>'+esc(p.display_name)+'<small>'+money(product_price(p,company,partner),company.currency_id)+' inkl. MwSt.</small></span><input aria-label="Menge '+esc(p.display_name)+'" type="number" min="0" max="20" step="1" value="0" name="p_'+str(p.id)+'"></label>' for p in allowed)
                body+='<h2>Getränke &amp; Snacks vorbestellen</h2>'+form(BASE+'/event/'+str(e.id),'Weiter zur Zahlung',select+items)
            else:
                if e.date_end and now>=e.date_end:body+='<p>Die Veranstaltung ist beendet. Neue Bestellungen sind nicht mehr möglich.</p>'
                elif e.gl_preorder_open_from and now<e.gl_preorder_open_from:body+='<p>Vorbestellbar ab '+esc(local(e.gl_preorder_open_from).strftime('%d.%m.%Y um %H:%M Uhr'))+'.</p>'
                else:body+='<p>Für diese Veranstaltung sind momentan keine neuen Bestellungen möglich.</p>'
        else:body+='<p>Für diese Veranstaltung sind momentan keine neuen Bestellungen möglich.</p>'
        return html_page(e.name,body+link(BASE+'/events','Meine Events'))

    @http.route(BASE+'/order/<int:oid>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def order(self,oid,**kw):
        o=own_order(oid); paid=o._gl_preorder_paid(); body=order_card(o,False)
        if paid:
            body+='<p>Diese Bestellung wurde bereits abgeholt.</p>' if o.gl_preorder_collected_at else '<p>Bitte zeige diese Bestätigung mit deiner Abholnummer vor.</p>'
        elif o.state in ('draft','sent') and slot_open(o.gl_preorder_event_id,o.gl_preorder_slot,fields.Datetime.now(),cfg()):
            body+=link(o.get_portal_url(query_string='&allow_payment=yes'),'Zahlungsstatus / Zahlung')
        return html_page('Deine Bestellung',body+link(BASE+'/orders','Meine Vorbestellungen')+link(BASE+'/events','Meine Events'),refresh=not o.gl_preorder_collected_at and o.state!='cancel' and bool(o.gl_preorder_event_id.date_end and o.gl_preorder_event_id.date_end>fields.Datetime.now()))

    def _kitchen_scope(self):
        user=request.env.user
        if not (user.has_group('gl_app_manager.group_app_kitchen') or user.has_group('gl_app_manager.group_app_manager') or user.has_group('base.group_system')):raise Forbidden()
        now=fields.Datetime.now()
        scope=[('gl_preorder_event_id','!=',False),('gl_preorder_event_id.date_end','>',now),('company_id','in',request.env.companies.ids),('state','=','sale'),('gl_preorder_collected_at','=',False)]
        return now,scope

    @http.route(BASE+'/kitchen/count',type='http',auth='user',methods=['GET'],sitemap=False)
    def kitchen_count(self,**kw):
        now,scope=self._kitchen_scope()
        orders=request.env['sale.order'].sudo().search(scope+[('gl_preorder_ready','=',False)],order='date_order,id',limit=500).filtered(lambda o:o._gl_preorder_preparable(now))
        return reply({'ids':orders.ids})

    @http.route(BASE+'/kitchen',type='http',auth='user',methods=['GET','POST'],sitemap=False)
    def kitchen(self,**kw):
        now,scope=self._kitchen_scope(); model=request.env['sale.order'].sudo(); embedded=kw.get('embedded')=='1'; suffix='?embedded=1' if embedded else ''
        if request.httprequest.method=='POST':
            try:oid=int(kw.get('oid',''))
            except (TypeError,ValueError):raise BadRequest()
            o=model.search(scope+[('id','=',oid)],limit=1)
            if not o:raise NotFound()
            request.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE',(o.id,));o.invalidate_recordset()
            if not o.gl_preorder_collected_at and o._gl_preorder_preparable(now):
                if kw.get('action')=='ready' and not o.gl_preorder_ready:
                    o.write({'gl_preorder_ready':True,'gl_preorder_ready_at':now})
                elif kw.get('action')=='collect' and o.gl_preorder_ready:
                    o.write({'gl_preorder_collected_at':now})
            return request.redirect(BASE+'/kitchen'+suffix,code=303)
        orders=model.search(scope,order='date_order,id',limit=500).filtered(lambda o:o._gl_preorder_preparable(now))
        def card_action(o,action,label):
            return order_card(o,False)+form(BASE+'/kitchen'+suffix,label,'<input type="hidden" name="oid" value="'+str(o.id)+'"><input type="hidden" name="action" value="'+action+'">')
        waiting=orders.filtered(lambda o:not o.gl_preorder_ready);ready=orders-waiting
        body='<h2>In Zubereitung ('+str(len(waiting))+')</h2>'+(''.join(card_action(o,'ready','Zubereitet / abholbereit') for o in waiting) or '<p>Keine bezahlten, freigegebenen Vorbestellungen.</p>')
        if ready:body+='<h2>Abholbereit ('+str(len(ready))+')</h2>'+''.join(card_action(o,'collect','Abgeholt') for o in ready)
        return html_page('Vorbestellungen · Zubereitung',body,refresh=True,embedded=embedded)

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
            if not order.order_line.filtered(lambda l:not l.display_type) or any(l.product_id not in products(event) for l in order.order_line if not l.display_type):raise ValidationError('Die Produktauswahl wurde geändert.')
            try:amount=float(kwargs.get('amount'))
            except (TypeError,ValueError):raise ValidationError('Ungültiger Zahlungsbetrag.')
            if not math.isfinite(amount) or order.amount_total<=0 or order.currency_id.compare_amounts(amount,order.amount_total)!=0:raise ValidationError('Der vollständige Betrag ist erforderlich.')
            kwargs['landing_route']=BASE+'/order/'+str(order.id)
        return super().portal_order_transaction(order_id,access_token,**kwargs)
