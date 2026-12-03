from odoo import api, fields, models, _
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
    state = fields.Selection([('draft','Entwurf'),('done','Abgeschlossen')], default='draft', required=True, index=True)
    inspector_id = fields.Many2one('res.users', string='Prüfperson (Benutzerkonto)', readonly=True, copy=False)
    signed_at = fields.Datetime('Abgeschlossen am', readonly=True, copy=False)
    snapshot = fields.Text('Gegenstandsdaten bei Abschluss', readonly=True, copy=False)
    _unique_barcode = models.Constraint('UNIQUE(barcode)', 'Dieser Prüfcode ist bereits vergeben.')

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
            if vals.get('state', 'draft') != 'draft' or any(vals.get(k) for k in ('inspector_id','signed_at','snapshot')):
                raise AccessError(_('Prüfungen müssen als Entwurf angelegt werden.'))
            vals.update(state='draft', inspector_id=False, signed_at=False, snapshot=False)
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
        if set(vals) & {'state','inspector_id','signed_at','snapshot','item_id'}:
            raise AccessError(_('Prüfstatus, Prüfer und Gegenstand sind nicht direkt änderbar.'))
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
            if not rec.result or not rec.site or not rec.calibration or not rec.line_ids or not rec.standard or not rec.device:
                raise ValidationError(_('Prüfgrundlage, Messgerät, Kalibrierstatus, Prüfort, Messwerte und Gesamtbewertung sind erforderlich.'))
            if rec.test_date > fields.Date.context_today(rec) or (rec.next_due and rec.next_due <= rec.test_date):
                raise ValidationError(_('Prüfdatum bzw. nächste Prüffrist ist ungültig.'))
            if rec.result == 'ok' and not rec.next_due:
                raise ValidationError(_('Bei bestandener Prüfung bitte die nächste Prüffrist festlegen.'))
            outcomes = [rec.visual, rec.functional] + rec.line_ids.mapped('result')
            if 'pending' in outcomes or (rec.result == 'ok' and 'fail' in outcomes):
                raise ValidationError(_('Offene oder widersprüchliche Prüfschritte.'))
            if rec.result == 'ok' and not any(l.result == 'ok' for l in rec.line_ids) and not rec.notes:
                raise ValidationError(_('Ohne anwendbare Messung bitte die fachliche Begründung dokumentieren.'))
            if rec.result == 'ok' and rec.visual != 'ok':
                raise ValidationError(_('Eine bestandene Prüfung erfordert eine bestandene Sichtprüfung.'))
            if ('na' in (rec.visual, rec.functional) or rec.result == 'fail') and not rec.notes:
                raise ValidationError(_('Bitte Abweichungen bzw. Mängel und Maßnahmen begründen.'))
            for line in rec.line_ids:
                if line.result == 'na' and not line.notes:
                    raise ValidationError(_('Nicht anwendbare Messung begründen: %s') % line.metric)
                if line.result in ('ok','fail') and not all((line.reading, line.limit, line.method)):
                    raise ValidationError(_('Messwert, Grenzwert und Verfahren fehlen: %s') % line.metric)
            item = rec.item_id
            snap = '\n'.join([item.name, 'Inventarcode: '+item.barcode, 'Hersteller: '+(item.manufacturer or '–'), 'Typ: '+(item.model_name or '–'), 'Seriennummer: '+(item.serial or '–'), 'Standort: '+(item.location_id.name or '–')])
            super(Inspection, rec).write({'state':'done','inspector_id':self.env.uid,'signed_at':fields.Datetime.now(),'snapshot':snap})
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
    limit = fields.Char('Grenzwert')
    method = fields.Char('Messverfahren / Prüfspannung / Messpunkt')
    result = fields.Selection(OUTCOMES, default='pending', required=True, string='Bewertung')
    notes = fields.Char('Bemerkung / Begründung')

    @api.model_create_multi
    def create(self, vals_list):
        if any(self.env['gl.equipment.inspection'].browse(v.get('inspection_id')).state == 'done' for v in vals_list):
            raise AccessError(_('Abgeschlossene Prüfungen sind unveränderlich.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'inspection_id' in vals or any(r.inspection_id.state == 'done' for r in self):
            raise AccessError(_('Messwerte abgeschlossener Prüfungen sind unveränderlich.'))
        return super().write(vals)

    def unlink(self):
        if any(r.inspection_id.state == 'done' for r in self):
            raise AccessError(_('Messwerte abgeschlossener Prüfungen sind unveränderlich.'))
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
