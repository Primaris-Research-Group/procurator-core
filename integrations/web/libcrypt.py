"""Encryption at rest for the library's original files (web 0.34.0).

What it protects: the files in library/files/ (the uploads, Telegram files, email attachments and Drive files kept as originals).
Each one is sealed with AES-256-GCM under a key kept in a separate file, so a copy of the library folder alone (a backup, a disk
image of the data volume, a stray rsync) is unreadable. What it does not protect: the extracted text and the search index in
library.sqlite3 (SQLite full-text search needs the text in the clear), anything with root on this server while the broker runs, and
a snapshot that includes both the library folder and the key file. Full-disk encryption of the droplet covers what this does not.

File format:  b'PRCLIB1\\n' + 12-byte random nonce + AES-GCM(ciphertext + 16-byte tag).  The associated data is the magic plus the
file's sha256 (its name on disk), so a sealed file cannot be swapped for another one without detection.

Key file (mode 600, default /var/lib/procurator-web/library.key, or PROCURATOR_LIBRARY_KEY_FILE): one 64-hex-character key per
line; the first is the current key, any further lines are older keys still needed to read files not yet resealed.

Needs the `cryptography` package (Debian/Ubuntu: apt-get install python3-cryptography). There is no fallback: if it is missing the
library refuses to turn encryption on, and refuses to read a sealed file, rather than doing anything weaker.

  python3 libcrypt.py export        print the key (to back it up; losing the key means losing the encrypted originals)
"""
import os
import re
import secrets
import sys
from pathlib import Path

MAGIC = b'PRCLIB1\n'
NONCE = 12
HEX = re.compile(r'^[0-9a-f]{64}$')


class CryptoError(ValueError):
    """A reason the owner can read."""


def available():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        return True
    except Exception:
        return False


def _aead():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM
    except Exception:
        raise CryptoError('Encryption needs the cryptography package on the server. Run: sudo apt-get install -y python3-cryptography, then restart procurator-web.')


def is_sealed(head):
    return bytes(head[:len(MAGIC)]) == MAGIC


def seal(key, sha, raw):
    nonce = os.urandom(NONCE)
    return MAGIC + nonce + _aead()(key).encrypt(nonce, bytes(raw), MAGIC + sha.encode('ascii'))


def unseal(keys, sha, blob):
    """The plaintext, or CryptoError when no key opens it."""
    if not is_sealed(blob) or len(blob) < len(MAGIC) + NONCE + 16:
        raise CryptoError('This file is not in the sealed format.')
    aead = _aead()
    nonce, body = blob[len(MAGIC):len(MAGIC) + NONCE], blob[len(MAGIC) + NONCE:]
    for key in keys:
        try:
            return aead(key).decrypt(nonce, body, MAGIC + sha.encode('ascii'))
        except Exception:
            continue
    raise CryptoError('This file is encrypted and the library key on this server does not open it. Restore library.key from your backup.')


class KeyFile:
    def __init__(self, path):
        self.path = Path(path)

    def exists(self):
        return self.path.is_file()

    def keys(self):
        """[current, older...] as bytes. Empty when the file is missing or unreadable."""
        try:
            lines = [ln.strip() for ln in self.path.read_text().splitlines() if ln.strip()]
        except OSError:
            return []
        return [bytes.fromhex(ln) for ln in lines if HEX.match(ln)]

    def _write(self, keys):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + '.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write('\n'.join(k.hex() for k in keys) + '\n')
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def create(self):
        if self.keys():
            raise CryptoError('A library key already exists.')
        self._write([secrets.token_bytes(32)])
        return self.keys()

    def rotate_in(self):
        """A new current key in front of the old ones (the old ones stay until every file is resealed)."""
        old = self.keys()
        if not old:
            raise CryptoError('There is no library key to rotate.')
        self._write([secrets.token_bytes(32)] + old)
        return self.keys()

    def retire_old(self):
        keys = self.keys()
        if keys:
            self._write(keys[:1])


def default_key_path(state):
    return Path(os.environ.get('PROCURATOR_LIBRARY_KEY_FILE') or (Path(state) / 'library.key'))


if __name__ == '__main__':
    if sys.argv[1:2] == ['export']:
        path = default_key_path(os.environ.get('PROCURATOR_WEB_STATE', '/var/lib/procurator-web'))
        ks = KeyFile(path).keys()
        if not ks:
            sys.exit('No library key at %s (encryption has not been turned on).' % path)
        print(ks[0].hex())
    else:
        sys.exit(__doc__)
