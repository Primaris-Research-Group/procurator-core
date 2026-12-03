"""Phone sign-in page (Nov 4: Browserbase live view has no phone keyboard; Leaveco login impossible)."""
import json
import socket
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch
from broker import Broker
import signin_page
from test_site_logins import SiteCloud, origin_of


class KeyCloud(SiteCloud):
    def __init__(self):
        super().__init__(); self.keys = []; self.login_result = {'ok': True, 'submitted': True}
        self.state = {'step': 'username', 'host': 'www.leaveco.example', 'options': ['Continue'], 'error': ''}
    def run(self, s, operation, **kw):
        if operation == 'owner_state':
            self.keys.append({'op': operation, **kw}); return {'ok': True, 'state': self.state}
        if operation == 'owner_choose':
            self.keys.append({'op': operation, **kw}); return {**self.login_result, 'state': self.state}
        if operation in ('owner_login', 'owner_code') and kw.get('with_state'):
            self.keys.append({'op': operation, **{k: v for k, v in kw.items() if k != 'with_state'}}); return {**self.login_result, 'state': self.state}
        if operation == 'owner_keys':
            self.keys.append(kw); return {'ok': True}
        if operation in ('owner_login', 'owner_code', 'owner_tap', 'owner_scroll'):
            self.keys.append({'op': operation, **kw}); return self.login_result if operation in ('owner_login', 'owner_code') else {'ok': True}
        if operation == 'owner_shot':
            self.shot_kw = kw
            import base64; return {'ok': True, 'image_b64': base64.b64encode(b'\xff\xd8\xff\xe0fake-jpeg').decode(), 'host': 'www.leaveco.example'}
        return super().run(s, operation, **kw)


