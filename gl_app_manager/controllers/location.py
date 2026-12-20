import hashlib
import json
import math
from math import ceil
import re
from datetime import timedelta, datetime
from zoneinfo import ZoneInfo
from datetime import timezone
from urllib.parse import quote
from odoo import fields, http, SUPERUSER_ID
from odoo.http import request
from werkzeug.exceptions import Forbidden, NotFound
from ..models.location import DEFAULT_PARKING_NOTICE
from .buyer_stats import buyer_data, MIN_GROUP
from .app_copy import app_markup

BASE = '/groundlift/app/v1'
MAPS = 'https://www.google.com/maps/dir/?api=1&destination=' + quote('Landsberger Straße 57, 82266 Inning am Ammersee, Alte Brauerei Stegen')
NO_STORE = [('Cache-Control','private, no-store, max-age=0'), ('Referrer-Policy','no-referrer'), ('X-Content-Type-Options','nosniff')]
BERLIN = ZoneInfo('Europe/Berlin')

def now():
    return fields.Datetime.now()

def local(dt):
    return dt.replace(tzinfo=timezone.utc).astimezone(BERLIN)

def cfg():
    return request.env['gl.app.settings'].sudo().search([],order='id',limit=1)

def reply(data, status=200):
    return request.make_json_response(data, status=status, headers=NO_STORE)

def parse_body():
    r=request.httprequest
    if r.mimetype != 'application/json' or not r.content_length or r.content_length > 1024:
        raise ValueError('body')
    d=json.loads(r.get_data())
    if not isinstance(d,dict): raise ValueError('body')
    return d

def digest(token, scope):
    if not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{64}',token):
        raise ValueError('token')
    return hashlib.sha256((scope+':'+token).encode()).hexdigest()

def window(e, t):
    return bool(e and e.date_begin and e.date_begin-timedelta(hours=3)<=t<e.date_begin+timedelta(minutes=30))

def cell(lat,lon,step):
    if type(lat) not in (int,float) or type(lon) not in (int,float) or not math.isfinite(lat) or not math.isfinite(lon) or not -90<=lat<90 or not -180<=lon<180:
        raise ValueError('position')
    return math.floor((lat+90)/step),math.floor((lon+180)/step)

def allowed_event(eid):
    if type(eid) is not int or eid<=0: return request.env['event.event'].browse()
    r=request.env['gl.app.travel.event'].sudo().search([('event_id','=',eid)],limit=1)
    return r.event_id if r else request.env['event.event'].browse()

def admin_only():
    u=request.env.user
    if not (u.has_group('gl_app_manager.group_app_manager') or u.has_group('base.group_system')):
        raise Forbidden()

def own_tickets():
    # Exact purchasing partner only; never authorize by email or commercial parent.
    return [('gl_gift_order_id','=',False),('sale_order_id.partner_id','=',request.env.user.partner_id.id),('sale_order_id.state','=','sale'),('sale_status','=','sold'),('state','in',['open','done']),('sale_order_line_id.price_total','>',0),('active','=',True)]


def registration_end(reg):
    # The event span can be longer than the customer's actual appointment
    # (Odoo 19 supports multi-slot events). All timestamps are server UTC.
    values=[reg.event_id.date_end,getattr(reg,'event_end_date',False)]
    slot=getattr(reg,'event_slot_id',False)
    if slot:
        values.extend(getattr(slot,k,False) for k in ('end_datetime','date_end'))
    dates=[d for d in values if isinstance(d,datetime)]
    return min(dates) if dates else None


def gift_ticket_domain():
    return [('gl_gift_order_id.gl_gift_recipient_id','=',request.env.user.partner_id.id),
            ('gl_gift_order_id.state','=','sale'),('state','in',['open','done']),('active','=',True)]

