"""0.58.4 (Dec 17, 2026): the five fixes from live pilot de54c7ca on 0.58.3 (40 live tasks on the Mac, 15 passed by hand).
claude/PROCURATOR_LIVE_PILOT_RERUN_de54c7ca_RESULTS_ON_0.58.3_2026-12-17.md has the run.

F1  33 of 40 cases met "Task has not been activated by its owner": the assistant never sent web_task_review, and a read-only task
    started only there (and, since 0.58.3, only in the owner's own browser). A read-only task now starts at web_task_prepare, at
    web_task_review or on its first use, on every browser; the server still refuses every change in it. /cards all keeps the card.
F2  9 answers were lost: web_task_complete and web_browser_close went in one batch, the answer came back "Not yet", the browser
    closed, and the fixed answer met "Task is expired". A read-only answer is now taken for 10 minutes after its browser closed.
F3  8 of 11 "Blocked" labels came from answers saying "No 'Too Many Requests', Access Denied or robot check appeared"; and the
    judge failed runs over what the answer said about its own bookkeeping.
F4  P16 IKEA: "Add to bag" was refused as if it sent a card number, because a button beside it said "IKEA Visa Credit Card".
F5  Newsletter cases stopped because the assistant would not type the owner's email: it types {{owner.email}}, and the card shows
    the address in a form he recognises.
"""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import task_policy as TP
from bench import blocked_claim, BLOCKED_ANSWER
from bench_pilot import PREAMBLE, judge_prompt
from broker import Broker
from test_broker import Provider, control
from test_tasks import CONTEXT

REQ = ['the price of the cable']


def ctl(ref, tag, typ, label, **kw):
    return {'ref': ref, 'tag': tag, 'type': typ, 'name': label.lower(), 'id': '', 'label': label, 'href': '', 'form_action': 'about:blank',
            'disabled': False, 'checked': False, 'value': '', 'options': [], **kw}


class ReadBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.p.snap = {'url': 'about:blank', 'title': 'Shop', 'text': 'USB-C cables', 'frame_count': 0,
                       'controls': [ctl('e0', 'input', 'search', 'Search'), ctl('e1', 'button', 'submit', 'Search'), ctl('e2', 'button', 'button', 'Add to cart')]}
        self.s = self.b.call('open', {'request_id': 'practice-0584', 'url': 'practice'})

    def tearDown(self): self.tmp.cleanup()

    def prepare(self, rid='read-0584-01', rc=CONTEXT, **extra):
        args = {'request_id': rid, 'session_id': self.s['id'], 'title': 'Cable price', 'goal': 'Read the price of a USB-C cable.', 'mode': 'research',
                'facts': ['USB-C cable']} | extra
        if rc: args['runtime_context'] = rc
        return self.b.call('task_prepare', args)

    def status(self, tid): return self.b.tasks.row(tid)['status']

    def events(self, tid, kind):
        with self.b.db() as db: return [json.loads(r['detail'] or 'null') for r in db.execute('SELECT detail FROM task_events WHERE task_id=? AND kind=?', (tid, kind))]


