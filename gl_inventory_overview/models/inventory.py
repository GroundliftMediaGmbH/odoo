from collections import defaultdict
import math
from uuid import UUID

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

from .formula import DEFAULT_FORMULA, calculate, validate_formula


class GlInventoryLine(models.Model):
    _name = 'gl.inventory.line'
    _description = 'GROUNDLIFT Inventarposition'
    _rec_name = 'product_id'
    _order = 'product_id, location_id, id'
    _check_company_auto = True

    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    product_id = fields.Many2one('product.product', string='Produkt', required=True, ondelete='restrict', check_company=True, index=True, domain="[('is_storable', '=', True)]")
    location_id = fields.Many2one('stock.location', string='Lagerort', required=True, ondelete='restrict', check_company=True, index=True, domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]", default=lambda self: self._default_location())
    uom_id = fields.Many2one(related='product_id.uom_id', string='Einheit')
    category_id = fields.Many2one(related='product_id.categ_id', string='Kategorie', store=True)
    supplier_id = fields.Many2one('res.partner', string='Lieferant', index=True, check_company=True, ondelete='restrict', help='Hauptlieferant für diese Inventarposition; wird für direkte Wareneingänge verwendet.')
    receipt_input = fields.Float(string='Frisch geliefert', compute='_compute_receipt_input', digits='Product Unit', help='Neue Liefermenge eingeben und mit Enter buchen. Kein kumulierter Wert.')
    period_start = fields.Datetime(string='Auswertung seit', required=True, readonly=True, copy=False, default=fields.Datetime.now)
    boundary_move_ids = fields.Many2many('stock.move', 'gl_inventory_boundary_move_rel', 'line_id', 'move_id', readonly=True, copy=False)
    opening_qty = fields.Float(string='Anfangsbestand', readonly=True, copy=False, digits='Product Unit')
    target_qty = fields.Float(string='Sollbestand', digits='Product Unit', default=0)
    formula = fields.Char(string='Differenzformel', required=True, default=DEFAULT_FORMULA)
    on_hand = fields.Float(string='Aktuell vorhanden', compute='_compute_figures', digits='Product Unit')
    delivered = fields.Float(string='Geliefert gesamt', compute='_compute_figures', digits='Product Unit', help='Bestätigte Lieferantenzugänge minus Lieferantenretouren seit Auswertungsbeginn.')
    sold = fields.Float(string='Verkauft', compute='_compute_figures', digits='Product Unit', help='Bestätigte POS-Lagerabgänge minus POS-Rücknahmen. Bei Rezepten werden die Zutaten angezeigt.')
    correction = fields.Float(string='Korrekturen (+/-)', compute='_compute_figures', digits='Product Unit')
    other = fields.Float(string='Sonstige Bewegungen (+/-)', compute='_compute_figures', digits='Product Unit')
    difference = fields.Float(string='Differenz', compute='_compute_figures', digits='Product Unit')
    formula_error = fields.Char(string='Formelfehler', compute='_compute_figures')
    _unique_product_location = models.Constraint('UNIQUE(company_id, product_id, location_id)', 'Dieses Produkt ist an diesem Lagerort bereits erfasst (ggf. archiviert).')

    def _compute_receipt_input(self):
        for row in self:
            row.receipt_input = 0.0

    @api.model
    def _default_location(self):
        return self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id

    @api.constrains('product_id', 'location_id', 'company_id', 'formula', 'target_qty')
    def _check_configuration(self):
        for row in self:
            if row.location_id.usage != 'internal' or row.location_id.company_id != row.company_id:
                raise ValidationError('Bitte einen internen Lagerort derselben Firma auswählen.')
            if not row.product_id.is_storable:
                raise ValidationError('Beim Produkt muss die Bestandsverfolgung aktiviert sein.')
            if not math.isfinite(row.target_qty) or row.target_qty < 0:
                raise ValidationError('Der Sollbestand muss eine nichtnegative Zahl sein.')
            try:
                validate_formula(row.formula)
            except (ValueError, OverflowError) as exc:
                raise ValidationError(str(exc)) from exc

    def _quant_domain(self):
        self.ensure_one()
        return [('company_id', '=', self.company_id.id), ('product_id', '=', self.product_id.id), ('location_id', '=', self.location_id.id)]

    def _current_qty(self):
        self.ensure_one()
        values = self.env['stock.quant']._read_group(self._quant_domain(), [], ['quantity:sum'])
        return (values[0][0] or 0.0) if values else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        # Always capture the actual opening balance; no editable or invented baseline.
        rows = super().create(vals_list)
        now = fields.Datetime.now()
        for row in rows:
            row._capture_period(now)
        return rows

    def write(self, vals):
        if {'period_start', 'opening_qty', 'boundary_move_ids'} & vals.keys():
            raise UserError('Den Anfangsbestand bitte über „Neue Auswertung“ setzen.')
        for row in self:
            if any(key in vals and vals[key] != row[key].id for key in ('product_id', 'location_id', 'company_id')):
                raise UserError('Produkt, Lagerort und Firma sind nach Anlage fest. Bitte eine neue Inventarposition anlegen.')
        return super().write(vals)

    @api.depends('product_id', 'location_id', 'company_id', 'period_start', 'opening_qty', 'boundary_move_ids', 'target_qty', 'formula')
    def _compute_figures(self):
        # Exact location, not a subtree: avoids double counting between bar and main storage.
        # Grouped queries; one group per company/location/reporting period.
        groups = defaultdict(lambda: self.browse())
        for row in self:
            row.on_hand = row.delivered = row.sold = row.correction = row.other = row.difference = 0.0
            row.formula_error = False
            if row.product_id and row.location_id and row.company_id and row.period_start:
                key = (row.company_id.id, row.location_id.id, row.period_start)
                groups[key] |= row
        Quant = self.env['stock.quant']
        MoveLine = self.env['stock.move.line']
        for (company_id, location_id, start), rows in groups.items():
            product_ids = rows.product_id.ids
            stock = {p.id: qty or 0.0 for p, qty in Quant._read_group([
                ('company_id', '=', company_id), ('location_id', '=', location_id), ('product_id', 'in', product_ids)
            ], ['product_id'], ['quantity:sum'])}
            base = Domain([('state', '=', 'done'), ('company_id', '=', company_id), ('product_id', 'in', product_ids), ('move_id.date', '>=', start), ('move_id', 'not in', rows.boundary_move_ids.ids)])
            incoming = Domain([('location_dest_id', '=', location_id), ('location_id', '!=', location_id)])
            outgoing = Domain([('location_id', '=', location_id), ('location_dest_id', '!=', location_id)])
            pos = Domain.OR([Domain('move_id.picking_id.pos_session_id', '!=', False), Domain('move_id.picking_id.pos_order_id', '!=', False)])
            inventory = Domain('move_id.is_inventory', '=', True)
            def totals(extra):
                return {p.id: qty or 0.0 for p, qty in MoveLine._read_group(base & extra, ['product_id'], ['quantity_product_uom:sum'])}
            in_all, out_all = totals(incoming), totals(outgoing)
            in_pos, out_pos = totals(incoming & pos), totals(outgoing & pos)
            in_sup = totals(incoming & ~pos & ~inventory & Domain('location_id.usage', '=', 'supplier'))
            out_sup = totals(outgoing & ~pos & ~inventory & Domain('location_dest_id.usage', '=', 'supplier'))
            in_adj, out_adj = totals(incoming & inventory & ~pos), totals(outgoing & inventory & ~pos)
            for row in rows:
                pid = row.product_id.id
                row.on_hand = stock.get(pid, 0.0)
                row.delivered = in_sup.get(pid, 0.0) - out_sup.get(pid, 0.0)
                row.sold = out_pos.get(pid, 0.0) - in_pos.get(pid, 0.0)
                row.correction = in_adj.get(pid, 0.0) - out_adj.get(pid, 0.0)
                net = in_all.get(pid, 0.0) - out_all.get(pid, 0.0)
                row.other = net - row.delivered + row.sold - row.correction
                try:
                    row.difference = calculate(row.formula, dict(vorhanden=row.on_hand, geliefert=row.delivered, verkauft=row.sold, anfang=row.opening_qty, sollbestand=row.target_qty, korrektur=row.correction, sonstige=row.other))
                except (ValueError, ArithmeticError, TypeError) as exc:
                    row.formula_error = str(exc)

    def _capture_period(self, now):
        self.ensure_one()
        boundary = self.env['stock.move.line'].search([('company_id', '=', self.company_id.id), ('product_id', '=', self.product_id.id), ('state', '=', 'done'), ('move_id.date', '=', now), '|', ('location_id', '=', self.location_id.id), ('location_dest_id', '=', self.location_id.id)]).move_id
        super(GlInventoryLine, self).write({'period_start': now, 'opening_qty': self._current_qty(), 'boundary_move_ids': [(6, 0, boundary.ids)]})

    def _check_manager(self):
        if not self.env.user.has_group('stock.group_stock_manager'):
            raise UserError('Nur Lagerverantwortliche dürfen diese Einstellung ändern.')

    def action_reset_period(self):
        self._check_manager()
        self.check_access('write')
        now = fields.Datetime.now()
        for row in self:
            row._capture_period(now)
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _open_booking(self, mode):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': 'Anzahl aktualisieren' if mode == 'receipt' else 'Bestand korrigieren', 'res_model': 'gl.inventory.booking', 'view_mode': 'form', 'target': 'new', 'context': {'default_line_id': self.id, 'default_mode': mode, 'default_snapshot_qty': self._current_qty(), 'default_partner_id': self.supplier_id.id}}

    def action_inline_receive(self, qty, token):
        """Book one receipt in the caller's permissions; a repeated token is harmless."""
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('stock.group_stock_user') or not self.active or self.company_id not in self.env.companies:
            raise UserError('Für diese Inventarposition ist keine Warenbuchung erlaubt.')
        if isinstance(qty, bool) or not isinstance(qty, (int, float)) or not math.isfinite(qty) or not 0 < qty <= 1e12:
            raise ValidationError('Bitte eine gültige positive Liefermenge eingeben.')
        try:
            if not isinstance(token, str) or str(UUID(token)) != token:
                raise ValueError()
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValidationError('Ungültige Buchungskennung.') from exc
        # Serialize custom receipts for a row; the persistent unique token also protects retries.
        self.env.cr.execute('SELECT id FROM gl_inventory_line WHERE id = %s FOR UPDATE', [self.id])
        existing = self.env['stock.picking'].search([('gl_inventory_receipt_token', '=', token)], limit=1)
        if existing:
            moves = existing.move_ids
            if (existing.state != 'done' or existing.company_id != self.company_id
                    or existing.location_dest_id != self.location_id or len(moves) != 1
                    or moves.product_id != self.product_id or moves.product_uom_qty != qty):
                raise UserError('Diese Buchungskennung gehört zu einer anderen Lieferung.')
            return True
        wizard = self.env['gl.inventory.booking'].create({
            'line_id': self.id, 'mode': 'receipt', 'qty': qty,
            'partner_id': self.supplier_id.id, 'receipt_token': token,
        })
        wizard.action_apply()
        return True

    def action_assign_supplier(self):
        self._check_manager()
        self.check_access('write')
        if not self:
            raise UserError('Bitte mindestens eine Inventarposition auswählen.')
        return {'type': 'ir.actions.act_window', 'name': 'Lieferant zuweisen',
                'res_model': 'gl.inventory.supplier.assign', 'view_mode': 'form',
                'target': 'new', 'context': {'default_line_ids': [(6, 0, self.ids)]}}

    def action_receive(self):
        return self._open_booking('receipt')

    def action_correct(self):
        return self._open_booking('delta')

    def action_history(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': 'Lagerbewegungen', 'res_model': 'stock.move.line', 'view_mode': 'list,form', 'domain': [('state', '=', 'done'), ('company_id', '=', self.company_id.id), ('product_id', '=', self.product_id.id), '|', ('location_id', '=', self.location_id.id), ('location_dest_id', '=', self.location_id.id)], 'context': {'create': False, 'edit': False, 'delete': False}}

    def action_refresh(self):
        return {'type': 'ir.actions.client', 'tag': 'reload'}
