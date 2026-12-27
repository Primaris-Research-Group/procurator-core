"""Work engine store (web 0.47.0, Nov 21 2026).

One task record for background work, kept in the broker's own SQLite store (/var/lib/procurator-web/work.sqlite3) instead of
JSON files inside the gateway container, and the browser lock that lets several tasks run at once without colliding.

0.51.15 (Nov 27): one browser PER MACHINE now (the Mac, the PC, and the cloud up to its limit), so the lock is per machine: a task
waits only when the machine it needs is in use.
Why the lock (0.47.0). The broker ran one browser at a time (Mac, PC and cloud together): broker.py refused a second open with
"Close or inspect the existing browser session first". Since 0.42.0 several background work sessions run at the same time,
so two of them that both needed the browser collided: the second failed, and nothing stopped it from closing the first
one's browser to get its own. Now every browser a background session opens is held by its task (holder T-7, a helper
T-7/p2, or a task packet packet:NAME). Another task that asks for the browser while it is held gets RESOURCE BUSY and parks
itself (work_wait) until it is free; it can never close a browser another task holds. The owner's conversation is told who
holds the browser and may close it if the owner says so.

A lock is tied to its browser session: it ends when that browser closes, whoever closes it, and when its task ends.

The task documents themselves are written by the plugin (deepwork.mjs keeps the state machine and a write-through copy);
this store keeps them durable, numbered and readable from the server side. Writing needs the owner socket (privileged):
the model-facing socket can only read lock status.
"""
import json
import re
import sqlite3
import threading
import time
from contextlib import contextmanager

ID_RE = re.compile(r'^T-(\d{1,6})$')
HOLDER_RE = re.compile(r'^(?:T-\d{1,6}(?:/p[1-9])?|packet:[a-z0-9][a-z0-9-]{0,23})$')
KINDS = ('job', 'packet')
RETAIN_DAYS = 400   # 0.49.3: archived task records are kept this long (pinned ones until unpinned)
STATUSES = ('queued', 'running', 'done', 'needs_owner', 'failed', 'cancelled', 'scheduled')
RESOURCES = {'browser': 'the browser'}
OPEN = ('open', 'creating', 'creation_uncertain')
DOC_MAX = 900_000


def holder_ok(value):
    return isinstance(value, str) and bool(HOLDER_RE.match(value))


def task_of(holder):
    """T-7/p2 -> T-7; packet:bg -> packet:bg."""
    return holder.split('/', 1)[0] if isinstance(holder, str) else None


def machine_of(row):
    p = str(row.get('provider_id') or '')
    if p.startswith('home:'):
        m = p.split(':')[1] if p.count(':') >= 2 else ''
        return {'mac': 'Mac', 'pc': 'PC', 'home': 'PC'}.get(m.lower(), 'home computer')
    return 'cloud'


def lane_of(row):
    """0.51.15: the machine a browser runs on, as the broker names it (mac, home = the PC), or 'cloud'."""
    p = str(row.get('provider_id') or '')
    return p.split(':')[1] if p.startswith('home:') and p.count(':') >= 2 else 'cloud'

LANES = ('mac', 'home', 'cloud')


