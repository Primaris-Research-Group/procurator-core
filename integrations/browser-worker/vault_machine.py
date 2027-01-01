"""PROCURATOR vault, machine side (browser worker 1.3.0, web 0.45.0, Nov 21 2026).

This file runs on the owner's Mac or PC, never on the droplet. It holds the only key that can open a saved login, and it
decides by itself whether a sign-in may be typed. The droplet stores and relays sealed data it cannot read; the model only
ever names a site.

  * Key: one P-256 key pair per machine (vault/key.pem, readable by this user only; on a Mac the login Keychain when it works).
  * Pairing (`browser_worker.py vault-pair`, at the machine): the worker sends its public key, receives the owner's passkey
    public keys and the dashboard address, and shows a short code. The owner compares it with Settings > Vault on the phone and
    approves there with Face ID. From then on this machine accepts approvals only from those passkeys.
  * Sealed data (made in the phone's browser): ECDH P-256 with a one-time key, HKDF-SHA-256, AES-256-GCM. The data names the
    exact addresses where the password may be typed; the droplet cannot change them without breaking the seal.
  * A sign-in: PREPARE opens the saved sign-in page fresh, locks the browser session and makes a single-use nonce. FILL needs a
    passkey approval whose challenge is the hash of this exact request (entry, machine, address seen, nonce, expiry, sealed
    data). It is checked here against the pinned passkeys with webauthn.py, whatever the droplet says. Only then is the data
    opened and handed to the local driver (vault_driver.cjs) on its standard input.
  * 1.4.0, site passkeys (Uber Eats, Amazon, Walmart: sites signed in to with a passkey, no password). The machine gets its
    OWN passkey on such a site, beside the owner's (`browser_worker.py vault-passkey add`, at the machine): the site's
    "create a passkey" is answered by Chrome's built-in authenticator and the new key is kept here only (login Keychain on a
    Mac, a 0600 file elsewhere). It never leaves the machine, not even sealed. The droplet gets a RECORD (site, label, sign-in
    page, the site's RP ID and a hash of the credential ID) that stands where sealed data stands for a password, and lists it
    only after the owner approves it with a passkey, checked here too. A sign-in: PREPARE opens the page and checks the record
    the droplet sent is byte for byte the one kept here; FILL needs the same approval as a password; then the key is loaded
    into that one tab for the ceremony and removed (vault_driver.cjs). Chrome refuses it on any site but its RP ID.
  * 1.7.0, sign-in maps and the sign-in agent. PREPARE may carry a MAP (how to reach the form, which box is which) and the
    owner's PLAIN extra fields (an Institution); their hashes join the request the passkey approves, so a map or a value swapped
    after approval is refused here. Sealed logins may hold SECRET extra fields (a PIN), typed only after approval. A SURVEY
    (outline, step) reads the saved sign-in page for the sign-in agent and may press only toward the form; nothing is typed.
    A CONSULT continues one approved sign-in that met an unknown screen: at most three steps, within two minutes of the
    approval, the sealed login sent again for each, every step checked by the driver's rules.
Needs the `cryptography` package. Nothing here logs, prints or returns a secret.
"""
import base64
import glob
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(HERE, '..', 'web')):
    if os.path.isfile(os.path.join(_p, 'webauthn.py')) and _p not in sys.path:
        sys.path.insert(0, _p)
import webauthn as W  # noqa: E402

VERSION = 1
INFO = b'procurator-vault-v1'
REQUEST_S = 180            # an approval must arrive within three minutes of PREPARE
CODE_WINDOW_S = 300        # 1.5.0: once a site asks for a code, the owner has five minutes (texted and e-mailed codes can be slow)
CONSULT_S = 120            # 1.7.0: an approved sign-in may be continued for two minutes after its approval...
CONSULT_STEPS = 3          # ...for at most three steps the sign-in agent asks for
POINT_ROLES = ('user_id', 'password', 'code', 'extra', 'extra2', 'press')
# nothing was done at a mark, or the form did not take it: the sign-in stays open and the owner sees a new picture
POINT_SOFT = ('mark_is_not_a_box', 'mark_is_a_password_box', 'password_box_shows_text', 'box_in_another_frame', 'box_not_usable', 'press_target_not_a_button', 'press_target_has_no_label',
              'press_refused_label', 'press_refused_social_sign_in', 'form_changed_while_typing', 'submit_never_enabled', 'not_typed_as_expected', 'extra_value_missing', 'no_such_choice')
POINT_WAIT_S = 300         # 1.9.9: the owner looks at a picture and may move a mark: five minutes from the picture to his passkey
POINT_S = 900              # ...and the later screens of that one sign-in end fifteen minutes after it
POINT_STEPS = 6            # ...after at most six of them, the password typed at most twice
POINT_PRESSES = 10         # presses, choices and scrolls on the way to the form, before anything is typed
POINT_HOMES = 1            # ...and once the website's front page
EXTRA_NAME = re.compile(r'^[a-z0-9_]{1,30}$')
PREF_KINDS = ('text', 'call', 'email', 'okta_verify_code', 'authenticator_app', 'token_code', 'okta_verify_push')


def clean_prefs(data):
    """1.5.0: the owner's choices sealed with a login: the order codes may come in (the Okta adapter picks the first the site
    offers), "keep me signed in", "remember this device". Anything else in the sealed data is ignored here."""
    d = data if isinstance(data, dict) else {}
    order = d.get('code_by') if isinstance(d.get('code_by'), list) else []
    return {'code_by': [k for k in order if k in PREF_KINDS][:7], 'keep_signed_in': d.get('keep_signed_in') is True,
            'remember_device': d.get('remember_device') is True}
CODE_TRIES = 3
ID = re.compile(r'^[a-f0-9]{16}$')
NAME = re.compile(r'^[a-z0-9-]{1,20}$')
B64U = re.compile(r'^[A-Za-z0-9_-]+$')
KEYCHAIN = ('procurator-vault', 'machine-key')
SITE = re.compile(r'^[a-z0-9][a-z0-9-]{1,29}$')
RP = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')


CHOICE_KINDS = ('text', 'email', 'call', 'app', 'push', 'other')


def clean_choices(ways):
    """1.7.9: the ways a code-destination screen offers, as the driver read them: at most six, each an id c1..c6, a known kind and
    the site's own words (shown to the owner on the phone page, never to the assistant)."""
    out = []
    for w in (ways if isinstance(ways, list) else [])[:6]:
        if not isinstance(w, dict):
            continue
        i, k, label = str(w.get('id') or ''), str(w.get('kind') or ''), w.get('label')
        if re.fullmatch(r'c[1-6]', i) and k in CHOICE_KINDS and isinstance(label, str) and 0 < len(label.strip()) <= 120 \
                and not re.search(r'[\x00-\x1f\x7f]', label) and i not in [x['id'] for x in out]:
            out.append({'id': i, 'kind': k, 'label': label.strip()})
    return out


class VaultError(ValueError):
    """A refusal with a short reason that is safe to send to the droplet (never contains a secret)."""


def crypto():
    """The cryptography primitives, or a VaultError that says how to install them. A venv beside the worker is used if present."""
    try:
        import cryptography  # noqa: F401
    except ImportError:
        for sp in glob.glob(os.path.join(HERE, 'venv', 'lib', 'python*', 'site-packages')):
            if sp not in sys.path:
                sys.path.append(sp)
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    except ImportError:
        raise VaultError('The vault needs the Python package "cryptography" on this machine. Run the browser installer again; it installs it.')
    return ec, hashes, serialization, AESGCM, HKDF


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def unb64u(s, max_len=20000):
    if not isinstance(s, str) or len(s) > max_len or not B64U.match(s or ''):
        raise VaultError('bad encoding')
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()


def sha(text):
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def fingerprint(machine, public_key, origin, passkeys):
    """What the owner compares at pairing: this machine's key, the passkeys it will trust and the dashboard address."""
    keys = sorted('%s:%s' % (p['cred_id'], sha(p['public_key'])) for p in passkeys)
    return sha(canon({'v': 1, 'machine': machine, 'key': public_key, 'origin': origin, 'passkeys': keys}))


def show(fp):
    """The first 96 bits as six groups, e.g. 3f2a-91c0-7d4e-0b6a-55e1-c2d9."""
    return '-'.join(fp[i:i + 4] for i in range(0, 24, 4))


def fill_request(request, entry, machine, origin, nonce, expires, sealed_sha, map_sha='', extras_sha=''):
    """The exact request a passkey approves. Its SHA-256 is the WebAuthn challenge. Built the same way on the droplet.
    1.7.0: with a sign-in map, the map's hash and the plain extra fields' hash are part of it."""
    d = {'v': 1, 'purpose': 'procurator-vault-fill', 'request': request, 'entry': entry, 'machine': machine,
         'origin': origin, 'nonce': nonce, 'expires': int(expires), 'sealed': sealed_sha}
    if map_sha:
        d.update(map=map_sha, extras=extras_sha)
    return canon(d)


