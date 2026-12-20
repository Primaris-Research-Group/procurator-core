"""0.59.0 (Apple track C, C3): a text message from the owner's Mac (Messages, iMessage), only with the owner's approval.

The flow mirrors mail and public posts (publish.py): the model makes an immutable draft; the draft sends the owner a review
card with the recipient and the exact text; ONLY the owner sends it, with /msgsend ID HASH within 30 minutes, on the approval
socket. There is no other path to messages.send: the model has no tool for it (imessage_send is owner-only), and the Mac
Companion sends nothing without the approval hash of exactly that recipient and text, made here after the owner's line was
checked (companion.approval_hash).

  draft     to (E.164 phone number or email), text (<= 2,000 characters, no links), request_id; the Mac's "send Messages"
            switch must be on. The recipient must be in the Mac's Contacts or on the owner's allow-list at the Mac: the
            Companion checks that at send, and refuses otherwise (nothing is sent).
  send      the owner's line names the draft and binds it by hash (approval_hash.bound); the content is re-hashed now and must
            match what the card showed. Outcome: sent | refused (a check failed; nothing went out) | failed (the Mac did not
            take it; nothing went out) | uncertain (the Mac took it and its answer was lost: it may have been sent; never
            resent automatically; the owner looks in Messages).
"""
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager

import approval_hash
import companion as cp

