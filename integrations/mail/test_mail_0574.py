"""0.57.4 (plan D3): with no gog client, an approved Gmail message goes to the web broker as a root-only file; the file is gone after."""
import mail_test_env  # noqa: F401
import hashlib
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import broker as B


class SendViaGoogleSignin(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.p = mock.patch.object(B, 'OUTBOX', Path(self.t.name) / 'outbox')
        self.p.start(); self.addCleanup(self.p.stop)
        self.prov = B.Provider()
        self.prov.gog_send_ready = lambda: False
        self.seen = []

        def web_owner(action, args, timeout=70):
            if action == 'gmail_api_ready':
                return {'ready': True}
            path = B.OUTBOX / args['name']
            mode = stat.S_IMODE(path.stat().st_mode)
            data = path.read_bytes()
            self.seen.append((args, data, mode))
            self.assertEqual(hashlib.sha256(data).hexdigest(), args['sha256'])
            return {'id': 'abc123'}
        self.prov.web_owner = web_owner

    def test_api_path(self):
        self.assertTrue(self.prov.gmail_ready())
        receipt = self.prov.send('From: a@gmail.com\r\nSubject: x\r\n\r\nhello\r\n')
        self.assertEqual(receipt, 'gapi:abc123')
        args, data, mode = self.seen[0]
        self.assertEqual(mode, 0o600)
        self.assertEqual(data, b'From: a@gmail.com\r\nSubject: x\r\n\r\nhello\r\n')
        self.assertEqual(list(B.OUTBOX.iterdir()), [], 'the handed-over file is deleted')
        self.assertIsNone(self.prov.reconcile('<m@x>'))

    def test_gog_still_wins_when_set_up(self):
        self.prov.gog_send_ready = lambda: True
        self.prov.gog = lambda args, raw=None: {'id': 'gog-1'}
        self.assertEqual(self.prov.send('x'), 'gog-1')
        self.assertEqual(self.seen, [])

    def test_a_failed_handover_leaves_no_file(self):
        def boom(action, args, timeout=70):
            if action == 'gmail_api_ready':
                return {'ready': True}
            raise RuntimeError('Gmail refused the message (HTTP 403)')
        self.prov.web_owner = boom
        with self.assertRaises(RuntimeError):
            self.prov.send('x')
        self.assertEqual(list(B.OUTBOX.iterdir()), [])



class ImapMailboxes(unittest.TestCase):
    """0.57.4: Gmail, Yahoo and AOL mailboxes from the Accounts tab, read with the iCloud reader."""
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        acc = Path(self.t.name) / 'accounts'; acc.mkdir()
        (acc / 'gmail-pat.json').write_text(json.dumps({'provider': 'gmail', 'email': 'pat@gmail.com', 'username': 'pat@gmail.com', 'password': 'x' * 16, 'imap': ['imap.gmail.com', 993]}))
        (acc / 'yahoo-sam.json').write_text(json.dumps({'provider': 'yahoo', 'email': 'sam@yahoo.com', 'username': 'sam@yahoo.com', 'password': 'y' * 16, 'imap': ['imap.mail.yahoo.com', 993]}))
        (acc / 'icloud-pat.json').write_text(json.dumps({'provider': 'icloud', 'email': 'pat@icloud.com', 'imap': ['imap.mail.me.com', 993]}))
        (acc / 'icloud-mail.json').write_text(json.dumps({'email': 'pat@icloud.com', 'password': 'z'}))
        (acc / 'default-send.json').write_text(json.dumps({'account': 'icloud'}))
        p = mock.patch.object(B, 'WEB_SECRETS', Path(self.t.name)); p.start(); self.addCleanup(p.stop)

    def test_listing_and_paths(self):
        self.assertEqual([m['mailbox'] for m in B.imap_mailboxes()], ['gmail-pat', 'yahoo-sam'])
        self.assertEqual(B.imap_path('gmail-pat').name, 'gmail-pat.json')
        for bad in ('../gmail-pat', 'icloud-pat', 'gmail-nobody', None, 'gmail-PAT'):
            with self.assertRaises(ValueError):
                B.imap_path(bad)
        self.assertEqual(B.default_account(), 'icloud')

    def test_broker_actions_use_the_named_mailbox_only(self):
        seen = []

        class Reader:
            def __init__(self, path): self.path = path
            def browse(self, **k): seen.append(('browse', self.path.name, k)); return {'messages': []}
            def folders(self, **k): seen.append(('folders', self.path.name, k)); return {'folders': []}

        prov = B.Provider()
        prov.imap_reader = lambda box: Reader(B.imap_path(box))
        b = B.Broker(Path(self.t.name) / 'mail.db', prov)
        b.call('imap_list', {'mailbox': 'yahoo-sam', 'limit': 10})
        b.call('imap_folders', {'mailbox': 'gmail-pat'})
        b.call('imap_read', {'mailbox': 'gmail-pat', 'uid': '42', 'uidvalidity': '7'})
        self.assertEqual([x[:2] for x in seen], [('browse', 'yahoo-sam.json'), ('folders', 'gmail-pat.json'), ('browse', 'gmail-pat.json')])
        self.assertEqual(seen[2][2]['message_uid'], '42')
        with self.assertRaisesRegex(ValueError, 'filter'):
            b.call('imap_search', {'mailbox': 'gmail-pat'})
        with self.assertRaises(ValueError):
            b.call('imap_list', {'mailbox': 'gmail-pat', 'path': '/etc/shadow'})
        st = b.call('status', {})
        self.assertEqual([m['mailbox'] for m in st['mailboxes']], ['gmail-pat', 'yahoo-sam'])
        self.assertEqual(st['default_account'], 'icloud')
        self.assertNotIn('password', json.dumps(st['mailboxes']))


class ImapSessions(unittest.TestCase):
    def test_hosts_are_allowlisted_and_kept_apart(self):
        import icloud_mail as M
        self.assertEqual(M.imap_host({}), M.ICLOUD_HOST)
        self.assertEqual(M.imap_host({'imap': ['imap.gmail.com', 993]}), 'imap.gmail.com')
        for bad in (['evil.example', 993], ['imap.gmail.com', 143], 'imap.gmail.com'):
            with self.assertRaises(ValueError):
                M.imap_host({'imap': bad})
        self.assertIs(M._state(M.ICLOUD_HOST)[0], M._SESSION)
        g, y = M._state('imap.gmail.com'), M._state('imap.mail.yahoo.com')
        self.assertIsNot(g[0], y[0]); self.assertIsNot(g[1], M._GATE)
        g[0]['cool_until'] = 1e18
        self.assertEqual(M._SESSION['cool_until'] < 1e18, True, 'a Gmail cooldown does not touch iCloud')
        g[0]['cool_until'] = 0.0

    def test_the_session_opens_the_named_host(self):
        import icloud_mail as M
        opened = []

        class Client:
            def login(self, u, p): opened.append(u)
            def noop(self): return ('OK', [])
        state = {'client': None, 'key': None, 'last': 0.0, 'cool_until': 0.0, 'strikes': 0}
        hosts = []
        with mock.patch.object(M.imaplib, 'IMAP4_SSL', lambda host, port, **k: hosts.append((host, port)) or Client()):
            M._session({'username': 'pat@gmail.com', 'password': 'p'}, 'k', state=state, host='imap.gmail.com')
        self.assertEqual(hosts, [('imap.gmail.com', 993)])
        self.assertEqual(opened, ['pat@gmail.com'])


if __name__ == '__main__':
    unittest.main()
