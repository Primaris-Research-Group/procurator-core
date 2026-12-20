#!/usr/bin/env python3
"""Reference PROCURATOR Companion (protocol v1, PROTOCOL.md), in Python, for tests and the Linux CI.

It is written apart from the box's web/companion.py on purpose: the box and the Companion each read the protocol on their own,
as the Swift Companion will, so a test where they agree checks the contract and not one shared helper. It keeps its Apple data
in memory (a small fake Mac), answers on a Unix socket, and is never installed anywhere: the real Companion is the signed Swift
app in integrations/companion-mac.

    python3 reference.py SOCKET KEYHEX [--machine mac] [--data data.json]
"""
import hashlib
import hmac
import json
import os
import re
import socket
import sys
import threading
import time

LINK = re.compile(r'(?i)https?://|\bwww\.')
APP_OF = {'reminders': 'reminders', 'notes': 'notes', 'calendar': 'calendar', 'contacts': 'contacts'}


def _sign(key, body):
    return hmac.new(key, body.encode('utf-8'), hashlib.sha256).hexdigest()


class FakeMac:
    """The Apple data of a pretend Mac, and what was done to it (for the tests to check)."""
    def __init__(self, data=None):
        d = data or {}
        self.lists = d.get('lists') or [{'id': 'L1', 'name': 'Home'}]
        self.reminders = d.get('reminders') or []
        self.notes = d.get('notes') or []
        self.events = d.get('events') or []
        self.calendars = d.get('calendars') or [{'id': 'C1', 'name': 'Home'}]
        self.contacts = d.get('contacts') or []
        self.threads = d.get('threads') or []
        self.allow = set(d.get('allow') or [])
        self.grants = {g: True for g in ('full_disk_access', 'reminders', 'calendars', 'contacts', 'automation_notes', 'automation_messages')}
        self.apps = {a: True for a in ('reminders', 'notes', 'calendar', 'contacts', 'messages_read', 'messages_send')}
        self.sent = []
        self.n = 100

    def new_id(self, p):
        self.n += 1
        return '%s%d' % (p, self.n)

    def known_handle(self, h):
        return h in self.allow or any(h in c.get('phones', []) + c.get('emails', []) for c in self.contacts)

    def do(self, op, a):
        if op == 'status':
            return {'version': 'reference-1', 'macos': '0', 'grants': dict(self.grants), 'apps': dict(self.apps), 'lab': True}
        if op == 'reminders.lists':
            return {'lists': [{'id': l['id'], 'name': l['name'], 'open': sum(1 for r in self.reminders if r['list'] == l['id'] and not r.get('done'))} for l in self.lists]}
        if op == 'reminders.list':
            if not any(l['id'] == a['list'] for l in self.lists):
                raise Refusal('not_found')
            return {'items': [{k: r.get(k, '') for k in ('id', 'title', 'due', 'notes', 'priority')} for r in self.reminders if r['list'] == a['list'] and not r.get('done')]}
        if op == 'reminders.add':
            if not any(l['id'] == a['list'] for l in self.lists):
                raise Refusal('not_found')
            r = {'id': self.new_id('R'), 'list': a['list'], 'title': a['title'], 'due': a.get('due', ''), 'notes': a.get('notes', ''), 'priority': 0}
            self.reminders.append(r)
            return {'id': r['id']}
        if op == 'reminders.complete':
            r = next((r for r in self.reminders if r['id'] == a['id']), None)
            if not r:
                raise Refusal('not_found')
            r['done'] = True
            return {'id': r['id'], 'done': True}
        if op == 'notes.search':
            q = a['query'].lower()
            hits = [n for n in self.notes if q in n['title'].lower() or q in n['text'].lower()]
            return {'notes': [{'id': n['id'], 'title': n['title'], 'folder': n.get('folder', 'Notes'), 'modified': n.get('modified', ''), 'snippet': n['text'][:160]} for n in hits[:50]]}
        if op == 'notes.read':
            n = next((n for n in self.notes if n['id'] == a['id']), None)
            if not n:
                raise Refusal('not_found')
            return {'id': n['id'], 'title': n['title'], 'folder': n.get('folder', 'Notes'), 'modified': n.get('modified', ''), 'text': n['text'][:40000], 'cut': len(n['text']) > 40000}
        if op == 'notes.create':
            n = {'id': self.new_id('N'), 'title': a['title'], 'text': a['text'], 'folder': a.get('folder', 'Notes')}
            self.notes.append(n)
            return {'id': n['id']}
        if op == 'notes.append':
            n = next((n for n in self.notes if n['id'] == a['id']), None)
            if not n:
                raise Refusal('not_found')
            n['text'] += '\n\n' + time.strftime('%Y-%m-%d') + ': ' + a['text']
            return {'id': n['id']}
        if op == 'calendar.events':
            return {'events': [e for e in self.events if a['from'] <= e['start'][:10] <= a['to']][:300]}
        if op == 'calendar.create':
            if not any(c['id'] == a['calendar'] for c in self.calendars):
                raise Refusal('not_found')
            e = {'id': self.new_id('E'), 'calendar': a['calendar'], 'title': a['title'], 'start': a['start'], 'end': a['end'],
                 'location': a.get('location', ''), 'notes': a.get('notes', '')}
            self.events.append(e)
            return {'id': e['id']}
        if op == 'contacts.search':
            q = a['query'].lower()
            return {'contacts': [{k: c.get(k) for k in ('id', 'name', 'phones', 'emails')} for c in self.contacts if q in c['name'].lower()][:25]}
        if op == 'messages.recent':
            out = []
            for t in self.threads[:a.get('limit', 20)]:
                last = t['messages'][-1] if t['messages'] else {}
                out.append({'id': t['id'], 'handle': t['handle'], 'name': t.get('name', ''), 'last': last.get('text', ''), 'at': last.get('at', ''), 'from_me': bool(last.get('from_me'))})
            return {'threads': out}
        if op == 'messages.thread':
            t = next((t for t in self.threads if t['id'] == a['id']), None)
            if not t:
                raise Refusal('not_found')
            n = a.get('limit', 50)
            return {'messages': t['messages'][-n:], 'cut': len(t['messages']) > n}
        if op == 'messages.search':
            q = a['query'].lower()
            return {'messages': [{'thread': t['id'], 'handle': t['handle'], 'name': t.get('name', ''), **m} for t in self.threads for m in t['messages'] if q in m['text'].lower()][:50]}
        if op == 'messages.send':
            self.sent.append({'to': a['to'], 'text': a['text']})
            return {'sent': True, 'at': time.strftime('%Y-%m-%dT%H:%M:%S')}
        raise Refusal('unknown_op')


