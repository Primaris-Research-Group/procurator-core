"""Dashboard conversations (v0.4.0 plan, MA-05): the store's post queue and the dashboard pages that read and append to the
same conversations as /x and /xrun.

Pass criteria from the plan, at the store and page level (the browser part is the page's script; node checks it parses):
  * two tabs on two different runs: a message and its answer stay in their own conversation, and switching pages mid-answer
    cannot move the answer;
  * reload, reconnect, archive and reopen lose no turn and duplicate none (the browser's request ID);
  * a message nobody picks up is "not run", never run late; one picked up but unanswered is "failed", never resent;
  * owner-only and escaped: turn text is data; another owner's conversation, a run with no conversation and the owner's own
    Core conversation are refused;
  * screen-reader labels name the agent, and "What changed?" answers from the store with no model call.
Every record is synthetic."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import addons as ADD
import conversations as C
import dashboard
import dashboard_conversations as DCV
import features as F
import page_i18n as P
import shared_context as S

RUN_A, RUN_B = 'a1b2c3d4e5f60718', 'b1b2c3d4e5f60718'


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, s=1.0):
        self.t += s


class Kv:
    def __init__(self):
        self.d = {}

    def get(self, k, default=None):
        return json.loads(json.dumps(self.d[k])) if k in self.d else default

    def set(self, k, v):
        self.d[k] = json.loads(json.dumps(v))


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.clock = Clock()
        self.feats = F.Features(Path(self.td.name) / 'features.json', capabilities=F.CAPABILITIES)
        self.feats.set('conversations', True)
        self.feats.set('shared_recall', True)
        self.c = C.Conversations(str(Path(self.td.name) / 'conversations.sqlite3'), installation='inst-a', features=self.feats, now=self.clock)
        self.sh = S.SharedContext(self.c, features=self.feats)
        self.owner = self.c.box_owner
        self.x = self.c.ensure_thread(self.owner, 'x', title='PROCURATOR-X')
        self.a = self.c.ensure_thread(self.owner, 'run', RUN_A, project='atlas', title='Atlas installer')
        self.b = self.c.ensure_thread(self.owner, 'run', RUN_B, project='atlas', title='Atlas installer, second run')

    def answer(self, post, text='Eight of ten checks pass.'):
        """What the plugin does for a post: the agent's turn in the post's own session, then post_done."""
        r = self.c.reply(post['session_key'], 'run:' + post['request_id'][:20], text)
        return self.c.post_done(post['request_id'], 'answered', r['seq'])


class Queue(Base):
    def test_a_post_is_stored_queued_handed_over_once_and_answered(self):
        p = self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000001')
        self.assertEqual((p['state'], p['duplicate']), ('queued', False))
        self.assertEqual([t['body'] for t in self.c.recent(self.owner, self.a['id'])], ['Status?'])
        got = self.c.posts_wait(0)['posts']
        self.assertEqual([(g['request_id'], g['thread'], g['role'], g['job'], g['body']) for g in got],
                         [('req-0000000001', self.a['id'], 'run', RUN_A, 'Status?')])
        self.assertEqual(got[0]['session_key'], 'agent:main:conv-' + self.a['id'])
        self.assertEqual(self.c.posts_wait(0)['posts'], [], 'handed over once')
        done = self.answer(got[0])
        self.assertEqual((done['state'], done['recorded']), ('answered', True))
        self.assertFalse(self.c.post_done('req-0000000001', 'failed', note='late')['recorded'], 'the first outcome counts')
        v = self.c.dash_view(self.owner, self.a['id'])
        self.assertEqual([(t['speaker'], t['body']) for t in v['turns']], [('owner', 'Status?'), ('agent', 'Eight of ten checks pass.')])
        self.assertEqual(v['posts'][0]['answer_seq'], 2)

    def test_the_same_request_id_is_one_message(self):
        """A second click, a reload or a reconnect sends the same request ID: one turn. Other text or another thread: refused."""
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000002')
        again = self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000002')
        self.assertTrue(again['duplicate'])
        self.assertEqual(len(self.c.recent(self.owner, self.a['id'])), 1)
        with self.assertRaisesRegex(C.Refused, 'already used for a different message'):
            self.c.post(self.owner, self.a['id'], 'Status now?', 'req-0000000002')
        with self.assertRaisesRegex(C.Refused, 'already used for a different message'):
            self.c.post(self.owner, self.b['id'], 'Status?', 'req-0000000002')
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000003')     # the same words again, a new message
        self.assertEqual(len(self.c.recent(self.owner, self.a['id'])), 2)

    def test_two_runs_keep_their_own_messages_and_answers(self):
        """Two tabs, two runs: identical messages, answered in the other order; each answer lands in its own conversation."""
        self.c.post(self.owner, self.a['id'], 'Status?', 'tab-a-00000001')
        self.c.post(self.owner, self.b['id'], 'Status?', 'tab-b-00000001')
        got = {g['thread']: g for g in self.c.posts_wait(0)['posts']}
        self.assertEqual(set(got), {self.a['id'], self.b['id']})
        self.answer(got[self.b['id']], 'Run B: 3 of 10.')
        self.answer(got[self.a['id']], 'Run A: 8 of 10.')
        bodies = lambda t: [u['body'] for u in self.c.dash_view(self.owner, t['id'])['turns']]
        self.assertEqual(bodies(self.a), ['Status?', 'Run A: 8 of 10.'])
        self.assertEqual(bodies(self.b), ['Status?', 'Run B: 3 of 10.'])

    def test_an_answer_must_be_in_the_posts_own_conversation(self):
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000004')
        self.c.post(self.owner, self.b['id'], 'Status?', 'req-0000000005')
        got = {g['thread']: g for g in self.c.posts_wait(0)['posts']}
        rb = self.c.reply(got[self.b['id']]['session_key'], 'run:b1', 'Run B only.')
        rb2 = self.c.reply(got[self.b['id']]['session_key'], 'run:b2', 'Run B again.')
        with self.assertRaisesRegex(C.Refused, 'not an answer in this conversation'):
            self.c.post_done('req-0000000004', 'answered', rb2['seq'] + 1)
        with self.assertRaisesRegex(C.Refused, 'not an answer in this conversation'):
            self.c.post_done('req-0000000005', 'answered', 1)          # the owner's own message is not an answer
        self.assertTrue(self.c.post_done('req-0000000005', 'answered', rb['seq'])['recorded'])

    def test_not_picked_up_is_not_run_and_never_runs_late(self):
        self.c.post(self.owner, self.x['id'], 'What changed?', 'req-0000000006')
        self.clock.tick(C.PICKUP_S + 1)
        self.assertEqual(self.c.posts_wait(0)['posts'], [])
        p = self.c.dash_view(self.owner, self.x['id'])['posts'][0]
        self.assertEqual(p['state'], 'not_run')
        self.assertIn('Nothing was run', p['note'])

    def test_picked_up_but_never_answered_is_failed_and_not_resent(self):
        self.c.post(self.owner, self.x['id'], 'Long question', 'req-0000000007')
        self.assertEqual(len(self.c.posts_wait(0)['posts']), 1)
        self.clock.tick(C.ANSWER_S - 10)
        self.assertEqual(self.c.posts_wait(0)['posts'], [], 'not handed over twice while it may still be running')
        self.assertEqual(self.c.dash_view(self.owner, self.x['id'])['posts'][0]['state'], 'queued')
        self.clock.tick(20)
        self.assertEqual(self.c.dash_view(self.owner, self.x['id'])['posts'][0]['state'], 'failed')
        self.assertEqual(self.c.posts_wait(0)['posts'], [])

    def test_refusals(self):
        core = self.c.ensure_thread(self.owner, 'core')
        with self.assertRaisesRegex(C.Refused, 'stays in Telegram'):
            self.c.post(self.owner, core['id'], 'Hi', 'req-0000000008')
        with self.assertRaisesRegex(C.Refused, 'No such conversation'):
            self.c.post('owner-other', self.a['id'], 'Hi', 'req-0000000009')
        with self.assertRaisesRegex(C.Refused, 'No such conversation'):
            self.c.post(self.owner, 'f' * 16, 'Hi', 'req-0000000010')
        with self.assertRaisesRegex(C.Refused, 'request id'):
            self.c.post(self.owner, self.a['id'], 'Hi', 'short')
        with self.assertRaisesRegex(C.Refused, 'Write a message'):
            self.c.post(self.owner, self.a['id'], '   ', 'req-0000000011')
        with self.assertRaisesRegex(C.Refused, 'at most'):
            self.c.post(self.owner, self.a['id'], 'x' * (C.MAX_POST + 1), 'req-0000000012')
        with self.assertRaisesRegex(C.Refused, 'No such conversation'):
            self.c.dash_view('owner-other', self.a['id'])
        self.feats.set('shared_recall', False)
        self.feats.set('conversations', False)
        with self.assertRaisesRegex(C.Refused, 'Conversations are off'):
            self.c.post(self.owner, self.a['id'], 'Hi', 'req-0000000013')
        with self.assertRaisesRegex(C.Refused, 'Conversations are off'):
            self.c.call('conv_posts_wait', {'timeout_s': 0}, True)
        with self.assertRaisesRegex(C.Refused, 'owner socket'):
            self.c.call('conv_posts_wait', {'timeout_s': 0}, False)
        self.assertEqual(self.c.recent(self.owner, self.a['id']), [], 'nothing refused was stored')

    def test_archived_keeps_its_turns_and_takes_questions(self):
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000014')
        self.answer(self.c.posts_wait(0)['posts'][0])
        self.c.archive(self.owner, self.a['id'])
        self.assertEqual(len(self.c.dash_view(self.owner, self.a['id'])['turns']), 2)
        p = self.c.post(self.owner, self.a['id'], 'What did we decide?', 'req-0000000015')
        self.assertEqual(p['state'], 'queued')
        scope = self.c.session_scope('agent:main:conv-' + self.a['id'])
        self.assertEqual((scope['lifecycle'], scope['tools']), ('archived', []), 'an archived conversation answers with no tools')

    def test_the_list_x_first_search_and_waiting(self):
        self.c.post(self.owner, self.b['id'], 'Windows signing?', 'req-0000000016')
        self.clock.tick(5)
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000017')
        rows = self.c.dash_threads(self.owner)
        self.assertEqual([r['id'] for r in rows], [self.x['id'], self.a['id'], self.b['id']])
        self.assertEqual({r['id']: r['waiting'] for r in rows}[self.a['id']], 1)
        self.assertEqual([r['id'] for r in self.c.dash_threads(self.owner, 'signing')], [self.b['id']])
        self.assertEqual([r['id'] for r in self.c.dash_threads(self.owner, RUN_A)], [self.a['id']])
        self.assertEqual(self.c.dash_threads(self.owner, '100%_'), [], 'wildcards are words')
        self.assertEqual(self.c.dash_threads('owner-other'), [])

    def test_turns_after_a_sequence_number_reconnect_without_gaps_or_repeats(self):
        for i in range(5):
            self.c.post(self.owner, self.x['id'], 'Message %d' % i, 'req-00000001%02d' % i)
        seen = [t['seq'] for t in self.c.dash_view(self.owner, self.x['id'], after=0)['turns'][:2]]
        rest = [t['seq'] for t in self.c.dash_view(self.owner, self.x['id'], after=seen[-1])['turns']]
        self.assertEqual(seen + rest, [1, 2, 3, 4, 5])


class FakeBroker:
    def __init__(self, conv, shared):
        self.conversations, self.shared = conv, shared


class Views(DCV.ConversationViews):
    def __init__(self, base):
        self.broker = FakeBroker(base.c, base.sh)
        self.sessions = Kv()
        self.now = base.clock


class Pages(Base):
    def setUp(self):
        super().setUp()
        self.v = Views(self)
        p = mock.patch.object(ADD, 'conversation_roles_offered', return_value=['run', 'x'])
        p.start()
        self.addCleanup(p.stop)

    def test_the_tab_is_there_only_when_an_add_on_brings_a_conversation(self):
        self.assertTrue(issubclass(dashboard.Dashboard, DCV.ConversationViews))
        offered = any(r in ('x', 'run') for m in ADD.INSTALLED for r in (m.get('conversation_roles') or {}))
        self.assertEqual(('conversations', 'Conversations') in dashboard.TABS, offered)      # Core alone: no tab; with X: the tab
        self.assertEqual('conversations' in dict(dashboard.MENU_GROUPS)['Work'], offered)
        self.assertTrue(dashboard.NEXT_OK.match('/conversations/' + self.a['id']))

    def test_off_says_how_to_turn_it_on(self):
        self.feats.set('shared_recall', False)
        self.feats.set('conversations', False)
        html, tab = self.v.page_conversations('/conversations', {}, 's')
        self.assertEqual(tab, 'conversations')
        self.assertIn('sudo procurator features on conversations', html)
        with self.assertRaisesRegex(ValueError, 'Conversations are off'):
            self.v.conversations_api('GET', ['conversations'], {}, 's')

    def test_the_list(self):
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000020')
        self.answer(self.c.posts_wait(0)['posts'][0])
        html, _ = self.v.page_conversations('/conversations', {}, 's')
        for want in ('PROCURATOR-X', 'Run Atlas installer', 'project atlas', 'run ' + RUN_A, 'aria-label="Your conversations"',
                     'Your own conversation with PROCURATOR stays in Telegram'):
            self.assertIn(want, html)
        self.assertEqual(html.count('class="new"'), 1, 'one conversation answered since it was last opened')
        self.v.conversations_api('POST', ['conversations', self.a['id'], 'seen'], {'seq': 2}, 's')
        self.assertNotIn('class="new"', self.v.page_conversations('/conversations', {}, 's')[0])
        html, _ = self.v.page_conversations('/conversations', {'q': ['signing']}, 's')
        self.assertIn('Nothing matches.', html)

    def test_one_conversation_is_escaped_and_labelled(self):
        self.c.post(self.owner, self.a['id'], '<img src=x onerror=alert(1)> ship it?', 'req-0000000021')
        html, _ = self.v.page_conversations('/conversations/' + self.a['id'], {}, 's')
        self.assertNotIn('<img src=x', html)
        self.assertIn('&lt;img src=x onerror=alert(1)&gt; ship it?', html)
        for want in ('Conversation with Run Atlas installer', 'role="log"', 'aria-label="Messages with Run Atlas installer"',
                     'role="status"', '<label for="conv-text">Message to Run Atlas installer</label>', 'Waiting for the answer…',
                     'data-thread="%s"' % self.a['id'], 'Talking here does not change the run'):
            self.assertIn(want, html)
        same, _ = self.v.page_conversations('/conversations/run/' + RUN_A, {}, 's')
        self.assertIn('data-thread="%s"' % self.a['id'], same)

    def test_a_run_page_never_creates_a_conversation(self):
        before = len(self.c.dash_threads(self.owner))
        with self.assertRaisesRegex(ValueError, 'gets one when you approve it'):
            self.v.page_conversations('/conversations/run/cccccccccccccccc', {}, 's')
        self.assertEqual(len(self.c.dash_threads(self.owner)), before)
        with self.assertRaisesRegex(C.Refused, 'No such conversation'):
            self.v.page_conversations('/conversations/' + 'e' * 16, {}, 's')

    def test_x_is_made_only_when_an_add_on_brings_it(self):
        with mock.patch.object(ADD, 'conversation_roles_offered', return_value=[]):
            with self.assertRaisesRegex(ValueError, 'No add-on'):
                self.v.page_conversations('/conversations/x', {}, 's')
        html, _ = self.v.page_conversations('/conversations/x', {}, 's')
        self.assertIn('Conversation with PROCURATOR-X', html)
        self.assertIn('data-thread="%s"' % self.x['id'], html, 'the one X conversation, not a new one')

    def test_api_post_view_and_two_tabs(self):
        api = self.v.conversations_api
        r = api('POST', ['conversations', self.a['id'], 'post'], {'text': 'Status?', 'request_id': 'tab-a-00000002'}, 's')
        self.assertEqual(r['state'], 'queued')
        api('POST', ['conversations', self.b['id'], 'post'], {'text': 'Status?', 'request_id': 'tab-b-00000002'}, 's')
        for g in self.c.posts_wait(0)['posts']:
            self.answer(g, 'Answer for ' + g['thread'])
        va = api('GET', ['conversations', self.a['id']], {'after': '1'}, 's')
        self.assertEqual([t['body'] for t in va['turns']], ['Answer for ' + self.a['id']])
        vb = api('GET', ['conversations', self.b['id']], {'after': '0'}, 's')
        self.assertEqual([t['body'] for t in vb['turns']], ['Status?', 'Answer for ' + self.b['id']])
        self.assertEqual(api('POST', ['conversations', self.a['id'], 'post'], {'text': 'Status?', 'request_id': 'tab-a-00000002'}, 's')['duplicate'], True)
        with self.assertRaises(ValueError):
            api('GET', ['conversations', 'not-a-thread'], {}, 's')
        with self.assertRaises(C.Refused):
            api('GET', ['conversations', 'e' * 16], {}, 's')
        self.assertIsNone(api('GET', ['agents'], {}, 's'), 'not its route')

    def test_seen_only_moves_forward(self):
        api = self.v.conversations_api
        api('POST', ['conversations', self.x['id'], 'seen'], {'seq': 5}, 's')
        self.assertEqual(api('POST', ['conversations', self.x['id'], 'seen'], {'seq': 2}, 's')['seen'], 5)
        self.assertEqual(self.v.conv_seen(self.x['id'])['seq'], 5)

    def test_archive(self):
        r = self.v.conversations_api('POST', ['conversations', self.a['id'], 'archive'], {}, 's')
        self.assertIn('Archived', r['message'])
        html, _ = self.v.page_conversations('/conversations/' + self.a['id'], {}, 's')
        self.assertIn('archived: questions only', html)
        self.assertNotIn('/archive"', html)
        self.assertIn('id="conv-form"', html, 'an archived conversation still takes questions')

    def test_what_changed_comes_from_the_store_and_the_shared_facts(self):
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000022')
        self.answer(self.c.posts_wait(0)['posts'][0])
        t0 = self.clock()
        self.clock.tick(60)
        self.c.post(self.owner, self.x['id'], 'We defer SSO until after the pilot.', 'req-0000000023')
        self.sh.save(self.sh.scope('agent:main:conv-' + self.x['id']), 'decision', 'SSO is deferred until after the pilot.', project='atlas')
        self.c.bind_session(self.owner, self.b['id'])
        self.sh.save(self.sh.scope('agent:main:conv-' + self.b['id']), 'outcome', 'Run B: signing passed.', job=RUN_B)
        r = self.v.conversations_api('GET', ['conversations', self.a['id'], 'changes'], {'since_seq': '1', 'since_ts': str(t0)}, 's')
        self.assertEqual(r['answers'], 1)
        self.assertIn('SSO is deferred until after the pilot.', r['changes_html'])
        self.assertNotIn('Run B: signing passed.', r['changes_html'], "a sibling run's result is not this run's")
        r = self.v.conversations_api('GET', ['conversations', self.a['id'], 'changes'], {'since_seq': '2', 'since_ts': str(self.clock())}, 's')
        self.assertEqual((r['answers'], r['facts']), (0, 0))
        self.assertIn('No new decisions', r['changes_html'])

    def test_an_add_on_header_shows_above_its_conversation(self):
        class WithHeader(Views):
            def x_conversation_header(self, t, sid):
                return '<dl><dt>Repository</dt><dd>%s</dd></dl>' % ('example/atlas' if t['role'] == 'run' else '')
        v = WithHeader(self)
        with mock.patch.object(ADD, 'dashboard_hooks', side_effect=lambda kind: ['x_conversation_header'] if kind == 'conversation' else []):
            html, _ = v.page_conversations('/conversations/' + self.a['id'], {}, 's')
        self.assertIn('<dd>example/atlas</dd>', html)

    def test_the_page_in_spanish_has_no_english_left(self):
        self.c.post(self.owner, self.a['id'], 'Status?', 'req-0000000024')
        cat = P.pages('es')
        pages = [self.v.page_conversations('/conversations', {}, 's')[0], self.v.page_conversations('/conversations/' + self.a['id'], {}, 's')[0],
                 self.v.conv_changes(self.c._thread(self._row(self.a['id'])))['changes_html']]
        self.feats.set('shared_recall', False)
        self.feats.set('conversations', False)
        pages.append(self.v.page_conversations('/conversations', {}, 's')[0])
        for b in pages:
            b = re.sub(r'<div class="body">.*?</div>', '', b)                  # turn text is data
            for en, _es in cat.html:
                b = b.replace(en, '')
            for m in P.TOKEN.finditer(b):
                t = m.group(0)
                if not t.startswith('<') and P.WORD.search(t):
                    k = cat.key(P._html.unescape(t))
                    if k in ('PROCURATOR', 'PROCURATOR-X', 'Status?') or k.startswith(('Run Atlas', 'project atlas', 'run ' + RUN_A)):
                        continue
                    self.assertIsNotNone(cat.phrase(k), k)
            for a in re.findall(r'(?:aria-label|placeholder|title|data-confirm)="([^"]*)"', b):
                if P.WORD.search(a) and not a.startswith(('Messages with Run', 'Message to Run')):
                    self.assertIsNotNone(cat.phrase(cat.key(a)), a)
        js = P.pages('es').script(DCV.JS)
        for en in ('Waiting for the answer…', ' is answering…', 'No answer', 'Not run', 'Answered', 'You'):
            self.assertNotIn("'" + en + "'", js, en)

    def _row(self, tid):
        with self.c.db() as db:
            return db.execute('SELECT * FROM threads WHERE id=?', (tid,)).fetchone()

    @unittest.skipUnless(shutil.which('node'), 'no node')
    def test_the_script_parses_in_both_languages(self):
        for js in (DCV.JS, P.pages('es').script(DCV.JS)):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / 'a.js'
                f.write_text(js)
                r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr[:300])


if __name__ == '__main__':
    unittest.main()
