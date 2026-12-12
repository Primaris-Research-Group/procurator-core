"""0.57.4 Install Manager: the setup guide's modules, read from a fake box laid out as bin/install.sh lays out a real one."""
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import setup_guide as G

KEY = 'sk-ant-api03-' + 'S3CR3T' * 8
TOKEN = '123456789:' + 'B' * 35


class Box:
    """A box on disk: install dir, instance file, web state, voice state, authorized_keys."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = Path(self.tmp.name)
        self.install, self.web, self.voice, self.vhttp = r / 'opt', r / 'web', r / 'voice', r / 'vhttp'
        for d in (self.install / 'config', self.install / 'state' / 'procurator-admin', self.install / 'integrations' / 'web-plugin',
                  self.install / 'integrations' / 'browser-worker', self.web / 'lanes', self.voice, self.vhttp):
            d.mkdir(parents=True, exist_ok=True)
        (self.install / 'integrations' / 'web-plugin' / 'package.json').write_text('{"version": "0.57.4"}')
        (self.install / 'integrations' / 'browser-worker' / 'browser_worker.py').write_text("VERSION = '1.8.0'   # test\n")
        self.instance = r / 'instance.env'
        self.auth = r / 'authorized_keys'
        self.env = {'PROCURATOR_INSTALL_DIR': str(self.install), 'PROCURATOR_INSTANCE_ENV': str(self.instance), 'PROCURATOR_WEB_STATE': str(self.web),
                    'PROCURATOR_VOICE_STATE': str(self.voice), 'PROCURATOR_VOICE_HTTP_STATE': str(self.vhttp), 'PROCURATOR_AUTHORIZED_KEYS': str(self.auth),
                    'PROCURATOR_OWNER_FILE': str(self.install / 'config' / 'owner.json'), 'PROCURATOR_ADMIN_STATE': str(self.install / 'state' / 'procurator-admin')}
        self.patch = mock.patch.dict(os.environ, self.env)
        self.patch.start()
        # setup_core reads instance.env at a fixed path; point it here too
        import setup_core
        self.sc = mock.patch.object(setup_core, 'STATE_WEB', self.web), mock.patch.object(setup_core, 'STATE_VOICE', self.voice)
        for p in self.sc:
            p.start()

    def close(self):
        for p in self.sc:
            p.stop()
        self.patch.stop()
        self.tmp.cleanup()

    # --- states
    def installed(self, domain='203-0-113-10.sslip.io', **extra):
        lines = ['DOMAIN=' + domain, 'INSTALL_DIR=' + str(self.install), 'RELEASE=0.57.4'] + ['%s=%s' % kv for kv in extra.items()]
        self.instance.write_text('\n'.join(lines) + '\n')

    def keys(self, model=True, bot=True):
        env = []
        if model:
            env.append('ANTHROPIC_API_KEY=' + KEY)
        if bot:
            env.append('TELEGRAM_BOT_TOKEN=' + TOKEN)
        (self.install / '.env').write_text('\n'.join(env) + '\n')

    def owner(self, **kw):
        d = {'schema': 2, 'channels': [{'type': 'telegram', 'id': '555000111', 'primary': True}]}
        d.update(kw)
        (self.install / 'config' / 'owner.json').write_text(json.dumps(d))

    def passkey(self, n=1, codes=8):
        db = sqlite3.connect(self.web / 'dashboard.sqlite3')
        db.executescript('CREATE TABLE IF NOT EXISTS passkeys(cred_id TEXT PRIMARY KEY,public_key TEXT,alg INTEGER,sign_count INTEGER,label TEXT,created REAL,last_used REAL,revoked REAL);'
                         'CREATE TABLE IF NOT EXISTS recovery_codes(hash TEXT PRIMARY KEY,created REAL,used REAL);')
        for i in range(n):
            db.execute('INSERT INTO passkeys VALUES(?,?,?,?,?,?,?,?)', ('c%d' % i, 'pk', -7, 0, 'Phone %d' % i, time.time() - 86400, None, None))
        for i in range(codes):
            db.execute('INSERT INTO recovery_codes VALUES(?,?,?)', ('h%d' % i, time.time(), None))
        db.commit()
        db.close()

    def machine(self, name, label, online=True, version='1.8.0'):
        d = self.web / 'lanes' / name
        d.mkdir(parents=True, exist_ok=True)
        seen = (time.time() - (10 if online else 7200)) * 1000
        (d / 'hello.json').write_text(json.dumps({'name': name, 'label': label, 'version': version, 'seen_at': seen}))

    def vault(self, paired=(), entries=(), sealed=()):
        db = sqlite3.connect(self.web / 'vault.sqlite3')
        db.executescript('CREATE TABLE IF NOT EXISTS machines(name TEXT PRIMARY KEY,public_key TEXT,fingerprint TEXT,state TEXT,paired REAL,cred_id TEXT);'
                         'CREATE TABLE IF NOT EXISTS entries(id TEXT PRIMARY KEY,site TEXT UNIQUE,label TEXT,origins TEXT,login_url TEXT,mode TEXT,created REAL,updated REAL,fails INTEGER DEFAULT 0,locked REAL);'
                         'CREATE TABLE IF NOT EXISTS sealed(entry TEXT,machine TEXT,blob TEXT,sha TEXT,PRIMARY KEY(entry,machine));')
        for m in paired:
            db.execute("INSERT OR REPLACE INTO machines VALUES(?,?,?,'paired',?,?)", (m, 'k', 'f', time.time(), 'c0'))
        for e in entries:
            db.execute("INSERT OR REPLACE INTO entries(id,site,mode) VALUES(?,?,'stored')", (e, e + '.example'))
        for e, m in sealed:
            db.execute('INSERT OR REPLACE INTO sealed VALUES(?,?,?,?)', (e, m, 'BLOB', 'sha'))
        db.commit()
        db.close()

    def rows(self, live=None, tests=False):
        return {r['id']: r for r in G.guide(G.Facts(live=live or {}), run_tests=tests)}


class GuideTest(unittest.TestCase):
    def setUp(self):
        self.box = Box()

    def tearDown(self):
        self.box.close()

    def test_fresh_box_points_to_the_installer_and_waits_downstream(self):
        r = self.box.rows()
        self.assertEqual(r['server']['status'], 'todo')
        self.assertEqual(r['model']['status'], 'todo')
        self.assertIn('setup-link', r['model']['next']['command'])
        self.assertEqual(r['vault']['status'], 'waiting')
        self.assertEqual(r['voicemail']['status'], 'waiting')
        self.assertEqual(r['household']['status'], 'n/a')
        c = G.counts(list(r.values()))
        self.assertEqual(c['next'], 'server')

    def test_core_set_up_then_computer_is_next(self):
        b = self.box
        b.installed(); b.keys(); b.owner(short_name='Alex', timezone='America/Chicago', city='Austin'); b.passkey()
        r = b.rows()
        for m in ('server', 'model', 'chat', 'passkey', 'about'):
            self.assertEqual(r[m]['status'], 'done', (m, r[m]))
        self.assertIn('Alex', r['about']['summary'])
        self.assertEqual(r['computer']['status'], 'todo')
        self.assertEqual(G.counts(list(r.values()))['next'], 'computer')

    def test_welcome_pending_points_to_telegram(self):
        b = self.box
        b.installed(); b.keys(); b.owner()
        (b.install / 'state' / 'procurator-admin' / 'welcome.json').write_text('{"status": "pending"}')
        r = b.rows()['about']
        self.assertEqual(r['status'], 'todo')
        self.assertEqual(r['next']['telegram'], '/welcome')

    def test_no_recovery_codes_is_attention(self):
        b = self.box
        b.installed(); b.keys(); b.owner(); b.passkey(codes=0)
        self.assertEqual(b.rows()['passkey']['status'], 'attention')

    def test_dec8_member_pc_lane_without_vault_pairing_is_named(self):
        """The Dec 8 case: the PC had a browser lane but no vault pairing, and nothing said so (triage P2)."""
        b = self.box
        b.installed(); b.keys(); b.owner(); b.passkey()
        b.machine('mac', 'Rebeca Mac'); b.machine('pc', 'LaCompu')
        b.vault(paired=['mac'])
        r = b.rows()['vault']
        self.assertEqual(r['status'], 'attention')
        self.assertIn('LaCompu', r['summary'])
        self.assertIn('not on', r['summary'])

    def test_logins_not_sealed_for_every_machine(self):
        b = self.box
        b.installed(); b.keys(); b.owner(); b.passkey()
        b.machine('mac', 'Mac'); b.machine('pc', 'PC')
        b.vault(paired=['mac', 'pc'], entries=['a', 'b', 'c'], sealed=[('a', 'mac'), ('b', 'mac'), ('c', 'mac'), ('a', 'pc')])
        r = b.rows()['passwords']
        self.assertEqual(r['status'], 'attention')
        self.assertIn('2 not on pc', r['summary'])
        b.vault(sealed=[('b', 'pc'), ('c', 'pc')])
        self.assertEqual(b.rows()['passwords']['status'], 'done')

    def test_older_worker_and_all_offline(self):
        b = self.box
        b.installed(); b.keys(); b.owner(); b.passkey()
        b.machine('mac', 'Mac', version='1.7.27')
        r = b.rows()['computer']
        self.assertEqual(r['status'], 'attention')
        self.assertIn('older browser worker', r['summary'])
        b.machine('mac', 'Mac', online=False)
        self.assertIn('No computer is online', b.rows()['computer']['summary'])

    def test_blocked_port_587_without_google_send(self):
        b = self.box
        b.installed(SMTP_OUT='blocked'); b.keys(); b.owner()
        mail = {'accounts': {'gmail': 'pat@gmail.com'}, 'gmail_send_authorized': False}
        r = b.rows(live={'mail_status': lambda: mail})['email']
        self.assertEqual(r['status'], 'attention')
        self.assertIn('587', r['summary'])
        mail['gmail_send_authorized'] = True
        self.assertEqual(b.rows(live={'mail_status': lambda: mail})['email']['status'], 'done')

    def test_email_row_reads_the_account_tests(self):
        # 0.57.4 (D1): a failed Test read or Test send needs attention; passed tests are named; untested accounts still count.
        b = self.box
        b.installed(); b.keys(); b.owner()
        import accounts
        s = accounts.Accounts(b.web / 'accounts.sqlite3', b.web / 'secrets')
        s.probes.update({'imap': lambda *a: {'ok': True, 'messages': 1}, 'smtp': lambda *a, **k: {'ok': True}, 'caldav': lambda *a: {'ok': True}, 'carddav': lambda *a: {'ok': True},
                         'read': lambda *a: {'ok': True, 'messages': 1, 'subjects': []}})
        a = s.connect('gmail', 'pat@gmail.com', 'abcdefghijklmnop')
        live = {'mail_status': lambda: {'accounts': {}}}
        self.assertEqual(b.rows(live=live)['email']['status'], 'done')
        s.test_read(a['id'])
        self.assertIn('pat@gmail.com read', b.rows(live=live)['email']['summary'])
        s.probes['smtp'] = lambda *a, **k: {'ok': False, 'error': 'refused'}
        s.test_send(a['id'])
        r = b.rows(live=live)['email']
        self.assertEqual(r['status'], 'attention'); self.assertIn('pat@gmail.com send', r['summary'])

    def test_voicemail_needs_a_forwarded_call(self):
        b = self.box
        b.installed(PROCURATOR_VOICE_LINE='+15555550100'); b.keys(); b.owner()
        (b.voice / 'twilio.json').write_text('{}')
        self.assertEqual(b.rows()['voicemail']['status'], 'optional')
        (b.vhttp / 'settings.json').write_text('{"receptionEnabled": true}')
        self.assertEqual(b.rows()['voicemail']['status'], 'attention')
        d = b.install / 'state' / 'voice-calls' / 'voicemail'
        d.mkdir(parents=True)
        (d / ('a' * 8 + '-0000-0000-0000-' + 'b' * 12 + '.json')).write_text('{}')
        self.assertEqual(b.rows()['voicemail']['status'], 'done')
        self.assertIn('0100', b.rows()['phone']['summary'])

    def test_household(self):
        b = self.box
        b.installed(HOUSEHOLD='1'); b.keys(); b.owner()
        b.auth.write_text('restrict,command="/usr/bin/python3 /x/build-relay.py --browser mac" ssh-ed25519 AAAA procurator-browser-mac\n')
        self.assertEqual(b.rows()['household']['status'], 'todo')
        b.auth.write_text(b.auth.read_text() + 'ssh-ed25519 BBBB admin@macbook\n')
        r = b.rows()['household']
        self.assertEqual(r['status'], 'done')
        self.assertIn('admin@macbook', r['summary'])

    def test_live_tests_run_only_when_asked_and_failures_turn_attention(self):
        b = self.box
        b.installed(); b.keys(); b.owner()
        import setup_core
        with mock.patch.object(setup_core, 'verify_anthropic', side_effect=setup_core.SetupError('Anthropic did not accept that key.')), \
             mock.patch.object(setup_core, 'verify_bot', return_value={'username': 'alexbot'}), \
             mock.patch.object(G, '_server_test', return_value=(True, 'ok')):
            self.assertNotIn('test', b.rows()['model'])
            r = b.rows(tests=True)
        self.assertEqual(r['model']['status'], 'attention')
        self.assertEqual(r['model']['test']['text'], 'Anthropic did not accept that key.')
        self.assertIn('connect-accounts.py', r['model']['test']['repair'])
        self.assertTrue(r['chat']['test']['ok'])

    def test_no_secret_in_any_view(self):
        b = self.box
        b.installed(); b.keys(); b.owner(); b.passkey()
        rows = G.guide(G.Facts())
        for blob in (json.dumps(rows), G.model_view(rows), G.text_view(rows, verbose=True)):
            self.assertNotIn('S3CR3T', blob)
            self.assertNotIn(TOKEN.split(':')[1], blob)

    def test_broken_module_does_not_take_the_guide_down(self):
        bad = G.Module('broken', 'Broken', 'optional', lambda f: 1 / 0)
        rows = G.guide(G.Facts(), modules=G.load_modules() + [bad])
        r = [x for x in rows if x['id'] == 'broken'][0]
        self.assertEqual(r['status'], 'attention')
        self.assertIn('ZeroDivisionError', r['summary'])

    def test_a_layer_adds_a_module_by_file(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'workbench.py').write_text(
                "from setup_guide import Module\n"
                "MODULES = [Module('workbench', 'Workbench droplet', 'recommended', lambda f: {'status': 'todo', 'summary': 'not added'}, layer='x', order=200)]\n")
            mods = G.load_modules(d)
        self.assertEqual(mods[-1].id, 'workbench')
        self.assertEqual(mods[-1].layer, 'x')

    def test_broker_actions_are_owner_only(self):
        sg = G.SetupGuide()
        with self.assertRaises(ValueError):
            sg.call('setup_guide', {}, privileged=False)
        out = sg.call('setup_guide', {'view': 'model'}, privileged=True)
        self.assertIn('Server', out['text'])

    def test_console_doctor_exit_code(self):
        b = self.box
        with mock.patch('sys.stdout'):
            self.assertEqual(G.main(['status']), 0)
            with mock.patch.object(G, '_server_test', return_value=(True, 'ok')):
                self.assertEqual(G.main(['doctor']), 1)        # required parts missing


if __name__ == '__main__':
    unittest.main()
