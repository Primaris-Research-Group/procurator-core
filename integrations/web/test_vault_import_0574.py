"""0.57.4 (plan Track C): passwords into the vault from an export file, and copying logins to another computer, end to end.

Real parts: the dashboard's vault (signin_vault.py + vault_import.py) and passkeys with a software passkey; the relay's own
functions (builder/build-relay.py) on a lanes folder; the computers' own code (browser-worker/vault_machine.py and
vault_import.py) for two paired computers. Only the transport is direct calls instead of SSH.
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'browser-worker'))

import test_signin_vault as TSV
from test_signin_vault import ORIGIN, RP

# The computer's side (browser-worker/) is not copied to the server; there these tests are skipped and run on the build machine.
try:
    import vault_machine as VM
    import vault_import as VIM            # the computer's side; the droplet's is signin_vault_import.py
    from test_vault_machine import approve
    VM.crypto()
    HAVE = True
except Exception:
    HAVE = False

MARK = 'Qp7-import-marker-PASSWORD'
CHROME = ('name,url,username,password,note\n'
          'Portal,https://portal.example.com/login,owner@example.com,%s-portal,\n'
          'Bank,https://www.chase.com/,me,%s-bank,\n'
          'Old,http://old.example.org/,me,%s-old,\n'
          'App,android://abc@com.example.app/,me,%s-app,\n'
          'Shop,https://shop.example.net/account/signin,buyer,%s-shop,\n'
          'Shop 2,https://www.shop.example.net/,second,%s-shop2,\n'
          'Nopass,https://nopass.example.com/,me,,\n') % ((MARK,) * 6)


def relay_module(lanes):
    spec = importlib.util.spec_from_file_location('build_relay_test', HERE.parent / 'builder' / 'build-relay.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.LANES = str(lanes)
    return mod


@unittest.skipUnless(HAVE, 'the browser-worker files or cryptography are not here')
class ImportEndToEnd(unittest.TestCase):
    machine = TSV.Vault.machine

    def setUp(self):
        TSV.Vault.setUp(self)
        self.t[0] = __import__('time').time()          # the relay stamps offers with the real clock
        os.environ['PROCURATOR_VAULT_NO_KEYCHAIN'] = '1'
        self.R = relay_module(self.b.lanes.root)
        self.machines = {}
        for name, label in (('mac', 'Mac'), ('pc', 'PC')):
            self.pair(name, label)
        self.b.lanes.submit = self.route

    def pair(self, name, label):
        lane = Path(self.b.lanes.root) / name
        lane.mkdir(parents=True, exist_ok=True)
        (lane / 'hello.json').write_text(json.dumps({'name': name, 'label': label, 'seen_at': self.t[0] * 1000, 'version': '1.8.0'}))
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        m = VM.Machine(d.name, now=lambda: self.t[0])
        first = self.R.vpair(name, {})
        pub, fp = m.pair_offer(first['machine'], first['owner'])
        self.R.vpair(name, {'public_key': pub})
        o = self.v.pair_begin(name)
        a = approve(self.key, VM.challenge_of(VM.pair_request(name, fp)))
        self.v.pair_finish(name, {'ceremony': o['ceremony'], **a})
        m.pair_finish(self.R.vpaired(name, {})['approval'])
        self.machines[name] = m
        return m

    def route(self, machine, op, payload, timeout=60, grace=20):
        """Jobs the droplet sends a computer go to that computer's real code."""
        if payload.get('action') == 'copy':
            return json.dumps(VIM.copy_job(self.machines[machine], payload)), 'ok'
        return self.machine(machine, op, payload, timeout, grace)

    def relay_call(self, name):
        fns = {'vimport': self.R.vimport, 'vimported': self.R.vimported, 'vimport_put': self.R.vimport_put}
        return lambda cmd, data: fns[cmd](name, json.loads(json.dumps(data)))

    def owner_approves(self, name, decline=False):
        """What the owner does on the Vault page: read the offer, then approve it with the passkey."""
        view = self.v.imports.view(name)
        if decline:
            return self.v.imports.decline(name)
        o = self.v.imports.begin(name)
        digest = self.v.imports.offer(name)['digest']
        a = approve(self.key, VM.challenge_of(VIM.import_request(name, digest)))
        return self.v.imports.finish(name, {'ceremony': o['ceremony'], **a}), view

    def run_import(self, data=CHROME, choose=None, decline=False):
        seen = {}

        def wait(_s):
            if 'approved' not in seen:
                seen['approved'] = self.owner_approves('mac', decline=decline)
            else:
                seen.setdefault('ingest', []).append(self.v.imports.ingest('mac'))
        out = VIM.run_import(self.machines['mac'], self.relay_call('mac'), data.encode(), never=lambda u: 'chase.com' in u,
                             choose=choose, say=lambda *_: None, wait=wait, timeout_s=30)
        return out, seen

    def test_import_seals_for_every_computer_after_one_approval(self):
        out, seen = self.run_import()
        self.assertTrue(out['ok'], out)
        s = out['summary']
        self.assertEqual((s['total'], s['importable'], s['selected']), (7, 3, 2))
        self.assertEqual((s['never'], s['not_https'], s['app_only'], s['no_password'], s['second_login']), (1, 1, 1, 1, 1))
        self.assertEqual(out['saved']['saved'], 2)
        _msg, view = seen['approved']
        self.assertEqual(view['count'], 2)
        self.assertEqual([t['name'] for t in view['targets']], ['mac', 'pc'])
        entries = {e['site']: e for e in self.v.entries()}
        self.assertEqual(len(entries), 2)
        for e in entries.values():
            self.assertEqual(e['machines'], ['mac', 'pc'])
            for name, m in self.machines.items():
                with self.v.db() as db:
                    blob = db.execute('SELECT blob FROM sealed WHERE entry=? AND machine=?', (e['id'], name)).fetchone()['blob']
                data, kind = m.open_sealed(blob, e['id'], ('login',))
                self.assertEqual(kind, 'login')
                self.assertTrue(data['password'].startswith(MARK))
                self.assertEqual(data['origins'], e['origins'])
        # the marker is nowhere but inside sealed data: lanes files, the audit, the dashboard databases
        for p in Path(self.tmp.name).rglob('*'):
            if p.is_file():
                self.assertNotIn(MARK.encode(), p.read_bytes(), p)
        audit = [a['event'] for a in self.v.audit()]
        self.assertIn('import_approved', audit)
        self.assertIn('import_saved', audit)

    def test_declined_imports_nothing(self):
        out, _ = self.run_import(decline=True)
        self.assertTrue(out.get('declined'))
        self.assertEqual(self.v.entries(), [])

    def test_a_swapped_computer_key_is_refused_before_anything_is_sealed(self):
        """A taken-over server that lists its own key for 'pc' after the batch was prepared: the batch no longer matches."""
        R = self.R
        orig = R.vimport

        def swapped(name, data):
            out = orig(name, data)
            if 'manifest' not in data:
                out['targets'] = dict(out['targets'], pc='B' * 87)
            return out
        self.R.vimport = swapped
        with self.assertRaisesRegex(ValueError, 'paired computers changed'):
            self.run_import()
        self.assertEqual(self.v.entries(), [])

    def test_the_computer_checks_the_approval_itself(self):
        """An approval for another digest, or by a passkey the computer was not paired with, seals nothing."""
        from test_webauthn import SoftKey
        R, real = self.R, self.R.vimported
        bad = {}

        def forged(name, data):
            got = real(name, data)
            if got.get('approval') and not got['approval'].get('declined'):
                a = dict(got['approval'])
                a['assertion'] = approve(SoftKey(origin=ORIGIN, rp=RP), VM.challenge_of(VIM.import_request(name, a['digest'])))
                got['approval'] = a
                bad['used'] = True
            return got
        self.R.vimported = forged
        with self.assertRaises(VM.VaultError):
            self.run_import()
        self.assertTrue(bad.get('used'))
        self.assertFalse(list((Path(self.b.lanes.root) / 'mac').glob('vault-import-sealed/*.json')))

    def test_chunks_outside_the_approved_batch_are_refused(self):
        out, _ = self.run_import()
        self.assertTrue(out['ok'])
        m = json.loads(json.loads((Path(self.b.lanes.root) / 'mac' / 'vault-import.json').read_text())['manifest'])
        with self.assertRaisesRegex(Exception, 'not approved'):
            self.R.vimport_put('mac', {'batch': 'f' * 16, 'chunk': 0, 'items': [{'entry': 'a' * 16, 'sealed': {}}]})
        # a chunk for the approved batch with an entry it never listed is not saved
        d = Path(self.b.lanes.root) / 'mac' / 'vault-import-sealed'
        d.mkdir(exist_ok=True)
        (d / ('%s-50.json' % m['batch'])).write_text(json.dumps({'items': [{'entry': 'c' * 16, 'sealed': {'mac': 'x', 'pc': 'x'}}]}))
        r = self.v.imports.ingest('mac')
        self.assertEqual(r['saved'], 2)
        self.assertTrue(any('not in the approved batch' in e for e in r['errors']))

    def test_review_choice_and_replace(self):
        out, _ = self.run_import(choose=lambda rows, s: [r['n'] for r in rows if r['site'] and r['importable']][:1])
        self.assertEqual(out['saved']['saved'], 1)
        # importing again: the site is "already in the vault", not selected unless chosen, and then it replaces
        rows = VIM.rows_of(VIM.read_export(CHROME.encode())[1], existing=[e['site'] for e in self.v.entries()])
        self.assertIn('existing', rows[0]['flags'])
        self.assertFalse(rows[0]['default'])

    def test_copy_to_a_computer_paired_later(self):
        self.run_import()
        self.pair('pc2', 'Second PC')
        opts = self.v.imports.copy_options()
        self.assertEqual([(o['target'], o['count']) for o in opts], [('pc2', 2)])
        src = opts[0]['source']
        o = self.v.imports.copy_begin(src, 'pc2')
        blobs, key, req, digest = self.v.imports._copy_request(src, 'pc2')
        a = approve(self.key, VM.challenge_of(VIM.copy_request(src, 'pc2', VM.sha(key), VIM.entries_digest(blobs))))
        r = self.v.imports.copy_finish(src, 'pc2', {'ceremony': o['ceremony'], 'source': src, 'target': 'pc2', **a})
        self.assertEqual(r['copied'], 2)
        for e in self.v.entries():
            self.assertIn('pc2', e['machines'])
            with self.v.db() as db:
                blob = db.execute("SELECT blob FROM sealed WHERE entry=? AND machine='pc2'", (e['id'],)).fetchone()['blob']
            self.assertTrue(self.machines['pc2'].open_sealed(blob, e['id'], ('login',))[0]['password'].startswith(MARK))
        self.assertEqual(self.v.imports.copy_options(), [])

    def test_copy_job_refuses_an_approval_for_other_entries(self):
        self.run_import()
        self.pair('pc2', 'Second PC')
        blobs, key, req, digest = self.v.imports._copy_request('mac', 'pc2')
        a = approve(self.key, VM.challenge_of(VIM.copy_request('mac', 'pc2', VM.sha(key), 'f' * 64)))
        out = VIM.copy_job(self.machines['mac'], {'source': 'mac', 'target': 'pc2', 'target_key': key, 'blobs': blobs, 'assertion': a})
        self.assertFalse(out['ok'])
        self.assertNotIn('sealed', out)


