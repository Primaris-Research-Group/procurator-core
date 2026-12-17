"""0.57.3 (Dec 11 2026): cheaper legal research, from the Dec 10 live tests.

T-101 ran Legal on Opus at xhigh with a $30 cap and cost $12.53; T-104 ran on Sonnet and cost $3.82 at similar rigor. T-106, the
continuation of a Legal task, ran as General because the selection model could not be reached. These tests hold the owner's
decisions of Dec 11: Legal leads on Sonnet, Opus drafts filings or goes deep when asked, no automatic xhigh, the budget stays in
Legal's $2-$12 range, and a follow-up keeps the agent of the task it continues.
"""
import json
import unittest

import agent_profiles as ap
import agent_select as sel
import agent_tune as tune
from test_agents import store, answer


def boom(*a, **k):
    raise RuntimeError('HTTP 400 credit balance is too low')


class LegalDefaults(unittest.TestCase):
    def tuned(self, request='', **pick):
        a = store()
        base = {'complexity': 3, 'stakes': 'medium', 'sources': 1, 'leaves_box': False, 'actions': []}
        base.update(pick)
        base['drafting'] = bool(ap.DRAFT_RE.search(request))
        base['deep'] = bool(ap.DEEP_RE.search(request))
        base['research'] = bool(ap.RESEARCH_RE.search(request))   # 0.58.2
        return tune.Tuner().tune(a.effective('legal'), base, models=ap.models())

    def test_research_runs_on_sonnet_at_high_at_most(self):
        # 0.58.2 (Dec 16, owner): tasks think at medium at most; "research this" in the request lifts the limit, never above high.
        s = self.tuned('Can Fulton County hear the Harlow refund claim?', complexity=5, stakes='high', sources=3)
        self.assertEqual(s['lead'], {'model': 'sonnet', 'effort': 'medium'})
        s = self.tuned('Research this: can Fulton County hear the Harlow refund claim?', complexity=5, stakes='high', sources=3)
        self.assertEqual(s['lead'], {'model': 'sonnet', 'effort': 'high'})
        self.assertLessEqual(s['budget_usd'], 12)
        self.assertEqual(s['base_budget'], 6.0)
        self.assertFalse(s['drafting'])

    def test_drafting_a_filing_runs_on_opus_at_the_top_of_the_range(self):
        for req in ('Draft a complaint against Harlow Law Firm LLC for Fulton magistrate court',
                    'Work on 2 and 3 (propose a reason for why Fulton and build a claim around the evidence in my drive)',
                    'Please prepare the demand letter to the firm'):
            s = self.tuned(req, complexity=4, stakes='high')
            self.assertEqual(s['lead']['model'], 'opus', req)
            self.assertEqual(s['budget_usd'], 12, req)
            self.assertTrue(s['drafting'], req)
            self.assertIn('draft model', s['reasons']['model'])

    def test_depth_on_request_only(self):
        self.assertEqual(self.tuned('Go deep on Georgia long-arm jurisdiction over the firm')['lead']['model'], 'opus')
        self.assertEqual(self.tuned('Is the firm registered in Georgia?')['lead']['model'], 'sonnet')

    def test_owner_model_choice_still_wins(self):
        a = store()
        s = tune.Tuner().tune(a.effective('legal'), {'complexity': 3, 'stakes': 'high', 'drafting': True}, hints={'model': 'sonnet', 'effort': 'xhigh'},
                              models=ap.models())
        self.assertEqual(s['lead'], {'model': 'sonnet', 'effort': 'xhigh'})

    def test_shipped_legal_file(self):
        a = store()
        x = a.effective('legal')
        self.assertEqual(x['lead'], {'model': 'sonnet', 'effort': 'high'})
        self.assertEqual(x['draft_model'], 'opus')
        self.assertEqual(x['tuning']['auto_models'], ['sonnet'])
        self.assertEqual(x['tuning']['effort'], ['medium', 'high'])
        self.assertEqual(x['limits']['budget_usd'], 6.0)
        self.assertEqual(ap.check_builtins(), [])


class Continuation(unittest.TestCase):
    def test_a_follow_up_keeps_the_agent_and_selection_is_not_asked(self):
        a = store(caller=answer('legal'))
        a.plan('T-5', 'Which Harlow entity should I name?', matter='harlow-refund')
        a.selector.caller = boom
        s = a.plan('T-6', 'And what about service by certified mail?', continues='T-5')
        self.assertEqual(s['agent'], 'legal')
        self.assertEqual(s['pick']['by'], 'continues')
        self.assertIn('continues T-5', s['pick']['reason'])

    def test_unknown_earlier_task_falls_back_to_selection(self):
        a = store(caller=answer('deep-research'))
        s = a.plan('T-7', 'Compare three standing desks for my office', continues='T-404')
        self.assertEqual(s['agent'], 'deep-research')

    def test_broker_action_passes_continues(self):
        a = store(caller=answer('legal'))
        a.plan('T-1', 'Research the Georgia venue statute', matter='harlow-refund')
        a.selector.caller = boom
        s = a.call('agent_plan', {'task': 'T-2', 'request': 'and the magistrate limit?', 'continues': 'T-1'}, privileged=True)
        self.assertEqual(s['agent'], 'legal')
        s2 = a.call('agent_plan', {'task': 'T-3', 'request': 'and the magistrate limit?', 'continues': 'DROP TABLE'}, privileged=True)
        self.assertNotEqual(s2['pick']['by'], 'continues')


class SelectorDown(unittest.TestCase):
    def test_legal_words_go_to_legal_when_the_model_cannot_answer(self):
        a = store(caller=boom)
        s = a.plan('T-9', 'Can a Georgia court reach the law firm for my refund lawsuit?')
        self.assertEqual(s['agent'], 'legal')
        self.assertIn('legal words', s['pick']['reason'])

    def test_other_requests_still_go_to_general(self):
        a = store(caller=boom)
        self.assertEqual(a.plan('T-10', 'Find three good standing desks under $400')['agent'], 'general')


if __name__ == '__main__':
    unittest.main()
