"""0.57.0: Dashboard › Routines (dashboard_routines.py), over real HTTP with a software passkey.

The rule under test: a change that lets more run without a card needs a passkey session and a fresh passkey confirmation bound
to that exact change; a change that only tightens needs a signed-in session. And the page itself: the switch, the defaults,
the website list, an offer, a routine's own settings, a run's receipt, and what is shown as not a setting.
"""
import json
import os
import re
import unittest
from unittest.mock import patch

import dashboard
import routines as R
import test_broker
import test_dashboard as TD
import test_dashboard_passkeys as TDP
from test_routines_0570 import ORIGIN, QUIZ, question

ON = {'kind': 'settings', 'set': {'enabled': True}}
OFF = {'kind': 'settings', 'set': {'enabled': False}}
SITE = {'kind': 'site_add', 'domain': 'quiz.example.com', 'paths': ['/app/question-bank/']}


class Base(unittest.TestCase):
    req = TD.Tests.req
    login = TD.Tests.login
    csrf_from = TDP.Passkeys.csrf_from
    public = TDP.Passkeys.public
    enroll = TDP.Passkeys.enroll

    def setUp(self):
        with patch.object(TD, 'Provider', test_broker.Provider):      # a provider that can also open browsers and press
            TD.Tests.setUp(self)

    def begin(self, change):
        return self.req('/api/routines/change/begin', {'change': change})

    def confirm(self, key, change, begun=None, send=None):
        """The passkey step: sign the challenge of `begun` and send it with `send` (the same change unless a test swaps it)."""
        if begun is None:
            st, begun = self.begin(change)
            self.assertEqual(st, 200, begun)
            self.assertFalse(begun['applied'])
        cred, resp = key.get(begun)
        return self.req('/api/routines/change', {'change': send or change, 'ceremony': begun['ceremony'], 'credential_id': cred, 'response': resp})

    def state(self):
        return self.b.call('routines_state', {}, True)


class TelegramLinkSession(Base):
    def test_page_shows_and_tightening_works_but_loosening_needs_a_passkey(self):
        self.login()
        self.csrf = re.search(r'name="csrf" content="([^"]+)"', self.req('/')[1]).group(1)
        st, page = self.req('/routines')
        self.assertEqual(st, 200)
        for text in ('Routines <span class="chip">off</span>', 'Turn Routines on (passkey)', 'Defaults for a new routine', 'Websites that may have routines', 'Not settings',
                     'sign in with a passkey', 'banks, brokerages and payment apps', 'Only in a browser you are using'):
            self.assertIn(text, page)
        self.assertIn('>Routines</a>', page, 'in the menu')
        st, out = self.begin(ON)
        self.assertEqual(st, 400)
        self.assertIn('passkey', out['error'])
        self.assertFalse(self.state()['settings']['enabled'])
        st, out = self.begin(SITE)
        self.assertEqual(st, 400)
        # set up from the owner socket, then tighten from this session
        self.b.call('routines_change', {'change': ON, 'passkey': True}, True)
        self.b.call('routines_change', {'change': SITE, 'passkey': True}, True)
        st, out = self.begin({'kind': 'settings', 'set': {'presses_per_run': 10}})
        self.assertEqual((st, out['applied']), (200, True), out)
        st, out = self.begin({'kind': 'settings', 'set': {'presses_per_run': 11}})
        self.assertEqual(st, 400, 'one more is loosening')
        st, out = self.begin({'kind': 'site_remove', 'domain': 'quiz.example.com'})
        self.assertEqual((st, out['applied']), (200, True))
        st, out = self.begin(OFF)
        self.assertEqual((st, out['applied']), (200, True))
        s = self.state()
        self.assertEqual((s['settings']['enabled'], s['settings']['presses_per_run'], s['settings']['sites']), (False, 10, []))
        self.assertIn('dashboard (Telegram link)', [a['by'] for a in s['audit']])

    def test_signed_out_and_wrong_shapes(self):
        st, out = self.req('/api/routines/change/begin', {'change': OFF})
        self.assertEqual(st, 401)
        self.assertEqual(self.req('/routines')[0], 401)
        self.login()
        self.csrf = re.search(r'name="csrf" content="([^"]+)"', self.req('/')[1]).group(1)
        self.assertEqual(self.req('/api/routines/change/begin', {'change': 'x'})[0], 400)
        self.assertEqual(self.req('/api/routines/nonsense', {'change': OFF})[0], 400)
        self.assertEqual(self.begin({'kind': 'settings', 'set': {'presses_per_run': 100000}})[0], 400)
        self.assertEqual(self.req('/routines/offer/' + 'a' * 16)[0], 200, 'an unknown offer is a message, not a crash')
        self.assertIn('Unknown offer', self.req('/routines/offer/' + 'a' * 16)[1])
        st, s = self.req('/api/routines')
        self.assertEqual((st, s['settings']['enabled']), (200, False))


