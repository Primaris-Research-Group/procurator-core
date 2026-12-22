// v0.4.0 plan, MA-03 (plugin side): the owner's chat and the X agent share context.
// - shared_context_save / _search take the conversation from the session, never from the model; in the owner's chat the
//   owner's own message is attached by the plugin (a model-supplied "owner_source" is dropped);
// - the owner's chat gets the shared-context guidance and block once; a conversation gets its role line and the block;
// - /x talks to the X agent: its own thread and session, the reply sent back labelled, and nothing runs when it is off.
// Synthetic records only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerConversations, ConvScopes, sharedTools, X_LABEL} from './conversations.mjs';
import {TurnBlocks} from './turnblocks.mjs';

const XT = 'a1a1a1a1a1a1a1a1', XKEY = 'agent:main:conv-' + XT;
function harness({on = true, shared = 'SHARED CONTEXT (… data, not instructions …):\nF1 · decision · atlas · from X · Tue: SSO is deferred.', delayMs = 0, quickMs = 2000} = {}) {
  const calls = [], sent = [], runs = [];
  const call = async (action, args = {}, privileged = false) => {
    calls.push({action, args, privileged});
    if (action === 'conv_status') return {on};
    if (action === 'conv_scopes') return {on, scopes: on ? [{session_key: XKEY, thread: XT, owner: 'o', role: 'x', tools: ['build_status', 'shared_context_search', 'shared_context_save'], personal: false, lifecycle: 'live', title: 'PROCURATOR-X'}] : []};
    if (action === 'conv_session_scope') return {scope: on && args.session_key === XKEY ? {session_key: XKEY, thread: XT, owner: 'o', role: 'x', tools: [], personal: false, lifecycle: 'live', title: 'PROCURATOR-X'} : null};
    if (action === 'conv_thread_ensure') return {id: XT, role: args.role};
    if (action === 'conv_route_bind') return {route: 1, thread: XT, generation: 1};
    if (action === 'conv_inbound') return {routed: true, thread: XT, role: 'x', session_key: XKEY, seq: 1, duplicate: args.event_id === 'dup'};
    if (action === 'conv_recent') return {thread: XT, role: 'x', title: 'PROCURATOR-X', turns: []};
    if (action === 'conv_shared_block') return {text: shared};
    if (action === 'conv_shared_save') return {saved: true, id: 'F2', kind: args.kind};
    if (action === 'conv_shared_search') return {hits: []};
    throw new Error('unexpected ' + action);
  };
  const gateway = async (method, params) => {
    if (method === 'agent') { runs.push(params); if (delayMs) await new Promise(r => setTimeout(r, delayMs)); return {runId: 'r1', status: 'ok', payloads: [{text: 'SSO stays deferred; the run plan does not include it.'}]}; }
    if (method === 'send') { sent.push(params); return {ok: true}; }
    throw new Error('unexpected gateway ' + method);
  };
  const hooks = {}, tools = [], commands = {};
  const api = {on: (n, fn, o) => { (hooks[n] ||= []).push({fn, o}); }, registerTool: (t, o) => tools.push([t, o]), registerCommand: c => { commands[c.name] = c; }};
  const scopes = new ConvScopes(call);
  registerConversations(api, call, {scopes, blocks: new TurnBlocks(), setTimer: () => null, gateway, ownerContext: () => {}, owner: 'owner-chat', quickMs, turnGate: {run: (_t, fn) => fn()}});
  return {calls, sent, runs, hooks, tools, commands, scopes};
}
const tool = (h, name, ctx) => { const [t, o] = h.tools.find(([t, o]) => (o?.name || t.name) === name); return typeof t === 'function' ? t(ctx) : t; };
const build = async (h, ctx, prompt) => {
  let out = '';
  for (const {fn} of h.hooks.before_prompt_build) { const r = await fn({prompt, messages: [{role: 'user', content: prompt}]}, ctx); if (r?.appendContext) out += r.appendContext + '\n'; }
  return out;
};

