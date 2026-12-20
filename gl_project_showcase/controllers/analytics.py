import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta

from werkzeug.security import check_password_hash

from odoo import fields, http
from odoo.http import request

from .main import ShowcaseController
from .analytics_helpers import consent_state, geo_location, record_event


def duration(seconds):
    seconds = int(seconds or 0)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f'{hours:d}:{minutes:02d}:{secs:02d}' if hours else f'{minutes:d}:{secs:02d}'


class ShowcaseAnalyticsController(http.Controller):
    _show = ShowcaseController._show
    _is_allowed = ShowcaseController._is_allowed
    _editor_has_project_access = ShowcaseController._editor_has_project_access
    _render = ShowcaseController._render
    _showcase_headers = ShowcaseController._showcase_headers

    def _analytics_show(self, showcase_id):
        show = self._show(showcase_id)
        return show if show and show.published and show.analytics_enabled and self._is_allowed(show) else False

    def _json_response(self, payload, status=200):
        response = request.make_response(json.dumps(payload), headers=self._showcase_headers() + [('Content-Type','application/json')])
        response.status_code = status
        return response

    @http.route('/showcase/<int:showcase_id>/analytics/consent', type='http', auth='public', website=True, methods=['POST'], csrf=True, sitemap=False)
    def analytics_consent(self, showcase_id, allowed=None, **kw):
        show = self._analytics_show(showcase_id)
        if not show:
            return request.not_found()
        if allowed not in ('yes','no'):
            return self._json_response({'ok': False}, 400)
        request.session['gl_analytics_consent_%s' % show.id] = {
            'allowed': allowed == 'yes', 'until': time.time() + 86400,
            'key': uuid.uuid4().hex,
        }
        return self._json_response({'ok': True})

    @http.route('/showcase/<int:showcase_id>/analytics/collect', type='http', auth='public', website=True, methods=['POST'], csrf=True, sitemap=False)
    def analytics_collect(self, showcase_id, visit=None, events=None, **kw):
        show = self._analytics_show(showcase_id)
        if not show or consent_state(show) is not True:
            return self._json_response({'ok': False}, 403)
        try:
            if not isinstance(visit, str) or len(visit) != 36 or not isinstance(events, str) or len(events) > 16000:
                raise ValueError()
            visit = uuid.UUID(visit).hex
            events = json.loads(events)
            if not isinstance(events, list) or not 1 <= len(events) <= 50:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            return self._json_response({'ok': False}, 400)
        consent = request.session['gl_analytics_consent_%s' % show.id]
        prefix = hashlib.sha256((consent['key'] + visit).encode()).hexdigest()
        geo = geo_location()
        for item in events:
            if not isinstance(item, dict):
                continue
            kind = item.get('kind')
            seconds = item.get('seconds', 0)
            if type(seconds) is not int or not 0 <= seconds <= 86400:
                continue
            if kind == 'visit':
                record_event(show, kind, key=prefix + ':visit', seconds=seconds, geo=geo)
                continue
            if kind not in ('video','preview'):
                continue
            media_id = item.get('id')
            if type(media_id) is not int or not 0 < media_id < 2147483648:
                continue
            media = request.env['gl.showcase.video' if kind == 'video' else 'gl.showcase.document'].sudo().browse(media_id).exists()
            if not media or media.showcase_id.id != show.id:
                continue
            if kind == 'video':
                if seconds > 0:
                    record_event(show, kind, media, key=prefix + ':video:' + str(media_id), seconds=seconds, geo=geo)
            elif media.has_preview:
                try:
                    event_id = uuid.UUID(item.get('event')).hex
                except (ValueError, TypeError, AttributeError):
                    continue
                record_event(show, kind, media, key=prefix + ':preview:' + event_id, geo=geo)
        return self._json_response({'ok': True})

    def _stats_show(self, showcase_id):
        show = self._show(showcase_id)
        # Statistics are deliberately independent of the content's visibility/publication state.
        return show if show and show.analytics_username and show.analytics_password_hash and show.analytics_access_version else False

    def _stats_authorized(self, show):
        state = request.session.get('gl_analytics_login_%s' % show.id) or {}
        return isinstance(state, dict) and state.get('version') == show.analytics_access_version and state.get('until', 0) > time.time()

    def _stats_render(self, template, values, status=200):
        response = self._render(template, values, status)
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        return response

    @http.route('/showcase/<int:showcase_id>/statistics/login', type='http', auth='public', website=True, methods=['POST'], csrf=True, sitemap=False)
    def analytics_login(self, showcase_id, username=None, password=None, **kw):
        show = self._stats_show(showcase_id)
        if not show:
            return request.not_found()
        ip = request.httprequest.remote_addr or 'unknown'
        secret = request.env['ir.config_parameter'].sudo().get_param('database.secret') or show.analytics_access_version
        key = hmac.new(secret.encode(), ('stats:%s:%s' % (show.id, ip)).encode(), hashlib.sha256).hexdigest()
        bucket = int(time.time() // 900)
        attempts = request.env['gl.showcase.analytics.throttle'].sudo()._increment(key, bucket)
        if attempts > 10:
            return self._stats_render('gl_project_showcase.analytics_login', {'show': show, 'error': 'Zu viele Anmeldeversuche. Bitte später erneut versuchen.'}, 429)
        valid_password = isinstance(password, str) and len(password) <= 256 and check_password_hash(show.analytics_password_hash, password)
        valid_user = isinstance(username, str) and len(username) <= 128 and hmac.compare_digest(show.analytics_username.encode(), username.strip().encode())
        if not (valid_password and valid_user):
            return self._stats_render('gl_project_showcase.analytics_login', {'show': show, 'error': 'Benutzername oder Passwort ist nicht korrekt.'}, 403)
        request.session['gl_analytics_login_%s' % show.id] = {'version': show.analytics_access_version, 'until': time.time()+28800}
        return request.redirect('/showcase/%s/statistics' % show.id, code=303)

    @http.route('/showcase/<int:showcase_id>/statistics/logout', type='http', auth='public', website=True, methods=['POST'], csrf=True, sitemap=False)
    def analytics_logout(self, showcase_id, **kw):
        request.session.pop('gl_analytics_login_%s' % showcase_id, None)
        return request.redirect('/showcase/%s/statistics' % showcase_id, code=303)

    @http.route('/showcase/<int:showcase_id>/statistics', type='http', auth='public', website=True, methods=['GET'], sitemap=False)
    def analytics_statistics(self, showcase_id, days='30', **kw):
        show = self._stats_show(showcase_id)
        if not show:
            return request.not_found()
        if not self._stats_authorized(show):
            return self._stats_render('gl_project_showcase.analytics_login', {'show': show, 'error': False})
        days = int(days) if days in ('7','30','90','180') else 30
        cutoff = fields.Datetime.now() - timedelta(days=days)
        cr = request.env.cr
        cr.execute('''SELECT kind, COUNT(*) AS count, COALESCE(SUM(seconds),0) AS seconds
            FROM gl_showcase_analytics_event WHERE showcase_id=%s AND occurred_at >= %s GROUP BY kind''', (show.id,cutoff))
        totals = {r['kind']:r for r in cr.dictfetchall()}
        for kind in ('visit','video','preview','download'):
            totals.setdefault(kind, {'count':0,'seconds':0})
        cr.execute('''SELECT kind,media_id,MAX(media_name) AS media_name,COUNT(*) AS count, SUM(seconds) AS seconds
            FROM gl_showcase_analytics_event WHERE showcase_id=%s AND occurred_at >= %s AND kind != 'visit'
            GROUP BY kind,media_id ORDER BY kind,count DESC,media_id''', (show.id,cutoff))
        media = cr.dictfetchall()
        seen = {(row['kind'],row['media_id']) for row in media}
        for video in show.video_ids:
            if ('video',video.id) not in seen:
                media.append({'kind':'video','media_id':video.id,'media_name':video.name,'count':0,'seconds':0})
        for doc in show.document_ids:
            for kind, allowed in [('preview',doc.has_preview),('download',doc.allow_download)]:
                if allowed and (kind,doc.id) not in seen:
                    media.append({'kind':kind,'media_id':doc.id,'media_name':doc.name,'count':0,'seconds':0})
        media.sort(key=lambda row:(row['kind'], -row['count'], row['media_name'] or ''))
        cr.execute('''SELECT COALESCE(city,'') AS city, COALESCE(country,'') AS country,
            BOOL_OR(geo_has_coordinates) AS mapped, AVG(latitude) FILTER (WHERE geo_has_coordinates) AS lat,
            AVG(longitude) FILTER (WHERE geo_has_coordinates) AS lon,
            COUNT(*) FILTER (WHERE kind='visit') AS visits, COALESCE(SUM(seconds) FILTER (WHERE kind='visit'),0) AS visit_seconds,
            COUNT(*) FILTER (WHERE kind='video') AS videos, COALESCE(SUM(seconds) FILTER (WHERE kind='video'),0) AS video_seconds,
            COUNT(*) FILTER (WHERE kind='preview') AS previews, COUNT(*) FILTER (WHERE kind='download') AS downloads, COUNT(*) AS total
            FROM gl_showcase_analytics_event WHERE showcase_id=%s AND occurred_at >= %s GROUP BY city,country ORDER BY total DESC,city''', (show.id,cutoff))
        locations = cr.dictfetchall()
        for row in locations:
            row['label'] = ', '.join(filter(None,(row['city'],row['country']))) or 'Unbekannt'
            if row['mapped'] and row['lat'] is not None and row['lon'] is not None:
                row['x'] = round((float(row['lon'])+180)/360*1000,2)
                row['y'] = round((90-float(row['lat']))/180*500,2)
                row['radius'] = min(19, 3 + row['total']**0.35)
            else:
                row['mapped'] = False
        cr.execute('''SELECT kind,media_id,MAX(media_name) AS media_name, COALESCE(city,'') AS city, COALESCE(country,'') AS country,
            COUNT(*) AS count, SUM(seconds) AS seconds FROM gl_showcase_analytics_event
            WHERE showcase_id=%s AND occurred_at >= %s AND kind != 'visit' GROUP BY kind,media_id,city,country
            ORDER BY count DESC,kind,media_id LIMIT 2001''', (show.id,cutoff))
        details = cr.dictfetchall()
        return self._stats_render('gl_project_showcase.analytics_dashboard', {
            'show':show,'days':days,'totals':totals,'media':media,'locations':locations,
            'details':details[:2000],'truncated':len(details)>2000,'duration':duration,
            'has_map':any(row['mapped'] for row in locations),
            'kind_labels':{'video':'Video','preview':'Dateiansicht','download':'Download'},
        })
