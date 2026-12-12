"""1.8.1 (web 0.57.5): the Vault page starts a password import or a pairing on a computer; a page opens there (no terminal)."""
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import browser_worker as BW

try:
    import vault_import as VI
    import vault_machine as VM
    VM.crypto()
    HAVE = True
except Exception:
    HAVE = False

CSV = b'name,url,username,password,note\nExample,https://example.com/login,me@example.com,s3cret!,\nBank,https://www.chase.com,me,x,\n'


def get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.read()


def post(url, body, headers=None):
    req = urllib.request.Request(url, data=body, method='POST', headers=headers or {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b'{}')


class LocalPageHost(unittest.TestCase):
    def test_loopback_off_wsl_and_this_ubuntus_address_under_wsl(self):
        with mock.patch.object(BW.os.path, 'exists', return_value=False):
            self.assertEqual(BW.local_page_host(), '127.0.0.1')
        class R:
            stdout = '172.25.10.7 fe80::1 10.0.0.2\n'
        with mock.patch.object(BW.os.path, 'exists', side_effect=lambda p: p == '/mnt/c/Windows'), mock.patch.object(BW.subprocess, 'run', return_value=R()):
            self.assertEqual(BW.local_page_host(), '172.25.10.7')

    def test_a_page_answers_only_under_its_token(self):
        p = BW.LocalPage({('GET', '/state'): lambda b, h: {'x': 1}}, '<html>__TOKEN__</html>', host='127.0.0.1')
        try:
            base = p.url.rsplit('/', 1)[0]
            self.assertIn(p.token.encode(), get(p.url))
            self.assertEqual(json.loads(get(p.url + '/state')), {'x': 1})
            with self.assertRaises(urllib.error.HTTPError):
                get(base + '/nottoken/state')
            with self.assertRaises(urllib.error.HTTPError):
                get(base + '/')
        finally:
            p.close()


@unittest.skipUnless(HAVE, 'vault files or cryptography missing')
class ImportFromTheDashboard(unittest.TestCase):
    def session(self, run, found=()):
        opened = []
        s = BW.ImportSession(object(), lambda c, d: {}, finder=lambda: list(found), opener=opened.append, host='127.0.0.1', run=run)
        self.addCleanup(s.page.close)
        return s, opened

    def wait_state(self, s, want, t=5):
        end = time.time() + t
        while time.time() < end and s.state != want:
            time.sleep(0.05)
        self.assertEqual(s.state, want, s.msgs)

    def test_upload_review_approve_done_without_a_terminal(self):
        seen = {}

        def run(m, rc, data, never, choose, say):
            seen['data'] = data
            fmt, logins, pk = VI.read_export(data)
            rows = VI.rows_of(logins, never=never)
            chosen = choose(rows, VI.summary(rows, pk))
            if chosen is None:
                return {'stopped': True}
            say('Import of %d login prepared (csv file). Code: AB12-CD34' % len(chosen))
            return {'ok': True, 'sent': len(chosen), 'saved': {'saved': len(chosen), 'finished': True}}
        s, opened = self.session(run)
        s.start()
        self.assertEqual(opened, [s.url])
        self.assertEqual(json.loads(get(s.url + '/state'))['state'], 'pick')
        self.assertTrue(post(s.url + '/upload', CSV, {'Content-Type': 'application/octet-stream', 'X-Name': 'Chrome%20Passwords.csv'})['ok'])
        self.wait_state(s, 'review')
        st = json.loads(get(s.url + '/state'))
        self.assertNotIn(b's3cret', get(s.url + '/state'))                   # the page never carries a password
        importable = [r['n'] for r in st['rows'] if r['importable']]
        self.assertTrue(importable)
        self.assertFalse(any(r['importable'] for r in st['rows'] if 'chase' in r['host']))   # banks are never imported
        post(s.url + '/choose', json.dumps({'chosen': importable}).encode())
        self.wait_state(s, 'done')
        self.assertEqual(seen['data'], CSV)
        self.assertIn('Saved 1 of 1', ' '.join(s.msgs))
        self.assertEqual(json.loads(get(s.url + '/state'))['name'], 'Chrome Passwords.csv')

    def test_a_file_found_in_downloads_is_offered_and_can_be_deleted_after(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'Chrome Passwords.csv')
        open(p, 'wb').write(CSV)
        s, _ = self.session(lambda m, rc, data, never, choose, say: {'ok': True, 'sent': 1, 'saved': {'saved': 1}}, found=[p])
        s.start()
        st = json.loads(get(s.url + '/state'))
        self.assertEqual([f['name'] for f in st['found']], ['Chrome Passwords.csv'])
        post(s.url + '/use', b'{"n": 0}')
        self.wait_state(s, 'done')
        self.assertTrue(json.loads(get(s.url + '/state'))['can_delete'])
        post(s.url + '/delete', b'{}')
        self.assertFalse(os.path.exists(p))
        self.assertFalse(post(s.url + '/use', b'{"n": 5}').get('ok'))

    def test_a_bad_file_goes_back_to_choosing_and_cancel_stops(self):
        def run(m, rc, data, never, choose, say):
            if data.startswith(b'junk'):
                raise VI.ImportError_('This is not a password export.')
            return {'stopped': True} if choose([], {'total': 0, 'importable': 0, 'authenticator_keys': 0}) is None else {'ok': True, 'sent': 0}
        s, _ = self.session(run)
        s.start()
        post(s.url + '/upload', b'junk', {'Content-Type': 'application/octet-stream'})
        self.wait_state(s, 'pick')
        self.assertIn('not a password export', ' '.join(s.msgs))
        post(s.url + '/upload', CSV, {'Content-Type': 'application/octet-stream'})
        self.wait_state(s, 'review')
        post(s.url + '/choose', b'{"chosen": null}')
        self.wait_state(s, 'stopped')


@unittest.skipUnless(HAVE, 'vault files or cryptography missing')
class Jobs(unittest.TestCase):
    def test_the_worker_opens_the_page_once_and_shows_it_again(self):
        w = BW.Worker.__new__(BW.Worker)
        w.cfg = {}

        class V:
            def paired(self):
                return True
        w.vault = V()
        made = []

        class Fake:
            def __init__(self, *a, **k):
                self.url, self.found, self.live = 'http://127.0.0.1:1/t', [], True
                made.append(self)

            def start(self):
                return self

            def alive(self):
                return self.live
        BW.LOCAL_TASKS.clear()
        with mock.patch.object(BW, 'ImportSession', Fake), mock.patch.object(BW, 'open_local') as op:
            self.assertEqual(w.vault_job({'op': 'vault', 'action': 'import_open'}), {'ok': True, 'opened': True, 'found': 0})
            self.assertEqual(w.vault_job({'op': 'vault', 'action': 'import_open'}), {'ok': True, 'already': True})
            op.assert_called_once_with('http://127.0.0.1:1/t')
            made[0].live = False
            self.assertTrue(w.vault_job({'op': 'vault', 'action': 'import_open'})['opened'])
        self.assertEqual(len(made), 2)

    def test_pairing_shows_the_code_here_and_finishes_with_the_approval(self):
        calls = []

        class M:
            def pair_offer(self, machine, owner):
                return 'PUB', 'ab' * 32

            def pair_finish(self, approval):
                calls.append(('finish', approval))

        def rc(cmd, d):
            calls.append((cmd, d))
            if cmd == 'vpair':
                return {'machine': 'mac', 'owner': {'origin': 'https://x', 'passkeys': []}}
            return {'approval': {'a': 1}} if sum(1 for c in calls if c[0] == 'vpaired') > 1 else {}
        s = BW.PairSession(M(), rc, opener=lambda u: None, host='127.0.0.1', wait=lambda t: None)
        self.addCleanup(s.page.close)
        st = json.loads(get(s.url + '/state'))
        self.assertEqual((st['state'], st['code'], st['machine']), ('waiting', VM.show('ab' * 32), 'mac'))
        s.work()
        self.assertEqual(s.state, 'done')
        self.assertIn(('vpair', {'public_key': 'PUB'}), calls)
        self.assertIn(('finish', {'a': 1}), calls)


if __name__ == '__main__':
    unittest.main()
