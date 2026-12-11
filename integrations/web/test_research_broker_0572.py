"""0.57.2: the research store wired into the broker: google_search through the guard, the trail, web_read, sockets, seed."""
import tempfile
import time
import unittest
from pathlib import Path

from test_google_search import Stub, SUGG


class BrokerResearch(unittest.TestCase):
    def setUp(self):
        from broker import Broker
        from test_broker import Provider
        self.tmp = tempfile.TemporaryDirectory()
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', provider=Provider())
        self.stub = Stub()
        self.b.gsearch.caller, self.b.gsearch.key_reader, self.b.gsearch.health = self.stub, (lambda: 'AIzaTEST'), (lambda t: False)
        self.b.research.health = lambda t: False
        self.b.matters.ensure('lease-dispute', 'Lease dispute')
        now = int(time.time() * 1000)
        self.task = {'version': 1, 'id': 'T-7', 'n': 7, 'kind': 'job', 'title': 'Venue research', 'request': 'Research venue for the lease dispute',
                     'status': 'running', 'matter': 'lease-dispute', 'created_ms': now, 'notes': [], 'legs': []}
        self.b.call('work_put', {'task': self.task}, True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_search_goes_in_the_trail_without_the_answer(self):
        r = self.b.call('google_search', {'query': 'Ohio HB 123 magistrate limit', 'session_kind': 'job', 'task': 'T-7'})
        self.assertTrue(r['available'])
        rows = self.b.call('research_trail', {'task': 'T-7'}, True)['rows']
        self.assertEqual((rows[0]['tool'], rows[0]['card'], rows[0]['matter']), ('google_search', r['card'], 'lease-dispute'))
        import json
        self.assertNotIn('approved', json.dumps(rows))          # nothing of Google's answer

    def test_settled_question_is_not_searched(self):
        self.b.call('research_findings', {'task': 'T-7', 'findings': [{'question': 'Ohio HB 123 magistrate limit', 'answer': '$25,000 from 2027',
                                                                         'status': 'resolved', 'sources': ['https://legis.example.gov/hb123']}]}, True)
        n = len(self.stub.calls)
        r = self.b.call('google_search', {'query': 'Ohio HB 123 2026 signed magistrate', 'session_kind': 'job', 'task': 'T-7'})
        self.assertEqual(r['reason'], 'already_researched')
        self.assertEqual(len(self.stub.calls), n)               # Google was not called
        r = self.b.call('google_search', {'query': 'Ohio HB 123 2026 signed magistrate', 'session_kind': 'job', 'task': 'T-7',
                                          'recheck': True, 'reason': 'the owner asked whether it was signed'})
        self.assertTrue(r['available'])
        self.assertEqual(len(self.stub.calls), n + 1)

    def test_research_actions_owner_socket(self):
        for act in ('research_findings', 'research_pack', 'research_record', 'research_set', 'research_ledger', 'research_status',
                    'research_seed', 'research_last_task'):
            with self.assertRaises(ValueError):
                self.b.call(act, {'matter': 'lease-dispute'}, False)

    def test_last_task_and_pack(self):
        t = dict(self.task, status='done', finished_ms=int(time.time() * 1000), result='Venue lies in the county of the registered office.')
        self.b.call('work_put', {'task': t}, True)
        self.assertEqual(self.b.call('research_last_task', {'matter': 'lease-dispute'}, True)['task'], 'T-7')
        self.b.call('research_findings', {'task': 'T-7', 'findings': [{'question': 'O.C.G.A. 44-7-14 venue', 'answer': 'county of the registered office',
                                                                         'status': 'resolved', 'sources': ['statute text']}]}, True)
        p = self.b.call('research_pack', {'matter': 'lease-dispute', 'request': 'venue again'}, True)
        self.assertIn('44-7-14', p['text'])

    def test_web_read_records_page(self):
        self.b.web_read.call = lambda action, a, privileged: {'ok': True, 'url': a['url'], 'text': 'page'}
        self.b.call('web_read', {'url': 'https://example.org/statute', 'task': 'T-7', 'session_kind': 'job'})
        rows = self.b.call('research_trail', {'task': 'T-7'}, True)['rows']
        self.assertEqual((rows[0]['tool'], rows[0]['query']), ('web_read', 'https://example.org/statute'))

    def test_backfill_from_cards(self):
        self.b.call('google_search', {'query': 'Ohio HB 123 effective date', 'session_kind': 'chat'})
        with self.b.research.db() as db:
            db.execute('DELETE FROM trail'); db.execute('DELETE FROM meta')
        self.assertEqual(self.b.research_backfill()['added'], 1)


if __name__ == '__main__':
    unittest.main()
