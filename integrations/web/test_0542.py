"""0.54.2 (Dec 1, owner: "loosen the security particularly with the browser tools ... while I test and develop"). The /webrelaxed
switch: off unless the owner turns it on. On: sign-in pages that only confirm are ordinary steps, user names and one-time codes may be
typed, the big sign-in services count as the site, and an ordinary chat step runs without a card. Never, on or off: a password typed
by the assistant, a card or SSN box, purchases without a card."""
import json
import unittest

import site_logins
import task_policy as T
import test_broker as TB
control = TB.control


class Base(unittest.TestCase):
    setUp = TB.Tests.setUp; tearDown = TB.Tests.tearDown; prepare = TB.Tests.prepare


class Relaxed(Base):
    def setUp(self):
        TB.Tests.setUp(self)
        self.provider.snap['controls'] = [control('e0', 'email', 'Email, phone, or Skype'), control('e1', 'button', 'Send notification'),
                                          control('e2', 'password', 'Password'), control('e3', 'text', 'Verification code'),
                                          control('e4', 'submit', 'Place order'), control('e5', 'text', 'Card number')]
        self.provider.snap['controls'][3]['value'] = '[manual entry only]'

    def on(self, state=True):
        return self.b.call('relaxed_mode', {'on': state}, True)

    def tearDown(self):
        site_logins.RELAXED[0] = False
        TB.Tests.tearDown(self)

    def test_off_by_default_and_only_the_owner_turns_it_on(self):
        self.assertFalse(self.b.call('relaxed_mode', {})['relaxed'])
        with self.assertRaisesRegex(ValueError, 'Only the owner'):
            self.b.call('relaxed_mode', {'on': True})
        self.assertTrue(self.on()['relaxed']); self.assertIn('Still never', self.b.call('relaxed_mode', {})['note'])
        self.assertFalse(self.on(False)['relaxed'])

    def test_off_a_click_in_a_sign_in_form_is_the_owners(self):
        with self.assertRaisesRegex(ValueError, 'protected_field: .* was not pressed. The page has a password box'):   # the same form holds a password box (0.59.7 wording)
            self.prepare('send-note-0001', [{'kind': 'click', 'ref': 'e1'}])
        self.assertEqual(self.provider.acts, 0)

    def test_on_send_notification_runs_at_once_without_a_card(self):
        self.on()
        p = self.prepare('send-note-0002', [{'kind': 'click', 'ref': 'e1'}])
        self.assertEqual(json.loads(self.b.plan(p['id'])['plan'])['steps'][0]['target_class']['class'], 'neutral')
        n = len(self.provider.messages)
        out = self.b.call('review', {'id': p['id']})
        self.assertTrue(out['ran_without_card']); self.assertEqual(out['status'], 'completed'); self.assertEqual(self.provider.acts, 1)
        self.assertFalse(any('BROWSER ACTION REVIEW' in m for m in self.provider.messages[n:]))

    def test_on_a_user_name_and_a_one_time_code_may_be_typed_a_password_or_card_never(self):
        self.on()
        self.assertEqual(self.b.call('review', {'id': self.prepare('user-fill-0001', [{'kind': 'fill', 'ref': 'e0', 'value': 'owner@example.com'}])['id']}).get('ran_without_card'), True)
        self.assertEqual(self.b.call('review', {'id': self.prepare('code-fill-0001', [{'kind': 'fill', 'ref': 'e3', 'value': '482913'}])['id']}).get('ran_without_card'), True)
        for rid, ref, value in (('password-fill-0001', 'e2', 'hunter2'), ('card-fill-0001', 'e5', '4111111111111111')):
            with self.assertRaisesRegex(ValueError, 'yourself'):
                self.prepare(rid, [{'kind': 'fill', 'ref': ref, 'value': value}])
        with self.assertRaisesRegex(ValueError, 'yourself'):
            self.on(False); self.prepare('code-fill-0002', [{'kind': 'fill', 'ref': 'e3', 'value': '482913'}])

    def test_on_a_final_step_still_comes_to_the_owner(self):
        self.on()
        p = self.prepare('order-0001', [{'kind': 'click', 'ref': 'e4'}])
        out = self.b.call('review', {'id': p['id']})
        self.assertNotIn('ran_without_card', out); self.assertEqual(self.provider.acts, 0)

    def test_on_the_big_sign_in_services_count_as_the_site(self):
        s = {'origin': 'https://outlook.office.com', 'site_domain': 'office.com'}
        self.assertFalse(site_logins.in_scope(s, 'https://login.microsoftonline.com'))
        self.on()
        self.assertTrue(site_logins.in_scope(s, 'https://login.microsoftonline.com'))
        self.assertFalse(site_logins.in_scope(s, 'https://login.microsoftonline.com.evil.example', strict=True))   # 0.54.3: relaxed = any web address (test_0543)

    def test_on_a_page_read_on_a_sign_in_page_says_what_may_be_done(self):
        self.assertNotIn('relaxed_signin', self.b.call('snapshot', {'id': self.s['id']}))
        self.on()
        self.assertIn('Never type a password', self.b.call('snapshot', {'id': self.s['id']})['relaxed_signin'])

    def test_task_rules_let_a_sign_in_confirmation_through_only_when_relaxed(self):
        spec = {'mode': 'research', 'facts': []}
        step = {'kind': 'click', 'control': {'label': 'Send verification code', 'type': 'button', 'value': ''}, 'target_class': {'class': 'neutral'}}
        self.assertIn(T.research_decision(spec, {'steps': [step], 'url': 'https://www.example-pets.com/Account/Verify'})[1], ('login', 'read_only'))
        self.assertTrue(T.research_decision(spec, {'steps': [step], 'url': 'https://www.example-pets.com/Account/Verify', 'relaxed': True})[0])
        pw = {'kind': 'fill', 'value': 'x', 'control': {'label': 'Password', 'type': 'password', 'value': ''}}
        self.assertFalse(T.research_decision(spec, {'steps': [pw], 'relaxed': True})[0])


if __name__ == '__main__':
    unittest.main()
