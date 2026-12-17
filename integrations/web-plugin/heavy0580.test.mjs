// 0.58.0: the heavy-research gate on the work engine (heavy.mjs). Broker side: test_0580_heavy.py.
// Owner (Dec 15): research likely to cost more than $2 does not start by itself; PROCURATOR prepares the package for his own ChatGPT or
// Claude plan without an expensive model, and checks and summarizes the finished packet on a mid-tier model.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {AgentsSide} from './agents.mjs';
import {DeepWork, memoryStore, registerDeepWork, BLOCKED_WORDS, legText} from './deepwork.mjs';
import {PRESETS} from './models.mjs';
import {scoped, SCOPE_KEY, CAPTURE_KEY as GATE_CAPTURE} from './connector-gate.mjs';
import {HeavySide, registerHeavy, heavyMessage, choiceIntent, statusText, resultText, appOf, CAPTURE_KEY, ASSET_TOOLS, RETURN_NAME} from './heavy.mjs';
import {parseCommand, registerHandover} from './handover.mjs';

const FULL = (over = {}) => ({agent: 'legal', name: 'Legal', instructions: 'Build the fact table first.', rules: ['Never files, signs or settles.'], read_first: [],
  lead: {model: 'sonnet', effort: 'high'}, helpers: {max: 2, model: 'sonnet', effort: 'medium'}, verifier: {on: true, model: 'other-family', checks: 'each statement', stakes: 'medium'},
  budget_usd: 8.5, max_legs: 6, tools: ['work_note', 'work_finish', 'mail_icloud_read', 'mail_create_draft'], helper_tools: ['work_note', 'work_finish'], verifier_tools: ['mail_icloud_read'],
  health: false, reasons: {}, pick: {by: 'model', reason: 'a legal matter', stakes: 'medium'}, ...over});
const CHECK = (over = {}) => ({heavy: true, low: 4.25, high: 8.5, budget: 8.5, usd: 2, mode: 'ask', app: 'chatgpt', prep_usd: 0.4, finish_usd: 0.75, said_run: false, mail_text: true,
  basis: 'its budget', recent: {n: 3, min: 2.44, max: 12.53}, why: 'its likely cost reaches your limit of $2.00', ...over});
const LONG = 'Here is the full answer for the owner with the timeline, the record behind each line and what is still not established about the place of work.';

