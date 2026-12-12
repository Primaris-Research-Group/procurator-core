"""0.57.4 (plan B1): a computer joins with the dashboard's join code and one phone approval adds its relay key AND pairs its vault.

Real parts: the dashboard over real HTTP (its public /join routes), machine_join.Joins, the vault and passkeys with a software
passkey, the computer's own code (browser_worker.cmd_join with vault_machine.Machine). The root applier is replaced by a
recorder that writes the key line the way bin/machine.py does, into a temporary authorized_keys.
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'browser-worker'))
sys.path.insert(0, str(HERE.parent.parent / 'bin'))

import dashboard
import machine_join as MJ
import test_signin_vault as TSV

try:
    import browser_worker as BW
    import vault_machine as VM
    from test_vault_machine import approve
    VM.crypto()
    HAVE = True
except Exception:
    HAVE = False

SSH = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI' + 'J' * 43


@unittest.skipUnless(HAVE, 'the browser-worker files or cryptography are not here')
class JoinEndToEnd(unittest.TestCase):
    machine = TSV.Vault.machine

    def setUp(self):
        TSV.Vault.setUp(self)
        self.t[0] = __import__('time').time()
        os.environ['PROCURATOR_VAULT_NO_KEYCHAIN'] = '1'
        root = Path(self.tmp.name)
        self.auth = root / 'authorized_keys'
        self.applied = []
        import machine as M

        def applier(action, payload, timeout_s=240):
            self.applied.append((action, payload))
            return {'ok': True, 'how': M.add_key(self.auth, payload['name'], payload['ssh_key'], '/opt/x/bin/build-relay.py')}
        hk = root / 'ssh'; hk.mkdir()
        (hk / 'ssh_host_ed25519_key.pub').write_text('ssh-ed25519 AAAAHOSTKEY root@box\n')
        self.dash.joins = MJ.Joins(self.v, applier, root, host_keys_dir=hk, now=lambda: self.t[0], applier_ready=lambda: True)
        self.srv = dashboard.Server(('127.0.0.1', 0), dashboard.handler_for(self.dash))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.shutdown)
        # the computer
        self.home = root / 'computer'; self.home.mkdir()
        (self.home / 'key.pub').write_text(SSH + ' procurator-browser\n')
        self.cfg = self.home / 'config.json'
        self.cfg.write_text(json.dumps({'label': 'Test Mac', 'relay': ['ssh', '-i', str(self.home / 'key'), '-o', 'StrictHostKeyChecking=accept-new', 'root@203.0.113.10']}))
        self.vm = VM.Machine(str(self.home / 'vault'), now=lambda: self.t[0])
        self.patches = [(BW, 'CONFIG', str(self.cfg)), (BW, 'BASE', str(self.home))]
        self.saved = [(o, k, getattr(o, k)) for o, k, _ in self.patches]
        for o, k, v in self.patches:
            setattr(o, k, v)
        self.addCleanup(lambda: [setattr(o, k, v) for o, k, v in self.saved])
        BW.vault_machine = lambda: self.vm

    def http(self, url, body=None, timeout=25):
        """join_http over plain HTTP to the test server (the real one uses curl over HTTPS)."""
        path = url.split('/assistant/dashboard', 1)[1]
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=5)
        h = {'X-Procurator-Join': '1'}
        if body is not None:
            h['Content-Type'] = 'application/json'
        c.request('POST' if body is not None else 'GET', '/assistant/dashboard' + path, body=json.dumps(body) if body is not None else None, headers=h)
        out = json.loads(c.getresponse().read() or b'{}')
        if not out.get('ok'):
            raise RuntimeError(out.get('error'))
        return out

    def owner(self, decline=False):
        p = self.dash.joins.pending()
        self.assertEqual(len(p), 1)
        if decline:
            return self.dash.joins.decline(p[0]['id'])
        o = self.dash.joins.begin(p[0]['id'])
        fp = self.vm._offer['fingerprint']
        a = approve(self.key, VM.challenge_of(VM.pair_request(p[0]['machine'], fp)))
        return self.dash.joins.finish(p[0]['id'], {'ceremony': o['ceremony'], **a})

    def join(self, line, decline=False):
        said = []
        state = {}

        def wait(_):
            if 'done' not in state:
                state['done'] = self.owner(decline)
        import builtins
        real = builtins.print
        builtins.print = lambda *a, **k: said.append(' '.join(str(x) for x in a))
        try:
            rc = BW.cmd_join([line], wait=wait, http=self.http, timeout_s=20)
        finally:
            builtins.print = real
        return rc, '\n'.join(said)

    def test_one_approval_adds_the_key_and_pairs_the_vault(self):
        from unittest import mock
        p = mock.patch.object(BW.platform, 'system', return_value='Linux')     # the default name is a PC's, on any machine that runs the test
        p.start(); self.addCleanup(p.stop)
        line = self.dash.joins.mint()['line']
        rc, said = self.join(line.replace('127.0.0.1', 'box.example.com'))
        self.assertEqual(rc, 0, said)
        self.assertEqual(self.applied[0][0], 'machine_add')
        self.assertEqual(self.applied[0][1]['name'], 'pc')                       # the default name on Linux/WSL is pc
        self.assertIn('procurator-browser-pc', self.auth.read_text())
        self.assertEqual(self.vm.state()['machine'], 'pc')                        # the computer verified the approval itself
        with self.v.db() as db:
            self.assertEqual([r['name'] for r in db.execute("SELECT name FROM machines WHERE state='paired'")], ['pc'])
        self.assertEqual(json.loads(self.cfg.read_text())['name'], 'pc')
        c = json.loads(self.cfg.read_text())
        self.assertIn('StrictHostKeyChecking=yes', c['relay'])
        self.assertIn('UserKnownHostsFile=%s' % (self.home / 'known_hosts'), c['relay'])
        self.assertEqual(c['relay'][-1].split('@')[0], 'root')
        self.assertIn('ssh-ed25519 AAAAHOSTKEY', (self.home / 'known_hosts').read_text())
        self.assertIn('Pairing code:', said)
        # the code is single use
        with self.assertRaisesRegex(RuntimeError, 'No join code is active'):
            self.http('https://x/assistant/dashboard/join', {'code': line.split()[1], 'name': 'pc', 'ssh_key': SSH})

    def test_declined_adds_nothing(self):
        line = self.dash.joins.mint()['line']
        rc, said = self.join(line, decline=True)
        self.assertEqual(rc, 1)
        self.assertIn('Declined', said)
        self.assertEqual(self.applied, [])
        self.assertFalse((self.vm.state() or {}).get('machine'))

    def test_wrong_codes_burn_the_code_and_names_do_not_collide(self):
        good = self.dash.joins.mint()['code']
        for _ in range(MJ.MAX_TRIES):
            with self.assertRaisesRegex(RuntimeError, 'not the one on the dashboard'):
                self.http('https://x/assistant/dashboard/join', {'code': 'AAAA-AAAA-AAAA', 'name': 'mac', 'ssh_key': SSH})
        with self.assertRaisesRegex(RuntimeError, 'No join code is active'):
            self.http('https://x/assistant/dashboard/join', {'code': good, 'name': 'mac', 'ssh_key': SSH})
        # 'mac' is already a lane in this test box: a new Mac becomes mac-2
        (Path(self.b.lanes.root) / 'mac').mkdir(parents=True, exist_ok=True)
        (Path(self.b.lanes.root) / 'mac' / 'hello.json').write_text(json.dumps({'name': 'mac', 'seen_at': self.t[0] * 1000}))
        o = self.http('https://x/assistant/dashboard/join', {'code': self.dash.joins.mint()['code'], 'name': 'mac', 'ssh_key': SSH})
        self.assertEqual(o['machine'], 'mac-2')
        self.assertEqual(o['ssh']['host_keys'], ['ssh-ed25519 AAAAHOSTKEY'])
        # the status needs the offer's secret
        with self.assertRaisesRegex(RuntimeError, 'No such join'):
            self.http('https://x/assistant/dashboard/join/%s/status?s=wrong' % o['offer'])

    def test_the_approval_binds_the_ssh_key(self):
        """A server that swaps the SSH key after the owner saw the offer cannot reuse the approval."""
        line = self.dash.joins.mint()['line']
        o = self.http('https://x/assistant/dashboard/join', {'code': line.split()[1], 'name': 'pc', 'ssh_key': SSH})
        vpub, fp = self.vm.pair_offer(o['machine'], {'origin': o['origin'], 'passkeys': o['passkeys']})
        self.http('https://x/assistant/dashboard/join/%s/vault' % o['offer'], {'secret': o['secret'], 'vault_key': vpub})
        b = self.dash.joins.begin(o['offer'])
        with self.dash.joins.db() as db:
            db.execute('UPDATE offers SET ssh_key=? WHERE id=?', ('ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI' + 'K' * 43, o['offer']))
        a = approve(self.key, VM.challenge_of(VM.pair_request(o['machine'], fp)))
        with self.assertRaisesRegex(ValueError, 'changed while you were approving'):
            self.dash.joins.finish(o['offer'], {'ceremony': b['ceremony'], **a})
        self.assertEqual(self.applied, [])

    def test_join_routes_need_the_installer_header(self):
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=5)
        c.request('POST', '/assistant/dashboard/join', body='{}', headers={'Content-Type': 'application/json'})
        self.assertEqual(c.getresponse().status, 400)


class ApplyMachineAdd(unittest.TestCase):
    def test_the_root_applier_registers_the_key(self):
        import setup_core
        import machine as M
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / 'bin').mkdir()
            (root / 'integrations' / 'builder').mkdir(parents=True)
            src = HERE.parent / 'builder' / 'build-relay.py'
            (root / 'integrations' / 'builder' / 'build-relay.py').write_bytes(src.read_bytes())
            (root / 'bin' / 'machine.py').write_bytes((HERE.parent.parent / 'bin' / 'machine.py').read_bytes())
            box = setup_core.Box(root)
            os.environ['PROCURATOR_AUTHORIZED_KEYS'] = str(root / 'ak')
            os.environ['PROCURATOR_LANES_DIR'] = str(root / 'lanes')      # never the server's real /var/lib (Dec 11: refused on the Mac)
            try:
                sys.modules.pop('machine', None)
                out = setup_core.apply_request({'action': 'machine_add', 'name': 'pc', 'ssh_key': SSH}, box)
            finally:
                os.environ.pop('PROCURATOR_AUTHORIZED_KEYS', None)
                os.environ.pop('PROCURATOR_LANES_DIR', None)
                sys.modules.pop('machine', None)
            self.assertEqual(out, {'ok': True, 'how': 'added'})
            self.assertIn('--browser pc', (root / 'ak').read_text())
            with self.assertRaises(setup_core.SetupError):
                setup_core.apply_request({'action': 'machine_add', 'name': 'Bad Name', 'ssh_key': SSH}, box)


if __name__ == '__main__':
    unittest.main()
