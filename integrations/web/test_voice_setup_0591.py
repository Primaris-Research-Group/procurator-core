"""0.59.1: turning phone calls on for the first time (voice_setup.py). The settings it builds, the order of its steps, and that a
failure at any step leaves the server and Twilio as they were. The same steps were also run against the real OpenClaw 2026.10.9 and
its phone plugin while this was built; here the gateway is a fake, so the test needs nothing but Python."""
import copy
import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import api_keys as AK
import page_i18n
import phone_setup as PS
import setup_core as SC
import voice_setup as VS
from test_phone_setup_0574 import PN1, SID, TOKEN, FakeTwilio

REPO = Path(__file__).resolve().parents[2]
LINE, CELL = '+16145550101', '+16145550123'
KEY = 'sk-' + 'x' * 40
BASE = {'gateway': {'mode': 'local'}, 'agents': {'defaults': {'model': {'primary': 'openai/gpt-6.1-terra'}}, 'entries': {'main': {'name': 'main'}}},
        'plugins': {'load': {'paths': ['/opt/procurator/integrations/web-plugin', '/opt/procurator/integrations/mail-plugin']},
                    'entries': {'procurator-web': {'enabled': True}, 'procurator-mail': {'enabled': True}}},
        'tools': {'alsoAllow': ['mail_accounts'], 'deny': ['voice_call', 'web_search']}}


def build(current=BASE, owner=None):
    return VS.build(current, LINE, CELL, 'https://box.example.org', REPO, owner)


class Settings(unittest.TestCase):
    def test_a_new_server_gets_the_owner_servers_phone_settings(self):
        before = copy.deepcopy(BASE)
        c = build()
        self.assertEqual(BASE, before, 'the config handed in is not changed')
        self.assertEqual(VS.audit(c, LINE), [])
        v = c['plugins']['entries']['voice-call']['config']
        self.assertEqual((v['provider'], v['fromNumber'], v['publicUrl']), ('twilio', LINE, 'https://box.example.org/assistant/voice/webhook'))
        self.assertEqual(v['serve'], {'port': 3334, 'bind': '0.0.0.0', 'path': '/assistant/voice/webhook'})
        self.assertEqual((v['maxDurationSeconds'], v['maxConcurrentCalls'], v['inboundPolicy'], v['sessionScope']), (1510, 2, 'open', 'per-call'))
        self.assertEqual((v['realtime']['idleHangupMs'], v['realtime']['toolPolicy'], v['realtime']['providers']['openai']['vadThreshold']), (300000, 'owner', 0.6))
        self.assertNotIn('inboundSessionKey', v['reports'])
        self.assertEqual(v['reports']['summaryModel'], 'openai/gpt-6.1-terra')
        self.assertIn(v['reports']['summaryModel'], c['plugins']['entries']['voice-call']['subagent']['allowedModels'], 'or every call summary is refused')
        self.assertEqual(c['agents']['entries']['phone']['tools'], {'allow': ['phone_line_info', 'phone_press_keys']})
        self.assertEqual(c['tools']['deny'], ['voice_call', 'web_search'])
        self.assertTrue(set(VS.VOICE_TOOLS) <= set(c['tools']['alsoAllow']) and 'mail_accounts' in c['tools']['alsoAllow'])
        self.assertIn('phone_line_info', c['tools']['alsoAllow'], 'or the phone agent has no tool on an incoming call (the plugin gives it to that agent only)')
        self.assertEqual(c['plugins']['load']['paths'][-1], '/opt/procurator/integrations/voice-plugin')
        text = json.dumps(c)
        for secret in (SID, TOKEN, KEY):
            self.assertNotIn(secret, text)

    def test_again_changes_nothing_and_only_changed_parts_are_applied(self):
        c = build()
        self.assertEqual(build(c), c)
        self.assertEqual(VS.batch(c, c), [])
        self.assertEqual({x['path'] for x in VS.batch(BASE, c)},
                         {'plugins.load.paths', 'plugins.entries.procurator-voice', 'plugins.entries.voice-call', 'agents.entries.phone', 'tools.alsoAllow'})

    def test_the_greeting_follows_the_owners_language(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'owner.json'
            greet = lambda c: c['plugins']['entries']['voice-call']['config']['inboundGreeting']
            f.write_text(json.dumps({'short_name': 'Carla', 'pronoun': 'she', 'language': 'es'}))
            es = build(owner=f)
            self.assertTrue(greet(es).startswith('Hola, le atiende el asistente de inteligencia artificial de Carla.'))
            self.assertIn('continue in Spanish', es['plugins']['entries']['voice-call']['config']['realtime']['instructions'])
            f.write_text(json.dumps({'short_name': 'Carla', 'pronoun': 'she', 'language': 'en'}))
            en = build(owner=f)
            self.assertTrue(greet(en).startswith("Hi, you've reached Carla's AI assistant. She can't take your call"))
            self.assertEqual(greet(build(es, owner=f)), greet(en), 'a changed language changes a greeting we wrote')
            en['plugins']['entries']['voice-call']['config']['inboundGreeting'] = 'My own words.'
            self.assertEqual(greet(build(en, owner=f)), 'My own words.')

    def test_unsafe_settings_are_refused(self):
        c = build()
        c['agents']['entries']['phone']['tools']['allow'].append('mail_accounts')
        with self.assertRaises(VS.VoiceError):
            build(c)
        c = build()
        c['plugins']['entries']['voice-call']['config']['skipSignatureVerification'] = True
        self.assertEqual(VS.audit(c, LINE), ['Twilio\'s signature is not checked'])

    def test_the_installer_keeps_calls_on(self):
        spec = importlib.util.spec_from_file_location('cg_0591', REPO / 'bin' / 'configure-gateway.py')
        cg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cg)
        at = lambda items, p: next((i['value'] for i in items if i['path'] == p), None)
        off, on = cg.batch('UTC', existing=BASE), cg.batch('UTC', existing=build())
        self.assertFalse(any('voice-plugin' in p for p in at(off, 'plugins.load.paths')))
        self.assertTrue(any('voice-plugin' in p for p in at(on, 'plugins.load.paths')), 'running the installer again used to switch calls off')
        self.assertIsNone(at(on, 'plugins.entries.voice-call'), 'the phone settings themselves are left alone')
        self.assertIn('phone_prepare_call', at(on, 'tools.alsoAllow'))
        c = build()
        c['plugins']['entries']['voice-call']['enabled'] = False
        self.assertFalse(cg.voice_on(c) or VS.is_on(c), 'calls the owner turned off stay off')


