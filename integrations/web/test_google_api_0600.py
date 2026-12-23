"""0.60.0: Google Calendar, Tasks, Contacts, Drive and Docs with the owner's own sign-in (google_api.py), against a stand-in Google that
keeps state and checks token and permission (fake_google.py). The mail service's own rules (approvals, request ids) run on top, unchanged."""
import importlib.util
import json
import os
import re
import subprocess
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

import google_api as G
from accounts import GOOGLE_OAUTH
from fake_google import FakeGoogle
from oauth_store import OAuthStore

REPO = Path(__file__).resolve().parents[2]
FULL = GOOGLE_OAUTH['own_scopes']
NOW = time.mktime((2026, 12, 22, 15, 0, 0, 0, 0, 0)) - time.timezone + 5 * 3600        # Dec 22 2026, 15:00 in New York


def store(folder, scopes=FULL, address='me@example.com', client=True):
    s = OAuthStore(str(Path(folder) / 'web.sqlite3'), secrets_dir=Path(folder) / 'secrets', providers={'google': GOOGLE_OAUTH},
                   post=lambda url, data: {'access_token': 'tok-1', 'refresh_token': 'ref-1', 'expires_in': '3600', 'scope': ' '.join(scopes)},
                   identities={'google': lambda t: [{'external_id': address, 'display': address, 'kind': 'person'}]})
    if client:
        d = Path(folder) / 'secrets' / 'oauth'
        d.mkdir(parents=True, exist_ok=True)
        (d / 'google-client.json').write_text('{"client_id":"123.apps.googleusercontent.com","client_secret":"x"}')
    return s


def connect(s):
    url = s.begin('google', 'https://box.example.org/assistant/dashboard/oauth/callback')
    url = url['url'] if isinstance(url, dict) else url
    import urllib.parse as up
    q = dict(up.parse_qsl(up.urlsplit(url).query))
    s.complete(q['state'], '4/0AbCdEf-sample-code')
    return q


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def api(self, scopes=FULL, connected=True):
        self.google = FakeGoogle(scopes)
        self.store = store(self.dir, scopes)
        if connected:
            self.asked = connect(self.store)
        return G.GoogleApi(self.store, state=self.dir, inbox=self.dir / 'inbox', http=self.google, now=lambda: NOW, tz='America/New_York')


class SignIn(Base):
    def test_one_sign_in_asks_for_everything_the_features_use(self):
        a = self.api()
        self.assertEqual(set(self.asked['scope'].split()), set(FULL))
        st = a.status()
        self.assertEqual((st['connected'], st['address']), (True, 'me@example.com'))
        self.assertTrue(all(st['features'].values()), st)

    def test_the_shared_client_does_not_ask_for_drive(self):
        s = store(self.dir / 'b', client=False) if (self.dir / 'b').mkdir() is None else None
        self.assertNotIn('https://www.googleapis.com/auth/drive', s.scopes('google'))
        self.assertIn('https://www.googleapis.com/auth/drive.file', s.scopes('google'))

    def test_a_box_left_unticked_is_named_and_the_rest_works(self):
        a = self.api([x for x in FULL if not x.endswith('/tasks')])
        self.assertTrue(a.run(['calendar', 'calendars'], 'pim')['calendars'])
        with self.assertRaisesRegex(G.GoogleError, 'Google Tasks was not ticked'):
            a.run(['tasks', 'lists'], 'pim')
        r = {c['feature']: c for c in a.test()['checks']}
        self.assertFalse(r['tasks']['ok'])
        self.assertTrue(r['calendar']['ok'] and r['docs']['ok'] and r['drive']['ok'] and r['contacts']['ok'])

    def test_not_connected_and_disconnected(self):
        a = self.api(connected=False)
        self.assertEqual(a.status()['connected'], False)
        for words, door in ((['calendar', 'calendars'], 'pim'), (['drive', 'search', 'x'], 'read')):
            with self.assertRaisesRegex(G.GoogleError, 'not connected yet'):
                a.run(words, door)
        with self.assertRaisesRegex(G.GoogleError, 'not connected yet'):
            a.workspace()
        connect(self.store)
        self.assertTrue(a.run(['drive', 'search', 'x'], 'read') == {'files': []})
        self.store.disconnect(self.store.list()['grants'][0]['id'])
        with self.assertRaisesRegex(G.GoogleError, 'not connected yet'):
            a.run(['drive', 'search', 'x'], 'read')

    def test_googles_refusals_in_plain_words(self):
        a = self.api()
        self.google.off = {'calendar'}
        with self.assertRaisesRegex(G.GoogleError, r'Google Calendar is switched off.*library/calendar-json\.googleapis\.com'):
            a.run(['calendar', 'calendars'], 'pim')
        self.assertIn('switched off', next(c for c in a.test()['checks'] if c['feature'] == 'calendar')['why'])
        self.google.off = set()
        self.google.token = 'another'
        with self.assertRaisesRegex(G.GoogleError, 'Connect Google again') as e:
            a.run(['calendar', 'calendars'], 'pim')
        self.assertNotIn('tok-1', str(e.exception))


