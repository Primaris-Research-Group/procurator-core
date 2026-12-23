// 0.58.5 hotfix 12: work guardrails (workguard.mjs). Broker side: test_0585_h12_guardrails.py.
// T-157 (Dec 22): a request to put emails into a task packet ran as research, cost $5.30 of a $4.50 budget and delivered nothing.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {AgentsSide} from './agents.mjs';
import {DeepWork, memoryStore, registerDeepWork, legText, partText, GUIDANCE} from './deepwork.mjs';
import {PRESETS} from './models.mjs';
import {scoped, SCOPE_KEY, GUARD_KEY, CAPTURE_KEY} from './connector-gate.mjs';
import {HeavySide, choiceIntent} from './heavy.mjs';
import {WorkGuard, registerWorkGuard, whoIs, fullRead, readKey, copiedShare, notesIntent, transferText, scopeLine} from './workguard.mjs';

const GUARD = (over = {}) => ({v: 1, shape: 'analysis', why: 'it asks for reasoning', window: null, records_cap: 60, verifier_records: 8, note_chars: 1200, gather_share: 0.6, verify_share: 0.15, hard: 1.1, ...over});
const SETUP = (over = {}) => ({agent: 'document-analyst', name: 'Document analyst', instructions: 'Quote exact text.', rules: [], read_first: [], shape: 'analysis',
  lead: {model: 'sonnet', effort: 'medium'}, helpers: {max: 3, model: 'haiku', effort: 'low'}, verifier: {on: true, model: 'other-family', checks: 'quotes', stakes: 'medium'},
  budget_usd: 4, max_legs: 6, tools: ['work_note', 'work_finish', 'mail_icloud_read', 'mail_icloud_search', 'outlook_mail'], helper_tools: ['work_note', 'work_finish', 'mail_icloud_read', 'mail_icloud_search'],
  verifier_tools: ['mail_icloud_read'], health: false, reasons: {}, pick: {by: 'model', reason: 'records', stakes: 'medium'}, guard: GUARD(), ...over});
const TRANSFER = (over = {}) => SETUP({shape: 'transfer', lead: {model: 'haiku', effort: 'low'}, helpers: {max: 0, model: 'haiku', effort: 'low'}, verifier: {on: false, model: 'other-family', stakes: 'medium'},
  budget_usd: 0.75, guard: GUARD({shape: 'transfer', records_cap: 30, why: 'it asks to move your records'}), ...over});
const MAIL = n => `Subject: RE: Unit 12 ${n}\nFrom: Dana <c@example.com>\nDate: Tue, 22 Dec 2026 20:18:38 +0000\n\n` + Array.from({length: 60}, (_, i) => `Sentence ${i} of message ${n} says the owners met on day ${i} and decided item ${n * 100 + i} after review.`).join(' ');
const REQ = 'transcribe this email conversation between me and the board and fold it into a task packet so I can analyze it with Codex';
const ANSWER = 'Here is the packet for the owner with the chronology, the facts and claims table and what is still not established about the Dec 3 letter and the rental intake.';

