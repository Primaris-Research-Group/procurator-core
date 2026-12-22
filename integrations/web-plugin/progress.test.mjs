// v0.4.0 (MA-06): the progress-email tools. The asking conversation comes from the gateway's context, never the model's
// arguments; X and the runs get them through their role (broker conversations.py), and a handoff drafts nothing.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerConversations, ConvScopes, progressTools} from './conversations.mjs';

function setup() {
  const calls = [], tools = [];
  const call = async (action, args) => { calls.push({action, args}); return {ok: true}; };
  const api = {on: () => {}, registerTool: (t, o) => tools.push([t, o]), registerCommand: () => {}};
  registerConversations(api, call, {scopes: new ConvScopes(call), setTimer: () => null, registry: {}});
  const tool = (name, ctx) => tools.find(([, o]) => o?.name === name)[0](ctx);
  return {calls, tool};
}

test('both tools are registered under their own names', () => {
  const {tool} = setup();
  assert.deepEqual(progressTools, ['progress_update_prepare', 'progress_update_handoff']);
  for (const n of progressTools) assert.equal(tool(n, {}).name, n);
});

test('prepare: the conversation is the gateway\'s, whatever the model passes', async () => {
  const {calls, tool} = setup();
  await tool('progress_update_prepare', {sessionKey: 'agent:main:main'}).execute('t1', {jobs: ['a1b2c3d4e5f60718'], recipient: 'Jordan', session: 'agent:main:conv-ffffffffffffffff', chat: false});
  assert.deepEqual(calls.at(-1), {action: 'progress_prepare', args: {jobs: ['a1b2c3d4e5f60718'], project: undefined, recipient: 'Jordan', since: undefined,
    session: 'agent:main:main', chat: true}});
  await tool('progress_update_prepare', {sessionKey: 'agent:main:conv-0123456789abcdef'}).execute('t2', {chat: true});
  assert.equal(calls.at(-1).args.session, 'agent:main:conv-0123456789abcdef');
  assert.equal(calls.at(-1).args.chat, false, 'a conversation session is never the owner chat');
});

test('handoff: from a run, to the chat; nothing else is called', async () => {
  const {calls, tool} = setup();
  await tool('progress_update_handoff', {sessionKey: 'agent:main:conv-0123456789abcdef'}).execute('t1', {recipient: 'Jordan', note: 'where it stands'});
  assert.deepEqual(calls.map(c => c.action).filter(a => a.startsWith('progress_') || a.startsWith('mail')), ['progress_handoff']);
  assert.equal(calls.at(-1).args.session, 'agent:main:conv-0123456789abcdef');
});

test('a refusal comes back as the tool\'s error, never as success', async () => {
  const tools = [];
  const call = async action => { if (action.startsWith('progress_')) throw new Error('Progress drafts are off on this server.'); return {}; };
  registerConversations({on: () => {}, registerTool: (t, o) => tools.push([t, o]), registerCommand: () => {}}, call, {scopes: new ConvScopes(call), setTimer: () => null, registry: {}});
  const r = await tools.find(([, o]) => o?.name === 'progress_update_prepare')[0]({sessionKey: 'agent:main:main'}).execute('t', {});
  assert.equal(r.isError, true);
  assert.match(r.content[0].text, /off on this server/);
});
