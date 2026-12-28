"""0.33.0 library autosave, broker side: library_capture is owner-only, always consumes the inbox file, honors /library auto,
dedupes, reports refusals, and library_attach only hands out what the media store accepts."""
import base64, os, shutil, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as broker_mod
from broker import Broker
from test_broker import Provider
import library_notify
import test_drive_mirror as tdm

PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 64
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n' + b'x' * 40


class AutosaveBroker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name) / 'run'
        (self.run_dir / 'inbox').mkdir(parents=True)
        self.old_run = broker_mod.RUN
        broker_mod.RUN = self.run_dir
        self.p = Provider()
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', self.p)
        self.b.library_parts()
        self.sent = []
        self.b.library_notifier.send = self.sent.append
        self.n = 0

    def tearDown(self):
        # Cancel pending 'Saved to your library' timers so they do not fire after the temp folder is gone
        # (they printed 'sqlite3.OperationalError: unable to open database file' after the tests).
        for slot in list(getattr(self.b.library_notifier, 'pending', {}).values()):
            t = slot.get('timer') if isinstance(slot, dict) else None
            if t: t.cancel()
        broker_mod.RUN = self.old_run
        self.tmp.cleanup()

    def drop(self, data):
        self.n += 1
        name = '%032x.bin' % self.n
        (self.run_dir / 'inbox' / name).write_bytes(data)
        return name

    def capture(self, data, name='note.txt', origin='run1', privileged=True):
        f = self.drop(data)
        r = self.b.call('library_capture', {'file': f, 'name': name, 'origin_ref': origin}, privileged)
        return f, r

    def test_model_socket_cannot_capture(self):
        f = self.drop(b'hello world')
        with self.assertRaises(Exception):
            self.b.call('library_capture', {'file': f, 'name': 'a.txt'}, False)

    def test_saves_and_consumes_inbox(self):
        f, r = self.capture(b'The pilot sites start in Q1 across three clinics.', 'pilot.txt')
        self.assertTrue(r['saved'])
        self.assertFalse((self.run_dir / 'inbox' / f).exists())
        self.assertEqual(r['item']['source'], 'telegram')
        hits = self.b.call('library_search', {'query': 'pilot clinics'}, False)['hits']
        self.assertEqual(hits[0]['item'], r['item']['id'])

    def test_duplicate_and_notification(self):
        self.capture(b'same words in the file', 'a.txt', 'm1')
        _, r = self.capture(b'same words in the file', 'b.txt', 'm1')
        self.assertTrue(r['duplicate'] and not r['saved'])
        text = self.b.library_notifier.flush('m1')
        self.assertIn('Saved to your library: a.txt', text)
        self.assertIn('1 already there', text)
        self.assertEqual(self.sent, [text])

    def test_autosave_off_still_deletes_inbox(self):
        self.b.call('library_setting', {'key': 'auto', 'value': False}, True)
        f, r = self.capture(b'text that should not be kept')
        self.assertFalse(r['saved'])
        self.assertFalse((self.run_dir / 'inbox' / f).exists())
        self.assertEqual(self.b.call('library_recent', {}, False)['items'], [])

    def test_refusal_is_reported_not_raised(self):
        _, r = self.capture(b'OggS' + b'\0' * 24 + b'OpusHead' + b'\0' * 40, 'voice.ogg', 'm2')
        self.assertFalse(r['saved'])
        text = self.b.library_notifier.flush('m2')
        self.assertIn('Not saved to the library: voice.ogg', text)

    def test_quiet_silences_saved_line_but_not_refusals(self):
        self.b.call('library_setting', {'key': 'quiet', 'value': True}, True)
        self.capture(b'quiet file body here', 'q.txt', 'm3')
        self.assertEqual(self.b.library_notifier.flush('m3'), '')

    def test_bad_inbox_name_rejected(self):
        with self.assertRaises(Exception):
            self.b.call('library_capture', {'file': '../etc/passwd', 'name': 'x'}, True)

    def test_recent_and_list_filters(self):
        self.capture(b'first telegram file body', 'one.txt')
        r = self.b.call('library_recent', {'limit': 5, 'source': 'telegram'}, False)
        self.assertEqual([i['title'] for i in r['items']], ['one.txt'])
        self.assertEqual(self.b.call('library_list', {'source': 'email'}, False)['total'], 0)

    # The library refuses PDFs when the server's PDF tools are missing; a Mac usually has none (the droplet has them,
    # and the deploy reruns this suite there), so this case runs only where pdftotext is installed, like test_extract.
    @unittest.skipUnless(shutil.which('pdftotext'), 'pdftotext not installed here (the server has it)')
    def test_attach_pdf_and_text_ok_and_unknown_refused(self):
        _, pdf = self.capture(PDF, 'contract.pdf')
        out = self.b.call('library_attach', {'item': pdf['item']['id']}, False)
        self.assertTrue(out['ref'].startswith('m_'))
        # Mail release A1 (Dec 21): email carries plain text, CSV and calendar files, so a library text file attaches too.
        _, txt = self.capture(b'plain text document body', 'plain.txt')
        self.assertTrue(self.b.call('library_attach', {'item': txt['item']['id']}, False)['ref'].startswith('m_'))
        _, blob = self.capture(b'\x7fELF\x02\x01\x01\x00' + bytes(range(256)) * 4, 'tool.bin')
        with self.assertRaises(Exception) as cm:
            self.b.call('library_attach', {'item': blob['item']['id']}, False)
        self.assertIn('cannot be attached', str(cm.exception))

    def test_drive_mirror_owner_action_and_capture(self):
        fake, oauth = tdm.FakeDrive(), tdm.FakeOAuth()
        self.b._social = {'oauth': oauth}
        self.b.library_mirror().http = fake.http
        with self.assertRaises(Exception):
            self.b.call('library_drive', {'op': 'on'}, False)
        self.assertFalse(self.b.call('library_drive', {'op': 'status'}, True)['enabled'])
        self.assertEqual(self.b.library_drive_tick(), 0)
        self.assertTrue(self.b.call('library_drive', {'op': 'on'}, True)['enabled'])
        _, r = self.capture(b'Meeting notes about the tender schedule', 'notes.txt')
        self.assertEqual(self.b.library_drive_tick(), 1)
        self.assertEqual(self.b.library_parts().item(r['item']['id'])['drive_status'], 'mirrored')
        self.assertEqual([f['name'] for f in fake.uploaded()], ['notes.txt'])
        titles = [e['title'] for e in self.b.activity.search({'query': 'Copied to Drive'})['entries']]
        self.assertEqual(titles, ['Copied to Drive: notes.txt'])
        self.assertEqual(self.b.call('library_drive', {'op': 'off'}, True)['enabled'], False)
        with self.assertRaises(Exception):
            self.b.call('library_drive', {'op': 'nonsense'}, True)

    def ingest(self, key, data, name='quote.txt'):
        f = self.drop(data)
        return self.b.call('doc_ingest', {'key': key, 'kind': 'auto', 'file': f, 'name': name}, False)

    def test_email_attachments_are_saved_only_when_the_owner_turns_it_on(self):
        lib = self.b.library_parts()
        self.assertFalse(lib.settings()['attachments'])
        r = self.ingest('gmail:m1:aaaa', b'Quote for the generator: 4,200 USD, valid 30 days.')
        self.assertEqual(r['status'], 'file_read'); self.assertNotIn('saved_to_library', r)
        self.assertEqual(lib.list()['total'], 0)
        self.b.call('library_setting', {'key': 'attachments', 'value': True}, True)
        r = self.ingest('gmail:m2:bbbb', b'Invoice 1042 for the pump, due December 3.', 'invoice.txt')
        self.assertEqual(r['status'], 'file_read'); self.assertTrue(r['saved_to_library'])
        it = lib.list()['items'][0]
        self.assertEqual((it['source'], it['collection'], it['use_packets'], it['title']), ('email', 'email', False, 'invoice.txt'))
        self.assertEqual(self.b.call('library_search', {'query': 'pump invoice'}, False)['hits'][0]['item'], it['id'])
        self.assertEqual(self.ingest('gmail:m3:cccc', b'Invoice 1042 for the pump, due December 3.', 'copy.txt')['saved_to_library'], True)
        self.assertEqual(lib.list()['total'], 1, 'same file content, one copy')
        self.assertEqual(self.sent, [], 'nothing is announced in Telegram')

    def test_only_gmail_attachments_never_drive_or_other_reads(self):
        self.b.call('library_setting', {'key': 'attachments', 'value': True}, True)
        r = self.ingest('drive:file1@v1', b'Drive document body about the budget.')
        self.assertNotIn('saved_to_library', r)
        self.assertEqual(self.b.library_parts().list()['total'], 0)
        r = self.ingest('gmail:m9:zzzz', bytes(range(128, 256)) * 3, 'sheet.bin')
        self.assertTrue(r['saved_to_library'], 'a file the library cannot read is still kept as an original')
        self.assertEqual(self.b.library_parts().list()['items'][0]['status'], 'stored_only')


if __name__ == '__main__':
    unittest.main()
