#!/usr/bin/env python3
"""Register a home computer's browser on this server, from the server's own console (0.57.0).

    sudo procurator machine add NAME 'ssh-ed25519 AAAA…'     the browser installer on the Mac or PC prints this line
    sudo procurator machine list
    sudo procurator machine remove NAME

Before 0.57.0 a computer was registered from an admin's computer (bin/setup-builder.sh --enroll-browser), which needs root SSH to
the server and a checkout there. A member's server often has neither: on the first member install (Dec 3) the lines below were
typed by hand in the provider's web console. This command does the same four things and nothing else:

  1. puts the relay (integrations/builder/build-relay.py) in <install dir>/bin/ and checks that in browser mode it answers a
     hello and refuses a shell command and a build command;
  2. creates the lanes folder the web broker reads (/var/lib/procurator-web/lanes, root only);
  3. adds ONE line to root's authorized_keys: the computer's key, restricted to that relay in browser mode for that name (no
     shell, no forwarding). Every other line is kept as it is, and the file is copied first;
  4. waits up to two minutes for the computer's first check-in and prints it.

Unlike setup-builder.sh this does not refuse when authorized_keys holds no ordinary login key: it runs on the server itself, it
only adds or replaces its own line, and a member's server reached through the provider's console legitimately has none.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTH = Path(os.environ.get('PROCURATOR_AUTHORIZED_KEYS', '/root/.ssh/authorized_keys'))
LANES = Path(os.environ.get('PROCURATOR_LANES_DIR', '/var/lib/procurator-web/lanes'))
NAME = re.compile(r'[a-z0-9-]{1,20}')
PUB = re.compile(r'ssh-ed25519 [A-Za-z0-9+/=]{60,80}')
TAG = ' procurator-browser-'


class MachineError(ValueError):
    pass


def clean_name(name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise MachineError('The machine name is lowercase letters, digits or - (for example: mac, home, pc-2).')
    return name


def clean_key(pub):
    """The key type and the key, without the comment the installer prints after them."""
    parts = str(pub or '').split()
    line = ' '.join(parts[:2])
    if not PUB.fullmatch(line):
        raise MachineError("That is not an ed25519 public key line. Paste the whole line the browser installer printed: 'ssh-ed25519 AAAA…'")
    return line


def key_line(name, pub, relay):
    return 'restrict,command="/usr/bin/python3 %s --browser %s" %s%s%s' % (relay, name, pub, TAG, name)


def _write(path, lines):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text('\n'.join(lines) + '\n' if lines else '')
    os.chmod(tmp, 0o600)
    try:
        st = os.stat(path)
        os.chown(tmp, st.st_uid, st.st_gid)
    except OSError:
        pass
    os.replace(tmp, path)


def add_key(auth, name, pub, relay, now=time.strftime):
    """Adds or replaces this machine's line. Returns 'added', 'replaced' or 'unchanged'. Every other line is kept."""
    name, pub = clean_name(name), clean_key(pub)
    auth = Path(auth)
    lines = auth.read_text().splitlines() if auth.exists() else []
    tag = TAG + name
    others = [l for l in lines if not l.rstrip().endswith(tag)]
    line = key_line(name, pub, relay)
    if line in lines and len(lines) - len(others) == 1:
        return 'unchanged'
    if auth.exists():
        shutil.copy2(auth, auth.with_name(auth.name + '.before-machine-' + now('%Y%m%d-%H%M%S')))
    _write(auth, others + [line])
    return 'replaced' if len(others) != len(lines) else 'added'


def remove_key(auth, name, now=time.strftime):
    name = clean_name(name)
    auth = Path(auth)
    if not auth.exists():
        return False
    lines = auth.read_text().splitlines()
    keep = [l for l in lines if not l.rstrip().endswith(TAG + name)]
    if len(keep) == len(lines):
        return False
    shutil.copy2(auth, auth.with_name(auth.name + '.before-machine-removal-' + now('%Y%m%d-%H%M%S')))
    _write(auth, keep)
    return True


def registered(auth):
    """[(name, fingerprint-ish end of the key)] for every browser machine line."""
    out = []
    try:
        lines = Path(auth).read_text().splitlines()
    except OSError:
        return out
    for l in lines:
        m = re.search(r'(ssh-ed25519 [A-Za-z0-9+/=]+)' + re.escape(TAG) + r'([a-z0-9-]{1,20})\s*$', l)
        if m:
            out.append((m.group(2), m.group(1)[-12:]))
    return out


