"""0.57.4 (plan D1/D2): Yahoo and AOL cards, Test read, Test send (to the account's own address), default for sending,
the sender name, the Outlook card, and the setup row reading the test results."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import accounts


def store(tmp, **probes):
    root = Path(tmp)
    s = accounts.Accounts(root / 'accounts.sqlite3', root / 'secrets', now=lambda: 1_800_000_000.0)
    s.probes.update({'imap': lambda h, p, u, pw: {'ok': True, 'messages': 12},
                     'smtp': lambda h, p, u, pw, message=None: {'ok': True},
                     'caldav': lambda b, u, pw: {'ok': True, 'calendars': []}, 'carddav': lambda b, u, pw: {'ok': True, 'addressbooks': []},
                     'read': lambda h, p, u, pw: {'ok': True, 'messages': 12, 'subjects': ['Your order shipped', 'Lab results ready']}})
    s.probes.update(probes)
    return s


class Providers(unittest.TestCase):
    def test_yahoo_and_aol_are_read_only_cards(self):
        with tempfile.TemporaryDirectory() as t:
            smtp_calls = []
            s = store(t, smtp=lambda *a, **k: smtp_calls.append(a) or {'ok': True})
            r = s.connect('yahoo', 'Sam@Yahoo.com', 'abcd efgh ijkl mnop')
            self.assertEqual(list(r['services']), ['mail'])
            self.assertEqual(smtp_calls, [], 'no outgoing check for a read-only card')
            sec = json.loads((Path(t) / 'secrets' / 'accounts' / (r['id'] + '.json')).read_text())
            self.assertEqual(sec['imap'], ['imap.mail.yahoo.com', 993])
            self.assertEqual(sec['password'], 'abcdefghijklmnop')
            a = s.connect('aol', 'kim@aol.com', 'qrstuvwxyzabcdef')
            self.assertTrue(a['id'].startswith('aol-'))
            with self.assertRaisesRegex(accounts.AccountError, 'does not send'):
                s.test_send(r['id'])
            with self.assertRaisesRegex(accounts.AccountError, 'Gmail or iCloud'):
                s.set_default(r['id'])
            with self.assertRaisesRegex(accounts.AccountError, 'Nothing was saved'):
                s.connect('aol', 'kim@aol.com', 'short')

    def test_outlook_has_no_password_card(self):
        self.assertNotIn('outlook', accounts.PROVIDERS)
        self.assertIn('September 2024', accounts.OUTLOOK_CARD['why'])


class Tests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)

    def test_read_records_count_and_subjects_never_the_password(self):
        s = store(self.t.name)
        a = s.connect('gmail', 'pat@gmail.com', 'abcd efgh ijkl mnop')
        r = s.test_read(a['id'])
        self.assertTrue(r['ok']); self.assertEqual(r['messages'], 12)
        row = s.list()['accounts'][0]
        self.assertEqual(row['tests']['read']['subjects'], ['Your order shipped', 'Lab results ready'])
        self.assertNotIn('abcdefghijklmnop', json.dumps(s.list()))

    def test_send_goes_to_the_own_address_and_falls_back_to_google_signin(self):
        sent = []
        s = store(self.t.name, smtp=lambda h, p, u, pw, message=None: sent.append((h, p, u, message)) or {'ok': True})
        a = s.connect('gmail', 'pat@gmail.com', 'abcd efgh ijkl mnop')
        sent.clear()
        r = s.test_send(a['id'])
        self.assertTrue(r['ok']); self.assertEqual(r['route'], 'smtp'); self.assertEqual(r['to'], 'pat@gmail.com')
        h, p, u, msg = sent[0]
        self.assertEqual((h, p, u), ('smtp.gmail.com', 587, 'pat@gmail.com'))
        self.assertIn(b'To: pat@gmail.com', msg); self.assertIn(b'From: pat@gmail.com', msg)
        # port blocked: without a Google sign-in the reason names the way that works; with one, it goes through Google
        s.probes['smtp'] = lambda h, p, u, pw, message=None: {'ok': False, 'blocked': True, 'error': 'This server cannot reach the outgoing mail server (port 587 is blocked here).'}
        r = s.test_send(a['id'])
        self.assertFalse(r['ok']); self.assertIn('Sign in with Google', r['error'])
        via = []
        r = s.test_send(a['id'], google_send=lambda data, addr: via.append((data, addr)) or 'id1')
        self.assertTrue(r['ok']); self.assertEqual(r['route'], 'google'); self.assertEqual(via[0][1], 'pat@gmail.com')
        self.assertIn(b'Subject: PROCURATOR test message', via[0][0])

    def test_send_rate_limit(self):
        s = store(self.t.name)
        a = s.connect('gmail', 'pat@gmail.com', 'abcd efgh ijkl mnop')
        for _ in range(accounts.TEST_SENDS_PER_HOUR):
            s.test_send(a['id'])
        with self.assertRaisesRegex(accounts.AccountError, 'last hour'):
            s.test_send(a['id'])
        self.assertNotIn('send_times', json.dumps(s.list()))

    def test_icloud_blocked_names_the_relay(self):
        s = store(self.t.name, smtp=lambda h, p, u, pw, message=None: {'ok': False, 'blocked': True, 'error': 'blocked.'})
        a = s.connect('icloud', 'pat@icloud.com', 'abcd-efgh-ijkl-mnop')
        r = s.test_send(a['id'], google_send=lambda *x: self.fail('Google is never used for iCloud'))
        self.assertIn('iCloud relay', r['error'])

    def test_default_for_sending(self):
        s = store(self.t.name)
        a = s.connect('icloud', 'pat@icloud.com', 'abcd-efgh-ijkl-mnop')
        self.assertIsNone(s.default_send())
        self.assertEqual(s.set_default(a['id'])['account'], 'icloud')
        self.assertEqual(s.default_send(), 'icloud')
        f = Path(self.t.name) / 'secrets' / 'accounts' / 'default-send.json'
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)

    def test_old_table_gains_the_tests_column(self):
        db = Path(self.t.name) / 'accounts.sqlite3'
        con = sqlite3.connect(db)
        con.execute('CREATE TABLE accounts(id TEXT PRIMARY KEY, provider TEXT, email TEXT, services TEXT, status TEXT, checked REAL, error TEXT, created REAL, UNIQUE(provider, email))')
        con.execute("INSERT INTO accounts VALUES('icloud-pat','icloud','pat@icloud.com','{}','connected',1,NULL,1)")
        con.commit(); con.close()
        s = store(self.t.name)
        self.assertEqual(s.list()['accounts'][0]['tests'], {})


class Smtp465(unittest.TestCase):
    def test_port_465_is_tls_from_the_start(self):
        made = []

        class S:
            def __init__(self, *a, **k): made.append(type(self).__name__)
            def ehlo(self): pass
            def starttls(self, **k): made.append('starttls')
            def login(self, u, p): pass
            def sendmail(self, f, t, m): return {}
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with mock.patch.object(accounts.smtplib, 'SMTP_SSL', type('SMTP_SSL', (S,), {})), mock.patch.object(accounts.smtplib, 'SMTP', type('SMTP', (S,), {})):
            self.assertTrue(accounts.probe_smtp('smtp.aol.com', 465, 'u', 'p')['ok'])
            self.assertTrue(accounts.probe_smtp('smtp.gmail.com', 587, 'u', 'p', message=b'x')['ok'])
        self.assertEqual(made, ['SMTP_SSL', 'SMTP', 'starttls'])


class Dashboard(unittest.TestCase):
    def setUp(self):
        import test_dashboard as td
        self.td = td.Tests('test_login_link_is_single_use_and_sessions_are_capped')
        self.td.setUp(); self.addCleanup(self.td.doCleanups); self.td.login()
        acc = self.td.dash.accounts
        acc.probes.update({'imap': lambda h, p, u, pw: {'ok': True, 'messages': 3}, 'smtp': lambda h, p, u, pw, message=None: {'ok': True},
                           'read': lambda h, p, u, pw: {'ok': True, 'messages': 3, 'subjects': ['<b>Hi</b>']}})

    def test_cards_buttons_and_routes(self):
        st, j = self.td.req('/api/accounts/connect', {'provider': 'gmail', 'email': 'pat@gmail.com', 'password': 'abcdefghijklmnop'})
        self.assertEqual(st, 200, j)
        aid = j['account']['id']
        st, page = self.td.req('/accounts')
        for text in ('Yahoo Mail', 'AOL Mail', 'Outlook and Microsoft 365', 'Test read', 'Test send', 'Default for sending', aid):
            self.assertIn(text, page)
        st, r = self.td.req('/api/accounts/%s/test-read' % aid, {})
        self.assertEqual(st, 200, r); self.assertIn('3 in the inbox', r['message'])
        st, page = self.td.req('/accounts')
        self.assertIn('&lt;b&gt;Hi&lt;/b&gt;', page); self.assertNotIn('<b>Hi</b>', page)
        st, r = self.td.req('/api/accounts/%s/test-send' % aid, {})
        self.assertEqual(st, 200, r); self.assertIn('PROCURATOR test message', r['message'])
        st, r = self.td.req('/api/accounts/%s/default' % aid, {})
        self.assertEqual(st, 200, r); self.assertIn('pat@gmail.com', r['message'])
        st, page = self.td.req('/accounts')
        self.assertIn('default for sending', page)


if __name__ == '__main__':
    unittest.main()
