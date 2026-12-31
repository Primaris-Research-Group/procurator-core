"""Learning baseline M0, fourth adversarial pass: the shipped tests in other surroundings, the learner at the ends of its
thresholds, and error paths.

Everything runs on invented data in temporary folders and copies; nothing in the checkout is written."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import learning_baseline as L
import memory as M
import memory_index as MI

WEB = os.path.dirname(os.path.abspath(L.__file__))
ROOT = os.path.dirname(os.path.dirname(WEB))
NAMES_COMMIT = 'test_learning_m0.Repeatable.test_the_report_names_the_commit_the_measured_files_and_the_fixtures'


def temp(case):
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return os.path.realpath(folder.name)


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and k != 'XDG_CONFIG_HOME'}
    env.update(PROCURATOR_NO_KEYS='1', **extra)
    return env


def run(args, cwd, env=None, timeout=600):
    return subprocess.run([sys.executable, '-B', *args], cwd=cwd, env=env or clean_env(), capture_output=True, text=True,
                          timeout=timeout)


def timeless(report):
    return dict({k: v for k, v in report.items() if k != 'source_sha'},
                cases=[{k: v for k, v in c.items() if k != 'elapsed_ms'} for c in report['cases']])


class ShippedTests(unittest.TestCase):
    """g4: "eight or more independent tests". Their result must not depend on what ran before or on whose machine it is."""

    def test_the_report_tests_pass_a_second_time_in_the_same_process(self):
        code = ('import io, json, unittest, test_learning_m0 as T\n'
                'out = []\n'
                'for n in (1, 2):\n'
                '    suite = unittest.defaultTestLoader.loadTestsFromTestCase(T.Report)\n'
                '    r = unittest.TextTestRunner(stream=io.StringIO()).run(suite)\n'
                '    out.append([r.testsRun, [t.id() for t, _ in r.failures + r.errors]])\n'
                'print(json.dumps(out))\n')
        done = run(['-c', code], WEB)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        first, second = json.loads(done.stdout)
        self.assertEqual(first[1], [], 'positive control: the first run passes')
        self.assertEqual(second, [first[0], []], 'the second run fails on what the first one left behind')

    def test_the_commit_test_passes_when_git_dir_is_set_as_in_a_hook(self):
        there = temp(self)
        for part in ('integrations/web', 'docs/learning'):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(there, part), ignore=shutil.ignore_patterns('__pycache__'))
        for args in (['init', '-q'], ['add', '-A'], ['-c', 'user.name=tester', '-c', 'user.email=tester@example.invalid',
                                                    '-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'copy']):
            subprocess.run(['git', *args], cwd=there, env=clean_env(), check=True, capture_output=True, timeout=60)
        web = os.path.join(there, 'integrations', 'web')
        plain = run(['-m', 'unittest', NAMES_COMMIT], web)
        self.assertEqual(plain.returncode, 0, 'positive control: ' + plain.stderr[-1500:])
        # git sets GIT_DIR for hooks in a linked worktree; the runner drops it, the test that checks the runner does not.
        hooked = run(['-m', 'unittest', NAMES_COMMIT], web, clean_env(GIT_DIR=os.path.join(there, '.git')))
        self.assertEqual(hooked.returncode, 0, hooked.stderr[-900:])

    def test_the_tests_that_commit_pass_for_a_developer_who_signs_commits(self):
        home = temp(self)
        with open(os.path.join(home, '.gitconfig'), 'w', encoding='utf-8') as f:
            f.write('[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n')          # signing that cannot succeed here
        names = ['test_learning_m0_break.Measured.test_the_commit_is_the_checkouts_even_when_git_dir_points_elsewhere',
                 'test_learning_m0_rigor.Measured.test_a_copy_inside_an_unrelated_repository_does_not_report_that_repositorys_commit']
        done = run(['-m', 'unittest', *names], WEB, clean_env(HOME=home))
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])


def valid_runs_only():
    """A learner that no longer counts retired runs: the correction the baseline is there to notice."""
    real = M.Playbooks.learn

    def learn(books, site, intent, rows, now=None):
        with books.m.db() as db:
            valid = db.execute('SELECT count(*) FROM trajectories WHERE site=? AND valid=1', (site,)).fetchone()[0]
        return real(books, site, intent, rows, now) if valid >= M.PLAYBOOK_RUNS else None
    return mock.patch.object(M.Playbooks, 'learn', learn)


class LearnerEnds(unittest.TestCase):
    """g3: each answer is true of the learner it was measured on, also at the ends of its thresholds."""

    def characterize(self):
        return L.characterize(temp(self))

    def test_with_a_threshold_of_one_a_learner_that_counts_valid_runs_only_is_not_reported_as_counting_retired_ones(self):
        with mock.patch.object(M, 'PLAYBOOK_RUNS', 1), valid_runs_only():
            try:
                out = self.characterize()
            except RuntimeError:          # no report beats a wrong one
                return
        # "One run short of a playbook" is no run at all here: nothing was retired, so nothing retired can have counted.
        self.assertIsNot(out['invalidated_trajectories_count'], True)

    def test_no_playbook_after_ten_runs_is_reported_as_null_as_documented(self):
        with mock.patch.object(M, 'PLAYBOOK_RUNS', 11):
            try:
                out = self.characterize()
            except RuntimeError as stopped:
                self.fail('the runner documents "null: none after 10" and stops instead: %s' % stopped)
        self.assertIsNone(out['runs_before_a_playbook'])

    def test_a_learner_that_no_longer_finds_a_demoted_playbook_does_not_crash_the_runner(self):
        real = M.Playbooks.find

        def hides(books, site, intent):
            found = real(books, site, intent)
            return None if found and found['demoted'] else found
        with mock.patch.object(M.Playbooks, 'find', hides):
            try:
                out = self.characterize()
            except RuntimeError:          # a named stop is acceptable; a TypeError from inside the runner is not
                return
            except TypeError as e:
                self.fail('the runner crashed: %s' % e)
        self.assertEqual((out['failures_before_demotion'], out['demotion_survives_relearning']), (5, True))

    def test_the_demotion_and_latest_trace_answers_come_after_a_real_rebuild(self):
        real, built = M.Playbooks.learn, []

        def watched(books, site, intent, rows, now=None):
            pid = real(books, site, intent, rows, now)
            built.append((os.path.basename(books.m.path), pid, [r['label'] for r in rows]))
            return pid
        with mock.patch.object(M.Playbooks, 'learn', watched):
            out = self.characterize()
        for store, answer in (('learner-demoted.sqlite3', 'demotion_survives_relearning'),
                              ('learner-latest.sqlite3', 'latest_trace_replaces_path')):
            rebuilds = [(pid, labels) for name, pid, labels in built if name == store]
            self.assertEqual(len(rebuilds), 2, answer)
            self.assertIsNotNone(rebuilds[1][0], answer)
            self.assertEqual(rebuilds[0][0], rebuilds[1][0], 'the same playbook was rebuilt: ' + answer)
            self.assertNotEqual(rebuilds[0][1], rebuilds[1][1], answer)
            self.assertIs(out[answer], True, answer)


class ErrorPaths(unittest.TestCase):
    """g1 and g2: a question without an answer from the search is never a row, and nothing shadows the measured code."""

    def test_a_search_that_fails_on_a_negative_question_stops_the_run_with_no_report(self):
        real, bad = MI.MemoryIndex.search, L.QUESTIONS['negative'][-1]['q']

        def fails_on_one(ix, query, *args, **kwargs):
            if query == bad:
                raise MI.MemoryError('broken on purpose')
            return real(ix, query, *args, **kwargs)
        shared = temp(self)
        with mock.patch.object(tempfile, 'tempdir', shared), mock.patch.object(MI.MemoryIndex, 'search', fails_on_one):
            with self.assertRaisesRegex(MI.MemoryError, 'broken on purpose'):
                L.run_synthetic()
        self.assertEqual(os.listdir(shared), [], 'the temporary stores of the stopped run were removed')

    def test_the_stale_negatives_are_negative_only_because_their_source_expired(self):
        stale = [q for q in L.QUESTIONS['negative'] if 'stale' in q['tags']]
        self.assertGreaterEqual(len(stale), 2)
        ix = L.build_store(temp(self), 'a')
        expired = {'stall-fee', 'mercadillo'}
        for q in stale:
            self.assertFalse(expired & {h['ref'] for h in ix.search(q['q'], limit=5)['hits']}, q['q'])
            ix.now = lambda: L.NOW - 20 * L.DAY          # before the two items expired
            self.assertTrue(expired & {h['ref'] for h in ix.search(q['q'], limit=5)['hits']}, q['q'])
            ix.now = L.clock

    def test_modules_of_the_same_names_in_the_working_folder_are_not_measured(self):
        elsewhere = temp(self)
        for name in ('memory.py', 'memory_index.py', 'memory_bench.py', 'recall.py', 'packets.py', 'guard.py'):
            with open(os.path.join(elsewhere, name), 'w', encoding='utf-8') as f:
                f.write('raise SystemExit("the decoy %s was imported")\n' % name)
        done = run([os.path.join(WEB, 'learning_baseline.py'), '--synthetic', '--json'], elsewhere)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        self.assertEqual(timeless(json.loads(done.stdout)), timeless(L.run_synthetic()))


if __name__ == '__main__':
    unittest.main()
