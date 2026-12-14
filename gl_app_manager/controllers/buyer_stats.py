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
        qty=r.get('qty',1)
        selected+=qty; pid=ids[r['partner']]; buyers.add(pid)
        totals[pid]['tickets']+=qty; totals[pid][r['channel']]+=qty
        key=(r['country'],r['code'])
        if r['code'] not in indexes.get(r['country'],{}): missing+=qty; continue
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

def resolve_address(addresses, indexes, company_country):
    """Use explicit billing/buyer country first; infer DE only for missing country
    and a five-digit postcode present in the installed German reference."""
    first = ('', '', False)
    for country, code in addresses:
        country=(country or '').upper(); code=normalize_postcode(code)
        if not code: continue
        if not first[1]: first=(country,code,False)
        if code in indexes.get(country,{}): return country,code,False
        if not country and company_country=='DE' and len(code)==5 and code.isascii() and code.isdigit() and code in indexes.get('DE',{}):
            return 'DE',code,True
    return first


def line_counts(quantity, registrations):
    """Registrations, if present, remain authoritative for cancellations.
    Historical confirmed sale lines without registrations use ordered quantity."""
    if registrations:
        return {channel:sum(1 for state,app in registrations if state!='cancel' and ('app' if app else 'web')==channel) for channel in ('web','app')}
    return {'web':max(0,int(quantity)), 'app':0}


def buyer_data(env,t,period,event_id,channels=('web','app')):
    lines=env['sale.order.line'].sudo().with_context(active_test=False)
    domain=[('event_id','!=',False),('order_id.state','=','sale'),('price_total','>',0),('product_uom_qty','>',0),('order_id.company_id','in',env.companies.ids)]
    events=lines._read_group(domain,['event_id'],['__count'])
    options=sorted([{'id':e.id,'title':e.name} for e,n in events if e],key=lambda e:e['title'].casefold())
    count=lines.search_count(domain,limit=MAX_REGISTRATIONS+1)
    base={'enabled':True,'cells':[],'events':options,'minimum':MIN_GROUP}
    if count>MAX_REGISTRATIONS:
        return dict(base,message='Mehr als 100.000 Ticketpositionen: vollständiger Dublettenabgleich benötigt eine separate Hintergrundauswertung.')
    indexes={r.country_id.code.upper():r._index() for r in env['gl.app.postcode.dataset'].sudo().with_context(bin_size=False).search([])}
    indexes={k:v for k,v in indexes.items() if v}
    diag={'sale_lines':count,'reference_countries':{k:len(v) for k,v in indexes.items()},'selected_tickets':0,'missing_zip':0,'unknown_zip':0,'inferred_de':0,'without_registration':0,'without_buyer':0}
    if not indexes:
        diag['selected_tickets']=None
        return dict(base,diagnostics=diag,message=f'{count} bestätigte Ticketpositionen gefunden. Keine PLZ-Referenzdaten installiert. Bitte unter PLZ-Referenzdaten DE.zip importieren.')
    rows=[];cursor=0
    cutoff=t-timedelta(days=period) if period else None
    while True:
        batch=lines.search(domain+[('id','>',cursor)],order='id',limit=1000)
        if not batch:break
        cursor=batch[-1].id
        for line in batch:
            order=line.order_id; buyer=order.partner_id; invoice=order.partner_invoice_id
            date=order.date_order or line.create_date or t
            in_scope=(not event_id or line.event_id.id==event_id) and (not cutoff or date>=cutoff)
            regs=line.with_context(active_test=False).registration_ids
            # Search with inactive records enabled to avoid resurrecting cancelled/archive rows.
            counts=line_counts(line.product_uom_qty,[(x.state,x.gl_app_purchase) for x in regs])
            selected=sum(q for ch,q in counts.items() if ch in channels) if in_scope else 0
            diag['selected_tickets']+=selected
            if not regs: diag['without_registration']+=selected
            if not buyer:
                diag['without_buyer']+=selected;continue
            addresses=[(p.country_id.code,p.zip) for p in (invoice,buyer,buyer.commercial_partner_id) if p]
            country,code,inferred=resolve_address(addresses,indexes,order.company_id.country_id.code)
            if not code:diag['missing_zip']+=selected
            elif code not in indexes.get(country,{}):diag['unknown_zip']+=selected
            if inferred:diag['inferred_de']+=selected
            for ch,qty in counts.items():
                if qty:
                    rows.append({'id':line.id,'partner':buyer.id,'name':buyer.name,'email':buyer.email,'country':country,'code':code,'event':line.event_id.id,'date':date,'channel':ch,'qty':qty})
    cells,total,unique,missing=aggregate(rows,indexes,channels,cutoff,event_id)
    return dict(base,cells=cells,total_tickets=total,unique_buyers=unique,missing_postcodes=missing,diagnostics=diag,
        message=f'{unique} geschätzte eindeutige Käufer, {total} Tickets; {missing} Tickets ohne zuordenbare PLZ. Letzte zuordenbare Rechnungs-PLZ je Käufer. Unmarkierte Käufe = Web (historische Annahme). Namensgleichheit kann verschiedene Personen zusammenfassen.')
