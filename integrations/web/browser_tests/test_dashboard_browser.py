"""Dashboard browser regression suite (0.44.1, Nov 21 2026): the frontend audit's findings, driven in a real Chrome.

Runs the real dashboard server on http://localhost:<port> (a secure context, so passkeys work) with synthetic data, a
virtual WebAuthn authenticator, and a stand-in for the gateway plugin that can delay, conflict or fail on purpose.
Needs Python Playwright and Chrome:  python3 -m pip install playwright && python3 -m playwright install chromium
Run:  cd integrations/web && python3 browser_tests/test_dashboard_browser.py
The folder has no __init__.py on purpose: the deploy-time `python3 -m unittest` run never imports it (it sets the
dashboard origin to http://localhost for its own server). Skipped (not failed) when Playwright is missing.
"""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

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


PORT = free_port()
os.environ['PROCURATOR_PUBLIC_BASE'] = 'http://localhost:%d' % PORT

import dashboard  # noqa: E402  (after the origin is set)
import test_dashboard as TD  # noqa: E402
from broker import Broker  # noqa: E402

BASE = 'http://localhost:%d%s' % (PORT, dashboard.ROOT)
C1 = 'c' * 40
WIDTHS = (320, 390, 768, 1280)


def job(i, **kw):
    return {'id': '%016x' % (0xb000000000000000 + i), 'status': 'done', 'createdAt': int(time.time() * 1000) - i * 60000,
            'plan': {'repo': 'owner/demo', 'base': 'main', 'agent': 'claude', 'title': 'Build number %d' % i, 'goal': 'Do the thing %d well.' % i,
                     'acceptance': ['it works'], 'paths': [], 'max_minutes': 30}, **kw}


class Plugin:
    """Answers owner build actions like builds.mjs; `rules` decide delays, conflicts and failures per kind."""
    def __init__(self, dash):
        self.dash, self.seen, self.rules, self.stop = dash, [], {}, False
        self.on_action = None
        self.t = threading.Thread(target=self.run, daemon=True)
        self.t.start()

    def run(self):
        while not self.stop:
            for a in self.dash.actions.wait(0.3)['actions']:
                self.seen.append(a)
                rule = self.rules.get(a['kind'], {})
                time.sleep(rule.get('delay', 0))
                if self.on_action:
                    self.on_action(a)
                rec = rule.get('receipt') or {'ok': True, 'status': 'running', 'message': a['kind'] + ' done'}
                self.dash.actions.done(a['request_id'], rec)

    def close(self):
        self.stop = True
        self.t.join(2)


