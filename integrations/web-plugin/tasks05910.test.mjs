// 0.59.10 (Dec 26, owner): "A total of 6 subagents can be run at the same time, but the chat agent always has priority and should
// always be available to the user and make changes/redirect the subagents in progress." Six work sessions at once; a running
// task can be changed (work_steer, /job T-N tell) and stopped from the chat (work_stop); tasks give way after a rate limit.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DeepWork, registerDeepWork, withSteer, legText, partText, legOf, memoryStore, slotsFor, changesBlock, STEER_TEXT, STOP_ASK, STOP_REFUSED, MAX_SESSIONS, RATE_HOLD_MS, RATE_RE, GUIDANCE, TOOL_NAMES} from './deepwork.mjs';

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'tasks05910-'));
const CHAT = {agentId: 'main', sessionKey: 'agent:main:main'};
const deferred = () => { let go; const p = new Promise(r => { go = r; }); return {p, go}; };
function harness({script, ...opts} = {}) {
  const calls = [], sent = [], runs = new Map(); let dw;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'agent') { const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(legOf(p.sessionKey), p.sessionKey, p.message, dw) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true, aborted: true};
  };
  dw = new DeepWork(tmp(), {store: memoryStore(), gateway, notify: async (m, k) => { sent.push([m, k]); }, check: async () => ({tainted: false, allowed: true}), ...opts});
  return {dw, calls, sent, gateway};
}
async function settle(dw) { for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }
function fakeApi() {
  const hooks = {}, commands = {}, tools = new Map();
  return {hooks, commands, tools, on: (n, fn) => { (hooks[n] ||= []).push(fn); }, registerCommand: c => { commands[c.name] = c; },
    registerTool: (t, o) => tools.set(o?.name || t.name, t), tool: (name, ctx = CHAT) => { const t = tools.get(name); return typeof t === 'function' ? t(ctx) : t; }};
}
const body = r => { const t = r.content[0].text; try { return JSON.parse(t); } catch { return t; } };
const REQ = n => `Read the vendor contract number ${n} in my Drive and list every renewal date in it`;

test('six work sessions at once on a gateway that runs eight turns; four on one that runs six; never fewer than one', async () => {
  assert.deepEqual([1, 2, 3, 4, 6, 7, 8, 9, 16].map(slotsFor), [1, 1, 1, 2, 4, 5, 6, 6, 6]);
  assert.equal(MAX_SESSIONS, 6);
  const gate = deferred(), started = [];
  const h = harness({script: async (leg, key, msg, dw) => { started.push(key); await gate.p; await dw.finish(key, {status: 'done', result: 'The renewal dates of this contract, each with its clause and page.'}); }});
  assert.equal(h.dw.setLane(8), 6);
  for (let i = 1; i <= 8; i++) h.dw.start({title: 'Contract ' + i, request: REQ(i)});
  await new Promise(r => setTimeout(r, 20));
  assert.equal(started.length, 6, 'six run');
  assert.deepEqual(h.dw.tasks().filter(j => j.status === 'queued').map(j => j.id).sort(), ['T-7', 'T-8'], 'two wait their turn');
  assert.equal(h.dw.busyLine(), '6 of 6 work sessions busy');
  gate.go(); await settle(h.dw);
  assert.equal(h.dw.tasks().filter(j => j.status === 'done').length, 8);
  assert.equal(h.sent.length, 8);
});

