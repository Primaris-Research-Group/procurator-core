"""Fixed iCloud IMAP operations; never sends SMTP or deletes mailbox messages."""
import contextlib
from email import policy
from email.parser import BytesParser
import hashlib
import imaplib
import json
import re
import ssl
import threading
import time


# 0.34.2 (Nov 10): one governed iCloud session instead of a fresh sign-in per tool call.
# Apple answers "[UNAVAILABLE] Service temporarily unavailable" to LOGIN once an account signs in too often in a short
# time, and every further attempt keeps the block going. The assistant used to sign in for each folder list, page, search,
# read and mission watch, so one busy conversation could lock iCloud for everyone. Now:
#   * one connection at a time (a process-wide lock), reused for follow-up calls within IDLE_REUSE seconds;
#   * when Apple refuses a sign-in as unavailable: one retry after RETRY_WAIT seconds, then a cooldown (1, 3, 10, 15 min)
#     during which calls fail at once with ICloudBusy instead of signing in again;
#   * a rejected password is not retried (that is a different error, explained by mail_errors).
IDLE_REUSE = 90
RETRY_WAIT = 4
COOLDOWNS = (60, 180, 600, 900)
LOCK_WAIT = 60
_GATE = threading.Lock()
_SESSION = {'client': None, 'key': None, 'last': 0.0, 'cool_until': 0.0, 'strikes': 0}
# 0.57.4: the same reader serves Gmail, Yahoo and AOL mailboxes connected with an app password on the Accounts tab (their
# secret file carries "imap": [host, 993]). Each server gets its own session, lock and cooldown, so one provider's refusals
# never slow another. Only these servers are used, whatever a credential file says.
ICLOUD_HOST = 'imap.mail.me.com'
IMAP_HOSTS = (ICLOUD_HOST, 'imap.gmail.com', 'imap.mail.yahoo.com', 'imap.aol.com')
_HOSTS = {}
_HOSTS_LOCK = threading.Lock()


def imap_host(config):
    imap = config.get('imap') if isinstance(config, dict) else None
    if imap is None:
        return ICLOUD_HOST
    if not isinstance(imap, (list, tuple)) or len(imap) != 2 or imap[0] not in IMAP_HOSTS or imap[1] != 993:
        raise ValueError('This mailbox names a mail server PROCURATOR does not use. Reconnect it on the Accounts tab.')
    return imap[0]


def _state(host):
    if host == ICLOUD_HOST:
        return _SESSION, _GATE
    with _HOSTS_LOCK:
        if host not in _HOSTS:
            _HOSTS[host] = ({'client': None, 'key': None, 'last': 0.0, 'cool_until': 0.0, 'strikes': 0}, threading.Lock())
        return _HOSTS[host]


class ICloudBusy(Exception):
    """Apple is refusing iCloud sign-ins for now; retry_after is in seconds."""
    def __init__(self, retry_after):
        self.retry_after = max(1, int(retry_after))
        super().__init__('iCloud is refusing sign-ins for now; retry in about %d seconds.' % self.retry_after)


def _unavailable(error):
    return isinstance(error, imaplib.IMAP4.error) and b'UNAVAILABLE' in str(error).encode().upper()


def _drop(state=None):
    state = _SESSION if state is None else state
    client, state['client'], state['key'] = state['client'], None, None
    if client is not None:
        try:
            client.logout()
        except Exception:
            pass


def _session(config, key, now=time.monotonic, sleep=time.sleep, opener=None, state=None, host=ICLOUD_HOST):
    """Return a signed-in client: the cached one when fresh and alive, otherwise one new sign-in (governed)."""
    S = _SESSION if state is None else state
    client = S['client']
    if client is not None:
        if S['key'] == key and now() - S['last'] < IDLE_REUSE:
            try:
                if client.noop()[0] == 'OK':
                    return client
            except Exception:
                pass
        _drop(S)
    if now() < S['cool_until']:
        raise ICloudBusy(S['cool_until'] - now())
    opener = opener or (lambda: imaplib.IMAP4_SSL(host, 993, ssl_context=ssl.create_default_context(), timeout=20))
    for attempt in (1, 2):
        fresh = opener()
        try:
            fresh.login(config['username'], config['password'])
        except Exception as error:
            try:
                fresh.shutdown()
            except Exception:
                pass
            if not _unavailable(error):
                raise
            if attempt == 1:
                sleep(RETRY_WAIT)
                continue
            S['strikes'] += 1
            wait = COOLDOWNS[min(S['strikes'], len(COOLDOWNS)) - 1]
            S['cool_until'] = now() + wait
            raise ICloudBusy(wait) from None
        S.update(client=fresh, key=key, strikes=0, cool_until=0.0, last=now())
        return fresh


def session_status(now=time.monotonic):
    """For status checks and tests: whether a session is open and how long any cooldown has left. No credentials."""
    return {'open': _SESSION['client'] is not None, 'cooldown_seconds': max(0, int(_SESSION['cool_until'] - now())),
            'refused_signins_in_a_row': _SESSION['strikes']}


