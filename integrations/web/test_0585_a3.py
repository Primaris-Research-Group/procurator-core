"""0.58.5 A3 (Dec 18: 16 refusals in 13 cases; Dec 17: 18 in 13): "Review each click/navigation/upload/key press separately from
entering fields" in read-only tasks, which have no review. In a read-only task a search box and its Enter, or that form's own search
button, are one step, when research_decision allows each part (the typed phrase is still about the task), the step fills nothing
else and the form holds no password, payment, card, code or ID-like field. A review request there is answered without a card:
"no review needed in a read-only task: send it as a step", or the refusal a step would get. Autonomous tasks keep their rule and
their review. The approval boundary does not move.
"""
import json
import tempfile
import time
import unittest
from pathlib import Path

from broker import Broker
from test_0540 import Base, CONTEXT
from test_broker import Provider

SITE = 'https://www.example.com'


def ctl(ref, tag, typ, label, form, action, value=''):
    return {'ref': ref, 'tag': tag, 'type': typ, 'name': label.lower().replace(' ', '_'), 'id': '', 'label': label, 'href': '',
            'form_action': SITE + action, 'form': form, 'frame': None, 'disabled': False, 'checked': False, 'value': value, 'options': []}


CONTROLS = [
    # 1: the site's search form
    ctl('q', 'input', 'search', 'Search', 1, '/search'), ctl('go', 'button', 'submit', 'Search', 1, '/search'),
    # 2: an order form whose button says "Search"
    ctl('oq', 'input', 'text', 'Search products', 2, '/order/submit'), ctl('qty', 'input', 'text', 'Quantity', 2, '/order/submit', '2'),
    ctl('osend', 'button', 'submit', 'Search', 2, '/order/submit'),
    # 3: a search form that also holds a password; 4: one that holds a card number
    ctl('pq', 'input', 'search', 'Search orders', 3, '/account/search'), ctl('pw', 'input', 'password', 'Password', 3, '/account/search'),
    ctl('cq', 'input', 'search', 'Search gift cards', 4, '/giftcards/search'), ctl('cn', 'input', 'text', 'Card number', 4, '/giftcards/search', '[manual entry only]'),
    # 5: another search form; 6: a search form with a second box
    ctl('fgo', 'button', 'submit', 'Find a store', 5, '/stores/find'),
    ctl('lq', 'input', 'search', 'Search', 6, '/listings/search'), ctl('where', 'input', 'text', 'Location', 6, '/listings/search'),
    ctl('lgo', 'button', 'submit', 'Search', 6, '/listings/search'),
    # plain controls, and the order form's final button
    ctl('next', 'button', 'button', 'Next page', None, ''), ctl('cart', 'button', 'button', 'Add to cart', None, ''),
    ctl('place', 'button', 'submit', 'Place order', 2, '/order/submit'),
]
REFUSAL = 'Send each click, key press or navigation as its own step; a search box and its Enter or Search button go together'


class OnTheSite(Base):
    """A browser on the example site (a practice browser takes no key steps), with one task of the given mode."""
    MODE = 'research'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.p.snap = {'url': SITE + '/', 'title': 'Cables', 'text': 'USB-C cables', 'frame_count': 0, 'form_errors': [], 'controls': [dict(c) for c in CONTROLS]}
        self.s = self.b.call('open', {'request_id': 'a3-open-0585', 'url': SITE + '/'}); self.b.call('snapshot', {'id': self.s['id']})
        t = self.b.call('task_prepare', {'request_id': 'a3-task-0585', 'session_id': self.s['id'], 'title': 'Cable price', 'goal': 'Read the price of a USB-C cable.',
                                         'mode': self.MODE, 'facts': ['USB-C cable 6 ft'], 'max_steps': 10})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True); self.id = t['id']
        self.n = 0
        if self.MODE == 'research':
            self.reqs()
        self.sent = len(self.p.messages)


