"""0.59.14 (Dec 27, 2:17 PM): "Click sign up to apply" on a job page in the PC's browser was refused as a $26,880 order over the
$500 cap: the page's estimated EARNINGS were read as the price of signing up, and the advice named a takeover link the PC's
browser does not have. The owner then had every price-based restriction taken out ("this breaks the agent and it isnt worth keeping")."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import broker
import task_policy as T
from broker import Broker
from task_policy import autonomous_decision, classify_target, is_purchase_click, research_decision
from test_broker import Provider, control

SITE = 'https://jobs.example.com'
JOB = SITE + '/app/job-detail/abc123?utm_source=email_match&ch=email_match'
PLAIN = SITE + '/x/abc123'
TEXT = '\n'.join(['Clinical Reasoning Evaluator', 'Remote, United States', 'Pay', 'up to $168/hr', 'Est. up to $26,880 for about 160 hours',
                  'About this job', 'You review clinical answers. Hours are billed at the rate above.', 'Requirements', 'Sign up to apply', 'Log in'])
SIGN_UP = ('Sign up to apply', 'Sign up', 'Create account', 'Create an account to apply', 'Register', 'Register to apply', 'Regístrate para postular', 'Crear cuenta')


def button(ref, label, kind='button'):
    return control(ref, kind, label) | {'tag': 'button', 'name': '', 'id': '', 'form_action': ''}


def link(ref, label, href=SITE + '/jobs/evaluator--abc123/?apply=1'):
    return control(ref, '', label) | {'tag': 'a', 'href': href, 'name': '', 'id': '', 'form_action': ''}


class Words(unittest.TestCase):
    def test_the_two_lists_together_are_the_strong_words(self):
        full, order, account = (x.rx.pattern for x in (T.FINAL_STRONG, T.ORDER_STRONG, T.ACCOUNT_OPEN))
        self.assertEqual(full, order[:-len(r')\b')] + '|' + account[len(r'\b('):])

    def test_signing_up_on_a_page_with_earnings_is_not_a_purchase(self):
        for url in (JOB, PLAIN):
            for label in SIGN_UP:
                for c in (button('e1', label), button('e1', label, 'submit'), link('e1', label)):
                    self.assertFalse(is_purchase_click(c, url, True, TEXT, [c]), (url, label, c['tag']))

    def test_nor_beside_the_price_of_something_else(self):
        for text in ('TV 65"\n$1,299.00\nAdd to cart\nCreate account', 'Balance\n$26,880.12\nRegister', 'Salary $120,000 per year\nHourly or full-time\ncandidates\nrole'):
            self.assertFalse(is_purchase_click(button('e1', 'Create account'), SITE + '/home', True, text), text)

    def test_signing_up_is_an_order_only_where_a_card_can_be_charged(self):
        b = button('e1', 'Sign up', 'submit')
        for text in ('Pro plan $9.99/month', 'Start your free trial, then $900 a year', 'Total $640.00', 'Registration fee: $640'):
            self.assertFalse(is_purchase_click(b, SITE + '/join', True, text), text)       # its card is the ordinary one, and no amount refuses it
        for text in ('Visa ending in 4242\n$640', 'Visa •••• 4242\n$640'): self.assertTrue(is_purchase_click(b, SITE + '/join', True, text), text)
        self.assertTrue(is_purchase_click(b, SITE + '/checkout', True, '$640'))
        self.assertTrue(is_purchase_click(button('e1', 'Sign up for $640'), SITE + '/join', True, '$640'))
        self.assertTrue(is_purchase_click(button('e1', 'Sign up and pay'), JOB, True, TEXT))
        for box in ('Card number', 'CVV', 'Name on card', 'Expiration date'):
            self.assertTrue(is_purchase_click(b, JOB, True, TEXT, [b, control('e2', 'text', box)]), box)

    def test_the_buying_words_are_as_they_were_also_on_a_job_page(self):
        for label in ('Buy now', 'Place order', 'Pay $26,880', 'Purchase', 'Subscribe', 'Enroll', 'Complete booking', 'Book now', 'Reserve', 'Order now', 'Comprar ahora', 'Realizar pedido'):
            for url in (JOB, PLAIN):
                self.assertTrue(is_purchase_click(button('e1', label), url, True, TEXT), label)

    def test_booking_an_interview_buys_nothing(self):
        self.assertFalse(is_purchase_click(button('e1', 'Book interview'), JOB, True, TEXT))
        self.assertTrue(is_purchase_click(button('e1', 'Book interview'), SITE + '/checkout', True, TEXT))


class Classes(unittest.TestCase):
    def cls(self, c, url=JOB, text=TEXT, **page):
        return classify_target(c, {'url': url, 'total': T.order_totals(text)[0], 'filled': 0, 'typed': 0, 'controls': [c], 'text': text, 'relaxed': True, 'lang': 'en', **page})['class']

    def test_a_link_opens_the_sign_up_page_and_the_button_stays_final(self):
        for label in SIGN_UP:
            self.assertEqual(self.cls(link('e1', label)), 'navigate', label)
            self.assertEqual(self.cls(button('e1', label)), 'final', label)
            self.assertEqual(self.cls(button('e1', label, 'submit')), 'final', label)

    def test_the_next_page_of_that_site(self):
        """Its price list for employers says "$30/hr talent, $36/hr total": no order of the owner's either."""
        url = SITE + '/jobs/evaluator--abc123/?apply=1'
        text = TEXT + '\nExample: $30/hr talent, $36/hr total\nplus $9.95 per new contract\nYou create a free account and add your résumé.'
        self.assertEqual(T.order_totals(text)[0], 36.0)
        c = link('e1', 'Create Account', SITE + '/signup/')
        self.assertEqual(self.cls(c, url=url, text=text), 'navigate')
        self.assertFalse(is_purchase_click(c, url, True, text, [c])); self.assertFalse(is_purchase_click(button('e2', 'Create Account'), url, True, text))
        self.assertEqual(self.cls(link('e1', 'Apply now', SITE + '/app/api/out/abc123'), url=url, text=text), 'final')     # an application: his card, as before
        self.assertFalse(is_purchase_click(link('e1', 'Apply now'), url, True, text))

    def test_a_link_that_may_do_more_stays_final(self):
        c = link('e1', 'Sign up')
        self.assertEqual(self.cls({**c, 'href': 'javascript:signUp()'}), 'final')
        self.assertEqual(self.cls({**c, 'href': ''}), 'final')
        self.assertEqual(self.cls({**c, 'form_action': SITE + '/join'}), 'final')
        self.assertEqual(self.cls({**c, 'form': 0}), 'final')
        typed = control('e2', 'email', 'Email') | {'tag': 'input', 'value': 'someone@example.com'}
        self.assertEqual(self.cls(c, controls=[c, typed]), 'final')
        self.assertEqual(self.cls(c, url=SITE + '/checkout'), 'final')
        self.assertEqual(self.cls(c, url=SITE + '/join', text='Visa ending in 4242'), 'final')
        self.assertEqual(self.cls(c, url=SITE + '/join', text='Pro plan $9.99/month'), 'navigate')
        for label in ('Sign up and pay', 'Subscribe', 'Buy now', 'Enroll', 'Register and book now'):
            self.assertEqual(self.cls(link('e1', label)), 'final', label)

    def test_a_read_only_task_still_refuses_it(self):
        spec = {'mode': 'research', 'facts': [], 'fields': [], 'options': []}
        for label in SIGN_UP[:6]:
            plan = {'url': JOB, 'steps': [{'kind': 'click', 'control': link('e1', label), 'target_class': {'class': 'navigate', 'reasons': []}}]}
            self.assertFalse(research_decision(spec, plan)[0], label)


