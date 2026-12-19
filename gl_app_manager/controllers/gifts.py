"""Gift checkout, explicit recipient claim, and staff-controlled collection."""
import math
import json
import re
import secrets
from odoo import http, fields, Command
from odoo.http import request
from odoo.exceptions import ValidationError
from werkzeug.exceptions import Forbidden, NotFound
from .preorder import VisitPayment, BASE, html_page, link, form, esc, money, product_price, require_customer, cfg, local
from ..models.credits import allocate_pickup_number
from ..models.gift_catalog import ticket_eligible, catalog_pairs, ticket_end
from odoo.addons.event.controllers.main import EventController

G=BASE+'/gifts'
CODE=re.compile(r'[0-9a-f]{64}')

def token_from_input(value):
    if not isinstance(value,str):return None
    value=value.strip()
    if value.startswith('https://groundlift.odoo.com'+G+'/claim/'):
        value=value.rsplit('/',1)[-1]
    return value if CODE.fullmatch(value) else None

def gift_order(oid):
    o=request.env['sale.order'].sudo().browse(oid).exists()
    if not o or not o.gl_gift_kind:raise NotFound()
    return o

def donor_order(oid):
    o=gift_order(oid)
    if o.partner_id!=require_customer():raise NotFound()
    return o

def lock_order(o):
    request.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE',(o.id,))
    o.invalidate_recordset()

def eligible_offer(offer,now,company=None):
    c=cfg()
    return bool(c and c.gift_enabled and offer and offer.company_id==(company or request.website.company_id) and offer._gl_available(now))

def claimable(o,partner,now):
    if not o._gl_gift_paid() or o.gl_gift_recipient_id or o.partner_id==partner:return False
    if o.gl_gift_kind=='bar':return True
    r=o.gl_gift_registration_id
    return bool(r and r.state=='open' and getattr(r,'active',True) and ticket_end(r.event_id,getattr(r,'event_slot_id',False)) and ticket_end(r.event_id,getattr(r,'event_slot_id',False))>now and r.event_id.active and r.event_id.kanban_state!='cancel' and r.gl_gift_order_id==o)

def gift_title(o):
    return '<h2>'+esc(o.gl_gift_title)+'</h2>'+('<p>'+esc(o.gl_gift_ticket_id.event_id.name)+(' · '+esc(local(o.gl_gift_slot_id.start_datetime).strftime('%d.%m.%Y · %H:%M')) if o.gl_gift_slot_id else '')+'</p>' if o.gl_gift_kind=='ticket' else '')

def recipient_card(o):
    body='<article>'+gift_title(o)
    if not o._gl_gift_paid():body+='<p>Zahlung nicht mehr gültig. Bitte an Groundlift wenden.</p>'
    elif o.gl_gift_kind=='ticket':
        r=o.gl_gift_registration_id
        if r and r.active and r.state=='open' and r.event_end_date and r.event_end_date>fields.Datetime.now():body+=link('/groundlift/app/my-tickets','Mein Eintrittsticket')
        elif r and r.state=='done':body+='<p>Eintritt bereits genutzt.</p>'
        else:body+='<p>Veranstaltung beendet oder Ticket nicht mehr verfügbar.</p>'
    elif o.gl_preorder_collected_at:body+='<p>Bereits eingelöst.</p>'
    else:
        body+='<p>Deinem Produktguthaben gutgeschrieben.</p>'+link(BASE+'/orders','Mein Guthaben')
    return body+'</article>'


