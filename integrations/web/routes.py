"""Route planner (web 0.48.0, work engine build plan Phase 2). Deterministic: no model call.

Which machine opens a browser for a website, and why. lanes.Lanes.choose asks this module after the hard rules and the
owner's own choices; the order is

  1. hard rules (practice and project browsers in the cloud; health portals at home only; the owner's read-only and
     never-list policies are checked before a browser is chosen),
  2. the owner's choice for this task (browser=mac|pc|cloud passed with the owner's words, or a one-task route set with
     /routeonce SITE mac|pc|cloud, used once and then forgotten),
  3. the owner's standing pin (/weblane SITE home:mac, home:pc, home or cloud),
  4. what has worked: a learned score per website and machine,
  5. where the saved login is signed in (no history yet),
  6. the machine order (/homeorder),
  7. the cloud browser last (owner machines first, also for websites nobody listed).

Learned score. Every opened browser and every finished browser task counts for the machine it ran on: success adds 1,
failure (the machine did not answer, the browser did not start, a task stopped as stuck) subtracts 1. A record's weight
halves every HALF_LIFE_DAYS. The usual machine for a website is the one with the best score; it only moves to another
machine when that one leads by MARGIN, so one good or bad day does not flip it. A one-task route counts as history like
any other run. The first time this runs it is seeded from the browser sessions and tasks already on record.

Fallback when the usual machine is offline: another home machine, but for a saved login only where it is signed in AND has
worked before (a login is never opened on a machine with no history for it without the owner saying so); a website
without a login goes to any online home machine, then the cloud browser. Nothing here ever works around a hard rule.
"""
import json
import math
import time
import urllib.parse

HALF_LIFE_DAYS = 14.0
MARGIN = 1.0
RECENT_DAYS = 60
ONCE_TTL_S = 2 * 3600
KEEP_DAYS = 400
CLOUD = 'cloud'


def domain_of(origin):
    host = urllib.parse.urlsplit(origin if '://' in (origin or '') else 'https://' + (origin or '')).hostname or ''
    return host[4:] if host.startswith('www.') else host


