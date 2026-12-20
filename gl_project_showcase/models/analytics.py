"""Project-scoped, opt-in analytics. No raw visitor IP or Odoo user ID is stored."""
import uuid
from datetime import timedelta

from werkzeug.security import generate_password_hash

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ShowcaseAnalyticsConfig(models.Model):
    _inherit = 'gl.project.showcase'

    gl_text_analytics_title = fields.Char(string='Überschrift', help="Leer lassen = globaler Standard.")
    gl_text_analytics_body = fields.Text(string='Datenschutztext', help="Leer lassen = globaler Standard.")
    gl_text_analytics_privacy_link = fields.Char(string='Link zur Datenschutzerklärung', help="Leer lassen = globaler Standard.")
    gl_text_analytics_accept = fields.Char(string='Button: Zustimmung', help="Leer lassen = globaler Standard.")
    gl_text_analytics_decline = fields.Char(string='Button: Ablehnung / Widerruf', help="Leer lassen = globaler Standard.")
    gl_text_analytics_settings = fields.Char(string='Button: Einstellungen', help="Leer lassen = globaler Standard.")

    analytics_enabled = fields.Boolean(string='Nutzungsstatistik aktivieren', default=False, copy=False)
    analytics_username = fields.Char(string='Statistik-Benutzername', copy=False)
    analytics_password_hash = fields.Char(copy=False, groups='base.group_user')
    analytics_access_version = fields.Char(default=lambda self: uuid.uuid4().hex, copy=False, groups='base.group_user')
    analytics_password_set = fields.Boolean(compute='_compute_analytics_password_set')
    analytics_url = fields.Char(string='Statistik-URL', compute='_compute_analytics_url')

    def _compute_analytics_password_set(self):
        for show in self:
            show.analytics_password_set = bool(show.analytics_password_hash)

    @api.depends('page_url')
    def _compute_analytics_url(self):
        for show in self:
            show.analytics_url = show.page_url + '/statistics' if show.page_url else False

    def write(self, vals):
        if 'analytics_username' in vals or 'analytics_password_hash' in vals:
            vals = dict(vals, analytics_access_version=uuid.uuid4().hex)
        return super().write(vals)

    def action_analytics_credentials(self):
        self.ensure_one()
        self.check_access('write')
        return {'type': 'ir.actions.act_window', 'name': _('Statistik-Zugang festlegen'),
                'res_model': 'gl.showcase.analytics.credentials', 'view_mode': 'form',
                'target': 'new', 'context': {'default_showcase_id': self.id,
                                             'default_username': self.analytics_username or ''}}

    def _set_analytics_credentials(self, username, password):
        self.ensure_one()
        username = (username or '').strip()
        if not username or len(username) > 128:
            raise ValidationError(_('Bitte einen Benutzernamen mit maximal 128 Zeichen eingeben.'))
        if not password or not 12 <= len(password) <= 256:
            raise ValidationError(_('Das Passwort muss 12 bis 256 Zeichen haben.'))
        self.write({'analytics_username': username, 'analytics_password_hash': generate_password_hash(password)})


class AnalyticsCredentials(models.TransientModel):
    _name = 'gl.showcase.analytics.credentials'
    _description = 'Showcase Statistik-Zugang'

    showcase_id = fields.Many2one('gl.project.showcase', required=True, readonly=True)
    username = fields.Char(required=True, string='Benutzername')
    password = fields.Char(required=True, string='Passwort')
    confirmation = fields.Char(required=True, string='Passwort wiederholen')

    def action_save(self):
        self.ensure_one()
        self.showcase_id.check_access('write')
        if self.password != self.confirmation:
            raise ValidationError(_('Die Passwörter stimmen nicht überein.'))
        self.showcase_id._set_analytics_credentials(self.username, self.password)
        self.unlink()
        return {'type': 'ir.actions.act_window_close'}


class AnalyticsEvent(models.Model):
    _name = 'gl.showcase.analytics.event'
    _description = 'Showcase Nutzungsstatistik'
    _log_access = False
    _order = 'occurred_at desc'

    showcase_id = fields.Many2one('gl.project.showcase', required=True, ondelete='cascade', index=True)
    event_key = fields.Char(required=True)
    kind = fields.Selection([('visit','Seitenbesuch'), ('video','Video'), ('preview','Dateiansicht'), ('download','Download')], required=True)
    media_id = fields.Integer(required=True, default=0)
    media_name = fields.Char()
    seconds = fields.Integer(required=True, default=0)
    occurred_at = fields.Datetime(required=True, index=True)
    city = fields.Char()
    country = fields.Char()
    country_code = fields.Char()
    geo_has_coordinates = fields.Boolean()
    latitude = fields.Float(digits=(8, 1))
    longitude = fields.Float(digits=(8, 1))
    _event_unique = models.Constraint('UNIQUE(showcase_id, event_key)', 'Statistikereignis bereits vorhanden.')

    @api.model
    def _record(self, show, key, kind, media_id, name, seconds, geo):
        # Atomic cumulative upsert: duplicated or out-of-order heartbeats cannot inflate duration.
        self.env.cr.execute('''INSERT INTO gl_showcase_analytics_event
            (showcase_id,event_key,kind,media_id,media_name,seconds,occurred_at,city,country,country_code,geo_has_coordinates,latitude,longitude)
            VALUES (%s,%s,%s,%s,%s,%s,now() AT TIME ZONE 'UTC',%s,%s,%s,%s,%s,%s)
            ON CONFLICT (showcase_id,event_key) DO UPDATE SET seconds = GREATEST(gl_showcase_analytics_event.seconds,EXCLUDED.seconds)
            WHERE gl_showcase_analytics_event.kind = EXCLUDED.kind AND gl_showcase_analytics_event.media_id = EXCLUDED.media_id
            ''', (show.id,key,kind,media_id,name,seconds,geo['city'],geo['country'],geo['country_code'],
                  geo['geo_has_coordinates'],geo['latitude'],geo['longitude']))

    @api.autovacuum
    def _gc_analytics_events(self):
        cutoff = fields.Datetime.now() - timedelta(days=180)
        self.sudo().search([('occurred_at','<',cutoff)], limit=50000).unlink()


