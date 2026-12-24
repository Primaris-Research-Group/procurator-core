"""0.59.3: whose Gmail an approved message leaves from. On a server with two Gmail accounts the review named the first one by file name
and the message went out through the one connected with Google. The sender in the review is now the account that sends, or nothing goes."""
import mail_test_env  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import broker as B

SCHOOL, HOME, OTHER = 'pat@school.example.edu', 'pat@gmail.com', 'sam@gmail.com'


class Sender(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for p in (mock.patch.object(B, 'OUTBOX', Path(t.name) / 'outbox'), mock.patch.dict(B.ACCOUNTS, {'gmail': SCHOOL}),
                  mock.patch.object(B, '_setting', lambda name: self.fixed if name == 'PROCURATOR_MAIL_GMAIL' else '')):
            p.start()
            self.addCleanup(p.stop)
        self.fixed, self.connected, self.sent, self.reviews = '', HOME, [], []
        prov = B.Provider()
        prov.gog_send_ready = lambda: False
        prov.telegram = self.reviews.append
        prov.web_owner = self.web_owner
        self.prov, self.b = prov, B.Broker(Path(t.name) / 'mail.db', prov)

    def web_owner(self, action, args, timeout=70):
        if action == 'gmail_api_ready':
            return {'ready': bool(self.connected), 'address': self.connected}
        self.sent.append(args['address'])
        return {'id': 'g1'}

    def draft(self, n='1'):
        d = self.b.call('create', {'request_id': 'sender-test-' + n, 'account': 'gmail', 'to': ['a@example.com'], 'subject': 'Hi', 'body': 'Hello'})
        self.b.call('review', {'id': d['id']})
        return {'id': d['id'], 'hash': d['hash']}

    def test_the_review_names_the_account_that_sends(self):
        d = self.draft()
        self.assertIn(HOME, ' '.join(self.reviews))
        self.assertNotIn(SCHOOL, ' '.join(self.reviews))
        self.assertEqual(self.b.call('send', d, True)['status'], 'sent')
        self.assertEqual(self.sent, [HOME])

    def test_another_account_connected_after_the_review_sends_nothing(self):
        d = self.draft()
        self.connected, self.prov._gapi = OTHER, None
        with self.assertRaisesRegex(ValueError, 'This draft is from pat@gmail.com, but this server now sends Gmail from sam@gmail.com. Nothing was sent.'):
            self.b.call('send', d, True)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.b.call('send', self.draft('2'), True)['status'], 'sent', 'a new draft names the new account')
        self.assertEqual(self.sent, [OTHER])

    def test_an_address_set_on_purpose_is_never_replaced(self):
        self.fixed = SCHOOL
        self.assertFalse(self.prov.gmail_ready())
        with self.assertRaisesRegex(ValueError, 'set to send from pat@school.example.edu on this server, but .* is pat@gmail.com. Nothing was sent.'):
            self.draft()
        self.assertEqual((self.sent, B.ACCOUNTS['gmail']), ([], SCHOOL))
        self.connected, self.prov._gapi = SCHOOL, None
        self.assertTrue(self.prov.gmail_ready())

    def test_a_name_instead_of_an_address_changes_nothing(self):
        self.connected = 'Google'
        self.assertTrue(self.prov.gmail_ready())
        self.assertEqual(B.ACCOUNTS['gmail'], SCHOOL)


if __name__ == '__main__':
    unittest.main()
