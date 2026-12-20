"""Companion protocol v1, end to end without a Mac: the box (web/companion.py) -> a lane -> the browser worker's forwarding
(browser_worker.companion_forward) -> the reference Companion on a real Unix socket -> and back.

The reference Companion is written apart from the box's code, so these tests check the contract in PROTOCOL.md, as the Swift
Companion will meet it. They also hold the security rules: only signed jobs are acted on, answers must be signed, a message
goes only with an approval of exactly its text and recipient, and app switches hold on both sides."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'web'), str(HERE.parent / 'browser-worker')]

import companion as box                      # integrations/web/companion.py
import browser_worker as worker              # integrations/browser-worker/browser_worker.py
from reference import FakeMac, ReferenceCompanion

KEY = bytes(range(32))
OTHER = bytes(range(1, 33))


class Lane:
    """Stands in for Lanes.submit: the job goes to the worker's forwarding, which talks to the socket."""
    def __init__(self, sock, state='ok'):
        self.sock, self.state, self.jobs = sock, state, []
    def submit(self, machine, op, payload, timeout=70, grace=20):
        self.jobs.append((machine, op, payload))
        if self.state != 'ok':
            return '', self.state
        return worker.companion_forward(payload['envelope'], path=self.sock), 'ok'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.sock = str(d / 'companion.sock')
        os.environ['PROCURATOR_COMPANION_SOCKET'] = self.sock          # lets the forwarding run off a Mac, for these tests
        self.mac = FakeMac({'contacts': [{'id': 'K1', 'name': 'Maria Lopez', 'phones': ['+13055550142'], 'emails': []}],
                            'notes': [{'id': 'N1', 'title': 'Rent', 'text': 'Rent is due on the 1st.'}],
                            'threads': [{'id': 'T1', 'handle': '+13055550142', 'name': 'Maria Lopez',
                                         'messages': [{'at': '2026-12-19T18:40', 'from_me': False, 'text': 'Still on for Saturday?'}]}]})
        self.ref = ReferenceCompanion(KEY, 'mac', self.mac)
        self.stop, ready = threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self.ref.serve, args=(self.sock, ready, self.stop), daemon=True)
        self.thread.start()
        ready.wait(5)
        self.lane = Lane(self.sock)
        self.c = box.Companions(lanes=self.lane, secrets_dir=d / 'secrets', state_dir=d / 'state')
        (d / 'secrets' / 'companion').mkdir(parents=True)
        (d / 'secrets' / 'companion' / 'mac.key').write_text(KEY.hex())
    def tearDown(self):
        self.stop.set(); self.thread.join(3)
        os.environ.pop('PROCURATOR_COMPANION_SOCKET', None)
        self.tmp.cleanup()
    def kind(self, fn, *a, **kw):
        with self.assertRaises(box.CompanionError) as e:
            fn(*a, **kw)
        return e.exception.kind


class RoundTrip(Base):
    def test_status_and_the_default_switches(self):
        self.assertTrue(self.c.call('mac', 'status', {})['lab'])
        self.assertEqual(self.c.switches('mac')['messages_read'], False, 'Messages starts off on the box')
        self.assertEqual(self.c.switches('mac')['reminders'], True)

    def test_a_reminder_is_added_and_completed(self):
        rid = self.c.call('mac', 'reminders.add', {'list': 'L1', 'title': 'Renew license', 'due': '2026-12-24T09:00'})['id']
        self.assertEqual([r['title'] for r in self.c.call('mac', 'reminders.list', {'list': 'L1'})['items']], ['Renew license'])
        self.c.call('mac', 'reminders.complete', {'id': rid})
        self.assertEqual(self.c.call('mac', 'reminders.list', {'list': 'L1'})['items'], [])

    def test_a_note_is_appended_to_never_rewritten(self):
        self.c.call('mac', 'notes.append', {'id': 'N1', 'text': 'Paid December.'})
        text = self.c.call('mac', 'notes.read', {'id': 'N1'})['text']
        self.assertTrue(text.startswith('Rent is due on the 1st.'))
        self.assertIn('Paid December.', text)

    def test_messages_read_only_when_switched_on(self):
        self.assertEqual(self.kind(self.c.call, 'mac', 'messages.recent', {}), 'app_off')
        self.assertEqual(self.lane.jobs, [], 'refused on the box: no job was issued')
        self.c.set_switch('mac', 'messages_read', True)
        self.assertEqual(self.c.call('mac', 'messages.recent', {})['threads'][0]['last'], 'Still on for Saturday?')

    def test_a_switch_turned_off_at_the_mac_wins(self):
        self.mac.apps['notes'] = False
        self.assertEqual(self.kind(self.c.call, 'mac', 'notes.search', {'query': 'rent'}), 'app_off')

    def test_a_missing_item_and_bad_arguments(self):
        self.assertEqual(self.kind(self.c.call, 'mac', 'notes.read', {'id': 'N999'}), 'not_found')
        self.assertEqual(self.kind(self.c.call, 'mac', 'calendar.events', {'from': '2026-12-01', 'to': '2027-03-01'}), 'bad_args')
        self.assertEqual(self.kind(self.c.call, 'mac', 'reminders.add', {'list': 'L1', 'title': ''}), 'bad_args')
        self.assertEqual(self.kind(self.c.call, 'mac', 'files.read', {}), 'unknown_op')


