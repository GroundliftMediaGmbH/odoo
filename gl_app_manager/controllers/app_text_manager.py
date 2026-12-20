"""Same-origin, authenticated editor for the app's public copy catalog."""
import json
from odoo import http
from odoo.http import request
from odoo.exceptions import AccessError, ValidationError
from werkzeug.exceptions import Forbidden
from ..models.app_text import REQUIRED_CONTEXT

BASE='/groundlift/app/text-manager'
CONSENT_LABELS=frozenset({'Alle erlauben','Auswahl speichern','Ohne Freigaben','Nutzungsstatistik',
    'IP-Einzugsgebiete','Standort für die Anreise','Was wird erfasst?',
    'Nein danke','Nein','Erlauben','Zustimmen','Standort teilen','Konto verbinden',
    'Später','Kontakte abgleichen','Persönliche Veranstaltungshinweise',
    'Veranstaltungen','Kino','Livestreams & TV','Aktionen','Anonyme Nutzungsstatistik',
    'Freiwillige Einzugsgebietsstatistik','Navigation zu Groundlift (3 Std. vorher)',
    'Getränk vorbestellen (2 Std. vorher)','Abholbereit (Bestellungen)',
    'Freunde sind bei einem Event','Freunden einen Drink spendieren'})
HEADERS=[('Cache-Control','private, no-store, max-age=0'),('X-Content-Type-Options','nosniff'),
         ('Referrer-Policy','same-origin'),('X-Frame-Options','DENY')]

def authorized():
    u=request.env.user
    if not (u.has_group('gl_app_manager.group_app_manager') or u.has_group('base.group_system')):
        raise Forbidden()

def row_data(row):
    return {'id':row.id,'key':row.key,'kind':row.kind,'area':row.area,'source':row.source,
            'replacement':row.replacement or '', 'visible':bool(row.visible),
            'required':bool(row.kind!='tile' and (row.fixed or row.source in REQUIRED_CONTEXT or row.source in CONSENT_LABELS)),
            'fixed':bool(row.fixed)}

def json_reply(data,status=200):
    return request.make_json_response(data,status=status,headers=HEADERS)

def parse_changes(payload):
    if not isinstance(payload,str) or len(payload)>2200000:
        raise ValueError('Ungültige Änderungsdaten.')
    raw=json.loads(payload)
    if not isinstance(raw,list) or not 1<=len(raw)<=500:
        raise ValueError('Bitte zwischen 1 und 500 Einträgen speichern.')
    seen=set()
    for r in raw:
        if not isinstance(r,dict) or set(r)!={'id','replacement','visible','base_replacement','base_visible'}:
            raise ValueError('Ungültige Änderungsdaten.')
        if type(r['id']) is not int or r['id']<=0 or r['id'] in seen:
            raise ValueError('Ungültiger oder doppelter Textelement-Schlüssel.')
        seen.add(r['id'])
        if type(r['visible']) is not bool or type(r['base_visible']) is not bool:
            raise ValueError('Ungültige Sichtbarkeit.')
        if any(not isinstance(r[k],str) or len(r[k])>4000 for k in ('replacement','base_replacement')):
            raise ValueError('Ein App-Text darf höchstens 4000 Zeichen lang sein.')
    return raw

class AppTextManager(http.Controller):
    @http.route(BASE,type='http',auth='user',methods=['GET'],sitemap=False)
    def manager(self,**kw):
        authorized()
        response=request.render('gl_app_manager.app_text_manager_page',{'csrf':request.csrf_token()},lazy=False)
        return request.make_response(response,headers=HEADERS+[
            ('Content-Type','text/html; charset=utf-8'),
            ('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")])

    @http.route(BASE+'/data',type='http',auth='user',methods=['GET'],sitemap=False)
    def data(self,**kw):
        authorized()
        rows=request.env['gl.app.text'].search([])
        return json_reply({'rows':[row_data(r) for r in rows]})

    @http.route(BASE+'/save',type='http',auth='user',methods=['POST'],csrf=True,sitemap=False)
    def save(self,payload='',**kw):
        authorized()
        try:changes=parse_changes(payload)
        except (ValueError,TypeError):
            return json_reply({'ok':False,'error':'Ungültige Änderungsdaten. Bitte Texte, Länge und Sichtbarkeit prüfen.'},400)
        model=request.env['gl.app.text']
        ids=sorted(r['id'] for r in changes)
        try:
            # Atomic batch, compare the state the editor loaded after locking.
            # No sudo; the ordinary model access rights still apply.
            with request.env.cr.savepoint():
                request.env.cr.execute('SELECT id FROM gl_app_text WHERE id IN %s ORDER BY id FOR UPDATE',(tuple(ids),))
                if len(request.env.cr.fetchall())!=len(ids):
                    raise ValidationError('Ein Text wurde nicht gefunden. Bitte den Editor neu laden.')
                rows=model.browse(ids).exists()
                rows.invalidate_recordset(['visible','replacement'])
                by_id={r.id:r for r in rows}
                for change in changes:
                    row=by_id[change['id']]
                    if (row.replacement or '')!=change['base_replacement'] or bool(row.visible)!=change['base_visible']:
                        raise ValidationError('Ein Text wurde inzwischen in einem anderen Fenster geändert: '+row.source[:100]+'. Bitte neu laden.')
                    row.write({'replacement':change['replacement'] or False,'visible':change['visible']})
            return json_reply({'ok':True,'rows':[row_data(r) for r in rows]})
        except (ValidationError,AccessError) as e:
            return json_reply({'ok':False,'error':str(e)},400)
