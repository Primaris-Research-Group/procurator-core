// 0.51.21: Stop (stop.mjs). The gateway's /stop aborts the chat's turn; this adds what it left open.
import test from 'node:test';
import assert from 'node:assert/strict';
import { registerStop, stopState, turnLine, stopText, withdrawnText, ABORT_NOTICE } from './stop.mjs';

const CHAT = 'agent:main:telegram:direct:1';
function rig({ vault = [], jobs = [], abortFails = false } = {}) {
  const hooks = {}, commands = {}, calls = [], notes = [], aborted = [], cancelled = [];
  let t = 1_800_000_000_000;
  stopState().turn = null;
  const api = { on: (name, fn) => { hooks[name] = fn; }, registerCommand: c => { commands[c.name] = c; } };
  const dw = { jobs: () => jobs, cancel: async id => { cancelled.push(id); return { already: false, job: { id, notes: [] } }; } };
  registerStop(api, { call: async (action, args, priv) => { calls.push([action, priv]); return { vault, followups: 0 }; }, dw, ownerContext: () => { },
    gateway: async (method, params) => { if (abortFails) throw new Error('runId required'); aborted.push([method, params]); },
    notify: async text => { notes.push(text); }, now: () => t });
  return { hooks, commands, calls, notes, aborted, cancelled, advance: ms => { t += ms; }, now: () => t };
}
const settle = () => new Promise(r => setTimeout(r, 5));

test('the gateway\'s notice is recognised, and nothing else is', () => {
  for (const s of ['⚙️ Agent was aborted.', 'Agent was aborted', '  ⚙ Agent was aborted. ']) assert.ok(ABORT_NOTICE.test(s), s);
  for (const s of ['The agent was aborted because of an error in the search.', 'Agent was aborted. Here is what I found', 'Done.']) assert.ok(!ABORT_NOTICE.test(s), s);
});

test('after /stop: a message of its own says what stopped and what still runs; waiting sign-ins are withdrawn and named (0.54.4)', async () => {
  const r = rig({ vault: ['Verizon'], jobs: [{ id: 'T-41', status: 'running', title: 'Compare three phone plans' }, { id: 'T-39', status: 'done', title: 'x' }] });
  r.hooks.before_prompt_build({}, { agentId: 'main', sessionKey: CHAT });
  assert.ok(stopState().turn);
  assert.equal(r.hooks.message_sending, undefined);                       // 0.54.4: nothing rewrites outgoing messages
  assert.equal(r.hooks.message_sent({ content: '⚙️ Agent was aborted.', success: true }, { sessionKey: CHAT }), undefined);
  assert.equal(stopState().turn, null);
  await settle();
  assert.deepEqual(r.calls, [['owner_stop', true]]);
  assert.equal(r.notes.length, 1);
  assert.match(r.notes[0], /^Stopped: the request in this chat\./);
  assert.match(r.notes[0], /Still running in the background: T-41 "Compare three phone plans"\. Send \/stopall to stop it too/);
  assert.doesNotMatch(r.notes[0], /T-39/);
  assert.match(r.notes[0], /Also withdrawn: the sign-in request for Verizon that was waiting for you\. Nothing was typed\.$/);
});

test('Telegram names no session on a sent message: the owner\'s chat is told by its chat id; a failed send counts as unseen', async () => {
  const { ownerChatSent } = await import('./sent.mjs');
  const owner = () => '100000001';
  assert.equal(ownerChatSent({ to: '100000001', success: true }, { channelId: 'telegram', conversationId: '100000001' }, ['chat'], owner), true);
  assert.equal(ownerChatSent({ to: '999', success: true }, { channelId: 'telegram', conversationId: '999' }, ['chat'], owner), false);
  assert.equal(ownerChatSent({ to: '100000001', success: false }, { channelId: 'telegram', conversationId: '100000001' }, ['chat'], owner), false);
  assert.equal(ownerChatSent({}, { channelId: 'whatsapp', conversationId: '100000001' }, ['chat'], owner), false);
  assert.equal(ownerChatSent({}, { sessionKey: 'agent:main:deepwork-7-l1' }, ['chat'], owner), false);
  assert.equal(ownerChatSent({}, { sessionKey: 'agent:main:webtask-ac383dab37ca45ad' }, ['chat', 'webtask'], owner), true);
});

