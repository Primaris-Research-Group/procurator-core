"""0.58.5 A8: a button's words alone never make it a search. A lone click on the "Search" button of an order form with a quantity filled
in ran in a read-only task, classed navigate by its label, and would have run in an autonomous task with no review. A button that sends
its form is navigation only when the form is a search or filter form (task_policy.search_form): it sends no filled quantity, password,
payment, card, code or ID-like field; no field, hidden ones included, names a cart or an order; and the form's address names no cart,
checkout, order, buy, book, register, subscribe, sign-in, login or payment. Otherwise it is classed by what the form sends. GET is not
required: many government sites put the whole page in one POST form.
"""
import unittest

from task_policy import classify_key, classify_target, search_form
from test_0585_a3 import SITE, OnTheSite, ctl


def hidden(ref, name, form, action, value):
    return {**ctl(ref, 'input', 'hidden', '', form, action, value), 'name': name}


CONTROLS = [
    # the site's search form
    ctl('q', 'input', 'search', 'Search', 1, '/search'), ctl('go', 'button', 'submit', 'Search', 1, '/search'),
    # an order form whose button says "Search", with a quantity filled in
    ctl('oq', 'input', 'text', 'Search products', 2, '/order/submit'), ctl('qty', 'input', 'text', 'Quantity', 2, '/order/submit', '2'),
    ctl('osend', 'button', 'submit', 'Search', 2, '/order/submit'),
    # a "Search" button whose form adds to the cart
    hidden('pid', 'product', 7, '/cart/add', '1234'), ctl('csend', 'button', 'submit', 'Search', 7, '/cart/add'),
    # a "Search" button of a neutral address whose form carries a hidden order field
    hidden('oid', 'order_id', 10, '/results', '5678'), ctl('hsend', 'button', 'submit', 'Search', 10, '/results'),
    # a filter form: a price range, a ticked box, "Apply filters"
    ctl('min', 'input', 'text', 'Min price', 8, '/shop/filter', '10'), ctl('max', 'input', 'text', 'Max price', 8, '/shop/filter', '50'),
    {**ctl('stock', 'input', 'checkbox', 'In stock', 8, '/shop/filter'), 'checked': True}, ctl('apply', 'button', 'submit', 'Apply filters', 8, '/shop/filter'),
    # a whole-page POST form (one form around the page): an empty sign-in box in the header, and the site search
    hidden('vs', '__VIEWSTATE', 9, '/default.aspx', 'dDwtMTA4MTc'), ctl('email', 'input', 'text', 'Email', 9, '/default.aspx'),
    ctl('signin', 'button', 'submit', 'Sign in', 9, '/default.aspx'), ctl('sq', 'input', 'text', 'Search this site', 9, '/default.aspx'),
    ctl('sgo', 'button', 'submit', 'Search', 9, '/default.aspx'),
    ctl('next', 'button', 'button', 'Next page', None, ''),
]


def find(ref, controls=CONTROLS):
    return next(c for c in controls if c['ref'] == ref)


class Classes(unittest.TestCase):
    def cls(self, ref, controls=CONTROLS):
        return classify_target(find(ref, controls), {'url': SITE + '/', 'controls': controls})['class']

    def test_a_search_label_on_a_form_that_is_not_a_search_is_not_navigation(self):
        for ref in ('osend', 'csend', 'hsend'):
            with self.subTest(ref=ref):
                self.assertIn(self.cls(ref), ('commit', 'final'))
                self.assertFalse(search_form(find(ref), CONTROLS)[0])

    def test_search_and_filter_forms_are_navigation(self):
        for ref in ('go', 'apply', 'sgo'):
            with self.subTest(ref=ref):
                self.assertEqual(self.cls(ref), 'navigate')
                self.assertTrue(search_form(find(ref), CONTROLS)[0])

    def test_enter_in_a_search_box_of_an_order_form_is_not_navigation(self):
        self.assertIn(classify_key({'key': 'Enter', 'control': find('oq')}, CONTROLS, {'url': SITE + '/'})['class'], ('commit', 'final'))
        self.assertEqual(classify_key({'key': 'Enter', 'control': find('q')}, CONTROLS, {'url': SITE + '/'})['class'], 'navigate')
        self.assertEqual(classify_key({'key': 'Enter', 'control': find('sq')}, CONTROLS, {'url': SITE + '/'})['class'], 'navigate')


def form(action, *extra, button='Search'):
    """A search form posting to an absolute address: its box, any extra fields, and its button."""
    f = 20
    box = {**ctl('fq', 'input', 'search', 'Search', f, ''), 'form_action': action}
    go = {**ctl('fgo', 'button', 'submit', button, f, ''), 'form_action': action}
    return [box] + [{**x, 'form': f, 'form_action': action} for x in extra] + [go]


