"""Conversations (v0.4.0 plan, MA-01): stable identities for the owner's conversations, and the routes that reach them.

One permanent Core thread and one permanent X thread per owner, and exactly one thread per approved run (keyed by the run's
job ID, so a retry, a pause or a restart keeps it and a second run on the same repository gets its own). Everything here is
decided on the server:

  route    (channel, account, chat, topic) -> thread. One active binding per source, set by the owner. A message from a
           source with no binding is never guessed into a thread: it is not stored and no session is named for it.
  turn     (thread, seq): the transport's event ID decides what a replay is. The same event twice is stored once; the same
           text with a new ID is a new message. Turns in one thread are serialized (seq is gapless and ordered).
  session  the gateway session that speaks for a thread, agent:main:conv-<thread>. Its binding, not anything in a request,
           gives the owner, the role and what the session may use: tools and context providers by role (ROLE_DEFAULTS, plus
           what installed add-ons grant a non-Core role), and personal context for the Core thread only. A missing, malformed,
           revoked or switched-off binding has no scope at all, and the plugins then give that session no tools and no
           personal context (web-plugin/conversations.mjs, connector-gate.mjs).
  provider a contextual read an add-on registers ("x.run_context"), called as function(scope, ref, env): the binding's scope,
           what to read (the request names only that, never whose) and where the server keeps state (env: gateway_state,
           state, now).

  post     (MA-05) a message the owner writes on the dashboard: stored at once as an owner turn in the thread the page names
           (an authenticated owner page addresses a thread by its ID, so no route is involved), and queued for the gateway
           plugin, which long-polls conv_posts_wait, runs the turn in that thread's own session and reports conv_post_done.
           The browser's request ID makes a repeated click or a reconnect one message; a post nobody picks up within two
           minutes is answered "not run" and never run late, and one picked up but never answered is marked failed.

Existing personal history (recall.py) stays Core-only and is not touched: nothing here reads it or infers old assignments.
Owner-socket only, and off until `sudo procurator features on conversations` (features.py). Standard library only.
"""
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = 1
ROLES = ('core', 'x', 'run')
SPEAKERS = ('owner', 'agent', 'system')
MAX_BODY = 16000
MAX_RESULT = 16000          # characters of JSON a provider may return
SESSION_PREFIX = 'agent:main:conv-'
SESSION = re.compile(r'^agent:main:conv-([0-9a-f]{16})$')
THREAD = re.compile(r'^[0-9a-f]{16}$')
POST_ID = re.compile(r'^[A-Za-z0-9_-]{8,64}$')
MAX_POST = 4000             # characters the owner may write in one dashboard message
PICKUP_S = 120              # a dashboard post nobody picked up by then is "not run", and never runs late
ANSWER_S = 900              # one picked up but not answered by then is "failed" (the gateway may have restarted)
KEEP_POSTS_S = 7 * 86400
DASH_ROLES = ('x', 'run')   # the owner's own Core conversation stays where it is (Telegram); the dashboard talks to X and runs
OWNER = re.compile(r'^[a-z][a-z0-9-]{0,63}$')
CHANNEL = re.compile(r'^[a-z][a-z0-9-]{0,20}$')
TOKEN = re.compile(r'^[A-Za-z0-9._:@/+=-]{1,120}$')
TOPIC = re.compile(r'^[A-Za-z0-9._:@/+=-]{0,120}$')
JOB = re.compile(r'^[A-Za-z0-9._:-]{1,80}$')
PROVIDER = re.compile(r'^[a-z][a-z0-9_-]{0,30}\.[a-z][a-z0-9_]{0,40}$')
TOOL = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
REF = re.compile(r'^([0-9a-f]{16}):([1-9][0-9]{0,8})$')
CONTROL = re.compile('[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u202a-\u202e\u2066-\u2069]')

# What each role's session may use before any add-on adds to it. The Core thread is the owner's own conversation: the same
# tools and context as their chat. X and run threads start with the shared-context tools; an add-on grants them more by name.
SHARED_TOOLS = ['progress_update_handoff', 'progress_update_prepare',   # MA-06: a progress email's sources, or a handoff to the chat
                'shared_context_save', 'shared_context_search']      # MA-03: every conversation shares context (shared_context.py)
ROLE_DEFAULTS = {
    'core': {'tools': '*', 'providers': '*', 'personal': True},
    'x': {'tools': SHARED_TOOLS, 'providers': [], 'personal': False},
    'run': {'tools': SHARED_TOOLS, 'providers': [], 'personal': False},
}
ACTIONS = ('conv_status', 'conv_scopes', 'conv_thread_ensure', 'conv_archive', 'conv_route_bind', 'conv_route_revoke',
           'conv_inbound', 'conv_session_bind', 'conv_session_revoke', 'conv_session_scope', 'conv_reply', 'conv_recent',
           'conv_search', 'conv_context', 'conv_capacity', 'conv_posts_wait', 'conv_post_done', 'conv_threads', 'conv_thread_find')
ALWAYS = ('conv_status', 'conv_scopes', 'conv_capacity')     # answer while switched off (what is on; no sessions)
WITHHELD = '(not kept: this message named a health connection, grant or effect)'
OFF = 'Conversations are off on this server. To turn them on: sudo procurator features on conversations'


