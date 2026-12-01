import base64
import hashlib
import os
import re
import secrets
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from ..credentials import password_digest, verify_digest

from odoo import api, fields, models
from odoo.exceptions import ValidationError, AccessError

MAX_FILE = 25 * 1024 * 1024

# Shared field schema for the backend and the private portal.
SECTIONS = (
    ('Folge & Gast', (
        ('name', 'Name der Folge', 'text'), ('recording_date', 'Aufzeichnungsdatum', 'date'),
        ('guest_name', 'Gastname', 'text'),
        ('air_date', 'Geplantes Ausstrahlungsdatum', 'date'),
    )),
    ('Kontakt', (
        ('personal_contact', 'Persönliche Kontaktdaten (Name, E-Mail, Telefon, Adresse)', 'area'),
        ('agency_contact', 'Agentur / Management (Name, E-Mail, Telefon, Adresse)', 'area'),
    )),
    ('Reise, Hotel & Bewirtung', (
        ('hotel_name', 'Hotel / Unterbringung', 'text'),
        ('hotel_address', 'Hotel – Kontaktadresse', 'area'),
        ('hotel_phone', 'Hotel – Telefonnummer', 'text'),
        ('travel_party', 'Travelparty / Begleitpersonen (Namen für Bewirtungsbeleg)', 'area'),
        ('intolerances', 'Unverträglichkeiten / Ernährungsanforderungen', 'area'),
    )),
    ('Redaktion & Moderation', (
        ('topics_liked', 'Spricht gerne über', 'area'),
        ('topics_avoid', 'Dieses Themengebiet meiden', 'area'),
        ('special_idea', 'Idee für ein Special in der Folge', 'area'),
        ('moderator_summary', 'Zusammenfassung für Moderator', 'area'),
        ('notes', 'Weitere Notizen', 'area'),
    )),
)
EDIT_FIELDS = tuple(field for _, entries in SECTIONS for field, _, _ in entries)


