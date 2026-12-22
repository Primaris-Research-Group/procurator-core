"""Moving passwords into the vault from another password manager (0.57.4, plan Track C, route A: at a paired computer).

The person exports their passwords from Chrome, Apple Passwords, Firefox, 1Password, Bitwarden, LastPass, Dashlane, Proton Pass,
NordPass, Keeper, KeePassXC or a FIDO credential-exchange file, and picks the file here. This module:

  1. reads the file IN MEMORY on this computer (it is never copied, uploaded or logged);
  2. turns each login into a vault row: short site name, the https address it may be typed on, the sign-in page, whether it has a
     user name; and flags what cannot or should not be imported (no web address, an app-only entry, not https, a never-browsed
     site such as a bank, no password, already in the vault, a second login for the same site);
  3. builds the batch MANIFEST (site names and addresses, never a password) bound to the exact machines it will be sealed for;
  4. after the owner's ONE passkey approval, checked here against the passkeys this computer pinned at pairing, seals each login
     for each paired computer with the vault's own scheme (ECDH P-256, HKDF-SHA-256, AES-256-GCM; the same as the phone page),
     and hands over sealed data only.

Authenticator (one-time code) keys found in an export are counted and NOT imported: PROCURATOR does not type authenticator codes
yet, and a secret it cannot use is better left where it is. Passkeys are not in password exports; they are listed by name only.
"""
import csv
import io
import json
import os
import re
import secrets
import time
import urllib.parse
import zipfile

import vault_machine as VM

MAX_FILE = 25 * 1024 * 1024
MAX_ROWS = 5000
MAX_BATCH = 1000
SITE = re.compile(r'^[a-z0-9][a-z0-9-]{1,29}$')
TWO_LEVEL = {'co.uk', 'org.uk', 'ac.uk', 'gov.uk', 'com.au', 'net.au', 'org.au', 'co.nz', 'co.jp', 'com.br', 'com.mx', 'com.ec', 'co.in',
             'com.ar', 'com.co', 'co.za', 'com.sg', 'com.tr', 'co.kr', 'com.cn', 'com.hk', 'com.tw'}
TR = lambda line: line      # 1.9.2: browser_worker.tr, when this computer's language is Spanish
FLAG_WORDS = {'no_url': 'no web address', 'app_only': 'app-only entry', 'not_https': 'not https', 'never': 'never-browsed site (bank, payments)',
              'no_password': 'no password', 'existing': 'already in the vault', 'second_login': 'another login for this site',
              'bad_site': 'no usable web address'}
BLOCKING = {'no_url', 'app_only', 'not_https', 'never', 'no_password', 'bad_site'}


class ImportError_(ValueError):
    pass


# ------------------------------------------------------------------------------------------------------------------ reading
def _csv_rows(text):
    text = text.lstrip('﻿')
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    if len(rows) > MAX_ROWS + 1:
        raise ImportError_('The file has more than %d rows.' % MAX_ROWS)
    return rows


def _get(row, idx, *names):
    for n in names:
        i = idx.get(n)
        if i is not None and i < len(row) and row[i].strip():
            return row[i].strip()
    return ''


# Header words (lowercased) that identify each export. The first that matches wins, so a narrower set comes first.
CSV_FORMATS = [
    ('bitwarden', {'login_uri', 'login_username', 'login_password'}),
    ('onepassword', {'title', 'url', 'username', 'password', 'otpauth', 'favorite'}),
    ('apple', {'title', 'url', 'username', 'password', 'otpauth'}),
    ('dashlane', {'username', 'title', 'password', 'url', 'otpsecret'}),
    ('lastpass', {'url', 'username', 'password', 'totp', 'extra', 'name', 'grouping'}),
    ('protonpass', {'type', 'name', 'url', 'email', 'username', 'password', 'totp', 'vault'}),
    ('nordpass', {'name', 'url', 'additional_urls', 'username', 'password'}),
    ('firefox', {'url', 'username', 'password', 'httprealm', 'formactionorigin'}),
    ('keepassxc', {'group', 'title', 'username', 'password', 'url', 'totp'}),
    ('chrome', {'name', 'url', 'username', 'password'}),
]


