// 0.56.1 r10 (Dec 4): a background task's result reaches the owner exactly once, after its verifier, and /job says what is
// happening meanwhile. Cases from the owner's box: T-53 showed "done" with no verifier line and no message while its verifier
// still ran; T-55's done message arrived twice. Also: a part note's heading never repeats its part label (/job "Part 3 · Part 3").
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {AgentsSide} from './agents.mjs';
import {DeepWork, memoryStore} from './deepwork.mjs';
import {PRESETS} from './models.mjs';

const SETUP = (over = {}) => ({agent: 'legal', name: 'Legal', instructions: 'x', rules: [], read_first: [],
  lead: {model: 'opus', effort: 'high'}, helpers: {max: 2, model: 'sonnet', effort: 'medium'}, verifier: {on: true, model: 'other-family', checks: 'each statement'},
  budget_usd: 9, max_legs: 6, tools: ['work_note', 'work_finish'], helper_tools: ['work_note', 'work_finish'], verifier_tools: [], health: false, ...over});

function harness({script, plan = () => SETUP(), notify = null, store = memoryStore()} = {}) {
  const sent = [], runs = new Map(); let dw, n = 0;
  const gateway = async (method, params) => {
    if (method === 'agent') { const runId = 'run-' + (++n); runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(p.sessionKey, p.message, dw) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  const call = async action => action === 'agent_plan' ? plan() : action === 'agent_task_overrides' ? {overrides: []} : {ok: true};
  dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'r10-')), {store, gateway, notify: notify ? (m, k) => notify(m, k, sent) : async (m, k) => { sent.push([m, k]); }, check: async () => ({tainted: false, allowed: true})});
  const side = new AgentsSide({call, presets: PRESETS, env: {}, chatRef: () => 'anthropic/claude-sonnet-5-5'}); side.engine = dw; dw.agents = side;
  return {dw, sent};
}
async function settle(dw) { for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }
const done = sent => sent.filter(s => /^(?:Background task )?T-1 done/.test(s[0]));   // 0.56.3: tasks with an agent open with "T-1 done:"
const LONG = 'The consolidated answer for the owner, with every point the request asked for and the sources behind each one.';

test('while the verifier reads the answer, /job and the chat context say "checking", not done; then exactly one message with the verdict', async () => {
  let seenDuringVerify = null;
  const h = harness({script: async (key, msg, dw) => {
    if (/-v\d$/.test(key)) { seenDuringVerify = {describe: dw.describe(dw.get('T-1')), context: dw.contextLines().join('\n'), sent: [...h.sent]}; return {status: 'ok', payloads: [{text: 'PASS'}]}; }
    await dw.finish(key, {status: 'done', result: LONG});
  }});
  h.dw.start({title: 'Strategy doc', request: 'Fold the research into the strategy doc'});
  await settle(h.dw); await h.dw.flushAll();
  assert.match(seenDuringVerify.describe, /Status: checking the answer \(the verifier is reading it since/);
  assert.doesNotMatch(seenDuringVerify.describe, /Status: done/);
  assert.match(seenDuringVerify.context, /T-1 checking its answer/);
  assert.equal(done(seenDuringVerify.sent).length, 0, 'nothing is sent before the verifier ends');
  assert.equal(done(h.sent).length, 1);
  assert.match(done(h.sent)[0][0], /verified by GPT-6\.2 Sol ✓/);
  const j = h.dw.get('T-1');
  assert.equal(j.phase, undefined); assert.equal(j.settled, true); assert.equal(j.delivered, true);
  assert.match(h.dw.describe(j), /Verifier: pass \(GPT-6\.2 Sol\)/);
});

test('a retry after a failed part sends only the parts Telegram did not take (T-55 arrived twice)', async () => {
  let fails = 1;
  const h = harness({plan: () => SETUP({verifier: {on: false}}), notify: async (m, k, sent) => {
    if (/:1$/.test(k) && fails) { fails--; throw new Error('telegram 502 Bad Gateway'); }
    sent.push([m, k]);
  }, script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: LONG + ' '.padEnd(9000, 'Long detail. ')}); }});
  h.dw.start({title: 'Long answer', request: 'A long answer that needs two Telegram messages'});
  await settle(h.dw); await h.dw.flushAll();
  let j = h.dw.get('T-1');
  assert.equal(j.delivered, false); assert.equal(j.delivered_parts, 1); assert.match(j.delivery_error, /502/);
  await h.dw.sweep(); await settle(h.dw); await h.dw.flushAll();
  j = h.dw.get('T-1');
  assert.equal(j.delivered, true);
  const keys = h.sent.map(s => s[1]);
  assert.deepEqual(keys.filter(k => /deepwork-result:T-1:0$/.test(k)).length, 1, 'the first part was not sent again');
  assert.deepEqual(keys.filter(k => /deepwork-result:T-1:1$/.test(k)).length, 1);
});

