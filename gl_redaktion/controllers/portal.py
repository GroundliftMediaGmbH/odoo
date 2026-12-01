import base64
import hmac
import re
import time
from datetime import date
from urllib.parse import urlencode

from ..credentials import password_digest, verify_digest

from odoo import http
from odoo.http import request, content_disposition
from ..models.editorial import EDIT_FIELDS, SECTIONS, MAX_FILE

ROOT = '/redaktion'
SESSION_KEY = 'gl_redaktion_identity'
SESSION_TTL = 12 * 60 * 60
MAX_BATCH = 75 * 1024 * 1024
# A missing account still incurs one password verification.
DUMMY_HASH = password_digest('not-a-real-editor-account')
ROUTE = dict(type='http', auth='public', website=False, sitemap=False, csrf=True)
MESSAGES = {
    'saved': 'Die Folge wurde gespeichert.', 'created': 'Die Folge wurde angelegt. Dateien können jetzt ergänzt werden.',
    'archived': 'Die Folge wurde archiviert.', 'restored': 'Die Folge wurde aus dem Archiv geholt.',
    'deleted': 'Die Folge wurde gelöscht.', 'uploaded': 'Die Dateien wurden gespeichert.',
    'replaced': 'Die Datei wurde ersetzt.', 'removed': 'Die Datei wurde gelöscht.',
    'file_error': 'Bitte gültige Dateien auswählen: maximal 25 MiB pro Datei, 75 MiB und 20 Dateien pro Upload.',
}


def secure(response):
    response.headers['X-Robots-Tag'] = 'noindex, nofollow, noarchive, nosnippet'
    response.headers['Cache-Control'] = 'private, no-store, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    return response


def render(template, status=200, **values):
    return secure(request.render('gl_redaktion.' + template, values, status=status))


def redirect(path, **params):
    return secure(request.redirect(path + ('?' + urlencode(params) if params else ''), code=303))


def site_url(site):
    return ROOT + '/' + site.slug


def episode_url(site, episode):
    return site_url(site) + '/folge/' + str(episode.id)


def safe_next(value):
    return value if isinstance(value, str) and re.fullmatch(r'/redaktion/[a-z0-9-]{16,80}', value) else ROOT


