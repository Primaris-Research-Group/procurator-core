"""0.57.2: Dashboard › Handover and Searches › Trail and Ledger (dashboard_handover.py), over real HTTP. Widening access needs a passkey
session; switching off and tightening need only a signed-in one. Invented data."""
import io
import time
import unittest
import zipfile

import test_dashboard as TD
import test_dashboard_passkeys as TDP


class Base(unittest.TestCase):
    setUp = TD.Tests.setUp
    req = TD.Tests.req
    login = TD.Tests.login
    csrf_from = TDP.Passkeys.csrf_from
    public = TDP.Passkeys.public
    enroll = TDP.Passkeys.enroll

    def seed(self):
        now = int(time.time() * 1000)
        self.b.matters.ensure('lease-dispute', 'Lease dispute')
        self.b.research.health = lambda t: False
        self.b.handover.health = lambda t: False
        t = {'version': 1, 'id': 'T-5', 'n': 5, 'kind': 'job', 'title': 'Venue research', 'request': 'Research the venue of the lease dispute', 'status': 'done',
             'matter': 'lease-dispute', 'created_ms': now - 3600000, 'finished_ms': now, 'finished': '2026-12-10T10:00:00Z', 'legs': [], 'result': 'Sue in the county.',
             'notes': [{'at': now - 1000, 'leg': 1, 'heading': 'HB 123', 'text': 'Limit raised.', 'findings': [{'question': 'Ohio HB 123 magistrate limit', 'answer': '$25,000', 'status': 'resolved', 'sources': ['s']}]}]}
        self.b.call('work_put', {'task': t}, True)
        self.b.call('research_findings', {'task': 'T-5', 'findings': t['notes'][0]['findings']}, True)
        self.b.research.record('google_search', 'Ohio HB 123 magistrate limit', 'T-5', card='g#3')


class TelegramLink(Base):
    def test_pages_and_the_passkey_rule(self):
        self.seed()
        self.login()
        st, page = self.req('/handover')
        self.assertEqual(st, 200)
        self.assertIn('Handover (Claude, ChatGPT, Codex)', page)
        self.assertIn('Switch on (passkey)', page)
        st, out = self.req('/api/handover/set', {'on': True})
        self.assertNotEqual(st, 200)                                  # widening needs a passkey session
        self.assertFalse(self.b.handover.on())
        self.b.handover.configure({'on': True})
        st, out = self.req('/api/handover/set', {'on': False})          # switching off does not
        self.assertEqual(st, 200, out)
        self.assertFalse(self.b.handover.on())
        st, page = self.req('/handover/T-5')
        self.assertEqual(st, 200)
        self.assertIn('Ohio HB 123 magistrate limit', page)
        self.assertIn('Download (zip)', page)
        import urllib.request, dashboard
        r = urllib.request.urlopen(urllib.request.Request(self.base + dashboard.ROOT + '/handover/T-5/download',
                                                          headers={'Cookie': dashboard.COOKIE + '=' + self.cookie}), timeout=10)
        self.assertEqual(r.headers.get('Content-Type'), 'application/zip')
        self.assertIn('HANDOFF.md', zipfile.ZipFile(io.BytesIO(r.read())).namelist())
        st, page = self.req('/searches/trail')
        self.assertEqual(st, 200)
        self.assertIn('Ohio HB 123 magistrate limit', page)
        st, page = self.req('/searches/ledger?matter=lease-dispute')
        self.assertIn('Ohio HB 123 magistrate limit', page)
        lid = self.b.research.ledger('lease-dispute')[0]['id']
        st, out = self.req('/api/research/set', {'verb': 'reopen', 'id': lid})
        self.assertEqual(st, 200, out)
        st, out = self.req('/api/research/set', {'verb': 'forget', 'id': lid})
        self.assertNotEqual(st, 200)                                  # forgetting needs a passkey
        st, page = self.req('/settings')
        self.assertIn('Handover (Claude, ChatGPT, Codex)', page)

    def test_zip(self):
        self.seed()
        data = self.b.handover.export('T-5')
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        self.assertIn('HANDOFF.md', names)


class PasskeySession(Base):
    def test_switch_on_with_passkey_and_hand_off(self):
        self.seed()
        self.enroll()
        st, out = self.req('/api/handover/set', {'on': True})
        self.assertEqual(st, 200, out)
        self.assertTrue(self.b.handover.on())
        st, out = self.req('/api/handover/handoff', {'id': 'T-5'})
        self.assertEqual(st, 200, out)
        self.assertIn('handover_open', out['message'])
        self.assertTrue(self.b.handover.handed_off('T-5'))
        st, out = self.req('/api/handover/end', {'id': 'T-5'})
        self.assertEqual(st, 200, out)


if __name__ == '__main__':
    unittest.main()
