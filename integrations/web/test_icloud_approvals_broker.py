"""The owner's decision on an iCloud review, put together on a real Broker's parts. How the broker routes to it is in tests/test_icloud_assets_connector.py: here call()
is given what its sockets would say. Synthetic data; no computer."""
import glob, json, os, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as broker_mod
import connectors
from icloud_assets import MacCompanion, MacReminders
from icloud_assets.approvals import for_broker
from icloud_assets.windows import WindowsSource
import test_library_autosave_broker as base

OWNER_ACTIONS = ('icloud_approve', 'icloud_cancel', 'icloud_check')
BIND = {'pc': 'mac', 'user': 'a' * 32, 'account': 'b' * 32, 'epoch': 5, 'model': 'vendor/model-1'}


class Dash:
    def model_info(self):
        return {'primary': 'vendor/model-1'}


class Mac:
    """A Mac with one folder, in place of the frames to a real one."""

    def __init__(self):
        self.notes, self.wrote = [], 0

    def call(self, me, machine, op, timeout=40, **f):
        if op == 'hello':
            return {'cap': 'icloud-notes.v1', 'bind': dict(BIND), 'scope': {'notes': ['f' * 32], 'write': True, 'epoch': 5}, 'enabled': True}
        if op == 'notes.folders':
            return {'rows': [{'id': 'f' * 32, 'name': 'Home', 'shared': False}]}
        if op == 'notes.create':
            self.wrote += 1
            self.notes.append({'id': 'c' * 32, 'folder': f['folder'], 'title': f['title'], 'body': f['text'], 'rev': 'd' * 32, 'locked': False, 'shared': False})
            return {'item': 'c' * 32}
        return {'rows': [n for n in self.notes if op == 'notes.same' or n['id'] == f.get('item')]}


class Decisions(unittest.TestCase):
    setUp0, tearDown = base.AutosaveBroker.setUp, base.AutosaveBroker.tearDown

    def setUp(self):
        self.setUp0()
        self.b.dashboard, self.mac = Dash(), Mac()
        p = mock.patch.object(MacCompanion, '_call', lambda me, *a, **k: self.mac.call(me, *a, **k))
        p.start(); self.addCleanup(p.stop)
        self.gate = for_broker(self.b, lambda: '1000')
        self.assertEqual(self.gate.macs['notes'].pin('mac', lambda a: True)['status'], 'paired')

    def ask(self):
        r = self.gate.propose_write('mac', {'op': 'notes.create', 'folder': 'f' * 32, 'title': 'Plan', 'text': 'Line one'})
        self.assertEqual(r['status'], 'waiting')
        line = next(l for l in self.p.messages[-1].split('\n') if l.startswith('/icloudapprove '))
        return dict(zip(('id', 'hash'), line.split()[1:]))

    def test_the_owners_line_does_it_once(self):
        line = self.ask()
        self.assertEqual(self.mac.wrote, 0)
        self.assertEqual(self.gate.call('icloud_approve', line, True)['status'], 'sync_pending')
        self.assertEqual((self.gate.call('icloud_approve', line, True)['replayed'], self.mac.wrote), (True, 1))
        self.assertEqual(self.gate.call('icloud_check', {'id': line['id']}, True)['status'], 'sync_pending')

    def test_the_model_cannot_even_with_the_right_line(self):
        line = self.ask()
        for action in OWNER_ACTIONS:
            for word in (False, None, 1, 'true'):
                self.assertRaisesRegex(ValueError, 'Only the owner', self.gate.call, action, line, word)
            self.assertIn('not declared', connectors.Registry(mode='enforce').gate(action, False, 'web'))
        self.assertEqual(self.mac.wrote, 0)
        self.assertEqual(self.gate.call('icloud_cancel', line, True)['status'], 'declined')
        self.assertEqual((self.gate.call('icloud_approve', line, True)['status'], self.mac.wrote), ('declined', 0))

    def test_no_manifest_names_them(self):
        for f in glob.glob(str(Path(broker_mod.__file__).with_name('connectors') / '*.json')):
            text = Path(f).read_text()
            for action in OWNER_ACTIONS:
                self.assertNotIn(action, text, f)

    def test_the_sources_are_the_real_ones(self):
        g = self.gate
        self.assertEqual((type(g.windows), type(g.macs['notes']), type(g.macs['reminders'])), (WindowsSource, MacCompanion, MacReminders))
        self.assertTrue(all(s.lanes is self.b.lanes and s.model() == 'vendor/model-1' for s in (g.windows, *g.macs.values())))
        self.assertIs(g.lib, self.b.library_parts())

    def test_odd_arguments_and_a_broken_journal_do_nothing(self):
        line = self.ask()
        for args in (None, [], {}, {'id': 7, 'hash': 7}, {'id': line['id']}):
            self.assertEqual(self.gate.call('icloud_approve', args, True)['status'], 'denied')
        self.gate.db.write_bytes(b'broken' * 500)
        self.assertEqual((self.gate.call('icloud_approve', line, True)['status'], self.mac.wrote), ('failed', 0))


if __name__ == '__main__':
    unittest.main()
