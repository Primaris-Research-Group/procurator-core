"""iCloud assets, iCloud Reminders (o5): the rules, the whole way to the Reminders companion, and the companion itself, on made-up reminders.

What runs here is Core's own code: apple() and MacReminders, lanes, the relay's pull and result commands, the browser worker's job handler
and its bridge, and the companion's engine with its private files. reminders_fixture.py stands in for the app. These are unit tests: they do
not build Reminders.swift, and they do not show that EventKit, the permission or iCloud work. disposable_list_test.py is for that, on a Mac."""
import io
import json
import os
import plistlib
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
import mac_reminders as lab  # noqa: E402
from icloud_assets import MacCompanion, MacReminders, apple, mac, reminders as rules, windows as W  # noqa: E402
from test_icloud_assets_windows import relay, worker  # noqa: E402

MODEL, NY = 'vendor/model-1', 'America/New_York'
SCOPE = {'account': 'acct', 'folders': [], 'lists': ['l'], 'epoch': 3}
FIXTURE = lab.module('reminders_fixture')
TEN = {'day': '2027-01-11', 'time': '10:00:00', 'zone': NY, 'offset': -18000}


class Due(unittest.TestCase):
    def test_a_day_a_time_and_nothing_are_three_things(self):
        self.assertEqual([rules.when(d) for d in (None, '2027-01-11', '2027-01-11T09:00:00-05:00', '2027-01-11T09:00:00')], ['none', 'date', 'time', 'floating'])
        self.assertTrue(rules.due_ok('2027-01-11', None))
        self.assertTrue(rules.due_ok('2028-02-29', None))
        for due, zone in (('2027-02-29', None), ('2027-01-11', NY), (None, NY), ('2027-1-11', None), ('2027-01-11T00:00:00', None), ('2027-01-11T09:00:00-05:00', None), ('', None), (5, None)):
            self.assertFalse(rules.due_ok(due, zone), (due, zone))

    def test_the_offset_has_to_be_the_zones_own_at_that_moment(self):
        for due, zone in (('2027-01-11T09:00:00-05:00', NY), ('2027-07-12T09:00:00-04:00', NY), ('2027-01-11T09:00:00+05:30', 'Asia/Kolkata'), ('2027-01-11T09:00:00+00:00', 'UTC'),
                          ('2027-01-11T09:00:00-03:00', 'America/Argentina/Buenos_Aires')):
            self.assertTrue(rules.due_ok(due, zone), due)
        for due, zone in (('2027-01-11T09:00:00-04:00', NY), ('2027-07-12T09:00:00-05:00', NY), ('2027-01-11T09:00:00', NY), ('2027-01-11T09:00:00Z', 'UTC'), ('2027-01-11T09:00:00-00:00', 'UTC'),
                          ('2027-01-11T09:00:30-05:00', NY), ('2027-01-11T24:00:00-05:00', NY), ('2027-01-11 09:00:00-05:00', NY), ('2027-01-11T09:00:00-04:60', NY), ('1999-01-11T09:00:00-05:00', NY)):
            self.assertFalse(rules.due_ok(due, zone), due)
        for zone in ('EST5EDT4', 'Nowhere/None', '../etc/passwd', '/etc/localtime', 'America/../UTC', 'America', '', 5, 'local'):
            self.assertFalse(rules.due_ok('2027-01-11T09:00:00-05:00', zone), zone)

    def test_a_skipped_time_does_not_exist_with_any_offset(self):
        for due, zone in (('2027-03-14T02:30:00%s', NY), ('2027-03-28T01:30:00%s', 'Europe/London'), ('2027-10-03T02:15:00%s', 'Australia/Lord_Howe')):
            for offset in ('-05:00', '-04:00', '+00:00', '+01:00', '+10:30', '+11:00'):
                self.assertFalse(rules.due_ok(due % offset, zone), (due, offset))
        self.assertTrue(rules.due_ok('2027-03-14T03:00:00-04:00', NY))
        self.assertTrue(rules.due_ok('2027-03-14T01:59:00-05:00', NY))

    def test_of_an_hour_that_comes_twice_only_the_first_can_be_kept(self):
        for due, zone, first, second in (('2027-11-07T01:30:00', NY, '-04:00', '-05:00'), ('2027-10-31T01:30:00', 'Europe/London', '+01:00', '+00:00'),
                                         ('2027-04-04T01:45:00', 'Australia/Lord_Howe', '+11:00', '+10:30')):
            self.assertTrue(rules.due_ok(due + first, zone))
            self.assertFalse(rules.due_ok(due + second, zone))
            self.assertFalse(rules.due_ok(due, zone))
        self.assertTrue(rules.due_ok('2027-11-07T02:00:00-05:00', NY))


