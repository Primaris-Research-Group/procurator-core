"""features.py (v0.4.0 plan, MA-00): the multi-agent switches start off, cannot be switched on before their code exists, keep
their order (what a switch needs is on first and off last), and anything unreadable counts as off."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import features as F

ALL = ('features.v1', 'conversations.v1', 'shared-recall.v1', 'progress-drafts.v1', 'scoped-controls.v1', 'topic-routing.v1')


class Switches(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.path = Path(self.td.name) / 'features.json'

    def test_every_switch_starts_off_and_a_missing_file_is_all_off(self):
        f = F.Features(self.path, capabilities=ALL)
        self.assertEqual(f.read(), {})
        for name in F.SWITCHES:
            self.assertFalse(f.enabled(name), name)
        self.assertEqual(sorted(F.SWITCHES), ['controls', 'conversations', 'progress_drafts', 'shared_recall', 'topic_routing'])

    def test_only_the_parts_this_core_builds_can_be_switched_on(self):
        """MA-00 shipped the switches only; MA-01 builds conversations (and add-on context providers). The rest stay refused
        until their assignment adds the capability."""
        self.assertEqual(F.CAPABILITIES, ('features.v1', 'conversations.v1', 'context-providers.v1', 'shared-recall.v1', 'dashboard-conversations.v1',
                                          'progress-drafts.v1', 'scoped-controls.v1'))
        f = F.Features(self.path)
        for name in sorted(set(F.SWITCHES) - {'conversations', 'shared_recall'}):
            with self.assertRaisesRegex(F.FeatureError, 'not built into this PROCURATOR yet|needs'):
                f.set(name, True)
        self.assertFalse(self.path.exists(), 'a refused switch writes nothing')
        f.set('conversations', True)
        self.assertTrue(f.enabled('conversations'))
        f.set('shared_recall', True)
        self.assertTrue(f.enabled('shared_recall'), 'MA-03 builds shared recall')

    def test_needs_are_switched_on_first_and_off_last(self):
        f = F.Features(self.path, capabilities=ALL)
        with self.assertRaisesRegex(F.FeatureError, 'shared_recall needs conversations on first'):
            f.set('shared_recall', True)
        f.set('conversations', True)
        f.set('shared_recall', True)
        f.set('progress_drafts', True)
        self.assertTrue(f.enabled('progress_drafts'))
        with self.assertRaisesRegex(F.FeatureError, 'conversations is needed by .*shared_recall.*Switch .* off first'):
            f.set('conversations', False)
        f.set('progress_drafts', False)
        f.set('shared_recall', False)
        f.set('conversations', False)
        self.assertEqual(f.read(), {})
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_unreadable_unknown_or_inconsistent_files_mean_off(self):
        f = F.Features(self.path, capabilities=ALL)
        for text in ('{not json', '[]', '{"on": []}', '{"on": {"conversations": "yes"}}', '{"on": {"conversations": 1}}',
                     '{"on": {"teleport": true}}'):
            self.path.write_text(text)
            self.assertEqual(f.read(), {}, text)
        # a hand-edited file that switches on a part without what it needs: both read as off
        self.path.write_text(json.dumps({'on': {'progress_drafts': True, 'shared_recall': True}}))
        self.assertEqual(f.read(), {})
        # a downgrade: the file says on, but this Core lacks the capability
        self.path.write_text(json.dumps({'on': {'conversations': True, 'topic_routing': True}}))
        self.assertEqual(F.Features(self.path, capabilities=('features.v1', 'conversations.v1')).read(), {'conversations': True})
        with self.assertRaises(F.FeatureError):
            f.enabled('teleport')

    def test_the_command_lists_and_refuses_with_a_next_step(self):
        out = []
        env_state = os.environ.get('PROCURATOR_STATE')
        os.environ['PROCURATOR_STATE'] = self.td.name
        self.addCleanup(lambda: os.environ.__setitem__('PROCURATOR_STATE', env_state) if env_state else os.environ.pop('PROCURATOR_STATE', None))
        old = F.STATE
        F.STATE = Path(self.td.name)
        self.addCleanup(setattr, F, 'STATE', old)
        self.assertEqual(F.main(['list'], out=out.append), 0)
        self.assertEqual(len(out), len(F.SWITCHES))
        self.assertRegex(out[0], r'^conversations +off ')
        self.assertRegex(out[1], r'^shared_recall +off ')
        self.assertRegex(out[2], r'^progress_drafts +off ')              # MA-06: built
        self.assertRegex(out[3], r'^controls +off ')                     # MA-07: built
        self.assertTrue(all('not built yet' in line for line in out[4:]), out)
        del out[:]
        self.assertEqual(F.main(['on', 'progress_drafts'], out=out.append), 1)   # it needs conversations and shared_recall on first
        self.assertIn('shared_recall', out[-1])
        self.assertEqual(F.main(['on', 'topic_routing'], out=out.append), 1)
        self.assertIn('Upgrade PROCURATOR', out[-1])
        self.assertEqual(F.main(['on', 'conversations'], out=out.append), 0)
        self.assertEqual(F.main(['off', 'conversations'], out=out.append), 0)
        self.assertEqual(F.main(['on', 'teleport'], out=out.append), 1)
        self.assertEqual(F.main(['frobnicate'], out=out.append), 2)

    def test_the_server_command_offers_it(self):
        text = (HERE.parent.parent / 'bin' / 'assistant').read_text()
        self.assertIn('features)', text)
        self.assertIn('integrations/web/features.py', text)


if __name__ == '__main__':
    unittest.main()
