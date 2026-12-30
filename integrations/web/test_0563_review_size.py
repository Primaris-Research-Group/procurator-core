"""0.56.3 (Dec 6, a company home page with a long feed, on the owner's PC: "the browser blocked my click because the page was too
large to review", for the link "Pay Stubs/W-2"; then the same again inside the task the owner approved for it).

Three causes, each pinned here:
1. A review card that did not fit one Telegram message was refused whatever the step was, and the card lists every field of the
   page. In relaxed mode an ordinary chat click runs with no card at all, and was refused for the size of a card nobody would get.
2. Outside relaxed mode, and inside a task for a step the task does not run by itself, the card is now shortened in fixed steps
   (empty fields counted, not listed; for a step that sends nothing, the fields counted). Steps, values and filled fields stay exact.
3. "Pay" in COMMIT had no payroll rule (0.51.5 gave it to the four other patterns), so a task could not list the link as routine.
0.59.23: filled fields that do not fit go to the owner as a file with the card, and a final, commit or protected BUTTON on a page
that lists more than 120 controls gets a card too (test_long_page_press). Still refused: a card whose own steps do not fit."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import site_logins
import task_policy as T
from broker import Broker, REVIEW_LIMIT, hand_back, plain_link, review_units, sends_nothing
from test_broker import Provider
from test_tasks import CONTEXT

ORIGIN = 'https://portal.example.com'
PAGE = ORIGIN + '/acme/home/'
PAYROLL = 'https://apps.example.net/home/payroll/0oa1/aln1'


def ctl(ref, tag, typ, label, href='', **kw):
    return {'ref': ref, 'tag': tag, 'type': typ, 'name': '', 'id': '', 'label': label, 'href': href, 'form_action': '', 'disabled': False,
            'checked': False, 'value': '', 'options': [], **kw}


def feed(extra=(), truncated=False):
    """A home page with shortcut links and a long feed: a comment box, a Like button and a bookmark box for each post."""
    controls = [ctl('e0', 'input', 'text', 'Search Posts, Topics or People'), ctl('t0', 'a', '', 'Pay Stubs/W-2', PAYROLL),
                ctl('t1', 'a', '', 'Learning Center', 'https://learn.example.net/')] + list(extra)
    for i in range(36):
        controls += [ctl('c%d' % i, 'textarea', '', 'Write a comment on "Reminder: enrollment and direct deposit changes %d"' % i),
                     ctl('l%d' % i, 'button', 'button', 'Like'), ctl('b%d' % i, 'input', 'checkbox', 'Bookmark post %d: Thank you, compliance training all-stars' % i)]
    return {'url': PAGE, 'title': 'Home', 'text': 'Featured\nRecently featured content from all of your topics', 'frame_count': 0,
            'controls': controls, 'controls_truncated': truncated, 'page_errors': [], 'form_errors': []}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); dns.start(); self.addCleanup(dns.stop)
        self.s = self.b.call('open', {'request_id': 'practice-size-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (ORIGIN, PAGE, self.s['id']))
        self.p.snap = feed(); self.n = 0

    def tearDown(self):
        site_logins.RELAXED[0] = False; self.tmp.cleanup()

    def relaxed(self, on=True): self.b.call('relaxed_mode', {'on': on}, True)

    def prepare(self, steps, **kw):
        self.n += 1
        return self.b.call('prepare', {'id': self.s['id'], 'request_id': 'size-step-%04d' % self.n, 'steps': steps, **kw})

    def card(self, plan_id):
        n = len(self.p.messages); out = self.b.call('review', {'id': plan_id})
        return out, next((m for m in self.p.messages[n:] if 'BROWSER ACTION REVIEW' in m), None)

    def task(self, **kw):
        t = self.b.call('task_prepare', {'request_id': 'size-task-1', 'session_id': self.s['id'], 'title': 'Open pay stubs', 'goal': 'Open Pay Stubs/W-2.', **kw})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        return t['id']

    def step(self, tid, steps):
        self.n += 1
        return self.b.call('task_step', {'id': tid, 'runtime_context': CONTEXT, 'request_id': 'size-task-step-%04d' % self.n, 'steps': steps})


class TheReportedCase(Base):
    def test_the_full_card_of_this_page_does_not_fit_one_message(self):
        """The page of the report: without the short forms the card for one click on a link is over the limit."""
        p = self.prepare([{'kind': 'click', 'ref': 't0'}]); plan = json.loads(self.b.plan(p['id'])['plan'])
        self.assertGreater(review_units(Broker.preview_text(plan)), REVIEW_LIMIT)
        self.assertLessEqual(review_units(Broker.preview(plan)), REVIEW_LIMIT)

    def test_relaxed_a_click_on_a_link_runs_at_once_whatever_the_size_of_the_page(self):
        self.relaxed()
        p = self.prepare([{'kind': 'click', 'ref': 't0'}])                       # was: "too large for a complete Telegram review"
        out, card = self.card(p['id'])
        self.assertTrue(out['ran_without_card']); self.assertEqual(out['status'], 'completed'); self.assertEqual(self.p.acts, 1); self.assertIsNone(card)

    def test_not_relaxed_the_owner_gets_a_card_that_fits_and_says_what_it_left_out(self):
        self.p.snap['controls'][0]['value'] = 'open enrollment'                 # one field holds something
        p = self.prepare([{'kind': 'click', 'ref': 't0'}])
        out, card = self.card(p['id'])
        self.assertEqual(out['status'], 'reviewed'); self.assertEqual(self.p.acts, 0)
        self.assertLessEqual(review_units(card), 4096)
        self.assertIn('Click "Pay Stubs/W-2"', card); self.assertIn('Link goes to: ' + PAYROLL, card)
        self.assertIn('• Search Posts, Topics or People: "open enrollment"', card)   # a field that holds something is still shown
        self.assertIn('Not listed, to fit one message: 72 empty fields or unticked boxes', card)
        self.assertNotIn('Write a comment', card)
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)['status'], 'completed')

    def test_in_a_task_that_does_not_list_the_link_it_goes_to_a_card_not_to_a_refusal(self):
        tid = self.task()                                                        # the default mode: exact
        out = self.step(tid, [{'kind': 'click', 'ref': 't0'}])
        self.assertEqual(out['status'], 'needs_separate_review'); self.assertEqual(self.p.acts, 0)

    def test_a_task_may_list_the_pay_stubs_link_as_a_routine_click(self):
        tid = self.task(clicks=[{'label': 'Pay Stubs/W-2', 'url': PAGE, 'tag': 'a', 'type': '', 'role': ''}])   # was: "final commitments cannot be routine controls"
        self.assertEqual(self.step(tid, [{'kind': 'click', 'ref': 't0'}])['status'], 'completed'); self.assertEqual(self.p.acts, 1)

    def test_a_task_still_cannot_list_a_payment_button(self):
        for label in ('Pay now', 'Pay', 'Make a payment', 'Pay bill', 'Pay $25.00'):
            with self.assertRaisesRegex(ValueError, 'cannot be routine controls'):
                self.task(clicks=[{'label': label, 'url': PAGE, 'tag': 'button', 'type': 'button', 'role': ''}])


class PayrollWords(unittest.TestCase):
    def test_commit_reads_pay_like_the_other_patterns(self):
        for label in ('Pay Stubs/W-2', 'Pay Stubs', 'Pay stub', 'View pay statements', 'Pay history', 'Pay slips', 'Pay period details', 'Pay-stubs'):
            self.assertIsNone(T.COMMIT.search(label), label)
        for label in ('Pay', 'Pay now', 'Pay bill', 'Pay $25.00', 'Pay with card', 'Make a payment', 'Submit', 'Confirm', 'Cancel order', 'Delete'):
            self.assertIsNotNone(T.COMMIT.search(label), label)

    def test_a_submit_button_that_pays_is_still_final(self):
        self.assertEqual(T.classify_target({'tag': 'button', 'type': 'submit', 'label': 'Pay'}, {'url': PAGE})['class'], 'final')
        self.assertEqual(T.classify_target({'tag': 'a', 'type': '', 'label': 'Pay Stubs/W-2', 'href': PAYROLL}, {'url': PAGE})['class'], 'navigate')


class ShortForms(Base):
    def test_a_card_that_fits_is_unchanged(self):
        self.p.snap = {**feed(), 'controls': feed()['controls'][:6]}
        plan = json.loads(self.b.plan(self.prepare([{'kind': 'click', 'ref': 't0'}])['id'])['plan'])
        self.assertEqual(Broker.preview(plan), Broker.preview_text(plan)); self.assertNotIn('Not listed', Broker.preview(plan))

    def test_a_step_that_sends_nothing_on_a_page_of_filled_fields_counts_the_fields(self):
        fields = [ctl('f%d' % i, 'input', 'text', 'Line %d of the weekly report, cost centre and comment' % i, value='A value the page already holds, number %d' % i) for i in range(60)]
        self.p.snap = feed(extra=fields)
        plan = json.loads(self.b.plan(self.prepare([{'kind': 'click', 'ref': 't1'}])['id'])['plan'])
        self.assertTrue(sends_nothing(plan)); text = Broker.preview(plan)
        self.assertLessEqual(review_units(text), REVIEW_LIMIT)
        self.assertIn('Click "Learning Center"', text); self.assertIn('Link goes to: https://learn.example.net/', text)
        self.assertIn('The page has 133 form fields, not listed here: this step types and sends nothing', text)

    def test_a_button_that_sends_filled_fields_that_do_not_fit_gets_a_card_and_a_file(self):
        form = {'form_action': ORIGIN + '/report/save', 'form': 0}
        fields = [ctl('f%d' % i, 'input', 'text', 'Line %d of the weekly report, cost centre and comment' % i, value='A value the page already holds, number %d' % i, **form) for i in range(60)]
        self.p.snap = feed(extra=fields + [ctl('sv', 'button', 'submit', 'Submit report', **form)])
        self.relaxed()                                                           # relaxed mode never runs a final step without a card
        files = []; self.p.telegram_file = lambda data, name, caption: files.append((name, bytes(data).decode(), caption))
        out, card = self.card(self.prepare([{'kind': 'click', 'ref': 'sv'}])['id'])   # until 0.59.23: "too large for a complete Telegram review"
        self.assertEqual(out['status'], 'reviewed'); self.assertEqual(self.p.acts, 0); self.assertLessEqual(review_units(card), 4096)
        self.assertIn('Click "Submit report"', card); self.assertIn('Broker check: FINAL', card)
        self.assertIn('The page has 60 filled fields or ticks, too many for one message: they are in the file sent with this card.', card)
        self.assertEqual(len(files), 1); self.assertIn('number 59"', files[0][1]); self.assertIn('Click "Submit report"', files[0][1])

    def test_without_a_way_to_send_the_file_there_is_no_card(self):
        fields = [ctl('f%d' % i, 'input', 'text', 'Line %d of the weekly report, cost centre and comment' % i, value='A value the page already holds, number %d' % i) for i in range(60)]
        self.p.snap = feed(extra=fields + [ctl('sv', 'button', 'submit', 'Submit report')])
        p = self.prepare([{'kind': 'click', 'ref': 'sv'}])
        with self.assertRaisesRegex(ValueError, 'cannot take the rest as a file here, so no card was sent. Nothing was pressed'): self.b.call('review', {'id': p['id']})
        self.assertEqual(self.p.acts, 0)

    def test_steps_that_do_not_fit_one_message_are_still_refused(self):
        self.p.snap = feed(extra=[ctl('g%d' % i, 'textarea', '', 'Answer to question number %d of the form' % i) for i in range(8)])
        with self.assertRaisesRegex(ValueError, 'too large for a complete Telegram review') as e:
            self.prepare([{'kind': 'fill', 'ref': 'g%d' % i, 'value': ('An answer of some length. ' * 19)[:480]} for i in range(8)])
        self.assertIn('Nothing was done', str(e.exception)); self.assertEqual(self.p.acts, 0)

    def test_typed_values_are_never_shortened(self):
        self.p.snap['controls'][0]['type'] = 'search'
        p = self.prepare([{'kind': 'fill', 'ref': 'e0', 'value': 'open enrollment deadline'}])
        plan = json.loads(self.b.plan(p['id'])['plan']); text = Broker.preview(plan)
        self.assertFalse(sends_nothing(plan))
        self.assertIn('Type "open enrollment deadline" into "Search Posts, Topics or People"', text)
        self.assertIn('Not listed, to fit one message', text); self.assertNotIn('not listed here', text)

    def test_what_counts_as_sending_nothing(self):
        cls = lambda c: {'target_class': {'class': c}}
        self.assertTrue(sends_nothing({'steps': [{'kind': 'navigate', 'url': PAGE}]}))
        self.assertTrue(sends_nothing({'steps': [{'kind': 'click', **cls('navigate')}]}))
        self.assertTrue(sends_nothing({'steps': [{'kind': 'key', 'key': 'Escape', **cls('neutral')}]}))
        for plan in ({'steps': []}, {'steps': [{'kind': 'click', **cls('final')}]}, {'steps': [{'kind': 'click', **cls('commit')}]}, {'steps': [{'kind': 'click', **cls('protected')}]},
                     {'steps': [{'kind': 'click'}]}, {'steps': [{'kind': 'fill', 'value': 'x'}]}, {'steps': [{'kind': 'select', 'value': 'x'}]}, {'steps': [{'kind': 'upload'}]},
                     {'steps': [{'kind': 'click', **cls('neutral')}], 'purchase': {'amount': 1}}, {'steps': [{'kind': 'click', **cls('neutral')}], 'repeat_of': 'a' * 16}):
            self.assertFalse(sends_nothing(plan), plan)

    def test_a_health_portal_card_is_left_alone(self):
        plan = {'steps': [{'kind': 'navigate', 'url': PAGE}], 'health': 'Example Health', 'title': 'x', 'url': PAGE}
        self.assertEqual(Broker.preview(plan), Broker.preview_text(plan))


class PagesWithMoreControlsThanAreListed(Base):
    def setUp(self):
        super().setUp()
        self.p.snap = feed(extra=[ctl('si', 'a', '', 'Sign in to the benefits site', 'https://benefits.example.net/start'),
                                  ctl('po', 'button', 'button', 'Place order')], truncated=True)

    def test_a_link_gets_its_card_whatever_its_words(self):
        p = self.prepare([{'kind': 'click', 'ref': 'si'}])                       # classed protected by its words; was "too large for a complete browser review"
        plan = json.loads(self.b.plan(p['id'])['plan'])
        self.assertEqual(plan['steps'][0]['target_class']['class'], 'protected'); self.assertTrue(plain_link(plan['steps'][0]))
        out, card = self.card(p['id'])
        self.assertEqual(out['status'], 'reviewed'); self.assertEqual(self.p.acts, 0)
        self.assertIn('Link goes to: https://benefits.example.net/start', card); self.assertIn('Broker check: PROTECTED', card)

    def test_relaxed_mode_does_not_run_a_final_link_without_a_card(self):
        self.p.snap['controls'].append(ctl('pn', 'a', '', 'Pay now', ORIGIN + '/billing/pay')); self.relaxed()
        out, card = self.card(self.prepare([{'kind': 'click', 'ref': 'pn'}])['id'])
        self.assertIsNone(out.get('ran_without_card')); self.assertEqual(self.p.acts, 0); self.assertIn('Broker check: FINAL', card)

    def test_a_final_button_there_gets_its_card_which_says_how_much_was_read(self):
        out, card = self.card(self.prepare([{'kind': 'click', 'ref': 'po'}])['id'])   # until 0.59.23: "too large for a complete browser review"
        self.assertEqual(out['status'], 'reviewed'); self.assertEqual(self.p.acts, 0)
        self.assertIn('Click "Place order"', card); self.assertIn('⚠ A long page:', card)

    def test_what_a_plain_link_is(self):
        link = lambda **kw: {'kind': 'click', 'control': {**ctl('x', 'a', '', 'Sign in', 'https://www.example.com/a'), **kw}}
        self.assertTrue(plain_link(link()))
        for step in (link(href='javascript:go()'), link(href=''), link(type='submit'), link(form_action='https://www.example.com/send'), link(tag='button'),
                     {**link(), 'kind': 'key'}, {'kind': 'click_xy'}, {**link(), 'kind': 'upload'}):
            self.assertFalse(plain_link(step), step)


class HandBack(unittest.TestCase):
    def test_a_home_browser_is_never_pointed_to_a_takeover_link(self):
        for provider in ('home:pc', 'home:mac', 'home:home'):
            text = hand_back({'id': 'a' * 16, 'provider_id': provider})
            self.assertNotIn('/webtakeover', text); self.assertIn('at that computer', text)
        self.assertIn('/webtakeover ' + 'a' * 16, hand_back({'id': 'a' * 16, 'provider_id': '00000000-0000-4000-8000-000000000001'}))


if __name__ == '__main__':
    unittest.main()