class Routes:
    def __init__(self, broker, now=time.time):
        self.b, self.now = broker, now
        with broker.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS route_history(id INTEGER PRIMARY KEY AUTOINCREMENT,ts REAL,domain TEXT,
                machine TEXT,kind TEXT,outcome INTEGER,source TEXT,ref TEXT,UNIQUE(source,ref))''')
            db.execute('CREATE INDEX IF NOT EXISTS route_history_domain ON route_history(domain,ts)')
        self._seeded = False

    # ---------- settings kept in owner_settings ----------
    def _get(self, key, default):
        with self.b.db() as db:
            r = db.execute('SELECT value FROM owner_settings WHERE key=?', (key,)).fetchone()
        try:
            v = json.loads(r['value']) if r else default
        except ValueError:
            v = default
        return v if isinstance(v, type(default)) else default

    def _put(self, key, value):
        with self.b.db() as db:
            db.execute('INSERT OR REPLACE INTO owner_settings VALUES(?,?)', (key, json.dumps(value)))

    # ---------- history ----------
    def record(self, domain, machine, outcome, kind='read', source='live', ref=None, ts=None):
        """machine: a home machine name (mac, home) or 'cloud'. outcome: +1 worked, -1 failed. ref makes a record unique per source."""
        domain = (domain or '').lower()
        if not domain or outcome not in (1, -1) or not machine:
            return False
        with self.b.db() as db:
            cur = db.execute('INSERT OR IGNORE INTO route_history(ts,domain,machine,kind,outcome,source,ref) VALUES(?,?,?,?,?,?,?)',
                             (ts or self.now(), domain, str(machine), kind, outcome, source, ref))
            db.execute('DELETE FROM route_history WHERE ts<?', (self.now() - KEEP_DAYS * 86400,))
        return cur.rowcount == 1

    def record_session(self, session, outcome, kind='read', ref=None):
        """A browser session worked (+1) or failed (-1) on its machine. Practice and project browsers do not count."""
        if not session or session.get('practice') or session.get('project_source'):
            return False
        pid = str(session.get('provider_id') or '')
        machine = pid.split(':')[1] if pid.startswith('home:') and pid.count(':') >= 2 else CLOUD if pid else None
        return self.record(domain_of(session.get('origin') or session.get('url')), machine, outcome, kind, 'live', ref)

    def seed(self):
        """Once: the sessions and browser tasks already on record. Opened browsers count as worked, failed starts as failed;
        finished tasks as worked, tasks stopped as stuck (needs attention) as failed."""
        if self._seeded or self._get('route_seeded', 0):
            self._seeded = True
            return 0
        n = 0
        with self.b.db() as db:
            sessions = [dict(r) for r in db.execute('SELECT * FROM sessions')]
            try:
                projects = {r['session_id'] for r in db.execute('SELECT session_id FROM project_sessions')}
            except Exception:
                projects = set()
            try:
                tasks = [dict(r) for r in db.execute("SELECT id,spec,status FROM web_tasks WHERE status IN ('complete','needs_attention')")]
            except Exception:
                tasks = []
        by_id = {s['id']: s for s in sessions}
        for s in sessions:
            if s.get('practice') or s['id'] in projects or not s.get('provider_id') and s.get('status') not in ('failed',):
                continue
            outcome = -1 if s.get('status') in ('failed',) else 1 if s.get('status') in ('open', 'closed') else 0
            if outcome and self._session_record(s, outcome, 'read', 'seed', 's:' + s['id'], s.get('created')):
                n += 1
        for t in tasks:
            try:
                spec = json.loads(t['spec'] or '{}')
            except ValueError:
                continue
            s = by_id.get(spec.get('session_id'))
            if not s or s.get('practice') or s['id'] in projects:
                continue
            kind = 'read' if spec.get('mode') == 'research' else 'act'
            if self._session_record(s, 1 if t['status'] == 'complete' else -1, kind, 'seed', 't:' + t['id'], s.get('created')):
                n += 1
        self._put('route_seeded', int(self.now()))
        self._seeded = True
        return n

    def _session_record(self, s, outcome, kind, source, ref, ts):
        pid = str(s.get('provider_id') or '')
        machine = pid.split(':')[1] if pid.startswith('home:') and pid.count(':') >= 2 else CLOUD if pid else None
        if machine is None and s.get('status') == 'failed':
            return False     # failed before it had a machine: nothing to learn
        return self.record(domain_of(s.get('origin') or s.get('url')), machine, outcome, kind, source, ref, ts)

    def scores(self, domain, kind=None):
        """{machine: {'score', 'worked', 'failed'}} over the last RECENT_DAYS for score and counts (older records weigh ~0)."""
        self.seed()
        now = self.now()
        out = {}
        with self.b.db() as db:
            q = 'SELECT machine,kind,outcome,ts FROM route_history WHERE domain=? AND ts>=?'
            rows = db.execute(q, ((domain or '').lower(), now - RECENT_DAYS * 86400)).fetchall()
        if kind and any(r['kind'] == kind for r in rows):
            rows = [r for r in rows if r['kind'] == kind]
        for r in rows:
            d = out.setdefault(r['machine'], {'score': 0.0, 'worked': 0, 'failed': 0})
            d['score'] += r['outcome'] * math.pow(0.5, max(0.0, now - r['ts']) / 86400 / HALF_LIFE_DAYS)
            d['worked' if r['outcome'] > 0 else 'failed'] += 1
        for d in out.values():
            d['score'] = round(d['score'], 3)
        return out

    def worked_on(self, domain, machine):
        return self.scores(domain).get(machine, {}).get('worked', 0) > 0

    def usual(self, domain, kind=None):
        """The usual machine for a website: the saved default while no other leads by MARGIN, else the leader. None without history."""
        sc = {m: v for m, v in self.scores(domain, kind).items() if m != CLOUD}
        if not sc:
            return None
        top = max(sc, key=lambda m: (sc[m]['score'], sc[m]['worked']))
        if sc[top]['score'] <= 0:
            return None
        defaults = self._get('route_default', {})
        cur = defaults.get(domain)
        if cur in sc and sc[top]['score'] - sc[cur]['score'] < MARGIN:
            return cur
        if cur != top:
            defaults[domain] = top
            while len(defaults) > 200:
                defaults.pop(next(iter(defaults)))
            self._put('route_default', defaults)
        return top

    def explain(self, domain, machine, label, kind=None):
        sc = self.scores(domain, kind)
        mine = sc.get(machine, {'worked': 0, 'failed': 0})
        others = ['%s %d/%d' % (label(m), v['worked'], v['worked'] + v['failed']) for m, v in sorted(sc.items()) if m != machine]
        return 'history favors the %s for %s (%d of %d recent runs worked there%s)' % (
            label(machine), domain, mine['worked'], mine['worked'] + mine['failed'], '; ' + ', '.join(others) if others else '')

    # ---------- the owner's one-task route ----------
    def set_once(self, domain, where):
        where = str(where or '').lower().strip()
        if where not in ('mac', 'pc', 'home', 'cloud'):
            raise ValueError('Use /routeonce SITE mac, pc or cloud.')
        once = {k: v for k, v in self._get('route_once', {}).items() if self.now() - v.get('at', 0) < ONCE_TTL_S}
        once[domain] = {'browser': where, 'at': int(self.now())}
        self._put('route_once', once)
        return once[domain]

    def peek_once(self, domain):
        v = self._get('route_once', {}).get((domain or '').lower())
        return v if v and self.now() - v.get('at', 0) < ONCE_TTL_S else None

    def take_once(self, domain):
        once = self._get('route_once', {})
        v = once.pop((domain or '').lower(), None)
        self._put('route_once', once)
        return v if v and self.now() - v.get('at', 0) < ONCE_TTL_S else None

    def describe(self, domain, label):
        """For /weblane SITE: the usual machine and each machine's recent record."""
        sc = self.scores(domain)
        if not sc:
            return 'No history yet for %s: it opens where it is signed in, else in your machine order.' % domain
        usual = self.usual(domain)
        parts = ['%s %d worked, %d failed (score %.1f)' % (label(m), v['worked'], v['failed'], v['score']) for m, v in sorted(sc.items())]
        once = self.peek_once(domain)
        return ('Usual machine: %s. ' % label(usual) if usual else 'No usual machine yet. ') + 'Last %d days: ' % RECENT_DAYS + '; '.join(parts) + '.' + (
            ' Next browser only: %s (/routeonce).' % once['browser'] if once else '')