class ICloudMailbox:
    def __init__(self, credential_file):
        self.credential_file = credential_file

    @contextlib.contextmanager
    def connect(self):
        config = json.loads(self.credential_file.read_text())
        key = hashlib.sha256((config['username'] + '\0' + config['password']).encode()).hexdigest()
        host = imap_host(config)
        state, gate = _state(host)
        if not gate.acquire(timeout=LOCK_WAIT):
            raise TimeoutError(('iCloud mail' if host == ICLOUD_HOST else 'That mailbox') + ' is busy with another request.')
        try:
            client = _session(config, key, state=state, host=host)
            try:
                yield client
            except ValueError:
                state['last'] = time.monotonic()
                raise
            except BaseException:
                _drop(state)
                raise
            state['last'] = time.monotonic()
        finally:
            gate.release()

    @staticmethod
    def folder(client, kind):
        ok, rows = client.list()
        if ok != 'OK':
            raise RuntimeError('iCloud folder discovery failed.')
        special, fallback = [], []
        for raw in rows:
            if not isinstance(raw, bytes):
                continue
            match = re.fullmatch(rb'\(([^)]*)\)\s+(?:"(?:\\.|[^"\\])*"|NIL)\s+(.+)', raw)
            if not match:
                continue
            flags, wire_name = match.groups()
            if b'\\noselect' in flags.lower().split():
                continue
            # Retain the server's quoted ASCII/modified-UTF7 name, never model input.
            if b'\r' in wire_name or b'\n' in wire_name or len(wire_name) > 1024:
                continue
            if ('\\' + kind).encode().lower() in flags.lower().split():
                special.append(wire_name)
            name = wire_name.strip(b'"').lower()
            names = (b'drafts',) if kind == 'Drafts' else (b'sent messages', b'sent')
            if name in names:
                fallback.append(wire_name)
        candidates = special or fallback
        if len(candidates) != 1:
            raise RuntimeError('Could not identify one existing iCloud ' + kind + ' folder. No folder was created or changed.')
        return candidates[0]

    @staticmethod
    def select(client, folder):
        if client.select(folder, readonly=True)[0] != 'OK':
            raise RuntimeError('Could not open the iCloud folder for verification.')
        values = client.response('UIDVALIDITY')[1]
        if not values or not values[0]:
            raise RuntimeError('iCloud did not provide a mailbox identity.')
        return values[0].decode('ascii')

    @staticmethod
    def matching_copy(client, message_id, raw):
        if not re.fullmatch(r'<(?:procurator-|procurator-)[a-f0-9]{16}@[a-zA-Z0-9.-]+>', message_id):
            raise ValueError('Invalid assistant message identity.')
        ok, rows = client.uid('search', None, 'HEADER', 'Message-ID', '"' + message_id + '"')
        if ok != 'OK':
            raise RuntimeError('iCloud draft verification search failed.')
        ids = rows[0].split() if rows and rows[0] else []
        if not ids:
            return None
        if len(ids) != 1:
            raise RuntimeError('More than one matching mailbox copy needs operator review.')
        ok, size_rows = client.uid('fetch', ids[0], '(RFC822.SIZE)')
        sizes = [int(x) for row in size_rows if isinstance(row, bytes) for x in re.findall(rb'RFC822.SIZE (\d+)', row)]
        # Dec 23: the bound is the message's own size. It was 64 KB from the days of plain-text mail, so the Sent or Drafts copy of
        # every email with a file (or a long quoted thread) was saved and then reported as "uncertain".
        if ok != 'OK' or len(sizes) != 1 or sizes[0] > len(raw) + 4096:
            raise RuntimeError('The mailbox copy size changed; operator review is required.')
        ok, chunks = client.uid('fetch', ids[0], '(BODY.PEEK[])')
        if ok != 'OK':
            raise RuntimeError('iCloud draft read-back failed.')
        fetched = b''.join(x[1] for x in chunks if isinstance(x, tuple))
        # Apple's APPEND storage adds one terminal CRLF. Permit only that exact
        # observed transport normalization; headers and meaningful body bytes must match.
        if hashlib.sha256(fetched).digest() != hashlib.sha256(raw).digest() and fetched != raw + b'\r\n':
            raise RuntimeError('The mailbox copy changed. Do not overwrite or create another copy.')
        return ids[0].decode('ascii')

    def copy(self, raw, message_id, kind='Drafts', append=False):
        with self.connect() as client:
            folder = self.folder(client, kind)
            validity = self.select(client, folder)
            uid = self.matching_copy(client, message_id, raw)
            if uid is None and append:
                flags = '(\\Draft)' if kind == 'Drafts' else '(\\Seen)'
                # APPEND is valid while a mailbox is selected read-only; existing messages are never modified.
                waited = client.sock.gettimeout() if getattr(client, 'sock', None) is not None else None
                if waited is not None:
                    client.sock.settimeout(max(waited, 20 + len(raw) // 100_000))     # a 17 MB copy needs longer than a listing
                try:
                    saved = client.append(folder, flags, None, raw)[0] == 'OK'
                finally:
                    if waited is not None:
                        client.sock.settimeout(waited)
                if not saved:
                    raise RuntimeError('iCloud did not confirm saving the mailbox copy.')
                validity = self.select(client, folder)
                uid = self.matching_copy(client, message_id, raw)
            if uid is None:
                return None
            return {'folder': folder.decode('ascii').strip('"'), 'uidvalidity': validity, 'uid': uid,
                    'content_verified': True, 'message_id': message_id,
                    'verification': 'Exact message bytes, allowing one optional trailing CRLF added by iCloud.'}
