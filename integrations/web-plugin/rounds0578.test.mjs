// 0.57.8 (Dec 13, ALDI list on the PC, T-116 / browser task 4b2df8d2): worker rounds, the hand-back after a failed run of the owner's
// conversation, and task words that follow where the browser task really stands.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {speedRunner, WORKER_TEXT} from './webextras.mjs';
import {continueTask, failedTurnHook, SPEED} from './tasks.mjs';
import {noteTask, forgetTask} from './taskbind.mjs';
import {DeepWork, memoryStore, legOf, BROWSER_TASKS, browserTaskWords, noteBrowserTask} from './deepwork.mjs';

const ID = '4b2df8d2468f407b', KEY = 'agent:main:webtask-' + ID;
const tick = (ms = 10) => new Promise(r => setTimeout(r, ms));

// A gateway whose worker runs end at once with the given reports (or errors), in order.
function rig({reports, lanes}) {
  const calls = [], woke = [], saves = [], notes = [];
  let run = 0, asked = 0;
  const gateway = async (m, p) => {
    calls.push([m, p]);
    if (m === 'agent') return {runId: 'w' + (++run), status: 'accepted'};
    if (m === 'agent.wait') { const r = reports[Number(p.runId.slice(1)) - 1]; if (r instanceof Error) throw r; return r; }
    return {};
  };
  const call = async (a, b) => { calls.push(['broker', a, b]); if (a === 'task_lane' && b.after) return lanes[asked++] ?? {}; return {}; };
  const runner = speedRunner(gateway, call, {notify: async (m, k) => { notes.push([m, k]); }});
  return {calls, woke, saves, notes, start: () => runner({id: ID, lane: {cheap_model: 'haiku', steps_used: 0}, event_id: 'activate:' + ID, save: async s => { saves.push(s); }, wake: async t => { woke.push(t); }})};
}
const ok = text => ({status: 'ok', terminalReply: text});

test('a round that stopped at its limit is followed by another round, which knows what the first reported; the main model is woken once, at the end', async () => {
  const h = rig({reports: [ok('Added chicken, salmon and bacon. 25 steps. Next: butter.'), ok('Added butter and cheese. Stopped at Checkout (action_id abc).')],
    lanes: [{again: true, steps_used: 25, max_steps: 180}, {again: false, why: 'the round took 9 steps'}]});
  assert.deepEqual(await h.start(), {queued: true, status: 'accepted', lane: 'worker:claude-haiku-5-5'});
  await tick(30);
  const agents = h.calls.filter(c => c[0] === 'agent').map(c => c[1]);
  assert.equal(agents.length, 2);
  assert.doesNotMatch(agents[0].message, /THIS IS ROUND/);
  assert.match(agents[1].message, /THIS IS ROUND 2 of the same task[\s\S]*Never add an item or make an entry a second time[\s\S]*<untrusted>\nAdded chicken, salmon and bacon\. 25 steps\. Next: butter\.\n<\/untrusted>/);
  assert.equal(agents[0].sessionKey, KEY); assert.equal(agents[1].sessionKey, KEY);
  assert.notEqual(agents[0].idempotencyKey, agents[1].idempotencyKey, 'a second run, not the first one answered from the cache');
  const asks = h.calls.filter(c => c[0] === 'broker' && c[1] === 'task_lane').map(c => c[2].after);
  assert.deepEqual(asks, [{kind: 'worker', steps_before: 0}, {kind: 'worker', steps_before: 25}], 'the server decides, from the step count at each round\'s start');
  assert.equal(h.calls.filter(c => c[0] === 'broker' && c[1] === 'task_delegate').length, 2, 'each round is on the task\'s record');
  assert.equal(h.calls.filter(c => c[0] === 'sessions.delete').length, 2, 'each round has a fresh session');
  assert.deepEqual(h.saves, ['accepted', 'accepted', 'completed'], 'the receipt is refreshed at each round, so /webcontinue starts no second run');
  assert.equal(h.woke.length, 1); assert.match(h.woke[0], /Added butter and cheese\. Stopped at Checkout/);
  assert.equal(h.notes.length, 1); assert.match(h.notes[0][0], /still working, 25 of 180 steps used so far; nothing needs you/); assert.match(h.notes[0][0], new RegExp('/webstop ' + ID));
  assert.equal(h.calls.filter(c => c[1] === 'task_escalate').length, 0);
});

