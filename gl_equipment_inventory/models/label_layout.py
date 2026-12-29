"""Pure geometry and PDF generation for six-digit cable labels (millimetres)."""
import io
import math
import re
from reportlab.graphics.barcode.code128 import Code128
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

A4_W, A4_H = 210, 297
MAX_COUNT = 1000
# Initial centred estimates; use the test print to calibrate the actual sheet.
BUILTINS = {
    'labelident': {
        'name': 'Labelident KBL025X064WE-010 · 25 × 64 mm',
        'layout': dict(cols=8, rows=4, left=5, top=8.5, pitch_x=25, pitch_y=72,
                       label_w=25, label_h=64, field_x=0, field_y=0, field_w=25, field_h=17,
                       offset_x=0, offset_y=0, inset=0.75, bar_h=8, font_h=2.4),
    },
    '21x65': {
        'name': '21 × 65 mm · frei kalibrierbares Startlayout',
        'layout': dict(cols=9, rows=4, left=10.5, top=8, pitch_x=21, pitch_y=72,
                       label_w=21, label_h=65, field_x=0, field_y=0, field_w=21, field_h=15,
                       offset_x=0, offset_y=0, inset=0.5, bar_h=8, font_h=2.4),
    },
}
DEFAULT = BUILTINS['labelident']['layout']
LIMITS = dict(cols=(1, 25), rows=(1, 50), left=(0, 210), top=(0, 297),
              pitch_x=(1, 210), pitch_y=(1, 297), label_w=(1, 210), label_h=(1, 297),
              field_x=(0, 210), field_y=(0, 297), field_w=(1, 210), field_h=(1, 297),
              offset_x=(-30, 30), offset_y=(-30, 30), inset=(0.2, 20),
              bar_h=(3, 100), font_h=(1.5, 12))
EPS = 1e-6

def row_positions(d):
    """Top edges of all rows in mm; null or absent overrides inherit pitch_y."""
    gaps = d.get('row_gaps') or []
    positions = [d['top']]
    for i in range(d['rows'] - 1):
        gap = gaps[i] if i < len(gaps) else None
        pitch = d['pitch_y'] if gap is None else d['label_h'] + gap
        positions.append(positions[-1] + pitch)
    return positions


def validate(layout):
    if not isinstance(layout, dict):
        raise ValueError('Ungültiges Etikettenlayout.')
    result = {}
    for key, (low, high) in LIMITS.items():
        try:
            n = float(layout[key])
        except (ValueError, KeyError, TypeError, OverflowError):
            raise ValueError('Bitte alle Layoutwerte als Zahl eingeben.')
        if not math.isfinite(n) or not low <= n <= high:
            raise ValueError('Layoutwert außerhalb des erlaubten Bereichs: %s.' % key)
        if key in ('cols', 'rows'):
            if n != int(n):
                raise ValueError('Spalten und Zeilen müssen ganzzahlig sein.')
            n = int(n)
        result[key] = n
    d = result
    # Old saved layouts do not contain row_gaps; maintain their original geometry.
    # An explicit null in the list inherits the standard pitch, 0 is an actual gap.
    if 'row_gaps' in layout:
        supplied = layout['row_gaps']
        if not isinstance(supplied, list) or len(supplied) != d['rows'] - 1:
            raise ValueError('Bitte für jeden Zeilenzwischenraum genau einen Abstand übergeben.')
        gaps = []
        for i, gap in enumerate(supplied):
            if gap is None:
                gaps.append(None)
                continue
            try:
                if isinstance(gap, bool):
                    raise ValueError()
                value = float(gap)
            except (ValueError, TypeError, OverflowError):
                raise ValueError('Ungültiger Abstand zwischen Zeile %d und %d.' % (i + 1, i + 2))
            if not math.isfinite(value) or not 0 <= value <= A4_H:
                raise ValueError('Abstand zwischen Zeile %d und %d muss zwischen 0 und 297 mm liegen.' % (i + 1, i + 2))
            gaps.append(value)
        d['row_gaps'] = gaps
    if d['cols'] * d['rows'] > 200:
        raise ValueError('Maximal 200 Etiketten je Bogen.')
    inherits = any(gap is None for gap in d.get('row_gaps', [None] * (d['rows'] - 1)))
    if (d['cols'] > 1 and d['pitch_x'] + EPS < d['label_w']) or (inherits and d['pitch_y'] + EPS < d['label_h']):
        raise ValueError('Etiketten dürfen sich nicht überlappen (Rasterabstand).')
    last_row = row_positions(d)[-1]
    if d['left'] + (d['cols']-1)*d['pitch_x'] + d['label_w'] > A4_W + EPS or last_row + d['label_h'] > A4_H + EPS:
        raise ValueError('Das Etikettenraster liegt nicht vollständig auf A4.')
    if d['field_x'] + d['field_w'] > d['label_w'] + EPS or d['field_y'] + d['field_h'] > d['label_h'] + EPS:
        raise ValueError('Der Druckbereich muss innerhalb des Etiketts liegen.')
    x = d['left']+d['field_x']+d['offset_x']
    y = d['top']+d['field_y']+d['offset_y']
    if x < -EPS or y < -EPS or x+(d['cols']-1)*d['pitch_x']+d['field_w'] > A4_W+EPS or last_row+d['field_y']+d['offset_y']+d['field_h'] > A4_H+EPS:
        raise ValueError('Der korrigierte Druckbereich liegt außerhalb von A4.')
    # 68 Code-128 modules + two mandatory 10-module quiet zones.
    if d['field_w'] - 2*d['inset'] < 88*0.19-EPS:
        raise ValueError('Druckfeld zu schmal für einen lesbaren Code 128 mit Ruhezonen.')
    if d['bar_h'] + d['font_h'] + 0.8 + 2*d['inset'] > d['field_h']+EPS:
        raise ValueError('Balken, Ziffern und Innenabstand passen nicht in das Druckfeld.')
    return d

