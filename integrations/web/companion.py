"""0.59.0 (Apple track C, Companion v1): the box's side of the Mac Companion protocol (integrations/companion/PROTOCOL.md).

The box never runs anything on the Mac. A job is a signed envelope written to the Mac's lane like a browser job
(Lanes.submit, op "apple"); the browser worker hands it to the Companion app over a local socket and returns the Companion's
signed answer. The Companion is the only program on the Mac that holds Full Disk Access and the Reminders, Calendar,
Contacts and Automation grants.

Every job is signed with this machine's pairing key and expires; every answer must be signed with the same key and answer
this job. A program on the Mac that is not the Companion can neither make it act nor fake its answers.

This module does not decide what the model may do: the tools that call it carry their risk class in the connector manifest,
and a message is sent only through the existing outbound review (approval_hash is made after the owner's approval, never
from the model's request). Standard library only.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

PROTOCOL = 1
KEY_BYTES = 32
TTL = 60
SECRETS = Path(os.environ.get('PROCURATOR_SECRETS', '/var/lib/procurator-web/secrets'))
MACHINE = re.compile(r'^[a-z0-9-]{1,20}$')
JOB_ID = re.compile(r'^[0-9a-f]{16}$')
HEX64 = re.compile(r'^[0-9a-f]{64}$')
ITEM_ID = re.compile(r'^[\x21-\x7e]{1,200}$')                      # the Companion's own ids: printable, no spaces
HANDLE = re.compile(r'^(?:\+[1-9][0-9]{6,14}|[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24})$')
ISO = re.compile(r'^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?$')
LINK = re.compile(r'(?i)https?://|\bwww\.')
APPS = ('reminders', 'notes', 'calendar', 'contacts', 'messages_read', 'messages_send')
DEFAULT_SWITCHES = {'reminders': True, 'notes': True, 'calendar': True, 'contacts': True, 'messages_read': False, 'messages_send': False}
ERRORS = ('bad_signature', 'bad_job', 'wrong_machine', 'expired', 'replayed', 'unknown_op', 'app_off', 'bad_args', 'not_approved',
          'recipient_not_allowed', 'permission_missing', 'not_found', 'busy', 'failed')
LOCAL_ERRORS = ('unreachable', 'unsupported')        # the only answers the worker gives unsigned
ANSWER_MAX = 2 * 1024 * 1024


class CompanionError(ValueError):
    """A refusal or fault, with a kind the tools turn into words for the model."""
    def __init__(self, kind, detail=''):
        super().__init__(kind + (': ' + detail if detail else ''))
        self.kind, self.detail = kind, detail


# ---------- arguments ----------
def _text(v, n, name, empty=False):
    if not isinstance(v, str) or len(v) > n or (not empty and not v.strip()) or '\x00' in v:
        raise CompanionError('bad_args', '%s must be text of at most %d characters' % (name, n))
    return v

def _opt(args, key, check):
    return {} if args.get(key) is None else {key: check(args[key])}

def _int(v, lo, hi, name):
    if type(v) is not int or not lo <= v <= hi:
        raise CompanionError('bad_args', '%s must be a whole number from %d to %d' % (name, lo, hi))
    return v

def _id(v, name='id'):
    if not isinstance(v, str) or not ITEM_ID.match(v):
        raise CompanionError('bad_args', name + ' must be an id from an earlier read')
    return v

def _iso(v, name):
    if not isinstance(v, str) or not ISO.match(v):
        raise CompanionError('bad_args', name + ' must be an ISO 8601 date or time')
    return v

def _days_between(a, b):
    import datetime
    d = lambda s: datetime.date.fromisoformat(s[:10])
    return (d(b) - d(a)).days

def _events(a):
    out = {'from': _iso(a.get('from'), 'from'), 'to': _iso(a.get('to'), 'to')}
    n = _days_between(out['from'], out['to'])
    if not 0 <= n <= 62:
        raise CompanionError('bad_args', 'a calendar read covers at most 62 days, from before to')
    return out

def _message(a):
    to, text = a.get('to'), _text(a.get('text'), 2000, 'text')
    if not isinstance(to, str) or not HANDLE.match(to):
        raise CompanionError('bad_args', 'to must be a phone number in international form (+13055550142) or an email address')
    if LINK.search(text):
        raise CompanionError('bad_args', 'messages with links are not sent in this version')
    return {'to': to, 'text': text}

# op: (switch, argument check). The check returns the clean arguments, and refuses anything else.
OPS = {
    'status': (None, lambda a: {}),
    'reminders.lists': ('reminders', lambda a: {}),
    'reminders.list': ('reminders', lambda a: {'list': _id(a.get('list'), 'list'), **_opt(a, 'due_within_days', lambda v: _int(v, 1, 365, 'due_within_days'))}),
    'reminders.add': ('reminders', lambda a: {'list': _id(a.get('list'), 'list'), 'title': _text(a.get('title'), 200, 'title'),
                                              **_opt(a, 'due', lambda v: _iso(v, 'due')), **_opt(a, 'notes', lambda v: _text(v, 2000, 'notes', True))}),
    'reminders.complete': ('reminders', lambda a: {'id': _id(a.get('id'))}),
    'notes.search': ('notes', lambda a: {'query': _text(a.get('query'), 100, 'query'), **_opt(a, 'folder', lambda v: _text(v, 100, 'folder')),
                                         **_opt(a, 'modified_since', lambda v: _iso(v, 'modified_since'))}),
    'notes.read': ('notes', lambda a: {'id': _id(a.get('id'))}),
    'notes.create': ('notes', lambda a: {'title': _text(a.get('title'), 200, 'title'), 'text': _text(a.get('text'), 20000, 'text', True),
                                         **_opt(a, 'folder', lambda v: _text(v, 100, 'folder'))}),
    'notes.append': ('notes', lambda a: {'id': _id(a.get('id')), 'text': _text(a.get('text'), 5000, 'text')}),
    'calendar.events': ('calendar', _events),
    'calendar.create': ('calendar', lambda a: {'calendar': _id(a.get('calendar'), 'calendar'), 'title': _text(a.get('title'), 200, 'title'),
                                               'start': _iso(a.get('start'), 'start'), 'end': _iso(a.get('end'), 'end'),
                                               **_opt(a, 'location', lambda v: _text(v, 200, 'location', True)), **_opt(a, 'notes', lambda v: _text(v, 2000, 'notes', True))}),
    'contacts.search': ('contacts', lambda a: {'query': _text(a.get('query'), 100, 'query')}),
    'messages.recent': ('messages_read', lambda a: _opt(a, 'limit', lambda v: _int(v, 1, 50, 'limit'))),
    'messages.thread': ('messages_read', lambda a: {'id': _id(a.get('id')), **_opt(a, 'limit', lambda v: _int(v, 1, 200, 'limit'))}),
    'messages.search': ('messages_read', lambda a: {'query': _text(a.get('query'), 100, 'query'), **_opt(a, 'days', lambda v: _int(v, 1, 365, 'days'))}),
    'messages.send': ('messages_send', _message),
}

def check_args(op, args):
    if op not in OPS:
        raise CompanionError('unknown_op', op if isinstance(op, str) else '')
    if not isinstance(args, dict) or len(json.dumps(args)) > 30000:
        raise CompanionError('bad_args', 'arguments must be an object')
    return OPS[op][1](args)


# ---------- signing ----------
def sign(key, body):
    return hmac.new(key, body.encode('utf-8'), hashlib.sha256).hexdigest()

def approval_hash(key, to, text):
    """Made by the box only after the owner approved a card with exactly this recipient and text."""
    return hmac.new(key, ('send\n' + to + '\n' + text).encode('utf-8'), hashlib.sha256).hexdigest()

def envelope(key, machine, op, args, approval=None, ttl=TTL, now=time.time, job_id=None):
    if not MACHINE.match(machine or ''):
        raise CompanionError('bad_job', 'machine name')
    clean = check_args(op, args)
    if op == 'messages.send':
        if not isinstance(approval, dict) or not HEX64.match(str(approval.get('hash') or '')):
            raise CompanionError('not_approved', 'a message is sent only with the owner\'s approval of its card')
        if not hmac.compare_digest(approval['hash'], approval_hash(key, clean['to'], clean['text'])):
            raise CompanionError('not_approved', 'the approval is for another recipient or text')
    elif approval is not None:
        raise CompanionError('bad_job', 'only a message carries an approval')
    jid = job_id or secrets.token_hex(8)
    body = json.dumps({'v': PROTOCOL, 'kind': 'job', 'id': jid, 'machine': machine, 'op': op, 'args': clean, 'issued': int(now()),
                       'ttl': int(ttl), 'approval': ({'hash': approval['hash'], 'card': str(approval.get('card') or '')[:64]} if approval else None)},
                      separators=(',', ':'), ensure_ascii=False)
    return jid, {'body': body, 'sig': sign(key, body)}

def read_answer(key, job_id, raw):
    """The Companion's answer to this job, checked. Raises CompanionError for a refusal, a fault, or anything not signed."""
    if not isinstance(raw, str) or not raw.strip():
        raise CompanionError('unreachable', 'no answer from the Mac')
    if len(raw) > ANSWER_MAX:
        raise CompanionError('failed', 'answer too large')
    try:
        msg = json.loads(raw)
    except ValueError:
        raise CompanionError('failed', 'the answer was not JSON')
    if isinstance(msg, dict) and 'body' not in msg and msg.get('ok') is False and msg.get('error') in LOCAL_ERRORS:
        raise CompanionError(msg['error'])
    if not isinstance(msg, dict) or not isinstance(msg.get('body'), str) or not isinstance(msg.get('sig'), str) \
            or not hmac.compare_digest(msg['sig'], sign(key, msg['body'])):
        raise CompanionError('bad_signature', 'the answer is not signed by this Mac\'s Companion')
    try:
        body = json.loads(msg['body'])
    except ValueError:
        raise CompanionError('failed', 'the answer body was not JSON')
    if not isinstance(body, dict) or body.get('v') != PROTOCOL or body.get('kind') != 'answer' or body.get('id') != job_id:
        raise CompanionError('failed', 'the answer is not for this job')
    if body.get('ok') is True and isinstance(body.get('result'), dict):
        return body['result']
    if body.get('ok') is False:
        kind = body.get('error') if body.get('error') in ERRORS else 'failed'
        raise CompanionError(kind, str(body.get('detail') or '')[:200])
    raise CompanionError('failed', 'the answer has no result')


