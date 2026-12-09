"""bin/machine.py (0.57.0): `sudo procurator machine add | list | remove`, registering a home computer from the server's console."""
import importlib.util
import json
import os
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


if __name__ == '__main__':
    unittest.main()
