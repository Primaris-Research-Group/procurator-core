"""0.57.0: the first passkey has a path, and a passkey on the wrong device is explained.

From the first member install (Dec 3) and that member's phone (Dec 9): the first passkey needed a root command nobody was told
about; it was then made in a computer's browser, and on the phone the sign-in page asked for "a passkey that does not exist".
  * `procurator passkey-link` prints the link with a QR code, names the passkeys on file, and never prints the example address;
  * a new passkey link retires an unused earlier one;
  * the setup page's step 4 makes the link (after setup is complete, while no passkey is on file, a limited number of times);
  * the enroll page says where to create the passkey and carries its own address as a QR code;
  * the sign-in page names the passkey on file and says what an iPhone needs;
  * a passkey the device saved but the dashboard refused is called that, and recovery codes can be downloaded.
"""
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path

import dashboard
import dashboard_passkeys as DP
import passkeys as PK
import setup_core as core
import setup_wizard as wiz
import test_dashboard as TD
from test_dashboard_passkeys import ORIGIN, RP
from test_setup import FakeBox, FakeNet
from test_webauthn import SoftKey
import webauthn as W


class LinkTests(unittest.TestCase):
    setUp = TD.Tests.setUp
    req = TD.Tests.req

    def test_a_new_link_retires_an_unused_one_and_keeps_used_records(self):
        pk = self.dash.passkeys
        first = pk.enroll_link()
        self.assertTrue(pk.enroll_token_valid(first))
        second = pk.enroll_link()
        self.assertFalse(pk.enroll_token_valid(first), 'only one passkey link works at a time')
        self.assertTrue(pk.enroll_token_valid(second))
        self.assertEqual(self.req('/passkey/enroll/' + first)[0], 410)
        st, page = self.req('/passkey/enroll/' + first)
        self.assertIn('sudo procurator passkey-link', page)
        self.assertNotIn('passkeys.py link', page)

    def test_cli_prints_the_link_its_code_and_what_is_on_file(self):
        lines = []
        with tempfile.TemporaryDirectory() as td:
            db = str(Path(td) / 'dashboard.sqlite3')
            env = {'PROCURATOR_DASHBOARD_DB': db}
            import os
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                self.assertEqual(PK.main(['passkeys.py', 'link'], out=lines.append), 1, 'the test box has the example address')
                self.assertIn('public address is not set', lines[0])
                self.assertNotIn('/passkey/enroll/', lines[0], 'no link to the example address is ever printed')
                real, dashboard.PUBLIC = dashboard.PUBLIC, 'https://203-0-113-7.sslip.io'
                try:
                    del lines[:]
                    self.assertEqual(PK.main(['passkeys.py', 'link'], out=lines.append), 0)
                finally:
                    dashboard.PUBLIC = real
            finally:
                for k, v in old.items():
                    os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        text = lines[0]
        m = re.search(r'https://203-0-113-7\.sslip\.io/assistant/dashboard/passkey/enroll/([A-Za-z0-9_-]{40,64})', text)
        self.assertTrue(m, text)
        self.assertRegex(text, '[▀▄█]{3}', 'a QR code is printed')
        self.assertIn('PHONE you will sign in with', text)
        self.assertIn('Do not paste this link into a chat', text)
        self.assertNotIn('already on file', text)
        self.assertEqual(PK.main(['passkeys.py'], out=lines.append), 2)

    def test_link_text_names_passkeys_on_file_without_ids(self):
        text = PK.link_text('https://box.example.org/x', [{'label': 'Kitchen Mac', 'created': 1796300000}], '')
        self.assertIn('"Kitchen Mac" (added ', text)
        self.assertIn('added beside them', text)
        self.assertNotIn('Scan this', text, 'no code, no scan line')