class Commands(Base):
    def test_only_the_listed_commands_and_only_through_their_own_door(self):
        a = self.api()
        for words, door in ((['drive', 'delete', 'file0000000001'], 'docs'), (['drive', 'share', 'file0000000001'], 'docs'), (['gmail', 'send'], 'pim'), (['calendar', 'calendars'], 'read'),
                            (['drive', 'mkdir', 'x'], 'read'), (['drive', 'search', 'x'], 'docs'), (['calendar', 'delete', 'primary', 'e1'], 'read'), (['--readonly', 'tasks', 'add', '@default', '--title', 'x'], 'pim'),
                            (['drive', 'get', '../../x', '--json'], 'read'), (['drive', 'get', 'file0000000001', '--fields', 'id)&x=('], 'read'), (['calendar', 'events', 'primary', '--account', 'x'], 'pim'),
                            (['drive', 'upload', '/etc/passwd', '--name', 'x', '--parent', 'root', '--mime-type', 'text/html', '--convert-to', 'doc'], 'docs'), ('calendar', 'pim'), ([], 'pim')):
            with self.subTest(words), self.assertRaises(G.GoogleError):
                a.run(words, door)
        self.assertEqual(self.google.calls, [], 'nothing reached Google')
        with self.assertRaisesRegex(ValueError, 'Owner only'):
            a.call('google_pim', {'args': ['calendar', 'calendars']}, privileged=False)

    def test_events_windows_and_order(self):
        a = self.api()
        mk = lambda s, b, e: a.run(['calendar', 'create', 'primary', '--summary', s, '--from', b, '--to', e, '--timezone', 'America/New_York', '--send-updates', 'none'], 'pim')
        mk('Late', '2026-12-23T18:00:00-05:00', '2026-12-23T19:00:00-05:00')
        mk('Early', '2026-12-23T08:00:00-05:00', '2026-12-23T09:00:00-05:00')
        r = a.run(['--readonly', 'calendar', 'events', '--all', '--from', '2026-12-23', '--to', '2026-12-23', '--max', '25', '--timezone', 'America/New_York', '--sort', 'start'], 'pim')
        self.assertEqual([e['summary'] for e in r['events']], ['Early', 'Team lunch', 'Late'])
        self.assertEqual(r['events'][1]['calendar'], 'Team')
        w = self.google.calls[-1][2]
        self.assertEqual((w['timeMin'], w['timeMax']), ('2026-12-23T00:00:00-05:00', '2026-12-24T00:00:00-05:00'), 'a day given as the end counts whole')
        a.run(['calendar', 'events', 'primary', '--days', '1', '--max', '5', '--timezone', 'America/New_York'], 'pim')
        w = self.google.calls[-1][2]
        self.assertEqual((w['timeMin'], w['timeMax']), ('2026-12-22T00:00:00-05:00', '2026-12-23T00:00:00-05:00'), '"today" is the whole day')

    def test_drive_search_reads_by_name_and_content_and_survives_quotes(self):
        a = self.api()
        f1 = self.google.add_file("Mom's lease.pdf", text='nothing')
        f2 = self.google.add_file('notes.txt', text="see mom's lease")
        r = a.run(['drive', 'search', '--max', '10', '--', "mom's lease"], 'read')
        self.assertEqual([f['id'] for f in r['files']], [f1, f2])
        self.assertEqual(a.run(['drive', 'search', '--', '--all'], 'read'), {'files': []}, 'words that look like a flag are words')

    def test_files_come_back_by_name_only(self):
        a = self.api()
        f = self.google.add_file('a.pdf', text='PDF BYTES')
        r = a.call('google_read', {'args': ['drive', 'download', f, '--out', '-']})
        self.assertRegex(r['file'], r'^[a-f0-9]{32}\.bin$')
        p = self.dir / 'inbox' / r['file']
        self.assertEqual((p.read_text(), p.stat().st_mode & 0o777), ('PDF BYTES', 0o640))


