"""0.59.20 (Dec 27 2026): a step that was not confirmed holds up nothing else. Taking the milk out of a grocery cart timed out, and
after that no page opened on any website until the owner typed a /webresolve line. What stays: the assistant looks at that page before
its next step there, a final button is not pressed twice, and a card says when an earlier order on that website was never confirmed."""
import json
import unittest
from unittest.mock import patch

import journal
from task_policy import autonomous_decision, cart_removal
from test_autonomous import button
from test_free_booking import final_plan, spec
from test_lanes import Base

CART = 'https://www.grocer.example/store/cart'
CART_TEXT = 'Your cart\nFriendly Whole Milk\n$3.19\nSubtotal $39.09'


def b_(ref, label, kind="button", **extra):
    return {**button(ref, label, kind), **extra}


class CartItems(unittest.TestCase):
    def is_(self, label, url=CART, text='', **c): return cart_removal({'label': label, **c}, url, text)

    def test_an_item_in_a_cart(self):
        self.assertTrue(self.is_('Remove Friendly Whole Milk'))
        self.assertTrue(self.is_('Remove', group='Shopping cart'))
        self.assertTrue(self.is_('Remove item from cart', 'https://www.grocer.example/store'))
        self.assertTrue(self.is_('Eliminar leche', 'https://www.tienda.example/carrito'))
        self.assertTrue(self.is_('Remove Bananas', 'https://www.grocer.example/store', CART_TEXT))      # the cart opens over the shop's page

    def test_everything_else_that_removes_is_kept_to_one_press(self):
        for label, url in (('Remove address', CART), ('Remove card ending 4417', CART), ('Remove all', CART), ('Cancel order', CART), ('Place order', CART),
                           ('Remove', 'https://www.grocer.example/account/addresses'), ('Remove', 'https://www.grocer.example/orders/123'), ('Delete post', 'https://www.social.example/feed')):
            self.assertFalse(self.is_(label, url), label)
        self.assertFalse(self.is_('Remove', 'https://www.grocer.example/wallet', CART_TEXT))


