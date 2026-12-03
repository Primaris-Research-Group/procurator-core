"""0.55.1 (H1): the owner sockets answer only the gateway's own process or root on the server.
0.55.2: also when the gateway sits under a second init (docker-init, then the image's tini -s), as on the live server."""
import os
import socket
import tempfile
import unittest
from pathlib import Path

import peercheck as P

HERE = Path(__file__).resolve().parent


class FakeProc:
    """A small /proc: status (PPid, NSpid), stat (start time) and the children file."""
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.kids = {}

    def add(self, pid, ppid, nspid, start, name='node', children_file=True):
        d = os.path.join(self.root, str(pid))
        os.makedirs(os.path.join(d, 'task', str(pid)), exist_ok=True)
        with open(os.path.join(d, 'status'), 'w') as f:
            f.write('Name:\t%s\nPPid:\t%d\nNSpid:\t%s\n' % (name, ppid, '\t'.join(str(x) for x in nspid)))
        with open(os.path.join(d, 'stat'), 'w') as f:
            f.write('%d (%s) S %d ' % (pid, name, ppid) + ' '.join(['0'] * 17) + ' %d 0 0\n' % start)
        self.kids.setdefault(ppid, []).append(pid)
        for p, ks in self.kids.items():
            cf = os.path.join(self.root, str(p), 'task', str(p))
            if os.path.isdir(cf) and children_file:
                with open(os.path.join(cf, 'children'), 'w') as f:
                    f.write(' '.join(map(str, ks)))
        return pid


class Check(unittest.TestCase):
    def setUp(self):
        self.p = FakeProc()
        add = self.p.add
        add(90, 1, [90], 10, 'containerd-shim')                # on the server
        add(100, 90, [100, 1], 20, 'docker-init')              # the container's init
        self.gateway = add(101, 100, [101, 7], 21)            # the gateway: init's first child
        self.shell = add(160, 101, [160, 40], 500, 'sh')      # a shell the gateway started (an exec tool)
        self.orphan = add(170, 100, [170, 41], 600)           # a later process re-parented to init
        self.execd = add(180, 90, [180, 50], 700)             # docker exec: its parent is the shim
        self.host = add(200, 1, [200], 30, 'python3')         # a process on the server

    def check(self, pid, uid):
        return P.check(pid, uid, self.p.root)

    def test_the_gateway_is_admitted(self):
        self.assertEqual(self.check(self.gateway, 1000)[0], 'gateway')

    def test_root_on_the_server_is_admitted_and_others_on_the_server_are_not(self):
        self.assertEqual(self.check(self.host, 0)[0], 'root')
        self.assertIsNone(self.check(self.host, 1000)[0])

    def test_a_shell_the_gateway_started_is_refused(self):
        kind, why = self.check(self.shell, 1000)
        self.assertIsNone(kind); self.assertIn('started by another process', why)

    def test_a_later_process_re_parented_to_init_is_refused(self):
        kind, why = self.check(self.orphan, 1000)
        self.assertIsNone(kind); self.assertIn('after the gateway', why)

    def test_docker_exec_is_refused(self):
        self.assertIsNone(self.check(self.execd, 1000)[0])

    def test_root_inside_a_container_is_refused(self):
        self.assertIsNone(self.check(self.gateway, 0)[0])

    def test_a_nested_namespace_is_refused(self):
        self.p.add(190, 101, [190, 60, 1], 800)
        self.assertIsNone(self.check(190, 1000)[0])

    def test_an_unknown_process_is_refused(self):
        self.assertIsNone(self.check(99999, 1000)[0])
        self.assertIsNone(self.check(0, 0)[0])

    def test_without_the_children_file_the_scan_finds_the_same(self):
        for p in (100,):
            os.remove(os.path.join(self.p.root, str(p), 'task', str(p), 'children'))
        self.assertEqual(self.check(self.gateway, 1000)[0], 'gateway')
        self.assertIsNone(self.check(self.orphan, 1000)[0])

    def test_start_time_decides_not_the_process_number(self):   # process numbers wrap; a later process can have a lower one
        self.p.add(95, 100, [95, 3], 900)
        self.assertIsNone(self.check(95, 1000)[0]); self.assertEqual(self.check(self.gateway, 1000)[0], 'gateway')

    def test_a_name_with_spaces_and_brackets_does_not_move_the_start_time(self):
        self.p.add(210, 1, [210], 4242, 'odd) name (x')
        self.assertEqual(P._start(210, self.p.root), 4242)


