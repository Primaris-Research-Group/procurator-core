#!/usr/bin/env python3
"""PROCURATOR OAuth relay (0.57.4, plan C0): one fixed sign-in return address for every PROCURATOR server.

A shared Google (later Microsoft) app can list only fixed return addresses, but every PROCURATOR server has its own
(<ip>.sslip.io or the owner's domain). This relay is that fixed address: https://auth.assistant.example.com/oauth/callback.

    POST /register         {"origin": "https://box.example", "secret": "<base64url 32 bytes>"}
                           The relay asks https://box.example/assistant/dashboard/oauth/relay-check?c=<challenge> and expects
                           HMAC-SHA256(secret, challenge). Only the server that holds the secret AND answers at that origin
                           can register it. A new registration for the same origin replaces the old secret.
    GET  /oauth/callback   ?code=…&state=…  (or ?error=…&state=…) from the provider. state = <payload>.<mac>, payload =
                           base64url(JSON {"o": origin, "s": the server's own flow id}), mac = HMAC-SHA256(secret, payload).
                           The relay checks the origin is registered and the mac matches, then redirects the browser to
                           <origin>/assistant/dashboard/oauth/callback with the same query. Nothing else.
    GET  /health

What it never does: exchange a code, see a token, log a code or a state, store anything but origin -> secret. Without the
server's PKCE verifier (which never leaves the server) a code is useless to whoever reads it. Python standard library only.
"""
import base64
import hashlib
import hmac
import http.server
import json
import os
import re
import secrets
import socketserver
import sqlite3
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request

DB = os.environ.get('RELAY_DB', '/var/lib/procurator-oauth-relay/relay.sqlite3')
PORT = int(os.environ.get('RELAY_PORT', '3360'))
HOST = re.compile(r'^(?=.{4,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$')
B64 = re.compile(r'^[A-Za-z0-9_-]{20,200}$')
MAX_BOXES = 5000
REG_PER_HOUR = 20
CHECK_PATH = '/assistant/dashboard/oauth/relay-check'
BACK_PATH = '/assistant/dashboard/oauth/callback'
PASS_KEYS = ('code', 'state', 'error', 'error_description', 'scope', 'authuser', 'prompt', 'hd', 'iss')


def b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def origin_ok(origin):
    u = urllib.parse.urlsplit(origin or '')
    return (u.scheme == 'https' and u.hostname and HOST.match(u.hostname) and not u.path.strip('/') and not u.query and not u.fragment
            and not u.username and origin == 'https://%s%s' % (u.hostname, (':%d' % u.port) if u.port and u.port != 443 else ''))


def mac(secret_b64, payload):
    return b64e(hmac.new(b64d(secret_b64), payload.encode(), hashlib.sha256).digest())


def fetch_proof(origin, challenge, timeout=8):
    """The box's answer to a registration challenge (TLS checked). Raises on anything but 200."""
    req = urllib.request.Request(origin + CHECK_PATH + '?c=' + challenge, headers={'User-Agent': 'procurator-oauth-relay'})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        if r.status != 200:
            raise ValueError('status %d' % r.status)
        return r.read(200).decode().strip()


