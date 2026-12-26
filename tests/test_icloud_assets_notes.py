"""iCloud assets, Apple Notes (o4): the rules, the whole way to the Mac companion, and the companion itself, on made-up notes.

What runs here is Core's own code: apple() and MacCompanion, lanes, the relay's pull and result commands, the browser worker's job
handler and its Mac bridge, the companion's engine and notes.js. Node stands in for osascript, and harness.js for Notes. These are unit
tests: they do not show that the companion works on a Mac or with Apple Notes."""
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB, WORKER, MACOS = ROOT / 'integrations' / 'web', ROOT / 'integrations' / 'browser-worker', ROOT / 'integrations' / 'icloud-assets' / 'macos'
for p in (WEB, WORKER, ROOT / 'tests' / 'icloud_lab'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import icloud_assets_bridge as AB  # noqa: E402
import lanes  # noqa: E402
import mac_companion as lab  # noqa: E402
from icloud_assets import MacCompanion, apple, companion as rules, mac, windows as W  # noqa: E402
from test_icloud_assets_windows import relay, worker  # noqa: E402

MODEL = 'vendor/model-1'
SCOPE = {'account': 'acct', 'folders': ['f'], 'lists': [], 'epoch': 3}


def html(title, *lines):
    return '<div><h1>%s</h1></div>\n' % title + ''.join('<div>%s</div>\n' % (x or '<br>') for x in lines)


class Rules(unittest.TestCase):
    """apple() with a port that is a list of rows."""

    def setUp(self):
        self.rows = [self.note('n1', 'Trip', 'stay')]
        self.calls, self.asked, self.write, self.look = [], [], None, None

    def note(self, ref, title, body, **more):
        return {**{'id': ref, 'account': 'acct', 'folder': 'f', 'title': title, 'body': body, 'rev': '1', 'locked': False, 'shared': False}, **more}

    def port(self, op, job):
        if op == 'notes.list':
            return self.look() if self.look else deepcopy(self.rows)
        self.calls.append(job)
        return self.write(job)

    def yes(self, action):
        self.asked.append(action)
        return True

    def run_(self, op, redeem=None, **job):
        return apple(SCOPE, {'op': op, **job}, self.port, redeem or self.yes)

    def append(self, redeem=None, **more):
        return self.run_('notes.append', redeem, **{'id': 'n1', 'rev': '1', 'folder': 'f', 'text': '\nmore', **more})

    def add(self, job):
        self.rows[0].update(body=self.rows[0]['body'] + job['text'], rev='2')
        return 'n1'

    def test_two_notes_with_one_title_are_two_notes(self):
        self.rows.append(self.note('n2', 'Trip', 'go'))
        r = self.run_('notes.search', query='TRÍP')
        self.assertEqual((r['ids'], [x['excerpt'] for x in r['rows']]), (['n1', 'n2'], ['stay', 'go']))
        self.assertEqual(self.run_('notes.read', id='Trip')['status'], 'denied', 'a title is not an id')
        self.write = self.add
        self.assertEqual(self.append()['id'], 'n1')
        self.assertEqual(self.rows[1]['body'], 'go')

    def test_one_id_for_two_notes_is_nobodys_id(self):
        self.rows.append(self.note('n1', 'Other', 'SECRET'))
        self.assertEqual(self.run_('notes.read', id='n1')['status'], 'denied')
        self.assertEqual(self.append()['status'], 'denied')
        self.assertEqual(self.run_('notes.search', query='trip')['ids'], [])
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_only_plainly_private_notes_of_the_account_and_folders_exist(self):
        for more in ({'locked': True}, {'shared': True}, {'locked': None}, {'shared': None}, {'account': 'other'}, {'folder': 'g'}, {'rev': ''}, {'body': None}):
            self.rows = [{**self.note('n1', 'Trip', 'SECRET'), **more}]
            self.assertEqual(self.run_('notes.read', id='n1'), {'status': 'denied'}, more)
            self.assertEqual(self.append(), {'status': 'denied'}, more)
            self.assertNotIn('SECRET', str(self.run_('notes.search', query='trip')))
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_a_scope_that_is_not_one_allows_nothing(self):
        for scope in (None, {}, {**SCOPE, 'epoch': True}, {**SCOPE, 'epoch': 0}, {**SCOPE, 'account': ''}, {**SCOPE, 'folders': 'f'}, {**SCOPE, 'folders': [None]}):
            self.assertEqual(apple(scope, {'op': 'notes.read', 'id': 'n1'}, self.port, self.yes)['status'], 'denied')

    def test_a_job_is_exactly_one_of_the_known_ones(self):
        for op in ('notes.delete', 'notes.move', 'notes.edit', 'notes.list', '', None, ['notes.read']):
            self.assertEqual(self.run_(op, id='n1')['status'], 'denied')
        bad = [{'op': 'notes.read', 'id': 'n1', 'title': 'Trip'}, {'op': 'notes.read'}, {'op': 'notes.read', 'id': 7}, {'op': 'notes.search', 'query': 'a'},
               {'op': 'notes.search', 'query': 'x' * 101}, {'op': 'notes.create', 'folder': 'f', 'title': 'a\nb', 'text': 'x'},
               {'op': 'notes.create', 'folder': 'f', 'title': ' a', 'text': 'x'}, {'op': 'notes.create', 'folder': 'f', 'title': 'x' * 101, 'text': 'x'}]
        bad += [{'op': 'notes.append', 'id': 'n1', 'rev': '1', 'folder': 'f', 'text': t} for t in
                ('more', '\n', '\n \n', '\nmore\n', '\na\tb', '\na\x00', '\n\u202eabc', '\n\ufffc', '\na\u2028b', '\n' + 'x' * 8000, '\n' + 'ñ' * 7000, None, '\n\ud800')]
        for job in bad:
            self.assertEqual(apple(SCOPE, job, self.port, self.yes), {'status': 'invalid'}, job)
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_only_true_is_the_owners_yes(self):
        for answer in (False, None, 1, 'yes', {'approved': True}):
            self.assertEqual(self.append(lambda a: answer)['status'], 'denied')
        self.assertEqual(self.calls, [])

    def test_a_change_while_the_owner_decides_stops_the_write(self):
        def slow(action):
            self.rows[0].update(body='edited', rev='2')
            return True
        self.assertEqual(self.append(slow)['status'], 'stale')
        def moved(action):
            self.rows[0].update(folder='g')
            return True
        self.assertEqual(self.append(moved, rev='2')['status'], 'denied')
        self.assertEqual(self.calls, [])

    def test_nobody_can_change_the_action_on_its_way(self):
        def sly(action):
            action['text'] = '\nother'
            return True
        self.write = self.add
        self.assertEqual(self.append(sly)['status'], 'verified')
        self.assertEqual(self.calls[0]['text'], '\nmore')

    def test_an_end_nobody_saw_is_unknown_and_is_not_tried_again(self):
        def lost(job):
            self.add(job)
            raise TimeoutError('SECRET')
        self.write = lost
        r = self.append()
        self.assertEqual((r, len(self.calls)), ({'status': 'unknown', 'why': 'no_answer'}, 1))

    def test_only_what_reads_back_exactly_is_verified(self):
        def wrong_text(job): self.rows[0].update(body='stay more', rev='2'); return 'n1'
        def same_rev(job): self.rows[0].update(body='stay\nmore'); return 'n1'
        def nothing(job): return 'n1'
        def other_id(job): self.add(job); return 'n9'
        def no_id(job): self.add(job)
        def now_shared(job): self.add(job); self.rows[0]['shared'] = True; return 'n1'
        def twice(job): self.add(job); self.rows.append(dict(self.rows[0])); return 'n1'
        for w in (wrong_text, same_rev, nothing, other_id, no_id, now_shared, twice):
            self.setUp(); self.write = w
            self.assertEqual(self.append(), {'status': 'unknown', 'why': 'not_read_back'}, w.__name__)
            self.assertEqual(len(self.calls), 1)

    def test_a_new_note_is_new(self):
        self.write = lambda job: 'n1'
        self.assertEqual(self.run_('notes.create', folder='f', title='Trip', text='stay')['status'], 'unknown', 'the note that was there before is not the new one')

    def test_a_handoff_claims_nothing(self):
        for job in ({'op': 'notes.create', 'folder': 'f', 'title': 'Plan', 'text': 'Line'}, {'op': 'notes.append', 'id': 'n1', 'rev': '1', 'folder': 'f', 'text': '\nmore'},
                    {'op': 'notes.search', 'query': 'trip'}, {'op': 'notes.read', 'id': 'n1'}, {'op': 'notes.folders'}):
            r = apple(None, job, None, lambda a: self.fail('nothing to decide'))
            self.assertEqual((r['status'], r['done'], r['op']), ('handoff', False, job['op']))
            self.assertIn('Nothing has been done yet', r['steps']['en'])
            self.assertIn('Todavía no se ha hecho nada', r['steps']['es'])
        self.assertEqual(apple(None, {'op': 'notes.create', 'folder': 'f', 'title': 'Plan', 'text': 'Line'}, None, None)['draft'], {'title': 'Plan', 'text': 'Line'})
        self.assertEqual(apple(None, {'op': 'notes.delete', 'id': 'n1'}, None, None), {'status': 'denied'})


class Way(unittest.TestCase):
    """One Mac on the pull lane: worker, bridge, companion, notes.js."""

    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.mac = self.dir / 'mac'
        self.mac.mkdir()
        self.companion = lab.load(self.mac)
        self.model, self.asked = MODEL, []
        self.set(accounts=[{'id': 'A1', 'name': 'iCloud', 'folders': [
            {'id': 'F1', 'name': 'Home', 'notes': [{'id': 'N1', 'html': html('Trip', 'stay')}, {'id': 'N2', 'html': html('Trip', 'go &amp; see')},
                                                   {'id': 'N3', 'html': html('Trip locked', 'SECRET'), 'locked': True}, {'id': 'N4', 'html': html('Trip shared', 'SECRET'), 'shared': True}]},
            {'id': 'F2', 'name': 'Outside', 'notes': [{'id': 'N5', 'html': html('Trip outside', 'SECRET')}]},
            {'id': 'F3', 'name': 'Family', 'shared': True, 'notes': [{'id': 'N6', 'html': html('Trip family', 'SECRET')}]},
            {'id': 'F4', 'name': 'Inside family', 'parent': 'F3', 'notes': [{'id': 'N7', 'html': html('Trip inside', 'SECRET')}]}]}])
        self.who(['uuid-1', 501, 'user'], 'person-1')
        self.pairing = {'secret': 's' * 64, 'mac': 'mac', 'model': MODEL, 'notes_account': 'A1', 'folders': ['F1'], 'write': True, 'enabled': True, 'epoch': 5}
        self.pairing['user'], self.pairing['account'] = self.companion.live('s' * 64, 'A1')
        self.companion.save(self.pairing)
        relay.LANES = str(self.dir / 'lanes')
        relay.bhello('mac', {'version': '1', 'label': 'Mac'})
        self.lanes = lanes.Lanes(None, self.dir, poll=0.005)
        self.source = MacCompanion(self.lanes, self.dir, lambda: self.model)
        self.bridge = AB.MacBridge('', path=lambda: lab.__file__, spawn=lambda argv, **k: subprocess.Popen([*argv[:-1], str(self.mac), argv[-1]], **k))
        self.addCleanup(self.bridge.close)
        self.worker = worker.Worker.__new__(worker.Worker)
        self.worker.vault, self.worker.assets, self.jobs, self.drop = None, self.bridge, [], None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.pull, daemon=True); self.thread.start()
        self.addCleanup(self.thread.join, 5); self.addCleanup(self.stop.set)

    def pull(self):
        while not self.stop.is_set():
            try:
                job = relay.bpull('mac', {'wait': 0}, gone=lambda: False)['job']
            except FileNotFoundError:
                continue
            if job:
                op = job['frame']['op']
                self.jobs.append(op)
                r = self.worker.handle(job)
                relay.bresult('mac', job['id'], {'stdout': 'not json' if op == self.drop else json.dumps(r)})
            else:
                time.sleep(0.003)

    def world(self):
        return json.loads((self.mac / 'world.json').read_text())

    def set(self, **more):
        now = self.world() if (self.mac / 'world.json').exists() else {}
        (self.mac / 'world.json').write_text(json.dumps({**now, **more}))

    def who(self, *v):
        (self.mac / 'who.json').write_text(json.dumps(v))

    def notes(self, folder=0):
        return self.world()['accounts'][0]['folders'][folder]['notes']

    def change(self, i, **more):
        w = self.world()
        w['accounts'][0]['folders'][0]['notes'][i].update(more)
        self.set(**w)

    def pin(self):
        self.assertEqual(self.source.pin('mac', lambda a: True)['status'], 'paired')

    def yes(self, action):
        self.asked.append(action)
        return True

    def go(self, op, redeem=None, **job):
        return self.source.run('mac', {'op': op, **job}, redeem or self.yes)

    def find(self, text):
        """The one search result whose text has these words."""
        return next(r for r in self.go('notes.search', query='trip')['rows'] if text in r['excerpt'])

    def append(self, note, text='\nmore', **k):
        return self.go('notes.append', id=note['id'], rev=note['rev'], folder=note['folder'], text=text, **k)

    def log(self):
        return self.world().get('log') or []

    def writes(self):
        return [x for x in self.log() if x.startswith(('SET', 'MAKE'))]


