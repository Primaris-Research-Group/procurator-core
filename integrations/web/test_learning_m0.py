"""Learning baseline M0: the 120 questions and their rows. The report is made once and shared by the tests.

No test asks for a score beyond a positive control, so a better search does not break the suite."""
import collections
import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import learning_baseline as L
import memory as M
import memory_bench as MB
import memory_index as MI

FIELDS = {'id', 'kind', 'language', 'source_language', 'tags', 'expected', 'hits', 'rank', 'reason', 'elapsed_ms'}
REPORT, CALLS = None, []


def setUpModule():
    global REPORT
    real = MI.MemoryIndex.search

    def recorded(ix, query, *args, **kwargs):
        out = real(ix, query, *args, **kwargs)
        CALLS.append({'store': ix.path, 'now': ix.now(), 'query': query, 'args': args, 'kwargs': kwargs, 'hits': out['hits']})
        return out

    CALLS.clear()          # this run's only: the module may be set up again in the same process
    with mock.patch.object(MI.MemoryIndex, 'search', recorded):
        REPORT = L.run_synthetic()


def rows(kind=None, tag=None):
    return [x for x in REPORT['cases'] if (kind is None or x['kind'] == kind) and (tag is None or tag in x['tags'])]


def questions():
    return [q for kind in L.KINDS for q in L.QUESTIONS[kind]]


class Report(unittest.TestCase):
    def test_120_complete_rows_30_of_each_kind(self):
        self.assertEqual(REPORT['schema'], 'learning-baseline/1')
        self.assertEqual(len(rows()), 120)
        self.assertEqual(len({x['id'] for x in rows()}), 120)
        self.assertEqual(collections.Counter(x['kind'] for x in rows()), {k: 30 for k in L.KINDS})
        for x in rows():
            self.assertEqual(set(x), FIELDS, x['id'])
            self.assertGreaterEqual(x['elapsed_ms'], 0)
        for tag in ('correction', 'stale', 'same_name_project', 'other_owner'):
            self.assertGreaterEqual(len(rows(tag=tag)), 4, tag)
        self.assertEqual(len({q['q'] for q in questions()}), 120, 'no question is asked twice')

    def test_each_question_is_one_search_of_one_owner_at_the_fixed_clock(self):
        self.assertTrue(all(0 < n <= 30 for n in REPORT['batches']), REPORT['batches'])
        self.assertEqual(sum(REPORT['batches']), 120)
        self.assertEqual([c['query'] for c in CALLS], [q['q'] for q in questions()])
        self.assertEqual([c['kwargs'] for c in CALLS], [{'matter': q['matter'], 'limit': 5} for q in questions()])
        self.assertEqual({c['args'] for c in CALLS}, {()})
        self.assertEqual({c['now'] for c in CALLS}, {L.NOW})
        self.assertEqual(len({c['store'] for c in CALLS}), 1)
        self.assertTrue(CALLS[0]['store'].endswith('owner-a.sqlite3'))

    def test_languages(self):
        cross = collections.Counter((x['language'], x['source_language']) for x in rows('cross_language'))
        self.assertEqual(cross, {('en', 'es'): 15, ('es', 'en'): 15})
        for x in rows('exact') + rows('paraphrase'):
            self.assertEqual(x['language'], x['source_language'], x['id'])
        for x in rows('negative'):
            self.assertIn(x['language'], ('en', 'es'))
            self.assertIsNone(x['source_language'])

    def test_hits_are_the_search_results_in_order_as_pseudonyms(self):
        for x, call in zip(rows(), CALLS):
            self.assertEqual(x['hits'], [L.pseudonym('a', h['ref']) for h in call['hits']], x['id'])
            self.assertLessEqual(len(x['hits']), 5)
            self.assertEqual(len(set(x['hits'])), len(x['hits']), x['id'])
            for name in x['hits']:
                self.assertRegex(name, re.compile(r'^a-[0-9a-f]{10}$'))

    def test_the_report_holds_no_text(self):
        printed = json.dumps(REPORT, ensure_ascii=False)
        for it in L.OWNER_A + L.OWNER_B:
            self.assertNotIn(it['text'], printed)
            self.assertNotIn(it['title'] + '"', printed)
        for q in questions():
            self.assertNotIn(q['q'], printed)

    def test_rank_and_reason_of_every_row(self):
        for x, q in zip(rows(), questions()):
            if x['kind'] == 'negative':
                self.assertIsNone(x['expected'])
                self.assertIsNone(x['rank'])
                self.assertEqual(x['reason'], 'unsupported hit' if x['hits'] else None, x['id'])
                continue
            self.assertEqual(x['expected'], L.pseudonym('a', q['expected']), x['id'])
            rank = x['hits'].index(x['expected']) + 1 if x['expected'] in x['hits'] else None
            self.assertEqual(x['rank'], rank, x['id'])
            if rank:
                self.assertIsNone(x['reason'], x['id'])
            else:
                self.assertIn(x['reason'], ('not stored', 'filtered out', 'other words'), x['id'])

    def test_positive_control_the_search_is_really_asked(self):
        self.assertTrue(any(x['rank'] == 1 for x in rows('exact')), 'an exact question finds its source')


class Fixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.stores = {owner: L.build_store(folder.name, owner) for owner in L.OWNERS}

    def stored(self, owner):
        with self.stores[owner].db() as db:
            return {r['ref']: r['text'] for r in db.execute('SELECT ref, text FROM items')}

    def test_every_item_is_stored_as_written_and_a_correction_in_place_replaces_the_old_text(self):
        for owner, items in L.OWNERS.items():
            self.assertEqual(self.stored(owner), {it['key']: it['text'] for it in items})
        corrected = [it for it in L.OWNER_A if it['was']]
        self.assertGreaterEqual(len(corrected), 2)
        self.assertFalse({it['was'] for it in corrected} & set(self.stored('a').values()))
        self.assertLessEqual({'flight-old', 'flight-new', 'cena-old', 'cena-new'}, set(self.stored('a')), 'a later note keeps both')

    def test_the_other_owner_holds_the_words_and_never_answers(self):
        theirs = {L.pseudonym('b', it['key']) for it in L.OWNER_B}
        for x in rows():
            self.assertFalse(theirs & set(x['hits']), x['id'])
        # Negative control: asked in their own store, the same words do find their items.
        only_theirs = [q for q in L.QUESTIONS['negative'] if 'other_owner' in q['tags']]
        self.assertGreaterEqual(len(only_theirs), 4)
        for q in only_theirs:
            refs = [h['ref'] for h in self.stores['b'].search(q['q'], limit=5)['hits']]
            self.assertTrue(refs and all(r.startswith('b-') for r in refs), q['q'])

    def test_expired_sources_never_come_back_and_stale_ones_are_marked(self):
        expired = [it for it in L.OWNER_A if it['expires'] is not None and it['expires'] < 0]
        self.assertTrue(expired)
        for it in expired:
            self.assertIn(it['key'], self.stored('a'))
            for x in rows():
                self.assertNotIn(L.pseudonym('a', it['key']), x['hits'], x['id'])
        hit = self.stores['a'].search('cordless drill set', limit=5)['hits'][0]
        self.assertEqual((hit['ref'], hit.get('stale')), ('drill', True))


# Run in a fresh process: the report, and what RecallBench.run was given each time it ran.
COUNTED = """
import json, memory_bench as MB
import learning_baseline as L
runs, real = [], MB.RecallBench.run
def run(bench):
    runs.append([len(bench.load()['questions']), bench.path])
    return real(bench)
MB.RecallBench.run = run
print(json.dumps({'report': L.run_synthetic(), 'runs': runs}))
"""
WEB = os.path.dirname(os.path.abspath(L.__file__))
# The server runs this folder from a copy with no .git: there the commit is "unknown" and git status has nothing to say.
CHECKOUT = os.path.exists(os.path.join(WEB, '..', '..', '.git'))


