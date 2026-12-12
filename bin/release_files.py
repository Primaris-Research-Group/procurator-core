#!/usr/bin/env python3
"""Signed release files (0.57.4, plan A5): what a new server installs instead of a git checkout.

    python3 bin/release_files.py keygen ~/Procurator-release/keys           once; prints the public key to put in bin/install.sh
    python3 bin/release_files.py build  --src TREE --out DIST --version 0.57.4 [--channel stable|beta]
    python3 bin/release_files.py sign   --key ~/Procurator-release/keys/release-ed25519.pem --dir DIST
    python3 bin/release_files.py verify --pub BASE64 --dir DIST [--extract-to DIR]

A release is four files:
    procurator-<version>.tgz     the tree, byte-identical when built twice from the same files (sorted, fixed times and owners)
    MANIFEST.sha256              every file in the archive and its SHA-256
    RELEASE.json                 version, channel, the archive's and the manifest's SHA-256, component versions
    RELEASE.json.sig             Ed25519 signature of RELEASE.json, by the release key (kept off every server, on the owner's Mac)

The installer (bin/install.sh --release URL) downloads them, checks the signature with the public key written into install.sh,
then the archive's hash, then, after unpacking, every file against the manifest. Any mismatch stops the install with nothing
changed. Files that never ship: .git, state, secrets, .env, caches, personal/, test reports.
"""
import base64
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path

EXCLUDE_DIRS = {'.git', 'state', 'secrets', 'auth-profiles', 'personal', '__pycache__', 'node_modules', '.pytest_cache', 'procurator-test-reports', '_xfer', '_to_delete'}
EXCLUDE_FILES = re.compile(r'(^|/)(\.env|\.DS_Store|.*\.sqlite3|.*\.pyc|.*\.key|.*\.pem|.*\.tmp|.*\.before-.*)$')
VERSION = re.compile(r'\d+\.\d+\.\d+(-[a-z0-9.]+)?')
EPOCH = 1_767_225_600            # fixed file time inside the archive (2026-01-01 UTC), so two builds are identical


class ReleaseError(ValueError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def files_of(src):
    src = Path(src)
    out = []
    for root, dirs, names in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
        for n in sorted(names):
            p = Path(root) / n
            rel = p.relative_to(src).as_posix()
            if p.is_symlink() or EXCLUDE_FILES.search(rel):
                continue
            out.append(rel)
    return sorted(out)


def components(src):
    src = Path(src)
    def grab(path, pattern):
        try:
            m = re.search(pattern, (src / path).read_text(errors='replace'))
            return m.group(1) if m else None
        except OSError:
            return None
    return {k: v for k, v in {
        'web': grab('integrations/web-plugin/package.json', r'"version"\s*:\s*"([^"]+)"'),
        'mail': grab('integrations/mail-plugin/package.json', r'"version"\s*:\s*"([^"]+)"'),
        'voice': grab('integrations/voice-plugin/package.json', r'"version"\s*:\s*"([^"]+)"'),
        'browser_worker': grab('integrations/browser-worker/browser_worker.py', r"VERSION = '([0-9.]+)'"),
        'openclaw_image': grab('.env.example', r'OPENCLAW_IMAGE=(\S+)') or grab('config.bootstrap.json', r'"image"\s*:\s*"([^"]+)"'),
    }.items() if v}


def build(src, out, version, channel='stable'):
    if not VERSION.fullmatch(version or ''):
        raise ReleaseError('The version is like 0.57.4.')
    if channel not in ('stable', 'beta'):
        raise ReleaseError('The channel is stable or beta.')
    src, out = Path(src), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    names = files_of(src)
    if not names:
        raise ReleaseError('Nothing to release in %s.' % src)
    manifest, raw = [], io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w', format=tarfile.PAX_FORMAT) as tar:
        for rel in names:
            data = (src / rel).read_bytes()
            manifest.append('%s  %s' % (sha256(data), rel))
            info = tarfile.TarInfo('procurator/' + rel)
            info.size, info.mtime, info.uid, info.gid, info.uname, info.gname = len(data), EPOCH, 0, 0, 'root', 'root'
            info.mode = 0o755 if os.access(src / rel, os.X_OK) else 0o644
            tar.addfile(info, io.BytesIO(data))
    gz = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=gz, mtime=0, compresslevel=9) as g:
        g.write(raw.getvalue())
    tgz = 'procurator-%s.tgz' % version
    (out / tgz).write_bytes(gz.getvalue())
    man = ('\n'.join(manifest) + '\n').encode()
    (out / 'MANIFEST.sha256').write_bytes(man)
    rel = {'product': 'PROCURATOR', 'publisher': 'Primaris Research Group', 'version': version, 'channel': channel, 'archive': tgz,
           'archive_sha256': sha256(gz.getvalue()), 'manifest_sha256': sha256(man), 'files': len(names), 'components': components(src)}
    (out / 'RELEASE.json').write_bytes((json.dumps(rel, indent=1, sort_keys=True) + '\n').encode())
    return rel


