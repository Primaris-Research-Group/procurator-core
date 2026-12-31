"""0.59.24 (Dec 30): the wide read. Driver 0.52.0 sends every control of a long page (up to 400), the classic 120 first (`listed`). The
server works on all of them, so a card is complete and nothing is "not read"; what leaves the server is cut by count and size, and
the exact-page fingerprint counts the classic list whole and of the others only the fields (the same rule as the driver's)."""
import json
import unittest

from broker import Broker, digest, public_value, wire_snapshot, WIRE_CONTROLS, WIRE_CHARS
from lanes import DRIVER_PROTO
from test_0563_review_size import PAGE, ctl
from test_long_page_press import Case, rubric, BIN10


def wide(rows=45, **kw):
    s = rubric(rows=rows, listed=10 ** 6, **kw); s.update(listed=120, controls_truncated=False, driver='0.52.0'); return s


class Fingerprint(unittest.TestCase):
    def test_the_server_asks_for_it(self): self.assertEqual(DRIVER_PROTO, 43)

    def test_beyond_the_classic_list_only_fields_count(self):
        s = wide(near=True); was = digest(s)
        far_button = next(i for i, c in enumerate(s['controls']) if i >= 120 and c['tag'] == 'button')
        far_box = next(i for i, c in enumerate(s['controls']) if i >= 120 and c['tag'] == 'textarea')
        change = lambda i, **kw: {**s, 'controls': [({**c, **kw} if n == i else c) for n, c in enumerate(s['controls'])]}
        self.assertEqual(digest(change(far_button, label='Loaded later')), was)
        self.assertEqual(digest({**s, 'controls': s['controls'] + [ctl('z9', 'a', '', 'A new link', PAGE + 'x')]}), was)
        self.assertNotEqual(digest(change(far_box, value='changed')), was)
        self.assertNotEqual(digest(change(5, label='Changed in the classic list')), was)
        self.assertNotEqual(digest({**s, 'listed': 119}), was)

    def test_a_read_without_listed_is_fingerprinted_as_before(self):
        s = rubric(rows=45); self.assertNotEqual(digest({**s, 'controls': s['controls'][:-1]}), digest(s))


class TheWire(unittest.TestCase):
    def test_what_leaves_the_server_is_cut_by_count_and_says_how_many_more(self):
        s = {**rubric(rows=100, listed=400), 'listed': 120}
        out = public_value({'snapshot': s})['snapshot']
        self.assertEqual(len(out['controls']), WIRE_CONTROLS); self.assertEqual(out['listed'], 120); self.assertEqual(out['controls_more'], 100)
        self.assertNotIn('selector', out['controls'][0]); self.assertEqual(len(s['controls']), 400, 'the server keeps all of them')
        self.assertEqual(public_value(out)['controls_more'], 100, 'cut once')

    def test_and_by_size(self):
        s = {**rubric(rows=45), 'listed': 120}
        for c in s['controls']: c['label'] = 'x' * 1500
        out = wire_snapshot(s)
        self.assertLess(len(json.dumps(public_value(out)['controls'])), WIRE_CHARS + 2000); self.assertLess(len(out['controls']), 120); self.assertEqual(out['listed'], len(out['controls']))
        self.assertEqual(out['controls_more'], 180 - len(out['controls']))

    def test_a_classic_read_is_left_alone(self):
        s = rubric(rows=45); self.assertEqual(len(public_value(s)['controls']), 120); self.assertNotIn('controls_more', public_value(s))


class LongPagesWithAWideRead(Case):
    def test_nothing_is_not_read_so_the_card_has_no_warning_and_lists_the_whole_form(self):
        self.p.snap = wide(label='Delete criterion', near=True, form=False)
        p = self.press(); plan = self.plan(p); out, card = self.card(p['id'])
        self.assertNotIn('not_listed', plan); self.assertNotIn('A long page', card)
        self.assertEqual(len(plan['visible_form_values']), 90, 'both boxes of all 45 rows')
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)['status'], 'completed')

    def test_a_control_past_the_classic_list_is_found_by_its_ref(self):
        self.p.snap = wide(label='Delete criterion', near=True, form=False)
        plan = self.plan(self.press('e179'))                                  # row 45
        self.assertEqual(plan['steps'][0]['control']['near'], '45. Criterion number 45')

    def test_a_button_without_a_name_is_still_not_pressed_on_a_guess(self):
        self.p.snap = wide()
        with self.assertRaisesRegex(ValueError, 'unnamed_button'): self.press()

    def test_a_task_runs_what_it_may_again_since_the_page_was_read_whole(self):
        import task_policy as T
        self.p.snap = wide(label='Delete criterion', near=True, form=False)
        self.assertNotEqual(T.autonomous_decision({'mode': 'autonomous'}, self.plan(self.press()))[1], 'not_listed')


if __name__ == '__main__':
    unittest.main()
