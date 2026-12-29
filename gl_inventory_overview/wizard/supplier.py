from odoo import fields, models
from odoo.exceptions import UserError


class GlInventorySupplierAssign(models.TransientModel):
    _name = 'gl.inventory.supplier.assign'
    _description = 'Lieferant für Inventarpositionen zuweisen'

    line_ids = fields.Many2many('gl.inventory.line', string='Inventarpositionen', required=True, readonly=True)
    supplier_id = fields.Many2one('res.partner', string='Lieferant', required=True)

    def action_apply(self):
        self.ensure_one()
        self.check_access('write')
        rows = self.line_ids
        rows._check_manager()
        rows.check_access('write')
        if not rows or not self.supplier_id:
            raise UserError('Bitte Inventarpositionen und einen Lieferanten auswählen.')
        rows.write({'supplier_id': self.supplier_id.id})
        return {'type': 'ir.actions.client', 'tag': 'reload'}