class Mail(Base):
    """The mail service's calendar and task code (approvals, request ids, plain answers) on top of the new way in."""

    def pim(self, a):
        mail = REPO / 'integrations' / 'mail'
        spec = importlib.util.spec_from_file_location('google_pim_0600', mail / 'google_pim.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        import sqlite3
        db = self.dir / 'mail.sqlite3'
        sent = []

        class Provider:
            calendar_ready = staticmethod(lambda: a.status()['features']['calendar'])
            gog = staticmethod(lambda args, raw=None: json.loads(json.dumps(a.call('google_pim', {'args': args}, True)['json'])))
            telegram = staticmethod(sent.append)

        class Broker:
            provider = Provider()

            def db(self):
                c = sqlite3.connect(db)
                c.row_factory = sqlite3.Row
                return c
        return m.GooglePIM(Broker()), sent, m

    def test_own_events_at_once_guests_and_deletions_wait(self):
        a = self.api()
        pim, sent, m = self.pim(a)
        r = pim.call('cal_create', {'request_id': 'req-00001', 'summary': 'Dentist', 'start': '2026-12-24T10:00:00-05:00', 'end': '2026-12-24T11:00:00-05:00', 'reminders': ['popup:1h']}, False)
        eid = r['created']['id']
        ev = self.google.events['me@example.com'][eid]
        self.assertEqual(ev['reminders']['overrides'], [{'method': 'popup', 'minutes': 60}])
        self.assertEqual(self.google.calls[-1][2]['sendUpdates'], 'none')
        self.assertTrue(pim.call('cal_create', {'request_id': 'req-00001', 'summary': 'Dentist', 'start': '2026-12-24T10:00:00-05:00', 'end': '2026-12-24T11:00:00-05:00', 'reminders': ['popup:1h']}, False)['replayed'])
        self.assertEqual(len(self.google.events['me@example.com']), 1, 'a retry never adds a second event')
        w = pim.call('cal_create', {'request_id': 'req-00002', 'summary': 'Lunch', 'start': '2026-12-24T12:00:00-05:00', 'end': '2026-12-24T13:00:00-05:00', 'guests': ['pat@example.com']}, False)
        self.assertEqual((w['status'], len(self.google.events['me@example.com'])), ('awaiting_owner_approval', 1))
        line = re.search(r'/calapprove (\w+) (\w+)', sent[-1])
        with self.assertRaisesRegex(ValueError, 'Only the owner'):
            pim.call('cal_approve', {'id': line.group(1), 'hash': line.group(2)}, False)
        done = pim.call('cal_approve', {'id': line.group(1), 'hash': line.group(2)}, True)
        self.assertEqual((done['status'], done['result']['guests']), ('done', ['pat@example.com']))
        self.assertEqual(self.google.calls[-1][2]['sendUpdates'], 'all')
        up = pim.call('cal_update', {'request_id': 'req-00003', 'event_id': eid, 'start': '2026-12-24T15:00:00-05:00', 'end': '2026-12-24T16:00:00-05:00'}, False)
        self.assertEqual((up['updated']['start'], up['updated']['summary']), ('2026-12-24T15:00:00-05:00', 'Dentist'))
        pim.call('cal_delete_request', {'event_id': eid}, False)
        self.assertIn(eid, self.google.events['me@example.com'], 'a deletion waits')
        line = re.search(r'/calapprove (\w+) (\w+)', sent[-1])
        self.assertEqual(pim.call('cal_approve', {'id': line.group(1), 'hash': line.group(2)}, True)['status'], 'done')
        self.assertNotIn(eid, self.google.events['me@example.com'])

    def test_all_day_reminder_tasks_and_free_time(self):
        a = self.api()
        pim, sent, m = self.pim(a)
        r = pim.call('cal_create', {'request_id': 'req-00011', 'summary': 'Holiday', 'start': '2026-12-25', 'end': '2026-12-25', 'all_day': True}, False)
        self.assertEqual(self.google.events['me@example.com'][r['created']['id']]['end'], {'date': '2026-12-26'}, "Google's all-day end is the day after")
        r = pim.call('cal_reminder', {'request_id': 'req-00012', 'text': '- call the bank', 'at': '2026-12-23T18:00:00-05:00'}, False)
        self.assertEqual(r['created']['summary'].split(), ['Reminder:', '-', 'call', 'the', 'bank'])
        t = pim.call('tasks_add', {'request_id': 'req-00013', 'title': '-milk', 'due': '2026-12-24'}, False)['added']
        self.assertEqual((t['title'], t['due']), ('-milk', '2026-12-24T00:00:00.000Z'))
        self.assertEqual([x['title'] for x in pim.call('tasks_list', {}, False)['tasks']], ['-milk'])
        self.assertEqual(pim.call('tasks_complete', {'task_id': t['id']}, False)['completed']['status'], 'completed')
        self.assertEqual(pim.call('tasks_list', {}, False)['tasks'], [])
        self.assertEqual(len(pim.call('tasks_list', {'include_completed': True}, False)['tasks']), 1)
        busy = pim.call('cal_freebusy', {'start': '2026-12-23T00:00:00-05:00', 'end': '2026-12-24T00:00:00-05:00'}, False)
        self.assertIn('team@group.calendar.google.com', busy['busy']['calendars'])

    def test_contacts(self):
        a = self.api()
        self.assertEqual(a.run(['--readonly', 'contacts', 'search', 'lee', '--max', '5'], 'pim'), {'contacts': [{'name': 'Dr. Lee', 'email': 'lee@example.com', 'phone': '+1 614 555 0144'}]})

    def test_the_owners_time_zone(self):
        _, _, m = self.pim(self.api())
        f = self.dir / 'owner.json'
        old = os.environ.get('PROCURATOR_OWNER_FILE')
        os.environ['PROCURATOR_OWNER_FILE'] = str(f)
        try:
            for tz, want in (('America/Guayaquil', 'America/Guayaquil'), ('Nowhere/City', None)):
                f.write_text(json.dumps({'timezone': tz}))
                got = m.owner_tz()
                self.assertTrue(got == want if want else got != tz, got)
        finally:
            os.environ.pop('PROCURATOR_OWNER_FILE') if old is None else os.environ.__setitem__('PROCURATOR_OWNER_FILE', old)


@unittest.skipUnless(shutil.which('node'), 'no node')
class Documents(Base):
    """The real document service (google-output/core.cjs) and the Drive reader, talking to the module over a socket."""

    def node(self, a, script):
        import socketserver, threading
        run = self.dir / 'run'
        (run / 'inbox').mkdir(parents=True, exist_ok=True)
        a.inbox = run / 'inbox'
        (run / 'tools.sock').unlink(missing_ok=True)

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                q = json.loads(self.rfile.readline())
                try:
                    r = {'ok': True, 'result': a.call(q['action'], q['args'])} if q['action'].startswith('google') else {'ok': True, 'result': {'tainted': False, 'allowed': True}}
                except ValueError as e:
                    r = {'ok': False, 'error': str(e)}
                self.wfile.write(json.dumps(r).encode() + b'\n')
        srv = socketserver.ThreadingUnixStreamServer(str(run / 'tools.sock'), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            r = subprocess.run(['node', '-e', script.replace('SOCK', str(run / 'tools.sock')).replace('CORE', str(REPO / 'integrations/google-output/core.cjs')).replace('STATE', str(self.dir / 'state'))],
                               capture_output=True, text=True, timeout=60, env={**os.environ, 'PROCURATOR_DOC_INBOX': str(run / 'inbox'), 'PROCURATOR_BASE': '/nonexistent'})
        finally:
            srv.shutdown(); srv.server_close()
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertEqual(list((run / 'inbox').iterdir()), [], 'no file is left behind in the shared folder')
        return [json.loads(x) for x in r.stdout.strip().splitlines()]

    HEAD = """
const net=require('node:net'),real=net.createConnection;net.createConnection=(p,...r)=>real(String(p).startsWith('/run/procurator-web')?'SOCK':p,...r);
const c=require('CORE');const s=c.signinService(undefined,'STATE');
const go=async(n,a)=>{try{console.log(JSON.stringify(await s.call(n,a)))}catch(e){console.log(JSON.stringify({error:e.message}))}};
"""

    def test_make_correct_and_find_a_document(self):
        a = self.api()
        out = self.node(a, self.HEAD + """(async()=>{
await go('workspace_info',{});
await go('workspace_create_document',{request_id:'doc-000001',title:'Plan de viaje',sections:[{heading:'Día 1',paragraphs:['Llegar a Miami a las 9.','Hotel: Sol & Mar <reservado>.']}]});
await go('workspace_create_document',{request_id:'doc-000001',title:'Plan de viaje',sections:[{heading:'Día 1',paragraphs:['Llegar a Miami a las 9.','Hotel: Sol & Mar <reservado>.']}]});
})()""")
        self.assertNotIn('error', json.dumps(out), out)
        home = [f for f in self.google.files.values() if f['name'] == 'PROCURATOR']
        self.assertEqual(len(home), 1, "the assistant's own folder is made once")
        self.assertEqual(out[0]['folder_id'], home[0]['id'])
        self.assertTrue(out[1]['content_verified'])
        docs = [f for f in self.google.files.values() if f['mimeType'] == G.DOC]
        self.assertEqual(len(docs), 1, 'a retry never makes a second document')
        self.assertIn('Sol & Mar <reservado>', self.google.text[docs[0]['id']])
        did = docs[0]['id']
        out = self.node(a, self.HEAD + """(async()=>{
await go('workspace_edit_document',{request_id:'edit-00001',file_id:'%s',edits:[{find:'a las 9',replace:'a las 10'}]});
await go('workspace_create_folder',{request_id:'fold-00001',name:'Viajes'});
const f=(await s.call('workspace_create_folder',{request_id:'fold-00001',name:'Viajes'})).id;
await go('workspace_move_file',{request_id:'move-00001',file_id:'%s',destination_folder_id:f});
})()""" % (did, did))
        self.assertNotIn('error', json.dumps(out), out)
        self.assertIn('a las 10', self.google.text[did])
        self.assertIn('a las 9', ''.join(t for f, t in self.google.text.items() if f != did), 'the document as it was is kept')
        self.assertEqual([self.google.files[p]['name'] for p in self.google.files[did]['parents']], ['Viajes'])
        self.assertFalse([c for c in self.google.calls if c[0] == 'DELETE'])

    def test_a_document_outside_the_assistants_folder_is_not_changed(self):
        a = self.api()
        theirs = self.google.add_file('Contract', G.DOC, 'root', 'Rent is 900.')
        out = self.node(a, self.HEAD + "(async()=>{await go('workspace_edit_document',{request_id:'edit-00002',file_id:'%s',edits:[{find:'900',replace:'1'}]});})()" % theirs)
        self.assertIn('error', out[0])
        self.assertEqual(self.google.text[theirs], 'Rent is 900.')

    def test_not_connected_is_said_in_plain_words(self):
        a = self.api(connected=False)
        out = self.node(a, self.HEAD + "go('workspace_info',{})")
        self.assertIn('Google is not connected yet: Settings › Connections › Google', out[0]['error'])

    def test_the_drive_reader_and_the_gateways_drive_tools(self):
        a = self.api()
        doc = self.google.add_file('Lease', G.DOC, 'root', 'Rent is 900.\nDue on the 1st.')
        pdf = self.google.add_file('Scan.pdf', 'application/pdf', 'root', 'BYTES')
        reader = (REPO / 'integrations/web-plugin/docread.mjs').as_uri()
        out = self.node(a, """const net=require('node:net'),real=net.createConnection;net.createConnection=(p,...r)=>real(String(p).startsWith('/run/procurator-web')?'SOCK':p,...r);
const {askWeb}=require('CORE');import('%s').then(async m=>{const run=m.brokerRunner((args)=>askWeb('google_read',{args}),process.env.PROCURATOR_DOC_INBOX);
console.log(JSON.stringify(m.fileMeta(await run(['drive','get','%s','--json']))));
console.log(JSON.stringify(await run(['docs','cat','%s','--all-tabs','--max-bytes','0'])));
console.log(JSON.stringify((await run(['drive','download','%s','--out','-'],{buffer:true})).toString()));
process.exit(0)}).catch(e=>{console.error(e);process.exit(1)});""" % (reader, doc, doc, pdf))
        self.assertEqual((out[0]['name'], out[0]['mime']), ('Lease', G.DOC))
        self.assertEqual(out[1].strip(), 'Rent is 900.\nDue on the 1st.')
        self.assertEqual(out[2], 'BYTES')


if __name__ == '__main__':
    unittest.main()
