"""Learning baseline M0, third adversarial pass: taking it out again, which commit a report names, and the three learner answers
on inputs of another shape.

Everything runs on invented data in temporary folders and copies; nothing in the checkout is written."""
import fnmatch
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import learning_baseline as L
import memory as M

WEB = os.path.dirname(os.path.abspath(L.__file__))
ROOT = os.path.dirname(os.path.dirname(WEB))


def temp(case):
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return os.path.realpath(folder.name)


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(PROCURATOR_NO_KEYS='1', **extra)
    return env


def copy_tree(case):
    """integrations/web and docs/learning as they are now, with no .git."""
    there = temp(case)
    for part in ('integrations/web', 'docs/learning'):
        shutil.copytree(os.path.join(ROOT, part), os.path.join(there, part), ignore=shutil.ignore_patterns('__pycache__'))
    return there


def rollback_paths():
    """The paths under integrations/ and docs/ that M0.md's Rollback section tells the reader to delete (globs allowed)."""
    with open(os.path.join(ROOT, 'docs', 'learning', 'M0.md'), encoding='utf-8') as f:
        section = re.search(r'(?ms)^## Rollback\s*$(.*?)(?=^## |\Z)', f.read()).group(1)
    return [t for t in re.findall(r'`([^`\n]+)`', section) if t.startswith(('integrations/', 'docs/'))]


class Rollback(unittest.TestCase):
    """g4: M0.md ships "the rollback". Following it has to take the baseline out and leave nothing that needs it."""

    def test_the_rollback_names_every_file_the_baseline_added(self):
        added = ['integrations/web/learning_baseline.py'] + sorted(
            'integrations/web/' + os.path.basename(p) for p in glob.glob(os.path.join(WEB, 'test_learning_m0*.py')))
        listed = rollback_paths()
        self.assertEqual([f for f in added if not any(fnmatch.fnmatchcase(f, p) for p in listed)], [])

    def test_following_the_rollback_leaves_no_test_that_needs_the_removed_runner(self):
        there = copy_tree(self)
        for pattern in rollback_paths():
            for path in glob.glob(os.path.join(there, pattern.rstrip('/'))):
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
        self.assertFalse(os.path.exists(os.path.join(there, 'integrations', 'web', 'learning_baseline.py')), 'positive control')
        done = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-p', 'test_learning*.py'],
                              cwd=os.path.join(there, 'integrations', 'web'), env=clean_env(), capture_output=True, text=True,
                              timeout=600)
        broken = sorted(set(re.findall(r'(?m)^(?:ERROR|FAIL): (\S+)', done.stderr)))
        self.assertEqual(broken, [], 'still in the suite after the rollback')
        self.assertIn(done.returncode, (0, 5), done.stderr[-1500:])          # 5: unittest found no tests


