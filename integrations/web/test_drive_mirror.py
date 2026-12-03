"""0.33.2 Drive mirror against a fake Google Drive: folders once, one copy per file, uncertain uploads confirmed by sha, backoff,
re-sign-in pauses, health and camera rules, trash on delete, move on collection change."""
import json, os, re, sys, tempfile, unittest, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drive_mirror
from drive_mirror import DriveError, Mirror
from library import Library
from oauth_store import OAuthError


class FakeDrive:
    def __init__(self):
        self.files, self.n, self.calls, self.script = {}, 0, [], []

    def new(self, **kw):
        self.n += 1
        fid = 'f%d' % self.n
        self.files[fid] = {'id': fid, 'trashed': False, 'parents': [], 'appProperties': {}, **kw}
        return fid

    def http(self, method, url, headers=None, body=None, timeout=60):
        u = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(u.query)
        self.calls.append((method, u.path, q))
        if self.script:
            step = self.script.pop(0)
            if step == 'unauth':
                return 401, {}, b'{}'
            if isinstance(step, int):
                return step, {}, b'{}'
            if step == 'timeout':
                raise DriveError('Google did not answer.', 0, True)
            if step == 'timeout_after_store':
                self._upload(body, headers)
                raise DriveError('Google did not answer.', 0, True)
        path = u.path
        if method == 'GET' and path == '/drive/v3/files':
            return 200, {}, json.dumps({'files': self.search(q['q'][0])}).encode()
        if method == 'POST' and path == '/drive/v3/files':
            meta = json.loads(body)
            return 200, {}, json.dumps({'id': self.new(name=meta['name'], mimeType=meta['mimeType'], parents=meta.get('parents', []))}).encode()
        if method == 'POST' and path == '/upload/drive/v3/files':
            if q['uploadType'][0] == 'resumable':
                self.pending = json.loads(body)
                return 200, {'location': 'https://upload.example/session1'}, b'{}'
            return self._upload(body, headers)
        if method == 'PUT' and path == '/session1':
            meta = self.pending
            parents = meta['parents']
            if any(p not in self.files or self.files[p]['trashed'] for p in parents):
                return 404, {}, b'{}'
            return 200, {}, json.dumps({'id': self.new(name=meta['name'], parents=parents, appProperties=meta['appProperties'], data=body)}).encode()
        m = re.fullmatch(r'/drive/v3/files/(\w+)', path)
        if m:
            f = self.files.get(m.group(1))
            if not f:
                return 404, {}, b'{}'
            if method == 'GET':
                return 200, {}, json.dumps({'parents': f['parents']}).encode()
            if method == 'PATCH':
                patch = json.loads(body or b'{}')
                if patch.get('trashed'):
                    f['trashed'] = True
                for p in q.get('removeParents', [''])[0].split(','):
                    if p in f['parents']:
                        f['parents'].remove(p)
                if q.get('addParents'):
                    f['parents'].append(q['addParents'][0])
                return 200, {}, b'{}'
        return 400, {}, b'{}'

    def _upload(self, body, headers):
        raw = body
        boundary = re.search(r'boundary=(\S+)', headers['Content-Type']).group(1).encode()
        parts = raw.split(b'--' + boundary)
        meta = json.loads(parts[1].split(b'\r\n\r\n', 1)[1].strip())
        data = parts[2].split(b'\r\n\r\n', 1)[1].rsplit(b'\r\n', 1)[0]
        if any(p not in self.files or self.files[p]['trashed'] for p in meta['parents']):
            return 404, {}, b'{}'
        return 200, {}, json.dumps({'id': self.new(name=meta['name'], parents=meta['parents'], appProperties=meta['appProperties'], data=data)}).encode()

    def search(self, q):
        out = []
        sha = re.search(r"value='([a-f0-9]+)'", q)
        name = re.search(r"name='([^']+)'", q)
        parent = re.search(r"'(\w+)' in parents", q)
        for f in self.files.values():
            if f['trashed']:
                continue
            if sha and f['appProperties'].get('procurator_sha') != sha.group(1):
                continue
            if name and (f.get('name') != name.group(1) or f.get('mimeType') != drive_mirror.FOLDER_MIME):
                continue
            if parent and parent.group(1) not in f['parents']:
                continue
            out.append({k: v for k, v in f.items() if k != 'data'})
        return out

    def uploaded(self):
        return [f for f in self.files.values() if f['appProperties'].get('procurator_sha') and not f['trashed']]


class FakeOAuth:
    def __init__(self, aliases=('me',)):
        self.aliases, self.fail = list(aliases), False

    def accounts(self, provider=None):
        return [{'provider': 'google', 'alias': a, 'status': 'active'} for a in self.aliases]

    def access_token(self, provider, alias):
        if self.fail:
            raise OAuthError('needs to be reconnected')
        return 'tok'


class Labels:
    def found(self, text):
        return (['health'] if 'DIAGNOSIS' in text else []) + (['camera'] if 'CAMERA' in text else [])


class MirrorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = [1_800_000_000.0]
        self.lib = Library(self.tmp.name, labels=Labels(), now=lambda: self.clock[0], disk=lambda p: (100 * 2**30, 10 * 2**30, 90 * 2**30))
        self.drive, self.oauth, self.told, self.logged = FakeDrive(), FakeOAuth(), [], []
        self.m = Mirror(self.lib, lambda: self.oauth, http=self.drive.http, now=lambda: self.clock[0], notify=self.told.append, log=lambda t, i: self.logged.append(t))
        self.lib.on_change = self.m.on_change

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, text, name='a.txt', collection='uploads'):
        return self.lib.capture(text.encode(), name) if collection == 'uploads' else self.lib.add(text.encode(), name, {'collection': collection}, source='upload')

    def test_off_by_default_and_choosing_the_account(self):
        it = self.add('hello there friend')
        self.assertIsNone(self.lib.item(it['id'])['drive_status'])
        self.assertEqual(self.m.run_once(), 0)
        self.oauth.aliases = ['me', 'work']
        with self.assertRaisesRegex(ValueError, 'Say which Google account'):
            self.m.enable()
        with self.assertRaisesRegex(ValueError, 'No connected Google account'):
            self.m.enable('nope')
        self.oauth.aliases = []
        with self.assertRaisesRegex(ValueError, 'Connect Google first'):
            self.m.enable()
        self.oauth.aliases = ['me']
        self.assertTrue(self.m.enable()['enabled'])
        self.assertEqual(self.m.cfg()['alias'], 'me')

    def test_new_file_is_copied_once_with_folders_created_once(self):
        self.m.enable()
        a, b = self.add('first file text', 'a.txt'), self.add('second file text', 'b.txt')
        self.assertEqual(self.m.run_once(), 2)
        for it in (a, b):
            r = self.lib.item(it['id'])
            self.assertEqual(r['drive_status'], 'mirrored')
        files = self.drive.uploaded()
        self.assertEqual(sorted(f['name'] for f in files), ['a.txt', 'b.txt'])
        folders = [f for f in self.drive.files.values() if f.get('mimeType') == drive_mirror.FOLDER_MIME]
        self.assertEqual(sorted(f['name'] for f in folders), ['PROCURATOR Library', 'uploads'])
        self.assertEqual(self.logged, ['Copied to Drive: a.txt', 'Copied to Drive: b.txt'])
        self.assertEqual(self.m.run_once(), 0)
        self.assertTrue(self.m.status()['folder_link'])

    def test_collections_get_their_own_folder(self):
        self.m.enable()
        self.add('tender text here', 't.txt', collection='tenders')
        self.m.run_once()
        names = sorted(f['name'] for f in self.drive.files.values() if f.get('mimeType') == drive_mirror.FOLDER_MIME)
        self.assertEqual(names, ['PROCURATOR Library', 'tenders'])

    def test_health_is_skipped_until_the_owner_allows_it_and_camera_never_leaves(self):
        self.m.enable()
        h = self.add('Lab notes: DIAGNOSIS list for the visit', 'labs.txt')
        c = self.add('CAMERA frame description', 'cam.txt')
        self.assertEqual(self.lib.item(h['id'])['drive_status'], 'skipped')
        self.assertEqual(self.lib.item(h['id'])['drive_note'], 'health')
        self.assertEqual(self.m.run_once(), 0)
        self.m.set_health(True)
        self.assertEqual(self.m.sync()['queued'], 1)
        self.m.run_once()
        self.assertEqual(self.lib.item(h['id'])['drive_status'], 'mirrored')
        self.assertEqual(self.lib.item(c['id'])['drive_status'], 'skipped')
        self.assertEqual(self.m.sync()['queued'], 0, 'camera items are never queued')

    def test_uncertain_upload_is_confirmed_by_sha_not_uploaded_twice(self):
        self.m.enable()
        it = self.add('some important words')
        self.drive.script = [None]            # token, folder lookups run normally...
        self.drive.script = []
        # let the folder calls pass, then the upload times out after Google stored it
        real = self.drive.http

        def flaky(method, url, headers=None, body=None, timeout=60):
            if method == 'POST' and 'uploadType=multipart' in url and not getattr(self, 'tripped', False):
                self.tripped = True
                real(method, url, headers, body)
                raise DriveError('Google did not answer.', 0, True)
            return real(method, url, headers, body)
        self.m.http = flaky
        self.assertEqual(self.m.run_once(), 0)
        self.assertEqual(self.lib.item(it['id'])['drive_status'], 'uncertain')
        self.assertEqual(len(self.drive.uploaded()), 1)
        self.clock[0] += 61
        self.assertEqual(self.m.run_once(), 1)
        self.assertEqual(len(self.drive.uploaded()), 1, 'no second copy')
        self.assertEqual(self.lib.item(it['id'])['drive_status'], 'mirrored')

    def test_backoff_then_failed_with_one_notice_a_day(self):
        self.m.enable()
        it = self.add('will not upload')
        real = self.drive.http
        self.m.http = lambda method, url, headers=None, body=None, timeout=60: (500, {}, b'{}') if 'upload' in url else real(method, url, headers, body)
        times = []
        for _ in range(8):
            self.m.run_once()
            times.append(self.lib.jobs_due(1) != [])
            self.clock[0] += 2 * 3600 + 1
        item = self.lib.item(it['id'])
        self.assertEqual(item['drive_status'], 'failed')
        self.assertEqual(self.lib.drive_counts()['failed_jobs'], 1)
        self.assertEqual(len(self.told), 1)

    def test_backoff_spacing(self):
        self.m.enable()
        self.add('slow retry text')
        real = self.drive.http
        calls = []
        self.m.http = lambda method, url, headers=None, body=None, timeout=60: (calls.append(1) or (500, {}, b'{}')) if 'upload' in url else real(method, url, headers, body)
        self.m.run_once()
        self.assertEqual(len(calls), 1)
        self.clock[0] += 30
        self.m.run_once()
        self.assertEqual(len(calls), 1, 'waits a minute')
        self.clock[0] += 31
        self.m.run_once()
        self.assertEqual(len(calls), 2)

    def test_google_sign_in_renewal_pauses_without_dropping_jobs(self):
        self.m.enable()
        it = self.add('kept for later')
        self.oauth.fail = True
        self.assertEqual(self.m.run_once(), 0)
        self.assertIn('needs renewing', self.m.cfg()['paused'])
        self.assertEqual(len(self.told), 1)
        self.assertEqual(self.lib.drive_counts()['queued_jobs'], 1)
        self.oauth.fail = False
        self.assertEqual(self.m.run_once(), 0, 'still paused until resumed')
        self.m.resume()
        self.assertEqual(self.m.run_once(), 1)
        self.assertEqual(self.lib.item(it['id'])['drive_status'], 'mirrored')

    def test_delete_trashes_and_collection_change_moves_and_off_does_nothing(self):
        self.m.enable()
        a, b = self.add('to be deleted soon', 'a.txt'), self.add('to be moved soon', 'b.txt')
        self.m.run_once()
        self.lib.update(b['id'], {'collection': 'archive'})
        self.lib.delete(a['id'])
        self.m.run_once(5)
        fa = next(f for f in self.drive.files.values() if f['name'] == 'a.txt')
        fb = next(f for f in self.drive.files.values() if f['name'] == 'b.txt')
        self.assertTrue(fa['trashed'])
        archive = next(f for f in self.drive.files.values() if f.get('name') == 'archive')
        self.assertEqual(fb['parents'], [archive['id']])
        self.m.disable()
        c = self.add('after switch off')
        self.lib.delete(b['id'])
        self.assertEqual(self.m.run_once(), 0)
        self.assertFalse(next(f for f in self.drive.files.values() if f['name'] == 'b.txt')['trashed'], 'turning it off leaves Drive copies alone')
        self.assertIsNone(self.lib.item(c['id'])['drive_status'])

    def test_deleted_drive_folder_is_recreated(self):
        self.m.enable()
        self.add('first body of words')
        self.m.run_once()
        for f in self.drive.files.values():
            if f.get('name') in ('uploads', 'PROCURATOR Library'):
                f['trashed'] = True
        it = self.add('second body of words', 'two.txt')
        self.assertEqual(self.m.run_once(), 1)
        self.assertEqual(self.lib.item(it['id'])['drive_status'], 'mirrored')
        live = [f for f in self.drive.files.values() if f.get('name') == 'PROCURATOR Library' and not f['trashed']]
        self.assertEqual(len(live), 1)

    def test_large_files_use_a_resumable_upload(self):
        self.m.enable()
        drive_mirror.SIMPLE_LIMIT, old = 10, drive_mirror.SIMPLE_LIMIT
        try:
            it = self.add('a file longer than ten bytes')
            self.assertEqual(self.m.run_once(), 1)
        finally:
            drive_mirror.SIMPLE_LIMIT = old
        self.assertTrue(any(q.get('uploadType') == ['resumable'] for _, _, q in self.drive.calls))
        self.assertEqual(self.lib.item(it['id'])['drive_status'], 'mirrored')

    def test_sync_backfills_in_pages(self):
        for i in range(5):
            self.add('existing file number %d' % i, 'f%d.txt' % i)
        self.m.enable()
        r = self.m.sync(limit=3)
        self.assertEqual((r['queued'], r['more']), (3, True))
        r = self.m.sync(limit=3)
        self.assertEqual((r['queued'], r['more']), (2, False))
        self.m.run_once(10)
        self.m.run_once(10)
        self.assertEqual(len(self.drive.uploaded()), 5)


if __name__ == '__main__':
    unittest.main()
