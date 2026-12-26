"""iCloud imports as the broker's library actions show them: the owner's own chat in the granted model, and nobody else. Synthetic data."""
import hashlib, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from icloud_assets import import_original
from test_library_autosave_broker import AutosaveBroker as Base, PNG

MODEL = 'vendor/model-1'


class Dash:
    primary = MODEL

    def model_info(self):
        return {'primary': self.primary}


class IcloudInTheBroker(unittest.TestCase):
    setUp0, tearDown = Base.setUp, Base.tearDown

    def setUp(self):
        self.setUp0()
        self.b.dashboard = Dash()
        self.lib = self.b.library_parts()
        self.iid = self.put(b'Boarding at gate four', 'Trip.txt')

    def put(self, raw, name):
        a = dict(source_id=hashlib.sha256(name.encode()).hexdigest()[:32], revision='r1', name=name, collection='icloud-private', model=MODEL,
                 sha256=hashlib.sha256(raw).hexdigest(), size=len(raw))
        return import_original(self.lib, a, raw, lambda x: x == a)['item']

    def ask(self, action, chat=True, **a):
        return self.b.call(action, {'scope': 'chat', **({'owner_chat': chat} if chat is not None else {}), **a}, False)

    def test_the_owners_chat_finds_and_reads_it_as_untrusted_text(self):
        self.assertEqual(self.ask('library_search', query='boarding')['hits'][0]['item'], self.iid)
        r = self.ask('library_read', item=self.iid)
        self.assertIn('gate four', r['text'])
        self.assertIn('<untrusted', r['text'])
        self.assertEqual([i['id'] for i in self.ask('library_list', source='icloud')['items']], [self.iid])
        self.assertEqual([i['id'] for i in self.ask('library_recent', source='icloud')['items']], [self.iid])

    def test_helpers_packets_and_another_model_do_not(self):
        for chat in (False, None, 'true', 1):
            self.assertEqual(self.ask('library_search', chat, query='boarding')['hits'], [], chat)
            self.assertEqual(self.ask('library_list', chat)['items'], [])
            self.assertEqual(self.ask('library_recent', chat)['items'], [])
            self.assertRaises(ValueError, self.ask, 'library_read', chat, item=self.iid)
        self.assertEqual(self.ask('library_search', scope='packets', query='boarding')['hits'], [])
        self.assertRaises(ValueError, self.ask, 'library_read', scope='packets', item=self.iid)
        self.b.dashboard.primary = 'vendor/other-model'
        self.assertEqual(self.ask('library_search', query='boarding')['hits'], [])
        self.b.dashboard = None
        self.assertRaises(ValueError, self.ask, 'library_read', item=self.iid)

    def test_a_picture_whose_model_changes_while_it_is_read_is_refused(self):
        import photoread
        pic, keep = self.put(PNG, 'Seat.png'), photoread.ocr
        self.addCleanup(setattr, photoread, 'ocr', keep)
        photoread.ocr = lambda *a, **k: ('ROW 12', None)
        self.assertIn('ROW 12', self.ask('library_read', item=pic)['text'])

        def switch(*a, **k):
            self.b.dashboard.primary = 'vendor/other-model'
            return 'ROW 12', None
        photoread.ocr = switch
        self.assertRaisesRegex(ValueError, 'not shared', self.ask, 'library_read', item=pic)

    def test_not_attached_not_described_not_mirrored(self):
        pic = self.put(PNG, 'Seat.png')
        self.assertRaisesRegex(ValueError, 'not forwarded from chat', self.ask, 'library_attach', item=pic)
        asked = []
        self.b.look.available = lambda: True
        self.b.look.describe = lambda *a: asked.append(a) or {'caption': 'x', 'cost': 0}
        self.lib.caption_pending = lambda limit=2: [pic]          # even when a job names it
        self.assertEqual((self.b.library_caption_tick(), asked), (0, []))
        self.lib.set_drive_config({'enabled': True})
        self.lib._changed('upload', self.lib.item(pic))
        self.assertEqual(self.lib.jobs_due(), [])

    def test_no_action_of_the_broker_imports(self):
        import base64
        it = self.b.call('library_add', {'data_b64': base64.b64encode(b'words').decode(), 'name': 'a.txt', 'source': 'icloud'}, True)
        self.assertEqual(it['source'], 'upload')
        r = self.b.call("library_capture", {"file": self.drop(b"other words"), "name": "b.txt", "source": "icloud"}, True)
        self.assertEqual(r['item']['source'], 'telegram')
        for name in ('library_import', 'library_add_import', 'icloud_import', 'import_original', 'import_staged'):
            for privileged in (False, True):
                with self.assertRaises(Exception):
                    self.b.call(name, {}, privileged)

    drop = Base.drop


del Base                                              # its own tests run from their own file

if __name__ == '__main__':
    unittest.main()
