"""bin/machine.py (0.57.0): `sudo procurator machine add | list | remove`, registering a home computer from the server's console."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('machine', ROOT / 'bin' / 'machine.py')
mc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mc)

KEY = 'ssh-ed25519 ' + 'A' * 68
KEY2 = 'ssh-ed25519 ' + 'B' * 68
LOGIN = 'ssh-ed25519 ' + 'C' * 68 + ' admin@laptop'
RELAY = '/opt/procurator/bin/build-relay.py'
STAMP = lambda fmt: '20261209-120000'


class KeyFileTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.auth = Path(self.td.name) / '.ssh' / 'authorized_keys'

    def test_names_and_keys_are_checked(self):
        for bad in ('Mac', 'my mac', '', 'x' * 21, 'a;b'):
            with self.assertRaises(mc.MachineError):
                mc.clean_name(bad)
        self.assertEqual(mc.clean_key(KEY + ' procurator-browser-mac'), KEY, 'the comment the installer prints is dropped')
        for bad in ('ssh-rsa AAAA', 'ssh-ed25519 short', '', KEY.replace('A', '$', 1)):
            with self.assertRaises(mc.MachineError):
                mc.clean_key(bad)

    def test_add_on_a_server_with_no_keys_at_all(self):
        """A member's server reached only through the provider's console has no authorized_keys. The command still works: it
        creates the file, private, with its one restricted line."""
        self.assertEqual(mc.add_key(self.auth, 'mac', KEY, RELAY, now=STAMP), 'added')
        self.assertEqual(self.auth.read_text(), 'restrict,command="/usr/bin/python3 %s --browser mac" %s procurator-browser-mac\n' % (RELAY, KEY))
        self.assertEqual(os.stat(self.auth).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.auth.parent).st_mode & 0o777, 0o700)

    def test_other_lines_are_kept_and_the_file_is_copied_first(self):
        self.auth.parent.mkdir(parents=True)
        self.auth.write_text('# admins\n' + LOGIN + '\n')
        self.assertEqual(mc.add_key(self.auth, 'mac', KEY, RELAY, now=STAMP), 'added')
        self.assertEqual(mc.add_key(self.auth, 'home', KEY2, RELAY, now=STAMP), 'added')
        lines = self.auth.read_text().splitlines()
        self.assertEqual(lines[:2], ['# admins', LOGIN])
        self.assertEqual(len(lines), 4)
        self.assertTrue(self.auth.with_name('authorized_keys.before-machine-20261209-120000').exists())
        self.assertEqual(mc.add_key(self.auth, 'mac', KEY, RELAY, now=STAMP), 'unchanged', 'the same key twice changes nothing')
        self.assertEqual(mc.add_key(self.auth, 'mac', KEY2, RELAY, now=STAMP), 'replaced')
        lines = self.auth.read_text().splitlines()
        self.assertEqual(len(lines), 4, 'one line per machine')
        self.assertEqual(sum(1 for l in lines if l.endswith(' procurator-browser-mac')), 1)
        self.assertNotIn(KEY, self.auth.read_text(), 'the replaced key no longer works')
        self.assertEqual(sorted(n for n, _ in mc.registered(self.auth)), ['home', 'mac'])

    def test_remove(self):
        self.auth.parent.mkdir(parents=True)
        self.auth.write_text(LOGIN + '\n')
        mc.add_key(self.auth, 'mac', KEY, RELAY, now=STAMP)
        self.assertTrue(mc.remove_key(self.auth, 'mac', now=STAMP))
        self.assertEqual(self.auth.read_text(), LOGIN + '\n')
        self.assertFalse(mc.remove_key(self.auth, 'mac', now=STAMP))
        self.assertFalse(mc.remove_key(self.auth, 'pc', now=STAMP))
        # a builder's line or a machine whose name merely starts the same is not this machine's line
        self.auth.write_text(LOGIN + '\nrestrict,command="x" ' + KEY + ' procurator-browser-mac-2\nrestrict,command="y" ' + KEY2 + ' procurator-builder-mac\n')
        self.assertFalse(mc.remove_key(self.auth, 'mac', now=STAMP))

    def test_the_line_restricts_the_key_to_the_relay_for_that_name(self):
        line = mc.key_line('home', KEY, RELAY)
        self.assertTrue(line.startswith('restrict,command="/usr/bin/python3 /opt/procurator/bin/build-relay.py --browser home" ssh-ed25519 '))
        self.assertTrue(line.endswith(' procurator-browser-home'))


class RelayAndCommandTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        t = Path(self.td.name)
        self.saved = (mc.AUTH, mc.LANES, mc.ROOT)
        mc.AUTH, mc.LANES = t / 'ssh' / 'authorized_keys', t / 'lanes'
        self.addCleanup(lambda: [setattr(mc, k, v) for k, v in zip(('AUTH', 'LANES', 'ROOT'), self.saved)])
        os.environ['PROCURATOR_AUTHORIZED_KEYS'] = str(mc.AUTH)        # lets the test run as any user
        self.addCleanup(os.environ.pop, 'PROCURATOR_AUTHORIZED_KEYS', None)
        box = t / 'install'
        (box / 'integrations' / 'builder').mkdir(parents=True)
        (box / 'bin').mkdir()
        (box / 'integrations' / 'builder' / 'build-relay.py').write_bytes((ROOT / 'integrations' / 'builder' / 'build-relay.py').read_bytes())
        real = mc.install_relay
        mc.install_relay = lambda root=None: real(box)
        self.addCleanup(setattr, mc, 'install_relay', real)
        self.box, self.out = box, []

    def run_cmd(self, *argv):
        return mc.main(list(argv), out=self.out.append, sleep=lambda s: None)

    def test_the_shipped_relay_passes_the_self_test(self):
        relay = ROOT / 'integrations' / 'builder' / 'build-relay.py'
        self.assertTrue(mc.self_test(relay, 'mac'), 'hello answered; a shell command and a build command refused')

    def test_add_waits_for_the_check_in_then_list_and_remove(self):
        (mc.LANES / 'mac').mkdir(parents=True)
        (mc.LANES / 'mac' / 'hello.json').write_text(json.dumps({'label': 'Alex Mac', 'seen_at': time.time() * 1000 - 4000, 'chrome': 'Chrome 143',
                                                                 'profiles': [{'name': 'outlook'}]}))
        self.assertEqual(self.run_cmd('add', 'mac', KEY, 'procurator-browser-mac'), 0)
        text = '\n'.join(self.out)
        self.assertIn('Registered "mac"', text)
        self.assertRegex(text, r'Alex Mac checked in \d+ s ago · Chrome 143 · profiles: outlook')
        self.assertIn('/homesignin SITE mac', text)
        self.assertTrue((self.box / 'bin' / 'build-relay.py').exists())
        self.assertIn('%s --browser mac' % (self.box / 'bin' / 'build-relay.py'), mc.AUTH.read_text())
        self.assertEqual(os.stat(mc.LANES).st_mode & 0o777, 0o700)
        del self.out[:]
        self.assertEqual(self.run_cmd('list'), 0)
        self.assertRegex(self.out[0], r'^mac\s+key …A{12}\s+Alex Mac checked in')
        del self.out[:]
        self.assertEqual(self.run_cmd('remove', 'mac'), 0)
        self.assertIn('Removed "mac"', self.out[0])
        self.assertFalse((mc.LANES / 'mac' / 'hello.json').exists())
        self.assertEqual(mc.registered(mc.AUTH), [])

    def test_a_machine_that_never_checks_in_is_still_registered_and_told_what_to_run(self):
        self.assertEqual(self.run_cmd('add', 'home', KEY), 0)
        text = '\n'.join(self.out)
        self.assertIn('No check-in yet', text)
        self.assertIn('browser_worker.py check', text)
        self.assertEqual([n for n, _ in mc.registered(mc.AUTH)], ['home'])

    def test_bad_input_changes_nothing(self):
        self.assertEqual(self.run_cmd('add', 'My Mac', KEY), 1)
        self.assertEqual(self.run_cmd('add', 'mac', 'ssh-rsa AAAA'), 1)
        self.assertFalse(mc.AUTH.exists())
        self.assertEqual(self.run_cmd('frobnicate'), 2)
        self.assertEqual(self.run_cmd('help'), 0)
        self.assertEqual(self.run_cmd('list'), 0)
        self.assertIn('No home computer is registered', self.out[-1])


class BuilderTests(unittest.TestCase):
    """0.58.6 (installer plan I2): `sudo procurator machine add NAME KEY --builder` registers a PROCURATOR-X builder from the
    server's own console, writing the same restricted line as bin/setup-builder.sh --enroll."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        t = Path(self.td.name)
        names = ('AUTH', 'LANES', 'ROOT', 'BUILD', 'RELAY_BUILD')
        self.saved = tuple(getattr(mc, k) for k in names)
        self.addCleanup(lambda: [setattr(mc, k, v) for k, v in zip(names, self.saved)])
        box = t / 'install'
        (box / 'integrations' / 'builder').mkdir(parents=True)
        (box / 'bin').mkdir()
        (box / 'state' / 'procurator-voice').mkdir(parents=True)
        (box / 'integrations' / 'builder' / 'build-relay.py').write_bytes((ROOT / 'integrations' / 'builder' / 'build-relay.py').read_bytes())
        mc.AUTH, mc.LANES, mc.ROOT = t / 'ssh' / 'authorized_keys', t / 'lanes', box
        mc.BUILD = box / 'state' / 'procurator-build'
        mc.RELAY_BUILD = str(mc.BUILD)                                  # this test's install stands where the relay looks
        os.environ['PROCURATOR_AUTHORIZED_KEYS'] = str(mc.AUTH)
        self.addCleanup(os.environ.pop, 'PROCURATOR_AUTHORIZED_KEYS', None)
        real = mc.install_relay
        mc.install_relay = lambda root=None: real(box)
        self.addCleanup(setattr, mc, 'install_relay', real)
        self.box, self.out = box, []

    def run_cmd(self, *argv):
        return mc.main(list(argv), out=self.out.append, sleep=lambda s: None)

    def checked_in(self, name, **extra):
        d = mc.BUILD / 'builders'
        d.mkdir(parents=True, exist_ok=True)
        (d / (name + '.json')).write_text(json.dumps(dict({'name': name, 'label': 'Workbench', 'seen_at': time.time() * 1000 - 3000,
                                                            'version': '1.8.1', 'repos': ['alex/fixture'], 'agents': {'claude': True, 'codex': False}}, **extra)))

    def test_the_builder_line_is_byte_for_byte_the_one_setup_builder_writes(self):
        src = (ROOT / 'bin' / 'setup-builder.sh').read_text()
        m = re.search(r"""line='(restrict,command="/usr/bin/python3 /opt/procurator/bin/build-relay\.py --%s %s" %s%s)'%\(mode,name,pub,tag\)""", src)
        self.assertIsNotNone(m, 'setup-builder.sh still writes its line from this template')
        theirs = m.group(1) % ('builder', 'workbench', KEY, ' procurator-builder-workbench')
        self.assertEqual(mc.key_line('workbench', KEY, '/opt/procurator/bin/build-relay.py', 'builder'), theirs)
        self.assertEqual(mc.key_line('mac', KEY, RELAY), 'restrict,command="/usr/bin/python3 %s --browser mac" %s procurator-browser-mac' % (RELAY, KEY),
                         'the browser line is unchanged')
        with self.assertRaises(mc.MachineError):
            mc.key_line('mac', KEY, RELAY, 'shell')

    def test_relay_default_is_where_machine_py_prepares_the_folder(self):
        src = (ROOT / 'integrations' / 'builder' / 'build-relay.py').read_text()
        m = re.search(r"^STATE = os\.environ\.get\('PROCURATOR_BUILD_DIR', '([^']+)'\)", src, re.M)
        self.assertEqual(m.group(1), self.saved[4], "machine.py's RELAY_BUILD is the relay's own default")

    def test_a_browser_and_a_builder_of_the_same_name_are_separate_lines(self):
        self.assertEqual(mc.add_key(mc.AUTH, 'mac', KEY, RELAY, now=STAMP), 'added')
        self.assertEqual(mc.add_key(mc.AUTH, 'mac', KEY2, RELAY, now=STAMP, mode='builder'), 'added')
        self.assertEqual(mc.registered(mc.AUTH), [('mac', KEY[-12:])])
        self.assertEqual(mc.registered(mc.AUTH, 'builder'), [('mac', KEY2[-12:])])
        self.assertEqual(mc.add_key(mc.AUTH, 'mac', KEY2, RELAY, now=STAMP, mode='builder'), 'unchanged')
        self.assertTrue(mc.remove_key(mc.AUTH, 'mac', now=STAMP, mode='builder'))
        self.assertEqual(mc.registered(mc.AUTH), [('mac', KEY[-12:])], 'removing the builder leaves the browser')
        self.assertEqual(mc.registered(mc.AUTH, 'builder'), [])

    def test_the_relay_in_builder_mode_refuses_a_shell_and_browser_commands(self):
        relay = ROOT / 'integrations' / 'builder' / 'build-relay.py'
        self.assertTrue(mc.self_test(relay, 'workbench', 'builder'))
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'state').mkdir()
            env = dict(os.environ, PROCURATOR_BUILD_DIR=str(Path(t) / 'state' / 'procurator-build'), PROCURATOR_LANES_DIR=str(Path(t) / 'lanes'))
            for command in ('id', 'sh -c id', 'bhello', 'bpull', 'pull; id'):
                r = subprocess.run([sys.executable, str(relay), '--builder', 'workbench'], env=dict(env, SSH_ORIGINAL_COMMAND=command),
                                   input='{}', capture_output=True, text=True, timeout=30)
                self.assertNotEqual(r.returncode, 0, command)
                self.assertIn('"ok": false', r.stdout, command)
        # a relay that would run anything fails the self-test, so nothing gets registered
        loose = Path(self.td.name) / 'loose-relay.py'
        loose.write_text('import sys; print(\'{"ok":true}\')\n')
        self.assertFalse(mc.self_test(loose, 'workbench', 'builder'))

    def test_add_builder_end_to_end_then_list_and_remove(self):
        self.checked_in('workbench')
        self.assertEqual(self.run_cmd('add', 'workbench', KEY, 'procurator-builder-workbench', '--builder'), 0)
        text = '\n'.join(self.out)
        self.assertIn('Registered builder "workbench"', text)
        self.assertRegex(text, r'Workbench checked in \d+ s ago · worker 1\.8\.1 · agents: claude · repos: alex/fixture')
        self.assertIn('PROCURATOR-X is not installed on this server yet', text)
        line = mc.AUTH.read_text().strip()
        self.assertEqual(line, mc.key_line('workbench', KEY, self.box / 'bin' / 'build-relay.py', 'builder'))
        for d in [mc.BUILD] + [mc.BUILD / s for s in mc.BUILD_SUBDIRS]:
            self.assertTrue(d.is_dir(), d)
        self.assertEqual(os.stat(mc.BUILD / 'queue').st_mode & 0o777, 0o700)
        self.assertEqual(mc.registered(mc.AUTH), [], 'no browser line was written')
        del self.out[:]
        self.assertEqual(self.run_cmd('list'), 0)
        self.assertRegex(self.out[0], r'^workbench\s+key …A{12}\s+builder · Workbench checked in')
        del self.out[:]
        self.assertEqual(self.run_cmd('remove', 'workbench'), 0)
        self.assertIn('No computer named "workbench"', self.out[0], 'without --builder only a browser line is looked for')
        self.assertEqual(len(mc.registered(mc.AUTH, 'builder')), 1)
        del self.out[:]
        self.assertEqual(self.run_cmd('remove', 'workbench', '--builder'), 0)
        self.assertIn('Removed builder "workbench"', self.out[0])
        self.assertEqual(mc.registered(mc.AUTH, 'builder'), [])
        self.assertFalse((mc.BUILD / 'builders' / 'workbench.json').exists())

    def test_with_x_installed_there_is_no_note_and_no_check_in_says_what_to_run(self):
        (self.box / 'integrations' / 'web' / 'addons').mkdir(parents=True)
        (self.box / 'integrations' / 'web' / 'addons' / 'x.json').write_text('{}')
        self.assertEqual(self.run_cmd('add', 'workbench', KEY, '--builder'), 0)
        text = '\n'.join(self.out)
        self.assertNotIn('not installed on this server', text)
        self.assertIn('No check-in yet', text)
        self.assertIn('worker.py check', text)

    def test_an_old_check_in_is_not_taken_for_this_one(self):
        self.checked_in('workbench', seen_at=time.time() * 1000 - 3600 * 1000)
        self.assertEqual(self.run_cmd('add', 'workbench', KEY, '--builder'), 0)
        self.assertIn('No check-in yet', '\n'.join(self.out))

    def test_bad_input_and_a_wrong_install_folder_change_nothing(self):
        self.assertEqual(self.run_cmd('add', 'workbench', 'ssh-rsa AAAA', '--builder'), 1)
        self.assertEqual(self.run_cmd('add', 'Work Bench', KEY, '--builder'), 1)
        self.assertFalse(mc.AUTH.exists())
        self.assertFalse(mc.BUILD.exists(), 'no folder made for bad input')
        mc.RELAY_BUILD = '/opt/procurator/state/procurator-build'       # the relay would look elsewhere than this install
        self.assertEqual(self.run_cmd('add', 'workbench', KEY, '--builder'), 1)
        self.assertIn('Builders need PROCURATOR installed in /opt/procurator', self.out[-1])
        self.assertFalse(mc.AUTH.exists())
        self.assertFalse(mc.BUILD.exists())
        self.assertFalse((self.box / 'bin' / 'build-relay.py').exists(), 'the refusal comes before the relay is copied')

    def test_an_existing_build_folder_is_given_to_the_assistants_user(self):
        """setup-builder.sh uses install -d -o U -g G -m 700, which also fixes folders that exist. A folder the relay made as
        root (a builder that connected before this ran) must not stay root's: the gateway queues builds in it."""
        (mc.BUILD / 'queue').mkdir(parents=True)
        os.chmod(mc.BUILD / 'queue', 0o755)
        calls = []
        real = os.chown
        mc.os.chown = lambda path, uid, gid: calls.append((str(path), uid, gid))
        self.addCleanup(setattr, mc.os, 'chown', real)
        ref = os.stat(self.box / 'state' / 'procurator-voice')
        mc.build_folder(mc.BUILD)
        self.assertEqual(os.stat(mc.BUILD / 'queue').st_mode & 0o777, 0o700)
        owned = {Path(p).name for p, uid, gid in calls if (uid, gid) == (ref.st_uid, ref.st_gid)}
        self.assertEqual(owned, {'procurator-build', 'queue', 'cancel', 'claims', 'reports', 'builders'})

    def test_a_failed_self_test_registers_nothing(self):
        real = mc.self_test
        mc.self_test = lambda relay, name, mode='browser': False
        self.addCleanup(setattr, mc, 'self_test', real)
        self.assertEqual(self.run_cmd('add', 'workbench', KEY, '--builder'), 1)
        self.assertIn('self-test (builder mode) failed', self.out[-1])
        self.assertFalse(mc.AUTH.exists())

    def test_help_names_the_builder_form(self):
        self.assertEqual(self.run_cmd('help'), 0)
        self.assertIn("--builder", self.out[-1])


if __name__ == '__main__':
    unittest.main()
