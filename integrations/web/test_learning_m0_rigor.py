"""Learning baseline M0, second adversarial pass: later changes to what is measured, odd places to run from, boundaries.

Every case works on invented data in temporary folders. Production files are only changed in a temporary copy, by appending to them;
nothing in the checkout is written."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import learning_baseline as L
import memory as M

WEB = os.path.dirname(os.path.abspath(L.__file__))
ROOT = os.path.dirname(os.path.dirname(WEB))
SHIPPED = ('test_learning_m0', 'test_learning_m0_adversarial', 'test_learning_m0_break')

# Later changes a maintainer could make, each appended to the production module in a copy.
COUNTS_ONLY_VALID_RUNS = """
_learn = Playbooks.learn
def _valid_only(self, site, intent, rows, now=None):
    with self.m.db() as db:
        n = db.execute('SELECT count(*) FROM trajectories WHERE site=? AND valid=1', (site,)).fetchone()[0]
    return _learn(self, site, intent, rows, now) if n >= PLAYBOOK_RUNS else None
Playbooks.learn = _valid_only
"""
SHORTER_SCRUB = """
_scrub = scrub
def scrub(text):
    return _scrub(text)[:40]
"""


def temp(case):
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return os.path.realpath(folder.name)


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(PROCURATOR_NO_KEYS='1', **extra)
    return env


def copy_tree(case, parent=None, changes=()):
    """integrations/web and docs/learning as they are now, with no .git. changes: (file, text appended to it)."""
    there = parent or temp(case)
    for part in ('integrations/web', 'docs/learning'):
        shutil.copytree(os.path.join(ROOT, part), os.path.join(there, part), ignore=shutil.ignore_patterns('__pycache__'))
    for name, text in changes:
        with open(os.path.join(there, 'integrations', 'web', name), 'a', encoding='utf-8') as f:
            f.write(text)
    return there


def report_of(there, **env):
    web = os.path.join(there, 'integrations', 'web')
    done = subprocess.run([sys.executable, '-B', os.path.join(web, 'learning_baseline.py'), '--synthetic', '--json'], cwd=web,
                          env=clean_env(**env), capture_output=True, text=True, timeout=240)
    if done.returncode:
        raise AssertionError(done.stderr[-1500:])
    return json.loads(done.stdout)


def timeless(report):
    return dict({k: v for k, v in report.items() if k != 'source_sha'},
                cases=[{k: v for k, v in c.items() if k != 'elapsed_ms'} for c in report['cases']])


class LaterChanges(unittest.TestCase):
    """g4: M0.md says "a better search or learner does not break the suite". Each case changes a copy and runs the shipped tests."""

    def shipped_tests_pass_after(self, name, text):
        there = copy_tree(self, changes=[(name, text)])
        done = subprocess.run([sys.executable, '-B', '-m', 'unittest', *SHIPPED], cwd=os.path.join(there, 'integrations', 'web'),
                              env=clean_env(GIT_CEILING_DIRECTORIES=os.path.dirname(there)), capture_output=True, text=True,
                              timeout=600)
        broken = sorted(set(re.findall(r'(?m)^(?:ERROR|FAIL): (\S+ \(\S+\))$', done.stderr)))
        self.assertEqual((done.returncode, broken), (0, []))

    def test_a_learner_that_stops_counting_retired_runs_does_not_break_the_suite(self):
        self.shipped_tests_pass_after('memory.py', COUNTS_ONLY_VALID_RUNS)

    def test_a_playbook_threshold_of_five_runs_does_not_break_the_suite(self):
        self.shipped_tests_pass_after('memory.py', '\nPLAYBOOK_RUNS = 5\n')

    def test_a_demotion_after_three_tries_does_not_break_the_suite(self):
        self.shipped_tests_pass_after('memory.py', '\nDEMOTE_MIN = 3\n')

    def test_trajectories_kept_for_90_days_do_not_break_the_suite(self):
        self.shipped_tests_pass_after('memory.py', '\nTTL_DAYS = 90\n')


class Measured(unittest.TestCase):
    """g2: what the report says it measured, and that nothing but the measured code decides its figures."""

    def test_a_copy_inside_an_unrelated_repository_does_not_report_that_repositorys_commit(self):
        outer = temp(self)
        env = clean_env()
        for args in (['init', '-q'], ['-c', 'user.name=tester', '-c', 'user.email=tester@example.invalid', 'commit', '-q',
                                      '--allow-empty', '--no-verify', '-m', 'unrelated']):
            subprocess.run(['git', *args], cwd=outer, env=env, check=True, capture_output=True, timeout=60)
        there = copy_tree(self, parent=os.path.join(outer, 'installed'))
        done = subprocess.run([sys.executable, '-B', '-c', 'import learning_baseline as L; print(L.source_sha())'],
                              cwd=os.path.join(there, 'integrations', 'web'), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        self.assertEqual(done.stdout.strip(), 'unknown', 'the measured files are in no commit of that repository')

    def test_a_change_to_the_scrub_on_the_search_path_changes_a_digest(self):
        before = report_of(copy_tree(self))
        after = report_of(copy_tree(self, changes=[('recall.py', SHORTER_SCRUB)]))
        self.assertNotEqual(timeless(before)['cases'], timeless(after)['cases'], 'MemoryIndex.put and search call recall.scrub')
        self.assertNotEqual((before['code_digest'], before['fixture_digest']), (after['code_digest'], after['fixture_digest']),
                            'the figures changed and both digests say the same thing was measured')

    def test_a_clock_years_away_gives_the_same_report(self):
        usual, real = L.run_synthetic(), time.time
        for days in (-400, 3650):
            with mock.patch('time.time', lambda days=days: real() + days * L.DAY):
                self.assertEqual(timeless(L.run_synthetic()), timeless(usual), days)

    def test_two_runs_at_once_sharing_a_temporary_folder_agree_and_leave_it_empty(self):
        shared, there = temp(self), copy_tree(self)
        web = os.path.join(there, 'integrations', 'web')
        runs = [subprocess.Popen([sys.executable, '-B', 'learning_baseline.py', '--synthetic', '--json'], cwd=web,
                                 env=clean_env(TMPDIR=shared, PYTHONHASHSEED=seed), stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True) for seed in ('11', '12')]
        done = [(p.communicate(timeout=240), p.returncode) for p in runs]
        self.assertEqual([code for _, code in done], [0, 0], [err[-500:] for (_, err), _ in done])
        one, two = [json.loads(out) for (out, _), _ in done]
        self.assertEqual(timeless(one), timeless(two))
        self.assertEqual(os.listdir(shared), [])


class Boundaries(unittest.TestCase):
    """g1: a row for each question, also at the edge of what RecallBench keeps of a question (300 characters)."""

    def test_a_question_longer_than_300_characters_still_gets_its_row(self):
        folder = temp(self)
        ix = L.build_store(folder, 'a')
        words = 'Brightline Roofing north flashing shingles '
        for length in (300, 301):
            question = L.q('en', (words + 'x' * length)[:length], 'roof')
            rows = L.ask_batch(ix, os.path.join(folder, 'recall-test.json'), [('case', 'exact', question)])
            self.assertEqual([r['rank'] for r in rows], [1], length)


class Learner(unittest.TestCase):
    """g3: each answer is true of the learner it was measured on, also at thresholds other than today's."""

    def characterize(self):
        return L.characterize(temp(self))

    def test_a_playbook_threshold_of_five_is_measured_and_not_an_error(self):
        with mock.patch.object(M, 'PLAYBOOK_RUNS', 5):
            self.assertEqual(self.characterize()['runs_before_a_playbook'], 5)

    def test_with_a_threshold_of_one_no_retired_run_is_said_to_count_when_none_was_retired(self):
        real = M.Playbooks.learn

        def valid_only(books, site, intent, rows, now=None):
            with books.m.db() as db:
                valid = db.execute('SELECT count(*) FROM trajectories WHERE site=? AND valid=1', (site,)).fetchone()[0]
            return real(books, site, intent, rows, now) if valid >= M.PLAYBOOK_RUNS else None
        with mock.patch.object(M, 'PLAYBOOK_RUNS', 1), mock.patch.object(M.Playbooks, 'learn', valid_only):
            self.assertIsNot(self.characterize()['invalidated_trajectories_count'], True,
                             'this learner counts valid runs only')

    def test_a_demotion_never_reached_is_not_reported_as_lifted_by_relearning(self):
        with mock.patch.object(M, 'DEMOTE_MIN', 25):          # characterize() stops failing steps after 20
            out = self.characterize()
        self.assertIsNone(out['failures_before_demotion'])
        self.assertIsNot(out['demotion_survives_relearning'], False, 'nothing was demoted, so nothing was seen to be lifted')

    def test_an_invalidate_that_also_demotes_the_playbook_is_reported(self):
        real = M.Memory.invalidate

        def demotes(memory, site, label, reason):
            n = real(memory, site, label, reason)
            with memory.db() as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='playbooks'").fetchone():
                    db.execute('UPDATE playbooks SET demoted=1 WHERE site=?', (site,))
            return n
        with mock.patch.object(M.Memory, 'invalidate', demotes):
            out = self.characterize()
        self.assertIs(out['playbook_outlives_invalidation'], False)
        self.assertIs(out['invalidated_trajectories_hinted'], False)


if __name__ == '__main__':
    unittest.main()