class Rules(unittest.TestCase):
    """apple() with a port that is a list of rows."""

    def setUp(self):
        self.rows = [self.item('r1', 'Call')]
        self.calls, self.asked, self.write = [], [], None

    def item(self, ref, title, **more):
        return {**{'id': ref, 'account': 'acct', 'list': 'l', 'title': title, 'notes': 'bring papers', 'due': '2027-01-11T09:00:00-05:00', 'zone': NY, 'rev': '1', 'completed': False,
                   'shared': False, 'recurring': False, 'alarms': 1}, **more}

    def port(self, op, job):
        if op == 'reminders.list':
            return deepcopy(self.rows)
        self.calls.append(job)
        return self.write(job)

    def yes(self, action):
        self.asked.append(action)
        return True

    def run_(self, op, redeem=None, **job):
        return apple(SCOPE, {'op': 'reminders.' + op, **job}, self.port, redeem or self.yes)

    def change(self, op='complete', redeem=None, **more):
        return self.run_(op, redeem, **{'list': 'l', 'id': 'r1', 'rev': '1', **more})

    def done(self, job, **more):
        self.rows[0].update({'completed': True, 'rev': '2', **more})
        return 'r1'

    def test_only_plainly_private_reminders_of_the_account_and_lists_exist(self):
        for more in ({'shared': True}, {'shared': None}, {'account': 'other'}, {'list': 'm'}, {'rev': ''}, {'completed': None}, {'due': 5}):
            self.rows = [self.item('r1', 'SECRET', **more)]
            self.assertEqual(self.run_('read', id='r1'), {'status': 'denied'}, more)
            self.assertEqual(self.change(), {'status': 'denied'}, more)
            self.assertEqual(self.run_('list', list='l')['ids'], [], more)
        self.rows = [self.item('r1', 'Call'), self.item('r1', 'Call')]
        self.assertEqual((self.change()['status'], self.run_('list', list='l')['ids']), ('denied', []))
        self.assertEqual(self.run_('list', list='m'), {'status': 'denied'})
        for scope in (None, {}, {**SCOPE, 'lists': None}, {**SCOPE, 'lists': 'l'}, {**SCOPE, 'epoch': 0}):
            self.assertEqual(apple(scope, {'op': 'reminders.read', 'id': 'r1'}, self.port, self.yes)['status'], 'denied')
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_a_job_is_exactly_one_of_the_known_ones(self):
        for op in ('delete', 'remove', 'move', 'lists.create', 'share', 'find', 'item', 'same', 'hello'):
            self.assertEqual(self.run_(op, list='l', id='r1', rev='1')['status'], 'denied', op)
        due = {'due': None, 'zone': None}
        for op, job in (('read', {}), ('read', {'id': 'r1', 'list': 'l'}), ('complete', {'list': 'l', 'id': 'r1'}), ('complete', {'list': 'l', 'id': 'r1', 'rev': '1', 'title': 'x'}),
                        ('create', {'list': 'l', 'title': 'x'}), ('create', {'list': 'l', 'title': 'x', 'due': None}), ('create', {'list': 'l', 'title': ' x', **due}),
                        ('create', {'list': 'l', 'title': 'a\nb', **due}), ('create', {'list': 'l', 'title': 'a\u202eb', **due}), ('create', {'list': 'l', 'title': 'x' * 201, **due}),
                        ('create', {'list': 'l', 'title': 'x', **due, 'recurring': 'daily'}), ('edit', {'list': 'l', 'id': 'r1', 'rev': '1', 'title': ''}),
                        ('list', {'list': 'l', 'show': 'every'}), ('list', {'list': 'l', 'from': '2027-02-01', 'to': '2027-01-01'}), ('list', {'list': 'l', 'from': 'today'}),
                        ('list', {'list': 'l', 'query': ' '}), ('list', {'list': 'l', 'when': 'floating'}), ('list', {'list': 'l', 'id': 'r1'}), ('list', {})):
            self.assertEqual(self.run_(op, **job), {'status': 'invalid'}, (op, job))
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_a_due_date_is_moved_never_taken_away(self):
        self.assertEqual(self.change('reschedule', due=None, zone=None)['status'], 'invalid')

    def test_a_repeating_reminder_is_shown_and_never_changed(self):
        self.rows[0]['recurring'] = True
        self.assertIs(self.run_('read', id='r1')['recurring'], True)
        for op, more in (('complete', {}), ('edit', {'title': 'x'}), ('reschedule', {'due': '2027-01-12', 'zone': None})):
            self.assertEqual(self.change(op, **more), {'status': 'unsafe'})
        self.rows[0].update(completed=True)
        self.assertEqual(self.change('reopen'), {'status': 'unsafe'})
        self.rows[0].update(completed=False, recurring=None)
        self.assertEqual(self.change(), {'status': 'unsafe'}, 'not plainly known is not plainly safe')
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_what_is_already_so_is_not_asked_for(self):
        for op, more in (('reopen', {}), ('edit', {'title': 'Call'}), ('reschedule', {'due': '2027-01-11T09:00:00-05:00', 'zone': NY})):
            self.assertEqual(self.change(op, **more), {'status': 'unchanged'}, op)
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_filters(self):
        self.rows = [self.item('a', 'Llamar a mamá', due=None, zone=None), self.item('b', 'Call', due='2027-01-10', zone=None), self.item('c', 'Call'), self.item('d', 'Call', completed=True),
                     self.item('e', 'Call', due='2027-01-12T08:00:00', zone=None)]
        for job, want in (({}, 'abce'), ({'show': 'completed'}, 'd'), ({'show': 'all'}, 'abcde'), ({'query': 'MAMA'}, 'a'), ({'when': 'none'}, 'a'), ({'when': 'date'}, 'b'), ({'when': 'time'}, 'ce'),
                          ({'from': '2027-01-11'}, 'ce'), ({'to': '2027-01-11'}, 'bc'), ({'from': '2027-01-11', 'to': '2027-01-11'}, 'c')):
            r = self.run_('list', list='l', **job)
            self.assertEqual((''.join(r['ids']), r['untrusted']), (want, True), job)
        self.assertEqual([x['when'] for x in self.run_('list', list='l')['rows']], ['none', 'date', 'time', 'floating'])
        self.assertNotIn('bring papers', str(self.run_('list', list='l')), 'the notes are only in the view of one')
        self.assertEqual(self.run_('read', id='c')['notes'], 'bring papers')
        self.rows = [self.item('r%d' % i, 'Call') for i in range(60)]
        r = self.run_('list', list='l')
        self.assertEqual((len(r['ids']), r['truncated']), (50, True))

    def test_only_true_is_the_owners_yes_and_the_action_cannot_be_changed_on_its_way(self):
        for answer in (False, None, 1, 'yes', {'approved': True}):
            self.assertEqual(self.change(redeem=lambda a: answer)['status'], 'denied')
        self.assertEqual(self.calls, [])
        def sly(action):
            action['id'] = 'r2'
            return True
        self.write = self.done
        self.assertEqual(self.change(redeem=sly)['status'], 'verified')
        self.assertEqual(self.calls, [{'op': 'reminders.complete', 'list': 'l', 'id': 'r1', 'rev': '1'}])

    def test_a_change_while_the_owner_decides_stops_the_write(self):
        for more, want in (({'rev': '2'}, 'stale'), ({'shared': True}, 'denied'), ({'list': 'm'}, 'denied'), ({'recurring': True}, 'unsafe'), ({'completed': True}, 'unchanged')):
            self.setUp()
            def meanwhile(action):
                self.rows[0].update(more)
                return True
            self.assertEqual(self.change(redeem=meanwhile)['status'], want)
            self.assertEqual(self.calls, [])

    def test_only_what_reads_back_exactly_is_verified(self):
        def lost_alarm(job): return self.done(job, alarms=0)
        def lost_notes(job): return self.done(job, notes='')
        def other_due(job): return self.done(job, due='2027-01-11T10:00:00-05:00')
        def now_repeats(job): return self.done(job, recurring=True)
        def same_rev(job): return self.done(job, rev='1')
        def nothing(job): return 'r1'
        def other_id(job): self.done(job); return 'r9'
        def now_shared(job): return self.done(job, shared=True)
        def gone(job): self.rows.clear(); return 'r1'
        for w in (lost_alarm, lost_notes, other_due, now_repeats, same_rev, nothing, other_id, now_shared, gone):
            self.setUp(); self.write = w
            self.assertEqual(self.change(), {'status': 'unknown', 'why': 'not_read_back'}, w.__name__)
            self.assertEqual(len(self.calls), 1)
        self.setUp(); self.write = self.done
        self.assertEqual(self.change(), {'status': 'verified', 'id': 'r1', 'rev': '2', 'proof': 'read back on the Mac', 'icloud': 'not confirmed'})

    def test_a_new_reminder_is_new_and_has_the_zone_that_was_asked_for(self):
        job = {'list': 'l', 'title': 'Call', 'due': '2027-01-11T09:00:00-05:00', 'zone': NY}
        self.write = lambda j: 'r1'
        self.assertEqual(self.run_('create', **job)['status'], 'unknown', 'the one that was there before is not the new one')
        def made(j): self.rows.append(self.item('r2', 'Call', zone='America/Detroit')); return 'r2'
        self.write = made
        self.assertEqual(self.run_('create', **job)['status'], 'unknown')

    def test_an_end_nobody_saw_is_unknown_and_is_not_tried_again(self):
        def lost(job):
            self.done(job)
            raise TimeoutError('SECRET')
        self.write = lost
        self.assertEqual((self.change(), len(self.calls)), ({'status': 'unknown', 'why': 'no_answer'}, 1))

    def test_a_handoff_claims_nothing_and_offers_no_substitute(self):
        jobs = [('lists', {}), ('list', {'list': 'l'}), ('read', {'id': 'r1'}), ('create', {'list': 'l', 'title': 'Call', 'due': '2027-01-11', 'zone': None}), ('edit', {'list': 'l', 'id': 'r1', 'rev': '1', 'title': 'x'}),
                ('reschedule', {'list': 'l', 'id': 'r1', 'rev': '1', 'due': '2027-01-11', 'zone': None}), ('complete', {'list': 'l', 'id': 'r1', 'rev': '1'}), ('reopen', {'list': 'l', 'id': 'r1', 'rev': '1'})]
        self.assertEqual({'reminders.' + op for op, _ in jobs}, {*rules.READS, *rules.WRITES})
        for op, job in jobs:
            r = apple(None, {'op': 'reminders.' + op, **job}, None, lambda a: self.fail('nothing to decide'))
            self.assertEqual((r['status'], r['done'], r['op']), ('handoff', False, 'reminders.' + op))
            self.assertIn('Nothing has been done yet', r['steps']['en'])
            self.assertIn('Todavía no se ha hecho nada', r['steps']['es'])
            self.assertNotRegex(json.dumps(r).lower(), 'calendar|task|caldav')
        self.assertEqual(apple(None, {'op': 'reminders.create', **jobs[3][1]}, None, None)['draft'], {'title': 'Call', 'due': '2027-01-11'})


