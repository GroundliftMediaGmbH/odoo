"""Verifies the actual _get_view transformation with a representative combined arch."""
import ast
import runpy
import unittest
from pathlib import Path
from lxml import etree

root = Path(__file__).resolve().parents[1]
spec = runpy.run_path(str(root/'models/formulas.py'))['SPEC']
tree = ast.parse((root/'models/event.py').read_text())
method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_get_view')
method.decorator_list = []
archtext = """<form><sheet><div name="button_box">
<button name="action_view_sale_orders" invisible="sale_price_total == 0" type="object">
<field name="sale_price_total" widget="statinfo" string="Verkäufe"/></button></div>
<notebook><page name="ticket"><field name="event_ticket_ids"><list editable="bottom">
<field name="product_id"/><field name="price" readonly="not product_id"/><field name="name"/>
</list></field></page><page name="studio"><group>
<field name="x_studio_event_kalk_ist_kunstlergage"/><field name="x_studio_event_kalk_ist_ticketumsatz_max_brutto"/>
</group></page><page name="gl_calc_values_page"><group><field name="gl_calc_ist_artist"/></group></page></notebook></sheet></form>"""

class Base:
    def _get_view(self, view_id=None, view_type='form', **options):
        return etree.fromstring(getattr(self, 'fixture', archtext)), 'view'

    def _gl_calc_fieldmap(self):
        return {key: info[0] for key, info in spec.items()}

classdef = ast.ClassDef(name='EventEvent', bases=[ast.Name(id='Base',ctx=ast.Load())], keywords=[],
                        body=[method], decorator_list=[])
ns = {'Base': Base, 'SPEC': spec, 'etree': etree}
exec(compile(ast.fix_missing_locations(ast.Module(body=[classdef],type_ignores=[])), '<view>', 'exec'),ns)

class ViewTest(unittest.TestCase):
    def setUp(self):
        self.arch, _ = ns['EventEvent']()._get_view()

    def test_existing_button_action_and_visibility(self):
        button = self.arch.xpath('//button[@name="action_view_sale_orders"]')[0]
        self.assertIn('not gl_calc_deal_enabled', button.get('invisible'))
        old = button.xpath('./field[@name="sale_price_total"]')[0]
        new = button.xpath('./field[@name="gl_calc_deal_sales_display"]')[0]
        self.assertEqual(old.get('invisible'),'gl_calc_deal_enabled')
        self.assertEqual(new.get('invisible'),'not gl_calc_deal_enabled')
        self.assertEqual(new.get('widget'),'statinfo')

    def test_price_columns_and_old_readonly(self):
        cols = self.arch.xpath('//field[@name="event_ticket_ids"]/list/field')
        names = [n.get('name') for n in cols]
        i = names.index('price')
        self.assertEqual(names[i:i+5],['price','gl_deal_net_price','gl_deal_gross_price','gl_deal_vvk_fee','gl_deal_sale_channel'])
        self.assertEqual(cols[i].get('column_invisible'),'parent.gl_calc_deal_enabled')
        self.assertIn('not product_id', cols[i+2].get('readonly'))
        self.assertIn('gl_is_guestlist_summary_ticket', cols[i+2].get('readonly'))
        for col in cols[i+1:i+5]:
            self.assertIn('not parent.gl_calc_deal_enabled', col.get('column_invisible'))

    def test_artist_legacy_storage_and_toggle(self):
        page = self.arch.xpath('//page[@name="studio"]')[0]
        old = page.xpath('.//field[@name="x_studio_event_kalk_ist_kunstlergage"]')[0]
        self.assertIn('gl_calc_deal_enabled', old.get('invisible'))
        self.assertEqual(old.get('readonly'),'0')
        new = page.xpath('.//field[@name="gl_calc_deal_artist_display"]')[0]
        self.assertEqual(new.get('readonly'),'1')
        self.assertIn('not gl_calc_deal_artist_valid',new.get('invisible'))
        self.assertTrue(page.xpath('.//field[@name="gl_calc_deal_show_net"]'))
        self.assertTrue(page.xpath('.//field[@name="gl_calc_deal_warning"]'))

    def test_staging_button_and_studio_currency(self):
        event = ns['EventEvent']()
        event.fixture = archtext.replace(
            '<field name="sale_price_total" widget="statinfo" string="Verkäufe"/>',
            '<div class="o_stat_info"><span class="o_stat_text">Verkäufe</span>'
            '<span class="o_stat_value"><field name="sale_price_total" widget="monetary"/></span></div>'
        ).replace(
            '<page name="studio"><group>',
            '<page name="base"><group><field name="x_studio_doordeal"/>'
            '<field name="x_studio_garantiegage"/><field name="x_studio_waehrung"/></group></page>'
            '<page name="studio"><group>'
        )
        arch, _ = event._get_view()
        button = arch.xpath('//button[@name="action_view_sale_orders"]')[0]
        self.assertEqual(len(button.xpath('.//*[@class="o_stat_text"]')),1)
        new = button.xpath('.//field[@name="gl_calc_deal_sales_display"]')[0]
        self.assertIsNone(new.get('widget'))
        self.assertEqual(new.get('nolabel'), '1')
        self.assertEqual(new.get('invisible'), 'not gl_calc_deal_enabled')
        currency = arch.xpath('//field[@name="x_studio_waehrung"]')[0]
        self.assertEqual(currency.getnext().tag, 'separator')
        editor = currency.getnext().getnext()
        self.assertEqual(editor.get('name'), 'gl_calc_deal_ticket_share_ids')
        self.assertEqual(len(arch.xpath('//field[@name="gl_calc_deal_ticket_share_ids"]')), 1)
        category = editor.xpath('./list/field[@name="ticket_id"]')[0]
        self.assertIn('parent.id', category.get('domain'))
        self.assertIsNotNone(editor.xpath('./list/field[@name="gross_amount"]')[0])

    def test_fallback_rules_editor(self):
        event = ns['EventEvent']()
        event.fixture = archtext.replace('</notebook>', '<page name="gl_calc_control_page"/></notebook>')
        arch, _ = event._get_view()
        self.assertEqual(len(arch.xpath('//page[@name="gl_calc_control_page"]//field[@name="gl_calc_deal_ticket_share_ids"]')), 1)

if __name__ == '__main__': unittest.main(verbosity=2)
