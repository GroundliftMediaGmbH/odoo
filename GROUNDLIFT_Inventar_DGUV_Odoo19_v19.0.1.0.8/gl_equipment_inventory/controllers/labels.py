import base64
import json
from html import escape

from psycopg2 import IntegrityError
from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from .portal import BASE, HEADERS, require
from ..models.label_layout import BUILTINS, DEFAULT, make_pdf, numbers, validate

URL = BASE + '/barcodes'
ASSETS = '/gl_equipment_inventory/static/src/'

def _private(name):
    return request.env['gl.equipment.label.' + name].sudo().with_context(bin_size=False)

def _owner():
    return [('company_id', '=', request.env.company.id), ('user_id', '=', request.env.uid)]

def _owner_vals():
    return {'company_id': request.env.company.id, 'user_id': request.env.uid}

def _stamp(date):
    return date.isoformat() + 'Z' if date else ''

def _save_layout(layout, name):
    settings = _private('settings')
    row = settings.search(_owner(), limit=1)
    vals = {'layout': layout, 'preset_name': name}
    if row:
        row.write(vals)
    else:
        settings.create(dict(_owner_vals(), **vals))

def _preset_name(value):
    return str(value or '').strip()[:120]

def _job_data(job):
    events = _private('reprint').search([('job_id', '=', job.id)], limit=1)
    return {
        'id': job.id, 'start': '%06d' % job.start_number, 'end': '%06d' % job.end_number,
        'count': job.quantity, 'name': job.preset_name or 'Individuelles Layout',
        'user': job.user_id.name, 'date': _stamp(job.create_date),
        'pages': (job.quantity + job.layout['cols'] * job.layout['rows'] - 1) // (job.layout['cols'] * job.layout['rows']),
        'reprints': _private('reprint').search_count([('job_id', '=', job.id)]),
        'last_reprint': _stamp(events.create_date) if events else '',
        'last_reprint_user': events.user_id.name if events else '',
    }

def _pdf_result(pdf, filename):
    return {'pdf': base64.b64encode(pdf).decode('ascii'), 'filename': filename}

def _job_pdf(job):
    return {'pdf': job.pdf.decode('ascii') if isinstance(job.pdf, bytes) else job.pdf,
            'filename': 'GROUNDLIFT_Barcodes_%06d-%06d.pdf' % (job.start_number, job.end_number)}

def _history(before=None):
    domain = [('company_id', '=', request.env.company.id)]
    if before:
        domain += [('id', '<', int(before))]
    jobs = _private('job').search(domain, limit=31)
    return {'jobs': [_job_data(j) for j in jobs[:30]],
            'more': jobs[29].id if len(jobs) > 30 else None}

def _next_number():
    last = _private('number').search([], order='code desc', limit=1)
    return '%06d' % (int(last.code)+1) if last and int(last.code)<999999 else ('' if last else '000001')

def _initial():
    settings = _private('settings').search(_owner(), limit=1)
    presets = _private('preset').search(_owner())
    return {
        'builtins': BUILTINS, 'layout': settings.layout if settings else DEFAULT,
        'name': settings.preset_name if settings else BUILTINS['labelident']['name'],
        'presets': [{'id': p.id, 'name': p.name, 'layout': p.layout} for p in presets],
        'next': _next_number(), 'history': _history(),
        'company': request.env.company.name,
    }

