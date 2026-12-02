from uuid import uuid4

from odoo.tests import TransactionCase, tagged
from odoo.exceptions import ValidationError
from ..models.formula import calculate, validate_formula


@tagged('post_install', '-at_install')
class TestGlInventory(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.product = cls.env['product.product'].create({'name': 'GL Inventory test drink', 'type': 'consu', 'is_storable': True})
        cls.row = cls.env['gl.inventory.line'].create({'product_id': cls.product.id, 'location_id': cls.warehouse.lot_stock_id.id, 'target_qty': 30})

    def _book(self, mode, qty):
        wizard = self.env['gl.inventory.booking'].create({'line_id': self.row.id, 'mode': mode, 'qty': qty, 'snapshot_qty': self.row._current_qty(), 'reason': 'Test'})
        wizard.action_apply()
        self.row.invalidate_recordset()
        return wizard

    def test_receipt_and_corrections(self):
        wizard = self._book('receipt', 24)
        self.assertAlmostEqual(self.row._current_qty(), 24)
        self.assertAlmostEqual(self.row.delivered, 24)
        self.assertAlmostEqual(self.row.difference, 6)
        wizard.action_apply()  # repeated action cannot post twice
        self.assertAlmostEqual(self.row._current_qty(), 24)
        self._book('delta', -2)
        self.assertAlmostEqual(self.row._current_qty(), 22)
        self.assertAlmostEqual(self.row.correction, -2)
        self._book('count', 20)
        self.assertAlmostEqual(self.row.on_hand, 20)
        self.assertAlmostEqual(self.row.correction, -4)
        self.row.action_reset_period()
        self.assertAlmostEqual(self.row.opening_qty, 20)
        self.assertAlmostEqual(self.row.delivered, 0)
        self.assertAlmostEqual(self.row.correction, 0)

    def test_formula(self):
        self.assertEqual(calculate('max(0, sollbestand - vorhanden)', {'sollbestand': 50, 'vorhanden': 24}), 26)
        for formula in ('__import__("os")', 'vorhanden.__class__', '2**9999', '[1,2]', 'unknown'):
            with self.assertRaises(ValueError):
                validate_formula(formula)
        with self.assertRaises(ValidationError):
            self.row.formula = 'unbekannt'

    def test_inline_receipt_and_supplier(self):
        supplier = self.env['res.partner'].create({'name': 'GL Test Supplier'})
        assignment = self.env['gl.inventory.supplier.assign'].create({
            'line_ids': [(6, 0, self.row.ids)], 'supplier_id': supplier.id,
        })
        assignment.action_apply()
        self.assertEqual(self.row.supplier_id, supplier)
        before = self.row._current_qty()
        delivered_before = self.row.delivered
        token = str(uuid4())
        self.assertTrue(self.row.action_inline_receive(12, token))
        self.row.invalidate_recordset()
        self.assertAlmostEqual(self.row.on_hand, before + 12)
        self.assertAlmostEqual(self.row.delivered, delivered_before + 12)
        self.assertEqual(self.row.receipt_input, 0)
        picking = self.env['stock.picking'].search([('gl_inventory_receipt_token', '=', token)])
        self.assertEqual(len(picking), 1)
        self.assertEqual(picking.partner_id, supplier)
        self.assertEqual(picking.state, 'done')
        self.assertTrue(self.row.action_inline_receive(12, token))
        self.assertAlmostEqual(self.row._current_qty(), before + 12)
        self.row.action_inline_receive(4, str(uuid4()))
        self.assertAlmostEqual(self.row._current_qty(), before + 16)
        for invalid in (0, -1, True, '12'):
            with self.assertRaises(ValidationError):
                self.row.action_inline_receive(invalid, str(uuid4()))
        self.assertAlmostEqual(self.row._current_qty(), before + 16)
