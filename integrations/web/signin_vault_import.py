"""The droplet's side of moving passwords into the vault (0.57.4, plan Track C). The computer's side is
browser-worker/vault_import.py; the store is signin_vault.py.

Import (route A, started at a paired computer):
  1. The computer asks the relay for the paired machines' public keys (lanes/vault-import-targets.json, written here) and the
     sites already in the vault, reads the export file in memory, and offers a batch MANIFEST: site names and addresses for the
     logins the owner selected, the machines they will be sealed for (by key hash), a batch id. No password, ever.
  2. The Vault page shows "Import N logins from <computer> for <machines>" with the code the computer shows. The owner approves
     ONCE with a passkey; the challenge is the hash of the exact request, so the computer checks the same approval itself.
  3. The computer seals each login for each machine and uploads sealed data in chunks. Here every chunk is checked against the
     approved manifest (entry ids, sites, the machines, the sealed data's own label) and saved like a login added on the phone.

Copy (a newly paired computer gets the logins another one has): the owner approves "copy N logins from Mac to PC" with a
passkey bound to those entries' sealed copies and the target's key; the source computer opens its copies and seals them for
the target; only sealed data comes back.

Sharing (0.57.7, browser worker 1.8.2; owner, Dec 12: "I don't want any rules that limit which password on which machine"):
every paired computer holds every saved login. A login a paired computer lacks (saved before it was paired) is carried to it from a
computer that holds it, with no further approval: the source computer checks the TARGET'S OWN PAIRING APPROVAL (the owner's passkey
signature over its name and key, kept here as the proof) against the passkeys it was paired with, opens its copy and seals it for
the target. It happens when a computer is paired, when the Vault page is opened, and just before a sign-in on a computer that
lacks the login. A computer the owner removes is revoked: its key is told to the others, which never seal for it again. What still
needs the owner: pairing a computer (once), and every sign-in (Face ID), as before. Site passkeys stay on the computer that
made them.

Limits: one open batch per computer, 1,000 logins per batch, 3 approved imports a day. Every batch writes one audit row, counts
only. Nothing here can read a password.
"""
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

import signin_vault as RQ
from signin_vault import ID, MACHINE, SITE, check_blob, origin_of, sha, test_origins

MAX_BATCH = 1000
PER_DAY = 3
OFFER_S = 1800
SHARE_FROM = (1, 8, 2)      # 0.57.7: the browser worker that seals for a computer on the strength of that computer's pairing
SHARE_WHY = {               # why a login could not be carried to a computer just now, for the owner (and the assistant's words)
    'not_paired': 'the %(target)s is not paired with the vault yet (dashboard > Vault > pair this computer, once)',
    'no_proof': 'the server no longer has the %(target)s\'s pairing approval (it was paired before 0.57.7 kept them, or its passkeys changed since): '
                'pair the %(target)s again once on the dashboard Vault page (or use "Copy logins" there, one approval)',
    'no_holder_online': 'the computer that holds it (%(holders)s) is offline; it is carried over by itself as soon as that computer is on',
    'holder_old': 'the %(holders)s\'s PROCURATOR browser helper is older than 1.8.2 and cannot carry logins yet: run the browser installer on it once',
    'no_answer': 'the %(holders)s did not answer in time; ask again in a minute',
    'refused': 'the %(holders)s refused to carry it: %(detail)s',
    'busy': 'the vault is carrying logins between computers right now; ask again in a minute',
}


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()


def show(hexdigest):
    return '-'.join(hexdigest[i:i + 4] for i in range(0, 24, 4))


