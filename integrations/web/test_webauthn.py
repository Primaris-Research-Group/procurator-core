"""0.44.0: stdlib passkey verification (webauthn.py) and the owner passkey store (passkeys.py), with a software authenticator."""
import hashlib
import json
import secrets
import sqlite3
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
import threading

import passkeys as PK
import webauthn as W

ORIGIN, RP = 'https://assistant.example.com', 'assistant.example.com'


def cbor(v):
    def head(major, n):
        if n < 24:
            return bytes([major << 5 | n])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([major << 5 | info]) + n.to_bytes(size, 'big')
    if isinstance(v, bool):
        return bytes([0xf5 if v else 0xf4])
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        b = v.encode()
        return head(3, len(b)) + b
    if isinstance(v, list):
        return head(4, len(v)) + b''.join(cbor(x) for x in v)
    if isinstance(v, dict):
        return head(5, len(v)) + b''.join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(v)


def der(r, s):
    def i(x):
        b = x.to_bytes((x.bit_length() + 8) // 8, 'big')
        return b'\x02' + bytes([len(b)]) + b
    body = i(r) + i(s)
    return b'\x30' + bytes([len(body)]) + body


class SoftKey:
    """A software P-256 passkey: makes registration and assertion responses the way a browser returns them."""
    def __init__(self, uv=True, origin=ORIGIN, rp=RP):
        self.d = secrets.randbelow(W.N - 1) + 1
        self.pub = W.ec_mul(self.d, W.G)
        self.cred = secrets.token_bytes(32)
        self.count, self.uv, self.origin, self.rp = 0, uv, origin, rp

    def sign(self, msg):
        z = int.from_bytes(hashlib.sha256(msg).digest(), 'big')
        while True:
            k = secrets.randbelow(W.N - 1) + 1
            r = W.ec_mul(k, W.G)[0] % W.N
            s = pow(k, -1, W.N) * (z + r * self.d) % W.N
            if r and s:
                return der(r, s)

    def flags(self, at=False):
        return W.FLAG_UP | (W.FLAG_UV if self.uv else 0) | (W.FLAG_AT if at else 0)

    def client(self, kind, challenge):
        return json.dumps({'type': kind, 'challenge': challenge, 'origin': self.origin, 'crossOrigin': False}).encode()

    def create(self, options):
        ch = options['publicKey']['challenge']
        cose = {1: 2, 3: -7, -1: 1, -2: self.pub[0].to_bytes(32, 'big'), -3: self.pub[1].to_bytes(32, 'big')}
        ad = hashlib.sha256(self.rp.encode()).digest() + bytes([self.flags(True)]) + (0).to_bytes(4, 'big') + bytes(16) + len(self.cred).to_bytes(2, 'big') + self.cred + cbor(cose)
        return {'clientDataJSON': W.b64u(self.client('webauthn.create', ch)), 'attestationObject': W.b64u(cbor({'fmt': 'none', 'attStmt': {}, 'authData': ad}))}

    def get(self, options):
        self.count += 1
        cdj = self.client('webauthn.get', options['publicKey']['challenge'])
        ad = hashlib.sha256(self.rp.encode()).digest() + bytes([self.flags()]) + self.count.to_bytes(4, 'big')
        return W.b64u(self.cred), {'clientDataJSON': W.b64u(cdj), 'authenticatorData': W.b64u(ad), 'signature': W.b64u(self.sign(ad + hashlib.sha256(cdj).digest())),
                                   'userHandle': W.b64u(PK.OWNER_HANDLE)}


class FakeSessions:
    def __init__(self, path):
        self.path, self.lock, self.t = path, threading.RLock(), 1_800_000_000.0
        with self.db() as db:
            db.execute('CREATE TABLE sessions(id_hash TEXT PRIMARY KEY, revoked REAL)')

    def now(self):
        return self.t

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()


class Crypto(unittest.TestCase):
    def test_es256_known_answer_and_tamper(self):
        k = SoftKey()
        sig = k.sign(b'hello')
        self.assertTrue(W.verify_es256(k.pub, b'hello', sig))
        self.assertFalse(W.verify_es256(k.pub, b'hellp', sig))
        self.assertFalse(W.verify_es256(SoftKey().pub, b'hello', sig))
        self.assertFalse(W.verify_es256((k.pub[0], k.pub[1] + 1), b'hello', sig), 'a point off the curve is refused')

    def test_against_the_cryptography_library_when_present(self):
        try:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
        except ImportError:
            self.skipTest('cryptography not installed')
        key = ec.generate_private_key(ec.SECP256R1())
        n = key.public_key().public_numbers()
        sig = key.sign(b'msg', ec.ECDSA(hashes.SHA256()))
        self.assertTrue(W.verify_es256((n.x, n.y), b'msg', sig))
        rk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        rn = rk.public_key().public_numbers()
        rs = rk.sign(b'msg', padding.PKCS1v15(), hashes.SHA256())
        self.assertTrue(W.verify_rs256((rn.n, rn.e), b'msg', rs))
        self.assertFalse(W.verify_rs256((rn.n, rn.e), b'msh', rs))

    def test_cbor_refuses_indefinite_and_truncated(self):
        self.assertEqual(W.cbor_decode(cbor({1: [b'a', 'b', -7, True]}))[0], {1: [b'a', 'b', -7, True]})
        for bad in (b'\x5f', b'\x58\x05ab', b'\xa1', b'\x9f'):
            with self.assertRaises(W.WebAuthnError):
                W.cbor_decode(bad)

    def test_unsupported_algorithm_is_named(self):
        with self.assertRaisesRegex(W.WebAuthnError, 'ES256 or RS256'):
            W.cose_key({1: 1, 3: -8, -1: 6, -2: b'x' * 32})


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = FakeSessions(str(Path(self.tmp.name) / 'd.sqlite3'))
        self.pk = PK.Passkeys(self.s, ORIGIN)

    def tearDown(self):
        self.tmp.cleanup()

    def enroll(self, key=None):
        key = key or SoftKey()
        token = self.pk.enroll_link()
        opts = self.pk.begin_enroll(token)
        out = self.pk.finish_enroll(opts['ceremony'], key.create(opts), 'iPhone')
        return key, out

    def test_bootstrap_needs_a_server_link_and_is_single_use(self):
        with self.assertRaises(PermissionError):
            self.pk.begin_enroll(None, {'method': 'telegram_link'})
        token = self.pk.enroll_link()
        o1, o2 = self.pk.begin_enroll(token), self.pk.begin_enroll(token)
        key = SoftKey()
        out = self.pk.finish_enroll(o1['ceremony'], key.create(o1), 'Mac')
        self.assertEqual(len(out['recovery_codes']), 8)
        with self.assertRaisesRegex(W.WebAuthnError, 'expired or was already used'):
            self.pk.finish_enroll(o2['ceremony'], SoftKey().create(o2), 'second via the same link')
        self.assertEqual(len(self.pk.active()), 1)

    def test_enroll_link_expires(self):
        token = self.pk.enroll_link()
        self.s.t += 11 * 60
        with self.assertRaises(PermissionError):
            self.pk.begin_enroll(token)

    def test_signin_and_replay_and_counter(self):
        key, _ = self.enroll()
        opts = self.pk.begin_assert('signin')
        cred, resp = key.get(opts)
        self.assertEqual(self.pk.finish_assert(opts['ceremony'], 'signin', cred, resp)['cred_id'], cred)
        with self.assertRaisesRegex(W.WebAuthnError, 'already used'):
            self.pk.finish_assert(opts['ceremony'], 'signin', cred, resp)
        opts2 = self.pk.begin_assert('signin')
        key.count = 0  # a cloned authenticator replays an old counter
        cred, resp = key.get(opts2)
        with self.assertRaisesRegex(W.WebAuthnError, 'counter went backwards'):
            self.pk.finish_assert(opts2['ceremony'], 'signin', cred, resp)

    def test_wrong_origin_wrong_rp_no_uv_and_wrong_purpose_refused(self):
        key, _ = self.enroll()
        for attr, val, msg in (('origin', 'https://evil.example', 'different website'), ('rp', 'evil.example', 'different website'), ('uv', False, 'did not verify you')):
            old = getattr(key, attr)
            setattr(key, attr, val)
            opts = self.pk.begin_assert('signin')
            cred, resp = key.get(opts)
            with self.assertRaisesRegex(W.WebAuthnError, msg):
                self.pk.finish_assert(opts['ceremony'], 'signin', cred, resp)
            setattr(key, attr, old)
        opts = self.pk.begin_assert('approve', {'build': 'a' * 16})
        cred, resp = key.get(opts)
        with self.assertRaisesRegex(W.WebAuthnError, 'expired or was already used'):
            self.pk.finish_assert(opts['ceremony'], 'signin', cred, resp)

    def test_approval_binding_comes_back_from_the_server(self):
        key, _ = self.enroll()
        binding = {'build': 'a' * 16, 'hash': 'b' * 16, 'base_commit': 'c' * 40}
        opts = self.pk.begin_assert('approve', binding)
        cred, resp = key.get(opts)
        self.assertEqual(self.pk.finish_assert(opts['ceremony'], 'approve', cred, resp)['binding'], binding)

    def test_signature_from_another_key_with_an_enrolled_id_is_refused(self):
        key, _ = self.enroll()
        imp = SoftKey()
        imp.cred = key.cred
        opts = self.pk.begin_assert('signin')
        cred, resp = imp.get(opts)
        with self.assertRaisesRegex(W.WebAuthnError, 'did not verify'):
            self.pk.finish_assert(opts['ceremony'], 'signin', cred, resp)

    def test_revoke_and_recovery(self):
        key, out = self.enroll()
        code = out['recovery_codes'][0]
        self.assertTrue(self.pk.use_recovery(code.upper()))
        with self.assertRaises(ValueError):
            self.pk.use_recovery(code)
        self.assertEqual(self.pk.recovery_left(), 7)
        opts = self.pk.begin_enroll(None, {'method': 'recovery'})
        k2 = SoftKey()
        self.assertIsNone(self.pk.finish_enroll(opts['ceremony'], k2.create(opts), 'Backup key')['recovery_codes'])
        self.assertEqual(self.pk.revoke(W.b64u(key.cred)), 1)
        opts = self.pk.begin_assert('signin')
        self.assertEqual(opts['publicKey']['allowCredentials'], [{'type': 'public-key', 'id': W.b64u(k2.cred)}])
        cred, resp = key.get(opts)
        with self.assertRaisesRegex(W.WebAuthnError, 'revoked'):
            self.pk.finish_assert(opts['ceremony'], 'signin', cred, resp)


if __name__ == '__main__':
    unittest.main()
