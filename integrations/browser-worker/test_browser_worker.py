"""Home browser lane (web 0.19.0, Phase 5): relay contract, per-machine isolation, never-list, and an end-to-end run
broker -> relay -> worker -> real Chrome on this machine (skipped without a local Chrome and playwright-core)."""
import base64
import importlib.util
import io
import json
import subprocess
import os
import re
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / 'web'))

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

class RelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['PROCURATOR_LANES_DIR'] = self.tmp.name + '/lanes'
        os.environ['PROCURATOR_INBOX_DIR'] = self.tmp.name + '/inbox'
        os.environ['PROCURATOR_BUILD_DIR'] = self.tmp.name + '/build/procurator-build'
        os.makedirs(self.tmp.name + '/inbox'); os.makedirs(self.tmp.name + '/build')
        self.r = load('relay_t', REPO / 'builder' / 'build-relay.py')
    def tearDown(self):
        self.tmp.cleanup()
        for k in ('PROCURATOR_LANES_DIR', 'PROCURATOR_INBOX_DIR', 'PROCURATOR_BUILD_DIR'):
            os.environ.pop(k, None)
    def call(self, name, cmd, data=None):
        return self.r.browser_main(cmd, io.StringIO(json.dumps(data or {})), name)
    def job(self, machine, jid, **extra):
        d = Path(self.tmp.name) / 'lanes' / machine / 'jobs'; d.mkdir(parents=True, exist_ok=True)
        (d / (jid + '.json')).write_text(json.dumps({'id': jid, 'op': 'driver', **extra}))

    # 0.56.1 (fix list F1, Dec 2): vault jobs were "claimed with no answer" on the server while the Mac's worker logged nothing.
    # The relay claimed a job and then wrote it to a connection that had already closed.
    def test_a_job_whose_answer_cannot_be_written_is_not_left_claimed(self):
        jid = 'e' * 24; self.job('home', jid); claims = Path(self.tmp.name) / 'lanes/home/claims'
        out = self.call('home', 'bpull', {'wait': 0})
        self.assertEqual(out['job']['id'], jid); self.assertTrue((claims / (jid + '.json')).exists())

        class Closed:
            def write(self, text): raise BrokenPipeError()
            def flush(self): pass
        self.assertFalse(self.r.answer(out, name='home', out=Closed()))
        self.assertFalse((claims / (jid + '.json')).exists())                               # the claim is taken back
        again = self.call('home', 'bpull', {'wait': 0})
        self.assertEqual(again['job']['id'], jid)                                           # and the next pull hands the job over
        delivered = io.StringIO()
        self.assertTrue(self.r.answer(again, name='home', out=delivered))
        self.assertEqual(json.loads(delivered.getvalue())['job']['id'], jid); self.assertTrue((claims / (jid + '.json')).exists())

    def test_nothing_is_claimed_for_a_caller_that_is_already_gone(self):
        jid = 'f' * 24; self.job('home', jid)
        self.assertIsNone(self.r.bpull('home', {'wait': 0}, gone=lambda: True)['job'])
        self.assertFalse((Path(self.tmp.name) / 'lanes/home/claims' / (jid + '.json')).exists())
        self.assertEqual(self.r.bpull('home', {'wait': 0}, gone=lambda: False)['job']['id'], jid)

    def test_only_its_own_unanswered_claim_is_ever_released(self):
        jid = 'a' * 24; self.job('home', jid); self.call('home', 'bpull', {'wait': 0})
        self.assertFalse(self.r.release_claim('other', jid))                                # another machine cannot release it
        self.assertFalse(self.r.release_claim('home', '../../etc/passwd'))
        self.call('home', 'bresult ' + jid, {'stdout': '{}'})
        self.assertFalse(self.r.release_claim('home', jid))                                 # an answered job stays claimed
        wid = 'b' * 24; self.job('home', wid); claims = Path(self.tmp.name) / 'lanes/home/claims'
        (claims / (wid + '.json')).write_text('{"by":"broker-withdrawn"}')
        self.assertFalse(self.r.release_claim('home', wid)); self.assertTrue((claims / (wid + '.json')).exists())   # nor the broker's withdrawal

    def test_a_closed_pipe_is_seen_and_an_open_one_is_not(self):
        r, w = os.pipe()
        try:
            self.assertFalse(self.r.caller_gone(w))
            os.close(r); r = None
            self.assertTrue(self.r.caller_gone(w))
        finally:
            os.close(w)
            if r is not None: os.close(r)

    def test_hello_pull_result_and_isolation(self):
        self.assertTrue(self.call('home', 'bhello', {'label': 'Ryzen PC', 'profiles': [{'name': 'leaveco', 'ready': True}], 'sessions': ['a' * 16]})['ok'])
        hello = json.loads((Path(self.tmp.name) / 'lanes/home/hello.json').read_text())
        self.assertEqual(hello['profiles'], [{'name': 'leaveco', 'ready': True}])
        jid = 'b' * 24
        self.job('home', jid)
        self.assertIsNone(self.call('other', 'bpull', {'wait': 0})['job'])          # another machine never sees it
        self.assertEqual(self.call('home', 'bpull', {'wait': 0})['job']['id'], jid)
        self.assertIsNone(self.call('home', 'bpull', {'wait': 0})['job'])           # claimed once
        with self.assertRaises(self.r.RelayError): self.call('other', 'bresult ' + jid, {'stdout': 'x'})
        self.assertTrue(self.call('home', 'bresult ' + jid, {'stdout': '{"ok":true}'})['ok'])
        with self.assertRaises(self.r.RelayError): self.call('home', 'bresult ' + jid, {'stdout': 'again'})

    def test_withdrawn_jobs_are_never_pulled_and_files_are_checked(self):
        jid = 'c' * 24; self.job('home', jid)
        claims = Path(self.tmp.name) / 'lanes/home/claims'; claims.mkdir(parents=True, exist_ok=True)
        (claims / (jid + '.json')).write_text('{"by":"broker-withdrawn"}')
        self.assertIsNone(self.call('home', 'bpull', {'wait': 0})['job'])
        jid2 = 'd' * 24; self.job('home', jid2); self.call('home', 'bpull', {'wait': 0})
        inbox = self.tmp.name + '/inbox/'
        for bad in ['/etc/passwd', inbox + '../x.zip', inbox + 'evil.sh', '/tmp/trace-abc-12345678.zip']:
            with self.assertRaises(self.r.RelayError): self.call('home', 'bresult ' + jid2, {'stdout': '', 'files': {bad: 'eA=='}})
        ok = inbox + 'trace-abcdef-12345678.zip'
        self.call('home', 'bresult ' + jid2, {'stdout': '', 'files': {ok: 'UEsDBA=='}})
        self.assertEqual(Path(ok).read_bytes(), b'PK\x03\x04')

    def test_build_and_browser_keys_cannot_use_each_others_commands(self):
        with self.assertRaises(self.r.RelayError): self.r.browser_main('pull', io.StringIO(''), 'home')
        with self.assertRaises(self.r.RelayError): self.r.main('bpull', io.StringIO(''), 'home')

class WorkerUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['PROCURATOR_BROWSER_HOME'] = self.tmp.name
        self.w = load('bw_t', HERE / 'browser_worker.py')
        Path(self.tmp.name, 'config.json').write_text(json.dumps({'relay': ['true'], 'chrome': '/bin/false', 'node': 'node', 'runner': 'x', 'playwright': 'x', 'profiles': {}}))
    def tearDown(self):
        self.tmp.cleanup(); os.environ.pop('PROCURATOR_BROWSER_HOME', None)
    def test_never_list_matches_the_broker_and_is_enforced_locally(self):
        import site_policy
        self.assertEqual(sorted(self.w.NEVER), sorted(site_policy.FINANCE))
        worker = self.w.Worker(self.w.load_config())
        self.assertIn('never', worker.handle({'op': 'start', 'session_id': 'a' * 16, 'profile': 'chase', 'url': 'https://secure.chase.com/'})['error'])
        out = worker.handle({'op': 'driver', 'session_id': 'a' * 16, 'input': {'operation': 'act', 'url': 'https://www.leaveco.example/', 'steps': [{'kind': 'navigate', 'url': 'https://www.wellsfargo.com/'}]}})
        self.assertEqual(json.loads(out['raw'])['kind'], 'refused_never')
        self.assertEqual(json.loads(worker.handle({'op': 'driver', 'session_id': 'a' * 16, 'input': {'operation': 'owner_login'}})['raw'])['kind'], 'unsupported_on_home_browser')
    def test_mirror_profiles_read_their_own_chats_and_nothing_else(self):
        # 1.6.0: mirror_list / mirror_chat only in chatgpt-mirror or claude-mirror, for that service; those profiles run nothing else.
        import subprocess
        worker = self.w.Worker(self.w.load_config())
        alive = type('P', (), {'poll': lambda self: None})()
        seen = []
        real = subprocess.run
        self.w.subprocess.run = lambda args, input=None, **k: seen.append(json.loads(input)) or type('R', (), {'stdout': '{"ok": true}'})()
        try:
            def drive(profile, inp):
                worker.chrome.procs['a' * 16] = {'proc': alive, 'port': 9333, 'profile': profile}
                return json.loads(worker.handle({'op': 'driver', 'session_id': 'a' * 16, 'profile': 'whatever', 'input': inp})['raw'])
            self.assertEqual(drive('procurator', {'operation': 'mirror_list', 'service': 'chatgpt'})['kind'], 'mirror_profile_only')
            self.assertEqual(drive('chatgpt-mirror', {'operation': 'act', 'steps': []})['kind'], 'mirror_profile_read_only')
            self.assertEqual(drive('chatgpt-mirror', {'operation': 'snapshot'})['kind'], 'mirror_profile_read_only')
            self.assertEqual(drive('chatgpt-mirror', {'operation': 'mirror_chat', 'service': 'claude', 'id': 'x'})['kind'], 'mirror_profile_read_only')
            self.assertEqual(seen, [], 'nothing reached the driver')
            self.assertTrue(drive('claude-mirror', {'operation': 'mirror_list', 'service': 'claude', 'mirror': False})['ok'])
            self.assertEqual(seen[-1]['mirror'], True, 'set by the worker from the profile, whatever the request said')
            drive('procurator', {'operation': 'snapshot', 'mirror': True})
            self.assertEqual(seen[-1]['mirror'], False)
        finally:
            self.w.subprocess.run = real
    def test_check_keeps_the_signed_in_profiles_on_the_droplet(self):
        c = self.w.load_config(); c['profiles'] = {'leaveco': {'ready': True}, 'cvs': {}}; self.w.save_config(c)
        sent = []
        self.w.relay = lambda cfg, cmd, data=None: sent.append((cmd, data)) or {'ok': True}
        with unittest.mock.patch('sys.stdout', io.StringIO()):
            self.w.cmd_check()
        self.assertEqual(sent[0][0], 'bhello')
        self.assertEqual(sent[0][1]['profiles'], [{'name': 'cvs', 'ready': False}, {'name': 'leaveco', 'ready': True}])
    def test_a_reused_pid_does_not_stop_a_new_worker(self):
        # Nov 6 QA: the worker vanished; an unrelated process holding the old PID made a new worker think one was running.
        import subprocess
        lock = Path(self.tmp.name, 'worker.pid')
        lock.write_text(str(os.getppid()))                      # some live process that is not a worker
        self.w.single_instance()
        self.assertEqual(lock.read_text(), str(os.getpid()))
        other = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)', 'browser_worker.py', 'run'])
        try:
            lock.write_text(str(other.pid))
            with unittest.mock.patch('sys.stdout', io.StringIO()), self.assertRaises(SystemExit):
                self.w.single_instance()
        finally:
            other.kill()
    def test_droplet_paths_are_mapped_to_this_pc(self):
        inp, back = self.w.localize({'trace_path': '/run/procurator-web/inbox/trace-ab-12345678.zip', 'capture_path': '/etc/x.mhtml',
                                     'steps': [{'kind': 'upload', 'file_b64': 'eA==', 'file': {'name': 'n.pdf'}}]})
        self.assertTrue(inp['trace_path'].startswith(self.tmp.name)); self.assertNotIn('capture_path', inp)
        self.assertEqual(open(inp['steps'][0]['file_path'], 'rb').read(), b'x'); self.assertNotIn('file_b64', inp['steps'][0])
        self.assertEqual(list(back.values()), ['/run/procurator-web/inbox/trace-ab-12345678.zip'])

