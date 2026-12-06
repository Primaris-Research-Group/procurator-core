"""0.56.3 workflow fixes (Dec 6 2026 triage of tasks T-72 to T-74): the broker side.

F1  the verifier's stakes are recorded on the run setup, a high-stakes check is budgeted for Opus, and a health task's Claude
    verifier follows the stakes (Opus for high, Sonnet otherwise; never the lead's own model).
The other fixes add their tests below as they land.
"""
import json
import tempfile
import unittest
from pathlib import Path

import agent_profiles as ap
import agent_select as sel
import agent_tune as tune
import connectors


def store(caller=None, key='k', d=None):
    d = d or Path(tempfile.mkdtemp())
    return ap.Agents(d / 'agents.sqlite3', registry=connectors.Registry(), selector=sel.Selector(key_reader=(lambda: key), caller=caller or (lambda k, t: '{}')),
                     tuner=tune.Tuner(), now=lambda: 1000.0)


def answer(agent, conf=0.9, cx=3, stakes='medium', sources=1, leaves=False, actions=(), reason='test'):
    return lambda k, t: json.dumps({'agent': agent, 'confidence': conf, 'complexity': cx, 'stakes': stakes, 'sources': sources,
                                    'leaves_box': leaves, 'actions': list(actions), 'reason': reason})


class VerifierStakes(unittest.TestCase):
    def test_stakes_ride_on_the_verifier_and_a_high_stakes_check_costs_more(self):
        high = store(caller=answer('general', stakes='high')).plan('T-1', 'Write up the repair history for the review board')
        med = store(caller=answer('general', stakes='medium')).plan('T-2', 'Write up the repair history for the review board')
        self.assertTrue(high['verifier']['on'] and med['verifier']['on'])
        self.assertEqual(high['verifier']['stakes'], 'high')
        self.assertEqual(med['verifier']['stakes'], 'medium')
        a = store().effective('general')
        t = tune.Tuner()
        b_high = t.tune(a, {'agent': 'general', 'complexity': 3, 'stakes': 'high', 'sources': 1})['budget_usd']
        b_off = t.tune(a, {'agent': 'general', 'complexity': 3, 'stakes': 'low', 'sources': 1})['budget_usd']
        self.assertGreaterEqual(b_high, b_off)

    def test_health_verifier_follows_the_stakes_and_never_the_leads_model(self):
        s = ap.Agents.setup_problems
        a = store()
        def conv(lead, stakes):
            setup = {'health': True, 'tools': ['x'], 'lead': {'model': lead}, 'verifier': {'on': True, 'model': 'other-family', 'stakes': stakes}}
            self.assertEqual(s(a, setup), [])
            return setup['verifier']['model']
        self.assertEqual(conv('chat', 'high'), 'opus')
        self.assertEqual(conv('chat', 'medium'), 'sonnet')
        self.assertEqual(conv('opus', 'high'), 'sonnet')
        self.assertEqual(conv('sonnet', 'medium'), 'opus')
        self.assertEqual(conv('chat', None), 'opus')     # unknown stakes keep the earlier choice


if __name__ == '__main__':
    unittest.main()