class SecondInit(unittest.TestCase):
    """0.55.2: the live server's tree (Dec 2 2026): Compose's init: true (docker-init, process 1) in front of the image's own
    entrypoint "tini -s" (process 7); the gateway is process 8, tini's first child, with its own workers below it."""
    def setUp(self):
        self.p = FakeProc()
        add = self.p.add
        add(90, 1, [90], 10, 'containerd-shim')
        add(100, 90, [100, 1], 20, 'docker-init')
        self.tini = add(101, 100, [101, 7], 21, 'tini')
        self.gateway = add(102, 101, [102, 8], 22)
        self.worker = add(103, 102, [103, 643], 400)           # spawn-broker/worker.js, started by the gateway
        self.helper = add(104, 103, [104, 3857], 450)          # google-output/index.cjs, further down
        self.adopted = add(105, 101, [105, 900], 600)          # an orphan tini adopted (it is a subreaper, -s)
        self.at_init = add(106, 100, [106, 901], 610)          # an orphan re-parented to process 1
        self.execd = add(107, 90, [107, 950], 700)             # docker exec

    def check(self, pid, uid=1000):
        return P.check(pid, uid, self.p.root)

    def test_the_gateway_under_tini_is_admitted(self):
        kind, why = self.check(self.gateway)
        self.assertEqual(kind, 'gateway'); self.assertIn('process 8', why); self.assertIn('tini, process 7', why)

    def test_what_the_gateway_starts_is_refused(self):
        for pid in (self.worker, self.helper):
            kind, why = self.check(pid)
            self.assertIsNone(kind); self.assertIn('started by another process', why)

    def test_an_orphan_tini_adopted_is_refused(self):
        kind, why = self.check(self.adopted)
        self.assertIsNone(kind); self.assertIn('after the gateway', why)

    def test_an_orphan_re_parented_to_process_1_is_refused(self):
        kind, why = self.check(self.at_init)
        self.assertIsNone(kind); self.assertIn('after the gateway', why)

    def test_docker_exec_and_root_in_the_container_are_refused(self):
        self.assertIsNone(self.check(self.execd)[0])
        self.assertIsNone(self.check(self.gateway, 0)[0])

    def test_a_parent_that_is_not_an_init_program_is_refused(self):   # a shell entrypoint, or a node launcher
        for name in ('sh', 'node', 'bash'):
            p = FakeProc()
            p.add(100, 90, [100, 1], 20, 'docker-init'); p.add(101, 100, [101, 7], 21, name); p.add(102, 101, [102, 8], 22)
            self.assertIsNone(P.check(102, 1000, p.root)[0], name)

    def test_an_init_program_started_later_is_not_the_containers_init(self):
        self.p.add(110, 100, [110, 960], 800, 'tini')          # a "tini" started after the gateway, re-parented to process 1
        self.p.add(111, 110, [111, 961], 801)
        kind, why = self.check(111)
        self.assertIsNone(kind); self.assertIn('started by another process', why)

    def test_only_one_init_layer(self):
        p = FakeProc()
        p.add(100, 90, [100, 1], 20, 'docker-init'); p.add(101, 100, [101, 7], 21, 'tini')
        p.add(102, 101, [102, 8], 22, 'tini'); p.add(103, 102, [103, 9], 23)
        self.assertIsNone(P.check(103, 1000, p.root)[0])

    def test_tini_s_first_child_is_the_gateway_even_with_a_lower_process_number_later(self):   # numbers wrap; start time decides
        self.p.add(99, 101, [99, 2], 5000)
        self.assertIsNone(self.check(99)[0]); self.assertEqual(self.check(self.gateway)[0], 'gateway')

    def test_without_the_children_file_the_scan_finds_the_same(self):
        for pid in (100, 101):
            os.remove(os.path.join(self.p.root, str(pid), 'task', str(pid), 'children'))
        self.assertEqual(self.check(self.gateway)[0], 'gateway')
        self.assertIsNone(self.check(self.adopted)[0])

    def test_the_init_names_are_the_known_init_programs(self):
        self.assertEqual(P.INIT_NAMES, {'tini', 'tini-static', 'docker-init', 'dumb-init', 'catatonit'})


