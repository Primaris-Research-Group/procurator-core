"""0.59.9 (owner, Dec 26): "the main assistant does all tasks unless specifically requested by the user".

The Dec 26 chat: a request to review a project's guidelines and fold them into a manual was started as a Deep research task
(T-159), the owner's correction started another (T-160), and "can you do the review yourself and not assign it as a background
task?" would itself have been read as a request for a task. Plugin side: integrations/web-plugin/routing0599.test.mjs."""
import json
import os
import unittest

import answer_route as ar

FIX = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web-plugin', 'fixtures', 'routing0599.json'), encoding='utf-8'))
MANUAL = FIX['not_asks'][0]


def router(state=None, taint=None, matter_of=None):
    st = state if state is not None else {}
    calls = []

    def caller(key, text):
        calls.append(text)
        return {'mode': 'task', 'follow_up': False, 'deliverable': 'research', 'specialist': True, 'sources': 3, 'stakes': 'high', 'title': 'Manual', 'confidence': 0.95, 'reason': 'x'}
    r = ar.Router(key_reader=lambda: 'k', caller=caller, taint=taint, state_get=lambda k, d=None: st.get(k, d), state_set=st.__setitem__, now=lambda: 5.0, matter_of=matter_of)
    r.calls, r.st = calls, st
    return r


