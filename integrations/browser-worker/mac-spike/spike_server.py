#!/usr/bin/env python3
"""Local test site for the Mac sign-in spike (browser plan 2026-11-15, Phase 0). Runs on 127.0.0.1 only.

Pages:
  /login                one-page sign-in (username + password)
  /login2               two-page sign-in: email first, then /login2/next asks for the password
  /account              "Signed in as spike-user" when the session cookie is valid, else a redirect to /login
  /logout               clears the session
The only accepted login is SPIKE_USER / the password in SPIKE_PASSWORD_FILE (generated per run by run-spike.sh).
Nothing here touches a real account. Usage: python3 spike_server.py PORT"""
import html, http.server, os, secrets, sys, urllib.parse

USER = os.environ.get('SPIKE_USER', 'spike-user')
PASSWORD = open(os.environ['SPIKE_PASSWORD_FILE']).read().strip() if os.environ.get('SPIKE_PASSWORD_FILE') else 'spike-password'
SESSIONS = set()

PAGE = '<!doctype html><html><head><meta charset="utf-8"><title>%s</title></head><body><main><h1>%s</h1>%s</main></body></html>'

def page(title, body):
    return (PAGE % (html.escape(title), html.escape(title), body)).encode()

LOGIN = ('<form method="post" action="/session"><label>Username <input name="username" id="username" autocomplete="username"></label>'
         '<label>Password <input type="password" name="password" id="password" autocomplete="current-password"></label>'
         '<button type="submit">Sign in</button></form>')
LOGIN2 = ('<form method="post" action="/login2/next"><label>Email or username <input name="username" id="username" autocomplete="username"></label>'
          '<button type="submit">Continue</button></form>')

def login2_next(user):
    return ('<form method="post" action="/session"><p>Signing in as %s</p>'
            '<input type="text" name="username" value="%s" autocomplete="username" hidden>'
            '<label>Password <input type="password" name="password" id="password" autocomplete="current-password"></label>'
            '<button type="submit">Sign in</button></form>') % (html.escape(user), html.escape(user, quote=True))

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body=b'', ctype='text/html; charset=utf-8', headers=()):
        self.send_response(code)
        self.send_header('Content-Type', ctype); self.send_header('Cache-Control', 'no-store')
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

    def session(self):
        for part in (self.headers.get('Cookie') or '').split(';'):
            k, _, v = part.strip().partition('=')
            if k == 'spike_sid' and v in SESSIONS:
                return v
        return None

    def form(self):
        n = min(int(self.headers.get('Content-Length') or 0), 8192)
        return {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode('utf8', 'replace')).items()}

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == '/login':
            return self.send(200, page('Spike sign-in', LOGIN))
        if path == '/login2':
            return self.send(200, page('Spike sign-in, step 1', LOGIN2))
        if path == '/account':
            if self.session():
                return self.send(200, page('Your account', '<p>Signed in as %s.</p><p><a href="/logout">Sign out</a></p>' % html.escape(USER)))
            return self.send(303, headers=[('Location', '/login')])
        if path == '/logout':
            SESSIONS.discard(self.session() or '')
            return self.send(303, headers=[('Location', '/login'), ('Set-Cookie', 'spike_sid=; Max-Age=0; Path=/')])
        if path == '/health':
            return self.send(200, b'ok', 'text/plain')
        return self.send(404, page('Not found', ''))

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        f = self.form()
        if path == '/login2/next':
            return self.send(200, page('Spike sign-in, step 2', login2_next(f.get('username', ''))))
        if path == '/session':
            if f.get('username') == USER and f.get('password') == PASSWORD:
                sid = secrets.token_urlsafe(24); SESSIONS.add(sid)
                # A persistent cookie, like "remember me": checks that the profile keeps it across a Chrome restart.
                return self.send(303, headers=[('Location', '/account'), ('Set-Cookie', 'spike_sid=%s; Max-Age=86400; Path=/; HttpOnly; SameSite=Lax' % sid)])
            return self.send(401, page('Wrong username or password', '<p><a href="/login">Try again</a></p>'))
        return self.send(404, page('Not found', ''))

if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()
