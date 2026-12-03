"""AI chat store (web 0.51.x, Nov 23 2026): the owner's conversations with ChatGPT, Claude and Gemini, one row per conversation.

Filled by the nightly mirror on the PC (0.51.1, source `mirror`), by an app saving through the remote connector (0.51.2, source
`saved`) and by the export importers (source `export`). Searched through the memory index as source `aichat` (reference
SERVICE:ID), read back in pages with memory_read.

Rules, in code:
  * one row per (service, conversation id). The same conversation from two sources is one row: the newer `updated` wins; on a tie,
    the longer copy. An older or shorter copy changes nothing ("unchanged").
  * a conversation the health check refuses is skipped whole (not stored, not indexed) and counted; the check fails closed.
  * a forgotten conversation leaves a tombstone in the memory index; neither the mirror, an import nor a save brings it back.
  * AI chats are kept until forgotten (not the index's 400 days). Assistant turns are earlier AI output, not verified fact.
  * only text is kept: attachments and images by name. Turn text passes the memory index's own scrub when indexed.
aichats.sqlite3 is mode 600. Nothing here calls a model or the network.
"""
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import zlib
from contextlib import contextmanager

SERVICES = ('chatgpt', 'claude', 'gemini')
SOURCES = ('export', 'mirror', 'saved')
NAMES = {'chatgpt': 'ChatGPT', 'claude': 'Claude', 'gemini': 'Gemini'}
CONV_ID = re.compile(r'^[A-Za-z0-9_-]{4,80}$')
PROJECT = 200
TITLE = 200
TURN_CHARS = 60_000           # one turn; longer text is cut and marked
CONV_CHARS = 3_000_000        # one conversation, all turns
INDEX_TURNS = 30              # a long chat is indexed by its first and last 30 turns; memory_read pages through all of it
HEALTH_SLICE = 60_000
TRUST = 'An earlier conversation with an AI app. Assistant turns are earlier AI output, not verified fact; the owner\'s turns are what they wrote then.'


class ChatError(ValueError):
    pass


def ref_of(service, conv_id):
    return '%s:%s' % (service, conv_id)


def parse_ref(ref):
    m = re.match(r'^(chatgpt|claude|gemini):([A-Za-z0-9_-]{4,80})$', str(ref or ''))
    if not m:
        raise ChatError('An AI chat is named SERVICE:ID (chatgpt, claude or gemini).')
    return m.group(1), m.group(2)


def link_of(service, conv_id):
    if service == 'chatgpt':
        return 'https://chatgpt.com/c/' + conv_id
    if service == 'claude':
        return 'https://claude.ai/chat/' + conv_id
    return ''


def _ts(v):
    """A time as seconds: float or int seconds, milliseconds, or an ISO 8601 string. None when unreadable."""
    if v is None or v == '':
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        return v / 1000.0 if v > 1e11 else v
    s = str(v).strip()
    try:
        return _ts(float(s))
    except ValueError:
        pass
    import datetime as dt
    try:
        d = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.timestamp()
    except ValueError:
        return None


def clean_turns(turns):
    """[{role, text, ts?, files?}] → kept turns: role owner|assistant, text (control characters removed, cut at TURN_CHARS),
    ts in seconds or None, attachment names only. Empty turns are dropped."""
    out, total = [], 0
    for t in turns if isinstance(turns, list) else []:
        if not isinstance(t, dict):
            continue
        role = str(t.get('role') or '').lower()
        role = 'owner' if role in ('owner', 'user', 'human') else 'assistant' if role in ('assistant', 'ai', 'model', 'chatgpt', 'claude', 'gemini') else ''
        if not role:
            continue
        text = re.sub('[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]', '', str(t.get('text') or '')).strip()
        if len(text) > TURN_CHARS:
            text = text[:TURN_CHARS] + ' […cut]'
        files = [re.sub(r'[\r\n\t]', ' ', str(f))[:120] for f in (t.get('files') or []) if isinstance(f, (str, int))][:20]
        if not text and not files:
            continue
        if total + len(text) > CONV_CHARS:
            break
        total += len(text)
        out.append({'role': role, 'text': text, **({'ts': _ts(t.get('ts'))} if _ts(t.get('ts')) else {}), **({'files': files} if files else {})})
    return out


def transcript(service, turns, start=0):
    name = NAMES.get(service, 'AI')
    lines = []
    for t in turns:
        who = 'Owner' if t['role'] == 'owner' else name
        when = time.strftime('%Y-%m-%d %H:%M', time.gmtime(t['ts'])) + ' UTC' if t.get('ts') else ''
        files = (' [files: %s]' % ', '.join(t['files'])) if t.get('files') else ''
        lines.append('%s%s:%s %s' % (who, (' (%s)' % when) if when else '', files, t['text']))
    return '\n\n'.join(lines)


