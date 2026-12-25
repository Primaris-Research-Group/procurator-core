"""0.59.7 (Dec 25, 2026; a store's purchase history on the PC). "View order details" was refused three times: in two read-only
tasks and once in chat, each time with "Complete credential, identity-number, or payment forms yourself using browser takeover",
with no card, and the assistant reported "no approval card" and sent the owner to the computer.

The page is built by script, with no <form>. The rule for a protected field outside any form held every plain button on it.

What these tests pin down:
  1. only something that can hold typed text is a protected field: a tile, a row or a heading whose WORDS name a card is not;
  2. a real card or sign-in box built by script holds its own buttons, and no longer the buttons that are plainly elsewhere;
  3. everything that stays refused: the box's own button, a small sign-in box, a long form, a checkout page, a frame, a button
     with no words, a page whose language the rules do not read;
  4. the refusal names the field, says no card can allow it, and does not offer a takeover on a home computer.

The pages are read by the real driver in a real Chrome (web-plugin/runner.protected0597.test.cjs) and judged here from that read.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import broker
import task_policy as TP
from broker import Broker
from test_broker import Provider
from test_bench_pilot import REQ

READS = json.loads((Path(__file__).parent / 'fixtures' / 'protected0597-reads.json').read_text())
SITE = 'https://www.shop.example'
URL = SITE + '/purchasehistory/purchases'
PAGE = {'url': URL, 'lang': 'en'}
CONTEXT = {'agentId': 'main', 'sessionKey': 'agent:main:telegram:direct:100000001', 'sessionId': 'test-session', 'accountId': 'default'}


def controls(name):
    return READS[name]['controls']


def named(name, label, n=0):
    return [c for c in controls(name) if c['label'] == label][n]


def held(name, label, n=0, page=PAGE):
    return TP.sends_protected(named(name, label, n), controls(name), page)


def c(tag='button', label='', **extra):
    return {'ref': 'e9', 'tag': tag, 'type': '', 'role': '', 'name': '', 'id': '', 'label': label, 'href': '', 'form_action': '', 'disabled': False,
            'checked': False, 'value': '', 'options': []} | extra


class OnlyAFieldIsAProtectedField(unittest.TestCase):
    """1. Words alone do not make a card box."""
    MARK = {'value': '[manual entry only]'}

    def test_the_tile_the_driver_marked_is_not_a_field(self):
        tile = named('promo_tabindex', 'Earn rewards on this purchase with the Shop Credit Card. Learn more')
        self.assertEqual((tile['tag'], tile['value']), ('div', '[manual entry only]'))   # as the driver lists it
        self.assertFalse(TP.protected_field(tile))

    def test_plain_content_holds_nothing_typed_whatever_it_says(self):
        for tag in ('div', 'span', 'li', 'tr', 'td', 'section', 'article', 'p', 'h2', 'img', 'svg', 'label', 'summary'):
            self.assertFalse(TP.protected_field(c(tag, 'Pay with your credit card', **self.MARK)), tag)
        # what driver 0.49 adds to the list: an element the page handles with a script, and a piece of text given a ref
        self.assertFalse(TP.protected_field(c('x-tile', 'Credit card offers', scripted=True, **self.MARK)))
        self.assertFalse(TP.protected_field(c('x-tile', 'Your token balance', text_target=True, **self.MARK)))

    def test_everything_that_can_take_typing_is_still_a_field(self):
        for field in (c('input', 'Card number', type='text'), c('input', 'Security code', type='tel'), c('input', 'One-time code', type='number'),
                      c('textarea', 'Secret note'), c('select', 'Card type', type='select-one'), c('div', 'Card number', editable=True),
                      c('div', 'Card number', role='textbox'), c('span', 'Passcode', role='combobox'), c('div', 'Card number', custom_field=True)):
            self.assertTrue(TP.protected_field(field | self.MARK), field['tag'] + ' ' + field['label'])
        self.assertTrue(TP.protected_field(c('input', '', type='password')))

    def test_a_shape_the_list_does_not_know_is_still_the_owners(self):
        for tag in ('card-number-field', 'iframe', 'canvas', 'object', 'embed'):
            self.assertTrue(TP.protected_field(c(tag, 'Card number', **self.MARK)), tag)

    def test_the_purchase_history_with_a_tile_holds_no_button(self):
        self.assertEqual([x for x in controls('promo_tabindex') if TP.protected_field(x)], [])
        for label in ('View order details', '+2', 'submit search'):
            for page in (PAGE, None):   # with and without the page: no protected field, nothing to hold
                self.assertFalse(TP.sends_protected(named('promo_tabindex', label), controls('promo_tabindex'), page), label)

    def test_a_click_on_the_tile_itself_is_still_judged_by_its_mark(self):
        tile = named('promo_tabindex', 'Earn rewards on this purchase with the Shop Credit Card. Learn more')
        self.assertEqual(TP.classify_target(tile, {'url': URL})['class'], 'protected')


class ElsewhereOnThePage(unittest.TestCase):
    """2. A real card box built by script, and the buttons of the list beside it."""

    def test_the_order_rows_are_outside_the_card_box(self):
        self.assertEqual([x['label'] for x in controls('lookup_box') if TP.protected_field(x)], ['Credit card number'])
        for n in range(5):
            self.assertFalse(held('lookup_box', 'View order details', n), 'row %d' % n)
        self.assertFalse(held('lookup_box', 'submit search'), 'the header search button says what it is')
        self.assertFalse(held('lookup_box_one_order', 'View order details'), 'one order: the box still has its own button')

    def test_the_box_keeps_its_own_button_and_a_button_with_no_words(self):
        self.assertTrue(held('lookup_box', 'Find purchase'))
        self.assertTrue(held('lookup_box_one_order', 'Find purchase'))
        self.assertTrue(held('lookup_box', '+2'), 'no words to read: it could be anything')

    def test_without_the_page_the_old_answer_stands(self):
        # callers that do not give the page (Enter in a field, the vault's own step check) keep 0.59.3's answer
        self.assertTrue(TP.sends_protected(named('lookup_box', 'View order details'), controls('lookup_box')))
        self.assertEqual(TP.held_by(named('lookup_box', 'View order details'), controls('lookup_box'))['label'], 'Credit card number')

    def test_a_sign_in_box_in_the_header_does_not_hold_the_page(self):
        for n in range(5):
            self.assertFalse(held('header_signin', 'View order details', n))
        self.assertTrue(held('header_signin', 'Sign in'))

    def test_spanish_words_are_read(self):
        es = {'url': URL, 'lang': 'es'}
        page = [dict(x) for x in controls('lookup_box')]
        row = next(x for x in page if x['label'] == 'View order details')
        for label, want in (('Ver detalles del pedido', False), ('Continuar', True), ('Siguiente', True), ('Enviar', True), ('Aceptar', True),
                            ('Iniciar sesión', True), ('Pagar ahora', True), ('Guardar', True)):
            row['label'] = label
            self.assertEqual(TP.sends_protected(row, page, es), want, label)


class WhatStaysRefused(unittest.TestCase):
    """3. Any doubt keeps the refusal."""

    def test_a_sign_in_box_holds_every_plain_button_in_it(self):
        for label in ('Continue', 'Create an account', 'Members area'):
            self.assertTrue(held('signin_box', label), label)
        self.assertFalse(held('signin_box', 'Forgot your password?'), 'a plain link, as before')

    def test_a_box_drawn_in_two_parts_is_still_one_box(self):
        # the fields with their marks in one part, the actions in the other: "Members area" is outside the fields' part, and the
        # fields' part has a worded button of its own, but a password box and its buttons sit together in a small box
        for label in ('Continue', 'Members area'):
            self.assertTrue(held('signin_split', label), label)

    def test_a_long_form_is_one_form(self):
        for label in ('Next', 'Save for later', 'Print this page'):
            self.assertTrue(held('long_form', label), label)

    def test_a_column_of_a_form_is_not_a_box(self):
        # a form drawn in two parts: the fields (an identity number among them, and a worded button) on one side, the actions on
        # the other. The side with the field holds more typed fields than any sign-in, card or look-up box does.
        root = 'html:nth-of-type(1) > body:nth-of-type(1) > main:nth-of-type(1) > '
        left = [c('input', 'Field %d' % n, type='text', selector=root + 'div:nth-of-type(1) > input:nth-of-type(%d)' % (n + 1)) for n in range(8)]
        ssn = c('input', 'Social Security number', type='text', value='[manual entry only]', selector=root + 'div:nth-of-type(1) > input:nth-of-type(9)')
        more = c('button', 'Add another address', selector=root + 'div:nth-of-type(1) > button:nth-of-type(1)')
        act = c('button', 'Review application', selector=root + 'div:nth-of-type(2) > button:nth-of-type(1)')
        self.assertTrue(TP.sends_protected(act, left + [ssn, more, act], PAGE))
        self.assertFalse(TP.sends_protected(act, left[:3] + [ssn, more, act], PAGE), 'a small box with its own button: the other side is elsewhere')

    def test_a_checkout_page_frees_nothing(self):
        page = {'url': SITE + '/checkout/payment', 'lang': 'en'}
        for label in ('Review order', 'Use this card', 'View order details'):
            self.assertTrue(held('checkout', label, page=page), label)
        # the same read on an ordinary address: the rows are elsewhere, the box's own button is not
        self.assertFalse(held('checkout', 'View order details'))
        self.assertTrue(held('checkout', 'Use this card'))

    def test_words_of_a_send_button_are_never_elsewhere(self):
        page = [dict(x) for x in controls('lookup_box')]
        row = next(x for x in page if x['label'] == 'View order details')
        for label in ('Continue', 'Next', 'Submit', 'Go', 'OK', 'Done', 'Confirm', 'Verify', 'Apply', 'Save', 'Save changes', 'Update', 'Enter', 'Unlock', 'Redeem',
                      'Sign in', 'Log in', 'Pay now', 'Place order', 'Add card', 'Send code', 'Check gift card balance', 'Accept', 'I agree', 'Authorize', 'Buy it again',
                      '', '→', '5', '+2', '...'):
            row['label'] = label
            self.assertTrue(TP.sends_protected(row, page, PAGE), repr(label))
        for label in ('View order details', 'See order details', 'Track package', 'Write a review', 'Add to cart', 'Download invoice', 'Next page',
                      'Continue shopping', 'Print receipt', 'Compare', 'Show items'):
            row['label'] = label
            self.assertFalse(TP.sends_protected(row, page, PAGE), label)

    def test_a_number_pad_beside_a_code_box_stays_held(self):
        box = 'html:nth-of-type(1) > body:nth-of-type(1) > main:nth-of-type(1) > div:nth-of-type(1)'
        code = c('input', 'Security code', type='tel', value='[manual entry only]', selector=box + ' > input:nth-of-type(1)')
        keys = [c('button', str(n), selector='html:nth-of-type(1) > body:nth-of-type(1) > main:nth-of-type(1) > div:nth-of-type(2) > button:nth-of-type(%d)' % (n + 1)) for n in range(10)]
        own = c('button', 'Verify', selector=box + ' > button:nth-of-type(1)')
        for k in keys:
            self.assertTrue(TP.sends_protected(k, [code, own] + keys, PAGE), k['label'])

    def test_no_place_no_language_or_another_document_keeps_the_refusal(self):
        page = [dict(x) for x in controls('lookup_box')]
        row = next(x for x in page if x['label'] == 'View order details')
        field = next(x for x in page if x['label'] == 'Credit card number')
        self.assertFalse(TP.sends_protected(row, page, PAGE))
        for lang in ('other', '', None):
            self.assertTrue(TP.sends_protected(row, page, {'url': URL, 'lang': lang}), repr(lang))
        self.assertTrue(TP.sends_protected(row, page, {'lang': 'en'}), 'no address')
        self.assertTrue(TP.sends_protected(row | {'selector': ''}, page, PAGE), 'the driver gave no place for the button')
        saved = field.pop('selector')
        self.assertTrue(TP.sends_protected(row, page, PAGE), 'no place for the field')
        field['selector'] = saved
        field['frame'] = {'index': 1, 'origin': 'https://pay.example'}   # a card field inside a payment frame
        self.assertTrue(TP.sends_protected(row, page, PAGE), 'the field is in another document')

    def test_a_field_with_no_box_of_its_own_holds_the_page(self):
        # the card box alone in its part of the page, with no button of its own: any button may be the one that sends it
        page = [dict(x) for x in controls('lookup_box_one_order') if x['label'] != 'Find purchase']
        row = next(x for x in page if x['label'] == 'View order details')
        self.assertTrue(TP.sends_protected(row, page, PAGE))

    def test_a_show_password_mark_is_not_a_box_s_own_button(self):
        self.assertTrue(TP.BOX_MARK.search('Show password') or TP.SENSITIVE.search('Show password'))
        for label in ('Clear', 'Help', 'What\'s this?', 'Hide'):
            self.assertTrue(TP.BOX_MARK.search(label), label)

    def test_enter_in_a_field_beside_a_protected_field_is_as_before(self):
        # classify_key gives no page: the 0.59.3 answer
        page = controls('lookup_box')
        date = named('lookup_box', 'Purchase date')
        self.assertEqual(TP.classify_key({'key': 'Enter', 'control': date}, page)['class'], 'protected')


class ThroughTheBroker(unittest.TestCase):
    """The Dec 25 run, replayed: the click is prepared in chat and runs in a read-only task, in both browser modes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); dns.start(); self.addCleanup(dns.stop)
        self.s = self.b.call('open', {'request_id': 'history-0597', 'url': 'practice'})
        with self.b.db() as db:
            db.execute("UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?", (SITE, URL, self.s['id']))
        self.n = 0

    def tearDown(self): self.tmp.cleanup()

    def page(self, name):
        self.p.snap = {'url': URL, 'title': 'Purchase History', 'text': READS[name]['text'], 'frame_count': 0, 'page_errors': [], 'form_errors': [],
                       'controls': [dict(x) | {'disabled': bool(x.get('disabled')), 'checked': bool(x.get('checked')), 'options': x.get('options') or []} for x in controls(name)]}

    def prepare(self, label, n=0):
        self.n += 1
        return self.b.call('prepare', {'id': self.s['id'], 'request_id': 'history-0597-%d' % self.n, 'steps': [{'kind': 'click', 'ref': named_ref(self.p.snap, label, n)}]})

    def both_modes(self):
        for on in (False, True):   # the site-bound browser, then the open browser (the shipped default, and the owner's setting)
            broker.RELAXED_DEFAULT[0] = on; self.addCleanup(broker.RELAXED_DEFAULT.__setitem__, 0, False)
            yield on

    def test_view_order_details_is_prepared_beside_a_tile_that_names_a_card(self):
        self.page('promo_tabindex')
        for on in self.both_modes():
            p = self.prepare('View order details', 1)
            self.assertEqual(p['status'], 'prepared', 'open browser' if on else 'site-bound browser')
            self.assertEqual(p['plan']['steps'][0]['target_class']['class'], 'navigate')

    def test_view_order_details_is_prepared_beside_a_real_card_box_elsewhere(self):
        self.page('lookup_box')
        for on in self.both_modes():
            self.assertEqual(self.prepare('View order details', 1)['status'], 'prepared', 'open browser' if on else 'site-bound browser')

    def test_the_box_s_own_button_is_refused_and_the_refusal_says_why(self):
        self.page('lookup_box')
        for on in self.both_modes():
            with self.assertRaises(ValueError) as e: self.prepare('Find purchase')
            text = str(e.exception)
            for part in ('protected_field: "Find purchase" was not pressed', '"Credit card number", input', 'outside any form', 'no card can allow it',
                         'do not send it to review', 'the field "Credit card number" stopped this press', '/webtakeover ' + self.s['id']):
                self.assertIn(part, text)
            self.assertEqual(broker.refusal_rule(text), 'protected_field')
        self.assertEqual(self.p.acts, 0)

    def test_on_a_home_computer_the_refusal_offers_no_takeover(self):
        text = broker.protected_refusal(named('lookup_box', 'Find purchase'), named('lookup_box', 'Credit card number'), {'id': 'a' * 16, 'provider_id': 'home:pc:x1'})
        self.assertIn('the owner presses it at that computer', text); self.assertNotIn('/webtakeover', text)
        self.assertLess(text.index('Credit card number'), 240, 'the field is named inside what the task trace keeps of a refusal')

    def test_the_sign_in_box_is_refused_as_before(self):
        self.page('signin_box')
        for label in ('Continue', 'Members area'):
            with self.assertRaisesRegex(ValueError, r'password box \("Password", input\) outside any form'): self.prepare(label)

    def test_a_read_only_task_opens_the_order(self):
        self.page('promo_tabindex')
        t = self.b.call('task_prepare', {'request_id': 'history-task-0597', 'session_id': self.s['id'], 'title': 'Order details',
                                         'goal': 'Open the order of March 2, 2024 and read its items and prices.', 'mode': 'research', 'facts': []})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        REQ(self.b, t['id'], CONTEXT)
        out = self.b.call('task_step', {'id': t['id'], 'runtime_context': CONTEXT, 'request_id': 'history-step-0597',
                                        'steps': [{'kind': 'click', 'ref': named_ref(self.p.snap, 'View order details', 1)}]})
        self.assertEqual(out['status'], 'completed'); self.assertEqual(self.p.acts, 1)
        self.assertFalse([m for m in self.p.messages if 'BROWSER ACTION REVIEW' in m], 'no card: a read-only task runs it')


def named_ref(snap, label, n=0):
    return [x for x in snap['controls'] if x['label'] == label][n]['ref']


if __name__ == '__main__':
    unittest.main()
