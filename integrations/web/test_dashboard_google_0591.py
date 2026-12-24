"""0.59.1: the Google card on Settings › Connections: the server's client, Connect, Test Google; and the console way to save the client."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import google_api as G
import page_i18n
import test_dashboard as TD
from fake_google import FakeGoogle
from test_google_api_0591 import FULL, connect, store

CID = '123456789012-abcdefghijklmnop0123456789abcdef.apps.googleusercontent.com'


class Card(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        TD.Tests.setUp(self)                     # the dashboard with its sample data; none of that class's tests
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.store = store(self.dir, client=False)
        self.fake = FakeGoogle(FULL)
        from broker import Broker
        real = type(self.dash.broker).call
        api = lambda: G.GoogleApi(self.store, state=self.dir, http=self.fake)

        def call(b, action, args, privileged=False):
            if action in G.ACTIONS:
                return api().call(action, args, privileged)
            if action == 'oauth_list':
                return self.store.list()
            return real(b, action, args, privileged)
        for p in (mock.patch.object(type(self.dash.broker), 'call', call), mock.patch.object(type(self.dash), 'google_store', lambda d: self.store),
                  mock.patch.object(type(self.dash), 'need_passkey', lambda d, sid: None), mock.patch.object(type(self.dash), 'vault_can_act', lambda d, sid: True),
                  mock.patch.object(type(self.dash), 'server_accounts', lambda d: {'accounts': [], 'calendar': False})):
            p.start()
            self.addCleanup(p.stop)

    def post(self, *parts, **body):
        return self.dash.google_api_views('POST', list(parts), body, 's')

    def test_from_nothing_to_working(self):
        h = self.dash.google_card('s')
        self.assertIn('/assistant/dashboard/oauth/callback', h)
        self.assertIn('Publish app', h)
        for words in ('Test users', 'not under JavaScript origins', 'Do not photograph'):          # 0.59.3: where the first new owner got stuck
            self.assertIn(words, h)
        self.assertRegex(h, r'<button class="primary" data-post="/oauth/begin"[^>]* disabled>Connect Google')
        with self.assertRaisesRegex(ValueError, 'ends in .apps.googleusercontent.com'):
            self.post('google', 'client', client_id='x' * 30, client_secret='GOCSPX-abcdefgh')
        self.assertIn('Connect Google', self.post('google', 'client', client_id=' %s ' % CID, client_secret='GOCSPX-abcdefgh')['message'])
        f = self.dir / 'secrets/oauth/google-client.json'
        self.assertEqual((json.loads(f.read_text()), f.stat().st_mode & 0o777), ({'client_id': CID, 'client_secret': 'GOCSPX-abcdefgh'}, 0o600))
        h = self.dash.google_card('s')
        self.assertNotIn('GOCSPX', h)
        self.assertNotRegex(h, r'disabled>Connect Google')
        connect(self.store)
        h = self.dash.google_card('s')
        self.assertIn('me@example.com', h)
        self.assertEqual(h.count('>allowed<'), 6)
        self.assertIn('every check passed', self.post('google', 'test')['message'])
        self.assertEqual(self.dash.google_card('s').count('>works<'), 6)
        self.fake.off = {'docs'}
        self.assertIn('did not pass', self.post('google', 'test')['message'])
        h = self.dash.google_card('s')
        self.assertIn('Google Docs is switched off', h)
        self.assertIn('href="https://console.cloud.google.com/apis/library/docs.googleapis.com"', h)

    def test_a_server_with_its_own_google_program_is_left_alone(self):
        with mock.patch.object(type(self.dash), 'server_accounts', lambda d: {'accounts': [], 'calendar': True}):
            h = self.dash.google_card('s')
        self.assertIn('Nothing to do here', h)
        self.assertNotIn('data-post', h)

    def test_no_english_left_for_a_spanish_owner(self):
        cat = page_i18n.pages('es')

        def left(b):
            for en, _ in cat.html:
                b = b.replace(en, '')
            out = []
            for m in page_i18n.TOKEN.finditer(b):
                t = m.group(0)
                if not t.startswith('<') and page_i18n.WORD.search(t):
                    k = cat.key(page_i18n._html.unescape(t))
                    if cat.phrase(k) is None and k not in ('Google', 'Google Calendar', 'Google Tasks', 'Google Drive', 'Google Docs', 'External', 'me@example.com', 'Client ID', 'Web application'):
                        out.append(k)
            return out
        self.assertEqual(left(self.dash.google_card('s')), [])
        self.post('google', 'client', client_id=CID, client_secret='GOCSPX-abcdefgh')
        connect(self.store)
        self.fake.off = {'docs'}
        self.post('google', 'test')
        self.assertEqual(left(self.dash.google_card('s')), [])
        self.fake.scopes = {s for s in FULL if not s.endswith('/tasks')}
        for f in G.FEATURES:
            for e in (str(G.permission(f)), str(G.refusal(401, b'', f, False)), str(G.refusal(404, b'', f, False)), str(G.refusal(429, b'', f, False))):
                self.assertIsNotNone(cat.phrase(e), e)


class Console(unittest.TestCase):
    def test_save_from_the_console(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'bin'))
        import google_client
        with tempfile.TemporaryDirectory() as d, mock.patch('builtins.print') as out:
            self.assertEqual(google_client.main(ask=lambda p: 'nope', hidden=lambda p: 'x', state=d), 1)
            self.assertFalse((Path(d) / 'secrets/oauth/google-client.json').exists())
            self.assertEqual(google_client.main(ask=lambda p: CID, hidden=lambda p: 'GOCSPX-abcdefgh', state=d), 0)
            self.assertEqual(json.loads((Path(d) / 'secrets/oauth/google-client.json').read_text())['client_id'], CID)
            self.assertEqual([p.name for p in Path(d).iterdir()], ['secrets'])
            self.assertNotIn('GOCSPX', str(out.mock_calls))


if __name__ == '__main__':
    unittest.main()
