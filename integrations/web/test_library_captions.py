"""0.33.1 photo captions: a stored picture is described once so it can be found; scrubbed, budgeted, retried, and switchable."""
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as broker_mod
import library as library_mod
import look as look_mod
from broker import Broker
from test_broker import Provider

PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 64


def png(n):
    return PNG + bytes([n]) * 8


class Captions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name) / 'run'
        (self.run_dir / 'inbox').mkdir(parents=True)
        self.old_run, broker_mod.RUN = broker_mod.RUN, self.run_dir
        self.old = (library_mod.CAPTION_DAILY_IMAGES, library_mod.CAPTION_DAILY_USD)
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', Provider())
        self.lib = self.b.library_parts()
        self.b.library_notifier.send = lambda t: None
        self.calls = []
        self.answer = lambda mime: ('Whiteboard with a sprint plan. Text: "Launch Friday".', 0.002)

        def caller(key, model, b64, mime):
            self.calls.append(mime)
            return self.answer(mime)
        self.b.look.key_reader = lambda: 'test-key'
        self.b.look.caption_caller = caller
        self.clock = [1_800_000_000.0]
        self.lib.now = lambda: self.clock[0]

    def tearDown(self):
        broker_mod.RUN = self.old_run
        library_mod.CAPTION_DAILY_IMAGES, library_mod.CAPTION_DAILY_USD = self.old
        self.tmp.cleanup()

    def pic(self, n=1):
        return self.lib.capture(png(n), 'photo%d.png' % n)

    def test_picture_becomes_searchable_and_original_is_unchanged(self):
        it = self.pic()
        self.assertEqual(it['status'], 'stored_only')
        self.assertEqual(self.b.library_caption_tick(), 1)
        it = self.lib.item(it['id'])
        self.assertEqual((it['status'], it['kind'], it['parts']), ('ready', 'image', 1))
        hits = self.b.call('library_search', {'query': 'sprint whiteboard'}, False)['hits']
        self.assertEqual(hits[0]['item'], it['id'])
        self.assertEqual(self.lib.original(it['id'])[0].read_bytes(), png(1))
        self.assertEqual(self.b.library_caption_tick(), 0, 'described once')
        self.assertEqual(len(self.calls), 1)

    def test_card_numbers_and_keys_are_scrubbed(self):
        self.answer = lambda m: ('A receipt. Card 4111 1111 1111 1111, key sk-ant-abcdefghijklmnopqrstuvwx, SSN 123-45-6789, total 20.', 0.001)
        it = self.pic()
        self.b.library_caption_tick()
        text = self.b.call('library_read', {'item': it['id']}, False)['text']
        for secret in ('4111', 'sk-ant', '123-45-6789'):
            self.assertNotIn(secret, text)
        self.assertIn('[card number removed]', text)
        self.assertIn('total 20', text)

    def test_daily_image_cap_and_next_day_retry(self):
        library_mod.CAPTION_DAILY_IMAGES = 2
        ids = [self.pic(n)['id'] for n in range(1, 5)]
        self.assertEqual(self.b.library_caption_tick(10), 2)
        self.assertEqual([self.lib.item(i)['status'] for i in ids], ['ready', 'ready', 'stored_only', 'stored_only'])
        self.assertEqual(self.b.library_caption_tick(10), 0)
        self.clock[0] += 86400
        self.assertEqual(self.b.library_caption_tick(10), 2)

    def test_dollar_budget_stops_captioning(self):
        library_mod.CAPTION_DAILY_USD = 0.003
        self.answer = lambda m: ('A chart.', 0.002)
        for n in range(1, 5):
            self.pic(n)
        self.assertEqual(self.b.library_caption_tick(10), 2)
        self.assertEqual(self.lib.caption_stats()['waiting'], 2)

    def test_failure_retries_later_and_stops_after_three_tries(self):
        def boom(m):
            raise OSError('network')
        self.answer = boom
        it = self.pic()
        self.assertEqual(self.b.library_caption_tick(), 0)
        self.assertEqual(self.b.library_caption_tick(), 0)
        self.assertEqual(len(self.calls), 1, 'not retried at once')
        self.clock[0] += 7 * 3600
        self.b.library_caption_tick()
        self.clock[0] += 7 * 3600
        self.b.library_caption_tick()
        self.clock[0] += 7 * 3600
        self.b.library_caption_tick()
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.lib.item(it['id'])['status'], 'stored_only')
        self.answer = lambda m: ('Works now.', 0.001)
        self.clock[0] += 99 * 3600
        self.assertEqual(self.b.library_caption_tick(), 0, 'gave up after three tries')

    def test_off_switch_and_no_vision_key(self):
        it = self.pic()
        self.lib.set_setting('caption', False)
        self.assertEqual(self.b.library_caption_tick(), 0)
        self.lib.set_setting('caption', True)
        self.b.look.key_reader = lambda: None
        self.assertEqual(self.b.library_caption_tick(), 0)
        self.assertEqual(self.lib.item(it['id'])['status'], 'stored_only')
        self.assertEqual(self.calls, [])

    def test_describe_falls_back_to_openai_and_reports_when_none(self):
        look = self.b.look
        look.key_reader = lambda: 'a'
        look.caption_caller = lambda *a: (_ for _ in ()).throw(OSError('down'))
        look.openai_reader = lambda: 'o'
        look.openai_caption_caller = lambda key, model, b64, mime: ('From OpenAI.', 0.001)
        out = look.describe('AAAA', 'image/png')
        self.assertEqual((out['caption'], out['model']), ('From OpenAI.', look_mod.OPENAI_MODEL))
        look.openai_reader = lambda: None
        with self.assertRaises(RuntimeError):
            look.describe('AAAA', 'image/png')
        with self.assertRaises(RuntimeError):
            look.describe('AAAA', 'image/heic')

    def test_owner_run_action_and_status_line(self):
        self.pic(); self.pic(2)
        r = self.b.call('library_caption_run', {}, True)
        self.assertEqual((r['described'], r['today_images']), (2, 2))
        with self.assertRaises(Exception):
            self.b.call('library_caption_run', {}, False)
        self.assertEqual(self.b.call('library_status', {}, True)['captions']['today_images'], 2)


if __name__ == '__main__':
    unittest.main()