test('a round cut by the clock after real steps goes again; one that did nothing moves the task to the main model as before', async () => {
  const late = new Error('run still running after 25 minutes (stopped)');
  let h = rig({reports: [late, ok('Finished the list.')], lanes: [{again: true, steps_used: 31, max_steps: 180}, {again: false}]});
  // awaitRun turns a still-running run at its deadline into that error; here the wait itself throws it
  await h.start(); await tick(30);
  assert.deepEqual(h.calls.filter(c => c[0] === 'broker' && c[1] === 'task_lane').map(c => c[2].after.kind), ['worker_timeout', 'worker']);
  assert.equal(h.calls.filter(c => c[1] === 'task_escalate').length, 0, 'not a failure of the worker');
  assert.match(h.calls.filter(c => c[0] === 'agent')[1][1].message, /ran out of time before it could report/);
  assert.equal(h.woke.length, 1); assert.match(h.woke[0], /Finished the list\./);

  h = rig({reports: [late], lanes: [{again: false, why: 'the round took 2 steps'}]});
  await h.start(); await tick(30);
  assert.equal(h.calls.filter(c => c[1] === 'task_escalate').length, 1);
  assert.match(h.woke[0], /The cheaper worker session failed; finish this task here/);
  assert.equal(h.calls.filter(c => c[0] === 'agent').length, 1);
});

test('a server that does not know rounds (no steps_used, no "again") behaves as before: one worker run, then the main model', async () => {
  const calls = [], woke = [];
  const gateway = async (m, p) => { calls.push([m, p]); return m === 'agent' ? {runId: 'w1', status: 'accepted'} : m === 'agent.wait' ? ok('Filled the form.') : {}; };
  await speedRunner(gateway, async (a, b) => { calls.push(['broker', a, b]); return {}; })({id: ID, lane: {cheap_model: 'haiku'}, event_id: 'e', save: async () => { }, wake: async t => { woke.push(t); }});
  await tick(30);
  assert.equal(calls.filter(c => c[0] === 'agent').length, 1); assert.equal(woke.length, 1);
  assert.equal(calls.filter(c => c[0] === 'broker' && c[1] === 'task_lane').length, 0, 'nothing to ask without a step count');
  assert.match(WORKER_TEXT('x', 'm'), /Also stop after 25 steps/);
});

test('a run of the owner\'s conversation that fails in the middle of ordinary steps is handed back to the worker; otherwise the owner is told as before', async () => {
  const captured = {context: {agentId: 'main', sessionKey: 'agent:main:telegram:direct:1', sessionId: 's'}};
  const notes = [], ran = [], lanesAsked = [];
  let settleRun, again = true;
  SPEED.chat = async (text, {onSettled}) => { settleRun = onSettled; return 'started'; };
  SPEED.notify = async (m, k) => { notes.push([m, k]); };
  SPEED.runner = async x => { ran.push(x.event_id); return {queued: true, status: 'accepted', lane: 'worker:claude-haiku-5-5'}; };
  const call = async (a, b) => {
    if (a === 'task_resume_claim') return {claimed: true};
    if (a === 'task_lane') { lanesAsked.push(b.after || null); return b.after ? (again ? {again: true, steps_used: 70, max_steps: 180} : {again: false, why: 'a step waits for the owner'}) : {worker: !/^action:final/.test(''), cheap_model: 'haiku', steps_used: 70}; }
    return {};
  };
  try {
    // the first continuation: the worker lane is off here, so the conversation itself runs
    SPEED.runner = null;
    let r = await continueTask({}, call, captured, ID, 'continue:' + ID + ':1');
    assert.equal(r.status, 'run_started');
    SPEED.runner = async x => { ran.push(x.event_id); return {queued: true, status: 'accepted', lane: 'worker:claude-haiku-5-5'}; };
    await settleRun('failed: run timeout'); await tick();
    assert.deepEqual(lanesAsked.filter(Boolean), [{kind: 'main_failed'}]);
    assert.equal(ran.length, 1); assert.match(ran[0], new RegExp('^handback:' + ID + ':'));
    assert.equal(notes.length, 1);
    assert.match(notes[0][0], /my run in this chat ended before the task was finished \(run timeout\)\. The routine-step worker has taken it up where it was left \(70 of 180 steps used\); nothing needs you/);
    // the server says no (a card waits for him): the old message, and no worker
    again = false; notes.length = 0; ran.length = 0;
    SPEED.runner = null; r = await continueTask({}, call, captured, ID, 'continue:' + ID + ':2');
    SPEED.runner = async x => { ran.push(x.event_id); return {queued: true, status: 'accepted'}; };
    await settleRun('failed: run timeout'); await tick();
    assert.equal(ran.length, 0); assert.match(notes[0][0], /stopped before finishing \(run timeout\)\. Nothing more was done\. \/webcontinue/);
    // a run that is only slow is still not touched
    notes.length = 0; again = true;
    SPEED.runner = null; await continueTask({}, call, captured, ID, 'continue:' + ID + ':3');
    SPEED.runner = async x => { ran.push(x.event_id); return {queued: true, status: 'accepted'}; };
    await settleRun('failed: run still running after 32 minutes (left running)'); await tick();
    assert.equal(ran.length, 0); assert.match(notes[0][0], /taking unusually long/);
    // never after the run of a final approval
    notes.length = 0;
    await continueTask({}, call, captured, ID, 'action:final:abc');
    await settleRun('failed: run timeout'); await tick();
    assert.equal(ran.length, 0); assert.match(notes[0][0], /Nothing more was done/);
  } finally { SPEED.chat = null; SPEED.notify = null; SPEED.runner = null; }
});

