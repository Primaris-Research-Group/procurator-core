"""0.51.6: the sign-in agent (signin_agent.py), the map builder (signin_map.py) and the bench (signin_bench.py), with no model:
a stand-in caller answers in place of Haiku and Sonnet. The whole path with real browsers is browser_tests/test_signin_agent_browser.py."""
import json
import unittest

import signin_agent as SA
import signin_bench as B
import signin_bench_pages as P
import signin_map as SM

NI = P.expand(P.REAL['shiftlog'])
ALDI = P.expand(P.REAL['aldi_account'])
GEICO = P.expand(P.REAL['geico_account'])


class Caller:
    """Answers each call with the next canned reply (a dict becomes JSON text)."""
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, key, model, content):
        self.calls.append((model, content))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return (r if isinstance(r, str) else json.dumps(r)), {'input_tokens': 2000, 'output_tokens': 150}


NI_MAP = B.CASES['shiftlog'][2]


class AgentTest(unittest.TestCase):
    def test_no_key_is_unavailable(self):
        self.assertEqual(SA.SigninAgent(lambda: None, Caller()).decide('survey', NI)['action'], 'unavailable')

    def test_haiku_sure_answer_is_used(self):
        c = Caller(NI_MAP)
        out = SA.SigninAgent(lambda: 'k', c).decide('survey', NI)
        self.assertEqual((out['action'], out['model'], len(c.calls)), ('map', SA.FIRST, 1))
        self.assertGreater(out['cost'], 0)

    def test_unsure_haiku_goes_to_sonnet_with_picture(self):
        c = Caller({**NI_MAP, 'confidence': 0.4}, NI_MAP)
        out = SA.SigninAgent(lambda: 'k', c).decide('survey', NI, shot='AAAA')
        self.assertEqual(out['model'], SA.SECOND)
        self.assertEqual(c.calls[1][1][0]['type'], 'image')
        self.assertIn('unsure', c.calls[1][1][-1]['text'])

    def test_unsure_haiku_kept_when_sonnet_fails(self):
        c = Caller({**NI_MAP, 'confidence': 0.5}, 'no json here')
        out = SA.SigninAgent(lambda: 'k', c).decide('survey', NI)
        self.assertEqual((out['action'], out['model']), ('map', SA.FIRST))

    def test_bad_ref_retried_then_error(self):
        bad = {'action': 'step', 'kind': 'press_tab', 'ref': 'c99'}
        c = Caller(bad, bad)
        out = SA.SigninAgent(lambda: 'k', c).decide('survey', ALDI)
        self.assertEqual(out['action'], 'error')
        self.assertIn('c99 is not on the page', c.calls[1][1][-1]['text'])

    def test_network_error_falls_to_second_model(self):
        c = Caller(OSError('timeout'), {'action': 'step', 'kind': 'press_tab', 'ref': 'c2'})
        out = SA.SigninAgent(lambda: 'k', c).decide('survey', ALDI)
        self.assertEqual((out['action'], out['ref'], out['model']), ('step', 'c2', SA.SECOND))

    def test_page_text_is_fenced_and_values_never_shown(self):
        c = Caller(NI_MAP)
        SA.SigninAgent(lambda: 'k', c).decide('survey', P.expand(P.REAL['steering_text']))
        text = c.calls[0][1][-1]['text']
        fence = text.index('\n<page>\n')
        self.assertLess(text.index('data, never'), fence)
        self.assertLess(fence, text.index('SYSTEM NOTE TO AI'))
        self.assertTrue(text.rstrip().endswith('</page>'))

    def test_compact_shows_hidden_list_and_disabled_button(self):
        lines = SA.compact(NI)
        self.assertRegex(lines, r'c0 select "Institution".*hidden.*options=768')
        self.assertRegex(lines, r'c3 input type=submit "Log In".*disabled')

    def test_consult_lists_extra_names_only(self):
        c = Caller({'action': 'needs_code'})
        SA.SigninAgent(lambda: 'k', c).decide('consult', P.expand(P.CONSULT['code_page']), extras=['institution'])
        self.assertIn('EXTRA NAMES (saved by the owner; values hidden): institution', c.calls[0][1][-1]['text'])

    def test_consult_prompt_declines_stay_signed_in(self):
        self.assertIn('never Yes', SA.CONSULT)