def select(ref, name, label, options):
    return {**ctl(ref, 'select', 'select-one', label, None, ''), 'name': name, 'options': [{'value': v, 'label': l} for v, l in options]}


class CommitWords(unittest.TestCase):
    """The commit words are matched in the action's path only, as whole words or path segments: not in the host, not inside a
    longer word. A sort control is not an order field."""
    def cls(self, controls):
        return classify_target(controls[-1], {'url': SITE + '/', 'controls': controls})['class']

    def test_a_booking_sites_own_search_still_runs(self):
        self.assertEqual(self.cls(form('https://www.bookingsite.example/searchresults')), 'navigate')

    def test_a_librarys_books_search_still_runs(self):
        self.assertEqual(self.cls(form(SITE + '/books/search')), 'navigate')

    def test_a_search_form_with_sort_selects_named_order_and_orderby_still_runs(self):
        controls = form(SITE + '/search', select('ob', 'orderby', 'Sort by', [('date', 'Date'), ('price', 'Price'), ('relevance', 'Relevance')]),
                        select('od', 'order', 'Order', [('asc', 'Ascending'), ('desc', 'Descending')]))
        self.assertEqual(self.cls(controls), 'navigate')
        self.assertTrue(search_form(controls[-1], controls)[0])

    def test_cart_checkout_and_book_addresses_are_still_not_navigation(self):
        for path in ('/cart/add', '/checkout', '/book', '/Checkout.aspx', '/add-to-cart', '/sign-in', '/hotel/reserve'):
            with self.subTest(path=path):
                self.assertIn(self.cls(form(SITE + path)), ('commit', 'final'))

    def test_an_order_field_that_is_not_a_sort_control_is_still_an_order_field(self):
        controls = form(SITE + '/search', hidden('oid2', 'order', 20, '', '5678'))
        self.assertIn(self.cls(controls), ('commit', 'final'))


class ReadOnly(OnTheSite):
    def setUp(self):
        super().setUp()
        self.p.snap['controls'] = [dict(c) for c in CONTROLS]
        self.b.call('snapshot', {'id': self.s['id']})

    def test_a_lone_search_click_on_an_order_form_is_refused(self):
        for ref in ('osend', 'csend', 'hsend'):
            with self.subTest(ref=ref):
                out = self.step([{'kind': 'click', 'ref': ref}])
                self.assertEqual(out['status'], 'refused_read_only')
        self.assertEqual(self.b.tasks.row(self.id)['steps_used'], 0)

    def test_a_site_search_box_with_its_button_still_runs(self):
        self.assertEqual(self.step([{'kind': 'fill', 'ref': 'q', 'value': 'usb c cable'}, {'kind': 'click', 'ref': 'go'}])['status'], 'completed')
        self.assertEqual(self.step([{'kind': 'click', 'ref': 'go'}])['status'], 'completed')

    def test_a_filter_form_still_runs(self):
        self.assertEqual(self.step([{'kind': 'click', 'ref': 'apply'}])['status'], 'completed')

    def test_a_whole_page_post_form_with_a_sign_in_box_and_a_site_search_still_runs(self):
        self.assertEqual(self.step([{'kind': 'fill', 'ref': 'sq', 'value': 'usb c cable'}, {'kind': 'click', 'ref': 'sgo'}])['status'], 'completed')
        self.assertEqual(self.step([{'kind': 'fill', 'ref': 'sq', 'value': 'usb c cable'}, {'kind': 'key', 'key': 'Enter', 'ref': 'sq'}])['status'], 'completed')


class Autonomous(OnTheSite):
    MODE = 'autonomous'

    def setUp(self):
        super().setUp()
        self.p.snap['controls'] = [dict(c) for c in CONTROLS]
        self.b.call('snapshot', {'id': self.s['id']})

    def test_a_lone_search_click_on_an_order_form_needs_review(self):
        for ref in ('osend', 'csend', 'hsend'):
            with self.subTest(ref=ref):
                out = self.step([{'kind': 'click', 'ref': ref}])
                self.assertEqual(out['status'], 'needs_separate_review')

    def test_a_site_search_still_runs(self):
        self.assertEqual(self.step([{'kind': 'click', 'ref': 'go'}])['status'], 'completed')
        self.assertEqual(self.step([{'kind': 'click', 'ref': 'apply'}])['status'], 'completed')


if __name__ == '__main__':
    unittest.main()
