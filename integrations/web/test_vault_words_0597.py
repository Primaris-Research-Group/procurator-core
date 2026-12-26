"""0.59.7 (worker 1.9.6): what the owner and the assistant are told for the results the vault's driver gives since that worker: a check
is waited for before anything is typed (so a run can end "refused", nothing typed), a site that refuses every start, and a Google
button that stays greyed out. None of them is a try, and none leaves the owner with the bare result word."""
import unittest

import test_signin_vault as TV


class NewResults(TV.Vault):
    def test_a_check_nobody_ticked_is_not_a_try_and_nothing_was_typed(self):
        self.pair(); self.add()
        for status in ('refused', 'failed'):       # refused: waited for before typing; failed: it came up after the password
            self.answer = {'fill': {'ok': True, 'status': status, 'reason': 'site_wants_human_check', 'typed': status == 'failed'}}
            r = self.approve(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'])
            self.assertEqual(r['state'], status)
            for words in ('nothing was typed, or what was typed was cleared', 'within about 20 seconds after you approve', 'never ticks or solves one', 'on your Mac'):
                self.assertIn(words, r['message'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)

    def test_a_site_that_refuses_the_page(self):
        self.pair(); self.add()
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: site_refuses_this_browser'}}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual(out['status'], 'refused')
        for words in ('Portal refused the page itself', 'does not count as a try', 'does not try to get around a refusal', 'on your Mac'):
            self.assertIn(words, out['tell_owner'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)

    def test_a_google_button_that_stays_greyed_out(self):
        self.pair(); self.add()
        self.answer = {'fill': {'ok': True, 'status': 'refused', 'reason': 'google_button_disabled'}}
        r = self.approve(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'])
        for words in ('keeps it greyed out', 'no human check is in view', 'does not count as a try', 'on your Mac'):
            self.assertIn(words, r['message'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)


for k in dir(NewResults):          # only the tests written here run; the borrowed class has its own file
    if k.startswith('test_') and k not in NewResults.__dict__:
        setattr(NewResults, k, None)
del k


if __name__ == '__main__':
    unittest.main()