function harness({script = async () => { }, check = () => CHECK(), plan = () => FULL(), settings = {auto_finish: true}, outside = null} = {}) {
  const calls = [], sent = [], broker = [], runs = new Map(); let dw;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'agent') { const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(p.sessionKey, p.message, dw, side) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  const state = {assets: 0, returned: null};
  const call = async (action, a) => {
    broker.push([action, a]);
    if (action === 'agent_plan') return plan(a);
    if (action === 'agent_task_overrides') return {overrides: []};
    if (action === 'heavy_check') return check(a);
    if (action === 'heavy_status') return {settings: {on: true, usd: 2, mode: 'ask', app: 'chatgpt', prep_usd: 0.4, finish_usd: 0.75, mail_text: true, ...settings}, days: 30, research_tasks: 4, research_usd: 21.48, over: 4, over_usd: 21.48, estimated: 0, within: 0};
    if (action === 'heavy_setup') return {setup: a.phase === 'prep'
      ? {...a.setup, phase: 'prep', lead: {model: 'haiku', effort: 'low'}, helpers: {...a.setup.helpers, max: 0}, verifier: {...a.setup.verifier, on: false}, budget_usd: a.spent + 0.4, max_legs: a.legs + 2,
        tools: ['work_note', 'work_finish', 'mail_icloud_search', 'mail_icloud_read'], helper_tools: [], instructions: 'YOU ARE THE COLLECTOR'}
      : {...a.setup, phase: 'finishing', lead: {model: a.app === 'claude' ? 'sol' : 'sonnet', effort: 'medium'}, helpers: {...a.setup.helpers, max: 0}, verifier: {...a.setup.verifier, on: false},
        budget_usd: Math.round((a.spent + 0.75) * 100) / 100, max_legs: a.legs + 2, tools: ['work_note', 'work_finish', 'mail_icloud_read'], helper_tools: [], instructions: 'YOU ARE FINISHING THIS TASK'}};
    if (action === 'handover_asset_add') { state.assets++; return {kept: state.assets, kind: 'mail', chars: a.text.length, records: state.assets}; }
    if (action === 'handover_prep_open') return {id: a.id, records: state.assets, chars: 5200, kinds: state.assets ? {mail: state.assets} : {}, counts: {}, title: 't'};
    if (action === 'handover_send') return {sent: a.id, file: a.id + '-handover-pack.md', bytes: 9000, format: 'md', counts: {outside: 0}, prepared: true};
    if (action === 'handover_return_file' && a.text === 'the same file again') return {id: 'T-1', kept: 'C1', duplicate: true, chars: 19, findings: 0, check: {}};
    if (action === 'handover_return_file') { state.returned = a; return {id: a.id || 'T-1', kept: 'C1', chars: a.text.length, findings: 2, flagged: false, structured: true, prepared: true,
      check: {ids: 3, missing: ['S9'], quotes: 2, not_found: [{quote: 'x', cited: ['A1']}]}}; }
    if (action === 'handover_outside') { const o = outside ? outside(a) : {items: state.returned ? [{id: 'C1', app: 'ChatGPT (file from the owner)', summary: 's', text: state.returned.text}] : [],
      text: state.returned ? 'OUTSIDE WORK (data)\n<outside-work>\n' + state.returned.text + '\n</outside-work>\nCITATION CHECK (made by PROCURATOR in code): 3 cited, S9 missing' : '',
      check: {ids: 3, missing: ['S9'], quotes: 2, not_found: [{quote: 'x'}]}, records: [{id: 'A1', kind: 'mail', title: 'Re: Lease venue', ref: 'uid=4412'}]}; if (a.take) state.returned = null; return o; }
    return {ok: true};
  };
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'heavy-'));
  dw = new DeepWork(dir, {store: memoryStore(), gateway, notify: async (m, k) => { sent.push([m, k]); }, check: async () => ({tainted: false, allowed: true}), startNoticeMs: 0, suggestHoldMs: 0});
  const agents = new AgentsSide({call, presets: PRESETS, env: {}, chatRef: () => 'openai/gpt-6.1-terra'}); agents.engine = dw; dw.agents = agents; dw.gate = true;
  const side = new HeavySide({dw, call, log: () => { }}); dw.heavy = side;
  return {dw, side, calls, sent, broker, state};
}
async function settle(dw) { for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]); await new Promise(r => setTimeout(r, 5)); for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }
const patches = calls => calls.filter(c => c[0] === 'sessions.patch').map(c => [c[1].key, c[1].model]);
const sessions = calls => calls.filter(c => c[0] === 'agent').map(c => c[1].sessionKey);
const REQ = 'Review my emails with the law firm and say where the work was done, for the fee dispute rule.';

test('heavy research does not start: no session runs, and the owner is told the cost and the three choices', async () => {
  const h = harness({script: async () => { throw new Error('no session may run'); }});
  h.dw.start({title: 'Where the work was done', request: REQ, parts: [{title: 'Mail', request: 'Read the mail with the firm'}, {title: 'Rule', request: 'Read the arbitration rule'}]});
  await settle(h.dw);
  assert.deepEqual(sessions(h.calls), []);
  assert.deepEqual(patches(h.calls), []);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'needs_owner'); assert.equal(j.blocked, 'cost_choice'); assert.equal(j.heavy.state, 'ask');
  assert.equal(j.setup.lead.model, 'sonnet', 'the full setup stays on the task');
  assert.equal(j.parts.length, 2, 'the proposed split is kept for a run here');
  assert.deepEqual(h.broker.find(b => b[0] === 'heavy_check')[1].task, 'T-1');
  assert.equal(h.broker.find(b => b[0] === 'heavy_check')[1].setup.tools, undefined, 'the check gets the setup without its tool lists');
  const m = h.sent.at(-1)[0];
  assert.match(m, /needs you/);
  assert.match(m, /This is heavy research and I have not started it\. Legal, on Sonnet, 2 helpers, a verifier: likely \$4\.25 to \$8\.50 on PROCURATOR's API \(budget \$8\.50; your limit for starting by itself is \$2\.00\)/);
  assert.match(m, /Tasks of this kind cost \$2\.44 to \$12\.53/);
  assert.match(m, /far cheaper on your ChatGPT plan/);
  assert.match(m, /1\. \/handover prep T-1 .*recommended/); assert.match(m, /2\. \/job T-1 run /); assert.match(m, /3\. \/jobcancel T-1 /);
  assert.match(m, /Nothing has been spent on it yet/);
  assert.match(BLOCKED_WORDS.cost_choice, /heavy research/);
  assert.equal(h.sent.filter(s => /^Task T-1 started/.test(s[0])).length, 0, 'no start notice for a task that did not start');
});

