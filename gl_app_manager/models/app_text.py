"""Public presentation strings. Technical identifiers and permissions never
depend on editable copy. User-supplied replacement strings are plain text."""
import re
from odoo import api,fields,models
from odoo.exceptions import AccessError,ValidationError

PLACEHOLDER=re.compile(r'\{[a-zA-Z_][a-zA-Z0-9_]*\}')

class AppText(models.Model):
    _name='gl.app.text'
    _description='Groundlift App-Text'
    _rec_name='source'
    _order='area,source,id'
    key=fields.Char(required=True,index=True,readonly=True)
    area=fields.Char(required=True,readonly=True,string='Bereich')
    source=fields.Text(required=True,readonly=True,string='Originaltext')
    replacement=fields.Text(string='Eigener Text',help='Leer = Originaltext. Nur Text, kein HTML. Platzhalter {…} beibehalten.')
    visible=fields.Boolean(default=True,string='Anzeigen')
    protected=fields.Boolean(readonly=True,string='Notwendiges Bedienelement')
    fixed=fields.Boolean(readonly=True,string='Geschützter Pflichttext')
    _unique_key=models.Constraint('UNIQUE(key)','Dieser Textschlüssel ist bereits vorhanden.')

    @api.constrains('replacement','visible','protected','fixed','source')
    def _check_copy(self):
        for row in self:
            if row.replacement and len(row.replacement)>4000:raise ValidationError('App-Texte dürfen höchstens 4000 Zeichen lang sein.')
            if row.fixed and row.replacement and row.replacement!=row.source:raise ValidationError('Dieser Datenschutz-/Pflichttext bleibt unverändert.')
            if (row.protected or row.fixed) and not row.visible:raise ValidationError('Dieses notwendige Bedienelement bzw. dieser Pflichttext kann nicht ausgeblendet werden.')
            if row.replacement and sorted(PLACEHOLDER.findall(row.replacement))!=sorted(PLACEHOLDER.findall(row.source)):
                raise ValidationError('Bitte alle vorhandenen Platzhalter unverändert beibehalten.')

    def write(self,vals):
        if not self.env.su and set(vals)-{'replacement','visible'}:raise AccessError('Nur eigener Text und Sichtbarkeit sind änderbar.')
        return super().write(vals)

    @api.model
    def _overrides(self):
        # Only send differences, not the whole catalog. No customer data.
        rows=self.sudo().search(['|',('replacement','!=',False),('visible','=',False)])
        return {r.source:{'text':r.source if r.fixed else (r.replacement or r.source),'visible':bool(r.visible or r.protected or r.fixed)} for r in rows}

    def action_reset(self):
        self.write({'replacement':False,'visible':True})
        return True