# ---------- keys and switches ----------
class Companions:
    """Pairing keys and per-app switches for each Mac, and the call that sends one job through the Mac's lane."""
    def __init__(self, lanes=None, secrets_dir=None, state_dir=None, now=time.time):
        self.lanes, self.now = lanes, now
        self.secrets = Path(secrets_dir or SECRETS) / 'companion'
        self.state = Path(state_dir or Path(os.environ.get('PROCURATOR_STATE') or '/var/lib/procurator-web')) / 'companion'

    def _key_path(self, machine):
        if not MACHINE.match(machine or ''):
            raise CompanionError('bad_job', 'machine name')
        return self.secrets / (machine + '.key')

    def key(self, machine):
        try:
            raw = bytes.fromhex(self._key_path(machine).read_text().strip())
        except (OSError, ValueError):
            return None
        return raw if len(raw) == KEY_BYTES else None

    def pair(self, machine):
        """A new pairing key for this Mac (any earlier one stops working). Returned once, for the owner to give the Companion."""
        path = self._key_path(machine)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        key = secrets.token_bytes(KEY_BYTES)
        tmp = path.with_suffix('.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(key.hex())
        os.replace(tmp, path)
        return key.hex()

    def paired(self):
        """The machines this server holds a pairing key for, by name."""
        try:
            return sorted(p.stem for p in self.secrets.glob('*.key') if MACHINE.match(p.stem) and self.key(p.stem))
        except OSError:
            return []

    def unpair(self, machine):
        try:
            self._key_path(machine).unlink()
        except FileNotFoundError:
            pass

    def switches(self, machine):
        try:
            got = json.loads((self.state / (machine + '.switches.json')).read_text())
        except (OSError, ValueError):
            got = {}
        got = got if isinstance(got, dict) else {}
        return {app: got[app] if isinstance(got.get(app), bool) else DEFAULT_SWITCHES[app] for app in APPS}

    def set_switch(self, machine, app, on):
        if app not in APPS or not isinstance(on, bool):
            raise CompanionError('bad_args', 'unknown app switch')
        self._key_path(machine)                       # checks the name
        cur = self.switches(machine)
        cur[app] = on
        self.state.mkdir(parents=True, exist_ok=True)
        path = self.state / (machine + '.switches.json')
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(cur))
        os.replace(tmp, path)
        return cur

    def call(self, machine, op, args, approval=None, timeout=40):
        """One operation on the Mac. Returns the Companion's result; raises CompanionError otherwise."""
        key = self.key(machine)
        if key is None:
            raise CompanionError('not_paired', 'the Companion on this Mac is not paired with this server')
        if op not in OPS:
            raise CompanionError('unknown_op', op if isinstance(op, str) else '')
        app = OPS[op][0]
        if app and not self.switches(machine)[app]:
            raise CompanionError('app_off', app)
        jid, env = envelope(key, machine, op, args, approval=approval, now=self.now)
        if self.lanes is None:
            raise CompanionError('unreachable', 'no lane to the Mac')
        raw, state = self.lanes.submit(machine, 'apple', {'envelope': env}, timeout=timeout, grace=10)
        if state == 'lost':
            # The Mac took the job and no answer came back: it may have been done (for a message: it may have been sent).
            raise CompanionError('lost', 'the Mac took the job but its answer was lost')
        if state != 'ok':
            raise CompanionError('unreachable', 'the Mac did not take the job')
        return read_answer(key, jid, raw)
