// 0.57.6 (Dec 12): background tasks that waited for the owner looked stuck forever. /jobs listed T-111, T-109 and T-100 as
// "needs owner" although their work was done or carried on by later tasks; /jobcancel answered "already ended"; the dashboard
// said "stop it with /jobcancel". A waiting task now closes: by the owner (/jobcancel ID, /jobcancel waiting, /job ID close,
// the dashboard's Close), when a follow-up that continued it has delivered, or when a browser task it prepared is approved after
// it finished and completes (or the owner stops it).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DeepWork, memoryStore, registerDeepWork, statusWord, CLOSE_MARK, TurnClock} from './deepwork.mjs';

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'close0576-'));
const H = 3600000;

function job(id, status, extra = {}) {
  const n = Number(id.slice(2));
  return {version: 1, id, n, kind: 'job', status, title: 'Task ' + id, request: 'r', created_ms: Date.now() - 5 * H, finished_ms: Date.now() - 2 * H,
    legs: [], notes: [{at: 1, leg: 1, heading: 'Found', text: 'x'}], result: 'What it found, and what it needs from you.', delivered: true, settled: true, ...extra};
}
async function harness(tasks, {jobBrowserTasks, dir = tmp(), now} = {}) {
  const store = memoryStore({jobBrowserTasks});
  for (const t of tasks) await store.put(structuredClone(t));
  const sent = [];
  const dw = new DeepWork(dir, {store, gateway: async () => ({ok: true}), notify: async (m, k) => { sent.push([m, k]); }, ...(now ? {now} : {})});
  await dw.load();
  return {dw, store, sent, dir};
}
function commands(dw) {
  const cmds = {};
  registerDeepWork({registerTool() { }, registerCommand: c => { cmds[c.name] = c; }, on() { }}, {dw, clock: new TurnClock(), ownerContext: () => { }});
  return name => async args => (await cmds[name].handler({args})).text;
}

test('/jobcancel closes a task waiting for the owner instead of refusing it; notes and result are kept', async () => {
  const {dw, store} = await harness([job('T-111', 'needs_owner', {blocked: 'needs_approval'}), job('T-110', 'done')]);
  const run = commands(dw);
  const out = await run('jobcancel')('T-111');
  assert.match(out, /^T-111 closed\. It had waited for you since .+; its notes and result are kept \(\/job T-111\)\.$/);
  const j = dw.get('T-111');
  assert.equal(j.status, 'done'); assert.equal(j.result_status, 'needs_owner');
  assert.deepEqual([j.closed.by, j.closed.blocked], ['owner', 'needs_approval']);
  assert.equal(j.blocked, undefined); assert.equal(j.notes.length, 1); assert.match(j.result, /What it found/);
  assert.deepEqual(store.released.at(-1), ['T-111', true], 'a browser it kept open for the owner is released');
  assert.equal(store.snapshot().tasks.find(t => t.id === 'T-111').status, 'done', 'saved to the store (the dashboard reads it there)');
  assert.match(await run('jobcancel')('T-110'), /^T-110 has already ended \(done\)/, 'a finished task is still only reported');
  assert.match(await run('jobcancel')('T-111'), /^T-111 has already ended \(closed by you\)/);
});

test('/jobcancel waiting closes every waiting task at once; /job ID close closes one', async () => {
  const {dw} = await harness([job('T-91', 'needs_owner'), job('T-95', 'needs_owner'), job('T-100', 'needs_owner'), job('T-101', 'running', {delivered: false, settled: false})]);
  const run = commands(dw);
  assert.match(await run('job')('T-101 close'), /^T-101 is running; only a task waiting for you can be closed \(\/jobcancel T-101 stops it\)\.$/);
  assert.match(await run('job')('T-100 close'), /^T-100 closed\./);
  assert.equal(await run('jobcancel')('waiting'), 'Closed 2 tasks that waited for you: T-91, T-95. Notes and results are kept (/job ID).');
  assert.equal(await run('jobcancel')('waiting'), 'No task is waiting for you.');
  assert.equal(dw.get('T-101').status, 'running', 'running work is not touched');
});

