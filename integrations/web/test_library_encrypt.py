"""0.34.0 encryption at rest for library originals: sealed on disk, readable through the library, migration both ways, key loss fails
closed, tampering and swapping are caught, rotation, nothing weaker when the package is missing."""
import hashlib, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as broker_mod
from broker import Broker
from test_broker import Provider
import libcrypt
from library import Library, LibraryError

DOC = b'The lease renews on March 1 and rent rises three percent. Tenant: Jordan Example.'
PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 64


@unittest.skipUnless(libcrypt.available(), 'cryptography is not installed')
class Encrypt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / 'library'
        self.lib = Library(self.root)
        self.files = self.root / 'files'

    def tearDown(self):
        self.tmp.cleanup()

    def sha(self, raw):
        return hashlib.sha256(raw).hexdigest()

    def test_off_by_default_files_are_plain(self):
        self.lib.capture(DOC, 'lease.txt')
        self.assertEqual((self.files / self.sha(DOC)).read_bytes(), DOC)
        st = self.lib.encryption_status()
        self.assertEqual((st['on'], st['sealed'], st['plain'], st['key']), (False, 0, 1, 'missing'))

    def test_new_files_are_sealed_and_still_readable(self):
        self.lib.set_encryption(True)
        it = self.lib.capture(DOC, 'lease.txt')
        disk = (self.files / self.sha(DOC)).read_bytes()
        self.assertTrue(disk.startswith(libcrypt.MAGIC))
        self.assertNotIn(b'lease renews', disk)
        data, _ = self.lib.original_bytes(it['id'])
        self.assertEqual(data, DOC)
        self.assertEqual(self.lib.search('lease renews rent', 'owner')['hits'][0]['item'], it['id'])    # the text index still works
        self.assertEqual(oct((self.files / self.sha(DOC)).stat().st_mode & 0o777), '0o600')
        self.assertEqual(oct(self.lib.keyfile.path.stat().st_mode & 0o777), '0o600')

    def test_turning_on_seals_existing_files_and_off_restores_them(self):
        a = self.lib.capture(DOC, 'lease.txt')
        b = self.lib.capture(PNG, 'pic.png')
        r = self.lib.set_encryption(True)
        self.assertEqual((r['rewritten'], r['sealed'], r['plain']), (2, 2, 0))
        self.assertEqual(self.lib.original_bytes(a['id'])[0], DOC)
        self.assertEqual(self.lib.original_bytes(b['id'])[0], PNG)
        r = self.lib.set_encryption(False)
        self.assertEqual((r['rewritten'], r['sealed'], r['plain']), (2, 0, 2))
        self.assertEqual((self.files / self.sha(DOC)).read_bytes(), DOC)
        self.assertTrue(self.lib.keyfile.exists())      # the key stays so older backups remain readable

    def test_turning_on_twice_is_a_no_op(self):
        self.lib.capture(DOC, 'lease.txt')
        self.lib.set_encryption(True)
        before = (self.files / self.sha(DOC)).read_bytes()
        self.assertEqual(self.lib.set_encryption(True)['rewritten'], 0)
        self.assertEqual((self.files / self.sha(DOC)).read_bytes(), before)

    def test_lost_key_fails_closed_and_never_makes_a_new_one_over_sealed_files(self):
        it = self.lib.capture(DOC, 'lease.txt')
        self.lib.set_encryption(True)
        self.lib.keyfile.path.unlink()
        with self.assertRaisesRegex(LibraryError, 'library key'):
            self.lib.original_bytes(it['id'])
        with self.assertRaisesRegex(LibraryError, 'library key'):
            self.lib.capture(b'a brand new file that must not be saved in plaintext', 'x.txt')
        self.assertEqual(self.lib.encryption_status()['key'], 'missing')
        with self.assertRaisesRegex(LibraryError, 'no library key'):
            self.lib.set_encryption(False)
        with self.assertRaisesRegex(LibraryError, 'library key'):
            self.lib.set_encryption(True)

    def test_wrong_key_does_not_open_and_a_restored_key_does(self):
        it = self.lib.capture(DOC, 'lease.txt')
        self.lib.set_encryption(True)
        good = self.lib.keyfile.path.read_text()
        self.lib.keyfile.path.write_text('ab' * 32 + '\n')
        with self.assertRaisesRegex(LibraryError, 'does not open'):
            self.lib.original_bytes(it['id'])
        self.lib.keyfile.path.write_text(good)
        self.assertEqual(self.lib.original_bytes(it['id'])[0], DOC)

    def test_a_sealed_file_swapped_under_another_name_is_rejected(self):
        a = self.lib.capture(DOC, 'a.txt')
        b = self.lib.capture(b'a second, different document about parking permits', 'b.txt')
        self.lib.set_encryption(True)
        (self.files / b['sha256']).write_bytes((self.files / a['sha256']).read_bytes())
        with self.assertRaises(LibraryError):
            self.lib.original_bytes(b['id'])

    def test_tampered_ciphertext_is_rejected(self):
        it = self.lib.capture(DOC, 'a.txt')
        self.lib.set_encryption(True)
        p = self.files / it['sha256']
        blob = bytearray(p.read_bytes())
        blob[-1] ^= 1
        p.write_bytes(bytes(blob))
        with self.assertRaises(LibraryError):
            self.lib.original_bytes(it['id'])

    def test_plaintext_file_that_starts_with_the_marker_is_still_read(self):
        raw = libcrypt.MAGIC + b'this text file just happens to start with the marker'
        it = self.lib.capture(raw, 'odd.txt')
        self.assertEqual(self.lib.original_bytes(it['id'])[0], raw)
        self.lib.set_encryption(True)
        self.assertEqual(self.lib.original_bytes(it['id'])[0], raw)
        self.assertEqual(self.lib.encryption_status()['sealed'], 1)

    def test_rotation_reseals_everything_under_a_new_key_and_drops_the_old(self):
        a = self.lib.capture(DOC, 'a.txt')
        self.lib.set_encryption(True)
        old = self.lib.keyfile.keys()[0]
        r = self.lib.rotate_key()
        self.assertEqual(r['rewritten'], 1)
        keys = self.lib.keyfile.keys()
        self.assertEqual(len(keys), 1)
        self.assertNotEqual(keys[0], old)
        self.assertEqual(self.lib.original_bytes(a['id'])[0], DOC)
        with self.assertRaises(libcrypt.CryptoError):
            libcrypt.unseal([old], a['sha256'], (self.files / a['sha256']).read_bytes())

    def test_rotation_needs_encryption_on(self):
        with self.assertRaisesRegex(LibraryError, 'off'):
            self.lib.rotate_key()

    def test_without_the_package_nothing_weaker_happens(self):
        with patch.object(libcrypt, 'available', return_value=False), patch.object(libcrypt, '_aead', side_effect=libcrypt.CryptoError('Encryption needs the cryptography package')):
            with self.assertRaisesRegex(libcrypt.CryptoError, 'cryptography package'):
                self.lib.set_encryption(True)
        self.assertFalse(self.lib.settings()['encrypt'])
        self.assertFalse(self.lib.keyfile.exists())

    def test_delete_removes_the_sealed_file(self):
        it = self.lib.capture(DOC, 'a.txt')
        self.lib.set_encryption(True)
        self.lib.delete(it['id'])
        self.assertFalse((self.files / it['sha256']).exists())

    def test_status_counts_and_notes_the_text_index(self):
        self.lib.capture(DOC, 'a.txt')
        self.lib.set_encryption(True)
        self.lib.capture(b'another document, saved after encryption was turned on', 'b.txt')
        st = self.lib.status()['encryption']
        self.assertEqual((st['on'], st['sealed'], st['plain'], st['text_index']), (True, 2, 0, 'not encrypted'))
        self.assertEqual(self.lib.status()['settings']['encrypt'], True)