def clean_marks(marks):
    """1.9.9: the places the owner approved on the picture: at most one for the user ID, the password, a code, two other boxes and the press; whole pixels.
    The exact list his passkey signs, so it is rebuilt here field by field (the droplet builds it the same way, signin_point.py)."""
    if not isinstance(marks, list) or not 1 <= len(marks) <= 6:
        raise VaultError('the marks are malformed')
    out = []
    for m in marks:
        role, x, y, frame = (m.get('role'), m.get('x'), m.get('y'), m.get('frame') or '') if isinstance(m, dict) else (None,) * 4
        if role not in POINT_ROLES or type(x) is not int or type(y) is not int or not (0 <= x < 1300 and 0 <= y < 1300) \
                or not isinstance(frame, str) or (frame and origin_of(frame) != frame) or any(o['role'] == role for o in out):
            raise VaultError('the marks are malformed')
        out.append({'role': role, 'x': x, 'y': y, 'frame': frame, 'label': re.sub(r'[\x00-\x1f\x7f<>]', ' ', str(m.get('label') or ''))[:80], 'clear': role == 'password' and m.get('clear') is True})
    return out


def point_request(request, entry, machine, origin, nonce, expires, sealed_sha, picture_sha, marks):
    """1.9.9: what a passkey approves for a sign-in on a picture: this login, this machine, the address, the picture he was shown and the marks
    on it. Built the same way on the droplet (signin_point.py)."""
    return canon({'v': 1, 'purpose': 'procurator-vault-point', 'request': request, 'entry': entry, 'machine': machine, 'origin': origin, 'nonce': nonce,
                  'expires': int(expires), 'sealed': sealed_sha, 'picture': picture_sha, 'marks': sha(canon(marks))})


def clean_extras(d, limit=200):
    """1.7.0: extra field values (plain from the droplet, or sealed in the login): at most four, short names, short text."""
    if not isinstance(d, dict) or len(d) > 4:
        return {}
    return {k: v for k, v in d.items() if isinstance(k, str) and EXTRA_NAME.match(k) and isinstance(v, str) and 0 < len(v) <= limit
            and not re.search(r'[\x00-\x1f\x7f]', v)}


def check_map(m):
    """1.7.0: a map is only data, of a bounded size; vault_driver.cjs checks its shape and every item on the live page."""
    if m is None:
        return None
    if not isinstance(m, dict) or m.get('v') != 1 or len(json.dumps(m)) > 12000:
        raise VaultError('the sign-in map is malformed')
    return m


def pair_request(machine, fp):
    return canon({'v': 1, 'purpose': 'procurator-vault-pair', 'machine': machine, 'fingerprint': fp})


def passkey_add_request(machine, record_sha):
    """1.4.0: what the owner approves when a site passkey made on this machine is listed in the vault. Built the same way on the droplet."""
    return canon({'v': 1, 'purpose': 'procurator-vault-passkey', 'machine': machine, 'record': record_sha})


def passkey_record(entry, machine, site, label, rp_id, login_url, cred_id):
    """The public description of a site passkey: what the droplet stores and relays in place of sealed data. No key in it."""
    return canon({'v': 1, 'kind': 'passkey', 'entry': entry, 'machine': machine, 'site': site, 'label': label, 'rp_id': rp_id,
                  'login_url': login_url, 'cred': sha(cred_id)}).decode()


def google_record(entry, machine, site, label, login_url, account, also=()):
    """1.9.0: the public description of a "Sign in with Google" login made at this machine. It travels as a machine-held record of
    the passkey kind (the droplet stores and relays those byte for byte and holds no secret for them), marked via=google. The
    Google account's address stays on this machine; the record carries only its hash."""
    host = (urllib.parse.urlsplit(login_url).hostname or '').lower()
    return canon({'v': 1, 'kind': 'passkey', 'via': 'google', 'entry': entry, 'machine': machine, 'site': site, 'label': label, 'rp_id': host,
                  'login_url': login_url, 'cred': sha('google:' + account), **({'also': list(also)} if also else {})}).decode()


def is_passkey_record(blob):
    try:
        d = json.loads(blob) if isinstance(blob, str) and len(blob) <= 3000 else None
    except ValueError:
        return False
    return isinstance(d, dict) and d.get('kind') == 'passkey' and 'aad' not in d


def host_within(host, rp):
    return bool(host and rp) and (host == rp or host.endswith('.' + rp))


def challenge_of(request_bytes):
    return hashlib.sha256(request_bytes).digest()


def origin_of(url):
    u = urllib.parse.urlsplit(url or '')
    if u.scheme not in ('https', 'http') or not u.hostname:
        return None
    port = (':%d' % u.port) if u.port and not (u.scheme == 'https' and u.port == 443) and not (u.scheme == 'http' and u.port == 80) else ''
    return '%s://%s%s' % (u.scheme, u.hostname.lower(), port)


def test_origins():
    """Only for the test battery: http://127.0.0.1:PORT origins named in this process's own environment."""
    raw = os.environ.get('PROCURATOR_VAULT_TEST_ORIGINS', '')
    return {o for o in raw.split(',') if re.fullmatch(r'http://(127\.0\.0\.1|localhost):\d{2,5}', o)}


def check_meta(meta, never=lambda url: False):
    """The addresses a sealed login names. https only, at most three, the sign-in page among them, never a refused site."""
    origins = meta.get('origins')
    if not isinstance(origins, list) or not 1 <= len(origins) <= 3 or not all(isinstance(o, str) for o in origins):
        raise VaultError('sealed login names no valid address')
    allowed = test_origins()
    for o in origins:
        if origin_of(o) != o or not (o.startswith('https://') or o in allowed):
            raise VaultError('sealed login names an address that is not https')
        if never(o):
            raise VaultError('never-browsed site (refused on this machine)')
    login = meta.get('login_url')
    if not isinstance(login, str) or len(login) > 500 or origin_of(login) not in origins:
        raise VaultError('the sign-in page is not on the sealed address list')
    return origins, login


