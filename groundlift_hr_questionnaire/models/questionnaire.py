import base64
import binascii
import hashlib
import io
import json
import re
import secrets
from PIL import Image, ImageOps
from odoo import api, fields, models, _, Command
from odoo.exceptions import AccessError, UserError, ValidationError
from markupsafe import escape

MAPPINGS = [('legal_name', 'Rechtlicher Name'), ('private_email', 'Private E-Mail'), ('private_phone', 'Privates Telefon'), ('private_street', 'Straße / Hausnummer'), ('private_street2', 'Adresszusatz'), ('private_zip', 'PLZ'), ('private_city', 'Ort'), ('private_country_id', 'Wohnland (ISO-Code)'), ('country_id', 'Staatsangehörigkeit (ISO-Code)'), ('country_of_birth', 'Geburtsland (ISO-Code)'), ('place_of_birth', 'Geburtsort'), ('birthday', 'Geburtstag'), ('sex', 'Geschlecht'), ('ssnid', 'SV-Nummer'), ('gl_tax_id', 'Steuer-ID (separates Feld)'), ('gl_birth_name', 'Geburtsname'), ('iban', 'Bankkonto (IBAN)'), ('bank_name', 'Bankname (Dokumentation)'), ('gl_health_insurance', 'Krankenversicherungsstatus'), ('gl_health_name', 'Krankenkasse'), ('gl_health_type', 'Versicherungsart'), ('gl_employment_status', 'Status bei Beschäftigungsbeginn'), ('gl_other_jobs', 'Weitere Beschäftigungen'), ('gl_rv_request', 'RV-Befreiung beantragt (keine Freigabe)'), ('gl_rv_request_date', 'Datum RV-Antrag')]
TYPES = [('text','Einzeilig'),('textarea','Mehrzeilig'),('date','Datum'),('email','E-Mail'),('choice','Einzelauswahl'),('check','Bestätigung'),('note','Hinweistext')]
STATES = [('draft','Entwurf'),('open','Link aktiv'),('submitted','Abgeschickt'),('revoked','Widerrufen')]
KEY_RE = re.compile(r'^[a-z][a-z0-9_]{0,63}$')


def choices(raw):
    out = []
    for line in (raw or '').splitlines():
        if line.strip():
            value, sep, label = line.partition('|')
            out.append((value.strip(), (label if sep else value).strip()))
    return out


def active_field(spec, answers):
    return not spec.get('condition_key') or answers.get(spec['condition_key']) == spec.get('condition_value')


def check_image(data, maxbytes=2_000_000):
    if len(data) > maxbytes:
        raise ValidationError('Die Bilddatei ist zu groß.')
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ('PNG','JPEG') or im.width * im.height > 8_000_000:
                raise ValueError()
            im.verify()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ValidationError('Ungültige Bilddatei.')


def employee_photo_data(data):
    """Decode and re-encode uploads; discard EXIF and other metadata."""
    if not data or len(data) > 8_000_000:
        raise ValidationError('Das Mitarbeiterfoto fehlt oder ist größer als 8 MB.')
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ('JPEG', 'PNG', 'WEBP') or im.width * im.height > 50_000_000 or getattr(im, 'is_animated', False):
                raise ValueError()
            im = ImageOps.exif_transpose(im)
            im.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            rgba = im.convert('RGBA')
            white = Image.new('RGBA', rgba.size, 'white')
            white.alpha_composite(rgba)
            output = io.BytesIO()
            white.convert('RGB').save(output, format='JPEG', quality=88, optimize=True)
            return base64.b64encode(output.getvalue()).decode('ascii')
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError('Ungültiges Mitarbeiterfoto. Bitte JPG, PNG oder WebP verwenden (max. 50 Megapixel).')


def binary_text(value):
    return value.decode('ascii') if isinstance(value, bytes) else (value or '')


