import io
import logging
import threading
import math
import time
import uuid

from odoo.http import request

from ..models.analytics import GEOIP_ATTACHMENT_PARAM

_logger = logging.getLogger(__name__)
_geo_lock = threading.Lock()
_geo_cache = {'key': None, 'reader': None}


def _fallback_city():
    # One private local database reader per worker, no network requests.
    raw_id = request.env['ir.config_parameter'].sudo().get_param(GEOIP_ATTACHMENT_PARAM)
    if not raw_id or not str(raw_id).isdigit() or int(raw_id) == 0:
        return {}
    attachment = request.env['ir.attachment'].sudo().browse(int(raw_id)).exists()
    if not attachment or attachment.public or attachment.res_model != 'ir.config_parameter' or attachment.name != 'Showcase GeoIP City.mmdb':
        return {}
    ip = request.httprequest.remote_addr
    if not ip:
        return {}
    key = (request.env.cr.dbname, attachment.id, attachment.checksum)
    with _geo_lock:
        if _geo_cache['key'] != key:
            import maxminddb
            reader = maxminddb.open_database(io.BytesIO(attachment.raw), mode=maxminddb.MODE_FD)
            if _geo_cache['reader']:
                _geo_cache['reader'].close()
            _geo_cache.update(key=key, reader=reader)
        return _geo_cache['reader'].get(ip) or {}


def _set_coords(geo, lat, lon):
    if lat is not None and lon is not None and math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
        geo.update(geo_has_coordinates=True, latitude=round(lat, 1), longitude=round(lon, 1))



def consent_state(show):
    if not show or not show.published or not show.analytics_enabled:
        return None
    state = request.session.get('gl_analytics_consent_%s' % show.id) or {}
    if isinstance(state, dict) and state.get('until', 0) > time.time():
        return state.get('allowed')
    return None


def geo_location():
    geo = {'city': '', 'country': '', 'country_code': '', 'geo_has_coordinates': False,
           'latitude': 0.0, 'longitude': 0.0}
    try:
        ip_geo = request.geoip
        geo['country'] = (ip_geo.country.name or '')[:128]
        geo['country_code'] = (ip_geo.country.iso_code or '')[:8]
        geo['city'] = (ip_geo.city.name or '')[:128]
        lat, lon = ip_geo.location.latitude, ip_geo.location.longitude
        _set_coords(geo, lat, lon)
    except Exception:
        # City DB is optional on Odoo hosts; retain country if available.
        pass
    if not geo['city'] or not geo['geo_has_coordinates']:
        try:
            data = _fallback_city()
            city = data.get('city', {}).get('names', {})
            country = data.get('country', {})
            names = country.get('names', {})
            loc = data.get('location', {})
            if city:
                geo['city'] = (city.get('de') or city.get('en') or geo['city'])[:128]
            geo['country'] = (names.get('de') or names.get('en') or geo['country'])[:128]
            geo['country_code'] = (country.get('iso_code') or geo['country_code'])[:8]
            _set_coords(geo, loc.get('latitude'), loc.get('longitude'))
        except Exception:
            # Missing / unreadable optional database must not break public pages.
            _logger.debug('Showcase optional GeoIP lookup failed', exc_info=True)
    return geo


def record_event(show, kind, media=None, key=None, seconds=0, geo=None):
    # Analytics must never prevent access to the original content.
    try:
        if consent_state(show) is not True:
            return
        with request.env.cr.savepoint():
            request.env['gl.showcase.analytics.event'].sudo()._record(
                show, key or uuid.uuid4().hex, kind, media.id if media else 0,
                media.name if media else '', seconds, geo if geo is not None else geo_location())
    except Exception:
        _logger.warning('Showcase analytics event could not be stored', exc_info=True)