def keygen(out):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    pem = out / 'release-ed25519.pem'
    if pem.exists():
        raise ReleaseError('%s exists; a new key would make every installer\'s copy of the old public key useless.' % pem)
    k = Ed25519PrivateKey.generate()
    pem.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    os.chmod(pem, 0o600)
    return public_b64(k)


def public_b64(private_key):
    from cryptography.hazmat.primitives import serialization
    return base64.b64encode(private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def sign(key_pem, d):
    from cryptography.hazmat.primitives import serialization
    k = serialization.load_pem_private_key(Path(key_pem).read_bytes(), password=None)
    d = Path(d)
    sig = k.sign((d / 'RELEASE.json').read_bytes())
    (d / 'RELEASE.json.sig').write_bytes(base64.b64encode(sig) + b'\n')
    return public_b64(k)


def verify(pub_b64, d, extract_to=None):
    """Returns RELEASE.json as a dict, or raises ReleaseError naming the first thing that does not match."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    d = Path(d)
    try:
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64, validate=True))
    except Exception:
        raise ReleaseError('The release public key in this installer is not a valid Ed25519 key.') from None
    try:
        body = (d / 'RELEASE.json').read_bytes()
        sig = base64.b64decode((d / 'RELEASE.json.sig').read_bytes().strip(), validate=True)
    except (OSError, ValueError):
        raise ReleaseError('RELEASE.json or its signature is missing or unreadable.') from None
    try:
        pub.verify(sig, body)
    except InvalidSignature:
        raise ReleaseError('The release signature does not match the release key. Nothing was installed.') from None
    rel = json.loads(body)
    archive = d / rel['archive']
    if '/' in rel['archive'] or not archive.exists() or sha256(archive.read_bytes()) != rel['archive_sha256']:
        raise ReleaseError('The archive is missing or differs from the signed release. Nothing was installed.')
    man = (d / 'MANIFEST.sha256').read_bytes()
    if sha256(man) != rel['manifest_sha256']:
        raise ReleaseError('MANIFEST.sha256 differs from the signed release. Nothing was installed.')
    expect = {}
    for line in man.decode().splitlines():
        h, _, name = line.partition('  ')
        expect[name] = h
    seen = set()
    with tarfile.open(archive, 'r:gz') as tar:
        for m in tar.getmembers():
            name = m.name[len('procurator/'):] if m.name.startswith('procurator/') else None
            if not name or not m.isfile() or name.startswith('/') or '..' in Path(name).parts:
                raise ReleaseError('The archive holds an unexpected entry (%s). Nothing was installed.' % m.name[:80])
            data = tar.extractfile(m).read()
            if expect.get(name) != sha256(data):
                raise ReleaseError('%s differs from the manifest. Nothing was installed.' % name)
            seen.add(name)
            if extract_to:
                p = Path(extract_to) / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                os.chmod(p, m.mode & 0o755)
    if seen != set(expect):
        raise ReleaseError('The archive and the manifest list different files. Nothing was installed.')
    return rel


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description='PROCURATOR signed release files')
    sub = ap.add_subparsers(dest='cmd', required=True)
    k = sub.add_parser('keygen'); k.add_argument('dir')
    b = sub.add_parser('build'); b.add_argument('--src', required=True); b.add_argument('--out', required=True); b.add_argument('--version', required=True); b.add_argument('--channel', default='stable')
    s = sub.add_parser('sign'); s.add_argument('--key', required=True); s.add_argument('--dir', required=True)
    v = sub.add_parser('verify'); v.add_argument('--pub', required=True); v.add_argument('--dir', required=True); v.add_argument('--extract-to')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'keygen':
            print('Release key written (keep it off every server). Put this line in bin/install.sh:\nRELEASE_PUBKEY="%s"' % keygen(a.dir))
        elif a.cmd == 'build':
            r = build(a.src, a.out, a.version, a.channel)
            print('%s: %d files, archive %s…' % (r['archive'], r['files'], r['archive_sha256'][:16]))
        elif a.cmd == 'sign':
            print('Signed. Public key: %s' % sign(a.key, a.dir))
        elif a.cmd == 'verify':
            r = verify(a.pub, a.dir, a.extract_to)
            print('VERIFIED: PROCURATOR %s (%s), %d files' % (r['version'], r['channel'], r['files']))
    except ReleaseError as e:
        print('STOP: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
