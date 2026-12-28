"""Vault, machine side, browser worker 1.9.5 (Dec 24, 2026): a sign-in on the page that is open (`here`), and this machine's own
"any address" switch.

What these tests hold:
  * `here` reaches the driver, with no map, and a page on a sealed address signs in as before;
  * a page on an address that is NOT sealed with the login is refused unless the owner switched "any address" on at this machine;
    the droplet cannot switch it on, and saying off_list is not enough;
  * with the switch on, that one address joins this one sign-in, and the password is typed only when the owner's passkey signed
    exactly that address: an approval of the saved address, or of any other, types nothing;
  * https only, never a refused site, and without `here` nothing changes, switch or no switch."""
import hashlib
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'web'))

import test_vault_machine as T  # noqa: E402
import vault_machine as VM  # noqa: E402

SITE, E1, R1, S1, MARK = T.SITE, T.E1, T.R1, T.S1, T.MARK
OTHER = 'https://signin.portal-accounts.example'


class Driver(T.Driver):
    """The page that is open is on `origin`; like the real driver, it takes an unsealed address only when told any_address."""
    def __call__(self, op, payload, secret=None):
        if op == 'prepare' and payload.get('here'):
            self.calls.append(op); self.prepare_input = payload
            if self.origin not in payload['origins']:
                if payload.get('any_address') is not True:
                    return {'ok': False, 'reason': 'open_page_on_other_address', 'origin': self.origin}
                return {'ok': True, 'origin': self.origin, 'step': 'username', 'here': True, 'off_list': True, 'draft': {'path': []}}
            return {'ok': True, 'origin': self.origin, 'step': 'username', 'here': True, 'draft': {'path': []}}
        if op == 'fill':
            self.fill_input = payload
        return super().__call__(op, payload, secret)


