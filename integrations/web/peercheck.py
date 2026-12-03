"""0.55.1 (H1): who may use an owner (approval) socket.

The approval sockets are root:1000 0660 so that the gateway container (uid 1000) can open them. Until 0.55.1 the only thing
that made a call privileged was which socket path was opened, so anything running as uid 1000 inside the gateway container
(a shell the model might be given one day, by a changed tools profile) could approve its own actions.

Now the broker asks the kernel who connected (SO_PEERCRED) and answers on an owner socket only:
  - root on the server itself (the owner's scripts: site-signin.sh, the deploy checks, one broker calling the other), or
  - the gateway's own main process: the first process the gateway container's init started. A shell, a script or a
    daemon started later inside the container (even one re-parented to init after its parent exits) is refused, and so is
    anything run with "docker exec" (its parent is outside the container).

0.55.2: the container's init may come in two layers. On the live server Compose's "init: true" puts docker-init at the
container's process 1, and the image's own entrypoint is "tini -s", so the gateway is process 8, the first child of tini
(process 7), and 0.55.1 refused it. A second init counts as part of the container's init only when it is a known init
program (INIT_NAMES), it is the first process the container's process 1 started, and nothing but process 1 sits above it.
The gateway is then that init's first child. A process tini adopts later (it is a subreaper, -s) started after the gateway
and stays refused, as does anything the gateway starts and anything behind a non-init parent (a shell entrypoint).

PROCURATOR_OWNER_PEER_CHECK=log (in the broker's environment on the server, which the model cannot reach) answers anyway and
logs the refusal: an escape hatch for the owner if a future gateway image starts differently. The default is enforce.
Standard library only. The same file is installed with the web broker and with the mail broker (a test keeps them equal).
"""
import os
import socket
import struct
import threading
import time

PROC = '/proc'
MODE_ENV = 'PROCURATOR_OWNER_PEER_CHECK'
GATEWAY_UID = 1000                     # the gateway container's user (OpenClaw's "node"); the sockets' group
PING, STATUS = 'owner_peer_ping', 'owner_peer_status'
# 0.55.2: init programs that may sit between the container's process 1 and the gateway (the name the kernel shows in
# /proc/PID/status). Compose's init: true is docker-init (tini under another name); images ship tini, dumb-init or catatonit.
INIT_NAMES = frozenset({'tini', 'tini-static', 'docker-init', 'dumb-init', 'catatonit'})


def peer(sock):
    """(pid, uid, gid) of the process that connected, from the kernel."""
    raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i'))
    return struct.unpack('3i', raw)


def _status(pid, proc):
    out = {}
    with open(os.path.join(proc, str(pid), 'status')) as f:
        for line in f:
            k, _, v = line.partition(':')
            out[k] = v.strip()
    return out


def _start(pid, proc):
    """Start time in clock ticks since boot (field 22 of /proc/PID/stat); the name in field 2 may hold spaces."""
    with open(os.path.join(proc, str(pid), 'stat')) as f:
        s = f.read()
    return int(s[s.rindex(')') + 2:].split()[19])


def _children(ppid, proc):
    try:
        with open(os.path.join(proc, str(ppid), 'task', str(ppid), 'children')) as f:
            return [int(x) for x in f.read().split()]
    except OSError:
        kids = []
        for d in os.listdir(proc):
            if d.isdigit():
                try:
                    if int(_status(int(d), proc).get('PPid', '-1')) == ppid:
                        kids.append(int(d))
                except (OSError, ValueError):
                    pass
        return kids


def _first_child(ppid, pid, proc):
    """The child of ppid that started first (start time, then process number); pid is counted even if not listed yet."""
    kids = _children(ppid, proc)
    if pid not in kids:
        kids.append(pid)
    return min(kids, key=lambda k: (_start(k, proc), k))