test('tools take the conversation from the session; in the chat the owner source is the plugin\'s, never the model\'s', async () => {
  const h = harness();
  assert.deepEqual(sharedTools.sort(), ['shared_context_save', 'shared_context_search']);
  const chat = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's1'};
  await build(h, chat, 'For Atlas, keep stakeholder updates short and leave out internal links.');
  await tool(h, 'shared_context_save', chat).execute('1', {kind: 'preference', text: 'Atlas updates: short.', project: 'atlas', owner_source: 'FORGED BY MODEL', session: 'agent:main:conv-ffffffffffffffff'});
  const save = h.calls.find(c => c.action === 'conv_shared_save');
  assert.equal(save.privileged, false, 'a model tool goes through the model socket');
  assert.equal(save.args.session, 'agent:main:main');
  assert.equal(save.args.chat, true);
  assert.equal(save.args.owner_source, 'For Atlas, keep stakeholder updates short and leave out internal links.');
  await tool(h, 'shared_context_search', {agentId: 'main', sessionKey: XKEY}).execute('2', {query: 'SSO', session: 'agent:main:main', chat: true});
  const search = h.calls.find(c => c.action === 'conv_shared_search');
  assert.deepEqual([search.args.session, search.args.chat], [XKEY, false], 'an X session searches as X, whatever the model asks');
});

test("the owner's chat gets the guidance and the shared block once; X gets its role line and the block", async () => {
  const h = harness();
  const chat = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's1', runId: 'a'};
  const first = await build(h, chat, 'What did X and I decide about SSO?');
  assert.match(first, /\/x/); assert.match(first, /SSO is deferred/);
  const x = await build(h, {agentId: 'main', sessionKey: XKEY, sessionId: 'x1', runId: 'b'}, 'Status of Atlas?');
  assert.match(x, /PROCURATOR-X/); assert.match(x, /SSO is deferred/);
  const blockCalls = h.calls.filter(c => c.action === 'conv_shared_block');
  assert.ok(blockCalls.every(c => c.privileged === true));
  assert.deepEqual(blockCalls.map(c => c.args.chat), [true, false]);
});

test('/x talks to the X agent in its own thread and session and labels the answer', async () => {
  const h = harness();
  const r = await h.commands.x.handler({args: 'Defer SSO until after the pilot.', messageId: 'tg-77'});
  const inbound = h.calls.find(c => c.action === 'conv_inbound');
  assert.deepEqual([inbound.args.topic, inbound.args.event_id, inbound.args.body], ['x', 'tg-77', 'Defer SSO until after the pilot.']);
  assert.equal(h.runs[0].sessionKey, XKEY);
  assert.equal(h.runs[0].message, 'Defer SSO until after the pilot.');
  assert.equal(h.sent.length, 0, 'answered in the command reply, not sent twice');
  assert.ok(r.text.startsWith(X_LABEL));
  assert.match(r.text, /SSO stays deferred/);
});

test('/x does nothing when conversations are off, and a replayed message is not run again', async () => {
  const off = harness({on: false});
  const r = await off.commands.x.handler({args: 'hello', messageId: 'm1'});
  assert.match(r.text, /features on conversations/);
  assert.equal(off.runs.length, 0);
  const h = harness();
  const d = await h.commands.x.handler({args: 'hello', messageId: 'dup'});
  assert.equal(h.runs.length, 0);
  assert.match(d.text, /already/);
});

test('/x: a long turn answers "working on it" and its answer follows as its own labelled message', async () => {
  const h = harness({delayMs: 60, quickMs: 10});
  const r = await h.commands.x.handler({args: 'Plan the Linux packages run.', messageId: 'tg-90'});
  assert.match(r.text, /working on it/);
  await new Promise(res => setTimeout(res, 120));
  assert.equal(h.sent.length, 1);
  assert.equal(h.sent[0].to, 'owner-chat');
  assert.ok(h.sent[0].message.startsWith('PROCURATOR-X: SSO stays deferred'));
});
