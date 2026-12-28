"""0.59.14: web_continue_as, "Continue as NAME" in Chrome's own account box and behind a Google button (continue_as.py).
The box itself, in a real Chrome, is tested in web-plugin/runner.accountbox.test.cjs."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import broker
import continue_as as C
from broker import Broker
from test_broker import Provider, control

SITE = 'https://jobs.example.com'
URL = SITE + '/r/abc'
ME, OTHER = 'owner@example.com', 'other@example.com'


def acct(email=ME, name='Owner Example', used=True, google=True, index=0):
    return {'index': index, 'name': name, 'email': email, 'google': google, 'used_here': used}


def box(*accounts, **more):
    return {'type': 'AccountChooser', 'title': 'Sign in to example.com with google.com', 'site': 'jobs.example.com', 'for_this_site': True, 'accounts': list(accounts) or [acct()], **more}


class Base(unittest.TestCase):
    relaxed = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)
        self.b.set_owner_json('browser_relaxed', self.relaxed)
        self.sid = self.b.call('open', {'request_id': 'box-open-1', 'url': 'practice'})['id']
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (SITE, URL, self.sid))
        m = mock.patch.object(broker.socket, 'getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); m.start(); self.addCleanup(m.stop)
        self.steps = []; self.answers = []
        real = self.p.run

        def run(s, operation, **kw):
            if operation == 'act' and kw['steps'][0]['kind'] == 'account_box':
                self.steps.append({**kw['steps'][0], 'mode': kw.get('expected_mode'), 'dialog_ok': kw.get('dialog_ok')})
                a = self.answers.pop(0)
                return {'ok': True, 'snapshot': {**self.p.snap, 'url': SITE + '/home', 'text': 'Welcome'}, 'progress': {}, 'fills': [], 'account_box': a}
            return real(s, operation, **kw)
        m = mock.patch.object(self.p, 'run', run); m.start(); self.addCleanup(m.stop)
        self.page(box())

    def page(self, chrome_box=None, controls=None, **more):
        self.p.snap.update({'url': URL, 'title': 'Apply', 'text': 'Log in or sign up to apply. Up to $168/hr', 'controls': controls or [control('e1', 'button', 'Sign up')], 'driver': '0.50.0', **more})
        self.p.snap.pop('chrome_box', None)
        if chrome_box: self.p.snap['chrome_box'] = chrome_box

    def go(self, rid='jobs-signin-1', **a): return self.b.call('continue_as', {'id': self.sid, 'request_id': rid, **a})
    def cards(self): return [m for m in self.p.messages if 'BROWSER ACTION REVIEW' in m]


class Known(Base):
    def test_an_account_he_has_used_there_continues_at_once_with_no_card(self):
        self.answers = [{'status': 'continued', 'email': ME, 'name': 'Owner Example'}]
        out = self.go()
        self.assertEqual((out['status'], out['account_box']['status'], out['account_box']['email']), ('completed', 'continued', ME))
        self.assertEqual(self.cards(), [])
        st = self.steps[0]
        self.assertEqual((st['account'], st['first_time_ok'], st['mode'], st['dialog_ok']), (ME, False, 'page', None))
        self.assertIn('Continued as Owner Example <owner@example.com>', out['result']['note']); self.assertIn('/home', out['result']['snapshot']['url'])

    def test_he_may_name_it_by_name_or_address(self):
        self.page(box(acct(OTHER, 'Other Person'), acct(ME, 'Alex Example', index=1)))
        for n, want in enumerate((ME.upper(), 'Alex', 'alex example')):
            self.answers = [{'status': 'continued', 'email': ME}]
            self.go('by-name-000%d' % n, account=want); self.assertEqual(self.steps[-1]['account'], ME, want)

    def test_two_accounts_and_no_name_asks_him(self):
        self.page(box(acct(OTHER, 'Other Person'), acct(index=1)))
        with self.assertRaisesRegex(ValueError, r'Ask the owner which one.*Other Person <other@example\.com>; Owner Example <owner@example\.com>'): self.go()
        with self.assertRaisesRegex(ValueError, 'not offered here'): self.go('no-such-one-1', account='someone@example.com')
        self.assertEqual(self.steps, [])

    def test_the_same_page_may_need_it_again(self):
        for n in range(3):
            self.answers = [{'status': 'continued', 'email': ME}]
            self.assertEqual(self.go('again-000%d' % n)['status'], 'completed')
        self.assertEqual(len(self.steps), 3)

    def test_in_the_closed_browser_mode_it_is_a_card(self):
        self.b.set_owner_json('browser_relaxed', False)
        out = self.go(); self.assertTrue(out['owner_card']); self.assertEqual(self.steps, []); self.assertEqual(len(self.cards()), 1)


class FirstTime(Base):
    def test_the_first_time_on_a_website_is_his_card_and_says_what_google_shares(self):
        self.page(box(acct(used=False)))
        out = self.go(note='You asked me to sign in to apply')
        self.assertTrue(out['owner_card'], out); self.assertEqual(self.steps, [])
        card = self.cards()[-1]
        for want in ('Continue as Owner Example <owner@example.com>', 'sign in to jobs.example.com', 'your name, email address and profile picture', 'COMMIT', 'You asked me to sign in to apply'): self.assertIn(want, card)
        self.assertNotIn('PURCHASE', card)
        self.answers = [{'status': 'continued', 'email': ME, 'name': 'Owner Example'}]
        p = self.b.plan(out['id']); done = self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16]}, True)
        self.assertEqual(done['status'], 'completed'); self.assertEqual((self.steps[0]['first_time_ok'], self.steps[0]['account'], self.steps[0]['mode']), (True, ME, 'page'))

    def test_a_first_time_seen_only_in_googles_window_becomes_the_card_by_itself(self):
        self.page(None)
        self.answers = [{'status': 'stopped', 'reason': 'first_time', 'pressed_button': True, 'email': ME}]
        out = self.go()
        self.assertTrue(out['owner_card'], out); self.assertEqual([s['first_time_ok'] for s in self.steps], [False]); self.assertEqual(len(self.cards()), 1)

    def test_the_owner_wants_no_card_for_what_the_driver_never_saw(self):
        """The no-card run never carries a yes to a first time, whatever the caller sends."""
        with self.assertRaisesRegex(ValueError, 'takes id, request_id'): self.go(first_time=True)


class Stopped(Base):
    def stop(self, **a):
        self.page(None); self.answers = [{'status': 'stopped', **a}]; return self.go('stop-' + a['reason'].replace('_', '-'))

    def test_what_did_not_happen_is_said_and_never_called_done(self):
        for why, word in (('google_signed_out', 'not signed in'), ('google_asks_access', 'Nothing was granted'), ('nothing_opened', 'nothing opened'), ('box_changed', 'Nothing was pressed'), ('not_google', "not Google's"), ('other_site', 'another website')):
            out = self.stop(reason=why); self.assertEqual(out['status'], 'not_dispatched', why); self.assertIn(word, out['result']['note'], why); self.assertEqual(out['account_box']['reason'], why)

    def test_when_google_wants_the_owner_the_pick_stands_and_he_finishes_it(self):
        out = self.stop(reason='google_wants_the_owner', email=ME, window_open=True)
        self.assertEqual(out['status'], 'completed'); self.assertIn('He finishes it there', out['result']['note']); self.assertTrue(out['account_box']['window_open'])

    def test_googles_window_with_several_accounts_lists_them(self):
        out = self.stop(reason='which_account', accounts=[{'email': ME}, {'email': OTHER}])
        self.assertEqual([a['email'] for a in out['accounts_offered']], [ME, OTHER]); self.assertIn('Ask the owner which one', out['result']['note'])

    def test_no_box_and_no_button(self):
        self.page(None); self.answers = [{'status': 'no_box'}]; out = self.go()
        self.assertEqual(out['status'], 'not_dispatched'); self.assertIn('no account box', out['result']['note'])


class Refused(Base):
    def test_an_old_browser_program_is_named(self):
        snap = {'url': URL, 'driver': '0.49.0'}
        with self.assertRaisesRegex(ValueError, "on the owner's PC is too old.*1\\.9\\.7"): C.step(snap, {}, 'PC')
        self.assertEqual(C.step(snap, {}, '')['kind'], 'account_box', 'a cloud browser has no program to update')
        self.assertEqual(C.step({**snap, 'driver': '0.50.0'}, {}, 'PC')['first_time_ok'], False)

    def test_another_companys_box_or_another_website(self):
        self.page(box(acct(google=False)))
        with self.assertRaisesRegex(ValueError, "not Google's"): self.go()
        self.page(box(for_this_site=False))
        with self.assertRaisesRegex(ValueError, 'another website'): self.go('other-site-01')

    def test_not_on_a_site_he_closed_nor_a_page_without_https(self):
        self.b.call('webpolicy_set', {'domain': 'example.com', 'mode': 'read_only'}, True)
        with self.assertRaisesRegex(ValueError, 'read-only for the assistant'): self.go()
        self.b.call('webpolicy_set', {'domain': 'example.com', 'mode': 'default'}, True); self.page(box(), url='http://jobs.example.com/r/abc')
        with self.assertRaises(ValueError): self.go('no-https-0001')

    def test_a_google_button_or_frame_is_not_clicked_as_a_page_control(self):
        g = control('e1', 'button', 'Continue with Google'); f = {**control('f1e1', 'button', 'Continue as Owner'), 'frame': {'origin': 'https://accounts.google.com', 'index': 1}}
        self.page(None, [g, f, control('e2', 'button', 'Sign in with Apple')])
        for n, ref in enumerate(('e1', 'f1e1')):
            with self.assertRaisesRegex(ValueError, 'call web_continue_as'): self.b.call('prepare', {'id': self.sid, 'request_id': 'google-btn-%d' % n, 'steps': [{'kind': 'click', 'ref': ref}]})
        with self.assertRaisesRegex(ValueError, 'does not sign in with Apple'): self.b.call('prepare', {'id': self.sid, 'request_id': 'apple-btn-1', 'steps': [{'kind': 'click', 'ref': 'e2'}]})

    def test_one_step_alone(self):
        with self.assertRaisesRegex(ValueError, 'one step alone'): self.b.call('prepare', {'id': self.sid, 'request_id': 'two-steps-1', 'steps': [{'kind': 'account_box'}, {'kind': 'click', 'ref': 'e1'}]})


class Read(Base):
    def test_a_page_read_tells_of_the_box_and_does_not_count_it_as_a_change(self):
        out = self.b.call('snapshot', {'id': self.sid})
        self.assertIn('web_continue_as', out['chrome_box']); self.assertEqual(out['snapshot']['chrome_box']['accounts'][0]['email'], ME)
        with_box = broker.digest(self.p.snap); self.page(None); self.assertEqual(with_box, broker.digest(self.p.snap))
        self.assertNotIn('chrome_box', self.b.call('snapshot', {'id': self.sid}))


if __name__ == '__main__':
    unittest.main()
