"""Learning baseline M0 against a broken or changed search: the row says what happened. One question at a time, not all 120."""
import tempfile
import time
import unittest
from unittest import mock

import learning_baseline as L
import memory as M
import memory_bench as MB
import memory_index as MI
import test_learning_m0 as T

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

    def test_a_commit_that_does_not_hold_a_helper_as_it_is_on_disk_is_not_named(self):
        names = ['learning_baseline.py', 'memory.py', 'memory_index.py', 'memory_bench.py', *L.HELPERS]

        def git(changed):
            def run(command, **kwargs):
                out = {'rev-parse': 'c' * 40 + '\n', 'ls-tree': ''.join('100644 blob id-%s\t%s\n' % (n, n) for n in names),
                       'hash-object': ''.join('id-%s%s\n' % (n, '-edited' if n == changed else '') for n in names)}[command[1]]
                return mock.Mock(returncode=0, stdout=out)
            return mock.patch.object(L.subprocess, 'run', run)
        with git(None):
            self.assertEqual(L.source_sha(), 'c' * 40)          # positive control
        for name in L.HELPERS:
            with git(name):
                self.assertEqual(L.source_sha(), 'unknown', name)

    def test_a_fixture_the_index_refuses_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(MI.MemoryIndex, 'put', lambda *a, **k: {'indexed': None}):
            with self.assertRaises(RuntimeError):
                L.build_store(folder, 'a')


class AsRun(unittest.TestCase):
    """What the unmeasured files on the way make of a fixture is in fixture_digest."""

    def test_a_question_searched_for_in_other_words_changes_the_fixture_digest(self):
        real, reworded = MI.scrub, []
        with tempfile.TemporaryDirectory() as folder:
            ix = L.build_store(folder, 'a')
            self.assertEqual(L.stored_otherwise({'a': ix}), [])
            with mock.patch.object(MI, 'scrub', lambda text: real(text)[:20]):
                L.ask_batch(ix, folder + '/recall-test.json', [('a', 'exact', ROOF), ('b', 'negative', NOTHING_THERE)], reworded)
        self.assertEqual([written for written, _ in reworded], [ROOF['q'], NOTHING_THERE['q']])
        self.assertNotEqual(L.fixture_digest(reworded=reworded), L.fixture_digest())

    def test_an_item_stored_in_other_words_changes_the_fixture_digest(self):
        real = MI.scrub
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(MI, 'scrub', lambda text: real(text)[:40]):
            stored = L.stored_otherwise({'a': L.build_store(folder, 'a')})
        self.assertIn('roof', [ref for _, ref, _, _ in stored])
        self.assertNotEqual(L.fixture_digest(stored=stored), L.fixture_digest())


