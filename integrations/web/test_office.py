"""0.34.2: PowerPoint (.pptx) and Excel (.xlsx) text, built from hand-made Office packages (no third-party libraries)."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import office
from extract import Extractor
import docread
from library import Library

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'


def rels(*items):
    body = ''.join('<Relationship Id="%s" Type="%s%s" Target="%s"/>' % i for i in items)
    return '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % body


def sp(text, ph=None):
    nv = '<p:nvSpPr><p:cNvPr id="2" name="x"/><p:cNvSpPr/><p:nvPr>%s</p:nvPr></p:nvSpPr>' % ('<p:ph type="%s"/>' % ph if ph else '')
    paras = ''.join('<a:p><a:r><a:t>%s</a:t></a:r></a:p>' % t for t in text)
    return '<p:sp>%s<p:txBody><a:bodyPr/>%s</p:txBody></p:sp>' % (nv, paras)


def slide(shapes, hidden=False):
    return '<?xml version="1.0"?><p:sld %s%s><p:cSld><p:spTree>%s</p:spTree></p:cSld></p:sld>' % (NS, ' show="0"' if hidden else '', shapes)


def pptx():
    table = ('<p:graphicFrame><a:graphic><a:graphicData><a:tbl>'
             '<a:tr><a:tc><a:txBody><a:p><a:r><a:t>Metric</a:t></a:r></a:p></a:txBody></a:tc><a:tc><a:txBody><a:p><a:r><a:t>Value</a:t></a:r></a:p></a:txBody></a:tc></a:tr>'
             '<a:tr><a:tc><a:txBody><a:p><a:r><a:t>A1c</a:t></a:r></a:p></a:txBody></a:tc><a:tc><a:txBody><a:p><a:r><a:t>7.2</a:t></a:r></a:p></a:txBody></a:tc></a:tr>'
             '</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')
    files = {
        'ppt/presentation.xml': '<?xml version="1.0"?><p:presentation %s><p:sldIdLst><p:sldId id="256" r:id="rId9"/><p:sldId id="257" r:id="rId8"/><p:sldId id="258" r:id="rId7"/></p:sldIdLst></p:presentation>' % NS,
        'ppt/_rels/presentation.xml.rels': rels(('rId9', REL, 'slide', 'slides/slide2.xml'), ('rId8', REL, 'slide', 'slides/slide1.xml'), ('rId7', REL, 'slide', 'slides/slide3.xml')),
        'ppt/slides/slide2.xml': slide(sp(['CPC November 2026'], 'ctrTitle') + sp(['Case presentation', 'Internal Medicine']) + sp(['3'], 'sldNum') + '<p:pic/>'),
        'ppt/slides/_rels/slide2.xml.rels': rels(('rId2', REL, 'notesSlide', '../notesSlides/notesSlide1.xml')),
        'ppt/notesSlides/notesSlide1.xml': '<?xml version="1.0"?><p:notes %s><p:cSld><p:spTree>%s%s</p:spTree></p:cSld></p:notes>' % (NS, sp(['1'], 'sldImg'), sp(['Open with the chief complaint.'], 'body')),
        'ppt/slides/slide1.xml': slide(sp(['Labs'], 'title') + table),
        'ppt/slides/slide3.xml': slide(sp(['Backup'], 'title') + '<p:grpSp>%s</p:grpSp>' % sp(['Grouped note']), hidden=True),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, body in files.items():
            z.writestr(name, body)
    return buf.getvalue()


S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def xlsx():
    files = {
        'xl/workbook.xml': '<?xml version="1.0"?><workbook %s><sheets><sheet name="Budget" sheetId="1" r:id="rId1"/><sheet name="Old" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>' % S,
        'xl/_rels/workbook.xml.rels': rels(('rId1', REL, 'worksheet', 'worksheets/sheet1.xml'), ('rId2', REL, 'worksheet', 'worksheets/sheet2.xml'), ('rId3', REL, 'sharedStrings', 'sharedStrings.xml')),
        'xl/sharedStrings.xml': '<?xml version="1.0"?><sst %s><si><t>Item</t></si><si><t>Cost</t></si><si><r><t>Ren</t></r><r><t>t</t></r></si></sst>' % S,
        'xl/worksheets/sheet1.xml': ('<?xml version="1.0"?><worksheet %s><sheetData>'
                                     '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                                     '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="C2"><f>B2*2</f><v>2400</v></c></row>'
                                     '<row r="3"><c r="A3" t="inlineStr"><is><t>Paid</t></is></c><c r="B3" t="b"><v>1</v></c></row>'
                                     '</sheetData></worksheet>') % S,
        'xl/worksheets/sheet2.xml': '<?xml version="1.0"?><worksheet %s><sheetData/></worksheet>' % S,
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, body in files.items():
            z.writestr(name, body)
    return buf.getvalue()


class Pptx(unittest.TestCase):
    def test_slides_in_presentation_order_with_titles_tables_notes(self):
        text = office.pptx_text(pptx())
        self.assertTrue(text.startswith('3 slides'))
        self.assertLess(text.index('[Slide 1] CPC November 2026'), text.index('[Slide 2] Labs'))
        self.assertLess(text.index('[Slide 2] Labs'), text.index('[Slide 3] (hidden) Backup'))
        self.assertIn('Case presentation\nInternal Medicine', text)
        self.assertIn('Speaker notes: Open with the chief complaint.', text)
        self.assertIn('Metric | Value\nA1c | 7.2', text)
        self.assertIn('Grouped note', text)
        self.assertIn('(1 picture on this slide; not described)', text)
        self.assertNotIn('\n3\n', text, 'slide-number placeholders are skipped')

    def test_kind_detection(self):
        self.assertEqual(office.kind(pptx()), 'pptx')
        self.assertEqual(office.kind(xlsx()), 'xlsx')
        self.assertEqual(docread.sniff(pptx()), 'pptx')
        self.assertIsNone(office.kind(b'PK\x03\x04garbage'))

    def test_hostile_markup_refused(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('ppt/presentation.xml', '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
        with self.assertRaises(ValueError):
            office.pptx_text(buf.getvalue())


class Xlsx(unittest.TestCase):
    def test_sheets_rows_and_values(self):
        text = office.xlsx_text(xlsx())
        self.assertIn('## Sheet: Budget\nItem | Cost\nRent |  | 2400\nPaid | TRUE', text)
        self.assertIn('## Sheet: Old (hidden)\n(empty)', text)
        self.assertTrue(text.startswith('2 sheets.'))


class Wiring(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ex = Extractor(Path(self.tmp.name) / 'cache')

    def test_extractor_reads_pptx_and_xlsx(self):
        for kind, data, word in (('pptx', pptx(), 'Labs'), ('xlsx', xlsx(), 'Rent')):
            rec = self.ex.start('drive:abc123' + kind, kind, data)
            self.assertEqual((rec['status'], rec['method']), ('done', 'original_' + kind))
            self.assertIn(word, rec['text'])

    def test_library_reads_new_pptx_and_upgrades_one_kept_unread(self):
        lib = Library(Path(self.tmp.name) / 'library', extractor=self.ex)
        it = lib.capture(pptx(), 'CPC_November_2026.pptx')
        self.assertEqual(it['status'], 'ready')
        self.assertIn('presentationml', it['mime'])
        # an item saved before 0.34.2 as "stored only"
        old = lib.capture(xlsx(), 'budget.xlsx')
        with lib.db() as db:
            db.execute("UPDATE items SET status='stored_only', mime='application/octet-stream', chars=0, parts=0 WHERE id=?", (old['id'],))
            db.execute('DELETE FROM parts WHERE item=?', (old['id'],))
        self.assertEqual(lib.refresh(), 1)
        again = lib.item(old['id'])
        self.assertEqual(again['status'], 'ready')
        self.assertIn('spreadsheetml', again['mime'])
        self.assertEqual(lib.refresh(), 0)

    def test_email_attachment_pptx_is_read(self):
        from email.message import EmailMessage
        m = EmailMessage()
        m['From'], m['To'], m['Subject'], m['Date'] = 'a@example.com', 'b@example.com', 'Deck', 'Tue, 10 Nov 2026 10:00:00 -0500'
        m.set_content('See attached.')
        m.add_attachment(pptx(), maintype='application', subtype='vnd.openxmlformats-officedocument.presentationml.presentation', filename='deck.pptx')
        self.assertIn('[Slide 2] Labs', docread.email_text(m.as_bytes()))


if __name__ == '__main__':
    unittest.main()
