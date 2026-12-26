"""The Windows source: the owner's iCloud Drive folder and hand-picked photos, read by the helper on their own PC.

Transport. Nothing new listens anywhere and the relay is unchanged. A request is a job of kind "icloud_assets" on the PC's
existing pull lane (lanes.submit): the PC fetches it with its own restricted key, its browser worker hands the frame to the
Windows helper over a private pipe, and the answer comes back as the job's result. One request, one frame, one job:

  hello                     what the PC offers: the capability, its binding, its scope, whether it is switched on
  list   kind, query        up to 50 rows by opaque reference (photos: only the ones the owner picked at the PC)
  stat   kind, item         the row of one item, read again
  hydrate kind, item, rev   ask Windows to download that one item, bounded by size and time
  open   kind, item, rev    read one item into the helper's memory: a transfer id, its size and its SHA-256
  chunk  transfer, seq      at most 768 KiB of it
  close  transfer           forget it

The capability is negotiated: a worker or helper that does not know it answers with an error, and the source is then
"unsupported". Nothing here carries a path, a command or a program name, in either direction.

Pairing. The helper is paired at the PC (integrations/icloud-assets/windows). The PC shows a code; offer() shows the same one
here, and pin() stores the binding only when the injected `authorize` callback, the owner's decision, accepts that exact action.
Every operation then checks the live binding against the pin, before and after a transfer. Names are untrusted text.
"""
import base64
import binascii
import hashlib
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from .policy import BIND, KINDS, PREVIEWS, READS, REF, route, select
from .staging import Full

JOB = 'icloud_assets'
CAPABILITY = 'icloud-assets.v1'
VERSION = 1
MAX_REQUEST = 16 * 1024
MAX_REPLY = 1200 * 1024
MAX_CHUNK = 768 * 1024
MAX_ITEM = 25 * 1024 * 1024          # library.MAX_UPLOAD; a test keeps the two equal
MAX_ROWS = 50
TRANSFER_S = 300                     # the whole of one read, however many frames
WORDS = ('unsupported', 'off', 'unpaired', 'mismatch', 'denied', 'stale', 'not_local', 'too_large', 'timeout', 'busy', 'failed')
MACHINE = re.compile(r'[a-z0-9-]{1,20}')
MODEL = re.compile(r'[A-Za-z0-9._:/-]{2,64}')
OPAQUE = re.compile(r'[a-f0-9]{32}')
SHA = re.compile(r'[a-f0-9]{64}')
BAD_NAME = re.compile(r'[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069/\\:]')


class Refused(Exception):
    """One fixed word from WORDS (or 'offline', 'no_answer', 'changed'); never text from the computer."""


