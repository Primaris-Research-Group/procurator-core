"""0.57.3: search_web, PROCURATOR's own web search through the research guard (it replaces the gateway's web_search, which ran inside
the gateway where no guard could stop it). DuckDuckGo's HTML page is parsed here; no network."""
import os
import tempfile
import unittest

import broker
import research as R

PAGE = '''<div class="result results_links results_links_deep web-result "><div class="links_main links_deep result__body">
<h2 class="result__title"><a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.legis.ga.gov%2Flegislation%2F69999&amp;rut=x">HB 999 &amp; Magistrate Courts</a></h2>
<a class="result__snippet" href="x">Raises the civil limit to <b>$25,000</b>.</a></div></div>
<div class="result result--ad results_links"><a class="result__a" href="https://duckduckgo.com/y.js?ad=1">Ad</a></div>
<div class="result results_links"><a rel="nofollow" class="result__a" href="https://law.justia.com/codes/georgia/title-15/">Title 15</a>
<a class="result__snippet">Courts.</a></div>'''


class Fake:
    def __init__(self, rs, page=PAGE):
        self.research, self.calls = rs, []
        self.ddg_get = lambda url, data, timeout=15: (self.calls.append(data), page)[1]

    def agent_health_text(self, t):
        return 'BLOODWORK' in t


def store():
    info = lambda t: {'matter': 'harlow-refund', 'request': 'follow-up on the Harlow venue'} if t in ('T-5', 'T-6') else None
    return R.Research(os.path.join(tempfile.mkdtemp(), 'r.sqlite3'), health=lambda t: 'BLOODWORK' in t, task_info=info)


class SearchWeb(unittest.TestCase):
    def test_parse(self):
        out = broker.ddg_search('HB 999', lambda u, d, timeout=15: PAGE)
        self.assertEqual([r['url'] for r in out], ['https://www.legis.ga.gov/legislation/69999', 'https://law.justia.com/codes/georgia/title-15/'])
        self.assertEqual(out[0]['title'], 'HB 999 & Magistrate Courts')
        self.assertEqual(out[0]['snippet'], 'Raises the civil limit to $25,000.')

    def test_runs_records_and_is_stopped_on_a_settled_question(self):
        rs = store()
        f = Fake(rs)
        r = broker.Broker.search_web(f, {'query': 'Fulton magistrate court filing fee', 'task': 'T-5', 'session_kind': 'job'}, False)
        self.assertTrue(r['available'])
        self.assertEqual(len(r['results']), 2)
        self.assertEqual([x['tool'] for x in rs.trail(task='T-5')], ['web_search'])
        rs.findings('T-5', [{'question': 'HB 999 magistrate court limit', 'answer': '$25,000 from Jan 1 2027', 'status': 'resolved',
                             'sources': ['legis.ga.gov']}], matter='harlow-refund')
        n = len(f.calls)
        b = broker.Broker.search_web(f, {'query': 'Georgia HB 999 magistrate limit', 'task': 'T-6', 'session_kind': 'job'}, False)
        self.assertEqual(b['reason'], 'already_researched')
        self.assertEqual(len(f.calls), n, 'nothing was sent')
        again = broker.Broker.search_web(f, {'query': 'Georgia HB 999 magistrate limit', 'task': 'T-6', 'recheck': True, 'reason': 'the owner asked to check it again'}, False)
        self.assertTrue(again['available'])

    def test_health_and_failure(self):
        f = Fake(store())
        with self.assertRaises(ValueError):
            broker.Broker.search_web(f, {'query': 'my BLOODWORK results'}, False)
        f.ddg_get = lambda *a, **k: (_ for _ in ()).throw(OSError('down'))
        r = broker.Broker.search_web(f, {'query': 'anything at all'}, False)
        self.assertFalse(r['available'])
        self.assertIn('google_search', r['message'])


if __name__ == '__main__':
    unittest.main()