class ChatStore:
    def __init__(self, path, memindex=None, now=time.time):
        self.path, self.mem, self.now = str(path), memindex, now
        self.lock = threading.RLock()
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS conversations(service TEXT, conv_id TEXT, title TEXT, project TEXT, url TEXT, created REAL, updated REAL,
              source TEXT, app TEXT, sha TEXT, turns BLOB, n_turns INTEGER, chars INTEGER, first_seen REAL, last_seen REAL, PRIMARY KEY(service, conv_id));
            CREATE INDEX IF NOT EXISTS conv_updated ON conversations(updated);
            CREATE TABLE IF NOT EXISTS skipped(key TEXT PRIMARY KEY, service TEXT, why TEXT, at REAL);
            CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, service TEXT, started REAL, ended REAL, counts TEXT, note TEXT);''')
        try:
            os.chmod(self.path, 0o600)
        except Exception:
            pass

    @contextmanager
    def db(self):
        with self.lock:
            db = sqlite3.connect(self.path, timeout=15)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()

    # ------------------------------------------------------------------ checks
    def _forgotten(self, service, conv_id):
        return bool(self.mem is not None and self.mem.tombstoned('aichat', ref_of(service, conv_id)))

    def _health(self, text):
        """Why a conversation may not be kept (health), or None. Fails closed."""
        if self.mem is None:
            return None
        for i in range(0, max(len(text), 1), HEALTH_SLICE):
            why = self.mem.refused(text[i:i + HEALTH_SLICE])
            if why:
                return why
        return None

    # ------------------------------------------------------------------ write
    def upsert(self, service, conv_id, turns, title='', created=None, updated=None, project='', url='', source='export', app=None):
        """One conversation. Returns new | updated | unchanged | forgotten | skipped_health | empty."""
        if service not in SERVICES:
            raise ChatError('service is one of %s.' % ', '.join(SERVICES))
        if source not in SOURCES:
            raise ChatError('source is one of %s.' % ', '.join(SOURCES))
        conv_id = str(conv_id or '')
        if not CONV_ID.match(conv_id):
            raise ChatError('A conversation id is 4-80 letters, digits, - or _.')
        kept = clean_turns(turns)
        if not kept:
            return 'empty'
        if self._forgotten(service, conv_id):
            return 'forgotten'
        title = re.sub(r'\s+', ' ', str(title or '')).strip()[:TITLE] or 'Untitled'
        project = re.sub(r'\s+', ' ', str(project or '')).strip()[:PROJECT]
        url = str(url or '')[:400] if re.match(r'^https://', str(url or '')) else link_of(service, conv_id)
        times = [t['ts'] for t in kept if t.get('ts')]
        created = _ts(created) or (min(times) if times else None) or self.now()
        updated = _ts(updated) or (max(times) if times else None) or created
        body = transcript(service, kept)
        why = self._health(title + '\n' + body)
        key = hashlib.sha256(ref_of(service, conv_id).encode()).hexdigest()
        if why:
            with self.db() as db:
                db.execute('INSERT INTO skipped(key, service, why, at) VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET why=excluded.why, at=excluded.at',
                           (key, service, why[:40], self.now()))
                db.execute('DELETE FROM conversations WHERE service=? AND conv_id=?', (service, conv_id))
            if self.mem is not None:
                self.mem.drop('aichat', ref_of(service, conv_id))
            return 'skipped_health'
        sha = hashlib.sha256((title + '\n' + project + '\n' + body).encode()).hexdigest()
        chars = sum(len(t['text']) for t in kept)
        blob = zlib.compress(json.dumps(kept, separators=(',', ':')).encode(), 6)
        now = self.now()
        with self.db() as db:
            old = db.execute('SELECT sha, updated, chars, first_seen FROM conversations WHERE service=? AND conv_id=?', (service, conv_id)).fetchone()
            if old:
                if old['sha'] == sha:
                    db.execute('UPDATE conversations SET last_seen=? WHERE service=? AND conv_id=?', (now, service, conv_id))
                    return 'unchanged'
                newer = (updated or 0) > (old['updated'] or 0) + 1
                tie = abs((updated or 0) - (old['updated'] or 0)) <= 1
                if not (newer or (tie and chars > (old['chars'] or 0))):
                    db.execute('UPDATE conversations SET last_seen=? WHERE service=? AND conv_id=?', (now, service, conv_id))
                    return 'unchanged'
                db.execute('UPDATE conversations SET title=?, project=?, url=?, created=MIN(created, ?), updated=?, source=?, app=?, sha=?, turns=?, n_turns=?, '
                           'chars=?, last_seen=? WHERE service=? AND conv_id=?',
                           (title, project, url, created, updated, source, app, sha, blob, len(kept), chars, now, service, conv_id))
                state = 'updated'
            else:
                db.execute('INSERT INTO conversations(service, conv_id, title, project, url, created, updated, source, app, sha, turns, n_turns, chars, '
                           'first_seen, last_seen) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (service, conv_id, title, project, url, created, updated, source, app, sha, blob, len(kept), chars, now, now))
                state = 'new'
            db.execute('DELETE FROM skipped WHERE key=?', (key,))
        self._index(service, conv_id, title, project, url, updated, kept)
        return state

    def _index(self, service, conv_id, title, project, url, updated, kept):
        if self.mem is None:
            return
        import memory_index as MI
        ref = ref_of(service, conv_id)
        shown = kept if len(kept) <= 2 * INDEX_TURNS else kept[:INDEX_TURNS] + [{'role': 'assistant', 'text': '[… %d turns not indexed; memory_read has them]' % (len(kept) - 2 * INDEX_TURNS)}] + kept[-INDEX_TURNS:]
        head = '%s conversation%s: %s' % (NAMES[service], (' in project ' + project) if project else '', title)
        parts = MI.chunks(head + '\n\n' + transcript(service, shown))
        with self.mem.db() as db:
            self.mem.drop('aichat', ref, db=db)
            for i, text in enumerate(parts):
                self.mem.put('aichat', ref, text, title='%s: %s' % (NAMES[service], title), ts=updated, part='p%03d' % i, link=url, resolve=True, db=db)

    # ------------------------------------------------------------------ read
    def get(self, service, conv_id):
        with self.db() as db:
            r = db.execute('SELECT * FROM conversations WHERE service=? AND conv_id=?', (service, conv_id)).fetchone()
        if not r:
            return None
        d = dict(r)
        d['turns'] = json.loads(zlib.decompress(r['turns']).decode())
        return d

    def text_for_ref(self, ref):
        """The whole conversation as text, for memory_read (which pages it). None when it is not in the store."""
        try:
            service, conv_id = parse_ref(ref)
        except ChatError:
            return None
        c = self.get(service, conv_id)
        if not c:
            return None
        head = '%s conversation: %s%s\n%s\n\n' % (NAMES[service], c['title'], (' (project: %s)' % c['project']) if c['project'] else '', TRUST)
        return head + transcript(service, c['turns'])

    def updated_of(self, service, ids):
        """For the mirror: the stored `updated` of each id (missing ids are left out)."""
        ids = [i for i in ids if isinstance(i, str) and CONV_ID.match(i)][:500]
        if not ids:
            return {}
        with self.db() as db:
            return {r['conv_id']: r['updated'] for r in db.execute('SELECT conv_id, updated FROM conversations WHERE service=? AND conv_id IN (%s)'
                                                                   % ','.join('?' * len(ids)), [service] + ids)}

    # ------------------------------------------------------------------ forget
    def drop_ref(self, ref):
        """The memory index already left the tombstone (memory_forget); remove the stored copy."""
        try:
            service, conv_id = parse_ref(ref)
        except ChatError:
            return 0
        with self.db() as db:
            return db.execute('DELETE FROM conversations WHERE service=? AND conv_id=?', (service, conv_id)).rowcount

    def forget(self, service, conv_id):
        ref = ref_of(service, conv_id)
        if self.mem is not None:
            self.mem.forget(source='aichat', ref=ref)
        return {'forgotten': self.drop_ref(ref), 'ref': ref}

    # ------------------------------------------------------------------ runs and status
    def run_log(self, source, service, started, counts, note=''):
        with self.db() as db:
            db.execute('INSERT INTO runs(source, service, started, ended, counts, note) VALUES(?,?,?,?,?,?)',
                       (source, service, started, self.now(), json.dumps(counts), str(note or '')[:300]))
            db.execute('DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT 200)')

    def runs(self, n=20, source=None):
        with self.db() as db:
            q, a = 'SELECT * FROM runs', []
            if source:
                q += ' WHERE source=?'; a.append(source)
            rows = db.execute(q + ' ORDER BY id DESC LIMIT ?', a + [max(1, min(int(n), 100))]).fetchall()
        return [{**dict(r), 'counts': json.loads(r['counts'] or '{}')} for r in rows]

    def status(self):
        with self.db() as db:
            by = {}
            for r in db.execute('SELECT service, source, COUNT(*) n, MIN(created) lo, MAX(updated) hi, SUM(n_turns) turns FROM conversations GROUP BY service, source'):
                s = by.setdefault(r['service'], {'conversations': 0, 'turns': 0, 'oldest': None, 'newest': None, 'by_source': {}})
                s['conversations'] += r['n']; s['turns'] += r['turns'] or 0; s['by_source'][r['source']] = r['n']
                s['oldest'] = min(x for x in (s['oldest'], r['lo']) if x is not None) if r['lo'] is not None else s['oldest']
                s['newest'] = max(x for x in (s['newest'], r['hi']) if x is not None) if r['hi'] is not None else s['newest']
            skipped = {r['service']: r['n'] for r in db.execute('SELECT service, COUNT(*) n FROM skipped GROUP BY service')}
        day = lambda t: time.strftime('%Y-%m-%d', time.gmtime(t)) if t else None
        for s in by.values():
            s['oldest'], s['newest'] = day(s['oldest']), day(s['newest'])
        return {'services': by, 'skipped_health': skipped, 'kept': 'until forgotten'}