class AnalyticsThrottle(models.Model):
    _name = 'gl.showcase.analytics.throttle'
    _description = 'Showcase Statistik Login-Schutz'
    _log_access = False
    key = fields.Char(required=True)
    bucket = fields.Integer(required=True, index=True)
    attempts = fields.Integer(required=True)
    _key_bucket_unique = models.Constraint('UNIQUE(key,bucket)', 'Rate-limit bucket already exists.')

    @api.model
    def _increment(self, key, bucket):
        self.env.cr.execute('''INSERT INTO gl_showcase_analytics_throttle (key,bucket,attempts) VALUES (%s,%s,1)
            ON CONFLICT (key,bucket) DO UPDATE SET attempts = gl_showcase_analytics_throttle.attempts + 1 RETURNING attempts''', (key,bucket))
        return self.env.cr.fetchone()[0]

    @api.autovacuum
    def _gc_analytics_throttle(self):
        import time
        self.sudo().search([('bucket','<',int(time.time()//900)-1)], limit=50000).unlink()


GEOIP_ATTACHMENT_PARAM = 'gl_project_showcase.analytics_geoip_attachment_id'


class AnalyticsGeoIPSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    def action_gl_analytics_geoip(self):
        from odoo.exceptions import AccessError
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Nur Administratoren dürfen die GeoIP-Datenbank verwalten.'))
        return {'type':'ir.actions.act_window','name':_('Showcase GeoIP-Stadtdatenbank'),
                'res_model':'gl.showcase.analytics.geoip','view_mode':'form','target':'new'}


class AnalyticsGeoIPUpload(models.TransientModel):
    _name = 'gl.showcase.analytics.geoip'
    _description = 'Showcase GeoIP-Stadtdatenbank'

    database_file = fields.Binary(string='City-MMDB-Datei', attachment=False)
    filename = fields.Char()

    def _check_admin(self):
        from odoo.exceptions import AccessError
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Nur Administratoren dürfen die GeoIP-Datenbank verwalten.'))

    def action_save(self):
        import base64
        import io
        self._check_admin()
        try:
            import maxminddb
            payload = base64.b64decode(self.with_context(bin_size=False).database_file or b'', validate=True)
            if not payload or len(payload) > 160*1024*1024:
                raise ValueError('Dateigröße')
            with maxminddb.open_database(io.BytesIO(payload), mode=maxminddb.MODE_FD) as reader:
                if 'city' not in reader.metadata().database_type.lower():
                    raise ValueError('Keine City-Datenbank')
        except Exception as exc:
            raise ValidationError(_('Bitte eine entpackte, gültige City-MMDB-Datei (max. 160 MB) hochladen. Der Python-Reader maxminddb muss verfügbar sein.')) from exc
        params = self.env['ir.config_parameter'].sudo()
        old = params.get_param(GEOIP_ATTACHMENT_PARAM)
        params.set_param(GEOIP_ATTACHMENT_PARAM, '0')
        owner = params.search([('key','=',GEOIP_ATTACHMENT_PARAM)],limit=1)
        attachment = self.env['ir.attachment'].sudo().create({'name':'Showcase GeoIP City.mmdb','type':'binary',
            'raw':payload,'res_model':'ir.config_parameter','res_id':owner.id,'public':False,'mimetype':'application/octet-stream'})
        params.set_param(GEOIP_ATTACHMENT_PARAM,str(attachment.id))
        self._delete_old_geoip(old)
        self.unlink()
        return {'type':'ir.actions.act_window_close'}

    def _delete_old_geoip(self, value):
        if value and str(value).isdigit():
            old = self.env['ir.attachment'].sudo().browse(int(value)).exists()
            if old and old.name == 'Showcase GeoIP City.mmdb' and old.res_model == 'ir.config_parameter':
                old.unlink()

    def action_remove(self):
        self._check_admin()
        params = self.env['ir.config_parameter'].sudo()
        old = params.get_param(GEOIP_ATTACHMENT_PARAM)
        params.set_param(GEOIP_ATTACHMENT_PARAM,'0')
        self._delete_old_geoip(old)
        self.unlink()
        return {'type':'ir.actions.act_window_close'}
