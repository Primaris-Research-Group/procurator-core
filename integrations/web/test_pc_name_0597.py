"""0.59.7: the PC answers to "pc" under both names it can be registered with (web 0.59.7, lanes.PC_NAMES).

Dec 25, 2026, the first Windows PC added with a join code: the join registers it as "pc", every word "pc" meant the older name "home",
and "Their PC is offline." was the answer to /homesignin SITE URL pc while /weblane showed the PC online in the same minute. The
stand-in PC here is the one test_lanes.py uses; the broker and the lanes are the real ones."""
import json
import time
import unittest
from pathlib import Path

import lanes as LN
import test_machine_join_0574 as TJ
import test_signin_vault as TV
from test_lanes import Base

OUTLOOK = 'https://outlook.office.com/mail/'


class Pcs(Base):
    def each(self, check):
        for name in ('pc', 'home'):
            with self.subTest(registered=name):
                self.tearDown(); self.setUp()
                try:
                    self.start_pc(name=name)
                    check(name, self.b.lanes)
                finally:
                    self.pc.stop = True
                    time.sleep(0.12)

    def other(self, name, online=True, age_s=0):
        d = Path(self.tmp.name) / 'lanes' / name
        d.mkdir(parents=True, exist_ok=True)
        seen = int((time.time() - (age_s if online else max(age_s, 600))) * 1000)
        (d / 'hello.json').write_text(json.dumps({'name': name, 'label': name.upper(), 'seen_at': seen, 'profiles': [], 'sessions': []}))


class PcName(Pcs):
    """Every check runs with the PC registered as "pc" (a join code) and as "home" (the older installs)."""

    def test_homesignin_and_homeready_that_name_the_pc(self):
        def check(name, L):
            out = self.b.call('home_signin', {'site': 'outlook', 'url': OUTLOOK, 'machine': 'pc'}, True)
            self.assertEqual((out['machine'], out['machine_word']), (name, 'pc'))
            self.assertEqual(self.pc.seen[-1]['op'], 'signin')
            done = self.b.call('home_ready', {'site': 'outlook', 'machine': 'pc'}, True)
            self.assertEqual((done['machine'], done['ready']), (name, True))
            self.assertEqual(L.shared_ready(name), {'outlook'})
        self.each(check)

    def test_a_page_opened_on_the_pc_by_name(self):
        def check(name, L):
            for word in ('pc', 'home', None):
                self.assertEqual(L.choose('https://es.wikipedia.org/wiki/Miami', prefer=word)[:2], ('home', name), word)
            s = self.b.call('open', {'url': 'https://www.leaveco.example/absence', 'browser': 'pc', 'request_id': 'pc-name-0001'}, False)
            self.assertTrue(str(self.b.session(s['id'])['provider_id']).startswith('home:%s:' % name))
            self.assertEqual(s['machine'], 'pc')
        self.each(check)

    def test_the_vault_opens_its_own_page_on_the_pc(self):
        """The vault names the computer that holds the login; the broker must find that computer again."""
        def check(name, L):
            s = self.b.open_for_vault('https://www.leaveco.example/absence', LN.machine_word(name))
            self.assertTrue(str(self.b.session(s['id'])['provider_id']).startswith('home:%s:' % name))
        self.each(check)

    def test_a_website_kept_on_the_pc(self):
        def check(name, L):
            r = self.b.call('lane_set', {'site': 'outlook.office.com', 'lane': 'pc'}, True)
            self.assertEqual((r['lane'], r['lane_text']), ('home:' + name, 'home:pc'))
            self.assertEqual(L.choose(OUTLOOK)[:2], ('home', name))
            self.assertEqual(L.rule_for('outlook.office.com')['lane'], 'home:' + name)
        self.each(check)

    def test_a_pin_saved_before_this_release_still_finds_the_pc(self):
        self.start_pc(name='pc')
        L = self.b.lanes
        L._put('site_lane', {'office.com': 'home:home'})
        self.assertEqual(L.choose(OUTLOOK)[:2], ('home', 'pc'))
        L._put('home_machine_order', ['home', 'mac'])
        self.assertEqual(L.machine_order(), ['pc', 'mac'])
        L._put('home_machine_paused', ['home'])
        self.assertEqual(L.paused(), ['pc'])

    def test_order_pause_and_one_task_route(self):
        def check(name, L):
            self.other('mac')
            self.assertEqual(L.machine_order(), ['mac', name])
            self.assertEqual(self.b.call('lane_set', {'order': ['pc', 'mac']}, True)['order'], ['pc', 'mac'])
            self.assertEqual(L.pick_machine()['name'], name)
            L.set_paused('pc')
            self.assertEqual(L.pick_machine()['name'], 'mac')
            with self.assertRaisesRegex(ValueError, 'Their PC is set aside right now'):
                self.other(name, online=True); L.set_paused('pc'); L.pick_machine = lambda *a, **k: None
                L.choose('https://www.dominos.com', prefer='pc')
            del L.pick_machine
            L.set_paused('pc', off=True)
            self.b.call('route_once', {'site': 'dominos.com', 'browser': 'pc'}, True)
            self.assertEqual(L.choose('https://www.dominos.com', prefer='pc', owner_once=True)[:2], ('home', name))
        self.each(check)

    def test_the_words_say_pc(self):
        def check(name, L):
            m = L.machine(name)
            self.assertEqual((L.noun(m), L.noun(name), LN.machine_word(name), LN.lane_text('home:' + name)), ('PC', 'PC', 'pc', 'home:pc'))
            st = self.b.call('lane_status', {}, True)
            self.assertEqual((st['machines'][0]['word'], st['order']), ('pc', ['mac', 'pc']))
        self.each(check)

    def test_with_both_names_the_one_that_is_online(self):
        self.other('home', online=False)
        self.start_pc(name='pc')
        L = self.b.lanes
        self.assertEqual(L.named('pc'), 'pc')
        self.assertEqual(L.choose(OUTLOOK, prefer='pc')[:2], ('home', 'pc'))
        self.other('home')
        self.assertEqual(L.named('pc'), 'home')                    # both online: the older name, as before this release
        self.assertEqual(L.named('mac'), 'mac')

    def test_the_wait_of_a_background_task_asks_about_the_right_computer(self):
        def check(name, L):
            asked = []
            self.b.work.busy = lambda resource, lane=None: asked.append(lane)
            self.b.work.call('work_resource_free', {'resource': 'browser', 'machine': 'pc'}, True)
            self.assertEqual(asked, [name])
        self.each(check)


