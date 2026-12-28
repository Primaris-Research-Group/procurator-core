"""Private staging for one import: bytes from the PC wait here, on Core, between the preview and the owner's decision.

Bounded in number, size and time. A staged file is written frame by frame as it arrives, in a folder only the broker can open, under a
random name; its details (name, reference, hash) are kept in memory only. It goes when it is imported, refused, discarded or too old,
and a restart of the broker empties the folder. While the library encrypts its originals, every frame is sealed with a key that exists
only in memory. Nothing here is a permanent copy, and nothing here is offered to the model.
"""
import os
import re
import secrets
import struct
import threading
import time
from pathlib import Path

MAX_FILE = 25 * 1024 * 1024          # library.MAX_UPLOAD; a test keeps the two equal
MAX_STAGES = 2
KEEP_S = 900
ID = re.compile(r'[a-f0-9]{32}')


class Full(Exception):
    """'busy' (too many staged files), 'quota' (no room on the server) or 'empty' (a file of no bytes)."""


class Stage:
    def __init__(self, root, size, crypt, until):
        self.id, self.size, self.until, self.got, self.frames = secrets.token_hex(16), size, until, 0, 0
        self.crypt, self.key, self.meta, self.timer = crypt, secrets.token_bytes(32) if crypt else None, None, None
        self.path = root / (self.id + '.part')
        self.file = os.fdopen(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb')

    def _tag(self, n):
        return 'icloud-stage:%s:%d' % (self.id, n)

    def write(self, part):
        if self.got + len(part) > self.size:
            raise ValueError('more bytes than announced')
        blob = self.crypt.seal(self.key, self._tag(self.frames), part) if self.crypt else bytes(part)
        self.file.write(struct.pack('>I', len(blob)) + blob)
        self.got, self.frames = self.got + len(part), self.frames + 1

    def data(self):
        out = bytearray()
        with open(self.path, 'rb') as f:
            for n in range(self.frames):
                blob = f.read(struct.unpack('>I', f.read(4))[0])
                out += self.crypt.unseal([self.key], self._tag(n), blob) if self.crypt else blob
        return bytes(out)


class Staging:
    """state: the broker's state folder. library: the owner's Library (its disk limits and its encryption switch hold here too)."""

    def __init__(self, state, library, now=time.time, keep=KEEP_S):
        self.root, self.library, self.now, self.keep = Path(state) / 'icloud-assets' / 'staging', library, now, keep
        self.lock, self.stages = threading.Lock(), {}
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)
        for f in self.root.glob('*.part'):               # left by the process before this one: its details and key are gone
            f.unlink(missing_ok=True)

    def begin(self, size):
        """An open stage for exactly `size` bytes. Raises Full."""
        if type(size) is int and size == 0:
            raise Full('empty')                          # nothing to keep, and the Library is not full
        if type(size) is not int or not 0 < size <= MAX_FILE:
            raise Full('quota')
        try:
            self.library.import_room(size)
        except ValueError:
            raise Full('quota') from None
        crypt = self.library.crypt if self.library.settings().get('encrypt') else None
        self.expire()
        with self.lock:
            if len(self.stages) >= MAX_STAGES:
                raise Full('busy')
            s = Stage(self.root, size, crypt, self.now() + self.keep)
            self.stages[s.id] = s
        s.timer = threading.Timer(self.keep, self.discard, (s.id,))      # goes by itself even when nobody asks again
        s.timer.daemon = True
        s.timer.start()
        return s

    def finish(self, s, meta):
        """The transfer is complete and checked: the stage can be previewed and imported from now on."""
        if s.got != s.size:
            raise ValueError('incomplete')
        s.file.close()
        s.meta = dict(meta)

    def get(self, sid):
        """(what is staged, its bytes, seconds left) or None: unknown, unfinished, expired and discarded look the same."""
        self.expire()
        with self.lock:
            s = self.stages.get(sid) if isinstance(sid, str) and ID.fullmatch(sid) else None
            if not s or s.meta is None:
                return None
            try:
                return dict(s.meta), s.data(), max(0, int(s.until - self.now()))
            except (OSError, ValueError, struct.error):
                return None

    def discard(self, sid):
        with self.lock:
            s = self.stages.pop(sid, None)
            if s:
                if s.timer:
                    s.timer.cancel()
                s.file.close()
                s.path.unlink(missing_ok=True)
        return s is not None

    def expire(self):
        for s in list(self.stages.values()):
            if s.until <= self.now():
                self.discard(s.id)

    def clear(self):
        for sid in list(self.stages):
            self.discard(sid)
