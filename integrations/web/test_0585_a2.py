"""0.58.5 A2: a locked Mac must not fail silently. Behind the macOS lock screen the home browser reads pages but cannot click (46 clicks
timed out) or take pictures (57 failed); 29 cases ran that way with no warning. Two results in a row of a click not dispatched by
timeout, or of a picture that failed, while page reads still answer, pause the task at once, with one message to the owner. The
task goes back to active by /webcontinue or by a probe that succeeds at its next step (the owner's word reaches it that way: the
assistant sends the step again); each way writes "resumed". A read-only task on a public page that nothing ties to a sign-in moves
to the cloud browser by itself at its next step (only its current address moves), and its log then covers both browsers.
"""
import json
import tempfile
import time
import unittest
from pathlib import Path

from broker import Broker
from test_0540 import Base, CONTEXT
from test_broker import Provider

SITE = 'https://www.example.com'


def ctl(ref, tag, typ, label):
    return {'ref': ref, 'tag': tag, 'type': typ, 'name': label.lower(), 'id': '', 'label': label, 'href': '', 'form_action': '',
            'disabled': False, 'checked': False, 'value': '', 'options': []}


class Mac:
    """The Mac's side of the home lane: reads always answer unless it is offline; when locked, clicks time out and pictures fail."""
    def __init__(self, inner):
        self.inner, self.locked, self.offline, self.busy, self.ops = inner, False, False, False, []

    def run(self, s, op, **kw):
        self.ops.append(op)
        if self.offline:
            return {'ok': False, 'kind': 'not_dispatched', 'error_stage': 'connect', 'error_type': 'home_offline'} if op == 'act' else {'ok': False, 'kind': 'home_offline'}
        if op == 'act' and self.busy:
            return {'ok': False, 'kind': 'not_dispatched', 'reason': 'page_busy', 'error_stage': 'action', 'error_type': 'timeout'}
        if op == 'act' and self.locked:
            return {'ok': False, 'kind': 'not_dispatched', 'error_stage': 'action', 'error_type': 'timeout'}
        if op == 'screenshot':
            return {'ok': False, 'kind': 'screenshot_failed', 'failed': []} if self.locked else {'ok': True, 'image_b64': '', 'url': s.get('url')}
        return self.inner.run(s, op, **kw)


class OnTheMac(Base):
    MODE = 'research'
    REQS = ('the price of a 6 ft USB-C cable',)
    MACHINE = 'mac'
    OS = None                    # what the machine's worker reports (vitals.os); None: an older worker that reports nothing
    OTHERS = ()                  # other home machines online: (name, os)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.p.snap = {'url': SITE + '/cables', 'title': 'Cables', 'text': 'USB-C cables $9.99', 'frame_count': 0, 'form_errors': [],
                       'controls': [ctl('next', 'button', 'button', 'Next page'), ctl('sort', 'button', 'button', 'Sort by price')]}
        self.s = self.b.call('open', {'request_id': 'a2-open-0585', 'url': SITE + '/cables'})
        sid = self.s['id']
        for name, os_, sessions in ((self.MACHINE, self.OS, [sid]),) + tuple((n, o, []) for n, o in self.OTHERS):
            lane = Path(self.b.lanes.root) / name; lane.mkdir(parents=True, exist_ok=True)
            (lane / 'hello.json').write_text(json.dumps({'name': name, 'label': name, 'seen_at': time.time() * 1000 + 3.6e6, 'version': '1.9.0', 'sessions': sessions,
                                                          **({'vitals': {'os': os_}} if os_ else {})}))
        with self.b.db() as db:
            db.execute('UPDATE sessions SET provider_id=? WHERE id=?', ('home:%s:%s' % (self.MACHINE, sid), sid))
        self.mac = Mac(self.p); self.b.lanes.run = self.mac.run
        self.b.call('snapshot', {'id': sid})
        t = self.b.call('task_prepare', {'request_id': 'a2-task-0585', 'session_id': sid, 'title': 'Cable price', 'goal': 'Read the price of a USB-C cable.',
                                         'mode': self.MODE, 'facts': ['USB-C cable 6 ft'], 'max_steps': 20})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True); self.id = t['id']
        self.n = 0
        if self.MODE == 'research':
            self.reqs(list(self.REQS))
        self.sent = len(self.p.messages)

    def click(self):
        try:
            return self.step([{'kind': 'click', 'ref': 'next'}])
        except ValueError as e:
            return {'status': 'error', 'error': str(e)}

    def locked_notices(self):
        return [m for m in self.p.messages[self.sent:] if 'screen looks locked' in m]

    def status(self):
        return self.b.tasks.row(self.id)['status']

    def kinds(self):
        with self.b.db() as db:
            return [x['kind'] for x in db.execute('SELECT kind FROM task_events WHERE task_id=? ORDER BY rowid', (self.id,))]