class Enrolled(Way):
    def test_a_mac_that_was_not_enrolled_is_never_asked(self):
        r = self.go('notes.create', folder='f' * 32, title='Plan', text='Line')
        self.assertEqual((r['status'], r['done']), ('handoff', False))
        self.assertEqual((self.jobs, self.asked, self.log()), ([], [], []))

    def test_the_owner_decides_on_the_exact_binding_and_both_screens_show_one_code(self):
        seen = []
        self.assertEqual(self.source.pin('mac', lambda a: seen.append(a))['status'], 'denied')
        self.assertIsNone(self.source.pinned('mac'))
        self.assertEqual((seen[0]['op'], seen[0]['scope']['write'], seen[0]['code']), ('icloud_notes.pin', True, self.companion.code_of(self.pairing)))
        for raw in ('A1', 'F1', 'person-1', 'uuid-1'):
            self.assertNotIn(raw, json.dumps(seen), 'only keyed references leave the Mac')
        self.pin()
        self.assertEqual(self.source.path.name, 'mac.json')
        self.assertEqual(stat.S_IMODE(os.stat(self.source.path).st_mode), 0o600)
        self.assertEqual(self.source.unpin('mac')['status'], 'revoked')
        self.assertEqual(self.go('notes.folders')['status'], 'handoff')

    def test_search_covers_titles_and_text_of_the_picked_folders_only(self):
        self.pin()
        r = self.go('notes.search', query='tríp')
        self.assertEqual((r['status'], r['untrusted'], [x['title'] for x in r['rows']], r['hidden'], r['truncated']), ('ok', True, ['Trip', 'Trip'], 2, False))
        self.assertEqual([x['excerpt'] for x in self.go('notes.search', query='& SEE')['rows']], ['go & see'])
        self.assertNotIn('SECRET', json.dumps(r))
        self.assertEqual({x.split()[1] for x in self.log()}, {'N1', 'N2'}, 'the locked and the shared note were not even opened')
        self.assertEqual([f['name'] for f in self.go('notes.folders')['folders']], ['Home'])

    def test_read_create_and_append(self):
        self.pin()
        a = self.find('stay')
        self.assertEqual(self.go('notes.read', id=a['id'])['text'], 'stay')
        text = '\nmilk  &  <b>eggs</b>\n\n  "two" \\ ñ 🛒'
        r = self.append(a, text)
        self.assertEqual((r['status'], r['icloud']), ('verified', 'not confirmed'))
        self.assertEqual(self.asked, [{'op': 'notes.append', 'id': a['id'], 'rev': a['rev'], 'folder': a['folder'], 'text': text}])
        self.assertEqual(self.go('notes.read', id=a['id'])['text'], 'stay' + text)
        self.assertEqual(self.append(a)['status'], 'stale', 'the same action again')
        c = self.go('notes.create', folder=a['folder'], title='Trip', text='Line <one>\nLine two')
        self.assertEqual(c['status'], 'verified')
        self.assertNotEqual(c['id'], a['id'])
        self.assertEqual(self.go('notes.read', id=c['id'])['text'], 'Line <one>\nLine two')
        self.assertEqual(self.writes(), ['SET N1', 'MAKE made-1'])

    def test_references_of_locked_shared_and_outside_notes_open_nothing(self):
        self.pin()
        ref = lambda n: self.companion.keyed('s' * 64, 'note', n)
        for n in ('N3', 'N4', 'N5', 'N6', 'N9'):
            self.assertEqual(self.go('notes.read', id=ref(n))['status'], 'denied', n)
        self.assertEqual(self.go('notes.read', id='Trip')['status'], 'denied')
        self.assertEqual(self.go('notes.create', folder=self.companion.keyed('s' * 64, 'folder', 'F2'), title='x', text='x')['status'], 'denied')
        self.assertEqual((self.asked, self.log()), ([], []))

    def test_a_folder_inside_a_shared_one_is_shared(self):
        self.companion.save({**self.pairing, 'folders': ['F4']})
        self.pin()
        r = self.go('notes.search', query='trip')
        self.assertEqual((r['rows'], r['hidden']), ([], 1))
        self.assertEqual(self.go('notes.folders')['folders'], [])
        self.assertEqual(self.go('notes.create', folder=self.companion.keyed('s' * 64, 'folder', 'F4'), title='x', text='x')['status'], 'denied')
        self.assertEqual(self.writes(), [])

    def test_notes_that_would_lose_something_are_refused_before_the_owner_is_asked(self):
        self.pin()
        rich = [{'attachments': 1}, {'html': html('Trip', 'stay') + '<ul><li>one</li></ul>\n'}, {'html': html('Trip', '<u>stay</u>')}, {'html': html('Trip', '<a href="https://example.com">stay</a>')},
                {'html': html('Trip', '<span style="color: red">stay</span>')}, {'html': html('Trip', 'stay'), 'plain': 'Trip\nstay\n☑ done'}, {'html': html('Trip', 'stay #home')},
                {'html': html('Trip', 'stay') + '<object><table></table></object>'}]
        for more in rich:
            w = self.world(); w['accounts'][0]['folders'][0]['notes'][0] = {'id': 'N1', 'html': html('Trip', 'stay'), **more}; self.set(**w)
            self.assertEqual(self.append(self.find('stay'))['status'], 'unsafe', more)
        self.assertEqual((self.asked, self.writes()), ([], []))
        self.change(0, html=html('Trip', '<b>stay</b> and <i>rest</i>', '', '<span style="font-size: 18px">big</span>'))
        w = self.world(); w['accounts'][0]['folders'][0]['notes'][0].pop('plain', None); self.set(**w)
        self.assertEqual(self.append(self.find('stay'))['status'], 'verified')
        self.assertIn('<b>stay</b> and <i>rest</i>', self.notes()[0]['html'])

    def test_an_edit_at_any_moment_before_the_write_stops_it(self):
        self.pin()
        a = self.find('stay')
        def edit(action):
            self.change(0, html=html('Trip', 'edited'))
            return True
        self.assertEqual(self.append(a, redeem=edit)['status'], 'stale')
        a = self.find('edited')
        def later(action):                                    # the body is read twice more: when the action is checked, and by the write itself
            self.set(faults={'race': {'note': 'N1', 'html': html('Trip', 'edited again'), 'after': 2}})
            return True
        self.assertEqual(self.append(a, redeem=later)['status'], 'stale')
        self.assertEqual((self.notes()[0]['html'], self.writes()), (html('Trip', 'edited again'), []))

    def test_an_uncertain_write_is_unknown_and_happens_once(self):
        self.pin()
        for fault, wrote in (('lost', 1), ('before', 0)):
            for op in ('append', 'create'):
                self.set(faults={op: fault}, log=[])
                a = self.find('stay')
                r = self.append(a) if op == 'append' else self.go('notes.create', folder=a['folder'], title='Plan', text='x')
                self.assertEqual((r['status'], len(self.writes())), ('unknown', wrote), (op, fault))
        self.set(faults={}, log=[])
        self.drop = 'notes.append'                            # the answer is lost between the Mac and here
        self.assertEqual(self.append(self.find('stay'))['status'], 'unknown')
        self.assertEqual(len(self.writes()), 1)

    def test_formatting_that_changed_with_the_write_is_not_called_verified(self):
        self.pin()
        self.change(0, html=html('Trip', '<b>stay</b>'))
        self.set(faults={'append': 'garble'})
        self.assertEqual(self.append(self.find('stay'))['status'], 'unknown')

    def test_two_notes_with_one_id_are_refused(self):
        self.pin()
        a, w = self.find('stay'), self.world()
        w['accounts'][0]['folders'][0]['notes'].append({'id': 'N1', 'html': html('Trip', 'SECRET')})
        self.set(**w)
        self.assertEqual(self.go('notes.read', id=a['id'])['status'], 'denied')
        self.assertEqual((self.append(a)['status'], self.writes()), ('denied', []))

    def test_another_person_mac_account_model_or_scope_is_refused(self):
        self.pin()
        a = self.find('stay')
        for who in ((['uuid-2', 501, 'user'], 'person-1'), (['uuid-1', 501, 'user'], 'person-2'), (None, 'person-1'), (['uuid-1', 501, 'user'], None)):
            self.who(*who)
            self.assertEqual(self.go('notes.read', id=a['id'])['status'], 'mismatch', who)
        self.who(['uuid-1', 501, 'user'], 'person-1')
        self.model = 'vendor/other'
        self.assertEqual(self.go('notes.read', id=a['id'])['status'], 'mismatch')
        self.model = MODEL
        self.companion.save({**self.pairing, 'folders': ['F1', 'F2']})
        self.assertEqual(self.go('notes.read', id=a['id'])['status'], 'mismatch')
        w = self.world(); w['accounts'][0]['id'] = 'A2'; self.set(**w)
        self.companion.save(self.pairing)
        self.assertEqual(self.go('notes.read', id=a['id'])['status'], 'denied')

    def test_access_taken_away_while_the_owner_decides_stops_the_write(self):
        self.pin()
        def off(action):
            self.companion.save({**self.pairing, 'enabled': False})
            return True
        self.assertEqual(self.append(self.find('stay'), redeem=off)['status'], 'off')
        self.companion.save(self.pairing)
        def unpin(action):
            self.source.unpin('mac')
            return True
        self.assertEqual(self.append(self.find('stay'), redeem=unpin)['status'], 'mismatch')
        self.assertEqual(self.writes(), [])

    def test_a_mac_paired_for_reading_does_not_write(self):
        self.companion.save({**self.pairing, 'write': False})
        self.pin()
        a = self.find('stay')
        self.assertEqual(self.append(a)['status'], 'read_only')
        frame = {'v': 1, 'id': '0' * 16, 'op': 'notes.append', 'bind': self.companion.bind_of(self.pairing), 'folder': a['folder'], 'item': a['id'], 'rev': a['rev'], 'text': '\nx'}
        self.assertEqual(self.bridge.handle({'frame': frame})['error'], 'read_only', 'and the companion says so itself')
        self.assertEqual((self.asked, self.writes()), ([], []))

    def test_macos_saying_no_and_a_mac_that_is_away_are_said_plainly(self):
        self.pin()
        self.set(faults={'denied': True})
        self.assertEqual(self.go('notes.search', query='trip')['status'], 'permission')
        self.lanes.now = lambda: time.time() + 1000
        self.assertEqual(self.go('notes.search', query='trip')['status'], 'offline')

    def test_one_job_at_a_time(self):
        self.pin()
        a, inner = self.find('stay'), []
        def during(action):
            inner.append(self.go('notes.read', id=a['id'])['status'])
            return False
        self.append(a, redeem=during)
        self.assertEqual(inner, ['busy'])


