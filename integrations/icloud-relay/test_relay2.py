"""Relay 2 (Dec 1): the 2.2 MB PDF send that was refused, a display name, and what stays refused."""
import base64
from email.message import EmailMessage
from email.headerregistry import Address
from email import policy
from email.parser import BytesParser
import hashlib
from pathlib import Path
import tempfile
import unittest
import relay

PDF = b'%PDF-1.7\n' + bytes(range(256)) * 9000   # ~2.3 MB, like the approved attachment


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.calls = []
        self.worker = relay.Relay(Path(self.temp.name), lambda w, r, p: self.calls.append((w, r)) or {})

    def message(self, name=None, files=((PDF, 'Report.pdf'),), sender=relay.ACCOUNT):
        m = EmailMessage(policy=policy.SMTP)
        m['From'] = Address(display_name=name, addr_spec=sender) if name else sender
        m['To'] = 'owner@example.com'; m['Subject'] = 'Files'; m['Message-ID'] = '<procurator-' + 'b' * 16 + '@' + relay.ACCOUNT.rsplit('@', 1)[1] + '>'
        m.set_content('See attached.')
        for data, filename in files:
            m.add_attachment(data, maintype='application', subtype='pdf', filename=filename)
        return m.as_bytes()

    def send(self, raw):
        return self.worker.execute({'action': 'send', 'id': 'b' * 16, 'raw': base64.b64encode(raw).decode(),
                                    'sha256': hashlib.sha256(raw).hexdigest(), 'password': 'private-app-password'})

    def test_two_pdfs_with_display_name_are_sent_intact(self):
        raw = self.message('the owner, MD', ((PDF, 'Report.pdf'), (b'%PDF-1.4 small', 'Note.pdf')))
        self.assertGreater(len(raw), 65536)
        self.assertEqual(self.send(raw)['status'], 'sent')
        wire = BytesParser(policy=policy.default).parsebytes(self.calls[0][0])
        self.assertEqual(wire['From'].addresses[0].display_name, 'the owner, MD')
        got = [(p.get_filename(), p.get_payload(decode=True)) for p in wire.iter_attachments()]
        self.assertEqual(got, [('Report.pdf', PDF), ('Note.pdf', b'%PDF-1.4 small')])

    def test_the_message_id_carries_the_accounts_own_domain(self):
        # Dec 3: an iCloud account can be @me.com or @mac.com; the broker writes the sender's own domain into the Message-ID.
        saved = relay.ACCOUNT
        try:
            relay.ACCOUNT = 'someone@me.com'
            raw = self.message(sender='someone@me.com')
            self.assertEqual(self.send(raw)['status'], 'sent')
            wrong = raw.replace(b'@me.com>', b'@icloud.com>')
            with self.assertRaisesRegex(ValueError, 'identity'):
                relay.validate({'action': 'send', 'id': 'b' * 16, 'raw': base64.b64encode(wrong).decode(), 'sha256': hashlib.sha256(wrong).hexdigest()})
        finally:
            relay.ACCOUNT = saved

    def test_accented_name_and_plain_text_still_work(self):
        self.assertEqual(self.send(self.message('the owner', files=()))['status'], 'sent')

    def test_still_refused(self):
        bad = [self.message(sender='other@icloud.com'), self.message('Evil <x@y.com>'),
               self.message(files=[(b'x', 'f%d.pdf' % i) for i in range(11)])]
        html = EmailMessage(policy=policy.SMTP); html['From'] = relay.ACCOUNT; html['To'] = 'o@example.com'; html['Subject'] = 's'
        html['Message-ID'] = '<procurator-' + 'b' * 16 + '@' + relay.ACCOUNT.rsplit('@', 1)[1] + '>'; html.set_content('<b>x</b>', subtype='html')
        bad.append(html.as_bytes())
        for raw in bad:
            with self.assertRaises(ValueError):
                self.send(raw)
        self.assertEqual(self.calls, [])

    def test_size_ceiling_and_check_reports_features(self):
        with self.assertRaises(ValueError):
            relay.validate({'action': 'send', 'id': 'b' * 16, 'raw': base64.b64encode(b'x' * (relay.MAX_BYTES + 1)).decode(), 'sha256': '0' * 64})
        ready = relay.Relay(Path(self.temp.name), lambda *a: {}).execute({'action': 'check', 'password': 'private-app-password'})
        self.assertEqual((ready['relay_version'], ready['features']), (2, ['attachments', 'display_name']))


if __name__ == '__main__':
    unittest.main()
