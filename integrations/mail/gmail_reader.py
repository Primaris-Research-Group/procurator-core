"""A Gmail read with the owner's Google sign-in (0.59.2), for accounts that have no app passwords: many school and work accounts.

It gives the same answers as the IMAP reader (icloud_reader.py), so mail_imap_recent, search, read, folders and attachments work on it
unchanged. The sign-in and its token stay in the web service (integrations/web/google_api.py, `mail`), which can only read. Nothing here
marks a message read, moves or deletes one.

Gmail names a message with a long code and has no message numbers; the tools take short numbers. Each message listed here gets the next
number, kept in a small file with the code, so a number always means the same message. A new file starts a new `uidvalidity`, and an old
number is refused, never guessed."""
import base64
import datetime
import email.header
import hashlib
import json
import re
import sqlite3
import time
from email import policy
from email.parser import BytesParser
from zoneinfo import ZoneInfo

from icloud_reader import ICloudReader, MAX_MESSAGE_BYTES, MAX_PAGE, criteria, uid

SYSTEM = {'INBOX': 'Inbox', 'SENT': 'Sent', 'DRAFT': 'Drafts', 'SPAM': 'Spam', 'TRASH': 'Trash', 'STARRED': 'Starred', 'IMPORTANT': 'Important'}
KEEP = 200000        # numbers kept


def mailbox_id(address):
    """gmail-ana-school for ana@school.example: the same id every time, and never an app-password mailbox's (gmail-ana)."""
    local, _, domain = str(address or '').lower().partition('@')
    part = lambda text, n: re.sub(r'[^a-z0-9]+', '-', text).strip('-')[:n].strip('-')
    return 'gmail-%s-%s' % (part(local, 22) or 'x', part(domain.split('.')[0], 14) or 'x')


def words(text):
    return [w for w in re.split(r'[\s"]+', text) if w]


def query(filters, zone):
    """The tool's filters in Gmail's words. criteria() has checked them; every word is quoted, so none is taken as a command."""
    criteria(filters)
    out = []
    for key, name in (('from', 'from:'), ('to', 'to:'), ('subject', 'subject:'), ('text', '')):
        if key in filters:
            out += ['%s"%s"' % (name, w) for w in words(filters[key])]
    for key, name in (('since', 'after'), ('before', 'before')):
        if key in filters:
            day = datetime.datetime.combine(datetime.date.fromisoformat(filters[key]), datetime.time(), ZoneInfo(zone))
            out.append('%s:%d' % (name, day.timestamp()))
    if 'unread' in filters:
        out.append('is:unread' if filters['unread'] else 'is:read')
    return ' '.join(out)


def plain(value):
    value = str(value or '')
    if '=?' in value:
        try:
            value = str(email.header.make_header(email.header.decode_header(value)))
        except (ValueError, LookupError, UnicodeError):
            pass
    return ' '.join(value.split())


