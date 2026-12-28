"""iCloud assets, direct Library import (o2): from the PC's frames through private staging and an exact preview to one library item.

Core's own code runs here (the source, staging, the import, the library and its Drive mirror); the PC is the synthetic helper of
tests/icloud_lab, the PDF reader is a stand-in, and every file is made up. Unit tests: nothing here used Windows, iCloud or a real owner."""
import base64
import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_icloud_assets_windows as lab  # noqa: E402  (puts integrations/web on the path)

import drive_mirror  # noqa: E402
import extract  # noqa: E402
import libcrypt  # noqa: E402
import library  # noqa: E402
import memory_index  # noqa: E402
import photoread  # noqa: E402
from icloud_assets import disconnect, import_original, import_preview, import_staged  # noqa: E402
from icloud_assets import staging as S, windows as W  # noqa: E402

MODEL = lab.BIND['model']
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAAAAACMmsGiAAAADklEQVR42mP4DwQMqAQAn3QP8UYJzckAAAAASUVORK5CYII=')      # a real one, 4 x 4: Pillow opens it where it is installed
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n'
GB = 2 ** 30


class Reader:
    """Stands in for extract.Extractor: what a PDF gives is set by the test."""

    def __init__(self, record=None):
        self.record, self.held, self.started = record or {'status': 'done', 'text': 'Boarding at gate seven'}, {}, 0

    def start(self, key, kind, data):
        self.started += 1
        if isinstance(self.record, Exception):
            raise self.record
        self.held[key] = self.record
        return self.record

    def lookup(self, key):
        return self.record if key in self.held else None

    def forget(self, key):
        self.held.pop(key, None)


def act(raw, name='Trip.txt', n=1, rev='r1', **more):
    return {'source_id': '%016x' % n, 'revision': rev, 'name': name, 'collection': 'icloud-private', 'sha256': hashlib.sha256(raw).hexdigest(),
            'size': len(raw), 'model': MODEL, **more}