@unittest.skipUnless(libcrypt.available(), 'cryptography is not installed')
class EncryptBroker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', Provider())
        self.lib = self.b.library_parts()

    def tearDown(self):
        self.tmp.cleanup()

    def test_owner_only(self):
        with self.assertRaises(Exception):
            self.b.call('library_encrypt', {'op': 'on'}, False)

    def test_on_download_attach_and_off(self):
        it = self.lib.capture(PNG, 'pic.png')
        r = self.b.call('library_encrypt', {'op': 'on'}, True)
        self.assertEqual((r['on'], r['sealed'], r['rewritten']), (True, 1, 1))
        dl = self.b.call('library_download', {'item': it['id']}, True)
        import base64
        self.assertEqual(base64.b64decode(dl['data_b64']), PNG)
        att = self.b.call('library_attach', {'item': it['id']}, False)
        self.assertTrue(att.get('library_item'))
        self.assertEqual(self.b.call('library_encrypt', {'op': 'status'}, True)['sealed'], 1)
        self.assertEqual(self.b.call('library_encrypt', {'op': 'off'}, True)['plain'], 1)
        with self.assertRaises(ValueError):
            self.b.call('library_encrypt', {'op': 'bogus'}, True)

    def test_setting_route_also_works_and_missing_package_message_is_readable(self):
        self.b.call('library_setting', {'key': 'encrypt', 'value': True}, True)
        self.assertTrue(self.lib.settings()['encrypt'])
        self.b.call('library_setting', {'key': 'encrypt', 'value': False}, True)
        with patch.object(libcrypt, '_aead', side_effect=libcrypt.CryptoError('Encryption needs the cryptography package on the server.')):
            with self.assertRaisesRegex(ValueError, 'cryptography package'):
                self.b.call('library_encrypt', {'op': 'on'}, True)


class NoPackage(unittest.TestCase):
    def test_message_names_the_apt_package(self):
        with patch.dict(sys.modules, {'cryptography': None, 'cryptography.hazmat': None, 'cryptography.hazmat.primitives': None,
                                       'cryptography.hazmat.primitives.ciphers': None, 'cryptography.hazmat.primitives.ciphers.aead': None}):
            self.assertFalse(libcrypt.available())
            with self.assertRaisesRegex(libcrypt.CryptoError, 'python3-cryptography'):
                libcrypt._aead()


if __name__ == '__main__':
    unittest.main()
