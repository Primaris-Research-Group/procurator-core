#!/usr/bin/env python3
"""Register a home computer's browser, or a PROCURATOR-X code builder, on this server, from the server's own console (0.57.0;
builders 0.58.6).

    sudo procurator machine add NAME 'ssh-ed25519 AAAA…'             the browser installer on the Mac or PC prints this line
    sudo procurator machine add NAME 'ssh-ed25519 AAAA…' --builder   the PROCURATOR-X workbench box (or WSL builder) installer
                                                                     prints this line
    sudo procurator machine list
    sudo procurator machine remove NAME [--builder]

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

--builder (0.58.6). Before 0.58.6 a PROCURATOR-X builder was registered only with bin/setup-builder.sh --enroll, run from a
procurator-core checkout on a computer with root SSH to the server: the owner's own setup, which a new user does not have. With
--builder the same command does for a builder what setup-builder.sh's --enroll does, on the server itself:

  1. the relay, as above, checked in BUILDER mode: a hello is answered, and a shell command and a browser command are refused;
  2. the build folder the gateway shares with the relay (<install dir>/state/procurator-build and its queue, cancel, claims,
     reports and builders folders), owned like the assistant's other state folders;
  3. ONE line in root's authorized_keys, byte for byte the line setup-builder.sh writes, ending in procurator-builder-NAME: the
     key can only run the relay in builder mode for that name (no shell, no forwarding). A browser line of the same name is a
     different line and is left alone;
  4. waits up to two minutes for the builder's first check-in (state/procurator-build/builders/NAME.json) and prints it.

The relay finds the build folder at /opt/procurator/state/procurator-build (the installer's default install dir). On a server
installed elsewhere --builder stops before changing anything, rather than register a builder whose work the gateway would never see.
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
MODES = ('browser', 'builder')
BUILD = ROOT / 'state' / 'procurator-build'
RELAY_BUILD = '/opt/procurator/state/procurator-build'          # build-relay.py's own default (the key line cannot pass an environment)
BUILD_SUBDIRS = ('queue', 'cancel', 'claims', 'reports', 'builders')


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


def tag(name, mode='browser'):
    if mode not in MODES:
        raise MachineError('A machine is a browser or a builder.')
    return ' procurator-%s-%s' % (mode, name)


def key_line(name, pub, relay, mode='browser'):
    return 'restrict,command="/usr/bin/python3 %s --%s %s" %s%s' % (relay, mode, name, pub, tag(name, mode))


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


def add_key(auth, name, pub, relay, now=time.strftime, mode='browser'):
    """Adds or replaces this machine's line (of this mode). Returns 'added', 'replaced' or 'unchanged'. Every other line is kept."""
    name, pub = clean_name(name), clean_key(pub)
    auth = Path(auth)
    lines = auth.read_text().splitlines() if auth.exists() else []
    end = tag(name, mode)
    others = [l for l in lines if not l.rstrip().endswith(end)]
    line = key_line(name, pub, relay, mode)
    if line in lines and len(lines) - len(others) == 1:
        return 'unchanged'
    if auth.exists():
        shutil.copy2(auth, auth.with_name(auth.name + '.before-machine-' + now('%Y%m%d-%H%M%S')))
    _write(auth, others + [line])
    return 'replaced' if len(others) != len(lines) else 'added'


def remove_key(auth, name, now=time.strftime, mode='browser'):
    name = clean_name(name)
    end = tag(name, mode)
    auth = Path(auth)
    if not auth.exists():
        return False
    lines = auth.read_text().splitlines()
    keep = [l for l in lines if not l.rstrip().endswith(end)]
    if len(keep) == len(lines):
        return False
    shutil.copy2(auth, auth.with_name(auth.name + '.before-machine-removal-' + now('%Y%m%d-%H%M%S')))
    _write(auth, keep)
    return True