class EquipmentLabels(http.Controller):
    @http.route(URL, type='http', auth='user', methods=['GET'], sitemap=False)
    def label_home(self, **kw):
        require('employee')
        token = escape(str(request.csrf_token()), quote=True)
        page = f'''<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive,nosnippet"><meta name="referrer" content="no-referrer">
<title>GROUNDLIFT | Barcode-Druck</title>
<link rel="stylesheet" href="{ASSETS}labels.css?v=19.0.1.0.8"></head>
<body><header><a href="{BASE}">GROUNDLIFT <span>INVENTAR</span></a><a href="{BASE}">Zum Inventar</a></header>
<main id="labels" data-csrf="{token}"><p>Barcode-Druck wird geladen …</p></main>
<script src="{ASSETS}labels_preview.js?v=19.0.1.0.8" defer></script>
<script src="{ASSETS}labels.js?v=19.0.1.0.8" defer></script></body></html>'''
        return request.make_response(page, headers=HEADERS+[('Content-Type','text/html; charset=utf-8')])

    @http.route(URL+'/api', type='http', auth='user', methods=['POST'], csrf=True, sitemap=False)
    def label_api(self, action=None, payload='{}', **kw):
        require('employee')
        try:
            with request.env.cr.savepoint():
                p = json.loads(payload)
                if not isinstance(p, dict):
                    raise ValueError('Ungültige Eingabedaten.')
                data = self._dispatch(action, p)
                request.env.flush_all()
            return request.make_json_response({'ok': True, 'data': data}, headers=HEADERS)
        except AccessError:
            return request.make_json_response({'ok': False, 'error': 'Keine Berechtigung.'}, headers=HEADERS, status=403)
        except (ValueError, UserError) as e:
            return request.make_json_response({'ok': False, 'error': str(e)}, headers=HEADERS, status=400)
        except IntegrityError:
            return request.make_json_response({'ok': False, 'error': 'Datenkonflikt: Eine Nummer bzw. ein Preset wurde bereits gespeichert. Bitte aktualisieren.'}, headers=HEADERS, status=409)
        except (KeyError, TypeError, OverflowError):
            return request.make_json_response({'ok': False, 'error': 'Ungültige Eingabedaten.'}, headers=HEADERS, status=400)

    def _dispatch(self, action, p):
        if action == 'init':
            return _initial()
        if action == 'history':
            return _history(p.get('before'))
        if action == 'reprint':
            job = _private('job').search([('id', '=', int(p['id'])), ('company_id', '=', request.env.company.id)], limit=1)
            if not job:
                raise AccessError('Druckauftrag nicht gefunden.')
            _private('reprint').create({'job_id': job.id, 'user_id': request.env.uid})
            return _job_pdf(job)
        if action not in ('save', 'preset', 'test', 'print'):
            raise ValueError('Unbekannte Aktion.')
        layout = validate(p.get('layout'))
        name = _preset_name(p.get('name'))
        if action == 'save':
            _save_layout(layout, name)
            return True
        if action == 'preset':
            name = _preset_name(p.get('preset'))
            if not name:
                raise ValueError('Bitte einen Preset-Namen eingeben.')
            presets = _private('preset')
            row = presets.search(_owner()+[('name', '=', name)], limit=1)
            if row:
                row.write({'layout': layout})
            else:
                row = presets.create(dict(_owner_vals(), name=name, layout=layout))
            _save_layout(layout, name)
            return {'id': row.id, 'name': name, 'layout': layout}
        if action == 'test':
            # Calibration only: one complete sheet, no number reservation or print history.
            _save_layout(layout, name)
            return _pdf_result(make_pdf(layout, 123456, 1, test=True), 'GROUNDLIFT_Testdruck_A4.pdf')
        start, count = numbers(p.get('start'), p.get('count'))
        codes = ['%06d' % n for n in range(start, start+count)]
        if _private('number').search_count([('code', 'in', codes)], limit=1):
            raise UserError('Mindestens eine Nummer wurde schon ausgegeben. Bitte einen anderen Start wählen oder die Historie zum Wiederholen verwenden.')
        if request.env['gl.equipment.identifier'].sudo().search_count([('code', 'in', codes)], limit=1):
            raise UserError('Mindestens eine Nummer ist bereits einem Inventarobjekt oder einer DGUV-Prüfung zugeordnet. Bitte einen anderen Nummernbereich wählen.')
        pdf = make_pdf(layout, start, count)
        job = _private('job').create(dict(_owner_vals(), start_number=start, end_number=start+count-1,
                                          quantity=count, layout=layout, preset_name=name,
                                          pdf=base64.b64encode(pdf)))
        # A database unique constraint also prevents overlapping concurrent print requests.
        _private('number').create([{'job_id': job.id, 'code': code} for code in codes])
        _save_layout(layout, name)
        return dict(_job_pdf(job), next=_next_number(), history=_history())
