"""Numerical checks, not a substitute for the competent person's test plan.
Standard examples: DGUV Information 203-070 (04/2026), sections 3.5, 10.1.
A profile is an explicit statement of applicability, not inferred from device name.
"""
from decimal import Decimal, InvalidOperation
import re

# label, measurement identifier, protection classes, unit, operator, threshold
PROFILES = {
    'rpe_short': ('RPE: Leitung bis 5 m, bis 16 A', 'rpe', ('I',), 'Ω', '<=', '0.3'),
    'riso_i': ('RISO: aktive Teile gegen PE (SK I)', 'riso', ('I',), 'MΩ', '>=', '1'),
    'riso_ii': ('RISO: aktive Teile gegen nicht PE-verbundene berührbare Teile', 'riso', ('I','II'), 'MΩ', '>=', '2'),
    'riso_sep': ('RISO: sichere Trennung / Sekundärkreis (SK I/II)', 'riso', ('I','II'), 'MΩ', '>=', '2'),
    'riso_iii': ('RISO: SELV/PELV gegen berührbare leitfähige Teile', 'riso', ('III','I','II'), 'MΩ', '>=', '0.25'),
    'riso_heat': ('RISO: SK I mit Heizelement (Regelgrenzwert)', 'riso', ('I',), 'MΩ', '>=', '0.3'),
    'ipe': ('IPE: regulärer Schutzleiterstrom SK I', 'ipe', ('I',), 'mA', '<=', '3.5'),
    'ib': ('IB: regulärer Berührungsstrom SK I/II', 'ib', ('I','II'), 'mA', '<=', '0.5'),
}
OPTIONS = [('custom', 'Individueller Grenzwert (mit Begründung)')] + [(k,v[0]) for k,v in PROFILES.items()]


def metric_key(metric):
    m = (metric or '').lower().strip()
    for key, names in [('rpe', ('rpe','schutzleiterwiderstand')), ('riso', ('riso','isolationswiderstand')), ('ipe', ('ipe','schutzleiterstrom')), ('ib', ('ib','berührungsstrom'))]:
        if m == key or any(m.startswith(x) for x in names if len(x)>3) or m.startswith(key+' '):
            return key
    return ''


def number(s):
    s = str(s or '').strip().replace(',', '.')
    if len(s)>64 or not re.fullmatch(r'[+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?', s):
        raise ValueError('Bitte einen eindeutigen, nichtnegativen Zahlenwert ohne Einheit eingeben.')
    try:
        val = Decimal(s)
        if not val.is_finite() or val < 0 or val.adjusted() > 15 or val.adjusted() < -15 and val != 0:
            raise ValueError('Zahlenwert außerhalb des unterstützten Bereichs.')
        return val
    except InvalidOperation as e:
        raise ValueError('Ungültiger Zahlenwert.') from e


def evaluate(reading, limit):
    value = number(reading)
    s = (limit or '').strip().replace('≤','<=').replace('≥','>=').replace(' ','')
    m = re.fullmatch(r'(<=|>=|<|>|=)(.+)', s)
    if not m:
        raise ValueError('Grenzwert als Vergleich eingeben, z. B. <=0,3 oder >=1.')
    target = number(m[2]); op = m[1]
    return 'ok' if {'<=':value<=target, '>=':value>=target, '<':value<target, '>':value>target, '=':value==target}[op] else 'fail'


def profile_limit(profile, metric, protection):
    label, key, classes, unit, op, threshold = PROFILES[profile]
    if metric_key(metric) != key or protection not in classes:
        raise ValueError('Das gewählte Grenzwertprofil passt nicht zu Messgröße oder Schutzklasse.')
    return unit, op+threshold
