"""0.59.14: a line without words is taken out of the owner's chat (chat_line), and a card asks for the sign (quietend.mjs)."""
import json, tempfile, unittest, urllib.error
from pathlib import Path
from unittest.mock import patch
import broker
from broker import Broker, CARD_SENT_REPLY


class Provider:
    def __init__(self): self.calls = []
    def telegram(self, m, *a): pass
    def telegram_delete(self, n): self.calls.append(('delete', n)); return True
    def telegram_status(self, text, n=None): self.calls.append(('edit', n, text)); return n


class ChatLine(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.p = Provider(); self.b = Broker(Path(t.name) / 'b.sqlite3', self.p)

    def test_out_or_changed_and_only_for_the_owner_socket(self):
        self.assertEqual(self.b.call('chat_line', {'message_id': '4711'}, True), {'deleted': True})
        self.assertEqual(self.b.call('chat_line', {'message_id': 4712, 'text': 'What ran: 1 read.'}, True), {'changed': True, 'message_id': '4712'})
        self.assertEqual(self.p.calls, [('delete', '4711'), ('edit', '4712', 'What ran: 1 read.')])
        with self.assertRaisesRegex(ValueError, 'owner socket|not shared|Owner only'): self.b.call('chat_line', {'message_id': '4711'}, False)
        for bad in ({}, {'message_id': 'x'}, {'message_id': '1; 2'}, {'message_id': '1', 'text': ''}, {'message_id': '1', 'text': 'x' * 5000}):
            with self.assertRaises(ValueError): self.b.call('chat_line', bad, True)
        self.assertEqual(len(self.p.calls), 2)

    def test_the_card_asks_for_the_sign_and_a_wake_for_silence(self):
        self.assertIn('end this turn with exactly 👆 and nothing else', CARD_SENT_REPLY)
        self.assertIn('In a turn PROCURATOR started, reply with exactly NO_REPLY', CARD_SENT_REPLY)

    def test_telegram_deletes_one_message_of_the_owners_chat(self):
        asked = []
        class Answer:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, *a): return b'{"ok":true}'
        def urlopen(req, timeout=0):
            asked.append((req.full_url.rsplit('/', 1)[1], json.loads(req.data)))
            if len(asked) > 1: raise urllib.error.HTTPError(req.full_url, 400, 'message to delete not found', {}, None)
            return Answer()
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / '.env').write_text('TELEGRAM_BOT_TOKEN=1:lab\n')
            real = next(c for c in vars(broker).values() if isinstance(c, type) and 'telegram_delete' in vars(c)).__new__(next(c for c in vars(broker).values() if isinstance(c, type) and 'telegram_delete' in vars(c)))
            with patch.object(broker, 'BASE', Path(d)), patch.object(broker, 'OWNER', 100000001), patch.object(broker, 'keys_off', lambda: False), patch.object(broker.urllib.request, 'urlopen', urlopen):
                self.assertTrue(real.telegram_delete('4711')); self.assertFalse(real.telegram_delete('4711'))
        self.assertEqual(asked[0], ('deleteMessage', {'chat_id': 100000001, 'message_id': 4711}))


if __name__ == '__main__':
    unittest.main()
