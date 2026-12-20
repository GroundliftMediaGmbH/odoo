"""An authenticated, explicitly initiated scan; only keyed phone digests
of opted-in accounts and short-lived match IDs persist."""
from datetime import timedelta
import json
import secrets
import re
from odoo import fields,http
from odoo.http import request
from werkzeug.exceptions import Forbidden,NotFound
from .preorder import BASE, cfg, require_customer, esc, form, link, html_page
from .location import reply
from ..models.contact_discovery import phone_digest,keyed_digest,discovery_secret,valid_hashes

F=BASE+'/friends'
SESSION='gl_contact_scan_v1'

def profiles():
    return request.env['gl.app.contact.profile'].sudo()

def matches():
    return request.env['gl.app.contact.match'].sudo()

def profile(p):
    return profiles().search([('partner_id','=',p.id)],limit=1)

def enabled():
    c=cfg()
    return bool(c and c.friends_enabled and c.friends_contact_enabled)

def paired(p):
    return bool(request.env['gl.app.visit.device'].sudo().search_count([('partner_id','=',p.id),('last_seen','>=',fields.Datetime.now()-timedelta(days=90))],limit=1))

def remove_discovery(p):
    profile(p).unlink()
    matches().search(['|',('sender_id','=',p.id),('recipient_id','=',p.id)]).unlink()
    request.session.pop(SESSION,None)

def discover_html(p):
    row=profile(p)
    if not enabled() or not p.gl_friend_share:
        return form(F+'/discovery/disable','Auffindbarkeit und Kontaktvorschläge löschen') if row else ''
    body='<h2>Kontakte abgleichen</h2>'
    if not row and not paired(p):return body+'<p>Verbinde zuerst dein Kundenkonto mit der App, um Kontakte abzugleichen.</p>'
    if not row:
        # Consent text intentionally not remotely editable.
        body+='<p>Freiwillig: Andere teilnehmende App-Nutzer können dein Konto über deine selbst angegebene Telefonnummer finden. Erst nach beidseitiger Freundschaftsbestätigung werden Veranstaltungsbesuche geteilt. Beim Abgleich verarbeitet der Server einmalig Prüfsummen deiner Telefonnummern aus dem Adressbuch. Namen, Nachrichten und Kontaktfotos werden nicht übertragen. Prüfsummen sind nicht anonym. Die angegebene Telefonnummer wird nicht per SMS verifiziert; ein Treffer ist nur ein Vorschlag. Du kannst die Auffindbarkeit jederzeit ausschalten.</p>'
        body+=form(F+'/discovery/enable','Auffindbar werden','<label>Eigene Telefonnummer im internationalen Format (+49 …)<input name="phone" type="tel" required maxlength="20" placeholder="+491701234567"></label>')
        return body
    body+=form(F+'/discovery/disable','Auffindbarkeit und Kontaktvorschläge löschen')
    if not paired(p):
        return body+'<p>Verbinde zuerst dein Kundenkonto mit der App, um Kontakte abzugleichen.</p>'
    nonce=secrets.token_hex(32)
    request.session[SESSION]={'token':nonce,'partner':p.id,'until':(fields.Datetime.now()+timedelta(minutes=10)).isoformat()}
    body+='<p>Finde andere freiwillig auffindbare App-Nutzer aus deinen Kontakten.</p>'+link(F+'/scan/'+nonce,'Telefonkontakte abgleichen')
    now=fields.Datetime.now()
    rows=matches().search([('expires_at','>',now),'|',('sender_id','=',p.id),'&',('recipient_id','=',p.id),('state','=','pending')],limit=200)
    for m in rows:
        other=m.recipient_id if m.sender_id==p else m.sender_id
        if not other.gl_friend_share or not profile(other):continue
        if m.sender_id==p and m.state=='suggested':
            body+='<article><h2>'+esc(other.name)+'</h2>'+form(F+'/discovery/request/'+str(m.id),'Freundschaft anfragen')+'</article>'
        elif m.sender_id==p and m.state=='pending':
            body+='<article><h2>'+esc(other.name)+'</h2><p>Anfrage gesendet</p>'+form(F+'/discovery/decline/'+str(m.id),'Anfrage zurückziehen')+'</article>'
        elif m.recipient_id==p and m.state=='pending':
            body+='<article><h2>'+esc(other.name)+'</h2><p>Möchte sich mit dir verbinden.</p>'+form(F+'/discovery/accept/'+str(m.id),'Freundschaft bestätigen & freigeben')+form(F+'/discovery/decline/'+str(m.id),'Ablehnen')+'</article>'
    return body

