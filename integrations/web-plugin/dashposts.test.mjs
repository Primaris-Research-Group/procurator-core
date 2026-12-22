// v0.4.0 (MA-05, end to end): messages the owner writes on the dashboard. The real plugin loop (conversations.mjs servePosts)
// against the real broker store (conversations.py) on a scratch database; only the model is a stand-in. Two tabs post the
// same words to two runs; the slower answer arrives after the faster one; each lands in its own conversation, each turn ran
// in its own session, a second click is one message, a failed turn says so, and with conversations off nothing runs.
// Synthetic records only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {registerConversations, ConvScopes} from './conversations.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
// The broker's owner socket, plus the two calls the dashboard makes in the broker's own process (post, view).
const BRIDGE = `
import json, sys
sys.path.insert(0, sys.argv[1])
import conversations as C, features as F
req = json.load(sys.stdin)
feats = F.Features(req['dir'] + '/features.json')
conv = C.Conversations(req['dir'] + '/conversations.sqlite3', installation='inst-e2e', features=feats)
try:
    a, args = req['action'], req['args']
    if a == 'dash_post':
        out = conv.post(conv.box_owner, args['thread'], args['text'], args['request_id'])
    elif a == 'dash_view':
        out = conv.dash_view(conv.box_owner, args['thread'], args.get('after', 0))
    else:
        out = conv.call(a, args, req['privileged'])
    print(json.dumps({'ok': True, 'result': out}))
except ValueError as e:
    print(json.dumps({'ok': False, 'error': str(e)}))
`;

function broker(dir) {
  const calls = [];
  const call = async (action, args = {}, privileged = false) => {
    calls.push(action);
    const r = spawnSync('python3', ['-c', BRIDGE, WEB], {input: JSON.stringify({dir, action, args, privileged: !!privileged}), encoding: 'utf8'});
    if (r.status !== 0) throw new Error('bridge: ' + r.stderr.slice(-400));
    const out = JSON.parse(r.stdout);
    if (!out.ok) throw new Error(out.error);
    return out.result;
  };
  return {call, calls};
}

function setup(on = true) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dash-posts-'));
  fs.writeFileSync(path.join(dir, 'features.json'), JSON.stringify({version: 1, on: on ? {conversations: true} : {}}));
  return {dir, ...broker(dir)};
}

const api = () => ({on: () => {}, registerTool: () => {}, registerCommand: () => {}});
const settle = async (call, thread, n, ms = 8000) => {
  const end = Date.now() + ms;
  for (;;) {
    const v = await call('dash_view', {thread});
    if (v.posts.filter(p => p.state !== 'queued').length >= n || Date.now() > end) return v;
    await new Promise(r => setTimeout(r, 50));
  }
};

test('two tabs, two runs: each answer lands in its own conversation, from its own session', async () => {
  const {call} = setup();
  const a = await call('conv_thread_ensure', {role: 'run', job: 'a1b2c3d4e5f60718', project: 'atlas', title: 'Atlas installer'}, true);
  const b = await call('conv_thread_ensure', {role: 'run', job: 'b1b2c3d4e5f60718', project: 'atlas', title: 'Atlas installer, second run'}, true);
  const ran = [];
  const gateway = async (method, params) => {
    assert.equal(method, 'agent');
    ran.push(params.sessionKey);
    const thread = params.sessionKey.slice(-16);
    if (thread === a.id) await new Promise(r => setTimeout(r, 300));       // run A answers after run B
    return {runId: 'run-' + thread.slice(0, 6), status: 'ok', payloads: [{text: 'Answer from the session of ' + thread}]};
  };
  const reg = registerConversations(api(), call, {scopes: new ConvScopes(call), setTimer: () => null, gateway, registry: {}, turnGate: {run: (_t, fn) => fn()}});
  await call('dash_post', {thread: a.id, text: 'Status?', request_id: 'tab-a-00000001'});
  await call('dash_post', {thread: b.id, text: 'Status?', request_id: 'tab-b-00000001'});
  const again = await call('dash_post', {thread: a.id, text: 'Status?', request_id: 'tab-a-00000001'});   // a second click
  assert.equal(again.duplicate, true);
  let rounds = 0;
  await reg.servePosts(() => rounds++ >= 1);
  const va = await settle(call, a.id, 1), vb = await settle(call, b.id, 1);
  assert.deepEqual(va.turns.map(t => [t.speaker, t.body]), [['owner', 'Status?'], ['agent', 'Answer from the session of ' + a.id]]);
  assert.deepEqual(vb.turns.map(t => [t.speaker, t.body]), [['owner', 'Status?'], ['agent', 'Answer from the session of ' + b.id]]);
  assert.deepEqual([va.posts[0].state, va.posts[0].answer_seq, vb.posts[0].state], ['answered', 2, 'answered']);
  assert.deepEqual(ran.sort(), ['agent:main:conv-' + a.id, 'agent:main:conv-' + b.id].sort(), 'one turn each, in its own session');
  assert.equal(va.turns[1].event_id, 'run:run-' + a.id.slice(0, 6), 'stored under the run id, so the agent_end hook stores it once too');
});

