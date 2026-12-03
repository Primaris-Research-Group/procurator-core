"""Vault browser battery (0.45.0, Nov 21 2026): the whole remote sign-in, in real browsers, with nothing mocked in between.

  phone    Chrome at 390 px with a virtual passkey, on the real dashboard (http://localhost): pairs the machine, seals logins
           with the page's own WebCrypto code, approves sign-ins, enters one-time codes.
  droplet  the real broker, sign-in vault and relay code (lanes on disk), with a recorder on everything sent to the machine.
  machine  the real browser worker and vault_machine.py with a real key, driving a second real Chrome through the installed
           vault_driver.cjs.
  websites local sign-in pages: a good one, a two-step one, one that asks for a code, a look-alike on another address, and
           pages a password must never be typed into.
A unique marker password is used throughout; the last test searches everything the droplet and the model ever held for it.

Needs Python Playwright, Chrome, Node with playwright-core, and the cryptography package. Skipped when one is missing.
Run:  cd integrations/web && python3 browser_tests/test_vault_browser.py
"""
import base64
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
WORKER_DIR = HERE.parent / 'browser-worker'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(WORKER_DIR))

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def find_playwright_core():
    for p in (os.environ.get('PROCURATOR_PLAYWRIGHT_PATH'), '/opt/npm-tools/node_modules/playwright-core', str(Path.home() / 'Procurator/browser/node/node_modules/playwright-core'),
              '/app/node_modules/playwright-core'):
        if p and Path(p).is_dir():
            return p
    return None


CHROME = next((c for c in ('/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', shutil.which('chromium') or '') if c and Path(c).exists()), None)
PWCORE, NODE = find_playwright_core(), shutil.which('node')
TMP = tempfile.mkdtemp(prefix='vault-battery-')
PORT, GOOD_PORT, EVIL_PORT, DEBUG_PORT = free_port(), free_port(), free_port(), free_port()
GOOD, EVIL = 'http://127.0.0.1:%d' % GOOD_PORT, 'http://127.0.0.1:%d' % EVIL_PORT
LGOOD = 'http://localhost:%d' % GOOD_PORT          # 0.46.0: the passkey website (RP ID "localhost"), on the same test server
os.environ.update(PROCURATOR_PUBLIC_BASE='http://localhost:%d' % PORT, PROCURATOR_LANES_DIR=TMP + '/droplet/lanes', PROCURATOR_BROWSER_HOME=TMP + '/machine',
                  PROCURATOR_VAULT_TEST_ORIGINS=GOOD + ',' + EVIL + ',' + LGOOD, PROCURATOR_VAULT_NO_KEYCHAIN='1')

MARK = 'Vm7!marker-PASSWORD-91x'       # the saved password; must never be seen outside the sealed copy, the machine and the site
MARK2 = 'Qk3!ask-each-time-77b'        # the password typed on the phone in ask-every-time mode
USER = 'owner.marker@example.com'
SID = 'ab' * 8
READY = False
if sync_playwright and CHROME and PWCORE and NODE:
    try:
        import importlib.util
        import vault_machine as VM
        VM.crypto()
        import dashboard
        import test_dashboard as TD
        from broker import Broker
        import browser_worker as BW
        spec = importlib.util.spec_from_file_location('relay_under_test', str(HERE.parent / 'builder' / 'build-relay.py'))
        RELAY = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(RELAY)
        READY = True
    except Exception as e:  # pragma: no cover
        WHY = str(e)
BASE = 'http://localhost:%d/assistant/dashboard' % PORT

# 0.45.2: built like QuizBank's real page (live test, Nov 21): a script-built form with no action that posts JSON, stays on the page and
# shows a Bootstrap alert when the sign-in is refused; a password-only page; and the same form for an account the site has locked.
SPA = '''<!doctype html><title>QuizBank-like</title><form id="f" class="h-100"><label class="form-label" for="u1">Username</label><input id="u1" class="form-control" name="username" autocomplete="username">
<a href="/forgot">Forgot your username?</a><label class="form-label" for="p2">Password</label><input id="p2" class="form-control" type="password" name="password" autocomplete="current-password">
<a href="/forgot">Forgot your password?</a><div id="err"></div><button type="submit" class="btn btn-primary">Login</button></form>
<script>document.getElementById('f').addEventListener('submit',async e=>{e.preventDefault();
const r=await fetch('/api/signin.json',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:u1.value,password:p2.value})});
const j=await r.json();if(j.ok){setTimeout(()=>{location.href='/home';},400);return;}
setTimeout(()=>{document.getElementById('err').innerHTML='<div class="fade mb-3 alert alert-danger show" role="alert"></div>';document.querySelector('#err .alert').textContent=j.message;},300);});</script>'''
PW_ONLY = '''<!doctype html><title>Door</title><form method="post" action="/session"><label>Door password <input name="password" type="password" autocomplete="current-password"></label><button>Open</button></form>'''

# 0.46.0: a passkey website with a real WebAuthn server (the dashboard's own verifier): it registers passkeys on its account
# page and signs in with them, like Uber Eats (a "Sign in with a passkey" button), Amazon (user ID first, then the passkey),
# a home page whose "Sign in" link moves to another host, and a passkey followed by a one-time code.
PK_JS = '''<script>const u2b=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'==='.slice((s.length+3)%%4)),c=>c.charCodeAt(0));
const b2u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');
async function pkGet(){const c=await navigator.credentials.get({publicKey:{challenge:u2b(CH),rpId:'localhost',userVerification:'required',timeout:60000}});
 const r=c.response;const j=await (await fetch('/pk/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ch:CH,credential_id:b2u(c.rawId),
 response:{clientDataJSON:b2u(r.clientDataJSON),authenticatorData:b2u(r.authenticatorData),signature:b2u(r.signature)},code:NEED_CODE})})).json();
 if(j.ok)setTimeout(()=>{location.href=j.next;},300);else document.getElementById('err').innerHTML='<div class="alert alert-danger" role="alert">That passkey is not valid.</div>';}</script>'''
PK_LOGIN = '''<!doctype html><title>Passkey shop</title><h1>Sign in</h1><div id="err"></div><button id="pk" onclick="pkGet()">Sign in with a passkey</button>
<script>const CH=%s,NEED_CODE=%s;</script>''' + PK_JS
PK_TWO = '''<!doctype html><title>Passkey shop</title><h1>Sign in</h1><div id="err"></div><form id="f"><label>Email or mobile number <input type="email" name="email" autocomplete="username"></label>
<button>Continue</button></form><script>const CH=%s,NEED_CODE=false;document.getElementById('f').addEventListener('submit',e=>{e.preventDefault();
document.getElementById('f').outerHTML='<p>Hello '+e.target.email.value.replace(/[<>&]/g,'')+'</p><button id="pk" onclick="pkGet()">Sign in with a passkey</button>';});</script>''' + PK_JS
PK_ACCOUNT = '''<!doctype html><title>Account</title><h1>Login and security</h1><button id="mk">Create a passkey</button><p id="st"></p>
<script>const u2b=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'==='.slice((s.length+3)%%4)),c=>c.charCodeAt(0));
const b2u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');const CH=%s;
async function make(){const c=await navigator.credentials.create({publicKey:{challenge:u2b(CH),rp:{id:'localhost',name:'Passkey shop'},user:{id:new TextEncoder().encode('owner-77'),name:'owner',displayName:'Owner'},
 pubKeyCredParams:[{type:'public-key',alg:-7}],authenticatorSelection:{residentKey:'required',userVerification:'required'},attestation:'none',timeout:60000}});
 const r=c.response;const j=await (await fetch('/pk/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ch:CH,
 response:{clientDataJSON:b2u(r.clientDataJSON),attestationObject:b2u(r.attestationObject)}})})).json();document.getElementById('st').textContent=j.ok?'Passkey created':'failed';return j.ok;}
document.getElementById('mk').onclick=make;
if(location.search.includes('auto')){(async()=>{for(let i=0;i<40;i++){await new Promise(r=>setTimeout(r,1500));try{if(await make())return;}catch(e){}}})();}</script>'''

