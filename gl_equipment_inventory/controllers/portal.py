import base64
import io
import json
from html import escape
from PIL import Image, ImageOps
from psycopg2 import IntegrityError
from werkzeug.exceptions import Forbidden, NotFound
from odoo import http, fields
from odoo.http import request
from odoo.exceptions import UserError, AccessError
from ..models.inventory import MODULE, METRICS, FIXED_METRICS, clean_code
from ..models.dguv_rules import OPTIONS, PROFILES

HEADERS = [('X-Robots-Tag','noindex, nofollow, noarchive, nosnippet'), ('Cache-Control','private, no-store'), ('Referrer-Policy','no-referrer'), ('X-Content-Type-Options','nosniff'), ('X-Frame-Options','DENY')]
BASE = '/gl-inventar'


def role(name):
    return request.env.user.has_group(MODULE + '.group_' + name)


def require(name='kiosk'):
    if not role(name):
        raise Forbidden()


def model(name):
    return request.env['gl.equipment.' + name]


def rec(name, rid, archived=False):
    r = model(name).with_context(active_test=not archived).search([('id','=',int(rid))], limit=1)
    if not r:
        raise UserError('Datensatz nicht gefunden oder keine Berechtigung.')
    return r


def image_value(value):
    if not value:
        return False
    try:
        raw = base64.b64decode(value, validate=True)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError()
        with Image.open(io.BytesIO(raw)) as im:
            if im.width * im.height > 30000000:
                raise ValueError()
            im = ImageOps.exif_transpose(im).convert('RGB')
            im.thumbnail((1920,1920))
            out = io.BytesIO()
            im.save(out, format='JPEG', quality=85)
        return base64.b64encode(out.getvalue())
    except (ValueError, OSError, Image.DecompressionBombError):
        raise UserError('Ungültiges Foto oder Datei zu groß. Bitte JPEG/PNG/WebP verwenden.')


def loc_data(r):
    return {'id':r.id,'name':r.name,'kind':r.kind,'notes':r.notes or '', 'active':r.active,'company_id':r.company_id.id,
            'image':f'{BASE}/image/location/{r.id}/image' if r.image else ''}


def item_data(r):
    return {'id':r.id,'name':r.name,'barcode':r.barcode,'dguv_barcode':r.dguv_barcode or '', 'kind':r.kind,'active':r.active,'company_id':r.company_id.id,'electrical':r.electrical,
            'location':loc_data(r.location_id) if r.location_id else None,'manufacturer':r.manufacturer or '', 'model_name':r.model_name or '', 'serial':r.serial or '', 'notes':r.notes or '',
            'photos':{f:f'{BASE}/image/item/{r.id}/{f}' for f in ('image','image2','image3') if r[f]},
            'last_seen':str(r.last_seen or ''),'status':r.inspection_status,'next_due':str(r.next_due or ''),
            'product':{'id':r.product_id.id,'name':r.product_id.display_name} if role('employee') and request.env.user.has_group('base.group_user') and r.product_id else None,
            'can_link_product':role('employee') and request.env.user.has_group('base.group_user')}


def profile_data():
    return [{"key":k,"label":label,"unit":PROFILES[k][3] if k in PROFILES else "", "limit":PROFILES[k][4]+PROFILES[k][5] if k in PROFILES else "", "metric_key":PROFILES[k][1] if k in PROFILES else "", "classes":list(PROFILES[k][2]) if k in PROFILES else []} for k,label in OPTIONS]

def inspection_data(r):
    keys = ('barcode','scope','standard','protection','device','calibration','site','visual','functional','result','notes','state','snapshot','repeat_reason','repair_notes','repair_filename','change_log')
    d = {k:r[k] or '' for k in keys}
    d.update(id=r.id,item_id=r.item_id.id,test_date=str(r.test_date or ''),next_due=str(r.next_due or ''),inspector=r.inspector_id.name or '',signed_at=str(r.signed_at or ''),repair_url=f'{BASE}/repair/{r.id}' if r.with_context(bin_size=True).repair_file else '',previous_id=r.previous_inspection_id.id or None, coverage_confirmed=r.coverage_confirmed, repeat_required=bool(model('measurement').sudo().search_count([('inspection_id.item_id','=',r.item_id.id),('inspection_id','!=',r.id),('reading','not in',[False,''])],limit=1)), prior_fail=bool(r.state=='draft' and r.item_id.inspection_status=='fail'), profiles=profile_data(), lines=[dict(id=l.id, **{k:l[k] or '' for k in ('metric','reading','unit','limit','method','result','notes','limit_profile','limit_reason','assessment')}) for l in r.line_ids])
    return d