def numbers(start, count):
    if isinstance(start, bool) or not re.fullmatch(r'[0-9]{1,6}', str(start)):
        raise ValueError('Startnummer: bitte maximal sechs Ziffern eingeben.')
    if isinstance(count, bool) or not re.fullmatch(r'[0-9]{1,4}', str(count)):
        raise ValueError('Die Anzahl muss ganzzahlig sein.')
    start, count = int(start), int(count)
    if not 1 <= count <= MAX_COUNT or start+count-1 > 999999:
        raise ValueError('Bitte 1–1000 Etiketten innerhalb 000000–999999 wählen.')
    return start, count

def field_rect(d, slot):
    row, col = divmod(slot, d['cols'])
    return (d['left'] + col*d['pitch_x'] + d['field_x'] + d['offset_x'],
            row_positions(d)[row] + d['field_y'] + d['offset_y'],
            d['field_w'], d['field_h'])

def make_pdf(layout, start, count, test=False):
    d = validate(layout)
    start, count = numbers(start, count)
    output = io.BytesIO()
    c = canvas.Canvas(output, pagesize=(A4_W*mm,A4_H*mm), pageCompression=1)
    c.setTitle('GROUNDLIFT - %s %06d-%06d' % ('Testdruck' if test else 'Barcodes', start, start+count-1))
    c.setAuthor('GROUNDLIFT')
    capacity = d['cols']*d['rows']
    # Testing is always a single complete sheet, without reserving any numbers.
    total = capacity if test else count
    for i in range(total):
        x,y,w,h = field_rect(d, i%capacity)
        bottom = A4_H-y-h
        if test:
            c.setLineWidth(0.18*mm)
            c.rect((x+0.09)*mm,(bottom+0.09)*mm,(w-0.18)*mm,(h-0.18)*mm,stroke=1,fill=0)
        code = '%06d' % ((start+i) % 1000000)
        module = min(0.28, (w-2*d['inset'])/88)*mm
        b = Code128(code, barWidth=module, barHeight=d['bar_h']*mm,
                    humanReadable=False, quiet=1, lquiet=10*module, rquiet=10*module)
        # Centred group, human-readable digits below, no ink in horizontal quiet zones.
        group_h = d['bar_h'] + d['font_h'] + 0.8
        baseline = bottom+(h-group_h)/2
        b.drawOn(c, (x+w/2)*mm-b.width/2, (baseline+d['font_h']+0.8)*mm)
        c.setFont('Helvetica', d['font_h']*mm)
        c.drawCentredString((x+w/2)*mm, (baseline+0.25*d['font_h'])*mm, code)
        if (i+1)%capacity == 0 or i+1 == total:
            c.showPage()
    c.save()
    return output.getvalue()