def free_port():
    with socket.socket() as x:
        x.bind(('127.0.0.1', 0)); return x.getsockname()[1]


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = KeyCloud(); self.b = Broker(Path(self.tmp.name) / 'b.db', self.p)
        patcher = patch('broker.url', side_effect=origin_of); patcher.start(); self.addCleanup(patcher.stop)
        self.b.url_validator = origin_of
        self.port = free_port(); self.server = signin_page.start(self.b, self.port); self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.r = self.b.call('site_connect', {'site': 'leaveco'}, True)
        self.token = self.r['signin_url'].rsplit('/', 1)[1]
        self.base = f'http://127.0.0.1:{self.port}/assistant/signin/{self.token}'
    def get(self, url):
        try:
            with urllib.request.urlopen(url, timeout=5) as r: return r.status, dict(r.headers), r.read().decode()
        except urllib.error.HTTPError as e: return e.code, dict(e.headers), e.read().decode()
    def post(self, path, body, headers=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), method='POST',
                                     headers={'Content-Type': 'application/json', **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b'{}')
    def test_connect_returns_a_private_phone_link_and_stores_only_its_hash(self):
        self.assertTrue(self.r['signin_url'].startswith('https://assistant.example.com/assistant/signin/'))
        self.assertGreaterEqual(len(self.token), 40)
        row = self.b.sites.row('leaveco'); self.assertNotIn(self.token, json.dumps(row)); self.assertEqual(len(row['signin_hash']), 64)
    def test_page_shows_live_view_and_typing_bar_with_strict_headers(self):
        status, headers, body = self.get(self.base)
        self.assertEqual(status, 200)
        # Nov 5: no live-view iframe in the page itself (it blocked the iPhone keyboard); computers add it from data-live.
        self.assertNotIn('<iframe', body); self.assertIn('data-live="https://browserbase.com/private-fixture?navbar=false"', body)
        self.assertIn('id="screen"', body); self.assertIn("matchMedia('(hover: hover) and (pointer: fine)')", body)
        self.assertIn('autocomplete="current-password"', body); self.assertIn('I’m signed in', body)
        self.assertIn('autocomplete="username"', body); self.assertIn('autocomplete="one-time-code"', body)
        self.assertRegex(body, r'<form id="login" autocomplete="on">\s*<input id="username"[^>]*>\s*<input id="password" name="password" type="password"')
        csp = headers['Content-Security-Policy']; self.assertIn("frame-ancestors 'none'", csp); self.assertIn("img-src 'self'", csp); self.assertIn("script-src 'nonce-", csp)
        self.assertEqual(headers['Cache-Control'], 'no-store'); self.assertEqual(headers['Referrer-Policy'], 'no-referrer')
    def test_typing_goes_to_the_cloud_browser_and_is_not_kept(self):
        self.assertEqual(self.post('/keys', {'text': 'owner.p'}), (200, {'ok': True, 'message': 'Sent. Check the page.'}))
        self.post('/keys', {'key': 'Tab'}); self.post('/keys', {'clear': True})
        self.assertEqual([(k['text'], k['key'], k['clear']) for k in self.p.keys], [('owner.p', None, False), ('', 'Tab', False), ('', None, True)])
        with self.b.db() as db:
            dump = '\n'.join(str(tuple(r)) for t in ('site_logins', 'sessions', 'plans', 'task_events') for r in db.execute('SELECT * FROM ' + t))
        self.assertNotIn('owner.p', dump)
        for bad in [{'text': 'x' * 257}, {'text': 'a\nb'}, {'key': 'F12'}]:
            self.assertFalse(self.post('/keys', bad)[1]['ok'])
        self.assertEqual(self.post('/keys', {'text': 'x'}, {'Origin': 'https://evil.example'})[0], 403)
    def test_bad_or_expired_tokens_and_the_bot_get_nothing(self):
        status, _, body = self.get(f'http://127.0.0.1:{self.port}/assistant/signin/' + 'A' * 43)
        self.assertEqual(status, 410); self.assertIn('expired', body)
        with self.assertRaisesRegex(ValueError, 'Only the owner sign-in page'):
            self.b.call('site_signin_keys', {'token': self.token, 'text': 'x'})          # tools socket (the bot)
        with self.b.db() as db: db.execute('UPDATE site_logins SET signin_expires=?', (time.time() - 1,))
        self.assertIn('expired', self.post('/keys', {'text': 'x'})[1]['error']); self.assertEqual(self.p.keys, [])
    def test_im_signed_in_saves_the_login_once_and_tells_the_owner(self):
        status, out = self.post('/done', {})
        self.assertTrue(out['saved']); self.assertEqual(self.b.sites.row('leaveco')['status'], 'owner_connected')
        self.assertIn('Signed in to leaveco', self.p.messages[-1]); self.assertIn('same browser', self.p.messages[-1])
        self.assertIn('continues by itself', out['message'])
        # the browser the owner signed in to stays open for the assistant, and the gateway is told once to wake it
        sid = self.r['session_id']; self.assertEqual(self.b.session(sid)['status'], 'open')
        self.assertEqual(self.b.call('site_list', {})['sites'][0]['open_browser'], sid)
        self.assertEqual([e['browser'] for e in self.b.call('site_signin_events', {})['events']], [sid])
        self.assertEqual(self.b.call('site_signin_events', {})['events'], [])
        self.assertIn('expired', self.post('/keys', {'text': 'x'})[1]['error'])   # link is single-use

    def test_password_manager_sign_in_and_code_are_filled_by_the_server_and_not_kept(self):
        status, out = self.post('/login', {'username': 'owner.p', 'password': 'S3cret!pw'})
        self.assertEqual((status, out['ok']), (200, True)); self.assertEqual(out['message'], 'Sent.'); self.assertEqual(out['card']['step'], 'username')
        self.assertEqual(self.p.keys[-1], {'op': 'owner_login', 'username': 'owner.p', 'password': 'S3cret!pw'})
        self.assertTrue(self.post('/code', {'code': ' 482913 '})[1]['ok']); self.assertEqual(self.p.keys[-1], {'op': 'owner_code', 'code': '482913'})
        with self.b.db() as db:
            dump = '\n'.join(str(tuple(r)) for t in ('site_logins', 'sessions', 'plans', 'task_events') for r in db.execute('SELECT * FROM ' + t))
        self.assertNotIn('S3cret', dump); self.assertNotIn('482913', dump)
        # 0.34.4: the user ID alone is sent (email-first sites); nothing at all is refused before it reaches the browser
        n = len(self.p.keys)
        self.assertTrue(self.post('/login', {'username': 'a@b.com', 'password': ''})[1]['ok']); self.assertEqual(self.p.keys[-1], {'op': 'owner_login', 'username': 'a@b.com', 'password': ''})
        self.assertIn('Fill your user ID or your password', self.post('/login', {'username': '', 'password': ''})[1]['error']); self.assertEqual(len(self.p.keys), n + 1)
        self.assertFalse(self.post('/code', {'code': '12 34; drop'})[1]['ok'])
        self.p.login_result = {'ok': False, 'reason': 'no_login_form'}
        self.assertIn('Log in / Sign in link first', self.post('/login', {'username': 'a', 'password': 'b'})[1]['error'])
        with self.assertRaisesRegex(ValueError, 'Only the owner sign-in page'):
            self.b.call('site_signin_login', {'token': self.token, 'password': 'x'})

    def test_sign_in_card_says_what_the_site_asks_and_presses_its_buttons(self):
        # 0.34.4 (Nov 11, ChatGPT sign-in): words instead of a shrunken picture. State and choices ride on /login.
        status, _, body = self.get(self.base)
        self.assertIn('id="headline"', body); self.assertIn('<details id="pagebox">', body); self.assertIn("op:'state'", body)
        self.assertLess(body.index('id="login"'), body.index('id="screen"'))          # the card comes first, the picture is the fallback
        out = self.post('/login', {'op': 'state', 'narrow': True})[1]
        self.assertTrue(out['ok']); c = out['card']
        self.assertEqual((c['step'], c['host'], c['form']), ('username', 'www.leaveco.example', True)); self.assertIn('user ID or email', c['headline'])
        self.assertEqual(c['options'], [])                                             # the form's own Continue is not listed twice
        self.assertEqual(self.p.keys[-1], {'op': 'owner_state', 'viewport': 'mobile'}) # a phone asks for the page at phone width
        self.assertFalse(self.post('/login', {'op': 'state'})[1]['ok'])                # at most about one check a second
        self.p.state = {'step': 'choose', 'host': 'www.leaveco.example', 'options': ['Log in', 'Continue with Google', 'x' * 90], 'error': ''}
        out = self.post('/login', {'op': 'choose', 'label': 'Log in'})[1]
        self.assertTrue(out['ok']); self.assertEqual(self.p.keys[-1], {'op': 'owner_choose', 'label': 'Log in', 'with_state': True})
        self.assertEqual(out['card']['options'][:2], ['Log in', 'Continue with Google']); self.assertFalse(out['card']['form'])
        self.assertTrue(all(len(o) <= 60 for o in out['card']['options']))
        for bad in ({'op': 'choose'}, {'op': 'choose', 'label': 'a\nb'}, {'op': 'choose', 'label': 'x' * 61}):
            self.assertFalse(self.post('/login', bad)[1]['ok'])
        self.p.login_result = {'ok': False, 'reason': 'choice_gone'}
        out = self.post('/login', {'op': 'choose', 'label': 'Log in'})[1]; self.assertFalse(out['ok']); self.assertIn('no longer on the page', out['error']); self.assertIn('card', out)
        for action in ('site_signin_state', 'site_signin_choose'):
            with self.assertRaisesRegex(ValueError, 'Only the owner sign-in page'):
                self.b.call(action, {'token': self.token, 'label': 'Log in'})           # the bot never sees the card

    def test_card_names_steps_a_cloud_browser_cannot_finish_and_what_to_do(self):
        r = {'name': 'leaveco', 'kind': 'signin'}; card = self.b.sites.signin_card
        c = card(r, {'step': 'code', 'host': 'www.leaveco.example', 'options': ['Resend code', 'Verify'], 'error': 'That code\u202e has expired.' + 'x' * 300})
        self.assertIn('verification code', c['headline']); self.assertEqual(c['options'], ['Resend code']); self.assertFalse(c['form'])
        self.assertLessEqual(len(c['site_error']), 160); self.assertNotIn('\u202e', c['site_error'])
        c = card(r, {'step': 'unknown', 'host': 'auth.example.com', 'passkey': True, 'options': ['Try another way']})
        self.assertEqual(c['headline'], 'The site is asking for a passkey.'); self.assertIn('cannot be used by a cloud browser', c['notices'][0])
        self.assertIn('browser on your own computer', c['notices'][0]); self.assertNotIn('command', c); self.assertFalse(c['form']); self.assertFalse(c['finish'])
        c = card(r, {'step': 'password', 'host': 'accounts.google.com', 'provider': 'Google', 'refused': True})
        self.assertIn('Google’s own sign-in page', c['notices'][0]); self.assertIn('refused to sign in from this cloud browser', c['notices'][1]); self.assertNotIn('command', c)
        self.assertIn('CAPTCHA', card(r, {'step': 'username', 'challenge': True})['notices'][0])
        with patch.object(self.b, 'home_summary', return_value={'registered': True}):      # with a PC set up, the PC is the way out
            c = card(r, {'step': 'unknown', 'host': 'x.example', 'passkey': True})
            self.assertEqual(c['command'], '/homesignin leaveco'); self.assertIn('sign in on your PC instead', c['notices'][0])
            self.assertNotIn('command', card({'name': 'leaveco', 'kind': 'takeover'}, {'step': 'unknown', 'passkey': True}))
        c = card(r, {'step': 'approve', 'host': 'accounts.google.com', 'provider': 'Google'})
        self.assertIn('approve this sign-in', c['headline']); self.assertEqual(c['notices'], [])
        c = card(r, {'step': 'signed_in', 'host': 'www.leaveco.example'}); self.assertIn('Tap “I’m signed in” to save it', c['headline']); self.assertTrue(c['finish'])
        c = card({'name': 'leaveco', 'kind': 'takeover'}, {'step': 'unknown'}); self.assertIn('I’m done', c['headline'])
        c = card(r, 'garbage'); self.assertEqual(c['step'], 'unknown')                    # a driver answer that makes no sense shows the fallback
        c = card(r, {'step': 'evil', 'options': [5, None, 'Log in']}); self.assertEqual((c['step'], c['options']), ('unknown', ['Log in']))

    def test_phone_picture_taps_and_scrolls_reach_the_browser_and_only_the_owner(self):
        req = urllib.request.Request(self.base + '/shot?t=1&n=1')
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(r.headers['Content-Type'], 'image/jpeg'); self.assertTrue(r.read().startswith(b'\xff\xd8'))
            self.assertEqual(r.headers['Cache-Control'], 'no-store')
        self.assertEqual(self.p.shot_kw, {'viewport': 'mobile'})            # 0.34.4: a phone gets the page at phone width
        self.assertEqual(self.get(self.base + '/shot')[0], 429)            # at most about one picture a second
        self.assertEqual(self.post('/tap', {'x': 0.5, 'y': 0.25}), (200, {'ok': True}))
        self.assertEqual(self.p.keys[-1], {'op': 'owner_tap', 'x': 0.5, 'y': 0.25})
        self.assertTrue(self.post('/scroll', {'direction': 'down'})[1]['ok']); self.assertEqual(self.p.keys[-1], {'op': 'owner_scroll', 'direction': 'down'})
        for bad in ({'x': 2, 'y': 0}, {'x': 'a', 'y': 0}, {}):
            self.assertFalse(self.post('/tap', bad)[1]['ok'])
        self.assertFalse(self.post('/scroll', {'direction': 'left'})[1]['ok'])
        for action in ('site_signin_shot', 'site_signin_tap', 'site_signin_scroll'):
            with self.assertRaisesRegex(ValueError, 'Only the owner sign-in page'):
                self.b.call(action, {'token': self.token, 'x': 0.1, 'y': 0.1, 'direction': 'up'})      # the bot
        self.assertEqual(self.get(f'http://127.0.0.1:{self.port}/assistant/signin/' + 'A' * 43 + '/shot')[0], 410)

    def test_a_browser_on_the_pc_is_never_handed_to_a_sign_in_link(self):
        # 0.32.4 (Nov 9 Leaveco): after /weblane SITE cloud the open browser for the site was the PC's; the link opened it and showed
        # "no web live view". A sign-in link now always gets a cloud browser.
        self.post('/done', {}); sid = self.r['session_id']
        with self.b.db() as db: db.execute("UPDATE sessions SET provider_id=? WHERE id=?", ('home:pc1:' + sid, sid))
        closed = []
        patcher = patch.object(self.b.lanes, 'submit', side_effect=lambda m, op, payload, **kw: closed.append((m, op)) or {'ok': True})
        patcher.start(); self.addCleanup(patcher.stop)
        r = self.b.call('site_signin_request', {'site': 'leaveco'})
        self.assertTrue(r['sent']); self.assertNotEqual(r.get('browser'), sid)
        self.assertNotIn('already using', self.p.messages[-1])
        new = self.b.sites.row('leaveco')['session_id']
        self.assertNotEqual(new, sid); self.assertFalse(str(self.b.session(new)['provider_id']).startswith('home:'))
        self.assertNotEqual(self.b.session(sid)['status'], 'open')   # one browser at a time: the idle PC browser gives way, as any idle browser does
        token = self.p.messages[-1].split('/assistant/signin/')[1].split()[0]
        self.base = f'http://127.0.0.1:{self.port}/assistant/signin/{token}'
        self.assertEqual(self.get(self.base)[0], 200)
        again = self.b.call('site_signin_request', {'site': 'leaveco'})     # a second link goes to the same cloud browser
        self.assertNotEqual(again.get('browser'), sid)
        self.assertEqual(self.b.sites.row('leaveco')['session_id'], new)

    def test_expired_saved_login_is_signed_in_again_in_the_same_browser(self):
        # Nov 5 Leaveco: logins made in a separate private browser did not carry over, so the re-sign-in uses the bot's browser.
        self.post('/done', {}); sid = self.r['session_id']
        again = self.b.call('open', {'request_id': 'leaveco-open-9', 'url': 'https://www.leaveco.example/claims', 'site_login': 'leaveco'})
        self.assertEqual(again['id'], sid); self.assertTrue(again['reused_signed_in_browser'])
        self.p.snap.update({'url': 'https://www.leaveco.example/login', 'controls': [{'ref': 'e1', 'type': 'password', 'label': 'Password', 'tag': 'input'}]})
        snap = self.b.call('snapshot', {'id': sid})['snapshot']; self.assertIn('opens THIS browser', snap['site_login_guidance'])
        r = self.b.call('site_signin_request', {'site': 'leaveco'})
        self.assertTrue(r['sent']); self.assertEqual(r['browser'], sid); self.assertIn('Do not open a new browser', r['note'])
        self.assertIn('already using', self.p.messages[-1]); self.assertEqual(self.b.session(sid)['status'], 'open')
        with self.b.db() as db: self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone()[0], 1)
        with self.assertRaisesRegex(ValueError, 'signing in to .* privately'): self.b.call('snapshot', {'id': sid})
        token = self.p.messages[-1].split('/assistant/signin/')[1].split()[0]
        self.base = f'http://127.0.0.1:{self.port}/assistant/signin/{token}'
        self.assertEqual(self.get(self.base)[0], 200)
        self.p.snap.update({'url': 'https://www.leaveco.example/claims', 'controls': []})
        out = self.post('/done', {})[1]; self.assertTrue(out['saved'])
        self.assertEqual(self.b.sites.row('leaveco')['status'], 'owner_connected'); self.assertEqual(self.b.session(sid)['status'], 'open')
        self.assertNotIn('site_login_status', self.b.call('snapshot', {'id': sid})['snapshot'])
        self.assertEqual([e['browser'] for e in self.b.call('site_signin_events', {})['events']], [sid, sid])