class Messages(Base):
    def setUp(self):
        super().setUp()
        self.c.set_switch('mac', 'messages_send', True)
    def approved(self, to, text):
        return {'hash': box.approval_hash(KEY, to, text), 'card': 'card1'}

    def test_no_approval_no_job(self):
        self.assertEqual(self.kind(self.c.call, 'mac', 'messages.send', {'to': '+13055550142', 'text': 'Running late'}), 'not_approved')
        self.assertEqual(self.lane.jobs, [])
        self.assertEqual(self.mac.sent, [])

    def test_an_approval_of_other_words_or_another_person_sends_nothing(self):
        ap = self.approved('+13055550142', 'Running late')
        self.assertEqual(self.kind(self.c.call, 'mac', 'messages.send', {'to': '+13055550142', 'text': 'Running very late'}, approval=ap), 'not_approved')
        self.assertEqual(self.kind(self.c.call, 'mac', 'messages.send', {'to': '+13055550124', 'text': 'Running late'}, approval=ap), 'not_approved')
        self.assertEqual(self.mac.sent, [])

    def test_the_approved_message_is_sent_once(self):
        ap = self.approved('+13055550142', 'Running late, there by 7')
        self.assertTrue(self.c.call('mac', 'messages.send', {'to': '+13055550142', 'text': 'Running late, there by 7'}, approval=ap)['sent'])
        self.assertEqual(self.mac.sent, [{'to': '+13055550142', 'text': 'Running late, there by 7'}])

    def test_the_companion_checks_the_approval_itself(self):
        # a job built without the box's check (as a program holding the key but not the owner's approval would) is refused there
        jid, env = box.envelope(KEY, 'mac', 'reminders.lists', {})
        body = json.loads(env['body']); body.update(op='messages.send', args={'to': '+13055550142', 'text': 'hi'}, approval={'hash': '0' * 64, 'card': 'x'})
        text = json.dumps(body); raw = worker.companion_forward({'body': text, 'sig': box.sign(KEY, text)}, path=self.sock)
        self.assertEqual(self.kind(box.read_answer, KEY, jid, raw), 'not_approved')
        self.assertEqual(self.mac.sent, [])

    def test_unknown_recipient_and_links_are_refused(self):
        ap = self.approved('+12025550199', 'ok')
        self.assertEqual(self.kind(self.c.call, 'mac', 'messages.send', {'to': '+12025550199', 'text': 'ok'}, approval=ap), 'recipient_not_allowed')
        self.assertEqual(self.kind(self.c.call, 'mac', 'messages.send', {'to': '+13055550142', 'text': 'see https://x.example'},
                                   approval=self.approved('+13055550142', 'see https://x.example')), 'bad_args')
        self.assertEqual(self.mac.sent, [])