class EditorialSite(models.Model):
    _name = 'gl.redaction.site'
    _description = 'Redaktionshomepage'
    _order = 'name, id'

    name = fields.Char('Name der Homepage', required=True)
    slug = fields.Char('URL-Schlüssel', required=True, copy=False, readonly=True,
                       default=lambda self: secrets.token_hex(16), index=True)
    active = fields.Boolean('Aktiv', default=True)
    editor_ids = fields.Many2many('gl.redaction.editor', 'gl_redaction_site_editor_rel',
                                 'site_id', 'editor_id', string='Freigegebene Redakteure')
    episode_ids = fields.One2many('gl.redaction.episode', 'site_id', string='Folgen')
    portal_url = fields.Char('Portal-Link', compute='_compute_portal_url')
    _slug_unique = models.Constraint('UNIQUE(slug)', 'Der URL-Schlüssel muss eindeutig sein.')

    @api.depends('slug')
    def _compute_portal_url(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        for rec in self:
            rec.portal_url = base_url + '/redaktion/' + quote(rec.slug or '', safe='') if rec.slug else False

    @api.constrains('slug')
    def _check_slug(self):
        for rec in self:
            if not re.fullmatch(r'[a-z0-9-]{16,80}', rec.slug or ''):
                raise ValidationError('Ungültiger URL-Schlüssel.')

    def action_open_portal(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': '/redaktion/' + self.slug, 'target': 'new'}


class EditorialEditor(models.Model):
    _name = 'gl.redaction.editor'
    _description = 'Externer Redakteur (kein Odoo-Benutzer)'
    _order = 'name, id'

    name = fields.Char('Name', required=True)
    email = fields.Char('E-Mail / Login', required=True, index=True)
    active = fields.Boolean('Aktiv', default=True)
    site_ids = fields.Many2many('gl.redaction.site', 'gl_redaction_site_editor_rel',
                               'editor_id', 'site_id', string='Freigegebene Homepages')
    password = fields.Char('Passwort (einsehbar)', compute='_compute_password', inverse='_inverse_password',
                           compute_sudo=False, copy=False, groups='base.group_system')
    password_cipher = fields.Char(copy=False, groups='base.group_system')
    password_hash = fields.Char(copy=False, groups='base.group_system')
    session_version = fields.Char(copy=False, default=lambda self: secrets.token_hex(32), groups='base.group_system')
    _email_unique = models.Constraint('UNIQUE(email)', 'Diese E-Mail-Adresse ist bereits vergeben.')

    @api.model
    def _cipher(self, create=False):
        # Optional external key; otherwise the database key is backed up with Odoo.
        key = os.environ.get('GL_REDAKTION_FERNET_KEY')
        if not key:
            config = self.env['ir.config_parameter'].sudo()
            key = config.get_param('gl_redaktion.fernet_key')
            if not key and create:
                self.env.cr.execute('SELECT pg_advisory_xact_lock(%s)', [734192813])
                key = config.get_param('gl_redaktion.fernet_key')
                if not key:
                    key = Fernet.generate_key().decode('ascii')
                    config.set_param('gl_redaktion.fernet_key', key)
        if not key:
            raise ValidationError('Der Redaktions-Schlüssel fehlt. Bitte aus dem Backup wiederherstellen.')
        try:
            return Fernet(key.encode('ascii'))
        except (ValueError, UnicodeError) as exc:
            raise ValidationError('Der Redaktions-Schlüssel ist ungültig.') from exc

    @api.depends('password_cipher')
    def _compute_password(self):
        for rec in self:
            if not rec.password_cipher:
                rec.password = False
            else:
                try:
                    rec.password = rec._cipher().decrypt(rec.password_cipher.encode('ascii')).decode('utf-8')
                except (InvalidToken, UnicodeError) as exc:
                    raise ValidationError('Passwort kann nicht entschlüsselt werden. Schlüssel prüfen.') from exc

    def _inverse_password(self):
        # Handles assignments outside the standard create/write overrides as well.
        for rec in self:
            rec.write({'password': rec.password})

    @api.model
    def _password_values(self, password):
        if not isinstance(password, str) or not 12 <= len(password) <= 256 or not password.strip():
            raise ValidationError('Das Passwort muss 12 bis 256 Zeichen lang sein.')
        return {
            'password_cipher': self._cipher(create=True).encrypt(password.encode('utf-8')).decode('ascii'),
            'password_hash': password_digest(password),
            'session_version': secrets.token_hex(32),
        }

    @api.model
    def _normalize_email(self, value):
        value = (value or '').strip().lower()
        if len(value) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValidationError('Bitte eine gültige E-Mail-Adresse eingeben.')
        return value

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for incoming in vals_list:
            vals = dict(incoming)
            if {'password_cipher', 'password_hash', 'session_version'} & vals.keys():
                raise AccessError('Interne Passwortfelder können nicht direkt gesetzt werden.')
            vals['email'] = self._normalize_email(vals.get('email'))
            vals.update(self._password_values(vals.pop('password', None)))
            prepared.append(vals)
        return super().create(prepared)

    def write(self, incoming):
        vals = dict(incoming)
        if {'password_cipher', 'password_hash', 'session_version'} & vals.keys():
            raise AccessError('Interne Passwortfelder können nicht direkt gesetzt werden.')
        if 'email' in vals:
            vals['email'] = self._normalize_email(vals['email'])
        if 'password' in vals:
            vals.update(self._password_values(vals.pop('password')))
        elif 'email' in vals or 'active' in vals:
            vals['session_version'] = secrets.token_hex(32)
        return super().write(vals)

    def action_revoke_sessions(self):
        self.check_access('write')
        return super(EditorialEditor, self).write({'session_version': secrets.token_hex(32)})

    def _verify_password(self, password):
        self.ensure_one()
        return bool(self.password_hash and verify_digest(self.password_hash, password))


class EditorialEpisode(models.Model):
    _name = 'gl.redaction.episode'
    _description = 'Redaktionsfolge'
    _order = 'air_date asc nulls last, id desc'

    site_id = fields.Many2one('gl.redaction.site', string='Homepage', required=True, ondelete='restrict', index=True)
    name = fields.Char('Name der Folge', required=True, size=300)
    guest_name = fields.Char('Gastname', size=300)
    recording_date = fields.Date('Aufzeichnungsdatum', index=True)
    creation_key = fields.Char(copy=False, readonly=True, index=True)
    _creation_key_unique = models.Constraint('UNIQUE(creation_key)', 'Diese Folge wurde bereits angelegt.')
    air_date = fields.Date('Geplantes Ausstrahlungsdatum', index=True)
    personal_contact = fields.Text('Persönliche Kontaktdaten')
    agency_contact = fields.Text('Agentur / Management')
    hotel_name = fields.Char('Hotel / Unterbringung')
    hotel_address = fields.Text('Hotel – Kontaktadresse')
    hotel_phone = fields.Char('Hotel – Telefonnummer')
    travel_party = fields.Text('Travelparty / Begleitpersonen')
    intolerances = fields.Text('Unverträglichkeiten')
    special_idea = fields.Text('Idee für Special')
    topics_liked = fields.Text('Spricht gerne über')
    topics_avoid = fields.Text('Nicht ansprechen')
    moderator_summary = fields.Text('Zusammenfassung für Moderator')
    notes = fields.Text('Notizen')
    archived = fields.Boolean('Archiviert', default=False, index=True, copy=False)
    status = fields.Selection([('pending', 'Noch nicht definiert'), ('red', 'Rot'), ('yellow', 'Gelb'), ('green', 'Grün')],
                              string='Statusampel', default='pending', required=True, readonly=True, copy=False)
    file_ids = fields.One2many('gl.redaction.file', 'episode_id', string='Dateien', copy=False)
    revision = fields.Char(default=lambda self: secrets.token_hex(16), copy=False, readonly=True)

    def write(self, vals):
        if set(vals) & (set(EDIT_FIELDS) | {'archived', 'site_id'}):
            vals = dict(vals, revision=secrets.token_hex(16))
        return super().write(vals)

    def action_archive_episode(self):
        self.write({'archived': True})

    def action_restore_episode(self):
        self.write({'archived': False})

    def unlink(self):
        # Explicit ORM deletion also cleans the attachment-backed binary fields.
        self.check_access('unlink')
        self.mapped('file_ids').unlink()
        return super().unlink()


class EditorialFile(models.Model):
    _name = 'gl.redaction.file'
    _description = 'Vertrag oder Pressefoto'
    _order = 'create_date desc, id desc'

    episode_id = fields.Many2one('gl.redaction.episode', required=True, ondelete='cascade', index=True, string='Folge')
    kind = fields.Selection([('contract', 'Vertrag / Unterlagen'), ('press', 'Pressefotos')], required=True, index=True, string='Kategorie')
    name = fields.Char('Dateiname', required=True, size=255)
    data = fields.Binary('Datei', required=True, attachment=True)

    @api.constrains('data')
    def _check_size(self):
        for rec in self.with_context(bin_size=False):
            try:
                raw = base64.b64decode(rec.data or b'', validate=True)
            except (ValueError, TypeError) as exc:
                raise ValidationError('Ungültige Datei.') from exc
            if not raw or len(raw) > MAX_FILE:
                raise ValidationError('Dateien müssen zwischen 1 Byte und 25 MiB groß sein.')


class EditorialThrottle(models.Model):
    _name = 'gl.redaction.throttle'
    _description = 'Interne Login-Drosselung'
    _log_access = False

    bucket = fields.Char(required=True, index=True)
    time_slot = fields.Integer(required=True)
    hits = fields.Integer(required=True)
    _bucket_unique = models.Constraint('UNIQUE(bucket, time_slot)', 'Login-Fenster bereits vorhanden.')

    @api.model
    def _allow(self, remote):
        bucket = hashlib.sha256((remote or 'unknown').encode('utf-8')).hexdigest()
        time_slot = int(time.time() // 900)
        self.env.cr.execute('''INSERT INTO gl_redaction_throttle (bucket, time_slot, hits)
            VALUES (%s, %s, 1) ON CONFLICT (bucket, time_slot) DO UPDATE
            SET hits = gl_redaction_throttle.hits + 1 RETURNING hits''', (bucket, time_slot))
        return self.env.cr.fetchone()[0] <= 20

    @api.autovacuum
    def _cleanup_old_buckets(self):
        self.sudo().search([('time_slot', '<', int(time.time() // 900) - 96)]).unlink()
