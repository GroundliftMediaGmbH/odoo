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
    request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(613728437,))
    request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(706285,))
    dev=request.env['gl.app.visit.device'].sudo()
    dev.search([('partner_id','=',p.id)]).write({'auto_contacts':False,'contact_partner_ids':[(5,0,0)],'favorite_event_ids':[(5,0,0)],'contact_scan_at':False})
    dev.search([('contact_partner_ids','in',[p.id])]).write({'contact_partner_ids':[(3,p.id,0)]})
    profile(p).unlink()
    request.env['gl.app.contact.confirmation'].sudo().search([('rejected','=',False),'|',('a_id','=',p.id),('b_id','=',p.id)]).unlink()
    request.env['gl.app.friendship'].sudo().search(['|',('a_id','=',p.id),('b_id','=',p.id)]).write({'contact_confirmed':False})
    request.env['gl.app.contact.verification'].sudo().search([('partner_id','=',p.id)]).write({'consumed':True})
    matches().search(['|',('sender_id','=',p.id),('recipient_id','=',p.id)]).unlink()
    request.session.pop(SESSION,None)

def discover_html(p):
    row=profile(p)
    if row and (row.verified_key or row.hint_selected) and not p.gl_friend_share:return ''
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
            existing=model.search([('a_id','=',a),('b_id','=',b)],limit=1)
            if existing:existing.write({'automatic':False,'blocked':False})
            else:model.create({'a_id':a,'b_id':b})
            matches().search(['|','&',('sender_id','=',a),('recipient_id','=',b),'&',('sender_id','=',b),('recipient_id','=',a)]).unlink()
        else:raise NotFound()
        return request.redirect(F,code=303)

# Automatic contact discovery with Google Phone Number Hint. A hint is
# a self-asserted association, never independent proof of number ownership.
from .moments import hashed, HEX
from ..models.contact_discovery import active_profile, verified_profile, reconcile_contacts, reciprocal, account_phone_keys, interest_counts, trigger_community, manual_share_enabled, combined_interest_counts, interested_friend_names
from ..models.friends import public_event

AUTO=F+'/automatic'
AUTO_API='/groundlift/app/v1/visit/community'

def automatic_html(p):
    if not paired(p) or not enabled():return ''
    row=active_profile(request.env,p)
    body='<h2>Automatischer Kontaktabgleich</h2>'
    if not row:
        return body+'<p>Wähle deine Telefonnummer einmal mit der Android-Telefonnummernauswahl. Gegenseitig gespeicherte Kontakte werden automatisch gefunden. Erst wenn beide den Kontakt bestätigen, werden Favoriten, Tickets und Check-ins geteilt. Falls Google keine Nummer anbieten kann, nutze eine manuelle Freundschaft und die Freigabe „Merkliste und Ticketpläne teilen“.</p>'+link(AUTO+'/hint','Telefonnummer auswählen')
    body+='<p>Deine Telefonnummer wurde deinem Kundenkonto zugeordnet. '+('Die Nummer stimmt auch mit deinem Odoo-Kundenkonto überein. ' if row.hint_account_match else '')+'Eine Telefonnummernauswahl allein bestätigt nicht deren Besitz.</p>'
    body+=form(AUTO+'/remove','Telefonnummer und automatische Verbindungen löschen')
    now=fields.Datetime.now()
    rows=request.env['gl.app.contact.confirmation'].sudo().search([('rejected','=',False),('expires_at','>',now),'|',('a_id','=',p.id),('b_id','=',p.id)],limit=200)
    body+='<h2>Gefundene Kontakte</h2>'
    for suggestion in rows:
        other=suggestion.b_id if suggestion.a_id==p else suggestion.a_id
        if not reciprocal(request.env,p,other,now):continue
        rel=request.env['gl.app.friendship'].sudo().search([('a_id','=',suggestion.a_id.id),('b_id','=',suggestion.b_id.id)],limit=1)
        if rel and (rel.blocked or rel.contact_confirmed):continue
        approved=suggestion.a_approved if suggestion.a_id==p else suggestion.b_approved
        body+='<article><h2>'+esc(other.name)+'</h2>'
        if approved:body+='<p>Wartet auf Bestätigung deines Kontakts.</p>'
        else:body+=form(AUTO+'/confirm/'+str(suggestion.id),'Kontakt bestätigen & freigeben','<p>Wenn ihr beide bestätigt, teilt ihr eure Favoriten, Ticketkäufe und Check-ins.</p>')
        body+=form(AUTO+'/reject/'+str(suggestion.id),'Ablehnen')+'</article>'
    return body+link(F,'Kontakte aktualisieren')