function harness({script = async () => { }, plan = () => SETUP(), register = false} = {}) {
  const calls = [], sent = [], broker = [], runs = new Map(); let dw;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'agent') { const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(p.sessionKey, p.message, dw, guard) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  const state = {assets: []};
  const call = async (action, a) => {
    broker.push([action, a]);
    if (action === 'agent_plan') return plan(a);
    if (action === 'agent_task_overrides') return {overrides: []};
    if (action === 'heavy_check') return {heavy: false, low: 0.3, high: 0.7, budget: 0.75, usd: 2, mode: 'ask', app: 'chatgpt', why: 'likely under your limit'};
    if (action === 'handover_asset_add') {
      const key = a.tool + '|' + JSON.stringify({...a.args, offset: undefined});
      const had = state.assets.indexOf(key); if (had < 0) state.assets.push(key);
      return {kept: had < 0 ? state.assets.length : null, why: had < 0 ? undefined : 'already kept', r: (had < 0 ? state.assets.length - 1 : had) + 1, title: 'RE: Unit 12', records: state.assets.length};
    }
    if (action === 'handover_record_index') return {records: state.assets.length, chars: 9000, text: state.assets.map((_, i) => `R${i + 1} mail: RE: Unit 12`).join('\n')};
    if (action === 'handover_packet_send') return {sent: a.id, file: a.id + '-packet.md', bytes: 9000, records: state.assets.length, chars: 8800, notes: 1, kinds: state.assets.length ? {mail: state.assets.length} : {}};
    if (action === 'handover_notes_send') return {sent: a.id, file: a.id + '-notes.md', bytes: 160000, chars: 158000, notes: 70, shown: 70, title: 't', has_answer: true};
    return {ok: true};
  };
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'guard-'));
  dw = new DeepWork(dir, {store: memoryStore(), gateway, notify: async (m, k) => { sent.push([m, k]); }, check: async () => ({tainted: false, allowed: true}), startNoticeMs: 0, suggestHoldMs: 0});
  const agents = new AgentsSide({call, presets: PRESETS, env: {OPENAI_API_KEY: 'x'}, chatRef: () => 'anthropic/claude-haiku-5-5'}); agents.engine = dw; dw.agents = agents; dw.gate = true;
  const heavy = new HeavySide({dw, call, log: () => { }}); dw.heavy = heavy;
  const guard = new WorkGuard({dw, call, log: () => { }}); dw.guard = guard;
  return {dw, guard, calls, sent, broker, state, call};
}
// A task record as the engine holds it mid-run, without starting sessions.
function put(h, n, over = {}) {
  const parts = over.parts ? over.parts.map((t, i) => ({k: i + 1, title: t, request: 'Read the ' + t + ' emails in iCloud.', status: 'running', summary: null,
    legs: [{n: 1, session: `agent:main:deepwork-${n}-p${i + 1}-l1`, outcome: 'running', run_id: 'r' + (i + 1)}]})) : undefined;
  const j = {version: 1, id: 'T-' + n, n, kind: 'job', title: 'Dana and Harbor Rentals', request: 'Analyze my correspondence with Dana and Harbor Rentals.', context: '', status: 'running', created_ms: Date.now(),
    legs: [], notes: [], result: null, delivered: false, setup: SETUP(), ...over, ...(parts ? {parts} : {})};
  h.dw.cache.set(j.id, j); h.dw.nextN = Math.max(h.dw.nextN, n + 1);
  return j;
}
const settle = async dw => { for (let i = 0; i < 60; i++) { await new Promise(r => setTimeout(r, 5)); await dw.flushAll(); if (!dw.active.size && !dw.tasks().some(j => ['queued', 'running'].includes(j.status))) break; } };
const tick = () => new Promise(r => setTimeout(r, 5));
const read = (uid, offset) => ({uid: String(uid), uidvalidity: '1', folder_id: 'inbox', ...(offset ? {offset} : {})});
const out = t => ({content: [{type: 'text', text: t}]});

test('a records request runs as one cheap session and its packet is built in code', async () => {
  const seen = [];
  const h = harness({plan: () => TRANSFER(), script: async (key, message, dw, guard) => {
    seen.push([key, message]);
    for (const uid of [62205, 62200]) { assert.equal(guard.pre(key, 'mail_icloud_read', read(uid)), null); guard.capture(key, 'mail_icloud_read', read(uid), out(MAIL(uid))); }
    await tick();
    await dw.note(key, {heading: 'Records so far', text: 'R1 Dana RE: Unit 12, Dec 22. R2 Dana RE: rental agreement, Dec 22.'});
    await dw.finish(key, {status: 'done', result: 'R1 mail: Dana RE: Unit 12, Dec 22.\nR2 mail: Dana RE: rental agreement, Dec 22.\nMISSING: the Dec 3 letter (an image).'});
  }});
  h.dw.start({title: 'board packet', request: REQ});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(seen.length, 1, 'one session: no helper, no verifier, no gap round');
  assert.match(seen[0][1], /^\/think:low\nRECORDS TASK/);
  assert.match(seen[0][1], /PROCURATOR copies the full text of everything you open/);
  assert.match(seen[0][1], /may open at most 30 records/);
  assert.equal(j.status, 'done'); assert.equal(j.records, 2); assert.equal(j.packet.file, 'T-1-packet.md');
  const adds = h.broker.filter(x => x[0] === 'handover_asset_add');
  assert.equal(adds.length, 2); assert.equal(adds[0][1].role, 'lead'); assert.ok(adds[0][1].text.includes('Sentence 59'), 'the whole text goes to the broker, not through a model');
  const pk = h.broker.find(x => x[0] === 'handover_packet_send');
  assert.match(pk[1].index, /MISSING: the Dec 3 letter/);
  const msg = h.sent.map(x => x[0]).join('\n');
  assert.match(msg, /The packet is in this chat as T-1-packet\.md: 2 of your records in full \(2 mail\)/);
  assert.match(msg, /copied by code/);
  assert.ok(!h.calls.some(c => c[0] === 'agent' && /-v\d+$/.test(c[1].sessionKey)), 'no verifier session');
});

