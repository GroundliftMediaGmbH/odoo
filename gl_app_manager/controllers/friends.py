"""Explicit contact invitations; no private address-book upload."""
import re
import secrets
from datetime import timedelta
from urllib.parse import quote
from odoo import http, fields
from odoo.http import request
from werkzeug.exceptions import NotFound, Forbidden
from .preorder import BASE, cfg, require_customer, esc, form, link, html_page
from ..models.friends import digest, own_attendance, public_event, friend_offers

F=BASE+'/friends'
TOKEN=re.compile(r'[0-9a-f]{64}')

def friend_context(rid,eid,kind):
    p=require_customer().sudo(); c=cfg(); now=fields.Datetime.now()
    rel=request.env['gl.app.friendship'].sudo().browse(rid).exists()
    e=request.env['event.event'].sudo().browse(eid).exists()
    if not c or not c.friends_enabled or not rel or not rel.permitted(p) or not e or not public_event(e,now):raise NotFound()
    if (e.website_id and e.website_id!=request.website) or (e.company_id and e.company_id!=request.website.company_id):raise NotFound()
    friend=rel.other(p)
    if kind in ('friend_interest','friend_plan'):
        if not rel.signal_allowed(p,e,kind,now):raise NotFound()
    elif kind=='friend_join':
        if not own_attendance(request.env,friend,e,True):raise NotFound()
    elif kind=='friend_gift':
        if not (e.date_begin<=now+timedelta(minutes=max(1,min(180,c.friends_gift_minutes or 60))) and own_attendance(request.env,friend,e) and friend_offers(request.env,e,now)):raise NotFound()
    else:raise NotFound()
    return rel,e,friend