class KeepHistoryTests(WorkerUnitTests):
    """1.1.0 (Nov 6, "the bot always opens a browser with no history"): the profile keeps session cookies across restarts,
    restored old tabs do not confuse the driver, and Chrome is stopped in order so it saves its cookies."""
    def test_profiles_continue_where_they_left_off(self):
        d = os.path.join(self.tmp.name, 'profiles', 'procurator')
        self.w.keep_session(d)
        prefs = json.loads(Path(d, 'Default', 'Preferences').read_text())
        self.assertEqual(prefs['session']['restore_on_startup'], 1); self.assertEqual(prefs['profile']['exit_type'], 'Normal')
        Path(d, 'Default', 'Preferences').write_text(json.dumps({'session': {'restore_on_startup': 5}, 'profile': {'exit_type': 'Crashed', 'name': 'P'}, 'x': 1}))
        self.w.keep_session(d)
        prefs = json.loads(Path(d, 'Default', 'Preferences').read_text())
        self.assertEqual((prefs['session']['restore_on_startup'], prefs['profile']['exit_type'], prefs['profile']['name'], prefs['x']), (1, 'Normal', 'P', 1))
        Path(d, 'Default', 'Preferences').write_text('not json')
        self.w.keep_session(d)                                    # a damaged file is replaced, not fatal
        self.assertEqual(json.loads(Path(d, 'Default', 'Preferences').read_text())['session']['restore_on_startup'], 1)

    def test_restored_tabs_are_closed_except_the_one_to_use(self):
        tabs = [{'id': 'A1', 'type': 'page', 'url': 'https://www.leaveco.example/claims'}, {'id': 'B2', 'type': 'page', 'url': 'https://www.hotels.com/trips'},
                {'id': 'W3', 'type': 'service_worker', 'url': 'https://www.hotels.com/sw.js'}]
        closed = []
        def fetch(path):
            if path == '/json/list': return json.dumps(tabs).encode()
            closed.append(path); return b'Target is closing'
        self.assertEqual(self.w.tidy_tabs(1, 'https://www.hotels.com/', sleep=lambda s: None, fetch=fetch), 1)
        self.assertEqual(closed, ['/json/close/A1'])                     # the sign-in window keeps the hotels tab
        closed.clear(); self.w.tidy_tabs(1, 'about:blank', sleep=lambda s: None, fetch=fetch)
        self.assertEqual(closed, ['/json/close/B2'])                     # a task browser keeps one page; the driver navigates it
        closed.clear(); tabs[:] = tabs[:1]; self.assertEqual(self.w.tidy_tabs(1, None, sleep=lambda s: None, fetch=fetch), 0)
        self.assertEqual(self.w.tidy_tabs(1, None, sleep=lambda s: None, fetch=lambda p: (_ for _ in ()).throw(OSError('down'))), 0)

    @unittest.skipUnless(os.path.isdir('/proc/self'), 'process groups as on WSL')
    def test_chrome_is_asked_to_quit_before_anything_is_killed(self):
        import signal, subprocess
        script = 'import signal,sys,time\nsignal.signal(signal.SIGTERM, lambda *a: (open(sys.argv[1],"w").write("clean"), sys.exit(0)))\ntime.sleep(30)'
        mark = Path(self.tmp.name, 'mark')
        proc = subprocess.Popen([sys.executable, '-c', script, str(mark)], start_new_session=True)
        time.sleep(0.3)
        chrome = self.w.Chrome(self.w.load_config()); chrome.procs['a' * 16] = {'proc': proc, 'port': 1, 'profile': 'procurator', 'started': 0}
        chrome.stop('a' * 16)
        self.assertEqual(mark.read_text(), 'clean'); self.assertIsNotNone(proc.poll())

class LeftoverChromeTests(WorkerUnitTests):
    """1.1.1 (Nov 6, hotels.com after the 1.1.0 install): Chrome windows left by the previous worker kept the profile, so
    the new browser exited at once. Leftovers on OUR profiles are stopped; other processes are not."""
    def test_leftovers_on_our_profiles_are_stopped_and_nothing_else(self):
        import subprocess
        prof = os.path.join(self.tmp.name, 'profiles')
        sleeper = 'import time; time.sleep(30)'
        ours = subprocess.Popen([sys.executable, '-c', sleeper, '--user-data-dir=' + os.path.join(prof, 'hotels')], start_new_session=True)
        other = subprocess.Popen([sys.executable, '-c', sleeper, '--user-data-dir=' + os.path.join(self.tmp.name, 'elsewhere', 'hotels')], start_new_session=True)
        mine = subprocess.Popen([sys.executable, '-c', sleeper, '--user-data-dir=' + os.path.join(prof, 'leaveco')], start_new_session=True)
        try:
            time.sleep(0.3)
            self.assertEqual(sorted(self.w.our_chromes()), sorted([ours.pid, mine.pid]))
            self.assertEqual(self.w.reap_orphans('hotels'), 1)
            ours.wait(timeout=5); self.assertIsNone(other.poll()); self.assertIsNone(mine.poll())
            self.assertEqual(self.w.reap_orphans(None, tracked=[mine.pid]), 0)          # a browser this worker runs is kept
            self.w.Worker(self.w.load_config())                                         # a new worker clears the rest
            mine.wait(timeout=5); self.assertIsNone(other.poll())
        finally:
            for p in (ours, other, mine):
                p.kill()