class LocationAPI(http.Controller):
    @http.route(BASE+'/navigation/config', type='http', auth='public', methods=['GET'], sitemap=False, save_session=False)
    def navigation_config(self, **kw):
        c=cfg()
        return reply({'parking_notice': c._public_parking_notice() if c else DEFAULT_PARKING_NOTICE})

    @http.route(BASE+'/location/config', type='http', auth='public', methods=['GET'], sitemap=False, save_session=False)
    def config(self, **kw):
        c=cfg(); t=now(); rows=[]
        if c and c.travel_enabled:
            records=request.env['gl.app.travel.event'].sudo().search([('event_id.date_begin','>=',t-timedelta(minutes=30)),('event_id.date_begin','<=',t+timedelta(hours=3))],limit=100)
            rows=[{'id':r.event_id.id,'title':r.event_id.name,'start':r.event_id.date_begin.isoformat()+'Z'} for r in records if window(r.event_id,t)]
        return reply({'travel':bool(c and c.travel_enabled),'origin':bool(c and c.origin_enabled),'tickets':bool(c and c.tickets_enabled),'events':rows})

    @http.route(BASE+'/location', type='http', auth='public', methods=['POST'], csrf=False, sitemap=False, save_session=False)
    def location(self, **kw):
        try:
            d=parse_body(); kind=d.get('kind'); action=d.get('action','report'); t=now(); day=local(t).date()
            if kind not in ('travel','origin') or action not in ('report','stop'): raise ValueError('kind')
            eid=d.get('event_id') if kind=='travel' else None
            if kind=='travel' and (type(eid) is not int or eid<=0): raise ValueError('event')
            # Origin keys rotate on the client every day; server also scopes to current day.
            key=digest(d.get('token'),f'travel:{eid}' if kind=='travel' else 'origin:'+str(day))
            model=request.env['gl.app.location.sample'].with_user(SUPERUSER_ID).sudo()
            request.env.cr.execute('SELECT pg_try_advisory_xact_lock(%s)', (613728411,))
            if not request.env.cr.fetchone()[0]: return reply({'ok':False,'reason':'busy'},429)
            row=model.search([('kind','=',kind),('token_hash','=',key)],limit=1)
            if action=='stop':
                row.unlink(); return reply({'ok':True})
            c=cfg()
            if not c or not c[kind+'_enabled']: return reply({'ok':False,'reason':'disabled'},403)
            if row and row.write_date and row.write_date>t-timedelta(seconds=45): return reply({'ok':True})
            if model.search_count([('write_date','>',t-timedelta(minutes=1))],limit=300)>=300: return reply({'ok':False,'reason':'busy'},429)
            grid_version=0; accuracy_km=0; region_label=False
            if kind=='travel':
                e=allowed_event(eid)
                if not window(e,t): return reply({'ok':False,'reason':'window'},403)
                lat,lon=cell(d.get('lat'),d.get('lon'),.04)
                expiry=min(t+timedelta(minutes=10),e.date_begin+timedelta(minutes=30))
            else:
                if row: return reply({'ok':True})
                try:
                    loc=request.geoip.location
                    lat,lon=cell(loc.latitude,loc.longitude,.1)
                    grid_version=1
                    radius=getattr(loc,'accuracy_radius',None)
                    if isinstance(radius,(int,float)) and math.isfinite(radius) and radius>0:
                        accuracy_km=min(20000, max(10,math.ceil(radius/10)*10))
                    region_label=(request.geoip.city.name or '')[:100]
                except (AttributeError,TypeError,ValueError,OSError):
                    return reply({'ok':False,'reason':'geoip_unavailable'},503)
                expiry=t+timedelta(days=90)
            vals={'kind':kind,'token_hash':key,'event_id':eid or False,'day':day,'lat_cell':lat,'lon_cell':lon,'expires':expiry,'grid_version':grid_version,'accuracy_km':accuracy_km,'region_label':region_label}
            if row: row.write(vals)
            else: model.create(vals)
            return reply({'ok':True})
        except (ValueError,TypeError,KeyError,OverflowError):
            return reply({'ok':False,'reason':'invalid'},400)

    @http.route('/groundlift/app/location-map', type='http', auth='user', methods=['GET'], sitemap=False)
    def map_page(self, **kw):
        admin_only()
        # Odoo 19 returns rendered HTML, not a Response, with lazy=False.
        html=request.render('gl_app_manager.location_map', {}, lazy=False)
        headers=[(key,value) for key,value in NO_STORE if key != 'Referrer-Policy']
        headers += [('Referrer-Policy','strict-origin-when-cross-origin'), ('Content-Type','text/html; charset=utf-8')]
        return request.make_response(html, headers=headers)

    @http.route('/groundlift/app/location-map/data', type='http', auth='user', methods=['GET'], sitemap=False)
    def map_data(self, kind='travel', event_id='', days='30', channels='web,app', **kw):
        admin_only(); t=now(); c=cfg()
        if kind=='buyer':
            if not c or not c.buyer_origin_enabled:
                return reply({'enabled':False,'cells':[],'events':[],'message':'Käufer-Einzugsgebiete sind deaktiviert. Bitte im App Manager unter Einstellungen aktivieren.'})
            try: period=None if days=='all' else max(1,min(365,int(days)))
            except (ValueError,TypeError): period=30
            try: eid=max(0,int(event_id or 0))
            except (ValueError,TypeError): eid=0
            return reply(buyer_data(request.env,t,period,eid,tuple(x for x in ('web','app') if x in channels.split(','))))
        if kind not in ('travel','origin'): return reply({'ok':False},400)
        if not c or not c[kind+'_enabled']: return reply({'enabled':False,'cells':[],'events':[]})
        records=request.env['gl.app.travel.event'].sudo().search([('event_id.date_begin','>=',t-timedelta(minutes=30)),('event_id.date_begin','<=',t+timedelta(hours=3))],limit=100)
        events=[{'id':r.event_id.id,'title':r.event_id.name} for r in records if window(r.event_id,t)] if kind=='travel' else []
        args=[kind,t]; extra=''; attendance=None
        if kind=='travel':
            try: eid=int(event_id)
            except (TypeError,ValueError): eid=0
            if eid not in [e['id'] for e in events]: return reply({'enabled':True,'cells':[],'events':events})
            extra=' AND event_id=%s'; args.append(eid)
            # Aggregate registration desk states separately; never cross-match locations to tickets.
            registration=request.env['event.registration'].sudo()
            base=[('event_id','=',eid),('active','=',True)]
            attendance={'open':registration.search_count(base+[('state','=','open')]),'done':registration.search_count(base+[('state','=','done')])}
        else:
            try: period=max(1,min(90,int(days)))
            except (ValueError,TypeError): period=30
            extra=' AND day >= %s'; args.append(local(t).date()-timedelta(days=period-1))
        # Old IP cells retain their original resolution; do not reinterpret historical data.
        request.env.cr.execute('SELECT lat_cell,lon_cell,COALESCE(grid_version,0),count(*),max(accuracy_km),min(COALESCE(accuracy_km,0)),min(region_label),max(region_label) FROM gl_app_location_sample WHERE kind=%s AND expires>%s'+extra+' GROUP BY lat_cell,lon_cell,COALESCE(grid_version,0) HAVING count(*)>=%s ORDER BY count(*) DESC LIMIT 2000',tuple(args+[MIN_GROUP]))
        cells=[]
        for a,b,version,n,radius,min_radius,first,last in request.env.cr.fetchall():
            step=.04 if kind=='travel' else (.1 if version==1 else .5)
            cells.append({'lat':round((a+.5)*step-90,5),'lon':round((b+.5)*step-180,5),'count':n,'step':step,
                          'accuracy_km':(radius or 0) if min_radius else 0,'label':first if first and first==last else ''})
        return reply({'enabled':True,'cells':cells,'events':events,'attendance':attendance,'minimum':MIN_GROUP})

    @http.route('/groundlift/app/my-tickets',type='http',auth='user',methods=['GET'],sitemap=False)
    def tickets(self, **kw):
        c=cfg()
        if not c or not c.tickets_enabled: raise NotFound()
        t=now()
        domain=own_tickets()+[('event_id.date_end','>',t),('event_end_date','>',t),('event_id.active','=',True),('event_id.kanban_state','!=','cancel')]
        if kw.get('event_id'):
            if not str(kw['event_id']).isdigit(): raise NotFound()
            domain.append(('event_id','=',int(kw['event_id'])))
        model=request.env['event.registration'].sudo()
        gift_domain=gift_ticket_domain()+[('event_id.date_end','>',t),('event_end_date','>',t),('event_id.active','=',True),('event_id.kanban_state','!=','cancel')]
        if kw.get('event_id'):gift_domain.append(('event_id','=',int(kw['event_id'])))
        regs=(model.search(domain)|model.search(gift_domain)).sorted(lambda r:(r.event_begin_date or r.event_id.date_begin or t,r.id))[:300]
        cards=[]; t=now()
        regs=regs.filtered(lambda r:registration_end(r) and registration_end(r)>t and r._gl_gift_ticket_valid())
        for r in regs:
            start=r.event_begin_date or r.event_id.date_begin
            cards.append({'id':r.id,'title':r.event_id.name,'attendee':r.name or '', 'date':local(start).strftime('%d.%m.%Y · %H:%M Uhr') if start else '', 'today':bool(start and local(start).date()==local(t).date()),'used':r.state=='done','qr':bool(r.barcode),'end_epoch':int(registration_end(r).replace(tzinfo=timezone.utc).timestamp()*1000)})
        refresh_seconds=min([60]+[max(1,ceil((registration_end(r)-t).total_seconds())) for r in regs])
        html=request.render('gl_app_manager.my_tickets_page',{'cards':cards,'refresh_seconds':refresh_seconds,'server_epoch':int(t.replace(tzinfo=timezone.utc).timestamp()*1000),'maps_url':MAPS,'parking_notice':c._public_parking_notice()},lazy=False)
        return request.make_response(app_markup(html), headers=NO_STORE+[('Content-Type','text/html; charset=utf-8')])

    @http.route('/groundlift/app/my-tickets/qr/<int:registration_id>',type='http',auth='user',methods=['GET'],sitemap=False)
    def qr(self, registration_id, **kw):
        c=cfg()
        if not c or not c.tickets_enabled: raise NotFound()
        t=now(); model=request.env['event.registration'].sudo()
        extra=[('id','=',registration_id),('event_id.date_end','>',t),('event_end_date','>',t),('event_id.active','=',True),('event_id.kanban_state','!=','cancel')]
        r=model.search(own_tickets()+extra,limit=1) or model.search(gift_ticket_domain()+extra,limit=1)
        if not r or not r.barcode or r.state=='done' or not registration_end(r) or registration_end(r)<=t or not r._gl_gift_ticket_valid(): raise NotFound()
        png=request.env['ir.actions.report'].sudo().barcode('QR',r.barcode,width=300,height=300,quiet=True)
        return request.make_response(png, headers=NO_STORE+[('Content-Type','image/png')])
