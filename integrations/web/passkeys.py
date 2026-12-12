"""Owner passkeys for the dashboard (0.44.0, Nov 21 2026): enrollment, direct sign-in, step-up approval, recovery.

Stored beside the dashboard sessions (same sqlite file, same lock). One owner principal ("owner"); up to 5 passkeys.

  * Bootstrap: the FIRST passkey needs a one-time enrollment link made on the server itself: the last step of the setup page
    makes one (0.57.0), and so does `sudo procurator passkey-link` (root, on the server; 10 minutes, single use, printed with
    a QR code). Telegram cannot make one. Only one such link is live at a time: a new one retires the one before.
  * More passkeys: from a dashboard session that was itself signed in with a passkey, or with a recovery code.
  * Recovery: enrolling the first passkey returns 8 single-use recovery codes, shown once and stored hashed.
    A code gives a 15-minute session that can only enroll a new passkey (and revoke old ones).
  * Step-up: approving a build needs a fresh passkey assertion whose challenge is bound to the exact action
    (build id, plan digest, starting commit). The binding is kept server-side; the browser only signs it.
Challenges are single-use and expire after 5 minutes; every check is on the server (webauthn.py).
"""
import hashlib
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
from pathlib import Path

import webauthn as W

CHALLENGE_S = 300
ENROLL_S = 600
RECOVERY_SESSION_S = 900
MAX_PASSKEYS = 5
OWNER_HANDLE = b'procurator-owner'
PURPOSES = ('enroll', 'signin', 'approve')


def h(v):
    return hashlib.sha256(v.encode() if isinstance(v, str) else v).hexdigest()