@unittest.skipUnless(T.HAVE, 'cryptography is not installed')
class Here(unittest.TestCase):
    setUp, login, assertion = T.Machine.setUp, T.Machine.login, T.Machine.assertion

    def prepare(self, driver, **job):
        blob = self.login()
        return blob, self.m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': blob, **job}, driver)

    def test_here_reaches_the_driver_without_a_map_and_signs_in_on_a_sealed_address(self):
        d = Driver()
        blob, out = self.prepare(d, here=True, hint=SITE, map={'v': 1, 'path': [], 'screen': {'fields': []}}, extras={'institution': 'X'})
        self.assertEqual((out['origin'], out['here']), (SITE, True))
        self.assertNotIn('off_list', out); self.assertNotIn('draft', out); self.assertNotIn('map_ok', out)
        self.assertEqual({k: d.prepare_input.get(k) for k in ('here', 'any_address', 'hint', 'origins')}, {'here': True, 'any_address': False, 'hint': SITE, 'origins': [SITE]})
        self.assertNotIn('map', d.prepare_input)
        self.assertEqual(self.m.locked(S1), R1)
        r = self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)
        self.assertEqual(r['status'], 'signed_in')
        self.assertEqual(d.fill_input['origins'], [SITE])
        self.assertNotIn('map', d.fill_input)

    def test_without_here_nothing_changes_switch_or_no_switch(self):
        self.m.set_any_address(True)
        d = T.Driver()
        blob, out = self.prepare(d)
        self.assertNotIn('here', d.prepare_input); self.assertNotIn('any_address', d.prepare_input)
        self.assertNotIn('here', out)
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):       # a fresh load that lands on an unsealed address: refused as ever
            self.m.prepare({'request': 'c' * 16, 'entry': E1, 'session_id': 'd' * 16, 'sealed': blob}, T.Driver(origin=OTHER))
        self.assertIsNone(self.m.locked('d' * 16))

    def test_the_switch_is_off_until_the_owner_sets_it_here_and_a_job_cannot_set_it(self):
        self.assertFalse(self.m.any_address())
        d = Driver(origin=OTHER)
        with self.assertRaisesRegex(VM.VaultError, 'sign-in page refused: open_page_on_other_address ' + OTHER):
            self.prepare(d, here=True, any_address=True, off_list=True)       # the droplet's own words count for nothing
        self.assertIs(d.prepare_input['any_address'], False)
        self.assertIsNone(self.m.locked(S1)); self.assertEqual(self.m.pending, {})

        class Lying(T.Driver):                      # even a driver that claimed off_list is not believed while the switch is off
            def __call__(self, op, payload, secret=None):
                return {'ok': True, 'origin': OTHER, 'step': 'username', 'here': True, 'off_list': True} if op == 'prepare' else super().__call__(op, payload, secret)
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
            self.prepare(Lying(), here=True)
        self.assertEqual(self.m.pending, {})
        self.assertTrue(self.m.set_any_address(True)); self.assertTrue(self.m.any_address())
        self.assertEqual(os.stat(self.m.state_path).st_mode & 0o777, 0o600)
        self.assertTrue(VM.Machine(self.tmp.name).any_address(), 'kept in this machine\'s own vault file')
        self.assertFalse(self.m.set_any_address(False)); self.assertNotIn('any_address', json.load(open(self.m.state_path)))
        self.assertTrue(self.m.paired(), 'switching does not touch the pairing')

    def test_with_the_switch_on_the_password_goes_only_where_the_passkey_said(self):
        self.m.set_any_address(True)
        cases = [('the saved address approved instead', lambda out, blob: self.assertion(out, blob, origin=SITE)),
                 ('another unsaved address approved', lambda out, blob: self.assertion(out, blob, origin='https://evil.example'))]
        for name, make in cases:
            with self.subTest(name):
                d = Driver(origin=OTHER)
                blob, out = self.prepare(d, here=True)
                self.assertEqual((out['origin'], out['here'], out['off_list']), (OTHER, True, True))
                with self.assertRaisesRegex(VM.VaultError, 'did not verify'):
                    self.m.fill({'request': R1, 'sealed': blob, 'assertion': make(out, blob)}, d)
                self.assertIsNone(d.typed)
        d = Driver(origin=OTHER)
        blob, out = self.prepare(d, here=True)
        self.assertIs(d.prepare_input['any_address'], True)
        r = self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)
        self.assertEqual(r['status'], 'signed_in')
        self.assertEqual(d.typed, hashlib.sha256(('owner@example.com\n' + MARK).encode()).hexdigest())
        self.assertEqual(d.fill_input['origins'], [SITE, OTHER], 'the saved addresses and that one, for this sign-in only')
        self.assertNotIn(MARK, json.dumps(r) + json.dumps(out))
        # the next sign-in starts from the sealed list again
        d2 = Driver()
        self.prepare(d2, here=True)
        self.assertEqual(d2.prepare_input['origins'], [SITE])

    def test_an_unsaved_address_must_be_https_a_bare_address_and_not_a_refused_site(self):
        self.m.set_any_address(True)

        class Says(T.Driver):
            def __call__(self, op, payload, secret=None):
                return {'ok': True, 'origin': self.origin, 'step': 'username', 'here': True, 'off_list': True} if op == 'prepare' else super().__call__(op, payload, secret)
        for origin in ('http://signin.portal-accounts.example', OTHER + '/login', 'https://' + 'a' * 130 + '.example', '', None):
            with self.subTest(origin):
                with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
                    self.prepare(Says(origin=origin), here=True)
                self.assertIsNone(self.m.locked(S1)); self.assertEqual(self.m.pending, {})
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
            blob = self.login()
            self.m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': blob, 'here': True}, Says(origin='https://bank.example'),
                           never=lambda u: 'bank.example' in u)
        self.assertEqual(self.m.pending, {})

    def test_here_is_not_passed_on_for_a_passkey_or_google_login(self):
        """Those open their own fresh page (_prepare_passkey); `here` in the job changes nothing for them."""
        import inspect
        src = inspect.getsource(VM.Machine._prepare_passkey)
        self.assertNotIn("'here'", src); self.assertNotIn('any_address', src)

    def test_the_command_at_the_machine(self):
        env = {**os.environ, 'PROCURATOR_BROWSER_HOME': self.tmp.name, 'PROCURATOR_VAULT_NO_KEYCHAIN': '1'}
        import browser_worker as BW
        keep = BW.BASE
        BW.BASE = self.tmp.name
        self.addCleanup(setattr, BW, 'BASE', keep)
        import contextlib
        import io
        def run(*args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = BW.main(['vault-any-address', *args])
            return code, buf.getvalue()
        code, text = run('status')
        self.assertEqual(code, 0); self.assertIn('Any address: off', text)
        code, text = run('on')
        self.assertEqual(code, 0); self.assertIn('Any address: ON', text); self.assertIn('look-alike address', text)
        self.assertTrue(self.m.any_address())
        code, text = run()
        self.assertIn('Any address: ON', text)
        code, text = run('off')
        self.assertIn('Any address: off', text); self.assertFalse(self.m.any_address())
        self.assertEqual(run('maybe')[0], 2); self.assertEqual(run('on', 'now')[0], 2)
        self.assertFalse(self.m.any_address())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            BW.cmd_vault_status()
        self.assertIn('saved addresses only', buf.getvalue())


if __name__ == '__main__':
    unittest.main()