class VaultImports:
    def __init__(self, vault):
        self.v = vault
        self._sharing = threading.Lock()         # 0.57.7: one carry between computers at a time
        self._soon_at = 0                        # when the background carry last started

    @property
    def lanes_root(self):
        return Path(self.v.lanes.root)

    # ---------------------------------------------------------------- what the computers may read
    def publish_targets(self):
        """lanes/vault-import-targets.json: the paired machines' PUBLIC keys and the sites in the vault. Public data only."""
        with self.v.db() as db:
            targets = {r['name']: r['public_key'] for r in db.execute("SELECT name, public_key FROM machines WHERE state='paired'")}
            existing = sorted(r['site'] for r in db.execute('SELECT site FROM entries'))
        p = self.lanes_root / 'vault-import-targets.json'
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix('.tmp')
            tmp.write_text(json.dumps({'targets': targets, 'existing': existing, 'at': int(self.v.now() * 1000)}))
            os.chmod(tmp, 0o640)
            os.replace(tmp, p)
        except OSError:
            pass
        return targets

    def paired_keys(self):
        with self.v.db() as db:
            return {r['name']: r['public_key'] for r in db.execute("SELECT name, public_key FROM machines WHERE state='paired'")}

    # ---------------------------------------------------------------- the offer
    def offer(self, name):
        """The machine's waiting batch, checked; None when there is none (or it is stale, approved, or no longer matches)."""
        if not MACHINE.match(str(name or '')):
            return None
        root = self.lanes_root / name
        try:
            o = json.loads((root / 'vault-import.json').read_text())
        except (OSError, ValueError):
            return None
        if not isinstance(o, dict) or self.v.now() * 1000 - float(o.get('at') or 0) > OFFER_S * 1000:
            return None
        text = o.get('manifest')
        try:
            m = json.loads(text)
        except (TypeError, ValueError):
            return None
        if not self._valid(m, name):
            return None
        digest = hashlib.sha256(text.encode()).hexdigest()
        appr = self._read(root / 'vault-import-approval.json')
        return {'manifest': m, 'text': text, 'digest': digest, 'code': show(digest),
                'approved': bool(appr and appr.get('digest') == digest and not appr.get('declined')),
                'declined': bool(appr and appr.get('declined'))}

    def _valid(self, m, name):
        if not isinstance(m, dict) or m.get('v') != 1 or m.get('purpose') != 'procurator-vault-import' or m.get('machine') != name:
            return False
        if not ID.match(str(m.get('batch') or '')) or not isinstance(m.get('items'), list) or not 1 <= len(m['items']) <= MAX_BATCH:
            return False
        if not isinstance(m.get('targets'), dict) or not m['targets']:
            return False
        sites, entries = set(), set()
        allowed = test_origins()
        for it in m['items']:
            if not isinstance(it, dict) or not ID.match(str(it.get('entry') or '')) or not SITE.match(str(it.get('site') or '')):
                return False
            o = it.get('origins')
            if not isinstance(o, list) or len(o) != 1 or origin_of(o[0]) != o[0] or not (o[0].startswith('https://') or o[0] in allowed):
                return False
            if origin_of(str(it.get('login_url') or '')) != o[0] or len(str(it.get('login_url'))) > 500:
                return False
            if it['site'] in sites or it['entry'] in entries:
                return False
            sites.add(it['site'])
            entries.add(it['entry'])
        return True

    @staticmethod
    def _read(p):
        try:
            d = json.loads(Path(p).read_text())
            return d if isinstance(d, dict) else None
        except (OSError, ValueError):
            return None

    def _write(self, p, d):
        p = Path(p)
        tmp = p.with_suffix('.tmp')
        tmp.write_text(json.dumps(d))
        os.chmod(tmp, 0o640)
        os.replace(tmp, p)

    def view(self, name):
        """For the dashboard: what the owner is asked to approve. Site names, addresses, target machines, the code; no secret."""
        o = self.offer(name)
        if not o:
            return None
        m, keys = o['manifest'], self.paired_keys()
        targets = sorted(m['targets'])
        current = {k: sha(v) for k, v in keys.items()} == m['targets']
        return {'machine': name, 'label': self.v.lanes.label({'name': name}), 'batch': m['batch'], 'count': len(m['items']), 'code': o['code'],
                'targets': [{'name': t, 'label': self.v.lanes.label({'name': t}), 'key': show(m['targets'][t])} for t in targets],
                'targets_current': current, 'replaces': sorted(it['site'] for it in m['items'] if it.get('replace')),
                'sites': [{'site': it['site'], 'label': it.get('label') or it['site'], 'origin': it['origins'][0], 'user': bool(it.get('user'))} for it in m['items']],
                'approved': o['approved'], 'declined': o['declined'], 'progress': self.progress(name)}

    def imports_today(self):
        with self.v.db() as db:
            return db.execute("SELECT COUNT(*) FROM audit WHERE event='import_approved' AND at>?", (self.v.now() - 86400,)).fetchone()[0]

    # ---------------------------------------------------------------- approval
    def begin(self, name):
        o = self.offer(name)
        if not o or o['approved']:
            raise ValueError('No import is waiting from that computer. Start it again on the computer (valid for 30 minutes).')
        if {k: sha(v) for k, v in self.paired_keys().items()} != o['manifest']['targets']:
            raise ValueError('Your paired computers changed since this import was prepared. Start it again on the computer.')
        if self.imports_today() >= PER_DAY:
            raise ValueError('Three imports were approved in the last 24 hours. Try again tomorrow.')
        return self.v.pk.begin_assert('vault-import', {'machine': name, 'digest': o['digest']},
                                      hashlib.sha256(RQ.import_request(name, o['digest'])).digest())

    def finish(self, name, body):
        proof = self.v.pk.finish_assert(body.get('ceremony'), 'vault-import', body.get('credential_id'), body.get('response'))
        o = self.offer(name)
        if not o or proof['binding'] != {'machine': name, 'digest': o['digest']}:
            raise ValueError('The import changed while you were approving it. Start it again on the computer.')
        self._write(self.lanes_root / name / 'vault-import-approval.json',
                    {'batch': o['manifest']['batch'], 'digest': o['digest'], 'assertion': {'credential_id': body.get('credential_id'), 'response': body.get('response')}})
        self.v.log('import_approved', '%d logins for %s' % (len(o['manifest']['items']), ', '.join(sorted(o['manifest']['targets']))), machine=name, cred_id=proof['cred_id'])
        return {'message': 'Approved. %s now seals the %d logins and sends them sealed; this page shows when they are saved.' % (
            self.v.lanes.label({'name': name}), len(o['manifest']['items']))}

    def decline(self, name):
        o = self.offer(name)
        if not o:
            raise ValueError('No import is waiting from that computer.')
        self._write(self.lanes_root / name / 'vault-import-approval.json', {'batch': o['manifest']['batch'], 'digest': o['digest'], 'declined': True})
        self.v.log('import_declined', '%d logins' % len(o['manifest']['items']), machine=name)
        return {'message': 'Declined. Nothing was imported.'}

    # ---------------------------------------------------------------- saving what the computer sealed
    def ingest(self, name):
        """Saves every approved chunk the computer has sent. Safe to call any number of times (the Vault page polls it)."""
        o = self.offer(name)
        if not o or not o['approved']:
            return self.progress(name)
        m = o['manifest']
        items = {it['entry']: it for it in m['items']}
        keys = self.paired_keys()
        targets = set(m['targets'])
        if {k: sha(v) for k, v in keys.items()} != m['targets']:
            return self._saved(name, m, error='Your paired computers changed during the import. Start it again on the computer.')
        d = self.lanes_root / name / 'vault-import-sealed'
        done = set((self._read(self.lanes_root / name / 'vault-import-saved.json') or {}).get('entries') or [])
        errors = []
        for f in sorted(d.glob('%s-*.json' % m['batch'])) if d.is_dir() else []:
            c = self._read(f) or {}
            for row in c.get('items') or []:
                e = str((row or {}).get('entry') or '')
                if e in done:
                    continue
                it = items.get(e)
                sealed = (row or {}).get('sealed')
                try:
                    if not it:
                        raise ValueError('not in the approved batch')
                    if not isinstance(sealed, dict) or set(sealed) != targets:
                        raise ValueError('not sealed for exactly the approved computers')
                    for mach, blob in sealed.items():
                        check_blob(blob, e, mach, ('login',))
                    self._save(it, sealed, name)
                    done.add(e)
                except ValueError as err:
                    errors.append('%s: %s' % ((it or {}).get('site') or e[:8], err))
            try:
                f.unlink()
            except OSError:
                pass
        return self._saved(name, m, done=done, errors=errors)

    def _save(self, it, sealed, source):
        v = self.v
        with v.lock, v.db() as db:
            old = db.execute('SELECT id FROM entries WHERE site=?', (it['site'],)).fetchone()
            if old and not it.get('replace'):
                raise ValueError('already in the vault (not selected to replace)')
            if old:
                db.execute('DELETE FROM sealed WHERE entry=?', (old['id'],))
                db.execute('DELETE FROM entries WHERE id=?', (old['id'],))
            db.execute('INSERT INTO entries(id,site,label,origins,login_url,mode,created,updated,fails,locked,secret_names) VALUES(?,?,?,?,?,?,?,?,0,NULL,?)',
                       (it['entry'], it['site'], str(it.get('label') or it['site'])[:60], json.dumps(it['origins']), it['login_url'], 'stored',
                        v.now(), v.now(), '[]'))
            for mach, blob in sealed.items():
                db.execute('INSERT INTO sealed VALUES(?,?,?,?)', (it['entry'], mach, blob, sha(blob)))

    def _saved(self, name, m, done=(), errors=(), error=None):
        prev = self._read(self.lanes_root / name / 'vault-import-saved.json') or {}
        if prev.get('batch') == m['batch']:
            errors = list(prev.get('errors') or []) + [e for e in errors if e not in (prev.get('errors') or [])]
        rec = {'batch': m['batch'], 'entries': sorted(done), 'saved': len(done), 'total': len(m['items']), 'errors': list(errors)[:50],
               'error': error, 'finished': len(done) + len(errors) >= len(m['items']) or bool(error)}
        self._write(self.lanes_root / name / 'vault-import-saved.json', rec)
        if rec['finished'] and not prev.get('finished'):
            self.v.log('import_saved', '%d of %d saved, %d refused' % (len(done), len(m['items']), len(errors)), machine=name)
            self.publish_targets()
        return {k: rec[k] for k in ('saved', 'total', 'errors', 'error', 'finished')}

    def progress(self, name):
        rec = self._read(self.lanes_root / name / 'vault-import-saved.json') or {}
        o = self.offer(name)
        if not o or rec.get('batch') != o['manifest']['batch']:
            return {'saved': 0, 'total': len(o['manifest']['items']) if o else 0, 'errors': [], 'error': None, 'finished': False}
        return {k: rec.get(k) for k in ('saved', 'total', 'errors', 'error', 'finished')}

    # ---------------------------------------------------------------- copy to another computer
    def copy_plan(self, source, target):
        """Stored logins sealed for `source` and not for `target`: {entry: source's sealed copy}."""
        with self.v.db() as db:
            rows = db.execute("SELECT s.entry, s.blob FROM sealed s JOIN entries e ON e.id=s.entry WHERE s.machine=? AND e.mode='stored' "
                              "AND s.entry NOT IN (SELECT entry FROM sealed WHERE machine=?)", (source, target)).fetchall()
        return {r['entry']: r['blob'] for r in rows}

    def copy_options(self):
        keys = self.paired_keys()
        out = []
        for t in sorted(keys):
            best = None
            for s in sorted(keys):
                if s == t:
                    continue
                n = len(self.copy_plan(s, t))
                if n and (not best or n > best['count']):
                    best = {'source': s, 'source_label': self.v.lanes.label({'name': s}), 'target': t, 'target_label': self.v.lanes.label({'name': t}), 'count': n}
            if best:
                out.append(best)
        return out

    def _copy_request(self, source, target):
        keys = self.paired_keys()
        if source not in keys or target not in keys or source == target:
            raise ValueError('Both computers must be paired with the vault.')
        blobs = self.copy_plan(source, target)
        if not blobs:
            raise ValueError('Every login on %s is already on %s.' % (source, target))
        if len(blobs) > MAX_BATCH:
            blobs = dict(sorted(blobs.items())[:MAX_BATCH])
        digest = RQ.entries_digest(blobs)
        return blobs, keys[target], RQ.copy_request(source, target, sha(keys[target]), digest), digest

    # ---------------------------------------------------------------- 0.57.7: every paired computer holds every saved login
    def keep_proof(self, machine, public_key, approval):
        """The owner's pairing approval of a computer, kept for the other computers to check (see the module text)."""
        if not isinstance(approval, dict) or not isinstance(approval.get('assertion'), dict) or not isinstance(approval.get('fingerprint'), str):
            return
        with self.v.lock, self.v.db() as db:
            db.execute('INSERT OR REPLACE INTO proofs VALUES(?,?,?,?,?,?)', (machine, public_key, approval['fingerprint'], json.dumps(approval['assertion']),
                                                                              json.dumps(self.v.pk.public_keys()), self.v.now()))

    def proof_of(self, machine):
        """{'fingerprint','assertion','passkeys'} for a paired computer, or None. A computer paired before 0.57.7 has its approval
        in its lane folder (vault-approval.json) and was paired under the passkeys on file now, or it has none usable."""
        with self.v.db() as db:
            m = db.execute("SELECT public_key, fingerprint FROM machines WHERE name=? AND state='paired'", (machine,)).fetchone()
            r = db.execute('SELECT * FROM proofs WHERE machine=?', (machine,)).fetchone()
        if not m:
            return None
        if r and r['public_key'] == m['public_key'] and r['fingerprint'] == m['fingerprint']:
            try:
                return {'fingerprint': r['fingerprint'], 'assertion': json.loads(r['assertion']), 'passkeys': json.loads(r['passkeys'])}
            except ValueError:
                return None
        if self.v.current_fingerprint(machine, m['public_key']) != m['fingerprint']:
            return None                                  # paired under other passkeys than those on file: nothing to rebuild it from
        a = self._read(self.lanes_root / machine / 'vault-approval.json')
        if not isinstance(a, dict) or a.get('fingerprint') != m['fingerprint'] or not isinstance(a.get('assertion'), dict):
            return None
        self.keep_proof(machine, m['public_key'], a)
        return {'fingerprint': m['fingerprint'], 'assertion': a['assertion'], 'passkeys': self.v.pk.public_keys()}

    def revoke_key(self, machine, public_key):
        """A computer was removed (or paired again with a new key): its key is never sealed for again. Told to the online
        computers now, and to every computer with its next carry."""
        if not public_key:
            return
        with self.v.lock, self.v.db() as db:
            db.execute('INSERT OR REPLACE INTO revoked VALUES(?,?,?)', (sha(public_key), machine, self.v.now()))
            db.execute('DELETE FROM proofs WHERE machine=? AND public_key=?', (machine, public_key))
        self.v.run_async(self._tell_revoked)

    def revoked(self):
        with self.v.db() as db:
            return [r['key_sha'] for r in db.execute('SELECT key_sha FROM revoked ORDER BY at DESC LIMIT 500')]

    def _tell_revoked(self):
        gone = self.revoked()
        for name in self.paired_keys():
            if gone and self._worker(name) >= SHARE_FROM and (self.v.lanes.machine(name) or {}).get('online'):
                try:
                    self.v._job(name, {'action': 'revoke', 'revoked': gone}, timeout=20, grace=5)
                except Exception:
                    pass

    def _worker(self, name):
        try:
            return tuple(int(x) for x in re.findall(r'\d+', str((self.v.lanes.machine(name) or {}).get('version') or ''))[:3])
        except ValueError:
            return ()

    def share_plan(self, source, target, entries=None):
        """Saved logins (a stored password, or the addresses of an ask-every-time login) sealed for `source` and not for `target`:
        {entry: (source's sealed copy, kind)}. Site passkeys are not here: their key lives on the computer that made it."""
        with self.v.db() as db:
            rows = db.execute("SELECT s.entry, s.blob, e.mode FROM sealed s JOIN entries e ON e.id=s.entry WHERE s.machine=? AND e.mode IN ('stored','ask') "
                              "AND s.entry NOT IN (SELECT entry FROM sealed WHERE machine=?) ORDER BY s.entry", (source, target)).fetchall()
        return {r['entry']: (r['blob'], 'meta' if r['mode'] == 'ask' else 'login') for r in rows if entries is None or r['entry'] in entries}

    def share_gaps(self):
        """{computer: how many saved logins it lacks that another paired computer holds}."""
        keys = self.paired_keys()
        out = {}
        for t in keys:
            need = set()
            for s0 in keys:
                if s0 != t:
                    need |= set(self.share_plan(s0, t))
            if need:
                out[t] = len(need)
        return out

    def share(self, targets=None, entries=None, wait=50):
        """Carry what paired computers lack. targets: names (default: every paired computer); entries: entry ids (default: all).
        Returns {'copied': {computer: n}, 'why': {computer: (code, {words})}}: why names what is still missing there and the reason.
        One carry at a time; a second caller waits up to `wait` seconds (0: gives up at once)."""
        keys, copied, why = self.paired_keys(), {}, {}
        label = lambda n: self.v.lanes.noun(n)
        got = self._sharing.acquire(timeout=wait) if wait and wait > 0 else self._sharing.acquire(blocking=False)
        if not got:
            return {'copied': {}, 'why': {t: ('busy', {}) for t in (targets or [])}}
        try:
            order = list(self.v.lanes.machine_order())
            sources = sorted(keys, key=lambda n: (order.index(n) if n in order else len(order), n))
            for t in (targets if targets is not None else sorted(keys)):
                if t not in keys:
                    why[t] = ('not_paired', {'target': label(t)})
                    continue
                plans = {s0: self.share_plan(s0, t, entries) for s0 in sources if s0 != t}
                if not any(plans.values()):
                    continue
                proof = self.proof_of(t)
                if not proof:
                    why[t] = ('no_proof', {'target': label(t)})
                    continue
                holders = [s0 for s0 in sources if plans.get(s0)]
                for s0 in holders:
                    plan = {e: v for e, v in self.share_plan(s0, t, entries).items()}       # again: an earlier source may have covered some
                    if not plan:
                        continue
                    words = {'target': label(t), 'holders': label(s0)}
                    if not (self.v.lanes.machine(s0) or {}).get('online'):
                        why[t] = ('no_holder_online', {'target': label(t), 'holders': ' and '.join(label(h) for h in holders)})
                        continue
                    if self._worker(s0) < SHARE_FROM:
                        why[t] = ('holder_old', words)
                        continue
                    batch = dict(sorted(plan.items())[:MAX_BATCH])
                    out = self.v._job(s0, {'action': 'copy', 'source': s0, 'target': t, 'target_key': keys[t], 'blobs': {e: b for e, (b, _k) in batch.items()},
                                           'proof': proof, 'revoked': self.revoked()}, timeout=min(50, max(20, wait or 50)), grace=5)
                    if out is None:
                        why[t] = ('no_answer', words)
                        continue
                    if not out.get('ok'):
                        why[t] = ('refused', {**words, 'detail': str(out.get('detail') or out.get('error') or 'no reason given')[:160]})
                        self.v.log('share_refused', '%s -> %s: %s' % (s0, t, why[t][1]['detail']), machine=t)
                        continue
                    sealed, n = out.get('sealed') if isinstance(out.get('sealed'), dict) else {}, 0
                    with self.v.lock, self.v.db() as db:
                        if not db.execute("SELECT 1 FROM machines WHERE name=? AND state='paired' AND public_key=?", (t, keys[t])).fetchone():
                            break                                   # removed or paired again meanwhile: nothing is saved for the old key
                        for entry, blob in sealed.items():
                            if entry not in batch:
                                continue
                            try:
                                check_blob(blob, entry, t, (batch[entry][1],))
                            except ValueError:
                                continue
                            if db.execute('SELECT 1 FROM entries WHERE id=?', (entry,)).fetchone():
                                db.execute('INSERT OR REPLACE INTO sealed VALUES(?,?,?,?)', (entry, t, blob, sha(blob)))
                                n += 1
                    if n:
                        copied[t] = copied.get(t, 0) + n
                        self.v.log('shared', '%d login%s %s -> %s (paired computer)' % (n, '' if n == 1 else 's', s0, t), machine=t)
                if not any(self.share_plan(s0, t, entries) for s0 in sources if s0 != t):
                    why.pop(t, None)                                # nothing is missing there any more
        finally:
            self._sharing.release()
        return {'copied': copied, 'why': why}

    def share_soon(self, force=False):
        """Best effort, in the background: after a pairing (force), when the Vault page is read, after a sign-in carried one login.
        What could not be carried is tried again at most every ten minutes this way (a sign-in on that computer always tries)."""
        if not force and self.v.now() - self._soon_at < 600:
            return
        self._soon_at = self.v.now()
        def run():
            try:
                if self.share_gaps():
                    self.share(wait=0)
            except Exception:
                pass
        self.v.run_async(run)

    def why_text(self, why):
        code, words = why
        try:
            return SHARE_WHY.get(code, code) % {'target': 'computer', 'holders': 'other computer', 'detail': '', **(words or {})}
        except (KeyError, TypeError, ValueError):
            return str(code)

    # ---------------------------------------------------------------- 0.57.5: started from the Vault page (no terminal)
    def open_on(self, name, action):
        """Open the import page (import_open) or the pairing page (pair_open) on a computer: worker 1.8.1 opens it in that
        computer's own browser. Nothing is imported or paired here; the approval with the passkey stays the same."""
        if action not in ('import_open', 'pair_open') or not MACHINE.match(str(name or '')):
            raise ValueError('Not found.')
        m = self.v.lanes.machine(name)
        label = self.v.lanes.label({'name': name})
        if not m:
            raise ValueError('No computer named %s.' % name)
        if not m.get('online'):
            raise ValueError('%s is offline. Wake it and make sure it is online, then try again.' % label)
        if action == 'import_open' and name not in self.paired_keys():
            raise ValueError('%s is not paired with the vault yet. Pair it first (Pair on this page).' % label)
        out = self.v._job(name, {'action': action}, timeout=30, grace=10)
        if out is None:
            raise ValueError('%s: %s.' % (label, self.v.no_answer('computer')))
        if not out.get('ok'):
            err = str(out.get('error') or '')
            if 'unknown' in err:
                raise ValueError('%s has older browser software (worker %s). Run its installer again (the Mac package or the PC installer), then try again.' % (
                    label, str(m.get('version') or '?')[:20]))
            raise ValueError('%s could not open the page: %s' % (label, str(out.get('detail') or err or 'no reason given')[:200]))
        again = ' (it was already open; it came to the front)' if out.get('already') else ''
        if action == 'import_open':
            return {'message': 'A page opened on %s%s. Go to that computer: choose your export file there and tick the logins. '
                               'When this page shows the import and its code, compare it with the computer and approve.' % (label, again)}
        return {'message': 'A page opened on %s%s with a pairing code. When this page shows the same code, tap Same code: approve.' % (label, again)}

    def copy_begin(self, source, target):
        if not self.v.lanes.machine(source) or not self.v.lanes.machine(source).get('online'):
            raise ValueError('%s is offline. It opens its copies itself, so it must be on.' % self.v.lanes.label({'name': source}))
        blobs, key, req, digest = self._copy_request(source, target)
        return self.v.pk.begin_assert('vault-copy', {'source': source, 'target': target, 'digest': digest}, hashlib.sha256(req).digest())

    def copy_finish(self, source, target, body):
        proof = self.v.pk.finish_assert(body.get('ceremony'), 'vault-copy', body.get('credential_id'), body.get('response'))
        blobs, key, req, digest = self._copy_request(source, target)
        if proof['binding'] != {'source': source, 'target': target, 'digest': digest}:
            raise ValueError('The logins changed while you were approving. Press Copy again.')
        out = self.v._job(source, {'action': 'copy', 'source': source, 'target': target, 'target_key': key, 'blobs': blobs,
                                   'assertion': {'credential_id': body.get('credential_id'), 'response': body.get('response')}}, timeout=50, grace=5)
        if out is None:
            raise ValueError('%s did not answer. Make sure it is on and online, then press Copy again.' % self.v.lanes.label({'name': source}))
        if not out.get('ok'):
            raise ValueError('%s refused the copy: %s' % (self.v.lanes.label({'name': source}), out.get('detail') or out.get('error') or 'no reason given'))
        sealed = out.get('sealed') if isinstance(out.get('sealed'), dict) else {}
        n = 0
        with self.v.lock, self.v.db() as db:
            for entry, blob in sealed.items():
                if entry not in blobs:
                    continue
                check_blob(blob, entry, target, ('login',))
                db.execute('INSERT OR REPLACE INTO sealed VALUES(?,?,?,?)', (entry, target, blob, sha(blob)))
                n += 1
        self.v.log('copied', '%d logins %s -> %s' % (n, source, target), machine=target, cred_id=proof['cred_id'])
        return {'message': 'Copied %d login%s to %s.' % (n, '' if n == 1 else 's', self.v.lanes.label({'name': target})), 'copied': n}
