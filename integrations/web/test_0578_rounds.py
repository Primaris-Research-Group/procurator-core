"""0.57.8 (Dec 13, ALDI list on the PC, T-116 / browser task 4b2df8d2): worker rounds, the hand-back after a failed run of the owner's
conversation, where a browser task stands (for /jobs), and the stall notice."""
import json
import time
import unittest
from test_phase6 import Base, WORKER
from test_tasks import CONTEXT
import task_controller as tc


class Rounds(Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.provider.telegram = lambda m, *a, **k: self.sent.append(m)
        self.provider.telegram_buttons = lambda m, rows, *a, **k: self.sent.append((m, rows))

    def errand(self, max_steps=60):
        t = self.task('p8-task-0001', max_steps=max_steps); self.tid = t['id']
        self.worker = dict(WORKER, sessionKey='agent:main:webtask-' + self.tid)
        self.b.call('task_delegate', {'id': self.tid, 'worker_key': self.worker['sessionKey']}, True)
        self.sent.clear()      # the approval card
        return self.tid

    def age(self, seconds):
        """The approval and the round's start happened this long ago."""
        with self.b.db() as db:
            db.execute('UPDATE web_tasks SET activated=? WHERE id=?', (time.time() - seconds, self.tid))
            db.execute("UPDATE task_events SET ts=? WHERE task_id=? AND kind='worker'", (time.time() - seconds, self.tid))

    def steps(self, n, status='completed', ago=0):
        """n steps on the task's record, as task_step leaves them (count + one 'step' event each)."""
        with self.b.db() as db:
            db.execute('UPDATE web_tasks SET steps_used=steps_used+? WHERE id=?', (n, self.tid))
            for _ in range(n):
                db.execute('INSERT INTO task_events VALUES(?,?,?,?)', (self.tid, time.time() - ago, 'step', json.dumps({'status': status, 'changed': True})))

    def lane(self, **after):
        return self.b.call('task_lane', {'id': self.tid, **({'after': after} if after else {})}, True)

    def test_a_round_that_stopped_at_its_limit_is_followed_by_another(self):
        self.errand()
        l = self.lane()
        self.assertEqual((l['steps_used'], l['max_steps'], l['steps_left'], l['pending'], l['rounds']), (0, 60, 60, False, 1))
        self.assertNotIn('again', l, 'without "after" the answer is the old one plus counts')
        self.steps(25)
        l = self.lane(kind='worker', steps_before=0)
        self.assertEqual((l['again'], l['did']), (True, 25))

    def test_a_round_that_did_next_to_nothing_goes_to_the_main_model(self):
        # 0.57.9 (browser task a2b80ac00ba645ea: the worker ended its runs after 1, 19, 8 and 5 steps and no round followed another):
        # a round that made progress is followed by another however it ended; one or two steps go to the main model.
        self.errand(); self.steps(2)
        l = self.lane(kind='worker', steps_before=0)
        self.assertEqual(l['again'], False); self.assertIn('2 steps', l['why'])
        for did in (5, 8, 19):
            before = self.lane()['steps_used']; self.steps(did)
            l = self.lane(kind='worker', steps_before=before)
            self.assertEqual((l['again'], l['did']), (True, did))
        self.assertEqual(self.lane()['browser_session'], self.s['id'], 'the worker is told which browser is the task\'s')
        used = self.lane()['steps_used']
        self.assertEqual(self.lane(kind='worker_timeout', steps_before=0)['again'], True, 'cut by the clock after real steps: another round')
        self.assertEqual(self.lane(kind='worker_timeout', steps_before=used - 2)['again'], False, 'cut by the clock after 2 steps: not again')

    def test_never_again_when_the_task_needs_the_owner_or_ended(self):
        self.errand(); self.steps(25)
        self.b.event(self.tid, 'review_needed', {'reason': 'final'})
        self.assertIn('not an ordinary one', self.lane(kind='worker', steps_before=0)['why'])
        self.steps(1)
        self.assertTrue(self.lane(kind='worker', steps_before=0)['again'])
        with self.b.db() as db: db.execute("UPDATE web_tasks SET pending_action='abc' WHERE id=?", (self.tid,))
        self.assertIn('waits for the owner', self.lane(kind='worker', steps_before=0)['why'])
        with self.b.db() as db: db.execute("UPDATE web_tasks SET pending_action=NULL,status='needs_attention' WHERE id=?", (self.tid,))
        self.assertIn('needs_attention', self.lane(kind='worker', steps_before=0)['why'])
        with self.b.db() as db: db.execute("UPDATE web_tasks SET status='cancelled' WHERE id=?", (self.tid,))
        self.assertEqual(self.lane(kind='worker', steps_before=0)['again'], False, 'the owner stopped it')

    def test_no_round_past_the_step_budget_the_round_limit_or_an_escalation(self):
        self.errand(max_steps=30); self.steps(30)
        self.assertEqual(self.lane(kind='worker', steps_before=5)['why'], 'no steps left')
        with self.b.db() as db: db.execute('UPDATE web_tasks SET steps_used=5 WHERE id=?', (self.tid,))
        for _ in range(8): self.b.call('task_delegate', {'id': self.tid, 'worker_key': self.worker['sessionKey']}, True)   # 0.57.9: 30 // 5 + 3 = 9 rounds (one is the errand's own)
        self.assertEqual(self.lane(kind='worker', steps_before=-20)['why'], 'round limit')
        self.b.call('task_escalate', {'id': self.tid, 'why': 'test'}, True)
        self.assertEqual(self.lane(kind='worker', steps_before=-20)['again'], False)
        self.assertEqual(self.lane(kind='nonsense')['again'], False)

    def test_a_failed_run_of_the_conversation_is_handed_back_three_times_at_most(self):
        self.errand(); self.steps(30)
        for n in (1, 2, 3):
            r = self.lane(kind='main_failed')
            self.assertEqual((r['again'], r['by']), (True, 'worker'), n)
        self.assertIn('3 times', self.lane(kind='main_failed')['why'])

    def test_no_hand_back_when_the_failed_run_took_no_step_or_stopped_at_a_card(self):
        self.errand(); self.steps(3, ago=tc.RUN_WINDOW_S + 60)
        self.assertEqual(self.lane(kind='main_failed')['why'], 'no step in that run')
        self.steps(1); self.b.event(self.tid, 'review_needed', {'reason': 'final'})
        self.assertEqual(self.lane(kind='main_failed')['again'], False)

    def test_where_a_browser_task_stands_for_jobs(self):
        self.errand(); self.age(1500); self.steps(46, ago=120)
        with self.b.db() as db: db.execute("INSERT INTO web_task_resumes VALUES('activate:x',?,'accepted',?)", (self.tid, time.time() - 1500))
        r = self.b.call('work_browser_task', {'id': self.tid, 'detail': True}, True)
        self.assertEqual((r['status'], r['final']), ('active', False))
        p = r['progress']
        self.assertEqual((p['state'], p['steps_used'], p['max_steps'], p['working'], p['stalled'], p['pending']), ('active', 46, 60, True, False, False))
        self.assertTrue(110 <= p['idle_s'] <= 140, p['idle_s'])
        self.assertNotIn('progress', self.b.call('work_browser_task', {'id': self.tid}, True), 'only on request')
        # the run's receipt says completed, yet a step was taken two minutes ago (Dec 13: steps went on in a turn no receipt names)
        with self.b.db() as db: db.execute("UPDATE web_task_resumes SET status='completed'")
        p = self.b.call('work_browser_task', {'id': self.tid, 'detail': True}, True)['progress']
        self.assertEqual((p['working'], p['run_working'], p['stalled']), (True, False, False))
        with self.b.db() as db: db.execute("UPDATE task_events SET ts=? WHERE task_id=? AND kind='step'", (time.time() - 600, self.tid))
        self.assertEqual(self.b.call('work_browser_task', {'id': self.tid, 'detail': True}, True)['progress']['working'], False)

    def test_dec_13_the_worker_refused_then_the_conversation_timed_out_is_taken_up_on_the_main_model(self):
        # browser task 4b2df8d2: "model not allowed" in the first second moved the errand to the main model for good; its turn ended at
        # the gateway's 30-minute limit with 91 of 180 steps used. No worker, so no round; but the failed turn is taken up again.
        self.errand()
        self.b.call('task_escalate', {'id': self.tid, 'why': 'worker on claude-haiku-5-5 failed: model not allowed: anthropic/claude-haiku-5-5'}, True)
        with self.b.db() as db: db.execute("INSERT INTO web_task_resumes VALUES('activate:x',?,'completed',?)", (self.tid, time.time() - 1900))
        self.steps(31, ago=25)
        self.assertFalse(self.lane()['worker'])
        self.assertFalse(self.lane(kind='worker', steps_before=0)['again'], 'no worker round for a task the main model has')
        first = self.lane(kind='main_failed')
        self.assertEqual((first['again'], first['by'], first['steps_used'], first['max_steps']), (True, 'main', 31, 60))
        # the turn that takes it up is on record as working: a second report of the same failed turn changes nothing
        with self.b.db() as db: db.execute("INSERT INTO web_task_resumes VALUES('handback:y',?,'accepted',?)", (self.tid, time.time()))
        again = self.lane(kind='main_failed')
        self.assertEqual((again['again'], again['why']), (False, 'a run is already working on it'))
        with self.b.db() as db: n = db.execute("SELECT COUNT(*) n FROM task_events WHERE task_id=? AND kind='handback'", (self.tid,)).fetchone()['n']
        self.assertEqual(n, 1)

    def test_a_run_that_went_quiet_is_told_once_and_continue_then_starts(self):
        self.errand(); self.steps(46, ago=tc.STALL_RUN_S + 60)
        self.age(3600)
        with self.b.db() as db:
            db.execute("INSERT INTO web_task_resumes VALUES('activate:x',?,'observed',?)", (self.tid, time.time() - tc.STALL_RUN_S - 30))
        self.assertEqual(self.b.tasks.watch(), [self.tid])
        text, rows = self.sent[-1]
        self.assertIn('BROWSER TASK STOPPED', text); self.assertIn('46 of 60 steps', text); self.assertIn('/webcontinue ' + self.tid, text)
        self.assertEqual(rows[0][0]['copy_text']['text'], '/webcontinue ' + self.tid)
        self.assertEqual(self.b.tasks.watch(), [], 'once per stop')
        claim = self.b.call('task_resume_claim', {'id': self.tid, 'event_id': 'continue:' + self.tid + ':1', 'context': CONTEXT}, True)
        self.assertEqual(claim['claimed'], True, 'the quiet run no longer blocks /webcontinue')

    def test_no_stall_notice_for_a_working_task_a_finished_turn_a_card_or_a_pause(self):
        self.errand(); self.steps(10, ago=30)
        with self.b.db() as db: db.execute("INSERT INTO web_task_resumes VALUES('activate:x',?,'accepted',?)", (self.tid, time.time() - 60))
        self.assertEqual(self.b.tasks.watch(), [], 'steps are being taken')
        with self.b.db() as db:
            db.execute("UPDATE task_events SET ts=ts-7200 WHERE task_id=?", (self.tid,))
            db.execute("UPDATE web_tasks SET activated=activated-7200 WHERE id=?", (self.tid,))
            db.execute("UPDATE web_task_resumes SET status='completed',updated=updated-7200")
        self.assertEqual(self.b.tasks.watch(), [], 'the conversation ended its own turn (an errand that stops before checkout stays active)')
        with self.b.db() as db:
            db.execute("UPDATE web_task_resumes SET status='run_started',updated=?", (time.time() - tc.STALL_RUN_S - 5,))
            db.execute("UPDATE web_tasks SET pending_action='abc',status='awaiting_approval' WHERE id=?", (self.tid,))
        self.assertEqual(self.b.tasks.watch(), [], 'a card waits for the owner')
        with self.b.db() as db: db.execute("UPDATE web_tasks SET pending_action=NULL,status='needs_attention' WHERE id=?", (self.tid,))
        self.assertEqual(self.b.tasks.watch(), [], 'paused: its own message said so')
        self.assertEqual(self.sent, [])


if __name__ == '__main__':
    unittest.main()
