"""Private persistence. Only role-checked, company-scoped controllers use sudo."""
from odoo import fields, models

class LabelSettings(models.Model):
    _name = 'gl.equipment.label.settings'
    _description = 'Persönliche Etikettenkalibrierung'
    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    layout = fields.Json(required=True)
    preset_name = fields.Char()
    _user_company_unique = models.Constraint('UNIQUE(user_id, company_id)', 'Nur ein Arbeitslayout pro Benutzer und Firma.')

class LabelPreset(models.Model):
    _name = 'gl.equipment.label.preset'
    _description = 'Etikettendruck-Preset'
    _order = 'name, id'
    name = fields.Char(required=True)
    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    layout = fields.Json(required=True)
    _name_unique = models.Constraint('UNIQUE(user_id, company_id, name)', 'Ein Preset mit diesem Namen existiert bereits.')

class LabelJob(models.Model):
    _name = 'gl.equipment.label.job'
    _description = 'Barcode-Druckauftrag'
    _order = 'id desc'
    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='restrict')
    user_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    start_number = fields.Integer(required=True, index=True)
    end_number = fields.Integer(required=True, index=True)
    quantity = fields.Integer(required=True)
    layout = fields.Json(required=True)
    preset_name = fields.Char()
    pdf = fields.Binary(required=True, attachment=False)

class LabelNumber(models.Model):
    _name = 'gl.equipment.label.number'
    _description = 'Bereits ausgegebene Barcode-Nummer'
    _rec_name = 'code'
    code = fields.Char(required=True, index=True)
    job_id = fields.Many2one('gl.equipment.label.job', required=True, index=True, ondelete='restrict')
    _unique_code = models.Constraint('UNIQUE(code)', 'Barcode wurde bereits ausgegeben.')

class LabelReprint(models.Model):
    _name = 'gl.equipment.label.reprint'
    _description = 'Wiederholung Barcode-Druckauftrag'
    _order = 'id desc'
    job_id = fields.Many2one('gl.equipment.label.job', required=True, index=True, ondelete='restrict')
    user_id = fields.Many2one('res.users', required=True, ondelete='restrict')