def render_shell(csrf, can_edit, can_test, can_manage, can_link_product=False):
    """Produce the private HTML shell without database views or website layout."""
    token = escape(str(csrf), quote=True)
    edit, test, manage = ('1' if flag else '0' for flag in
                          (can_edit, can_test, can_manage))
    return f'''<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="robots" content="noindex,nofollow,noarchive,nosnippet">
  <meta name="referrer" content="no-referrer">
  <title>GROUNDLIFT | Inventar</title>
  <link rel="stylesheet" href="/gl_equipment_inventory/static/src/app.css?v=19.0.1.0.6">
</head>
<body>
  <div id="app" data-csrf="{token}" data-edit="{edit}" data-test="{test}" data-manage="{manage}" data-link-product="{int(can_link_product)}">
    <header><a href="/gl-inventar" class="brand">GROUNDLIFT <span>INVENTAR</span></a><a href="/web/session/logout?redirect=/gl-inventar" class="logout">Abmelden</a></header>
    <main id="main"><p>Inventar wird geladen …</p></main>
    <div id="notice" role="status" aria-live="polite"></div>
    <noscript>Bitte JavaScript aktivieren, um das Inventar zu verwenden.</noscript>
  </div>
  <script src="/gl_equipment_inventory/static/src/app.js?v=19.0.1.0.6" defer></script>
</body>
</html>'''