test('two sweeps at once, or a sweep beside a delivery, send one message', async () => {
  let release;
  const gate = new Promise(r => { release = r; });
  const h = harness({plan: () => SETUP({verifier: {on: false}}), notify: async (m, k, sent) => { await gate; sent.push([m, k]); },
    script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: LONG}); }});
  h.dw.start({title: 'Once', request: 'Deliver me exactly once please'});
  await new Promise(r => setTimeout(r, 30));
  void h.dw.sweep(); void h.dw.sweep(); void h.dw.deliver(h.dw.get('T-1'));
  release();
  await settle(h.dw); await new Promise(r => setTimeout(r, 20)); await h.dw.flushAll();
  assert.equal(done(h.sent).length, 1);
});

test('a gateway restart while the verifier ran: the next sweep runs the verifier again, then delivers once with its verdict', async () => {
  const store = memoryStore();
  let verifierRuns = 0;
  const h = harness({store, script: async (key, msg, dw) => {
    if (/-v\d$/.test(key)) { verifierRuns++; return {status: 'ok', payloads: [{text: 'PASS'}]}; }
    await dw.finish(key, {status: 'done', result: LONG});
  }});
  h.dw.start({title: 'Restarted', request: 'A task whose verifier was cut off by a restart'});
  await settle(h.dw); await h.dw.flushAll();
  // Put the record back as a restart would have left it: done, verifier counted and running, nothing sent.
  const j = h.dw.get('T-1');
  Object.assign(j, {phase: 'verifying', phase_since: Date.now(), delivered: false, settled: false, verify_runs: 1}); delete j.verify; delete j.verify_log; delete j.delivered_parts;
  h.dw.save(j); h.sent.length = 0; verifierRuns = 0;
  await h.dw.sweep(); await settle(h.dw); await h.dw.flushAll();
  assert.equal(verifierRuns, 1, 'the verifier ran again');
  assert.equal(done(h.sent).length, 1);
  assert.match(done(h.sent)[0][0], /verified by GPT-6\.2 Sol ✓/);
});

test('issues, a fix round, then the second check cannot run: the message and /job say the fix was not re-checked', async () => {
  let v = 0;
  const h = harness({script: async (key, msg, dw) => {
    if (/-v\d$/.test(key)) { v++; if (v === 1) return {status: 'ok', payloads: [{text: 'ISSUES\n- The July 22 email does not ask for the file — email of July 27 — attribute it to July 27'}]}; throw new Error('model refused (401)'); }
    await dw.finish(key, {status: 'done', result: LONG});
  }});
  h.dw.start({title: 'Fix round', request: 'Write the strategy and check it'});
  await settle(h.dw); await h.dw.flushAll();
  const j = h.dw.get('T-1');
  assert.equal(j.fix_rounds, 1); assert.equal(j.verify_runs, 2);
  assert.deepEqual(j.verify_log.map(x => x.status), ['issues', 'not run']);
  assert.equal(done(h.sent).length, 1);
  assert.match(done(h.sent)[0][0], /fixed after the verifier's issues, not checked again \(not run: /);
  assert.match(h.dw.describe(j), /Verifier: issues → fix round → not run \(fix applied, not re-checked\)/);
});

test('a part note heading never repeats its part label', async () => {
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async () => new Promise(() => {})});
  const {job} = h.dw.start({title: 'Parts', request: 'A task with helpers', parts: [{title: 'Court rules', request: 'Read the court rules on timing'}, {title: 'Emails', request: 'Read the July emails for demands'}, {title: 'Payments', request: 'List every payment with its date'}]});
  const j = h.dw.get(job.id); j.status = 'running'; j.parts[1].status = 'running'; h.dw.save(j);
  await h.dw.note(`agent:main:deepwork-${j.n}-p2-l1`, {heading: 'Part 2 · Payment dates', text: 'Paid $20,000 on Mar 3.'});
  await h.dw.note(`agent:main:deepwork-${j.n}-p2-l1`, {heading: 'part 2: Refund demand', text: 'Asked in the July 27 email.'});
  const heads = h.dw.get(job.id).notes.filter(x => x.part === 2).map(x => x.heading);
  assert.deepEqual(heads, ['Part 2 · Payment dates', 'Part 2 · Refund demand']);
});

