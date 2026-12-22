"""v0.4.0 MA-06: the progress email, end to end through the real mail broker and Core's real progress service.

The acceptance story (all synthetic; the mail transport is a fake that cannot reach the network):
  Monday, Core: "for Atlas, keep stakeholder updates short and leave out internal links" (a preference).
  Tuesday, X: SSO is deferred until after the pilot (a decision).
  Wednesday, the run: 8 of 10 checks, Windows signing waits for the owner.
  Thursday, a new Core session: "email Jordan an update on the Atlas installer since Monday".
Pass (plan MA-06, matrix T07/T08): one draft from the three conversations, reviewed with its sources as a private message;
a heartbeat leaves the review standing; a changed blocker holds the send for good (no mail leaves); a fresh draft and approval
send exactly once despite a duplicate /mailsend; X and the run see the receipt after a restart and can say what Jordan was
told; an uncertain provider answer is never resent and becomes "sent" only when the mail record confirms it; and mail with no
progress handle never calls Core."""
import mail_test_env  # noqa: F401  (fixture owner settings, before the broker loads)
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('broker', HERE / 'broker.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
from test_broker import Fake   # noqa: E402

WEB = str(HERE.parent / 'web')
sys.path.append(WEB)      # after the mail service's own modules, so none of them is shadowed
import conversations as C        # noqa: E402
import features as F             # noqa: E402
import progress_drafts as PD     # noqa: E402
import shared_context as S       # noqa: E402

RUN_A = 'a1b2c3d4e5f60718'


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Box:
    """The run's evidence as X's x.run_context gives it, with its material block (no report times in it)."""
    def __init__(self):
        self.runs = {RUN_A: {'title': 'Atlas installer', 'passing': 8, 'total': 10, 'question': 'Sign the Windows build now?',
                             'observed': 1_799_999_900.0, 'tested': 'a' * 40, 'status': 'waiting_owner'}}

    def __call__(self, scope, ref, env):
        job = scope['job_key'] if scope['role'] == 'run' else ref
        r = self.runs.get(job)
        if not r:
            return {'known': False, 'why': 'no run with that ID'}
        return {'known': True, 'job': job, 'title': r['title'], 'repo': 'example/atlas', 'status': r['status'], 'observed_at': r['observed'],
                'fresh': True, 'question': r['question'], 'progress': {'checks': {'passing': r['passing'], 'total': r['total']}, 'objectives': []},
                'final': {'tests': None, 'tested_sha': r['tested']},
                'material': {'status': r['status'], 'checks': [r['passing'], r['total']], 'question': r['question'], 'tested_sha': r['tested']}}


class Core:
    """Core's web broker as the mail service reaches it: its owner socket, nothing else."""
    def __init__(self, td):
        self.td, self.clock, self.box, self.down = td, Clock(), Box(), False
        self.feats = F.Features(Path(td) / 'features.json', capabilities=F.CAPABILITIES)
        for name in ('conversations', 'shared_recall', 'progress_drafts'):
            self.feats.set(name, True)
        self.open()

    def open(self):
        self.c = C.Conversations(str(Path(self.td) / 'conversations.sqlite3'), installation='inst-a', features=self.feats, now=self.clock,
                                 providers=lambda name: self.box if name == 'x.run_context' else None)
        self.sh = S.SharedContext(self.c, features=self.feats)
        self.p = PD.ProgressDrafts(self.c, self.sh)

    def owner_socket(self, action, args, timeout=70):
        if self.down:
            raise ConnectionRefusedError('the web broker is restarting')
        r = json.loads(json.dumps(self.p.call(action, args, True)))
        return r


class WithCore(Fake):
    def __init__(self, core):
        super().__init__()
        self.core, self.web_calls = core, []

    def web_owner(self, action, args, timeout=70):
        self.web_calls.append(action)
        return self.core.owner_socket(action, args, timeout)


class Story(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.core = Core(self.temp.name)
        self.provider = WithCore(self.core)
        self.b = m.Broker(Path(self.temp.name) / 'mail.db', self.provider)
        c, sh = self.core.c, self.core.sh
        owner = c.box_owner
        self.x = c.ensure_thread(owner, 'x', title='PROCURATOR-X')
        self.run = c.ensure_thread(owner, 'run', RUN_A, project='atlas', title='Atlas installer')
        for t in (self.x, self.run):
            c.bind_session(owner, t['id'])
        chat = sh.scope('agent:main:main', chat=True)
        sh.save(chat, 'preference', 'Atlas stakeholder updates: short, no internal links.', project='atlas',
                owner_source='For Atlas, keep stakeholder updates short and leave out internal links.')            # Monday
        c.post(owner, self.x['id'], 'We defer SSO until after the pilot.', 'req-tuesday-0001')
        sh.save(sh.scope('agent:main:conv-' + self.x['id']), 'decision', 'SSO is deferred until after the pilot.', project='atlas')   # Tuesday
        self.chat = chat                                                                                             # Wednesday: the Box

    BODY = ('Hi Jordan,\n\nEight of ten installer checks passed on the latest tested build. Windows signing still needs a decision. '
            "We've deferred SSO until after the pilot. The remaining checks still need a rerun.")
    SUMMARY = 'Eight of ten installer checks pass; Windows signing needs a decision; SSO is deferred until after the pilot.'

    def thursday(self, rid='thursday-update-1'):
        """A new Core session: the sources, then the draft and its review (what the chat's model does with the tools)."""
        src = self.core.p.call('progress_prepare', {'session': 'agent:main:main', 'chat': True, 'jobs': [RUN_A], 'recipient': 'Jordan'})
        self.assertNotIn('ask', src)
        d = self.b.call('create', {'request_id': rid, 'account': 'gmail', 'to': ['jordan@example.com'], 'subject': 'Atlas installer: where it stands',
                                   'body': self.BODY, 'source_handle': src['source_handle'], 'summary': self.SUMMARY})
        self.provider.reviews.clear()
        self.b.call('review', {'id': d['id']})
        return {'id': d['id'], 'hash': d['hash']}, src

    def comm(self, draft_id):
        with self.core.c.db() as db:
            return db.execute('SELECT * FROM communications WHERE draft_id=?', (draft_id,)).fetchone()

    def outcomes(self):
        with self.core.c.db() as db:
            return db.execute("SELECT text FROM facts WHERE kind='outcome'").fetchall()

    def test_thursday_one_reviewed_draft_from_three_conversations(self):
        data, src = self.thursday()
        sources, review = self.provider.reviews[0], '\n'.join(self.provider.reviews[1:])
        self.assertTrue(sources.startswith('PROGRESS EMAIL SOURCES — ' + data['id']))
        for want in ('checks 8 of 10 (reported by the builder)', 'Sign the Windows build now?', 'SSO is deferred until after the pilot.',
                     'short, no internal links'):
            self.assertIn(want, sources)
        self.assertIn(self.BODY, review)
        self.assertNotIn('Sign the Windows build now?', review, 'the evidence is not in the email review')
        self.assertIn('After a confirmed send, your conversations record: ' + self.SUMMARY, review)
        self.assertEqual(self.comm(data['id'])['status'], 'reviewed')
        self.assertEqual(self.provider.sent, [], 'a draft request never sends')
        self.assertEqual(self.outcomes(), [])

    def test_a_heartbeat_leaves_the_review_and_it_sends_once(self):
        data, _ = self.thursday()
        self.core.box.runs[RUN_A]['observed'] += 300           # a new report with the same state
        first = self.b.call('send', data, True)
        self.assertEqual(first['status'], 'sent')
        again = self.b.call('send', data, True)                 # a duplicate /mailsend
        self.assertTrue(again['already'])
        self.assertEqual(len(self.provider.sent), 1)
        self.assertEqual(self.comm(data['id'])['status'], 'sent')
        self.assertEqual(len(self.outcomes()), 1)

    def test_a_changed_blocker_holds_the_send_for_good(self):
        data, _ = self.thursday()
        self.core.box.runs[RUN_A]['question'] = 'Pick the signing certificate?'
        with self.assertRaisesRegex(ValueError, 'Not sent: since your review, Atlas installer: open question changed'):
            self.b.call('send', data, True)
        self.assertEqual(self.provider.sent, [])
        self.assertEqual(self.b.call('get', {'id': data['id']})['status'], 'held_changed')
        self.core.box.runs[RUN_A]['question'] = 'Sign the Windows build now?'     # even if it changes back
        with self.assertRaisesRegex(ValueError, 'fresh exact-content'):
            self.b.call('send', data, True)
        self.assertEqual(self.comm(data['id'])['status'], 'held')
        # A fresh update, its own review, its own approval: one send.
        fresh, _ = self.thursday('thursday-update-2')
        self.assertEqual(self.b.call('send', fresh, True)['status'], 'sent')
        self.assertEqual(len(self.provider.sent), 1)
        self.assertEqual(len(self.outcomes()), 1)

    def test_a_state_that_cannot_be_confirmed_holds_until_asked_again(self):
        data, _ = self.thursday()
        self.core.down = True
        with self.assertRaisesRegex(ValueError, "could not be confirmed right now"):
            self.b.call('send', data, True)
        self.assertEqual(self.provider.sent, [])
        self.core.down = False
        self.assertEqual(self.b.call('send', data, True)['status'], 'sent')
        self.assertEqual(len(self.provider.sent), 1)

    def test_a_review_is_refused_when_the_runs_already_moved(self):
        src = self.core.p.call('progress_prepare', {'session': 'agent:main:main', 'chat': True, 'jobs': [RUN_A], 'recipient': 'Jordan'})
        d = self.b.call('create', {'request_id': 'thursday-moved-1', 'account': 'gmail', 'to': ['jordan@example.com'], 'subject': 'Atlas',
                                   'body': self.BODY, 'source_handle': src['source_handle'], 'summary': self.SUMMARY})
        self.core.box.runs[RUN_A]['passing'] = 9
        self.provider.reviews.clear()
        with self.assertRaisesRegex(ValueError, 'changed since this update was drafted'):
            self.b.call('review', {'id': d['id']})
        self.assertEqual(self.provider.reviews, [], 'no review was sent')

    def test_x_and_the_run_know_what_jordan_was_told_after_a_restart(self):
        data, _ = self.thursday()
        self.b.call('send', data, True)
        self.core.open()                                        # Core restarts
        self.b = m.Broker(self.b.path, self.provider)           # and so does the mail service
        for t in (self.x, self.run):
            hits = self.core.sh.search(self.core.sh.scope('agent:main:conv-' + t['id']), 'Jordan')['hits']
            told = [h for h in hits if h.get('kind') == 'outcome']
            self.assertEqual(len(told), 1, t['role'])
            self.assertIn('Windows signing needs a decision', told[0]['text'])
        self.core.box.runs[RUN_A].update(passing=9, question=None, status='running')         # Friday
        r = self.core.p.call('progress_prepare', {'session': 'agent:main:conv-' + self.x['id'], 'jobs': [RUN_A], 'recipient': 'Jordan'})
        changed = r['previous_update']['changed_since']
        self.assertTrue(any('checks changed' in x for x in changed) and any('open question changed' in x for x in changed), changed)

    def test_an_uncertain_send_is_never_resent_and_settles_from_the_mail_record(self):
        data, _ = self.thursday()
        self.provider.fail = True
        self.assertEqual(self.b.call('send', data, True)['status'], 'send_uncertain')
        self.assertEqual(self.comm(data['id'])['status'], 'uncertain')
        self.assertEqual(self.outcomes(), [], 'an uncertain send is not a sent receipt')
        self.b.call('send', data, True)
        self.assertEqual(len(self.provider.sent), 1, 'never resent')
        self.provider.found = 'gmail-receipt-1'
        self.assertEqual(self.b.call('get', {'id': data['id']})['status'], 'sent')
        self.assertEqual(self.comm(data['id'])['status'], 'sent')
        self.assertEqual(len(self.outcomes()), 1)

    def test_a_lost_word_to_core_is_said_again_by_the_next_status_check(self):
        data, _ = self.thursday()
        self.core.down = False
        real = self.provider.web_owner

        def lose_outcome(action, args, timeout=70):
            if action == 'progress_outcome' and args.get('status') == 'sent':
                raise TimeoutError('lost on the way')
            return real(action, args, timeout)
        self.provider.web_owner = lose_outcome
        self.assertEqual(self.b.call('send', data, True)['status'], 'sent')
        self.assertEqual(self.comm(data['id'])['status'], 'reviewed', 'Core has not heard yet')
        self.provider.web_owner = real
        self.b.call('get', {'id': data['id']})
        self.assertEqual(self.comm(data['id'])['status'], 'sent')
        self.assertEqual(len(self.outcomes()), 1)

    def test_the_handle_and_summary_are_part_of_what_is_approved(self):
        src = self.core.p.call('progress_prepare', {'session': 'agent:main:main', 'chat': True, 'jobs': [RUN_A], 'recipient': 'Jordan'})
        args = {'request_id': 'thursday-bound-1', 'account': 'gmail', 'to': ['jordan@example.com'], 'subject': 'Atlas', 'body': self.BODY,
                'source_handle': src['source_handle'], 'summary': self.SUMMARY}
        d = self.b.call('create', args)
        self.assertEqual(d['draft']['progress']['handle'], src['source_handle'])
        with self.assertRaisesRegex(ValueError, 'different content'):
            self.b.call('create', {**args, 'summary': 'Everything passes.'})
        for bad, why in (({'summary': None}, 'needs summary'), ({'source_handle': 'P123'}, 'source_handle is the handle'),
                         ({'source_handle': 'P' + 'f' * 15}, 'could not be confirmed')):
            with self.subTest(why):
                with self.assertRaisesRegex(ValueError, why):
                    self.b.call('create', {**args, 'request_id': 'thursday-bad-' + why[:6].replace(' ', '-'), **bad})

    def test_ordinary_mail_never_calls_core(self):
        d = self.b.call('create', {'request_id': 'plain-mail-0001', 'account': 'gmail', 'to': ['pat@example.com'], 'subject': 'Lunch',
                                   'body': 'Noon on Friday?'})
        self.b.call('review', {'id': d['id']})
        self.core.down = True
        self.assertEqual(self.b.call('send', {'id': d['id'], 'hash': d['hash']}, True)['status'], 'sent')
        self.assertEqual(self.provider.web_calls, [])


if __name__ == '__main__':
    unittest.main()