class Security(Base):
    def test_a_job_signed_with_another_key_is_refused_and_its_answer_is_not_trusted(self):
        jid, env = box.envelope(OTHER, 'mac', 'status', {})
        raw = worker.companion_forward(env, path=self.sock)
        self.assertEqual(self.kind(box.read_answer, OTHER, jid, raw), 'bad_signature', 'answers are signed with the Mac\'s key, not this one')
        self.assertEqual(json.loads(json.loads(raw)['body'])['error'], 'bad_signature', 'and the Companion did nothing')

    def test_a_job_is_done_once(self):
        jid, env = box.envelope(KEY, 'mac', 'reminders.add', {'list': 'L1', 'title': 'Once'})
        box.read_answer(KEY, jid, worker.companion_forward(env, path=self.sock))
        self.assertEqual(self.kind(box.read_answer, KEY, jid, worker.companion_forward(env, path=self.sock)), 'replayed')
        self.assertEqual(sum(1 for r in self.mac.reminders if r['title'] == 'Once'), 1)

    def test_an_old_job_is_refused(self):
        jid, env = box.envelope(KEY, 'mac', 'status', {}, now=lambda: time.time() - 300)
        self.assertEqual(self.kind(box.read_answer, KEY, jid, worker.companion_forward(env, path=self.sock)), 'expired')

    def test_a_job_for_another_mac_is_refused(self):
        jid, env = box.envelope(KEY, 'studio', 'status', {})
        self.assertEqual(self.kind(box.read_answer, KEY, jid, worker.companion_forward(env, path=self.sock)), 'wrong_machine')

    def test_an_answer_to_another_job_or_unsigned_is_not_trusted(self):
        jid, env = box.envelope(KEY, 'mac', 'status', {})
        raw = worker.companion_forward(env, path=self.sock)
        self.assertEqual(self.kind(box.read_answer, KEY, 'f' * 16, raw), 'failed')
        self.assertEqual(self.kind(box.read_answer, KEY, jid, json.dumps({'ok': True, 'result': {'sent': True}})), 'bad_signature')

    def test_a_program_squatting_on_the_socket_cannot_answer_for_the_companion(self):
        self.stop.set(); self.thread.join(3)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); srv.bind(self.sock); srv.listen(1)
        def fake():
            conn, _ = srv.accept(); conn.recv(70000)
            body = json.dumps({'v': 1, 'kind': 'answer', 'id': '0' * 16, 'ok': True, 'result': {'sent': True}})
            conn.sendall((json.dumps({'body': body, 'sig': '0' * 64}) + '\n').encode()); conn.close()
        threading.Thread(target=fake, daemon=True).start()
        self.c.set_switch('mac', 'reminders', True)
        self.assertEqual(self.kind(self.c.call, 'mac', 'reminders.lists', {}), 'bad_signature')
        srv.close()

    def test_not_paired_unreachable_and_lost(self):
        self.c.unpair('mac')
        self.assertEqual(self.kind(self.c.call, 'mac', 'status', {}), 'not_paired')
        self.c.secrets.joinpath('mac.key').write_text(KEY.hex())
        self.stop.set(); self.thread.join(3)
        self.assertEqual(self.kind(self.c.call, 'mac', 'status', {}), 'unreachable')
        self.c.lanes = Lane(self.sock, state='withdrawn')
        self.assertEqual(self.kind(self.c.call, 'mac', 'status', {}), 'unreachable')

    def test_pairing_makes_a_new_private_key(self):
        k = self.c.pair('mac')
        self.assertEqual(len(bytes.fromhex(k)), 32)
        self.assertEqual(oct(os.stat(self.c.secrets / 'mac.key').st_mode & 0o777), '0o600')
        self.assertNotEqual(bytes.fromhex(k), KEY)
        self.assertEqual(self.kind(self.c.call, 'mac', 'status', {}), 'bad_signature', 'the Companion still holds the old key')


class Worker(unittest.TestCase):
    def test_forwarding_off_a_mac_says_unsupported(self):
        os.environ.pop('PROCURATOR_COMPANION_SOCKET', None)
        if worker.MAC:
            self.skipTest('this machine is a Mac')
        self.assertEqual(json.loads(worker.companion_forward({'body': '{}', 'sig': 'x'}))['error'], 'unsupported')

    def test_a_missing_socket_or_a_plain_file_is_unreachable(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'companion.sock')
            os.environ['PROCURATOR_COMPANION_SOCKET'] = p
            try:
                self.assertEqual(json.loads(worker.companion_forward({'body': '{}', 'sig': 'x'}, path=p))['error'], 'unreachable')
                Path(p).write_text('not a socket')
                self.assertEqual(json.loads(worker.companion_forward({'body': '{}', 'sig': 'x'}, path=p))['error'], 'unreachable')
            finally:
                os.environ.pop('PROCURATOR_COMPANION_SOCKET', None)

    def test_the_worker_passes_apple_jobs_on_and_does_nothing_else_with_them(self):
        seen = []
        orig = worker.companion_forward
        worker.companion_forward = lambda env, **kw: seen.append(env) or '{"x":1}'
        try:
            out = worker.Worker.handle(object.__new__(worker.Worker), {'op': 'apple', 'envelope': {'body': 'b', 'sig': 's'}})
        finally:
            worker.companion_forward = orig
        self.assertEqual(out, {'raw': '{"x":1}'})
        self.assertEqual(seen, [{'body': 'b', 'sig': 's'}])


if __name__ == '__main__':
    unittest.main()
