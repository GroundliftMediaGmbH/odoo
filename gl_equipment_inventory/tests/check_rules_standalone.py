"""Run from the module folder: python tests/check_rules_standalone.py"""
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('dguv_rules',Path(__file__).resolve().parents[1]/'models'/'dguv_rules.py')
rules=importlib.util.module_from_spec(spec);spec.loader.exec_module(rules)

class RulesTest(unittest.TestCase):
    def test_thresholds(self):
        for reading,limit,expected in [('0,3','≤ 0,3','ok'),('0.30001','<=0.3','fail'),('1','>=1','ok'),('0.99999','>=1','fail'),('0','<=0.5','ok'),('0.5','<=0.5','ok'),('0.501','<=0.5','fail'),('2','>2','fail'),('0.25','>=0.25','ok'),('3.5','<=3.5','ok'),('3.51','<=3.5','fail'),('3e-1','<=0.3','ok')]:
            with self.subTest(reading=reading,limit=limit): self.assertEqual(rules.evaluate(reading,limit),expected)
    def test_invalid(self):
        for bad in ['NaN','inf','-0.1','0,3 Ω','>200','', '1.2.3','1e999','1e-999','1,000.2']:
            with self.subTest(bad=bad), self.assertRaises(ValueError): rules.evaluate(bad,'<=0.3')
        for limit in ['0.3','~0.3','<=NaN','<=-1','<=0,3 Ω']:
            with self.subTest(limit=limit), self.assertRaises(ValueError): rules.evaluate('0.2',limit)
    def test_profile(self):
        self.assertEqual(rules.profile_limit('rpe_short','Schutzleiterwiderstand RPE','I'),('Ω','<=0.3'))
        self.assertEqual(rules.profile_limit('riso_ii','RISO','II'),('MΩ','>=2'))
        self.assertEqual(rules.profile_limit('ipe','Schutzleiterstrom IPE','I'),('mA','<=3.5'))
        with self.assertRaises(ValueError): rules.profile_limit('rpe_short','RPE','II')
        with self.assertRaises(ValueError): rules.profile_limit('ipe','Berührungsstrom IB','I')

if __name__=='__main__': unittest.main()
