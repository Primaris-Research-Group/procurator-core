"""0.34.0 Drive inbox, broker and library side: owner-only, folder links and ids, refusal of the mirror's own folder, plan/seen logic
(versions, errors, baseline, limits, mirrored copies), captures with source drive, and the loop guards."""
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as broker_mod
from broker import Broker
from test_broker import Provider
import library as library_mod
from library import Library, LibraryError, drive_folder_id

FOLDER = '1AbCdEfGhIjKlMnOpQrStUvWxYz012345'
LINK = 'https://drive.google.com/drive/folders/' + FOLDER + '?usp=sharing'


def f(i, name=None, version='2026-11-09T10:00:00Z', mime='text/plain', size=20, **kw):
    return {'id': 'FILEID%05d_abc' % i, 'name': name or 'doc%d.txt' % i, 'mime': mime, 'size': size, 'version': version, **kw}


class FolderIds(unittest.TestCase):
    def test_forms(self):
        for v in (FOLDER, LINK, 'https://drive.google.com/drive/u/0/folders/%s' % FOLDER, 'https://drive.google.com/open?id=' + FOLDER):
            self.assertEqual(drive_folder_id(v), FOLDER)
        for v in ('', 'root', 'sharedwithme', 'short', 'https://example.com/x y', None):
            with self.assertRaises(LibraryError):
                drive_folder_id(v)


class InboxLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = [1000.0]
        self.lib = Library(Path(self.tmp.name) / 'library', now=lambda: self.t[0])

    def tearDown(self):
        self.tmp.cleanup()

    def test_off_by_default_and_plan_is_empty(self):
        self.assertFalse(self.lib.inbox_status()['enabled'])
        self.assertEqual(self.lib.inbox_plan([f(1)])['fetch'], [])

    def test_refuses_the_mirror_folder(self):
        self.lib.set_drive_config({'enabled': True, 'root_id': FOLDER, 'folders': {'uploads': 'SubFolder0001234'}})
        with self.assertRaisesRegex(LibraryError, 'mirror folder'):
            self.lib.inbox_enable(LINK)
        with self.assertRaisesRegex(LibraryError, 'mirror folder'):
            self.lib.inbox_enable('SubFolder0001234')
        self.lib.inbox_enable('OtherFolder000123456')
        self.assertTrue(self.lib.inbox_status()['enabled'])

    def test_plan_fetches_unseen_then_remembers(self):
        self.lib.inbox_enable(FOLDER)
        files = [f(1), f(2)]
        plan = self.lib.inbox_plan(files)
        self.assertEqual([x['id'] for x in plan['fetch']], [files[0]['id'], files[1]['id']])
        for x in plan['fetch']:
            self.lib.inbox_mark(x['id'], x['version'], 'saved', item='lib_x')
        self.assertEqual(self.lib.inbox_plan(files)['fetch'], [])
        # a changed file (new modified time) is fetched again
        changed = [f(1, version='2026-11-10T08:00:00Z'), f(2)]
        self.assertEqual([x['id'] for x in self.lib.inbox_plan(changed)['fetch']], [files[0]['id']])

    def test_never_fetches_folders_trashed_oversize_empty_or_other_google_types(self):
        self.lib.inbox_enable(FOLDER)
        files = [f(1, mime='application/vnd.google-apps.folder'), f(2, trashed=True), f(3, size=library_mod.MAX_UPLOAD + 1), f(4, size=0),
                 f(5, mime='application/vnd.google-apps.form'), f(6, mime='application/vnd.google-apps.shortcut'),
                 f(7, mime='application/vnd.google-apps.document', size=None), {'id': 'bad id', 'name': 'x'}, 'junk']
        plan = self.lib.inbox_plan(files)
        self.assertEqual([x['id'] for x in plan['fetch']], [files[6]['id']])
        # remembered: not looked at again, and listed as skipped once
        self.assertEqual([x['id'] for x in self.lib.inbox_plan(files)['fetch']], [files[6]['id']])
        self.assertGreaterEqual(self.lib.inbox_status()['counts'].get('skipped', 0), 3)

    def test_per_pull_limit_reports_remaining(self):
        self.lib.inbox_enable(FOLDER)
        plan = self.lib.inbox_plan([f(i) for i in range(1, 26)])
        self.assertEqual(len(plan['fetch']), library_mod.INBOX_PER_PULL)
        self.assertEqual(plan['remaining'], 15)

    def test_errors_retry_three_times_then_wait_for_a_new_version(self):
        self.lib.inbox_enable(FOLDER)
        one = f(1)
        for _ in range(library_mod.INBOX_MAX_TRIES):
            self.assertEqual(len(self.lib.inbox_plan([one])['fetch']), 1)
            self.lib.inbox_mark(one['id'], one['version'], 'error', reason='network')
        self.assertEqual(self.lib.inbox_plan([one])['fetch'], [])
        self.assertEqual(len(self.lib.inbox_plan([f(1, version='newer')])['fetch']), 1)

    def test_not_existing_marks_current_files_seen_and_takes_new_ones(self):
        self.lib.inbox_enable(FOLDER, existing=False)
        old = [f(1), f(2)]
        self.assertEqual(self.lib.inbox_plan(old)['fetch'], [])
        new = old + [f(3)]
        self.assertEqual([x['id'] for x in self.lib.inbox_plan(new)['fetch']], [new[2]['id']])

    def test_files_the_mirror_uploaded_are_never_pulled_back(self):
        self.lib.inbox_enable('OtherFolder000123456')
        it = self.lib.capture(b'a note about the budget review meeting', 'budget.txt')
        self.lib.drive_set(it['id'], 'mirrored', drive_id='FILEID00001_abc')
        self.assertEqual(self.lib.inbox_plan([f(1)])['fetch'], [])

    def test_changing_folder_forgets_the_old_seen_list(self):
        self.lib.inbox_enable(FOLDER)
        self.lib.inbox_mark('FILEID00001_abc', 'v', 'saved')
        self.lib.inbox_enable('AnotherFolder0123456789')
        self.assertEqual(self.lib.inbox_status()['counts'], {})

    def test_pause_stops_planning(self):
        self.lib.inbox_enable(FOLDER)
        self.lib.inbox_set_paused('paused')
        self.assertEqual(self.lib.inbox_plan([f(1)])['fetch'], [])
        self.lib.inbox_set_paused(None)
        self.assertEqual(len(self.lib.inbox_plan([f(1)])['fetch']), 1)