class Passkeys:
    def __init__(self, sessions, origin, rp_name='PROCURATOR'):
        self.s, self.origin = sessions, origin.rstrip('/')
        self.rp_id = urllib.parse.urlsplit(self.origin).hostname or ''   # 0.44.1: parsed, not pattern-matched (http://localhost in tests)
        self.rp_name = rp_name
        with self.s.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS passkeys(cred_id TEXT PRIMARY KEY,public_key TEXT,alg INTEGER,sign_count INTEGER,label TEXT,created REAL,last_used REAL,revoked REAL);
            CREATE TABLE IF NOT EXISTS passkey_challenges(id_hash TEXT PRIMARY KEY,challenge TEXT,purpose TEXT,binding TEXT,expires REAL,used REAL);
            CREATE TABLE IF NOT EXISTS passkey_enroll(hash TEXT PRIMARY KEY,expires REAL,used REAL);
            CREATE TABLE IF NOT EXISTS recovery_codes(hash TEXT PRIMARY KEY,created REAL,used REAL);''')
            cols = [r['name'] for r in db.execute('PRAGMA table_info(sessions)')]
            if 'cred_id' not in cols:
                db.execute('ALTER TABLE sessions ADD COLUMN cred_id TEXT')

    @property
    def now(self):
        return self.s.now()

    # ---------------------------------------------------------------- state
    def active(self):
        with self.s.db() as db:
            return [dict(r) for r in db.execute('SELECT cred_id,label,created,last_used,alg FROM passkeys WHERE revoked IS NULL ORDER BY created')]

    def enrolled(self):
        return bool(self.active())

    def public_keys(self):
        """0.45.0: the active passkeys' PUBLIC keys, for the home machines to pin at vault pairing."""
        with self.s.db() as db:
            return [{'cred_id': r['cred_id'], 'public_key': r['public_key']} for r in db.execute('SELECT cred_id,public_key FROM passkeys WHERE revoked IS NULL ORDER BY created')]

    def on_file(self):
        """0.57.0: what the sign-in page may say about the passkeys on file: their names and when they were added. No ids."""
        return [{'label': p['label'], 'created': p['created']} for p in self.active()]

    def enroll_link(self, minutes=10):
        """Server administration only (the CLI below, and the setup page's last step): a single-use link to enroll a passkey.
        0.57.0: a new link retires any earlier one that was not used, so at most one link works at a time."""
        token = secrets.token_urlsafe(32)
        with self.s.lock, self.s.db() as db:
            db.execute('DELETE FROM passkey_enroll WHERE expires<? OR used IS NULL', (self.now - 86400,))
            db.execute('INSERT INTO passkey_enroll VALUES(?,?,NULL)', (h(token), self.now + min(int(minutes), 30) * 60))
        return token

    def enroll_token_valid(self, token):
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{40,64}', token):
            return False
        with self.s.db() as db:
            r = db.execute('SELECT * FROM passkey_enroll WHERE hash=?', (h(token),)).fetchone()
        return bool(r and not r['used'] and r['expires'] >= self.now)

    # ---------------------------------------------------------------- challenges
    def _challenge(self, purpose, binding, ch=None):
        cid, ch = secrets.token_urlsafe(24), ch or secrets.token_bytes(32)
        with self.s.lock, self.s.db() as db:
            db.execute('DELETE FROM passkey_challenges WHERE expires<?', (self.now - 3600,))
            db.execute('INSERT INTO passkey_challenges VALUES(?,?,?,?,?,NULL)', (h(cid), W.b64u(ch), purpose, json.dumps(binding, sort_keys=True), self.now + CHALLENGE_S))
        return cid, ch

    def _spend(self, cid, purpose):
        if not isinstance(cid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,64}', cid):
            raise W.WebAuthnError('This passkey request is not valid. Start again.')
        with self.s.lock, self.s.db() as db:
            r = db.execute('SELECT * FROM passkey_challenges WHERE id_hash=?', (h(cid),)).fetchone()
            if not r or r['used'] or r['expires'] < self.now or r['purpose'] != purpose:
                raise W.WebAuthnError('This passkey request expired or was already used. Start again.')
            db.execute('UPDATE passkey_challenges SET used=? WHERE id_hash=?', (self.now, r['id_hash']))
        return W.unb64u(r['challenge']), json.loads(r['binding'])

    def _allow(self):
        return [{'type': 'public-key', 'id': p['cred_id']} for p in self.active()]

    # ---------------------------------------------------------------- enrollment
    def begin_enroll(self, enroll_token=None, session=None):
        """session: {'method', 'cred_id'} of the caller's dashboard session, if any."""
        allowed = (enroll_token and self.enroll_token_valid(enroll_token)) or (session and session.get('method') in ('passkey', 'recovery'))
        if not allowed:
            raise PermissionError('Adding a passkey needs a one-time enrollment link from the server, a passkey sign-in, or a recovery code.')
        if len(self.active()) >= MAX_PASSKEYS:
            raise ValueError('Five passkeys are enrolled; revoke one on Settings first.')
        cid, ch = self._challenge('enroll', {'token': h(enroll_token) if enroll_token else None})
        return {'ceremony': cid, 'publicKey': {
            'challenge': W.b64u(ch), 'rp': {'id': self.rp_id, 'name': self.rp_name},
            'user': {'id': W.b64u(OWNER_HANDLE), 'name': 'owner', 'displayName': 'PROCURATOR owner'},
            'pubKeyCredParams': [{'type': 'public-key', 'alg': W.ES256}, {'type': 'public-key', 'alg': W.RS256}],
            'authenticatorSelection': {'residentKey': 'required', 'userVerification': 'required'},
            'attestation': 'none', 'timeout': CHALLENGE_S * 1000, 'excludeCredentials': self._allow()}}

    def finish_enroll(self, ceremony, response, label):
        ch, binding = self._spend(ceremony, 'enroll')
        out = W.verify_registration(response or {}, ch, self.origin, self.rp_id)
        first = not self.enrolled()
        with self.s.lock, self.s.db() as db:
            if binding.get('token'):
                r = db.execute('SELECT * FROM passkey_enroll WHERE hash=?', (binding['token'],)).fetchone()
                if not r or r['used'] or r['expires'] < self.now:
                    raise W.WebAuthnError('This enrollment link expired or was already used.')
                db.execute('UPDATE passkey_enroll SET used=? WHERE hash=?', (self.now, r['hash']))
            if db.execute('SELECT 1 FROM passkeys WHERE cred_id=?', (out['credential_id'],)).fetchone():
                raise W.WebAuthnError('That passkey is already enrolled.')
            db.execute('INSERT INTO passkeys VALUES(?,?,?,?,?,?,NULL,NULL)', (out['credential_id'], out['public_key'], out['alg'], out['sign_count'],
                       re.sub(r'[^\w .,()\'-]', '', str(label or 'Passkey'))[:40] or 'Passkey', self.now))
        return {'credential_id': out['credential_id'], 'recovery_codes': self.new_recovery_codes() if first else None}

    # ---------------------------------------------------------------- assertions
    def begin_assert(self, purpose, binding=None, challenge=None):
        """challenge (0.45.0, vault): 32 bytes derived from the exact request being approved, so a second verifier that does not
        trust this server (the home machine) can check the same assertion against the request it built itself."""
        if purpose not in ('signin', 'approve', 'vault-pair', 'vault-fill', 'vault-passkey', 'vault-import', 'vault-copy', 'connector', 'routine', 'phone-buy'):   # 0.57.4: buying a Twilio number; 0.51.2: remote connector consent; 0.57.0: a Routines change that loosens; 0.57.4: vault import and copy
            raise ValueError('unknown passkey purpose')
        if challenge is not None and (not isinstance(challenge, bytes) or len(challenge) != 32 or purpose not in ('vault-pair', 'vault-fill', 'vault-passkey', 'vault-import', 'vault-copy')):
            raise ValueError('bad challenge')
        if not self.enrolled():
            raise PermissionError('No passkey is enrolled yet. Make an enrollment link on the server: sudo procurator passkey-link')
        cid, ch = self._challenge(purpose, binding or {}, challenge)
        return {'ceremony': cid, 'publicKey': {'challenge': W.b64u(ch), 'rpId': self.rp_id, 'allowCredentials': self._allow(),
                                               'userVerification': 'required', 'timeout': CHALLENGE_S * 1000}}

    def finish_assert(self, ceremony, purpose, credential_id, response):
        """Checks the assertion; returns {'cred_id', 'binding'}. The caller compares binding with the action it is about to take."""
        ch, binding = self._spend(ceremony, purpose)
        with self.s.db() as db:
            row = db.execute('SELECT * FROM passkeys WHERE cred_id=? AND revoked IS NULL', (str(credential_id or ''),)).fetchone()
        if not row:
            raise W.WebAuthnError('That passkey is not enrolled here (or was revoked).')
        uh = (response or {}).get('userHandle')
        if uh and W.unb64u(uh) != OWNER_HANDLE:
            raise W.WebAuthnError('That passkey belongs to a different account.')
        count = W.verify_assertion(response or {}, ch, self.origin, self.rp_id, row['public_key'], row['sign_count'] or 0)
        with self.s.lock, self.s.db() as db:
            db.execute('UPDATE passkeys SET sign_count=?,last_used=? WHERE cred_id=?', (count, self.now, row['cred_id']))
        return {'cred_id': row['cred_id'], 'binding': binding}

    def credential_active(self, cred_id):
        with self.s.db() as db:
            return bool(cred_id and db.execute('SELECT 1 FROM passkeys WHERE cred_id=? AND revoked IS NULL', (cred_id,)).fetchone())

    def revoke(self, cred_id):
        """Revokes the passkey and every dashboard session it signed in."""
        with self.s.lock, self.s.db() as db:
            n = db.execute('UPDATE passkeys SET revoked=? WHERE cred_id=? AND revoked IS NULL', (self.now, str(cred_id))).rowcount
            db.execute('UPDATE sessions SET revoked=? WHERE revoked IS NULL AND cred_id=?', (self.now, str(cred_id)))
        return n

    # ---------------------------------------------------------------- recovery
    def new_recovery_codes(self, n=8):
        codes = ['-'.join(secrets.token_hex(2) for _ in range(4)) for _ in range(n)]
        with self.s.lock, self.s.db() as db:
            db.execute('DELETE FROM recovery_codes')
            for c in codes:
                db.execute('INSERT INTO recovery_codes VALUES(?,?,NULL)', (h(c), self.now))
        return codes

    def recovery_left(self):
        with self.s.db() as db:
            return db.execute('SELECT COUNT(*) n FROM recovery_codes WHERE used IS NULL').fetchone()['n']

    def use_recovery(self, code):
        c = re.sub(r'\s', '', str(code or '').lower())
        if not re.fullmatch(r'[0-9a-f]{4}(-[0-9a-f]{4}){3}', c):
            raise ValueError('A recovery code looks like 1a2b-3c4d-5e6f-7a8b.')
        with self.s.lock, self.s.db() as db:
            r = db.execute('SELECT * FROM recovery_codes WHERE hash=? AND used IS NULL', (h(c),)).fetchone()
            if not r:
                raise ValueError('That recovery code is not valid or was already used.')
            db.execute('UPDATE recovery_codes SET used=? WHERE hash=?', (self.now, r['hash']))
        return True


EXAMPLE_HOST = 'assistant.example.com'


def day(ts):
    """Dec 3, 2026 (the server's time zone)."""
    t = time.localtime(ts)
    return '%s %d, %d' % (time.strftime('%b', t), t.tm_mday, t.tm_year)


def link_text(url, on_file, qr_text=''):
    """What `procurator passkey-link` prints."""
    out = ['One-time passkey link (10 minutes, single use). An earlier unused link no longer works.', '']
    if qr_text:
        out += ['Scan this with the PHONE you will sign in with (its camera opens the link in the phone\'s browser):', '', qr_text, '']
    out += ['Or open the link yourself, on the device that will hold the passkey, in Chrome or Safari (not inside Telegram or another app):', '', '    ' + url, '',
            'Do not paste this link into a chat. The passkey is saved on the device that opens it; a passkey made on another',
            'device will not be offered on your phone.']
    if on_file:
        out += ['', 'Passkeys already on file: ' + '; '.join('"%s" (added %s)' % (p['label'], day(p['created'])) for p in on_file) + '.',
                'The new one is added beside them (up to %d). Revoke one you no longer use on the dashboard: Settings > Sign-in and passkeys.' % MAX_PASSKEYS]
    return '\n'.join(out)


def main(argv, out=print):
    """`sudo procurator passkey-link` (= `python3 passkeys.py link`, root, on the server): print a one-time passkey enrollment link
    and its QR code. `--no-qr` prints the link only."""
    if argv[1:2] != ['link']:
        out('usage: sudo procurator passkey-link [--no-qr]')
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import dashboard
    # 0.57.0: never print a link to the example address. That is what this box's address reads as when /etc/procurator/instance.env
    # cannot be read (not root) or holds no PROCURATOR_PUBLIC_BASE (installed with no domain).
    if urllib.parse.urlsplit(dashboard.PUBLIC).hostname in (EXAMPLE_HOST, None, ''):
        out('This server\'s public address is not set, so a link made now would not open your dashboard.\n'
            'Run this as root (sudo procurator passkey-link). If it still says this, /etc/procurator/instance.env has no\n'
            'PROCURATOR_PUBLIC_BASE line: run the installer again with --domain (or without --no-proxy).')
        return 1
    db = os.environ.get('PROCURATOR_DASHBOARD_DB', '/var/lib/procurator-web/dashboard.sqlite3')
    pk = Passkeys(dashboard.Sessions(db), dashboard.ORIGIN)
    if len(pk.active()) >= MAX_PASSKEYS:
        out('%d passkeys are on file, which is the limit. Revoke one on the dashboard (Settings > Sign-in and passkeys), then run this again.' % MAX_PASSKEYS)
        return 1
    url = dashboard.PUBLIC + dashboard.ROOT + '/passkey/enroll/' + pk.enroll_link()
    code = ''
    if '--no-qr' not in argv[2:]:
        try:
            import qr
            code = qr.terminal(url, ansi=sys.stdout.isatty())
        except Exception:
            code = ''
    out(link_text(url, pk.on_file(), code))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