def contact_header_values(employee, new_values):
    """Fill empty work fields, or refresh values previously matching private data."""
    result = {}
    email = new_values.get('private_email')
    if email and (not employee.work_email or employee.work_email == employee.private_email):
        result['work_email'] = email
    phone = new_values.get('private_phone')
    if phone:
        def normalize(v):
            v = re.sub(r'[^0-9+]', '', v or '')
            if v.startswith('0049'): v = '+49' + v[4:]
            if v.startswith('+49'): v = '0' + v[3:]
            return v
        number = normalize(phone)
        target = 'mobile_phone' if re.match(r'^01[567]', number) else 'work_phone'
        other = 'work_phone' if target == 'mobile_phone' else 'mobile_phone'
        previous = normalize(employee.private_phone)
        if normalize(employee[other]) == number:
            return result  # Already displayed, no duplicate.
        if not employee[target] or (previous and normalize(employee[target]) == previous):
            result[target] = phone
            if previous and normalize(employee[other]) == previous:
                result[other] = False  # A previously mirrored number moved to the other field.
    return result


def signature_data(value):
    if not isinstance(value, str) or not value.startswith('data:image/png;base64,') or len(value) > 2_800_000:
        raise ValidationError('Bitte eine gültige Unterschrift zeichnen.')
    try:
        data = base64.b64decode(value.split(',', 1)[1], validate=True)
    except (ValueError, binascii.Error):
        raise ValidationError('Ungültige Unterschrift.')
    check_image(data)
    with Image.open(io.BytesIO(data)) as im:
        if im.format != 'PNG':
            raise ValidationError('Ungültiges Signaturformat.')
        rgba = im.convert('RGBA')
        # A blank or uniformly colored canvas is not a signature.
        from PIL import ImageChops
        white = Image.new('RGBA', rgba.size, 'white')
        white.alpha_composite(rgba)
        extrema = ImageChops.difference(white.convert('RGB'), Image.new('RGB', rgba.size, 'white')).getbbox()
        if not extrema or extrema[2]-extrema[0] < 8 or extrema[3]-extrema[1] < 4:
            raise ValidationError('Bitte eine sichtbare Unterschrift zeichnen.')
    return base64.b64encode(data).decode()


def valid_iban(value):
    value = re.sub(r'\s+', '', value).upper()
    if not re.fullmatch(r'[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}', value) or (value.startswith('DE') and len(value) != 22):
        return False
    digits = ''.join(str(ord(c)-55) if c.isalpha() else c for c in value[4:]+value[:4])
    return value if int(digits) % 97 == 1 else False


class QuestionnaireTemplate(models.Model):
    _name = 'gl.hr.questionnaire.template'
    _description = 'Personalfragebogen-Vorlage'
    _order = 'name'
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda s:s.env.company, help='Leer = für alle Gesellschaften')
    subtitle = fields.Char(default='Personalfragebogen')
    introduction = fields.Text()
    declaration = fields.Text(required=True, default='Ich bestätige die Richtigkeit meiner Angaben und werde Änderungen unverzüglich mitteilen.')
    line_ids = fields.One2many('gl.hr.questionnaire.field','template_id', string='Felder', copy=True)

    def _snapshot(self):
        self.ensure_one()
        specs = []
        for f in self.line_ids.sorted(lambda l:(l.page, l.sequence, l.id)):
            specs.append(dict(key=f.key, label=f.name, kind=f.kind, page=f.page, section=f.section or '', options=choices(f.options), required=f.required, default=f.default_value or '', mapping=f.mapping or '', prefill=f.prefill, condition_key=f.condition_key or '', condition_value=f.condition_value or '', help=f.help_text or '', full=f.full_width))
        if not specs or not any(f['kind'] != 'note' for f in specs):
            raise UserError('Die Vorlage benötigt mindestens ein Eingabefeld.')
        prior = {}
        for f in specs:
            if f['condition_key']:
                dep=prior.get(f['condition_key'])
                if not dep or dep['kind']=='note' or dep['condition_key'] or (dep['kind']=='choice' and f['condition_value'] not in dict(dep['options'])) or (dep['kind']=='check' and f['condition_value'] not in ('','yes')):
                    raise UserError('Bedingung muss auf eine vorheriges, unbedingtes Eingabefeld verweisen: %s' % f['label'])
            prior[f['key']]=f
        return dict(name=self.name, subtitle=self.subtitle or '', introduction=self.introduction or '', declaration=self.declaration, fields=specs)


