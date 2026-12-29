"""Run without Odoo: python tests/check_labels_standalone.py (requires pypdf + PyMuPDF)."""
import importlib.util
import io
from pathlib import Path
import unittest

from pypdf import PdfReader
import fitz

spec = importlib.util.spec_from_file_location('label_layout', Path(__file__).parents[1] / 'models/label_layout.py')
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)

class LabelPDFTest(unittest.TestCase):
    def test_defaults(self):
        for p in layout.BUILTINS.values():
            d=layout.validate(p['layout'])
            pdf=layout.make_pdf(d, '000001', d['rows']*d['cols']+1)
            reader=PdfReader(io.BytesIO(pdf))
            self.assertEqual(len(reader.pages),2)
            self.assertAlmostEqual(float(reader.pages[0].mediabox.width),210*layout.mm,places=3)
            self.assertAlmostEqual(float(reader.pages[0].mediabox.height),297*layout.mm,places=3)
            self.assertIn('000001',reader.pages[0].extract_text())
            self.assertIn('%06d'%(d['rows']*d['cols']+1),reader.pages[1].extract_text())

    def test_full_test_frame_and_real_geometry(self):
        d=layout.validate(layout.DEFAULT)
        for test in (False,True):
            pdf=layout.make_pdf(d, '123456', 32, test=test)
            doc=fitz.open(stream=pdf,filetype='pdf')
            self.assertEqual(len(doc),1)
            pg=doc[0]
            paths=pg.get_drawings()
            frames=[p for p in paths if p['type']=='s']
            self.assertEqual(len(frames),32 if test else 0)
            for i in range(32):
                x,y,w,h=layout.field_rect(d,i)
                area=fitz.Rect(x*layout.mm,y*layout.mm,(x+w)*layout.mm,(y+h)*layout.mm)
                barcode_rects=[p['rect'] for p in paths if p['type']=='f' and area.contains(p['rect'])]
                self.assertGreater(len(barcode_rects), 10)
                self.assertTrue(all(area.contains(rect) for rect in barcode_rects))
                if test:
                    self.assertTrue(area.contains(frames[i]['rect']))
            self.assertIn('123456',pg.get_text())
            self.assertIn('123487',pg.get_text())

    def test_validation(self):
        for bad in [dict(layout.DEFAULT,field_w=3),dict(layout.DEFAULT,offset_x=-10),dict(layout.DEFAULT,pitch_y=100),dict(layout.DEFAULT,cols=8.5),dict(layout.DEFAULT,top=float('nan')),dict(layout.DEFAULT,bar_h=16)]:
            with self.assertRaises(ValueError): layout.validate(bad)
        for s,n in [('1234567',1),('999999',2),('000001',0),('000001',1001),('1.0',1),('1',1.5)]:
            with self.assertRaises(ValueError): layout.numbers(s,n)
        self.assertEqual(layout.numbers('000000',1),(0,1))
        self.assertEqual(layout.numbers('999999',1),(999999,1))

    def test_raster_code128_modules(self):
        from reportlab.graphics.barcode.code128 import Code128
        # Independently inspect rendered black/white runs along the middle of the bars.
        for key in ('labelident', '21x65'):
            d=layout.validate(layout.BUILTINS[key]['layout'])
            doc=fitz.open(stream=layout.make_pdf(d,'000123',1),filetype='pdf')
            px=doc[0].get_pixmap(matrix=fitz.Matrix(600/72,600/72),colorspace=fitz.csGRAY)
            x,y,w,h=layout.field_rect(d,0)
            group_h=d['bar_h']+d['font_h']+0.8
            scan_y=y+(h-group_h)/2+d['bar_h']/2
            row=int(scan_y/25.4*600)
            start=int(x/25.4*600);end=int((x+w)/25.4*600)
            line=px.samples[row*px.stride+start:row*px.stride+end]
            first=next(i for i,v in enumerate(line) if v<128)
            last=max(i for i,v in enumerate(line) if v<128)
            runs=[];value=True
            for v in line[first:last+1]:
                on=v<128
                if on!=value: runs.append(0);value=on
                if not runs:runs.append(0)
                runs[-1]+=1
            module=(last-first+1)/68
            actual=[round(v/module) for v in runs]
            b=Code128('000123',barWidth=1,quiet=0); _=b.width
            expected=[ord(c.lower())-96 for c in b.decomposed]
            self.assertEqual(actual,expected)
            self.assertGreaterEqual(first/module,9.5)
            self.assertGreaterEqual((len(line)-last-1)/module,9.5)

if __name__=='__main__': unittest.main()
