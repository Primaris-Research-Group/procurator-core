"""0.59.15 (Dec 27, a signing site on the PC): Chrome's own permission boxes reach the owner's chat as buttons, and only he answers them
(chrome_asks.py). The boxes themselves, in a real Chrome, are tested in web-plugin/runner.asks.test.cjs."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from broker import Broker
from test_broker import Provider

ASK = {'session': 'abcdef0123456789', 'origin': 'https://apps.example.com', 'kinds': ['geolocation'], 'since': 1}


class Asks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)
        self.sent, self.jobs, self.answers = [], [], []
        self.p.telegram_buttons = lambda text, rows: self.sent.append((text, rows))

        def submit(machine, op, payload, timeout=0, grace=0):
            self.jobs.append((machine, op, payload)); return self.answers.pop(0) if self.answers else (json.dumps({'ok': True, 'closed': 1, 'open': 1, 'browser': True}), 'ok')
        m = mock.patch.object(self.b.lanes, 'submit', submit); m.start(); self.addCleanup(m.stop)

    def tell(self, **over): self.b.machine_asks({'name': 'pc', 'asks': [{**ASK, **over}]})
    def data(self, n=-1): return [b['callback_data'] for row in self.sent[n][1] for b in row]
    def tap(self, line): code, d = line.split()[1:]; return self.b.call('web_ask', {'code': code, 'decision': d}, True)

    def test_he_gets_the_choices_once(self):
        for _ in range(3): self.tell()
        self.assertEqual(len(self.sent), 1); text, rows = self.sent[0]
        self.assertIn('apps.example.com wants to know your location', text); self.assertIn('on your PC', text)
        self.assertEqual([b['text'] for r in rows for b in r], ['Never on this site', 'Allow this time', 'Always on this site'])
        self.assertTrue(all(d.startswith('/webask ') and len(d) < 64 for d in self.data()))
        self.tell(origin='https://shop.example.com'); self.assertEqual(len(self.sent), 2)

    def test_a_tap_does_what_it_says_and_is_used_up(self):
        self.tell(); never, once, always = self.data()
        r = self.tap(never)
        self.assertEqual(self.jobs, [('pc', 'permission', {'session_id': ASK['session'], 'origin': ASK['origin'], 'kinds': ['geolocation'], 'decision': 'never'})])
        self.assertIn('apps.example.com will not know your location', r['text']); self.assertIn('The box is closed.', r['text'])
        with self.assertRaisesRegex(ValueError, 'no longer open'): self.tap(once)
        listed = self.b.call('web_ask', {}, True)['text']; self.assertIn('apps.example.com: never', listed); self.assertIn('/webask apps.example.com ask', listed)
        self.assertIn('has to ask again', self.b.call('web_ask', {'code': 'apps.example.com', 'decision': 'ask'}, True)['text']); self.assertEqual(self.jobs[-1][2]['decision'], 'forget')
        self.assertNotIn('never.', self.b.call('web_ask', {}, True)['text'].split('Decided')[1])

    def test_this_time_leaves_no_lasting_rule(self):
        self.tell(kinds=['camera', 'microphone']); self.assertIn('wants to use your camera and microphone', self.sent[0][0])
        r = self.tap(self.data()[1]); self.assertIn('until its last tab is closed', r['text']); self.assertIn('load the page again', r['text'])
        self.assertEqual(self.b.owner_json('chrome_ask_rules', {}), {})

    def test_the_model_cannot_answer_it(self):
        self.tell(); code = self.data()[0].split()[1]
        with self.assertRaisesRegex(ValueError, 'Only the owner'): self.b.call('web_ask', {'code': code, 'decision': 'always'})
        self.assertEqual(self.jobs, [])

    def test_a_page_read_tells_him_at_once_and_the_model_one_line(self):
        res = {'ok': True, 'snapshot': {'url': 'https://apps.example.com/sign', 'chrome_ask': {'kinds': ['geolocation'], 'origin': 'https://apps.example.com'}}}
        self.b.home_result({'id': 's', 'provider_id': 'home:pc:' + ASK['session']}, 'snapshot', res)
        self.assertEqual(len(self.sent), 1); self.assertIn('only the owner answers it', res['snapshot']['chrome_ask']); self.assertIn('so go on', res['snapshot']['chrome_ask'])
        self.tell(); self.assertEqual(len(self.sent), 1, 'the check-in of the same computer is the same question')

    def test_nonsense_is_dropped_and_a_computer_that_does_not_answer_is_said(self):
        for bad in ({'origin': 'chrome://settings'}, {'origin': 'https://x.example.com/path'}, {'kinds': ['cookies']}, {'kinds': []}): self.tell(**bad)
        self.assertEqual(self.sent, [])
        self.tell(); self.answers = [(json.dumps({'ok': False, 'browser': False}), 'ok'), ('', 'withdrawn')]
        with self.assertRaisesRegex(ValueError, 'its browser is closed'): self.tap(self.data()[1])
        with self.assertRaisesRegex(ValueError, 'did not take the request'): self.tap(self.data()[1])
        self.assertEqual(len(self.b.chrome_asks().rows()), 1, 'the question stays open')


if __name__ == '__main__':
    unittest.main()