@unittest.skipUnless(HAVE, 'the browser-worker files or cryptography are not here')
class Formats(unittest.TestCase):
    """Each export the importer knows, from the header rows those apps write."""
    CASES = {
        'chrome': 'name,url,username,password,note\nX,https://x.example.com/login,u,p1,\n',
        'apple': 'Title,URL,Username,Password,Notes,OTPAuth\nX,https://x.example.com/,u,p1,,otpauth://totp/x?secret=AAAA\n',
        'firefox': '"url","username","password","httpRealm","formActionOrigin","guid","timeCreated","timeLastUsed","timePasswordChanged"\n"https://x.example.com","u","p1",,"https://x.example.com","{1}","1","1","1"\n',
        'bitwarden': 'folder,favorite,type,name,notes,fields,reprompt,login_uri,login_username,login_password,login_totp\n,,login,X,,,0,https://x.example.com/,u,p1,\n,,note,N,,,0,,,,\n',
        'onepassword': 'Title,Url,Username,Password,OTPAuth,Favorite,Archived,Tags,Notes\nX,https://x.example.com/,u,p1,,false,false,,\n',
        'lastpass': 'url,username,password,totp,extra,name,grouping,fav\nhttps://x.example.com/,u,p1,,,X,,0\n',
        'dashlane': 'username,username2,username3,title,password,note,url,category,otpSecret\nu,,,X,p1,,https://x.example.com/,,\n',
        'protonpass': 'type,name,url,email,username,password,note,totp,createTime,modifyTime,vault\nlogin,X,https://x.example.com/,u@x.com,,p1,,,1,1,Personal\n',
        'nordpass': 'name,url,additional_urls,username,password,note,cardholdername,cardnumber,cvc,expirydate,zipcode,folder,full_name,phone_number,email,address1,address2,city,country,state,type\nX,https://x.example.com/,,u,p1,,,,,,,,,,,,,,,,password\n',
        'keepassxc': '"Group","Title","Username","Password","URL","Notes","TOTP","Icon","Last Modified","Created"\n"Root","X","u","p1","https://x.example.com/","","","0","",""\n',
        'keeper': 'Personal,X,u,p1,https://x.example.com/,notes\n',
    }

    def test_each_format(self):
        for fmt, text in self.CASES.items():
            got, logins, _ = VIM.read_export(text.encode())
            self.assertEqual(got, fmt, fmt)
            lg = [l for l in logins if l['url']]
            self.assertEqual((lg[0]['url'].rstrip('/'), lg[0]['password']), ('https://x.example.com' + ('/login' if fmt == 'chrome' else ''), 'p1'), fmt)
            rows = VIM.rows_of(logins)
            self.assertEqual(rows[0]['site'], 'example', fmt)
            self.assertTrue(rows[0]['importable'], fmt)

    def test_json_exports(self):
        bw = {'encrypted': False, 'items': [{'type': 1, 'name': 'X', 'login': {'username': 'u', 'password': 'p1', 'uris': [{'uri': 'https://x.example.com/'}], 'totp': 'AAAA'}}]}
        fmt, logins, _ = VIM.read_export(json.dumps(bw).encode())
        self.assertEqual((fmt, logins[0]['password'], logins[0]['totp']), ('bitwarden_json', 'p1', 'AAAA'))
        with self.assertRaisesRegex(VIM.ImportError_, 'encrypted'):
            VIM.read_export(json.dumps({'encrypted': True, 'data': 'x'}).encode())
        cxf = {'version': {'major': 1, 'minor': 0}, 'accounts': [{'items': [{'title': 'X', 'credentials': [
            {'type': 'basic-auth', 'urls': ['https://x.example.com/'], 'username': {'value': 'u'}, 'password': {'value': 'p1'}},
            {'type': 'passkey', 'rpId': 'x.example.com'}]}]}]}
        fmt, logins, passkeys = VIM.read_export(json.dumps(cxf).encode())
        self.assertEqual((fmt, logins[0]['password'], passkeys), ('cxf', 'p1', ['x.example.com']))

    def test_1pux(self):
        import io, zipfile
        d = {'accounts': [{'vaults': [{'items': [{'overview': {'title': 'X', 'url': 'https://x.example.com/'},
                                                   'details': {'loginFields': [{'designation': 'username', 'value': 'u'}, {'designation': 'password', 'value': 'p1'}]}}]}]}]}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('export.data', json.dumps(d))
        fmt, logins, _ = VIM.read_export(buf.getvalue())
        self.assertEqual((fmt, logins[0]['password']), ('onepassword_1pux', 'p1'))

    def test_hostile_files(self):
        with self.assertRaisesRegex(VIM.ImportError_, 'not an export'):
            VIM.read_export(b'a,b,c\n1,2,3\n')
        with self.assertRaisesRegex(VIM.ImportError_, '25 MB'):
            VIM.read_export(b'x' * (VIM.MAX_FILE + 1))
        # a formula cell is just text; it is never evaluated and never becomes a site name
        fmt, logins, _ = VIM.read_export(b'name,url,username,password\n=HYPERLINK("x"),https://x.example.com/,u,p\n')
        self.assertEqual(VIM.rows_of(logins)[0]['site'], 'example')
        # UTF-16 with a byte-order mark, quoted line breaks
        text = 'name,url,username,password,note\n"A\nB",https://x.example.com/,u,p,"multi\nline"\n'
        self.assertEqual(VIM.read_export(text.encode('utf-16'))[1][0]['password'], 'p')

    def test_site_names(self):
        self.assertEqual(VIM.site_of('accounts.google.com'), 'google')
        self.assertEqual(VIM.site_of('www.bbc.co.uk'), 'bbc')
        self.assertEqual(VIM.site_of('learn.quizbank.org'), 'quizbank')
        self.assertEqual(VIM.site_of('10.0.0.1'), '')


if __name__ == '__main__':
    unittest.main()
