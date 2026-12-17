"""0.57.9 (from the server's record of the Dec 13 ALDI errand, browser task 4b2df8d2: 10 products in 81 steps, 38 failed attempts,
14 s a step with one number for all of it).

- A press that was NOT dispatched leaves the read the model's refs came from in place, so its next ref is still found by identity
  instead of being taken as a position in a page that has moved.
- Every driver operation is timed where it leaves the server, and a task step records what its seconds were made of."""
import json
import time
import unittest
from test_broker import control
from test_phase6 import Base
from test_tasks import CONTEXT


def link(ref, label, href='https://www.leaveco.example/help'):
    return control(ref, 'text', label) | {'tag': 'a', 'type': '', 'href': href, 'form_action': ''}


def button(ref, label):
    return control(ref, 'button', label) | {'tag': 'button', 'form_action': ''}


class Steps(Base):
    def setUp(self):
        super().setUp()
        self.provider.snap['controls'] = [link('e0', 'Store hours'), button('e1', 'Next'), button('e2', 'Add to cart')]
        self.n = 0

    def task(self, rid='p6-task-0001', **extra):
        # 0.58.2 (M1): an errand with no shopping words now rules out the cart by itself; these tests press "Add to cart" as any
        # routine button, so the owner's own (empty) list of ruled-out steps is given.
        return super().task(rid, **({'never': []} | extra))

    def step(self, t, ref):
        self.n += 1
        return self.b.call('task_step', {'id': t['id'], 'runtime_context': CONTEXT, 'request_id': 'st-step-%04d' % self.n, 'steps': [{'kind': 'click', 'ref': ref}]})

    def events(self, t, kind='step'):
        with self.b.db() as db:
            return [json.loads(r['detail']) for r in db.execute('SELECT detail FROM task_events WHERE task_id=? AND kind=? ORDER BY rowid', (t['id'], kind))]


class APressThatDidNotHappenKeepsTheRead(Steps):
    def not_dispatched_once(self):
        inner = self.provider.run
        state = {'left': 1}
        def run(s, operation, **kw):
            if operation == 'act' and state['left']:
                state['left'] -= 1
                return {'ok': False, 'kind': 'not_dispatched', 'reason': 'page_changed', 'error_stage': 'action', 'error_type': 'driver_error'}
            return inner(s, operation, **kw)
        self.provider.run = run

    def test_the_next_ref_is_found_by_identity_after_a_press_that_was_not_dispatched(self):
        t = self.task()
        self.assertEqual(self.step(t, 'e1')['status'], 'completed')            # the model now holds: e0 Store hours, e1 Next, e2 Add to cart
        self.not_dispatched_once()
        self.assertEqual(self.step(t, 'e2')['status'], 'not_dispatched')
        self.assertIn(self.s['id'], self.b._shown, 'the read the refs came from still stands')
        # the page moved meanwhile: a banner's button arrived above, so every position shifted by one
        self.provider.snap['controls'] = [button('e0', 'Close banner'), link('e1', 'Store hours'), button('e2', 'Next'), button('e3', 'Add to cart')]
        self.assertEqual(self.step(t, 'e2')['status'], 'completed')            # the model still means "Add to cart"
        self.assertEqual(self.provider.acts_seen[-1][0]['control']['label'], 'Add to cart', 'not the control that now sits at e2')

    def test_a_control_that_is_gone_is_named_in_the_refusal(self):
        t = self.task()
        self.assertEqual(self.step(t, 'e1')['status'], 'completed')
        self.not_dispatched_once()
        self.assertEqual(self.step(t, 'e2')['status'], 'not_dispatched')
        self.provider.snap['controls'] = [link('e0', 'Store hours'), button('e1', 'Next')]
        with self.assertRaisesRegex(ValueError, r'"Add to cart" is no longer on the page'): self.step(t, 'e2')

    def test_a_step_that_ran_still_replaces_the_read_and_any_other_outcome_still_clears_it(self):
        t = self.task()
        self.assertEqual(self.step(t, 'e1')['status'], 'completed')
        self.assertEqual([c['label'] for c in self.b._shown[self.s['id']]['snapshot']['controls']], ['Store hours', 'Next', 'Add to cart'])
        self.provider.stale = True
        self.assertNotEqual(self.step(t, 'e2')['status'], 'completed')
        self.assertNotIn(self.s['id'], self.b._shown)