class Relay:
    def __init__(self, db=DB, now=time.time, proof=fetch_proof):
        self.db_path, self.now, self.proof = db, now, proof
        self.lock = threading.Lock()
        self.recent = {}                         # ip -> [registration times]
        os.makedirs(os.path.dirname(db) or '.', exist_ok=True)
        with self.db() as c:
            c.execute('CREATE TABLE IF NOT EXISTS boxes(origin TEXT PRIMARY KEY, secret TEXT, registered REAL, last_used REAL)')

    def db(self):
        c = sqlite3.connect(self.db_path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def register(self, body, ip=''):
        origin, secret = str(body.get('origin') or '').rstrip('/'), str(body.get('secret') or '')
        if not origin_ok(origin) or not B64.match(secret) or len(b64d(secret)) < 32:
            return 400, {'ok': False, 'error': 'origin must be https://host and secret 32+ random bytes, base64url'}
        with self.lock:
            t = [x for x in self.recent.get(ip, []) if x > self.now() - 3600]
            if len(t) >= REG_PER_HOUR:
                return 429, {'ok': False, 'error': 'too many registrations from this address; try in an hour'}
            self.recent[ip] = t + [self.now()]
        with self.db() as c:
            n = c.execute('SELECT COUNT(*) FROM boxes').fetchone()[0]
            known = c.execute('SELECT 1 FROM boxes WHERE origin=?', (origin,)).fetchone()
        if n >= MAX_BOXES and not known:
            return 503, {'ok': False, 'error': 'the relay is full'}
        challenge = secrets.token_urlsafe(24)
        try:
            got = self.proof(origin, challenge)
        except Exception:
            return 400, {'ok': False, 'error': 'could not reach %s%s over HTTPS' % (origin, CHECK_PATH)}
        if not hmac.compare_digest(got, mac(secret, challenge)):
            return 403, {'ok': False, 'error': 'that server did not prove it holds this secret'}
        with self.db() as c:
            c.execute('INSERT OR REPLACE INTO boxes VALUES(?,?,?,NULL)', (origin, secret, self.now()))
        return 200, {'ok': True, 'origin': origin}

    def callback(self, query):
        """(status, location or message). The browser is sent back only to a registered origin, with a state that origin signed."""
        state = (query.get('state') or [''])[0]
        payload, _, sig = state.partition('.')
        try:
            d = json.loads(b64d(payload))
            origin = str(d.get('o') or '')
        except (ValueError, TypeError, AttributeError):
            return 400, 'This sign-in link is not one PROCURATOR made. Start again from your dashboard.'
        with self.db() as c:
            row = c.execute('SELECT secret FROM boxes WHERE origin=?', (origin,)).fetchone()
        if not row or not sig or not hmac.compare_digest(sig, mac(row['secret'], payload)):
            return 400, 'This sign-in did not start on a PROCURATOR server this relay knows. Start again from your dashboard.'
        with self.db() as c:
            c.execute('UPDATE boxes SET last_used=? WHERE origin=?', (self.now(), origin))
        q = urllib.parse.urlencode([(k, v[0]) for k, v in query.items() if k in PASS_KEYS and v])
        return 302, origin + BACK_PATH + '?' + q


# 0.58.9: PROCURATOR's look (the landing page's). The page is whole in itself: this server serves no files, so the logo is written into
# it (the outline of integrations/web/assets/procurator-mark.svg, redrawn with fewer points) and the fonts are the device's own.
MARK = '''<svg class="mark" viewBox="0 0 761 761" width="36" height="36" aria-hidden="true"><path fill="#FFFFFF" fill-rule="evenodd" d="M232 739L232 664L253 684L508 684L684 510L684 484L738 432L739 533L532 740ZM169 678L142 652L142 275L279 138L482 138L620 275L620 370L566 421L565 299L459 193L302 193L197 299L196 706ZM95 605L23 533L23 229L230 22L532 22L739 228L739 258L684 310L684 252L508 77L253 77L78 252L78 510L106 539L107 542L106 614Z"/><path fill="#3BB8EE" fill-rule="evenodd" d="M232 740L232 664L253 684L509 684L684 510L684 484L739 432L739 533L532 740ZM536 735L739 533L738 432L684 484L684 510L508 684L253 684L232 664L232 739L532 740ZM169 679L142 651L142 274L279 138L483 138L620 275L620 370L565 422L565 299L459 193L303 193L197 298L197 705L196 705ZM197 502L197 299L302 193L459 193L565 299L566 421L620 370L620 275L482 138L279 138L142 275L142 652L196 706ZM268 624L300 457L284 438L276 425L269 409L264 391L263 376L264 352L269 333L273 321L285 300L301 282L320 268L339 259L364 253L389 252L408 255L429 262L451 275L464 286L473 296L482 308L490 322L497 348L499 359L499 381L493 409L482 432L462 457L495 624ZM95 605L23 532L22 229L230 22L532 22L738 227L739 258L684 311L683 252L508 78L253 78L78 252L78 510L107 539L106 615ZM106 614L106 539L78 510L78 252L253 77L508 77L684 252L684 310L739 258L739 228L532 22L230 22L23 229L23 533L99 608ZM429 569L404 431L419 422L425 416L432 407L438 398L444 376L444 366L442 352L437 340L430 330L420 321L412 315L401 310L388 307L366 309L349 315L334 327L323 346L318 362L319 384L326 402L333 412L339 418L358 431L332 568Z"/><path fill="#F1A429" fill-rule="evenodd" d="M563 546L493 477L509 457L523 432L565 471L739 308L739 382L566 547Z"/></svg>'''
PAGE = ('<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">'
        '<title>PROCURATOR sign-in</title><style>*{box-sizing:border-box}body{margin:0;min-height:100vh;color:#EDEFF3;font:16px/1.55 Montserrat,-apple-system,"Segoe UI",sans-serif;'
        'background:#0A0C12 radial-gradient(#1B2030 1px,transparent 1px) 0 0/28px 28px}header{background:#0A0C12;border-bottom:1px solid #1A1F2C}'
        'header div{max-width:1200px;margin:0 auto;padding:0 32px;min-height:72px;display:flex;align-items:center;gap:12px}header b{font-weight:600;letter-spacing:.1em}'
        'main{max-width:560px;margin:0 auto;padding:9vh 20px 60px}section{background:#141824;border:1px solid #1F2534;border-radius:14px;padding:32px}'
        '.k{font:500 12px/1 ui-monospace,Menlo,Consolas,monospace;letter-spacing:.12em;text-transform:uppercase;color:#F1A429;margin:0 0 14px}'
        'h1{font-size:30px;line-height:1.12;letter-spacing:-.03em;font-weight:600;margin:0 0 12px}p{margin:0}</style>'
        '<body><header><div>' + MARK + '<b>PROCURATOR</b></div></header><main><section><p class="k">Connections</p>'
        '<h1>PROCURATOR sign-in</h1><p>%s</p></section></main></body></html>')


def handler_for(relay):
    class H(http.server.BaseHTTPRequestHandler):
        server_version = 'procurator-oauth-relay'
        sys_version = ''

        def log_message(self, fmt, *args):        # path only, never the query (it carries the code)
            sys.stderr.write('%s %s %s\n' % (time.strftime('%Y-%m-%dT%H:%M:%S'), self.command, self.path.split('?')[0]))

        def send(self, code, body, ctype='text/html; charset=utf-8', location=None):
            data = body.encode()
            self.send_response(code)
            if location:
                self.send_header('Location', location)
            for k, v in (('Content-Type', ctype), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'), ('Referrer-Policy', 'no-referrer'),
                         ('X-Content-Type-Options', 'nosniff'), ('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'"), ('X-Frame-Options', 'DENY')):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path, _, qs = self.path.partition('?')
            if path == '/health':
                return self.send(200, '{"ok":true}', 'application/json')
            if path == '/oauth/callback':
                code, out = relay.callback(urllib.parse.parse_qs(qs))
                return self.send(302, '', location=out) if code == 302 else self.send(code, PAGE % out)
            return self.send(404, PAGE % 'Not found.')

        def do_POST(self):
            if self.path != '/register' or (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
                return self.send(404, '{"ok":false}', 'application/json')
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n)) if 0 < n <= 2048 else None
            except ValueError:
                body = None
            if not isinstance(body, dict):
                return self.send(400, '{"ok":false,"error":"bad request"}', 'application/json')
            ip = (self.headers.get('X-Forwarded-For') or self.client_address[0]).split(',')[0].strip()
            code, out = relay.register(body, ip)
            return self.send(code, json.dumps(out), 'application/json')
    return H


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def main():
    srv = Server(('127.0.0.1', PORT), handler_for(Relay()))
    sys.stderr.write('procurator-oauth-relay on 127.0.0.1:%d\n' % PORT)
    srv.serve_forever()


if __name__ == '__main__':
    main()