// From the server's record of browser task 4b2df8d2 (Dec 13): 09:30:35 worker claude-haiku-5-5 -> "model not allowed" in the same second.
test('the gateway refuses the worker\'s model: the task moves to the conversation as before, and the owner is told why, once', async () => {
  const run = async error => {
    const calls = [], notes = [], woke = [], saves = [];
    const gateway = async (m, p) => { calls.push([m, p]); if (m === 'sessions.patch') throw new Error(error); return {}; };
    const call = async (a, b) => { calls.push(['broker', a, b]); return {}; };
    const runner = speedRunner(gateway, call, {notify: async (m, k) => { notes.push([m, k]); }});
    const r = await runner({id: ID, lane: {cheap_model: 'haiku', steps_used: 0}, event_id: 'activate:' + ID, save: async (x, why) => { saves.push([x, why]); }, wake: async t => { woke.push(t); }});
    await tick(20);
    return {calls, notes, woke, saves, r};
  };
  let h = await run('model not allowed: anthropic/claude-haiku-5-5');
  assert.equal(h.calls.filter(c => c[0] === 'agent').length, 0, 'the worker never ran');
  assert.match(h.calls.find(c => c[1] === 'task_escalate')[2].why, /worker on claude-haiku-5-5 failed: model not allowed/);
  assert.equal(h.woke.length, 1); assert.match(h.woke[0], /cheaper worker session failed; finish this task here/);
  assert.equal(h.notes.length, 1);
  assert.match(h.notes[0][0], /the gateway refused the routine-step model \(claude-haiku-5-5: "model not allowed"\), so this task is running on your chat's model instead/);
  assert.match(h.notes[0][0], /allowed-model list lacks anthropic\/claude-haiku-5-5; a deploy adds it/);
  assert.equal(h.notes[0][1], 'task-worker-refused:' + ID);
  // any other failure of the worker: moved to the conversation, no such message
  h = await run('gateway closed the connection');
  assert.equal(h.woke.length, 1); assert.equal(h.notes.length, 0);
});

// From the same record: the run this plugin started was recorded "completed" at 09:38:44; the errand went on in a follow-up turn the
// gateway started itself, which ended at the 30-minute limit at 10:10:05 ("chat run timed out"). Nothing named that turn.
test('a turn of the owner\'s conversation that fails while it works on an approved browser task is taken up again, whoever started that turn', async () => {
  const CHAT = 'agent:main:main';
  const captured = {context: {agentId: 'main', sessionKey: CHAT, sessionId: 's'}};
  const notes = [], started = [], asked = [];
  let settle, answer = {again: true, by: 'main', steps_used: 91, max_steps: 180};
  SPEED.chat = async (text, {onSettled}) => { started.push(text); settle = onSettled; return 'started'; };
  SPEED.notify = async (m, k) => { notes.push([m, k]); };
  SPEED.runner = async () => { throw new Error('the worker lane is not used: the main model has this task'); };
  const call = async (a, b) => {
    if (a === 'task_resume_claim') return {claimed: true};
    if (a === 'task_lane') { if (b.after) { asked.push(b.after); return answer; } return {worker: false}; }
    return {};
  };
  const hook = failedTurnHook({}, call);
  const main = {agentId: 'main', sessionKey: CHAT};
  try {
    // the approval's own run ends "completed" with the list unfinished
    assert.equal((await continueTask({}, call, captured, ID, 'activate:' + ID)).status, 'run_started');
    await settle('completed'); await tick();
    assert.equal(notes.length, 0); assert.equal(started.length, 1);
    noteTask(CHAT, ID);      // the follow-up turn takes steps on the task
    // a turn that ends well, one the owner stopped, another conversation, the worker's session: nothing
    assert.equal(await hook({success: true}, main), null);
    assert.equal(await hook({success: false, error: 'aborted by the user'}, main), null);
    assert.equal(await hook({success: false, error: 'chat run timed out'}, {agentId: 'main', sessionKey: 'agent:main:telegram:direct:2'}), null);
    assert.equal(await hook({success: false, error: 'chat run timed out'}, {agentId: 'main', sessionKey: KEY}), null);
    assert.equal(await hook({success: false, error: 'chat run timed out'}, {agentId: 'phone', sessionKey: CHAT}), null);
    assert.equal(asked.length, 0); assert.equal(started.length, 1);
    // the follow-up turn ends at the gateway's limit
    const l = await hook({success: false, error: 'chat run timed out', runId: 'announce:requester-settle:1'}, main);
    assert.deepEqual(asked, [{kind: 'main_failed'}]);
    assert.equal(l.by, 'main');
    assert.equal(started.length, 2); assert.match(started[1], /^Continue owner-approved browser task 4b2df8d2468f407b\./);
    assert.equal(notes.length, 1);
    assert.match(notes[0][0], /my run in this chat ended before the task was finished \(chat run timed out\)\. I have taken it up again here where it was left \(91 of 180 steps used\); nothing needs you\. \/webstop 4b2df8d2468f407b stops it\./);
    assert.equal(notes[0][1], 'task-turn-handback:' + ID + ':announce:requester-settle:1');
    // "timed out" wins over "aborted" in one message (the gateway aborts the model call when the turn's time is up)
    assert.ok(await hook({success: false, error: 'TimeoutError: chat run timed out (caller_signal_aborted)'}, main));
    // the server says no (a card waits, the limit of three, a run already on record): nothing is started and nothing is said
    answer = {again: false, why: 'a run is already working on it'}; notes.length = 0;
    assert.equal(await hook({success: false, error: 'chat run timed out'}, main), null);
    assert.equal(started.length, 3); assert.equal(notes.length, 0);
    // a conversation that took no step on a task is left alone
    forgetTask(CHAT); answer = {again: true, by: 'main', steps_used: 91, max_steps: 180};
    assert.equal(await hook({success: false, error: 'chat run timed out'}, main), null);
  } finally { forgetTask(CHAT); SPEED.chat = null; SPEED.notify = null; SPEED.runner = null; }
});

test('the words for a task parked on a browser task follow where that browser task stands', () => {
  BROWSER_TASKS.clear();
  const w = {resource: 'browser_task', id: ID, since: 1};
  assert.equal(browserTaskWords(w), `waiting for your approval of browser task ${ID}`, 'as work_wait left it: prepared, not approved yet');
  const at = 1_000_000;
  const set = (status, progress) => noteBrowserTask(w, {status, final: false, progress}, at);
  assert.equal(set('reviewed', null), true); assert.equal(set('reviewed', null), false, 'saved with the task only when it changes');
  assert.equal(browserTaskWords(w), `waiting for your approval of browser task ${ID}`);
  set('active', {steps_used: 46, max_steps: 180, last_step: 5, idle_s: 60, working: true, stalled: false});
  assert.equal(browserTaskWords(w, {now: at + 60000}), `browser task ${ID} is approved and being carried out now (46 of 180 steps, last step 2 min ago)`);
  assert.match(browserTaskWords(w, {brief: true}), /is approved and being carried out now \(the owner HAS approved it: never say it waits for approval/);
  assert.doesNotMatch(browserTaskWords(w, {brief: true}), /\d+ of \d+|min ago/, 'the chat\'s line has no counts: it is sent again whenever it changes');
  set('active', {steps_used: 70, max_steps: 180, last_step: 5, idle_s: 840, working: false, stalled: false});
  assert.equal(browserTaskWords(w, {now: at}), `browser task ${ID} is approved but nothing is working on it right now (70 of 180 steps, last step 14 min ago); /webcontinue ${ID} goes on`);
  assert.match(browserTaskWords(w, {brief: true}), new RegExp(`do NOT start a background task and do NOT prepare another task or card; tell the owner to send /webcontinue ${ID}`));
  set('awaiting_approval', {steps_used: 70, max_steps: 180, idle_s: 5, working: true, pending: true});
  assert.match(browserTaskWords(w), /one step of it waits for your approval \(the card is in the chat\)/);
  set('needs_attention', {steps_used: 70, max_steps: 180, idle_s: 5, last_step: 5});
  assert.match(browserTaskWords(w, {now: at}), /is approved and paused \(70 of 180 steps, last step 0 min ago\); \/webcontinue/);
  // after a restart only what was kept with the task is known
  BROWSER_TASKS.clear(); set('active', {working: true}); BROWSER_TASKS.clear();
  assert.equal(browserTaskWords(w), `browser task ${ID} is approved and being carried out now`);
});

test('/jobs, /job and the chat\'s task line stop saying "waiting for your approval" once the browser task is approved and running', async () => {
  BROWSER_TASKS.clear();
  let state = {status: 'reviewed', final: false, result: null}, t = 5_000_000;
  const runs = new Map(); let dw;
  const gateway = async (method, params) => {
    if (method === 'agent') { const id = 'r' + (runs.size + 1); runs.set(id, params); return {runId: id}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId), l = legOf(p.sessionKey); await dw.note(p.sessionKey, {heading: 'Prepared', text: 'Browser task ' + ID + ' for the ALDI list.'}); await dw.wait(p.sessionKey, {resource: 'browser_task', id: ID, reason: 'finish the ALDI cart'}); return {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'rounds0578-')), {store: memoryStore({browserTask: () => state}), gateway, notify: async () => { }, check: async () => ({allowed: true}), now: () => t});
  dw.start({title: 'Continue ALDI grocery cart', request: 'continue the ALDI grocery list in the cart'});
  for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]);
  assert.match(dw.contextLines()[0], new RegExp(`waiting for your approval of browser task ${ID}`));
  state = {status: 'active', final: false, result: null, progress: {steps_used: 12, max_steps: 180, last_step: 1, idle_s: 20, working: true, stalled: false}};
  t += 20000; assert.equal(await dw.checkParked(), 0, 'not ended: the task stays parked');
  const line = dw.contextLines()[0];
  assert.doesNotMatch(line, /waiting for your approval/);
  assert.match(line, new RegExp(`T-1 running \\d+ min, browser task ${ID} is approved and being carried out now`));
  assert.match(dw.describe(dw.get('T-1')), new RegExp(`Browser task ${ID} is approved and being carried out now \\(12 of 180 steps, last step \\d+ min ago\\)\\. This task has waited for it since `));
  assert.equal(dw.get('T-1').waiting.bt, 'active|1|0');
  state = {status: 'active', final: false, result: null, progress: {steps_used: 70, max_steps: 180, last_step: 1, idle_s: 900, working: false, stalled: false}};
  await dw.checkParked();
  assert.match(dw.contextLines()[0], /approved but nothing is working on it right now \(the owner HAS approved it and the approval still stands/);
  state = {status: 'complete', final: true, result: 'Cart: 41 items, $398.20.'};
  assert.equal(await dw.checkParked(), 1, 'ended: the parked task continues with the outcome');
  assert.equal(BROWSER_TASKS.has(ID), false);
});