def _from_csv(text):
    rows = _csv_rows(text)
    if not rows:
        raise ImportError_('The file is empty.')
    head = [h.strip().lower() for h in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    fmt = next((name for name, need in CSV_FORMATS if need <= set(head)), None)
    if fmt is None:
        # Keeper writes no header: Folder, Title, Login, Password, Website Address, Notes, ...
        if len(rows[0]) >= 5 and re.match(r'^https?://', rows[0][4].strip() or ''):
            return 'keeper', [{'title': r[1], 'url': r[4], 'username': r[2], 'password': r[3], 'totp': ''} for r in rows if len(r) >= 5]
        if {'url', 'password'} <= set(head) and ({'username'} & set(head) or {'login'} & set(head)):
            fmt = 'generic'
        else:
            raise ImportError_('This file is not an export PROCURATOR knows. Export as CSV from your password manager, or map the columns on the page.')
    out = []
    for r in rows[1:]:
        if not any(c.strip() for c in r):
            continue
        if fmt == 'bitwarden':
            if _get(r, idx, 'type') not in ('', 'login'):
                continue
            out.append({'title': _get(r, idx, 'name'), 'url': _get(r, idx, 'login_uri').split(',')[0], 'username': _get(r, idx, 'login_username'),
                        'password': _get(r, idx, 'login_password'), 'totp': _get(r, idx, 'login_totp')})
        elif fmt == 'protonpass':
            if _get(r, idx, 'type') not in ('', 'login'):
                continue
            out.append({'title': _get(r, idx, 'name'), 'url': _get(r, idx, 'url').split(',')[0], 'username': _get(r, idx, 'username', 'email'),
                        'password': _get(r, idx, 'password'), 'totp': _get(r, idx, 'totp')})
        else:
            out.append({'title': _get(r, idx, 'title', 'name'), 'url': _get(r, idx, 'url', 'login_uri', 'website address'),
                        'username': _get(r, idx, 'username', 'login', 'login_username', 'email'), 'password': _get(r, idx, 'password', 'login_password'),
                        'totp': _get(r, idx, 'otpauth', 'totp', 'otpsecret', 'login_totp')})
    return fmt, out


def _from_bitwarden_json(d):
    out = []
    for it in d.get('items') or []:
        lg = it.get('login') if isinstance(it, dict) else None
        if not isinstance(lg, dict):
            continue
        uris = [u.get('uri') for u in lg.get('uris') or [] if isinstance(u, dict) and u.get('uri')]
        out.append({'title': it.get('name') or '', 'url': (uris or [''])[0], 'username': lg.get('username') or '', 'password': lg.get('password') or '',
                    'totp': lg.get('totp') or ''})
    return out


def _field(v):
    return (v.get('value') if isinstance(v, dict) else v) or ''


def _from_cxf(d):
    """FIDO Credential Exchange Format: accounts[].items[].credentials[] of type basic-auth / totp / passkey."""
    out, passkeys = [], []
    for acct in d.get('accounts') or []:
        for it in (acct or {}).get('items') or []:
            creds = (it or {}).get('credentials') or []
            basic = next((c for c in creds if isinstance(c, dict) and c.get('type') == 'basic-auth'), None)
            totp = next((c for c in creds if isinstance(c, dict) and c.get('type') == 'totp'), None)
            for c in creds:
                if isinstance(c, dict) and c.get('type') == 'passkey':
                    passkeys.append(str(c.get('rpId') or it.get('title') or '')[:80])
            if basic:
                urls = basic.get('urls') or [s.get('url') for s in (it.get('scope') or {}).get('urls', []) if isinstance(s, dict)] or (it.get('scope') or {}).get('urls') or []
                out.append({'title': it.get('title') or '', 'url': (urls or [''])[0] if isinstance((urls or [''])[0], str) else '',
                            'username': _field(basic.get('username')), 'password': _field(basic.get('password')), 'totp': _field((totp or {}).get('secret'))})
    return out, passkeys


def read_export(data, name=''):
    """(format, logins, passkey_names). `data` is the file's bytes; nothing is written anywhere."""
    if len(data) > MAX_FILE:
        raise ImportError_('The file is larger than 25 MB.')
    passkeys = []
    if data[:2] == b'PK':                                       # 1Password 1PUX (a zip with export.data)
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                d = json.loads(z.read('export.data'))
        except (KeyError, zipfile.BadZipFile, ValueError):
            raise ImportError_('This zip file is not a 1Password export (.1pux).')
        out = []
        for acct in d.get('accounts') or []:
            for v in acct.get('vaults') or []:
                for it in v.get('items') or []:
                    ov, det = it.get('overview') or {}, it.get('details') or {}
                    fields = {f.get('designation'): f.get('value') for f in det.get('loginFields') or [] if isinstance(f, dict)}
                    out.append({'title': ov.get('title') or '', 'url': ov.get('url') or '', 'username': fields.get('username') or '',
                                'password': fields.get('password') or det.get('password') or '', 'totp': ''})
        return 'onepassword_1pux', out, passkeys
    text = None
    for enc in ('utf-8-sig', 'utf-16'):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ImportError_('The file is not text (UTF-8 or UTF-16).')
    s = text.lstrip('﻿').lstrip()
    if s.startswith('{'):
        try:
            d = json.loads(s)
        except ValueError:
            raise ImportError_('The file looks like JSON but is not valid JSON.')
        if isinstance(d, dict) and d.get('encrypted'):
            raise ImportError_('That export is encrypted. Export it again without a password (unencrypted), and delete it after.')
        if isinstance(d, dict) and 'items' in d:
            return 'bitwarden_json', _from_bitwarden_json(d), passkeys
        if isinstance(d, dict) and 'accounts' in d:
            out, passkeys = _from_cxf(d)
            return 'cxf', out, passkeys
        raise ImportError_('This JSON file is not an export PROCURATOR knows.')
    fmt, out = _from_csv(text)
    return fmt, out, passkeys


# ------------------------------------------------------------------------------------------------------------------ rows
def host_of(url):
    try:
        return (urllib.parse.urlsplit(url).hostname or '').lower().rstrip('.')
    except ValueError:
        return ''


def registrable(host):
    labels = [l for l in host.split('.') if l]
    n = 3 if len(labels) >= 3 and '.'.join(labels[-2:]) in TWO_LEVEL else 2
    return '.'.join(labels[-n:])


def site_of(host):
    """A short vault name for a host: accounts.google.com -> google, www.bbc.co.uk -> bbc."""
    labels = [l for l in host.split('.') if l]
    if len(labels) < 2 or all(l.isdigit() for l in labels):
        return ''
    base = labels[-3] if '.'.join(labels[-2:]) in TWO_LEVEL and len(labels) >= 3 else labels[-2]
    s = re.sub(r'[^a-z0-9-]+', '-', base.lower()).strip('-')[:30]
    if len(s) < 2:
        s = (s + '-site')[:30]
    return s if SITE.match(s) else ''


def rows_of(logins, never=lambda url: False, existing=()):
    """Every login as a review row (no password in it). Returns rows in file order with n, flags, importable and default."""
    existing = set(existing)
    rows, first, owner = [], {}, {}            # owner: site name -> the registrable domain that took it first
    for n, lg in enumerate(logins):
        url = str(lg.get('url') or '').strip()
        flags = []
        if not url:
            flags.append('no_url')
        elif not re.match(r'^[a-z][a-z0-9+.-]*://', url, re.I):
            url = 'https://' + url if re.match(r'^[a-z0-9.-]+\.[a-z]{2,}(/|$)', url, re.I) else url
        if url:
            scheme = url.split(':', 1)[0].lower()
            if scheme not in ('http', 'https'):
                flags.append('app_only')
            elif scheme == 'http':
                flags.append('not_https')
        origin = VM.origin_of(url) if url and not flags else None
        host = host_of(url) if origin else ''
        site = site_of(host) if host else ''
        if site and owner.setdefault(site, registrable(host)) != registrable(host):
            # example.com took "example"; example.net becomes "example-net" (a different company may own it)
            alt = re.sub(r'[^a-z0-9-]+', '-', (site + '-' + registrable(host).split('.', 1)[1]).lower())[:30].strip('-')
            site = alt if SITE.match(alt) and owner.setdefault(alt, registrable(host)) == registrable(host) else ''
        if url and not flags and not site:
            flags.append('bad_site')
        if origin and never(url):
            flags.append('never')
        if not str(lg.get('password') or ''):
            flags.append('no_password')
        if site and site in existing:
            flags.append('existing')
        if site and not (set(flags) & BLOCKING):
            if site in first:
                flags.append('second_login')
            else:
                first[site] = n
        path = urllib.parse.urlsplit(url).path if origin else ''
        login_url = (origin + (path if path and len(path) <= 300 else '/')) if origin else ''
        importable = not (set(flags) & BLOCKING)
        rows.append({'n': n, 'site': site, 'label': (str(lg.get('title') or '') or host)[:60], 'host': host, 'origins': [origin] if origin else [],
                     'login_url': login_url, 'user': bool(str(lg.get('username') or '').strip()), 'totp': bool(str(lg.get('totp') or '').strip()),
                     'flags': flags, 'importable': importable, 'default': importable and not ({'existing', 'second_login'} & set(flags))})
    return rows


def summary(rows, passkeys=()):
    c = {'total': len(rows), 'importable': sum(r['importable'] for r in rows), 'selected': sum(r['default'] for r in rows),
         'authenticator_keys': sum(r['totp'] for r in rows), 'passkeys': len(passkeys)}
    for k in FLAG_WORDS:
        c[k] = sum(k in r['flags'] for r in rows)
    return c


# ------------------------------------------------------------------------------------------------------------------ batch
def manifest(machine, rows, chosen, targets, now=time.time):
    """The text the owner approves (through its hash). chosen: row numbers. targets: {machine: public key}."""
    picked = [r for r in rows if r['n'] in set(chosen) and r['importable']]
    if not picked:
        raise ImportError_('Nothing is selected to import.')
    if len(picked) > MAX_BATCH:
        raise ImportError_('At most %d logins in one import; import the rest in a second batch.' % MAX_BATCH)
    sites = [r['site'] for r in picked]
    if len(sites) != len(set(sites)):
        raise ImportError_('Two selected logins are for the same site; the vault keeps one login per site. Untick one.')
    if not targets:
        raise ImportError_('No computer is paired with the vault.')
    items = [{'entry': secrets.token_hex(8), 'n': r['n'], 'site': r['site'], 'label': r['label'], 'origins': r['origins'], 'login_url': r['login_url'],
              'user': r['user'], 'replace': 'existing' in r['flags']} for r in picked]
    m = {'v': 1, 'purpose': 'procurator-vault-import', 'machine': machine, 'batch': secrets.token_hex(8), 'at': int(now()),
         'targets': {k: VM.sha(v) for k, v in sorted(targets.items())}, 'items': [{k: v for k, v in i.items() if k != 'n'} for i in items]}
    return VM.canon(m).decode(), items


def import_request(machine, digest):
    return VM.canon({'v': 1, 'purpose': 'procurator-vault-import', 'machine': machine, 'digest': digest})


def copy_request(source, target, target_key_sha, entries_digest):
    return VM.canon({'v': 1, 'purpose': 'procurator-vault-copy', 'source': source, 'target': target, 'key': target_key_sha, 'entries': entries_digest})


def entries_digest(blobs):
    """blobs: {entry: sealed text}; the digest the owner's copy approval binds."""
    return VM.sha(VM.canon(sorted((e, VM.sha(b)) for e, b in blobs.items())))


def seal(machine_key, aad, data):
    """The vault's sealing, as the phone page does it (dashboard_vault.py `seal`)."""
    ec, hashes, serialization, AESGCM, HKDF = VM.crypto()
    mk = VM.unb64u(machine_key)
    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), mk)
    eph = ec.generate_private_key(ec.SECP256R1())
    eph_raw = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    k = HKDF(algorithm=hashes.SHA256(), length=32, salt=eph_raw + mk, info=VM.INFO).derive(eph.exchange(ec.ECDH(), peer))
    iv = os.urandom(12)
    ct = AESGCM(k).encrypt(iv, json.dumps(data, separators=(',', ':')).encode(), VM.canon(aad))
    return json.dumps({'v': 1, 'eph': VM.b64u(eph_raw), 'iv': VM.b64u(iv), 'ct': VM.b64u(ct), 'aad': aad}, separators=(',', ':'))


