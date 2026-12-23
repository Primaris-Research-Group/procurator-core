"""0.59.2, bug 28: a Gmail connected for reading with a Google sign-in is one of the mailboxes of the mail service. The reader itself runs
against a stand-in Google in web/test_google_mail_0592.py; here: the list, the way to it, and that it cannot send."""
import mail_test_env  # noqa: F401 (first: pins the fixture settings)
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import broker as B


class SignInMailbox(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.dir = Path(t.name)
        acc = self.dir / 'accounts'; acc.mkdir()
        (acc / 'gmail-ana.json').write_text(json.dumps({'provider': 'gmail', 'email': 'ana@gmail.example', 'imap': ['imap.gmail.com', 993]}))
        for name, value in (('WEB_SECRETS', self.dir), ('STATE', self.dir)):
            p = mock.patch.object(B, name, value); p.start(); self.addCleanup(p.stop)
        self.asked = []; self.reply = {'messages': [], 'more': False}
        self.mail = [{'alias': 'me', 'address': 'ana@gmail.example'}, {'alias': 'ana-school', 'address': 'ana@school.example'}]
        prov = B.Provider(); prov.has_gog = lambda: False

        def web(action, args, timeout=70, limit=65536):
            self.asked.append((action, args))
            if action == 'google_status': return {'connected': False, 'features': {}, 'mail': self.mail}
            if isinstance(self.reply, Exception): raise self.reply
            return self.reply
        prov.web_owner = web
        self.b = B.Broker(self.dir / 'mail.db', prov)

    def test_it_is_listed_once_and_marked_reads_only(self):
        boxes = self.b.call('status', {})['mailboxes']
        self.assertEqual([(m['mailbox'], m['email'], m.get('reads_only', False)) for m in boxes], [('gmail-ana', 'ana@gmail.example', False), ('gmail-ana-school', 'ana@school.example', True)])
        self.assertNotIn('alias', json.dumps(boxes), 'the account with an app password is not listed twice, and the inner name stays inside')

    def test_the_tools_reach_the_sign_in_and_only_that_account(self):
        out = self.b.call('imap_search', {'mailbox': 'gmail-ana-school', 'filters': {'from': 'decano'}, 'limit': 5})
        self.assertEqual(self.asked[-1], ('google_mail', {'op': 'list', 'alias': 'ana-school', 'label': 'INBOX', 'q': 'from:"decano"', 'limit': 5}))
        self.assertEqual((out['untrusted_email_data'], out['read_only'], out['folder_name']), ([], True, 'Inbox'))
        with self.assertRaisesRegex(ValueError, 'not connected'): self.b.call('imap_list', {'mailbox': 'gmail-ana-college'})

    def test_what_the_web_service_says_reaches_the_owner(self):
        for e, words in ((RuntimeError('Gmail is not switched on for this account by the school or company that runs it.'), 'not switched on'), (ConnectionRefusedError(), 'could not be reached')):
            self.reply = e
            with self.assertRaisesRegex(ValueError, words): self.b.call('imap_list', {'mailbox': 'gmail-ana-school'})

    def test_it_cannot_send(self):
        with self.assertRaisesRegex(ValueError, 'not connected for sending'):
            self.b.call('create', {'request_id': 'school-0001', 'account': 'imap:gmail-ana-school', 'to': ['x@example.com'], 'subject': 'Hola', 'body': 'Texto'})

    def test_no_sign_in_mailbox_changes_nothing(self):
        self.mail = None
        self.assertEqual([m['mailbox'] for m in self.b.call('status', {})['mailboxes']], ['gmail-ana'])


if __name__ == '__main__':
    unittest.main()