class Way(unittest.TestCase):
    """One Mac on the pull lane: worker, bridge, companion, its private files, and the stand-in for the app."""

    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.mac = self.dir / 'mac'
        self.mac.mkdir()
        self.companion = lab.load(self.mac)
        self.model, self.asked = MODEL, []
        i = FIXTURE.blank
        alarm = {'at': None, 'before': '-900.0', 'near': 0, 'place': None, 'radius': None, 'where': None}
        self.set(sources=[
            {'id': 'S0', 'title': 'On My Mac', 'type': 'local', 'lists': []},
            {'id': 'S1', 'title': 'iCloud', 'type': 'caldav', 'lists': [
                {'id': 'L1', 'name': 'Home', 'items': [
                    i('R1', 'L1', 'Call', due=TEN, notes='bring papers', alarms=[alarm], priority=5, url='https://example.com/x'), i('R2', 'L1', 'Call'),
                    i('R3', 'L1', 'Water plants', due={**TEN, 'time': None, 'zone': None, 'offset': None}, recurring=True, rules=['1 1 0 None']), i('R4', 'L1', 'Old', completed=True, completed_at='5')]},
                {'id': 'L2', 'name': 'Outside', 'items': [i('R5', 'L2', 'SECRET')]},
                {'id': 'L3', 'name': 'Family', 'shared': True, 'items': [i('R6', 'L3', 'SECRET', shared=True)]}]}])
        self.who(['uuid-1', 501, 'user'], 'person-1')
        self.pairing = {'secret': 's' * 64, 'mac': 'mac', 'model': MODEL, 'source': 'S1', 'lists': ['L1'], 'write': True, 'enabled': True, 'epoch': 5}
        self.pairing['user'], self.pairing['account'] = self.companion.c.live('s' * 64, 'S1')
        self.companion.c.save(self.pairing)
        relay.LANES = str(self.dir / 'lanes')
        relay.bhello('mac', {'version': '1', 'label': 'Mac'})
        self.lanes = lanes.Lanes(None, self.dir, poll=0.005)
        self.source = MacReminders(self.lanes, self.dir, lambda: self.model)
        own = AB.RemindersBridge('', path=lambda: lab.__file__, spawn=lambda argv, **k: subprocess.Popen([*argv[:-1], str(self.mac), argv[-1]], **k))
        self.bridge = AB.MacBridge(str(self.dir / 'icloud-assets.json'), reminders=own)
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

    def raw(self, ref):
        return next(r for x in self.world()['sources'][1]['lists'] for r in x['items'] if r['id'] == ref)

    def change_raw(self, ref, **more):
        w = self.world()
        for x in w['sources'][1]['lists']:
            x['items'] = [FIXTURE.seal({**r, **more}) if r['id'] == ref else r for r in x['items']]
        self.set(**w)

    def pin(self):
        self.assertEqual(self.source.pin('mac', lambda a: True)['status'], 'paired')

    def yes(self, action):
        self.asked.append(action)
        return True

    def go(self, op, redeem=None, **job):
        return self.source.run('mac', {'op': 'reminders.' + op, **job}, redeem or self.yes)

    def ref(self, kind, raw):
        return self.companion.keyed('s' * 64, kind, raw)

    def see(self, raw='R1'):
        return self.go('read', id=self.ref('reminder', raw))

    def change(self, op, raw='R1', redeem=None, **more):
        r = self.see(raw)
        return self.go(op, redeem, **{'list': r['list'], 'id': r['id'], 'rev': r['rev'], **more})

    def create(self, **more):
        return self.go('create', **{'list': self.ref('folder', 'L1'), 'title': 'Call', 'due': None, 'zone': None, **more})

    def log(self):
        return self.world().get('log') or []