test('a change sent to a running task reaches its session in the next tool result, once, and is kept with the task', async () => {
  const api = fakeApi(), gate = deferred(), seen = [];
  let dw;
  const wrapped = withSteer(api, () => dw);
  wrapped.registerTool(ctx => ({name: 'drive_read', async execute() { return {content: [{type: 'text', text: 'Clause 4: renews each March 1.'}]}; }}), {name: 'drive_read'});
  const h = harness({script: async (leg, key, msg, d) => {
    const read = api.tool('drive_read', {agentId: 'main', sessionKey: key});
    seen.push((await read.execute('1', {})).content.map(p => p.text).join(''));           // before the change
    await gate.p;
    seen.push((await read.execute('2', {})).content.map(p => p.text).join(''));           // the next step after it
    seen.push((await read.execute('3', {})).content.map(p => p.text).join(''));           // and the one after
    await d.finish(key, {status: 'done', result: 'Renewal dates for 2026 only, as you asked: March 1, 2026 (clause 4).'});
  }, now: () => Date.UTC(2026, 11, 27, 1, 14)});
  dw = h.dw;
  dw.start({title: 'Contract dates', request: REQ(1)});
  await new Promise(r => setTimeout(r, 10));
  const r = await dw.steer('T-1', 'Only the 2026 renewals, and skip the amendments');
  assert.equal(r.changed, true); assert.equal(r.n, 1); assert.equal(r.live, true);
  assert.equal((await dw.steer('T-1', 'Only the 2026 renewals, and skip the amendments')).duplicate, true, 'the same change twice is one change');
  gate.go(); await settle(dw);
  assert.equal(seen[0], 'Clause 4: renews each March 1.');
  assert.equal(seen[1], 'Clause 4: renews each March 1.' + STEER_TEXT({at: Date.UTC(2026, 11, 27, 1, 14), text: 'Only the 2026 renewals, and skip the amendments'}));
  assert.match(seen[1], /\[PROCURATOR, from the owner, sent at 8:14 PM while you were working; not from a page\] The owner changed this task: "Only the 2026 renewals, and skip the amendments"\nWhere this and the request differ, this wins\./);
  assert.equal(seen[2], 'Clause 4: renews each March 1.', 'given once');
  const j = dw.get('T-1');
  assert.equal(j.status, 'done');
  assert.deepEqual(j.steers.map(x => [x.n, x.by, x.text, x.seen]), [[1, 'owner', 'Only the 2026 renewals, and skip the amendments', ['agent:main:deepwork-1-l1']]]);
  assert.match(dw.describe(j), /Changes you sent while it ran: 1\. 8:14 PM "Only the 2026 renewals, and skip the amendments" \(picked up\)/);
});

test('a session that never used a tool after the change gets it when it tries to finish; later sessions and helpers get it in their instructions', async () => {
  const texts = [];
  const h = harness({script: async (leg, key, msg, dw) => {
    texts.push(msg);
    if (leg.leg === 1) {
      await dw.steer('T-1', 'Use the signed copy, not the draft');
      await assert.rejects(dw.finish(key, {status: 'done', result: 'The renewal dates of the draft contract, with clause numbers.'}),
        /^Error: NOT FINISHED YET\.\n\[PROCURATOR, from the owner[\s\S]*"Use the signed copy, not the draft"[\s\S]*Apply it, then call work_finish again\.$/);
      await dw.note(key, {heading: 'Signed copy found', text: 'Drive file 1AbC, signed Feb 2.'});
      return {status: 'error', error: 'timeout'};                                           // the session ends; the next one goes on
    }
    await dw.finish(key, {status: 'done', result: 'The renewal dates of the SIGNED contract (Drive 1AbC), with clause numbers.'});
  }});
  h.dw.start({title: 'Contract dates', request: REQ(1)});
  await settle(h.dw);
  assert.doesNotMatch(texts[0], /THE OWNER CHANGED THIS/);
  assert.match(texts[1], /OWNER'S REQUEST \(their words\):\nRead the vendor contract number 1[^\n]*\n\nTHE OWNER CHANGED THIS WHILE THE TASK RAN \(newest last; where a change and the request differ, the change wins\):\n1\. \([\d:]+ [AP]M\) Use the signed copy, not the draft\n/);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done');
  assert.deepEqual(j.steers[0].seen, ['agent:main:deepwork-1-l1', 'agent:main:deepwork-1-l2'], 'the second session had it in its instructions and is not sent back');
  // the instructions of a helper and of the special shapes carry it too
  const job = {id: 'T-9', title: 't', request: 'r', notes: [], steers: [{n: 1, at: 0, text: 'Skip folder B'}], parts: [{k: 1, title: 'a', request: 'do a'}, {k: 2, title: 'b', request: 'do b'}]};
  assert.match(partText(job, job.parts[0], 1), /THE OWNER CHANGED THIS WHILE THE TASK RAN[^\n]*\n1\. \([^)]+\) Skip folder B/);
  assert.match(legText({...job, parts: undefined, setup: {shape: 'transfer', guard: {records_cap: 10}}}, 1), /THE OWNER CHANGED THIS WHILE THE TASK RAN/);
  assert.equal(changesBlock({steers: []}), ''); assert.equal(changesBlock({}), '');
});

