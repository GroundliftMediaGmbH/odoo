from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    gl_inventory_receipt_token = fields.Char(copy=False, readonly=True, index=True)
    _gl_inventory_receipt_token_unique = models.Constraint(
        'UNIQUE(gl_inventory_receipt_token)', 'Diese Lieferbuchung wurde bereits verarbeitet.')