test('a records task that reaches its cap still delivers the packet of what it opened', async () => {
  const h = harness({plan: () => TRANSFER(), script: async (key, _m, dw, guard) => {
    guard.capture(key, 'mail_icloud_read', read(1), out(MAIL(1))); await tick();
    await dw.note(key, {heading: 'Records so far', text: 'R1 one message.'});
    dw.spend(key, 0.80);
  }});
  h.dw.start({title: 'board packet', request: REQ});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.ok(!j.budget_stop);
  assert.match(j.result, /The gathering stopped early: it reached its cap of \$0\.75/);
  assert.match(h.broker.find(x => x[0] === 'handover_packet_send')[1].partial, /cap of \$0\.75/);
});

test('a note is a pointer: a copy of a kept record is refused, a finding is saved', async () => {
  const h = harness({script: async (key, _m, dw, guard) => {
    guard.capture(key, 'mail_icloud_read', read(7), out(MAIL(7))); await tick();
    await assert.rejects(dw.note(key, {heading: 'INBOX 7 verbatim', text: 'NEW TEXT (verbatim): ' + MAIL(7).slice(80, 3000)}), /word for word[\s\S]*Save a pointer instead[\s\S]*R1/);
    await dw.note(key, {heading: 'INBOX 7', text: 'R1: Dana, Dec 22. Says the decision is not refundable: "the owners met on day 3".'});
    await dw.note(key, {heading: 'My analysis', text: 'Chronology in my own words. ' + Array.from({length: 120}, (_, i) => `Point ${i}: the refund window and the letter disagree on date ${i}.`).join(' ')});
    await dw.note(key, {heading: 'Transcription: the Dec 22 letter (scanned)', text: MAIL(7).slice(80, 2000)});
    await dw.finish(key, {status: 'done', result: ANSWER});
  }, plan: () => SETUP({helpers: {max: 0}, verifier: {on: false}})});
  h.dw.start({title: 'Analysis', request: 'Analyze my correspondence with Dana and tell me where the refund stands.'});
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').notes.filter(n => n.leg > 0).length, 3);
  assert.deepEqual([copiedShare('short', []).share, copiedShare(MAIL(7), [{r: 4, norm: MAIL(7).toLowerCase().replace(/[^a-z0-9]+/g, ' ')}]).r], [0, 4]);
  // a records task: every long note is refused, whatever it says
  const g = h.guard, j = {setup: TRANSFER(), kind: 'job'};
  assert.match(g.noteProblem(j, 'x', 'y'.repeat(1300)), /one line per record/);
  assert.equal(g.noteProblem({setup: SETUP({guard: undefined})}, 'x', MAIL(7)), null, 'a task planned before this release is left alone');
});

