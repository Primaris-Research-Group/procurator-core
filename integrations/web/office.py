"""0.34.2 (Nov 11): text from PowerPoint (.pptx) and Excel (.xlsx) originals, next to Word (.docx) in extract.py.

The owner sent a .pptx for review (Telegram and Drive) and the assistant could not read it. Office files are zip archives of
XML; we read only the parts that carry text, in the order the author set:
  pptx  slides in presentation order (ppt/presentation.xml), each "[Slide N] title", then the text boxes and tables (rows as
        "a | b | c"), then the speaker notes; hidden slides are marked; pictures and charts are counted, not described.
  xlsx  every sheet in workbook order, "## Sheet: name", one row per line with cells separated by " | " and blank cells kept
        in place; shared and inline strings resolved; formulas show their last calculated value. Dates stay Excel numbers
        unless a date format is obvious, which is noted.
Input is untrusted: DOCTYPE/ENTITY markup is refused, every part and the total are size-bounded, and slide/row counts are capped.
"""
import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree as ET

A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
PR = '{http://schemas.openxmlformats.org/package/2006/relationships}'
S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
C = '{http://schemas.openxmlformats.org/drawingml/2006/chart}'
PART_MAX = 50 * 1024 * 1024
TOTAL_MAX = 200 * 1024 * 1024
MAX_SLIDES = 1000
MAX_ROWS = 20000
MAX_TEXT = 5 * 1024 * 1024


def kind(data):
    """'docx', 'pptx', 'xlsx' or None for zip bytes."""
    if data[:2] != b'PK':
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
    except (zipfile.BadZipFile, ValueError):
        return None
    if 'word/document.xml' in names:
        return 'docx'
    if 'ppt/presentation.xml' in names:
        return 'pptx'
    if 'xl/workbook.xml' in names:
        return 'xlsx'
    return None


class Package:
    def __init__(self, data):
        self.z = zipfile.ZipFile(io.BytesIO(data))
        self.names = set(self.z.namelist())
        if sum(i.file_size for i in self.z.infolist()) > TOTAL_MAX:
            raise ValueError('The file expands to more than 200 MB; it cannot be read here.')

    def xml(self, name):
        info = self.z.getinfo(name)
        if info.file_size > PART_MAX:
            raise ValueError('A part of the file is too large to read.')
        raw = self.z.read(info)
        if b'<!DOCTYPE' in raw[:4096] or b'<!ENTITY' in raw:
            raise ValueError('Unsupported document markup.')
        return ET.fromstring(raw)

    def rels(self, part):
        """{rId: (type, absolute target)} for a part."""
        folder, base = posixpath.split(part)
        name = posixpath.join(folder, '_rels', base + '.rels')
        if name not in self.names:
            return {}
        out = {}
        for r in self.xml(name).iter(PR + 'Relationship'):
            if r.get('TargetMode') == 'External':
                continue
            target = r.get('Target') or ''
            path = posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join(folder, target))
            out[r.get('Id')] = (r.get('Type') or '', path)
        return out


def _paragraphs(node):
    """Text of each a:p under node, in order (line breaks and tabs kept)."""
    lines = []
    for p in node.iter(A + 'p'):
        parts = []
        for n in p.iter():
            if n.tag == A + 't':
                parts.append(n.text or '')
            elif n.tag == A + 'br':
                parts.append('\n')
            elif n.tag == A + 'tab':
                parts.append('\t')
        text = ''.join(parts).strip()
        if text:
            lines.append(text)
    return lines


def _table(tbl):
    rows = []
    for tr in tbl.iter(A + 'tr'):
        cells = [' '.join(_paragraphs(tc)) for tc in tr.findall(A + 'tc')]
        if any(cells):
            rows.append(' | '.join(cells))
    return rows


def _shapes(tree):
    """(title lines, body lines, pictures, charts) for a slide's shape tree, tables rendered as rows."""
    title, body, pics, charts = [], [], 0, 0
    def walk(node):
        nonlocal pics, charts
        for child in node:
            tag = child.tag
            if tag == P + 'sp':
                ph = child.find('.//' + P + 'nvPr/' + P + 'ph')
                kind_ = ph.get('type', '') if ph is not None else ''
                tx = child.find(P + 'txBody')
                lines = _paragraphs(tx) if tx is not None else []
                if kind_ in ('sldNum', 'dt', 'ftr'):
                    continue
                (title if kind_ in ('title', 'ctrTitle') else body).extend(lines)
            elif tag == P + 'grpSp':
                walk(child)
            elif tag == P + 'graphicFrame':
                tbl = child.find('.//' + A + 'tbl')
                if tbl is not None:
                    body.extend(_table(tbl))
                elif child.find('.//' + C + 'chart') is not None:
                    charts += 1
            elif tag == P + 'pic':
                pics += 1
    walk(tree)
    return title, body, pics, charts