class Pause(OnTheMac):
    MODE = 'autonomous'          # nothing moves it: the pause itself is what is tested

    def test_two_timed_out_clicks_in_a_row_pause_the_task_with_one_message(self):
        self.mac.locked = True
        self.click(); self.assertEqual(self.status(), 'active')
        self.click()
        self.assertEqual(self.status(), 'paused')
        self.assertTrue(json.loads(self.b.tasks.row(self.id)['result'])['locked_screen'])
        self.assertEqual(len(self.locked_notices()), 1)
        notice = self.locked_notices()[0]
        self.assertIn('Unlock it and say continue (or send /webcontinue %s)' % self.id, notice)
        self.assertNotIn('say to use the PC', notice)
        lane = self.b.call('task_lane', {'id': self.id, 'after': {'kind': 'worker', 'steps_before': 0}}, True)
        self.assertTrue(lane['locked']); self.assertFalse(lane['again'])      # the worker's run ends here (webextras.speedRunner)
        out = self.click()                                         # the next step: the probe fails, and nobody is told again
        self.assertEqual(out['status'], 'mac_locked'); self.assertEqual(self.status(), 'paused')
        self.click()
        self.assertEqual(len(self.locked_notices()), 1)

    def test_two_failed_pictures_in_a_row_pause_too(self):
        self.mac.locked = True
        s = self.b.session(self.s['id'])
        self.b.screenshot_to_owner(s, 'one'); self.assertEqual(self.status(), 'active')
        self.b.screenshot_to_owner(s, 'two')
        self.assertEqual(self.status(), 'paused'); self.assertEqual(len(self.locked_notices()), 1)

    def test_one_failure_does_not_pause(self):
        self.mac.locked = True; self.click()
        self.mac.locked = False; self.click(); self.mac.locked = True; self.click()
        self.assertEqual(self.status(), 'active'); self.assertEqual(self.locked_notices(), [])

    def test_a_busy_page_does_not_pause(self):
        self.mac.busy = True
        for _ in range(3):
            self.click()
        self.assertEqual(self.status(), 'active'); self.assertEqual(self.locked_notices(), [])

    def test_reads_failing_too_is_not_this_pause(self):
        self.mac.offline = True
        for _ in range(3):
            self.click()
        self.assertNotEqual(self.status(), 'paused'); self.assertEqual(self.locked_notices(), [])
        # a read that fails between two timed-out clicks: the Mac is not answering at all, not locked
        self.mac.offline = False
        s = self.b.session(self.s['id'])
        self.b.lock_watch(s, 'act', {'ok': False, 'kind': 'not_dispatched', 'error_stage': 'action', 'error_type': 'timeout'})
        self.b.lock_watch(s, 'snapshot', {'ok': False, 'kind': 'home_offline'})
        self.b.lock_watch(s, 'act', {'ok': False, 'kind': 'not_dispatched', 'error_stage': 'action', 'error_type': 'timeout'})
        self.assertNotEqual(self.status(), 'paused'); self.assertEqual(self.locked_notices(), [])

    def test_every_way_back_to_active_writes_resumed(self):
        self.mac.locked = True; self.click(); self.click(); self.assertEqual(self.status(), 'paused')
        self.mac.locked = False
        out = self.click()                                          # a probe that succeeds: the owner unlocked it
        self.assertEqual(out['status'], 'completed'); self.assertEqual(self.status(), 'active')
        self.assertEqual(self.kinds().count('resumed'), 1)
        self.mac.locked = True; self.click(); self.click(); self.assertEqual(self.status(), 'paused')
        self.b.call('task_resume', {'id': self.id, 'context': CONTEXT}, True)   # the owner's /webcontinue
        self.assertEqual(self.status(), 'active'); self.assertEqual(self.kinds().count('resumed'), 2)


class ByPlatform(OnTheMac):
    """A browser is on a Mac when the machine's worker reports macOS, whatever the machine is named (the Mac installer takes any
    BROWSER_NAME; it defaults to mac). A machine that reports another system is not a Mac, even named mac."""
    MODE = 'autonomous'
    MACHINE, OS = 'studio', 'macOS 15.1'

    def test_a_mac_named_otherwise_pauses(self):
        self.mac.locked = True; self.click(); self.click()
        self.assertEqual(self.status(), 'paused'); self.assertEqual(len(self.locked_notices()), 1)

    def test_a_machine_that_reports_another_system_is_not_a_mac(self):
        with (Path(self.b.lanes.root) / 'studio' / 'hello.json').open('r+') as f:
            h = json.load(f); h['vitals'] = {'os': 'WSL2 Ubuntu'}; f.seek(0); f.truncate(); json.dump(h, f)
        self.mac.locked = True; self.click(); self.click()
        self.assertEqual(self.status(), 'active'); self.assertEqual(self.locked_notices(), [])