test('a record the task keeps is not read twice by its helpers; the lead and the verifier may read it', async () => {
  const h = harness();
  put(h, 1, {parts: ['Dana', 'Harbor Rentals']});
  const p1 = 'agent:main:deepwork-1-p1-l1', p2 = 'agent:main:deepwork-1-p2-l1', lead = 'agent:main:deepwork-1-l1', ver = 'agent:main:deepwork-1-v1';
  assert.equal(h.guard.pre(p1, 'mail_icloud_read', read(62205)), null);
  h.guard.capture(p1, 'mail_icloud_read', read(62205), out(MAIL(1))); await tick();
  const again = h.guard.pre(p2, 'mail_icloud_read', read(62205));
  assert.match(again.answer, /^ALREADY KEPT: this is record R1 \(RE: Unit 12\), opened in full by part 1/);
  assert.equal(h.guard.pre(p2, 'mail_icloud_read', read(62205)), null, 'asked twice: it is read');
  assert.match(h.guard.pre(p1, 'mail_icloud_read', read(62205)).answer, /ALREADY KEPT/);
  assert.equal(h.guard.pre(p2, 'mail_icloud_read', read(62205, 20000)), null, 'the next page of a long message is another read');
  assert.equal(h.guard.pre(lead, 'mail_icloud_read', read(62205)), null);
  assert.equal(h.guard.pre(ver, 'mail_icloud_read', read(62205)), null);
  assert.equal(h.guard.pre(p2, 'mail_icloud_search', {from: 'dana'}), null, 'a search is never a record');
  assert.equal(h.dw.get('T-1').records, 1);
  assert.deepEqual([fullRead('outlook_mail', {op: 'search'}), fullRead('outlook_mail', {op: 'open'}), fullRead('mail_icloud_search', {})], [false, true, false]);
  assert.equal(readKey('outlook_mail', {op: 'open', message_id: 'AAQ', query: 'x', max_chars: 9}), 'outlook_mail|message_id=AAQ|op=open');
  assert.deepEqual([whoIs(p2), whoIs(ver).role, whoIs('agent:main:main')], [{id: 'T-1', role: 'helper', part: 2}, 'verifier', null]);
});

test('record limits: the task, a page of a record it has, and the verifier', async () => {
  const h = harness();
  put(h, 1, {setup: SETUP({guard: GUARD({records_cap: 2, verifier_records: 1})})});
  const lead = 'agent:main:deepwork-1-l1', ver = 'agent:main:deepwork-1-v1';
  for (const uid of [1, 2]) { assert.equal(h.guard.pre(lead, 'mail_icloud_read', read(uid)), null); h.guard.capture(lead, 'mail_icloud_read', read(uid), out(MAIL(uid))); await tick(); }
  assert.match(h.guard.pre(lead, 'mail_icloud_read', read(3)).refuse, /has opened 2 records, its limit \(2\)[\s\S]*\/job T-1 records N/);
  assert.equal(h.guard.pre(lead, 'mail_icloud_read', read(2, 20000)), null, 'the rest of a record it has');
  assert.equal(h.guard.pre(lead, 'mail_icloud_search', {from: 'x'}), null);
  h.guard.capture(ver, 'mail_icloud_read', read(9), out(MAIL(9))); await tick();
  assert.match(h.guard.pre(ver, 'mail_icloud_read', read(10)).refuse, /A verifier checks, it does not research/);
  assert.equal(h.guard.pre(ver, 'mail_icloud_read', read(1)), null, 'a record the task has is always open to the check');
  const k = h.dw.get('T-1'); k.records_cap = 5; h.dw.save(k);
  assert.equal(h.guard.pre(lead, 'mail_icloud_read', read(3)), null, 'the owner raised it');
});