class QuestionnaireField(models.Model):
    _name = 'gl.hr.questionnaire.field'
    _description = 'Fragebogenfeld'
    _order = 'page, sequence, id'
    template_id = fields.Many2one('gl.hr.questionnaire.template', required=True, ondelete='cascade')
    name = fields.Char(string='Beschriftung / Hinweis', required=True)
    key = fields.Char(string='Technischer Schlüssel', required=True)
    kind = fields.Selection(TYPES, default='text', required=True, string='Feldtyp')
    sequence = fields.Integer(default=10)
    page = fields.Integer(default=1, required=True, string='Druckseite')
    section = fields.Char(string='Abschnitt')
    options = fields.Text(string='Auswahlwerte', help='Eine Option pro Zeile: wert|Anzeigetext')
    required = fields.Boolean(string='Pflichtfeld')
    default_value = fields.Char(string='Vorgabewert')
    mapping = fields.Selection(MAPPINGS, string='Odoo-Zielfeld')
    prefill = fields.Boolean(string='Aus Mitarbeiterdaten vorausfüllen')
    full_width = fields.Boolean(string='Ganze Zeile')
    condition_key = fields.Char(string='Anzeigen wenn Feld')
    condition_value = fields.Char(string='Bedingungswert')
    help_text = fields.Text(string='Erläuterung')
    _unique_key = models.Constraint('UNIQUE(template_id, key)', 'Feldschlüssel müssen je Vorlage eindeutig sein.')

    @api.constrains('key','kind','options','page','mapping','default_value')
    def _validate_config(self):
        for f in self:
            if not KEY_RE.fullmatch(f.key or '') or not 1 <= f.page <= 50:
                raise ValidationError('Feldschlüssel: Kleinbuchstaben, Zahlen, Unterstriche; Druckseite 1–50.')
            opts = choices(f.options)
            if f.kind == 'choice' and (not opts or len({o[0] for o in opts}) != len(opts) or any(not o[0] or not o[1] for o in opts)):
                raise ValidationError('Auswahlfelder benötigen eindeutige, nicht leere Optionen.')
            if f.kind == 'choice' and f.default_value and f.default_value not in dict(opts):
                raise ValidationError('Vorgabewert muss ein Auswahlwert sein.')
            if f.mapping and f.kind in ('note','check'):
                raise ValidationError('Dieser Feldtyp kann nicht auf Mitarbeiterfelder abgebildet werden.')


class Employee(models.Model):
    _inherit = 'hr.employee'
    gl_questionnaire_ids = fields.One2many('gl.hr.questionnaire','employee_id', groups='hr.group_hr_manager', string='Personalfragebögen')
    gl_tax_id = fields.Char(string='Steueridentifikationsnummer', groups='hr.group_hr_manager', copy=False)
    gl_birth_name = fields.Char(string='Geburtsname', groups='hr.group_hr_manager', copy=False)
    gl_health_insurance = fields.Char(string='Krankenversicherungsstatus', groups='hr.group_hr_manager', copy=False)
    gl_health_name = fields.Char(string='Krankenkasse', groups='hr.group_hr_manager', copy=False)
    gl_health_type = fields.Char(string='Versicherungsart', groups='hr.group_hr_manager', copy=False)
    gl_employment_status = fields.Char(string='Status bei Beschäftigungsbeginn', groups='hr.group_hr_manager', copy=False)
    gl_other_jobs = fields.Char(string='Weitere Beschäftigungen', groups='hr.group_hr_manager', copy=False)
    gl_rv_request = fields.Char(string='RV-Befreiungsantrag (Angabe Mitarbeiter)', groups='hr.group_hr_manager', copy=False)
    gl_rv_request_date = fields.Date(string='Datum RV-Befreiungsantrag', groups='hr.group_hr_manager', copy=False)

    def action_gl_questionnaire_sync_contacts(self):
        self.ensure_one()
        self.check_access('write')
        if not self.env.user.has_group('hr.group_hr_manager'):
            raise AccessError('Nur Personalverantwortliche.')
        vals = contact_header_values(self, {'private_email': self.private_email, 'private_phone': self.private_phone})
        if vals:
            self.write(vals)
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_gl_questionnaire_new(self):
        self.ensure_one()
        self.check_access('write')
        if not self.env.user.has_group('hr.group_hr_manager'):
            raise AccessError('Nur Personalverantwortliche.')
        template = self.env.ref('groundlift_hr_questionnaire.template_minijob', raise_if_not_found=False)
        return {'type':'ir.actions.act_window','res_model':'gl.hr.questionnaire','view_mode':'form','target':'current','context':{'default_employee_id':self.id,'default_template_id':template.id if template and template.active else False}}


