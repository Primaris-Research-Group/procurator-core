"""0.56.1 r10 (Dec 4): Google Search failed with HTTP 402 on every one of 14 requests over four days (the Gemini prepaid
balance was empty). The replies hid the reason and nobody was told. Now: 402 is named, the reply carries the reason in one
line (tell_owner), the third identical failure in a row sends the owner one notice, /gsearch shows FAILING, and a working
search clears the streak."""
import io
import os
import tempfile
import unittest
import urllib.error

import google_search as G
from test_google_search import Stub


class R10GoogleSearch(unittest.TestCase):
    def make(self, stub, alerts):
        d = tempfile.mkdtemp()
        self.now = [1796400000.0]
        return G.GoogleSearch(os.path.join(d, 'gsearch.sqlite3'), key_reader=lambda: 'AIzaTESTKEY-1234567890', caller=stub,
                              health=lambda t: False, redact=lambda t: t, scrub=lambda t: t,
                              link_base=lambda: 'https://assistant.example.com/assistant/dashboard', clock=lambda: self.now[0],
                              alert=alerts.append)

    def test_402_is_named(self):
        def boom(*a, **k):
            raise urllib.error.HTTPError('https://x', 402, 'Payment Required', {}, io.BytesIO(b'{}'))
        orig = G.urllib.request.urlopen
        G.urllib.request.urlopen = boom
        try:
            with self.assertRaises(G.SearchError) as cm:
                G.interactions_call('k', 'm', 'q')
        finally:
            G.urllib.request.urlopen = orig
        self.assertIn('Google wants payment (402)', str(cm.exception))
        self.assertIn('prepaid balance is empty', str(cm.exception))
        self.assertEqual(cm.exception.code, 402)

    def test_reason_in_one_line_and_one_alert_after_three(self):
        alerts = []
        err = G.SearchError('Google answered: Google wants payment (402): the Gemini prepaid balance is empty; add credit in Google AI Studio, Billing', code=402)
        g = self.make(Stub(error=err), alerts)
        for i in range(5):
            r = g.call('google_search', {'query': 'news today %d' % i, 'session_kind': 'chat'})
            self.assertEqual(r['reason'], 'error')
            self.assertIn('Google Search failed: Google wants payment (402)', r['tell_owner'])
            self.now[0] += 3600
        self.assertEqual(len(alerts), 1, 'one notice for the streak, not one per failure')
        self.assertIn('failed 3 times in a row', alerts[0])
        self.assertIn('prepaid balance is empty', alerts[0])
        st = g.call('gsearch_status', {}, True)
        self.assertEqual(st['failing']['count'], 5)

    def test_a_working_search_clears_the_streak_and_a_new_streak_alerts_again(self):
        alerts = []
        stub = Stub(error=G.SearchError('Google answered: the key was refused (401)', code=401))
        g = self.make(stub, alerts)
        for _ in range(3):
            g.call('google_search', {'query': 'weather', 'session_kind': 'chat'})
        self.assertEqual(len(alerts), 1)
        stub.error = None
        r = g.call('google_search', {'query': 'weather', 'session_kind': 'chat'})
        self.assertTrue(r['available'])
        self.assertNotIn('failing', g.call('gsearch_status', {}, True))
        stub.error = G.SearchError('Google answered: the key was refused (401)', code=401)
        for _ in range(3):
            g.call('google_search', {'query': 'weather', 'session_kind': 'chat'})
        self.assertEqual(len(alerts), 2)

    def test_different_errors_do_not_add_up(self):
        alerts = []
        stub = Stub(error=G.SearchError('Google answered: the key was refused (401)', code=401))
        g = self.make(stub, alerts)
        g.call('google_search', {'query': 'a b', 'session_kind': 'chat'})
        g.call('google_search', {'query': 'a b', 'session_kind': 'chat'})
        stub.error = G.SearchError('Google could not be reached in 60 s')
        g.call('google_search', {'query': 'a b', 'session_kind': 'chat'})
        self.assertEqual(alerts, [])


if __name__ == '__main__':
    unittest.main()
