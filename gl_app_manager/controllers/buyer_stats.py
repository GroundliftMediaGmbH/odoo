from collections import defaultdict
from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

from ..models.postcode import normalize_postcode

MIN_GROUP = 1  # Testversion: auch einzelne Meldungen/Käuferkontakte sichtbar.
MAX_REGISTRATIONS = 100000
VENUE_LAT, VENUE_LON = 48.08, 11.13  # approximate Stegen reference, not a routing distance


def distance_km(lat, lon):
    a, b = radians(lat), radians(VENUE_LAT)
    h = sin((a-b)/2)**2 + cos(a)*cos(b)*sin(radians(lon-VENUE_LON)/2)**2
    return round(6371*2*asin(min(1,sqrt(h))))


def buyer_data(env, t, period, event_id):
    # Limit privileged reporting to companies enabled in the current user's session.
    registration = env['event.registration'].sudo()
    domain = [('active','=',True), ('state','in',['open','done']), ('sale_status','=','sold'),
              ('sale_order_id.state','=','sale'), ('sale_order_line_id.price_total','>',0),
              ('sale_order_id.company_id','in',env.companies.ids),
              ('sale_order_id.date_order','>=',t-timedelta(days=period)), ('sale_order_id.date_order','<=',t)]
    events = registration._read_group(domain, ['event_id'], ['__count'], limit=1000)
    options = [{'id':event.id,'title':event.name} for event,n in events if event]
    options.sort(key=lambda e: e['title'].casefold())
    if event_id:
        if event_id not in {e['id'] for e in options}:
            return {'enabled':True,'cells':[],'events':options,'message':'Veranstaltung nicht im ausgewählten Bestellzeitraum.'}
        domain.append(('event_id','=',event_id))
    if registration.search_count(domain, limit=MAX_REGISTRATIONS+1)>MAX_REGISTRATIONS:
        return {'enabled':True,'cells':[],'events':options,'message':'Zu viele Tickets. Bitte Zeitraum verkürzen oder Veranstaltung auswählen.'}
    datasets = env['gl.app.postcode.dataset'].sudo().search([])
    indexes = {r.country_id.code:r._index() for r in datasets}
    if not indexes:
        return {'enabled':True,'cells':[],'events':options,'message':'Keine PLZ-Referenzdaten installiert. Bitte GeoNames-Länderdatei in Odoo importieren.'}
    groups = defaultdict(lambda: {'buyers':set(),'tickets':0})
    cursor = 0
    while True:
        regs = registration.search(domain+[('id','>',cursor)], order='id', limit=2000)
        if not regs:
            break
        cursor = regs[-1].id
        for reg in regs:
            order = reg.sale_order_id
            buyer = order.partner_id
            address = order.partner_invoice_id or buyer
            code = normalize_postcode(address.zip)
            country = address.country_id.code
            if not buyer or not country or not code:
                continue
            # No name, address, email, or buyer identifier is included in the response.
            if code not in indexes.get(country, {}):
                continue
            g = groups[(country,code)]
            g['buyers'].add(buyer.id)
            g['tickets'] += 1
    cells = []
    for (country,code),g in groups.items():
        if len(g['buyers']) < MIN_GROUP:
            continue
        lat,lon,city = indexes[country][code]
        cells.append({'lat':round(lat,3),'lon':round(lon,3),'step':.05,'count':g['tickets'],
                      'buyers':len(g['buyers']),'label':f'{country} {code} · {city}', 'distance_km':distance_km(lat,lon)})
    cells.sort(key=lambda c:(-c['count'],c['label']))
    cells = cells[:2000]
    return {'enabled':True,'cells':cells,'events':options,'minimum':MIN_GROUP,
            'message':f'PLZ-Gruppen ab {MIN_GROUP} Käuferkontakt(en). Fehlende oder nicht zuordenbare PLZ werden nicht kartiert.'}
