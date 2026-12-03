"""Passkey (WebAuthn) verification with the Python standard library only (0.44.0, Nov 21 2026).

The dashboard broker is stdlib-only, so this module carries the three pieces a relying party needs:
  * a CBOR decoder for the attestation object and the COSE public key (definite lengths only, as WebAuthn requires);
  * signature checks for ES256 (ECDSA P-256 + SHA-256, what iCloud Keychain, Google Password Manager, Windows Hello
    and security keys use) and RS256 (RSASSA-PKCS1-v1_5 + SHA-256, older Windows Hello);
  * registration and assertion checks: type, challenge, origin, RP ID hash, user presence AND user verification,
    signature counter, credential id.
Attestation is requested as "none"; the owner enrolls their own device, so the authenticator's maker is not checked.
Nothing here signs: the server only verifies. Signing helpers for tests live in test_webauthn.py.
"""
import base64
import hashlib
import hmac
import json

ES256, RS256 = -7, -257
ALGS = (ES256, RS256)
FLAG_UP, FLAG_UV, FLAG_AT, FLAG_ED = 0x01, 0x04, 0x40, 0x80


class WebAuthnError(ValueError):
    pass


def b64u(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def unb64u(s):
    if not isinstance(s, str) or len(s) > 20000:
        raise WebAuthnError('not base64url text')
    try:
        return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
    except Exception as e:
        raise WebAuthnError('not base64url text') from e


# ---------------------------------------------------------------- CBOR (RFC 8949 subset)
def cbor_decode(data, i=0, depth=0):
    """(value, next_index). Integers, byte/text strings, arrays, maps, false/true/null. No indefinite lengths, no tags."""
    if depth > 16:
        raise WebAuthnError('CBOR nested too deeply')
    if i >= len(data):
        raise WebAuthnError('CBOR ended early')
    ib = data[i]
    major, info = ib >> 5, ib & 0x1f
    i += 1
    if info < 24:
        arg = info
    elif info in (24, 25, 26, 27):
        n = 1 << (info - 24)
        if i + n > len(data):
            raise WebAuthnError('CBOR ended early')
        arg = int.from_bytes(data[i:i + n], 'big')
        i += n
    else:
        raise WebAuthnError('CBOR indefinite length or reserved value')
    if major == 0:
        return arg, i
    if major == 1:
        return -1 - arg, i
    if major in (2, 3):
        if i + arg > len(data):
            raise WebAuthnError('CBOR string runs past the end')
        raw = bytes(data[i:i + arg])
        return (raw if major == 2 else raw.decode('utf-8')), i + arg
    if major == 4:
        if arg > 1000:
            raise WebAuthnError('CBOR array too long')
        out = []
        for _ in range(arg):
            v, i = cbor_decode(data, i, depth + 1)
            out.append(v)
        return out, i
    if major == 5:
        if arg > 1000:
            raise WebAuthnError('CBOR map too long')
        out = {}
        for _ in range(arg):
            k, i = cbor_decode(data, i, depth + 1)
            if isinstance(k, (list, dict)):
                raise WebAuthnError('CBOR map key is not a plain value')
            v, i = cbor_decode(data, i, depth + 1)
            out[k] = v
        return out, i
    if major == 7 and info in (20, 21, 22):
        return {20: False, 21: True, 22: None}[info], i
    raise WebAuthnError('CBOR type not used by WebAuthn')


# ---------------------------------------------------------------- P-256
P = 2 ** 256 - 2 ** 224 + 2 ** 192 + 2 ** 96 - 1
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296, 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def on_curve(pt):
    x, y = pt
    return 0 <= x < P and 0 <= y < P and (y * y - (x * x * x - 3 * x + B)) % P == 0


def _jdouble(p):
    x, y, z = p
    if not y or not z:
        return (0, 1, 0)
    yy = y * y % P
    s = 4 * x * yy % P
    zz = z * z % P
    m = 3 * (x - zz) * (x + zz) % P          # a = -3
    x3 = (m * m - 2 * s) % P
    return (x3, (m * (s - x3) - 8 * yy * yy) % P, 2 * y * z % P)


def _jadd(p, q):
    if not p[2]:
        return q
    if not q[2]:
        return p
    x1, y1, z1 = p
    x2, y2, z2 = q
    z1z1, z2z2 = z1 * z1 % P, z2 * z2 % P
    u1, u2 = x1 * z2z2 % P, x2 * z1z1 % P
    s1, s2 = y1 * z2 * z2z2 % P, y2 * z1 * z1z1 % P
    if u1 == u2:
        return _jdouble(p) if s1 == s2 else (0, 1, 0)
    h, r = (u2 - u1) % P, (s2 - s1) % P
    hh = h * h % P
    hhh = h * hh % P
    v = u1 * hh % P
    x3 = (r * r - hhh - 2 * v) % P
    return (x3, (r * (v - x3) - s1 * hhh) % P, h * z1 * z2 % P)


def _jmul(k, pt):
    acc, add = (0, 1, 0), (pt[0], pt[1], 1)
    while k:
        if k & 1:
            acc = _jadd(acc, add)
        add = _jdouble(add)
        k >>= 1
    return acc


def _affine(p):
    if not p[2]:
        return None
    zi = pow(p[2], -1, P)
    zi2 = zi * zi % P
    return (p[0] * zi2 % P, p[1] * zi2 * zi % P)


def ec_mul(k, pt):
    """Affine k·pt (used by tests to make keys and signatures)."""
    return _affine(_jmul(k, pt))


def der_signature(sig):
    """(r, s) from an ASN.1 DER ECDSA signature: SEQUENCE { INTEGER r, INTEGER s }."""
    def read_int(b, i):
        if i + 2 > len(b) or b[i] != 0x02:
            raise WebAuthnError('signature is not DER')
        n = b[i + 1]
        if n == 0 or n > 33 or i + 2 + n > len(b):
            raise WebAuthnError('signature is not DER')
        return int.from_bytes(b[i + 2:i + 2 + n], 'big'), i + 2 + n
    if len(sig) < 8 or len(sig) > 72 or sig[0] != 0x30 or sig[1] != len(sig) - 2:
        raise WebAuthnError('signature is not DER')
    r, i = read_int(sig, 2)
    s, i = read_int(sig, i)
    if i != len(sig):
        raise WebAuthnError('signature is not DER')
    return r, s


def verify_es256(pub, message, sig):
    x, y = pub
    if not on_curve((x, y)):
        return False
    r, s = der_signature(sig)
    if not (1 <= r < N and 1 <= s < N):
        return False
    z = int.from_bytes(hashlib.sha256(message).digest(), 'big')
    w = pow(s, -1, N)
    pt = _affine(_jadd(_jmul(z * w % N, G), _jmul(r * w % N, (x, y))))
    return pt is not None and pt[0] % N == r


DIGEST_INFO_SHA256 = bytes.fromhex('3031300d060960864801650304020105000420')


def verify_rs256(pub, message, sig):
    n, e = pub
    k = (n.bit_length() + 7) // 8
    if n.bit_length() < 2048 or e < 3 or len(sig) != k:
        return False
    em = pow(int.from_bytes(sig, 'big'), e, n).to_bytes(k, 'big')
    t = DIGEST_INFO_SHA256 + hashlib.sha256(message).digest()
    expected = b'\x00\x01' + b'\xff' * (k - len(t) - 3) + b'\x00' + t
    return hmac.compare_digest(em, expected)


# ---------------------------------------------------------------- COSE keys
def cose_key(raw):
    """{'alg': -7|-257, 'key': (x, y) | (n, e)} from a COSE_Key map."""
    if not isinstance(raw, dict):
        raise WebAuthnError('public key is not a COSE map')
    alg, kty = raw.get(3), raw.get(1)
    if alg == ES256 and kty == 2 and raw.get(-1) == 1:
        x, y = raw.get(-2), raw.get(-3)
        if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == 32 and len(y) == 32):
            raise WebAuthnError('P-256 key coordinates are not 32 bytes')
        pt = (int.from_bytes(x, 'big'), int.from_bytes(y, 'big'))
        if not on_curve(pt):
            raise WebAuthnError('P-256 key is not on the curve')
        return {'alg': ES256, 'key': pt}
    if alg == RS256 and kty == 3:
        n, e = raw.get(-1), raw.get(-2)
        if not (isinstance(n, bytes) and isinstance(e, bytes)):
            raise WebAuthnError('RSA key is malformed')
        return {'alg': RS256, 'key': (int.from_bytes(n, 'big'), int.from_bytes(e, 'big'))}
    raise WebAuthnError('This passkey uses a signature type the dashboard does not accept (ES256 or RS256 only).')