test('the budget is charged to each session as it runs, and each has its share', async () => {
  const h = harness();
  put(h, 1, {parts: ['Dana', 'Harbor Rentals']});
  const p1 = 'agent:main:deepwork-1-p1-l1', p2 = 'agent:main:deepwork-1-p2-l1', lead = 'agent:main:deepwork-1-l1', ver = 'agent:main:deepwork-1-v1';
  h.dw.spend(p1, 1.19); assert.equal(h.guard.pre(p1, 'mail_icloud_search', {}), null, 'under its share: $4 x 60% / 2 helpers = $1.20');
  h.dw.spend(p1, 0.02);
  assert.match(h.guard.pre(p1, 'mail_icloud_search', {}).refuse, /This part has used its share of the task's budget \(\$1\.21 of \$1\.20; the task's budget is \$4\.00\)[\s\S]*work_finish/);
  assert.equal(h.guard.pre(p1, 'work_note', {}), null); assert.equal(h.guard.pre(p1, 'work_finish', {}), null);
  assert.equal(h.guard.pre(p2, 'mail_icloud_search', {}), null, 'the other helper has its own share');
  assert.ok(h.guard.partOver(h.dw.get('T-1'), 1)); assert.ok(!h.guard.partOver(h.dw.get('T-1'), 2));
  assert.deepEqual(h.dw.get('T-1').spent_by, {p1: 1.21});
  h.dw.spend(ver, 0.61); assert.match(h.guard.pre(ver, 'mail_icloud_read', read(1)).refuse, /The check has used the share of the budget kept for checking[\s\S]*PASS or ISSUES/);
  h.dw.spend(lead, 1.5); assert.equal(h.guard.pre(lead, 'mail_icloud_read', read(5)), null, 'with helpers the lead may read until 85% ($3.40); spent $3.32');
  h.dw.spend(lead, 0.1); assert.match(h.guard.pre(lead, 'mail_icloud_read', read(5)).refuse, /Write the deliverable now/);
  assert.match(h.dw.describe(h.dw.get('T-1')), /Cost by session: helper 1 \$1\.21 · verifier \$0\.61 · lead \$1\.60/);
  // a single session gathers up to 75%
  put(h, 2, {setup: SETUP({budget_usd: 2}), spent_usd: 1.49});
  assert.equal(h.guard.pre('agent:main:deepwork-2-l1', 'mail_icloud_read', read(1)), null);
  h.dw.spend('agent:main:deepwork-2-l1', 0.02); assert.ok(h.guard.pre('agent:main:deepwork-2-l1', 'mail_icloud_read', read(1)).refuse);
});

test('what a task spent is never written back down by a writer holding an older copy', () => {
  const h = harness(); put(h, 1, {parts: ['Dana', 'Harbor Rentals']});
  const stale = h.dw.get('T-1');                                  // helper 1 is saving a note ...
  h.dw.spend('agent:main:deepwork-1-p2-l1', 0.5);                 // ... while helper 2's model call is charged
  stale.notes.push({at: 1, leg: 1, part: 1, heading: 'Part 1 · x', text: 'y'}); h.dw.save(stale);
  const j = h.dw.get('T-1');
  assert.equal(j.spent_usd, 0.5); assert.deepEqual(j.spent_by, {p2: 0.5}); assert.equal(j.notes.length, 1);
});

test('at 110% of the budget the running sessions are stopped, once', async () => {
  const h = harness();
  put(h, 1, {parts: ['Dana', 'Harbor Rentals']});
  h.dw.spend('agent:main:deepwork-1-p1-l1', 4.39); await tick();
  assert.equal(h.calls.filter(c => c[0] === 'chat.abort').length, 0);
  h.dw.spend('agent:main:deepwork-1-p2-l1', 0.02); h.dw.spend('agent:main:deepwork-1-p2-l1', 0.02); await tick();
  const aborts = h.calls.filter(c => c[0] === 'chat.abort');
  assert.deepEqual(aborts.map(c => c[1]), [{sessionKey: 'agent:main:deepwork-1-p1-l1', runId: 'r1'}, {sessionKey: 'agent:main:deepwork-1-p2-l1', runId: 'r2'}]);
});

