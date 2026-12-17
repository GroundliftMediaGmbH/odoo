import base64
import json
from lxml import html
from odoo.tests import HttpCase, tagged
from ..models.label_layout import DEFAULT

@tagged('post_install', '-at_install')
class TestLabelPrint(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for login, group in [('gl_label_admin', 'base.group_system'),
                             ('gl_label_employee', 'gl_equipment_inventory.group_employee'),
                             ('gl_label_kiosk', 'gl_equipment_inventory.group_kiosk')]:
            cls.env['res.users'].with_context(no_reset_password=True).create({
                'name': login, 'login': login, 'password': login,
                'group_ids': [(6, 0, [cls.env.ref('base.group_user').id, cls.env.ref(group).id])],
            })

    def test_label_workflow(self):
        self.authenticate('gl_label_admin','gl_label_admin')
        self.url = '/gl-inventar/barcodes'
        response = self.url_open(self.url)
        self.assertEqual(response.status_code,200)
        self.assertIn('noindex',response.headers['X-Robots-Tag'])
        scripts=html.fromstring(response.text).xpath('//script/@src')
        preview=next(i for i,src in enumerate(scripts) if '/labels_preview.js?' in src)
        main=next(i for i,src in enumerate(scripts) if '/labels.js?' in src)
        self.assertLess(preview,main)
        self.assertEqual(self.url_open(scripts[preview]).status_code,200)
        self.token=html.fromstring(response.text).get_element_by_id('labels').get('data-csrf')
        def call(action, payload=None, expected=200):
            r=self.url_open(self.url+'/api',data={'csrf_token':self.token,'action':action,'payload':json.dumps(payload or {})})
            self.assertEqual(r.status_code,expected,r.text)
            return r.json()
        initial=call('init')['data']
        d=dict(DEFAULT,offset_x=0.25,offset_y=0.5,row_gaps=[3.25,None,10.5])
        call('save',{'layout':d,'name':'Kalibriert'})
        self.assertEqual(call('init')['data']['layout'],d)
        call('preset',{'layout':d,'preset':'Drucker Lager'})
        self.assertEqual(call('init')['data']['presets'][0]['name'],'Drucker Lager')
        self.assertEqual(call('init')['data']['presets'][0]['layout']['row_gaps'],[3.25,None,10.5])
        test=call('test',{'layout':d,'name':'Drucker Lager'})['data']
        self.assertTrue(base64.b64decode(test['pdf']).startswith(b'%PDF'))
        self.assertEqual(call('init')['data']['history'],initial['history'])
        p={'layout':d,'name':'Drucker Lager','start':'654321','count':'33'}
        job=call('print',p)['data']
        self.assertTrue(base64.b64decode(job['pdf']).startswith(b'%PDF'))
        record=job['history']['jobs'][0]
        self.assertEqual((record['start'],record['end'],record['count'],record['pages']),('654321','654353',33,2))
        call('print',p,expected=400)
        call('save',{'layout':DEFAULT,'name':'Anderer Drucker'})
        repeat=call('reprint',{'id':record['id']})['data']
        self.assertEqual(repeat['pdf'],job['pdf'])
        self.assertEqual(call('history')['data']['jobs'][0]['reprints'],1)
        # Another employee in the same company sees the history, not the admin's preset.
        self.authenticate('gl_label_employee','gl_label_employee')
        self.token=html.fromstring(self.url_open(self.url).text).get_element_by_id('labels').get('data-csrf')
        other=call('init')['data']
        self.assertFalse(other['presets'])
        self.assertEqual(other['history']['jobs'][0]['id'],record['id'])
        self.authenticate('gl_label_kiosk','gl_label_kiosk')
        self.assertEqual(self.url_open(self.url).status_code,403)
