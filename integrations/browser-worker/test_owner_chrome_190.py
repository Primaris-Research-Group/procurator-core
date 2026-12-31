"""1.9.0 (web 0.58.1, Dec 15): the owner's Chrome mode. In the profiles the owner names AT THE COMPUTER, Chrome itself may be
signed in to his Google account and Chrome's own password manager and passkeys stay on. Everywhere else the 1.7.2 rule holds."""
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


def load(home):
    os.environ['PROCURATOR_BROWSER_HOME'] = home
    spec = importlib.util.spec_from_file_location('bw_owner_chrome', HERE / 'browser_worker.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class OwnerChromeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.w = load(self.tmp.name)
        self.cfg = Path(self.tmp.name, 'config.json')
        self.cfg.write_text(json.dumps({'relay': ['true'], 'chrome': '/bin/false', 'node': 'node', 'runner': 'x', 'playwright': 'x', 'profiles': {}}))

    def tearDown(self):
        self.tmp.cleanup(); os.environ.pop('PROCURATOR_BROWSER_HOME', None)

    def prefs(self, d):
        return json.loads(Path(d, 'Default', 'Preferences').read_text())

    def run_cmd(self, argv, answer='yes'):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = self.w.cmd_owner_chrome(argv, ask=lambda q: answer)
        return rc, out.getvalue()

    def test_off_by_default_and_the_1_7_2_rule_is_unchanged(self):
        self.assertFalse(self.w.owner_chrome('procurator'))
        d = os.path.join(self.tmp.name, 'profiles', 'procurator')
        self.assertIsNone(self.w.keep_session(d))
        p = self.prefs(d)
        self.assertIs(p['credentials_enable_service'], False); self.assertIs(p['profile']['password_manager_enabled'], False)
        self.assertIs(p['signin']['allowed'], False)

    def test_a_named_profile_gets_chromes_sign_in_and_password_manager_back_and_keeps_everything_else(self):
        d = os.path.join(self.tmp.name, 'profiles', 'procurator')
        self.w.keep_session(d)                                              # as every profile is today: all off
        before = self.prefs(d)
        before['account_info'] = [{'email': 'owner@example.com'}]; before['keep'] = {'a': 1}
        before['google'] = {'services': {'account_id': '1234'}}
        Path(d, 'Default', 'Preferences').write_text(json.dumps(before))
        self.assertEqual(self.w.keep_session(d, owner=True), 'owner_chrome')
        p = self.prefs(d)
        self.assertIs(p['credentials_enable_service'], True); self.assertIs(p['profile']['password_manager_enabled'], True)
        self.assertIs(p['signin']['allowed'], True); self.assertIs(p['signin']['allowed_on_next_startup'], True)
        self.assertIs(p['autofill']['profile_enabled'], False); self.assertIs(p['autofill']['credit_card_enabled'], False)   # sign-ins only
        self.assertEqual(p['account_info'], [{'email': 'owner@example.com'}], 'the signed-in account is not removed')
        self.assertEqual(p['keep'], {'a': 1}); self.assertEqual(p['session']['restore_on_startup'], 1)
        stamp = Path(d, 'Default', 'Preferences').stat().st_mtime_ns
        self.w.keep_session(d, owner=True)                                  # already as wanted: not rewritten
        self.assertEqual(Path(d, 'Default', 'Preferences').stat().st_mtime_ns, stamp)

    def test_turned_off_again_the_profile_goes_back_to_the_locked_rule_and_the_owner_is_told_to_sign_out(self):
        d = os.path.join(self.tmp.name, 'profiles', 'procurator'); os.makedirs(os.path.join(d, 'Default'))
        Path(d, 'Default', 'Preferences').write_text(json.dumps({'google': {'services': {'consented_to_sync': True}}}))
        self.w.keep_session(d, owner=True)
        self.assertEqual(self.w.keep_session(d), 'chrome_signed_in')         # still signed in to Chrome: said at every start
        p = self.prefs(d)
        self.assertIs(p['credentials_enable_service'], False); self.assertIs(p['profile']['password_manager_enabled'], False)

    def test_the_switch_is_set_at_the_computer_with_a_typed_yes(self):
        rc, said = self.run_cmd(['status'])
        self.assertEqual(rc, 0); self.assertIn('off for every profile', said)
        rc, said = self.run_cmd(['on', 'procurator'], answer='y')            # anything but the word: nothing changes
        self.assertEqual(rc, 1); self.assertIn('NO approval on your phone', said); self.assertIn('Nothing changed', said)
        self.assertFalse(self.w.owner_chrome('procurator'))
        rc, said = self.run_cmd(['on', 'procurator'])
        self.assertEqual(rc, 0); self.assertTrue(self.w.owner_chrome('procurator'))
        self.assertFalse(self.w.owner_chrome('chatgpt-mirror'), 'only the profile he named')
        self.assertEqual(json.loads(self.cfg.read_text())['owner_chrome'], ['procurator'])
        self.assertEqual(oct(self.cfg.stat().st_mode & 0o777), '0o600')
        rc, said = self.run_cmd(['status']); self.assertIn('ON for: procurator', said)
        rc, said = self.run_cmd(['off', 'procurator'])
        self.assertEqual(rc, 0); self.assertFalse(self.w.owner_chrome('procurator')); self.assertIn('sign out of Chrome', said)
        for bad in (['on'], ['on', '../x'], ['maybe', 'procurator'], ['on', 'a', 'b']):
            self.assertEqual(self.run_cmd(bad)[0], 2, bad)

    def test_a_damaged_or_odd_setting_means_off(self):
        for value in ('procurator', {'procurator': True}, [['procurator']], None, 7):
            self.assertFalse(self.w.owner_chrome('procurator', {'owner_chrome': value}), value)
        self.assertTrue(self.w.owner_chrome('procurator', {'owner_chrome': ['procurator']}))
        self.assertFalse(self.w.owner_chrome('Procurator/..', {'owner_chrome': ['Procurator/..']}))
        self.cfg.write_text('not json')
        self.assertFalse(self.w.owner_chrome('procurator'))

    def test_no_job_from_the_droplet_can_set_it(self):
        self.run_cmd(['off', 'procurator'])
        worker = self.w.Worker(self.w.load_config())
        for job in ({'op': 'owner_chrome', 'profile': 'procurator', 'on': True}, {'op': 'config', 'owner_chrome': ['procurator']},
                    {'op': 'vault', 'action': 'owner_chrome', 'profile': 'procurator'}):
            try:
                worker.handle(dict(job, session_id='a' * 16))
            except Exception:
                pass
            self.assertFalse(self.w.owner_chrome('procurator'), job)
        self.assertNotIn('owner_chrome', json.loads(self.cfg.read_text()) or {})

    def test_at_start_the_named_profile_keeps_the_accounts_password_copy_and_the_log_says_the_mode_is_on(self):
        import sqlite3
        self.run_cmd(['on', 'procurator'])
        for profile in ('procurator', 'other'):
            d = os.path.join(self.tmp.name, 'profiles', profile, 'Default'); os.makedirs(d)
            db = sqlite3.connect(os.path.join(d, self.w.ACCOUNT_STORE))
            db.execute('CREATE TABLE logins(origin_url TEXT, username_value TEXT, password_value BLOB, blacklisted_by_user INTEGER)')
            db.execute("INSERT INTO logins VALUES('https://a.example/','u',x'00',0)"); db.commit(); db.close()
        said = []
        with mock.patch.object(self.w, 'log', said.append), mock.patch.object(self.w, 'reap_orphans', lambda *a: None), \
             mock.patch.object(self.w.subprocess, 'Popen', side_effect=RuntimeError('no chrome in this test')):
            mgr = self.w.Worker(self.w.load_config()).chrome
            for profile in ('procurator', 'other'):
                with self.assertRaises(Exception):
                    mgr.launch('s' * 16, profile, visible=True)
        base = os.path.join(self.tmp.name, 'profiles')
        self.assertTrue(os.path.exists(os.path.join(base, 'procurator', 'Default', self.w.ACCOUNT_STORE)), 'kept in the owner\'s Chrome profile')
        self.assertFalse(os.path.exists(os.path.join(base, 'other', 'Default', self.w.ACCOUNT_STORE)), 'removed everywhere else, as since 1.7.5')
        self.assertTrue(any('profile procurator' in m and 'owner\'s Chrome mode is ON' in m for m in said), said)
        self.assertFalse(any('profile other' in m and 'Chrome mode is ON' in m for m in said), said)


class SwitchesAtTheComputer(OwnerChromeTests):
    """1.9.9: software WebGL (iCloud Notes on a PC), and the file that wins over a running worker's old copy of the settings."""
    def say(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = self.w.cmd_webgl(list(argv))
        return rc, out.getvalue()

    def test_webgl_is_off_until_it_is_switched_on_here(self):
        self.w.MAC = False
        self.assertFalse(self.w.webgl_on())
        self.assertEqual(self.say('on')[0], 0); self.assertTrue(self.w.webgl_on()); self.assertIn('ON', self.say('status')[1])
        self.say('off'); self.assertFalse(self.w.webgl_on()); self.assertNotIn('webgl', json.loads(self.cfg.read_text()))
        self.assertEqual(self.say('maybe')[0], 2)
        self.w.MAC = True
        self.assertIn('Nothing to do', self.say('on')[1]); self.assertNotIn('webgl', json.loads(self.cfg.read_text()))

    def test_chrome_starts_with_it_only_then(self):
        self.w.MAC = False
        seen = []
        class Gone(Exception):
            pass
        def popen(args, **k):
            seen.append(args); raise Gone()
        real, self.w.subprocess.Popen = self.w.subprocess.Popen, popen
        try:
            for on in (False, True):
                if on:
                    self.say('on')
                with self.assertRaises(Gone):
                    self.w.Chrome(json.loads(self.cfg.read_text())).launch('ab' * 8, 'procurator')
        finally:
            self.w.subprocess.Popen = real
        self.assertEqual([[f in a for f in self.w.WEBGL_FLAGS] for a in seen], [[False] * 3, [True] * 3])

    def test_a_running_worker_does_not_undo_a_switch(self):
        running = self.w.load_config(); running['owner_chrome'] = ['procurator']; self.w.save_config(running)
        self.run_cmd(['off', 'procurator'])
        c = json.loads(self.cfg.read_text()); c['webgl'] = True; self.cfg.write_text(json.dumps(c))
        running['profiles']['procurator'] = {'ready': True}
        self.w.save_running(running)
        c = json.loads(self.cfg.read_text())
        self.assertEqual((c.get('owner_chrome') or [], c['webgl'], c['profiles']), ([], True, {'procurator': {'ready': True}}))

for _n in [n for n in dir(OwnerChromeTests) if n.startswith('test_')]:
    setattr(SwitchesAtTheComputer, _n, None)


if __name__ == '__main__':
    unittest.main()
