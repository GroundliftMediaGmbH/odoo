"""Run standalone: python tests/test_auto_checkin_mock.py (no Odoo runtime)."""
import importlib.util
import pathlib
import sys
import types
from types import SimpleNamespace as Record


class Records(list):
    def filtered(self, predicate):
        return Records(r for r in self if predicate(r))

    def mapped(self, field):
        return Records(v for r in self for v in getattr(r, field))

    def action_set_done(self):
        for r in self:
            r.state = 'done'


class Base(Records):
    def action_pos_order_paid(self):
        if getattr(self, 'fail', False):
            raise ValueError('payment failed')
        return 'original result'

    def _compute_registration_status(self):
        for r in self:
            r.state = 'cancel' if r.pos_order_id and r.pos_order_id.state == 'cancel' else 'open'


def load(name):
    spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).parents[1] / 'models' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.modules['odoo'] = types.SimpleNamespace(models=types.SimpleNamespace(Model=Base), api=types.SimpleNamespace(depends=lambda *args: lambda f: f))
PosOrder = load('pos_order').PosOrder
EventRegistration = load('event_registration').EventRegistration


def order(state='paid', enabled=True):
    return Record(state=state, config_id=Record(gl_anonymous_event_tickets=enabled), lines=Records())


def reg(o, state='open', active=True):
    return Record(pos_order_id=o, state=state, active=active)


def line(o, *regs, qty=1, refund=False, ticket=True):
    o.lines.append(Record(event_ticket_id=ticket, qty=qty, refunded_orderline_id=refund, event_registration_ids=Records(regs)))


paid = order()
a, b, c, d, e = (reg(paid), reg(paid), reg(paid, 'cancel'), reg(paid, 'done'), reg(paid, active=False))
line(paid, a, b, c, d, e, qty=5)
negative, refund, non_ticket = reg(paid), reg(paid), reg(paid)
line(paid, negative, qty=-1)
line(paid, refund, refund=True)
line(paid, non_ticket, ticket=False)
draft, other = order('draft'), order(enabled=False)
f, g = reg(draft), reg(other)
line(draft, f)
line(other, g)
assert PosOrder([paid, draft, other]).action_pos_order_paid() == 'original result'
assert [r.state for r in (a,b,c,d,e,negative,refund,non_ticket,f,g)] == ['done','done','cancel','done','open','open','open','open','open','open']
# Repeat does not alter completed or cancelled registrations.
PosOrder([paid]).action_pos_order_paid()
assert a.state == 'done' and c.state == 'cancel'
# No auto check-in on failed payment.
failed = order('draft'); h = reg(failed); line(failed,h)
rs = PosOrder([failed]); rs.fail = True
try:
    rs.action_pos_order_paid()
except ValueError:
    pass
else:
    raise AssertionError('Expected payment error')
assert h.state == 'open'
# Closing / invoicing recomputation preserves check-ins and cancellations.
for status in ('done','invoiced'):
    paid.state = status
    EventRegistration([a,c,e,g])._compute_registration_status()
    assert (a.state,c.state,e.state,g.state) == ('done','cancel','open','open')
paid.state = 'cancel'
EventRegistration([a,c])._compute_registration_status()
assert a.state == c.state == 'cancel'
print('Mock checks passed: paid, multiple tickets, inactive/cancelled, draft, other POS, refund, repeated call, failed payment, session closure, invoice and cancellation.')