class Companion(unittest.TestCase):
    """The program at the Mac, without a Mac."""

    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.c = lab.load(self.dir)
        (self.dir / 'who.json').write_text('[["uuid-1", 501, "user"], "person-1"]')
        self.c.capabilities = lambda app=None: ('4.0', [])

    def pair(self, *typed, argv=('--mac', 'mac', '--model', MODEL), accounts=None):
        answers, out = iter(typed), io.StringIO()
        accounts = accounts or [{'id': 'A0', 'name': 'On My Mac', 'folders': []}, {'id': 'A1', 'name': 'iCloud', 'folders': [
            {'id': 'F1', 'name': 'Home', 'shared': False}, {'id': 'F2', 'name': 'Family', 'shared': True}, {'id': 'F3', 'name': 'Recently Deleted', 'shared': False}, {'id': 'F4', 'name': 'Work', 'shared': False}]}]
        with redirect_stdout(out):
            code = self.c.pair(list(argv), read=lambda: next(answers) + '\n', ask=lambda cmd: accounts)
        return code, out.getvalue()

    def test_pairing_offers_private_folders_and_needs_the_owners_word(self):
        code, out = self.pair('2', '2', 'PRIVATE')
        self.assertEqual(code, 0, out)
        self.assertNotIn('Family', out); self.assertNotIn('Recently Deleted', out)
        p = self.c.load()
        self.assertEqual((p['notes_account'], p['folders'], p['write'], p['enabled']), ('A1', ['F4'], False, True))
        self.assertIn(self.c.code_of(p), out)
        self.assertEqual(stat.S_IMODE(os.stat(self.dir / 'pairing.json').st_mode), 0o600)
        code, _ = self.pair('2', '1 2', 'PRIVADO', argv=('--mac', 'mac', '--model', MODEL, '--write'))
        again = self.c.load()
        self.assertEqual((again['folders'], again['write']), (['F1', 'F4'], True))
        self.assertGreater(again['epoch'], p['epoch'])
        self.assertNotEqual(again['secret'], p['secret'], 'old references mean nothing any more')

    def test_anything_else_changes_nothing(self):
        for typed in (['3'], ['0'], ['x'], ['1 2'], ['2', ''], ['2', '9'], ['2', '1 1'], ['2', '1', 'yes']):
            self.assertEqual(self.pair(*typed)[0], 1, typed)
        self.assertEqual(self.pair(argv=('--mac', 'My Mac', '--model', MODEL))[0], 1)
        self.assertEqual(self.pair(argv=('--mac', 'mac', '--model', MODEL, '--all'))[0], 1)
        (self.dir / 'who.json').write_text('[["uuid-1", 501, "user"], null]')
        self.assertEqual(self.pair('2', '1', 'PRIVATE')[0], 1, 'macOS does not say which account')
        self.assertIsNone(self.c.load())

    def test_disable_and_revoke(self):
        self.pair('2', '1', 'PRIVATE')
        with redirect_stdout(io.StringIO()):
            self.c.switch(False)
            self.assertFalse(self.c.load()['enabled'])
            self.c.revoke()
            self.assertIsNone(self.c.load())
            self.assertEqual((self.c.revoke(), self.c.switch(True)), (0, 1))

    def test_a_pairing_others_can_read_is_no_pairing(self):
        self.pair('2', '1', 'PRIVATE')
        os.chmod(self.dir / 'pairing.json', 0o644)
        self.assertIsNone(self.c.load())

    def test_the_diagnostic_passes_on_made_up_notes(self):
        self.c.OSASCRIPT = [self.c.OSASCRIPT[0], self.c.OSASCRIPT[2]]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.c.diagnose(), 0, out.getvalue())
        self.assertEqual(W.pairing_code(self.c.bind_of(self.c.SYNTHETIC), self.c.scope_of(self.c.SYNTHETIC)), '8E64-5DFD-6AC6-0221', 'the vector diagnose checks')

    def test_text_becomes_html_that_says_the_same(self):
        for text in ('a', '', '  two  spaces ', '<b>&amp;</b>', 'a\n\n b', '"x" \'y\'', '🛒 ñ'):
            self.assertEqual(self.c.Lines(self.c.as_html(text)).plain(), text)
        for bad in ('x', '<div>a', '<div><div>a</div></div>', '<div><b>a</div></b>', '<div class="x">a</div>', '<div>a<img src="x"></div>', '<div>a<!-- x --></div>', '<ol><li>a</li></ol>'):
            with self.assertRaises(self.c.Refusal):
                self.c.Lines(bad)

    def test_a_write_that_is_already_late_is_not_started(self):
        raw = {'id': 'N1', 'folder': 'F1', 'name': 'Trip', 'plaintext': 'Trip\nstay', 'body': html('Trip', 'stay'), 'modified': 'm', 'attachments': 0, 'locked': False, 'shared': False}
        asked, clock = [], [0.0]
        def ask(cmd, **k):
            asked.append(cmd); clock[0] += 10
            return [{'id': 'F1', 'notes': ['N1']}] if cmd == 'ids' else raw
        self.pair('2', '1', 'PRIVATE', argv=('--mac', 'mac', '--model', MODEL, '--write'))
        p = self.c.load()
        e = self.c.Engine(lambda: p, ask, clock=lambda: clock[0])
        r = e.handle({'v': 1, 'id': '0' * 16, 'op': 'notes.append', 'bind': self.c.bind_of(p), 'folder': self.c.scope_of(p)['notes'][0], 'item': self.c.keyed(p['secret'], 'note', 'N1'),
                      'rev': e._row(p, raw)['rev'], 'text': '\nx'})
        self.assertEqual((r.get('error'), asked), ('timeout', ['ids', 'one']))