def _second_init(ppid, pst, proc):
    """0.55.2: True when the caller's parent is a second init layer: a known init program (INIT_NAMES) that the container's
    process 1 started first. Only one layer: the init's own parent must be process 1 of the same container."""
    if pst.get('Name', '') not in INIT_NAMES:
        return False
    gpid = int(pst.get('PPid', '0'))
    if gpid <= 0:
        return False
    grand = _status(gpid, proc).get('NSpid', '').split()
    if len(grand) != 2 or grand[-1] != '1':
        return False
    return _first_child(gpid, ppid, proc) == ppid


def check(pid, uid, proc=PROC, gateway_uid=GATEWAY_UID):
    """(kind, why): kind is 'root', 'gateway' or None (refused). why names the caller and never holds anything secret."""
    if pid <= 0:
        return None, 'no peer process'
    try:
        st = _status(pid, proc)
        nspid = st.get('NSpid', str(pid)).split()
        if len(nspid) == 1:
            return ('root', 'root on the server') if uid == 0 else (None, 'a process on the server that is not root (uid %d)' % uid)
        if len(nspid) != 2:
            return None, 'a process in a namespace nested inside a container'
        if uid != gateway_uid:
            return None, 'a container process running as uid %d, not the gateway user' % uid
        ppid = int(st.get('PPid', '0'))
        if ppid <= 0:
            return None, 'a process with no parent'
        pst = _status(ppid, proc)
        parent = pst.get('NSpid', '').split()
        if len(parent) != 2:
            return None, 'process %s inside the container, started by another process there (or by docker exec), not the gateway' % nspid[-1]
        layer = parent[-1] != '1'
        if layer and not _second_init(ppid, pst, proc):
            return None, 'process %s inside the container, started by another process there (or by docker exec), not the gateway' % nspid[-1]
        if _first_child(ppid, pid, proc) != pid:
            return None, 'process %s inside the container, started after the gateway' % nspid[-1]
        if layer:
            return 'gateway', 'the gateway (process %s in its container, under %s, process %s)' % (nspid[-1], pst.get('Name', 'init'), parent[-1])
        return 'gateway', 'the gateway (process %s in its container)' % nspid[-1]
    except (OSError, ValueError, KeyError, IndexError) as e:
        return None, 'a caller that could not be identified (%s)' % type(e).__name__


class Gate:
    """One per owner socket. admit() runs before a request is read; answer() handles the two check actions."""

    def __init__(self, name, proc=PROC, mode=None, log=None):
        self.name, self.proc = name, proc
        m = str(mode if mode is not None else os.environ.get(MODE_ENV, 'enforce')).strip().lower()
        self.mode = m if m in ('enforce', 'log') else 'enforce'
        self.last = {'gateway': None, 'root': None, 'refused': None}
        self.lock = threading.Lock()
        self.log = log or (lambda line: print(line, flush=True))

    def admit(self, sock):
        try:
            pid, uid, _gid = peer(sock)
            kind, why = check(pid, uid, self.proc)
        except (OSError, AttributeError, struct.error) as e:
            kind, why = None, 'a caller whose credentials could not be read (%s)' % type(e).__name__
        now = time.time()
        with self.lock:
            prev = self.last['refused']
            self.last[kind or 'refused'] = {'at': round(now, 1), 'why': why}
        if kind is None and (prev is None or prev['why'] != why or now - prev['at'] > 300):
            self.log('[owner-socket] %s: refused %s%s' % (self.name, why, ' (log mode: answered anyway)' if self.mode == 'log' else ''))
        if kind == 'gateway' and (self.last.get('_logged') != why):
            self.last['_logged'] = why
            self.log('[owner-socket] %s: admitted %s' % (self.name, why))
        return (kind is not None or self.mode == 'log'), why

    def refusal(self, why):
        return ('This is the owner socket of the %s broker. It answers only the gateway itself or root on the server; this '
                'caller is %s. Owner commands come from the owner in Telegram.' % (self.name, why))

    def answer(self, action, why):
        if action == PING:
            return {'admitted': why}
        if action == STATUS:
            with self.lock:
                return {'mode': self.mode, 'last_gateway': self.last['gateway'], 'last_root': self.last['root'],
                        'last_refused': self.last['refused']}
        return None