// C4 (dashboard D2, deploy test A26 on Dec 3: 0 of 30 completed browser tasks carried a cost).
test('a browser-task worker conversation is charged to its task by its name, with no task tool call first', async () => {
  const {UsageMeter, registerUsage} = await import('./usage.mjs');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'r10u-')); const calls = []; let hook;
  registerUsage({on: (n, f) => { if (n === 'llm_output') hook = f; }, registerCommand: () => {}}, new UsageMeter(dir), () => {}, {call: async (a, b, p) => { calls.push([a, b, p]); return {}; }});
  hook({usage: {input: 2000, output: 300, cost: {total: 0.004}}, model: 'claude-haiku-5-5'}, {agentId: 'main', sessionKey: 'agent:main:webtask-89abcdef01234567'});
  assert.deepEqual(calls.find(c => c[0] === 'task_cost'), ['task_cost', {id: '89abcdef01234567', cost_usd: 0.004, estimated: false, tokens: 2300, model: 'claude-haiku-5-5'}, true]);
  // The hook's context may carry no session key; the event's is used then.
  calls.length = 0;
  hook({usage: {input: 10, output: 1, cost: {total: 0.001}}, sessionKey: 'agent:main:webtask-89abcdef01234567'}, {agentId: 'main'});
  assert.equal(calls.find(c => c[0] === 'task_cost')?.[1].id, '89abcdef01234567');
  // Not a worker name and not noted: nothing is charged.
  calls.length = 0;
  hook({usage: {input: 10, output: 1, cost: {total: 0.001}}}, {agentId: 'main', sessionKey: 'agent:main:webtask-not-a-task'});
  assert.equal(calls.filter(c => c[0] === 'task_cost').length, 0);
});

test('the task link is shared by every copy of the module the gateway loads', async () => {
  const a = await import('./taskbind.mjs');
  const b = await import('./taskbind.mjs?second-copy');
  a.noteTask('agent:main:telegram:direct:7', 'fedcba9876543210');
  assert.equal(b.taskFor('agent:main:telegram:direct:7'), 'fedcba9876543210');
  b.forgetTask('agent:main:telegram:direct:7');
  assert.equal(a.taskFor('agent:main:telegram:direct:7'), null);
});

// B6 (the member's install, Dec 3): two commands in one message.
test('several commands in one message run in order, each with its own arguments', async () => {
  const {withCommandLines, splitCommands} = await import('./cmdlines.mjs');
  const registered = new Map(), seen = [];
  const api = withCommandLines({registerCommand: def => registered.set(def.name, def)});
  api.registerCommand({name: 'sync', acceptsArgs: true, handler: async ctx => { seen.push(['sync', ctx.args]); return {text: 'sync ' + ctx.args}; }});
  api.registerCommand({name: 'weblane', acceptsArgs: true, handler: async ctx => { seen.push(['weblane', ctx.args]); return {text: 'lanes'}; }});
  const r = await registered.get('sync').handler({args: 'machine mac\n/sync signin chatgpt\n/weblane\n/callapprove abc', owner: true});
  assert.deepEqual(seen, [['sync', 'machine mac'], ['sync', 'signin chatgpt'], ['weblane', '']]);
  assert.match(r.text, /^sync machine mac\n\n\/sync signin chatgpt\nsync signin chatgpt\n\n\/weblane\nlanes\n\nNot run \(send each on its own\): \/callapprove$/);
  // One command, or arguments over several lines that are not commands: unchanged.
  seen.length = 0;
  await registered.get('sync').handler({args: 'skip https://chatgpt.com/c/1\nhttps://x.example/assistant/path'});
  assert.deepEqual(seen, [['sync', 'skip https://chatgpt.com/c/1\nhttps://x.example/assistant/path']]);
  assert.deepEqual(splitCommands('a\n/sync now', new Map([['sync', 1]])), {first: 'a', rest: [{name: 'sync', args: 'now'}], skipped: []});
});
