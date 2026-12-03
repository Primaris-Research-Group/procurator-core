"""Task-log export (web 0.56.1, Dec 3 2026): every task the assistant ran in a date range, as CSV or Excel, from the dashboard.

The owner asked: "export all task logs (all tasks including main agent and all subagents) to .csv or excel, based on a date
range, accessible via the dashboard". The logs live in six stores; one export reads them all, read-only:

  source     store                                              one row per
  main       usage.json (web-plugin/usage.mjs)                  Eastern day of the chat (main agent), and each of the last 40
                                                                chat replies the meter keeps (model calls, tokens, tool names)
  task       work.sqlite3 tasks (deepwork.mjs, kind job)        background task (the lead agent), and each of its work sessions
  helper     the same record's parts                            helper (subagent T-7/p2, parent T-7), and each of its sessions
  verifier   the same record's verify                           verifier run (T-7/v, parent T-7): its verdict word only
  browser    browser.sqlite3 web_tasks + task_events            browser task (parent: the task, packet or chat that ran it)
  packet     work.sqlite3 tasks (kind packet) + missions.sqlite3  packet work session, and each packet log entry
  activity   activity.sqlite3                                   activity entry (title only, never its details)
  usage      usage.json and the Composer's ledger               Eastern day of each other meter source (background tasks, browser
                                                                tasks, packet work, calls, tests, Composer): totals, not tasks

Rows are tasks and sessions, not raw events: the event tables hold page steps and approvals whose details are page words, and a
task or a session is what the owner counts, prices and times. Every row has the same columns (COLUMNS).

What never leaves: passwords, codes, keys, tokens and card numbers (the packet validator's credential shapes and recall's scrub
rules replace them in every text cell); health content (a health task, packet, portal browser task or any title that carries a
health-labeled value keeps its id, times, status, model and cost, and its words are withheld: health details stay on the Health
tab and in private receipts); email bodies, page text, task results, helper reports and verifier reports (not read at all).
Titles and notes are the assistant's own short summaries, cut to 200 and 300 characters. A cell that a spreadsheet could take
for a formula (=, +, -, @, tab, carriage return) starts with an apostrophe, in both formats (OWASP CSV injection).

Reading needs any signed-in dashboard session (as every other read and download does); GET changes nothing.
"""
import csv
import datetime as dt
import io
import json
import re
import time
import zipfile
from types import SimpleNamespace

try:
    from zoneinfo import ZoneInfo
    EASTERN = ZoneInfo('America/New_York')
except Exception:  # pragma: no cover
    EASTERN = dt.timezone(dt.timedelta(hours=-5))

MAX_DAYS = 400          # the records' own retention (work.RETAIN_DAYS, activity.RETAIN_DAYS)
MAX_ROWS = 20000        # per file; the newest rows are kept and the page and the file say so
DEFAULT_DAYS = 30
TITLE_MAX = 200
NOTE_MAX = 300
COLUMNS = ['time_eastern', 'source', 'row_type', 'task_id', 'parent_id', 'agent', 'model', 'status', 'title', 'tokens', 'cost_usd',
           'cost_estimated', 'duration_min', 'outcome', 'note']
SOURCES = {'main': 'Main agent (your chat)', 'task': 'Background tasks', 'helper': 'Helpers (subagents)', 'verifier': 'Verifiers',
           'browser': 'Browser tasks', 'packet': 'Packet sessions and log', 'activity': 'Activity record', 'usage': 'Other model usage by day'}
USAGE_SOURCES = {'tasks': 'background tasks', 'browser': 'browser tasks', 'missions': 'packet work', 'phone': 'phone calls',
                 'tests': 'tests and pilots', 'composer': 'Packet Composer', 'other': 'other'}
HEALTH_WORDS = '(health: details stay on the Health tab)'
FORMULA = ('=', '+', '-', '@', '\t', '\r')
DAY = re.compile(r'^\d{4}-\d{2}-\d{2}$')
CONTROL = re.compile('[\u0000-\u001f\u007f-\u009f\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff\ufffe\uffff]')
XML_BAD = re.compile('[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff\ufffe\uffff]')
DEEPWORK = re.compile(r'agent:main:deepwork-(\d{1,6})-(?:p(\d)-)?')
MISSION = re.compile(r'agent:main:mission-([a-z0-9-]{2,24})')


