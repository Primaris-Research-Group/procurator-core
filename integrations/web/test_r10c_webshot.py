"""0.56.1 r10c (F6, Dec 5): /webshot said "PC · developer.apple.com" over a picture of Verizon. The caption now names the site in the picture."""
import base64
import tempfile
import unittest
from pathlib import Path
from broker import Broker
from test_owner_screenshot import ShotProvider, JPEG

PIC = base64.b64encode(JPEG).decode()


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = ShotProvider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        s = self.b.call('open', {'request_id': 'shot-open-r10c', 'url': 'practice'}); self.sid = s['id']
        with self.b.db() as db:
            db.execute("UPDATE sessions SET practice=0,provider_id=?,url=?,origin=?,tab=? WHERE id=?",
                       ('00000000-0000-4000-8000-000000000001', 'https://developer.apple.com/programs/', 'https://developer.apple.com', 'TAB12345678', self.sid))

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_caption_names_the_site_in_the_picture(self):
        self.p.answers = [{'ok': True, 'image_b64': PIC, 'url': 'https://www.verizon.com/digital/nsa/secure/ui/ngd/store/manage/sfo80072VMP', 'tab': 'working'}]
        self.b.call('owner_screenshot', {'which': 'cloud'}, True)
        cap = self.p.sent[0][0]
        self.assertRegex(cap.split('\n')[0], r'^Cloud · www\.verizon\.com · ')
        self.assertNotIn('developer.apple.com', cap.split('\n')[0])
        self.assertIn('https://www.verizon.com/digital/', cap)

    def test_two_tabs_each_get_their_own_site(self):
        self.p.answers = [{'ok': True, 'image_b64': PIC, 'url': 'https://claims.example-insurer.com/portal/', 'tab': 'working',
                           'also': [{'image_b64': PIC, 'url': 'https://www.verizon.com/', 'tab': 'front'}]}]
        self.b.call('owner_screenshot', {'which': 'cloud'}, True)
        self.assertIn('· claims.example-insurer.com ·', self.p.sent[0][0])
        self.assertIn('· www.verizon.com ·', self.p.sent[1][0])

    def test_a_picture_without_an_address_keeps_the_caption(self):
        self.p.answers = [{'ok': True, 'image_b64': PIC, 'url': '', 'tab': 'working'}]
        self.b.call('owner_screenshot', {'which': 'cloud'}, True)
        self.assertIn('· developer.apple.com ·', self.p.sent[0][0])


if __name__ == '__main__':
    unittest.main()
