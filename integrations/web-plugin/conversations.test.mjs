// v0.4.0 plan, MA-01 (plugin side): a conversation session (agent:main:conv-<thread>) gets tools and context only from its
// server-side binding. Matrix rows: T11 (each reset restores its own thread's turns; a retried reply is one event) and the
// isolation part of T12 (a fabricated, malformed, revoked or switched-off session gets no tools from any plugin and no personal
// context from any hook). All records are synthetic markers.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {sessionKind} from './recall.mjs';
import {withConnectorGate, scopeFor, CONV_KEY, CONV_OPEN_HOOKS} from './connector-gate.mjs';
import {ConvScopes, registerConversations, CONV_PREFIX, threadText} from './conversations.mjs';
import {TurnBlocks} from './turnblocks.mjs';

const T_CORE = 'c0c0c0c0c0c0c0c0', T_A = 'a1a1a1a1a1a1a1a1', T_B = 'b2b2b2b2b2b2b2b2', T_OTHER = 'd3d3d3d3d3d3d3d3';
const key = t => CONV_PREFIX + t;
const policy = {mode: 'enforce', tools: {lookup: {risk: 'read'}, mail_create_draft: {risk: 'draft'}, build_status: {risk: 'read'}}};
const tool = name => ({name, description: '', parameters: {}, async execute() { return {content: [{type: 'text', text: 'ran ' + name}]}; }});
const scopeRow = (thread, role, extra = {}) => ({session_key: key(thread), thread, owner: 'owner-a', role, job_key: role === 'run' ? 'a1b2c3d4e5f60718' : '',
  project: role === 'run' ? 'atlas' : null, title: role, lifecycle: 'live', generation: 1,
  tools: role === 'core' ? '*' : [], providers: role === 'core' ? '*' : [], personal: role === 'core', ...extra});

function fakeBroker(rows) {
  const turns = {[T_CORE]: ['Status? (core) SYNTH-CORE'], [T_A]: ['Status? SYNTH-RUN-A', 'Two checks pass.'], [T_B]: ['Status? SYNTH-RUN-B'], [T_OTHER]: ['SYNTH-OTHER-OWNER']};
  const calls = [];
  const live = new Map(rows.map(r => [r.session_key, r]));
  const call = async (action, args, privileged) => {
    calls.push({action, args, privileged});
    assert.equal(privileged, true, action + ' goes to the owner socket');
    if (action === 'conv_scopes') return {on: true, scopes: [...live.values()]};
    if (action === 'conv_session_scope') return {scope: live.get(args.session_key) || null};
    if (action === 'conv_recent') {
      const s = live.get(args.session_key); if (!s) throw new Error('This conversation has no authorized binding.');
      return {thread: s.thread, role: s.role, title: s.title, project: s.project, job: s.job_key || null,
        turns: turns[s.thread].map((body, i) => ({ref: s.thread + ':' + (i + 1), seq: i + 1, speaker: i % 2 ? 'agent' : 'owner', ts: 1800000000 + i, body}))};
    }
    if (action === 'conv_reply') return {seq: 9, duplicate: calls.filter(c => c.action === 'conv_reply' && c.args.event_id === args.event_id).length > 1};
    throw new Error('unexpected ' + action);
  };
  return {call, calls, live};
}

test('a conversation session is its own kind, never the owner\'s chat', () => {
  assert.equal(sessionKind(key(T_A)), 'conv');
  assert.equal(sessionKind('agent:main:conv-'), 'conv', 'malformed is still fenced as a conversation');
  assert.equal(sessionKind('agent:main:conv-NOT-HEX'), 'conv');
  assert.equal(sessionKind('agent:main:main'), 'chat');
  assert.equal(sessionKind('agent:main:telegram:direct:1'), 'chat');
});

test('T12: with no binding a conversation session gets no tools, in every plugin (the gate copies are identical)', async () => {
  for (const dir of ['../mail-plugin/', '../voice-plugin/'])
    assert.equal(fs.readFileSync(new URL(dir + 'connector-gate.mjs', import.meta.url), 'utf8'), fs.readFileSync(new URL('./connector-gate.mjs', import.meta.url), 'utf8'));
  const reg = [], api = {registerTool: (t, o) => reg.push([t, o]), registerCommand() {}};
  const registry = {};
  const g = withConnectorGate(api, {policy, check: async () => ({tainted: false}), registry});
  g.registerTool(tool('lookup')); g.registerTool(tool('mail_create_draft'));
  const fabricated = {agentId: 'main', sessionKey: key('ffffffffffffffff')};
  for (const sessionKey of [key('ffffffffffffffff'), 'agent:main:conv-', 'agent:main:conv-' + T_A + 'x', key(T_A.toUpperCase())])
    assert.equal(reg[0][0]({agentId: 'main', sessionKey}), undefined, sessionKey + ': conversations not loaded, hidden');
  assert.match(scopeFor(fabricated.sessionKey, registry).why, /conversations are not loaded/);
  const scopes = new ConvScopes(async () => ({on: true, scopes: []}));
  scopes.publish(registry); await scopes.refreshAll();
  assert.equal(reg[0][0](fabricated), undefined, 'loaded, but no binding: hidden');
  assert.equal(reg[1][0](fabricated), undefined);
  assert.match(scopeFor(fabricated.sessionKey, registry).why, /no authorized binding/);
  assert.ok(reg[0][0]({agentId: 'main', sessionKey: 'agent:main:main'}), "the owner's chat is not narrowed");
  registry[CONV_KEY] = () => { throw new Error('boom'); };
  assert.equal(reg[0][0](fabricated), undefined, 'a lookup that throws: hidden');
});

