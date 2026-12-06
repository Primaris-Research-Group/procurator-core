"""0.56.3 workflow fixes (Dec 6 2026 triage of tasks T-72 to T-74): the broker side.

F1  the verifier's stakes are recorded on the run setup, a high-stakes check is budgeted for Opus, and a health task's Claude
    verifier follows the stakes (Opus for high, Sonnet otherwise; never the lead's own model).
F3  a lead that can open a browser can close one, only one its task opened; read-only roles stay read-only.
F4  a short request to change the text just given stays in chat; the routing model sees up to 3,000 characters of it.
F7  the Correspondence agent's verifier is on for medium and high stakes, off for low; its instructions integrate edits and
    look up recipients in the owner's own mail and directory first.
The other fixes add their tests below as they land.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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



class BrowserPair(unittest.TestCase):
    def test_open_brings_close_for_the_lead_only(self):
        a = store(caller=answer('correspondence', stakes='medium'))
        s = a.plan('T-1', 'Draft a notice to the managing agent and find their addresses')
        self.assertEqual(s['agent'], 'correspondence')
        self.assertIn('web_browser_open', s['tools'])
        self.assertIn('web_browser_close', s['tools'], 'whoever can open can close')
        self.assertNotIn('web_browser_close', s['verifier_tools'])
        self.assertNotIn('web_browser_close', s['helper_tools'])

    def test_a_task_closes_only_a_browser_it_opened(self):
        from broker import Broker
        from test_broker import Provider
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        env = patch.dict('os.environ', {'WEB_CLOUD_BROWSERS': '1'}); env.start(); self.addCleanup(env.stop)
        b = Broker(Path(tmp.name) / 'test.sqlite3', Provider())
        owners = b.call('open', {'request_id': 'owner-open-1', 'url': 'practice'})
        with self.assertRaisesRegex(ValueError, 'was not opened by this task'):
            b.call('close', {'id': owners['id'], '_work': {'holder': 'T-5', 'title': 'Notice'}})
        self.assertEqual(b.call('close', {'id': owners['id']})['status'], 'closed', 'the owner still closes it')
        mine = b.call('open', {'request_id': 'task-open-5', 'url': 'practice', '_work': {'holder': 'T-5', 'title': 'Notice'}})
        self.assertEqual(b.call('close', {'id': mine['id'], '_work': {'holder': 'T-5', 'title': 'Notice'}})['status'], 'closed')



DRAFT = ('I am writing about the heating in the flat, which has not worked since the first week of the month. '
         'Two engineers have visited and the radiators in both bedrooms are still cold; the second visit ended without a repair. '
         'The lease makes the heating the landlord\'s responsibility, and I have kept the dates of every call and every visit. '
         'Please confirm in writing when the repair will be done and who is responsible for it.\n\nClosed the Outlook browser on your PC.')


class Rewrites(unittest.TestCase):
    def router(self, answer):
        import answer_route as ar
        calls = []
        def caller(k, text):
            calls.append(text)
            return answer
        r = ar.Router(key_reader=lambda: 'k', caller=caller, state_get=lambda k, d=None: d, state_set=lambda k, v: None, now=lambda: 5.0)
        r.calls = calls
        return r

    def task(self):
        return {'mode': 'task', 'follow_up': False, 'deliverable': 'draft', 'specialist': False, 'sources': 1, 'stakes': 'medium',
                'title': 'Draft heating complaint', 'confidence': 0.9, 'reason': 'test'}

    def test_the_t74_message_stays_in_chat_without_a_model_call(self):
        r = self.router(self.task())
        for text in ('Okay can you frame this in a way that the managing agent or the landlord would take seriously',
                     'Please reword it so it sounds less upset', 'Also state that the bedrooms are below 16 degrees at night',
                     'Shorten it to two paragraphs please'):
            d = r.route(text, DRAFT)
            self.assertEqual((d['mode'], d['by'], d['reason']), ('chat', 'rule', 'a change to the text just given'), text)
        self.assertEqual(r.calls, [])

    def test_new_work_still_goes_to_the_model(self):
        r = self.router(self.task())
        d = r.route('Let us make the email for the managing agent, the landlord and the housing office about this repair', DRAFT)
        self.assertEqual(d['mode'], 'task')
        self.assertEqual(len(r.calls), 1)
        self.assertIn('Closed the Outlook browser', r.calls[0], 'the whole previous turn is in the prompt')
        r2 = self.router(self.task())
        self.assertEqual(r2.route('Can you reword the letter to the panel I sent you yesterday', 'Done.')['mode'], 'task', 'no long reply to revise: the model decides')

    def test_the_prompt_takes_3000_characters_of_the_reply(self):
        import answer_route as ar
        p = ar.prompt('Write it up', 'x' * 2000 + 'START' + 'y' * 2900)
        self.assertIn('y' * 2900, p)
        self.assertIn('reword, reframe, shorten, add to or restate', p)



class Correspondence(unittest.TestCase):
    def test_verifier_by_stakes(self):
        on = {st: store(caller=answer('correspondence', stakes=st)).plan('T-1', 'Draft the reply to the panel about the hearing date')['verifier'] for st in ('low', 'medium', 'high')}
        self.assertFalse(on['low']['on'])
        self.assertTrue(on['medium']['on'] and on['high']['on'])
        self.assertEqual(on['high']['stakes'], 'high')
        self.assertIn('Each statement of fact against its source', on['high']['checks'])

    def test_instructions_and_manifest(self):
        a = store()
        self.assertEqual(a.load_problems, [])
        c = a.effective('correspondence')
        self.assertIn('remove what it now repeats', c['instructions'])
        self.assertIn('the work Outlook directory', c['instructions'])
        self.assertEqual(c['verifier']['mode'], 'auto')


if __name__ == '__main__':
    unittest.main()
