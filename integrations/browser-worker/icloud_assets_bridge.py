"""The browser worker's side of the iCloud assets source: hands one bounded frame to the Windows helper and brings one back.

The worker runs in this Windows user's own Ubuntu (WSL2). The helper is a Windows program the owner installed for the same Windows
user (integrations/icloud-assets/windows). They talk over the helper's own standard input and output, a private pipe between two
processes of one person: no port, no file, no named endpoint another account could open.

What this module can start is fixed: the helper at its one install location, with the one word "serve". Nothing in a job names a
program, a path or an argument. It is off until the owner runs `browser_worker.py icloud-assets enable` at this computer. That
switch has a file of its own (icloud-assets.json, beside config.json), read for every job: turning it off counts at once, and the
running worker, which writes config.json from its own memory, cannot turn it on again.

On a Mac the same bridge starts the Mac companions (integrations/icloud-assets/macos), one for Apple Notes and one for iCloud Reminders,
under the same rules. Each has an install folder and a switch of its own (Reminders: icloud-reminders.json). A Mac that is only a home
browser has no companion and both switches are off: every request is then refused.
"""
import json
import os
import re
import select
import struct
import stat
import subprocess
import sys
import time

OPS = {'hello': (), 'list': ('bind', 'kind', 'root', 'query'), 'stat': ('bind', 'kind', 'root', 'item'),
       'hydrate': ('bind', 'kind', 'root', 'item', 'rev'), 'open': ('bind', 'kind', 'root', 'item', 'rev'),
       'chunk': ('bind', 'transfer', 'seq'), 'close': ('bind', 'transfer')}
MAX_REQUEST = 16 * 1024
MAX_REPLY = 1200 * 1024
WAIT_S = {'hydrate': 60, 'open': 50}
IDLE_S = 150                 # longer than a transfer lives in the helper
WHERE = '/AppData/Local/PROCURATOR/icloud-assets/procurator-icloud-assets.exe'
HELPER = re.compile(r'/[^\x00-\x1f]{1,200}' + re.escape(WHERE))


MAC_OPS = {'hello': (), 'notes.folders': ('bind',), 'notes.find': ('bind', 'query'), 'notes.item': ('bind', 'item'), 'notes.target': ('bind', 'item'),
           'notes.same': ('bind', 'folder', 'title'), 'notes.create': ('bind', 'folder', 'title', 'text'),
           'notes.append': ('bind', 'folder', 'item', 'rev', 'text')}
MAC_WAIT_S = {op: 55 for op in MAC_OPS if op != 'hello'}
MAC_HELPER = os.path.expanduser('~/Library/Application Support/PROCURATOR/icloud-assets/companion.py')
REMINDER_OPS = {'reminders.hello': (), 'reminders.lists': ('bind',), 'reminders.find': ('bind', 'list', 'show', 'query', 'when', 'from', 'to'),
                'reminders.item': ('bind', 'item'), 'reminders.same': ('bind', 'list', 'title'), 'reminders.create': ('bind', 'list', 'title', 'due', 'zone'),
                'reminders.edit': ('bind', 'list', 'item', 'rev', 'title'), 'reminders.reschedule': ('bind', 'list', 'item', 'rev', 'due', 'zone'),
                'reminders.complete': ('bind', 'list', 'item', 'rev'), 'reminders.reopen': ('bind', 'list', 'item', 'rev')}
REMINDER_WAIT_S = {op: 55 for op in REMINDER_OPS if op != 'reminders.hello'}
REMINDERS_HELPER = os.path.expanduser('~/Library/Application Support/PROCURATOR/icloud-reminders/reminders.py')


class BridgeError(Exception):
    pass