class Friends(http.Controller):
    @http.route(F,type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def friends(self,**kw):
        p=require_customer().sudo();c=cfg()
        if not c or not c.friends_enabled:return html_page('Freunde','<p>Diese Funktion ist momentan nicht aktiviert.</p>'+form(F+'/privacy','Besuche nicht mehr teilen','<input type="hidden" name="enabled" value="0">'))
        from .contact_discovery import discover_html,automatic_html
        rows=request.env['gl.app.friendship'].sudo().search(['|',('a_id','=',p.id),('b_id','=',p.id)])
        body='<div class="crew-page"><section><h2>Meine Freunde</h2>'
        count=0
        for rel in rows:
            if not rel.permitted(p):continue
            count+=1
            status='Verbunden'
            if not rel.automatic:
                from ..models.contact_discovery import manual_relationship,approved_reciprocal
                status='Ihr teilt eure Merkliste' if manual_relationship(rel,p) or approved_reciprocal(rel,p,fields.Datetime.now()) else 'Merkliste noch nicht geteilt'
            body+='<article class="crew-friend"><strong>'+esc(rel.other(p).name)+'</strong><small>'+esc(status)+'</small><details><summary>Weitere Optionen</summary>'+form(F+'/remove/'+str(rel.id),'Freundschaft entfernen')+'</details></article>'
        if not count:body+='<p>Noch keine Freunde verbunden.</p>'
        body+='</section>'
        automatic=automatic_html(p)
        if automatic:body+='<section>'+automatic+'</section>'
        if p.gl_friend_share:
            body+='<section><h2>Freunde einladen</h2>'+form(F+'/invite','Freunde einladen')
            body+='<details><summary>Einladung annehmen</summary>'+form(F+'/code','Einladung annehmen','<label>Einladungslink oder Code<input name="code" required maxlength="250"></label>')+'</details></section>'
        body+='<section><details'+('' if p.gl_friend_share else ' open')+'><summary>Freigaben</summary>'
        body+='<p>Lass bestätigte Freunde wissen, welche Events du besuchst. Du kannst das jederzeit ausschalten.</p>'
        body+=form(F+'/privacy','Besuche nicht mehr teilen' if p.gl_friend_share else 'Besuche mit Freunden teilen','<input type="hidden" name="enabled" value="'+('0' if p.gl_friend_share else '1')+'">')
        if p.gl_friend_share:
            explanation='Zeige bestätigten Freunden, welche Events du spannend findest und für welche du ein Ticket hast. Nur wenn ihr beide zustimmt. Du kannst das jederzeit ausschalten.'
            body+='<h2>Merkliste &amp; Tickets</h2>'+form(F+'/favorite-privacy','Merkliste und Tickets nicht mehr teilen' if p.gl_friend_favorites_share else 'Merkliste und Tickets teilen','<p>'+esc(explanation)+'</p><input type="hidden" name="enabled" value="'+('0' if p.gl_friend_favorites_share else '1')+'">')
        body+='</details></section>'
        discovery=discover_html(p)
        if discovery:body+='<section><details><summary>Mehr zu deinen Kontakten</summary>'+discovery+'</details></section>'
        return html_page('Meine Crew',body+link(BASE+'/orders','Meine Vorbestellungen')+'</div>')

    @http.route(F+'/privacy',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def privacy(self,enabled='0',**kw):
        p=require_customer().sudo()
        if enabled=='1' and not (cfg() and cfg().friends_enabled):raise Forbidden()
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(613728437,))
        p.gl_friend_share=enabled=='1'
        if not p.gl_friend_share:
            from ..models.contact_discovery import clear_manual_favorites
            p.gl_friend_favorites_share=False
            clear_manual_favorites(request.env,p)
            request.env['gl.app.friend.invite'].sudo().search([('partner_id','=',p.id)]).unlink()
            from .contact_discovery import remove_discovery
            remove_discovery(p)
        return request.redirect(F,code=303)

    @http.route(F+'/favorite-privacy',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def favorite_privacy(self,enabled='0',**kw):
        from ..models.contact_discovery import clear_manual_favorites,trigger_community
        p=require_customer().sudo()
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(613728437,))
        p.invalidate_recordset()
        if enabled not in ('0','1'):raise Forbidden()
        if enabled=='1' and not (cfg() and cfg().friends_enabled and p.gl_friend_share):raise Forbidden()
        p.gl_friend_favorites_share=enabled=='1'
        if not p.gl_friend_favorites_share:clear_manual_favorites(request.env,p)
        else:trigger_community(request.env)
        return request.redirect(F,code=303)

    @http.route(F+'/invite',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def invite(self,**kw):
        p=require_customer().sudo()
        if not (cfg() and cfg().friends_enabled and p.gl_friend_share):raise Forbidden()
        model=request.env['gl.app.friend.invite'].sudo()
        model.search([('partner_id','=',p.id)]).unlink()
        token=secrets.token_hex(32)
        model.create({'partner_id':p.id,'token_hash':digest(token),'valid_until':fields.Datetime.now()+timedelta(days=7)})
        url='https://groundlift.odoo.com'+F+'/accept/'+token
        return html_page('Freund einladen','<p>Die Einladung ist einmalig und sieben Tage gültig. Dein Freund entscheidet selbst, ob er sie annimmt.</p>'+link(F+'/share/'+token,'Kontakt auswählen & Einladung senden')+link(F+'/share-general/'+token,'Über WhatsApp oder andere Apps teilen')+'<input readonly value="'+esc(url)+'">'+link(F,'Zurück'))

    @http.route([F+'/share/<string:token>',F+'/share-general/<string:token>'],type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def share(self,token,**kw):
        if not TOKEN.fullmatch(token):raise NotFound()
        p=require_customer().sudo()
        if not request.env['gl.app.friend.invite'].sudo().search_count([('partner_id','=',p.id),('valid_until','>',fields.Datetime.now()),('token_hash','=',digest(token))],limit=1):raise NotFound()
        return html_page('Einladung teilen','<p>Kopiere diesen Einladungslink und sende ihn an deinen Freund.</p><input readonly value="'+esc('https://groundlift.odoo.com'+F+'/accept/'+token)+'">'+link(F,'Meine Crew'))

    @http.route(F+'/code',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def code(self,code='',**kw):
        if code.startswith('https://groundlift.odoo.com'+F+'/accept/'):code=code.rsplit('/',1)[-1]
        if not TOKEN.fullmatch(code.strip()):raise NotFound()
        return request.redirect(F+'/accept/'+code.strip(),code=303)

    @http.route(F+'/accept/<string:token>',type='http',auth='user',website=True,methods=['GET','POST'],sitemap=False)
    def accept(self,token,**kw):
        p=require_customer().sudo()
        if not TOKEN.fullmatch(token) or not (cfg() and cfg().friends_enabled):raise NotFound()
        row=request.env['gl.app.friend.invite'].sudo().search([('token_hash','=',digest(token)),('valid_until','>',fields.Datetime.now())],limit=1)
        if not row or row.partner_id==p or not row.partner_id.gl_friend_share:raise NotFound()
        other=row.partner_id
        if request.httprequest.method=='POST':
            request.env.cr.execute('SELECT id FROM gl_app_friend_invite WHERE id=%s FOR UPDATE',(row.id,))
            if not request.env.cr.fetchone():raise NotFound()
            row.invalidate_recordset()
            if not row.exists() or row.valid_until<=fields.Datetime.now() or not other.gl_friend_share:raise NotFound()
            a,b=sorted([p.id,other.id])
            request.env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)',(a,b))
            model=request.env['gl.app.friendship'].sudo()
            existing=model.search([('a_id','=',a),('b_id','=',b)],limit=1)
            if existing:existing.write({'automatic':False,'blocked':False})
            else:model.create({'a_id':a,'b_id':b})
            p.gl_friend_share=True
            row.unlink()
            return request.redirect(F,code=303)
        return html_page('Deine Crew wächst!','<p>'+esc(other.name)+' möchte sich mit dir verbinden. Wenn du annimmst, teile deine bevorstehenden besuchten Events und Check-ins mit deinen bestätigten Freunden. Du kannst diese Freigabe jederzeit ausschalten.</p>'+form(F+'/accept/'+token,'Freundschaft bestätigen')+link(F,'Nein, danke'))

    @http.route(F+'/remove/<int:rid>',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def remove(self,rid,**kw):
        p=require_customer().sudo();rel=request.env['gl.app.friendship'].sudo().browse(rid).exists()
        if not rel or not rel.other(p):raise NotFound()
        rel.blocked=True
        return request.redirect(F,code=303)

    @http.route(F+'/notice/<int:rid>/<int:eid>/<string:kind>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def notice(self,rid,eid,kind,**kw):
        try:rel,e,friend=friend_context(rid,eid,kind)
        except NotFound:return html_page('Hinweis nicht mehr verfügbar','<p>Dieser Veranstaltungshinweis ist nicht mehr aktuell.</p>'+link(F,'Meine Crew'))
        if kind in ('friend_join','friend_plan','friend_interest'):return request.redirect('/groundlift/app/buy?target='+quote('/event/'+str(e.id)+'/register',safe=''),code=303)
        return request.redirect(BASE+'/gifts?friend='+str(rel.id)+'&event='+str(e.id),code=303)
