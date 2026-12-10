from uuid import uuid4
from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError, ValidationError
from ..models.consumption import token_check

@tagged('post_install','-at_install')
class TestConsumption(TransactionCase):
    def setUp(self):
        super().setUp()
        company=self.env.company
        pos=self.env['pos.config'].search([('company_id','=',company.id)],limit=1)
        if not pos:
            self.skipTest('Test benötigt eine POS-Konfiguration mit Buchhaltungsplan.')
        wh=self.env['stock.warehouse'].search([('company_id','=',company.id)],limit=1)
        dest=self.env['stock.location'].create({'name':'GL Test Eigenverbrauch','usage':'inventory','company_id':company.id})
        cat=self.env['pos.category'].create({'name':'GL Test Getränke'})
        pos.limit_categories=False
        self.product=self.env['product.product'].create({'name':'GL Test Spezi','type':'consu','is_storable':True,'available_in_pos':True,'sale_ok':True,'pos_categ_ids':[Command.set(cat.ids)],'list_price':4,'standard_price':1.2})
        self.config=self.env['gl.consume.config'].create({'pos_id':pos.id,'source_id':wh.lot_stock_id.id,'internal_id':dest.id,'category_ids':[Command.set(cat.ids)]})
        self.row=self.env['gl.inventory.line'].create({'product_id':self.product.id,'location_id':wh.lot_stock_id.id})
        self.row.action_inline_receive(10,str(uuid4()))
        self.project=self.env['project.project'].create({'name':'GL Test Business'})

    def test_internal_retry(self):
        token=str(uuid4()); before=self.row._current_qty()
        log=self.config._take(self.product,token)
        self.assertEqual(self.config._take(self.product,token),log)
        self.assertAlmostEqual(self.row._current_qty(),before-1)
        self.assertAlmostEqual(log.cost,1.2)
        self.assertTrue(all(m.state=='done' for m in log.move_ids))
        with self.assertRaises(ValidationError): token_check('invalid')

    def test_flat_close(self):
        e=self.env['gl.consume.event'].create({'project_id':self.project.id,'config_id':self.config.id,'mode':'flat','persons':10,'flat_price':20})
        e.action_start(); before=self.row._current_qty(); token=str(uuid4())
        e._tap(self.product,1,token);e._tap(self.product,1,token);e._tap(self.product,1,str(uuid4()));e._tap(self.product,-1,str(uuid4()))
        self.assertEqual(e.line_ids.qty,1)
        self.assertEqual(self.row._current_qty(),before)
        e.action_close(); e.action_close()
        self.assertEqual(self.row._current_qty(),before-1)
        self.assertEqual(e.flat_total,200)
        self.assertFalse(e.invoice_id)
        with self.assertRaises(UserError): e.action_transfer()
        with self.assertRaises(UserError): e._tap(self.product,1,str(uuid4()))
