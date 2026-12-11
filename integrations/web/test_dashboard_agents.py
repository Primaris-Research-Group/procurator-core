"""0.49.0: the Agents page: list, one agent, settings with a passkey, reset, a task's agent change; no delete anywhere."""
import tempfile
import unittest
from pathlib import Path

import agent_profiles as ap
import agent_select as sel
import agent_tune as tune
import connectors
import dashboard
import dashboard_agents as DAG


class FakeBroker:
    def __init__(self):
        self.agents = ap.Agents(Path(tempfile.mkdtemp()) / 'a.sqlite3', registry=connectors.Registry(), selector=sel.Selector(), tuner=tune.Tuner())
        self.work = self
        self.docs = {'T-4': {'id': 'T-4', 'kind': 'job', 'status': 'running', 'title': 'Reply to the panel',
                             'setup': {'name': 'Legal', 'lead': {'model': 'opus', 'effort': 'high'}, 'helpers': {'max': 2}, 'verifier': {'on': True, 'model': 'sol'}, 'budget_usd': 9}}}

    def summaries(self, n):
        return [{'id': k, 'kind': v['kind'], 'status': v['status'], 'title': v['title']} for k, v in self.docs.items()]

    def get(self, tid):
        return self.docs.get(tid)

    def call(self, action, args, privileged=False):
        return self.agents.call(action, args, privileged)


class Views(DAG.AgentViews):
    def __init__(self, passkey=True):
        self.broker, self.passkey = FakeBroker(), passkey

    def need_passkey(self, sid):
        if not self.passkey:
            raise PermissionError('This needs a passkey sign-in.')

    def vault_can_act(self, sid):
        return self.passkey


class AgentsPage(unittest.TestCase):
    def test_menu_and_routes(self):
        self.assertIn(('agents', 'Agents'), dashboard.TABS)
        self.assertIn('agents', dict(dashboard.MENU_GROUPS)['Work'])
        self.assertTrue(issubclass(dashboard.Dashboard, DAG.AgentViews))

    def test_list_and_one_agent(self):
        v = Views()
        html, tab = v.page_agents('/agents', {}, 's')
        self.assertEqual(tab, 'agents')
        for name in ('General', 'Legal', 'Health records', 'Verifier'):
            self.assertIn(name, html)
        self.assertIn('T-4', html)
        self.assertIn('Legal · opus, high · up to 2 helpers · verifier sol · up to $9.00', html)
        html = v.page_agent('legal', 's')
        self.assertIn('cannot be deleted', html)
        self.assertIn('Never files, signs or settles.', html)
        for word in ('Delete', 'Rename', 'Disable'):
            self.assertNotIn(word, html)
        self.assertIsNone(v.page_agents('/agents/Bad_Id', {}, 's'))

    def test_settings_need_a_passkey_and_widen_ranges(self):
        with self.assertRaises(PermissionError):
            Views(passkey=False).agents_api('POST', ['agents', 'legal', 'settings'], {'lead_effort': 'medium'}, 's')
        v = Views()
        r = v.agents_api('POST', ['agents', 'legal', 'settings'], {'lead_model': 'opus', 'lead_effort': 'medium', 'budget_usd': '40', 'helpers_max': '1'}, 's')
        self.assertTrue(r['ok'])
        x = v.broker.agents.effective('legal')
        self.assertEqual(x['lead'], {'model': 'opus', 'effort': 'medium'})
        self.assertEqual(x['tuning']['effort'][0], 'medium')
        self.assertIn('opus', x['tuning']['lead_models'])
        self.assertEqual(x['limits']['budget_usd'], 40)
        self.assertEqual(x['helpers']['max'], 1)
        with self.assertRaises(ValueError):
            v.agents_api('POST', ['agents', 'health-records', 'settings'], {'lead_model': 'sol'}, 's')
        v.agents_api('POST', ['agents', 'legal', 'reset'], {}, 's')
        self.assertEqual(v.broker.agents.effective('legal')['lead']['model'], 'sonnet')   # 0.57.3: Legal's shipped lead
        with self.assertRaises(ValueError):
            v.agents_api('POST', ['agents', 'legal', 'delete'], {}, 's')

    def test_task_change_is_queued(self):
        v = Views(passkey=False)
        r = v.agents_api('POST', ['tasks', 'T-4', 'agent'], {'field': 'model', 'value': 'fable'}, 's')
        self.assertIn('Applies at its next work session', r['message'])
        self.assertEqual(v.broker.agents.pending_overrides('T-4')[0]['value'], 'fable')
        with self.assertRaises(ValueError):
            v.agents_api('POST', ['tasks', 'T-4', 'agent'], {'field': 'model', 'value': 'nope'}, 's')