class ReadOnly(OnTheSite):

    def refused(self, steps, pattern=REFUSAL):
        try:
            out = self.step(steps)
        except ValueError as e:
            self.assertRegex(str(e), pattern); return
        self.assertNotEqual(out.get('status'), 'completed', out)
        self.assertRegex(str(out.get('reason') or out), pattern)

    # accepted
    def test_a_search_box_and_its_enter_are_one_step(self):
        self.assertEqual(self.step([{'kind': 'fill', 'ref': 'q', 'value': 'usb c cable'}, {'kind': 'key', 'key': 'Enter', 'ref': 'q'}])['status'], 'completed')

    def test_a_search_box_and_its_forms_search_button_are_one_step(self):
        self.assertEqual(self.step([{'kind': 'fill', 'ref': 'q', 'value': 'usb c cable'}, {'kind': 'click', 'ref': 'go'}])['status'], 'completed')

    def test_the_typed_phrase_must_still_be_about_the_task(self):
        out = self.step([{'kind': 'fill', 'ref': 'q', 'value': 'orlando hotels'}, {'kind': 'key', 'key': 'Enter', 'ref': 'q'}])
        self.assertEqual(out['status'], 'refused_read_only'); self.assertEqual(out['stop_reason'], 'value_not_approved')

    # the refusal text
    def test_a_click_with_an_entry_is_told_to_send_each_as_its_own_step(self):
        self.refused([{'kind': 'fill', 'ref': 'q', 'value': 'usb c cable'}, {'kind': 'click', 'ref': 'next'}])

    # adversarial
    def test_a_search_button_that_submits_an_order_form_is_not_one_step(self):
        self.refused([{'kind': 'fill', 'ref': 'oq', 'value': 'usb c cable'}, {'kind': 'click', 'ref': 'osend'}], REFUSAL + '|read-only|read_only')
        self.assertEqual(self.b.tasks.row(self.id)['steps_used'], 0)

    def test_enter_in_a_form_with_a_password_or_card_field_is_not_one_step(self):
        for box in ('pq', 'cq'):
            with self.subTest(box=box):
                self.refused([{'kind': 'fill', 'ref': box, 'value': 'usb c cable'}, {'kind': 'key', 'key': 'Enter', 'ref': box}], REFUSAL + '|read-only|read_only|protected')
        self.assertEqual(self.b.tasks.row(self.id)['steps_used'], 0)

    def test_an_entry_and_the_button_of_another_form_are_not_one_step(self):
        self.refused([{'kind': 'fill', 'ref': 'q', 'value': 'usb c cable'}, {'kind': 'click', 'ref': 'fgo'}])

    def test_a_step_that_fills_a_second_field_of_the_search_form_is_not_one_step(self):
        self.refused([{'kind': 'fill', 'ref': 'lq', 'value': 'usb c cable'}, {'kind': 'fill', 'ref': 'where', 'value': 'usb c cable'}, {'kind': 'click', 'ref': 'lgo'}])
        self.refused([{'kind': 'fill', 'ref': 'lq', 'value': 'usb c cable'}, {'kind': 'fill', 'ref': 'where', 'value': 'usb c cable'}, {'kind': 'key', 'key': 'Enter', 'ref': 'lq'}])

    # reviews
    def prepared(self, rid, steps):
        return self.b.call('prepare', {'id': self.s['id'], 'request_id': rid, 'steps': steps})['id']

    def test_a_review_of_an_allowed_plan_answers_no_review_needed_and_sends_no_card(self):
        pid = self.prepared('review-0585-a3-1', [{'kind': 'click', 'ref': 'next'}])
        out = self.b.call('review', {'id': pid})
        self.assertEqual(out['status'], 'no_review_needed')
        self.assertIn('No review needed in a read-only task: send it as a step', out['next'])
        self.assertFalse(out['review_delivered_to_owner']); self.assertFalse(out['executed'])
        self.assertEqual(len(self.p.messages), self.sent)                     # no card
        self.assertNotIn(self.b.plan(pid)['status'], ('reviewed', 'completed', 'executing'))
        self.assertEqual(self.b.tasks.row(self.id)['status'], 'active')

    def test_a_review_of_a_plan_with_a_commit_step_gets_the_refusal_a_step_would(self):
        pid = self.prepared('review-0585-a3-2', [{'kind': 'click', 'ref': 'cart'}])
        out = self.b.call('review', {'id': pid})
        as_step = self.step([{'kind': 'click', 'ref': 'cart'}])
        self.assertEqual(out['status'], 'refused_read_only')
        self.assertEqual((out['stop_reason'], out['reason']), (as_step['stop_reason'], as_step['reason']))
        self.assertFalse(out['review_delivered_to_owner'])
        self.assertEqual(len(self.p.messages), self.sent)
        self.assertNotIn(self.b.plan(pid)['status'], ('reviewed', 'completed', 'executing'))