class AskIsTheDefault(unittest.TestCase):
    def test_the_dec_26_request_stays_with_the_main_assistant_and_no_model_is_asked(self):
        r = router()
        d = r.route(MANUAL)
        self.assertEqual((d['mode'], d['by'], d['policy']), ('chat', 'rule', 'ask'))
        self.assertIn('the main assistant does the work', d['reason'])
        self.assertEqual(r.calls, [], 'no routing model call in "ask"')

    def test_a_box_that_never_chose_or_chose_auto_before_this_release_is_on_ask(self):
        self.assertEqual(router().mode(), 'ask')
        self.assertEqual(router({'routing': 'auto'}).mode(), 'ask')
        self.assertEqual(router({'routing': 'off'}).mode(), 'off')
        self.assertEqual(router({'routing': 'auto', 'routing_mode': 'auto'}).mode(), 'auto')
        self.assertEqual(router({'routing_mode': 'whatever'}).mode(), 'ask')

    def test_every_sentence_of_the_shared_list(self):
        r = router()
        for t in FIX['asks']:
            d = r.route(t)
            self.assertEqual((d['mode'], d['by']), ('task', 'owner'), t)
            self.assertTrue(d['asked'], t)
        for t in FIX['not_asks']:
            self.assertEqual(r.route(t)['mode'], 'chat', t)
        for t in FIX['refusals']:
            d = r.route(t)
            self.assertEqual((d['mode'], d['by'], d.get('self')), ('chat', 'owner', True), t)
        self.assertEqual(r.calls, [])

    def test_do_it_yourself_wins_in_every_mode_even_over_the_words_background_task(self):
        said = 'Can you do the review yourself and not assign it as a background task?'
        for st in ({}, {'routing_mode': 'auto'}):
            r = router(st)
            d = r.route(said)
            self.assertEqual((d['mode'], d['by'], d.get('self')), ('chat', 'owner', True), st)
            self.assertEqual(r.calls, [])

    def test_an_ask_carries_the_model_and_a_short_one_is_marked(self):
        r = router()
        d = r.route(FIX['asks'][0])
        self.assertEqual((d['model'], d['short_ask'], d['reason']), ('opus', False, 'you asked for a background task'))
        self.assertTrue(r.route('make it a task')['short_ask'])
        self.assertNotIn('model', r.route('Start a task to compare the three leases'))
        # naming a model alone no longer starts a task (it did until 0.59.8: T-160)
        d = r.route('Use terra 6.1 for this and summarize the guidelines for me please, with the main points first')
        self.assertEqual(d['mode'], 'chat')

    def test_yes_to_an_offer_lets_the_chat_start_the_task_and_a_plain_yes_does_not(self):
        r = router()
        offer = 'I read the first three sections. The rest is long. Want me to finish it as a background task?'
        d = r.route('yes', offer)
        self.assertEqual((d['mode'], d.get('task_ok')), ('chat', True))
        self.assertEqual((r.route('sí', 'Es largo. ¿Lo termino como tarea en segundo plano?').get('task_ok')), True)
        self.assertIsNone(r.route('yes', 'Done. Anything else?').get('task_ok'))
        self.assertIsNone(r.route('yes', 'x' * 900 + ' a background task could do this ' + 'y' * 800).get('task_ok'), 'only an offer at the end of the reply')

    def test_health_details_are_never_moved_even_when_asked(self):
        r = router(taint=lambda text: 'a1c' in text.lower())
        d = r.route('Research my A1c results and the lab trend as a background task')
        self.assertEqual((d['mode'], d['by'], d.get('self')), ('chat', 'rule', True))

    def test_a_matter_points_the_chat_to_its_sheet_and_never_makes_a_task_by_itself(self):
        m = lambda text: {'matter': 'heating-repair', 'title': 'Heating repair', 'folder': 'Heating'} if 'heating' in text.lower() else None
        long = ('Please write me a report on the heating repair with the timeline of every visit, what each technician said, what was replaced, '
                'and what is still broken, as a Google Doc.')
        d = router(matter_of=m).route(long)
        self.assertEqual((d['mode'], d['matter'], d['matter_folder']), ('chat', 'heating-repair', 'Heating'))
        d = router(matter_of=m).route('Write a short letter to the building manager about the heating repair, friendly, asking when the part arrives')
        self.assertEqual(d['mode'], 'chat')
        d = router({'routing_mode': 'auto'}, matter_of=m).route(long)       # "auto" keeps the 0.56.4 rule
        self.assertEqual(d['mode'], 'task')
        d = router(matter_of=m).route(long + ' Do it as a background task.')
        self.assertEqual((d['mode'], d['by'], d['matter']), ('task', 'owner', 'heating-repair'))

    def test_heavy_work_starts_a_task_by_itself(self):
        # owner, Dec 26: "tasks are first done by the chat AI, unless deemed to be very heavy (defined as legal tasks, research
        # tasks, data analysis involving 25+ documents)"
        r = router()
        for text, kind in (('Draft a demand letter to the landlord about the heating repair, firm but polite, citing the lease', 'legal'),
                           ('Review my lease agreement and tell me which clauses are unusual, then prepare a legal memo', 'legal'),
                           ('Please research the best home battery systems for a 2,000 sq ft house and compare the top five', 'research'),
                           ('Do a deep research on GLP-1 agonists and renal outcomes, last five years of trials', 'research'),
                           ('Investiga las opciones de seguro de mascotas para mi gato y compara las tres mejores', 'research'),
                           ('Analyze these 40 invoices from the Northwind plant and tell me which ones were paid late', 'documents'),
                           ('Go through all 120 emails from the training program and summarize every deadline they mention', 'documents')):
            d = r.route(text)
            self.assertEqual((d['mode'], d['by'], d.get('heavy')), ('task', 'rule', kind), text)
            self.assertTrue(d['reason'].startswith('heavy work: '), d['reason'])
        self.assertEqual(r.route('Analyze these 40 invoices from the Northwind plant and tell me which ones were paid late')['reason'], 'heavy work: an analysis of 40 documents')
        self.assertEqual(r.calls, [], 'read in code, no model call')

    def test_what_is_not_heavy_stays_with_the_chat(self):
        r = router()
        for text in (FIX['not_asks'][0],                                                              # the Harbor manual (T-159)
                     'Can you summerize your findings into a single readable Google doc for me read regarding the task',     # T-162
                     'Okay now compare the harbor task and the survey task',
                     'What is the statute of limitations for a lease dispute in Ohio?',             # a question about the law is not legal work
                     'What did the lawyer say about the arbitration date in his last email?',
                     'Open the Example Research Group page and tell me what the research section says',
                     'Check my research paper draft in Drive and tell me the word count of each section',
                     'Summarize these 5 documents for me and put the result in a Google Doc please',
                     'Analyze these 24 invoices from the Northwind plant and tell me which were paid late',
                     'Read the 30 pages of the handbook and tell me what the leave policy says',          # pages of one document
                     'I am interested in a job at Example Labs, draft a cover letter for the analyst position'):
            d = r.route(text)
            self.assertEqual((d['mode'], d.get('heavy')), ('chat', None), text)
        # heavy, but the owner says to do it here: his word wins
        d = r.route('Research the best home battery systems for my house, but do it yourself, not as a background task')
        self.assertEqual((d['mode'], d['by']), ('chat', 'owner'))
        # a change to the text just given is never heavy
        reply = 'Dear Mr. Hale, ' + 'x' * 400
        self.assertEqual(r.route('Reword the demand letter so it is shorter', reply)['reason'], 'a change to the text just given')
        # health details stay in chat even when the work is heavy
        r2 = router(taint=lambda text: 'a1c' in text.lower())
        self.assertEqual(r2.route('Please research what my A1c of 8.1 means for the next five years and compare treatment options')['mode'], 'chat')
        # asked for and heavy: the owner's ask is the reason, and the kind rides along for the model
        d = r.route(FIX['asks'][0])
        self.assertEqual((d['by'], d.get('heavy'), d.get('model')), ('owner', 'legal', 'opus'))

    def test_auto_is_the_behaviour_until_0_59_8(self):
        r = router({'routing_mode': 'auto'})
        d = r.route(MANUAL)
        self.assertEqual((d['mode'], d['by'], d['policy']), ('task', 'model', 'auto'))
        self.assertEqual(len(r.calls), 1)

    def test_the_setting(self):
        r = router()
        self.assertEqual(r.call('routing_get', {}, True)['mode'], 'ask')
        self.assertEqual(r.call('routing_set', {'mode': 'auto'}, True), {'mode': 'auto'})
        self.assertEqual(r.st, {'routing': 'auto', 'routing_mode': 'auto'})
        self.assertEqual(r.call('routing_set', {'mode': 'off'}, True), {'mode': 'off'})
        self.assertEqual(r.route(FIX['asks'][0])['mode'], 'chat', 'off starts nothing')
        self.assertEqual(r.call('routing_set', {'mode': 'ask'}, True), {'mode': 'ask'})
        self.assertEqual(r.st, {'routing': 'auto', 'routing_mode': 'ask'})
        with self.assertRaises(ValueError):
            r.call('routing_set', {'mode': 'always'}, True)
        with self.assertRaises(ValueError):
            r.call('routing_set', {'mode': 'ask'}, False)


