"""Mail release A3 (Dec 21): sending from Gmail, Yahoo and AOL mailboxes connected with an app password (synthetic only)."""
import mail_test_env  # noqa: F401  (fixture owner settings, before the broker loads)
import email.policy
import importlib.util
import json
import tempfile
import unittest
from email.parser import BytesParser
from pathlib import Path
from unittest import mock

from test_broker import Fake


class SmtpProvider(Fake):
    def __init__(self):
        super().__init__()
        self.smtp, self.copies_made = [], []

    def send_smtp(self, mailbox, raw, sender, recipients):
        self.smtp.append((mailbox, raw, sender, recipients))
        return {'host': 'smtp.mail.yahoo.com', 'refused': []}

    def sent_copy(self, mailbox, raw, message_id):
        self.copies_made.append((mailbox, message_id))
        return {'filed': True, 'folder': 'Sent'}


class AppPasswordSending(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        spec = importlib.util.spec_from_file_location('mailbroker_smtp', Path(__file__).with_name('broker.py'))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        acc = Path(self.tmp.name) / 'accounts'
        acc.mkdir()
        (acc / 'yahoo-pat.json').write_text(json.dumps({'provider': 'yahoo', 'email': 'pat@yahoo.example', 'imap': ['imap.mail.yahoo.com', 993],
                                                        'username': 'pat@yahoo.example', 'password': 'app-password-1'}))
        self.m.WEB_SECRETS = Path(self.tmp.name)
        self.p = SmtpProvider()
        self.b = self.m.Broker(Path(self.tmp.name) / 'mail.db', self.p)
        self.args = {'request_id': 'smtp-test-0001', 'account': 'imap:yahoo-pat', 'to': ['friend@example.com'], 'bcc': ['quiet@example.com'],
                     'subject': 'Hello', 'body': 'From my Yahoo mailbox.'}

    def test_sends_from_the_mailbox_after_the_same_approval(self):
        d = self.b.call('create', self.args)
        self.assertEqual(d['draft']['from'], 'pat@yahoo.example')
        with self.assertRaisesRegex(ValueError, 'fresh exact-content Telegram review'):
            self.b.call('send', {'id': d['id'], 'hash': d['hash']}, True)
        self.b.call('review', {'id': d['id']})
        self.assertIn('From: pat@yahoo.example', self.p.reviews[-1])
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.b.call('send', {'id': d['id'], 'hash': '0' * 64}, True)
        r = self.b.call('send', {'id': d['id'], 'hash': d['hash']}, True)
        self.assertEqual(r['status'], 'sent')
        mailbox, raw, sender, rcpts = self.p.smtp[-1]
        self.assertEqual((mailbox, sender), ('yahoo-pat', 'pat@yahoo.example'))
        self.assertIn('quiet@example.com', rcpts)
        self.assertEqual(r['sent_copy'], {'filed': True, 'folder': 'Sent'})
        self.assertEqual(self.p.copies_made[-1][0], 'yahoo-pat')
        self.assertTrue(self.p.copies_made[-1][1].startswith('<'))

    def test_unknown_or_disconnected_mailboxes_are_refused(self):
        for account in ('imap:yahoo-nobody', 'imap:../../etc', 'outlook'):
            with self.assertRaises(ValueError):
                self.b.call('create', {**self.args, 'account': account})
        d = self.b.call('create', self.args)
        (Path(self.tmp.name) / 'accounts' / 'yahoo-pat.json').unlink()
        with self.assertRaisesRegex(ValueError, 'not connected'):
            self.b.call('review', {'id': d['id']})
        self.assertEqual(self.p.smtp, [])

    def test_the_wire_copy_has_no_bcc_line_and_the_provider_server_is_fixed(self):
        raw = self.m.EmailMessage(policy=email.policy.SMTP)
        raw['From'], raw['To'], raw['Bcc'], raw['Subject'] = 'pat@yahoo.example', 'friend@example.com', 'quiet@example.com', 'Hi'
        raw.set_content('Body')
        wire = BytesParser(policy=email.policy.default).parsebytes(self.m.without_bcc(raw.as_bytes()))
        self.assertIsNone(wire['Bcc'])
        self.assertEqual(wire['To'], 'friend@example.com')
        sent = []

        class Server:
            def __init__(self, host, port, context=None, timeout=None):
                sent.append(('connect', host, port))
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def login(self, user, password): sent.append(('login', user, password))
            def sendmail(self, sender, rcpts, data):
                sent.append(('sendmail', sender, tuple(rcpts), b'Bcc:' in data))
                return {}
        provider = self.m.Provider()
        with mock.patch('smtplib.SMTP_SSL', Server):
            out = provider.send_smtp('yahoo-pat', raw.as_bytes(), 'pat@yahoo.example', ['friend@example.com', 'quiet@example.com'])
        self.assertEqual(out, {'host': 'smtp.mail.yahoo.com', 'refused': []})
        self.assertEqual(sent[0], ('connect', 'smtp.mail.yahoo.com', 465))
        self.assertEqual(sent[1], ('login', 'pat@yahoo.example', 'app-password-1'))
        self.assertEqual(sent[2], ('sendmail', 'pat@yahoo.example', ('friend@example.com', 'quiet@example.com'), False))
        self.assertEqual(set(self.m.SMTP_HOSTS.values()), {'smtp.gmail.com', 'smtp.mail.yahoo.com', 'smtp.aol.com'})


if __name__ == '__main__':
    unittest.main()