class Probe(unittest.TestCase):
    SDEF = '''<?xml version="1.0"?><dictionary><suite name="Notes" code="Note">
      <class-extension extends="application"><element type="account"/></class-extension>
      <class name="account" code="acct"><property name="id"/><property name="name"/><element type="folder"/></class>
      <class name="folder" code="cfol"><property name="id"/><property name="name"/><property name="shared"/><property name="container"/><element type="note"/></class>
      <class name="note" code="note"><property name="id"/><property name="name"/><property name="body"%s/><property name="plaintext"/><property name="modification date"/>
        <property name="password protected"/><property name="shared"/><element type="attachment"/></class></suite></dictionary>'''

    def app(self, sdef):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        res = Path(td.name) / 'Contents' / 'Resources'
        res.mkdir(parents=True)
        (res.parent / 'Info.plist').write_text('<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleShortVersionString</key><string>4.11</string>'
                                               '<key>OSAScriptingDefinition</key><string>Notes.sdef</string></dict></plist>')
        (res / 'Notes.sdef').write_text(sdef)
        return td.name

    def test_what_the_installed_notes_offers_is_looked_up(self):
        c = lab.load('/nonexistent')
        self.assertEqual(c.capabilities(self.app(self.SDEF % '')), ('4.11', []))
        self.assertEqual(c.capabilities(self.app(self.SDEF % ' access="r"'))[1], ['note: body can be set'])
        self.assertEqual(c.capabilities(self.app((self.SDEF % '').replace('password protected', 'colour')))[1], ['note: password protected'])
        self.assertEqual(c.capabilities(self.app('<broken'))[1], ['dictionary'])
        self.assertEqual(c.capabilities('/nonexistent'), (None, ['dictionary']))