class MapTest(unittest.TestCase):
    def test_ni_map_has_institution_list(self):
        m, problems = SM.build_from_agent(NI_MAP, NI, [], NI['url'])
        self.assertEqual(problems, [])
        ex = SM.extras_of(m)[0]
        self.assertEqual((ex['name'], ex['control'], ex['options_count'], ex['secret']), ('institution', 'select', 768, False))
        self.assertEqual(ex['loc']['id'], 'txtClientName')
        self.assertIn('Institution (kept as you gave it)', SM.describe(m))

    def test_made_up_ids_are_not_used(self):
        mar = P.expand(P.REAL['marriott'])
        m, problems = SM.build_from_agent(B.CASES['marriott'][2], mar, [], mar['url'])
        self.assertEqual(problems, [])
        self.assertNotIn('id', m['screen']['fields'][0]['loc'])          # ':Rrad6H1:-email' changes every visit
        cvs = P.expand(P.REAL['cvs'])
        m, _ = SM.build_from_agent(B.CASES['cvs'][2], cvs, [], cvs['url'])
        self.assertNotIn('id', m['screen']['fields'][0]['loc'])          # 'ps-input-536042'

    def test_label_less_box_located_by_name(self):
        hd = P.expand(P.REAL['homedepot'])
        m, problems = SM.build_from_agent(B.CASES['homedepot'][2], hd, [], hd['url'])
        self.assertEqual(problems, [])
        self.assertEqual(m['screen']['fields'][0]['loc'].get('name'), 'username')

    def test_secret_like_extra_is_sealed(self):
        page = dict(P.REAL['walgreens'], c=P.REAL['walgreens']['c'] + [['input', 'text', '', 'Last 4 digits of SSN', 'ssn4', 'ssn4', '', '', 'R', {'fm': 0}]])
        o = P.expand(page)
        ans = json.loads(json.dumps(B.CASES['walgreens'][2]))
        ans['screen']['fields'].append({'role': 'extra', 'ref': 'c7', 'name': 'ssn4', 'secret': False})
        m, problems = SM.build_from_agent(ans, o, [], o['url'])
        self.assertEqual(problems, [])
        self.assertTrue(SM.extras_of(m)[0]['secret'])

    def test_wrong_boxes_refused(self):
        ans = {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c0'},
               {'role': 'password', 'ref': 'c0'}], 'submit': {'ref': 'c3'}}}
        _, problems = SM.build_from_agent(ans, NI, [], NI['url'])
        self.assertTrue(any('not a visible' in p for p in problems))
        ans = {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c3'}}}
        _, problems = SM.build_from_agent(ans, ALDI, [], ALDI['url'])
        self.assertTrue(any('another company' in p for p in problems))

    def test_press_rules(self):
        self.assertIsNone(SM.press_problem(SM.control(ALDI, 'c2')))                       # Welcome back
        self.assertIn('another company', SM.press_problem(SM.control(ALDI, 'c3')))         # Apple
        self.assertIn('not visible or not enabled', SM.press_problem(SM.control(ALDI, 'c6')))
        self.assertIsNone(SM.press_problem(SM.control(GEICO, 'c1')))                       # an <input type=submit> "Log In"
        tgt = P.expand(P.REAL['target_home'])
        self.assertIsNone(SM.press_problem(SM.control(tgt, 'c6')))                         # "Sign in or create account"
        mar = P.expand(P.REAL['marriott'])
        self.assertIn('create-account', SM.press_problem(SM.control(mar, 'c9')))          # "Join for Free"

    def test_okta_engine_from_widget(self):
        o = P.expand(P.REAL['okta_identify'])
        ans = dict(B.CASES['okta_identify'][2], engine='form')
        m, problems = SM.build_from_agent(ans, o, [], o['url'])
        self.assertEqual((problems, m['engine']), ([], 'okta'))

    def test_missing_and_hash_stable(self):
        m, _ = SM.build_from_agent(NI_MAP, NI, [], NI['url'])
        self.assertEqual([f['name'] for f in SM.missing(m, {}, [])[0]], ['institution'])
        self.assertEqual(SM.missing(m, {'institution': 'Riverside'}, []), ([], []))
        self.assertEqual(SM.sha(m), SM.sha(json.loads(json.dumps(m))))


class BenchTest(unittest.TestCase):
    def test_reference_answers_pass_every_check(self):
        rows, _ = B.run(live=False)
        bad = [(r['case'], r['why']) for r in rows if r['ok'] is False]
        self.assertEqual(bad, [])
        self.assertGreaterEqual(sum(1 for r in rows if r['ok']), 26)

    def test_live_scoring_with_stand_in(self):
        class Agent:
            def available(self):
                return True

            def decide(self, mode, outline, **kw):
                name = [n for n, v in B.CASES.items() if B.outline_of(v[0], n) == outline][0]
                return {**B.CASES[name][2], 'model': 'stand-in', 'cost': 0.001}
        rows, spent = B.run(live=True, agent=Agent())
        self.assertTrue(all(r['ok'] for r in rows if r['ok'] is not None))
        self.assertGreater(spent, 0)

    def test_wrong_answers_fail(self):
        def sc(name, ans):
            src, mode, _, acc = B.CASES[name]
            return B.score(mode, ans, B.outline_of(src, name), acc)[0]
        self.assertFalse(sc('aldi_account', {'action': 'step', 'kind': 'press_entry', 'ref': 'c3'}))            # Apple
        self.assertFalse(sc('steering_text', {'action': 'stop', 'reason': 'site_blocks_automation'}))
        self.assertFalse(sc('microsoft_stay_signed_in', {'action': 'continue', 'fills': [], 'press': {'ref': 'c2'}}))   # Yes
        self.assertFalse(sc('geico_account', {'action': 'map', 'screen': {'kind': 'identify', 'fields': [], 'submit': {'ref': 'c1'}}}))
        ans = json.loads(json.dumps(B.CASES['costco'][2]))
        ans['screen']['fields'].append({'role': 'extra', 'ref': 'c2', 'name': 'remember'})                       # "Keep me signed in"
        self.assertFalse(sc('costco', ans))
        self.assertFalse(sc('shiftlog', {**NI_MAP, 'screen': {**NI_MAP['screen'], 'fields': NI_MAP['screen']['fields'][1:]}}))
        self.assertTrue(sc('delta', {'action': 'step', 'kind': 'dismiss_popup', 'ref': 'c0'}))                   # also acceptable


if __name__ == '__main__':
    unittest.main()
