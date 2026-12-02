from odoo import api, fields, models, Command
from odoo.exceptions import UserError

from ..models.formula import DEFAULT_FORMULA


class GlInventorySetup(models.TransientModel):
    _name = 'gl.inventory.setup'
    _description = 'GROUNDLIFT Produkte zur Übersicht hinzufügen'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, readonly=True)
    location_id = fields.Many2one('stock.location', string='Lagerort', required=True, default=lambda self: self.env['gl.inventory.line']._default_location(), domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]")
    product_ids = fields.Many2many('product.product', string='Produkte', domain="[('is_storable', '=', True), '|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    target_qty = fields.Float(string='Sollbestand (Startwert)', digits='Product Unit', default=0)
    formula = fields.Char(string='Differenzformel (Startwert)', required=True, default=DEFAULT_FORMULA)

    def _check(self):
        self.ensure_one()
        self.check_access('write')
        self.env['gl.inventory.line']._check_manager()
        if self.company_id not in self.env.companies or self.location_id.company_id != self.company_id or self.location_id.usage != 'internal':
            raise UserError('Bitte einen internen Lagerort der aktuellen Firma auswählen.')

    def action_load_pos_products(self):
        self._check()
        Product = self.env['product.product'].with_company(self.company_id)
        pos_products = Product.search([('available_in_pos', '=', True), ('type', '=', 'consu'), '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id)])
        # Read native kits, including nested component kits; never create a second recipe.
        Bom = self.env['mrp.bom'].sudo().with_company(self.company_id)
        boms = Bom._bom_find(pos_products, company_id=self.company_id.id, bom_type='phantom') if pos_products else {}
        products = Product.browse()
        for product in pos_products:
            bom = boms.get(product)
            if bom:
                _boms, components = bom.explode(product, 1.0)
                products |= Product.search([('id', 'in', [line.product_id.id for line, _data in components]), ('is_storable', '=', True), '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id)])
            elif product.is_storable:
                products |= product
        self.product_ids = [Command.set((self.product_ids | products).ids)]
        return {'type': 'ir.actions.act_window', 'name': 'Inventar einrichten', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new'}

    def action_add(self):
        self._check()
        if not self.product_ids:
            raise UserError('Bitte mindestens ein lagergeführtes Produkt auswählen.')
        Line = self.env['gl.inventory.line'].with_company(self.company_id)
        existing = Line.with_context(active_test=False).search([('company_id', '=', self.company_id.id), ('location_id', '=', self.location_id.id), ('product_id', 'in', self.product_ids.ids)])
        archived = existing.filtered(lambda row: not row.active)
        if archived:
            archived.active = True
        new_products = self.product_ids - existing.product_id
        if new_products:
            Line.create([{'company_id': self.company_id.id, 'location_id': self.location_id.id, 'product_id': p.id, 'target_qty': self.target_qty, 'formula': self.formula} for p in new_products])
        return self.env['ir.actions.actions']._for_xml_id('gl_inventory_overview.action_inventory')