class Commit(unittest.TestCase):
    """g2: "It names the commit". M0.md: "Where no commit holds the runner and the measured files [...] the commit is reported as
    unknown." A file edited after the last commit is held by no commit."""

    def repository(self):
        there = copy_tree(self)
        for args in (['init', '-q'], ['add', '-A'], ['-c', 'user.name=tester', '-c', 'user.email=tester@example.invalid',
                                                    '-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'copy']):
            subprocess.run(['git', *args], cwd=there, env=clean_env(), check=True, capture_output=True, timeout=60)
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=there, env=clean_env(), check=True, capture_output=True,
                              text=True, timeout=60).stdout.strip()
        return there, os.path.join(there, 'integrations', 'web'), head

    def named(self, web):
        done = subprocess.run([sys.executable, '-B', '-c', 'import learning_baseline as L; print(L.source_sha())'], cwd=web,
                              env=clean_env(), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return done.stdout.strip()

    def report(self, web):
        done = subprocess.run([sys.executable, '-B', 'learning_baseline.py', '--synthetic', '--json'], cwd=web, env=clean_env(),
                              capture_output=True, text=True, timeout=240)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        out = json.loads(done.stdout)
        for case in out['cases']:
            case.pop('elapsed_ms')
        return out

    def test_a_clean_commit_is_named_also_beside_edits_to_files_that_are_not_measured(self):
        there, web, head = self.repository()
        self.assertEqual(self.named(web), head)
        with open(os.path.join(there, 'docs', 'learning', 'M0.md'), 'a', encoding='utf-8') as f:
            f.write('\nA note.\n')
        with open(os.path.join(web, 'unrelated-notes.txt'), 'w', encoding='utf-8') as f:
            f.write('not measured\n')
        self.assertEqual(self.named(web), head)

    def test_a_report_of_uncommitted_code_does_not_pass_for_a_report_of_the_commit(self):
        for name in ('memory_index.py', 'memory.py', 'learning_baseline.py'):
            with self.subTest(edited=name):
                _, web, head = self.repository()
                clean = self.report(web)
                self.assertEqual(clean['source_sha'], head, 'positive control')
                path = os.path.join(web, name)
                with open(path, encoding='utf-8') as f:
                    text = f.read()
                # an edit anywhere in the file; before the __main__ guard so that the runner itself still runs
                mark = "\nif __name__ == '__main__':"
                text = text.replace(mark, '\n# edited, not committed\n' + mark) if mark in text else text + '\n# edited, not committed\n'
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                edited = self.report(web)
                self.assertNotEqual(edited['source_sha'], head,
                                    '%s as measured is not in the commit the report names' % name)


class AnotherShape(unittest.TestCase):
    """g3: the three answers asked for, put to the production Memory and Playbooks with another site, other wording, a retired
    control at another place and a new path LONGER than the earlier one (the runner's is shorter). Each is compared with what the
    runner says, never with today's value."""

    SITE, ERRAND = 'tickets.example', 'renew annual parking permit'
    NEAR = 'renew yearly parking permit'          # three of four words longer than three letters: a similar errand

    def setUp(self):
        self.says = L.characterize(temp(self))
        self.memory = M.Memory(os.path.join(temp(self), 'learner.sqlite3'))
        self.books = M.Playbooks(self.memory)
        self.old = L.journal('Permits', 'Pay')
        self.new = L.journal('Account', 'Vehicles', 'Permits', 'Extend', 'Receipt')
        for n, intent in enumerate((self.ERRAND, self.NEAR, self.ERRAND)):
            self.assertTrue(self.memory.record(self.SITE, intent, self.old, 0, 'S-%d' % n))

    def learn(self, rows):
        return self.books.learn(self.SITE, self.ERRAND, rows)

    def found(self):
        return self.books.find(self.SITE, self.ERRAND)

    def labels(self):
        return [s['label'] for s in self.found()['steps']]

    def test_retired_runs_of_similar_errands_retired_at_their_last_control(self):
        self.assertEqual(self.memory.invalidate(self.SITE, 'Pay', 'gone'), 3)
        self.assertTrue(self.memory.record(self.SITE, self.NEAR, self.old, 0, 'S-valid'))
        self.assertIs(self.learn(self.old) is not None, self.says['invalidated_trajectories_count'])

    def test_a_demoted_playbook_rebuilt_with_a_longer_path(self):
        pid = self.learn(self.old)
        self.assertIsNotNone(pid)
        for _ in range(20):
            self.books.note(pid, False)
        self.assertTrue(self.found()['demoted'], 'positive control')
        self.assertTrue(self.memory.record(self.SITE, self.ERRAND, self.new, 0, 'S-new'))
        self.learn(self.new)
        self.assertIs(bool(self.found()['demoted']), self.says['demotion_survives_relearning'])

    def test_a_longer_latest_trace(self):
        self.assertIsNotNone(self.learn(self.old))
        self.assertEqual(self.labels(), ['Permits', 'Pay'], 'positive control')
        self.assertTrue(self.memory.record(self.SITE, self.ERRAND, self.new, 0, 'S-new'))
        self.learn(self.new)
        self.assertIs(self.labels() == ['Account', 'Vehicles', 'Permits', 'Extend', 'Receipt'], self.says['latest_trace_replaces_path'])


if __name__ == '__main__':
    unittest.main()
