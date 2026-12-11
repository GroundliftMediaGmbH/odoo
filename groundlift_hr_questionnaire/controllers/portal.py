import base64
import json
import re
from datetime import timedelta
from html import escape
from odoo import fields, http
from odoo.http import request
from odoo.exceptions import AccessError, UserError, ValidationError
from ..models.questionnaire import active_field, signature_data, check_image, employee_photo_data, binary_text
import hmac

PREFIX='/personalfragebogen/'
ASSET='/groundlift_hr_questionnaire/static/src/'
HEADERS=[('Cache-Control','no-store, private, max-age=0'),('Pragma','no-cache'),('X-Robots-Tag','noindex, nofollow, noarchive, nosnippet'),('Referrer-Policy','no-referrer'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"),('Permissions-Policy','camera=(), microphone=(), geolocation=()')]


def esc(s): return escape(str(s or ''),quote=True)

def response(body,status=200,content_type='text/html; charset=utf-8'):
    return request.make_response(body,headers=HEADERS+[('Content-Type',content_type)],status=status)

def page(title,body,script=False,status=200):
    return response('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow,noarchive"><title>'+esc(title)+'</title><link rel="stylesheet" href="'+ASSET+'form.css">'+ ('<script defer src="'+ASSET+'form.js"></script>' if script else '')+'</head><body>'+body+'</body></html>',status)

def json_response(ok, message='', status=200, **extra):
    return response(json.dumps(dict(ok=ok,message=message,**extra),ensure_ascii=False),status,'application/json; charset=utf-8')

def unavailable():
    return page('Personalfragebogen','<main class="gate"><h1>Personalfragebogen</h1><p>Dieser Link ist nicht mehr gültig oder wurde bereits abgeschickt. Bitte wenden Sie sich an die Personalabteilung.</p></main>',status=404)

def auth_gate(r,err=''):
    return page('Personalfragebogen','<main class="gate"><div class="brand">GROUNDLIFT</div><h1>Personalfragebogen<br>'+esc((r.snapshot or {}).get('employee_name') or r.employee_id.name)+'</h1><p>Bitte geben Sie Ihr persönliches Zugangspasswort ein.</p>'+('<p role="alert" class="error">'+esc(err)+'</p>' if err else '')+'<form method="post"><input type="hidden" name="csrf_token" value="'+esc(request.csrf_token())+'"><label for="pw">Passwort</label><input id="pw" name="password" type="password" autocomplete="current-password" maxlength="128" required autofocus><button type="submit">Fragebogen öffnen</button></form></main>')

def field_html(f,a,readonly):
    key=esc(f['key']); label=esc(f['label']); val=a.get(f['key'],''); kind=f['kind']; required=' <span class="asterisk">*</span>' if f['required'] else ''
    hidden=' hidden' if not active_field(f,a) else ''
    attrs=' data-condition="'+esc(f['condition_key'])+'" data-condition-value="'+esc(f['condition_value'])+'"'+hidden
    if kind=='note': return '<div class="note full"'+attrs+'>'+label.replace('\n','<br>')+'</div>'
    attr=' name="'+key+'" data-field="'+key+'" data-required="'+('1' if f['required'] else '0')+'" id="f_'+key+'"'+(' disabled' if readonly else '')
    text=esc(val)
    if kind=='choice':
        opts=[]
        for v,l in f['options']:
            opts.append('<label class="option"><input type="radio"'+attr.replace(' id="f_'+key+'"','')+' value="'+esc(v)+'"'+(' checked' if val==v else '')+'><span>'+esc(l)+'</span></label>')
        control='<div class="options">'+''.join(opts)+'</div>'
        if not readonly: control+='<button type="button" class="clear-choice no-print" data-clear="'+key+'">Auswahl löschen</button>'
    elif kind=='check':
        control='<input type="checkbox"'+attr+' value="yes"'+(' checked' if val=='yes' else '')+'>'
    elif kind=='textarea': control='<textarea'+attr+' maxlength="8000" rows="3">'+text+'</textarea>'
    else: control='<input type="'+(kind if kind in ('date','email') else 'text')+'"'+attr+' value="'+text+'" maxlength="8000">'
    printed=dict(f['options']).get(val,val) if kind=='choice' else ('Ja' if val=='yes' else 'Nein') if kind=='check' else val
    if kind=='date' and val:
        try: printed=fields.Date.to_date(val).strftime('%d.%m.%Y')
        except (ValueError,TypeError): pass
    print_markup=esc(printed).replace('\n','<br>')
    if kind=='choice':
        print_markup='<div class="print-options">'+''.join('<span>'+('☒' if v==val else '☐')+' '+esc(l)+'</span>' for v,l in f['options'])+'</div>'
    elif kind=='check': print_markup=('☒' if val=='yes' else '☐')
    return '<div class="field '+('full' if f['full'] or kind in ('choice','textarea','check') else '')+'" data-row="'+key+'"'+attrs+'><label for="f_'+key+'">'+label+required+'</label><div class="entry">'+control+'</div><div class="print-value">'+print_markup+'</div>'+('<small>'+esc(f['help'])+'</small>' if f['help'] else '')+'</div>'

def form_body(r,readonly=False):
    snap=r.snapshot or {}; a=r.answers or {}; pages={}
    for f in snap.get('fields',[]): pages.setdefault(f['page'],[]).append(f)
    html=['<main class="document">']
    if not readonly:
        html.append('<div class="toolbar no-print"><div><strong>GROUNDLIFT · Personalfragebogen</strong><small id="status" role="status">Bereit · automatische Speicherung</small></div><div><button id="save" type="button" class="secondary">Speichern</button><button id="print" type="button" class="secondary">Drucken / PDF</button></div></div>')
    else: html.append('<div class="toolbar no-print"><strong>Interne Druckansicht · '+esc(r.state)+'</strong><button id="print" type="button">Drucken / PDF</button></div>')
    html.append('<form id="questionnaire" data-revision="'+str(r.revision)+'" data-readonly="'+('1' if readonly else '0')+'" data-endpoint="'+('' if readonly else PREFIX+esc(r.token)+'/save')+'"><input type="hidden" id="csrf" value="'+esc(request.csrf_token())+'">')
    for idx, (p, specs) in enumerate(pages.items()):
        html.append('<section class="paper"><header class="paper-head"><div><h1>'+esc(snap.get('name'))+'</h1><p>'+esc(snap.get('subtitle'))+'</p></div><div class="paper-brand">'+esc(snap.get('company_name') or 'GROUNDLIFT')+'<br><small>PERSONAL</small></div></header>')
        if idx==0:
            html.append('<div class="employee-line">Mitarbeiter/in: <strong>'+esc((r.snapshot or {}).get('employee_name') or r.employee_id.name)+'</strong></div><p class="intro">'+esc(snap.get('introduction')).replace('\n','<br>')+'</p>')
        else: html.append('<div class="employee-line">Mitarbeiter/in: '+esc((r.snapshot or {}).get('employee_name') or r.employee_id.name)+'</div>')
        if idx == 0:
            photo = binary_text(r.employee_photo)
            src = ' src="data:image/jpeg;base64,'+esc(photo)+'"' if photo else ''
            html.append('<div class="employee-photo no-print"><div><h2>Mitarbeiterfoto</h2><p>Optional: Ein Porträtfoto für das Mitarbeiterprofil in Odoo (JPG, PNG, WebP; max. 8 MB). Das Foto wird erst beim Absenden übernommen.</p>')
            if not readonly:
                html.append('<label for="employee_photo">Foto auswählen</label><input id="employee_photo" type="file" accept="image/jpeg,image/png,image/webp"><button id="remove_photo" type="button" class="secondary"'+('' if photo else ' hidden')+'>Foto entfernen</button><small id="photo_status" role="status"></small>')
            html.append('</div><img id="photo_preview" alt="Mitarbeiterfoto"'+src+('' if photo else ' hidden')+'></div>')
        section=None
        for f in specs:
            if f['section']!=section:
                if section is not None: html.append('</div></div>')
                section=f['section']; html.append('<div class="section"><h2>'+esc(section)+'</h2><div class="fields">')
            html.append(field_html(f,a,readonly))
        if section is not None: html.append('</div></div>')
        if any(f['key']=='rv_request' for f in specs):
            html.append('<div class="signature-box" data-condition="rv_request" data-condition-value="yes"'+(' hidden' if a.get('rv_request')!='yes' else '')+'><p>Unterschrift zum Antrag auf Rentenversicherungsbefreiung (bei Minderjährigen durch gesetzliche Vertretung)</p>'+signature_block(r,'rv',readonly)+'</div>')
        html.append('<footer>Personalfragebogen · Seite '+str(p)+'</footer></section>')
    html.append('<section class="paper signature-page"><h2>Erklärung und Unterschrift</h2><p>'+esc(snap.get('declaration')).replace('\n','<br>')+'</p>')
    if not readonly:
        html.append('<label class="no-print option"><input type="checkbox" id="confirm"> Ich bestätige die Erklärung und die Richtigkeit meiner Angaben.</label><div class="no-print signing-choice"><label class="option"><input type="radio" name="sign_method" value="draw" checked> Digital unterschreiben</label><label class="option"><input type="radio" name="sign_method" value="upload"> Ausdrucken, unterschreiben und hochladen</label></div>')
    html.append('<div class="signature-box"><p>Ort, Datum und Unterschrift Arbeitnehmer/in / ggf. gesetzliche Vertretung</p>'+signature_block(r,'main',readonly)+'</div>')
    if readonly:
        html.append('<p>Abgeschickt: '+esc(r.submitted_at or 'Noch nicht abgeschickt')+'</p><p>Signaturart: '+esc(dict(r._fields['sign_method'].selection).get(r.sign_method,''))+'</p>')
        if r.signed_upload: html.append('<p>Unterzeichneter Upload: '+esc(r.signed_filename)+' (im Odoo-Datensatz abrufbar)</p>')
        if r.digest: html.append('<p class="digest">SHA-256: '+esc(r.digest)+'</p>')
        html.append('<h2>Arbeitgebervermerk (intern, nicht Bestandteil der Mitarbeitersignatur)</h2><p>Betriebsnummer: '+esc(r.employer_number)+' · Eingang: '+esc(r.employer_received)+' · Wirkung ab: '+esc(r.employer_effective)+'</p><p>'+esc(r.employer_note)+'</p>')
    else:
        html.append('<div id="upload-box" class="no-print" hidden><label for="signed_upload">Vollständigen unterschriebenen Fragebogen hochladen (PDF, JPG, PNG; max. 8 MB)</label><input id="signed_upload" type="file" accept="application/pdf,image/jpeg,image/png"></div><p class="no-print">Nach dem Absenden wird der Zugang geschlossen. Für Korrekturen erhalten Sie einen neuen Link.</p><p id="error" class="error no-print" role="alert"></p><button id="submit" type="button" class="no-print">Verbindlich absenden</button>')
    html.append('</section></form></main>')
    return ''.join(html)

def signature_block(r,which,readonly):
    if readonly:
        sig=r.rv_signature if which=='rv' else r.signature
        return '<img class="signed-image" alt="Unterschrift" src="data:image/png;base64,'+esc(sig.decode() if isinstance(sig,bytes) else sig)+'">' if sig else '<div class="signature-line"></div>'
    return '<canvas class="signature-pad no-print" id="sig_'+which+'" width="900" height="220" aria-label="Unterschrift zeichnen"></canvas><div class="signature-line print-only"><img class="signed-image" id="print_sig_'+which+'" alt="" hidden></div><button type="button" class="secondary no-print" data-reset="'+which+'">Unterschrift löschen</button>'

class Portal(http.Controller):
    def _find(self,token):
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token or ''): return request.env['gl.hr.questionnaire'].sudo().browse()
        return request.env['gl.hr.questionnaire'].sudo().search([('token','=',token),('state','=','open')],limit=1)

    def _locked(self,token):
        r=self._find(token)
        if r:
            r._lock()
            if r.state!='open' or r.token!=token: return r.browse()
        return r

    @http.route('/personalfragebogen/<string:token>',type='http',auth='public',methods=['GET','POST'],csrf=True,sitemap=False)
    def access(self,token,**post):
        r=self._locked(token)
        if not r: return unavailable()
        if request.httprequest.method=='POST':
            if r.locked_until and r.locked_until>fields.Datetime.now(): return auth_gate(r,'Zu viele Versuche. Bitte in 15 Minuten erneut versuchen.')
            supplied=post.get('password','')
            if not isinstance(supplied,str) or len(supplied)>128 or not hmac.compare_digest(supplied.encode(),(r.password or '').encode()):
                attempts=(0 if r.locked_until else r.failed_attempts)+1
                r.write({'failed_attempts':attempts,'locked_until':fields.Datetime.now()+timedelta(minutes=15) if attempts>=8 else False})
                return auth_gate(r,'Passwort falsch. Bitte prüfen.')
            r.write({'failed_attempts':0,'locked_until':False})
            request.session['gl_hr_token']=token
        if request.session.get('gl_hr_token')!=token: return auth_gate(r)
        return page('Personalfragebogen',form_body(r),True)

    @http.route('/personalfragebogen/<string:token>/save',type='http',auth='public',methods=['POST'],csrf=True,sitemap=False)
    def save(self,token,**post):
        if request.session.get('gl_hr_token')!=token: return json_response(False,'Bitte erneut mit Passwort anmelden.',403)
        r=self._locked(token)
        if not r: return json_response(False,'Der Link ist nicht mehr aktiv.',410)
        try:
            if len(post.get('payload',''))>350_000: raise ValidationError('Formular zu groß.')
            incoming=json.loads(post.get('payload','{}'))
            revision=int(post.get('revision','-1'))
            if revision!=r.revision: return json_response(False,'Der Fragebogen wurde in einem anderen Fenster geändert. Bitte neu laden.',409)
            final=post.get('operation')=='submit'
            answers=r._clean_answers(incoming,final)
            photo_op=post.get('photo_operation','keep')
            photo=binary_text(r.employee_photo)
            if photo_op=='replace':
                f=request.httprequest.files.get('employee_photo')
                if not f: raise ValidationError('Bitte ein Mitarbeiterfoto auswählen.')
                photo=employee_photo_data(f.read(8_000_001))
            elif photo_op=='remove':
                photo=''
            elif photo_op!='keep':
                raise ValidationError('Ungültige Fotoaktion.')
            if not final:
                if answers!=(r.answers or {}) or photo!=binary_text(r.employee_photo):
                    r.write({'answers':answers,'employee_photo':photo or False,'revision':r.revision+1,'last_saved':fields.Datetime.now()})
                return json_response(True,revision=r.revision)
            if post.get('confirm')!='yes': raise ValidationError('Bitte die Erklärung bestätigen.')
            method=post.get('sign_method'); sig=rv=upload=filename=False
            if method=='draw':
                sig=signature_data(post.get('signature',''))
                if answers.get('rv_request')=='yes': rv=signature_data(post.get('rv_signature',''))
            elif method=='upload':
                f=request.httprequest.files.get('signed_upload')
                if not f: raise ValidationError('Bitte den unterschriebenen Fragebogen hochladen.')
                raw=f.read(8_000_001)
                if not raw or len(raw)>8_000_000: raise ValidationError('Datei fehlt oder ist größer als 8 MB.')
                if raw.startswith(b'%PDF-') and b'%%EOF' in raw[-2048:]: ext='pdf'
                elif raw.startswith(b'\x89PNG\r\n\x1a\n') or raw.startswith(b'\xff\xd8\xff'):
                    check_image(raw,8_000_000); ext='png' if raw.startswith(b'\x89PNG') else 'jpg'
                else: raise ValidationError('Nur PDF, JPG oder PNG sind erlaubt.')
                upload=base64.b64encode(raw).decode(); filename='unterschriebener_personalfragebogen.'+ext
            else: raise ValidationError('Bitte Unterschriftsart wählen.')
            with request.env.cr.savepoint():
                r._submit(answers,method,sig,rv,upload,filename,photo=photo or False)
            request.session.pop('gl_hr_token',None)
            return json_response(True,'Vielen Dank. Ihr Personalfragebogen wurde verbindlich abgeschickt.',submitted=True)
        except (ValidationError,UserError) as exc:
            return json_response(False,str(exc),400)
        except (ValueError,TypeError): return json_response(False,'Ungültige Formulardaten.',400)

    @http.route('/personalfragebogen/intern/<int:record_id>',type='http',auth='user',methods=['GET'],sitemap=False)
    def internal(self,record_id):
        if not request.env.user.has_group('hr.group_hr_manager'): return unavailable()
        r=request.env['gl.hr.questionnaire'].browse(record_id).exists()
        if not r: return unavailable()
        try: r.check_access('read')
        except AccessError: return unavailable()
        if not r.snapshot: return unavailable()
        return page('Personalfragebogen – Intern',form_body(r,True),True)