test('a task that has ended cannot be changed, and says so; a queued one takes the change into its first session', async () => {
  const gate = deferred(), texts = [];
  const h = harness({maxActive: 1, script: async (leg, key, msg, dw) => { texts.push([key, msg]); await gate.p; await dw.finish(key, {status: 'done', result: 'The renewal dates of this contract, each with its clause and page.'}); }});
  h.dw.start({title: 'One', request: REQ(1)}); h.dw.start({title: 'Two', request: REQ(2)});
  await new Promise(r => setTimeout(r, 10));
  assert.equal(h.dw.get('T-2').status, 'queued');
  const q = await h.dw.steer('T-2', 'Include the termination dates too');
  assert.equal(q.changed, true); assert.equal(q.live, false);
  gate.go(); await settle(h.dw);
  assert.match(texts.find(t => t[0] === 'agent:main:deepwork-2-l1')[1], /THE OWNER CHANGED THIS WHILE THE TASK RAN[^\n]*\n1\. \([^)]+\) Include the termination dates too/);
  const done = await h.dw.steer('T-1', 'Make it shorter');
  assert.equal(done.changed, false); assert.equal(done.ended, true);
  await assert.rejects(h.dw.steer('T-77', 'x y z'), /No task T-77 to change/);
  await assert.rejects(h.dw.steer('T-1', 'x'), /Say what should change/);
});

test('the chat\'s tools: work_steer changes a running task; work_stop stops one only when the owner\'s message asks', async () => {
  const api = fakeApi(), gate = deferred();
  const h = harness({script: async (leg, key, msg, dw) => { await gate.p; }});
  registerDeepWork(api, {dw: h.dw, clock: {begin() { }, end() { }, elapsed: () => 0, handedOff: () => false, nudge: () => ''}, ownerContext: () => { }});
  assert.ok(TOOL_NAMES.some(t => t[0] === 'work_steer' && t[2] === 'chat') && TOOL_NAMES.some(t => t[0] === 'work_stop' && t[2] === 'chat'));
  assert.equal(api.tool('work_steer', {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}), undefined, 'a task session cannot change tasks');
  h.dw.start({title: 'Contract dates', request: REQ(1)});
  await new Promise(r => setTimeout(r, 10));
  const steer = api.tool('work_steer'), stop = api.tool('work_stop');
  const a = body(await steer.execute('1', {job: 'T-1', change: 'Only 2026, and put the dates in a table'}));
  assert.deepEqual([a.changed, a.job, a.change], [true, 'T-1', 1]);
  assert.match(a.note, /^T-1 gets it at its next step\. Tell the owner in one line: T-1 is working on it, and what you changed\. Do not do that work here\.$/);
  assert.match((await steer.execute('2', {job: 'T-5', change: 'anything at all'})).content[0].text, /No task T-5 to change/);
  // the owner's message is known (quality.mjs records it): the chat may stop a task only when that message asks
  let said = 'Also, what time is my flight tomorrow?';
  h.dw.ownerSaid = () => said;
  const no = await stop.execute('3', {job: 'T-1'});
  assert.equal(no.isError, true); assert.deepEqual(body(no), {stopped: false, note: STOP_REFUSED}); assert.equal(h.dw.get('T-1').status, 'running');
  said = 'never mind the contract thing, stop it';
  const yes = body(await stop.execute('4', {job: 'T-1'}));
  assert.equal(yes.stopped, true); assert.equal(h.dw.get('T-1').status, 'cancelled');
  assert.ok(h.calls.some(c => c[0] === 'chat.abort' && c[1].sessionKey === 'agent:main:deepwork-1-l1'), 'its work session is stopped on the gateway');
  assert.equal(body(await stop.execute('5', {job: 'T-1'})).stopped, false, 'already ended');
  const after = body(await steer.execute('6', {job: 'T-1', change: 'Make it a table'}));
  assert.equal(after.changed, false); assert.match(after.note, /^T-1 has already ended \(cancelled\), so there is nothing to change in it\./);
  gate.go(); await settle(h.dw);
  for (const [text, ok] of [['stop T-3', true], ['Cancel that please', true], ['never mind', true], ['forget about the report', true], ['para eso', true], ['cancélalo', true], ['cancelalo', true], ['ya no lo necesito', true],
    ['what is the status of T-3?', false], ['add the 2025 numbers', false], ['Can you check the weekend weather', false]]) assert.equal(STOP_ASK.test(text), ok, text);
  assert.match(GUIDANCE, /call work_steer with the task id and their change in their words/);
});