class MacTests(WorkerUnitTests):
    """1.2.0 (web 0.35.0, Mac browser node plan 2026-11-15): the worker on macOS (no /proc; LaunchAgent; Keychain-backed
    Chrome). These run on Linux too, with the macOS parts simulated."""
    PS = ['  101 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome --user-data-dir=%(p)s/hotels --remote-debugging-port=9301 about:blank',
          '  102 /Applications/Google Chrome.app/Contents/Frameworks/Helper (Renderer) --type=renderer --user-data-dir=%(p)s/hotels --lang=en',
          '  103 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome --user-data-dir=/Users/x/Library/Application Support/Google/Chrome --flag',
          '  104 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome --user-data-dir=%(p)s/leaveco',
          '  105 -zsh', 'garbage line']
    def table(self):
        return self.w.process_table([l % {'p': os.path.join(self.tmp.name, 'profiles')} for l in self.PS])
    def test_ps_output_is_read_and_only_our_profiles_count(self):
        t = self.table()
        self.assertEqual(sorted(t), [101, 102, 103, 104, 105])
        self.w.process_table = lambda ps_lines=None: t
        self.assertEqual(sorted(self.w.our_chromes()), [101, 102, 104])        # the everyday Chrome (103) is never ours
        self.assertEqual(sorted(self.w.our_chromes('hotels')), [101, 102])
    def test_profile_paths_with_spaces_are_kept_whole(self):
        m = self.w.UDD.search('chrome --user-data-dir=/Users/a b/Procurator/browser/profiles/x --remote-debugging-port=1')
        self.assertEqual(m.group(1), '/Users/a b/Procurator/browser/profiles/x')
    def test_app_bundle(self):
        self.assertEqual(self.w.app_bundle('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'), '/Applications/Google Chrome.app')
        self.assertIsNone(self.w.app_bundle('/usr/bin/google-chrome'))
    def launch(self, mac, cfg_extra=None, opened=None):
        """Chrome.launch with Popen, `open`, the port check and the tab tidy simulated. Returns (Popen args or None, proc)."""
        c = self.w.load_config(); c['chrome'] = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'; c.update(cfg_extra or {})
        chrome, seen = self.w.Chrome(c), {}
        class Fake:
            pid, returncode = 4242, None
            def poll(self): return None
        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def popen(args, **kw):
            seen['popen'] = args; return Fake()
        def run(args, **kw):
            seen['run'] = args; return unittest.mock.Mock(stdout='', returncode=0)
        with unittest.mock.patch.object(self.w, 'MAC', mac), unittest.mock.patch.object(self.w.subprocess, 'Popen', popen), \
             unittest.mock.patch.object(self.w.subprocess, 'run', run), unittest.mock.patch.object(self.w, 'tidy_tabs', lambda *a, **k: 0), \
             unittest.mock.patch.object(self.w.urllib.request, 'urlopen', lambda *a, **k: Resp(b'{}')), \
             unittest.mock.patch.object(self.w, 'reap_orphans', lambda *a, **k: 0), \
             unittest.mock.patch.object(self.w, 'our_chromes', lambda profile=None: opened or []), \
             unittest.mock.patch.object(self.w, 'process_table', lambda ps_lines=None: {}), \
             unittest.mock.patch.object(self.w.time, 'sleep', lambda s: None):
            chrome.launch('a' * 16, 'hotels')
        return seen, chrome.procs['a' * 16]['proc']
    def test_mac_chrome_keeps_the_keychain_and_a_window(self):
        seen, proc = self.launch(True, {'mac_launch': 'binary'})
        args = seen['popen']
        self.assertNotIn('--password-store=basic', args)     # passwords and cookies stay encrypted with Chrome's Keychain key
        self.assertNotIn('--headless=new', args)             # the owner's logged-in session always has a display
        self.assertIn('--disable-backgrounding-occluded-windows', args)   # a covered window keeps loading what a scroll brings in
        self.assertTrue(any(a.startswith('--user-data-dir=') and a.endswith('/profiles/hotels') for a in args))
    def test_linux_chrome_is_unchanged(self):
        with unittest.mock.patch.dict(os.environ, {'DISPLAY': ':0'}):
            seen, proc = self.launch(False)
        self.assertIn('--password-store=basic', seen['popen']); self.assertNotIn('run', seen)
    def test_mac_starts_chrome_in_the_background_and_tracks_its_main_process(self):
        seen, proc = self.launch(True, opened=[777])
        self.assertEqual(seen['run'][:5], ['open', '-g', '-n', '-a', '/Applications/Google Chrome.app'])
        self.assertEqual(seen['run'][5], '--args'); self.assertNotIn('popen', seen)
        self.assertIsInstance(proc, self.w.PidProc); self.assertEqual(proc.pid, 777)
    def test_mac_falls_back_to_the_binary_when_open_does_not_start_chrome(self):
        seen, proc = self.launch(True, opened=[])
        self.assertIn('run', seen); self.assertIn('popen', seen); self.assertEqual(proc.pid, 4242)
    def test_mac_asks_chrome_to_quit_before_any_signal(self):
        # Mac spike Q6 (Nov 15): SIGTERM lost a fresh sign-in on macOS; Chrome must be asked to quit first.
        import signal, subprocess
        script = 'import signal,sys,time\nsignal.signal(signal.SIGTERM, lambda *a: (open(sys.argv[1],"w").write("signal"), sys.exit(0)))\ntime.sleep(30)'
        mark = Path(self.tmp.name, 'mark')
        proc = subprocess.Popen([sys.executable, '-c', script, str(mark)], start_new_session=True)
        time.sleep(0.3)
        asked = []
        def quit_it(cfg, port, timeout=15):
            asked.append(port); proc.kill(); proc.wait(); return True
        chrome = self.w.Chrome(self.w.load_config()); chrome.procs['a' * 16] = {'proc': proc, 'port': 9411, 'profile': 'procurator', 'started': 0}
        with unittest.mock.patch.object(self.w, 'MAC', True), unittest.mock.patch.object(self.w, 'cdp_quit', quit_it), \
             unittest.mock.patch.object(self.w, 'reap_orphans', lambda *a, **k: 0):
            chrome.stop('a' * 16)
        self.assertEqual(asked, [9411]); self.assertFalse(mark.exists())          # quit by request; no signal was needed
    def test_cdp_quit_runs_the_driver_with_the_port(self):
        seen = {}
        def run(args, **kw):
            seen['args'] = args; return unittest.mock.Mock(returncode=0)
        cfg = {'node': '/opt/node', 'playwright': '/x/playwright-core'}
        with unittest.mock.patch.object(self.w.subprocess, 'run', run):
            self.assertTrue(self.w.cdp_quit(cfg, 9333))
        self.assertEqual(seen['args'][:2], ['/opt/node', '-e']); self.assertIn("send('Browser.close')", seen['args'][2])
        self.assertEqual(seen['args'][3:], ['/x/playwright-core', 'http://127.0.0.1:9333'])
    def test_mac_puts_the_owners_front_app_back_after_a_task_chrome_starts(self):
        fronts = []
        with unittest.mock.patch.object(self.w, 'front_pid', lambda: 555), unittest.mock.patch.object(self.w, 'put_front', lambda pid: fronts.append(pid)):
            self.launch(True, {'mac_launch': 'binary'})
        self.assertEqual(fronts, [555])
        fronts.clear()
        with unittest.mock.patch.object(self.w, 'front_pid', lambda: None), unittest.mock.patch.object(self.w, 'put_front', lambda pid: fronts.append(pid)):
            self.launch(False)
        self.assertEqual(fronts, [])                                             # Linux: nothing to put back
    def test_front_app_is_found_with_lsappinfo(self):
        def run(args, **kw):
            out = 'ASN:0x0-0x2b02b:' if args == ['lsappinfo', 'front'] else '"pid"=4321\n'
            return unittest.mock.Mock(stdout=out, returncode=0)
        with unittest.mock.patch.object(self.w, 'MAC', True), unittest.mock.patch.object(self.w.subprocess, 'run', run):
            self.assertEqual(self.w.front_pid(), 4321)
        with unittest.mock.patch.object(self.w, 'MAC', False):
            self.assertIsNone(self.w.front_pid())
    def test_mac_profiles_never_ask_for_touch_id_before_filling_a_password(self):
        prof = os.path.join(self.tmp.name, 'profiles', 'procurator'); os.makedirs(os.path.join(prof, 'Default'))
        Path(prof, 'Default', 'Preferences').write_text(json.dumps({'password_manager': {'biometric_authentication_filling': True}, 'keep': 1}))
        with unittest.mock.patch.object(self.w, 'MAC', True):
            self.w.keep_session(prof)
        prefs = json.loads(Path(prof, 'Default', 'Preferences').read_text())
        self.assertIs(prefs['password_manager']['biometric_authentication_filling'], False)
        self.assertEqual(prefs['keep'], 1); self.assertEqual(prefs['session']['restore_on_startup'], 1)
    def test_mac_reuses_one_ssh_connection_for_the_relay(self):
        cfg = {'relay': ['ssh', '-F', '/dev/null', '-i', '/k', 'root@h']}
        with unittest.mock.patch.object(self.w, 'MAC', True):
            cmd = self.w.relay_command(cfg)
        self.assertEqual(cmd[0], 'ssh'); self.assertEqual(cmd[-1], 'root@h')
        self.assertIn('ControlMaster=auto', cmd); self.assertIn('ControlPersist=600', cmd)
        path = next(x for x in cmd if x.startswith('ControlPath='))[len('ControlPath='):]
        # 1.2.3 (Nov 15): 1.2.1 and 1.2.2 took the Mac offline. Its socket path was 87 characters in the owner's folder, and ssh adds
        # 17 while it creates the socket: 104, one over the macOS limit of 103. The budget now counts ssh's suffix.
        budget = lambda p: len(p) + self.w.SSH_TEMP_SUFFIX
        self.assertLessEqual(budget(path), 100)
        self.assertNotIn('%C', path)                                               # %C alone is 40 characters
        home = '/Users/' + 'x' * 16 + '/Procurator/browser'   # a home folder name as long as the one in that log
        mine = self.w.control_path(cfg['relay'], home)
        self.assertTrue(mine.startswith(home + '/.cm-')); self.assertLessEqual(budget(mine), 100)
        self.assertGreater(budget(home + '/.cm-' + 'c' * 40), 103)                 # what 1.2.1 used: too long, as the Mac's log said
        self.assertEqual(mine, self.w.control_path(cfg['relay'], home))            # stable, so every request finds the connection
        self.assertNotEqual(mine, self.w.control_path(cfg['relay'][:-1] + ['root@other'], home))   # another droplet, another socket
        far = self.w.control_path(cfg['relay'], '/Users/' + 'a-very-long-account-name' * 3 + '/Procurator/browser')
        self.assertTrue(far.startswith('/tmp/procurator-%d/' % os.getuid())); self.assertLessEqual(budget(far), 100)
        self.assertEqual(os.stat(os.path.dirname(far)).st_mode & 0o777, 0o700)     # nobody else can reach the connection
        with unittest.mock.patch.object(self.w.os, 'getuid', lambda: os.stat('/').st_uid + 4242):
            self.assertIsNone(self.w.control_path(cfg['relay'], '/Users/' + 'x' * 90))   # a folder that is not ours is never used
            with unittest.mock.patch.object(self.w, 'MAC', True), unittest.mock.patch.object(self.w, 'BASE', '/Users/' + 'x' * 90):
                self.assertEqual(self.w.relay_command(cfg), cfg['relay'])          # then no shared connection, as before
        __import__('shutil').rmtree('/tmp/procurator-%d' % (os.stat('/').st_uid + 4242), ignore_errors=True)
        with unittest.mock.patch.object(self.w, 'MAC', False):
            self.assertEqual(self.w.relay_command(cfg), cfg['relay'])                 # PC unchanged unless "ssh_mux": true
            self.assertIn('ControlMaster=auto', self.w.relay_command(dict(cfg, ssh_mux=True)))
        self.assertEqual(self.w.relay_command({'relay': ['python3', 'relay.py']}), ['python3', 'relay.py'])   # tests: no ssh
    def test_a_problem_with_the_shared_connection_never_takes_the_machine_offline(self):
        # What happened on the Mac: ssh refused the shared connection and every request failed until someone looked.
        cfg = {'relay': ['ssh', '-i', '/k', 'root@h'], 'ssh_mux': True}
        runs = []
        def run(cmd, **kw):
            runs.append(cmd)
            if 'ControlMaster=auto' in cmd:
                return unittest.mock.Mock(returncode=255, stdout='', stderr='unix_listener: path "/Users/x/.cm-abc.Lab8CouL03qmCAB9" too long for Unix domain socket')
            return unittest.mock.Mock(returncode=0, stdout='{"ok": true}\n', stderr='')
        self.w.MUX_OFF.clear()
        try:
            with unittest.mock.patch.object(self.w.subprocess, 'run', run):
                self.assertTrue(self.w.relay(cfg, 'bhello')['ok'])                    # answered on the second, plain connection
                self.assertEqual(['ControlMaster=auto' in c for c in runs], [True, False])
                self.assertTrue(self.w.relay(cfg, 'bpull')['ok'])
                self.assertEqual(len(runs), 3); self.assertNotIn('ControlMaster=auto', runs[2])   # and it does not try again each time
            self.assertIn('connecting per request instead', Path(self.tmp.name, 'logs', 'worker.log').read_text())
            # An ordinary network failure is not mistaken for this: it is reported, and sharing stays on.
            self.w.MUX_OFF.clear()
            down = lambda cmd, **kw: unittest.mock.Mock(returncode=255, stdout='', stderr='Connection timed out during banner exchange')
            with unittest.mock.patch.object(self.w.subprocess, 'run', down):
                with self.assertRaisesRegex(RuntimeError, 'banner exchange'):
                    self.w.relay(cfg, 'bhello')
            self.assertEqual(self.w.MUX_OFF, [])
        finally:
            self.w.MUX_OFF.clear()
    def test_a_broken_shared_connection_is_repaired_not_abandoned(self):
        # 1.2.5 (Nov 19): one "Broken pipe" at 09:24 turned sharing off until the worker restarted; every request then opened
        # its own SSH connection and the Mac was cut off for 121 minutes that day. Now: close it, remove the socket, share again.
        cfg = {'relay': ['ssh', '-i', '/k', 'root@h'], 'ssh_mux': True}
        runs, state = [], {'broken': 1}
        def run(cmd, **kw):
            runs.append(cmd)
            if '-O' in cmd:
                return unittest.mock.Mock(returncode=0, stdout='', stderr='Exit request sent.')
            if 'ControlMaster=auto' in cmd and state['broken'] > 0:
                state['broken'] -= 1
                return unittest.mock.Mock(returncode=255, stdout='', stderr='mux_client_request_session: read from master failed: Broken pipe')
            return unittest.mock.Mock(returncode=0, stdout='{"ok": true}\n', stderr='')
        clock = [1000.0]
        for name in ('MUX_OFF', 'MUX_REPAIRS'): getattr(self.w, name).clear()
        self.w.MUX_PAUSE[0] = 0.0
        try:
            with unittest.mock.patch.object(self.w.subprocess, 'run', run), unittest.mock.patch.object(self.w.time, 'time', lambda: clock[0]):
                self.assertTrue(self.w.relay(cfg, 'bpull')['ok'])
                kinds = ['exit' if '-O' in c else 'shared' if 'ControlMaster=auto' in c else 'plain' for c in runs]
                self.assertEqual(kinds, ['shared', 'exit', 'shared'])                      # broke, was closed, answered on a FRESH shared one
                self.assertEqual(runs[1][-3:], ['-O', 'exit', 'root@h'])
                self.assertEqual(self.w.MUX_OFF, [])
                del runs[:]; self.assertTrue(self.w.relay(cfg, 'bpull')['ok'])
                self.assertIn('ControlMaster=auto', runs[0]); self.assertEqual(len(runs), 1)   # and the next request still shares
                # It keeps breaking (a network that kills long connections): after 3 repairs in 10 minutes, a 10-minute pause...
                for _ in range(2):
                    state['broken'] = 1; clock[0] += 60; self.assertTrue(self.w.relay(cfg, 'bpull')['ok'])
                self.assertGreater(self.w.MUX_PAUSE[0], clock[0])
                del runs[:]; clock[0] += 60; self.assertTrue(self.w.relay(cfg, 'bpull')['ok'])
                self.assertNotIn('ControlMaster=auto', runs[0])                            # per request while paused
                # ...and then sharing again, without a restart.
                del runs[:]; clock[0] += 600; self.assertTrue(self.w.relay(cfg, 'bpull')['ok'])
                self.assertIn('ControlMaster=auto', runs[0])
            text = Path(self.tmp.name, 'logs', 'worker.log').read_text()
            self.assertIn('opened a fresh one', text); self.assertIn('then sharing again', text)
        finally:
            for name in ('MUX_OFF', 'MUX_REPAIRS'): getattr(self.w, name).clear()
            self.w.MUX_PAUSE[0] = 0.0
    def test_a_hung_shared_connection_is_closed_and_a_dead_socket_is_removed(self):
        cfg = {'relay': ['ssh', '-i', '/k', 'root@h'], 'ssh_mux': True}
        runs = []
        def hang(cmd, **kw):
            runs.append(cmd)
            if '-O' in cmd:
                return unittest.mock.Mock(returncode=0, stdout='', stderr='')
            raise subprocess.TimeoutExpired(cmd, 60)
        for name in ('MUX_OFF', 'MUX_REPAIRS'): getattr(self.w, name).clear()
        self.w.MUX_PAUSE[0] = 0.0
        with unittest.mock.patch.object(self.w.subprocess, 'run', hang):
            with self.assertRaises(subprocess.TimeoutExpired):
                self.w.relay(cfg, 'bpull')
        self.assertTrue(any('-O' in c for c in runs))                                      # the next request does not hang on it too
        # A socket file nobody answers on makes ssh say "disabling multiplexing" and connect per request, silently.
        import socket as so
        path = self.w.control_path(cfg['relay'])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        dead = so.socket(so.AF_UNIX); dead.bind(path); dead.close()
        self.assertTrue(os.path.exists(path))
        quiet = lambda cmd, **kw: unittest.mock.Mock(returncode=0, stdout='' if '-O' in cmd else '{"ok": true}\n',
                                                    stderr='' if '-O' in cmd else 'ControlSocket %s already exists, disabling multiplexing' % path)
        with unittest.mock.patch.object(self.w.subprocess, 'run', quiet):
            self.assertTrue(self.w.relay(cfg, 'bhello')['ok'])
        self.assertFalse(os.path.exists(path))
        open(path, 'w').close()                                                            # an ordinary file at that path is never deleted
        self.w.mux_reset(cfg); self.assertTrue(os.path.exists(path)); os.remove(path)
    def test_the_check_in_names_the_browser_driver_it_carries(self):
        runner = Path(self.tmp.name, 'runner.cjs'); runner.write_text('driver one')
        one = self.w.reported_version({'runner': str(runner)})
        self.assertRegex(one, r'^\d+\.\d+\.\d+\+[0-9a-f]{8}$'); self.assertLessEqual(len(one), 20)
        self.assertEqual(one.split('+')[1], __import__('hashlib').sha256(b'driver one').hexdigest()[:8])
        runner.write_text('driver two')
        self.assertNotEqual(self.w.reported_version({'runner': str(runner)}), one)         # a new driver file shows at the next check-in
        self.assertEqual(self.w.reported_version({'runner': '/nowhere'}), self.w.VERSION)
        self.assertGreaterEqual(one, '1.0.2')                                              # older checks that compare versions as text still hold
    def test_outages_are_classified_from_what_ssh_said(self):
        k = self.w.outage_kind
        self.assertEqual(k('droplet relay did not answer (255): Connection timed out during banner exchange'), 'network_blocked')
        self.assertEqual(k('ssh: connect to host 203.0.113.10 port 22: Network is unreachable'), 'no_network')
        self.assertEqual(k('ssh: Could not resolve hostname droplet: nodename nor servname provided'), 'no_network')
        self.assertEqual(k('root@h: Permission denied (publickey).'), 'server_refused')
        self.assertEqual(k('droplet relay refused: bad profile'), 'server_refused')
        self.assertEqual(k('something odd'), 'other')
    def test_an_outage_is_remembered_and_reported_with_the_next_check_in(self):
        clock = {'wall': 1_794_780_000.0, 'mono': 500.0}
        log = self.w.OutageLog(os.path.join(self.tmp.name, 'outages.json'), now=lambda: clock['wall'], mono=lambda: clock['mono'])
        self.assertIsNone(log.recovered())
        log.failed(RuntimeError('Connection timed out during banner exchange'))
        clock['wall'] += 300; clock['mono'] += 300
        log.failed(RuntimeError('something odd'))                      # an unhelpful error does not hide the useful one
        o = log.recovered()
        self.assertEqual((o['kind'], o['end'] - o['start'], o['attempts']), ('network_blocked', 300, 2))
        # Sleep: the wall clock moves on, the monotonic clock does not.
        clock['wall'] += 3600
        self.assertEqual(log.tick(), 3600)
        self.assertEqual(log.recent()[-1]['kind'], 'asleep')
        self.assertEqual(log.tick(), 0)
        # Kept across a restart, and at most five.
        again = self.w.OutageLog(os.path.join(self.tmp.name, 'outages.json'))
        self.assertEqual([x['kind'] for x in again.recent()], ['network_blocked', 'asleep'])
        for _ in range(7):
            again.failed(RuntimeError('Network is unreachable')); again.recovered()
        self.assertEqual(len(self.w.OutageLog(os.path.join(self.tmp.name, 'outages.json')).recent()), 5)
    def test_the_worker_reports_its_outage_as_soon_as_the_server_answers(self):
        worker = self.w.Worker(self.w.load_config())
        worker.outages = self.w.OutageLog(os.path.join(self.tmp.name, 'outages.json'))
        sent, calls = [], {'n': 0}
        def relay(cfg, command, data=None, timeout=60):
            calls['n'] += 1
            if calls['n'] <= 3:
                raise RuntimeError('droplet relay did not answer (255): Connection timed out during banner exchange')
            sent.append((command, data))
            if command == 'bhello' and (data or {}).get('outages'):
                raise SystemExit                                        # seen it: stop the loop
            if calls['n'] > 12:
                raise SystemExit
            return {'ok': True, 'job': None}
        with unittest.mock.patch.object(self.w, 'relay', relay), unittest.mock.patch.object(worker.chrome, 'alive', lambda: []):
            with self.assertRaises(SystemExit):
                worker.loop(sleep=lambda s: None)
        reported = [d for c, d in sent if c == 'bhello' and d.get('outages')]
        self.assertTrue(reported, sent)
        self.assertEqual((reported[0]['outages'][-1]['kind'], reported[0]['outages'][-1]['attempts']), ('network_blocked', 3))
        self.assertLessEqual(len(sent), 3)                                 # reported right after the server answered, not 30 s later
        self.assertIn('network_blocked for', Path(self.tmp.name, 'logs', 'worker.log').read_text())
    def test_the_loop_backs_off_while_the_droplet_does_not_answer(self):
        waits = []
        worker = self.w.Worker(self.w.load_config())
        def boom(*a, **k): raise RuntimeError('droplet relay did not answer (255): Connection timed out during banner exchange')
        with unittest.mock.patch.object(self.w, 'relay', boom):
            for _ in range(8):
                worker.loop(once=True, sleep=waits.append)
        # once=True returns after each pass, so each pass is a first failure; the back-off itself is checked below.
        self.assertEqual(waits, [10] * 8)
        calls = {'n': 0}
        def flaky(*a, **k):
            calls['n'] += 1
            if calls['n'] > 7: raise SystemExit
            raise RuntimeError('timeout')
        waits.clear()
        with unittest.mock.patch.object(self.w, 'relay', flaky):
            with self.assertRaises(SystemExit):
                worker.loop(sleep=waits.append)
        self.assertEqual(waits, [10, 20, 40, 60, 60, 60, 60])          # 1.2.4: never more than a minute (1.2.1: up to 5 minutes)
    def test_pidproc_follows_a_process_it_did_not_start(self):
        import subprocess
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
        try:
            p = self.w.PidProc(child.pid); self.assertIsNone(p.poll())
            with self.assertRaises(subprocess.TimeoutExpired):
                p.wait(timeout=0.3)
            p.send_signal(__import__('signal').SIGTERM); child.wait(timeout=5)
            self.assertEqual(p.wait(timeout=5), 0)
        finally:
            child.kill()
    def test_mac_vitals_from_sysctl_and_vm_stat(self):
        outs = {'hw.memsize': '25769803776', 'kern.boottime': '{ sec = %d, usec = 0 } Sat Nov 14' % int(time.time() - 3600)}
        vm = ('Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 100.\nPages active: 1000.\n'
              'Pages wired down: 500.\nPages occupied by compressor: 250.\n')
        def run(args, **kw):
            return unittest.mock.Mock(stdout=vm if args == ['vm_stat'] else outs[args[-1]], returncode=0)
        with unittest.mock.patch.object(self.w, 'MAC', True), unittest.mock.patch.object(self.w.subprocess, 'run', run):
            v = self.w.vitals()
        self.assertTrue(v['os'].startswith('macOS')); self.assertEqual(v['mem_total'], 25769803776)
        self.assertEqual(v['mem_used'], 16384 * 1750); self.assertTrue(3500 <= v['uptime'] <= 3700)
        self.assertTrue(self.w.headed() or not self.w.MAC)

