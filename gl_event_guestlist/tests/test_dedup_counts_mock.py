"""Standalone tests of production counting methods, not an Odoo runtime test.
Run from a directory containing the guestlist and attendance module folders.
"""
import ast
from pathlib import Path
from types import SimpleNamespace as Record, MethodType


def load_method(path, class_name, name):
    tree = ast.parse(path.read_text())
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    method.decorator_list = []
    code = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
    namespace = {'_': lambda msg, **kw: msg % kw if kw else msg}
    exec(compile(code, str(path), 'exec'), namespace)
    return namespace[name]


class Records(list):
    def filtered(self, predicate):
        if isinstance(predicate, str):
            return Records(x for x in self if getattr(x, predicate))
        return Records(x for x in self if predicate(x))

    def mapped(self, field):
        return [getattr(x, field) for x in self]


class GroupModel:
    def __init__(self, regs):
        self.regs = regs

    def _read_group(self, domain, groupby, aggregates):
        return [(state, sum(r.active and r.state == state for r in self.regs)) for state in ('open', 'done')]


root = Path(__file__).resolve().parents[2]
path = root / 'gl_event_guestlist/models/event_guestlist.py'
quantities = load_method(path, 'GuestlistLine', '_gl_compute_link_quantities')
counted = load_method(path, 'EventEvent', '_guestlist_counted_lines')
count_qty = load_method(path, 'EventEvent', '_get_guestlist_counted_qty')
display = load_method(path, 'EventEvent', '_compute_guestlist_attendee_display')
normalize = load_method(path, 'EventRegistration', '_gl_normalize_guestlist_vals')
attendance = load_method(root / 'gl_event_attendance_live/models/event_event.py', 'EventEvent', 'gl_live_attendance_counts')


def reg(state='done', paid='paid', active=True):
    return Record(active=active, state=state, pos_order_id=Record(state=paid))


def line(qty=1, checked=True, free=False, wait=False, regs=(), active=True):
    r = Record(quantity_int=qty, checked_in=checked, is_waitlist=wait, active=active,
               price_option_id=Record(is_free=free), gl_registration_ids=Records(regs))
    quantities([r])
    return r


def verify(lines, regular, present, missing, paid, free):
    regs = list(regular) + [r for l in lines for r in l.gl_registration_ids]
    event = Record(id=1, seats_taken=sum(r.active and r.state in ('open', 'done') for r in regs),
                   guestlist_line_ids=Records(lines), ensure_one=lambda: None, check_access=lambda _: None,
                   env={'event.registration': GroupModel(regs)})
    event._guestlist_counted_lines = MethodType(counted, event)
    event._get_guestlist_counted_qty = MethodType(count_qty, event)
    assert attendance(event) == {'present': present, 'missing': missing}, (lines, attendance(event))
    display([event])
    assert event.guestlist_attendee_display == f'{paid} + {free} = {paid + free} Teilnehmer', event.guestlist_attendee_display


# reception check-in, then linked POS sale, independent walk-ins and free tickets
verify([line()], [], 1, 0, 1, 0)
verify([line(regs=[reg()])], [], 1, 0, 1, 0)
verify([line(regs=[reg('open', 'draft')])], [], 1, 0, 1, 0)
verify([line(regs=[reg()]), line(free=True)], [reg()], 3, 0, 2, 1)
# group with one paid, one not yet paid, one separate walk-in
x = line(qty=2, regs=[reg()]); assert (x.gl_paid_qty, x.gl_remaining_qty) == (1, 1)
verify([x], [reg()], 3, 0, 3, 0)
verify([line(qty=2, regs=[reg(), reg()])], [], 2, 0, 2, 0)
# unchecked reservations and ticket check-in are a union, not double counted
verify([line(qty=3, checked=False, regs=[reg(), reg('open', 'draft')])], [], 1, 2, 3, 0)
verify([line(qty=3, checked=True, regs=[reg(), reg('open', 'draft')])], [], 3, 0, 3, 0)
# cancel/archival removes the linked ticket and restores reservation
verify([line(regs=[reg('cancel')])], [], 1, 0, 1, 0)
verify([line(checked=False, regs=[reg(active=False)])], [], 0, 1, 1, 0)
# waiting list behavior stays unchanged; checked waitlist is physically present
verify([line(wait=True, checked=False), line(wait=True), line(free=True, checked=False)], [], 1, 1, 0, 1)
# Normal POS sale without assignment must never be subtracted.
verify([line()], [reg()], 2, 0, 2, 0)
# Transport normalization does not erase existing assignment if old POS sends 0.
assert normalize(None, {'gl_guestlist_ref': 12}) == {'gl_guestlist_ref': 12, 'gl_guestlist_line_id': 12}
assert normalize(None, {'gl_guestlist_ref': 0}) == {}
assert normalize(None, {'gl_guestlist_line_id': False}) == {'gl_guestlist_line_id': False, 'gl_guestlist_ref': 0}
print('12 counting scenarios + 3 POS reference normalization cases passed.')
