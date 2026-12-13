from collections import defaultdict
from datetime import timedelta
from math import asin, cos, radians, sin, sqrt
import unicodedata
from ..models.postcode import normalize_postcode

MIN_GROUP = 1  # Testversion. Produktiv für echte Besucher mindestens 5 verwenden.
MAX_REGISTRATIONS = 100000
VENUE_LAT, VENUE_LON = 48.08, 11.13

def distance_km(lat, lon):
    a,b=radians(lat),radians(VENUE_LAT)
    h=sin((a-b)/2)**2+cos(a)*cos(b)*sin(radians(lon-VENUE_LON)/2)**2
    return round(6371*2*asin(min(1,sqrt(h))))

def normalized(value):
    return ' '.join(unicodedata.normalize('NFKC',value or '').casefold().split())

def identities(rows):
    """Connected components: exact normalized name OR email, transitively.
    Rows contain only internal data; never use for access control."""
    parent={}
    def root(x):
        parent.setdefault(x,x)
        while parent[x]!=x:
            parent[x]=parent[parent[x]]; x=parent[x]
        return x
    def union(a,b):
        a,b=root(a),root(b)
        if a!=b: parent[max(a,b)]=min(a,b)
    seen={}
    for r in rows:
        pid=r['partner']; root(pid)
        for kind in ('name','email'):
            val=normalized(r.get(kind))
            if not val: continue
            k=(kind,val)
            if k in seen: union(pid,seen[k])
            else: seen[k]=pid
    return {p:root(p) for p in parent}

def aggregate(rows, indexes, channels, cutoff=None, event_id=0):
    ids=identities(rows)
    groups=defaultdict(lambda:{'buyers':0,'tickets':0,'web':0,'app':0})
    latest={}; selected=0; missing=0; buyers=set(); totals=defaultdict(lambda:{'tickets':0,'web':0,'app':0})
    for r in rows:
        if r['channel'] not in channels or (event_id and r['event']!=event_id) or (cutoff and r['date']<cutoff): continue
        selected+=1; pid=ids[r['partner']]; buyers.add(pid)
        totals[pid]['tickets']+=1; totals[pid][r['channel']]+=1
        key=(r['country'],r['code'])
        if r['code'] not in indexes.get(r['country'],{}): missing+=1; continue
        rank=(r['date'],r['id'])
        if pid not in latest or rank>latest[pid][0]: latest[pid]=(rank,key)
    for pid,(_,key) in latest.items():
        g=groups[key];g['buyers']+=1
        for field in ('tickets','web','app'):g[field]+=totals[pid][field]
    cells=[]
    for (country,code),g in groups.items():
        if g['buyers']<MIN_GROUP: continue
        lat,lon,city=indexes[country][code]
        cells.append({'lat':round(lat,3),'lon':round(lon,3),'step':.05,'count':g['buyers'],'buyers':g['buyers'],'tickets':g['tickets'],'web_tickets':g['web'],'app_tickets':g['app'],'label':f'{country} {code} · {city}','distance_km':distance_km(lat,lon)})
    cells.sort(key=lambda c:(-c['count'],c['label']))
    return cells[:2000], selected, len(buyers), missing

def buyer_data(env,t,period,event_id,channels=('web','app')):
    registration=env['event.registration'].sudo().with_context(active_test=False)
    domain=[('state','in',['open','done']),('sale_status','=','sold'),('sale_order_id.state','=','sale'),('sale_order_line_id.price_total','>',0),('sale_order_id.company_id','in',env.companies.ids)]
    events=registration._read_group(domain,['event_id'],['__count'])
    options=sorted([{'id':e.id,'title':e.name} for e,n in events if e],key=lambda e:e['title'].casefold())
    if event_id and event_id not in {e['id'] for e in options}:
        return {'enabled':True,'cells':[],'events':options,'message':'Keine passenden bestätigten Tickets.'}
    if registration.search_count(domain,limit=MAX_REGISTRATIONS+1)>MAX_REGISTRATIONS:
        return {'enabled':True,'cells':[],'events':options,'message':'Mehr als 100.000 Registrierungen: vollständiger Dublettenabgleich benötigt eine separate Hintergrundauswertung.'}
    indexes={r.country_id.code:r._index() for r in env['gl.app.postcode.dataset'].sudo().search([])}
    if not indexes:return {'enabled':True,'cells':[],'events':options,'message':'Keine PLZ-Referenzdaten installiert.'}
    rows=[];cursor=0
    while True:
        regs=registration.search(domain+[('id','>',cursor)],order='id',limit=2000)
        if not regs:break
        cursor=regs[-1].id
        for reg in regs:
            order=reg.sale_order_id; buyer=order.partner_id; address=order.partner_invoice_id or buyer
            if not buyer:continue
            if not address.zip or not address.country_id:address=buyer
            rows.append({'id':reg.id,'partner':buyer.id,'name':buyer.name,'email':buyer.email,'country':address.country_id.code,'code':normalize_postcode(address.zip),'event':reg.event_id.id,'date':order.date_order or reg.create_date or t,'channel':'app' if reg.gl_app_purchase else 'web'})
    cells,total,unique,missing=aggregate(rows,indexes,channels,t-timedelta(days=period) if period else None,event_id)
    return {'enabled':True,'cells':cells,'events':options,'minimum':MIN_GROUP,'total_tickets':total,'unique_buyers':unique,'missing_postcodes':missing,
        'message':f'{unique} geschätzte eindeutige Käufer, {total} Tickets; {missing} Tickets ohne zuordenbare PLZ. Jeder Käufer und seine Tickets werden der letzten zuordenbaren Rechnungs-PLZ der Auswahl zugeordnet. Unmarkierte Käufe = Web (historische Annahme). Namensgleichheit kann verschiedene Personen zusammenfassen.'}
