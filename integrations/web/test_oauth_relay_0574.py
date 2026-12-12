"""0.57.4 (plan C0/C1): the shared sign-in app through the PROCURATOR OAuth relay. The relay (integrations/oauth-relay/relay.py) and the
server's side (oauth_store.py) run together here; the provider is a stand-in that records the token request."""
import http.client
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
import oauth_store as O

RELAY_PY = HERE.parent / 'oauth-relay' / 'relay.py'       # not copied to the server: there these tests are skipped
if RELAY_PY.exists():
    spec = importlib.util.spec_from_file_location('oauth_relay', RELAY_PY)
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)

ORIGIN = 'https://203-0-113-10.sslip.io'
RELAY = 'https://auth.example.org'


class Box:
    def __init__(self, tmp, relay, shared=True, own=False):
        self.tokens = []
        root = Path(tmp)
        (root / 'secrets' / 'oauth').mkdir(parents=True)
        shared_file = root / 'oauth-shared.json'
        if shared:
            shared_file.write_text(json.dumps({'relay': RELAY, 'google': {'client_id': 'shared-id.apps.googleusercontent.com', 'client_secret': 'shared-secret'}}))
        if own:
            (root / 'secrets' / 'oauth' / 'google-client.json').write_text(json.dumps({'client_id': 'own-id', 'client_secret': 'own-secret'}))

        def token(url, data, headers=None, timeout=20):
            self.tokens.append(dict(data))
            return {'access_token': 'AT', 'refresh_token': 'RT', 'expires_in': 3600, 'scope': 'openid email'}
        self.relay = relay
        self.store = O.OAuthStore(root / 'oauth.sqlite3', secrets_dir=root / 'secrets', post=token, shared_file=shared_file,
                                  post_json=lambda url, data, timeout=20: relay.register(data, '198.51.100.7')[1],
                                  identities={'google': lambda at: [{'external_id': 'u1', 'display': 'pat@example.com', 'kind': 'person'}]})
        relay.proof = lambda origin, ch: self.store.relay_proof(ch) if origin == ORIGIN else 'nope'


@unittest.skipUnless(RELAY_PY.exists(), 'integrations/oauth-relay is not on this server')
class RelayFlow(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.relay = R.Relay(db=str(Path(self.t.name) / 'relay.sqlite3'))

    def test_sign_in_through_the_relay_end_to_end(self):
        box = Box(self.t.name, self.relay)
        out = box.store.begin('google', ORIGIN + '/assistant/dashboard/oauth/callback')
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(out['url']).query))
        self.assertEqual(q['redirect_uri'], RELAY + '/oauth/callback')
        self.assertEqual(q['client_id'], 'shared-id.apps.googleusercontent.com')
        self.assertIn('code_challenge', q)
        # the provider sends the browser to the relay, which sends it back to this server only
        code, loc = self.relay.callback({'code': ['4/abc-code'], 'state': [q['state']], 'scope': ['openid email'], 'junk': ['x']})
        self.assertEqual(code, 302)
        self.assertTrue(loc.startswith(ORIGIN + '/assistant/dashboard/oauth/callback?'))
        back = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(loc).query))
        self.assertNotIn('junk', back)
        r = box.store.complete(back['state'], back['code'])
        self.assertEqual(r['status'], 'connected')
        tok = box.tokens[0]
        self.assertEqual((tok['redirect_uri'], tok['client_secret'], tok['code']), (RELAY + '/oauth/callback', 'shared-secret', '4/abc-code'))
        self.assertIn('code_verifier', tok)                         # PKCE: the verifier never left this server
        with self.assertRaises(O.OAuthError):
            box.store.complete(back['state'], back['code'])         # single use

    def test_the_relay_refuses_what_it_should(self):
        box = Box(self.t.name, self.relay)
        out = box.store.begin('google', ORIGIN + '/assistant/dashboard/oauth/callback')
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(out['url']).query))['state']
        payload, _, sig = state.partition('.')
        # a state for another origin, or with a changed signature, is not redirected anywhere
        evil = O.b64url(json.dumps({'o': 'https://evil.example', 's': 'x'}).encode())
        self.assertEqual(self.relay.callback({'code': ['c'], 'state': [evil + '.' + sig]})[0], 400)
        self.assertEqual(self.relay.callback({'code': ['c'], 'state': [payload + '.' + 'A' * 43]})[0], 400)
        self.assertEqual(self.relay.callback({'code': ['c'], 'state': ['garbage']})[0], 400)
        # registration needs the origin to prove it holds the secret
        self.assertEqual(self.relay.register({'origin': 'https://other.example', 'secret': 'B' * 43}, '203.0.113.4')[0], 403)
        self.assertEqual(self.relay.register({'origin': 'http://plain.example', 'secret': 'B' * 43}, '203.0.113.4')[0], 400)
        self.assertEqual(self.relay.register({'origin': ORIGIN + '/path', 'secret': 'B' * 43}, '203.0.113.4')[0], 400)
        # a server's own state that the relay passed back is checked by the server too
        self.assertIsNone(box.store._unwrap_state(payload + '.' + 'A' * 43))

    def test_rate_limit_and_cached_registration(self):
        box = Box(self.t.name, self.relay)
        for _ in range(3):
            box.store.begin('google', ORIGIN + '/assistant/dashboard/oauth/callback')
        self.assertEqual(len(self.relay.recent['198.51.100.7']), 1, 'registered once, then remembered for a week')
        for _ in range(R.REG_PER_HOUR):
            self.relay.register({'origin': 'https://x.example', 'secret': 'B' * 43}, '203.0.113.9')
        self.assertEqual(self.relay.register({'origin': 'https://x.example', 'secret': 'B' * 43}, '203.0.113.9')[0], 429)

    def test_a_client_of_the_servers_own_wins(self):
        box = Box(self.t.name, self.relay, own=True)
        out = box.store.begin('google', ORIGIN + '/assistant/dashboard/oauth/callback')
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(out['url']).query))
        self.assertEqual((q['client_id'], q['redirect_uri']), ('own-id', ORIGIN + '/assistant/dashboard/oauth/callback'))
        self.assertNotIn('.', q['state'])

    def test_no_client_at_all_still_says_so(self):
        box = Box(self.t.name, self.relay, shared=False)
        self.assertEqual(box.store.status('google'), 'needs_client')
        with self.assertRaises(O.OAuthError):
            box.store.begin('google', ORIGIN + '/x')

    def test_relay_over_http_never_echoes_the_code(self):
        box = Box(self.t.name, self.relay)
        out = box.store.begin('google', ORIGIN + '/assistant/dashboard/oauth/callback')
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(out['url']).query))['state']
        srv = R.Server(('127.0.0.1', 0), R.handler_for(self.relay))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        import io, contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1], timeout=5)
            c.request('GET', '/oauth/callback?' + urllib.parse.urlencode({'code': 'SECRET-CODE-123', 'state': state}))
            r = c.getresponse(); r.read()
        self.assertEqual(r.status, 302)
        self.assertIn('SECRET-CODE-123', r.getheader('Location'))
        self.assertNotIn('SECRET-CODE-123', err.getvalue())
        self.assertEqual(r.getheader('Referrer-Policy'), 'no-referrer')


if __name__ == '__main__':
    unittest.main()