test('an ordinary reply, and an abort notice of a background session, are left alone', async () => {
  const r = rig();
  r.hooks.message_sent({ content: 'Here is the bill total.', success: true }, { sessionKey: CHAT });
  r.hooks.message_sent({ content: 'Agent was aborted.', success: true }, { sessionKey: 'agent:main:deepwork-7-l1' });
  await settle();
  assert.deepEqual(r.calls, []);
});

test('/jobs line: the chat\'s own turn while it runs, nothing after it ends or when the mark is stale', () => {
  const r = rig();
  assert.equal(turnLine(r.now()), '');
  r.hooks.before_prompt_build({ runId: 'run-1' }, { agentId: 'main', sessionKey: CHAT });
  r.hooks.before_prompt_build({ runId: 'run-1' }, { agentId: 'main', sessionKey: CHAT });      // a later model call of the same turn
  assert.equal(turnLine(r.now()), 'In chat now: a request running for under a minute. Send /stop to end it.');
  r.advance(7 * 60_000);
  assert.equal(turnLine(r.now()), 'In chat now: a request running for 7 min. Send /stop to end it.');
  r.hooks.before_prompt_build({}, { agentId: 'main', sessionKey: 'agent:main:deepwork-7-l1' });  // a background session is not the chat
  r.hooks.agent_end({}, { agentId: 'main', sessionKey: 'agent:main:deepwork-7-l1' });
  assert.match(turnLine(r.now()), /7 min/);
  r.hooks.agent_end({}, { agentId: 'main', sessionKey: CHAT });
  assert.equal(turnLine(r.now()), '');
  r.hooks.before_prompt_build({}, { agentId: 'main', sessionKey: CHAT });
  r.advance(36 * 60_000);
  assert.equal(turnLine(r.now()), '', 'a turn cannot be older than the gateway allows');
});

test('/stopall stops the chat turn, every running background task and waiting sign-ins, and says each', async () => {
  const r = rig({ vault: ['Aldi Groceries', 'Verizon'], jobs: [{ id: 'T-41', status: 'running', title: 'Plans' }, { id: 'M-2', kind: 'packet', mission: 'bills', status: 'queued' }] });
  r.hooks.before_prompt_build({ runId: 'run-9' }, { agentId: 'main', sessionKey: CHAT });
  const out = await r.commands.stopall.handler({});
  assert.deepEqual(r.aborted, [['chat.abort', { sessionKey: CHAT, runId: 'run-9' }]]);
  assert.deepEqual(r.cancelled, ['T-41', 'M-2']);
  assert.match(out.text, /^Stopped: the request in this chat\.\nStopped in the background: T-41 "Plans", M-2 \(task packet bills\)\. Their saved notes are kept\.\nWithdrawn: the sign-in requests for Aldi Groceries, Verizon that were waiting for you/);
  assert.match(out.text, /Browsers stay open and signed in\.$/);
  assert.equal(stopState().turn, null);
});

test('/stopall says so plainly when it cannot end the chat turn, and when nothing is running', async () => {
  const r = rig({ abortFails: true });
  r.hooks.before_prompt_build({}, { agentId: 'main', sessionKey: CHAT });
  assert.match((await r.commands.stopall.handler({})).text, /^A request is still running in this chat: send \/stop to end it/);
  assert.ok(stopState().turn, 'still marked as running');
  const idle = rig();
  assert.equal((await idle.commands.stopall.handler({})).text, 'Nothing is running: no request in this chat, no background task, no sign-in waiting for you.');
});

test('texts', () => {
  assert.equal(stopText([]), 'Stopped: the request in this chat. Nothing already done was undone. Browsers stay open and signed in (say "close the browsers" to end them).');
  assert.equal(withdrawnText([]), '');
});
