"""0.56.1: the task-log export (dashboard_export.py). The owner: "export all task logs (all tasks including main agent and all
subagents) to .csv or excel ... based on a date range ... accessible via the dashboard".

Covered: Eastern day boundaries (both days included, across the end of daylight time), every source, a helper's and a
verifier's parent, the 400-day and row caps (and that the page and the file say so), formula injection in both formats,
secrets redacted, health content absent, the .xlsx read back with zipfile and ElementTree, and the GET routes (signed-in
session only, attachment headers, nothing written by a GET).
"""
import csv
import datetime as dt
import http.cookies
import io
import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest import mock

import dashboard
import dashboard_assets
import dashboard_export as DEX
from broker import Broker
from dashboard import Dashboard, Server, handler_for
from test_dashboard import Provider, seed_state

NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'


def et(y, mo, d, h=0, mi=0, s=0):
    return dt.datetime(y, mo, d, h, mi, s, tzinfo=DEX.EASTERN).timestamp()


def utc_iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace('+00:00', 'Z')


def read_xlsx(data):
    """Rows of every sheet, by sheet name, read the way a spreadsheet would: workbook -> rels -> sheet, inline strings."""
    z = zipfile.ZipFile(io.BytesIO(data))
    names = set(z.namelist())
    for part in ('[Content_Types].xml', '_rels/.rels', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels', 'xl/styles.xml'):
        assert part in names, part
        ET.fromstring(z.read(part))          # every part is well-formed XML
    types = ET.fromstring(z.read('[Content_Types].xml'))
    overrides = {o.get('PartName') for o in types if o.tag.endswith('Override')}
    rels = {r.get('Id'): r.get('Target') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    out = {}
    for sh in ET.fromstring(z.read('xl/workbook.xml')).find('m:sheets', NS):
        target = 'xl/' + rels[sh.get(REL)]
        assert target in names and '/' + target in overrides, target
        rows = []
        for row in ET.fromstring(z.read(target)).find('m:sheetData', NS):
            cells = {}
            for c in row:
                ref = ''.join(ch for ch in c.get('r') if ch.isalpha())
                idx = 0
                for ch in ref:
                    idx = idx * 26 + ord(ch) - 64
                if c.get('t') == 'inlineStr':
                    cells[idx - 1] = ''.join(t.text or '' for t in c.iter('{%s}t' % NS['m']))
                else:
                    v = c.find('m:v', NS).text
                    cells[idx - 1] = float(v) if '.' in v or 'e' in v.lower() else int(v)
            rows.append([cells.get(i, '') for i in range(max(cells) + 1)] if cells else [])
        out[sh.get('name')] = rows
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.b = Broker(self.root / 'browser.sqlite3', Provider())
        seed_state(self.root / 'state')
        self.dash = Dashboard(self.b, self.root / 'state', str(self.root / 'dashboard.sqlite3'))
        self.b.dashboard = self.dash

    # ---- seeding the stores (example data only) ----
    def entry(self, t, title, kind='email', refs=(), mission='', source='mail'):
        with self.b.activity.db() as db:
            cur = db.execute('INSERT INTO activity(key,source,kind,title,status,details,refs,mission,started,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',
                             ('%s:k%f' % (source, t), source, kind, title, 'completed', 'DETAILS-NEVER-EXPORTED', json.dumps(list(refs)), mission, t, t))
            return cur.lastrowid

    def job(self, n, t, title, health=False, parts=True, verify=True):
        legs = [{'n': 1, 'session': 'agent:main:deepwork-%d-l1' % n, 'started': utc_iso(t + 60), 'ended': utc_iso(t + 660), 'outcome': 'ok', 'model': 'Example Lead', 'notes_added': 2}]
        doc = {'id': 'T-%d' % n, 'n': n, 'kind': 'job', 'status': 'done', 'title': title, 'request': 'REQUEST-NEVER-EXPORTED', 'created_ms': t * 1000,
               'finished_ms': (t + 1800) * 1000, 'legs': legs, 'notes': [{'at': t, 'heading': 'h', 'text': 'NOTE-NEVER-EXPORTED'}], 'result': 'RESULT-NEVER-EXPORTED',
               'setup': {'name': 'Research', 'lead': {'model': 'opus'}, 'helpers': {'max': 2, 'model': 'sonnet'}, 'health': health}, 'spent_usd': 0.75, 'origin': 'owner'}
        if parts:
            doc['parts'] = [{'k': 1, 'title': title + ' (part one)', 'request': 'PART-REQUEST-NEVER-EXPORTED', 'status': 'done', 'summary': 'HELPER-REPORT-NEVER-EXPORTED',
                             'finished': utc_iso(t + 900), 'legs': [{'n': 1, 'session': 'agent:main:deepwork-%d-p1-l1' % n, 'started': utc_iso(t + 120), 'ended': utc_iso(t + 900),
                                                                     'outcome': 'ok', 'model': 'Example Helper'}]}]
        if verify:
            doc['verify'] = {'status': 'pass', 'model': 'Example Verifier', 'report': 'VERIFIER-REPORT-NEVER-EXPORTED', 'round': 0}
            doc['verify_runs'] = 1
        self.b.work.put(doc)
        return doc

    def browser_task(self, tid, t, title, health=False, context_key='agent:main:telegram:direct:1', status='complete', session_status='open'):
        sid = 's' + tid[:15]
        with self.b.db() as db:
            db.execute('INSERT INTO sessions(id,request_id,provider_id,url,origin,practice,status,created,health) VALUES(?,?,?,?,?,?,?,?,?)',
                       (sid, 'r-' + sid, 'cloud', 'https://shop.example.com/', 'https://shop.example.com', 0, session_status, t, 'portal' if health else ''))
            db.execute('INSERT INTO web_tasks(id,request_id,spec,hash,status,reviewed,activated,expires,steps_used,context) VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (tid, 'q-' + tid, json.dumps({'session_id': sid, 'title': title, 'site_domain': 'portal.example.org' if health else 'shop.example.com', 'mode': 'research'}),
                        'h', status, t - 30, t, t + 3600, 3, json.dumps({'agentId': 'main', 'sessionKey': context_key, 'sessionId': 'x'})))
            db.execute('INSERT INTO task_events VALUES(?,?,?,?)', (tid, t + 60, 'model_cost', json.dumps({'usd': 0.02, 'tokens': 1500, 'model': 'example-model', 'estimated': True})))
            db.execute('INSERT INTO task_events VALUES(?,?,?,?)', (tid, t + 120, 'step', json.dumps({'status': 'completed', 'changed': True})))

    def packet(self, slug, t, summary, kind='research', n=50):
        with self.b.missions.db() as db:
            db.execute('INSERT INTO missions(slug,title,revision,status,created,updated,kind) VALUES(?,?,?,?,?,?,?)', (slug, 'Packet ' + slug, 'r1', 'active', t, t, kind))
            db.execute('INSERT INTO events(slug,request_id,thread,kind,summary,refs,outcome,at) VALUES(?,?,?,?,?,?,?,?)', (slug, 'req-' + slug, 't1', 'progress', summary, '[]', 'observed', t))
        self.b.work.put({'id': 'T-%d' % n, 'n': n, 'kind': 'packet', 'mission': slug, 'status': 'scheduled', 'title': 'Task packet ' + slug, 'created_ms': (t - 86400 * 30) * 1000,
                         'legs': [{'n': 4, 'session': 'agent:main:mission-' + slug, 'started': utc_iso(t), 'ended': utc_iso(t + 300), 'outcome': 'ok', 'model': 'Example Packet'}],
                         'notes': []})

    def usage(self, days, recent=()):
        (self.root / 'state' / 'procurator-admin' / 'usage.json').write_text(json.dumps({'version': 1, 'days': days, 'recent': list(recent)}))

    def export(self, **q):
        return self.dash.export_rows({k: [v] for k, v in q.items()})


class Ranges(Base):
    def test_both_days_are_included_in_eastern_time_across_the_end_of_daylight_time(self):
        # Nov 1 2026 is the day daylight time ends: the range runs from 00:00 EDT (-04:00) to 00:00 EST (-05:00) after Nov 2.
        inside = [et(2026, 11, 1, 0, 0, 0), et(2026, 11, 1, 23, 59, 59), et(2026, 11, 2, 23, 59, 59)]
        outside = [et(2026, 10, 31, 23, 59, 59), et(2026, 11, 3, 0, 0, 0)]
        for i, t in enumerate(inside + outside):
            self.entry(t, 'Entry %d' % i)
        rows, meta = self.export(**{'from': '2026-11-01', 'to': '2026-11-02', 'sources': 'activity'})
        self.assertEqual(sorted(r['title'] for r in rows), ['Entry 0', 'Entry 1', 'Entry 2'])
        self.assertEqual(rows[0]['time_eastern'], '2026-11-01T00:00:00-04:00')
        self.assertEqual(rows[-1]['time_eastern'], '2026-11-02T23:59:59-05:00')
        self.assertEqual((meta['from'], meta['to'], meta['rows'], meta['cut'], meta['range_cut']), ('2026-11-01', '2026-11-02', 3, False, False))
        one, _ = self.export(**{'from': '2026-11-02', 'to': '2026-11-02', 'sources': 'activity'})
        self.assertEqual([r['title'] for r in one], ['Entry 2'], 'a one-day range is that Eastern day')

    def test_bad_ranges_are_refused_with_a_reason(self):
        for q, why in (({'from': '2026-11-05', 'to': '2026-11-01'}, 'on or before'), ({'from': '11/01/2026'}, 'date like'), ({'to': '2026-02-30'}, 'not a real date'),
                       ({'sources': 'none'}, 'at least one source'), ({'sources': 'bogus'}, 'at least one source')):
            with self.assertRaises(ValueError) as e:
                self.export(**q)
            self.assertIn(why, str(e.exception))

    def test_a_long_range_is_cut_to_400_days_and_says_so(self):
        rows, meta = self.export(**{'from': '2024-01-01', 'to': '2026-12-01', 'sources': 'activity'})
        self.assertTrue(meta['range_cut'])
        self.assertEqual(meta['from'], (dt.date(2026, 12, 1) - dt.timedelta(days=399)).isoformat())
        self.assertIn('cut to the last 400 days', meta['summary'])

    def test_the_row_cap_keeps_the_newest_rows_and_says_so(self):
        for i in range(7):
            self.entry(et(2026, 11, 10, 9, i), 'Entry %d' % i)
        with mock.patch.object(DEX, 'MAX_ROWS', 4):
            rows, meta = self.export(**{'from': '2026-11-10', 'to': '2026-11-10', 'sources': 'activity'})
            data, _, _, _ = self.dash.export_file('xlsx', {'from': ['2026-11-10'], 'to': ['2026-11-10'], 'sources': ['activity']})
        self.assertEqual([r['title'] for r in rows], ['Entry 3', 'Entry 4', 'Entry 5', 'Entry 6'])
        self.assertEqual((meta['rows'], meta['total'], meta['cut']), (4, 7, True))
        self.assertIn('Cut: 7 rows match, and a file holds at most 4, so only the newest 4 are in it', meta['summary'])
        about = dict((r[0], r[1]) for r in read_xlsx(data)['About'][1:] if len(r) >= 2)
        self.assertIn('Cut: 7 rows match', about['cut'], 'the file itself says it was cut')

    def test_default_range_is_the_last_30_days(self):
        _, meta = self.dash.export_rows({})
        today = dt.datetime.fromtimestamp(time.time(), DEX.EASTERN).date()
        self.assertEqual((meta['from'], meta['to']), ((today - dt.timedelta(days=29)).isoformat(), today.isoformat()))
        self.assertEqual(meta['sources'], list(DEX.SOURCES))


class Sources(Base):
    def seed_all(self):
        t = et(2026, 11, 20, 10)
        self.usage({'2026-11-20': {'total': {'calls': 5}, 'model': 'anthropic/example-chat',
                                   'by': {'chat': {'calls': 3, 'input': 1000, 'output': 200, 'cacheRead': 5000, 'cacheWrite': 0, 'cost': 0.1, 'est': 0.05, 'turns': 2},
                                          'tasks': {'calls': 2, 'input': 800, 'output': 100, 'cacheRead': 0, 'cacheWrite': 0, 'cost': 0.3}}}},
                   recent=[{'key': 'run-abc', 'at': (t + 30) * 1000, 'src': 'chat', 'model': 'example-chat', 'tokens_in': 900, 'out': 100, 'cost': 0.01, 'calls': 2,
                            'tools': ['web_browser_open', 'activity_search']},
                           {'key': 'run-def', 'at': (t + 40) * 1000, 'src': 'tasks', 'model': 'example-chat', 'tokens_in': 1, 'out': 1}])
        self.job(9, t, 'Compare three printers')
        self.browser_task('bt1', t + 200, 'Find a printer price', context_key='agent:main:deepwork-9-p1-l1')
        self.browser_task('bt2', t + 300, 'Check an order page')
        self.packet('printers', t + 400, 'Read two reviews and noted prices')
        self.entry(t + 500, 'Sent the weekly summary')
        return t

    def test_every_source_is_present_with_stable_columns(self):
        self.seed_all()
        rows, meta = self.export(**{'from': '2026-11-20', 'to': '2026-11-20'})
        self.assertEqual(set(meta['by_source']), set(DEX.SOURCES))
        for r in rows:
            self.assertEqual(list(r), DEX.COLUMNS)
        kinds = {(r['source'], r['row_type']) for r in rows}
        for want in (('main', 'day'), ('main', 'reply'), ('usage', 'day'), ('task', 'task'), ('task', 'session'), ('helper', 'helper'), ('helper', 'session'),
                     ('verifier', 'verifier'), ('browser', 'browser_task'), ('packet', 'session'), ('packet', 'log'), ('activity', 'entry')):
            self.assertIn(want, kinds)
        day = next(r for r in rows if r['source'] == 'main' and r['row_type'] == 'day')
        self.assertEqual((day['tokens'], day['cost_usd'], day['cost_estimated'], day['model']), (6200, 0.15, 'yes', 'example-chat'))
        reply = next(r for r in rows if r['row_type'] == 'reply')
        self.assertEqual((reply['tokens'], reply['outcome'], reply['note']), (1000, '2 model calls', 'tools: web_browser_open, activity_search'))
        self.assertEqual(sum(1 for r in rows if r['row_type'] == 'reply'), 1, 'only the chat\'s replies are main-agent rows')
        task = next(r for r in rows if r['row_type'] == 'task')
        self.assertEqual((task['task_id'], task['agent'], task['model'], task['cost_usd'], task['duration_min']), ('T-9', 'Research', 'Example Lead', 0.75, 30.0))
        self.assertIn('1 helper', task['outcome']); self.assertIn('verifier pass', task['outcome'])
        bt = next(r for r in rows if r['task_id'] == 'bt1')
        self.assertEqual((bt['tokens'], bt['cost_usd'], bt['cost_estimated'], bt['model']), (1500, 0.02, 'yes', 'example-model'))
        self.assertIn('site shop.example.com', bt['note'])
        self.assertEqual(next(r for r in rows if r['task_id'] == 'bt2')['parent_id'], 'main', 'a browser task from the chat')
        log = next(r for r in rows if r['row_type'] == 'log')
        self.assertEqual((log['parent_id'], log['title']), ('packet:printers', 'Read two reviews and noted prices'))
        times = [r['time_eastern'] for r in rows]
        self.assertEqual(times, sorted(times), 'oldest first')

    def test_subagents_carry_their_parent(self):
        self.seed_all()
        rows, _ = self.export(**{'from': '2026-11-20', 'to': '2026-11-20'})
        by = {r['task_id']: r for r in rows}
        self.assertEqual(by['T-9/p1']['parent_id'], 'T-9')
        self.assertEqual(by['T-9/p1']['agent'], 'Research helper')
        self.assertEqual(by['T-9/p1/l1']['parent_id'], 'T-9/p1')
        self.assertEqual(by['T-9/l1']['parent_id'], 'T-9')
        self.assertEqual((by['T-9/v']['parent_id'], by['T-9/v']['status'], by['T-9/v']['model']), ('T-9', 'pass', 'Example Verifier'))
        self.assertEqual(by['bt1']['parent_id'], 'T-9/p1', 'a browser task a helper ran belongs to that helper')
        self.assertEqual(by['T-50/l4']['parent_id'], 'packet:printers')

    def test_sources_filter(self):
        self.seed_all()
        rows, meta = self.export(**{'from': '2026-11-20', 'to': '2026-11-20', 'sources': 'browser,helper'})
        self.assertEqual({r['source'] for r in rows}, {'browser', 'helper'})
        self.assertEqual(meta['sources'], ['helper', 'browser'])
        rows, _ = self.dash.export_rows({'from': ['2026-11-20'], 'to': ['2026-11-20'], 'sources': ['none', 'verifier']})
        self.assertEqual({r['source'] for r in rows}, {'verifier'}, 'the form sends repeated values beside its "none" marker')

    def test_nothing_that_is_not_a_summary_leaves(self):
        self.seed_all()
        data = self.dash.export_file('csv', {'from': ['2026-11-20'], 'to': ['2026-11-20']})[0] + self.dash.export_file('xlsx', {'from': ['2026-11-20'], 'to': ['2026-11-20']})[0]
        z = zipfile.ZipFile(io.BytesIO(self.dash.export_file('xlsx', {'from': ['2026-11-20'], 'to': ['2026-11-20']})[0]))
        everything = data.decode('utf-8', 'replace') + ''.join(z.read(n).decode() for n in z.namelist())
        for never in ('DETAILS-NEVER-EXPORTED', 'REQUEST-NEVER-EXPORTED', 'NOTE-NEVER-EXPORTED', 'RESULT-NEVER-EXPORTED', 'PART-REQUEST-NEVER-EXPORTED',
                      'HELPER-REPORT-NEVER-EXPORTED', 'VERIFIER-REPORT-NEVER-EXPORTED'):
            self.assertNotIn(never, everything)


class Safety(Base):
    def test_formula_cells_are_neutralised_in_both_formats(self):
        for i, title in enumerate(('=HYPERLINK("https://evil.example/","x")', '+1+2', '-3', '@SUM(A1)')):
            self.entry(et(2026, 11, 12, 9, i), title)
        for ch in ('=', '+', '-', '@', '\t', '\r'):
            self.assertEqual(DEX.neutral(ch + 'x'), "'" + ch + 'x')
        self.assertEqual((DEX.neutral('plain'), DEX.neutral(-3), DEX.neutral(0.5)), ('plain', -3, 0.5), 'numbers stay numbers')
        q = {'from': ['2026-11-12'], 'to': ['2026-11-12'], 'sources': ['activity']}
        body = self.dash.export_file('csv', q)[0].decode('utf-8-sig')
        titles = [r['title'] for r in csv.DictReader(io.StringIO(body))]
        self.assertEqual(titles, ['\'=HYPERLINK("https://evil.example/","x")', "'+1+2", "'-3", "'@SUM(A1)"])
        sheet = read_xlsx(self.dash.export_file('xlsx', q)[0])['Task logs']
        self.assertEqual([r[DEX.COLUMNS.index('title')] for r in sheet[1:]], titles)
        self.assertFalse(any(c.startswith(DEX.FORMULA) for r in sheet for c in r if isinstance(c, str)))

    def test_seeded_secrets_are_redacted(self):
        t = et(2026, 11, 14, 9)
        self.entry(t, 'Reset the login, password: Tr0ub4dor&3 saved')
        self.entry(t + 1, 'Paid with 4111 1111 1111 1111 at the shop')
        self.entry(t + 2, 'Key sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123 rotated')
        self.entry(t + 3, 'The verification code is 482913')
        self.job(12, t + 4, 'Update the account, passcode is 7781-secret')
        q = {'from': ['2026-11-14'], 'to': ['2026-11-14']}
        out = self.dash.export_file('csv', q)[0].decode('utf-8-sig')
        z = zipfile.ZipFile(io.BytesIO(self.dash.export_file('xlsx', q)[0]))
        out += ''.join(z.read(n).decode() for n in z.namelist())
        for secret in ('Tr0ub4dor', '4111 1111 1111 1111', '4111111111111111', 'sk-ant-api03', '482913', '7781-secret'):
            self.assertNotIn(secret, out)
        self.assertIn('Reset the login,', out)
        self.assertIn('[removed', out)

    def test_health_content_is_absent(self):
        t = et(2026, 11, 16, 9)
        self.b.health_taint.note({'clinician': 'Doctor Quillfeather'})            # a health-labeled value (example)
        self.job(20, t, 'Refill at Brambleton Pharmacy', health=True)
        self.job(21, t + 10, 'Call Doctor Quillfeather about the forms', parts=False, verify=False)
        self.browser_task('hb1', t + 20, 'Read lab results on the portal', health=True)
        self.entry(t + 30, 'Read lab results on the portal — portal.example.org', kind='browser_task', refs=['browser task hb1'], source='web')
        self.packet('skin', t + 40, 'Booked the dermatology follow-up for Tuesday', kind='health', n=60)
        self.entry(t + 50, 'Packet skin booked a visit', kind='mission', mission='skin')
        rows, _ = self.export(**{'from': '2026-11-16', 'to': '2026-11-16'})
        out = self.dash.export_file('csv', {'from': ['2026-11-16'], 'to': ['2026-11-16']})[0].decode('utf-8-sig')
        for word in ('Brambleton', 'Quillfeather', 'lab results', 'portal.example.org', 'dermatology', 'Tuesday', 'booked a visit'):
            self.assertNotIn(word, out)
        by = {r['task_id']: r for r in rows}
        self.assertEqual(by['T-20']['title'], DEX.HEALTH_WORDS)
        self.assertEqual((by['T-20']['status'], by['T-20']['cost_usd'], by['T-20']['model']), ('done', 0.75, 'Example Lead'), 'non-content fields stay')
        self.assertEqual(by['T-20/p1']['title'], DEX.HEALTH_WORDS)
        self.assertEqual(by['T-20/v']['title'], DEX.HEALTH_WORDS)
        self.assertNotIn('matter', by['T-20']['note'])
        self.assertEqual(by['T-21']['title'], DEX.HEALTH_WORDS, 'a title carrying a health-labeled value')
        self.assertEqual((by['hb1']['title'], by['hb1']['note']), (DEX.HEALTH_WORDS, 'health portal: words withheld; on cloud; mode research'))
        acts = [r for r in rows if r['source'] == 'activity']
        self.assertEqual([r['title'] for r in acts], [DEX.HEALTH_WORDS, DEX.HEALTH_WORDS])
        self.assertEqual(next(r for r in rows if r['row_type'] == 'log')['title'], DEX.HEALTH_WORDS)

    def test_health_check_failing_withholds_every_title(self):
        self.entry(et(2026, 11, 16, 9), 'An ordinary title')
        with mock.patch.object(self.b.health_taint, 'standing', side_effect=RuntimeError('db')):
            rows, meta = self.export(**{'from': '2026-11-16', 'to': '2026-11-16', 'sources': 'activity'})
        self.assertEqual(rows[0]['title'], DEX.HEALTH_WORDS)
        self.assertTrue(any('health check could not run' in n for n in meta['notes']))

    def test_unknown_health_state_withholds_browser_and_packet_words(self):
        t = et(2026, 11, 17, 9)
        self.browser_task('bx1', t, 'Compare two shops')
        self.entry(t + 5, 'Compare two shops — shop.example.com', kind='browser_task', refs=['browser task bx1'], source='web')
        self.packet('plain', t + 10, 'Noted two prices', n=61)
        with mock.patch.object(DEX.Collector, 'browser_health', lambda self: None), mock.patch.object(DEX.Collector, 'packet_kinds', lambda self: None):
            rows, _ = self.export(**{'from': '2026-11-17', 'to': '2026-11-17'})
        by = {r['task_id']: r for r in rows}
        self.assertEqual(by['bx1']['title'], DEX.HEALTH_WORDS)
        self.assertEqual([r['title'] for r in rows if r['source'] == 'activity'], [DEX.HEALTH_WORDS])
        self.assertEqual(next(r for r in rows if r['row_type'] == 'log')['title'], DEX.HEALTH_WORDS)

    def test_a_get_writes_nothing(self):
        # Tasks.row() marks a task on a closed browser expired; the export reads the table and never calls it.
        self.browser_task('old1', et(2026, 11, 18, 9), 'A task on a closed browser', status='active', session_status='closed')
        self.export(**{'from': '2026-11-18', 'to': '2026-11-18'})
        with self.b.db() as db:
            self.assertEqual(db.execute("SELECT status FROM web_tasks WHERE id='old1'").fetchone()['status'], 'active')


class Workbook(Base):
    def test_xlsx_reads_back_with_the_same_rows(self):
        t = et(2026, 11, 22, 8)
        self.job(30, t, 'Draft the quarterly letter <&> "quotes"')
        self.entry(t + 5, 'Ünïcödé title — ok')
        rows, meta = self.export(**{'from': '2026-11-22', 'to': '2026-11-22'})
        data, ctype, name, meta2 = self.dash.export_file('xlsx', {'from': ['2026-11-22'], 'to': ['2026-11-22']})
        self.assertEqual(ctype, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        self.assertEqual(name, 'procurator-task-logs-2026-11-22-to-2026-11-22.xlsx')
        self.assertTrue(data.startswith(b'PK'))
        book = read_xlsx(data)
        self.assertEqual(list(book), ['Task logs', 'About'])
        sheet = book['Task logs']
        self.assertEqual(sheet[0], DEX.COLUMNS)
        self.assertEqual(len(sheet) - 1, meta['rows'])
        for got, want in zip(sheet[1:], rows):
            want_cells = [want[c] for c in DEX.COLUMNS]
            got = got + [''] * (len(DEX.COLUMNS) - len(got))
            self.assertEqual(got, want_cells)
        self.assertIn('Draft the quarterly letter <&> "quotes"', [r[DEX.COLUMNS.index('title')] for r in sheet])
        about = {r[0]: r[1] for r in book['About'][1:] if len(r) >= 2}
        self.assertEqual((about['from'], about['to'], about['cut']), ('2026-11-22', '2026-11-22', 'no'))
        self.assertIn('health content', about['left out'])

    def test_csv_has_the_same_rows_and_a_bom_for_excel(self):
        self.job(31, et(2026, 11, 23, 8), 'Plan the trip')
        rows, _ = self.export(**{'from': '2026-11-23', 'to': '2026-11-23', 'sources': 'task'})
        data, ctype, name, _ = self.dash.export_file('csv', {'from': ['2026-11-23'], 'to': ['2026-11-23'], 'sources': ['task']})
        self.assertTrue(data.startswith(b'\xef\xbb\xbf'))
        self.assertEqual((ctype, name), ('text/csv; charset=utf-8', 'procurator-task-logs-2026-11-23-to-2026-11-23.csv'))
        back = list(csv.reader(io.StringIO(data.decode('utf-8-sig'))))
        self.assertEqual(back[0], DEX.COLUMNS)
        self.assertEqual(len(back) - 1, len(rows))
        self.assertEqual(back[1][DEX.COLUMNS.index('task_id')], rows[0]['task_id'])

    def test_an_empty_range_still_makes_valid_files(self):
        q = {'from': ['2020-01-01'], 'to': ['2020-01-02'], 'sources': ['activity']}
        self.assertEqual(read_xlsx(self.dash.export_file('xlsx', q)[0])['Task logs'], [DEX.COLUMNS])
        self.assertEqual(list(csv.reader(io.StringIO(self.dash.export_file('csv', q)[0].decode('utf-8-sig')))), [DEX.COLUMNS])

    def test_control_characters_do_not_break_the_xml(self):
        self.entry(et(2026, 11, 24, 8), 'bell\x07 and nul\x00 and ￾ end')
        book = read_xlsx(self.dash.export_file('xlsx', {'from': ['2026-11-24'], 'to': ['2026-11-24']})[0])
        self.assertIn('bell and nul and end', [r[DEX.COLUMNS.index('title')] for r in book['Task logs'][1:]])


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.server = Server(('127.0.0.1', 0), handler_for(self.dash))
        threading.Thread(target=self.server.serve_forever, daemon=True).start(); self.addCleanup(self.server.shutdown)
        self.base = 'http://127.0.0.1:%d' % self.server.server_address[1]
        self.entry(et(2026, 11, 25, 9), 'Sent the weekly summary')

    def get(self, path, cookie=None):
        req = urllib.request.Request(self.base + dashboard.ROOT + path, headers={'Cookie': dashboard.COOKIE + '=' + cookie} if cookie else {})
        try:
            r = urllib.request.build_opener(NoRedirect).open(req, timeout=20)
        except urllib.error.HTTPError as e:
            r = e
        try:
            return r.status, r.read(), r.headers
        finally:
            r.close()

    def link_session(self):
        token = self.dash.sessions.login_link().rsplit('/', 1)[1]
        return self.dash.sessions.login(token, 'test device')

    def test_downloads_need_a_signed_in_session(self):
        for path in ('/export/tasks.csv?from=2026-11-25&to=2026-11-25', '/export/tasks.xlsx?from=2026-11-25&to=2026-11-25'):
            status, body, _ = self.get(path)
            self.assertEqual(status, 401)
            self.assertNotIn(b'weekly summary', body)
        status, body, _ = self.get('/api/v1/export/tasks?from=2026-11-25&to=2026-11-25')
        self.assertEqual(status, 401)
        self.assertTrue(json.loads(body)['signed_out'])
        status, _, _ = self.get('/export/tasks.csv', cookie='forged.' + 'a' * 40)
        self.assertEqual(status, 401)

    def test_a_signed_in_session_downloads_both_formats_as_attachments(self):
        cookie = self.link_session()       # a Telegram-link session: reading needs any signed-in session (docs/api-v1.md)
        status, body, h = self.get('/export/tasks.csv?from=2026-11-25&to=2026-11-25&sources=activity&sources=none', cookie)
        self.assertEqual(status, 200)
        self.assertEqual(h['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(h['Content-Disposition'], 'attachment; filename="procurator-task-logs-2026-11-25-to-2026-11-25.csv"')
        self.assertEqual((h['X-Procurator-Export-Rows'], h['X-Procurator-Export-Cut'], h['Cache-Control'], h['X-Content-Type-Options']), ('1', '0', 'no-store', 'nosniff'))
        self.assertIn(b'Sent the weekly summary', body)
        status, body, h = self.get('/export/tasks.xlsx?from=2026-11-25&to=2026-11-25', cookie)
        self.assertEqual(status, 200)
        self.assertEqual(h['Content-Disposition'], 'attachment; filename="procurator-task-logs-2026-11-25-to-2026-11-25.xlsx"')
        self.assertIn('Sent the weekly summary', [r[DEX.COLUMNS.index('title')] for r in read_xlsx(body)['Task logs']])
        status, body, _ = self.get('/api/v1/export/tasks?from=2026-11-25&to=2026-11-25&sources=activity', cookie)
        j = json.loads(body)
        self.assertEqual((status, j['ok'], j['rows'], j['cut'], j['columns']), (200, True, 1, False, DEX.COLUMNS))
        status, body, _ = self.get('/export/tasks.csv?from=2026-12-05&to=2026-12-01', cookie)
        self.assertEqual(status, 400); self.assertIn(b'on or before', body)
        status, body, _ = self.get('/api/v1/export/tasks?from=2026-12-05&to=2026-12-01', cookie)
        self.assertEqual(status, 400); self.assertIn('on or before', json.loads(body)['error'])
        status, _, _ = self.get('/export/tasks.pdf', cookie)
        self.assertNotEqual(status, 200)

    def test_a_recovery_session_cannot_download(self):
        cookie = self.dash.sessions.issue('recovery', 'test device', 900)
        status, body, h = self.get('/export/tasks.csv?from=2026-11-25&to=2026-11-25', cookie)
        self.assertEqual(status, 303)
        self.assertNotIn(b'weekly summary', body)

    def test_a_cut_export_says_so_in_its_headers(self):
        cookie = self.link_session()
        status, _, h = self.get('/export/tasks.csv?from=2024-01-01&to=2026-11-25', cookie)
        self.assertEqual((status, h['X-Procurator-Export-Cut']), (200, '1'))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Page(Base):
    def test_activity_has_the_export_card(self):
        page = self.dash.page_activity({})
        self.assertIn('<h2>Export task logs</h2>', page)
        self.assertIn('id="export-form" action="%s/export/tasks.csv"' % dashboard.ROOT, page)
        self.assertIn('formaction="%s/export/tasks.csv">Download CSV</button>' % dashboard.ROOT, page)
        self.assertIn('formaction="%s/export/tasks.xlsx">Download Excel (.xlsx)</button>' % dashboard.ROOT, page)
        self.assertIn('type="date" id="ex-from" name="from"', page)
        for key in DEX.SOURCES:
            self.assertIn('name="sources" value="%s" checked' % key, page)
        self.assertIn('<input type="hidden" name="sources" value="none">', page)
        self.assertIn('at most 400 days and 20000 rows a file', page)
        self.assertIn('id="export-note" aria-live="polite"', page)
        self.assertNotIn('<form method="post"', page[page.index('Export task logs'):], 'downloads are plain GETs; no form here changes anything')

    def test_page_script_asks_the_api_and_parses(self):
        js = dashboard_assets.JS
        self.assertIn("api('/export/tasks?'+q.toString())", js)
        self.assertIn("sources:picked.join(',')||'none'", js)
        if not shutil.which('node'):
            self.skipTest('node not installed')
        out = subprocess.run(['node', '-e', 'new Function(process.argv[1])', js], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_manual_names_the_export(self):
        body = (Path(__file__).resolve().parents[1] / 'web-plugin' / 'manual' / 'dashboard.md').read_text(encoding='utf-8')
        self.assertIn('Export task logs', body)
        self.assertLess(len(body), 7000)


if __name__ == '__main__':
    unittest.main()