class InboxBroker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name) / 'run'
        (self.run_dir / 'inbox').mkdir(parents=True)
        self.old_run = broker_mod.RUN
        broker_mod.RUN = self.run_dir
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', Provider())
        self.lib = self.b.library_parts()
        self.sent = []
        self.b.library_notifier.send = self.sent.append
        self.n = 0

    def tearDown(self):
        broker_mod.RUN = self.old_run
        self.tmp.cleanup()

    def drop(self, data):
        self.n += 1
        name = '%032x.bin' % self.n
        (self.run_dir / 'inbox' / name).write_bytes(data)
        return name

    def cap(self, data, fid, name='plan.txt', version='2026-11-09T10:00:00Z', origin='drive:t1', privileged=True):
        return self.b.call('library_capture', {'file': self.drop(data), 'name': name, 'source': 'drive', 'origin_ref': origin,
                                              'drive_file_id': fid, 'drive_version': version}, privileged)

    def test_model_socket_cannot_use_the_inbox(self):
        for action, args in (('library_inbox', {'op': 'on', 'folder': FOLDER}), ('library_inbox', {'op': 'status'})):
            with self.assertRaises(Exception):
                self.b.call(action, args, False)

    def test_capture_from_drive_needs_the_inbox_on_and_still_consumes_the_file(self):
        fid = 'FILEID00001_abc'
        name = self.drop(b'text that should not be kept')
        r = self.b.call('library_capture', {'file': name, 'name': 'a.txt', 'source': 'drive', 'drive_file_id': fid}, True)
        self.assertFalse(r['saved'])
        self.assertFalse((self.run_dir / 'inbox' / name).exists())
        self.assertEqual(self.b.call('library_list', {'scope': 'owner'}, True)['items'], [])

    def test_full_cycle(self):
        st = self.b.call('library_inbox', {'op': 'on', 'folder': LINK, 'name': 'Drop here', 'collection': 'drive'}, True)
        self.assertTrue(st['enabled'] and st['folder'] == FOLDER and st['link'].endswith(FOLDER))
        plan = self.b.call('library_inbox', {'op': 'plan', 'files': [f(1, name='lease.txt')]}, True)
        self.assertEqual(plan['fetch'][0]['name'], 'lease.txt')
        r = self.cap(b'The lease renews on March 1 and rent rises three percent.', plan['fetch'][0]['id'], 'lease.txt', plan['fetch'][0]['version'])
        self.assertTrue(r['saved'])
        self.assertEqual(r['item']['source'], 'drive')
        self.assertEqual(r['item']['collection'], 'drive')
        self.assertEqual(self.b.call('library_inbox', {'op': 'plan', 'files': [f(1, name='lease.txt')]}, True)['fetch'], [])
        self.assertIn('Saved to your library: lease.txt', self.b.library_notifier.flush('drive:t1'))
        hit = self.b.call('library_search', {'query': 'lease renews rent'}, False)['hits'][0]
        self.assertEqual(hit['item'], r['item']['id'])

    def test_duplicate_content_is_remembered_and_not_saved_twice(self):
        self.b.call('library_inbox', {'op': 'on', 'folder': FOLDER}, True)
        a = self.cap(b'identical words in both files', 'FILEID00001_abc')
        b = self.cap(b'identical words in both files', 'FILEID00002_abc', origin='drive:t2')
        self.assertTrue(a['saved'] and b['duplicate'])
        self.assertEqual(self.b.call('library_inbox', {'op': 'plan', 'files': [f(1), f(2)]}, True)['fetch'], [])

    def test_refused_file_is_remembered_with_the_reason(self):
        self.b.call('library_inbox', {'op': 'on', 'folder': FOLDER}, True)
        r = self.cap(b'', 'FILEID00001_abc', 'empty.txt')
        self.assertFalse(r['saved'])
        self.assertEqual(self.b.call('library_inbox', {'op': 'plan', 'files': [f(1)]}, True)['fetch'], [])
        self.assertEqual(self.b.call('library_inbox', {'op': 'status'}, True)['counts'], {'refused': 1})

    def test_mark_only_accepts_error_or_skipped_and_valid_ids(self):
        self.b.call('library_inbox', {'op': 'on', 'folder': FOLDER}, True)
        with self.assertRaises(ValueError):
            self.b.call('library_inbox', {'op': 'mark', 'file_id': 'FILEID00001_abc', 'outcome': 'saved'}, True)
        with self.assertRaises(ValueError):
            self.b.call('library_inbox', {'op': 'mark', 'file_id': '../x', 'outcome': 'error'}, True)
        self.assertTrue(self.b.call('library_inbox', {'op': 'mark', 'file_id': 'FILEID00001_abc', 'outcome': 'error', 'reason': 'x'}, True)['ok'])

    def test_off_and_done_and_mirror_folder_refusal(self):
        with self.assertRaisesRegex(ValueError, 'Give the Drive folder'):
            self.b.call('library_inbox', {'op': 'on', 'folder': 'not a folder'}, True)
        self.lib.set_drive_config({'enabled': True, 'root_id': FOLDER})
        with self.assertRaisesRegex(ValueError, 'mirror folder'):
            self.b.call('library_inbox', {'op': 'on', 'folder': FOLDER}, True)
        self.b.call('library_inbox', {'op': 'on', 'folder': 'OtherFolder000123456'}, True)
        st = self.b.call('library_inbox', {'op': 'done', 'error': 'Google fetch failed'}, True)
        self.assertEqual(st['last_error'], 'Google fetch failed')
        self.assertFalse(self.b.call('library_inbox', {'op': 'off'}, True)['enabled'])


if __name__ == '__main__':
    unittest.main()
