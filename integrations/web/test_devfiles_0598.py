"""0.59.8 (Dec 26 2026): build material sent in the chat. Source files in any common encoding are read as text; a .zip or
.tar that is not a chat export is opened and read file by file, within limits, instead of being kept unopened."""
import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

import devfiles
from library import Library, LibraryError


def zip_of(files, links=(), encrypted=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
        for name in links:
            i = zipfile.ZipInfo(name)
            i.external_attr = (0o120777 << 16)
            z.writestr(i, '/etc/passwd')
    raw = buf.getvalue()
    return raw


def tar_of(files, mode='w:gz', links=()):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as t:
        for name, data in files.items():
            data = data if isinstance(data, bytes) else data.encode()
            i = tarfile.TarInfo(name)
            i.size = len(data)
            t.addfile(i, io.BytesIO(data))
        for name in links:
            i = tarfile.TarInfo(name)
            i.type = tarfile.SYMTYPE
            i.linkname = '/etc/passwd'
            t.addfile(i)
    return buf.getvalue()


PROJECT = {'site/index.php': '<?php echo "Hola"; ?>\n', 'site/css/main.css': 'body { color: #123; }\n', 'site/app.py': 'def main():\n    return 42\n',
           'site/README.md': '# Site\nThe landing page.\n', 'site/logo.png': b'\x89PNG\r\n\x1a\n' + b'\x00' * 40}


class TextOf(unittest.TestCase):
    def test_utf8_bom_utf16_and_windows_code_pages_are_text(self):
        self.assertEqual(devfiles.text_of('print("año")\n'.encode('utf-8')), 'print("año")\n')
        self.assertEqual(devfiles.text_of(b'\xef\xbb\xbf<?php ?>'), '<?php ?>')
        self.assertEqual(devfiles.text_of('$x = 1\r\n'.encode('utf-16')), '$x = 1\r\n')
        self.assertEqual(devfiles.text_of('<?php // se\xf1al ?>'.encode('cp1252')), '<?php // señal ?>')

    def test_binaries_are_not_text(self):
        for raw in (b'', b'\x89PNG\r\n\x1a\n' + b'\x00' * 20, b'MZ\x90\x00\x03' + bytes(range(256)), bytes([1, 2, 3, 4, 5, 6, 7, 8] * 50) + b'\xff\xfe\xfd'):
            self.assertIsNone(devfiles.text_of(raw), raw[:8])

    def test_archive_kind_is_decided_from_the_bytes(self):
        self.assertEqual(devfiles.archive_kind(zip_of({'a.txt': 'a'}), 'notes.txt'), 'zip')
        self.assertEqual(devfiles.archive_kind(tar_of({'a.txt': 'a'}, 'w'), 'x.bin'), 'tar')
        self.assertEqual(devfiles.archive_kind(tar_of({'a.txt': 'a'}), 'project.tar.gz'), 'tar')
        self.assertEqual(devfiles.archive_kind(tar_of({'a.txt': 'a'}), 'project.tgz'), 'tar')
        self.assertIsNone(devfiles.archive_kind(tar_of({'a.txt': 'a'}), 'data.gz'))       # a lone .gz is not opened
        self.assertIsNone(devfiles.archive_kind(b'plain text', 'fake.zip'))


class ReadArchive(unittest.TestCase):
    def test_a_project_zip_lists_every_file_and_reads_the_text_ones(self):
        info = devfiles.read_archive(zip_of(PROJECT), 'site.zip')
        self.assertEqual(info['counts']['files'], 5)
        self.assertEqual([f['path'] for f in info['files']], ['site/index.php', 'site/css/main.css', 'site/app.py', 'site/README.md'])
        png = next(e for e in info['entries'] if e['path'].endswith('logo.png'))
        self.assertEqual((png['part'], png['why']), (None, 'not text'))
        text = devfiles.listing(info, 'site.zip')
        self.assertIn('site/app.py  [', text)
        self.assertIn('part 3', text)
        self.assertIn('site/logo.png', text)
        self.assertIn('not read: not text', text)

    def test_tar_and_tar_gz_read_the_same(self):
        for mode in ('w', 'w:gz', 'w:bz2', 'w:xz'):
            name = 'site.tar' + {'w': '', 'w:gz': '.gz', 'w:bz2': '.bz2', 'w:xz': '.xz'}[mode]
            info = devfiles.read_archive(tar_of(PROJECT, mode), name)
            self.assertEqual((info['format'], info['counts']['read']), ('tar', 4), mode)

    def test_keys_and_password_files_are_listed_never_read(self):
        info = devfiles.read_archive(zip_of({'app/.env': 'DB_PASSWORD=hunter2', 'app/deploy.pem': '-----BEGIN PRIVATE KEY-----', 'app/wp-config.php': "<?php define('DB_PASSWORD','x');",
                                              'app/id_rsa': 'key', 'app/main.py': 'print(1)'}), 'app.zip')
        self.assertEqual([f['path'] for f in info['files']], ['app/main.py'])
        self.assertEqual(info['counts']['secret'], 4)
        text = devfiles.as_one_text(info, 'app.zip')
        self.assertNotIn('hunter2', text)
        self.assertIn('app/.env', text)
        self.assertIn('look like keys or passwords', text)

    def test_dependency_and_git_folders_are_counted_not_read(self):
        info = devfiles.read_archive(zip_of({'p/node_modules/x/index.js': 'x', 'p/node_modules/y/index.js': 'y', 'p/.git/config': '[core]', 'p/src/a.js': 'let a'}), 'p.zip')
        self.assertEqual([e['path'] for e in info['entries']], ['p/src/a.js'])
        self.assertEqual(info['counts']['skipped_dirs'], {'node_modules': 2, '.git': 1})
        self.assertIn('node_modules/ (2 files) is not listed or read', devfiles.listing(info, 'p.zip'))

    def test_paths_are_only_labels_and_are_cleaned(self):
        info = devfiles.read_archive(zip_of({'../../etc/cron.d/x': 'run', '/abs/y.sh': 'echo', 'C:\\win\\z.bat': 'dir'}), 'odd.zip')
        self.assertEqual([e['path'] for e in info['entries']], ['etc/cron.d/x', 'abs/y.sh', 'win/z.bat'])

    def test_links_and_inner_archives_are_not_followed(self):
        z = devfiles.read_archive(zip_of({'a.py': 'x', 'inner.zip': zip_of({'b': 'b'})}, links=['shadow']), 'a.zip')
        self.assertEqual({e['path']: e['why'] for e in z['entries']}, {'a.py': None, 'inner.zip': 'an archive inside the archive; not opened', 'shadow': 'a link'})
        t = devfiles.read_archive(tar_of({'a.py': 'x'}, links=['shadow']), 'a.tar.gz')
        self.assertEqual({e['path']: e['why'] for e in t['entries']}, {'a.py': None, 'shadow': 'a link'})

    def test_a_long_file_is_read_up_to_the_limit_and_says_so(self):
        info = devfiles.read_archive(zip_of({'big.sql': 'INSERT INTO t VALUES (1);\n' * 40000, 'small.sql': 'SELECT 1;'}), 'dump.zip')
        big = info['files'][0]
        self.assertTrue(big['cut'])
        self.assertEqual(len(big['text']), devfiles.FILE_MAX)
        self.assertIn('long: the first', devfiles.listing(info, 'dump.zip'))

    def test_an_archive_that_expands_too_far_is_not_opened(self):
        with self.assertRaisesRegex(devfiles.ArchiveError, 'unpacks to more than 500 MB'):
            devfiles.read_archive(zip_of({'zeros-%d.bin' % i: b'\x00' * (60 * 1024 * 1024) for i in range(9)}), 'bomb.zip')
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode='w:gz') as t:
            i = tarfile.TarInfo('zeros.bin')
            i.size = 600 * 1024 * 1024

            class Zeros(io.RawIOBase):
                left = i.size

                def read(self, n=-1):
                    n = min(n if n and n > 0 else 1 << 20, self.left)
                    self.left -= n
                    return b'\x00' * n
            t.addfile(i, Zeros())
        self.assertLess(len(buf.getvalue()), 2 * 1024 * 1024)
        with self.assertRaisesRegex(devfiles.ArchiveError, 'unpacks to more than 500 MB'):
            devfiles.read_archive(buf.getvalue(), 'bomb.tar.gz')

    def test_too_many_entries_and_damaged_archives_say_why(self):
        many = io.BytesIO()
        with zipfile.ZipFile(many, 'w') as z:
            for i in range(devfiles.MAX_ENTRIES + 1):
                z.writestr('f%d' % i, '')
        with self.assertRaisesRegex(devfiles.ArchiveError, 'entries'):
            devfiles.read_archive(many.getvalue(), 'many.zip')
        with self.assertRaisesRegex(devfiles.ArchiveError, 'could not be opened'):
            devfiles.read_archive(b'PK\x03\x04' + b'\x00' * 60, 'broken.zip')
        with self.assertRaisesRegex(devfiles.ArchiveError, 'empty'):
            devfiles.read_archive(zip_of({}), 'empty.zip')

    def test_only_so_many_files_are_read_and_the_rest_is_said(self):
        info = devfiles.read_archive(zip_of({'f%04d.txt' % i: 'line %d' % i for i in range(devfiles.READ_FILES + 25)}), 'wide.zip')
        self.assertEqual((info['counts']['read'], info['counts']['over_limit']), (devfiles.READ_FILES, 25))
        self.assertIn('25 more text files were not read', devfiles.listing(info, 'wide.zip'))