class ChangedLearner(unittest.TestCase):
    """Each answer of the characterization follows the production class: change the learner and the report changes."""

    def characterize(self):
        with tempfile.TemporaryDirectory() as folder:
            return L.characterize(folder)

    def after(self, then):
        """Playbooks.learn followed by then(playbooks, playbook id)."""
        real = M.Playbooks.learn

        def learn(books, *args, **kwargs):
            pid = real(books, *args, **kwargs)
            then(books, pid)
            return pid
        return mock.patch.object(M.Playbooks, 'learn', learn)

    def test_a_learner_that_counts_only_valid_runs(self):
        real = M.Playbooks.learn

        def learn(books, site, intent, rows, now=None):
            with books.m.db() as db:
                valid = db.execute('SELECT count(*) FROM trajectories WHERE site=? AND valid=1', (site,)).fetchone()[0]
            return real(books, site, intent, rows, now) if valid >= 3 else None
        with mock.patch.object(M.Playbooks, 'learn', learn):
            self.assertFalse(self.characterize()['invalidated_trajectories_count'])

    def test_a_rebuild_that_lifts_the_demotion(self):
        def lift(books, pid):
            with books.m.db() as db:
                db.execute('UPDATE playbooks SET demoted=0, hits=0, fails=0 WHERE id=?', (pid,))
        unpatched = self.characterize()
        with self.after(lift):
            out = self.characterize()
        # Only the rebuild is changed. The other two answers are what note() does, whatever that is.
        self.assertEqual((out['failures_before_demotion'], out['demotion_survives_relearning'], out['successes_lift_demotion']),
                         (unpatched['failures_before_demotion'], False, unpatched['successes_lift_demotion']))

    def test_the_rebuild_case_holds_when_note_is_changed(self):
        real = M.Playbooks.note

        def recovers(books, pid, ok):
            real(books, pid, ok)
            if ok:
                with books.m.db() as db:
                    db.execute('UPDATE playbooks SET demoted=0 WHERE id=? AND fails <= ? * (hits + fails)', (pid, M.DEMOTE_RATE))
        result = unittest.TestResult()
        with mock.patch.object(M.Playbooks, 'note', recovers), mock.patch.object(M, 'DEMOTE_MIN', 3):
            type(self)('test_a_rebuild_that_lifts_the_demotion').run(result)
        self.assertEqual((result.testsRun, result.errors, result.failures), (1, [], []))

    def test_changed_thresholds_are_measured_and_break_no_threshold_case(self):
        import test_learning_m0_break as B
        unpatched = self.characterize()
        with mock.patch.object(M, 'PLAYBOOK_RUNS', 5), mock.patch.object(M, 'TTL_DAYS', 90):
            self.assertEqual(self.characterize(), dict(unpatched, runs_before_a_playbook=5, trajectory_hints_expire=False))
        for name, value in (('PLAYBOOK_RUNS', 5), ('PLAYBOOK_RUNS', 2), ('TTL_DAYS', 90), ('TTL_DAYS', 30)):
            result = unittest.TestResult()
            with mock.patch.object(M, name, value), mock.patch.object(T, 'REPORT', {'characterization': self.characterize()}):
                for case in ('test_todays_thresholds_from_both_sides', 'test_one_retired_run_counting_toward_a_playbook_is_reported'):
                    B.Learner(case).run(result)
                for case in ('test_invalidated_trajectories', 'test_demotion_then_relearning', 'test_the_latest_trace'):
                    T.Learner(case).run(result)          # one by one, so that setUpModule does not run
            self.assertEqual((result.testsRun, result.errors, result.failures), (5, [], []), (name, value))

    def test_a_learner_that_keeps_the_first_path(self):
        real = M.Playbooks.learn

        def learn(books, site, intent, rows, now=None):
            found = books.find(site, intent)
            return found['id'] if found else real(books, site, intent, rows, now)
        with mock.patch.object(M.Playbooks, 'learn', learn):
            out = self.characterize()
        self.assertEqual((out['latest_trace_replaces_path'], out['similar_errand_replaces_path']), (False, False))

    def test_a_playbook_that_is_never_demoted(self):
        with mock.patch.object(M.Playbooks, 'note', lambda *a: None):
            out = self.characterize()
        self.assertEqual((out['failures_before_demotion'], out['demotion_survives_relearning'], out['successes_lift_demotion']),
                         (None, False, False))

    def test_a_playbook_with_an_age_limit(self):
        real = M.Playbooks.find

        def find(books, site, intent):
            found = real(books, site, intent)
            return found if found and found['updated'] > time.time() - M.TTL_DAYS * 86400 else None
        with mock.patch.object(M.Playbooks, 'find', find):
            self.assertTrue(self.characterize()['playbook_expires'])

    def test_what_needs_a_playbook_is_null_when_no_run_makes_one(self):
        unpatched = self.characterize()
        with mock.patch.object(M.Playbooks, 'learn', lambda *a, **k: None):
            out = self.characterize()
        self.assertEqual(set(out), set(unpatched))
        self.assertEqual({k for k, v in out.items() if v is None}, {'runs_before_a_playbook', *L.NEEDS_A_PLAYBOOK})
        for key in ('invalidated_trajectories_hinted', 'trajectory_hints_expire'):
            self.assertIs(out[key], unpatched[key], key)

    def test_where_one_run_makes_a_playbook_one_retired_run_is_asked_about_alone(self):
        with mock.patch.object(M, 'PLAYBOOK_RUNS', 1), tempfile.TemporaryDirectory() as folder:
            out = self.characterize()
            memory = M.Memory(folder + '/m.sqlite3')
            books, path = M.Playbooks(memory), L.journal('Renew', 'Confirm')
            memory.record('club.example', 'renew boating permit', path, 0, 'old-1')
            memory.invalidate('club.example', 'Confirm', 'gone')
            counted = books.learn('club.example', 'renew boating permit', path) is not None
        self.assertEqual((out['runs_before_a_playbook'], out['invalidated_trajectories_count']), (1, counted))

    def test_a_demoted_playbook_that_is_no_longer_found_gives_the_same_answers(self):
        real = M.Playbooks.find

        def hides(books, site, intent):
            found = real(books, site, intent)
            return None if found and found['demoted'] else found
        unpatched = self.characterize()
        with mock.patch.object(M.Playbooks, 'find', hides):
            self.assertEqual(self.characterize(), unpatched)

    def test_a_failing_playbook_that_vanishes_without_a_demotion_stops_the_run(self):
        with mock.patch.object(M.Playbooks, 'find', lambda *a: None):
            with self.assertRaisesRegex(RuntimeError, 'no longer found and is not demoted'):
                self.characterize()

    def test_a_learner_that_does_not_do_its_part_stops_the_run(self):
        for name, broken in (('record', lambda *a: False), ('invalidate', lambda *a: 0)):
            with mock.patch.object(M.Memory, name, broken), self.assertRaises(RuntimeError, msg=name):
                self.characterize()