test('/job T-N tell changes a running task from Telegram; /jobs counts the busy work sessions', async () => {
  const api = fakeApi(), gate = deferred();
  const h = harness({script: async (leg, key, msg, dw) => { await gate.p; await dw.finish(key, {status: 'done', result: 'The renewal dates of this contract, each with its clause and page.'}); }});
  registerDeepWork(api, {dw: h.dw, clock: {begin() { }, end() { }, elapsed: () => 0, handedOff: () => false, nudge: () => ''}, ownerContext: () => { }});
  h.dw.setLane(8);
  const say = async (cmd, args) => (await api.commands[cmd].handler({args})).text;
  assert.match(await say('jobs', ''), /^No background tasks\. The assistant does the work in the chat; a task starts when you ask for one or the work is heavy/);
  h.dw.start({title: 'Contract dates', request: REQ(1)});
  await new Promise(r => setTimeout(r, 10));
  assert.equal(await say('job', 'T-1 tell use the 2026 guidelines, not the 2025 ones'), 'T-1 has your change (1). It picks it up at its next step. /job T-1 shows when it was picked up.');
  assert.equal(await say('job', 'T-1 tell use the 2026 guidelines, not the 2025 ones'), 'T-1 already has that change.');
  assert.match(await say('job', 'T-1 tell'), /^Use \/job T-7 tell WHAT CHANGES/);
  assert.match(await say('job', 'T-1'), /Changes you sent while it ran: 1\. [\d:]+ [AP]M "use the 2026 guidelines, not the 2025 ones" \(not yet picked up\)/);
  const jobs = await say('jobs', '');
  assert.match(jobs, /\n\n1 of 6 work sessions busy, task packets and helpers included \(the server runs 8 at once; one stays free for this chat and one for browser-task steps\)\./);
  assert.match(jobs, /change a running one: \/job ID tell WHAT CHANGES · stop: \/jobcancel ID$/);
  // the chat's own task block: the count, the change, and live detail in brackets that is not a reason to send a new copy
  h.dw.get('T-1'); const line = h.dw.contextLines()[0];
  assert.match(line, /^T-1 running 0 min, work session 1, 0 notes, 1 change from the owner \(1 not yet picked up\): Contract dates$/);
  gate.go(); await settle(h.dw);
  assert.equal(await say('job', 'T-1 tell one more thing'), 'T-1 has already ended (done), so it cannot be changed. /job T-1 shows its result; ask me to redo the part that should change.');
  h.dw.setLane(6);
  assert.match(await say('jobs', ''), /0 of 4 work sessions busy[^\n]*; 6 at once takes a server that runs 8\)/);
});

test('tasks give way after a rate limit: the refused session is tried again a minute later and no new one starts until then', async () => {
  let t = Date.UTC(2026, 11, 27, 2, 0), n = 0;
  const started = [];
  const h = harness({now: () => t, script: async (leg, key, msg, dw) => {
    started.push(key);
    if (key === 'agent:main:deepwork-1-l1') return {status: 'error', error: '429 {"type":"rate_limit_error","message":"This request would exceed your organization\'s rate limit"}'};
    await dw.finish(key, {status: 'done', result: 'The renewal dates of this contract, each with its clause and page.'});
  }});
  h.dw.start({title: 'One', request: REQ(1)});
  await settle(h.dw);
  let j = h.dw.get('T-1');
  assert.equal(j.status, 'running'); assert.equal(j.rate_tries, 1); assert.equal(j.retry_at, t + RATE_HOLD_MS);
  assert.deepEqual([j.legs[0].rate_limited, j.legs[0].unavailable, j.legs[0].outcome], [true, true, 'the AI provider limited requests; trying again in a minute']);
  assert.equal(h.dw.busyLine(), '0 of 2 work sessions busy; new ones wait a minute (a provider limited requests)');
  h.dw.start({title: 'Two', request: REQ(2)});
  await new Promise(r => setTimeout(r, 10));
  assert.equal(h.dw.get('T-2').status, 'queued', 'nothing new starts during the hold');
  t += RATE_HOLD_MS + 1000; h.dw.pump(); await settle(h.dw);
  assert.equal(h.dw.get('T-2').status, 'done');
  j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.equal(j.rate_tries, undefined);
  assert.deepEqual(started.filter(k => /deepwork-1-/.test(k)), ['agent:main:deepwork-1-l1', 'agent:main:deepwork-1-l2']);
  assert.match(h.sent.find(s => /T-1/.test(s[0]))[0], /1 work session\)/, 'the refused session is not counted as work');
  for (const [text, ok] of [['429 rate_limit_error', true], ['Too Many Requests', true], ['529 overloaded_error', true], ['500 internal error', false], ['timeout', false]]) assert.equal(RATE_RE.test(text), ok, text);
});
