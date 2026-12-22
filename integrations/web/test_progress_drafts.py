"""progress_drafts.py (v0.4.0 plan, MA-06): the sources behind a progress email, the material check before a send, and the shared
outcome after a confirmed one.

Pilot matrix rows covered here (the mail broker's side is integrations/mail/test_mail_progress.py):
  T08  a new run report before approval: a material change (blocker, checks, tested commit, a new decision) fails the
       check; a heartbeat (report time only) does not; a failed or uncertain send never becomes a sent receipt by inference
  T09  Friday against Thursday: the newly passing check and the changed blocker are named; Thursday's update stays as it was
  T10  two runs on one project and no run named: one question with both titles; a named run resolves at once
  plus: a run drafts about its own run only, X or a run hands off to the chat (a proposal; nothing drafted), and a
  confirmed send is shared once and is seen by X and by the run's own conversation.
Every record is synthetic."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conversations as C
import features as F
import progress_drafts as PD
import shared_context as S

RUN_A, RUN_B = 'a1b2c3d4e5f60718', 'b1b2c3d4e5f60718'


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, s=1.0):
        self.t += s


class Box:
    """Two runs' evidence as X's x.run_context would give it, with its material block (no report times in it)."""
    def __init__(self):
        self.runs = {RUN_A: self.run('Atlas installer', 8, 10, 'Sign the Windows build now?'),
                     RUN_B: self.run('Atlas installer (macOS)', 3, 10, None)}
        self.calls = []

    @staticmethod
    def run(title, passing, total, question, observed=1_799_999_900.0, tested='a' * 40):
        return {'title': title, 'passing': passing, 'total': total, 'question': question, 'observed': observed, 'tested': tested, 'status': 'waiting_owner' if question else 'running'}

    def __call__(self, scope, ref, env):
        job = scope['job_key'] if scope['role'] == 'run' else ref
        self.calls.append((scope['role'], job))
        r = self.runs.get(job)
        if not r:
            return {'known': False, 'why': 'no run with that ID'}
        return {'known': True, 'job': job, 'title': r['title'], 'repo': 'example/atlas', 'status': r['status'],
                'observed_at': r['observed'], 'fresh': True, 'question': r['question'],
                'progress': {'checks': {'passing': r['passing'], 'total': r['total'], 'as': 'reported by the box'}, 'objectives': []},
                'final': {'tests': None, 'tested_sha': r['tested']},
                'material': {'status': r['status'], 'checks': [r['passing'], r['total']], 'question': r['question'], 'tested_sha': r['tested']}}


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.clock = Clock()
        self.feats = F.Features(Path(self.td.name) / 'features.json', capabilities=F.CAPABILITIES)
        for name in ('conversations', 'shared_recall', 'progress_drafts'):
            self.feats.set(name, True)
        self.box = Box()
        self.open()
        self.owner = self.c.box_owner
        self.x = self.c.ensure_thread(self.owner, 'x', title='PROCURATOR-X')
        self.ta = self.c.ensure_thread(self.owner, 'run', RUN_A, project='atlas', title='Atlas installer')
        self.tb = self.c.ensure_thread(self.owner, 'run', RUN_B, project='atlas', title='Atlas installer (macOS)')
        for t in (self.x, self.ta, self.tb):
            self.c.bind_session(self.owner, t['id'])
        self.chat = self.sh.scope('agent:main:main', chat=True)

    def open(self):
        """The broker's three stores, opened again (a restart)."""
        self.c = C.Conversations(str(Path(self.td.name) / 'conversations.sqlite3'), installation='inst-a', features=self.feats, now=self.clock,
                                 providers=lambda name: self.box if name == 'x.run_context' else None)
        self.sh = S.SharedContext(self.c, features=self.feats)
        self.p = PD.ProgressDrafts(self.c, self.sh)

    def scope(self, t):
        return self.sh.scope('agent:main:conv-' + t['id'])

    def owner_says(self, t, text):
        self.c.post(self.owner, t['id'], text, 'req-' + str(abs(hash(text)))[:12])

    def week(self):
        """Monday: a preference in the chat. Tuesday: a decision with X."""
        self.sh.save(self.chat, 'preference', 'Atlas stakeholder updates: short, no internal links.', project='atlas',
                     owner_source='For Atlas, keep stakeholder updates short and leave out internal links.')
        self.owner_says(self.x, 'We defer SSO until after the pilot.')
        self.sh.save(self.scope(self.x), 'decision', 'SSO is deferred until after the pilot.', project='atlas')