class BrokenProduction(unittest.TestCase):
    """Replace one production function by a broken one: at least one of the controls in test_learning_m0.py fails."""

    BROKEN = (
        (MI.MemoryIndex, 'search', lambda *a, **k: {'hits': []}),
        (MI.MemoryIndex, 'search', lambda *a, **k: {'hits': [{'source': 'note', 'ref': 'kite'}]}),
        (MI.MemoryIndex, 'put', lambda *a, **k: {'indexed': 1}),
        (MB.RecallBench, 'run', lambda bench: {'rows': [{'rank': 1, 'miss': None} for _ in bench.load()['questions']]}),
        (MB.RecallBench, 'found', lambda *a: None),
        (MB.RecallBench, 'classify', lambda *a: 'other words'),
        (M.Memory, 'record', lambda *a: True),
        (M.Memory, 'invalidate', lambda *a: M.PLAYBOOK_RUNS),
        (M.Memory, 'hints', lambda *a, **k: None),
        (M.Playbooks, 'learn', lambda *a, **k: None),
        (M.Playbooks, 'learn', lambda *a, **k: 1),
        (M.Playbooks, 'find', lambda *a: None),
        (M.Playbooks, 'note', lambda *a: None),
    )

    def controls(self):
        result = unittest.TestResult()
        names = unittest.defaultTestLoader.getTestCaseNames(T.Controls)
        for name in names:          # one by one: a suite would also run the other module's setUpModule, the whole report
            T.Controls(name).run(result)
        self.assertEqual(result.testsRun, len(names))
        self.assertGreaterEqual(len(names), 6)
        return result

    def test_the_controls_pass_on_the_production_functions(self):
        result = self.controls()
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)

    def test_each_broken_function_fails_a_control(self):
        for n, (owner, name, broken) in enumerate(self.BROKEN):
            with self.subTest('%d %s.%s' % (n, owner.__name__, name)), mock.patch.object(owner, name, broken):
                self.assertFalse(self.controls().wasSuccessful())


if __name__ == '__main__':
    unittest.main()
