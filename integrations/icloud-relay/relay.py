#!/usr/bin/env python3
"""SSH forced-command relay. Fixed Apple SMTP destination, sender, durable no-retry journal."""
import base64
import contextlib
import datetime as dt
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import smtplib
import socket
import sqlite3
import ssl
import sys

ACCOUNT = 'owner@icloud.example'
STATE = Path('/var/lib/procurator-icloud-relay')
# Relay 2 (mail 0.9.6, Dec 1): attachments and a display name. Apple takes iCloud Mail messages up to 20 MB on the wire.
# Relay 3 (Dec 23): a reply's In-Reply-To and References. The mail service has added them to every reply since Dec 21 and relay 2
# refused each one ("Unexpected email header") before it recorded anything, so the owner only saw "delivery is unconfirmed".
# Relay 4 (Dec 23, the same day): a send that Apple's server certainly did not take is recorded and answered as not_sent, with the
# reason (before, a revoked password, a refused message or an unreachable server were all "send_uncertain" for ever); up to 50
# recipients (was 8).
RELAY_VERSION = 4
FEATURES = ['attachments', 'display_name', 'threading', 'outcomes', 'recipients50']
MAX_RECIPIENTS = 50
SMTP_HOST, SMTP_PORT = 'smtp.mail.me.com', 587
MAX_BYTES = 20_000_000
MAX_REQUEST = MAX_BYTES * 4 // 3 + 16384
MAX_ATTACHMENTS = 10
SAFE_NAME = re.compile(r"[^\x00-\x1f\x7f<>\"@\\]{1,80}")


def check_from(msg):
    """Exactly one From, the configured account; an optional plain display name ("the owner, MD")."""
    froms = msg.get_all('From', [])
    if len(froms) != 1:
        raise ValueError('The relay sends only from its configured iCloud account.')
    addresses = getattr(froms[0], 'addresses', ())
    if len(addresses) != 1 or addresses[0].addr_spec.lower() != ACCOUNT:
        raise ValueError('The relay sends only from its configured iCloud account.')
    name = addresses[0].display_name
    if name and not SAFE_NAME.fullmatch(name):
        raise ValueError('Unsupported sender name.')


def check_body(msg):
    """One plain-text message, or multipart/mixed: a plain-text body first, then 1-10 file attachments. No nesting."""
    if not msg.is_multipart():
        if msg.get_content_type() != 'text/plain':
            raise ValueError('Only plain-text email (with attachments) is supported.')
        return 0
    parts = msg.get_payload()
    if msg.get_content_type() != 'multipart/mixed' or not isinstance(parts, list) or not 2 <= len(parts) <= MAX_ATTACHMENTS + 1:
        raise ValueError('Only plain-text email (with attachments) is supported.')
    body = parts[0]
    if body.is_multipart() or body.get_content_type() != 'text/plain' or body.get_content_disposition() == 'attachment':
        raise ValueError('The first part must be the plain-text body.')
    for part in parts[1:]:
        if part.defects or part.is_multipart() or part.get_content_disposition() != 'attachment' or not part.get_filename() \
                or part.get_content_maintype() == 'message':
            raise ValueError('Unsupported attachment.')
    return len(parts) - 1


MESSAGE_ID = re.compile(r'<[!-;=?-~]{1,500}>')   # printable ASCII, no spaces, no angle brackets inside
VERBATIM = policy.SMTP.clone(refold_source='none')   # the approved header lines leave as they came: refolding garbles long message IDs


class Refused(ValueError):
    """Refused by the checks below, before anything was recorded or sent. str() is one of this file's own sentences."""


def check_thread(msg):
    """In-Reply-To: at most one, one message ID. References: at most one, 1-30 message IDs."""
    for header, most in (('In-Reply-To', 1), ('References', 30)):
        values = msg.get_all(header, [])
        if len(values) > 1:
            raise ValueError('Duplicate thread header.')
        for value in values:
            ids = str(value).split()
            if not 1 <= len(ids) <= most or not all(MESSAGE_ID.fullmatch(i) for i in ids):
                raise ValueError('Invalid thread header.')