class PageTests(unittest.TestCase):
    setUp = TD.Tests.setUp
    req = TD.Tests.req

    def public(self, verb, body):
        status, out, headers = self.req('/api/passkey/' + verb, body, headers={'Content-Type': 'application/json', 'Origin': ORIGIN}, raw=True)
        return status, json.loads(out), headers

    def enroll(self, label='Pixel phone'):
        key = SoftKey(origin=ORIGIN, rp=RP)
        token = self.dash.passkeys.enroll_link()
        st, o, _ = self.public('enroll/begin', {'token': token})
        st, out, _ = self.public('enroll/finish', {'token': token, 'ceremony': o['ceremony'], 'label': label, 'credential_id': W.b64u(key.cred), 'response': key.create(o)})
        self.assertEqual(st, 200, out)
        return key

    def test_sign_in_page_names_the_passkey_on_file_and_the_iphone_setting(self):
        st, page = self.req('/signin')
        self.assertIn('No passkey is enrolled on this dashboard yet', page)
        key = self.enroll()
        self.cookie = None
        st, page = self.req('/signin')
        self.assertEqual(st, 200)
        self.assertRegex(page, r'Passkey on file: <b>Pixel phone</b>, added [A-Z][a-z]{2} \d{1,2}, 20\d\d\.')
        self.assertNotIn(W.b64u(key.cred), page, 'never a credential id')
        self.assertIn('AutoFill &amp; Passwords', page)
        self.assertIn('a different phone or tablet', page)
        self.assertIn('id="pk-help"', page)

    def test_enroll_page_says_where_and_carries_its_own_code(self):
        token = self.dash.passkeys.enroll_link()
        st, page = self.req('/passkey/enroll/' + token)
        self.assertEqual(st, 200)
        self.assertIn('Create it on the phone you will sign in with', page)
        self.assertIn('id="pk-qr"', page)
        self.assertRegex(page, r'<svg class="qr"[^>]*viewBox="0 0 \d+ \d+"')
        self.assertEqual(page.count(token), 1, 'the token appears once, on the button; the code is drawn')

    def test_script_explains_an_unaccepted_passkey_and_offers_the_codes_as_a_file(self):
        js = DP.JS
        self.assertIn('This device saved a passkey, but the dashboard did not accept it', js)
        self.assertIn('signalUnknownCredential', js)
        self.assertIn("a.download='procurator-recovery-codes.txt'", js)
        self.assertIn('Do not screenshot these codes or paste them into a chat', js)
        self.assertIn('AutoFill & Passwords, turn on Chrome', js)
        # the order that makes the message true: the device has made the passkey before the last request is sent
        self.assertLess(js.index('navigator.credentials.create('), js.index('made=b2u(c.rawId)'))
        self.assertLess(js.index('made=b2u(c.rawId)'), js.index("'/passkey/enroll/finish'"))

    def test_settings_card_says_where_a_passkey_lives_and_to_pair_again(self):
        self.enroll()
        html = self.dash.passkeys_html(None)
        self.assertIn('vault-pair', html)
        self.assertIn('sudo procurator passkey-link', html)
        self.assertNotIn('/opt/procurator/integrations/web/passkeys.py', html)


class FakePasskeys:
    def __init__(self):
        self.have, self.minted = False, []

    def enrolled(self):
        return self.have

    def enroll_link(self):
        self.minted.append('T%042d' % len(self.minted))
        return self.minted[-1]


class SetupStepTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        root = Path(self.td.name) / 'box'
        root.mkdir()
        self.links = wiz.SetupLinks(Path(self.td.name) / 'state')
        self.pk = FakePasskeys()
        self.w = wiz.Wizard(self.links, FakeBox(root), apply=lambda *a, **k: {}, opener=FakeNet(), login_link=lambda n: 'https://box.example.org/l',
                            passkeys=lambda: self.pk, public='https://box.example.org/')
        self.tok = self.links.mint('https://box.example.org').rsplit('/', 1)[1]

    def post(self, sub='passkey'):
        return self.w.handle('POST', self.tok, sub, {}, True)

    def test_step_four_only_after_setup_and_only_without_a_passkey(self):
        st, out = self.post()
        self.assertEqual(st, 409, 'steps 1 to 3 come first')
        self.assertEqual(self.pk.minted, [])
        self.links.complete('Alex', '@alex_bot')
        self.assertEqual(self.w.status(self.links.check(self.tok))['passkey'], 'ready')
        self.assertEqual(self.w.handle('POST', self.tok, 'passkey', {}, False)[0], 403, 'the setup header and origin still apply')
        st, out = self.post()
        self.assertEqual(st, 200, out)
        self.assertEqual(out['url'], 'https://box.example.org/assistant/dashboard/passkey/enroll/' + self.pk.minted[0])
        self.assertTrue(out['qr'].startswith('<svg '))
        self.assertEqual(out['left'], wiz.PASSKEY_LINKS - 1)
        self.assertEqual(self.post('model')[0], 409, 'nothing else reopens after setup')
        self.pk.have = True
        self.assertEqual(self.w.status(self.links.check(self.tok))['passkey'], 'enrolled')
        st, out = self.post()
        self.assertEqual(st, 400)
        self.assertIn('already on file', out['error'])
        self.assertEqual(len(self.pk.minted), 1, 'a setup link cannot add a second passkey')

    def test_a_setup_link_makes_a_limited_number_of_passkey_links(self):
        self.links.complete('Alex', '@alex_bot')
        for i in range(wiz.PASSKEY_LINKS):
            self.assertEqual(self.post()[0], 200, i)
        st, out = self.post()
        self.assertEqual(st, 400)
        self.assertIn('sudo procurator passkey-link', out['error'])
        self.assertEqual(len(self.pk.minted), wiz.PASSKEY_LINKS)
        self.assertEqual(self.w.status(self.links.check(self.tok))['passkey'], 'spent')

    def test_the_grace_window_bounds_it_and_a_box_without_passkeys_has_no_step(self):
        self.links.complete('Alex', '@alex_bot')
        rec = self.links._read()
        rec['used'] -= 7300
        self.links._write(rec)
        self.assertEqual(self.post()[0], 410, 'two hours after setup the page is closed')
        off = wiz.Wizard(self.links, self.w.box, apply=lambda *a, **k: {}, opener=FakeNet())
        self.assertEqual(off.passkey_state({'done': {}}), 'off')

    def test_page_has_the_step_and_no_link_until_asked(self):
        self.links.complete('Alex', '@alex_bot')
        page = wiz.page('n0nce', self.tok, self.w.status(self.links.check(self.tok)))
        self.assertIn('Your passkey', page)
        self.assertIn('Create it on the phone you will sign in with', page)
        self.assertIn('"passkey": "ready"', page)
        self.assertNotIn('/passkey/enroll/', page)


class SetupRouteTests(unittest.TestCase):
    """The real dashboard: step 4 is served to the setup link alone, and its passkey link opens the real enroll page."""

    def test_route(self):
        import http.client
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'box'
            root.mkdir()

            class Broker:
                path = str(Path(td) / 'broker.sqlite3')

                def call(self, *a, **k):
                    return {'providers': []}
            dash = dashboard.Dashboard(Broker(), td, str(Path(td) / 'dashboard.sqlite3'))
            links = wiz.SetupLinks(td)
            dash.setup = wiz.Wizard(links, FakeBox(root), apply=lambda *a, **k: {}, opener=FakeNet(), login_link=dash.sessions.login_link,
                                    passkeys=lambda: dash.passkeys, public=dashboard.PUBLIC)
            tok = links.mint(dashboard.PUBLIC).rsplit('/', 1)[1]
            srv = dashboard.Server(('127.0.0.1', 0), dashboard.handler_for(dash))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                def req(method, path, body=None, headers=None):
                    c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1], timeout=5)
                    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
                    r = c.getresponse()
                    return r.status, r.read().decode()
                h = {'Content-Type': 'application/json', 'X-Procurator-Setup': '1'}
                self.assertEqual(req('POST', '/assistant/dashboard/setup/%s/passkey' % tok, {}, h)[0], 409)
                links.complete('Alex', '@alex_bot')
                self.assertEqual(req('POST', '/assistant/dashboard/setup/%s/passkey' % ('Q' * 43), {}, h)[0], 410)
                self.assertEqual(req('POST', '/assistant/dashboard/setup/%s/passkey' % tok, {}, {'Content-Type': 'application/json'})[0], 403)
                st, out = req('POST', '/assistant/dashboard/setup/%s/passkey' % tok, {}, h)
                self.assertEqual(st, 200, out)
                url = json.loads(out)['url']
                self.assertTrue(url.startswith(dashboard.PUBLIC + '/assistant/dashboard/passkey/enroll/'))
                st, page = req('GET', url[len(dashboard.PUBLIC):])
                self.assertEqual(st, 200)
                self.assertIn('Create passkey on this device', page)
                st, out = req('GET', '/assistant/dashboard/setup/%s/status' % tok)
                self.assertEqual(json.loads(out)['passkey'], 'ready')
            finally:
                srv.shutdown()


if __name__ == '__main__':
    unittest.main()
