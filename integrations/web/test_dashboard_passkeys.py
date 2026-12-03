"""0.46.1: passkey sign-in is core (dashboard_passkeys.py). These ran with the builds tests until 0.46.0; a box without
PROCURATOR-X must keep them, so they use core pages only."""
import http.cookies
import json
import re
import unittest

import dashboard
import dashboard_passkeys as DP
import test_dashboard as TD
from test_webauthn import SoftKey
import webauthn as W

ORIGIN = dashboard.ORIGIN
RP = __import__('urllib.parse').parse.urlsplit(ORIGIN).hostname


class Passkeys(unittest.TestCase):
    setUp = TD.Tests.setUp
    req = TD.Tests.req
    login = TD.Tests.login

    def csrf_from(self, path='/'):
        status, page = self.req(path)
        self.csrf = re.search(r'name="csrf" content="([^"]+)"', page).group(1)

    def public(self, verb, body, origin=ORIGIN):
        h = {'Content-Type': 'application/json', **({'Origin': origin} if origin else {})}
        status, out, headers = self.req('/api/passkey/' + verb, body, headers=h, raw=True)
        return status, json.loads(out), headers

    def enroll(self):
        key = SoftKey(origin=ORIGIN, rp=RP)
        token = self.dash.passkeys.enroll_link()
        status, page = self.req('/passkey/enroll/' + token)
        self.assertEqual(status, 200); self.assertIn('Create passkey', page)
        st, o, _ = self.public('enroll/begin', {'token': token})
        self.assertEqual(st, 200, o)
        st, out, headers = self.public('enroll/finish', {'token': token, 'ceremony': o['ceremony'], 'label': 'Test phone',
                                                         'credential_id': W.b64u(key.cred), 'response': key.create(o)})
        self.assertEqual(st, 200, out); self.assertEqual(len(out['recovery_codes']), 8)
        c = http.cookies.SimpleCookie(headers['Set-Cookie'])[dashboard.COOKIE]
        self.assertEqual(c['path'], '/'); self.assertTrue(c['secure'] and c['httponly'])
        self.cookie = c.value
        self.csrf_from()
        return key, out['recovery_codes']

    def test_pages_need_this_origin_and_a_server_link(self):
        self.assertEqual(self.public('enroll/begin', {}, origin=None)[0], 403)
        self.assertEqual(self.public('enroll/begin', {}, origin='https://evil.example')[0], 403)
        st, out, _ = self.public('enroll/begin', {})
        self.assertEqual(st, 403); self.assertIn('enrollment link', out['error'])
        self.assertEqual(self.req('/passkey/enroll/' + 'x' * 43)[0], 410)
        self.assertEqual(self.public('signin/begin', {})[0], 403, 'nothing to sign in with before enrollment')

    def test_enroll_then_sign_in_on_a_new_device(self):
        key, _ = self.enroll()
        _, out = self.req('/api/passkeys')
        self.assertEqual([p['label'] for p in out['passkeys']], ['Test phone']); self.assertEqual(out['this_session'], 'passkey')
        self.cookie = None
        st, o, _ = self.public('signin/begin', {})
        self.assertEqual(st, 200, o)
        cred, resp = key.get(o)
        st, out, headers = self.public('signin/finish', {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp, 'next': '/settings'})
        self.assertEqual(st, 200, out); self.assertTrue(out['go'].endswith('/settings'))
        self.cookie = http.cookies.SimpleCookie(headers['Set-Cookie'])[dashboard.COOKIE].value
        self.assertEqual(self.req('/settings')[0], 200)

    def test_recovery_code_only_adds_a_passkey(self):
        key, codes = self.enroll()
        self.cookie = None
        st, out, headers = self.public('recover', {'code': codes[0]})
        self.assertEqual(st, 200, out)
        self.cookie = http.cookies.SimpleCookie(headers['Set-Cookie'])[dashboard.COOKIE].value
        st, _, h = self.req('/settings', raw=True)
        self.assertEqual(st, 303); self.assertTrue(h['Location'].endswith('/passkey/add'))
        self.assertEqual(self.req('/passkey/add')[0], 200)
        self.assertEqual(self.public('enroll/begin', {})[0], 200)

    def test_telegram_session_cannot_make_recovery_codes(self):
        self.login()
        st, out = self.req('/api/passkeys/codes', {})
        self.assertEqual(st, 400); self.assertIn('passkey sign-in', out['error'])
        self.assertNotIn('builds', out['error'], 'the message is not about an add-on')

    def test_revoking_a_passkey_signs_out_its_sessions(self):
        key, _ = self.enroll()
        self.assertEqual(self.req('/')[0], 200)
        self.dash.passkeys.revoke(W.b64u(key.cred))
        self.assertEqual(self.req('/')[0], 401)

    def test_signed_out_pages_link_to_sign_in_and_come_back(self):
        status, page = self.req('/settings')
        self.assertEqual(status, 401)
        self.assertIn('<a href="%s/signin?next=/settings"' % dashboard.ROOT, page)
        for good in ('/', '/settings', '/packets/demo'):
            self.assertEqual(DP.safe_next(good), good)
        for bad in ('https://evil.example/', '//evil.example', '/api/x', '/logout', '/../x', '/settings?x=1', 'settings', '/passkey/add'):
            self.assertEqual(DP.safe_next(bad), '/', bad)
        _, page = self.req('/signin?next=https://evil.example/')
        self.assertIn('data-next="/"', page)

    def test_every_page_carries_the_shared_helpers_for_add_on_scripts(self):
        self.login()
        _, page = self.req('/settings')
        self.assertIn('window.__procuratorPK=Object.freeze(', page)
        self.assertIn('Sign-in and passkeys', page)


if __name__ == '__main__':
    unittest.main()