def timeless(report):
    return dict(report, cases=[{k: v for k, v in x.items() if k != 'elapsed_ms'} for x in report['cases']])


def git(*args):
    # git sets these for hooks: with them these commands would not be about the checkout the runner reads.
    hook = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_NAMESPACE', 'GIT_INDEX_FILE')
    env = {k: v for k, v in os.environ.items() if k not in hook}
    return subprocess.run(['git', *args], cwd=WEB, env=env, capture_output=True, text=True, check=True).stdout


def checkout():
    """What a run must leave as it was: git status in a checkout, otherwise every file of this folder and its digest."""
    if CHECKOUT:
        return git('status', '--porcelain', '--untracked-files=all')
    out = {}
    for folder, folders, files in os.walk(WEB):
        folders[:] = [d for d in folders if d != '__pycache__']
        for name in files:
            with open(os.path.join(folder, name), 'rb') as f:
                out[os.path.join(folder, name)] = hashlib.sha256(f.read()).hexdigest()
    return out


class Repeatable(unittest.TestCase):
    def test_the_report_names_the_commit_the_measured_files_and_the_fixtures(self):
        ran = ['learning_baseline.py', 'memory.py', 'memory_index.py', 'memory_bench.py', *L.HELPERS]
        committed = CHECKOUT and not git('status', '--porcelain', '--', *ran)          # an edit is in no commit
        head = git('rev-parse', 'HEAD').strip() if committed else 'unknown'
        self.assertEqual(REPORT['source_sha'], head)
        for name in ('memory.py', 'memory_index.py', 'memory_bench.py'):
            with open(os.path.join(WEB, name), 'rb') as f:
                self.assertEqual(REPORT['code_digest'][name], hashlib.sha256(f.read()).hexdigest(), name)
        self.assertEqual(len(REPORT['code_digest']), 3)
        self.assertRegex(REPORT['fixture_digest'], r'^[0-9a-f]{64}$')
        with mock.patch.object(L, 'NOW', L.NOW + 1):
            self.assertNotEqual(L.fixture_digest(), REPORT['fixture_digest'])

    def test_a_fresh_process_gives_the_same_report_and_writes_only_in_its_temporary_folder(self):
        before = checkout()
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as temp:
            env = dict(os.environ, PYTHONHASHSEED='7', TZ='Asia/Tokyo', HOME=home, TMPDIR=temp, PROCURATOR_NO_KEYS='1')
            done = subprocess.run([sys.executable, '-B', '-c', COUNTED], cwd=WEB, env=env, capture_output=True, text=True, timeout=240)
            self.assertEqual(done.returncode, 0, done.stderr[-1500:])
            out = json.loads(done.stdout)
            self.assertEqual((os.listdir(home), os.listdir(temp)), ([], []))
            self.assertEqual([n for n, _ in out['runs']], [30, 30, 30], 'the 90 answered questions, in batches of 30')
            for _, path in out['runs']:
                self.assertEqual(os.path.dirname(os.path.dirname(path)), temp, 'not the owner\'s recall test')
        self.assertEqual(timeless(out['report']), timeless(REPORT))
        self.assertEqual(checkout(), before)