class RedaktionPortal(http.Controller):
    def _identity(self):
        if request.session.uid and request.env.user.has_group('base.group_user'):
            return {'name': request.env.user.name, 'internal': True,
                    'edit': request.env.user.has_group('base.group_system'), 'editor': None}
        session = request.session.get(SESSION_KEY)
        if not isinstance(session, dict):
            return None
        if session.get('db') != request.db or session.get('until', 0) <= time.time():
            request.session.pop(SESSION_KEY, None)
            return None
        editor = request.env['gl.redaction.editor'].sudo().search([
            ('id', '=', session.get('id')), ('active', '=', True)], limit=1)
        if not editor or not hmac.compare_digest(editor.session_version or '', session.get('version') or ''):
            request.session.pop(SESSION_KEY, None)
            return None
        return {'name': editor.name, 'internal': False, 'edit': True, 'editor': editor}

    def _login_redirect(self, target=ROOT):
        return redirect(ROOT + '/login', next=safe_next(target))

    def _error(self, status=404):
        return render('error_page', status=status, title='Kein Zugriff' if status == 403 else 'Nicht gefunden',
                      identity=self._identity(), message='Diese Seite oder Aktion ist nicht freigegeben.' if status == 403 else 'Diese Seite ist nicht verfügbar.')

    def _site(self, slug, edit=False):
        identity = self._identity()
        if not identity:
            return None, None, self._login_redirect(ROOT + '/' + slug)
        domain = [('slug', '=', slug), ('active', '=', True)]
        if not identity['internal']:
            domain.append(('editor_ids', 'in', [identity['editor'].id]))
        site = request.env['gl.redaction.site'].sudo().search(domain, limit=1)
        if not site:
            return None, None, self._error()
        if edit and not identity['edit']:
            return None, None, self._error(403)
        return identity, site, None

    def _episode(self, slug, episode_id, edit=False):
        identity, site, error = self._site(slug, edit)
        if error is not None:
            return None, None, None, error
        episode = request.env['gl.redaction.episode'].sudo().search([
            ('id', '=', episode_id), ('site_id', '=', site.id)], limit=1)
        if not episode:
            return None, None, None, self._error()
        return identity, site, episode, None

    def _file(self, slug, episode_id, file_id, edit=False):
        identity, site, episode, error = self._episode(slug, episode_id, edit)
        if error is not None:
            return None, None, None, error
        file = request.env['gl.redaction.file'].sudo().search([
            ('id', '=', file_id), ('episode_id', '=', episode.id)], limit=1)
        if not file:
            return None, None, None, self._error()
        return site, episode, file, None

    @http.route(ROOT + '/login', methods=['GET', 'POST'], **ROUTE)
    def login(self, email='', password='', next='', **kw):
        target = safe_next(next)
        if self._identity():
            return redirect(target)
        if request.httprequest.method == 'GET':
            return render('login_page', title='Anmeldung', identity=None, target=target, email='', error='')
        allowed = request.env['gl.redaction.throttle'].sudo()._allow(request.httprequest.remote_addr)
        if not allowed:
            return render('login_page', status=429, title='Anmeldung', identity=None, target=target, email='',
                          error='Zu viele Anmeldeversuche. Bitte in einigen Minuten erneut versuchen.')
        email = (email or '').strip().lower()[:254] if isinstance(email, str) else ''
        password = password if isinstance(password, str) and len(password) <= 256 else ''
        editor = request.env['gl.redaction.editor'].sudo().search([('email', '=', email), ('active', '=', True)], limit=1)
        valid = editor._verify_password(password) if editor else verify_digest(DUMMY_HASH, password)
        if not editor or not valid:
            return render('login_page', status=401, title='Anmeldung', identity=None, target=target, email=email,
                          error='E-Mail-Adresse oder Passwort ist nicht korrekt.')
        request.session[SESSION_KEY] = {'id': editor.id, 'version': editor.session_version,
                                        'db': request.db, 'until': int(time.time()) + SESSION_TTL}
        request.session.should_rotate = True
        return redirect(target)

    @http.route(ROOT + '/logout', methods=['POST'], **ROUTE)
    def logout(self, **kw):
        request.session.pop(SESSION_KEY, None)
        request.session.should_rotate = True
        return redirect(ROOT + '/login')

    @http.route([ROOT, ROOT + '/'], methods=['GET'], **ROUTE)
    def index(self, **kw):
        identity = self._identity()
        if not identity:
            return self._login_redirect()
        domain = [('active', '=', True)]
        if not identity['internal']:
            domain.append(('editor_ids', 'in', [identity['editor'].id]))
        sites = request.env['gl.redaction.site'].sudo().search(domain)
        return render('index_page', title='Homepages', identity=identity, sites=sites)

    @http.route(ROOT + '/<string:slug>', methods=['GET'], **ROUTE)
    def overview(self, slug, archiv='', q='', page='1', msg='', **kw):
        identity, site, error = self._site(slug)
        if error is not None:
            return error
        archived = archiv == '1'
        q = q.strip()[:200] if isinstance(q, str) else ''
        domain = [('site_id', '=', site.id), ('archived', '=', archived)]
        if q:
            domain += ['|', ('name', 'ilike', q), ('guest_name', 'ilike', q)]
        Episode = request.env['gl.redaction.episode'].sudo()
        total = Episode.search_count(domain)
        pages = max(1, (total + 49) // 50)
        try:
            page = min(pages, max(1, int(page)))
        except (ValueError, TypeError):
            page = 1
        episodes = Episode.search(domain, offset=(page - 1) * 50, limit=50)
        return render('overview_page', title=site.name, identity=identity, site=site, base=site_url(site),
                      episodes=episodes, archived=archived, q=q, total=total, page=page, pages=pages,
                      prev_url=site_url(site)+'?'+urlencode({'archiv': int(archived), 'q': q, 'page': page-1}),
                      next_url=site_url(site)+'?'+urlencode({'archiv': int(archived), 'q': q, 'page': page+1}),
                      message=MESSAGES.get(msg, ''))

    def _detail(self, identity, site, episode=None, values=None, error='', message='', status=200, conflict=False):
        if values is None:
            values = {key: (str(episode[key]) if episode[key] else '') for key in EDIT_FIELDS} if episode else {}
        return render('detail_page', status=status, title=episode.name if episode else 'Neue Folge', identity=identity,
                      site=site, base=site_url(site), episode=episode, values=values, sections=SECTIONS,
                      endpoint=episode_url(site, episode) if episode else site_url(site)+'/neu',
                      error=error, message=message, conflict=conflict,
                      file_groups=[('contract', 'Verträge & Unterlagen'), ('press', 'Pressefotos')])

    def _form_values(self, kw):
        form = {key: kw.get(key, '') if isinstance(kw.get(key, ''), str) else '' for key in EDIT_FIELDS}
        vals = dict(form)
        vals['name'] = vals['name'].strip()
        vals['guest_name'] = vals['guest_name'].strip()
        if not vals['name'] or len(vals['name']) > 300 or len(vals['guest_name']) > 300:
            return form, None, 'Bitte einen Folgennamen angeben (max. 300 Zeichen; Gast ebenfalls max. 300).'
        if any(len(value) > 50000 for value in vals.values()):
            return form, None, 'Ein Textfeld darf maximal 50.000 Zeichen enthalten.'
        try:
            vals['air_date'] = date.fromisoformat(vals['air_date']) if vals['air_date'] else False
        except ValueError:
            return form, None, 'Bitte ein gültiges Ausstrahlungsdatum eingeben.'
        return form, vals, ''

    @http.route(ROOT + '/<string:slug>/neu', methods=['GET', 'POST'], **ROUTE)
    def create_episode(self, slug, **kw):
        identity, site, error = self._site(slug, edit=True)
        if error is not None:
            return error
        if request.httprequest.method == 'GET':
            return self._detail(identity, site)
        form, vals, error = self._form_values(kw)
        if error:
            return self._detail(identity, site, values=form, error=error, status=400)
        episode = request.env['gl.redaction.episode'].sudo().create(dict(vals, site_id=site.id))
        return redirect(episode_url(site, episode), msg='created')

    @http.route(ROOT + '/<string:slug>/folge/<int:episode_id>', methods=['GET', 'POST'], **ROUTE)
    def detail(self, slug, episode_id, msg='', revision='', **kw):
        is_post = request.httprequest.method == 'POST'
        identity, site, episode, error = self._episode(slug, episode_id, edit=is_post)
        if error is not None:
            return error
        if not is_post:
            return self._detail(identity, site, episode, message=MESSAGES.get(msg, ''))
        form, vals, error = self._form_values(kw)
        if error:
            return self._detail(identity, site, episode, values=form, error=error, status=400)
        # Lock before comparing the revision to avoid silently overwriting another editor.
        request.env.cr.execute('SELECT revision FROM gl_redaction_episode WHERE id=%s AND site_id=%s FOR UPDATE', (episode.id, site.id))
        row = request.env.cr.fetchone()
        if not row:
            return self._error()
        if not revision or revision != row[0]:
            return self._detail(identity, site, episode, values=form, error='Die Folge wurde zwischenzeitlich geändert. Bitte kopiere deine Eingaben und lade die Folge neu.', status=409, conflict=True)
        episode.write(vals)
        return redirect(episode_url(site, episode), msg='saved')

    @http.route(ROOT + '/<string:slug>/folge/<int:episode_id>/aktion', methods=['POST'], **ROUTE)
    def episode_action(self, slug, episode_id, action='', **kw):
        identity, site, episode, error = self._episode(slug, episode_id, edit=True)
        if error is not None:
            return error
        if action == 'archive':
            episode.action_archive_episode()
            return redirect(site_url(site), msg='archived')
        if action == 'restore':
            episode.action_restore_episode()
            return redirect(site_url(site), archiv=1, msg='restored')
        if action == 'delete':
            archived = episode.archived
            episode.unlink()
            return redirect(site_url(site), archiv=int(archived), msg='deleted')
        return self._error(403)

    def _uploaded(self, single=False):
        items = [item for item in request.httprequest.files.getlist('files') if item.filename]
        if not items or len(items) > (1 if single else 20):
            return None
        result = []
        total = 0
        for item in items:
            name = re.sub(r'[\x00-\x1f\x7f]', '', item.filename.replace('\\', '/').rsplit('/', 1)[-1]).strip()[:255]
            raw = item.read(MAX_FILE + 1)
            total += len(raw)
            if not name or not raw or len(raw) > MAX_FILE or total > MAX_BATCH:
                return None
            result.append({'name': name, 'data': base64.b64encode(raw)})
        return result

    @http.route(ROOT + '/<string:slug>/folge/<int:episode_id>/upload', methods=['POST'], **ROUTE)
    def upload(self, slug, episode_id, kind='', **kw):
        identity, site, episode, error = self._episode(slug, episode_id, edit=True)
        if error is not None:
            return error
        if kind not in ('contract', 'press'):
            return self._error(403)
        items = self._uploaded()
        if items is None:
            return redirect(episode_url(site, episode), msg='file_error')
        request.env['gl.redaction.file'].sudo().create([dict(item, episode_id=episode.id, kind=kind) for item in items])
        return redirect(episode_url(site, episode), msg='uploaded')

    @http.route(ROOT + '/<string:slug>/folge/<int:episode_id>/datei/<int:file_id>', methods=['GET'], **ROUTE)
    def download(self, slug, episode_id, file_id, **kw):
        site, episode, file, error = self._file(slug, episode_id, file_id)
        if error is not None:
            return error
        raw = base64.b64decode(file.with_context(bin_size=False).data or b'')
        return secure(request.make_response(raw, headers=[('Content-Type', 'application/octet-stream'),
                                                           ('Content-Disposition', content_disposition(file.name))]))

    @http.route(ROOT + '/<string:slug>/folge/<int:episode_id>/datei/<int:file_id>/aktion', methods=['POST'], **ROUTE)
    def file_action(self, slug, episode_id, file_id, action='', **kw):
        site, episode, file, error = self._file(slug, episode_id, file_id, edit=True)
        if error is not None:
            return error
        if action == 'delete':
            file.unlink()
            return redirect(episode_url(site, episode), msg='removed')
        if action == 'replace':
            items = self._uploaded(single=True)
            if items is None:
                return redirect(episode_url(site, episode), msg='file_error')
            file.write(items[0])
            return redirect(episode_url(site, episode), msg='replaced')
        return self._error(403)