CHROME, PW = os.environ.get('PROCURATOR_TEST_CHROME'), os.environ.get('PROCURATOR_PLAYWRIGHT_PATH')

@unittest.skipUnless(CHROME and PW, 'needs a local Chrome and playwright-core (PROCURATOR_TEST_CHROME, PROCURATOR_PLAYWRIGHT_PATH)')
class EndToEndTests(unittest.TestCase):
    """The broker drives a real Chrome through the relay and the worker: open, read, type, an approved submit, close."""
    def setUp(self):
        # Chrome can still be writing its profile when the test ends; that must not turn a passed test into an error.
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); t = self.tmp.name
        os.environ.update(PROCURATOR_LANES_DIR=t + '/state/lanes', PROCURATOR_INBOX_DIR=t + '/inbox', PROCURATOR_BROWSER_HOME=t + '/pc')
        os.makedirs(t + '/inbox'); os.makedirs(t + '/pc'); os.makedirs(t + '/state')
        self.w = load('bw_e2e', HERE / 'browser_worker.py')
        Path(t, 'pc', 'config.json').write_text(json.dumps({'relay': [sys.executable, str(REPO / 'builder' / 'build-relay.py'), '--browser', 'home'],
            'chrome': CHROME, 'node': 'node', 'runner': str(REPO / 'web-plugin' / 'runner.cjs'), 'playwright': PW, 'profiles': {}, 'label': 'Test PC', 'headed': False}))
        self.worker = self.w.Worker(self.w.load_config())
        self.stop = False
        def loop():
            while not self.stop:
                self.worker.loop(once=True)
        self.thread = threading.Thread(target=loop, daemon=True); self.thread.start()
        from broker import Broker
        sys.path.insert(0, str(REPO / 'web'))
        from test_broker import Provider
        self.cloud = Provider()
        self.b = Broker(Path(t, 'state', 'browser.sqlite3'), self.cloud)
        for _ in range(60):
            if self.b.lanes.online_machine(): break
            time.sleep(0.5)
    def tearDown(self):
        self.stop = True
        for k in list(self.worker.chrome.procs): self.worker.chrome.stop(k)
        self.tmp.cleanup()
        for k in ('PROCURATOR_LANES_DIR', 'PROCURATOR_INBOX_DIR', 'PROCURATOR_BROWSER_HOME'): os.environ.pop(k, None)

    def test_practice_form_on_the_home_browser_with_an_approved_submit(self):
        m = self.b.lanes.online_machine(); self.assertIsNotNone(m); self.assertEqual(m['label'], 'Test PC')
        sid = 'f' * 16
        created = self.b.lanes.start('home', sid, 'practice')
        with self.b.db() as db:
            db.execute('INSERT INTO sessions(id,request_id,provider_id,url,origin,practice,status,created,timeout_seconds) VALUES(?,?,?,?,?,?,?,?,?)',
                       (sid, 'home-e2e-0001', created['id'], 'practice', 'practice', 1, 'open', time.time(), 2700))
        s = self.b.session(sid); self.assertEqual(s['lane'], 'home')
        init = self.b.provider.run(s, 'init'); self.assertTrue(init['ok'], init)
        snap = self.b.call('snapshot', {'id': sid})['snapshot']
        self.assertTrue(any(c['label'] == 'Name' for c in snap['controls']))
        # 0.36.0: a read-only scroll goes broker -> relay -> worker -> driver -> Chrome and back, with no plan or approval.
        scrolled = self.b.call('snapshot', {'id': sid, 'scroll': 'all'})['snapshot']
        self.assertEqual(scrolled['scrolled']['mode'], 'all'); self.assertTrue(scrolled['scrolled']['reached_bottom'])
        # 0.37.0: the server tells the home driver which reading features it understands; a text search comes back the same way.
        want = re.search(r"DRIVER_VERSION='([0-9.]+)'", (Path(__file__).resolve().parent.parent / 'web-plugin' / 'runner.cjs').read_text()).group(1)
        self.assertEqual(snap['driver'], want)   # 0.55.1 (Codex pass 1): was pinned to '0.37.0', so it failed wherever Chrome let it run
        found = self.b.call('snapshot', {'id': sid, 'find_text': 'practice FORM', 'scroll': 'all'})['snapshot']['text_find']
        self.assertGreaterEqual(found['total'], 1); self.assertEqual(found['searched'], 'whole_page'); self.assertIn('«', found['matches'][0]['context'])
        self.assertEqual(self.b.call('snapshot', {'id': sid, 'find_text': 'no such words here'})['snapshot']['text_find']['total'], 0)
        # Page extraction reads the real page through the same path; only the reading model is replaced here.
        got = []
        self.b.page_extract.key_reader = lambda: 'test-key'
        self.b.page_extract.caller = lambda key, model, question, title, host, text, part='', timeout=45: (got.append(text), ({'found': True, 'answer': 'A practice form.', 'items': []}, 0.01))[1]
        ex = self.b.call('extract', {'id': sid, 'question': 'What is this page?'})
        self.assertEqual(ex['answer'], 'A practice form.'); self.assertTrue(ex['read']['whole_page']); self.assertIn('Practice appointment form', got[0])
        name = next(c['ref'] for c in snap['controls'] if c['label'] == 'Name')
        submit = next(c['ref'] for c in snap['controls'] if c['label'].startswith('Submit'))
        for rid, steps in [('home-fill-01', [{'kind': 'fill', 'ref': name, 'value': 'The owner'}]), ('home-subm-01', [{'kind': 'click', 'ref': submit}])]:
            p = self.b.call('prepare', {'id': sid, 'request_id': rid, 'steps': steps})
            self.b.call('review', {'id': p['id']}); r = self.b.plan(p['id'])
            self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': r['hash'][:16]}, True)['status'], 'completed')
        self.assertIn('PRACTICE CONFIRMED: The owner', self.b.call('snapshot', {'id': sid})['snapshot']['text'])
        self.assertEqual(self.b.provider.inspect(created['id'])['status'], 'RUNNING')
        self.b.call('close', {'id': sid})
        self.assertEqual(self.b.session(sid)['status'], 'closed')
        self.assertEqual(self.cloud.acts, 0)                       # nothing went to the cloud browser


class InstallerTests(unittest.TestCase):
    def test_installer_carries_the_current_worker_and_driver(self):
        import base64, re
        for installer in ('install-procurator-browser-wsl.sh', 'install-procurator-browser-mac.sh'):
            text = (HERE / 'dist' / installer).read_text()
            for marker, path in (('WORKER_B64', HERE / 'browser_worker.py'), ('RUNNER_B64', REPO / 'web-plugin' / 'runner.cjs')):
                blob = re.search(r"<<'%s'\n(.*?)\n%s\n" % (marker, marker), text, re.S).group(1)
                self.assertEqual(base64.b64decode(blob.replace('\n', '')), path.read_bytes(), installer + ' is stale: run python3 integrations/browser-worker/bundle.py')
    def test_installer_carries_the_vault_files_and_installs_cryptography(self):
        """1.3.0: vault_machine.py, webauthn.py and vault_driver.cjs travel in one archive; the installer adds cryptography."""
        import base64, gzip, io, re, tarfile
        for installer in ('install-procurator-browser-wsl.sh', 'install-procurator-browser-mac.sh'):
            text = (HERE / 'dist' / installer).read_text()
            blob = re.search(r"<<'VAULT_B64' \| tar -xzf - -C \"\$BASE\"\n(.*?)\nVAULT_B64\n", text, re.S).group(1)
            tar = tarfile.open(fileobj=io.BytesIO(gzip.decompress(base64.b64decode(blob.replace('\n', '')))))
            got = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
            want = {'vault_machine.py': HERE / 'vault_machine.py', 'webauthn.py': REPO / 'web' / 'webauthn.py', 'vault_driver.cjs': HERE / 'vault_driver.cjs',
                    'okta_flow.cjs': HERE / 'okta_flow.cjs', 'okta_steps.cjs': HERE / 'okta_steps.cjs',     # 1.5.0: the Okta adapter
                    'signin_map.cjs': HERE / 'signin_map.cjs',                                                 # 1.7.0: sign-in maps
                    'signin_words.cjs': HERE / 'signin_words.cjs', 'signin_words.json': REPO / 'web' / 'signin_words.json',   # 1.9.2: sign-in pages in Spanish
                    'hands.cjs': HERE / 'hands.cjs', 'point_vault.cjs': HERE / 'point_vault.cjs',                 # 1.9.9: sign in at places approved on a picture
                    'vault_import.py': HERE / 'vault_import.py'}                                               # 1.8.0: vault-import
            self.assertEqual(set(got), set(want))
            for name, path in want.items():
                self.assertEqual(got[name], path.read_bytes(), installer + ' is stale: run python3 integrations/browser-worker/bundle.py')
            self.assertIn('cryptography', text); self.assertIn('vault-pair', text)

    def test_mac_installer_is_bash_3_and_uses_a_launch_agent(self):
        import re, subprocess
        path = HERE / 'dist' / 'install-procurator-browser-mac.sh'
        self.assertEqual(subprocess.run(['bash', '-n', str(path)]).returncode, 0)
        text = path.read_text()
        for bash4 in ('declare -A', 'mapfile', 'readarray', ',,}', '^^}', '|&', 'coproc'):
            self.assertNotIn(bash4, text)
        self.assertIn('org.primaris.procurator.browser', text); self.assertIn('/usr/bin/caffeinate', text)
        self.assertIn('LimitLoadToSessionType', text); self.assertIsNone(re.search(r'(^|[;&|(]\s*)sudo\s', text, re.M))   # no sudo commands

    def test_installers_find_their_server_without_an_owner_default(self):
        """Dec 3 (distribution): no server is built into the templates. PROCURATOR_HOST wins; else the one bundle.py wrote in;
        else the server this machine already uses (an update keeps it); else the installer asks, and without a terminal it stops."""
        import json, re, subprocess, tempfile
        for name in ('install-mac.sh.in', 'install-wsl.sh.in'):
            text = (HERE / name).read_text()
            self.assertNotRegex(text, r'\b\d{1,3}(\.\d{1,3}){3}\b(?<!203\.0\.113\.10)')
            self.assertIn('HOST="${PROCURATOR_HOST:-__HOST__}"', text)
            block = re.search(r'^HOST="\$\{PROCURATOR_HOST:-__HOST__\}"\n.*?^case "\$HOST" in .*?esac\n', text, re.S | re.M).group(0)

            def resolve(baked='', env=None, config=None):
                home = tempfile.mkdtemp()
                if config is not None:
                    (Path(home) / 'Procurator' / 'browser').mkdir(parents=True)
                    (Path(home) / 'Procurator' / 'browser' / 'config.json').write_text(json.dumps(config, indent=2))
                e = {'HOME': home, 'PATH': os.environ['PATH']}
                if env:
                    e['PROCURATOR_HOST'] = env
                say = re.search(r'^p\(\) \{.*\n', text, re.M).group(0)      # 0.58.8: the installer's two-language print
                script = 'PROCURATOR_LANG=en\n' + say + block.replace('__HOST__', baked) + 'echo "HOST=$HOST"\n'
                r = subprocess.run(['bash', '-c', script, 'install.sh'], env=e, stdin=subprocess.DEVNULL, capture_output=True, text=True)
                return r.returncode, r.stdout.strip()

            relay = {'relay': ['ssh', '-F', '/dev/null', '-i', '/k', '-o', 'BatchMode=yes', 'root@198.51.100.7'], 'label': 'Mac'}
            self.assertEqual(resolve(env='root@203.0.113.9', baked='root@198.51.100.1', config=relay), (0, 'HOST=root@203.0.113.9'))
            self.assertEqual(resolve(baked='root@198.51.100.1', config=relay), (0, 'HOST=root@198.51.100.1'))
            self.assertEqual(resolve(config=relay), (0, 'HOST=root@198.51.100.7'), name + ': an update keeps the server it has')
            self.assertEqual(resolve(env='203.0.113.9'), (0, 'HOST=root@203.0.113.9'), 'a bare address gets root@')
            code, out = resolve()
            self.assertEqual(code, 2, name + ': no server and no terminal to ask on: it stops')
            self.assertIn('PROCURATOR_HOST=root@<your server>', out)

