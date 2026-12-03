import base64
import binascii

from odoo import api, fields, models, _
from .dguv_rules import OPTIONS, PROFILES, evaluate, profile_limit
from odoo.exceptions import ValidationError, AccessError, UserError

MODULE = 'gl_equipment_inventory'
OUTCOMES = [('ok', 'Bestanden'), ('fail', 'Nicht bestanden'), ('na', 'Nicht anwendbar'), ('pending', 'Offen')]
METRICS = [
    ('Schutzleiterwiderstand RPE', 'Ω'), ('Isolationswiderstand RISO', 'MΩ'),
    ('Schutzleiterstrom IPE', 'mA'), ('Berührungsstrom IB', 'mA'),
    ('Ableit-/Differenzstrom (falls relevant)', 'mA'), ('SELV/PELV Ausgangsspannung', 'V'),
    ('Weitere Schutzmaßnahmen / Messungen', ''),
]
FIXED_METRICS = [('Schleifenimpedanz Zs', 'Ω'), ('Netzimpedanz / Kurzschlussstrom', ''),
                 ('RCD Auslösestrom', 'mA'), ('RCD Auslösezeit', 'ms'),
                 ('Durchgängigkeit / Potentialausgleich', 'Ω'), ('Erdungswiderstand', 'Ω')]


def clean_code(value):
    if value is not None and value is not False and not isinstance(value, str):
        raise ValidationError(_('Ungültiger Code.'))
    value = (value or '').strip()
    if not value or len(value) > 512 or any(ord(c) < 32 for c in value):
        raise ValidationError(_('Bitte einen gültigen eindeutigen Code eingeben (max. 512 Zeichen).'))
    return value


class Identifier(models.Model):
    _name = 'gl.equipment.identifier'
    _description = 'Eindeutige Inventar- und Prüfkennzeichen'
    code = fields.Char(required=True, index=True)
    item_id = fields.Many2one('gl.equipment.item', required=True, ondelete='cascade')
    inspection_id = fields.Many2one('gl.equipment.inspection', ondelete='cascade')
    _unique_code = models.Constraint('UNIQUE(code)', 'Dieser Code ist bereits einem Gegenstand oder einer Prüfung zugeordnet.')


