"""0.45.0: the sign-in vault's droplet side (signin_vault.py) — pairing records, saved logins, requests, limits, what the model
is told. The machine is a stand-in here (its real checks are in browser-worker/test_vault_machine.py; the whole path, with
real browsers, is in browser_tests/test_vault_browser.py). Sealed data in this file is shaped correctly but cannot be opened."""
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

import dashboard
import signin_vault as SV
import test_dashboard as TD
import webauthn as W
from broker import Broker
from test_webauthn import SoftKey

ORIGIN = dashboard.ORIGIN
RP = __import__('urllib.parse').parse.urlsplit(ORIGIN).hostname
SITE = 'https://portal.example.com'
PUB = 'B' * 87                      # stands in for a machine's public key


def blob(entry, machine='mac', kind='login', request=None):
    aad = {'v': 1, 'kind': kind, 'entry': entry, 'machine': machine, **({'request': request} if request else {})}
    return json.dumps({'v': 1, 'eph': 'E' * 87, 'iv': 'I' * 16, 'ct': 'C' * 200, 'aad': aad})


class Vault(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.provider = TD.Provider()
        self.b = Broker(root / 'browser.sqlite3', self.provider)
        TD.seed_state(root / 'state')
        self.dash = dashboard.Dashboard(self.b, root / 'state', str(root / 'dashboard.sqlite3'))
        self.b.dashboard = self.dash
        self.v, self.pk = self.dash.signin_vault, self.dash.passkeys
        # 0.56.1 (Mac deploy, Dec 3): the vault's own threads (the page check after a sign-in, a quiet cancel) could still be
        # writing to the test's folder when it was removed: "Directory not empty" on macOS. They are joined before the folder goes
        # (cleanups run last-in, first-out).
        threads = []
        def run_async(fn, *a):
            t = threading.Thread(target=fn, args=a, daemon=True); threads.append(t); t.start()
        self.v.run_async = run_async
        self.addCleanup(lambda: [t.join(10) for t in threads])
        self.t = [1_800_000_000.0]
        self.v.now = lambda: self.t[0]
        self.b.lanes.now = lambda: self.t[0]
        self.pk.s.now = lambda: self.t[0]
        self.key = SoftKey(origin=ORIGIN, rp=RP)
        o = self.pk.begin_enroll(self.pk.enroll_link())
        self.pk.finish_enroll(o['ceremony'], self.key.create(o), 'phone')
        self.v.publish_owner()
        self.lane = Path(self.b.lanes.root) / 'mac'
        self.lane.mkdir(parents=True, exist_ok=True)
        (self.lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': self.t[0] * 1000, 'version': '1.3.0'}))
        self.jobs, self.answer = [], {}
        self.b.lanes.submit = self.machine
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'open'}

    def machine(self, machine, op, payload, timeout=60, grace=20):
        self.jobs.append(payload)
        a = payload['action']
        if a in self.answer:
            out = self.answer[a]
            if out == 'WITHDRAWN':return '', 'withdrawn'   # the machine never picked the job up
            return (json.dumps(out), 'ok') if out is not None else ('', 'lost')
        if a == 'prepare':
            return json.dumps({'ok': True, 'origin': SITE, 'nonce': 'N' * 43, 'expires': int(self.t[0]) + 180, 'step': 'password', 'mode': 'stored'}), 'ok'
        if a == 'fill':
            return json.dumps({'ok': True, 'status': 'signed_in', 'reason': ''}), 'ok'
        return json.dumps({'ok': True, 'status': 'signed_in'}), 'ok'

    def offer(self, key=PUB):
        (self.lane / 'vault-pair.json').write_text(json.dumps({'machine': 'mac', 'public_key': key, 'at': self.t[0] * 1000}))

    def pair(self, key=PUB):
        self.offer(key)
        o = self.v.pair_begin('mac')
        cred, resp = self.key.get(o)
        return self.v.pair_finish('mac', {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})

    def add(self, site='portal', eid=None, mode='stored', **kw):
        eid = eid or hashlib.sha256(site.encode()).hexdigest()[:16]
        a = {'id': eid, 'site': site, 'label': 'Portal', 'login_url': SITE + '/login', 'origins': [SITE], 'mode': mode,
             'sealed': {'mac': blob(eid, kind='meta' if mode == 'ask' else 'login')}}
        a.update(kw)
        return self.v.entry_add(a)

    def approve(self, rid, key=None):
        o = self.v.approve_begin(rid)
        cred, resp = (key or self.key).get(o)
        return self.v.approve_finish(rid, {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})

    # ------------------------------------------------------------------ pairing
    def test_pairing_needs_an_offer_from_the_machine_and_the_owners_passkey(self):
        owner = json.loads((Path(self.b.lanes.root) / 'vault-owner.json').read_text())
        self.assertEqual(owner['origin'], ORIGIN)
        self.assertEqual([p['cred_id'] for p in owner['passkeys']], [W.b64u(self.key.cred)])
        self.assertNotIn('sign_count', json.dumps(owner))
        with self.assertRaisesRegex(ValueError, 'not waiting to pair'):
            self.v.pair_begin('mac')
        self.offer()
        m = self.v.machines()[0]
        self.assertEqual(m['state'], 'not_paired')
        fp = SV.fingerprint('mac', PUB, ORIGIN, self.pk.public_keys())
        self.assertEqual(m['waiting']['code'], SV.show(fp))
        out = self.pair()
        self.assertEqual(out['code'], SV.show(fp))
        approval = json.loads((self.lane / 'vault-approval.json').read_text())
        self.assertEqual(approval['fingerprint'], fp)
        # what the machine will verify: the assertion's challenge is the hash of the pairing request
        cd = json.loads(W.unb64u(approval['assertion']['response']['clientDataJSON']))
        self.assertEqual(cd['challenge'], W.b64u(hashlib.sha256(SV.pair_request('mac', fp)).digest()))
        self.assertEqual(self.v.machines()[0]['state'], 'paired')
        self.assertNotIn('waiting', self.v.machines()[0])
        self.t[0] += 16 * 60
        self.offer('C' * 87)
        self.t[0] += 16 * 60
        with self.assertRaisesRegex(ValueError, 'not waiting to pair'):
            self.v.pair_begin('mac')

    def test_a_changed_passkey_set_or_a_new_machine_key_is_noticed(self):
        self.pair()
        self.add()
        o = self.pk.begin_enroll(None, {'method': 'passkey'})
        self.pk.finish_enroll(o['ceremony'], SoftKey(origin=ORIGIN, rp=RP).create(o), 'second')
        self.assertEqual(self.v.machines()[0]['state'], 'passkeys_changed', 'the Vault page says: pair again')
        self.assertEqual(self.v.machines()[0]['code'], SV.show(SV.fingerprint('mac', PUB, ORIGIN, self.pk.public_keys()[:1])), 'it still shows the code it was paired with')
        self.pair('D' * 87)                         # the machine pairs again with a NEW key: the old sealed copies are useless
        self.assertEqual(self.v.entries()[0]['machines'], [])
        self.assertIn('change those passwords', self.v.machine_remove('mac')['message'])
        self.assertEqual(self.v.machines()[0]['state'], 'not_paired')
        self.assertFalse((self.lane / 'vault-approval.json').exists())

    # ------------------------------------------------------------------ saved logins
    def test_saving_a_login_checks_addresses_and_seals(self):
        with self.assertRaisesRegex(ValueError, 'Pair a machine first'):
            self.add()
        self.pair()
        for kw, msg in (({'origins': ['http://portal.example.com'], 'login_url': 'http://portal.example.com/login'}, 'https://'),
                        ({'origins': [SITE + '/path']}, 'https://'), ({'login_url': 'https://evil.example/login'}, 'must be on one of'),
                        ({'origins': [SITE, 'https://a.example', 'https://b.example', 'https://c.example']}, 'one to three'),
                        ({'site': 'Bad Name'}, 'short name'), ({'sealed': {}}, 'every paired machine'), ({'sealed': {'mac': blob('f' * 16)}}, 'another login'),
                        ({'sealed': {'mac': blob(hashlib.sha256(b'portal').hexdigest()[:16], kind='meta')}}, 'another login, machine or purpose'),
                        ({'sealed': {'mac': 'not json' * 20}}, 'malformed')):
            with self.subTest(msg):
                with self.assertRaisesRegex(ValueError, msg):
                    self.add(**kw)
        self.assertIn('cannot read it', self.add()['message'])
        self.add(eid='1' * 16, label='Portal again')               # same name: replaced
        e = self.v.entries()
        self.assertEqual([(x['site'], x['label'], x['id']) for x in e], [('portal', 'Portal again', '1' * 16)])
        self.assertIn('your phone will ask', self.add('askme', mode='ask')['message'])
        self.assertEqual(self.v.logins_for_model()['logins'][0], {'site': 'askme', 'label': 'Portal', 'machines': ['mac'], 'kind': 'password', 'asks_phone_for_password': True, 'locked': False, 'tries_left': 3})

    # ------------------------------------------------------------------ 0.51.20: no sign-in blocks a machine for ever
    def test_a_request_the_vault_was_working_on_ends_by_itself_and_a_late_answer_changes_nothing(self):
        """Nov 28 (Best Buy, then Verizon, on the Mac): a request that stalled after the approval stayed open, and every later sign-in
        on that machine was refused ("another sign-in is still pending") through /new and closed browsers."""
        self.pair(); self.add(); self.add(site='shop', label='Shop')
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.v._set(out['request'], state='consulting')            # as left by a step that never came back
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'open'}
        with self.assertRaisesRegex(ValueError, 'in the middle of signing in to "portal" on the Mac.*within \\d+ seconds'):
            self.v.signin({'site': 'shop', 'session_id': 's2'})
        self.t[0] += SV.STALL_S['consulting'] + 1
        new = self.v.signin({'site': 'shop', 'session_id': 's2'})
        self.assertEqual(new['status'], 'waiting_for_owner')
        old = self.v._req(out['request'])
        self.assertEqual((old['state'], old['reason']), ('failed', 'stalled'))
        self.assertIn('did not count as a wrong password', old['message'])
        self.assertIn({'action': 'cancel', 'request': out['request']}, self.jobs)
        self.assertEqual(self.v.tries_left(old['entry']), SV.MAX_FAILS)
        late = self.v._result(out['request'], {'ok': True, 'status': 'signed_in'})
        self.assertEqual(late['state'], 'failed', 'an answer that arrives after the end changes nothing')
        for state in SV.STALL_S:                                    # every working state has a limit
            self.assertIn(state, SV.OPEN)
        self.assertEqual(set(SV.OPEN), set(SV.STALL_S) | set(SV.WAITS))

    def test_a_new_request_replaces_one_that_only_waits_on_the_owner(self):
        self.pair(); self.add(); self.add(site='shop', label='Shop')
        first = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.assertEqual(self.v._req(first['request'])['state'], 'waiting_owner')
        second = self.v.call('signin_vault_request', {'site': 'shop', 'session_id': 's2'})
        self.assertEqual(second['status'], 'waiting_for_owner')
        old = self.v._req(first['request'])
        self.assertEqual((old['state'], old['reason']), ('declined', 'replaced by a newer sign-in request'))
        self.assertIn({'action': 'cancel', 'request': first['request']}, self.jobs)
        with self.assertRaisesRegex(ValueError, 'no longer waiting'):
            self.approve(first['request'])
        self.assertEqual(self.approve(second['request'])['state'], 'signed_in')

    def test_closing_the_browser_ends_its_sign_in(self):
        self.pair(); self.add(); self.add(site='shop', label='Shop')
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.v._set(out['request'], state='filling')
        self.assertEqual(self.v.session_closed('s1'), [out['request']])
        r = self.v._req(out['request'])
        self.assertEqual((r['state'], r['reason']), ('declined', 'its browser was closed'))
        self.assertEqual(self.v.session_closed('s1'), [])
        # and a request whose browser is gone without a word (the machine restarted) does not block the next one either
        again = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's3'})
        self.v._set(again['request'], state='filling')
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'closed' if sid == 's3' else 'open'}
        self.assertEqual(self.v.signin({'site': 'shop', 'session_id': 's4'})['status'], 'waiting_for_owner')
        self.assertEqual(self.v._req(again['request'])['reason'], 'its browser was closed')

    def test_an_error_in_a_step_on_its_own_thread_ends_the_sign_in(self):
        self.pair(); self.add()
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.v._set(out['request'], state='consulting')
        def boom(rid):
            raise RuntimeError('x')
        self.v._guarded(boom, out['request'])
        r = self.v._req(out['request'])
        self.assertEqual((r['state'], r['reason']), ('failed', 'stalled'))

    def test_owner_stop_withdraws_what_waits_on_him_and_the_assistant_never_hears_waiting_after_an_approval(self):
        """0.51.21: /stop ends sign-ins that only wait on the owner; and 'filling' is told to the assistant as signing_in, not
        waiting_for_owner (Nov 28: "still waiting for your approval" after he had approved)."""
        self.pair(); self.add(); self.add(site='shop', label='Shop')
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.b.followups.append({'kind': 'vault', 'ref': out['request'], 'at': 0})
        with self.assertRaisesRegex(ValueError, 'Owner only'):
            self.b.call('owner_stop', {})
        got = self.b.call('owner_stop', {}, privileged=True)
        self.assertEqual((got['vault'], got['followups']), (['Portal'], 1))
        r = self.v._req(out['request'])
        self.assertEqual((r['state'], r['reason']), ('declined', 'stopped by the owner'))
        self.assertEqual(self.b.followups, [])
        self.assertEqual(self.b.call('owner_stop', {}, privileged=True)['vault'], [])
        new = self.v.call('signin_vault_request', {'site': 'shop', 'session_id': 's2'})
        self.v._set(new['request'], state='filling')
        view = self.v.model_view(self.v._req(new['request']))
        self.assertEqual(view['status'], 'signing_in'); self.assertIn('HAS approved', view['note']); self.assertIn('never' if False else 'Do not tell the owner to approve', view['note'])
        self.v._set(new['request'], state='preparing')
        self.assertEqual(self.v.model_view(self.v._req(new['request']))['status'], 'opening_sign_in_page')

    def test_the_assistant_is_told_that_the_owner_may_ask_again(self):
        text = self.v.model_view({'id': 'a' * 16, 'state': 'failed', 'site': 'portal', 'entry': 'x', 'reason': 'no_code_box_after_choice', 'session_id': 's1', 'machine': 'mac'})['note']
        self.assertIn('When the owner asks for the sign-in again, start it', text)
        self.assertNotIn('do not retry more than once', text)

    # ------------------------------------------------------------------ requests
    def test_request_approve_and_what_each_side_is_told(self):
        self.pair(); self.add()
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1', 'reason': 'renew <b>the</b> plan'})
        self.assertEqual((out['status'], out['site']), ('waiting_for_owner', 'portal'))
        self.assertEqual(set(out), {'status', 'request', 'site', 'note', 'tries_left', 'lock_rule', 'session_id', 'browser'})   # 0.51.14: where to continue
        self.assertIn('/assistant/dashboard/vault/approve/' + out['request'], self.provider.messages[-1])
        view = self.v.view(out['request'])
        self.assertEqual((view['origin'], view['machine_label']), (SITE, 'Mac'))
        self.assertNotIn('<', view['task']); self.assertIn('renew', view['task'])
        self.assertEqual(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'], out['request'])
        r = self.approve(out['request'])
        self.assertEqual(r['state'], 'signed_in')
        fill = self.jobs[-1]
        self.assertEqual(set(fill), {'action', 'request', 'sealed', 'assertion'})
        cd = json.loads(W.unb64u(fill['assertion']['response']['clientDataJSON']))
        req = SV.fill_request(out['request'], self.v.entries()[0]['id'], 'mac', SITE, 'N' * 43, int(self.t[0]) + 180, SV.sha(fill['sealed']))
        self.assertEqual(cd['challenge'], W.b64u(hashlib.sha256(req).digest()), 'the passkey signed the exact request the machine will rebuild')
        self.assertEqual(self.v.signin({'request': out['request']})['status'], 'signed_in')
        with self.assertRaisesRegex(ValueError, 'no longer waiting'):
            self.approve(out['request'])
        events = [a['event'] for a in self.v.audit()]
        self.assertEqual(events[:3], ['signed_in', 'approved', 'requested'])
        self.assertNotIn('NNNN', json.dumps(self.v.audit()))

    def test_a_request_the_machine_never_received_is_not_called_an_unanswered_one(self):
        # 0.56.1 (fix list F2, Dec 2): "the page checks didn't complete" was said for a request the Mac never received.
        self.pair(); self.add()
        self.answer = {'prepare': 'WITHDRAWN'}
        r = self.v.signin({'site': 'portal', 'session_id': 's1'})['reason']
        self.assertIn('never received the request', r); self.assertIn('nothing was opened or typed there', r); self.assertNotIn('did not answer', r)
        self.answer = {'prepare': None}
        r = self.v.signin({'site': 'portal', 'session_id': 's1'})['reason']
        self.assertIn('took the request but did not answer in time', r); self.assertIn('check the site before trying again', r)

    def test_refusals_expiry_decline_and_the_cloud_browser(self):
        self.pair(); self.add()
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: wrong_address'}}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual((out['status'], out['reason']), ('refused', 'sign-in page refused: wrong_address'))
        self.answer = {'prepare': None}
        self.assertIn('did not answer', self.v.signin({'site': 'portal', 'session_id': 's1'})['reason'])
        self.answer = {'prepare': {'ok': True, 'origin': 'https://evil.example', 'nonce': 'N' * 43, 'expires': int(self.t[0]) + 180}}
        self.assertIn('not on this login', self.v.signin({'site': 'portal', 'session_id': 's1'})['reason'])
        self.assertEqual(self.jobs[-1]['action'], 'cancel')
        self.answer = {}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.t[0] += 181
        self.assertEqual(self.v.signin({'request': out['request']})['status'], 'expired')
        with self.assertRaisesRegex(ValueError, 'no longer waiting'):
            self.v.approve_begin(out['request'])
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual(self.v.decline(out['request'])['state'], 'declined')
        self.assertEqual(self.jobs[-1], {'action': 'cancel', 'request': out['request']})
        with self.assertRaisesRegex(ValueError, 'Too many sign-in requests'):
            for _ in range(3):
                self.v.signin({'site': 'portal', 'session_id': 's1'}); self.v.decline(self.v.waiting()[0]['id'])
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'bb-123', 'status': 'open'}
        with self.assertRaisesRegex(ValueError, 'only in a home browser'):
            self.v.signin({'site': 'portal', 'session_id': 's1'})
        with self.assertRaisesRegex(ValueError, 'No saved vault login named "nope"'):
            self.v.signin({'site': 'nope', 'session_id': 's1'})

    def test_only_a_submitted_password_the_site_did_not_accept_counts_toward_the_lock(self):
        # 0.51.3 (Nov 23 test report): driver hiccups before Enter and human checks used to lock a login after three.
        self.pair(); self.add()
        per_hour, SV.PER_HOUR = SV.PER_HOUR, 100                     # many requests in one test hour
        self.addCleanup(setattr, SV, 'PER_HOUR', per_hour)
        for reason in ('not_typed_as_expected', 'driver_error', 'site_wants_human_check', 'driver_error'):
            self.answer = {'fill': {'ok': True, 'status': 'failed', 'reason': reason}}
            out = self.v.signin({'site': 'portal', 'session_id': 's1'})
            r = self.approve(out['request'])
            self.assertEqual(r['state'], 'failed'); self.assertIn('did not count', r['message'])
        e = self.v.entries()[0]
        self.assertEqual((e['fails'], e['locked']), (0, False))
        self.answer = {'fill': {'ok': True, 'status': 'failed', 'reason': 'site_rejected_user_id_or_password'}}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        r = self.approve(out['request'])
        self.assertIn('Tries left before the vault locks this login: 2 of 3', r['message'])
        m = self.v.signin({'request': out['request']})
        self.assertEqual(m['tries_left'], 2); self.assertIn('3 submitted passwords', m['lock_rule'])
        self.assertEqual(self.v.logins_for_model()['logins'][0]['tries_left'], 2)
        for _ in range(2):
            out = self.v.signin({'site': 'portal', 'session_id': 's1'})
            r = self.approve(out['request'])
        self.assertIn('has now locked this login', r['message'])
        self.assertTrue(self.v.entries()[0]['locked']); self.assertEqual(self.v.logins_for_model()['logins'][0]['tries_left'], 0)

    def test_where_the_vault_stopped_on_its_way_to_the_form_is_told_and_an_i_am_human_box_is_flagged_while_waiting(self):
        # 1.6.1 (Nov 23, ALDI): the machine now walks from the saved address to the form; when it stops it names where and why.
        self.pair(); self.add()
        per_hour, SV.PER_HOUR = SV.PER_HOUR, 100
        self.addCleanup(setattr, SV, 'PER_HOUR', per_hour)
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: sign_in_on_other_address https://account.aldi.us'}}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual(out['status'], 'refused')
        self.assertIn('https://account.aldi.us', out['tell_owner']); self.assertIn('Other addresses', out['tell_owner']); self.assertIn('Nothing was typed', out['tell_owner'])
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: sign_in_on_other_address <script>x'}}
        self.assertNotIn('<script', self.v.signin({'site': 'portal', 'session_id': 's1'})['tell_owner'], 'only an address-shaped value is repeated')
        for reason, words in (('site_blocks_automation', 'automated or AI access'), ('already_signed_in', 'already signed in'), ('sign_up_form_only', 'create-account form'),
                              ('no_sign_in_fields', 'no Sign in button')):
            self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: ' + reason}}
            self.assertIn(words, self.v.signin({'site': 'portal', 'session_id': 's1'})['tell_owner'], reason)
        self.answer = {'prepare': {'ok': True, 'origin': SITE, 'nonce': 'N' * 43, 'expires': int(self.t[0]) + 180, 'step': 'check', 'mode': 'stored'}}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual(out['status'], 'waiting_for_owner'); self.assertIn('"I am human"', out['note']); self.assertIn('Mac', out['note'])
        self.assertIn('I am human', self.dash.page_vault_approve(out['request'], None))
        self.v.decline(out['request'])
        for reason in ('site_wants_human_check', 'submit_never_enabled'):
            self.answer = {'prepare': self.answer.get('prepare'), 'fill': {'ok': True, 'status': 'failed', 'reason': reason}}
            r = self.approve(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'])
            self.assertIn('did not count', r['message']); self.assertIn('does not count as a try', r['message'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)

    def test_a_whole_page_human_check_is_explained_and_never_counts_as_a_try(self):
        # 0.51.8 (worker 1.7.2; Walmart, Nov 25): before the form (prepare), after the user ID (refused) and after the password (failed).
        self.pair(); self.add()
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: site_shows_human_check_page'}}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual((out['status'], out['reason']), ('refused', 'sign-in page refused: site_shows_human_check_page'))
        for words in ('human check over the whole page', 'never presses, holds or solves', 'on your Mac', 'ask for the sign-in again'):
            self.assertIn(words, out['tell_owner'])
        for status in ('refused', 'failed'):
            self.answer = {'fill': {'ok': True, 'status': status, 'reason': 'site_shows_human_check_page'}}
            req = self.v.signin({'site': 'portal', 'session_id': 's1'})['request']
            r = self.approve(req)
            self.assertEqual(r['state'], status); self.assertIn('human check over the whole page', r['message'])
            view = self.v.signin({'request': req})
            self.assertNotIn('about:blank', view['note'], 'the check page is left open, not blanked')
        self.assertEqual(self.v.entries()[0]['fails'], 0)

    def test_a_covered_or_hidden_sign_in_box_is_explained_and_never_counts_as_a_try(self):
        # 0.51.9 (worker 1.7.3, Nov 25): a notice over the sign-in boxes (before any approval), and a box that could not be seen at the last look.
        self.pair(); self.add()
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: sign_in_box_covered'}}
        out = self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual((out['status'], out['reason']), ('refused', 'sign-in page refused: sign_in_box_covered'))
        for words in ('lies over its sign-in boxes', 'never "accept"', 'on your Mac', 'does not count as a try'):
            self.assertIn(words, out['tell_owner'])
        for status in ('refused', 'failed'):
            self.answer = {'fill': {'ok': True, 'status': status, 'reason': 'sign_in_box_hidden'}}
            r = self.approve(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'])
            self.assertEqual(r['state'], status); self.assertIn('not where a person could see and click it', r['message'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)

    def test_a_site_error_a_redrawn_form_or_another_screen_is_explained_and_never_counts_as_a_try(self):
        # 0.51.10 (worker 1.7.4, Nov 26): "Something went wrong", a form drawn again while typing, a screen after the password.
        self.pair(); self.add()
        for reason, words in (('site_had_a_problem', 'does not say the user ID or password is wrong'),
                              ('form_changed_while_typing', 'redrew its sign-in form'),
                              # 0.53.3: the "another screen" stops are no longer failures: the assistant and the owner finish them (SecondStep below)
                              ('no_phone_approval', 'not approved within 40 seconds')):
            self.answer = {'fill': {'ok': True, 'status': 'failed', 'reason': reason}}
            r = self.approve(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'])
            self.assertEqual(r['state'], 'failed'); self.assertIn(words, r['message'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)
        self.assertFalse(self.v.entries()[0]['locked'])

    def test_an_email_approval_and_a_human_check_after_the_password_are_explained_and_never_count_as_a_try(self):
        # 0.51.12 (worker 1.7.5, Nov 26): "New login location, check your email"; a puzzle over the form after Log in.
        self.pair(); self.add()
        for reason, words, never in (('site_wants_email_approval', 'sent you an e-mail to approve it', 'wrong'),
                                     ('site_wants_human_check', 'a picture puzzle or a slider', 'Nothing was sent')):
            self.answer = {'fill': {'ok': True, 'status': 'failed', 'reason': reason}}
            r = self.approve(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'])
            self.assertEqual(r['state'], 'failed'); self.assertIn(words, r['message']); self.assertNotIn(never, r['message'])
            self.assertIn('does not count as a try', r['message'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)

    def test_a_failed_sign_in_tells_the_assistant_the_blank_tab_is_on_purpose(self):
        # 0.51.8 (Walmart, Nov 25): the cleared tab was reported to the owner as "moved outside Walmart's site".
        self.pair(); self.add()
        self.answer = {'fill': {'ok': True, 'status': 'failed', 'reason': 'driver_error'}}
        req = self.v.signin({'site': 'portal', 'session_id': 's1'})['request']
        self.approve(req)
        note = self.v.signin({'request': req})['note']
        self.assertIn('about:blank', note); self.assertIn('on purpose', note); self.assertIn('not another website', note)

    def _opens(self):
        """Stands in for the broker's open: records what the vault asked for and hands back a home browser on the Mac."""
        opened, real = [], self.b.call
        def call(action, args, privileged=False):
            if action == 'open':
                opened.append(dict(args)); return {'id': 'cd' * 8}
            return real(action, args, privileged)
        self.b.call = call
        def session(sid):
            if sid != 'cd' * 8:
                raise ValueError('Unknown browser session.')
            return {'id': sid, 'provider_id': 'home:mac:' + 'cd' * 8, 'status': 'open', 'origin': SITE}
        self.b.session = session
        return opened

    def test_with_no_browser_open_the_vault_opens_the_sign_in_page_itself(self):
        # 0.51.14 (Nov 27, Lakeview MyChart on the Mac): the vault needed a browser opened first, and opening the site asked the owner to
        # sign in by hand first; the vault could never start. (0.51.8 had only told the assistant to open one.)
        self.pair(); self.add()
        opened = self._opens()
        r = self.v.signin({'site': 'portal', 'reason': 'read the statement'})
        self.assertEqual([(o['url'], o['browser']) for o in opened], [(SITE + '/login', 'mac')])
        self.assertEqual((r['session_id'], r['browser']), ('cd' * 8, 'mac'), 'the assistant is told which browser to continue in')
        self.assertEqual(r['status'], 'waiting_for_owner')
        self.assertEqual([j['action'] for j in self.jobs][:1], ['prepare'])
        # a stale session_id from an earlier task is not an error any more: the vault opens a fresh page
        opened.clear(); self.v.decline(r['request'])
        r2 = self.v.signin({'site': 'portal', 'session_id': 'ef' * 8})
        self.assertEqual(len(opened), 1); self.assertEqual(r2['session_id'], 'cd' * 8)

    def test_a_home_browser_already_open_on_that_website_is_used(self):
        self.pair(); self.add()
        opened = self._opens()
        self.b.open_browsers = lambda: [{'id': 'cd' * 8, 'status': 'open', 'provider_id': 'home:mac:' + 'cd' * 8}]
        r = self.v.signin({'site': 'portal'})
        self.assertEqual(opened, []); self.assertEqual(r['session_id'], 'cd' * 8)

    def test_a_machine_without_the_login_is_named_with_the_one_fix_and_no_manual_sign_in(self):
        self.pair(); self.add()
        self._opens()
        with self.assertRaises(ValueError) as c:
            self.v.signin({'site': 'portal', 'browser': 'pc'})
        msg = str(c.exception)
        # 0.57.7: a paired computer gets every saved login by itself; an unpaired one is named as that, and there is no "Add to all machines"
        for words in ("not on the owner's PC", 'the PC is not paired with the vault yet', 'it is on their Mac', 'browser=mac', 'Do not offer a manual sign-in'):
            self.assertIn(words, msg)
        self.assertNotIn('homesignin', msg); self.assertNotIn('Add to all machines', msg)
        self.assertEqual(self.jobs, [], 'nothing was sent to a machine')

    def test_an_offline_machine_and_a_cloud_browser_are_explained(self):
        self.pair(); self.add()
        self._opens()
        old = (self.t[0] - 3600) * 1000
        (self.lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': old, 'version': '1.3.0'}))
        with self.assertRaisesRegex(ValueError, 'No machine that holds the vault login "portal" is online.*do not offer a manual sign-in'):
            self.v.signin({'site': 'portal'})
        (self.lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': self.t[0] * 1000, 'version': '1.3.0'}))
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'bb-123', 'status': 'open'}
        with self.assertRaisesRegex(ValueError, 'in the cloud.*without session_id: the vault opens the sign-in page on a home machine itself'):
            self.v.signin({'site': 'portal', 'session_id': 'ab' * 8})

    def test_the_vault_page_says_a_login_is_on_its_way_and_has_no_add_to_all_machines(self):
        # 0.51.14 offered "Add to all machines" per login. 0.57.7: every paired computer gets every saved login by itself, so the page
        # only says where one has not arrived yet; no per-login button, nothing for the owner to do.
        self.pair(); self.add()
        real = self.v.machines
        self.v.machines = lambda: real() + [{'name': 'home', 'label': 'PC', 'state': 'paired', 'online': True, 'worker': '1.7.6', 'code': 'aaaa', 'public_key': PUB}]
        self.dash.vault_can_act = lambda sid: True
        html = self.dash.page_vault('sid')
        self.assertIn('not on PC yet</b> (it is carried there by itself when both computers are on)', html)
        self.assertNotIn('data-vault-refill=', html); self.assertNotIn('Add to all machines</button>', html)

    def test_the_assistant_is_sent_to_the_vault_instead_of_a_manual_sign_in_window(self):
        # 0.51.4 (Nov 23 live test): "log in using my vault credentials" opened the owner's manual window on the same domain.
        self.pair(); self.add()
        self.assertEqual(self.b.vault_login_for('https://www.example.com/x')['site'], 'portal', 'same registrable domain')
        self.assertIsNone(self.b.vault_login_for('https://other.test/'))
        from unittest import mock
        import socket
        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.215.14', 443))]   # no DNS in the test box
        with mock.patch('broker.socket.getaddrinfo', return_value=public), \
                self.assertRaisesRegex(ValueError, 'vault login for this website \\("portal".*web_vault_signin site=portal'):
            self.b.call('home_signin_request', {'site': 'benefits', 'url': 'https://benefits.example.com/login'}, False)

    def test_three_failed_sign_ins_lock_the_login_and_a_stolen_approval_is_bound(self):
        self.pair(); self.add(); self.add('other')
        self.answer = {'fill': {'ok': True, 'status': 'failed', 'reason': 'still_on_sign_in_page'}}
        for i in range(3):
            out = self.v.signin({'site': 'portal', 'session_id': 's1'})
            self.assertEqual(self.approve(out['request'])['state'], 'failed')
        self.assertTrue(self.v.entries()[1]['locked'])
        with self.assertRaisesRegex(ValueError, 'locked after 3 failed'):
            self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.add(eid='2' * 16)                                       # saved again: unlocked
        self.assertFalse(self.v.entries()[1]['locked'])
        # an approval begun for one request cannot finish another
        self.answer = {}
        a = self.v.signin({'site': 'portal', 'session_id': 's1'})
        o = self.v.approve_begin(a['request'])
        cred, resp = self.key.get(o)
        self.v.decline(a['request'])
        b = self.v.signin({'site': 'other', 'session_id': 's1'})
        with self.assertRaisesRegex(ValueError, 'different sign-in'):
            self.v.approve_finish(b['request'], {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})
        self.assertNotIn('fill', [j['action'] for j in self.jobs[-2:]])

    def test_ask_mode_and_codes_carry_only_sealed_data(self):
        self.pair(); self.add('askme', mode='ask')
        eid = self.v.entries()[0]['id']
        out = self.v.signin({'site': 'askme', 'session_id': 's1'})
        with self.assertRaisesRegex(ValueError, 'missing|another'):
            self.v.approve_begin(out['request'])
        with self.assertRaisesRegex(ValueError, 'another request'):
            self.v.approve_begin(out['request'], blob(eid, kind='once', request='f' * 16))
        once = blob(eid, kind='once', request=out['request'])
        self.answer = {'fill': {'ok': True, 'status': 'needs_code'}}
        o = self.v.approve_begin(out['request'], once)
        cred, resp = self.key.get(o)
        r = self.v.approve_finish(out['request'], {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})
        self.assertEqual(r['state'], 'needs_code')
        self.assertEqual(self.jobs[-1]['sealed'], once)
        with self.assertRaisesRegex(ValueError, 'purpose'):
            self.v.code(out['request'], once)
        self.answer = {'code': {'ok': True, 'status': 'signed_in'}}
        self.assertEqual(self.v.code(out['request'], blob(eid, kind='code', request=out['request']))['state'], 'signed_in')

    def test_okta_code_steps_nudge_the_owner_once_and_stops_are_explained(self):
        """0.50.4: a site asking for a code sends one Telegram message with the request link (never a code or a number) and
        gives five minutes; a code the site turned down asks again without a second message; Okta stops get plain words and
        do not count toward the 3-strike lock."""
        self.pair(); self.add('workspace')
        out = self.v.signin({'site': 'workspace', 'session_id': 's1'})
        rid = out['request']
        before = len(self.provider.messages)
        self.answer = {'fill': {'ok': True, 'status': 'needs_code', 'reason': 'okta_code_text'}}
        r = self.approve(rid)
        self.assertEqual(r['state'], 'needs_code')
        self.assertIn('a code by text message', r['message']); self.assertIn('5 minutes', r['message'])
        msgs = self.provider.messages[before:]
        self.assertEqual(len(msgs), 1, msgs)
        self.assertNotIn('/vault/approve/', msgs[0]); self.assertIn('the link above', msgs[0]); self.assertIn('a code by text message', msgs[0])   # 0.51.21: one link per sign-in
        self.assertEqual(self.v._req(rid)['expires'], self.t[0] + 300)
        eid = self.v.entries()[0]['id']
        self.answer = {'code': {'ok': True, 'status': 'needs_code', 'reason': 'code_not_accepted'}}
        r = self.v.code(rid, blob(eid, kind='code', request=rid))
        self.assertEqual(r['state'], 'needs_code'); self.assertIn('did not accept that code', r['message'])
        self.assertEqual(len(self.provider.messages[before:]), 1, 'no second message for a retry')
        self.answer = {'code': {'ok': True, 'status': 'signed_in'}}
        self.assertEqual(self.v.code(rid, blob(eid, kind='code', request=rid))['state'], 'signed_in')
        # stops: explained, not counted
        for reason, words in (('okta_device_app_required', 'FastPass'), ('okta_push_not_supported_yet', 'push'),
                              ('okta_unrecognized_some-new-screen', 'does not handle yet')):
            out = self.v.signin({'site': 'workspace', 'session_id': 's1'})
            self.answer = {'fill': {'ok': True, 'status': 'refused', 'reason': reason}}
            r = self.approve(out['request'])
            self.assertEqual(r['state'], 'refused'); self.assertIn(words, r['message'])
        self.assertEqual(self.v.entries()[0]['fails'], 0)
        self.assertFalse(self.v.entries()[0]['locked'])

    def test_the_site_asks_where_to_send_its_code_and_the_owner_chooses_on_the_phone(self):
        """0.51.17 (Nov 27, Lakeview through MyChart Central; Nov 26, Verizon): after the password the site asks where to send its code.
        Nothing has been sent. The owner gets one Telegram line with the site's own choices and the page link; the assistant is told
        only that the owner chooses; the owner's choice must be one of the site's; then the usual code step."""
        self.pair(); self.add('mychart')
        rid = self.v.signin({'site': 'mychart', 'session_id': 's1'})['request']
        before = len(self.provider.messages)
        ways = [{'id': 'c1', 'kind': 'text', 'label': 'Text to my phone'}, {'id': 'c2', 'kind': 'email', 'label': 'Send to my email'}]
        self.answer = {'fill': {'ok': True, 'status': 'needs_choice', 'reason': 'site_asks_where_to_send_code', 'choices': ways}}
        r = self.approve(rid)
        self.assertEqual(r['state'], 'needs_choice'); self.assertEqual(r['choices'], ways)
        self.assertIn('nothing has been sent', r['message'])
        msgs = self.provider.messages[before:]
        self.assertEqual(len(msgs), 1, msgs)
        self.assertIn('Text to my phone', msgs[0]); self.assertIn('Send to my email', msgs[0]); self.assertNotIn('/vault/approve/', msgs[0]); self.assertIn('the link above', msgs[0])   # 0.51.21
        self.assertEqual(self.v.view(rid)['choices'], ways, 'the approval page shows them')
        mv = self.v.model_view(self.v._req(rid))
        self.assertEqual(mv['status'], 'needs_owner_choice')
        self.assertNotIn('Text to my phone', json.dumps(mv), 'the site\'s words do not reach the assistant')
        self.assertIn('same approval page', mv['note'])
        self.assertEqual(len([w for w in self.v.waiting() if w['id'] == rid]), 1)
        with self.assertRaisesRegex(ValueError, 'not one of the choices'):
            self.v.choose(rid, 'c7')
        self.answer = {'choose': {'ok': True, 'status': 'needs_code', 'reason': 'code_by_email'}}
        r = self.v.choose(rid, 'c2')
        self.assertEqual(self.jobs[-1], {'action': 'choose', 'request': rid, 'choice': 'c2'})
        self.assertEqual(r['state'], 'needs_code')
        with self.assertRaisesRegex(ValueError, 'not waiting for a choice'):
            self.v.choose(rid, 'c1')
        self.v.decline(rid)
        # a choice not made in time ends the request
        rid2 = self.v.signin({'site': 'mychart', 'session_id': 's1'})['request']
        self.assertNotEqual(rid2, rid)
        self.answer = {'fill': {'ok': True, 'status': 'needs_choice', 'reason': 'site_asks_where_to_send_code', 'choices': ways}}
        self.approve(rid2)
        self.t[0] += 301
        self.assertEqual(self.v._req(rid2)['state'], 'expired')

    def test_a_code_screen_the_agent_names_without_a_box_to_type_in_is_not_a_code_screen(self):
        """0.51.17: the sign-in agent called "How would you like to receive the code?" a code screen; the owner was asked for a code
        nobody had sent."""
        self.pair(); self.add('mychart')
        rid = self.v.signin({'site': 'mychart', 'session_id': 's1'})['request']
        self.v._set(rid, state='consulting')
        self.v.agent = type('A', (), {'available': lambda s: True, 'decide': lambda s, *a, **k: {'action': 'needs_code'}})()
        stuck = []
        self.v._stuck = lambda rid_, why, shot, kind: stuck.append(why)
        outline = {'controls': [{'ref': 'e1', 'tag': 'button', 'label': 'Text to my phone'}, {'ref': 'e2', 'tag': 'button', 'label': 'Send to my email'}]}
        self.v._consult(rid, outline, None)
        self.assertNotEqual(self.v._req(rid)['state'], 'needs_code')
        self.assertTrue(stuck and 'how to send its code' in stuck[0], stuck)

    # ------------------------------------------------------------------ through the dashboard and the broker
    def test_dashboard_api_needs_a_passkey_session_and_the_broker_exposes_two_actions(self):
        t = TD.Tests('test_pages_render_and_show_no_secrets')
        t.tmp, t.b, t.dash, t.provider = self.tmp, self.b, self.dash, self.provider
        import threading
        t.server = dashboard.Server(('127.0.0.1', 0), dashboard.handler_for(self.dash))
        threading.Thread(target=t.server.serve_forever, daemon=True).start(); self.addCleanup(t.server.shutdown)
        t.base, t.cookie, t.csrf = 'http://127.0.0.1:%d' % t.server.server_address[1], None, None
        t.login()
        status, page = t.req('/vault')
        self.assertEqual(status, 200); self.assertIn('needs a passkey sign-in', page); self.assertIn('<title>Vault · PROCURATOR</title>', page)
        status, out = t.req('/api/vault')
        self.assertEqual(status, 200); self.assertNotIn('public_key', json.dumps(out))
        for path in ('/api/vault/entries', '/api/vault/pair/begin', '/api/vault/machines/remove'):
            status, out = t.req(path, {'machine': 'mac'})
            self.assertEqual(status, 400); self.assertIn('passkey sign-in', out['error'])
        self.assertEqual(self.b.call('signin_vault_logins', {})['logins'], [])
        with self.assertRaisesRegex(ValueError, 'No saved vault login'):
            self.b.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})

    def test_relay_pairing_commands(self):
        path = Path(__file__).resolve().parent.parent / 'builder' / 'build-relay.py'
        if not path.exists():
            self.skipTest('the relay source is not beside this copy')
        os.environ['PROCURATOR_LANES_DIR'] = str(self.b.lanes.root)
        import time
        self.t[0] = time.time()                       # the relay stamps offers with the real clock
        spec = importlib.util.spec_from_file_location('relay_vault_test', str(path))
        R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
        call = lambda cmd, data=None: R.browser_main(cmd, io.StringIO(json.dumps(data or {})), 'mac')
        first = call('vpair')
        self.assertEqual((first['machine'], first['owner']['origin']), ('mac', ORIGIN))
        with self.assertRaises(R.RelayError):
            call('vpair', {'public_key': 'short'})
        call('vpair', {'public_key': PUB})
        self.assertIsNone(call('vpaired')['approval'])
        self.assertEqual(self.v.machines()[0]['waiting']['code'], SV.show(SV.fingerprint('mac', PUB, ORIGIN, self.pk.public_keys())))
        o = self.v.pair_begin('mac'); cred, resp = self.key.get(o)
        self.v.pair_finish('mac', {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})
        self.assertEqual(call('vpaired')['approval']['fingerprint'], SV.fingerprint('mac', PUB, ORIGIN, self.pk.public_keys()))
        call('vpair', {'public_key': 'C' * 87})
        self.assertIsNone(call('vpaired')['approval'], 'a new offer cancels the old approval')


    # ------------------------------------------------------------------ 0.46.0: site passkeys
    def pk_record(self, entry='d' * 16, site='ubereats', rp='uber.com', login='https://www.ubereats.com/login', machine='mac'):
        return SV.canon({'v': 1, 'kind': 'passkey', 'entry': entry, 'machine': machine, 'site': site, 'label': 'Uber Eats', 'rp_id': rp,
                         'login_url': login, 'cred': 'c' * 64}).decode()

    def pk_offer(self, record):
        (self.lane / 'vault-passkey.json').write_text(json.dumps({'machine': 'mac', 'record': record, 'at': self.t[0] * 1000}))

    def pk_approve(self):
        o = self.v.passkey_add_begin('mac')
        cred, resp = self.key.get(o)
        return self.v.passkey_add_finish('mac', {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})

    def test_a_site_passkey_is_listed_only_after_the_owner_approves_its_record(self):
        self.pair()
        rec = self.pk_record()
        self.assertIsNone(SV.passkey_record_of(rec.replace('"v":1', '"v": 1')), 'only the exact bytes the machine made')
        self.assertIsNone(SV.passkey_record_of(json.dumps({'kind': 'passkey'})))
        self.pk_offer(rec)
        m = self.v.machines()[0]
        self.assertEqual((m['passkey_offer']['code'], m['passkey_offer']['rp_id']), (SV.show(SV.sha(rec)), 'uber.com'))
        o = self.v.passkey_add_begin('mac')
        cd = None
        cred, resp = self.key.get(o)
        cd = json.loads(W.unb64u(resp['clientDataJSON']))
        self.assertEqual(cd['challenge'], W.b64u(hashlib.sha256(SV.passkey_add_request('mac', SV.sha(rec))).digest()))
        self.v.passkey_add_finish('mac', {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})
        e = self.v.entries()[0]
        self.assertEqual((e['site'], e['mode'], e['rp_id'], e['machines'], e['origins']), ('ubereats', 'passkey', 'uber.com', ['mac'], ['https://www.ubereats.com']))
        ap = json.loads((self.lane / 'vault-passkey-approval.json').read_text())
        self.assertEqual(ap['record'], SV.sha(rec))
        self.assertNotIn('passkey_offer', self.v.machines()[0], 'answered offers are not shown again')
        self.assertEqual(self.v.logins_for_model()['logins'][0]['kind'], 'passkey')
        # a sign-in: the record is what goes to the machine, and the page may move to another host of the same site
        self.answer['prepare'] = {'ok': True, 'origin': 'https://auth.uber.com', 'nonce': 'N' * 43, 'expires': int(self.t[0]) + 180, 'step': 'passkey', 'mode': 'passkey'}
        out = self.v.signin({'site': 'ubereats', 'session_id': 's1'})
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertEqual(self.jobs[-1]['sealed'], rec)
        self.assertIn('with its passkey', self.provider.messages[-1])
        self.assertEqual(self.v.view(out['request'])['rp_id'], 'uber.com')
        r = self.approve(out['request'])
        self.assertEqual(r['state'], 'signed_in')
        self.assertEqual(self.jobs[-1]['sealed'], rec)
        # ... but never to a host outside it
        self.answer['prepare'] = dict(self.answer['prepare'], origin='https://uber.com.evil.example')
        out = self.v.signin({'site': 'ubereats', 'session_id': 's1'})
        self.assertEqual(out['status'], 'refused', out)
        self.assertEqual(self.jobs[-1]['action'], 'cancel')

    def test_a_site_passkey_offer_needs_a_paired_machine_and_can_be_declined_and_removed(self):
        self.pk_offer(self.pk_record())
        with self.assertRaisesRegex(ValueError, 'No new passkey login'):
            self.v.passkey_add_begin('mac')
        self.pair()
        self.pk_offer(self.pk_record(machine='pc'))
        with self.assertRaisesRegex(ValueError, 'No new passkey login'):
            self.v.passkey_add_begin('mac')
        self.pk_offer(self.pk_record(login='http://www.ubereats.com/login'))
        with self.assertRaisesRegex(ValueError, 'No new passkey login'):
            self.v.passkey_add_begin('mac')
        self.pk_offer(self.pk_record())
        self.t[0] += SV.PAIR_OFFER_S + 1
        with self.assertRaisesRegex(ValueError, 'No new passkey login'):
            self.v.passkey_add_begin('mac')
        self.pk_offer(self.pk_record())
        self.v.passkey_add_decline('mac')
        self.assertTrue(json.loads((self.lane / 'vault-passkey-approval.json').read_text())['declined'])
        self.assertEqual(self.v.entries(), [])
        self.pk_offer(self.pk_record())
        (self.lane / 'vault-passkey-approval.json').unlink()
        self.pk_approve()
        e = self.v.entries()[0]
        msg = self.v.entry_remove(e['id'])['message']
        self.assertEqual(self.jobs[-1], {'action': 'forget', 'entry': 'd' * 16})
        self.assertIn('The Mac deleted its key', msg)
        self.assertIn("site's security settings", msg)

    def test_relay_passkey_commands(self):
        path = Path(__file__).resolve().parent.parent / 'builder' / 'build-relay.py'
        if not path.exists():
            self.skipTest('the relay source is not beside this copy')
        os.environ['PROCURATOR_LANES_DIR'] = str(self.b.lanes.root)
        import time
        self.t[0] = time.time()
        spec = importlib.util.spec_from_file_location('relay_vault_pk_test', str(path))
        R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
        call = lambda cmd, data=None: R.browser_main(cmd, io.StringIO(json.dumps(data or {})), 'mac')
        self.pair()
        for bad in ('not json' * 10, self.pk_record(machine='pc'), json.dumps({'kind': 'password', 'v': 1, 'machine': 'mac', 'entry': 'd' * 16, 'x': 'y' * 60})):
            with self.assertRaises(R.RelayError):
                call('vpasskey', {'record': bad})
        rec = self.pk_record()
        call('vpasskey', {'record': rec})
        self.assertIsNone(call('vpasskeyed')['approval'])
        self.pk_approve()
        self.assertEqual(call('vpasskeyed')['approval']['record'], SV.sha(rec))
        call('vpasskey', {'record': rec})
        self.assertIsNone(call('vpasskeyed')['approval'], 'a new offer cancels the old answer')



def ctl(ref, tag='button', typ='', label='', **kw):
    c = {'ref': ref, 'stable_id': int(ref[1:]) + 1, 'selector': '#' + ref, 'tag': tag, 'type': typ, 'role': '', 'name': '', 'id': '', 'label': label, 'href': '',
         'form_action': '', 'disabled': False, 'checked': False, 'pressed': None, 'selected': False, 'value': '', 'value_truncated': False, 'options': []}
    c.update(kw)
    return c


VERIFY = SITE + '/account/verifyidentity'


def choose_screen():
    """pet insurance, Nov 30: 'Please verify your identity. Send code via: Text / Email. [Submit]'."""
    return {'url': VERIFY, 'title': 'Customer Portal - Verify Your Identity', 'frame_count': 0, 'form_errors': [],
            'text': 'Please verify your identity\nTo keep your account secure, please choose how you\'d like to receive your verification code\nSend code via:\nText (XXX-XXX-0142)\nEmail (j.......e@example.com)\nSubmit',
            'controls': [ctl('e0', 'a', label='< Log in', href=SITE + '/login'),
                         ctl('e1', 'input', 'radio', 'Text (XXX-XXX-0142)', name='SendVia', checked=True, form_action=VERIFY),
                         ctl('e2', 'input', 'radio', 'Email (j.......e@example.com)', name='SendVia', form_action=VERIFY),
                         ctl('e3', 'button', 'submit', 'Submit', form_action=VERIFY),
                         ctl('e4', 'a', label='Contact', href='https://help.elsewhere.example.org/contact')]}


def code_screen():
    return {'url': SITE + '/account/entercode', 'title': 'Enter your code', 'frame_count': 0, 'form_errors': [], 'text': 'Enter the 6-digit code we sent to XXX-XXX-0142',
            'controls': [ctl('e0', 'input', 'text', 'Verification code', name='VerificationCode', value='[manual entry only]', form_action=SITE + '/account/entercode'),
                         ctl('e1', 'input', 'checkbox', 'Remember this device', form_action=SITE + '/account/entercode'),
                         ctl('e2', 'button', 'submit', 'Verify', form_action=SITE + '/account/entercode'),
                         ctl('e3', 'a', label='Forgot password?', href=SITE + '/forgot'),
                         ctl('e4', 'button', '', 'Continue with Google'),
                         ctl('e5', 'input', 'checkbox', "I'm not a robot"),
                         ctl('e6', 'button', '', 'I agree to the updated terms'),
                         ctl('e7', 'input', 'text', 'Card number', name='cardNumber', form_action=SITE + '/account/entercode')]}


class SecondStep(unittest.TestCase):
    """0.53.3: after the password, the screen a site shows is finished by the assistant with the owner, not by vault code."""
    machine, offer, pair, add, approve = Vault.machine, Vault.offer, Vault.pair, Vault.add, Vault.approve

    def setUp(self):
        Vault.setUp(self)
        import copy
        self.page = choose_screen()
        self.acted = []
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'open', 'origin': SITE, 'url': SITE + '/login', 'practice': False}
        self.b.snapshot = lambda s, *a, **k: copy.deepcopy(self.page)

        def run(s, operation, **kw):
            self.acted.append(kw.get('steps'))
            if self.after is not None:
                self.page = self.after
            return {'ok': True, 'snapshot': copy.deepcopy(self.page)}
        self.after = None
        self.provider.run = run
        self.b.lanes.run = run                    # a home browser's steps go to its machine through the lanes
        self.v.run_async = lambda fn, *a: fn(*a)
        self.pair(); self.add()

    def start(self, reason='another_screen_after_password', status='failed', **more):
        self.answer = {'fill': {'ok': True, 'status': status, 'reason': reason, **more}}
        rid = self.v.signin({'site': 'portal', 'session_id': 's1'})['request']
        return rid, self.approve(rid)

    def step(self, rid, **st):
        return self.v.signin({'request': rid, 'step': st})

    def test_another_screen_after_the_password_goes_to_the_assistant_and_the_owner(self):
        for reason in SV.SECOND_STEP_REASONS:
            self.jobs.clear(); self.provider.messages.clear(); self.t[0] += SV.REOPEN_S + 100      # past the hourly limit, and past picking the last one up again
            rid, r = self.start(reason)
            self.assertEqual(r['state'], 'second_step', reason)
            self.assertIn('finishes it with you in the chat', r['message'])
            self.assertIn({'action': 'cancel', 'request': rid}, self.jobs)                       # the machine lets go of the browser
            self.assertTrue(any('one more screen on your Mac' in m for m in self.provider.messages))
            view = self.v.signin({'request': rid})
            self.assertEqual(view['status'], 'second_step')
            self.assertIn('step {op:"look"}', view['note']); self.assertIn('Never type a password', view['note'])
            self.assertEqual(view['session_id'], 's1'); self.assertEqual(view['second_step']['steps_left'], SV.SECOND_STEP_ACTS)
            self.v.windows.clear()
        self.assertEqual(self.v.entries()[0]['fails'], 0)
        self.assertFalse(self.v.entries()[0]['locked'])

    def test_an_unknown_screen_after_the_password_is_handed_over_and_one_before_it_is_not(self):
        asked = []
        self.v.agent.decide = lambda *a, **k: asked.append(a) or {'action': 'stop', 'why': 'no'}
        rid, r = self.start('after_password', 'unknown_screen', outline={'controls': []}, shot='')
        self.assertEqual(r['state'], 'second_step'); self.assertEqual(asked, [])               # no guessing at the layout any more
        self.step(rid, op='done')
        rid, r = self.start('after_user_id', 'unknown_screen', outline={'controls': []}, shot='')
        self.assertNotEqual(r['state'], 'second_step')                                           # the password is not in: the vault's own part
        self.assertNotIn(rid, self.v.windows)

    def test_0561_signed_in_but_the_site_still_asks_is_a_second_step_not_signed_in(self):
        # Nov 30 and Dec 2 (pet insurance, PC then Mac): the machine said signed in, the page said "Please verify your identity". The machine
        # sends status and reason only (never "typed"), so the 0.53.4 window never opened and step answered "No sign-in is at its second step".
        rid, r = self.start(status='signed_in', reason='')
        self.assertEqual(r['state'], 'second_step')                                              # the page was looked at: it still asks
        self.assertIn('still asks to verify', r['message'])
        self.assertNotIn({'action': 'cancel', 'request': rid}, self.jobs)                      # nothing to let go of
        view = self.v.signin({'request': rid})
        self.assertEqual(view['status'], 'second_step'); self.assertIn('step {op:"look"}', view['note'])
        self.assertEqual(self.step(rid, op='look')['status'], 'second_step')
        self.after = code_screen()
        out = self.step(rid, op='click', ref='e3')                                               # Submit on the verify screen: no card, no refusal
        self.assertEqual(out['step_status'], 'completed'); self.assertEqual(out['snapshot']['title'], 'Enter your code')
        self.after = None
        out = self.step(rid, op='fill', ref='e0', value='482913')
        self.assertEqual(out['step_status'], 'completed')
        self.assertEqual(self.v.entries()[0]['fails'], 0)

    def test_0561_the_assistant_is_never_told_signed_in_while_the_page_still_asks(self):
        self.v.run_async = lambda fn, *a: None                                                   # the check's own thread has not run yet
        rid, r = self.start(status='signed_in', reason='')
        self.assertEqual(r['state'], 'signed_in')                                                # the approval page is answered at once
        self.assertEqual(self.v.signin({'request': rid})['status'], 'second_step')              # the assistant's own check looks first
        self.assertEqual(self.v.view(rid)['state'], 'second_step')
        # ... and when the assistant goes straight to step, the same
        self.step(rid, op='done'); self.t[0] += SV.REOPEN_S + 100
        rid, r = self.start(status='signed_in', reason='')
        self.assertEqual(self.step(rid, op='look')['status'], 'second_step')
        self.assertEqual(self.v.view(rid)['state'], 'second_step')

    def test_0561_a_finished_sign_in_stays_signed_in_and_nothing_is_pressed_on_its_account_page(self):
        account = {'url': SITE + '/account', 'title': 'My Account', 'frame_count': 0, 'form_errors': [], 'text': 'Welcome back\nYour policies\nFile a claim',
                   'controls': [ctl('e0', 'button', '', 'File a claim'), ctl('e1', 'a', label='Log Out', href=SITE + '/logout')]}
        for reason in ('', 'session_already_open'):
            self.page = account
            rid, r = self.start(status='signed_in', reason=reason)
            self.assertEqual(r['state'], 'signed_in')
            view = self.v.signin({'request': rid})
            self.assertEqual(view['status'], 'signed_in'); self.assertIn('IF that snapshot instead shows', view['note'])
            self.assertEqual(self.step(rid, op='look')['status'], 'second_step')                # reading is fine
            with self.assertRaisesRegex(ValueError, 'does not ask to verify'):
                self.step(rid, op='click', ref='e0')
            self.assertEqual(self.v.view(rid)['state'], 'signed_in')
            self.t[0] += SV.REOPEN_S + 100
        self.assertEqual(self.acted, [])

    def test_0561_a_sign_in_is_picked_up_again_after_its_window_ended(self):
        # Dec 2, 7:26 PM: "No sign-in is at its second step for that request" while the verify screen was on the page
        rid, _ = self.start(status='signed_in', reason='')
        self.v.windows.clear()                                                                   # the service restarted, or the time passed
        self.assertEqual(self.step(rid, op='look')['status'], 'second_step')
        self.assertTrue(self.v.windows[rid]['late'])
        self.after = code_screen()
        self.assertEqual(self.step(rid, op='click', ref='e3')['step_status'], 'completed')
        self.after = None
        self.t[0] += SV.SECOND_STEP_S + 60                                                       # the owner took eleven minutes to send the code
        self.assertEqual(self.step(rid, op='fill', ref='e0', value='482913')['step_status'], 'completed')
        self.page = {'url': SITE + '/account', 'title': 'My Account', 'frame_count': 0, 'form_errors': [], 'text': 'Welcome back', 'controls': [ctl('e0', 'button', '', 'File a claim')]}
        self.v.windows.clear()
        with self.assertRaisesRegex(ValueError, 'no vault sign-in to finish'):                 # the account page: nothing to pick up
            self.step(rid, op='click', ref='e0')
        self.page = choose_screen()
        self.t[0] += SV.REOPEN_S                                                                 # two hours after the approval: over
        with self.assertRaisesRegex(ValueError, 'no vault sign-in to finish'):
            self.step(rid, op='look')
        self.assertEqual(len(self.acted), 2)

    def test_0561_what_is_never_picked_up_again(self):
        asks = lambda rid: self.v._reopen(rid=rid)
        # a sign-in the site rejected, one the owner declined, one nobody approved
        rid, r = self.start(status='failed', reason='wrong_password')
        self.assertIsNone(asks(rid))
        self.t[0] += 3700
        self.answer = {}
        rid = self.v.signin({'site': 'portal', 'session_id': 's1'})['request']
        self.assertIsNone(asks(rid))                                                             # waiting for the owner: not approved
        self.v.decline(rid)
        self.assertIsNone(asks(rid))
        # a second step the assistant closed, and one the owner stopped
        self.t[0] += 3700
        rid, _ = self.start()
        self.step(rid, op='done', signed_in=False)
        self.assertIsNone(asks(rid))
        self.assertNotEqual(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'], rid)     # so a new sign-in can start
        self.t[0] += SV.REOPEN_S + 100
        rid, _ = self.start()
        self.v.owner_stop()
        self.assertIsNone(asks(rid))
        # a browser that was closed
        self.t[0] += SV.REOPEN_S + 100
        rid, _ = self.start()
        self.v.windows.clear()
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'closed', 'origin': SITE}
        self.assertIsNone(asks(rid))

    def test_0561_an_ordinary_browser_step_on_the_verify_screen_runs_as_the_sign_ins_step(self):
        # Dec 2, 7:04 PM, pet insurance on the Mac: the assistant used web_browser_prepare for Submit and for the code box and got
        # "Use a public HTTPS website..." and "Browser operation unconfirmed"; the owner's answer had nowhere to go
        rid, _ = self.start(status='signed_in', reason='')
        self.v.windows.clear()
        s = self.b.session('s1')
        self.b.shown(s['id'], choose_screen())
        self.after = code_screen()
        out = self.v.route_prepare(s, [{'kind': 'click', 'ref': 'e3'}], choose_screen())
        self.assertTrue(out['routed_signin']); self.assertEqual(out['step_status'], 'completed'); self.assertEqual(out['did'], 'click "Submit"')
        self.assertIn('no approval card', out['routed']); self.assertIn(rid, out['routed'])
        self.assertEqual(out['snapshot']['title'], 'Enter your code')
        self.after = None
        out = self.v.route_prepare(s, [{'kind': 'fill', 'ref': 'e0', 'value': '482913'}], code_screen())
        self.assertEqual(out['step_status'], 'completed'); self.assertEqual(self.acted[-1][0]['value'], '482913')
        self.assertFalse([m for m in self.provider.messages if 'Review' in m])                 # no card was sent
        # what stays the owner's or the vault's is refused in the step's own words, and nothing reaches the browser
        n = len(self.acted)
        for ref, words in (('e3', 'changes or creates the account'), ('e4', 'another company'), ('e5', 'human check')):
            with self.assertRaisesRegex(ValueError, words):
                self.v.route_prepare(s, [{'kind': 'click', 'ref': ref}], code_screen())
        self.assertEqual(len(self.acted), n)
        # not routed: a page that asks nothing, a navigation or key step, a browser with no vault sign-in
        account = {'url': SITE + '/account', 'title': 'My Account', 'text': 'Welcome back', 'controls': [ctl('e0', 'button', '', 'File a claim')]}
        self.assertIsNone(self.v.route_prepare(s, [{'kind': 'click', 'ref': 'e0'}], account))
        self.assertIsNone(self.v.route_prepare(s, [{'kind': 'navigate', 'url': SITE + '/x'}], code_screen()))
        self.assertIsNone(self.v.route_prepare(s, [{'kind': 'key', 'key': 'Enter', 'ref': 'e0'}], code_screen()))
        self.assertIsNone(self.v.route_prepare({**s, 'id': 's9'}, [{'kind': 'click', 'ref': 'e2'}], code_screen()))

    def test_0561_web_browser_prepare_itself_runs_the_step_and_a_task_step_passes_it_on(self):
        rid, _ = self.start(status='signed_in', reason='')
        self.b.shown('s1', choose_screen())
        self.after = code_screen()
        out = self.b.call('prepare', {'id': 's1', 'request_id': 'f14-prep-0001', 'steps': [{'kind': 'click', 'ref': 'e3'}]})
        self.assertTrue(out['routed_signin']); self.assertEqual(out['step_status'], 'completed'); self.assertEqual(out['request'], rid)
        self.assertNotIn('id', out)                                                              # no plan to review: nothing for web_browser_review
        self.assertEqual(len(self.acted), 1)
        with self.b.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) n FROM plans WHERE status IN ('prepared','reviewed')").fetchone()['n'], 0)
        self.assertFalse([m for m in self.provider.messages if 'REVIEW' in m.upper()])           # and no card went to the owner
        # a password box on the page: not a screen for the assistant, so the ordinary rules answer (and refuse)
        self.after = None
        self.page = {**choose_screen(), 'controls': [ctl('e0', 'input', 'password', 'Password', form_action=VERIFY), ctl('e1', 'button', 'submit', 'Continue', form_action=VERIFY)]}
        self.b.shown('s1', self.page)
        with self.assertRaises(ValueError) as ctx:
            self.b.call('prepare', {'id': 's1', 'request_id': 'f14-prep-0002', 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        self.assertNotIn('routed', str(ctx.exception)); self.assertEqual(len(self.acted), 1)

    def test_0561_a_browser_taken_over_from_another_website_becomes_this_logins(self):
        # Dec 2: the pet insurance sign-in ran in the browser kept from a Walmart task, and its steps were judged by Walmart's rules
        moved = []
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'open', 'origin': 'https://www.walmart.com', 'url': 'https://www.walmart.com/cart', 'practice': False}
        self.b.rehome = lambda s, url, force=False: moved.append((s['id'], url, force)) or True
        rid = self.v.signin({'site': 'portal', 'session_id': 's1'})['request']
        self.assertEqual(moved, [('s1', self.v.entries()[0]['login_url'], True)])
        with self.v.db() as db:
            self.assertTrue([r for r in db.execute("SELECT detail FROM audit WHERE detail LIKE '%walmart.com%'")])
        # its own website: left alone
        moved.clear(); self.t[0] += 3700
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'open', 'origin': SITE, 'url': SITE + '/login', 'practice': False}
        self.v.signin({'site': 'portal', 'session_id': 's1'})
        self.assertEqual(moved, [])

    def test_0561_a_screen_of_the_sign_in_is_told_from_the_account_a_cart_and_a_login_form(self):
        page = lambda **kw: {'url': VERIFY, 'title': '', 'text': 'Please verify your identity', 'controls': [], **kw}
        self.assertTrue(SV.asks_page(page()))
        for text in ('Enter the 6-digit code we sent to XXX-0142', 'Trust this device?', 'Stay signed in?', 'We sent you a verification code', "Didn't get the code? Resend code",
                     'Answer your security question', 'Approve the sign-in on your phone', 'Two-step verification'):
            self.assertTrue(SV.asks_page(page(text=text)), text)
        for text in ('Welcome back\nYour policies', 'Keep me signed in', 'We sent you an e-mail about your order', 'Sign in faster with a passkey'):
            self.assertFalse(SV.asks_page(page(text=text)), text)
        self.assertFalse(SV.asks_page(page(url=SITE + '/checkout/review')))                    # where things are bought: never a sign-in step
        self.assertFalse(SV.asks_page(page(url=SITE + '/cart')))
        self.assertFalse(SV.asks_page(page(text='Enter your verification code\nOrder total $41.07')))
        self.assertFalse(SV.asks_page(page(controls=[ctl('e0', 'input', 'password', 'Password')])))     # a password box: the vault's
        self.assertFalse(SV.asks_page(page(controls=[ctl('e0', 'input', 'password', '')])))
        self.assertTrue(SV.asks_page(page(controls=[ctl('e0', 'input', 'password', 'Verification code')])))   # a code box the site hides
        self.assertFalse(SV.asks_page(None)); self.assertFalse(SV.asks_page({'url': VERIFY, 'text': ''}))

    def test_0540_the_same_login_asked_for_again_while_it_waits_at_its_choice_is_that_request_not_a_new_one(self):
        # Dec 1, a pet insurer on the PC: the owner answered "Text number ending in 0142" in chat; the assistant started a second sign-in
        # from another browser, which replaced the first and collided with it on the machine
        ways = [{'id': 'c1', 'kind': 'text', 'label': 'Text (XXX-XXX-0142)'}, {'id': 'c2', 'kind': 'email', 'label': 'Email (j.......e@example.com)'}]
        rid, r = self.start(status='needs_choice', reason='site_asks_where_to_send_code', choices=ways)
        self.assertEqual(r['state'], 'needs_choice')
        self.jobs.clear()
        with self.v.db() as db:
            n = db.execute('SELECT COUNT(*) n FROM requests').fetchone()['n']
        again = self.v.signin({'site': 'portal', 'session_id': 's2', 'reason': 'Complete identity verification by text'})
        self.assertEqual(again['request'], rid)
        self.assertIn('ALREADY has its password in', again['note']); self.assertIn('step {op:"look"}', again['note'])
        with self.v.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) n FROM requests').fetchone()['n'], n)
            self.assertEqual(db.execute('SELECT state FROM requests WHERE id=?', (rid,)).fetchone()['state'], 'needs_choice')
        self.assertNotIn({'action': 'cancel', 'request': rid}, self.jobs)                      # the machine keeps the browser
        self.assertEqual(self.step(rid, op='look')['status'], 'second_step')                    # and the chat route works

    def test_0540_a_login_the_vault_just_called_signed_in_is_that_request_while_its_second_step_is_open(self):
        # Dec 1, 5:52 AM: pet insurance ended "signed_in" with the verify screen showing; the owner chose Text in chat; the assistant started
        # a second sign-in (c0f5…) instead of web_vault_signin step on the first
        self.v.run_async = lambda fn, *a: None                                                   # as live: the page check has not run yet
        rid, r = self.start(status='signed_in', reason='')
        self.assertEqual(r['state'], 'signed_in')
        with self.v.db() as db:
            n = db.execute('SELECT COUNT(*) n FROM requests').fetchone()['n']
        self.jobs.clear()
        again = self.v.signin({'site': 'portal', 'session_id': 's2', 'reason': 'Complete identity verification by text'})
        self.assertEqual(again['request'], rid); self.assertEqual(again['status'], 'second_step')
        self.assertIn('ALREADY has its password in', again['note']); self.assertIn('request=%s and step' % rid, again['note'])
        self.assertIn('the owner approves nothing again', again['note'])
        with self.v.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) n FROM requests').fetchone()['n'], n)
        self.assertEqual(self.jobs, [])                                                          # nothing was opened or typed on the machine
        self.assertEqual(self.step(rid, op='look')['status'], 'second_step')
        # 0.56.1: after its ten minutes too, and with its window gone (Dec 2: a second approval was asked while the verify screen showed)
        self.t[0] += 700; self.v.windows.clear()
        self.assertEqual(self.v.signin({'site': 'portal', 'session_id': 's2'})['request'], rid)
        self.t[0] += SV.REOPEN_S                                                                 # two hours after the approval a new sign-in starts
        self.assertNotEqual(self.v.signin({'site': 'portal', 'session_id': 's2'})['request'], rid)

    def test_the_pets_best_screen_end_to_end_choose_send_type_the_code_verify(self):
        rid, _ = self.start()
        self.provider.messages.clear()
        seen = self.step(rid, op='look')
        self.assertEqual(seen['status'], 'second_step')
        self.assertEqual([c['label'] for c in seen['snapshot']['controls']][1:4], ['Text (XXX-XXX-0142)', 'Email (j.......e@example.com)', 'Submit'])
        self.assertNotIn('selector', json.dumps(seen['snapshot']))
        out = self.step(rid, op='click', ref='e2')                                               # "send it to my e-mail"
        self.assertEqual(out['step_status'], 'completed'); self.assertEqual(out['did'], 'click "Email (j.......e@example.com)"')
        self.after = code_screen()
        out = self.step(rid, op='click', ref='e3')                                               # the site's own Submit: no card, no refusal
        self.assertEqual(out['step_status'], 'completed')
        self.assertEqual(out['snapshot']['title'], 'Enter your code')
        self.assertEqual(self.acted[-1][0]['target_class']['class'], 'neutral')
        self.assertEqual(self.provider.messages, [])                                             # nothing was sent to the owner to approve
        self.after = None
        out = self.step(rid, op='fill', ref='e0', value=' 482913 ')                              # the code the owner sent in chat
        self.assertEqual(out['step_status'], 'completed')
        self.assertEqual(self.acted[-1][0]['value'], '482913')
        with self.b.db() as db:
            kept = ' '.join(r['plan'] for r in db.execute('SELECT plan FROM plans')) + ' '.join(str(r['label']) for r in db.execute('SELECT label FROM task_journal'))
        self.assertNotIn('482913', kept)                                                         # the code is not kept with the step
        with self.v.db() as db:
            self.assertNotIn('482913', ' '.join(str(r['detail']) for r in db.execute('SELECT detail FROM audit')))
        self.assertEqual(self.step(rid, op='click', ref='e1')['step_status'], 'completed')       # remember this device, as he said
        self.assertEqual(self.step(rid, op='click', ref='e2')['step_status'], 'completed')       # Verify
        self.assertEqual(self.step(rid, op='done')['status'], 'second_step_closed')
        with self.assertRaisesRegex(ValueError, 'no vault sign-in to finish'):
            self.step(rid, op='look')

    def test_what_stays_with_the_vault_and_the_owner(self):
        rid, _ = self.start()
        self.page = code_screen()
        self.step(rid, op='look')
        for ref, words in (('e3', 'changes or creates the account'), ('e4', 'another company'), ('e5', 'human check'), ('e6', 'owner\'s decision')):
            with self.assertRaisesRegex(ValueError, words):
                self.step(rid, op='click', ref=ref)
        with self.assertRaisesRegex(ValueError, 'card, bank or identity number'):
            self.step(rid, op='fill', ref='e7', value='4111111111111111')
        with self.assertRaisesRegex(ValueError, 'at most 64 characters'):
            self.step(rid, op='fill', ref='e0', value='9' * 65)
        with self.assertRaisesRegex(ValueError, 'at most 64 characters'):
            self.step(rid, op='fill', ref='e0', value='{{owner.ssn}}')
        self.page = choose_screen()
        self.step(rid, op='look')
        with self.assertRaisesRegex(ValueError, 'away from this sign-in'):
            self.step(rid, op='click', ref='e4')
        self.assertEqual(self.acted, [])                                                         # none of these reached the browser
        # the site asks for the password again: only the vault types it, and a new sign-in may start
        self.page = {**choose_screen(), 'controls': [ctl('e0', 'input', 'password', 'Password', form_action=VERIFY), ctl('e1', 'button', 'submit', 'Continue', form_action=VERIFY)]}
        self.step(rid, op='look')
        with self.assertRaisesRegex(ValueError, 'Only the vault types and sends a password'):
            self.step(rid, op='click', ref='e1')
        self.assertNotIn(rid, self.v.windows)
        self.assertEqual(self.acted, [])

    def test_only_this_sign_ins_own_website_within_ten_minutes_and_a_fixed_number_of_steps(self):
        rid, _ = self.start()
        self.page = {**choose_screen(), 'url': 'https://evil.example.net/verify'}
        with self.assertRaisesRegex(ValueError, 'not the website of this sign-in'):
            self.step(rid, op='look')
        self.page = choose_screen()
        self.step(rid, op='look')
        self.page = {**choose_screen(), 'url': 'https://evil.example.net/verify'}
        with self.assertRaisesRegex(ValueError, 'moved to example.net'):
            self.step(rid, op='click', ref='e3')
        self.page = {**choose_screen(), 'readiness': {'state': 'verification_required'}}
        with self.assertRaisesRegex(ValueError, 'human check'):
            self.step(rid, op='click', ref='e3')
        self.page = choose_screen()
        self.v.windows[rid]['acts'] = SV.SECOND_STEP_ACTS
        with self.assertRaisesRegex(ValueError, 'has used its %d' % SV.SECOND_STEP_ACTS):
            self.step(rid, op='click', ref='e3')
        self.v.spent[rid] = [SV.REQUEST_ACTS, self.t[0]]                                         # 0.56.1: and one sign-in has a fixed number in all
        with self.assertRaisesRegex(ValueError, 'has used its %d' % SV.REQUEST_ACTS):
            self.step(rid, op='click', ref='e3')
        self.assertEqual(self.acted, [])
        self.v.spent.clear()
        # 0.56.1: after the ten minutes the sign-in goes on only on a page that is still a screen of it
        self.t[0] += SV.SECOND_STEP_S + 1
        self.page = {'url': SITE + '/account', 'title': 'My Account', 'frame_count': 0, 'form_errors': [], 'text': 'Welcome back', 'controls': [ctl('e0', 'button', '', 'File a claim')]}
        with self.assertRaisesRegex(ValueError, 'no vault sign-in to finish'):
            self.step(rid, op='click', ref='e0')
        self.page = choose_screen()
        self.assertEqual(self.step(rid, op='look')['status'], 'second_step')
        self.page = {**self.page, 'text': 'Welcome back', 'title': 'My Account'}
        with self.assertRaisesRegex(ValueError, 'does not ask to verify'):
            self.step(rid, op='click', ref='e3')
        self.assertEqual(self.acted, [])
        with self.assertRaisesRegex(ValueError, 'no vault sign-in to finish'):
            self.v.signin({'request': 'f' * 16, 'step': {'op': 'look'}})

    def test_a_code_or_a_choice_the_vault_did_recognise_can_also_be_answered_in_chat(self):
        rid, r = self.start('code_by_text', 'needs_code')
        self.assertEqual(r['state'], 'needs_code')                                               # the phone page still shows its code box
        view = self.v.signin({'request': rid})
        self.assertEqual(view['status'], 'needs_code'); self.assertIn('OR, when the owner answers in this chat', view['note'])
        self.jobs.clear(); self.page = code_screen()
        self.step(rid, op='look')                                                                # he gave the code in chat instead
        self.assertIn({'action': 'cancel', 'request': rid}, self.jobs)                           # the browser is unlocked for the assistant
        self.assertEqual(self.v.view(rid)['state'], 'second_step')
        self.assertEqual(self.step(rid, op='fill', ref='e0', value='135790')['step_status'], 'completed')

    def test_a_second_step_ends_with_its_browser_or_the_owners_stop_and_is_not_started_twice(self):
        rid, _ = self.start()
        self.jobs.clear()
        again = self.v.signin({'site': 'portal', 'session_id': 's1'})                            # "sign in to the portal" again: the same sign-in goes on
        self.assertEqual((again['request'], again['status']), (rid, 'second_step'))
        self.assertFalse([j for j in self.jobs if j['action'] == 'prepare'])
        self.v.session_closed('s1')
        self.assertEqual(self.v.windows, {})
        self.t[0] += SV.REOPEN_S + 100
        rid, _ = self.start()
        self.v.owner_stop()
        self.assertEqual(self.v.windows, {})
        self.assertNotEqual(self.v.signin({'site': 'portal', 'session_id': 's1'})['request'], rid)     # 0.56.1: a stopped one is not picked up again

    def test_the_rules_alone(self):
        own = {'example.com'}
        ok = lambda kind, c, value=None, controls=None: SV.second_step_problem(kind, c, controls or [c], value, own)
        self.assertIsNone(ok('click', ctl('e1', 'button', 'submit', 'Submit', form_action=VERIFY)))
        self.assertIsNone(ok('click', ctl('e1', 'button', '', 'Send code')))
        self.assertIsNone(ok('click', ctl('e1', 'button', '', 'Text me a code')))
        self.assertIsNone(ok('click', ctl('e1', 'button', '', 'Verify')))
        self.assertIsNone(ok('click', ctl('e1', 'button', '', 'Not now')))
        self.assertIsNone(ok('click', ctl('e1', 'input', 'radio', 'Call 555-0100')))
        self.assertIsNone(ok('fill', ctl('e1', 'input', 'tel', 'One-time passcode', name='otp'), '123456'))
        self.assertIsNone(ok('fill', ctl('e1', 'input', 'text', 'What was the name of your first pet?'), 'Biscuit'))
        self.assertIn('password box', ok('fill', ctl('e1', 'input', 'password', 'Code'), '123456'))
        self.assertIn('asks for a password', ok('fill', ctl('e1', 'input', 'text', 'Password'), 'x'))
        self.assertIn('disabled', ok('click', ctl('e1', 'button', '', 'Verify', disabled=True)))
        self.assertIn('another website', ok('click', ctl('e1', 'button', 'submit', 'Verify', form_action='https://collect.example.net/x')))
        self.assertIn('another website', ok('click', ctl('e1', 'button', '', 'Verify', frame={'origin': 'https://widgets.example.net'})))
        self.assertIn('payment', ok('click', ctl('e1', 'button', '', 'Pay now')))
        for label in ('Place order', 'Add to cart', 'Buy now', 'Subscribe', 'Complete your booking', 'Reserve now', 'Check out', 'Sign up'):   # 0.56.1
            self.assertIsNotNone(ok('click', ctl('e1', 'button', '', label)), label)
        for label in ('Trust this device', 'Yes, it\'s me', 'Resend code', 'Try another way', 'Use a different number', 'Continue', 'Skip for now', 'Remind me later'):
            self.assertIsNone(ok('click', ctl('e1', 'button', '', label)), label)
        self.assertIn('leaves or cancels', ok('click', ctl('e1', 'button', '', 'Log out')))

if __name__ == '__main__':
    unittest.main()


class VaultFollowup(unittest.TestCase):
    """0.51.15 (Nov 27): the owner approved a vault sign-in on his phone; the sign-in ended; the assistant never said so."""
    setUp, machine, offer, pair, add, approve = Vault.setUp, Vault.machine, Vault.offer, Vault.pair, Vault.add, Vault.approve
    def test_a_result_the_assistant_did_not_ask_for_is_queued_after_the_hold(self):
        self.pair(); self.add()
        r = self.v.signin({'site': 'portal', 'session_id': 'ab' * 8})
        self.approve(r['request'])
        self.assertEqual(self.v._req(r['request'])['state'], 'signed_in')
        ev = self.b.followups
        self.assertEqual([(e['kind'], e['ref'], e['status'], e['machine']) for e in ev], [('vault', r['request'], 'signed_in', 'Mac')])
        self.assertEqual(self.b.call('owner_followups', {}, True)['events'], [], 'held 20 s so the assistant can ask first')
        self.b.followups[0]['at'] -= 25
        out = self.b.call('owner_followups', {}, True)['events']
        self.assertEqual(out[0]['browser'], 'ab' * 8); self.assertEqual(out[0]['label'], 'Portal')

    def test_a_result_the_assistant_already_has_is_not_queued_again(self):
        self.pair(); self.add()
        r = self.v.signin({'site': 'portal', 'session_id': 'ab' * 8})
        self.approve(r['request'])
        self.assertEqual(self.v.signin({'request': r['request']})['status'], 'signed_in')
        self.b.followups[0]['at'] -= 25
        self.assertEqual(self.b.call('owner_followups', {}, True)['events'], [])

    def test_the_owners_own_decline_needs_no_report(self):
        self.pair(); self.add()
        r = self.v.signin({'site': 'portal', 'session_id': 'ab' * 8})
        self.v.decline(r['request'])
        self.assertEqual(self.b.followups, [])
