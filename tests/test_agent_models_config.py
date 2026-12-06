"""0.56.3 (T-72): the gateway's model list (also its allowlist) carries Opus and Sonnet, so a background task's verifier can run on
the model its stakes call for. bin/agent-models-config-update.py updates a running box; bin/configure-gateway.py does a fresh one."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'bin' / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


amc = load('agent_models_config', 'agent-models-config-update.py')
cg = load('configure_gateway_models', 'configure-gateway.py')


class AgentModelsConfig(unittest.TestCase):
    def test_self_test(self):
        amc.self_test()

    def test_file_is_updated_once_with_a_backup(self):
        d = Path(tempfile.mkdtemp())
        p = d / 'openclaw.json'
        p.write_text(json.dumps({'agents': {'defaults': {'model': {'primary': 'openai/gpt-6.1-terra'},
                                                         'models': {'openai/gpt-6.1-terra': {'alias': 'terra'}}}}}))
        self.assertEqual(amc.main(['x', str(p)]), 0)
        c = json.loads(p.read_text())
        self.assertEqual(set(c['agents']['defaults']['models']),
                         {'openai/gpt-6.1-terra', 'anthropic/claude-opus-5-5', 'anthropic/claude-sonnet-5-5'})
        self.assertEqual(c['agents']['defaults']['model'], {'primary': 'openai/gpt-6.1-terra'})
        self.assertEqual(len([f for f in os.listdir(d) if '.before-models-' in f]), 1)
        self.assertEqual(amc.main(['x', str(p)]), 0)
        self.assertEqual(len([f for f in os.listdir(d) if '.before-models-' in f]), 1, 'nothing to change: no second backup')

    def test_fresh_install_lists_both_and_keeps_the_owners_models(self):
        by = {i['path']: i['value'] for i in cg.batch('America/Chicago')}
        self.assertEqual(set(by['agents.defaults.models']), {'anthropic/claude-sonnet-5-5', 'anthropic/claude-opus-5-5'})
        self.assertEqual(by['agents.defaults.models']['anthropic/claude-opus-5-5']['alias'], 'opus')
        existing = {'agents': {'defaults': {'models': {'openai/gpt-6.2-sol': {'alias': 'sol'}}}}}
        by2 = {i['path']: i['value'] for i in cg.batch('America/Chicago', existing=existing)}
        self.assertIn('openai/gpt-6.2-sol', by2['agents.defaults.models'], 'a re-run keeps the models the owner chose with /ai')

    def test_both_scripts_agree(self):
        self.assertEqual(amc.MODELS, cg.MODELS)


if __name__ == '__main__':
    unittest.main()