class WhatAStepsSecondsAreMadeOf(Steps):
    def test_a_step_records_each_driver_operation_it_used(self):
        t = self.task()
        self.assertEqual(self.step(t, 'e1')['status'], 'completed')
        d = self.events(t)[-1]
        self.assertIn('browser_s', d)
        self.assertIn('ops', d, d)
        self.assertGreaterEqual(d['ops']['calls'], 2)
        self.assertIn('snapshot', d['ops']); self.assertIn('act', d['ops'])
        self.assertTrue(all(isinstance(v, (int, float)) for v in d['ops'].values()), d['ops'])

    def test_times_are_kept_by_browser_and_by_moment_and_stay_small(self):
        s = self.b.session(self.s['id'])
        self.b._ops.clear()            # the browser's own opening is timed too
        before = time.time()
        self.b.provider.run(s, 'screenshot'); self.b.provider.run(s, 'snapshot')
        self.assertEqual(self.b.ops_since('0' * 16, 0), {})
        got = self.b.ops_since(self.s['id'], before - 1)
        self.assertEqual((got['calls'], set(got) - {'calls'}), (2, {'screenshot', 'snapshot'}))
        self.assertEqual(self.b.ops_since(self.s['id'], time.time() + 5), {})
        for _ in range(200): self.b.op_done(s, 'frame', 0.01)
        self.assertEqual(len(self.b._ops[self.s['id']]), 60)

    def test_a_failing_operation_is_timed_too_and_a_broken_clock_stops_nothing(self):
        s = self.b.session(self.s['id'])
        self.b._ops.clear()
        def boom(s_, operation, **kw): raise TimeoutError('relay')
        self.provider.run = boom
        with self.assertRaises(TimeoutError): self.b.provider.run(s, 'act')
        self.assertEqual(self.b.ops_since(self.s['id'], 0)['calls'], 1)
        self.b.lanes.op_done = lambda *a: 1 / 0
        with self.assertRaises(TimeoutError): self.b.provider.run(s, 'act')



class NoAutomaticNarrowLayout(Steps):
    """The second ALDI recording (0.57.8): 116 narrow-strip spells in 31 minutes. The narrow layout lasts only while one driver process is
    connected, so a site on it is resized twice by every operation. No site is put there automatically any more."""
    def named(self):
        seen = []
        inner = self.provider.run
        def run(s, operation, **kw):
            seen.append(kw.get('viewport'))
            return inner(s, operation, **kw)
        self.provider.run = run
        return seen

    def test_a_page_over_the_control_limit_no_longer_starts_a_trial(self):
        self.provider.snap['controls_truncated'] = True
        for _ in range(4): self.b.call('snapshot', {'id': self.s['id']})
        self.assertEqual(self.b.viewports(), {})

    def test_a_site_an_earlier_trial_put_on_the_narrow_layout_is_read_at_full_width(self):
        for source in ('trial', 'trial_kept'):
            self.b.save_viewports({'leaveco.example': {'mode': 'mobile', 'source': source, 'trips': 2, 'checks': 3, 'bad': 0}})
            seen = self.named()
            self.b.call('snapshot', {'id': self.s['id']}); self.b.provider.run(self.b.session(self.s['id']), 'screenshot')
            self.assertEqual(set(seen), {None}, source)
            self.assertEqual(self.b.viewports()['leaveco.example']['source'], source, 'the entry is left as it was; it is only not used')

    def test_only_the_owners_own_setting_uses_it(self):
        self.b.call('viewport_set', {'site': 'www.leaveco.example', 'mode': 'mobile'}, True)
        seen = self.named()
        self.b.call('snapshot', {'id': self.s['id']}); self.b.provider.run(self.b.session(self.s['id']), 'screenshot')
        self.assertEqual(seen, ['mobile', 'mobile'])


if __name__ == '__main__':
    unittest.main()