@unittest.skipIf(sync_playwright is None, 'Playwright is not installed')
class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.state = root / 'state'
        cls.b = Broker(root / 'browser.sqlite3', TD.Provider())
        TD.seed_state(cls.state)
        cls.dash = dashboard.Dashboard(cls.b, cls.state, str(root / 'dashboard.sqlite3'))
        cls.b.dashboard = cls.dash
        cls.b.missions.checks = cls.dash.checks
        cls.b.missions.quiet = cls.dash.paused_all
        cls.server = dashboard.Server(('127.0.0.1', PORT), dashboard.handler_for(cls.dash))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.plugin = Plugin(cls.dash)
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(channel='chrome' if Path('/usr/bin/google-chrome').exists() else None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.plugin.close()
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    # ------------------------------------------------------------------ fixtures
    def setUp(self):
        self.plugin.rules, self.plugin.on_action = {}, None
        self.seed([job(1)])
        self.ctx = self.browser.new_context(viewport={'width': 1280, 'height': 900})
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(8000)
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))

    def tearDown(self):
        self.ctx.close()
        self.assertEqual(self.errors, [], 'no script errors on the page')

    def seed(self, jobs, reports=None, builders=None):
        st = self.state / 'procurator-build'
        (st / 'jobs.json').write_text(json.dumps({'jobs': jobs}))
        for jid, r in (reports or {}).items():
            (st / 'reports' / (jid + '.json')).write_text(json.dumps(r))
        for name, b in (builders or {'mac': {'label': 'Mac', 'seen_at': time.time() * 1000, 'repos': ['owner/demo'], 'contract': 2}}).items():
            (st / 'builders' / (name + '.json')).write_text(json.dumps(b))

    def telegram_login(self):
        link = self.b.call('dashboard_link', {'return_link': True}, True)['link']
        self.page.goto(link)
        self.page.click('button[type=submit], input[type=submit]')
        self.page.wait_for_url(re.compile(re.escape(BASE) + r'/?$'))

    def passkey_login(self, enroll=True):
        cdp = self.ctx.new_cdp_session(self.page)
        cdp.send('WebAuthn.enable')
        cdp.send('WebAuthn.addVirtualAuthenticator', {'options': {'protocol': 'ctap2', 'transport': 'internal', 'hasResidentKey': True,
                                                                  'hasUserVerification': True, 'isUserVerified': True, 'automaticPresenceSimulation': True}})
        if enroll:
            for p in self.dash.passkeys.active():
                self.dash.passkeys.revoke(p['cred_id'])
            self.page.goto(BASE + '/passkey/enroll/' + self.dash.passkeys.enroll_link())
            self.page.click('#pk-enroll')
            self.page.wait_for_selector('#codes:not([hidden])')
        return cdp

    def marker(self):
        """Set a value that a page reload would erase."""
        self.page.evaluate('window.__noReload = 1')

    def reloaded(self):
        return self.page.evaluate('window.__noReload !== 1')

    def overflow(self, selector='section.card'):
        """Cards whose content is wider than the card (beyond tables, charts, logs and code that scroll on purpose)."""
        return self.page.evaluate('''sel => [...document.querySelectorAll(sel)].filter(c => {
            if (c.offsetParent === null) return false;
            const allowed = [...c.querySelectorAll('pre, svg.chart, .scroll-x, .plog, img.live')];
            const wide = [...c.querySelectorAll('*')].filter(e => !allowed.some(a => a.contains(e)) && e.getBoundingClientRect().right > c.getBoundingClientRect().right + 1 && e.offsetParent !== null);
            return wide.length > 0;
        }).map(c => (c.querySelector('h2')||{}).textContent || c.className)''', selector)

    # ------------------------------------------------------------------ FE-01 stale question keeps the answer
    @unittest.skipUnless(__import__('addons').has('x'), 'PROCURATOR-X is not installed (0.46.1: build pages are the add-on)')
    def test_fe01_stale_question_keeps_the_typed_answer(self):
        w = job(2, status='waiting_owner')
        self.seed([w], {w['id']: {'status': 'waiting_owner', 'question': 'Keep the old API?'}})

        def newer(a):
            (self.state / 'procurator-build' / 'reports' / (w['id'] + '.json')).write_text(json.dumps({'status': 'waiting_owner', 'question': 'Which port should it use?'}))
        self.plugin.on_action = newer
        self.plugin.rules = {'answers': {'receipt': {'error': 'The builder asked a newer question. Read it and answer again.', 'conflict': True}}}
        self.passkey_login()
        self.page.goto(BASE + '/builds/' + w['id'])
        self.marker()
        self.page.fill('#b-answer-text', 'Yes, keep it and add a deprecation note.')
        self.page.click('#b-answer button[type=submit]')
        self.page.wait_for_selector('text=Which port should it use?', timeout=8000)
        time.sleep(3)
        self.assertFalse(self.reloaded(), 'no reload after a conflict')
        self.assertEqual(self.page.input_value('#b-answer-text'), 'Yes, keep it and add a deprecation note.')
        self.assertIn('newer question', self.page.inner_text('#b-msg'))
        answers = [a for a in self.plugin.seen if a['kind'] == 'answers']
        self.assertEqual(len(answers), 1, 'nothing is resent by itself')

    # ------------------------------------------------------------------ FE-02 one intent, one request
    @unittest.skipUnless(__import__('addons').has('x'), 'PROCURATOR-X is not installed (0.46.1: build pages are the add-on)')
    def test_fe02_a_fast_repeat_sends_one_note(self):
        r = job(3, status='running')
        self.seed([r], {r['id']: {'status': 'running'}})
        self.plugin.rules = {'notes': {'delay': 2}}
        self.passkey_login()
        self.page.goto(BASE + '/builds/' + r['id'])
        self.page.fill('#b-note-text', 'Also update the README.')
        btn = self.page.locator('#b-note button[type=submit]')
        btn.click()
        btn.click(force=True, no_wait_after=True)
        self.page.press('#b-note-text', 'Enter')
        self.page.wait_for_selector('#b-msg.ok', timeout=10000)
        time.sleep(0.5)
        notes = [a for a in self.plugin.seen if a['kind'] == 'notes' and a['body']['id'] == r['id']]
        self.assertEqual(len(notes), 1, [a['request_id'] for a in notes])

    def test_fe02_shared_forms_post_once(self):
        self.telegram_login()
        posts = []
        self.page.on('request', lambda q: posts.append(q.url) if q.method == 'POST' and q.url.endswith('/api/settings') else None)
        self.page.route('**/api/settings', lambda route: (time.sleep(1.5), route.continue_()))
        self.page.goto(BASE + '/settings')
        form = self.page.locator('form[data-post="/settings"]').first
        form.locator('button[type=submit], button:not([type])').first.click()
        form.locator('button[type=submit], button:not([type])').first.click(force=True, no_wait_after=True)
        time.sleep(2.5)
        self.assertEqual(len(posts), 1, posts)

    # ------------------------------------------------------------------ FE-03 packet validation follows the current selection
    def test_fe03_late_validation_of_an_older_selection_is_ignored(self):
        self.telegram_login()
        self.page.add_init_script('''(() => { const f = window.fetch; window.fetch = async (u, o) => {
            if (String(u).includes('/packets/validate')) { const b = JSON.parse(o.body); const names = Object.keys(b.files);
              await new Promise(r => setTimeout(r, names.includes('older.md') ? 1500 : 100)); }
            return f(u, o); }; })()''')
        self.page.goto(BASE + '/packets')
        doc = lambda name: {'name': name, 'mimeType': 'text/markdown', 'buffer': ('# %s\n\nMission: %s\n\n## Goal\nCheck the %s packet.\n\n## Done when\n- it is checked\n' % (name, name[:-3], name)).encode()}
        self.page.set_input_files('#packet-files', [doc('older.md')])
        time.sleep(0.2)
        self.page.set_input_files('#packet-files', [doc('newer.md')])
        time.sleep(2.5)
        self.assertIn('newer.md', self.page.inner_text('#packet-list'))
        self.assertNotIn('older.md', self.page.inner_text('#packet-list'))
        mission = self.page.locator('#packet-mission')
        if mission.count():
            self.assertNotEqual(mission.input_value(), 'older')
        self.assertNotIn('older', self.page.inner_text('#packet-report'))

    # ------------------------------------------------------------------ FE-04 expired sessions and lost connections are visible
    @unittest.skipUnless(__import__('addons').has('x'), 'PROCURATOR-X is not installed (0.46.1: build pages are the add-on)')
    def test_fe04_signed_out_and_offline_are_shown_and_block_actions(self):
        w = job(4, status='waiting_owner')
        self.seed([w], {w['id']: {'status': 'waiting_owner', 'question': 'Keep the old API?'}})
        self.passkey_login()
        self.page.goto(BASE + '/builds/' + w['id'])
        self.page.fill('#b-answer-text', 'draft answer')
        self.ctx.set_offline(True)
        self.page.wait_for_selector('text=/connection lost/i', timeout=9000)
        self.ctx.set_offline(False)
        self.page.wait_for_selector('text=/connection lost/i', state='detached', timeout=9000)
        self.dash.sessions.logout_all()
        self.page.wait_for_selector('text=/signed out/i', timeout=9000)
        self.assertEqual(self.page.input_value('#b-answer-text'), 'draft answer', 'the draft stays')
        self.assertTrue(self.page.locator('#b-answer button[type=submit]').is_disabled())
        link = self.page.locator('a:has-text("Sign in")').first
        self.assertIn('/signin?next=', link.get_attribute('href'))

    # ------------------------------------------------------------------ FE-05 a failed approval can be retried
    @unittest.skipUnless(__import__('addons').has('x'), 'PROCURATOR-X is not installed (0.46.1: build pages are the add-on)')
    def test_fe05_a_failed_approval_restores_the_button(self):
        p = job(5, status='pending', hash='d' * 16, expiresAt=int(time.time() * 1000) + 1800000)
        p['plan']['base_commit'] = C1
        self.seed([p])
        self.plugin.rules = {'approve': {'receipt': {'error': 'The relay is busy. Nothing was queued.'}}}
        self.passkey_login()
        self.page.goto(BASE + '/builds/' + p['id'])
        self.page.click('#b-approve')
        self.page.wait_for_selector('text=The relay is busy', timeout=10000)
        time.sleep(0.5)
        self.assertTrue(self.page.locator('#b-approve').is_enabled())

    # ------------------------------------------------------------------ FE-06 current section and failures visible on phones
    def test_fe06_current_section_and_failures_visible_at_every_width(self):
        self.seed([job(i, status='failed') for i in range(6)], {job(0)['id']: {'status': 'failed', 'pr_url': 'https://github.com/owner/demo/pull/9',
                   'tests': {'status': 'failed', 'state': 'failed', 'command': 'pytest', 'failures': [{'name': 't', 'since': 'new'}]}}})
        self.passkey_login()
        for w in WIDTHS:
            self.page.set_viewport_size({'width': w, 'height': 800})
            for route, label in ((('/builds', 'Builds'),) if __import__('addons').has('x') else ()) + (('/settings', 'Settings'), ('/library', 'Library'), ('/usage', 'Usage'), ('/setup', 'Setup')):
                self.page.goto(BASE + route)
                cur = self.page.locator('[aria-current="page"]:visible').first
                self.assertTrue(cur.count(), '%s at %d: a visible current-section marker' % (route, w))
                box = cur.bounding_box()
                self.assertTrue(box and box['x'] >= 0 and box['x'] + box['width'] <= w + 1, '%s at %d: current section on screen' % (route, w))
                self.assertIn(label, cur.inner_text())
                self.assertEqual(self.overflow(), [], '%s at %d: cards fit' % (route, w))
            if not __import__('addons').has('x'):
                continue
            self.page.goto(BASE + '/builds')
            chip = self.page.locator('text=/tests failed/i').first
            box = chip.bounding_box()
            self.assertTrue(box and box['x'] + box['width'] <= w + 1, 'failed tests visible at %d without sideways scrolling' % w)

    # ------------------------------------------------------------------ FE-07 contrast of primary buttons
    def test_fe07_primary_buttons_meet_contrast_in_both_themes(self):
        self.passkey_login()
        for scheme in ('light', 'dark'):
            self.page.emulate_media(color_scheme=scheme)
            self.page.goto(BASE + '/settings')
            ratios = self.page.evaluate('''() => {
                const lum = c => { const m = c.match(/\\d+(\\.\\d+)?/g).slice(0, 3).map(Number).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
                                   return .2126 * m[0] + .7152 * m[1] + .0722 * m[2]; };
                return [...document.querySelectorAll('button.primary, a.button')].filter(b => b.offsetParent).map(b => {
                  let bg = b, s = getComputedStyle(b);
                  while (bg && /rgba\(.*, 0\)$|transparent/.test(getComputedStyle(bg).backgroundColor)) bg = bg.parentElement;
                  const a = lum(s.color), c = lum(getComputedStyle(bg || document.body).backgroundColor);
                  return [b.textContent.trim(), (Math.max(a, c) + .05) / (Math.min(a, c) + .05)]; }); }''')
            self.assertTrue(ratios, 'buttons found')
            for label, r in ratios:
                self.assertGreaterEqual(r, 4.5, '%s button "%s": %.2f:1' % (scheme, label, r))

    # ------------------------------------------------------------------ FE-08 names, titles, current page, status regions
    def test_fe08_every_route_names_its_controls_and_location(self):
        self.passkey_login()
        titles = set()
        for slug, label in dashboard.TABS:
            self.page.goto(BASE + '/' + slug)
            title = self.page.title()
            self.assertIn(label, title)
            titles.add(title)
            self.assertEqual(self.page.locator('nav [aria-current="page"]').first.inner_text().strip(), label)
            unnamed = self.page.evaluate('''() => [...document.querySelectorAll('input:not([type=hidden]), select, textarea')].filter(e => {
                if (e.closest('[hidden]')) return false;
                const id = e.id, lab = id && document.querySelector('label[for="' + CSS.escape(id) + '"]');
                return !(lab || e.closest('label') || e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.title);
              }).map(e => e.outerHTML.slice(0, 120))''')
            self.assertEqual(unnamed, [], label)
            self.assertEqual(self.page.locator('#msg').get_attribute('role'), 'status')
            self.assertTrue(self.page.locator('a.skip').count(), 'skip link on ' + label)
        self.assertEqual(len(titles), len(dashboard.TABS))

    # ------------------------------------------------------------------ FE-09 signed-out deep links
    def test_fe09_signed_out_page_links_to_passkey_sign_in_and_returns(self):
        cdp = self.passkey_login()
        self.ctx.clear_cookies()
        self.page.goto(BASE + '/settings')
        link = self.page.locator('a:has-text("Sign in with a passkey")')
        self.assertEqual(link.count(), 1)
        link.click()
        self.page.click('#pk-signin')
        self.page.wait_for_url(BASE + '/settings', timeout=10000)
        self.ctx.clear_cookies()
        self.page.goto(BASE + '/signin?next=https://evil.example/')
        self.page.click('#pk-signin')
        self.page.wait_for_url(re.compile(re.escape(BASE) + r'/?$'), timeout=10000)

    # ------------------------------------------------------------------ FE-10 Overview attention refreshes and says when
    @unittest.skipUnless(__import__('addons').has('x'), 'PROCURATOR-X is not installed (0.46.1: build pages are the add-on)')
    def test_fe10_overview_attention_refreshes_with_its_age(self):
        self.seed([job(7)])
        self.passkey_login()
        self.page.clock.install()
        self.page.goto(BASE + '/')
        self.assertEqual(self.page.locator('text=Needs your answer').count(), 0)
        w = job(8, status='waiting_owner')
        self.seed([job(7), w], {w['id']: {'status': 'waiting_owner', 'question': 'Ship it?'}})
        self.page.clock.fast_forward(31000)
        self.page.wait_for_selector('text=Needs your answer', timeout=8000)
        self.assertRegex(self.page.inner_text('#att-age'), r'(?i)updated')


    # ------------------------------------------------------------------ 0.45.1: links opened inside Telegram
    def test_in_app_browser_is_told_to_open_safari_and_safari_is_not(self):
        """Live test Nov 21: Telegram's built-in browser on iOS cannot use passkeys and has its own cookies."""
        in_app = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148'
        safari = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1'
        for ua, want in ((in_app, 1), (safari, 0)):
            ctx = self.browser.new_context(user_agent=ua, viewport={'width': 390, 'height': 844})
            try:
                page = ctx.new_page()
                page.goto(BASE + '/signin?next=/vault')
                self.assertEqual(page.locator('#open-in-safari').count(), want, ua)
                if want:
                    self.assertIn('Chrome or Safari', page.inner_text('#open-in-safari'))
                    self.assertTrue(page.locator('#open-in-safari button:has-text("Copy link")').is_visible())
                page.goto(BASE + '/settings')
                self.assertIn('Chrome or Safari', page.inner_text('body'), 'the signed-out page says it too')
                self.assertEqual(page.evaluate('getComputedStyle(document.querySelector("a")).backgroundColor'), 'rgb(241, 164, 41)', 'its own layout now applies')
            finally:
                ctx.close()

    # ------------------------------------------------------------------ 0.59.1: buttons on pages without an approval box
    def signed_in_with_a_passkey(self):
        self.telegram_login()
        self.passkey_login()

    def test_machines_and_phone_buttons_reach_the_server(self):
        """The post function was set after a line that returns on every page without an approval box: "post is not a function" on
        Machines, "Reload the page." on Phone. No test pressed them."""
        asked = []

        def applier(action, payload, timeout_s=60):
            asked.append((action, payload))
            if action == 'phone_numbers':
                return {'owned': [{'sid': 'PN' + '1' * 32, 'number': '+16145550101', 'voice': True, 'webhook': '', 'routed_elsewhere': False}], 'available': [], 'monthly_usd': None, 'trial': False, 'line': None}
            return {'number': payload.get('number'), 'state': 'working'}
        st = {'connected': True, 'trial': False, 'line': None, 'account': 'ACaaaa…aaaa'}
        with mock.patch.object(type(self.dash), 'phone_applier', lambda d: applier), mock.patch.object(type(self.dash), 'phone_status', lambda d: dict(st)), \
                mock.patch.object(type(self.dash.api_keys), 'saved', lambda k, n: True):
            self.signed_in_with_a_passkey()
            self.page.goto(BASE + '/phone')
            self.assertEqual(self.page.evaluate('typeof (window.procuratorVault||{}).post'), 'function')
            self.page.click('button[data-phone-numbers]')
            self.page.click('#phone-numbers button[data-number]')
            self.page.wait_for_function("document.querySelector('#phone-msg').textContent.includes('is chosen')")
            self.assertEqual([a for a, _ in asked], ['phone_numbers', 'phone_choose'])
            st['line'] = '+16145550101'
            with mock.patch.object(type(self.dash), 'calls_status', lambda d: {'state': 'off'}):
                self.page.goto(BASE + '/phone')
                self.page.fill('#calls input[name=cell]', '(614) 555-0123')
                self.page.click('#calls button:has-text("Turn on calls")')
                self.page.wait_for_function("document.querySelector('#phone-msg').textContent.includes('being turned on')")
            self.assertEqual(asked[-1][0], 'phone_on')
            self.assertEqual((asked[-1][1]['cell'], asked[-1][1]['move']), ('(614) 555-0123', False))
            steps = [{'state': 'working', 'text': 'Installing the phone service'}, {'state': 'on'}]
            now = {'i': 0}
            with mock.patch.object(type(self.dash), 'calls_status', lambda d: steps[now['i']]):
                self.page.goto(BASE + '/phone')
                self.page.wait_for_selector('#calls-step:has-text("Installing the phone service")')
                now['i'] = 1
                self.page.wait_for_selector('#calls[data-calls=on]', timeout=15000)      # the page follows it by itself
            self.page.goto(BASE + '/machines')
            self.assertEqual(self.page.evaluate('typeof (window.procuratorVault||{}).post'), 'function')
            self.page.click('button:has-text("Make a join code")')
            self.page.wait_for_selector('#join-line:not([hidden])')
            self.assertRegex(self.page.inner_text('#join-line'), r'^Join line \(15 minutes, once\): \S+')

    def test_the_phone_switches_save_at_once_in_both_languages(self):
        """0.59.1: orders by phone, and the greeting in both languages."""
        asked, now = [], {'state': 'on', 'orders': True, 'both': True}

        def applier(action, payload, timeout_s=60):
            asked.append((action, payload))
            now.update(payload)
            return {k: now[k] for k in ('orders', 'both')}
        st = {'connected': True, 'trial': False, 'line': '+16145550101', 'account': 'ACaaaa…aaaa'}
        with mock.patch.object(type(self.dash), 'phone_applier', lambda d: applier), mock.patch.object(type(self.dash), 'phone_status', lambda d: dict(st)), \
                mock.patch.object(type(self.dash.api_keys), 'saved', lambda k, n: True), mock.patch.object(type(self.dash), 'calls_status', lambda d: dict(now)):
            self.signed_in_with_a_passkey()
            self.page.goto(BASE + '/phone')
            self.page.click('button[aria-label="Take my orders by phone: turn off"]')
            self.page.wait_for_selector('button[aria-label="Take my orders by phone: turn on"]')
            self.page.click('button[aria-label="Greet callers in both languages: turn off"]')
            self.page.wait_for_selector('button[aria-label="Greet callers in both languages: turn on"]')
            self.assertEqual(asked, [('phone_options', {'orders': False}), ('phone_options', {'both': False})])
            self.assertEqual(self.overflow('#calls'), [])
            if os.environ.get('PHONE_SHOT'):
                self.page.locator('#calls').screenshot(path=os.environ['PHONE_SHOT'] + '-en.png')
            self.dash.broker.set_language('es')
            try:
                self.page.goto(BASE + '/phone')
                text = self.page.inner_text('#calls')
                for want in ('Recibir mis pedidos por teléfono', 'Saludar en los dos idiomas', 'y el asistente le llama a usted'):
                    self.assertIn(want, text)
                for left in ('Take my', 'Greet', 'anything that needs', 'Turn on', 'waits for'):
                    self.assertNotIn(left, text)
                self.assertEqual(self.overflow('#calls'), [])
                if os.environ.get('PHONE_SHOT'):
                    self.page.locator('#calls').screenshot(path=os.environ['PHONE_SHOT'] + '-es.png')
            finally:
                self.dash.broker.set_language('en')

    def setup_page(self, phone, pk):
        """The real setup page and wizard with a stand-in Telegram, on a computer or on a phone."""
        import setup_core as core
        import setup_wizard as wiz
        import test_setup as TS
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        (root / 'box').mkdir()
        net, box, links = TS.FakeNet(), TS.FakeBox(root / 'box'), wiz.SetupLinks(root / 'state')
        net.photo = b'\xff\xd8\xff' + b'j' * 60

        def apply(action, payload, timeout_s=0):
            time.sleep(0.3 if action == 'finish' else 0)
            out = core.apply_request({'action': action, **payload}, box, opener=net)
            if action == 'finish':
                links.complete(out.get('owner_first'), out.get('bot'))
            return out
        w = wiz.Wizard(links, box, apply=apply, opener=net, login_link=lambda n: BASE + '/login/x', passkeys=lambda: pk, public='http://localhost:%d' % PORT)
        old, self.dash.setup = getattr(self.dash, 'setup', None), w
        self.addCleanup(lambda: setattr(self.dash, 'setup', old))
        url = links.mint('https://box.example.com').replace('https://box.example.com', 'http://localhost:%d' % PORT)
        ua = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'
        ctx = self.browser.new_context(viewport={'width': 390 if phone else 1280, 'height': 900}, **({'user_agent': ua, 'has_touch': True, 'is_mobile': True} if phone else {}))
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.set_default_timeout(8000)
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.goto(url)
        page.fill('#key', TS.KEY)
        page.click('#b1')
        page.wait_for_selector('#s1.done')
        page.fill('#tok', TS.TOKEN)
        page.click('#b2')
        page.wait_for_selector('#s2.done')
        page.click('#b3')
        page.wait_for_selector('#pairbox', state='visible')
        return page, net, box, core

    def test_setup_asks_who_it_is_and_waits_for_the_passkey(self):
        """0.59.2, bugs 8, 9 and 10 of the first tester install."""
        class Keys:
            on = False
            def enrolled(self): return self.on
            def enroll_link(self): return 'e' * 43
        pk = Keys()
        page, net, box, core = self.setup_page(False, pk)
        # a computer without Telegram: the code to scan comes first, and what to send by hand is written out
        self.assertTrue(page.is_visible('#pairqr svg'))
        self.assertFalse(page.is_visible('#plink'))
        self.assertEqual(page.text_content('#pbot'), '@alex_assistant_bot')
        send = page.text_content('#ptext')
        self.assertRegex(send, r'^/start [A-Za-z0-9_-]{8,}$')
        net.press_start(send, uid=666, first='Stranger')
        page.wait_for_selector('#whobox', state='visible')
        self.assertEqual((page.text_content('#wname'), page.text_content('#wuser')), ('Stranger Example', '@alexex'))
        self.assertTrue(page.get_attribute('#wpic', 'src').startswith('data:image/jpeg;base64,'))
        self.assertFalse(page.is_visible('#pairbox'))
        page.click('#bno')
        page.wait_for_selector('#m3:has-text("Nothing was connected")')
        self.assertFalse(core.owner_configured(box.owner_file))
        page.click('#b3')
        end = time.time() + 8
        while page.text_content('#ptext') == send and time.time() < end:
            page.wait_for_timeout(100)
        self.assertNotEqual(page.text_content('#ptext'), send)      # the first link is dead
        net.press_start(page.text_content('#ptext'))
        page.wait_for_selector('#whobox', state='visible')
        page.click('#byes')
        page.wait_for_selector('#s5', state='visible')
        # not "You're set up" yet: the passkey is still missing, and the page says so
        self.assertTrue(core.owner_configured(box.owner_file))
        self.assertFalse(page.is_visible('#s4'))
        self.assertTrue(page.is_visible('#onemore'))
        page.click('#b4')
        page.wait_for_selector('#pkqr svg')
        pk.on = True                                              # made on the phone
        page.wait_for_selector('#s4', state='visible', timeout=12000)
        self.assertFalse(page.is_visible('#onemore'))
        self.assertFalse(page.is_visible('#nopk'))

    def test_setup_on_a_phone_in_spanish_and_finishing_without_a_passkey(self):
        class Keys:
            def enrolled(self): return False
            def enroll_link(self): return 'e' * 43
        import i18n
        with mock.patch.object(i18n, 'language', return_value='es'):
            page, net, box, core = self.setup_page(True, Keys())
            self.assertTrue(page.is_visible('#plink'))               # on the phone the button comes first, and no code to scan
            self.assertFalse(page.is_visible('#pairqr'))
            net.press_start(page.text_content('#ptext'))
            page.wait_for_selector('#whobox', state='visible')
            self.assertIn('¿Es usted?', page.text_content('#whobox'))
            self.assertEqual(page.evaluate('document.documentElement.scrollWidth<=innerWidth'), True)
            self.assertIn('vuelva a la página', net.sent[-1]['text'])
            page.click('#byes')
            page.wait_for_selector('#s5', state='visible')
            self.assertFalse(page.is_visible('#s4'))
            self.assertIn('Falta un paso', page.text_content('#onemore'))
            page.click('#pkskip')
            self.assertTrue(page.is_visible('#s4'))
            self.assertIn('Todavía no tiene una llave de acceso', page.text_content('#nopk'))
            self.assertTrue(page.is_visible('#nopk'))

    def test_the_google_card_saves_the_client_and_opens_google(self):
        self.signed_in_with_a_passkey()
        self.page.goto(BASE + '/settings')
        card = self.page.locator('#google')
        self.assertIn('/assistant/dashboard/oauth/callback', card.inner_text())
        card.locator('input[name=client_id]').fill('123456789012-abcdefghijklmnop0123456789abcdef.apps.googleusercontent.com')
        card.locator('input[name=client_secret]').fill('GOCSPX-abcdefgh')
        with mock.patch.object(type(self.dash.broker.social_parts()['oauth']), 'save_client') as save:
            card.locator('button:has-text("Save the client")').click()
            self.page.wait_for_function("document.querySelector('#google-msg').textContent.includes('Connect Google')")
        self.assertEqual(save.call_args.args[0], 'google')
        self.assertEqual(self.overflow('#google'), [])


if __name__ == '__main__':
    unittest.main()