def canonical(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def helper_path(switch):
    """The installed helper when the owner switched this on here and the path is the one install location; else None."""
    try:
        with open(switch) as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    p = c.get('helper') if isinstance(c, dict) and c.get('enabled') is True else None
    return p if isinstance(p, str) and HELPER.fullmatch(p) and '/../' not in p else None


def write_switch(switch, value):
    tmp = switch + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(value, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, switch)


def find_helper(run=subprocess.run):
    """Where the helper is installed for this Windows user, as an Ubuntu path; None when it is not."""
    try:
        r = run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', "[Environment]::GetFolderPath('LocalApplicationData')"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        base = (r.stdout or '').strip()
        if r.returncode or not re.fullmatch(r'[A-Za-z]:\\[^\r\n]{1,200}', base):
            return None
        r = run(['wslpath', '-u', base], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    p = (r.stdout or '').strip() + WHERE[len('/AppData/Local'):]
    return p if HELPER.fullmatch(p) and os.path.isfile(p) else None


def own_file(path):
    """An installed Mac companion: at its one place, a file of this user that nobody else may change; else None."""
    try:
        st = os.lstat(path)
        return path if stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o022 else None
    except OSError:
        return None


def mac_helper():
    return own_file(MAC_HELPER)


def reminders_helper():
    return own_file(REMINDERS_HELPER)


def switched_on(switch):
    try:
        with open(switch) as f:
            c = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(c, dict) and c.get('enabled') is True


def mac_helper_on(switch):
    """The Notes companion, when the owner switched it on here."""
    return mac_helper() if switched_on(switch) else None


def reminders_helper_on(switch):
    return reminders_helper() if switched_on(switch) else None


class Bridge:
    OPS, WAIT_S, ON, HELLO = OPS, WAIT_S, staticmethod(helper_path), 'hello'

    def __init__(self, switch, spawn=subprocess.Popen, now=time.monotonic, path=None):
        self.switch, self.spawn, self.now = switch, spawn, now
        self.path = path or (lambda: self.ON(switch))
        self.proc, self.used = None, 0.0

    # ---------------------------------------------------------------- the helper's process
    def close(self):
        p, self.proc = self.proc, None
        if not p:
            return
        for f in (p.stdin, p.stdout):
            try:
                f.close()                    # the helper ends when its input does
            except OSError:
                pass
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=5)

    def tick(self):
        """Called from the worker's loop: an unused helper does not stay running."""
        if self.proc and (self.proc.poll() is not None or self.now() - self.used > IDLE_S):
            self.close()

    @staticmethod
    def argv(path, word):
        return [path, word]

    def _start(self, word='serve'):
        path = self.path()
        if not path or not os.path.isfile(path):
            raise BridgeError('off')
        self.proc = self.spawn(self.argv(path, word), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=os.path.dirname(path), bufsize=0)

    def _read(self, n, end):
        out, fd = bytearray(), self.proc.stdout.fileno()
        while len(out) < n:
            left = end - self.now()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                raise BridgeError('timeout')
            part = os.read(fd, min(65536, n - len(out)))
            if not part:
                raise BridgeError('failed')
            out += part
        return bytes(out)

    def exchange(self, frame, word='serve'):
        """One frame there, one frame back: a 4-byte length, then UTF-8 JSON."""
        body = canonical(frame)
        if len(body) > MAX_REQUEST:
            raise BridgeError('denied')
        if self.proc and (self.proc.poll() is not None or not self.path()):
            self.close()                     # it ended, or the owner switched this off
        if not self.proc:
            self._start(word)
        self.used, end = self.now(), self.now() + self.WAIT_S.get(frame['op'], 30)
        try:
            self.proc.stdin.write(struct.pack('>I', len(body)) + body)
            self.proc.stdin.flush()
            n = struct.unpack('>I', self._read(4, end))[0]
            if not 2 <= n <= MAX_REPLY:
                raise BridgeError('failed')
            reply = json.loads(self._read(n, end))
            if not isinstance(reply, dict) or reply.get('id') != frame['id']:
                raise BridgeError('failed')
            return reply
        except (OSError, ValueError):
            self.close()                     # out of step with the helper: start afresh next time
            raise BridgeError('failed') from None
        except BridgeError:
            self.close()
            raise

    # ---------------------------------------------------------------- one job
    def handle(self, job):
        f = job.get('frame')
        op = f.get('op') if isinstance(f, dict) else None
        if not isinstance(op, str) or op not in self.OPS or set(f) != {'v', 'id', 'op', *self.OPS[op]} or f['v'] != 1 \
                or not isinstance(f['id'], str) or not re.fullmatch(r'[a-f0-9]{16}', f['id']):
            return {'ok': False, 'error': 'denied'}
        try:
            return self.exchange(f)
        except BridgeError as e:
            return {'ok': False, 'error': str(e)}


class PythonBridge(Bridge):
    """A Mac companion is a Python file; the worker's own Python runs it, isolated from the worker's folder and environment."""
    @staticmethod
    def argv(path, word):
        return [sys.executable, '-I', '-B', path, word]


class RemindersBridge(PythonBridge):
    OPS, WAIT_S, ON, HELLO = REMINDER_OPS, REMINDER_WAIT_S, staticmethod(reminders_helper_on), 'reminders.hello'


class MacBridge(PythonBridge):
    """Apple Notes; and what is for Reminders goes to the bridge of its own, with its own switch and its own process."""
    OPS, WAIT_S, ON = MAC_OPS, MAC_WAIT_S, staticmethod(mac_helper_on)

    def __init__(self, switch, *a, reminders=None, **k):
        super().__init__(switch, *a, **k)
        self.reminders = reminders or RemindersBridge(reminders_switch(switch))

    def handle(self, job):
        f = job.get('frame')
        op = f.get('op') if isinstance(f, dict) else None
        if isinstance(op, str) and op.startswith('reminders.'):
            return self.reminders.handle(job)
        return super().handle(job)

    def tick(self):
        super().tick()
        self.reminders.tick()

    def close(self):
        super().close()
        self.reminders.close()


def reminders_switch(switch):
    return os.path.join(os.path.dirname(switch), 'icloud-reminders.json')


SAYS = {
    'where': ('The helper is not installed for this Windows user. Install it first: integrations/icloud-assets/windows/README.md',
              'El asistente de Windows no está instalado para este usuario. Instálelo primero: integrations/icloud-assets/windows/README.md'),
    'on': ('On. This computer passes iCloud file requests to the Windows helper, which answers only for what you paired there.',
           'Activado. Esta computadora pasa las solicitudes de archivos de iCloud al asistente de Windows, que solo responde por lo que usted vinculó allí.'),
    'off': ('Off. No iCloud file request reaches the Windows helper.', 'Desactivado. Ninguna solicitud de archivos de iCloud llega al asistente de Windows.'),
    'good': ('The pipe to the Windows helper works (synthetic items only; nothing of yours was read).',
             'La conexión con el asistente de Windows funciona (solo elementos de prueba; no se leyó nada suyo).'),
    'bad': ('The Windows helper did not answer the synthetic test: ', 'El asistente de Windows no respondió a la prueba: '),
}


MAC_SAYS = {
    'where': ('The Mac companion is not installed for this Mac user. Install it first: integrations/icloud-assets/macos/README.md',
              'El asistente de la Mac no está instalado para este usuario. Instálelo primero: integrations/icloud-assets/macos/README.md'),
    'on': ('On. This Mac passes Apple Notes requests to the companion, which answers only for the folders you paired there.',
           'Activado. Esta Mac pasa las solicitudes de Notas al asistente, que solo responde por las carpetas que usted vinculó allí.'),
    'off': ('Off. No Apple Notes request reaches the companion.', 'Desactivado. Ninguna solicitud de Notas llega al asistente.'),
    'good': ('The pipe to the companion works (nothing of yours was read).', 'La conexión con el asistente funciona (no se leyó nada suyo).'),
    'bad': ('The companion did not answer the synthetic test: ', 'El asistente no respondió a la prueba: '),
}


REMINDERS_SAYS = {
    'where': ('The Reminders companion is not installed for this Mac user. Install it first: integrations/icloud-assets/macos/README-reminders.md',
              'El asistente de Recordatorios no está instalado para este usuario. Instálelo primero: integrations/icloud-assets/macos/README-reminders.md'),
    'on': ('On. This Mac passes iCloud Reminders requests to the companion, which answers only for the lists you paired there.',
           'Activado. Esta Mac pasa las solicitudes de Recordatorios al asistente, que solo responde por las listas que usted vinculó allí.'),
    'off': ('Off. No Reminders request reaches the companion.', 'Desactivado. Ninguna solicitud de Recordatorios llega al asistente.'),
    'good': MAC_SAYS['good'], 'bad': MAC_SAYS['bad'],
}


def mac_command(argv, switch, spanish=False):
    if argv[:1] == ['reminders']:
        return command(argv[1:], reminders_switch(switch), spanish, find=reminders_helper, bridge=RemindersBridge, says=REMINDERS_SAYS)
    return command(argv, switch, spanish, find=mac_helper, bridge=MacBridge, says=MAC_SAYS)


def command(argv, switch, spanish=False, find=find_helper, bridge=Bridge, says=SAYS):
    """browser_worker.py icloud-assets enable | disable | status | diagnose, at this computer. On a Mac also "icloud-assets reminders enable" ..."""
    say = lambda k, more='': print('  ' + says[k][1 if spanish else 0] + more)
    word = argv[0] if len(argv) == 1 else ''
    if word == 'enable':
        path = find()
        if not path:
            say('where'); return 1
        write_switch(switch, {'enabled': True, 'helper': path}); say('on')
        return 0
    if word == 'disable':
        write_switch(switch, {'enabled': False}); say('off')
        return 0
    if word == 'status':
        say('on' if bridge.ON(switch) else 'off')
        return 0
    if word == 'diagnose':
        path = bridge.ON(switch) or find()
        if not path:
            say('where'); return 1
        b = bridge(switch, path=lambda: path)
        try:
            r = b.exchange({'v': 1, 'id': os.urandom(8).hex(), 'op': bridge.HELLO}, word='serve-synthetic')
            why = '' if r.get('ok') is True and (r.get('bind') or {}).get('pc') == 'synthetic' else 'failed'
        except BridgeError as e:
            why = str(e)
        finally:
            b.close()
        say('bad', why) if why else say('good')
        return 1 if why else 0
    print('usage: browser_worker.py icloud-assets [reminders] enable | disable | status | diagnose        (reminders: on a Mac)')
    return 2