class FilesForTheLibrary(unittest.TestCase):
    """1.9.8 (web 0.59.15): what the browser downloads, and a file in this computer's Downloads folder, go to the server."""
    A, B = ('/run/procurator-web/inbox/web-%s.bin' % (c * 32) for c in 'ab')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        os.environ['PROCURATOR_BROWSER_HOME'] = self.tmp.name
        self.w = load('bw_files', HERE / 'browser_worker.py'); self.home = Path(self.tmp.name)
        self.dl = self.home / 'Downloads'; self.dl.mkdir()
        self.w.INBOX = str(self.home / 'inbox')
        m = unittest.mock.patch.dict(os.environ, {'HOME': str(self.home)}); m.start(); self.addCleanup(m.stop)

    def put(self, name, data=b'x', at=1000):
        p = self.dl / name; p.write_bytes(data); os.utime(p, (at, at)); return p

    def test_places_are_mapped_and_only_the_servers_own(self):
        inp, back = self.w.localize({'download_to': [self.A, '/etc/passwd', '/run/procurator-web/inbox/../web-' + 'c' * 32 + '.bin'], 'save_to': self.B, 'steps': []})
        self.assertEqual(sorted(back.values()), [self.A, self.B]); self.assertEqual(inp['download_to'][1:], [None, None])
        self.assertTrue(inp['download_to'][0].startswith(self.w.INBOX)); self.assertTrue(inp['save_to'].startswith(self.w.INBOX))
        Path(inp['download_to'][0]).write_bytes(b'file')
        self.assertEqual(self.w.pack_files(back), {self.A: base64.b64encode(b'file').decode()})

    def test_the_owners_file_comes_before_the_trace_when_both_do_not_fit(self):
        a, z = self.home / 'a.bin', self.home / 'z.zip'; a.write_bytes(b'1' * 600); z.write_bytes(b'2' * 600)
        with unittest.mock.patch.object(self.w, 'SEND_MAX', 1000):
            self.assertEqual(list(self.w.pack_files({str(z): '/run/procurator-web/inbox/trace-ab-12345678.zip', str(a): self.A})), [self.A])

    def test_downloads_are_listed_newest_first_and_never_a_password_or_key_file(self):
        self.put('Intake_Packet (1).pdf', at=3000); self.put('Intake_Packet.pdf', at=2000); self.put('notes.txt')
        for n in ('Chrome Passwords.csv', 'bitwarden_export.json', 'id_rsa', 'server.pem', 'vault.kdbx', '.hidden', 'movie.mp4.crdownload'): self.put(n, at=9000)
        (self.dl / 'link.pdf').symlink_to('/etc/hostname'); (self.dl / 'folder').mkdir()
        r = self.w.downloads_job({}, {'find': ''}); self.assertEqual([f['name'] for f in r['files']], ['Intake_Packet (1).pdf', 'Intake_Packet.pdf', 'notes.txt'])
        self.assertEqual(self.w.downloads_job({}, {'find': 'intake PACKET 1'})['total'], 1)
        for n in ('Chrome Passwords.csv', 'link.pdf', 'folder', '../inbox/x', 'nothing.pdf'):
            self.assertEqual(self.w.downloads_job({}, {'name': n, 'to': self.A})['kind'], 'no_such_file', n)

    def test_one_file_by_its_exact_name(self):
        self.put('a.pdf', b'PDFDATA')
        r = self.w.downloads_job({}, {'name': 'a.pdf', 'to': self.A}); self.assertEqual(base64.b64decode(r['files'][self.A]), b'PDFDATA')
        self.assertEqual(json.loads(r['raw'])['file']['bytes'], 7)
        self.assertEqual(self.w.downloads_job({}, {'name': 'a.pdf', 'to': '/etc/x'})['kind'], 'bad_place')
        with unittest.mock.patch.object(self.w, 'FILE_MAX', 3): self.assertEqual(self.w.downloads_job({}, {'name': 'a.pdf', 'to': self.A})['kind'], 'too_large')


class ChromesOwnBoxes(unittest.TestCase):
    """1.9.8 (web 0.59.15): permission boxes of Chrome's own: reported, answered, and the lasting answers kept at this computer."""
    KEY, SITE = 'abcdef0123456789', 'https://apps.example.com'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        os.environ['PROCURATOR_BROWSER_HOME'] = self.tmp.name
        self.w = load('bw_asks', HERE / 'browser_worker.py'); self.cfg = {'profiles': {}}
        self.d = self.w.DialogWatch(self.cfg); self.said = []
        self.d.procs[self.KEY] = {'proc': None, 'port': 1, 'sock': ''}
        self.d.talk = lambda key, msg, timeout=15: (self.said.append((key, msg)), {'ok': True, 'closed': 1, 'open': 1})[1]
        self.saved = []; self.w.save_config = lambda c: self.saved.append(json.loads(json.dumps(c)))

    def ask(self, kinds=('geolocation',), i=1): self.d.event(self.KEY, {'event': 'ask', 'id': i, 'kinds': list(kinds), 'origin': self.SITE})

    def test_an_open_box_is_in_the_next_check_in_until_it_is_gone(self):
        self.ask(); self.assertTrue(self.d.changed)
        self.assertEqual([(a['session'], a['origin'], a['kinds']) for a in self.d.open_asks()], [(self.KEY, self.SITE, ['geolocation'])])
        self.d.event(self.KEY, {'event': 'ask_closed', 'id': 1}); self.assertEqual(self.d.open_asks(), [])

    def test_notifications_are_refused_here_and_never_reported(self):
        self.ask(['notifications']); self.assertEqual(self.d.open_asks(), [])
        self.d.settle(); self.d.settle()
        self.assertEqual(self.said, [(self.KEY, {'cmd': 'permission', 'origin': self.SITE, 'kinds': ['notifications'], 'decision': 'never'})]); self.assertEqual(self.saved, [])

    def test_never_and_always_are_kept_and_set_again_this_time_is_not(self):
        job = lambda d, **o: self.w.permission_job(self.cfg, self.d, {'session_id': self.KEY, 'origin': self.SITE, 'kinds': ['geolocation'], 'decision': d, **o})
        self.assertEqual(job('once')['closed'], 1); self.assertEqual(self.saved, [])
        job('never'); self.assertEqual(self.saved[-1]['chrome_permissions'], {self.SITE: {'geolocation': 'never'}})
        self.d.event(self.KEY, {'event': 'ready'}); self.assertEqual(self.said[-1][1], {'cmd': 'permission_rules', 'rules': {self.SITE: {'geolocation': 'never'}}})
        job('forget'); self.assertEqual(self.saved[-1]['chrome_permissions'], {})
        for bad in ({'decision': 'yes'}, {'origin': 'file:///etc'}, {'kinds': ['cookies']}): self.assertFalse(self.w.permission_job(self.cfg, self.d, {'session_id': self.KEY, 'origin': self.SITE, 'kinds': ['geolocation'], 'decision': 'never', **bad})['ok'])

    def test_what_the_server_keeps_of_a_check_in(self):
        os.environ.setdefault('PROCURATOR_LANES_DIR', self.tmp.name)
        r = load('relay_asks', REPO / 'builder' / 'build-relay.py')
        good = {'session': self.KEY, 'origin': self.SITE, 'kinds': ['geolocation'], 'since': 5}
        self.assertEqual(r.asks_of([good, {**good, 'origin': 'https://a.example/<b>'}, {**good, 'kinds': 'x'}, 'x', {**good, 'session': '../x'}]), [good]); self.assertEqual(r.asks_of(None), [])
        self.assertTrue(r.INBOX_FILE.match('web-' + 'a' * 32 + '.bin')); self.assertFalse(r.INBOX_FILE.match('web-../x.bin'))


if __name__ == '__main__':
    unittest.main()


class VaultHookTests(WorkerUnitTests):
    """1.3.0: the worker's side of the sign-in vault (the vault's own rules are in test_vault_machine.py)."""
    def test_a_locked_browser_refuses_every_driver_job_and_closing_it_releases_the_lock(self):
        worker = self.w.Worker(self.w.load_config())
        if not worker.vault:
            self.skipTest('vault module unavailable: ' + self.w.VAULT_WHY[0])
        sid = 'ab' * 8
        worker.vault.locks[sid] = ('c' * 16, time.time() + 60)
        for operation in ('snapshot', 'screenshot', 'capture', 'act', 'look', 'page_tool'):
            out = json.loads(worker.handle({'id': 'j', 'op': 'driver', 'session_id': sid, 'input': {'operation': operation}})['raw'])
            self.assertEqual(out['kind'], 'vault_locked', operation)
        other = json.loads(worker.handle({'id': 'j', 'op': 'driver', 'session_id': 'cd' * 8, 'input': {'operation': 'snapshot'}})['raw'])
        self.assertEqual(other['kind'], 'browser_closed', 'other browsers are not affected')
        worker.handle({'id': 'j', 'op': 'close', 'session_id': sid})
        self.assertIsNone(worker.vault.locked(sid))

    def test_vault_jobs_answer_with_reasons_and_never_raise(self):
        worker = self.w.Worker(self.w.load_config())
        if not worker.vault:
            self.skipTest('vault module unavailable')
        out = worker.handle({'id': 'j', 'op': 'vault', 'action': 'prepare', 'request': 'a' * 16, 'entry': 'e' * 16, 'session_id': 'ab' * 8, 'sealed': 'x'})
        self.assertEqual(out['ok'], False); self.assertIn('not paired', out['error'])
        self.assertIn('no open sign-in', worker.handle({'id': 'j', 'op': 'vault', 'action': 'fill', 'request': 'a' * 16})['error'])
        self.assertEqual(worker.handle({'id': 'j', 'op': 'vault', 'action': 'cancel', 'request': 'a' * 16}), {'ok': True})
        self.assertEqual(worker.handle({'id': 'j', 'op': 'vault', 'action': 'prepare', 'session_id': '../x'})['error'], 'bad job')