class Refusal(Exception):
    def __init__(self, kind, detail=''):
        super().__init__(kind)
        self.kind, self.detail = kind, detail


class ReferenceCompanion:
    APPS = {'reminders.lists': 'reminders', 'reminders.list': 'reminders', 'reminders.add': 'reminders', 'reminders.complete': 'reminders',
            'notes.search': 'notes', 'notes.read': 'notes', 'notes.create': 'notes', 'notes.append': 'notes',
            'calendar.events': 'calendar', 'calendar.create': 'calendar', 'contacts.search': 'contacts',
            'messages.recent': 'messages_read', 'messages.thread': 'messages_read', 'messages.search': 'messages_read', 'messages.send': 'messages_send'}

    def __init__(self, key, machine='mac', mac=None, now=time.time):
        self.key, self.machine, self.mac, self.now = key, machine, mac or FakeMac(), now
        self.seen = {}
        self.lock = threading.Lock()

    def answer(self, job_id, ok, result=None, error=None, detail=''):
        body = {'v': 1, 'kind': 'answer', 'id': job_id, 'ok': ok}
        body.update({'result': result} if ok else {'error': error, 'detail': detail})
        text = json.dumps(body, separators=(',', ':'))
        return json.dumps({'body': text, 'sig': _sign(self.key, text)})

    def handle_line(self, line):
        try:
            env = json.loads(line)
            body_text, sig = env['body'], env['sig']
        except (ValueError, KeyError, TypeError):
            return self.answer(None, False, error='bad_job')
        if not isinstance(body_text, str) or not isinstance(sig, str) or not hmac.compare_digest(sig, _sign(self.key, body_text)):
            return self.answer(None, False, error='bad_signature')
        try:
            job = json.loads(body_text)
        except ValueError:
            return self.answer(None, False, error='bad_job')
        jid = job.get('id') if isinstance(job, dict) else None
        if not isinstance(job, dict) or job.get('v') != 1 or job.get('kind') != 'job' or not isinstance(jid, str) or not re.match(r'^[0-9a-f]{16}$', jid) \
                or not isinstance(job.get('args'), dict) or type(job.get('issued')) is not int or type(job.get('ttl')) is not int:
            return self.answer(jid if isinstance(jid, str) else None, False, error='bad_job')
        if job.get('machine') != self.machine:
            return self.answer(jid, False, error='wrong_machine')
        t = int(self.now())
        if not 5 <= job['ttl'] <= 120 or job['issued'] + job['ttl'] < t or job['issued'] > t + 30:
            return self.answer(jid, False, error='expired')
        with self.lock:
            self.seen = {k: v for k, v in self.seen.items() if v > t - 600}
            if jid in self.seen:
                return self.answer(jid, False, error='replayed')
            self.seen[jid] = t
        op, a = job.get('op'), job['args']
        if op != 'status' and op not in self.APPS:
            return self.answer(jid, False, error='unknown_op')
        if op in self.APPS and not self.mac.apps.get(self.APPS[op]):
            return self.answer(jid, False, error='app_off', detail=self.APPS[op])
        if op == 'messages.send':
            to, text, ap = a.get('to'), a.get('text'), job.get('approval')
            if not isinstance(to, str) or not isinstance(text, str) or not text or len(text) > 2000 or LINK.search(text):
                return self.answer(jid, False, error='bad_args')
            want = hmac.new(self.key, ('send\n' + to + '\n' + text).encode('utf-8'), hashlib.sha256).hexdigest()
            if not isinstance(ap, dict) or not isinstance(ap.get('hash'), str) or not hmac.compare_digest(ap['hash'], want):
                return self.answer(jid, False, error='not_approved')
            if not self.mac.known_handle(to):
                return self.answer(jid, False, error='recipient_not_allowed')
        elif job.get('approval') is not None:
            return self.answer(jid, False, error='bad_job')
        try:
            return self.answer(jid, True, result=self.mac.do(op, a))
        except Refusal as r:
            return self.answer(jid, False, error=r.kind, detail=r.detail)
        except (KeyError, TypeError):
            return self.answer(jid, False, error='bad_args')

    def serve(self, path, ready=None, stop=None):
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(path)
        os.chmod(path, 0o600)
        srv.listen(4)
        srv.settimeout(0.2)
        if ready:
            ready.set()
        try:
            while not (stop and stop.is_set()):
                try:
                    conn, _ = srv.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(5)
                    buf = b''
                    while b'\n' not in buf and len(buf) < 70000:
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        buf += chunk
                    conn.sendall((self.handle_line(buf.split(b'\n', 1)[0].decode('utf-8', 'replace')) + '\n').encode())
        finally:
            srv.close()
            try:
                os.unlink(path)
            except OSError:
                pass


if __name__ == '__main__':
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit(__doc__)
    machine = args[args.index('--machine') + 1] if '--machine' in args else 'mac'
    data = json.load(open(args[args.index('--data') + 1])) if '--data' in args else None
    ReferenceCompanion(bytes.fromhex(args[1]), machine, FakeMac(data)).serve(args[0])
