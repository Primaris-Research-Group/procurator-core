#!/usr/bin/env python3
"""PROCURATOR iCloud assets, Mac companion: Apple Notes, only the folders the owner picked at this Mac, for one PROCURATOR server.

  python3 companion.py probe                                what this Mac's Notes can be asked (reads its dictionary; opens no note)
  python3 companion.py pair --mac NAME --model MODEL [--write]   choose the account and folders; prints the code to compare
  python3 companion.py status | disable | enable | revoke
  python3 companion.py diagnose                             synthetic notes only; Notes itself is not started
  python3 companion.py serve                                started by the browser worker over a private pipe, never by hand

An ordinary program of one Mac user: no port, no service, nothing at login. It runs one other program for Notes, /usr/bin/osascript with
the fixed script beside this file (notes.js), and hands it values on standard input. Standard library only, Python 3.8 or later.

Requests name folders and notes by references this companion made (a keyed hash of Notes' own id, with a secret that never leaves this
Mac). A revision is such a hash of the whole note: title, text, formatting, attachments and date.
"""
import hashlib
import hmac
import html
import json
import os
import plistlib
import pwd
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unicodedata
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~/Library/Application Support/PROCURATOR/icloud-assets')
OSASCRIPT = ['/usr/bin/osascript', '-l', 'JavaScript', os.path.join(HERE, 'notes.js')]
NOTES_APP = '/System/Applications/Notes.app'
CAPABILITY = 'icloud-notes.v1'
HELLO = 'hello'
ACCOUNT, PLACES, SCOPE = 'notes_account', 'folders', 'notes'      # their names in the pairing; reminders.py runs a copy of this file with its own
MAX_REQUEST = 16 * 1024
MAX_REPLY = 1200 * 1024
MAX_FOLDERS = 10
ASK_S = 40                        # below the worker's own wait
START_S = 15                      # a write that has not started by then is not started: nobody would hear how it ended
OPS = {'hello': (), 'notes.folders': ('bind',), 'notes.find': ('bind', 'query'), 'notes.item': ('bind', 'item'), 'notes.target': ('bind', 'item'),
       'notes.same': ('bind', 'folder', 'title'), 'notes.create': ('bind', 'folder', 'title', 'text'),
       'notes.append': ('bind', 'folder', 'item', 'rev', 'text')}
WORDS = ('off', 'unpaired', 'mismatch', 'denied', 'stale', 'unsafe', 'read_only', 'permission', 'too_large', 'timeout', 'failed', 'unknown')
REF = re.compile(r'[a-f0-9]{32}')
CONTROL = re.compile(r'[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\ufffc]')
BINNED = ('recently deleted', 'eliminado', 'eliminados', 'eliminado recientemente', 'eliminadas recientemente', 'eliminados recientemente')


class Refusal(Exception):
    """One word from WORDS."""


