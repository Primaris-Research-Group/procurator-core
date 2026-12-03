"""0.51.6: the vault's sign-in maps on the droplet side (signin_vault.py): the survey with the sign-in agent, extra fields asked in
chat, what the machine is sent, and the approval binding. The page is the real ShiftLog sign-in page's outline
(signin_bench_pages.py); the machine and the agent are stand-ins (the real ones: browser_tests/test_signin_agent_browser.py)."""
import json
import unittest

import signin_bench as B
import signin_bench_pages as P
import signin_map as SM
import test_signin_vault as TSV

NI_URL, NI_ORIGIN = 'https://www.shiftlog.example/Login/Login.aspx', 'https://www.shiftlog.example'
NI = P.expand(P.REAL['shiftlog'])
NI_MAP = B.CASES['shiftlog'][2]


class Agent:
    def __init__(self, *answers, ok=True):
        self.answers, self.ok, self.calls = list(answers), ok, []

    def available(self):
        return self.ok

    def decide(self, mode, outline, **kw):
        self.calls.append((mode, outline.get('url')))
        return {**self.answers.pop(0), 'model': 'stand-in', 'cost': 0.002}


class Maps(unittest.TestCase):
    setUp, machine, offer, pair, approve = TSV.Vault.setUp, TSV.Vault.machine, TSV.Vault.offer, TSV.Vault.pair, TSV.Vault.approve

    def ready(self, version='1.7.0', agent=None):
        (self.lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': self.t[0] * 1000, 'version': version}))
        self.pair()
        eid = 'a1b2c3d4e5f60718'
        self.v.entry_add({'id': eid, 'site': 'shiftlog', 'label': 'ShiftLog', 'login_url': NI_URL, 'origins': [NI_ORIGIN], 'mode': 'stored',
                          'sealed': {'mac': TSV.blob(eid)}})
        self.v.run_async = lambda fn, *a: fn(*a)
        if agent:
            self.v.agent = agent
        self.answer['survey_outline'] = {'ok': True, 'outline': NI, 'origin': NI_ORIGIN, 'shot': None}
        self.answer['prepare'] = {'ok': True, 'origin': NI_ORIGIN, 'nonce': 'N' * 43, 'expires': int(self.t[0]) + 180, 'step': 'password',
                                  'mode': 'stored', 'map_ok': True, 'picked': {'institution': 'Riverside Columbus Regional - PCR'}}

    def go(self):
        return self.v.signin({'site': 'shiftlog', 'session_id': 's1'})

    def test_survey_asks_for_the_institution_then_sends_the_map(self):
        agent = Agent(NI_MAP)
        self.ready(agent=agent)
        out = self.go()
        self.assertEqual(agent.calls, [('survey', NI_URL)])
        self.assertEqual(out['status'], 'needs_owner_info')
        self.assertRegex(out['ask_owner'], r'"Institution" \(a list of 768 choices; for example Abington')
        self.assertIn('web_vault_extra site=shiftlog name=institution', out['ask_owner'])
        self.assertNotIn('prepare', [j['action'] for j in self.jobs], 'nothing is prepared before the owner answers')
        self.assertEqual(self.v.map_for('shiftlog')['source'], 'agent')

        with self.assertRaisesRegex(ValueError, 'no extra field named "pin"'):
            self.v.set_extra({'site': 'shiftlog', 'name': 'pin', 'value': '1234'})
        with self.assertRaisesRegex(ValueError, 'too long'):
            self.v.set_extra({'site': 'shiftlog', 'name': 'institution', 'value': 'x' * 121})
        self.assertTrue(self.v.set_extra({'site': 'shiftlog', 'name': 'institution', 'value': 'Riverside'})['saved'])

        out = self.go()
        self.assertEqual(out['status'], 'waiting_for_owner')
        prep = [j for j in self.jobs if j['action'] == 'prepare'][-1]
        self.assertEqual(prep['extras'], {'institution': 'Riverside'})
        self.assertEqual(prep['map']['screen']['fields'][0]['loc']['id'], 'txtClientName')
        r = self.v._req(out['request'])
        self.assertEqual(r['map_sha'], SM.sha(prep['map']))
        self.assertEqual(r['extras_sha'], SM.sha({'institution': 'Riverside'}))
        req = json.loads(TSV.SV.fill_request(*self._fill_args(r)))
        self.assertEqual((req['map'], req['extras']), (r['map_sha'], r['extras_sha']))
        self.assertEqual(len(agent.calls), 1, 'a saved map is not read again')

    def _fill_args(self, r):
        import inspect
        params = list(inspect.signature(TSV.SV.fill_request).parameters)
        vals = {'rid': r['id'], 'request': r['id'], 'entry': r['entry'], 'machine': r['machine'], 'origin': r['origin'], 'nonce': r['nonce'],
                'expires': int(r['expires']), 'mode': r['mode'], 'step': r['step'], 'map_sha': r['map_sha'], 'extras_sha': r['extras_sha']}
        return [vals.get(p, '') for p in params]

    def test_secret_like_extra_is_never_asked_in_chat(self):
        page = dict(P.REAL['walgreens'], u=NI_URL, c=P.REAL['walgreens']['c'] + [['input', 'text', '', 'PIN', 'pin', 'pin', '', '', 'R', {'fm': 0}]])
        ans = json.loads(json.dumps(B.CASES['walgreens'][2]))
        ans['screen']['fields'].append({'role': 'extra', 'ref': 'c7', 'name': 'pin'})
        self.ready(agent=Agent(ans))
        self.answer['survey_outline'] = {'ok': True, 'outline': P.expand(page), 'origin': NI_ORIGIN}
        out = self.go()
        self.assertEqual(out['status'], 'needs_owner_info')
        self.assertIn('private: never ask for it in chat', out['ask_owner'])
        with self.assertRaisesRegex(ValueError, 'private'):
            self.v.set_extra({'site': 'shiftlog', 'name': 'pin', 'value': '1234'})

    def test_old_worker_gets_no_map_and_no_survey(self):
        agent = Agent(NI_MAP)
        self.ready(version='1.6.1', agent=agent)
        out = self.go()
        self.assertEqual((out['status'], agent.calls), ('waiting_for_owner', []))
        self.assertNotIn('map', [j for j in self.jobs if j['action'] == 'prepare'][-1])

    def test_no_model_key_uses_the_machines_own_reading(self):
        self.ready(agent=Agent(ok=False))
        draft = {'fields': [{'role': 'user_id', 'label': 'Username', 'loc': {'tag': 'input', 'id': 'txtUsername', 'label': 'Username'}},
                            {'role': 'password', 'label': 'Password', 'loc': {'tag': 'input', 'type': 'password', 'id': 'txtPassword', 'label': 'Password'}}],
                 'extras': [{'label': 'Institution', 'control': 'select', 'options_count': 768, 'sample': ['Abington Memorial Hospital - AMH'],
                             'loc': {'tag': 'select', 'id': 'txtClientName', 'label': 'Institution'}}],
                 'submit': {'label': 'Log In', 'loc': {'tag': 'input', 'type': 'submit', 'id': 'btnLoginNew', 'label': 'Log In'}}}
        self.answer['prepare'] = {**self.answer['prepare'], 'draft': draft, 'map_ok': False}
        out = self.go()
        self.assertEqual(out['status'], 'needs_owner_info')
        self.assertIn('Institution', out['ask_owner'])
        self.assertEqual(self.v.map_for('shiftlog')['source'], 'machine')
        self.assertEqual(self.jobs[-1]['action'], 'cancel')

    def test_agent_stop_refuses_without_preparing(self):
        self.ready(agent=Agent({'action': 'stop', 'reason': 'site_blocks_automation', 'why': 'The page says automated access is not allowed.'}))
        out = self.go()
        r = self.v._req(out['request'])
        self.assertEqual(r['state'], 'refused')
        self.assertIn('site_blocks_automation', r['reason'])
        self.assertNotIn('prepare', [j['action'] for j in self.jobs])

    def test_map_on_another_address_is_kept_but_refused(self):
        self.ready(agent=Agent(NI_MAP))
        self.answer['survey_outline'] = {**self.answer['survey_outline'], 'origin': 'https://sso.example-hospital.org'}
        out = self.go()
        r = self.v._req(out['request'])
        self.assertEqual(r['state'], 'refused')
        self.assertIn('sign_in_on_other_address https://sso.example-hospital.org', r['reason'])
        self.assertIsNotNone(self.v.map_for('shiftlog'))

    def test_changed_page_reads_again_once(self):
        agent = Agent(NI_MAP, NI_MAP)
        self.ready(agent=agent)
        self.go()
        self.v.set_extra({'site': 'shiftlog', 'name': 'institution', 'value': 'Riverside'})
        good = self.answer['prepare']
        calls = {'n': 0}

        def machine(m, op, payload, timeout=60, grace=20):
            if payload['action'] == 'prepare':
                calls['n'] += 1
                if calls['n'] == 1:
                    self.jobs.append(payload)
                    return json.dumps({'ok': False, 'error': 'sign-in page refused: map_mismatch field user_id: field_not_found'}), 'ok'
            return TSV.Vault.machine(self, m, op, payload, timeout, grace)
        self.b.lanes.submit = machine
        self.answer['prepare'] = good
        out = self.go()
        self.assertEqual(out['status'], 'waiting_for_owner')
        self.assertEqual(len(agent.calls), 2, 'the page was read again once')


    def test_a_second_map_that_does_not_fit_falls_back_to_the_machines_own_search(self):
        """0.51.16 (Lakeview MyChart, Nov 26): the saved map failed, the agent's new map failed too, and the request ended as
        "page changed". Now the machine's own search (no map) is tried once; nothing was typed by either map check."""
        agent = Agent(NI_MAP, NI_MAP)
        self.ready(agent=agent)
        self.go()
        self.v.set_extra({'site': 'shiftlog', 'name': 'institution', 'value': 'Riverside'})
        good = self.answer['prepare']
        seen = []

        def machine(m, op, payload, timeout=60, grace=20):
            if payload['action'] == 'prepare':
                seen.append('map' if payload.get('map') else 'own')
                if payload.get('map'):
                    self.jobs.append(payload)
                    return json.dumps({'ok': False, 'error': 'sign-in page refused: map_mismatch user_id_box_not_usable (user_id)'}), 'ok'
            return TSV.Vault.machine(self, m, op, payload, timeout, grace)
        self.b.lanes.submit = machine
        self.answer['prepare'] = good
        out = self.go()
        self.assertEqual(seen, ['map', 'map', 'own'], 'saved map, the agent\'s new map, then the machine\'s own search')
        self.assertEqual(out['status'], 'waiting_for_owner')
        self.assertEqual(len(agent.calls), 2, 'the page was read again once, not more')

if __name__ == '__main__':
    unittest.main()