def key_to_json(k):
    a, b = k['key']
    return json.dumps({'alg': k['alg'], 'a': '%x' % a, 'b': '%x' % b})


def key_from_json(s):
    d = json.loads(s)
    return {'alg': int(d['alg']), 'key': (int(d['a'], 16), int(d['b'], 16))}


def verify_signature(k, message, sig):
    try:
        return verify_es256(k['key'], message, sig) if k['alg'] == ES256 else verify_rs256(k['key'], message, sig) if k['alg'] == RS256 else False
    except WebAuthnError:
        return False


# ---------------------------------------------------------------- ceremonies
def parse_auth_data(ad):
    if len(ad) < 37:
        raise WebAuthnError('authenticator data too short')
    out = {'rp_id_hash': ad[:32], 'flags': ad[32], 'sign_count': int.from_bytes(ad[33:37], 'big')}
    if out['flags'] & FLAG_AT:
        if len(ad) < 55:
            raise WebAuthnError('attested credential data too short')
        n = int.from_bytes(ad[53:55], 'big')
        if n < 16 or n > 1023 or len(ad) < 55 + n + 1:
            raise WebAuthnError('credential id length is out of range')
        out['aaguid'] = ad[37:53]
        out['credential_id'] = ad[55:55 + n]
        key, end = cbor_decode(ad, 55 + n)
        out['public_key'] = key
        if end != len(ad) and not out['flags'] & FLAG_ED:
            raise WebAuthnError('unexpected bytes after the public key')
    return out


