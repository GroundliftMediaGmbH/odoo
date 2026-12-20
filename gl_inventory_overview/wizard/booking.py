import math

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare, float_round


class GlInventoryBooking(models.TransientModel):
    _name = 'gl.inventory.booking'
    _description = 'GROUNDLIFT Warenbewegung buchen'

    line_id = fields.Many2one('gl.inventory.line', required=True, readonly=True, ondelete='cascade')
    product_id = fields.Many2one(related='line_id.product_id')
    location_id = fields.Many2one(related='line_id.location_id')
    uom_id = fields.Many2one(related='line_id.uom_id')
    snapshot_qty = fields.Float(string='Bestand beim Öffnen', readonly=True, digits='Product Unit')
    mode = fields.Selection([('receipt', 'Warenlieferung'), ('delta', 'Änderung (+/-)'), ('count', 'Tatsächlich gezählter Bestand')], required=True, default='receipt', string='Buchungsart')
    qty = fields.Float(string='Anzahl / Menge', required=True, digits='Product Unit')
    partner_id = fields.Many2one('res.partner', string='Lieferant')
    reason = fields.Char(string='Grund / Lieferscheinnummer')
    receipt_token = fields.Char(readonly=True, copy=False)
    applied = fields.Boolean(default=False, readonly=True, copy=False)

    @api.onchange('mode')
    def _onchange_mode(self):
        if self.mode == 'count':
            self.qty = self.snapshot_qty
        else:
            self.qty = 0.0

    def _check_booking(self):
        self.ensure_one()
        if not self.env.user.has_group('stock.group_stock_user'):
            raise UserError('Für Buchungen werden Lagerbenutzer-Rechte benötigt.')
        self.check_access('write')
        self.line_id.check_access('read')
        row = self.line_id
        if not row.active or row.company_id not in self.env.companies:
            raise UserError('Diese Inventarposition ist nicht aktiv oder liegt außerhalb der erlaubten Firmen.')
        product = row.product_id
        if not product.is_storable or product.tracking != 'none':
            raise UserError('Für Produkte mit Chargen-/Seriennummern oder ohne Bestandsverfolgung bitte den regulären Lagerdialog verwenden.')
        if product.with_company(row.company_id).is_kits:
            raise UserError('Bitte die lagergeführten Bestandteile des Rezepts statt des Kit-Produkts buchen.')
        rounding = product.uom_id.rounding
        if not math.isfinite(self.qty) or abs(self.qty) > 1e12:
            raise ValidationError('Ungültige Menge.')
        if abs(float_round(self.qty, precision_rounding=rounding) - self.qty) > max(1e-10, rounding * 1e-8):
            raise ValidationError('Die Menge passt nicht zur Rundungsgenauigkeit der Produkteinheit.')
        if self.mode == 'receipt' and self.qty <= 0:
            raise ValidationError('Eine Lieferung muss größer als null sein.')
        if self.mode == 'delta' and float_compare(self.qty, 0, precision_rounding=rounding) == 0:
            raise ValidationError('Bitte eine positive oder negative Änderung eintragen.')
        if self.mode == 'count' and self.qty < 0:
            raise ValidationError('Der gezählte Bestand darf nicht negativ sein.')
        if self.mode != 'receipt' and not (self.reason or '').strip():
            raise ValidationError('Bitte einen Grund angeben, z. B. Eigenverbrauch oder Bruch.')
        return row

    def _receive(self, row):
        product = row.product_id.with_company(row.company_id)
        location = row.location_id
        Picking = self.env['stock.picking'].with_company(row.company_id)
        picking_type = location.warehouse_id.in_type_id
        if not picking_type or not picking_type.active:
            picking_type = self.env['stock.picking.type'].search([('company_id', '=', row.company_id.id), ('code', '=', 'incoming')], limit=1)
        if not picking_type:
            raise UserError('Für diese Firma ist kein Wareneingang-Vorgangstyp eingerichtet.')
        source = self.partner_id.with_company(row.company_id).property_stock_supplier if self.partner_id else picking_type.default_location_src_id
        if not source or source.usage != 'supplier':
            source = self.env.ref('stock.stock_location_suppliers', raise_if_not_found=False)
        if not source or source.usage != 'supplier':
            raise UserError('Es wurde kein gültiger Lieferantenlagerort gefunden.')
        origin = 'GROUNDLIFT Inventar' + (' – ' + self.reason.strip() if self.reason else '')
        picking = Picking.create({'picking_type_id': picking_type.id, 'company_id': row.company_id.id, 'location_id': source.id, 'location_dest_id': location.id, 'partner_id': self.partner_id.id, 'origin': origin, 'gl_inventory_receipt_token': self.receipt_token or False})
        move = self.env['stock.move'].with_company(row.company_id).create({
            'picking_id': picking.id, 'picking_type_id': picking_type.id, 'company_id': row.company_id.id,
            'product_id': product.id, 'product_uom': product.uom_id.id, 'product_uom_qty': self.qty,
            'location_id': source.id, 'location_dest_id': location.id, 'origin': origin,
        })
        picking.action_confirm()
        if not move.exists() or move.state in ('cancel', 'done'):
            raise UserError('Der Wareneingang wurde durch eine Lagerregel verändert. Bitte den regulären Wareneingang verwenden.')
        # Explicit destination and quantity (no implicit putaway or package split).
        move.move_line_ids.unlink()
        self.env['stock.move.line'].with_company(row.company_id).create({
            'picking_id': picking.id, 'move_id': move.id, 'company_id': row.company_id.id,
            'product_id': product.id, 'product_uom_id': product.uom_id.id,
            'location_id': source.id, 'location_dest_id': location.id, 'quantity': self.qty, 'picked': True,
        })
        move.picked = True
        result = picking.with_context(skip_backorder=True).button_validate()
        if picking.state != 'done' or move.state != 'done':
            raise UserError('Odoo verlangt weitere Angaben zur Lieferung. Es wurde nichts gebucht; bitte den regulären Wareneingang verwenden.')
        return result

    def _correct(self, row):
        Quant = self.env['stock.quant'].with_company(row.company_id).with_context(inventory_mode=True, inventory_name='GROUNDLIFT: ' + self.reason.strip())
        quants = Quant.search(row._quant_domain())
        if any(q.lot_id or q.package_id or q.owner_id for q in quants) or len(quants) > 1:
            raise UserError('Der Bestand ist auf mehrere Quants, Pakete, Eigentümer oder Chargen verteilt. Bitte die reguläre Inventur verwenden.')
        if quants and quants.inventory_quantity_set:
            raise UserError('Für dieses Produkt läuft bereits eine Inventur. Bitte diese zuerst abschließen.')
        actual = sum(quants.mapped('quantity'))
        rounding = row.uom_id.rounding
        if self.mode == 'count' and float_compare(actual, self.snapshot_qty, precision_rounding=rounding) != 0:
            raise UserError('Seit dem Öffnen wurde der Bestand geändert. Bitte den Dialog erneut öffnen und neu zählen.')
        new_qty = self.qty if self.mode == 'count' else actual + self.qty
        if float_compare(new_qty, 0, precision_rounding=rounding) < 0:
            raise UserError('Der korrigierte Bestand wäre negativ. Bitte die tatsächliche Menge prüfen.')
        if float_compare(new_qty, actual, precision_rounding=rounding) == 0:
            return
        if quants:
            quants.inventory_quantity = new_qty
        else:
            quants = Quant.create({'product_id': row.product_id.id, 'location_id': row.location_id.id, 'inventory_quantity': new_qty})
        result = quants.action_apply_inventory()
        if isinstance(result, dict):
            raise UserError('Odoo hat einen Inventurkonflikt festgestellt. Es wurde nichts gebucht; bitte den Dialog erneut öffnen.')

    def action_apply(self):
        self.ensure_one()
        row = self._check_booking()
        # Prevent duplicate posting of the same saved dialog (e.g. double-click).
        self.env.cr.execute('SELECT id FROM gl_inventory_booking WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['applied'])
        if self.applied:
            return {'type': 'ir.actions.client', 'tag': 'reload'}
        # Serialize custom bookings for this product/location. Native stock operations retain Odoo's own locks.
        self.env.cr.execute('SELECT id FROM gl_inventory_line WHERE id = %s FOR UPDATE', [row.id])
        if self.mode == 'receipt':
            self._receive(row)
        else:
            self._correct(row)
        self.applied = True
        return {'type': 'ir.actions.client', 'tag': 'reload'}