class PasskeySession(Base):
    def test_a_fresh_confirmation_bound_to_the_exact_change(self):
        key, _ = self.enroll()
        st, begun = self.begin(ON)
        self.assertEqual(st, 200, begun)
        self.assertEqual((begun['applied'], begun['summary']), (False, 'Routines: enabled = on'))
        self.assertIn('ceremony', begun)
        self.assertFalse(self.state()['settings']['enabled'], 'nothing is applied before the passkey answers')
        # the answer to "turn on" cannot be spent on "add a website"
        st, out = self.confirm(key, ON, begun=begun, send=SITE)
        self.assertEqual(st, 400)
        self.assertIn('different change', out['error'])
        self.assertEqual(self.state()['settings']['sites'], [])
        # and a challenge is single use: the swap above spent it
        st, out = self.confirm(key, ON, begun=begun)
        self.assertEqual(st, 400)
        self.assertFalse(self.state()['settings']['enabled'])
        st, out = self.confirm(key, ON)
        self.assertEqual((st, out['applied']), (200, True), out)
        self.assertTrue(self.state()['settings']['enabled'])
        st, out = self.confirm(key, SITE)
        self.assertEqual(st, 200, out)
        st, page = self.req('/routines')
        self.assertIn('Routines <span class="chip ok">on</span>', page)
        self.assertIn('<b>quiz.example.com</b>', page)
        self.assertIn('pages under /app/question-bank/', page)
        self.assertNotIn('You are signed in with a Telegram link', page)
        self.assertTrue(any(a['by'].startswith('passkey …') for a in self.state()['audit']), 'the record names the passkey that confirmed it')
        # a site on the never list is refused before any passkey prompt
        st, out = self.begin({'kind': 'site_add', 'domain': 'chase.com'})
        self.assertEqual(st, 200, 'the check says it loosens; the refusal comes when it is applied')
        st, out = self.confirm(key, {'kind': 'site_add', 'domain': 'chase.com'}, begun=out)
        self.assertEqual(st, 400)
        self.assertIn('cannot have routines', out['error'])

    def test_offer_grant_run_receipt_and_settings_card(self):
        key, _ = self.enroll()
        self.b.call('routines_change', {'change': ON, 'passkey': True}, True)
        self.b.call('routines_change', {'change': SITE, 'passkey': True}, True)
        r = self.b.routines
        clock = [1_796_800_000.0]
        r.now = lambda: clock[0]
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))])      # for the broker's own address checks only
        cap = patch.dict(os.environ, {'WEB_CLOUD_BROWSERS': '5'})
        cap.start()
        self.addCleanup(cap.stop)

        def browser(n):
            with dns:
                s = self.b.call('open', {'request_id': 'dash-routine-open-%d' % n, 'url': 'practice'})
            with self.b.db() as db:
                db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (ORIGIN, QUIZ % 1, s['id']))
            return s

        def press(s, n):
            self.provider.snap = question(n)
            with dns:
                p = self.b.call('prepare', {'id': s['id'], 'request_id': 'dash-routine-%s-%d' % (s['id'][:6], n), 'steps': [{'kind': 'click', 'ref': 's0'}]})
                return p['id'], self.b.call('review', {'id': p['id']})

        def approve(pid):
            with dns:
                return self.b.call('execute', {'id': pid, 'hash': self.b.plan(pid)['hash'][:16]}, True)
        s1 = browser(1)
        for n in (1, 2, 3):
            pid, _ = press(s1, n)
            approve(pid)
        clock[0] += R.OFFER_IDLE_S + 1
        oid = r.scan_offers()[0]
        st, page = self.req('/routines')
        self.assertIn('Offers waiting (1)', page)
        st, page = self.req('/routines/offer/' + oid)
        self.assertEqual(st, 200)
        for text in ('Save this as a routine?', 'Press &quot;submit your answer&quot; on quiz.example.com', '3 cards you approved', 'the broker classes it FINAL',
                     'Save the routine (passkey)', 'Nothing about the questions, the answers or what was typed was kept'):
            self.assertIn(text, page)
        grant = {'kind': 'grant', 'offer': oid, 'level': 2, 'presses_per_run': 20, 'runs_per_day': 3, 'expiry_days': 14, 'machines': 'all'}
        st, out = self.begin(grant)
        self.assertEqual((st, out['applied']), (200, False))
        self.assertIn('Save the routine: press "submit your answer" on quiz.example.com', out['summary'])
        st, out = self.confirm(key, grant, begun=out)
        self.assertEqual(st, 200, out)
        self.assertTrue(out['go'].endswith('/assistant/dashboard/routines'))
        rt = r.get('quiz-submit-your-answer')
        self.assertEqual((rt['level'], rt['presses_per_run'], rt['runs_per_day']), (2, 20, 3))
        st, page = self.req('/routines/offer/' + oid)
        self.assertIn('already saved', page)
        s2 = browser(2)
        for n in (4, 5):
            pid, out = press(s2, n)
            self.assertTrue(out.get('ran_without_card'), out)
        clock[0] += R.RUN_IDLE_S + 1
        r.tick()
        st, page = self.req('/routines')
        for text in ('Your routines (1)', '<b>quiz-submit-your-answer</b>', 'Recent runs', 'no press for 10 minutes', 'version 1', 'Turn back on' if False else 'Pause'):
            self.assertIn(text, page)
        run_id = self.state()['runs'][0]['id']
        st, page = self.req('/routines/run/' + run_id)
        self.assertEqual(st, 200)
        self.assertIn('Run of "quiz-submit-your-answer"', page)
        self.assertEqual(page.count('all 8 passed'), 2)
        self.assertIn('Question 4 - Custom Quiz - Example Bank', page)
        # tightening a routine: no passkey; loosening it: passkey
        st, out = self.begin({'kind': 'routine', 'id': rt['id'], 'set': {'presses_per_run': 5}})
        self.assertEqual((st, out['applied']), (200, True))
        st, out = self.begin({'kind': 'routine', 'id': rt['id'], 'set': {'level': 1}})
        self.assertEqual((st, out['applied']), (200, True))
        st, out = self.begin({'kind': 'routine', 'id': rt['id'], 'set': {'level': 2}})
        self.assertEqual((st, out['applied']), (200, False))
        st, out = self.begin({'kind': 'pause', 'id': rt['id']})
        self.assertEqual((st, out['applied']), (200, True))
        st, out = self.begin({'kind': 'resume', 'id': rt['id']})
        self.assertEqual((st, out['applied']), (200, False), 'turning one back on needs the passkey')
        self.assertEqual(r.get(rt['id'])['status'], 'paused')
        st, page = self.req('/routines')
        self.assertIn('Turn back on (passkey)', page)
        st, page = self.req('/settings')
        self.assertIn('id="routines-card"', page)
        self.assertIn('1 routine · 1 website on the list', page)

    def test_the_page_script_sends_only_what_changed(self):
        js = dashboard.DRT.JS
        self.assertIn("raw===String(el.dataset.was))continue", js)
        self.assertIn("must('/routines/change/begin',{change})", js)
        self.assertIn('navigator.credentials.get(pubGet(a))', js)
        self.assertLess(js.index("must('/routines/change/begin'"), js.index('navigator.credentials.get'), 'the server decides whether a passkey is needed')


if __name__ == '__main__':
    unittest.main()