LOGIN = '''<!doctype html><title>Sign in</title><h1>Member sign-in</h1>%s<form method="post" action="%s">
<label>Email <input name="username" type="email" autocomplete="username"></label>
<label>Password <input name="password" type="password" autocomplete="current-password"></label><button>Sign in</button></form>'''


class Site(http.server.BaseHTTPRequestHandler):
    """A small website. Everything it receives is recorded per address, so a test can prove where a password went."""
    received = {}
    pk = {'challenges': set(), 'creds': {}, 'signins': []}

    def challenge(self):
        import secrets as S
        ch = S.token_urlsafe(32)
        Site.pk['challenges'].add(ch)
        return json.dumps(ch)
    protocol_version = 'HTTP/1.0'

    def log_message(self, *a):
        pass

    def page(self, body, status=200, headers=()):
        data = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split('?')[0]
        here = 'http://127.0.0.1:%d' % self.server.server_address[1]
        if path == '/login':
            return self.page(LOGIN % ('', '/session'))
        if path == '/home':
            return self.page('<!doctype html><title>Home</title><h1>Welcome back</h1><p id="who">signed in</p>')
        if path == '/two-step':
            return self.page('<!doctype html><title>Sign in</title><form method="post" action="/two-step"><label>Email <input name="username" type="email" autocomplete="username"></label><button>Next</button></form>')
        if path == '/otp':
            return self.page(LOGIN % ('', '/otp-session'))
        if path == '/slow':
            return self.page('<!doctype html><title>Sign in</title><div id="app">Loading…</div><script>setTimeout(()=>{document.getElementById("app").innerHTML=%s;},1500);</script>' % json.dumps(LOGIN % ('', '/session')))
        if path == '/two-passwords':
            return self.page('<!doctype html><form method="post" action="/session"><input name="password" type="password"><input name="confirm" type="password"><button>Go</button></form>')
        if path == '/new-password':
            return self.page('<!doctype html><h1>Create account</h1><form method="post" action="/session"><input name="username" type="email"><input name="password" type="password" autocomplete="new-password"><button>Create</button></form>')
        if path == '/foreign-frame':
            return self.page('<!doctype html><h1>Sign in</h1><iframe src="%s/login" width="400" height="300"></iframe>' % EVIL)
        if path == '/posts-elsewhere':
            return self.page(LOGIN % ('', EVIL + '/session'))
        if path == '/moved':
            return self.page('', 302, [('Location', EVIL + '/login')])
        if path == '/spa':
            return self.page(SPA)
        if path == '/pk/login':
            return self.page(PK_LOGIN % (self.challenge(), 'true' if 'code=1' in self.path else 'false'))
        if path == '/pk/two-step':
            return self.page(PK_TWO % self.challenge())
        if path == '/pk/account':
            return self.page(PK_ACCOUNT % self.challenge())
        if path == '/pk/start':
            return self.page('<!doctype html><title>Shop</title><h1>Welcome to the shop</h1><a href="%s/pk/login">Sign in</a>' % LGOOD)
        if path == '/pk/otp':
            return self.page('<!doctype html><title>Verify</title><h1>Enter the code we sent</h1><form method="post" action="/otp-check"><label>Verification code <input name="code" autocomplete="one-time-code" inputmode="numeric"></label><button>Verify</button></form>')
        if path == '/pw-only':
            return self.page(PW_ONLY)
        if path == '/no-form':
            return self.page('<!doctype html><h1>Nothing to sign in to here</h1>')
        return self.page('not found', 404)

    def do_POST(self):
        here = 'http://127.0.0.1:%d' % self.server.server_address[1]
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n).decode()
        path = self.path.split('?')[0]
        form = json.loads(raw or '{}') if 'json' in (self.headers.get('Content-Type') or '') else {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}
        Site.received.setdefault(here, []).append({'path': path, **form})
        if path in ('/pk/register', '/pk/verify'):
            import webauthn as WA
            ok, nxt = False, '/home'
            try:
                if form.get('ch') not in Site.pk['challenges']:
                    raise ValueError('unknown challenge')
                Site.pk['challenges'].discard(form['ch'])
                ch = WA.unb64u(form['ch'])
                if path == '/pk/register':
                    r = WA.verify_registration(form['response'], ch, LGOOD, 'localhost')
                    Site.pk['creds'][r['credential_id']] = {'public_key': r['public_key'], 'count': r['sign_count']}
                else:
                    c = Site.pk['creds'][form['credential_id']]
                    c['count'] = WA.verify_assertion(form['response'], ch, LGOOD, 'localhost', c['public_key'], c['count'])
                    Site.pk['signins'].append({'cred': form['credential_id'], 'count': c['count']})
                    nxt = '/pk/otp' if form.get('code') else '/home'
                ok = True
            except Exception as e:
                Site.pk.setdefault('errors', []).append(str(e))
            data = json.dumps({'ok': ok, 'next': nxt}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if path == '/api/signin.json':
            if form.get('username') == 'locked@example.com':
                msg = {'ok': False, 'message': 'This account is locked after too many failed attempts.'}
            elif form.get('username') == USER and form.get('password') == MARK:
                msg = {'ok': True}
            else:
                msg = {'ok': False, 'message': 'Your username or password is incorrect.'}
            data = json.dumps(msg).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if path == '/two-step':
            return self.page(LOGIN.replace('<label>Email <input name="username" type="email" autocomplete="username"></label>\n', '') % ('<p>Hello %s</p>' % form.get('username', ''), '/session'))
        if path == '/session':
            if form.get('password') in (MARK, MARK2):
                return self.page('', 303, [('Location', '/home'), ('Set-Cookie', 'session=1; Path=/')])
            return self.page(LOGIN % ('<p class="error">That password is not right.</p>', '/session'))
        if path == '/otp-session':
            if form.get('password') != MARK:
                return self.page(LOGIN % ('<p class="error">That password is not right.</p>', '/otp-session'))
            return self.page('<!doctype html><title>Verify</title><h1>Enter the code we sent</h1><form method="post" action="/otp-check"><label>Verification code <input name="code" autocomplete="one-time-code" inputmode="numeric"></label><button>Verify</button></form>')
        if path == '/otp-check':
            if form.get('code') == '246810':
                return self.page('', 303, [('Location', '/home')])
            return self.page('<!doctype html><h1>Enter the code we sent</h1><p class="error">Wrong code</p><form method="post" action="/otp-check"><label>Verification code <input name="code" autocomplete="one-time-code"></label><button>Verify</button></form>')
        return self.page('not found', 404)


class Recorder:
    """Everything the droplet sends a machine, and everything the model is told, kept for the marker search."""
    def __init__(self):
        self.to_machine, self.to_model, self.fills = [], [], []


@unittest.skipUnless(READY, 'needs Playwright, Chrome, Node with playwright-core and cryptography')
class VaultBattery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rec = Recorder()
        root = Path(TMP) / 'droplet'
        root.mkdir()
        (Path(TMP) / 'machine').mkdir()
        # --- websites
        cls.sites = [http.server.ThreadingHTTPServer(('127.0.0.1', p), Site) for p in (GOOD_PORT, EVIL_PORT)]
        for s in cls.sites:
            threading.Thread(target=s.serve_forever, daemon=True).start()
        # --- droplet: broker, dashboard, vault
        cls.provider = TD.Provider()
        cls.b = Broker(root / 'browser.sqlite3', cls.provider)
        TD.seed_state(root / 'state')
        cls.dash = dashboard.Dashboard(cls.b, root / 'state', str(root / 'dashboard.sqlite3'))
        cls.b.dashboard = cls.dash
        cls.b.missions.checks = cls.dash.checks
        cls.b.missions.quiet = cls.dash.paused_all
        cls.vault = cls.dash.signin_vault
        cls.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + SID, 'status': 'open'}
        submit = cls.b.lanes.submit

        def recording_submit(machine, op, payload, **kw):
            cls.rec.to_machine.append(json.dumps(payload))
            if op == 'vault' and payload.get('action') == 'fill':
                cls.rec.fills.append(payload)
            return submit(machine, op, payload, **kw)
        cls.b.lanes.submit = recording_submit
        cls.server = dashboard.Server(('127.0.0.1', PORT), dashboard.handler_for(cls.dash))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        # --- machine: the Mac's Chrome, the real worker, the real relay code in place of SSH
        cls.chrome = subprocess.Popen([CHROME, '--headless=new', '--remote-debugging-port=%d' % DEBUG_PORT, '--user-data-dir=' + TMP + '/machine/profile',
                                       '--no-first-run', '--no-default-browser-check', '--no-sandbox', '--window-size=1280,800', 'about:blank'],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            with socket.socket() as s:
                if s.connect_ex(('127.0.0.1', DEBUG_PORT)) == 0:
                    break
            time.sleep(0.25)
        cfg = {'chrome': CHROME, 'node': NODE, 'playwright': PWCORE, 'runner': str(WORKER_DIR / 'runner.cjs'), 'vault_driver': str(WORKER_DIR / 'vault_driver.cjs'),
               'profiles': {}, 'relay': ['unused'], 'label': 'Mac'}
        Path(BW.CONFIG).write_text(json.dumps(cfg))
        BW.relay = lambda c, command, data=None, timeout=60: RELAY.browser_main(command, io.StringIO(json.dumps(data or {})), 'mac')
        cls.worker = BW.Worker(cfg)
        cls.worker.chrome.procs[SID] = {'proc': cls.chrome, 'port': DEBUG_PORT}
        cls.stop = False

        def machine_loop():
            last = 0
            while not cls.stop:
                if time.time() - last > 5:
                    RELAY.browser_main('bhello', io.StringIO(json.dumps({'version': BW.VERSION, 'label': 'Mac', 'profiles': [], 'sessions': [SID], 'vault': True})), 'mac')
                    last = time.time()
                job = RELAY.browser_main('bpull', io.StringIO(json.dumps({'wait': 1})), 'mac').get('job')
                if job:
                    out = cls.worker.handle(job)
                    RELAY.browser_main('bresult ' + job['id'], io.StringIO(json.dumps({'stdout': out['raw'] if 'raw' in out else json.dumps(out)})), 'mac')
        cls.machine_thread = threading.Thread(target=machine_loop, daemon=True)
        cls.machine_thread.start()
        # --- phone
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(channel='chrome' if 'google-chrome' in CHROME else None, executable_path=None if 'google-chrome' in CHROME else CHROME)
        cls.ctx = cls.browser.new_context(viewport={'width': 390, 'height': 844})
        cls.page = cls.ctx.new_page()
        cls.page.set_default_timeout(15000)
        cls.page_errors = []
        cls.page.on('pageerror', lambda e: cls.page_errors.append(str(e)))
        cdp = cls.ctx.new_cdp_session(cls.page)
        cdp.send('WebAuthn.enable')
        cdp.send('WebAuthn.addVirtualAuthenticator', {'options': {'protocol': 'ctap2', 'transport': 'internal', 'hasResidentKey': True, 'hasUserVerification': True,
                                                                  'isUserVerified': True, 'automaticPresenceSimulation': True}})
        cls.page.goto(BASE + '/passkey/enroll/' + cls.dash.passkeys.enroll_link())
        cls.page.click('#pk-enroll')
        cls.page.wait_for_selector('#codes:not([hidden])')
        # --- a window onto the machine's Chrome, to see what the page there ended up as
        cls.peek = cls.pw.chromium.connect_over_cdp('http://127.0.0.1:%d' % DEBUG_PORT)
        time.sleep(1.2)                                      # the machine's first hello
        cls.pair()

    @classmethod
    def tearDownClass(cls):
        cls.stop = True
        cls.machine_thread.join(4)
        for f in (cls.peek.close, cls.browser.close, cls.pw.stop):
            with contextlib.suppress(Exception):
                f()
        cls.chrome.terminate()
        cls.server.shutdown()
        cls.server.server_close()
        for s in cls.sites:
            s.shutdown()
            s.server_close()
        shutil.rmtree(TMP, ignore_errors=True)

    # ------------------------------------------------------------------ helpers
    @classmethod
    def pair(cls):
        """vault-pair at the machine; the owner compares the two codes and approves on the phone, then types yes."""
        printed = io.StringIO()
        seen = {}

        def owner(prompt):
            code = re.search(r'Pairing code: (\S+)', printed.getvalue()).group(1)
            cls.page.goto(BASE + '/vault')
            shown = cls.page.inner_text('code.code-big')
            seen.update(machine=code, phone=shown)
            if shown != code:
                return 'no'
            cls.page.click('button[data-vault-pair="mac"]')
            cls.page.wait_for_selector('#vault-page-msg.ok')
            return 'yes'
        with contextlib.redirect_stdout(printed):
            rc = BW.cmd_vault_pair(ask=owner, wait=lambda s: time.sleep(0.2))
        cls.pair_output, cls.pair_codes, cls.pair_rc = printed.getvalue(), seen, rc

    def machine_page(self):
        for _ in range(20):
            self.page.wait_for_timeout(150)          # lets Playwright hear about tabs the machine's driver opened and closed
            pages = [p for p in self.peek.contexts[0].pages if not p.is_closed()]
            if len(pages) == 1:
                return pages[0]
        return pages[-1]

    def add_login(self, site, path, password=MARK, ask=False, more='', user=USER, nouser=False, expect='ok'):
        p = self.page
        p.goto(BASE + '/vault')
        p.fill('#va-site', site)
        p.fill('#va-label', site.capitalize() + ' portal')
        p.fill('#va-url', GOOD + path)
        p.fill('#va-more', more)
        if ask:
            p.check('#va-ask')
        else:
            p.fill('#va-user', user)
            p.fill('#va-pass', password)
            if nouser:
                p.check('#va-nouser')
        p.click('#vault-add button[type=submit]')
        p.wait_for_selector('#vault-msg.' + expect)
        return p.inner_text('#vault-msg')

    def add_passkey(self, site, login_url, label=None, user=None, approve=True, account='/pk/account?auto=1'):
        """vault-passkey add at the machine: the owner (signed in to the site) opens its account page, the page makes a passkey,
        then the owner compares the code on the phone and approves (or declines) with the dashboard passkey."""
        printed, seen = io.StringIO(), {}

        def at_machine(prompt):
            self.machine_page().goto(LGOOD + account)
            return ''

        def wait(_s):
            if seen.get('done'):
                time.sleep(0.3)
                return
            code = re.search(r'Code: (\S+)', printed.getvalue()).group(1)
            self.page.goto(BASE + '/vault')
            seen.update(machine=code, phone=self.page.inner_text('#pk-offer-mac code.code-big'), offer=self.page.inner_text('#pk-offer-mac'), done=True)
            if seen['phone'] != code:
                return
            self.page.click('button[data-vault-passkey%s="mac"]' % ('' if approve else '-decline'))
            self.page.wait_for_selector('#vault-page-msg.%s' % ('ok' if approve else 'warn'))
        real = BW.enroll_browser
        BW.enroll_browser = lambda cfg, url: ('http://127.0.0.1:%d' % DEBUG_PORT, lambda: None)
        try:
            with contextlib.redirect_stdout(printed):
                rc = BW.cmd_vault_passkey(['add', site, login_url, '--label', label or site.capitalize()] + (['--user', user] if user else []), ask=at_machine, wait=wait)
        finally:
            BW.enroll_browser = real
        return rc, printed.getvalue(), seen

    def pk_record(self, site):
        return next((r for r in self.worker.vault.site_passkeys().values() if r['site'] == site), None)

    def nothing_answers_passkeys(self):
        """After a sign-in, no authenticator may be left in the machine's browser: a fresh passkey request must go unanswered."""
        pg = self.machine_page()
        pg.goto(LGOOD + '/pk/login')
        return pg.evaluate('''async () => { const ac = new AbortController(); setTimeout(() => ac.abort(), 3000);
            try { await navigator.credentials.get({signal: ac.signal, publicKey: {challenge: new Uint8Array(32), rpId: 'localhost', userVerification: 'required'}}); return 'answered'; }
            catch (e) { return e.name; } }''')

    def ask(self, site, reason='test sign-in'):
        out = self.vault.call('signin_vault_request', {'site': site, 'session_id': 'sess-1', 'reason': reason})
        self.rec.to_model.append(json.dumps(out))
        return out

    def status(self, rid):
        out = self.vault.call('signin_vault_request', {'request': rid})
        self.rec.to_model.append(json.dumps(out))
        return out

    def approve(self, rid, password=None, user=None):
        p = self.page
        p.goto(BASE + '/vault/approve/' + rid)
        if password is not None:
            p.fill('#vo-user', user or USER)
            p.fill('#vo-pass', password)
        p.click('#vault-approve-btn')
        p.wait_for_selector('#vault-msg.ok, #vault-msg.bad, #vault-msg.warn', timeout=60000)
        return p.get_attribute('#vault-msg', 'class').split()[-1], p.inner_text('#vault-msg')

    def got(self, origin=GOOD):
        return list(Site.received.get(origin, []))

    def as_droplet(self, payload, timeout=30):
        """Send the machine a vault job directly, as a taken-over droplet could."""
        out, state = self.b.lanes.submit('mac', 'vault', payload, timeout=timeout)
        return json.loads(out.strip().splitlines()[-1]) if out.strip() else {'state': state}

    # ------------------------------------------------------------------ 01 pairing
    def test_01_pairing_shows_the_same_code_on_both_sides_and_pins_the_passkey(self):
        self.assertEqual(self.pair_rc, 0, self.pair_output)
        self.assertEqual(self.pair_codes['machine'], self.pair_codes['phone'])
        self.assertRegex(self.pair_codes['machine'], r'^([0-9a-f]{4}-){5}[0-9a-f]{4}$')
        self.assertIn('accepts sign-in approvals only from your 1 passkey', self.pair_output)
        self.assertTrue(self.worker.vault.paired())
        self.page.goto(BASE + '/vault')
        self.assertIn('paired', self.page.inner_text('ul.vault'))
        key = Path(TMP) / 'machine' / 'vault' / 'key.pem'
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
        droplet = b''.join(f.read_bytes() for f in (Path(TMP) / 'droplet').rglob('*') if f.is_file())
        self.assertNotIn(b'PRIVATE KEY', droplet, 'the machine key never reaches the droplet')

    # ------------------------------------------------------------------ 02 saving
    def test_02_a_login_is_sealed_on_the_phone_and_the_droplet_cannot_read_it(self):
        sent = []
        self.page.on('request', lambda q: sent.append(q.post_data or '') if q.method == 'POST' and '/api/vault/entries' in q.url else None)
        msg = self.add_login('portal', '/login')
        self.assertIn('sealed for mac', msg)
        self.assertEqual(len(sent), 1)
        self.assertNotIn(MARK, sent[0]); self.assertNotIn(USER, sent[0])
        body = json.loads(sent[0])
        self.assertEqual(set(body['sealed']), {'mac'})
        e = next(x for x in self.vault.entries() if x['site'] == 'portal')
        self.assertEqual((e['origins'], e['mode'], e['machines']), ([GOOD], 'stored', ['mac']))
        # the machine, and only the machine, can open what the page sealed
        data, kind = self.worker.vault.open_sealed(body['sealed']['mac'], e['id'], ('login',))
        self.assertEqual((data['password'], data['username'], data['origins'], kind), (MARK, USER, [GOOD], 'login'))
        self.page.goto(BASE + '/vault')
        self.assertIn('Portal portal', self.page.inner_text('body'))
        self.assertEqual(self.page.input_value('#va-pass'), '')

    # ------------------------------------------------------------------ 03 the sign-in
    def test_03_approved_sign_in_types_on_the_machine_and_the_model_gets_one_word(self):
        before = len(self.got())
        out = self.ask('portal', 'book the benefits appointment')
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertEqual(set(out), {'status', 'request', 'site', 'note', 'tries_left', 'lock_rule'})
        self.assertIn('/vault/approve/' + out['request'], self.provider.messages[-1])
        self.assertNotIn(GOOD + '/login?', self.provider.messages[-1])
        # while the sign-in waits, the browser session is locked: the assistant can neither read nor drive it
        raw, state = self.b.lanes.submit('mac', 'driver', {'session_id': SID, 'profile': 'procurator', 'input': {'operation': 'snapshot'}}, timeout=20)
        self.assertEqual(json.loads(raw)['kind'], 'vault_locked')
        self.assertEqual(self.ask('portal')['request'], out['request'], 'asking again reports on the same request')
        self.page.goto(BASE + '/vault/approve/' + out['request'])
        text = self.page.inner_text('#vault-approve')
        for want in ('Portal portal', GOOD, 'Mac', 'book the benefits appointment'):
            self.assertIn(want, text)
        kind, msg = self.approve(out['request'])
        self.assertEqual(kind, 'ok', msg)
        self.assertIn('Signed in on your Mac', msg)
        final = self.status(out['request'])
        self.assertEqual(final['status'], 'signed_in')
        self.assertEqual(self.machine_page().url, GOOD + '/home')
        self.assertIn('Welcome back', self.machine_page().inner_text('body'))
        new = self.got()[before:]
        self.assertEqual([(g['path'], g['username'], g['password']) for g in new], [('/session', USER, MARK)], 'typed once, on the saved address')
        raw, state = self.b.lanes.submit('mac', 'driver', {'session_id': SID, 'profile': 'procurator', 'input': {'operation': 'not-a-real-op'}}, timeout=20)
        self.assertEqual(json.loads(raw)['kind'], 'unsupported_on_home_browser', 'the lock is gone after the sign-in')

    # ------------------------------------------------------------------ 04 pages a password must not be typed into
    def test_04_look_alike_and_unsafe_pages_are_refused_before_anything_is_typed(self):
        cases = [('moved', '/moved', 'wrong_address'), ('twopass', '/two-passwords', 'several_password_fields'), ('newpass', '/new-password', 'new_password_form'),
                 ('framed', '/foreign-frame', 'cross_origin_frame'), ('elsewhere', '/posts-elsewhere', 'form_posts_elsewhere'), ('noform', '/no-form', 'no_sign_in_fields')]
        good, evil = len(self.got()), len(self.got(EVIL))
        for site, path, reason in cases:
            with self.subTest(site):
                self.add_login(site, path)
                out = self.ask(site)
                self.assertEqual(out['status'], 'refused', out)
                # 1.6.1: a page that moved to an address not saved with the login is named as such (on these test addresses both
                # are 127.0.0.1, so it reads as the same website: sign_in_on_other_address; a look-alike domain reads as another website).
                ok = (reason,) if reason != 'wrong_address' else ('wrong_address', 'sign_in_on_other_address', 'sign_in_moved_to_other_site')
                self.assertTrue(any(r in out['reason'] for r in ok), out['reason'])
                self.assertIsNone(self.worker.vault.locked(SID), 'a refusal leaves no lock')
        self.assertEqual((len(self.got()), len(self.got(EVIL))), (good, evil), 'nothing was submitted anywhere')
        self.assertEqual(self.machine_page().evaluate('() => [...document.querySelectorAll("input")].filter(e => e.value).length'), 0, 'no box on the machine holds anything')

    # ------------------------------------------------------------------ 05 two-step and slow pages
    def test_05_two_step_and_script_built_sign_in_pages_work(self):
        for site, path in (('twostep', '/two-step'), ('slow', '/slow')):
            with self.subTest(site):
                before = len(self.got())
                self.add_login(site, path)
                out = self.ask(site)
                self.assertEqual(out['status'], 'waiting_for_owner', out)
                kind, msg = self.approve(out['request'])
                self.assertEqual(kind, 'ok', msg)
                self.assertEqual(self.machine_page().url, GOOD + '/home')
                self.assertEqual(self.got()[-1]['password'], MARK)
                if site == 'twostep':
                    self.assertEqual([g['path'] for g in self.got()[before:]], ['/two-step', '/session'])
                    self.assertEqual(self.got()[before]['username'], USER)

    # ------------------------------------------------------------------ 06 one-time code
    def test_06_a_one_time_code_goes_from_the_phone_to_the_machine_sealed(self):
        self.add_login('codes', '/otp')
        out = self.ask('codes')
        kind, msg = self.approve(out['request'])
        self.assertEqual(kind, 'warn', msg)
        self.assertIn('one-time code', msg)
        self.assertEqual(self.status(out['request'])['status'], 'needs_code')
        self.assertEqual(self.worker.vault.locked(SID), out['request'], 'still locked while the code is awaited')
        sent = []
        self.page.on('request', lambda q: sent.append(q.post_data or '') if q.method == 'POST' and q.url.endswith('/code') else None)
        self.page.fill('#vc-code', '246810')
        self.page.click('#vault-code-form button[type=submit]')
        self.page.wait_for_selector('#vault-msg.ok', timeout=40000)
        self.assertNotIn('246810', sent[0])
        self.assertEqual(self.status(out['request'])['status'], 'signed_in')
        self.assertEqual(self.machine_page().url, GOOD + '/home')
        self.assertEqual(self.got()[-1], {'path': '/otp-check', 'code': '246810'})

    # ------------------------------------------------------------------ 07 ask every time
    def test_07_ask_every_time_stores_no_password_and_seals_it_for_one_request(self):
        self.add_login('askme', '/login', ask=True)
        e = next(x for x in self.vault.entries() if x['site'] == 'askme')
        self.assertEqual(e['mode'], 'ask')
        out = self.ask('askme')
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        sent = []
        self.page.on('request', lambda q: sent.append(q.post_data or '') if q.method == 'POST' and '/approve' in q.url else None)
        kind, msg = self.approve(out['request'], password=MARK2)
        self.assertEqual(kind, 'ok', msg)
        self.assertTrue(sent and all(MARK2 not in s for s in sent))
        self.assertEqual(self.got()[-1]['password'], MARK2)
        with self.vault.db() as db:
            self.assertIsNone(db.execute('SELECT once FROM requests WHERE id=?', (out['request'],)).fetchone()['once'], 'the one-time sealed copy is not kept')
        # the one-time copy cannot be used again, and a saved login cannot stand in for it
        fill = next(f for f in self.rec.fills if f['request'] == out['request'])
        self.assertIn('no open sign-in', self.as_droplet(fill)['error'])

    # ------------------------------------------------------------------ 08 wrong password
    def test_08_wrong_password_is_cleared_reported_and_locks_after_three(self):
        self.add_login('wrongpw', '/login', password='not-the-password-1')
        for i in range(3):
            out = self.ask('wrongpw')
            self.assertEqual(out['status'], 'waiting_for_owner', out)
            kind, msg = self.approve(out['request'])
            self.assertEqual(kind, 'bad', msg)
            self.assertIn('said the user ID or password is wrong', msg)      # 0.45.2: the page's "not right" message is recognised
            self.assertEqual(self.status(out['request'])['status'], 'failed')
            page = self.machine_page()
            # worker 1.7.1: the box is emptied with keys and the tab then leaves the sign-in page (no copy left in the page's memory)
            self.assertEqual(page.evaluate('() => [...document.querySelectorAll("input[type=password]")].map(e => e.value.length)'), [], 'the password box was cleared and the page left')
            self.assertEqual(page.url, 'about:blank')
            self.assertIsNone(self.worker.vault.locked(SID))
        with self.assertRaisesRegex(ValueError, 'locked after 3 failed'):
            self.ask('wrongpw')
        self.page.goto(BASE + '/vault')
        self.assertIn('locked', self.page.inner_text('ul.vault >> nth=1'))
        self.add_login('wrongpw', '/login')              # saving it again unlocks it
        self.assertEqual(self.ask('wrongpw')['status'], 'waiting_for_owner')
        self.page.goto(BASE + '/vault/approve/' + self.vault.waiting()[0]['id'])
        self.page.click('#vault-decline-btn')
        self.page.wait_for_selector('#vault-msg.warn')

    # ------------------------------------------------------------------ 08b-08e: QuizBank (live test, 0.45.2)
    def test_08b_a_script_built_form_that_posts_json_signs_in(self):
        self.add_login('spa', '/spa')
        out = self.ask('spa')
        self.assertEqual((out['status'], self.vault._req(out['request'])['step']), ('waiting_for_owner', 'password'), out)
        kind, msg = self.approve(out['request'])
        self.assertEqual(kind, 'ok', msg)
        self.assertEqual(self.machine_page().url, GOOD + '/home')
        self.assertEqual({k: self.got()[-1][k] for k in ('path', 'username', 'password')}, {'path': '/api/signin.json', 'username': USER, 'password': MARK})

    def test_08c_the_sites_own_incorrect_message_is_reported_at_once_with_what_to_do(self):
        self.add_login('spawrong', '/spa', password='not-the-password-2')
        out = self.ask('spawrong')
        started = time.time()
        kind, msg = self.approve(out['request'])
        took = time.time() - started
        self.assertEqual(kind, 'bad', msg)
        self.assertIn('Spawrong portal said the user ID or password is wrong', msg)
        self.assertIn('pick the Spawrong portal login', msg)
        self.assertIn('site rejected user id or password', msg)
        self.assertLess(took, 12, 'stops when the site says why, instead of waiting out 15 s')
        st = self.status(out['request'])
        self.assertEqual((st['status'], st['reason']), ('failed', 'site_rejected_user_id_or_password'))
        self.assertNotIn('incorrect', json.dumps(st), "the site's own words never reach the droplet or the model")
        self.assertEqual(self.machine_page().evaluate('() => [...document.querySelectorAll("input[type=password]")].map(e => e.value.length)'), [])   # 1.7.1: page left
        self.page.goto(BASE + '/vault/approve/' + out['request'])
        self.assertIn('said the user ID or password is wrong', self.page.inner_text('#vault-approve'), 'the advice is still there after a reload')
        e = next(x for x in self.vault.entries() if x['site'] == 'spawrong')
        self.assertEqual((e['fails'], e['locked']), (1, False))

    def test_08d_a_login_without_a_user_id_is_caught_on_the_phone_and_on_the_machine(self):
        # the phone will not save it by accident
        msg = self.add_login('nouser', '/spa', user='', expect='bad')
        self.assertIn('Fill the User ID too', msg)
        self.assertFalse(any(x['site'] == 'nouser' for x in self.vault.entries()))
        self.assertIn('your iPhone first offers the login for this dashboard', self.page.inner_text('#va-tip'))
        # marked password-only, on a page that does have a user box: the machine refuses before typing anything
        before = len(self.got())
        self.add_login('nouser', '/spa', user='', nouser=True)
        e = next(x for x in self.vault.entries() if x['site'] == 'nouser')
        with self.vault.db() as db:
            blob = db.execute('SELECT blob FROM sealed WHERE entry=?', (e['id'],)).fetchone()['blob']
        data, _ = self.worker.vault.open_sealed(blob, e['id'], ('login',))
        self.assertEqual((data['username'], data.get('no_user')), ('', True))
        # an old login saved with no user ID and no mark (as 0.45.1 allowed): refused on the machine, nothing typed or sent
        self.add_login('olduser', '/spa', user='', nouser=True)
        out = self.ask('olduser')
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        real = self.worker.vault.open_sealed

        def strip_mark(*a):                                          # what a login saved by 0.45.1 opens to
            d, k = real(*a)
            d.pop('no_user', None)
            return d, k
        self.worker.vault.open_sealed = strip_mark
        try:
            kind, msg = self.approve(out['request'])
        finally:
            self.worker.vault.open_sealed = real
        self.assertEqual(kind, 'bad', msg)
        self.assertIn('Nothing was typed', msg)
        self.assertIn('saved without one', msg)
        self.assertEqual(self.status(out['request'])['reason'], 'no_user_id_saved')
        self.assertEqual(len(self.got()), before, 'nothing was submitted')
        self.assertEqual(self.machine_page().evaluate('() => [...document.querySelectorAll("input")].filter(e => e.value).length'), 0)
        self.assertIsNone(self.worker.vault.locked(SID))
        # a real password-only page signs in with the mark
        self.add_login('door', '/pw-only', user='', nouser=True)
        out = self.ask('door')
        kind, msg = self.approve(out['request'])
        self.assertEqual(kind, 'ok', msg)
        self.assertEqual(self.got()[-1], {'path': '/session', 'password': MARK})

    def test_08e_a_site_that_says_the_account_is_locked_stops_the_vault_at_once(self):
        self.add_login('locked', '/spa', user='locked@example.com')
        out = self.ask('locked')
        kind, msg = self.approve(out['request'])
        self.assertEqual(kind, 'bad', msg)
        self.assertIn('says the account is locked', msg)
        self.assertEqual(self.status(out['request'])['reason'], 'site_says_account_locked')
        e = next(x for x in self.vault.entries() if x['site'] == 'locked')
        self.assertTrue(e['locked'], 'one try, not three, when the site itself is counting')
        with self.assertRaisesRegex(ValueError, 'locked'):
            self.ask('locked')

    # ------------------------------------------------------------------ 08f-08l: site passkeys (0.46.0, worker 1.4.0)
    def test_08f_a_site_passkey_is_made_at_the_machine_kept_there_and_listed_after_the_phone_approves(self):
        before = len(Site.pk['creds'])
        rc, out, seen = self.add_passkey('pkdemo', LGOOD + '/pk/login', label='Passkey shop')
        self.assertEqual(rc, 0, out)
        self.assertEqual(seen['machine'], seen['phone'], 'the phone shows the code the machine printed')
        self.assertIn('localhost', seen['offer'])
        self.assertIn('Made a passkey for Passkey shop (localhost)', out)
        self.assertEqual(len(Site.pk['creds']), before + 1, 'the website registered the new passkey')
        rec = self.pk_record('pkdemo')
        self.assertTrue(rec and rec['confirmed'])
        self.assertEqual((rec['rp_id'], rec['login_url']), ('localhost', LGOOD + '/pk/login'))
        key = Path(TMP) / 'machine' / 'vault' / 'site-passkeys' / ('site-passkey-%s.json' % next(e for e, r in self.worker.vault.site_passkeys().items() if r['site'] == 'pkdemo'))
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
        e = next(x for x in self.vault.entries() if x['site'] == 'pkdemo')
        self.assertEqual((e['mode'], e['rp_id'], e['machines']), ('passkey', 'localhost', ['mac']))
        self.page.goto(BASE + '/vault')
        self.assertIn('passkey for localhost', self.page.inner_text('ul.vault >> nth=1'))
        with self.vault.db() as db:
            blob = db.execute('SELECT blob FROM sealed WHERE entry=?', (e['id'],)).fetchone()['blob']
        self.assertNotIn('privateKey', blob)
        self.assertEqual(json.loads(blob)['kind'], 'passkey')
        self.assertEqual([x['kind'] for x in self.vault.logins_for_model()['logins'] if x['site'] == 'pkdemo'], ['passkey'])

    def test_08g_a_passkey_sign_in_is_approved_on_the_phone_and_leaves_nothing_in_the_browser(self):
        n = len(Site.pk['signins'])
        count0 = self.worker.vault._secret_get('site-passkey-' + next(e for e, r in self.worker.vault.site_passkeys().items() if r['site'] == 'pkdemo'))['signCount']
        out = self.ask('pkdemo', 'order lunch')
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertIn('with its passkey', self.provider.messages[-1])
        self.assertIn('Chrome or Safari', self.provider.messages[-1])
        self.page.goto(BASE + '/vault/approve/' + out['request'])
        text = self.page.inner_text('#vault-approve')
        for want in ('Signs in on', LGOOD, 'own passkey for localhost', 'order lunch'):
            self.assertIn(want, text)
        kind, msg = self.approve(out['request'])
        self.assertEqual(kind, 'ok', msg)
        self.assertEqual(self.status(out['request'])['status'], 'signed_in')
        self.assertEqual(self.machine_page().url, LGOOD + '/home')
        self.assertEqual(len(Site.pk['signins']), n + 1, 'the website checked one real passkey signature')
        count1 = self.worker.vault._secret_get('site-passkey-' + next(e for e, r in self.worker.vault.site_passkeys().items() if r['site'] == 'pkdemo'))['signCount']
        self.assertGreater(count1, count0, 'the counter the site saw is kept for next time')
        self.assertIsNone(self.worker.vault.locked(SID))
        self.assertEqual(self.nothing_answers_passkeys(), 'AbortError', 'the key was removed from Chrome after the sign-in')
        self.assertEqual(len(Site.pk['signins']), n + 1)

    def test_08h_amazon_and_uber_shaped_pages_user_id_first_and_a_sign_in_link_to_another_host(self):
        rc, out, _ = self.add_passkey('pktwo', LGOOD + '/pk/two-step', user=USER)
        self.assertEqual(rc, 0, out)
        rc, out, _ = self.add_passkey('pkstart', GOOD + '/pk/start')
        self.assertEqual(rc, 0, out)
        for site in ('pktwo', 'pkstart'):
            with self.subTest(site):
                n = len(Site.pk['signins'])
                out = self.ask(site)
                self.assertEqual(out['status'], 'waiting_for_owner', out)
                kind, msg = self.approve(out['request'])
                self.assertEqual(kind, 'ok', msg)
                self.assertEqual(self.machine_page().url, LGOOD + '/home')
                self.assertEqual(len(Site.pk['signins']), n + 1)

    def test_08i_a_passkey_followed_by_a_one_time_code(self):
        rc, out, _ = self.add_passkey('pkcode', LGOOD + '/pk/login?code=1')
        self.assertEqual(rc, 0, out)
        out = self.ask('pkcode')
        kind, msg = self.approve(out['request'])
        self.assertEqual(kind, 'warn', msg)
        self.assertIn('one-time code', msg)
        self.page.fill('#vc-code', '246810')
        self.page.click('#vault-code-form button[type=submit]')
        self.page.wait_for_selector('#vault-msg.ok', timeout=40000)
        self.assertEqual(self.status(out['request'])['status'], 'signed_in')
        self.assertEqual(self.machine_page().url, LGOOD + '/home')

    def test_08j_a_hostile_droplet_cannot_point_a_site_passkey_elsewhere_or_use_it_unapproved(self):
        e = next(x for x in self.vault.entries() if x['site'] == 'pkdemo')
        with self.vault.db() as db:
            real = db.execute('SELECT blob FROM sealed WHERE entry=?', (e['id'],)).fetchone()['blob']
        n = len(Site.pk['signins'])
        # 1. the record rewritten to send the sign-in to a look-alike address
        forged = real.replace(LGOOD + '/pk/login', EVIL + '/pk/login')
        with self.vault.db() as db:
            db.execute('UPDATE sealed SET blob=? WHERE entry=?', (forged, e['id']))
        try:
            out = self.ask('pkdemo')
        finally:
            with self.vault.db() as db:
                db.execute('UPDATE sealed SET blob=? WHERE entry=?', (real, e['id']))
        self.assertEqual(out['status'], 'refused', out)
        self.assertIn('did not make', out['reason'])
        # 2. a prepared passkey sign-in, filled with no approval and with an approval for another request
        out = self.ask('pkdemo')
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertIn('no passkey approval', self.as_droplet({'action': 'fill', 'request': out['request'], 'sealed': real})['error'])
        self.assertIn('no open sign-in', self.as_droplet({'action': 'fill', 'request': out['request'], 'sealed': real})['error'], 'one try per request')
        self.assertEqual(len(Site.pk['signins']), n, 'the site never saw the passkey')
        self.vault.decline(out['request'])
        self.assertEqual(self.nothing_answers_passkeys(), 'AbortError')
        # 3. a record the machine never made (a new entry id) is refused
        fake = json.loads(real)
        fake['entry'] = 'f0' * 8
        r = self.as_droplet({'action': 'prepare', 'request': 'e1' * 8, 'entry': 'f0' * 8, 'session_id': SID,
                             'sealed': json.dumps(fake, sort_keys=True, separators=(',', ':'))})
        self.assertIn('not on this machine', r['error'])
        # 4. the machine refuses an owner approval it cannot verify when a new passkey is listed
        from vault_machine import VaultError
        entry = next(x for x, r in self.worker.vault.site_passkeys().items() if r['site'] == 'pkdemo')
        with self.assertRaises(VaultError):
            self.worker.vault.passkey_confirm(entry, {'record': 'x' * 64, 'assertion': {}})

    def test_08k_declining_on_the_phone_deletes_the_new_passkey_on_the_machine(self):
        files = set((Path(TMP) / 'machine' / 'vault' / 'site-passkeys').glob('*.json'))
        rc, out, seen = self.add_passkey('pkno', LGOOD + '/pk/login', approve=False)
        self.assertEqual(rc, 1, out)
        self.assertIn('Declined on the phone', out)
        self.assertIsNone(self.pk_record('pkno'))
        self.assertFalse(any(x['site'] == 'pkno' for x in self.vault.entries()))
        self.assertEqual(set((Path(TMP) / 'machine' / 'vault' / 'site-passkeys').glob('*.json')), files, 'its key file is gone')

    def test_08l_removing_a_passkey_login_on_the_phone_deletes_the_key_on_the_machine(self):
        e = next(x for x in self.vault.entries() if x['site'] == 'pkstart')
        entry = next(x for x, r in self.worker.vault.site_passkeys().items() if r['site'] == 'pkstart')
        self.page.goto(BASE + '/vault')
        self.page.once('dialog', lambda d: d.accept())
        self.page.click('button[data-body=\'{"id":"%s"}\']' % e['id'])
        self.page.wait_for_selector('#msg.ok')
        self.assertIn('The Mac deleted its key', self.page.inner_text('#msg'))
        self.assertIsNone(self.pk_record('pkstart'))
        self.assertIsNone(self.worker.vault._secret_get('site-passkey-' + entry))

    # ------------------------------------------------------------------ 09 a taken-over droplet
    def test_09_a_hostile_droplet_cannot_get_a_password_typed(self):
        e = next(x for x in self.vault.entries() if x['site'] == 'portal')
        with self.vault.db() as db:
            blob = db.execute('SELECT blob FROM sealed WHERE entry=? AND machine=?', (e['id'], 'mac')).fetchone()['blob']
        old = next(f for f in self.rec.fills if f['sealed'] == blob)            # a real, once-valid approval from test 03
        before = (len(self.got()), len(self.got(EVIL)))
        # 1. replay the old approved job as it was
        self.assertIn('no open sign-in', self.as_droplet(old)['error'])
        # 2. open a new sign-in and reuse the old approval for it
        rid = 'c1' * 8
        p = self.as_droplet({'action': 'prepare', 'request': rid, 'entry': e['id'], 'session_id': SID, 'sealed': blob})
        self.assertTrue(p['ok'], p)
        self.assertIn('did not verify', self.as_droplet({'action': 'fill', 'request': rid, 'sealed': blob, 'assertion': old['assertion']})['error'])
        # 3. no approval at all
        p = self.as_droplet({'action': 'prepare', 'request': rid, 'entry': e['id'], 'session_id': SID, 'sealed': blob})
        self.assertIn('no passkey approval', self.as_droplet({'action': 'fill', 'request': rid, 'sealed': blob})['error'])
        # 4. a sealed copy pointing somewhere else cannot be made by the droplet: change the address list and the seal breaks
        d = json.loads(blob)
        forged = json.dumps({**d, 'ct': d['ct'][:-6] + 'AAAAAA'})
        self.assertIn('could not be opened', self.as_droplet({'action': 'prepare', 'request': rid, 'entry': e['id'], 'session_id': SID, 'sealed': forged})['error'])
        # 5. the saved copy of another login cannot be swapped in after the page was prepared
        other = next(x for x in self.vault.entries() if x['site'] == 'twostep')
        with self.vault.db() as db:
            blob2 = db.execute('SELECT blob FROM sealed WHERE entry=?', (other['id'],)).fetchone()['blob']
        p = self.as_droplet({'action': 'prepare', 'request': rid, 'entry': e['id'], 'session_id': SID, 'sealed': blob})
        self.assertRegex(self.as_droplet({'action': 'fill', 'request': rid, 'sealed': blob2, 'assertion': old['assertion']})['error'], 'changed after|did not verify')
        # 6. an approval that arrives after three minutes
        out = self.ask('portal')
        real_now = self.worker.vault.now
        self.worker.vault.now = lambda: time.time() + 200
        try:
            kind, msg = self.approve(out['request'])
        finally:
            self.worker.vault.now = real_now
        self.assertEqual(kind, 'bad', msg)
        self.assertEqual(self.status(out['request'])['status'], 'refused')
        self.assertEqual((len(self.got()), len(self.got(EVIL))), before, 'in all six cases nothing was typed or sent')
        self.assertIsNone(self.worker.vault.locked(SID))

    # ------------------------------------------------------------------ 10 who may do what
    def test_10_only_a_passkey_session_can_change_or_approve(self):
        out = self.ask('twostep')
        ctx = self.browser.new_context(viewport={'width': 390, 'height': 844})
        try:
            page = ctx.new_page()
            page.goto(self.b.call('dashboard_link', {'return_link': True}, True)['link'])
            page.click('button[type=submit]')
            page.goto(BASE + '/vault')
            self.assertIn('needs a passkey sign-in', page.inner_text('body'))
            self.assertEqual(page.locator('#vault-add').count(), 0)
            page.goto(BASE + '/vault/approve/' + out['request'])
            self.assertEqual(page.locator('#vault-approve-btn').count(), 0)
            self.assertIn('/signin?next=/vault/approve/' + out['request'], page.content())
            csrf = page.get_attribute('meta[name=csrf]', 'content')
            for path, body in (('/vault/requests/%s/approve/begin' % out['request'], {}), ('/vault/entries/remove', {'id': 'x'}), ('/vault/machines/remove', {'machine': 'mac'}),
                               ('/vault/pair/begin', {'machine': 'mac'})):
                r = page.request.post(BASE + '/api' + path, data=json.dumps(body), headers={'Content-Type': 'application/json', 'X-Procurator-CSRF': csrf})
                self.assertEqual(r.status, 400, path)
                self.assertIn('passkey sign-in', r.json()['error'])
        finally:
            ctx.close()
        self.page.goto(BASE + '/vault/approve/' + out['request'])
        self.page.click('#vault-decline-btn')
        self.page.wait_for_selector('#vault-msg.warn')
        self.assertEqual(self.status(out['request'])['status'], 'declined')
        self.assertIsNone(self.worker.vault.locked(SID), 'declining releases the browser')
        # the cloud browser is not a place for vault sign-ins
        real = self.b.session
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'bb-cloud-session', 'status': 'open'}
        try:
            with self.assertRaisesRegex(ValueError, 'only in a home browser'):
                self.ask('portal')
        finally:
            self.b.session = real

    # ------------------------------------------------------------------ 11 the page on a phone
    def test_11_vault_pages_fit_a_phone_and_name_their_controls(self):
        for path in ('/vault',):
            self.page.goto(BASE + path)
            self.assertEqual(self.page.title(), 'Vault · PROCURATOR')
            wide = self.page.evaluate('''() => [...document.querySelectorAll('section.card')].filter(c => [...c.querySelectorAll('*')].some(e =>
                !e.closest('.scroll-x, pre') && e.offsetParent !== null && e.getBoundingClientRect().right > c.getBoundingClientRect().right + 1)).map(c => c.querySelector('h2').textContent)''')
            self.assertEqual(wide, [])
            unnamed = self.page.evaluate('''() => [...document.querySelectorAll('input:not([type=hidden]), select, textarea')].filter(e => {
                const lab = e.id && document.querySelector('label[for="' + CSS.escape(e.id) + '"]');
                return !(lab || e.closest('label') || e.getAttribute('aria-label')); }).map(e => e.outerHTML.slice(0, 80))''')
            self.assertEqual(unnamed, [])
        self.assertEqual(self.page.get_attribute('#va-pass', 'autocomplete'), 'current-password')
        self.assertEqual(self.page.get_attribute('#va-user', 'autocomplete'), 'username')

    # ------------------------------------------------------------------ 12 removing a machine
    def test_12_removing_the_machine_deletes_its_sealed_copies(self):
        self.add_login('gone', '/login')
        self.page.goto(BASE + '/vault')
        self.page.once('dialog', lambda d: d.accept())
        self.page.click('button[data-post="/vault/machines/remove"]')
        self.page.wait_for_selector('#msg.ok')
        with self.vault.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) n FROM sealed').fetchone()['n'], 0)
        with self.assertRaisesRegex(ValueError, 'not saved for the Mac'):
            self.ask('gone')

    # ------------------------------------------------------------------ 13 certificates
    def test_13_a_bad_certificate_is_refused_even_when_chrome_was_told_to_ignore_it(self):
        import datetime, ipaddress, ssl
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, '127.0.0.1')])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), False).sign(key, hashes.SHA256()))
        d = Path(TMP) / 'tls'
        d.mkdir()
        (d / 'c.pem').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        (d / 'k.pem').write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        site = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(str(d / 'c.pem'), str(d / 'k.pem'))
        site.socket = tls.wrap_socket(site.socket, server_side=True)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.shutdown)
        origin = 'https://127.0.0.1:%d' % site.server_address[1]
        for flags, reason in (([], 'page_did_not_load'), (['--ignore-certificate-errors'], 'certificate_problem')):
            with self.subTest(flags=flags):
                port = free_port()
                chrome = subprocess.Popen([CHROME, '--headless=new', '--remote-debugging-port=%d' % port, '--user-data-dir=%s/tls/p%d' % (TMP, port), '--no-sandbox',
                                           '--no-first-run'] + flags + ['about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    for _ in range(60):
                        with socket.socket() as sk:
                            if sk.connect_ex(('127.0.0.1', port)) == 0:
                                break
                        time.sleep(0.25)
                    inp = {'op': 'prepare', 'connectUrl': 'http://127.0.0.1:%d' % port, 'login_url': origin + '/login', 'origins': [origin]}
                    r = subprocess.run([NODE, str(WORKER_DIR / 'vault_driver.cjs')], input=json.dumps(inp), capture_output=True, text=True, timeout=60,
                                       env=dict(os.environ, PROCURATOR_PLAYWRIGHT_PATH=PWCORE))
                    out = json.loads(r.stdout.strip().splitlines()[-1])
                    self.assertEqual((out['ok'], out['reason']), (False, reason), out)
                finally:
                    chrome.terminate()
        self.assertEqual(Site.received.get(origin, []), [])

    # ------------------------------------------------------------------ 99 the marker search
    def test_99_the_marker_passwords_are_nowhere_on_the_droplet_or_in_what_the_model_saw(self):
        self.assertTrue(any(g.get('password') == MARK for g in self.got()), 'the battery really used the marker')
        needles = [MARK.encode(), MARK2.encode(), b'246810']
        droplet_files = [f for f in (Path(TMP) / 'droplet').rglob('*') if f.is_file()]
        self.assertGreater(len(droplet_files), 5)
        for f in droplet_files:
            data = f.read_bytes()
            for n in needles:
                self.assertNotIn(n, data, 'found in the droplet file %s' % f.name)
        everything = '\n'.join(self.rec.to_machine + self.rec.to_model + self.provider.messages)
        for n in (MARK, MARK2, '246810', USER):
            self.assertNotIn(n, everything, 'found in what the droplet relayed or the model saw')
        with self.vault.db() as db:
            audit = json.dumps([dict(r) for r in db.execute('SELECT * FROM audit')])
        for n in (MARK, MARK2, USER, '246810'):
            self.assertNotIn(n, audit)
        log = Path(TMP) / 'machine' / 'logs' / 'worker.log'
        if log.exists():
            self.assertNotIn(MARK, log.read_text())
        state = (Path(TMP) / 'machine' / 'vault' / 'state.json').read_text()
        self.assertNotIn(MARK, state)
        self.assertEqual(self.got(EVIL), [], 'the look-alike address never received anything')
        # 0.46.0: the site passkeys' private keys never left the machine
        keys = [json.loads(base64.b64decode(f.read_text()))['privateKey'] for f in (Path(TMP) / 'machine' / 'vault' / 'site-passkeys').glob('*.json')]
        self.assertTrue(keys, 'the battery really made site passkeys')
        for k in keys:
            for f in droplet_files:
                self.assertNotIn(k.encode(), f.read_bytes(), 'a site passkey found in the droplet file %s' % f.name)
            self.assertNotIn(k, everything)
            self.assertNotIn(k, (Path(TMP) / 'machine' / 'vault' / 'state.json').read_text())
        self.assertEqual(self.page_errors, [], 'no script errors on the phone pages')


if __name__ == '__main__':
    unittest.main()