class Bridge(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.dir, self.switch = Path(td.name), str(Path(td.name) / 'icloud-assets.json')
        self.file = self.dir / 'companion.py'
        was = AB.MAC_HELPER; AB.MAC_HELPER = str(self.file)
        self.addCleanup(setattr, AB, 'MAC_HELPER', was)
        self.started = []

    def command(self, word, **k):
        out = io.StringIO()
        with redirect_stdout(out):
            return AB.mac_command([word], self.switch, **k), out.getvalue()

    def spawn(self, argv, **k):
        self.started.append(argv)
        raise OSError('stop here')

    def test_off_until_the_owner_switches_it_on_and_only_the_installed_file_is_started(self):
        frame = {'frame': {'v': 1, 'id': '0' * 16, 'op': 'hello'}}
        b = AB.MacBridge(self.switch, spawn=self.spawn)
        self.assertEqual(self.command('enable')[0], 1, 'not installed')
        self.file.write_text('')
        os.chmod(self.file, 0o600)
        self.assertEqual(b.handle(frame), {'ok': False, 'error': 'off'})
        self.assertIn('Activado', self.command('enable', spanish=True)[1])
        self.assertIn('On.', self.command('status')[1])
        with self.assertRaises(OSError):
            b.handle({**frame, 'argv': ['x']})
        self.assertEqual(self.started, [[sys.executable, '-I', '-B', str(self.file), 'serve']])
        os.chmod(self.file, 0o622)
        self.assertEqual(b.handle(frame)['error'], 'off', 'a file others may change is not run')
        os.chmod(self.file, 0o600)
        self.command('disable')
        self.assertEqual(b.handle(frame)['error'], 'off')

    def test_the_pipe_test_runs_the_real_companion(self):
        AB.MAC_HELPER = str(MACOS / 'companion.py')
        os.chmod(AB.MAC_HELPER, os.stat(AB.MAC_HELPER).st_mode & ~0o022)
        code, out = self.command('diagnose')
        self.assertEqual(code, 0, out)

    def test_each_computer_takes_its_own_frames_only(self):
        AB.write_switch(self.switch, {'enabled': True}); self.file.write_text(''); os.chmod(self.file, 0o600)
        b = AB.MacBridge(self.switch, spawn=self.spawn)
        for f in ({'op': 'list', 'bind': {}, 'kind': 'drive', 'root': 'r', 'query': 'q'}, {'op': 'notes.item', 'bind': {}, 'item': 'x', 'cmd': 'y'}, {'op': 'accounts'}):
            self.assertEqual(b.handle({'frame': {'v': 1, 'id': '0' * 16, **f}})['error'], 'denied')
        self.assertEqual(AB.Bridge(self.switch, spawn=self.spawn).handle({'frame': {'v': 1, 'id': '0' * 16, 'op': 'notes.item', 'bind': {}, 'item': 'x'}})['error'], 'denied')
        self.assertEqual(self.started, [])

    def test_the_worker_uses_the_mac_bridge_on_a_mac(self):
        text = (WORKER / 'browser_worker.py').read_text()
        self.assertIn('(AB.MacBridge if MAC else AB.Bridge)(', text)
        self.assertIn('(AB.mac_command if MAC else AB.command)(', text)


class Contract(unittest.TestCase):
    def setUp(self):
        self.py, self.js = (MACOS / 'companion.py').read_text(), (MACOS / 'notes.js').read_text()
        self.c = lab.load('/nonexistent')

    def test_limits_words_and_operations_agree(self):
        self.assertEqual((self.c.MAX_REQUEST, self.c.MAX_REPLY, self.c.MAX_FOLDERS, self.c.CAPABILITY), (W.MAX_REQUEST, W.MAX_REPLY, mac.MAX_FOLDERS, mac.CAPABILITY))
        self.assertEqual((self.c.OPS, set(AB.MAC_WAIT_S)), (AB.MAC_OPS, set(AB.MAC_OPS) - {'hello'}))
        self.assertLessEqual(set(self.c.WORDS), set(mac.MacCompanion.WORDS))
        self.assertLessEqual(set(re.findall(r"refuse\('([a-z_]+)'\)", self.js)), set(self.c.WORDS))
        self.assertGreater(min(AB.MAC_WAIT_S.values()), self.c.ASK_S)
        self.assertEqual(int(re.search(r'body: (\d+)', self.js).group(1)), mac.MAX_BODY)
        self.assertNotIn('unknown', mac.UNTOUCHED); self.assertNotIn('timeout', mac.UNTOUCHED); self.assertNotIn('failed', mac.UNTOUCHED)
        longest = {'v': 1, 'id': '0' * 16, 'op': 'notes.create', 'folder': 'f' * 32, 'title': '🛒' * rules.MAX_TITLE, 'text': 'x' * rules.MAX_TEXT_BYTES,
                   'bind': {'pc': 'm' * 20, 'user': 'u' * 32, 'account': 'a' * 32, 'epoch': 2 ** 31 - 1, 'model': 'm' * 64}}
        self.assertLess(len(W.canonical(longest)), W.MAX_REQUEST)

    def test_the_script_has_only_its_fixed_commands(self):
        self.assertEqual(re.findall(r'^  (\w+)\(app(?:, q)?(?:, mark)?\) \{', self.js, re.M), ['accounts', 'folders', 'ids', 'find', 'one', 'titled', 'create', 'append'])
        for word in ('doShellScript', 'includeStandardAdditions', 'eval(', 'Function(', '.delete', '.move', 'NSTask', 'System Events', 'http', '.show('):
            self.assertNotIn(word, self.js)
        self.assertEqual(re.findall(r"Application\('([^']+)'\)", self.js), ['Notes'])
        self.assertEqual(self.js.count('n.body = '), 1)
        self.assertEqual(self.js.count('app.make('), 1)

    def test_the_companion_opens_no_port_and_starts_only_fixed_programs(self):
        for word in ('socket', 'shell=True', 'os.system', 'http.', 'urllib', 'Popen'):
            self.assertNotIn(word, self.py)
        self.assertEqual(set(re.findall(r"\['(/[^']+)'", self.py)), {'/usr/bin/osascript', '/usr/sbin/ioreg', '/usr/bin/defaults'})
        serve = self.py[self.py.index("if word == 'serve' and alone"):]
        self.assertNotIn('harness', serve)

    def test_the_installer_needs_no_administrator_and_downloads_nothing(self):
        text = (MACOS / 'install.sh').read_text()
        for word in ('curl', 'http:', 'https:', 'launchctl', 'osascript', 'tccutil'):
            self.assertNotIn(word, text)
        self.assertNotRegex(text, r'(?m)^\s*sudo ')
        self.assertEqual(subprocess.run(['bash', '-n', str(MACOS / 'install.sh')]).returncode, 0)

    def test_nothing_here_is_a_tool_or_an_rpc_method(self):
        for f in (WEB / 'broker.py', WEB / 'mcp_requests.py'):
            self.assertNotIn('icloud_assets', f.read_text())


if __name__ == '__main__':
    unittest.main()