class Machine:
    def __init__(self, base, name=None, now=time.time):
        self.dir = os.path.join(base, 'vault')
        self.state_path, self.key_path = os.path.join(self.dir, 'state.json'), os.path.join(self.dir, 'key.pem')
        self.now = now
        self.pending = {}          # request id -> what PREPARE fixed (memory only; a restart drops open requests)
        self.locks = {}            # browser session id -> (request id, lock expiry)
        self._name = name

    # ---------------------------------------------------------------- stored state
    def state(self):
        try:
            with open(self.state_path) as f:
                s = json.load(f)
            return s if isinstance(s, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self, s):
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        tmp = self.state_path + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(s, f)
        os.replace(tmp, self.state_path)

    def paired(self):
        s = self.state()
        return bool(s.get('paired_at') and s.get('passkeys') and s.get('origin'))

    # ---------------------------------------------------------------- 1.9.5: the owner's "any address" switch, kept at this machine
    def any_address(self):
        """True when the owner switched it on AT THIS MACHINE (browser_worker.py vault-any-address on). Then a sign-in asked for on
        the page that is open (`here`) may run on an https address that is not among the login's sealed ones, once his passkey has
        signed that exact address. Off unless he did: the droplet cannot set it, and a sealed login never widens by itself."""
        return self.state().get('any_address') is True

    def set_any_address(self, on):
        s = self.state()
        if not self.paired():
            raise VaultError('this machine is not paired with the vault yet (run: browser_worker.py vault-pair)')
        if on:
            s['any_address'] = True
        else:
            s.pop('any_address', None)
        self._save_state(s)
        return self.any_address()

    def revoke(self, key_hashes):
        """1.8.2: keys of computers the owner removed from the vault (SHA-256 of the public key). Never sealed for again
        (vault_import.copy_job). Returns the state."""
        s = self.state()
        if not s:
            return s
        have = [x for x in (s.get('revoked') or []) if isinstance(x, str)]
        new = [x for x in key_hashes if isinstance(x, str) and re.fullmatch(r'[a-f0-9]{64}', x) and x not in have]
        if new:
            s['revoked'] = (have + new)[-2000:]
            self._save_state(s)
        return s

    def name(self):
        return self._name or self.state().get('machine') or ''

    # ---------------------------------------------------------------- the machine key
    def _keychain(self, *args, inp=None):
        return subprocess.run(['/usr/bin/security'] + list(args), input=inp, capture_output=True, text=True, timeout=15)

    def _store_key(self, pem):
        """Mac: the login Keychain (no file to copy or back up). Elsewhere, or if the Keychain refuses: a 0600 file."""
        if sys.platform == 'darwin' and not os.environ.get('PROCURATOR_VAULT_NO_KEYCHAIN'):
            try:
                r = self._keychain('add-generic-password', '-U', '-s', KEYCHAIN[0], '-a', KEYCHAIN[1], '-w', base64.b64encode(pem).decode())
                if r.returncode == 0 and self._load_key_bytes(keychain_only=True) == pem:
                    return 'keychain'
            except (OSError, subprocess.SubprocessError):
                pass
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(pem)
        return 'file'

    def _load_key_bytes(self, keychain_only=False):
        if sys.platform == 'darwin' and not os.environ.get('PROCURATOR_VAULT_NO_KEYCHAIN'):
            try:
                r = self._keychain('find-generic-password', '-s', KEYCHAIN[0], '-a', KEYCHAIN[1], '-w')
                if r.returncode == 0 and r.stdout.strip():
                    return base64.b64decode(r.stdout.strip())
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
        if keychain_only:
            return None
        try:
            st = os.stat(self.key_path)
            if stat.S_IMODE(st.st_mode) & 0o077:
                raise VaultError('the vault key file is readable by other users; fix its permissions (chmod 600) or pair again')
            with open(self.key_path, 'rb') as f:
                return f.read()
        except OSError:
            return None

    def _private_key(self):
        ec, hashes, serialization, AESGCM, HKDF = crypto()
        pem = self._load_key_bytes()
        if not pem:
            raise VaultError('this machine has no vault key yet; run: browser_worker.py vault-pair')
        return serialization.load_pem_private_key(pem, password=None)

    def public_key(self):
        ec, hashes, serialization, AESGCM, HKDF = crypto()
        return b64u(self._private_key().public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

    def new_key(self):
        ec, hashes, serialization, AESGCM, HKDF = crypto()
        key = ec.generate_private_key(ec.SECP256R1())
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        where = self._store_key(pem)
        return b64u(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)), where

    # ---------------------------------------------------------------- 1.4.0: site passkeys kept on this machine
    def _secret_put(self, account, value):
        """One secret item: the login Keychain on a Mac, else vault/site-passkeys/<account>.json readable by this user only."""
        data = base64.b64encode(json.dumps(value).encode()).decode()
        if sys.platform == 'darwin' and not os.environ.get('PROCURATOR_VAULT_NO_KEYCHAIN'):
            try:
                r = self._keychain('add-generic-password', '-U', '-s', KEYCHAIN[0], '-a', account, '-w', data)
                if r.returncode == 0 and self._secret_get(account, keychain_only=True) == value:
                    return 'keychain'
            except (OSError, subprocess.SubprocessError):
                pass
        d = os.path.join(self.dir, 'site-passkeys')
        os.makedirs(d, mode=0o700, exist_ok=True)
        os.chmod(d, 0o700)
        tmp = os.path.join(d, account + '.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(data)
        os.replace(tmp, os.path.join(d, account + '.json'))
        return 'file'

    def _secret_get(self, account, keychain_only=False):
        raw = None
        if sys.platform == 'darwin' and not os.environ.get('PROCURATOR_VAULT_NO_KEYCHAIN'):
            try:
                r = self._keychain('find-generic-password', '-s', KEYCHAIN[0], '-a', account, '-w')
                if r.returncode == 0 and r.stdout.strip():
                    raw = r.stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass
        if raw is None and not keychain_only:
            path = os.path.join(self.dir, 'site-passkeys', account + '.json')
            try:
                if stat.S_IMODE(os.stat(path).st_mode) & 0o077:
                    raise VaultError('a site passkey file is readable by other users; fix its permissions (chmod 600)')
                with open(path) as f:
                    raw = f.read().strip()
            except OSError:
                return None
        try:
            return json.loads(base64.b64decode(raw).decode()) if raw else None
        except ValueError:
            return None

    def _secret_del(self, account):
        if sys.platform == 'darwin' and not os.environ.get('PROCURATOR_VAULT_NO_KEYCHAIN'):
            try:
                self._keychain('delete-generic-password', '-s', KEYCHAIN[0], '-a', account)
            except (OSError, subprocess.SubprocessError):
                pass
        try:
            os.unlink(os.path.join(self.dir, 'site-passkeys', account + '.json'))
        except OSError:
            pass

    def site_passkeys(self):
        """{entry: {site, label, rp_id, login_url, user_id, record, confirmed, created}} — descriptions only, no key."""
        v = self.state().get('site_passkeys')
        return v if isinstance(v, dict) else {}

    def _save_site_passkeys(self, sp):
        s = self.state()
        s['site_passkeys'] = sp
        self._save_state(s)

    def passkey_store(self, site, label, login_url, credential, origin, user_id=''):
        """After pk_capture at the machine: check what the site made and keep it. Returns (entry, record). Not yet confirmed."""
        if not self.paired():
            raise VaultError('pair this machine first (browser_worker.py vault-pair)')
        site, label = str(site or '').strip().lower(), re.sub(r'[\x00-\x1f\x7f<>]', '', str(label or site)).strip()[:60] or site
        if not SITE.match(site):
            raise VaultError('the short name must be letters, digits and hyphens (for example: ubereats)')
        login = origin_of(login_url)
        if not login or not (login.startswith('https://') or login in test_origins()) or len(login_url) > 500:
            raise VaultError('the sign-in page must be an https:// address')
        c = credential if isinstance(credential, dict) else {}
        rp = str(c.get('rpId') or '').lower()
        host = urllib.parse.urlsplit(origin or '').hostname or ''
        if not RP.match(rp) or '.' not in rp and rp != 'localhost':
            raise VaultError('the site made a passkey for an unusual site id (%s); nothing was kept' % rp[:60])
        if not host_within(host, rp) or not (str(origin).startswith('https://') or origin in test_origins()):
            raise VaultError('the passkey was made on %s, which is not part of %s; nothing was kept' % (str(origin)[:80], rp))
        for k in ('credentialId', 'privateKey'):
            if not isinstance(c.get(k), str) or not 8 <= len(c[k]) <= 4000:
                raise VaultError('the passkey the site made could not be read; nothing was kept')
        ec, hashes, serialization, AESGCM, HKDF = crypto()
        try:
            key = serialization.load_der_private_key(base64.b64decode(c['privateKey']), password=None)
            assert isinstance(key.curve, ec.SECP256R1)
        except Exception:
            raise VaultError('the passkey the site made is not a P-256 key; nothing was kept')
        user_id = str(user_id or '').strip()
        if user_id and (len(user_id) > 200 or re.search(r'[\x00-\x1f\x7f]', user_id)):
            raise VaultError('the user ID is not valid')
        entry = secrets.token_hex(8)
        record = passkey_record(entry, self.name(), site, label, rp, login_url, c['credentialId'])
        where = self._secret_put('site-passkey-' + entry, {'credentialId': c['credentialId'], 'privateKey': c['privateKey'], 'userHandle': c.get('userHandle') or '',
                                                           'signCount': int(c.get('signCount') or 0), 'rpId': rp})
        sp = self.site_passkeys()
        sp[entry] = {'site': site, 'label': label, 'rp_id': rp, 'login_url': login_url, 'user_id': user_id, 'record': record, 'confirmed': False,
                     'created': int(self.now()), 'store': where}
        self._save_site_passkeys(sp)
        return entry, record

    def google_store(self, site, label, login_url, account, wait_s=0, also=()):
        """1.9.0: a login the owner enters with "Sign in with Google". Made at this machine and kept here; no secret. Returns
        (entry, record). Not yet confirmed: the owner approves the record on the phone, as for a site passkey."""
        if not self.paired():
            raise VaultError('pair this machine first (browser_worker.py vault-pair)')
        site, label = str(site or '').strip().lower(), re.sub(r'[\x00-\x1f\x7f<>]', '', str(label or site)).strip()[:60] or site
        if not SITE.match(site):
            raise VaultError('the short name must be letters, digits and hyphens (for example: jobsite)')
        login = origin_of(login_url)
        if not login or not (login.startswith('https://') or login in test_origins()) or len(login_url) > 500:
            raise VaultError('the sign-in page must be an https:// address')
        host = (urllib.parse.urlsplit(login_url).hostname or '').lower()
        if not RP.match(host) or host == 'google.com' or host.endswith('.google.com'):
            raise VaultError('the sign-in page must be the website\'s own page, not Google\'s')
        account = str(account or '').strip().lower()
        if not re.fullmatch(r'[^@\s\x00-\x1f\x7f<>]{1,64}@[a-z0-9.-]{3,190}', account):
            raise VaultError('give the Google account as its e-mail address (--account you@example.com)')
        wait_s = min(max(int(wait_s or 0), 0), 20)
        # other addresses of the same website the sign-in may come back to (the job site: the page is on app., the account on ai.).
        # They are part of the record the owner approves; the site's Google button is still pressed only on these addresses.
        extra = []
        for a in list(also or [])[:5]:
            o = origin_of(str(a))
            h = (urllib.parse.urlsplit(o).hostname or '').lower() if o else ''
            if not o or not (o.startswith('https://') or o in test_origins()) or not RP.match(h) or h == 'google.com' or h.endswith('.google.com'):
                raise VaultError('another address must be an https:// address of the website itself: %s' % str(a)[:80])
            if o != login and o not in extra:
                extra.append(o)
        if len(extra) > 4:
            raise VaultError('at most four other addresses')
        entry = secrets.token_hex(8)
        record = google_record(entry, self.name(), site, label, login_url, account, extra)
        sp = self.site_passkeys()
        sp[entry] = {'site': site, 'label': label, 'rp_id': host, 'login_url': login_url, 'via': 'google', 'account': account, 'wait_s': wait_s, 'also': extra,
                     'record': record, 'confirmed': False, 'created': int(self.now()), 'store': 'none'}
        self._save_site_passkeys(sp)
        return entry, record

    def passkey_confirm(self, entry, approval):
        """The owner's passkey approval of the record, as the droplet relays it. Checked here against the pinned passkeys."""
        rec = self.site_passkeys().get(entry)
        if not rec:
            raise VaultError('no such site passkey on this machine')
        if not isinstance(approval, dict) or approval.get('record') != sha(rec['record']):
            raise VaultError('the dashboard approved a different passkey; nothing was listed')
        s = self.state()
        self._verify(approval.get('assertion'), challenge_of(passkey_add_request(self.name(), sha(rec['record']))), s['passkeys'], s['origin'])
        sp = self.site_passkeys()
        for other, r in list(sp.items()):            # a site name has one passkey login: the new one replaces an older one
            if other != entry and r.get('site') == rec['site']:
                self.passkey_forget(other)
        sp = self.site_passkeys()
        sp[entry]['confirmed'] = True
        self._save_site_passkeys(sp)
        return rec

    def passkey_forget(self, entry):
        sp = self.site_passkeys()
        rec = sp.pop(entry, None)
        self._secret_del('site-passkey-' + entry)
        self._save_site_passkeys(sp)
        return rec

    # ---------------------------------------------------------------- pairing
    def pair_offer(self, machine, owner):
        """owner: what the droplet says ({origin, passkeys:[{cred_id, public_key}]}). Returns (public key, fingerprint)."""
        origin = owner.get('origin') if isinstance(owner, dict) else None
        keys = owner.get('passkeys') if isinstance(owner, dict) else None
        if not isinstance(origin, str) or not re.fullmatch(r'https?://[A-Za-z0-9.-]{1,200}(:\d{2,5})?', origin):
            raise VaultError('the droplet sent no dashboard address')
        if not isinstance(keys, list) or not 1 <= len(keys) <= 5:
            raise VaultError('no passkey is enrolled on the dashboard yet; enroll one first (Settings > Sign-in and passkeys)')
        clean = []
        for p in keys:
            try:
                W.key_from_json(p['public_key'])
                clean.append({'cred_id': str(p['cred_id'])[:400], 'public_key': str(p['public_key'])[:4000]})
            except Exception:
                raise VaultError('the droplet sent a passkey this machine cannot read')
        # Pairing again (after adding a passkey) keeps the key, so saved logins stay readable; a first pairing makes one.
        if self._load_key_bytes():
            pub, where = self.public_key(), self.state().get('key_store') or 'file'
        else:
            pub, where = self.new_key()
        fp = fingerprint(machine, pub, origin, clean)
        self._offer = {'machine': machine, 'origin': origin, 'passkeys': clean, 'fingerprint': fp, 'key_store': where}
        return pub, fp

    def pair_finish(self, approval):
        """approval: the owner's passkey assertion over this pairing, as the droplet relays it. Pins the passkeys."""
        o = getattr(self, '_offer', None)
        if not o:
            raise VaultError('start pairing again')
        if not isinstance(approval, dict) or approval.get('fingerprint') != o['fingerprint']:
            raise VaultError('the dashboard approved a different code; nothing was saved')
        self._verify(approval.get('assertion'), challenge_of(pair_request(o['machine'], o['fingerprint'])), o['passkeys'], o['origin'])
        kept = [x for x in (self.state().get('revoked') or []) if isinstance(x, str)]     # 1.8.2: removed computers stay removed
        self._save_state({'v': VERSION, 'machine': o['machine'], 'origin': o['origin'], 'passkeys': o['passkeys'], 'fingerprint': o['fingerprint'],
                          'key_store': o['key_store'], 'paired_at': int(self.now()), **({'revoked': kept} if kept else {})})
        self._name = o['machine']
        return o['fingerprint']

    @staticmethod
    def _verify(assertion, challenge, passkeys, origin):
        if not isinstance(assertion, dict) or not isinstance(assertion.get('response'), dict):
            raise VaultError('no passkey approval came with this request')
        pk = next((p for p in passkeys if p['cred_id'] == assertion.get('credential_id')), None)
        if not pk:
            raise VaultError('approved by a passkey this machine was not paired with')
        rp_id = urllib.parse.urlsplit(origin).hostname or ''
        try:
            W.verify_assertion(assertion['response'], challenge, origin, rp_id, pk['public_key'], 0)
        except W.WebAuthnError as e:
            raise VaultError('the passkey approval did not verify on this machine: %s' % str(e)[:120])
        return pk['cred_id']

    # ---------------------------------------------------------------- sealed data
    def open_sealed(self, blob, entry, kinds, request=None):
        """Decrypt one sealed blob (the text the phone made). Checks it was sealed for this machine, entry and purpose."""
        ec, hashes, serialization, AESGCM, HKDF = crypto()
        if not isinstance(blob, str) or len(blob) > 8000:
            raise VaultError('sealed data is missing or too large')
        try:
            d = json.loads(blob)
            aad = d['aad']
            eph, iv, ct = unb64u(d['eph']), unb64u(d['iv']), unb64u(d['ct'])
        except (ValueError, KeyError, TypeError):
            raise VaultError('sealed data is malformed')
        if d.get('v') != 1 or not isinstance(aad, dict) or aad.get('v') != 1 or len(eph) != 65 or len(iv) != 12:
            raise VaultError('sealed data is malformed')
        if aad.get('machine') != self.name() or aad.get('entry') != entry or aad.get('kind') not in kinds:
            raise VaultError('sealed data was made for another machine, login or purpose')
        if aad.get('kind') in ('once', 'code', 'extras') and aad.get('request') != request:
            raise VaultError('sealed data was made for another request')
        key = self._private_key()
        try:
            peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), eph)
            shared = key.exchange(ec.ECDH(), peer)
            mine = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
            k = HKDF(algorithm=hashes.SHA256(), length=32, salt=eph + mine, info=INFO).derive(shared)
            plain = AESGCM(k).decrypt(iv, ct, canon(aad))
            out = json.loads(plain.decode('utf-8'))
        except Exception:
            raise VaultError('sealed data could not be opened on this machine (changed in transit, or sealed for an older key)')
        if not isinstance(out, dict):
            raise VaultError('sealed data is malformed')
        return out, aad['kind']

    # ---------------------------------------------------------------- session lock
    def locked(self, sid):
        lock = self.locks.get(sid)
        if lock and lock[1] > self.now():
            return lock[0]
        if lock:
            self.release(sid)
        return None

    def release(self, sid):
        lock = self.locks.pop(sid, None)
        if lock:
            self.pending.pop(lock[0], None)

    # ---------------------------------------------------------------- the two steps
    def prepare(self, job, driver, never=lambda url: False):
        """job: {request, entry, session_id, sealed}. driver(op, payload) runs vault_driver.cjs. Returns what the droplet may know."""
        rid, entry, sid = job.get('request'), job.get('entry'), job.get('session_id')
        if not (isinstance(rid, str) and ID.match(rid) and isinstance(entry, str) and ID.match(entry)):
            raise VaultError('bad request')
        s = self.state()
        if not self.paired():
            raise VaultError('this machine is not paired with the vault yet (run: browser_worker.py vault-pair)')
        other = self.locked(sid)
        if other and other != rid:
            raise VaultError('another sign-in is in progress in this browser')
        if len(self.pending) >= 4:
            raise VaultError('too many sign-ins are open on this machine')
        if is_passkey_record(job.get('sealed')):
            return self._prepare_passkey(job, driver, never, rid, entry, sid, s)
        meta, kind = self.open_sealed(job.get('sealed'), entry, ('login', 'meta'))
        meta.pop('password', None)
        meta.pop('username', None)
        origins, login = check_meta(meta, never)
        m, extras = check_map(job.get('map')), clean_extras(job.get('extras'), 120)
        # 1.9.5: `here` = the sign-in runs on the page that is open in this browser, as it is (no fresh load of the saved address,
        # whose one-visit token may be old). Never with a map. The page must be on one of the sealed addresses, unless the owner
        # switched "any address" on AT THIS MACHINE (any_address below): then one other https address is taken, named to the
        # droplet as off_list, and it is that address the owner's passkey signs (fill_request) before anything is typed.
        here = job.get('here') is True
        if here:
            m, extras = None, {}
        hint = job.get('hint') if here and isinstance(job.get('hint'), str) and len(job.get('hint')) <= 120 else ''
        self.locks[sid] = (rid, self.now() + REQUEST_S)
        try:
            out = driver('prepare', {'login_url': login, 'origins': list(origins), **({'map': m, 'extras': extras} if m else {}),
                                     **({'here': True, 'any_address': self.any_address(), 'hint': hint} if here else {})})
        except Exception:
            self.release(sid)
            raise
        if not out.get('ok'):
            self.release(sid)
            reason = str(out.get('reason') or 'no reason')[:80]
            if reason in ('map_mismatch', 'extra_value_missing', 'extra_value_not_found', 'extra_value_ambiguous'):
                # 1.7.0: the droplet re-reads the page or asks the owner; it gets the kind, the field and up to 8 list choices.
                detail = re.sub(r'[^A-Za-z0-9 _().:-]', '', str(out.get('detail') or out.get('name') or ''))[:80]
                sample = [str(x)[:60] for x in (out.get('sample') or [])[:8] if isinstance(x, str)]
                raise VaultError('sign-in page refused: %s %s%s' % (reason, detail, (' | ' + ' | '.join(sample)) if sample else ''))
            # 1.6.1: where the sign-in form (or the site) actually is, so the owner can add that address to the login.
            where = str(out.get('origin') or '')
            if reason in ('sign_in_on_other_address', 'sign_in_moved_to_other_site', 'open_page_on_other_address') and re.match(r'^https?://[a-z0-9.:-]{1,100}$', where, re.I):
                reason += ' ' + where
            raise VaultError('sign-in page refused: %s' % reason)
        off = False
        if out.get('origin') not in origins:
            # 1.9.5: only the open page's own address, only in `here`, only with this machine's switch on, https, never a refused site.
            o = out.get('origin')
            if not (here and out.get('off_list') is True and self.any_address() and isinstance(o, str) and len(o) <= 120 and origin_of(o) == o
                    and (o.startswith('https://') or o in test_origins()) and not never(o)):
                self.release(sid)
                raise VaultError('sign-in page refused: wrong_address')
            origins, off = origins + [o], True
        nonce, expires = b64u(secrets.token_bytes(32)), int(self.now()) + REQUEST_S
        self.pending[rid] = {'entry': entry, 'session_id': sid, 'origin': out['origin'], 'origins': origins, 'nonce': nonce, 'expires': expires,
                             'kind': kind, 'sealed_sha': sha(job['sealed']) if kind == 'login' else None, 'code_tries': 0, 'filled': False,
                             'map': m, 'extras': extras, 'map_sha': sha(canon(m)) if m else '', 'extras_sha': sha(canon(extras)) if m else ''}
        draft = out.get('draft') if isinstance(out.get('draft'), dict) and len(json.dumps(out.get('draft'))) <= 8000 else None
        return {'ok': True, 'origin': out['origin'], 'nonce': nonce, 'expires': expires, 'step': out.get('step'), 'mode': 'stored' if kind == 'login' else 'ask',
                'machine': s['machine'], **({'draft': draft} if draft and not here else {}), **({'map_ok': True, 'picked': clean_extras(out.get('picked'), 80)} if m else {}),
                **({'here': True} if here else {}), **({'off_list': True} if off else {})}

    def _prepare_passkey(self, job, driver, never, rid, entry, sid, s):
        """1.4.0: a site passkey sign-in. The record must be the one kept here, confirmed by the owner."""
        rec = self.site_passkeys().get(entry)
        if not rec or not rec.get('confirmed'):
            raise VaultError('this passkey login is not on this machine (add it here: browser_worker.py vault-passkey add)')
        if job['sealed'] != rec['record']:
            raise VaultError('the droplet sent a passkey record this machine did not make; nothing was done')
        if never(rec['login_url']):
            raise VaultError('never-browsed site (refused on this machine)')
        google = rec.get('via') == 'google'                 # 1.9.0: no key; the site's own Google button, after the approval
        if not google and not self._secret_get('site-passkey-' + entry):
            raise VaultError('the passkey for this login is missing from this machine; add it again (vault-passkey add)')
        origins = [origin_of(rec['login_url'])] + ([o for o in (rec.get('also') or []) if isinstance(o, str)] if google else [])
        self.locks[sid] = (rid, self.now() + REQUEST_S)
        try:
            out = driver('prepare', {'login_url': rec['login_url'], 'origins': origins, **({'google': True} if google else {'rp': rec['rp_id']})})
        except Exception:
            self.release(sid)
            raise
        host = urllib.parse.urlsplit(str(out.get('origin') or '')).hostname or ''
        if not out.get('ok'):
            self.release(sid)
            reason, where = str(out.get('reason') or 'no reason')[:80], str(out.get('origin') or '')
            if google and reason == 'wrong_address' and re.match(r'^https?://[a-z0-9.:-]{1,100}$', where, re.I):
                reason = 'google_page_on_other_address ' + where      # 1.9.4: the owner is told which address to add
            raise VaultError('sign-in page refused: %s' % reason)
        if out.get('origin') not in origins and (google or not host_within(host, rec['rp_id'])):
            self.release(sid)
            raise VaultError('sign-in page refused: wrong_address')
        nonce, expires = b64u(secrets.token_bytes(32)), int(self.now()) + REQUEST_S
        self.pending[rid] = {'entry': entry, 'session_id': sid, 'origin': out['origin'], 'origins': origins, 'rp': rec['rp_id'], 'nonce': nonce,
                             'expires': expires, 'kind': 'passkey', 'sealed_sha': sha(job['sealed']), 'code_tries': 0, 'filled': False}
        return {'ok': True, 'origin': out['origin'], 'nonce': nonce, 'expires': expires, 'step': 'passkey', 'mode': 'passkey', 'machine': s['machine']}

    def _fill_google(self, rec, p, sid, driver, cred):
        """1.9.0: the approval was checked by fill(). The driver presses the site's Google button and the saved account's tile on
        Google's own address; it types nothing and is given no secret. Every outcome releases the browser."""
        if not rec.get('confirmed') or not rec.get('account'):
            self.release(sid)
            raise VaultError('this Google login is no longer on this machine')
        try:
            out = driver('google', {'origins': p['origins'], 'account': rec['account'], 'verify_wait_s': int(rec.get('wait_s') or 0)})
        except Exception:
            out = {'status': 'failed', 'reason': 'driver_error'}
        status = out.get('status') if out.get('status') in ('signed_in', 'failed', 'refused') else 'failed'
        self.release(sid)
        reason, where = str(out.get('reason') or '')[:60], str(out.get('origin') or '')
        if status == 'failed' and reason == 'wrong_address' and re.match(r'^https?://[a-z0-9.:-]{1,100}$', where, re.I):
            reason = 'google_came_back_elsewhere ' + where            # 1.9.4: named, so the owner can add it (--also)
        return {'ok': True, 'status': status, 'reason': reason, 'passkey': cred, 'close_browser': out.get('reason') == 'driver_error'}

    def _fill_passkey(self, p, sid, driver, cred):
        rec = self.site_passkeys().get(p['entry'])
        if rec and rec.get('via') == 'google':
            return self._fill_google(rec, p, sid, driver, cred)
        key = self._secret_get('site-passkey-' + p['entry']) if rec else None
        if not rec or not key or not rec.get('confirmed'):
            self.release(sid)
            raise VaultError('the passkey for this login is no longer on this machine')
        out = {}
        try:
            out = driver('passkey', {'origins': p['origins'], 'rp': rec['rp_id'], 'user_id': rec.get('user_id') or ''},
                         secret={'credentialId': key['credentialId'], 'privateKey': key['privateKey'], 'userHandle': key.get('userHandle') or '',
                                 'signCount': int(key.get('signCount') or 0)})
        except Exception:
            out = {'status': 'failed', 'reason': 'driver_error'}
        n = out.get('sign_count')
        if isinstance(n, int) and n > int(key.get('signCount') or 0):
            key['signCount'] = n                          # sites may refuse a counter that goes backwards
            try:
                self._secret_put('site-passkey-' + p['entry'], key)
            except Exception:
                pass
        key = None
        status = out.get('status') if out.get('status') in ('signed_in', 'needs_code', 'failed', 'refused') else 'failed'
        if status == 'needs_code':
            self.locks[sid] = (p['request'], self.now() + CODE_WINDOW_S)
        else:
            self.release(sid)
        return {'ok': True, 'status': status, 'reason': str(out.get('reason') or '')[:60], 'passkey': cred, 'close_browser': out.get('reason') == 'driver_error'}

    def fill(self, job, driver):
        """job: {request, assertion, sealed}. Verifies the approval here, opens the data, has the driver type it."""
        rid = job.get('request')
        p = self.pending.get(rid)
        if not p or p['filled']:
            raise VaultError('no open sign-in with that id on this machine (it expired, or was already used)')
        sid = p['session_id']
        if p['expires'] < self.now():
            self.release(sid)
            raise VaultError('the approval came too late; ask for the sign-in again')
        s = self.state()
        sealed = job.get('sealed')
        if not isinstance(sealed, str):
            raise VaultError('sealed data is missing')
        sealed_sha = sha(sealed)
        if p['kind'] in ('login', 'passkey') and sealed_sha != p['sealed_sha']:
            self.release(sid)
            raise VaultError('the saved login changed after the sign-in page was prepared')
        request = fill_request(rid, p['entry'], s['machine'], p['origin'], p['nonce'], p['expires'], sealed_sha, p.get('map_sha', ''), p.get('extras_sha', ''))
        if p['kind'] == 'passkey':
            try:
                cred = self._verify(job.get('assertion'), challenge_of(request), s['passkeys'], s['origin'])
            except VaultError:
                self.release(sid)
                raise
            p['filled'], p['request'] = True, rid
            return self._fill_passkey(p, sid, driver, cred)
        try:
            cred = self._verify(job.get('assertion'), challenge_of(request), s['passkeys'], s['origin'])
            data, kind = self.open_sealed(sealed, p['entry'], ('login',) if p['kind'] == 'login' else ('once',), rid)
        except VaultError:
            self.release(sid)
            raise
        p['filled'] = True                      # single use, whatever happens next
        username, password = data.get('username'), data.get('password')
        ok_text = lambda v, n: isinstance(v, str) and 0 < len(v) <= n and not re.search(r'[\x00-\x1f\x7f]', v)
        if not ok_text(password, 256) or not (username == '' or username is None or ok_text(username, 256)):
            self.release(sid)
            raise VaultError('the saved login is empty or malformed')
        username = (username or '').strip()     # 0.45.2: a stray space from autofill is never part of a user ID
        no_user = data.get('no_user') is True    # the owner marked this site as asking for a password only
        p['prefs'] = prefs = clean_prefs(data)   # 1.5.0: kept for the code step of this same sign-in
        p['consult_until'], p['continues'] = self.now() + CONSULT_S, 0
        secret_extras = clean_extras(data.get('extras'))
        consult = bool(p.get('map')) and p['kind'] == 'login'        # 1.7.0: an unknown screen is read by the sign-in agent
        out = {}
        try:
            out = driver('fill', {'origins': p['origins'], 'no_user': no_user, 'prefs': prefs,
                                  **({'map': p['map'], 'extras': p.get('extras') or {}, 'consult': consult} if p.get('map') else {})},
                         secret={'username': username, 'password': password, **({'extras': secret_extras} if secret_extras else {})})
        except Exception as e:
            out = {'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': False}
        finally:
            username = password = data = secret_extras = None
        return self._after_step(p, rid, sid, out, cred, driver)

    def _after_step(self, p, rid, sid, out, cred, driver):
        status = out.get('status') if out.get('status') in ('signed_in', 'needs_code', 'needs_choice', 'failed', 'refused', 'unknown_screen') else 'failed'
        if status in ('failed', 'refused') and out.get('typed') and not out.get('cleared'):
            # Something was typed and could not be confirmed cleared: leave nothing readable before the lock lifts.
            try:
                blank = driver('blank', {})
            except Exception:
                blank = {}
            if not blank.get('ok'):
                out['close_browser'] = True
        extra = {}
        if status == 'needs_choice':
            # 1.7.9: the site asks where to send its code. The ways the page offers are kept HERE, so the owner's choice can only be
            # one of them; the browser stays locked to this sign-in while the owner chooses.
            ways = clean_choices(out.get('choices'))
            if not ways or p.get('choice_rounds', 0) >= 3:   # 1.7.12: at most three such screens in one sign-in (method, then number)
                status, out = 'failed', {**out, 'reason': 'choice_unreadable' if not ways else 'too_many_choice_screens'}
                self.release(sid)
            else:
                p['choices'], p['chose'] = ways, False
                p['choice_rounds'] = p.get('choice_rounds', 0) + 1
                self.locks[sid] = (rid, self.now() + CODE_WINDOW_S)
                extra = {'choices': ways, 'question': str(out.get('question') or '')[:120]}
        elif status == 'needs_code':
            self.locks[sid] = (rid, self.now() + CODE_WINDOW_S)
        elif status == 'unknown_screen' and p.get('continues', 0) < CONSULT_STEPS and p.get('consult_until', 0) > self.now():
            self.locks[sid] = (rid, self.now() + CODE_WINDOW_S)     # the agent may still find a code page: the code step needs the lock
            o = out.get('outline') if isinstance(out.get('outline'), dict) and len(json.dumps(out.get('outline'))) <= 60000 else None
            shot = out.get('shot') if isinstance(out.get('shot'), str) and len(out.get('shot')) <= 900000 else ''
            extra = {'outline': o, **({'shot': shot} if shot else {})}
        else:
            if status == 'unknown_screen':
                status, out = 'failed', {**out, 'reason': 'consult_limit_reached'}
            self.release(sid)
        # 1.7.26: `typed` goes back too. The server's 0.53.4 rule waited for it and it was never sent, so a "signed in" answer on a
        # page that still asked to verify opened no second step (Dec 2, pet insurance on the Mac). Since 0.56.1 the server no longer
        # depends on it (it looks at the page itself); it is sent so the record says what was done.
        return {'ok': True, 'status': status, 'reason': str(out.get('reason') or '')[:60], 'passkey': cred, 'close_browser': bool(out.get('close_browser')),
                'typed': bool(out.get('typed')), **extra}

    def choose(self, job, driver):
        """1.7.9: the owner's choice of where the site sends its one-time code (a text, an e-mail, a call), made on the phone page.
        Only one of the ways this machine read from the page, once per screen; the driver presses it once and reports what follows."""
        rid = job.get('request')
        p = self.pending.get(rid)
        if not p or not p['filled'] or self.locked(p['session_id']) != rid or not p.get('choices'):
            raise VaultError('no sign-in is waiting for a choice')
        if p.get('chose'):
            raise VaultError('a choice was already made for this screen')
        want = job.get('choice') if isinstance(job.get('choice'), str) else ''
        way = next((w for w in p['choices'] if w['id'] == want), None)
        if not way:
            raise VaultError('that is not one of the ways the site offered')
        p['chose'] = True
        sid = p['session_id']
        try:
            out = driver('choose', {'origins': p['origins'], 'prefs': p.get('prefs') or {}, 'choice': {'kind': way['kind'], 'label': way['label']},
                                    **({'rp': p['rp']} if p.get('rp') else {})})
        except Exception:
            out = {'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': True}
        return self._after_step(p, rid, sid, out, None, driver)

    def continue_signin(self, job, driver):
        """1.7.0: one more step of an approved sign-in that met an unknown screen (the consult). The sealed login comes again with
        each step and must be the one approved; at most three steps, within two minutes of the approval. The step itself (boxes to
        fill, one press) is untrusted: the driver checks every item against its rules."""
        rid = job.get('request')
        p = self.pending.get(rid)
        if not p or not p['filled'] or self.locked(p['session_id']) != rid or p['kind'] != 'login' or not p.get('map'):
            raise VaultError('no approved sign-in is waiting for another step')
        sid = p['session_id']
        if p.get('consult_until', 0) < self.now() or p.get('continues', 0) >= CONSULT_STEPS:
            self.release(sid)
            raise VaultError('this sign-in may not be continued any more')
        sealed, step = job.get('sealed'), job.get('step')
        if not isinstance(sealed, str) or sha(sealed) != p['sealed_sha']:
            self.release(sid)
            raise VaultError('the saved login changed after it was approved')
        if not isinstance(step, dict) or len(json.dumps(step)) > 4000:
            raise VaultError('the step is malformed')
        p['continues'] = p.get('continues', 0) + 1
        data, kind = self.open_sealed(sealed, p['entry'], ('login',))
        username, password = (data.get('username') or '').strip(), data.get('password')
        secret_extras = clean_extras(data.get('extras'))
        out = {}
        try:
            out = driver('continue', {'origins': p['origins'], 'prefs': p.get('prefs') or {}, 'map': p['map'], 'extras': p.get('extras') or {}, 'consult': True,
                                      'step': step}, secret={'username': username, 'password': password, **({'extras': secret_extras} if secret_extras else {})})
        except Exception:
            out = {'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': False}
        finally:
            username = password = data = secret_extras = None
        return self._after_step(p, rid, sid, out, None, driver)

    def survey(self, job, driver, never=lambda url: False):
        """1.7.0: read the saved sign-in page for the sign-in agent (op outline), or press once toward the form (op step). The page
        comes from the sealed login itself. Nothing is typed; a browser locked by a sign-in is left alone."""
        entry, sid = job.get('entry'), job.get('session_id')
        if not (isinstance(entry, str) and ID.match(entry)):
            raise VaultError('bad request')
        if not self.paired():
            raise VaultError('this machine is not paired with the vault yet (run: browser_worker.py vault-pair)')
        if self.locked(sid):
            raise VaultError('a sign-in is in progress in this browser')
        meta, kind = self.open_sealed(job.get('sealed'), entry, ('login', 'meta'))
        meta.pop('password', None)
        meta.pop('username', None)
        meta.pop('extras', None)
        origins, login = check_meta(meta, never)
        if job.get('action') == 'survey_step':
            loc = job.get('loc')
            if not isinstance(loc, dict) or len(json.dumps(loc)) > 600:
                raise VaultError('the step is malformed')
            out = driver('step', {'login_url': login, 'origins': origins, 'kind': str(job.get('kind') or ''), 'loc': loc, 'shot': bool(job.get('shot'))})
        else:
            out = driver('outline', {'login_url': login, 'origins': origins, 'fresh': bool(job.get('fresh', True)), 'shot': bool(job.get('shot'))})
        if not out.get('ok'):
            return {'ok': False, 'error': 'survey refused: %s' % str(out.get('reason') or 'no reason')[:80], 'origin': str(out.get('origin') or '')[:100]}
        o = out.get('outline') if isinstance(out.get('outline'), dict) and len(json.dumps(out.get('outline'))) <= 60000 else None
        shot = out.get('shot') if isinstance(out.get('shot'), str) and len(out.get('shot')) <= 900000 else ''
        return {'ok': True, 'origin': str(out.get('origin') or '')[:100], 'outline': o, **({'shot': shot} if shot else {}), 'origins': origins}

    # ---------------------------------------------------------------- 1.9.9: sign in at the marks the owner approved on a picture
    def _picture(self, p, out):
        """What the droplet gets of a picture: the picture and its size. Its signature stays here: every later step is compared with it."""
        shot, sig = out.get('shot'), out.get('sig')
        if not isinstance(shot, str) or not 100 < len(shot) <= 1_500_000 or not isinstance(sig, dict):
            return None
        p.update(sig=sig, pic_sha=str(out.get('sha') or ''), size=(int(out.get('w') or 0), int(out.get('h') or 0)))
        return {'shot': shot, 'sha': p['pic_sha'], 'w': p['size'][0], 'h': p['size'][1]}

    def point_open(self, job, driver, never=lambda url: False):
        """Open the saved sign-in page (or take the open one, job.here) and give its picture. Nothing is typed. The browser is held for this
        sign-in from here on."""
        rid, entry, sid = job.get('request'), job.get('entry'), job.get('session_id')
        if not (isinstance(rid, str) and ID.match(rid) and isinstance(entry, str) and ID.match(entry)):
            raise VaultError('bad request')
        if not self.paired():
            raise VaultError('this machine is not paired with the vault yet (run: browser_worker.py vault-pair)')
        other = self.locked(sid)
        if other and other != rid:
            raise VaultError('another sign-in is in progress in this browser')
        if len(self.pending) >= 4:
            raise VaultError('too many sign-ins are open on this machine')
        meta, kind = self.open_sealed(job.get('sealed'), entry, ('login', 'meta'))
        for k in ('password', 'username', 'extras'):
            meta.pop(k, None)
        origins, login = check_meta(meta, never)
        here = job.get('here') is True
        hint = job.get('hint') if here and isinstance(job.get('hint'), str) and len(job.get('hint')) <= 120 else ''
        self.locks[sid] = (rid, self.now() + POINT_WAIT_S)
        try:
            out = driver('prepare', {'point': True, 'login_url': login, 'origins': list(origins), 'any_address': self.any_address(), **({'here': True, 'hint': hint} if here else {})})
        except Exception:
            self.release(sid)
            raise
        p = {'entry': entry, 'session_id': sid, 'origins': list(origins), 'kind': kind, 'sealed_sha': sha(job['sealed']) if kind == 'login' else None, 'filled': False,
             'point': True, 'sig': None, 'login': login, 'here': here, 'homes': 0, 'presses': 0, 'steps': 0, 'passwords': 0, 'code_tries': 0, 'nonce': b64u(secrets.token_bytes(32))}
        self.pending[rid] = p
        return self._point_page(p, rid, out, never)

    def _point_page(self, p, rid, out, never):
        """A page before anything is typed: its address is checked here once more, and the approval starts from this picture."""
        sid = p['session_id']
        if not out.get('ok'):
            reason, where = str(out.get('reason') or 'no reason')[:80], str(out.get('origin') or '')
            if reason in ('place_changed',) or reason.startswith('press_'):
                said = {k: [re.sub(r'[\x00-\x1f\x7f<>"]', ' ', str(c))[:60] for c in out[k]][:20] for k in ('choices',) if isinstance(out.get(k), list)}
                return {'ok': True, 'refused': reason, **said, **({'slow': True} if out.get('slow') is True else {})}          # a press that was not made: the page is as it was, the agent looks again
            self.release(sid)
            if reason in ('sign_in_on_other_address', 'sign_in_moved_to_other_site', 'open_page_on_other_address') and re.match(r'^https?://[a-z0-9.:-]{1,100}$', where, re.I):
                reason += ' ' + where
            raise VaultError('sign-in page refused: %s' % reason)
        o = out.get('origin')
        if o not in p['origins'] and not (out.get('off_list') is True and (out.get('same_site') is True or self.any_address()) and isinstance(o, str) and len(o) <= 120 and origin_of(o) == o
                                          and (o.startswith('https://') or o in test_origins()) and not never(o)):
            self.release(sid)
            raise VaultError('sign-in page refused: wrong_address')
        pic = self._picture(p, out)
        if not pic:
            self.release(sid)
            raise VaultError('sign-in page refused: no_picture')
        p.update(origin=o, expires=int(self.now()) + POINT_WAIT_S)
        self.locks[sid] = (rid, self.now() + POINT_WAIT_S)
        return {'ok': True, 'origin': o, 'nonce': p['nonce'], 'expires': p['expires'], 'machine': self.state()['machine'], **pic, **({'off_list': True} if o not in p['origins'] else {}), **({'wall': True} if out.get('wall') is True else {}),
                **({'same_site': True} if out.get('same_site') is True and o not in p['origins'] else {})}

    def _point_open_job(self, job, filled):
        p = self.pending.get(job.get('request'))
        if not p or not p.get('point') or p['filled'] is not filled or self.locked(p['session_id']) != job.get('request'):
            raise VaultError('no open sign-in with that id on this machine (it expired, or was already used)')
        return p

    def point_press(self, job, driver, never=lambda url: False):
        """One step toward the form, before the owner approves: a press, a choice in a list, a scroll, or once the website's front page. Nothing
        is typed."""
        p = self._point_open_job(job, False)
        if p['presses'] >= POINT_PRESSES:
            self.release(p['session_id'])
            raise VaultError('sign-in page refused: too_many_presses')
        p['presses'] += 1
        m, scroll, choose = job.get('mark'), job.get('scroll'), job.get('choose')
        if job.get('home') is True:
            if p['here'] or p['homes'] >= POINT_HOMES:              # here: he asked for the page that is open
                return {'ok': True, 'refused': 'press_home_not_again'}
            p['homes'] += 1
            return self._point_page(p, job['request'], driver('pt_press', {'origins': p['origins'], 'any_address': self.any_address(), 'sig': p['sig'], 'home': True, 'login_url': p['login']}), never)
        if choose is not None and not (isinstance(choose, str) and 0 < len(choose) <= 80):
            raise VaultError('the step is malformed')
        if scroll not in ('up', 'down') and not (isinstance(m, dict) and all(type(m.get(k)) is int and 0 <= m[k] < 1300 for k in ('x', 'y'))):
            raise VaultError('the step is malformed')
        out = driver('pt_press', {'origins': p['origins'], 'any_address': self.any_address(), 'sig': p['sig'],
                                  **({'scroll': scroll} if scroll in ('up', 'down') else {'mark': {'x': m['x'], 'y': m['y']}, 'label': str(job.get('label') or '')[:80], **({'choose': choose} if choose else {})})})
        return self._point_page(p, job['request'], out, never)

    def point_marks(self, job, driver):
        """What Chrome says is at each mark (a box that hides what is typed, a button and its words, a frame of another website), for the
        owner's page. Nothing is pressed or typed."""
        p = self.pending.get(job.get('request'))
        if not p or not p.get('point') or self.locked(p['session_id']) != job.get('request'):
            raise VaultError('no open sign-in with that id on this machine (it expired, or was already used)')
        out = driver('pt_marks', {'origins': p['origins'], 'any_address': self.any_address(), 'sig': p['sig'], 'marks': clean_marks(job.get('marks'))})
        return {'ok': True, 'marks': out['marks'][:6]} if out.get('ok') and isinstance(out.get('marks'), list) else {'ok': True, 'refused': str(out.get('reason') or 'driver_error')[:60]}

    def point_again(self, job, driver, never=lambda url: False):
        """The page once more, nothing done: before the approval (the form moved: he approves a new picture), or after a step (a slow site)."""
        p = self.pending.get(job.get('request'))
        if not p or not p.get('point') or self.locked(p['session_id']) != job.get('request'):
            raise VaultError('no open sign-in with that id on this machine (it expired, or was already used)')
        if not p['filled']:
            return self._point_page(p, job['request'], driver('pt_press', {'origins': p['origins'], 'any_address': self.any_address(), 'sig': p['sig'], 'scroll': 'none'}), never)
        user = ''
        if isinstance(job.get('sealed'), str) and sha(job['sealed']) == p.get('once_sha'):       # his user ID is covered on the picture; the password is not read here
            data, _ = self.open_sealed(job['sealed'], p['entry'], ('login',) if p['kind'] == 'login' else ('once',), job['request'])
            user = str(data.get('username') or '').strip()
            data = None
        out = driver('pt_again', {'origins': p['origins'], 'any_address': self.any_address(), 'typed_at': p.get('typed_at'), **({'scroll': job['scroll']} if job.get('scroll') in ('up', 'down') else {})}, secret={'username': user})
        if not out.get('ok'):
            self.release(p['session_id'])
            return {'ok': True, 'status': 'failed', 'reason': str(out.get('reason') or '')[:60]}
        return self._point_next(p, job['request'], {**out, 'status': 'next'})

    def point_fill(self, job, driver):
        """The approved typing. The owner's passkey over exactly this address, picture and marks is checked HERE, whatever the droplet says."""
        rid = job.get('request')
        p = self._point_open_job(job, False)
        sid, s, sealed = p['session_id'], self.state(), job.get('sealed')
        if p['expires'] < self.now():
            self.release(sid)
            raise VaultError('the approval came too late; ask for the sign-in again')
        marks = clean_marks(job.get('marks'))
        if not isinstance(sealed, str) or (p['kind'] == 'login' and sha(sealed) != p['sealed_sha']):
            self.release(sid)
            raise VaultError('the saved login changed after the sign-in page was prepared')
        request = point_request(rid, p['entry'], s['machine'], p['origin'], p['nonce'], p['expires'], sha(sealed), p['pic_sha'], marks)
        try:
            cred = self._verify(job.get('assertion'), challenge_of(request), s['passkeys'], s['origin'])
        except VaultError:
            self.release(sid)
            raise
        # from here on this sign-in is approved: the address he signed joins the saved ones, for this sign-in only
        p.update(filled=True, until=self.now() + POINT_S, cred=cred, once_sha=sha(sealed))
        if p['origin'] not in p['origins']:
            p['origins'] = p['origins'] + [p['origin']]
        return self._point_type(p, rid, sealed, marks, driver, signed=True, extras=job.get('extras'))

    def point_next(self, job, driver):
        """A later screen of the approved sign-in, confirmed by the owner's tap on its picture: at the marks he saw, on an address of this
        sign-in, within its time and its number of steps. A password still goes only into a box that hides it."""
        rid = job.get('request')
        p = self._point_open_job(job, True)
        if p['until'] < self.now() or p['steps'] >= POINT_STEPS:
            self.release(p['session_id'])
            raise VaultError('this sign-in may not be continued any more')
        sealed = job.get('sealed')
        if not isinstance(sealed, str) or sha(sealed) != p['once_sha']:
            self.release(p['session_id'])
            raise VaultError('the saved login changed after it was approved')
        marks, origin = clean_marks(job.get('marks')), p.get('at_origin') or p['origin']
        signed = False
        if origin not in p['origins'] or job.get('assertion'):       # a password box that shows its text is his passkey's to allow too
            # the sign-in moved to an address that is neither saved with the login nor signed yet: his passkey again, over that address
            if (origin not in p['origins'] and not p.get('may_sign')) or p['expires'] < self.now():
                self.release(p['session_id'])
                raise VaultError('sign-in page refused: wrong_address')
            s = self.state()
            request = point_request(rid, p['entry'], s['machine'], origin, p['nonce'], p['expires'], sha(sealed), p['pic_sha'], marks)
            try:
                self._verify(job.get('assertion'), challenge_of(request), s['passkeys'], s['origin'])
            except VaultError:
                self.release(p['session_id'])
                raise
            p['origins'] = p['origins'] + ([origin] if origin not in p['origins'] else [])
            signed = True
        return self._point_type(p, rid, sealed, marks, driver, signed=signed, code=job.get('code'), extras=job.get('extras'))

    def _point_type(self, p, rid, sealed, marks, driver, signed=False, code=None, extras=None):
        sid, roles = p['session_id'], [m['role'] for m in marks]
        p['steps'] += 1
        secret = {}
        if 'password' in roles or 'user_id' in roles:
            data, _ = self.open_sealed(sealed, p['entry'], ('login',) if p['kind'] == 'login' else ('once',), rid)
            ok_text = lambda v, n: isinstance(v, str) and 0 < len(v) <= n and not re.search(r'[\x00-\x1f\x7f]', v)
            username, password = data.get('username'), data.get('password')
            if ('password' in roles and not ok_text(password, 256)) or not (username in ('', None) or ok_text(username, 256)):
                self.release(sid)
                raise VaultError('the saved login is empty or malformed')
            secret = {'username': (username or '').strip(), **({'password': password} if 'password' in roles else {})}
            data = username = password = None
        if 'password' in roles:
            p['passwords'] += 1
            if p['passwords'] > 2:
                self.release(sid)
                raise VaultError('the password was already typed twice in this sign-in')
        if 'code' in roles:
            if p['code_tries'] >= CODE_TRIES:
                self.release(sid)
                raise VaultError('too many codes were tried')
            p['code_tries'] += 1
            c, _ = self.open_sealed(code, p['entry'], ('code',), rid)
            c = c.get('code')
            if not isinstance(c, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,12}', c):
                raise VaultError('that is not a code')
            secret['code'] = c
            c = None
        if 'extra' in roles or 'extra2' in roles:                     # other boxes the form needs: what the owner typed on his page, sealed for this request
            x, _ = self.open_sealed(extras, p['entry'], ('extras',), rid)
            for k in ('extra', 'extra2'):
                if k in roles:
                    if not isinstance(x.get(k), str) or not 0 < len(x[k]) <= 200 or re.search(r'[\x00-\x1f\x7f]', x[k]):
                        raise VaultError('a box has no value')
                    secret[k] = x[k]
            x = None
        origin = p.get('at_origin') or p['origin']
        if origin not in p['origins']:
            self.release(sid)
            raise VaultError('sign-in page refused: wrong_address')
        try:
            out = driver('pt_fill', {'origins': p['origins'], 'origin': origin, 'sig': p['sig'], 'marks': marks, 'signed': signed, 'any_address': self.any_address()}, secret=secret)
        except Exception:
            out = {'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': False}
        finally:
            secret = None
        return self._point_next(p, rid, out, driver)

    def _point_next(self, p, rid, out, driver=None):
        sid, status = p['session_id'], out.get('status')
        if status not in ('next', 'place_changed', 'failed', 'refused'):
            status = 'failed'
        if isinstance(out.get('typed_at'), dict):
            p['typed_at'] = out['typed_at']
        pic = self._picture(p, out) if status in ('next', 'place_changed', 'refused') else None
        soft = status == 'refused' and str(out.get('reason') or '') in POINT_SOFT
        o = str(out.get('origin') or '')
        where = o if re.match(r'^https?://[a-z0-9.:-]{1,100}$', o, re.I) else ''
        a = out.get('address') if isinstance(out.get('address'), dict) else {}
        if pic or soft or status == 'place_changed':
            p['at_origin'] = where or p.get('at_origin') or p['origin']
            if a:
                p['may_sign'] = p['at_origin'] not in p['origins'] and a.get('ok') is True and a.get('off_list') is True and (a.get('same_site') is True or self.any_address()) \
                    and (p['at_origin'].startswith('https://') or p['at_origin'] in test_origins())
            p.update(nonce=b64u(secrets.token_bytes(32)), expires=int(self.now()) + POINT_WAIT_S)
            self.locks[sid] = (rid, min(self.now() + CODE_WINDOW_S, p.get('until', self.now() + CODE_WINDOW_S)))
        else:
            if status == 'failed' and out.get('typed') and not out.get('cleared') and driver:
                try:
                    blank = driver('blank', {})
                except Exception:
                    blank = {}
                if not blank.get('ok'):
                    out['close_browser'] = True
            self.release(sid)
        return {'ok': True, 'status': status, 'reason': str(out.get('reason') or '')[:60], 'typed': bool(out.get('typed')), **({'filled': [r for r in out['filled'] if r in POINT_ROLES][:5]} if isinstance(out.get('filled'), list) else {}), 'open': bool(pic or soft or status == 'place_changed'), 'moved': bool(out.get('moved')), 'origin': where, 'passkey': p.get('cred'),
                'known_address': (p.get('at_origin') or p['origin']) in p['origins'], 'may_sign': bool(p.get('may_sign')), 'nonce': p['nonce'], 'expires': p['expires'],
                'close_browser': bool(out.get('close_browser')), **({'wall': True} if out.get('wall') is True else {}), **(pic or {})}

    def point_done(self, job, driver):
        """The sign-in is over. Signed in, or handed to the assistant and the owner: the browser is let go as it is. Not accepted, or stopped
        (job.clear): the password leaves its box and the page is closed first."""
        p, out = self.pending.get(job.get('request')), {'ok': True}
        if not p or not p.get('point'):
            return out
        if job.get('clear') is True and p.get('passwords'):
            try:
                if not driver('pt_clear', {'origins': p['origins']}).get('ok') and not driver('blank', {}).get('ok'):
                    out['close_browser'] = True
            except Exception:
                out['close_browser'] = True
        self.release(p['session_id'])
        return out

    def code(self, job, driver):
        """A one-time code from the owner's phone, sealed for this request. Typed only into a code box on a sealed address."""
        rid = job.get('request')
        p = self.pending.get(rid)
        if not p or not p['filled'] or self.locked(p['session_id']) != rid:
            raise VaultError('no sign-in is waiting for a code')
        if p['code_tries'] >= CODE_TRIES:
            self.release(p['session_id'])
            raise VaultError('too many codes were tried')
        p['code_tries'] += 1
        data, kind = self.open_sealed(job.get('sealed'), p['entry'], ('code',), rid)
        code = data.get('code')
        if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,12}', code):
            raise VaultError('that is not a code')
        try:
            out = driver('code', {'origins': p['origins'], 'prefs': p.get('prefs') or {}, **({'rp': p['rp']} if p.get('rp') else {})}, secret={'code': code})
        finally:
            code = data = None
        status = out.get('status') if out.get('status') in ('signed_in', 'needs_code', 'failed', 'refused') else 'failed'
        if status != 'needs_code':
            self.release(p['session_id'])
        return {'ok': True, 'status': status, 'reason': str(out.get('reason') or '')[:60]}

    def forget(self, job):
        """The owner removed a passkey login on the dashboard: delete its key here too (deleting needs no approval)."""
        entry = job.get('entry')
        if not (isinstance(entry, str) and ID.match(entry)):
            raise VaultError('bad request')
        return {'ok': True, 'forgotten': bool(self.passkey_forget(entry))}

    def cancel(self, job):
        p = self.pending.get(job.get('request'))
        if p:
            self.release(p['session_id'])
        return {'ok': True}
