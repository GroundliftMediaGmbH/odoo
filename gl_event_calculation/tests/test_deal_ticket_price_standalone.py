"""Execute the actual price-entry methods against a minimal 7% tax stub.
Native Odoo tax handling and checkout/POS are integration tests on staging.
"""
import ast
import math
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

root = Path(__file__).resolve().parents[1]
source = ast.parse((root/'models/ticket_price.py').read_text())
mathmod = runpy.run_path(str(root.parent/'gl_event_ticket_revenue_sync/models/deal_math.py'))
methods = {'_gl_deal_apply_gross', '_gl_deal_compute_prices', '_gl_deal_onchange_gross',
           '_gl_deal_split_total', '_gl_deal_fee_amount'}
nodes = [node for node in ast.walk(source) if isinstance(node, ast.FunctionDef) and node.name in methods]
for node in nodes:
    node.decorator_list = []
class Currency:
    def round(self, amount): return round(amount, 2)
    def _convert(self, amount, to, company, date): return amount
class TaxSet:
    def _filter_taxes_by_company(self, company): return self
    def filtered(self, attr): return False
class Base:
    def __init__(self, total=0, ak=False):
        self.currency_id = Currency()
        self.event_id = NS(id=1, company_id=NS(), gl_calc_deal_enabled=True)
        self.env = NS(ref=lambda name: self.currency_id, company=self.event_id.company_id)
        self.product_id = NS(taxes_id=TaxSet())
        self.gl_is_guestlist_summary_ticket = False
        self.ak = ak
        self.price = total / 1.07
    def ensure_one(self): pass
    def _gl_deal_ticket_currency(self): return self.currency_id
    def _gl_deal_is_ak(self): return self.ak
    def _gl_deal_tax_excluded(self, gross): return gross / 1.07
    def _gl_tax_included_amount_precise(self, price): return round(price * 1.07, 2)
    def __iter__(self): yield self
klass = ast.ClassDef(name='Ticket', bases=[ast.Name(id='Base',ctx=ast.Load())],keywords=[],
                    body=nodes,decorator_list=[])
ns = dict(mathmod, math=math, Base=Base, fields=NS(Date=NS(context_today=lambda *a: None)),
          ValidationError=ValueError, _=lambda s:s)
exec(compile(ast.fix_missing_locations(ast.Module(body=[klass],type_ignores=[])), '<prices>', 'exec'),ns)

class PriceTests(unittest.TestCase):
    def test_enter_gross_fee_added_before_tax_conversion(self):
        for base, fee in [(0,0),(12,1),(22,1),(22.01,1.5),(32,1.5),(32.01,2),(48,2),(48.01,2.5)]:
            for ak in (False, True):
                ticket=ns['Ticket'](ak=ak)
                ticket.gl_deal_gross_price=base
                ticket._gl_deal_onchange_gross()
                actual_fee = 0 if ak else fee
                self.assertAlmostEqual(ticket.price, (base+actual_fee)/1.07)
                self.assertEqual(ticket.gl_deal_vvk_fee, actual_fee)
                ticket._gl_deal_compute_prices()
                self.assertAlmostEqual(ticket.gl_deal_gross_price,base)
                self.assertAlmostEqual(ticket.gl_deal_net_price,base/1.07)
                self.assertAlmostEqual(ticket.gl_deal_vvk_fee,actual_fee)
    def test_existing_price_is_not_changed_by_display(self):
        ticket=ns['Ticket'](total=32)
        old=ticket.price
        ticket._gl_deal_compute_prices()
        self.assertEqual(ticket.price,old)
        self.assertEqual(ticket.gl_deal_gross_price,30.5)
        self.assertEqual(ticket.gl_deal_vvk_fee,1.5)
    def test_negative_rejected(self):
        ticket=ns['Ticket']()
        with self.assertRaises(ValueError):
            ticket._gl_deal_apply_gross(-1)
if __name__ == '__main__': unittest.main(verbosity=2)