class Declared(unittest.TestCase):
    def test_every_tool_a_plugin_declares_is_in_the_connector_policy(self):
        """phone_line_info was in no manifest, so the deny-by-default gate refused it on every call."""
        policy = (REPO / 'integrations/web-plugin/connector-policy.json').read_text()
        for p in ('web-plugin', 'mail-plugin', 'voice-plugin'):
            tools = json.loads((REPO / 'integrations' / p / 'openclaw.plugin.json').read_text())['contracts']['tools']
            self.assertEqual([t for t in tools if '"%s"' % t not in policy], [], p)


class FakeServer:
    """Box.run for a server without docker or systemd: records each command, applies `config set`, and can fail at one step."""

    def __init__(self, root, fail=None):
        self.root, self.fail, self.commands, self.batches = root, fail, [], []
        self.backup = None                         # 0.59.3: the settings OpenClaw last started with (its own backup)
        self.recovering, self.recovers = False, 0  # True: it puts them back over a file that shrank to under half, and counts it

    def __call__(self, cmd, timeout=300):
        s = ' '.join(map(str, cmd))
        self.commands.append(s)
        if self.fail and self.fail in s:
            self.fail = None                       # once: the undo must be able to restart it
            raise subprocess.CalledProcessError(1, cmd, 'boom', '')
        out = 'abc' if ' ps ' in s else ''
        if 'plugins install' in s:
            d = self.root / 'state/npm/projects/openclaw-voice-call-1/node_modules/@openclaw/voice-call'
            d.mkdir(parents=True)
            (d / 'package.json').write_text('{"version":"2026.10.9"}')
        if 'config set' in s:
            items = json.loads((self.root / 'state' / s.rsplit('/', 1)[1]).read_text())
            if not items:                          # OpenClaw 2026.10.9, word for word
                raise subprocess.CalledProcessError(1, cmd, '--batch-file must contain at least one config update.', '')
            self.batches.append(items)
            p = self.root / 'state/openclaw.json'
            c = json.loads(p.read_text())
            for it in items:
                at = c
                *path, last = it['path'].split('.')
                for k in path:
                    at = at.setdefault(k, {})
                at[last] = it['value']
            p.write_text(json.dumps(c))
        if ' up ' in s:                            # a start: "Config auto-restored from backup (size-drop-vs-last-good)"
            p = self.root / 'state/openclaw.json'
            if self.recovering and self.backup and len(p.read_text()) < len(self.backup) // 2:
                p.write_text(self.backup)
                self.recovers += 1
            self.backup = p.read_text()
        return subprocess.CompletedProcess(cmd, 0, out, '')