class Refused(ValueError):
    pass


def _clean(text, limit):
    try:
        from recall import scrub          # the same scrubbing as the owner's chat memory (keys, card numbers, codes)
        out = scrub(text)
    except Exception:
        out = CONTROL.sub('', str(text or '')).strip()
    return out[:limit]


def _short(value, limit, what):
    v = '' if value is None else str(value)
    if len(v) > limit or CONTROL.search(v):
        raise Refused('%s is too long or has control characters' % what)
    return v


class Conversations:
    def __init__(self, path, installation=None, features=None, providers=None, grants=None, screen=None, provider_env=None, now=time.time):
        self.path = str(path)
        self.now = now
        self.features = features
        self.providers = providers or (lambda name: None)
        self.grants = grants or (lambda role: {})
        self.screen = screen              # text -> True when it must not be kept (the broker's health check, as for chat memory)
        self.provider_env = dict(provider_env or {})   # where a provider may read from: {'gateway_state': ..., 'state': ...}
        self._lock = threading.RLock()
        self._posted = threading.Condition()   # wakes the plugin's long poll when the dashboard posts
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._migrate(installation)

    # -- storage ----------------------------------------------------------------------------------------------------------
    @contextmanager
    def db(self, write=False):
        con = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        con.row_factory = sqlite3.Row
        try:
            con.execute('PRAGMA foreign_keys=ON')
            if write:
                con.execute('BEGIN IMMEDIATE')
            yield con
            if write:
                con.execute('COMMIT')
        except BaseException:
            if write:
                try:
                    con.execute('ROLLBACK')
                except sqlite3.Error:
                    pass
            raise
        finally:
            con.close()

    def _migrate(self, installation):
        with self._lock, self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT NOT NULL)')
            have = db.execute("SELECT v FROM meta WHERE k='schema'").fetchone()
            if have and int(have['v']) > SCHEMA:
                raise Refused('conversations.sqlite3 is from a newer PROCURATOR (schema %s); this one reads %d' % (have['v'], SCHEMA))
            # Additive only: each statement creates what is missing (executescript commits by itself, so it runs alone).
            db.executescript('''
                CREATE TABLE IF NOT EXISTS threads(
                  id TEXT PRIMARY KEY CHECK(length(id)=16),
                  owner TEXT NOT NULL CHECK(length(owner) BETWEEN 1 AND 64),
                  installation TEXT NOT NULL CHECK(length(installation) BETWEEN 1 AND 64),
                  role TEXT NOT NULL CHECK(role IN ('core','x','run')),
                  job_key TEXT NOT NULL DEFAULT '' CHECK(length(job_key) <= 80),
                  project TEXT CHECK(project IS NULL OR length(project) <= 80),
                  title TEXT NOT NULL DEFAULT '' CHECK(length(title) <= 200),
                  lifecycle TEXT NOT NULL DEFAULT 'live' CHECK(lifecycle IN ('live','archived')),
                  revision INTEGER NOT NULL DEFAULT 1,
                  created REAL NOT NULL, updated REAL NOT NULL,
                  UNIQUE(owner, installation, role, job_key));
                CREATE TABLE IF NOT EXISTS routes(
                  id INTEGER PRIMARY KEY,
                  owner TEXT NOT NULL, installation TEXT NOT NULL,
                  channel TEXT NOT NULL CHECK(length(channel) <= 21),
                  account TEXT NOT NULL CHECK(length(account) <= 120),
                  chat TEXT NOT NULL CHECK(length(chat) <= 120),
                  topic TEXT NOT NULL DEFAULT '' CHECK(length(topic) <= 120),
                  thread_id TEXT NOT NULL REFERENCES threads(id),
                  generation INTEGER NOT NULL,
                  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                  created REAL NOT NULL, ended REAL);
                CREATE UNIQUE INDEX IF NOT EXISTS routes_one_active ON routes(installation, channel, account, chat, topic) WHERE active=1;
                CREATE TABLE IF NOT EXISTS turns(
                  thread_id TEXT NOT NULL REFERENCES threads(id),
                  seq INTEGER NOT NULL CHECK(seq >= 1),
                  event_id TEXT NOT NULL CHECK(length(event_id) BETWEEN 1 AND 120),
                  speaker TEXT NOT NULL CHECK(speaker IN ('owner','agent','system')),
                  ts REAL NOT NULL,
                  body TEXT NOT NULL CHECK(length(body) <= 16000),
                  reply_to TEXT CHECK(reply_to IS NULL OR length(reply_to) <= 30),
                  refs TEXT NOT NULL DEFAULT '[]' CHECK(length(refs) <= 4000),
                  PRIMARY KEY(thread_id, seq), UNIQUE(thread_id, event_id));
                CREATE TABLE IF NOT EXISTS posts(
                  request_id TEXT PRIMARY KEY CHECK(length(request_id) BETWEEN 8 AND 64),
                  thread_id TEXT NOT NULL REFERENCES threads(id),
                  seq INTEGER NOT NULL CHECK(seq >= 1),
                  digest TEXT NOT NULL CHECK(length(digest) = 64),
                  state TEXT NOT NULL CHECK(state IN ('queued','answered','failed','not_run')),
                  created REAL NOT NULL, delivered REAL, done REAL,
                  answer_seq INTEGER,
                  note TEXT CHECK(note IS NULL OR length(note) <= 300));
                CREATE INDEX IF NOT EXISTS posts_by_thread ON posts(thread_id, seq);
                CREATE TABLE IF NOT EXISTS sessions(
                  session_key TEXT PRIMARY KEY,
                  thread_id TEXT NOT NULL UNIQUE REFERENCES threads(id),
                  owner TEXT NOT NULL,
                  generation INTEGER NOT NULL,
                  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                  created REAL NOT NULL, revoked REAL);
            ''')
        with self._lock, self.db(write=True) as db:
            db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('schema', ?)", (str(SCHEMA),))
            if not db.execute("SELECT 1 FROM meta WHERE k='owner'").fetchone():
                db.execute("INSERT INTO meta(k, v) VALUES('owner', ?)", ('owner-' + secrets.token_hex(6),))
            if installation:
                db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('installation', ?)", (_short(installation, 64, 'installation'),))
            elif not db.execute("SELECT 1 FROM meta WHERE k='installation'").fetchone():
                db.execute("INSERT INTO meta(k, v) VALUES('installation', ?)", ('inst-' + secrets.token_hex(6),))
            meta = dict(db.execute('SELECT k, v FROM meta').fetchall())
        self.box_owner, self.installation = meta['owner'], meta['installation']

    def on(self):
        if self.features is None:
            try:
                import features
                self.features = features.Features()
            except Exception:
                return False
        try:
            return bool(self.features.enabled('conversations'))
        except Exception:
            return False

    # -- threads ----------------------------------------------------------------------------------------------------------
    def ensure_thread(self, owner, role, job_key='', project=None, title=''):
        """The thread for this owner, role and job: the existing one (live or archived), or a new one."""
        if not OWNER.match(str(owner or '')):
            raise Refused('owner is not a valid owner id')
        if role not in ROLES:
            raise Refused('role must be one of %s' % ', '.join(ROLES))
        job_key = '' if job_key in (None, '') else str(job_key)
        if role == 'run' and not JOB.match(job_key):
            raise Refused('a run thread needs its job ID (letters, digits and ._:- only, at most 80)')
        if role != 'run' and job_key:
            raise Refused('only a run thread has a job ID: there is one %s thread per owner' % role)
        project = None if project in (None, '') else _short(project, 80, 'project')
        title = _clean(title, 200)
        with self._lock, self.db(write=True) as db:
            row = db.execute('SELECT * FROM threads WHERE owner=? AND installation=? AND role=? AND job_key=?',
                             (owner, self.installation, role, job_key)).fetchone()
            if row:
                return self._thread(row)
            t = self.now()
            tid = secrets.token_hex(8)
            db.execute('INSERT INTO threads(id, owner, installation, role, job_key, project, title, created, updated) '
                       'VALUES(?,?,?,?,?,?,?,?,?)', (tid, owner, self.installation, role, job_key, project, title, t, t))
            return self._thread(db.execute('SELECT * FROM threads WHERE id=?', (tid,)).fetchone())

    def _thread(self, row):
        return {k: row[k] for k in ('id', 'owner', 'installation', 'role', 'job_key', 'project', 'title', 'lifecycle', 'revision')}

    def _owned(self, db, owner, thread_id):
        row = db.execute('SELECT * FROM threads WHERE id=?', (str(thread_id or ''),)).fetchone() if THREAD.match(str(thread_id or '')) else None
        if not row or row['owner'] != owner or row['installation'] != self.installation:
            raise Refused('No such conversation.')       # the same answer for another owner's thread and for none
        return row

    def archive(self, owner, thread_id):
        with self._lock, self.db(write=True) as db:
            self._owned(db, owner, thread_id)
            db.execute("UPDATE threads SET lifecycle='archived', revision=revision+1, updated=? WHERE id=?", (self.now(), thread_id))
            return self._thread(db.execute('SELECT * FROM threads WHERE id=?', (thread_id,)).fetchone())

    # -- routes -----------------------------------------------------------------------------------------------------------
    @staticmethod
    def _source(channel, account, chat, topic):
        topic = '' if topic is None else str(topic)
        if not (CHANNEL.match(str(channel or '')) and TOKEN.match(str(account or '')) and TOKEN.match(str(chat or '')) and TOPIC.match(topic)):
            return None
        return str(channel), str(account), str(chat), topic

    def bind_route(self, owner, channel, account, chat, topic, thread_id):
        src = self._source(channel, account, chat, topic)
        if not src:
            raise Refused('channel, account, chat and topic must be plain identifiers')
        with self._lock, self.db(write=True) as db:
            self._owned(db, owner, thread_id)
            cur = db.execute('SELECT * FROM routes WHERE installation=? AND channel=? AND account=? AND chat=? AND topic=? AND active=1',
                             (self.installation,) + src).fetchone()
            if cur and cur['owner'] != owner:
                raise Refused('This source is bound to another owner; it was left as it is.')
            if cur and cur['thread_id'] == thread_id:
                return {'route': cur['id'], 'thread': thread_id, 'generation': cur['generation']}
            gen = (db.execute('SELECT MAX(generation) FROM routes WHERE installation=? AND channel=? AND account=? AND chat=? AND topic=?',
                              (self.installation,) + src).fetchone()[0] or 0) + 1
            t = self.now()
            if cur:
                db.execute('UPDATE routes SET active=0, ended=? WHERE id=?', (t, cur['id']))
            rid = db.execute('INSERT INTO routes(owner, installation, channel, account, chat, topic, thread_id, generation, created) '
                             'VALUES(?,?,?,?,?,?,?,?,?)', (owner, self.installation) + src + (thread_id, gen, t)).lastrowid
            return {'route': rid, 'thread': thread_id, 'generation': gen}

    def revoke_route(self, owner, channel, account, chat, topic):
        src = self._source(channel, account, chat, topic)
        if not src:
            return {'revoked': 0}
        with self._lock, self.db(write=True) as db:
            n = db.execute('UPDATE routes SET active=0, ended=? WHERE owner=? AND installation=? AND channel=? AND account=? AND chat=? '
                           'AND topic=? AND active=1', (self.now(), owner, self.installation) + src).rowcount
            return {'revoked': n}

    def resolve(self, channel, account, chat, topic):
        """The thread bound to exactly this source, or None. Never a guess: no prefix, case or nearest match."""
        src = self._source(channel, account, chat, topic)
        if not src:
            return None
        with self.db() as db:
            r = db.execute('SELECT r.owner, r.generation, t.* FROM routes r JOIN threads t ON t.id=r.thread_id WHERE r.installation=? AND '
                           'r.channel=? AND r.account=? AND r.chat=? AND r.topic=? AND r.active=1', (self.installation,) + src).fetchone()
        if not r or r['installation'] != self.installation:
            return None
        return {'thread': r['id'], 'owner': r['owner'], 'role': r['role'], 'route_generation': r['generation']}

    # -- turns ------------------------------------------------------------------------------------------------------------
    def _append(self, db, owner, thread_id, event_id, speaker, body, reply_to=None, refs=None):
        if not TOKEN.match(str(event_id or '')):
            raise Refused('a turn needs its transport event ID (at most 120 plain characters)')
        if speaker not in SPEAKERS:
            raise Refused('speaker must be one of %s' % ', '.join(SPEAKERS))
        old = db.execute('SELECT seq, reply_to FROM turns WHERE thread_id=? AND event_id=?', (thread_id, str(event_id))).fetchone()
        if old:
            return {'seq': old['seq'], 'ref': '%s:%d' % (thread_id, old['seq']), 'duplicate': True, 'reply_dropped': False}
        dropped = False
        link = None
        if reply_to not in (None, ''):
            m = REF.match(str(reply_to))
            target = m and db.execute('SELECT t.owner, t.installation FROM turns u JOIN threads t ON t.id=u.thread_id '
                                      'WHERE u.thread_id=? AND u.seq=?', (m.group(1), int(m.group(2)))).fetchone()
            if target and target['owner'] == owner and target['installation'] == self.installation:
                link = str(reply_to)
            else:
                dropped = True          # into another owner's thread, or to nothing: not linked
        items = [str(x)[:120] for x in (refs or []) if isinstance(x, str) and x.strip()][:20]
        kept = _clean(body, MAX_BODY)
        if self.screen:
            try:
                withheld = bool(self.screen(kept))
            except Exception:
                withheld = 'health' in kept.lower()        # the check is down: hold back what might be health, as recall does
            if withheld:
                kept = WITHHELD
        seq = db.execute('SELECT COALESCE(MAX(seq), 0) + 1 FROM turns WHERE thread_id=?', (thread_id,)).fetchone()[0]
        db.execute('INSERT INTO turns(thread_id, seq, event_id, speaker, ts, body, reply_to, refs) VALUES(?,?,?,?,?,?,?,?)',
                   (thread_id, seq, str(event_id), speaker, self.now(), kept, link, json.dumps(items)))
        db.execute('UPDATE threads SET updated=? WHERE id=?', (self.now(), thread_id))
        return {'seq': seq, 'ref': '%s:%d' % (thread_id, seq), 'duplicate': False, 'reply_dropped': dropped}

    def inbound(self, channel, account, chat, topic, event_id, body, reply_to=None):
        """A message from a channel: resolved to its thread by the route alone, stored once per event, and the session that
        answers it named. A source with no route stores nothing and names nothing."""
        with self._lock:
            hit = self.resolve(channel, account, chat, topic)
            if not hit:
                return {'routed': False, 'why': 'No conversation is bound to this source; nothing was stored.'}
            with self.db(write=True) as db:
                out = self._append(db, hit['owner'], hit['thread'], event_id, 'owner', body, reply_to)
                key, gen = self._session_in(db, hit['owner'], hit['thread'])
            return dict(out, routed=True, thread=hit['thread'], role=hit['role'], session_key=key, generation=gen)

    def reply(self, session_key, event_id, body, reply_to=None, refs=None):
        """The agent's answer in its own thread. The thread is the session's binding; nothing in the request chooses it."""
        scope = self.session_scope(session_key)
        if not scope:
            raise Refused('This conversation has no authorized binding; nothing was stored.')
        with self._lock, self.db(write=True) as db:
            return dict(self._append(db, scope['owner'], scope['thread'], event_id, 'agent', body, reply_to, refs), thread=scope['thread'])

    def _turn(self, row):
        try:
            refs = json.loads(row['refs'])
        except ValueError:
            refs = []
        return {'ref': '%s:%d' % (row['thread_id'], row['seq']), 'seq': row['seq'], 'event_id': row['event_id'],
                'speaker': row['speaker'], 'ts': row['ts'], 'body': row['body'], 'reply_to': row['reply_to'], 'refs': refs}

    def recent(self, owner, thread_id, limit=20):
        limit = max(1, min(int(limit or 20), 200))
        with self.db() as db:
            self._owned(db, owner, thread_id)
            rows = db.execute('SELECT * FROM turns WHERE thread_id=? ORDER BY seq DESC LIMIT ?', (thread_id, limit)).fetchall()
        return [self._turn(r) for r in reversed(rows)]

    def recent_for(self, session_key, limit=20):
        scope = self.session_scope(session_key)
        if not scope:
            raise Refused('This conversation has no authorized binding.')
        return {'thread': scope['thread'], 'role': scope['role'], 'title': scope['title'], 'project': scope['project'],
                'job': scope['job_key'] or None, 'turns': self.recent(scope['owner'], scope['thread'], limit)}

    def search_for(self, session_key, query, limit=10):
        """Words in this conversation's own turns (every word must appear). Another thread is never searched here."""
        scope = self.session_scope(session_key)
        if not scope:
            raise Refused('This conversation has no authorized binding.')
        words = [w for w in re.split(r'\s+', _short(query, 200, 'query').strip()) if w][:8]
        if not words:
            return {'thread': scope['thread'], 'hits': []}
        like = ' AND '.join(["body LIKE ? ESCAPE '\\'"] * len(words))
        args = ['%' + w.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%' for w in words]
        with self.db() as db:
            self._owned(db, scope['owner'], scope['thread'])
            rows = db.execute('SELECT * FROM turns WHERE thread_id=? AND ' + like + ' ORDER BY seq DESC LIMIT ?',
                              [scope['thread']] + args + [max(1, min(int(limit or 10), 20))]).fetchall()
        return {'thread': scope['thread'], 'hits': [self._turn(r) for r in rows]}

    # -- the dashboard (MA-05) ---------------------------------------------------------------------------------------------
    def find_thread(self, owner, role, job_key=''):
        """The existing thread for this role and job, or None. Never creates one: a page cannot start a run's conversation."""
        if role not in ROLES:
            return None
        with self.db() as db:
            row = db.execute('SELECT * FROM threads WHERE owner=? AND installation=? AND role=? AND job_key=?',
                             (owner, self.installation, role, '' if job_key in (None, '') else str(job_key))).fetchone()
        return self._thread(row) if row else None

    def _sweep_posts(self, db):
        t = self.now()
        db.execute("UPDATE posts SET state='not_run', done=?, note=? WHERE state='queued' AND delivered IS NULL AND created<?",
                   (t, 'Not answered: the assistant did not pick this up within two minutes (it may be restarting). Nothing was run; ask again.', t - PICKUP_S))
        db.execute("UPDATE posts SET state='failed', done=?, note=? WHERE state='queued' AND delivered IS NOT NULL AND delivered<?",
                   (t, 'No answer came back (the assistant may have restarted during the turn). Ask again.', t - ANSWER_S))
        db.execute('DELETE FROM posts WHERE created<? AND state!=?', (t - KEEP_POSTS_S, 'queued'))

    @staticmethod
    def _post(row):
        return {'request_id': row['request_id'], 'thread': row['thread_id'], 'seq': row['seq'], 'state': row['state'],
                'answer_seq': row['answer_seq'], 'note': row['note'], 'created': row['created']}

    def post(self, owner, thread_id, body, request_id):
        """The owner's message from the dashboard, into the thread the page names. Stored now as an owner turn; queued for the
        plugin. The same request ID with the same text is the same message (a second click, a reconnect); with other text or
        another thread it is refused."""
        if not self.on():
            raise Refused(OFF)
        if not isinstance(request_id, str) or not POST_ID.match(request_id):
            raise Refused('Each message needs a request id (8-64 letters, digits, - or _). Reload the page.')
        text = _clean(body, MAX_POST + 1).strip()
        if not text:
            raise Refused('Write a message first.')
        if len(text) > MAX_POST:
            raise Refused('A message is at most %d characters.' % MAX_POST)
        digest = hashlib.sha256((str(thread_id) + '\n' + text).encode()).hexdigest()
        with self._lock, self.db(write=True) as db:
            row = self._owned(db, owner, thread_id)
            if row['role'] not in DASH_ROLES:
                raise Refused('Your own conversation with PROCURATOR stays in Telegram; this page talks to PROCURATOR-X and the runs.')
            self._sweep_posts(db)
            old = db.execute('SELECT * FROM posts WHERE request_id=?', (request_id,)).fetchone()
            if old:
                if old['thread_id'] != thread_id or old['digest'] != digest:
                    raise Refused('That request id was already used for a different message. Reload the page.')
                return dict(self._post(old), duplicate=True)
            turn = self._append(db, owner, thread_id, 'dash:' + request_id, 'owner', text)
            self._session_in(db, owner, thread_id)
            db.execute('INSERT INTO posts(request_id, thread_id, seq, digest, state, created) VALUES(?,?,?,?,?,?)',
                       (request_id, thread_id, turn['seq'], digest, 'queued', self.now()))
            out = self._post(db.execute('SELECT * FROM posts WHERE request_id=?', (request_id,)).fetchone())
        with self._posted:
            self._posted.notify_all()
        return dict(out, duplicate=False)

    def posts_wait(self, timeout_s=20.0):
        """The plugin's long poll: posts not yet picked up, each marked picked up as it is handed over (handed over once)."""
        end = time.monotonic() + min(max(float(timeout_s or 0), 0.0), 25.0)
        while True:
            if not self.on():
                return {'on': False, 'posts': []}
            with self._lock, self.db(write=True) as db:
                self._sweep_posts(db)
                rows = db.execute("SELECT p.*, t.role, t.job_key, t.owner, u.body FROM posts p JOIN threads t ON t.id=p.thread_id "
                                  "JOIN turns u ON u.thread_id=p.thread_id AND u.seq=p.seq WHERE p.state='queued' AND p.delivered IS NULL "
                                  "AND t.installation=? ORDER BY p.created LIMIT 5", (self.installation,)).fetchall()
                out = []
                for r in rows:
                    key, gen = self._session_in(db, r['owner'], r['thread_id'])
                    db.execute('UPDATE posts SET delivered=? WHERE request_id=?', (self.now(), r['request_id']))
                    out.append({'request_id': r['request_id'], 'thread': r['thread_id'], 'role': r['role'], 'job': r['job_key'] or None,
                                'seq': r['seq'], 'session_key': key, 'body': r['body']})
            if out:
                return {'on': True, 'posts': out}
            left = end - time.monotonic()
            if left <= 0:
                return {'on': True, 'posts': []}
            with self._posted:
                self._posted.wait(min(left, 1.0))

    def post_done(self, request_id, state, answer_seq=None, note=None):
        """The plugin's outcome for one post: answered (with the agent turn that answers it) or failed. The first one counts."""
        if not isinstance(request_id, str) or not POST_ID.match(request_id):
            raise Refused('request_id is not a post id')
        if state not in ('answered', 'failed'):
            raise Refused('state is answered or failed')
        with self._lock, self.db(write=True) as db:
            row = db.execute('SELECT * FROM posts WHERE request_id=?', (request_id,)).fetchone()
            if not row:
                raise Refused('No such post.')
            if row['state'] != 'queued':
                return dict(self._post(row), recorded=False)
            seq = None
            if state == 'answered':
                try:
                    seq = int(answer_seq)
                except (TypeError, ValueError):
                    raise Refused('an answered post names its answer turn (answer_seq)')
                hit = db.execute("SELECT 1 FROM turns WHERE thread_id=? AND seq=? AND speaker='agent' AND seq>?",
                                 (row['thread_id'], seq, row['seq'])).fetchone()
                if not hit:
                    raise Refused('answer_seq is not an answer in this conversation after the message')
            db.execute('UPDATE posts SET state=?, done=?, answer_seq=?, note=? WHERE request_id=?',
                       (state, self.now(), seq, None if note in (None, '') else _clean(note, 300), request_id))
            return dict(self._post(db.execute('SELECT * FROM posts WHERE request_id=?', (request_id,)).fetchone()), recorded=True)

    def _summary(self, db, row):
        last = db.execute('SELECT seq, ts, speaker FROM turns WHERE thread_id=? ORDER BY seq DESC LIMIT 1', (row['id'],)).fetchone()
        waiting = db.execute("SELECT COUNT(*) FROM posts WHERE thread_id=? AND state='queued'", (row['id'],)).fetchone()[0]
        return dict(self._thread(row), updated=row['updated'], created=row['created'], last_seq=last['seq'] if last else 0,
                    last_ts=last['ts'] if last else None, last_speaker=last['speaker'] if last else None, waiting=waiting)

    def dash_threads(self, owner, query=None, limit=100):
        """The owner's X and run conversations for the dashboard list: PROCURATOR-X first, then the newest. With a query, the
        ones whose title, job, project or turns hold every word."""
        words = [w for w in re.split(r'\s+', _short(query or '', 200, 'query').strip()) if w][:8]
        sql = "SELECT * FROM threads WHERE owner=? AND installation=? AND role IN ('x','run')"
        args = [owner, self.installation]
        for w in words:
            pat = '%' + w.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
            sql += (" AND (title LIKE ? ESCAPE '\\' OR job_key LIKE ? ESCAPE '\\' OR COALESCE(project,'') LIKE ? ESCAPE '\\' OR EXISTS("
                    "SELECT 1 FROM turns u WHERE u.thread_id=threads.id AND u.body LIKE ? ESCAPE '\\'))")
            args += [pat] * 4
        sql += " ORDER BY (role='x') DESC, updated DESC LIMIT ?"
        args.append(max(1, min(int(limit or 100), 200)))
        with self._lock, self.db(write=True) as db:
            self._sweep_posts(db)
            return [self._summary(db, r) for r in db.execute(sql, args).fetchall()]

    def dash_view(self, owner, thread_id, after=0, limit=200):
        """One conversation for the dashboard: its turns after `after` (oldest first) and the state of its recent posts. Only
        the thread the page names; another owner's thread or none gets the same refusal."""
        try:
            after = max(0, int(after or 0))
        except (TypeError, ValueError):
            after = 0
        limit = max(1, min(int(limit or 200), 200))
        with self._lock, self.db(write=True) as db:
            row = self._owned(db, owner, thread_id)
            self._sweep_posts(db)
            rows = db.execute('SELECT * FROM turns WHERE thread_id=? AND seq>? ORDER BY seq LIMIT ?', (thread_id, after, limit)).fetchall()
            posts = db.execute('SELECT * FROM posts WHERE thread_id=? AND (seq>? OR state=?) ORDER BY seq DESC LIMIT 50',
                               (thread_id, max(0, after - 50), 'queued')).fetchall()
            info = self._summary(db, row)
        return {'thread': info, 'turns': [self._turn(r) for r in rows], 'posts': [self._post(p) for p in reversed(posts)],
                'more': len(rows) == limit}

    # -- sessions ---------------------------------------------------------------------------------------------------------
    def _session_in(self, db, owner, thread_id):
        key = SESSION_PREFIX + thread_id
        row = db.execute('SELECT * FROM sessions WHERE session_key=?', (key,)).fetchone()
        if row and row['active']:
            return key, row['generation']
        gen = (row['generation'] + 1) if row else 1
        db.execute('INSERT OR REPLACE INTO sessions(session_key, thread_id, owner, generation, active, created, revoked) '
                   'VALUES(?,?,?,?,1,?,NULL)', (key, thread_id, owner, gen, self.now()))
        return key, gen

    def bind_session(self, owner, thread_id):
        with self._lock, self.db(write=True) as db:
            self._owned(db, owner, thread_id)
            key, gen = self._session_in(db, owner, thread_id)
            return {'session_key': key, 'thread': thread_id, 'generation': gen}

    def revoke_session(self, owner, session_key):
        m = SESSION.match(str(session_key or '')) if isinstance(session_key, str) else None
        if not m:
            return {'revoked': 0}
        with self._lock, self.db(write=True) as db:
            n = db.execute('UPDATE sessions SET active=0, revoked=? WHERE session_key=? AND owner=? AND active=1',
                           (self.now(), session_key, owner)).rowcount
            return {'revoked': n}

    def _grants(self, role):
        base = ROLE_DEFAULTS[role]
        if role == 'core':
            return dict(base)
        try:
            extra = self.grants(role) or {}
        except Exception:
            extra = {}
        tools = sorted(set(base['tools']) | {t for t in extra.get('tools') or [] if isinstance(t, str) and TOOL.match(t)})
        provs = sorted(set(base['providers']) | {p for p in extra.get('providers') or [] if isinstance(p, str) and PROVIDER.match(p)})
        return {'tools': tools, 'providers': provs, 'personal': False}

    def _scope(self, row):
        g = self._grants(row['role'])
        archived = row['lifecycle'] == 'archived'
        return {'session_key': row['session_key'], 'thread': row['id'], 'owner': row['owner'], 'installation': row['installation'],
                'role': row['role'], 'job_key': row['job_key'], 'project': row['project'], 'title': row['title'],
                'lifecycle': row['lifecycle'], 'generation': row['generation'],
                'tools': [] if archived else g['tools'], 'providers': g['providers'], 'personal': g['personal'] and not archived}

    def session_scope(self, session_key):
        """What a session may use, from its server-side binding; None when it has none (or conversations are off)."""
        if not isinstance(session_key, str) or not SESSION.match(session_key) or not self.on():
            return None
        with self.db() as db:
            row = db.execute('SELECT s.session_key, s.generation, s.owner AS bound_owner, t.* FROM sessions s JOIN threads t ON t.id=s.thread_id '
                             'WHERE s.session_key=? AND s.active=1', (session_key,)).fetchone()
        if not row or row['bound_owner'] != row['owner'] or row['installation'] != self.installation:
            return None
        return self._scope(row)

    def scopes(self):
        if not self.on():
            return []
        with self.db() as db:
            rows = db.execute('SELECT s.session_key, s.generation, s.owner AS bound_owner, t.* FROM sessions s JOIN threads t ON t.id=s.thread_id '
                              'WHERE s.active=1 AND t.installation=? ORDER BY s.created', (self.installation,)).fetchall()
        return [self._scope(r) for r in rows if r['bound_owner'] == r['owner']]

    # -- providers --------------------------------------------------------------------------------------------------------
    def context(self, session_key, provider, ref=None):
        scope = self.session_scope(session_key)
        if not scope:
            raise Refused('This conversation has no authorized binding.')
        name = str(provider or '')
        if not PROVIDER.match(name):
            raise Refused('provider is a name such as x.run_context')
        if scope['providers'] != '*' and name not in scope['providers']:
            return {'available': False, 'provider': name, 'why': 'provider %s is not granted to this conversation (%s)' % (name, scope['role'])}
        try:
            fn = self.providers(name)
        except Exception:
            fn = None
        if not callable(fn):
            return {'available': False, 'provider': name, 'why': 'provider %s is not installed on this server' % name}
        view = {k: scope[k] for k in ('owner', 'installation', 'thread', 'role', 'job_key', 'project', 'lifecycle')}
        try:
            result = fn(view, None if ref in (None, '') else _short(ref, 200, 'ref'), dict(self.provider_env, now=self.now()))
            text = json.dumps(result)
        except Refused:
            raise
        except Exception as e:
            return {'available': False, 'provider': name, 'why': 'the provider failed (%s)' % type(e).__name__}
        if len(text) > MAX_RESULT:
            return {'available': False, 'provider': name, 'why': 'the provider answer is too large (%d characters, at most %d)' % (len(text), MAX_RESULT)}
        return {'available': True, 'provider': name, 'result': json.loads(text)}

    def capacity(self):
        """MA-04: how many agent turns the gateway runs at once (agents.defaults.maxConcurrent in its openclaw.json)."""
        path = Path(self.provider_env.get('gateway_state') or '/opt/procurator/state') / 'openclaw.json'
        try:
            v = (json.loads(path.read_text()).get('agents') or {}).get('defaults', {}).get('maxConcurrent')
        except (OSError, ValueError, AttributeError):
            v = None
        ok = isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 64
        return {'max_concurrent': v if ok else None, 'read_from': 'openclaw.json' if ok else None}

    # -- status and the owner socket --------------------------------------------------------------------------------------
    def status(self):
        with self.db() as db:
            n = {t: db.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0] for t in ('threads', 'turns')}
            n['routes'] = db.execute('SELECT COUNT(*) FROM routes WHERE active=1').fetchone()[0]
            n['sessions'] = db.execute('SELECT COUNT(*) FROM sessions WHERE active=1').fetchone()[0]
        try:                                              # MA-07: which switches are on, for an add-on that gates on one
            switches = sorted(k for k, v in (self.features.read() if self.features is not None else {}).items() if v is True)
        except Exception:
            switches = []
        return dict(n, on=self.on(), schema=SCHEMA, switches=switches)

    def call(self, action, args, privileged=False):
        if not privileged:
            raise Refused('Conversations are handled on the owner socket only; nothing was done.')
        if action not in ACTIONS:
            raise Refused('unknown conversation action')
        a = args if isinstance(args, dict) else {}
        if action not in ALWAYS and not self.on():
            raise Refused(OFF)
        owner = self.box_owner          # an owner in the request is never read
        if action == 'conv_status':
            return self.status()
        if action == 'conv_scopes':
            return {'on': self.on(), 'scopes': self.scopes()}
        if action == 'conv_capacity':
            return self.capacity()
        if action == 'conv_thread_ensure':
            return self.ensure_thread(owner, a.get('role'), a.get('job'), a.get('project'), a.get('title') or '')
        if action == 'conv_archive':
            return self.archive(owner, a.get('thread'))
        if action == 'conv_route_bind':
            return self.bind_route(owner, a.get('channel'), a.get('account'), a.get('chat'), a.get('topic'), a.get('thread'))
        if action == 'conv_route_revoke':
            return self.revoke_route(owner, a.get('channel'), a.get('account'), a.get('chat'), a.get('topic'))
        if action == 'conv_inbound':
            return self.inbound(a.get('channel'), a.get('account'), a.get('chat'), a.get('topic'), a.get('event_id'), a.get('body'), a.get('reply_to'))
        if action == 'conv_session_bind':
            return self.bind_session(owner, a.get('thread'))
        if action == 'conv_session_revoke':
            return self.revoke_session(owner, a.get('session_key'))
        if action == 'conv_session_scope':
            return {'scope': self.session_scope(a.get('session_key'))}
        if action == 'conv_reply':
            return self.reply(a.get('session_key'), a.get('event_id'), a.get('body'), a.get('reply_to'), a.get('refs'))
        if action == 'conv_recent':
            return self.recent_for(a.get('session_key'), a.get('limit') or 20)
        if action == 'conv_search':
            return self.search_for(a.get('session_key'), a.get('query'), a.get('limit') or 10)
        if action == 'conv_posts_wait':
            return self.posts_wait(a.get('timeout_s', 20))
        if action == 'conv_threads':            # MA-08: the run picker (/xrun with no ID), newest first
            return {'threads': [{k: t[k] for k in ('id', 'role', 'job_key', 'title', 'project', 'lifecycle', 'last_ts')}
                                for t in self.dash_threads(owner, None, 20)]}
        if action == 'conv_thread_find':        # MA-08: an existing thread only; a message never creates a run's conversation
            return {'thread': self.find_thread(owner, a.get('role'), a.get('job'))}
        if action == 'conv_post_done':
            return self.post_done(a.get('request_id'), a.get('state'), a.get('answer_seq'), a.get('note'))
        return self.context(a.get('session_key'), a.get('provider'), a.get('ref'))
