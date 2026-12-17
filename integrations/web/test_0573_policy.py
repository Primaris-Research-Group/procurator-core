"""0.57.3 (B10, Dec 10 live test, Leaveco leave letters): a read-only task "couldn't open the document viewer", so the assistant asked
for an AUTONOMOUS task whose card read like a shopping errand ("choose delivery/pickup ... add to cart ... Spending limit: none set").
A read-only task now opens, views and downloads documents; the words "claim", "schedule" and "follow-up" no longer block reading an
account; and an errand in a signed-in account that is not shopping rules out the cart and the checkout and says so in its own words."""
import unittest
from task_policy import research_decision, normalize_task, preview, reads_document


def link(label, **kw):
    return {'kind': 'click', 'control': {'tag': 'a', 'type': '', 'label': label, 'href': 'https://services.leaveco.example/x', **kw}}


def button(label, **kw):
    return {'kind': 'click', 'control': {'tag': 'button', 'type': 'submit', 'label': label, 'form_action': 'https://services.leaveco.example/CLMSTTS/Claims', **kw}}


SPEC = {'mode': 'research', 'facts': ['Family Medical Leave 28652139'], 'fields': [], 'site_login': 'leaveco', 'title': 'Read letters', 'goal': 'Read the letters'}


def ok(step, tc=None):
    if tc:
        step = {**step, 'target_class': tc}
    return research_decision(SPEC, {'url': 'https://services.leaveco.example/CLMSTTS/Claims/abc', 'steps': [step]})


class AReadOnlyTaskOpensDocuments(unittest.TestCase):
    def test_document_links_and_account_words_are_read(self):
        for label in ('View letter dated 11/15/2026', 'Designation Notice 11/15/2026', 'Claim correspondence', 'Claims', 'Follow-up letter',
                      'View schedule', 'Download PDF', 'Open document', 'Claim 28652139'):
            self.assertEqual(ok(link(label)), (True, None), label)

    def test_a_view_button_on_a_page_that_is_one_big_form_is_read(self):
        commit = {'class': 'commit', 'reasons': ['"View" sends 1 typed entry'], 'basis': 'entries'}
        self.assertEqual(ok(button('View'), commit), (True, None))
        self.assertEqual(ok(button('View letter'), commit), (True, None))
        self.assertEqual(ok(button('Save'), commit), (False, 'read_only'))
        self.assertEqual(ok(button('View and submit'), commit), (False, 'read_only'))
        self.assertEqual(ok(button('View'), {'class': 'final', 'reasons': []}), (False, 'read_only'))
        self.assertEqual(ok(button('View'), {'class': 'commit', 'reasons': ['removal']}), (False, 'read_only'), 'a commit for any other reason')

    def test_actions_are_still_refused(self):
        for label in ('Claim your reward', 'File a claim', 'Start a new claim', 'Schedule an appointment', 'Schedule', 'Submit', 'Follow',
                      'Sign in', 'Delete letter', 'Add to cart'):
            self.assertFalse(ok(link(label))[0], label)
        self.assertFalse(reads_document('View and pay bill'))
        self.assertFalse(reads_document('Open a new request'))


class Session(dict):
    pass


def task(goal, title='Open your Leaveco leave letters', signed_in=True, **extra):
    session = {'id': 's1', 'origin': 'https://services.leaveco.example', 'site_domain': 'leaveco.example', 'practice': 0, 'timeout_seconds': 900,
               **({'site_login': 'leaveco'} if signed_in else {})}
    args = {'request_id': 'r-0573-portal', 'session_id': 's1', 'title': title, 'goal': goal, 'mode': 'autonomous', **extra}
    return normalize_task(args, session, lambda u: (u, u), lambda t, n: str(t or '')[:n])


class AnAccountErrandIsNotShopping(unittest.TestCase):
    def test_the_leaveco_letters_card(self):
        spec = task('Open and read the General letter dated 11/24/2026 and Designation Notice dated 11/15/2026 for Family Medical Leave 28652139. Do not edit, submit or request anything.')
        self.assertEqual((spec['never'], spec['never_auto']), (['cart', 'checkout'], True))
        card = preview(spec)
        self.assertIn('Without asking you it will: accept/close cookie banners and pop-ups, open pages, menus, letters and documents, pick options, fill in the form, press Next/Continue, and type the details above.', card)
        self.assertIn('Money: none. It cannot add to a cart or check out; anything with a price or payment comes back to you.', card)
        for gone in ('delivery/pickup', 'add to cart', 'sizes/options', 'Spending limit', 'It will NOT (you ruled these out'):
            self.assertNotIn(gone, card)

    def test_shopping_a_spending_limit_or_the_owners_own_choice_keeps_the_errand_card(self):
        self.assertNotIn('never', task('Order my usual groceries for pickup'))
        self.assertNotIn('never', task('Pay the open balance', spend_limit_usd=50))
        # 0.58.2 (M1, Dec 16 the job site): signed in through the owner's own Chrome, not a saved login, is an errand too
        self.assertEqual(task('Open and read my letters', signed_in=False)['never'], ['cart', 'checkout'])
        self.assertNotIn('never', task('Pay my water bill', signed_in=False))
        self.assertNotIn('never', task('Refill my prescription at CVS', signed_in=False))
        spec = task('Open and read my letters', never=['cart'])
        self.assertEqual(spec['never'], ['cart']); self.assertNotIn('never_auto', spec)
        self.assertIn('It will NOT (you ruled these out', preview(spec))


if __name__ == '__main__':
    unittest.main()