class TwoTasksOnOneBrowser(OnTheSite):
    """A review request is judged by the plan's own task: a plan of an autonomous task on a browser where a read-only task is the
    running one still gets its card; a plan with no task is judged by the running task."""
    MODE = 'autonomous'

    def test_a_plan_of_an_autonomous_task_gets_its_card_while_a_read_only_task_runs_on_the_browser(self):
        out = self.step([{'kind': 'click', 'ref': 'place'}])
        self.assertEqual(out['status'], 'needs_separate_review')
        auto = self.id
        t = self.b.call('task_prepare', {'request_id': 'a3-read-0585', 'session_id': self.s['id'], 'title': 'Cable price', 'goal': 'Read the price of a USB-C cable.',
                                         'mode': 'research', 'facts': ['USB-C cable 6 ft'], 'max_steps': 10})
        with self.b.db() as db:                                 # both open; the read-only one started last, so it is the running one
            db.execute("UPDATE web_tasks SET status='active',activated=?,context=? WHERE id=?", (time.time() + 5, json.dumps(CONTEXT), t['id']))
        self.assertEqual(self.b.session_task(self.b.session(self.s['id']), ('active',))[0], t['id'])
        sent = len(self.p.messages)
        got = self.b.call('review', {'id': out['action_id']})
        self.assertEqual(got['status'], 'reviewed'); self.assertTrue(got['review_delivered_to_owner'])
        self.assertGreater(len(self.p.messages), sent)
        self.assertEqual(self.b.tasks.row(auto)['status'], 'awaiting_approval')
        # a plan with no task of its own on that browser: the running read-only task judges it
        pid = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'a3-loose-0585', 'steps': [{'kind': 'click', 'ref': 'next'}]})['id']
        self.assertEqual(self.b.call('review', {'id': pid})['status'], 'no_review_needed')


class Autonomous(OnTheSite):
    """An autonomous task keeps today's rule (each click apart from entries, unless entries and their button share a form) and its
    review card."""
    MODE = 'autonomous'

    def test_an_autonomous_task_is_still_told_to_send_clicks_separately(self):
        with self.assertRaisesRegex(ValueError, 'Review each click/navigation/upload/key press separately from entering fields'):
            self.step([{'kind': 'fill', 'ref': 'q', 'value': 'USB-C cable 6 ft'}, {'kind': 'key', 'key': 'Enter', 'ref': 'q'}])

    def test_an_autonomous_task_still_gets_its_review_card(self):
        sent = len(self.p.messages)
        out = self.step([{'kind': 'click', 'ref': 'place'}])
        self.assertEqual(out['status'], 'needs_separate_review')
        got = self.b.call('review', {'id': out['action_id']})
        self.assertEqual(got['status'], 'reviewed'); self.assertTrue(got['review_delivered_to_owner'])
        self.assertGreater(len(self.p.messages), sent)


if __name__ == '__main__':
    unittest.main()