test('T-157: the answer a task had written is delivered when the budget stops its fix round', async () => {
  const draft = 'B2. Opening. A direct lookup found UID 1078. B3. Dec 4, 5:58 PM: Rosa says the $1,200 was paid; no receipt seen [A]. ' + ANSWER;
  const issues = '1. The $1,200 payment was confirmed.\n   REPLACE: «Dec 4, 5:58 PM: Rosa says the $1,200 was paid; no receipt seen [A].» => «Dec 4, 5:58 PM: Rosa reported paying $1,200 [A]. On Dec 7 Hannah Lewis confirmed receipt [D].»';
  let n = 0;
  const h = harness({plan: () => SETUP({helpers: {max: 0}, budget_usd: 4.5}), script: async (key, message, dw) => {
    n++;
    if (/-v1$/.test(key)) { dw.spend(key, 0.9); return {status: 'ok', payloads: [{text: 'ISSUES\n' + issues}]}; }
    dw.spend(key, 4.4); await dw.finish(key, {status: 'done', result: draft});
  }});
  h.dw.start({title: 'board packet', request: 'Analyze my correspondence with Dana and write the packet with facts versus claims.'});
  await settle(h.dw);
  const j = h.dw.get('T-1'), msg = h.sent.map(x => x[0]).join('\n');
  assert.equal(n, 1, 'the lead only: $4.40 of $4.50 leaves no room for the check, so it is not started');
  assert.equal(j.status, 'done'); assert.match(j.verify.reason, /had used its budget/);
  assert.match(msg, /B2\. Opening/);
  // the path T-157 took: the check ran, found issues, and the budget stopped the fix round
  const h2 = harness({plan: () => SETUP({helpers: {max: 0}, budget_usd: 4.5}), script: async (key, message, dw) => {
    if (/-v1$/.test(key)) { dw.spend(key, 0.9); return {status: 'ok', payloads: [{text: 'ISSUES\n' + issues}]}; }
    dw.spend(key, 3.7); await dw.finish(key, {status: 'done', result: draft});
  }});
  h2.dw.guard.noRoomToFix = () => false;      // as before this release: the fix round is scheduled, then the budget check stops the task
  h2.dw.start({title: 'board packet', request: 'Analyze my correspondence with Dana and write the packet with facts versus claims.'});
  await settle(h2.dw);
  const k = h2.dw.get('T-1'), m2 = h2.sent.map(x => x[0]).join('\n');
  assert.equal(k.status, 'done'); assert.ok(!k.budget_stop);
  assert.match(k.result, /On Dec 7 Hannah Lewis confirmed receipt/, 'the verifier\'s exact correction is applied in code');
  assert.match(m2, /did not finish \(it reached its budget of \$4\.50[\s\S]*1 of the verifier's exact corrections were applied in code/);
  assert.match(m2, /The verifier's issues:/);
  assert.ok(!/before finishing\. Its \d+ notes are kept/.test(m2), 'never "reached its budget before finishing" when an answer exists');
  // with the release as built: no fix round is scheduled without room; the corrections are applied and the answer goes out once
  const h3 = harness({plan: () => SETUP({helpers: {max: 0}, budget_usd: 4.5}), script: async (key, message, dw) => {
    if (/-v1$/.test(key)) { dw.spend(key, 0.9); return {status: 'ok', payloads: [{text: 'ISSUES\n' + issues}]}; }
    dw.spend(key, 3.7); await dw.finish(key, {status: 'done', result: draft});
  }});
  h3.dw.start({title: 'board packet', request: 'Analyze my correspondence with Dana and write the packet with facts versus claims.'});
  await settle(h3.dw);
  const q = h3.dw.get('T-1');
  assert.equal(q.status, 'done'); assert.equal(q.verify.applied, 1); assert.ok(!q.fix_rounds);
  assert.match(q.result, /On Dec 7 Hannah Lewis confirmed receipt/);
});

test('a task stopped that way before this release hands its answer over with /job T-N draft; notes and packet as files', async () => {
  const h = harness();
  const commands = {}, hooks = {};
  const api = {registerTool() { }, registerCommand(c) { commands[c.name] = c; }, on(name, fn) { (hooks[name] ||= []).push(fn); }};
  registerDeepWork(api, {dw: h.dw, clock: {begin() { }, end() { }, elapsed: () => 0, handedOff: () => false, handoff() { }}, ownerContext: () => ({})});
  const guard = registerWorkGuard(api, {dw: h.dw, call: h.call, ownerContext: () => ({})});
  clearInterval(globalThis[Symbol.for('procurator.deepwork.sweep')]); clearInterval(globalThis[Symbol.for('procurator.deepwork.park')]);
  h.dw.start({title: 'board, Dana and Harbor Rentals Codex packet', request: 'okay go ahead, transcribe this email conversation and fold it into a task packet'});
  const j = h.dw.get('T-1');
  Object.assign(j, {status: 'needs_owner', budget_stop: true, settled: true, delivered: true, setup: SETUP({guard: undefined, budget_usd: 4.5}), spent_usd: 5.3, fix_rounds: 1,
    draft_result: 'THE PACKET the lead wrote. ' + ANSWER, result: 'It reached its budget of $4.50 (spent about $5.30) before finishing. Its 70 notes are kept.',
    verify: {status: 'issues', model: 'GPT-6.2 Sol', report: '1. Reconcile the ACGME dates.', round: 0}, notes: [{at: 1, leg: 1, heading: 'n', text: 't'}]});
  h.dw.save(j);
  const run = async a => (await commands.job.handler({args: a})).text;
  assert.match(await run('T-1 draft'), /the answer it had written is being sent now/);
  await settle(h.dw);
  const k = h.dw.get('T-1'), msg = h.sent.map(x => x[0]).join('\n');
  assert.equal(k.status, 'done'); assert.match(k.result, /^THE PACKET the lead wrote/);
  assert.match(msg, /THE PACKET the lead wrote[\s\S]*|The verifier's issues/); assert.match(msg, /Reconcile the ACGME dates/);
  assert.match(await run('T-1 notes'), /its 70 saved notes are in this chat as T-1-notes\.md, in order and in full \(158,000 characters\), with the answer it had written[\s\S]*nothing was spent/);
  assert.match(await run('T-1 packet'), /the packet is in this chat as T-1-packet\.md/);
  assert.match(await run('T-1 records 80'), /may now open up to 80 records/);
  assert.match(await run('T-1 records'), /Use \/job T-1 records N/);
  // "Just show me the 70 notes" as the whole message: answered in code, no task, no model
  const reply = await hooks.before_agent_reply.at(-1)({cleanedBody: 'Just show me the 70 notes'}, {agentId: 'main', sessionKey: 'agent:main:main'});
  assert.equal(reply.handled, true); assert.match(reply.reply.text, /T-1: its 70 saved notes/);
  assert.equal(h.dw.tasks().length, 1, 'no second task');
  assert.equal(await hooks.before_agent_reply.at(-1)({cleanedBody: 'show me the notes and tell me what to do'}, {agentId: 'main', sessionKey: 'agent:main:main'}), undefined);
  assert.deepEqual([notesIntent('send me the notes of T-157'), notesIntent('notes on my case')], [{id: 'T-157'}, null]);
  assert.match(GUIDANCE, /never start a task or a pack for that/);
  assert.ok(guard === h.dw.guard);
});

test('through the connector gate: refuse, answer in code, run and keep', async () => {
  const h = harness();
  put(h, 1, {setup: SETUP({guard: GUARD({records_cap: 1})})});
  const registry = {}; registry[SCOPE_KEY] = () => ({tools: new Set(['mail_icloud_read', 'work_note']), agent: 'Document analyst'});
  new HeavySide({dw: h.dw, call: h.call, log: () => { }}).publish(registry);
  h.guard.publish(registry); h.guard.publish(registry);     // a second registration does not stack the capture
  let ran = 0;
  const tool = {name: 'mail_icloud_read', async execute(_id, a) { ran++; return out(MAIL(a.uid)); }};
  const built = scoped(tool, {name: 'mail_icloud_read'}, {sessionKey: 'agent:main:deepwork-1-l1'}, t => t, registry);
  assert.match((await built.execute('c1', read(1))).content[0].text, /Sentence 59/); await tick();
  assert.equal(h.broker.filter(x => x[0] === 'handover_asset_add').length, 1, 'kept once');
  assert.match((await built.execute('c2', read(1))).content[0].text, /^ALREADY KEPT/);
  const refused = await built.execute('c3', read(2));
  assert.equal(refused.isError, true); assert.match(refused.content[0].text, /its limit \(1\)/);
  assert.equal(ran, 1, 'neither the repeat nor the refused call reached the mailbox');
  // a chat session and a task with no guard are untouched
  assert.equal(h.guard.pre('agent:main:main', 'mail_icloud_read', read(3)), null);
  const k = h.dw.get('T-1'); k.setup = SETUP({guard: undefined}); h.dw.save(k);
  assert.equal(h.guard.pre('agent:main:deepwork-1-l1', 'mail_icloud_read', read(3)), null);
  registry[GUARD_KEY] = () => { throw new Error('boom'); };
  assert.match((await built.execute('c4', read(4))).content[0].text, /Sentence/, 'a guard that fails never blocks a tool');
});

test('what the sessions are told', () => {
  const job = {id: 'T-9', title: 'x', request: 'Analyze my mail with Dana from today.', notes: [], parts: [{k: 1, title: 'a', request: 'b'}, {k: 2, title: 'c', request: 'd'}], setup: SETUP({guard: GUARD({window: {days: 0, words: 'today'}})})};
  const lead = legText(job, 1), part = partText(job, job.parts[0], 1);
  assert.match(lead, /SCOPE \(PROCURATOR enforces the limit\): The owner named the period: today\./);
  assert.match(lead, /a work_note that is a POINTER, never a copy/); assert.match(part, /POINTER, never a copy[\s\S]*answered with its R number/);
  assert.ok(!/work that is not in a note is lost and will be redone/.test(lead));
  assert.match(scopeLine({setup: SETUP()}), /names no period\. Take the latest exchange on each thread/);
  assert.match(scopeLine({setup: SETUP({guard: GUARD({window: {all: true}})})}), /go back as far as the records go/);
  const old = legText({...job, setup: SETUP({guard: undefined})}, 1);
  assert.match(old, /work that is not in a note is lost and will be redone/); assert.ok(!/SCOPE \(/.test(old));
  assert.match(transferText({id: 'T-1', title: 't', request: 'r', setup: TRANSFER()}, 1), /Finish with work_finish[\s\S]*MISSING/);
  assert.deepEqual([choiceIntent('Prepare the chatGPT pack for 0.40'), choiceIntent('prepare a reply to Dana'), choiceIntent('run it here for 1-2 dollars'), choiceIntent('run the numbers')],
    [{choice: 'prep', id: null, app: 'chatgpt'}, null, {choice: 'run', id: null}, null]);
});

// 0.59.2: the owner may write Spanish.
test('the notes, and the choice for a heavy task, are read in Spanish too', () => {
  for (const [t, id] of [['Muéstreme las notas', null], ['envíame todas las notas de la tarea T-157', 'T-157'], ['¿Puede enviarme las notas de la T-12?', 'T-12'], ['Por favor, mándeme sus 70 notas guardadas', null]])
    assert.deepEqual(notesIntent(t), {id}, t);
  for (const t of ['envíame las notas del examen de mi hija', 'dame una nota', 'las notas de mi caso', 'muéstrame los correos']) assert.equal(notesIntent(t), null, t);
  for (const [t, want] of [['Prepara el paquete de ChatGPT por 0.40', {choice: 'prep', id: null, app: 'chatgpt'}], ['prepárelo para Claude', null], ['Prepare el paquete para Codex, T-9', {choice: 'prep', id: 'T-9', app: 'codex'}],
    ['ejecútalo aquí por 2 dólares', {choice: 'run', id: null}], ['hazlo aquí', {choice: 'run', id: null}], ['prepara', {choice: 'prep', id: null}], ['usa la API', {choice: 'run', id: null}]])
    if (want) assert.deepEqual(choiceIntent(t), want, t); else assert.equal(choiceIntent(t)?.choice, 'prep', t);
  for (const t of ['prepara la cena para dos', 'ejecuta el informe de ventas', 'usa el español', 'hazlo mañana', 'corre a la tienda']) assert.equal(choiceIntent(t), null, t);
});

test('its messages reach a Spanish owner in Spanish', async () => {
  const {out: say, setLanguage} = await import('./i18n.mjs');
  const h = harness(); put(h, 5); setLanguage('es');
  try {
    assert.match(say(await h.guard.sendNotes('T-5')), /^T-5: sus 70 notas guardadas están en este chat como T-5-notes\.md[\s\S]*no se gastó nada\.$/);
    h.state.assets.push('a', 'b');
    assert.match(say(await h.guard.sendPacket('T-5')), /^T-5: el paquete está en este chat como T-5-packet\.md \(2 registros completos/);
  } finally { setLanguage(null); }
});