class OfflineWords(Pcs):
    """"Offline" is said only of a computer that is registered and silent."""

    def signin(self, word):
        with self.assertRaises(ValueError) as e:
            self.b.lanes.signin('outlook', OUTLOOK, word)
        return str(e.exception)

    def test_no_such_computer(self):
        self.other('mac')
        said = self.signin('pc')
        self.assertNotIn('offline', said)
        self.assertIn('No PC is added to this server. Added here: MAC (mac).', said)

    def test_no_computer_at_all(self):
        said = self.signin('pc')
        self.assertNotIn('offline', said)
        self.assertIn('No home computer is added to this server yet', said)

    def test_really_offline(self):
        for name in ('pc', 'home'):
            with self.subTest(registered=name):
                self.tearDown(); self.setUp()
                self.other(name, online=False)
                self.assertIn('Their PC is offline: it has not reached the server for 10 min', self.signin('pc'))


class VaultOnPc(TV.Vault):
    """The vault with one computer, a PC, under each of its names. Its own tests (a Mac) are not run again here."""
    def test_a_sign_in_names_the_pc_or_no_computer(self):
        for name in ('pc', 'home'):
            for browser in ('pc', None):
                with self.subTest(registered=name, browser=browser):
                    self.setUp()
                    (self.lane / 'hello.json').unlink()
                    lane = self.lane.parent / name
                    lane.mkdir(parents=True, exist_ok=True)
                    (lane / 'hello.json').write_text(json.dumps({'name': name, 'label': 'LAPTOP', 'seen_at': self.t[0] * 1000, 'version': '1.9.3'}))
                    entry = {'id': 'e' * 16, 'site': 'portal', 'label': 'Portal', 'mode': 'stored', 'login_url': TV.SITE + '/login', 'origins': json.dumps([TV.SITE])}
                    self.v._holders = lambda e: [name]
                    self.assertEqual(self.v._pick_machine(entry, browser), name)
                    opened = []
                    self.b.open_browsers = lambda: []
                    self.b.open_for_vault = lambda url, word: opened.append(self.b.lanes.choose(url, prefer=word)[:2]) or {'id': 's1'}
                    self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:%s:%s' % (name, 'ab' * 8), 'status': 'open'}
                    s = self.v._session_for(entry, None, browser)
                    self.assertEqual((s['provider_id'].split(':')[1], opened), (name, [('home', name)]))


class JoinNames(TJ.JoinEndToEnd):
    """"home" and "pc" are one word to the owner, so a second PC may not take the free one of the two."""
    def test_a_pc_that_joins_where_an_older_pc_is_registered(self):
        from unittest import mock
        lane = Path(self.v.lanes.root) / 'home'
        lane.mkdir(parents=True, exist_ok=True)
        (lane / 'hello.json').write_text(json.dumps({'name': 'home', 'label': 'Desk PC', 'seen_at': int(time.time() * 1000)}))
        p = mock.patch.object(TJ.BW.platform, 'system', return_value='Linux')
        p.start(); self.addCleanup(p.stop)
        rc, said = self.join(self.dash.joins.mint()['line'].replace('127.0.0.1', 'box.example.com'))
        self.assertEqual(rc, 0, said)
        self.assertEqual(self.applied[0][1]['name'], 'pc-2')


# Only the tests written in this file run for the two borrowed classes.
for cls in (VaultOnPc, JoinNames):
    for k in dir(cls):
        if k.startswith('test_') and k not in cls.__dict__:
            setattr(cls, k, None)
del cls, k


if __name__ == '__main__':
    unittest.main()
