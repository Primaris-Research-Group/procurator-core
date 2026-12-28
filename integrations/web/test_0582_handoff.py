"""0.58.2 (Dec 16, both consoles at 6 PM): the chat took 106 browser steps itself from noon to 6:14 PM, each a GPT-6.1 Terra call of about
57,000 tokens. task_handoff hands an active errand to the routine-step worker from inside the chat's own run; while the worker runs, only
its session steps the task. Plugin side: integrations/web-plugin/economy0582.test.mjs."""
import time
import unittest
import test_research as R
import task_controller as tc
CONTEXT = R.CONTEXT


class HandOff(unittest.TestCase):
    setUp, tearDown = R.ResearchTests.setUp, R.ResearchTests.tearDown

    def hand(self, tid=None, context=CONTEXT):
        return self.b.call('task_handoff', {'id': tid or self.id, 'context': context, 'why': 'the chat took 2 steps'}, True)

    def step(self, rid, context=CONTEXT):
        return self.b.call('task_step', {'id': self.id, 'runtime_context': context, 'request_id': 'step-0582-' + rid, 'steps': [{'kind': 'click', 'ref': 'e6'}]})

    def worker(self, event_id):
        key = 'agent:main:webtask-' + self.id
        self.b.call('task_delegate', {'id': self.id, 'worker_key': key, 'model': 'anthropic/claude-haiku-5-5'}, True)
        self.b.call('task_resume_receipt', {'id': self.id, 'event_id': event_id, 'context': CONTEXT, 'status': 'accepted'}, True)
        return {'agentId': 'main', 'sessionKey': key, 'sessionId': 'worker-session'}

    def test_from_inside_the_chats_own_run_the_task_goes_to_the_worker_and_the_chat_cannot_step_beside_it(self):
        R.REQ(self.b, self.id, CONTEXT)
        # the chat's own run is on record (as when /webtask woke it), which a plain claim refuses as "in progress"
        self.assertTrue(self.b.call('task_resume_claim', {'id': self.id, 'event_id': 'activate:' + self.id, 'context': CONTEXT}, True)['claimed'])
        self.b.call('task_resume_receipt', {'id': self.id, 'event_id': 'activate:' + self.id, 'context': CONTEXT, 'status': 'run_started'}, True)
        self.assertEqual(self.step('c1')['status'], 'completed')
        h = self.hand()
        self.assertEqual((h['claimed'], h['event_id'], h['n']), (True, 'handoff:' + self.id + ':1', 1))
        with self.b.db() as db:
            rows = dict((r['event_id'], r['status']) for r in db.execute('SELECT event_id,status FROM web_task_resumes WHERE task_id=?', (self.id,)))
        self.assertEqual(rows, {'activate:' + self.id: 'handed_off', 'handoff:' + self.id + ':1': 'claimed'})
        w = self.worker('handoff:' + self.id + ':1')
        acts = self.p.acts
        out = self.step('c2')
        self.assertEqual((out['status'], out['stop_reason']), ('worker_has_task', 'worker_running')); self.assertEqual(self.p.acts, acts)
        self.assertEqual(self.step('w1', w)['status'], 'completed')
        self.assertFalse(self.hand()['claimed'], 'the worker is on it now')
        # the worker stops: the chat checks its work and may hand over once more, then no more
        self.b.call('task_resume_receipt', {'id': self.id, 'event_id': 'handoff:' + self.id + ':1', 'context': CONTEXT, 'status': 'completed'}, True)
        self.assertEqual(self.step('c3')['status'], 'completed')
        self.assertEqual(self.hand()['event_id'], 'handoff:' + self.id + ':2')
        self.b.call('task_resume_receipt', {'id': self.id, 'event_id': 'handoff:' + self.id + ':2', 'context': CONTEXT, 'status': 'completed'}, True)
        no = self.hand()
        self.assertEqual((no['claimed'], no['why']), (False, 'handed to the worker 2 times already'))
        with self.b.db() as db:
            kinds = [r['kind'] for r in db.execute('SELECT kind FROM task_events WHERE task_id=?', (self.id,))]
        self.assertEqual(kinds.count('handoff'), 2)

    def test_what_the_worker_does_not_get(self):
        self.assertEqual(self.hand()['why'], 'its requirements are not written yet', 'a read-only task the worker could not start')
        R.REQ(self.b, self.id, CONTEXT)
        self.b.call('task_speed', {'set': 'off'}, True)
        self.assertEqual(self.hand()['why'], 'two-speed is off (/webspeed)')
        self.b.call('task_speed', {'set': 'on'}, True)
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET pending_action='a1b2c3d4e5f60718' WHERE id=?", (self.id,))
        self.assertEqual(self.hand()['why'], 'a step waits for the owner')
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET pending_action=NULL WHERE id=?", (self.id,))
        self.b.event(self.id, 'escalated', {'why': 'worker failed'})
        self.assertEqual(self.hand()['why'], 'the worker could not do this task before')
        with self.assertRaises(ValueError):
            self.b.call('task_handoff', {'id': self.id, 'context': CONTEXT})                       # not the owner socket
        with self.assertRaises(ValueError):
            self.hand(context={**CONTEXT, 'sessionId': 'another'})                                  # another conversation

    def test_a_worker_run_that_never_reported_back_stops_holding(self):
        R.REQ(self.b, self.id, CONTEXT)
        h = self.hand(); self.worker(h['event_id'])
        self.assertEqual(self.step('c1')['status'], 'worker_has_task')
        with self.b.db() as db:
            db.execute('UPDATE web_task_resumes SET updated=? WHERE event_id=?', (time.time() - tc.WORKER_HOLD_S - 5, h['event_id']))
        self.assertEqual(self.step('c2')['status'], 'completed')


