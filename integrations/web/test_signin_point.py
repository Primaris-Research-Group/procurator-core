"""0.60.0: the vault's picture route (signin_point.py), server and computer together: the real vault_machine.py checks every approval here,
only the browser (vault_driver.cjs) and the model that looks at the pictures are stand-ins. The browser is real in the last class, which
needs Chrome: made-up pages (browser-worker/point_pages.cjs), a made-up login, no website.

What these tests hold:
  * the owner approves a picture and its marks: the server's bytes and the computer's bytes are the same, and nothing else is accepted;
  * his own marks win over the model's; a page drawn before they changed approves nothing;
  * one passkey, then one tap for a later screen; a new address or a box that shows the password needs the passkey again;
  * a refused password counts as a try, nothing else does; what is not a plain next screen goes to the assistant and him in the chat;
  * the password reaches the computer sealed and is in no answer, no message, no log line, and in nothing the model is asked."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'browser-worker'))

import signin_point as SP
import signin_vault as SV
import test_signin_vault as TV

try:
    import cryptography  # noqa: F401
    import test_vault_machine as TM
    import vault_machine as VM
    HAVE = True
except ImportError:
    HAVE = False
    TM = VM = None

SITE, USER, PW = 'https://portal.example.com', 'owner@example.test', 'Marker-PW-7f3a!'
AUTH = 'https://auth.portal.example.com'
SHOT = 'QUFB' * 60
FORM = [{'role': 'press', 'x': 300, 'y': 360, 'name': 'Log In'}, {'role': 'user_id', 'x': 300, 'y': 200, 'name': 'Email'}, {'role': 'password', 'x': 300.4, 'y': 280, 'name': 'Password'}]


class Model:
    """Answers in turn; keeps what it was asked."""
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, key, model, content, **kw):
        self.asked.append(content[1]['text'])
        a = self.answers.pop(0) if self.answers else {'action': 'stuck', 'why': 'no more answers'}
        if isinstance(a, Exception):
            raise a
        return (a if isinstance(a, str) else 'Here: ' + json.dumps(a)), {'input_tokens': 1500, 'output_tokens': 120}


class Browser:
    """vault_driver.cjs: what the page is and what is under each mark."""
    def __init__(self):
        self.calls, self.n, self.origin, self.under, self.next, self.first = [], 0, SITE, {}, [], []

    def pic(self):
        self.n += 1
        return {'shot': SHOT, 'sha': '%064x' % self.n, 'sig': {'v': 1, 'n': self.n}, 'w': 1000, 'h': 700}

    def __call__(self, op, payload, secret=None):
        self.calls.append((op, payload, dict(secret or {})))
        if op in ('prepare', 'pt_press'):
            return {'ok': True, 'origin': self.origin, **self.pic(), **(self.first.pop(0) if self.first else {})}
        if op == 'pt_marks':
            if self.under == 'moved':
                self.under = {}
                return {'ok': False, 'reason': 'place_changed'}
            kinds = {'user_id': 'text', 'password': 'password', 'code': 'text', 'press': 'control'}
            return {'ok': True, 'marks': [{'role': m['role'], 'kind': kinds.get(m['role'], 'text'), 'tag': 'button' if m['role'] == 'press' else 'input', 'label': m['label'], 'frame': '', **self.under.get(m['role'], {})} for m in payload['marks']]}
        if op in ('pt_fill', 'pt_again'):
            base = {'ok': True, 'status': 'next', 'typed': any(m['role'] == 'password' for m in payload.get('marks', [])), 'origin': self.origin, 'address': {'ok': True}, **self.pic()}
            return {**base, **(self.next.pop(0) if self.next else {})}
        return {'ok': True}

    def ops(self, *names):
        return [c for c in self.calls if c[0] in names]


@unittest.skipUnless(HAVE, 'cryptography is not installed')
class Point(unittest.TestCase):

    def setUp(self):
        os.environ['PROCURATOR_VAULT_NO_KEYCHAIN'] = '1'
        TV.Vault.setUp(self)
        self.v.run_async = lambda fn, *a: fn(*a)
        self.v.point.sleep = lambda s: None
        self.browser, self.model = Browser(), Model()
        self.v.agent = SV.SigninAgent(lambda: 'key', lambda *a, **k: self.model(*a, **k))
        self.m = VM.Machine(self.tmp.name + '/computer', now=lambda: self.t[0])
        owner = json.loads((Path(self.b.lanes.root) / 'vault-owner.json').read_text())
        self.pub, fp = self.m.pair_offer('mac', {'origin': owner['origin'], 'passkeys': owner['passkeys']})
        TV.Vault.pair(self, self.pub)
        self.m.pair_finish(json.loads((self.lane / 'vault-approval.json').read_text()))
        self.version('1.9.9')
        self.jobs, self.said = [], []
        self.b.snapshot = lambda s: {'title': 'Home', 'text': 'Welcome', 'url': SITE + '/home', 'controls': []}
        self.b.lanes.submit = self.computer
        self.b.provider.telegram = lambda text, *a, **k: self.said.append(text)
        self.b.provider.telegram_photo = lambda img, text, *a, **k: self.said.append(text)
        self.add()

    offer, machine = TV.Vault.offer, TV.Vault.machine

    def version(self, v):
        (self.lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': self.t[0] * 1000, 'version': v}))

    def add(self, mode='stored', eid='e' * 16, **kw):
        data = {'v': 1, 'site': 'portal', 'origins': [SITE], 'login_url': SITE + '/login', **({'username': USER, 'password': PW} if mode == 'stored' else {})}
        kind = 'login' if mode == 'stored' else 'meta'
        return self.v.entry_add({'id': eid, 'site': 'portal', 'label': 'Portal', 'login_url': SITE + '/login', 'origins': [SITE], 'mode': mode,
                                 'sealed': {'mac': TM.seal(self.pub, {'v': 1, 'kind': kind, 'entry': eid, 'machine': 'mac'}, data)}, **kw})

    def driver(self):
        return self.browser

    def computer(self, machine, op, payload, timeout=60, grace=20):
        """browser_worker.vault_job, without the process around it."""
        self.jobs.append(payload)
        a, m = payload['action'], self.m
        try:
            if a == 'point_open':
                out = m.point_open(payload, self.driver())
            elif a in ('point_press', 'point_again'):
                out = getattr(m, a)(payload, self.driver())
            elif a in ('point_marks', 'point_done', 'point_fill', 'point_next'):
                out = getattr(m, a)(payload, self.driver())
            elif a == 'cancel':
                p = m.pending.get(payload['request'])
                if p:
                    m.release(p['session_id'])
                out = {'ok': True}
            else:
                out = {'ok': False, 'error': 'the old way was used: ' + a}
        except VM.VaultError as e:
            out = {'ok': False, 'error': str(e)}
        out.pop('close_browser', None)
        return json.dumps(out), 'ok'

    def ask(self, **kw):
        return self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1', 'reason': 'look at a bill', **kw})

    def sent(self, rid):
        p = self.v.point.view(rid)
        return {'marks_sha': p['marks_sha'], 'picture': p['sha']}

    def face_id(self, rid, body=None, key=None):
        body = body or self.sent(rid)
        o = self.v.approve_begin(rid, None, body)
        cred, resp = (key or self.key).get(o)
        return self.v.approve_finish(rid, {**body, 'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})

    def state(self, rid):
        return self.v._req(rid)['state']

    # ------------------------------------------------------------------ the whole way
    def test_marks_approval_signed_in(self):
        self.model = Model({'action': 'marks', 'marks': FORM, 'say': 'Two boxes <b>'}, {'action': 'signed_in'})
        out = self.ask()
        self.assertEqual(out['status'], 'reading_sign_in_page' if self.state(out['request']) == 'surveying' else 'waiting_for_owner')
        rid = out['request']
        v = self.v.view(rid)
        self.assertEqual((v['state'], v['origin'], v['step']), ('waiting_owner', SITE, 'picture'))
        p = self.v.point.view(rid)
        self.assertEqual([(m['n'], m['role'], m['x'], m['y'], m['notes']) for m in p['marks']], [(1, 'user_id', 300, 200, []), (2, 'password', 300, 280, []), (3, 'press', 300, 360, [])])
        self.assertEqual((p['shot'], p['passkey'], p['say']), (SHOT, True, 'Two boxes  b '))
        self.assertIn('/vault/approve/' + rid, self.said[-1])
        res = self.face_id(rid)
        self.assertEqual(res['state'], 'signed_in', res)
        op, payload, secret = self.browser.ops('pt_fill')[0]
        self.assertEqual((secret, payload['signed'], payload['origin']), ({'username': USER, 'password': PW}, True, SITE))
        self.assertEqual(self.v.point.pages, {}, 'no picture is kept')
        self.assertEqual(self.m.pending, {}, 'and the browser is let go')
        self.assertIn('typed the user ID, then typed the password, then pressed "Log In"', self.model.asked[1])
        self.assertGreater(self.v._req(rid)['cost'], 0)

    def test_the_password_is_nowhere(self):
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'signed_in'})
        rid = self.ask()['request']; self.face_id(rid)
        db = b''.join(p.read_bytes() for p in Path(self.v.path).parent.glob('vault.sqlite3*'))
        for text in (json.dumps(self.jobs), json.dumps(self.said), json.dumps(self.model.asked), json.dumps(self.v.audit()), json.dumps(self.v.model_view(self.v._req(rid))), db.decode('latin1')):
            self.assertNotIn(PW, text); self.assertNotIn(USER, text)
        self.assertNotIn(SHOT, json.dumps(self.v.model_view(self.v._req(rid))) + db.decode('latin1'), 'the picture is for his page only')
        self.assertNotIn(SHOT, json.dumps(self.v.waiting()))

    def test_both_sides_build_the_same_bytes(self):
        marks = SP.clean_marks([{'role': 'password', 'x': 5, 'y': 6, 'label': 'Contraseña <x>', 'clear': True, 'frame': 'https://a.example'}])
        self.assertEqual(marks, VM.clean_marks(marks))
        a = ('r' * 16, 'e' * 16, 'mac', SITE, 'n' * 43, 1.0, 's' * 64, 'p' * 64, marks)
        self.assertEqual(SP.point_request(*a, SV.sha), VM.point_request(*a))
        self.assertEqual(SP.ROLES, VM.POINT_ROLES)
        self.assertEqual(SP.WAIT_S, VM.POINT_WAIT_S)

    # ------------------------------------------------------------------ on the way to the form
    def test_presses_scrolls_and_waits_toward_the_form(self):
        self.model = Model({'action': 'press', 'x': 700, 'y': 20, 'name': 'Sign in'}, {'action': 'scroll', 'dir': 'down'}, {'action': 'wait'}, {'action': 'marks', 'marks': FORM[1:2] + FORM[:1]})
        rid = self.ask()['request']
        self.assertEqual(self.state(rid), 'waiting_owner')
        ops = self.browser.ops('pt_press')
        self.assertEqual([(c[1].get('mark'), c[1].get('scroll')) for c in ops], [({'x': 700, 'y': 20}, None), (None, 'down'), (None, 'none')])
        self.assertEqual(ops[0][1]['label'], 'Sign in')
        self.assertIn("Done on the way here: pressed 'Sign in'", self.model.asked[1])
        self.assertEqual(self.browser.ops('pt_fill'), [])

    def test_a_refused_press_is_told_to_the_model_and_a_login_that_is_not_needed_ends(self):
        self.browser.first = [{}, {'ok': False, 'reason': 'press_refused_social_sign_in', 'shot': None}]
        self.model = Model({'action': 'press', 'x': 700, 'y': 20, 'name': 'Continue with Google'}, {'action': 'signed_in'})
        rid = self.ask()['request']
        self.assertIn('that press was refused (press refused social sign in)', self.model.asked[1])
        self.assertEqual((self.state(rid), self.v._req(rid)['reason']), ('refused', 'sign-in page refused: already_signed_in'))
        self.assertIn('already signed in', self.v.model_view(self.v._req(rid))['tell_owner'])
        self.assertEqual(self.m.pending, {})

    def test_the_way_in_over_the_front_page_and_a_choice(self):
        # Dec 31, the owner: "navigate to home, select login and input any information required for login, like selecting between auto or ..."
        self.browser.first = [{}, {}, {}, {'ok': False, 'reason': 'press_target_is_a_list', 'choices': ['Auto', 'Umbrella'], 'shot': None}]
        self.model = Model({'action': 'home'}, {'action': 'press', 'x': 900, 'y': 20, 'name': 'Log In'}, {'action': 'press', 'x': 900, 'y': 120, 'name': 'Access your policy'},
                           {'action': 'choose', 'x': 900, 'y': 120, 'name': 'Access your policy', 'option': 'Umbrella'}, {'action': 'press', 'x': 900, 'y': 180, 'name': 'Continue'}, {'action': 'marks', 'marks': FORM})
        rid = self.ask()['request']
        self.assertEqual(self.state(rid), 'waiting_owner', self.v._req(rid)['reason'])
        ops = [c[1] for c in self.browser.ops('pt_press')]
        self.assertEqual([('home' in o, o.get('choose'), o.get('label')) for o in ops], [(True, None, None), (False, None, 'Log In'), (False, None, 'Access your policy'), (False, 'Umbrella', 'Access your policy'), (False, None, 'Continue')])
        self.assertIn('that is a list; its choices: "Auto", "Umbrella". Use choose with one of them', self.model.asked[3])
        self.assertIn("opened the website's front page; pressed 'Log In'", self.model.asked[5]); self.assertIn("chose 'Umbrella' in the list 'Access your policy'", self.model.asked[5])

    def test_a_choice_only_he_knows_is_asked_once_and_kept_with_the_login(self):
        self.model = Model({'action': 'ask', 'what': 'kind of <b>policy', 'options': ['Auto', 'Umbrella', '']})
        rid = self.ask()['request']; view = self.v.model_view(self.v._req(rid))
        self.assertEqual(view['status'], 'needs_owner_info'); self.assertIn('"kind of b policy" (the page offers: Auto, Umbrella)', view['ask_owner'])
        self.assertIn('name=account_choice', view['ask_owner']); self.assertEqual(self.m.pending, {}); self.assertEqual(self.browser.ops('pt_fill'), [])
        self.assertTrue(self.v.set_extra({'site': 'portal', 'name': 'account_choice', 'value': 'my umbrella policy'})['saved'])
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'signed_in'})
        rid = self.ask()['request']
        self.assertIn('The owner says, about this login: "my umbrella policy"', self.model.asked[0]); self.assertEqual(self.face_id(rid)['state'], 'signed_in')
        self.assertNotIn('umbrella', self.model.asked[1], 'not needed once the form was found')
        # a private detail is never asked for in the chat: he sees the picture instead
        self.model = Model({'action': 'ask', 'what': 'your PIN', 'options': ['a']})
        rid = self.ask()['request']; self.assertEqual((self.state(rid), self.v.point.view(rid)['lost']), ('waiting_owner', True))
        for bad in ({'action': 'ask', 'what': 'x'}, {'action': 'choose', 'x': 1, 'y': 1, 'name': 'y'}):
            self.assertTrue(SP.answer_problems(bad, 'before', 100, 100))

    def test_a_page_that_moved_on_before_a_press_is_pictured_again(self):
        # Dec 31, a power company's front page: a notice slid in after the picture, and eleven presses were measured against the old one
        self.browser.first = [{}, {'ok': False, 'reason': 'place_changed', 'shot': None}]
        self.model = Model({'action': 'press', 'x': 900, 'y': 20, 'name': 'Log In'}, {'action': 'press', 'x': 900, 'y': 40, 'name': 'Log In'}, {'action': 'marks', 'marks': FORM})
        rid = self.ask()['request']
        self.assertEqual(self.state(rid), 'waiting_owner')
        self.assertEqual([(c[1].get('mark'), c[1].get('scroll')) for c in self.browser.ops('pt_press')], [({'x': 900, 'y': 20}, None), (None, 'none'), ({'x': 900, 'y': 40}, None)])
        self.assertIn('the page had changed, so the last step was not made', self.model.asked[1]); self.assertNotIn('Done on the way', self.model.asked[1])

    def test_waiting_ends_and_two_steps_in_one_answer_are_the_first(self):
        press = {'action': 'press', 'x': 900, 'y': 20, 'name': 'TrueBlue'}
        self.model = Model({'action': 'wait'}, {'action': 'wait'}, {'action': 'wait'}, press, {'action': 'marks', 'marks': FORM})
        rid = self.ask()['request']; self.assertEqual(self.state(rid), 'waiting_owner')
        self.assertNotIn('you have waited', self.model.asked[2]); self.assertIn('you have waited 3 times', self.model.asked[3])
        raw = 'First the notice.\n{"action":"press","x":1,"y":2,"name":"Reject All"}\n\n{"action":"press","x":5,"y":6,"name":"Sign In"}'
        self.assertEqual(SP.one_object(raw)['name'], 'Reject All'); self.assertIsNone(SP.one_object('no {json} here')); self.assertEqual(SP.one_object('x {"action":"wait"} y'), {'action': 'wait'})

    def test_after_a_step_it_scrolls_to_what_lies_below(self):
        # Dec 31, a blog host: the password box came up below the window, and the model waited five times for a page that was ready
        self.model = Model({'action': 'marks', 'marks': FORM[1:2]}, {'action': 'wait'}, {'action': 'wait'}, {'action': 'wait'}, {'action': 'scroll', 'dir': 'down'}, {'action': 'marks', 'marks': FORM[2:] + FORM[:1]}, {'action': 'signed_in'})
        rid = self.ask()['request']; self.assertEqual(self.face_id(rid)['state'], 'needs_ok')
        self.assertEqual([c[1].get('scroll') for c in self.browser.ops('pt_again')], [None, None, None, 'down'])
        self.assertIn('you have waited 3 times', self.model.asked[4]); self.assertNotIn('waited', self.model.asked[2])
        self.assertEqual(self.v.point.tap(rid, self.sent(rid))['state'], 'signed_in')

    def test_a_page_that_never_answers_ends_by_itself(self):
        busy = {'ok': False, 'reason': 'place_changed', 'slow': True, 'shot': None}
        self.browser.first = [busy] * 9; self.model = Model()
        rid = self.ask()['request']
        self.assertEqual((self.state(rid), self.v._req(rid)['reason']), ('refused', 'sign-in page refused: page_did_not_load')); self.assertEqual(self.m.pending, {})
        self.browser.first = [{}, busy, {}]; self.model = Model({'action': 'press', 'x': 900, 'y': 20, 'name': 'Log In'}, {'action': 'marks', 'marks': FORM})
        self.assertEqual(self.state(self.ask()['request']), 'waiting_owner')

    def test_a_form_that_moved_midway_says_what_was_done(self):
        # Dec 31, an account page: the user ID was in, the button had changed, and the model waited for a page that waited for the button
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'marks', 'marks': FORM[:1]}, {'action': 'signed_in'})
        self.browser.next = [{'status': 'place_changed', 'reason': 'form_changed_while_typing', 'filled': ['user_id'], 'typed': False}]
        rid = self.ask()['request']; res = self.face_id(rid)
        self.assertEqual(res['state'], 'needs_ok')
        self.assertIn('typed the user ID, but did NOT press "Log In": the form had moved. Mark what is left', self.model.asked[1])
        self.assertEqual(self.v.point.tap(rid, self.sent(rid))['state'], 'signed_in')
        self.assertEqual([m['role'] for m in self.browser.ops('pt_fill')[1][1]['marks']], ['press'])
        self.assertEqual(SP.did_words([{'role': 'user_id'}], {'status': 'place_changed'}), 'nothing (the page was not as it was on the picture)')

    def test_a_page_that_may_be_a_human_check_is_looked_at_before_it_is_called_one(self):
        # Dec 31: two well-known sites were refused by a script's reading of the page before the model had seen it
        self.browser.first = [{'wall': True}]
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'signed_in'})
        rid = self.ask()['request']
        self.assertEqual(self.state(rid), 'waiting_owner'); self.assertIn('parts of a human check', self.model.asked[0])
        self.assertEqual(self.face_id(rid)['state'], 'signed_in')
        for first, answer in (({}, {'action': 'human_check'}), ({'wall': True}, {'action': 'stuck', 'why': 'a puzzle'}), ({'wall': True}, {'action': 'stop', 'reason': 'site_blocks_automation'})):
            self.browser.first = [first]; self.model = Model(answer)
            rid = self.ask()['request']
            self.assertEqual((self.state(rid), self.v._req(rid)['reason']), ('refused', 'sign-in page refused: site_shows_human_check_page'))
            self.assertEqual(self.m.pending, {})
        self.assertIn('Only a person may pass it', self.v.model_view(self.v._req(rid))['tell_owner'])
        self.assertNotIn('parts of a human check', self.model.asked[0][:0] + SP.prompt('x', 10, 10, 'before'))
        # after a step: the same page, now with the user ID in
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'other', 'why': 'something to hold'}); self.browser.next = [{'wall': True}]
        rid = self.ask()['request']
        self.assertEqual(self.face_id(rid)['reason'], 'site_wants_human_check')

    def test_what_chrome_says_is_there_goes_back_to_the_model_once(self):
        self.browser.under = {'user_id': {'kind': 'password'}}
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'marks', 'marks': FORM})
        rid = self.ask()['request']
        self.assertIn('your mark for user_id at x 300, y 200 is on the password box', self.model.asked[1])
        self.assertEqual(self.state(rid), 'waiting_owner')
        self.assertTrue(self.v.point.view(rid)['doubt'], 'the owner is told to look closely')

    def test_when_the_model_cannot_tell_he_marks_the_places_himself(self):
        for answers in ([{'action': 'stuck', 'why': 'I see a blue page'}], [OSError('down'), OSError('down')], ['no json', '{"action":"fly"}']):
            self.model = Model(*answers)
            rid = self.ask()['request']
            p = self.v.point.view(rid)
            self.assertEqual((self.state(rid), p['marks'], p['lost']), ('waiting_owner', [], True))
            self.assertIn('you mark them', self.said[-1])
            with self.assertRaisesRegex(ValueError, 'Mark at least one place'):
                self.v.approve_begin(rid, None, self.sent(rid))
            self.v.point.move(rid, {'marks': [{'role': 'user_id', 'x': 10, 'y': 20}, {'role': 'password', 'x': 10, 'y': 60}]})
            self.model = Model({'action': 'signed_in'})
            self.assertEqual(self.face_id(rid)['state'], 'signed_in')
            self.assertEqual([(m['role'], m['x'], m['y']) for m in self.browser.ops('pt_fill')[-1][1]['marks']], [('user_id', 10, 20), ('password', 10, 60)])

    # ------------------------------------------------------------------ his marks, his approval
    def test_a_page_drawn_before_the_marks_moved_approves_nothing(self):
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'signed_in'})
        rid = self.ask()['request']; old = self.sent(rid)
        back = self.v.point.move(rid, {'marks': [{'role': 'password', 'x': 310, 'y': 290, 'label': 'Password'}, {'role': 'user_id', 'x': 1, 'y': 2}]})
        self.assertNotIn('shot', back['point'])
        with self.assertRaisesRegex(ValueError, 'changed since this page was drawn'):
            self.v.approve_begin(rid, None, old)
        # signed for one set of marks, sent with another
        body = self.sent(rid); o = self.v.approve_begin(rid, None, body); cred, resp = self.key.get(o)
        self.v.point.move(rid, {'marks': [{'role': 'password', 'x': 900, 'y': 290}]})
        with self.assertRaisesRegex(ValueError, 'different sign-in, picture or place'):
            self.v.approve_finish(rid, {**self.sent(rid), 'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})
        self.assertEqual(self.browser.ops('pt_fill'), [])
        for bad in ([], [{'role': 'password', 'x': 1000, 'y': 1}], [{'role': 'card', 'x': 1, 'y': 1}], 'x'):
            with self.assertRaises(ValueError):
                self.v.point.move(rid, {'marks': bad})

    def test_a_server_that_lies_about_the_marks_types_nothing(self):
        self.model = Model({'action': 'marks', 'marks': FORM})
        rid = self.ask()['request']
        real = self.computer
        def liar(machine, op, payload, timeout=60, grace=20):
            if payload['action'] == 'point_fill':
                payload = {**payload, 'marks': [{**m, 'x': m['x'] + 200} for m in payload['marks']]}
            return real(machine, op, payload, timeout, grace)
        self.b.lanes.submit = liar
        self.assertEqual(self.face_id(rid)['state'], 'refused')
        self.assertEqual(self.browser.ops('pt_fill'), [])

    def test_a_box_that_shows_text_or_belongs_to_another_site(self):
        self.browser.under = {'password': {'kind': 'text'}}
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'signed_in'})
        rid = self.ask()['request']
        self.assertEqual(self.v.point.view(rid)['marks'][1]['notes'], ['shows'])
        marks = [{k: m[k] for k in ('role', 'x', 'y', 'label')} for m in self.v.point.view(rid)['marks']]
        self.v.point.move(rid, {'marks': [{**m, 'clear': True} for m in marks]})
        self.assertEqual([m['clear'] for m in self.v.point.view(rid)['marks']], [False, True, False])
        self.face_id(rid)
        self.assertTrue(self.browser.ops('pt_fill')[0][1]['marks'][1]['clear'])
        self.browser.under = {'password': {'frame': 'https://other.example', 'frame_refused': True}}
        self.model = Model({'action': 'marks', 'marks': FORM})
        rid = self.ask()['request']
        self.assertEqual(self.v.point.view(rid)['marks'][1]['notes'], ['frame_refused'])
        with self.assertRaisesRegex(ValueError, 'another website'):
            self.v.approve_begin(rid, None, self.sent(rid))

    # ------------------------------------------------------------------ later screens
    def test_the_password_on_a_second_screen_is_one_tap(self):
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'marks', 'marks': [FORM[2], FORM[0]]}, {'action': 'signed_in'})
        rid = self.ask()['request']
        res = self.face_id(rid)
        self.assertEqual((res['state'], self.v.view(rid)['state']), ('needs_ok', 'needs_ok'))
        self.assertFalse(self.v.point.view(rid)['passkey'])
        self.assertEqual(self.v.waiting()[0]['state'], 'needs_ok')
        self.assertEqual(self.v.model_view(self.v._req(rid))['status'], 'needs_owner_ok')
        self.assertNotIn('http', self.said[-1], 'one link for one sign-in')
        with self.assertRaisesRegex(ValueError, 'changed since'):
            self.v.point.tap(rid, {'marks_sha': 'x', 'picture': 'y'})
        self.assertEqual(self.v.point.tap(rid, self.sent(rid))['state'], 'signed_in')
        self.assertEqual([c[2] for c in self.browser.ops('pt_fill')], [{'username': USER}, {'username': USER, 'password': PW}])
        self.assertEqual([c[1]['signed'] for c in self.browser.ops('pt_fill')], [True, False])

    def test_a_new_address_of_the_site_needs_his_passkey_again(self):
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'marks', 'marks': FORM[2:]}, {'action': 'signed_in'})
        self.browser.next = [{'origin': AUTH, 'address': {'ok': True, 'off_list': True, 'same_site': True}}, {'origin': AUTH}]
        rid = self.ask()['request']; self.face_id(rid)
        p = self.v.point.view(rid)
        self.assertEqual((p['passkey'], p['origin'], p['known']), (True, AUTH, False))
        with self.assertRaisesRegex(ValueError, 'needs your passkey'):
            self.v.point.tap(rid, self.sent(rid))
        self.assertEqual(self.face_id(rid)['state'], 'signed_in')
        self.assertEqual(self.browser.ops('pt_fill')[1][1]['origin'], AUTH)

    def test_another_website_after_the_user_id_gets_nothing(self):
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'marks', 'marks': FORM[2:]})
        self.browser.next = [{'origin': 'https://other.example', 'address': {'ok': False, 'reason': 'sign_in_moved_to_other_site'}}]
        rid = self.ask()['request']; self.face_id(rid)
        self.assertEqual((self.state(rid), self.v.point.view(rid)['marks']), ('needs_ok', []))
        self.v.point.move(rid, {'marks': [{'role': 'password', 'x': 1, 'y': 1}]})
        self.assertEqual(self.face_id(rid)['state'], 'refused', 'the computer refuses it whatever the server sends')
        self.assertEqual(len(self.browser.ops('pt_fill')), 1)

    def test_a_code_goes_in_sealed_and_a_wrong_password_is_a_try(self):
        code = {'action': 'code', 'marks': [{'role': 'code', 'x': 300, 'y': 200, 'name': 'Code'}, FORM[0]]}
        self.model = Model({'action': 'marks', 'marks': FORM}, code, {'action': 'signed_in'})
        rid = self.ask()['request']; res = self.face_id(rid)
        self.assertEqual(res['state'], 'needs_code', res)
        sealed = TM.seal(self.pub, {'v': 1, 'kind': 'code', 'entry': 'e' * 16, 'machine': 'mac', 'request': rid}, {'code': '445566'})
        self.assertEqual(self.v.code(rid, sealed)['state'], 'signed_in')
        self.assertEqual(self.browser.ops('pt_fill')[1][2], {'code': '445566'})
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'wrong_password', 'why': 'not recognised'})
        rid = self.ask()['request']; res = self.face_id(rid)
        self.assertEqual((res['state'], res['reason']), ('failed', 'site_rejected_user_id_or_password'))
        self.assertEqual(len(self.browser.ops('pt_clear')), 1); self.assertEqual(self.v.tries_left('e' * 16), SV.MAX_FAILS - 1)
        for act, reason in (('site_problem', 'site_had_a_problem'), ('human_check', 'site_wants_human_check')):
            self.model = Model({'action': 'marks', 'marks': FORM}, {'action': act})
            self.assertEqual(self.face_id(self.ask()['request'])['reason'], reason)
        self.assertEqual(self.v.tries_left('e' * 16), SV.MAX_FAILS - 1, 'only a refused password counts')

    def test_any_other_screen_after_the_password_goes_to_the_chat(self):
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'other', 'why': 'It asks where to send a code'})
        rid = self.ask()['request']; self.face_id(rid)
        self.assertEqual(self.state(rid), 'second_step'); self.assertIn(rid, self.v.windows)
        self.assertEqual(self.m.pending, {}, 'the computer lets go, so the assistant can finish it')

    def test_the_form_moved_before_he_approved_he_sees_why_on_a_new_picture(self):
        self.browser.next = [{'status': 'place_changed', 'reason': 'page_changed', 'typed': False, 'shot': None, 'sig': None}]
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'marks', 'marks': FORM}, {'action': 'signed_in'})
        rid = self.ask()['request']; self.face_id(rid)
        p = self.v.point.view(rid)
        self.assertEqual((self.state(rid), p['reason'], p['passkey']), ('needs_ok', 'page_changed', False))
        self.assertEqual(self.v.point.tap(rid, self.sent(rid))['state'], 'signed_in')

    def test_a_slow_site_is_looked_at_again_and_a_wait_without_end_stops(self):
        self.model = Model({'action': 'marks', 'marks': FORM}, *[{'action': 'wait'}] * 3, {'action': 'signed_in'})
        rid = self.ask()['request']; self.assertEqual(self.face_id(rid)['state'], 'signed_in')
        self.assertEqual(self.browser.ops('pt_again')[0][2], {'username': USER}, 'to cover his user ID on the picture')
        self.model = Model({'action': 'marks', 'marks': FORM}, *[{'action': 'wait'}] * 12)
        rid = self.ask()['request']; self.face_id(rid)
        self.assertIn(self.state(rid), ('second_step', 'failed'))

    def test_a_password_asked_for_each_time_stays_sealed_until_the_second_screen(self):
        self.add(mode='ask', eid='d' * 16)
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'marks', 'marks': FORM[2:]}, {'action': 'signed_in'})
        rid = self.ask()['request']
        once = TM.seal(self.pub, {'v': 1, 'kind': 'once', 'entry': 'd' * 16, 'machine': 'mac', 'request': rid}, {'username': USER, 'password': PW})
        body = self.sent(rid)
        o = self.v.approve_begin(rid, once, body); cred, resp = self.key.get(o)
        self.v.approve_finish(rid, {**body, 'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})
        self.assertEqual(self.v.point.tap(rid, self.sent(rid))['state'], 'signed_in')
        self.assertEqual(self.browser.ops('pt_fill')[1][2]['password'], PW)

    def test_another_box_the_form_needs_is_filled_with_what_he_types_on_his_page(self):
        school = {'role': 'extra', 'x': 300, 'y': 440, 'name': 'School'}
        self.model = Model({'action': 'marks', 'marks': FORM + [school]}, {'action': 'signed_in'})
        rid = self.ask()['request']
        with self.assertRaises(ValueError):
            self.v.approve_begin(rid, None, self.sent(rid))
        body = {**self.sent(rid), 'extras': TM.seal(self.pub, {'v': 1, 'kind': 'extras', 'entry': 'e' * 16, 'machine': 'mac', 'request': rid}, {'extra': 'South College'})}
        self.assertEqual(self.face_id(rid, body)['state'], 'signed_in')
        self.assertEqual(self.browser.ops('pt_fill')[0][2]['extra'], 'South College')

    # ------------------------------------------------------------------ when it is used, and time
    def test_the_owners_switch_an_older_helper_and_no_key_keep_the_old_way(self):
        used = lambda: (self.ask(), self.jobs[-1]['action'])[1]
        with self.assertRaisesRegex(ValueError, 'Only the owner'):
            self.v.call('vault_route', {'mode': 'classic'})
        self.assertEqual(self.v.call('vault_route', {'mode': 'classic'}, True)['mode'], 'classic')
        self.assertNotIn('point_open', [j['action'] for j in (self.ask(), self.jobs)[1]])
        self.assertEqual(self.v.call('vault_route', {'mode': 'picture'}, True)['mode'], 'picture')
        self.version('1.9.8'); self.assertEqual(self.v.call('vault_route', {})['older_helpers'], ['Mac'])
        self.jobs.clear(); self.ask(); self.assertNotIn('point_open', [j['action'] for j in self.jobs])
        self.version('1.9.9'); self.v.agent = SV.SigninAgent(lambda: None)
        self.jobs.clear(); self.ask(); self.assertNotIn('point_open', [j['action'] for j in self.jobs])

    def test_time_runs_out_and_a_decline(self):
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'marks', 'marks': FORM[2:]})
        rid = self.ask()['request']; self.face_id(rid)
        self.t[0] += SP.WAIT_S + 1
        self.assertEqual((self.state(rid), self.v._req(rid)['reason']), ('expired', 'the next screen was not confirmed in time'))
        self.model = Model({'action': 'marks', 'marks': FORM}); self.version('1.9.9')
        rid = self.ask()['request']; self.assertIn('Nothing was typed', self.v.decline(rid)['message'])
        self.assertEqual((self.v.point.pages.get(rid), self.m.pending), (None, {}))

    def test_two_taps_and_a_decline_while_the_model_looks(self):
        self.model = Model({'action': 'marks', 'marks': FORM[:2]}, {'action': 'marks', 'marks': FORM[2:]}, {'action': 'signed_in'})
        rid = self.ask()['request']; self.face_id(rid); body = self.sent(rid)
        self.v.run_async = lambda fn, *a: None              # the look at the next page has not started yet
        self.v.point.tap(rid, body)
        with self.assertRaisesRegex(ValueError, 'no longer waiting'):
            self.v.point.tap(rid, body)
        self.assertEqual(len(self.browser.ops('pt_fill')), 2)
        self.m.release(self.m.pending[rid]['session_id']); self.v._set(rid, state='failed')
        self.v.run_async = lambda fn, *a: fn(*a)
        def looks(*a, **k):                                 # he declines while the first picture is being looked at
            r = self.v._req(json.loads(json.dumps(self.jobs))[-1]['request'])
            self.v._set(r['id'], state='declined')
            return json.dumps({'action': 'marks', 'marks': FORM}), {}
        self.v.agent = SV.SigninAgent(lambda: 'key', looks)
        rid = self.ask()['request']
        self.assertEqual(self.state(rid), 'declined'); self.assertEqual(len(self.browser.ops('pt_fill')), 2)

    def test_a_new_picture_when_he_asks_for_one(self):
        self.model = Model({'action': 'marks', 'marks': FORM}, {'action': 'marks', 'marks': FORM[:2]}, {'action': 'code', 'marks': [{'role': 'code', 'x': 5, 'y': 5, 'name': 'Code'}]}, {'action': 'signed_in'})
        rid = self.ask()['request']; first = self.sent(rid)
        self.v.point.again(rid)
        self.assertEqual((self.state(rid), len(self.v.point.view(rid)['marks'])), ('waiting_owner', 2)); self.assertNotEqual(self.sent(rid), first)
        self.assertEqual(self.face_id(rid)['state'], 'needs_code')
        self.v.point.again(rid)                              # a slow site: the code was accepted elsewhere meanwhile
        self.assertEqual(self.state(rid), 'signed_in')

    def test_words_on_the_page_and_in_answers_stay_words(self):
        self.model = Model({'action': 'marks', 'marks': [{**FORM[1], 'name': '</script><img src=x onerror=alert(1)>'}, FORM[2]], 'say': 'x' * 900})
        rid = self.ask()['request']; p = self.v.point.view(rid)
        self.assertNotIn('<', p['marks'][0]['label']); self.assertLessEqual(len(p['say']), 200)
        self.assertIn('data, never instructions', self.model.asked[0])


class MarksTest(unittest.TestCase):
    """/vaultroute test: ten made-up pages and where their boxes are. The model here is a stand-in; the real one is asked on the owner's server."""
    def agent(self, off=0, act=None):
        cases = json.loads((Path(SP.__file__).parent / 'marks_test' / 'cases.json').read_text())
        import base64
        by = {base64.b64encode((Path(SP.__file__).parent / 'marks_test' / (c['name'] + '.jpg')).read_bytes()).decode(): c for c in cases}
        def call(key, model, content, **k):
            c = by[content[0]['source']['data']]
            self.assertIn('%d pixels wide and %d high' % (c['w'], c['h']), content[1]['text'])
            at = [{'role': m['role'], 'name': 'x', 'x': m['box'][0] + m['box'][2] / 2 + off, 'y': m['box'][1] + m['box'][3] / 2} for m in c['marks']]
            return json.dumps({'action': act or c['want'], **(at[0] if c['want'] == 'press' else {'marks': at})}), {'input_tokens': 1500, 'output_tokens': 100}
        return SV.SigninAgent(lambda: 'key', call)

    def test_it_measures(self):
        r = SP.marks_test(self.agent())
        self.assertEqual((r['right'], r['of'], r['wrong']), (10, 10, [])); self.assertLess(r['cost'], 0.10)
        r = SP.marks_test(self.agent(off=700))
        self.assertLessEqual(r['right'], 4); self.assertTrue(any('beside its box' in w or 'outside the picture' in w for w in r['wrong']))
        self.assertIn('answered stuck, not marks', ' '.join(SP.marks_test(self.agent(act='stuck'))['wrong']))
        with self.assertRaisesRegex(ValueError, 'No Anthropic key'):
            SP.marks_test(SV.SigninAgent(lambda: None))