class Run(unittest.TestCase):
    def server(self, fail=None, probe=lambda url: 401, voice=(0, '{"passed":true,"audioBytes":900}')):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name) / 'install'
        (root / 'state').mkdir(parents=True)
        (root / 'config').mkdir()
        (root / 'bin').symlink_to(REPO / 'bin')
        (root / 'integrations').symlink_to(REPO / 'integrations')
        (root / 'state/openclaw.json').write_text(json.dumps(BASE))
        (root / '.env').write_text('OPENCLAW_IMAGE=ghcr.io/openclaw/openclaw:2026.10.9\n')
        (root / 'config/owner.json').write_text(json.dumps({'language': 'es', 'channels': [{'type': 'telegram', 'id': '55501'}]}))
        inst = Path(t.name) / 'instance.env'
        inst.write_text('PROCURATOR_PUBLIC_BASE=https://box.example.org\n')
        for name in ('STATE_VOICE', 'STATE_WEB', 'INSTANCE_ENV'):
            p = mock.patch.object(SC, name, {'STATE_VOICE': Path(t.name) / 'voice', 'STATE_WEB': Path(t.name) / 'web', 'INSTANCE_ENV': inst}[name])
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {'PROCURATOR_VOICE_HTTP_STATE': str(Path(t.name) / 'bridge')})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop('PROCURATOR_OWNER_FILE', None)
        run, tw = FakeServer(root, fail), FakeTwilio()
        PS.connect(SID, TOKEN, state=SC.STATE_VOICE, opener=tw)
        AK.env_set(SC.STATE_VOICE / 'gateway.env', 'OPENAI_API_KEY', KEY)
        h = VS.Host(SC.Box(root, run=run), opener=tw, probe=probe, sleep=lambda s: None)
        h.docker_node = lambda script, stdin='', args=(), timeout=60: voice if 'realtime?model=' in script else (1, '')
        return h, run, tw

    @staticmethod
    def files(h):
        return {n: (p.read_text(), oct(p.stat().st_mode & 0o777)) if p.exists() else None for n, p in h.tracked().items()}

    def test_on(self):
        h, run, tw = self.server()
        r = VS.activate(h, None, '(614) 555-0123')
        self.assertEqual(r['line'], LINE)
        self.assertEqual(tw.numbers[PN1]['voice_url'], 'https://box.example.org/assistant/voice/webhook')
        self.assertTrue(VS.is_on(h.read_config()))
        env = SC.read_env(h.voice / 'gateway.env')
        self.assertEqual((env['TWILIO_ACCOUNT_SID'], env['TWILIO_AUTH_TOKEN'], env['OPENAI_API_KEY']), (SID, TOKEN, KEY))
        self.assertEqual((h.voice / 'gateway.env').stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads((h.phone / 'settings.json').read_text()), {'testNumber': CELL, 'maxDurationSeconds': 60, 'voiceMode': 'openai-realtime'})
        b = json.loads((h.bridge / 'settings.json').read_text())
        self.assertEqual((b['testNumber'], b['fromNumber'], b['receptionEnabled'], b['language']), (CELL, LINE, True, 'es'))
        self.assertTrue((h.bridge / 'admissions').is_dir())
        self.assertEqual(SC.read_env(h.instance)['PROCURATOR_VOICE_LINE'], LINE)
        self.assertEqual([c for c in run.commands if 'plugins install' in c][0].split('install ')[1], '@openclaw/voice-call@2026.10.9 --pin --no-enable')
        for s in run.commands + [h.progress_file.read_text()]:
            for secret in (TOKEN, KEY):
                self.assertNotIn(secret, s)
        self.assertEqual(VS.status(web=SC.STATE_WEB, root=h.root)['state'], 'on')
        self.assertIn('not applied', VS.status(web=SC.STATE_WEB, root=h.root)['note'], 'the end-of-call fix did not know this (empty) plugin, and the page says so')

    def test_a_failure_at_any_step_puts_everything_back(self):
        cases = {'plugin': dict(fail='plugins install'), 'settings': dict(fail='config set'), 'restart': dict(fail='--force-recreate'),
                 'bridge': dict(fail='systemctl restart'), 'verify': dict(probe=lambda url: 502), 'open to anyone': dict(probe=lambda url: 200),
                 'public address': dict(probe=lambda url: 401 if '127.0.0.1' in url else 'no answer')}
        for name, kw in cases.items():
            with self.subTest(name):
                h, run, tw = self.server(**kw)
                before, twilio = self.files(h), copy.deepcopy(tw.numbers)
                with self.assertRaises(VS.VoiceError):
                    VS.activate(h, LINE, CELL)
                self.assertEqual(self.files(h), before)
                self.assertEqual(tw.numbers, twilio, 'Twilio is untouched')
                self.assertFalse([c for c in tw.calls if c[0] == 'POST'])
                s = VS.status(web=SC.STATE_WEB, root=h.root)
                self.assertEqual(s['state'], 'off')
                self.assertTrue(s['error'].endswith('Everything is back as it was.'), s)

    def test_problems_found_before_anything_changes(self):
        def trial(h, tw): tw.trial = True
        def other(h, tw): tw.numbers[PN1]['voice_url'] = 'https://other.example.org/assistant/voice/webhook'
        def app(h, tw): tw.numbers[PN1]['voice_application_sid'] = 'AP1'
        def token(h, tw): tw.fail_auth = True
        def nokey(h, tw): AK.env_set(h.voice / 'gateway.env', 'OPENAI_API_KEY', None)
        def busy(h, tw):
            h.phone.mkdir(); (h.phone / 'tests.json').write_text('{"records":[{"status":"initiated"}]}')
        def unpaired(h, tw): h.box.owner_file.write_text('{}')
        say = lambda e: dict(voice=(1, json.dumps({'passed': False, 'audioBytes': 0, 'error': e})))
        for name, change, kw, cell, words in [
                ('trial', trial, {}, CELL, 'trial account'), ('another server', other, {}, CELL, 'other.example.org'), ('app', app, {}, CELL, 'app or trunk'),
                ('wrong token', token, {}, CELL, 'did not accept'), ('no key', nokey, {}, CELL, 'no OpenAI key'), ('busy', busy, {}, CELL, 'in progress'),
                ('unpaired', unpaired, {}, CELL, 'Pair Telegram'), ('cell', lambda h, tw: 0, {}, '555-0123', 'own cell'), ('own line', lambda h, tw: 0, {}, LINE, 'own number'),
                ('no credit', lambda h, tw: 0, say('insufficient_quota'), CELL, 'no credit'), ('bad key', lambda h, tw: 0, say('http_401'), CELL, 'did not accept'),
                ('no access', lambda h, tw: 0, say('model_not_found'), CELL, 'cannot use the realtime voice'), ('no answer', lambda h, tw: 0, say('timeout'), CELL, 'did not answer')]:
            with self.subTest(name):
                h, run, tw = self.server(**kw)
                change(h, tw)
                before = self.files(h)
                with self.assertRaisesRegex(VS.VoiceError if name != 'wrong token' else PS.PhoneError, words):
                    VS.activate(h, LINE, cell)
                self.assertEqual(self.files(h), before)
                self.assertFalse([c for c in run.commands if 'install' in c or 'config set' in c or ' up ' in c])
        h, run, tw = self.server()
        other(h, tw)
        self.assertEqual(VS.activate(h, LINE, CELL, takeover=True)['line'], LINE, '"Move it here" takes the number over')

    def test_off_gives_the_number_back(self):
        h, run, tw = self.server()
        VS.activate(h, LINE, CELL)
        VS.deactivate(h)
        self.assertEqual(tw.numbers[PN1]['voice_url'], 'https://demo.twilio.com/welcome/voice/')
        self.assertFalse(VS.is_on(h.read_config()))
        self.assertIn('systemctl stop procurator-voice-http.service', run.commands)
        self.assertEqual(VS.status(web=SC.STATE_WEB, root=h.root), {'state': 'off', 'orders': True, 'both': True})
        VS.activate(h, LINE, CELL)
        self.assertTrue(VS.is_on(h.read_config()), 'and on again')

    def test_the_page_starts_it_on_its_own_and_only_once(self):
        h, run, tw = self.server()
        step = lambda a, **kw: SC.phone_step({'action': a, **kw}, h.box, opener=tw, probe=h._probe)
        self.assertEqual(step('phone_choose', number=LINE), {'number': LINE})
        self.assertEqual(tw.numbers[PN1]['voice_url'], 'https://demo.twilio.com/welcome/voice/', 'choosing changes nothing at Twilio')
        with self.assertRaisesRegex(SC.SetupError, 'own cell'):
            step('phone_on', cell='12')
        self.assertEqual(step('phone_on', cell='614 555 0123'), {'state': 'working'})
        cmd = [c for c in run.commands if c.startswith('systemd-run')]
        self.assertEqual(len(cmd), 1)
        self.assertIn('voice_setup.py on --cell %s --number %s' % (CELL, LINE), cmd[0])
        with self.assertRaisesRegex(SC.SetupError, 'already being set up'):
            step('phone_on', cell=CELL)
        self.assertEqual(VS.status(web=SC.STATE_WEB, root=h.root)['state'], 'working')
        late = VS.status(web=SC.STATE_WEB, root=h.root, now=lambda: h.now() + VS.STALE_AFTER + 1)
        self.assertIn('did not finish', late['error'], 'a run cut off by a restart does not lock the page')

    # 0.59.1: orders by phone and the greeting in both languages
    def test_the_switches_are_on_and_change_without_a_restart(self):
        h, run, tw = self.server()
        with self.assertRaisesRegex(SC.SetupError, 'Turn on calls first'):
            SC.phone_step({'action': 'phone_options', 'orders': False}, h.box, opener=tw, probe=h._probe)
        VS.activate(h, LINE, CELL)
        self.assertEqual(VS.options(h.root), {'orders': True, 'both': True})
        self.assertIn('phone_call_me', h.read_config()['tools']['alsoAllow'])
        n = len(run.commands)
        out = SC.phone_step({'action': 'phone_options', 'orders': False}, h.box, opener=tw, probe=h._probe)
        self.assertEqual(out, {'orders': False, 'both': True})
        self.assertEqual(run.commands[n:], ['systemctl restart procurator-voice-http.service'], 'only the small call bridge')
        phone, bridge = h.phone / 'settings.json', h.bridge / 'settings.json'
        self.assertIs(json.loads(phone.read_text())['ownerOrders'], False)
        self.assertIs(json.loads(bridge.read_text())['ownerOrders'], False)
        self.assertEqual(phone.stat().st_mode & 0o777, 0o600)
        n = len(run.commands)
        self.assertEqual(VS.set_options(h, both=False), {'orders': False, 'both': False})
        self.assertEqual(run.commands[n:], [])
        self.assertEqual(json.loads(phone.read_text())['testNumber'], CELL)
        VS.activate(h, LINE, CELL)
        self.assertEqual(VS.options(h.root), {'orders': False, 'both': False}, 'turning calls on again keeps the choices')

    def test_a_call_with_the_owner_holds_back_a_restart(self):
        h, run, tw = self.server()
        VS.activate(h, LINE, CELL)
        f = h.phone / 'owner-calls.json'
        now = time.time()
        for calls, open_ in (([{'status': 'active', 'at': now * 1000}], True), ([{'status': 'ended', 'at': now * 1000}], False),
                             ([{'status': 'active', 'at': (now - 4000) * 1000}], False), ('broken', False)):
            f.write_text(json.dumps({'calls': calls}))
            self.assertEqual(SC.owner_call_open(h.root), open_, calls)
            self.assertEqual(h.call_open(), open_, calls)

    def test_reports_in_the_owners_language(self):
        """OpenClaw writes its own call report in English only; for a Spanish owner PROCURATOR's goes out instead."""
        for lang, on in (('en', True), ('es', False)):
            h, run, tw = self.server()
            o = json.loads(Path(h.box.owner_file).read_text()); o['language'] = lang; Path(h.box.owner_file).write_text(json.dumps(o))
            VS.activate(h, LINE, CELL)
            self.assertIs(h.read_config()['plugins']['entries']['voice-call']['config']['reports']['enabled'], on, lang)


class Words(unittest.TestCase):
    def test_every_step_and_problem_has_spanish(self):
        cat = page_i18n.pages('es')
        for s in VS.STEPS.values():
            self.assertIsNotNone(cat.phrase(s), s)
        h = 'Everything is back as it was.'
        for s in ('This server has no public https address yet, and Twilio needs one. Run the installer again with --domain.',
                  '(614) 555-0101 is not on the connected Twilio account.', 'The phone service did not start on this server (answer: 502).',
                  'The phone service runs, but this server\'s public address does not reach it (answer: no answer).', h, 'Calls are off, as before.',
                  '(614) 555-0101 already answers for another PROCURATOR server (a.example.org). Turning it on here takes it away from that server. Use another number, or tick "Move it here".'):
            self.assertIsNotNone(cat.phrase(s), s)


if __name__ == '__main__':
    unittest.main()