class ThePage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)
        self.s = self.b.call('open', {'request_id': 'job-open-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (SITE, JOB, self.s['id']))
        for m in (mock.patch.object(broker.socket, 'getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]),): m.start(); self.addCleanup(m.stop)
        self.page(TEXT, [button('e1', 'Sign up to apply'), link('e2', 'Sign up to apply'), button('e3', 'Buy now')])

    def page(self, text, controls, url=JOB): self.p.snap.update({'url': url, 'title': 'Job', 'text': text, 'controls': controls})

    def prepare(self, rid, ref): return self.b.call('prepare', {'id': self.s['id'], 'request_id': rid, 'steps': [{'kind': 'click', 'ref': ref}]})

    def test_the_button_gets_the_ordinary_card(self):
        a = self.prepare('job-click-1', 'e1')          # before: ValueError, "This order shows $26880.00, over the owner's $500.00 per-purchase cap"
        plan = json.loads(self.b.plan(a['id'])['plan'])
        self.assertNotIn('purchase', plan); self.assertEqual(plan['steps'][0]['target_class']['class'], 'final')
        r = self.b.call('review', {'id': a['id']})
        self.assertEqual(r['status'], 'reviewed'); self.assertNotIn('ran_without_card', r)
        self.assertIn('BROWSER ACTION REVIEW', self.p.messages[-1]); self.assertNotIn('PURCHASE', self.p.messages[-1])

    def test_the_link_opens_at_once_in_the_open_browser_mode(self):
        self.b.call('relaxed_mode', {'on': True}, True)
        a = self.prepare('job-click-2', 'e2'); n = len(self.p.messages)
        r = self.b.call('review', {'id': a['id']})
        self.assertTrue(r.get('ran_without_card'), r); self.assertFalse([m for m in self.p.messages[n:] if 'REVIEW' in m])

    def test_a_real_order_of_any_amount_is_his_card_with_the_total(self):
        self.page('Your order\nTotal $26,880.00\nVisa ending in 4242', [button('e3', 'Place order')], url=SITE + '/shop/order')
        a = self.prepare('job-click-3', 'e3'); r = self.b.call('review', {'id': a['id']})      # until 0.59.13: refused over $500
        self.assertNotIn('ran_without_card', r); card = self.p.messages[-1]
        for want in ('PURCHASE APPROVAL', 'Total on page: $26880.00', 'ending 4242', '/webapprove'): self.assertIn(want, card)
        self.assertNotIn('cap', card.lower().replace('capt', '')); self.assertEqual(self.b.call('purchase_cap', {})['purchase_cap_usd'], None)

    def test_an_amount_that_is_no_total_is_not_called_one(self):
        self.page('Chair\n$26,880', [button('e3', 'Buy now')], url=SITE + '/chair')
        self.b.call('review', {'id': self.prepare('job-click-4', 'e3')['id']}); self.assertIn('Total on page: not found', self.p.messages[-1]); self.assertNotIn('26880', self.p.messages[-1])

    def test_a_browser_at_home_is_never_sent_to_a_takeover_link(self):
        real = self.b.session
        with mock.patch.object(self.b, 'session', lambda i: {**real(i), 'provider_id': 'home:pc:' + str(i)}):
            self.assertTrue(self.b.home_browser(self.s['id']))
            rows = self.b.review_buttons({'id': 'p1', 'hash': 'h' * 64, 'session_id': self.s['id'], 'task_id': None})
            self.assertNotIn('webtakeover', json.dumps(rows)); self.assertTrue(all(rows))
        self.assertIn('/webtakeover', json.dumps(self.b.review_buttons({'id': 'p1', 'hash': 'h' * 64, 'session_id': self.s['id'], 'task_id': None})))
        for provider in ('home:pc:a', 'home:mac:a'):
            self.assertNotIn('/webtakeover', broker.own_hands({'id': 'a', 'provider_id': provider}))



class NoAmountStopsAStep(unittest.TestCase):
    """What an amount on the page did until 0.59.13 besides the cap: it paused tasks (over_limit) and turned ordinary buttons into cards."""
    PRICED = {'total': 640.0, 'filled': 0, 'typed': 0}

    def test_an_ordinary_button_on_a_page_with_a_total_is_an_ordinary_button(self):
        for label in ('Save', 'Update', 'Next', 'Show details', 'Add note'):
            c = button('e1', label); self.assertEqual(classify_target(c, {'url': SITE + '/list', **self.PRICED})['class'], classify_target(c, {'url': SITE + '/list', 'total': None, 'filled': 0, 'typed': 0})['class'], label)

    def test_what_places_an_order_is_still_his_card(self):
        for label in ('Place order', 'Buy now', 'Pay $640', 'Order now', 'Reserve', 'Book now', 'Realizar pedido'):
            self.assertEqual(classify_target(button('e1', label), {'url': SITE + '/list', **self.PRICED})['class'], 'final', label)

    def test_a_task_has_no_spending_limit(self):
        spec = {'mode': 'autonomous', 'facts': [], 'fields': [], 'options': ['Large'], 'spend_limit_usd': 40, 'never': []}      # a task approved before the update
        for label in ('Large', 'Continue', 'Checkout'):
            plan = {'url': SITE + '/menu', 'detected_total': 640.0, 'steps': [{'kind': 'click', 'control': button('e1', label), 'target_class': {'class': 'navigate', 'reasons': []}}]}
            self.assertEqual(autonomous_decision(spec, plan), (True, 'routine'), label)
        plan['steps'][0]['control'] = button('e1', 'Place order'); plan['steps'][0]['target_class'] = {'class': 'final', 'reasons': []}
        self.assertEqual(autonomous_decision(spec, plan), (False, 'final'))


if __name__ == '__main__':
    unittest.main()
