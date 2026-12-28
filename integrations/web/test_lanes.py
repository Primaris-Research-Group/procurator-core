"""Phase 5 (0.19.0): lane choice, job withdrawal and loss semantics, provider routing (without a real PC)."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from broker import Broker, digest
from test_broker import Provider, control
REQ = lambda b, tid, rc: b.call('task_requirements', {'id': tid, 'runtime_context': rc, 'requirements': ['what the task asks for']})   # 0.54.0: research tasks write their requirements first

class FakePC:
    """Answers jobs like browser-worker would, from a fake page."""
    def __init__(self, root, name='home', answer=True):
        self.root, self.name, self.answer, self.stop, self.seen = Path(root) / name, name, answer, False, []
        self.snap = {'url': 'https://www.leaveco.example/absence', 'title': 'Leaveco', 'text': 'Absence', 'controls': [control('e0', 'text', 'Hours') | {'form_action': ''}], 'page_errors': []}
        for d in ('jobs', 'claims', 'results'): (self.root / d).mkdir(parents=True, exist_ok=True)
        self.hello()
    def hello(self, sessions=(), profiles=()):
        tmp = self.root / 'hello.tmp'
        tmp.write_text(json.dumps({'name': self.name, 'label': 'Ryzen PC', 'seen_at': int(time.time() * 1000), 'chrome': 'Google Chrome 142',
            'headed': True, 'sessions': list(sessions), 'profiles': [{'name': p, 'ready': True} for p in profiles]}))
        os.replace(tmp, self.root / 'hello.json')
    def run(self):
        while not self.stop:
            for f in sorted((self.root / 'jobs').glob('*.json')):
                jid = f.stem
                try:
                    fd = os.open(self.root / 'claims' / (jid + '.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL); os.close(fd)
                except FileExistsError:
                    continue
                job = json.loads(f.read_text()); self.seen.append(job)
                if not self.answer: continue
                if job['op'] == 'driver':
                    op = job['input']['operation']
                    out = {'ok': True, 'snapshot': self.snap} if op != 'act' else {'ok': True, 'snapshot': self.snap, 'progress': {'changed': True}, 'fills': []}
                    stdout = json.dumps({'event': 'protocol', 'version': 2}) + '\n' + (json.dumps({'event': 'action_dispatched', 'steps': len(job['input'].get('steps', []))}) + '\n' if op == 'act' else '') + json.dumps(out)
                else:
                    stdout = json.dumps({'ok': True})
                # Written the way the real relay writes it (temp file, then rename), so the broker never sees half a file.
                tmp = self.root / 'results' / (jid + '.tmp'); tmp.write_text(json.dumps({'id': jid, 'stdout': stdout}))
                os.replace(tmp, self.root / 'results' / (jid + '.json'))
            time.sleep(0.05)

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.provider = Provider()
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', self.provider)
        self.b.lanes.poll = 0.02
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); dns.start(); self.addCleanup(dns.stop)
        self.pc = None
    def start_pc(self, **kw):
        self.pc = FakePC(Path(self.tmp.name) / 'lanes', **kw)
        t = threading.Thread(target=self.pc.run, daemon=True); t.start()
        self.addCleanup(setattr, self.pc, 'stop', True)
    def tearDown(self): self.tmp.cleanup()

class ChoiceTests(Base):
    def test_defaults_rules_and_offline_fallback(self):
        L = self.b.lanes
        self.assertEqual(L.choose('https://www.leaveco.example')[0], 'cloud')                  # no PC registered: cloud
        self.start_pc()
        self.assertEqual(L.choose('https://www.leaveco.example')[:2], ('home', 'home'))
        self.assertEqual(L.choose('https://www.dominos.com')[0], 'home')                # 0.48.0: home first for every website
        self.assertEqual(L.choose('https://www.georgiapower.com')[0], 'home')
        self.assertEqual(L.choose(None, practice=True)[0], 'cloud')
        L.set_rule('dominos.com', 'home'); self.assertEqual(L.choose('https://www.dominos.com')[0], 'home')
        L.set_rule('leaveco.example', 'cloud'); self.assertEqual(L.choose('https://www.leaveco.example')[0], 'cloud')
        self.assertTrue(L.owner_cloud('https://www.leaveco.example')); self.assertTrue(L.owner_cloud('https://en.leaveco.example/x'))   # 0.32.4
        self.assertFalse(L.owner_cloud('https://www.dominos.com')); self.assertFalse(L.owner_cloud(None))
        # A saved login runs at home only once its profile was signed in at the PC.
        L.set_rule('leaveco.example', 'default')
        self.assertEqual(L.choose('https://www.leaveco.example', site='leaveco')[0], 'cloud')
        self.pc.hello(profiles=['leaveco']); self.assertEqual(L.choose('https://www.leaveco.example', site='leaveco')[0], 'home')
        L.set_rule('cvs.com', 'home')
        old = int(time.time() * 1000) - 10 * 60 * 1000
        h = json.loads((self.pc.root / 'hello.json').read_text()); h['seen_at'] = old; (self.pc.root / 'hello.json').write_text(json.dumps(h))
        (self.pc.root / 'alive.json').write_text(json.dumps({'at': old}))
        self.assertEqual(L.choose('https://www.leaveco.example')[0], 'cloud')                  # PC offline: default falls back
        with self.assertRaisesRegex(ValueError, 'home browser only'): L.choose('https://www.cvs.com')
        with self.assertRaises(ValueError): L.set_rule('x.com', 'anywhere')

class JobTests(Base):
    def session(self):
        sid = 'a' * 16
        with self.b.db() as db:
            db.execute('INSERT INTO sessions(id,request_id,provider_id,url,origin,practice,status,created,timeout_seconds) VALUES(?,?,?,?,?,?,?,?,?)',
                       (sid, 'lane-test-001', 'home:home:' + sid, 'https://www.leaveco.example/', 'https://www.leaveco.example', 0, 'open', time.time(), 2700))
        return self.b.session(sid)
    def test_a_job_the_pc_never_took_is_withdrawn_and_counts_as_not_done(self):
        os.makedirs(Path(self.tmp.name) / 'lanes' / 'home', exist_ok=True)
        s = self.session()
        with patch.object(self.b.lanes, 'submit', wraps=lambda m, op, payload, timeout=70, grace=20: type(self.b.lanes).submit(self.b.lanes, m, op, payload, timeout=0.2, grace=0.2)):
            out = self.b.lanes.run(s, 'act', expected='x', steps=[{'kind': 'click', 'control': {}}])
        self.assertEqual(out['kind'], 'not_dispatched')
        claims = list((Path(self.tmp.name) / 'lanes' / 'home' / 'claims').glob('*.json'))
        self.assertEqual(json.loads(claims[0].read_text())['by'], 'broker-withdrawn')
        self.assertEqual(list((Path(self.tmp.name) / 'lanes' / 'home' / 'jobs').glob('*.json')), [])
    def test_a_claimed_job_without_an_answer_is_unconfirmed(self):
        self.start_pc(answer=False)
        s = self.session()
        with patch.object(self.b.lanes, 'submit', wraps=lambda m, op, payload, timeout=70, grace=20: type(self.b.lanes).submit(self.b.lanes, m, op, payload, timeout=0.3, grace=0.2)):
            out = self.b.lanes.run(s, 'act', expected='x', steps=[{'kind': 'click', 'control': {}}])
        self.assertEqual(out['kind'], 'unconfirmed')
    def test_driver_ops_go_to_the_pc_and_uploads_travel_with_the_job(self):
        self.start_pc()
        s = self.session()
        snap = self.b.call('snapshot', {'id': s['id']})['snapshot']
        self.assertEqual(snap['title'], 'Leaveco'); self.assertEqual(self.provider.acts, 0)
        f = Path(self.tmp.name) / 'upload.bin'; f.write_bytes(b'%PDF')
        self.b.lanes.run(s, 'act', expected=digest(self.pc.snap), steps=[{'kind': 'upload', 'file_path': str(f), 'file': {'name': 'n.pdf'}}])
        job = self.pc.seen[-1]
        self.assertEqual(job['input']['steps'][0]['file_b64'], 'JVBERg=='); self.assertNotIn('connectUrl', job['input'])
    def test_routing_inspect_watch_and_takeover_on_a_home_browser(self):
        self.start_pc(); s = self.session()
        self.pc.hello(sessions=[s['id']])
        self.assertEqual(self.b.provider.inspect(s['provider_id'])['status'], 'RUNNING')
        self.pc.hello(sessions=[])
        self.assertEqual(self.b.provider.inspect(s['provider_id'])['status'], 'COMPLETED')
        with self.assertRaisesRegex(ValueError, 'PC at home'): self.b.watch_link(s['id'])
        with self.assertRaisesRegex(ValueError, 'PC at home'): self.b.call('takeover', {'id': s['id']}, True)
        self.assertEqual(self.b.public_session(s)['lane'], 'home'); self.assertIsNone(self.b.public_session(s)['session_url'])
        self.pc.hello(sessions=[s['id']])
        self.b.call('close', {'id': s['id']})
        self.assertEqual(self.pc.seen[-1]['op'], 'close')
    def test_open_on_the_home_lane(self):
        self.start_pc()
        out = self.b.call('open', {'request_id': 'lane-open-0001', 'url': 'https://www.leaveco.example/'})
        self.assertEqual(out['lane'], 'home'); self.assertIn('Ryzen PC', out['lane_reason'])
        self.assertEqual(self.pc.seen[0]['op'], 'start'); self.assertEqual(self.pc.seen[0]['profile'], 'procurator')   # 0.20.3: the shared profile
        self.assertEqual(self.provider.created, 0)
        st = self.b.call('lane_status', {})
        self.assertEqual(st['machines'][0]['label'], 'Ryzen PC'); self.assertTrue(st['machines'][0]['online'])
    def test_a_new_home_browser_is_not_closed_before_the_pc_reports_it(self):
        # Nov 6 deploy battery: a status check right after opening (before the PC's next heartbeat) closed the session.
        self.start_pc()
        out = self.b.call('open', {'request_id': 'lane-open-0002', 'url': 'https://www.leaveco.example/'})
        self.pc.hello(sessions=[])                                  # a heartbeat written before the start was recorded
        h = json.loads((self.pc.root / 'hello.json').read_text()); h['seen_at'] = int(time.time() * 1000) - 5000
        (self.pc.root / 'hello.json').write_text(json.dumps(h))
        self.b.call('status', {})
        self.assertEqual(self.b.session(out['id'])['status'], 'open')
        self.pc.hello(sessions=[])                                  # a later heartbeat without it: really gone
        self.b.call('status', {})
        self.assertEqual(self.b.session(out['id'])['status'], 'closed')
    def fast(self):
        return patch.object(self.b.lanes, 'submit', wraps=lambda m, op, payload, timeout=70, grace=20: type(self.b.lanes).submit(self.b.lanes, m, op, payload, timeout=0.3, grace=0.2))
    def test_a_start_the_pc_never_took_fails_cleanly_and_blocks_nothing(self):
        # Nov 6 QA: a withdrawn start left a creation_uncertain row that blocked every browser.
        self.pc = FakePC(Path(self.tmp.name) / 'lanes')                 # online heartbeat, but no worker taking jobs
        with self.fast(), self.assertRaisesRegex(ValueError, 'did not pick up the request'):
            self.b.call('open', {'request_id': 'lane-open-0003', 'url': 'https://www.leaveco.example/'})
        with self.b.db() as db:
            self.assertEqual(db.execute("SELECT status FROM sessions WHERE request_id='lane-open-0003'").fetchone()['status'], 'failed')
        self.b.lanes.set_rule('leaveco.example', 'cloud')
        self.assertEqual(self.b.call('open', {'request_id': 'lane-open-0004', 'url': 'https://www.leaveco.example/'})['lane'], 'cloud')
    def test_a_start_the_pc_took_but_never_answered_is_reconciled_from_its_heartbeat(self):
        self.start_pc(answer=False)
        with self.fast(), self.assertRaisesRegex(ValueError, 'unconfirmed'):
            self.b.call('open', {'request_id': 'lane-open-0005', 'url': 'https://www.leaveco.example/'})
        with self.b.db() as db:
            row = dict(db.execute("SELECT * FROM sessions WHERE request_id='lane-open-0005'").fetchone())
        self.assertEqual(row['status'], 'creation_uncertain'); self.assertTrue(row['provider_id'].startswith('home:home:'))
        time.sleep(0.01); self.pc.hello(sessions=[row['id']])            # the PC reports the browser is running
        self.b.call('status', {}); self.assertEqual(self.b.session(row['id'])['status'], 'open')
        time.sleep(0.01); self.pc.hello(sessions=[])                     # later heartbeat without it: gone
        self.b.call('status', {}); self.assertEqual(self.b.session(row['id'])['status'], 'closed')
    def test_a_pc_offline_for_half_an_hour_frees_the_browser_slot(self):
        self.start_pc(); s = self.session()
        h = json.loads((self.pc.root / 'hello.json').read_text()); h['seen_at'] = int(time.time() * 1000) - 31 * 60 * 1000
        self.pc.stop = True; (self.pc.root / 'hello.json').write_text(json.dumps(h))
        self.b.call('status', {}); self.assertEqual(self.b.session(s['id'])['status'], 'closed')
    def test_a_rule_for_a_domain_covers_its_subdomains_and_the_route_predicts_the_lane(self):
        # Nov 6 compat run: "/weblane wikipedia.org home" did not apply to en.wikipedia.org, and route events always said cloud.
        self.start_pc(); L = self.b.lanes
        L.set_rule('wikipedia.org', 'home')
        self.assertEqual(L.choose('https://en.wikipedia.org')[0], 'home')
        self.assertEqual(L.rule_for('en.wikipedia.org')['rule'], 'wikipedia.org')
        L.set_rule('en.wikipedia.org', 'cloud')                       # the most specific rule wins
        self.assertEqual(L.choose('https://en.wikipedia.org')[0], 'cloud')
        self.assertEqual(L.choose('https://de.wikipedia.org')[0], 'home')
        r = self.b.router.route('www.irs.gov', 'find form W-4')
        self.assertEqual(r['route'], 'browse:home'); self.assertIn('predicted', r['reason']); self.assertTrue(r['available']['home_lane'])
        self.assertEqual(self.b.router.route('wikipedia.org', 'population')['route'], 'browse:home')


class TwoMachineTests(Base):
    """0.35.0 (Mac browser node plan 2026-11-15): the PC (machine "home", owner word "pc") and the Mac ("mac") side by side."""
    def start_both(self):
        self.start_pc()
        self.mac = FakePC(Path(self.tmp.name) / 'lanes', name='mac')
        h = json.loads((self.mac.root / 'hello.json').read_text()); h['label'] = 'MacBook Pro'; (self.mac.root / 'hello.json').write_text(json.dumps(h))
        t = threading.Thread(target=self.mac.run, daemon=True); t.start(); self.addCleanup(setattr, self.mac, 'stop', True)
        return self.b.lanes
    def offline(self, pc):
        old = int(time.time() * 1000) - 10 * 60 * 1000
        h = json.loads((pc.root / 'hello.json').read_text()); h['seen_at'] = old; (pc.root / 'hello.json').write_text(json.dumps(h))
        (pc.root / 'alive.json').write_text(json.dumps({'at': old}))

    def test_sign_ins_are_per_machine_and_a_site_opens_where_it_is_signed_in(self):
        L = self.start_both()
        out = L.mark_ready('hotels', True, 'pc')
        self.assertEqual((out['machine'], out['machine_word']), ('home', 'pc'))
        self.assertEqual(L.shared_ready('home'), {'hotels'}); self.assertEqual(L.shared_ready('mac'), set())
        self.assertEqual(L.choose('https://www.hotels.com', site='hotels', prefer='home')[:2], ('home', 'home'))   # only the PC has it
        self.assertEqual(L.choose('https://www.leaveco.example')[:2], ('home', 'mac'))                                  # default order: Mac first
        self.assertEqual(L.set_machine_order(['pc', 'mac']), ['home', 'mac'])
        self.assertEqual(L.choose('https://www.leaveco.example')[:2], ('home', 'home'))
        with self.assertRaisesRegex(ValueError, 'not signed in on their Mac yet.*machine=mac'):
            L.choose('https://www.hotels.com', site='hotels', prefer='mac')
        self.assertEqual(L.profile_status()['signed_in_by_machine'], {'pc': ['hotels'], 'mac': []})
        self.assertTrue(L.ready_online('hotels', 'https://www.hotels.com'))
        self.offline(self.pc)
        self.assertFalse(L.ready_online('hotels', 'https://www.hotels.com'))                                     # only the Mac is on now
        self.assertEqual(L.choose('https://www.hotels.com', site='hotels')[0], 'cloud')

    def test_pre_035_sign_ins_belong_to_the_pc(self):
        L = self.start_both()
        L._put('home_shared_ready', ['leaveco'])                                    # the list as 0.34 kept it
        self.assertEqual(L.shared_ready('home'), {'leaveco'}); self.assertEqual(L.shared_ready('mac'), set())
        L.mark_ready('cvs', True, 'pc')
        self.assertEqual(L.shared_ready('home'), {'leaveco', 'cvs'})
        self.assertEqual(L.choose('https://www.leaveco.example', site='leaveco')[:2], ('home', 'home'))

    def test_a_pinned_site_never_falls_back(self):
        L = self.start_both()
        self.assertEqual(L.set_rule('leaveco.example', 'mac')['lane'], 'home:mac')
        self.assertEqual(L.set_rule('leaveco.example', 'home:mac')['lane'], 'home:mac')
        self.assertEqual(L.choose('https://www.leaveco.example')[:2], ('home', 'mac'))
        # 0.57.7: the machine the owner names for this browser wins over his standing choice of the other one; the rule stays
        lane, machine, why = L.choose('https://www.leaveco.example', prefer='pc')
        self.assertEqual((lane, machine), ('home', 'home'))
        self.assertIn('the owner asked for their PC for this browser', why); self.assertIn('usually runs on their Mac', why)
        self.assertEqual(L.choose('https://www.leaveco.example')[:2], ('home', 'mac'))
        self.assertEqual(L.choose('https://www.leaveco.example', prefer='mac')[2].count('usually runs'), 0)
        with self.assertRaisesRegex(ValueError, 'their Mac only'):
            L.choose('https://www.leaveco.example', prefer='cloud')
        self.offline(self.mac)
        with self.assertRaisesRegex(ValueError, 'their Mac only.*offline'):
            L.choose('https://www.leaveco.example')                                    # no fallback to the PC or the cloud
        self.assertTrue(L.wants_home('leaveco.example'))
        self.assertEqual(L.set_rule('leaveco.example', 'pc')['lane'], 'home:home')
        import lanes
        self.assertEqual(lanes.lane_text('home:home'), 'home:pc')
        self.assertEqual(L.choose('https://www.leaveco.example')[:2], ('home', 'home'))
        with self.assertRaisesRegex(ValueError, 'mac or pc'):
            L.set_rule('leaveco.example', 'home:laptop2!')

    def test_an_offline_machine_comes_with_its_reason_and_what_to_do(self):
        # 0.37.1 (Nov 15): the assistant told the owner to restart a "Procurator companion app" (there is none) while the Mac was
        # awake on a Wi-Fi network that blocks its link to the server, and checked five times in ten seconds.
        L = self.start_both()
        self.offline(self.mac)
        with self.assertRaises(ValueError) as e:
            L.choose('https://www.leaveco.example', prefer='mac')
        msg = str(e.exception)
        for want in ['Their Mac is offline: it has not reached the server for 10 min', 'asleep or switched off, or it is on a network that blocks its link',
                     'nothing to open or restart on the Mac', 'do not keep checking', 'Telegram message from the system as soon as it is back',
                     'older than 1.2.4', 'offer another machine or the cloud browser']:
            self.assertIn(want, msg)
        self.assertNotIn('wake it', msg)
        # With outage reports from worker 1.2.4 it names the likely reason.
        h = json.loads((self.mac.root / 'hello.json').read_text())
        h['outages'] = [{'start': 1794770000, 'end': 1794770400, 'kind': 'network_blocked', 'attempts': 9},
                        {'start': 1794775000, 'end': 1794775300, 'kind': 'asleep', 'attempts': 0},
                        {'start': 1794780000, 'end': 1794780420, 'kind': 'network_blocked', 'attempts': 7}]
        (self.mac.root / 'hello.json').write_text(json.dumps(h))
        w = L.why_offline(L.machine('mac'))
        self.assertEqual(w['kind'], 'network_blocked'); self.assertIn('2 of the last 3', w['basis'])
        self.assertIn('phone hotspot', w['recovery'])
        status = self.b.call('lane_status', {})
        mac = next(m for m in status['machines'] if m['name'] == 'mac')
        self.assertIn('blocked its link to the server', mac['offline']); self.assertNotIn('offline', next(m for m in status['machines'] if m['name'] == 'home'))
        summary = self.b.home_summary()['machines']
        self.assertEqual(next(m for m in summary if m['machine'] == 'mac')['offline']['offline_min'], 10)
        # A read in a browser on the machine that went offline says the same, not "the page check did not complete".
        self.assertIn('nothing to open or restart', L.no_answer_text({'name': 'mac'}))

    def test_the_owner_hears_when_a_machine_the_assistant_needed_is_back(self):
        L = self.start_both()
        sent = []
        L.watch(sent.append)                                                        # both online: nothing to say
        self.offline(self.mac); L.watch(sent.append)
        L.offline_text('mac')                                                       # the assistant was told the Mac is offline
        # Back, with worker 1.2.4's report of what happened.
        h = json.loads((self.mac.root / 'hello.json').read_text())
        h['seen_at'] = int(time.time() * 1000); h['outages'] = [{'start': int(time.time()) - 600, 'end': int(time.time()), 'kind': 'network_blocked', 'attempts': 9}]
        (self.mac.root / 'hello.json').write_text(json.dumps(h))
        self.assertEqual(L.watch(sent.append), sent)
        self.assertEqual(len(sent), 1)
        self.assertRegex(sent[0], r'^Your Mac is back online after about 10 min: the network it was on blocked its link to the server')
        self.assertIn('Tell the assistant to carry on', sent[0])
        L.watch(sent.append); self.assertEqual(len(sent), 1)                       # once
        # A machine nobody needed (the PC asleep overnight) comes back quietly.
        self.offline(self.pc); L.watch(sent.append)
        h = json.loads((self.pc.root / 'hello.json').read_text()); h['seen_at'] = int(time.time() * 1000); (self.pc.root / 'hello.json').write_text(json.dumps(h))
        L.watch(sent.append); self.assertEqual(len(sent), 1)

    def test_sign_in_windows_and_ready_follow_the_machine(self):
        L = self.start_both()
        out = L.signin('leaveco', 'https://www.leaveco.example/', 'mac')
        self.assertEqual(out['machine'], 'mac'); self.assertTrue(out['several'])
        self.assertTrue(any(j['op'] == 'signin' for j in self.mac.seen)); self.assertFalse(any(j['op'] == 'signin' for j in self.pc.seen))
        self.assertEqual(L.signing_conflict('procurator', 'mac'), 'leaveco'); self.assertIsNone(L.signing_conflict('procurator', 'home'))
        self.assertEqual(L.mark_ready('leaveco')['machine'], 'mac')               # no machine named: the one where the window opened
        self.assertEqual(L.shared_ready('mac'), {'leaveco'})
        self.offline(self.mac)
        with self.assertRaisesRegex(ValueError, 'Their Mac is offline'):
            L.signin('cvs', 'https://www.cvs.com/', 'mac')
        with self.assertRaisesRegex(ValueError, 'mac or pc'):
            L.signin('cvs', 'https://www.cvs.com/', 'laptop!')

    def test_the_owner_commands_and_the_assistant_name_the_machine(self):
        self.start_both()
        out = self.b.call('home_signin', {'site': 'hotels', 'machine': 'pc'}, True)
        self.assertEqual(out['machine'], 'home')
        ready = self.b.call('home_ready', {'site': 'hotels', 'machine': 'pc'}, True)
        self.assertEqual(ready['machine_word'], 'pc')
        req = self.b.call('home_signin_request', {'site': 'leaveco', 'machine': 'mac'})
        self.assertEqual(req['machine'], 'mac'); self.assertIn('browser=mac', req['note'])
        self.assertIn('on your Mac', self.provider.messages[-1]); self.assertIn('/homeready leaveco mac', self.provider.messages[-1])
        self.assertEqual(self.b.call('lane_set', {'order': 'pc mac'}, True), {'order': ['pc', 'mac']})
        status = self.b.call('lane_status', {}, True)
        self.assertEqual(status['order'], ['pc', 'mac']); self.assertEqual(sorted(m['word'] for m in status['machines']), ['mac', 'pc'])
        self.assertEqual(self.b.home_summary()['machines'][0]['machine'] in ('pc', 'mac'), True)

    def test_where_each_browser_ran_is_recorded_for_weblane(self):
        self.start_both()
        out = self.b.call('open', {'request_id': 'two-open-0001', 'url': 'https://www.leaveco.example/'})
        self.assertEqual((out['lane'], out['machine']), ('home', 'mac'))
        self.assertEqual([j['op'] for j in self.mac.seen][:1], ['start'])      # Mac first by default
        info = self.b.call('lane_set', {'site': 'www.leaveco.example'}, True)        # /weblane leaveco.example (no lane): status only
        self.assertEqual(info['lane'], 'prefer_home'); self.assertEqual(info['last']['machine'], 'mac')
        self.assertIn('MacBook Pro', info['last']['reason'])
        with self.assertRaisesRegex(ValueError, 'Mac at home'): self.b.watch_link(out['id'])   # names the Mac, not the PC
        self.b.call('close', {'id': out['id']})
        out = self.b.call('open', {'request_id': 'two-open-0002', 'url': 'https://www.leaveco.example/', 'browser': 'pc'})
        self.assertEqual(self.b.lanes.last_decision('leaveco.example')['machine'], 'pc')
        self.b.call('close', {'id': out['id']})
        with self.assertRaisesRegex(ValueError, 'auto, home, mac, pc or cloud'):
            self.b.call('open', {'request_id': 'two-open-0003', 'url': 'https://www.leaveco.example/', 'browser': 'laptop'})

if __name__ == '__main__':
    unittest.main()


class LeavecoHomeRuleTests(Base):
    """Nov 6 (Leaveco, live): with /weblane leaveco.example home and /homeready leaveco, the bot still went back to a cloud browser it had
    signed in to earlier and sent a cloud sign-in link. The lane rule now comes first."""
    def setUp(self):
        super().setUp()
        self.b.lanes.set_rule('leaveco.example', 'cloud')
        self.cloud = self.b.call('open', {'request_id': 'leaveco-cloud-0001', 'url': 'https://www.leaveco.example/'})['id']
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) VALUES('leaveco','https://www.leaveco.example/','https://www.leaveco.example','ctx-0123456789abcdef0123','owner_connected',?,?,1)", (time.time(), self.cloud))
            db.execute("INSERT INTO site_sessions VALUES(?, 'leaveco')", (self.cloud,))
        self.b.lanes.set_rule('leaveco.example', 'home')
        self.start_pc(); self.pc.hello(profiles=('leaveco',))

    def test_a_signed_in_cloud_browser_is_not_reused_when_the_site_runs_on_the_pc(self):
        out = self.b.call('open', {'request_id': 'leaveco-home-0001', 'url': 'https://www.leaveco.example/', 'site_login': 'leaveco'})
        self.assertEqual(out['lane'], 'home'); self.assertNotIn('reused_signed_in_browser', out)
        self.assertEqual(self.b.session(self.cloud)['status'], 'closed')          # the old cloud browser gave way
        start = next(x for x in self.pc.seen if x['op'] == 'start'); self.assertEqual(start['profile'], 'leaveco')
        self.assertEqual(self.provider.created, 1)                                 # only the earlier cloud one

    def test_the_cloud_login_state_does_not_block_the_pc(self):
        with self.b.db() as db: db.execute("UPDATE site_logins SET status='awaiting_owner_sign_in'")
        self.assertEqual(self.b.call('open', {'request_id': 'leaveco-home-0002', 'url': 'https://www.leaveco.example/', 'site_login': 'leaveco'})['lane'], 'home')

    def test_a_sign_in_request_for_a_pc_site_goes_to_the_pc_not_to_a_cloud_link(self):
        out = self.b.call('site_signin_request', {'site': 'leaveco'})
        self.assertEqual(out['lane'], 'home'); self.assertIn('/homeready leaveco', out['note']); self.assertNotIn('http', json.dumps(out))
        self.assertIn('/homeready leaveco', self.provider.messages[-1]); self.assertNotIn('/assistant/signin/', self.provider.messages[-1])
        self.assertEqual(next(x for x in self.pc.seen if x['op'] == 'signin')['profile'], 'procurator')     # the window opened on the PC (shared profile)
        self.b.lanes.set_rule('leaveco.example', 'cloud')                                 # back on the cloud: the cloud link again
        self.assertNotEqual(self.b.call('site_signin_request', {'site': 'leaveco'}).get('lane'), 'home')


class AddSiteToPcTests(Base):
    """Nov 6: /homesignin NAME URL adds any website to the PC without a cloud sign-in first."""
    def test_a_new_website_becomes_a_pc_login_with_a_home_rule(self):
        self.start_pc()
        out = self.b.call('home_signin', {'site': 'georgiapower', 'url': 'https://www.georgiapower.com/myaccount'}, True)
        self.assertTrue(out['created']); self.assertEqual(out['lane_set'], 'georgiapower.com'); self.assertEqual(out['profile'], 'procurator')
        self.assertEqual(next(x for x in self.pc.seen if x['op'] == 'signin')['url'], 'https://www.georgiapower.com/myaccount')
        self.assertEqual(self.b.lanes.rules()['georgiapower.com'], 'home')
        row = self.b.sites.row('georgiapower'); self.assertEqual((row['status'], row['context_id']), ('home_only', None))
        listed = {x['site']: x for x in self.b.call('site_list', {})['sites']}
        self.assertTrue(listed['georgiapower']['signed_in_browsing']); self.assertEqual(listed['georgiapower']['where'], 'home PC only')
        self.b.call('home_ready', {'site': 'georgiapower'}, True)                       # the owner signed in and sent /homeready
        opened = self.b.call('open', {'request_id': 'gp-home-0001', 'url': 'https://www.georgiapower.com/myaccount', 'site_login': 'georgiapower'})
        self.assertEqual(opened['lane'], 'home'); self.assertEqual(self.provider.created, 0)
        self.assertEqual(self.b.call('site_signin_request', {'site': 'georgiapower'})['lane'], 'home')   # re-sign-in goes to the PC

    def test_a_rule_he_chose_is_kept_and_banks_or_read_only_sites_are_refused(self):
        self.start_pc(); self.b.lanes.set_rule('duke-energy.com', 'either')
        self.assertIsNone(self.b.call('home_signin', {'site': 'duke', 'url': 'https://www.duke-energy.com/'}, True)['lane_set'])
        self.assertEqual(self.b.lanes.rules()['duke-energy.com'], 'either')
        self.b.call('webpolicy_set', {'domain': 'amazon.com', 'mode': 'read_only'}, True)      # his own rule (0.59.14: no built-in one)
        for name, site in (('chase', 'https://www.chase.com/'), ('amazonx', 'https://www.amazon.com/')):
            with self.assertRaisesRegex(ValueError, 'No signed-in browsing'):
                self.b.call('home_signin', {'site': name, 'url': site}, True)
        with self.assertRaisesRegex(ValueError, 'already used'):
            self.b.call('home_signin', {'site': 'duke', 'url': 'https://www.georgiapower.com/'}, True)
        with self.assertRaisesRegex(ValueError, 'Owner only'):
            self.b.call('home_signin', {'site': 'x1', 'url': 'https://www.example.org/'})          # the bot


class AskForThePcTests(Base):
    """Nov 6 (hotels.com dialogue): the owner can ask in chat for their PC; the assistant opens the sign-in window there and then
    uses the PC browser. Rules the owner set with /weblane still win."""
    def test_he_asks_to_log_in_on_his_pc_and_the_assistant_uses_it(self):
        self.start_pc()
        out = self.b.call('home_signin_request', {'site': 'hotels.com'})                  # the assistant's tool, not privileged
        self.assertTrue(out['sent']); self.assertEqual(out['site'], 'hotels'); self.assertIn('browser=home', out['note'])
        self.assertEqual(next(x for x in self.pc.seen if x['op'] == 'signin')['url'], 'https://www.hotels.com/')
        self.assertIn('/homeready hotels', self.provider.messages[-1])
        self.assertNotIn('hotels.com', self.b.lanes.rules())                              # the bot does not set their rules
        self.assertFalse(self.b.call('home_signin_request', {'site': 'hotels'})['sent'])  # no second window within 2 minutes
        with self.assertRaisesRegex(ValueError, 'Owner only'):
            self.b.call('home_ready', {'site': 'hotels'})                                  # only the owner confirms the sign-in
        with self.assertRaisesRegex(ValueError, 'not signed in on their PC yet'):
            self.b.call('open', {'request_id': 'hotels-pc-0001', 'url': 'https://www.hotels.com/', 'site_login': 'hotels'})
        ready = self.b.call('home_ready', {'site': 'hotels'}, True)                      # the owner signed in and sent /homeready
        self.assertTrue(ready['woke_assistant'])                                          # 0.20.3: the assistant is told to carry on
        self.assertEqual(self.b.call('site_signin_events', {})['events'][0] | {'at': 0}, {'site': 'hotels', 'browser': '', 'at': 0, 'kind': 'home_ready'})
        opened = self.b.call('open', {'request_id': 'hotels-pc-0002', 'url': 'https://www.hotels.com/', 'site_login': 'hotels'})
        self.assertEqual(opened['lane'], 'home'); self.assertEqual(self.provider.created, 0)
        self.assertEqual([x['profile'] for x in self.pc.seen if x['op'] == 'start'], ['procurator'])

    def test_any_public_site_can_open_on_the_pc_when_he_asks_but_his_rules_win(self):
        self.start_pc()
        out = self.b.call('open', {'request_id': 'pc-lookup-0001', 'url': 'https://www.dominos.com/', 'browser': 'home'})
        self.assertEqual(out['lane'], 'home'); self.assertIn('the owner asked for their PC', out['lane_reason'])
        self.b.call('close', {'id': out['id']})
        self.b.lanes.set_rule('dominos.com', 'cloud')
        with self.assertRaisesRegex(ValueError, r'/weblane dominos.com home'):
            self.b.call('open', {'request_id': 'pc-lookup-0002', 'url': 'https://www.dominos.com/', 'browser': 'home'})
        self.b.lanes.set_rule('leaveco.example', 'home')
        with self.assertRaisesRegex(ValueError, 'PC only'):
            self.b.call('open', {'request_id': 'pc-lookup-0003', 'url': 'https://www.leaveco.example/', 'browser': 'cloud'})
        with self.assertRaisesRegex(ValueError, 'cloud'):
            self.b.call('open', {'request_id': 'pc-lookup-0004', 'url': 'practice', 'browser': 'home'})
        with self.assertRaisesRegex(ValueError, 'browser must be'):
            self.b.call('open', {'request_id': 'pc-lookup-0005', 'url': 'https://www.dominos.com/', 'browser': 'laptop'})

    def test_offline_pc_and_never_list(self):
        # 0.59.7: with no computer added, the answer says that; "offline" is for one that is added and silent (test_pc_name_0597)
        with self.assertRaisesRegex(ValueError, 'No home computer is added to this server yet.*offer the cloud browser'):
            self.b.call('open', {'request_id': 'pc-offline-0001', 'url': 'https://www.dominos.com/', 'browser': 'home'})
        self.start_pc()
        with self.assertRaisesRegex(ValueError, 'No signed-in browsing'):
            self.b.call('home_signin_request', {'site': 'chase.com'})

    def test_homesignin_accepts_a_website_or_an_address(self):
        n = self.b.home_site_name
        self.assertEqual(n('hotels.com'), ('hotels', None)); self.assertEqual(n('https://www.leaveco.example/'), ('leaveco', None))
        self.assertEqual(n('georgiapower.com'), ('georgiapower', 'https://www.georgiapower.com/'))
        self.assertEqual(n('https://my.duke-energy.com/login'), ('duke-energy', 'https://my.duke-energy.com/login'))
        self.assertEqual(n('cvs'), ('cvs', None))
        with self.assertRaises(ValueError): n('georgia power')


class SharedProfileTests(Base):
    """0.20.3 (Nov 6): "the bot always opens a browser with no history". Every home task now uses one shared Chrome profile,
    so history, cache and sign-ins carry over between tasks and websites; /homeprofile separate restores per-site profiles."""
    def starts(self):
        return [x['profile'] for x in self.pc.seen if x['op'] == 'start']

    def open_close(self, rid, url, **kw):
        out = self.b.call('open', {'request_id': rid, 'url': url, **kw}); self.b.call('close', {'id': out['id']}); return out

    def test_every_site_and_task_uses_the_same_profile(self):
        self.start_pc()
        self.open_close('shared-0001', 'https://www.weather.gov/', browser='home')
        self.open_close('shared-0002', 'https://www.hotels.com/', browser='home')
        self.b.call('home_signin', {'site': 'hotels.com'}, True); self.b.call('home_ready', {'site': 'hotels'}, True)
        self.open_close('shared-0003', 'https://www.hotels.com/', site_login='hotels')
        self.assertEqual(self.starts(), ['procurator'] * 3)
        st = self.b.call('lane_status', {})['home_profile']
        self.assertEqual((st['mode'], st['signed_in_sites']), ('shared', ['hotels']))
        self.assertNotIn('woke_assistant', self.b.call('home_ready', {'site': 'hotels'}, True))   # their own /homesignin: nothing to wake

    def test_a_site_signed_in_before_keeps_its_own_profile_until_he_signs_in_again(self):
        self.start_pc(); self.pc.hello(profiles=('leaveco',)); self.b.lanes.set_rule('leaveco.example', 'home')
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) VALUES('leaveco','https://www.leaveco.example/','https://www.leaveco.example',NULL,'home_only',?,NULL,0)", (time.time(),))
        self.open_close('legacy-0001', 'https://www.leaveco.example/', site_login='leaveco')
        self.b.call('home_signin', {'site': 'leaveco'}, True); self.b.call('home_ready', {'site': 'leaveco'}, True)
        self.open_close('legacy-0002', 'https://www.leaveco.example/', site_login='leaveco')
        self.assertEqual(self.starts(), ['leaveco', 'procurator'])

    def test_no_task_browser_closes_the_sign_in_window_he_is_using(self):
        self.start_pc()
        self.b.call('home_signin_request', {'site': 'hotels.com'})
        with self.assertRaisesRegex(ValueError, 'signing in to hotels'):
            self.b.call('open', {'request_id': 'guard-0001', 'url': 'https://www.weather.gov/', 'browser': 'home'})
        self.assertEqual(self.starts(), [])
        self.b.call('home_ready', {'site': 'hotels'}, True)
        self.open_close('guard-0002', 'https://www.weather.gov/', browser='home')
        self.b.lanes.signing['old'] = (time.time() - 16 * 60, 'procurator')       # a window from 16 minutes ago no longer blocks
        self.open_close('guard-0003', 'https://www.weather.gov/', browser='home')
        self.assertEqual(len(self.starts()), 2)

    def test_separate_mode_and_owner_only(self):
        self.start_pc()
        with self.assertRaisesRegex(ValueError, 'Owner only'):
            self.b.call('home_profile', {'mode': 'separate'})
        with self.assertRaisesRegex(ValueError, 'shared or'):
            self.b.call('home_profile', {'mode': 'incognito'}, True)
        self.assertEqual(self.b.call('home_profile', {'mode': 'separate'}, True)['mode'], 'separate')
        self.open_close('sep-0001', 'https://www.weather.gov/', browser='home')
        self.assertEqual(self.b.call('home_signin', {'site': 'hotels.com'}, True)['profile'], 'hotels')
        self.assertEqual(self.starts(), ['weather.gov'])
        self.assertEqual(self.b.call('home_profile', {}, True)['mode'], 'separate')


class SignedInAtThePcTests(Base):
    """0.20.3 (Nov 6, hotels.com live): hotels had an old cloud saved login and no /weblane rule. The owner signed in at the PC and
    sent /homeready, but the assistant then opened hotels.com in the cloud, sent a cloud sign-in link, and the waiting cloud
    sign-in blocked the PC browser ("the private sign-in is unfinished"). A site signed in at the PC now goes to the PC."""
    def setUp(self):
        super().setUp(); self.start_pc()
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) VALUES('hotels','https://www.hotels.com/','https://www.hotels.com','ctx-0123456789abcdef0123','owner_connected',?,NULL,1)", (time.time(),))
        self.b.call('home_signin_request', {'site': 'hotels.com'})
        self.b.call('home_ready', {'site': 'hotels'}, True)

    def test_the_site_opens_on_the_pc_signed_in_even_without_naming_the_login(self):
        out = self.b.call('open', {'request_id': 'hotels-auto-0001', 'url': 'https://www.hotels.com/'})
        self.assertEqual(out['lane'], 'home'); self.assertEqual(self.provider.created, 0)
        self.assertEqual(self.b.session(out['id'])['site_login'], 'hotels')
        self.b.call('close', {'id': out['id']})
        cloud = self.b.call('open', {'request_id': 'hotels-cloud-0001', 'url': 'https://www.hotels.com/', 'browser': 'cloud'})
        self.assertNotEqual(cloud.get('lane'), 'home')                                  # the owner can still ask for the cloud

    def test_a_sign_in_request_goes_to_the_pc_not_a_cloud_link(self):
        self.b.lanes.signing.clear(); self.b._home_signin_asked = {}
        out = self.b.call('site_signin_request', {'site': 'hotels'})
        self.assertEqual(out['lane'], 'home'); self.assertNotIn('/assistant/signin/', ' '.join(self.provider.messages))
        self.assertEqual(self.b.sites.row('hotels')['status'], 'owner_connected')          # the cloud login was not touched

    def test_a_waiting_cloud_sign_in_no_longer_blocks_the_pc(self):
        self.b.lanes.signing.clear()
        cloud = self.b.call('open', {'request_id': 'hotels-cloud-0002', 'url': 'https://www.hotels.com/', 'browser': 'cloud'})['id']
        with self.b.db() as db:
            db.execute("INSERT INTO site_sessions VALUES(?, 'hotels')", (cloud,))
            db.execute("UPDATE site_logins SET status='awaiting_owner_sign_in',session_id=?,signin_hash='x',signin_expires=? WHERE name='hotels'", (cloud, time.time() + 2000))
        out = self.b.call('open', {'request_id': 'hotels-home-0003', 'url': 'https://www.hotels.com/', 'site_login': 'hotels'})
        self.assertEqual(out['lane'], 'home'); self.assertEqual(self.b.session(cloud)['status'], 'closed')
        row = self.b.sites.row('hotels'); self.assertEqual((row['status'], row['signin_hash']), ('reauthentication_required', None))
        self.assertTrue(self.b.call('snapshot', {'id': out['id']})['snapshot'])            # no "owner is signing in privately"

    def test_homeready_drops_a_waiting_cloud_sign_in(self):
        cloud = self.b.call('open', {'request_id': 'hotels-cloud-0004', 'url': 'https://www.hotels.com/', 'browser': 'cloud'})['id']
        with self.b.db() as db:
            db.execute("INSERT INTO site_sessions VALUES(?, 'hotels')", (cloud,))
            db.execute("UPDATE site_logins SET status='awaiting_owner_sign_in',session_id=?,signin_hash='x',signin_expires=? WHERE name='hotels'", (cloud, time.time() + 2000))
        self.b.call('home_ready', {'site': 'hotels'}, True)
        self.assertEqual(self.b.session(cloud)['status'], 'closed'); self.assertEqual(self.b.sites.row('hotels')['status'], 'reauthentication_required')

    def test_pc_offline_falls_back_to_the_cloud_login(self):
        old = int(time.time() * 1000) - 10 * 60 * 1000
        h = json.loads((self.pc.root / 'hello.json').read_text()); h['seen_at'] = old; (self.pc.root / 'hello.json').write_text(json.dumps(h))
        (self.pc.root / 'alive.json').write_text(json.dumps({'at': old}))
        self.assertIsNone(self.b.sites.home_login_for('https://www.hotels.com'))
        self.assertFalse(self.b.lanes.ready_online('hotels'))
        self.assertEqual(self.b.lanes.choose('https://www.hotels.com', site='hotels')[0], 'cloud')   # the cloud login is used


class CloudLinkThenHomeSignInTests(Base):
    """0.37.2 (Nov 15, Hospitalco): the assistant sent a cloud sign-in link, then opened a sign-in window on the PC; the owner
    signed in there and sent /homeready. The login was then listed as "reauthentication_required" and the assistant told the
    owner three times that the site was still waiting for sign-in."""
    def setUp(self):
        super().setUp(); self.start_pc()
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) VALUES('hospitalco','https://www.hospitalco-benefits.example/','https://www.hospitalco-benefits.example','ctx-0123456789abcdef0123','awaiting_owner_sign_in',0,NULL,0)")
    def listed(self):
        return next(x for x in self.b.call('site_list', {})['sites'] if x['site'] == 'hospitalco')
    def test_after_homeready_the_login_is_listed_as_signed_in_on_the_pc(self):
        self.assertFalse(self.listed()['signed_in_browsing'])
        self.b.call('home_signin_request', {'site': 'hospitalco', 'machine': 'pc'})
        self.b.call('home_ready', {'site': 'hospitalco', 'machine': 'pc'}, True)
        got = self.listed()
        self.assertEqual((got['status'], got['signed_in_browsing'], got['where']), ('signed_in_at_home', True, 'their PC'))
        self.assertIn('web_browser_open site_login=hospitalco browser=pc', got['note']); self.assertIn('do not ask the owner to sign in again', got['note'])
        out = self.b.call('open', {'request_id': 'hospitalco-open-0001', 'url': 'https://www.hospitalco-benefits.example/', 'site_login': 'hospitalco', 'browser': 'pc'})
        self.assertEqual((out['lane'], out['machine']), ('home', 'pc'))
        # The PC goes offline: the listing no longer claims it can be used.
        old = int(time.time() * 1000) - 10 * 60 * 1000
        h = json.loads((self.pc.root / 'hello.json').read_text()); h['seen_at'] = old; (self.pc.root / 'hello.json').write_text(json.dumps(h))
        (self.pc.root / 'alive.json').write_text(json.dumps({'at': old}))
        self.assertNotEqual(self.listed()['status'], 'signed_in_at_home')


class HealthPortalTests(Base):
    """0.38.0 (Nov 16): The owner's Acmelab results and Lakeview MyChart open straight from their emails, only in his own browser,
    read-only, and nothing from them is kept outside the health store."""
    AUTH = ['dmarc.icloud.com; dmarc=pass header.from=email.acmelab.example']
    REF = {'account': 'icloud', 'folder_id': 'inbox', 'uidvalidity': '55', 'uid': '42', 'link': 1}
    def setUp(self):
        super().setUp(); self.start_pc()
        link = dict(control('e1', 'button', 'View results'), tag='a', href='https://patient.acmelab.example/results/1', form_action='')
        msg = dict(control('e2', 'button', 'Message your doctor'), tag='button', form_action='https://patient.acmelab.example/messages')
        self.pc.snap = {'url': 'https://patient.acmelab.example/dashboard?session=TOKEN', 'title': 'Acmelab Patient', 'text': 'Glucose 104 mg/dL',
                        'controls': [control('e0', 'search', 'Search results') | {'form_action': ''}, link, msg], 'page_errors': []}
        self.b.health.set_policy('adult_confirmed', 'yes')
        self.mail = patch('email_open.mail_link', side_effect=lambda args: {'from_address': 'noreply@email.acmelab.example', 'authentication_results': self.AUTH,
            'subject': 'Your results are ready', 'date': 'Fri', 'link': {'n': args['link'], 'url': 'https://patient.acmelab.example/portal?token=SINGLEUSE', 'text': 'View results'}})
        self.mail.start(); self.addCleanup(self.mail.stop)
    def allow(self):
        self.b.health.read_allow({'category': 'records', 'days': 30})
    def open(self, rid='labs-open-0001', **kw):
        return self.b.call('open', {'request_id': rid, 'from_email': self.REF, **kw})
    def test_opens_from_the_email_in_the_home_browser_without_the_token(self):
        self.allow()
        out = self.open()
        self.assertEqual((out['lane'], out['health_portal'], out['health_portal_session']), ('home', 'Acmelab', True))
        self.assertEqual(out['url'], 'https://patient.acmelab.example/portal')
        self.assertEqual(out['opened_from_email']['sender'], 'noreply@email.acmelab.example'); self.assertIn('DMARC pass', out['opened_from_email']['sender_check'])
        self.assertNotIn('SINGLEUSE', json.dumps(out)); self.assertIn('HEALTH PORTAL. Work in ONE read-only task', out['health_session_rules'])
        self.assertIn('portal?token=SINGLEUSE', json.dumps(self.pc.seen))   # the browser itself gets the real link
        snap = self.b.call('snapshot', {'id': out['id']})
        self.assertTrue(snap['health_portal_session'])
    def test_needs_the_records_permission_and_adult_confirmation(self):
        with self.assertRaisesRegex(ValueError, 'has not allowed reading their health records'):self.open()
        self.allow(); self.b.health.set_policy('adult_confirmed', 'no')
        with self.assertRaisesRegex(ValueError, '/healthadult'):self.open('labs-open-0002')
    def test_never_in_the_cloud_and_not_when_the_home_browsers_are_offline(self):
        self.allow()
        with self.assertRaisesRegex(ValueError, 'only in your own Mac or PC'):self.open(browser='cloud')
        with self.assertRaisesRegex(ValueError, 'only in your own Mac or PC'):self.b.call('open', {'request_id': 'labs-open-0003', 'url': 'https://mychart.lakeview.example/', 'browser': 'cloud'})
        old = int(time.time() * 1000) - 10 * 60 * 1000
        h = json.loads((self.pc.root / 'hello.json').read_text()); h['seen_at'] = old; (self.pc.root / 'hello.json').write_text(json.dumps(h))
        (self.pc.root / 'alive.json').write_text(json.dumps({'at': old}))
        with self.assertRaisesRegex(ValueError, 'only in your own Mac or PC'):self.open('labs-open-0004')
    def test_a_message_to_a_clinician_is_refused_and_a_lone_click_asks_for_a_read_only_task(self):
        self.allow(); sid = self.open()['id']
        with self.assertRaisesRegex(ValueError, 'refused_read_only'):   # 0.38.0: never a message, booking, bill or consent
            self.b.call('prepare', {'id': sid, 'request_id': 'labs-step-e2', 'steps': [{'kind': 'click', 'ref': 'e2'}]})
        with self.assertRaisesRegex(ValueError, 'Start ONE read-only task'):   # 0.38.2: no more card-per-click
            self.b.call('prepare', {'id': sid, 'request_id': 'labs-step-e1', 'steps': [{'kind': 'click', 'ref': 'e1'}]})
    def test_tasks_are_read_only_start_at_once_and_teach_nothing(self):
        self.allow(); sid = self.open()['id']
        base = {'session_id': sid, 'title': 'Read my Acmelab results', 'goal': 'Read the latest results'}
        rc = {'agentId': 'main', 'sessionKey': 'agent:main:main', 'sessionId': 's'}
        with self.assertRaisesRegex(ValueError, 'read-only tasks only'):
            self.b.call('task_prepare', {**base, 'request_id': 'labs-task-0001', 'mode': 'autonomous'})
        t = self.b.call('task_prepare', {**base, 'request_id': 'labs-task-0002', 'mode': 'research'})
        out = self.b.call('task_review', {'id': t['id'], 'runtime_context': rc})
        self.assertTrue(out['autostarted']); self.assertTrue(out['health_portal_session'])
    def test_the_sender_must_be_verified_and_the_link_must_stay_on_the_senders_site(self):
        self.allow()
        self.AUTH = ['dmarc.icloud.com; dmarc=fail header.from=email.acmelab.example']
        with self.assertRaisesRegex(ValueError, 'Not opened: iCloud reported dmarc=fail'):self.open()
        self.assertEqual(self.pc.seen, [])


class StuckSignupTests(Base):
    """0.38.1 (Nov 16, Acmelab): a sign-up was started for a site the owner already had an account on. He signed in himself on the
    Mac and sent /homeready, and every open came back "call web_site_signup": the login was stuck in sign-up mode."""
    def setUp(self):
        super().setUp(); self.start_pc(name='mac')
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) "
                       "VALUES('acmelab','https://patient.acmelab.example/','https://patient.acmelab.example','ctx-0123456789abcdef0123','signing_up',0,NULL,1)")
        self.b.health.set_policy('adult_confirmed', 'yes'); self.b.health.read_allow({'category': 'records', 'days': 30})
    def listed(self):
        return next(x for x in self.b.call('site_list', {})['sites'] if x['site'] == 'acmelab')
    def test_homeready_ends_the_signup_and_the_site_opens_on_that_machine(self):
        with self.assertRaisesRegex(ValueError, 'sign-up browser has closed'):   # the bug, before /homeready
            self.b.call('open', {'request_id': 'acmelab-stuck-1', 'url': 'https://patient.acmelab.example/results', 'site_login': 'acmelab'})
        out = self.b.call('home_ready', {'site': 'acmelab', 'machine': 'mac'}, True)
        self.assertTrue(out.get('signup_finished'))
        self.assertEqual(self.b.sites.row('acmelab')['status'], 'home_only')
        got = self.listed(); self.assertTrue(got['signed_in_browsing'])
        s = self.b.call('open', {'request_id': 'acmelab-stuck-2', 'url': 'https://patient.acmelab.example/results', 'site_login': 'acmelab'})
        self.assertEqual((s['lane'], s['health_portal']), ('home', 'Acmelab'))
    def test_a_signup_still_in_progress_is_untouched(self):
        with self.assertRaisesRegex(ValueError, 'sign-up browser has closed'):
            self.b.call('open', {'request_id': 'acmelab-stuck-3', 'url': 'https://patient.acmelab.example/', 'site_login': 'acmelab'})
        self.assertEqual(self.b.sites.row('acmelab')['status'], 'signing_up')
    def test_no_second_account_when_he_is_already_signed_in_at_home(self):
        self.b.call('home_ready', {'site': 'acmelab', 'machine': 'mac'}, True)
        with self.assertRaisesRegex(ValueError, 'already signed in to acmelab on his Mac'):
            self.b.sites.call('site_signup', {'site': 'acmelab', 'url': 'https://patient.acmelab.example/'}, True)


class PausedMachineTests(Base):
    """0.38.1: /homepause pc keeps the PC out of the way while the owner works at the Mac."""
    def setUp(self):
        super().setUp(); self.start_pc(name='home')
    def test_a_paused_machine_is_skipped_but_still_used_when_he_names_it(self):
        self.assertEqual(self.b.lanes.choose('https://www.leaveco.example')[:2], ('home', 'home'))
        out = self.b.call('machine_pause', {'machine': 'pc'}, True)
        self.assertEqual(out['paused'], ['home'])
        self.assertEqual(self.b.lanes.choose('https://www.leaveco.example')[0], 'cloud')          # falls back instead of using the PC
        self.assertEqual(self.b.lanes.choose('https://www.leaveco.example', prefer='pc')[:2], ('home', 'home'))   # named: still used
        self.b.lanes.set_rule('georgiapower.com', 'home')
        with self.assertRaisesRegex(ValueError, 'set aside right now'):
            self.b.lanes.choose('https://www.georgiapower.com', prefer='home')
        self.assertEqual(self.b.call('machine_pause', {'machine': 'pc', 'off': True}, True)['paused'], [])
        self.assertEqual(self.b.lanes.choose('https://www.leaveco.example')[:2], ('home', 'home'))


class HealthReadingWithoutCardsTests(Base):
    """0.38.2 (Nov 16, Acmelab live run): The owner was asked to approve a cookie banner and a "see changes over time" tip, and
    his results were held behind a sign-in link. One read-only task now covers the whole visit."""
    def setUp(self):
        super().setUp(); self.start_pc(name='mac')
        self.pc.snap = {'url': 'https://patient.acmelab.example/results', 'title': 'Acmelab Patient', 'page_errors': [],
                        'text': 'We use cookies. Glucose 104 mg/dL 70 - 99 High', 'controls': [
                            control('e0', 'button', 'Accept all cookies') | {'form_action': ''},
                            control('e1', 'button', 'Close') | {'form_action': ''},
                            dict(control('e2', 'button', 'View results'), tag='a', href='https://patient.acmelab.example/results/1', form_action=''),
                            control('e3', 'button', 'Message your doctor') | {'form_action': 'https://patient.acmelab.example/messages'}]}
        self.b.health.set_policy('adult_confirmed', 'yes'); self.b.health.read_allow({'category': 'records', 'days': 30})
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) "
                       "VALUES('acmelab','https://patient.acmelab.example/','https://patient.acmelab.example',NULL,'home_only',0,NULL,1)")
        self.b.call('home_ready', {'site': 'acmelab', 'machine': 'mac'}, True)
        self.sid = self.b.call('open', {'request_id': 'acmelab-read-0001', 'url': 'https://patient.acmelab.example/results'})['id']
        self.rc = {'agentId': 'main', 'sessionKey': 'agent:main:main', 'sessionId': 's'}
    def task(self):
        t = self.b.call('task_prepare', {'request_id': 'acmelab-task-0001', 'session_id': self.sid, 'mode': 'research',
                                         'title': 'Read my latest Acmelab results', 'goal': 'Read the latest lab results'})
        out = self.b.call('task_review', {'id': t['id'], 'runtime_context': self.rc})
        self.assertTrue(out['autostarted'])     # no /webtask card: the health reading permission is the authority
        return t['id']
    def step(self, rid, ref):
        REQ(self.b, self.tid, self.rc)
        return self.b.call('task_step', {'id': self.tid, 'request_id': rid, 'steps': [{'kind': 'click', 'ref': ref}], 'runtime_context': self.rc})
    def test_routine_page_work_runs_without_an_approval_card(self):
        self.tid = self.task()
        for rid, ref in (('acmelab-step-cookie', 'e0'), ('acmelab-step-close', 'e1'), ('acmelab-step-open', 'e2')):
            out = self.step(rid, ref)
            self.assertEqual(out.get('status'), 'completed', (ref, out))
            self.assertNotIn('review_delivered_to_owner', out)
        with self.assertRaisesRegex(ValueError, 'refused_read_only'):   # a message to a clinician is still his
            self.step('acmelab-step-message', 'e3')
    def test_a_review_card_for_a_health_portal_would_show_no_page_contents(self):
        self.tid = self.task()
        self.step('acmelab-card-step', 'e2')
        with self.b.db() as db:
            plan = json.loads(db.execute("SELECT plan FROM plans WHERE request_id='acmelab-card-step'").fetchone()['plan'])
        text = Broker.preview(plan)
        self.assertIn('Acmelab health portal (its contents are not shown here)', text)
        self.assertNotIn('Glucose', text); self.assertNotIn('cookies', text)
    def test_a_click_outside_a_read_only_task_explains_how_to_stop_asking(self):
        with self.assertRaisesRegex(ValueError, 'Start ONE read-only task'):
            self.b.call('prepare', {'id': self.sid, 'request_id': 'acmelab-lone-click', 'steps': [{'kind': 'click', 'ref': 'e0'}]})
    def test_results_go_to_the_chat_when_he_asked_for_that(self):
        rows = [{'panel': '', 'name': 'Glucose', 'value': '104', 'unit': 'mg/dL', 'range': '70 - 99', 'flag': 'High'}]
        self.b.labs.caller = lambda *a, **k: ({'report': {'collected': '11/12/2026'}, 'results': rows}, 0.01)
        self.b.page_extract.key_reader = lambda: 'anthropic-key'
        self.b.page_extract.page = lambda s, whole=True: ({'text': self.pc.snap['text'], 'url': self.pc.snap['url'], 'title': 'Results'}, False)
        got = self.b.call('health_labs_capture', {'session': self.sid})
        self.assertEqual(got['saved'], 1); self.assertTrue(got['health_portal_session'])
        self.assertIn('private link', got['health_session_rules'])
        out = self.b.call('health_labs_review', {'summary': 'Glucose is above the lab range; everything else is inside it.'})
        self.assertIn('token', out)                                            # default: a private receipt
        self.b.health.set_policy('results_in_chat', 'on')
        out = self.b.call('health_labs_review', {'summary': 'Glucose is above the lab range; everything else is inside it.'})
        self.assertTrue(out['in_chat']); self.assertNotIn('token', out)
        self.assertEqual(out['flagged'][0]['name'], 'Glucose'); self.assertIn('Glucose: 104 mg/dL', out['review'])
        self.assertIn('RESULTS IN CHAT', self.b.call('snapshot', {'id': self.sid})['health_session_rules'])


class SignInWindowTests(Base):
    """0.38.3 (Nov 18, Riverside MyChart): the assistant asked for the sign-in window again while the owner was typing in it. Chrome
    runs one process per profile, so the second request closed the first window and what he had typed."""
    def setUp(self):
        super().setUp(); self.start_pc(name='home')
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) "
                       "VALUES('riverside','https://mychart.riverside.example/','https://mychart.riverside.example',NULL,'home_only',0,NULL,1)")
    def ask(self):
        return self.b.call('home_signin_request', {'site': 'riverside'})
    def test_the_assistant_gets_one_window_and_is_told_to_leave_it_alone(self):
        first = self.ask()
        self.assertEqual(first.get('sent', True), True); opened = len([j for j in self.pc.seen if j.get('op') == 'signin'])
        self.assertEqual(opened, 1)
        for _ in range(3):
            again = self.ask()
            self.assertFalse(again['sent']); self.assertTrue(again['window_open'])
            self.assertIn('Asking again would close it', again['note']); self.assertIn('/homeready riverside', again['note'])
        self.assertEqual(len([j for j in self.pc.seen if j.get('op') == 'signin']), 1)   # still the one window
    def test_the_owner_can_always_open_one_himself(self):
        self.ask()
        self.b.call('home_signin', {'site': 'riverside'}, True)
        self.assertEqual(len([j for j in self.pc.seen if j.get('op') == 'signin']), 2)
    def test_after_homeready_a_later_request_opens_a_window_again(self):
        self.ask()
        self.b.call('home_ready', {'site': 'riverside', 'machine': 'pc'}, True)
        self.assertTrue(self.ask().get('sent', True))
        self.assertEqual(len([j for j in self.pc.seen if j.get('op') == 'signin']), 2)
    def test_no_browser_opens_on_that_machine_while_he_is_signing_in(self):
        self.b.health.set_policy('adult_confirmed', 'yes'); self.b.health.read_allow({'category': 'records', 'days': 30})
        self.ask()
        with self.assertRaisesRegex(ValueError, 'signing in to riverside'):
            self.b.call('open', {'request_id': 'riverside-open-0001', 'url': 'https://mychart.riverside.example/', 'browser': 'pc'})


class ActWaitTests(Base):
    """0.48.0 (Nov 22, Aldi on the PC): a step on a home machine waits long enough for the driver's own limit plus the trip
    back with the trace; reads keep the short wait."""
    def test_steps_wait_longer_than_reads(self):
        self.start_pc()
        seen = []
        real = type(self.b.lanes).submit
        def spy(m, op, payload, timeout=70, grace=20):
            seen.append((payload['input']['operation'] if op == 'driver' else op, timeout, grace))
            return real(self.b.lanes, m, op, payload, timeout=timeout, grace=grace)
        with patch.object(self.b.lanes, 'submit', side_effect=spy):
            s = {'provider_id': 'home:home:' + 'a' * 16, 'practice': 0, 'url': 'https://www.leaveco.example', 'origin': 'https://www.leaveco.example', 'site_login': None}
            self.pc.hello(sessions=['a' * 16])
            self.b.lanes.run(s, 'snapshot')
            self.b.lanes.run(s, 'act', steps=[])
        import lanes as L
        self.assertIn(('snapshot', 70, 20), seen)
        self.assertIn(('act', L.ACT_WAIT_S, L.ACT_GRACE_S), seen)
        self.assertGreaterEqual(L.ACT_WAIT_S, 68 + 50)       # the driver's 68 s plus time for the answer to travel back


class ClaimsBookkeeping(Base):
    """0.50.1: deploy test D09 counted every answered job as lost, because the result file was deleted and the claim was kept."""
    def test_answered_job_leaves_no_claim_lost_job_keeps_it(self):
        self.start_pc(); self.pc.hello()
        L = self.b.lanes
        out, state = L.submit('home', 'driver', {'input': {'operation': 'snapshot'}}, timeout=2, grace=0.2)
        self.assertEqual(state, 'ok')
        base = Path(self.tmp.name) / 'lanes' / 'home'
        self.assertEqual(list((base / 'claims').glob('*.json')), [], 'an answered job leaves no claim')
        self.pc.answer = False
        out, state = L.submit('home', 'driver', {'input': {'operation': 'snapshot'}}, timeout=0.3, grace=0.2)
        self.assertEqual(state, 'lost')
        self.assertEqual(len(list((base / 'claims').glob('*.json'))), 1, 'a claimed job with no answer keeps its claim')

    def test_old_claims_are_cleared_once(self):
        base = Path(self.tmp.name) / 'lanes' / 'home'
        (base / 'claims').mkdir(parents=True, exist_ok=True)
        old, new = base / 'claims' / ('a' * 24 + '.json'), base / 'claims' / ('b' * 24 + '.json')
        old.write_text('{}'); new.write_text('{}')
        os.utime(old, (time.time() - 7200, time.time() - 7200))
        self.b.lanes._dirs('home')
        self.assertFalse(old.exists()); self.assertTrue(new.exists())
        self.assertTrue((base / self.b.lanes.CLAIMS_MARK).exists())
        late = base / 'claims' / ('c' * 24 + '.json'); late.write_text('{}'); os.utime(late, (time.time() - 7200, time.time() - 7200))
        self.b.lanes._dirs('home')
        self.assertTrue(late.exists(), 'cleared once only: a later stale claim is a real lost job')


class VaultFirstTests(Base):
    """0.51.14 (Nov 27, Lakeview MyChart on the Mac): "sign in with my vault login" was answered with "lakeview runs on your PC ... send
    /homesignin", and the Mac would not open the site until the owner signed in there by hand. The owner had signed in to the same website
    by hand at the PC once, and that old manual login was attached to every open. A website with a vault login now opens on the shared home
    profile on any machine, the vault is the only sign-in the assistant can start for it, and a signed-out page points to the vault."""
    URL = 'https://mychart.lakeview.example/MyChart/Authentication/Login'
    start_both, offline = TwoMachineTests.start_both, TwoMachineTests.offline
    def setUp(self):
        super().setUp(); self.start_both()
        with self.b.db() as db:
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) VALUES('lakeview','https://mychart.lakeview.example/','https://mychart.lakeview.example',NULL,'home_only',?,NULL,1)", (time.time(),))
        self.b.call('home_signin_request', {'site': 'lakeview', 'machine': 'pc'}, True)
        self.b.call('home_ready', {'site': 'lakeview', 'machine': 'pc'}, True)
        self.vault = {'site': 'lakeview', 'label': 'Lakeview MyChart', 'machines': ['home', 'mac'], 'login_url': self.URL, 'origins': ['https://mychart.lakeview.example']}
        self.b.vault_login_for = lambda o: self.vault if 'lakeview.example' in str(o) else None
        self.b._home_signin_asked = {}; self.b.lanes.signing.clear()
        self.b.health.set_policy('adult_confirmed', 'yes'); self.b.health.read_allow({'category': 'records', 'days': 30})   # a patient portal, as in life

    def test_before_the_fix_the_manual_login_was_attached(self):
        self.assertEqual(self.b.sites.home_login_for('https://mychart.lakeview.example'), 'lakeview')   # what used to gate the Mac

    def test_the_mac_opens_the_site_for_the_vault_with_no_manual_sign_in(self):
        out = self.b.call('open', {'request_id': 'lakeview-mac-0001', 'url': self.URL, 'browser': 'mac'})
        s = self.b.session(out['id'])
        self.assertEqual(out['lane'], 'home'); self.assertTrue(s['provider_id'].startswith('home:mac:'))
        self.assertFalse(s.get('site_login'), 'no old manual login attached')
        self.assertFalse(any('homesignin' in m for m in self.provider.messages), self.provider.messages)

    def test_without_a_named_machine_it_opens_on_one_that_holds_the_vault_login(self):
        self.vault['machines'] = ['home']
        out = self.b.call('open', {'request_id': 'lakeview-auto-0001', 'url': self.URL})
        self.assertTrue(self.b.session(out['id'])['provider_id'].startswith('home:home:'))
        self.b.call('close', {'id': out['id']})
        self.vault['machines'] = ['mac']
        out = self.b.call('open', {'request_id': 'lakeview-auto-0002', 'url': self.URL})
        self.assertTrue(self.b.session(out['id'])['provider_id'].startswith('home:mac:'))

    def test_a_signed_out_page_points_to_the_vault(self):
        self.mac.snap = {'url': self.URL, 'title': 'MyChart - Login Page', 'text': 'MyChart Username', 'page_errors': [],
                         'controls': [control('e0', 'text', 'MyChart Username') | {'form_action': ''}, control('e1', 'password', 'Password') | {'form_action': ''}]}
        out = self.b.call('open', {'request_id': 'lakeview-mac-0002', 'url': self.URL, 'browser': 'mac'})
        snap = self.b.call('snapshot', {'id': out['id']})['snapshot']
        self.assertEqual(snap.get('site_login_status'), 'signed_out')
        g = snap.get('site_login_guidance') or ''
        self.assertIn('web_vault_signin site=lakeview session_id=' + out['id'], g)
        self.assertIn('do not offer a manual sign-in', g)

    def test_no_manual_sign_in_is_started_or_offered_for_a_vault_website(self):
        with self.assertRaisesRegex(ValueError, 'vault login for this website.*web_vault_signin site=lakeview'):
            self.b.call('site_signin_request', {'site': 'lakeview', 'url': self.URL})
        with self.assertRaisesRegex(ValueError, 'web_vault_signin site=lakeview.*Do not offer a manual sign-in'):
            self.b.call('home_signin_request', {'site': 'lakeview'})
        self.assertFalse(any('homesignin' in m.lower() for m in self.provider.messages), self.provider.messages)

    def test_a_website_without_a_vault_login_suggests_the_vault_first(self):
        self.b.vault_login_for = lambda o: None
        self.offline(self.pc); self.offline(self.mac)
        out = self.b.call('site_signin_request', {'site': 'lakeview', 'url': self.URL})
        text = ' '.join(self.provider.messages)
        self.assertIn('no vault login', text); self.assertLess(text.index('Vault > Add login'), text.index('/homesignin'))


class ConcurrencyTests(Base):
    """0.51.15 (Nov 27, owner: "Can we increase the number of browser sessions at a time"): one browser per machine, and the cloud up to
    WEB_CLOUD_BROWSERS (default 2), instead of one in all. A busy machine never blocks another one."""
    start_both = TwoMachineTests.start_both
    def setUp(self):
        super().setUp(); self.start_both()
    def open(self, rid, browser, url='https://www.example.com/', **kw):
        return self.b.call('open', {'request_id': rid, 'url': url, 'browser': browser, **kw})['id']
    def test_the_mac_the_pc_and_two_cloud_browsers_run_together(self):
        ids = [self.open('both-mac-0001', 'mac'), self.open('both-pc-00001', 'pc'), self.open('both-cld-0001', 'cloud'), self.open('both-cld-0002', 'cloud')]
        self.assertEqual(len(set(ids)), 4)
        self.assertEqual({self.b.session(i)['status'] for i in ids}, {'open'})
        with self.assertRaisesRegex(ValueError, r'The browser on the owner\'s Mac is in use: close or inspect browser ' + ids[0]):
            self.open('both-mac-0002', 'mac')
        with self.assertRaisesRegex(ValueError, 'The cloud browser is in use'):
            self.open('both-cld-0003', 'cloud')
        self.b.call('close', {'id': ids[0]})
        self.assertEqual(self.b.session(self.open('both-mac-0003', 'mac'))['status'], 'open', 'a closed browser frees its machine only')
    def test_a_busy_machine_names_the_free_ones(self):
        self.open('free-mac-0001', 'mac')
        with self.assertRaisesRegex(ValueError, r'Another machine is free \(pc, cloud\).*browser=pc'):
            self.open('free-mac-0002', 'mac')
    @patch.dict('os.environ', {'WEB_CLOUD_BROWSERS': '9'})
    def test_the_cloud_limit_is_capped(self):
        self.assertEqual(self.b.browser_cap('cloud'), 5); self.assertEqual(self.b.browser_cap('mac'), 1); self.assertEqual(self.b.browser_cap('home'), 1)
    def test_a_task_waits_only_for_the_machine_it_needs(self):
        mac = self.open('task-mac-0001', 'mac', _work={'holder': 'T-1', 'title': 'Mac errand'})
        pc = self.open('task-pc-00001', 'pc', _work={'holder': 'T-2', 'title': 'PC errand'})
        self.assertNotEqual(mac, pc)
        with self.assertRaisesRegex(ValueError, r'RESOURCE BUSY: the Mac browser \(browser %s\) is in use by background task T-1.*another machine may be free.*machine "mac"' % mac):
            self.open('task-mac-0002', 'mac', _work={'holder': 'T-3', 'title': 'Second Mac errand'})
        free = lambda m=None: self.b.work.call('work_resource_free', {'resource': 'browser', **({'machine': m} if m else {})}, True)['free']
        self.assertFalse(free('mac')); self.assertFalse(free('pc')); self.assertTrue(free('cloud')); self.assertTrue(free(), 'some machine is free')
        locks = self.b.work.call('work_locks', {}, True)['browsers']
        self.assertEqual({(x['machine'], x['holder']) for x in locks}, {('Mac', 'T-1'), ('PC', 'T-2')})
    def test_a_home_sign_in_window_needs_only_its_own_machine(self):
        self.open('sign-pc-00001', 'pc')
        with self.assertRaisesRegex(ValueError, "running on the owner's PC.*another machine"):
            self.b.call('home_signin', {'site': 'leaveco', 'url': 'https://www.leaveco.example/', 'machine': 'pc'}, True)
        r = self.b.call('home_signin', {'site': 'leaveco', 'url': 'https://www.leaveco.example/', 'machine': 'mac'}, True)
        self.assertEqual(r['machine'], 'mac')
    def test_the_private_cloud_sign_in_never_closes_a_home_browser(self):
        mac = self.open('priv-mac-0001', 'mac')
        cloud = self.open('priv-cld-0001', 'cloud')
        self.b.sites.free_the_browser()
        self.assertEqual(self.b.session(mac)['status'], 'open'); self.assertEqual(self.b.session(cloud)['status'], 'open', 'the cloud still has room')
        self.open('priv-cld-0002', 'cloud')
        self.b.sites.free_the_browser()
        self.assertEqual(self.b.session(cloud)['status'], 'closed', 'the cloud was full: its oldest idle browser gives way')
        self.assertEqual(self.b.session(mac)['status'], 'open')

class ScreenshotTests(Base):
    """0.51.15 (Nov 27): /webshot refused as soon as two browsers were open, and the assistant could not send one when the owner asked in
    words. Pictures go to the owner only; the model never sees them."""
    start_both = TwoMachineTests.start_both
    def setUp(self):
        super().setUp(); self.start_both(); self.sent = []
        self.b.screenshot_to_owner = lambda s, caption, full=False, why=None: self.sent.append((s['id'], caption, full)) or True   # 0.53.2: why
    def open(self, rid, browser, url='https://www.example.com/'):
        return self.b.call('open', {'request_id': rid, 'url': url, 'browser': browser})['id']
    def test_one_machine_by_name_with_a_caption_that_says_where(self):
        mac = self.open('shot-mac-0001', 'mac')
        r = self.b.call('owner_screenshot', {'which': 'mac', 'full': True}, True)
        self.assertEqual(r['sent'], 1); (sid, caption, full), = self.sent
        self.assertEqual(sid, mac); self.assertTrue(full)
        self.assertRegex(caption, r'^Mac · www\.example\.com · \d{1,2}:\d{2} [AP]M · whole page\nbrowser ' + mac + '$')
        with self.assertRaisesRegex(ValueError, 'No browser is open on the PC'):
            self.b.call('owner_screenshot', {'which': 'pc'}, True)
        with self.assertRaisesRegex(ValueError, 'which is mac, pc, cloud or all'):
            self.b.call('owner_screenshot', {'which': 'phone'}, True)
    def test_the_assistant_may_send_one_when_asked_but_not_a_health_portal_and_not_too_often(self):
        mac = self.open('shot-mac-0002', 'mac')
        r = self.b.call('owner_screenshot', {}, False)
        self.assertEqual(r['sent'], 1); self.assertIn('you cannot see it', r['note']); self.assertNotIn('image', str(r).lower())
        for _ in range(5): self.b.call('owner_screenshot', {}, False)
        with self.assertRaisesRegex(ValueError, 'Six screenshots were sent in the last 10 minutes'):
            self.b.call('owner_screenshot', {}, False)
        self.assertEqual(self.b.call('owner_screenshot', {}, True)['sent'], 1, 'the owner is never limited')
        with self.b.db() as db: db.execute("UPDATE sessions SET health='mychart' WHERE id=?", (mac,))
        self.b._shots = []
        with self.assertRaisesRegex(ValueError, "health portal: only the owner's own /webshot"):
            self.b.call('owner_screenshot', {}, False)
        self.assertEqual(self.b.call('owner_screenshot', {}, True)['sent'], 1)
    def test_a_browser_the_vault_is_signing_in_is_skipped(self):
        mac = self.open('shot-mac-0003', 'mac')
        import sqlite3, contextlib
        db = sqlite3.connect(':memory:'); db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE requests(id TEXT, session_id TEXT, state TEXT)'); db.execute("INSERT INTO requests VALUES('r', ?, 'filling')", (mac,))
        self.b.signin_vault = type('V', (), {'db': lambda self: contextlib.nullcontext(db)})()
        with self.assertRaisesRegex(ValueError, 'the vault is signing in there'):
            self.b.call('owner_screenshot', {'which': 'mac'}, True)