def canonical(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def keyed(secret, *parts):
    return hmac.new(secret.encode(), canonical(list(parts)), hashlib.sha256).hexdigest()[:32]


# ---------------------------------------------------------------- Notes, through the one fixed script

def ask(cmd, **values):
    """One command to notes.js. After a write was started, anything but a clean answer is 'unknown'."""
    lost = 'unknown' if cmd in ('create', 'append') else 'failed'
    try:
        r = subprocess.run(OSASCRIPT, input=canonical({'cmd': cmd, **values}), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=ASK_S,
                           cwd='/', env={'HOME': os.path.expanduser('~'), 'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8'})
        a = json.loads(r.stdout.decode())
    except subprocess.TimeoutExpired:
        raise Refusal('unknown' if lost == 'unknown' else 'timeout') from None
    except (OSError, ValueError, RecursionError):
        raise Refusal(lost) from None
    if not isinstance(a, dict) or a.get('ok') is not True:
        word = a.get('error') if isinstance(a, dict) else None
        raise Refusal(word if word in WORDS else lost)
    return a.get('out')


NEEDED = {'application': {'account'}, 'account': {'id', 'name', 'folder'}, 'folder': {'id', 'name', 'shared', 'container', 'note'},
          'note': {'id', 'name', 'body', 'plaintext', 'modification date', 'password protected', 'shared', 'attachment'}}


def capabilities(app=None):
    """(Notes' version, what its scripting dictionary lacks of what this needs). Reads two files of the app; asks for no permission."""
    app = app or NOTES_APP
    try:
        with open(os.path.join(app, 'Contents', 'Info.plist'), 'rb') as f:
            info = plistlib.load(f)
        name = str(info.get('OSAScriptingDefinition') or 'Notes.sdef')
        if '/' in name:
            raise ValueError
        tree = ET.parse(os.path.join(app, 'Contents', 'Resources', name))
    except (OSError, ValueError, ET.ParseError, plistlib.InvalidFileException):
        return None, ['dictionary']
    has = {}
    for c in tree.iter():
        if c.tag in ('class', 'class-extension'):
            got = has.setdefault(c.get('name') or c.get('extends'), set())
            got.update(p.get('name') for p in c.iter('property'))
            got.update(e.get('type') for e in c.iter('element'))
            if c.tag == 'class' and c.get('inherits') in has:
                got.update(has[c.get('inherits')])
    missing = ['%s: %s' % (k, p) for k, want in NEEDED.items() for p in sorted(want - has.get(k, set()))]
    writable = [p.get('access', 'rw') for c in tree.iter('class') if c.get('name') == 'note' for p in c.iter('property') if p.get('name') == 'body']
    if not missing and writable != ['rw']:
        missing.append('note: body can be set')
    return str(info.get('CFBundleShortVersionString') or '?'), missing


# ---------------------------------------------------------------- text and Notes' HTML

def spaces(s):
    return s.replace('\u00a0', ' ')


def title_and_text(raw):
    """A note's first line is its title in Notes. The text is what follows; the whole when the first line is not the title."""
    name, text = spaces(raw['name']), spaces(raw['plaintext'])
    first, _, rest = text.partition('\n')
    return name, rest if first.strip() == name.strip() else text


class Lines(HTMLParser):
    """Notes' HTML as lines of (formatting, text), when it is nothing but plain lines and headings, bold and italic. Anything else (lists,
    check lists, tables, links, underlining, colours, attachments) cannot be written back for certain, and is Refusal('unsafe')."""
    INLINE = ('h1', 'h2', 'h3', 'b', 'i', 'span')

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.lines, self.line, self.open = [], None, []
        self.feed(source)
        self.close()
        if self.line is not None or self.open:
            raise Refusal('unsafe')

    def handle_starttag(self, tag, attrs):
        if tag == 'div' and self.line is None and not attrs:
            self.line = [[]]
        elif tag == 'br' and self.line is not None and not attrs:
            self.line.append([])
        elif tag in self.INLINE and self.line is not None and (not attrs or (tag == 'span' and len(attrs) == 1 and attrs[0][0] == 'style'
                                                                          and re.fullmatch(r'font-size: ?[0-9.]{1,6}px;?', attrs[0][1] or ''))):
            self.open.append((tag, attrs[0][1] if attrs else ''))
        else:
            raise Refusal('unsafe')

    def handle_endtag(self, tag):
        if tag == 'div' and self.line is not None and not self.open:
            if len(self.line) > 1 and not self.line[-1]:       # the <br> that only ends the line
                self.line.pop()
            self.lines += self.line
            self.line = None
        elif self.open and self.open[-1][0] == tag:
            self.open.pop()
        else:
            raise Refusal('unsafe')

    def handle_data(self, data):
        if self.line is None:
            if data.strip(' \t\r\n'):
                raise Refusal('unsafe')
        else:
            self.line[-1].append((tuple(self.open), spaces(data)))

    def _no(self, *_):
        raise Refusal('unsafe')
    handle_comment = handle_decl = handle_pi = unknown_decl = _no

    def plain(self):
        return '\n'.join(''.join(t for _, t in line) for line in self.lines)


def as_html(text):
    """Plain text as Notes' lines. Every character stays text: nothing in it can become a tag, and no space is lost."""
    keep = lambda s: re.sub(r'^ | $|(?<= ) | (?= )', '&nbsp;', html.escape(s, quote=False))
    return ''.join('<div>%s</div>\n' % (keep(s) or '<br>') for s in text.split('\n'))


def appendable(raw):
    """The note's lines when text can be added without losing anything, else Refusal('unsafe'). Adding means giving Notes the whole note back
    as HTML, so what that HTML does not carry would be gone: the plain text has to match it line for line, and what may be a tag, a
    mention or an attachment stops it."""
    text = spaces(raw['plaintext'])
    if raw['attachments'] != 0 or CONTROL.search(text) or re.search(r'(?:^|\s)[#@]\w', text):
        raise Refusal('unsafe')
    doc = Lines(raw['body'])
    if doc.plain() != text:
        raise Refusal('unsafe')
    return doc.lines


# ---------------------------------------------------------------- this Mac, this user, this Apple account

def this_mac():
    """The Mac's hardware id and the user, so that a copied pairing file is worth nothing elsewhere. None when macOS does not say."""
    try:
        out = subprocess.run(['/usr/sbin/ioreg', '-rd1', '-c', 'IOPlatformExpertDevice'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15).stdout.decode()
        m = re.search(r'"IOPlatformUUID" = "([0-9A-Fa-f-]{36})"', out)
        return [m.group(1), os.getuid(), pwd.getpwuid(os.getuid()).pw_name] if m else None
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return None


def this_account():
    """Which Apple account this Mac user is signed in to for iCloud, as macOS keeps it. Only ever used inside a keyed hash."""
    try:
        with open(os.path.expanduser('~/Library/Preferences/MobileMeAccounts.plist'), 'rb') as f:
            a = plistlib.load(f)['Accounts']
        return str(a[0]['AccountDSID']) if len(a) == 1 and a[0].get('AccountDSID') else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, plistlib.InvalidFileException):
        return None


def pairing_path():
    return os.path.join(HOME, 'pairing.json')


def load():
    """The pairing, or None. Unreadable, or open to another user of this Mac, means unpaired."""
    try:
        fd = os.open(pairing_path(), os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as f:
            st = os.fstat(f.fileno())
            if st.st_uid != os.getuid() or st.st_mode & 0o077:
                return None
            p = json.loads(f.read(1024 * 1024))
        ok = (isinstance(p, dict) and all(isinstance(p.get(k), str) and p[k] for k in ('secret', 'mac', 'model', 'user', 'account', ACCOUNT))
              and type(p.get('epoch')) is int and type(p.get('enabled')) is bool and type(p.get('write')) is bool
              and isinstance(p.get(PLACES), list) and 0 < len(p[PLACES]) <= MAX_FOLDERS and all(isinstance(f, str) for f in p[PLACES]))
        return p if ok else None
    except (OSError, ValueError, RecursionError):
        return None


def save(p):
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    os.chmod(HOME, 0o700)
    tmp = pairing_path() + '.' + secrets.token_hex(4)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(canonical(p))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, pairing_path())


def bind_of(p):
    return {'pc': p['mac'], 'user': p['user'], 'account': p['account'], 'epoch': p['epoch'], 'model': p['model']}


def scope_of(p):
    return {SCOPE: [keyed(p['secret'], 'folder', f) for f in p[PLACES]], 'write': p['write'], 'epoch': p['epoch']}


def live(secret, notes_account):
    """(user, account) as keyed hashes of what macOS says now; None for what it does not say."""
    mac, apple = this_mac(), this_account()
    return keyed(secret, 'user', mac) if mac else None, keyed(secret, 'account', apple, notes_account) if apple else None


def code_of(p):
    """The same code the server shows (windows.pairing_code)."""
    h = hashlib.sha256(b'procurator-icloud-assets-pair|' + canonical({'bind': bind_of(p), 'scope': scope_of(p)})).hexdigest()[:16].upper()
    return '-'.join(h[i:i + 4] for i in range(0, 16, 4))


# ---------------------------------------------------------------- one request

class Engine:
    def __init__(self, pairing=load, ask=ask, who=live, clock=time.monotonic):
        self.pairing, self.ask, self.who, self.clock = pairing, ask, who, clock

    def handle(self, f):
        rid = f.get('id') if isinstance(f, dict) and isinstance(f.get('id'), str) else ''
        try:
            return {'v': 1, 'id': rid, 'ok': True, **self._do(f)}
        except Refusal as e:
            return {'v': 1, 'id': rid, 'ok': False, 'error': str(e)}
        except Exception:                                     # before a write only: a write's own end is always a Refusal
            return {'v': 1, 'id': rid, 'ok': False, 'error': 'failed'}

    def _do(self, f):
        op = f.get('op') if isinstance(f, dict) else None
        if not isinstance(op, str) or op not in OPS or set(f) != {'v', 'id', 'op', *OPS[op]} or f['v'] != 1:
            raise Refusal('denied')
        if any(not isinstance(f[k], str) for k in OPS[op] if k != 'bind') or any(not REF.fullmatch(f[k]) for k in ('item', 'folder', 'list', 'rev') if k in f):
            raise Refusal('denied')
        p = self.pairing()                                    # read for every request: revoking and disabling count at once
        if not p:
            raise Refusal('unpaired')
        if self.who(p['secret'], p[ACCOUNT]) != (p['user'], p['account']):
            raise Refusal('mismatch')
        if op == HELLO:
            return {'cap': CAPABILITY, 'enabled': p['enabled'], 'bind': bind_of(p), 'scope': scope_of(p)}
        if not p['enabled']:
            raise Refusal('off')
        if canonical(f['bind']) != canonical(bind_of(p)):
            raise Refusal('mismatch')
        return getattr(self, op.replace('.', '_'))(p, f)

    # ---- references
    def _folder(self, p, ref):
        hits = [x for x in p[PLACES] if keyed(p['secret'], 'folder', x) == ref]
        if len(hits) != 1:
            raise Refusal('denied')
        return hits[0]

    def _note(self, p, ref, folder=None):
        """The one note this reference was made for, as it is now."""
        hits = [(x['id'], n) for x in self.ask('ids', account=p['notes_account'], folders=[folder] if folder else p['folders'])
                for n in x['notes'] if keyed(p['secret'], 'note', n) == ref]
        if len(hits) != 1:
            raise Refusal('denied')
        return self.ask('one', account=p['notes_account'], folder=hits[0][0], id=hits[0][1])

    def _row(self, p, raw, body=None):
        s = p['secret']
        closed = raw['locked'] is not False or raw['shared'] is not False
        title, text = ('', '') if closed else title_and_text(raw)
        rev = keyed(s, 'rev', *([raw['id'], 'closed'] if closed else [raw[k] for k in ('id', 'folder', 'name', 'plaintext', 'body', 'modified', 'attachments')]))
        return {'id': keyed(s, 'note', raw['id']), 'folder': keyed(s, 'folder', raw['folder']), 'title': title, 'body': text if body is None else body(text),
                'rev': rev, 'locked': raw['locked'] is not False, 'shared': raw['shared'] is not False}

    # ---- looking
    def notes_folders(self, p, f):
        return {'rows': [{'id': keyed(p['secret'], 'folder', x['id']), 'name': x['name'], 'shared': x['shared'] is not False}
                         for x in self.ask('folders', account=p['notes_account'], folders=p['folders'])]}

    def notes_find(self, p, f):
        q = f['query'].strip()
        if not 0 < len(q) <= 100:
            raise Refusal('denied')
        got = self.ask('find', account=p['notes_account'], folders=p['folders'], query=q)
        return {'rows': [self._row(p, r, lambda text: around(text, q)) for r in got['rows']], 'hidden': got['hidden'], 'truncated': got['truncated']}

    def notes_item(self, p, f):
        return {'rows': [self._row(p, self._note(p, f['item']))]}

    def notes_target(self, p, f):
        raw = self._note(p, f['item'])
        if raw['locked'] is False and raw['shared'] is False:
            appendable(raw)
        return {'rows': [self._row(p, raw)]}

    def notes_same(self, p, f):
        folder = self._folder(p, f['folder'])
        return {'rows': [self._row(p, raw, lambda text: '') for raw in self.ask('titled', account=p['notes_account'], folder=folder, title=f['title'])]}

    # ---- writing
    def _writable(self, p, f):
        if not p['write']:
            raise Refusal('read_only')
        t = f['text']
        if not t.strip() or CONTROL.search(t) or '\u00a0' in t or len(t) > 8000:
            raise Refusal('denied')
        return self._folder(p, f['folder'])

    def notes_create(self, p, f):
        folder, title = self._writable(p, f), f['title']
        if not title or title != title.strip() or CONTROL.search(title) or '\n' in title or len(title) > 100:
            raise Refusal('denied')
        head = as_html(title).replace('<div>', '<div><h1>').replace('</div>', '</h1></div>')
        raw = self.ask('create', account=p['notes_account'], folder=folder, html=head + as_html(f['text']))
        return {'item': self._done(p, raw, folder)['id']}

    def notes_append(self, p, f):
        folder = self._writable(p, f)
        if not f['text'].startswith('\n'):
            raise Refusal('denied')
        began, was = self.clock(), self._note(p, f['item'], folder)
        row = self._row(p, was)
        if row['locked'] or row['shared']:
            raise Refusal('denied')
        if row['rev'] != f['rev']:
            raise Refusal('stale')
        lines = appendable(was)
        if self.clock() - began > START_S:
            raise Refusal('timeout')
        raw = self.ask('append', account=p['notes_account'], folder=folder, was=was, html=as_html(f['text'][1:]))
        done = self._done(p, raw, folder)
        try:
            kept = Lines(raw['body']).lines[:len(lines)] == lines
        except Refusal:
            kept = False
        if not kept or done['id'] != f['item']:               # it was written, and what stood there before does not look the same
            raise Refusal('unknown')
        return {'item': done['id']}

    def _done(self, p, raw, folder):
        try:
            if raw['folder'] == folder and raw['locked'] is False and raw['shared'] is False:
                return self._row(p, raw)
        except (KeyError, TypeError, AttributeError):
            pass
        raise Refusal('unknown')

    # ---- the pipe
    def serve(self, inp, out):
        """A 4-byte length and JSON, there and back, until the pipe closes. A frame that cannot be one ends it."""
        while True:
            head = inp.read(4)
            if len(head) != 4:
                return
            n = struct.unpack('>I', head)[0]
            if not 2 <= n <= MAX_REQUEST:
                return
            raw = inp.read(n)
            if len(raw) != n:
                return
            try:
                f = json.loads(raw.decode())
            except (ValueError, RecursionError):
                return
            r = self.handle(f)
            body = canonical(r)
            if len(body) > MAX_REPLY:
                body = canonical({'v': 1, 'id': r['id'], 'ok': False, 'error': 'too_large'})
            out.write(struct.pack('>I', len(body)) + body)
            out.flush()


def around(text, q):
    """The part of a text a search is about: enough to see why it was found, not the note."""
    at = found_at(text, q)
    return text[max(0, at - 100):at + len(q) + 200] if at >= 0 else text[:300]


def found_at(text, q):
    """Where the words are in the text itself, whatever their case and accents: as notes.js and the server look for them. -1: not there."""
    folded, places = [], []
    for i, c in enumerate(text):
        for x in unicodedata.normalize('NFKD', c):
            if not unicodedata.combining(x):
                for y in x.casefold():
                    folded.append(y); places.append(i)
    want = ''.join(x for x in unicodedata.normalize('NFKD', q) if not unicodedata.combining(x)).casefold()
    at = ''.join(folded).find(want) if want else -1
    return places[at] if at >= 0 else -1


# ---------------------------------------------------------------- the owner, at this Mac

def spanish():
    v = os.environ.get('PROCURATOR_LANG') or ''
    if not v and sys.platform == 'darwin':
        try:
            m = re.search(r'[A-Za-z]{2}', subprocess.run(['/usr/bin/defaults', 'read', '-g', 'AppleLanguages'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10).stdout.decode())
            v = m.group(0) if m else ''
        except (OSError, ValueError, subprocess.SubprocessError):
            v = ''
    return (v or os.environ.get('LC_ALL') or os.environ.get('LANG') or 'en').lower().startswith('es')


ES = [False]


def say(en, es, code=0):
    print('  ' + (es if ES[0] else en))
    return code


def stop(en, es):
    return say('STOPPED: ' + en, 'DETENIDO: ' + es, 1)


def probe():
    version, missing = capabilities()
    if missing:
        return stop('This Mac\'s Notes does not offer what this needs: ' + ', '.join(missing), 'Notas en esta Mac no ofrece lo necesario: ' + ', '.join(missing))
    return say('Notes %s offers everything this needs. No note was opened.' % version, 'Notas %s ofrece todo lo necesario. No se abrió ninguna nota.' % version)


def choose(prompt, most, read):
    """Numbers the owner typed, as positions; [] when they are not a choice."""
    print(prompt, end=' ', flush=True)
    words = re.split(r'[\s,]+', read().strip())
    if not all(re.fullmatch(r'[0-9]{1,4}', w) and 0 < int(w) <= most for w in words) or len(set(words)) != len(words):
        return []
    return [int(w) - 1 for w in words]


def pair(argv, read=lambda: sys.stdin.readline(), ask=ask, now=time.time):
    opts, write, rest = {}, False, list(argv)
    while rest:
        w = rest.pop(0)
        if w == '--write':
            write = True
        elif w in ('--mac', '--model') and rest:
            opts[w[2:]] = rest.pop(0)
        else:
            return stop('Unknown option: ' + w, 'Opción desconocida: ' + w)
    if not re.fullmatch(r'[a-z0-9-]{1,20}', opts.get('mac', '')) or not re.fullmatch(r'[A-Za-z0-9._:/-]{2,64}', opts.get('model', '')):
        return stop('Give this Mac\'s name on your server and the model that may read these notes: --mac NAME --model MODEL',
                    'Indique el nombre de esta Mac en su servidor y el modelo que puede leer estas notas: --mac NOMBRE --model MODELO')
    if probe():
        return 1
    say('macOS now asks whether this program may control Notes. Allow it if you want to go on.', 'macOS pregunta ahora si este programa puede controlar Notas. Permítalo si desea continuar.')
    try:
        accounts = ask('accounts')
    except Refusal as e:
        if str(e) == 'permission':
            return stop('macOS did not allow it. System Settings > Privacy & Security > Automation.', 'macOS no lo permitió. Ajustes del Sistema > Privacidad y seguridad > Automatización.')
        return stop('Notes did not answer (%s). Open Notes once and try again.' % e, 'Notas no respondió (%s). Abra Notas una vez e inténtelo de nuevo.' % e)
    for i, a in enumerate(accounts):
        print('   %2d  %s' % (i + 1, a['name']))
    got = choose('  ' + ('Which is your iCloud account? One number:' if not ES[0] else '¿Cuál es su cuenta de iCloud? Un número:'), len(accounts), read)
    if len(got) != 1:
        return stop('Nothing was chosen. Nothing changed.', 'No se eligió nada. No cambió nada.')
    acct = accounts[got[0]]
    folders = [f for f in acct['folders'] if f['shared'] is False and f['name'].strip().lower() not in BINNED]
    for i, f in enumerate(folders):
        print('   %2d  %s' % (i + 1, f['name']))
    got = choose('  ' + ('Which folders, up to 10? Folders inside them are not included. Numbers:' if not ES[0] else '¿Qué carpetas, hasta 10? Las carpetas que contienen no se incluyen. Números:'), len(folders), read)
    if not 0 < len(got) <= MAX_FOLDERS:
        return stop('Nothing was chosen. Nothing changed.', 'No se eligió nada. No cambió nada.')
    say('New notes and text at the end of notes: ' + ('ALLOWED, each one after you approve it.' if write else 'not allowed (pair with --write to allow them).'),
        'Notas nuevas y texto al final de notas: ' + ('PERMITIDO, cada vez después de que usted lo apruebe.' if write else 'no permitido (vincule con --write para permitirlo).'))
    say('Is all of this yours alone, in your own iCloud account? Type PRIVATE to confirm.', '¿Todo esto es solo suyo, en su propia cuenta de iCloud? Escriba PRIVADO para confirmar.')
    if read().strip() not in ('PRIVATE', 'PRIVADO'):
        return stop('Not confirmed. Nothing changed.', 'Sin confirmar. No cambió nada.')
    old, secret = load(), secrets.token_hex(32)
    user, account = live(secret, acct['id'])
    if not user or not account:
        return stop('macOS did not say which Mac or which iCloud account this is. Nothing changed.', 'macOS no indicó qué Mac o qué cuenta de iCloud es esta. No cambió nada.')
    # The scope version only grows, also when the old pairing is gone: seconds since 2025 as its floor.
    p = {'secret': secret, 'mac': opts['mac'], 'model': opts['model'], 'user': user, 'account': account, 'notes_account': acct['id'],
         'folders': [folders[i]['id'] for i in got], 'write': write, 'enabled': True, 'epoch': max(old['epoch'] + 1 if old else 1, int(now()) - 1735689600)}
    save(p)
    say('Saved on this Mac. Nothing can be read until you accept this Mac on your server. Compare this code there:',
        'Guardado en esta Mac. No se puede leer nada hasta que acepte esta Mac en su servidor. Compare allí este código:')
    print('\n      ' + code_of(p) + '\n')
    return 0


def status():
    p = load()
    if not p:
        return say('Not paired.', 'Sin vincular.')
    say('On.' if p['enabled'] else 'Off.', 'Activado.' if p['enabled'] else 'Desactivado.')
    say('Mac %s, model %s, scope version %d, %d picked, writing %s' % (p['mac'], p['model'], p['epoch'], len(p[PLACES]), 'allowed' if p['write'] else 'not allowed'),
        'Mac %s, modelo %s, versión del alcance %d, %d elegidas, escritura %s' % (p['mac'], p['model'], p['epoch'], len(p[PLACES]), 'permitida' if p['write'] else 'no permitida'))
    say('Code ' + code_of(p), 'Código ' + code_of(p))
    if live(p['secret'], p[ACCOUNT]) != (p['user'], p['account']):
        return say('The Mac, the user or the iCloud account changed since: every request is refused. Pair again.', 'La Mac, el usuario o la cuenta de iCloud cambiaron: se rechaza toda solicitud. Vuelva a vincular.', 1)
    return 0


def switch(on):
    p = load()
    if not p:
        return say('Not paired.', 'Sin vincular.', 1 if on else 0)
    save({**p, 'enabled': on})
    return say('On.' if on else 'Off. Every request is refused from now on.', 'Activado.' if on else 'Desactivado. Desde ahora se rechaza toda solicitud.')


def revoke():
    try:
        os.unlink(pairing_path())
    except FileNotFoundError:
        pass
    return say('Revoked. What you picked and every reference are forgotten here; nothing else was touched.', 'Revocado. Lo que eligió y todas las referencias se olvidaron aquí; no se tocó nada más.')


# ---------------------------------------------------------------- the synthetic diagnostic

SYNTHETIC = {'secret': 'synthetic', 'mac': 'synthetic', 'model': 'synthetic', 'user': 'a' * 32, 'account': 'b' * 32, 'notes_account': 'acct', 'folders': ['f1'],
             'write': True, 'enabled': True, 'epoch': 1}


def synthetic_engine():
    """The engine without a Mac, a user or Notes: enough to answer hello over the pipe."""
    def no_notes(*_a, **_k):
        raise Refusal('failed')
    return Engine(lambda: SYNTHETIC, no_notes, lambda *_: (SYNTHETIC['user'], SYNTHETIC['account']))


def diagnose():
    """The engine and notes.js, run by this Mac's own osascript against made-up notes in a file (harness.js). Notes is not started."""
    say('Synthetic notes only: Notes is not started and none of your notes is read.', 'Solo notas de prueba: Notas no se inicia y no se lee ninguna nota suya.')
    failures = []

    def check(what, ok):
        print(('  PASS  ' if ok else '  FAIL  ') + what)
        if not ok:
            failures.append(what)
    here, folder = globals(), tempfile.mkdtemp(prefix='procurator-notes-')
    real = OSASCRIPT
    try:
        here['OSASCRIPT'] = real[:-1] + [os.path.join(HERE, 'harness.js'), os.path.join(HERE, 'notes.js'), os.path.join(folder, 'world.json')]
        with open(os.path.join(folder, 'world.json'), 'w') as f:
            json.dump({'accounts': [{'id': 'acct', 'name': 'Synthetic', 'folders': [{'id': 'f1', 'name': 'Synthetic folder', 'notes': [
                {'id': 'n1', 'html': '<div><h1>Trip</h1></div>\n<div>stay</div>\n'}, {'id': 'n2', 'html': '<div><h1>Trip</h1></div>\n<div>SECRET</div>\n', 'locked': True},
                {'id': 'n3', 'html': '<div><h1>List</h1></div>\n<ul><li>one</li></ul>\n'}]}]}]}, f)
        e = Engine(lambda: SYNTHETIC, ask, lambda *_: (SYNTHETIC['user'], SYNTHETIC['account']))

        def go(op, **k):
            return e.handle({'v': 1, 'id': '0' * 16, 'op': op, 'bind': bind_of(SYNTHETIC), **k})
        found = go('notes.find', query='trip')
        check('notes are found by title and text', found.get('ok') is True and len(found['rows']) == 1)
        check('a locked note is left out', found.get('hidden') == 1 and 'SECRET' not in json.dumps(found))
        if failures:
            return 1
        note, folder_ref = found['rows'][0], scope_of(SYNTHETIC)['notes'][0]
        put = lambda rev, text: go('notes.append', folder=folder_ref, item=note['id'], rev=rev, text=text)
        check('text is added at the end', put(note['rev'], '\ntwo  <b>&amp;').get('ok') is True and go('notes.item', item=note['id'])['rows'][0]['body'] == 'stay\ntwo  <b>&amp;')
        check('the same revision is not used twice', put(note['rev'], '\nthree').get('error') == 'stale')
        check('a list is not rewritten', go('notes.target', item=keyed('synthetic', 'note', 'n3')).get('error') == 'unsafe')
        made = go('notes.create', folder=folder_ref, title='Plan', text='Line one')
        check('a new note is made and read back', made.get('ok') is True and go('notes.item', item=made['item'])['rows'][0]['body'] == 'Line one')
        check('the pairing code is the one the server computes', code_of(SYNTHETIC) == '8E64-5DFD-6AC6-0221')     # the same value as in Core's tests
    finally:
        here['OSASCRIPT'] = real
        shutil.rmtree(folder, ignore_errors=True)
    return say('Some checks failed.', 'Algunas comprobaciones fallaron.', 1) if failures else say('All good.', 'Todo bien.')


def main(argv):
    ES[0] = argv[:1] not in (['serve'], ['serve-synthetic']) and spanish()
    word, alone = argv[0] if argv else '', len(argv) == 1
    if word == 'diagnose' and alone:
        return diagnose()
    if word == 'serve-synthetic' and alone:
        synthetic_engine().serve(sys.stdin.buffer, sys.stdout.buffer)
        return 0
    if os.geteuid() == 0:
        return stop('Run it as your normal Mac user, not with sudo.', 'Ejecútelo con su usuario normal de la Mac, no con sudo.')
    if word == 'serve' and alone:
        Engine().serve(sys.stdin.buffer, sys.stdout.buffer)
        return 0
    if word == 'pair':
        return pair(argv[1:])
    known = {'probe': probe, 'status': status, 'enable': lambda: switch(True), 'disable': lambda: switch(False), 'revoke': revoke}
    if word in known and alone:
        return known[word]()
    print('usage: companion.py probe | pair --mac NAME --model MODEL [--write] | status | disable | enable | revoke | diagnose')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