class Prepare(Base):
    def test_thursday_the_sources_of_one_update(self):
        self.week()
        r = self.p.prepare(self.chat, jobs=[RUN_A], recipient='Jordan')
        self.assertRegex(r['source_handle'], PD.HANDLE)
        run = r['runs'][0]['evidence']
        self.assertEqual((run['progress']['checks']['passing'], run['progress']['checks']['total'], run['question']), (8, 10, 'Sign the Windows build now?'))
        kinds = sorted((f['kind'], f['text']) for f in r['owner_facts'])
        self.assertEqual(kinds, [('decision', 'SSO is deferred until after the pilot.'), ('preference', 'Atlas stakeholder updates: short, no internal links.')])
        self.assertIsNone(r['previous_update'])
        self.assertIn('no internal links', r['guide'])
        src = self.p.call('progress_source', {'handle': r['source_handle']}, True)
        self.assertEqual(src['jobs'], [RUN_A])
        self.assertTrue(any('checks 8 of 10 (reported by the builder)' in x for x in src['lines']))
        self.assertTrue(any('SSO is deferred' in x for x in src['lines']))

    def test_two_runs_and_none_named_is_one_question(self):
        r = self.p.prepare(self.chat, project='atlas', recipient='Jordan')
        self.assertIn('Which run', r['ask'])
        self.assertEqual({c['job'] for c in r['candidates']}, {RUN_A, RUN_B})
        self.assertNotIn('source_handle', r)
        with self.c.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM progress_sources').fetchone()[0], 0, 'nothing prepared')
        self.assertEqual(self.p.prepare(self.chat, jobs=[RUN_B])['runs'][0]['job'], RUN_B)

    def test_a_run_drafts_about_its_own_run_only(self):
        r = self.p.prepare(self.scope(self.ta))
        self.assertEqual([x['job'] for x in r['runs']], [RUN_A])
        with self.assertRaisesRegex(PD.Refused, 'its own run only'):
            self.p.prepare(self.scope(self.ta), jobs=[RUN_B])
        self.assertIn(('run', RUN_A), self.box.calls, "the provider read the run's own job from its binding")

    def test_refusals(self):
        with self.assertRaisesRegex(PD.Refused, 'no authorized binding'):
            self.p.prepare(None)
        with self.assertRaisesRegex(PD.Refused, '16-character'):
            self.p.prepare(self.chat, jobs=['not-a-job'])
        with self.assertRaisesRegex(PD.Refused, 'could not be read'):
            self.p.prepare(self.chat, jobs=['cccccccccccccccc'])
        with self.assertRaisesRegex(PD.Refused, 'a name, not an address'):
            self.p.prepare(self.chat, jobs=[RUN_A], recipient='jordan@example.com')
        with self.assertRaisesRegex(PD.Refused, 'owner socket'):
            self.p.call('progress_check', {'handle': 'P' + '0' * 15, 'fingerprint': 'x'}, False)
        self.feats.set('progress_drafts', False)
        with self.assertRaisesRegex(PD.Refused, 'Progress drafts are off'):
            self.p.prepare(self.chat, jobs=[RUN_A])


class Check(Base):
    def handle(self):
        self.week()
        r = self.p.prepare(self.chat, jobs=[RUN_A], recipient='Jordan')
        return r['source_handle'], self.p.source(r['source_handle'])['fingerprint']

    def test_a_heartbeat_is_not_a_change(self):
        h, fp = self.handle()
        self.box.runs[RUN_A]['observed'] += 240          # a new report, the same state
        self.assertEqual(self.p.check(h, fp), {'ok': True, 'unverifiable': False, 'changed': []})

    def test_a_changed_blocker_checks_or_tested_commit_fails_it(self):
        for change, word in ((('question', 'Pick the signing certificate?'), 'open question'), (('passing', 9), 'checks'),
                             (('tested', 'b' * 40), 'tested commit')):
            with self.subTest(word):
                h, fp = self.handle()
                old = dict(self.box.runs[RUN_A])
                self.box.runs[RUN_A][change[0]] = change[1]
                r = self.p.check(h, fp)
                self.assertFalse(r['ok'])
                self.assertFalse(r['unverifiable'])
                self.assertTrue(any(word in x for x in r['changed']), r)
                self.box.runs[RUN_A] = old

    def test_a_new_owner_decision_fails_it(self):
        h, fp = self.handle()
        self.owner_says(self.x, 'Windows first, macOS later.')
        self.sh.save(self.scope(self.x), 'decision', 'Windows ships first; macOS follows.', project='atlas')
        r = self.p.check(h, fp)
        self.assertFalse(r['ok'])
        self.assertTrue(any('new decision' in x for x in r['changed']), r)

    def test_a_state_that_cannot_be_read_is_unverifiable(self):
        h, fp = self.handle()
        del self.box.runs[RUN_A]
        r = self.p.check(h, fp)
        self.assertEqual((r['ok'], r['unverifiable']), (False, True))

    def test_a_fingerprint_from_elsewhere_fails(self):
        h, _ = self.handle()
        self.assertFalse(self.p.check(h, '0' * 64)['ok'])
        with self.assertRaisesRegex(PD.Refused, 'No such progress source'):
            self.p.check('P' + 'f' * 15, '0' * 64)