class PrivateProfileTests(WorkerUnitTests):
    """1.7.2 (Nov 25, ShiftLog live test: Chrome saved the password the vault had typed). A secret lives in the vault
    only: the assistant's Chrome profiles start with Chrome's password manager, autofill and Chrome sign-in off."""
    def prefs(self, d):
        return json.loads(Path(d, 'Default', 'Preferences').read_text())
    def test_password_manager_autofill_and_chrome_sign_in_are_off_in_a_new_profile(self):
        d = os.path.join(self.tmp.name, 'profiles', 'procurator')
        self.assertIsNone(self.w.keep_session(d))
        p = self.prefs(d)
        self.assertIs(p['credentials_enable_service'], False); self.assertIs(p['credentials_enable_autosignin'], False)
        self.assertIs(p['profile']['password_manager_enabled'], False)
        self.assertIs(p['autofill']['profile_enabled'], False); self.assertIs(p['autofill']['credit_card_enabled'], False)
        self.assertIs(p['signin']['allowed'], False); self.assertIs(p['signin']['allowed_on_next_startup'], False)
        self.assertEqual(p['session']['restore_on_startup'], 1)                     # the earlier rules still hold
    def test_an_existing_profile_is_switched_and_everything_else_in_it_is_kept(self):
        d = os.path.join(self.tmp.name, 'profiles', 'procurator'); os.makedirs(os.path.join(d, 'Default'))
        Path(d, 'Default', 'Preferences').write_text(json.dumps({'credentials_enable_service': True, 'session': {'restore_on_startup': 1},
            'profile': {'exit_type': 'Normal', 'exited_cleanly': True, 'password_manager_enabled': True, 'name': 'P'}, 'autofill': {'profile_enabled': True, 'x': 1},
            'password_manager': {'biometric_authentication_filling': False}, 'keep': {'a': 1}}))
        self.w.keep_session(d)
        p = self.prefs(d)
        self.assertIs(p['credentials_enable_service'], False); self.assertIs(p['profile']['password_manager_enabled'], False)
        self.assertIs(p['autofill']['profile_enabled'], False); self.assertEqual(p['autofill']['x'], 1)
        self.assertEqual((p['profile']['name'], p['keep']), ('P', {'a': 1}))
        before = Path(d, 'Default', 'Preferences').stat().st_mtime_ns
        self.w.keep_session(d)                                                      # already as wanted: the file is not rewritten
        self.assertEqual(Path(d, 'Default', 'Preferences').stat().st_mtime_ns, before)
    def test_a_profile_signed_in_to_chrome_keeps_its_sign_in_setting_and_the_owner_is_told(self):
        # Turning Chrome sign-in off under a signed-in, syncing profile makes Chrome remove the account at its next start:
        # the owner signs out himself first. Password manager and autofill are switched off all the same.
        for services in ({'account_id': '1234'}, {'consented_to_sync': True}):
            d = os.path.join(self.tmp.name, 'profiles', 'p%d' % len(services.get('account_id', ''))); os.makedirs(os.path.join(d, 'Default'))
            Path(d, 'Default', 'Preferences').write_text(json.dumps({'google': {'services': services}, 'signin': {'allowed': True}}))
            self.assertEqual(self.w.keep_session(d), 'chrome_signed_in')
            p = self.prefs(d)
            self.assertIs(p['signin']['allowed'], True); self.assertNotIn('allowed_on_next_startup', p['signin'])
            self.assertIs(p['credentials_enable_service'], False)
            self.assertEqual(self.w.keep_session(d), 'chrome_signed_in')            # said again at every start until he signs out
        log = {}
        with unittest.mock.patch.object(self.w, 'log', lambda m: log.setdefault('m', []).append(m)), \
             unittest.mock.patch.object(self.w, 'PROFILES', os.path.join(self.tmp.name, 'profiles')), \
             unittest.mock.patch.object(self.w, 'reap_orphans', lambda *a: None), \
             unittest.mock.patch.object(self.w.subprocess, 'Popen', side_effect=RuntimeError('no chrome in this test')):
            mgr = self.w.Worker(self.w.load_config()).chrome
            with self.assertRaises(Exception):
                mgr.launch('s' * 16, 'p4', visible=True)
        self.assertTrue(any('signed in to a Google account' in m and 'chrome://settings/syncSetup' in m for m in log.get('m', [])), log)
    def test_passwords_chrome_saved_earlier_are_counted_never_read(self):
        import sqlite3
        d = os.path.join(self.tmp.name, 'profiles', 'procurator'); os.makedirs(os.path.join(d, 'Default'))
        self.assertIsNone(self.w.saved_logins(d))                                  # no file yet
        db = sqlite3.connect(os.path.join(d, 'Default', 'Login Data'))
        db.execute('CREATE TABLE logins(origin_url TEXT, username_value TEXT, password_value BLOB, blacklisted_by_user INTEGER)')
        db.executemany('INSERT INTO logins VALUES(?,?,?,?)', [('https://a.example/', 'u', b'x', 0), ('https://b.example/', 'u', b'y', 0), ('https://never.example/', '', b'', 1)])
        db.commit(); db.close()
        self.assertEqual(self.w.saved_logins(d), 2)                                # "never save for this site" rows are not passwords
        Path(d, 'Default', 'Login Data').write_bytes(b'not a database')
        self.assertIsNone(self.w.saved_logins(d))
    def test_the_pdf_reader_next_to_the_driver_is_reported(self):
        # 1.7.6 (Nov 27): the browser driver reads PDFs with pdf.js, installed beside the Playwright driver; `check` names it.
        mods = os.path.join(self.tmp.name, 'node', 'node_modules'); os.makedirs(os.path.join(mods, 'playwright-core'))
        cfg = {'playwright': os.path.join(mods, 'playwright-core')}
        self.assertIsNone(self.w.pdf_reader(cfg))
        os.makedirs(os.path.join(mods, 'pdfjs-dist')); Path(mods, 'pdfjs-dist', 'package.json').write_text('{"version": "4.10.38"}')
        self.assertEqual(self.w.pdf_reader(cfg), '4.10.38')
        self.assertIsNone(self.w.pdf_reader({}))
    def test_the_google_account_store_is_counted_and_removed_when_chrome_sign_in_is_off(self):
        # 1.7.5 (Nov 26, the Mac's profile): 90 passwords sat in "Login Data For Account", which nothing counted.
        import sqlite3
        profiles = os.path.join(self.tmp.name, 'profiles')
        def make(name, prefs):
            d = os.path.join(profiles, name); os.makedirs(os.path.join(d, 'Default'))
            Path(d, 'Default', 'Preferences').write_text(json.dumps(prefs))
            for store, rows in (('Login Data', [('https://own.example/', 'u', b'x', 0)]), (self.w.ACCOUNT_STORE, [('https://a.example/', 'u', b'x', 0), ('https://b.example/', 'u', b'y', 0), ('https://n.example/', '', b'', 1)])):
                db = sqlite3.connect(os.path.join(d, 'Default', store))
                db.execute('CREATE TABLE logins(origin_url TEXT, username_value TEXT, password_value BLOB, blacklisted_by_user INTEGER)')
                db.executemany('INSERT INTO logins VALUES(?,?,?,?)', rows); db.commit(); db.close()
            Path(d, 'Default', self.w.ACCOUNT_STORE + '-journal').write_bytes(b''); Path(d, 'Default', 'Cookies').write_bytes(b'c')
            return d
        off = make('procurator', {'account_info': [{'email': 'someone@example.com'}], 'signin': {'allowed': True}})
        on = make('other', {'account_info': [{'email': 'someone@example.com'}], 'google': {'services': {'account_id': '1234'}}, 'signin': {'allowed': True}})
        self.assertEqual((self.w.saved_logins(off), self.w.saved_logins(off, self.w.ACCOUNT_STORE)), (1, 2))
        log = []
        with unittest.mock.patch.object(self.w, 'log', log.append), unittest.mock.patch.object(self.w, 'PROFILES', profiles), \
             unittest.mock.patch.object(self.w, 'reap_orphans', lambda *a: None), \
             unittest.mock.patch.object(self.w.subprocess, 'Popen', side_effect=RuntimeError('no chrome in this test')):
            mgr = self.w.Worker(self.w.load_config()).chrome
            for name in ('procurator', 'other'):
                with self.assertRaises(Exception):
                    mgr.launch('s' * 16, name, visible=True)
        # Chrome sign-in off: the account's copy and the leftover account record go; the profile's own store and the cookies stay
        self.assertIsNone(self.w.saved_logins(off, self.w.ACCOUNT_STORE))
        self.assertFalse(os.path.exists(os.path.join(off, 'Default', self.w.ACCOUNT_STORE + '-journal')))
        self.assertEqual(self.w.saved_logins(off), 1); self.assertTrue(os.path.exists(os.path.join(off, 'Default', 'Cookies')))
        self.assertNotIn('account_info', self.prefs(off)); self.assertIs(self.prefs(off)['signin']['allowed'], False)
        self.assertTrue(any('removed' in m and '2 password(s)' in m and 'procurator' in m for m in log), log)
        self.assertTrue(any('Login Data' in m and 'can no longer' in m for m in log), log)
        # Chrome still signed in: nothing is removed, the owner is told
        self.assertEqual(self.w.saved_logins(on, self.w.ACCOUNT_STORE), 2); self.assertIn('account_info', self.prefs(on))
        self.assertTrue(any('profile other' in m and 'also holds its copy of 2' in m for m in log), log)
        self.assertFalse(any('someone@example.com' in m or 'a.example' in m for m in log), 'counts only, never a row')


class VaultLogTests(WorkerUnitTests):
    """1.7.2 (Nov 25: two Walmart "driver error" results and a ShiftLog sign-in left no line in the worker log).
    Every run of the vault driver is logged with where it stopped and why, and never with a user ID, password or code."""
    USER, PASS, CODE = 'owner@example.com', 'Right-Pass-123', '481516'
    def test_a_log_line_has_the_step_the_reason_and_where_it_stopped(self):
        line = self.w.vault_log_line('fill', 'abcdef0123456789', {'status': 'refused', 'reason': 'site_shows_human_check_page', 'typed': False, 'at': 'fill:after_user_id',
                                     'origin': 'https://identity.walmart.com'}, 6.24, {'username': self.USER, 'password': self.PASS})
        self.assertEqual(line, 'vault fill abcdef01: refused reason=site_shows_human_check_page at=fill:after_user_id on=https://identity.walmart.com typed=no cleared=yes 6.2s')
        ok = self.w.vault_log_line('prepare', 'abcdef0123456789', {'ok': True, 'origin': 'https://www.shiftlog.example', 'step': 'password', 'at': 'prepare:find_form'}, 3.0)
        self.assertEqual(ok, 'vault prepare abcdef01: ok step=password at=prepare:find_form on=https://www.shiftlog.example 3.0s')
    def test_no_secret_reaches_the_log_whatever_the_driver_or_a_page_put_in_its_answer(self):
        secret = {'username': self.USER, 'password': self.PASS, 'code': self.CODE, 'extras': {'pin': '9917-ZX'}}
        out = {'status': 'failed', 'reason': 'driver_error ' + self.PASS, 'detail': 'field ' + self.USER, 'at': 'fill:password', 'typed': True, 'cleared': False,
               'origin': 'https://x.example/?p=' + self.PASS, 'err': 'TimeoutError: typing "%s" for %s code %s pin 9917-ZX\nsecond line %s' % (self.PASS, self.USER, self.CODE, self.PASS),
               'outline': {'text': self.PASS}, 'shot': self.PASS}
        line = self.w.vault_log_line('fill', 'abcdef0123456789', out, 1.0, secret)
        for s in (self.USER, self.PASS, self.CODE, '9917-ZX'):
            self.assertNotIn(s, line)
        self.assertNotIn('\n', line); self.assertNotIn(' on=', line); self.assertNotIn('second line', line)                 # an address with a path or query is left out
        self.assertTrue(line.endswith('error="TimeoutError: typing *** for *** code *** pin ***"'), line)
    def run_driver(self, fake):
        worker = self.w.Worker(self.w.load_config())
        alive = type('P', (), {'poll': lambda self: None})()
        worker.chrome.procs['ab' * 8] = {'proc': alive, 'port': 9, 'profile': 'procurator'}
        lines = []
        with unittest.mock.patch.object(self.w, 'log', lines.append), unittest.mock.patch.object(self.w.subprocess, 'run', fake):
            out = worker.vault_driver('ab' * 8, 'abcdef0123456789')('fill', {'origins': ['https://x.example']}, secret={'username': self.USER, 'password': self.PASS})
        return out, lines
    def test_every_driver_run_is_logged_and_the_error_text_stays_on_this_machine(self):
        seen = {}
        def fake(cmd, input=None, **kw):
            seen['input'] = input
            return type('R', (), {'stdout': json.dumps({'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': True, 'at': 'fill:submit',
                                                         'err': 'TimeoutError: locator.click: Timeout 5000ms exceeded.'}) + '\n', 'stderr': '@ fill:connect\n@ fill:submit\n', 'returncode': 0})()
        out, lines = self.run_driver(fake)
        self.assertIn(self.PASS, seen['input'])                                     # the secret still reaches the driver, on standard input only
        self.assertEqual(out, {'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': True, 'at': 'fill:submit'})   # no 'err' for the droplet
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r'^vault fill abcdef01: failed reason=driver_error at=fill:submit typed=yes cleared=yes \d+\.\ds error="TimeoutError: locator.click: Timeout 5000ms exceeded."$')
        self.assertNotIn(self.PASS, lines[0]); self.assertNotIn(self.USER, lines[0])
    def test_a_driver_stopped_at_the_time_limit_says_where_it_was(self):
        def fake(cmd, input=None, **kw):
            raise self.w.subprocess.TimeoutExpired(cmd, 75, output=b'', stderr=b'@ fill:connect\n@ fill:find_form\n@ fill:after_user_id\n')
        out, lines = self.run_driver(fake)
        self.assertEqual(out, {'ok': False, 'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': False, 'at': 'fill:after_user_id'})
        self.assertRegex(lines[0], r'^vault fill abcdef01: failed reason=driver_error at=fill:after_user_id typed=yes cleared=no \d+\.\ds error="stopped at the 75 s limit"$')
    def test_a_driver_that_gives_no_answer_is_logged_as_such(self):
        def fake(cmd, input=None, **kw):
            return type('R', (), {'stdout': '', 'stderr': 'Error: Cannot find module playwright-core\n', 'returncode': 1})()
        out, lines = self.run_driver(fake)
        self.assertEqual((out['status'], out['reason'], out['cleared']), ('failed', 'driver_error', False))
        self.assertIn('error="the driver gave no answer (exit 1)"', lines[0])
    def test_an_outline_that_gave_no_answer_never_says_it_typed(self):
        """1.7.8 (Mac worker log, Nov 26): 'vault outline -: failed ... typed=yes' for a survey, which types nothing."""
        worker = self.w.Worker(self.w.load_config())
        alive = type('P', (), {'poll': lambda self: None})()
        worker.chrome.procs['ab' * 8] = {'proc': alive, 'port': 9, 'profile': 'procurator'}
        lines = []
        fake = lambda cmd, input=None, **kw: type('R', (), {'stdout': '{"ok": true, "outline": {"a"', 'stderr': '', 'returncode': 0})()
        with unittest.mock.patch.object(self.w, 'log', lines.append), unittest.mock.patch.object(self.w.subprocess, 'run', fake):
            out = worker.vault_driver('ab' * 8, '')('outline', {'login_url': 'https://x.example/login', 'origins': ['https://x.example']})
        self.assertEqual((out['reason'], out['typed']), ('driver_error', False))
        self.assertIn('typed=no', lines[0]); self.assertIn('the driver gave no answer (exit 0)', lines[0])
    def test_the_vault_driver_exits_only_after_its_answer_is_written(self):
        """1.7.8: on macOS a pipe is written asynchronously; exit() right after write() cut off a large answer (an outline with its
        masked screenshot). The answer is written with a callback that exits, as in the page driver."""
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vault_driver.cjs')).read()
        self.assertIn("process.stdout.write(JSON.stringify(out)+'\\n',()=>process.exit(0));", src)
        self.assertNotIn("process.stdout.write(JSON.stringify(out)+'\\n');process.exit(0);", src)
    def test_a_refused_vault_job_names_its_request_in_the_log(self):
        worker = self.w.Worker(self.w.load_config())
        lines = []
        with unittest.mock.patch.object(self.w, 'log', lines.append):
            worker.handle({'id': 'j', 'op': 'vault', 'action': 'fill', 'request': 'abcdef0123456789'})
        self.assertTrue(lines and lines[0].startswith('vault fill abcdef01 refused: no open sign-in'), lines)