class Shelf(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.dir, self.free, self.model = Path(td.name), 50 * GB, MODEL
        self.reader = Reader()
        self.lib = library.Library(self.dir / 'library', extractor=self.reader, disk=lambda p: (100 * GB, 0, self.free))
        self.lib.model = lambda: self.model
        self.told = []
        self.lib.on_change = lambda op, item: self.told.append((op, item['id']))

    def put(self, raw, name='Trip.txt', yes=lambda a: True, **k):
        return import_original(self.lib, act(raw, name, **k), raw, yes)

    def files(self):
        d = self.lib.root / 'files'
        return sorted(f.name for f in d.iterdir()) if d.exists() else []


class Import(Shelf):
    def test_text_pdf_and_picture_keep_the_original_and_reopen_by_their_real_id(self):
        for raw, name, kind, text in ((b'Boarding at gate four', 'Trip.txt', 'document', 'indexed'), (PDF, 'Pass.pdf', 'document', 'indexed'),
                                      (PNG, 'Seat.png', 'image', 'none')):
            r = self.put(raw, name, n=len(name) + len(raw))
            self.assertEqual((r['status'], r['text'], r['duplicate']), ('imported', text, False), name)
            data, it = self.lib.original_bytes(r['item'])
            self.assertEqual((data, it['source'], it['kind'], it['title']), (raw, 'icloud', kind, name))
            self.assertEqual((it['use_chat'], it['use_packets'], it['pinned']), (True, False, False))
            word = {'Trip.txt': 'four', 'Pass.pdf': 'seven', 'Seat.png': 'seat'}[name]
            self.assertEqual(self.lib.search(word)['hits'][0]['item'], r['item'])
            self.assertTrue(self.lib.read(r['item'])['text'])
        self.assertEqual(self.told, [], 'no callback hears about a private import')
        self.assertEqual(self.reader.held, {}, 'the extractor keeps no text of it')

    def test_what_is_not_exactly_the_action_is_invalid_and_nobody_is_asked(self):
        raw, asked = b'Boarding', []
        bad = [dict(act(raw), **{k: v}) for k, v in (('size', 9), ('size', True), ('size', 0), ('sha256', 'a' * 64), ('sha256', None), ('source_id', '../../x'),
               ('source_id', 'C:\\Users'), ('revision', ''), ('revision', 'a b'), ('collection', 'Not Good'), ('model', ''), ('extra', 1), ('name', None))]
        bad += [act(raw, n) for n in ('', '.', '..', '../x', 'a/b.txt', 'a\\b.txt', 'c:x.txt', 'a\nb.txt', 'a\u202etxt.exe', ' a.txt', 'a\udcffb.txt', 'x' * 256)]
        bad += [{k: v for k, v in act(raw).items() if k != 'revision'}, None, 'yes']
        for a in bad:
            self.assertEqual(import_original(self.lib, a, raw, lambda x: asked.append(x) or True)['status'], 'invalid', a)
        self.assertEqual(import_original(self.lib, act(b''), b'', lambda x: True)['status'], 'invalid')
        self.assertEqual((asked, self.files(), self.lib.allowed('owner')), ([], [], set()))
        # A name real screenshots have (a narrow no-break space) is a plain leaf.
        self.assertEqual(self.put(PNG, 'Screenshot 3.00\u202fPM.png')['status'], 'imported')

    def test_the_type_a_name_claims_must_be_what_the_bytes_are(self):
        for raw, name in ((b'plain words', 'a.pdf'), (b'plain words', 'a.png'), (PNG, 'a.pdf'), (PNG, 'a.txt'), (PDF, 'a.jpg'), (PDF, 'a.docx'),
                          (b'OggS' + b'\0' * 24 + b'OpusHead', 'a.ogg'), (b'\0\0\0\x18ftypmp42' + b'\0' * 20, 'clip.heic')):
            self.assertEqual(self.put(raw, name), {'status': 'invalid', 'why': 'type'}, name)
        self.assertEqual(self.put(PNG, 'IMG_1.HEIC')['status'], 'imported', 'iCloud converts pictures and keeps the name')
        # Since 0.59.13 the library keeps sound and video as originals; a voice note (Opus, above) is still a message, not a file.
        self.assertEqual(self.put(b'OggS' + b'\0' * 40, 'talk.ogg', rev='r2')['text'], 'none')

    def test_only_true_from_the_decision_on_a_copy_of_the_exact_action_imports(self):
        raw = b'Boarding'
        for answer in (False, None, 1, 'approved', {'ok': True}):
            self.assertEqual(self.put(raw, yes=lambda a: answer)['status'], 'denied')
        self.assertEqual(self.files(), [])

        def edit(a):
            a.update(name='Other.txt', collection='work')
            return True
        self.assertEqual(self.lib.item(self.put(raw, yes=edit)['item'])['title'], 'Trip.txt', 'a callback cannot change what is imported')

    def test_a_changed_revision_with_the_same_name_is_another_item(self):
        a, b = self.put(b'Gate four', rev='r1'), self.put(b'Gate five', rev='r2')
        self.assertNotEqual(a['item'], b['item'])
        self.assertEqual([self.lib.original_bytes(x['item'])[0] for x in (a, b)], [b'Gate four', b'Gate five'])
        self.assertEqual(self.put(b'Gate six', rev='r2'), {'status': 'invalid', 'why': 'revision'}, 'one revision is one content')
        self.lib.delete(a['item'])
        self.assertEqual(self.lib.original_bytes(b['item'])[0], b'Gate five')
        self.assertNotEqual(self.put(b'Gate four', rev='r1')['item'], a['item'], 'deleted means deleted: a new decision makes a new item')

    def test_duplicates_merge_only_with_an_import_under_the_same_choices(self):
        raw = b'Same bytes'
        up = self.lib.add(raw, 'mine.txt', {'collection': 'icloud-private', 'use_packets': True})
        a = self.put(raw)
        self.assertNotEqual(a['item'], up['id'], 'an upload may be shared more widely')
        again, other_ref = self.put(raw), self.put(raw, n=2, name='Copy.txt')
        self.assertEqual({(x['item'], x['duplicate']) for x in (again, other_ref)}, {(a['item'], True)})
        self.assertNotEqual(self.put(raw, model='vendor/other-model')['item'], a['item'])
        self.assertEqual(self.lib.capture(raw, 'sent.txt')['id'], up['id'], 'a file sent in chat never lands on the private item')
        self.lib.delete(up['id'])
        self.assertEqual(self.lib.original_bytes(a['item'])[0], raw, 'the shared original stays while one item needs it')
        self.assertFalse(self.lib.capture(raw, 'sent.txt').get('duplicate'))

    def test_a_concurrent_retry_is_one_item(self):
        raw, out, gate = b'Boarding ' * 500, [], threading.Barrier(8)

        def go():
            gate.wait()
            out.append(self.put(raw))
        ts = [threading.Thread(target=go) for _ in range(8)]
        [t.start() for t in ts]; [t.join(30) for t in ts]
        self.assertEqual({r['status'] for r in out}, {'imported'}, out)
        self.assertEqual((len({r['item'] for r in out}), sum(not r['duplicate'] for r in out)), (1, 1))
        self.assertEqual((len(self.lib.allowed('owner')), self.files()), (1, [hashlib.sha256(raw).hexdigest()]))
        self.assertEqual(len(self.lib.search('boarding', limit=20)['hits']), len(library.chunks(raw.decode())), 'indexed once')

    def test_quota_is_said_before_the_owner_is_asked_and_holds_under_the_lock(self):
        asked = []
        ask = lambda a: asked.append(a) or True
        self.free = 1 * GB
        self.assertEqual(self.put(b'words', yes=ask)['status'], 'quota')
        self.free = 50 * GB
        with mock.patch.object(library, 'MAX_ITEMS', 0):
            self.assertEqual(self.put(b'words', yes=ask)['status'], 'quota')
        with mock.patch.object(library, 'MAX_ORIGINALS', 4):
            self.assertEqual(self.put(b'words', yes=ask)['status'], 'quota')
        self.assertEqual(asked, [])

        def full_now(a):
            self.free = 1 * GB
            return True
        self.assertEqual(self.put(b'words', yes=full_now)['status'], 'quota')
        self.free = 50 * GB
        with mock.patch.object(library, 'MAX_TEXT_TOTAL', 3):
            self.assertEqual(self.put(b'words')['status'], 'quota')
        self.assertEqual((self.files(), self.lib.allowed('owner'), self.reader.held), ([], set(), {}))
        out, gate = [], threading.Barrier(6)

        def go(n):
            gate.wait()
            out.append(self.put(b'words %d' % n, n=n)['status'])
        with mock.patch.object(library, 'MAX_ITEMS', 2):
            ts = [threading.Thread(target=go, args=(n,)) for n in range(6)]
            [t.start() for t in ts]; [t.join(30) for t in ts]
        self.assertEqual((sorted(out), len(self.files())), (['imported'] * 2 + ['quota'] * 4, 2))

    def test_a_failure_while_writing_leaves_no_item_and_no_file(self):
        for what in ('_put_parts', '_write_new'):
            with mock.patch.object(self.lib, what, side_effect=OSError('disk')):
                self.assertEqual(self.put(b'words')['status'], 'failed')
            self.assertEqual((self.files(), self.lib.allowed('owner')), ([], set()))
        with mock.patch.object(library.os, 'replace', side_effect=OSError('disk')):
            self.assertEqual(self.put(b'words')['status'], 'failed')
        with mock.patch.object(self.lib, '_put_parts', side_effect=sqlite3.OperationalError('locked')):
            self.assertEqual(self.put(b'words')['status'], 'failed')
        self.assertEqual((self.files(), self.lib.search('words')['hits']), ([], []))
        (self.lib.root / 'files' / '.import-crash.tmp').write_bytes(b'x')
        self.assertEqual(self.put(b'words')['status'], 'imported')
        self.assertEqual(self.files(), [hashlib.sha256(b'words').hexdigest()], 'what a crash left is swept')

    def test_a_file_that_cannot_be_read_is_still_kept(self):
        for n, record in enumerate((library.LibraryError('tools missing'), RuntimeError('PRIVATE detail'), {'status': 'unavailable', 'note': 'no tools'})):
            self.reader.record, raw = record, PDF + b'%d' % n
            r = self.put(raw, 'Pass%d.pdf' % n, n=n)
            it = self.lib.item(r['item'])
            self.assertEqual((r['status'], r['text'], it['status'], it['mime']), ('imported', 'none', 'stored_only', 'application/pdf'))
            self.assertNotIn('PRIVATE', it['note'])
            self.assertEqual(self.lib.original_bytes(r['item'])[0], raw)
            self.assertEqual(self.lib.search('pass%d' % n)['hits'][0]['item'], r['item'], 'found by name')

    def test_a_scanned_pdf_is_read_later_and_after_a_restart_without_a_callback(self):
        self.reader.record = {'status': 'running'}
        r = self.put(PDF, 'Scan.pdf')
        self.assertEqual((r['text'], self.lib.item(r['item'])['status']), ('pending', 'extracting'))
        self.reader.held.clear()                                             # the server restarted
        self.lib.refresh()
        self.assertEqual((self.reader.started, self.lib.item(r['item'])['status']), (2, 'extracting'))
        self.reader.record = {'status': 'done', 'text': 'Gate nine'}
        self.lib.refresh()
        self.assertEqual(self.lib.search('nine')['hits'][0]['item'], r['item'])
        self.assertFalse(self.lib.item(r['item'])['use_packets'])
        self.assertEqual((self.told, self.reader.held), ([], {}))
        self.reader.record = {'status': 'running'}
        bad = self.put(PDF + b'2', 'Scan2.pdf', n=2)
        self.reader.record = {'status': 'failed', 'note': 'no text'}
        self.lib.refresh()
        self.assertEqual((self.lib.item(bad['item'])['status'], self.lib.original_bytes(bad['item'])[0]), ('failed', PDF + b'2'))


class Limits(Shelf):
    def test_no_drive_copy_on_arrival_in_the_backfill_or_from_a_queued_job(self):
        sent = []
        mirror = drive_mirror.Mirror(self.lib, lambda: mock.Mock(access_token=lambda *a: 't'), http=lambda *a, **k: sent.append(a) or (200, {}, b'{}'))
        self.lib.set_drive_config({'enabled': True, 'alias': 'x', 'health': True})
        self.lib.on_change = mirror.on_change
        self.lib.labels = mock.Mock(found=lambda t: ['health'])              # health is allowed in Drive: iCloud still is not
        iid = self.put(b'words')['item']
        self.assertEqual(self.lib.item(iid)['labels'], ['health'])
        self.assertEqual(mirror.sync()['queued'], 0)
        self.lib._changed('upload', self.lib.item(iid))
        self.assertFalse(self.lib.job_add(iid, 'upload'))
        self.assertEqual(self.lib.jobs_due(), [])
        with self.lib.db() as db:                                            # a job that is there anyway
            db.execute("INSERT INTO mirror_jobs(item, op, status, attempts, next_at, error, created) VALUES(?,'upload','queued',0,0,'',0)", (iid,))
        mirror.run_once()
        self.assertEqual((sent, self.lib.jobs_due(), self.lib.item(iid)['drive_status']), ([], [], 'skipped'))
        with self.assertRaises(drive_mirror.DriveError):
            mirror.upload(self.lib.item(iid), 't')
        self.lib.update(iid, {'collection': 'work'})
        self.assertEqual((sent, self.lib.jobs_due()), ([], []))

    def test_no_automatic_description_and_no_vision_model_on_read(self):
        iid = self.put(PNG, 'Seat.png')['item']
        mine = self.lib.capture(PNG, 'sent.png')['id']
        self.assertEqual((self.lib.caption_pending(9), self.lib.caption_stats()['waiting']), ([mine], 1))
        with self.assertRaises(library.LibraryError):
            self.lib.caption_done(iid, 'a seat')
        look = mock.Mock()
        ocr = lambda argv, t: mock.Mock(returncode=0, stdout=b'ROW 12')
        r = photoread.read_picture(self.lib, look, iid, run=ocr, which=lambda n: '/bin/' + n)
        self.assertIn('ROW 12', r['text'])
        self.assertEqual((look.mock_calls, self.lib.transcript_get(iid)), ([], None), 'no provider asked, no reading kept')

    def test_owner_chat_in_the_granted_model_only(self):
        iid, open_ = self.put(b'Gate four')['item'], self.lib.capture(b'Gate for all', 'a.txt')['id']
        see = lambda scope: {h['item'] for h in self.lib.search('gate', scope=scope)['hits']}
        self.assertEqual((see('chat'), see('agents'), see('packets'), see('anything')), ({iid, open_}, {open_}, set(), {open_}))
        for self.model in ('vendor/other-model', None, '', 7):
            self.assertEqual(see('chat'), {open_})
            with self.assertRaises(library.LibraryError):
                self.lib.read(iid)
        self.lib.model = mock.Mock(side_effect=OSError)
        self.assertEqual(see('chat'), {open_})
        self.assertEqual([c['collection'] for c in self.lib.list(scope='agents')['collections']], ['uploads'], 'not even the name of its collection')
        self.assertEqual({i['id'] for i in self.lib.list()['items']}, {iid, open_}, 'the owner sees both')

    def test_not_in_memory_search_and_never_pinned(self):
        iid = self.put(b'Gate four')['item']
        ix = memory_index.MemoryIndex(str(self.dir / 'm.sqlite3'), library=lambda: self.lib)
        self.assertEqual(ix.search('gate')['hits'], [])
        with self.assertRaises(library.LibraryError):
            self.lib.update(iid, {'pinned': True})
        with self.lib.db() as db:
            db.execute('UPDATE items SET pinned=1 WHERE id=?', (iid,))
        self.assertEqual(self.lib.pinned_context(), '')

    def test_no_other_way_in(self):
        for f in (lambda: self.lib.add(b'x', 'a.txt', source='icloud'), lambda: self.lib.capture(b'x', 'a.txt', source='icloud'),
                  lambda: self.lib.add_import(b'x', 'a.txt', 'c', 'telegram', 'r', 'v')):
            self.assertRaises(library.LibraryError, f)
        self.assertEqual(self.lib.allowed('owner'), set())

    def test_encryption_seals_the_original_and_what_is_staged(self):
        class Aead:                                                          # a stand-in: the package is optional on a server
            def __init__(self, key): self.key = key
            def _x(self, d): return bytes(b ^ self.key[i % 32] for i, b in enumerate(d))
            def _tag(self, n, d, a): return hashlib.sha256(self.key + n + d + a).digest()[:16]
            def encrypt(self, n, d, a): return self._x(d) + self._tag(n, d, a)
            def decrypt(self, n, d, a):
                if self._tag(n, self._x(d[:-16]), a) != d[-16:]: raise ValueError('tag')
                return self._x(d[:-16])
        with mock.patch.object(libcrypt, '_aead', lambda: Aead):
            self.lib.set_encryption(True)
            raw = b'PLAIN-CANARY ' * 40
            st = S.Staging(self.dir, self.lib); self.addCleanup(st.clear)
            s = st.begin(len(raw)); s.write(raw[:100]); s.write(raw[100:]); st.finish(s, {'id': 1})
            self.assertNotIn(b'CANARY', s.path.read_bytes())
            self.assertEqual(st.get(s.id)[1], raw)
            iid = self.put(raw)['item']
            self.assertNotIn(b'CANARY', (self.lib.root / 'files' / hashlib.sha256(raw).hexdigest()).read_bytes())
            self.assertEqual(self.lib.original_bytes(iid)[0], raw)
            self.lib.keyfile.path.unlink()
            self.assertEqual(self.put(b'more words', n=2)['status'], 'failed', 'never kept in the clear instead')
            self.assertEqual(self.lib.allowed('owner'), {iid})

    def test_the_extractor_drops_the_text_unless_someone_else_needs_it(self):
        x = extract.Extractor(self.dir / 'x')
        kept = lambda: sorted(f.name for f in (self.dir / 'x').iterdir() if f.name != 'index.json')
        x.store_text('icloud:a', 'words', 'm'); x.store_text('library:a', 'words', 'm')
        x.forget('icloud:a')
        self.assertTrue(x.lookup('library:a'))
        x.forget('library:a'); x.forget('never')
        self.assertEqual(kept(), [])
        sha = x.store_text('icloud:b', 'more', 'm') and x._read('index.json')['icloud:b']['sha']
        x.jobs[sha] = object()                                               # text recognition is running
        x.forget('icloud:b')
        self.assertEqual(kept(), [sha + '.json'])
        with mock.patch.object(extract, 'sandboxed', side_effect=OSError):
            x._ocr(sha, b'', {'pages_planned': 1, 'pages_total': 1})
        self.assertEqual(kept(), [])


class Stream(lab.Way):
    """From the PC to the shelf."""

    def setUp(self):
        super().setUp()
        self.lib = library.Library(self.dir / 'library', disk=lambda p: (100 * GB, 0, 50 * GB))
        self.lib.model = lambda: self.model
        self.staging = S.Staging(self.dir, self.lib); self.addCleanup(self.staging.clear)
        self.pair()

    def staged(self):
        return [f.name for f in self.staging.root.iterdir()]

    def stage(self, n=1, kind='drive', **k):
        return self.source.stage('pc', kind, '%032x' % n, 'r%d' % n, self.staging, **k)

    def test_the_whole_way(self):
        size = W.MAX_CHUNK * 2 + 9
        self.change(items=[lab.item(1, 'Trip.txt', 'boarding ', size=size // 9 * 9, times=size // 9)])
        s = self.stage()
        self.assertEqual((s['status'], self.ops().count('chunk')), ('staged', 3))
        self.assertNotIn('data', s)
        p = self.staging.root / (s['stage'] + '.part')
        self.assertEqual((p.stat().st_mode & 0o777, self.staging.root.stat().st_mode & 0o777), (0o600, 0o700))
        v = import_preview(self.lib, self.staging, s['stage'], 'icloud-private')
        self.assertEqual((v['status'], v['type'], v['already'], v['earlier_revisions']), ('ready', 'text', None, []))
        self.assertEqual(v['action'], {'source_id': '%032x' % 1, 'revision': 'r1', 'name': 'Trip.txt', 'collection': 'icloud-private',
                                       'sha256': s['sha256'], 'size': s['size'], 'model': MODEL})
        self.assertEqual(v['use'], {'chat': True, 'only_model': MODEL, 'packets': False, 'pinned': False, 'drive_copy': False, 'described': False})
        self.assertIn('until you delete it', v['retention'])
        self.assertEqual(self.lib.allowed('owner'), set(), 'a preview keeps nothing')
        for k, x in (('name', 'Other.txt'), ('model', 'vendor/other-model'), ('sha256', 'a' * 64), ('revision', 'r2')):
            self.assertEqual(import_staged(self.lib, self.staging, s['stage'], {**v['action'], k: x}, lambda a: True)['status'], 'invalid')
        self.assertEqual(import_staged(self.lib, self.staging, s['stage'], v['action'], lambda a: False)['status'], 'denied')
        seen = []
        r = import_staged(self.lib, self.staging, s['stage'], v['action'], lambda a: seen.append(a) or True)
        self.assertEqual((r['status'], seen), ('imported', [v['action']]))
        self.assertEqual(hashlib.sha256(self.lib.original_bytes(r['item'])[0]).hexdigest(), s['sha256'])
        self.assertEqual(self.lib.search('boarding')['hits'][0]['item'], r['item'])
        self.assertEqual(self.staged(), [])
        self.assertEqual(import_staged(self.lib, self.staging, s['stage'], v['action'], lambda a: True)['status'], 'expired')
        again = import_preview(self.lib, self.staging, self.stage()['stage'], 'icloud-private')
        self.assertEqual(again['already'], r['item'])

    def test_a_partial_or_changed_transfer_leaves_nothing(self):
        for fault in ({'chunk': 'short'}, {'chunk': 'flip'}, {'chunk': {'error': 'timeout'}}, {'chunk': 'die'}):
            self.change(faults=fault)
            self.assertNotIn(self.stage()['status'], ('staged', 'ok'), fault)
            self.assertEqual((self.staged(), self.staging.stages), ([], {}), fault)
        self.change(faults={}, after={'op': 'chunk', 'set': [[['items', 0, 'rev'], 'r9']]})
        self.assertEqual((self.stage()['status'], self.staged()), ('stale', []))

    def test_the_import_needs_the_pin_the_model_and_the_scope(self):
        self.model = 'vendor/other-model'
        self.assertEqual(self.stage()['status'], 'mismatch')
        self.model = MODEL
        self.assertEqual(self.source.stage('pc', 'mail', '%032x' % 1, 'r1', self.staging)['status'], 'denied')
        self.assertEqual(self.source.stage('pc', 'drive', '../x', 'r1', self.staging)['status'], 'denied')
        self.assertEqual(self.source.read('pc', 'library.import', '%032x' % 1, 'r1')['status'], 'denied', 'the import only ever stages')
        self.source.unpin('pc')
        self.assertEqual((self.stage()['status'], self.staged()), ('unpaired', []))

    def test_staging_is_bounded_in_number_room_and_time(self):
        self.assertEqual(S.MAX_FILE, library.MAX_UPLOAD)
        a = self.stage(3, 'photos')
        self.assertEqual((a['status'], self.stage()['status'], self.stage()['status']), ('staged', 'staged', 'busy'))
        self.staging.now = lambda: time.time() + S.KEEP_S + 1
        self.assertEqual(import_preview(self.lib, self.staging, a['stage'], 'c')['status'], 'expired')
        self.assertEqual(self.staged(), [])
        self.staging.now = time.time
        with mock.patch.object(library, 'MAX_ORIGINALS', 1):
            self.assertEqual((self.stage()['status'], self.staged()), ('quota', []))
        short = S.Staging(self.dir / 'short', self.lib, keep=0.05)
        s = short.begin(3); s.write(b'abc'); short.finish(s, {'id': 1})
        end = time.time() + 5
        while s.path.exists() and time.time() < end:
            time.sleep(0.01)
        self.assertFalse(s.path.exists(), 'it goes by itself, also when nobody asks again')

    def test_a_stage_takes_exactly_what_was_announced_and_a_restart_empties_it(self):
        s = self.staging.begin(4)
        s.write(b'ab')
        self.assertRaises(ValueError, self.staging.finish, s, {})
        self.assertIsNone(self.staging.get(s.id), 'unfinished')
        self.assertRaises(ValueError, s.write, b'cde')
        for bad in (0, -1, S.MAX_FILE + 1, True, None):
            self.assertRaises(S.Full, self.staging.begin, bad)
        self.assertTrue(self.staged())
        S.Staging(self.dir, self.lib)
        self.assertEqual(self.staged(), [])

    def test_disconnecting_says_what_stays(self):
        s = self.stage(3, 'photos', hydrate=True)
        self.assertEqual(import_preview(self.lib, self.staging, s['stage'], 'c')['why'], 'type', 'the lab picture is not a picture')
        s = self.stage()
        self.change(items=[lab.item(4, 'Trip.txt', 'boarding')])
        s = self.stage(4) if self.staging.discard(s['stage']) else None
        v = import_preview(self.lib, self.staging, s['stage'], 'icloud-private')
        iid = import_staged(self.lib, self.staging, s['stage'], v['action'], lambda a: True)['item']
        r = disconnect(self.source, self.lib, self.staging, 'pc')
        self.assertEqual((r['status'], r['kept_in_library'], self.staged()), ('revoked', 1, []))
        self.assertIn('stays after iCloud is disconnected', r['retention'])
        self.assertIn('Snapshot from iCloud', self.lib.item(iid)['note'])
        self.assertEqual(self.lib.read(iid)['text'], 'boarding')
        self.assertEqual(disconnect(self.source, self.lib, self.staging, 'pc')['status'], 'unpaired')


del lab.Way                      # the base class only; its own tests run from their own file

if __name__ == '__main__':
    unittest.main()
