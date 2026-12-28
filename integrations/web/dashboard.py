"""PROCURATOR dashboard (Nov 6 2026): one private page for what the assistant is doing, what it costs, the
task packets it runs, builds, machines, activity and settings.

Served on 127.0.0.1:3343 only; nginx forwards https://assistant.example.com/assistant/dashboard/… to it.
Login: /panel in Telegram sends a single-use link (45 minutes); opening it sets a signed, HttpOnly,
Secure, SameSite=Strict cookie that lasts 30 days on up to 3 devices. There is no password.

The dashboard is a window and a control panel onto the brokers' own stores. It can upload, validate,
activate, pause, resume and close packets, change their cadence, hours, budget and model, answer a
packet question, switch quiet mode and the daily budget, and revoke its own devices. It can NEVER
approve a call, email, trash, calendar change, purchase, build, browser task or final submit: those
stay native-owner Telegram commands, and the page only shows the line to tap. No credential of any
kind is ever rendered or returned by the API. Paths and bodies are never logged.
"""
import csv
import datetime as dt
import glob
import hashlib
import hmac
import html
import http.server
import io
import json
import os
import re
import secrets
import socketserver
import sqlite3
import threading
import time
import urllib.parse
from contextlib import contextmanager
from pathlib import Path

import addons as ADD
import brand as B   # 0.56.2: the landing page's brand on the box's pages
import dashboard_assets as A
import dashboard_passkeys as DP
import i18n
import page_i18n   # 0.58.8: the pages in the owner's language
import dashboard_vault as DV
import dashboard_agents as DAG   # 0.49.0: Agents page
import dashboard_memory as DMEM   # 0.50.0: Memory page
import dashboard_searches as DSRCH   # 0.50.2: Searches (Google Search cards)
import dashboard_routines as DRT   # 0.57.0: Routines (learned approvals)
import dashboard_handover as DCW   # 0.57.2: Handover and the research trail and ledger
import dashboard_setup as DSU   # 0.57.4: the Install Manager's setup guide
import dashboard_phone as DPH   # 0.57.4: Phone page (Twilio, number, voicemail forwarding)
import dashboard_icloud as DIC   # the iCloud card (Accounts)
import dashboard_google as DGO  # 0.59.1: the Google card (Settings › Connections)
import dashboard_slack as DSL   # the Slack card, after Google's
import dashboard_conversations as DCV   # v0.4.0 MA-05: talk to PROCURATOR-X and the runs
import dashboard_keys as DK     # 0.57.5: Settings › API keys and owner facts (no terminal)
import dashboard_export as DEX   # 0.56.1: task-log export (CSV and Excel) on Activity
import model_catalog
import packets

try:
    from zoneinfo import ZoneInfo
    EASTERN = ZoneInfo('America/New_York')
except Exception:  # pragma: no cover
    EASTERN = dt.timezone(dt.timedelta(hours=-5))

PUBLIC = __import__('owner_config').public_base()
ORIGIN = PUBLIC
ROOT = '/assistant/dashboard'
LOGIN_MINUTES = 45
SESSION_DAYS = 30
MAX_DEVICES = 3
ACTIVITY_PAGE = 100   # 0.56.1 (D1): Activity entries per page (the store's most per answer)
MAX_BODY = 2_600_000
ONLINE_MS = 3 * 60000
COOKIE = '__Host-procurator'          # 0.44.0: host-only, Path=/, Secure (Plan 2 serves untrusted pages on other origins)
OLD_COOKIE = 'procurator_session'    # read once so devices stay signed in; replaced on the next sign-in
NEXT_OK = re.compile(r'^(/compose/[a-f0-9]{16}|/accounts|/setup|/conversations|/conversations/[0-9a-f]{16}|/conversations/x|/conversations/run/[a-f0-9]{16}' + ADD.next_paths() + r')$')      # 0.24.0: /compose lands on the session; 0.30.0: setup lands on Accounts
MENU_GROUPS = [('Work', ('', 'live', 'packets', 'compose', 'agents', 'handover')), ('Records', ('memory', 'searches', 'library', 'health', 'usage', 'activity')),
               ('System', ('machines', 'accounts', 'vault', 'routines', 'setup', 'settings'))]
TABS = [('', 'Overview'), ('live', 'Live'), ('packets', 'Packets'), ('compose', 'Compose'), ('agents', 'Agents'), ('handover', 'Handover'), ('memory', 'Memory'), ('searches', 'Searches'), ('library', 'Library'), ('health', 'Health'), ('usage', 'Usage'), ('machines', 'Machines'), ('activity', 'Activity'), ('accounts', 'Accounts'), ('vault', 'Vault'), ('routines', 'Routines'), ('setup', 'Setup'), ('settings', 'Settings')]
MENU_GROUPS, TABS = ADD.with_tabs(MENU_GROUPS, TABS)   # 0.46.1: add-on sections (Builds on PROCURATOR-X), placed by their manifest
if ADD.conversation_roles_offered():   # v0.4.0 MA-05: Conversations, when an add-on brings one (PROCURATOR-X and its runs)
    TABS = TABS[:TABS.index(('agents', 'Agents')) + 1] + [('conversations', 'Conversations')] + TABS[TABS.index(('agents', 'Agents')) + 1:]
    MENU_GROUPS = [(g, tuple(x for s in slugs for x in ((s, 'conversations') if s == 'agents' else (s,)))) for g, slugs in MENU_GROUPS]
MODEL_LABELS = {**model_catalog.LEGACY_LABELS, **{p['ref']: p['label'] for p in model_catalog.PRESETS.values()}}   # 0.42.0: from model-catalog.json
esc = A.esc
# 0.56.0: where model usage came from (web-plugin/usage.mjs source()), in display order.
SOURCE_NAMES = {'chat': 'Your chat', 'tasks': 'Background tasks', 'browser': 'Browser tasks', 'missions': 'Packet work', 'phone': 'Phone calls',
                'tests': 'Tests and pilots', 'composer': 'Packet Composer', 'other': 'Other'}
ESTIMATE_NOTE = ('* includes an estimate from list prices for replies whose cost the gateway does not report (GPT-6.1 Terra and GPT-6.2 Sol '
                 'send none). The provider consoles are the bill; page checks and screens, voice calls and the vault\'s sign-in agent are '
                 'not counted here.')


def usd(b, key='spend'):
    """A cost cell: reported cost plus estimate, starred when part of it is an estimate."""
    b = b or {}
    return A.fmt_usd(b.get(key, b.get('cost'))) + ('*' if (b.get('est') or 0) > 0.00005 else '')


def day_key(t):
    return dt.datetime.fromtimestamp(t, EASTERN).strftime('%Y-%m-%d')


def when(t):
    if not t:
        return ''
    if t > 1e11:
        t = t / 1000.0
    return dt.datetime.fromtimestamp(t, EASTERN).strftime('%a %b %d, %I:%M %p').replace(' 0', ' ')


def ago(ms_or_s, now):
    t = ms_or_s / 1000.0 if ms_or_s > 1e11 else ms_or_s
    d = max(0, now - t)
    if d < 90:
        return 'just now'
    if d < 3600:
        return '%d min ago' % round(d / 60)
    if d < 172800:
        return '%d h ago' % round(d / 3600)
    return '%d days ago' % round(d / 86400)