def validate(request):
    if not isinstance(request, dict) or set(request) - {'action', 'id', 'raw', 'sha256', 'password'}:
        raise ValueError('Invalid relay request.')
    action = request.get('action')
    if action not in ('check', 'send', 'status'):
        raise ValueError('Unsupported relay action.')
    if action == 'check':
        return None
    if not isinstance(request.get('id'), str) or not re.fullmatch(r'[a-f0-9]{16}', request['id']):
        raise ValueError('Invalid send identity.')
    if action == 'status':
        return None
    try:
        raw = base64.b64decode(request['raw'], validate=True)
    except (KeyError, ValueError, TypeError):
        raise ValueError('Invalid message encoding.') from None
    if not 1 <= len(raw) <= MAX_BYTES or hashlib.sha256(raw).hexdigest() != request.get('sha256'):
        raise ValueError('Message content hash mismatch.')
    msg = BytesParser(policy=policy.SMTP).parsebytes(raw)
    if msg.defects:
        raise ValueError('Malformed message.')
    check_from(msg)
    # Dec 3: the Message-ID's domain is the configured account's (an iCloud address can be @icloud.com, @me.com or @mac.com;
    # the broker writes the sender's own domain), the prefix is the contract with the mail broker.
    if str(msg.get('Message-ID', '')) != '<procurator-' + request['id'] + '@' + ACCOUNT.rsplit('@', 1)[1] + '>':
        raise ValueError('Message identity does not match the approved snapshot.')
    if len(msg.get_all('Subject', [])) != 1:
        raise ValueError('Exactly one subject is required.')
    check_body(msg)
    check_thread(msg)
    if set(k.lower() for k in msg.keys()) - {'from','to','cc','bcc','subject','message-id','date','mime-version','content-type','content-transfer-encoding',
                                                'in-reply-to','references'}:
        raise ValueError('Unexpected email header.')
    envelope = []
    for header in ('To','Cc','Bcc'):
        if len(msg.get_all(header, [])) > 1:
            raise ValueError('Duplicate address header.')
        for display, addr in getaddresses(msg.get_all(header, [])):
            if display or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}", addr):
                raise ValueError('Invalid envelope recipient.')
            envelope.append(addr)
    if not 1 <= len(envelope) <= MAX_RECIPIENTS or len({x.lower() for x in envelope}) != len(envelope):
        raise ValueError('Invalid recipient count.')
    # Bcc participates in the envelope but is never disclosed in recipient headers.
    if 'Bcc' in msg:
        del msg['Bcc']
    return envelope, msg.as_bytes(policy=VERBATIM)


class NotSent(Exception):
    """Certain: Apple's server did not take the message. str() is one of this file's own sentences (no server text, no address)."""