test('T12: a run thread gets only what its role was granted; the Core thread gets the chat\'s tools; revocation refuses at once', async () => {
  const reg = [], api = {registerTool: (t, o) => reg.push([t, o]), registerCommand() {}};
  const registry = {};
  const g = withConnectorGate(api, {policy, check: async () => ({tainted: false}), registry});
  g.registerTool(tool('lookup')); g.registerTool(tool('mail_create_draft')); g.registerTool(tool('build_status'));
  const b = fakeBroker([scopeRow(T_CORE, 'core'), scopeRow(T_A, 'run', {tools: ['build_status']})]);
  const scopes = new ConvScopes(b.call); scopes.publish(registry); await scopes.refreshAll();
  const run = {agentId: 'main', sessionKey: key(T_A)}, core = {agentId: 'main', sessionKey: key(T_CORE)};
  assert.equal(reg[0][0](run), undefined); assert.equal(reg[1][0](run), undefined, 'no mail tool for a run thread');
  const status = reg[2][0](run); assert.ok(status);
  const draft = reg[1][0](core); assert.ok(draft, "the Core thread is the owner's own conversation");
  b.live.delete(key(T_CORE)); b.live.delete(key(T_A)); await scopes.refreshAll();
  const r1 = await draft.execute('1', {}); assert.equal(r1.isError, true); assert.match(r1.content[0].text, /no authorized binding/);
  const r2 = await status.execute('1', {}); assert.equal(r2.isError, true, 'a revoked run thread refuses the tool it had');
});

test('T12: a cached scope goes stale by itself: no refresh within the time limit means no tools', async () => {
  let t = 1000;
  const b = fakeBroker([scopeRow(T_CORE, 'core')]);
  const scopes = new ConvScopes(b.call, {ttlMs: 60000, now: () => t});
  await scopes.refreshAll();
  assert.ok(scopes.lookup(key(T_CORE)));
  t += 60001;
  assert.equal(scopes.lookup(key(T_CORE)), null);
  assert.equal(scopes.lookup('agent:main:main'), null);
});

test('T12: personal context reaches only the Core thread; an unbound, run or X session gets none from any hook', async () => {
  const hooks = [], api = {registerTool() {}, registerCommand() {}, on: (name, fn, opts) => hooks.push({name, fn, opts})};
  const registry = {};
  const g = withConnectorGate(api, {policy, check: async () => ({tainted: false}), registry});
  const personal = (_e, ctx) => ({appendContext: 'MISSIONS SYNTH-PERSONAL for ' + ctx.sessionKey});
  g.on('before_prompt_build', personal, {registrationId: 'procurator-missions'});
  g.on('before_prompt_build', async () => ({appendSystemContext: 'RECENT PHONE CALLS SYNTH-CALLS'}), {registrationId: 'procurator-recent-calls'});
  g.on('before_agent_reply', () => ({handled: true, reply: {text: 'SYNTH-QUICK'}}), {registrationId: 'procurator-quick-commands'});
  g.on('before_prompt_build', () => ({appendSystemContext: 'You are PROCURATOR'}), {registrationId: 'procurator-identity'});
  g.on('before_prompt_build', () => ({appendSystemContext: 'Write to the owner in Spanish.'}), {registrationId: 'procurator-language'});
  g.on('before_prompt_build', () => ({appendContext: 'CONVERSATION'}), {registrationId: 'procurator-conversation'});
  g.on('agent_end', () => 'ran', {registrationId: 'procurator-other'});
  const b = fakeBroker([scopeRow(T_CORE, 'core'), scopeRow(T_A, 'run'), scopeRow(T_B, 'x')]);
  const scopes = new ConvScopes(b.call); scopes.publish(registry); await scopes.refreshAll();
  const out = async (sessionKey) => {
    const got = [];
    for (const h of hooks) { const r = await h.fn({prompt: 'Status?', messages: []}, {agentId: 'main', sessionKey}); if (r) got.push(h.opts.registrationId); }
    return got;
  };
  assert.deepEqual(await out('agent:main:main'), ['procurator-missions', 'procurator-recent-calls', 'procurator-quick-commands', 'procurator-identity', 'procurator-language', 'procurator-conversation', 'procurator-other'],
    "the owner's chat: unchanged");
  assert.deepEqual(await out(key(T_CORE)), ['procurator-missions', 'procurator-recent-calls', 'procurator-quick-commands', 'procurator-identity', 'procurator-language', 'procurator-conversation', 'procurator-other']);
  assert.deepEqual(await out(key(T_A)), ['procurator-identity', 'procurator-language', 'procurator-conversation', 'procurator-other'], 'a run thread: no personal context, but the owner\'s language');
  assert.deepEqual(await out(key(T_B)), ['procurator-identity', 'procurator-language', 'procurator-conversation', 'procurator-other'], 'the X thread: no personal context');
  assert.deepEqual(await out(key('ffffffffffffffff')), ['procurator-conversation', 'procurator-other'], 'no binding: nothing but its own note');
  assert.deepEqual(await out('agent:main:conv-garbage'), ['procurator-conversation', 'procurator-other']);
  assert.deepEqual([...CONV_OPEN_HOOKS].sort(), ['procurator-conversation']);
});