def check_client_data(raw, kind, challenge, origin):
    try:
        cd = json.loads(raw.decode('utf-8'))
    except Exception as e:
        raise WebAuthnError('client data is not JSON') from e
    if cd.get('type') != kind:
        raise WebAuthnError('wrong ceremony type')
    if not hmac.compare_digest(str(cd.get('challenge') or ''), b64u(challenge)):
        raise WebAuthnError('This sign-in request is stale. Start again.')
    if cd.get('origin') != origin:
        raise WebAuthnError('The passkey answered for a different website.')
    if cd.get('crossOrigin'):
        raise WebAuthnError('Passkeys from an embedded page are not accepted.')
    return cd


def _flags_ok(flags):
    if not flags & FLAG_UP:
        raise WebAuthnError('The passkey did not confirm a person was present.')
    if not flags & FLAG_UV:
        raise WebAuthnError('The passkey did not verify you (Face ID, Touch ID, PIN or fingerprint is required).')


def verify_registration(response, challenge, origin, rp_id):
    """response: {clientDataJSON, attestationObject} (base64url). Returns {'credential_id', 'public_key' (json), 'sign_count', 'alg'}."""
    cdj = unb64u(response.get('clientDataJSON'))
    check_client_data(cdj, 'webauthn.create', challenge, origin)
    att, end = cbor_decode(unb64u(response.get('attestationObject')))
    if not isinstance(att, dict) or not isinstance(att.get('authData'), bytes):
        raise WebAuthnError('attestation object is malformed')
    if att.get('fmt') not in ('none', 'packed', 'apple', 'tpm', 'android-key', 'android-safetynet', 'fido-u2f'):
        raise WebAuthnError('unknown attestation format')
    ad = parse_auth_data(att['authData'])
    if not hmac.compare_digest(ad['rp_id_hash'], hashlib.sha256(rp_id.encode()).digest()):
        raise WebAuthnError('The passkey was made for a different website.')
    _flags_ok(ad['flags'])
    if 'credential_id' not in ad:
        raise WebAuthnError('The passkey did not include its public key.')
    k = cose_key(ad['public_key'])
    return {'credential_id': b64u(ad['credential_id']), 'public_key': key_to_json(k), 'sign_count': ad['sign_count'], 'alg': k['alg']}


def verify_assertion(response, challenge, origin, rp_id, public_key_json, stored_count):
    """response: {clientDataJSON, authenticatorData, signature} (base64url). Returns the new signature counter."""
    cdj = unb64u(response.get('clientDataJSON'))
    check_client_data(cdj, 'webauthn.get', challenge, origin)
    adb = unb64u(response.get('authenticatorData'))
    ad = parse_auth_data(adb)
    if not hmac.compare_digest(ad['rp_id_hash'], hashlib.sha256(rp_id.encode()).digest()):
        raise WebAuthnError('The passkey was made for a different website.')
    _flags_ok(ad['flags'])
    if not verify_signature(key_from_json(public_key_json), adb + hashlib.sha256(cdj).digest(), unb64u(response.get('signature'))):
        raise WebAuthnError('The passkey signature did not verify.')
    if (ad['sign_count'] or stored_count) and ad['sign_count'] <= stored_count:
        raise WebAuthnError('This passkey\'s counter went backwards; it may have been copied. Revoke it on the Settings tab.')
    return ad['sign_count']
