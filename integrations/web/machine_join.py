"""Adding a computer with a join code and ONE phone approval (0.57.4, plan B1; replaces typing `procurator machine add` on the
server and running `vault-pair` separately).

  1. Dashboard › Machines › Add a computer shows a join line: "<server address> K7Q4-9MZD-2WXH" (valid 15 minutes, once).
  2. The installer on the Mac or PC asks for that line. It sends the code with the computer's SSH key (browser jobs only)
     over HTTPS to /assistant/dashboard/join. The answer is the machine name, the dashboard address, the owner's passkey PUBLIC
     keys and this server's SSH host keys. The computer pins the host keys, so its first SSH connection is checked through
     HTTPS instead of "accept-new".
  3. The computer makes its vault key and sends it. Both screens now show the same pairing code (the vault's fingerprint).
  4. The owner taps Approve on the dashboard (passkey). The challenge is the vault pairing request, so the computer checks the
     same approval itself. The binding also names the SSH key, so one Face ID adds the computer's relay key (through the
     root applier) and pairs its vault.

Rules: a code works once, for 15 minutes, with 5 wrong tries; at most 3 open offers; 10 offers an hour per address. An offer
grants nothing until a passkey approval; the SSH key line is browser mode only. Each offer carries a secret only its
installer knows, which it needs to read the approval.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import urllib.parse
from pathlib import Path

import signin_vault as SV

ALPHA = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CODE = re.compile(r'^[A-Z2-9]{4}-?[A-Z2-9]{4}-?[A-Z2-9]{4}$')
NAME = re.compile(r'^[a-z0-9-]{1,20}$')
PUB = re.compile(r'^ssh-ed25519 [A-Za-z0-9+/=]{60,80}$')
VKEY = re.compile(r'^[A-Za-z0-9_-]{80,100}$')
ID = re.compile(r'^[a-f0-9]{16}$')
CODE_S, OFFER_S, MAX_OPEN, PER_HOUR, MAX_TRIES = 900, 900, 3, 10, 5


def h(v):
    return hashlib.sha256(v.encode()).hexdigest()


def norm(code):
    return str(code or '').strip().upper().replace(' ', '').replace('-', '')


class JoinError(ValueError):
    pass


class Joins:
    def __init__(self, vault, applier, db_dir, host_keys_dir='/etc/ssh', now=time.time, applier_ready=None):
        self.v, self.applier, self.now = vault, applier, now
        # The root applier is a systemd path unit; without it an approval would wait four minutes and fail.
        self.applier_ready = applier_ready or (lambda: Path('/etc/systemd/system/procurator-setup.path').exists())
        self.path = str(Path(db_dir) / 'joins.sqlite3')
        self.host_keys_dir = Path(host_keys_dir)
        self.lock = threading.Lock()
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS codes(hash TEXT PRIMARY KEY, created REAL, expires REAL, used REAL, tries INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS offers(id TEXT PRIMARY KEY, secret_hash TEXT, machine TEXT, label TEXT, platform TEXT, ssh_key TEXT, vault_key TEXT,
              fingerprint TEXT, state TEXT, created REAL, ip TEXT, approval TEXT);''')

    def db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    # ---------------------------------------------------------------- the owner's code
    def mint(self):
        """A new join code; any earlier unused code stops working."""
        code = ''.join(secrets.choice(ALPHA) for _ in range(12))
        with self.lock, self.db() as db:
            db.execute('UPDATE codes SET used=? WHERE used IS NULL', (self.now(),))
            db.execute('INSERT INTO codes VALUES(?,?,?,NULL,0)', (h(code), self.now(), self.now() + CODE_S))
        pretty = '-'.join(code[i:i + 4] for i in range(0, 12, 4))
        host = urllib.parse.urlsplit(self.v.origin).hostname or ''
        return {'code': pretty, 'line': '%s %s' % (host, pretty), 'expires': self.now() + CODE_S}

    def host_keys(self):
        out = []
        for f in sorted(self.host_keys_dir.glob('ssh_host_*_key.pub')):
            try:
                parts = f.read_text().split()
            except OSError:
                continue
            if len(parts) >= 2 and parts[0] in ('ssh-ed25519', 'ecdsa-sha2-nistp256', 'ssh-rsa'):
                out.append('%s %s' % (parts[0], parts[1]))
        return out

    # ---------------------------------------------------------------- the computer's side (no session; the code is the proof)
    def offer(self, body, ip=''):
        code = norm(body.get('code'))
        if not CODE.match(code):
            raise JoinError('That is not a join code. Copy the line from Dashboard › Machines › Add a computer.')
        name = str(body.get('name') or 'mac').strip().lower()
        label = re.sub(r'[\x00-\x1f\x7f<>]', '', str(body.get('label') or name)).strip()[:40] or name
        pub = ' '.join(str(body.get('ssh_key') or '').split()[:2])
        if not NAME.match(name) or not PUB.match(pub):
            raise JoinError('The installer sent a bad machine name or key. Run the installer again.')
        with self.lock, self.db() as db:
            now = self.now()
            recent = db.execute('SELECT COUNT(*) FROM offers WHERE ip=? AND created>?', (ip, now - 3600)).fetchone()[0]
            if ip and recent >= PER_HOUR:
                raise JoinError('Too many tries from this address. Wait an hour.')
            if db.execute("SELECT COUNT(*) FROM offers WHERE state IN ('offered','waiting') AND created>?", (now - OFFER_S,)).fetchone()[0] >= MAX_OPEN:
                raise JoinError('Three computers are already waiting to be added. Approve or decline them first.')
            live = db.execute('SELECT * FROM codes WHERE used IS NULL AND expires>=? ORDER BY created DESC LIMIT 1', (now,)).fetchone()
            if not live:
                raise JoinError('No join code is active. Make a new one: Dashboard › Machines › Add a computer.')
            if not secrets.compare_digest(live['hash'], h(code)):
                tries = live['tries'] + 1
                db.execute('UPDATE codes SET tries=?, used=CASE WHEN ?>=? THEN ? ELSE used END WHERE hash=?', (tries, tries, MAX_TRIES, now, live['hash']))
                db.commit()                          # kept: the connection's context would roll it back with the error
                raise JoinError('That join code is not the one on the dashboard (it may have expired). Check it and try again.')
            db.execute('UPDATE codes SET used=? WHERE hash=?', (now, live['hash']))
            taken = {m.get('name') for m in self.v.lanes.machines()} | {r['machine'] for r in db.execute("SELECT machine FROM offers WHERE state IN ('offered','waiting')")}
            with self.v.db() as vdb:
                taken |= {r['name'] for r in vdb.execute('SELECT name FROM machines')}
            if name == 'pc' and 'home' in taken:          # 0.59.7: "home" is a PC too (lanes.PC_NAMES); two computers never answer to one word
                taken.add('pc')
            base, n = name, 2
            while name in taken:
                name = ('%s-%d' % (base[:17], n)); n += 1
            oid, secret = secrets.token_hex(8), secrets.token_urlsafe(24)
            db.execute('INSERT INTO offers VALUES(?,?,?,?,?,?,NULL,NULL,?,?,?,NULL)',
                       (oid, h(secret), name, label, str(body.get('platform') or '')[:20], pub, 'offered', now, ip[:64]))
        self.v.log('join_offered', label, machine=name)
        host = urllib.parse.urlsplit(self.v.origin).hostname or ''
        return {'offer': oid, 'secret': secret, 'machine': name, 'origin': self.v.origin, 'passkeys': self.v.pk.public_keys(),
                'ssh': {'user': 'root', 'host': host, 'host_keys': self.host_keys()}}

    def _row(self, oid, secret=None):
        if not ID.match(str(oid or '')):
            raise JoinError('No such join.')
        with self.db() as db:
            r = db.execute('SELECT * FROM offers WHERE id=?', (oid,)).fetchone()
        if not r or (secret is not None and not secrets.compare_digest(r['secret_hash'], h(str(secret)))):
            raise JoinError('No such join.')
        if r['state'] in ('offered', 'waiting') and r['created'] + OFFER_S < self.now():
            raise JoinError('This join expired. Make a new code on the dashboard and run the installer again.')
        return r

    def vault(self, oid, secret, vault_key):
        r = self._row(oid, secret)
        if r['state'] != 'offered' or not VKEY.match(str(vault_key or '')):
            raise JoinError('This join is not waiting for a vault key.')
        fp = self.v.current_fingerprint(r['machine'], vault_key)
        with self.lock, self.db() as db:
            db.execute("UPDATE offers SET vault_key=?, fingerprint=?, state='waiting' WHERE id=?", (vault_key, fp, oid))
        return {'code': SV.show(fp)}

    def status(self, oid, secret):
        r = self._row(oid, secret)
        out = {'state': r['state'], 'machine': r['machine']}
        if r['state'] == 'approved':
            out['approval'] = json.loads(r['approval'])
        return out

    # ---------------------------------------------------------------- the owner's side (dashboard, passkey session)
    def pending(self):
        with self.db() as db:
            rows = db.execute("SELECT * FROM offers WHERE state='waiting' AND created>=? ORDER BY created", (self.now() - OFFER_S,)).fetchall()
        return [{'id': r['id'], 'machine': r['machine'], 'label': r['label'], 'platform': r['platform'], 'code': SV.show(r['fingerprint']),
                 'key': r['ssh_key'].split()[1][-12:]} for r in rows]

    def _binding(self, r):
        return {'machine': r['machine'], 'fingerprint': r['fingerprint'], 'join': r['id'], 'ssh': h(r['ssh_key'])}

    def begin(self, oid):
        r = self._row(oid)
        if r['state'] != 'waiting':
            raise JoinError('That computer is not waiting to be added.')
        if not self.applier_ready():
            raise JoinError('This server\'s setup service is not installed, so it cannot add the key. On the server run: sudo procurator machine add %s \'%s\'' % (r['machine'], r['ssh_key']))
        if self.v.current_fingerprint(r['machine'], r['vault_key']) != r['fingerprint']:
            raise JoinError('Your passkeys changed since this computer offered to join. Run the installer again.')
        return self.v.pk.begin_assert('vault-pair', self._binding(r), hashlib.sha256(SV.pair_request(r['machine'], r['fingerprint'])).digest())

    def finish(self, oid, body):
        proof = self.v.pk.finish_assert(body.get('ceremony'), 'vault-pair', body.get('credential_id'), body.get('response'))
        r = self._row(oid)
        if r['state'] != 'waiting' or proof['binding'] != self._binding(r):
            raise JoinError('The computer changed while you were approving it. Run the installer again.')
        out = self.applier('machine_add', {'name': r['machine'], 'ssh_key': r['ssh_key']})       # root: the relay key line
        approval = {'fingerprint': r['fingerprint'], 'assertion': {'credential_id': body.get('credential_id'), 'response': body.get('response')}}
        with self.v.lock, self.v.db() as vdb:
            old = vdb.execute('SELECT public_key FROM machines WHERE name=?', (r['machine'],)).fetchone()
            if old and old['public_key'] != r['vault_key']:
                vdb.execute('DELETE FROM sealed WHERE machine=?', (r['machine'],))
            vdb.execute('INSERT OR REPLACE INTO machines VALUES(?,?,?,?,?,?)', (r['machine'], r['vault_key'], r['fingerprint'], 'paired', self.now(), proof['cred_id']))
        lane = Path(self.v.lanes.root) / r['machine']
        lane.mkdir(parents=True, exist_ok=True)
        (lane / 'vault-approval.json').write_text(json.dumps(approval))
        os.chmod(lane / 'vault-approval.json', 0o600)
        with self.lock, self.db() as db:
            db.execute("UPDATE offers SET state='approved', approval=? WHERE id=?", (json.dumps(approval), oid))
        self.v.log('joined', '%s (%s)' % (r['label'], (out or {}).get('how') or 'added'), machine=r['machine'], cred_id=proof['cred_id'])
        self.v.imports.publish_targets()
        self.v.paired_now(r['machine'], r['vault_key'], approval, old['public_key'] if old else None)      # 0.57.7
        return {'message': 'Added %s and paired its vault. It finishes by itself in a few seconds.' % r['label'], 'machine': r['machine']}

    def decline(self, oid):
        r = self._row(oid)
        with self.lock, self.db() as db:
            db.execute("UPDATE offers SET state='declined' WHERE id=?", (r['id'],))
        self.v.log('join_declined', r['label'], machine=r['machine'])
        return {'message': 'Declined. Nothing was added.'}
