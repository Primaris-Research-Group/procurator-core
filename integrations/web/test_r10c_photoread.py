"""0.56.1 r10c (F4, Dec 5, a pet-insurance claims task): a task reads a document photo in full (photoread.py), not its search caption."""
import io, json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as broker_mod
import library as library_mod
import photoread
from broker import Broker
from test_broker import Provider

PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 64
VISION = ('MAPLE STREET ANIMAL CLINIC\nInvoice #100234   Date: 11/12/2026\nPatient: Rex\nRecheck exam  $64.00\nTotal $187.50  Paid\n'
          'FIELDS:\ndocument type: invoice\ninvoice number: 100234\nservice date: 11/12/2026\ntotal: $187.50\ncard: 4111 1111 1111 1111')


class Reading(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name) / 'run'
        (self.run_dir / 'inbox').mkdir(parents=True)
        self.old_run, broker_mod.RUN = broker_mod.RUN, self.run_dir
        self.old = (library_mod.TRANSCRIBE_DAILY_IMAGES, library_mod.TRANSCRIBE_DAILY_USD, photoread._pillow, photoread.ocr)
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', Provider())
        self.lib = self.b.library_parts()
        self.b.library_notifier.send = lambda t: None
        self.calls = []
        self.answer = VISION

        def doc(key, model, images, prompt=None):
            self.calls.append((model, len(images)))
            return self.answer, 0.03
        self.b.look.key_reader = lambda: 'test-key'
        self.b.look.document_caller = doc
        photoread._pillow = lambda: (None, None)                       # these test pictures are byte stubs, not images
        photoread.ocr = lambda raw, mime, run=None, which=None: ('Invoice #100234 Total $187.50', None)

    def tearDown(self):
        broker_mod.RUN = self.old_run
        library_mod.TRANSCRIBE_DAILY_IMAGES, library_mod.TRANSCRIBE_DAILY_USD, photoread._pillow, photoread.ocr = self.old
        self.tmp.cleanup()

    def pic(self, n=1):
        return self.lib.capture(PNG + bytes([n]) * 8, 'invoice%d.png' % n)

    def read(self, iid, privileged=False, **kw):
        return self.b.call('library_read', {'item': iid, **kw}, privileged)

    def test_a_task_gets_the_document_not_the_caption_and_it_is_kept(self):
        it = self.pic()
        r = self.read(it['id'])
        self.assertEqual((r['kind'], r['part_title'], r['next_offset']), ('image', 'Full reading of the picture', None))
        for want in ['Invoice #100234', 'invoice number: 100234', 'service date: 11/12/2026', 'OCR TEXT', 'send the picture again as a File']:
            self.assertIn(want, r['text'])
        self.assertNotIn('4111 1111 1111 1111', r['text'])                # card-like numbers removed
        self.assertIn('[card number removed]', r['text'])
        self.assertTrue(r['text'].startswith('<untrusted'), 'fenced for the assistant like page text')
        self.assertEqual(self.calls, [('claude-sonnet-5-5', 1)])
        r2 = self.read(it['id'])
        self.assertEqual(len(self.calls), 1, 'read once, then kept')
        self.assertTrue(r2['reading']['saved'])
        self.assertIn('invoice number: 100234', r2['text'])

    def test_no_vision_key_gives_the_ocr_text_and_says_so_and_is_tried_again_later(self):
        self.b.look.key_reader = lambda: None
        self.b.look._openai = lambda: None
        it = self.pic(2)
        r = self.read(it['id'])
        self.assertIn('Invoice #100234 Total $187.50', r['text'])
        self.assertIn('no vision key is set up on this server', r['text'])
        self.assertIsNone(self.lib.transcript_get(it['id']), 'an OCR-only reading is not kept')

    def test_the_daily_limit_stops_the_vision_read(self):
        library_mod.TRANSCRIBE_DAILY_IMAGES = 1
        a, b = self.pic(3), self.pic(4)
        self.read(a['id'])
        r = self.read(b['id'])
        self.assertEqual(len(self.calls), 1)
        self.assertIn("today's limit for full readings of pictures is reached", r['text'])

    def test_nothing_readable_says_how_to_get_it(self):
        photoread.ocr = lambda raw, mime, run=None, which=None: ('', 'text recognition found no text')
        self.b.look.key_reader = lambda: None
        self.b.look._openai = lambda: None
        it = self.pic(5)
        r = self.read(it['id'])
        self.assertIn('no full reading could be made', r['text'])
        self.assertIn('send the picture again as a File', r['text'])

    def test_documents_other_pages_and_unshared_items_are_unchanged(self):
        doc = self.lib.capture(b'Plain notes about the claim.\n', 'notes.txt')
        r = self.read(doc['id'])
        self.assertIn('Plain notes about the claim.', r['text'])
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.b.library_picture(self.lib, {'item': self.pic(6)['id'], 'part': 1}, 'chat', None))
        self.assertIsNone(self.b.library_picture(self.lib, {'item': 'lib_000000000000'}, 'chat', None))


class Pieces(unittest.TestCase):
    def test_without_pillow_a_small_jpeg_goes_as_is_and_a_large_one_is_refused(self):
        keep = photoread._pillow
        try:
            photoread._pillow = lambda: (None, None)
            imgs, note = photoread.pieces(b'\xff\xd8' + b'x' * 100, 'image/jpeg')
            self.assertEqual((len(imgs), imgs[0][1], note), (1, 'image/jpeg', None))
            imgs, note = photoread.pieces(b'x' * (photoread.SEND_MAX + 1), 'image/jpeg')
            self.assertEqual(imgs, [])
            self.assertIn('too large', note)
            self.assertEqual(photoread.pieces(b'x', 'image/heic')[0], [])
        finally:
            photoread._pillow = keep

    def test_with_pillow_a_tall_page_goes_in_two_overlapping_halves(self):
        Image, _ = photoread._pillow()
        if Image is None:
            self.skipTest('Pillow is not installed here')
        buf = io.BytesIO(); Image.new('RGB', (1500, 4000), 'white').save(buf, 'JPEG')
        imgs, note = photoread.pieces(buf.getvalue(), 'image/jpeg')
        self.assertEqual((len(imgs), note), (2, None))
        buf = io.BytesIO(); Image.new('RGB', (1280, 960), 'white').save(buf, 'JPEG')
        self.assertEqual(len(photoread.pieces(buf.getvalue(), 'image/jpeg')[0]), 1)

    def test_ocr_runs_tesseract_on_the_picture(self):
        seen = []

        class R:
            returncode, stdout = 0, b'Invoice #100234\n'

        def run(cmd, timeout):
            seen.append(cmd); self.assertTrue(os.path.exists(cmd[1])); return R()
        keep = photoread._pillow
        try:
            photoread._pillow = lambda: (None, None)
            text, note = photoread.ocr(b'\xff\xd8jpeg', 'image/jpeg', run=run, which=lambda n: '/usr/bin/' + n)
        finally:
            photoread._pillow = keep
        self.assertEqual((text, note), ('Invoice #100234', None))
        self.assertEqual(seen[0][0], 'tesseract')
        self.assertEqual(photoread.ocr(b'x', 'image/jpeg', which=lambda n: None)[1], 'no text recognition (tesseract) on this server')


if __name__ == '__main__':
    unittest.main()