class OneUnconfirmedStep(Base):
    def setUp(self):
        super().setUp()
        self.real = self.provider.run
        self.b.call('relaxed_mode', {'on': True}, True)
        self.sid = self.open('grocer', CART)
        self.page(CART, CART_TEXT, b_('e1', 'Remove Friendly Whole Milk'), b_('e2', 'Remove Bananas'), b_('e3', 'Place order', 'submit'))

    def open(self, rid, url):
        return self.b.call('open', {'request_id': 'open-' + rid + '-0001', 'url': url, 'browser': 'cloud'})['id']

    def page(self, url, text, *controls, sid=None):
        self.provider.snap = {**self.provider.snap, 'url': url, 'text': text, 'controls': list(controls), 'page_errors': [], 'form_errors': []}
        if sid is not False: self.b.call('snapshot', {'id': sid or self.sid})

    def prepare(self, rid, ref, sid=None, **extra):
        return self.b.call('prepare', {'id': sid or self.sid, 'request_id': 'step-' + rid + '-0001', 'steps': [{'kind': 'click', 'ref': ref}], **extra})

    def press(self, rid, ref, lost=False, sid=None):
        p = self.prepare(rid, ref, sid); self.b.call('review', {'id': p['id']})
        def run(s, op, **kw):
            if op == 'act' and lost: self.provider.acts += 1; raise RuntimeError('timed out')
            return self.real(s, op, **kw)
        self.provider.run = run
        try: return self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)
        finally: self.provider.run = self.real

    def test_the_milk_does_not_lock_apples_page(self):
        sent = len(self.provider.messages)
        r = self.press('milk', 'e1', lost=True)
        self.assertEqual(r['status'], 'verification_pending')
        self.assertFalse([m for m in self.provider.messages[sent:] if 'UNCONFIRMED' in m or '/webresolve' in m])       # nothing for the owner to do
        other = self.open('apple', 'https://developer.example.com/account')
        self.page('https://developer.example.com/account', 'Account', b_('e1', 'Membership details'), sid=other)
        self.assertEqual(self.b.call('review', {'id': self.prepare('apple', 'e1', other)['id']})['status'], 'completed')

    def test_the_assistant_looks_before_it_goes_on_in_that_browser_and_may_take_the_item_out_again(self):
        self.press('milk', 'e1', lost=True)
        with self.assertRaisesRegex(ValueError, r'Look at the page first \(web_browser_snapshot, id %s\).*nothing from the owner' % self.sid): self.prepare('again', 'e1')
        self.b.call('snapshot', {'id': self.sid})
        acts = self.provider.acts
        self.assertEqual(self.press('again2', 'e1')['status'], 'completed'); self.assertEqual(self.provider.acts, acts + 1)
        self.assertEqual(self.press('bananas', 'e2')['status'], 'completed')

    def test_opening_another_page_in_the_same_browser_needs_no_look(self):
        self.press('milk', 'e1', lost=True)
        p = self.b.call('prepare', {'id': self.sid, 'request_id': 'step-away-0001', 'steps': [{'kind': 'navigate', 'url': 'https://www.grocer.example/store'}]})
        self.assertEqual(p['status'], 'prepared')

    def test_an_order_is_not_placed_twice(self):
        sent = len(self.provider.messages)
        self.assertEqual(self.press('order', 'e3', lost=True)['status'], 'uncertain')
        told = next(m for m in self.provider.messages[sent:] if m.startswith('BROWSER ACTION UNCONFIRMED'))
        self.assertIn('I will not press it a second time', told); self.assertIn('You do not need to do anything', told); self.assertNotIn('/webresolve', told)
        self.b.call('snapshot', {'id': self.sid}); acts = self.provider.acts
        with self.assertRaisesRegex(ValueError, 'SECOND PRESS NOT OFFERED'): self.prepare('order2', 'e3')
        self.assertEqual(self.provider.acts, acts)

    def test_a_new_order_card_on_that_website_says_the_first_one_was_never_confirmed(self):
        self.press('order', 'e3', lost=True)
        self.b.call('close', {'id': self.sid}); again = self.open('grocer2', CART)
        self.page(CART, CART_TEXT, b_('e3', 'Place order', 'submit'), sid=again)
        p = self.prepare('order3', 'e3', again); plan = json.loads(self.b.plan(p['id'])['plan'])
        self.assertEqual(plan['unconfirmed_before']['label'], 'Place order')
        card = self.b.preview(plan)
        self.assertRegex(card, r'^CHECK FIRST — "Place order" was pressed on this website at .* and was never confirmed\.\nIf this is the same thing again and that one did go through, it is done twice\.')
        shop = self.open('shop', 'https://www.shop.example/cart')
        self.page('https://www.shop.example/cart', CART_TEXT, b_('e3', 'Place order', 'submit'), sid=shop)
        self.assertNotIn('unconfirmed_before', json.loads(self.b.plan(self.prepare('order4', 'e3', shop)['id'])['plan']))      # another website

    def test_a_confirmed_order_leaves_no_warning(self):
        self.assertEqual(self.press('order', 'e3')['status'], 'completed')
        self.assertIsNone(self.b.unconfirmed_before(CART))

    def test_a_browser_is_kept_two_minutes_for_the_reading_and_not_for_good(self):
        self.press('order', 'e3', lost=True)
        self.assertEqual(self.b.pressing(), {self.sid}); self.assertTrue(self.b.browser_task_running(self.sid))
        with patch.object(self.b, 'PRESSING_S', -1): self.assertEqual(self.b.pressing(), set())
        self.b.call('snapshot', {'id': self.sid}); self.assertEqual(self.b.pressing(), set())

    def test_nothing_in_the_server_waits_for_the_owner_to_unlock_the_browser(self):
        self.assertFalse(hasattr(self.b, 'hold'))


class Preapproved(unittest.TestCase):
    def test_a_booking_under_a_task_comes_to_the_owner_when_an_earlier_one_was_never_confirmed(self):
        self.assertEqual(autonomous_decision(spec(), final_plan()), (True, 'final_preapproved'))
        self.assertEqual(autonomous_decision(spec(), final_plan(unconfirmed_before={'label': 'Confirm appointment', 'at': 1.0})), (False, 'final'))


class ICloud(unittest.TestCase):
    def test_a_second_note_is_not_a_second_press(self):
        step = {'kind': 'click', 'again': True, 'target_class': {'class': 'commit'}, 'control': button('e1', 'New Note')}
        self.assertEqual(journal.step_kind(step, {}), 'click')
        self.assertEqual(journal.step_kind({**step, 'again': False}, {}), 'submit')


if __name__ == '__main__':
    unittest.main()