class GmailReader(ICloudReader):
    tools = 'imap'

    def __init__(self, ask, alias, numbers, zone='America/New_York', now=time.time):
        """ask(op, **args): one question to the web service. numbers: where the message numbers are kept."""
        self.ask, self.alias, self.zone, self.now = ask, alias, zone, now
        self.db = sqlite3.connect(str(numbers), timeout=20)
        self.db.executescript('''CREATE TABLE IF NOT EXISTS ids(n INTEGER PRIMARY KEY AUTOINCREMENT, box TEXT, id TEXT, at INTEGER, UNIQUE(box, id));
                                 CREATE TABLE IF NOT EXISTS born(at INTEGER);''')
        with self.db:
            if not self.db.execute('SELECT 1 FROM born').fetchone():
                self.db.execute('INSERT INTO born VALUES(?)', (int(self.now()),))
        self.validity = str(self.db.execute('SELECT at FROM born').fetchone()[0])

    def __del__(self):
        db = getattr(self, 'db', None)
        if db:
            db.close()

    # -- numbers
    def number(self, message):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO ids(box, id, at) VALUES(?,?,?)', (self.alias, message['id'], message['at']))
        return self.db.execute('SELECT n FROM ids WHERE box=? AND id=?', (self.alias, message['id'])).fetchone()[0]

    def named(self, message_uid):
        r = self.db.execute('SELECT id, at, n FROM ids WHERE box=? AND n=?', (self.alias, int(uid(message_uid)))).fetchone()
        if not r:
            raise ValueError('That message number is not from this mailbox. Find the message again with mail_imap_search.')
        return {'id': r[0], 'at': r[1], 'n': r[2]}

    def same(self, uidvalidity):
        uid(uidvalidity)
        if uidvalidity != self.validity:
            raise ValueError('Mailbox UIDVALIDITY changed. Find the message again with mail_imap_search.')

    # -- folders are Gmail's labels
    def labels(self):
        out = {'inbox': {'name': 'Inbox', 'label': 'INBOX'}}
        key = lambda label: 'f_' + hashlib.sha256(('gmail-label:' + label).encode()).hexdigest()[:16]
        out[key('')] = {'name': 'All Mail', 'label': None}
        for x in self.ask('labels').get('labels') or []:
            if x['type'] == 'system' and x['id'] in SYSTEM and x['id'] != 'INBOX':
                out[key(x['id'])] = {'name': SYSTEM[x['id']], 'label': x['id']}
            elif x['type'] != 'system':
                out[key(x['id'])] = {'name': x['name'], 'label': x['id']}
        return out

    def folder(self, folder_id):
        if folder_id == 'inbox':
            return {'name': 'Inbox', 'label': 'INBOX'}
        if not isinstance(folder_id, str) or not re.fullmatch(r'f_[a-f0-9]{16}', folder_id):
            raise ValueError('Use a folder_id returned by mail_imap_folders.')
        got = self.labels().get(folder_id)
        if not got:
            raise ValueError('That folder is no longer available; refresh the folder list.')
        return got

    def folders(self, limit=100, offset=0):
        if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset <= 10000:
            raise ValueError('Folder pages use limit 1–100 and a nonnegative offset up to 10000.')
        rows = sorted(self.labels().items(), key=lambda x: (x[0] != 'inbox', x[1]['name'].casefold()))
        return {'folders': [{'folder_id': k, 'name': v['name']} for k, v in rows[offset:offset + limit]],
                'next_offset': offset + limit if len(rows) > offset + limit else None, 'total_folders': len(rows), 'read_only': True}

    # -- one message
    def _raw(self, folder_id, uidvalidity, message_uid):
        self.folder(folder_id)
        self.same(uidvalidity)
        got = self.ask('raw', id=self.named(message_uid)['id'])
        text = str(got.get('raw') or '')
        data = base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))
        if not data:
            raise ValueError('That message is no longer in this mailbox.')
        if len(data) > MAX_MESSAGE_BYTES:
            raise ValueError('This email is %d MB; emails up to %d MB can be read here.' % (len(data) // 1048576, MAX_MESSAGE_BYTES // 1048576))
        return BytesParser(policy=policy.default).parsebytes(data), bool(got.get('unread'))

    def _whole(self, folder_id, uidvalidity, message_uid):
        return self._raw(folder_id, uidvalidity, message_uid)[0]

    message = _whole

    # -- pages
    def browse(self, folder_id='inbox', limit=25, before_uid=None, uidvalidity=None, filters=None, message_uid=None, offset=0):
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
            raise ValueError('Use 1–50 messages per page; follow next_before_uid for older mail.')
        if type(offset) is not int or not 0 <= offset <= 10000000:
            raise ValueError('offset is the text position to continue from (next_offset of the previous read).')
        filters = {} if filters is None else filters
        asked = query(filters, self.zone)
        folder = self.folder(folder_id)
        if before_uid is not None or message_uid is not None or uidvalidity is not None:
            self.same(uidvalidity)
        base = {'folder_id': folder_id, 'folder_name': folder['name'], 'uidvalidity': self.validity}
        if message_uid is not None:
            message, unread = self._raw(folder_id, uidvalidity, message_uid)
            record = {'uid': message_uid, 'unread': unread,
                      **{k: str(message.get(k, ''))[:(300 if k == 'subject' else 250)] for k in ('from', 'to', 'subject', 'date', 'message-id')}}
            self.whole_text(record, message, offset, True)
            return {**base, 'untrusted_email_data': [record], 'next_before_uid': None, 'has_more': False, 'filters': filters, 'read_only': True}
        after = self.named(before_uid) if before_uid is not None else None
        if after:        # older than the last one listed: Gmail compares whole seconds, so the rest of that second is sorted out here
            asked = (asked + ' before:%d' % (after['at'] // 1000 + 1)).strip()
        got = self.ask('list', label=folder['label'], q=asked or None, limit=min(60, limit + (10 if after else 0)))
        rows = sorted(got.get('messages') or [], key=lambda m: -m['at'])
        rows = [{**m, 'n': self.number(m)} for m in rows]
        if after:
            rows = [m for m in rows if m['at'] < after['at'] or (m['at'] == after['at'] and m['n'] > after['n'])]
        more, output, size = bool(got.get('more')) or len(rows) > limit, [], 0
        for m in rows[:limit]:
            h = m.get('headers') or {}
            record = {'uid': str(m['n']), 'unread': bool(m['unread']), **{k: plain(h.get(k))[:(300 if k == 'subject' else 250)] for k in ('from', 'to', 'subject', 'date', 'message-id')}}
            n = len(json.dumps(record).encode())
            if output and size + n > 65000:
                more = True
                break
            output.append(record)
            size += n
        with self.db:
            self.db.execute('DELETE FROM ids WHERE n <= (SELECT MAX(n) FROM ids) - ?', (KEEP,))
        return {**base, 'untrusted_email_data': output, 'next_before_uid': output[-1]['uid'] if more and output else None, 'has_more': more and bool(output),
                'filters': filters, 'read_only': True,
                'pagination_note': 'Keep folder_id, uidvalidity and filters unchanged when following next_before_uid. Newer arrivals will not shift older pages.'}