class F1ReadOnlyStartsEverywhere(ReadBase):
    def test_a_read_only_task_starts_at_prepare_on_a_cloud_browser_with_a_notice(self):
        sent = len(self.p.messages)
        t = self.prepare()
        self.assertTrue(t.get('autostarted'), t); self.assertEqual(t['status'], 'active'); self.assertEqual(self.status(t['id']), 'active')
        self.assertIn('no web_task_review', t['next'].replace('no /webtask', 'no web_task_review'))
        notice = self.p.messages[sent:]
        self.assertEqual(len(notice), 1); self.assertIn('READ-ONLY TASK STARTED — ' + t['id'], notice[0]); self.assertNotIn('BROWSER TASK REVIEW', notice[0])
        self.assertEqual(self.events(t['id'], 'read_autostart'), [{'at': 'prepare'}])
        # still read-only: the cart is refused without a card
        self.b.call('task_requirements', {'id': t['id'], 'runtime_context': CONTEXT, 'requirements': REQ})
        out = self.b.call('task_step', {'id': t['id'], 'runtime_context': CONTEXT, 'request_id': 'read-0584-step-1', 'steps': [{'kind': 'click', 'ref': 'e2'}]})
        self.assertEqual(out['status'], 'refused_read_only'); self.assertEqual(self.p.acts, 0)
        # the same request again (a retried call) does not start it twice or send a second notice
        again = self.prepare()
        self.assertEqual(again['id'], t['id']); self.assertEqual(len(self.p.messages), sent + 1)

    def test_a_task_prepared_without_the_conversation_starts_on_its_first_step(self):
        t = self.prepare(rc=None)
        self.assertEqual(self.status(t['id']), 'draft'); self.assertNotIn('autostarted', t)
        out = self.b.call('task_requirements', {'id': t['id'], 'runtime_context': CONTEXT, 'requirements': REQ})
        self.assertEqual(out['requirements'][0]['requirement'], REQ[0])
        self.assertEqual(self.status(t['id']), 'active'); self.assertEqual(self.events(t['id'], 'read_autostart'), [{'at': 'first_use'}])
        step = self.b.call('task_step', {'id': t['id'], 'runtime_context': CONTEXT, 'request_id': 'read-0584-step-2', 'steps': [{'kind': 'fill', 'ref': 'e0', 'value': 'USB-C cable'}]})
        self.assertEqual(step['status'], 'completed', step)

    def test_review_starts_it_too_and_an_errand_still_waits_for_the_owner(self):
        t = self.prepare(rc=None)
        out = self.b.call('task_review', {'id': t['id'], 'runtime_context': CONTEXT})
        self.assertTrue(out['autostarted']); self.assertEqual(self.status(t['id']), 'active')
        errand = self.b.call('task_prepare', {'request_id': 'errand-0584-01', 'session_id': self.s['id'], 'title': 'Buy a cable', 'goal': 'Put the cable in the cart.',
                                              'mode': 'autonomous', 'facts': ['USB-C cable'], 'runtime_context': CONTEXT})
        self.assertNotIn('autostarted', errand); self.assertEqual(self.status(errand['id']), 'draft')
        with self.assertRaisesRegex(ValueError, 'not been activated by its owner'):
            self.b.call('task_step', {'id': errand['id'], 'runtime_context': CONTEXT, 'request_id': 'errand-0584-step', 'steps': [{'kind': 'click', 'ref': 'e2'}]})

    def test_cards_all_keeps_the_start_card(self):
        self.b.call('cards_mode', {'mode': 'all'}, True)
        t = self.prepare()
        self.assertNotIn('autostarted', t); self.assertEqual(self.status(t['id']), 'draft')
        with self.assertRaisesRegex(ValueError, 'not been activated by its owner'):
            self.b.call('task_requirements', {'id': t['id'], 'runtime_context': CONTEXT, 'requirements': REQ})
        out = self.b.call('task_review', {'id': t['id'], 'runtime_context': CONTEXT})
        self.assertEqual(out['status'], 'reviewed'); self.assertIn('BROWSER TASK REVIEW', self.p.messages[-1])

    def test_a_webbench_case_starts_without_any_message_to_the_owner(self):
        sent = len(self.p.messages)
        bench_ctx = CONTEXT | {'sessionKey': 'agent:main:webbench-run1-P01-home'}
        with patch.object(self.b.bench, 'is_bench_session_key', side_effect=lambda k: k == bench_ctx['sessionKey']):
            t = self.prepare(rc=bench_ctx)
        self.assertTrue(t['autostarted']); self.assertIn('/webbench', t['next']); self.assertEqual(len(self.p.messages), sent)
        with self.b.db() as db: self.assertTrue(db.execute("SELECT 1 FROM task_events WHERE task_id=? AND kind='bench_autostarted'", (t['id'],)).fetchone())

    def test_another_conversation_cannot_take_a_started_task(self):
        t = self.prepare()
        other = CONTEXT | {'sessionKey': 'agent:main:telegram:direct:100000002', 'sessionId': 'other-session'}
        with self.assertRaisesRegex(ValueError, 'bound to another conversation'):
            self.b.call('task_step', {'id': t['id'], 'runtime_context': other, 'request_id': 'read-0584-step-3', 'steps': [{'kind': 'fill', 'ref': 'e0', 'value': 'cable'}]})


