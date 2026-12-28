"""0.59.4 (Dec 24, 2026; an electronics shop on the PC: five refusals in a row, nothing typed). The address saved with that login
carried a token the site makes anew at every visit, so the page the vault loaded for itself was the site's error page each time,
while the owner had the real form open in that browser. here=true: the sign-in runs on the page that is open, as it is.

What these tests hold (the machine is a stand-in, as in test_signin_vault.py; its own checks are in
browser-worker/test_vault_machine_here_195.py and the real pages in browser-worker/vault_1_9_5_here.test.cjs):
  * here=true loads nothing and reads nothing first: one prepare job with here, no survey, no map;
  * an address that is not saved with the login is taken only when the machine says it took the open page (here + off_list), and
    then the owner is told on the card and in the message, and his passkey signs exactly that address;
  * without here, or from a machine that did not sign in on the open page, an unsaved address is refused as before;
  * a refusal of the vault's own load of the saved address tells the assistant how to go on (here=true), once, on the owner's ask."""
import hashlib
import json
import unittest
from pathlib import Path

import signin_vault as SV
import test_signin_vault as T

SITE = T.SITE
OTHER = 'https://signin.portal-accounts.example'


class Here(unittest.TestCase):
    setUp, machine, offer, pair, add, approve = T.Vault.setUp, T.Vault.machine, T.Vault.offer, T.Vault.pair, T.Vault.add, T.Vault.approve

    def worker(self, version='1.9.5'):
        (self.lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': self.t[0] * 1000, 'version': version}))

    def ready(self, origin=SITE, **kw):
        return {'ok': True, 'origin': origin, 'nonce': 'N' * 43, 'expires': int(self.t[0]) + 180, 'step': 'username', 'mode': 'stored', **kw}

    def start(self, **kw):
        return self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1', 'here': True, 'reason': 'see my orders', **kw})

    # ------------------------------------------------------------------ the open page, on a saved address
    def test_here_signs_in_on_the_open_page_without_loading_or_reading_anything_first(self):
        self.pair(); self.add(); self.worker()
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'open', 'origin': SITE}
        self.answer = {'prepare': self.ready(here=True)}
        out = self.start()
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertEqual([j['action'] for j in self.jobs], ['prepare'], 'no survey, no second load')
        job = self.jobs[0]
        self.assertIs(job['here'], True)
        self.assertEqual(job['hint'], SITE)
        self.assertNotIn('map', job)
        view = self.v.view(out['request'])
        self.assertEqual((view['here'], view['unsaved'], view['origin']), (True, '', SITE))
        self.assertNotIn('NOT A SAVED ADDRESS', self.provider.messages[-1])
        self.assertNotIn('NOT saved', out['note'])
        page = self.dash.page_vault_approve(out['request'], None)
        self.assertIn('On the page that is open in that browser now', page)
        self.assertNotIn('This address is not saved', page)
        self.assertEqual(self.approve(out['request'])['state'], 'signed_in')
        self.assertEqual(self.jobs[-1]['action'], 'fill')

    def test_an_ordinary_request_is_unchanged_and_carries_no_here(self):
        self.pair(); self.add(); self.worker()
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.assertEqual(out['status'], 'waiting_for_owner')
        self.assertNotIn('here', self.jobs[0])
        self.assertEqual(self.v.view(out['request'])['here'], False)
        self.assertNotIn('On the page that is open', self.dash.page_vault_approve(out['request'], None))

    def test_the_sign_in_agent_and_the_sites_map_stay_out_of_a_here_sign_in(self):
        """A map's presses start from the saved address, and the survey loads it: on the open page the machine looks for the form itself."""
        self.pair(); self.add(); self.worker()
        calls = []

        class Agent:
            def available(self):
                return True

            def decide(self, *a, **kw):
                calls.append(a); return {'action': 'error'}
        self.v.agent = Agent()
        self.v.run_async = lambda fn, *a: fn(*a)
        self.answer = {'prepare': self.ready(here=True)}
        out = self.start()
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertEqual([j['action'] for j in self.jobs], ['prepare'])
        self.assertNotIn('map', self.jobs[0])
        self.assertEqual(calls, [])
        self.assertEqual(self.v.view(out['request'])['map_text'], '')
        # the same login asked for the ordinary way is read by the agent first, as before
        self.v.decline(out['request']); self.jobs.clear(); self.t[0] += 1300
        self.answer = {'survey_outline': {'ok': True, 'outline': {'url': T.SITE + '/login', 'nodes': []}, 'origin': T.SITE, 'shot': None}}
        self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.assertEqual(self.jobs[0]['action'], 'survey_outline')
        self.assertEqual(len(calls), 1)

    def test_the_machines_own_reading_of_the_open_page_does_not_become_the_sites_map(self):
        self.pair(); self.add(); self.worker()
        built = []
        keep = SV.SM.build_from_draft
        SV.SM.build_from_draft = lambda *a: (built.append(a), None)[1]
        self.addCleanup(setattr, SV.SM, 'build_from_draft', keep)
        self.answer = {'prepare': self.ready(here=True, draft={'path': [], 'screen': {'fields': []}})}
        self.assertEqual(self.start()['status'], 'waiting_for_owner')
        self.assertEqual(built, [])
        self.assertIsNone(self.v.map_for('portal'))
        self.t[0] += 1300; self.v.agent = type('No', (), {'available': lambda self: False})()
        self.answer = {'prepare': self.ready(draft={'path': [], 'screen': {'fields': []}})}
        self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's2'})
        self.assertEqual(len(built), 1, 'the ordinary sign-in still makes its draft map')

    # ------------------------------------------------------------------ an address that is not saved with the login
    def test_an_unsaved_address_the_machine_took_goes_on_the_card_and_into_what_the_passkey_signs(self):
        self.pair(); self.add(); self.worker()
        self.answer = {'prepare': self.ready(OTHER, here=True, off_list=True)}
        out = self.start()
        self.assertEqual(out['status'], 'waiting_for_owner', out)
        self.assertIn(OTHER, out['note']); self.assertIn('NOT saved with this login', out['note'])
        self.assertIn('Do not tell him the address is safe', out['note'])
        msg = self.provider.messages[-1]
        self.assertIn('NOT A SAVED ADDRESS', msg); self.assertIn(OTHER, msg)
        view = self.v.view(out['request'])
        self.assertEqual((view['origin'], view['unsaved']), (OTHER, OTHER))
        page = self.dash.page_vault_approve(out['request'], None)
        self.assertIn('This address is not saved with this login', page); self.assertIn(OTHER, page)
        # what the passkey is asked to sign names that exact address, and the saved one would not pass for it
        r = self.v._req(out['request'])
        entry = hashlib.sha256(b'portal').hexdigest()[:16]
        signed = SV.fill_request(r['id'], entry, 'mac', OTHER, r['nonce'], r['expires'], SV.sha(T.blob(entry)), '', '')
        saved = SV.fill_request(r['id'], entry, 'mac', SITE, r['nonce'], r['expires'], SV.sha(T.blob(entry)), '', '')
        self.assertNotEqual(signed, saved)
        seen = []
        begin = self.pk.begin_assert
        self.pk.begin_assert = lambda purpose, binding, challenge: (seen.append((binding, challenge)), begin(purpose, binding, challenge))[1]
        self.assertEqual(self.approve(out['request'])['state'], 'signed_in')
        self.assertEqual(seen[0][0], {'request': r['id'], 'sha': SV.sha(signed)})
        self.assertEqual(seen[0][1], hashlib.sha256(signed).digest())
        self.assertEqual(self.jobs[-1]['action'], 'fill')
        self.assertIn('ADDRESS NOT SAVED', ' '.join(a['detail'] or '' for a in self.v.audit()))

    def test_without_here_an_unsaved_address_is_refused_whatever_the_machine_says(self):
        self.pair(); self.add(); self.worker()
        self.answer = {'prepare': self.ready(OTHER, here=True, off_list=True)}
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.assertEqual(out['status'], 'refused', out)
        self.assertIn('not on this login', out['reason'])
        self.assertEqual(self.jobs[-1]['action'], 'cancel')
        self.assertEqual(self.provider.messages, [], 'no approval link went out')

    def test_here_alone_does_not_widen_the_addresses(self):
        """The machine must say BOTH that it signed in on the open page and that it took an address off its sealed list."""
        self.pair(); self.add(); self.worker()
        for answer in (self.ready(OTHER, here=True), self.ready(OTHER, off_list=True), self.ready(OTHER, here=True, off_list='yes'),
                       self.ready('http://signin.portal-accounts.example', here=True, off_list=True),
                       self.ready(OTHER + '/login?next=1', here=True, off_list=True)):
            self.jobs.clear(); self.provider.messages.clear(); self.t[0] += 1300
            self.answer = {'prepare': answer}
            out = self.start()
            self.assertEqual(out['status'], 'refused', answer)
            self.assertEqual(self.jobs[-1]['action'], 'cancel')
            self.assertEqual(self.provider.messages, [])

    def test_the_machines_refusal_of_an_unsaved_address_names_the_address_and_the_switch(self):
        self.pair(); self.add(); self.worker()
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: open_page_on_other_address ' + OTHER}}
        out = self.start()
        self.assertEqual(out['status'], 'refused')
        self.assertIn(OTHER, out['tell_owner']); self.assertIn('vault-any-address on', out['tell_owner'])
        self.assertIn('add that address to the login in Vault', out['tell_owner'])
        self.assertNotIn('here=true', out['note'], 'a refusal of a here request does not advise here again')

    # ------------------------------------------------------------------ which browser, which login, which worker
    def test_here_never_opens_a_browser(self):
        self.pair(); self.add(); self.worker()
        opened = []
        self.b.open_for_vault = lambda *a: opened.append(a)
        self.b.open_browsers = lambda: []
        with self.assertRaisesRegex(ValueError, 'no home browser is open'):
            self.v.call('signin_vault_request', {'site': 'portal', 'here': True})
        self.b.open_browsers = lambda: [{'id': 's7', 'status': 'open', 'provider_id': 'home:mac:' + 'ab' * 8}]
        self.answer = {'prepare': self.ready(here=True)}
        out = self.v.call('signin_vault_request', {'site': 'portal', 'here': True})
        self.assertEqual((out['status'], out['session_id']), ('waiting_for_owner', 's7'))
        self.v.decline(out['request']); self.t[0] += 1300
        self.b.open_browsers = lambda: [{'id': 's7', 'status': 'open', 'provider_id': 'home:mac:' + 'ab' * 8}, {'id': 's8', 'status': 'open', 'provider_id': 'home:mac:' + 'cd' * 8}]
        with self.assertRaisesRegex(ValueError, '2 home browsers are open \\(s7, s8\\)'):
            self.v.call('signin_vault_request', {'site': 'portal', 'here': True})
        self.assertEqual(opened, [])

    def test_here_on_the_pc_by_name_under_either_name_it_is_registered_with(self):
        # 0.59.7: a PC added with a join code is registered as "pc", the older installs as "home"; the word "pc" means both
        entry = {'site': 'portal', 'label': 'Portal'}
        for name in ('pc', 'home'):
            with self.subTest(registered=name):
                for old in ('mac', 'pc', 'home'):
                    f = self.lane.parent / old / 'hello.json'
                    if f.exists():
                        f.unlink()
                (self.lane.parent / name).mkdir(parents=True, exist_ok=True)
                (self.lane.parent / name / 'hello.json').write_text(json.dumps({'name': name, 'label': 'Desk', 'seen_at': self.t[0] * 1000, 'version': '1.9.6'}))
                row = {'id': 's9', 'provider_id': 'home:%s:%s' % (name, 'ab' * 8), 'status': 'open'}
                self.b.open_browsers = lambda: [row]
                self.b.session = lambda sid: row
                self.assertEqual(self.v._session_here(entry, None, 'pc')['id'], 's9')
                with self.assertRaisesRegex(ValueError, 'no home browser is open'):
                    self.v._session_here(entry, None, 'mac')

    def test_here_is_refused_for_a_closed_or_cloud_browser(self):
        self.pair(); self.add(); self.worker()
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'cloud:x', 'status': 'open'}
        with self.assertRaisesRegex(ValueError, 'is in the cloud'):
            self.start()
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:mac:' + 'ab' * 8, 'status': 'closed'}
        with self.assertRaisesRegex(ValueError, 'is not open, so there is no open page'):
            self.start()
        self.assertEqual(self.jobs, [])

    def test_an_older_worker_is_named_and_nothing_is_sent_to_it(self):
        self.pair(); self.add(); self.worker('1.9.3')
        with self.assertRaisesRegex(ValueError, 'older than 1.9.5'):
            self.start()
        self.assertEqual(self.jobs, [])

    def test_here_is_only_for_a_login_with_a_password(self):
        self.pair(); self.worker()
        rec = SV.canon({'v': 1, 'kind': 'passkey', 'entry': 'd' * 16, 'machine': 'mac', 'site': 'rides', 'label': 'Rides', 'rp_id': 'rides.example',
                        'login_url': 'https://rides.example/login', 'cred': 'c' * 64}).decode()
        with self.v.lock, self.v.db() as db:
            db.execute("INSERT INTO entries(id,site,label,origins,login_url,mode,created,updated,fails,locked,secret_names) VALUES(?,?,?,?,?,?,?,?,0,NULL,'[]')",
                       ('d' * 16, 'rides', 'Rides', json.dumps(['https://rides.example']), 'https://rides.example/login', 'passkey', self.t[0], self.t[0]))
            db.execute('INSERT INTO sealed VALUES(?,?,?,?)', ('d' * 16, 'mac', rec, SV.sha(rec)))
        with self.assertRaisesRegex(ValueError, 'here=true is for a login saved with a password'):
            self.v.call('signin_vault_request', {'site': 'rides', 'session_id': 's1', 'here': True})
        self.assertEqual(self.jobs, [])

    # ------------------------------------------------------------------ what the assistant is told after the saved address failed
    def test_a_refusal_of_the_saved_address_tells_the_assistant_how_to_sign_in_on_the_open_page(self):
        self.pair(); self.add(); self.worker()
        for error in ('sign-in page refused: no_sign_in_fields', 'sign-in page refused: page_did_not_load'):
            self.t[0] += 1300
            self.answer = {'prepare': {'ok': False, 'error': error}}
            out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
            self.assertEqual(out['status'], 'refused')
            self.assertIn('web_vault_signin site=portal here=true session_id=', out['note'])
            self.assertIn('never in a loop', out['note'])
            self.assertIn('one without a token in it', out['note'])
        self.t[0] += 1300
        self.answer = {}
        out = self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})
        self.v._stuck(out['request'], 'The page is an error screen with no sign-in form.', None, 'stuck_before_sign_in')
        self.assertIn('here=true', self.v.signin({'request': out['request']})['note'])
        # a refusal that the open page would not cure says nothing of it
        self.t[0] += 1300
        self.answer = {'prepare': {'ok': False, 'error': 'sign-in page refused: site_shows_human_check_page'}}
        self.assertNotIn('here=true', self.v.call('signin_vault_request', {'site': 'portal', 'session_id': 's1'})['note'])


if __name__ == '__main__':
    unittest.main()
