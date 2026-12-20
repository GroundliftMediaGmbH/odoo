from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError, ValidationError


@tagged('post_install', '-at_install')
class TestProductStock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Item = cls.env['gl.equipment.item']
        cls.Product = cls.env['product.product']
        cls.company = cls.env.company
        cls.location = cls.Item._gl_stock_location(cls.company)
        cls.unit = cls.env.ref('uom.product_uom_unit')

    def product(self, name='XLR 3m', tracking='none'):
        return self.Product.create({'name':name,'type':'consu','is_storable':True,
                                    'tracking':tracking,'uom_id':self.unit.id})

    def item(self, code, product=None):
        return self.Item.create({'name':'XLR 3m','barcode':code,'product_id':product.id if product else False})

    def qty(self, product):
        self.env.flush_all()
        product.invalidate_recordset(['qty_available'])
        return product.with_context(location=self.location.id).qty_available

    def seed(self, product, qty):
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id':product.id,'location_id':self.location.id,'inventory_quantity':qty})
        quant.action_apply_inventory()

    def test_create_archive_restore_reassign(self):
        p = self.product(); p2 = self.product('XLR 5m')
        a = self.item('GL-STOCK-001',p); b = self.item('GL-STOCK-002',p)
        self.assertEqual(self.qty(p),2)
        b.write({'serial':'manufacturer 2','kind':'fixed'})
        self.assertEqual(self.qty(p),2)
        b.write({'active':False}); self.assertEqual(self.qty(p),1)
        b.write({'active':True}); self.assertEqual(self.qty(p),2)
        b.write({'product_id':p2.id}); self.assertEqual(self.qty(p),1); self.assertEqual(self.qty(p2),1)
        b.write({'product_id':False}); self.assertEqual(self.qty(p2),0)

    def test_adopt_existing_count_without_double_booking(self):
        p = self.product(); self.seed(p,2)
        a = self.item('GL-STOCK-003'); b = self.item('GL-STOCK-004')
        with self.assertRaises(UserError), self.env.cr.savepoint():
            a.write({'product_id':p.id})
        self.assertFalse(a.product_id)
        (a|b).write({'product_id':p.id})
        self.assertEqual(self.qty(p),2)
        self.assertEqual(a.product_item_count,2)

    def test_serial_tracking(self):
        p = self.product(tracking='serial')
        a = self.item('GL-STOCK-SERIAL-1',p); b = self.item('GL-STOCK-SERIAL-2',p)
        self.assertEqual(self.qty(p),2)
        quants = self.env['stock.quant'].search([('product_id','=',p.id),('location_id','=',self.location.id),('quantity','>',0)])
        self.assertEqual(set(quants.lot_id.mapped('name')), {a.barcode,b.barcode})
        a.write({'active':False}); self.assertEqual(self.qty(p),1)
        a.write({'active':True}); self.assertEqual(self.qty(p),2)

    def test_invalid_product(self):
        p = self.product(tracking='lot')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.item('GL-STOCK-LOT',p)

    def test_conflict_after_external_stock_change(self):
        p = self.product(); a = self.item('GL-STOCK-005',p)
        self.seed(p,3)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.item('GL-STOCK-006',p)
        self.assertEqual(self.qty(p),3)
        self.assertEqual(a.product_item_count,1)
        a.action_stock_reconcile()
        self.assertEqual(self.qty(p),1)
