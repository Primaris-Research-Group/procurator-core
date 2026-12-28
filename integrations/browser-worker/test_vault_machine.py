"""Vault, machine side (browser worker 1.3.0): pairing, sealed data, the approval check done on the machine, the session lock.

The "phone" here seals in Python the same way the dashboard page does in WebCrypto (the browser battery in
integrations/web/browser_tests/test_vault_browser.py uses the page's own code). The passkey is the software authenticator
from integrations/web/test_webauthn.py. Skipped when the cryptography package is missing.
"""
import hashlib
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'web'))

import vault_machine as VM  # noqa: E402

try:
    VM.crypto()
    HAVE = True
except VM.VaultError:
    HAVE = False

ORIGIN, RP = 'https://assistant.example.com', 'assistant.example.com'
SITE = 'https://portal.example.com'
E1, R1, S1 = 'e' * 16, 'a' * 16, 'b' * 16
MARK = 'Zx9-vault-marker-password'


def seal(machine_key, aad, data):
    """What the dashboard page does in the browser: ECDH P-256 with a one-time key, HKDF-SHA-256, AES-256-GCM."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    mk = VM.unb64u(machine_key)
    eph = ec.generate_private_key(ec.SECP256R1())
    raw = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), mk))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=raw + mk, info=VM.INFO).derive(shared)
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, json.dumps(data).encode(), VM.canon(aad))
    return json.dumps({'v': 1, 'eph': VM.b64u(raw), 'iv': VM.b64u(iv), 'ct': VM.b64u(ct), 'aad': aad})


def approve(key, challenge):
    """A passkey assertion over `challenge`, shaped like the dashboard forwards it."""
    import webauthn as W
    cred, resp = key.get({'publicKey': {'challenge': W.b64u(challenge)}})
    return {'credential_id': cred, 'response': resp}


class Driver:
    """Stands in for vault_driver.cjs: records what it was asked, never keeps a secret."""
    def __init__(self, origin=SITE, status='signed_in'):
        self.origin, self.status, self.calls, self.typed = origin, status, [], None

    def __call__(self, op, payload, secret=None):
        self.calls.append(op)
        if op == 'prepare':
            self.prepare_input = payload
            return {'ok': True, 'origin': self.origin, 'step': 'passkey' if payload.get('rp') else 'google' if payload.get('google') else 'password'}
        if op == 'fill':
            self.typed = hashlib.sha256((secret['username'] + '\n' + secret['password']).encode()).hexdigest()
            return {'status': self.status, 'typed': True, 'cleared': self.status != 'failed' or True}
        if op == 'code':
            return {'status': 'signed_in', 'typed': True, 'cleared': True}
        if op == 'google':                               # 1.9.0: no secret is handed over
            self.google_input, self.google_secret = payload, secret
            return {'status': self.status, 'typed': False, 'reason': '' if self.status == 'signed_in' else 'google_wants_verification'}
        if op == 'passkey':
            self.typed = hashlib.sha256(secret['privateKey'].encode()).hexdigest()
            self.passkey_input = payload
            return {'status': self.status, 'typed': False, 'sign_count': secret['signCount'] + 1}
        return {'ok': True}


@unittest.skipUnless(HAVE, 'cryptography is not installed')
class Machine(unittest.TestCase):
    def setUp(self):
        from test_webauthn import SoftKey
        import webauthn as W
        os.environ['PROCURATOR_VAULT_NO_KEYCHAIN'] = '1'
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.t = [1_800_000_000.0]
        self.m = VM.Machine(self.tmp.name, now=lambda: self.t[0])
        self.key = SoftKey(origin=ORIGIN, rp=RP)
        cose = {'alg': W.ES256, 'key': self.key.pub}
        self.passkeys = [{'cred_id': W.b64u(self.key.cred), 'public_key': W.key_to_json(cose)}]
        self.pub, self.fp = self.m.pair_offer('mac', {'origin': ORIGIN, 'passkeys': self.passkeys})
        self.m.pair_finish({'fingerprint': self.fp, 'assertion': approve(self.key, VM.challenge_of(VM.pair_request('mac', self.fp)))})

    def login(self, entry=E1, origins=(SITE,), **kw):
        return seal(self.pub, {'v': 1, 'kind': 'login', 'entry': entry, 'machine': 'mac'},
                    {'v': 1, 'site': 'portal', 'origins': list(origins), 'login_url': origins[0] + '/login', 'username': 'owner@example.com', 'password': MARK, **kw})

    def prepared(self, blob=None, driver=None):
        blob, driver = blob or self.login(), driver or Driver()
        out = self.m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': blob}, driver)
        return blob, driver, out

    def assertion(self, out, blob, **change):
        f = {'request': R1, 'entry': E1, 'machine': 'mac', 'origin': out['origin'], 'nonce': out['nonce'], 'expires': out['expires'], 'sealed_sha': VM.sha(blob), **change}
        return approve(self.key, VM.challenge_of(VM.fill_request(**f)))

    # ------------------------------------------------------------------ pairing
    def test_pairing_pins_the_passkeys_and_keeps_the_key_private(self):
        self.assertTrue(self.m.paired())
        self.assertEqual(os.stat(self.m.key_path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.m.state_path).st_mode & 0o777, 0o600)
        self.assertNotIn('PRIVATE', open(self.m.state_path).read())
        self.assertRegex(VM.show(self.fp), r'^([0-9a-f]{4}-){5}[0-9a-f]{4}$')
        # pairing again keeps the key (saved logins stay readable) and changes the code only if the passkeys changed
        pub2, fp2 = self.m.pair_offer('mac', {'origin': ORIGIN, 'passkeys': self.passkeys})
        self.assertEqual((pub2, fp2), (self.pub, self.fp))

    def test_pairing_refuses_a_different_code_or_an_unsigned_approval(self):
        from test_webauthn import SoftKey
        m = VM.Machine(tempfile.mkdtemp(), now=lambda: self.t[0])
        pub, fp = m.pair_offer('pc', {'origin': ORIGIN, 'passkeys': self.passkeys})
        with self.assertRaisesRegex(VM.VaultError, 'different code'):
            m.pair_finish({'fingerprint': 'f' * 64, 'assertion': approve(self.key, VM.challenge_of(VM.pair_request('pc', 'f' * 64)))})
        with self.assertRaisesRegex(VM.VaultError, 'not paired with'):
            m.pair_finish({'fingerprint': fp, 'assertion': approve(SoftKey(origin=ORIGIN, rp=RP), VM.challenge_of(VM.pair_request('pc', fp)))})
        with self.assertRaisesRegex(VM.VaultError, 'did not verify'):
            m.pair_finish({'fingerprint': fp, 'assertion': approve(self.key, VM.challenge_of(VM.pair_request('mac', fp)))})
        self.assertFalse(m.paired())
        with self.assertRaisesRegex(VM.VaultError, 'no passkey is enrolled'):
            m.pair_offer('pc', {'origin': ORIGIN, 'passkeys': []})

    # ------------------------------------------------------------------ a sign-in
    def test_prepare_approve_fill_types_once_and_unlocks(self):
        blob, d, out = self.prepared()
        self.assertEqual((out['origin'], out['step'], out['mode']), (SITE, 'password', 'stored'))
        self.assertEqual(self.m.locked(S1), R1)
        r = self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)
        self.assertEqual(r['status'], 'signed_in')
        self.assertEqual(d.typed, hashlib.sha256(('owner@example.com\n' + MARK).encode()).hexdigest())
        self.assertIsNone(self.m.locked(S1))
        self.assertNotIn(MARK, json.dumps(r) + json.dumps(out))
        with self.assertRaisesRegex(VM.VaultError, 'already used|no open sign-in'):
            self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)
        self.assertEqual(d.calls, ['prepare', 'fill'])

    def test_fill_without_or_with_a_wrong_approval_is_refused_and_nothing_is_typed(self):
        from test_webauthn import SoftKey
        cases = [('no approval', lambda out, blob: None, 'no passkey approval'),
                 ('another passkey', lambda out, blob: approve(SoftKey(origin=ORIGIN, rp=RP), b'x' * 32), 'not paired with'),
                 ('approval for another address', lambda out, blob: self.assertion(out, blob, origin='https://evil.example'), 'did not verify'),
                 ('approval for another nonce (replay)', lambda out, blob: self.assertion(out, blob, nonce='A' * 43), 'did not verify'),
                 ('approval for another login', lambda out, blob: self.assertion(out, blob, entry='c' * 16), 'did not verify'),
                 ('approval for other sealed data', lambda out, blob: self.assertion(out, blob, sealed_sha='0' * 64), 'did not verify')]
        for name, make, msg in cases:
            with self.subTest(name):
                blob, d, out = self.prepared()
                with self.assertRaisesRegex(VM.VaultError, msg):
                    self.m.fill({'request': R1, 'sealed': blob, 'assertion': make(out, blob)}, d)
                self.assertIsNone(d.typed)
                self.assertIsNone(self.m.locked(S1), 'a refused fill releases the browser')

    def test_a_passkey_from_another_website_or_without_face_id_is_refused(self):
        from test_webauthn import SoftKey
        for attr, val in (('origin', 'https://evil.example'), ('rp', 'evil.example'), ('uv', False)):
            with self.subTest(attr):
                blob, d, out = self.prepared()
                old = getattr(self.key, attr); setattr(self.key, attr, val)
                try:
                    a = self.assertion(out, blob)
                finally:
                    setattr(self.key, attr, old)
                with self.assertRaisesRegex(VM.VaultError, 'did not verify'):
                    self.m.fill({'request': R1, 'sealed': blob, 'assertion': a}, d)
                self.assertIsNone(d.typed)

    def test_late_approval_and_changed_sealed_copy_are_refused(self):
        blob, d, out = self.prepared()
        a = self.assertion(out, blob)
        self.t[0] += VM.REQUEST_S + 1
        with self.assertRaisesRegex(VM.VaultError, 'too late|no open sign-in'):
            self.m.fill({'request': R1, 'sealed': blob, 'assertion': a}, d)
        blob, d, out = self.prepared()
        other = self.login()                       # the droplet swaps in a different (validly sealed) copy after PREPARE
        with self.assertRaisesRegex(VM.VaultError, 'changed after'):
            self.m.fill({'request': R1, 'sealed': other, 'assertion': self.assertion(out, other)}, d)
        self.assertIsNone(d.typed)

    def test_sealed_data_is_bound_to_machine_entry_and_purpose_and_tampering_breaks_it(self):
        blob = self.login()
        d = json.loads(blob)
        for change in ({'aad': {**d['aad'], 'machine': 'pc'}}, {'aad': {**d['aad'], 'entry': 'c' * 16}}, {'aad': {**d['aad'], 'kind': 'meta'}},
                       {'ct': d['ct'][:-4] + ('AAAA' if d['ct'][-4:] != 'AAAA' else 'BBBB')}):
            with self.subTest(list(change)[0] + str(change.get('aad', {}).get('kind', ''))):
                bad = json.dumps({**d, **change})
                with self.assertRaises(VM.VaultError):
                    self.m.open_sealed(bad, change.get('aad', d['aad']).get('entry', E1), ('login', 'meta'))
        with self.assertRaisesRegex(VM.VaultError, 'another machine, login or purpose'):
            self.m.open_sealed(blob, E1, ('once',))
        other = VM.Machine(tempfile.mkdtemp(), name='mac')
        other.new_key()
        with self.assertRaisesRegex(VM.VaultError, 'could not be opened'):
            other.open_sealed(blob, E1, ('login',))

    def test_addresses_must_be_https_and_the_never_list_wins(self):
        for origins, msg in ((('http://portal.example.com',), 'not https'), (('https://a.example', 'https://b.example', 'https://c.example', 'https://d.example'), 'no valid address')):
            with self.assertRaisesRegex(VM.VaultError, msg):
                self.prepared(self.login(origins=origins))
        blob = seal(self.pub, {'v': 1, 'kind': 'login', 'entry': E1, 'machine': 'mac'}, {'origins': [SITE], 'login_url': 'https://evil.example/login', 'username': 'u', 'password': MARK})
        with self.assertRaisesRegex(VM.VaultError, 'not on the sealed address list'):
            self.prepared(blob)
        with self.assertRaisesRegex(VM.VaultError, 'never-browsed'):
            self.m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': self.login()}, Driver(), never=lambda u: True)
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
            self.prepared(driver=Driver(origin='https://evil.example'))
        self.assertIsNone(self.m.locked(S1))

    def test_ask_every_time_needs_a_password_sealed_for_this_request(self):
        meta = seal(self.pub, {'v': 1, 'kind': 'meta', 'entry': E1, 'machine': 'mac'}, {'v': 1, 'site': 'portal', 'origins': [SITE], 'login_url': SITE + '/login'})
        d = Driver()
        out = self.m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': meta}, d)
        self.assertEqual(out['mode'], 'ask')
        once = seal(self.pub, {'v': 1, 'kind': 'once', 'entry': E1, 'machine': 'mac', 'request': 'c' * 16}, {'username': 'u', 'password': MARK})
        with self.assertRaisesRegex(VM.VaultError, 'another request'):
            self.m.fill({'request': R1, 'sealed': once, 'assertion': self.assertion(out, once)}, d)
        out = self.m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': meta}, d)
        once = seal(self.pub, {'v': 1, 'kind': 'once', 'entry': E1, 'machine': 'mac', 'request': R1}, {'username': 'u', 'password': MARK})
        self.assertEqual(self.m.fill({'request': R1, 'sealed': once, 'assertion': self.assertion(out, once)}, d)['status'], 'signed_in')
        # a saved (stored) login cannot be passed off where a one-time one is expected
        out = self.m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': meta}, d)
        stored = self.login()
        with self.assertRaisesRegex(VM.VaultError, 'another machine, login or purpose'):
            self.m.fill({'request': R1, 'sealed': stored, 'assertion': self.assertion(out, stored)}, d)

    def test_codes_keep_the_lock_and_are_limited(self):
        blob, d, out = self.prepared(driver=Driver(status='needs_code'))
        self.assertEqual(self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)['status'], 'needs_code')
        self.assertEqual(self.m.locked(S1), R1)
        code = lambda c, kind='code', req=R1: seal(self.pub, {'v': 1, 'kind': kind, 'entry': E1, 'machine': 'mac', 'request': req}, {'code': c})
        with self.assertRaisesRegex(VM.VaultError, 'not a code'):
            self.m.code({'request': R1, 'sealed': code('rm -rf /')}, d)
        with self.assertRaisesRegex(VM.VaultError, 'another request'):
            self.m.code({'request': R1, 'sealed': code('123456', req='c' * 16)}, d)
        self.assertEqual(self.m.code({'request': R1, 'sealed': code('123456')}, d)['status'], 'signed_in')
        self.assertIsNone(self.m.locked(S1))
        with self.assertRaisesRegex(VM.VaultError, 'no sign-in is waiting'):
            self.m.code({'request': R1, 'sealed': code('123456')}, d)

    def test_the_owners_choice_of_where_the_code_goes_is_one_of_the_ways_read_and_is_used_once(self):
        """1.7.9 (Nov 27, MyChart Central and Verizon): the site asks where to send its code. The machine keeps the ways it read and
        the browser locked; the owner's choice must be one of them, once; the driver presses it and the code step follows."""
        seen = []
        class Choosy(Driver):
            def __call__(self, op, payload, secret=None):
                if op == 'fill':
                    self.typed = 'x'
                    return {'status': 'needs_choice', 'typed': True, 'cleared': True, 'question': 'How would you like to receive the code?',
                            'choices': [{'id': 'c1', 'kind': 'text', 'label': 'Text to my phone'}, {'id': 'c2', 'kind': 'email', 'label': 'Send to my email'},
                                        {'id': 'c9', 'kind': 'text', 'label': 'bad id'}, {'id': 'c3', 'kind': 'teleport', 'label': 'bad kind'}]}
                if op == 'choose':
                    seen.append(payload['choice'])
                    return {'status': 'needs_code', 'reason': 'code_by_email', 'typed': True, 'cleared': True}
                return super().__call__(op, payload, secret)
        blob, d, out = self.prepared(driver=Choosy())
        r = self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)
        self.assertEqual(r['status'], 'needs_choice')
        self.assertEqual(r['choices'], [{'id': 'c1', 'kind': 'text', 'label': 'Text to my phone'}, {'id': 'c2', 'kind': 'email', 'label': 'Send to my email'}])
        self.assertEqual(self.m.locked(S1), R1, 'the browser stays with this sign-in while the owner chooses')
        with self.assertRaisesRegex(VM.VaultError, 'not one of the ways'):
            self.m.choose({'request': R1, 'choice': 'c3'}, d)
        self.assertEqual(self.m.choose({'request': R1, 'choice': 'c2'}, d)['status'], 'needs_code')
        self.assertEqual(seen, [{'kind': 'email', 'label': 'Send to my email'}], 'the driver gets the way as read, not anything sent with the job')
        with self.assertRaisesRegex(VM.VaultError, 'already made'):
            self.m.choose({'request': R1, 'choice': 'c1'}, d)
        self.assertEqual(self.m.locked(S1), R1, 'and the code step has the browser')

    def test_a_second_choice_screen_goes_to_the_owner_again_and_a_fourth_ends_the_sign_in(self):
        """1.7.12 (Nov 28): a site may ask in two steps (the method, then which number). Each screen's ways are kept here and chosen
        once; a site that keeps asking is stopped at the fourth screen and the browser released."""
        class Steps(Driver):
            n = 0
            def __call__(self, op, payload, secret=None):
                if op in ('fill', 'choose'):
                    Steps.n += 1
                    self.typed = 'x'
                    return {'status': 'needs_choice', 'typed': True, 'cleared': True, 'question': 'Which number?',
                            'choices': [{'id': 'c1', 'kind': 'text', 'label': 'screen %d' % Steps.n}]}
                return super().__call__(op, payload, secret)
        blob, d, out = self.prepared(driver=Steps())
        r = self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)
        self.assertEqual(r['choices'][0]['label'], 'screen 1')
        r = self.m.choose({'request': R1, 'choice': 'c1'}, d)
        self.assertEqual((r['status'], r['choices'][0]['label']), ('needs_choice', 'screen 2'))
        r = self.m.choose({'request': R1, 'choice': 'c1'}, d)
        self.assertEqual((r['status'], r['choices'][0]['label']), ('needs_choice', 'screen 3'))
        r = self.m.choose({'request': R1, 'choice': 'c1'}, d)
        self.assertEqual((r['status'], r.get('reason')), ('failed', 'too_many_choice_screens'))
        self.assertIsNone(self.m.locked(S1))

    def test_okta_choices_reach_the_driver_and_a_code_gets_five_minutes(self):
        """1.5.0: the sealed login's choices (code order, keep me signed in, remember device) go to the driver's fill and code
        steps, cleaned; anything else in them is dropped. A site asking for a code holds the browser for five minutes."""
        seen = []
        class Rec(Driver):
            def __call__(self, op, payload, secret=None):
                if op in ('fill', 'code'):
                    seen.append((op, payload.get('prefs')))
                return super().__call__(op, payload, secret)
        d = Rec(status='needs_code')
        blob = self.login(code_by=['call', 'text', 'push please', 7, 'okta_verify_code'], keep_signed_in=True, remember_device='yes', extra='x')
        blob, d, out = self.prepared(blob=blob, driver=d)
        self.assertEqual(self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)['status'], 'needs_code')
        want = {'code_by': ['call', 'text', 'okta_verify_code'], 'keep_signed_in': True, 'remember_device': False}
        self.assertEqual(seen, [('fill', want)])
        self.assertEqual(self.m.locked(S1), R1)
        self.t[0] += 290; self.assertEqual(self.m.locked(S1), R1)           # still waiting at 4 min 50 s
        code = seal(self.pub, {'v': 1, 'kind': 'code', 'entry': E1, 'machine': 'mac', 'request': R1}, {'code': '482913'})
        self.assertEqual(self.m.code({'request': R1, 'sealed': code}, d)['status'], 'signed_in')
        self.assertEqual(seen[-1], ('code', want))
        self.assertEqual(VM.clean_prefs({}), {'code_by': [], 'keep_signed_in': False, 'remember_device': False})
        self.assertEqual(VM.clean_prefs(None)['code_by'], [])

    def test_a_failed_fill_that_cannot_be_cleared_blanks_the_page(self):
        class Dirty(Driver):
            def __call__(self, op, payload, secret=None):
                self.calls.append(op)
                return {'ok': True, 'origin': SITE, 'step': 'password'} if op == 'prepare' else {'status': 'failed', 'typed': True, 'cleared': False} if op == 'fill' else {'ok': op != 'blank'}
        blob, d, out = self.prepared(driver=Dirty())
        r = self.m.fill({'request': R1, 'sealed': blob, 'assertion': self.assertion(out, blob)}, d)
        self.assertEqual(d.calls, ['prepare', 'fill', 'blank'])
        self.assertTrue(r['close_browser'], 'blanking failed too, so the worker closes that browser')

    def test_not_paired_and_lock_rules(self):
        m = VM.Machine(tempfile.mkdtemp())
        with self.assertRaisesRegex(VM.VaultError, 'not paired'):
            m.prepare({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': 'x'}, Driver())
        blob, d, out = self.prepared()
        with self.assertRaisesRegex(VM.VaultError, 'another sign-in is in progress'):
            self.m.prepare({'request': 'c' * 16, 'entry': E1, 'session_id': S1, 'sealed': blob}, d)
        self.m.cancel({'request': R1})
        self.assertIsNone(self.m.locked(S1))
        self.prepared()
        self.t[0] += VM.REQUEST_S + 1
        self.assertIsNone(self.m.locked(S1), 'the lock ends by itself')

    # ------------------------------------------------------------------ 1.4.0: site passkeys
    def made(self, rp='uber.com', curve=None):
        """What Chrome's built-in authenticator hands back after a site made a passkey: a PKCS#8 P-256 key and its ids."""
        import base64
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        k = ec.generate_private_key(curve or ec.SECP256R1())
        der = k.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        return {'credentialId': base64.b64encode(os.urandom(32)).decode(), 'rpId': rp, 'privateKey': base64.b64encode(der).decode(),
                'userHandle': base64.b64encode(b'owner').decode(), 'signCount': 0}

    def test_a_site_passkey_is_checked_before_it_is_kept(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        login = 'https://www.ubereats.com/login'
        for cred, origin, why in ((self.made(), 'https://evil.example', 'not part of'), (self.made(rp='com'), 'https://auth.uber.com', 'unusual site id'),
                                  (self.made(), 'http://auth.uber.com', 'not part of'), (self.made(curve=ec.SECP384R1()), 'https://auth.uber.com', 'not a P-256'),
                                  ({'rpId': 'uber.com'}, 'https://auth.uber.com', 'could not be read')):
            with self.subTest(why), self.assertRaisesRegex(VM.VaultError, why):
                self.m.passkey_store('ubereats', 'Uber Eats', login, cred, origin)
        with self.assertRaisesRegex(VM.VaultError, 'https'):
            self.m.passkey_store('ubereats', 'Uber Eats', 'http://www.ubereats.com', self.made(), 'https://auth.uber.com')
        self.assertEqual(self.m.site_passkeys(), {})
        entry, record = self.m.passkey_store('ubereats', 'Uber Eats', login, self.made(), 'https://account.uber.com', user_id='owner@example.com')
        f = os.path.join(self.m.dir, 'site-passkeys', 'site-passkey-%s.json' % entry)
        self.assertEqual(os.stat(f).st_mode & 0o777, 0o600)
        self.assertNotIn('privateKey', record)
        self.assertNotIn('owner@example.com', record, 'the user ID stays on the machine')
        self.assertNotIn('privateKey', open(self.m.state_path).read())
        self.assertFalse(self.m.site_passkeys()[entry]['confirmed'])

    def test_a_site_passkey_needs_the_owners_approval_and_the_exact_record_and_is_used_once(self):
        from test_webauthn import SoftKey
        cred = self.made()
        entry, record = self.m.passkey_store('ubereats', 'Uber Eats', 'https://www.ubereats.com/login', cred, 'https://account.uber.com')
        job = {'request': R1, 'entry': entry, 'session_id': S1, 'sealed': record}
        d = Driver(origin='https://auth.uber.com')
        with self.assertRaisesRegex(VM.VaultError, 'not on this machine'):
            self.m.prepare(job, d)                                   # not confirmed yet
        ch = VM.challenge_of(VM.passkey_add_request('mac', VM.sha(record)))
        with self.assertRaisesRegex(VM.VaultError, 'not paired with'):
            self.m.passkey_confirm(entry, {'record': VM.sha(record), 'assertion': approve(SoftKey(origin=ORIGIN, rp=RP), ch)})
        with self.assertRaisesRegex(VM.VaultError, 'different passkey'):
            self.m.passkey_confirm(entry, {'record': 'f' * 64, 'assertion': approve(self.key, ch)})
        self.m.passkey_confirm(entry, {'record': VM.sha(record), 'assertion': approve(self.key, ch)})
        self.assertTrue(self.m.site_passkeys()[entry]['confirmed'])
        with self.assertRaisesRegex(VM.VaultError, 'did not make'):
            self.m.prepare(dict(job, sealed=record.replace('www.ubereats.com', 'www.ubereats.com.evil.example')), d)
        self.assertIsNone(self.m.locked(S1))
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
            self.m.prepare(job, Driver(origin='https://evil.example'))
        out = self.m.prepare(job, d)
        self.assertEqual((out['step'], out['mode'], out['origin']), ('passkey', 'passkey', 'https://auth.uber.com'))
        with self.assertRaisesRegex(VM.VaultError, 'no passkey approval'):
            self.m.fill({'request': R1, 'sealed': record}, d)
        self.assertNotIn('passkey', d.calls)
        out = self.m.prepare(job, d)
        r = self.m.fill({'request': R1, 'sealed': record, 'assertion': self.assertion(out, record, entry=entry)}, d)
        self.assertEqual(r['status'], 'signed_in')
        self.assertEqual(d.typed, hashlib.sha256(cred['privateKey'].encode()).hexdigest())
        self.assertEqual((d.passkey_input['rp'], d.passkey_input['origins']), ('uber.com', ['https://www.ubereats.com']))
        self.assertNotIn(cred['privateKey'], json.dumps(r) + json.dumps(out))
        self.assertEqual(self.m._secret_get('site-passkey-' + entry)['signCount'], 1, 'the counter the site saw is kept')
        self.assertIsNone(self.m.locked(S1))
        with self.assertRaisesRegex(VM.VaultError, 'no open sign-in'):
            self.m.fill({'request': R1, 'sealed': record, 'assertion': self.assertion(out, record, entry=entry)}, d)
        # a second passkey made for the same short name replaces the first once approved; forget deletes the key
        e2, rec2 = self.m.passkey_store('ubereats', 'Uber Eats', 'https://www.ubereats.com/login', self.made(), 'https://account.uber.com')
        self.m.passkey_confirm(e2, {'record': VM.sha(rec2), 'assertion': approve(self.key, VM.challenge_of(VM.passkey_add_request('mac', VM.sha(rec2))))})
        self.assertEqual(list(self.m.site_passkeys()), [e2])
        self.assertIsNone(self.m._secret_get('site-passkey-' + entry))
        self.assertEqual(self.m.forget({'entry': e2}), {'ok': True, 'forgotten': True})
        self.assertEqual(self.m.site_passkeys(), {})

    # ------------------------------------------------------------------ 1.9.0: "Sign in with Google" logins
    def test_a_google_login_is_checked_before_it_is_kept(self):
        for args, why in ((('Job site', 'H', 'https://app.jobs.example.com/access', 'owner@example.com'), 'short name'),
                          (('jobsite', 'H', 'http://app.jobs.example.com/access', 'owner@example.com'), 'https'),
                          (('jobsite', 'H', 'https://accounts.google.com/', 'owner@example.com'), "not Google's"),
                          (('jobsite', 'H', 'https://app.jobs.example.com/access', 'owner'), 'e-mail address'),
                          (('jobsite', 'H', 'https://app.jobs.example.com/access', ''), 'e-mail address')):
            with self.assertRaisesRegex(VM.VaultError, why):
                self.m.google_store(*args)
        self.assertEqual(self.m.site_passkeys(), {})
        entry, record = self.m.google_store('jobsite', 'a jobs site', 'https://app.jobs.example.com/access', ' Owner@Example.com ', wait_s=999)
        rec, kept = json.loads(record), self.m.site_passkeys()[entry]
        self.assertEqual((rec['kind'], rec['via'], rec['rp_id'], rec['site']), ('passkey', 'google', 'app.jobs.example.com', 'jobsite'))
        self.assertNotIn('owner@example.com', record.lower(), 'the account stays on this machine; the record carries its hash')
        self.assertEqual((kept['account'], kept['wait_s'], kept['confirmed'], kept['via']), ('owner@example.com', 20, False, 'google'))
        self.assertIsNone(self.m._secret_get('site-passkey-' + entry), 'there is no key to keep')
        # other addresses of the same website: part of the approved record, never Google's, never plain http
        for bad in ('http://ai.jobs.example.com', 'https://accounts.google.com', 'not an address'):
            with self.assertRaisesRegex(VM.VaultError, 'another address'):
                self.m.google_store('jobsite', 'H', 'https://app.jobs.example.com/access', 'owner@example.com', also=[bad])
        e2, r2 = self.m.google_store('jobsite', 'H', 'https://app.jobs.example.com/access', 'owner@example.com',
                                     also=['https://ai.jobs.example.com/fellow', 'https://app.jobs.example.com', 'https://ai.jobs.example.com'])
        self.assertEqual(json.loads(r2)['also'], ['https://ai.jobs.example.com'])
        self.m.passkey_confirm(e2, {'record': VM.sha(r2), 'assertion': approve(self.key, VM.challenge_of(VM.passkey_add_request('mac', VM.sha(r2))))})
        d = Driver(origin='https://ai.jobs.example.com')
        out = self.m.prepare({'request': R1, 'entry': e2, 'session_id': S1, 'sealed': r2}, d)
        self.assertEqual(d.prepare_input['origins'], ['https://app.jobs.example.com', 'https://ai.jobs.example.com'])
        self.m.release(S1)

    def test_an_address_that_was_not_saved_is_named(self):
        """1.9.4: before and after Google; only an address-shaped value, so the owner can add it (vault-google add ... --also)."""
        entry, record = self.m.google_store('jobsite', 'a jobs site', 'https://app.jobs.example.com/access', 'owner@example.com')
        self.m.passkey_confirm(entry, {'record': VM.sha(record), 'assertion': approve(self.key, VM.challenge_of(VM.passkey_add_request('mac', VM.sha(record))))})
        job = {'request': R1, 'entry': entry, 'session_id': S1, 'sealed': record}
        says = {}
        def d(op, payload, secret=None):
            return says[op]
        for origin, tail in (('https://ai.jobs.example.com', 'google_page_on_other_address https://ai.jobs.example.com'), ('https://x/<script>', 'wrong_address'), (None, 'wrong_address')):
            says['prepare'] = {'ok': False, 'reason': 'wrong_address', 'origin': origin}
            with self.assertRaises(VM.VaultError) as e:
                self.m.prepare(job, d)
            self.assertEqual(str(e.exception), 'sign-in page refused: ' + tail)
        says['prepare'] = {'ok': True, 'origin': 'https://app.jobs.example.com', 'step': 'google'}
        for origin, reason in (('https://ai.jobs.example.com', 'google_came_back_elsewhere https://ai.jobs.example.com'), ('javascript:x', 'wrong_address')):
            out = self.m.prepare(job, d)
            says['google'] = {'status': 'failed', 'reason': 'wrong_address', 'origin': origin}
            r = self.m.fill({'request': R1, 'sealed': record, 'assertion': self.assertion(out, record, entry=entry)}, d)
            self.assertEqual((r['status'], r['reason']), ('failed', reason))
            self.assertIsNone(self.m.locked(S1))

    def test_the_droplet_accepts_a_google_login_record_as_it_stands(self):
        import signin_vault as SV
        entry, record = self.m.google_store('jobsite', 'a jobs site', 'https://app.jobs.example.com/access', 'owner@example.com')
        d = SV.passkey_record_of(record)
        self.assertIsNotNone(d, 'the server of 0.57.5 keeps and relays this record without a change')
        self.assertEqual((d['site'], d['rp_id'], d.get('via')), ('jobsite', 'app.jobs.example.com', 'google'))
        self.assertIsNone(SV.passkey_record_of(record.replace('jobs.example', 'jobs.example2')[:len(record) - 1]))

    def test_a_google_login_needs_the_owners_approval_each_time_and_hands_the_driver_no_secret(self):
        entry, record = self.m.google_store('jobsite', 'a jobs site', 'https://app.jobs.example.com/access', 'owner@example.com', wait_s=15)
        job = {'request': R1, 'entry': entry, 'session_id': S1, 'sealed': record}
        d = Driver(origin='https://app.jobs.example.com')
        with self.assertRaisesRegex(VM.VaultError, 'not on this machine'):
            self.m.prepare(job, d)                                   # not confirmed yet
        self.m.passkey_confirm(entry, {'record': VM.sha(record), 'assertion': approve(self.key, VM.challenge_of(VM.passkey_add_request('mac', VM.sha(record))))})
        with self.assertRaisesRegex(VM.VaultError, 'did not make'):
            self.m.prepare(dict(job, sealed=record.replace('app.jobs.example.com', 'app.jobs.example.com.evil.example')), d)
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):   # exactly the saved address: a Google login has no wider site id
            self.m.prepare(job, Driver(origin='https://auth.jobs.example.com'))
        with self.assertRaisesRegex(VM.VaultError, 'never-browsed'):
            self.m.prepare(job, d, never=lambda url: True)
        out = self.m.prepare(job, d)
        self.assertEqual((out['step'], out['mode'], out['origin']), ('passkey', 'passkey', 'https://app.jobs.example.com'))
        self.assertEqual((d.prepare_input.get('google'), d.prepare_input.get('rp')), (True, None))
        with self.assertRaisesRegex(VM.VaultError, 'no passkey approval'):
            self.m.fill({'request': R1, 'sealed': record}, d)
        self.assertNotIn('google', d.calls, 'nothing is pressed without the approval')
        out = self.m.prepare(job, d)
        r = self.m.fill({'request': R1, 'sealed': record, 'assertion': self.assertion(out, record, entry=entry)}, d)
        self.assertEqual(r['status'], 'signed_in')
        self.assertEqual(d.google_input, {'origins': ['https://app.jobs.example.com'], 'account': 'owner@example.com', 'verify_wait_s': 15})
        self.assertIsNone(d.google_secret); self.assertNotIn('passkey', d.calls)
        self.assertIsNone(self.m.locked(S1))
        with self.assertRaisesRegex(VM.VaultError, 'no open sign-in'):   # one approval, one use
            self.m.fill({'request': R1, 'sealed': record, 'assertion': self.assertion(out, record, entry=entry)}, d)
        # Google asks the owner to verify: the stop is passed on as it is, and the browser is released
        d2 = Driver(origin='https://app.jobs.example.com', status='failed')
        out = self.m.prepare(job, d2)
        r = self.m.fill({'request': R1, 'sealed': record, 'assertion': self.assertion(out, record, entry=entry)}, d2)
        self.assertEqual((r['status'], r['reason']), ('failed', 'google_wants_verification')); self.assertIsNone(self.m.locked(S1))
        self.assertEqual(self.m.forget({'entry': entry}), {'ok': True, 'forgotten': True})
        self.assertEqual(self.m.site_passkeys(), {})

    def test_the_droplet_copy_of_the_request_format_matches(self):
        import signin_vault as SV
        args = (R1, E1, 'mac', SITE, 'n' * 43, 1800000000, 'a' * 64)
        self.assertEqual(SV.fill_request(*args), VM.fill_request(*args))
        self.assertEqual(SV.pair_request('mac', self.fp), VM.pair_request('mac', self.fp))
        self.assertEqual(SV.fingerprint('mac', self.pub, ORIGIN, self.passkeys), self.fp)
        self.assertEqual(SV.show(self.fp), VM.show(self.fp))
        self.assertEqual(SV.passkey_add_request('mac', 'a' * 64), VM.passkey_add_request('mac', 'a' * 64))
        rec = VM.passkey_record(E1, 'mac', 'ubereats', 'Uber Eats', 'uber.com', 'https://www.ubereats.com', 'cid')
        self.assertEqual(SV.passkey_record_of(rec)['rp_id'], 'uber.com', 'the droplet reads the record the machine makes')


class Maps170(unittest.TestCase):
    """1.7.0: the parts of sign-in maps checked in Python on the machine (the page-side checks are in signin_map.cjs and the
    browser sandbox, web/browser_tests/test_signin_agent_browser.py). No cryptography needed."""

    def test_fill_request_agrees_with_the_droplet(self):
        import signin_vault as SV
        args = ('r' * 16, E1, 'mac', SITE, 'N' * 43, 1800000180, 'f' * 64)
        self.assertEqual(VM.fill_request(*args), SV.fill_request(*args), 'no map: the 0.45 request, unchanged')
        self.assertNotIn(b'map', VM.fill_request(*args))
        full = args + ('a' * 64, 'b' * 64)
        self.assertEqual(VM.fill_request(*full), SV.fill_request(*full))
        self.assertIn(b'"map":"' + b'a' * 64, VM.fill_request(*full))

    def test_maps_from_real_pages_pass_the_machine_check(self):
        import signin_bench as B
        import signin_bench_pages as P
        import signin_map as SM
        n = 0
        for name, (src, mode, ref, _) in B.CASES.items():
            if src != 'real' or ref.get('action') != 'map':
                continue
            o = P.expand(P.REAL[name])
            m, problems = SM.build_from_agent(ref, o, [], o['url'])
            self.assertEqual(problems, [], name)
            copy = json.loads(json.dumps(m))
            self.assertIs(VM.check_map(copy), copy, name)
            n += 1
        self.assertGreaterEqual(n, 15)
        with self.assertRaises(VM.VaultError):
            VM.check_map({'v': 2})
        with self.assertRaises(VM.VaultError):
            VM.check_map({'v': 1, 'notes': 'x' * 13000})

    def test_extra_values_are_bounded(self):
        self.assertEqual(VM.clean_extras({'institution': 'Riverside'}), {'institution': 'Riverside'})
        self.assertEqual(VM.clean_extras({'Institution': 'x', 'ok_name': '', 'bad': 'a\nb', 'long': 'x' * 201}), {})
        self.assertEqual(VM.clean_extras({str(i): 'x' for i in range(5)}), {})
        self.assertEqual(VM.clean_extras('nope'), {})
        self.assertEqual((VM.CONSULT_S, VM.CONSULT_STEPS), (120, 3))


if __name__ == '__main__':
    unittest.main()