def seal_items(items, logins, targets):
    """{entry: {machine: sealed}} for the approved items. logins: the parsed file (indexed by n)."""
    out = {}
    for it in items:
        lg = logins[it['n']]
        user = str(lg.get('username') or '').strip()
        data = {'v': 1, 'site': it['site'], 'origins': it['origins'], 'login_url': it['login_url'], 'username': user, 'password': str(lg.get('password') or '')}
        if not user:
            data['no_user'] = True
        out[it['entry']] = {m: seal(key, {'v': 1, 'kind': 'login', 'entry': it['entry'], 'machine': m}, data) for m, key in sorted(targets.items())}
    return out


def chunks(sealed, size=100):
    keys = list(sealed)
    for i in range(0, len(keys), size):
        yield [{'entry': e, 'sealed': sealed[e]} for e in keys[i:i + size]]


def copy_job(m, job):
    """Droplet job 'copy': open this computer's sealed logins and seal them for another paired computer. Answers with sealed data
    for the target only; nothing readable leaves this function. This computer decides by itself whether the target may have them:
      * 'assertion' (0.57.4): the owner approved this very copy with a passkey (these entries, that key), or
      * 'proof' (1.8.2, web 0.57.7: "any saved login on any of my computers"): the owner PAIRED the target. The proof is the target's
        own pairing approval: the owner's passkey signature over the target's name and the fingerprint of its key. It is checked
        here against the passkeys THIS computer was paired with, and the fingerprint is worked out here from the key the logins
        would be sealed for. So a computer the owner never paired cannot be named, whatever the server says; and a computer the
        owner removed from the vault is refused once this computer has heard of the removal ('revoked', kept in its state)."""
    try:
        st = m.state()
        source, target, key, blobs = m.name(), str(job.get('target') or ''), str(job.get('target_key') or ''), job.get('blobs')
        if not st or not source:
            return {'ok': False, 'error': 'not_paired'}
        gone = [x for x in (job.get('revoked') or []) if isinstance(x, str) and re.fullmatch(r'[a-f0-9]{64}', x)][:500] if isinstance(job.get('revoked'), list) else []
        if gone:
            st = m.revoke(gone)
        if job.get('source') != source or not re.fullmatch(r'[a-z0-9-]{1,20}', target) or target == source or not re.fullmatch(r'[A-Za-z0-9_-]{80,100}', key):
            return {'ok': False, 'error': 'bad_job'}
        if not isinstance(blobs, dict) or not 1 <= len(blobs) <= MAX_BATCH:
            return {'ok': False, 'error': 'bad_job'}
        kinds = ('login',)
        if job.get('proof') is not None:
            proof = job.get('proof')
            keys = proof.get('passkeys') if isinstance(proof, dict) else None
            if (not isinstance(keys, list) or not 1 <= len(keys) <= 20 or not all(isinstance(p, dict) and isinstance(p.get('cred_id'), str) and isinstance(p.get('public_key'), str)
                                                                                   and len(p['cred_id']) <= 1400 and len(p['public_key']) <= 2000 for p in keys)):
                return {'ok': False, 'error': 'bad_job'}
            if VM.sha(key) in (st.get('revoked') or []):
                raise VM.VaultError('that computer was removed from the vault; pair it again')
            fp = VM.fingerprint(target, key, st['origin'], keys)
            if fp != proof.get('fingerprint'):
                raise VM.VaultError('the pairing approval is not for that computer and key')
            m._verify(proof.get('assertion'), VM.challenge_of(VM.pair_request(target, fp)), st['passkeys'], st['origin'])
            kinds = ('login', 'meta')
        else:
            req = copy_request(source, target, VM.sha(key), entries_digest(blobs))
            m._verify(job.get('assertion'), VM.challenge_of(req), st['passkeys'], st['origin'])
        out = {}
        for entry, blob in blobs.items():
            data, kind = m.open_sealed(blob, entry, kinds)
            out[entry] = seal(key, {'v': 1, 'kind': kind, 'entry': entry, 'machine': target}, data)
            data = None
        return {'ok': True, 'sealed': out}
    except VM.VaultError as e:
        return {'ok': False, 'error': 'refused', 'detail': str(e)[:200]}