test('/jobs: what runs, then what waits for you (since when, why, how to close), then the recent ones with how they closed', async () => {
  const {dw} = await harness([job('T-100', 'needs_owner', {blocked: 'needs_decision'}), job('T-109', 'done', {closed: {by: 'followup', at: 1, note: 'continued in T-110'}}),
    job('T-110', 'done'), job('T-111', 'needs_owner', {blocked: 'needs_approval'}), job('T-112', 'running', {started_ms: Date.now() - 60000, delivered: false, settled: false})]);
  const out = await commands(dw)('jobs')('');
  const lines = out.split('\n');
  assert.equal(lines[0], 'Background tasks:'); assert.match(lines[1], /^T-112 running/);
  const w = lines.indexOf('Waiting for you:');
  assert.ok(w > 1);
  assert.match(lines[w + 1], /^T-111 since .+, needs your approval: Task T-111$/);
  assert.match(lines[w + 2], /^T-100 since .+, needs your decision: Task T-100$/);
  assert.equal(lines[w + 3], 'Answer it, or once it is handled close it: /jobcancel ID · all of them: /jobcancel waiting');
  const r = lines.indexOf('Recent:');
  assert.ok(r > w);
  assert.deepEqual(lines.slice(r + 1, r + 3), ['T-110 done: Task T-110', 'T-109 closed (continued in T-110): Task T-109']);
  assert.doesNotMatch(out, /needs owner/, 'the raw status is gone');
  assert.equal(statusWord({status: 'done', closed: {by: 'owner'}}), 'closed by you');
});

test('a follow-up that delivered closes the waiting task it continued; not one waiting for a sign-in or an approval', async () => {
  const {dw, sent} = await harness([job('T-100', 'needs_owner', {blocked: 'needs_decision'}), job('T-101', 'done', {continues: 'T-100'}),
    job('T-109', 'needs_owner', {blocked: 'needs_approval'}), job('T-110', 'done', {continues: 'T-109'}),
    job('T-120', 'needs_owner'), job('T-121', 'running', {continues: 'T-120', delivered: false, settled: false, waiting: {resource: 'browser', since: Date.now()}})]);
  await dw.sweep();
  assert.deepEqual([dw.get('T-100').status, dw.get('T-100').closed.by, dw.get('T-100').closed.note], ['done', 'followup', 'continued in T-101']);
  assert.equal(dw.get('T-109').status, 'needs_owner', 'its browser approval is still out: closed by that task or the owner');
  assert.equal(dw.get('T-120').status, 'needs_owner', 'its follow-up has not delivered yet');
  // the one message after the update names what closed and what still waits
  await new Promise(r => setTimeout(r, 0));
  assert.equal(sent.length, 1);
  assert.equal(sent[0][1], 'procurator-deepwork-closeup-0576');
  assert.match(sent[0][0], /Closed now:\nT-100 closed \(continued in T-101\): Task T-100/);
  assert.match(sent[0][0], /Still waiting for you:\nT-109 since .+, needs your approval: Task T-109\nT-120 since .+, needs you: Task T-120\n\nClose one you have handled: \/jobcancel T-109 · close all of them: \/jobcancel waiting$/);
  // later follow-ups close on the 20-second check; the update message is sent once
  const f = dw.get('T-121'); Object.assign(f, {status: 'done', delivered: true, settled: true}); delete f.waiting; dw.save(f);
  await dw.checkParked();
  assert.equal(dw.get('T-120').closed.note, 'continued in T-121');
  await dw.sweep();
  assert.equal(sent.length, 1);
});

