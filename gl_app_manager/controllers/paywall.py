import secrets
from math import ceil
from datetime import timedelta
from html import escape
from odoo import http, fields, Command
from odoo.http import request
from odoo.exceptions import ValidationError
from werkzeug.exceptions import NotFound, Forbidden
from odoo.addons.sale.controllers.portal import PaymentPortal as SalePaymentPortal
from ..models.paywall import vimeo_embed, access_state
from .location import NO_STORE, cfg

BASE='/groundlift/app/watch/'
SESSION='gl_media_view_session_v1'

def media(cid):
    r=request.env['gl.app.content'].sudo().browse(cid).exists()
    c=cfg()
    if not r or not r.paywall_product_id or (c and not c.live) or not r._media_available(fields.Datetime.now()): raise NotFound()
    return r

def lock(r):
    # Serialize claims, preview starts and order creation for this media/account.
    request.env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)',(r.id,request.env.user.partner_id.id))

def orders(r):
    return request.env['sale.order'].sudo().search([('gl_media_content_id','=',r.id),('partner_id','=',request.env.user.partner_id.id),('state','!=','cancel')],order='id desc')

def session_id():
    value=request.session.get(SESSION)
    if not value:
        value=secrets.token_hex(32); request.session[SESSION]=value
    return value

def usable(r):
    now=fields.Datetime.now(); token=session_id()
    paid=orders(r).filtered(lambda o:o._gl_media_paid())
    for o in paid:
        if access_state(o.gl_media_mode,o.gl_media_started,o.gl_media_session==token,o.gl_media_until,now)=='full': return o,'full'
    for o in paid:
        if access_state(o.gl_media_mode,o.gl_media_started,False,o.gl_media_until,now)=='new': return o,'new'
    return None,''

def preview(r):
    return request.env['gl.app.media.preview'].sudo().search([('content_id','=',r.id),('partner_id','=',request.env.user.partner_id.id)],limit=1)

def form(r,action,label,auto=False):
    return (f'<form method="post" action="{BASE}{r.id}/{action}"'+(' id="gl-auto"' if auto else '')+'>'
            f'<input type="hidden" name="csrf_token" value="{escape(request.csrf_token(),quote=True)}">'
            f'<button type="submit">{escape(label)}</button></form>')

def page(r,body,seconds=0,auto=False):
    html=('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
          '<meta name="color-scheme" content="dark"><meta name="robots" content="noindex,nofollow"><title>Groundlift</title>'
          '<link rel="stylesheet" href="/gl_app_manager/static/src/paywall.css?v=2"></head><body><main>'
          +body+f'</main><div id="gl-watch" data-seconds="{max(0,int(seconds))}" data-return="{BASE}{r.id}" data-auto="{int(auto)}"></div>'
          '<script src="/gl_app_manager/static/src/paywall.js?v=2" defer></script></body></html>')
    from .app_copy import app_markup
    return request.make_response(app_markup(html),headers=[(k,v) for k,v in NO_STORE if k!='Referrer-Policy']+[('Content-Type','text/html; charset=utf-8'),('Referrer-Policy','strict-origin-when-cross-origin'),('X-Frame-Options','DENY'),('Content-Security-Policy',"default-src 'self'; frame-src https://player.vimeo.com https://vimeo.com; style-src 'self'; script-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")])

def player(url, timed=False):
    return '<iframe id="gl-player" title="Videoplayer" allow="autoplay; fullscreen; encrypted-media; picture-in-picture ' + ("'none'" if timed else "*") + '" allowfullscreen referrerpolicy="strict-origin-when-cross-origin" src="'+escape(url,quote=True)+'"></iframe>'

