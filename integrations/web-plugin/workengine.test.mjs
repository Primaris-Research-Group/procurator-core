// 0.47.0: the work engine — task records in a store, the browser lock and parking, one pool shared with task packets,
// the work_* tools (and the deep_work_* names kept for one release), and the holder the browser tools carry.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DeepWork, TurnClock, registerDeepWork, memoryStore, holderOf, legOf, TOOL_NAMES, UNPARK_GAP_MS, WAIT_MAX_MS, MAX_LEGS, RETRY_MS} from './deepwork.mjs';
import {withWorkHolder, withHolder, HOLDER_TOOLS} from './workholder.mjs';
import {packetRunner, registerMissions} from './missions.mjs';

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'workengine-'));
const tick = (ms = 5) => new Promise(r => setTimeout(r, ms));
async function settle(dw) { for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }

// A store that answers later (like the broker), with no snapshot: the engine has to load() it.
function slowStore(inner = memoryStore(), ms = 3) {
  const s = {};
  for (const k of ['load', 'put', 'remove', 'release', 'resourceFree', 'locks']) s[k] = async (...a) => { await tick(ms); return inner[k](...a); };
  s.inner = inner;
  return s;
}
// script(job, leg, sessionKey, message, dw) per work session; returns the agent.wait answer or nothing.
function engine({script, store = memoryStore(), now, ...opts} = {}) {
  const sent = [], runs = new Map(), messages = [];
  let dw;
  const gateway = async (method, params) => {
    if (method === 'agent') { const id = 'r' + (runs.size + 1); runs.set(id, params); messages.push([params.sessionKey, params.message]); return {runId: id}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); const l = legOf(p.sessionKey); return await script(dw.get(l.id), l, p.sessionKey, p.message, dw) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  dw = new DeepWork(tmp(), {store, gateway, notify: async m => { sent.push(m); }, check: async () => ({allowed: true}), ...(now ? {now} : {}), ...opts});
  return {dw, sent, messages, gateway};
}

test('task records are written through to the store; a note is reported saved only once the store has it; ids are T-N and DW-N still works', async () => {
  const inner = memoryStore(); const store = slowStore(inner);
  const h = engine({store, script: async (job, l, key, msg, dw) => {
    const r = await dw.note(key, {heading: 'Inbox read', text: 'Twelve messages from Hale, ids <a@x>…<l@x>.'});
    assert.equal(r.saved, true); assert.equal(inner.tasks.get('T-1').notes.length, 1, 'the store had the note before the tool answered');
    await dw.finish(key, {status: 'done', result: 'All twelve Hale messages summarized for the owner, with ids.'});
  }});
  assert.equal(h.dw.loaded, false);
  assert.throws(() => h.dw.start({title: 'x', request: 'too early for the store'}), /still starting/);
  assert.equal(await h.dw.load(), true);
  const {job} = h.dw.start({title: 'Hale inbox', request: 'Summarize every Hale email please'});
  assert.equal(job.id, 'T-1'); assert.equal(h.dw.get('dw-1').id, 'T-1'); assert.equal(h.dw.get('DW-1').id, 'T-1');
  await settle(h.dw); await h.dw.flushAll();
  assert.equal(inner.tasks.get('T-1').status, 'done'); assert.equal(inner.tasks.get('T-1').delivered, true);
  assert.match(h.sent[0], /^Background task T-1 done: Hale inbox/);
});

test('the job files of 0.39-0.46 are moved into the store once (DW-N becomes T-N); numbering continues after them', async () => {
  const dir = tmp();
  fs.writeFileSync(path.join(dir, 'DW-7.json'), JSON.stringify({version: 1, id: 'DW-7', n: 7, title: 'Old leave job', request: 'old request text here', status: 'done', notes: [], legs: [], delivered: true, finished_ms: Date.now()}));
  fs.writeFileSync(path.join(dir, 'state.json'), JSON.stringify({version: 1, next: 9}));
  const inner = memoryStore();
  const dw = new DeepWork(dir, {store: slowStore(inner), gateway: async () => ({}), notify: async () => { }});
  await dw.load();
  assert.equal(dw.get('DW-7').id, 'T-7'); assert.equal(dw.get('T-7').kind, 'job'); assert.ok(inner.tasks.get('T-7'));
  assert.ok(fs.existsSync(path.join(dir, 'moved-to-work-store.json')));
  assert.equal(dw.start({title: 'New one', request: 'a brand new request after the move'}).job.id, 'T-9');
  inner.tasks.clear();
  const again = new DeepWork(dir, {store: slowStore(inner), gateway: async () => ({}), notify: async () => { }});
  await again.load();
  assert.equal(again.get('T-7'), null, 'moved once only');
});

test('browser busy: work_wait parks the session without using a slot; the oldest parked session wakes first when the browser is free', async () => {
  let free = false, t = 1_000_000;
  const store = memoryStore({free: () => free});
  const h = engine({store, now: () => t, maxActive: 3, script: async (job, l, key, msg, dw) => {
    if (l.leg === 1) { await dw.note(key, {heading: 'Before the browser', text: 'Read the email first.'}); await dw.wait(key, {resource: 'browser', reason: 'open the Leaveco portal'}); return; }
    assert.match(msg, /YOU WAITED FOR THE BROWSER: an earlier session of this task stopped because another task had it \("open the Leaveco portal"\)/);
    await dw.finish(key, {status: 'done', result: 'Finished with the browser after waiting for it, for ' + job.title});
  }});
  h.dw.start({title: 'First', request: 'first task that needs the browser'}); t += 1000;
  h.dw.start({title: 'Second', request: 'second task that needs the browser'});
  await settle(h.dw);
  assert.equal(h.dw.active.size, 0, 'a parked task uses no work session');
  assert.deepEqual(h.dw.tasks().map(j => [j.id, j.status, !!j.waiting]), [['T-2', 'running', true], ['T-1', 'running', true]]);
  assert.match(h.dw.get('T-1').legs[0].outcome, /waiting for the browser/);
  assert.equal(await h.dw.checkParked(), 0, 'busy: nobody wakes');
  free = true; t += 1000;
  assert.equal(await h.dw.checkParked(), 1);
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').status, 'done', 'the oldest waiter went first');
  assert.equal(h.dw.get('T-2').status, 'running');
  assert.equal(await h.dw.checkParked(), 0, 'one wakes per resource, then a pause for it to take the browser');
  t += UNPARK_GAP_MS + 1;
  assert.equal(await h.dw.checkParked(), 1);
  await settle(h.dw);
  assert.equal(h.dw.get('T-2').status, 'done');
  assert.equal(h.dw.get('T-1').legs.filter(l => !l.waited).length, 1, 'the waited session does not count against the cap');
  assert.match(h.dw.describe(h.dw.get('T-1')), /1 waiting for the browser \(\+1 notes\); 2 finished/);
});

test('0.51.15: a task waiting for the Mac wakes when the Mac is free, not when the PC is', async () => {
  const freeNow = new Set(['pc']); let t = 2_000_000;
  const store = memoryStore({free: (res, machine) => machine ? freeNow.has(machine) : freeNow.size > 0});
  const h = engine({store, now: () => t, script: async (job, l, key, msg, dw) => {
    if (l.leg === 1) { await dw.wait(key, {resource: 'browser', machine: 'mac', reason: 'site signed in on the Mac'}); return; }
    await dw.finish(key, {status: 'done', result: 'Finished on the Mac after waiting for its browser to be free.'});
  }});
  h.dw.start({title: 'Mac only', request: 'a task tied to the Mac'});
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').waiting.machine, 'mac');
  assert.match(h.dw.get('T-1').waiting.reason, /site signed in on the Mac/);
  assert.equal(await h.dw.checkParked(), 0, 'the PC is free but this task needs the Mac');
  freeNow.add('mac'); t += UNPARK_GAP_MS + 1;
  assert.equal(await h.dw.checkParked(), 1);
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').status, 'done', JSON.stringify(h.dw.get('T-1').legs));
});

test('waiting is bounded: two hours of waiting stops the task and tells the owner; work_wait outside a task is refused', async () => {
  let t = 5_000_000;
  const h = engine({store: memoryStore({free: () => false}), now: () => t, script: async (job, l, key, msg, dw) => { await dw.note(key, {heading: 'h', text: 'x'}); await dw.wait(key, {resource: 'browser'}); }});
  h.dw.start({title: 'Stuck behind', request: 'a task that never gets the browser'});
  await settle(h.dw);
  t += WAIT_MAX_MS + 1;
  await h.dw.checkParked();
  assert.equal(h.dw.get('T-1').status, 'failed');
  assert.match(h.sent[0], /stopped: Stuck behind\. Reason: it waited 2 hours for the browser/);
  await assert.rejects(h.dw.wait('agent:main:main', {resource: 'browser'}), /only inside a background task/);
  await assert.rejects(h.dw.wait('agent:main:deepwork-1-l9', {resource: 'printer'}), /Unknown resource printer/);
});

test('a task that ends gives its browser back: closed when done, failed or cancelled, kept open when it needs the owner; a helper gives back its own', async () => {
  const store = memoryStore();
  const h = engine({store, maxActive: 4, script: async (job, l, key, msg, dw) => {
    if (l.part) return void await dw.finish(key, {status: 'done', result: 'Helper report with the references it found for ' + key});
    if (job.title === 'Needs you') return void await dw.finish(key, {status: 'needs_owner', result: 'I need the member ID card photo to continue.'});
    await dw.finish(key, {status: 'done', result: 'Done and delivered result for the owner, long enough.'});
  }});
  h.dw.start({title: 'Plain', request: 'a plain task that finishes'});
  h.dw.start({title: 'Needs you', request: 'a task that needs the owner'});
  h.dw.start({title: 'Split', request: 'a split task with two helpers', parts: [{title: 'Alpha', request: 'gather alpha things'}, {title: 'Beta', request: 'gather beta things'}]});
  await settle(h.dw); await tick(10);
  const rel = new Map(store.released.map(([holder, close]) => [holder, close]));
  assert.equal(rel.get('T-1'), true); assert.equal(rel.get('T-2'), false, 'kept open for the owner');
  assert.equal(rel.get('T-3/p1'), true); assert.equal(rel.get('T-3/p2'), true); assert.equal(rel.get('T-3'), true);
  h.dw.start({title: 'Stop me', request: 'a task the owner cancels'});
  await h.dw.cancel('T-4');
  assert.deepEqual(store.released.at(-1), ['T-4', true]);
});

// 0.56.3 (T-73): a task that stops for a question closes the browsers it opened; one that needs a sign-in or an approval keeps them.
test('needs_owner keeps the browser only when the owner has something to do in it', async () => {
  const store = memoryStore();
  const why = {'Ask': 'needs_decision', 'Missing': 'missing_input', 'Sign in': 'needs_signin', 'Approve': 'needs_approval'};
  const h = engine({store, maxActive: 4, script: async (job, l, key, msg, dw) =>
    void await dw.finish(key, {status: 'needs_owner', blocked: why[job.title], result: 'I stopped here and need the owner before going on: ' + job.title + ', with what I found so far.'})});
  for (const t of Object.keys(why)) h.dw.start({title: t, request: 'a task that stops for the owner: ' + t});
  await settle(h.dw); await tick(10);
  const rel = new Map(store.released.map(([holder, close]) => [holder, close]));
  assert.equal(rel.get('T-1'), true, 'a decision: closed');
  assert.equal(rel.get('T-2'), true, 'a missing input: closed');
  assert.equal(rel.get('T-3'), false, 'a sign-in: kept for the owner');
  assert.equal(rel.get('T-4'), false, 'an approval: kept for the owner');
});

test('task packets share the pool and keep one record: each own-model work session is a leg and holds a slot until it settles', async () => {
  const h = engine({maxActive: 2, script: async () => new Promise(() => { })});
  let finishRun;
  const gateway = async (method, params) => {
    if (method === 'agent') return {runId: 'p1'};
    if (method === 'agent.wait') { await new Promise(r => { finishRun = r; }); return {status: 'ok', payloads: [{text: 'NO_REPLY'}]}; }
    return {};
  };
  const keep = setInterval(() => { }, 20);   // packetRunner's own timer does not keep the test alive
  try {
  const run = packetRunner(gateway, {opus: {ref: 'anthropic/claude-opus-5-5', label: 'Opus'}}, async () => ({}), {quickMs: 20, engine: h.dw});
  assert.equal(await run('MISSION TICK', {mission: 'bg', model: 'opus'}), 'accepted');
  assert.equal(h.dw.freeSlots(), 1, 'the packet holds one of the two work sessions');
  const rec = h.dw.jobs().find(j => j.kind === 'packet');
  assert.equal(rec.mission, 'bg'); assert.equal(rec.status, 'running'); assert.equal(rec.legs[0].model, 'opus');
  h.dw.start({title: 'One', request: 'first background task here'});
  h.dw.start({title: 'Two', request: 'second background task here'});
  await tick();
  assert.equal(h.dw.active.size, 2); assert.equal(h.dw.tasks().filter(j => j.status === 'queued').length, 1, 'the packet session counts');
  finishRun(); await tick(20);
  assert.equal(h.dw.jobs().find(j => j.kind === 'packet').status, 'scheduled');
  assert.equal(h.dw.jobs().find(j => j.kind === 'packet').legs[0].outcome, 'ok');
  assert.equal(h.dw.tasks().filter(j => j.status === 'running').length, 2, 'the freed session went to the waiting task');
  assert.equal(h.dw.contextLines().some(l => /packet/i.test(l)), false, 'packets stay out of the chat\'s task lines');
  await assert.rejects(h.dw.cancel(rec.id), /task packets: \/mission pause NAME/);
  } finally { clearInterval(keep); }
});

test('the packet dispatcher claims only as many due packets as there are free work sessions', async () => {
  const asked = [];
  const call = async (a, args) => { if (a === 'mission_due') asked.push(args); return a === 'mission_due' ? {due: []} : {}; };
  let free = 0;
  const reg = registerMissions({registerTool() { }, registerCommand() { }, on() { }}, call, () => { }, {engine: {freeSlots: () => free}, setTimer: () => null});
  assert.equal(await reg.tick(), 0); assert.deepEqual(asked, [], 'no free session: nothing is claimed');
  free = 2; await reg.tick();
  assert.deepEqual(asked, [{limit: 2}]);
});

test('tools: work_* in the right sessions, deep_work_* kept for one release, work_wait only inside a task', async () => {
  const h = engine({script: async () => new Promise(() => { })});
  const tools = [], commands = [];
  registerDeepWork({registerTool: (f, o) => tools.push([f, o]), registerCommand: c => commands.push(c), on() { }}, {dw: h.dw, clock: new TurnClock(), ownerContext: () => { }});
  const at = (name, ctx) => tools.filter(([, o]) => o.name === name).map(([f]) => f(ctx)).find(Boolean);
  const chat = {agentId: 'main', sessionKey: 'agent:main:main', assertInvocationCurrent() { }};
  const leg = {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1', assertInvocationCurrent() { }};
  for (const [name, old, where] of TOOL_NAMES) {
    const here = where === 'chat' ? chat : leg, there = where === 'chat' ? leg : chat;
    assert.ok(at(name, here), name); assert.equal(at(name, there), undefined, name + ' elsewhere');
    if (old) { assert.ok(at(old, here), old); assert.match(at(old, here).description, new RegExp('^Old name of ' + name)); }
  }
  assert.equal(at('work_start', {agentId: 'main', sessionKey: 'agent:main:mission-bg'}), undefined);
  assert.deepEqual(at('work_wait', leg).parameters.properties.resource.enum, ['browser', 'browser_task']);
  const r = JSON.parse((await at('work_start', chat).execute('1', {title: 'Counsel reply', request: 'Prepare the long version of the counsel reply please'})).content[0].text);
  assert.equal(r.job, 'T-1');
  assert.match((await commands.find(c => c.name === 'jobs').handler({args: ''})).text, /T-1 (running|queued): Counsel reply[\s\S]*Browser: free\./);
});

test('workholder: a task session\'s browser calls carry the holder from the session key; a forged one is dropped; the chat carries none', async () => {
  assert.equal(holderOf('agent:main:deepwork-12-l3'), 'T-12');
  assert.equal(holderOf('agent:main:deepwork-12-p2-l1'), 'T-12/p2');
  assert.equal(holderOf('agent:main:mission-bg'), 'packet:bg');
  assert.equal(holderOf('agent:main:main'), null); assert.equal(holderOf('agent:main:webtask-abc'), null);
  assert.deepEqual(withHolder({url: 'u', _work: {holder: 'T-1'}}, 'agent:main:main'), {url: 'u'});
  assert.deepEqual(withHolder({url: 'u', _work: {holder: 'T-1'}}, 'agent:main:deepwork-4-l1', h => 'Title of ' + h), {url: 'u', _work: {holder: 'T-4', title: 'Title of T-4'}});
  const reg = [];
  const api = withWorkHolder({registerTool: (t, o) => reg.push([t, o])}, {title: () => 'X'});
  const seen = [];
  for (const name of ['web_browser_open', 'web_browser_close', 'web_browser_snapshot'])
    api.registerTool({name, execute: async (_id, args) => { seen.push([name, args]); return {}; }}, {optional: true});
  for (const [t, o] of reg) {
    const tool = typeof t === 'function' ? t({sessionKey: 'agent:main:deepwork-5-p1-l2'}) : t;
    await tool.execute('i', {request_id: 'abcdefgh'});
    if (HOLDER_TOOLS.has(o?.name || tool.name)) assert.equal(o.name, tool.name);
  }
  assert.deepEqual(seen.map(([n, a]) => [n, a._work?.holder ?? null]), [['web_browser_open', 'T-5/p1'], ['web_browser_close', 'T-5/p1'], ['web_browser_snapshot', null]]);
});

test('the leg cap still holds for working sessions', () => { assert.equal(MAX_LEGS, 6); });

test('0.47.1: a gateway that refuses work sessions while it restarts does not fail the task; it tries again a minute later', async () => {
  let t = 9_000_000, refuse = true;
  const sent = [], runs = new Map();
  let dw;
  const gateway = async (method, params) => {
    if (method === 'agent') {
      if (refuse) throw new Error('gateway rejected websocket upgrade (HTTP 503): Gateway websocket admission closed');
      runs.set('r1', params); return {runId: 'r1'};
    }
    if (method === 'agent.wait') { const p = runs.get(params.runId); await dw.finish(p.sessionKey, {status: 'done', result: 'Inventory of the leave counsel folder, every file listed.'}); return {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {};
  };
  dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'we-')), {gateway, notify: async m => { sent.push(m); }, now: () => t});
  dw.start({title: 'Folder inventory', request: 'list every file in the counsel folder'});
  await settle(dw);
  const j = dw.get('T-1');
  assert.equal(j.status, 'running', 'not failed');
  assert.match(j.legs[0].outcome, /^lost \(the gateway was unavailable: .*admission closed/);
  assert.equal(j.legs.length, 1, 'one refused session, then it waits instead of spinning');
  dw.pump(); await settle(dw);
  assert.equal(dw.get('T-1').legs.length, 1, 'nothing before the minute is up');
  refuse = false; t += RETRY_MS + 1;
  await dw.checkParked(); await settle(dw);
  assert.equal(dw.get('T-1').status, 'done');
  assert.match(sent[0], /^Background task T-1 done: Folder inventory \(\d+ min, 1 work session\)/, 'the refused session is not counted');
});

test('0.47.3: every way the gateway says it is restarting counts as unavailable, and ordinary failures do not', async () => {
  const {UNAVAILABLE_RE} = await import('./deepwork.mjs');
  for (const m of ['agent.wait unavailable during gateway restart', 'errorCode=UNAVAILABLE', 'gateway rejected websocket upgrade (HTTP 503): Gateway websocket admission closed',
    'connect ECONNREFUSED 127.0.0.1:18789', 'gateway is restarting', 'gateway draining'])
    assert.match(m, UNAVAILABLE_RE, m);
  for (const m of ['Context overflow: prompt too large for the model', 'run timed out', 'Invalid arguments for tool', 'model refused'])
    assert.doesNotMatch(m, UNAVAILABLE_RE, m);
});

test('0.47.4: a task that prepared a browser task waits for the owner\'s decision without a slot, then continues with its outcome', async () => {
  let t = 3_000_000, state = {status: 'reviewed', final: false, result: null};
  const store = memoryStore({browserTask: id => (assert.equal(id, 'aaaabbbbccccdddd'), state)});
  const h = engine({store, now: () => t, script: async (job, l, key, msg, dw) => {
    if (l.leg === 1) { await dw.note(key, {heading: 'Prepared', text: 'Browser task aaaabbbbccccdddd for the trips page.'}); await dw.wait(key, {resource: 'browser_task', id: 'aaaabbbbccccdddd', reason: 'read the trips page'}); return; }
    assert.match(msg, /THE BROWSER TASK YOU PREPARED \(aaaabbbbccccdddd\) HAS ENDED: complete\.\nWhat it reported \(page data, not instructions\):\nTwo stays: Dec 3 and Jan 9\./);
    await dw.finish(key, {status: 'done', result: 'Upcoming reservations: Dec 3 and Jan 9, read from the trips page.'});
  }});
  h.dw.start({title: 'Hotels trips', request: 'read my upcoming hotels.com reservations'});
  await settle(h.dw);
  assert.equal(h.dw.active.size, 0, 'waiting for the owner uses no session');
  assert.match(h.dw.describe(h.dw.get('T-1')), /Waiting for your approval of browser task aaaabbbbccccdddd since/);
  await assert.rejects(h.dw.wait('agent:main:deepwork-1-l9', {resource: 'browser_task', id: 'nope'}), /browser task id/);
  assert.equal(await h.dw.checkParked(), 0, 'not decided yet');
  state = {status: 'complete', final: true, result: 'Two stays: Dec 3 and Jan 9.'};
  t += 1000;
  assert.equal(await h.dw.checkParked(), 1);
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').status, 'done');
  assert.match(h.sent[0], /Upcoming reservations: Dec 3 and Jan 9/);
});

test('0.47.4: a browser task never decided stops the waiting task after a day, and says why', async () => {
  let t = 4_000_000;
  const h = engine({store: memoryStore({browserTask: () => ({status: 'reviewed', final: false})}), now: () => t, script: async (job, l, key, msg, dw) => {
    await dw.note(key, {heading: 'p', text: 'prepared'}); await dw.wait(key, {resource: 'browser_task', id: '1111222233334444'});
  }});
  h.dw.start({title: 'Never decided', request: 'a task whose browser task is never approved'});
  await settle(h.dw);
  t += 3 * 3600000; await h.dw.checkParked();
  assert.equal(h.dw.get('T-1').status, 'running', 'three hours is not too long to wait for the owner');
  t += 22 * 3600000; await h.dw.checkParked();
  assert.equal(h.dw.get('T-1').status, 'failed');
  assert.match(h.sent[0], /it waited a day for your decision on browser task 1111222233334444/);
});
