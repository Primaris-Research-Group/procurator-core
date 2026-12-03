"""0.51.1: the nightly mirror (ai_mirror.py) against a scripted home machine. Invented chats only (matter lease-dispute)."""
import datetime as dt
import json
import os
import tempfile
import unittest

import ai_mirror as AM
import aichats as A
import memory_index as M
from test_memory_index import FakeMatters

ET = AM.EASTERN


def at(hour, minute=0, day=24):
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=ET).timestamp()


class FakeLanes:
    def __init__(self, test):
        self.t, self.online, self.jobs, self.started, self.closed, self.pause = test, True, [], [], [], []

    def machine(self, name):
        return {'name': name, 'online': self.online} if name == 'home' else None

    def paused(self):
        return self.pause

    @staticmethod
    def noun(m):
        return 'PC'

    def start(self, machine, sid, profile, url):
        self.started.append((machine, profile, url))

    def close(self, pid):
        self.closed.append(pid)

    def submit(self, machine, op, payload, timeout=70, grace=20):
        self.jobs.append((op, payload))
        if op == 'driver':
            return json.dumps(self.t.answer(payload['input'])) + '\n', 'ok'
        return '{"ok": true}', 'ok'


def turns(text):
    return [{'role': 'user', 'text': text}, {'role': 'assistant', 'text': 'An answer about ' + text}]