def registered(auth, mode='browser'):
    """[(name, fingerprint-ish end of the key)] for every machine line of this mode (browser lines by default)."""
    out = []
    try:
        lines = Path(auth).read_text().splitlines()
    except OSError:
        return out
    if mode not in MODES:
        raise MachineError('A machine is a browser or a builder.')
    for l in lines:
        m = re.search(r'(ssh-ed25519 [A-Za-z0-9+/=]+) procurator-' + mode + r'-([a-z0-9-]{1,20})\s*$', l)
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


def builder_check_in(build, name, now=time.time):
    """What a builder reported at its last hello (build-relay.py writes builders/NAME.json), or None."""
    try:
        b = json.loads((Path(build) / 'builders' / (name + '.json')).read_text())
        agents = [a for a, on in sorted((b.get('agents') or {}).items()) if on]
        return {'label': b.get('label') or name, 'seconds': max(0, int(now() - b['seen_at'] / 1000)), 'worker': b.get('version') or '',
                'repos': list(b.get('repos') or []), 'agents': agents}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def say_builder(c):
    return '%s checked in %d s ago · worker %s · agents: %s · repos: %s' % (
        c['label'], c['seconds'], c['worker'] or '?', ', '.join(c['agents']) or 'none', ', '.join(c['repos']) or 'none allowed yet')


def build_folder(build=None, relay_default=None):
    """The build folder the relay will use, made if missing, owned like the assistant's other state folders. Refuses (before any
    change) when this install's folder is not the one the relay reads: the key line cannot tell the relay another place."""
    build = Path(build or BUILD)
    relay_default = relay_default or RELAY_BUILD
    if os.path.realpath(build) != os.path.realpath(relay_default):
        raise MachineError('Builders need PROCURATOR installed in /opt/procurator (the installer\'s default); this install is in %s. '
                           'Nothing was registered.' % build.parent.parent)
    state = build.parent
    if not state.is_dir():
        raise MachineError('No state folder at %s. Run the installer again, then retry.' % state)
    ref = state / 'procurator-voice'
    st = os.stat(ref if ref.is_dir() else state)
    # As setup-builder.sh's `install -d -o U -g G -m 700`: made if missing, and an existing folder (one the relay made as root
    # before this ran, for example) is given back to the assistant's user, so the gateway can queue builds in it.
    for d in [build] + [build / s for s in BUILD_SUBDIRS]:
        if not d.is_dir():
            d.mkdir(mode=0o700)
        os.chmod(d, 0o700)
        try:
            os.chown(d, st.st_uid, st.st_gid)
        except OSError:
            pass
    return build


def install_relay(root=ROOT):
    src, dst = Path(root) / 'integrations' / 'builder' / 'build-relay.py', Path(root) / 'bin' / 'build-relay.py'
    if not src.exists():
        raise MachineError('The relay is missing from this install (%s). Run the installer again to restore it.' % src)
    if not dst.exists() or dst.read_bytes() != src.read_bytes():
        shutil.copyfile(src, dst)
    os.chmod(dst, 0o755)
    return dst


def self_test(relay, name, mode='browser'):
    """In browser mode the relay answers a hello and refuses anything that is not a browser command. In builder mode (0.58.6) it
    answers a build hello and refuses a shell command and a browser command. Both run in a throwaway folder."""
    tag(name, mode)
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / 'state').mkdir()
        env = dict(os.environ, PROCURATOR_LANES_DIR=str(Path(t) / 'lanes'), PROCURATOR_BUILD_DIR=str(Path(t) / 'state' / 'procurator-build'))

        def run(command, data=None):
            feed = {'input': data} if data is not None else {'stdin': subprocess.DEVNULL}
            return subprocess.run([sys.executable, str(relay), '--' + mode, name], env=dict(env, SSH_ORIGINAL_COMMAND=command),
                                  capture_output=True, text=True, timeout=30, **feed)
        if mode == 'builder':
            hello = run('hello', '{"repos":["a/b"]}')
            ok = hello.returncode == 0 and '"ok":true' in hello.stdout.replace(' ', '')
            return ok and run('id').returncode != 0 and run('bhello', '{}').returncode != 0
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