class Sessions:
    """Login tokens, signed session cookies and the dashboard's own settings (quiet mode, daily budget)."""

    def __init__(self, path, now=time.time):
        self.path, self.now, self.lock = str(path), now, threading.RLock()
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS login_tokens(hash TEXT PRIMARY KEY,expires REAL,used REAL);
            CREATE TABLE IF NOT EXISTS sessions(id_hash TEXT PRIMARY KEY,device_label TEXT,created REAL,last_seen REAL,revoked REAL);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS validations(hash TEXT PRIMARY KEY,expires REAL);''')
            cols = [r['name'] for r in db.execute('PRAGMA table_info(sessions)')]
            if 'method' not in cols:
                # 0.28.0 (B9): how the session was issued (telegram_link, telegram_miniapp, reserved device_token) and its own lifetime.
                db.execute("ALTER TABLE sessions ADD COLUMN method TEXT DEFAULT 'telegram_link'")
                db.execute('ALTER TABLE sessions ADD COLUMN ttl REAL')
        self.key_path = Path(self.path).with_name('dashboard.key')
        if not self.key_path.exists():
            self.key_path.write_bytes(secrets.token_bytes(32))
            os.chmod(self.key_path, 0o600)
        self.key = self.key_path.read_bytes()

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def h(value):
        return hashlib.sha256(value.encode()).hexdigest()

    def sign(self, value, purpose='session'):
        return hmac.new(self.key, (purpose + ':' + value).encode(), hashlib.sha256).hexdigest()[:40]

    # ---- login links ----
    def login_link(self, next_path=None):
        token = secrets.token_urlsafe(32)
        with self.lock, self.db() as db:
            db.execute('DELETE FROM login_tokens WHERE expires<?', (self.now() - 86400,))
            db.execute('INSERT INTO login_tokens VALUES(?,?,NULL)', (self.h(token), self.now() + LOGIN_MINUTES * 60))
        return PUBLIC + ROOT + '/login/' + token + (('?next=' + next_path) if next_path and NEXT_OK.match(next_path) else '')

    def login_valid(self, token):
        """0.32.4: check a sign-in link without spending it (GET shows a button; only the POST signs in)."""
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{40,64}', token):
            return False
        with self.lock, self.db() as db:
            row = db.execute('SELECT * FROM login_tokens WHERE hash=?', (self.h(token),)).fetchone()
            return bool(row and not row['used'] and row['expires'] >= self.now())

    def login(self, token, device_label):
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{40,64}', token):
            raise ValueError('This sign-in link is not valid.')
        with self.lock, self.db() as db:
            row = db.execute('SELECT * FROM login_tokens WHERE hash=?', (self.h(token),)).fetchone()
            if not row or row['used'] or row['expires'] < self.now():
                raise ValueError('This sign-in link expired or was already used. Send /panel in Telegram for a fresh one.')
            db.execute('UPDATE login_tokens SET used=? WHERE hash=?', (self.now(), row['hash']))
            sid = secrets.token_urlsafe(32)
            now = self.now()
            active = db.execute('SELECT id_hash FROM sessions WHERE revoked IS NULL AND created>? ORDER BY last_seen', (now - SESSION_DAYS * 86400,)).fetchall()
            for old in active[:max(0, len(active) - (MAX_DEVICES - 1))]:
                db.execute('UPDATE sessions SET revoked=? WHERE id_hash=?', (now, old['id_hash']))
            db.execute('INSERT INTO sessions(id_hash,device_label,created,last_seen,revoked,method,ttl) VALUES(?,?,?,?,NULL,?,NULL)',
                       (self.h(sid), str(device_label or 'device')[:80], now, now, 'telegram_link'))
        return sid + '.' + self.sign(sid)

    def issue(self, method, device_label, ttl, cred_id=None):
        """0.28.0: a session from another sign-in method (telegram_miniapp: 12 hours). 0.44.0: passkey (7 days, bound to the
        credential that signed in) and recovery (15 minutes, may only add a passkey). Same device cap as link sign-ins."""
        if method not in ('telegram_miniapp', 'passkey', 'recovery'):
            raise ValueError('Unknown sign-in method.')
        sid, now = secrets.token_urlsafe(32), self.now()
        with self.lock, self.db() as db:
            active = db.execute('SELECT id_hash FROM sessions WHERE revoked IS NULL AND created>? ORDER BY last_seen', (now - SESSION_DAYS * 86400,)).fetchall()
            for old in active[:max(0, len(active) - (MAX_DEVICES - 1))]:
                db.execute('UPDATE sessions SET revoked=? WHERE id_hash=?', (now, old['id_hash']))
            db.execute('INSERT INTO sessions(id_hash,device_label,created,last_seen,revoked,method,ttl) VALUES(?,?,?,?,NULL,?,?)',
                       (self.h(sid), str(device_label)[:80], now, now, method, ttl))
            if cred_id:
                db.execute('UPDATE sessions SET cred_id=? WHERE id_hash=?', (str(cred_id)[:300], self.h(sid)))
        return sid + '.' + self.sign(sid)

    def info(self, sid):
        """0.44.0: how a live session signed in: {'method', 'cred_id'}."""
        if not sid:
            return None
        with self.db() as db:
            cols = [r['name'] for r in db.execute('PRAGMA table_info(sessions)')]
            row = db.execute('SELECT * FROM sessions WHERE id_hash=? AND revoked IS NULL', (self.h(sid),)).fetchone()
        if not row:
            return None
        return {'method': row['method'] or 'telegram_link', 'cred_id': row['cred_id'] if 'cred_id' in cols else None}

    def session(self, cookie):
        """Session id for a valid cookie value, else None. Touches last_seen about once a minute."""
        if not isinstance(cookie, str) or '.' not in cookie:
            return None
        sid, sig = cookie.split('.', 1)
        if not re.fullmatch(r'[A-Za-z0-9_-]{40,64}', sid) or not hmac.compare_digest(sig, self.sign(sid)):
            return None
        with self.lock, self.db() as db:
            row = db.execute('SELECT * FROM sessions WHERE id_hash=?', (self.h(sid),)).fetchone()
            if not row or row['revoked'] or row['created'] < self.now() - SESSION_DAYS * 86400:
                return None
            if row['ttl'] and row['created'] < self.now() - row['ttl']:
                return None
            if self.now() - (row['last_seen'] or 0) > 60:
                db.execute('UPDATE sessions SET last_seen=? WHERE id_hash=?', (self.now(), row['id_hash']))
        return sid

    def csrf(self, sid):
        return self.sign(sid, 'csrf')

    def devices(self, current_sid=None):
        cur = self.h(current_sid) if current_sid else None
        with self.db() as db:
            rows = db.execute('SELECT * FROM sessions WHERE revoked IS NULL AND created>? ORDER BY created DESC', (self.now() - SESSION_DAYS * 86400,)).fetchall()
        return [{'id': r['id_hash'][:12], 'device': r['device_label'], 'signed_in': when(r['created']), 'last_seen': when(r['last_seen']), 'this_device': r['id_hash'] == cur,
                 'method': r['method'] or 'telegram_link'} for r in rows]

    def revoke(self, short_id):
        with self.lock, self.db() as db:
            n = db.execute('UPDATE sessions SET revoked=? WHERE revoked IS NULL AND substr(id_hash,1,12)=?', (self.now(), str(short_id)[:12])).rowcount
        return n

    def logout_all(self):
        with self.lock, self.db() as db:
            return db.execute('UPDATE sessions SET revoked=? WHERE revoked IS NULL', (self.now(),)).rowcount

    # ---- settings ----
    def get(self, key, default=None):
        with self.db() as db:
            r = db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(r['value']) if r else default

    def set(self, key, value):
        with self.lock, self.db() as db:
            db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', (key, json.dumps(value)))

    # ---- validation tokens (a save needs a prior validation of the same files) ----
    def validated(self, files):
        digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
        with self.lock, self.db() as db:
            db.execute('DELETE FROM validations WHERE expires<?', (self.now(),))
            db.execute('INSERT OR REPLACE INTO validations VALUES(?,?)', (digest, self.now() + 900))
        return digest

    def check_validated(self, files, token):
        digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
        if token != digest:
            return False
        with self.db() as db:
            r = db.execute('SELECT expires FROM validations WHERE hash=?', (digest,)).fetchone()
        return bool(r and r['expires'] >= self.now())


class Dashboard(*ADD.dashboard_mixins(), DGO.GoogleViews, DSL.SlackViews, DIC.ICloudViews, DP.PasskeyViews, DV.VaultViews, DAG.AgentViews, DCV.ConversationViews, DMEM.MemoryViews, DSRCH.SearchViews, DRT.RoutineViews, DEX.ExportViews, DCW.HandoverViews, DSU.SetupViews, DPH.PhoneViews, DK.KeysViews):   # 0.46.1: add-on views first, from their manifests
    def __init__(self, broker, state_dir, db_path, vitals=None, now=time.time):
        self.broker, self.state, self.now = broker, Path(state_dir), now
        self.sessions = Sessions(db_path, now)
        self.vitals = vitals
        self.passkeys_init()   # 0.44.0 passkeys; core since 0.46.1 (dashboard_passkeys.py)
        self.vault_init(Path(db_path).parent)   # 0.45.0: the sign-in vault (sealed logins for the home machines)
        self.keys_init(Path(db_path).parent)    # 0.57.5: Settings › API keys (/var/lib/procurator-web), owner facts
        for name in ADD.dashboard_hooks('init'):   # 0.46.1: add-ons (PROCURATOR-X: the owner build-action channel)
            getattr(self, name)()
        self.alerts = {}
        # 0.29.0: Accounts (Apple / Google by email + app password). The store lives beside the dashboard db; secrets beside the broker's.
        try:
            from accounts import Accounts
            secrets_dir = Path(os.environ.get('PROCURATOR_SECRETS', str(Path(getattr(broker, 'path', db_path)).parent / 'secrets')))
            self.accounts = Accounts(Path(db_path).with_name('accounts.sqlite3'), secrets_dir, now=now)
        except Exception:
            self.accounts = None
        # 0.30.0: first-run browser setup (setup_wizard.py). The one-time link lives beside the dashboard db; privileged steps go
        # to the root setup applier through a request file (this broker is sandboxed and never writes .env itself).
        try:
            import setup_core
            import setup_wizard
            tz = setup_core.read_env(setup_core.INSTALL_DIR / '.env').get('OPENCLAW_TZ', '')
            # 0.57.0: the setup page's last step makes the first passkey link (setup_wizard.py, step 4)
            self.setup = setup_wizard.Wizard(setup_wizard.SetupLinks(Path(db_path).parent), setup_core.Box(), login_link=self.sessions.login_link,
                                             timezone=tz, passkeys=lambda: getattr(self, 'passkeys', None), public=PUBLIC,
                                             set_language=lambda code: self.broker.set_language(code))   # 0.58.7
        except Exception:
            self.setup = None

    # ---------- read-only data ----------
    def read_json(self, path, default):
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return default

    def openai_words(self, st):
        """0.56.1 (D9): Setup's OpenAI half, from every place a key or sign-in can live, and from the model in use."""
        where = st.get('openai_access') or ('env' if st.get('openai_key') else None)
        if where:
            return ', and OpenAI access (%s).' % {'env': 'a key in .env', 'broker': 'a key set with set-web-key.sh', 'gateway': 'a sign-in held by the gateway'}.get(where, where)
        if str(self.model_info().get('primary') or '').startswith(('openai/', 'openai-codex/')):
            return '. The chat runs on a GPT model, so the gateway has OpenAI access; this page cannot see where it is kept.'
        return '. No OpenAI key (needed only for GPT models).'

    def model_info(self):
        c = self.read_json(self.state / 'openclaw.json', {})
        agents = c.get('agents') or {}
        m = ((agents.get('entries') or {}).get('main') or {}).get('model') or (agents.get('defaults') or {}).get('model')
        primary = m if isinstance(m, str) else (m or {}).get('primary') if isinstance(m, dict) else None
        fallbacks = (m or {}).get('fallbacks') if isinstance(m, dict) else None
        return {'primary': primary, 'label': MODEL_LABELS.get(primary or '', primary or 'unknown'), 'fallbacks': [MODEL_LABELS.get(f, f) for f in (fallbacks or [])]}

    def usage(self, days=14):
        """Model usage per Eastern day from the gateway meter (usage.json, written by web-plugin/usage.mjs) plus the Composer.
        0.56.0: every bucket carries 'est' (a list-price estimate for replies whose cost the gateway does not report: GPT-6.1
        Terra and GPT-6.2 Sol send none) and 'spend' = reported cost + estimate, which is what the pages show; per-model
        buckets come from by_model (days written before 0.56.0 have none: their whole day is shown under the day's last model,
        and the page says so)."""
        d = self.read_json(self.state / 'procurator-admin' / 'usage.json', {}) or {}
        all_days = d.get('days') if isinstance(d.get('days'), dict) else {}
        today = day_key(self.now())
        # Every calendar day of the window, so charts show the gaps (days with no work) instead of hiding them.
        keys = [(dt.datetime.fromtimestamp(self.now(), EASTERN) - dt.timedelta(days=i)).strftime('%Y-%m-%d') for i in range(days - 1, -1, -1)]
        blank = lambda: {'calls': 0, 'input': 0, 'output': 0, 'cacheRead': 0, 'cacheWrite': 0, 'cost': 0, 'est': 0}
        def add(a, b):
            for f in a:
                if f != 'spend':
                    a[f] += float((b or {}).get(f) or 0)
            return a
        def done(b):
            b['spend'] = round(b['cost'] + b['est'], 6)
            return b
        rows, by, by_mission, by_model, approx_days = [], {}, {}, {}, 0
        # 0.24.0: the Packet Composer calls the model from the broker, outside the gateway's meter; its spend is kept by the Composer.
        try:
            comp = self.broker.composer.daily(days + 2) if getattr(self.broker, 'composer', None) else {}
        except Exception:
            comp = {}
        for k in keys:
            t = all_days.get(k) or {}
            total = add(blank(), t.get('total'))
            if comp.get(k):
                add(total, comp[k])
            total['day'] = k
            total['by'] = {s: done(add(blank(), v)) for s, v in (t.get('by') or {}).items()}
            if comp.get(k):
                total['by']['composer'] = done(add(blank(), comp[k]))
            total['by_mission'] = {s: done(add(blank(), v)) for s, v in (t.get('by_mission') or {}).items()}
            total['builds'] = float((t.get('builds') or {}).get('cost') or 0)
            total['model'] = t.get('model')
            done(total)
            rows.append(total)
            for s, v in total['by'].items():
                by[s] = add(by.get(s, blank()), v)
            for s, v in total['by_mission'].items():
                by_mission[s] = add(by_mission.get(s, blank()), v)
            day_models = t.get('by_model') if isinstance(t.get('by_model'), dict) else None
            if day_models:
                for m, v in day_models.items():
                    by_model[str(m)[:60]] = add(by_model.get(str(m)[:60], blank()), v)
            elif t.get('total') and t.get('model'):
                approx_days += 1
                m = str(t['model']).split('/')[-1][:60]
                by_model[m] = add(by_model.get(m, blank()), t.get('total'))
        period = add(blank(), None)
        for r in rows:
            add(period, r)
        for group in (by, by_mission, by_model):
            for v in group.values():
                done(v)
        done(period)
        today_row = next((r for r in rows if r['day'] == today), None)
        models = {m: v['input'] + v['cacheRead'] + v['cacheWrite'] + v['output'] for m, v in by_model.items()}
        return {'days': rows, 'period': period, 'by': by, 'by_mission': by_mission, 'today': today_row, 'models': models, 'by_model': by_model,
                'model_days_approx': approx_days, 'recorded': bool(all_days), 'window': days, 'estimated': period['est'] > 0,
                'build_cost': round(sum(r['builds'] for r in rows), 4), 'today_key': today}

    def builders(self):
        out, now = [], self.now()
        for f in sorted(glob.glob(str(self.state / 'procurator-build' / 'builders' / '*.json'))):
            b = self.read_json(f, None)
            if not isinstance(b, dict):
                continue
            seen = float(b.get('seen_at') or 0)
            v = b.get('vitals') if isinstance(b.get('vitals'), dict) else {}
            out.append({'name': os.path.basename(f)[:-5], 'label': str(b.get('label') or '')[:30] or os.path.basename(f)[:-5], 'online': now * 1000 - seen < ONLINE_MS,
                        'last_seen': ago(seen, now) if seen else 'never', 'repos': [r for r in (b.get('repos') or []) if isinstance(r, str)][:50],
                        'agents': [k for k, v2 in (b.get('agents') or {}).items() if v2], 'busy': b.get('busy') if isinstance(b.get('busy'), str) else None,
                        'version': str(b.get('version') or '')[:20], 'host': str(b.get('host') or '')[:60],
                        'vitals': {k: v.get(k) for k in ('load1', 'cpus', 'mem_used', 'mem_total', 'disk_free', 'disk_total', 'uptime', 'os') if k in v}})
        return out

    def build_verification(self, v):
        """Verified PRs (0.32.0): the builder's acceptance checks, independent review and screenshots, size-limited."""
        if not isinstance(v, dict):
            return None
        checks = [{'n': int(c.get('n') or 0), 'text': str(c.get('text') or '')[:300], 'status': str(c.get('status') or '')[:12], 'output': str(c.get('output') or '')[:600]}
                  for c in (v.get('checks') or [])[:10] if isinstance(c, dict)]
        rv = v.get('review') if isinstance(v.get('review'), dict) else None
        review = {'verdict': str(rv.get('verdict') or '')[:20], 'agent': str(rv.get('agent') or '')[:20], 'model': str(rv.get('model') or '')[:64], 'summary': str(rv.get('summary') or '')[:1500],
                  'issues': [{'severity': str(i.get('severity') or '')[:8], 'file': str(i.get('file') or '')[:200], 'text': str(i.get('text') or '')[:500]} for i in (rv.get('issues') or [])[:12] if isinstance(i, dict)]} if rv else None
        return {'checks': checks, 'review': review, 'rounds': int(v.get('rounds') or 0), 'unresolved': str(v.get('unresolved') or '')[:20], 'screenshots': int(v.get('screenshots') or 0),
                'screenshot_note': str(v.get('screenshot_note') or '')[:300], 'passed': v.get('passed') is True,
                'gaps': [str(g)[:200] for g in (v.get('gaps') or [])[:10] if isinstance(g, str)] if isinstance(v.get('gaps'), list) else []}

    TEST_CHIP = {'passed': ('passed', 'ok'), 'failed': ('failed', 'bad'), 'not_run': ('not run', ''), 'unavailable': ('could not run', 'warn'), 'stale': ('stale', 'warn')}

    def build_tests(self, t, pr_head=None):
        """0.43.0 (worker 1.6.0, honest results): a build's test result, size-limited, with one of five states: passed, failed,
        not_run, unavailable (the command could not start) and stale (the pull request's head moved past the tested commit). A
        1.5 report (status, command, output_tail) maps onto the same states."""
        if not isinstance(t, dict):
            return None
        sha = lambda v: v if isinstance(v, str) and re.fullmatch(r'[0-9a-f]{40}', v) else ''
        num = lambda v: v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 10**7 else 0
        txt = lambda v, n: str(v or '')[:n] if isinstance(v, (str, int, float)) else ''
        counts = lambda c: {k: num(c.get(k)) for k in ('total', 'passed', 'failed', 'skipped')} if isinstance(c, dict) else None
        status = txt(t.get('status'), 20)
        state = t['state'] if t.get('state') in ('passed', 'failed', 'not_run', 'unavailable') else {'passed': 'passed', 'failed': 'failed', 'timed_out': 'failed'}.get(status, 'not_run')
        commit, head = sha(t.get('commit')), sha(pr_head)
        if state != 'not_run' and commit and head and commit != head:
            state = 'stale'
        lst = lambda v: [x for x in v[:20] if isinstance(x, dict)] if isinstance(v, list) else []
        fc = t.get('failure_counts') if isinstance(t.get('failure_counts'), dict) else {}
        b = t.get('baseline') if isinstance(t.get('baseline'), dict) else None
        return {'status': status, 'state': state, 'command': txt(t.get('command'), 200), 'commit': commit, 'pr_head': head, 'structured': t.get('structured') is True,
                'counts': counts(t.get('counts')), 'reruns': num(t.get('reruns')),
                'failures': [{'name': txt(f.get('name'), 160), 'message': txt(f.get('message'), 160), 'since': f.get('since') if f.get('since') in ('new', 'base', 'unknown') else 'unknown'} for f in lst(t.get('failures'))],
                'failure_counts': {k: num(fc.get(k)) for k in ('new', 'base', 'unknown')}, 'flaky': [txt(f.get('name'), 160) for f in lst(t.get('flaky'))], 'flaky_count': num(t.get('flaky_count')),
                'fixed_count': num(t.get('fixed_count')), 'newly_skipped': [txt(n, 160) for n in (t.get('newly_skipped') or [])[:20]] if isinstance(t.get('newly_skipped'), list) else [],
                'added': num(t.get('added')), 'removed': num(t.get('removed')), 'flaky_suite': t.get('flaky_suite') is True, 'already_failing_suite': t.get('already_failing_suite') is True,
                'unexplained': t.get('unexplained') is True, 'report_note': txt(t.get('report_note'), 200),
                'baseline': {'status': txt(b.get('status'), 20), 'commit': sha(b.get('commit')), 'counts': counts(b.get('counts'))} if b else None}

    @staticmethod
    def tests_line(t):
        """One line, as in BUILD READY: 'passed (412 tests)', 'FAILED — 2 new, 1 already failing before this change (409 of 412 passed)'."""
        if not t or t['state'] == 'not_run':
            return 'No test command is configured for this repo on the builder.'
        if t['state'] == 'unavailable':
            return 'The test command could not run.'
        if t['state'] == 'stale':
            return 'Stale: the pull request moved past the tested commit %s, so these results are for older code.' % t['commit'][:7]
        c = t['counts']
        if t['state'] == 'passed':
            return 'passed' + (' (%d tests)' % c['passed'] if c else '')
        if t['status'] == 'timed_out':
            return 'TIMED OUT'
        fc, bits = t['failure_counts'], []
        for k, word in (('new', 'new'), ('unknown', 'failing'), ('base', 'already failing before this change')):
            if fc[k]:
                bits.append('%d %s' % (fc[k], word))
        if t['flaky_count']:
            bits.append('%d flaky' % t['flaky_count'])
        if t['unexplained']:
            bits.append('non-zero exit with no failing test in the report')
        if not t['structured'] and t['flaky_suite']:
            bits.append('flaky: passed when run again')
        elif not t['structured'] and t['already_failing_suite']:
            bits.append('already failing on the base commit')
        return 'FAILED' + (' — ' + ', '.join(bits) if bits else '') + (' (%d of %d passed)' % (c['passed'], c['total']) if c else '')

    def tests_cell(self, t):
        if not t:
            return '—'
        word, kind = self.TEST_CHIP[t['state']]
        return A.chip('tests ' + word, kind) + ((' <span class="sub">%s</span>' % esc(t['command'])) if t['command'] else '')

    def tests_section(self, t):
        """The build page's Tests section: what ran at which commit, compared with the base commit."""
        if not t:
            return ''
        word, kind = self.TEST_CHIP[t['state']]
        out = '<h2 style="margin-top:12px">Tests %s</h2><p>%s%s</p>' % (A.chip(word, kind), esc(self.tests_line(t)), (' · <code>%s</code>' % esc(t['command'])) if t['command'] else '')
        facts = []
        b = t['baseline']
        if b:
            bc = b['counts']
            facts.append('Base commit %s: %s%s' % (esc(b['commit'][:7]) or '?', esc(b['status'].replace('_', ' ')), (' (%d passed, %d failed)' % (bc['passed'], bc['failed'])) if bc else ''))
        elif t['state'] in ('passed', 'failed'):
            facts.append('No baseline: failures are not compared with the base commit')
        if t['commit']:
            facts.append('tested commit %s' % esc(t['commit'][:7]))
        if t['reruns']:
            facts.append('failing tests run again %d time(s)' % t['reruns'])
        if t['fixed_count']:
            facts.append('fixed by this change: %d' % t['fixed_count'])
        if t['added'] or t['removed']:
            facts.append('%d test(s) added, %d removed' % (t['added'], t['removed']))
        if facts:
            out += '<p class="sub">%s</p>' % ' · '.join(facts)
        if t['failures']:
            label = {'new': ('new', 'bad'), 'base': ('already failing', 'warn'), 'unknown': ('failing', 'bad')}
            out += '<table><tr><th>Test</th><th></th><th>Message</th></tr>%s</table>' % ''.join(
                '<tr><td><code>%s</code></td><td>%s</td><td class="small">%s</td></tr>' % (esc(f['name']), A.chip(*label[f['since']]), esc(f['message'])) for f in t['failures'])
            shown, total = len(t['failures']), sum(t['failure_counts'].values())
            if total > shown:
                out += '<p class="sub">%d more failing test(s) are listed in the pull request.</p>' % (total - shown)
        if t['flaky']:
            out += '<p><b>Flaky</b> (failed, then passed when run again; never counted as a pass): %s</p>' % ', '.join('<code>%s</code>' % esc(n) for n in t['flaky'])
        if t['newly_skipped']:
            out += '<p><b>Newly skipped:</b> %s</p>' % ', '.join('<code>%s</code>' % esc(n) for n in t['newly_skipped'])
        if t['report_note']:
            out += '<p class="sub">%s</p>' % esc(t['report_note'])
        return out

    def build_progress(self, jid, n=40):
        """Live builds (0.31.0): the relay appends what the agent is doing to progress/<id>.jsonl; the last n lines, newest last."""
        if not re.fullmatch(r'[a-f0-9]{16}', jid or ''):
            return []
        try:
            lines = (self.state / 'procurator-build' / 'progress' / (jid + '.jsonl')).read_text(errors='replace').splitlines()
        except OSError:
            return []
        out = []
        for line in lines[-n:]:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append({'t': str(e.get('t') or '')[:10], 'text': str(e.get('text') or '')[:400], 'name': str(e.get('name') or '')[:40], 'at': e.get('at') if isinstance(e.get('at'), int) else 0})
        return out

    def missions(self):
        return self.broker.call('mission_list', {}, True).get('missions', [])

    def mission(self, slug):
        return self.broker.call('mission_get', {'mission': slug}, True)

    def approvals(self):
        try:
            items = self.broker.upcoming_items()
        except Exception:
            items = []
        return [x for x in items if x.get('group') == 'Waiting for you']

    def activity(self, days=7, kind=None, limit=100):
        return self.activity_part(days, kind, limit)['entries']

    def activity_part(self, days=7, kind=None, limit=ACTIVITY_PAGE, offset=0):
        """0.56.1 (D1): one part of the record, with how many match in all (the page said nothing when it cut the list at 25)."""
        try:
            r = self.broker.activity.search({'days': days, 'kind': kind or None, 'limit': limit, 'offset': offset})
        except Exception:
            return {'entries': [], 'total': 0, 'offset': 0, 'more': False}
        entries = r.get('entries', [])
        return {'entries': entries, 'total': r.get('total', len(entries)), 'offset': r.get('offset', 0), 'more': bool(r.get('more'))}

    def daily_budget_state(self, usage=None):
        u = usage or self.usage(1)
        budget = self.sessions.get('daily_budget_usd')
        # 0.56.0: reported cost plus the list-price estimate (a model whose cost the gateway does not report never stopped it).
        spent = float((u.get('today') or {}).get('spend') or (u.get('today') or {}).get('cost') or 0) + float((u.get('today') or {}).get('builds') or 0)
        state = {'daily_budget_usd': budget, 'spent_today': round(spent, 4), 'fraction': (spent / budget) if budget else None}
        if budget:
            self.budget_alerts(state)
        return state

    def budget_alerts(self, state):
        """One Telegram line at 80% and one at 100% of the daily budget, each once per day (the highest level only)."""
        day = day_key(self.now())
        f = state['fraction'] or 0
        level = 1.0 if f >= 1.0 else 0.8 if f >= 0.8 else None
        if level is None or self.alerts.get((day, level)):
            return
        for lv in (0.8, 1.0):
            if lv <= level:
                self.alerts[(day, lv)] = True
        try:
            if level == 1.0:
                msg = 'All packet work sessions are paused for today: the daily budget of $%.2f is spent ($%.2f). Raise it on the dashboard to continue.' % (state['daily_budget_usd'], state['spent_today'])
            else:
                msg = 'Heads-up: $%.2f of today\'s $%.2f assistant budget is spent (%d%%).' % (state['spent_today'], state['daily_budget_usd'], round(f * 100))
            self.broker.provider.telegram(msg)
        except Exception:
            pass

    def paused_all(self):
        """Reason packet ticks are paused globally (quiet mode or the daily budget), else None. Used by Missions.due()."""
        if self.sessions.get('quiet_mode'):
            return 'quiet mode'
        try:
            s = self.daily_budget_state()
            if s['fraction'] is not None and s['fraction'] >= 1.0:
                return 'daily budget spent'
        except Exception:
            return None
        return None

    def overview(self):
        u = self.usage(14)
        missions = self.missions()
        active = [m for m in missions if m['status'] in ('active', 'blocked', 'over_budget', 'paused')]
        builders = self.builders()
        return {'attention_html': self.attention_html(), 'model': self.model_info(), 'usage': {'today': u['today'] or {'calls': 0, 'input': 0, 'output': 0, 'cacheRead': 0, 'cacheWrite': 0, 'cost': 0, 'est': 0, 'spend': 0, 'builds': 0}, 'estimated': u['estimated'],
                                                      'period': u['period'], 'by': u['by'], 'days': u['window'], 'recorded': u['recorded'], 'build_cost': u['build_cost']},
                'daily_budget': self.daily_budget_state(u), 'quiet_mode': bool(self.sessions.get('quiet_mode')), 'paused_all': self.paused_all(),
                'builders': {'online': sum(b['online'] for b in builders), 'total': len(builders), 'list': builders},
                'packets': {'active': len([m for m in missions if m['status'] == 'active']), 'total': len(missions), 'list': active[:10]},
                'approvals': self.approvals(), 'activity': self.activity(3, None, 10), 'droplet': self.vitals.latest() if self.vitals else None, 'at': when(self.now())}

    # ---------- writes (owner session only) ----------
    def checks(self):
        try:
            logins = [s['site'] for s in self.broker.call('site_list', {}, True).get('sites', [])]
        except Exception:
            logins = []
        return {'saved_logins': logins, 'builders': self.builders()}

    def validate_packet(self, files):
        if not isinstance(files, dict) or not files or len(files) > 25:
            raise ValueError('Pick 1–25 .md or .txt files.')
        files = {str(k)[:80]: (v if isinstance(v, str) else '') for k, v in files.items()}
        out = self.broker.call('mission_validate', {'files': files}, True)
        if out.get('ok'):
            out['token'] = self.sessions.validated(files)
        return out

    def save_packet(self, body):
        files = body.get('files')
        if not isinstance(files, dict):
            raise ValueError('files must be an object of name -> text.')
        files = {str(k)[:80]: (v if isinstance(v, str) else '') for k, v in files.items()}
        if not self.sessions.check_validated(files, body.get('token')):
            raise ValueError('Validate the packet first (pick the files again); the check expires after 15 minutes.')
        slug = (body.get('mission') or '').strip().lower() or None
        out = self.broker.missions.save_packet(slug, files, 'owner_upload', title=(body.get('title') or None), activate=body.get('activate') is True)
        try:
            self.broker.provider.telegram('Mission %s saved from the dashboard: %s (revision %s, %s packet), %d file(s), %s.' % (
                out['mission'], out['title'], out['revision'], out.get('kind') or 'administrative', len(out['files']), 'ACTIVE' if out['status'] == 'active' else out['status']))
        except Exception:
            pass
        return out

    def packet_state(self, slug, action):
        if action not in ('activate', 'pause', 'resume', 'close'):
            raise ValueError('action must be activate, pause, resume or close.')
        out = self.broker.call('mission_owner', {'mission': slug, 'action': action, 'reason': 'Paused from the dashboard' if action == 'pause' else None}, True)
        if action in ('activate', 'resume'):
            self.wake_soon()
        return out

    def packet_settings(self, slug, body):
        out = None
        if body.get('cadence') not in (None, ''):
            try:
                minutes = int(body['cadence'])
            except (TypeError, ValueError):
                raise ValueError('Cadence is a number of minutes (60–1440).')
            out = self.broker.call('mission_owner', {'mission': slug, 'action': 'cadence', 'minutes': minutes}, True)
        if body.get('hours') not in (None, ''):
            out = self.broker.call('mission_owner', {'mission': slug, 'action': 'hours', 'hours': str(body['hours'])}, True)
        if 'budget' in body:
            b = str(body.get('budget') or '').strip()
            out = self.broker.call('mission_owner', {'mission': slug, 'action': 'budget', 'budget_usd': b or None}, True)
        if 'model' in body:
            out = self.broker.call('mission_owner', {'mission': slug, 'action': 'model', 'model': str(body.get('model') or '')}, True)
        if out is None:
            raise ValueError('Nothing to change.')
        return out

    def answer_question(self, slug, body):
        qid, answer = str(body.get('question_id') or ''), str(body.get('answer') or '').strip()
        if not answer:
            raise ValueError('Write the answer first.')
        out = self.broker.call('mission_question', {'mission': slug, 'action': 'answer', 'question_id': qid, 'answer': answer[:1200]}, True)
        try:
            self.broker.call('mission_log', {'mission': slug, 'request_id': 'dash-answer-' + qid[:30] + '-' + str(int(self.now())), 'kind': 'owner_answer',
                                             'summary': 'The owner answered %s on the dashboard.' % qid, 'outcome': 'observed'}, True)
        except Exception:
            pass
        self.wake_soon()
        return out

    def wake_soon(self):
        """The plugin's dispatcher polls every 5 minutes; nothing to do here but it is the hook for a push later."""
        return None

    def settings_update(self, body):
        changed = []
        if 'language' in body:                    # 0.58.7: English or Español, for everything PROCURATOR writes to the owner
            import i18n
            code = i18n.normalize(body.get('language'))
            if not code:
                raise ValueError('Language is en (English) or es (Español).')
            self.broker.set_language(code)
            changed.append('language ' + i18n.LANGS[code])
        if 'language_rest' in body:
            self.broker.lang_rest.set(body.get('language_rest'))
            changed.append('automatic translation of other messages ' + ('on' if self.broker.lang_rest.on() else 'off'))
        if 'quiet_mode' in body:
            self.sessions.set('quiet_mode', bool(body['quiet_mode']) if not isinstance(body['quiet_mode'], str) else body['quiet_mode'].lower() in ('1', 'true', 'on', 'yes'))
            changed.append('quiet mode ' + ('on' if self.sessions.get('quiet_mode') else 'off'))
        if 'daily_budget_usd' in body:
            v = str(body.get('daily_budget_usd') or '').strip().lstrip('$')
            if v:
                try:
                    amount = round(float(v), 2)
                except ValueError:
                    raise ValueError('Daily budget must be a number of dollars.')
                if not 1 <= amount <= 500:
                    raise ValueError('Daily budget is $1–$500.')
                self.sessions.set('daily_budget_usd', amount)
                changed.append('daily budget $%.2f' % amount)
            else:
                self.sessions.set('daily_budget_usd', None)
                changed.append('daily budget cleared')
            self.alerts = {}
        for field, scope, what in (('composer_model', 'composer', 'Packet Composer'), ('packet_model', 'packets', 'packet work sessions')):
            if body.get(field):
                self.broker.call('model_settings', {'set': {scope: body[field]}}, True)
                changed.append('%s model %s' % (what, body[field]))
        if not changed:
            raise ValueError('Nothing to change.')
        if self.sessions.get('daily_budget_usd'):
            self.daily_budget_state()
        return {'changed': changed}

    def language_card(self):
        """0.58.7: the owner's language. Written in both languages, so it can be found and read in either."""
        import i18n
        lang = i18n.language()
        try:
            st = self.broker.lang_rest.status()
        except Exception:
            st = {'on': True, 'spent_today_usd': 0, 'daily_cap_usd': 0.5}
        btn = lambda code, name: '<button class="%s" data-post="/settings" data-body=\'{"language":"%s"}\'%s>%s</button>' % (
            'primary' if lang == code else 'small', code, ' aria-pressed="true"' if lang == code else '', name)
        es = lang == 'es'
        return ('<section class="card"><h2>%s</h2><p class="small">%s</p><div class="actions">%s %s</div>'
                '<p class="sub">%s <span class="tg">/language es</span> · <span class="tg">/language en</span></p>'
                '<p class="sub">%s</p><div class="actions"><button class="small" data-post="/settings" data-body=\'{"language_rest":"%s"}\'>%s</button></div></section>') % (
            'Idioma / Language' if es else 'Language / Idioma',
            ('PROCURATOR le escribe en este idioma: respuestas, tarjetas de aprobación y avisos. Los comandos, los códigos y las palabras propias de un sitio web o de un correo no cambian. El panel también cambia; algunas partes poco usadas siguen en inglés.'
             if es else 'PROCURATOR writes to you in this language: replies, approval cards and notices. Commands, codes and the words a website or an email itself uses never change. The dashboard follows it too; a few rarely used parts stay in English.'),
            btn('en', 'English'), btn('es', 'Español'),
            'En Telegram:' if es else 'In Telegram:',
            (('Los mensajes que el catálogo aún no cubre se traducen con un modelo pequeño (nunca una tarjeta de aprobación; números, códigos y enlaces se comprueban). Hoy: $%.4f de un máximo de $%.2f.'
              if es else 'Messages the catalogue does not cover yet are translated by a small model (never an approval card; numbers, codes and links are checked). Today: $%.4f of at most $%.2f.')
             % (st.get('spent_today_usd') or 0, st.get('daily_cap_usd') or 0)) + (' ' + ('Activado.' if es else 'On.') if st.get('on') else ' ' + ('Desactivado.' if es else 'Off.')),
            'off' if st.get('on') else 'on',
            ('Desactivar la traducción automática' if es else 'Turn automatic translation off') if st.get('on') else ('Activar la traducción automática' if es else 'Turn automatic translation on'))

    def appearance_card(self, cookies):
        """0.58.9: the colours of this device. Dark is the look of the landing page and the default; the choice is a cookie on the
        device (brand.look), so a phone and a computer can differ. No request, nothing stored on the server."""
        now = B.look_of(cookies)
        return ('<section class="card" id="appearance"><h2>Appearance</h2><p class="small">The colours of these pages on this device.</p><div class="looks">%s</div></section>'
                % ''.join('<button class="small" data-look="%s" aria-pressed="%s">%s</button>' % (k, 'true' if k == now else 'false', v)
                          for k, v in (('dark', 'Dark'), ('light', 'Light'), ('auto', 'Match this device'))))

    def settings(self, sid=None):
        b = self.broker
        try:
            cards = b.purchase_cards()
            cards = len(cards) if isinstance(cards, (list, dict)) else 0
        except Exception:
            cards = 0
        try:
            siteauto = b.task_autostart()
        except Exception:
            siteauto = []
        try:
            logins = [{'site': s['site'], 'status': s['status']} for s in b.call('site_list', {}, True).get('sites', [])]
        except Exception:
            logins = []
        try:
            models = self.broker.call('model_settings', {}, True)
        except Exception:
            models = None
        return {'model': self.model_info(), 'models': models, 'quiet_mode': bool(self.sessions.get('quiet_mode')), 'daily_budget_usd': self.sessions.get('daily_budget_usd'),
                'purchase_cards': cards, 'siteauto': siteauto, 'logins': logins, 'devices': self.sessions.devices(sid),
                'defaults': {'cadence': 240, 'hours': '07:00-21:00', 'max_parallel_packets': 2}}

    # ---------- API dispatch ----------
    def api(self, method, path, body, sid):
        parts = [p for p in path.split('/') if p]
        try:
            r = self.passkey_api(method, parts, body, sid)
            for name in ADD.dashboard_hooks('api'):   # 0.46.1: add-on routes (builds on PROCURATOR-X)
                if r is None:
                    r = getattr(self, name)(method, parts, body, sid)
            if r is None:
                r = self.vault_api(method, parts, body, sid)
            if r is None:
                r = self.agents_api(method, parts, body, sid)   # 0.49.0
            if r is None:
                r = self.memory_api(method, parts, body, sid)   # 0.50.0
            if r is None:
                r = self.searches_api(method, parts, body, sid)   # 0.50.2
            if r is None:
                r = self.routines_api(method, parts, body, sid)   # 0.57.0
            if r is None:
                r = self.handover_api(method, parts, body, sid)   # 0.57.2
            if r is None:
                r = self.setup_api(method, parts, body, sid)   # 0.57.4
            if r is None:
                r = self.join_api(method, parts, body, sid)    # 0.57.4: computers joining by code
            if r is None:
                r = self.phone_api(method, parts, body, sid)   # 0.57.4: Phone page
            if r is None:
                r = self.google_api_views(method, parts, body, sid)   # 0.59.1: the Google card
            if r is None:
                r = self.slack_api_views(method, parts, body, sid)    # the Slack card
            if r is None:
                r = self.icloud_api_views(method, parts, body, sid)   # the iCloud card on Accounts
            if r is None:
                r = self.keys_api(method, parts, body, sid)    # 0.57.5: Settings › API keys, owner facts
            if r is None:
                r = self.conversations_api(method, parts, body, sid)   # v0.4.0 MA-05
        except PermissionError as e:
            raise ValueError(str(e))
        if r is not None:
            if method == 'POST' and r.get('ok') is False:
                raise ValueError(r['error'] + (' The page will reload with the current state.' if r.get('conflict') else ''))
            return r
        if method == 'GET':
            if parts == ['overview']:
                return self.overview()
            if parts == ['packets']:
                return {'packets': self.missions()}
            if len(parts) == 2 and parts[0] == 'packets':
                return self.mission(parts[1])
            if parts == ['templates']:
                return self.broker.call('mission_templates', {}, True)
            if parts == ['usage']:
                return self.usage(int(body.get('days', 14)) if str(body.get('days', '')).isdigit() else 14)
            if parts == ['usage.csv']:
                return {'csv': self.usage_csv(int(body.get('days', 30)) if str(body.get('days', '')).isdigit() else 30)}
            if parts == ['export', 'tasks']:
                # 0.56.1: what GET /export/tasks.csv or .xlsx would hold for this range (rows, caps, notes); read-only.
                return self.export_summary(body)
            if parts == ['browser-week']:
                return self.broker.call('task_week', {'days': int(body.get('days', 7)) if str(body.get('days', '')).isdigit() else 7}, True)
            if parts == ['machines']:
                # 0.56.0: the browser machines (with worker state) and what this server ships; builders only on PROCURATOR-X.
                return {'droplet': self.vitals.latest() if self.vitals else None, 'series': self.vitals.series() if self.vitals else [],
                        'browser_machines': self.browser_machines(), 'expected_worker': self.expected_worker(), 'builders': self.builders() if ADD.has('x') else []}
            if parts == ['attention']:
                # 0.56.0: the inbox as data (core and add-on items; vault sign-ins are on GET vault). Read-only: nothing here approves.
                items = self.attention_items()
                archived = [str(t['id']) for t in self.task_lists()[1]]   # 0.56.1 (D3): named, never counted as waiting
                return {'items': items, 'count': len(items), 'blocking': sum(1 for x in items if x.get('blocking')), 'archived_unanswered': archived, 'at': self.now()}
            if parts == ['activity']:
                days = int(body.get('days', 7)) if str(body.get('days', '')).isdigit() else 7
                offset = int(body.get('offset', 0)) if str(body.get('offset', '')).isdigit() else 0
                part = self.activity_part(max(1, min(400, days)), body.get('kind') or None, ACTIVITY_PAGE, offset)
                return {**part, 'days': max(1, min(400, days)), 'limit': ACTIVITY_PAGE}
            if parts == ['accounts']:
                return self.accounts_list()
            if parts == ['settings']:
                return self.settings(sid)
            if parts == ['devices']:
                return self.broker.call('devices_list', {}, True)
            if parts == ['events']:
                return {'events': self.broker.stream.since(int(body.get('since', 0)) if str(body.get('since', '')).isdigit() else 0, 100)}
            if parts == ['live']:
                recent = self.broker.stream.recent(40)
                tasks = []
                for e in reversed(recent):
                    if e.get('task_id') and e['task_id'] not in tasks:
                        tasks.append(e['task_id'])
                return {**self.broker.call('live_status', {}, True), 'recent': recent, 'tasks': tasks[:4],
                        'approvals': ('Builds and vault sign-ins' if ADD.has('x') else 'Vault sign-ins') + ' are approved on the dashboard with your passkey; other approvals happen in Telegram.', 'chat': 'https://t.me/'}
            if parts == ['library']:
                return self.broker.call('library_list', {k: v for k, v in {'collection': body.get('collection') or None, 'source': body.get('source') or None,
                                                                         'kind': body.get('kind') or None, 'since': body.get('since') or None,
                                                                         'limit': int(body['limit']) if str(body.get('limit', '')).isdigit() else None,
                                                                         'offset': int(body['offset']) if str(body.get('offset', '')).isdigit() else 0}.items() if v is not None}, True)
            if parts == ['library', 'settings']:
                return self.broker.call('library_setting', {}, True)
            if parts == ['library', 'drive']:
                return self.broker.call('library_drive', {'op': 'status'}, True)
            if parts == ['library', 'inbox']:
                return self.broker.call('library_inbox', {'op': 'status'}, True)
            if parts == ['library', 'encrypt']:
                return self.broker.call('library_encrypt', {'op': 'status'}, True)
            if len(parts) == 2 and parts[0] == 'library':
                return {'item': self.broker.call('library_read', {'item': parts[1], 'part': int(body.get('part', 0)) if str(body.get('part', '0')).isdigit() else 0}, True)}
            if parts == ['compose']:
                return self.composer().call('composer_list', {}, True)
            if len(parts) == 2 and parts[0] == 'compose':
                return self.composer().call('composer_get', {'id': parts[1]}, True)
            raise ValueError('Not found.')
        if method == 'POST':
            if parts == ['library', 'note']:
                item = self.broker.call('library_note', {'text': body.get('text'), 'title': body.get('title'), 'collection': body.get('collection'),
                                                         'use_chat': body.get('use_chat', '1'), 'use_packets': body.get('use_packets', '1'), 'pinned': body.get('pinned', '0')}, True)
                return {'item': item, 'message': 'Note saved to %s.' % item['collection']}
            if len(parts) == 3 and parts[0] == 'library' and parts[2] == 'update':
                return {'item': self.broker.call('library_update', {'item': parts[1], **{k: body.get(k) for k in ('collection', 'use_chat', 'use_packets', 'pinned', 'title')}}, True), 'message': 'Saved.'}
            if len(parts) == 3 and parts[0] == 'library' and parts[2] == 'send':      # 0.59.13: the file itself into their Telegram chat
                r = self.broker.call('chat_file', {'item': parts[1], 'scope': 'owner'}, True)
                return {'sent': r.get('sent'), 'message': 'Telegram did not confirm. Look in the chat before you send it again.' if r.get('sent') == 'unknown' else 'It is in your Telegram chat.'}
            if parts == ['library', 'drive']:
                r = self.broker.call('library_drive', {'op': body.get('op'), 'alias': body.get('alias') or None, 'value': body.get('value')}, True)
                return {**r, 'message': {'on': 'Drive mirror on.', 'off': 'Drive mirror off. Copies already in Drive are left as they are.', 'sync': 'Copying existing files in the background.',
                                         'health': 'Saved.', 'pause': 'Paused.', 'resume': 'Resumed.'}.get(body.get('op'), 'Done.')}
            if parts == ['library', 'inbox']:
                op = body.get('op') if body.get('op') in ('on', 'off', 'pause', 'resume') else None
                if not op:
                    raise ValueError('Unknown action.')
                r = self.broker.call('library_inbox', {'op': op, 'folder': body.get('folder'), 'existing': str(body.get('existing', '1')) not in ('0', 'false', 'False'),
                                                      'collection': body.get('collection') or None}, True)
                return {**r, 'message': {'on': 'Drive inbox on. Files in that folder are copied in, a few every five minutes.', 'off': 'Drive inbox off.', 'pause': 'Paused.', 'resume': 'Resumed.'}[op]}
            if parts == ['library', 'encrypt']:
                op = body.get('op') if body.get('op') in ('on', 'off', 'rotate') else None
                if not op:
                    raise ValueError('Unknown action.')
                r = self.broker.call('library_encrypt', {'op': op}, True)
                return {**r, 'message': 'Done: %d file(s) rewritten.%s' % (r['rewritten'], ' Back up the key (see the note below).' if op in ('on', 'rotate') else '')}
            if parts == ['library', 'settings']:
                return {**self.broker.call('library_setting', {'key': body.get('key'), 'value': body.get('value')}, True), 'message': 'Saved.'}
            if parts == ['library', 'bulk']:
                ids = body.get('items') if isinstance(body.get('items'), list) else []
                r = self.broker.call('library_bulk', {'items': ids, 'op': body.get('op'), 'collection': body.get('collection')}, True)
                return {**r, 'message': ('Deleted %d item%s from the server.' if r['op'] == 'delete' else 'Moved %d item%s.') % (r['done'], '' if r['done'] == 1 else 's')}
            if len(parts) == 3 and parts[0] == 'library' and parts[2] == 'delete':
                return {**self.broker.call('library_delete', {'item': parts[1]}, True), 'message': 'Deleted from the server.'}
            if len(parts) == 3 and parts[0] == 'live' and parts[2] == 'reveal':
                return {**self.broker.call('live_reveal_request', {'task': parts[1], 'session': self.sessions.h(sid)[:12]}, True), 'message': 'Confirm in Telegram with the /livereveal line.'}
            if parts == ['oauth', 'begin']:
                r = self.broker.call('oauth_begin', {'provider': body.get('provider'), 'purpose': body.get('purpose')}, True)
                return {'go': r['url'], 'message': 'Opening the provider\'s sign-in…'}
            if parts == ['connector', 'set']:   # 0.51.2: the remote connector (connector_http.py)
                a = {'on': bool(body.get('on'))} if 'on' in body else {'matter': body.get('matter'), 'allow': bool(body.get('allow'))}
                return self.broker.call('connector_set', a, True)
            if parts == ['connector', 'revoke']:
                return self.broker.call('connector_revoke', {'id': body.get('id')}, True)
            if parts == ['oauth', 'disconnect']:
                r = self.broker.call('oauth_disconnect', {'grant': body.get('grant')}, True)
                return {**r, 'message': 'Disconnected; tokens deleted.'}
            if parts == ['packets', 'validate']:
                return self.validate_packet(body.get('files'))
            if parts == ['packets']:
                return self.save_packet(body)
            if len(parts) == 3 and parts[0] == 'packets':
                slug = parts[1]
                if parts[2] == 'state':
                    return {**self.packet_state(slug, body.get('action')), 'message': 'Packet %s: %s.' % (slug, body.get('action'))}
                if parts[2] == 'settings':
                    return {**self.packet_settings(slug, body), 'message': 'Saved.'}
                if parts[2] == 'answer':
                    return {**self.answer_question(slug, body), 'message': 'Answer recorded; the packet continues at its next work session.'}
                if parts[2] == 'dryrun':
                    self.broker.call('mission_dry_run', {'mission': slug}, True)
                    return {'message': 'The read-only plan is in Telegram.'}
            if parts[:1] == ['accounts']:
                return self.accounts_post(parts[1:], body)
            if parts == ['settings']:
                out = self.settings_update(body)
                return {**out, 'message': 'Saved: ' + ', '.join(out['changed']) + '.'}
            if parts == ['compose']:
                return self.composer().call('composer_new', {'seed': body.get('seed'), 'from_mission': body.get('from_mission') or None}, True)
            if len(parts) == 3 and parts[0] == 'compose':
                c, sid_ = self.composer(), parts[1]
                if parts[2] == 'message':
                    return c.call('composer_message', {'id': sid_, 'text': body.get('text')}, True)
                if parts[2] == 'preview':
                    return c.call('composer_preview', {'id': sid_}, True)
                if parts[2] == 'save':
                    out = c.call('composer_save', {'id': sid_, 'title': body.get('title')}, True)
                    try:
                        self.broker.provider.telegram('Packet %s saved from the Packet Composer as a DRAFT (revision %s, %s). Open it on the dashboard to review and activate.' % (
                            out['mission'], out['revision'], out.get('kind') or 'administrative'))
                    except Exception:
                        pass
                    return {**out, 'message': 'Saved as a draft packet.'}
                if parts[2] == 'discard':
                    return {**c.call('composer_discard', {'id': sid_}, True), 'message': 'Discarded.'}
                if parts[2] == 'attach':
                    out = c.call('composer_attach', {'id': sid_, 'name': body.get('name'), 'text': body.get('text'), 'remove': bool(body.get('remove'))}, True)
                    return {**out, 'message': ('Removed %s.' % out['removed']) if body.get('remove') else ('Attached %s.' % out['attached'])}
                if parts[2] == 'model':
                    out = c.call('composer_model', {'id': sid_, 'model': body.get('model')}, True)
                    return {**out, 'message': 'This session now uses %s (%s).' % (out['model_label'], out['why'])}
            if parts == ['health', 'visit']:
                out = self.broker.health.call('health_visit_note', {'effect': body.get('effect'), 'questions': body.get('questions') or '', 'bring': body.get('bring') or ''}, True)
                return {**out, 'message': 'Visit notes saved.'}
            if parts == ['devices', 'revoke']:
                return {'revoked': self.sessions.revoke(body.get('id')), 'message': 'Device signed out.'}
            raise ValueError('Not found.')
        raise ValueError('Not found.')

    def composer(self):
        c = getattr(self.broker, 'composer', None)
        if c is None:
            raise ValueError('The Packet Composer is not running on this server.')
        return c

    def page_compose_list(self, query=None):
        rows = self.composer().list()['sessions']
        label = {'draft': 'in progress', 'saved': 'saved', 'discarded': 'discarded'}
        table = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class="num">%s</td></tr>' % (
            ('<a href="%s/compose/%s">%s</a>' % (ROOT, esc(r['id']), esc(r['title'] or 'Untitled'))) if r['status'] == 'draft' else esc(r['title'] or 'Untitled'),
            esc(r['kind'] or '—'), A.chip(label.get(r['status'], r['status'])),
            ('<a href="%s/packets/%s">%s</a>' % (ROOT, esc(r['mission']), esc(r['mission']))) if r['mission'] else '—', A.fmt_usd(r['cost_usd'])) for r in rows)
        coding = bool(query and (query.get('coding') or [''])[0] == '1')
        if coding:
            # 0.44.1 (audit): New build opens a coding packet, not the general one.
            intro = ('<h2>New build</h2><p class="small">Name the repository (owner/name, one your builder allows) and the change you want. Say what "done" means, '
                     'for example which tests must pass. The Composer asks for what is missing and saves a coding packet; on its page, <b>Review build</b> shows the '
                     'exact plan and starting commit, and you approve it with your passkey. Never type passwords or keys here.</p>'
                     '<label for="c-seed">Repository and change</label><textarea id="c-seed" rows="4" maxlength="4000" class="full" '
                     'placeholder="e.g. In owner/repo, fix the farewell message so test_farewell_wording passes; existing tests must still pass."></textarea>')
        else:
            intro = ('<h2>New packet</h2><p class="small">Describe what you need done in your own words: the task, any dates, '
                     'and what "finished" looks like. The Composer asks for what is missing, builds the packet as you talk and checks it. Saving creates a <b>draft</b> packet; '
                     'nothing runs until you activate it. Never type passwords or codes here.</p>'
                     '<label for="c-seed">What you need done</label><textarea id="c-seed" rows="4" maxlength="4000" class="full" placeholder="e.g. Report my Nov 20 absence on Leaveco and keep the confirmation number"></textarea>')
        return ('<div class="grid"><section class="card wide">%s'
                '<div class="actions"><button id="c-new" class="primary">Start</button></div><div id="c-msg" class="msg" role="status" aria-live="polite" hidden></div></section>'
                '<section class="card wide"><h2>Sessions</h2>%s</section></div>') % (intro,
            ('<table><tr><th>Packet</th><th>Kind</th><th>Status</th><th>Saved as</th><th class="num">Model cost</th></tr>%s</table>' % table) if rows else '<p class="empty">No sessions yet.</p>')

    def page_compose(self, sid):
        g = self.composer().get(sid)
        if g['status'] != 'draft':
            return '<section class="card"><p>This session is %s.%s</p><p><a href="%s/compose">Back to the Composer</a></p></section>' % (
                esc(g['status']), (' It was saved as <a href="%s/packets/%s">%s</a>.' % (ROOT, esc(g['mission']), esc(g['mission']))) if g.get('mission') else '', ROOT)
        return ('<div id="compose" data-id="%s" class="compose">'
                '<section class="card"><h2>Conversation</h2><div id="c-chat" class="chat"></div>'
                '<form id="c-form"><textarea id="c-text" rows="3" maxlength="12000" style="width:100%%" placeholder="Your answer (never passwords or codes)"></textarea>'
                '<div class="actions"><button id="c-send" class="primary">Send</button><span id="c-busy" class="sub" hidden>Working on it…</span></div></form></section>'
                '<section class="card"><h2>Draft packet <span id="c-ready" class="chip"></span></h2><div id="c-checks"></div>'
                '<details id="c-diff-box" hidden open><summary>Changes from the current revision</summary><pre id="c-diff"></pre></details>'
                '<details open><summary>Packet file</summary><pre id="c-file"></pre></details>'
                '<div class="small"><b>Attached files</b> <span class="sub">(.md or .txt; they become packet files the work sessions read; never passwords or codes)</span>'
                '<ul id="c-files" class="plain small"></ul><input id="c-attach" type="file" multiple accept=".md,.txt,text/markdown,text/plain"></div>'
                '<div class="actions"><button id="c-preview">Preview the plan</button><button id="c-save" class="primary" disabled>Save as draft packet</button>'
                '<button id="c-discard" class="danger">Discard</button></div><div id="c-why" class="msg warn" hidden></div><pre id="c-plan" hidden></pre>'
                '<div class="sub" id="c-cost"></div>'
                '<label class="small">Model for this session <select id="c-model"><option value="default">your Composer default</option>'
                + ''.join('<option value="%s">%s</option>' % (esc(k), esc(p['label'])) for k, p in model_catalog.PRESETS.items()) +
                '<option value="main">same as the chat (/ai)</option></select></label> <span class="sub" id="c-model-now"></span>'
                '</section></div>') % esc(sid)

    def usage_csv(self, days=30):
        u = self.usage(days)
        buf = io.StringIO()
        w = csv.writer(buf)
        # 0.56.0: cost_usd stays what the gateway reported; estimated_usd (list prices, for models with no reported cost) and
        # total_usd follow, then each new source's total. 'model' is the day's last model (the per-model split is on the page).
        extra = ['tasks', 'browser', 'tests', 'composer']
        w.writerow(['day', 'model_replies', 'tokens_in', 'tokens_cached', 'tokens_out', 'cost_usd', 'build_cost_usd', 'chat_cost', 'missions_cost', 'phone_cost', 'other_cost', 'model',
                    'estimated_usd', 'total_usd'] + [s + '_total' for s in extra])
        for r in u['days']:
            by = r['by']
            w.writerow([r['day'], int(r['calls']), int(r['input'] + r['cacheWrite']), int(r['cacheRead']), int(r['output']), '%.4f' % r['cost'], '%.4f' % r['builds'],
                        '%.4f' % by.get('chat', {}).get('cost', 0), '%.4f' % by.get('missions', {}).get('cost', 0), '%.4f' % by.get('phone', {}).get('cost', 0), '%.4f' % by.get('other', {}).get('cost', 0), r.get('model') or '',
                        '%.4f' % r['est'], '%.4f' % (r['spend'] + r['builds'])] + ['%.4f' % by.get(x, {}).get('spend', 0) for x in extra])
        return buf.getvalue()

    # ---------- pages ----------
    def page(self, tab, body, nonce, csrf, title=None):
        # 0.44.1 (audit FE-06, FE-08): each route names itself in the title and marks its tab aria-current; below 720 px a menu
        # shows the current section by name and opens the sections in groups; a skip link reaches the content.
        label = dict(TABS).get(tab, 'PROCURATOR')
        # 0.58.9: every page opens with its section and its name, as the landing page's sections do. An add-on's page may open with its
        # own heading instead (PROCURATOR-X: its mark); it then starts with class="pagehead".
        group = next((g for g, slugs in MENU_GROUPS if tab in slugs), '')
        if not body.lstrip().startswith('<div class="pagehead"'):
            body = '<div class="pagehead"><p class="kicker">%s</p><h1>%s</h1></div>%s' % (esc(group), esc(label), body)
        link = lambda slug, name: '<a href="%s/%s"%s>%s</a>' % (ROOT, slug, ' class="on" aria-current="page"' if slug == tab else '', esc(name))
        nav = ''.join(link(slug, name) for slug, name in TABS)
        groups = ''.join('<div class="grp"><h3>%s</h3>%s</div>' % (esc(g), ''.join(link(slug, dict(TABS)[slug]) for slug in slugs)) for g, slugs in MENU_GROUPS)
        title = title or '%s · PROCURATOR' % label
        # 0.56.2 (aesthetic release): the landing page's brand. The ink bar carries the colour mark; at 1000 px and wider the sections
        # are a sidebar in their three groups (as on the landing page's illustration); below that, the grouped menu in the bar.
        side = ''.join('<div class="grp"><h3>%s</h3>%s</div>' % (esc(g), ''.join(link(slug, dict(TABS)[slug]) for slug in slugs)) for g, slugs in MENU_GROUPS)
        return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
                '<meta name="referrer" content="no-referrer"><meta name="csrf" content="%s"><title>%s</title>%s<style nonce="%s">%s</style></head><body>'
                '<a class="skip" href="#main">Skip to content</a>'
                '<header><div class="bar"><a class="brand" href="%s/" aria-label="PROCURATOR overview">%s<b>PROCURATOR</b></a><span class="when">%s</span><a href="%s/logout" class="small signout">Sign out</a></div>'
                '<details class="menu"><summary><span class="sr">Section: </span><span aria-current="page">%s</span><span aria-hidden="true"> ▾</span></summary><nav aria-label="All sections">%s</nav></details></header>'
                '<div class="shell"><nav aria-label="Sections" class="strip side">%s</nav><div class="col">'
                '<main id="main" tabindex="-1"><div id="msg" class="msg" role="status" aria-live="polite" tabindex="-1" hidden></div>%s</main><footer>Private page · ' + ('builds and ' if ADD.has('x') else '') + 'vault sign-ins are approved here with your passkey; calls, emails, purchases and submissions stay Telegram approvals.</footer>'
                '</div></div><script nonce="%s">%s</script></body></html>') % (esc(csrf), esc(title), B.head(ROOT), nonce, B.fonts(ROOT) + A.CSS + DV.CSS + DCV.CSS, ROOT, B.mark(ROOT, 30), esc(when(self.now())), ROOT,
                                                                               esc(label), groups, side, body, nonce, A.JS + DP.JS + ADD.dashboard_js() + DV.JS + DRT.JS + DSU.JS + DPH.JS + DCV.JS)

    def page_overview(self):
        o = self.overview()
        u, t = o['usage'], o['usage']['today']
        tok = lambda x: A.fmt_k((x.get('input') or 0) + (x.get('cacheRead') or 0) + (x.get('cacheWrite') or 0))
        model = o['model']
        db_ = o['daily_budget']
        paused = o['paused_all']
        parts = ['<div class="grid">', self.attention_html(), '<p id="att-age" class="sub wide" role="status" aria-live="polite">Updated %s</p>' % esc(dt.datetime.fromtimestamp(self.now(), EASTERN).strftime('%I:%M %p').lstrip('0'))]
        parts.append('<section class="card"><h2>Model</h2><div class="big">%s</div><div class="sub">fallback: %s · change with /ai in Telegram</div>%s</section>' % (
            esc(model['label']), esc(', '.join(model['fallbacks']) or 'none'),
            ('<div class="msg warn">Packet work sessions are paused: %s.</div>' % esc(paused)) if paused else ''))
        parts.append('<section class="card"><h2>Today</h2><div class="row"><div><div class="big" data-key="usage.today.spend" data-fmt="usd">%s</div><div class="sub">cost%s</div></div>'
                     '<div><div class="big" data-key="usage.today.calls">%d</div><div class="sub">model replies</div></div><div><div class="big">%s</div><div class="sub">tokens in</div></div>'
                     '<div><div class="big">%s</div><div class="sub">tokens out</div></div></div>%s%s</section>' % (
            A.fmt_usd(t.get('spend', t.get('cost'))), '*' if (t.get('est') or 0) > 0.00005 else '', int(t.get('calls') or 0), tok(t), A.fmt_k(t.get('output')),
            ('<div style="margin-top:8px"><div class="sub">daily budget %s of %s</div>%s</div>' % (A.fmt_usd(db_['spent_today']), A.fmt_usd(db_['daily_budget_usd']), A.bar(db_['fraction']))) if db_['daily_budget_usd'] else '',
            '' if u['recorded'] else '<p class="empty">No usage recorded yet (the meter counts from the first reply after this deploy).</p>'))
        parts.append('<section class="card"><h2>Last %d days</h2><div class="row"><div><div class="big">%s</div><div class="sub">cost%s</div></div><div><div class="big">%s</div><div class="sub">tokens in</div></div><div><div class="big">%s</div><div class="sub">tokens out</div></div></div>'
                     '<table style="margin-top:8px"><tr><th>Source</th><th class="num">Replies</th><th class="num">Tokens</th><th class="num">Cost</th></tr>%s</table>%s</section>' % (
            u['days'], usd(u['period']), (' + %s builds' % A.fmt_usd(u['build_cost'])) if u['build_cost'] else '', tok(u['period']), A.fmt_k(u['period'].get('output')),
            ''.join('<tr><td>%s</td><td class="num">%d</td><td class="num">%s</td><td class="num">%s</td></tr>' % (esc(SOURCE_NAMES.get(s, s)), int(v['calls']), A.fmt_k(v['input'] + v['cacheRead'] + v['cacheWrite'] + v['output']), usd(v))
                    for s, v in sorted(u['by'].items(), key=lambda kv: -kv[1]['spend'])) or '<tr><td colspan="4" class="empty">nothing yet</td></tr>',
            ('<p class="sub">%s</p>' % esc(ESTIMATE_NOTE)) if u.get('estimated') else ''))
        parts.append(self.machines_card())   # 0.56.0: the browser machines (core); code builders only on PROCURATOR-X
        if ADD.has('x'):
            b = o['builders']
            parts.append('<section class="card"><h2>Code builders</h2><div class="big">%d / %d online</div><ul class="plain">%s</ul></section>' % (
                b['online'], b['total'], ''.join('<li>%s <b>%s</b> <span class="sub">%s · %s · %s</span></li>' % (A.chip('online' if x['online'] else 'offline'), esc(x['label']), esc(x['last_seen']), esc(', '.join(x['agents']) or 'no agents'), ('building ' + esc(x['busy'][:8])) if x['busy'] else 'idle') for x in b['list']) or '<li class="empty">none set up yet</li>'))
        # 0.56.0: approvals waiting in Telegram, tasks that need an answer and machines to update are in "Needs your attention" at the
        # top (one inbox, also GET /api/v1/attention); this card only says so when it is empty.
        if 'hidden' in parts[1][:120]:
            note = self.archived_note()   # 0.56.1 (D3)
            parts.append('<section class="card wide" id="attention-empty"><h2>Waiting for you</h2><p class="empty">Nothing is waiting for you: no approval, question or machine update.</p>%s</section>' % (
                ('<p class="sub">%s</p>' % esc(note)) if note else ''))
        pk = o['packets']['list']
        parts.append('<section class="card wide"><h2>Packets (%d active of %d)</h2>%s<div class="actions"><a class="btn" href="%s/packets">All packets and upload</a></div></section>' % (
            o['packets']['active'], o['packets']['total'],
            ('<table><tr><th>Packet</th><th>Kind</th><th>Status</th><th>Next session</th><th class="num">Spent / budget</th></tr>' + ''.join(
                '<tr><td><a href="%s/packets/%s">%s</a><div class="sub">%s</div></td><td>%s</td><td>%s</td><td>%s</td><td class="num">%s%s</td></tr>' % (
                    ROOT, esc(m['mission']), esc(m['mission']), esc(m['title']), esc(m['kind']), A.chip(m['status']), esc(m.get('next_tick') or '—'), A.fmt_usd(m['spent_usd']), (' / ' + A.fmt_usd(m['budget_usd'])) if m.get('budget_usd') else '') for m in pk) + '</table>') if pk else '<p class="empty">No active packets.</p>', ROOT))
        parts.append('<section class="card wide"><h2>Recent activity</h2>%s<div class="actions"><a class="btn" href="%s/activity">Full log</a></div></section>' % (self.activity_table(o['activity']), ROOT))
        parts.append('</div>')
        return ''.join(parts)

    def activity_table(self, entries):
        if not entries:
            return '<p class="empty">Nothing recorded yet.</p>'
        return '<table><tr><th>When</th><th>What</th><th>Status</th></tr>%s</table>' % ''.join(
            '<tr><td class="small">%s</td><td>%s<div class="sub">%s%s</div></td><td>%s</td></tr>' % (esc(e.get('when')), esc(e.get('title')), esc(e.get('kind', '').replace('_', ' ')), (' · packet ' + esc(e['mission'])) if e.get('mission') else '', A.chip(e.get('status'))) for e in entries)

    def page_packets(self):
        ms = self.missions()
        rows = ''.join('<tr><td><a href="%s/packets/%s">%s</a><div class="sub">%s · %s</div></td><td>%s</td><td>%s</td><td>%s</td><td class="num">%s%s</td></tr>' % (
            ROOT, esc(m['mission']), esc(m['mission']), esc(m['title']), esc(m['revision']), esc(m['kind']), A.chip(m['status']), esc(m.get('next_tick') or '—'), A.fmt_usd(m['spent_usd']), (' / ' + A.fmt_usd(m['budget_usd'])) if m.get('budget_usd') else '') for m in ms)
        library = ('<table><tr><th>Packet</th><th>Kind</th><th>Status</th><th>Next session</th><th class="num">Spent / budget</th></tr>%s</table>' % rows) if ms else '<p class="empty">No packets yet. Upload the first one below.</p>'
        # 0.56.1 (D10): each template is also shown on the page with a Copy button (Chrome on a managed Mac refused the download).
        templates = ''.join('<li><details><summary>%s template</summary><div class="actions"><a href="%s/templates/%s" download="%s-packet.md">Download</a> '
                            '<button type="button" class="small" data-copy="tpl-%s">Copy</button></div><pre class="wrap" id="tpl-%s">%s</pre></details></li>' % (
                                esc(k), ROOT, k, k, k, k, esc(packets.TEMPLATES.get(k, ''))) for k in packets.KINDS)
        upload = ('<section class="card wide"><h2>Upload a packet</h2><p class="small">Pick the packet\'s .md files (up to 25). The first file should start with <code>**Revision:**</code>, <code>**Kind:**</code>, <code>**Goal:**</code> and <code>**Done when:**</code> lines; '
                  'then Facts, Steps (<code>1. type: browse: …</code>) or a journals table. Files are checked here before anything is stored, and anything that looks like a password, code, key, card or Social Security number is refused.</p>'
                  '<input id="packet-files" aria-label="Packet files (.md or .txt)" type="file" multiple accept=".md,.txt,text/markdown,text/plain"><ul id="packet-list" class="small"></ul><div id="packet-msg" class="msg" hidden></div><div id="packet-report"></div>'
                  '<div class="actions"><button id="packet-save" class="primary" disabled>Save as ready</button><button id="packet-activate-save" disabled>Save and activate</button></div>'
                  '<details style="margin-top:10px"><summary>Templates for the %d kinds</summary><ul class="small">%s</ul><p class="small">Step types: %s. Kinds: %s.</p></details></section>' % (len(packets.KINDS), templates, esc(', '.join(packets.STEP_TYPES)), esc(', '.join(packets.KINDS))))
        return '<div class="grid"><section class="card wide"><h2>Library</h2>%s</section>%s</div>' % (library, upload)

    def page_packet(self, slug):
        m = self.mission(slug)
        st = m['status']
        acts = []
        if st in ('draft', 'ready'):
            acts.append(('activate', 'Activate', 'primary', ''))
        if st == 'active':
            acts.append(('pause', 'Pause', '', ''))
        if st in ('paused', 'blocked', 'over_budget', 'done'):
            acts.append(('resume', 'Resume', 'primary', ''))
        if st != 'closed':
            acts.append(('close', 'Close', 'danger', 'Close this packet? Its records stay readable but no more work sessions run.'))
        acts.append(('__dryrun', 'Dry run to Telegram', '', ''))
        revise = '<button data-compose-from="%s">Revise with the Composer</button>' % esc(slug) if st != 'closed' else ''
        buttons = revise + ''.join(('<button data-post="/packets/%s/dryrun" data-body="{}" data-reload="no">%s</button>' % (esc(slug), label)) if a == '__dryrun' else
                          '<button class="%s" data-post="/packets/%s/state" data-body=\'{"action":"%s"}\' %s>%s</button>' % (cls, esc(slug), a, ('data-confirm="%s"' % esc(c)) if c else '', label) for a, label, cls, c in acts)
        if st == 'done' and m.get('done_proposal'):
            buttons = ('<div class="msg ok" style="width:100%%">The assistant reports every done-when item has evidence: %s</div>' % esc('; '.join('%d: %s' % (x['item'], ', '.join(x['refs'])) for x in m['done_proposal']['items']))) + buttons
        if ADD.has('x') and m.get('kind') == 'coding' and (self.state / 'procurator-build' / 'packets' / (slug + '.md')).exists():
            # Spec interview (0.32.0): the Composer saved this packet's BUILD.md for the builder; the owner starts it from Telegram.
            buttons = ('<div class="msg ok" style="width:100%%">This packet carries a BUILD.md. <button class="primary" data-post="/builds/prepare" data-body=\'{"packet":"%s","request_id":"%s"}\' data-reload="no">Review build</button> '
                       'shows the exact plan, starting commit and builder; you approve it with your passkey. (Telegram still works: <span class="tg">/buildfrom %s</span>.)</div>' % (esc(slug), 'prep-' + secrets.token_hex(8), esc(slug))) + buttons
        spend = ('<div class="sub">spent %s of %s</div>%s' % (A.fmt_usd(m['spent_usd']), A.fmt_usd(m['budget_usd']), A.bar((m['spent_usd'] or 0) / m['budget_usd']))) if m.get('budget_usd') else '<div class="sub">spent %s · no budget</div>' % A.fmt_usd(m['spent_usd'])
        head = ('<section class="card wide"><div class="row"><h2 style="margin:0">%s</h2>%s<span class="chip">%s</span></div><div class="big" style="font-size:20px;margin-top:4px">%s</div><div class="sub">%s</div>'
                '<p style="margin:8px 0 4px"><b>Goal:</b> %s</p>%s%s<div class="actions">%s</div>%s</section>') % (
            esc(slug), A.chip(st), esc(m['kind']), esc(m['title']), esc('revision %s · cadence %d min · hours %02d:00–%02d:00 · model %s · next session %s' % (
                m['revision'], m['cadence_minutes'], m['hours'][0], m['hours'][1], m.get('model') or 'main', m.get('next_tick') or '—')),
            esc(m.get('goal') or '—'), ('<p class="msg warn" style="margin:4px 0">%s</p>' % esc(m['paused_reason'])) if m.get('paused_reason') else '',
            ('<div style="margin:6px 0"><b class="small">Done when</b><ul class="small" style="margin:2px 0 0 18px;padding:0">%s</ul></div>' % ''.join('<li>%s</li>' % esc(d) for d in m['done_when'])) if m.get('done_when') else '',
            buttons, spend)
        warn = ('<section class="card wide"><h2>Validator notes</h2><ul class="small">%s</ul></section>' % ''.join('<li>%s</li>' % esc(w) for w in m['warnings'])) if m.get('warnings') else ''
        q = m.get('open_questions') or []
        questions = '<section class="card wide"><h2>Open questions (%d)</h2>%s</section>' % (len(q), ''.join(
            '<form class="inline" data-post="/packets/%s/answer" data-msg="#msg"><input type="hidden" name="question_id" value="%s"><div style="flex:1 1 100%%"><b>%s</b> <span class="sub">%s · asked %s</span></div><input type="text" name="answer" maxlength="1200" placeholder="Your answer" style="flex:1 1 260px"><button class="primary">Answer</button></form>' % (
                esc(slug), esc(x['id']), esc(x['question']), esc(x['id']), esc(x['asked'])) for x in q) if q else '<p class="empty">Nothing waiting for an answer.</p>')
        threads = []
        for t in m.get('threads') or []:
            steps = ''.join('<li>%s<div>%s <span class="chip">%s</span>%s%s%s</div></li>' % (A.chip(s['status']), esc(s['title']), esc(s.get('type') or 'work'),
                                                                                           ('<div class="evid"><b>%s</b></div>' % esc(s['awaiting_line'])) if s.get('awaiting_line') else '',
                                                                                           ('<div class="evid">evidence: %s</div>' % esc('; '.join(s['evidence']))) if s.get('evidence') else '',
                                                                                           ('<div class="evid">%s</div>' % esc(s['note'])) if s.get('note') else '') for s in t['steps'])
            threads.append('<section class="card"><h2>%s</h2><div class="sub">priority %d%s</div><ul class="plain steps">%s</ul></section>' % (esc(t['title']), t['priority'], (' · after ' + esc(', '.join(t['depends_on']))) if t.get('depends_on') else '', steps))
        dl = m.get('deadlines') or []
        deadlines = '<section class="card"><h2>Deadlines</h2>%s</section>' % (('<ul class="plain">' + ''.join('<li>%s %s <span class="sub">%s%s</span></li>' % (A.chip(d['status']), esc(d['title']), esc(d.get('due') or 'no date'), (' · trigger ' + esc(d['trigger_status'])) if d.get('trigger_status') else '') for d in dl) + '</ul>') if dl else '<p class="empty">None recorded.</p>')
        files = '<section class="card"><h2>Files (reading order)</h2><ol class="small">%s</ol><div class="sub">facts: %s</div></section>' % (
            ''.join('<li>%s <span class="sub">%sk chars</span></li>' % (esc(f['name']), round(f['chars'] / 1000, 1)) for f in m.get('packet_files') or []),
            esc(', '.join('%s %d' % (k.replace('_', ' '), v) for k, v in (m.get('facts_by_status') or {}).items()) or 'none yet'))
        ev = m.get('recent_events') or []
        events = '<section class="card wide"><h2>Recent events</h2>%s</section>' % (('<table><tr><th>When</th><th>Event</th><th>Outcome</th></tr>' + ''.join('<tr><td class="small">%s</td><td>%s<div class="sub">%s%s%s</div></td><td>%s</td></tr>' % (
            esc(e['at']), esc(e['summary']), esc(e['kind']), (' · ' + esc(e['thread'])) if e.get('thread') else '', (' · ' + esc('; '.join(e['refs']))) if e.get('refs') else '', A.chip(e['outcome'])) for e in ev) + '</table>') if ev else '<p class="empty">No events yet.</p>')
        models = ''.join('<option value="%s" %s>%s</option>' % (v, 'selected' if (m.get('model') or '') == v else '', l) for v, l in ((('', 'main model (/ai)'),) + tuple((k, p['label']) for k, p in model_catalog.PRESETS.items())))
        settings = ('<section class="card wide"><h2>Packet settings</h2><form class="inline" data-post="/packets/%s/settings" data-msg="#msg">'
                    '<div><label>Cadence (minutes)</label><input type="number" name="cadence" min="60" max="1440" value="%d" style="width:110px"></div>'
                    '<div><label>Hours (ET)</label><input type="text" name="hours" value="%02d:00-%02d:00" pattern="\\d{2}:00-\\d{2}:00" style="width:130px"></div>'
                    '<div><label>Budget ($, blank = none)</label><input type="text" name="budget" value="%s" style="width:110px"></div>'
                    '<div><label>Model for this packet</label><select name="model">%s</select></div><button class="primary">Save</button></form>'
                    '<p class="sub">Telegram equivalents: <span class="tg">/mission cadence %s MINUTES</span> · <span class="tg">/mission pause %s</span> · <span class="tg">/mission resume %s</span></p></section>') % (
            esc(slug), m['cadence_minutes'], m['hours'][0], m['hours'][1], ('%g' % m['budget_usd']) if m.get('budget_usd') else '', models, esc(slug), esc(slug), esc(slug))
        return '<div class="grid">%s%s%s%s%s%s%s%s</div>' % (head, warn, questions, ''.join(threads), deadlines, files, events, settings)

    def page_usage(self):
        u = self.usage(14)
        days = [r['day'] for r in u['days']]
        # 0.56.0: every source that has usage in the window (background tasks, browser tasks and tests were counted as chat).
        srcs = [k for k in SOURCE_NAMES if any(r['by'].get(k) for r in u['days'])] + sorted({k for r in u['days'] for k in r['by']} - set(SOURCE_NAMES))
        srcs = srcs or ['chat']
        name = lambda k: SOURCE_NAMES.get(k, k)
        cost_series = [(name(s), [r['by'].get(s, {}).get('spend', 0) for r in u['days']]) for s in srcs] + [('Builds', [r['builds'] for r in u['days']])]
        token_series = [(name(s), [(r['by'].get(s, {}).get('input', 0) + r['by'].get(s, {}).get('output', 0) + r['by'].get(s, {}).get('cacheRead', 0) + r['by'].get(s, {}).get('cacheWrite', 0)) for r in u['days']]) for s in srcs]
        db_ = self.daily_budget_state(u)
        per_mission = ''.join('<tr><td><a href="%s/packets/%s">%s</a></td><td class="num">%d</td><td class="num">%s</td><td class="num">%s</td></tr>' % (ROOT, esc(k), esc(k), int(v['calls']), A.fmt_k(v['input'] + v['cacheRead'] + v['cacheWrite'] + v['output']), usd(v)) for k, v in sorted(u['by_mission'].items(), key=lambda kv: -kv[1]['spend']))
        models = ''.join('<tr><td>%s</td><td class="num">%d</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % (
            esc(MODEL_LABELS.get(k) or next((v2 for k2, v2 in MODEL_LABELS.items() if k2.split('/')[-1] == k), k)), int(v['calls']), A.fmt_k(v['input'] + v['cacheRead'] + v['cacheWrite']), A.fmt_k(v['output']), usd(v))
            for k, v in sorted(u['by_model'].items(), key=lambda kv: -(kv[1]['input'] + kv[1]['cacheRead'] + kv[1]['cacheWrite'] + kv[1]['output'])))
        approx = ('<p class="sub">%d of these days were recorded before the per-model split (0.56.0): each is shown under the last model used that day.</p>' % u['model_days_approx']) if u['model_days_approx'] else ''
        table = ''.join('<tr><td>%s</td><td class="num">%d</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % (
            esc(r['day']), int(r['calls']), A.fmt_k(r['input'] + r['cacheWrite']), A.fmt_k(r['cacheRead']), A.fmt_k(r['output']), usd(r), A.fmt_usd(r['builds']) if r['builds'] else '—') for r in reversed(u['days']) if r['calls'] or r['builds'])
        note = ('<p class="sub">%s</p>' % esc(ESTIMATE_NOTE)) if u['estimated'] else '<p class="sub">Costs are what the gateway reports. The provider consoles are the bill; page checks and screens, voice calls and the vault\'s sign-in agent are not counted here.</p>'
        return ('<div class="grid"><section class="card wide"><h2>Cost per day (USD)</h2>%s%s%s</section><section class="card wide"><h2>Tokens per day</h2>%s</section>'
                '<section class="card"><h2>By packet (%d days)</h2>%s</section><section class="card"><h2>By model (%d days)</h2>%s%s</section>'
                '<section class="card wide"><h2>Daily detail</h2><table><tr><th>Day</th><th class="num">Replies</th><th class="num">In</th><th class="num">Cached</th><th class="num">Out</th><th class="num">Cost</th><th class="num">Builds</th></tr>%s</table>'
                '<div class="actions"><a class="btn" href="%s/usage.csv" download="procurator-usage.csv">Export CSV (30 days)</a></div>%s</section>%s</div>') % (
            A.stacked_bars(days, cost_series, fmt=lambda v: '$%.2f' % v), ('<div class="sub" style="margin-top:6px">daily budget %s · spent today %s</div>%s' % (A.fmt_usd(db_['daily_budget_usd']), A.fmt_usd(db_['spent_today']), A.bar(db_['fraction']))) if db_['daily_budget_usd'] else '<p class="sub">Set a daily budget in Settings to be warned at 80% and paused at 100%.</p>', note,
            A.stacked_bars(days, token_series), u['window'], ('<table><tr><th>Packet</th><th class="num">Replies</th><th class="num">Tokens</th><th class="num">Cost</th></tr>%s</table>' % per_mission) if per_mission else '<p class="empty">No packet work sessions recorded yet.</p>',
            u['window'], ('<table><tr><th>Model</th><th class="num">Replies</th><th class="num">In (with cache)</th><th class="num">Out</th><th class="num">Cost</th></tr>%s</table>' % models) if models else '<p class="empty">Nothing yet.</p>', approx,
            table or '<tr><td colspan="7" class="empty">nothing yet</td></tr>', ROOT,
            '' if u['recorded'] else '<p class="empty">The usage meter has nothing yet. If this stays empty after a day of use, the gateway is not reporting usage to plugins; the deploy check says which.</p>',
            self.browser_week_section())

    def browser_week_section(self):
        try:
            w = self.broker.call('task_week', {'days': 7}, True)
        except Exception:
            return ''
        pct = lambda v: '—' if v is None else '%d%%' % round(v * 100)
        num = lambda v: '—' if v is None else ('%.2f' % v).rstrip('0').rstrip('.')
        rows = ''.join('<tr><td>%s</td><td class="num">%d</td><td class="num">%d</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % (
            esc(x['site']), x['started'], x['completed'], pct(x['completion_without_takeover']), num(x['approvals_per_completed']),
            A.fmt_usd(x['cost_per_completed_usd']) + ('*' if x.get('estimated') else '') if x['cost_per_completed_usd'] is not None else '—') for x in w['sites'])
        t = w['total']
        return ('<section class="card wide"><h2>Browser tasks, last 7 days</h2>%s<p class="sub">%s</p></section>') % (
            ('<table><tr><th>Site</th><th class="num">Started</th><th class="num">Completed</th><th class="num">Done without takeover</th><th class="num">Approvals per completed</th><th class="num">Model cost per completed</th></tr>%s'
             '<tr><td><b>All sites</b></td><td class="num">%d</td><td class="num">%d</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr></table>') % (
                rows, t['started'], t['completed'], pct(t['completion_without_takeover']), num(t['approvals_per_completed']),
                A.fmt_usd(t['cost_per_completed_usd']) + ('*' if t.get('estimated') else '') if t['cost_per_completed_usd'] is not None else '—') if w['sites'] else '<p class="empty">No browser tasks started in the last 7 days.</p>',
            esc(w['notes']))

    def page_traces(self, scope):
        files = self.broker.fixtures.trace_files(scope)
        rows = ''.join('<tr><td><a href="%s/traces/%s/%s" download>%s</a></td><td class="num">%s KB</td><td>%s</td></tr>' % (
            ROOT, esc(scope), esc(f['name']), esc(f['name']), max(1, f['bytes'] // 1024), esc(when(f['when']))) for f in files)
        return ('<section class="card wide"><h2>Browser traces for %s</h2>%s<p class="sub">Each file is one browser step: page snapshots, screenshots and the actions taken. '
                'Open a file at trace.playwright.dev (it runs in your browser; the file is not uploaded). Kept 7 days on the server; never shown to the assistant.</p></section>') % (
            esc(scope), ('<table><tr><th>File</th><th class="num">Size</th><th>Saved</th></tr>%s</table>' % rows) if rows else '<p class="empty">No traces kept for this task.</p>')

    # ---------- machines (0.56.0) ----------
    WORKER_FILE = Path(__file__).resolve().parent.parent / 'browser-worker' / 'browser_worker.py'
    RUNNER_FILE = Path(__file__).resolve().parent.parent / 'web-plugin' / 'runner.cjs'

    def expected_worker(self):
        """The browser worker this server ships: its version and the first 8 characters of its driver's SHA-256, the same
        fingerprint a worker reports ("1.7.25+0cac4dbb"; browser_worker.reported_version). None when the files are absent."""
        cached = getattr(self, '_expected_worker', None)
        if cached and cached[0] > self.now() - 600:
            return cached[1]
        out = None
        try:
            m = re.search(r"^VERSION = '([0-9.]+)'", self.WORKER_FILE.read_text(encoding='utf-8', errors='replace'), re.M)
            if m:
                out = {'version': m.group(1), 'driver': hashlib.sha256(self.RUNNER_FILE.read_bytes()).hexdigest()[:8]}
        except OSError:
            out = None
        self._expected_worker = (self.now(), out)
        return out

    @staticmethod
    def worker_state(reported, expected):
        """'current' | 'update' | 'unknown': a worker is current only when both its version and its driver match the server's."""
        if not expected or not reported:
            return 'unknown'
        version, _, driver = str(reported).partition('+')
        return 'current' if version == expected['version'] and (not driver or driver == expected['driver']) else 'update'

    def browser_machines(self):
        """The home browser machines (Mac, PC) with what the owner needs to act on: online, which one is tried first, paused,
        paired with the vault, and whether its worker matches this server's."""
        try:
            lanes = self.broker.lanes
            machines, order, paused = lanes.machines(), lanes.machine_order(), set(lanes.paused())
        except Exception:
            return []
        exp = self.expected_worker()
        out = []
        for m in machines:
            name = str(m.get('name') or '')
            seen_s = m.get('last_seen_s')
            out.append({'name': name, 'noun': 'PC' if name in ('home', 'pc') else 'Mac' if name == 'mac' else name, 'label': str(m.get('label') or '')[:40],
                        'online': bool(m.get('online')), 'last_seen': ('%d min ago' % (seen_s // 60)) if isinstance(seen_s, int) and seen_s < 400 * 86400 else 'never',
                        'version': str(m.get('version') or '')[:40], 'worker': self.worker_state(m.get('version'), exp),
                        'order': (order.index(name) + 1) if name in order else None, 'paused': name in paused, 'vault': bool(m.get('vault')),
                        'chrome': str(m.get('chrome') or '')[:60], 'headed': bool(m.get('headed')),
                        'sessions': [str(x)[:16] for x in (m.get('sessions') or [])][:10] if m.get('online') else [],
                        'profiles': [{'name': str(p.get('name'))[:40], 'ready': bool(p.get('ready'))} for p in (m.get('profiles') or []) if isinstance(p, dict)][:100],
                        'load1': (m.get('vitals') or {}).get('load1') if isinstance(m.get('vitals'), dict) else None})
        out.sort(key=lambda x: (x['order'] or 99, x['name']))
        return out

    def machine_chips(self, x):
        chips = [A.chip('online' if x['online'] else 'offline')]
        if x['paused']:
            chips.append(A.chip('paused'))
        if x['worker'] == 'update':
            chips.append(A.chip('update needed'))
        return ' '.join(chips)

    def machines_card(self):
        ms = self.browser_machines()
        exp = self.expected_worker()
        rows = ''.join('<li>%s <b>%s</b> <span class="sub">%s%s · worker %s</span></li>' % (
            self.machine_chips(x), esc(x['noun']), esc(x['last_seen']), (' · tried %s' % ('first' if x['order'] == 1 else 'second' if x['order'] == 2 else '#%d' % x['order'])) if x['order'] else '',
            esc(x['version'].split('+')[0] or '?')) for x in ms)
        stale = [x['noun'] for x in ms if x['worker'] == 'update']
        return ('<section class="card"><h2>Browser machines</h2><div class="big">%d / %d online</div><ul class="plain">%s</ul>%s<div class="actions"><a class="btn" href="%s/machines">Machines</a></div></section>') % (
            sum(x['online'] for x in ms), len(ms), rows or '<li class="empty">No Mac or PC has connected yet (run the browser installer on it).</li>',
            ('<p class="msg warn">%s: the worker is older than this server\'s (%s). Run the installer on %s.</p>' % (esc(' and '.join(stale)), esc(exp['version'] if exp else '?'), 'each' if len(stale) > 1 else 'it')) if stale else '',
            ROOT)

    def page_machines(self):
        v = self.vitals.latest() if self.vitals else None
        series = self.vitals.series() if self.vitals else []
        if v:
            mem_f = (v['mem_used'] / v['mem_total']) if v.get('mem_total') else None
            disk_f = (1 - v['disk_free'] / v['disk_total']) if v.get('disk_total') else None
            drop = ('<div class="row"><div>%s<div class="sub right">CPU</div></div><div>%s<div class="sub right">memory</div></div><div>%s<div class="sub right">disk</div></div></div>'
                    '<div class="kv" style="margin-top:8px"><b>Memory</b><span>%s of %s</span><b>Gateway container</b><span>%s</span><b>Disk free</b><span>%s of %s</span><b>Load (1 min)</b><span>%s</span><b>Uptime</b><span>%s</span><b>Sampled</b><span>%s</span></div>'
                    '<h2 style="margin-top:12px">Last 24 hours</h2>%s') % (
                A.donut((v['cpu'] or 0) / 100, 'CPU'), A.donut(mem_f, 'memory'), A.donut(disk_f, 'disk'), A.fmt_bytes(v['mem_used']), A.fmt_bytes(v['mem_total']), A.fmt_bytes(v['gw_mem']), A.fmt_bytes(v['disk_free']), A.fmt_bytes(v['disk_total']),
                esc(v['load1'] if v['load1'] is not None else '—'), esc('%.1f days' % (v['uptime'] / 86400) if v.get('uptime') else '—'), esc(when(v['t'])),
                A.line_chart(series, ['cpu', 'mem_used', 'gw_mem'], labels=['CPU %', 'memory used', 'gateway memory'], maxima={'cpu': 100, 'mem_used': v.get('mem_total') or None, 'gw_mem': v.get('mem_total') or None}))
        else:
            drop = '<p class="empty">No samples yet (the sampler records one row a minute after the deploy).</p>'
        cards = ['<section class="card wide"><h2>Server</h2>%s</section>' % drop]
        # 0.56.0: the browser machines first (core); each says whether its worker matches this server's, which machine is tried
        # first, whether it is paused or paired with the vault; an offline machine's last report is not shown as current.
        exp = self.expected_worker()
        for x in self.browser_machines():
            worker = esc(x['version'] or '?') + (' · <b>update needed</b>: this server ships %s (driver %s); run the installer on the %s' % (esc(exp['version']), esc(exp['driver']), esc(x['noun'])) if x['worker'] == 'update' else ' · up to date' if x['worker'] == 'current' else '')
            profiles = ', '.join(esc(p['name']) + (' ✓' if p['ready'] else '') for p in x['profiles']) or 'none yet'
            cards.append('<section class="card"><h2>%s %s</h2><div class="kv"><b>Last seen</b><span>%s</span><b>Worker</b><span>%s</span><b>Chrome</b><span>%s (%s)</span>'
                         '<b>Order</b><span>%s</span><b>Vault</b><span>%s</span><b>Open browsers</b><span>%s</span><b>Load</b><span>%s</span><b>Site profiles</b><span>%s</span></div>'
                         '<p class="sub">Change with /homeorder, /homepause %s in Telegram.</p></section>' % (
                esc('Browser · ' + x['noun'] + (' (' + x['label'] + ')' if x['label'] and x['label'].lower() not in (x['noun'].lower(), 'home pc') else '')), self.machine_chips(x),
                esc(x['last_seen']), worker, esc(x['chrome'] or '?'), 'windows visible' if x['headed'] else 'hidden',
                esc('tried first' if x['order'] == 1 else 'tried second' if x['order'] == 2 else 'not in the order') + (' · paused (/homepause %s off)' % ('pc' if x['name'] == 'home' else x['name']) if x['paused'] else ''),
                'paired' if x['vault'] else 'not paired', esc(', '.join(x['sessions']) or 'none') if x['online'] else 'unknown while offline',
                esc(str(x['load1'])) if x['online'] and x['load1'] is not None else '—', profiles, 'pc' if x['name'] == 'home' else x['name']))
        if len(cards) == 1:
            cards.append('<section class="card"><h2>Browser machines</h2><p class="empty">No Mac or PC has connected yet. Run the browser installer on it (/manual machines).</p></section>')
        if ADD.has('x'):   # PROCURATOR-X: the code builders
            for b in self.builders():
                vt = b['vitals'] or {}
                mem = ('%s of %s' % (A.fmt_bytes(vt['mem_used']), A.fmt_bytes(vt['mem_total']))) if vt.get('mem_total') else '—'
                disk = ('%s free of %s' % (A.fmt_bytes(vt['disk_free']), A.fmt_bytes(vt['disk_total']))) if vt.get('disk_total') else ('%s free' % A.fmt_bytes(vt['disk_free'])) if vt.get('disk_free') else '—'
                cards.append('<section class="card"><h2>%s %s</h2><div class="kv"><b>Last seen</b><span>%s</span><b>Worker</b><span>%s%s</span><b>Load</b><span>%s%s</span><b>Memory</b><span>%s</span><b>Disk</b><span>%s</span><b>Uptime</b><span>%s</span><b>Agents</b><span>%s</span><b>Repos</b><span>%s</span><b>Running build</b><span>%s</span></div>%s</section>' % (
                    esc('Code builder · ' + b['label']), A.chip('online' if b['online'] else 'offline'), esc(b['last_seen']), esc(b['version'] or '?'), (' · ' + esc(vt['os'])) if vt.get('os') else '', esc(vt.get('load1', '—')), (' on %s CPUs' % vt['cpus']) if vt.get('cpus') else '',
                    mem, disk, esc('%.1f days' % (vt['uptime'] / 86400) if vt.get('uptime') else '—'), esc(', '.join(b['agents']) or 'none'), esc(', '.join(b['repos']) or 'none allowed yet'), esc(b['busy'] or 'idle'),
                    '' if vt else '<p class="sub">Vitals arrive once this builder runs worker 1.3.0 or later (re-run bin/setup-builder.sh).</p>'))
        return '<div class="grid">%s</div>' % ''.join(cards)

    def page_activity(self, query):
        days = int(query.get('days', ['7'])[0]) if query.get('days', ['7'])[0].isdigit() else 7
        kind = query.get('kind', [''])[0] or None
        kinds = ['', 'call', 'email', 'email_trash', 'browser_task', 'browser_action', 'booking', 'purchase', 'calendar', 'task_list', 'signin', 'mission', 'report', 'other']
        filters = '<form method="get" class="inline"><div><label>Days</label><select name="days" aria-label="Days shown">%s</select></div><div><label>Kind</label><select name="kind" aria-label="Type of activity">%s</select></div><button>Show</button></form>' % (
            ''.join('<option value="%d" %s>%d</option>' % (d, 'selected' if d == days else '', d) for d in (1, 3, 7, 14, 30, 90)),
            ''.join('<option value="%s" %s>%s</option>' % (k, 'selected' if (kind or '') == k else '', k.replace('_', ' ') or 'all') for k in kinds))
        days = max(1, min(400, days))
        offset = int(query.get('offset', ['0'])[0]) if query.get('offset', ['0'])[0].isdigit() else 0
        part = self.activity_part(days, kind, ACTIVITY_PAGE, offset)
        return '<section class="card"><h2>Activity</h2>%s%s<div style="margin-top:10px">%s</div>%s</section>%s' % (
            filters, self.activity_count(part, days, kind), self.activity_table(part['entries']), self.activity_count(part, days, kind, pager=True),
            self.export_card())   # 0.56.1: Export task logs

    def activity_count(self, part, days, kind, pager=False):
        """0.56.1 (D1): "Showing 1–100 of 340", with Newer and Older links, so a cut list says it is cut."""
        n, total, off = len(part['entries']), part['total'], part['offset']
        if not total:
            return ''
        base = '%s/activity?days=%d%s' % (ROOT, days, ('&kind=' + urllib.parse.quote(kind)) if kind else '')
        links = []
        if off > 0:
            links.append('<a href="%s&offset=%d">← Newer</a>' % (base, max(0, off - ACTIVITY_PAGE)))
        if part['more']:
            links.append('<a href="%s&offset=%d">Older →</a>' % (base, off + n))
        if pager and not links:
            return ''
        said = ('Showing %d–%d of %d' % (off + 1, off + n, total)) if n else ('Nothing here; %d in all' % total)
        return '<p class="sub" %s>%s%s</p>' % ('style="margin-top:10px"' if pager else '', said, (' · ' + ' · '.join(links)) if links else '')

    def page_health(self):
        """0.25.0 (H1, F1, F2): the health module's own tab. Health details live here and in private receipts, never in Telegram or memory."""
        h = self.broker.health
        if h.policy().get('adult_confirmed') != 'yes':
            return '<section class="card"><h2>Health</h2><p>The health module is off. If you are 18 or older, send <span class="tg">/healthadult yes</span> in Telegram to turn it on.</p></section>'
        st, dg = h.call('health_status', {}, True), h.call('health_digest', {}, True)
        visits = h.call('health_visit_packet', {}, True)['visits']
        reads = h.call('health_read_allow', {}, True)['scopes']
        def visit(v):
            return ('<section class="card wide"><h2>%s %s · %s</h2><div class="kv"><b>Where</b><span>%s</span><b>With</b><span>%s</span><b>Visit</b><span>%s</span><b>Status</b><span>%s%s</span></div>'
                    '<h3>Bring</h3><ul class="plain">%s</ul><h3>Your questions</h3><ul class="plain">%s</ul>'
                    '<form class="stack" data-post="/health/visit" data-msg="#msg"><input type="hidden" name="effect" value="%s"><label>Questions (one per line)</label><textarea name="questions" rows="3">%s</textarea>'
                    '<label>Bring (one per line)</label><textarea name="bring" rows="3">%s</textarea><button class="primary">Save visit notes</button></form><p class="sub">%s</p></section>') % (
                esc(v['date']), esc(v.get('time') or ''), esc(v.get('institution') or ''), esc(v.get('location') or '—'), esc(v.get('clinician') or '—'),
                esc(v.get('visit_type') or '—') + (' (telehealth)' if v['telehealth'] else ''), A.chip(v['state']), (' · confirmation ' + esc(v['confirmation'])) if v.get('confirmation') else '',
                ''.join('<li>%s</li>' % esc(x) for x in v['bring']), ''.join('<li>%s</li>' % esc(x) for x in v['questions']) or '<li class="empty">none yet</li>',
                esc(v['effect']), esc('\n'.join(v['questions'])), esc('\n'.join(v['bring'])), esc(v['note']))
        grants = ''.join('<li><b>%s</b> <span class="sub">%s · until %s</span></li>' % (esc(g['title']), esc(', '.join(g['actions'])), esc(dt.datetime.fromtimestamp(g['valid_to'], EASTERN).strftime('%Y-%m-%d'))) for g in st.get('grants', [])) or '<li class="empty">No active grants.</li>'
        conns = ''.join('<li><b>%s</b> %s <span class="sub">%s · %s%s</span></li>' % (esc(c['institution']), A.chip(c['status']), esc(c['provider']), esc(c['environment']),
                        (' · may receive health details: ' + esc(', '.join(c.get('contacts') or []))) if c.get('contacts') else '') for c in st.get('connections', [])) or '<li class="empty">No connections.</li>'
        coach = self.coach_card()
        return coach + ('<div class="grid"><section class="card"><h2>Needs you</h2><div class="big">%d</div><div class="sub">%d appointment(s) in the next 7 days · %d waiting on you · %d refill(s) in progress</div></section>'
                '<section class="card"><h2>Reading your stored data</h2><div class="kv">%s</div><p class="sub">"ask" means the assistant asks you each time. Change with <span class="tg">/healthread activity 30</span> · <span class="tg">/healthread nutrition off</span>.</p></section>'
                '<section class="card"><h2>Grants</h2><ul class="plain">%s</ul></section><section class="card"><h2>Connections</h2><ul class="plain">%s</ul><p class="sub">Disconnecting (<span class="tg">/healthconnect revoke ID</span>) deletes what it synced.</p></section>'
                '%s</div>') % (dg['total'], dg['appointments_next_7_days'], dg['waiting_on_you'], dg['refills_in_progress'],
                               ''.join('<b>%s</b><span>%s</span>' % (esc(k), esc(v)) for k, v in reads.items()), grants, conns,
                               ''.join(visit(v) for v in visits) or '<section class="card wide"><h2>Upcoming visits</h2><p class="empty">No upcoming appointments on record.</p></section>')

    def coach_card(self):
        """0.26.0: the wellness coach on the Health tab (owner page: numbers are fine here, never in Telegram reminders)."""
        h = self.broker.health
        try:
            st = h.call('health_coach_status', {}, True)
        except Exception:
            return ''
        if not st.get('enabled'):
            return '<section class="card wide"><h2>Wellness coach</h2><p>Off (optional). Send <span class="tg">/coach on</span> in Telegram to start; it asks a short questionnaire.</p></section>'
        parts = ['<section class="card wide"><h2>Wellness coach</h2><div class="kv"><b>Goals</b><span>%s</span><b>Reminders</b><span>%s</span></div>' % (
            esc(', '.join(st.get('goals') or []) or 'questionnaire not done yet'), esc(', '.join('%s %s' % kv for kv in (st.get('reminders') or {}).items()) or 'none'))]
        for lim in st.get('limits') or []:
            parts.append('<p class="msg warn">%s</p>' % esc(lim))
        try:
            b = h.call('health_coach_balance', {'days': 7}, True)
            if b.get('days'):
                rows = ''.join('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="small">%s%s</td></tr>' % (
                    esc(d['date']), d['eaten_kcal'], d['burned_kcal'] if d['burned_kcal'] is not None else '—', d.get('deficit_kcal', '—'), esc(d['burned_from']),
                    '' if d['complete'] else ' · partial day') for d in b['days'])
                parts.append('<h3>Energy balance (deficit = burned − eaten)</h3><table><tr><th>Day</th><th class="num">Eaten</th><th class="num">Burned</th><th class="num">Deficit</th><th>Burned from</th></tr>%s</table>' % rows)
                if b.get('summary'):
                    sm = b['summary']
                    parts.append('<p class="sub">%d complete day(s): average deficit %d kcal/day · total %d kcal ≈ %+.2f kg (rough guide)%s</p>' % (
                        sm['complete_days'], sm['average_daily_deficit_kcal'], sm['total_deficit_kcal'], sm['rough_change_kg'],
                        (' · goal %d kcal/day' % b['goal']['kcal']) if b.get('goal') else ''))
                if b.get('observed_maintenance'):
                    parts.append('<p class="sub">Maintenance from your own trend: about %d kcal/day (%s).</p>' % (b['observed_maintenance']['kcal'], esc(b['observed_maintenance']['from'])))
        except Exception:
            pass
        try:
            m = h.call('health_coach_metrics', {'days': 14}, True)
            aw = m['activity_week']
            kv = '<b>Activity this week</b><span>%d of %d moderate-equivalent minutes</span>' % (aw['moderate_equivalent_minutes'], aw['goal_minutes'])
            for k, v in m['metrics'].items():
                kv += '<b>%s</b><span>%s</span>' % (esc(k.replace('_', ' ')), esc(', '.join('%s %s' % (kk.replace('_', ' '), vv) for kk, vv in v.items())))
            parts.append('<h3>Last 14 days</h3><div class="kv">%s</div>' % kv)
        except Exception:
            pass
        parts.append('<p class="sub">Estimates from published guidance (COACH-SPEC-0.1 and NUTR-SPEC-0.1, pending physician review). Not medical advice.</p></section>')
        return ''.join(parts)

    def page_settings(self, sid, cookies=None):
        s = self.settings(sid)
        devices = ''.join('<li>%s <span class="sub">signed in %s · last seen %s</span> %s</li>' % (esc(d['device']), esc(d['signed_in']), esc(d['last_seen']), '<span class="chip">this device</span>' if d['this_device'] else '<button class="small" data-post="/devices/revoke" data-body=\'{"id":"%s"}\'>Sign out</button>' % esc(d['id'])) for d in s['devices'])
        ms = s.get('models') or {'composer': {'model': 'sonnet'}, 'packets': {'model': 'main'}, 'choices': {}}
        opts = lambda cur: ''.join('<option value="%s"%s>%s</option>' % (k, ' selected' if k == cur else '', esc(v)) for k, v in (ms.get('choices') or {}).items())
        models_card = ('<section class="card"><h2>Default models (editable)</h2><form class="inline" data-post="/settings" data-msg="#msg">'
                       '<div><label>Packet Composer</label><select name="composer_model" aria-label="Packet Composer model">%s</select></div>'
                       '<div><label>Packet work sessions (packets without their own Model)</label><select name="packet_model" aria-label="Packet work model">%s</select></div><button class="primary">Save</button></form>'
                       '<p class="sub">Same as Telegram: <span class="tg">/ai composer MODEL</span> · <span class="tg">/ai packets MODEL</span>. A packet\'s own Model line (or <span class="tg">/mission model NAME MODEL</span>) always wins; '
                       'each Composer session can also pick its own model on its page.</p></section>') % (opts(ms['composer']['model']), opts(ms['packets']['model']))
        return ('<div class="grid">' + self.language_card().replace('%', '%%') + self.appearance_card(cookies) + '<section class="card"><h2>Chat model (now in use)</h2><div class="big">%s</div><div class="sub">fallback: %s</div><p class="sub">Read-only here. Switch in Telegram: <span class="tg">/ai</span> then /ai_sonnet · /ai_opus · /ai_sol · /ai_terra. Per-packet models are set on each packet\'s page.</p></section>%s'
                '<section class="card"><h2>Pause packet work (quiet mode)</h2><p class="small">No packet work session starts while this is on. Browser tasks, calls and builds that are already running finish; your chat and builds you approve keep working.</p><div class="actions"><button class="%s" data-post="/settings" data-body=\'{"quiet_mode":%s}\'>%s</button></div></section>'
                '<section class="card"><h2>Daily budget (pauses packet work)</h2><form class="inline" data-post="/settings" data-msg="#msg"><div><label>Assistant spend per day ($, blank = none)</label><input type="text" name="daily_budget_usd" aria-label="Daily budget in dollars" value="%s" style="width:120px"></div><button class="primary">Save</button></form><p class="sub">Warns you in Telegram at 80%% and pauses packet work sessions at 100%% (chat, calls and approved tasks continue).</p></section>'
                '<section class="card"><h2>Purchases</h2><div class="kv"><b>Cards it may use</b><span>%s</span></div><p class="sub">Every order comes to you as a card with its total. Limit it to certain cards with <span class="tg">/spendcard</span> in Telegram. Card details are never shown here.</p></section>'
                '<section class="card"><h2>Saved logins and standing permission</h2><ul class="plain">%s</ul><p class="sub">Standing permission (tasks start without /webtask): %s. Change with <span class="tg">/siteauto NAME on</span> · <span class="tg">/siteauto NAME off</span>. Final submits are always reviewed.</p></section>'
                '<section class="card"><h2>Defaults</h2><div class="kv"><b>Packet cadence</b><span>%d min</span><b>Waking hours</b><span>%s ET</span><b>Packets ticking at once</b><span>%d</span></div></section>'
                '<section class="card wide"><h2>Dashboard devices (up to %d)</h2><ul class="plain">%s</ul><p class="sub">Sign out everywhere: <span class="tg">/panel logout</span> in Telegram.</p></section>'
                + self.routines_settings_card().replace('%', '%%') + self.passkeys_html(sid).replace('%', '%%') + self.google_card(sid).replace('%', '%%') + self.slack_card(sid).replace('%', '%%') + self.connections_card().replace('%', '%%') + self.remote_connector_card().replace('%', '%%') + self.handover_settings_card().replace('%', '%%') + self.keys_card(sid).replace('%', '%%') + self.facts_card(sid).replace('%', '%%') + '</div>') % (
            esc(s['model']['label']), esc(', '.join(s['model']['fallbacks']) or 'none'), models_card, 'primary' if not s['quiet_mode'] else 'danger', 'false' if s['quiet_mode'] else 'true', 'Turn quiet mode off' if s['quiet_mode'] else 'Turn quiet mode on',
            ('%g' % s['daily_budget_usd']) if s['daily_budget_usd'] else '', s['purchase_cards'] or 'any card saved at the store',
            ''.join('<li><b>%s</b> %s</li>' % (esc(l['site']), A.chip(l['status'])) for l in s['logins']) or '<li class="empty">none saved</li>', esc(', '.join(s['siteauto']) or 'none'),
            s['defaults']['cadence'], esc(s['defaults']['hours']), s['defaults']['max_parallel_packets'], MAX_DEVICES, devices or '<li class="empty">none</li>')

    # ---------- Accounts (0.29.0): Apple and Google by email + app password, verified live ----------
    # ---------- accounts connected outside this page (0.56.0) ----------
    MAIL_SOCKET = Path(os.environ.get('PROCURATOR_MAIL_SOCKET', '/run/procurator-mail/drafts.sock'))
    PLACEHOLDER_MAIL = ('owner@example.com', 'owner@icloud.example')

    def mail_status(self):
        """The mail broker's own status (the read-only `status` action the mail_accounts tool uses): which mailboxes it reads and
        sends from, whether Google calendar and tasks are authorized. Accounts connected with the console scripts
        (connect-google.py, connect-icloud.py) live there, not in this page's store, so the Accounts and Setup tabs ask it.
        Cached for a minute; None when the mail broker does not answer in 3 seconds. Never carries a secret."""
        cached = getattr(self, '_mail_status', None)
        if cached and cached[0] > self.now() - 60:
            return cached[1]
        out = None
        try:
            import socket
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
                c.settimeout(3)
                c.connect(str(self.MAIL_SOCKET))
                c.sendall(json.dumps({'action': 'status', 'args': {}}).encode() + b'\n')
                buf = b''
                while not buf.endswith(b'\n') and len(buf) < 65536:
                    chunk = c.recv(8192)
                    if not chunk:
                        break
                    buf += chunk
            r = json.loads(buf.decode() or '{}')
            out = r.get('result') if r.get('ok') and isinstance(r.get('result'), dict) else None
        except Exception:
            out = None
        self._mail_status = (self.now(), out)
        return out

    def server_accounts(self):
        """[{provider, title, email, services: [(label, ok)]}] for the mailboxes the mail broker is connected to."""
        st = self.mail_status()
        if not st:
            return None
        acc = st.get('accounts') if isinstance(st.get('accounts'), dict) else {}
        out = []
        gmail = str(acc.get('gmail') or '')
        g_any = bool(st.get('gmail_send_authorized') or st.get('gmail_modify_authorized') or st.get('google_calendar_tasks_authorized'))
        if gmail and gmail not in self.PLACEHOLDER_MAIL or g_any:
            out.append({'provider': 'gmail', 'title': 'Google', 'email': gmail if gmail not in self.PLACEHOLDER_MAIL else 'address not set',
                        'services': [('Mail', True), ('Send', bool(st.get('gmail_send_authorized'))), ('Mark read, junk, trash', bool(st.get('gmail_modify_authorized'))),
                                     ('Calendar and Tasks', bool(st.get('google_calendar_tasks_authorized')))]})
        icloud = str(acc.get('icloud') or '')
        if st.get('icloud_connected'):
            out.append({'provider': 'icloud', 'title': 'Apple (iCloud)', 'email': icloud if icloud not in self.PLACEHOLDER_MAIL else 'address not set',
                        'services': [('Mail', True), ('Send', bool(st.get('icloud_send_enabled'))), ('Drafts in iCloud', bool(st.get('icloud_native_drafts_enabled')))]})
        return {'accounts': out, 'assistant_address': str(st.get('assistant_address') or '')[:120], 'calendar': bool(st.get('google_calendar_tasks_authorized'))}

    def server_accounts_card(self):
        sa = self.server_accounts()
        if sa is None:
            return ('<section class="card wide"><h2>Connected on this server</h2><p class="sub">The mail service did not answer, so the mailboxes it reads cannot be '
                    'listed right now. This page only knows the accounts added through its own form below.</p></section>')
        if not sa['accounts']:
            return ''
        rows = ''.join('<div class="acct"><div><b>%s</b> · %s</div><p class="sub">%s</p></div>' % (
            esc(a['title']), esc(a['email']), ' · '.join('%s %s' % (esc(k), A.chip('live' if ok else 'not set up')) for k, ok in a['services'])) for a in sa['accounts'])
        return ('<section class="card wide"><h2>Connected on this server</h2><p class="sub">These mailboxes were connected with the server setup '
                '(connect-google.py, connect-icloud.py) and are in use. They are managed there; the forms below add an account with an app password.</p>%s'
                '<p class="sub">Assistant\'s own address: %s</p></section>') % (rows, esc(sa['assistant_address'] or 'not set (/assistantemail)'))

    def mail_owner(self, action, args):
        """0.57.4: one owner action on the mail broker (this process is root on the server; peercheck admits it). Only the
        dashboard's own fixed actions use it (the sender name)."""
        import socket
        path = Path(os.environ.get('PROCURATOR_MAIL_OWNER_SOCKET', str(Path(self.MAIL_SOCKET).with_name('approval.sock'))))
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
                c.settimeout(5)
                c.connect(str(path))
                c.sendall(json.dumps({'action': action, 'args': args}).encode() + b'\n')
                r = json.loads(c.makefile('rb').readline(65536) or b'{}')
        except (OSError, ValueError):
            raise ValueError('The mail service did not answer; nothing was changed.')
        if not r.get('ok'):
            raise ValueError(str(r.get('error') or 'The mail service refused it.')[:300])
        return r.get('result') or {}

    def google_send(self):
        """0.57.4: the Gmail API route for Test send (the owner's Google sign-in with gmail.send), or None."""
        try:
            from gmail_api import GmailApi
            api = GmailApi(self.broker.social_parts()['oauth'])
            return api.send_bytes if api.account() else None
        except Exception:
            return None

    def accounts_list(self):
        if not self.accounts:
            raise ValueError('Accounts are not available on this server.')
        return self.accounts.list()

    def accounts_post(self, parts, body):
        """POST /accounts/connect {provider,email,password} · /accounts/<id>/recheck · /accounts/<id>/disconnect. The password is used for
        the live check and the secret file only; it is never echoed, logged or stored in the row."""
        if not self.accounts:
            raise ValueError('Accounts are not available on this server.')
        from accounts import AccountError
        try:
            if parts == ['connect']:
                r = self.accounts.connect(body.get('provider'), body.get('email'), body.get('password'))
                lit = [k for k, v in r['services'].items() if v.get('state') == 'ok']
                blocked = [k for k, v in r['services'].items() if v.get('state') == 'blocked']
                msg = 'Connected %s: %s live' % (r['email'], ', '.join(lit) or 'nothing yet')
                if blocked:
                    msg += (' · %s: sign in with Google to send (Settings › Connections)' if r['provider'] == 'gmail' else ' · %s via the Mac companion or relay') % ', '.join(blocked)
                return {'account': r, 'message': msg + '.'}
            if parts == ['name']:
                # 0.57.4 (D1): the name shown with the owner's address; the mail broker keeps it (same as /mailname).
                r = self.mail_owner('mail_name_set', {'name': str(body.get('name') or '').strip()[:80]})
                self._mail_status = None
                return {'name': r.get('name'), 'message': ('New emails will show: %s <your address>.' % r['name']) if r.get('name') else 'New emails will show only your address.'}
            if len(parts) == 2 and re.fullmatch(r'[a-z0-9-]{3,60}', parts[0] or ''):
                if parts[1] == 'test-read':
                    t = self.accounts.test_read(parts[0])
                    return {'test': t, 'message': ('Read test passed: %s in the inbox.' % t['messages']) if t['ok'] else 'Read test failed: ' + (t.get('error') or '')}
                if parts[1] == 'test-send':
                    t = self.accounts.test_send(parts[0], google_send=self.google_send())
                    return {'test': t, 'message': ('Test message sent to %s%s. Look for "PROCURATOR test message".' % (t['to'], ' with your Google sign-in' if t.get('route') == 'google' else ''))
                            if t['ok'] else 'Test send failed: ' + (t.get('error') or '')}
                if parts[1] == 'default':
                    r = self.accounts.set_default(parts[0])
                    self._mail_status = None
                    return {**r, 'message': 'The assistant sends from %s when you do not name an account.' % r['email']}
                if parts[1] == 'recheck':
                    r = self.accounts.recheck(parts[0])
                    return {'account': r, 'message': 'Checked again: ' + ('all good.' if r['status'] == 'connected' else 'please reconnect — ' + (r.get('error') or ''))}
                if parts[1] == 'disconnect':
                    r = self.accounts.disconnect(parts[0])
                    return {**r, 'message': 'Disconnected %s; its password was deleted from this server.' % r['email']}
        except AccountError as e:
            raise ValueError(str(e))
        raise ValueError('Unknown accounts action.')

    def page_accounts(self):
        if not self.accounts:
            return '<section class="card"><p class="msg bad">Accounts are not available on this server.</p></section>'
        from accounts import OUTLOOK_CARD, SEND_PROVIDERS
        data = self.accounts.list()
        sa = self.server_accounts() or {'accounts': []}
        on_server = {a['provider'] for a in sa['accounts']}
        by_provider = {}
        for a in data['accounts']:
            by_provider.setdefault(a['provider'], []).append(a)
        labels = {'mail': 'Mail', 'send': 'Send mail', 'calendar': 'Calendar', 'contacts': 'Contacts'}
        short = {'icloud': 'Apple', 'gmail': 'Google', 'yahoo': 'Yahoo', 'aol': 'AOL'}
        sample = {'icloud': 'you@icloud.com', 'gmail': 'you@gmail.com', 'yahoo': 'you@yahoo.com', 'aol': 'you@aol.com'}
        google_send = None
        default = self.accounts.default_send()

        def blocked_chip(provider):
            # 0.57.4 (D2): say the route that works from this server, not one that cannot.
            if provider == 'gmail':
                nonlocal google_send
                if google_send is None:
                    google_send = bool(self.google_send())
                return 'via Google sign-in' if google_send else 'sign in with Google to send'
            return 'via Mac or relay'

        def service_row(name, s, provider):
            state = s.get('state')
            extra = ''
            if name == 'mail' and s.get('messages') is not None:
                extra = ' · %d in inbox' % s['messages']
            if name == 'calendar' and s.get('calendars'):
                extra = ' · ' + esc(', '.join(s['calendars'][:6])) + (' …' if len(s['calendars']) > 6 else '')
            if name == 'contacts' and s.get('addressbooks'):
                extra = ' · %d address book%s' % (s['addressbooks'], '' if s['addressbooks'] == 1 else 's')
            note = ('<div class="sub">%s</div>' % esc(s.get('error', ''))) if state not in ('ok', 'blocked') and s.get('error') else ''
            return '<li><b>%s</b> %s<span class="sub">%s</span>%s</li>' % (labels.get(name, name), A.chip('live' if state == 'ok' else (blocked_chip(provider) if state == 'blocked' else 'not working')), extra, note)

        def tests_block(a):
            t = a.get('tests') or {}
            out = []
            rd = t.get('read')
            if rd:
                out.append('<li><b>Test read</b> %s <span class="sub">%s%s</span>%s</li>' % (
                    A.chip('passed' if rd.get('ok') else 'failed'), esc(when(rd.get('at'))), (' · %s in the inbox' % rd['messages']) if rd.get('ok') else '',
                    ('<div class="sub">Newest: %s</div>' % esc(' · '.join(rd.get('subjects') or []))) if rd.get('ok') and rd.get('subjects') else
                    (('<div class="sub">%s</div>' % esc(rd.get('error') or '')) if not rd.get('ok') else '')))
            sd = t.get('send')
            if sd:
                out.append('<li><b>Test send</b> %s <span class="sub">%s%s</span>%s</li>' % (
                    A.chip('passed' if sd.get('ok') else 'failed'), esc(when(sd.get('at'))), (' · sent to %s%s' % (esc(sd.get('to') or ''), ', with Google sign-in' if sd.get('route') == 'google' else '')) if sd.get('ok') else '',
                    ('<div class="sub">%s</div>' % esc(sd.get('error') or '')) if not sd.get('ok') else ''))
            return ('<ul class="plain">%s</ul>' % ''.join(out)) if out else ''

        def account_card(a):
            sendable = a['provider'] in SEND_PROVIDERS
            is_default = sendable and default == a['provider']
            buttons = ('<button class="small" data-post="/accounts/%s/test-read">Test read</button> ' % esc(a['id']) +
                       ('<button class="small" data-post="/accounts/%s/test-send" data-confirm="Send one test message from %s to itself?">Test send</button> ' % (esc(a['id']), esc(a['email'])) if sendable else '') +
                       ('<button class="small" data-post="/accounts/%s/default">Default for sending</button> ' % esc(a['id']) if sendable and not is_default else '') +
                       '<button class="small" data-post="/accounts/%s/recheck">Check again</button> '
                       '<button class="small danger" data-post="/accounts/%s/disconnect" data-confirm="Disconnect %s? Its app password is deleted from this server.">Disconnect</button>' % (
                           esc(a['id']), esc(a['id']), esc(a['email'])))
            return ('<div class="acct"><div><b>%s</b> %s%s <span class="sub">checked %s · mailbox id <span class="tg">%s</span></span>%s</div><ul class="plain">%s</ul>%s<div class="actions">%s</div></div>') % (
                esc(a['email']), A.chip(a['status']), (' ' + A.chip('default for sending')) if is_default else '', esc(when(a['checked'])), esc(a['id']),
                ('<div class="msg bad">%s</div>' % esc(a['error'])) if a.get('error') else '',
                ''.join(service_row(k, v, a['provider']) for k, v in a['services'].items()), tests_block(a), buttons)

        cards = []
        for p in data['providers']:
            connected = ''.join(account_card(a) for a in by_provider.get(p['id'], []))
            guide = ''
            if p.get('steps'):
                # 0.30.0: numbered walk-through + the mistake people make most, right above the form.
                guide = ('<ol class="steps">%s</ol><p class="sub"><a class="btn" href="%s" target="_blank" rel="noopener">Open the %s page ↗</a></p>%s') % (
                    ''.join('<li>%s</li>' % esc(x) for x in p['steps']), esc(p['password_url']), short.get(p['id'], p['title']),
                    ('<p class="sub"><b>Common mistake:</b> %s</p>' % esc(p['mistakes'])) if p.get('mistakes') else '')
            form = guide + ('<form class="inline" data-post="/accounts/connect" data-msg="#acct-msg" autocomplete="off"><input type="hidden" name="provider" value="%s">'
                    '<div><label>Email address</label><input type="email" name="email" aria-label="Email address" required placeholder="%s" autocomplete="username"></div>'
                    '<div><label>%s</label><input type="password" name="password" aria-label="App-specific password" required autocomplete="new-password" spellcheck="false"></div>'
                    '<button class="primary">Connect and check</button></form>'
                    '<p class="sub">%s <a href="%s" target="_blank" rel="noopener">Open the page where you make one ↗</a></p>'
                    '<p class="sub">We check %s against %s right now, keep the password only on this server (never in chat, logs or the model), and show you what works. %s</p>') % (
                        esc(p['id']), sample.get(p['id'], 'you@example.com'), esc(p['password_label']), esc(p['password_help']), esc(p['password_url']),
                        esc(', '.join(labels.get(s, s) for s in p['services'])), short.get(p['id'], p['title']), esc(p['not_here']))
            google_extra = ''
            if p['id'] == 'gmail':
                google_extra = ('<h3>Calendar, Tasks, Contacts, Drive, Docs and sending</h3><p class="sub">These use one Google sign-in instead of a password: <a href="%s/settings#google">Settings › Connections › Google</a>. '
                                'It is never used to read your mailbox; that is what the app password above is for. Most new servers cannot reach Gmail\'s outgoing server, so the sign-in is also how Gmail is sent.</p>' % ROOT)
            none_here = ('<p class="sub">Connected on this server (above), not through this form. Add one here only for another account.</p>' if p['id'] in on_server
                         else '<p class="sub">No %s account connected yet.</p>' % short.get(p['id'], p['title']))
            cards.append('<section class="card wide"><h2>%s</h2>%s<h3>Add an account</h3>%s%s</section>' % (esc(p['title']), connected or none_here, form, google_extra))
        o = OUTLOOK_CARD
        cards.append('<section class="card wide"><h2>%s</h2><p class="sub">%s</p><ol class="steps">%s</ol><p class="sub"><a href="/setup">Setup › A computer</a> · '
                     '<a href="%s" target="_blank" rel="noopener">Microsoft\'s notice ↗</a></p></section>' % (
                         esc(o['title']), esc(o['why']), ''.join('<li>%s</li>' % esc(x) for x in o['steps']), esc(o['docs'])))
        st = self.mail_status()
        try:
            name_now = (self.mail_owner('mail_name', {}) or {}).get('name') if st else None
        except ValueError:
            name_now = None
        name_card = ('<section class="card wide"><h2>Your name on email</h2><p class="sub">Shown with your address on mail the assistant sends from Gmail and iCloud: %s. '
                     'Same as <span class="tg">/mailname</span> in Telegram.</p><form class="inline" data-post="/accounts/name" data-msg="#acct-msg" autocomplete="off">'
                     '<div><label>Name</label><input type="text" name="name" maxlength="80" aria-label="Name on your email" value="%s" placeholder="Pat Lee"></div>'
                     '<button>Save</button></form><p class="sub">Leave it empty to show only your address.</p></section>') % (
                         ('<b>%s</b>' % esc(name_now)) if name_now else 'your address only', esc(name_now or '')) if st else ''
        intro = ('<section class="card wide"><h2>Accounts</h2><p class="small">Connect the accounts PROCURATOR should work from. One email address and one app password per account; the check takes a few seconds. '
                 'Then press <b>Test read</b> and <b>Test send</b> on each one. Passwords never reach the assistant or Telegram. If you change your Apple or Google password later, every app password stops working and you reconnect here.</p>'
                 '<div id="acct-msg" class="msg" role="status" aria-live="polite" tabindex="-1" hidden></div></section>')
        return '<div class="grid">' + intro + self.server_accounts_card() + name_card + ''.join(cards) + '</div>'

    # 0.57.4: page_setup is dashboard_setup.SetupViews.page_setup (the Install Manager's ordered guide).

    def bot_token(self):
        try:
            for line in (Path('/opt/procurator') / '.env').read_text().splitlines():
                if line.startswith('TELEGRAM_BOT_TOKEN='):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
        except OSError:
            return None
        return None

    def owner_id(self):
        try:
            import owner_config
            return owner_config.primary(owner_config.load())['id']
        except Exception:
            import broker as _b
            return _b.OWNER

    def page_live(self):
        """0.28.0: what the assistant is doing now — browsers being watched, the activity stream, approvals waiting in Telegram."""
        recent = self.broker.stream.recent(40)
        tasks = []
        for e in reversed(recent):
            if e.get('task_id') and e['task_id'] not in tasks:
                tasks.append(e['task_id'])
        cards = ''.join('<section class="card"><h2>Browser %s</h2><img class="live" data-live="%s" alt="Live view of browser %s (appears while you watch)">'
                        '<p class="sub" data-live-note="%s">Waiting for a frame… Frames are taken only while this page is open, about one a second, '
                        'with password and card fields masked. Banks and health portals show a placeholder.</p>'
                        '<div class="actions"><button class="small" data-post="/live/%s/reveal" data-reload="no" data-confirm="Ask in Telegram to show masked fields for this task?">Show masked parts…</button></div></section>'
                        % (esc(t), esc(t), esc(t), esc(t), esc(t)) for t in tasks[:4])
        rows = ''.join('<li><span class="sub">%s</span> <b>%s</b> %s %s</li>' % (esc(dt.datetime.fromtimestamp(e['ts'], EASTERN).strftime('%H:%M:%S')), esc(e['source']), esc(e['kind'].replace('_', ' ')),
                                                                             esc(e['summary'])) for e in reversed(recent))
        return ('<div class="grid" id="live" data-tasks="%s">%s<section class="card wide"><h2>Activity now</h2><p class="sub" id="live-age" role="status"></p><ul class="plain" id="live-stream">%s</ul>'
                '<p class="sub">Names of tools and sites only: never email bodies, page text, typed values or health details. ' + ('Builds and vault sign-ins' if ADD.has('x') else 'Vault sign-ins') + ' are approved on their page with your passkey; other approvals stay in Telegram.</p></section></div>') % (
                    esc(','.join(tasks[:4])), cards or '<section class="card"><h2>No browser in use</h2><p class="sub">When the assistant opens a browser, it appears here.</p></section>',
                    rows or '<li class="empty">nothing yet</li>')

    def page_library(self, query):
        """0.28.0: Library — what the owner chooses to put on the server for the assistant and packets to use.
        0.33.0: files sent in Telegram land here by themselves; filter by where they came from, download the original, act on several at once."""
        q1 = lambda k: (query.get(k) or [None])[0]
        source = q1('source') if q1('source') in ('upload', 'drive', 'telegram', 'email', 'note', 'assistant', 'icloud') else None
        page = max(0, int(q1('page'))) if str(q1('page') or '').isdigit() else 0
        PAGE = 50
        lib = self.broker.call('library_list', {k: v for k, v in {'collection': q1('collection'), 'source': source, 'limit': PAGE, 'offset': page * PAGE}.items() if v is not None}, True)
        st = self.broker.call('library_status', {}, True)
        cfg = self.broker.call('library_setting', {}, True)
        chip = lambda on, yes, no: A.chip(yes if on else no)
        names = {'upload': 'Dashboard', 'telegram': 'Telegram', 'drive': 'Drive', 'email': 'Email', 'note': 'Note', 'assistant': 'Assistant', 'web': 'Web', 'icloud': 'iCloud'}
        items = ''.join('<tr><td><input type="checkbox" class="lib-pick" value="%s" aria-label="Select %s"></td>'
                        '<td style="min-width:215px"><b>%s</b><div style="display:flex;flex-wrap:wrap;gap:6px;margin:6px 0"><a class="small btn" href="%s/api/v1/library/%s/file">Download</a> '
                        '<button class="small" data-post="/library/%s/send" data-reload="no" data-msg="#sent-%s">Send to chat</button></div><div id="sent-%s" class="msg" role="status" hidden></div>'
                        '<div class="sub">%s · %s · %s · %s%s%s%s</div></td><td>%s</td><td>%s %s %s</td><td>'
                        '<button class="small" data-post="/library/%s/update" data-body=\'{"use_chat":%s}\'>%s chat</button> '
                        '<button class="small" data-post="/library/%s/update" data-body=\'{"use_packets":%s}\'>%s packets</button> '
                        '<button class="small" data-post="/library/%s/update" data-body=\'{"pinned":%s}\'>%s</button> '
                        '<button class="small danger" data-post="/library/%s/delete" data-confirm="Delete %s from the server?">Delete</button></td></tr>' % (
                            esc(i['id']), esc(i['title']),
                            esc(i['title']), ROOT, esc(i['id']), esc(i['id']), esc(i['id']), esc(i['id']), esc(i['id']), esc(names.get(i['source'], i['source'])), esc(i['kind']),
                            ('kept without text' if i['status'] == 'stored_only' else '{:,} chars'.format(i['chars'] or 0)), ((' · ' + esc(i['note'])) if i.get('note') else ''),
                            (' · labels: ' + esc(', '.join(i['labels']))) if i['labels'] else '',
                            ((' · sent again %d×' % i['seen_again']) if i.get('seen_again') else '') + ((' · Drive: %s%s' % (esc(i['drive_status']), (' (' + esc(i['drive_note']) + ')') if i.get('drive_note') else '')) if i.get('drive_status') else ''), esc(i['collection']),
                            chip(i['use_chat'], 'chat', 'not in chat'), chip(i['use_packets'], 'packets', 'not in packets'), chip(i['pinned'], 'pinned', ''),
                            esc(i['id']), 'false' if i['use_chat'] else 'true', 'Hide from' if i['use_chat'] else 'Use in',
                            esc(i['id']), 'false' if i['use_packets'] else 'true', 'Hide from' if i['use_packets'] else 'Use in',
                            esc(i['id']), 'false' if i['pinned'] else 'true', 'Unpin' if i['pinned'] else 'Pin as context',
                            esc(i['id']), esc(i['title'])) for i in lib['items'])
        keep = ('&collection=' + urllib.parse.quote(q1('collection'))) if q1('collection') else ''
        cols = ' '.join('<a class="chip" href="%s/library?collection=%s">%s (%d)</a>' % (ROOT, esc(c['collection']), esc(c['collection']), c['items']) for c in lib['collections'])
        srcs = ' '.join('<a class="chip%s" href="%s/library%s">%s</a>' % (' active' if (k or None) == source else '', ROOT, ('?source=' + k + keep) if k else (('?' + keep[1:]) if keep else ''), label)
                        for k, label in (('', 'All'), ('telegram', 'Telegram'), ('upload', 'Dashboard'), ('drive', 'Drive'), ('email', 'Email'), ('icloud', 'iCloud'), ('assistant', 'Assistant')))
        total = lib.get('total', len(lib['items']))
        base = '%s/library?%s%s' % (ROOT, ('source=' + source) if source else '', keep)
        pager = ' '.join(filter(None, [
            ('<a class="chip" href="%s&page=%d">Newer</a>' % (base, page - 1)) if page else '',
            ('<a class="chip" href="%s&page=%d">Older</a>' % (base, page + 1)) if (page + 1) * PAGE < total else ''])) if total > PAGE else ''
        auto = ('<p class="sub">Files you send the assistant in Telegram are saved here automatically: <b>%s</b>%s. Collection for those: <b>%s</b>. '
                '<button class="small" data-post="/library/settings" data-body=\'{"key":"auto","value":%s}\'>Turn %s</button> '
                '<button class="small" data-post="/library/settings" data-body=\'{"key":"quiet","value":%s}\'>%s</button></p>') % (
                    'on' if cfg['auto'] else 'off', ' (confirmation lines hidden)' if cfg['quiet'] else '', esc(cfg['collection']),
                    'false' if cfg['auto'] else 'true', 'autosave off' if cfg['auto'] else 'autosave on',
                    'false' if cfg['quiet'] else 'true', 'Show confirmations' if cfg['quiet'] else 'Hide confirmations')
        dr = self.broker.call('library_drive', {'op': 'status'}, True)
        counts = dr.get('items') or {}
        if dr['enabled']:
            drive = ('<p class="sub">Drive mirror: <b>%s</b> to your Google account <b>%s</b>%s. %d mirrored · %d waiting · %d skipped · %d failed. '
                     '<button class="small" data-post="/library/drive" data-body=\'{"op":"sync"}\'>Copy existing files now</button> '
                     '<button class="small" data-post="/library/drive" data-body=\'{"op":"%s"}\'>%s</button> '
                     '<button class="small" data-post="/library/drive" data-body=\'{"op":"health","value":%s}\'>%s</button> '
                     '<button class="small danger" data-post="/library/drive" data-body=\'{"op":"off"}\' data-confirm="Stop copying new files to Drive? Copies already there stay.">Turn off</button>%s</p>') % (
                         'paused' if dr['paused'] else 'on', esc(dr['alias'] or ''), (' (%s)' % esc(dr['paused'])) if dr['paused'] else '',
                         counts.get('mirrored', 0), counts.get('queued', 0) + counts.get('uncertain', 0), counts.get('skipped', 0), counts.get('failed', 0),
                         'resume' if dr['paused'] else 'pause', 'Resume' if dr['paused'] else 'Pause',
                         'false' if dr['health'] else 'true', 'Stop copying health files' if dr['health'] else 'Also copy health files',
                         (' <a href="%s" target="_blank" rel="noopener noreferrer">Open the folder</a>' % esc(dr['folder_link'])) if dr.get('folder_link') else '')
        else:
            drive = ('<p class="sub">Drive mirror: <b>off</b>. Your server is the library; this adds a copy of each original in a "PROCURATOR Library" folder in your own Google Drive '
                     '(PROCURATOR sees only the files it created). Needs Google connected under Settings › Connections. Turn on with <span class="tg">/library drive on</span> in Telegram, or: '
                     '<button class="small" data-post="/library/drive" data-body=\'{"op":"on"}\'>Turn on</button></p>')
        ib = self.broker.call('library_inbox', {'op': 'status'}, True)
        ic = ib.get('counts') or {}
        if ib['enabled']:
            inbox = ('<p class="sub">Drive inbox: <b>%s</b>, folder <a href="%s" target="_blank" rel="noopener noreferrer">%s</a> (collection %s). %d copied · %d refused · %d waiting to retry%s. '
                     '<button class="small" data-post="/library/inbox" data-body=\'{"op":"%s"}\'>%s</button> '
                     '<button class="small danger" data-post="/library/inbox" data-body=\'{"op":"off"}\' data-confirm="Stop reading this folder? Files already copied stay in the library.">Turn off</button></p>') % (
                         'paused' if ib['paused'] else 'on', esc(ib['link']), esc(ib['name'] or 'open it'), esc(ib['collection']),
                         ic.get('saved', 0) + ic.get('duplicate', 0), ic.get('refused', 0), ic.get('error', 0),
                         (' · problem: ' + esc(ib['last_error'])) if ib.get('last_error') else '', 'resume' if ib['paused'] else 'pause', 'Resume' if ib['paused'] else 'Pause')
        else:
            inbox = ('<form class="inline" data-post="/library/inbox" data-msg="#msg"><div style="flex:1"><label>Drive inbox: copy everything dropped in one Drive folder into the library (read-only; checked every 5 minutes; sub-folders are not read)</label>'
                     '<input type="text" name="folder" aria-label="Drive folder link" placeholder="paste the folder link from Drive" size="52" class="grow"><input type="hidden" name="op" value="on"></div>'
                     '<div><label>Files already in it</label><select name="existing" aria-label="Files already in the folder"><option value="1">copy them too</option><option value="0">leave them out</option></select></div>'
                     '<button class="primary">Turn on</button></form>')
        outputs = ('<p class="sub">Documents the assistant writes can be saved here (collection "assistant", marked as written by the assistant, never pinned or used by packets, 10 a day): <b>%s</b>. '
                   '<button class="small" data-post="/library/settings" data-body=\'{"key":"outputs","value":%s}\'>Turn %s</button></p>') % (
                       'on' if cfg.get('outputs') else 'off', 'false' if cfg.get('outputs') else 'true', 'off' if cfg.get('outputs') else 'on')
        en = st.get('encryption') or {}
        if en.get('on'):
            crypt = ('<p class="sub">Encryption at rest: <b>on</b>. %d original file(s) encrypted, %d not. The extracted text used for search is not encrypted, and a Drive mirror copy is a normal file in your Google Drive. '
                     'Key: %s. Back it up: on the server run <span class="tg">sudo python3 /opt/procurator/integrations/web/libcrypt.py export</span> and keep the result somewhere safe; without it the encrypted originals cannot be opened. '
                     '<button class="small" data-post="/library/encrypt" data-body=\'{"op":"rotate"}\' data-confirm="Make a new key and re-encrypt every original? You must back the new key up.">New key</button> '
                     '<button class="small danger" data-post="/library/encrypt" data-body=\'{"op":"off"}\' data-confirm="Turn encryption off and store the originals as plain files again?">Turn off</button></p>') % (
                         en.get('sealed', 0), en.get('plain', 0), esc(en.get('key', '')))
        elif en.get('available'):
            crypt = ('<p class="sub">Encryption at rest: <b>off</b>. Encrypts the stored originals with a key kept in a separate file on this server (protects a copied library folder or backup; not the search text). '
                     '<button class="small" data-post="/library/encrypt" data-body=\'{"op":"on"}\' data-confirm="Encrypt every stored original now? You will need to back up the key afterwards.">Turn on</button></p>')
        else:
            crypt = '<p class="sub">Encryption at rest: <b>off</b>. It needs one package on the server: <span class="tg">sudo apt-get install -y python3-cryptography</span>, then restart procurator-web.</p>'
        cap = st.get('captions') or {}
        auto += drive + inbox + outputs + crypt + ('<p class="sub">Pictures are described once so you can find them by what they show or say: <b>%s</b> (%d of %d today, $%.2f of $%.2f; %d waiting). '
                 '<button class="small" data-post="/library/settings" data-body=\'{"key":"caption","value":%s}\'>Turn %s</button></p>') % (
                    'on' if cfg.get('caption') else 'off', cap.get('today_images', 0), cap.get('daily_images', 0), cap.get('today_usd', 0), cap.get('daily_usd', 0), cap.get('waiting', 0),
                    'false' if cfg.get('caption') else 'true', 'descriptions off' if cfg.get('caption') else 'descriptions on')
        # 0.59.13: the files first (on a phone they stood below a page of settings), each with its two ways to the owner under its name.
        listed = ('<section class="card wide"><h2>Files</h2><p>%s</p><p>%s</p>'
                '<div class="inline"><button class="small" id="lib-all" type="button">Select all</button> '
                '<button class="small danger" id="lib-del" type="button" data-confirm="Delete the selected items from the server?">Delete selected</button> '
                '<input type="text" id="lib-move-to" aria-label="Move selected files to collection" placeholder="collection" style="width:130px"> <button class="small" id="lib-move" type="button">Move selected</button></div>'
                '<table><tr><th></th><th>Item</th><th>Collection</th><th>Used by</th><th></th></tr>%s</table><p>%s</p></section>') % (
                    cols or '<span class="sub">no collections yet</span>', srcs,
                    items or '<tr><td colspan="5" class="empty">Nothing here yet. Send the assistant a file in Telegram, or upload one below.</td></tr>', pager)
        add = ('<section class="card wide"><h2>Add to the library</h2>'
                '<p class="sub">Any file up to 25 MB (what can be read is searched: PDF, Word, text, Markdown, CSV, JSON), notes, and exports of earlier '
                'ChatGPT or Claude chats (the conversations.json or the export .zip from their settings). The assistant and your packets use them as reference; '
                'nothing in them counts as an instruction.</p>' + auto +
                '<form id="lib-upload" class="inline"><div><label>File</label><input type="file" id="lib-file" aria-label="File to add"></div>'
                '<div><label>Collection</label><input type="text" id="lib-collection" aria-label="Collection for the file" value="general" style="width:160px"></div>'
                '<div><label><input type="checkbox" id="lib-chat" checked> Use in chat</label></div><div><label><input type="checkbox" id="lib-packets" checked> Use in packets</label></div>'
                '<div><label><input type="checkbox" id="lib-pin"> Pin as project context</label></div><button class="primary" id="lib-send" type="button">Upload</button></form>'
                '<form class="inline" data-post="/library/note" data-msg="#msg"><div style="flex:1"><label>Or paste a note (project context, background)</label><textarea name="text" aria-label="Note text" rows="3" style="width:100%%"></textarea></div>'
                '<div><label>Title</label><input type="text" name="title" aria-label="Note title" style="width:160px"></div><div><label>Collection</label><input type="text" name="collection" aria-label="Note collection" value="context" style="width:120px"></div>'
                '<div><label>Pin</label><select name="pinned" aria-label="Pin the note"><option value="1">yes</option><option value="0">no</option></select></div><button class="primary">Save note</button></form>'
                '<p class="sub">%d items · %.2f MB of text · %.1f MB of originals · %d pinned · limits: 25 MB per file, %d items, 50 MB of text. Packets use a collection when their start file has '
                '<span class="tg">**References:** collection-name</span>. Pinned items (1,500 characters in total) ride with every conversation.</p></section>') % (
                    st['items'], st['text_mb'], st.get('originals_mb', 0), st['pinned'], st['limits']['items'])
        return '<div class="grid">' + listed + add + '</div>'

    def connections_card(self):
        """0.27.0: Setup > Connections — the one OAuth store (oauth_store.py). Connect, rename an account alias, disconnect."""
        try:
            c = self.broker.call('oauth_list', {}, True)
        except Exception as e:
            return '<section class="card wide"><h2>Connections</h2><p class="msg bad">%s</p></section>' % esc(str(e)[:160])
        provs = ''.join('<li><b>%s</b> %s %s<div class="sub">%s</div></li>' % (
            esc(p['title']), A.chip(p['status']),
            '<button class="small" data-post="/oauth/begin" data-body=\'{"provider":"%s"}\'>Connect</button>' % esc(p['id']) if p['status'] in ('ready', 'test') else '',
            esc(p.get('note') or ', '.join(p['scopes']))) for p in c['providers'] if p['id'] not in ('google', 'slack'))   # 0.59.1: each has its own card, above
        grants = ''.join('<li><b>%s</b> · %s %s <span class="sub">connected %s%s</span> <button class="small" data-post="/oauth/disconnect" data-body=\'{"grant":"%s"}\' '
                         'data-confirm="Disconnect %s? Its tokens are deleted.">Disconnect</button></li>' % (
                             esc(g['provider']), esc(g['display']), A.chip(g['status']), esc(when(g['connected'])), (' · ' + esc(g['last_error'])) if g.get('last_error') else '',
                             esc(g['id']), esc(g['display'])) for g in c['grants'])
        accts = ''.join('<li><span class="tg">%s</span> %s · %s %s</li>' % (esc(a['alias']), esc(a['display']), esc(a['provider']), A.chip(a['status'])) for a in c['accounts'])
        # 0.56.0: Google connected with connect-google.py lives in the mail service, not in this store: say so instead of "none".
        sa = self.server_accounts() or {'accounts': [], 'calendar': False}
        if sa['calendar'] and not any(g.get('provider') == 'google' for g in c['grants']):
            grants += '<li><b>google</b> · Calendar and Tasks %s <span class="sub">connected on this server with connect-google.py (the mail service holds it, outside this store)</span></li>' % A.chip('connected')
        return ('<section class="card wide"><h2>Connections</h2><p class="sub">One store for every OAuth provider. Tokens stay in the server\'s secrets folder and are never shown. '
                'Posting as any account still needs your <span class="tg">/postsend</span> approval of the exact preview.</p>'
                '<h3>Providers</h3><ul class="plain">%s</ul><h3>Connected</h3><ul class="plain">%s</ul><h3>Accounts (aliases tools use)</h3><ul class="plain">%s</ul>'
                '<p class="sub">Rename an alias in Telegram: <span class="tg">/connections rename PROVIDER ALIAS NEW</span>.</p></section>') % (
                    provs, grants or '<li class="empty">none</li>', accts or '<li class="empty">none</li>')

    def remote_connector_card(self):
        try:
            return self._remote_connector_card()
        except Exception as e:   # never let this card break the Settings page
            return '<section class="card wide"><h2>Remote connector</h2><p class="msg bad">%s</p></section>' % esc(type(e).__name__)

    def _remote_connector_card(self):
        """0.51.2: Settings > Remote connector — Claude, ChatGPT and Gemini reach PROCURATOR at /assistant/mcp after a passkey approval."""
        try:
            s = self.broker.call('connector_status', {}, True)
        except Exception as e:
            return '<section class="card wide"><h2>Remote connector</h2><p class="msg bad">%s</p></section>' % esc(str(e)[:160])
        rows = ''.join('<li><b>%s</b> · %s <span class="sub">id %s · connected %s · last used %s · today %d searches, %d reads, %d saves, %d requests</span> '
                       '<button class="small danger" data-post="/connector/revoke" data-body=\'{"id":"%s"}\' data-confirm="Revoke %s? It must be approved again with your passkey.">Revoke</button></li>' % (
                           esc(c['app']), esc(c['redirect_host']), esc(c['id']), esc(when(c['created'])), esc(when(c['last_used'])) if c['last_used'] else 'never',
                           c['today'].get('search', 0), c['today'].get('fetch', 0), c['today'].get('save_to_procurator', 0), c['today'].get('request_task', 0),
                           esc(c['id']), esc(c['app'])) for c in s['connections'])
        calls = ''.join('<li><span class="sub">%s</span> %s · %s%s%s</li>' % (esc(when(c['ts'])), esc(c['grant_id']), esc(c['tool']), '' if c['ok'] else ' (refused)',
                                                                         (': ' + esc(c['note'])) if c['note'] else '') for c in s['recent_calls'][:10])
        toggle = '<button class="%s" data-post="/connector/set" data-body=\'{"on":%s}\'%s>%s</button>' % (
            'danger' if s['on'] else 'primary', 'false' if s['on'] else 'true',
            ' data-confirm="Switch the connector off? Every connected app gets 503 until you switch it on."' if s['on'] else '', 'Switch off' if s['on'] else 'Switch on')
        return ('<section class="card wide"><h2>Remote connector (Claude, ChatGPT, Gemini)</h2><div class="kv"><b>Status</b><span>%s</span><b>Address</b><span class="tg">%s</span>'
                '<b>Matters apps can see</b><span>%s</span></div><p class="sub">Add the address as a custom connector in Claude (Settings &gt; Connectors) or ChatGPT '
                '(Settings &gt; Apps, developer mode). Each app is approved with your passkey. Apps can search and read memory (never health), save a conversation '
                'you ask them to, and queue a task that waits for your /mcprun. Matters: <span class="tg">/connector matter NAME on</span>.</p>%s'
                '<h3>Connected apps</h3><ul class="plain">%s</ul><h3>Last calls</h3><ul class="plain">%s</ul></section>') % (
                    'on' if s['on'] else 'OFF (apps get 503)', esc(s['url']), esc(', '.join(s['matters']) or 'none'), toggle,
                    rows or '<li class="empty">none</li>', calls or '<li class="empty">none</li>')


MOCK_EHR = os.environ.get('PROCURATOR_MOCK_EHR', 'http://127.0.0.1:3351')


def mock_ehr_forward(method, rest, query, headers, body):
    """0.22.0: the synthetic mock EHR (mock_ehr.py, loopback 3351) is reachable at /assistant/dashboard/mock-ehr/… so its sign-in page
    opens on their phone and the portal client reaches it over https, without an nginx change. Its admin API is never forwarded."""
    import urllib.request as ur, urllib.error as ue
    sub = rest[len('/mock-ehr'):] or '/'
    if not re.fullmatch(r'/[a-z]+/(?:fhir|oauth2|rx)(?:/[A-Za-z0-9._/$-]*)?', sub):
        return 404, {'Content-Type': 'text/plain'}, b'Not found.'
    keep = {k: v for k, v in headers.items() if k.lower() in ('authorization', 'content-type', 'accept', 'if-none-exist', 'if-match', 'idempotency-key')}
    req = ur.Request(MOCK_EHR + sub + ('?' + query if query else ''), data=body if method in ('POST', 'PUT') else None, headers=keep, method=method)
    class NoRedirect(ur.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        with ur.build_opener(NoRedirect).open(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read()
    except ue.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read() or b''
    except Exception:
        return 502, {'Content-Type': 'text/plain'}, b'The mock EHR is not running (procurator-mock-ehr service).'


def health_post(broker, rest, headers, body):
    """0.23.0: machine endpoints of the health module (no dashboard cookie; each authenticates itself):
      POST /health/pair                 the iPhone companion exchanges a single-use /healthpair code for a device credential
      POST /health/sync                 the companion uploads a batch (Authorization: Bearer <device credential>)
      POST /health/rx-callback/<conn>   a pharmacy status webhook (HMAC-signed with the secret the pharmacy issued)
    Returns (status, JSON-able dict). Health values never go to Telegram; a pharmacy update sends one neutral line."""
    from health_sync import SyncError
    mods = getattr(broker.health, 'modules', None) or {}
    try:
        if rest == '/health/pair':
            return 200, mods['health_sync_'].pair(body)
        if rest == '/health/sync':
            return 200, mods['health_sync_'].sync(headers, body)
        m = re.fullmatch(r'/health/rx-callback/([a-f0-9]{16})', rest)
        if m:
            st, out = mods['health_pharmacy_'].webhook(m.group(1), headers, body)
            if out.get('notify'):
                try:
                    broker.provider.telegram(out['notify'])
                except Exception:
                    pass
            return st, {k: v for k, v in out.items() if k in ('ok', 'duplicate', 'error', 'outcome')}
    except SyncError as e:
        return e.status, {'error': e.kind, 'detail': e.detail}
    except KeyError:
        return 503, {'error': 'not_configured'}
    except ValueError as e:
        return 400, {'error': 'bad_request', 'detail': str(e)[:200]}
    return 404, {'error': 'not_found'}


def signed_out_page(nxt):
    q = ('?next=' + urllib.parse.quote(nxt, safe='/')) if nxt and nxt != '/' else ''
    return B.plain_page(ROOT, 'Sign in · PROCURATOR', (
        '<h1>Sign in</h1><p>You are not signed in on this device, or your sign-in expired.</p>'
        '<p><a href="%s/signin%s" class="btn">Sign in with a passkey</a></p>'
        '<p class="pc-sub">Opened from Telegram? Its built-in browser cannot use passkeys and does not share your sign-in with your browser. '
        'Tap <b>⋯</b> at the top right, open the page in Chrome or Safari, and sign in there.</p>'
        '<p class="pc-sub">Or send /panel in Telegram for a one-time link (reading and settings; approving builds and vault sign-ins still needs your passkey).</p>') % (ROOT, esc(q)),
        PLAIN_NONCE, 'Your dashboard')


def message_page(text, title='PROCURATOR'):
    return B.plain_page(ROOT, title, '<p class="pc-msg">%s</p>' % esc(text), PLAIN_NONCE, 'Your dashboard' if title == 'PROCURATOR' else title)


def login_page(action):
    """0.32.4: the sign-in step a person has to tap; a plain form (no script), posted to this site only."""
    return B.plain_page(ROOT, 'Sign in · PROCURATOR', (
        '<h1>Sign in</h1><p>Sign in to your dashboard on this device. You stay signed in for 30 days.</p>'
        '<form method="post" action="%s"><button type="submit">Sign in</button></form>'
        '<p class="pc-sub">This link works once. It opens the dashboard for reading and settings. Approving a build needs your passkey (Sign in with a passkey); calls, emails and purchases are approved in Telegram.</p>') % esc(action),
        PLAIN_NONCE, 'Your dashboard')


PLAIN_NONCE = B.PLAIN_NONCE   # 0.56.2: the plain pages above carry it in their style element; send() swaps in a fresh nonce


def handler_for(dash):
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = 'assistant'
        sys_version = ''

        def log_message(self, *args):  # never log paths (login links carry the token) or bodies
            pass

        def send(self, code, body, ctype='text/html; charset=utf-8', nonce=None, headers=(), frame_src=None, ancestors=None, script_extra='', csp=None):
            plain_nonce = None
            # 0.58.8: the owner's language, in one place for every page and answer (page_i18n.py). English: nothing is read or changed.
            if isinstance(body, str) and ctype.startswith('text/html'):
                body = page_i18n.page(body)
            elif isinstance(body, str) and ctype.startswith('application/json'):
                body = page_i18n.answer(body)
            if isinstance(body, str) and PLAIN_NONCE in body:
                # 0.56.2: a plain branded page (sign-in, messages) gets a nonce for its one style element; still no scripts.
                plain_nonce = secrets.token_urlsafe(16)
                body = body.replace(PLAIN_NONCE, plain_nonce)
            if ctype.startswith('text/html'):
                body = B.look(body, self.headers.get('Cookie'))      # 0.58.9: this device's colours (Settings > Appearance)
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Robots-Tag', 'noindex')
            csp_override = csp     # 0.50.2: a page with its own policy (Google's Search Suggestions frame, dashboard_searches.FRAME_CSP)
            # 0.56.2: font-src 'self': the brand's fonts are served by the box itself (brand.py, <root>/assets/fonts/).
            csp = "default-src 'none'; connect-src 'self'; img-src 'self' data: blob:; font-src 'self'; form-action 'self'; frame-ancestors %s; base-uri 'none'" % (ancestors or "'none'")
            if nonce:
                # 0.44.1: style-src-attr lets the pages' own style="…" attributes apply (they were all blocked, so spacing and alignment
                # written into the HTML never took effect). Style elements still need the nonce; scripts are unchanged.
                csp += "; script-src 'nonce-%s'%s; style-src 'nonce-%s'; style-src-attr 'unsafe-inline'" % (nonce, (' ' + script_extra) if script_extra else '', nonce)
            elif plain_nonce:
                csp += "; style-src 'nonce-%s'; style-src-attr 'unsafe-inline'" % plain_nonce
            else:
                csp += "; style-src-attr 'unsafe-inline'"     # 0.45.1: plain pages (signed out, messages) keep their own layout; still no scripts
            if frame_src:
                csp += '; frame-src ' + frame_src
            self.send_header('Content-Security-Policy', csp_override if csp_override else csp)
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def cookie(self):
            c = self.headers.get('Cookie') or ''
            for part in c.split(';'):
                k, _, v = part.strip().partition('=')
                if k == COOKIE:
                    return v
            for part in c.split(';'):
                k, _, v = part.strip().partition('=')
                if k == OLD_COOKIE:
                    return v
            return None

        def set_cookie(self, value, max_age):
            return ('Set-Cookie', '%s=%s; Path=/; Max-Age=%d; HttpOnly; Secure; SameSite=Strict' % (COOKIE, value, max_age))

        def clear_old_cookie(self):
            return ('Set-Cookie', '%s=; Path=%s; Max-Age=0; HttpOnly; Secure; SameSite=Strict' % (OLD_COOKIE, ROOT))

        def need_login(self):
            # 0.44.1 (audit FE-09): a real link to the passkey sign-in that comes back to this page.
            here = self.path.split('?')[0]
            here = here[len(ROOT):] if here.startswith(ROOT) else ''
            if here.startswith('/api/'):
                return self.send(401, json.dumps({'ok': False, 'signed_out': True, 'error': 'You are signed out.', 'signin': ROOT + '/signin'}), 'application/json')
            self.send(401, signed_out_page(DP.safe_next(here)))

        def setup_get(self, token, status):
            import setup_wizard
            if not dash.setup:
                return self.send(404, message_page('Setup is not available on this server.'))
            if status:
                code, out = dash.setup.handle('GET', token, 'status', {}, True)
                return self.send(code, json.dumps(out), 'application/json', headers=[('Cache-Control', 'no-store')])
            rec, why = dash.setup.allowed(token)
            if not rec:
                return self.send(410, setup_wizard.blocked_page(why))
            nonce = secrets.token_urlsafe(16)
            # 0.58.7: a first visit from a browser set to Spanish starts in Spanish (and the box with it), until the page's own
            # English / Español choice says otherwise. Never on a box that already has an owner.
            try:
                if (not dash.setup.lang and not i18n.installer_language() and not rec.get('done') and not rec.get('reconfigure')   # 0.58.8: a choice made while installing stands
                        and re.match(r'\s*es\b', self.headers.get('Accept-Language') or '', re.I)):
                    dash.setup.handle('POST', token, 'lang', {'language': 'es'}, True)
            except Exception:
                pass
            return self.send(200, setup_wizard.page(nonce, token, dash.setup.status(rec)), nonce=nonce, headers=[('Cache-Control', 'no-store')])

        def setup_post(self, token, sub):
            if not dash.setup:
                return self.send(404, '{"ok":false,"error":"Not found."}', 'application/json')
            origin = self.headers.get('Origin')
            origin_ok = (self.headers.get('X-Procurator-Setup') == '1' and (not origin or origin == ORIGIN))
            if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
                return self.send(415, '{"ok":false,"error":"JSON only."}', 'application/json')
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= 4096:
                return self.send(413, '{"ok":false,"error":"Too large."}', 'application/json')
            try:
                body = json.loads(self.rfile.read(length).decode('utf-8')) if length else {}
            except ValueError:
                body = None
            if not isinstance(body, dict):
                return self.send(400, '{"ok":false,"error":"Bad request."}', 'application/json')
            code, out = dash.setup.handle('POST', token, sub, body, origin_ok)
            return self.send(code, json.dumps(out), 'application/json', headers=[('Cache-Control', 'no-store')])

        def join_send(self, fn):
            import machine_join
            try:
                return self.send(200, json.dumps({'ok': True, **fn()}), 'application/json')
            except machine_join.JoinError as e:
                return self.send(400, json.dumps({'ok': False, 'error': str(e)}), 'application/json')

        def join_post(self, oid, sub):
            """No session: the join code (or the offer's secret) is the proof. JSON, small, and marked as coming from the installer."""
            if self.headers.get('X-Procurator-Join') != '1' or (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
                return self.send(400, '{"ok":false,"error":"Bad request."}', 'application/json')
            try:
                length = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(length).decode('utf-8')) if 0 < length <= 4096 else None
            except ValueError:
                body = None
            if not isinstance(body, dict):
                return self.send(400, '{"ok":false,"error":"Bad request."}', 'application/json')
            ip = (self.headers.get('X-Forwarded-For') or self.client_address[0] or '').split(',')[0].strip()
            j = dash.joins
            if not oid:
                return self.join_send(lambda: j.offer(body, ip))
            return self.join_send(lambda: j.vault(oid, body.get('secret'), body.get('vault_key')))

        def join_get(self, oid, secret):
            return self.join_send(lambda: dash.joins.status(oid, secret))

        def setup_claim(self, ping, token):
            """0.57.4 (plan A1): the no-terminal start (setup_wizard.Claims). /setup/ping answers the start page (any origin, state
            word only); /setup/claim?t=TOKEN mints the one-time setup link once and goes to it."""
            import setup_wizard
            if not dash.setup:
                return self.send(404, message_page('Not found.'))
            claims = setup_wizard.Claims(dash.setup.links.path.parent)
            if ping:
                return self.send(200, json.dumps({'state': claims.state()}), 'application/json', headers=[('Access-Control-Allow-Origin', '*')])
            url = claims.redeem(token, dash.setup.links, ORIGIN)
            if not url:
                return self.send(410, message_page('This start link was already used or has expired. On the server, run: sudo procurator setup-link'))
            return self.send(302, '', headers=[('Location', url)])

        def do_GET(self):
            path, _, qs = self.path.partition('?')
            query = urllib.parse.parse_qs(qs)
            if not path.startswith(ROOT):
                return self.send(404, message_page('Not found.'))
            rest = path[len(ROOT):]
            if rest.startswith('/assets/'):
                # 0.56.2: the brand's files (fonts, mark, favicon) from a fixed list; public, the same for everyone, cached a day.
                got = B.asset(rest[len('/assets/'):])
                if not got:
                    return self.send(404, message_page('Not found.'))
                data, ctype = got
                self.send_response(200)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'public, max-age=86400')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'")   # an SVG opened on its own runs nothing
                self.end_headers()
                return self.wfile.write(data)
            m = re.fullmatch(r'/setup/([A-Za-z0-9_-]{40,64})(/status)?', rest)
            if m:
                return self.setup_get(m.group(1), bool(m.group(2)))
            m = re.fullmatch(r'/join/([a-f0-9]{16})/status', rest)
            if m:
                return self.join_get(m.group(1), (query.get('s') or [''])[0])
            if rest in ('/setup/claim', '/setup/ping'):
                return self.setup_claim(rest == '/setup/ping', (query.get('t') or [''])[0])
            if rest in ('/app', '/app/'):
                # 0.28.0: Telegram Mini App entry (menu button). Telegram's web client frames it; every other route keeps frame-ancestors 'none'.
                import miniapp
                nonce = secrets.token_urlsafe(16)
                return self.send(200, miniapp.page(nonce, ROOT), nonce=nonce, ancestors='https://web.telegram.org', script_extra='https://telegram.org')
            v1 = rest.startswith('/api/v1/')
            if v1:
                rest = '/api/' + rest[len('/api/v1/'):]   # 0.28.0 (B9): /api/v1/... is the versioned API; /api/... stays for one release
            m = re.fullmatch(r'/login/([A-Za-z0-9_-]{40,64})', rest)
            if m:
                # 0.32.4: a GET never spends the link. Link-preview fetchers, in-app browser prefetch and
                # Safari preloading used to burn it before the owner tapped. Only the button's POST signs in.
                if not dash.sessions.login_valid(m.group(1)):
                    return self.send(410, message_page('This sign-in link expired or was already used. Send /panel in Telegram for a fresh one.'))
                nxt = (query.get('next') or [''])[0]
                action = ROOT + '/login/' + m.group(1) + (('?next=' + nxt) if nxt and NEXT_OK.match(nxt) else '')
                return self.send(200, login_page(action))
            m = re.fullmatch(r'/watch/([a-f0-9]{64})', rest)
            if m:
                # Watch live (0.18.0): single-use, 15-minute link from Telegram; the live view is shown in a frame that ignores taps.
                try:
                    w = dash.broker.watch_open(m.group(1))
                except (ValueError, AttributeError) as e:
                    return self.send(410, message_page(str(e) if isinstance(e, ValueError) else 'Not available.'))
                nonce = secrets.token_urlsafe(16)
                page = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Watching browser %s</title>%s'
                        '<style nonce="%s">%s*{box-sizing:border-box}html,body{margin:0;height:100%%;background:var(--bar);color:var(--bar-fg);font:14px/1.4 var(--sans)}body{display:flex;flex-direction:column}'
                        '.bar{display:flex;align-items:center;gap:12px;padding:10px 20px;border-bottom:1px solid var(--bar-line)}.wrap{flex:1;min-height:0}iframe{width:100%%;height:100%%;border:0;pointer-events:none}</style></head>'
                        '<body><div class="bar">%s<span>Watching browser %s — view only. To act yourself, use /webtakeover in Telegram.</span></div>'
                        '<div class="wrap"><iframe src="%s" sandbox="allow-scripts allow-same-origin" referrerpolicy="no-referrer"></iframe></div></body></html>') % (
                            esc(w['session_id']), B.head(ROOT), nonce, B.css(ROOT), B.mark(ROOT, 30), esc(w['session_id']), esc(w['live_view_url']))
                return self.send(200, page, nonce=nonce, frame_src='https://www.browserbase.com https://*.browserbase.com')
            if rest.startswith('/mock-ehr/'):
                return self.raw(*mock_ehr_forward('GET', rest, qs, dict(self.headers), b''))
            if rest == '/oauth/relay-check':
                # 0.57.4: the PROCURATOR sign-in relay asks this once a week before it will send sign-ins back here (oauth_store.py)
                try:
                    proof = dash.broker.call('oauth_relay_proof', {'c': (query.get('c') or [''])[0]}, True).get('proof')
                except Exception:
                    proof = None
                return self.send(200 if proof else 404, proof or 'Not found.', 'text/plain; charset=utf-8')
            if rest == '/oauth/callback':
                # 0.27.0: every OAuth provider returns here (oauth_store.py); the single-use state protects it.
                one = lambda k: (query.get(k) or [''])[0]
                try:
                    r = dash.broker.call('oauth_complete', {'state': one('state'), 'code': one('code') or None, 'error': one('error') or None}, True)
                except ValueError as e:
                    return self.send(400, message_page('Not connected. %s' % str(e)[:200], 'Connections'))
                except Exception:
                    return self.send(500, message_page('Not connected: the server could not finish the sign-in. Start again from Settings.', 'Connections'))
                try:
                    dash.broker.provider.telegram('Connected %s (%s). Accounts: %s. Posting still needs your /postsend approval each time.' % (
                        r.get('provider'), r.get('display') or '', ', '.join(r.get('accounts') or []) or 'none'))
                except Exception:
                    pass
                return self.send(200, message_page('Connected. You can close this page.', 'Connections'))
            if rest == '/health/callback':
                # 0.22.0: the portal sends their phone back here after the owner signs in and allows access.
                one = lambda k: (query.get(k) or [''])[0]
                try:
                    r = dash.broker.health.call('health_portal_callback', {'state': one('state'), 'code': one('code') or None, 'error': one('error') or None}, True)
                except Exception as e:
                    r = {'error': 'failed', 'detail': str(e)[:160]}
                if r.get('status') == 'connected':
                    try:
                        dash.broker.provider.telegram('Health portal connected: %s (%s). The assistant can now read and book within the grants you approve.' % (r.get('patient_display') or 'patient', r['connection']))
                    except Exception:
                        pass
                    return self.send(200, message_page('Connected. You can close this page and return to Telegram.', 'Health portal'))
                return self.send(400, message_page('Not connected (%s). %s Start again with /healthauth in Telegram.' % (r.get('error'), r.get('detail') or ''), 'Health portal'))
            m = re.fullmatch(r'/health/receipt/([A-Za-z0-9_-]{24,64})', rest)
            if m:
                # 0.21.0: private health receipt (build-plans/health/01-shared-foundation.md): Telegram carries one neutral line; the
                # details open here from a 7-day link that is counted each time it is read. No session cookie, nothing cached.
                try:
                    r = dash.broker.health.receipt_by_token(m.group(1))
                except Exception:
                    r = None
                if not r:
                    return self.send(410, message_page('This receipt link has expired or does not exist.'))
                nonce = secrets.token_urlsafe(16)
                body = '<br>'.join(esc(line) for line in str(r['body']).split('\n'))
                page = B.plain_page(ROOT, 'Health receipt', '<h1>Private health receipt</h1><div>%s</div><p class="pc-sub">Receipt %s · written %s · this page is private to you and is not kept in the assistant\'s memory.</p>'
                                    % (body, esc(r['id']), esc(when(r['created']))), nonce, 'Private')
                return self.send(200, page, nonce=nonce)
            sid = dash.sessions.session(self.cookie())
            if rest == '/logout':
                if sid:
                    dash.sessions.revoke(dash.sessions.h(sid)[:12])
                return self.send(200, message_page('Signed out on this device.'), headers=[self.set_cookie('', 0), self.clear_old_cookie()])
            # 0.44.0: passkey pages work without a session (sign-in, the server's one-time enrollment link).
            m = re.fullmatch(r'/passkey/enroll/([A-Za-z0-9_-]{40,64})', rest)
            if rest == '/signin' or m or rest == '/passkey/add':
                if rest == '/passkey/add' and (dash.sessions.info(sid) or {}).get('method') not in ('passkey', 'recovery'):
                    return self.send(403, message_page('Adding a passkey needs a passkey or recovery-code sign-in.'))
                if m and not dash.passkeys.enroll_token_valid(m.group(1)):
                    return self.send(410, message_page('This passkey link expired, was already used, or was replaced by a newer one. Make a new one on the server: '
                                                       'sudo procurator passkey-link (or the last step of the setup page).'))
                # 0.57.0: the sign-in page names the passkeys on file; the enroll page carries its own address as a QR code.
                title, body = DP.passkey_page('enroll' if m else 'add' if rest == '/passkey/add' else 'signin', m.group(1) if m else '',
                                              nxt=DP.safe_next((query.get('next') or [''])[0]),
                                              on_file=dash.passkeys.on_file() if rest == '/signin' else None,
                                              link=(PUBLIC + ROOT + '/passkey/enroll/' + m.group(1)) if m else '')
                nonce = secrets.token_urlsafe(16)
                page = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">'
                        '<meta name="csrf" content="%s"><title>%s · PROCURATOR</title>%s<style nonce="%s">%s</style></head><body class="plain">'
                        '<header><div class="bar"><a class="brand" href="%s/" aria-label="PROCURATOR">%s<b>PROCURATOR</b></a></div></header><main class="narrow">%s</main><script nonce="%s">%s</script></body></html>') % (
                    esc(dash.sessions.csrf(sid) if sid else ''), esc(title), B.head(ROOT), nonce, B.fonts(ROOT) + A.CSS, ROOT, B.mark(ROOT, 36), body, nonce, DP.JS)
                return self.send(200, page, nonce=nonce)
            if not sid:
                return self.need_login()
            if (dash.sessions.info(sid) or {}).get('method') == 'recovery':
                return self.send(303, '', headers=[('Location', ROOT + '/passkey/add')])
            if rest == '/api/events' and ('text/event-stream' in (self.headers.get('Accept') or '') or query.get('stream')):
                return self.sse(sid, query)
            m = re.fullmatch(r'/api/live/([A-Za-z0-9_-]{1,40})/frame', rest)
            if m:
                return self.live_frame(m.group(1), sid)
            m = re.fullmatch(r'/api/library/(lib_[a-f0-9]{12})/file', rest)
            if m:
                # 0.33.0: the saved original, as a download. Never rendered in the browser (attachment + nosniff + octet-stream).
                try:
                    import base64 as _b
                    f = dash.broker.call('library_download', {'item': m.group(1)}, True)
                    name = re.sub(r'[^A-Za-z0-9._ -]+', '_', f['name'])[:120] or 'file'
                    return self.send(200, _b.b64decode(f['data_b64']), 'application/octet-stream', headers=[('Content-Disposition', 'attachment; filename="%s"' % name)])
                except ValueError:
                    return self.send(404, message_page('That file is not in the library.'))
            if rest.startswith('/api/'):
                try:
                    out = dash.api('GET', rest[5:], {k: v[0] for k, v in query.items()}, sid)
                    if rest == '/api/usage.csv':
                        return self.send(200, out['csv'], 'text/csv; charset=utf-8')
                    return self.send(200, json.dumps({'ok': True, **out}), 'application/json')
                except ValueError as e:
                    return self.send(404 if str(e) == 'Not found.' else 400, json.dumps({'ok': False, 'error': str(e)}), 'application/json')
                except Exception:
                    return self.send(500, json.dumps({'ok': False, 'error': 'The dashboard could not read that right now.'}), 'application/json')
            if rest == '/usage.csv':
                return self.send(200, dash.usage_csv(30), 'text/csv; charset=utf-8')
            m = re.fullmatch(r'/export/tasks\.(csv|xlsx)', rest)
            if m:
                # 0.56.1: the task-log export (dashboard_export.py). Same session check as /usage.csv: any signed-in session reads it.
                try:
                    data, ctype, name, meta = dash.export_file(m.group(1), query)
                except ValueError as e:
                    return self.send(400, message_page(str(e), 'Export task logs'))
                except Exception:
                    return self.send(500, message_page('The dashboard could not build that export right now.', 'Export task logs'))
                return self.send(200, data, ctype, headers=[('Content-Disposition', 'attachment; filename="%s"' % name),
                                                            ('X-Procurator-Export-Rows', str(meta['rows'])), ('X-Procurator-Export-Cut', '1' if meta['cut'] or meta['range_cut'] else '0')])
            m = re.fullmatch(r'/traces/([a-f0-9]{16})/(\d{8}-\d{6}-[a-f0-9]{1,16}\.zip)', rest)
            if m:
                try:
                    f = dash.broker.fixtures.trace_file(m.group(1), m.group(2))
                except (ValueError, AttributeError):
                    return self.send(404, message_page('Not found.'))
                return self.send(200, f.read_bytes(), 'application/zip', headers=[('Content-Disposition', 'attachment; filename="%s"' % m.group(2))])
            m = re.fullmatch(r'/templates/([a-z]+)', rest)
            if m and m.group(1) in packets.TEMPLATES:
                return self.send(200, packets.TEMPLATES[m.group(1)], 'text/markdown; charset=utf-8')
            dl = dash.handover_download(rest) if rest.startswith('/handover/') and rest.endswith('/download') else None
            if dl:   # 0.57.2: a Handover pack as a zip (any signed-in session, like the task-log export)
                if dl[0] != 200:
                    return self.send(404, message_page('Not found.'))
                return self.send(200, dl[1], 'application/zip', headers=[('Content-Disposition', 'attachment; filename="%s"' % dl[2])])
            fr = dash.searches_frame(rest) if rest.startswith('/searches/') else None
            if fr:
                return self.send(fr[0], fr[1], csp=DSRCH.FRAME_CSP)   # 0.50.2: Google's suggestions as returned, framed by the card page
            nonce = secrets.token_urlsafe(16)
            csrf = dash.sessions.csrf(sid)
            try:
                addon_page = None
                for name in ADD.dashboard_hooks('pages'):   # 0.46.1: add-on pages (builds on PROCURATOR-X)
                    addon_page = addon_page or getattr(dash, name)(rest, query, sid)
                if not addon_page and (rest == '/conversations' or rest.startswith('/conversations/')):
                    addon_page = dash.page_conversations(rest, query, sid)   # v0.4.0 MA-05
                if not addon_page and (rest == '/agents' or rest.startswith('/agents/')):
                    addon_page = dash.page_agents(rest, query, sid)   # 0.49.0
                if not addon_page and (rest == '/memory' or rest.startswith('/memory/')):
                    addon_page = dash.page_memory(rest, query, sid)   # 0.50.0
                if not addon_page and rest in ('/searches/trail', '/searches/ledger'):
                    addon_page = dash.page_research(rest, query, sid)   # 0.57.2: the research trail and ledger
                if not addon_page and (rest == '/handover' or rest.startswith('/handover/')):
                    addon_page = dash.page_handover(rest, query, sid)   # 0.57.2
                if not addon_page and (rest == '/searches' or rest.startswith('/searches/')):
                    addon_page = dash.page_searches(rest, query, sid)   # 0.50.2
                if not addon_page and (rest == '/routines' or rest.startswith('/routines/')):
                    addon_page = dash.page_routines(rest, query, sid)   # 0.57.0
                if addon_page:
                    body, tab = addon_page
                elif rest in ('', '/'):
                    body, tab = dash.page_overview(), ''
                elif rest == '/packets':
                    body, tab = dash.page_packets(), 'packets'
                elif re.fullmatch(r'/packets/[a-z0-9-]{2,24}', rest):
                    body, tab = dash.page_packet(rest.rsplit('/', 1)[1]), 'packets'
                elif rest == '/compose':
                    body, tab = dash.page_compose_list(query), 'compose'
                elif re.fullmatch(r'/compose/[a-f0-9]{16}', rest):
                    body, tab = dash.page_compose(rest.rsplit('/', 1)[1]), 'compose'
                elif rest == '/health':
                    body, tab = dash.page_health(), 'health'
                elif rest == '/live':
                    body, tab = dash.page_live(), 'live'
                elif rest == '/library':
                    body, tab = dash.page_library(query), 'library'
                elif rest == '/usage':
                    body, tab = dash.page_usage() + dash.searches_usage_card(), 'usage'
                elif rest == '/machines':
                    body, tab = '<div class="grid">%s</div>' % dash.join_card(dash.vault_can_act(sid)) + dash.page_machines(), 'machines'   # 0.57.4: Add a computer
                elif re.fullmatch(r'/traces/[a-f0-9]{16}', rest):
                    body, tab = dash.page_traces(rest.rsplit('/', 1)[1]), 'usage'
                elif rest == '/activity':
                    body, tab = dash.page_activity(query), 'activity'
                elif rest == '/accounts':
                    body, tab = dash.page_accounts() + '<div class="grid">' + dash.icloud_card(sid) + '</div>', 'accounts'
                elif rest == '/setup':
                    body, tab = dash.page_setup(), 'setup'
                elif rest == '/phone':
                    body, tab = dash.page_phone(sid), 'setup'   # 0.57.4 (Track E)
                elif rest == '/settings':
                    body, tab = dash.page_settings(sid, self.headers.get('Cookie')), 'settings'
                elif rest == '/vault':
                    body, tab = dash.page_vault(sid), 'vault'
                elif re.fullmatch(r'/vault/approve/[a-f0-9]{16}', rest):
                    body, tab = dash.page_vault_approve(rest.rsplit('/', 1)[1], sid), 'vault'
                else:
                    return self.send(404, message_page('Not found.'))
            except ValueError as e:
                body, tab = '<section class="card"><p class="msg bad">%s</p></section>' % esc(str(e)), ''
            self.send(200, dash.page(tab, body, nonce, csrf), nonce=nonce, frame_src="'self'" if tab == 'searches' else None)

        def sse(self, sid, query):
            # 0.28.0 (B10): server-sent events for about 25 seconds, then the browser reconnects with Last-Event-ID.
            try:
                last = int(self.headers.get('Last-Event-ID') or (query.get('since') or ['0'])[0] or 0)
            except ValueError:
                last = 0
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Accel-Buffering', 'no')
            self.end_headers()
            end = time.time() + 25
            try:
                while time.time() < end:
                    for e in dash.broker.stream.since(last, 50):
                        last = e['id']
                        self.wfile.write(('id: %d\nevent: activity\ndata: %s\n\n' % (e['id'], json.dumps(e))).encode())
                    self.wfile.write(b': keep-alive\n\n')
                    self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def live_frame(self, task, sid):
            # 0.28.0 (B11): the latest frame from memory; reading it marks this session as watching (capture stops 5 s after the last read).
            f = dash.broker.live.frame(task, dash.sessions.h(sid)[:12])
            if not f:
                return self.send(204, b'', 'text/plain')
            if f['jpeg'] is None:
                return self.send(200, json.dumps({'placeholder': f['placeholder'], 'etag': f['etag'], 'ts': f['ts']}), 'application/json')
            if self.headers.get('If-None-Match') == f['etag']:
                return self.send(304, b'', 'image/jpeg', headers=[('ETag', f['etag'])])
            return self.send(200, f['jpeg'], 'image/jpeg', headers=[('ETag', f['etag'])])

        def raw(self, status, headers, body):
            # Forwarded mock-EHR response: no cookies, no caching, its own content type; Location rewritten to the public path.
            self.send_response(status)
            for k, v in headers.items():
                if k.lower() in ('content-type', 'etag', 'retry-after', 'www-authenticate'):
                    self.send_header(k, v)
                elif k.lower() == 'location':
                    self.send_header('Location', v)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Robots-Tag', 'noindex')
            self.end_headers()
            self.wfile.write(body)

        def mock_body(self):
            n = int(self.headers.get('Content-Length') or 0)
            return self.rfile.read(min(n, 200000)) if n else b''

        def do_PUT(self):
            path, _, qs = self.path.partition('?')
            if path.startswith(ROOT + '/mock-ehr/'):
                return self.raw(*mock_ehr_forward('PUT', path[len(ROOT):], qs, dict(self.headers), self.mock_body()))
            return self.send(404, message_page('Not found.'))

        def miniapp_auth(self):
            import miniapp
            origin = self.headers.get('Origin')
            if origin and origin != ORIGIN:
                return self.send(403, '{"ok":false,"error":"Wrong site."}', 'application/json')
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(min(n, 8192)).decode() or '{}') if 0 < n <= 8192 else {}
                miniapp.verify(body.get('init_data'), dash.bot_token(), dash.owner_id())
            except (ValueError, miniapp.MiniAppError) as e:
                return self.send(401, json.dumps({'ok': False, 'error': str(e)}), 'application/json')
            value = dash.sessions.issue('telegram_miniapp', 'Telegram app · ' + when(dash.now()), miniapp.SESSION_SECONDS)
            return self.send(200, json.dumps({'ok': True, 'go': ROOT + '/'}), 'application/json', headers=[self.set_cookie(value, miniapp.SESSION_SECONDS)])

        def library_upload(self, sid):
            # 0.28.0: the Library tab sends the file's bytes (any type the library reads), with name and choices in the query string.
            if (self.headers.get('Origin') or ORIGIN) != ORIGIN or not hmac.compare_digest(self.headers.get('X-Procurator-CSRF') or '', dash.sessions.csrf(sid)):
                return self.send(403, '{"ok":false,"error":"Reload the page and try again."}', 'application/json')
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = -1
            if not 0 < n <= 25 * 1024 * 1024:
                return self.send(413, '{"ok":false,"error":"Uploads are 1 byte to 25 MB."}', 'application/json')
            q = {k: v[0] for k, v in urllib.parse.parse_qs(self.path.partition('?')[2]).items()}
            try:
                import base64 as _b
                item = dash.broker.call('library_add', {'data_b64': _b.b64encode(self.rfile.read(n)).decode(), 'name': q.get('name', 'upload'), 'collection': q.get('collection'),
                                                        'use_chat': q.get('use_chat', '1'), 'use_packets': q.get('use_packets', '1'), 'pinned': q.get('pinned', '0'),
                                                        'kind': q.get('kind') or None, 'title': q.get('title') or None}, True)
                return self.send(200, json.dumps({'ok': True, 'item': item, 'message': 'Added %s (%s, %s).' % (item['title'], item['kind'], item['status'])}), 'application/json')
            except ValueError as e:
                return self.send(400, json.dumps({'ok': False, 'error': str(e)}), 'application/json')

        def passkey_post(self, verb):
            # 0.44.0: no session yet, so no CSRF token: the request must come from this site (Origin required), as JSON.
            if self.headers.get('Origin') != ORIGIN or (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
                return self.send(403, '{"ok":false,"error":"Open this page on the dashboard itself."}', 'application/json')
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= 32768:
                return self.send(413, '{"ok":false,"error":"Too large."}', 'application/json')
            try:
                body = json.loads(self.rfile.read(n).decode('utf-8')) if n else {}
                if not isinstance(body, dict):
                    raise ValueError('Bad request.')
                body['_ua'] = (self.headers.get('User-Agent') or '')[:200]
                sid = dash.sessions.session(self.cookie())
                status, out, cookie = dash.passkey_public(verb, body, sid)
                return self.send(status, json.dumps(out), 'application/json', headers=[self.set_cookie(*cookie), self.clear_old_cookie()] if cookie else [])
            except PermissionError as e:
                return self.send(403, json.dumps({'ok': False, 'error': str(e)}), 'application/json')
            except ValueError as e:
                return self.send(400, json.dumps({'ok': False, 'error': str(e)}), 'application/json')
            except Exception:
                return self.send(500, '{"ok":false,"error":"The passkey check failed on the server. Try again."}', 'application/json')

        def login_post(self, token):
            # 0.32.4: spends the sign-in link. Only this site's own form may post here.
            # 0.44.1: Chrome sends "Origin: null" for a form posted from a no-referrer page (this one); the single-use link token is
            # the secret here, so null is accepted. Another site's origin is still refused.
            origin = self.headers.get('Origin')
            if origin and origin not in (ORIGIN, 'null'):
                return self.send(403, message_page('Open the sign-in link from Telegram and tap Sign in.'))
            n = int(self.headers.get('Content-Length') or 0)
            if n:
                self.rfile.read(min(n, 4096))
            try:
                ua = (self.headers.get('User-Agent') or '')[:200]
                label = 'iPhone' if 'iPhone' in ua else 'iPad' if 'iPad' in ua else 'Mac' if 'Macintosh' in ua else 'Windows' if 'Windows' in ua else 'Android' if 'Android' in ua else 'device'
                value = dash.sessions.login(token, label + ' · ' + when(dash.now()))
            except ValueError as e:
                return self.send(410, message_page(str(e)))
            nxt = (urllib.parse.parse_qs(self.path.partition('?')[2]).get('next') or [''])[0]
            return self.send(303, '', headers=[('Location', ROOT + (nxt if NEXT_OK.match(nxt) else '/')), self.set_cookie(value, SESSION_DAYS * 86400), self.clear_old_cookie()])

        def do_POST(self):
            path = self.path.split('?')[0]
            if path.startswith(ROOT + '/mock-ehr/'):
                return self.raw(*mock_ehr_forward('POST', path[len(ROOT):], self.path.partition('?')[2], dict(self.headers), self.mock_body()))
            if path.startswith(ROOT + '/health/'):
                n = int(self.headers.get('Content-Length') or 0)
                if n > 2_100_000:
                    return self.send(413, '{"error":"too_large"}', 'application/json')
                st, out = health_post(dash.broker, path[len(ROOT):], dict(self.headers), self.rfile.read(n) if n else b'')
                return self.send(st, json.dumps(out), 'application/json')
            m = re.fullmatch(re.escape(ROOT) + r'/setup/([A-Za-z0-9_-]{40,64})/(model|bot|pair|confirm|restart|passkey|lang)', path)
            if m:
                return self.setup_post(m.group(1), m.group(2))
            m = re.fullmatch(re.escape(ROOT) + r'/join(?:/([a-f0-9]{16})/(vault))?', path)
            if m:                                              # 0.57.4: a computer joining with the owner's join code (machine_join.py)
                return self.join_post(m.group(1), m.group(2))
            m = re.fullmatch(re.escape(ROOT) + r'/login/([A-Za-z0-9_-]{40,64})', path)
            if m:
                return self.login_post(m.group(1))
            if path.startswith(ROOT + '/api/v1/'):
                path = ROOT + '/api/' + path[len(ROOT + '/api/v1/'):]
            if path == ROOT + '/api/auth/telegram':
                return self.miniapp_auth()
            m = re.fullmatch(re.escape(ROOT) + r'/api/passkey/(signin/begin|signin/finish|enroll/begin|enroll/finish|recover)', path)
            if m:
                return self.passkey_post(m.group(1))
            if not path.startswith(ROOT + '/api/'):
                return self.send(404, '{"ok":false,"error":"Not found."}', 'application/json')
            sid = dash.sessions.session(self.cookie())
            if sid and (dash.sessions.info(sid) or {}).get('method') == 'recovery' and path != ROOT + '/api/passkeys/revoke':
                return self.send(403, '{"ok":false,"error":"A recovery-code sign-in can only add a passkey or revoke one."}', 'application/json')
            if path == ROOT + '/api/library/upload' and sid:
                return self.library_upload(sid)
            if not sid:
                return self.send(401, json.dumps({'ok': False, 'signed_out': True, 'error': 'You are signed out. Sign in again; your text on the page is kept.', 'signin': ROOT + '/signin'}), 'application/json')
            origin = self.headers.get('Origin')
            if origin and origin != ORIGIN:
                return self.send(403, '{"ok":false,"error":"Wrong site."}', 'application/json')
            if not hmac.compare_digest(self.headers.get('X-Procurator-CSRF') or '', dash.sessions.csrf(sid)):
                return self.send(403, '{"ok":false,"error":"Reload the page and try again."}', 'application/json')
            if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
                return self.send(415, '{"ok":false,"error":"JSON only."}', 'application/json')
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                return self.send(413, '{"ok":false,"error":"Too large (2 MB of packet text at most)."}', 'application/json')
            try:
                body = json.loads(self.rfile.read(length).decode('utf-8')) if length else {}
                if not isinstance(body, dict):
                    raise ValueError('Bad request.')
                out = dash.api('POST', path[len(ROOT) + 5:], body, sid)
                return self.send(200, json.dumps({'ok': True, **out}), 'application/json')
            except ValueError as e:
                return self.send(400, json.dumps({'ok': False, 'error': str(e)}), 'application/json')
            except Exception:
                return self.send(500, json.dumps({'ok': False, 'error': 'That did not go through. Nothing was changed beyond what the page now shows.'}), 'application/json')
    return Handler


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def start(broker, state_dir='/opt/procurator/state', db_dir='/var/lib/procurator-web', port=3343, sample=True):
    from vitals import Vitals
    v = Vitals(str(Path(db_dir) / 'vitals.sqlite3'))
    if sample:
        v.start()
    dash = Dashboard(broker, state_dir, str(Path(db_dir) / 'dashboard.sqlite3'), vitals=v)
    broker.dashboard = dash
    broker.missions.checks = dash.checks
    broker.missions.quiet = dash.paused_all
    server = Server(('127.0.0.1', port), handler_for(dash))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return dash, server
