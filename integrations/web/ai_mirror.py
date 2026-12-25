"""Nightly mirror of the owner's ChatGPT and Claude conversations (0.51.1, Nov 23 2026) into the AI chat store (aichats.py).

Where: the PC only (machine "home"), in its own Chrome profile per service (chatgpt-mirror, claude-mirror), never the cloud
browser and never the Mac unless the owner says so (/sync machine mac). The worker (browser_worker.py 1.6.0) accepts the two
reader operations only in those profiles and nothing else there; the reads take what the site's own pages load for themselves.

When: between 1 and 4 AM Eastern, ChatGPT then Claude. A home browser already open on that machine (a task) means wait: tried
again every 10 minutes until 4 AM, then the night is skipped. With the machine offline the night is skipped and one line goes
to the owner in the morning; nothing moves to another machine.

How much: the first run covers 7 days (the exports cover the rest); after that, conversations updated since the last complete
run (one day of overlap). At most 40 conversations and 20 minutes per service per night, a fixed 4-second pause between chats.
Only new conversations and ones whose last update changed are opened. Forgotten conversations stay forgotten (aichats tombstones).

Stop rules: a sign-in page marks the service "sign-in needed" and tells the owner; a challenge, a rate-limit or "unusual activity"
notice, or a page the reader does not recognize (three chats in a row unreadable) pauses the service and tells him. Nothing is
retried until /sync resume SERVICE. No stealth settings, no fingerprint change, no extra requests.
"""
import datetime as dt
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager

try:
    from zoneinfo import ZoneInfo
    EASTERN = ZoneInfo('America/New_York')
except Exception:   # pragma: no cover
    EASTERN = dt.timezone(dt.timedelta(hours=-5))

SERVICES = ('chatgpt', 'claude')
NAMES = {'chatgpt': 'ChatGPT', 'claude': 'Claude'}
HOME = {'chatgpt': 'https://chatgpt.com/', 'claude': 'https://claude.ai/recents'}
PROFILE = {'chatgpt': 'chatgpt-mirror', 'claude': 'claude-mirror'}
MAX_CHATS = 40
MAX_SECONDS = 20 * 60
PAUSE_S = 4
FIRST_DAYS = 7
LIST_MAX = 100
WINDOW = (1, 4)            # Eastern hours [1, 4)
STOP = {'signin_needed', 'challenge', 'rate_limited', 'unrecognized'}
TRANSIENT = {'home_offline', 'unconfirmed', 'browser_closed', 'not_dispatched'}
UNREADABLE_IN_A_ROW = 3
WHY = {'challenge': 'a human-verification check', 'rate_limited': 'a rate-limit or "unusual activity" notice',
       'unrecognized': 'pages the reader does not recognize'}
CHAT_LINK = {'chatgpt': re.compile(r'^https://chatgpt\.com/(?:g/(g-p-[A-Za-z0-9-]+)[^/]*/)?c/([0-9a-zA-Z-]{8,100})'),
             'claude': re.compile(r'^https://claude\.ai/chat/([0-9a-fA-F-]{36})')}
PROJECT_LINK = {'chatgpt': re.compile(r'^https://chatgpt\.com/g/(g-p-[A-Za-z0-9]+)'),
                'claude': re.compile(r'^https://claude\.ai/project/([0-9a-fA-F-]{36})')}


