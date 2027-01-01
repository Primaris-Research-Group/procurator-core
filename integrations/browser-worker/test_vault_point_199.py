"""Vault, machine side, browser worker 1.9.9 (Dec 31, 2026): a sign-in at the places the owner approved on a picture.

What these tests hold, with a stand-in for the driver (the real one, in real Chrome: point_vault.test.cjs):
  * the passkey signs the address, THAT picture and THOSE marks: a moved mark, another picture or another address types nothing;
  * one approval types once; later screens of the same sign-in need no new passkey on an approved address, and end by time and number;
  * an address that is new to the sign-in needs his passkey again, and one of another website is refused;
  * the picture's signature stays on this machine and is never in an answer; a password in no answer either."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'web'))

import test_vault_machine as T  # noqa: E402
import vault_machine as VM  # noqa: E402

SITE, E1, R1, S1, MARK = T.SITE, T.E1, T.R1, T.S1, T.MARK
AUTH = 'https://auth.portal.example.com' if SITE.endswith('example.com') else SITE.replace('://', '://auth.')
OTHER = 'https://other-company.example'
SIG = {'v': 1, 'w': 1000, 'h': 700, 'data': 'c2lnbmF0dXJl'}
MARKS = [{'role': 'user_id', 'x': 300, 'y': 200, 'frame': '', 'label': 'Email', 'clear': False},
         {'role': 'password', 'x': 300, 'y': 280, 'frame': '', 'label': 'Password', 'clear': False},
         {'role': 'press', 'x': 300, 'y': 360, 'frame': '', 'label': 'Log In', 'clear': False}]


class Driver:
    def __init__(self, origin=SITE):
        self.origin, self.calls, self.n, self.next, self.address = origin, [], 0, {}, None

    def pic(self):
        self.n += 1
        return {'shot': 'A' * 400, 'sha': ('%064x' % self.n), 'sig': dict(SIG, n=self.n), 'w': 1000, 'h': 700}

    def __call__(self, op, payload, secret=None):
        self.calls.append((op, payload, secret))
        if op in ('prepare', 'pt_press'):
            return {'ok': True, 'origin': self.origin, **self.pic(), **(self.address or {})}
        if op == 'pt_fill':
            return {'status': 'next', 'typed': 'password' in (secret or {}), 'moved': True, 'origin': self.next.get('origin', self.origin), 'typed_at': {'sig': SIG, 'areas': []},
                    'address': self.next.get('address', {'ok': True}), **self.pic(), **self.next.get('over', {})}
        if op == 'pt_marks':
            return {'ok': True, 'marks': [{'role': m['role'], 'kind': 'text'} for m in payload['marks']]}
        if op == 'pt_again':
            return {'ok': True, 'origin': self.origin, 'address': {'ok': True}, **self.pic()}
        return {'ok': True}

    def ops(self, op):
        return [c for c in self.calls if c[0] == op]


@unittest.skipUnless(T.HAVE, 'cryptography is not installed')
class Point(unittest.TestCase):
    setUp, login = T.Machine.setUp, T.Machine.login

    def open(self, d=None, blob=None, **job):
        self.d = d or Driver()
        self.blob = blob or self.login()
        return self.m.point_open({'request': R1, 'entry': E1, 'session_id': S1, 'sealed': self.blob, **job}, self.d)

    def sign(self, out, marks=MARKS, **change):
        f = {'request': R1, 'entry': E1, 'machine': 'mac', 'origin': out['origin'], 'nonce': out['nonce'], 'expires': out['expires'], 'sealed_sha': VM.sha(self.blob), 'picture_sha': out['sha'], 'marks': VM.clean_marks(marks), **change}
        return T.approve(self.key, VM.challenge_of(VM.point_request(**f)))

    def fill(self, out, marks=MARKS, assertion=None, **job):
        return self.m.point_fill({'request': R1, 'sealed': self.blob, 'marks': marks, 'assertion': assertion or self.sign(out, marks), **job}, self.d)

    def test_the_whole_way(self):
        out = self.open()
        self.assertEqual((out['origin'], out['w'], out['h']), (SITE, 1000, 700))
        self.assertNotIn('sig', out)
        self.assertEqual(self.m.locked(S1), R1)
        self.assertEqual(self.m.point_marks({'request': R1, 'marks': MARKS}, self.d)['marks'][1], {'role': 'password', 'kind': 'text'})
        r = self.fill(out)
        self.assertEqual((r['status'], r['typed'], r['known_address']), ('next', True, True))
        _, payload, secret = self.d.ops('pt_fill')[0]
        self.assertEqual((payload['signed'], payload['origin'], payload['sig']['n'], payload['marks']), (True, SITE, 1, MARKS))
        self.assertEqual(secret, {'username': 'owner@example.com', 'password': MARK})
        self.assertNotIn(MARK, json.dumps(out) + json.dumps(r))
        self.assertNotIn('sig', r); self.assertNotIn('typed_at', r)
        # the next screen, by his tap: the same sealed login, no passkey, never "signed"
        n = self.m.point_next({'request': R1, 'sealed': self.blob, 'marks': [MARKS[2]]}, self.d)
        self.assertEqual(n['status'], 'next')
        _, payload, secret = self.d.ops('pt_fill')[1]
        self.assertEqual((payload['signed'], payload['sig']['n'], secret), (False, 2, {}))
        self.assertTrue(self.m.point_done({'request': R1}, self.d)['ok'])
        self.assertIsNone(self.m.locked(S1)); self.assertEqual(self.m.pending, {}); self.assertEqual(self.d.ops('pt_clear'), [])

    def test_his_passkey_covers_the_picture_the_marks_and_the_address(self):
        moved = [dict(MARKS[0]), dict(MARKS[1], x=700), dict(MARKS[2])]
        clear = [dict(MARKS[0]), dict(MARKS[1], clear=True), dict(MARKS[2])]
        framed = [dict(MARKS[0]), dict(MARKS[1], frame=OTHER), dict(MARKS[2])]
        for sent in (moved, clear, framed, MARKS[:2]):
            out = self.open()
            with self.assertRaises(VM.VaultError):
                self.fill(out, sent, assertion=self.sign(out, MARKS))
            self.assertEqual(self.d.ops('pt_fill'), []); self.assertIsNone(self.m.locked(S1))
        for change in ({'picture_sha': 'f' * 64}, {'origin': OTHER}, {'nonce': 'x' * 43}, {'request': 'b' * 16}):
            out = self.open()
            with self.assertRaises(VM.VaultError):
                self.fill(out, assertion=self.sign(out, **change))
            self.assertEqual(self.d.ops('pt_fill'), [])

    def test_a_press_makes_a_new_picture_and_the_old_approval_is_worth_nothing(self):
        out = self.open(); old = self.sign(out)
        new = self.m.point_press({'request': R1, 'mark': {'x': 5, 'y': 6}, 'label': 'Sign in'}, self.d)
        self.assertNotEqual(new['sha'], out['sha'])
        with self.assertRaises(VM.VaultError):
            self.fill(out, assertion=old)
        self.assertEqual(self.d.ops('pt_fill'), [])

    def test_an_approval_is_used_once_and_in_time(self):
        out = self.open(); a = self.sign(out)
        self.fill(out, assertion=a)
        with self.assertRaisesRegex(VM.VaultError, 'no open sign-in'):
            self.fill(out, assertion=a)
        self.m.release(S1)
        out = self.open(); a = self.sign(out); self.t[0] += VM.POINT_WAIT_S + 1
        with self.assertRaises(VM.VaultError):
            self.fill(out, assertion=a)
        self.assertEqual(self.d.ops('pt_fill'), [])

    def test_later_screens_end_by_number_time_and_the_password_by_two(self):
        self.fill(self.open())
        nxt = lambda marks: self.m.point_next({'request': R1, 'sealed': self.blob, 'marks': marks}, self.d)
        nxt([MARKS[1]])
        with self.assertRaisesRegex(VM.VaultError, 'typed twice'):
            nxt([MARKS[1]])
        self.m.release(S1); self.fill(self.open())
        for _ in range(VM.POINT_STEPS - 1):
            nxt([MARKS[2]])
        with self.assertRaisesRegex(VM.VaultError, 'may not be continued'):
            nxt([MARKS[2]])
        self.fill(self.open())
        self.t[0] += 200; nxt([MARKS[2]]); self.t[0] += 290; nxt([MARKS[2]]); self.t[0] += 290; nxt([MARKS[2]]); self.t[0] += 290
        with self.assertRaises(VM.VaultError):
            nxt([MARKS[2]])

    def test_a_new_address_of_the_same_site_needs_his_passkey_again_and_another_site_is_refused(self):
        out = self.open()
        self.d.next = {'origin': AUTH, 'address': {'ok': True, 'off_list': True, 'same_site': True}}
        r = self.fill(out, MARKS[:1])
        self.assertEqual((r['known_address'], r['may_sign'], r['origin']), (False, True, AUTH))
        job = {'request': R1, 'sealed': self.blob, 'marks': [MARKS[1]]}
        a = self.sign({**r}, [MARKS[1]])
        self.d.next = {}
        n = self.m.point_next({**job, 'assertion': a}, self.d)
        self.assertEqual(self.d.ops('pt_fill')[-1][1]['origin'], AUTH); self.assertTrue(n['typed'])
        for given in (None, 'other'):
            self.m.release(S1); out = self.open(blob=self.blob); self.d.next = {'origin': AUTH, 'address': {'ok': True, 'off_list': True, 'same_site': True}}
            r = self.fill(out, MARKS[:1])
            with self.assertRaisesRegex(VM.VaultError, 'approval|passkey|confirm'):
                self.m.point_next({**job, **({'assertion': self.sign({**r, 'origin': SITE}, [MARKS[1]])} if given else {})}, self.d)
            self.assertEqual(len(self.d.ops('pt_fill')), 1)
        out = self.open(blob=self.blob); self.d.next = {'origin': OTHER, 'address': {'ok': False, 'reason': 'sign_in_moved_to_other_site'}}
        r = self.fill(out, MARKS[:1]); self.assertFalse(r['may_sign'])
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
            self.m.point_next({**job, 'assertion': self.sign({**r}, [MARKS[1]])}, self.d)

    def test_the_first_page_is_on_an_address_of_the_login(self):
        d = Driver(origin=OTHER)
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
            self.open(d)
        d = Driver(origin=OTHER); d.address = {'off_list': True}
        with self.assertRaisesRegex(VM.VaultError, 'wrong_address'):
            self.open(d)
        self.assertEqual(self.m.pending, {})
        d = Driver(origin=AUTH); d.address = {'off_list': True, 'same_site': True}
        out = self.open(d); self.assertTrue(out['off_list'] and out['same_site'])
        self.assertTrue(self.fill(out)['known_address'], 'he signed that address')
        self.m.release(S1); self.m.set_any_address(True)
        d = Driver(origin=OTHER); d.address = {'off_list': True}
        self.assertNotIn('same_site', self.open(d))

    def test_codes_and_other_boxes_come_sealed_for_this_request(self):
        self.fill(self.open())
        aad = lambda kind, rid=R1: {'v': 1, 'kind': kind, 'entry': E1, 'machine': 'mac', 'request': rid}
        code = dict(MARKS[0], role='code')
        job = {'request': R1, 'sealed': self.blob, 'marks': [code, MARKS[2]]}
        self.m.point_next({**job, 'code': T.seal(self.pub, aad('code'), {'code': '123456'})}, self.d)
        self.assertEqual(self.d.ops('pt_fill')[-1][2], {'code': '123456'})
        with self.assertRaisesRegex(VM.VaultError, 'another request'):
            self.m.point_next({**job, 'code': T.seal(self.pub, aad('code', 'c' * 16), {'code': '123456'})}, self.d)
        school = [dict(MARKS[0], role='extra')]
        self.m.point_next({**job, 'marks': school, 'extras': T.seal(self.pub, aad('extras'), {'extra': 'South College'})}, self.d)
        self.assertEqual(self.d.ops('pt_fill')[-1][2], {'extra': 'South College'})
        with self.assertRaises(VM.VaultError):
            self.m.point_next({**job, 'marks': school}, self.d)

    def test_a_page_that_moved_comes_back_as_a_new_picture_and_a_failure_blanks_the_page(self):
        out = self.open(); self.d.next = {'over': {'status': 'place_changed', 'reason': 'page_changed', 'typed': False, 'shot': None, 'sig': None}}
        r = self.fill(out); self.assertEqual((r['status'], r['typed']), ('place_changed', False)); self.assertNotIn('shot', r)
        self.d.next = {}
        a = self.m.point_again({'request': R1, 'sealed': self.blob}, self.d)
        self.assertEqual(a['status'], 'next'); self.assertEqual(self.d.ops('pt_again')[0][2], {'username': 'owner@example.com'})
        self.d.next = {'over': {'status': 'failed', 'reason': 'driver_error', 'typed': True, 'cleared': False, 'shot': None}}
        self.m.point_next({'request': R1, 'sealed': self.blob, 'marks': MARKS}, self.d)
        self.assertEqual(len(self.d.ops('blank')), 1); self.assertIsNone(self.m.locked(S1))

    def test_a_refused_password_leaves_its_box(self):
        self.fill(self.open()); self.m.point_done({'request': R1, 'clear': True}, self.d)
        self.assertEqual(len(self.d.ops('pt_clear')), 1); self.assertIsNone(self.m.locked(S1))

    def test_marks_are_rebuilt_field_by_field(self):
        for bad in ([], [{'role': 'card', 'x': 1, 'y': 1}], [{'role': 'press', 'x': 1.5, 'y': 1}], [{'role': 'press', 'x': -1, 'y': 1}], [{'role': 'press', 'x': 5000, 'y': 1}], [MARKS[0], MARKS[0]],
                    [dict(MARKS[0], frame='javascript:1')], 'x', [dict(MARKS[0], x=True)]):
            with self.assertRaises(VM.VaultError):
                VM.clean_marks(bad)
        self.assertEqual(VM.clean_marks([{'role': 'user_id', 'x': 1, 'y': 2, 'clear': True, 'other': 1, 'label': 'a<b\n' + 'x' * 200}])[0],
                         {'role': 'user_id', 'x': 1, 'y': 2, 'frame': '', 'label': ('a b ' + 'x' * 200)[:80], 'clear': False})

    def test_the_way_in_the_front_page_once_and_a_choice_in_a_list(self):
        self.open()
        self.assertTrue(self.m.point_press({'request': R1, 'home': True}, self.d)['ok'])
        got = self.d.ops('pt_press')[-1][1]
        self.assertEqual((got['home'], got['login_url'].startswith(SITE), 'mark' in got), (True, True, False))
        self.assertEqual(self.m.point_press({'request': R1, 'home': True}, self.d), {'ok': True, 'refused': 'press_home_not_again'})
        self.m.point_press({'request': R1, 'mark': {'x': 5, 'y': 6}, 'label': 'Policy', 'choose': 'Auto'}, self.d)
        self.assertEqual(self.d.ops('pt_press')[-1][1]['choose'], 'Auto')
        class Full:                                                    # the driver's answer about a list it did not set
            def __call__(self, op, payload, secret=None):
                return {'ok': False, 'reason': 'press_target_is_a_list', 'choices': ['Auto', 'Home <b>"x"' + 'y' * 90] + ['c'] * 40}
        out = self.m.point_press({'request': R1, 'mark': {'x': 5, 'y': 6}, 'label': 'Policy'}, Full())
        self.assertEqual((out['refused'], out['choices'][0], len(out['choices']), len(out['choices'][1])), ('press_target_is_a_list', 'Auto', 20, 60))
        self.assertNotRegex(out['choices'][1], '[<>"]')
        with self.assertRaisesRegex(VM.VaultError, 'malformed'):
            self.m.point_press({'request': R1, 'mark': {'x': 5, 'y': 6}, 'choose': 'x' * 81}, self.d)

    def test_presses_on_the_way_are_few(self):
        self.open()
        for _ in range(VM.POINT_PRESSES):
            self.m.point_press({'request': R1, 'scroll': 'down'}, self.d)
        with self.assertRaisesRegex(VM.VaultError, 'too_many_presses'):
            self.m.point_press({'request': R1, 'scroll': 'down'}, self.d)


if __name__ == '__main__':
    unittest.main()