class OwnAgentsPage(unittest.TestCase):
    """0.49.2: New agent (copy, form, description), your agent's page, tests, enable, archive, export, import."""

    def views(self, passkey=True):
        import agent_builder as ab
        import json as _json
        v = Views(passkey)
        def model(k, prompt):
            req = prompt.split('<REQUEST_DATA>\n', 1)[-1].split('\n</REQUEST_DATA>', 1)[0].lower()
            agent = 'creds' if 'license' in req else 'general'
            return _json.dumps({'agent': agent, 'confidence': 0.9, 'complexity': 2, 'stakes': 'low', 'sources': 1, 'leaves_box': False, 'actions': [], 'reason': 't'})
        v.broker.agents.selector = sel.Selector(key_reader=lambda: 'k', caller=model)
        fields = {'id': 'from-words', 'name': 'From words', 'use_for': 'Board and CAQH renewals.', 'instructions': 'Draft renewals.',
                  'connectors': {'research': 'read'}, 'lead_model': 'sonnet', 'lead_effort': 'medium', 'verifier_mode': 'auto', 'budget_usd': 3}
        script = iter([[('set_fields', fields)], [('done', {'summary': 'Ready.'})]])
        def caller(key, system, messages, tools, model=None):
            return {'content': [{'type': 'tool_use', 'id': 'c%d' % i, 'name': n, 'input': inp} for i, (n, inp) in enumerate(next(script))]}
        ab.Builder(v.broker.agents, key_reader=lambda: 'k', caller=caller)
        return v

    def test_new_page_and_copy_need_a_passkey(self):
        v = self.views()
        html, _ = v.page_agents('/agents/new', {}, 's')
        for words in ('Describe it', 'Copy an agent', 'Fill in a form', 'Import', 'conn_research'):
            self.assertIn(words, html)
        with self.assertRaises(PermissionError):
            self.views(passkey=False).agents_api('POST', ['agents', 'new'], {'mode': 'copy', 'from': 'legal', 'id': 'my-legal'}, 's')
        r = v.agents_api('POST', ['agents', 'new'], {'mode': 'copy', 'from': 'legal', 'id': 'my-legal', 'name': 'My legal'}, 's')
        self.assertFalse(r['enabled'])
        html, _ = v.page_agents('/agents', {}, 's')
        self.assertIn('yours, off', html)
        html, _ = v.page_agents('/agents/my-legal', {}, 's')
        for words in ('version 1', 'Enable', 'Dry run', 'Run the selection check', 'Archive', '/api/agents/my-legal/export'):
            self.assertIn(words, html)

    def test_form_tests_enable_archive(self):
        v = self.views()
        body = {'mode': 'form', 'id': 'creds', 'name': 'Creds', 'use_for': 'License and CAQH renewals.', 'not_for': 'Patient care.',
                'instructions': 'Keep licenses current; draft renewals.', 'rules': 'Drafts only.\nThe owner attests.', 'conn_research': 'read', 'conn_gmail': 'draft',
                'lead_model': 'sonnet', 'lead_effort': 'medium', 'helpers_max': '1', 'verifier_mode': 'auto', 'budget_usd': '4', 'health': 'no', 'auto': 'on'}
        v.agents_api('POST', ['agents', 'new'], body, 's')
        a = v.broker.agents.effective('creds')
        self.assertEqual(a['rules'], ['Drafts only.', 'The owner attests.'])
        self.assertEqual(a['tools']['connectors'], {'research': 'read', 'gmail': 'draft'})
        with self.assertRaises(ValueError):
            v.agents_api('POST', ['agents', 'creds', 'enable'], {'on': True}, 's')
        r = v.agents_api('POST', ['agents', 'creds', 'dryrun'], {'request': 'Email the board about my license renewal status.'}, 's')
        self.assertIn('Dry run (version 1)', r['message'])
        r = v.agents_api('POST', ['agents', 'creds', 'selcheck'], {'should': 'Renew my medical license.', 'should_not': 'Book a table for six.'}, 's')
        self.assertTrue(r['ok'] and 'passed' in r['message'], r['message'])
        r = v.agents_api('POST', ['agents', 'creds', 'enable'], {'on': True}, 's')
        self.assertTrue(r['enabled'])
        r = v.agents_api('POST', ['agents', 'creds', 'save'], {'name': 'Credentials', 'budget_usd': '6'}, 's')
        self.assertEqual(r['version'], 2)
        self.assertEqual(v.broker.agents.effective('creds')['limits']['budget_usd'], 6)
        exp = v.agents_api('GET', ['agents', 'creds', 'export'], {}, 's')
        self.assertEqual(exp['agent']['name'], 'Credentials')
        v.agents_api('POST', ['agents', 'creds', 'archive'], {}, 's')
        self.assertFalse(v.broker.agents.usable('creds'))
        r = v.agents_api('POST', ['agents', 'import'], {'file': __import__('json').dumps(exp)}, 's')
        self.assertFalse(r['enabled'])
        with self.assertRaises(ValueError):
            v.agents_api('POST', ['agents', 'legal', 'archive'], {}, 's')

    def test_description_draft(self):
        v = self.views()
        r = v.agents_api('POST', ['agents', 'draft'], {'description': 'An agent that keeps my board certification and CAQH current.'}, 's')
        did = r['id']
        self.assertEqual(r['status'], 'ready')
        html, _ = v.page_agents('/agents/draft/' + did, {}, 's')
        self.assertIn('Save as an agent', html)
        self.assertIn('Board and CAQH renewals.', html)
        html, _ = v.page_agents('/agents/new', {}, 's')
        self.assertIn(did, html)
        r = v.agents_api('POST', ['agents', 'draft', did, 'save'], {}, 's')
        self.assertEqual(r['agent'], 'from-words')
        self.assertFalse(r['enabled'])


if __name__ == '__main__':
    unittest.main()
