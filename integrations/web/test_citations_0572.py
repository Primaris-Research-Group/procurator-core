"""0.57.2: cite_fetch (citations.py): CourtListener by citation and by name, eCFR, U.S. Code, kept copies, routes, health. No network."""
import json
import os
import tempfile
import unittest
import urllib.parse

import citations as C
import research as R


class Net:
    def __init__(self):
        self.calls = []

    def __call__(self, url, headers=None, data=None, timeout=None):
        self.calls.append((url, headers or {}, data))
        if 'citation-lookup' in url:
            text = urllib.parse.parse_qs(data.decode())['text'][0]
            if '999 Ga' in text:
                return 200, json.dumps([{'citation': text, 'status': 404, 'clusters': []}])
            return 200, json.dumps([{'citation': text, 'status': 200, 'clusters': [{'id': 7, 'case_name': 'Smith v. Jones', 'court': 'gactapp',
                                     'date_filed': '2003-03-01', 'absolute_url': '/opinion/7/smith-v-jones/',
                                     'sub_opinions': ['https://www.courtlistener.com/api/rest/v4/opinions/70/']}]}])
        if '/api/rest/v4/opinions/70/' in url:
            return 200, json.dumps({'plain_text': 'SMITH v. JONES. The long-arm statute reaches the attorney. ' * 400})
        if '/api/rest/v4/search/' in url and 'Nobody' in urllib.parse.unquote_plus(url):
            return 200, json.dumps({'results': []})
        if '/api/rest/v4/search/' in url:
            return 200, json.dumps({'results': [{'caseName': 'Brown v. Green', 'cluster_id': 9, 'dateFiled': '2010-01-01', 'absolute_url': '/opinion/9/brown/',
                                                 'court': 'ga', 'opinions': [{'id': 70}]}]})
        if 'ecfr.gov' in url:
            return 200, '<html><body><h1>825.220</h1><p>Protection for employees who request leave.</p></body></html>'
        if 'uscode.house.gov' in url:
            return 200, '<div>42 U.S.C. 2000e. Definitions. The term employer means...</div>'
        raise AssertionError(url)


class Cites(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.rs = R.Research(os.path.join(d, 'r.sqlite3'), health=lambda t: 'BLOODWORK' in t)
        self.net = Net()
        self.kept = []
        self.c = C.Citations(self.rs, health=lambda t: 'BLOODWORK' in t, key_reader=lambda: 'tok123', getter=self.net,
                             keep_page=lambda u, t, x: self.kept.append(u))

    def test_case_by_citation_then_kept_copy(self):
        r = self.c.fetch('123 Ga. App. 456', task='T-5')
        self.assertTrue(r['ok'])
        self.assertIn('long-arm', r['text'])
        self.assertIn('next_offset', r)
        self.assertEqual(self.net.calls[0][1]['Authorization'], 'Token tok123')
        n = len(self.net.calls)
        r2 = self.c.fetch('123 Ga App 456', find='attorney')
        self.assertTrue(r2['kept_copy'])
        self.assertEqual(len(self.net.calls), n)            # no request the second time
        self.assertIn('attorney', r2['text'])
        self.assertEqual(self.kept[0], 'https://www.courtlistener.com/opinion/7/smith-v-jones/')
        self.assertEqual([x['tool'] for x in self.rs.trail()], ['cite_fetch', 'cite_fetch'])

    def test_case_by_name(self):
        r = self.c.fetch('Brown v. Green long-arm')
        self.assertTrue(r['ok'])
        self.assertIn('Brown v. Green', r['title'])

    def test_not_found(self):
        r = self.c.fetch('999 Ga. App. 1 Nobody')
        self.assertEqual(r['reason'], 'not_found')

    def test_no_token(self):
        self.c.key_reader = lambda: None
        r = self.c.fetch('123 Ga. App. 456')
        self.assertEqual(r['reason'], 'not_set_up')
        self.assertIn('set-web-key.sh courtlistener', r['tell_owner'])
        self.assertEqual(self.net.calls, [])

    def test_cfr_and_usc(self):
        r = self.c.fetch('29 CFR 825.220')
        self.assertEqual(r['source'], 'eCFR')
        self.assertIn('Protection for employees', r['text'])
        r = self.c.fetch('42 U.S.C. § 2000e')
        self.assertIn('employer', r['text'])

    def test_state_statute_gets_a_route(self):
        r = self.c.fetch('O.C.G.A. 44-7-14')
        self.assertEqual(r['reason'], 'no_free_source')
        self.assertIn('web_read', r['route'])
        self.assertEqual(self.net.calls, [])

    def test_health_refused(self):
        with self.assertRaises(ValueError):
            self.c.fetch('123 Ga. App. 456', find='BLOODWORK')
        with self.assertRaises(ValueError):
            C.Citations(self.rs, health=None, getter=self.net).fetch('29 CFR 825.220')


if __name__ == '__main__':
    unittest.main()