class Mirror(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.t = [at(2)]
        clock = lambda: self.t[0]
        mem = M.MemoryIndex(os.path.join(d, 'm.sqlite3'), health=lambda x: 'HEALTHMARK' in x, matters=FakeMatters(), now=clock)
        self.chats = A.ChatStore(os.path.join(d, 'aichats.sqlite3'), memindex=mem, now=clock)
        mem.aichat_text = self.chats.text_for_ref
        self.lanes = FakeLanes(self)
        self.notes, self.busy = [], False
        self.listing = {'chatgpt': [], 'claude': []}
        self.chat_answers = {}
        self.m = AM.Mirror(os.path.join(d, 'mirror.sqlite3'), self.chats, self.lanes, telegram=self.notes.append,
                           busy=lambda name: self.busy, driver_result=lambda out, op, n, timed_out=False: json.loads(out.strip().splitlines()[-1]),
                           now=clock, sleep=lambda s: self.t.__setitem__(0, self.t[0] + s))
        for s in AM.SERVICES:
            self.m._set(s, ready=True)

    def answer(self, inp):
        self.t[0] += 5
        if inp['operation'] == 'mirror_list':
            self.last_since = inp['since']
            got = self.listing[inp['service']]
            return got if isinstance(got, dict) else {'ok': True, 'conversations': got, 'complete': True}
        a = self.chat_answers.get(inp['id'])
        if a is not None:
            return a
        upd = next(c['updated'] for c in self.listing[inp['service']] if c['id'] == inp['id'])
        return {'ok': True, 'title': 'Chat ' + inp['id'], 'turns': turns('the lease deposit %s %d' % (inp['id'], upd)), 'url': 'https://chatgpt.com/c/' + inp['id'],
                'updated': upd}

    def opened(self):
        return [p['input']['id'] for op, p in self.lanes.jobs if op == 'driver' and p['input']['operation'] == 'mirror_chat']

    def test_first_run_then_incremental(self):
        now = self.t[0]
        self.listing['chatgpt'] = [{'id': 'aaaa-1111', 'title': 'Deposit', 'updated': now - 3600},
                                   {'id': 'bbbb-2222', 'title': 'Renewal', 'updated': now - 7200},
                                   {'id': 'cccc-3333', 'title': 'Project chat', 'updated': now - 9000, 'project': 'g-p-private1'}]
        self.m.skip('https://chatgpt.com/g/g-p-private1-secret/project')
        r = self.m.attempt('chatgpt')
        self.assertTrue(r['ran'])
        self.assertEqual(sorted(self.opened()), ['aaaa-1111', 'bbbb-2222'])
        self.assertEqual((r['counts']['new'], r['counts']['never_open']), (2, 1))
        self.assertAlmostEqual(self.last_since, now - 7 * 86400, delta=1)
        self.assertEqual(self.lanes.started[0], ('home', 'chatgpt-mirror', 'https://chatgpt.com/'))
        self.assertEqual(len(self.lanes.closed), 1, 'the mirror browser is always closed')
        c = self.chats.get('chatgpt', 'aaaa-1111')
        self.assertEqual((c['source'], c['n_turns']), ('mirror', 2))
        # next night: only the changed conversation is opened; the list starts a day before the last high-water mark
        self.lanes.jobs.clear()
        self.listing['chatgpt'][1]['updated'] = self.t[0]
        r = self.m.attempt('chatgpt')
        self.assertEqual(self.opened(), ['bbbb-2222'])
        self.assertEqual((r['counts']['updated'], r['counts']['unchanged']), (1, 1))
        self.assertAlmostEqual(self.last_since, now - 3600 - 86400, delta=1)
        self.assertEqual(self.chats.runs(5, source='mirror')[0]['counts']['updated'], 1)

    def test_limits_leave_the_rest_for_tomorrow(self):
        now = self.t[0]
        self.listing['claude'] = [{'id': '%08d-0000-0000-0000-000000000000' % i, 'title': 'c%d' % i, 'updated': now - i * 60} for i in range(45)]
        r = self.m.attempt('claude')
        self.assertEqual(r['counts']['opened'], AM.MAX_CHATS)
        self.assertEqual(r['counts']['left_for_tomorrow'], 5)
        self.assertIsNone(self.m.state('claude')['high_water'], 'not advanced past chats it has not read')
        self.lanes.jobs.clear()
        r = self.m.attempt('claude')
        self.assertEqual(r['counts']['opened'], 5); self.assertEqual(r['counts']['unchanged'], 40)
        self.assertIsNotNone(self.m.state('claude')['high_water'])

    def test_time_limit(self):
        now = self.t[0]
        self.listing['chatgpt'] = [{'id': 'id%06d' % i, 'title': 'x', 'updated': now - i} for i in range(30)]
        orig = self.answer

        def slow(inp):
            self.t[0] += 60
            return orig(inp)
        self.answer = slow
        r = self.m.attempt('chatgpt')
        self.assertLess(r['counts']['opened'], 30); self.assertIn('limit reached', r['note'])

    def test_stop_rules(self):
        self.listing['chatgpt'] = {'ok': False, 'kind': 'signin_needed'}
        r = self.m.attempt('chatgpt')
        self.assertEqual(r['stopped'], 'signin_needed')
        self.assertFalse(self.m.state('chatgpt')['ready']); self.assertIn('/sync signin chatgpt', self.notes[-1])
        self.assertEqual(self.m.attempt('chatgpt')['why'], 'not_signed_in')
        now = self.t[0]
        self.listing['claude'] = [{'id': '1%07d-0000-0000-0000-000000000000' % i, 'title': 'x', 'updated': now - i} for i in range(5)]
        self.chat_answers['10000001-0000-0000-0000-000000000000'] = {'ok': False, 'kind': 'challenge'}
        r = self.m.attempt('claude')
        self.assertEqual(r['stopped'], 'challenge'); self.assertEqual(self.m.state('claude')['paused'], 'challenge')
        self.assertIn('/sync resume claude', self.notes[-1])
        n = len(self.opened())
        self.assertEqual(self.m.attempt('claude')['why'], 'paused'); self.assertEqual(len(self.opened()), n, 'nothing retried while paused')
        self.m.call('sync_resume', {'service': 'claude'})
        self.chat_answers.clear()
        for i in range(1, 4):
            self.chat_answers['1%07d-0000-0000-0000-000000000000' % i] = {'ok': False, 'kind': 'chat_not_readable'}
        r = self.m.attempt('claude')
        self.assertEqual(r['stopped'], 'unrecognized'); self.assertEqual(self.m.state('claude')['paused'], 'unrecognized')

    def test_nightly_window_busy_offline_and_morning_line(self):
        self.listing['chatgpt'] = [{'id': 'aaaa-1111', 'title': 'x', 'updated': self.t[0] - 60}]
        self.t[0] = at(0, 30)
        self.assertIsNone(self.m.tick(), 'outside the window nothing happens')
        self.t[0] = at(1, 10)
        self.busy = True
        r = self.m.tick()
        self.assertEqual(r['why'], 'browser_busy'); self.assertEqual(self.lanes.started, [])
        self.busy = False
        self.t[0] = at(1, 20)
        r = self.m.tick()
        self.assertTrue(r['ran']); self.assertEqual(self.m.state('chatgpt')['night'], '2026-11-24')
        self.t[0] = at(1, 30)
        self.assertTrue(self.m.tick()['ran'], 'then Claude, on the next tick')
        # the next night: the PC is off; nothing starts anywhere, and one line in the morning
        self.lanes.online = False
        self.lanes.started.clear()
        for h in (1, 2, 3):
            self.t[0] = at(h, 5, day=25)
            self.m.tick()
        self.assertEqual(self.lanes.started, [])
        self.assertEqual(self.notes, [])
        self.t[0] = at(6, 0, day=25)
        self.m.tick()
        self.assertEqual(len(self.notes), 1); self.assertIn('the PC was offline', self.notes[0])
        self.t[0] = at(7, 0, day=25)
        self.m.tick()
        self.assertEqual(len(self.notes), 1, 'said once')

    def test_off_skip_forget_and_commands(self):
        self.m.call('sync_set', {'service': 'chatgpt', 'on': False})
        self.assertEqual(self.m.attempt('chatgpt')['why'], 'off')
        self.m.call('sync_set', {'service': 'chatgpt', 'on': True})
        now = self.t[0]
        self.listing['chatgpt'] = [{'id': 'aaaa-1111', 'title': 'x', 'updated': now - 60}, {'id': 'dddd-4444', 'title': 'y', 'updated': now - 60}]
        self.m.call('sync_skip', {'link': 'https://chatgpt.com/c/dddd-4444'})
        self.chats.upsert('chatgpt', 'aaaa-1111', turns('old copy'), updated=now - 9999, source='export')
        self.chats.forget('chatgpt', 'aaaa-1111')
        r = self.m.attempt('chatgpt')
        self.assertEqual((r['counts']['forgotten'], r['counts']['never_open']), (1, 1))
        self.assertIsNone(self.chats.get('chatgpt', 'aaaa-1111'))
        with self.assertRaises(ValueError):
            self.m.call('sync_skip', {'link': 'https://example.com/c/abc'})
        with self.assertRaises(ValueError):
            self.m.call('sync_set', {'service': 'gemini', 'on': True})
        out = self.m.call('sync_signin', {'service': 'claude'})
        self.assertIn('/sync ready claude', out['message'])
        self.assertEqual(self.lanes.jobs[-1], ('signin', {'profile': 'claude-mirror', 'url': 'https://claude.ai/recents'}))
        self.m.call('sync_ready', {'service': 'claude'})
        self.assertEqual(self.lanes.jobs[-1], ('profile', {'profile': 'claude-mirror', 'ready': True}))
        st = self.m.call('sync_status', {})
        self.assertEqual(st['machine'], 'pc'); self.assertTrue(st['services']['claude']['ready'])
        self.m.call('sync_machine', {'machine': 'mac'})
        self.assertEqual(self.m.attempt('chatgpt')['why'], 'machine_offline', 'the Mac is not online here; the mirror never moves by itself')

    def test_an_old_worker_is_named(self):
        self.listing['chatgpt'] = {'ok': False, 'kind': 'unsupported_on_home_browser'}
        r = self.m.attempt('chatgpt')
        self.assertIn('older than 1.6.0', self.notes[-1]); self.assertIsNone(self.m.state('chatgpt')['paused'])

    def test_health_chats_are_not_kept(self):
        now = self.t[0]
        self.listing['chatgpt'] = [{'id': 'eeee-5555', 'title': 'x', 'updated': now - 60}]
        self.chat_answers['eeee-5555'] = {'ok': True, 'title': 'Labs', 'turns': turns('HEALTHMARK results'), 'updated': now - 60}
        r = self.m.attempt('chatgpt')
        self.assertEqual(r['counts']['skipped_health'], 1)
        self.assertIsNone(self.chats.get('chatgpt', 'eeee-5555'))
        self.assertIn('health chats not kept', AM.Mirror.result_line('chatgpt', r))


if __name__ == '__main__':
    unittest.main()