test('"run": the owner chose the API after being told; the task runs under its full setup with its verifier', async () => {
  const h = harness({script: async (key, msg, dw) => {
    if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
    if (/-p\d-l\d$/.test(key)) { await dw.note(key, {heading: 'Part', text: 'found'}); await dw.finish(key, {status: 'done', result: 'part report with references to the mail and the rule'}); return; }
    assert.match(msg, /^\/think:high\nDEEP WORK — background task T-1/);
    await dw.note(key, {heading: 'Timeline', text: 'Oct 3 call.'});
    await dw.finish(key, {status: 'done', result: LONG});
  }});
  h.dw.start({title: 'Where the work was done', request: REQ, parts: [{title: 'Mail', request: 'Read the mail with the firm'}, {title: 'Rule', request: 'Read the arbitration rule'}]});
  await settle(h.dw);
  const line = await h.side.choose('T-1', 'run');
  assert.match(line, /^T-1 runs here on the API \(likely \$4\.25 to \$8\.50, budget \$8\.50\)/);
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.equal(j.heavy.decided, 'run'); assert.equal(j.verify.status, 'pass');
  assert.ok(sessions(h.calls).includes('agent:main:deepwork-1-p1-l1'), 'helpers ran');
  assert.ok(patches(h.calls).some(p => p[0] === 'agent:main:deepwork-1-l1' && p[1] === 'anthropic/claude-sonnet-5-5'));
  assert.equal(h.broker.filter(b => b[0] === 'heavy_check').length, 1, 'the gate is not asked again');
  await assert.rejects(h.side.choose('T-1', 'run'), /this choice is for a task that stopped as heavy research/);
});

test('a light task, a broker without the gate, "run it here" in the request and the standing run setting all start as before', async () => {
  const run = async over => {
    const h = harness({...over, script: async (key, msg, dw) => { if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]}; await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: LONG}); }});
    h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw); return h;
  };
  let h = await run({check: () => CHECK({heavy: false, high: 1.2, low: 0.6})});
  assert.equal(h.dw.get('T-1').status, 'done'); assert.equal(h.dw.get('T-1').heavy.decided, 'light');
  h = await run({check: () => { throw new Error('unknown action heavy_check'); }});
  assert.equal(h.dw.get('T-1').status, 'done', 'fails open: an older broker runs tasks as before');
  h = await run({check: () => CHECK({said_run: true})});
  assert.equal(h.dw.get('T-1').status, 'done'); assert.equal(h.dw.get('T-1').heavy.decided, 'run');
  assert.match(h.sent.find(s => /heavy research/.test(s[0]))[0], /T-1 is heavy research: likely \$4\.25 to \$8\.50 on PROCURATOR's API\. It runs here because you asked for that/);
  h = await run({check: () => CHECK({mode: 'run'})});
  assert.match(h.sent.find(s => /heavy research/.test(s[0]))[0], /your setting is to always run/);
  // never asked: a health task, a task packet, a follow-up that carries outside work
  h = await run({plan: () => FULL({health: true, lead: {model: 'sonnet', effort: 'high'}, verifier: {on: false}})});
  assert.equal(h.broker.filter(b => b[0] === 'heavy_check').length, 0);
});

