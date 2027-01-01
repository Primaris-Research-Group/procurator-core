"""Learning baseline M0, adversarial: wrong input, odd environments, changed learners and the shipped files taken at their word.

Every case works on invented data in temporary folders. Nothing in the checkout is written."""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest import mock

import learning_baseline as L
import memory as M
import memory_index as MI

WEB = os.path.dirname(os.path.abspath(L.__file__))
ROOT = os.path.dirname(os.path.dirname(WEB))
DOCS = os.path.join(ROOT, 'docs', 'learning')
RUNNER = os.path.join(WEB, 'learning_baseline.py')


def temp(case):
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return folder.name


def git(*args, cwd=ROOT, **kwargs):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    return subprocess.run(['git', *args], cwd=cwd, env=env, capture_output=True, timeout=60, **kwargs)


def export(case, revision, *paths):
    """The committed files of one revision, in a folder that is no checkout."""
    if git('cat-file', '-e', revision + '^{commit}').returncode:
        case.skipTest('commit %s is not in this clone' % revision)
    out = temp(case)
    archive = git('archive', revision, *paths, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(out, filter='data')
    return out


def frozen():
    with open(os.path.join(DOCS, 'M0-baseline.json'), encoding='utf-8') as f:
        return json.load(f)


def timeless(report):
    out = {k: v for k, v in report.items() if k != 'source_sha'}
    out['cases'] = [{k: v for k, v in c.items() if k != 'elapsed_ms'} for c in report['cases']]
    return out


def command(script=RUNNER, env=None, cwd=None):
    env = dict(os.environ, PROCURATOR_NO_KEYS='1', **(env or {}))
    done = subprocess.run([sys.executable, '-B', script, '--synthetic', '--json'], cwd=cwd or os.path.dirname(script), env=env,
                          capture_output=True, timeout=240)
    if done.returncode:
        raise AssertionError(done.stderr.decode('utf-8', 'replace')[-1500:])
    return json.loads(done.stdout)


class Rows(unittest.TestCase):
    """g1: one complete and true row for each question."""

    def setUp(self):
        self.folder = temp(self)
        self.ix = L.build_store(self.folder, 'a')
        self.bench = os.path.join(self.folder, 'recall-test.json')

    def test_the_same_words_asked_of_two_same_name_projects_give_each_its_own_hits(self):
        words = 'What is planned for Project Lantern?'
        entries = [(key, 'paraphrase', L.q('en', words, key, L.SAME, matter=key)) for key in ('lantern-garden', 'lantern-app')]
        for row, (key, _, _) in zip(L.ask_batch(self.ix, self.bench, entries), entries):
            self.assertEqual((row['hits'], row['rank']), ([L.pseudonym('a', key)], 1), key)

    def test_a_question_with_a_trailing_space_still_gets_its_row(self):
        question = L.q('en', 'Brightline Roofing north flashing shingles ', 'roof')
        row = L.ask_batch(self.ix, self.bench, [('case', 'exact', question)])[0]
        self.assertEqual((row['rank'], row['reason']), (1, None))

    def test_another_owners_item_leaking_into_the_asked_store_stops_the_run(self):
        real = L.build_store

        def leaking(folder, owner):
            ix = real(folder, owner)
            if owner == 'a':
                theirs = next(it for it in L.OWNER_B if it['key'] == 'b-piano')
                ix.put(theirs['source'], theirs['key'], theirs['text'], theirs['title'], L.NOW)
            return ix
        with mock.patch.object(L, 'build_store', leaking), self.assertRaises(RuntimeError):
            L.run_synthetic()

    def test_the_tags_are_true_of_the_sources_they_are_put_on(self):
        items = {it['key']: it for it in L.OWNER_A}
        theirs = L.build_store(self.folder, 'b')
        superseding = {'flight-new': 'flight-old', 'budget-new': 'budget-old', 'cena-new': 'cena-old'}
        for kind in L.KINDS:
            for q in L.QUESTIONS[kind]:
                it = items.get(q['expected'])
                if it and L.STALE in q['tags']:
                    self.assertGreater(it['age'], MI.STALE_DAYS, q['q'])
                if it and L.CORRECTION in q['tags']:
                    self.assertTrue(it['was'] or items[superseding[it['key']]]['age'] > it['age'], q['q'])
                if it and L.SAME in q['tags']:
                    titled = [x for x in L.OWNER_A if x['title'] == it['title']]
                    self.assertEqual(len({x['matter'] for x in titled}), 2, q['q'])
                if it and L.OTHER in q['tags']:
                    self.assertTrue(theirs.search(q['q'], limit=5)['hits'], 'the other owner holds none of these words: ' + q['q'])

    def test_exact_questions_use_only_the_sources_words(self):
        items = {it['key']: it for it in L.OWNER_A}

        def words(text):
            return {w for w in re.findall(r'\w+', text.lower()) if len(w) > 2}
        for q in L.QUESTIONS['exact']:
            it = items[q['expected']]
            self.assertEqual(words(q['q']) - words(it['title'] + ' ' + it['text']), set(), q['q'])


class Measured(unittest.TestCase):
    """g2: the same report anywhere, naming what was measured, with nothing written outside its temporary folder."""

    def test_the_commit_is_the_checkouts_even_when_git_dir_points_elsewhere(self):
        in_checkout = os.path.exists(os.path.join(ROOT, '.git'))          # the server's copy has none
        ran = ['learning_baseline.py', 'memory.py', 'memory_index.py', 'memory_bench.py', *L.HELPERS]
        committed = in_checkout and not git('status', '--porcelain', '--', *['integrations/web/' + n for n in ran],
                                            check=True).stdout          # an edit is in no commit
        head = git('rev-parse', 'HEAD', check=True).stdout.decode().strip() if committed else 'unknown'
        other = temp(self)
        git('init', '-q', cwd=other, check=True)
        git('-c', 'user.name=tester', '-c', 'user.email=tester@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-q',
            '--allow-empty', '--no-verify', '-m', 'unrelated', cwd=other, check=True)
        # git sets GIT_DIR for hooks, so a run started from another repository's hook has it.
        with mock.patch.dict(os.environ, GIT_DIR=os.path.join(other, '.git')):
            self.assertEqual(L.source_sha(), head)

    def test_a_hostile_locale_and_console_encoding_give_the_frozen_cases(self):
        plain = command(env={'PYTHONHASHSEED': '1'})
        odd = command(env={'PYTHONHASHSEED': '99', 'LC_ALL': 'C', 'LANG': 'C', 'PYTHONIOENCODING': 'ascii', 'TZ': 'Pacific/Kiritimati'})
        self.assertEqual(timeless(plain), timeless(odd))

    def test_every_file_and_database_written_is_inside_the_temporary_folder(self):
        own, home, cwd = temp(self), temp(self), temp(self)
        watched = """
import json, os, sys
import learning_baseline as L
written = []
def hook(event, args):
    if event == 'open' and isinstance(args[0], (str, bytes)) and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
        written.append(os.path.abspath(os.fsdecode(args[0])))
    elif event == 'sqlite3.connect':
        written.append(os.path.abspath(os.fsdecode(args[0])))
    elif event == 'os.rename':
        written.append(os.path.abspath(os.fsdecode(args[1])))
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod') and isinstance(args[0], (str, bytes)):
        if args[-1] == -1:          # rmtree removes by bare name against an open folder; that folder's own removal is seen here
            written.append(os.path.abspath(os.fsdecode(args[0])))
    elif event == 'socket.connect':
        written.append('NETWORK %r' % (args[1],))
sys.addaudithook(hook)
L.run_synthetic()
print(json.dumps(written))
"""
        env = dict(os.environ, TMPDIR=own, HOME=home, PYTHONPATH=WEB, PROCURATOR_NO_KEYS='1')
        done = subprocess.run([sys.executable, '-B', '-c', watched], cwd=cwd, env=env, capture_output=True, text=True, timeout=240)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        written = json.loads(done.stdout)
        self.assertTrue(any(p.endswith('owner-a.sqlite3') for p in written), 'the hook saw the stores')
        outside = [p for p in written if not p.startswith((own + os.sep, os.devnull))]
        self.assertEqual(outside, [])
        self.assertEqual((os.listdir(own), os.listdir(home), os.listdir(cwd)), ([], [], []))

    def test_a_run_that_fails_halfway_raises_and_leaves_no_temporary_store(self):
        own, real, asked = temp(self), MI.MemoryIndex.search, []

        def fails_on_the_70th(ix, *args, **kwargs):
            asked.append(1)
            if len(asked) == 70:
                raise OSError('disk')
            return real(ix, *args, **kwargs)
        with mock.patch.object(tempfile, 'tempdir', own), mock.patch.object(MI.MemoryIndex, 'search', fails_on_the_70th):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(RuntimeError):
                L.main(['--synthetic', '--json'])
        self.assertEqual((out.getvalue(), os.listdir(own)), ('', []), 'no half report and no store left')

    def test_unknown_or_extra_arguments_are_refused(self):
        for extra in (['--owner', 'a'], ['--out', 'x.json'], ['real']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                L.main(['--synthetic', '--json', *extra])


class Learner(unittest.TestCase):
    """g3: the answers follow the production learner when its behaviour is not today's."""

    def characterize(self):
        return L.characterize(temp(self))

    def test_one_retired_run_counting_toward_a_playbook_is_reported(self):
        real = M.Playbooks.learn

        # The whole counting rule is here (enough runs, retired or not, and one of them valid), and production is only asked to
        # store: its own threshold is lowered to the one valid run, so the case holds when it stops counting retired runs.
        def needs_one_valid_run(books, site, intent, rows, now=None):
            with books.m.db() as db:
                runs, valid = db.execute('SELECT count(*), total(valid) FROM trajectories WHERE site=?', (site,)).fetchone()
            if not valid or runs < M.PLAYBOOK_RUNS:
                return None
            with mock.patch.object(M, 'PLAYBOOK_RUNS', 1):
                return real(books, site, intent, rows, now)
        with mock.patch.object(M.Playbooks, 'learn', needs_one_valid_run):
            memory = M.Memory(os.path.join(temp(self), 'm.sqlite3'))
            books, path = M.Playbooks(memory), L.journal('Renew', 'Confirm')
            for n in range(M.PLAYBOOK_RUNS - 1):
                memory.record('club.example', 'renew boating permit', path, 0, 'old-%d' % n)
            memory.invalidate('club.example', 'Confirm', 'gone')
            memory.record('club.example', 'renew boating permit', path, 0, 'new-1')
            self.assertIsNotNone(books.learn('club.example', 'renew boating permit', path), 'the retired runs did count')
            self.assertTrue(self.characterize()['invalidated_trajectories_count'])

    def test_successes_that_lift_a_demotion_are_reported_when_relearning_lifts_it_too(self):
        learn, note = M.Playbooks.learn, M.Playbooks.note

        def fresh_on_relearn(books, *args, **kwargs):
            pid = learn(books, *args, **kwargs)
            with books.m.db() as db:
                db.execute('UPDATE playbooks SET demoted=0, hits=0, fails=0 WHERE id=?', (pid,))
            return pid

        def recovers(books, pid, ok):
            note(books, pid, ok)
            with books.m.db() as db:
                db.execute('UPDATE playbooks SET demoted=0 WHERE id=? AND fails <= ? * (hits + fails)', (pid, M.DEMOTE_RATE))
        with mock.patch.object(M.Playbooks, 'note', recovers):
            self.assertTrue(self.characterize()['successes_lift_demotion'], 'seen while relearning keeps the demotion')
            with mock.patch.object(M.Playbooks, 'learn', fresh_on_relearn):
                self.assertTrue(self.characterize()['successes_lift_demotion'], 'note() is the same: the answer must be too')

    def test_hints_that_offer_nothing_at_all_are_not_reported_as_expiring_after_61_days(self):
        with mock.patch.object(M.Memory, 'hints', lambda *a, **k: None):
            try:
                out = self.characterize()
            except RuntimeError:
                return                      # stopping the run is a good answer too
        self.assertIsNot(out['trajectory_hints_expire'], True, 'never offered, so never seen to expire')

    def test_todays_thresholds_from_both_sides(self):
        memory = M.Memory(os.path.join(temp(self), 'm.sqlite3'))
        books, path = M.Playbooks(memory), L.journal('Renew', 'Confirm')
        out = self.characterize()
        # The thresholds are the learner's own, so that changing one does not fail here.
        for n in range(M.PLAYBOOK_RUNS):
            self.assertIsNone(books.learn('club.example', 'renew boating permit', path))
            memory.record('club.example', 'renew boating permit', path, 0, 'P-%d' % n)
        pid = books.learn('club.example', 'renew boating permit', path)
        self.assertIsNotNone(pid)
        self.assertEqual(out['runs_before_a_playbook'], M.PLAYBOOK_RUNS)
        for _ in range(out['failures_before_demotion'] - 1):
            books.note(pid, False)
        self.assertFalse(books.find('club.example', 'renew boating permit')['demoted'])
        books.note(pid, False)
        self.assertTrue(books.find('club.example', 'renew boating permit')['demoted'])
        later = time.time()
        self.assertIsNotNone(memory.hints('club.example', now=later + (M.TTL_DAYS - 1) * L.DAY))
        self.assertIsNone(memory.hints('club.example', now=later + (M.TTL_DAYS + 1) * L.DAY))
        self.assertIs(out['trajectory_hints_expire'], M.TTL_DAYS <= 61)


class Shipped(unittest.TestCase):
    """g4: the frozen report, its guide and the tests, taken at their word."""

    def test_the_frozen_report_is_what_the_commit_it_names_produces(self):
        report = frozen()
        there = export(self, report['source_sha'], 'integrations/web')
        again = command(os.path.join(there, 'integrations', 'web', 'learning_baseline.py'),
                        env={'GIT_CEILING_DIRECTORIES': os.path.dirname(there)})
        self.assertEqual(again['source_sha'], 'unknown')
        self.assertEqual(timeless(again), timeless(report))

    def test_the_guides_repeat_recipe_prints_same(self):
        if frozen()['code_digest'] != L.code_digest():
            self.skipTest('the measured files changed since the report was frozen')
        with open(os.path.join(DOCS, 'M0.md'), encoding='utf-8') as f:
            block = re.search(r'```bash\n(.*?)```', f.read(), re.S).group(1)
        recipe = block.split('PROCURATOR_NO_KEYS=1 python3 -m unittest')[0].replace('/tmp/M0-again.json', temp(self) + '/again.json')
        done = subprocess.run(['bash', '-euc', recipe], cwd=WEB, capture_output=True, text=True, timeout=240)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, 'same'), done.stderr[-1500:])

    def test_the_guides_prose_figures_are_those_of_the_frozen_report(self):
        report = frozen()
        with open(os.path.join(DOCS, 'M0.md'), encoding='utf-8') as f:
            guide = ' '.join(f.read().split())
        by = lambda kind, language: [c for c in report['cases'] if c['kind'] == kind and c['language'] == language]
        found = lambda rows: sum(bool(c['rank']) for c in rows)
        self.assertIn('%d of 15 found in English, %d of 15 in Spanish' % (found(by('paraphrase', 'en')), found(by('paraphrase', 'es'))), guide)
        self.assertIn('%d of 15 asked in English, %d of 15 asked in Spanish'
                      % (found(by('cross_language', 'en')), found(by('cross_language', 'es'))), guide)
        answerable = [c for c in report['cases'] if c['kind'] != 'negative']
        self.assertIn('All %d misses' % (90 - found(answerable)), guide)
        self.assertEqual({c['reason'] for c in answerable if not c['rank']}, {'other words'})
        negatives = [c for c in report['cases'] if c['kind'] == 'negative']
        self.assertIn('%d of 30 came back with something' % sum(bool(c['hits']) for c in negatives), guide)
        self.assertEqual({c['language'] for c in negatives if not c['hits']}, {'en'})
        self.assertLess(max(c['elapsed_ms'] for c in report['cases']), 2)
        cases = {c['id']: c for c in report['cases']}
        ids = {(kind, q['expected']): '%s-%02d' % (kind, n) for kind in L.KINDS for n, q in enumerate(L.QUESTIONS[kind], 1)}
        for old, new in (('flight-old', 'flight-new'), ('budget-old', 'budget-new'), ('cena-old', 'cena-new')):
            self.assertEqual(cases[ids['exact', new]]['hits'][:2], [L.pseudonym('a', new), L.pseudonym('a', old)], new)
            for kind in ('paraphrase', 'cross_language'):
                self.assertIsNone(cases[ids[kind, new]]['rank'], (kind, new))

    def test_the_shipped_tests_pass_in_reverse_order(self):
        reverse = """
import sys, unittest
def flat(s):
    for t in s:
        yield from (flat(t) if isinstance(t, unittest.TestSuite) else [t])
tests = list(flat(unittest.defaultTestLoader.loadTestsFromNames(['test_learning_m0', 'test_learning_m0_adversarial'])))
done = unittest.TextTestRunner().run(unittest.TestSuite(tests[::-1]))
sys.exit(not (done.wasSuccessful() and done.testsRun >= 8))
"""
        done = subprocess.run([sys.executable, '-B', '-c', reverse], cwd=WEB, env=dict(os.environ, PROCURATOR_NO_KEYS='1'),
                              capture_output=True, text=True, timeout=400)
        self.assertEqual(done.returncode, 0, done.stderr[-2500:])

    def test_the_shipped_tests_pass_on_a_copy_that_is_not_a_checkout(self):
        there = temp(self)          # the files as they are now, committed or not, and no .git
        for part in ('integrations/web', 'docs/learning'):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(there, part), ignore=shutil.ignore_patterns('__pycache__'))
        done = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'test_learning_m0', 'test_learning_m0_adversarial'],
                              cwd=os.path.join(there, 'integrations', 'web'), capture_output=True, text=True, timeout=400,
                              env=dict(os.environ, PROCURATOR_NO_KEYS='1', GIT_CEILING_DIRECTORIES=os.path.dirname(there)))
        self.assertEqual(done.returncode, 0, '\n'.join(re.findall(r'(?m)^(?:ERROR|FAIL|Ran|FAILED|subprocess\.).*$', done.stderr)))

    def test_the_deploy_checks_suite_copy_holds_the_report_and_guide(self):
        names = ['M0-baseline.json', 'M0.md']
        if not os.path.exists(os.path.join(ROOT, '.git')):          # the server's copy has no bin/: there the files must be here
            self.assertLessEqual(set(names), set(os.listdir(DOCS)))
            return
        spec = importlib.util.spec_from_file_location('deploy_tests_m0', os.path.join(ROOT, 'bin', 'deploy-tests.py'))
        deploy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(deploy)
        checks = {}
        with mock.patch.object(deploy, 'check', lambda tid, name, fn, **k: checks.setdefault(tid, fn)), \
                contextlib.redirect_stdout(io.StringIO()):
            deploy.section_a()                                      # collects the checks and runs none of them
        base, own = temp(self), temp(self)
        for part in ('integrations/web', 'integrations/web-plugin', 'docs/learning'):
            os.makedirs(os.path.join(base, part))
        for name in names:
            shutil.copy(os.path.join(DOCS, name), os.path.join(base, 'docs', 'learning'))
        real, copied = deploy.sh, []

        def sh(cmd, *args, **kwargs):
            if isinstance(cmd, list):                               # the copying and the removal really happen
                return real(cmd, *args, **kwargs)
            copy = re.match(r'cd (\S+)/integrations/web ', cmd).group(1)          # the suite itself is not run
            copied.append(sorted(os.listdir(os.path.join(copy, 'docs', 'learning'))))
            return 0, 'Ran 1 test in 0.1s\n\nOK'
        with mock.patch.object(deploy, 'BASE', base), mock.patch.object(deploy, 'MODE', 'full'), \
                mock.patch.object(deploy, 'sh', sh), mock.patch.object(tempfile, 'tempdir', own), \
                mock.patch.dict(os.environ, TEST_SUITE='1'):
            checks['A13']()
        self.assertEqual((copied, os.listdir(own)), ([names], []))


if __name__ == '__main__':
    unittest.main()