def add_builder(name, pub, out, sleep):
    """`machine add NAME KEY --builder`: the relay checked in builder mode, the build folder, one restricted line, the wait."""
    build = build_folder(BUILD)
    relay = install_relay()
    if not self_test(relay, name, 'builder'):
        out('The relay self-test (builder mode) failed, so nothing was registered. Run the installer again, then retry.')
        return 1
    how = add_key(AUTH, name, pub, relay, mode='builder')
    out({'added': 'Registered builder "%s": its key can only run the build relay as that builder (no shell, no forwarding).',
         'replaced': 'Replaced the key for builder "%s" (the old one no longer works).',
         'unchanged': 'Builder "%s" was already registered with this key.'}[how] % name)
    if not (ROOT / 'integrations' / 'web' / 'addons' / 'x.json').exists():
        out('Note: PROCURATOR-X is not installed on this server yet. The builder can check in, but Builds appear only after '
            'install-x.sh (see the procurator-x README).')
    out('Waiting for %s to check in (it retries every 30 s; up to 2 minutes)…' % name)
    for _ in range(24):
        c = builder_check_in(build, name)
        if c and c['seconds'] < 300:
            out('  ' + say_builder(c))
            out('Done. Next, on the builder: give it your Claude plan and a GitHub token, then allow a repository '
                '(its installer listed the commands under "What you do next").')
            return 0
        sleep(5)
    out('  No check-in yet. On the builder run its check:  sudo -u procurator -H python3 /home/procurator/Procurator/builder/worker.py check'
        '   (a Windows builder, inside Ubuntu: python3 ~/Procurator/builder/worker.py check)')
    return 0


def main(argv=None, out=print, sleep=time.sleep):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else 'help'
    try:
        builder = '--builder' in argv[1:]
        argv = [a for a in argv if a != '--builder']
        if cmd == 'list':
            rows, builders = registered(AUTH), registered(AUTH, 'builder')
            if not rows and not builders:
                out('No home computer is registered on this server yet (and no builder). On the Mac or PC, run its browser installer; '
                    'it prints the line to paste here. A PROCURATOR-X workbench box: its installer prints its line, ending in --builder.')
                return 0
            for name, tail in rows:
                c = check_in(LANES, name)
                out('%-12s key …%s   %s' % (name, tail, say_check_in(name, c) if c else 'no check-in yet'))
            for name, tail in builders:
                c = builder_check_in(BUILD, name)
                out('%-12s key …%s   builder · %s' % (name, tail, say_builder(c) if c else 'no check-in yet'))
            return 0
        if cmd in ('add', 'remove') and hasattr(os, 'geteuid') and os.geteuid() != 0 and 'PROCURATOR_AUTHORIZED_KEYS' not in os.environ:
            out('Run as root: sudo procurator machine %s …' % cmd)
            return 1
        if cmd == 'add' and len(argv) >= 3 and builder:
            return add_builder(clean_name(argv[1]), clean_key(' '.join(argv[2:])), out, sleep)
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
        if cmd == 'remove' and len(argv) == 2 and builder:
            name = clean_name(argv[1])
            gone = remove_key(AUTH, name, mode='builder')
            try:
                (BUILD / 'builders' / (name + '.json')).unlink()
            except OSError:
                pass
            out(('Removed builder "%s": its key no longer works here.' if gone else 'No builder named "%s" is registered here.') % name)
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
    out(__doc__.split('\n\n')[0].strip() + "\n\n    sudo procurator machine add NAME 'ssh-ed25519 AAAA…'\n"
        "    sudo procurator machine add NAME 'ssh-ed25519 AAAA…' --builder\n    sudo procurator machine list\n"
        "    sudo procurator machine remove NAME [--builder]")
    return 0 if cmd in ('help', '-h', '--help') else 2


if __name__ == '__main__':
    sys.exit(main())