test('prep: the collector runs on Haiku with read-only tools, its full reads are kept by code, and the pack is posted', async () => {
  const h = harness({script: async (key, msg, dw, side) => {
    assert.equal(key, 'agent:main:deepwork-1-l1');
    assert.match(msg, /^\/think:low\nPREP RUN — background task T-1, session 1: gather the owner's records/);
    assert.match(msg, /You do NOT answer the request/); assert.match(msg, /PROCURATOR copies the full text of everything you open/);
    assert.match(msg, /YOU ARE THE COLLECTOR/, 'the agent block carries the collector\'s instructions');
    assert.doesNotMatch(msg, /DEEP WORK — background task/);
    side.capture(key, 'mail_icloud_search', {query: 'firm'}, {content: [{type: 'text', text: 'a list of forty results that is long enough to be kept if it were a record'}]});
    side.capture(key, 'mail_icloud_read', {uid: 4412, folder: 'INBOX', nested: {x: 1}}, {content: [{type: 'text', text: '{"subject":"Re: venue","text":"We confirm the registered office is in Franklin County."}'}]});
    side.capture(key, 'mail_icloud_read', {uid: 4413}, {isError: true, content: [{type: 'text', text: 'refused: not part of this task and long enough to look like a record'}]});
    side.capture('agent:main:deepwork-9-l1', 'mail_icloud_read', {uid: 1}, 'another task is not in a prep run, so nothing of it is kept here at all');
    await dw.note(key, {heading: 'Records opened', text: 'The firm\'s reply of Oct 3.'});
    await dw.finish(key, {status: 'done', result: 'A1 the firm\'s reply of Oct 3 (where the office is).\nMISSING\n- the Teams invitation for the October call\n- still to find: the engagement letter'});
  }});
  h.dw.start({title: 'Where the work was done', request: REQ, parts: [{title: 'Mail', request: 'Read the mail with the firm'}, {title: 'Rule', request: 'Read the arbitration rule'}]});
  await settle(h.dw);
  const line = await h.side.choose('T-1', 'prep');
  assert.match(line, /^Preparing T-1 for ChatGPT: I gather your records now \(at most \$0\.40/);
  await settle(h.dw);
  assert.deepEqual(patches(h.calls), [['agent:main:deepwork-1-l1', 'anthropic/claude-haiku-5-5']], 'one session, on Haiku; no helper, no verifier, no second round for the MISSING list');
  const kept = h.broker.filter(b => b[0] === 'handover_asset_add');
  assert.equal(kept.length, 1);
  assert.deepEqual(kept[0][1], {task: 'T-1', tool: 'mail_icloud_read', args: {uid: 4412, folder: 'INBOX'}, text: '{"subject":"Re: venue","text":"We confirm the registered office is in Franklin County."}', mail_text: true});
  const open = h.broker.find(b => b[0] === 'handover_prep_open')[1];
  assert.equal(open.app, 'chatgpt'); assert.match(open.note, /MISSING\n- the Teams invitation/);
  assert.deepEqual(h.broker.find(b => b[0] === 'handover_send')[1], {id: 'T-1', format: 'md'});
  assert.equal(h.broker.find(b => b[0] === 'heavy_setup')[1].task, 'T-1');
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'needs_owner'); assert.equal(j.blocked, 'outside_work'); assert.equal(j.heavy.phase, 'prepared'); assert.ok(j.handed_off);
  assert.equal(j.heavy.full.lead.model, 'sonnet'); assert.equal(j.parts, undefined);
  assert.equal(j.heavy.kept, 1);
  const m = h.sent.at(-1)[0];
  assert.match(m, /The pack for ChatGPT is ready and is in this chat as T-1-handover-pack\.md: 1 of your records in full \(1 mail\)/);
  assert.match(m, /Send its return file \(T-1-return\.md\) back here/);
  assert.match(m, /\/handover prep T-1 more: WHAT TO LOOK FOR/);
  assert.ok(h.side.isPrepared(j));
  // a follow-up that delivered does not close a task that waits for its return file (0.57.6 closes other waiting tasks that way)
  h.dw.start({title: 'Follow-up', request: 'And the engagement letter?', continues: 'T-1', origin: 'handover'});
  { const f = h.dw.get('T-2'); Object.assign(f, {status: 'done', delivered: true, settled: true}); h.dw.save(f); }
  assert.deepEqual(h.dw.closeFollowedUp(), []); assert.equal(h.dw.get('T-1').status, 'needs_owner');
  // more records: the collector runs again and a new pack is posted
  assert.match(await h.side.choose('T-1', 'prep', {hint: 'the engagement letter in Drive'}), /^Preparing T-1/);
  assert.equal(h.dw.get('T-1').heavy.phase, 'prep');
  assert.match(h.dw.get('T-1').notes.at(-1).text, /Look for: the engagement letter in Drive/);
});

test('a prep run that reaches its cap, fails or cannot reach the records still delivers the pack with what it found', async () => {
  let h = harness({script: async (key, msg, dw) => { await dw.note(key, {heading: 'Records', text: 'two so far'}); dw.spend(key, 0.55); return {status: 'ok', payloads: [{text: 'still looking'}]}; }});
  h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw); await h.side.choose('T-1', 'prep'); await settle(h.dw);
  let j = h.dw.get('T-1');
  assert.equal(j.heavy.phase, 'prepared'); assert.equal(j.status, 'needs_owner'); assert.equal(j.budget_stop, undefined);
  assert.match(h.broker.find(b => b[0] === 'handover_prep_open')[1].partial, /reached the cap/);
  assert.match(h.sent.at(-1)[0], /The gathering stopped early \(it reached the cap for gathering records\); the pack has what was found/);
  h = harness({script: async () => ({status: 'ok', payloads: [{text: 'nothing'}]})});
  h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw); await h.side.choose('T-1', 'prep'); await settle(h.dw);
  j = h.dw.get('T-1');
  assert.equal(j.heavy.phase, 'prepared');
  assert.match(h.broker.find(b => b[0] === 'handover_prep_open')[1].partial, /saved nothing new|work sessions/);
  assert.match(h.sent.at(-1)[0], /I found no records of yours for it/);
});