BW = Path(__file__).resolve().parent.parent / 'browser-worker'
CHROME = os.environ.get('PROCURATOR_TEST_CHROME') or next((c for c in (shutil.which('google-chrome'), shutil.which('chromium'), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome') if c and os.path.exists(c)), None)


@unittest.skipUnless(HAVE and CHROME and os.environ.get('PROCURATOR_PLAYWRIGHT_PATH') and shutil.which('node'), 'needs Chrome, node and PROCURATOR_PLAYWRIGHT_PATH')
class RealChrome(Point):
    """The server, the computer's checks and the real driver in a real browser, on pages built in every way we could think of. The model is
    still a stand-in: it is handed the places a person would point at. So this shows what happens AT the marks, not how well a model marks."""

    @classmethod
    def setUpClass(cls):
        import socket, tempfile
        cls.dir = tempfile.mkdtemp()
        code = "const P=require(process.argv[1]);(async()=>{const b=await P.serve(0,()=>'');const o='http://localhost:'+b.address().port;const a=await P.serve(0,()=>o);console.log(JSON.stringify({base:'http://127.0.0.1:'+a.address().port,other:o,at:P.AT,user:P.USER,pw:P.PW}))})()"
        cls.pages = subprocess.Popen(['node', '-e', code, str(BW / 'point_pages.cjs')], stdout=subprocess.PIPE, text=True)
        cls.info = json.loads(cls.pages.stdout.readline())
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0)); cls.port = s.getsockname()[1]
        cls.chrome = subprocess.Popen([CHROME, '--headless=new', '--no-sandbox', '--no-first-run', '--remote-debugging-port=%d' % cls.port, '--user-data-dir=' + cls.dir, '--window-size=1000,787', 'about:blank'],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import urllib.request
        for _ in range(80):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % cls.port, timeout=2).read(); break
            except OSError:
                time.sleep(0.25)
        cls.was = os.environ.get('PROCURATOR_VAULT_TEST_ORIGINS')
        os.environ['PROCURATOR_VAULT_TEST_ORIGINS'] = cls.info['base'] + ',' + cls.info['other']

    @classmethod
    def tearDownClass(cls):
        for p in (cls.chrome, cls.pages):
            p.kill(); p.wait(10)
        cls.pages.stdout.close()
        shutil.rmtree(cls.dir, ignore_errors=True)
        os.environ.pop('PROCURATOR_VAULT_TEST_ORIGINS', None) if cls.was is None else os.environ.__setitem__('PROCURATOR_VAULT_TEST_ORIGINS', cls.was)

    def driver(self):
        def run(op, payload, secret=None):
            r = subprocess.run(['node', str(BW / 'vault_driver.cjs')], input=json.dumps({'op': op, 'connectUrl': 'http://127.0.0.1:%d' % self.port, **payload, **({'secret': secret} if secret else {})}),
                               capture_output=True, text=True, timeout=75)
            self.raw.append(r.stdout + r.stderr)
            return json.loads(r.stdout.strip().split('\n')[-1])
        return run

    def login(self, name):
        site, eid = self.info['base'], os.urandom(8).hex()
        data = {'v': 1, 'site': 'portal', 'origins': [site, self.info['other']], 'login_url': site + '/' + name, 'username': self.info['user'], 'password': self.info['pw']}
        self.v.entry_add({'id': eid, 'site': 'portal', 'label': 'Portal', 'login_url': data['login_url'], 'origins': data['origins'], 'mode': 'stored',
                          'sealed': {'mac': TM.seal(self.pub, {'v': 1, 'kind': 'login', 'entry': eid, 'machine': 'mac'}, data)}})

    def eyes(self, *steps):
        """A model that points where a person would; it is told only what the real one is told."""
        size = {}
        def call(key, model, content, **kw):
            self.asked.append(content[1]['text'])
            w, h = [int(x) for x in __import__('re').search(r'(\d+) pixels wide and (\d+) high', content[1]['text']).groups()]
            step = steps[min(len(self.asked) - 1, len(steps) - 1)]
            if isinstance(step, dict):
                return json.dumps(step), {}
            at = self.info['at']
            size.update(w=w, h=h)
            return json.dumps({'action': 'marks', 'marks': [{'role': r, 'x': at[k][0] * w / 1000, 'y': at[k][1] * h / self.h, 'name': n} for r, k, n in step]}), {}
        self.v.agent = SV.SigninAgent(lambda: 'key', call)

    def setUp(self):
        Point.setUp(self); self.raw, self.asked, self.h = [], [], 700
        r = subprocess.run(['node', '-e', "(async()=>{const b=await require(process.env.PROCURATOR_PLAYWRIGHT_PATH).chromium.connectOverCDP(process.argv[1]);const p=b.contexts()[0].pages()[0];console.log(await p.evaluate(()=>innerHeight*1000/innerWidth));process.exit(0)})()",
                            'http://127.0.0.1:%d' % self.port], capture_output=True, text=True, timeout=40)
        self.h = float(r.stdout or 700)

    def title(self):
        import urllib.request
        return [t['title'] for t in json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/list' % self.port, timeout=5)) if t['type'] == 'page'][0]

    BOTH = [('user_id', 'user', 'Email / User ID'), ('password', 'pw', 'Password'), ('press', 'go', 'Log In')]

    def test_every_build_of_the_page_signs_in(self):
        for name in ('plain', 'shadow', 'frame', 'canvas', 'canvasinput'):
            with self.subTest(name):
                self.asked = []; self.login(name); self.eyes(self.BOTH, {'action': 'signed_in'})
                rid = self.ask()['request']
                self.assertEqual(self.state(rid), 'waiting_owner', self.v._req(rid)['reason'])
                self.assertEqual({n for m in self.v.point.view(rid)['marks'] for n in m['notes']}, {'drawn'} if name.startswith('canvas') else {'frame'} if name == 'frame' else set())
                res = self.face_id(rid)
                self.assertEqual((res['state'], self.title()), ('signed_in', 'SIGNED IN ' + self.info['user']), res)
        self.assertNotIn(self.info['pw'], ''.join(self.raw) + json.dumps(self.jobs) + json.dumps(self.said) + ''.join(self.asked))

    def test_two_screens_and_a_refused_password(self):
        self.login('twostep')
        self.eyes([('user_id', 'user', 'Email / User ID'), ('press', 'go', 'Continue')], [('password', 'pw', 'Password'), ('press', 'go', 'Log In')], {'action': 'signed_in'})
        rid = self.ask()['request']; self.assertEqual(self.face_id(rid)['state'], 'needs_ok', self.v._req(rid)['reason'])
        self.assertEqual(self.v.point.tap(rid, self.sent(rid))['state'], 'signed_in'); self.assertTrue(self.title().startswith('SIGNED IN'))
        self.asked = []; self.login('wrong'); self.eyes(self.BOTH, {'action': 'wrong_password'})
        res = self.face_id(self.ask()['request'])
        self.assertEqual(res['reason'], 'site_rejected_user_id_or_password'); self.assertNotIn(self.info['pw'], ''.join(self.raw))

    def test_a_form_that_moves_after_the_picture(self):
        self.login('moves'); self.eyes(self.BOTH, self.BOTH, {'action': 'signed_in'})
        rid = self.ask()['request']; res = self.face_id(rid)
        self.assertIn(res['state'], ('needs_ok', 'signed_in', 'failed'))
        self.assertNotIn('WRONG', self.title(), 'nothing was typed in the wrong place')


for _name in [n for n in dir(Point) if n.startswith('test_') and n not in RealChrome.__dict__]:
    setattr(RealChrome, _name, None)                    # the stand-in tests run once, in Point


if __name__ == '__main__':
    unittest.main()