def pptx_text(data):
    pkg = Package(data)
    pres = 'ppt/presentation.xml'
    rels = pkg.rels(pres)
    order = [rels[s.get(R + 'id')][1] for s in pkg.xml(pres).iter(P + 'sldId') if s.get(R + 'id') in rels]
    if not order:      # unusual writers: fall back to numeric file order
        order = sorted((n for n in pkg.names if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)), key=lambda n: int(re.findall(r'\d+', n)[-1]))
    out, total = [], 0
    for number, part in enumerate(order[:MAX_SLIDES], 1):
        if part not in pkg.names:
            continue
        root = pkg.xml(part)
        tree = root.find('.//' + P + 'spTree')
        title, body, pics, charts = _shapes(tree) if tree is not None else ([], [], 0, 0)
        head = ('[Slide %d]%s %s' % (number, ' (hidden)' if root.get('show') == '0' else '', ' / '.join(title))).rstrip()
        block = [head] + body
        extras = []
        if pics:
            extras.append('%d picture%s' % (pics, '' if pics == 1 else 's'))
        if charts:
            extras.append('%d chart%s' % (charts, '' if charts == 1 else 's'))
        if extras:
            block.append('(' + ', '.join(extras) + ' on this slide; not described)')
        for rtype, target in pkg.rels(part).values():
            if rtype.endswith('/notesSlide') and target in pkg.names:
                ntree = pkg.xml(target).find('.//' + P + 'spTree')
                notes = []
                if ntree is not None:
                    for sp in ntree.iter(P + 'sp'):
                        ph = sp.find('.//' + P + 'nvPr/' + P + 'ph')
                        if ph is not None and ph.get('type') == 'body':
                            notes += _paragraphs(sp)
                if notes:
                    block.append('Speaker notes: ' + '\n'.join(notes))
        text = '\n'.join(block)
        total += len(text)
        if total > MAX_TEXT:
            out.append('[Stopped: the presentation text is longer than 5 MB.]')
            break
        out.append(text)
    if len(order) > MAX_SLIDES:
        out.append('[Only the first %d slides were read.]' % MAX_SLIDES)
    return ('%d slides\n\n' % len(order) + '\n\n'.join(out)).strip()


def _col(ref):
    letters = re.match(r'[A-Z]+', ref or '')
    n = 0
    for ch in (letters.group(0) if letters else ''):
        n = n * 26 + ord(ch) - 64
    return n


def xlsx_text(data):
    pkg = Package(data)
    book = 'xl/workbook.xml'
    rels = pkg.rels(book)
    shared = []
    for rtype, target in rels.values():
        if rtype.endswith('/sharedStrings') and target in pkg.names:
            for si in pkg.xml(target).iter(S + 'si'):
                shared.append(''.join(t.text or '' for t in si.iter(S + 't')))
    sheets = [(s.get('name') or 'Sheet', s.get('state') or '', rels.get(s.get(R + 'id'), ('', ''))[1]) for s in pkg.xml(book).iter(S + 'sheet')]
    out, total = [], 0
    for name, state, part in sheets:
        if part not in pkg.names:
            continue
        lines, rows = ['## Sheet: %s%s' % (name, ' (hidden)' if state in ('hidden', 'veryHidden') else '')], 0
        for row in pkg.xml(part).iter(S + 'row'):
            cells = {}
            for c in row.findall(S + 'c'):
                t, v = c.get('t'), c.find(S + 'v')
                if t == 's' and v is not None and (v.text or '').isdigit() and int(v.text) < len(shared):
                    value = shared[int(v.text)]
                elif t == 'inlineStr':
                    value = ''.join(x.text or '' for x in c.iter(S + 't'))
                elif t == 'b' and v is not None:
                    value = 'TRUE' if v.text == '1' else 'FALSE'
                else:
                    value = (v.text or '') if v is not None else ''
                    f = c.find(S + 'f')
                    if not value and f is not None and f.text:
                        value = '=' + f.text      # a formula never calculated (files written by scripts)
                value = value.replace('\n', ' ').strip()
                if value:
                    cells[_col(c.get('r')) or len(cells) + 1] = value
            if cells:
                width = max(cells)
                lines.append(' | '.join(cells.get(i, '') for i in range(1, width + 1)))
                rows += 1
                if rows >= MAX_ROWS:
                    lines.append('[Only the first %d rows of this sheet were read.]' % MAX_ROWS)
                    break
        if rows == 0:
            lines.append('(empty)')
        text = '\n'.join(lines)
        total += len(text)
        if total > MAX_TEXT:
            out.append('[Stopped: the workbook text is longer than 5 MB.]')
            break
        out.append(text)
    return ('%d sheet%s. Formulas show their last calculated value; dates may appear as Excel day numbers.\n\n' % (len(sheets), '' if len(sheets) == 1 else 's') + '\n\n'.join(out)).strip()