class Offers(OnTheMac):
    """The message offers only what exists: unlock it and say continue (or /webcontinue); or /webstop and the task again on the PC
    (when a PC is online) or in the cloud browser (when the site may go there), which the assistant prepares."""
    MODE = 'autonomous'
    OTHERS = (('home', 'WSL2 Ubuntu'),)

    def test_the_message_offers_the_pc_and_the_cloud_when_both_exist(self):
        self.mac.locked = True; self.click(); self.click()
        notice = self.locked_notices()[0]
        self.assertIn('Unlock it and say continue (or send /webcontinue %s)' % self.id, notice)
        self.assertIn('Or send /webstop %s and say to do it on the PC or in the cloud browser: I start it again there.' % self.id, notice)

    def test_no_pc_online_and_a_health_site_leave_nothing_but_unlocking(self):
        for name in self.b.lanes.machines():
            if name['name'] == 'home':
                (Path(self.b.lanes.root) / 'home' / 'hello.json').unlink()
        self.b.health_site = lambda target: {'name': 'lab'}
        self.mac.locked = True; self.click(); self.click()
        notice = self.locked_notices()[0]
        self.assertIn('Unlock it and say continue', notice)
        self.assertNotIn('/webstop', notice); self.assertNotIn('cloud browser', notice); self.assertNotIn('the PC', notice)


class Move(OnTheMac):
    REQS = ('Stay on example.com only; no other site', 'the price of a 6 ft USB-C cable')

    def lock(self):
        self.mac.locked = True; self.click(); self.click()
        self.assertEqual(self.status(), 'paused')

    def test_a_read_only_task_on_a_public_page_moves_to_the_cloud_with_its_address_only(self):
        mac = self.s['id']
        self.lock()
        self.assertIn('moves to the cloud browser', self.locked_notices()[0])
        out = self.click()
        self.assertEqual(out['status'], 'moved_to_cloud')
        spec = json.loads(self.b.tasks.row(self.id)['spec'])
        self.assertNotEqual(spec['session_id'], mac); self.assertEqual(spec['browsers'], [mac])
        cloud = self.b.session(spec['session_id'])
        self.assertFalse(str(cloud['provider_id']).startswith('home:'))
        self.assertEqual(cloud['url'], SITE + '/cables')
        self.assertEqual(self.status(), 'active'); self.assertIn('resumed', self.kinds())
        self.assertEqual(len(self.locked_notices()), 1)

    def test_a_signed_in_or_health_site_is_never_moved(self):
        stubs = {
            'vault login': lambda: setattr(self.b, 'vault_login_for', lambda target: 'portal'),
            'saved login': lambda: setattr(self.b.sites, 'home_login_for', lambda origin: 'shop'),
            'health site': lambda: setattr(self.b, 'health_site', lambda target: {'name': 'lab'}),
            'home profile': lambda: setattr(self.b.lanes, 'rule_for', lambda domain: {'domain': domain, 'lane': 'home:mac', 'source': 'owner', 'rule': domain}),
            'sign-in in its log': lambda: self.b.event(self.id, 'signin_step', {'did': 'signed in'}),
        }
        for name, stub in stubs.items():
            with self.subTest(name=name):
                self.setUp(); stub()
                mac = self.s['id']
                self.lock()
                self.assertEqual(self.click()['status'], 'mac_locked')
                self.assertEqual(json.loads(self.b.tasks.row(self.id)['spec'])['session_id'], mac)
                self.assertNotIn('moves to the cloud browser', self.locked_notices()[0])
                self.tearDown()
        self.setUp()

    def test_a_moved_tasks_stay_rule_counts_the_pages_of_both_browsers(self):
        self.b.note_read(self.s['id'], 'https://maps.example.org/', {'url': 'https://maps.example.org/', 'title': 'Map', 'text': 'Map'})
        self.lock(); self.click()
        cloud = json.loads(self.b.tasks.row(self.id)['spec'])['session_id']
        self.b.note_read(cloud, SITE + '/cables', {'url': SITE + '/cables', 'title': 'Cables', 'text': 'USB-C cable 6 ft $9.99'})
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: .*maps\.example\.org'):
            self.complete(answer='USB-C cable 6 ft, $9.99', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': SITE + '/cables'}])

    def test_the_answer_names_the_browsers_used(self):
        self.lock(); self.click()
        cloud = json.loads(self.b.tasks.row(self.id)['spec'])['session_id']
        self.b.note_read(cloud, SITE + '/cables', {'url': SITE + '/cables', 'title': 'Cables', 'text': 'USB-C cable 6 ft $9.99'})
        out = self.complete(answer='USB-C cable 6 ft, $9.99', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': SITE + '/cables'}])
        self.assertEqual(out['status'], 'complete')
        self.assertEqual(out['browsers_used'], ['Mac', 'cloud browser'])
        self.assertIn('the cloud browser', out['next']); self.assertIn('Mac', out['next'])


if __name__ == '__main__':
    unittest.main()