class Mirror:
    def __init__(self, path, chats, lanes, telegram=None, busy=None, driver_result=None, now=time.time, sleep=time.sleep):
        self.path, self.chats, self.lanes = str(path), chats, lanes
        self.telegram = telegram or (lambda text: None)
        self.busy = busy or (lambda machine: False)
        self.driver_result = driver_result
        self.now, self.sleep = now, sleep
        self.lock = threading.RLock()
        self.running = None
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
                CREATE TABLE IF NOT EXISTS skips(service TEXT, kind TEXT, id TEXT, at REAL, PRIMARY KEY(service, kind, id));''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    # ------------------------------------------------------------------ settings
    def _get(self, k, default):
        with self.db() as db:
            r = db.execute('SELECT v FROM settings WHERE k=?', (k,)).fetchone()
        return json.loads(r['v']) if r else default

    def _put(self, k, v):
        with self.lock, self.db() as db:
            db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', (k, json.dumps(v)))

    def state(self, service):
        st = self._get('svc:' + service, {})
        return {'on': True, 'ready': False, 'paused': None, 'high_water': None, 'night': None, 'tried': None, 'why': None, **st}

    def _set(self, service, **kw):
        with self.lock:
            st = self.state(service)
            st.update(kw)
            self._put('svc:' + service, st)
            return st

    def machine(self):
        name = self._get('machine', 'home')
        known = getattr(self.lanes, 'known', None)          # 0.59.7: the PC by the name it is registered under
        return known(name) if known else name

    @staticmethod
    def service_of(word):
        s = str(word or '').strip().lower()
        s = {'gpt': 'chatgpt', 'openai': 'chatgpt'}.get(s, s)
        if s not in SERVICES:
            raise ValueError('Name a service: chatgpt or claude.')
        return s

    def say(self, text):
        try:
            self.telegram(text)
        except Exception:
            pass

    # ------------------------------------------------------------------ owner commands
    def call(self, action, a):
        a = a if isinstance(a, dict) else {}
        if action == 'sync_status':
            return self.status()
        if action == 'sync_set':
            s = self.service_of(a.get('service'))
            self._set(s, on=bool(a.get('on')))
            return {**self.status(), 'message': '%s mirror %s.' % (NAMES[s], 'on' if a.get('on') else 'off: nothing of it is opened until /sync %s on' % s)}
        if action == 'sync_signin':
            s = self.service_of(a.get('service'))
            m = self._online()
            out, state = self.lanes.submit(m['name'], 'signin', {'profile': PROFILE[s], 'url': HOME[s]}, timeout=45)
            if state != 'ok':
                raise ValueError('The %s did not answer; nothing was opened.' % self.lanes.noun(m))
            return {'message': 'A Chrome window for %s is open on the %s (profile %s). Sign in there yourself, then send /sync ready %s. '
                               'No password passes through PROCURATOR.' % (NAMES[s], self.lanes.noun(m), PROFILE[s], s)}
        if action == 'sync_ready':
            s = self.service_of(a.get('service'))
            m = self._online()
            out, state = self.lanes.submit(m['name'], 'profile', {'profile': PROFILE[s], 'ready': True}, timeout=30)
            if state != 'ok':
                raise ValueError('The %s did not answer; try again.' % self.lanes.noun(m))
            self._set(s, ready=True, paused=None, why=None)
            return {**self.status(), 'message': '%s is ready for the nightly mirror (1-4 AM Eastern). /sync now %s runs it once now.' % (NAMES[s], s)}
        if action == 'sync_resume':
            s = self.service_of(a.get('service'))
            self._set(s, paused=None, why=None)
            return {**self.status(), 'message': '%s mirror resumed; it runs tonight (or /sync now %s).' % (NAMES[s], s)}
        if action == 'sync_skip':
            return self.skip(a.get('link'))
        if action == 'sync_machine':
            w = str(a.get('machine') or '').strip().lower()
            name = {'pc': 'home', 'home': 'home', 'mac': 'mac'}.get(w)
            if not name:
                raise ValueError('Use /sync machine pc or /sync machine mac.')
            self._put('machine', name)
            return {**self.status(), 'message': 'The mirror now runs on the %s only.' % ('Mac' if name == 'mac' else 'PC')}
        if action == 'sync_now':
            services = [self.service_of(a['service'])] if a.get('service') else list(SERVICES)
            if self.running:
                raise ValueError('The mirror is already running (%s).' % NAMES.get(self.running, self.running))
            threading.Thread(target=self._now, args=(services,), daemon=True).start()
            return {'message': 'Mirroring %s now. I will say when it is done.' % ' and '.join(NAMES[s] for s in services)}
        raise ValueError('Unknown /sync action.')

    def _online(self):
        name = self.machine()
        m = self.lanes.machine(name)
        if not m or not m.get('online'):
            raise ValueError('The %s is offline. The mirror runs only there (/sync machine to change).' % ('Mac' if name == 'mac' else 'PC'))
        return m

    def _now(self, services):
        lines = []
        for s in services:
            r = self.attempt(s, manual=True)
            lines.append(self.result_line(s, r))
        self.say('Mirror (on request):\n' + '\n'.join(lines))

    def skip(self, link):
        link = str(link or '').strip()
        for s in SERVICES:
            m = CHAT_LINK[s].match(link)
            if m:
                cid = m.group(m.lastindex)
                with self.lock, self.db() as db:
                    db.execute('INSERT OR REPLACE INTO skips VALUES(?,?,?,?)', (s, 'chat', cid, self.now()))
                return {'message': 'That %s chat will never be opened by the mirror.' % NAMES[s]}
            m = PROJECT_LINK[s].match(link)
            if m:
                with self.lock, self.db() as db:
                    db.execute('INSERT OR REPLACE INTO skips VALUES(?,?,?,?)', (s, 'project', m.group(1), self.now()))
                return {'message': 'Chats in that %s project will never be opened by the mirror.' % NAMES[s]}
        raise ValueError('Send /sync skip with a chat or project link from chatgpt.com or claude.ai.')

    def skipped(self, service, conv):
        with self.db() as db:
            return bool(db.execute("SELECT 1 FROM skips WHERE service=? AND ((kind='chat' AND id=?) OR (kind='project' AND id=?))",
                                   (service, conv.get('id'), conv.get('project') or '\x00')).fetchone())

    def status(self):
        runs = self.chats.runs(20, source='mirror')
        st = self.chats.status().get('services', {})
        out = {}
        for s in SERVICES:
            x = self.state(s)
            last = next((r for r in runs if r['service'] == s), None)
            out[s] = {'on': x['on'], 'ready': x['ready'], 'paused': x['paused'], 'night': x['night'], 'why': x['why'],
                      'last_run': last, 'mirrored': (st.get(s) or {}).get('by_source', {}).get('mirror', 0)}
        name = self.machine()
        m = self.lanes.machine(name) if self.lanes else None
        return {'services': out, 'machine': 'mac' if name == 'mac' else 'pc', 'machine_online': bool(m and m.get('online')),
                'running': self.running, 'window': '1-4 AM Eastern', 'limits': {'chats': MAX_CHATS, 'minutes': MAX_SECONDS // 60}}

    # ------------------------------------------------------------------ nightly
    def tick(self):
        """Every ~10 minutes from the broker. At most one service runs per tick (ChatGPT first)."""
        et = dt.datetime.fromtimestamp(self.now(), EASTERN)
        day = et.date().isoformat()
        if WINDOW[0] <= et.hour < WINDOW[1]:
            for s in SERVICES:
                x = self.state(s)
                if x['night'] == day:
                    continue
                r = self.attempt(s)
                if r.get('retry'):
                    self._set(s, tried=day, why=r['why'])
                    return r                         # wait for the next tick before the next service
                self._set(s, night=day, why=r.get('why'))
                return r
            return None
        if WINDOW[1] <= et.hour < 12:
            missed = []
            for s in SERVICES:
                x = self.state(s)
                if x['tried'] == day and x['night'] != day:
                    self._set(s, night=day)
                    missed.append((s, x['why']))
            offline = [s for s, why in missed if why in ('machine_offline', 'machine_paused')]
            if offline:
                self.say("Last night's %s mirror was skipped: the %s was %s. Nothing was opened on another machine." % (
                    ' and '.join(NAMES[s] for s in offline), 'Mac' if self.machine() == 'mac' else 'PC',
                    'offline' if any(w == 'machine_offline' for s, w in missed) else 'paused (/homepause)'))
            return {'skipped': [s for s, _ in missed]} if missed else None
        return None

    def attempt(self, service, manual=False):
        x = self.state(service)
        if not x['on']:
            return {'ran': False, 'why': 'off'}
        if not x['ready']:
            return {'ran': False, 'why': 'not_signed_in'}
        if x['paused']:
            return {'ran': False, 'why': 'paused'}
        name = self.machine()
        m = self.lanes.machine(name)
        if not m or not m.get('online'):
            return {'ran': False, 'why': 'machine_offline', 'retry': not manual}
        if name in (getattr(self.lanes, 'paused', lambda: [])() or []) and not manual:
            return {'ran': False, 'why': 'machine_paused', 'retry': True}
        if self.busy(name):
            return {'ran': False, 'why': 'browser_busy', 'retry': not manual}
        with self.lock:
            if self.running:
                return {'ran': False, 'why': 'already_running', 'retry': not manual}
            self.running = service
        try:
            return self.run_service(service, name)
        finally:
            self.running = None

    def driver(self, machine, sid, profile, payload):
        out, state = self.lanes.submit(machine, 'driver', {'session_id': sid, 'profile': profile, 'input': payload}, timeout=70, grace=20)
        if state == 'withdrawn':
            return {'ok': False, 'kind': 'home_offline'}
        return self.driver_result(out, payload['operation'], 0, timed_out=state == 'lost')

    def run_service(self, service, machine):
        started, x = self.now(), self.state(service)
        counts = {'listed': 0, 'opened': 0, 'new': 0, 'updated': 0, 'unchanged': 0, 'skipped_health': 0, 'forgotten': 0, 'empty': 0,
                  'never_open': 0, 'unreadable': 0, 'left_for_tomorrow': 0}
        note, stop = '', None
        sid, profile = secrets.token_hex(8), PROFILE[service]
        try:
            self.lanes.start(machine, sid, profile, HOME[service])
        except Exception as e:
            self.chats.run_log('mirror', service, started, counts, 'browser did not start: %s' % str(e)[:120])
            return {'ran': False, 'why': 'browser_start_failed'}
        try:
            since = (x['high_water'] - 86400) if x['high_water'] else started - FIRST_DAYS * 86400
            lst = self.driver(machine, sid, profile, {'operation': 'mirror_list', 'service': service, 'since': since, 'max': LIST_MAX})
            if not lst.get('ok'):
                stop = lst.get('kind') or 'unconfirmed'
                return self.stopped(service, stop, counts, started)
            convs = [c for c in lst.get('conversations') or [] if isinstance(c, dict) and isinstance(c.get('id'), str)]
            counts['listed'] = len(convs)
            stored = self.chats.updated_of(service, [c['id'] for c in convs])
            todo = []
            for c in convs:
                if self.skipped(service, c):
                    counts['never_open'] += 1
                    continue
                if c['id'] not in stored or (c.get('updated') and c['updated'] > (stored[c['id']] or 0) + 1):
                    todo.append(c)
                else:
                    counts['unchanged'] += 1
            done_all, in_a_row, hw = True, 0, x['high_water'] or 0
            for i, c in enumerate(todo):
                if i >= MAX_CHATS or self.now() - started > MAX_SECONDS:
                    counts['left_for_tomorrow'] = len(todo) - i
                    note = 'limit reached (%d chats or %d minutes); the rest come next night' % (MAX_CHATS, MAX_SECONDS // 60)
                    done_all = False
                    break
                if not self.state(service)['on']:
                    note, done_all = 'switched off during the run', False
                    break
                if i:
                    self.sleep(PAUSE_S)
                r = self.driver(machine, sid, profile, {'operation': 'mirror_chat', 'service': service, 'id': c['id']})
                counts['opened'] += 1
                if not r.get('ok'):
                    k = r.get('kind')
                    if k in STOP:
                        stop = k
                        return self.stopped(service, k, counts, started)
                    if k in TRANSIENT:
                        note, done_all = 'the %s stopped answering (%s)' % ('Mac' if machine == 'mac' else 'PC', k), False
                        break
                    counts['unreadable'] += 1
                    in_a_row += 1
                    done_all = False
                    if in_a_row >= UNREADABLE_IN_A_ROW:
                        stop = 'unrecognized'
                        return self.stopped(service, stop, counts, started)
                    continue
                in_a_row = 0
                updated = r.get('updated') or c.get('updated') or self.now()
                res = self.chats.upsert(service, c['id'], r.get('turns') or [], title=r.get('title') or c.get('title') or '',
                                        created=r.get('created') or c.get('created'), updated=updated, project=c.get('project') or '',
                                        url=r.get('url') or '', source='mirror')
                counts[res] = counts.get(res, 0) + 1
            if done_all and lst.get('complete', True):
                listed = [c.get('updated') for c in convs if c.get('updated')]
                hw = max([hw] + listed)
                self._set(service, high_water=hw or None)
            return {'ran': True, 'counts': counts, 'note': note}
        finally:
            try:
                self.lanes.close('home:%s:%s' % (machine, sid))
            except Exception:
                pass
            if not stop:
                self.chats.run_log('mirror', service, started, counts, note)

    def stopped(self, service, kind, counts, started):
        if kind == 'signin_needed':
            self._set(service, ready=False, why='signin_needed')
            self.say('%s mirror: the PC is signed out of %s. Sign in again: /sync signin %s, then /sync ready %s.' % (
                NAMES[service], NAMES[service], service, service))
            note = 'stopped: signed out'
        elif kind in STOP:
            self._set(service, paused=kind, why=kind)
            self.say('%s mirror paused: the site showed %s. Nothing more of %s will be opened until you send /sync resume %s.' % (
                NAMES[service], WHY.get(kind, kind), NAMES[service], service))
            note = 'stopped: %s' % kind
        elif kind == 'unsupported_on_home_browser':
            self.say('%s mirror did not run: the %s still has a browser worker older than 1.6.0. Run the installer there once '
                     '(inside Ubuntu on the PC), then /sync now %s.' % (NAMES[service], 'Mac' if self.machine() == 'mac' else 'PC', service))
            note = 'worker older than 1.6.0'
        else:
            note = 'not finished: %s' % kind
        self.chats.run_log('mirror', service, started, counts, note)
        return {'ran': True, 'stopped': kind, 'counts': counts, 'note': note}

    @staticmethod
    def result_line(service, r):
        r = r or {}
        if not r.get('ran'):
            return '%s: not run (%s)' % (NAMES[service], {'off': 'switched off', 'not_signed_in': 'sign in first: /sync signin %s' % service,
                                                             'paused': 'paused: /sync resume %s' % service, 'machine_offline': 'the PC is offline',
                                                             'browser_busy': 'a task is using the browser there; try again later',
                                                             'already_running': 'already running'}.get(r.get('why'), r.get('why')))
        c = r.get('counts') or {}
        return '%s: %d new, %d updated, %d unchanged%s%s' % (NAMES[service], c.get('new', 0), c.get('updated', 0), c.get('unchanged', 0),
                                                              (', %d health chats not kept' % c['skipped_health']) if c.get('skipped_health') else '',
                                                              ('; ' + r['note']) if r.get('note') else '')
