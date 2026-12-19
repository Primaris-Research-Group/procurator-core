// 0.58.5 A2: after mac_locked (the Mac's screen looks locked; the task is paused and the owner was told once), neither the routine-step
// worker nor the chat keeps sending steps: each one would cost a probe on the Mac and model tokens. A later step from the same run is
// answered here, without a call to the server; the worker's run ends and the chat is not woken to step again. The owner's word reaches
// the task by the chat's next run (one probe) or /webcontinue. Server side: integrations/web/test_0585_a2.py.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerTasks, SPEED} from './tasks.mjs';
import {speedRunner} from './webextras.mjs';

const ID = '27605a5c67364070';
const CHAT = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 'chat-1', accountId: 'default'};
const WORKER = {agentId: 'main', sessionKey: 'agent:main:webtask-' + ID, sessionId: 'worker-1', accountId: 'default'};
const LANE = {id: ID, worker: true, cheap_model: 'haiku', steps_used: 3, max_steps: 40, mode: 'research', browser_session: 'b'.repeat(16)};
const LOCKED = {id: ID, status: 'mac_locked', stop_reason: 'mac_locked', step_not_taken: true, next: 'The Mac\'s screen looks locked …'};
const tick = (ms = 10) => new Promise(r => setTimeout(r, ms));

function rig(answers) {
  const calls = [], tools = new Map(), hooks = new Map();
  const call = async (action, args, privileged) => { calls.push([action, args, privileged]); const a = answers[action]; return typeof a === 'function' ? a(args) : a ?? {}; };
  const api = {registerTool: (factory, opts) => tools.set(opts.name, factory), registerCommand() { }, on: (name, fn) => hooks.set(name, fn),
    runtime: {system: {enqueueSystemEvent: () => true, requestHeartbeat() { }}, agent: {session: {getSessionEntryAsync: async () => ({sessionId: 'x'})}}}};
  registerTasks(api, call, () => { });
  const run = async (name, args, ctx) => JSON.parse((await tools.get(name)(ctx).execute('t', args)).content[0].text);
  return {calls, run, call, hooks, steps: () => calls.filter(c => c[0] === 'task_step').length};
}
const step = (h, ctx, n) => h.run('web_task_step', {id: ID, request_id: 'r-locked-' + n, steps: [{kind: 'click', ref: 'e1'}]}, ctx);

test('a worker run stops at the first mac_locked: no second step reaches the server, and the chat is not woken to step again', async () => {
  const h = rig({task_step: LOCKED, task_lane: a => a.after ? {...LANE, status: 'paused', locked: true, again: false, why: 'the task is paused'} : LANE});
  const sent = [], gw = [];
  let later;
  const gateway = async (m, p) => {
    gw.push(m);
    if (m === 'agent') {            // the worker model: it tries three steps; the run's answers say to end it
      const a = await step(h, WORKER, 1), b = await step(h, WORKER, 2), c = await step(h, WORKER, 3);
      later = [a, b, c];
      return {runId: 'r1', status: 'accepted'};
    }
    if (m === 'agent.wait') return {status: 'ok', terminalReply: 'The Mac looks locked; stopped.'};
    return {};
  };
  SPEED.chat = async (text, o) => { sent.push(text); return 'completed'; };
  const runner = speedRunner(gateway, h.call, {notify: async () => { }});
  await runner({id: ID, lane: LANE, event_id: 'autostart:' + ID, save: async s => { sent.push('receipt:' + s); }, wake: async t => { sent.push('wake:' + t); }});
  await tick(40);
  assert.equal(h.steps(), 1, 'one step reached the server (one probe); the next ones were answered here');
  assert.deepEqual(later.map(x => x.status), ['mac_locked', 'mac_locked', 'mac_locked']);
  assert.match(later[1].next, /End your run now/);
  assert.equal(sent.filter(x => x.startsWith('wake:')).length, 0, 'the chat is not woken: the owner was told, and it waits for him');
  assert.ok(sent.includes('receipt:completed'));
  SPEED.chat = null;
});

test('the chat sends no second step in the same run after mac_locked; its next run (the owner\'s word) probes once', async () => {
  const h = rig({task_step: LOCKED});
  assert.equal((await step(h, CHAT, 1)).status, 'mac_locked');
  const again = await step(h, CHAT, 2);
  assert.equal(again.status, 'mac_locked'); assert.match(again.next, /End your turn now/);
  assert.equal(h.steps(), 1);
  await h.hooks.get('agent_end')({success: true}, CHAT);                  // that run ended; the owner writes again
  await step(h, CHAT, 3);
  assert.equal(h.steps(), 2, 'the next run is tried on the server (one probe)');
});
