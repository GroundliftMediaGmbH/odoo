"""Portal release logic without Odoo runtime."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

path = Path(__file__).resolve().parents[1] / 'models/event_artist_portal.py'
node = next(n for n in ast.walk(ast.parse(path.read_text())) if isinstance(n,ast.FunctionDef)
            and n.name == '_artist_portal_deal_visible')
ns = {}
exec(compile(ast.Module(body=[node],type_ignores=[]),'<portal>','exec'),ns)
visible = ns['_artist_portal_deal_visible']

class VisibilityTests(unittest.TestCase):
    def event(self, enabled, setting, default):
        class Env:
            def __getitem__(self, _): return NS(sudo=lambda: NS(get_param=lambda *a: default))
        return NS(gl_calc_deal_enabled=enabled, artist_portal_deal_visibility=setting,
                  env=Env(), ensure_one=lambda: None)

    def test_release(self):
        for enabled, setting, default, expected in [
            (False,'show','True',False),(False,'default','True',False),
            (True,'default','False',False),(True,'default','True',True),
            (True,'hide','True',False),(True,'show','False',True),
            (True,False,'False',False),(True,'default','0',False),(True,'default','1',True),
        ]:
            with self.subTest(setting=setting, default=default, enabled=enabled):
                self.assertEqual(visible(self.event(enabled,setting,default)),expected)

if __name__ == '__main__': unittest.main(verbosity=2)