class SonnetOrSolAtMost(unittest.TestCase):
    """owner, Dec 26: "a sonnet or sol model is recommended (nothing higher, anything higher would only occur if specifically requested
    by the user, otherwise sonnet and sol high effort are enough)". On Dec 26 a guidelines summary was planned on Fable with four helpers."""

    def agents(self, agent, cx=5, stakes='medium'):
        import tempfile
        from pathlib import Path
        import agent_profiles as ap
        import agent_select as sel
        import agent_tune as tune
        import connectors
        say = lambda k, t: json.dumps({'agent': agent, 'confidence': 0.9, 'complexity': cx, 'stakes': stakes, 'sources': 3, 'leaves_box': False, 'actions': [], 'reason': 'test'})
        return ap.Agents(Path(tempfile.mkdtemp()) / 'agents.sqlite3', registry=connectors.Registry(), taint=None,
                         selector=sel.Selector(key_reader=lambda: 'k', caller=say), tuner=tune.Tuner(), now=lambda: 1000.0)

    def test_the_dec_26_request_is_planned_on_sonnet_not_fable(self):
        s = self.agents('deep-research').plan('T-1', 'Review these guidelines in depth and fold them into a personal manual')
        self.assertEqual(s['lead']['model'], 'sonnet')
        self.assertIn('nothing above Sonnet or Sol unless you name the model', s['reasons']['model'])
        self.assertNotIn('heavy', s)

    def test_heavy_work_leads_on_sonnet_at_high_effort(self):
        for agent, heavy in (('legal', 'legal'), ('deep-research', 'research'), ('general', 'documents'), ('document-analyst', 'documents')):
            s = self.agents(agent, stakes='high' if heavy == 'legal' else 'medium').plan('T-1', 'The request', estimate={'sources': 3, 'stakes': 'medium', 'heavy': heavy})
            self.assertEqual((s['lead']['model'], s['lead']['effort'], s['heavy']), ('sonnet', 'high', heavy), agent)
            for role in ('helpers', 'verifier'):
                self.assertNotIn(s[role].get('model'), ('opus', 'fable', 'astra'), (agent, role))

    def test_a_model_the_owner_names_is_used_and_an_effort_he_sets_is_kept(self):
        a = self.agents('legal', stakes='high')
        s = a.plan('T-1', 'Draft the demand letter', hints={'model': 'opus'}, estimate={'heavy': 'legal'})
        self.assertEqual((s['lead']['model'], s['reasons']['model']), ('opus', 'your choice for this task'))
        s = a.plan('T-2', 'Draft the demand letter', hints={'effort': 'medium'}, estimate={'heavy': 'legal'})
        self.assertEqual((s['lead']['model'], s['lead']['effort']), ('sonnet', 'medium'))

    def test_work_that_is_not_heavy_keeps_the_agents_own_model_below_the_ceiling(self):
        s = self.agents('general', cx=2, stakes='low').plan('T-1', 'Find the dentist hours')
        self.assertEqual(s['lead']['model'], 'chat')
        self.assertNotIn('heavy', s)

    def test_writing_a_guide_from_a_website_is_not_moving_records(self):
        # T-161, Dec 26: run as "moving records" on Haiku at low effort; the result was an index with "0 of your records in full"
        import work_shape as ws
        for text in ('Review the reviewer guide on the platform docs and fold it into a personal guide, as a separate Google Doc with source links',
                     'Review these guidelines in depth and fold them into a personal manual for me to refer to and become familiar with the project',
                     'Copy the help pages of the benefits portal into one document',
                     'Put the documentation of the platform into a readable overview'):
            self.assertEqual(ws.classify(text)['shape'], 'analysis', text)
        # the case the rule was written for is still a transfer (T-157, Dec 22)
        self.assertEqual(ws.classify('transcribe this email conversation, take a look at my iCloud correspondence and fold this into a task packet '
                                     'so I can analyze this further with Codex')['shape'], 'transfer')
        self.assertEqual(ws.classify('Export my emails with the attorney from the last month into one file')['shape'], 'transfer')


if __name__ == '__main__':
    unittest.main()