class AutomaticCommunity(http.Controller):
    @http.route(AUTO+'/hint',type='http',auth='user',website=True,methods=['GET'],sitemap=False)
    def hint_page(self,**kw):
        return html_page('Telefonnummer auswählen','<p>Die Android-Telefonnummernauswahl ist in der Groundlift-App verfügbar. Falls sie auf deinem Gerät keine Nummer findet, sind manuelle Einladungen weiterhin möglich.</p>'+link(F,'Zurück'))

    @http.route(AUTO+'/remove',type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def remove(self,**kw):
        remove_discovery(require_customer().sudo())
        return request.redirect(F,code=303)

    @http.route([AUTO+'/confirm/<int:cid>',AUTO+'/reject/<int:cid>'],type='http',auth='user',website=True,methods=['POST'],sitemap=False)
    def confirm(self,cid,**kw):
        p=require_customer().sudo();now=fields.Datetime.now()
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(613728437,))
        candidate=request.env['gl.app.contact.confirmation'].sudo().browse(cid).exists()
        if not candidate or p not in (candidate.a_id,candidate.b_id) or candidate.rejected or candidate.expires_at<=now:raise NotFound()
        a,b=candidate.a_id,candidate.b_id
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)',(a.id,b.id))
        relations=request.env['gl.app.friendship'].sudo()
        rel=relations.search([('a_id','=',a.id),('b_id','=',b.id)],limit=1)
        if request.httprequest.path.startswith(AUTO+'/reject/'):
            candidate.write({'rejected':True,'a_approved':False,'b_approved':False})
            return request.redirect(F,code=303)
        if not reciprocal(request.env,a,b,now) or (rel and rel.blocked):raise NotFound()
        # Each signed-in account must make its own explicit choice.
        candidate.write({'a_approved' if p==a else 'b_approved':True})
        if candidate.a_approved and candidate.b_approved:
            if rel:
                rel.write({'contact_confirmed':True,**({'automatic':True} if not (a.gl_friend_share and b.gl_friend_share) else {})})
            else:relations.create({'a_id':a.id,'b_id':b.id,'automatic':True,'contact_confirmed':True})
            candidate.unlink()
            trigger_community(request.env)
        return request.redirect(F,code=303)

    @http.route(AUTO_API,type='http',auth='public',methods=['POST'],csrf=False,sitemap=False,save_session=False)
    def sync(self,**kw):
        req=request.httprequest
        if req.mimetype!='application/json' or not req.content_length or req.content_length>125000:return reply({'ok':False},400)
        try:
            d=json.loads(req.get_data());secret=d['secret'];action=d['action']
        except (ValueError,TypeError,KeyError):return reply({'ok':False},400)
        if not isinstance(secret,str) or not HEX.fullmatch(secret) or action not in ('status','clear','hint','scan','favorites','manual_status','manual_favorites','interest_people'):return reply({'ok':False},400)
        now=fields.Datetime.now()
        request.env.cr.execute('SELECT pg_try_advisory_xact_lock(%s)',(613728437,))
        if not request.env.cr.fetchone()[0]:return reply({'ok':False},429)
        dev=request.env['gl.app.visit.device'].sudo()
        row=dev.search([('secret_hash','=',hashed(secret)),('partner_id','!=',False)],limit=1)
        if not row:return reply({'ok':False},404)
        request.env.cr.execute('SELECT id FROM gl_app_visit_device WHERE id=%s FOR UPDATE',(row.id,))
        row.invalidate_recordset()
        p=row.partner_id
        # On-demand names use the very same permissions as the numeric badge.
        # Works equally for a confirmed manual friendship without a phone profile.
        if action=='interest_people':
            event_id=d.get('event_id')
            if type(event_id) is not int or not 0<event_id<2147483648:
                return reply({'ok':False},400)
            event=request.env['event.event'].sudo().browse(event_id).exists()
            return reply({'ok':True,'names':interested_friend_names(row,event,now)})
        # This path authenticates a paired Odoo account, not a SIM number.
        # Keep its data separate so Android contact permission/scan expiry cannot erase it.
        if action in ('manual_status','manual_favorites'):
            c=cfg()
            manual=bool(c and c.friends_enabled and manual_share_enabled(p))
            if action=='manual_favorites' and manual:
                ids=d.get('events')
                if not isinstance(ids,list) or len(ids)>500 or any(type(i) is not int or not 0<i<2147483648 for i in ids):
                    return reply({'ok':False},400)
                events=request.env['event.event'].sudo().browse(list(set(ids))).exists().filtered(lambda e:public_event(e,now) and e.date_begin>now)
                changed=set(row.manual_favorite_event_ids.ids)!=set(events.ids)
                row.write({'manual_favorite_event_ids':[(6,0,events.ids)],'manual_favorite_sync_at':now,'last_seen':now})
                if changed:trigger_community(request.env)
            if not manual and row.manual_favorite_sync_at:
                row.write({'manual_favorite_event_ids':[(5,0,0)],'manual_favorite_sync_at':False})
            return reply({'ok':True,'manual_enabled':manual,'manual_fresh':bool(row.manual_favorite_sync_at and row.manual_favorite_sync_at>=now-timedelta(days=1)),
                          'favorite_counts':combined_interest_counts(row,now) if c and c.friends_enabled else {}})
        registered=bool(active_profile(request.env,p))
        verified=bool(verified_profile(request.env,p))
        if action=='clear' or not enabled():
            row.write({'auto_contacts':False,'contact_partner_ids':[(5,0,0)],'favorite_event_ids':[(5,0,0)],'contact_scan_at':False})
            return reply({'ok':True,'registered':registered,'verified':verified,'enabled':enabled()})
        if action=='hint':
            own=d.get('own_hash')
            if not isinstance(own,str) or not HEX.fullmatch(own):return reply({'ok':False},400)
            key=discovery_secret(request.env);pk=keyed_digest(key,own)
            old=profile(p)
            if (old and (old.verified_key or old.hint_selected) and old.phone_key!=pk) or profiles().search_count([('verified_key','=',pk),('partner_id','!=',p.id)],limit=1):
                return reply({'ok':False,'reason':'number_conflict'},409)
            vals={'phone_key':pk,'hint_selected':True,'hint_account_match':pk in account_phone_keys(request.env,p,key)}
            if old:
                if old.phone_key!=pk:
                    dev.search([('contact_partner_ids','in',[p.id])]).write({'contact_partner_ids':[(3,p.id,0)]})
                    matches().search(['|',('sender_id','=',p.id),('recipient_id','=',p.id)]).unlink()
                old.write(vals)
            else:profiles().create(dict(vals,partner_id=p.id))
            return reply({'ok':True,'registered':True,'verified':verified,'enabled':True})
        if not registered:
            row.write({'auto_contacts':False,'contact_partner_ids':[(5,0,0)],'favorite_event_ids':[(5,0,0)],'contact_scan_at':False})
            return reply({'ok':True,'registered':False,'verified':False,'enabled':True})
        if action=='status':
            row.last_seen=now
            candidates=request.env['gl.app.contact.confirmation'].sudo().search([('rejected','=',False),('expires_at','>',now),'|','&',('a_id','=',p.id),('a_approved','=',False),'&',('b_id','=',p.id),('b_approved','=',False)],limit=100)
            pending=sum(1 for c in candidates if reciprocal(request.env,p,c.b_id if c.a_id==p else c.a_id,now))
            scan_due=not row.auto_contacts or not row.contact_scan_at or row.contact_scan_at<=now-timedelta(minutes=5)
            return reply({'ok':True,'registered':True,'verified':verified,'enabled':True,'pending':pending,
                          'active':bool(row.auto_contacts),'scan_due':scan_due,
                          'favorite_counts':interest_counts(row,now) if d.get('counts') is True else {}})
        # Old app 1.0.25 only reads verified; no hint is reported as verified.
        event_ids=d.get('events')
        if not isinstance(event_ids,list) or len(event_ids)>500 or any(type(i) is not int or not 0<i<2147483648 for i in event_ids):return reply({'ok':False},400)
        events=request.env['event.event'].sudo().browse(list(set(event_ids))).exists().filtered(lambda e:public_event(e,now) and e.date_begin>now)
        before=set(row.favorite_event_ids.ids)
        was_active=row.auto_contacts
        if action=='scan':
            hashes=valid_hashes(d.get('hashes'))
            if hashes is None:return reply({'ok':False},400)
            scan_deferred=bool(row.auto_contacts and row.contact_scan_at and row.contact_scan_at>now-timedelta(minutes=5))
            if not scan_deferred:
                row.auto_contacts=True
                reconcile_contacts(row,hashes,now)
        elif not row.auto_contacts:return reply({'ok':False},403)
        row.write({'favorite_event_ids':[(6,0,events.ids)],'last_favorite_sync_at':now,'last_seen':now})
        if before!=set(events.ids) or not was_active:
            trigger_community(request.env)
        return reply({'ok':True,'registered':True,'verified':verified,'enabled':True,'active':True,
                      'scan_due':False,'favorite_counts':interest_counts(row,now) if d.get('counts') is True else {}})