class Outcome(Base):
    def sent(self, draft='d000000000000001', status='sent'):
        self.week()
        h = self.p.prepare(self.chat, jobs=[RUN_A], recipient='Jordan')['source_handle']
        summary = 'Eight of ten installer checks pass; Windows signing needs a decision; SSO is deferred until after the pilot.'
        for st in ('draft', 'reviewed', 'sending'):
            self.p.outcome(h, draft, st, summary)
        return h, self.p.outcome(h, draft, status, summary)

    def test_only_a_confirmed_send_is_shared_once(self):
        h, r = self.sent()
        self.assertEqual((r['status'], r['shared_as'] is not None), ('sent', True))
        again = self.p.outcome(h, 'd000000000000001', 'sent', 'x')
        self.assertEqual(again['shared_as'], r['shared_as'], 'shared once')
        with self.c.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM facts WHERE kind='outcome'").fetchone()[0], 1)
        self.assertEqual(self.p.outcome(h, 'd000000000000001', 'send_uncertain')['status'], 'sent', 'a confirmed send is never undone')

    def test_uncertain_failed_and_held_are_never_sent(self):
        for status, want in (('send_uncertain', 'uncertain'), ('not_sent', 'not_sent'), ('held_changed', 'held')):
            with self.subTest(status):
                h, r = self.sent('d%015d' % len(status), status)
                self.assertEqual((r['status'], r['shared_as']), (want, None))
        with self.c.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM facts WHERE kind='outcome'").fetchone()[0], 0)

    def test_x_and_the_run_know_what_was_told_after_a_restart(self):
        self.sent()
        self.open()                                        # a restart
        for t in (self.x, self.ta):
            hits = self.sh.search(self.scope(t), 'Jordan')['hits']
            self.assertTrue(any(h.get('kind') == 'outcome' and 'Windows signing needs a decision' in h['text'] for h in hits), (t['role'], hits))
        hits = self.sh.search(self.scope(self.tb), 'Jordan')['hits']
        self.assertFalse([h for h in hits if h.get('kind') == 'outcome'], "the other run's conversation does not see it")

    def test_friday_what_changed_since_thursday(self):
        self.sent()
        self.clock.tick(86400)
        self.box.runs[RUN_A].update(passing=9, question='Pick the signing certificate?')
        r = self.p.prepare(self.chat, jobs=[RUN_A], recipient='Jordan')
        prev = r['previous_update']
        self.assertIn('Windows signing needs a decision', prev['summary'])
        self.assertTrue(any('checks changed' in x for x in prev['changed_since']), prev)
        self.assertTrue(any('open question changed' in x for x in prev['changed_since']), prev)
        self.assertFalse(any('SSO' in x for x in prev['changed_since']), 'the old deferral is not new')
        with self.c.db() as db:
            first = db.execute('SELECT material FROM communications ORDER BY id LIMIT 1').fetchone()['material']
        self.assertIn('Sign the Windows build now?', first, "Thursday's update keeps what it was based on")

    def test_a_handoff_from_x_or_a_run_is_a_proposal_for_the_chat(self):
        r = self.p.handoff(self.scope(self.ta), 'Jordan', 'where the installer stands')
        self.assertEqual(r['proposal']['kind'], 'proposal')
        hits = self.sh.search(self.chat, 'Jordan')['hits']
        self.assertTrue(any(h.get('kind') == 'proposal' and RUN_A in h['text'] for h in hits))
        with self.assertRaisesRegex(PD.Refused, 'in your chat'):
            self.p.handoff(self.chat, 'Jordan')
        with self.c.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM communications').fetchone()[0], 0, 'nothing drafted')


if __name__ == '__main__':
    unittest.main()
