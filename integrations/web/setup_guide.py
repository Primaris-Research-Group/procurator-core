#!/usr/bin/env python3
"""PROCURATOR Install Manager: one ordered setup guide for the whole box (0.57.4, plan section 3).

Every piece of a PROCURATOR install is a setup MODULE. A module knows four things:

    detect(facts)            where it stands now, read from the live box (files, databases, the services' own answers),
                             never from a "done" flag of its own: a box set up by hand or by an older release is detected too;
    steps(facts)             the few things a person does to finish it, in order;
    test(facts)              a live check (an API call, a TLS handshake, a broker answer) for "Check everything" and doctor;
    repair(facts, result)    the one thing to do when the test fails.

The same modules feed four surfaces: Dashboard › Setup, Telegram /setup, `sudo procurator setup` / `sudo procurator doctor` on
the server, and the manual's live "This server's setup" block the assistant reads (names and states only).

Rules (plan section 3.3):
  * No secret is read into a result. A module may LOOK at a key to test it; what it returns is a status word and plain text.
  * Nothing here grants or changes anything. Writing actions stay where they were (setup page, passkey pages, the root applier).
  * A layer adds modules by adding a file: integrations/web/setup_modules/<id>.py with MODULES = [Module(...), ...].
    PROCURATOR-X and PROCURATOR-M extend setup without touching this file.

Statuses: done · todo (required or recommended, not done) · optional (not done, not needed) · attention (was set up, now failing
or incomplete) · waiting (needs another module first) · n/a (does not apply to this box).
"""
import importlib.util
import json
import os
import re
import socket
import sqlite3
import ssl
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

VERSION = '0.57.4'
STATUSES = ('done', 'todo', 'optional', 'attention', 'waiting', 'n/a')
KINDS = ('required', 'recommended', 'optional', 'household')
ID = re.compile(r'[a-z][a-z0-9_]{1,30}')


def _env_path(name, default):
    return Path(os.environ.get(name) or default)


def _read_env(path):
    out = {}
    try:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def _json(path, default=None):
    try:
        p = Path(path)
        if p.is_symlink() or p.stat().st_size > 2_000_000:
            return default
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def _rows(db, sql, args=()):
    """Read-only query; [] when the database or table is not there yet (a fresh box)."""
    try:
        p = Path(db)
        if not p.exists():
            return []
        con = sqlite3.connect('file:%s?mode=ro' % p, uri=True, timeout=3)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, args).fetchall()]
        finally:
            con.close()
    except sqlite3.Error:
        return []


