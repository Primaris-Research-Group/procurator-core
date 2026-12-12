"""0.57.5: Settings › API keys and owner facts on the dashboard (no terminal). Keys are checked with the provider (a fake opener
here), saved where the part that uses them reads them, and never shown back."""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path

import api_keys as K
import setup_core


class Resp(io.BytesIO):
    def __init__(self, status, body=b''):
        super().__init__(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_for(table, seen):
    def op(req, timeout=20):
        seen.append((req.full_url, dict(req.header_items())))
        for prefix, (code, body) in table.items():
            if req.full_url.startswith(prefix):
                if code >= 400:
                    raise urllib.error.HTTPError(req.full_url, code, 'x', {}, io.BytesIO(b''))
                return Resp(code, body)
        raise OSError('no route')
    return op


OPENAI = 'sk-proj-' + 'a' * 40


class Keys(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.state, self.install, self.voice = self.root / 'web', self.root / 'opt', self.root / 'voice'
        self.state.mkdir()
        self.applied = []

        def applier(action, payload):
            self.applied.append((action, payload))
            if action == 'key_save':
                return K.root_save(payload['name'], payload['value'], install=self.install, voice=self.voice)
            return {'ok': True}
        self.seen = []
        self.table = {}
        self.k = K.Keys(applier, state=self.state, install=self.install, voice=self.voice, opener=opener_for(self.table, self.seen), now=lambda: 1000)

    def test_openai_is_checked_then_saved_for_the_broker_and_the_gateway_and_needs_a_restart(self):
        self.table['https://api.openai.com/v1/models/gpt-realtime-2.1'] = (200, b'{"id":"gpt-realtime-2.1"}')
        out = self.k.save('openai', '  ' + OPENAI + '\n')
        self.assertIn('phone-call voice', out['message'])
        self.assertIn('Restart the assistant', out['message'])
        self.assertEqual((self.state / 'keys' / 'openai.key').read_text().strip(), OPENAI)
        self.assertIn('OPENAI_API_KEY=' + OPENAI, (self.voice / 'gateway.env').read_text())
        self.assertEqual(json.loads((self.voice / 'openai.json').read_text())['api_key'], OPENAI)
        for p in (self.state / 'keys' / 'openai.key', self.voice / 'gateway.env', self.voice / 'openai.json'):
            self.assertEqual(oct(p.stat().st_mode & 0o777), '0o600', p)
        st = self.k.status()
        self.assertTrue(next(x for x in st['keys'] if x['name'] == 'openai')['saved'])
        self.assertEqual(st['restart_pending']['keys'], ['openai'])
        self.assertNotIn(OPENAI, json.dumps(st))                       # never shown back
        self.assertEqual(self.seen[0][1].get('Authorization'), 'Bearer ' + OPENAI)

    def test_a_refused_key_is_not_saved_and_the_reason_is_given(self):
        self.table['https://api.openai.com/'] = (401, b'')
        with self.assertRaisesRegex(K.KeyError_, 'did not accept'):
            self.k.save('openai', OPENAI)
        self.assertFalse((self.state / 'keys' / 'openai.key').exists())
        self.assertEqual(self.applied, [])
        with self.assertRaisesRegex(K.KeyError_, 'does not look like'):
            self.k.save('openai', 'not-a-key')
        with self.assertRaisesRegex(K.KeyError_, 'Unknown'):
            self.k.save('anthropic', 'x' * 30)

    def test_a_key_without_realtime_access_still_works_for_chat(self):
        self.table['https://api.openai.com/v1/models/gpt-realtime-2.1'] = (404, b'')
        self.table['https://api.openai.com/v1/models'] = (200, b'{"data":[]}')
        self.assertIn('cannot use the phone-call voice', self.k.save('openai', OPENAI)['message'])

    def test_gemini_goes_to_the_broker_and_the_gateway_finnhub_to_the_assistants_key_folder(self):
        self.table['https://generativelanguage.googleapis.com/'] = (200, b'{}')
        self.k.save('gemini', 'AIza' + 'b' * 35)
        self.assertIn('GEMINI_API_KEY=AIza', (self.voice / 'gateway.env').read_text())
        self.table['https://finnhub.io/'] = (200, b'{"c":1}')
        self.k.save('finnhub', 'abcdef123456')
        p = self.install / 'state' / 'procurator-admin' / 'keys' / 'finnhub.key'
        self.assertEqual(p.read_text(), 'abcdef123456')
        self.assertEqual(self.k.pending()['keys'], ['gemini'])          # finnhub is read without a restart
        self.k.remove('finnhub')
        self.assertFalse(p.exists())
        self.k.remove('gemini')
        self.assertNotIn('GEMINI_API_KEY', (self.voice / 'gateway.env').read_text())

    def test_browserbase_and_simplefin(self):
        self.table['https://api.browserbase.com/'] = (200, b'[{"id":"p"}]')
        self.k.save('browserbase', 'bb_live_' + 'c' * 20)
        self.assertEqual((self.state / 'browserbase.env').read_text(), 'BROWSERBASE_API_KEY=bb_live_' + 'c' * 20 + '\n')
        import base64
        self.table['https://bridge.simplefin.org/claim/'] = (200, b'https://user:pass@bridge.simplefin.org/simplefin')
        self.k.save('simplefin', base64.b64encode(b'https://bridge.simplefin.org/claim/XYZ').decode())
        self.assertEqual((self.state / 'keys' / 'simplefin.key').read_text().strip(), 'https://user:pass@bridge.simplefin.org/simplefin')

    def test_the_gateway_env_keeps_other_lines(self):
        self.voice.mkdir()
        (self.voice / 'gateway.env').write_text('OTHER=1\nOPENAI_API_KEY=old\n')
        K.root_save('openai', OPENAI, install=self.install, voice=self.voice)
        self.assertEqual((self.voice / 'gateway.env').read_text(), 'OTHER=1\nOPENAI_API_KEY=%s\n' % OPENAI)
        with self.assertRaises(K.KeyError_):
            K.root_save('openai', 'sk-\nINJECT=1', install=self.install, voice=self.voice)


class Restart(unittest.TestCase):
    def box(self, call):
        cmds = []
        b = setup_core.Box(tempfile.mkdtemp(), run=lambda cmd, **kw: cmds.append(cmd))
        b.call_guard = lambda: call
        (b.root / 'compose.voice.yaml').write_text('x')
        return b, cmds

    def test_restart_runs_on_its_own_with_the_compose_files_and_is_refused_during_a_call(self):
        b, cmds = self.box(False)
        out = setup_core.apply_request({'action': 'gateway_restart'}, b)
        self.assertIn('restarting', out['message'])
        c = cmds[0]
        self.assertEqual(c[0], 'systemd-run')
        self.assertIn('--no-block', c)
        self.assertEqual(c[c.index('compose') + 1:c.index('up')], ['-f', 'compose.yaml', '-f', 'compose.voice.yaml'])
        self.assertIn('--force-recreate', c)
        b2, cmds2 = self.box(True)
        with self.assertRaisesRegex(setup_core.SetupError, 'phone call'):
            setup_core.apply_request({'action': 'gateway_restart'}, b2)
        self.assertEqual(cmds2, [])

    def test_key_save_through_the_applier(self):
        b, _ = self.box(False)
        with self.assertRaisesRegex(setup_core.SetupError, 'does not look like'):
            setup_core.apply_request({'action': 'key_save', 'name': 'openai', 'value': 'nope'}, b)


class Page(unittest.TestCase):
    def test_settings_cards_need_a_passkey_to_change_and_never_show_values(self):
        import dashboard_keys as DK
        import vault as OV
        d = Path(tempfile.mkdtemp())

        class P(DK.KeysViews):
            setup_applier = staticmethod(lambda a, p: {'ok': True})
            passkey = True

            def vault_can_act(self, sid):
                return self.passkey

            def need_passkey(self, sid):
                if not self.passkey:
                    raise PermissionError('This needs a passkey sign-in.')
        p = P()
        p.keys_init(d)
        (d / 'keys').mkdir()
        (d / 'keys' / 'duffel.key').write_text('duffel_test_SECRETVALUE1234567890\n')
        html = p.keys_card('s')
        self.assertIn('Check and save', html)
        self.assertNotIn('SECRETVALUE', html)
        self.assertIn('data-post="/keys/duffel/remove"', html)
        out = p.keys_api('POST', ['facts', 'set'], {'key': 'owner.phone', 'value': '404-555-0100'}, 's')
        self.assertIn('{{owner.phone}}', out['message'])
        self.assertEqual(OV.Vault(d).keys(), ['owner.phone'])
        self.assertNotIn('0100', p.facts_card('s'))
        with self.assertRaises(ValueError):
            p.keys_api('POST', ['facts', 'set'], {'key': 'owner.ssn', 'value': '123-45-6789'}, 's')
        p.passkey = False
        self.assertNotIn('Check and save', p.keys_card('s'))
        with self.assertRaises(PermissionError):
            p.keys_api('POST', ['keys', 'duffel'], {'value': 'x'}, 's')
        self.assertEqual(p.keys_api('GET', ['facts'], {}, 's')['keys'], ['owner.phone'])


if __name__ == '__main__':
    unittest.main()
