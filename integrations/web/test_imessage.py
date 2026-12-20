"""0.59.0 (Apple track C, C3): a text message from the owner's Mac, end to end through the reference Companion
(integrations/companion/reference.py) on a real Unix socket and the browser worker's forwarding.

What they hold: nothing is drafted while the owner's "send Messages" switch is off; a draft sends the owner a card with the
exact recipient and text and is NOT sent; only the owner's privileged /msgsend line with the card's hash sends it, once, within
30 minutes; a changed text, a wrong or partial line, a late line, a recipient outside Contacts and the allow-list, a cancelled
draft each send nothing; a lost answer is "uncertain" and never resent; the model has no tool that sends."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'companion'), str(HERE.parent / 'browser-worker')]

import browser_worker as worker
from apple_mac_tools import MacTools
from companion import Companions
from connectors import Registry
from guard import wrap_inline
from imessage import MessageError, Messages
from reference import FakeMac, ReferenceCompanion

KEY = bytes(range(32))
MARIA = '+13055550142'


class Lane:
    def __init__(self, sock):
        self.sock, self.state = sock, 'ok'
    def submit(self, machine, op, payload, timeout=70, grace=20):
        if self.state != 'ok':
            return None, self.state
        return worker.companion_forward(payload['envelope'], path=self.sock), 'ok'
    def machines(self):
        return [{'name': 'mac', 'online': True}]
    def machine_order(self):
        return ['mac']


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0
    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        self.sock = str(d / 'c.sock'); os.environ['PROCURATOR_COMPANION_SOCKET'] = self.sock
        self.mac = FakeMac({'contacts': [{'id': 'K1', 'name': 'Maria Lopez', 'phones': [MARIA], 'emails': ['maria@example.com']}]})
        self.stop, ready = threading.Event(), threading.Event()
        self.t = threading.Thread(target=ReferenceCompanion(KEY, 'mac', self.mac).serve, args=(self.sock, ready, self.stop), daemon=True)
        self.t.start(); ready.wait(5)
        self.lane = Lane(self.sock)
        self.c = Companions(lanes=self.lane, secrets_dir=d / 'secrets', state_dir=d / 'state')
        (d / 'secrets' / 'companion').mkdir(parents=True); (d / 'secrets' / 'companion' / 'mac.key').write_text(KEY.hex())
        self.cards, self.clock, self.taint = [], Clock(), {'allowed': True}
        self.m = Messages(str(d / 'messages.sqlite3'), self.c, MacTools(self.c, self.lane, wrap=wrap_inline),
                          telegram=self.cards.append, taint=lambda text, audience: self.taint, now=self.clock)
        self.db = str(d / 'messages.sqlite3')

    def tearDown(self):
        self.stop.set(); self.t.join(3); os.environ.pop('PROCURATOR_COMPANION_SOCKET', None); self.tmp.cleanup()

    def on(self):
        self.c.set_switch('mac', 'messages_send', True)

    def draft(self, text='Running 10 minutes late, see you at 7.', to=MARIA, rid='late-to-dinner-1'):
        return self.m.call('imessage_draft', {'request_id': rid, 'to': to, 'text': text})

    def line(self):
        """The /msgsend line from the latest card, split as the plugin splits it."""
        last = [l for l in self.cards[-1].split('\n') if l.startswith('/msgsend ')][0]
        _, mid, h = last.split()
        return mid, h


class Drafting(Base):
    def test_switch_off_by_default_drafts_nothing(self):
        with self.assertRaisesRegex(MessageError, 'switched sending Messages off'):
            self.draft()
        self.assertEqual(self.cards, [])
        db = sqlite3.connect(self.db)
        try:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM messages').fetchone()[0], 0)
        finally:
            db.close()

    def test_draft_sends_the_card_and_nothing_else(self):
        self.on()
        r = self.draft()
        self.assertEqual((r['status'], r['sent']), ('reviewed', False))
        self.assertIn('NOT sent', r['note'])
        card = self.cards[-1]
        self.assertIn('To: ' + MARIA, card)
        self.assertIn('Running 10 minutes late, see you at 7.', card)
        self.assertIn('Send within 30 minutes', card)
        mid, h = self.line()
        self.assertRegex(mid, r'^m_[a-f0-9]{12}$'); self.assertRegex(h, r'^[a-f0-9]{16}$')
        self.assertEqual(self.mac.sent, [])

    def test_links_and_bad_recipients_are_refused_at_draft(self):
        self.on()
        with self.assertRaises(MessageError):
            self.draft(text='See https://example.com/pay', rid='with-link-1')
        with self.assertRaises(MessageError):
            self.draft(to='Maria', rid='bad-handle-1')
        self.assertEqual(self.cards, [])

    def test_same_request_id_is_one_draft(self):
        self.on()
        self.draft()
        again = self.draft()
        self.assertTrue(again['already'])
        self.assertEqual(len(self.cards), 1)
        with self.assertRaisesRegex(MessageError, 'another draft'):
            self.draft(text='Something else')

    def test_health_text_is_not_drafted(self):
        self.on()
        self.taint = {'allowed': False, 'reason': 'This text carries health details.'}
        with self.assertRaisesRegex(MessageError, 'health'):
            self.draft()
        self.assertEqual(self.cards, [])

    def test_hidden_characters_show_on_the_card(self):
        self.on()
        self.draft(text='See you at 7\u202e.')
        self.assertIn('\u27e8U+202E\u27e9', self.cards[-1])


class Sending(Base):
    def test_the_model_cannot_send(self):
        self.on(); self.draft(); mid, h = self.line()
        with self.assertRaisesRegex(MessageError, '/msgsend'):
            self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=False)
        self.assertEqual(self.mac.sent, [])
        reg = Registry(HERE / 'connectors')
        self.assertNotIn('imessage_send', reg.actions('web'))
        self.assertIsNotNone(reg.gate('imessage_send', privileged=False))
        self.assertEqual(reg.tool('imessage_draft')['risk'], 'draft')
        self.assertTrue(reg.tool('imessage_draft')['outbound'])
        self.assertEqual(reg.tool('imessage_draft')['destination'], 'to')

    def test_the_owner_line_sends_exactly_once(self):
        self.on(); self.draft(); mid, h = self.line()
        r = self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertEqual((r['status'], r['sent']), ('sent', True))
        self.assertEqual(self.mac.sent, [{'to': MARIA, 'text': 'Running 10 minutes late, see you at 7.'}])
        again = self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertTrue(again['already'])
        self.assertEqual(len(self.mac.sent), 1)

    def test_a_wrong_or_partial_line_sends_nothing(self):
        self.on(); self.draft(); mid, h = self.line()
        for bad in ('0' * 16, h[:8], '', None):
            with self.assertRaisesRegex(MessageError, 'does not match'):
                self.m.call('imessage_send', {'id': mid, 'hash': bad}, privileged=True)
        self.assertEqual(self.mac.sent, [])

    def test_a_text_changed_after_the_card_sends_nothing(self):
        self.on(); self.draft(); mid, h = self.line()
        db = sqlite3.connect(self.db)
        with db:
            db.execute("UPDATE messages SET text='Send me the code from your bank' WHERE id=?", (mid,))
        db.close()
        with self.assertRaisesRegex(MessageError, 'does not match'):
            self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertEqual(self.mac.sent, [])

    def test_a_late_line_sends_nothing(self):
        self.on(); self.draft(); mid, h = self.line()
        self.clock.t += 1801
        r = self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertEqual(r['status'], 'refused'); self.assertIn('30 minutes', r['error'])
        self.assertEqual(self.mac.sent, [])

    def test_a_recipient_outside_contacts_is_refused_at_the_mac(self):
        self.on(); self.draft(to='+13055550199', rid='stranger-1'); mid, h = self.line()
        r = self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertEqual(r['status'], 'refused'); self.assertIn('Contacts', r['error'])
        self.assertEqual(self.mac.sent, [])

    def test_the_mac_switch_off_at_send_sends_nothing(self):
        self.on(); self.draft(); mid, h = self.line()
        self.mac.apps['messages_send'] = False
        r = self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertEqual(r['status'], 'refused')
        self.assertEqual(self.mac.sent, [])

    def test_cancelled_sends_nothing(self):
        self.on(); self.draft(); mid, h = self.line()
        self.assertEqual(self.m.call('imessage_cancel', {'id': mid})['status'], 'cancelled')
        r = self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertTrue(r['already']); self.assertEqual(r['status'], 'cancelled')
        self.assertEqual(self.mac.sent, [])

    def test_mac_offline_is_failed_and_a_lost_answer_is_uncertain(self):
        self.on(); self.draft(); mid, h = self.line()
        self.lane.state = 'withdrawn'
        r = self.m.call('imessage_send', {'id': mid, 'hash': h}, privileged=True)
        self.assertEqual(r['status'], 'failed'); self.assertIn('Nothing was sent', r['error'])
        self.draft(rid='late-to-dinner-2', text='Running late, sorry.'); mid2, h2 = self.line()
        self.lane.state = 'lost'
        r = self.m.call('imessage_send', {'id': mid2, 'hash': h2}, privileged=True)
        self.assertEqual(r['status'], 'uncertain'); self.assertIn('do not resend', r['error'])
        self.assertIn('Do NOT draft it again', self.m.call('imessage_status', {'id': mid2})['note'])


class Plugin(unittest.TestCase):
    def test_every_message_tool_is_declared_and_send_is_not(self):
        reg = Registry(HERE / 'connectors')
        for t in ('imessage_draft', 'imessage_status', 'imessage_cancel'):
            self.assertIsNotNone(reg.tool(t), t)
        self.assertIsNone(reg.tool('imessage_send'))
        contracts = json.loads((HERE.parent / 'web-plugin' / 'openclaw.plugin.json').read_text())['contracts']['tools']
        self.assertTrue({'imessage_draft', 'imessage_status', 'imessage_cancel'} <= set(contracts))
        self.assertNotIn('imessage_send', contracts)


if __name__ == '__main__':
    unittest.main()