# ---------------------------------------------------------------- cells
def redact(text):
    """Credential shapes out of one text: the packet validator's (passwords, codes, keys, bearer tokens, private keys, SSNs,
    Luhn-valid card numbers) and recall's scrub rules. Never returns the value it removed."""
    out = str(text or '')
    try:
        import recall          # first: its placeholders carry no word the packet shapes would match again
        for pattern, repl in recall.SCRUB:
            out = pattern.sub(repl, out)
    except Exception:
        pass
    try:
        import packets
        for kind, rx in packets.CREDENTIALS:
            out = rx.sub('[removed: %s]' % kind, out)

        def card(m):
            d = re.sub(r'\D', '', m.group())
            return '[removed: card number]' if 13 <= len(d) <= 19 and packets.luhn(d) and len(set(d)) >= 2 else m.group()
        out = packets.CARD.sub(card, out)
    except Exception:
        out = re.sub(r'\S', '*', out)        # the scanner could not load: nothing unchecked leaves
    return out


def plural(n, word):
    n = int(n or 0)
    return '%d %s' % (n, word if n == 1 else word[:-1] + 'ies' if word.endswith('y') else word + 's')


def text(value, cap):
    """One line, credentials out, at most cap characters."""
    s = ' '.join(CONTROL.sub(' ', str(value or '')).split())
    s = redact(s)
    return s if len(s) <= cap else s[:cap - 1].rstrip() + '…'


def neutral(value):
    """OWASP CSV injection: a text cell a spreadsheet could read as a formula starts with an apostrophe."""
    if isinstance(value, str) and value.startswith(FORMULA):
        return "'" + value
    return value


def iso(t):
    return dt.datetime.fromtimestamp(t, EASTERN).isoformat(timespec='seconds') if t else ''


def ts_of(value):
    """Seconds from epoch seconds, epoch milliseconds or an ISO time ('…Z'); None when there is none."""
    if isinstance(value, bool) or value is None or value == '':
        return None
    if isinstance(value, (int, float)):
        return value / 1000.0 if value > 1e11 else float(value)
    try:
        return dt.datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def minutes(a, b):
    return round(max(0.0, b - a) / 60.0, 1) if a and b else ''


def money(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ''
    return round(v, 4) if v > 0 else ''


# ---------------------------------------------------------------- the range
def parse_day(value, what):
    s = str(value or '').strip()
    if not DAY.match(s):
        raise ValueError('%s must be a date like 2026-12-03.' % what)
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        raise ValueError('%s is not a real date.' % what)


def window(frm, to, now):
    """(start, end, from_day, to_day, range_cut): Eastern midnight of `from` to Eastern midnight after `to` (both days
    included). A range longer than MAX_DAYS keeps its last MAX_DAYS days; an empty `from`/`to` means the last 30 days."""
    today = dt.datetime.fromtimestamp(now, EASTERN).date()
    d_to = parse_day(to, 'To') if to else today
    d_from = parse_day(frm, 'From') if frm else d_to - dt.timedelta(days=DEFAULT_DAYS - 1)
    if d_from > d_to:
        raise ValueError('From must be on or before To.')
    cut = (d_to - d_from).days + 1 > MAX_DAYS
    if cut:
        d_from = d_to - dt.timedelta(days=MAX_DAYS - 1)
    start = dt.datetime.combine(d_from, dt.time(0), EASTERN).timestamp()
    end = dt.datetime.combine(d_to + dt.timedelta(days=1), dt.time(0), EASTERN).timestamp()
    return start, end, d_from, d_to, cut


def parse_sources(value):
    """Source keys from 'a,b', ['a', 'b'] or ['a,b']; unknown words are dropped; nothing (or 'all') means every source. The
    page's form always sends 'none' beside its ticked boxes, so a form with no box ticked exports nothing, not everything."""
    items = value if isinstance(value, (list, tuple)) else [value]
    words = [w.strip().lower() for v in items for w in str(v or '').split(',') if w.strip()]
    if not words or 'all' in words:
        return list(SOURCES)
    return [k for k in SOURCES if k in words]


# ---------------------------------------------------------------- files
def to_csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_NONNUMERIC, lineterminator='\r\n')
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow([neutral(r.get(c, '')) if r.get(c) is not None else '' for c in COLUMNS])
    return ('﻿' + buf.getvalue()).encode('utf-8')     # the byte-order mark makes Excel read the file as UTF-8


