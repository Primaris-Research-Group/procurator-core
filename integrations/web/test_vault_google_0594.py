"""0.59.4: "Sign in with Google" logins on the server (Dec 24, three job sites on the owner's PC).

What the live runs showed: a site whose sign-in address moves to a second address the owner had approved was refused; a login that
presses a Google button was called a passkey, and "typed" and "password" were said of it; the reasons the computer names reached the
owner as bare words; a site he was already signed in to was going to ask for his approval and then fail. Real parts: the dashboard's
vault and passkeys with a software passkey; the computer's answers are stood in for (its own part: browser-worker/test_vault_machine.py
and the two Google suites in a real Chrome).
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import page_i18n as P
import signin_vault as SV
import test_signin_vault as TSV

APP, WORK = 'https://access.jobs.example.com', 'https://work.jobs.example.com'
DRIVER = Path(SV.__file__).resolve().parent.parent / 'browser-worker' / 'vault_driver.cjs'


class Google(unittest.TestCase):
    setUp, machine, pair, approve = TSV.Vault.setUp, TSV.Vault.machine, TSV.Vault.pair, TSV.Vault.approve
    offer = TSV.Vault.offer
    pk_offer, pk_approve = TSV.Vault.pk_offer, TSV.Vault.pk_approve

    def record(self, entry='e' * 16, site='jobsite', login=WORK + '/login', also=(APP,), **kw):
        d = {'v': 1, 'kind': 'passkey', 'via': 'google', 'entry': entry, 'machine': 'mac', 'site': site, 'label': 'A jobs site',
             'rp_id': SV.origin_of(login).split('//')[1], 'login_url': login, 'cred': 'c' * 64, **({'also': list(also)} if also else {}), **kw}
        return SV.canon(d).decode()

    def add(self, **kw):
        if not any(m.get('state') == 'paired' for m in self.v.machines()):
            self.pair()
        self.pk_offer(self.record(**kw)); self.pk_approve()

    def opened(self, origin):
        self.answer['prepare'] = {'ok': True, 'origin': origin, 'nonce': 'N' * 43, 'expires': int(self.t[0]) + 180, 'step': 'passkey', 'mode': 'passkey'}

    def start(self):
        return self.v.signin({'site': 'jobsite', 'session_id': 's1'})

    def test_it_may_open_on_another_address_the_owner_approved_with_it(self):
        self.add()
        self.opened(APP)
        out = self.start()
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertEqual(self.v.view(out['request'])['origin'], APP, 'the owner reads the address it really opened on')
        self.assertEqual(self.approve(out['request'])['state'], 'signed_in')
        for bad in ('https://other.jobs.example.com', APP + '.evil.example', 'http://access.jobs.example.com', APP + ':8443'):
            self.opened(bad)
            out = self.start()
            self.assertEqual(out['status'], 'refused', bad); self.assertEqual(self.jobs[-1]['action'], 'cancel', bad)

    def test_only_a_google_login_has_other_addresses(self):
        # a site passkey whose record carries the word: it never counts
        rec = json.loads(self.record()); rec.pop('via')
        self.assertEqual(SV.google_also(rec), [])
        self.assertEqual(SV.google_also(dict(rec, via='google', also=['http://x.example.com', 'https://a.example.com/path', 7, APP])), [APP], 'whole https addresses only')
        self.assertEqual(SV.google_also(dict(rec, via='google', also='https://a.example.com')), [])
        self.assertEqual(SV.google_also(None), [])

    def test_what_the_owner_and_the_assistant_read(self):
        self.pair(); self.pk_offer(self.record())
        offer = self.v.machines()[0]['passkey_offer']
        self.assertTrue(offer['google']); self.assertEqual(offer['also'], [APP])
        page = self.page()
        for words in ('New Google login:', 'It may also open on', APP, WORK + '/login', 'nothing is typed'):
            self.assertIn(words, page)
        self.assertNotIn('New passkey login', page)
        self.pk_approve()
        e = self.v.entries()[0]
        self.assertTrue(e['google']); self.assertEqual(e['also'], [APP])
        page = self.page()
        self.assertIn('Sign in with Google', page); self.assertIn(APP, page); self.assertIn('Remove this Google login?', page)
        self.assertNotIn('passkey for work', page); self.assertNotIn('Remove this passkey login', page)
        listed = self.v.logins_for_model()
        self.assertEqual(listed['logins'][0]['kind'], 'google'); self.assertIn('"google"', json.dumps(listed, ensure_ascii=False).replace('\\"', '"'))
        self.opened(WORK)
        out = self.start()
        self.assertIn('with your Google account', self.provider.messages[-1]); self.assertNotIn('passkey.', self.provider.messages[-1])
        self.assertEqual(out['kind'], 'google'); self.assertIn('no password', out['note'])
        self.assertNotIn('lock_rule', out, 'three tries are counted for passwords only')
        page = self.dash.page_vault_approve(out['request'], None)
        self.assertIn('<b>Google</b>', page); self.assertIn("Google button", page); self.assertNotIn('own passkey', page); self.assertNotIn('<b>Password</b>', page)

    def page(self):
        """The Vault page as the owner sees it, signed in with his passkey."""
        self.dash.vault_can_act = lambda sid: True
        return self.dash.page_vault('sid')

    @unittest.skipUnless(DRIVER.exists(), 'the browser-worker files are not here')
    def test_each_reason_the_computer_names_has_the_owners_words(self):
        """Every reason in the driver's Google step (read from its source) is said in a sentence, without a bare code word, without
        "password box" or "typed the password", and none of them counts as a try."""
        self.add(); self.opened(WORK)
        src = DRIVER.read_text(encoding='utf8')
        part = src[src.index('const GOOGLE='):src.index('async function googleSignin(')] + src[src.index('async function googleSignin('):].split('\n}\n', 1)[0]
        reasons = set(re.findall(r"'((?:google|site_did|no_google)_[a-z_]+)'", part)) - {'no_google_account_saved'}
        self.assertGreaterEqual(len(reasons), 9, reasons)
        for reason in sorted(reasons) + ['google_came_back_elsewhere https://ai.jobs.example.com', 'driver_error']:
            self.answer['fill'] = {'ok': True, 'status': 'refused' if reason in ('no_google_button', 'google_did_not_open') else 'failed', 'reason': reason}
            with self.v.db() as db:
                db.execute('DELETE FROM requests')          # the hourly limit on requests is not what is tested here
            r = self.approve(self.start()['request'])
            self.assertNotIn(reason.split()[0], r['message'], reason)
            for wrong in ('password box', 'did not count', 'Tries left', 'type this login', 'another address,'):
                self.assertNotIn(wrong, r['message'], reason)
            if ' ' in reason:
                self.assertIn('--also https://ai.jobs.example.com', r['message'])
        with self.v.db() as db:
            self.assertEqual(db.execute('SELECT fails,locked FROM entries').fetchone()['fails'] or 0, 0)

    def test_signed_in_already_is_said_before_the_owner_is_asked(self):
        self.add()
        n = len(self.provider.messages)
        self.answer['prepare'] = {'ok': False, 'error': 'sign-in page refused: already_signed_in'}
        out = self.start()
        self.assertEqual(out['status'], 'refused'); self.assertIn('ALREADY signed in', out['note']); self.assertIn('already signed in', out['tell_owner'])
        self.assertEqual(len(self.provider.messages), n, 'no approval link was sent')
        self.assertEqual(out['session_id'], 's1', 'the assistant goes on in that browser')

    def test_a_page_on_an_address_that_was_not_approved_is_named(self):
        self.add()
        self.answer['prepare'] = {'ok': False, 'error': 'sign-in page refused: google_page_on_other_address https://ai.jobs.example.com'}
        tip = self.start()['tell_owner']
        self.assertIn('https://ai.jobs.example.com', tip); self.assertIn('--also', tip); self.assertIn('Nothing was pressed', tip)

    def test_removing_and_declining_do_not_speak_of_a_passkey(self):
        self.pair(); self.pk_offer(self.record())
        self.assertNotIn('passkey', self.v.passkey_add_decline('mac')['message'])
        (self.lane / 'vault-passkey-approval.json').unlink()
        self.pk_offer(self.record()); self.pk_approve()
        msg = self.v.entry_remove(self.v.entries()[0]['id'])['message']
        self.assertEqual(self.jobs[-1]['action'], 'forget'); self.assertNotIn('passkey', msg); self.assertIn('Google', msg)

    def test_the_pages_in_spanish(self):
        self.pair(); self.pk_offer(self.record())
        offer = P.page(self.page(), 'es')
        self.pk_approve(); self.opened(WORK)
        rows, ask = P.page(self.page(), 'es'), P.page(self.dash.page_vault_approve(self.start()['request'], None), 'es')
        for page, words in ((offer, ('Cuenta nueva con Google:', 'También puede abrirse en', 'no se escribe nada')),
                            (rows, ('Iniciar sesión con Google', '¿Quitar este inicio con Google?')), (ask, ('pulsa el botón de Google',))):
            for w in words:
                self.assertIn(w, page)
        for left in ('New Google login', 'It may also open', 'Sign in with Google', 'Remove this Google', 'There is nothing to type', 'must be signed in to Google', 'presses the site'):
            self.assertNotIn(left, offer + rows + ask, left)


if __name__ == '__main__':
    unittest.main()
