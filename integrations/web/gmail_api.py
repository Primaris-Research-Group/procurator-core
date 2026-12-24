"""Sending Gmail with the owner's Google sign-in (0.57.4, plan D3), for servers whose mail broker cannot send by password.

New cloud servers often cannot reach smtp.gmail.com:587. The owner's Google sign-in (Settings › Connections › Google: the shared
PROCURATOR app through the relay, or the server's own client) carries the gmail.send scope. That grant lives here, in the web
broker. The mail broker keeps every rule it has (the draft, the owner's hash-bound approval, the recipients check, the record)
and asks this module for the last step only: send these exact bytes.

How the bytes travel: the mail broker writes the approved message to /var/lib/procurator-mail/outbox/<32 hex>.eml (root only)
and sends its name and SHA-256 over the owner socket (peercheck admits root on this server and the gateway, nobody else). This
module reads that one file, checks the hash, sends it with the Gmail API's media upload, and returns Google's message id. It
cannot compose, change or address a message, and the model has no path to it.
"""
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

OUTBOX = Path(os.environ.get('PROCURATOR_MAIL_OUTBOX', '/var/lib/procurator-mail/outbox'))
SEND_URL = 'https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send?uploadType=media'
SEND_JSON_URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send'   # mail release A2: the same send with a threadId
SCOPE = 'https://www.googleapis.com/auth/gmail.send'
NAME = re.compile(r'^[a-f0-9]{32}\.eml$')
MAX_BYTES = 35 * 1024 * 1024
ACTIONS = ('gmail_api_ready', 'gmail_api_send')


def _post(url, data, headers, timeout=60):
    req = urllib.request.Request(url, data=data, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or '{}')
        except ValueError:
            body = {}
        return e.code, body


class GmailApi:
    def __init__(self, oauth, outbox=OUTBOX, post=_post):
        self.oauth, self.outbox, self.post = oauth, Path(outbox), post

    def account(self, address=None):
        """The connected Google account that may send: the one whose address matches, else the first with gmail.send."""
        best = None
        with self.oauth.db() as db:
            rows = db.execute("SELECT a.alias, a.display, g.scopes FROM oauth_accounts a JOIN oauth_grants g ON g.id=a.grant_id "
                              "WHERE a.provider='google' AND a.status='active' AND g.status='connected' ORDER BY a.created").fetchall()
        for r in rows:
            try:
                scopes = json.loads(r['scopes'] or '[]')
            except ValueError:
                scopes = []
            if SCOPE not in scopes:
                continue
            if address and str(r['display']).lower() == str(address).lower():
                return {'alias': r['alias'], 'address': r['display']}
            best = best or {'alias': r['alias'], 'address': r['display']}
        return best

    def call(self, action, args, privileged=False):
        if not privileged:
            raise ValueError('Owner only.')
        a = args if isinstance(args, dict) else {}
        if action == 'gmail_api_ready':
            acct = self.account(a.get('address'))
            return {'ready': bool(acct), 'address': (acct or {}).get('address')}
        if action == 'gmail_api_send':
            return self.send(a)
        raise ValueError('Unknown action.')

    def send(self, a):
        name, want = str(a.get('name') or ''), str(a.get('sha256') or '')
        if not NAME.match(name) or not re.fullmatch(r'[a-f0-9]{64}', want):
            raise ValueError('Bad send request.')
        path = self.outbox / name
        try:
            if path.is_symlink() or path.stat().st_size > MAX_BYTES:
                raise ValueError('The message is too large for Gmail (35 MB).')
            data = path.read_bytes()
        except OSError:
            raise ValueError('The approved message was not found.')
        if hashlib.sha256(data).hexdigest() != want:
            raise ValueError('The message changed after it was handed over. Nothing was sent.')
        thread = a.get('thread_id')
        if thread is not None and not (isinstance(thread, str) and re.fullmatch(r'[A-Za-z0-9_-]{6,64}', thread)):
            raise ValueError('Bad thread id.')
        return self.send_bytes(data, a.get('address'), thread)

    def send_bytes(self, data, address=None, thread_id=None):
        """Also the dashboard's Test send (a message from the owner's address to itself) when port 587 is blocked."""
        acct = self.account(address)
        if not acct:
            raise ValueError('No Google account with sending allowed is connected (Settings › Connections › Google).')
        if address and '@' in str(acct['address']) and str(acct['address']).lower() != str(address).lower():
            # 0.59.3: with two Gmail accounts the review could name one and the message leave from the other. What was approved is what goes.
            raise ValueError('This email was written from %s, but the Google account connected for sending is %s. Nothing was sent.' % (address, acct['address']))
        token = self.oauth.access_token('google', acct['alias'])
        if thread_id:
            # A reply stays in the owner's Gmail thread: the exact approved bytes, base64url, with the thread's id.
            import base64
            payload = json.dumps({'raw': base64.urlsafe_b64encode(data).decode('ascii'), 'threadId': thread_id}).encode()
            status, body = self.post(SEND_JSON_URL, payload, {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        else:
            status, body = self.post(SEND_URL, data, {'Authorization': 'Bearer ' + token, 'Content-Type': 'message/rfc822'})
        if status != 200 or not body.get('id'):
            err = (body.get('error') or {}) if isinstance(body.get('error'), dict) else {}
            raise ValueError('Gmail refused the message (HTTP %s%s).' % (status, (': ' + re.sub(r'[^\w .,:-]', '', str(err.get('message') or ''))[:160]) if err else ''))
        return {'id': body['id'], 'thread': body.get('threadId'), 'address': acct['address']}