def col(n):
    s = ''
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def xml_text(v):
    return XML_BAD.sub('', str(v)).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def sheet_xml(table, widths=None, header=True):
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if header:
        out.append('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>')
    if widths:
        out.append('<cols>%s</cols>' % ''.join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i + 1, i + 1, w) for i, w in enumerate(widths)))
    out.append('<sheetData>')
    for i, row in enumerate(table):
        cells = []
        for j, v in enumerate(row):
            ref = '%s%d' % (col(j), i + 1)
            style = ' s="1"' if header and i == 0 else ''
            if isinstance(v, bool) or v is None or v == '':
                continue
            if isinstance(v, (int, float)):
                cells.append('<c r="%s"%s><v>%s</v></c>' % (ref, style, repr(float(v)) if isinstance(v, float) else v))
            else:
                cells.append('<c r="%s"%s t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, xml_text(neutral(str(v)))))
        out.append('<row r="%d">%s</row>' % (i + 1, ''.join(cells)))
    out.append('</sheetData>')
    if header and len(table) > 1:
        out.append('<autoFilter ref="A1:%s%d"/>' % (col(len(table[0]) - 1), len(table)))
    out.append('</worksheet>')
    return ''.join(out)


def to_xlsx(rows, about):
    """A minimal SpreadsheetML workbook written with the standard library: sheet 1 "Task logs" (one row per task or session),
    sheet 2 "About" (the range, the sources, the caps and what is left out). Inline strings; one bold style for headers."""
    table = [COLUMNS] + [[r.get(c, '') for c in COLUMNS] for r in rows]
    widths = [26, 10, 10, 16, 16, 16, 20, 12, 60, 10, 10, 9, 10, 40, 40]
    files = {
        '[Content_Types].xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                               '<Default Extension="xml" ContentType="application/xml"/>'
                               '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                               '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                               '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                               '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                               '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                               '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>',
        '_rels/.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                       '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                       '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/></Relationships>',
        'docProps/core.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                             'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                             '<dc:title>PROCURATOR task logs</dc:title><dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created></cp:coreProperties>' % (
                                 dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')),
        'docProps/app.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                            '<Application>PROCURATOR</Application></Properties>',
        'xl/workbook.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                           '<sheet name="Task logs" sheetId="1" r:id="rId1"/><sheet name="About" sheetId="2" r:id="rId2"/></sheets>'
                           + ('<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">\'Task logs\'!$A$1:$%s$%d</definedName></definedNames>' % (
                               col(len(COLUMNS) - 1), len(table)) if len(table) > 1 else '') + '</workbook>',
        'xl/_rels/workbook.xml.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                                      '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
                                      '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        'xl/styles.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                         '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                         '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                         '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                         '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                         '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                         '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        'xl/worksheets/sheet1.xml': sheet_xml(table, widths),
        'xl/worksheets/sheet2.xml': sheet_xml([['item', 'value']] + [[k, v] for k, v in about], [22, 110]),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in ('[Content_Types].xml', '_rels/.rels', 'docProps/core.xml', 'docProps/app.xml', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels',
                     'xl/styles.xml', 'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml'):
            z.writestr(name, files[name])
    return buf.getvalue()


# ---------------------------------------------------------------- reading the stores
class Collector:
    """Rows for [start, end) from the broker's stores and the gateway's usage meter. Read-only."""

    def __init__(self, dash, start, end, sources):
        self.dash, self.b, self.start, self.end, self.sources = dash, dash.broker, start, end, set(sources)
        self.rows, self.notes, self.health_ok = [], [], True
        self.health_values = self.health_snapshot()
        self.health_packets = self.packet_kinds()          # None: unknown, so every packet's words are withheld
        self.health_browser = self.browser_health()        # None: unknown, so every browser task's words are withheld

    def within(self, t):
        return bool(t) and self.start <= t < self.end

    # -- health ------------------------------------------------------------
    def health_snapshot(self):
        """The health-labeled values (health_taint.py), read once without its housekeeping delete: a GET writes nothing."""
        taint = getattr(self.b, 'health_taint', None)
        if taint is None:
            return {}
        try:
            with taint.h.db() as db:
                out = {r['value']: r['kind'] for r in db.execute('SELECT value,kind FROM taint_values WHERE expires>=?', (time.time(),))}
                out.update(taint.standing(db))
            return out
        except Exception:
            self.health_ok = False      # the check could not run: titles are withheld (stricter, never looser)
            self.notes.append('The health check could not run, so every title and note was left out of this export.')
            return {}

    def health_text(self, value):
        if not self.health_ok:
            return True
        if not self.health_values or not value:
            return False
        try:
            import health_taint
            return bool(health_taint.Taint._hits(SimpleNamespace(values=lambda: self.health_values), str(value)[:60000]))
        except Exception:
            return True

    def words(self, value, cap, health=False):
        """A title or note: withheld for health, else one redacted line."""
        if health:
            return HEALTH_WORDS if value else ''
        if self.health_text(value):
            return HEALTH_WORDS
        return text(value, cap)

    def packet_kinds(self):
        """{slug} of health packets; None when the packet store could not be read (then no packet's words leave)."""
        m = getattr(self.b, 'missions', None)
        if m is None:
            return set()
        try:
            with m.db() as db:
                return {r['slug'] for r in db.execute("SELECT slug FROM missions WHERE kind='health'")}
        except Exception:
            return None

    def health_packet(self, slug):
        return self.health_packets is None or slug in self.health_packets

    def browser_health(self):
        """{browser task id} of tasks on a health portal browser; None when that could not be read."""
        try:
            out = set()
            with self.b.db() as db:
                hs = {r['id'] for r in db.execute("SELECT id FROM sessions WHERE COALESCE(health,'')<>''")}
                for r in db.execute('SELECT id,spec FROM web_tasks'):
                    try:
                        if json.loads(r['spec'] or '{}').get('session_id') in hs:
                            out.add(r['id'])
                    except ValueError:
                        out.add(r['id'])
            return out
        except Exception:
            return None

    def health_browser_task(self, tid):
        return self.health_browser is None or tid in self.health_browser

    # -- rows ----------------------------------------------------------------
    def add(self, t, source, **cells):
        if not self.within(t):
            return
        row = {c: '' for c in COLUMNS}
        row.update({k: v for k, v in cells.items() if v is not None})
        row['time_eastern'], row['source'], row['_t'] = iso(t), source, t
        self.rows.append(row)

    def collect(self):
        for key, fn in (('main', self.main_rows), ('usage', self.usage_rows), (None, self.work_rows), ('browser', self.browser_rows),
                        ('packet', self.packet_log_rows), ('activity', self.activity_rows)):
            if key is not None and key not in self.sources:
                continue
            try:
                fn()
            except Exception as e:
                self.notes.append('%s could not be read (%s); its rows are missing.' % (SOURCES.get(key or 'task'), type(e).__name__))
        return self.rows

    # main agent and other meter sources (usage.json; web-plugin/usage.mjs)
    def meter(self):
        d = self.dash.read_json(self.dash.state / 'procurator-admin' / 'usage.json', {}) or {}
        return d if isinstance(d.get('days'), dict) else {'days': {}}

    @staticmethod
    def day_start(key):
        try:
            return dt.datetime.combine(dt.date.fromisoformat(key), dt.time(0), EASTERN).timestamp()
        except ValueError:
            return None

    @staticmethod
    def bucket_cells(b):
        b = b if isinstance(b, dict) else {}
        n = lambda k: float(b.get(k) or 0)
        cost, est = n('cost'), n('est')
        return {'tokens': int(n('input') + n('output') + n('cacheRead') + n('cacheWrite')), 'cost_usd': money(cost + est), 'cost_estimated': 'yes' if est > 0.00005 else 'no'}

    def main_rows(self):
        d = self.meter()
        for key, day in sorted(d['days'].items()):
            chat = (day.get('by') or {}).get('chat') if isinstance(day, dict) else None
            if not isinstance(chat, dict) or not chat.get('calls'):
                continue
            c = self.bucket_cells(chat)
            self.add(self.day_start(key), 'main', row_type='day', task_id='main:' + key, agent='main', model=text(day.get('model'), 60).split('/')[-1],
                     status='recorded', title='Your chat: day total', outcome=plural(chat.get('calls'), 'model reply') + (
                     ', ' + plural(chat['turns'], 'turn') if chat.get('turns') else ''), note='model is the last one used that day', **c)
        for r in d.get('recent') or []:
            if not isinstance(r, dict) or r.get('src') != 'chat':
                continue
            t = ts_of(r.get('at'))
            cost = r.get('cost')
            tools = ', '.join(text(x, 40) for x in (r.get('tools') or [])[:8] if isinstance(x, str))
            self.add(t, 'main', row_type='reply', task_id='main:reply:' + text(r.get('key'), 40), parent_id='main', agent='main', model=text(r.get('model'), 60),
                     status='recorded', title='Your chat: one reply', tokens=int((r.get('tokens_in') or 0) + (r.get('out') or 0)) or '',
                     cost_usd=money(cost), cost_estimated='yes' if r.get('estimated') else 'no',
                     outcome=plural(r['calls'], 'model call') if r.get('calls') else '', note=('tools: ' + tools) if tools else '')
        if 'main' in self.sources:
            self.notes.append('Main agent: one row per Eastern day (the usage meter keeps 120 days) and one per reply for the last 40 replies only.')

    def usage_rows(self):
        d = self.meter()
        for key, day in sorted(d['days'].items()):
            for src, b in ((day.get('by') or {}).items() if isinstance(day, dict) else []):
                if src == 'chat' or not isinstance(b, dict) or not b.get('calls'):
                    continue
                self.add(self.day_start(key), 'usage', row_type='day', task_id='usage:%s:%s' % (text(src, 20), key), agent=text(src, 20),
                         status='recorded', title='Model usage by day: %s' % USAGE_SOURCES.get(src, text(src, 20)),
                         outcome=plural(b.get('calls'), 'model reply'), note='a day total: do not add it to the task rows of the same source',
                         **self.bucket_cells(b))
        comp = getattr(self.b, 'composer', None)
        if comp is not None:
            try:
                for key, b in (comp.daily(MAX_DAYS + 10) or {}).items():
                    if b.get('calls'):
                        self.add(self.day_start(key), 'usage', row_type='day', task_id='usage:composer:' + key, agent='composer', status='recorded',
                                 title='Model usage by day: Packet Composer', outcome=plural(b['calls'], 'model reply'), **self.bucket_cells(b))
            except Exception:
                pass

    # background tasks, helpers, verifiers and packet sessions (work.sqlite3; web-plugin/deepwork.mjs)
    def work_rows(self):
        work = getattr(self.b, 'work', None)
        if work is None or not ({'task', 'helper', 'verifier', 'packet'} & self.sources):
            return
        for doc in work.touched(self.start, self.end):
            if not isinstance(doc, dict):
                continue
            if doc.get('kind') == 'packet':
                if 'packet' in self.sources:
                    self.packet_sessions(doc)
                continue
            self.job(doc)

    @staticmethod
    def leg_status(outcome):
        o = str(outcome or '')
        return 'finished' if o == 'ok' else 'running' if o == 'running' else 'waited' if 'waiting' in o else 'lost' if o.startswith('lost') else 'stopped'

    def legs(self, source, legs, parent, tid_prefix, agent, health):
        for leg in legs or []:
            if not isinstance(leg, dict):
                continue
            a, b = ts_of(leg.get('started')), ts_of(leg.get('ended'))
            st = self.leg_status(leg.get('outcome'))
            self.add(a, source, row_type='session', task_id='%s/l%s' % (tid_prefix, text(leg.get('n'), 6)), parent_id=parent, agent=agent,
                     model=text(leg.get('model'), 60), status=st, title='Work session %s' % text(leg.get('n'), 6), duration_min=minutes(a, b),
                     outcome='' if st in ('finished', 'running') or health else text(leg.get('outcome'), NOTE_MAX),
                     note=('notes saved: %d' % int(leg['notes_added'])) if isinstance(leg.get('notes_added'), int) else '')

    def job(self, j):
        tid = text(j.get('id'), 12)
        setup = j.get('setup') if isinstance(j.get('setup'), dict) else {}
        health = bool(setup.get('health'))
        agent = text(setup.get('name'), 40) or 'not planned yet'
        legs = [x for x in (j.get('legs') or []) if isinstance(x, dict)]
        lead_model = next((x.get('model') for x in reversed(legs) if x.get('model')), None) or (setup.get('lead') or {}).get('model')
        created, finished = ts_of(j.get('created_ms')) or ts_of(j.get('created')), ts_of(j.get('finished_ms')) or ts_of(j.get('finished'))
        verify = j.get('verify') if isinstance(j.get('verify'), dict) else None
        if 'task' in self.sources:
            parts = [p for p in (j.get('parts') or []) if isinstance(p, dict)]
            outcome = '%s, %s%s%s%s' % (plural(len(legs), 'work session'), plural(len(j.get('notes') or []), 'note'),
                                         ', ' + plural(len(parts), 'helper') if parts else '', ', verifier ' + text(verify.get('status'), 20) if verify else '',
                                                               ', stopped at its budget' if j.get('budget_stop') else '')
            note = '; '.join(x for x in ('started by ' + text(j.get('origin'), 20) if j.get('origin') else '',
                                         'matter ' + text(j.get('matter'), 40) if j.get('matter') and not health else '',
                                         'health task: words withheld' if health else '',
                                         'cost counts the cost the gateway reports' if j.get('spent_usd') else '') if x)
            self.add(created, 'task', row_type='task', task_id=tid, agent=agent, model=text(lead_model, 60), status=text(j.get('status'), 20),
                     title=self.words(j.get('title'), TITLE_MAX, health), cost_usd=money(j.get('spent_usd')), cost_estimated='no' if j.get('spent_usd') else '',
                     duration_min=minutes(created, finished), outcome=outcome, note=note)
            self.legs('task', legs, tid, tid, agent, health)
        if 'helper' in self.sources:
            for p in j.get('parts') or []:
                if not isinstance(p, dict):
                    continue
                pid = '%s/p%s' % (tid, text(p.get('k'), 2))
                plegs = [x for x in (p.get('legs') or []) if isinstance(x, dict)]
                a = ts_of(plegs[0].get('started')) if plegs else created
                b = ts_of(p.get('finished')) or (ts_of(plegs[-1].get('ended')) if plegs else None)
                model = next((x.get('model') for x in reversed(plegs) if x.get('model')), None) or (setup.get('helpers') or {}).get('model')
                self.add(a, 'helper', row_type='helper', task_id=pid, parent_id=tid, agent=agent + ' helper', model=text(model, 60), status=text(p.get('status'), 20),
                         title=self.words(p.get('title'), TITLE_MAX, health), duration_min=minutes(a, b),
                         outcome=plural(len(plegs), 'work session'), note='cost is counted on its task')
                self.legs('helper', plegs, pid, pid, agent + ' helper', health)
        if 'verifier' in self.sources and (verify or j.get('verify_runs')):
            v = verify or {}
            t = finished or ts_of(j.get('updated')) or (ts_of(legs[-1].get('ended')) if legs else None) or created
            self.add(t, 'verifier', row_type='verifier', task_id=tid + '/v', parent_id=tid, agent='verifier', model=text(v.get('model'), 60),
                     status=text(v.get('status') or 'not recorded', 20), title=self.words(('Verifier of ' + str(j.get('title'))) if j.get('title') else '', TITLE_MAX, health),
                     outcome=plural(j.get('verify_runs') or 1, 'run') + (', after one fix round' if v.get('round') else ''),
                     note='' if health or not v.get('reason') else text('not run: ' + str(v.get('reason')), NOTE_MAX))

    def packet_sessions(self, j):
        slug = text(j.get('mission'), 24)
        health = self.health_packet(slug) or bool((j.get('setup') or {}).get('health') if isinstance(j.get('setup'), dict) else False)
        agent = text((j.get('setup') or {}).get('name') if isinstance(j.get('setup'), dict) else '', 40) or 'packet'
        for leg in j.get('legs') or []:
            if not isinstance(leg, dict):
                continue
            a, b = ts_of(leg.get('started')), ts_of(leg.get('ended'))
            st = self.leg_status(leg.get('outcome'))
            self.add(a, 'packet', row_type='session', task_id='%s/l%s' % (text(j.get('id'), 12), text(leg.get('n'), 6)), parent_id='packet:' + slug, agent=agent,
                     model=text(leg.get('model'), 60), status=st, title='Task packet %s: work session %s' % (slug, text(leg.get('n'), 6)), duration_min=minutes(a, b),
                     outcome='' if st in ('finished', 'running') or health else text(leg.get('outcome'), NOTE_MAX), note='health packet: words withheld' if health else '')

    def packet_log_rows(self):
        self.notes.append('Packet sessions: the last 30 per packet are kept. Packet log entries are the packet\'s own short reports (800 characters at most when written).')
        m = getattr(self.b, 'missions', None)
        if m is None:
            return
        with m.db() as db:
            rows = db.execute('SELECT e.id,e.slug,e.thread,e.kind,e.summary,e.outcome,e.at,m.kind mkind FROM events e LEFT JOIN missions m ON m.slug=e.slug '
                              'WHERE e.at>=? AND e.at<? ORDER BY e.at LIMIT ?', (self.start, self.end, MAX_ROWS * 2)).fetchall()
        for r in rows:
            health = r['mkind'] == 'health' or self.health_packet(r['slug'])
            self.add(r['at'], 'packet', row_type='log', task_id='packet:%s#%d' % (text(r['slug'], 24), r['id']), parent_id='packet:' + text(r['slug'], 24),
                     agent='packet', status=text(r['outcome'], 20), title=self.words(r['summary'], NOTE_MAX, health),
                     note='; '.join(x for x in ('kind ' + text(r['kind'], 20) if r['kind'] else '', 'thread ' + text(r['thread'], 24) if r['thread'] else '') if x))

    # browser tasks (browser.sqlite3; task_controller.py)
    def browser_rows(self):
        with self.b.db() as db:
            rows = [dict(r) for r in db.execute('SELECT w.id,w.spec,w.status,w.reviewed,w.activated,w.context,'
                                                '(SELECT MIN(ts) FROM task_events e WHERE e.task_id=w.id) first,(SELECT MAX(ts) FROM task_events e WHERE e.task_id=w.id) last '
                                                'FROM web_tasks w').fetchall()]
        for r in rows:
            t = r['activated'] or r['reviewed'] or r['first']
            try:
                spec = json.loads(r['spec'] or '{}')
            except ValueError:
                spec = {}
            health = self.health_browser_task(r['id'])
            if not self.within(t):
                continue
            try:
                m = self.b.tasks.metrics(r['id'])
            except Exception:
                m = {}
            parent = 'main'
            try:
                key = str((json.loads(r['context']) if r['context'] else {}).get('sessionKey') or '')
            except ValueError:
                key = ''
            dw, mi = DEEPWORK.search(key), MISSION.search(key)
            if dw:
                parent = 'T-%s%s' % (dw.group(1), '/p' + dw.group(2) if dw.group(2) else '')
            elif mi:
                parent = 'packet:' + mi.group(1)
            elif not key:
                parent = ''
            with self.b.db() as db:
                models = [json.loads(e['detail']).get('model') for e in db.execute("SELECT detail FROM task_events WHERE task_id=? AND kind='model_cost' AND detail IS NOT NULL ORDER BY ts", (r['id'],))]
            model = next((x for x in reversed(models) if x), '')
            outcome = ('%s (%d confirmed), %s, %s' % (plural(m.get('steps'), 'page action'), m.get('steps_completed') or 0, plural(m.get('owner_approvals'), 'approval'),
                                                      plural(m.get('takeovers'), 'takeover'))) if m else ''
            site = text(spec.get('site_domain') or re.sub(r'^https?://', '', str(spec.get('origin') or '')).split('/')[0], 80)
            note = '; '.join(x for x in ('health portal: words withheld' if health else ('site ' + site if site else ''), ('on ' + text(m.get('lane'), 10)) if m.get('lane') else '',
                                         'mode ' + text(spec.get('mode'), 20) if spec.get('mode') else '') if x)
            self.add(t, 'browser', row_type='browser_task', task_id=text(r['id'], 40), parent_id=parent, agent='browser task', model=text(model, 60),
                     status=text(r['status'], 20), title=self.words(spec.get('title'), TITLE_MAX, health), tokens=m.get('model_tokens') or '',
                     cost_usd=money(m.get('model_cost_usd')), cost_estimated=('yes' if m.get('model_cost_estimated') else 'no') if m.get('model_cost_usd') else '',
                     duration_min=m.get('minutes') if m.get('minutes') else minutes(t, r['last']), outcome=outcome, note=note)

    # the activity record (activity.sqlite3)
    def activity_rows(self):
        a = getattr(self.b, 'activity', None)
        if a is None:
            return
        with a.db() as db:
            rows = db.execute('SELECT id,source,kind,title,status,refs,mission,started,updated FROM activity WHERE started>=? AND started<? ORDER BY started LIMIT ?',
                              (self.start, self.end, MAX_ROWS * 2)).fetchall()
        for r in rows:
            try:
                refs = json.loads(r['refs'] or '[]')
            except ValueError:
                refs = []
            health = (bool(r['mission']) and self.health_packet(r['mission'])) or any(
                isinstance(x, str) and x.startswith('browser task ') and self.health_browser_task(x[13:]) for x in refs)
            self.add(r['started'], 'activity', row_type='entry', task_id='A-%d' % r['id'], parent_id=('packet:' + text(r['mission'], 24)) if r['mission'] else '',
                     agent='assistant report' if r['source'] == 'assistant' else 'system (%s)' % text(r['source'], 10), status=text(r['status'], 20),
                     title=self.words(r['title'], TITLE_MAX, health), duration_min=minutes(r['started'], r['updated']) if r['updated'] - r['started'] > 60 else '',
                     outcome=text(r['kind'], 20).replace('_', ' '), note='details are on the Activity page, not in this file')


# ---------------------------------------------------------------- the dashboard side
class ExportViews:
    """Mixed into dashboard.Dashboard: the export itself, its summary for the page, and its card on Activity."""

    def export_rows(self, query):
        """(rows, meta). query: a dict of lists (parse_qs) or of strings (the API's first values)."""
        one = lambda k: (query.get(k) or [''])[0] if isinstance(query.get(k), list) else (query.get(k) or '')
        start, end, d_from, d_to, range_cut = window(one('from'), one('to'), self.now())
        sources = parse_sources(query.get('sources', query.get('source')))
        if not sources:
            raise ValueError('Pick at least one source.')
        c = Collector(self, start, end, sources)
        rows = c.collect()
        rows.sort(key=lambda r: (r['_t'], r['source'], r['task_id']))
        total = len(rows)
        if total > MAX_ROWS:
            rows = rows[-MAX_ROWS:]       # the newest rows
        for r in rows:
            r.pop('_t', None)
        by = {}
        for r in rows:
            by[r['source']] = by.get(r['source'], 0) + 1
        meta = {'from': d_from.isoformat(), 'to': d_to.isoformat(), 'sources': sources, 'rows': len(rows), 'total': total, 'cut': total > len(rows),
                'range_cut': range_cut, 'by_source': by, 'columns': COLUMNS, 'max_rows': MAX_ROWS, 'max_days': MAX_DAYS, 'notes': c.notes}
        meta['summary'] = self.export_words(meta)
        return rows, meta

    @staticmethod
    def export_words(meta):
        out = '%d row%s, %s to %s (Eastern, both days included).' % (meta['rows'], '' if meta['rows'] == 1 else 's', meta['from'], meta['to'])
        if meta['range_cut']:
            out += ' The range was longer than %d days: it was cut to the last %d days.' % (meta['max_days'], meta['max_days'])
        if meta['cut']:
            out += ' Cut: %d rows match, and a file holds at most %d, so only the newest %d are in it. Narrow the range for the rest.' % (
                meta['total'], meta['max_rows'], meta['rows'])
        return out

    def export_summary(self, query):
        rows, meta = self.export_rows(query)
        return {k: v for k, v in meta.items()}

    def export_file(self, fmt, query):
        """(bytes, content type, file name, meta) for GET /export/tasks.csv and /export/tasks.xlsx."""
        if fmt not in ('csv', 'xlsx'):
            raise ValueError('Unknown format.')
        rows, meta = self.export_rows(query)
        name = 'procurator-task-logs-%s-to-%s.%s' % (meta['from'], meta['to'], fmt)
        if fmt == 'csv':
            return to_csv(rows), 'text/csv; charset=utf-8', name, meta
        about = [('exported', iso(self.now())), ('from', meta['from']), ('to', meta['to']), ('time zone', 'Eastern (America/New_York); both days included'),
                 ('sources', ', '.join(SOURCES[s] for s in meta['sources'])), ('rows', meta['rows']), ('rows in the range', meta['total']),
                 ('cut', meta['summary'] if (meta['cut'] or meta['range_cut']) else 'no'),
                 ('one row is', 'a task, a helper, a verifier run, a work session, a browser task, a packet log entry, an activity entry, or a day of model usage (row_type)'),
                 ('left out', 'passwords, codes, keys, tokens and card numbers; health content (health rows keep ids, times, status, model and cost); '
                              'email bodies, page text, task results and helper or verifier reports. Titles at most %d characters, notes %d.' % (TITLE_MAX, NOTE_MAX)),
                 ('cost', 'task rows count the cost the gateway reports; day rows add a list-price estimate where it reports none (cost_estimated yes). '
                          'Day rows are totals: do not add them to task rows.')] + [('note', n) for n in meta['notes']]
        return to_xlsx(rows, about), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', name, meta

    def export_card(self):
        esc = __import__('dashboard_assets').esc
        root = __import__('dashboard').ROOT
        today = dt.datetime.fromtimestamp(self.now(), EASTERN).date()
        frm = today - dt.timedelta(days=DEFAULT_DAYS - 1)
        boxes = ''.join('<label class="small" style="display:inline-block;margin-right:12px"><input type="checkbox" name="sources" value="%s" checked> %s</label>' % (
            esc(k), esc(v)) for k, v in SOURCES.items())
        return ('<section class="card" id="export"><h2>Export task logs</h2>'
                '<p class="sub">Every task in a date range: your chat (the main agent), background tasks, their helpers and verifiers, browser tasks, '
                'packet sessions and the activity record, one row per task or session. Eastern days, both included; at most %d days and %d rows a file. '
                'Never passwords, codes or card numbers, health details, email bodies or page text.</p>'
                '<form method="get" id="export-form" action="%s/export/tasks.csv">'
                '<div class="row"><div><label for="ex-from">From</label><input type="date" id="ex-from" name="from" value="%s" required></div>'
                '<div><label for="ex-to">To</label><input type="date" id="ex-to" name="to" value="%s" required></div></div>'
                '<fieldset style="border:0;padding:0;margin:8px 0 0"><legend class="small sub">Include</legend><input type="hidden" name="sources" value="none">%s</fieldset>'
                '<div class="actions"><button class="primary" formaction="%s/export/tasks.csv">Download CSV</button>'
                '<button formaction="%s/export/tasks.xlsx">Download Excel (.xlsx)</button></div></form>'
                '<p class="sub" id="export-note" aria-live="polite"></p></section>') % (
                    MAX_DAYS, MAX_ROWS, root, frm.isoformat(), today.isoformat(), boxes, root, root)