class EquipmentPortal(http.Controller):
    @http.route(BASE, type='http', auth='user', methods=['GET'], sitemap=False)
    def home(self, **kw):
        require()
        # Both the mobile app and kiosk use this minimal standalone shell.
        # Do not invoke website/QWeb rendering for this private application.
        html = render_shell(request.csrf_token(), role('employee'),
                            role('inspector'), role('manager'),
                            role('employee') and request.env.user.has_group('base.group_user'))
        return request.make_response(html, headers=HEADERS + [
            ('Content-Type', 'text/html; charset=utf-8'),
        ])

    @http.route(BASE+'/image/<string:kind>/<int:rid>/<string:field>', type='http', auth='user', methods=['GET'], sitemap=False)
    def image(self, kind, rid, field, **kw):
        require()
        if kind not in ('item','location') or field not in (('image','image2','image3') if kind=='item' else ('image',)):
            raise NotFound()
        try:
            r=rec(kind,rid,archived=True)
        except UserError:
            raise NotFound()
        if not r[field]:
            raise NotFound()
        raw=base64.b64decode(r[field])
        mime=Image.open(io.BytesIO(raw)).get_format_mimetype() or 'application/octet-stream'
        if mime not in ('image/jpeg','image/png','image/webp','image/gif'):
            raise NotFound()
        return request.make_response(raw, headers=HEADERS+[('Content-Type',mime)])

    @http.route(BASE+'/repair/<int:rid>', type='http', auth='user', methods=['GET'], sitemap=False)
    def repair_document(self, rid, **kw):
        require('employee')
        r = model('inspection').search([('id','=',rid)], limit=1)
        if not r or not r.with_context(bin_size=True).repair_file:
            raise NotFound()
        raw = base64.b64decode(r.with_context(bin_size=False).repair_file)
        return request.make_response(raw, headers=HEADERS+[('Content-Type','application/pdf'), ('Content-Disposition','attachment; filename=Reparaturprotokoll-%s.pdf' % rid)])

    @http.route(BASE+'/api', type='http', auth='user', methods=['POST'], csrf=True, sitemap=False)
    def api(self, action=None, payload='{}', **kw):
        require()
        try:
            with request.env.cr.savepoint():
                p=json.loads(payload)
                if not isinstance(p,dict):
                    raise ValueError()
                data=self.dispatch_action(action,p)
                request.env.flush_all()
            return request.make_json_response({'ok':True,'data':data},headers=HEADERS)
        except AccessError:
            return request.make_json_response({'ok':False,'error':'Keine Berechtigung.'},headers=HEADERS,status=403)
        except UserError as e:
            return request.make_json_response({'ok':False,'error':str(e)},headers=HEADERS,status=400)
        except IntegrityError:
            return request.make_json_response({'ok':False,'error':'Code bereits vergeben oder Datenkonflikt.'},headers=HEADERS,status=409)
        except (ValueError,TypeError,KeyError):
            return request.make_json_response({'ok':False,'error':'Ungültige Eingabedaten.'},headers=HEADERS,status=400)

    def dispatch_action(self, action,p):
        if action=='lookup':
            code=clean_code(p.get('code'))
            # Registry is private; all returned records are fetched again without sudo.
            ident=model('identifier').sudo().search([('code','=',code)],limit=1)
            if not ident:
                return None
            r=model('item').with_context(active_test=False).search([('id','=',ident.item_id.id)],limit=1)
            if not r:
                return None
            r._record_scan()
            data=item_data(r)
            if ident.inspection_id and role('employee'):
                test=model('inspection').search([('id','=',ident.inspection_id.id)],limit=1)
                if test: data['matched_test']=test.id
            elif role('employee') and r.dguv_barcode == code:
                # Device label is not an inspection itself; link to latest completed report only.
                test = model('inspection').search([('item_id','=',r.id),('state','=','done')], limit=1)
                if test: data['matched_test']=test.id
            return data
        if action=='item':
            return item_data(rec('item',p['id'],archived=True))
        require('employee')
        if action=='locations':
            company = rec('item',p['item_id']).company_id if p.get('item_id') else request.env.company
            return [loc_data(r) for r in model('location').search([('company_id','=',company.id)])]
        if action=='products':
            if not request.env.user.has_group('base.group_user'):
                raise AccessError('Nur interne Odoo-Benutzer können Produkte zuordnen.')
            company = rec('item',p['item_id']).company_id if p.get('item_id') else request.env.company
            q = str(p.get('q') or '')[:200].strip()
            # Search the actual product catalogue, not just stock-eligible products.
            # Keep record rules and the target company's scope; never sudo the search.
            Product = request.env['product.product'].with_company(company).with_context(
                allowed_company_ids=[company.id], active_test=True)
            domain = [('active','=',True), ('company_id','in',[company.id,False])]
            # Odoo 19's native autocomplete handles names, references and exact barcodes.
            matches = Product.name_search(name=q, domain=domain, operator='ilike', limit=61)
            ids = [pid for pid, _label in matches]
            if q and len(ids) < 61:
                # Also match partial barcodes and separate words across name/reference/
                # variant attributes (e.g. "XLR 3m" in "XLR Kabel (3m)").
                extra_domain = domain + [('id','not in',ids)]
                for word in q.split()[:12]:
                    extra_domain += ['|','|','|', ('name','ilike',word),
                                     ('default_code','ilike',word), ('barcode','ilike',word),
                                     ('product_template_attribute_value_ids.name','ilike',word)]
                ids += Product.search(extra_domain, limit=61-len(ids)).ids
            unit = request.env.ref('uom.product_uom_unit')
            rows = []
            for product in Product.browse(ids[:60]):
                reasons = []
                if product.type != 'consu':
                    reasons.append('Produkttyp muss Ware sein.')
                elif not product.is_storable:
                    reasons.append('Bestand verfolgen / Lagerbestand verfolgen ist nicht aktiviert.')
                if product.tracking not in ('none','serial'):
                    reasons.append('Chargenverfolgung wird nicht unterstützt; Menge oder Seriennummer wählen.')
                if product.uom_id != unit:
                    reasons.append('Lagereinheit muss Stück sein (aktuell: %s).' % product.uom_id.display_name)
                rows.append({'id':product.id,'name':product.display_name,
                             'eligible':not reasons,'reason':' '.join(reasons)})
            return {'rows':rows,'more':len(ids)>60}
        if action=='search':
            q=str(p.get('q',''))[:200]
            domain=['|','|',('name','ilike',q),('barcode','ilike',q),('dguv_barcode','ilike',q)] if q else []
            return [item_data(r) for r in model('item').search(domain,limit=100,offset=max(0,int(p.get('offset',0))))]
        if action=='save_item':
            r=rec('item',p['id']) if p.get('id') else None
            vals={k:str(p.get(k) or '').strip() for k in ('name','manufacturer','model_name','serial','notes')}
            if not vals['name']:
                raise UserError('Bitte eine Bezeichnung eingeben.')
            kind=p.get('kind')
            if kind not in ('storage','fixed'):
                raise ValueError()
            vals.update(kind=kind,electrical=bool(p.get('electrical')))
            if 'dguv_barcode' in p:
                vals['dguv_barcode'] = clean_code(p['dguv_barcode']) if p['dguv_barcode'] else False
            if 'product_id' in p:
                if not request.env.user.has_group('base.group_user'):
                    raise AccessError('Nur interne Odoo-Benutzer können Produkte zuordnen.')
                selected_product = int(p['product_id']) if p['product_id'] else False
                if not r or selected_product != (r.product_id.id or False):
                    vals['product_id'] = selected_product
            if p.get('new_location'):
                lp=p['new_location']; name=str(lp.get('name') or '').strip()
                if not name: raise UserError('Bitte neuen Standort benennen.')
                location=model('location').create({'name':name,'kind':kind,'company_id':r.company_id.id if r else request.env.company.id,'notes':str(lp.get('notes') or ''),'image':image_value(lp.get('image'))})
                vals['location_id']=location.id
            elif p.get('location_id'):
                loc=rec('location',p['location_id'])
                if loc.kind!=kind: raise UserError('Der Standorttyp passt nicht zur Aufbewahrung.')
                vals['location_id']=loc.id
            else:
                vals['location_id']=False
            for k in ('image','image2','image3'):
                if k in p: vals[k]=image_value(p[k])
            if r:
                r.write(vals)
            else:
                vals['barcode']=clean_code(p.get('barcode'))
                r=model('item').create(vals)
            scanned = p.get('scanned_codes') or []
            if isinstance(scanned,list) and any(isinstance(c,str) and c.strip() in (r.barcode,r.dguv_barcode) for c in scanned[:2]):
                r._record_scan()
            return item_data(r)
        if action=='history':
            r=rec('item',p['id'],archived=True)
            return [inspection_data(t) for t in model('inspection').search([('item_id','=',r.id)])]
        if action=='test':
            return inspection_data(rec('inspection',p['id']))
        require('inspector')
        if action=='test_defaults':
            r=rec('item',p['id'])
            if not r.electrical: raise UserError('Kein elektrischer Gegenstand.')
            return {'item_id':r.id,'test_date':str(fields.Date.context_today(r)),'scope':'repair' if r.inspection_status=='fail' else 'repeat','standard':'','site':r.location_id.name or '', 'prior_fail':r.inspection_status=='fail','repeat_required':bool(model('measurement').sudo().search_count([('inspection_id.item_id','=',r.id),('reading','not in',[False,''])],limit=1)), 'profiles':profile_data(), 'lines':[{'metric':m,'unit':u,'result':'pending'} for m,u in METRICS+(FIXED_METRICS if r.kind=='fixed' else [])]}
        if action=='save_test':
            r=rec('inspection',p['id']) if p.get('id') else None
            item=rec('item',p['item_id'])
            if r and r.item_id!=item: raise UserError('Falscher Gegenstand.')
            keys=('barcode','scope','standard','protection','device','calibration','site','visual','functional','result','notes','test_date','next_due','repeat_reason','repair_notes')
            vals={k:str(p.get(k) or '').strip() or False for k in keys}
            if not all(vals[k] for k in ('scope','standard','protection','device','test_date')): raise UserError('Prüfanlass, Norm, Schutzklasse, Messgerät und Datum sind erforderlich.')
            vals['coverage_confirmed'] = p.get('coverage_confirmed') is True
            lines=p.get('lines',[])
            if len(lines)>200: raise UserError('Maximal 200 Messzeilen je Protokoll.')
            if 'repair_file' in p:
                vals['repair_file'] = p['repair_file'] or False
                vals['repair_filename'] = str(p.get('repair_filename') or 'Reparaturprotokoll.pdf')[:200] if vals['repair_file'] else False
            cmds=[]
            existing = {l.id:l for l in r.line_ids} if r else {}
            seen=set()
            for i,l in enumerate(lines):
                v={k:str(l.get(k) or '').strip() for k in ('metric','reading','unit','limit','method','result','notes','limit_profile','limit_reason')}
                if not v['metric']: raise UserError('Messgröße darf nicht leer sein.')
                v.update(sequence=(i+1)*10,result=v['result'] or 'pending',limit_profile=v['limit_profile'] or 'custom')
                lid=int(l['id']) if l.get('id') else None
                if lid:
                    if lid not in existing or lid in seen: raise UserError('Ungültige Messzeilen-ID.')
                    seen.add(lid)
                    changed={k:value for k,value in v.items() if (existing[lid][k] or '') != value}
                    if changed: cmds.append((1,lid,changed))
                else:
                    cmds.append((0,0,v))
            cmds += [(2,lid,0) for lid in existing if lid not in seen]
            if cmds or not r: vals['line_ids']=cmds
            if r: r.write(vals)
            else: r=model('inspection').create(dict(vals,item_id=item.id))
            if p.get('finalize'): r.action_finalize()
            if r.barcode and p.get('scanned_code') == r.barcode:
                item._record_scan()
            return inspection_data(r)
        raise UserError('Unbekannte Aktion.')
