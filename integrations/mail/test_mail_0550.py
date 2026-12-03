"""mail 0.9.6 (Dec 1): the iCloud attachment send that came back send_uncertain, and the sender name (synthetic only)."""
import mail_test_env  # noqa: F401
import email.policy
import importlib.util
import os
import sys
import tempfile
import unittest
from email.parser import BytesParser
from pathlib import Path

from test_broker import Fake

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'icloud-relay'))
import relay  # noqa: E402

PDF = b'%PDF-1.7\n' + bytes(range(256)) * 9000   # ~2.3 MB, the size of the approved file


class Mail0550(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.old = os.environ.get('PROCURATOR_MEDIA_ROOT')
        os.environ['PROCURATOR_MEDIA_ROOT'] = str(Path(self.tmp.name) / 'media')
        self.addCleanup(lambda: os.environ.pop('PROCURATOR_MEDIA_ROOT', None) if self.old is None else os.environ.__setitem__('PROCURATOR_MEDIA_ROOT', self.old))
        spec = importlib.util.spec_from_file_location('mailbroker0550', Path(__file__).with_name('broker.py'))
        self.m = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.m)
        import media
        importlib.reload(media)
        self.media = media.Media(Path(self.tmp.name) / 'media')
        self.p = Fake(); self.p.icloud_ready = True
        self.b = self.m.Broker(Path(self.tmp.name) / 'mail.db', self.p)
        self.ref = self.media.put(PDF, 'Report.pdf')['ref']
        self.args = {'request_id': 'files-0550-001', 'account': 'icloud', 'to': ['owner@example.com'], 'subject': 'Files', 'body': 'Attached.'}

    def draft(self, **extra):
        return self.b.call('create', {**self.args, **extra})

    def sent(self):
        return BytesParser(policy=email.policy.default).parsebytes(self.p.icloud_sends[-1])

    def test_sender_name_shows_in_review_and_header_and_passes_the_relay(self):
        with self.assertRaisesRegex(ValueError, 'Only the owner'):
            self.b.call('mail_name_set', {'name': 'X'})
        self.assertEqual(self.b.call('mail_name_set', {'name': 'Jane  Doe, MD'}, True)['name'], 'Jane Doe, MD')
        d = self.draft()
        self.assertEqual(d['draft']['from_name'], 'Jane Doe, MD')
        self.b.call('review', {'id': d['id']})
        self.assertIn('From: Jane Doe, MD <owner@icloud.example>', self.p.reviews[-1])
        self.b.call('send', {'id': d['id'], 'hash': d['hash']}, True)
        self.assertEqual(str(self.sent()['From']), '"Jane Doe, MD" <owner@icloud.example>')
        relay.validate({'action': 'send', 'id': d['id'], 'raw': __import__('base64').b64encode(self.p.icloud_sends[-1]).decode(),
                        'sha256': __import__('hashlib').sha256(self.p.icloud_sends[-1]).hexdigest()})
        for bad in ('Evil <x@y.com>', 'a"b', 'x' * 81):
            with self.assertRaises(ValueError):
                self.b.call('mail_name_set', {'name': bad}, True)
        self.b.call('mail_name_set', {'name': ''}, True)
        self.assertNotIn('from_name', self.draft(request_id='files-0550-002')['draft'])

    def test_old_relay_keeps_address_only_and_refuses_files_before_any_send(self):
        self.b.call('mail_name_set', {'name': 'Jane Doe, MD'}, True)
        self.p.relay_features = set()          # relay 1: plain text, bare address
        self.assertNotIn('from_name', self.draft()['draft'])
        self.assertEqual(self.b.call('mail_name', {})['name'], 'Jane Doe, MD')
        self.assertIn('from_name', self.b.call('create', {**self.args, 'request_id': 'files-0550-003', 'account': 'gmail'})['draft'])

    def test_the_failed_send_now_goes_through_relay_2(self):
        if self.ref is None:
            self.skipTest('media store API differs')
        d = self.draft(request_id='files-0550-004', attachments=[self.ref])
        self.b.call('review', {'id': d['id']})
        self.assertEqual(self.b.call('send', {'id': d['id'], 'hash': d['hash']}, True)['status'], 'sent')
        raw = self.p.icloud_sends[-1]
        self.assertGreater(len(raw), relay.MAX_BYTES // 100)
        envelope, _ = relay.validate({'action': 'send', 'id': d['id'], 'raw': __import__('base64').b64encode(raw).decode(),
                                      'sha256': __import__('hashlib').sha256(raw).hexdigest()})
        self.assertEqual(envelope[0], 'owner@example.com')
        self.assertEqual([p.get_payload(decode=True) for p in self.sent().iter_attachments()], [PDF])

    def test_old_relay_refuses_the_attachment_at_draft_time(self):
        if self.ref is None:
            self.skipTest('media store API differs')
        self.p.relay_features = set()
        with self.assertRaisesRegex(ValueError, 'old version.*--update-relay'):
            self.draft(request_id='files-0550-005', attachments=[self.ref])
        self.p.relay_features = None
        with self.assertRaisesRegex(ValueError, 'Could not confirm'):
            self.draft(request_id='files-0550-006', attachments=[self.ref])
        self.assertEqual(self.p.icloud_sends, [])


if __name__ == '__main__':
    unittest.main()