test('a turn that fails is marked failed with its reason, and nothing is resent', async () => {
  const {call, calls} = setup();
  const x = await call('conv_thread_ensure', {role: 'x', title: 'PROCURATOR-X'}, true);
  let turns = 0;
  const gateway = async () => { turns++; throw new Error('the model provider is out of quota'); };
  const reg = registerConversations(api(), call, {scopes: new ConvScopes(call), setTimer: () => null, gateway, registry: {}, turnGate: {run: (_t, fn) => fn()}});
  await call('dash_post', {thread: x.id, text: 'What changed since Friday?', request_id: 'req-fail-0001'});
  let rounds = 0;
  await reg.servePosts(() => rounds++ >= 1);
  const v = await settle(call, x.id, 1);
  assert.equal(v.posts[0].state, 'failed');
  assert.match(v.posts[0].note, /out of quota/);
  assert.equal(v.turns.length, 1, 'no answer turn is made up');
  rounds = 0;
  await reg.servePosts(() => rounds++ >= 1 || calls.filter(c => c === 'conv_posts_wait').length >= 2);
  assert.equal(turns, 1, 'a failed message is not run again');
});

test('with conversations off the loop runs nothing and waits before looking again', async () => {
  const {call} = setup(false);
  const pauses = [];
  let ran = 0;
  const reg = registerConversations(api(), call, {scopes: new ConvScopes(call), setTimer: () => null, registry: {},
    gateway: async () => { ran++; return {}; }, pause: async ms => { pauses.push(ms); }});
  await reg.servePosts(() => pauses.length >= 2);
  assert.equal(ran, 0);
  assert.deepEqual(pauses, [30000, 30000]);
});

test('a post with no conversation session is refused before any turn', async () => {
  let ran = 0;
  const done = [];
  const call = async (action, args) => { if (action === 'conv_post_done') done.push(args); return {}; };
  const reg = registerConversations(api(), call, {scopes: new ConvScopes(call), setTimer: () => null, registry: {},
    gateway: async () => { ran++; return {}; }, turnGate: {run: (_t, fn) => fn()}});
  await assert.rejects(reg.answerPost({request_id: 'req-bad-00001', session_key: 'agent:main:main', body: 'hi', seq: 1, thread: 'x'}), /no conversation/);
  await assert.rejects(reg.answerPost({request_id: 'req-bad-00002', session_key: 'agent:main:conv-0123456789abcdef', body: '  ', seq: 1}), /no conversation/);
  assert.equal(ran, 0);
});

test('the gateway starts the loop once, and only when asked', async () => {
  const registry = {};
  let waits = 0;
  const call = async action => { if (action === 'conv_posts_wait') { waits++; throw new Error('off'); } return {}; };
  const pause = () => new Promise(() => {});        // park the loop after its first look
  registerConversations(api(), call, {scopes: new ConvScopes(call), setTimer: () => null, registry, gateway: async () => ({}), posts: true, pause});
  registerConversations(api(), call, {scopes: new ConvScopes(call), setTimer: () => null, registry, gateway: async () => ({}), posts: true, pause});
  registerConversations(api(), call, {scopes: new ConvScopes(call), setTimer: () => null, registry: {}, gateway: async () => ({}), pause});
  await new Promise(r => setTimeout(r, 20));
  assert.equal(waits, 1);
});
