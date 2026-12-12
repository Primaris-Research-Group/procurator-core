#!/usr/bin/env python3
"""The household admin's SSH access to this server (0.57.4, plan A4 / smooth-install S6).

    sudo procurator admin-key add 'ssh-ed25519 AAAA… label'     adds or replaces the admin key with that label
    sudo procurator admin-key list
    sudo procurator admin-key remove LABEL

On a household box the admin (the person who made the droplet) holds root here, and the member is told so on the setup page.
These lines are ordinary root login keys, tagged ` procurator-admin-<label>` so this command can find its own lines again.
Every other line of authorized_keys (the provider's keys, computers' relay lines) is kept as it is, and the file is copied first.
"""
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import machine as M

TAG = ' procurator-admin-'
LABEL = re.compile(r'[a-z0-9-]{1,30}')


def clean_label(label):
    label = re.sub(r'[^a-z0-9-]+', '-', str(label or 'admin').lower()).strip('-')[:30] or 'admin'
    if not LABEL.fullmatch(label):
        raise M.MachineError('The label is lowercase letters, digits or -.')
    return label


def add(auth, pub_line, now=time.strftime):
    parts = str(pub_line or '').split()
    key = M.clean_key(' '.join(parts[:2]))
    label = clean_label(' '.join(parts[2:]) if len(parts) > 2 else 'admin')
    auth = Path(auth)
    lines = auth.read_text().splitlines() if auth.exists() else []
    others = [l for l in lines if not l.rstrip().endswith(TAG + label)]
    line = key + TAG + label
    if line in lines and len(lines) - len(others) == 1:
        return label, 'unchanged'
    if auth.exists():
        shutil.copy2(auth, auth.with_name(auth.name + '.before-admin-key-' + now('%Y%m%d-%H%M%S')))
    M._write(auth, others + [line])
    return label, ('replaced' if len(others) != len(lines) else 'added')


def remove(auth, label, now=time.strftime):
    label = clean_label(label)
    auth = Path(auth)
    if not auth.exists():
        return False
    lines = auth.read_text().splitlines()
    keep = [l for l in lines if not l.rstrip().endswith(TAG + label)]
    if len(keep) == len(lines):
        return False
    if not any(l.strip() and not l.startswith('#') and 'procurator-browser-' not in l for l in keep):
        raise M.MachineError('That is the last login key on this server; removing it would leave only the provider\'s web console. Add another first.')
    shutil.copy2(auth, auth.with_name(auth.name + '.before-admin-key-removal-' + now('%Y%m%d-%H%M%S')))
    M._write(auth, keep)
    return True


def listed(auth):
    out = []
    try:
        lines = Path(auth).read_text().splitlines()
    except OSError:
        return out
    for l in lines:
        if not l.strip() or l.startswith('#') or 'procurator-browser-' in l or 'build-relay.py' in l:
            continue
        m = re.search(re.escape(TAG) + r'([a-z0-9-]{1,30})\s*$', l)
        key = next((p for p in l.split() if len(p) > 40), '')
        out.append((m.group(1) if m else (l.split()[-1] if len(l.split()) > 2 else 'key'), key[-12:], bool(m)))
    return out


def main(argv):
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__.split('\n\n')[1])
        return 0
    import os
    if os.geteuid() != 0:
        print('Run as root: sudo procurator admin-key …')
        return 1
    try:
        if argv[0] == 'add' and len(argv) == 2:
            label, how = add(M.AUTH, argv[1])
            print('Admin key "%s" %s. It logs in as root on this server.' % (label, how))
        elif argv[0] == 'list':
            rows = listed(M.AUTH)
            print('\n'.join('%-30s …%s%s' % (l, k, '' if ours else '   (not added by this command)') for l, k, ours in rows) or 'No login keys besides the computers\' relay lines.')
        elif argv[0] == 'remove' and len(argv) == 2:
            print('Removed.' if remove(M.AUTH, argv[1]) else 'No admin key with that label.')
        else:
            print('Use: procurator admin-key add \'ssh-ed25519 AAAA… label\' | list | remove LABEL')
            return 2
    except M.MachineError as e:
        print('STOP: %s' % e)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