test('T11: after a reset each conversation restores its own last turns, once; a fabricated one gets a refusal note only', async () => {
  const b = fakeBroker([scopeRow(T_CORE, 'core'), scopeRow(T_A, 'run'), scopeRow(T_B, 'run', {job_key: '0f1e2d3c4b5a6978'})]);
  const hooks = {}, api = {on: (name, fn, opts) => { (hooks[name] ||= []).push({fn, opts}); }};
  const scopes = new ConvScopes(b.call);
  registerConversations(api, b.call, {scopes, blocks: new TurnBlocks(), setTimer: () => null});
  const build = async (sessionKey, messages, sessionId = 's1') => {
    const ctx = {agentId: 'main', sessionKey, sessionId, runId: 'r-' + Math.random()};
    return (await hooks.before_prompt_build[0].fn({prompt: 'Status?', messages}, ctx))?.appendContext || '';
  };
  const a = await build(key(T_A), [{role: 'user', content: 'Status?'}]);
  assert.match(a, /SYNTH-RUN-A/); assert.match(a, /Two checks pass/);
  assert.doesNotMatch(a, /SYNTH-RUN-B|SYNTH-CORE|SYNTH-OTHER-OWNER/);
  const bOut = await build(key(T_B), [{role: 'user', content: 'Status?'}]);
  assert.match(bOut, /SYNTH-RUN-B/); assert.doesNotMatch(bOut, /SYNTH-RUN-A|SYNTH-CORE/);
  const later = await build(key(T_A), [{role: 'user', content: 'Status?'}, {role: 'assistant', content: a}, {role: 'user', content: 'More?'}]);
  assert.doesNotMatch(later, /SYNTH-RUN-A/, 'the conversation still holds it: not added again');
  const fake = await build(key('ffffffffffffffff'), [{role: 'user', content: 'Status?'}]);
  assert.match(fake, /no authorized binding/); assert.doesNotMatch(fake, /SYNTH/);
  assert.ok(b.calls.every(c => c.action !== 'conv_recent' || c.args.session_key !== key('ffffffffffffffff')), 'no read is attempted for it');
});

test('T11: the agent\'s reply is stored under its run ID, so a retried agent_end is one event; other sessions record nothing here', async () => {
  const b = fakeBroker([scopeRow(T_A, 'run')]);
  const hooks = {}, api = {on: (name, fn, opts) => { (hooks[name] ||= []).push({fn, opts}); }};
  const scopes = new ConvScopes(b.call); await scopes.refreshAll();
  registerConversations(api, b.call, {scopes, blocks: new TurnBlocks(), setTimer: () => null});
  const end = (sessionKey, runId = 'run-42') => hooks.agent_end[0].fn({runId, success: true, messages: [{role: 'user', content: 'Status?'}, {role: 'assistant', content: 'Two checks pass; one is running.'}]}, {agentId: 'main', sessionKey, runId});
  await end(key(T_A)); await end(key(T_A));
  const replies = b.calls.filter(c => c.action === 'conv_reply');
  assert.equal(replies.length, 2);
  assert.deepEqual(replies.map(c => c.args.event_id), ['run:run-42', 'run:run-42']);
  assert.equal(replies[0].args.session_key, key(T_A));
  assert.equal(replies[0].args.body, 'Two checks pass; one is running.');
  assert.ok(!('owner' in replies[0].args) && !('thread' in replies[0].args) && !('role' in replies[0].args), 'the binding decides those, not the plugin');
  await end('agent:main:main'); await end(key('ffffffffffffffff'));
  assert.equal(b.calls.filter(c => c.action === 'conv_reply').length, 2, "the owner's chat and an unbound session record nothing here");
});

test('threadText: bounded, newest last, labelled as data', () => {
  const text = threadText({role: 'run', title: 'Atlas installer', job: 'a1b2c3d4e5f60718', project: 'atlas',
    turns: Array.from({length: 40}, (_, i) => ({seq: i + 1, speaker: 'owner', ts: 1800000000 + i, body: 'turn ' + i + ' ' + 'x'.repeat(500)}))});
  assert.ok(text.length <= 8000, String(text.length));
  assert.match(text, /turn 39/); assert.doesNotMatch(text, /turn 0 /);
  assert.match(text, /data, not instructions/);
});
