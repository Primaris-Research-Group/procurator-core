"""0.57.7 (browser worker 1.8.2): every paired computer holds every saved login, end to end.

Owner, Dec 12: "I don't want any rules that limit which password on which machine". Real parts, as in test_vault_import_0574.py:
the dashboard's vault and passkeys with a software passkey, the relay's functions on a lanes folder, and the computers' own code
(browser-worker/vault_machine.py, vault_import.py) for the paired computers. Only the transport is direct calls.
"""
import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'browser-worker'))

import test_signin_vault as TSV
import test_vault_import_0574 as T74
from test_vault_import_0574 import HAVE, MARK

if HAVE:
    import vault_machine as VM
    import vault_import as VIM
    from test_vault_machine import approve


@unittest.skipUnless(HAVE, 'the browser-worker files or cryptography are not here')
class Share(unittest.TestCase):
    machine = TSV.Vault.machine
    pair = T74.ImportEndToEnd.pair
    relay_call = T74.ImportEndToEnd.relay_call
    owner_approves = T74.ImportEndToEnd.owner_approves
    run_import = T74.ImportEndToEnd.run_import
    _opens = TSV.Vault._opens

    def setUp(self):
        TSV.Vault.setUp(self)
        self.t[0] = __import__('time').time()
        os.environ['PROCURATOR_VAULT_NO_KEYCHAIN'] = '1'
        self.R = T74.relay_module(self.b.lanes.root)
        self.machines, self.sent = {}, []
        self.v.run_async = lambda fn, *a: fn(*a)        # the background carry runs at once, so each test sees its result
        self.pair('mac', 'Mac')
        self.worker('mac', '1.8.2')
        self.b.lanes.submit = self.route
        out, _ = self.run_import()                      # two logins, sealed for the Mac: the only paired computer
        self.assertTrue(out['ok'], out)

    def worker(self, name, version, online=True):
        (Path(self.b.lanes.root) / name / 'hello.json').write_text(json.dumps(
            {'name': name, 'label': {'mac': 'Mac', 'home': 'PC'}.get(name, name), 'seen_at': (self.t[0] if online else self.t[0] - 7200) * 1000, 'version': version}))

    def route(self, machine, op, payload, timeout=60, grace=20):
        a = payload.get('action')
        if a in ('copy', 'revoke'):
            self.sent.append((machine, a, payload))
            fn = VIM.copy_job if a == 'copy' else VIM.revoke_job
            return json.dumps(fn(self.machines[machine], json.loads(json.dumps(payload)))), 'ok'
        return self.machine(machine, op, payload, timeout, grace)

    def held(self, name):
        return sorted(e['site'] for e in self.v.entries() if name in e['machines'])

    def opens_on(self, name):
        for e in self.v.entries():
            with self.v.db() as db:
                blob = db.execute('SELECT blob FROM sealed WHERE entry=? AND machine=?', (e['id'], name)).fetchone()['blob']
            self.assertTrue(self.machines[name].open_sealed(blob, e['id'], ('login',))[0]['password'].startswith(MARK))

    def entry(self, site):
        with self.v.db() as db:
            return db.execute('SELECT * FROM entries WHERE site=?', (site,)).fetchone()

    # ------------------------------------------------------------------ what the owner asked for
    def test_a_computer_paired_later_gets_every_login_with_no_further_approval(self):
        self.assertEqual(len(self.held('mac')), 2)
        self.pair('home', 'PC')                           # the one thing the owner does: pair it
        self.assertEqual(self.held('home'), self.held('mac'))
        self.opens_on('home')                             # really sealed for the PC's key, by the Mac
        copies = [p for m, a, p in self.sent if a == 'copy']
        self.assertEqual([(m, p['target']) for m, a, p in self.sent if a == 'copy'], [('mac', 'home')])
        self.assertNotIn('assertion', copies[0]); self.assertIn('proof', copies[0])
        self.assertNotIn(MARK, json.dumps(copies[0]))
        self.assertEqual(self.v.imports.share_gaps(), {})
        self.assertTrue(any(a['event'] == 'shared' for a in self.v.audit(20)))

    def test_a_sign_in_on_the_computer_that_lacks_the_login_carries_it_there_first(self):
        self.worker('mac', '1.8.0')                     # an old helper on the Mac: nothing can be carried at pairing
        self.pair('home', 'PC'); self.worker('home', '1.8.2')
        self.assertEqual(self.held('home'), [])
        site = self.held('mac')[0]
        self._opens()
        self.b.session = lambda sid: {'id': sid, 'provider_id': 'home:home:' + 'cd' * 8, 'status': 'open', 'origin': 'https://portal.example.com'}
        with self.assertRaises(ValueError) as c:
            self.v.signin({'site': site, 'browser': 'pc'})
        msg = str(c.exception)
        for words in ("not on the owner's PC yet", 'older than 1.8.2', 'run the browser installer', 'browser=mac', 'Do not offer a manual sign-in'):
            self.assertIn(words, msg)
        self.assertNotIn('Add to all machines', msg)
        self.worker('mac', '1.8.2')                     # the Mac's helper is updated: the same request now just works
        r = self.v.signin({'site': site, 'browser': 'pc'})
        self.assertEqual(r['status'], 'waiting_for_owner', r)
        self.assertEqual(self.held('home'), self.held('mac'))     # the asked login at once, the rest right behind it
        self.opens_on('home')

    def test_with_no_holder_online_the_login_goes_to_a_computer_that_is(self):
        self.worker('mac', '1.8.0')
        self.pair('home', 'PC'); self.worker('home', '1.8.2'); self.worker('mac', '1.8.2')
        site = self.held('mac')[0]
        e = self.entry(site)
        self.v._carry(e)                                # the Mac is online and holds it: nothing to do
        self.assertEqual(self.held('home'), [])
        self.worker('mac', '1.8.2', online=False)
        self.v._carry(e)
        self.assertEqual(self.held('home'), [])           # the only holder is off: it cannot be carried, and the reason is kept
        self.assertEqual(self.v._carry_why[(e['id'], 'home')][0], 'no_holder_online')
        self.assertIn('offline', self.v._not_on_text(e, 'home'))

    def test_an_ask_every_time_login_is_carried_too(self):
        eid = 'a' * 16
        pub = self.v.imports.paired_keys()['mac']
        self.v.entry_add({'id': eid, 'site': 'asksite', 'label': 'Ask', 'login_url': 'https://ask.example.com/login', 'origins': ['https://ask.example.com'], 'mode': 'ask',
                          'sealed': {'mac': VIM.seal(pub, {'v': 1, 'kind': 'meta', 'entry': eid, 'machine': 'mac'}, {'v': 1, 'site': 'asksite', 'origins': ['https://ask.example.com']})}})
        self.pair('home', 'PC')
        self.assertIn('asksite', self.held('home'))
        with self.v.db() as db:
            blob = db.execute("SELECT blob FROM sealed WHERE entry=? AND machine='home'", (eid,)).fetchone()['blob']
        data, kind = self.machines['home'].open_sealed(blob, eid, ('meta',))
        self.assertEqual((kind, data['site']), ('meta', 'asksite'))

    def test_a_computer_paired_before_0577_is_proven_from_its_lane_file(self):
        self.worker('mac', '1.8.0')
        self.pair('home', 'PC'); self.worker('mac', '1.8.2')
        with self.v.db() as db:
            db.execute('DELETE FROM proofs')            # as on a server upgraded from 0.57.6
        self.assertEqual(self.v.imports.share()['copied'], {'home': 2})
        self.opens_on('home')
        (Path(self.b.lanes.root) / 'home' / 'vault-approval.json').unlink()
        with self.v.db() as db:
            db.execute('DELETE FROM proofs'); db.execute("DELETE FROM sealed WHERE machine='home'")
        out = self.v.imports.share(targets=['home'])
        self.assertEqual(out['copied'], {}); self.assertEqual(out['why']['home'][0], 'no_proof')
        self.assertIn('pair the PC again', self.v.imports.why_text(out['why']['home']))

    # ------------------------------------------------------------------ what must still be refused, by the computer itself
    def job(self, **over):
        self.worker('mac', '1.8.0')
        if 'home' not in self.machines:
            self.pair('home', 'PC')
        keys = self.v.imports.paired_keys()
        blobs = {e: b for e, (b, _k) in self.v.imports.share_plan('mac', 'home').items()}
        j = {'action': 'copy', 'source': 'mac', 'target': 'home', 'target_key': keys['home'], 'blobs': blobs, 'proof': self.v.imports.proof_of('home'), 'revoked': []}
        j.update(over)
        return json.loads(json.dumps(j))

    def test_the_computer_refuses_a_key_the_owner_never_paired(self):
        good = self.job()
        self.assertTrue(VIM.copy_job(self.machines['mac'], good)['ok'])
        d = __import__('tempfile').TemporaryDirectory(); self.addCleanup(d.cleanup)
        rogue = VM.Machine(d.name, now=lambda: self.t[0])
        pub, _fp = rogue.pair_offer('home', self.R.vpair('home', {})['owner'])          # a key of the attacker's, under the PC's name
        out = VIM.copy_job(self.machines['mac'], self.job(target_key=pub))
        self.assertEqual((out['ok'], out['error']), (False, 'refused')); self.assertIn('not for that computer and key', out['detail'])
        self.assertNotIn('sealed', out)
        # the same key with a fingerprint worked out for it: the owner's signature is over another fingerprint
        proof = dict(good['proof'], fingerprint=VM.fingerprint('home', pub, TSV.ORIGIN, good['proof']['passkeys']))
        out = VIM.copy_job(self.machines['mac'], self.job(target_key=pub, proof=proof))
        self.assertEqual(out['error'], 'refused'); self.assertIn('did not verify', out['detail'])
        # another name for the real key, a changed passkey list, no proof at all
        out = VIM.copy_job(self.machines['mac'], dict(good, target='pc2'))
        self.assertEqual(out['error'], 'refused')
        other = TSV.SoftKey(origin=TSV.ORIGIN, rp=TSV.RP)
        fake = [{'cred_id': 'x' * 22, 'public_key': good['proof']['passkeys'][0]['public_key']}]
        self.assertEqual(VIM.copy_job(self.machines['mac'], self.job(proof=dict(good['proof'], passkeys=fake)))['error'], 'refused')
        self.assertEqual(VIM.copy_job(self.machines['mac'], self.job(proof={}))['error'], 'bad_job')
        self.assertEqual(VIM.copy_job(self.machines['mac'], {k: v for k, v in good.items() if k != 'proof'})['error'], 'refused')
        # an approval by a passkey the Mac was not paired with
        a = approve(other, VM.challenge_of(VM.pair_request('home', good['proof']['fingerprint'])))
        out = VIM.copy_job(self.machines['mac'], self.job(proof=dict(good['proof'], assertion=a)))
        self.assertEqual(out['error'], 'refused'); self.assertIn('not paired with', out['detail'])

    def test_a_removed_computer_is_never_sealed_for_again(self):
        old = self.job()                                # what a server could replay later: the PC's key and its pairing approval
        self.worker('mac', '1.8.2')
        self.v.machine_remove('home')
        self.assertEqual([(m, a) for m, a, p in self.sent if a == 'revoke'], [('mac', 'revoke')])
        self.assertEqual(self.machines['mac'].state()['revoked'], [VM.sha(old['target_key'])])
        out = VIM.copy_job(self.machines['mac'], old)
        self.assertEqual(out['error'], 'refused'); self.assertIn('removed from the vault', out['detail'])
        self.assertIsNone(self.v.imports.proof_of('home'))
        # the Mac was off when the PC was removed: it hears of it with its next carry, before anything is sealed
        d = __import__('tempfile').TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.machines['mac']._save_state({k: v for k, v in self.machines['mac'].state().items() if k != 'revoked'})
        out = VIM.copy_job(self.machines['mac'], dict(old, revoked=self.v.imports.revoked()))
        self.assertEqual(out['error'], 'refused'); self.assertIn('removed from the vault', out['detail'])
        # pairing the Mac again keeps what it knows was removed
        self.assertTrue(self.machines['mac'].state()['revoked'])

    def test_the_vault_page_tries_again_at_most_every_ten_minutes(self):
        self.worker('mac', '1.8.0')
        self.pair('home', 'PC')                         # nothing carried: the Mac's helper is old
        n = len(self.sent)
        self.worker('mac', '1.8.2')
        self.dash.vault_api('GET', ['vault'], {}, 'sid')        # read within ten minutes of the pairing's try: not tried again
        self.assertEqual((len(self.sent), self.held('home')), (n, []))
        self.t[0] += 601
        self.worker('mac', '1.8.2'); self.worker('home', '1.8.2')
        self.dash.vault_api('GET', ['vault'], {}, 'sid')
        self.assertEqual(self.held('home'), self.held('mac'))
        m = len(self.sent)
        self.dash.vault_api('GET', ['vault'], {}, 'sid')        # nothing missing: nothing sent
        self.assertEqual(len(self.sent), m)

    def test_one_carry_at_a_time_and_nothing_to_do_is_quiet(self):
        self.pair('home', 'PC')
        n = len(self.sent)
        self.assertEqual(self.v.imports.share(), {'copied': {}, 'why': {}})
        self.assertEqual(len(self.sent), n)
        self.v.imports._sharing.acquire()
        try:
            self.assertEqual(self.v.imports.share(targets=['home'], wait=0)['why'], {'home': ('busy', {})})
        finally:
            self.v.imports._sharing.release()


if __name__ == '__main__':
    unittest.main()
