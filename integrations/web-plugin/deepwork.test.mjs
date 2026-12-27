import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DeepWork, TurnClock, withTurnClock, registerDeepWork, turnWork, legText, legOf, jobIdOf, GUIDANCE, NUDGE_MS, memoryStore} from './deepwork.mjs';
import {sessionKind} from './recall.mjs';
import {retireSession} from './directrun.mjs';

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'deepwork-'));

// A fake gateway whose "model" is a script per leg: script(leg, sessionKey, message, dw) runs when the leg is awaited and
// returns the agent.wait answer ({status:'ok', payloads:[...]} / {status:'error', error} / {status:'ok', unknownRun:true}).
// 0.47.0: tasks live in a store; two harnesses on the same directory share one memory store (a gateway restart).
const STORES = new Map();
const storeFor = dir => STORES.get(dir) || STORES.set(dir, memoryStore()).get(dir);
function harness({script, agentError = null, dirFn = tmp, ...opts} = {}) {
  const calls = [], sent = [];
  let dw;
  const runs = new Map();
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'agent') {
      if (agentError) { const e = agentError(params); if (e) throw e; }
      const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'};
    }
    if (method === 'agent.wait') {
      const p = runs.get(params.runId); const leg = legOf(p.sessionKey);
      return await script(leg.leg, p.sessionKey, p.message, dw) ?? {status: 'ok', payloads: [{text: 'DONE'}]};
    }
    return {ok: true};
  };
  const dir = dirFn();
  dw = new DeepWork(dir, {store: storeFor(dir), gateway, notify: async (m, k) => { sent.push([m, k]); }, check: opts.check ?? (async () => ({tainted: false, allowed: true})), ...opts});
  return {dw, calls, sent, gateway};
}
async function settle(dw) { for (let i = 0; i < 50 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }

test('handoff: a job runs in its own session with an explicit run timeout, saves notes, finishes and is sent to the owner', async () => {
  const h = harness({script: async (leg, key, msg, dw) => {
    assert.match(msg, /OWNER'S REQUEST \(their words\):\nReview the Hale emails/);
    await dw.note(key, {heading: 'Hale Nov 17 email', text: 'Six questions; msg id <abc@x>.'});
    await dw.finish(key, {status: 'done', result: 'Here is the full counsel reply with all six answers and the Doc link https://docs.google.com/document/d/x'});
  }});
  const {job} = h.dw.start({title: 'leave counsel reply', request: 'Review the Hale emails and the ChatGPT chats and draft my reply'});
  assert.equal(job.status, 'running');
  await settle(h.dw);
  const agent = h.calls.find(c => c[0] === 'agent')[1];
  assert.equal(agent.sessionKey, 'agent:main:deepwork-1-l1');
  assert.equal(agent.timeout, 1200);
  assert.equal(agent.deliver, false);
  assert.ok(h.calls.some(c => c[0] === 'sessions.delete' && c[1].key === 'agent:main:deepwork-1-l1'), 'the leg session is retired (frees its worker set)');
  const done = h.dw.get('T-1');
  assert.equal(done.status, 'done'); assert.equal(done.notes.length, 1); assert.equal(done.delivered, true);
  assert.equal(h.sent.length, 1);
  assert.match(h.sent[0][0], /^Background task T-1 done: leave counsel reply \(\d+ min, 1 work session\)\.\n\nHere is the full counsel reply/);
});

test('a leg that runs out of time is followed by a new leg that starts from the saved notes, not from scratch', async () => {
  const seen = [];
  const h = harness({script: async (leg, key, msg, dw) => {
    seen.push(msg);
    if (leg === 1) { await dw.note(key, {heading: 'iCloud read', text: 'Four firm emails, Nov 14-17.'}); return {status: 'error', error: 'timeout'}; }
    await dw.finish(key, {status: 'done', result: 'Final draft built on the iCloud findings from the first session, with every source cited.'});
  }});
  h.dw.start({title: 'Deep review', request: 'Do a deep search of everything about the Nov 17 ER visit'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.legs.length, 2);
  assert.match(j.legs[0].outcome, /error: timeout/);
  assert.equal(j.legs[0].notes_added, 1);
  assert.match(seen[1], /NOTES SAVED SO FAR \(checkpoints from earlier legs; trust them and do not redo that work\):\n### iCloud read \(leg 1\)\nFour firm emails/);
  assert.equal(h.calls.find(c => c[0] === 'agent' && c[1].sessionKey.endsWith('-l2'))[1].sessionKey, 'agent:main:deepwork-1-l2', 'a fresh session per leg');
  assert.equal(h.sent.length, 1); assert.match(h.sent[0][0], /2 work sessions/);
});

test('after a gateway restart, a job that was running resumes in a new leg from its notes (nothing is lost)', async () => {
  const dir = tmp();
  // Process 1: the job is running and has saved a note when the gateway dies mid-leg.
  const first = harness({dirFn: () => dir, script: async (leg, key, msg, dw) => { await dw.note(key, {heading: 'Drive folder read', text: 'leave Counsel / Intake Files: 9 files.'}); return new Promise(() => { }); }});
  first.dw.start({title: 'Survives restart', request: 'Read the whole leave counsel folder and summarize it'});
  await new Promise(r => setTimeout(r, 30));
  assert.equal(first.dw.get('T-1').legs[0].outcome, 'running');
  await first.dw.flushAll();
  // Process 2: a fresh plugin instance on the same files.
  const second = harness({dirFn: () => dir, script: async (leg, key, msg, dw) => {
    assert.equal(leg, 2); assert.match(msg, /Drive folder read/);
    await dw.finish(key, {status: 'done', result: 'Summary of all nine files in the leave counsel folder, continued after the restart.'});
  }});
  await second.dw.sweep();
  await settle(second.dw);
  const j = second.dw.get('T-1');
  assert.equal(j.legs[0].outcome, 'lost (the gateway restarted)');
  assert.equal(j.status, 'done'); assert.equal(j.notes.length, 1); assert.equal(second.sent.length, 1);
});

test('a job that makes no progress twice in a row stops and tells the owner what it had', async () => {
  // 0.59.10: "overloaded" and a rate limit are waited out for a minute first (tasks05910.test.mjs); this is any other failure
  const h = harness({script: async () => ({status: 'error', error: 'the model returned nothing'})});
  h.dw.start({title: 'Stuck job', request: 'Something that cannot be done at all today'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'failed'); assert.equal(j.legs.length, 2);
  assert.match(h.sent[0][0], /^Background task T-1 stopped: Stuck job\. Reason: two work sessions in a row saved nothing new/);
});

test('legs are capped, and each leg that saves something keeps the job alive until then', async () => {
  const h = harness({maxLegs: 3, script: async (leg, key, msg, dw) => { await dw.note(key, {heading: 'step ' + leg, text: 'more'}); return {status: 'error', error: 'timeout'}; }});
  h.dw.start({title: 'Endless', request: 'A request that keeps finding more to read'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'failed'); assert.equal(j.legs.length, 3);
  assert.match(j.error, /all 3 work sessions/);
  assert.match(h.sent[0][0], /What it saved before stopping:\n- step 1\n- step 2\n- step 3/);
});

test('a gateway that refuses the per-run timeout still runs the job, without it', async () => {
  const h = harness({agentError: p => 'timeout' in p ? new Error('invalid agent params: at root: unexpected property "timeout"') : null,
    script: async (leg, key, msg, dw) => { await dw.finish(key, {status: 'done', result: 'Finished without the per-run timeout parameter on this gateway.'}); }});
  h.dw.start({title: 'Old gateway', request: 'Run on a gateway that has no timeout parameter'});
  await settle(h.dw);
  const agents = h.calls.filter(c => c[0] === 'agent');
  assert.equal(agents.length, 2); assert.equal(agents[1][1].timeout, undefined);
  assert.equal(agents[0][1].idempotencyKey, agents[1][1].idempotencyKey, 'same key: a run that did start is not started twice');
  assert.equal(h.dw.timeoutParam, false); assert.equal(h.dw.get('T-1').status, 'done');
});

test('a leg that ends normally with a full answer but never called deep_work_finish: that answer is the result', async () => {
  const long = 'Dear Hale & Morgan attorneys,\n' + 'A complete letter body. '.repeat(40);
  const h = harness({script: async () => ({status: 'ok', payloads: [{text: long}]})});
  h.dw.start({title: 'Forgot to finish', request: 'Draft the full letter to the firm please'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.equal(j.legs.length, 1); assert.match(j.result, /^Dear Hale/);
});

test('health results are never saved in background work, and the check fails closed', async () => {
  const h = harness({check: async text => /LDL/.test(text) ? {tainted: true, allowed: true, label_kinds: ['health']} : {tainted: false, allowed: true}, script: async () => new Promise(() => { })});
  h.dw.start({title: 'Labs', request: 'Look at my labs and summarize them'});
  await new Promise(r => setTimeout(r, 20));
  const key = 'agent:main:deepwork-1-l1';
  await assert.rejects(h.dw.note(key, {heading: 'Labs', text: 'LDL 162 mg/dL (H)'}), /labeled health details.*Nothing was saved/);
  await assert.rejects(h.dw.finish(key, {status: 'done', result: 'Your LDL was 162 mg/dL, flagged high by Acmelab.'}), /labeled health details/);
  assert.equal(h.dw.get('T-1').notes.length, 0);
  const closed = harness({check: async () => { throw new Error('broker down'); }, script: async () => new Promise(() => { })});
  closed.dw.start({title: 'Closed', request: 'Any request at all for this test'});
  await new Promise(r => setTimeout(r, 20));
  await assert.rejects(closed.dw.note(key, {heading: 'x', text: 'ordinary text'}), /health-data check could not run.*nothing was saved/);
});

test('notes belong to the session\'s own job: a chat session or a forged key cannot write them', async () => {
  const h = harness({script: async () => new Promise(() => { })});
  h.dw.start({title: 'Mine', request: 'A request for ownership checks'});
  await assert.rejects(h.dw.note('agent:main:main', {heading: 'x', text: 'y'}), /only inside a background task/);
  await assert.rejects(h.dw.note('agent:main:deepwork-99-l1', {heading: 'x', text: 'y'}), /Unknown task T-99/);
  assert.deepEqual(legOf('agent:main:deepwork-12-l3'), {id: 'T-12', leg: 3, part: null});
  assert.deepEqual(legOf('agent:main:deepwork-12-p4-l2'), {id: 'T-12', leg: 2, part: 4});
  assert.equal(legOf('agent:main:deepwork-12-p0-l2'), null);
  assert.equal(legOf('agent:main:deepwork-12-l3:evil'), null);
  assert.equal(jobIdOf('dw-7'), 'T-7'); assert.equal(jobIdOf('7'), 'T-7'); assert.equal(jobIdOf('T-7; rm -rf'), null);
});

test('at most two jobs work at once; the third waits its turn, and the same request is not started twice', async () => {
  const release = [];
  const h = harness({script: async (leg, key, msg, dw) => { await new Promise(r => release.push(r)); await dw.finish(key, {status: 'done', result: 'Finished job result text for ' + key}); }});
  h.dw.start({title: 'one', request: 'first long request here'});
  h.dw.start({title: 'two', request: 'second long request here'});
  const third = h.dw.start({title: 'three', request: 'third long request here'});
  assert.equal(third.job.status, 'queued');
  assert.equal(h.dw.start({title: 'again', request: 'third long request here'}).duplicate, true);
  await new Promise(r => setTimeout(r, 20));
  assert.equal(release.length, 2);
  release.shift()();
  for (let i = 0; i < 20 && release.length < 2; i++) await new Promise(r => setTimeout(r, 10));
  assert.equal(h.dw.get('T-3').status, 'running');
  while (release.length) { release.shift()(); await new Promise(r => setTimeout(r, 10)); }
  await settle(h.dw);
  assert.deepEqual(h.dw.jobs().map(j => j.status), ['done', 'done', 'done']);
});

test('/jobcancel stops the running leg and keeps the notes; nothing is sent afterwards', async () => {
  const h = harness({script: async (leg, key, msg, dw) => { await dw.note(key, {heading: 'kept', text: 'a finding'}); return new Promise(() => { }); }});
  h.dw.start({title: 'Cancel me', request: 'A request the owner will cancel'});
  await new Promise(r => setTimeout(r, 30));
  const r = await h.dw.cancel('T-1');
  assert.equal(r.job.status, 'cancelled');
  assert.ok(h.calls.some(c => c[0] === 'chat.abort' && c[1].sessionKey === 'agent:main:deepwork-1-l1'));
  assert.equal(h.dw.get('T-1').notes.length, 1); assert.equal(h.sent.length, 0);
});

function plugin({exclude = null, now} = {}) {
  const tools = [], commands = [], hooks = {};
  const api = {registerTool: (f, o) => tools.push([f, o]), registerCommand: c => commands.push(c), on: (n, f) => { hooks[n] = f; }};
  const h = harness({script: async () => new Promise(() => { })});
  const clock = new TurnClock(now);
  registerDeepWork(api, {dw: h.dw, clock, ownerContext: () => { }, exclude});
  const tool = (name, ctx) => tools.find(([, o]) => o.name === name)[0](ctx);
  return {tools, commands, hooks, h, clock, tool};
}

test('tools: start/status/get only in the owner\'s chat; note/finish only inside a job; nothing for other agents', async () => {
  const p = plugin();
  const chat = {agentId: 'main', sessionKey: 'agent:main:main'}, leg = {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'};
  assert.ok(p.tool('deep_work_start', chat)); assert.equal(p.tool('deep_work_start', leg), undefined, 'a job cannot start another job');
  assert.ok(p.tool('deep_work_note', leg)); assert.equal(p.tool('deep_work_note', chat), undefined);
  assert.equal(p.tool('deep_work_start', {agentId: 'phone', sessionKey: 'agent:phone:main'}), undefined);
  assert.equal(p.tool('deep_work_start', {agentId: 'main', sessionKey: 'agent:main:mission-bg'}), undefined);
  assert.deepEqual(p.commands.map(c => c.name).sort(), ['job', 'jobcancel', 'jobs']);
  const out = await p.tool('deep_work_start', chat).execute('1', {title: 'Counsel reply', request: 'Prepare the long version of the counsel reply please'});
  const r = JSON.parse(out.content[0].text);
  assert.equal(r.job, 'T-1'); assert.match(r.note, /Do not do the work in this turn/);
  assert.equal(p.clock.handedOff('agent:main:main'), true);
});

test('every chat turn carries the hand-off rule; running jobs ride along with the current message', async () => {
  const p = plugin();
  const ctx = {agentId: 'main', sessionKey: 'agent:main:main'};
  let r = p.hooks.before_prompt_build({}, ctx);
  assert.equal(r.appendSystemContext, GUIDANCE); assert.equal(r.appendContext, undefined);
  p.h.dw.start({title: 'Visible job', request: 'Something long running in the background'});
  r = p.hooks.before_prompt_build({}, ctx);
  assert.match(r.appendContext, /BACKGROUND TASKS \(1 of 2 work sessions busy; change a running one with work_steer, stop one the owner asks to stop with work_stop\):\nT-1 running 0 min, work session \d, 0 notes: Visible job/);
  // 0.52.2: the same lines are not added to the conversation twice (turnblocks.mjs); what the conversation shows decides.
  const shown = [{role: 'user', content: 'earlier message\n\n' + r.appendContext}];
  const again = p.hooks.before_prompt_build({prompt: 'next', currentUserMessageId: 'dw-u2', messages: shown}, ctx);
  assert.equal(again.appendSystemContext, GUIDANCE); assert.equal(again.appendContext, undefined);
  assert.equal(p.hooks.before_prompt_build({}, {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}), undefined, 'legs do not get the chat rule');
});

test('a chat turn that runs out of time is moved to background work with what it had already read', async () => {
  let t = 1000000;
  const p = plugin({now: () => t});
  const ctx = {agentId: 'main', sessionKey: 'agent:main:main'};
  p.hooks.before_prompt_build({}, ctx);
  t += 420000;
  p.hooks.agent_end({success: false, error: 'Request timed out before a response was generated', messages: [
    {role: 'user', content: 'Review the most recent events for this week including the ER visit on Nov 17th and fold it into the long version'},
    {role: 'assistant', content: [{type: 'toolCall', name: 'icloud_search', arguments: {q: 'HOA'}}]},
    {role: 'toolResult', toolName: 'icloud_search', content: [{type: 'text', text: 'Nov 15 Reed: the garden gate request will be considered'}]}]}, ctx);
  await new Promise(r => setTimeout(r, 20));
  const j = p.h.dw.get('T-1');
  assert.equal(j.origin, 'rescue');
  assert.match(j.request, /^Review the most recent events/);
  assert.match(j.notes[0].text, /CALLED icloud_search \{"q":"HOA"\}\nRESULT of icloud_search: Nov 15 Reed: the garden gate request/);
  const msg = p.h.sent.find(([m]) => /moved it to background work: task T-1/.test(m));
  assert.ok(msg, 'the owner is told, instead of a dead end');
});

test('no automatic move: quick failures, turns that already handed off, and turns that used health records', async () => {
  let t = 0;
  const p = plugin({now: () => t, exclude: e => (e.messages || []).some(m => m.toolName === 'health_labs_list')});
  const ctx = {agentId: 'main', sessionKey: 'agent:main:main'};
  const owner = {role: 'user', content: 'A long request that needs a lot of reading across sources'};
  p.hooks.before_prompt_build({}, ctx); t += 30000;
  p.hooks.agent_end({success: false, error: 'timed out', messages: [owner]}, ctx);
  p.hooks.before_prompt_build({}, ctx); t += 420000; p.clock.handoff(ctx.sessionKey);
  p.hooks.agent_end({success: false, error: 'timed out', messages: [owner]}, ctx);
  assert.equal(p.h.dw.jobs().length, 0);
  p.hooks.before_prompt_build({}, ctx); t += 420000;
  p.hooks.agent_end({success: false, error: 'timed out', messages: [owner, {role: 'toolResult', toolName: 'health_labs_list', content: 'x'}]}, ctx);
  assert.equal(p.h.dw.jobs().length, 0);
  assert.match(p.h.sent[0][0], /Because it used your health records, I did not move it/);
});

test('a chat turn still working after 4 minutes is told, in its next tool result, to hand off (once a minute, chat only)', async () => {
  let t = 0;
  const clock = new TurnClock(() => t);
  const registered = [];
  const api = withTurnClock({registerTool: (f, o) => registered.push([f, o])}, clock);
  api.registerTool(ctx => ({name: 'icloud_search', execute: async () => ({content: [{type: 'text', text: 'results'}]})}), {name: 'icloud_search'});
  const chat = registered[0][0]({agentId: 'main', sessionKey: 'agent:main:main'});
  const job = registered[0][0]({agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'});
  clock.begin('agent:main:main');
  t = NUDGE_MS - 1000; assert.equal((await chat.execute()).content.length, 1);
  t = NUDGE_MS + 1000; const out = await chat.execute();
  assert.equal(out.content.length, 2); assert.match(out.content[1].text, /\[PROCURATOR timer, not from a website or the owner\] This chat turn has been working for 4 minutes/);
  t += 10000; assert.equal((await chat.execute()).content.length, 1, 'not on every call');
  t += 60000; assert.equal((await chat.execute()).content.length, 2);
  clock.begin('agent:main:deepwork-1-l1'); assert.equal((await job.execute()).content.length, 1, 'background legs are not nudged');
  clock.handoff('agent:main:main'); t += 120000; assert.equal((await chat.execute()).content.length, 1, 'not after handing off');
});

test('the leg prompt keeps the owner\'s words, the rules and the limits', () => {
  const t = legText({id: 'T-4', title: 'X', request: 'my exact words', created: 'now', notes: []}, 1);
  assert.match(t, /OWNER'S REQUEST \(their words\):\nmy exact words/);
  assert.match(t, /Outbound actions \(email, upload, form submit, call, post\) only through their normal approval/);
  assert.match(t, /Do not start another background task/);
  assert.match(t, /Health lab results never go into notes/);
});

test('session kinds and retirement know background legs', async () => {
  assert.equal(sessionKind('agent:main:deepwork-3-l1'), 'job');
  assert.equal(sessionKind('agent:main:main'), 'chat');
  const calls = []; const gw = async (m, p) => { calls.push([m, p]); return {}; };
  assert.equal(await retireSession(gw, 'agent:main:deepwork-3-l1'), 'deleted');
  assert.equal(await retireSession(gw, 'agent:main:main'), 'kept');
});

test('turnWork keeps only the last turn and cuts long output from the front', () => {
  const ev = {messages: [{role: 'user', content: 'old'}, {role: 'toolResult', toolName: 'old_tool', content: 'stale'},
    {role: 'user', content: 'new'}, ...[1, 2, 3, 4, 5].map(i => ({role: 'tool', name: 'drive_read_document', content: [{type: 'text', text: String(i).repeat(30000)}]}))]};
  const w = turnWork(ev, 5000);
  assert.ok(!/old_tool/.test(w)); assert.ok(w.length <= 5100); assert.match(w, /^…\(earlier results cut\)/);
  assert.match(w, /RESULT of drive_read_document: 5{2500} …\(cut\)$/, 'newest result kept, each result capped at 2,500');
});

test('0.39.1: a turn the owner stopped is never restarted as a job; only a real time limit moves work to the background', async () => {
  let t = 0;
  const p = plugin({now: () => t});
  const ctx = {agentId: 'main', sessionKey: 'agent:main:main'};
  const owner = {role: 'user', content: 'A long request that needs a lot of reading across sources'};
  // Stopped by the owner after 25 minutes.
  p.hooks.before_prompt_build({}, ctx); t += 25 * 60000;
  p.hooks.agent_end({success: false, error: 'Run aborted by user', messages: [owner]}, ctx);
  // Failed after 10 minutes for another reason (the model's service was down): not a time limit either.
  p.hooks.before_prompt_build({}, ctx); t += 10 * 60000;
  p.hooks.agent_end({success: false, error: 'provider overloaded', messages: [owner]}, ctx);
  assert.equal(p.h.dw.jobs().length, 0);
  // The gateway's 30-minute limit, even when its message does not say "timeout".
  p.hooks.before_prompt_build({}, ctx); t += 1800 * 1000;
  p.hooks.agent_end({success: false, error: 'run ended', messages: [owner]}, ctx);
  await new Promise(r => setTimeout(r, 20));
  assert.equal(p.h.dw.jobs().length, 1);
  assert.doesNotMatch(GUIDANCE, /7 minutes/);
});

// ---- 0.42.0: capacity from the gateway's limit, helpers in parallel, effort for jobs ----
import {slotsFor, partText, MAX_PARTS} from './deepwork.mjs';

test('0.47.0: capacity follows the gateway\'s limit and leaves the chat and browser-task steps a slot each (packets share the pool)', async () => {
  assert.equal(slotsFor(6), 4); assert.equal(slotsFor(2), 1); assert.equal(slotsFor(4), 2); assert.equal(slotsFor(12), 6); assert.equal(slotsFor(8), 6);   // 0.59.10: six at most, it was four assert.equal(slotsFor(undefined), 2); assert.equal(slotsFor('x'), 2);
  const release = [];
  const h = harness({script: async (leg, key, msg, dw) => { await new Promise(r => release.push(r)); await dw.finish(key, {status: 'done', result: 'Finished job result text for ' + key}); }});
  for (const n of ['one', 'two', 'three', 'four', 'five']) h.dw.start({title: n, request: n + ' long request for capacity'});
  await new Promise(r => setImmediate(r));
  assert.equal(h.dw.active.size, 2, 'before the limit is known: 2, as in 0.39.0');
  assert.equal(h.dw.setLane(6), 4);
  await new Promise(r => setImmediate(r));
  assert.equal(h.dw.active.size, 4, 'an 8 GB box (6 at once): 4 work sessions');
  assert.equal(h.dw.jobs().filter(j => j.status === 'queued').length, 1);
  assert.equal(h.dw.setLane(0), 4, 'a nonsense limit changes nothing');
  while (h.dw.active.size || release.length) { release.splice(0).forEach(r => r()); await new Promise(r => setImmediate(r)); }
  await settle(h.dw);
  assert.equal(h.dw.jobs().filter(j => j.status === 'done').length, 5);
});

test('0.42.0: helpers work on their parts at the same time, save tagged notes, and one final session writes the owner\'s answer from them', async () => {
  const started = [], release = [], finalMsgs = [];
  const h = harness({maxActive: 3, script: async (leg, key, msg, dw) => {
    const where = legOf(key);
    if (where.part) {
      started.push(key);
      assert.match(msg, new RegExp(`^DEEP WORK HELPER — background task T-1, part ${where.part} of 3, work session 1 of at most 2`));
      assert.match(msg, /YOUR PART \(do only this\):\n/); assert.match(msg, /Gather only\. Do not send, upload, submit, book, buy or call/);
      await new Promise(r => release.push(r));
      await dw.note(key, {heading: 'source ' + where.part, text: 'finding ' + where.part + ' with ref <id' + where.part + '>'});
      await dw.finish(key, {status: 'done', result: 'Part ' + where.part + ' report: found the key items with references.'});
      return;
    }
    finalMsgs.push(msg);
    await dw.finish(key, {status: 'done', result: 'Combined answer for the owner using all three parts, with every reference cited.'});
  }});
  const {job} = h.dw.start({title: 'leave review', request: 'Review everything about my leave case and draft the reply',
    parts: [{title: 'iCloud: Hale emails', request: 'Search iCloud for Hale & Morgan emails since Nov 1'},
      {title: 'Outlook: HR emails', request: 'Search Outlook for leave and leave emails from HR'},
      {title: 'Drive: Hospitalco folder', request: 'Read the Hospitalco Drive folder documents about leave'}]});
  assert.equal(job.parts.length, 3);
  await new Promise(r => setImmediate(r));
  assert.deepEqual(started.sort(), ['agent:main:deepwork-1-p1-l1', 'agent:main:deepwork-1-p2-l1', 'agent:main:deepwork-1-p3-l1'], 'all three at the same time, before any finished');
  assert.equal(h.calls.filter(c => c[0] === 'agent' && !legOf(c[1].sessionKey).part).length, 0, 'no final session while helpers work');
  const mid = h.dw.describe(h.dw.get('T-1'));
  assert.match(mid, /Helpers \(at the same time\): 1 iCloud: Hale emails: running; 2 Outlook: HR emails: running; 3 Drive: Hospitalco folder: running/);
  assert.match(h.dw.contextLines()[0], /helpers: 3 working, 0 waiting, 0 finished/);
  release.splice(0).forEach(r => r());
  await settle(h.dw);
  const done = h.dw.get('T-1');
  assert.equal(done.status, 'done'); assert.equal(done.legs.length, 1, 'one final session');
  assert.deepEqual(done.notes.map(n => n.heading).sort(), ['Part 1 · source 1', 'Part 2 · source 2', 'Part 3 · source 3']);
  assert.deepEqual(done.parts.map(p => p.status), ['done', 'done', 'done']);
  assert.match(finalMsgs[0], /HELPERS: this task was split into 3 parts that ran at the same time/);
  assert.match(finalMsgs[0], /Part 2 \(done\): Outlook: HR emails\nPart 2 report: found the key items/);
  assert.match(finalMsgs[0], /### Part 3 · source 3 \(leg 1\)\nfinding 3/);
  for (const k of ['p1-l1', 'p2-l1', 'p3-l1', 'l1']) assert.ok(h.calls.some(c => c[0] === 'sessions.delete' && c[1].key === 'agent:main:deepwork-1-' + k), k + ' retired');
  assert.equal(h.sent.length, 1); assert.match(h.sent[0][0], /^Background task T-1 done: leave review/);
});

test('0.42.0: with fewer free slots than parts, the rest wait; a helper that saves nothing stops and one that needs the owner says so; the final still runs', async () => {
  let finalMsg = '';
  const h = harness({maxActive: 2, script: async (leg, key, msg, dw) => {
    const w = legOf(key);
    if (w.part === 1) { await dw.note(key, {heading: 'a', text: 'found a'}); await dw.finish(key, {status: 'done', result: 'Part 1 report with references.'}); return; }
    if (w.part === 2) return {status: 'ok', payloads: [{text: 'DONE'}]};               // saved nothing
    if (w.part === 3) { await dw.finish(key, {status: 'needs_owner', result: 'The portal needs the owner to sign in first.'}); return; }
    finalMsg = msg;
    await dw.finish(key, {status: 'done', result: 'Final answer with what was found, and the sign-in the owner must do for part three.'});
  }});
  h.dw.start({title: 'Three sources', request: 'Collect three sources and summarize them', parts: [
    {title: 'Part one', request: 'Gather source number one'}, {title: 'Part two', request: 'Gather source number two'}, {title: 'Part three', request: 'Gather source number three'}]});
  const firstWave = h.calls.filter(c => c[0] === 'agent').map(c => c[1].sessionKey);
  assert.deepEqual(firstWave, ['agent:main:deepwork-1-p1-l1', 'agent:main:deepwork-1-p2-l1'], 'two slots: part three waits');
  assert.equal(h.dw.get('T-1').parts[2].status, 'queued');
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.deepEqual(j.parts.map(p => p.status), ['done', 'stopped', 'needs_owner']);
  assert.equal(j.parts[1].legs.length, 1, 'a helper that saved nothing is not retried');
  assert.match(finalMsg, /Part 2 \(stopped\): Part two\nits work session saved nothing/);
  assert.match(finalMsg, /Part 3 \(could not finish: needs the owner\): Part three\nThe portal needs the owner to sign in first/);
  assert.equal(j.status, 'done');
});

test('0.42.0: a helper is bounded to its own part: no writing after it reported, no part numbers that do not exist, and one part is no split', async () => {
  const h = harness({maxActive: 4, script: async () => new Promise(() => { })});
  h.dw.start({title: 'Split', request: 'Do two independent things please', parts: [{title: 'First', request: 'Gather the first thing'}, {title: 'Second', request: 'Gather the second thing'}]});
  await h.dw.finish('agent:main:deepwork-1-p1-l1', {status: 'done', result: 'Part one report, complete with references.'});
  await assert.rejects(h.dw.note('agent:main:deepwork-1-p1-l1', {heading: 'late', text: 'more'}), /Part 1 of T-1 is done; stop working on it now/);
  await assert.rejects(h.dw.note('agent:main:deepwork-1-p7-l1', {heading: 'x', text: 'y'}), /Part 7 of T-1 is unknown/);
  await assert.rejects(h.dw.finish('agent:main:deepwork-1-p1-l1', {status: 'done', result: 'A second report for the same part.'}), /Part 1 of T-1 is done/);
  assert.equal(h.dw.get('T-1').status, 'running', 'a helper\'s report never finishes the job');
  const one = h.dw.start({title: 'Single', request: 'Only one piece of work here', parts: [{title: 'Only', request: 'The only part of it'}]}).job;
  assert.equal(one.parts, undefined);
  assert.throws(() => h.dw.start({title: 'Too many', request: 'Five pieces of work at once', parts: Array.from({length: MAX_PARTS + 1}, (_, i) => ({title: 'P' + i + 'xx', request: 'gather piece ' + i}))}), /At most 4 parts/);
});

test('0.42.0: cancelling a job stops every helper that is working', async () => {
  const h = harness({maxActive: 3, script: async () => new Promise(() => { })});
  h.dw.start({title: 'Stop me', request: 'Two helpers that never end', parts: [{title: 'Alpha', request: 'Gather alpha things'}, {title: 'Beta', request: 'Gather beta things'}]});
  await new Promise(r => setImmediate(r));
  const r = await h.dw.cancel('T-1');
  assert.equal(r.already, false);
  const aborted = h.calls.filter(c => c[0] === 'chat.abort').map(c => c[1].sessionKey).sort();
  assert.deepEqual(aborted, ['agent:main:deepwork-1-p1-l1', 'agent:main:deepwork-1-p2-l1']);
});

test('0.42.0: after a gateway restart, a helper that was working continues in a new session from its own notes', async () => {
  const dir = tmp();
  const a = harness({dirFn: () => dir, maxActive: 3, script: async (leg, key, msg, dw) => { if (legOf(key).part === 1) await dw.note(key, {heading: 'half', text: 'first half found'}); return new Promise(() => { }); }});
  a.dw.start({title: 'Resume', request: 'Two parts across a restart', parts: [{title: 'Alpha', request: 'Gather alpha things'}, {title: 'Beta', request: 'Gather beta things'}]});
  await new Promise(r => setTimeout(r, 5));
  await a.dw.flushAll();
  const seen = [];
  const b = harness({dirFn: () => dir, maxActive: 3, script: async (leg, key, msg, dw) => {
    seen.push([key, msg]);
    if (legOf(key).part) { await dw.finish(key, {status: 'done', result: 'Report for ' + key + ' after the restart.'}); return; }
    await dw.finish(key, {status: 'done', result: 'Combined result written after the restart from both helpers.'});
  }});
  b.dw.pump();
  await settle(b.dw);
  const j = b.dw.get('T-1');
  assert.equal(j.status, 'done');
  assert.match(j.parts[0].legs[0].outcome, /lost/);
  const p1 = seen.find(([k]) => k === 'agent:main:deepwork-1-p1-l2');
  assert.ok(p1, 'part 1 continues in session 2');
  assert.match(p1[1], /work session 2 of at most 2/);
  assert.match(p1[1], /NOTES YOU SAVED IN AN EARLIER SESSION OF THIS PART[^\n]*:\n### Part 1 · half \(leg 1\)\nfirst half found/);
  assert.doesNotMatch(seen.find(([k]) => k === 'agent:main:deepwork-1-p2-l2')[1], /first half found/, 'a helper sees only its own notes');
});

test('0.42.0: /effort jobs makes work sessions think harder without touching the chat; a level the model lacks steps down', async () => {
  const msgs = [];
  let efforts = ['low', 'medium', 'high', 'xhigh', 'max'];
  const h = harness({modelEfforts: () => efforts, script: async (leg, key, msg, dw) => { msgs.push(msg); await dw.finish(key, {status: 'done', result: 'A complete result long enough to send to the owner.'}); }});
  assert.equal(h.dw.effortLabel(), 'same as their model');
  h.dw.start({title: 'Plain', request: 'No effort override here'}); await settle(h.dw);
  assert.match(msgs[0], /^DEEP WORK — background task T-1/);
  h.dw.setEffort('xhigh');
  assert.match(h.dw.effortLabel(), /^xhigh \(tasks only/);
  h.dw.start({title: 'Hard', request: 'Think hard about this one'}); await settle(h.dw);
  assert.match(msgs[1], /^\/think:xhigh\nDEEP WORK — background task T-2/);
  efforts = ['low', 'medium', 'high'];
  h.dw.start({title: 'Clamp', request: 'A model without xhigh'}); await settle(h.dw);
  assert.match(msgs[2], /^\/think:high\n/);
  h.dw.setEffort('max');
  h.dw.start({title: 'Helpers', request: 'Helpers get it too', parts: [{title: 'One1', request: 'gather piece one'}, {title: 'Two2', request: 'gather piece two'}]}); await settle(h.dw);
  assert.ok(msgs.slice(3).every(m => m.startsWith('/think:high\n')), 'helpers and final session, stepped down to high');
  h.dw.setEffort(null);
  assert.equal(h.dw.effortLabel(), 'same as their model');
  assert.throws(() => h.dw.setEffort('ultra'), /Effort must be one of/);
});

test('0.42.0: deep_work_start takes parts (closed schema), and /jobs shows how many run at once', async () => {
  const h = harness({maxActive: 1, script: async () => new Promise(() => { })});
  h.dw.lane = 6; h.dw.maxActive = 3;
  const tools = [], commands = [];
  registerDeepWork({registerTool: (f) => tools.push(f), registerCommand: c => commands.push(c), on() { }}, {dw: h.dw, clock: new TurnClock(), ownerContext: () => { }});
  const start = tools.map(f => f({agentId: 'main', sessionKey: 'agent:main:main', assertInvocationCurrent() { }})).find(t => t?.name === 'deep_work_start');
  const parts = start.parameters.properties.parts;
  assert.equal(parts.type, 'array'); assert.equal(parts.maxItems, 4);
  assert.equal(parts.items.additionalProperties, false); assert.deepEqual(parts.items.required, ['title', 'request']);
  const out = JSON.parse((await start.execute('x', {title: 'Parallel', request: 'Look in two places at once please', parts: [{title: 'Mail one', request: 'search inbox one'}, {title: 'Mail two', request: 'search inbox two'}]})).content[0].text);
  assert.equal(out.helpers, 2);
  assert.match(GUIDANCE, /also pass parts \(2-4/);
  const jobs = commands.find(c => c.name === 'jobs');
  assert.match((await jobs.handler({args: ''})).text, /\d of 3 work sessions busy, task packets and helpers included \(the server runs 6 at once; one stays free for this chat and one for browser-task steps; 6 at once takes a server that runs 8\)\. Effort: same as their model\./);
});

test('0.49.3: a task finished over a week ago is archived, not deleted; /job and work_get still read it', async () => {
  const store = memoryStore();
  let t = Date.parse('2026-11-01T12:00:00Z');
  const job = {version: 1, id: 'T-1', n: 1, kind: 'job', status: 'done', title: 'Old errand', request: 'r', created_ms: t, finished_ms: t, legs: [], notes: [{heading: 'Found', text: 'the office opens at 9'}], result: 'Opens at 9 AM.', delivered: true};
  await store.put(job);
  const dw = new DeepWork(tmp(), {gateway: async () => ({status: 'ok'}), notify: async () => { }, store, now: () => t});
  await dw.load();
  assert.equal(dw.get('T-1').title, 'Old errand');
  t += 8 * 86400000;
  await dw.sweep();
  assert.equal(dw.get('T-1'), null, 'not in the live list');
  assert.equal(store.tasks.has('T-1'), false);
  assert.equal(store.archivedTasks.get('T-1').result, 'Opens at 9 AM.', 'the record is kept');
  const back = await dw.archivedTask('T-1');
  assert.equal(back.result, 'Opens at 9 AM.');
  assert.equal(await dw.archivedTask('T-99'), null);
});

// Hotfix 5 (Dec 21, T-148): a ~60-email Outlook catalog filled the 60,000-character notes after 60 notes, and work_note told the
// agent to finish with what it had (no doc, half the searches). Notes now hold 400,000 characters, and a later session reads the
// older ones in full with work_notes_read instead of seeing only their headings.
test('a large catalog keeps saving notes, and older notes can be read back in full by the task itself', async () => {
  const {NOTES_MAX_CHARS: CAP, NOTES_READ_PAGE: PAGE, legText: leg} = await import('./deepwork.mjs');
  const h = harness({script: async () => new Promise(() => { })});
  h.dw.start({title: 'HOA catalog', request: 'Catalog my HOA emails from Outlook into a Google Doc'});
  await new Promise(r => setTimeout(r, 20));
  const key = 'agent:main:deepwork-1-l1';
  const body = i => `Email ${i}: Mon 11/${(i % 28) + 1}/2026 9:${String(i % 60).padStart(2, '0')} AM, From Brazell, subject Recap ${i}. ` + 'Exact sentence quoted. '.repeat(40);
  for (let i = 1; i <= 150; i++) await h.dw.note(key, {heading: `Email ${i} Recap`, text: body(i)});
  const job = h.dw.get('T-1');
  assert.equal(job.notes.length, 150);
  assert.ok(job.notes.reduce((s, x) => s + x.text.length, 0) > 60000, 'well past the old 60,000-character cap');
  // The next session sees the newest notes in full and is told how to read the rest.
  const prompt = leg(job, 2);
  assert.match(prompt, /older notes? show only their heading\. Before writing the deliverable, read them in full with work_notes_read/);
  assert.match(prompt, /### Email 1 Recap \(leg 1; note 1, text not shown here: work_notes_read from=1\)/);
  assert.match(prompt, /### Email 150 Recap \(leg 1\)\nEmail 150:/);
  assert.doesNotMatch(prompt, /see \/job/);
  // Reading back: pages in order, by number, and by words; nothing lost between pages.
  let from = 1, seen = [];
  for (let guard = 0; guard < 100; guard++) {
    const r = await h.dw.readNotes(key, {from});
    assert.ok(r.notes.length <= PAGE + 2000);
    seen.push(...[...r.notes.matchAll(/### \[(\d+)\]/g)].map(m => Number(m[1])));
    if (r.complete) break;
    from = r.next_from;
  }
  assert.deepEqual(seen, Array.from({length: 150}, (_, i) => i + 1));
  const hit = await h.dw.readNotes(key, {query: 'recap 142'});
  assert.equal(hit.matching, 1); assert.match(hit.notes, /### \[142\] Email 142 Recap/); assert.match(hit.notes, /Exact sentence quoted\./);
  // Only the session's own task; never from the chat or a forged key.
  await assert.rejects(h.dw.readNotes('agent:main:main', {}), /only inside a background task/);
  await assert.rejects(h.dw.readNotes('agent:main:deepwork-9-l1', {}), /Unknown task T-9/);
  // A follow-up that continues T-1 reads T-1's notes in full (the prompt used to point at work_get, a chat-only tool); no other task's.
  const {job: next} = h.dw.start({title: 'HOA catalog, continued', request: 'Continue T-1 and write the Google Doc', continues: 'T-1'});
  const other = h.dw.start({title: 'Unrelated', request: 'Some other request for this test'}).job;
  await new Promise(r => setTimeout(r, 20));
  const k2 = `agent:main:deepwork-${next.n}-l1`;
  const prev = await h.dw.readNotes(k2, {task: 'T-1', query: 'recap 7'});
  assert.equal(prev.job, 'T-1'); assert.match(prev.notes, /### \[7\] Email 7 Recap/);
  await assert.rejects(h.dw.readNotes(k2, {task: other.id}), /reads this task's notes and those of T-1, the task it continues/);
  await assert.rejects(h.dw.readNotes(key, {task: next.id}), /reads this task's notes, not T-/);
  assert.equal((await h.dw.readNotes(k2, {})).job, next.id);
  // The cap still exists; when reached, the agent is told to write the deliverable from its notes, not to stop with nothing.
  const big = 'x'.repeat(3900);
  let err = null;
  for (let i = 0; i < 200 && !err; i++) { try { await h.dw.note(key, {heading: 'filler ' + i, text: big}); } catch (e) { err = e; } }
  assert.ok(err, 'the cap is reached'); assert.match(err.message, /notes are full \(400,000 characters/); assert.match(err.message, /Write the deliverable now/);
  assert.ok(h.dw.get('T-1').notes.reduce((s, x) => s + x.text.length + x.heading.length, 0) <= CAP);
});
