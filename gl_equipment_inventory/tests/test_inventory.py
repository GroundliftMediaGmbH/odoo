from odoo.tests import TransactionCase, tagged
from odoo.exceptions import AccessError, ValidationError
from psycopg2 import IntegrityError


@tagged('post_install', '-at_install')
class TestEquipment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Item = cls.env['gl.equipment.item']
        cls.Location = cls.env['gl.equipment.location']
        cls.Test = cls.env['gl.equipment.inspection']
        cls.storage = cls.Location.create({'name':'Regal A','kind':'storage'})
        cls.fixed = cls.Location.create({'name':'Regie Rack','kind':'fixed'})
        cls.inspector = cls.env['res.users'].with_context(no_reset_password=True).create({'name':'GL Test Prüfer','login':'gl_test_inspector','group_ids':[(6,0,[cls.env.ref('base.group_user').id,cls.env.ref('gl_equipment_inventory.group_inspector').id])]})

    def item(self, code, electrical=False):
        return self.Item.create({'name':'XLR 3m','barcode':code,'location_id':self.storage.id,'electrical':electrical})

    def test_move_and_bulk(self):
        a=self.item('GL-001'); b=self.item('GL-002')
        (a|b).write({'location_id':self.fixed.id})
        self.assertEqual(a.kind,'fixed'); self.assertEqual(b.location_id,self.fixed)
        a.write({'kind':'storage'})
        self.assertFalse(a.location_id)
        self.assertEqual(b.kind,'fixed')

    def test_codes_unique_across_types(self):
        a=self.item('GL-003',True)
        with self.assertRaises((IntegrityError,ValidationError)), self.env.cr.savepoint():
            self.Test.create({'item_id':a.id,'barcode':'GL-003','standard':'Testnorm','protection':'I','device':'Prüfgerät'})
        with self.assertRaises(ValidationError):
            a.write({'barcode':'CHANGED'})

    def test_finalize_and_history(self):
        a=self.item('GL-004',True)
        p=self.Test.with_user(self.inspector).create({'item_id':a.id,'barcode':'TEST-004','standard':'DIN EN 50699','protection':'I','device':'Meter A','calibration':'2026','site':'Regal A','test_date':'2025-01-01','next_due':'2027-01-01','visual':'ok','functional':'ok','result':'ok','line_ids':[(0,0,{'metric':'RPE','reading':'0,1','unit':'Ω','limit':'≤ 0,3','method':'200 mA','result':'ok'})]})
        p.action_finalize()
        self.assertEqual(p.state,'done'); self.assertEqual(a.inspection_status,'ok')
        self.assertEqual(p.inspector_id,self.inspector)
        with self.assertRaises(AccessError): p.write({'notes':'changed'})
        with self.assertRaises(AccessError): p.line_ids.write({'reading':'0'})
        with self.assertRaises(AccessError): p.line_ids.unlink()
        with self.assertRaises(ValidationError): a.write({'electrical':False})

    def test_incomplete_cannot_finalize(self):
        a=self.item('GL-005',True)
        p=self.Test.with_user(self.inspector).create({'item_id':a.id,'standard':'Testnorm','protection':'I','device':'Meter A','line_ids':[(0,0,{'metric':'RPE'})]})
        with self.assertRaises(ValidationError): p.action_finalize()

    def test_system_admin_inherits_all_equipment_roles(self):
        Users = self.env['res.users'].with_context(no_reset_password=True)
        admin = Users.create({
            'name': 'GL System Admin Test', 'login': 'gl_test_system_admin',
            'group_ids': [(6, 0, [self.env.ref('base.group_system').id])],
        })
        for role in ('kiosk', 'employee', 'manager', 'inspector'):
            self.assertTrue(admin.has_group('gl_equipment_inventory.group_' + role), role)
        self.assertIn(self.env.ref('gl_equipment_inventory.menu_root').id,
                      self.env['ir.ui.menu'].with_user(admin)._visible_menu_ids())
        location = self.Location.with_user(admin).create({'name': 'Admin Regal', 'kind': 'storage'})
        location.write({'notes': 'Admin darf Standort bearbeiten'})
        item = self.Item.with_user(admin).create({'name': 'Admin Gerät', 'barcode': 'GL-ADMIN-001', 'location_id': location.id, 'electrical': True})
        self.Test.with_user(admin).create({'item_id': item.id, 'standard': 'Testnorm', 'protection': 'I', 'device': 'Testgerät'})
        ordinary = Users.create({
            'name': 'GL Ordinary Test', 'login': 'gl_test_ordinary',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        for role in ('kiosk', 'employee', 'manager', 'inspector'):
            self.assertFalse(ordinary.has_group('gl_equipment_inventory.group_' + role), role)
        ordinary.write({'group_ids': [(4, self.env.ref('base.group_system').id)]})
        for role in ('kiosk', 'employee', 'manager', 'inspector'):
            self.assertTrue(ordinary.has_group('gl_equipment_inventory.group_' + role), role)

    def test_device_dguv_code_at_creation_and_later(self):
        item = self.Item.create({'name':'Kabel', 'barcode':'000123', 'dguv_barcode':'  000456  '})
        self.assertTrue(item.electrical)
        self.assertEqual(item.dguv_barcode, '000456')
        self.assertFalse(item.inspection_ids)
        self.assertEqual(item.inspection_status, 'none')
        registry = self.env['gl.equipment.identifier'].sudo()
        for code in ('000123', '000456'):
            self.assertEqual(registry.search([('code','=',code)]).item_id, item)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            item.write({'dguv_barcode':'different'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            item.write({'electrical':False})
        later = self.item('GL-LATER')
        later.write({'dguv_barcode':'GL-LATER-DGUV'})
        self.assertTrue(later.electrical)
        self.assertEqual(registry.search([('code','=','GL-LATER-DGUV')]).item_id, later)
        later.write({'dguv_barcode':'GL-LATER-DGUV'})
        self.assertEqual(registry.search_count([('code','=','GL-LATER-DGUV')]), 1)

    def test_device_dguv_code_collisions(self):
        item = self.Item.create({'name':'Kabel', 'barcode':'GL-DUAL-A', 'dguv_barcode':'GL-DUAL-B'})
        for vals in ({'barcode':'GL-DUAL-B'}, {'barcode':'GL-DUAL-C','dguv_barcode':'GL-DUAL-A'},
                     {'barcode':'GL-DUAL-C','dguv_barcode':'GL-DUAL-C'}):
            with self.assertRaises((ValidationError, IntegrityError)), self.env.cr.savepoint():
                self.Item.create(dict(vals,name='Duplikat'))
        with self.assertRaises((ValidationError, IntegrityError)), self.env.cr.savepoint():
            self.Test.create({'item_id':item.id, 'barcode':'GL-DUAL-B','standard':'Testnorm','protection':'I','device':'Prüfgerät'})
        p = self.Test.create({'item_id':item.id,'barcode':'GL-DUAL-P','standard':'Testnorm','protection':'I','device':'Prüfgerät'})
        later = self.item('GL-DUAL-D')
        with self.assertRaises((ValidationError, IntegrityError)), self.env.cr.savepoint():
            later.write({'dguv_barcode':p.barcode})
        self.assertFalse(later.dguv_barcode)