def smtp_send(wire, recipients, password):
    """Returns the recipients Apple refused ({} = all accepted). Raises NotSent when the message certainly did not leave; any
    other error means the outcome is unknown (the connection was lost after the message text had been handed over)."""
    try:
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30)
    except Exception:
        raise NotSent("Apple's mail server could not be reached.") from None
    handed_over = []
    send_text = getattr(server, 'data', None)
    if send_text is not None:
        def data(msg):
            handed_over.append(True)     # from here on, a lost connection can hide a message that was accepted
            return send_text(msg)
        server.data = data
    try:
        try:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        except Exception:
            raise NotSent("A secure connection to Apple's mail server could not be made.") from None
        try:
            server.login(ACCOUNT, password)
        except smtplib.SMTPAuthenticationError:
            raise NotSent('Apple refused the sign-in: the app-specific password is not accepted.') from None
        except Exception:
            raise NotSent("The sign-in to Apple's mail server did not complete.") from None
        if wire is None:
            server.noop()
            return {}
        if getattr(server, 'sock', None) is not None:
            server.sock.settimeout(max(60, 30 + len(wire) // 50_000))      # a 20 MB message needs longer than a sign-in
        try:
            return server.sendmail(ACCOUNT, recipients, wire)
        except smtplib.SMTPRecipientsRefused as error:
            codes = sorted({int(v[0]) for v in error.recipients.values() if isinstance(v, tuple) and v and isinstance(v[0], int)})
            raise NotSent('Apple refused every recipient (code %s).' % (codes[0] if codes else 'unknown')) from None
        except smtplib.SMTPSenderRefused as error:
            raise NotSent('Apple refused the sender (code %d).' % int(error.smtp_code)) from None
        except smtplib.SMTPDataError as error:
            raise NotSent('Apple refused the message (code %d).' % int(error.smtp_code)) from None
        except Exception:
            if send_text is not None and not handed_over:
                raise NotSent("The connection to Apple's mail server was lost before the message was handed over.") from None
            raise
    finally:
        try:
            server.quit()
        except Exception:
            server.close()


class Relay:
    def __init__(self, directory, sender=smtp_send):
        self.directory = directory
        self.sender = sender
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS actions(id TEXT PRIMARY KEY, hash TEXT, status TEXT, result TEXT)')

    @contextlib.contextmanager
    def db(self):
        connection = sqlite3.connect(self.directory / 'outbox.sqlite3')
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('PRAGMA synchronous=FULL')
            with connection:
                yield connection
        finally:
            connection.close()

    def execute(self, request):
        try:
            prepared = validate(request)
        except ValueError as error:
            # Only this file's own sentences leave: anything that could carry an address or message text becomes a general one.
            text = str(error)
            raise Refused(text if re.fullmatch(r"[A-Za-z0-9 ,.;:()'-]{1,120}", text) else 'The message did not pass the relay checks.') from None
        # One lock spans preflight, durable send claim and SMTP. Other SSH invocations cannot race a retry.
        with open(self.directory / 'outbox.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.db() as db:
                db.execute("UPDATE actions SET status='send_uncertain' WHERE status='sending'")
            if request['action'] == 'check':
                try:
                    self.sender(None, [], request['password'])
                except Exception as error:
                    return {'status': 'unavailable', 'smtp_authenticated': False, 'reason': str(error) if isinstance(error, NotSent) else None}
                return {'status': 'ready', 'smtp_authenticated': True, 'smtp_host': 'smtp.mail.me.com', 'smtp_port': 587,
                        'relay_version': RELAY_VERSION, 'features': FEATURES, 'max_bytes': MAX_BYTES}
            with self.db() as db:
                old = db.execute('SELECT * FROM actions WHERE id=?', (request['id'],)).fetchone()
            if old:
                if request['action'] == 'send' and old['hash'] != request['sha256']:
                    raise ValueError('The send ID belongs to different content.')
                return {'status': old['status'], 'receipt': json.loads(old['result']) if old['result'] else None}
            if request['action'] == 'status':
                return {'status': 'not_recorded', 'receipt': None}
            password = request.get('password')
            if not isinstance(password, str) or not 8 <= len(password) <= 128:
                raise ValueError('A private app-specific password is required.')
            recipients, wire = prepared
            with self.db() as db:
                db.execute('INSERT INTO actions VALUES(?,?,?,?)', (request['id'], request['sha256'], 'sending', None))
            try:
                refused = self.sender(wire, recipients, password)
                rejected = [addr for addr in recipients if addr in refused]
                accepted = [addr for addr in recipients if addr not in refused]
                status = 'partially_sent' if rejected else 'sent'
                receipt = {'id': request['id'], 'accepted_recipients': accepted, 'refused_recipients': rejected,
                           'smtp_accepted_at': dt.datetime.now(dt.timezone.utc).isoformat()}
            except NotSent as error:
                status, receipt = 'not_sent', {'reason': str(error)}      # final for this ID; a new draft has a new ID
            except Exception:
                status, receipt = 'send_uncertain', None
            with self.db() as db:
                db.execute('UPDATE actions SET status=?, result=? WHERE id=?',
                           (status, json.dumps(receipt) if receipt else None, request['id']))
            return {'status': status, 'receipt': receipt}


def main():
    os.umask(0o077)
    socket.setdefaulttimeout(60)
    raw = sys.stdin.buffer.readline(MAX_REQUEST + 1)
    if len(raw) > MAX_REQUEST:
        raise ValueError('Relay request too large.')
    request = json.loads(raw)
    result = Relay(STATE).execute(request)
    print(json.dumps({'ok': True, 'result': result}))


if __name__ == '__main__':
    try:
        main()
    except Refused as refusal:
        # Nothing was recorded and nothing reached Apple: say so, with the reason, instead of leaving it "unconfirmed".
        print(json.dumps({'ok': False, 'refused': True, 'reason': str(refusal)}))
        sys.exit(1)
    except Exception:
        # Never print SMTP diagnostics, email data or credentials to stdout/stderr.
        print(json.dumps({'ok': False, 'error': 'Relay request failed. Check status before any further action.'}))
        sys.exit(1)