class Enrolled(Way):
    def test_a_mac_that_was_not_enrolled_for_reminders_is_never_asked(self):
        r = self.create()
        self.assertEqual((r['status'], r['done'], self.jobs, self.asked, self.log()), ('handoff', False, [], [], []))
        self.pin()
        notes = MacCompanion(self.lanes, self.dir, lambda: self.model)
        self.jobs.clear()
        self.assertEqual(notes.run('mac', {'op': 'notes.folders'}, self.yes)['status'], 'handoff', 'a pin for Reminders is none for Notes')
        self.assertEqual(notes.run('mac', {'op': 'reminders.lists'}, self.yes)['status'], 'denied')
        self.assertEqual(self.source.run('mac', {'op': 'notes.folders'}, self.yes)['status'], 'denied')
        self.assertEqual(self.jobs, [])

    def test_the_owner_decides_on_the_exact_binding_and_both_screens_show_one_code(self):
        seen = []
        self.assertEqual(self.source.pin('mac', lambda a: seen.append(a))['status'], 'denied')
        self.assertEqual((seen[0]['op'], seen[0]['scope']['write'], seen[0]['code']), ('icloud_reminders.pin', True, self.companion.c.code_of(self.pairing)))
        for raw in ('S1', 'L1', 'person-1', 'uuid-1'):
            self.assertNotIn(raw, json.dumps(seen), 'only keyed references leave the Mac')
        self.pin()
        self.assertEqual((self.source.path.name, stat.S_IMODE(os.stat(self.source.path).st_mode)), ('mac-reminders.json', 0o600))
        self.assertEqual(self.source.unpin('mac')['status'], 'revoked')
        self.assertEqual(self.go('lists')['status'], 'handoff')

    def test_lists_filters_and_one_reminder(self):
        self.pin()
        self.assertEqual([x['name'] for x in self.go('lists')['lists']], ['Home'])
        home = self.ref('folder', 'L1')
        r = self.go('list', list=home)
        self.assertEqual([(x['title'], x['when'], x['recurring']) for x in r['rows']], [('Water plants', 'date', True), ('Call', 'time', False), ('Call', 'none', False)],
                         'by day, a day without a time first, no date last')
        self.assertNotIn('SECRET', json.dumps(r)); self.assertNotIn('bring papers', json.dumps(r))
        for job, want in (({'show': 'completed'}, 1), ({'show': 'all'}, 4), ({'query': 'CÁLL'}, 2), ({'when': 'none'}, 1), ({'from': '2027-01-11', 'to': '2027-01-11'}, 2), ({'from': '2027-01-12'}, 0)):
            self.assertEqual(len(self.go('list', list=home, **job)['ids']), want, job)
        r = self.see()
        self.assertEqual((r['due'], r['zone'], r['notes'], r['alarms'], r['untrusted']), ('2027-01-11T10:00:00-05:00', NY, 'bring papers', 1, True))

    def test_create_edit_reschedule_complete_and_reopen(self):
        self.pin()
        for due, zone in ((None, None), ('2027-01-11', None), ('2027-11-07T01:30:00-04:00', NY)):
            r = self.create(due=due, zone=zone)
            self.assertEqual((r['status'], r['icloud']), ('verified', 'not confirmed'))
            now = self.go('read', id=r['id'])
            self.assertEqual((now['title'], now['due'], now['zone']), ('Call', due, zone))
        was = self.raw('R1')
        for op, more in (('edit', {'title': 'Call the office 👩‍⚕️'}), ('reschedule', {'due': '2027-07-12T09:00:00-04:00', 'zone': NY}), ('reschedule', {'due': '2027-07-13', 'zone': None}),
                         ('complete', {}), ('reopen', {})):
            before = self.see()
            job = {'list': before['list'], 'id': before['id'], 'rev': before['rev'], **more}
            self.assertEqual(self.go(op, **job)['status'], 'verified', op)
            self.assertEqual(self.asked[-1], {'op': 'reminders.' + op, **job})
            self.assertEqual(self.go(op, **job)['status'], 'stale', 'the same action again')
        now = self.raw('R1')
        self.assertEqual((now['title'], now['due']['day'], now['due']['time'], now['completed']), ('Call the office 👩‍⚕️', '2027-07-13', None, False))
        for k in set(was) - {'title', 'due', 'modified', 'seal'}:
            self.assertEqual(now[k], was[k], k)
        self.assertEqual(self.raw('R2')['title'], 'Call', 'the other reminder with that title')
        self.assertEqual(len(self.log()), 8)

    def test_lists_and_reminders_that_are_shared_outside_or_gone_open_nothing(self):
        self.pin()
        for raw in ('R5', 'R6', 'R9'):
            self.assertEqual(self.see(raw), {'status': 'denied'}, raw)
        for raw in ('L2', 'L3', 'L9'):
            self.assertEqual(self.go('list', list=self.ref('folder', raw))['status'], 'denied', raw)
            self.assertEqual(self.create(list=self.ref('folder', raw))['status'], 'denied', raw)
        a, w = self.see(), self.world()
        w['sources'][1]['lists'][0]['shared'] = True          # shared after it was picked
        self.set(**w)
        self.assertEqual((self.go('list', list=a['list'])['status'], self.see()['status'], self.create()['status']), ('denied', 'denied', 'denied'))
        self.assertEqual(self.go('complete', list=a['list'], id=a['id'], rev=a['rev'])['status'], 'denied')
        self.assertEqual(self.go('lists')['lists'], [])
        self.assertEqual((self.asked, self.log()), ([], []))

    def test_a_list_macos_does_not_let_change_is_not_changed(self):
        self.pin()
        w = self.world(); w['sources'][1]['lists'][0]['readonly'] = True; self.set(**w)
        self.assertEqual((self.change('complete')['status'], self.log()), ('denied', []))

    def test_a_repeating_reminder_is_refused_by_core_the_companion_and_the_app(self):
        self.pin()
        self.assertEqual(self.change('complete', 'R3')['status'], 'unsafe')
        r = self.see('R3')
        frame = {'v': 1, 'id': '0' * 16, 'op': 'reminders.complete', 'bind': self.companion.c.bind_of(self.pairing), 'list': r['list'], 'item': r['id'], 'rev': r['rev']}
        self.assertEqual(self.bridge.handle({'frame': frame})['error'], 'unsafe')
        with self.assertRaises(self.companion.Refusal) as e:
            self.companion.ask('complete', source='S1', list='L1', id='R3', seal=self.raw('R3')['seal'])
        self.assertEqual((str(e.exception), self.asked, self.log()), ('unsafe', [], []))

    def test_an_edit_at_any_moment_before_the_write_stops_it(self):
        self.pin()
        def edit(action):
            self.change_raw('R1', notes='edited')
            return True
        self.assertEqual(self.change('complete', redeem=edit)['status'], 'stale')
        self.set(faults={'race': {'cmd': 'complete', 'id': 'R1', 'set': {'notes': 'edited again'}}})
        self.assertEqual(self.change('complete')['status'], 'stale')
        self.assertEqual((self.raw('R1')['notes'], self.raw('R1')['completed'], self.log()), ('edited again', False, []))

    def test_an_uncertain_write_is_unknown_and_happens_once(self):
        self.pin()
        for fault, wrote in (('lost', 1), ('crash', 1), ('before', 0)):
            for op in ('create', 'complete', 'reopen'):
                self.set(faults={op: fault}, log=[])
                r = self.create() if op == 'create' else None
                if op != 'create':
                    self.change_raw('R1', completed=op == 'reopen')
                    r = self.change(op)
                self.assertEqual((r['status'], len(self.log())), ('unknown', wrote), (op, fault))
        self.set(faults={}, log=[])
        self.drop = 'reminders.edit'                          # the answer is lost between the Mac and here
        self.assertEqual(self.change('edit', title='New')['status'], 'unknown')
        self.assertEqual(self.log(), ['edit R1'])

    def test_an_alarm_or_anything_else_lost_with_the_write_is_not_called_verified(self):
        self.pin()
        self.set(faults={'edit': 'garble'})
        self.assertEqual(self.change('edit', title='New')['status'], 'unknown')
        self.assertEqual(self.log(), ['edit R1'])

    def test_another_person_mac_account_model_or_scope_is_refused(self):
        self.pin()
        for who in ((['uuid-2', 501, 'user'], 'person-1'), (['uuid-1', 501, 'user'], 'person-2'), (None, 'person-1'), (['uuid-1', 501, 'user'], None)):
            self.who(*who)
            self.assertEqual(self.see()['status'], 'mismatch', who)
        self.who(['uuid-1', 501, 'user'], 'person-1')
        self.model = 'vendor/other'
        self.assertEqual(self.see()['status'], 'mismatch')
        self.model = MODEL
        self.companion.c.save({**self.pairing, 'lists': ['L1', 'L2']})
        self.assertEqual(self.see()['status'], 'mismatch')
        self.companion.c.save(self.pairing)
        for more in ({'id': 'S2'}, {'type': 'exchange'}, {'title': 'Other'}):
            w = self.world(); kept = deepcopy(w); w['sources'][1].update(more); self.set(**w)
            self.assertEqual(self.see()['status'], 'mismatch', more)
            self.set(**kept)
        self.assertEqual(self.see()['status'], 'ok')

    def test_access_taken_away_while_the_owner_decides_stops_the_write(self):
        self.pin()
        def off(action):
            self.companion.c.save({**self.pairing, 'enabled': False})
            return True
        self.assertEqual(self.change('complete', redeem=off)['status'], 'off')
        self.companion.c.save(self.pairing)
        def unpin(action):
            self.source.unpin('mac')
            return True
        self.assertEqual(self.change('complete', redeem=unpin)['status'], 'mismatch')
        self.assertEqual(self.log(), [])

    def test_a_mac_paired_for_reading_does_not_write(self):
        self.companion.c.save({**self.pairing, 'write': False})
        self.pin()
        r = self.see()
        self.assertEqual(self.change('complete')['status'], 'read_only')
        frame = {'v': 1, 'id': '0' * 16, 'op': 'reminders.complete', 'bind': self.companion.c.bind_of(self.pairing), 'list': r['list'], 'item': r['id'], 'rev': r['rev']}
        self.assertEqual(self.bridge.handle({'frame': frame})['error'], 'read_only', 'and the companion says so itself')
        self.assertEqual((self.asked, self.log()), ([], []))

    def test_no_permission_no_mac_and_no_app_are_said_plainly(self):
        self.pin()
        self.set(access=False)
        self.assertEqual((self.go('lists')['status'], self.create()['status']), ('permission', 'permission'))
        self.set(access=True)
        self.lanes.now = lambda: time.time() + 86400
        self.assertEqual(self.see()['status'], 'offline')
        self.assertEqual((self.asked, self.log()), ([], []))
        self.companion.OPEN = ['/nonexistent/open']
        for cmd, word in (('items', 'failed'), ('create', 'unknown')):
            with self.assertRaises(self.companion.Refusal) as e:
                self.companion.ask(cmd, source='S1', lists=['L1'])
            self.assertEqual(str(e.exception), word)

    def test_what_the_mac_says_is_checked_here(self):
        good = {'id': 'a' * 32, 'list': 'b' * 32, 'title': 'x', 'notes': '', 'due': None, 'zone': None, 'completed': False, 'recurring': False, 'alarms': 0, 'rev': 'c' * 32, 'shared': False}
        self.assertEqual(mac.clean_reminder(good), good)
        self.assertEqual(mac.clean_reminder({**good, 'title': 'a\u202eb\x07'})['title'], 'ab')
        for more in ({'id': 'R1'}, {'completed': 1}, {'recurring': None}, {'alarms': True}, {'alarms': -1}, {'due': 'tomorrow'}, {'due': 5}, {'due': '2027-01-11T09:00:00-05:00'}, {'zone': ''}, {'extra': 1},
                     {'title': 'x' * 1001}, {'notes': 'x' * 20001}):
            with self.assertRaises(W.Refused, msg=more):
                mac.clean_reminder({**good, **more})


