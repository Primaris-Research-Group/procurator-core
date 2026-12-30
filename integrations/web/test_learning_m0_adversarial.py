"""Learning baseline M0 against a broken or changed search: the row says what happened. One question at a time, not all 120."""
import tempfile
import unittest
from unittest import mock

import learning_baseline as L
import memory_bench as MB
import memory_index as MI

ROOF = L.QUESTIONS['exact'][0]
NOTHING_THERE = L.QUESTIONS['negative'][0]


def returns(*refs):
    """A search that answers with these (source, ref) pairs whatever it is asked."""
    return mock.patch.object(MI.MemoryIndex, 'search', lambda *a, **k: {'hits': [{'source': s, 'ref': r} for s, r in refs]})


class Rows(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ix = L.build_store(folder.name, 'a')
        self.bench = MB.RecallBench(self.ix, folder.name + '/recall-test.json', now=L.clock)

    def ask(self, kind='exact', question=ROOF):
        return L.ask(self.ix, self.bench, 'case', kind, question)

    def test_the_rank_is_the_place_the_search_gave(self):
        with returns(('note', 'gym'), ('note', 'pool'), ('task', 'roof')):
            row = self.ask()
        self.assertEqual((row['rank'], row['reason']), (3, None))

    def test_a_search_that_finds_nothing_is_reported_as_it_is(self):
        with returns():
            found, empty = self.ask(), self.ask('negative', NOTHING_THERE)
        self.assertEqual((found['hits'], found['rank'], found['reason']), ([], None, 'other words'))
        self.assertEqual((empty['hits'], empty['reason']), ([], None))

    def test_anything_returned_for_a_negative_is_unsupported(self):
        with returns(('note', 'gym')):
            row = self.ask('negative', NOTHING_THERE)
        self.assertEqual((row['rank'], row['reason']), (None, 'unsupported hit'))

    def test_at_most_five_hits_are_kept(self):
        with returns(*[(it['source'], it['key']) for it in L.OWNER_A[1:7]], ('task', 'roof')):
            row = self.ask()
        self.assertEqual((len(row['hits']), row['rank']), (5, None))

    def test_another_owners_item_stops_the_run(self):
        with returns(('note', 'b-gym')), self.assertRaises(RuntimeError):
            self.ask('negative', NOTHING_THERE)

    def test_a_lost_item_is_not_stored(self):
        self.ix.drop('task', 'roof')
        row = self.ask()
        self.assertEqual((row['rank'], row['reason']), (None, 'not stored'))

    def test_an_expired_item_is_filtered_out(self):
        with self.ix.db() as db:
            db.execute("UPDATE items SET expires=? WHERE ref='roof'", (L.NOW - 1,))
        row = self.ask()
        self.assertEqual((row['rank'], row['reason']), (None, 'filtered out'))

    def test_a_changed_recall_bench_changes_the_row(self):
        with returns(('task', 'roof')), mock.patch.object(MB.RecallBench, 'found', lambda *a: None):
            row = self.ask()
        self.assertEqual((len(row['hits']), row['rank'], row['reason']), (1, None, 'other words'))

    def test_a_search_that_fails_stops_the_run_and_is_not_counted_as_a_miss(self):
        with mock.patch.object(MI.MemoryIndex, 'search', side_effect=OSError('disk')):
            with self.assertRaises(RuntimeError):
                self.ask()
            with self.assertRaises(OSError):
                self.ask('negative', NOTHING_THERE)

    def test_a_replaced_index_class_is_the_one_that_is_built(self):
        class Silent(MI.MemoryIndex):
            def search(self, *a, **k):
                return {'hits': []}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(MI, 'MemoryIndex', Silent):
            self.assertIsInstance(L.build_store(folder, 'a'), Silent)

    def test_outside_a_checkout_the_commit_is_unknown(self):
        for broken in ({'side_effect': OSError('no git')}, {'return_value': mock.Mock(returncode=128, stdout='')}):
            with mock.patch.object(L.subprocess, 'run', **broken):
                self.assertEqual(L.source_sha(), 'unknown')

    def test_a_fixture_the_index_refuses_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(MI.MemoryIndex, 'put', lambda *a, **k: {'indexed': None}):
            with self.assertRaises(RuntimeError):
                L.build_store(folder, 'a')


if __name__ == '__main__':
    unittest.main()