if __name__ == '__main__':
    unittest.main()


class TakeoverPageTests(unittest.TestCase):
    """Nov 6 (Leaveco, live): takeover links were the raw Browserbase live view, which has no iPhone keyboard or password
    manager. Every takeover now opens the private phone page for THAT browser."""
    get, post = Tests.get, Tests.post
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = KeyCloud(); self.b = Broker(Path(self.tmp.name) / 'b.db', self.p)
        patcher = patch('broker.url', side_effect=origin_of); patcher.start(); self.addCleanup(patcher.stop)
        self.b.url_validator = origin_of
        self.port = free_port(); self.server = signin_page.start(self.b, self.port); self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.sid = self.b.call('open', {'request_id': 'leaveco-task-browser-1', 'url': 'https://www.leaveco.example/login'})['id']

    def takeover_token(self):
        out = self.b.call('takeover_request', {'id': self.sid})              # the bot's tool
        self.assertTrue(out['sent']); self.assertNotIn('http', json.dumps(out))   # the link never reaches the bot
        msg = self.p.messages[-1]
        self.assertIn('https://assistant.example.com/assistant/signin/', msg); self.assertNotIn('browserbase.com', msg)
        self.assertIn('password', msg.lower()); self.assertIn('I’m done', msg)
        return msg.split('/assistant/signin/')[1].split()[0]

    def test_bot_takeover_sends_the_phone_page_with_typing_and_password_manager(self):
        token = self.takeover_token()
        base = f'http://127.0.0.1:{self.port}/assistant/signin/{token}'
        status, _, body = self.get(base)
        self.assertEqual(status, 200); self.assertIn('Private browser: leaveco.example', body); self.assertIn('I’m done', body)
        self.assertIn('autocomplete="current-password"', body); self.assertIn('id="screen"', body); self.assertNotIn('<iframe', body)
        self.base = base
        self.assertTrue(self.post('/login', {'username': 'owner.p', 'password': 'S3cret!pw'})[1]['ok'])
        self.assertEqual(self.p.keys[-1]['op'], 'owner_login')
        self.assertTrue(self.post('/keys', {'text': '12345'})[1]['ok'])
        with self.b.db() as db:
            dump = '\n'.join(str(tuple(r)) for t in ('owner_pages', 'sessions', 'site_logins') for r in db.execute('SELECT * FROM ' + t))
        self.assertNotIn('S3cret', dump); self.assertNotIn(token, dump)
        status, out = self.post('/done', {})
        self.assertTrue(out['saved']); self.assertIn('continues by itself', out['message'])
        ev = self.b.call('site_signin_events', {})['events']
        self.assertEqual([(e['browser'], e['kind'], e['site']) for e in ev], [(self.sid, 'takeover', 'leaveco.example')])
        self.assertIn('expired', self.post('/keys', {'text': 'x'})[1]['error'])       # single use
        self.assertEqual(self.b.session(self.sid)['status'], 'open')                    # the owner finished in the bot's browser

    def test_only_the_newest_link_works_and_only_the_owner_gets_one(self):
        first = self.takeover_token(); second = self.takeover_token()
        self.assertEqual(self.get(f'http://127.0.0.1:{self.port}/assistant/signin/{first}')[0], 410)
        self.assertEqual(self.get(f'http://127.0.0.1:{self.port}/assistant/signin/{second}')[0], 200)
        with self.assertRaisesRegex(ValueError, 'only to the owner'):
            self.b.call('site_takeover_page', {'id': self.sid})                       # tools socket (the bot)
        page = self.b.call('site_takeover_page', {'id': self.sid}, True)              # /webtakeover (owner)
        self.assertTrue(page['page_url'].startswith('https://assistant.example.com/assistant/signin/')); self.assertGreater(page['minutes'], 0)

    def test_closed_or_home_browsers_get_no_page(self):
        with self.b.db() as db: db.execute("UPDATE sessions SET provider_id='home:pc:x' WHERE id=?", (self.sid,))
        with self.assertRaisesRegex(ValueError, 'PC at home'):
            self.b.call('site_takeover_page', {'id': self.sid}, True)
        with self.b.db() as db: db.execute("UPDATE sessions SET status='closed' WHERE id=?", (self.sid,))
        with self.assertRaisesRegex(ValueError, 'not open'):
            self.b.call('site_takeover_page', {'id': self.sid}, True)
