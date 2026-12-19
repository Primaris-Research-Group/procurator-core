"""0.58.1 (Dec 16): a browser task that starts WITHOUT /webtask (the owner's read-only approval still in force, or his standing
permission for a saved login) is handed to the routine-step worker in the turn that prepared it. On Dec 16 a browser step taken in
the owner's chat was one model call of about 77,000 tokens for one click, and the worker had carried almost nothing since Dec 13:
it was started from /webtask and /webcontinue only. The server says when a hand-off is due (task_lane: handoff) and, while that
worker run is on record, lets only the worker's own session step the task."""
import time
import unittest
import test_research as R
import task_controller as tc
CONTEXT = R.CONTEXT


class StartedWithoutWebtask(unittest.TestCase):
    setUp, tearDown = R.ResearchTests.setUp, R.ResearchTests.tearDown

    def second(self, rid='research-0581-2', **kw):
        """A second read-only task on the same site and browser: it starts by itself (0.58.4; under the first one's approval, 0.57.3)."""
        args = {'request_id': rid, 'session_id': self.s['id'], 'title': 'Cable length', 'goal': 'Read the length of the USB-C cable.', 'mode': 'research', **kw}
        tid = self.b.call('task_prepare', args)['id']
        out = self.b.call('task_review', {'id': tid, 'runtime_context': CONTEXT})
        self.assertTrue(out.get('autostarted'), out)
        return tid

    def lane(self, tid):
        return self.b.call('task_lane', {'id': tid}, True)

    def hand(self, tid):
        """What the plugin does at a hand-off: the continuation is claimed, the worker's session is on the task, the run is accepted."""
        key = 'agent:main:webtask-' + tid
        self.assertTrue(self.b.call('task_resume_claim', {'id': tid, 'event_id': 'autostart:' + tid, 'context': CONTEXT}, True)['claimed'])
        self.b.call('task_delegate', {'id': tid, 'worker_key': key, 'model': 'anthropic/claude-haiku-5-5'}, True)
        self.b.call('task_resume_receipt', {'id': tid, 'event_id': 'autostart:' + tid, 'context': CONTEXT, 'status': 'accepted'}, True)
        return {'agentId': 'main', 'sessionKey': key, 'sessionId': 'worker-session'}

    def step(self, tid, rid, context=CONTEXT):
        return self.b.call('task_step', {'id': tid, 'runtime_context': context, 'request_id': 'step-0581-' + rid, 'steps': [{'kind': 'click', 'ref': 'e6'}]})

    def test_a_read_only_task_is_handed_over_once_its_requirements_are_written(self):
        tid = self.second()
        l = self.lane(tid)
        self.assertEqual((l['worker'], l['mode'], l['handoff']), (True, 'research', False), 'the worker cannot write requirements: not before they exist')
        R.REQ(self.b, tid, CONTEXT)
        self.assertTrue(self.lane(tid)['handoff'])

    def test_a_task_the_owner_approved_with_webtask_is_not_handed_over_here(self):
        # /webtask starts the worker itself (continueTask); a second start from the chat's turn would be a second run
        R.REQ(self.b, self.id, CONTEXT)
        l = self.lane(self.id)
        self.assertEqual((l['worker'], l['handoff']), (True, False))

    def test_no_hand_off_with_two_speed_off_or_once_the_worker_had_it_or_a_run_is_on_record(self):
        tid = self.second(); R.REQ(self.b, tid, CONTEXT)
        self.b.call('task_speed', {'set': 'off'}, True)
        self.assertEqual((self.lane(tid)['worker'], self.lane(tid)['handoff']), (False, False))
        self.b.call('task_speed', {'set': 'on'}, True)
        self.assertTrue(self.lane(tid)['handoff'])
        self.hand(tid)
        self.assertFalse(self.lane(tid)['handoff'], 'handed over once')
        other = self.second('research-0581-3'); R.REQ(self.b, other, CONTEXT)
        self.b.call('task_resume_claim', {'id': other, 'event_id': 'continue:' + other + ':1', 'context': CONTEXT}, True)
        self.assertFalse(self.lane(other)['handoff'], 'a continuation is already on record')

    def test_a_health_read_and_a_step_waiting_for_the_owner_are_not_handed_over(self):
        tid = self.second(); R.REQ(self.b, tid, CONTEXT)
        with self.b.db() as db:
            db.execute("UPDATE task_events SET kind='health_autostarted' WHERE task_id=? AND kind IN ('read_grant_reused','autostarted')", (tid,))   # 0.58.4: read-only starts by itself
        self.assertFalse(self.lane(tid)['handoff'], 'a health read keeps its own rules')
        with self.b.db() as db:
            db.execute("UPDATE task_events SET kind='autostarted' WHERE task_id=? AND kind='health_autostarted'", (tid,))
        self.assertTrue(self.lane(tid)['handoff'], 'the owner\'s standing permission for a saved login')
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET pending_action='a1b2c3d4e5f60718' WHERE id=?", (tid,))
        self.assertFalse(self.lane(tid)['handoff'])

    def test_while_the_worker_run_is_on_record_only_the_worker_steps_the_task(self):
        tid = self.second(); R.REQ(self.b, tid, CONTEXT)
        worker = self.hand(tid)
        acts = self.p.acts
        out = self.step(tid, 'main-1')
        self.assertEqual((out['status'], out['stop_reason']), ('worker_has_task', 'worker_running'))
        self.assertIn('End your turn', out['next']); self.assertEqual(self.p.acts, acts, 'nothing was pressed')
        self.assertEqual(self.step(tid, 'worker-1', worker)['status'], 'completed')
        self.assertEqual(self.p.acts, acts + 1)
        # the worker's next round renews the record; its end (or failure) gives the task back to the chat
        self.b.call('task_resume_receipt', {'id': tid, 'event_id': 'autostart:' + tid, 'context': CONTEXT, 'status': 'accepted'}, True)
        self.assertEqual(self.step(tid, 'main-2')['status'], 'worker_has_task')
        self.b.call('task_resume_receipt', {'id': tid, 'event_id': 'autostart:' + tid, 'context': CONTEXT, 'status': 'completed'}, True)
        self.assertEqual(self.step(tid, 'main-3')['status'], 'completed')

    def test_a_worker_run_that_never_reported_back_stops_holding_the_task(self):
        tid = self.second(); R.REQ(self.b, tid, CONTEXT)
        self.hand(tid)
        with self.b.db() as db:
            db.execute('UPDATE web_task_resumes SET updated=? WHERE task_id=?', (time.time() - tc.WORKER_HOLD_S - 5, tid))
        self.assertEqual(self.step(tid, 'main-1')['status'], 'completed')

    def test_a_worker_started_by_webtask_holds_nothing(self):
        # the hold is for the hand-off made inside a running turn; /webtask starts its worker with no turn running, as before
        R.REQ(self.b, self.id, CONTEXT)
        self.b.call('task_resume_claim', {'id': self.id, 'event_id': 'activate:' + self.id, 'context': CONTEXT}, True)
        self.b.call('task_delegate', {'id': self.id, 'worker_key': 'agent:main:webtask-' + self.id}, True)
        self.b.call('task_resume_receipt', {'id': self.id, 'event_id': 'activate:' + self.id, 'context': CONTEXT, 'status': 'accepted'}, True)
        self.assertEqual(self.step(self.id, 'main-1')['status'], 'completed')


if __name__ == '__main__':
    unittest.main()
