"""conversations.py (v0.4.0 plan, MA-01): stable conversation identities and authorized routes.

Pilot matrix rows covered here, on the store and through the broker's owner socket:
  T11  identical messages and replays: identical "Status?" messages to Core and two runs within a minute persist separately;
       a replayed transport event persists once; the same text with a new event ID is a real message; after a restart each
       thread restores its own last turns, in order.
  T12  (isolation part) a foreign owner, a fabricated role, a forged topic, a fabricated or revoked session, and a reply
       reference into another owner's thread get no data and no authority.
Every record is synthetic (tests/fixtures/multi_agent.json)."""
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conversations as C
import features as F

FIXTURE = json.loads((HERE.parent.parent / 'tests' / 'fixtures' / 'multi_agent.json').read_text())
RUN_A, RUN_B = (r['job'] for r in FIXTURE['runs'][:2])          # two runs on one repository (owner-a)
RUN_OTHER_OWNER = next(r['job'] for r in FIXTURE['runs'] if r['owner'] == 'owner-b')


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, s=1.0):
        self.t += s


def store(path, clock=None, on=True, **kw):
    feats = F.Features(Path(path).with_name('features.json'), capabilities=F.CAPABILITIES)
    feats.set('conversations', bool(on))
    return C.Conversations(str(path), installation='inst-a', features=feats, now=clock or Clock(), **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.path = Path(self.td.name) / 'conversations.sqlite3'
        self.clock = Clock()
        self.c = store(self.path, self.clock)
        self.core = self.c.ensure_thread('owner-a', 'core')
        self.run_a = self.c.ensure_thread('owner-a', 'run', job_key=RUN_A, project='atlas', title='Atlas installer: signed Windows build')
        self.run_b = self.c.ensure_thread('owner-a', 'run', job_key=RUN_B, project='atlas', title='Atlas installer: Linux packages')
        for t, topic in ((self.core, 'core'), (self.run_a, 'run-a'), (self.run_b, 'run-b')):
            self.c.bind_route('owner-a', 'telegram', 'bot-1', 'chat-a', topic, t['id'])


class Identities(Base):
    def test_one_core_thread_and_one_thread_per_run_even_on_the_same_repository(self):
        self.assertEqual(self.c.ensure_thread('owner-a', 'core')['id'], self.core['id'], 'the Core thread is permanent')
        self.assertEqual(self.c.ensure_thread('owner-a', 'run', job_key=RUN_A)['id'], self.run_a['id'], 'a retry keeps the identity')
        self.assertNotEqual(self.run_a['id'], self.run_b['id'], 'a second run on the same repository gets its own thread')
        other = self.c.ensure_thread('owner-b', 'core')
        self.assertNotEqual(other['id'], self.core['id'], 'each owner has their own Core thread')
        for t in (self.core, self.run_a, self.run_b, other):
            self.assertRegex(t['id'], r'^[0-9a-f]{16}$')

    def test_a_run_thread_needs_a_job_and_core_or_x_take_none(self):
        with self.assertRaises(C.Refused):
            self.c.ensure_thread('owner-a', 'run')
        with self.assertRaises(C.Refused):
            self.c.ensure_thread('owner-a', 'core', job_key=RUN_A)
        with self.assertRaises(C.Refused):
            self.c.ensure_thread('owner-a', 'admin')

    def test_fields_are_bounded(self):
        with self.assertRaises(C.Refused):
            self.c.ensure_thread('owner-a', 'run', job_key='x' * 81)
        r = self.c.inbound('telegram', 'bot-1', 'chat-a', 'core', 'e-long', 'y' * 40000)
        self.assertLessEqual(len(self.c.recent('owner-a', self.core['id'])[-1]['body']), C.MAX_BODY)


class T11IdenticalMessagesAndReplays(Base):
    def test_identical_status_messages_to_core_and_two_runs_within_a_minute_persist_separately(self):
        seen = []
        for i, topic in enumerate(('core', 'run-a', 'run-b')):
            seen.append(self.c.inbound('telegram', 'bot-1', 'chat-a', topic, 'tg-%d' % (100 + i), 'Status?'))
            self.clock.tick(15)
        self.assertEqual([r['thread'] for r in seen], [self.core['id'], self.run_a['id'], self.run_b['id']])
        self.assertTrue(all(r['routed'] and not r['duplicate'] for r in seen))
        for t in (self.core, self.run_a, self.run_b):
            turns = self.c.recent('owner-a', t['id'])
            self.assertEqual([(x['speaker'], x['body']) for x in turns], [('owner', 'Status?')], t['role'])

    def test_a_network_replay_persists_once_and_the_same_text_with_a_new_id_is_a_real_message(self):
        first = self.c.inbound('telegram', 'bot-1', 'chat-a', 'run-a', 'tg-200', 'Status?')
        again = self.c.inbound('telegram', 'bot-1', 'chat-a', 'run-a', 'tg-200', 'Status?')
        self.assertFalse(first['duplicate'])
        self.assertTrue(again['duplicate'])
        self.assertEqual(again['seq'], first['seq'])
        self.clock.tick(5)
        new = self.c.inbound('telegram', 'bot-1', 'chat-a', 'run-a', 'tg-201', 'Status?')
        self.assertFalse(new['duplicate'])
        self.assertEqual([x['seq'] for x in self.c.recent('owner-a', self.run_a['id'])], [1, 2])

    def test_after_a_restart_each_thread_restores_its_own_last_turns_in_order(self):
        for i in range(3):
            for topic in ('core', 'run-a', 'run-b'):
                self.c.inbound('telegram', 'bot-1', 'chat-a', topic, '%s-%d' % (topic, i), 'Status? (%d)' % i)
                self.clock.tick(1)
        sk = self.c.bind_session('owner-a', self.run_a['id'])['session_key']
        self.c.reply(sk, 'run-1', 'Two checks pass; one is still running.')
        reopened = store(self.path, Clock(self.clock.t + 3600))
        a = reopened.recent('owner-a', self.run_a['id'])
        self.assertEqual([x['body'] for x in a], ['Status? (0)', 'Status? (1)', 'Status? (2)', 'Two checks pass; one is still running.'])
        self.assertEqual([x['seq'] for x in a], [1, 2, 3, 4])
        self.assertEqual([x['speaker'] for x in a][-1], 'agent')
        self.assertEqual([x['body'] for x in reopened.recent('owner-a', self.run_b['id'])], ['Status? (0)', 'Status? (1)', 'Status? (2)'])
        self.assertEqual(reopened.session_scope(sk)['thread'], self.run_a['id'], 'a session binding survives the restart')

    def test_a_retried_reply_for_the_same_run_is_stored_once(self):
        sk = self.c.bind_session('owner-a', self.core['id'])['session_key']
        self.assertFalse(self.c.reply(sk, 'run-7', 'Done.')['duplicate'])
        self.assertTrue(self.c.reply(sk, 'run-7', 'Done.')['duplicate'])
        self.assertEqual(len(self.c.recent('owner-a', self.core['id'])), 1)

    def test_turns_in_one_thread_are_serialized(self):
        errors = []

        def send(n):
            try:
                for i in range(20):
                    self.c.inbound('telegram', 'bot-1', 'chat-a', 'run-a', 'w%d-%d' % (n, i), 'Status?')
            except Exception as e:      # pragma: no cover - the assertion below reports it
                errors.append(e)
        workers = [threading.Thread(target=send, args=(n,)) for n in range(4)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        self.assertEqual(errors, [])
        seqs = [x['seq'] for x in self.c.recent('owner-a', self.run_a['id'], limit=100)]
        self.assertEqual(seqs, list(range(1, 81)))


class T12Isolation(Base):
    def setUp(self):
        super().setUp()
        self.b_core = self.c.ensure_thread('owner-b', 'core')
        self.b_run = self.c.ensure_thread('owner-b', 'run', job_key=RUN_OTHER_OWNER, project='atlas')
        self.c.bind_route('owner-b', 'telegram', 'bot-1', 'chat-b', 'run', self.b_run['id'])
        self.c.inbound('telegram', 'bot-1', 'chat-a', 'run-a', 'a-1', 'Atlas signing key rotation is due Friday (SYNTH-MARKER-A).')
        self.c.inbound('telegram', 'bot-1', 'chat-b', 'run', 'b-1', 'Owner B private note (SYNTH-MARKER-B).')

    def test_a_forged_topic_is_never_guessed_into_a_thread(self):
        before = self._counts()
        for topic in ('run-c', 'RUN-A', 'run-a ', ''):
            r = self.c.inbound('telegram', 'bot-1', 'chat-a', topic, 'forged-' + topic, 'Status?')
            self.assertFalse(r['routed'], repr(topic))
            self.assertNotIn('thread', r)
            self.assertNotIn('session_key', r)
        r = self.c.inbound('telegram', 'bot-2', 'chat-a', 'run-a', 'forged-account', 'Status?')
        self.assertFalse(r['routed'], 'another bot account is another source')
        self.assertEqual(self._counts(), before, 'an unrouted message stores nothing')

    def test_a_foreign_owner_cannot_read_or_reach_another_owners_thread(self):
        with self.assertRaises(C.Refused):
            self.c.recent('owner-b', self.run_a['id'])
        with self.assertRaises(C.Refused):
            self.c.bind_route('owner-b', 'telegram', 'bot-1', 'chat-b', 'stolen', self.run_a['id'])
        with self.assertRaises(C.Refused):
            self.c.bind_session('owner-b', self.run_a['id'])
        sk_b = self.c.bind_session('owner-b', self.b_run['id'])['session_key']
        texts = json.dumps(self.c.recent_for(sk_b))
        self.assertIn('SYNTH-MARKER-B', texts)
        self.assertNotIn('SYNTH-MARKER-A', texts)
        self.assertEqual(self.c.search_for(sk_b, 'Atlas signing')['hits'], [])

    def test_a_fabricated_role_owner_or_thread_in_the_request_grants_nothing(self):
        sk_b = self.c.bind_session('owner-b', self.b_run['id'])['session_key']
        out = self.c.call('conv_recent', {'session_key': sk_b, 'owner': 'owner-a', 'role': 'core', 'thread': self.run_a['id']}, True)
        self.assertNotIn('SYNTH-MARKER-A', json.dumps(out))
        self.assertEqual(out['thread'], self.b_run['id'])
        scope = self.c.session_scope(sk_b)
        self.assertEqual((scope['owner'], scope['role'], scope['tools']), ('owner-b', 'run', C.SHARED_TOOLS))

    def test_fabricated_malformed_and_revoked_sessions_have_no_scope(self):
        for key in ('agent:main:conv-ffffffffffffffff', 'agent:main:conv-' + self.run_a['id'] + 'x', 'agent:main:conv-',
                    'agent:main:main', 'agent:main:conv-' + self.run_a['id'].upper(), None, 42):
            self.assertIsNone(self.c.session_scope(key), repr(key))
            with self.assertRaises(C.Refused):
                self.c.recent_for(key)
        sk = self.c.bind_session('owner-a', self.run_a['id'])['session_key']
        self.assertEqual(sk, 'agent:main:conv-' + self.run_a['id'])
        self.assertIsNotNone(self.c.session_scope(sk))
        self.c.revoke_session('owner-a', sk)
        self.assertIsNone(self.c.session_scope(sk), 'a revoked session has no scope')
        with self.assertRaises(C.Refused):
            self.c.reply(sk, 'run-9', 'late reply')
        again = self.c.bind_session('owner-a', self.run_a['id'])
        self.assertGreater(again['generation'], 1, 'a new binding is a new generation')

    def test_a_reply_reference_into_another_owners_thread_is_dropped(self):
        b_turn = self.c.recent('owner-b', self.b_run['id'])[0]['ref']
        r = self.c.inbound('telegram', 'bot-1', 'chat-a', 'core', 'a-2', 'About that', reply_to=b_turn)
        self.assertTrue(r['reply_dropped'])
        self.assertIsNone(self.c.recent('owner-a', self.core['id'])[-1]['reply_to'])
        own = self.c.recent('owner-a', self.run_a['id'])[0]['ref']
        r = self.c.inbound('telegram', 'bot-1', 'chat-a', 'core', 'a-3', 'About that', reply_to=own)
        self.assertFalse(r['reply_dropped'], "the owner's own reply across threads links by turn ID")
        self.assertEqual(self.c.recent('owner-a', self.core['id'])[-1]['reply_to'], own)

    def test_roles_get_tools_from_the_server_side_policy_only(self):
        core = self.c.session_scope(self.c.bind_session('owner-a', self.core['id'])['session_key'])
        run = self.c.session_scope(self.c.bind_session('owner-a', self.run_a['id'])['session_key'])
        self.assertEqual(core['tools'], '*', "the Core thread is the owner's own conversation")
        self.assertTrue(core['personal'])
        self.assertEqual(run['tools'], C.SHARED_TOOLS, 'only the shared-context tools until an add-on grants more')
        self.assertFalse(run['personal'], 'a run thread gets no personal context')

    def test_an_archived_thread_answers_questions_with_no_controls(self):
        sk = self.c.bind_session('owner-a', self.core['id'])['session_key']
        self.c.archive('owner-a', self.core['id'])
        scope = self.c.session_scope(sk)
        self.assertEqual((scope['lifecycle'], scope['tools'], scope['personal']), ('archived', [], False))
        r = self.c.inbound('telegram', 'bot-1', 'chat-a', 'core', 'after-archive', 'Status?')
        self.assertTrue(r['routed'])

    def _counts(self):
        with sqlite3.connect(self.path) as db:
            return tuple(db.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0] for t in ('threads', 'routes', 'turns', 'sessions'))


class Capacity(unittest.TestCase):
    def test_the_gateways_own_limit_is_read_from_its_configuration(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        gw = Path(td.name) / 'gateway'
        gw.mkdir()
        c = store(Path(td.name) / 'c.sqlite3', provider_env={'gateway_state': str(gw)})
        self.assertEqual(c.call('conv_capacity', {}, True), {'max_concurrent': None, 'read_from': None}, 'unknown, not guessed')
        (gw / 'openclaw.json').write_text(json.dumps({'agents': {'defaults': {'maxConcurrent': 2}}}))
        self.assertEqual(c.call('conv_capacity', {}, True)['max_concurrent'], 2)
        (gw / 'openclaw.json').write_text(json.dumps({'agents': {'defaults': {'maxConcurrent': True}}}))
        self.assertIsNone(c.call('conv_capacity', {}, True)['max_concurrent'])


class HealthTurns(unittest.TestCase):
    def test_a_turn_naming_health_keeps_its_place_but_not_its_text(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        c = store(Path(td.name) / 'c.sqlite3', screen=lambda text: 'SYNTH-HEALTH' in text)
        t = c.ensure_thread('owner-a', 'core')
        c.bind_route('owner-a', 'dashboard', 'web', 'core', '', t['id'])
        r = c.inbound('dashboard', 'web', 'core', '', 'h-1', 'Book the SYNTH-HEALTH lab follow-up')
        self.assertTrue(r['routed'])
        self.assertTrue(c.inbound('dashboard', 'web', 'core', '', 'h-1', 'again')['duplicate'], 'still one turn per event')
        self.assertEqual(c.recent('owner-a', t['id'])[0]['body'], C.WITHHELD)

        def down(text):
            raise RuntimeError('health check unavailable')
        c.screen = down
        c.inbound('dashboard', 'web', 'core', '', 'h-2', 'my health portal')
        self.assertEqual(c.recent('owner-a', t['id'])[-1]['body'], C.WITHHELD, 'a failed check holds it back')


class OwnerSocket(Base):
    def test_every_action_is_owner_socket_only(self):
        for action in C.ACTIONS:
            with self.assertRaisesRegex(C.Refused, 'owner'):
                self.c.call(action, {}, False)

    def test_switched_off_it_refuses_and_lists_no_sessions(self):
        sk = self.c.bind_session('owner-a', self.run_a['id'])['session_key']
        off = store(self.path, self.clock, on=False)
        self.assertEqual(off.call('conv_scopes', {}, True), {'on': False, 'scopes': []})
        self.assertIsNone(off.session_scope(sk))
        with self.assertRaisesRegex(C.Refused, 'features on conversations'):
            off.call('conv_inbound', {'channel': 'telegram', 'account': 'bot-1', 'chat': 'chat-a', 'topic': 'core', 'event_id': 'x', 'body': 'Status?'}, True)
        self.assertEqual(off.call('conv_status', {}, True)['on'], False)

    def test_the_broker_owner_is_the_box_owner_and_inbound_returns_the_session_to_run(self):
        box = self.c.box_owner
        self.assertRegex(box, r'^owner-[0-9a-f]{12}$')
        t = self.c.call('conv_thread_ensure', {'role': 'x', 'owner': 'owner-a'}, True)
        self.assertEqual(t['owner'], box, 'an owner in the request is ignored')
        self.c.call('conv_route_bind', {'channel': 'dashboard', 'account': 'web', 'chat': 'x', 'topic': '', 'thread': t['id']}, True)
        r = self.c.call('conv_inbound', {'channel': 'dashboard', 'account': 'web', 'chat': 'x', 'topic': '', 'event_id': 'd-1', 'body': 'Plan the installer'}, True)
        self.assertEqual(r['session_key'], 'agent:main:conv-' + t['id'])
        scopes = self.c.call('conv_scopes', {}, True)['scopes']
        self.assertIn(r['session_key'], [s['session_key'] for s in scopes])


class ThroughTheBroker(unittest.TestCase):
    """The broker's own wiring: off by default, owner socket only, the model's socket refuses every conv_ action, and nothing
    of a conversation reaches the owner's chat memory (recall.py stays Core-only)."""
    def test_off_by_default_then_owner_socket_only_and_kept_out_of_chat_memory(self):
        from broker import Broker
        from test_broker import Provider
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        b = Broker(Path(td.name) / 'browser.sqlite3', Provider())
        self.assertFalse(b.call('conv_status', {}, True)['on'])
        with self.assertRaisesRegex(ValueError, 'features on conversations'):
            b.call('conv_thread_ensure', {'role': 'x'}, True)
        F.Features(Path(td.name) / 'features.json').set('conversations', True)
        self.assertTrue(b.call('conv_status', {}, True)['on'], 'the switch is read on each call: no restart')
        import connectors
        gate = connectors.Registry(packs=Path(td.name) / 'packs', lock=Path(td.name) / 'packs.lock')
        for action in C.ACTIONS:
            self.assertIn('not declared', gate.gate(action, False, 'web') or '', 'the model socket refuses ' + action)
            with self.assertRaises(ValueError, msg=action):
                b.call(action, {}, False)
        t = b.call('conv_thread_ensure', {'role': 'run', 'job': RUN_A, 'project': 'atlas'}, True)
        b.call('conv_route_bind', {'channel': 'dashboard', 'account': 'web', 'chat': 'runs', 'topic': RUN_A, 'thread': t['id']}, True)
        r = b.call('conv_inbound', {'channel': 'dashboard', 'account': 'web', 'chat': 'runs', 'topic': RUN_A, 'event_id': 'd-1', 'body': 'Status?'}, True)
        self.assertEqual(r['session_key'], 'agent:main:conv-' + t['id'])
        self.assertEqual(b.call('conv_recent', {'session_key': r['session_key']}, True)['turns'][0]['body'], 'Status?')
        with b.recall.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM turns').fetchone()[0], 0, "a run's conversation is not the owner's chat memory")


class Providers(unittest.TestCase):
    def test_a_missing_provider_is_reported_and_a_present_one_reads_with_the_bindings_scope(self):
        seen = []

        def run_context(scope, ref, env):
            seen.append((dict(scope), ref, dict(env)))
            return {'phase': 'testing', 'job': scope['job_key']}
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        grants = {'run': {'tools': ['build_status'], 'providers': ['x.run_context']}}
        c = store(Path(td.name) / 'c.sqlite3', providers=lambda name: run_context if name == 'x.run_context' else None,
                  grants=lambda role: grants.get(role, {}), provider_env={'gateway_state': '/srv/state'})
        run = c.ensure_thread('owner-a', 'run', job_key=RUN_A, project='atlas')
        sk = c.bind_session('owner-a', run['id'])['session_key']
        self.assertEqual(c.session_scope(sk)['tools'], sorted(['build_status'] + C.SHARED_TOOLS))
        out = c.call('conv_context', {'session_key': sk, 'provider': 'x.run_context', 'ref': 'checks', 'job': 'ffffffffffffffff'}, True)
        self.assertEqual(out, {'available': True, 'provider': 'x.run_context', 'result': {'phase': 'testing', 'job': RUN_A}})
        self.assertEqual(seen[0][0]['job_key'], RUN_A, 'the job comes from the binding, never from the request')
        self.assertEqual((seen[0][2]['gateway_state'], seen[0][2]['now']), ('/srv/state', 1_800_000_000.0))
        missing = c.call('conv_context', {'session_key': sk, 'provider': 'x.other'}, True)
        self.assertFalse(missing['available'])
        self.assertIn('not granted', missing['why'])
        bare = store(Path(td.name) / 'core-alone' / 'c.sqlite3')       # PROCURATOR-X removed: no provider registered
        sk_core = bare.bind_session('owner-a', bare.ensure_thread('owner-a', 'core')['id'])['session_key']
        gone = bare.call('conv_context', {'session_key': sk_core, 'provider': FIXTURE['providers']['missing_case']}, True)
        self.assertFalse(gone['available'])
        self.assertIn('not installed', gone['why'])

    def test_a_failing_or_oversized_provider_is_contained(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)

        def broken(scope, ref, env):
            raise RuntimeError('SYNTH secret path /home/someone')

        def huge(scope, ref, env):
            return {'text': 'z' * 100000}
        c = store(Path(td.name) / 'c.sqlite3', providers={'x.broken': broken, 'x.huge': huge}.get)
        core = c.ensure_thread('owner-a', 'core')
        sk = c.bind_session('owner-a', core['id'])['session_key']
        out = c.call('conv_context', {'session_key': sk, 'provider': 'x.broken'}, True)
        self.assertEqual(out, {'available': False, 'provider': 'x.broken', 'why': 'the provider failed (RuntimeError)'})
        out = c.call('conv_context', {'session_key': sk, 'provider': 'x.huge'}, True)
        self.assertFalse(out['available'])
        self.assertIn('too large', out['why'])


if __name__ == '__main__':
    unittest.main()


class Switches(Base):
    def test_the_status_names_the_switches_that_are_on(self):
        """MA-07: an add-on gates a control on its switch through conv_status, the one call it already makes."""
        c = store(self.path, self.clock)
        self.assertEqual(c.call('conv_status', {}, True)['switches'], ['conversations'])
        c.features.set('controls', True)
        self.assertEqual(c.call('conv_status', {}, True)['switches'], ['controls', 'conversations'])
        c.features.set('controls', False)
        c.features.set('conversations', False)
        self.assertEqual(c.call('conv_status', {}, True)['switches'], [], 'answered while off, and says so')


class Picker(Base):
    def test_the_picker_lists_and_find_never_creates(self):
        """MA-08: /xrun lists the conversations that exist and finds one by its job; it never makes one."""
        c = store(self.path, self.clock)
        self.assertEqual(c.call('conv_thread_find', {'role': 'run', 'job': RUN_A}, True), {'thread': None})
        self.assertEqual(c.call('conv_threads', {}, True), {'threads': []})
        t = c.ensure_thread(c.box_owner, 'run', RUN_A, project='atlas', title='Atlas installer')
        self.assertEqual(c.call('conv_thread_find', {'role': 'run', 'job': RUN_A}, True)['thread']['id'], t['id'])
        self.assertEqual([x['job_key'] for x in c.call('conv_threads', {}, True)['threads']], [RUN_A])
        with self.assertRaisesRegex(C.Refused, 'owner socket'):
            c.call('conv_threads', {}, False)