test('the browser task it prepared closes it: approved after it finished and completed, or stopped by the owner; not one approved before', async () => {
  const t0 = Date.now();
  const answers = {
    'T-111': {tasks: [{id: '1111111111111111', status: 'complete', final: true, activated: (t0 - 1 * H) / 1000}]},       // approved after T-111 finished
    'T-95': {tasks: [{id: '9595959595959595', status: 'complete', final: true, activated: (t0 - 3 * H) / 1000}]},        // approved before T-95 finished
    'T-96': {tasks: [{id: '9696969696969696', status: 'stopped', final: true, activated: (t0 - 1 * H) / 1000}]},
    'T-97': {tasks: [{id: '9797979797979797', status: 'reviewed', final: false, activated: null}]},
    'T-98': {tasks: [{id: '9898989898989898', status: 'expired (not approved in time)', final: true, activated: null}]},
  };
  const asked = [];
  const {dw, sent, store} = await harness(['T-111', 'T-95', 'T-96', 'T-97', 'T-98'].map(id => job(id, 'needs_owner', {blocked: 'needs_approval'})),
    {jobBrowserTasks: id => { asked.push(id); return answers[id] || {tasks: []}; }});
  const closed = await dw.checkWaiting();
  assert.deepEqual(closed.map(c => c.id).sort(), ['T-111', 'T-96']);
  assert.deepEqual([dw.get('T-111').closed.by, dw.get('T-111').closed.note, dw.get('T-111').closed.browser_task], ['browser_task', 'the browser task you approved (1111111111111111) finished', '1111111111111111']);
  assert.deepEqual(store.released.filter(r => r[0] === 'T-111'), [['T-111', false]], 'freed, not closed: a Mac or PC browser stays open and signed in');
  assert.equal(dw.get('T-96').closed.note, 'you stopped browser task 9696969696969696');
  for (const id of ['T-95', 'T-97', 'T-98']) assert.equal(dw.get(id).status, 'needs_owner', id);
  assert.equal(sent.length, 0, 'no extra message: the browser task already reported in the chat');
  assert.deepEqual(await dw.checkWaiting(), [], 'read at most every 2 minutes');
  assert.equal(asked.length, 5);
});

test('a task that finished over a week ago is not read for browser tasks; the dashboard\'s Close is taken from the queue', async () => {
  const old = job('T-80', 'needs_owner', {finished_ms: Date.now() - 8 * 24 * H});
  const {dw} = await harness([old, job('T-81', 'needs_owner'), job('T-82', 'running', {delivered: false, settled: false})], {jobBrowserTasks: () => { throw new Error('not asked'); }});
  dw.waitAt = 0;
  assert.deepEqual(await dw.checkWaiting({force: true}), []);
  let queue = {tasks: [{task: 'T-81', at: 1, by: 'dashboard'}, {task: 'T-82', at: 1, by: 'dashboard'}, {task: 'T-404', at: 1, by: 'dashboard'}]};
  const calls = [];
  dw.agents = {call: async (a, args, p) => { calls.push([a, args, p]); const q = queue; queue = {tasks: []}; return q; }};
  const c = await dw.checkCloseRequests();
  assert.deepEqual(c.map(x => x.id), ['T-81']);
  assert.deepEqual([dw.get('T-81').closed.by, dw.get('T-81').closed.note], ['owner', 'closed on the dashboard']);
  assert.equal(dw.get('T-82').status, 'running', 'a running task is never closed');
  assert.deepEqual(calls[0], ['agent_close_requests', {}, true]);
});

test('the update message is sent once per box, and not when nothing was waiting', async () => {
  const dir = tmp();
  const a = await harness([job('T-5', 'needs_owner')], {dir});
  await a.dw.sweep(); await new Promise(r => setTimeout(r, 0));
  assert.equal(a.sent.length, 1);
  assert.ok(fs.existsSync(path.join(dir, CLOSE_MARK)));
  const b = await harness([job('T-5', 'needs_owner')], {dir});
  await b.dw.sweep(); await new Promise(r => setTimeout(r, 0));
  assert.equal(b.sent.length, 0, 'a restart does not repeat it');
  const c = await harness([job('T-6', 'done')]);
  await c.dw.sweep(); await new Promise(r => setTimeout(r, 0));
  assert.equal(c.sent.length, 0);
});

test('/job shows why it waits and how to close it; a closed one says it closed and what it had waited for', async () => {
  const {dw} = await harness([job('T-100', 'needs_owner', {blocked: 'missing_input'})]);
  const run = commands(dw);
  assert.match(await run('job')('T-100'), /\nWaiting for you since .+: it needs information from you\. Once it is handled: \/jobcancel T-100 closes it \(notes and result are kept\)\./);
  await run('jobcancel')('T-100');
  const d = await run('job')('T-100');
  assert.match(d, /\nStatus: closed by you, took \d+ min/);
  assert.match(d, /\nClosed .+; it had waited for you \(needs information from you\)\./);
  assert.doesNotMatch(d, /Waiting for you since/);
  assert.match(dw.contextLines().join('\n'), /^T-100 closed by you .+: Task T-100$/m, 'the chat sees it closed, not "sent to the owner"');
});