class Gifts(http.Controller):
    @http.route(G,type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def gifts(self,**kw):
        partner=require_customer(); now=fields.Datetime.now();c=cfg()
        model=request.env['sale.order'].sudo()
        from .friends import friend_context
        from ..models.friends import friend_offers
        directed=bool(kw.get('friend') or kw.get('event'))
        rel=e=friend=None
        if directed:
            try:rel,e,friend=friend_context(int(kw.get('friend','')),int(kw.get('event','')),'friend_gift')
            except (TypeError,ValueError):raise NotFound()
        body='<p>Eine Runde geht auf dich – Drinks und Snacks verschenken.</p>'
        if directed:body='<p>Für <strong>'+esc(friend.name)+'</strong> · '+esc(e.name)+'</p>'
        offers=request.env['gl.app.gift.offer'].sudo().browse()
        if c and c.gift_enabled:
            offers=friend_offers(request.env,e,now) if directed else request.env['gl.app.gift.offer'].sudo().search([('company_id','=',request.website.company_id.id),('kind','=','bar')]).filtered(lambda o:o._gl_available(now))
            for offer in offers:
                price=product_price(offer.product_id,offer.company_id,partner)
                if price<=0:continue
                hidden=('<input type="hidden" name="friend" value="'+str(rel.id)+'"><input type="hidden" name="event" value="'+str(e.id)+'">') if directed else ''
                body+='<article><h2>'+esc(offer.name)+'</h2><p>Einlösbar an: '+esc(offer.bar_id.name)+'</p>'+('<p>'+esc(offer.description)+'</p>' if offer.description else '')+'<p><strong>'+money(price,offer.company_id.currency_id)+' inkl. MwSt.</strong></p>'+form(G+'/buy/'+str(offer.id),'Dieses Geschenk kaufen',hidden)+'</article>'
            if not offers:body+='<p>Aktuell keine Drinks oder Snacks im Angebot.</p>'
        else:body+='<p>Der Geschenkeshop ist momentan geschlossen.</p>'
        if not directed:
            body+='<h2>Geschenk erhalten?</h2>'+form(G+'/code','Geschenk öffnen','<label>Geschenklink oder Code<input name="code" type="text" required maxlength="250" autocomplete="off"></label>')
            received=model.search([('gl_gift_recipient_id','=',partner.id),('gl_gift_kind','=','bar'),('gl_preorder_collected_at','=',False)],order='id desc',limit=100)
            body+='<h2>Meine Geschenke</h2>'+(''.join(recipient_card(o) for o in received) or '<p>Noch keine Geschenke erhalten.</p>')
            sent=model.search([('partner_id','=',partner.id),('gl_gift_kind','=','bar'),('state','!=','cancel')],order='id desc',limit=100)
            if sent:body+='<h2>Von mir verschenkt</h2>'+''.join('<article>'+gift_title(o)+link(G+'/purchased/'+str(o.id),'Geschenk ansehen')+'</article>' for o in sent)
        return html_page('Geht auf mich!',body+link(BASE+'/orders','Meine Vorbestellungen'))

    @http.route(BASE+'/vouchers',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def vouchers(self,**kw):
        p=require_customer();c=cfg();now=fields.Datetime.now()
        body=link('/shop?search=gutschein','Geschenkgutscheine kaufen')
        if c and c.gift_enabled:
            if c.gift_ticket_enabled:body+=link(G+'/tickets','Eintrittskarte verschenken')
            else:
                for offer in request.env['gl.app.gift.offer'].sudo().search([('company_id','=',request.website.company_id.id),('kind','=','ticket')]).filtered(lambda o:o._gl_available(now)):
                    body+='<article><h2>'+esc(offer.name)+'</h2><p>'+money(product_price(offer.product_id,offer.company_id,p),offer.company_id.currency_id)+'</p>'+form(G+'/buy/'+str(offer.id),'Eintrittskarte verschenken')+'</article>'
        body+='<h2>Eintrittsgeschenk erhalten?</h2>'+form(G+'/code','Geschenk öffnen','<label>Geschenklink oder Code<input name="code" required maxlength="250"></label>')
        model=request.env['sale.order'].sudo()
        received=model.search([('gl_gift_recipient_id','=',p.id),('gl_gift_kind','=','ticket')],order='id desc',limit=100)
        sent=model.search([('partner_id','=',p.id),('gl_gift_kind','=','ticket'),('state','!=','cancel')],order='id desc',limit=100)
        if received:body+='<h2>Meine Eintrittsgeschenke</h2>'+''.join(recipient_card(o) for o in received)
        if sent:body+='<h2>Verschenkte Eintrittskarten</h2>'+''.join('<article>'+gift_title(o)+link(G+'/purchased/'+str(o.id),'Geschenk ansehen')+'</article>' for o in sent)
        return html_page('Gutscheine',body)

    @http.route(G+'/tickets',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def ticket_events(self,**kw):
        require_customer()
        c=cfg();website=request.website;now=fields.Datetime.now()
        if not c or not c.gift_enabled or not c.gift_ticket_enabled:raise NotFound()
        events=request.env['event.event'].sudo().with_company(website.company_id).search([
            ('active','=',True),('kanban_state','!=','cancel'),('date_end','>',now),
            ('website_published','=',True),('website_visibility','in',['public','logged_users']),
            ('event_ticket_ids','!=',False),
            '|',('website_id','=',False),('website_id','=',website.id),
            '|',('company_id','=',False),('company_id','=',website.company_id.id),
        ],order='date_begin,id')
        cards=[]
        for e in events:
            if not catalog_pairs(e,website,now):continue
            cards.append('<article><h2>'+esc(e.name)+'</h2><p>'+esc(local(e.date_begin).strftime('%d.%m.%Y · %H:%M Uhr'))+'</p>'+link(G+'/tickets/event/'+str(e.id),'Tickets auswählen')+'</article>')
        return html_page('Eintrittskarten verschenken',(''.join(cards) or '<p>Momentan sind keine Eintrittskarten verfügbar.</p>')+link(BASE+'/vouchers','Gutscheine'))

    @http.route(G+'/tickets/event/<int:eid>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def ticket_event(self,eid,**kw):
        require_customer()
        c=cfg();website=request.website;now=fields.Datetime.now()
        if not c or not c.gift_enabled or not c.gift_ticket_enabled:raise NotFound()
        event=request.env['event.event'].sudo().with_company(website.company_id).browse(eid).exists()
        if not event:raise NotFound()
        pairs=catalog_pairs(event,website,now)
        if not pairs:raise NotFound()
        body=''
        last_slot=None
        for ticket,slot in pairs:
            if slot!=last_slot and slot:
                body+='<h2>'+esc(local(slot.start_datetime).strftime('%d.%m.%Y · %H:%M Uhr'))+'</h2>'
            last_slot=slot
            # Same pricelist/price display as the Odoo web ticket selection.
            # The actual confirmed quote is computed by the native sale line.
            t=ticket.with_context(pricelist=request.pricelist.id,website_id=website.id,quantity=1)
            price=t.price_reduce_taxinc
            curr=website.company_id.currency_id
            price=curr._convert(price,request.pricelist.currency_id,website.company_id,fields.Date.context_today(t))
            body+='<article><h2>'+esc(ticket.name)+'</h2>'
            if ticket.description:body+='<p>'+esc(ticket.description)+'</p>'
            body+='<p><strong>'+('Kostenlos' if request.pricelist.currency_id.is_zero(price) else money(price,request.pricelist.currency_id)+' inkl. MwSt.')+'</strong></p>'
            body+=form(G+'/tickets/buy/'+str(ticket.id)+'/'+str(slot.id if slot else 0),'Dieses Ticket verschenken','<input type="hidden" name="checkout_key" value="'+secrets.token_hex(32)+'">')+'</article>'
        return html_page(event.name,body+link(G+'/tickets','Andere Veranstaltung'))

    @http.route(G+'/tickets/buy/<int:tid>/<int:sid>',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def buy_ticket(self,tid,sid,checkout_key='',**kw):
        partner=require_customer();website=request.website;c=cfg();now=fields.Datetime.now()
        if not c or not c.gift_enabled or not c.gift_ticket_enabled or not isinstance(checkout_key,str) or not CODE.fullmatch(checkout_key):raise NotFound()
        ticket=request.env['event.event.ticket'].sudo().with_company(website.company_id).browse(tid).exists()
        slot=request.env['event.slot'].sudo().browse(sid).exists() if sid else request.env['event.slot'].sudo().browse()
        if not ticket or (sid and not slot):raise NotFound()
        # Isolate gifting from the customer's ordinary web cart and duplicate taps.
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)',(706281,partner.id))
        model=request.env['sale.order'].sudo().with_company(website.company_id).with_context(website_id=website.id)
        replay=model.search([('gl_gift_checkout_key','=',checkout_key)],limit=1)
        if replay:
            if replay.partner_id!=partner or replay.gl_gift_ticket_id!=ticket or replay.gl_gift_slot_id!=slot or replay.gl_gift_website_id!=website:raise NotFound()
            return request.redirect(G+'/purchased/'+str(replay.id),code=303)
        ticket.invalidate_recordset();ticket.event_id.invalidate_recordset()
        if slot:slot.invalidate_recordset()
        if not ticket_eligible(ticket,slot,website,fields.Datetime.now()):raise ValidationError('Dieses Ticket ist nicht mehr verfügbar.')
        drafts=model.search([('gl_gift_native_ticket','=',True),('gl_gift_ticket_id','=',tid),('gl_gift_slot_id','=',sid or False),
            ('gl_gift_website_id','=',website.id),('partner_id','=',partner.id),('state','in',['draft','sent'])],order='id desc')
        ongoing=drafts.filtered(lambda o:o.transaction_ids.filtered(lambda tx:tx.state in ('draft','pending','authorized','done')))
        if ongoing:return request.redirect(G+'/purchased/'+str(ongoing[0].id),code=303)
        # Create a native quotation for this unique form intent, using
        # standard Odoo pricing (never a client-provided price). The key
        # remains on that quotation for its entire life/replay protection.
        vals=website._prepare_sale_order_values(partner)
        # Do NOT set website_id: Odoo can otherwise resurrect this
        # draft as a normal abandoned website cart, mixing orders.
        vals['website_id']=False
        vals.update({'require_signature':False,'require_payment':True,'prepayment_percent':1.0,
            'gl_gift_native_ticket':True,'gl_gift_website_id':website.id,'gl_gift_kind':'ticket',
            'gl_gift_title':ticket.name,'gl_gift_token':secrets.token_hex(32),'gl_gift_checkout_key':checkout_key,
            'gl_gift_ticket_id':ticket.id,'gl_gift_slot_id':sid or False,'origin':'GROUNDLIFT App Eintrittsgeschenk',
            'order_line':[Command.create({'product_id':ticket.product_id.id,'product_uom_qty':1,
                'event_id':ticket.event_id.id,'event_ticket_id':tid,'event_slot_id':sid or False})]})
        o=model.create(vals)
        if o.amount_total<0 or not math.isfinite(o.amount_total):raise ValidationError('Ungültiger Ticketpreis.')
        if o.currency_id.is_zero(o.amount_total):
            o._gl_gift_reserve(fields.Datetime.now())
            o.write({'gl_gift_free':True,'require_payment':False})
            o.action_confirm()
            return request.redirect(G+'/purchased/'+str(o.id),code=303)
        return request.redirect(o.get_portal_url(query_string='&allow_payment=yes'),code=303)

    @http.route(G+'/buy/<int:offer_id>',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def buy(self,offer_id,**kw):
        partner=require_customer();now=fields.Datetime.now()
        offer=request.env['gl.app.gift.offer'].sudo().browse(offer_id).exists()
        from .friends import friend_context
        from ..models.friends import friend_offers
        directed=bool(kw.get('friend') or kw.get('event'))
        rel=friend=None
        if directed:
            try:rel,e,friend=friend_context(int(kw.get('friend','')),int(kw.get('event','')),'friend_gift')
            except (TypeError,ValueError):raise NotFound()
            if offer not in friend_offers(request.env,e,now):raise NotFound()
        if not eligible_offer(offer,now) or (offer.kind=='ticket' and cfg().gift_ticket_enabled):raise NotFound()
        request.env.cr.execute('SELECT id FROM gl_app_gift_offer WHERE id=%s FOR UPDATE',(offer.id,));offer.invalidate_recordset()
        if not eligible_offer(offer,fields.Datetime.now()):raise ValidationError('Geschenk nicht mehr verfügbar.')
        model=request.env['sale.order'].sudo().with_company(offer.company_id)
        drafts=model.search([('gl_gift_offer_id','=',offer.id),('partner_id','=',partner.id),('gl_gift_intended_partner_id','=',friend.id if friend else False),('state','in',['draft','sent'])],order='id desc')
        pending=drafts.filtered(lambda o:o.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done')))
        if pending:return request.redirect(G+'/purchased/'+str(pending[0].id),code=303)
        old=drafts.filtered(lambda o:not o.is_expired and o.gl_gift_kind==offer.kind and (offer.kind!='ticket' or o.gl_gift_ticket_id==offer.ticket_id) and (offer.kind!='bar' or o.gl_preorder_bar_id==offer.bar_id) and len(o.order_line)==1 and o.order_line.product_id==offer.product_id and o.currency_id.compare_amounts(o.amount_total,product_price(offer.product_id,offer.company_id,partner))==0)[:1]
        if old:o=old
        else:
            p=offer.product_id.with_company(offer.company_id)
            o=model.create({'partner_id':partner.id,'company_id':offer.company_id.id,'require_signature':False,'require_payment':True,'prepayment_percent':1.0,
                'gl_gift_offer_id':offer.id,'gl_gift_kind':offer.kind,'gl_gift_title':offer.name,'gl_gift_intended_partner_id':friend.id if friend else False,'gl_gift_friendship_id':rel.id if rel else False,
                'gl_gift_token':secrets.token_hex(32),'gl_gift_ticket_id':offer.ticket_id.id if offer.kind=='ticket' else False,
                'gl_preorder_bar_id':offer.bar_id.id if offer.kind=='bar' else False,'gl_preorder_bar_name':offer.bar_id.name if offer.kind=='bar' else False,
                'gl_preorder_bar_hint':offer.bar_id.pickup_hint if offer.kind=='bar' else False,'origin':'GROUNDLIFT App Geschenk',
                'order_line':[Command.create({'product_id':p.id,'product_uom_qty':1,'price_unit':p.lst_price,'discount':0})]})
            if o.currency_id!=offer.company_id.currency_id or o.amount_total<=0 or o.currency_id.compare_amounts(o.amount_total,product_price(p,offer.company_id,partner))!=0:
                raise ValidationError('Geschenkpreis und Kundenpreisliste prüfen.')
        return request.redirect(o.get_portal_url(query_string='&allow_payment=yes'),code=303)

    @http.route(G+'/purchased/<int:oid>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def purchased(self,oid,**kw):
        o=donor_order(oid)
        body='<article>'+gift_title(o)+'<p>'+money(o.amount_total,o.currency_id)+'</p>'
        paid=o._gl_gift_paid()
        if paid:o._gl_deliver_direct_gift()
        if paid and o.gl_gift_recipient_id:body+='<p>Geschenk wurde dem Empfängerkonto gutgeschrieben.</p>'
        elif paid and o.gl_gift_kind=='ticket' and (not o.gl_gift_registration_id or o.gl_gift_registration_id.state!='open' or (not o.gl_gift_registration_id.event_end_date or o.gl_gift_registration_id.event_end_date<=fields.Datetime.now())):
            body+='<p>Eintritt nicht mehr verfügbar. Bitte Groundlift kontaktieren.</p>'
        elif paid:
            token=o.gl_gift_token
            url='https://groundlift.odoo.com'+G+'/claim/'+token
            body+=('<p>Gebucht – bereit zum Verschenken!</p>' if o.gl_gift_free else '<p>Bezahlt – bereit zum Verschenken!</p>')+link(G+'/share/'+token,'Geschenk teilen')+'<label>Geschenklink zum Kopieren<input readonly value="'+esc(url)+'"></label>'
        else:
            body+='<p>Zahlung noch nicht bestätigt.</p>'
            if o.gl_gift_native_ticket and o.transaction_ids.filtered(lambda t:t.state=='draft'):
                body+='<p>Die Zahlung wurde bereits gestartet. Bei einem Abbruch wende dich bitte an Groundlift, damit die Reservierung sicher freigegeben werden kann.</p>'
            if o.state in ('draft','sent') and not o.is_expired and not o.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done') or (o.gl_gift_native_ticket and t.state=='draft')):
                body+=link(o.get_portal_url(query_string='&allow_payment=yes'),'Zur Zahlung')
        return html_page('Dein Geschenk',body+'</article>'+link(BASE+'/vouchers' if o.gl_gift_kind=='ticket' else G,'Zur Übersicht'),refresh=15 if not paid and o.state!='cancel' else False)

    @http.route(G+'/share/<string:token>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def share(self,token,**kw):
        if not CODE.fullmatch(token):raise NotFound()
        o=request.env['sale.order'].sudo().search([('gl_gift_token','=',token),('partner_id','=',require_customer().id)],limit=1)
        if not o or not o._gl_gift_paid() or o.gl_gift_recipient_id:raise NotFound()
        url='https://groundlift.odoo.com'+G+'/claim/'+token
        return html_page('Geschenk teilen','<p>Kopiere diesen Link und sende ihn an deinen Freund oder deine Freundin.</p><input readonly value="'+esc(url)+'">'+link(BASE+'/vouchers' if o.gl_gift_kind=='ticket' else G,'Zurück'))

    @http.route(G+'/code',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def code(self,code='',**kw):
        token=token_from_input(code)
        if not token:return html_page('Geschenk erhalten','<p>Der Link oder Code ist ungültig.</p>'+link(G,'Erneut versuchen'))
        return request.redirect(G+'/claim/'+token,code=303)

    @http.route(G+'/claim/<string:token>',type='http',auth='user',website=True,methods=['GET','POST'],sitemap=False)
    def claim(self,token,**kw):
        if not CODE.fullmatch(token):raise NotFound()
        partner=require_customer();o=request.env['sale.order'].sudo().search([('gl_gift_token','=',token)],limit=1)
        if not o:raise NotFound()
        if request.httprequest.method=='POST':lock_order(o)
        if o.gl_gift_intended_partner_id:o._gl_deliver_direct_gift()
        if o.gl_gift_recipient_id==partner:
            return request.redirect(BASE+'/vouchers' if o.gl_gift_kind=='ticket' else BASE+'/orders',code=303)
        if not claimable(o,partner,fields.Datetime.now()):
            return html_page('Geschenk nicht verfügbar','<p>Das Geschenk ist nicht verfügbar, bereits angenommen oder noch nicht bezahlt.</p>'+link(BASE+'/vouchers' if o.gl_gift_kind=='ticket' else G,'Meine Geschenke'))
        if request.httprequest.method=='POST':
            if o.gl_gift_kind=='ticket':
                r=o.gl_gift_registration_id
                request.env.cr.execute('SELECT id FROM event_registration WHERE id=%s FOR UPDATE',(r.id,));r.invalidate_recordset()
                if not claimable(o,partner,fields.Datetime.now()):raise ValidationError('Dieses Ticket ist nicht mehr verfügbar.')
            o.write({'gl_gift_recipient_id':partner.id,'gl_gift_claimed_at':fields.Datetime.now()})
            if o.gl_gift_kind=='ticket':
                r.write({'partner_id':partner.id,'name':partner.name,'email':partner.email or False,'phone':partner.phone or False,'barcode':r._get_random_barcode()})
                r._update_mail_schedulers()
            return request.redirect(BASE+'/vouchers' if o.gl_gift_kind=='ticket' else BASE+'/orders',code=303)
        return html_page('Du hast ein Geschenk!',gift_title(o)+'<p>Mit „Geschenk annehmen“ wird es deinem angemeldeten Kundenkonto fest gutgeschrieben.</p>'+form(G+'/claim/'+token,'Geschenk annehmen')+link(BASE+'/vouchers' if o.gl_gift_kind=='ticket' else G,'Zurück'))

    @http.route(G+'/redeem/<int:oid>',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def redeem(self,oid,**kw):
        o=gift_order(oid);partner=require_customer();lock_order(o)
        if o.gl_gift_recipient_id!=partner or o.gl_gift_kind!='bar' or not o._gl_gift_paid() or o.gl_preorder_collected_at:raise Forbidden()
        return request.redirect(BASE+'/orders',code=303)



class GiftPayment(VisitPayment):
    @http.route()
    def portal_order_transaction(self,order_id,access_token,**kwargs):
        o=request.env['sale.order'].sudo().browse(order_id).exists()
        if o and o.gl_gift_kind:
            if request.env.user._is_public() or o.partner_id!=request.env.user.partner_id:raise Forbidden()
            lock_order(o)
            now=fields.Datetime.now()
            if o.state not in ('draft','sent') or o.is_expired or o.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done') or (o.gl_gift_native_ticket and t.state=='draft')):
                raise ValidationError('Zahlung nicht mehr möglich oder bereits gestartet.')
            reserved=o.gl_gift_kind=='ticket' and o.gl_gift_registration_id and o.gl_gift_registration_id.state=='open'
            lines=o.order_line.filtered(lambda l:not l.display_type and not l.is_downpayment)
            if o.gl_gift_native_ticket:
                c=cfg();t=o.gl_gift_ticket_id;slot=o.gl_gift_slot_id;website=o.gl_gift_website_id
                if not c or not c.gift_enabled or not c.gift_ticket_enabled or not website or website.company_id!=o.company_id or not ticket_eligible(t,slot,website,now,reserved=reserved):
                    raise ValidationError('Geschenkticket nicht mehr verfügbar.')
                if len(lines)!=1 or lines.product_uom_qty!=1 or lines.product_id!=t.product_id or lines.event_id!=t.event_id or lines.event_ticket_id!=t or lines.event_slot_id!=slot:
                    raise ValidationError('Ticketangebot geändert. Bitte neu bestellen.')
            else:
                offer=o.gl_gift_offer_id;offer.invalidate_recordset()
                if not ((reserved and cfg() and cfg().gift_enabled and offer.active and offer.company_id==o.company_id) or eligible_offer(offer,now,o.company_id)):
                    raise ValidationError('Geschenk nicht mehr verfügbar.')
                if len(lines)!=1 or lines.product_uom_qty!=1 or lines.product_id!=offer.product_id or offer.kind!=o.gl_gift_kind or (o.gl_gift_kind=='ticket' and offer.ticket_id!=o.gl_gift_ticket_id) or (o.gl_gift_kind=='bar' and offer.bar_id!=o.gl_preorder_bar_id):
                    raise ValidationError('Geschenkangebot geändert. Bitte neu bestellen.')
            try:amount=float(kwargs.get('amount'))
            except (TypeError,ValueError):raise ValidationError('Ungültiger Zahlungsbetrag.')
            if not math.isfinite(amount) or o.amount_total<=0 or o.currency_id.compare_amounts(amount,o.amount_total)!=0:raise ValidationError('Der vollständige Betrag ist erforderlich.')
            o._gl_gift_reserve(now)
            kwargs['landing_route']=G+'/purchased/'+str(o.id)
        return super().portal_order_transaction(order_id,access_token,**kwargs)


class GiftTicketDownload(EventController):
    @http.route()
    def event_my_tickets(self,event_id,registration_ids,tickets_hash,badge_mode=False,responsive_html=False):
        # Standard Odoo PDF/email links also need account ownership checks
        # for gift tickets. Ordinary ticket hashes and routes are unchanged.
        try:
            ids=json.loads(registration_ids or '[]')
            if not isinstance(ids,list) or any(type(i)!=int or i<=0 for i in ids):raise ValueError()
        except (ValueError,TypeError):
            raise NotFound()
        gift_regs=request.env['event.registration'].sudo().search([('id','in',ids),('event_id','=',event_id),('gl_gift_order_id','!=',False)])
        if gift_regs:
            if request.env.user._is_public():raise NotFound()
            p=request.env.user.partner_id
            if any(r.gl_gift_order_id.gl_gift_recipient_id!=p or not r._gl_gift_ticket_valid() or not r.event_end_date or r.event_end_date<=fields.Datetime.now() or r.state not in ('open','done') for r in gift_regs):
                raise NotFound()
        return super().event_my_tickets(event_id,registration_ids,tickets_hash,badge_mode=badge_mode,responsive_html=responsive_html)
