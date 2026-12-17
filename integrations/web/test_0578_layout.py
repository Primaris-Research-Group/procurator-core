"""0.57.8 (Dec 13, ALDI on the PC): a site kept on the narrow layout gets that layout with EVERY driver operation.

These tests hold the server to naming the layout with every operation, from one place (lanes.LaneProvider.run asking
Broker.site_layout), so a read, a picture and a step see the page alike.

Corrected in 0.57.9: this was built to stop the page being resized (52 narrow-strip spells in 9 minutes on Dec 13), and it does not.
The narrow layout ends with each operation's own browser connection (runner.layout0578.test.cjs, real Chrome), so no site is put on
it automatically any more (test_0579_steps.NoAutomaticNarrowLayout). What is tested here still holds for a layout the owner sets."""
import unittest
from test_phase6 import Base

EVERY = ('snapshot', 'screenshot', 'frame', 'look', 'point', 'capture', 'page_tool', 'tabs', 'grid', 'init', 'owner_tap', 'owner_state')


class LayoutWithEveryOperation(Base):
    def setUp(self):
        super().setUp()
        self.seen = []
        inner = self.provider.run
        def run(s, operation, **kw):
            self.seen.append((operation, kw.get('viewport')))
            return inner(s, operation, **kw) if operation in ('snapshot', 'act') else {'ok': True}
        self.provider.run = run

    def sess(self): return self.b.session(self.s['id'])

    def narrow(self): self.b.call('viewport_set', {'site': 'www.leaveco.example', 'mode': 'mobile'}, True)

    def test_a_site_on_the_narrow_layout_names_it_with_every_operation(self):
        self.narrow()
        for op in EVERY: self.b.provider.run(self.sess(), op)
        self.assertEqual(self.seen, [(op, 'mobile') for op in EVERY])

    def test_a_read_a_picture_a_look_and_a_step_in_a_row_keep_one_layout(self):
        # the order of the Dec 13 run: read, picture (/webshot or a card), look, then the step
        self.narrow(); t = self.task()
        self.b.call('snapshot', {'id': self.s['id']})
        self.b.provider.run(self.sess(), 'screenshot'); self.b.provider.run(self.sess(), 'look')
        from test_tasks import CONTEXT
        self.b.call('task_step', {'id': t['id'], 'runtime_context': CONTEXT, 'request_id': 'lay-step-0001', 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        ops = [op for op, v in self.seen]
        self.assertIn('act', ops); self.assertIn('snapshot', ops)
        self.assertEqual({v for op, v in self.seen}, {'mobile'}, self.seen)

    def test_a_site_on_the_desktop_layout_names_none(self):
        for op in EVERY: self.b.provider.run(self.sess(), op)
        self.assertEqual({v for op, v in self.seen}, {None})

    def test_back_to_desktop_stops_naming_it_so_the_driver_sets_full_width_again(self):
        self.narrow(); self.b.provider.run(self.sess(), 'screenshot')
        self.b.call('viewport_set', {'site': 'www.leaveco.example', 'mode': 'desktop'}, True)
        self.b.provider.run(self.sess(), 'screenshot')
        self.assertEqual(self.seen, [('screenshot', 'mobile'), ('screenshot', None)])

    def test_practice_pages_and_project_sources_never_get_it(self):
        self.narrow()
        self.b.provider.run({**self.sess(), 'practice': 1}, 'screenshot')
        self.b.provider.run({**self.sess(), 'project_source': 'claude'}, 'project_catalog')
        self.assertEqual({v for op, v in self.seen}, {None})

    def test_another_site_in_the_same_browser_is_not_narrowed(self):
        self.narrow()
        self.b.provider.run({**self.sess(), 'origin': 'https://www.example.org', 'site_domain': None}, 'screenshot')
        self.assertEqual(self.seen, [('screenshot', None)])

    def test_a_caller_that_names_a_layout_is_left_alone_and_a_failing_lookup_stops_nothing(self):
        self.narrow()
        self.b.provider.run(self.sess(), 'screenshot', viewport='desktop')
        self.b.lanes.layout = lambda s: 1 / 0
        self.b.provider.run(self.sess(), 'screenshot')
        self.assertEqual(self.seen, [('screenshot', 'desktop'), ('screenshot', None)])


if __name__ == '__main__':
    unittest.main()