class InTheLibrary(unittest.TestCase):
    def setUp(self):
        self.lib = Library(Path(tempfile.mkdtemp()))

    def test_a_zip_sent_in_the_chat_is_opened_and_each_file_is_a_part(self):
        it = self.lib.capture(zip_of(PROJECT), 'site.zip')
        self.assertEqual((it['kind'], it['status'], it['mime'], it['parts']), ('archive', 'ready', 'application/zip', 5))
        self.assertIn('5 files', it['note'])
        contents = self.lib.read(it['id'], 0)
        self.assertEqual(contents['part_title'], 'site.zip (contents)')
        self.assertIn('site/app.py', contents['text'])
        self.assertEqual(self.lib.read(it['id'], 3)['part_title'], 'site/app.py')
        self.assertIn('return 42', self.lib.read(it['id'], 3)['text'])
        hit = self.lib.search('landing page')['hits'][0]
        self.assertEqual((hit['item'], hit['part_title']), (it['id'], 'site/README.md'))
        self.assertEqual(self.lib.original_bytes(it['id'])[0][:2], b'PK')

    def test_a_tarball_and_an_upload_from_the_library_tab_read_the_same(self):
        it = self.lib.capture(tar_of(PROJECT), 'site.tar.gz')
        self.assertEqual((it['kind'], it['mime'], it['parts']), ('archive', 'application/x-tar', 5))
        up = self.lib.add(zip_of({'a/b.py': 'x = 1'}), 'code.zip')
        self.assertEqual((up['kind'], up['parts']), ('archive', 2))

    def test_a_chat_export_is_still_a_chat_export(self):
        convs = [{'title': 'Plan', 'create_time': 1750000000, 'mapping': {'a': {'message': {'author': {'role': 'user'}, 'content': {'parts': ['the plan']}, 'create_time': 1}}}}]
        it = self.lib.add(zip_of({'conversations.json': json.dumps(convs)}), 'chatgpt.zip')
        self.assertEqual(it['kind'], 'chat')
        with self.assertRaisesRegex(LibraryError, 'conversations.json'):
            self.lib.add(zip_of({'a.py': 'x'}), 'not-an-export.zip', {'kind': 'chat'})

    def test_source_files_of_every_kind_are_text(self):
        for name, raw in (('deploy.sh', b'#!/bin/sh\necho ok\n'), ('index.php', '<?php // se\xf1al ?>'.encode('cp1252')), ('page.html', b'<!doctype html><h1>Hi</h1>'),
                          ('script.ps1', 'Write-Host "hi"\r\n'.encode('utf-16')), ('main.py', b'print(1)\n'), ('query.sql', b'SELECT 1;'), ('Makefile', b'all:\n\ttrue\n')):
            it = self.lib.capture(raw, name)
            self.assertEqual((it['kind'], it['status'], it['parts'], it['mime']), ('document', 'ready', 1, 'text/plain'), name)
        self.assertIn('señal', self.lib.read(self.lib.list()['items'][5]['id'])['text'])

    def test_an_archive_that_cannot_be_opened_is_kept_and_says_why(self):
        it = self.lib.capture(b'PK\x03\x04' + b'\x00' * 60, 'broken.zip')
        self.assertEqual((it['status'], it['kind']), ('stored_only', 'document'))
        self.assertIn('not opened', it['note'])
        with self.assertRaisesRegex(LibraryError, 'could not be opened'):
            self.lib.add(b'PK\x03\x04' + b'\x00' * 61, 'broken2.zip')

    def test_archives_kept_unopened_before_this_release_are_opened_on_refresh(self):
        it = self.lib.capture(zip_of(PROJECT), 'site.zip')
        with self.lib.db() as db:
            db.execute("UPDATE items SET status='stored_only', kind='document', mime='application/octet-stream', chars=0, parts=0, note='Kept as an original; the library cannot read .zip files.' WHERE id=?", (it['id'],))
            db.execute('DELETE FROM parts')
            db.execute('DELETE FROM chunks')
        old = self.lib.capture(b'\xff\x00\x01\x02 not readable', 'blob.bin')
        self.assertEqual(self.lib.refresh(), 1)
        self.assertEqual((self.lib.item(it['id'])['kind'], self.lib.item(it['id'])['status'], self.lib.item(it['id'])['parts']), ('archive', 'ready', 5))
        self.assertIn('[checked 0.59.8]', self.lib.item(old['id'])['note'])
        self.assertEqual(self.lib.refresh(), 0)

    def test_reference_is_only_for_items_the_conversation_may_read(self):
        it = self.lib.capture(zip_of(PROJECT), 'site.zip')
        ref = self.lib.reference(it['id'])
        self.assertEqual((ref['name'], ref['bytes'], ref['sha256']), ('site.zip', it['bytes'], it['sha256']))
        self.lib.update(it['id'], {'use_chat': False})
        with self.assertRaisesRegex(LibraryError, 'not shared with conversations'):
            self.lib.reference(it['id'])
        with self.assertRaisesRegex(LibraryError, 'Unknown library item'):
            self.lib.reference('lib_000000000000')
        with self.lib.db() as db:
            db.execute("UPDATE items SET use_chat=1, labels='[\"health\"]' WHERE id=?", (it['id'],))
        with self.assertRaisesRegex(LibraryError, 'health'):
            self.lib.reference(it['id'])


if __name__ == '__main__':
    unittest.main()