class ContactDiscovery(http.Controller):
    @http.route(F+'/discovery/enable',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def enable(self,phone='',**kw):
        p=require_customer().sudo()
        if not enabled() or not p.gl_friend_share or not paired(p):raise Forbidden()
        phone=re.sub(r'[\s().-]','',phone or '')
        dg=phone_digest(phone)
        if not dg:return html_page('Telefonnummer prüfen','<p>Bitte gib deine Nummer im internationalen Format ein, zum Beispiel +491701234567.</p>'+link(F,'Zurück'))
        if not profile(p):
            profiles().create({'partner_id':p.id,'phone_key':keyed_digest(discovery_secret(request.env),dg)})
        return request.redirect(F,code=303)

    @http.route(F+'/discovery/disable',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def disable(self,**kw):
        remove_discovery(require_customer().sudo())
        return request.redirect(F,code=303)

    @http.route(F+'/scan/<string:token>',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def scan_fallback(self,token,**kw):
        return html_page('Telefonkontakte abgleichen','<p>Der Kontaktabgleich ist nur in der Android-App verfügbar.</p>'+link(F,'Meine Crew'))

    @http.route(F+'/scan',type='http',auth='user',methods=['POST'],csrf=False,sitemap=False)
    def scan(self,**kw):
        p=require_customer().sudo()
        req=request.httprequest
        row=profile(p)
        if not enabled() or not p.gl_friend_share or not row or not paired(p):return reply({'ok':False},403)
        if req.mimetype!='application/json' or not req.content_length or req.content_length>110000:return reply({'ok':False},400)
        nonce=request.session.get(SESSION) or {}
        now=fields.Datetime.now()
        token=req.headers.get('X-GL-Contact-Scan','')
        if not isinstance(nonce,dict) or nonce.get('partner')!=p.id or nonce.get('token')!=token or nonce.get('until','')<=now.isoformat():return reply({'ok':False},403)
        try:hashes=valid_hashes(json.loads(req.get_data())['hashes'])
        except (ValueError,TypeError,KeyError):return reply({'ok':False},400)
        if hashes is None:return reply({'ok':False},400)
        # Row mutation serializes scans. A consumed page nonce cannot be reused.
        request.env.cr.execute('SELECT id FROM gl_app_contact_profile WHERE id=%s FOR UPDATE',(row.id,))
        if not request.env.cr.fetchone():return reply({'ok':False},403)
        row.invalidate_recordset()
        if row.last_scan and row.last_scan>now-timedelta(minutes=5):return reply({'ok':False,'reason':'rate'},429)
        # Per-account limit persists across discoverability on/off; no
        # address-book fingerprints are retained for unmatched numbers.
        request.env.cr.execute('''UPDATE res_partner SET gl_friend_scan_day=%s,
            gl_friend_scan_count=CASE WHEN gl_friend_scan_day=%s THEN COALESCE(gl_friend_scan_count,0)+1 ELSE 1 END
            WHERE id=%s AND (gl_friend_scan_day IS DISTINCT FROM %s OR COALESCE(gl_friend_scan_count,0)<3) RETURNING id''',
            (now.date(),now.date(),p.id,now.date()))
        if not request.env.cr.fetchone():return reply({'ok':False,'reason':'daily'},429)
        row.last_scan=now
        request.session.pop(SESSION,None)
        key=discovery_secret(request.env)
        keys=[keyed_digest(key,h) for h in hashes]
        candidates=profiles().search([('phone_key','in',keys),('partner_id.gl_friend_share','=',True)],limit=3000)
        # Duplicate claims are ambiguous; never assert verified phone ownership.
        from collections import Counter
        counts=Counter(c.phone_key for c in candidates)
        existing=request.env['gl.app.friendship'].sudo().search(['|',('a_id','=',p.id),('b_id','=',p.id)])
        linked={r.other(p).id for r in existing}
        old=matches().search([('sender_id','=',p.id)])
        old.filtered(lambda m:m.state=='suggested' or m.expires_at<=now).unlink()
        pending=set(old.exists().mapped('recipient_id').ids)
        new=[]
        for c in candidates:
            if c.partner_id==p or c.partner_id.id in linked or c.partner_id.id in pending or counts[c.phone_key]!=1:continue
            if len(new)>=100:break
            new.append({'sender_id':p.id,'recipient_id':c.partner_id.id,'expires_at':now+timedelta(days=7)})
        if new:matches().create(new)
        return reply({'ok':True,'matched':len(new)})

    @http.route(F+'/discovery/<string:action>/<int:mid>',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def act(self,action,mid,**kw):
        p=require_customer().sudo();m=matches().browse(mid).exists();now=fields.Datetime.now()
        if not m or p not in (m.sender_id,m.recipient_id):raise NotFound()
        request.env.cr.execute('SELECT id FROM gl_app_contact_match WHERE id=%s FOR UPDATE',(m.id,))
        if not request.env.cr.fetchone():raise NotFound()
        m.invalidate_recordset()
        if action=='decline':
            m.write({'state':'declined','expires_at':now+timedelta(days=30)})
            return request.redirect(F,code=303)
        if not enabled() or m.expires_at<=now or not all(q.gl_friend_share and profile(q) for q in (m.sender_id,m.recipient_id)):raise NotFound()
        if action=='request' and m.sender_id==p and m.state=='suggested':
            m.write({'state':'pending','expires_at':now+timedelta(days=7)})
        elif action=='accept' and m.recipient_id==p and m.state=='pending':
            a,b=sorted([m.sender_id.id,m.recipient_id.id])
            request.env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)',(a,b))
            model=request.env['gl.app.friendship'].sudo()
            if not model.search_count([('a_id','=',a),('b_id','=',b)],limit=1):model.create({'a_id':a,'b_id':b})
            matches().search(['|','&',('sender_id','=',a),('recipient_id','=',b),'&',('sender_id','=',b),('recipient_id','=',a)]).unlink()
        else:raise NotFound()
        return request.redirect(F,code=303)
