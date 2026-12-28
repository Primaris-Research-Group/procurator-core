"""0.56.3 (T-72): the gateway's model list (the catalog; the allow list is modelPolicy.allow, see the Dec 8 test) carries Opus and Sonnet, so a background task's verifier can run on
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

    def test_main_agents_own_allow_list_gets_the_task_models(self):
        """Dec 8: the catalog had Sonnet, but the main agent's own modelPolicy.allow held OpenAI models only, so every task
        was refused Sonnet and Opus. The refs are appended there; the catalog, the phone agent and the main model stay."""
        d = Path(tempfile.mkdtemp())
        p = d / 'openclaw.json'
        box = {'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'},
                                       'models': {'anthropic/claude-sonnet-5-5': {'alias': 'sonnet'}, 'openai/gpt-6.1-terra': {'alias': 'terra'},
                                                  'openai/gpt-6.2-sol': {'alias': 'sol'}}},
                          'entries': {'main': {'model': {'primary': 'openai/gpt-6.1-terra', 'fallbacks': ['anthropic/claude-sonnet-5-5']},
                                               'modelPolicy': {'allow': ['openai/gpt-6.1-terra', 'openai/gpt-6.2-sol']}},
                                      'phone': {'model': 'anthropic/claude-sonnet-5-5'}}}}
        p.write_text(json.dumps(box))
        self.assertEqual(amc.effective_allow(box), ['openai/gpt-6.1-terra', 'openai/gpt-6.2-sol'])
        self.assertEqual(amc.main(['x', str(p)]), 0)
        c = json.loads(p.read_text())
        allow = c['agents']['entries']['main']['modelPolicy']['allow']
        # 0.57.8: the routine-step worker's model too (Dec 13: "model not allowed: anthropic/claude-haiku-5-5")
        self.assertEqual(allow, ['openai/gpt-6.1-terra', 'openai/gpt-6.2-sol', *amc.MODELS, 'anthropic/claude-haiku-5-5'])
        self.assertEqual(c['agents']['entries']['main']['model'], box['agents']['entries']['main']['model'])
        self.assertEqual(c['agents']['entries']['phone'], {'model': 'anthropic/claude-sonnet-5-5'})
        self.assertNotIn('modelPolicy', c['agents']['defaults'])
        before = p.read_text()
        self.assertEqual(amc.main(['x', str(p)]), 0)
        self.assertEqual(p.read_text(), before)

    def test_file_is_updated_once_with_a_backup(self):
        d = Path(tempfile.mkdtemp())
        p = d / 'openclaw.json'
        p.write_text(json.dumps({'agents': {'defaults': {'model': {'primary': 'openai/gpt-6.1-terra'},
                                                         'models': {'openai/gpt-6.1-terra': {'alias': 'terra'}}}}}))
        self.assertEqual(amc.main(['x', str(p)]), 0)
        c = json.loads(p.read_text())
        self.assertEqual(set(c['agents']['defaults']['models']),
                         {'openai/gpt-6.1-terra', *amc.MODELS})
        self.assertEqual(c['agents']['defaults']['model'], {'primary': 'openai/gpt-6.1-terra'})
        self.assertEqual(len([f for f in os.listdir(d) if '.before-models-' in f]), 1)
        self.assertEqual(amc.main(['x', str(p)]), 0)
        self.assertEqual(len([f for f in os.listdir(d) if '.before-models-' in f]), 1, 'nothing to change: no second backup')

    def test_fresh_install_lists_both_and_keeps_the_owners_models(self):
        by = {i['path']: i['value'] for i in cg.batch('America/Chicago')}
        self.assertEqual(set(by['agents.defaults.models']), {'anthropic/claude-sonnet-5-6', 'anthropic/claude-opus-5-6', 'anthropic/claude-sonnet-5-5', 'anthropic/claude-opus-5-5'})
        self.assertEqual(by['agents.defaults.models']['anthropic/claude-opus-5-6']['alias'], 'opus')
        existing = {'agents': {'defaults': {'models': {'openai/gpt-6.2-sol': {'alias': 'sol'}}}}}
        by2 = {i['path']: i['value'] for i in cg.batch('America/Chicago', existing=existing)}
        self.assertIn('openai/gpt-6.2-sol', by2['agents.defaults.models'], 'a re-run keeps the models the owner chose with /ai')

    def test_both_scripts_agree(self):
        self.assertEqual(amc.MODELS, cg.MODELS)
        lm = load('latest_models', 'latest-models-config-update.py')
        for ref, entry in lm.CLAUDE.items():
            self.assertEqual(amc.MODELS[ref], entry)

    def test_the_newest_models_are_set_once_and_an_older_choice_later_stays(self):
        """0.59.17: Sonnet 5.5 -> 5.6, Opus 5.5 -> 5.6, GPT-6.2 Astra -> 6.3 Astra."""
        lm = load('latest_models', 'latest-models-config-update.py')
        lm.self_test()
        d = Path(tempfile.mkdtemp()); p = d / 'openclaw.json'
        p.write_text(json.dumps({'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'}, 'models': {'anthropic/claude-sonnet-5-5': {'alias': 'sonnet', 'params': {'thinking': 'high'}}}},
                                            'entries': {'main': {'model': 'anthropic/claude-sonnet-5-5'}, 'phone': {'model': 'anthropic/claude-sonnet-5-5'}}}}))
        lm.main([str(p)])
        c = json.loads(p.read_text())
        self.assertEqual(c['agents']['entries']['main']['model'], {'primary': 'anthropic/claude-sonnet-5-6', 'fallbacks': ['anthropic/claude-sonnet-5-5']})
        self.assertEqual(c['agents']['defaults']['models']['anthropic/claude-sonnet-5-6']['params']['thinking'], 'high')
        self.assertEqual(c['agents']['entries']['phone'], {'model': 'anthropic/claude-sonnet-5-5'})
        c['agents']['entries']['main']['model'] = {'primary': 'anthropic/claude-sonnet-5-5', 'fallbacks': []}       # /ai anthropic/claude-sonnet-5-5
        p.write_text(json.dumps(c)); before = p.read_text()
        lm.main([str(p)])
        self.assertEqual(p.read_text(), before)

    def test_running_the_installer_again_moves_the_choices_once(self):
        existing = {'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'}, 'models': {'anthropic/claude-sonnet-5-5': {'alias': 'sonnet'}}},
                               'entries': {'main': {'model': {'primary': 'anthropic/claude-opus-5-5', 'fallbacks': ['openai/gpt-6.1-terra']}, 'modelPolicy': {'allow': ['anthropic/claude-opus-5-5']}}}}}
        lm = cg.latest()
        by = {i['path']: i['value'] for i in cg.batch('America/Chicago', existing=existing, moves=lm.MOVES)}
        self.assertEqual(by['agents.entries.main.model'], {'primary': 'anthropic/claude-opus-5-6', 'fallbacks': ['anthropic/claude-opus-5-5', 'openai/gpt-6.1-terra']})
        self.assertEqual(by['agents.entries.main.modelPolicy.allow'], ['anthropic/claude-opus-5-5', 'anthropic/claude-opus-5-6'])
        self.assertEqual(by['agents.defaults.model.primary'], 'anthropic/claude-sonnet-5-6')
        self.assertEqual(by['agents.defaults.models']['anthropic/claude-sonnet-5-6']['alias'], 'sonnet')
        again = {i['path'] for i in cg.batch('America/Chicago', existing=existing, moves={})}
        self.assertNotIn('agents.entries.main.model', again)


if __name__ == '__main__':
    unittest.main()
