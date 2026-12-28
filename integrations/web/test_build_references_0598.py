"""0.59.8: the broker side of a build's reference files, and reading build material with owner_file_read.
library_reference is an owner-socket action: it tells what the approval is bound to (name, size, sha256) and hands each original
over through the inbox folder, never through the socket."""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as broker_mod
from broker import Broker
from test_broker import Provider
from test_devfiles_0598 import PROJECT, tar_of, zip_of


class References(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name) / 'run'
        (self.run_dir / 'inbox').mkdir(parents=True)
        self.old_run = broker_mod.RUN
        broker_mod.RUN = self.run_dir
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', Provider())
        self.lib = self.b.library_parts()
        self.b.library_notifier.send = lambda *_: None
        self.n = 0

    def tearDown(self):
        for slot in list(getattr(self.b.library_notifier, 'pending', {}).values()):
            t = slot.get('timer') if isinstance(slot, dict) else None
            if t:
                t.cancel()
        broker_mod.RUN = self.old_run
        self.tmp.cleanup()

    def drop(self, data):
        self.n += 1
        name = '%032x.bin' % self.n
        (self.run_dir / 'inbox' / name).write_bytes(data)
        return name

    def test_the_model_socket_cannot_ask_for_reference_files(self):
        it = self.lib.capture(b'print(1)\n', 'main.py')
        with self.assertRaisesRegex(Exception, 'Only the owner'):
            self.b.call('library_reference', {'items': [it['id']]}, False)
        self.assertEqual(list((self.run_dir / 'inbox').iterdir()), [])

    def test_metadata_is_what_the_approval_is_bound_to(self):
        raw = zip_of(PROJECT)
        a, b = self.lib.capture(raw, 'site.zip'), self.lib.capture(b'<?php echo 1;', 'index.php')
        out = self.b.call('library_reference', {'items': [a['id'], b['id']]}, True)['items']
        self.assertEqual([(r['id'], r['name'], r['bytes'], r['sha256']) for r in out],
                         [(a['id'], 'site.zip', len(raw), hashlib.sha256(raw).hexdigest()), (b['id'], 'index.php', 13, hashlib.sha256(b'<?php echo 1;').hexdigest())])
        self.assertNotIn('file', out[0])
        self.assertEqual(list((self.run_dir / 'inbox').iterdir()), [], 'nothing is written without export')

    def test_export_hands_each_original_over_through_the_inbox(self):
        raw = tar_of(PROJECT)
        it = self.lib.capture(raw, 'site.tar.gz')
        out = self.b.call('library_reference', {'items': [it['id']], 'export': True}, True)['items'][0]
        self.assertRegex(out['file'], r'^[a-f0-9]{32}\.bin$')
        p = self.run_dir / 'inbox' / out['file']
        self.assertEqual(p.read_bytes(), raw)
        self.assertEqual(oct(p.stat().st_mode & 0o777), '0o640')

    def test_items_the_conversation_may_not_read_are_refused(self):
        it = self.lib.capture(b'SELECT 1;', 'q.sql')
        self.lib.update(it['id'], {'use_chat': False})
        with self.assertRaisesRegex(Exception, 'not shared with conversations'):
            self.b.call('library_reference', {'items': [it['id']], 'export': True}, True)
        for bad in ([], ['lib_000000000000'], [it['id'], it['id']], ['lib_%012x' % i for i in range(11)], 'lib_x', [5]):
            with self.assertRaises(Exception):
                self.b.call('library_reference', {'items': bad}, True)
        self.assertEqual(list((self.run_dir / 'inbox').iterdir()), [])

    def test_owner_file_read_opens_an_archive_as_its_list_then_each_file(self):
        r = self.b.call('doc_ingest', {'key': 'file:' + 'a' * 40, 'kind': 'auto', 'file': self.drop(zip_of(PROJECT)), 'name': 'site.zip'}, False)
        self.assertEqual(r['status'], 'file_read')
        self.assertIn('Archive site.zip (zip): 5 files', r['content'])
        self.assertIn('===== site/app.py =====', r['content'])
        self.assertIn('return 42', r['content'])
        r = self.b.call('doc_ingest', {'key': 'file:' + 'b' * 40, 'kind': 'auto', 'file': self.drop(tar_of(PROJECT)), 'name': 'site.tgz'}, False)
        self.assertIn('Archive site.tgz (tar)', r['content'])

    def test_owner_file_read_reads_source_in_older_encodings_and_says_why_a_broken_archive_is_not_opened(self):
        r = self.b.call('doc_ingest', {'key': 'file:' + 'c' * 40, 'kind': 'auto', 'file': self.drop('<?php // se\xf1al ?>'.encode('cp1252')), 'name': 'index.php'}, False)
        self.assertEqual(r['status'], 'file_read')
        self.assertIn('señal', r['content'])
        r = self.b.call('doc_ingest', {'key': 'file:' + 'd' * 40, 'kind': 'auto', 'file': self.drop(b'PK\x03\x04' + b'\x00' * 60), 'name': 'broken.zip'}, False)
        self.assertEqual(r['status'], 'file_not_extractable')
        self.assertIn('could not be opened', r['note'])


if __name__ == '__main__':
    unittest.main()