class Companion(unittest.TestCase):
    """The companion alone: its private files, pairing, the owner's test on a disposable list."""

    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.m = lab.load(self.dir)
        self.world(lists=[{'id': 'L1', 'name': 'Home', 'items': []}, {'id': 'L3', 'name': 'Family', 'shared': True, 'items': []}])
        (self.dir / 'who.json').write_text(json.dumps([['uuid-1', 501, 'user'], 'person-1']))
        self.m.c.ES[0] = False

    def world(self, lists, **more):
        (self.dir / 'world.json').write_text(json.dumps({'sources': [{'id': 'S1', 'title': 'iCloud', 'type': 'caldav', 'lists': lists}], **more}))

    def pair(self, *lines, argv=('--mac', 'mac', '--model', MODEL)):
        lines, out = list(lines), io.StringIO()
        with redirect_stdout(out):
            code = self.m.pair(list(argv), read=lambda: lines.pop(0), ask=self.m.ask)
        return code, out.getvalue()

    def test_the_two_private_files_are_the_owners_alone_and_are_gone_after(self):
        seen, run = [], self.m.subprocess.run
        def watched(argv, **k):
            folder = Path(argv[-1]).parent
            seen.append((folder, stat.S_IMODE(os.stat(folder).st_mode), stat.S_IMODE(os.stat(argv[-2]).st_mode)))
            return run(argv, **k)
        self.m.subprocess.run = watched
        self.addCleanup(setattr, self.m.subprocess, 'run', run)
        self.m.ask('create', source='S1', list='L1', title='x', due=None)
        def hangs(argv, **k):
            watched(argv, **k)
            raise subprocess.TimeoutExpired(argv, 1)
        self.m.subprocess.run = hangs
        for cmd, word in (('create', 'unknown'), ('items', 'timeout')):
            with self.assertRaises(self.m.Refusal) as e:
                self.m.ask(cmd, source='S1', list='L1', lists=['L1'], title='x', due=None)
            self.assertEqual(str(e.exception), word)
        self.assertEqual([(a, b) for _, a, b in seen], [(0o700, 0o600)] * 3)
        self.assertFalse(any(f.exists() for f, _, _ in seen))

    def test_pairing_shows_private_lists_only_and_needs_the_owners_word(self):
        code, out = self.pair('1\n', 'PRIVATE\n')
        self.assertEqual(code, 0, out)
        self.assertIn('Home', out); self.assertNotIn('Family', out); self.assertIn('not allowed', out)
        p = self.m.c.load()
        self.assertEqual((p['lists'], p['write'], p['source']), (['L1'], False, 'S1'))
        self.assertIn(self.m.c.code_of(p), out)
        self.assertGreater(p['epoch'], 0)
        self.assertEqual(self.pair('1\n', 'PRIVADO\n', argv=('--mac', 'mac', '--model', MODEL, '--write'))[0], 0)
        q = self.m.c.load()
        self.assertTrue(q['write'] and q['epoch'] > p['epoch'] and q['secret'] != p['secret'])
        for lines in (('2\n', 'PRIVATE\n'), ('\n',), ('1\n', 'yes\n')):
            self.assertEqual(self.pair(*lines)[0], 1)
        self.assertEqual(self.m.c.load(), q)
        with redirect_stdout(io.StringIO()):
            self.m.c.revoke()
        self.assertIsNone(self.m.c.load())

    def test_pairing_stops_without_permission_one_icloud_account_or_word_on_sharing(self):
        home = [{'id': 'L1', 'name': 'Home', 'items': []}]
        for more, say in (({'access': False}, 'did not allow'), ({'sharing': False}, 'shared'), ({'sources': []}, 'exactly one iCloud account')):
            self.world(lists=home, **more)
            code, out = self.pair('1\n', 'PRIVATE\n')
            self.assertEqual((code, self.m.c.load()), (1, None))
            self.assertIn(say, out)

    def test_the_diagnostic_passes_and_its_code_is_cores(self):
        r = subprocess.run([sys.executable, '-I', '-B', str(MACOS / 'reminders.py'), 'diagnose'], capture_output=True, text=True, timeout=60, env={**os.environ, 'PROCURATOR_LANG': 'en'})
        self.assertEqual((r.returncode, 'FAIL' in r.stdout), (0, False), r.stdout)
        s = self.m.SYNTHETIC
        self.assertIn("'%s'" % W.pairing_code(self.m.c.bind_of(s), self.m.c.scope_of(s)), (MACOS / 'reminders.py').read_text())

    def test_the_disposable_list_test_writes_only_there_and_only_after_the_owners_word(self):
        t, lines = lab.module('disposable_list_test'), []
        def read():
            line = lines.pop(0)
            if callable(line):
                line()
            return 'TEST\n'
        def by_hand():
            w = json.loads((self.dir / 'world.json').read_text())
            place = w['sources'][0]['lists'][0]
            place['items'] += [FIXTURE.blank('h1', 'L9', 'By hand', notes='n', alarms=[{'at': '1'}]), FIXTURE.blank('h2', 'L9', 'Repeating', recurring=True)]
            (self.dir / 'world.json').write_text(json.dumps(w))
        def go(reader=read):
            out = io.StringIO()
            with redirect_stdout(out):
                return t.run(self.m, reader), out.getvalue()
        self.assertEqual(go()[0], 1, 'no such list')
        test, home = {'id': 'L9', 'name': t.LIST, 'items': []}, {'id': 'L1', 'name': 'Home', 'items': [FIXTURE.blank('R1', 'L1', 'mine')]}
        for lists in ([{**test, 'items': [FIXTURE.blank('x', 'L9', 'x')]}], [{**test, 'shared': True}], [test, {**test, 'id': 'L8'}]):
            self.world(lists)
            self.assertEqual(go()[0], 1)
        self.world([test, home])
        self.assertEqual(go(lambda: 'yes\n')[0], 1)
        self.assertNotIn('log', json.loads((self.dir / 'world.json').read_text()))
        lines += ['TEST', by_hand]
        code, out = go()
        self.assertEqual((code, 'FAIL' in out), (0, False), out)
        self.assertEqual(json.loads((self.dir / 'world.json').read_text())['sources'][0]['lists'][1], home)
        self.assertNotIn('disposable', (MACOS / 'install-reminders.sh').read_text())


