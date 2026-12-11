"""0.57.0: Routines. A low-stakes step the owner approved card by card is learned, granted with a passkey, and then runs with
fewer cards (routines.py). From the Dec 9 practice quiz: fifteen cards for the same press on fifteen pages of one kind.

Pinned here, on a quiz shaped like that one (four radio options and a "Submit Your Answer" button the broker classes FINAL):
  * off by default: nothing is recorded, nothing changes on a plan, every press has its card;
  * anything that loosens needs a passkey; anything that tightens does not; some sites and some words can never be a routine;
  * an offer comes only after a clean run, never from the model;
  * level 1: one card starts a run, then the same press runs with no card; level 2: no card;
  * every check that can send a press back to a card, the two-miss brake, the limits, the decline that pauses;
  * what the owner gets: one progress line, one receipt, an activity entry per press with the routine's version and checks.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import routines as R
import site_logins
from broker import Broker
from test_broker import Provider

ORIGIN = 'https://quiz.example.com'
QUIZ = ORIGIN + '/app/question-bank/quizzes/635085/questions/%d'


def ctl(ref, tag, typ, label, **kw):
    return {'ref': ref, 'tag': tag, 'type': typ, 'name': '', 'id': '', 'label': label, 'href': '', 'form_action': '', 'disabled': False,
            'checked': False, 'value': '', 'options': [], **kw}


def question(n, picked='b', extra=(), submit='Submit Your Answer', errors=()):
    url = QUIZ % n
    opts = [ctl('o' + k, 'input', 'radio', 'Option %s. An answer about topic %d' % (k.upper(), n), form_action=url, checked=(k == picked), value=k) for k in 'abcd']
    return {'url': url, 'title': 'Question %d - Custom Quiz - Example Bank' % n, 'text': 'Question %d of 15\nA 54-year-old patient …' % n, 'frame_count': 0,
            'controls': opts + [ctl('s0', 'button', 'submit', submit, form_action=url), ctl('n0', 'a', '', 'Next Question', href=QUIZ % (n + 1))] + list(extra),
            'controls_truncated': False, 'page_errors': list(errors), 'form_errors': []}


class StatusProvider(Provider):
    """The test chat can edit a message in place, like the real one."""
    def __init__(self):
        super().__init__()
        self.status = []          # (text, edited message id or None)

    def telegram_status(self, text, message_id=None):
        self.status.append((text, message_id))
        return message_id or '700'


class Base(unittest.TestCase):
    provider = StatusProvider

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(lambda: site_logins.RELAXED.__setitem__(0, False))
        self.p = self.provider()
        self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))])
        dns.start()
        self.addCleanup(dns.stop)
        cap = patch.dict(os.environ, {'WEB_CLOUD_BROWSERS': '5'})      # these tests open a browser per run
        cap.start()
        self.addCleanup(cap.stop)
        self.r = self.b.routines
        self.r._public = 'https://box.example.org/assistant/dashboard'
        self.clock = [1_796_800_000.0]
        self.r.now = lambda: self.clock[0]
        self.n = 0
        self.s = self.browser()

    def browser(self):
        self.n += 1
        s = self.b.call('open', {'request_id': 'routine-open-%04d' % self.n, 'url': 'practice'})
        with self.b.db() as db:
            db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (ORIGIN, QUIZ % 1, s['id']))
        return s

    def later(self, seconds):
        self.clock[0] += seconds

    def change(self, change, passkey=True):
        return self.b.call('routines_change', {'change': change, 'passkey': passkey, 'by': 'test'}, True)

    def on(self, **settings):
        self.change({'kind': 'settings', 'set': {'enabled': True, **settings}})
        self.change({'kind': 'site_add', 'domain': 'quiz.example.com', 'paths': ['/app/question-bank/']})

    def press(self, n, ref='s0', s=None, snap=None, **review_args):
        """Prepare the press on question n and send it for review. Returns (review result, the card text or None, plan id)."""
        self.p.snap = snap or question(n)
        self.n += 1
        p = self.b.call('prepare', {'id': (s or self.s)['id'], 'request_id': 'routine-step-%04d' % self.n, 'steps': [{'kind': 'click', 'ref': ref}]})
        before = len(self.p.messages)
        out = self.b.call('review', {'id': p['id'], **review_args})
        card = next((m for m in self.p.messages[before:] if 'BROWSER ACTION REVIEW' in m), None)
        return out, card, p['id']

    def approve(self, plan_id):
        return self.b.call('execute', {'id': plan_id, 'hash': self.b.plan(plan_id)['hash'][:16]}, True)

    def learn(self, count=3, start=1):
        for n in range(start, start + count):
            out, card, pid = self.press(n)
            self.assertIsNotNone(card, 'question %d' % n)
            self.assertEqual(self.approve(pid)['status'], 'completed')
            self.later(40)

    def offered(self):
        self.later(R.OFFER_IDLE_S + 1)
        made = self.r.scan_offers()
        return made[0] if made else None

    def routine(self, level=1, **grant):
        self.on()
        self.learn()
        oid = self.offered()
        self.assertIsNotNone(oid)
        out = self.change({'kind': 'grant', 'offer': oid, 'level': level, **grant})
        return self.r.get(out['name'])


class OffByDefault(Base):
    def test_nothing_is_recorded_and_plans_are_unchanged(self):
        self.assertFalse(self.r.settings()['enabled'])
        out, card, pid = self.press(1)
        self.assertIsNotNone(card)
        self.assertNotIn('routine_view', json.loads(self.b.plan(pid)['plan']))
        self.approve(pid)
        with self.b.db() as db:
            for table in ('routine_traces', 'routine_steps', 'routine_runs', 'routine_offers'):
                self.assertEqual(db.execute('SELECT COUNT(*) n FROM ' + table).fetchone()['n'], 0, table)
        self.assertEqual(self.offered(), None)

    def test_on_but_the_site_is_not_on_the_list(self):
        self.change({'kind': 'settings', 'set': {'enabled': True}})
        self.learn(4)
        self.assertEqual(self.offered(), None, 'a site gets an offer only when the owner listed it')
        with self.b.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) n FROM routine_traces').fetchone()['n'], 0)

    def test_the_page_prefix_of_a_listed_site_is_respected(self):
        self.change({'kind': 'settings', 'set': {'enabled': True}})
        self.change({'kind': 'site_add', 'domain': 'quiz.example.com', 'paths': ['/account/']})
        self.learn(4)
        self.assertEqual(self.offered(), None)


class PasskeyRule(Base):
    def test_what_loosens_needs_a_passkey_and_what_tightens_does_not(self):
        for change in ({'kind': 'settings', 'set': {'enabled': True}}, {'kind': 'site_add', 'domain': 'quiz.example.com'}):
            self.assertTrue(self.b.call('routines_check', {'change': change}, True)['loosens'])
            with self.assertRaises(ValueError) as e:
                self.change(change, passkey=False)
            self.assertIn('passkey', str(e.exception))
        self.assertFalse(self.r.settings()['enabled'])
        self.on()
        for change in ({'kind': 'settings', 'set': {'presses_per_run': 41}}, {'kind': 'settings', 'set': {'default_level': 2}}, {'kind': 'settings', 'set': {'expiry_days': 60}},
                       {'kind': 'settings', 'set': {'runs_per_day': 6}}, {'kind': 'settings', 'set': {'offer_after': 2}}):
            with self.assertRaises(ValueError):
                self.change(change, passkey=False)
        self.change({'kind': 'settings', 'set': {'machines': ['mac']}}, passkey=False)          # narrower
        with self.assertRaises(ValueError):
            self.change({'kind': 'settings', 'set': {'machines': ['mac', 'home']}}, passkey=False)   # wider
        for change in ({'kind': 'settings', 'set': {'presses_per_run': 10}}, {'kind': 'settings', 'set': {'offer_after': 5}}, {'kind': 'site_remove', 'domain': 'quiz.example.com'},
                       {'kind': 'settings', 'set': {'enabled': False}}):
            self.assertFalse(self.b.call('routines_check', {'change': change}, True)['loosens'], change)
            self.change(change, passkey=False)
        st = self.r.settings()
        self.assertEqual((st['enabled'], st['presses_per_run'], st['offer_after'], st['sites']), (False, 10, 5, []))

    def test_only_the_owner_socket_reaches_it_and_values_are_bounded(self):
        with self.assertRaises(ValueError):
            self.b.call('routines_state', {})
        with self.assertRaises(ValueError):
            self.b.call('routines_change', {'change': {'kind': 'settings', 'set': {'enabled': True}}, 'passkey': True})
        for bad in ({'presses_per_run': 0}, {'presses_per_run': 201}, {'default_level': 3}, {'expiry_days': 91}, {'runs_per_day': True}, {'sites': []}, {'nonsense': 1},
                    {'attended_only': False}, {'machines': 'everything'}):
            with self.assertRaises(ValueError, msg=bad):
                self.change({'kind': 'settings', 'set': bad})

    def test_sites_that_can_never_have_a_routine(self):
        self.change({'kind': 'settings', 'set': {'enabled': True}})
        for domain in ('chase.com', 'online.wellsfargo.com', 'mychart.lakeview.example', 'irs.gov', 'www.medhub.com', 'mail.google.com', 'docusign.com', 'not a site'):
            with self.assertRaises(ValueError, msg=domain) as e:
                self.change({'kind': 'site_add', 'domain': domain})
            self.assertRegex(str(e.exception), 'cannot have routines|That')
        self.change({'kind': 'site_add', 'domain': 'https://www.quiz.example.com/app/'})
        self.assertEqual([s['domain'] for s in self.r.settings()['sites']], ['quiz.example.com'])

    def test_words_that_can_never_be_a_routine(self):
        for label in ('Finish quiz', 'Submit exam', 'Claim CME credit', 'Pay now', 'Place order', 'Send message', 'Delete', 'Sign in', 'I agree', 'Upload file', 'Attest',
                      'Submit application', 'End session', 'Log hours', 'Cancel subscription', 'E-file'):
            self.assertIsNotNone(R.never_word(label), label)
        for label in ('Submit Your Answer', 'Next Question', 'Check answer', 'Show explanation', 'Continue', 'Save draft', 'Mark as read', 'Previous', 'Got it'):
            self.assertIsNone(R.never_word(label), label)


class Learning(Base):
    def test_a_clean_run_is_offered_once_with_no_content_kept(self):
        self.on()
        self.learn(3)
        self.assertEqual(self.r.scan_offers(), [], 'not while the browser is still busy')
        oid = self.offered()
        self.assertIsNotNone(oid)
        msg = self.p.messages[-1]
        self.assertIn('ROUTINE OFFER', msg)
        self.assertIn('3 approvals of one kind: press "submit your answer" on quiz.example.com, on pages like /app/question-bank/quizzes/{n}/questions/{n}', msg)
        self.assertIn('https://box.example.org/assistant/dashboard/routines/offer/' + oid, msg)
        self.assertIn('/routine offer %s no' % oid, msg)
        self.assertEqual(self.offered(), None, 'one offer, not one every time the browser goes quiet')
        with self.b.db() as db:
            kept = json.dumps([dict(r) for t in ('routine_traces', 'routine_steps', 'routine_offers') for r in db.execute('SELECT * FROM ' + t)])
        for content in ('54-year-old', 'An answer about', 'Option B', '635085'):
            self.assertNotIn(content, kept, 'no question, answer or id is kept')
        self.assertIn('radio', kept, 'only the kinds of fields')

    def test_no_offer_after_a_decline_too_few_or_an_unconfirmed_press(self):
        self.on()
        self.learn(2)
        self.assertEqual(self.offered(), None, 'two approvals is under the threshold of three')
        s2 = self.browser()
        for n in (1, 2, 3):
            out, card, pid = self.press(n, s=s2)
            self.approve(pid)
        out, card, pid = self.press(4, s=s2)
        self.b.call('cancel', {'id': pid})
        self.assertEqual(self.offered(), None, 'one declined card: no offer')
        s3 = self.browser()
        for n in (1, 2, 3):
            out, card, pid = self.press(n, s=s3)
            self.approve(pid)
        self.r.signal(s3['id'], 'bot_check')
        self.assertEqual(self.offered(), None, 'a bot check on the way: not a clean run')

    def test_a_declined_offer_is_not_made_again_and_the_model_cannot_make_one(self):
        self.on()
        self.learn()
        oid = self.offered()
        self.change({'kind': 'offer_decline', 'offer': oid}, passkey=False)
        self.learn(3, start=4)
        self.assertEqual(self.offered(), None)
        with self.assertRaises(ValueError):
            self.b.call('routines_change', {'change': {'kind': 'grant', 'offer': oid}, 'passkey': True})     # the tools socket
        with self.assertRaises(ValueError):
            self.change({'kind': 'grant', 'offer': oid})                                               # already answered

    def test_grant_needs_a_passkey_and_records_a_version(self):
        self.on()
        self.learn()
        oid = self.offered()
        with self.assertRaises(ValueError):
            self.change({'kind': 'grant', 'offer': oid}, passkey=False)
        out = self.change({'kind': 'grant', 'offer': oid})
        r = self.r.get(out['name'])
        self.assertEqual((r['name'], r['level'], r['presses_per_run'], r['runs_per_day'], r['status'], r['version']), ('quiz-submit-your-answer', 1, 40, 5, 'active', 1))
        self.assertEqual(r['fields'], ['radio'])
        self.assertAlmostEqual(r['expires'], self.clock[0] + 30 * 86400, delta=5)
        self.assertEqual(r['hints'], [], 'one press a page: no route between presses was seen')
        state = self.b.call('routines_state', {}, True)
        self.assertEqual([x['name'] for x in state['routines']], ['quiz-submit-your-answer'])
        self.assertIn('grant', [a['what'] for a in state['audit']])


class LevelOne(Base):
    def test_one_card_starts_the_run_then_the_same_press_runs_without_a_card(self):
        r = self.routine(level=1)
        s = self.browser()
        out, card, pid = self.press(1, s=s)
        self.assertIsNotNone(card, 'the first press of a run is a card')
        self.assertIn('Routine "quiz-submit-your-answer": approving this card starts a run', card)
        self.assertIn('up to 40 more pages', card)
        self.assertFalse(out.get('ran_without_card'))
        acts = self.p.acts
        self.approve(pid)
        self.assertEqual(self.p.acts, acts + 1)
        self.assertIn('0 of 40 presses without a card', self.p.status[-1][0])
        for n in (2, 3, 4):
            out, card, pid = self.press(n, s=s, why='Q%d: chose B' % n)
            self.assertIsNone(card, 'question %d has no card' % n)
            self.assertTrue(out['ran_without_card'])
            self.assertEqual(out['status'], 'completed')
            self.assertEqual(out['routine'], 'quiz-submit-your-answer')
            self.assertIn('do not send a chat message for each step', out['note'])
        self.assertEqual(self.p.acts, acts + 4)
        text, edited = self.p.status[-1]
        self.assertIn('3 of 40 presses without a card', text)
        self.assertIn("Assistant's last note: Q4: chose B", text)
        self.assertEqual(edited, '700', 'the same message is edited, not a new one each press')
        self.assertEqual(len([m for m in self.p.messages if 'BROWSER ACTION REVIEW' in m and s['id'] in m or 'starts a run' in m]), 1)

    def test_the_receipt_lists_every_press_that_ran_without_a_card(self):
        self.routine(level=1)
        s = self.browser()
        out, card, pid = self.press(1, s=s)
        self.approve(pid)
        for n in (2, 3):
            self.press(n, s=s)
            self.later(30)
        self.assertEqual(self.r.tick()['ended'], 0)
        self.later(R.RUN_IDLE_S + 1)
        self.assertEqual(self.r.tick()['ended'], 1)
        receipt = self.p.messages[-1]
        self.assertIn('ROUTINE RECEIPT — "quiz-submit-your-answer" (v1)', receipt)
        self.assertIn('2 presses ran without a card', receipt)
        self.assertIn('ended: no press for 10 minutes', receipt)
        self.assertRegex(receipt, r'1\. .* · Question 2 - Custom Quiz - Example Bank · pressed "Submit Your Answer" · done · chosen: Option B\. An answer about topic 2')
        self.assertIn('https://box.example.org/assistant/dashboard/routines/run/', receipt)
        run = self.b.call('routines_run', {'id': self.b.call('routines_state', {}, True)['runs'][0]['id']}, True)
        self.assertEqual([a['result'] for a in run['actions']], ['completed', 'completed'])
        self.assertEqual([c['name'] for c in run['actions'][0]['checks']], list(R.CHECKS))
        self.assertTrue(all(c['ok'] for a in run['actions'] for c in a['checks']))
        self.assertTrue(run['actions'][0]['plan_hash'])
        log = [self.b.activity.get(e['id']) for e in self.b.activity.search({'days': 1, 'limit': 50})['entries']]
        mine = [e for e in log if 'Routine "quiz-submit-your-answer" (version 1) ran it without a card' in (e.get('details') or '')]
        self.assertEqual(len(mine), 2, 'each press that ran without a card is in the activity log, with the version and the checks')
        self.assertIn('Every check passed (page, control, fields, form, protections, clean page, limits, sure)', mine[0]['details'])

    def test_a_declined_start_card_pauses_the_routine(self):
        self.routine(level=1)
        s = self.browser()
        out, card, pid = self.press(1, s=s)
        self.b.call('cancel', {'id': pid})
        r = self.r.get('quiz-submit-your-answer')
        self.assertEqual(r['status'], 'paused')
        self.assertIn('you declined its card', r['paused_reason'])
        self.assertIn('is paused: you declined its card', self.p.messages[-1])
        out, card, pid = self.press(2, s=s)
        self.assertIn('did not run this: it is paused', card)
        with self.assertRaises(ValueError):
            self.change({'kind': 'resume', 'id': r['name']}, passkey=False)
        self.change({'kind': 'resume', 'id': r['name']})
        self.assertEqual(self.r.get(r['name'])['status'], 'active')
        self.assertEqual(self.r.get(r['name'])['version'], 3, 'paused and resumed: two more versions')


class LevelTwo(Base):
    def test_no_card_at_all_and_a_progress_line(self):
        self.routine(level=2)
        s = self.browser()
        out, card, pid = self.press(1, s=s)
        self.assertIsNone(card)
        self.assertTrue(out['ran_without_card'])
        self.assertIn('1 of 40 presses without a card', self.p.status[-1][0])
        self.assertIn('/routine quiz-submit-your-answer pause', self.p.status[-1][0])


class BackToCards(Base):
    def run_started(self, **grant):
        self.routine(level=2, **grant)
        self.s2 = self.browser()
        out, card, pid = self.press(1, s=self.s2)
        self.assertIsNone(card)
        return self.r.get('quiz-submit-your-answer')

    def carded(self, n, why, **kw):
        out, card, pid = self.press(n, s=self.s2, **kw)
        self.assertIsNotNone(card, 'expected a card: ' + why)
        self.assertIn(why, card)
        return pid

    def test_another_button_a_never_word_or_a_new_button_in_the_form(self):
        self.run_started()
        out, card, pid = self.press(2, s=self.s2, snap=question(2, submit='Finish quiz'))
        self.assertIsNotNone(card, 'a different button is never the routine\'s')
        self.assertNotIn('ran_without_card', out)
        extra = [ctl('f0', 'button', 'submit', 'Finish quiz', form_action=QUIZ % 3)]
        self.carded(3, 'the form has a button it did not have when the routine was learned', snap=question(3, extra=extra))

    def test_a_new_kind_of_field_and_two_misses_brake_the_run(self):
        self.run_started()
        box = [ctl('t0', 'textarea', '', 'Explain your answer', form_action=QUIZ % 2, value='because')]
        self.carded(2, 'a field of a kind the routine was not learned with (textarea)', snap=question(2, extra=box))
        out, card, pid = self.press(3, s=self.s2)
        self.assertIsNone(card, 'one miss does not stop the run')
        box = [ctl('t0', 'textarea', '', 'Explain your answer', form_action=QUIZ % 4)]
        self.carded(4, 'not learned with (textarea)', snap=question(4, extra=box))
        self.assertIn('is back to cards for this run: two steps in this run did not fit', self.p.status[-1][0])
        self.carded(5, 'is back to cards for this run')
        s3 = self.browser()
        out, card, pid = self.press(6, s=s3)
        self.assertIsNone(card, 'the brake is for that run only; another browser starts a new run')

    def test_a_password_or_card_field_on_the_page(self):
        self.run_started()
        # in the same form the broker refuses the press outright, routine or not: that form is the owner's
        with self.assertRaises(ValueError):
            self.press(2, s=self.s2, snap=question(2, extra=[ctl('p0', 'input', 'password', 'Password', form_action=QUIZ % 2)]))
        # elsewhere on the page (a sign-in box in the header): the press is allowed, with its card
        other = ORIGIN + '/session'
        self.carded(3, 'the page has a password, upload or account-number field', snap=question(3, extra=[ctl('p0', 'input', 'password', 'Password', form_action=other)]))
        self.carded(4, 'password, upload or account-number field', snap=question(4, extra=[ctl('c0', 'input', 'text', 'Card number', form_action=other)]))

    def test_a_page_error_brakes_at_once_and_unsure_keeps_the_run(self):
        self.run_started()
        self.carded(2, 'the assistant marked this step as unsure', not_seen='the blood smear image')
        self.carded(3, 'the assistant marked this step as unsure', unsure=True)
        out, card, pid = self.press(4, s=self.s2)
        self.assertIsNone(card, 'being unsure is not a miss')
        self.carded(5, 'the page shows an error', snap=question(5, errors=['Something went wrong']))
        self.carded(6, 'is back to cards for this run: the page shows an error')

    def test_a_press_the_site_did_not_confirm_brakes_the_run(self):
        self.run_started()
        self.p.snap = question(2)
        self.n += 1
        p = self.b.call('prepare', {'id': self.s2['id'], 'request_id': 'routine-step-%04d' % self.n, 'steps': [{'kind': 'click', 'ref': 's0'}]})
        self.p.stale = True
        out = self.b.call('review', {'id': p['id']})
        self.p.stale = False
        self.assertTrue(out['ran_without_card'])
        self.assertNotEqual(out['status'], 'completed')
        self.assertIn('The routine stopped for this run', out['note'])
        self.carded(3, 'the site did not confirm a press')

    def test_limits_presses_runs_a_day_expiry_machines(self):
        r = self.run_started(presses_per_run=2)
        out, card, pid = self.press(2, s=self.s2)
        self.assertIsNone(card)
        self.carded(3, 'reached its limit of 2 presses for one run')
        self.assertIn('ROUTINE RECEIPT', self.p.messages[-2] + self.p.messages[-1])
        self.change({'kind': 'routine', 'id': r['name'], 'set': {'runs_per_day': 1}}, passkey=False)
        self.s2 = self.browser()
        self.carded(4, 'has had its 1 runs for today')
        self.change({'kind': 'routine', 'id': r['name'], 'set': {'runs_per_day': 5}})
        self.change({'kind': 'routine', 'id': r['name'], 'set': {'machines': ['mac']}}, passkey=False)
        self.carded(5, 'not allowed on the cloud browser')
        self.change({'kind': 'routine', 'id': r['name'], 'set': {'machines': 'all'}})
        self.later(31 * 86400)
        self.carded(6, 'it has expired')
        with self.assertRaises(ValueError):
            self.change({'kind': 'resume', 'id': r['name']})
        with self.assertRaises(ValueError):
            self.change({'kind': 'routine', 'id': r['name'], 'set': {'expiry_days': 30}}, passkey=False)
        self.change({'kind': 'routine', 'id': r['name'], 'set': {'expiry_days': 30}})
        out, card, pid = self.press(7, s=self.s2)
        self.assertIsNone(card, 'renewed')

    def test_switching_off_or_removing_the_site_stops_it_at_the_next_press(self):
        r = self.run_started()
        self.change({'kind': 'settings', 'set': {'enabled': False}}, passkey=False)
        self.assertIn('ROUTINE RECEIPT', self.p.messages[-1])
        self.assertIn('ended: Routines was switched off', self.p.messages[-1])
        out, card, pid = self.press(2, s=self.s2)
        self.assertIsNotNone(card)
        self.assertNotIn('Routine', card, 'off means off: the card does not mention routines')
        self.change({'kind': 'settings', 'set': {'enabled': True}})
        out, card, pid = self.press(3, s=self.s2)
        self.assertIsNone(card)
        self.assertEqual(self.change({'kind': 'site_remove', 'domain': 'quiz.example.com'}, passkey=False)['paused'], 1)
        self.assertEqual(self.r.get(r['name'])['status'], 'paused')
        out, card, pid = self.press(4, s=self.s2)
        self.assertIn('it is paused (its website was taken off the list)', card)

    def test_a_browser_a_background_task_holds_and_a_browser_task_get_cards(self):
        self.run_started()
        with patch.object(self.b.work, 'locks', return_value=[{'session_id': self.s2['id'], 'holder': 'T-9'}]):
            self.carded(2, 'a background task holds this browser')
        self.assertEqual(self.r.decide({'id': 'x' * 16, 'task_id': 'a' * 16, 'session_id': self.s2['id']}, {}, self.s2), {'run': False}, 'inside a /webtask the final step keeps its card')

    def test_a_fault_in_the_match_means_a_card(self):
        self.run_started()
        with patch.object(self.r, 'checks', side_effect=RuntimeError('boom')):
            out, card, pid = self.press(2, s=self.s2)
        self.assertIsNotNone(card)
        self.assertNotIn('ran_without_card', out)

    def test_a_closed_browser_ends_the_run_with_its_receipt_and_delete_removes_the_routine(self):
        r = self.run_started()
        self.b.call('close', {'id': self.s2['id']})
        self.assertIn('ended: the browser was closed', self.p.messages[-1])
        self.change({'kind': 'delete', 'id': r['name']}, passkey=False)
        self.assertEqual(self.b.call('routines_state', {}, True)['routines'], [])
        self.s2 = self.browser()
        out, card, pid = self.press(2, s=self.s2)
        self.assertIsNotNone(card)


class OptionsAndHints(Base):
    def test_picking_an_option_can_be_a_routine_by_kind_never_by_its_words(self):
        """Without relaxed mode a click on a radio button is a card too. Its routine is "pick an option on these pages": the
        option's label is an answer, so it is neither stored nor read for never-words."""
        self.on()
        for n in (1, 2, 3):
            snap = question(n, picked=None)
            snap['controls'][1]['label'] = 'Option B. Transfer to the ICU and send for imaging %d' % n     # words that would stop a button
            out, card, pid = self.press(n, ref='ob', snap=snap)
            self.assertIsNotNone(card)
            self.approve(pid)
        oid = self.offered()
        self.assertIsNotNone(oid)
        self.assertIn('pick an option (radio button) on quiz.example.com', self.p.messages[-1])
        out = self.change({'kind': 'grant', 'offer': oid, 'level': 2})
        self.assertEqual(out['name'], 'quiz-radio')
        s = self.browser()
        out, card, pid = self.press(4, ref='oc', s=s, snap=question(4, picked=None))
        self.assertIsNone(card)
        self.later(R.RUN_IDLE_S + 1)
        self.r.tick()
        self.assertIn('1 choices of this kind: pick an option (radio button)', self.p.messages[-1])
        self.assertNotIn('Option', self.p.messages[-1], 'a routine for choices lists no choice')

    def test_the_route_between_two_presses_is_learned_by_kind_and_given_once(self):
        site_logins.RELAXED[0] = True
        self.b.call('relaxed_mode', {'on': True}, True)
        self.on()
        for n in (1, 2, 3):
            out, card, pid = self.press(n, ref='ob', snap=question(n, picked=None))       # relaxed: runs at once
            self.assertTrue(out.get('ran_without_card'), out)
            out, card, pid = self.press(n)
            self.approve(pid)
            out, card, pid = self.press(n, ref='n0')
            self.assertTrue(out.get('ran_without_card'), out)
        oid = self.offered()
        name = self.change({'kind': 'grant', 'offer': oid, 'level': 2})['name']
        self.assertEqual(self.r.get(name)['hints'], ['press "next question"', 'pick an option (a radio button)', 'press "submit your answer"'])
        s = self.browser()
        out, card, pid = self.press(1, s=s)
        self.assertIn('Learned route on these pages: press "next question" → pick an option (a radio button) → press "submit your answer".', out['note'])
        out, card, pid = self.press(2, s=s)
        self.assertNotIn('Learned route', out['note'])


class PlainChat(Base):
    """A chat that cannot edit a message (the test provider of the other suites): one start line, then the receipt."""
    provider = Provider

    def test_progress_without_edits_is_one_line(self):
        self.routine(level=2)
        s = self.browser()
        before = len(self.p.messages)
        for n in (1, 2, 3):
            out, card, pid = self.press(n, s=s)
            self.assertIsNone(card)
        lines = [m for m in self.p.messages[before:] if m.startswith('Routine "')]
        self.assertEqual(len(lines), 1)


if __name__ == '__main__':
    unittest.main()