def when(ts, now=None):
    """'3 min ago', '2 h ago', 'Dec 9'."""
    if not ts:
        return 'never'
    d = (now or time.time()) - ts
    if d < 90:
        return 'just now'
    if d < 5400:
        return '%d min ago' % (d // 60)
    if d < 129600:
        return '%d h ago' % (d // 3600)
    return time.strftime('%b %-d', time.localtime(ts))


PLACEHOLDER_MAIL = ('owner@example.com', 'owner@icloud.example')   # the mail service's own placeholders (dashboard.PLACEHOLDER_MAIL)
MAIL_SOCKET = Path(os.environ.get('PROCURATOR_MAIL_SOCKET', '/run/procurator-mail/drafts.sock'))


def mail_status(sock=None):
    """The mail broker's read-only `status` answer (no secret in it); None when it does not answer in 3 s."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(3)
            c.connect(str(sock or MAIL_SOCKET))
            c.sendall(json.dumps({'action': 'status', 'args': {}}).encode() + b'\n')
            buf = b''
            while not buf.endswith(b'\n') and len(buf) < 65536:
                chunk = c.recv(8192)
                if not chunk:
                    break
                buf += chunk
        r = json.loads(buf.decode() or '{}')
        return r.get('result') if r.get('ok') and isinstance(r.get('result'), dict) else None
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------------------------- facts
class Facts:
    """Everything the modules read, gathered lazily and once per guide. Paths follow the box layout (bin/install.sh) and can be
    moved for tests with the same environment variables the services use. `live` holds optional callables the dashboard passes
    in (the mail broker's status, the OAuth list, the provider health) because only the running web broker can ask them; on the
    server console they are asked directly where possible and otherwise reported as unknown."""

    def __init__(self, live=None, now=time.time):
        self.now = now
        self.live = dict(live or {})
        self.install = _env_path('PROCURATOR_INSTALL_DIR', os.environ.get('INSTALL_DIR') or '/opt/procurator')
        self.instance_file = _env_path('PROCURATOR_INSTANCE_ENV', '/etc/procurator/instance.env')
        self.web_state = _env_path('PROCURATOR_WEB_STATE', '/var/lib/procurator-web')
        self.voice_state = _env_path('PROCURATOR_VOICE_STATE', '/var/lib/procurator-voice')
        self.voice_http_state = _env_path('PROCURATOR_VOICE_HTTP_STATE', '/var/lib/procurator-voice-http')
        self.auth_keys = _env_path('PROCURATOR_AUTHORIZED_KEYS', '/root/.ssh/authorized_keys')
        self.owner_file = _env_path('PROCURATOR_OWNER_FILE', self.install / 'config' / 'owner.json')
        self.admin_dir = _env_path('PROCURATOR_ADMIN_STATE', self.install / 'state' / 'procurator-admin')
        self._cache = {}

    def _once(self, key, fn):
        if key not in self._cache:
            try:
                self._cache[key] = fn()
            except Exception as e:          # a module must never take the whole guide down
                self._cache[key] = {'error': type(e).__name__}
        return self._cache[key]

    def ask(self, name, default=None):
        """A live answer from the running broker (dashboard context) or None."""
        fn = self.live.get(name)
        if not fn:
            return default
        return self._once('live:' + name, fn)

    # -- files
    @property
    def env(self):
        return self._once('env', lambda: _read_env(self.install / '.env'))

    @property
    def instance(self):
        return self._once('instance', lambda: _read_env(self.instance_file))

    @property
    def owner(self):
        return self._once('owner', lambda: _json(self.owner_file, {}) or {})

    @property
    def welcome(self):
        return self._once('welcome', lambda: _json(self.admin_dir / 'welcome.json', {}) or {})

    @property
    def release(self):
        def read():
            d = _json(self.install / 'integrations' / 'web-plugin' / 'package.json', {}) or {}
            return d.get('version') or self.instance.get('RELEASE') or 'unknown'
        return self._once('release', read)

    @property
    def status(self):
        def read():
            import setup_core
            return setup_core.setup_status(root=self.install, owner_file=self.owner_file)
        return self._once('status', read)

    # -- dashboard database
    @property
    def passkeys(self):
        db = self.web_state / 'dashboard.sqlite3'
        return self._once('passkeys', lambda: {
            'active': _rows(db, 'SELECT label, created, last_used FROM passkeys WHERE revoked IS NULL ORDER BY created'),
            'recovery_left': len(_rows(db, 'SELECT hash FROM recovery_codes WHERE used IS NULL'))})

    # -- machines and the vault
    @property
    def machines(self):
        def read():
            from lanes import Lanes
            return Lanes(None, self.web_state, now=self.now).machines()
        return self._once('machines', read)

    @property
    def vault(self):
        db = self.web_state / 'vault.sqlite3'
        def read():
            paired = {r['name']: r for r in _rows(db, "SELECT name, paired FROM machines WHERE state='paired'")}
            entries = _rows(db, 'SELECT id, site, mode FROM entries')
            sealed = {}
            for r in _rows(db, 'SELECT entry, machine FROM sealed'):
                sealed.setdefault(r['machine'], set()).add(r['entry'])
            return {'paired': paired, 'entries': entries, 'sealed': sealed}
        return self._once('vault', read)

    @property
    def worker_release(self):
        """The browser worker this server's release carries (computers should run the same one)."""
        def read():
            src = (self.install / 'integrations' / 'browser-worker' / 'browser_worker.py')
            with open(src, encoding='utf-8') as fh:
                for line in fh:
                    m = re.match(r"VERSION = '([0-9.]+)'", line)
                    if m:
                        return m.group(1)
            return None
        return self._once('worker_release', read)

    # -- accounts
    @property
    def dashboard_accounts(self):
        return self._once('dash_accounts', lambda: _rows(self.web_state / 'accounts.sqlite3', 'SELECT * FROM accounts'))

    @property
    def mail(self):
        return self.ask('mail_status')

    @property
    def google(self):
        g = self.ask('google')
        if g is not None:
            return g
        return self._once('google_files', lambda: {'accounts': [p.name for p in (self.web_state / 'secrets' / 'oauth').glob('google*')]
                                                  if (self.web_state / 'secrets' / 'oauth').is_dir() else []})

    # -- voice
    @property
    def twilio(self):
        return self._once('twilio', lambda: (self.voice_state / 'twilio.json').exists())

    @property
    def reception(self):
        return self._once('reception', lambda: bool((_json(self.voice_http_state / 'settings.json', {}) or {}).get('receptionEnabled')))

    @property
    def voicemails(self):
        def read():
            n, last = 0, 0
            for d in list((self.install / 'state').glob('*/voicemail')) + list((self.install / 'state').glob('*/*/voicemail')):
                for f in d.glob('*.json'):
                    n += 1
                    last = max(last, f.stat().st_mtime)
            return {'count': n, 'last': last}
        return self._once('voicemails', read)

    # -- AI apps
    @property
    def connector_apps(self):
        return self._once('apps', lambda: _rows(self.web_state / 'connector.sqlite3', 'SELECT app, created FROM grants'))

    # -- household
    @property
    def admin_keys(self):
        def read():
            try:
                lines = self.auth_keys.read_text().splitlines()
            except OSError:
                return []
            return [l.split()[-1] if len(l.split()) > 2 else 'key' for l in lines
                    if l.strip() and not l.startswith('#') and 'procurator-browser-' not in l and 'build-relay.py' not in l]
        return self._once('admin_keys', read)


# ---------------------------------------------------------------------------------------------------------------- modules
class Module:
    """One piece of setup. detect returns {'status', 'summary', 'next'}; next is {'text', 'href'?, 'command'?, 'telegram'?}."""

    def __init__(self, id, title, kind, detect, steps=None, test=None, repair=None, needs=(), layer='core', order=100, why=''):
        if not ID.fullmatch(id or ''):
            raise ValueError('module id: lowercase, 2-31 characters')
        if kind not in KINDS:
            raise ValueError('module kind: one of %s' % ', '.join(KINDS))
        self.id, self.title, self.kind, self.layer, self.order, self.why = id, title, kind, layer, order, why
        self._detect, self._steps, self._test, self._repair = detect, steps, test, repair
        self.needs = tuple(needs)

    def detect(self, f):
        try:
            d = self._detect(f) or {}
        except Exception as e:
            return {'status': 'attention', 'summary': 'Could not be checked (%s).' % type(e).__name__,
                    'next': {'text': 'Run sudo procurator doctor on the server for details.', 'command': 'sudo procurator doctor'}}
        st = d.get('status')
        if st not in STATUSES:
            st = 'done' if d.get('ok') else ('optional' if self.kind == 'optional' else 'todo')
        return {'status': st, 'summary': str(d.get('summary') or ''), 'next': d.get('next') or {}}

    def steps(self, f):
        return list(self._steps(f)) if self._steps else []

    def test(self, f):
        if not self._test:
            return None
        try:
            ok, text = self._test(f)
        except ValueError as e:              # setup_core.SetupError: written for the owner, carries no secret
            ok, text = False, str(e)[:300]
        except Exception as e:
            ok, text = False, 'The check itself failed (%s).' % type(e).__name__
        out = {'ok': bool(ok), 'text': str(text)}
        if not ok and self._repair:
            try:
                out['repair'] = str(self._repair(f, out) or '')
            except Exception:
                pass
        return out


def nxt(text, href=None, command=None, telegram=None):
    return {k: v for k, v in (('text', text), ('href', href), ('command', command), ('telegram', telegram)) if v}


# --- 1. server
def _server(f):
    inst = f.instance
    if not inst.get('INSTALL_DIR'):
        return {'status': 'todo', 'summary': 'No installation record (/etc/procurator/instance.env).',
                'next': nxt('Run the installer on this server.', command='curl -fsSL <release>/install.sh | sudo bash')}
    try:
        st = os.statvfs(str(f.install))
        free = st.f_bavail * st.f_frsize / 1e9
    except OSError:
        free = None
    where = inst.get('DOMAIN') or 'no web address'
    if free is not None and free < 3:
        return {'status': 'attention', 'summary': 'Release %s on %s; only %.1f GB of disk left.' % (f.release, where, free),
                'next': nxt('Free disk space: old Docker images (docker image prune) and old backups.', command='sudo docker image prune -f')}
    if not inst.get('DOMAIN'):
        return {'status': 'attention', 'summary': 'Release %s, but no web address: the dashboard and the setup pages are not reachable.' % f.release,
                'next': nxt('Run the installer again with your domain, or without one to get a free name.', command='sudo bash %s/bin/install.sh --local' % inst['INSTALL_DIR'])}
    return {'status': 'done', 'summary': 'Release %s at https://%s%s.' % (f.release, where, '' if free is None else ' · %.0f GB free' % free)}


def _server_test(f):
    dom = f.instance.get('DOMAIN')
    if not dom:
        return False, 'No web address is configured.'
    ctx = ssl.create_default_context()
    with socket.create_connection((dom, 443), timeout=6) as raw:
        with ctx.wrap_socket(raw, server_hostname=dom) as s:
            cert = s.getpeercert()
    left = (ssl.cert_time_to_seconds(cert['notAfter']) - f.now()) / 86400
    if left < 10:
        return False, 'The HTTPS certificate for %s ends in %d days and has not renewed.' % (dom, left)
    return True, 'HTTPS on %s is valid for %d more days.' % (dom, left)


# --- 2. model keys
def _model(f):
    st = f.status
    refused = f.ask('key_refused', False)
    if not st.get('model_key'):
        return {'status': 'todo', 'summary': 'No AI model key is saved.',
                'next': nxt('Open a setup link and paste your Anthropic key.', command='sudo procurator setup-link')}
    if refused:
        return {'status': 'attention', 'summary': 'Anthropic refuses the saved key (expired, revoked or out of credit).',
                'next': nxt('Save a new key.', command='sudo python3 %s/bin/connect-accounts.py --anthropic-only' % f.install)}
    second = {'env': 'OpenAI key also saved', 'broker': 'OpenAI key also saved', 'gateway': 'OpenAI sign-in also saved'}.get(st.get('openai_access'))
    return {'status': 'done', 'summary': 'Anthropic key saved' + ('; ' + second if second else '; no second provider (optional)') + '.'}


def _model_test(f):
    import setup_core
    key = f.env.get('ANTHROPIC_API_KEY', '')
    if not key:
        return False, 'No key to check.'
    setup_core.verify_anthropic(key)
    return True, 'Anthropic accepted the key.'


# --- 3. chat
def _chat(f):
    st = f.status
    if not st.get('telegram_token'):
        return {'status': 'todo', 'summary': 'No Telegram bot yet.', 'next': nxt('Open a setup link: it walks you through @BotFather.', command='sudo procurator setup-link')}
    if not st.get('owner'):
        return {'status': 'todo', 'summary': 'The bot is saved but not paired to your phone.',
                'next': nxt('Open a setup link and tap Start on your phone.', command='sudo procurator setup-link --reconfigure')}
    return {'status': 'done', 'summary': 'Telegram bot paired to you; it answers no one else.'}


def _chat_test(f):
    import setup_core
    tok = f.env.get('TELEGRAM_BOT_TOKEN', '')
    if not tok:
        return False, 'No bot token to check.'
    bot = setup_core.verify_bot(tok)
    return True, 'Telegram knows the bot as @%s.' % (bot.get('username') if isinstance(bot, dict) else bot)


# --- 4. passkey
def _passkey(f):
    pk = f.passkeys
    n = len(pk.get('active') or [])
    if not n:
        return {'status': 'todo', 'summary': 'No dashboard passkey. Approvals with Face ID, the vault and Routines need one.',
                'next': nxt('Make it on the phone you will sign in with.', command='sudo procurator passkey-link')}
    names = ', '.join('%s (%s)' % (p.get('label') or 'passkey', time.strftime('%b %-d', time.localtime(p.get('created') or 0))) for p in pk['active'][:3])
    if not pk.get('recovery_left'):
        return {'status': 'attention', 'summary': '%d passkey%s: %s. No unused recovery codes are left.' % (n, '' if n == 1 else 's', names),
                'next': nxt('Make new recovery codes and download them (Settings › Passkeys).', href='/settings')}
    return {'status': 'done', 'summary': '%d passkey%s: %s. %d recovery codes unused.' % (n, '' if n == 1 else 's', names, pk['recovery_left'])}


# --- 5. about you
def _about(f):
    o, w = f.owner, f.welcome
    name = o.get('short_name') or o.get('name')
    tz = o.get('timezone') or f.env.get('OPENCLAW_TZ')
    if w.get('status') == 'done' or (name and o.get('timezone')):
        return {'status': 'done', 'summary': 'Called %s%s; time zone %s.' % (name or 'by the name you gave', (', ' + o['city']) if o.get('city') else '', tz or 'not set')}
    if w.get('status') == 'pending':
        return {'status': 'todo', 'summary': 'The welcome questions are waiting for your answers in Telegram.',
                'next': nxt('Answer the assistant in Telegram (or send /welcome to start again).', telegram='/welcome')}
    return {'status': 'todo', 'summary': 'The assistant does not know your name, pronouns or time zone yet.',
            'next': nxt('Send /welcome to your bot: a few short questions, one at a time.', telegram='/welcome')}


# --- 6. computers
def _computer(f):
    ms = f.machines if isinstance(f.machines, list) else []
    if not ms:
        return {'status': 'todo', 'summary': 'No computer added. Sign-ins and most errands run in a browser on your own Mac or PC.',
                'next': nxt('Add a computer: Machines › Make a join code, run the installer on the computer and paste the join line, then approve once on your phone.', href='/machines')}
    rel = f.worker_release
    old = [m for m in ms if rel and str(m.get('version') or '') and str(m.get('version')) != rel]
    off = [m for m in ms if not m.get('online')]
    names = ', '.join('%s (%s)' % (m.get('label') or m.get('name'), 'online' if m.get('online') else 'offline ' + when(f.now() - (m.get('last_seen_s') or 0), f.now()))
                      for m in ms)
    if len(off) == len(ms):
        return {'status': 'attention', 'summary': 'No computer is online: %s.' % names,
                'next': nxt('Wake the computer and make sure it is online; it reconnects by itself.')}
    if old:
        return {'status': 'attention', 'summary': '%s. %s run%s an older browser worker than this server (%s).' % (
                    names, ', '.join(m.get('label') or m.get('name') for m in old), 's' if len(old) == 1 else '', rel),
                'next': nxt('Run the installer again on %s.' % ('that computer' if len(old) == 1 else 'those computers'), href='/machines')}
    return {'status': 'done', 'summary': names + '.'}


# --- 7. vault
def _vault(f):
    ms = [m for m in (f.machines if isinstance(f.machines, list) else [])]
    v = f.vault
    paired = v.get('paired') or {}
    if not ms:
        return {'status': 'waiting', 'summary': 'Needs a computer first.'}
    if not len(f.passkeys.get('active') or []):
        return {'status': 'waiting', 'summary': 'Needs your passkey first.'}
    missing = [m for m in ms if m.get('name') not in paired]
    if not paired:
        return {'status': 'todo', 'summary': 'No computer accepts vault sign-ins yet.',
                'next': nxt('Pair the vault: press Pair next to the computer on the Vault page, compare the code it shows, and approve (a computer added with a join code is paired already).', href='/vault')}
    if missing:
        return {'status': 'attention', 'summary': 'Vault paired on %s; not on %s, so sign-ins there are refused.' % (
                    ', '.join(sorted(paired)), ', '.join(m.get('label') or m.get('name') for m in missing)),
                'next': nxt('Pair the vault on %s.' % ', '.join(m.get('label') or m.get('name') for m in missing), href='/vault')}
    return {'status': 'done', 'summary': 'Vault paired on %s.' % ', '.join(sorted(paired))}


# --- 8. passwords
def _passwords(f):
    v = f.vault
    if not v.get('paired'):
        return {'status': 'waiting', 'summary': 'Needs the vault on a computer first.'}
    entries = v.get('entries') or []
    stored = [e for e in entries if (e.get('mode') or 'stored') != 'ask']
    if not entries:
        return {'status': 'optional', 'summary': 'No logins in the vault yet.',
                'next': nxt('Import your passwords from Chrome, Apple Passwords or your password manager (Vault › Import your passwords), or add them one by one.', href='/vault')}
    gaps = {}
    for m in v['paired']:
        have = v['sealed'].get(m, set())
        n = sum(1 for e in stored if e['id'] not in have)
        if n:
            gaps[m] = n
    if gaps:
        return {'status': 'attention', 'summary': '%d login%s in the vault; %s.' % (len(entries), '' if len(entries) == 1 else 's',
                    '; '.join('%d not on %s' % (n, m) for m, n in sorted(gaps.items()))),
                'next': nxt('Copy them to %s (Vault › Copy logins to another computer).' % ', '.join(sorted(gaps)), href='/vault')}
    return {'status': 'done', 'summary': '%d login%s, on every paired computer.' % (len(entries), '' if len(entries) == 1 else 's')}


# --- 9. email
def _email(f):
    mail = f.mail
    accts = []
    if isinstance(mail, dict) and not mail.get('error'):
        a = mail.get('accounts') if isinstance(mail.get('accounts'), dict) else {}
        accts += ['%s (%s)' % (v, k) for k, v in a.items() if v and '@' in str(v) and str(v) not in PLACEHOLDER_MAIL]
    accts += ['%s (%s)' % (r['email'], r['provider']) for r in f.dashboard_accounts if r.get('email') and '%s (%s)' % (r['email'], r['provider']) not in accts]
    if not accts:
        return {'status': 'todo', 'summary': 'No mailbox connected.' if mail is not None else 'No mailbox connected that this page can see.',
                'next': nxt('Connect your email: one card per provider, with a test.', href='/accounts')}
    blocked = f.instance.get('SMTP_OUT') == 'blocked'
    can_api = bool(isinstance(mail, dict) and mail.get('gmail_send_authorized'))
    if blocked and not can_api:
        return {'status': 'attention', 'summary': '%s. This server cannot send mail by password (port 587 is blocked here).' % ', '.join(accts),
                'next': nxt('Sign in with Google so mail is sent over HTTPS (Settings › Connections › Google).', href='/settings')}
    # 0.57.4 (D1): the Accounts tab's Test read / Test send results. A failed test needs attention; an account never tested
    # is still counted (boxes set up before 0.57.4 are not asked again), and the summary says what was proven.
    failed, passed = [], []
    for r in f.dashboard_accounts:
        try:
            t = json.loads(r.get('tests') or '{}')
        except (TypeError, ValueError):
            t = {}
        for kind in ('read', 'send'):
            x = t.get(kind)
            if isinstance(x, dict):
                (passed if x.get('ok') else failed).append('%s %s' % (r.get('email'), kind))
    if failed:
        return {'status': 'attention', 'summary': '%s. Failed test: %s.' % (', '.join(accts), ', '.join(failed)),
                'next': nxt('Open Accounts, read the reason under the failed test and press it again.', href='/accounts')}
    return {'status': 'done', 'summary': ', '.join(accts) + '.' + (' Tests passed: %s.' % ', '.join(passed) if passed else '')}


def _email_test(f):
    mail = f.mail
    if mail is None:
        return False, 'The mail service did not answer.'
    return True, 'The mail service answers.'


# --- 10. Google
def _google(f):
    g = f.google or {}
    mail = f.mail if isinstance(f.mail, dict) else {}
    if g.get('accounts') or g.get('status') == 'connected' or mail.get('google_calendar_tasks_authorized'):
        return {'status': 'done', 'summary': 'Signed in with Google (Calendar, Tasks, Contacts, Drive, Docs, sending).'}
    return {'status': 'optional', 'summary': 'Not signed in with Google.',
            'next': nxt('Sign in with Google (Settings › Connections › Google).', href='/settings')}


# --- 11. phone
def _phone(f):
    if not f.twilio:
        return {'status': 'optional', 'summary': 'No phone line. Calls and voicemail need a Twilio number on your own Twilio account.',
                'next': nxt('Connect your Twilio account and choose a number (Phone page).', href='/phone')}
    line = f.instance.get('PROCURATOR_VOICE_LINE', '')
    if not line:
        if (_json(f.voice_state / 'twilio.json', {}) or {}).get('from_number'):      # 0.59.1: chosen, calls not on yet
            return {'status': 'attention', 'summary': 'The number is chosen; calls are not on yet.',
                    'next': nxt('Press Turn on calls (Phone page, step 3).', href='/phone')}
        return {'status': 'attention', 'summary': 'Twilio is connected, but no number is chosen for the assistant.',
                'next': nxt('Choose or buy a number (Phone page).', href='/phone')}
    return {'status': 'done', 'summary': 'Phone line %s.' % ('…' + line[-4:])}


# --- 12. voicemail
def _voicemail(f):
    if not f.twilio:
        return {'status': 'waiting', 'summary': 'Needs the phone line first.'}
    vm = f.voicemails
    if not f.reception:
        return {'status': 'optional', 'summary': 'Voicemail is off: calls to your cell that you miss go to your carrier\'s voicemail.',
                'next': nxt('Turn on voicemail, then forward unanswered calls from your cell (Phone page › Voicemail).', href='/phone')}
    if not vm.get('count'):
        return {'status': 'attention', 'summary': 'Voicemail is on, but no forwarded call has reached it yet.',
                'next': nxt('Dial your carrier\'s forwarding code (Phone page › Voicemail), then test with a call from another phone.', href='/phone')}
    return {'status': 'done', 'summary': 'On; last message %s (%d kept).' % (when(vm['last'], f.now()), vm['count'])}


# --- 13. cloud browser
def _cloud(f):
    if f.status.get('browserbase'):
        return {'status': 'done', 'summary': 'Cloud browser key saved (used for public sites when no computer fits).'}
    return {'status': 'optional', 'summary': 'No cloud browser. Your own computers are used first anyway.',
            'next': nxt('Optional: save a Browserbase key (Settings › API keys).', href='/settings#keys')}


# --- 14. AI apps
def _apps(f):
    apps = sorted({r.get('app') or 'app' for r in f.connector_apps})
    if apps:
        return {'status': 'done', 'summary': 'Connected: %s.' % ', '.join(apps)}
    return {'status': 'optional', 'summary': 'Claude or ChatGPT can read your PROCURATOR tasks and research when you connect them.',
            'next': nxt('Add PROCURATOR as a connector in Claude or ChatGPT (Settings › Remote connector).', href='/settings')}


# --- 15. household
def _household(f):
    if f.instance.get('HOUSEHOLD') != '1':
        return {'status': 'n/a', 'summary': 'Not a household box.'}
    keys = f.admin_keys
    if not keys:
        return {'status': 'todo', 'summary': 'No household admin key on this server: upgrades and repairs need one.',
                'next': nxt('Add the admin\'s key.', command="sudo procurator admin-key add 'ssh-ed25519 AAAA… admin'")}
    return {'status': 'done', 'summary': 'Admin access: %s. The admin holds root on this server.' % ', '.join(keys)}


CORE = [
    Module('server', 'Server', 'required', _server, test=_server_test, order=10,
           repair=lambda f, r: 'Check that ports 80 and 443 are open and the domain points at this server; Caddy renews by itself once it can reach Let\'s Encrypt.'),
    Module('model', 'AI model key', 'required', _model, test=_model_test, order=20,
           repair=lambda f, r: 'Save a new key: sudo python3 %s/bin/connect-accounts.py --anthropic-only' % f.install),
    Module('chat', 'Telegram, paired to you', 'required', _chat, test=_chat_test, needs=('model',), order=30,
           repair=lambda f, r: 'Make a new bot token in @BotFather and run: sudo procurator setup-link --reconfigure'),
    Module('passkey', 'Your passkey', 'required', _passkey, needs=('chat',), order=40),
    Module('about', 'About you', 'required', _about, needs=('chat',), order=50),
    Module('computer', 'A computer (Mac or PC)', 'recommended', _computer, needs=('chat',), order=60),
    Module('vault', 'Vault', 'recommended', _vault, needs=('computer', 'passkey'), order=70),
    Module('passwords', 'Your passwords in the vault', 'optional', _passwords, needs=('vault',), order=80),
    Module('email', 'Email', 'recommended', _email, test=_email_test, needs=('chat',), order=90,
           repair=lambda f, r: 'sudo systemctl restart procurator-mail, then check again.'),
    Module('google', 'Google (Calendar, Drive, sending)', 'optional', _google, needs=('chat',), order=100),
    Module('phone', 'Phone calls', 'optional', _phone, needs=('chat',), order=110),
    Module('voicemail', 'Voicemail', 'optional', _voicemail, needs=('phone',), order=120),
    Module('cloud', 'Cloud browser', 'optional', _cloud, needs=('chat',), order=130),
    Module('apps', 'Claude and ChatGPT', 'optional', _apps, needs=('chat',), order=140),
    Module('household', 'Household admin', 'household', _household, order=150),
]


def load_modules(extra_dir=None):
    """Core modules plus any a layer installed in setup_modules/ (each file: MODULES = [Module(...)])."""
    mods = {m.id: m for m in CORE}
    d = Path(extra_dir or (HERE / 'setup_modules'))
    if d.is_dir():
        for p in sorted(d.glob('*.py')):
            if p.name.startswith('_') or p.name.startswith('test_'):
                continue
            spec = importlib.util.spec_from_file_location('setup_mod_' + p.stem, p)
            mod = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(mod)
            except Exception:
                continue
            for m in getattr(mod, 'MODULES', []):
                if isinstance(m, Module) and m.id not in mods:
                    mods[m.id] = m
    return sorted(mods.values(), key=lambda m: (m.order, m.id))


# ---------------------------------------------------------------------------------------------------------------- the guide
def guide(facts=None, modules=None, run_tests=False):
    f = facts or Facts()
    mods = modules or load_modules()
    out, by = [], {}
    for m in mods:
        d = m.detect(f)
        waiting = [n for n in m.needs if by.get(n) and by[n]['status'] not in ('done', 'attention')]
        if waiting and d['status'] not in ('done', 'attention', 'n/a'):
            d = {'status': 'waiting', 'summary': 'Needs %s first.' % ', '.join(by[n]['title'] for n in waiting), 'next': {}}
        row = {'id': m.id, 'title': m.title, 'kind': m.kind, 'layer': m.layer, **d}
        if run_tests and d['status'] in ('done', 'attention'):
            t = m.test(f)
            if t is not None:
                row['test'] = t
                if not t['ok'] and row['status'] == 'done':
                    row['status'] = 'attention'
        out.append(row)
        by[m.id] = row
    return out


def counts(rows):
    req = [r for r in rows if r['kind'] in ('required',)]
    rec = [r for r in rows if r['kind'] == 'recommended']
    return {'required_done': sum(r['status'] == 'done' for r in req), 'required': len(req),
            'recommended_done': sum(r['status'] == 'done' for r in rec), 'recommended': len(rec),
            'attention': sum(r['status'] == 'attention' for r in rows),
            'next': next((r['id'] for r in rows if r['status'] in ('todo', 'attention') and r['kind'] in ('required', 'recommended', 'household')), None)}


def model_view(rows):
    """For the assistant (manual's live block): names, states and next steps. Never a key, address or code."""
    lines = []
    for r in rows:
        if r['status'] == 'n/a':
            continue
        n = r.get('next') or {}
        how = n.get('telegram') or n.get('command') or (('dashboard ' + n['href']) if n.get('href') else '')
        lines.append('- %s: %s%s' % (r['title'], r['status'], ('; next: %s%s' % (n.get('text', ''), (' (' + how + ')') if how else '')) if r['status'] in ('todo', 'attention', 'optional') and n else ''))
    return '\n'.join(lines)


MARK = {'done': '✓', 'todo': '•', 'optional': '○', 'attention': '!', 'waiting': '…', 'n/a': ' '}


def text_view(rows, verbose=False):
    c = counts(rows)
    out = ['PROCURATOR setup: %d of %d required, %d of %d recommended done%s.' % (
        c['required_done'], c['required'], c['recommended_done'], c['recommended'], (', %d need attention' % c['attention']) if c['attention'] else '')]
    for r in rows:
        if r['status'] == 'n/a' and not verbose:
            continue
        out.append('%s %s — %s' % (MARK[r['status']], r['title'], r['summary']))
        n = r.get('next') or {}
        if r['status'] in ('todo', 'attention') or (verbose and r['status'] == 'optional'):
            if n.get('text'):
                out.append('    next: ' + n['text'])
            if n.get('command'):
                out.append('    run:  ' + n['command'])
            if n.get('telegram'):
                out.append('    send: ' + n['telegram'])
        t = r.get('test')
        if t:
            out.append('    check: %s %s' % ('ok' if t['ok'] else 'FAILED', t['text']))
            if t.get('repair'):
                out.append('    fix:  ' + t['repair'])
    return '\n'.join(out)


# ---------------------------------------------------------------------------------------------------------------- broker
class SetupGuide:
    """Owner socket only (dashboard, Telegram /setup, the manual block). Read-only."""
    ACTIONS = ('setup_guide', 'setup_check')

    def __init__(self, live=None):
        self.live = live or {}

    def call(self, action, args, privileged=False):
        if not privileged:
            raise ValueError('Setup is read by the owner only.')
        a = args if isinstance(args, dict) else {}
        rows = guide(Facts(live=self.live), run_tests=(action == 'setup_check'))
        out = {'rows': rows, 'counts': counts(rows), 'release': VERSION}
        if a.get('view') == 'model':
            return {'text': model_view(rows), 'counts': out['counts']}
        if a.get('view') == 'text':
            return {'text': text_view(rows), 'counts': out['counts']}
        return out


# ---------------------------------------------------------------------------------------------------------------- console
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else 'status'
    as_json = '--json' in argv
    if cmd in ('-h', '--help', 'help'):
        print('sudo procurator setup     where each part of this box stands, and the next step for each\n'
              'sudo procurator doctor    the same, plus a live check of each part (keys, HTTPS, Telegram, mail) and how to fix a failure\n'
              '  --json                  machine-readable')
        return 0
    if cmd not in ('status', 'doctor'):
        print('Use: procurator setup | procurator doctor   (--json)')
        return 2
    # The installer's instance file names the install dir; read it before Facts picks its defaults.
    inst = _read_env(os.environ.get('PROCURATOR_INSTANCE_ENV', '/etc/procurator/instance.env'))
    if inst.get('INSTALL_DIR') and not os.environ.get('PROCURATOR_INSTALL_DIR'):
        os.environ['PROCURATOR_INSTALL_DIR'] = inst['INSTALL_DIR']
    rows = guide(Facts(live={'mail_status': mail_status}), run_tests=(cmd == 'doctor'))
    if as_json:
        print(json.dumps({'rows': rows, 'counts': counts(rows)}, indent=1, default=str))
    else:
        print(text_view(rows, verbose=(cmd == 'doctor')))
    bad = [r for r in rows if r['status'] == 'attention' or (r['kind'] == 'required' and r['status'] != 'done')]
    return 1 if (cmd == 'doctor' and bad) else 0


if __name__ == '__main__':
    sys.exit(main())
