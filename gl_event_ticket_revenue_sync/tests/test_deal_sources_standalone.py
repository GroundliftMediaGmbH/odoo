"""Run without Odoo: exercise exact production-source method with ORM doubles."""
import ast
import datetime as dt
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
maths = runpy.run_path(str(ROOT / 'models/deal_math.py'))
vvk_fee, line_fee, deal_amount = (maths[k] for k in ('vvk_fee', 'line_fee', 'deal_amount'))


class Records(list):
    @property
    def ids(self): return [r.id for r in self]


class Currency:
    def round(self, x): return round(x, 2)
    def _convert(self, amount, *args, **kwargs): return amount


class Date:
    to_date = staticmethod(lambda d: d.date())
    today = staticmethod(dt.date.today)


class FakeEnv:
    def __init__(self, sales, pos, company):
        self.lines = {'sale.order.line': Records(sales), 'pos.order.line': Records(pos)}
        self.company = company

    def __getitem__(self, name):
        return NS(sudo=lambda: NS(search=lambda domain: self.lines[name]))

    def ref(self, name):
        assert name == 'base.EUR'
        return Currency()


# Load the actual source method, without importing Odoo.
tree = ast.parse((ROOT / 'models/event_event.py').read_text())
node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_gl_ticket_values')
ns = {'fields': NS(Date=Date), 'PAID': ('paid', 'done', 'invoiced'), 'line_fee': line_fee}
exec(compile(ast.Module(body=[node], type_ignores=[]), '<revenue>', 'exec'), ns)
values = ns['_gl_ticket_values']


class FakeEvent:
    def __init__(self, sales=(), pos=(), enabled=True):
        self.currency_id = Currency()
        self.company_id = NS(id=1, currency_id=self.currency_id)
        self.id = 75
        self.gl_calc_deal_enabled = enabled
        self.env = FakeEnv(sales, pos, self.company_id)

    def sudo(self): return self
    def ensure_one(self): pass
    def _gl_ticket_currency(self, amount, currency, date): return amount


def ticket(event, ak=False):
    return NS(event_id=event, _gl_deal_is_ak=lambda: ak)


def sale(event, idx, unit, qty, ak=False):
    return NS(id=idx, order_id=NS(state='sale', date_order=dt.datetime(2026, 12, 19)),
              event_ticket_id=ticket(event, ak), price_total=unit*qty,
              product_uom_qty=qty, price_subtotal=round(unit*qty/1.07, 2),
              currency_id=event.currency_id)


def pos(event, idx, gross, sale_line=False, origin=False, ak=False, order_origin=False):
    return NS(id=idx, qty=1, order_id=NS(state='paid', date_order=dt.datetime(2026, 12, 19)),
              event_ticket_id=ticket(event, ak) if not origin else False,
              price_subtotal_incl=gross, price_subtotal=round(gross/1.07, 2),
              currency_id=event.currency_id, sale_order_line_id=sale_line,
              sale_order_origin_id=order_origin, refunded_orderline_id=origin)


class Tariffs(unittest.TestCase):
    def test_inclusive_thresholds(self):
        for gross, fee in [(0,0),(0.5,1),(22,1),(22.01,1.5),(32,1.5),
                           (32.01,2),(48,2),(48.01,2.5),(140,2.5)]:
            self.assertEqual(vvk_fee(gross), fee)

    def test_quantity_refund_free(self):
        self.assertEqual(line_fee(64,2), 3)
        self.assertEqual(line_fee(-64,-2), -3)
        self.assertEqual(line_fee(0,5), 0)

    def test_deal_guarantee_and_vat(self):
        self.assertEqual(deal_amount(320,56,15,.7,0,7), (252.70,236.17))
        self.assertEqual(deal_amount(320,56,15,.7,300,7), (300.,280.37))
        self.assertEqual(deal_amount(320,56,15,.7,200,7), (252.70,236.17))
        self.assertEqual(deal_amount(320,56,15,.5,0,19), (180.50,151.68))
        self.assertEqual(deal_amount(320,56,15,0,0,7), (0.,0.))
        self.assertEqual(deal_amount(320,56,15,0,300,0), (300.,300.))
        self.assertIsNone(deal_amount(320,56,15,None,300,7))
        self.assertIsNone(deal_amount(320,56,15,1.1,0,7))
        self.assertEqual(deal_amount(-32,0,-1.5,.7,0,7)[0], -21.35)

    def test_source_and_legacy_no_split(self):
        event = FakeEvent()
        vvk = sale(event, 1, 26.50, 20)
        vvk2 = sale(event, 2, 29.50, 7)
        free = sale(event, 3, 0, 5)
        ak = [pos(event, i, 26.50) for i in (4,5,6)]
        event.env.lines['sale.order.line'].extend([vvk,vvk2,free])
        event.env.lines['pos.order.line'].extend(ak)
        result = values(event)
        self.assertEqual(result['gl_ticket_vvk_gross_source'], 736.50)
        self.assertEqual(result['gl_ticket_ak_gross_source'], 79.50)
        self.assertEqual(result['gl_ticket_gross_source'], 816.00)
        self.assertEqual(result['gl_ticket_vvk_fee_source'], 40.50)
        event.gl_calc_deal_enabled=False
        legacy = values(event)
        self.assertEqual(legacy['gl_ticket_gross_source'], 816.00)
        self.assertEqual(legacy['gl_ticket_net_source'], result['gl_ticket_net_source'])
        self.assertNotIn('gl_ticket_vvk_gross_source', legacy)

    def test_dedup_refund_and_explicit_ak_sale(self):
        event = FakeEvent()
        line = sale(event, 1, 32, 2)
        ak_so = sale(event, 2, 28, 1, ak=True)
        standalone = pos(event, 3, 28)
        refunded = pos(event, 4, -28, origin=standalone)
        duplicate = pos(event, 5, 64, sale_line=line)
        ambiguous = pos(event, 6, 28, order_origin=ak_so.order_id)
        ambiguous.event_ticket_id = ak_so.event_ticket_id
        event.env.lines['sale.order.line'].extend([line, ak_so])
        event.env.lines['pos.order.line'].extend([standalone, refunded, duplicate, ambiguous])
        result = values(event)
        self.assertEqual(result['gl_ticket_vvk_gross_source'], 64)
        self.assertEqual(result['gl_ticket_ak_gross_source'], 28)
        self.assertEqual(result['gl_ticket_gross_source'], 92)
        self.assertEqual(result['gl_ticket_vvk_fee_source'], 3)
        self.assertIn('1 bereits', result['gl_ticket_source_note'])
        self.assertIn('1 nicht eindeutig', result['gl_ticket_source_note'])


if __name__ == '__main__': unittest.main(verbosity=2)
