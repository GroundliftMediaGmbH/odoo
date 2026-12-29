"""Run from the module directory: python tests/test_formulas_standalone.py"""
import runpy
import unittest
from pathlib import Path
D=runpy.run_path(str(Path(__file__).resolve().parents[1]/'models'/'formulas.py'))
calculate=D['calculate']; SPEC=D['SPEC']

class CalculationTests(unittest.TestCase):
    def test_exact_field_count(self):
        names=[v[0] for v in SPEC.values()]
        self.assertEqual(len(names),54)
        self.assertEqual(len(set(names)),54)
        self.assertEqual(sum(name.startswith('x_studio_event_kalk_') for name in names),52)
    def test_full_chain(self):
        inputs={'ist_gross':1190,'ist_sponsor':100,'ist_recording':50,'ist_artist':400,'ist_energy':40,'ist_other':10,'ist_bar':500,'ist_goods':120,'ist_staff':80,'ist_management':40,'ist_rent':60,'ist_internal':100}
        v,_=calculate(inputs,ratios={'ist':1/1.19})
        for k,expected in {'ist_net':1000,'ist_revenue':1150,'ist_cost':450,'ist_bar_result':300,'ist_margin':1000,'ist_profit':800,'ist_factor':1650/850}.items():
            self.assertAlmostEqual(v[k],expected,places=3 if k=='ist_factor' else 2)
    def test_override_propagates(self):
        v,_=calculate({'ist_gross':1070,'ist_net':900,'ist_sponsor':100,'ist_cost':600,'ist_artist':300,'ist_bar':200,'ist_goods':40,'ist_staff':60,'ist_profit':99},['ist_net','ist_cost','ist_profit'],{'ist':1/1.07})
        self.assertEqual(v['ist_revenue'],1000)
        self.assertEqual(v['ist_cost'],600)
        self.assertEqual(v['ist_margin'],500)
        self.assertEqual(v['ist_profit'],99)
    def test_restore_automatic(self):
        v,_=calculate({'ist_gross':214,'ist_net':99},[],{'ist':1/1.07})
        self.assertEqual(v['ist_net'],200)
    def test_manual_gross_effective_mixed_rate(self):
        v,_=calculate({'ist_gross':2260},['ist_gross'],{'ist':2000/2260})
        self.assertEqual(v['ist_net'],2000)
    def test_break_even(self):
        v,_=calculate({'soll_gross':1000,'soll_artist':600,'soll_staff':100,'soll_bar':500,'soll_goods':100},ratios={'soll':1},expected=100)
        self.assertEqual(v['soll_break_even'],50)
    def test_missing_ratio(self):
        v,notes=calculate({'ist_gross':100,'ist_net':87})
        self.assertEqual(v['ist_net'],87)
        self.assertTrue(any('Steuerschlüssel' in n for n in notes))
    def test_zero_and_refunds(self):
        v,notes=calculate({'ist_gross':-107,'ist_bar':-20,'ist_goods':-5},ratios={'ist':1/1.07})
        self.assertEqual(v['ist_net'],-100)
        self.assertEqual(v['ist_bar_result'],-15)
        self.assertEqual(v['ist_factor'],0)
        self.assertTrue(any('Renditefaktor' in n for n in notes))
    def test_exact_net_when_supplied(self):
        v,_=calculate({'ist_gross':0,'ist_net':3},['ist_net'])
        self.assertEqual(v['ist_revenue'],3)

if __name__=='__main__': unittest.main(verbosity=2)