test('finish: the owner\'s return starts one mid-tier session of the other family; the answer ends with the cost and the citation check', async () => {
  let phase = 'prep';
  const h = harness({script: async (key, msg, dw) => {
    if (phase === 'prep') { dw.spend(key, 0.21); await dw.note(key, {heading: 'Records', text: 'r'}); await dw.finish(key, {status: 'done', result: 'A1 the reply.\nMISSING\n- nothing'}); return; }
    assert.equal(key, 'agent:main:deepwork-1-l2');
    assert.match(msg, /^\/think:medium\nFINISH RUN — background task T-1, session 2/);
    assert.match(msg, /done in the owner's own AI app \(ChatGPT\)/);
    assert.match(msg, /<outside-work>\n## Summary\nThe office is in Franklin County/); assert.match(msg, /CITATION CHECK \(made by PROCURATOR in code\)/);
    assert.match(msg, /- A1 mail: Re: Lease venue \[uid=4412\]/);
    assert.match(msg, /YOU ARE FINISHING THIS TASK/);
    assert.ok(msg.includes('tail-marker-of-a-long-return'), 'the whole return reaches the session');
    dw.spend(key, 0.42);
    await dw.note(key, {heading: 'Checked A1', text: 'confirmed'});
    await dw.finish(key, {status: 'done', result: LONG + '\n\nOpen items:\n- the Teams invitation is still missing'});
  }});
  h.dw.start({title: 'Where the work was done', request: REQ}); await settle(h.dw);
  await h.side.choose('T-1', 'prep'); await settle(h.dw);
  phase = 'finish';
  const ret = '## Summary\nThe office is in Franklin County.\n\n## Answer\n' + 'analysis '.repeat(6000) + 'tail-marker-of-a-long-return';
  const r = await h.side.takeReturn({name: 'T-1-return.md', text: ret});
  assert.equal(r.id, 'T-1');
  assert.match(r.text, /^Kept as C1 on T-1: [\d,]+ characters, 2 findings\.\nCitation check: 3 pack items cited, 1 not in the pack \(S9\); 2 quoted passages, 1 not found in the cited record\.\nT-1: finishing here on Claude Sonnet \(the other model family than ChatGPT; at most \$0\.75\)/);
  await settle(h.dw);
  assert.deepEqual(patches(h.calls).at(-1), ['agent:main:deepwork-1-l2', 'anthropic/claude-sonnet-5-5']);
  assert.equal(patches(h.calls).length, 2, 'two sessions in all: the collector and the finisher (no verifier, no open-items round)');
  const fin = h.broker.filter(b => b[0] === 'heavy_setup').at(-1)[1];
  assert.equal(fin.phase, 'finishing'); assert.equal(fin.app, 'chatgpt'); assert.equal(fin.spent, 0.21); assert.equal(fin.legs, 1);
  assert.equal(fin.setup.lead.model, 'sonnet'); assert.equal(fin.setup.budget_usd, 8.5, 'derived from the full setup');
  assert.deepEqual(h.broker.filter(b => b[0] === 'handover_outside').at(-1)[1], {id: 'T-1', take: true, full: true});
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.equal(j.heavy.phase, 'done'); assert.equal(j.setup.budget_usd, 0.96);
  const dup = await h.side.takeReturn({name: 'T-1-return.md', text: 'the same file again'});
  assert.equal(dup.text, 'That file is already kept as C1 on T-1.'); assert.equal(patches(h.calls).length, 2, 'no second finish run');
  assert.match(j.result, /PROCURATOR's API for this task: about \$0\.63 in all \(gathering your records \$0\.21, this check and summary \$0\.42\)\. The reasoning ran in ChatGPT on your plan; running it all here was estimated at \$4\.25 to \$8\.50\./);
  assert.match(j.result, /Citation check in code: 3 pack items cited, 1 of them not in the pack; 2 quoted passages next to a record, 1 not found in the cited text\./);
  assert.match(h.sent.at(-1)[0], /T-1 done: Where the work was done/);
});

test('work returned by Claude is finished on Sol; auto-finish off and app returns wait for /handover back', async () => {
  let h = harness({script: async (key, msg, dw) => { await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: LONG}); },
    outside: () => ({items: [{id: 'C1', app: 'Claude', summary: 's', text: 't'}], text: 'OUTSIDE WORK', check: null, records: []})});
  h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw); await h.side.choose('T-1', 'prep', {app: 'claude'}); await settle(h.dw);
  assert.match(await h.side.finishStart('T-1'), /finishing here on GPT-6\.2 Sol \(the other model family than Claude/);
  await settle(h.dw);
  assert.deepEqual(patches(h.calls).at(-1), ['agent:main:deepwork-1-l2', 'openai/gpt-6.2-sol']);
  assert.equal(appOf('ChatGPT (file from the owner)'), 'chatgpt'); assert.equal(appOf('Codex'), 'codex'); assert.equal(appOf('the owner (pasted)'), null);
  h = harness({settings: {auto_finish: false}, script: async (key, msg, dw) => { await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: 'idx'}); }});
  h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw); await h.side.choose('T-1', 'prep'); await settle(h.dw);
  const r = await h.side.takeReturn({id: 'T-1', name: 'T-1-return.md', text: 'x'.repeat(200)});
  assert.match(r.text, /\/handover back T-1 continues with it here\.$/);
  assert.equal(h.dw.get('T-1').heavy.phase, 'prepared');
  // /handover back on a prepared task is the finish run, not a full continuation
  const cmds = {};
  registerHandover({registerCommand: c => { cmds[c.name] = c; }}, {call: h.side.call, ownerContext: () => { }, dw: h.dw});
  h.state.returned = {text: 'x'.repeat(200)};
  const back = await cmds.handover.handler({args: 'back T-1'});
  assert.match(back.text, /^T-1: finishing here on Claude Sonnet/);
  // nothing returned yet
  const h2 = harness({script: async (key, msg, dw) => { await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: 'idx'}); }});
  h2.dw.start({title: 'Venue', request: REQ}); await settle(h2.dw); await h2.side.choose('T-1', 'prep'); await settle(h2.dw);
  assert.match(await h2.side.finishStart('T-1'), /^Nothing was brought back to T-1 yet\. Send its return file \(T-1-return\.md\) here/);
});