REVIEW_TTL = 1800
ID = re.compile(r'^m_[a-f0-9]{12}$')
HIDDEN = re.compile('[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()


def visible(text):
    return HIDDEN.sub(lambda m: '\u27e8U+%04X\u27e9' % ord(m.group()), str(text))


class MessageError(ValueError):
    pass


class Messages:
    def __init__(self, path, companions, tools, telegram=None, taint=None, now=time.time):
        """companions: companion.Companions; tools: apple_mac_tools.MacTools (which Mac); telegram(text) delivers the card;
        taint(text, audience) -> {'allowed', 'reason'} (labeled health text never goes to another person)."""
        self.path, self.c, self.tools, self.now = str(path), companions, tools, now
        self.telegram = telegram or (lambda text: None)
        self.taint = taint or (lambda text, audience: {'allowed': True})
        with self.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, request_id TEXT UNIQUE, machine TEXT, to_handle TEXT,
                text TEXT, hash TEXT, status TEXT, created REAL, reviewed REAL, sent REAL, error TEXT)''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path)
        try:
            db.row_factory = sqlite3.Row
            with db:
                yield db
        finally:
            db.close()

    def row(self, mid):
        if not isinstance(mid, str) or not ID.match(mid):
            raise MessageError('Message ids look like m_ followed by 12 hex digits.')
        with self.db() as db:
            r = db.execute('SELECT * FROM messages WHERE id=?', (mid,)).fetchone()
        if not r:
            raise MessageError('Unknown message draft.')
        return r

    @staticmethod
    def basis(r):
        return {'id': r['id'], 'machine': r['machine'], 'to': r['to_handle'], 'text': r['text']}

    def public(self, r):
        out = {'id': r['id'], 'to': r['to_handle'], 'text': r['text'], 'status': r['status'], 'sent': r['status'] == 'sent'}
        if r['error']:
            out['error'] = r['error']
        if r['status'] == 'reviewed':
            out['note'] = 'Waiting for the owner\'s /msgsend approval in Telegram (30 minutes). It is NOT sent.'
        if r['status'] == 'uncertain':
            out['note'] = 'The Mac may have sent this. Do NOT draft it again or retry; the owner checks Messages on the Mac.'
        return out

    def draft(self, a):
        a = a if isinstance(a, dict) else {}
        if set(a) - {'request_id', 'to', 'text', 'machine'}:
            raise MessageError('Unsupported message field.')
        rid = a.get('request_id')
        if not isinstance(rid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,100}', rid):
            raise MessageError('Use a stable request_id of 8-100 letters, digits, underscores or hyphens.')
        with self.db() as db:
            old = db.execute('SELECT * FROM messages WHERE request_id=?', (rid,)).fetchone()
        if old:
            if old['to_handle'] != a.get('to') or old['text'] != a.get('text'):
                raise MessageError('That request_id already holds another draft. Any change is a new draft with a new request_id.')
            return {**self.public(old), 'already': True}
        try:
            clean = cp.check_args('messages.send', {'to': a.get('to'), 'text': a.get('text')})
            machine = self.tools.machine(a.get('machine') if isinstance(a.get('machine'), str) else None)
        except cp.CompanionError as e:
            from apple_mac_tools import words
            raise MessageError(words(e)) from None
        if not self.c.switches(machine)['messages_send']:
            raise MessageError('The owner has switched sending Messages off for the assistant (Dashboard > Machines > Mac > Apple). Nothing was drafted.')
        t = self.taint(clean['text'], 'person')
        if not t.get('allowed', False):
            raise MessageError(t.get('reason') or 'This text carries health details that may not go to another person. Nothing was drafted.')
        mid = 'm_' + secrets.token_hex(6)
        r = {'id': mid, 'machine': machine, 'to_handle': clean['to'], 'text': clean['text']}
        with self.db() as db:
            db.execute('INSERT INTO messages(id,request_id,machine,to_handle,text,hash,status,created) VALUES(?,?,?,?,?,?,?,?)',
                       (mid, rid, machine, clean['to'], clean['text'], digest(self.basis(r)), 'draft', self.now()))
        return self.review(mid)

    def review(self, mid):
        r = self.row(mid)
        if r['status'] not in ('draft', 'reviewed'):
            raise MessageError('This draft cannot be reviewed (status %s).' % r['status'])
        lines = ['MESSAGE REVIEW \u2014 ' + r['id'],
                 'From: your Mac (%s), Messages (iMessage)' % r['machine'],
                 'To: ' + r['to_handle'] + ' (sent only if this number or address is in your Contacts or on your allow-list)',
                 '', 'Text, exactly as it will be sent (%d characters):' % len(r['text']), visible(r['text']), '',
                 'Send within 30 minutes by sending this ENTIRE line:', '/msgsend %s %s' % (r['id'], r['hash'][:16]),
                 'Cancel: /msgcancel ' + r['id'], 'Any edit needs a new draft and a new approval.']
        text = '\n'.join(lines)
        if len(text) > 3900:
            raise MessageError('The card is too long for one Telegram message; shorten the text.')
        self.telegram(text)
        with self.db() as db:
            db.execute("UPDATE messages SET status='reviewed', reviewed=? WHERE id=?", (self.now(), r['id']))
        return {'id': r['id'], 'status': 'reviewed', 'review_delivered_to_owner': True, 'sent': False,
                'note': 'The owner sends it with /msgsend in Telegram. It is NOT sent. Do not draft it again.'}

    def send(self, a):
        """Owner only (the /msgsend line, on the approval socket)."""
        r = self.row(a.get('id'))
        if r['status'] not in ('reviewed',):
            return {**self.public(r), 'already': True}
        if not approval_hash.bound(a.get('hash'), r['hash'], digest(self.basis(r))):
            raise MessageError('That line does not match this message\'s review. Nothing was sent.')
        if self.now() - (r['reviewed'] or 0) > REVIEW_TTL:
            with self.db() as db:
                db.execute("UPDATE messages SET status='refused', error=? WHERE id=?", ('The approval came after 30 minutes. Nothing was sent.', r['id']))
            return self.public(self.row(r['id']))
        with self.db() as db:                       # one /msgsend sends at most once, even if two arrive together
            taken = db.execute("UPDATE messages SET status='sending', sent=? WHERE id=? AND status='reviewed'", (self.now(), r['id'])).rowcount
        if not taken:
            return {**self.public(self.row(r['id'])), 'already': True}
        key = self.c.key(r['machine'])
        status, error = 'sent', None
        try:
            if key is None:
                raise cp.CompanionError('not_paired')
            self.c.call(r['machine'], 'messages.send', {'to': r['to_handle'], 'text': r['text']},
                        approval={'hash': cp.approval_hash(key, r['to_handle'], r['text']), 'card': r['id']})
        except cp.CompanionError as e:
            if e.kind == 'lost':
                status, error = 'uncertain', 'The Mac took the message and its answer was lost: it may have been sent. Check Messages on the Mac; do not resend.'
            elif e.kind == 'unreachable':
                status, error = 'failed', 'The Mac did not take it (asleep, offline, or the Companion is not running). Nothing was sent.'
            elif e.kind == 'recipient_not_allowed':
                status, error = 'refused', 'The recipient is not in your Contacts or on your allow-list at the Mac. Nothing was sent.'
            else:
                from apple_mac_tools import words
                status, error = 'refused', words(e)
        with self.db() as db:
            db.execute('UPDATE messages SET status=?, error=? WHERE id=?', (status, error, r['id']))
        return self.public(self.row(r['id']))

    def cancel(self, a):
        r = self.row(a.get('id'))
        with self.db() as db:
            db.execute("UPDATE messages SET status='cancelled' WHERE id=? AND status IN ('draft','reviewed')", (r['id'],))
        return self.public(self.row(r['id']))

    def call(self, action, a, privileged=False):
        a = a if isinstance(a, dict) else {}
        if action == 'imessage_draft':
            return self.draft(a)
        if action == 'imessage_status':
            return self.public(self.row(a.get('id')))
        if action == 'imessage_cancel':
            return self.cancel(a)
        if action == 'imessage_send':
            if not privileged:
                raise MessageError('A message is sent only with the owner\'s /msgsend line in Telegram.')
            return self.send(a)
        raise MessageError('Unknown message action.')