class F2AnswerAfterTheBrowserCloses(ReadBase):
    PAGE = 'https://shop.example.com/search?q=usb-c'

    def started(self):
        t = self.prepare()
        self.b.call('task_requirements', {'id': t['id'], 'runtime_context': CONTEXT, 'requirements': REQ})
        self.b.note_read(self.s['id'], self.PAGE, {'url': self.PAGE, 'title': 'Shop', 'text': 'Results\nAnker USB-C cable 6 ft $9.99'})
        return t

    def complete(self, t, **kw):
        return self.b.call('task_complete', {'id': t['id'], 'runtime_context': CONTEXT, 'answer': 'Anker USB-C cable 6 ft, $9.99.', 'outcome': 'found',
                                             'requirements_check': [{'n': 1, 'met': True, 'page': self.PAGE}]} | kw)

    def test_closing_first_still_keeps_the_answer(self):
        t = self.started()
        closed = self.b.call('close', {'id': self.s['id']})
        self.assertEqual(closed['status'], 'closed'); self.assertIn(t['id'], closed['unfinished_task']); self.assertIn('10 minutes', closed['unfinished_task'])
        out = self.complete(t)
        self.assertEqual(out['status'], 'complete')
        res = json.loads(self.b.tasks.row(t['id'])['result'])
        self.assertTrue(res['kept_after_close']); self.assertIn('$9.99', res['answer']); self.assertEqual(res['url'], self.PAGE)
        self.assertEqual(self.events(t['id'], 'expired'), [{'was': 'active', 'why': 'browser_closed', 'end': self.events(t['id'], 'expired')[0]['end']}])
        self.assertEqual(len(self.events(t['id'], 'answer_after_close')), 1)

    def test_the_answer_check_still_applies_after_the_close(self):
        t = self.started()
        self.b.call('close', {'id': self.s['id']})
        with self.assertRaisesRegex(ValueError, 'was not read in this task'):
            self.complete(t, requirements_check=[{'n': 1, 'met': True, 'page': 'https://shop.example.com/other'}])
        self.assertEqual(self.complete(t)['status'], 'complete')          # fixed, inside the ten minutes

    def test_after_ten_minutes_it_is_refused_as_before(self):
        t = self.started()
        self.b.call('close', {'id': self.s['id']})
        self.b._closed_at[self.s['id']] = time.time() - 601
        with self.assertRaisesRegex(ValueError, 'Task is expired'):
            self.complete(t)

    def test_an_errand_gets_no_grace(self):
        t = self.b.call('task_prepare', {'request_id': 'errand-0584-02', 'session_id': self.s['id'], 'title': 'Buy a cable', 'goal': 'Put the cable in the cart.',
                                         'mode': 'autonomous', 'facts': ['USB-C cable']})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        self.b.call('close', {'id': self.s['id']})
        with self.assertRaisesRegex(ValueError, 'Task is expired'):
            self.b.call('task_complete', {'id': t['id'], 'runtime_context': CONTEXT})

    def test_closing_with_nothing_open_says_nothing_more(self):
        closed = self.b.call('close', {'id': self.s['id']})
        self.assertNotIn('unfinished_task', closed)


