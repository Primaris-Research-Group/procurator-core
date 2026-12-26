"""One effect for one decision, whatever happens in between: a small journal on disk, written before the effect starts.

  apply_once(db, intent, now, authorize, effect)     runs effect(intent) at most once, ever, for one request

  intent      what exactly is to be done, as JSON values. It names its own 'request' and when it 'expires' (seconds). What is reserved, what
              authorize is asked about and what effect receives are one and the same bytes: sorted, compact UTF-8 JSON and its SHA-256
  authorize   authorize(request, digest): whether the owner's decision stands on exactly this. Only True is a yes. A digest is a name for
              the content; knowing one permits nothing
  effect      effect(intent) says 'local_verified' (read back where it was written), 'kept' (in PROCURATOR's own Library) or 'not_applied'
              (certain that nothing changed). Anything else, an exception included, is an end nobody saw

Answers: 'sync_pending' (read back there; whether iCloud has it is not known), 'kept', 'not_applied', 'unknown' (it may have happened),
'busy' (running right now), 'held' (an earlier action on the same target has no known end), 'denied' and 'failed' (the journal could not
be written). After 'denied', 'held' and 'failed' effect was not called. A request that ran gives its own answer again and never runs again.

The reservation is committed before effect is called. So a process that dies in the middle leaves 'started' behind, which is 'unknown' to
everyone after it. An unknown end holds its target: a new request, with a new id or other words, cannot go around it until settle().

The journal has the request's id, two hashes, a state and a time. No text, no name, no reference to an item. Mode 600.
"""
import contextlib
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import threading

from .windows import canonical

REQUEST = re.compile(r'[A-Za-z0-9_-]{8,64}')
ENDS = {'local_verified': 'sync_pending', 'kept': 'kept', 'not_applied': 'not_applied'}
OPEN = ('started', 'unknown')
SETTLED = ('sync_pending', 'kept', 'not_applied', 'owner_done', 'owner_not_done')
_guard, _running = threading.Lock(), set()                   # what this process is in the middle of


def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()


def hold(a):
    """The target an unknown end blocks: the item, or for a new item the place it goes to."""
    where = a.get('id') or [a.get('op'), a.get('folder')]
    return digest([a.get('owner'), a.get('machine'), a.get('account'), where])


@contextlib.contextmanager
def journal(path):
    """A connection inside one write transaction. The file is created for its owner only; SQLite gives its side files the same mode."""
    path = os.fspath(path)
    with contextlib.suppress(FileExistsError):
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    st = os.lstat(path)                                      # not opened again: closing it would drop SQLite's locks in this process
    if not stat.S_ISREG(st.st_mode):
        raise OSError('not a file')
    if stat.S_IMODE(st.st_mode) & 0o077:
        os.chmod(path, 0o600)
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS operations(request TEXT PRIMARY KEY, digest TEXT NOT NULL, hold TEXT NOT NULL, state TEXT NOT NULL, started REAL NOT NULL)')
        yield db
        db.execute('COMMIT')
    finally:
        db.close()                                           # without its COMMIT the transaction is rolled back


def _me(path, request):
    return os.path.realpath(path), request


def _now_state(path, row):
    """Call with _guard held: only then do the row and what is running belong together."""
    return row['state'] if row['state'] != 'started' else 'busy' if _me(path, row['request']) in _running else 'unknown'


def _number(v):
    return type(v) is int or type(v) is float and math.isfinite(v)


def apply_once(db, intent, now, authorize, effect):
    try:
        raw = canonical(intent)
        a = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return 'denied'
    if not isinstance(a, dict) or not isinstance(a.get('request'), str) or not REQUEST.fullmatch(a['request']) or type(a.get('expires')) is not int or not _number(now):
        return 'denied'
    request, sha = a['request'], hashlib.sha256(raw).hexdigest()
    try:
        if authorize(request, sha) is not True:
            return 'denied'
    except Exception:
        return 'denied'
    me = _me(db, request)
    try:
        with _guard:
            with journal(db) as j:
                row = j.execute('SELECT * FROM operations WHERE request=?', (request,)).fetchone()
                if row:
                    return _now_state(db, row) if row['digest'] == sha else 'denied'
                if now >= a['expires']:
                    return 'denied'
                if j.execute("SELECT 1 FROM operations WHERE hold=? AND state IN ('started','unknown')", (hold(a),)).fetchone():
                    return 'held'
                j.execute("INSERT INTO operations VALUES(?,?,?,'started',?)", (request, sha, hold(a), now))
            _running.add(me)                                 # committed: from here on this request has had its one chance
    except (OSError, sqlite3.Error):
        return 'failed'
    try:
        try:
            said = effect(a)
        except Exception:                                    # its words may carry the owner's text: they go nowhere
            said = None
        state = ENDS.get(said, 'unknown') if isinstance(said, str) else 'unknown'
        try:
            with journal(db) as j:
                j.execute('UPDATE operations SET state=? WHERE request=?', (state, request))
        except (OSError, sqlite3.Error):
            return 'unknown'                                 # 'started' stays behind, and that is what it will mean
        return state
    finally:
        with _guard:
            _running.discard(me)


def look(db, request):
    """(state, when it started) of a request that was reserved, else None."""
    with _guard, journal(db) as j:
        row = j.execute('SELECT * FROM operations WHERE request=?', (request,)).fetchone()
        return (_now_state(db, row), row['started']) if row else None


def holder(db, intent):
    """The request whose unknown end holds this intent's target, or None."""
    with _guard, journal(db) as j:
        row = j.execute("SELECT request FROM operations WHERE hold=? AND state IN ('started','unknown')", (hold(intent),)).fetchone()
        return row['request'] if row else None


def settle(db, request, state):
    """An unknown end became known. True when it was still open and is not running. It never makes anything run."""
    if state not in SETTLED:
        raise ValueError('not an end')
    with _guard:
        if _me(db, request) in _running:
            return False
        with journal(db) as j:
            return j.execute("UPDATE operations SET state=? WHERE request=? AND state IN ('started','unknown')", (state, request)).rowcount == 1