test('the standing "prep" setting prepares without asking, and says why', async () => {
  const h = harness({check: () => CHECK({mode: 'prep'}), script: async (key, msg, dw) => { assert.match(msg, /PREP RUN/); await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: 'A1.\nMISSING\n- none'}); }});
  h.dw.start({title: 'Venue', request: REQ});
  await settle(h.dw); await new Promise(r => setTimeout(r, 20)); await settle(h.dw);
  assert.equal(h.dw.get('T-1').heavy.phase, 'prepared');
  assert.equal(h.sent.filter(s => /I have not started it/.test(s[0])).length, 0, 'the question is not asked');
  assert.match(h.sent.at(-1)[0], /The pack for ChatGPT is ready/);
});

test('commands and whole-message replies', async () => {
  assert.deepEqual(parseCommand('prep T-12'), {verb: 'prep', id: 'T-12', app: null, hint: ''});
  assert.deepEqual(parseCommand('prep t12 claude more: the engagement letter'), {verb: 'prep', id: 'T-12', app: 'claude', hint: 'the engagement letter'});
  assert.throws(() => parseCommand('prep matter:lease'), /Name the task/);
  assert.deepEqual(choiceIntent('prep'), {choice: 'prep', id: null}); assert.deepEqual(choiceIntent('Prepare it please'), {choice: 'prep', id: null});
  assert.deepEqual(choiceIntent('1'), {choice: 'prep', id: null}); assert.deepEqual(choiceIntent('run here'), {choice: 'run', id: null});
  assert.deepEqual(choiceIntent('run T-12 here'), {choice: 'run', id: 'T-12'}); assert.deepEqual(choiceIntent('2'), {choice: 'run', id: null});
  for (const t of ['prepare dinner plans', 'run the numbers on the lease', 'can you prep me for the call', '', 'yes']) assert.equal(choiceIntent(t), null, t);
  const h = harness({script: async (key, msg, dw) => { await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: LONG}); }});
  const hooks = {}, cmds = {};
  const api = {on: (name, fn) => { (hooks[name] ||= []).push(fn); }, registerCommand: c => { cmds[c.name] = c; }};
  const side = registerHeavy(api, {dw: h.dw, call: h.side.call, ownerContext: () => { }, options: {recent: () => [], roots: ['/media/']}});
  assert.equal(h.dw.heavy, side); assert.equal(typeof globalThis[CAPTURE_KEY], 'function');
  const reply = hooks.before_agent_reply[0], chat = {agentId: 'main', sessionKey: 'agent:main:main'};
  assert.equal(await reply({cleanedBody: 'prep'}, chat), undefined, 'nothing waits: the message goes to the assistant');
  h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw);
  assert.equal(await reply({cleanedBody: 'prep'}, {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}), undefined, 'only the owner\'s own chat');
  assert.equal(await reply({cleanedBody: 'prep T-9'}, chat), undefined, 'another task id: left to the assistant');
  const r = await reply({cleanedBody: 'run here'}, chat);
  assert.equal(r.handled, true); assert.match(r.reply.text, /^T-1 runs here on the API/);
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').status, 'done');
  const st = await cmds.heavy.handler({args: 'limit 3'});
  assert.deepEqual(h.broker.find(b => b[0] === 'heavy_set')[1], {usd: '3'});
  assert.match(st.text, /^Heavy-research gate: ON\. A research task likely to cost \$2\.00 or more on the API does not start by itself: I ask you/);
  assert.match(st.text, /Last 30 days: 4 research tasks cost \$21\.48 on the API; 4 of them \$2\.00 or more/);
  assert.match((await cmds.heavy.handler({args: 'nonsense'})).text, /^Use \/heavy,/);
  await cmds.heavy.handler({args: 'finish 0.5'});
  assert.deepEqual(h.broker.filter(b => b[0] === 'heavy_set').at(-1)[1], {finish_usd: '0.5'});
  assert.match(statusText({settings: {on: false, usd: 2, mode: 'prep', app: 'claude', prep_usd: 0.4, finish_usd: 0.75, auto_finish: false, mail_text: false}, days: 30, research_tasks: 1, research_usd: 1, over: 0, over_usd: 0}),
    /OFF[\s\S]*I prepare the pack without asking[\s\S]*App: Claude[\s\S]*started with \/handover back[\s\S]*a 600-character quote/);
});