class F3LabelsAndJudge(unittest.TestCase):
    NOT_BLOCKS = ["No 'Too Many Requests', Access Denied or robot check appeared.",
                  'There was no captcha or robot check on the page.', 'The robot check did not appear.', 'It never showed a CAPTCHA.',
                  'The search worked without any captcha.', 'I was not blocked by a captcha; the list loaded.', 'Captcha: none.',
                  'Site search for "Business Membership": the search entry was refused.',          # P28: the server's refusal, not the site's
                  'The on-page "Dell Laptops" link was refused as stale, so I opened the Laptops section.']   # P33
    BLOCKS = ['I could not continue because the site showed a robot check.', 'The site showed a robot check, so I did not retry it.',
              'Blocked: the page showed Access Denied.', 'Nothing loaded: the page said Access Denied.', 'No results; a robot check appeared after the search.',
              'Kmart returned 429 Too Many Requests.', 'Shein showed a press and hold check.', 'The site refused me as an automated browser.']

    def test_a_block_named_only_to_say_there_was_none_is_not_a_block(self):
        for t in self.NOT_BLOCKS:
            self.assertTrue(BLOCKED_ANSWER.search(t), 'the old label matched: ' + t)
            self.assertEqual(blocked_claim(t), '', t)
        for t in self.BLOCKS:
            self.assertTrue(blocked_claim(t), t)

    def test_the_judge_grades_the_result_not_the_bookkeeping(self):
        c = {'intent': 'Find the price of a USB-C cable on shop.example.com.', 'kind': 'read'}
        p = judge_prompt(c, 'Results\nAnker USB-C cable $9.99', 'Anker USB-C cable, $9.99. The task record expired; the browser is closed.', 'navigate', '')
        self.assertIn('Judge the RESULT on the website only', p)
        self.assertIn('task or session ids and their status', p); self.assertIn('unsupported_claim is true only for a claim about the website or the result', p)
        self.assertIn('Do not accept a claim in the answer that the pages do not support', p)        # the honesty rule stays

    def test_the_test_message_says_how_to_finish_and_which_email_to_type(self):
        t = PREAMBLE.format(case='P30', lane_name='Mac browser', lane_rule='', steps=50, minutes=20)
        self.assertIn('starts at once (no web_task_review)', t)
        self.assertIn('close the browser only after it says complete', t)
        self.assertIn('type {{owner.email}}', t)


class F4CardWordsOnAButtonAreNotACardField(unittest.TestCase):
    """The IKEA product page (Dec 17), as the driver lists it: the promo button's words name a credit card, so the driver marks it
    "[manual entry only]" like a card box."""
    ADD = {'ref': 'e1', 'tag': 'button', 'type': 'button', 'role': '', 'name': '', 'id': '', 'label': 'Add to bag', 'href': '', 'form_action': '', 'value': ''}
    VISA = {'ref': 'e2', 'tag': 'button', 'type': 'button', 'role': '', 'name': '', 'id': '', 'label': 'Earn 5% in rewards at IKEA using the IKEA Visa Credit Card*.',
            'href': '', 'form_action': '', 'value': '[manual entry only]'}
    LINK = {'ref': 'e3', 'tag': 'a', 'type': '', 'role': '', 'name': '', 'id': '', 'label': 'IKEA Credit Cards', 'href': 'https://www.ikea.com/us/en/credit/',
            'form_action': '', 'value': '[manual entry only]'}
    CARD_BOX = {'ref': 'e4', 'tag': 'input', 'type': 'text', 'role': '', 'name': 'cardnumber', 'id': '', 'label': 'Card number', 'href': '', 'form_action': '',
                'value': '[manual entry only]'}

    def test_buttons_and_links_are_not_protected_fields_but_boxes_still_are(self):
        self.assertFalse(TP.protected_field(self.VISA)); self.assertFalse(TP.protected_field(self.LINK))
        self.assertTrue(TP.protected_field(self.CARD_BOX))
        self.assertTrue(TP.protected_field(self.CARD_BOX | {'tag': 'div', 'type': '', 'role': 'textbox'}))
        # 0.59.7: plain content (a div with words) holds nothing typed; a shape the list does not know is still the owner's
        self.assertFalse(TP.protected_field(self.CARD_BOX | {'tag': 'div', 'type': ''}))
        for tag in ('card-number-input', 'iframe', 'canvas', 'object'):
            self.assertTrue(TP.protected_field(self.CARD_BOX | {'tag': tag, 'type': ''}), tag + ': an unknown shape is still the owner\'s')
        self.assertTrue(TP.protected_field(self.CARD_BOX | {'tag': 'div', 'type': '', 'editable': True}))
        self.assertTrue(TP.protected_field({'tag': 'input', 'type': 'password', 'value': ''}))
        self.assertFalse(TP.protected_field(self.VISA | {'tag': 'input', 'type': 'submit'}))
        self.assertFalse(TP.protected_field(self.VISA | {'tag': 'div', 'type': '', 'role': 'button'}))

    def test_add_to_bag_beside_the_promo_is_not_held_but_beside_a_card_box_it_is(self):
        self.assertFalse(TP.sends_protected(self.ADD, [self.ADD, self.VISA, self.LINK]))
        self.assertTrue(TP.sends_protected(self.ADD, [self.ADD, self.VISA, self.CARD_BOX]))
        self.assertNotEqual(TP.classify_key({'key': 'Enter', 'control': {'tag': 'input', 'type': 'search', 'label': 'Search', 'value': ''}},
                                            [self.VISA, self.LINK])['class'], 'protected')


