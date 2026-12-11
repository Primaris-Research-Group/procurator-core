"""0.57.3 (Dec 11 2026): research reuse beyond 0.57.2, from the Dec 10 live tests.

T-101, T-104 and T-106 read the same Georgia sections (9-10-91, 9-10-93, 14-11-1108) again, and the gateway's own web_search could
repeat a settled question that the guard had turned away. A statute page PROCURATOR read itself is now kept by its citation and served
by cite_fetch; a web_search on a settled question is recorded as such, counted, and named to the task in its next session.
"""
import os
import tempfile
import unittest

import broker
import citations as C
import research as R

PAGE = 'O.C.G.A. 9-10-91. A court of this state may exercise personal jurisdiction over any nonresident who transacts any business within this state. ' * 4


def store():
    d = tempfile.mkdtemp()
    return R.Research(os.path.join(d, 'r.sqlite3'), health=lambda t: 'BLOODWORK' in t)


class Fake:
    """The parts of the broker that memory_keep_page uses."""
    def __init__(self, rs):
        self.research, self.kept_memory = rs, []
        self.memindex = type('M', (), {'keep_page': lambda _s, *a: self.kept_memory.append(a[0])})()
        self._read_from_google = False

    def agent_health_text(self, t):
        return 'BLOODWORK' in t


class KeptStatutes(unittest.TestCase):
    def test_statute_key(self):
        self.assertEqual(broker.statute_key('https://law.justia.com/codes/georgia/title-9/chapter-10/article-4/section-9-10-91/'), 'code:9-10-91')
        self.assertEqual(broker.statute_key('https://example.gov/x', 'Georgia Code § 14-2-510 (2023)'), 'code:14-2-510')
        self.assertIsNone(broker.statute_key('https://law.justia.com/codes/georgia/title-9/chapter-10/article-4/', 'Article 4: 9-10-90, 9-10-91'))
        self.assertIsNone(broker.statute_key('https://news.example.com/story', 'Court ruling'))

    def test_a_page_read_by_address_is_kept_and_served_by_citation(self):
        rs = store()
        f = Fake(rs)
        url = 'https://law.justia.com/codes/georgia/title-9/chapter-10/article-4/section-9-10-91/'
        broker.Broker.memory_keep_page(f, url, {'final_url': url, 'title': 'Georgia Code § 9-10-91 (2023)', 'via': 'direct'}, PAGE)
        self.assertEqual(f.kept_memory, [url])
        c = C.Citations(rs, health=lambda t: 'BLOODWORK' in t, key_reader=lambda: None, getter=lambda *a, **k: self.fail('no network'))
        r = c.fetch('O.C.G.A. § 9-10-91', find='transacts business')
        self.assertTrue(r['ok'])
        self.assertTrue(r['kept_copy'])
        self.assertIn('transacts any business', r['text'])
        self.assertEqual(r['source'], 'web_read')
        self.assertEqual(r['url'], url)
        # refresh asks for a new read: the route, not the kept copy
        self.assertEqual(c.fetch('O.C.G.A. § 9-10-91', refresh=True)['reason'], 'no_free_source')
        # an unread section: the route, with the note that reading it keeps it
        r3 = c.fetch('O.C.G.A. § 14-2-510')
        self.assertEqual(r3['reason'], 'no_free_source')
        self.assertIn('kept by its citation', r3['route'])

    def test_google_found_pages_and_health_text_are_not_kept(self):
        rs = store()
        f = Fake(rs)
        f._read_from_google = True
        url = 'https://law.justia.com/codes/georgia/title-9/chapter-10/article-4/section-9-10-93/'
        broker.Broker.memory_keep_page(f, url, {'title': 'Georgia Code § 9-10-93'}, PAGE)
        self.assertIsNone(rs.cite_get('code:9-10-93'))
        f._read_from_google = False
        broker.Broker.memory_keep_page(f, url, {'title': 'Georgia Code § 9-10-93'}, PAGE + ' BLOODWORK ')
        self.assertIsNone(rs.cite_get('code:9-10-93'))
        broker.Broker.memory_keep_page(f, url, {'title': 'Georgia Code § 9-10-93', 'via': 'archive', 'as_of': '2025-03-25'}, PAGE)
        self.assertIn('Internet Archive copy of 2025-03-25', rs.cite_get('code:9-10-93')['source'])

    def test_the_pack_lists_kept_texts(self):
        rs = store()
        rs.findings('T-1', [{'question': 'O.C.G.A. 9-10-91 long-arm reach over the firm', 'answer': 'transacts any business', 'status': 'resolved',
                             'sources': ['https://law.justia.com/...section-9-10-91/']}], matter='harlow-refund')
        rs.cite_put('code:9-10-91', 'https://law.justia.com/codes/georgia/title-9/chapter-10/article-4/section-9-10-91/', 'Georgia Code § 9-10-91', 'web_read', PAGE)
        p = rs.pack('harlow-refund', 'Does Georgia long-arm reach Harlow?')
        self.assertIn('KEPT TEXTS', p['text'])
        self.assertIn('9-10-91: Georgia Code § 9-10-91', p['text'])


class WebSearchRepeats(unittest.TestCase):
    def test_a_settled_question_searched_through_web_search_is_marked_counted_and_named(self):
        rs = store()
        rs.findings('T-1', [{'question': 'HB 999 magistrate court limit', 'answer': '$25,000 for actions filed on or after Jan 1 2027',
                             'status': 'resolved', 'sources': ['legis.ga.gov']}], matter='harlow-refund')
        rs.record('web_search', 'Georgia HB 999 magistrate limit 25000', task='T-2', matter='harlow-refund', session_kind='job')
        rs.record('web_search', 'Fulton magistrate court filing fee', task='T-2', matter='harlow-refund', session_kind='job')
        outs = [r['outcome'] for r in rs.trail(task='T-2')]
        self.assertEqual(sorted(outs), ['ran', 'repeat_settled'])
        st = rs.stats('harlow-refund')
        self.assertEqual(st['settled_searched_again'], 1)
        self.assertEqual(rs.task_audit('T-2'), {'bypass': 0, 'repeat_settled': 1})
        p = rs.pack('harlow-refund', 'next question', task='T-2')
        self.assertIn('NOTE ON THIS TASK: 1 settled question searched again through web_search', p['text'])

    def test_rechecks_beyond_two_are_named(self):
        rs = store()
        rs.findings('T-1', [{'question': 'Gee v. Reingold holding', 'answer': 'calls and bills not enough', 'status': 'resolved', 'sources': ['courtlistener']}],
                    matter='harlow-refund')
        for i in range(3):
            self.assertIsNone(rs.guard('google_search', 'Gee v. Reingold long-arm', task='T-3', matter='harlow-refund', recheck=True, reason='check again please %d' % i))
        self.assertEqual(rs.task_audit('T-3')['bypass'], 3)
        self.assertIn('3 rechecks of settled questions', rs.pack('harlow-refund', '', task='T-3')['text'])


if __name__ == '__main__':
    unittest.main()
