"""Library autosave (web 0.33.0): capture() from files the owner sends in Telegram. Synthetic data only."""
import json
import sqlite3
import tempfile
import time
import unittest
from email.message import EmailMessage
from pathlib import Path

import library
from library import Library, LibraryError

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 40
OGG = b'OggS' + b'\x00' * 40


def eml(subject='Rotation Schedule', attach=None):
    m = EmailMessage()
    m['From'] = 'sender@example.com'
    m['To'] = 'owner@example.com'
    m['Subject'] = subject
    m['Date'] = 'Mon, 02 Nov 2026 09:15:00 -0500'
    m['Message-ID'] = '<abc123@example.com>'
    m.set_content('The July block starts on the first. Bring the badge to the front desk.')
    for fname, ctype, data in attach or []:
        main, sub = ctype.split('/')
        m.add_attachment(data, maintype=main, subtype=sub, filename=fname)
    return m.as_bytes()


class Disk:
    def __init__(self, total=100 * 2**30, free=50 * 2**30):
        self.total, self.free = total, free

    def __call__(self, _path):
        return self.total, self.total - self.free, self.free


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.disk = Disk()
        self.t = [1_800_000_000.0]
        self.lib = Library(Path(self.tmp.name) / 'library', now=lambda: self.t[0], disk=self.disk)

    def test_text_file_is_saved_to_uploads_chat_on_packets_off_unpinned(self):
        it = self.lib.capture(b'# Plan\n\nBring the badge on Monday.', 'plan.md', origin_ref='run-1')
        self.assertEqual((it['source'], it['collection'], it['status']), ('telegram', 'uploads', 'ready'))
        self.assertEqual((it['use_chat'], it['use_packets'], it['pinned']), (True, False, False))
        self.assertEqual(self.lib.search('badge')['hits'][0]['item'], it['id'])
        self.assertEqual(self.lib.search('badge', scope='packets')['hits'], [])      # not shared with packets
        self.assertEqual(self.lib.pinned_context(), '')

    def test_a_resend_is_one_copy_across_collections_and_notes_it_was_seen_again(self):
        a = self.lib.capture(b'same bytes here', 'a.txt')
        self.lib.update(a['id'], {'collection': 'work'})
        b = self.lib.capture(b'same bytes here', 'renamed.txt')
        self.assertTrue(b['duplicate'])
        self.assertEqual(b['id'], a['id'])
        self.assertEqual(self.lib.status()['items'], 1)
        self.assertEqual(self.lib.item(a['id'])['seen_again'], 1)
        for _ in range(25):
            self.lib.capture(b'same bytes here', 'x.txt')
        self.assertEqual(self.lib.item(a['id'])['seen_again'], 20)     # capped

    def test_saved_email_is_decoded_and_its_attachment_gets_its_own_part(self):
        raw = eml(attach=[('schedule.txt', 'text/plain', b'Block A: July 1 to July 28. Night float in August.')])
        it = self.lib.capture(raw, 'Rotation Schedule.eml')
        self.assertEqual((it['status'], it['mime'], it['parts']), ('ready', 'message/rfc822', 2))
        self.assertIn('July block', self.lib.read(it['id'], 0)['text'])
        second = self.lib.read(it['id'], 1)
        self.assertIn('schedule.txt', second['part_title'])
        self.assertIn('Night float', second['text'])
        self.assertEqual(self.lib.read(it['id'], 0)['date'], '2026-11-02')
        self.assertTrue(self.lib.search('night float')['hits'])

    def test_locked_mail_is_kept_as_an_original_without_text(self):
        raw = eml('Workflow Request', attach=[('message.rpmsg', 'application/x-microsoft-rpmsg-message', b'\x00\x01 locked bytes')])
        it = self.lib.capture(raw, 'Workflow Request.eml')
        self.assertEqual((it['status'], it['parts'], it['chars']), ('stored_only', 0, 0))
        self.assertIn('PROTECTED MESSAGE', it['note'])
        self.assertTrue(self.lib.original(it['id'])[0].is_file())
        self.assertEqual(self.lib.search('Workflow')['hits'], [])

    def test_binaries_and_pictures_are_kept_not_refused(self):
        sheet = self.lib.capture(b'PK\x03\x04' + b'\x00' * 60, 'budget.xlsx')
        self.assertEqual((sheet['status'], sheet['kind']), ('stored_only', 'document'))
        self.assertIn('.xlsx', sheet['note'])
        old = self.lib.capture(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00' * 40, 'old.doc')
        self.assertEqual(old['status'], 'stored_only')
        pic = self.lib.capture(PNG, 'screenshot.png')
        self.assertEqual((pic['kind'], pic['mime'], pic['status']), ('image', 'image/png', 'stored_only'))
        self.assertEqual(self.lib.recent(10)['items'][0]['title'], 'screenshot.png')

    def test_voice_notes_are_not_kept_and_videos_and_audio_files_are(self):
        for raw, name in ((b'OggS' + b'\x00' * 24 + b'OpusHead' + b'\x00' * 40, 'voice.ogg'), (b'whatever', 'file_3.oga')):
            with self.assertRaisesRegex(LibraryError, 'voice notes are not kept'):
                self.lib.capture(raw, name)
        self.assertEqual(self.lib.status()['items'], 0)
        for raw, name, mime in ((b'\x00\x00\x00\x18ftypmp42' + b'\x00' * 30, 'clip.mp4', 'video/mp4'), (b'\x00\x00\x00\x14ftypqt  ' + b'\x00' * 30, 'site.mov', 'video/quicktime'), (b'ID3' + b'\x00' * 40, 'talk.mp3', 'audio/mpeg'), (b'OggS' + b'\x00' * 24 + b'\x01vorbis' + b'\x00' * 40, 'song.ogg', 'audio/ogg')):
            it = self.lib.capture(raw, name)      # 0.59.13: any file the owner may ask for again
            self.assertEqual((it['status'], it['mime'], self.lib.original_bytes(it['id'])[0]), ('stored_only', mime, raw), name)

    def test_empty_and_oversize_files_are_refused_with_a_reason(self):
        with self.assertRaisesRegex(LibraryError, 'empty'):
            self.lib.capture(b'', 'a.txt')
        with self.assertRaisesRegex(LibraryError, '25 MB'):
            self.lib.capture(b'x' * (library.MAX_UPLOAD + 1), 'big.txt')

    def test_disk_guard_and_limits_refuse_and_say_why(self):
        self.disk.free = 1 * 2**30
        with self.assertRaisesRegex(LibraryError, 'low on disk'):
            self.lib.capture(b'hello world one', 'a.txt')
        self.disk.free, self.disk.total = 5 * 2**30, 100 * 2**30      # over 2 GB but under 10%
        with self.assertRaisesRegex(LibraryError, 'low on disk'):
            self.lib.capture(b'hello world two', 'a.txt')
        self.disk.free, self.disk.total = 50 * 2**30, 100 * 2**30
        old = library.MAX_ITEMS
        library.MAX_ITEMS = 1
        try:
            self.lib.capture(b'first one', 'a.txt')
            with self.assertRaisesRegex(LibraryError, '1 items'):
                self.lib.capture(b'second one', 'b.txt')
        finally:
            library.MAX_ITEMS = old
        old = library.MAX_ORIGINALS
        library.MAX_ORIGINALS = 50
        try:
            with self.assertRaisesRegex(LibraryError, 'originals would exceed'):
                self.lib.capture(b'y' * 80, 'c.txt')
        finally:
            library.MAX_ORIGINALS = old

    def test_settings_default_validate_and_persist(self):
        self.assertEqual(self.lib.settings(), library.DEFAULTS)
        self.lib.set_setting('auto', 'off')
        self.lib.set_setting('collection', 'Inbox-2026')
        again = Library(Path(self.tmp.name) / 'library', disk=self.disk)
        self.assertEqual(again.settings(), {**library.DEFAULTS, 'auto': False, 'collection': 'inbox-2026'})
        with self.assertRaisesRegex(LibraryError, 'short name'):
            self.lib.set_setting('collection', 'Bad Name!')
        with self.assertRaisesRegex(LibraryError, 'Unknown'):
            self.lib.set_setting('pinned', True)
        it = self.lib.capture(b'goes to the new collection', 'n.txt')
        self.assertEqual(it['collection'], 'inbox-2026')

    def test_a_0_28_database_is_migrated_in_place_and_keeps_its_items(self):
        root = Path(self.tmp.name) / 'old'
        root.mkdir()
        db = sqlite3.connect(root / 'library.sqlite3')
        db.executescript('''CREATE TABLE items(id TEXT PRIMARY KEY, title TEXT, kind TEXT, source TEXT, collection TEXT, mime TEXT,
            bytes INTEGER, sha256 TEXT, chars INTEGER, parts INTEGER, status TEXT, use_chat INTEGER, use_packets INTEGER, pinned INTEGER,
            labels TEXT, note TEXT, created REAL, updated REAL);
            INSERT INTO items VALUES('lib_aaaaaaaaaaaa','Old note','note','note','general','text/plain',5,'abc',5,1,'ready',1,1,0,'[]','',1.0,1.0);''')
        db.commit()
        db.close()
        lib = Library(root, disk=self.disk)
        it = lib.item('lib_aaaaaaaaaaaa')
        self.assertEqual((it['title'], it['seen_again'], it['drive_status']), ('Old note', 0, None))
        fresh = lib.capture(b'new file after migration', 'n.txt')
        self.assertEqual(fresh['source'], 'telegram')
        Library(root, disk=self.disk)       # opening twice must not fail on the existing columns

    def test_list_filters_by_source_kind_and_date_and_pages(self):
        self.lib.capture(b'from telegram one', 'a.txt')
        self.t[0] += 86400 * 3
        self.lib.add(b'from the dashboard', 'b.txt', {}, source='upload')
        self.lib.capture(PNG, 'p.png')
        self.assertEqual({i['title'] for i in self.lib.list(source='telegram')['items']}, {'a.txt', 'p.png'})
        self.assertEqual([i['title'] for i in self.lib.list(kind='image')['items']], ['p.png'])
        since = time.strftime('%Y-%m-%d', time.localtime(self.t[0]))
        self.assertEqual(self.lib.list(since=since)['total'], 2)
        page = self.lib.list(limit=2, offset=0)
        self.assertEqual((len(page['items']), page['total']), (2, 3))
        with self.assertRaisesRegex(LibraryError, 'date'):
            self.lib.list(since='soon')

    def test_recent_hides_items_not_shared_with_the_caller(self):
        a = self.lib.capture(b'shared with chat', 'a.txt')
        b = self.lib.capture(b'hidden from chat', 'b.txt')
        self.lib.update(b['id'], {'use_chat': False})
        self.assertEqual([i['id'] for i in self.lib.recent(10)['items']], [a['id']])
        self.assertEqual({i['id'] for i in self.lib.recent(10, scope='owner')['items']}, {a['id'], b['id']})
        self.assertNotIn('text', json.dumps(self.lib.recent(10)))

    def test_status_reports_originals_free_space_and_settings(self):
        self.lib.capture(b'twelve bytes', 'a.txt')
        st = self.lib.status()
        self.assertEqual((st['items'], st['settings']['auto']), (1, True))
        self.assertEqual(st['free_mb'], 50 * 1024)
        self.assertEqual(st['limits']['items'], 5000)


if __name__ == '__main__':
    unittest.main()