class TaskEffort(unittest.TestCase):
    """0.58.2 (Dec 16, owner): "default effort medium for all tasks except those that specifically say 'research this...'"."""

    def tuned(self, aid, request='', hints=None, **pick):
        import agent_profiles as ap, agent_tune as tune
        from test_agents import store
        base = {'complexity': 5, 'stakes': 'high', 'sources': 3, 'leaves_box': False, 'actions': []}
        base.update(pick)
        base['research'] = bool(ap.RESEARCH_RE.search(request))
        return tune.Tuner().tune(store().effective(aid), base, hints=hints, models=ap.models())

    def test_no_agent_goes_above_medium_without_research_this(self):
        import agent_tune as tune
        order = tune.EFFORTS
        for aid in ('browser-workflow', 'coding', 'correspondence', 'deep-research', 'document-analyst', 'financial-analysis', 'general',
                    'legal', 'medical', 'phone-call'):
            s = self.tuned(aid, 'Look into the onboarding for Project Atlas')
            self.assertLessEqual(order.index(s['lead']['effort']), order.index('medium'), aid)
            self.assertLessEqual(order.index(s['helpers']['effort']), order.index('medium'), aid)
            self.assertEqual(s['effort_cap'], 'medium', aid)
        self.assertIn('medium at most', self.tuned('legal')['reasons']['effort'])

    def test_research_this_keeps_the_agents_own_effort(self):
        s = self.tuned('deep-research', 'Research this: standing desks under $400 for a home office')
        self.assertEqual(s['lead']['effort'], 'xhigh')      # its default high, one step up for complexity 5
        self.assertIsNone(s['effort_cap'])
        self.assertIn('research this', s['reasons']['effort'])
        self.assertEqual(self.tuned('medical', 'please research these two papers')['lead']['effort'], 'xhigh')

    def test_lower_efforts_are_not_raised(self):
        self.assertEqual(self.tuned('correspondence', complexity=1, stakes='low')['lead']['effort'], 'low')
        self.assertEqual(self.tuned('general', complexity=1, stakes='low')['lead']['effort'], 'low')

    def test_an_effort_the_owner_names_still_wins(self):
        s = self.tuned('legal', 'Look at the venue question at high effort', hints={'effort': 'high'})
        self.assertEqual(s['lead']['effort'], 'high')
        self.assertEqual(s['owner']['effort'], 'high')

    def test_the_words(self):
        import agent_profiles as ap
        for t in ('Research this: CRM options for a clinic', 'can you research this for me', 'RESEARCH THESE three firms'):
            self.assertTrue(ap.RESEARCH_RE.search(t), t)
        for t in ('I researched this already', 'research the market', 'my research this week was slow', 'researching this', 'do some research'):
            self.assertFalse(ap.RESEARCH_RE.search(t), t)

    def test_plan_reads_the_owners_words(self):
        from test_agents import store, answer
        a = store(caller=answer('deep-research', cx=5, stakes='high'))
        self.assertEqual(a.plan('T-1', 'Compare three standing desks under $400')['lead']['effort'], 'medium')
        s = a.plan('T-2', 'Research this: three standing desks under $400')
        self.assertEqual(s['lead']['effort'], 'high')       # 0.59.9 (owner, Dec 26): "sonnet and sol high effort are enough"; it was xhigh
        self.assertIsNone(s['effort_cap'])
        self.assertIn('research this', s['reasons']['effort'])
        self.assertEqual(a.plan('T-3', 'Research this: three standing desks under $400', hints={'effort': 'xhigh'})['lead']['effort'], 'xhigh', 'an effort the owner sets is his')


if __name__ == '__main__':
    unittest.main()


class MatterName(unittest.TestCase):
    """0.58.2: "Start Project Atlas onboarding" was filed under northwind-onboarding by its second word."""
    def test_only_the_name_part_of_a_matter_id_finds_it(self):
        import tempfile, matters
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            m = matters.Matters(Path(d) / 'm.sqlite3') if hasattr(matters, 'Matters') else None
            if m is None:
                self.skipTest('no Matters class')
            for mid, title in (('northwind-onboarding', 'Northwind onboarding'), ('harlow-refund', 'Harlow refund')):
                m.ensure(mid, title)
            self.assertIsNone(m.resolve('Start Project Atlas onboarding'))
            self.assertEqual(m.resolve('what did Harlow say about the venue'), 'harlow-refund')
            self.assertEqual(m.resolve('finish my Northwind paperwork'), 'northwind-onboarding')