def check_in(lanes, name, now=time.time):
    """What the machine reported at its last check-in, or None."""
    try:
        b = json.loads((Path(lanes) / name / 'hello.json').read_text())
        return {'label': b.get('label') or name, 'seconds': max(0, int(now() - b['seen_at'] / 1000)), 'chrome': b.get('chrome') or 'Chrome ?',
                'worker': b.get('worker') or b.get('version') or '', 'profiles': [p.get('name') for p in b.get('profiles') or []]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def install_relay(root=ROOT):
    src, dst = Path(root) / 'integrations' / 'builder' / 'build-relay.py', Path(root) / 'bin' / 'build-relay.py'
    if not src.exists():
        raise MachineError('The relay is missing from this install (%s). Run the installer again to restore it.' % src)
    if not dst.exists() or dst.read_bytes() != src.read_bytes():
        shutil.copyfile(src, dst)
    os.chmod(dst, 0o755)
    return dst


def self_test(relay, name):
    """In browser mode the relay answers a hello and refuses anything that is not a browser command."""
    with tempfile.TemporaryDirectory() as t:
        env = dict(os.environ, PROCURATOR_LANES_DIR=str(Path(t) / 'lanes'))

        def run(command, data=None):
            feed = {'input': data} if data is not None else {'stdin': subprocess.DEVNULL}
            return subprocess.run([sys.executable, str(relay), '--browser', name], env=dict(env, SSH_ORIGINAL_COMMAND=command),
                                  capture_output=True, text=True, timeout=30, **feed)
        hello = run('bhello', '{}')
        ok = hello.returncode == 0 and '"ok":true' in hello.stdout.replace(' ', '')
        return ok and run('id').returncode != 0 and run('pull').returncode != 0


def register(name, pub, root=ROOT, auth=None, lanes=None):
    """0.57.4: the four steps of `machine add` without the wait, for the root applier (a computer joined by code from the
    dashboard). Returns 'added', 'replaced' or 'unchanged'; raises MachineError."""
    name, pub = clean_name(name), clean_key(pub)
    relay = install_relay(root)
    if not self_test(relay, name):
        raise MachineError('The relay self-test failed, so nothing was registered. Run the installer again on the server.')
    lanes = Path(lanes or LANES)
    lanes.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(lanes, 0o700)
    return add_key(auth or AUTH, name, pub, relay)


def say_check_in(name, c):
    return '%s checked in %d s ago · %s · profiles: %s' % (c['label'], c['seconds'], c['chrome'], ', '.join(p for p in c['profiles'] if p) or 'none yet')


def main(argv=None, out=print, sleep=time.sleep):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else 'help'
    try:
        if cmd == 'list':
            rows = registered(AUTH)
            if not rows:
                out('No home computer is registered on this server yet. On the Mac or PC, run its browser installer; it prints the line to paste here.')
                return 0
            for name, tail in rows:
                c = check_in(LANES, name)
                out('%-12s key …%s   %s' % (name, tail, say_check_in(name, c) if c else 'no check-in yet'))
            return 0
        if cmd in ('add', 'remove') and hasattr(os, 'geteuid') and os.geteuid() != 0 and 'PROCURATOR_AUTHORIZED_KEYS' not in os.environ:
            out('Run as root: sudo procurator machine %s …' % cmd)
            return 1
        if cmd == 'add' and len(argv) >= 3:
            name, pub = clean_name(argv[1]), clean_key(' '.join(argv[2:]))
            relay = install_relay()
            if not self_test(relay, name):
                out('The relay self-test failed, so nothing was registered. Run the installer again, then retry.')
                return 1
            LANES.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(LANES, 0o700)
            how = add_key(AUTH, name, pub, relay)
            out({'added': 'Registered "%s": its key can only fetch browser jobs for that name (no shell).',
                 'replaced': 'Replaced the key for "%s" (the old one no longer works).',
                 'unchanged': '"%s" was already registered with this key.'}[how] % name)
            out('Waiting for %s to check in (up to 2 minutes)…' % name)
            for _ in range(24):
                c = check_in(LANES, name)
                if c and c['seconds'] < 300:
                    w = 'pc' if name == 'home' else name
                    out('  ' + say_check_in(name, c))
                    out('Done. In Telegram: /weblane shows it; /homesignin SITE %s then /homeready SITE %s signs a site in on that computer.' % (w, w))
                    return 0
                sleep(5)
            out('  No check-in yet. On that computer run:  python3 ~/Procurator/browser/browser_worker.py check')
            return 0
        if cmd == 'remove' and len(argv) == 2:
            name = clean_name(argv[1])
            gone = remove_key(AUTH, name)
            try:
                (LANES / name / 'hello.json').unlink()
            except OSError:
                pass
            out(('Removed "%s": its key no longer works here.' if gone else 'No computer named "%s" is registered here.') % name)
            return 0
    except MachineError as e:
        out(str(e))
        return 1
    out(__doc__.split('\n\n')[0].strip() + "\n\n    sudo procurator machine add NAME 'ssh-ed25519 AAAA…'\n    sudo procurator machine list\n    sudo procurator machine remove NAME")
    return 0 if cmd in ('help', '-h', '--help') else 2


if __name__ == '__main__':
    sys.exit(main())