def revoke_job(m, job):
    """Droplet job 'revoke' (1.8.2): the owner removed a computer from the vault (or paired it again with a new key). Its key is
    remembered here and never sealed for again. Forgetting needs no approval: it can only take away."""
    gone = [x for x in (job.get('revoked') or []) if isinstance(x, str) and re.fullmatch(r'[a-f0-9]{64}', x)][:500] if isinstance(job.get('revoked'), list) else []
    if not m.state() or not m.name():
        return {'ok': False, 'error': 'not_paired'}
    return {'ok': True, 'revoked': len(m.revoke(gone).get('revoked') or [])}


def run_import(m, relay_call, data, never=lambda url: False, choose=None, say=print, wait=time.sleep, timeout_s=600):
    """The whole import at this computer. relay_call(command, data) talks to the droplet. choose(rows, summary) -> row numbers
    (the review page; None takes the default selection). Returns a result dict. The file's passwords live only in this call."""
    st, machine = m.state(), m.name()
    if not st or not machine:
        raise ImportError_('This computer is not paired with the vault. Run vault-pair first.')
    first = relay_call('vimport', {})
    targets = first.get('targets') or {}
    if machine not in targets:
        raise ImportError_('The server does not list this computer as paired. Open the dashboard Vault page once, or run vault-pair again.')
    fmt, logins, passkeys = read_export(data)
    rows = rows_of(logins, never=never, existing=first.get('existing') or [])
    summ = summary(rows, passkeys)
    chosen = choose(rows, summ) if choose else [r['n'] for r in rows if r['default']]
    if chosen is None:
        return {'ok': False, 'stopped': True, 'summary': summ}
    text, items = manifest(machine, rows, chosen, targets)
    digest, batch = VM.sha(text), json.loads(text)['batch']
    relay_call('vimport', {'manifest': text})
    say(TR('Import of %d login%s prepared (%s file). Code: %s') % (len(items), '' if len(items) == 1 else 's', fmt, VM.show(digest)))
    say(TR('On your phone, open the dashboard > Vault. If it shows the same code, tap Approve (Face ID).'))
    deadline, approval = time.monotonic() + timeout_s, None
    while time.monotonic() < deadline:
        got = relay_call('vimported', {})
        a = got.get('approval')
        if isinstance(a, dict) and a.get('batch') == batch:
            approval = a
            break
        wait(3)
    if not approval:
        return {'ok': False, 'reason': 'no_approval', 'summary': summ}
    if approval.get('declined'):
        return {'ok': False, 'declined': True, 'summary': summ}
    if approval.get('digest') != digest:
        raise ImportError_('The dashboard approved a different import. Nothing was sealed.')
    m._verify(approval.get('assertion'), VM.challenge_of(import_request(machine, digest)), st['passkeys'], st['origin'])
    sealed = seal_items(items, logins, targets)
    logins = data = None
    parts = list(chunks(sealed))
    for k, ch in enumerate(parts):
        relay_call('vimport_put', {'batch': batch, 'chunk': k, 'items': ch, 'last': k == len(parts) - 1})
    say(TR('Sealed and sent. Waiting for the dashboard to save them (keep the Vault page open on your phone)…'))
    saved, deadline = None, time.monotonic() + 180
    while time.monotonic() < deadline:
        s = (relay_call('vimported', {}) or {}).get('saved')
        if isinstance(s, dict) and s.get('finished'):
            saved = s
            break
        wait(3)
    return {'ok': True, 'sent': len(items), 'saved': saved, 'summary': summ}
