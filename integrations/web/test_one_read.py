"""0.41.0 (speed): one page read per routine task step instead of two.
The plan of a routine step is frozen against the page the model was last shown (the read the previous step ended with);
a fresh read is still taken wherever the plan must match the live page exactly. See Broker.reusable_read."""
import json
import time
import unittest

from test_outlook_tasks import PauseTests, row, CONTEXT
REQ = lambda b, tid, rc: b.call('task_requirements', {'id': tid, 'runtime_context': rc, 'requirements': ['what the task asks for']})   # 0.54.0: research tasks write their requirements first


class OneReadTests(PauseTests):
    def setUp(self):
        super().setUp(); self.ops = []; inner = self.provider.run
        def run(s, op, **kw):
            self.ops.append(op); return inner(s, op, **kw)
        self.provider.run = run; self.real = run
    def go(self, ref='e1', kind='click', **extra):
        self.n += 1; self.ops.clear()
        REQ(self.b, self.t, CONTEXT)
        out = self.b.call('task_step', {'id': self.t, 'runtime_context': CONTEXT, 'request_id': 'one-read-%d' % self.n, 'steps': [{'kind': kind, 'ref': ref, **extra}]})
        return out, list(self.ops)

    def test_the_first_step_reads_then_each_next_step_only_acts(self):
        out, ops = self.go(); self.assertEqual(out['status'], 'completed'); self.assertEqual(ops, ['snapshot', 'act'])
        for _ in range(3):
            out, ops = self.go(); self.assertEqual(out['status'], 'completed'); self.assertEqual(ops, ['act'], 'no separate read before the action')
        with self.b.db() as db: events = [json.loads(r['detail']) for r in db.execute("SELECT detail FROM task_events WHERE task_id=? AND kind='step' ORDER BY ts", (self.t,))]
        self.assertEqual([e.get('reads') for e in events], [None, 1, 1, 1])

    def test_a_ref_means_the_control_the_model_was_shown_even_if_the_page_renumbered_since(self):
        self.go()                                                    # the model is now shown e1..e3 = Message 1..3
        self.provider.snap['controls'] = [row('e1', 'A new message that arrived'), row('e2', 'Message 1 from GME'), row('e3', 'Message 2 from GME')]
        seen = {}
        inner = self.real
        def run(s, op, **kw):
            if op == 'act': seen['label'] = kw['steps'][0]['control']['label']
            return inner(s, op, **kw)
        self.provider.run = run
        self.go('e1')
        self.assertEqual(seen['label'], 'Message 1 from GME', 'the row the model chose, not whatever now sits at e1')

    def test_a_step_that_did_not_run_is_followed_by_a_fresh_read(self):
        self.go()
        def failing(s, op, **kw):
            self.ops.append(op)
            return {'ok': False, 'kind': 'not_dispatched', 'reason': 'page_changed', 'error_stage': 'action', 'error_type': 'driver_error'} if op == 'act' else self.provider.__class__.run(self.provider, s, op, **kw)
        self.provider.run = failing
        out, ops = self.go(); self.assertEqual(out['status'], 'not_dispatched'); self.assertEqual(ops, ['act'])
        self.provider.run = self.real
        out, ops = self.go(); self.assertEqual(ops, ['snapshot', 'act'], 'the page is read again after a miss')

    def test_a_page_read_the_model_asked_for_is_what_its_next_refs_mean(self):
        self.go()
        self.provider.snap['controls'] = [row('e1', 'Fresh row one'), row('e2', 'Fresh row two')]
        self.b.call('snapshot', {'id': self.s['id']})
        labels = []
        inner = self.real
        def run(s, op, **kw):
            if op == 'act': labels.append(kw['steps'][0]['control']['label'])
            return inner(s, op, **kw)
        self.provider.run = run
        out, ops = self.go('e2'); self.assertEqual(ops, ['act']); self.assertEqual(labels, ['Fresh row two'])
        # A search of the page lists matching controls, not the page: the next step reads for itself.
        self.b.call('snapshot', {'id': self.s['id'], 'find': 'row'})
        out, ops = self.go('e1'); self.assertEqual(ops, ['snapshot', 'act'])

    def test_fresh_reads_where_they_matter(self):
        self.go()
        # Nothing shown for five minutes.
        self.b._shown[self.s['id']]['at'] = time.time() - 301
        self.assertEqual(self.go()[1], ['snapshot', 'act'])
        # An earlier step that never settled.
        self.assertEqual(self.go()[1], ['act'])
        s = self.b.session(self.s['id']); step = [{'kind': 'click', 'ref': 'e1'}]
        with self.b.db() as db: db.execute("UPDATE plans SET status='verification_pending' WHERE id=(SELECT id FROM plans ORDER BY rowid DESC LIMIT 1)")
        self.assertIsNone(self.b.reusable_read(s, self.t, step, 'research'))
        with self.b.db() as db: db.execute("UPDATE plans SET status='completed' WHERE status='verification_pending'")
        self.assertIsNotNone(self.b.reusable_read(s, self.t, step, 'research'))
        # A page too long to list in full.
        self.go(); self.b._shown[self.s['id']]['snapshot']['controls_truncated'] = True
        self.assertEqual(self.go()[1], ['snapshot', 'act'])
        # A page that was still loading when it was shown.
        self.go(); self.b._shown[self.s['id']]['snapshot']['readiness'] = {'state': 'loading'}
        self.assertEqual(self.go()[1][0], 'snapshot')

    def test_outside_a_task_every_plan_reads_the_live_page(self):
        self.go(); self.ops.clear()
        s = self.b.session(self.s['id']); click = [{'kind': 'click', 'ref': 'e1'}]
        self.assertIsNone(self.b.reusable_read(s, None, click, 'research'))
        self.assertIsNone(self.b.reusable_read(s, self.t, [{'kind': 'upload', 'ref': 'e1'}], 'research'))
        self.assertIsNone(self.b.reusable_read(s, self.t, [{'kind': 'click_xy'}], 'research'))
        self.assertIsNotNone(self.b.reusable_read(s, self.t, click, 'research'))
        # Tasks that fill forms, book or buy decide from the page's state: they read it fresh on every step.
        for mode in ('autonomous', 'exact', None): self.assertIsNone(self.b.reusable_read(s, self.t, click, mode), mode)

    def test_a_submitting_control_is_planned_against_the_live_page(self):
        from test_broker import control
        self.go()
        send = control('e9', 'submit', 'Send') | {'tag': 'button', 'form_action': '', 'name': '', 'id': ''}
        self.provider.snap['controls'] = self.provider.snap['controls'] + [send]
        self.b._shown[self.s['id']]['snapshot']['controls'].append(dict(send))
        self.n += 1; self.ops.clear()
        REQ(self.b, self.t, CONTEXT)
        out = self.b.call('task_step', {'id': self.t, 'runtime_context': CONTEXT, 'request_id': 'one-read-send', 'steps': [{'kind': 'click', 'ref': 'e9'}]})
        self.assertEqual(self.ops[0], 'snapshot', 'read fresh before anything is decided about a submit')
        self.assertNotIn('act', self.ops, 'and a read-only task does not press it')
        self.assertEqual(out['status'], 'refused_read_only')


    def test_a_control_that_could_commit_in_some_state_of_the_page_is_read_fresh_even_if_it_looks_plain_now(self):
        from test_broker import control
        self.go()
        # "Done" is routine on a plain page and a final press on a priced one. The page last shown had no price.
        nxt = control('e9', 'button', 'Done') | {'tag': 'button', 'form_action': '', 'name': '', 'id': ''}
        self.provider.snap['controls'] = self.provider.snap['controls'] + [nxt]
        self.b._shown[self.s['id']]['snapshot']['controls'].append(dict(nxt))
        self.n += 1; self.ops.clear()
        REQ(self.b, self.t, CONTEXT)
        self.b.call('task_step', {'id': self.t, 'runtime_context': CONTEXT, 'request_id': 'one-read-continue', 'steps': [{'kind': 'click', 'ref': 'e9'}]})
        self.assertEqual(self.ops[0], 'snapshot')


if __name__ == '__main__':
    unittest.main()