class SharedPcTests(WorkerUnitTests):
    """1.7.28 (Dec 5; a Windows PC that more than one person uses, each in their own Windows account): Windows' localhost
    pass-through into Ubuntu is turned off in the account's .wslconfig, and `check` tests what Windows really reaches."""
    FIX = 'localhostForwarding=false'

    def test_a_file_without_the_section_gets_it_at_the_end(self):
        self.assertEqual(self.w.wslconfig_fix(''), ('[wsl2]\nlocalhostForwarding=false\n', True))
        self.assertEqual(self.w.wslconfig_fix('[experimental]\nautoMemoryReclaim=gradual'),
                         ('[experimental]\nautoMemoryReclaim=gradual\n[wsl2]\nlocalhostForwarding=false\n', True))

    def test_the_setting_goes_under_the_section_and_every_other_line_stays(self):
        text = '# my settings\r\n[wsl2]\r\nmemory=4GB\r\nswap=2GB\r\n\r\n[experimental]\r\nautoMemoryReclaim=gradual\r\n'
        new, changed = self.w.wslconfig_fix(text)
        self.assertTrue(changed)
        self.assertEqual(new, '# my settings\r\n[wsl2]\r\nlocalhostForwarding=false\r\nmemory=4GB\r\nswap=2GB\r\n\r\n[experimental]\r\nautoMemoryReclaim=gradual\r\n')
        self.assertEqual(self.w.wslconfig_fix('[wsl2]'), ('[wsl2]\nlocalhostForwarding=false\n', True), 'a header with no line end')

    def test_true_becomes_false_and_only_under_wsl2(self):
        new, changed = self.w.wslconfig_fix('[wsl2]\nmemory=6GB\n  LocalhostForwarding = True\n[other]\nlocalhostForwarding=true\n')
        self.assertEqual(new, '[wsl2]\nmemory=6GB\nlocalhostForwarding=false\n[other]\nlocalhostForwarding=true\n')
        self.assertTrue(changed)

    def test_a_file_that_already_says_false_is_not_touched(self):
        for text in ('[wsl2]\nlocalhostForwarding=false\n', '[WSL2]\r\nmemory=4GB\r\nlocalhostforwarding = FALSE\r\n'):
            self.assertEqual(self.w.wslconfig_fix(text), (text, False))
        once = self.w.wslconfig_fix('[wsl2]\nmemory=4GB\n')[0]
        self.assertEqual(self.w.wslconfig_fix(once), (once, False), 'a second run changes nothing')

    def test_a_commented_line_is_not_the_setting(self):
        new, changed = self.w.wslconfig_fix('[wsl2]\n# localhostForwarding=false\n')
        self.assertTrue(changed); self.assertEqual(new, '[wsl2]\nlocalhostForwarding=false\n# localhostForwarding=false\n')

    def test_apply_writes_once_keeps_the_file_as_it_was_and_reports(self):
        path = os.path.join(self.tmp.name, '.wslconfig')
        was = b'\xef\xbb\xbf[wsl2]\r\nmemory=4GB\r\nnetworkingMode=mirrored\r\n'
        with open(path, 'wb') as f:
            f.write(was)
        res = self.w.wslconfig_apply(path)
        self.assertEqual((res['state'], res['mirrored'], res['memory']), ('written', True, '4GB'))
        self.assertEqual(Path(path).read_bytes(), b'\xef\xbb\xbf[wsl2]\r\nlocalhostForwarding=false\r\nmemory=4GB\r\nnetworkingMode=mirrored\r\n')
        self.assertEqual(Path(path + '.before-procurator').read_bytes(), was)
        self.assertEqual(self.w.wslconfig_apply(path)['state'], 'already')
        self.assertEqual(Path(path + '.before-procurator').read_bytes(), was, 'the first copy is the one kept')
        self.assertFalse(os.path.exists(path + '.procurator-tmp'))

    def test_apply_makes_the_file_when_there_is_none_and_says_no_memory_limit(self):
        path = os.path.join(self.tmp.name, '.wslconfig')
        res = self.w.wslconfig_apply(path)
        self.assertEqual((res['state'], res['mirrored'], res['memory']), ('written', False, None))
        self.assertEqual(Path(path).read_text(), '[wsl2]\nlocalhostForwarding=false\n')
        self.assertFalse(os.path.exists(path + '.before-procurator'), 'there was nothing to keep')

    def test_keep_changes_nothing_and_a_utf16_file_is_left_alone(self):
        path = os.path.join(self.tmp.name, '.wslconfig')
        with open(path, 'wb') as f:
            f.write(b'[wsl2]\nmemory=6GB\n')
        self.assertEqual(self.w.wslconfig_apply(path, keep=True)['state'], 'kept')
        self.assertEqual(Path(path).read_bytes(), b'[wsl2]\nmemory=6GB\n')
        self.assertFalse(os.path.exists(path + '.before-procurator'))
        utf16 = '[wsl2]\r\nmemory=6GB\r\n'.encode('utf-16')
        with open(path, 'wb') as f:
            f.write(utf16)
        res = self.w.wslconfig_apply(path)
        self.assertEqual(res['state'], 'unreadable'); self.assertIn('UTF-16', res['why'])
        self.assertEqual(Path(path).read_bytes(), utf16)
        self.assertEqual(self.w.wslconfig_apply(os.path.join(self.tmp.name, 'no-such-folder', '.wslconfig'))['state'], 'unreadable')

    def probe_with(self, windows):
        """localhost_probe with a stand-in for Windows PowerShell: `windows(port)` returns what it prints."""
        asked = []
        def run(argv, **kw):
            asked.append(argv)
            port = int(re.search(r"ConnectAsync\(\$p\[1\], (\d+)\)", argv[-1]).group(1))
            return subprocess.CompletedProcess(argv, 0, stdout=windows(port), stderr='')
        return self.w.localhost_probe(run=run), asked

    def test_probe_counts_only_a_connection_that_arrives_here(self):
        import socket
        def reaches(port):
            socket.create_connection(('127.0.0.1', port), timeout=2).close(); return 'reached\r\n'
        got, asked = self.probe_with(reaches)
        self.assertIs(got, True)
        self.assertEqual(asked[0][:3], ['powershell.exe', '-NoProfile', '-Command']); self.assertIn("'127.0.0.1'", asked[0][-1]); self.assertIn("'::1'", asked[0][-1])
        self.assertIs(self.probe_with(lambda port: 'closed\r\n')[0], False)
        self.assertIs(self.probe_with(lambda port: 'reached\r\n')[0], False, 'Windows reached something else that holds the port, not this Ubuntu')
        self.assertIs(self.probe_with(lambda port: '')[0], None, 'PowerShell said nothing: not tested')
        def missing(argv, **kw):
            raise FileNotFoundError('powershell.exe')
        self.assertIs(self.w.localhost_probe(run=missing), None)

    def test_the_check_line_says_what_to_do(self):
        path = os.path.join(self.tmp.name, '.wslconfig')
        line = lambda c, reached: self.w.localhost_line(c, probe=lambda: reached)
        self.assertTrue(line({}, False).startswith('closed'))
        self.assertTrue(line({}, None).startswith('not tested'))
        self.assertIn('Run the installer again', line({}, True))
        with open(path, 'w') as f:
            f.write('[wsl2]\nmemory=4GB\n')
        self.assertIn('left on at install', line({'wslconfig': path, 'localhost_forwarding': 'keep'}, True))
        self.assertIn('Run the installer again', line({'wslconfig': path}, True))
        self.assertEqual(Path(path).read_text(), '[wsl2]\nmemory=4GB\n', 'check never writes the file')
        self.w.wslconfig_apply(path)
        self.assertIn('WSL has not restarted', line({'wslconfig': path, 'localhost_forwarding': 'off'}, True))
        with open(path, 'w') as f:
            f.write('[wsl2]\nnetworkingMode=mirrored\nlocalhostForwarding=false\n')
        self.assertIn('networkingMode=mirrored', line({'wslconfig': path}, True))

    def test_the_wslconfig_command_writes_reports_and_remembers(self):
        path = os.path.join(self.tmp.name, '.wslconfig')
        out = io.StringIO()
        with unittest.mock.patch('sys.stdout', out):
            self.assertEqual(self.w.cmd_wslconfig([path], probe=lambda: True), 0)
        text = out.getvalue()
        self.assertIn('localhostForwarding=false written', text); self.assertIn('no memory= limit', text); self.assertIn('wsl --shutdown', text)
        c = self.w.load_config()
        self.assertEqual((c['wslconfig'], c['localhost_forwarding']), (path, 'off'))
        out = io.StringIO()
        with unittest.mock.patch('sys.stdout', out):
            self.assertEqual(self.w.cmd_wslconfig([path, '--keep'], probe=lambda: False), 0)
        self.assertIn('already false', out.getvalue()); self.assertIn('closed', out.getvalue())
        with unittest.mock.patch('sys.stdout', io.StringIO()):
            self.assertEqual(self.w.main(['wslconfig']), 2)