class Learner(unittest.TestCase):
    """The same questions put to Memory and Playbooks here, with another site and other steps than the runner's."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.memory = M.Memory(folder.name + '/learner.sqlite3')
        self.books = M.Playbooks(self.memory)
        self.old, self.new = L.journal('Orders', 'Latest', 'Receipt'), L.journal('History', 'Print')
        for n in range(M.PLAYBOOK_RUNS):
            self.assertTrue(self.memory.record('books.example', 'fetch library receipt', self.old, 0, 'R-%d' % n))

    def learn(self, rows, intent='fetch library receipt'):
        return self.books.learn('books.example', intent, rows)

    def found(self):
        return self.books.find('books.example', 'fetch library receipt')

    def says(self, key, value):
        self.assertIs(REPORT['characterization'][key], value, key)

    def test_invalidated_trajectories(self):
        self.assertEqual(self.memory.invalidate('books.example', 'Latest', 'gone'), M.PLAYBOOK_RUNS)
        self.says('invalidated_trajectories_hinted', self.memory.hints('books.example', 'fetch library receipt') is not None)
        self.memory.record('books.example', 'fetch library receipt', self.old, 0, 'R-after')      # one valid run beside the retired ones
        self.says('invalidated_trajectories_count', self.learn(self.old) is not None)

    def test_demotion_then_relearning(self):
        pid = self.learn(self.old)
        for _ in range(REPORT['characterization']['failures_before_demotion']):
            self.assertFalse(self.found()['demoted'])
            self.books.note(pid, False)
        self.assertTrue(self.found()['demoted'])
        self.learn(self.new)
        self.says('demotion_survives_relearning', bool(self.found()['demoted']))

    def test_the_latest_trace(self):
        self.learn(self.old)
        self.memory.record('books.example', 'fetch library receipt', self.new, 0, 'R-new')
        self.learn(self.new)
        self.says('latest_trace_replaces_path', [s['label'] for s in self.found()['steps']] == ['History', 'Print'])

    def test_the_learner_fixtures_are_in_the_digest_and_no_step_is_printed(self):
        with mock.patch.dict(L.LEARNER, site='elsewhere.example'):
            self.assertNotEqual(L.fixture_digest(), REPORT['fixture_digest'])
        printed = json.dumps(REPORT)
        for value in (L.LEARNER['site'], L.LEARNER['errand'], 'Billing', 'Documents'):
            self.assertNotIn('"%s"' % value, printed)


class Controls(unittest.TestCase):
    """The production functions on invented data of their own: what must be found, and what must not. Nothing here asks for one of
    today's weaknesses. test_learning_m0_adversarial.py breaks each function and expects one of these to fail."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ix = MI.MemoryIndex(folder.name + '/index.sqlite3', now=lambda: L.NOW)
        self.ix.put('note', 'kite', 'The red kite is stored in the attic.', matter='kite-shed')
        self.ix.put('note', 'canoe', 'The green canoe is stored in the attic.', matter='canoe-shed')
        self.bench = MB.RecallBench(self.ix, folder.name + '/recall-test.json', now=self.ix.now)
        self.memory = M.Memory(folder.name + '/learner.sqlite3')
        self.books = M.Playbooks(self.memory)
        self.steps = L.journal('Renew', 'Confirm')

    def refs(self, query, **kwargs):
        return [h['ref'] for h in self.ix.search(query, **kwargs)['hits']]

    def runs(self):
        for n in range(M.PLAYBOOK_RUNS):
            self.assertTrue(self.memory.record('club.example', 'renew boating permit', self.steps, 0, 'P-%d' % n))

    def test_search_finds_the_item_and_nothing_for_words_it_does_not_hold(self):
        self.assertEqual(self.refs('red kite')[0], 'kite')
        self.assertEqual(self.refs('zyzzyva quokka'), [])

    def test_search_keeps_to_the_matter_and_drops_an_expired_item(self):
        self.assertEqual(self.refs('stored attic', matter='canoe-shed'), ['canoe'])
        self.ix.put('note', 'kite', 'The red kite is stored in the attic.', matter='kite-shed', expires=L.NOW - 1)
        self.assertEqual(self.refs('stored attic'), ['canoe'])

    def test_the_recall_bench_ranks_what_is_found_and_says_why_not(self):
        self.bench.set_questions([{'q': 'red kite', 'expect': {'source': 'note', 'ref': 'kite'}},
                                  {'q': 'red kite', 'expect': {'source': 'note', 'ref': 'sled'}},
                                  {'q': 'zyzzyva quokka', 'expect': {'source': 'note', 'ref': 'canoe'}}])
        self.assertEqual([(r['rank'], r['miss']) for r in self.bench.run()['rows']],
                         [(1, None), (None, 'not stored'), (None, 'other words')])

    def test_completed_runs_are_hinted_until_invalidated(self):
        self.assertIsNone(self.memory.hints('club.example', 'renew boating permit'))
        self.runs()
        self.assertIn('"Confirm"', self.memory.hints('club.example', 'renew boating permit')['text'])
        self.assertEqual(self.memory.invalidate('club.example', 'Confirm', 'gone'), M.PLAYBOOK_RUNS)
        self.assertIsNone(self.memory.hints('club.example', 'renew boating permit'))

    def test_a_playbook_needs_completed_runs_and_answers_only_its_errand(self):
        self.assertIsNone(self.books.learn('club.example', 'renew boating permit', self.steps))
        self.runs()
        pid = self.books.learn('club.example', 'renew boating permit', self.steps)
        found = self.books.find('club.example', 'renew boating permit')
        self.assertEqual((found['id'], [s['label'] for s in found['steps']], found['demoted']), (pid, ['Renew', 'Confirm'], 0))
        self.assertIsNone(self.books.find('club.example', 'order printed catalogue'))
        self.assertIsNone(self.books.find('other.example', 'renew boating permit'))

    def test_a_playbook_whose_steps_keep_failing_is_demoted_and_one_that_works_is_not(self):
        self.runs()
        pid = self.books.learn('club.example', 'renew boating permit', self.steps)
        for _ in range(20):
            self.books.note(pid, True)
        self.assertFalse(self.books.find('club.example', 'renew boating permit')['demoted'])
        for _ in range(20):
            self.books.note(pid, False)
        self.assertTrue(self.books.find('club.example', 'renew boating permit')['demoted'])