class Questionnaire(models.Model):
    _name = 'gl.hr.questionnaire'
    _description = 'Personalfragebogen'
    _order = 'id desc'
    _rec_name = 'name'
    name = fields.Char(compute='_compute_name', store=True)
    employee_id = fields.Many2one('hr.employee', required=True, ondelete='restrict', index=True)
    company_id = fields.Many2one(related='employee_id.company_id', store=True, index=True)
    template_id = fields.Many2one('gl.hr.questionnaire.template', required=True, ondelete='restrict')
    previous_id = fields.Many2one('gl.hr.questionnaire', readonly=True, copy=False, ondelete='restrict')
    state = fields.Selection(STATES, default='draft', required=True, readonly=True, copy=False)
    recipient = fields.Char(string='Empfänger-E-Mail', copy=False)
    token = fields.Char(copy=False, readonly=True, index=True, groups='hr.group_hr_manager')
    password = fields.Char(string='Zugangspasswort', copy=False, readonly=True, groups='hr.group_hr_manager')
    url = fields.Char(compute='_compute_url', string='Einmallink')
    snapshot = fields.Json(copy=False, readonly=True)
    answers = fields.Json(copy=False, readonly=True)
    revision = fields.Integer(default=0, copy=False, readonly=True)
    failed_attempts = fields.Integer(copy=False, readonly=True)
    locked_until = fields.Datetime(copy=False, readonly=True)
    last_saved = fields.Datetime(copy=False, readonly=True)
    submitted_at = fields.Datetime(copy=False, readonly=True)
    employee_photo = fields.Binary(string="Mitarbeiterfoto (Upload)", attachment=False, copy=False, readonly=True, groups="hr.group_hr_manager")
    signature = fields.Binary(attachment=False, copy=False, readonly=True)
    rv_signature = fields.Binary(attachment=False, copy=False, readonly=True)
    signed_upload = fields.Binary(string='Unterzeichneter Scan', attachment=False, copy=False, readonly=True)
    signed_filename = fields.Char(copy=False, readonly=True)
    sign_method = fields.Selection([('draw','Digital gezeichnet'),('upload','Unterschriebener Upload')], readonly=True, copy=False)
    digest = fields.Char(string='SHA-256 Nachweis', readonly=True, copy=False)
    employer_number = fields.Char(string='Betriebsnummer')
    employer_received = fields.Date(string='Antrag eingegangen am')
    employer_effective = fields.Date(string='Befreiung wirksam ab')
    employer_note = fields.Text(string='Arbeitgebervermerk')
    transfer_log = fields.Text(string='Datenübernahme', readonly=True, copy=False)
    summary_html = fields.Html(compute='_compute_summary', sanitize=True)
    _unique_token = models.Constraint('UNIQUE(token)', 'Zugangsschlüssel muss eindeutig sein.')

    @api.depends('employee_id.name','template_id.name')
    def _compute_name(self):
        for r in self:
            r.name = '%s – %s' % (r.employee_id.name or '', r.template_id.name or '')

    @api.depends('token','state')
    def _compute_url(self):
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url','').rstrip('/')
        for r in self:
            r.url = base+'/personalfragebogen/'+r.token if r.token and r.state=='open' else False

    @api.depends('snapshot','answers')
    def _compute_summary(self):
        for r in self:
            a = r.answers or {}
            lines = []
            for f in (r.snapshot or {}).get('fields',[]):
                if f['kind']=='note' or not active_field(f,a): continue
                v = a.get(f['key'],'')
                if f['kind']=='choice': v = dict(f['options']).get(v,v)
                if f['kind']=='check': v = 'Ja' if v=='yes' else 'Nein'
                lines.append('<tr><td>%s</td><td>%s</td></tr>' % (escape(f['label']),escape(v)))
            r.summary_html = '<table class="table table-sm">'+''.join(lines)+'</table>'

    def _manager(self):
        self.check_access('write')
        if not self.env.user.has_group('hr.group_hr_manager'):
            raise AccessError('Nur Personalverantwortliche.')

    @api.model_create_multi
    def create(self, vals_list):
        allowed = {'employee_id','template_id','recipient','employer_number','employer_received','employer_effective','employer_note'}
        if not self.env.su and any(set(v)-allowed for v in vals_list):
            raise AccessError('Geschützte Fragebogendaten.')
        model = self
        if not self.env.su:
            model = self.with_context({k:v for k,v in self.env.context.items() if not k.startswith('default_') or k[8:] in allowed})
        recs = super(Questionnaire, model).create(vals_list)
        for r in recs:
            r._check_company_template()
        return recs

    def write(self, vals):
        if not self.env.su:
            if set(vals)-{'employee_id','template_id','recipient','employer_number','employer_received','employer_effective','employer_note'}:
                raise AccessError('Geschützte Fragebogendaten.')
            if set(vals)&{'employee_id','template_id'} and any(r.state!='draft' for r in self):
                raise UserError('Aktive oder abgeschlossene Fragebögen können nicht umgehängt werden.')
        result = super().write(vals)
        if set(vals)&{'employee_id','template_id'}:
            for r in self: r._check_company_template()
        return result

    def unlink(self):
        if any(r.state!='draft' for r in self):
            raise UserError('Nur nicht versandte Entwürfe können gelöscht werden.')
        return super().unlink()

    def _check_company_template(self):
        if not self.env.su:
            self.employee_id.check_access('write')
            self.template_id.check_access('read')
        if self.template_id.company_id and self.template_id.company_id != self.employee_id.company_id:
            raise ValidationError('Die Vorlage gehört zu einer anderen Gesellschaft.')

    def _lock(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM gl_hr_questionnaire WHERE id=%s FOR UPDATE', [self.id])
        self.invalidate_recordset()

    def _prefill(self, spec):
        e = self.employee_id
        key = spec['mapping']
        if key == 'iban': return e.bank_account_ids[:1].acc_number or ''
        if key == 'bank_name': return e.bank_account_ids[:1].bank_id.name or ''
        if key == 'legal_name': return e.legal_name or e.name or ''
        if key and key in e._fields:
            val = e[key]
            if key in ('private_country_id','country_id','country_of_birth'): return val.code or ''
            if spec['kind']=='choice' and val not in dict(spec['options']):
                val=next((k for k,label in spec['options'] if label==val),'')
            return str(val) if val else ''
        return ''

    def _new_credentials(self):
        return dict(token=secrets.token_urlsafe(32), password=secrets.token_urlsafe(15), failed_attempts=0, locked_until=False)

    def action_issue(self):
        self.ensure_one(); self._manager(); self._lock()
        if self.state!='draft': raise UserError('Nur Entwürfe können aktiviert werden.')
        self._check_company_template()
        snap = self.template_id._snapshot()
        snap['employee_name'] = self.employee_id.name
        snap['company_name'] = self.company_id.name
        answers = {}
        for f in snap['fields']:
            if f['kind']=='note': continue
            val = self._prefill(f) if f['prefill'] else ''
            answers[f['key']] = val or f['default']
        self.sudo().write(dict(state='open', snapshot=snap, answers=answers, revision=0, **self._new_credentials()))
        return True

    def action_rotate(self):
        self.ensure_one(); self._manager(); self._lock()
        if self.state!='open': raise UserError('Nur offene Zugänge können erneuert werden.')
        self.sudo().write(self._new_credentials())
        return True

    def action_revoke(self):
        self.ensure_one(); self._manager(); self._lock()
        if self.state!='open': raise UserError('Nur offene Zugänge können widerrufen werden.')
        self.sudo().write(dict(state='revoked', token=False, password=False))
        return True

    def action_correction(self):
        self.ensure_one(); self._manager(); self._lock()
        if self.state not in ('submitted','revoked'): raise UserError('Nur abgeschlossene oder widerrufene Fragebögen.')
        if self.search_count([('previous_id','=',self.id),('state','in',['draft','open','submitted'])]):
            raise UserError('Eine Korrekturversion existiert bereits. Bitte diese verwenden.')
        new = self.sudo().create(dict(employee_id=self.employee_id.id, template_id=self.template_id.id, recipient=self.recipient, previous_id=self.id, snapshot=self.snapshot, answers=self.answers, employee_photo=self.employee_photo, state='open', **self._new_credentials()))
        return {'type':'ir.actions.act_window','res_model':self._name,'res_id':new.id,'view_mode':'form','target':'current'}

    def action_send_link(self):
        self.ensure_one(); self._manager(); self._lock()
        if self.state!='open': raise UserError('Kein aktiver Link.')
        email = (self.recipient or '').strip()
        if not re.fullmatch(r'[^\s<>@,;]+@[^\s<>@,;]+\.[^\s<>@,;]+', email):
            raise UserError('Bitte eine gültige einzelne Empfängeradresse eingeben.')
        if not self.url.startswith('https://'):
            raise UserError('Die öffentliche Basis-URL muss HTTPS verwenden.')
        body = '<p>Hallo %s,</p><p>bitte füllen Sie Ihren Personalfragebogen aus:</p><p><a href="%s">Personalfragebogen öffnen</a></p><p>Das Passwort erhalten Sie separat. Bitte leiten Sie den Link nicht weiter.</p>' % (escape(self.employee_id.name), escape(self.url))
        self.env['mail.mail'].sudo().create({'subject':'Ihr Personalfragebogen','body_html':body,'email_to':email,'auto_delete':True}).send()
        return {'type':'ir.actions.client','tag':'display_notification','params':{'title':'Linkversand ausgelöst','message':'Passwort bitte separat übermitteln.','type':'success','sticky':False}}

    def action_preview(self):
        self.ensure_one(); self._manager()
        if not self.snapshot: raise UserError('Bitte zuerst aktivieren.')
        return {'type':'ir.actions.act_url','url':'/personalfragebogen/intern/%s'%self.id,'target':'new'}

    def _clean_answers(self, incoming, final=False):
        if not isinstance(incoming,dict): raise ValidationError('Ungültige Formulardaten.')
        specs = {f['key']:f for f in self.snapshot['fields'] if f['kind']!='note'}
        if set(incoming)-set(specs): raise ValidationError('Unbekanntes Feld.')
        out = {}
        for key,f in specs.items():
            val = incoming.get(key,'')
            if not isinstance(val,str) or len(val)>8000: raise ValidationError('Ungültiger Wert: '+f['label'])
            val = val.strip()
            if f['kind']=='choice' and val and val not in dict(f['options']): raise ValidationError('Ungültige Auswahl: '+f['label'])
            if f['kind']=='check' and val not in ('','yes'): raise ValidationError('Ungültige Bestätigung.')
            out[key]=val
        for key,f in specs.items():
            if not active_field(f,out): continue
            val=out[key]
            if final and f['required'] and not val: raise ValidationError('Bitte ausfüllen: '+f['label'])
            if not final or not val: continue
            if f['kind']=='date' or f['mapping'] in ('birthday','gl_rv_request_date'):
                try: fields.Date.to_date(val)
                except (ValueError,TypeError): raise ValidationError('Ungültiges Datum: '+f['label'])
            if f['kind']=='email' or f['mapping']=='private_email':
                if not re.fullmatch(r'[^\s<>@,;]+@[^\s<>@,;]+\.[^\s<>@,;]+',val): raise ValidationError('Ungültige E-Mail-Adresse.')
            if f['mapping']=='iban' and not valid_iban(val): raise ValidationError('Bitte die IBAN prüfen (Prüfziffer).')
            if f['mapping']=='gl_tax_id' and not re.fullmatch(r'\d{11}',re.sub(r'\s+','',val)): raise ValidationError('Die Steuer-ID muss aus 11 Ziffern bestehen.')
        if final:
            for key,f in specs.items():
                if not active_field(f,out): out[key]=''
        return out

    def _apply_answers(self, answers):
        e = self.employee_id.with_company(self.company_id).with_context(tracking_disable=True)
        vals, notes, special = {}, [], {}
        for f in self.snapshot['fields']:
            k=f['mapping']; v=answers.get(f['key'],'')
            if not k or not v or not active_field(f,answers): continue
            if k not in dict(MAPPINGS): continue
            if k in ('iban','bank_name'): special[k]=v; continue
            if k in ('private_country_id','country_id','country_of_birth'):
                country=self.env['res.country'].search([('code','=',v.upper())],limit=1)
                if not country: notes.append(f['label']+': Land nicht automatisch zugeordnet.'); continue
                v=country.id
            if k=='sex' and v not in ('male','female','other'): notes.append('Geschlecht bitte prüfen.'); continue
            if k in ('birthday','gl_rv_request_date'): v=fields.Date.to_date(v)
            if k.startswith('gl_') and f['kind']=='choice': v=dict(f['options']).get(v,v)
            if k=='gl_tax_id': v=re.sub(r'\s+','',v)
            vals[k]=v
        if 'gl_rv_request' in vals and answers.get('rv_request') != 'yes' and 'rv_request' in answers:
            vals['gl_rv_request_date']=False
        if 'gl_health_insurance' in vals and answers.get('health_insurance') == 'no':
            vals.update(gl_health_name=False, gl_health_type=False)
        header = contact_header_values(e, vals)
        vals.update(header)
        if vals:
            e.write(vals)
            notes.append('Übertragen: '+', '.join(k for k in vals))
        if special.get('iban'):
            iban=valid_iban(special['iban'])
            if not e.work_contact_id:
                e._create_work_contacts()
            bank=e.bank_account_ids.filtered(lambda b:re.sub(r'\s+','',b.acc_number or '').upper()==iban)[:1]
            if not bank:
                # Never replace or trust an existing payment account automatically.
                if e.bank_account_ids:
                    notes.append('Abweichende IBAN: aus Sicherheitsgründen manuell prüfen und übernehmen.')
                else:
                    Bank=self.env['res.partner.bank'].with_context(tracking_disable=True)
                    bank=Bank.search([('partner_id','=',e.work_contact_id.id),('sanitized_acc_number','=',iban),'|',('company_id','=',False),('company_id','=',e.company_id.id)],limit=1)
                    if not bank:
                        bvals={'partner_id':e.work_contact_id.id,'acc_number':iban}
                        if special.get('bank_name'):
                            bank_master=self.env['res.bank'].search([('name','=ilike',special['bank_name'])],limit=2)
                            if len(bank_master)==1: bvals['bank_id']=bank_master.id
                        if 'allow_out_payment' in Bank._fields: bvals['allow_out_payment']=False
                        bank=Bank.create(bvals)
                    e.write({'bank_account_ids':[Command.link(bank.id)]})
                    notes.append('Bankkonto zugeordnet; Zahlungsfreigabe durch HR prüfen.')
            else: notes.append('IBAN entspricht vorhandenem Konto.')
        notes.append('Weitere Angaben bleiben im Personalfragebogen. Keine automatische sozialversicherungsrechtliche Einstufung.')
        return '\n'.join(notes)

    def _submit(self, answers, method, signature=False, rv_signature=False, upload=False, filename=False, photo=None):
        self.ensure_one()
        # None keeps the autosaved photo; False explicitly removes it.
        photo = self.employee_photo if photo is None else photo
        photo = binary_text(photo)
        # Snapshot and signatures are frozen in this record; corrections create a new record.
        evidence = {'snapshot':self.snapshot,'answers':answers,'method':method,'signature':signature or '', 'rv_signature':rv_signature or '', 'upload':upload or ''}
        if photo:
            evidence['employee_photo_sha256'] = hashlib.sha256(base64.b64decode(photo)).hexdigest()
        payload=json.dumps(evidence,sort_keys=True,ensure_ascii=False,separators=(',',':'))
        log=self._apply_answers(answers)
        if photo:
            self.employee_id.with_company(self.company_id).with_context(tracking_disable=True).write({'image_1920':photo})
            log += '\nMitarbeiterfoto übernommen.'
        self.write(dict(answers=answers,employee_photo=photo or False,state='submitted',token=False,password=False,signature=signature,rv_signature=rv_signature,signed_upload=upload,signed_filename=filename,sign_method=method,submitted_at=fields.Datetime.now(),last_saved=fields.Datetime.now(),revision=self.revision+1,digest=hashlib.sha256(payload.encode()).hexdigest(),transfer_log=log))