class SharedPcInstallerTests(unittest.TestCase):
    """1.7.28: the Windows installer gives each Windows account its own scheduled task and never touches another account's.
    The installer's own lines are run here with a stand-in for Windows PowerShell that records what it is asked."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.text = (HERE / 'install-wsl.sh.in').read_text()
        self.names = re.search(r'^WINUSER=.*?^\}"\n', self.text, re.S | re.M).group(0)
        bin_ = Path(self.tmp.name) / 'bin'; bin_.mkdir()
        (bin_ / 'powershell.exe').write_text('#!/bin/bash\ncmd="${@: -1}"\nprintf \'%s\\n=====\\n\' "$cmd" >> "$FAKE_PS_LOG"\n'
                                             'case "$cmd" in\n  \'Write-Output $env:USERNAME\') printf \'%s\\r\\n\' "$FAKE_WINUSER";;\n'
                                             '  \'Write-Output $env:USERPROFILE\') printf \'%s\\r\\n\' \'D:\\Profiles\\Someone\';;\nesac\n')
        os.chmod(bin_ / 'powershell.exe', 0o755)
        self.pre = ('set -euo pipefail\nPS="powershell.exe -NoProfile -ExecutionPolicy Bypass -Command"\nBASE="$HOME/Procurator/browser"\n'
                    'NAME=home\nDISTRO=Ubuntu\nlin() { command -v "$1" 2>/dev/null || true; }\nPROCURATOR_LANG=en\n'
                    + re.search(r'^p\(\) \{.*\n', self.text, re.M).group(0))      # 0.58.8: the installer's two-language print

    def tearDown(self):
        self.tmp.cleanup()

    def run_lines(self, lines, winuser='Dana', args=(), powershell=True):
        script = Path(self.tmp.name) / 'part.sh'; script.write_text(self.pre + lines)
        log = Path(self.tmp.name) / 'ps.log'
        if log.exists():
            log.unlink()
        env = {'HOME': self.tmp.name, 'PATH': (str(Path(self.tmp.name) / 'bin') + ':' if powershell else '') + '/usr/bin:/bin', 'FAKE_PS_LOG': str(log), 'FAKE_WINUSER': winuser}
        r = subprocess.run(['bash', str(script), *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return r, [c.strip() for c in (log.read_text().split('\n=====\n') if log.exists() else []) if c.strip()]

    def test_the_task_is_named_for_the_windows_account(self):
        r, _ = self.run_lines(self.names + 'echo "TASK=$TASK|OLD=$OLD_TASK"\n')
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'TASK=PROCURATOR browser (Dana)|OLD=PROCURATOR browser'), r.stderr)
        r, _ = self.run_lines(self.names + 'echo "TASK=$TASK"\n', winuser="Ana O'Neil; rm -rf")
        self.assertEqual(r.stdout.strip(), 'TASK=PROCURATOR browser (Ana ONeil rm -rf)', 'nothing that could end a quoted name is kept')
        r, _ = self.run_lines(self.names + 'echo "TASK=$TASK"\n', powershell=False)
        self.assertRegex(r.stdout.strip(), r'^TASK=PROCURATOR browser \([A-Za-z0-9._-]+\)$', 'no PowerShell: the Ubuntu user, never the shared name')
        self.assertNotIn('TASK="PROCURATOR browser"\n', self.text.replace('OLD_TASK="PROCURATOR browser"\n', ''))

    def test_remove_takes_only_this_accounts_task(self):
        block = re.search(r'^if \[ "\$\{1:-\}" = "--remove" \]; then\n.*?^fi\n', self.text, re.S | re.M).group(0)
        r, asked = self.run_lines(self.names + block + 'echo not-reached\n', args=['--remove'])
        self.assertEqual(r.returncode, 0, r.stderr); self.assertNotIn('not-reached', r.stdout)
        ps = asked[-1]
        self.assertIn("Unregister-ScheduledTask -TaskName 'PROCURATOR browser (Dana)' -Confirm:$false", ps)
        self.assertIn("if (Mine 'PROCURATOR browser') { Unregister-ScheduledTask -TaskName 'PROCURATOR browser' ", ps)
        self.assertEqual(len(re.findall(r"Unregister-ScheduledTask -TaskName 'PROCURATOR browser'", ps)), 1, 'the old name goes only inside the ownership test')
        self.assertIn('function Mine($n)', ps); self.assertIn("$_.TaskPath -eq '\\'", ps); self.assertIn('WindowsIdentity]::GetCurrent().User.Value', ps)

    def test_install_registers_this_accounts_task_and_replaces_the_old_name_only_when_it_is_its_own(self):
        block = re.search(r'^ARGS="-d \$DISTRO.*?^" \| tr -d \'\\r\' \|\| \{[^\n]*\n', self.text, re.S | re.M).group(0)
        r, asked = self.run_lines(self.names + block)
        self.assertEqual(r.returncode, 0, r.stderr)
        ps = asked[-1]
        self.assertNotIn('\\$', ps, 'every PowerShell variable reaches PowerShell unescaped')
        self.assertEqual(len(re.findall(r"Register-ScheduledTask -TaskName 'PROCURATOR browser \(Dana\)'", ps)), 2, 'with the sign-in trigger, and without it when Windows refuses that')
        self.assertIn("Start-ScheduledTask -TaskName 'PROCURATOR browser (Dana)'", ps)
        self.assertNotIn("Register-ScheduledTask -TaskName 'PROCURATOR browser'", ps)
        old = [m.start() for m in re.finditer(r"(Unregister|Stop)-ScheduledTask -TaskName 'PROCURATOR browser'", ps)]
        guard, other = ps.index("if (Mine 'PROCURATOR browser') {"), ps.index('} elseif (Get-ScheduledTask')
        self.assertTrue(old and all(guard < at < other for at in old), 'the old name is stopped and removed only inside the ownership test')
        self.assertLess(ps.index("Register-ScheduledTask -TaskName 'PROCURATOR browser (Dana)'"), guard, 'the new task exists before the old one goes')
        self.assertIn('it was left alone', ps)
        # every quoted PowerShell string closes on its line (an apostrophe inside one would end it early)
        for line in ps.splitlines():
            if line.strip().startswith('#'):
                continue
            self.assertEqual(line.count("'") % 2, 0, line)

    def test_wslconfig_is_set_before_the_worker_starts_and_can_be_kept(self):
        at = self.text.index
        self.assertLess(at('browser_worker.py" wslconfig "$WSLCONF/.wslconfig"'), at("Start-ScheduledTask -TaskName '$TASK'"))
        self.assertIn('[ "${PROCURATOR_LOCALHOST_FORWARDING:-off}" != "keep" ] || KEEPARG="--keep"', self.text)
        block = re.search(r'^WINPROFILE=.*?^fi\n', self.text, re.S | re.M).group(0)
        fake = Path(self.tmp.name) / 'profile'; fake.mkdir()
        tools = ('PY3=echo\nwslpath() { echo "%s"; }\n' % fake)
        r, _ = self.run_lines(tools + block)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, '%s/Procurator/browser/browser_worker.py wslconfig %s/.wslconfig' % (self.tmp.name, fake)), r.stderr)
        script = Path(self.tmp.name) / 'part.sh'; script.write_text(self.pre + tools + block)
        env = {'HOME': self.tmp.name, 'PATH': str(Path(self.tmp.name) / 'bin') + ':/usr/bin:/bin', 'FAKE_PS_LOG': os.devnull, 'FAKE_WINUSER': 'Dana', 'PROCURATOR_LOCALHOST_FORWARDING': 'keep'}
        r = subprocess.run(['bash', str(script)], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertTrue(r.stdout.strip().endswith('.wslconfig --keep'), r.stdout + r.stderr)
        r, _ = self.run_lines('PY3=echo\nwslpath() { return 1; }\n' + block)
        self.assertIn('was not checked', r.stdout)


class DialogWatchTests(WorkerUnitTests):
    """1.7.29 (Dec 11; a regulator's complaint form, Dec 10): the dialog watch. A site's box held open makes the next job answer at once
    with what it asks; a job on an approved final step opens the window in which a late confirm is answered by the driver's rule."""
    def fake(self, worker, alive=True):
        sent = []
        proc = type('P', (), {'poll': (lambda self: None) if alive else (lambda self: 0),
                              'stdin': type('S', (), {'write': lambda self, x: sent.append(json.loads(x)), 'flush': lambda self: None})()})()
        worker.dialogs.on = lambda: True
        worker.dialogs.ensure = lambda key, port: worker.dialogs.procs.setdefault(key, {'proc': proc, 'port': port}) and True
        return sent

    def browser(self, worker, sid):
        alive = type('P', (), {'poll': lambda self: None})()
        worker.chrome.procs[sid] = {'proc': alive, 'port': 9300, 'profile': 'jc'}

    def test_events_keep_and_drop_held_boxes(self):
        worker = self.w.Worker(self.w.load_config())
        d = worker.dialogs
        d.event('s1', {'event': 'dialog', 'id': 1, 'type': 'confirm', 'message': 'Are you sure you want to submit?', 'url': 'https://apps.example.org/x'})
        self.assertEqual([x['message'] for x in d.pending('s1')], ['Are you sure you want to submit?'])
        d.event('s1', {'event': 'closed', 'id': 1})
        self.assertEqual(d.pending('s1'), [])
        d.event('s1', {'event': 'dialog', 'id': 2, 'type': 'alert', 'message': 'x'})
        d.event('s1', {'event': 'lost'})
        self.assertEqual(d.pending('s1'), [])

    def test_a_held_box_answers_the_next_job_at_once(self):
        worker = self.w.Worker(self.w.load_config())
        sid = 'b' * 16
        self.browser(worker, sid)
        self.fake(worker)
        worker.dialogs.event(sid, {'event': 'dialog', 'id': 1, 'type': 'confirm', 'message': 'Are you sure you want to submit?', 'url': 'https://apps.example.org/QMS'})
        out = json.loads(worker.handle({'op': 'driver', 'session_id': sid, 'input': {'operation': 'snapshot', 'url': 'https://apps.example.org/'}})['raw'])
        self.assertEqual(out['kind'], 'page_dialog_open')
        self.assertEqual(out['dialog']['message'], 'Are you sure you want to submit?')
        self.assertIn('Nothing was done', out['note'])
        self.assertIn('never repeat the step', out['note'])

    def test_an_approved_final_step_opens_the_window_for_a_late_confirm(self):
        worker = self.w.Worker(self.w.load_config())
        sid = 'c' * 16
        self.browser(worker, sid)
        sent = self.fake(worker)
        import subprocess
        real = subprocess.run
        subprocess.run = lambda *a, **k: type('R', (), {'stdout': json.dumps({'ok': True}) + '\n'})()
        try:
            worker.handle({'op': 'driver', 'session_id': sid, 'input': {'operation': 'act', 'dialog_ok': True, 'url': 'https://apps.example.org/', 'steps': []}})
            worker.handle({'op': 'driver', 'session_id': sid, 'input': {'operation': 'act', 'url': 'https://apps.example.org/', 'steps': []}})
        finally:
            subprocess.run = real
        self.assertEqual(sent, [{'cmd': 'after_ok', 'ms': 90000}], 'only the approved step opens the window')

    def test_the_watch_holds_chromes_account_box_and_the_driver_gets_its_socket(self):
        """1.9.7: one listener per browser, started with it; the socket path comes from this machine only."""
        import subprocess, tempfile
        cfg = {**self.w.load_config(), 'node': 'node', 'runner': __file__}
        asked = []
        class P:
            def __init__(self, argv, **k):
                asked.append(argv); self.stdout = []; self.gone = None
                open(argv[4], 'w').close()
            def poll(self): return self.gone
            def terminate(self): self.gone = 0
            def wait(self, timeout=None): return 0
        d = self.w.DialogWatch(cfg, spawn=P)
        sid = 'd' * 16
        self.assertTrue(d.ensure(sid, 9300))
        argv = asked[0]
        self.assertEqual((argv[2], argv[3], argv[5]), ('--watch', 'http://127.0.0.1:9300', 'fresh'))
        self.assertTrue(argv[4].startswith(tempfile.gettempdir())); self.assertLess(len(os.path.basename(argv[4])), 45)
        self.assertEqual(d.box_socket(sid), argv[4])
        d.procs[sid]['proc'].gone = 0                       # it ended by itself: the next one listens from the next page on
        self.assertIsNone(d.box_socket(sid)); self.assertTrue(d.ensure(sid, 9300)); self.assertEqual(asked[1][5], 'again'); self.assertFalse(os.path.exists(argv[4]))
        d.stop(sid); self.assertFalse(os.path.exists(asked[1][4])); self.assertTrue(d.ensure(sid, 9301)); self.assertEqual(asked[2][5], 'fresh', 'a new browser')
        d.stop(sid)
        worker = self.w.Worker(cfg); self.browser(worker, sid); worker.dialogs = d; d.ensure(sid, 9300)
        sent = []; real = subprocess.run
        subprocess.run = lambda *a, **k: sent.append(json.loads(k['input'])) or type('R', (), {'stdout': json.dumps({'ok': True}) + '\n'})()
        try:
            worker.handle({'op': 'driver', 'session_id': sid, 'input': {'operation': 'snapshot', 'url': 'https://apps.example.org/', 'box_socket': '/tmp/from-the-request'}})
            d.stop(sid); d.ensure = lambda *a: False
            worker.handle({'op': 'driver', 'session_id': sid, 'input': {'operation': 'snapshot', 'url': 'https://apps.example.org/', 'box_socket': '/tmp/from-the-request'}})
        finally:
            subprocess.run = real
        self.assertEqual(sent[0]['box_socket'], asked[-1][4]); self.assertNotIn('box_socket', sent[1])

    def test_a_bank_opens_only_when_the_job_says_the_owner_opened_it(self):
        n = self.w.never_host
        self.assertTrue(n('https://secure.chase.com/x')); self.assertTrue(n('https://www.chase.com/', ['paypal.com'])); self.assertFalse(n('https://secure.chase.com/x', ['chase.com']))
        self.assertTrue(n('https://www.chase.com/', 'chase.com'), 'a list, never a text'); self.assertFalse(n('https://www.linkedin.com/'))
        worker = self.w.Worker(self.w.load_config()); sid = 'e' * 16; self.browser(worker, sid)
        read = lambda **more: str(worker.handle({'op': 'driver', 'session_id': sid, 'input': {'operation': 'init', 'url': 'https://www.chase.com/', **more}})['raw'])
        self.assertIn('refused_never', read()); self.assertNotIn('refused_never', read(opened_sites=['chase.com']))      # the test's driver answers with no JSON: it was started

    def test_off_by_config_and_without_the_driver_file(self):
        cfg = self.w.load_config()
        self.assertFalse(self.w.DialogWatch(cfg).on(), 'the test config names no real driver file')
        self.assertFalse(self.w.DialogWatch({**cfg, 'dialog_watch': False}).on())
        self.assertFalse(self.w.Worker(cfg).dialogs.ensure('x', 9300))