def canonical(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def pairing_code(bind, scope):
    """The code both screens show. The helper computes it from the same bytes."""
    h = hashlib.sha256(b'procurator-icloud-assets-pair|' + canonical({'bind': bind, 'scope': scope})).hexdigest()[:16].upper()
    return '-'.join(h[i:i + 4] for i in range(0, 16, 4))


def clean_bind(v):
    if not isinstance(v, dict) or set(v) != set(BIND) or type(v['epoch']) is not int or not 0 < v['epoch'] < 2 ** 31:
        raise Refused('failed')
    for k, rule in (('pc', MACHINE), ('user', OPAQUE), ('account', OPAQUE), ('model', MODEL)):
        if not isinstance(v[k], str) or not rule.fullmatch(v[k]):
            raise Refused('failed')
    return dict(v)


def clean_scope(v, epoch):
    if not isinstance(v, dict) or set(v) != {'drive', 'photos', 'epoch'} or type(v['epoch']) is not int or v['epoch'] != epoch:
        raise Refused('failed')
    for k in KINDS:
        if not isinstance(v[k], list) or len(v[k]) > 1 or not all(isinstance(r, str) and OPAQUE.fullmatch(r) for r in v[k]):
            raise Refused('failed')
    if not v['drive'] and not v['photos']:
        raise Refused('failed')
    return {'drive': list(v['drive']), 'photos': list(v['photos']), 'epoch': epoch}


def clean_row(v):
    """One listed item, or None. The policy (select) still decides; this only fixes the shape and the name."""
    keys = {'kind', 'root', 'epoch', 'id', 'rev', 'name', 'size', 'local', 'private', 'redirect'}
    if not isinstance(v, dict) or set(v) != keys or not isinstance(v['id'], str) or not REF.fullmatch(v['id']):
        return None
    if not isinstance(v['name'], str) or not 0 < len(v['name']) <= 255 or BAD_NAME.search(v['name']) or v['name'] in ('.', '..'):
        return None
    if type(v['size']) is not int or v['size'] < 0:
        return None
    return dict(v)


class Paired:
    """A helper on one of the owner's computers: its pin here, and one frame there and back. mac.py has the others.
    lanes: the broker's Lanes (submit, machine). state: the broker's state folder. model: () -> the model now selected."""
    FILE, PIN, CAP, WORDS = 'windows.json', 'icloud_assets.pin', {'cap': CAPABILITY, 'max_chunk': MAX_CHUNK}, WORDS
    HELLO = 'hello'
    clean_scope = staticmethod(clean_scope)

    def __init__(self, lanes, state, model, now=time.time):
        self.lanes, self.model, self.now = lanes, model, now
        self.path = Path(state) / 'icloud-assets' / self.FILE
        self.lock, self.reading = threading.Lock(), threading.Lock()

    # ---------------------------------------------------------------- the owner's pin
    def _pins(self):
        try:
            v = json.loads(self.path.read_text())
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            return {}                                    # unreadable: nothing is paired
        return v if isinstance(v, dict) else {}

    def _save(self, pins):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_suffix('.tmp%s' % secrets.token_hex(4))
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(canonical(pins)); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def pinned(self, machine):
        p = self._pins().get(machine)
        try:
            bind = clean_bind(p['bind'])
            if bind['pc'] != machine:
                return None
            return {'bind': bind, 'scope': self.clean_scope(p['scope'], bind['epoch'])}
        except (Refused, KeyError, TypeError):
            return None

    def offer(self, machine):
        """What the PC asks to be pinned as, with the code to compare. Grants nothing."""
        h = self._hello(machine)
        if h['bind']['pc'] != machine:
            raise Refused('mismatch')
        return {'op': self.PIN, 'machine': machine, 'code': pairing_code(h['bind'], h['scope']), 'bind': h['bind'], 'scope': h['scope']}

    def pin(self, machine, authorize):
        """Store the PC's binding when `authorize(action)` accepts that exact action. The callback is the owner's decision."""
        try:
            action = self.offer(machine)
        except Refused as e:
            return {'status': str(e)}
        if authorize(json.loads(canonical(action))) is not True:
            return {'status': 'denied'}
        with self.lock:
            pins = self._pins()
            pins[machine] = {'bind': action['bind'], 'scope': action['scope'], 'at': int(self.now())}
            self._save(pins)
        return {'status': 'paired', 'code': action['code']}

    def unpin(self, machine):
        """Always allowed: it only takes access away."""
        with self.lock:
            pins = self._pins()
            gone = pins.pop(machine, None) is not None
            if gone:
                self._save(pins)
        return {'status': 'revoked' if gone else 'unpaired'}

    # ---------------------------------------------------------------- frames
    def _call(self, machine, op, timeout=40, **fields):
        if not isinstance(machine, str) or not MACHINE.fullmatch(machine):
            raise Refused('denied')
        if not (self.lanes.machine(machine) or {}).get('online'):
            raise Refused('offline')
        rid = secrets.token_hex(8)
        frame = {'v': VERSION, 'id': rid, 'op': op, **fields}
        if len(canonical(frame)) > MAX_REQUEST:
            raise Refused('denied')
        out, state = self.lanes.submit(machine, JOB, {'frame': frame}, timeout=timeout, grace=10)
        if state != 'ok':
            raise Refused('offline' if state == 'withdrawn' else 'no_answer')
        if not isinstance(out, str) or len(out) > MAX_REPLY:
            raise Refused('failed')
        try:
            r = json.loads(out)
        except (ValueError, RecursionError):
            raise Refused('failed') from None
        if not isinstance(r, dict):
            raise Refused('failed')
        if r.get('ok') is not True:
            word = r.get('error')
            if word == 'unknown job':                    # a worker from before this capability
                word = 'unsupported'
            raise Refused(word if isinstance(word, str) and word in self.WORDS else 'failed')
        if r.get('v') != VERSION or r.get('id') != rid:
            raise Refused('failed')
        return r

    def _hello(self, machine):
        r = self._call(machine, self.HELLO)
        if any(r.get(k) != v for k, v in self.CAP.items()):
            raise Refused('unsupported')
        bind = clean_bind(r.get('bind'))
        return {'bind': bind, 'scope': self.clean_scope(r.get('scope'), bind['epoch']), 'enabled': r.get('enabled') is True}


class WindowsSource(Paired):
    def _allowed(self, machine, op):
        """The pin, when the PC as it is right now still matches it for this operation."""
        pin = self.pinned(machine)
        if not pin:
            raise Refused('unpaired')
        h = self._hello(machine)
        live, want = {**h['bind'], 'online': True, 'enabled': h['enabled']}, 'preview' if op in PREVIEWS else 'windows'
        if h['scope'] != pin['scope'] or route(pin['bind'], live, op) != want:
            raise Refused('off' if not h['enabled'] else 'mismatch')
        if route(pin['bind'], {**live, 'model': self.model()}, op) != want:       # the model selected here, not the PC's word
            raise Refused('mismatch')
        return pin

    def _rows(self, machine, pin, op, kind, **fields):
        if not pin['scope'][kind]:
            raise Refused('denied')
        r = self._call(machine, op, bind=pin['bind'], kind=kind, root=pin['scope'][kind][0], timeout=75 if op == 'hydrate' else 45, **fields)
        rows = r.get('rows')
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise Refused('failed')
        good, hidden = [x for x in map(clean_row, rows) if x and x['kind'] == kind], r.get('hidden')
        hidden = hidden if type(hidden) is int and 0 <= hidden <= 20000 else 0
        return good, r.get('truncated') is True, hidden + len(rows) - len(good)

    # ---------------------------------------------------------------- what the brokers use
    def search(self, machine, kind, query=''):
        """Rows the owner's scope covers. Drive needs a name to look for; photos are the hand-picked set, never the library.
        hidden: how many matches were left out because they are shared, redirected or of unknown access (a number, no names)."""
        try:
            if kind not in KINDS or not isinstance(query, str) or len(query) > 100 or (kind == 'drive' and len(query.strip()) < 2):
                raise Refused('denied')
            pin = self._allowed(machine, 'drive.search' if kind == 'drive' else 'photos.read')
            rows, more, hidden = self._rows(machine, pin, 'list', kind, query=query.strip())
        except Refused as e:
            return {'status': str(e)}
        keep = [r for r in rows if select(pin['scope'], rows, r['id'], r['rev']) in ('ready', 'not_local')]
        return {'status': 'ok', 'untrusted': True, 'truncated': more, 'hidden': hidden + len(rows) - len(keep),
                'rows': [{k: r[k] for k in ('id', 'rev', 'name', 'size', 'local')} for r in keep]}

    def read(self, machine, op, ref, rev, hydrate=False):
        """One item's bytes, or a fixed status word. Reads from this PC or not at all."""
        if op not in READS or op == 'drive.search' or not isinstance(ref, str) or not REF.fullmatch(ref) or not isinstance(rev, str) or not 0 < len(rev) <= 64:
            return {'status': 'denied'}
        if not self.reading.acquire(blocking=False):
            return {'status': 'busy'}
        try:
            return self._read(machine, op, op.split('.')[0], ref, rev, hydrate is True)
        except Refused as e:
            return {'status': str(e)}
        finally:
            self.reading.release()

    def stage(self, machine, kind, ref, rev, staging, hydrate=False):
        """One item's bytes into private staging, for an import preview: frame by frame from the PC to a file on Core, never through a chat,
        a model, a web address or another service. {'status': 'staged', 'stage': id, ...} or a fixed word; anything but a complete, checked
        transfer leaves nothing behind."""
        if kind not in KINDS or not isinstance(ref, str) or not REF.fullmatch(ref) or not isinstance(rev, str) or not 0 < len(rev) <= 64:
            return {'status': 'denied'}
        if not self.reading.acquire(blocking=False):
            return {'status': 'busy'}
        held, done = [], False

        def sink(size):
            held.append(staging.begin(size))
            return held[0].write
        try:
            r = self._read(machine, 'library.import', kind, ref, rev, hydrate is True, sink)
            if r['status'] == 'ok':
                pin = self.pinned(machine)
                if not pin:                              # taken away in this very moment
                    raise Refused('unpaired')
                staging.finish(held[0], {**{k: r[k] for k in ('id', 'rev', 'name', 'size', 'sha256')}, 'model': pin['bind']['model'],
                                         'machine': machine, 'kind': kind, 'bind': pin['bind']})
                done = True
                r = {**r, 'status': 'staged', 'stage': held[0].id}
            return r
        except (Refused, Full) as e:
            return {'status': str(e)}
        except (OSError, ValueError):                    # the disk, or a stage that expired under a slow transfer
            return {'status': 'failed'}
        finally:
            if held and not done:
                staging.discard(held[0].id)
            self.reading.release()

    def still(self, machine, kind, ref, rev):
        """Whether this PC still offers exactly this revision to an import: select()'s word, or why it could not be asked. Moves no bytes."""
        try:
            return self._row(machine, self._allowed(machine, 'library.import'), kind, ref, rev)[0]
        except Refused as e:
            return str(e)

    def _row(self, machine, pin, kind, ref, seen, op='stat', **fields):
        rows, _, _ = self._rows(machine, pin, op, kind, item=ref, **fields)
        state = select(pin['scope'], rows, ref, seen)
        return state, next((r for r in rows if r['id'] == ref), None)

    def _read(self, machine, op, kind, ref, rev, hydrate, sink=None):
        """sink(size) gives the function that takes each part; without one the parts are kept in memory and returned as 'data'."""
        end = self.now() + TRANSFER_S
        pin = self._allowed(machine, op)
        state, row = self._row(machine, pin, kind, ref, rev)
        if state in ('ready', 'not_local') and row['size'] > MAX_ITEM:
            return {'status': 'too_large', 'size': row['size']}
        if state == 'not_local' and hydrate:
            state, row = self._row(machine, pin, kind, ref, rev, op='hydrate', rev=rev)
        if state != 'ready':
            return {'status': state}
        got = self._call(machine, 'open', bind=pin['bind'], kind=kind, root=pin['scope'][kind][0], item=ref, rev=rev, timeout=60)
        tid, size, sha = got.get('transfer'), got.get('size'), got.get('sha256')
        if not isinstance(tid, str) or not OPAQUE.fullmatch(tid):
            raise Refused('failed')
        try:
            if type(size) is not int or size != row['size'] or not 0 <= size <= MAX_ITEM or not isinstance(sha, str) or not SHA.fullmatch(sha):
                raise Refused('failed')
            data, got, digest = bytearray(), 0, hashlib.sha256()
            put = sink(size) if sink else data.extend
            for seq in range((size + MAX_CHUNK - 1) // MAX_CHUNK):
                if self.now() > end:
                    raise Refused('timeout')
                c = self._call(machine, 'chunk', bind=pin['bind'], transfer=tid, seq=seq)
                try:
                    part = base64.b64decode(c['data'].encode('ascii'), validate=True)
                except (KeyError, AttributeError, UnicodeEncodeError, binascii.Error):
                    raise Refused('failed') from None
                if c.get('seq') != seq or len(part) != min(MAX_CHUNK, size - got):
                    raise Refused('failed')
                put(part)
                digest.update(part)
                got += len(part)
        finally:
            try:
                self._call(machine, 'close', bind=pin['bind'], transfer=tid, timeout=20)
            except Refused:
                pass                                     # the helper drops a transfer by itself after two minutes
        if digest.hexdigest() != sha:
            raise Refused('failed')
        # Afterwards, the same questions again: still this PC, person, account, scope and model, and still this revision.
        if self._allowed(machine, op) != pin:
            raise Refused('mismatch')
        state, after = self._row(machine, pin, kind, ref, rev)
        if state != 'ready' or after != row:
            return {'status': state if state in ('stale', 'denied') else 'changed'}
        return {'status': 'ok', 'untrusted': True, 'id': ref, 'rev': rev, 'name': row['name'], 'size': size, 'sha256': sha,
                **({} if sink else {'data': bytes(data)})}