class WorkStore:
    def __init__(self, path, sessions=None, now=time.time, cap=None, lanes_live=None):
        """sessions(): the broker's browser sessions that are not closed, as dicts with id, status, provider_id, created.
        cap(lane): how many browsers that machine (or the cloud) may run at once (0.51.15; default 1)."""
        self.path, self.sessions, self.now = path, sessions or (lambda: []), now
        self.cap = cap or (lambda lane: 1)
        self.lanes_live = lanes_live     # () -> the machines that can take a browser now (online home machines, 'cloud')
        self.known = lambda name: name   # 0.59.7: set by the broker to lanes.known (a PC is registered as "home" or "pc")
        self.lock = threading.RLock()
        self.last_busy = {}              # 0.58.2 (C1): task -> the machine whose browser answered RESOURCE BUSY last (memory only)
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,n INTEGER UNIQUE,kind TEXT,status TEXT,title TEXT,created REAL,updated REAL,
              finished REAL,doc TEXT);
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE IF NOT EXISTS locks(session_id TEXT PRIMARY KEY,resource TEXT,holder TEXT,title TEXT,since REAL);
            CREATE TABLE IF NOT EXISTS adopted(session_id TEXT PRIMARY KEY,holder TEXT,owner_tab TEXT,task_tab TEXT,since REAL);
            ''')
            # 0.49.3: finished tasks are archived after 7 days instead of deleted, and kept 400 days (pinned ones until unpinned).
            cols = {r['name'] for r in db.execute('PRAGMA table_info(tasks)')}
            if 'archived' not in cols:
                db.execute('ALTER TABLE tasks ADD COLUMN archived REAL')
            if 'pinned' not in cols:
                db.execute('ALTER TABLE tasks ADD COLUMN pinned INTEGER DEFAULT 0')

    @contextmanager
    def db(self):
        with self.lock:
            con = sqlite3.connect(self.path, timeout=30)
            con.row_factory = sqlite3.Row
            try:
                with con:
                    yield con
            finally:
                con.close()

    # ---------- task records ----------
    def next_n(self, db):
        r = db.execute("SELECT v FROM meta WHERE k='next'").fetchone()
        top = db.execute('SELECT MAX(n) m FROM tasks').fetchone()['m'] or 0
        return max(int(r['v']) if r else 1, top + 1)

    def put(self, doc):
        if not isinstance(doc, dict):
            raise ValueError('task must be an object')
        tid, n = doc.get('id'), doc.get('n')
        m = ID_RE.match(tid) if isinstance(tid, str) else None
        if not m or type(n) is not int or int(m.group(1)) != n:
            raise ValueError('task id must be T-N with its number')
        if doc.get('kind', 'job') not in KINDS:
            raise ValueError('unknown task kind')
        if doc.get('status') not in STATUSES:
            raise ValueError('unknown task status')
        body = json.dumps(doc, separators=(',', ':'), ensure_ascii=False)
        if len(body) > DOC_MAX:
            raise ValueError('task record too large')
        title = str(doc.get('title') or '')[:120]
        created = doc.get('created_ms') or (self.now() * 1000)
        with self.db() as db:
            db.execute('INSERT INTO tasks(id,n,kind,status,title,created,updated,finished,doc) VALUES(?,?,?,?,?,?,?,?,?) '
                       'ON CONFLICT(id) DO UPDATE SET kind=excluded.kind,status=excluded.status,title=excluded.title,updated=excluded.updated,'
                       'finished=excluded.finished,doc=excluded.doc,archived=NULL',
                       (tid, n, doc.get('kind', 'job'), doc['status'], title, created / 1000.0, self.now(),
                        (doc.get('finished_ms') or 0) / 1000.0 or None, body))
            nxt = self.next_n(db)
            db.execute("INSERT INTO meta(k,v) VALUES('next',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (str(max(nxt, n + 1)),))
        return {'saved': tid}

    def load(self):
        """The live tasks (archived ones stay in the store; work_get and work_list still show them)."""
        with self.db() as db:
            rows = db.execute('SELECT doc FROM tasks WHERE archived IS NULL ORDER BY n').fetchall()
            return {'tasks': [json.loads(r['doc']) for r in rows], 'next': self.next_n(db)}

    def archive(self, tid):
        """0.49.3: a finished task leaves the plugin's live list but keeps its record (notes, result, verifier report)."""
        with self.db() as db:
            n = db.execute("UPDATE tasks SET archived=? WHERE id=? AND archived IS NULL AND status IN ('done','needs_owner','failed','cancelled')",
                           (self.now(), tid)).rowcount
        return {'archived': tid if n else None}

    def pin(self, tid, on=True):
        with self.db() as db:
            n = db.execute('UPDATE tasks SET pinned=? WHERE id=?', (1 if on else 0, tid)).rowcount
        if not n:
            raise ValueError('No task %s.' % tid)
        return {'task': tid, 'pinned': bool(on)}

    def prune(self, days=RETAIN_DAYS):
        """Archived tasks finished more than `days` ago are deleted, unless pinned. Returns the ids removed."""
        cut = self.now() - days * 86400
        with self.db() as db:
            ids = [r['id'] for r in db.execute('SELECT id FROM tasks WHERE archived IS NOT NULL AND COALESCE(pinned,0)=0 AND COALESCE(finished,updated)<?', (cut,))]
            for tid in ids:
                db.execute('DELETE FROM tasks WHERE id=?', (tid,))
        return ids

    def get(self, tid):
        with self.db() as db:
            r = db.execute('SELECT doc FROM tasks WHERE id=?', (tid,)).fetchone()
        return json.loads(r['doc']) if r else None

    def touched(self, start, end, limit=20000):
        """0.56.1 (task-log export, dashboard_export.py): the task records with any work in [start, end) (seconds): created
        before end and last written at or after start, live and archived, oldest first. Read-only."""
        with self.db() as db:
            rows = db.execute('SELECT doc FROM tasks WHERE created<? AND COALESCE(updated,created)>=? ORDER BY n LIMIT ?', (end, start, int(limit))).fetchall()
        out = []
        for r in rows:
            try:
                out.append(json.loads(r['doc']))
            except ValueError:
                continue
        return out

    def remove(self, tid):
        with self.db() as db:
            db.execute('DELETE FROM tasks WHERE id=?', (tid,))
        return {'removed': tid}

    def summaries(self, limit=20):
        with self.db() as db:
            rows = db.execute('SELECT id,n,kind,status,title,created,updated,finished,archived,COALESCE(pinned,0) pinned FROM tasks ORDER BY n DESC LIMIT ?', (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---------- the browser lock ----------
    def open_sessions(self):
        try:
            return [dict(s) for s in (self.sessions() or []) if (s.get('status') if isinstance(s, dict) else s['status']) in OPEN]
        except Exception:
            return []

    def locks(self):
        """Locks whose browser is still open; stale rows (browser closed or expired) are dropped here."""
        live = {s['id']: s for s in self.open_sessions()}
        with self.db() as db:
            rows = [dict(r) for r in db.execute('SELECT * FROM locks').fetchall()]
            gone = [r['session_id'] for r in rows if r['session_id'] not in live]
            for sid in gone:
                db.execute('DELETE FROM locks WHERE session_id=?', (sid,))
        out = []
        for r in rows:
            s = live.get(r['session_id'])
            if s:
                out.append({**r, 'machine': machine_of(s)})
        return out

    def holder_of(self, session_id):
        for r in self.locks():
            if r['session_id'] == session_id:
                return r
        return None

    def busy(self, resource='browser', lane=None):
        """Who has the browser: None when it is free, else {holder|None (the owner's conversation), title, machine, since, session_id}.
        0.51.15: lane (mac, home, cloud) asks about that machine only; without it, busy means every machine is full."""
        if resource not in RESOURCES:
            raise ValueError('Unknown resource ' + str(resource) + '; use one of: ' + ', '.join(RESOURCES))
        open_ = self.open_sessions()
        if not open_:
            return None
        count = lambda ln: sum(1 for x in open_ if lane_of(x) == ln)
        if lane:
            inlane = [x for x in open_ if lane_of(x) == lane]
            if len(inlane) < max(1, int(self.cap(lane) or 1)):
                return None
            open_ = inlane
        else:
            try:
                live = list(self.lanes_live()) if self.lanes_live else []
            except Exception:
                live = []
            universe = live or sorted({lane_of(x) for x in open_})
            if any(count(ln) < max(1, int(self.cap(ln) or 1)) for ln in universe):
                return None
        held = {r['session_id']: r for r in self.locks()}
        s = open_[0]
        r = held.get(s['id'])
        return {'session_id': s['id'], 'holder': r['holder'] if r else None, 'title': r['title'] if r else None,
                'machine': machine_of(s), 'since': r['since'] if r else s.get('created'), 'origin': str(s.get('origin') or '')[:120]}

    @staticmethod
    def when(t):
        try:
            import datetime, os
            from zoneinfo import ZoneInfo
            return datetime.datetime.fromtimestamp(float(t), ZoneInfo(os.environ.get('PROCURATOR_TZ') or 'America/New_York')).strftime('%-I:%M %p')
        except Exception:
            return '?'

    def who(self, b):
        if not b['holder']:
            return 'the owner\'s conversation (or a browser the owner opened)'
        if b['holder'].startswith('packet:'):
            return 'task packet %s' % b['holder'][7:]
        return 'background task %s%s' % (b['holder'], ' "%s"' % b['title'] if b['title'] else '')

    def before_open(self, work, lane=None):
        """Called by the broker before a browser opens. work: {holder, title} for a background session, None for the chat.
        lane: the machine it would open on (0.51.15); the other machines may still be free."""
        b = self.busy(lane=lane)
        if not b:
            return None
        if work and b['holder'] == work['holder']:
            return None              # its own browser: the broker's usual answer (reuse the request id, or close it first)
        what = 'RESOURCE BUSY: the %s browser (browser %s) is in use by %s since %s. Each machine runs one browser at a time%s.' % (
            b['machine'], b['session_id'], self.who(b), self.when(b['since']), '' if lane is None else '; another machine may be free (browser=mac, pc or cloud)')
        if work and work['holder'].startswith('T-') and lane:
            self.last_busy[task_of(work['holder']) or work['holder']] = lane
        if work and work['holder'].startswith('T-') and not b['holder']:
            # 0.52.6 (Nov 30, T-44): the owner's own browser is never given back by itself, so a task that parked on it waited for
            # ever. Reading needs no browser of the task's own: the reading tools take another browser's id. Nothing is closed.
            sid, where = b['session_id'], b['origin'] or 'its page'
            outlook = 'outlook' in where.lower()
            raise ValueError(what + ' That is the owner\'s own browser: it is not given back by itself, so do not wait for it and never close it. '
                             'Reading needs no browser of your own: read that one by its id%s (it shows %s). If the work needs clicks or typing '
                             'there, save what you have with work_note and finish with status needs_owner, saying in one line that the owner\'s '
                             '%s browser is in use. If you need a different website than the one it shows, use another machine when the request '
                             'allows it; when only this machine is signed in there, go on without it and say in your result, in one line, that the '
                             'owner\'s browser was in use (open since %s, showing %s) and what you could not check.' % (
                                 ' with outlook_mail id ' + sid + ' (search, list, open)' if outlook else
                                 ' with web_browser_snapshot or web_browser_extract id ' + sid, where, b['machine'], self.when(b['since']), where))
        if work and work['holder'].startswith('T-'):
            mword = {'Mac': 'mac', 'PC': 'pc', 'cloud': 'cloud'}.get(b['machine'], '')
            if lane:
                self.last_busy[task_of(work['holder']) or work['holder']] = lane
            raise ValueError(what + ' Save what you have with work_note, then call work_wait with resource "browser"%s and a one-line reason, ' % (
                (', machine "' + mword + '"') if (lane and mword) else '') +
                             'and reply DONE: this task continues by itself when the browser is free. Never close a browser another task holds.')
        if work:
            raise ValueError(what + ' Log it with mission_log, continue with units that need no browser, and try the browser again in the next work '
                             'session. Never close a browser another task holds.')
        if b['holder']:
            raise ValueError(what + ' Tell the owner in one line and ask whether to wait or to stop that task (/jobcancel %s). If the owner says to go '
                             'ahead now, close it with web_browser_close id %s: that task then waits for the browser and continues later.' % (
                                 task_of(b['holder']) if b['holder'].startswith('T-') else b['holder'], b['session_id']))
        return None                  # the owner's own browser: the broker's usual answer

    def before_close(self, work, session_id):
        if work and isinstance(session_id, str) and self.adopted(session_id):   # 0.58.2 (H1)
            raise ValueError('Browser %s is the owner\'s own browser, lent to this task in a new tab: never close it. Your tab is closed for you '
                             'when the task ends.' % session_id)
        r = self.holder_of(session_id) if isinstance(session_id, str) else None
        if work and r and r['holder'] != work['holder']:
            raise ValueError('Browser %s belongs to %s; you cannot close it. If you need the browser, call work_wait (resource "browser") and reply DONE.'
                             % (session_id, self.who({'holder': r['holder'], 'title': r['title']})))
        # 0.56.3 (T-73): a background task closes only browsers it opened. A browser nobody holds is the owner's (or one left
        # from earlier); a task leaves it alone.
        if work and r is None and isinstance(session_id, str):
            raise ValueError('Browser %s was not opened by this task, so the task cannot close it. Leave it open; the owner decides.' % session_id)
        return r

    def bind(self, work, session_id, title=None):
        if not (work and holder_ok(work.get('holder')) and isinstance(session_id, str)):
            return None
        with self.db() as db:
            db.execute('INSERT INTO locks(session_id,resource,holder,title,since) VALUES(?,?,?,?,?) ON CONFLICT(session_id) DO NOTHING',
                       (session_id, 'browser', work['holder'], str(title or work.get('title') or '')[:80], self.now()))
        return session_id

    @staticmethod
    def mine(holder, other):
        return other == holder or ('/' not in holder and task_of(other) == holder)

    def held(self, holder):
        """The open browsers a task holds (T-7 also covers its helpers T-7/p1..p9), or one helper (T-7/p2)."""
        if not holder_ok(holder):
            raise ValueError('bad holder')
        return [r['session_id'] for r in self.locks() if self.mine(holder, r['holder'])]

    def task_status(self, holder):
        """(status, finished seconds) of the task a holder belongs to; None for a packet or an unknown task."""
        tid = task_of(holder)
        if not tid or not ID_RE.match(tid):
            return None
        with self.db() as db:
            r = db.execute('SELECT status,finished FROM tasks WHERE id=?', (tid,)).fetchone()
        return (r['status'], r['finished']) if r else None

    # 0.58.2 (H1, Dec 16: T-128 waited 2 hours for a PC browser nobody used): a background task may borrow the owner's IDLE home
    # browser (the broker decides idle: no browser task, no card, nothing for 5 minutes). It works in a new tab; when it ends, its tab
    # is closed and the owner's tab is the working tab again, and the browser stays open.
    def adopt(self, work, session_id, owner_tab, task_tab):
        if not (work and holder_ok(work.get('holder')) and isinstance(session_id, str)):
            raise ValueError('bad holder')
        with self.db() as db:
            db.execute('INSERT INTO locks(session_id,resource,holder,title,since) VALUES(?,?,?,?,?) ON CONFLICT(session_id) DO NOTHING',
                       (session_id, 'browser', work['holder'], str(work.get('title') or '')[:80], self.now()))
            db.execute('INSERT OR REPLACE INTO adopted(session_id,holder,owner_tab,task_tab,since) VALUES(?,?,?,?,?)',
                       (session_id, work['holder'], str(owner_tab or ''), str(task_tab or ''), self.now()))

    # 0.59.10 (takeover.mjs): a background task took over work the chat was doing. The browsers that reply had opened become the
    # task's: open ones only, never one another task holds, never the owner's own browser lent to a task. The plugin names them
    # (ids the reply's own web_browser_open answered with); a browser the owner had open before is not among them.
    def handover(self, holder, title, session_ids):
        if not (holder_ok(holder) and str(holder).startswith('T-')):
            raise ValueError('bad holder')
        open_ = {x['id'] for x in self.open_sessions()}
        bound, skipped = [], []
        for sid in list(session_ids or [])[:4]:
            if not isinstance(sid, str) or sid not in open_ or self.holder_of(sid) or self.adopted(sid):
                skipped.append(sid if isinstance(sid, str) else '?')
                continue
            self.bind({'holder': holder, 'title': title}, sid, title)
            bound.append(sid)
        return {'bound': bound, 'skipped': skipped}

    def adopted(self, session_id):
        with self.db() as db:
            r = db.execute('SELECT * FROM adopted WHERE session_id=?', (session_id,)).fetchone()
        return dict(r) if r else None

    def unadopt(self, session_id):
        with self.db() as db:
            db.execute('DELETE FROM adopted WHERE session_id=?', (session_id,))

    def drop(self, session_id):
        with self.db() as db:
            db.execute('DELETE FROM locks WHERE session_id=?', (session_id,))

    def release(self, holder, keep=()):
        """End those locks, except on browsers in keep (a browser task the owner approved is still running there: the lock
        stays with that browser until it closes). Returns the open browsers that were held."""
        held = self.held(holder)
        with self.db() as db:
            for r in db.execute('SELECT session_id,holder FROM locks').fetchall():
                if self.mine(holder, r['holder']) and r['session_id'] not in keep:
                    db.execute('DELETE FROM locks WHERE session_id=?', (r['session_id'],))
        return held

    # ---------- broker actions ----------
    def call(self, action, args, privileged=False):
        a = args if isinstance(args, dict) else {}
        if action in ('work_put', 'work_load', 'work_remove', 'work_release', 'work_get', 'work_list', 'work_archive', 'work_pin', 'work_handover') and not privileged:
            raise ValueError('The work store is written by the plugin only.')
        if action == 'work_put':
            return self.put(a.get('task'))
        if action == 'work_load':
            return self.load()
        if action == 'work_get':
            return {'task': self.get(a.get('id'))}
        if action == 'work_list':
            lim = a.get('limit', 20)
            return {'tasks': self.summaries(lim if type(lim) is int and 1 <= lim <= 200 else 20)}
        if action == 'work_remove':
            if not (isinstance(a.get('id'), str) and ID_RE.match(a['id'])):
                raise ValueError('bad id')
            return self.remove(a['id'])
        if action in ('work_archive', 'work_pin'):
            if not (isinstance(a.get('id'), str) and ID_RE.match(a['id'])):
                raise ValueError('bad id')
            return self.archive(a['id']) if action == 'work_archive' else self.pin(a['id'], a.get('on') is not False)
        if action == 'work_release':
            return {'sessions': self.release(a.get('holder'))}
        if action == 'work_handover':
            return self.handover(a.get('holder'), str(a.get('title') or '')[:80], a.get('sessions'))
        if action == 'work_resource_free':
            m = str(a.get('machine') or '').lower()
            lane = {'mac': 'mac', 'pc': 'home', 'cloud': 'cloud'}.get(m)
            lane = self.known(lane) if lane == 'home' else lane          # 0.59.7: the PC by the name it is registered under
            # 0.58.2 (C1, Dec 16 T-132: two work sessions started only to find the PC browser busy): a wait that named no machine is
            # checked against the machine that answered RESOURCE BUSY to this task, not "any machine has room" (the cloud always had).
            if not lane and isinstance(a.get('task'), str) and a['task'] in self.last_busy:
                lane = self.last_busy[a['task']]
            b = self.busy(a.get('resource', 'browser'), lane=lane)
            return {'free': b is None, **({'by': b['holder'], 'machine': b['machine'], 'session_id': b['session_id'], 'lane': lane} if b else {})}
        if action == 'work_locks':
            b = self.busy()
            held = {r['session_id']: r for r in self.locks()}
            return {'browser': None if not b else {'holder': b['holder'], 'title': b['title'], 'machine': b['machine'],
                                                   'since': self.when(b['since']), 'session_id': b['session_id']},
                    # 0.51.15: every open browser, one per machine (and the cloud's)
                    'browsers': [{'session_id': x['id'], 'machine': machine_of(x), 'holder': (held.get(x['id']) or {}).get('holder'),
                                  'title': (held.get(x['id']) or {}).get('title')} for x in self.open_sessions()]}
        raise ValueError('Unknown work action.')


if __name__ == '__main__':
    # Test harness: python3 work.py serve DB reads one JSON request per line ({"id", "action", "args", "privileged"}) and
    # answers {"id", "ok", "result"|"error"}. Browser sessions for the lock can be set with the action "_sessions".
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == 'serve':
        fake = []
        store = WorkStore(sys.argv[2], sessions=lambda: fake)
        for line in sys.stdin:
            r = None
            try:
                r = json.loads(line)
                if r.get('action') == '_sessions':
                    fake[:] = r.get('args') or []
                    out = {'id': r.get('id'), 'ok': True, 'result': {'sessions': len(fake)}}
                elif r.get('action') in ('_before_open', '_bind', '_before_close'):
                    x = r.get('args') or {}
                    res = {'_before_open': lambda: store.before_open(x.get('work'), lane=x.get('lane')),
                           '_bind': lambda: store.bind(x.get('work'), x.get('session_id')),
                           '_before_close': lambda: store.before_close(x.get('work'), x.get('session_id')) and True}[r['action']]()
                    out = {'id': r.get('id'), 'ok': True, 'result': res}
                else:
                    out = {'id': r.get('id'), 'ok': True, 'result': store.call(r.get('action'), r.get('args'), bool(r.get('privileged', True)))}
            except ValueError as e:
                out = {'id': r.get('id') if isinstance(r, dict) else None, 'ok': False, 'error': str(e)}
            except Exception as e:
                out = {'id': r.get('id') if isinstance(r, dict) else None, 'ok': False, 'error': 'internal: ' + str(e)[:200]}
            sys.stdout.write(json.dumps(out) + '\n')
            sys.stdout.flush()
    else:
        print('usage: work.py serve DB')
