"""0.48.0 route planner (routes.py with lanes.Lanes.choose): learned scores, the usual machine and its margin, the one-task route,
the fallback ladder for saved logins, home first, and the seed from sessions already on record. The live gate's three cases are
here too: Outlook goes to the machine history favors (with the reason), a one-task route is honored once, and a saved login is
never opened on a machine with no history for it."""
import json
import time
import unittest
from pathlib import Path

from test_lanes import Base, FakePC
import routes as R


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Planner(Base):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.b.routes = R.Routes(self.b, now=self.clock)
        self.b.lanes.routes = self.b.routes
        self.L, self.r = self.b.lanes, self.b.routes
        self.r._put('route_seeded', 1)            # these tests write their own history

    def machines(self, mac=True, pc=True, mac_sites=(), pc_sites=()):
        root = Path(self.tmp.name) / 'lanes'
        self.mac = FakePC(root, 'mac') if mac else None
        self.pc = FakePC(root, 'home') if pc else None
        for name, sites in (('mac', mac_sites), ('home', pc_sites)):
            if sites:
                self.L._put_ready(name, list(sites))

    def runs(self, domain, machine, worked=0, failed=0, days_ago=1.0, kind='read'):
        for i in range(worked + failed):
            self.r.record(domain, machine, 1 if i < worked else -1, kind, 'test', '%s:%s:%s:%d:%f' % (domain, machine, kind, i, days_ago),
                          ts=self.clock() - days_ago * 86400 - i)

    # ---------- the live gate ----------
    def test_outlook_goes_where_history_favors_with_the_reason(self):
        self.machines(mac_sites=['outlook'], pc_sites=['outlook'])
        self.runs('outlook.office.com', 'home', worked=5)
        self.runs('outlook.office.com', 'mac', worked=1, failed=2)
        lane, machine, why = self.L.choose('https://outlook.office.com', site='outlook')
        self.assertEqual((lane, machine), ('home', 'home'))                  # the PC, although the order says Mac first
        self.assertIn('history favors the PC for outlook.office.com', why)
        self.assertIn('5 of 5 recent runs worked there', why)
        self.assertIn('Mac 1/3', why)

    def test_one_task_route_is_honored_once(self):
        self.machines(mac_sites=['outlook'], pc_sites=['outlook'])
        self.runs('outlook.office.com', 'home', worked=5)
        self.r.set_once('outlook.office.com', 'mac')
        once = self.r.peek_once('outlook.office.com')
        lane, machine, why = self.L.choose('https://outlook.office.com', site='outlook', prefer=once['browser'], owner_once=True)
        self.assertEqual((lane, machine), ('home', 'mac'))
        self.assertIn('/routeonce', why)
        self.r.take_once('outlook.office.com')                               # the broker takes it once the browser opened
        self.assertIsNone(self.r.peek_once('outlook.office.com'))
        self.assertEqual(self.L.choose('https://outlook.office.com', site='outlook')[1], 'home')   # back to the usual machine

    def test_no_sign_in_on_a_machine_with_no_history(self):
        # Outlook has only ever run on the PC; the PC is off. The Mac is signed in but has never run it: not opened there.
        self.machines(pc=False, mac_sites=['outlook'])
        self.runs('outlook.office.com', 'home', worked=4)
        with self.assertRaises(ValueError) as e:
            self.L.choose('https://outlook.office.com', site='outlook')
        self.assertIn('usually runs on their PC', str(e.exception))
        self.assertIn('signed in on their Mac but has never run there', str(e.exception))
        self.assertIn('/routeonce outlook.office.com', str(e.exception))
        # The owner names the Mac for this task: it opens there.
        self.assertEqual(self.L.choose('https://outlook.office.com', site='outlook', prefer='mac', owner_once=True)[:2], ('home', 'mac'))

    # ---------- scores and the usual machine ----------
    def test_one_bad_day_does_not_move_the_usual_machine(self):
        self.machines()
        self.runs('example.org', 'mac', worked=3, days_ago=3)
        self.assertEqual(self.r.usual('example.org'), 'mac')
        self.runs('example.org', 'mac', failed=1, days_ago=0.5)
        self.runs('example.org', 'home', worked=1, days_ago=0.5)
        self.assertEqual(self.r.usual('example.org'), 'mac')                 # the PC leads by less than MARGIN
        self.runs('example.org', 'mac', failed=3, days_ago=0.2)
        self.runs('example.org', 'home', worked=3, days_ago=0.2)
        self.assertEqual(self.r.usual('example.org'), 'home')                # a clear lead moves it

    def test_old_runs_weigh_less(self):
        self.runs('example.org', 'mac', worked=4, days_ago=56)               # four half-lives: worth about 0.25
        self.runs('example.org', 'home', worked=1, days_ago=1)
        sc = self.r.scores('example.org')
        self.assertLess(sc['mac']['score'], sc['home']['score'])
        self.assertEqual(self.r.usual('example.org'), 'home')

    def test_kind_of_action_counts_separately_when_known(self):
        self.runs('shop.example', 'mac', worked=3, kind='read')
        self.runs('shop.example', 'home', worked=2, kind='act')
        self.assertEqual(set(self.r.scores('shop.example', 'act')), {'home'})
        self.assertEqual(set(self.r.scores('shop.example')), {'mac', 'home'})

    # ---------- fallbacks and hard rules ----------
    def test_usual_machine_offline_another_signed_in_machine_with_history_takes_it(self):
        self.machines(mac=False, pc_sites=['hotels'])
        self.runs('hotels.com', 'mac', worked=5)
        self.runs('hotels.com', 'home', worked=1)
        lane, machine, why = self.L.choose('https://www.hotels.com', site='hotels')
        self.assertEqual((lane, machine), ('home', 'home'))
        self.assertIn('usually runs hotels.com but is offline', why)

    def test_public_site_falls_back_to_any_home_machine_then_cloud(self):
        self.machines(mac=False)
        self.runs('weather.gov', 'mac', worked=5)
        self.assertEqual(self.L.choose('https://forecast.weather.gov')[:2], ('home', 'home'))
        self.pc.stop = True
        d = Path(self.tmp.name) / 'lanes' / 'home' / 'hello.json'
        h = json.loads(d.read_text()); h['seen_at'] = 0; d.write_text(json.dumps(h))
        self.assertEqual(self.L.choose('https://forecast.weather.gov')[0], 'cloud')

    def test_home_first_for_unlisted_websites(self):
        self.machines()
        self.assertEqual(self.L.choose('https://www.dominos.com')[0], 'home')
        self.assertEqual(self.L.rule_for('dominos.com')['lane'], 'prefer_home')

    def test_owner_pin_and_hard_rules_still_win(self):
        self.machines(mac_sites=['outlook'], pc_sites=['outlook'])
        self.runs('outlook.office.com', 'home', worked=5)
        self.L.set_rule('outlook.office.com', 'home:mac')
        self.assertEqual(self.L.choose('https://outlook.office.com', site='outlook')[1], 'mac')       # the standing pin beats history
        self.L.set_rule('outlook.office.com', 'cloud')
        self.assertEqual(self.L.choose('https://outlook.office.com', site='outlook')[0], 'cloud')
        self.assertEqual(self.L.choose(None, practice=True)[0], 'cloud')                              # practice stays in the cloud
        with self.assertRaises(ValueError):
            self.L.choose(None, practice=True, prefer='mac', owner_once=True)

    def test_a_named_home_machine_wins_over_a_pin_to_the_other_one_and_only_the_owners_route_reaches_the_cloud(self):
        # 0.48.0 refused browser=pc on a site pinned to the Mac (only /routeonce got past the pin). 0.57.7 (Dec 12, ALDI: the owner
        # said "use the PC" twice and was refused twice): between his own computers, the one named for this browser wins; the pin
        # stays for every other browser, and still keeps the site out of the cloud unless he routes it there himself.
        self.machines(mac_sites=['outlook'], pc_sites=['outlook'])
        self.L.set_rule('outlook.office.com', 'home:mac')
        lane, machine, why = self.L.choose('https://outlook.office.com', site='outlook', prefer='pc')
        self.assertEqual((lane, machine), ('home', 'home')); self.assertIn('usually runs on their Mac', why)
        self.assertEqual(self.L.choose('https://outlook.office.com', site='outlook')[1], 'mac')
        with self.assertRaises(ValueError):
            self.L.choose('https://outlook.office.com', site='outlook', prefer='cloud')
        self.assertEqual(self.L.choose('https://outlook.office.com', site='outlook', prefer='pc', owner_once=True)[1], 'home')
        self.assertEqual(self.L.choose('https://outlook.office.com', site='outlook', prefer='cloud', owner_once=True)[0], 'cloud')

    def test_paused_usual_machine_is_skipped(self):
        self.machines(mac_sites=['outlook'], pc_sites=['outlook'])
        self.runs('outlook.office.com', 'mac', worked=5)
        self.runs('outlook.office.com', 'home', worked=2)
        self.L.set_paused('mac')
        lane, machine, why = self.L.choose('https://outlook.office.com', site='outlook')
        self.assertEqual(machine, 'home'); self.assertIn('set aside', why)

    # ---------- the one-task route ----------
    def test_route_once_expires_and_is_validated(self):
        with self.assertRaises(ValueError):
            self.r.set_once('a.example', 'laptop')
        self.r.set_once('a.example', 'pc')
        self.clock.t += R.ONCE_TTL_S + 1
        self.assertIsNone(self.r.peek_once('a.example'))

    def test_owner_actions(self):
        out = self.b.call('route_once', {'site': 'www.Example.org', 'browser': 'mac'}, True)
        self.assertEqual((out['domain'], out['browser']), ('example.org', 'mac'))
        with self.assertRaises(ValueError):
            self.b.call('route_once', {'site': 'example.org', 'browser': 'mac'}, False)       # the assistant cannot set it
        self.assertTrue(self.b.call('route_once', {'site': 'example.org', 'clear': True}, True)['cleared'])
        self.runs('example.org', 'mac', worked=2)
        self.assertIn('Usual machine: Mac', self.b.call('lane_set', {'site': 'example.org'}, True)['route'])

    # ---------- history from what happens ----------
    def test_sessions_record_their_machine(self):
        self.assertTrue(self.r.record_session({'provider_id': 'home:mac:' + 'a' * 16, 'origin': 'https://www.leaveco.example'}, 1, ref='x1'))
        self.assertFalse(self.r.record_session({'provider_id': 'home:mac:' + 'a' * 16, 'origin': 'https://www.leaveco.example'}, 1, ref='x1'))  # once
        self.assertTrue(self.r.record_session({'provider_id': 'bb-123', 'origin': 'https://www.leaveco.example'}, -1, ref='x2'))
        self.assertFalse(self.r.record_session({'provider_id': 'bb-1', 'origin': 'https://x.example', 'practice': 1}, 1, ref='x3'))
        sc = self.r.scores('leaveco.example')
        self.assertEqual((sc['mac']['worked'], sc['cloud']['failed']), (1, 1))

    def test_seed_from_sessions_and_tasks_on_record(self):
        r2 = R.Routes(self.b, now=self.clock)
        with self.b.db() as db:
            db.execute("DELETE FROM owner_settings WHERE key='route_seeded'")
            now = self.clock()
            for sid, pid, status in (('s1' * 8, 'home:home:' + 's1' * 8, 'closed'), ('s2' * 8, 'home:home:' + 's2' * 8, 'closed'),
                                     ('s3' * 8, 'home:mac:' + 's3' * 8, 'failed'), ('s4' * 8, 'bb-9', 'closed')):
                db.execute('INSERT INTO sessions(id,request_id,provider_id,url,origin,practice,status,created) VALUES(?,?,?,?,?,?,?,?)',
                           (sid, 'req-' + sid, pid, 'https://outlook.office.com/mail', 'https://outlook.office.com', 0, status, now - 86400))
        self.assertGreaterEqual(r2.seed(), 4)
        self.assertEqual(r2.seed(), 0)                                          # once only
        sc = r2.scores('outlook.office.com')
        self.assertEqual((sc['home']['worked'], sc['mac']['failed'], sc['cloud']['worked']), (2, 1, 1))

    def test_explain_names_every_machine(self):
        self.runs('x.example', 'mac', worked=2, failed=1)
        self.runs('x.example', 'cloud', worked=1)
        text = self.r.explain('x.example', 'mac', self.L.noun)
        self.assertIn('2 of 3 recent runs worked there', text); self.assertIn('cloud 1/1', text)


if __name__ == '__main__':
    unittest.main()