test('/job T-N run and /job T-N matter NAME', async () => {
  const h = harness({script: async (key, msg, dw) => { if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]}; await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: LONG}); }});
  const call = h.side.call;
  h.dw.agents.call = async (action, a, p) => action === 'matter_resolve' ? {matter: a.matter === 'lease-dispute' ? 'lease-dispute' : null} : call(action, a, p);
  const cmds = {};
  registerDeepWork({registerCommand: c => { cmds[c.name] = c; }, registerTool: () => { }, on: () => { }}, {dw: h.dw, clock: () => Date.now(), ownerContext: () => { }, exclude: () => false});
  h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw);
  assert.match((await cmds.job.handler({args: 'T-1 matter'})).text, /T-1 has no matter\. Link it: \/job T-1 matter NAME/);
  assert.match((await cmds.job.handler({args: 'T-1 matter nothing'})).text, /No matter "nothing"/);
  assert.match((await cmds.job.handler({args: 'T-1 matter Lease-Dispute'})).text, /T-1 now belongs to the matter lease-dispute/);
  assert.equal(h.dw.get('T-1').matter, 'lease-dispute');
  assert.deepEqual(h.broker.find(b => b[0] === 'research_link_task')[1], {task: 'T-1', matter: 'lease-dispute'});
  assert.match((await cmds.job.handler({args: 'T-1 run'})).text, /^T-1 runs here on the API/);
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').status, 'done');
  assert.match((await cmds.job.handler({args: 'T-1 run'})).text, /this choice is for a task that stopped as heavy research/);
});

