import json
from lxml import html
from odoo.tests import HttpCase, tagged
from ..controllers.portal import render_shell


@tagged('post_install', '-at_install')
class TestEquipmentPortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for login, group in [('gl_http_admin', 'base.group_system'),
                             ('gl_http_kiosk', 'gl_equipment_inventory.group_kiosk'),
                             ('gl_http_other', 'base.group_user')]:
            cls.env['res.users'].with_context(no_reset_password=True).create({
                'name': login, 'login': login, 'password': login,
                'group_ids': [(6, 0, [cls.env.ref('base.group_user').id,
                                      cls.env.ref(group).id])],
            })

    def test_shell_escape(self):
        token = '\"<&\'test'
        root = html.fromstring(render_shell(token, False, True, False)).get_element_by_id('app')
        self.assertEqual(root.get('data-csrf'), token)
        self.assertEqual(root.get('data-edit'), '0')
        self.assertEqual(root.get('data-test'), '1')
        self.assertEqual(root.get('data-manage'), '0')

    def _check_home(self, login, expected):
        self.authenticate(login, login)
        response = self.url_open('/gl-inventar')
        self.assertEqual(response.status_code, 200)
        self.assertIn('noindex', response.headers['X-Robots-Tag'])
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertTrue(response.text.startswith('<!DOCTYPE html>'))
        root = html.fromstring(response.text).get_element_by_id('app')
        self.assertEqual([root.get('data-' + k) for k in ('edit', 'test', 'manage')], expected)
        token = root.get('data-csrf')
        self.assertTrue(token)
        api = self.url_open('/gl-inventar/api', data={
            'csrf_token': token, 'action': 'lookup', 'payload': '{"code":"GL-HTTP-UNKNOWN"}',
        })
        self.assertEqual(api.status_code, 200)
        self.assertTrue(api.json()['ok'])

    def test_admin_home(self):
        self._check_home('gl_http_admin', ['1', '1', '1'])

    def test_kiosk_home(self):
        self._check_home('gl_http_kiosk', ['0', '0', '0'])

    def test_unauthorized_home(self):
        self.authenticate('gl_http_other', 'gl_http_other')
        self.assertEqual(self.url_open('/gl-inventar').status_code, 403)

    def test_two_codes_mobile_save_and_lookup(self):
        self.authenticate('gl_http_admin', 'gl_http_admin')
        root = html.fromstring(self.url_open('/gl-inventar').text).get_element_by_id('app')
        token = root.get('data-csrf')
        def call(action, payload):
            response = self.url_open('/gl-inventar/api', data={
                'csrf_token':token,'action':action,'payload':json.dumps(payload)})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.json()['ok'])
            return response.json()['data']
        item = call('save_item', {'name':'HTTP Kabel','barcode':'GL-HTTP-INV',
                                 'dguv_barcode':'GL-HTTP-DGUV','kind':'storage'})
        self.assertTrue(item['electrical'])
        self.assertEqual(item['status'],'none')
        self.assertEqual(item['dguv_barcode'],'GL-HTTP-DGUV')
        self.assertFalse(item['last_seen'])
        self.assertFalse(call('item',{'id':item['id']})['last_seen'])
        for code in ('GL-HTTP-INV','GL-HTTP-DGUV'):
            found = call('lookup',{'code':code})
            self.assertEqual(found['id'],item['id'])
            self.assertTrue(found['last_seen'])
            self.assertNotIn('matched_test',found)
        self.assertEqual(call('search',{'q':'GL-HTTP-DGUV'})[0]['id'],item['id'])
        self.assertEqual(call('history',{'id':item['id']}),[])

    def test_product_search_discloses_ineligible_products(self):
        Product = self.env['product.product']
        unit = self.env.ref('uom.product_uom_unit')
        tracked = Product.create({'name':'GLHTTP XLR Kabel 3m', 'type':'consu',
                                  'is_storable':True, 'tracking':'none', 'uom_id':unit.id,
                                  'default_code':'GLHTTP-XLR-3M', 'barcode':'GLHTTP-987654321'})
        untracked = Product.create({'name':'GLHTTP XLR Kabel 5m', 'type':'consu',
                                    'is_storable':False, 'uom_id':unit.id})
        service = Product.create({'name':'GLHTTP XLR Service', 'type':'service', 'uom_id':unit.id})
        archived = Product.create({'name':'GLHTTP XLR Alt', 'type':'consu', 'uom_id':unit.id})
        archived.active = False
        self.authenticate('gl_http_admin', 'gl_http_admin')
        token = html.fromstring(self.url_open('/gl-inventar').text).get_element_by_id('app').get('data-csrf')
        def search(q):
            res = self.url_open('/gl-inventar/api', data={'csrf_token':token,
                'action':'products','payload':json.dumps({'q':q})})
            self.assertEqual(res.status_code, 200, res.text)
            self.assertTrue(res.json()['ok'])
            return {r['id']:r for r in res.json()['data']['rows']}
        rows = search('GLHTTP XLR')
        self.assertTrue(rows[tracked.id]['eligible'])
        self.assertFalse(rows[untracked.id]['eligible'])
        self.assertIn('aktiviert', rows[untracked.id]['reason'])
        self.assertFalse(rows[service.id]['eligible'])
        self.assertNotIn(archived.id, rows)
        for q in ('GLHTTP-XLR-3M', 'GLHTTP-987654321', '987654', 'XLR 3m GLHTTP'):
            self.assertIn(tracked.id, search(q))

    def test_kiosk_updates_last_seen_without_write_right(self):
        item=self.env['gl.equipment.item'].create({'name':'Kiosk Last Seen','barcode':'GL-HTTP-SEEN','dguv_barcode':'GL-HTTP-SEEN-DGUV'})
        self.authenticate('gl_http_kiosk','gl_http_kiosk')
        token=html.fromstring(self.url_open('/gl-inventar').text).get_element_by_id('app').get('data-csrf')
        def lookup(code):
            res=self.url_open('/gl-inventar/api',data={'csrf_token':token,'action':'lookup','payload':json.dumps({'code':code})})
            self.assertEqual(res.status_code,200,res.text)
            return res.json()['data']
        for code in ('GL-HTTP-SEEN','GL-HTTP-SEEN-DGUV'):
            self.assertTrue(lookup(code)['last_seen'])
        self.assertIsNone(lookup('GL-HTTP-NONEXISTENT'))
        denied=self.url_open('/gl-inventar/api',data={'csrf_token':token,'action':'save_item','payload':json.dumps({'id':item.id,'name':'Denied'})})
        self.assertEqual(denied.status_code,403)
