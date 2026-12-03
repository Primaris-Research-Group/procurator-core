"""0.55.0 (Phase 6 release 4.8): deploy test A06 lists every tool the three plugins register (inside the gateway) and fails when an
optional one is allowed by nothing in openclaw.json. It replaced a hand-kept list that missed web_grid_fill and web_browser_tab."""
import importlib.util
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('deploy_tests', ROOT / 'bin' / 'deploy-tests.py')
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)

REG = [{'plugin': 'procurator-web', 'name': 'web_browser_tab', 'optional': True},
       {'plugin': 'procurator-web', 'name': 'web_grid_fill', 'optional': True},
       {'plugin': 'procurator-web', 'name': 'web_browser_open', 'optional': False},
       {'plugin': 'procurator-mail', 'name': 'mail_search', 'optional': True}]
DECLARED = {'procurator-web': ['web_browser_tab', 'web_grid_fill', 'web_browser_open', 'morning_brief'], 'procurator-mail': ['mail_search']}


class A06(unittest.TestCase):
    def test_a_config_missing_one_optional_tool_fails(self):
        cfg = {'tools': {'alsoAllow': ['web_grid_fill', 'procurator-mail']}}
        self.assertEqual(dt.invisible_tools(REG, cfg, DECLARED), (['web_browser_tab'], ['morning_brief']))

    def test_names_wildcards_plugin_ids_and_group_plugins_all_count(self):
        for allow in (['web_browser_tab', 'web_grid_fill', 'mail_search', 'morning_brief'], ['web_*', 'mail_*', 'morning_*'],
                      ['procurator-web', 'procurator-mail'], ['group:plugins']):
            with self.subTest(allow=allow):
                self.assertEqual(dt.invisible_tools(REG, {'tools': {'alsoAllow': allow}}, DECLARED), ([], []))
        self.assertEqual(dt.invisible_tools(REG, {'tools': {'allow': ['group:plugins']}}, DECLARED), ([], []))

    def test_a_tool_only_another_agent_is_allowed_is_not_reported_as_in_no_allow_list(self):
        # 0.56.1 (fix list F8): phone_line_info is declared by the voice plugin and allowed in the phone agent's own list only.
        declared = {**DECLARED, 'procurator-voice': ['phone_line_info', 'phone_review_call']}
        main = {'tools': {'alsoAllow': ['web_*', 'mail_*', 'morning_*']}}
        self.assertEqual(dt.invisible_tools(REG, main, declared)[1], ['phone_line_info', 'phone_review_call'])       # allowed nowhere: still said
        cfg = {**main, 'agents': {'entries': {'phone': {'tools': {'allow': ['phone_line_info', 'phone_press_keys']}}, 'main': {}}}}
        self.assertEqual(dt.invisible_tools(REG, cfg, declared)[1], ['phone_review_call'])
        self.assertEqual(dt.other_agent_tools(REG, cfg, declared), {'phone_line_info': ['phone']})
        self.assertFalse(dt.tool_allowed('phone_line_info', 'procurator-voice', cfg))            # and the main assistant still does not have it
        as_list = {**main, 'agents': {'entries': [{'id': 'phone', 'tools': {'allow': ['phone_*']}}]}}
        self.assertEqual(dt.agents_allowing('phone_line_info', 'procurator-voice', as_list), ['phone'])
        self.assertEqual(dt.agents_allowing('phone_line_info', 'procurator-voice', {}), [])

    def test_a_tool_that_is_not_optional_needs_no_allow_entry(self):
        self.assertNotIn('web_browser_open', dt.invisible_tools(REG, {}, DECLARED)[0])

    @unittest.skipUnless(shutil.which('node'), 'needs node')
    def test_the_lister_sees_the_real_plugins_and_their_optional_tools(self):
        dirs = {p: str(ROOT / 'integrations' / ('%s-plugin' % p.split('-')[1])) for p in dt.PLUGIN_DIRS}
        out = subprocess.run(['node', '--input-type=module'], input=dt.TOOL_LIST_JS, capture_output=True, text=True, timeout=120,
                             env={**os.environ, 'PLUGIN_DIRS': json.dumps(dirs)}).stdout
        reg = json.loads(next(ln[6:] for ln in reversed(out.splitlines()) if ln.startswith('TOOLS ')))
        names = {t['name']: t for t in reg}
        self.assertGreater(len(reg), 200)
        for tool in ('web_browser_tab', 'web_grid_fill', 'web_owner_screenshot'):        # the ones a hand list once missed
            self.assertTrue(names[tool]['optional'], tool)
        declared = {p: json.loads((Path(d) / 'openclaw.plugin.json').read_text())['contracts']['tools'] for p, d in dirs.items()}
        self.assertFalse([t['name'] for t in reg if t['name'] not in declared[t['plugin']]])   # nothing registered undeclared


if __name__ == '__main__':
    unittest.main()
