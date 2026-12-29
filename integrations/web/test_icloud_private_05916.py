"""0.59.16: an iCloud import stays in the owner's own chat also where 0.59.8 to 0.59.15 added new ways out. Made-up data."""
import hashlib, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_library_icloud_broker as T


class WaysOut(unittest.TestCase):
    setUp0, setUpB, tearDown, put, ask = T.IcloudInTheBroker.setUp0, T.IcloudInTheBroker.setUp, T.IcloudInTheBroker.tearDown, T.IcloudInTheBroker.put, T.IcloudInTheBroker.ask

    def setUp(self):
        self.setUpB()
        self.sent = []
        self.b.provider.telegram_document = lambda data, name, *a, **k: self.sent.append(name) or {'message_id': 1}

    def test_a_file_into_the_chat_only_when_the_owners_chat_asks(self):
        for chat in (False, None, 'true', 1):
            r = self.ask('chat_file', chat, find='trip')
            self.assertFalse(r.get('pick') or r.get('files'), chat)
            self.assertRaisesRegex(ValueError, 'not shared', self.ask, 'chat_file', chat, item=self.iid)
        self.assertRaises(ValueError, self.ask, 'chat_file', scope='packets', item=self.iid)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.ask('chat_file', find='trip')['pick'], self.iid)
        self.assertTrue(self.ask('chat_file', item=self.iid, direct=True)['sent'])
        self.assertEqual(self.sent, ['Trip.txt'])
        self.b.dashboard.primary = 'vendor/other-model'
        self.assertRaisesRegex(ValueError, 'not shared', self.ask, 'chat_file', item=self.iid)

    def test_an_ordinary_file_still_goes_from_every_session(self):
        up = self.lib.add(b'Pump notes', 'Pump.txt')['id']
        self.assertTrue(self.ask('chat_file', False, item=up)['sent'])
        self.assertEqual(self.b.call('library_reference', {'items': [up]}, True)['items'][0]['id'], up)

    def test_never_a_reference_file_of_a_build(self):
        up = self.lib.add(b'Pump notes', 'Pump.txt')['id']
        for items in ([self.iid], [up, self.iid]):
            for export in (False, True):
                self.assertRaisesRegex(ValueError, 'iCloud', self.b.call, 'library_reference', {'items': items, 'export': export}, True)

    def test_an_answer_that_shows_an_import_is_marked(self):
        up = self.lib.add(b'Boarding pass of an uploaded trip', 'Upload.txt')['id']
        self.assertIs(self.ask('library_search', query='boarding')['icloud_private'], True)
        self.assertIs(self.ask('library_read', item=self.iid)['icloud_private'], True)
        self.assertNotIn('icloud_private', self.ask('library_read', item=up))
        self.assertNotIn('icloud_private', self.ask('library_search', False, query='boarding'))
        self.assertNotIn('icloud_private', self.ask('library_search', query='uploaded'))

    def test_an_archive_is_not_imported_as_text(self):
        import io, zipfile
        from icloud_assets import import_original
        z = io.BytesIO()
        with zipfile.ZipFile(z, 'w') as f:
            f.writestr('a.txt', 'x')
        for name, status in (('notes.txt', 'invalid'), ('notes.zip', 'imported')):
            raw = z.getvalue()
            a = dict(source_id=hashlib.sha256(name.encode()).hexdigest()[:32], revision='r1', name=name, collection='icloud-private', model=T.MODEL,
                     sha256=hashlib.sha256(raw).hexdigest(), size=len(raw))
            self.assertEqual(import_original(self.lib, a, raw, lambda x: x == a)['status'], status)


if __name__ == '__main__':
    unittest.main()