class Location(models.Model):
    _name = 'gl.equipment.location'
    _description = 'Inventarstandort'
    _check_company_auto = True
    _order = 'name, id'
    name = fields.Char(required=True, index=True)
    kind = fields.Selection([('storage', 'Lagerplatz'), ('fixed', 'Fest verbaut')], required=True, default='storage', index=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    image = fields.Image('Standortfoto', max_width=1920, max_height=1920, attachment=False)
    notes = fields.Text('Wegbeschreibung')
    active = fields.Boolean(default=True)
    item_ids = fields.One2many('gl.equipment.item', 'location_id', string='Gegenstände')

    def write(self, vals):
        if 'kind' in vals or 'company_id' in vals:
            for rec in self:
                if (vals.get('kind', rec.kind) != rec.kind or vals.get('company_id', rec.company_id.id) != rec.company_id.id) and self.env['gl.equipment.item'].sudo().with_context(active_test=False).search_count([('location_id', '=', rec.id)]):
                    raise ValidationError(_('Bei einem belegten Standort können Typ und Firma nicht geändert werden.'))
        return super().write(vals)


class Item(models.Model):
    _name = 'gl.equipment.item'
    _description = 'Inventargegenstand'
    _check_company_auto = True
    _order = 'name, id'
    name = fields.Char('Bezeichnung', required=True, index=True)
    barcode = fields.Char('QR-/Barcode', required=True, index=True, copy=False)
    dguv_barcode = fields.Char('DGUV-Gerätekennzeichen (QR-/Barcode)', index=True, copy=False,
        help='Vorhandene DGUV-Kennzeichnung des Geräts. Kein Nachweis einer abgeschlossenen Prüfung.')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    location_id = fields.Many2one('gl.equipment.location', string='Standort', check_company=True, ondelete='restrict', index=True)
    kind = fields.Selection([('storage', 'Lagerplatz'), ('fixed', 'Fest verbaut')], string='Aufbewahrung', required=True, default='storage', index=True)
    image = fields.Image('Gegenstandsfoto', max_width=1920, max_height=1920, attachment=False)
    image2 = fields.Image('Weiteres Foto', max_width=1920, max_height=1920, attachment=False)
    image3 = fields.Image('Detailfoto', max_width=1920, max_height=1920, attachment=False)
    electrical = fields.Boolean('Elektrischer Gegenstand', index=True)
    manufacturer = fields.Char('Hersteller')
    model_name = fields.Char('Typ / Modell')
    serial = fields.Char('Seriennummer')
    notes = fields.Text('Notizen')
    active = fields.Boolean(default=True)
    last_seen = fields.Datetime('Last seen / zuletzt gescannt', readonly=True, copy=False, index=True)
    inspection_ids = fields.One2many('gl.equipment.inspection', 'item_id', string='Prüfhistorie')
    latest_inspection_id = fields.Many2one('gl.equipment.inspection', compute='_compute_latest', compute_sudo=True)
    next_due = fields.Date('Nächste Prüfung', compute='_compute_latest', store=True, compute_sudo=True)
    inspection_status = fields.Selection([('none','Nicht geprüft'), ('ok','Bestanden'), ('fail','Nicht bestanden')], string='Letztes Prüfergebnis', compute='_compute_latest', store=True, compute_sudo=True)
    _unique_barcode = models.Constraint('UNIQUE(barcode)', 'Dieser Inventarcode ist bereits vergeben.')

    @api.depends('inspection_ids.state', 'inspection_ids.test_date', 'inspection_ids.next_due', 'inspection_ids.result')
    def _compute_latest(self):
        for rec in self:
            latest = rec.inspection_ids.filtered(lambda p: p.state == 'done').sorted(key=lambda p: (p.test_date, p.id), reverse=True)[:1]
            rec.latest_inspection_id = latest
            rec.next_due = latest.next_due
            rec.inspection_status = latest.result if latest else 'none'

    @api.constrains('location_id', 'kind', 'company_id')
    def _check_location(self):
        for rec in self:
            if rec.location_id and rec.location_id.kind != rec.kind:
                raise ValidationError(_('Standorttyp und Aufbewahrung müssen übereinstimmen.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'last_seen' in vals:
                raise AccessError(_('Last seen wird ausschließlich durch einen Scan gesetzt.'))
            vals['last_seen'] = False
            vals['barcode'] = clean_code(vals.get('barcode'))
            vals['dguv_barcode'] = clean_code(vals['dguv_barcode']) if vals.get('dguv_barcode') else False
            if vals['dguv_barcode']:
                if vals['dguv_barcode'] == vals['barcode']:
                    raise ValidationError(_('Inventarcode und DGUV-Code müssen unterschiedlich sein.'))
                vals['electrical'] = True
            if vals.get('location_id'):
                vals['kind'] = self.env['gl.equipment.location'].browse(vals['location_id']).kind
        records = super().create(vals_list)
        records._register_device_codes([(r.barcode, r.id) for r in records] +
                                       [(r.dguv_barcode, r.id) for r in records if r.dguv_barcode])
        return records

    def _register_device_codes(self, pairs):
        registry = self.env['gl.equipment.identifier'].sudo()
        if not pairs:
            return
        codes = [code for code, _ in pairs]
        if len(set(codes)) != len(codes) or registry.search_count([('code', 'in', codes)]):
            raise ValidationError(_('Mindestens ein Inventar- oder DGUV-Code ist bereits vergeben.'))
        registry.create([{'code': code, 'item_id': rid} for code, rid in pairs])

    def write(self, vals):
        if 'last_seen' in vals:
            raise AccessError(_('Last seen wird ausschließlich durch einen Scan gesetzt.'))
        # A device label may be added later; existing assignments remain permanent.
        if 'dguv_barcode' in vals:
            self.check_access('write')
            code = clean_code(vals['dguv_barcode']) if vals['dguv_barcode'] else False
            vals = dict(vals, dguv_barcode=code)
            if any(r.dguv_barcode and r.dguv_barcode != code for r in self):
                raise ValidationError(_('Ein bereits zugewiesener DGUV-Gerätecode ist unveränderlich.'))
            if code:
                if any(r.barcode == code for r in self):
                    raise ValidationError(_('Inventarcode und DGUV-Code müssen unterschiedlich sein.'))
                vals['electrical'] = True
        if vals.get('electrical') is False and any(r.dguv_barcode for r in self):
            raise ValidationError(_('Bei einem DGUV-Gerätecode muss die elektrische Kennzeichnung erhalten bleiben.'))
        pending = [(vals['dguv_barcode'], r.id) for r in self if not r.dguv_barcode] if vals.get('dguv_barcode') else []
        if 'barcode' in vals and any(r.barcode != vals['barcode'] for r in self):
            raise ValidationError(_('Inventarcodes sind dauerhaft. Bitte einen neuen Gegenstand anlegen, falls der Code falsch ist.'))
        if 'company_id' in vals and any(r.company_id.id != vals['company_id'] for r in self):
            raise ValidationError(_('Die Firma eines Inventargegenstands ist unveränderlich.'))
        if vals.get('electrical') is False and self.sudo().mapped('inspection_ids'):
            raise ValidationError(_('Bei vorhandener Prüfhistorie darf die elektrische Kennzeichnung nicht entfernt werden.'))
        self._register_device_codes(pending)
        if vals.get('location_id'):
            vals = dict(vals, kind=self.env['gl.equipment.location'].browse(vals['location_id']).kind)
        elif 'kind' in vals and 'location_id' not in vals:
            # Keep matching locations, detach only the incompatible ones.
            incompatible = self.filtered(lambda r: r.location_id and r.location_id.kind != vals['kind'])
            if incompatible:
                super(Item, incompatible).write(dict(vals, location_id=False))
                self = self - incompatible
        return super(Item, self).write(vals)

    def _record_scan(self):
        """Private, called only after a code lookup with record rules applied.
        Kiosk accounts may update this timestamp, not other item fields.
        """
        self.ensure_one()
        self.check_access('read')
        self.flush_recordset(['last_seen'])
        self.env.cr.execute("UPDATE gl_equipment_item SET last_seen = GREATEST(last_seen, %s) WHERE id = %s", [fields.Datetime.now(), self.id])
        self.invalidate_recordset(['last_seen'])
        self.modified(['last_seen'])

    def unlink(self):
        raise UserError(_('Inventargegenstände bitte archivieren, nicht löschen.'))

    def action_bulk_location(self):
        return {'type': 'ir.actions.act_window', 'name': 'Standort zuweisen', 'res_model': 'gl.equipment.bulk', 'view_mode': 'form', 'target': 'new', 'context': dict(self.env.context, default_item_ids=[(6,0,self.ids)])}

    def action_portal(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': '/gl-inventar#item/%s' % self.id, 'target': 'new'}


class Inspection(models.Model):
    _name = 'gl.equipment.inspection'
    _description = 'Elektrisches Prüfprotokoll'
    _order = 'test_date desc, id desc'
    _check_company_auto = True
    _rec_name = 'test_date'
    item_id = fields.Many2one('gl.equipment.item', required=True, ondelete='restrict', check_company=True, index=True, string='Gegenstand')
    company_id = fields.Many2one(related='item_id.company_id', store=True, index=True)
    barcode = fields.Char('Prüfplaketten-Code', copy=False, index=True)
    test_date = fields.Date('Prüfdatum', required=True, default=fields.Date.context_today)
    next_due = fields.Date('Nächste Prüfung')
    scope = fields.Selection([('repeat','Wiederholungsprüfung'), ('repair','Nach Reparatur / Änderung'), ('initial','Erstprüfung'), ('other','Sonstige')], required=True, default='repeat', string='Prüfanlass')
    standard = fields.Char('Prüfgrundlage / Norm (Ausgabe)', required=True)
    protection = fields.Selection([('I','I'),('II','II'),('III','III'),('other','Sonstige / Anlage')], required=True, string='Schutzklasse')
    device = fields.Char('Messgerät / Typ / Seriennummer', required=True)
    calibration = fields.Char('Kalibrierstatus / Datum')
    site = fields.Char('Einsatz-/Prüfort')
    visual = fields.Selection(OUTCOMES, default='pending', required=True, string='Sichtprüfung')
    functional = fields.Selection(OUTCOMES, default='pending', required=True, string='Funktionsprüfung')
    line_ids = fields.One2many('gl.equipment.measurement', 'inspection_id', string='Messwerte')
    result = fields.Selection([('ok','Bestanden'),('fail','Nicht bestanden')], string='Gesamtbewertung')
    notes = fields.Text('Mängel / Maßnahmen / Begründungen')
    coverage_confirmed = fields.Boolean('Prüfumfang vollständig und Prüfprofil/Grenzwerte fachlich bestätigt', copy=False)
    change_log = fields.Text('Änderungshistorie im Entwurf', readonly=True, copy=False)
    repeat_reason = fields.Text('Begründung für neue / geänderte Messwerte', copy=False)
    repair_notes = fields.Text('Reparatur- / Nachprüfprotokoll', copy=False)
    repair_file = fields.Binary('Reparaturprotokoll (PDF)', attachment=False, copy=False)
    repair_filename = fields.Char('Dateiname', copy=False)
    previous_inspection_id = fields.Many2one('gl.equipment.inspection', string='Vorherige abgeschlossene Prüfung', readonly=True, copy=False, ondelete='restrict')
    state = fields.Selection([('draft','Entwurf'),('done','Abgeschlossen')], default='draft', required=True, index=True)
    inspector_id = fields.Many2one('res.users', string='Prüfperson (Benutzerkonto)', readonly=True, copy=False)
    signed_at = fields.Datetime('Abgeschlossen am', readonly=True, copy=False)
    snapshot = fields.Text('Gegenstandsdaten bei Abschluss', readonly=True, copy=False)
    _unique_barcode = models.Constraint('UNIQUE(barcode)', 'Dieser Prüfcode ist bereits vergeben.')

    def _require_repeat_reason(self, force=False):
        for rec in self:
            if rec.repeat_reason and rec.repeat_reason.strip():
                continue
            other = self.env['gl.equipment.measurement'].sudo().search_count([
                ('inspection_id.item_id','=',rec.item_id.id), ('inspection_id','!=',rec.id),
                ('reading','not in',[False,''])], limit=1)
            if force or other:
                raise ValidationError(_('Für neue oder geänderte Messwerte bei vorhandenen Messungen ist eine Begründung erforderlich.'))

    def _log_measurement_change(self, text):
        self.ensure_one()
        entry = '%s UTC | Benutzer %s | %s | Grund: %s' % (fields.Datetime.now(), self.env.uid, text, self.repeat_reason)
        super(Inspection, self).write({'change_log': '\n'.join(filter(None, [self.change_log, entry]))})

    @api.constrains('repair_file')
    def _check_repair_file(self):
        for rec in self:
            if rec.repair_file:
                try:
                    raw = base64.b64decode(rec.with_context(bin_size=False).repair_file, validate=True)
                    if len(raw) > 10 * 1024 * 1024 or not raw.startswith(b'%PDF-'):
                        raise ValueError()
                except (ValueError, TypeError, binascii.Error):
                    raise ValidationError(_('Reparaturprotokoll: nur PDF-Dateien bis 10 MB.'))

    @api.model
    def default_get(self, names):
        vals = super().default_get(names)
        if 'line_ids' in names and not vals.get('line_ids'):
            item = self.env['gl.equipment.item'].browse(vals.get('item_id') or self.env.context.get('default_item_id') or [])
            metrics = METRICS + (FIXED_METRICS if item and item.kind == 'fixed' else [])
            vals['line_ids'] = [(0,0,{'metric': m, 'unit': u}) for m,u in metrics]
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft' or any(vals.get(k) for k in ('inspector_id','signed_at','snapshot','previous_inspection_id','change_log')):
                raise AccessError(_('Prüfungen müssen als Entwurf angelegt werden.'))
            vals.update(state='draft', inspector_id=False, signed_at=False, snapshot=False, previous_inspection_id=False, change_log=False)
            vals['barcode'] = clean_code(vals['barcode']) if vals.get('barcode') else False
            item = self.env['gl.equipment.item'].browse(vals.get('item_id'))
            if not item.electrical:
                raise ValidationError(_('Nur elektrische Gegenstände können geprüft werden.'))
        records = super().create(vals_list)
        self.env['gl.equipment.identifier'].sudo().create([{'code': r.barcode,'item_id': r.item_id.id,'inspection_id':r.id} for r in records if r.barcode])
        return records

    def write(self, vals):
        if any(r.state == 'done' for r in self):
            raise AccessError(_('Abgeschlossene Prüfungen sind unveränderlich. Bitte eine neue Prüfung anlegen.'))
        if set(vals) & {'state','inspector_id','signed_at','snapshot','item_id','previous_inspection_id','change_log'}:
            raise AccessError(_('Prüfstatus, Prüfer und Gegenstand sind nicht direkt änderbar.'))
        if 'repeat_reason' in vals and not (vals['repeat_reason'] or '').strip():
            for rec in self.filtered(lambda r: r.change_log or any(l.reading for l in r.line_ids)):
                if rec.repeat_reason:
                    raise ValidationError(_('Eine vorhandene Messbegründung darf nicht entfernt werden.'))
                rec._require_repeat_reason()
        if 'repeat_reason' in vals:
            super().write({'repeat_reason': vals['repeat_reason']})
        for rec in self:
            changes = {k: vals[k] for k in ('protection','standard') if k in vals and vals[k] != rec[k]}
            if changes and any(l.reading for l in rec.line_ids):
                rec._require_repeat_reason(force=True)
                rec._log_measurement_change('Prüfgrundlage geändert: %s → %s' % ({k:rec[k] for k in changes}, changes))
        if 'barcode' in vals:
            code = clean_code(vals['barcode']) if vals['barcode'] else False
            for rec in self:
                if rec.barcode and rec.barcode != code:
                    raise ValidationError(_('Ein bereits zugewiesener Prüfcode ist unveränderlich.'))
                if code and not rec.barcode:
                    self.env['gl.equipment.identifier'].sudo().create({'code':code,'item_id':rec.item_id.id,'inspection_id':rec.id})
            vals = dict(vals, barcode=code)
        return super().write(vals)

    def unlink(self):
        raise UserError(_('Prüfprotokolle werden aus Gründen der Nachvollziehbarkeit nicht gelöscht.'))

    def action_finalize(self):
        if not self.env.user.has_group(MODULE + '.group_inspector'):
            raise AccessError(_('Nur berechtigte Prüfpersonen dürfen Prüfungen abschließen.'))
        self.check_access('write')
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Diese Prüfung ist bereits abgeschlossen.'))
            # Serialize finalization per item to preserve the failure/retest chain.
            self.env.cr.execute('UPDATE gl_equipment_item SET write_date = write_date WHERE id = %s', [rec.item_id.id])
            previous = self.search([('item_id','=',rec.item_id.id),('state','=','done')], order='test_date desc, id desc', limit=1)
            if previous and (rec.test_date, rec.id) <= (previous.test_date, previous.id):
                raise ValidationError(_('Eine neue Prüfung muss chronologisch nach der letzten abgeschlossenen Prüfung liegen.'))
            if any(l.reading for l in rec.line_ids):
                rec._require_repeat_reason()
            if previous and previous.result == 'fail' and not (rec.repeat_reason or '').strip():
                raise ValidationError(_('Nach einer nicht bestandenen Prüfung ist eine Nachprüfbegründung erforderlich.'))
            if (rec.scope == 'repair' or previous and previous.result == 'fail') and not ((rec.repair_notes or '').strip() or rec.repair_file):
                raise ValidationError(_('Bitte Reparatur- oder Nachprüfprotokoll als Text oder PDF hinterlegen (auch wenn keine Reparatur nötig war).'))
            if not rec.site or not rec.calibration or not rec.line_ids or not rec.standard or not rec.device:
                raise ValidationError(_('Prüfgrundlage, Messgerät, Kalibrierstatus, Prüfort und Messzeilen sind erforderlich.'))
            if rec.test_date > fields.Date.context_today(rec) or (rec.next_due and rec.next_due <= rec.test_date):
                raise ValidationError(_('Prüfdatum bzw. nächste Prüffrist ist ungültig.'))
            for line in rec.line_ids:
                if line.result == 'na':
                    if not (line.notes or '').strip() or line.reading:
                        raise ValidationError(_('Nicht anwendbare Messung ohne Messwert begründen: %s') % line.metric)
                    continue
                if not line.reading or not line.method or not line.unit:
                    raise ValidationError(_('Messwert, Einheit und Verfahren fehlen: %s') % line.metric)
                if line.limit_profile == 'custom' and not (line.limit_reason or '').strip():
                    raise ValidationError(_('Individuellen Grenzwert fachlich begründen: %s') % line.metric)
                try:
                    unit, limit = line._effective_limit()
                    outcome = evaluate(line.reading, limit)
                except ValueError as exc:
                    raise ValidationError('%s: %s' % (line.metric, exc)) from exc
                # Explicit negative professional assessment is allowed, never a positive override.
                if line.result == 'fail':
                    if outcome == 'ok' and not (line.notes or '').strip():
                        raise ValidationError(_('Zusätzlichen Mangel begründen: %s') % line.metric)
                    outcome = 'fail'
                super(Measurement, line).write({'result':outcome,'limit':limit,'unit':unit})
            outcomes = [rec.visual, rec.functional] + rec.line_ids.mapped('result')
            if 'pending' in outcomes:
                raise ValidationError(_('Offene Prüfschritte bitte bewerten oder begründet als nicht anwendbar kennzeichnen.'))
            overall = 'fail' if 'fail' in outcomes or rec.result == 'fail' else 'ok'
            if overall == 'ok' and not rec.coverage_confirmed:
                raise ValidationError(_('Vor einer Freigabe den vollständigen anwendbaren Prüfumfang, die Verfahren und Grenzwerte fachlich bestätigen.'))
            if overall == 'ok' and not rec.next_due:
                raise ValidationError(_('Bei bestandener Prüfung bitte die nächste Prüffrist festlegen.'))
            if overall == 'ok' and not any(l.result == 'ok' for l in rec.line_ids):
                raise ValidationError(_('Eine bestandene Prüfung benötigt mindestens eine gültige bewertete Messung.'))
            if overall == 'ok' and rec.visual != 'ok':
                raise ValidationError(_('Eine bestandene Prüfung erfordert eine bestandene Sichtprüfung.'))
            if ('na' in (rec.visual, rec.functional) or overall == 'fail') and not (rec.notes or '').strip():
                raise ValidationError(_('Bitte Abweichungen bzw. Mängel und Maßnahmen begründen.'))
            item = rec.item_id
            snap = '\n'.join([item.name, 'Inventarcode: '+item.barcode, 'Hersteller: '+(item.manufacturer or '–'), 'Typ: '+(item.model_name or '–'), 'Seriennummer: '+(item.serial or '–'), 'Standort: '+(item.location_id.name or '–')])
            super(Inspection, rec).write({'state':'done','inspector_id':self.env.uid,'signed_at':fields.Datetime.now(),'snapshot':snap,'result':overall,'previous_inspection_id':previous.id or False})
        return True


class Measurement(models.Model):
    _name = 'gl.equipment.measurement'
    _description = 'Messwert eines Prüfprotokolls'
    _order = 'sequence, id'
    inspection_id = fields.Many2one('gl.equipment.inspection', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='inspection_id.company_id', store=True, index=True)
    sequence = fields.Integer(default=10)
    metric = fields.Char('Messgröße', required=True)
    reading = fields.Char('Messwert')
    unit = fields.Char('Einheit')
    limit = fields.Char('Grenzwert (z. B. <=0,3)')
    limit_profile = fields.Selection(OPTIONS, default='custom', required=True, string='Grenzwertprofil')
    limit_reason = fields.Char('Begründung individueller Grenzwert')
    assessment = fields.Selection(OUTCOMES, compute='_compute_assessment', string='Rechnerische Bewertung')
    method = fields.Char('Messverfahren / Prüfspannung / Messpunkt')
    result = fields.Selection(OUTCOMES, default='pending', required=True, string='Bewertung')
    notes = fields.Char('Bemerkung / Begründung')

    def _effective_limit(self):
        self.ensure_one()
        if self.limit_profile in PROFILES:
            unit, limit = profile_limit(self.limit_profile, self.metric, self.inspection_id.protection)
            if self.unit != unit:
                raise ValueError('Einheit muss zum Profil passen: ' + unit)
            return unit, limit
        return self.unit, self.limit

    @api.depends('reading','limit','unit','limit_profile','metric','inspection_id.protection','inspection_id.state','result')
    def _compute_assessment(self):
        for line in self:
            if line.inspection_id.state == 'done':
                line.assessment = line.result
            elif line.result == 'na' and not line.reading:
                line.assessment = 'na'
            else:
                try:
                    unit, limit = line._effective_limit()
                    line.assessment = evaluate(line.reading, limit) if line.reading and unit else 'pending'
                except ValueError:
                    line.assessment = 'pending'

    @api.onchange('limit_profile')
    def _onchange_limit_profile(self):
        if self.limit_profile in PROFILES:
            _, _, _, unit, op, threshold = PROFILES[self.limit_profile]
            self.unit, self.limit = unit, op+threshold

    @api.model_create_multi
    def create(self, vals_list):
        parents = self.env['gl.equipment.inspection'].browse([v['inspection_id'] for v in vals_list if v.get('inspection_id')])
        parents.check_access('write')
        if any(p.state == 'done' for p in parents):
            raise AccessError(_('Abgeschlossene Prüfungen sind unveränderlich.'))
        for v in vals_list:
            if v.get('reading'):
                self.env['gl.equipment.inspection'].browse(v['inspection_id'])._require_repeat_reason()
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        if 'inspection_id' in vals or any(r.inspection_id.state == 'done' for r in self):
            raise AccessError(_('Messwerte abgeschlossener Prüfungen sind unveränderlich.'))
        relevant = {'reading','metric','unit','limit','limit_profile','method','result'}
        for line in self:
            if any(k in vals and vals[k] != line[k] for k in relevant):
                if line.reading:
                    line.inspection_id._require_repeat_reason(force=True)
                    line.inspection_id._log_measurement_change('%s: bisher %s %s, Änderung %s' % (line.metric, line.reading, line.unit or '', {k: vals[k] for k in sorted(relevant & vals.keys())}))
                elif vals.get('reading'):
                    line.inspection_id._require_repeat_reason()
        return super().write(vals)

    def unlink(self):
        self.check_access('unlink')
        if any(r.inspection_id.state == 'done' for r in self):
            raise AccessError(_('Messwerte abgeschlossener Prüfungen sind unveränderlich.'))
        for line in self.filtered('reading'):
            line.inspection_id._require_repeat_reason(force=True)
            line.inspection_id._log_measurement_change('Messzeile entfernt: %s = %s %s' % (line.metric, line.reading, line.unit or ''))
        return super().unlink()


class BulkLocation(models.TransientModel):
    _name = 'gl.equipment.bulk'
    _description = 'Mehrere Gegenstände einem Standort zuweisen'
    item_ids = fields.Many2many('gl.equipment.item', required=True, string='Gegenstände')
    location_id = fields.Many2one('gl.equipment.location', required=True, string='Zielstandort')

    def action_apply(self):
        self.ensure_one()
        self.item_ids.write({'location_id':self.location_id.id})
        return {'type':'ir.actions.act_window_close'}
