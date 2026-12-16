from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare

from .inventory import MODULE


class Company(models.Model):
    _inherit = 'res.company'

    gl_equipment_stock_location_id = fields.Many2one(
        'stock.location', string='GL Inventar: Odoo-Lagerort',
        domain="[('usage','=','internal'),('company_id','=',id)]",
        help='Leer: Hauptlager des ersten Warenlagers der Firma. Nur dort werden GL-Bestandskorrekturen gebucht.')

    @api.constrains('gl_equipment_stock_location_id')
    def _gl_check_location(self):
        for company in self:
            loc = company.gl_equipment_stock_location_id
            if loc and (loc.company_id != company or loc.usage != 'internal' or not loc.active):
                raise ValidationError(_('Bitte einen aktiven internen Lagerort derselben Firma wählen.'))


class Item(models.Model):
    _inherit = 'gl.equipment.item'

    product_id = fields.Many2one('product.product', string='Odoo-Produkt',
        check_company=True, ondelete='restrict', index=True, copy=False,
        domain="[('is_storable','=',True),('tracking','in',['none','serial']), '|',('company_id','=',False),('company_id','=',company_id)]",
        help='Ein aktiver Gegenstand entspricht einer Einheit des verknüpften Odoo-Produkts. Bei Seriennummernverfolgung wird der eindeutige Inventarcode verwendet.')
    product_item_count = fields.Integer('GL Inventaranzahl', compute='_gl_compute_counts')
    product_stock_qty = fields.Float('Odoo Bestand (Firma)', compute='_gl_compute_counts', digits='Product Unit')

    @api.depends('product_id','company_id','active')
    def _gl_compute_counts(self):
        counts = {}
        for item in self:
            key = (item.company_id.id, item.product_id.id)
            if item.product_id and key not in counts:
                domain = [('company_id','=',key[0]),('product_id','=',key[1]),('active','=',True)]
                count = self.sudo().with_context(active_test=False).search_count(domain)
                qty = item.product_id.with_company(item.company_id).sudo().with_context(
                    allowed_company_ids=[key[0]], warehouse_id=False, location=False, lot_id=False,
                    owner_id=False, package_id=False, from_date=False, to_date=False).qty_available
                counts[key] = (count, qty)
            item.product_item_count, item.product_stock_qty = counts.get(key, (0, 0.0))

    def _gl_validate_product(self, product, company, *, allow_inactive=False):
        if not product:
            return
        product.check_access('read')
        if product.company_id and product.company_id != company:
            raise ValidationError(_('Das Produkt gehört zu einer anderen Firma.'))
        if not product.is_storable or product.tracking not in ('none', 'serial'):
            raise ValidationError(_('Nur Waren mit Bestandsverfolgung (ohne Chargen oder mit eindeutiger Seriennummer) sind zulässig.'))
        if not allow_inactive and not product.active:
            raise ValidationError(_('Das Produkt ist archiviert.'))
        if product.uom_id != self.env.ref('uom.product_uom_unit'):
            raise ValidationError(_('Für Inventargegenstände muss die Lagereinheit des Produkts „Stück / Units“ sein.'))

    def _gl_lock_companies(self, company_ids):
        # A real row update serializes our stock adjustments even under repeatable-read.
        # Odoo retries serialization failures. No application data is changed.
        ids = sorted(set(company_ids))
        for company_id in ids:
            self.env.cr.execute('UPDATE res_company SET write_date = write_date WHERE id = %s', [company_id])

    def _gl_pairs(self):
        return {(r.company_id.id, r.product_id.id) for r in self if r.product_id and r.active}

    def _gl_snapshot(self, pairs):
        result = {key: set() for key in pairs}
        if not pairs:
            return result
        self.flush_model(['company_id', 'product_id', 'active', 'barcode'])
        rows = self.sudo().with_context(active_test=False).search([
            ('active','=',True), ('company_id','in',list({c for c,p in pairs})),
            ('product_id','in',list({p for c,p in pairs}))])
        for item in rows:
            key = (item.company_id.id, item.product_id.id)
            if key in result:
                result[key].add(item.barcode)
        return result

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(['company_id', 'product_id', 'active'])
        linked = [v for v in vals_list if v.get('product_id', defaults.get('product_id'))]
        if not linked:
            return super().create(vals_list)
        self.check_access('create')
        pairs = set()
        for v in linked:
            company = self.env['res.company'].browse(v.get('company_id', defaults.get('company_id') or self.env.company.id))
            if company not in self.env.companies:
                raise AccessError(_('Keine Berechtigung für diese Firma.'))
            product = self.env['product.product'].browse(v.get('product_id', defaults.get('product_id')))
            self._gl_validate_product(product, company)
            pairs.add((company.id, product.id))
        self._gl_lock_companies(c for c,p in pairs)
        before = self._gl_snapshot(pairs)
        records = super().create(vals_list)
        self._gl_apply_changes(before, self._gl_snapshot(pairs))
        return records

    def write(self, vals):
        if not {'product_id', 'active'}.intersection(vals):
            return super().write(vals)
        self.check_access('write')
        old = self._gl_pairs()
        pairs = old.copy()
        for item in self:
            product = self.env['product.product'].browse(vals['product_id']) if 'product_id' in vals else item.product_id
            if product:
                self._gl_validate_product(product, item.company_id,
                    allow_inactive=(product == item.product_id and not vals.get('active', item.active)))
                pairs.add((item.company_id.id, product.id))
        if not pairs:
            return super().write(vals)
        self._gl_lock_companies(c for c,p in pairs)
        before = self._gl_snapshot(pairs)
        result = super().write(vals)
        self._gl_apply_changes(before, self._gl_snapshot(pairs))
        return result

    def _gl_apply_changes(self, before, after):
        for key in sorted(after):
            if before[key] != after[key]:
                self._gl_sync_stock(key, before[key], after[key])
        self.invalidate_model(['product_item_count','product_stock_qty'])

    def _gl_stock_location(self, company):
        location = company.sudo().gl_equipment_stock_location_id
        if not location:
            location = self.env['stock.warehouse'].sudo().with_company(company).search([
                ('company_id','=',company.id)], order='id', limit=1).lot_stock_id
        if not location or not location.active or location.usage != 'internal' or location.company_id != company:
            raise UserError(_('Kein gültiger interner Odoo-Lagerort für %s vorhanden.') % company.display_name)
        return location

    def _gl_sync_stock(self, key, before, after, *, force=False):
        company_id, product_id = key
        company = self.env['res.company'].browse(company_id)
        product = self.env['product.product'].browse(product_id)
        self._gl_validate_product(product, company, allow_inactive=True)
        location = self._gl_stock_location(company)
        # Only this narrowly scoped operation is elevated; item ACLs and company/product
        # access have already been checked. The stock move uses native inventory APIs.
        Quant = self.env['stock.quant'].sudo().with_company(company).with_context(
            {}, allowed_company_ids=[company.id], inventory_mode=True,
            inventory_name='GL Inventar – Gegenstandszählung (Benutzer %s)' % self.env.uid)
        all_quants = Quant.search([('product_id','=',product.id),
            ('location_id.usage','in',['internal','transit']),
            ('location_id.company_id','in',[company.id,False])])
        compare = lambda a,b: float_compare(a,b,precision_rounding=product.uom_id.rounding)
        relevant = all_quants.filtered(lambda q: compare(q.quantity,0) or compare(q.reserved_quantity,0) or q.inventory_quantity_set)
        if relevant.filtered(lambda q: q.location_id != location or q.owner_id or q.package_id):
            raise UserError(_('Bestandskonflikt für %s: Bestand, Reservierungen oder offene Zählung an einem anderen Lagerort, in einem Paket oder bei einem Eigentümer. Bitte zuerst im Odoo-Lager klären. GL-Ziel: %s.') % (product.display_name, location.complete_name))
        quants = all_quants.filtered(lambda q: q.location_id == location and not q.owner_id and not q.package_id)
        grouped = defaultdict(lambda: Quant.browse())
        serial = product.tracking == 'serial'
        for quant in quants:
            if serial and not quant.lot_id and (compare(quant.quantity,0) or compare(quant.reserved_quantity,0) or quant.inventory_quantity_set):
                raise UserError(_('Seriennummernbestand ohne Seriennummer bei %s. Bitte zuerst korrigieren.') % product.display_name)
            if not serial and quant.lot_id and (compare(quant.quantity,0) or compare(quant.reserved_quantity,0) or quant.inventory_quantity_set):
                raise UserError(_('Unzulässiger Chargenbestand bei %s.') % product.display_name)
            if bool(quant.lot_id) == serial:
                grouped[quant.lot_id.name if serial else False] |= quant
        actual = {name: sum(qs.mapped('quantity')) for name,qs in grouped.items()}
        expected = ({code:1 for code in before} if serial else {False:len(before)})
        desired = ({code:1 for code in after} if serial else {False:len(after)})
        names = set(actual) | set(expected) | set(desired)
        def matches(target):
            return all(not compare(actual.get(name,0),target.get(name,0)) for name in names)
        if matches(desired):
            return  # Already booked in Odoo: adopt, never count twice.
        if not force and not matches(expected):
            raise UserError(_('Bestandskonflikt für %s: Odoo-Bestand %s, bisherige GL-Anzahl %s, neue GL-Anzahl %s. Bitte vorhandene Gegenstände gemeinsam zuweisen oder die Differenz im Odoo-Lager klären. Seriennummern müssen den Inventarcodes entsprechen.') % (product.display_name, sum(actual.values()), len(before), len(after)))
        Lot = self.env['stock.lot'].sudo().with_company(company).with_context({}, allowed_company_ids=[company.id])
        pending = Quant.browse()
        for name in sorted(names, key=lambda x: str(x)):
            target = desired.get(name,0)
            if not compare(actual.get(name,0),target):
                continue
            qs = grouped[name]
            if len(qs) > 1:
                raise UserError(_('Mehrere Bestandsdatensätze für %s; bitte im Odoo-Lager bereinigen.') % product.display_name)
            if qs and (qs.inventory_quantity_set or compare(qs.reserved_quantity,target)>0):
                raise UserError(_('Offene Inventurzählung oder Reservierung verhindert die Korrektur von %s.') % product.display_name)
            if not qs:
                values = {'product_id':product.id,'location_id':location.id,'inventory_quantity':target}
                if serial:
                    lot = Lot.search([('product_id','=',product.id),('name','=',name),('company_id','in',[company.id,False])],limit=1)
                    if not lot:
                        lot = Lot.create({'product_id':product.id,'name':name,'company_id':company.id})
                    values['lot_id'] = lot.id
                qs = Quant.create(values)
            else:
                qs.inventory_quantity = target
            pending |= qs
        if pending:
            outcome = pending.action_apply_inventory()
            if isinstance(outcome, dict):
                raise UserError(_('Odoo meldet einen Inventurkonflikt. Bitte erneut versuchen oder den Lagerbestand prüfen.'))
            Quant.flush_model(['quantity','reserved_quantity'])
            # Re-read native quants after the inventory moves have been completed.
            Quant.invalidate_model(['quantity'])
            for name in names:
                domain = [('product_id','=',product.id),('location_id','=',location.id),('owner_id','=',False),('package_id','=',False)]
                domain.append(('lot_id.name','=',name) if serial else ('lot_id','=',False))
                if compare(sum(Quant.search(domain).mapped('quantity')),desired.get(name,0)):
                    raise UserError(_('Odoo-Bestandskorrektur konnte nicht vollständig durchgeführt werden. Keine Änderung wurde gespeichert.'))

    def action_bulk_product(self):
        if not self.env.user.has_group(MODULE+'.group_manager'):
            raise AccessError(_('Nur die Inventarverwaltung darf Sammelzuweisungen durchführen.'))
        self.check_access('write')
        return {'type':'ir.actions.act_window','name':'Odoo-Produkt zuweisen','res_model':'gl.equipment.bulk.product','view_mode':'form','target':'new','context':dict(self.env.context,default_item_ids=[(6,0,self.ids)])}

    def action_stock_reconcile(self):
        if not self.env.user.has_group(MODULE+'.group_manager'):
            raise AccessError(_('Nur die Inventarverwaltung darf Bestandskorrekturen durchführen.'))
        self.check_access('write')
        pairs = {(r.company_id.id,r.product_id.id) for r in self if r.product_id}
        self._gl_lock_companies(c for c,p in pairs)
        snapshot = self._gl_snapshot(pairs)
        for key,codes in sorted(snapshot.items()):
            self._gl_sync_stock(key,codes,codes,force=True)
        self.invalidate_model(['product_item_count','product_stock_qty'])
        return {'type':'ir.actions.client','tag':'reload'}


class BulkProduct(models.TransientModel):
    _name = 'gl.equipment.bulk.product'
    _description = 'Odoo-Produkt mehreren Gegenständen zuweisen'

    item_ids = fields.Many2many('gl.equipment.item', required=True, string='Gegenstände')
    product_id = fields.Many2one('product.product', string='Odoo-Produkt', domain="[('is_storable','=',True),('tracking','in',['none','serial'])]")

    def action_apply(self):
        self.ensure_one()
        if not self.env.user.has_group(MODULE+'.group_manager'):
            raise AccessError(_('Keine Berechtigung zur Sammelzuweisung.'))
        self.item_ids.write({'product_id':self.product_id.id or False})
        return {'type':'ir.actions.act_window_close'}