DOCS = os.path.join(WEB, '..', '..', 'docs', 'learning')


class Frozen(unittest.TestCase):
    """The frozen report and its guide, read as they are and checked against each other only: never against this run, so a later
    change to the search or the learner does not fail here."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DOCS, 'M0-baseline.json'), encoding='utf-8') as f:
            cls.report = json.load(f)
        with open(os.path.join(DOCS, 'M0.md'), encoding='utf-8') as f:
            cls.guide = f.read()

    def test_the_frozen_report_is_complete_and_agrees_with_itself(self):
        r = self.report
        self.assertEqual(r['schema'], 'learning-baseline/1')
        self.assertRegex(r['source_sha'], r'^[0-9a-f]{40}$')
        for digest in [r['fixture_digest'], *r['code_digest'].values()]:
            self.assertRegex(digest, r'^[0-9a-f]{64}$')
        self.assertEqual(collections.Counter(x['kind'] for x in r['cases']), {k: 30 for k in L.KINDS})
        self.assertEqual(len({x['id'] for x in r['cases']}), 120)
        for x in r['cases']:
            self.assertEqual(set(x), FIELDS, x['id'])
            rank = x['hits'].index(x['expected']) + 1 if x['expected'] in x['hits'] else None
            self.assertEqual(x['rank'], rank, x['id'])
            if x['kind'] == 'negative':
                self.assertEqual(x['reason'], 'unsupported hit' if x['hits'] else None, x['id'])
            else:
                self.assertEqual(x['reason'] is None, rank is not None, x['id'])

    def test_the_guide_states_the_figures_of_the_frozen_report(self):
        for kind in L.KINDS:
            rows = [x for x in self.report['cases'] if x['kind'] == kind]
            if kind == 'negative':
                figures = '| %s | %d/30 | — |' % (kind, sum(not x['hits'] for x in rows))
            else:
                figures = '| %s | %d/30 | %d |' % (kind, sum(bool(x['rank']) for x in rows), sum(x['rank'] == 1 for x in rows))
            self.assertIn('\n' + figures, self.guide)
        for key, value in self.report['characterization'].items():
            self.assertIn('\n| %s | %s |' % (key, json.dumps(value)), self.guide)
        self.assertIn(self.report['source_sha'], self.guide)


class Command(unittest.TestCase):
    def test_only_the_synthetic_report_exists(self):
        for argv in ([], ['--json'], ['--synthetic']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                L.main(argv)


if __name__ == '__main__':
    unittest.main()