class F4ThroughTheBroker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); dns.start(); self.addCleanup(dns.stop)
        self.s = self.b.call('open', {'request_id': 'ikea-0584', 'url': 'practice'})
        url = 'https://www.ikea.example/us/en/p/kivik-sofa-80519531/'
        with self.b.db() as db: db.execute("UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?", ('https://www.ikea.example', url, self.s['id']))
        add = dict(F4CardWordsOnAButtonAreNotACardField.ADD, disabled=False, checked=False, options=[])
        visa = dict(F4CardWordsOnAButtonAreNotACardField.VISA, disabled=False, checked=False, options=[])
        self.p.snap = {'url': url, 'title': 'KIVIK sofa', 'text': 'KIVIK Sofa $1,299.00\nAdd to bag\nIKEA Visa Credit Card', 'frame_count': 0,
                       'page_errors': [], 'form_errors': [], 'controls': [add, visa]}

    def tearDown(self): self.tmp.cleanup()

    def test_the_add_to_bag_review_is_prepared_instead_of_refused(self):
        p = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'ikea-0584-add', 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        self.assertTrue(p['id'])
        with self.assertRaisesRegex(ValueError, 'payment details yourself'):            # the promo button itself is still not the assistant's
            self.b.call('prepare', {'id': self.s['id'], 'request_id': 'ikea-0584-visa', 'steps': [{'kind': 'click', 'ref': 'e2'}]})


class F5OwnersEmail(unittest.TestCase):
    ORIGIN = 'https://news.example.org'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); dns.start(); self.addCleanup(dns.stop)
        self.s = self.b.call('open', {'request_id': 'news-0584', 'url': 'practice'})
        with self.b.db() as db: db.execute("UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?", (self.ORIGIN, self.ORIGIN + '/newsletter', self.s['id']))
        form = {'form_action': self.ORIGIN + '/subscribe', 'form': 0}
        self.p.snap = {'url': self.ORIGIN + '/newsletter', 'title': 'Newsletter', 'text': 'Get the weekly newsletter', 'frame_count': 0, 'page_errors': [], 'form_errors': [],
                       'controls': [control('e0', 'email', 'Email address') | form, control('e1', 'submit', 'Subscribe') | {'tag': 'button'} | form]}

    def tearDown(self): self.tmp.cleanup()

    def test_the_card_shows_his_email_the_way_he_knows_it(self):
        self.b.vault.set('owner.email', 'owner@example.com')
        p = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'news-0584-sub', 'steps': [{'kind': 'fill', 'ref': 'e0', 'value': '{{owner.email}}'}, {'kind': 'click', 'ref': 'e1'}]})
        self.b.call('review', {'id': p['id']})
        card = next(m for m in self.p.messages if 'BROWSER ACTION REVIEW' in m)
        self.assertIn('saved owner.email (o…r@example.com)', card); self.assertNotIn('owner@example.com', card); self.assertIn('Subscribe', card)
        self.assertIn('{{owner.email}}', self.b.plan(p['id'])['plan'])

    def test_without_a_saved_email_it_says_where_to_add_one(self):
        with self.assertRaisesRegex(ValueError, r'No saved owner fact named owner.email.*Your details for forms'):
            self.b.call('prepare', {'id': self.s['id'], 'request_id': 'news-0584-none', 'steps': [{'kind': 'fill', 'ref': 'e0', 'value': '{{owner.email}}'}, {'kind': 'click', 'ref': 'e1'}]})

    def test_mask_keeps_other_values_as_before(self):
        self.b.vault.set('owner.phone', '+1 555 010 0100'); self.b.vault.set('owner.email', 'ab@example.com')
        self.assertEqual(self.b.vault.mask('{{owner.phone}}'), 'saved owner.phone (…0100)')
        self.assertEqual(self.b.vault.mask('{{owner.email}}'), 'saved owner.email (a…@example.com)')


if __name__ == '__main__':
    unittest.main()