class GateTests(unittest.TestCase):
    def setUp(self):
        self.lines = []

    def gate(self, mode=None, result=('gateway', 'the gateway (process 7 in its container)')):
        g = P.Gate('web', mode=mode, log=self.lines.append)
        self.orig = P.check
        P.check = lambda pid, uid, proc=None: result
        self.addCleanup(setattr, P, 'check', self.orig)
        orig_peer = P.peer      # the kernel's answer is stood in for: macOS has no SO_PEERCRED (the brokers run on Linux)
        P.peer = lambda sock: (4242, 1000, 1000)
        self.addCleanup(setattr, P, 'peer', orig_peer)
        return g

    def test_admits_records_and_answers_status(self):
        g = self.gate()
        a, b = socket.socketpair()
        ok, why = g.admit(a)
        self.assertTrue(ok); self.assertEqual(g.answer(P.PING, why), {'admitted': why})
        st = g.answer(P.STATUS, why)
        self.assertEqual(st['mode'], 'enforce'); self.assertEqual(st['last_gateway']['why'], why); self.assertIsNone(st['last_refused'])
        self.assertIsNone(g.answer('approve', why))
        a.close(); b.close()

    def test_refuses_in_enforce_mode_and_logs_once(self):
        g = self.gate(result=(None, 'process 40 inside the container, started after the gateway'))
        a, b = socket.socketpair()
        self.assertFalse(g.admit(a)[0]); self.assertFalse(g.admit(a)[0])
        self.assertEqual(len([x for x in self.lines if 'refused' in x]), 1)
        self.assertIn('owner socket', g.refusal('x')); self.assertEqual(g.answer(P.STATUS, '')['last_refused']['why'], 'process 40 inside the container, started after the gateway')
        a.close(); b.close()

    def test_log_mode_answers_anyway_and_says_so(self):
        g = self.gate(mode='log', result=(None, 'process 40 inside the container, started after the gateway'))
        a, b = socket.socketpair()
        self.assertTrue(g.admit(a)[0]); self.assertIn('log mode', self.lines[-1])
        a.close(); b.close()

    def test_without_peer_credentials_the_caller_is_refused(self):   # fails closed (a platform without SO_PEERCRED)
        g = P.Gate('web', log=self.lines.append)
        orig = P.peer; P.peer = lambda sock: (_ for _ in ()).throw(AttributeError('SO_PEERCRED'))
        self.addCleanup(setattr, P, 'peer', orig)
        a, b = socket.socketpair(); self.addCleanup(a.close); self.addCleanup(b.close)
        ok, why = g.admit(a)
        self.assertFalse(ok); self.assertIn('could not be read', why)

    def test_an_unknown_mode_means_enforce(self):
        self.assertEqual(P.Gate('web', mode='off', log=self.lines.append).mode, 'enforce')

    @unittest.skipUnless(hasattr(socket, 'SO_PEERCRED'), 'Linux only (the brokers run on the Linux server; macOS has no SO_PEERCRED)')
    def test_the_real_kernel_answers_for_this_process(self):
        a, b = socket.socketpair()
        pid, uid, _gid = P.peer(a)
        self.assertEqual(pid, os.getpid()); self.assertEqual(uid, os.getuid())
        a.close(); b.close()


class SameFileForBothBrokers(unittest.TestCase):
    def test_the_web_and_mail_copies_are_identical(self):
        other = HERE.parent / ('mail' if HERE.name == 'web' else 'web') / 'peercheck.py'
        if not other.exists():
            self.skipTest('the other broker is not in this tree')
        self.assertEqual((HERE / 'peercheck.py').read_bytes(), other.read_bytes())


if __name__ == '__main__':
    unittest.main()