class Watch(http.Controller):
    @http.route(BASE+'<int:cid>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def watch(self,cid,**kw):
        r=media(cid); now=fields.Datetime.now(); order,state=usable(r); p=preview(r)
        title='<h1>'+escape(r.name)+'</h1>'
        if state=='new': return page(r,title+form(r,'play','Wiedergabe starten',True),auto=True)
        if state=='full':
            # On the immediate post-payment landing, continue at the preview boundary for VOD.
            offset=p.seconds if p and p.expires<=now and r.kind=='video' and kw.get('resume')=='1' else 0
            seconds=0
            deadlines=[d for d in (r.end,r.publish_until,order.gl_media_until if order.gl_media_mode=='once' else None) if d]
            if deadlines: seconds=max(1,ceil((min(deadlines)-now).total_seconds()))
            return page(r,player(vimeo_embed(r.url,offset),timed=bool(seconds)),seconds)
        gross,currency=r._paywall_price()
        price=('{:,.2f}'.format(gross).replace(',','X').replace('.',',').replace('X','.'))+' '+('€' if currency.name=='EUR' else currency.name)
        buy=form(r,'buy','Jetzt kaufen – '+price)
        if r.preview_minutes and p and p.expires>now:
            deadline=min([p.expires]+[d for d in (r.end,r.publish_until) if d])
            return page(r,player(vimeo_embed(r.url),timed=True)+title+'<p>Gratis-Vorschau · noch <strong id="gl-remaining"></strong> · danach '+escape(price)+'</p>'+buy,max(1,ceil((deadline-now).total_seconds())))
        offer=title+'<p>Einmalig '+escape(price)+' inkl. MwSt.</p><p>'+('Dauerhaft ansehen, solange der Inhalt angeboten wird.' if r.paywall_mode=='forever' else 'Eine Wiedergabesitzung (bis zu 6 Stunden).')+'</p>'
        if r.preview_minutes and not p and kw.get('resume')!='1':
            return page(r,offer+form(r,'preview',f'{r.preview_minutes} Minuten gratis reinschnuppern',True)+buy,auto=True)
        if p: offer+='<p>Die Gratis-Vorschau ist beendet.</p>'
        if kw.get('resume')=='1': offer+='<p>Die Zahlung ist noch nicht bestätigt. Bitte später erneut öffnen.</p>'
        return page(r,offer+buy)

    @http.route(BASE+'<int:cid>/preview',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def start_preview(self,cid,**kw):
        r=media(cid); lock(r)
        if not r.preview_minutes or not vimeo_embed(r.url): raise Forbidden()
        if usable(r)[0]: return request.redirect(BASE+str(cid),code=303)
        if not preview(r):
            now=fields.Datetime.now(); seconds=r.preview_minutes*60
            end=min([now+timedelta(seconds=seconds)]+[d for d in (r.end,r.publish_until) if d])
            request.env['gl.app.media.preview'].sudo().create({'content_id':r.id,'partner_id':request.env.user.partner_id.id,'started':now,'expires':end,'seconds':seconds})
        return request.redirect(BASE+str(cid),code=303)

    @http.route(BASE+'<int:cid>/play',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def play(self,cid,**kw):
        r=media(cid); lock(r); order,state=usable(r)
        if state=='new':
            now=fields.Datetime.now()
            order.write({'gl_media_started':now,'gl_media_until':now+timedelta(hours=6),'gl_media_session':session_id()})
        elif state!='full': raise Forbidden()
        return request.redirect(BASE+str(cid)+'?resume=1',code=303)

    @http.route(BASE+'<int:cid>/buy',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def buy(self,cid,**kw):
        r=media(cid); lock(r)
        if usable(r)[0]: return request.redirect(BASE+str(cid),code=303)
        company=r.paywall_company_id; product=r.paywall_product_id.with_company(company); partner=request.env.user.partner_id
        if not product.active or not product.sale_ok: raise Forbidden()
        # Separate quotation, no use of website cart or global checkout session.
        pending=orders(r).filtered(lambda o:o.gl_media_product_id==product and o.transaction_ids.filtered(lambda t:t.state in ('pending','authorized') or (t.state=='done' and not t.is_post_processed)))
        if pending: return request.redirect(pending[0].get_portal_url(),code=303)
        old=orders(r).filtered(lambda o:o.state in ('draft','sent') and not o.is_expired and o.gl_media_product_id==product and o.gl_media_mode==r.paywall_mode and o.company_id==company)
        for order in old:
            if order.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done')):
                return request.redirect(order.get_portal_url(query_string='&allow_payment=yes'),code=303)
        order=old[:1]
        if not order:
            order=request.env['sale.order'].sudo().with_company(company).create({'partner_id':partner.id,'company_id':company.id,'require_signature':False,'require_payment':True,'prepayment_percent':1.0,'gl_media_content_id':r.id,'gl_media_product_id':product.id,'gl_media_mode':r.paywall_mode,'origin':'GROUNDLIFT Mediathek','order_line':[Command.create({'product_id':product.id,'product_uom_qty':1,'price_unit':product.lst_price,'discount':0})]})
        # Require the company currency and positive gross; Odoo fiscal position can change tax for customer.
        if order.currency_id!=company.currency_id or order.amount_total<=0: raise ValidationError('Paywall: Bitte Produktpreis, Währung und Kundenpreisliste prüfen.')
        gross,_currency=r._paywall_price()
        if company.currency_id.compare_amounts(order.amount_total,gross)!=0:
            # Keep the displayed consumer gross price fixed even when fiscal positions change the tax mix.
            line=order.order_line.filtered(lambda l:not l.display_type and not l.is_downpayment)
            if len(line)!=1: raise ValidationError('Ungültige Medienbestellung.')
            low,high=0.0,max(gross*3,product.lst_price*3,1.0)
            for i in range(40):
                mid=(low+high)/2
                value=line.tax_ids.compute_all(mid,currency=company.currency_id,quantity=1,product=product,partner=partner)['total_included']
                if value<gross: low=mid
                else: high=mid
            line.write({'price_unit':(low+high)/2,'discount':0})
            if company.currency_id.compare_amounts(order.amount_total,gross)!=0:
                raise ValidationError('Der angezeigte Bruttopreis kann mit dieser Steuerkonfiguration nicht exakt berechnet werden. Bitte Groundlift kontaktieren.')
        return request.redirect(order.get_portal_url(query_string='&allow_payment=yes'),code=303)

class MediaPayment(SalePaymentPortal):
    @http.route()
    def portal_order_transaction(self,order_id,access_token,**kwargs):
        order=request.env['sale.order'].sudo().browse(order_id).exists()
        if order and order.gl_media_content_id:
            if request.env.user._is_public() or order.partner_id!=request.env.user.partner_id: raise Forbidden()
            content=media(order.gl_media_content_id.id)
            if content.paywall_product_id!=order.gl_media_product_id or content.paywall_mode!=order.gl_media_mode: raise ValidationError('Das Medienangebot wurde geändert. Bitte erneut öffnen.')
            if order.state not in ('draft','sent') or order.is_expired or order._gl_media_paid(): raise ValidationError('Diese Medienbestellung ist nicht mehr zahlbar.')
            request.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR NO KEY UPDATE',(order.id,))
            order.invalidate_recordset()
            if order.state not in ('draft','sent') or order.transaction_ids.filtered(lambda t:t.state in ('pending','authorized','done')): raise ValidationError('Für diese Bestellung läuft bereits eine Zahlung.')
            try: amount=float(kwargs.get('amount'))
            except (TypeError,ValueError): raise ValidationError('Ungültiger Zahlungsbetrag.')
            import math
            if not math.isfinite(amount) or order.currency_id.compare_amounts(amount,order.amount_total)!=0: raise ValidationError('Der vollständige Betrag ist erforderlich.')
            kwargs['landing_route']=BASE+str(order.gl_media_content_id.id)+'?resume=1'
        return super().portal_order_transaction(order_id,access_token,**kwargs)