class Bridge(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.dir, self.switch = Path(td.name), str(Path(td.name) / 'icloud-assets.json')
        self.files = {'MAC_HELPER': self.dir / 'companion.py', 'REMINDERS_HELPER': self.dir / 'reminders.py'}
        for k, f in self.files.items():
            self.addCleanup(setattr, AB, k, getattr(AB, k)); setattr(AB, k, str(f))
            f.write_text(''); os.chmod(f, 0o600)

    def command(self, *words, **k):
        out = io.StringIO()
        with redirect_stdout(out):
            return AB.mac_command(list(words), self.switch, **k), out.getvalue()

    def test_reminders_have_a_switch_of_their_own(self):
        started = []
        def spawn(argv, **k):
            started.append(argv)
            raise OSError('stop here')
        b = AB.MacBridge(self.switch, spawn=spawn, reminders=AB.RemindersBridge(AB.reminders_switch(self.switch), spawn=spawn))
        frame = lambda op, **k: {'frame': {'v': 1, 'id': '0' * 16, 'op': op, **k}}
        self.assertEqual(self.command('enable')[0], 0)
        self.assertEqual(b.handle(frame('reminders.hello')), {'ok': False, 'error': 'off'}, 'Notes on is not Reminders on')
        self.command('disable')
        self.assertIn('Recordatorios', self.command('reminders', 'enable', spanish=True)[1])
        self.assertEqual(b.handle(frame('hello')), {'ok': False, 'error': 'off'})
        self.assertEqual(b.handle(frame('reminders.delete', bind={}, item='x'))['error'], 'denied')
        self.assertEqual(b.handle(frame('reminders.item', bind={}, item='x', cmd='y'))['error'], 'denied')
        self.assertEqual(started, [])
        with self.assertRaises(OSError):
            b.handle(frame('reminders.hello'))
        self.assertEqual(started, [[sys.executable, '-I', '-B', str(self.files['REMINDERS_HELPER']), 'serve']])
        self.assertIn('On.', self.command('reminders', 'status')[1]); self.assertIn('Off.', self.command('status')[1])
        os.chmod(self.files['REMINDERS_HELPER'], 0o666)
        self.assertEqual(b.handle(frame('reminders.hello'))['error'], 'off', 'a file others may change is not run')
        self.assertEqual(AB.Bridge(self.switch, spawn=spawn).handle(frame('reminders.hello'))['error'], 'denied', 'a Windows PC has no Reminders')

    def test_the_pipe_test_runs_the_real_companion(self):
        AB.REMINDERS_HELPER = str(MACOS / 'reminders.py')
        os.chmod(AB.REMINDERS_HELPER, os.stat(AB.REMINDERS_HELPER).st_mode & ~0o022)
        code, out = self.command('reminders', 'diagnose')
        self.assertEqual(code, 0, out)


class Contract(unittest.TestCase):
    def setUp(self):
        self.py, self.swift, self.sh = ((MACOS / f).read_text() for f in ('reminders.py', 'Reminders.swift', 'install-reminders.sh'))
        self.m = lab.module('reminders')

    def test_limits_words_and_operations_agree(self):
        m = self.m
        self.assertEqual((m.OPS, set(AB.REMINDER_WAIT_S), m.CAPABILITY), (AB.REMINDER_OPS, set(AB.REMINDER_OPS) - {'reminders.hello'}, mac.REMINDERS))
        self.assertGreater(min(AB.REMINDER_WAIT_S.values()), m.ASK_S)
        self.assertEqual((m.MAX_TITLE, m.MAX_ROWS), (rules.MAX_TITLE, rules.MAX_HITS))
        self.assertLessEqual(set(re.findall(r'Refusal\("([a-z_]+)"\)', self.swift)), set(m.c.WORDS))
        self.assertEqual({'reminders.' + x for x in m.CHANGES}, set(rules.WRITES))
        for op, fields in rules.WRITES.items():
            self.assertEqual({'item' if k == 'id' else k for k in fields} | {'bind'}, set(m.OPS[op]))
        self.assertEqual(self.m.c.HOME, os.path.dirname(AB.REMINDERS_HELPER))

    def test_the_app_and_its_stand_in_tell_the_same_fields(self):
        told = self.swift[self.swift.index('func told('):self.swift.index('/// Save once')]
        self.assertEqual(set(re.findall(r'out\["(\w+)"\] =', told)), set(FIXTURE.blank('a', 'b', 'c')))

    def test_the_app_has_only_its_commands_and_no_way_to_delete(self):
        self.assertEqual(set(re.findall(r'cmd == "(\w+)"', self.swift)) | set(re.findall(r'case "(\w+)":', self.swift)),
                         {'accounts', 'lists', 'items', *self.m.CHANGES})
        for word in ('.remove(', 'saveCalendar', 'EKEvent(', 'requestFullAccessToEvents', 'requestAccess(', 'Process(', 'NSAppleScript', 'URLSession', 'http', 'addAlarm', 'recurrenceRules ='):
            self.assertNotIn(word, self.swift)
        self.assertEqual((self.swift.count('.save(r, commit: true)'), self.swift.count('requestFullAccessToReminders')), (1, 1))
        self.assertLess(self.swift.index('sent.yes = true'), self.swift.index('.save(r, commit: true)'))
        self.assertEqual(self.swift.count('else { return true }'), 1, 'a list that does not say it is private counts as shared')

    def test_the_companion_starts_only_its_app_and_opens_no_port(self):
        for word in ('socket', 'shell=True', 'os.system', 'http.', 'urllib', 'Popen', 'osascript'):
            self.assertNotIn(word, self.py)
        self.assertEqual(set(re.findall(r"\['(/[^']+)'", self.py)), {'/usr/bin/open'})
        self.assertNotIn('fixture', self.py[self.py.index("if word == 'serve' and alone"):])

    def test_there_is_no_substitute_for_reminders(self):
        text = (WEB / 'icloud_assets' / 'reminders.py').read_text() + (WEB / 'icloud_assets' / 'mac.py').read_text()
        self.assertEqual(set(re.findall(r'^(?:from|import) (\S+)', text, re.M)), {'datetime', 're', 'zoneinfo', 'threading', '.', '.rules', '.companion', '.windows'})

    def test_the_build_needs_no_administrator_and_downloads_nothing(self):
        for word in ('curl', 'http:', 'https:', 'launchctl', 'osascript', 'tccutil'):
            self.assertNotIn(word, self.sh)
        self.assertNotRegex(self.sh, r'(?m)^\s*sudo ')
        self.assertEqual(subprocess.run(['bash', '-n', str(MACOS / 'install-reminders.sh')]).returncode, 0)
        info = plistlib.loads((MACOS / 'Reminders-Info.plist').read_bytes())
        self.assertTrue(info['NSRemindersFullAccessUsageDescription'])
        self.assertEqual({k for k in info if k.startswith('NS')}, {'NSRemindersFullAccessUsageDescription'}, 'one permission, and no other')

    def test_nothing_here_is_a_tool_or_an_rpc_method(self):
        for f in (WEB / 'broker.py', WEB / 'mcp_requests.py'):
            self.assertNotIn('icloud_assets', f.read_text())


if __name__ == '__main__':
    unittest.main()
