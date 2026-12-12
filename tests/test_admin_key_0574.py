"""0.57.4: sudo procurator admin-key (household admin access, plan A4)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'bin'))
import admin_key as K
import machine as M

KEY = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI' + 'A' * 43


class AdminKeyTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.auth = Path(self.d.name) / 'authorized_keys'
        self.auth.write_text('ssh-ed25519 PROVIDERKEY0000000000000000000000000000000000000000000000000 do-console\n'
                             'restrict,command="/usr/bin/python3 /opt/x/bin/build-relay.py --browser mac" %s procurator-browser-mac\n' % KEY)

    def tearDown(self):
        self.d.cleanup()

    def test_add_list_replace_remove_and_keep_other_lines(self):
        self.assertEqual(K.add(self.auth, KEY + ' Procurator MacBook'), ('procurator-macbook', 'added'))
        self.assertEqual(K.add(self.auth, KEY + ' Procurator MacBook'), ('procurator-macbook', 'unchanged'))
        text = self.auth.read_text()
        self.assertIn('procurator-browser-mac', text)
        self.assertIn('do-console', text)
        rows = K.listed(self.auth)
        self.assertEqual([r[0] for r in rows], ['do-console', 'procurator-macbook'])
        self.assertEqual([r[2] for r in rows], [False, True])
        self.assertTrue(K.remove(self.auth, 'procurator-macbook'))
        self.assertFalse(K.remove(self.auth, 'procurator-macbook'))
        self.assertTrue(list(Path(self.d.name).glob('authorized_keys.before-admin-key-*')))

    def test_refuses_a_bad_key_and_the_last_login_key(self):
        with self.assertRaises(M.MachineError):
            K.add(self.auth, 'ssh-rsa AAAAB3 x')
        self.auth.write_text(KEY + K.TAG + 'admin\n')
        with self.assertRaises(M.MachineError):
            K.remove(self.auth, 'admin')


if __name__ == '__main__':
    unittest.main()
