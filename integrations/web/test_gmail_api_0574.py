"""0.57.4 (plan D3): Gmail sending with the owner's Google sign-in, for servers that cannot send by password."""
import hashlib
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import gmail_api as G
import oauth_store as O


def store_with_google(tmp, scopes):
    root = Path(tmp)
    (root / 'secrets' / 'oauth').mkdir(parents=True)
    (root / 'secrets' / 'oauth' / 'google-client.json').write_text(json.dumps({'client_id': 'own', 'client_secret': 's'}))
    s = O.OAuthStore(root / 'oauth.sqlite3', secrets_dir=root / 'secrets',
                     post=lambda url, data, headers=None, timeout=20: {'access_token': 'AT-123', 'refresh_token': 'RT', 'expires_in': 3600, 'scope': ' '.join(scopes)},
                     identities={'google': lambda at: [{'external_id': 'u1', 'display': 'pat@gmail.com', 'kind': 'person'}]}, shared_file=root / 'none.json')
    flow = s.begin('google', 'https://box.example/assistant/dashboard/oauth/callback')
    s.complete(flow['state'], 'code-123456')
    return s


class GmailApiTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.outbox = Path(self.t.name) / 'outbox'
        self.outbox.mkdir()
        self.sent = []

    def post(self, url, data, headers, timeout=60):
        self.sent.append((url, data, headers))
        return 200, {'id': '18c0ffee', 'threadId': 't1'}

    def put(self, data=b'From: pat@gmail.com\r\nTo: x@example.com\r\nSubject: hi\r\n\r\nbody\r\n'):
        name = 'a' * 32 + '.eml'
        (self.outbox / name).write_bytes(data)
        return {'name': name, 'sha256': hashlib.sha256(data).hexdigest(), 'address': 'pat@gmail.com'}

    def test_sends_the_exact_bytes_with_the_owner_token(self):
        api = G.GmailApi(store_with_google(self.t.name, [G.SCOPE, 'openid']), outbox=self.outbox, post=self.post)
        self.assertEqual(api.call('gmail_api_ready', {'address': 'pat@gmail.com'}, True), {'ready': True, 'address': 'pat@gmail.com'})
        req = self.put()
        out = api.call('gmail_api_send', req, True)
        self.assertEqual(out['id'], '18c0ffee')
        url, data, headers = self.sent[0]
        self.assertEqual(url, G.SEND_URL)
        self.assertEqual(data, (self.outbox / req['name']).read_bytes())
        self.assertEqual(headers['Authorization'], 'Bearer AT-123')
        self.assertEqual(headers['Content-Type'], 'message/rfc822')

    def test_a_reply_goes_with_its_thread_and_the_exact_bytes(self):
        # Mail release A2 (Dec 21): a reply stays in the owner's Gmail thread; the approved bytes are sent unchanged, base64url.
        import base64, json
        api = G.GmailApi(store_with_google(self.t.name, [G.SCOPE, 'openid']), outbox=self.outbox, post=self.post)
        data = b'From: pat@gmail.com\r\nTo: x@example.com\r\nSubject: Re: hi\r\nIn-Reply-To: <o@x>\r\n\r\nbody\r\n'
        out = api.call('gmail_api_send', {**self.put(data), 'thread_id': '18c2f0a1b2c3d4e5'}, True)
        self.assertEqual(out['thread'], 't1')
        url, payload, headers = self.sent[-1]
        self.assertEqual(url, G.SEND_JSON_URL)
        self.assertEqual(headers['Content-Type'], 'application/json')
        body = json.loads(payload)
        self.assertEqual(body['threadId'], '18c2f0a1b2c3d4e5')
        self.assertEqual(base64.urlsafe_b64decode(body['raw']), data)
        with self.assertRaisesRegex(ValueError, 'Bad thread id'):
            api.call('gmail_api_send', {**self.put(data), 'thread_id': '../x'}, True)

    def test_refusals(self):
        api = G.GmailApi(store_with_google(self.t.name, [G.SCOPE]), outbox=self.outbox, post=self.post)
        with self.assertRaisesRegex(ValueError, 'Owner only'):
            api.call('gmail_api_send', self.put(), False)
        req = self.put()
        with self.assertRaisesRegex(ValueError, 'changed after'):
            api.call('gmail_api_send', dict(req, sha256='0' * 64), True)
        with self.assertRaisesRegex(ValueError, 'Bad send request'):
            api.call('gmail_api_send', dict(req, name='../../etc/passwd'), True)
        with self.assertRaisesRegex(ValueError, 'not found'):
            api.call('gmail_api_send', dict(req, name='b' * 32 + '.eml'), True)
        api.post = lambda *a, **k: (403, {'error': {'message': 'Insufficient Permission'}})
        with self.assertRaisesRegex(ValueError, 'HTTP 403: Insufficient Permission'):
            api.call('gmail_api_send', req, True)
        self.assertEqual(self.sent, [])

    def test_only_from_the_account_that_was_approved(self):
        """0.59.3: it fell back to the first connected account, so a message approved from one address left from another."""
        api = G.GmailApi(store_with_google(self.t.name, [G.SCOPE]), outbox=self.outbox, post=self.post)
        with self.assertRaisesRegex(ValueError, 'written from other@gmail.com, but the Google account connected for sending is pat@gmail.com. Nothing was sent'):
            api.call('gmail_api_send', dict(self.put(), address='other@gmail.com'), True)
        self.assertEqual(self.sent, [])
        self.assertEqual(api.call('gmail_api_ready', {'address': 'other@gmail.com'}, True), {'ready': True, 'address': 'pat@gmail.com'}, 'the mail service is told who it is')

    def test_a_grant_without_gmail_send_is_not_used(self):
        t2 = tempfile.TemporaryDirectory(); self.addCleanup(t2.cleanup)
        api = G.GmailApi(store_with_google(t2.name, ['openid', 'https://www.googleapis.com/auth/calendar']), outbox=self.outbox, post=self.post)
        self.assertFalse(api.call('gmail_api_ready', {}, True)['ready'])
        with self.assertRaisesRegex(ValueError, 'No Google account'):
            api.call('gmail_api_send', self.put(), True)


class BrokerRoute(unittest.TestCase):
    def test_the_model_cannot_reach_it_and_the_owner_socket_can(self):
        import connectors
        from broker import Broker
        from test_broker import Provider
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        b = Broker(Path(t.name) / 'browser.sqlite3', Provider())
        b.connectors = connectors.Registry()
        self.assertIsNotNone(b.connectors.gate('gmail_api_send', False, 'web'), 'no connector manifest declares it')
        with self.assertRaisesRegex(ValueError, 'Owner only'):
            b.call('gmail_api_send', {'name': 'a' * 32 + '.eml', 'sha256': '0' * 64}, False)
        self.assertEqual(b.call('gmail_api_ready', {}, True), {'ready': False, 'address': None})


if __name__ == '__main__':
    unittest.main()
