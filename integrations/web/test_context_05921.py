"""0.59.21 (Dec 28): the owner's chat on GPT-6.2 Sol and GPT-6.1 Terra ran out of room three times in one morning. The update raises
the context cap an OpenAI model runs under from 130,000 to 200,000 tokens, on his server (owner/server-settings.py) and on a public
one (bin/cache-config-update.py), and the deployment test notices a server that is still at the old cap."""
import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


class Cap(unittest.TestCase):
    @unittest.skipUnless((ROOT / 'owner' / 'server-settings.py').is_file(), 'the owner kit is not part of this tree')
    def test_the_owners_server_is_raised_once_and_other_numbers_are_left_alone(self):
        m = load(ROOT / 'owner' / 'server-settings.py', 'server_settings_05921')
        c = {'models': {'providers': {'openai': {'models': [{'id': 'gpt-6.1-terra', 'name': 'gpt-6.1-terra', 'contextTokens': 130000},
                                                               {'id': 'gpt-6.2-sol', 'name': 'gpt-6.2-sol', 'contextTokens': 130000}, {'id': 'own', 'contextTokens': 90000}, {'id': 'bare'}]}}}}
        changed, line = m.window(c)
        self.assertTrue(changed); self.assertIn('raised from 130,000: gpt-6.1-terra, gpt-6.2-sol', line)
        self.assertEqual([r.get('contextTokens') for r in c['models']['providers']['openai']['models']], [200000, 200000, 90000, None])
        self.assertEqual(m.window(c), (False, 'OpenAI models run under a context cap of 200,000 tokens'))
        self.assertEqual(m.window({})[0], False)

    def test_a_public_server_is_raised_by_the_cache_settings_and_the_plugin_adds_new_models_at_the_same_cap(self):
        m = load(ROOT / 'bin' / 'cache-config-update.py', 'cache_config_05921')
        self.assertEqual((m.CAP, m.OLD_CAP), (200000, 130000))
        c = {'agents': {'defaults': {'models': {'openai/gpt-6.1-terra': {}, 'openai/gpt-6.2-sol': {}}}},
             'models': {'providers': {'openai': {'models': [{'id': 'gpt-6.1-terra', 'name': 'gpt-6.1-terra', 'contextTokens': 130000}, {'id': 'gpt-6.2-sol', 'name': 'gpt-6.2-sol', 'contextTokens': 900000}]}}}}
        out = m.apply(c)[0]
        self.assertEqual([r['contextTokens'] for r in out['models']['providers']['openai']['models']], [200000, 200000])
        self.assertIn('export const OPENAI_CONTEXT_CAP = 200000;', (ROOT / 'integrations' / 'web-plugin' / 'models.mjs').read_text())

    def test_the_deployment_test_names_a_server_still_at_the_old_cap(self):
        s = (ROOT / 'bin' / 'deploy-tests.py').read_text()
        self.assertIn("still runs under a context cap of %s: its replies run out of room (0.59.21 sets 200,000)", s)


if __name__ == '__main__':
    unittest.main()