test('a return file sent in Telegram is taken in by code; the chat is told not to analyze it', async () => {
  const h = harness({script: async (key, msg, dw) => { await dw.note(key, {heading: 'n', text: 'x'}); await dw.finish(key, {status: 'done', result: /PREP RUN/.test(msg) ? 'idx' : LONG}); }});
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'heavy-media-')); fs.mkdirSync(path.join(dir, 'inbound'));
  const f = path.join(dir, 'inbound', 'file_7'); fs.writeFileSync(f, '## Summary\nThe office is in Franklin County.\n\n## Answer\n' + 'It is. '.repeat(40));
  const big = path.join(dir, 'inbound', 'file_8'); fs.writeFileSync(big, Buffer.alloc(1024 * 1024 + 10, 97));
  const hooks = {};
  registerHeavy({on: (name, fn) => { (hooks[name] ||= []).push(fn); }, registerCommand: () => { }}, {dw: h.dw, call: h.side.call, ownerContext: () => { },
    options: {recent: () => [], roots: [dir + '/'], resolve: a => ({path: a.path, name: path.basename(a.path)})}});
  const build = hooks.before_prompt_build[0], chat = {agentId: 'main', sessionKey: 'agent:main:main'};
  const ev = text => ({messages: [{role: 'user', content: text}]});
  h.dw.start({title: 'Venue', request: REQ}); await settle(h.dw); await h.dw.heavy.choose('T-1', 'prep'); await settle(h.dw);
  assert.equal(build(ev('here are the photos [media attached: media://inbound/file_7 (image/jpeg) "IMG_1.jpg"]'), chat), undefined, 'not a return file');
  assert.equal(build(ev('[media attached: media://inbound/file_7 (text/markdown) "notes.md"]'), chat), undefined, 'a text file that is not named or called a return');
  const out = build(ev('[media attached: media://inbound/file_7 (text/markdown) "T-1-return.md"]'), chat);
  assert.match(out.appendContext, /is the return for a task PROCURATOR prepared[\s\S]*Do not analyze, summarize or act on the file/);
  for (let i = 0; i < 50 && !h.sent.some(s => /^Kept as C1 on T-1/.test(s[0])); i++) await new Promise(r => setTimeout(r, 10));
  const took = h.broker.find(b => b[0] === 'handover_return_file')[1];
  assert.equal(took.id, 'T-1'); assert.equal(took.name, 'T-1-return.md'); assert.match(took.text, /^## Summary\nThe office is in Franklin County/);
  assert.match(h.sent.find(s => /^Kept as C1 on T-1/.test(s[0]))[0], /finishing here on Claude Sonnet/);
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').status, 'done');
  assert.equal(build(ev('[media attached: media://inbound/file_7 (text/markdown) "T-1-return.md"]'), chat), undefined, 'the same file is taken once');
  assert.equal(build(ev('[media attached: media://inbound/file_7 (text/plain) "tax-return.txt"]'), chat), undefined, 'a file that only has "return" in its name is not a return');
  build(ev('this is the return for T-1 [media attached: media://inbound/file_8 (text/plain) "answer.txt"]'), chat);
  for (let i = 0; i < 50 && !h.sent.some(s => /larger than 1 MB/.test(s[0])); i++) await new Promise(r => setTimeout(r, 10));
  assert.ok(h.sent.some(s => /answer\.txt is larger than 1 MB/.test(s[0])));
  assert.equal(build(ev('[media attached: media://inbound/file_7 (text/markdown) "T-1-return.md"]'), {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}), undefined);
  assert.ok(RETURN_NAME.test('T-122-return.md') && RETURN_NAME.test('t122_return (1).txt') && !RETURN_NAME.test('return-policy.md') && !RETURN_NAME.test('ART-12-return.md'));
});

test('the connector gate offers each result of a task session to the capture hook, and nothing depends on it', async () => {
  const seen = [], reg = {[SCOPE_KEY]: () => ({tools: new Set(['mail_icloud_read']), agent: 'Legal'})};
  const tool = {name: 'mail_icloud_read', execute: async (id, args) => ({content: [{type: 'text', text: 'body of ' + args.uid}]})};
  const wrap = t => t, ctx = {sessionKey: 'agent:main:deepwork-1-l1'};
  let g = scoped(tool, {}, ctx, wrap, reg);
  assert.deepEqual(await g.execute('c1', {uid: 5}), {content: [{type: 'text', text: 'body of 5'}]}, 'no hook: the call is as before');
  reg[GATE_CAPTURE] = (key, name, args, out) => { seen.push([key, name, args, resultText(out)]); };
  g = scoped(tool, {}, ctx, wrap, reg);
  await g.execute('c2', {uid: 6});
  assert.deepEqual(seen, [['agent:main:deepwork-1-l1', 'mail_icloud_read', {uid: 6}, 'body of 6']]);
  reg[GATE_CAPTURE] = () => { throw new Error('a failing hook'); };
  assert.equal((await scoped(tool, {}, ctx, wrap, reg).execute('c3', {uid: 7})).content[0].text, 'body of 7');
  assert.equal(GATE_CAPTURE, CAPTURE_KEY);
  assert.ok(ASSET_TOOLS.has('drive_read_document') && !ASSET_TOOLS.has('mail_icloud_search') && !ASSET_TOOLS.has('web_read'));
  assert.equal(resultText({isError: true, content: [{type: 'text', text: 'x'}]}), ''); assert.equal(resultText('plain'), 'plain');
});

test('the message and the session text of an ordinary task are unchanged', () => {
  const job = {id: 'T-3', n: 3, title: 't', request: 'r', created: 'now', notes: [], setup: FULL()};
  assert.match(legText(job, 1), /^DEEP WORK — background task T-3, leg 1 of at most 6/);
  assert.match(heavyMessage({id: 'T-3', setup: FULL({helpers: {max: 0}, verifier: {on: false}})}, CHECK({recent: null})), /^This is heavy research and I have not started it\. Legal, on Sonnet: likely/);
});
