// 0.57.3 (Dec 11 2026): legal research costs, from the Dec 10 live tests. A follow-up question runs light (mid tier, high effort,
// a third of the agent's own budget); a follow-up that drafts keeps the full setup; the verifier reads settled research as settled,
// re-checks only what a fix round changed, and its exact corrections are applied when the fix rounds are used up (T-101 shipped
// "Payer not confirmed" although its verifier had cited the email that confirms it).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {AgentsSide, verifierText, parseVerdict, parseReplaces, applyReplaces, resultHead} from './agents.mjs';
import {DeepWork, memoryStore} from './deepwork.mjs';
import {PRESETS, fallbacksFor, patchFor, LAST_RESORT} from './models.mjs';

const SETUP = (over = {}) => ({agent: 'legal', name: 'Legal', instructions: 'x', rules: [], read_first: [], lead: {model: 'opus', effort: 'xhigh'},
  helpers: {max: 3, model: 'sonnet', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'high'}, budget_usd: 30, base_budget: 12, max_legs: 6,
  tools: ['work_note', 'work_finish'], helper_tools: ['work_note', 'work_finish'], verifier_tools: [], health: false, model_notes: {}, reasons: {}, pick: {stakes: 'high'}, ...over});

function harness({script, plan = () => SETUP()} = {}) {
  const calls = [], sent = [];
  const runs = new Map(); let dw;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'agent') { const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(p.sessionKey, p.message, dw) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  const call = async (action, args) => {
    if (action === 'agent_plan') return plan(args);
    if (action === 'agent_task_overrides') return {overrides: []};
    if (action === 'research_pack') return {text: 'RESEARCH LEDGER for harlow-refund\n<research-ledger>\nRESOLVED: - [L1] HB 999 magistrate limit → $25,000 from Jan 1 2027\n</research-ledger>'};
    return {ok: true};
  };
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'c0573-'));
  dw = new DeepWork(dir, {store: memoryStore(), gateway, notify: async (m, k) => { sent.push([m, k]); }, check: async () => ({tainted: false, allowed: true}), startNoticeMs: 0, suggestHoldMs: 0});
  const side = new AgentsSide({call, presets: PRESETS, env: {}, chatRef: () => 'anthropic/claude-sonnet-5-6'}); side.engine = dw; dw.agents = side;
  return {dw, calls, sent};
}
async function settle(dw) { for (let i = 0; i < 60 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }
const EARLIER = {version: 1, id: 'T-1', n: 1, kind: 'job', status: 'done', title: 'Venue research', request: 'r', matter: 'harlow-refund', created_ms: 1,
  finished_ms: Date.now(), legs: [], notes: [], result: 'Fulton venue is likely proper if Georgia can reach the firm.', setup: SETUP()};

test('a follow-up question: Sonnet, high effort, no helpers, a third of the agent\'s own budget', async () => {
  const h = harness({script: async (key, m, dw) => { if (/-l\d/.test(key)) await dw.finish(key, {status: 'done', result: 'Answered from T-1 without new research.'}); else return {status: 'ok', payloads: [{text: 'PASS'}]}; }});
  await h.dw.store.put(structuredClone(EARLIER)); await h.dw.store.archive('T-1'); h.dw.nextN = 2;
  h.dw.start({title: 'Follow-up', request: 'Does the magistrate limit cover a $20,000 claim?', matter: 'harlow-refund', continues: 'T-1'});
  await settle(h.dw);
  const s = h.dw.get('T-2').setup;
  assert.deepEqual(s.lead, {model: 'sonnet', effort: 'high'});
  assert.equal(s.helpers.max, 0);
  assert.equal(s.budget_usd, 4, 'a third of $12, not of the tuned $30');
  assert.equal(s.verifier.on, true, 'high stakes keep the check');
  assert.match(s.reasons.continues, /continues T-1: no helpers, Sonnet, high effort, budget \$4\.00/);
});

test('a follow-up that drafts keeps the full setup', async () => {
  const h = harness({plan: () => SETUP({drafting: true}), script: async (key, m, dw) => { if (/-l\d/.test(key)) await dw.finish(key, {status: 'done', result: 'The draft complaint, with exhibits listed.'}); else return {status: 'ok', payloads: [{text: 'PASS'}]}; }});
  await h.dw.store.put(structuredClone(EARLIER)); await h.dw.store.archive('T-1'); h.dw.nextN = 2;
  h.dw.start({title: 'Draft', request: 'Draft the complaint against Harlow Law Firm LLC', matter: 'harlow-refund', continues: 'T-1'});
  await settle(h.dw);
  const j = h.dw.get('T-2');
  assert.equal(j.setup.helpers.max, 3);
  assert.equal(j.setup.budget_usd, 30);
  assert.equal(j.setup.lead.model, 'opus');
  assert.match(j.setup.reasons.continues, /continues T-1 \(a draft: full setup\)/);
  assert.match(j.context, /EARLIER TASK T-1/);
});

test('the owner\'s own model is kept on a follow-up', async () => {
  const h = harness({plan: () => SETUP({owner: {model: 'opus'}}), script: async (key, m, dw) => { if (/-l\d/.test(key)) await dw.finish(key, {status: 'done', result: 'Done on the owner\'s model as asked.'}); else return {status: 'ok', payloads: [{text: 'PASS'}]}; }});
  await h.dw.store.put(structuredClone(EARLIER)); await h.dw.store.archive('T-1'); h.dw.nextN = 2;
  h.dw.start({title: 'Follow-up', request: 'Look again at Gee v. Reingold for me', matter: 'harlow-refund', continues: 'T-1'});
  await settle(h.dw);
  assert.equal(h.dw.get('T-2').setup.lead.model, 'opus');
});

test('the verifier: settled research is not re-checked; a re-check reads what changed; REPLACE lines', () => {
  const job = {id: 'T-3', title: 'Venue', result: 'Oct 13, 2025: $4,000. Payer not confirmed.', notes: []};
  const t = verifierText(job, SETUP(), {label: 'GPT-6.2 Sol'}, 'RESEARCH LEDGER for harlow-refund');
  assert.match(t, /SETTLED RESEARCH \(0\.57\.3\)/);
  assert.match(t, /REPLACE: «exact text from the answer» => «the corrected text»/);
  assert.doesNotMatch(t, /RE-CHECK AFTER A FIX ROUND/);
  const again = verifierText({...job, fix_rounds: 1, verify: {status: 'issues', report: '- payer — uid 37627 — say the owner paid'}}, SETUP(), {label: 'GPT-6.2 Sol'});
  assert.match(again, /RE-CHECK AFTER A FIX ROUND[\s\S]*uid 37627/);
  const v = parseVerdict('ISSUES\n- "Payer not confirmed" — iCloud uid 37627 shows the owner paid by card — say so\n  REPLACE: «$4,000. Payer not confirmed.» => «$4,000, paid by the owner by credit card (iCloud uid 37627).»\n- a vague one');
  assert.equal(v.verdict, 'issues');
  assert.deepEqual(v.replaces, [{old: '$4,000. Payer not confirmed.', new: '$4,000, paid by the owner by credit card (iCloud uid 37627).'}]);
  assert.deepEqual(parseReplaces('REPLACE: «short» => «x»'), [], 'too short to place safely');
});

test('applyReplaces: only text that occurs exactly once is replaced', () => {
  const r = applyReplaces('A paid. B paid. Payer not confirmed for Oct 13.', [{old: 'Payer not confirmed for Oct 13.', new: 'The owner paid on Oct 13 (uid 37627).'}, {old: 'paid. B', new: 'x'}, {old: ' paid.', new: 'y'}]);
  assert.equal(r.text, 'A paid. B paid. The owner paid on Oct 13 (uid 37627).', 'a too-short text and one that occurs twice are left');
  assert.equal(r.applied, 1);
  const none = applyReplaces('same same same', [{old: 'same same', new: 'x'}]);
  assert.equal(none.applied, 0);
});

test('fix rounds used up: the verifier\'s exact corrections are applied and the header says so', async () => {
  let checks = 0;
  const h = harness({plan: () => SETUP({pick: {stakes: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'medium'}}),
    script: async (key, m, dw) => {
      if (/-v\d$/.test(key)) { checks++; return {status: 'ok', payloads: [{text: 'ISSUES\n- payer — uid 37627 — say the owner paid\n  REPLACE: «Payer not confirmed for Oct 13.» => «the owner paid on Oct 13 by credit card (uid 37627).»'}]}; }
      await dw.note(key, {heading: 'Payments', text: 'uid 37627'});
      await dw.finish(key, {status: 'done', result: 'Sept 13: $10,000 by the owner. Payer not confirmed for Oct 13. Dec 14: receipt to the owner.'});
    }});
  h.dw.start({title: 'Payments', request: 'Who paid what to the firm?'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(checks, 2, 'one fix round at medium stakes, then the second check');
  assert.equal(j.verify.applied, 1);
  assert.match(j.result, /the owner paid on Oct 13 by credit card \(uid 37627\)\./i);
  assert.doesNotMatch(j.result, /Payer not confirmed/);
  assert.match(resultHead(j), /still found issues after one fix round; 1 of its exact corrections applied/);
});

test('fix round text: edits, not a rewrite', async () => {
  const msgs = [];
  const h = harness({plan: () => SETUP({pick: {stakes: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'medium'}}),
    script: async (key, m, dw) => {
      if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: msgs.length > 1 ? 'PASS' : 'ISSUES\n- x — y — z'}]};
      msgs.push(m);
      await dw.finish(key, {status: 'done', result: 'An answer long enough for the engine to accept as a result.'});
    }});
  h.dw.start({title: 'Question', request: 'Question about the matter'});
  await settle(h.dw);
  assert.equal(msgs.length, 2, JSON.stringify(msgs.map(x => x.slice(0, 80))));
  assert.match(msgs[1], /Apply each fix as an edit to your previous answer: keep every other sentence as it is/);
});

test('Gemini closes the chat\'s fallbacks only when its key is on the gateway, and gets its place on the model list', () => {
  assert.deepEqual(fallbacksFor(PRESETS.terra, PRESETS, {ANTHROPIC_API_KEY: 'a'}), ['anthropic/claude-sonnet-5-6']);
  assert.deepEqual(fallbacksFor(PRESETS.terra, PRESETS, {ANTHROPIC_API_KEY: 'a', GEMINI_API_KEY: 'g'}), ['anthropic/claude-sonnet-5-6', LAST_RESORT]);
  assert.deepEqual(fallbacksFor(PRESETS.sonnet, PRESETS, {OPENAI_API_KEY: 'o', GEMINI_API_KEY: 'g'}), ['anthropic/claude-sonnet-5-5', PRESETS.sol.ref, LAST_RESORT]);
  const patch = patchFor('terra', {agents: {defaults: {models: {}}}}, PRESETS, {ANTHROPIC_API_KEY: 'a', GEMINI_API_KEY: 'g'});
  assert.deepEqual(patch.agents.defaults.models[LAST_RESORT], {alias: 'gflash'});
});

test('a stand-in on Gemini when both other providers are out (non-health only)', () => {
  const side = new AgentsSide({presets: PRESETS, env: {ANTHROPIC_API_KEY: 'a', OPENAI_API_KEY: 'o', GEMINI_API_KEY: 'g'}});
  side.markDown('anthropic'); side.markDown('openai');
  assert.equal(side.resolve('opus').name, 'argon');
  assert.throws(() => side.resolve('opus', {health: true}), /health task/);
});

test('chat on a matter gets its research ledger; nothing without a matter or a ledger', async () => {
  const {ledgerNote, LEDGER_CHAT_CHARS} = await import('./quality.mjs');
  const asked = [];
  const call = async (action, args) => { asked.push([action, args]); return {text: 'RESEARCH LEDGER for harlow-refund\n<research-ledger>\nRESOLVED: - [L1] HB 999 → $25,000\n' + 'x'.repeat(9000) + '\n</research-ledger>'}; };
  const n = await ledgerNote(call, 'harlow-refund', 'Which court should I file in?');
  assert.match(n, /RESEARCH LEDGER for harlow-refund/);
  assert.match(n, /Answer settled questions from the ledger above/);
  assert.ok(n.length < LEDGER_CHAT_CHARS + 300);
  assert.deepEqual(asked[0], ['research_pack', {matter: 'harlow-refund', request: 'Which court should I file in?'}]);
  assert.equal(await ledgerNote(call, '', 'x'), '');
  assert.equal(await ledgerNote(async () => ({text: ''}), 'harlow-refund', 'x'), '');
  assert.equal(await ledgerNote(async () => { throw new Error('down'); }, 'harlow-refund', 'x'), '');
});

test('a Legal draft on Opus offers Handover in its start note, with the task id filled in', async () => {
  const {startNote} = await import('./agents.mjs');
  const n = startNote(SETUP({drafting: true, lead: {model: 'opus', effort: 'high'}, budget_usd: 12}), {}, null);
  assert.match(n, /a draft on Claude Opus \(up to \$12\.00\)\. To write it in your Claude plan instead, at no API cost: \/handover ID claude, then \/handover back ID/);
  assert.doesNotMatch(startNote(SETUP({drafting: true, owner: {model: 'opus'}}), {}, null), /handover/, 'the owner chose Opus');
  assert.doesNotMatch(startNote(SETUP({lead: {model: 'sonnet', effort: 'high'}}), {}, null), /handover/);
  const h = harness({plan: () => SETUP({drafting: true, lead: {model: 'opus', effort: 'high'}, budget_usd: 12}),
    script: async (key, m, dw) => { if (/-l\d/.test(key)) await dw.finish(key, {status: 'done', result: 'The draft complaint with its exhibit list.'}); else return {status: 'ok', payloads: [{text: 'PASS'}]}; }});
  h.dw.start({title: 'Draft complaint', request: 'Draft the complaint against the firm'});
  await settle(h.dw);
  const notice = h.sent.find(s => /started/.test(s[0]));
  assert.match(notice[0], /\/handover T-1 claude, then \/handover back T-1 to have it checked here/);
});

test('a dashboard Hand off pauses a running task at its next session (the override queue)', async () => {
  let legs = 0, handed = false;
  const h = harness({script: async (key, m, dw) => {
    if (!/-l\d/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
    legs++;
    await dw.note(key, {heading: 'Step ' + legs, text: 'progress'});
    return {status: 'ok', payloads: [{text: 'more to do'}]};
  }});
  h.dw.agents.pending = async () => { if (legs >= 1 && !handed) { handed = true; return [{field: 'handoff', value: 'pause', by: 'dashboard'}]; } return []; };
  h.dw.start({title: 'Long research', request: 'Research the venue question in depth'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(legs, 1, 'no second session after the handoff');
  assert.equal(j.blocked, 'handed_off');
  assert.match(j.result, /Handed off to the dashboard's handoff \(Handover\)/);
});

test('search_web is registered and goes to the broker with its session and task', async () => {
  const {registerGoogleSearch} = await import('./gsearch.mjs');
  const tools = {}, calls = [];
  const api = {registerTool: (f, o) => { tools[o.name] = f; }, on: () => {}, registerCommand: () => {}};
  registerGoogleSearch(api, {call: async (a, args) => { calls.push([a, args]); return {available: true, results: []}; }, ownerContext: () => {}});
  const t = tools.search_web({sessionKey: 'agent:main:deepwork-12-l1'});
  await t.execute('x', {query: 'Georgia long-arm statute', recheck: true, reason: 'owner asked'});
  assert.deepEqual(calls[0], ['search_web', {query: 'Georgia long-arm statute', session_kind: 'job', task: 'T-12', recheck: true, reason: 'owner asked'}]);
});

test('a press the site confirms later closes the task that is still "needs owner" (T-95, Dec 10)', async () => {
  const sent = [], asked = [];
  const store = memoryStore();
  const T95 = {version: 1, id: 'T-95', n: 95, kind: 'job', status: 'needs_owner', blocked: 'needs_approval', title: 'Regulator complaint', request: 'r',
    created_ms: 1, finished_ms: Date.now() - 3600000, legs: [], notes: [], result: 'The form is filled; the site asked "Are you sure?" and needs you.'};
  const OTHER = {...T95, id: 'T-96', n: 96, title: 'Another task', result: 'x'};
  await store.put(structuredClone(T95)); await store.put(structuredClone(OTHER));
  const dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'c0573c-')), {store, gateway: async () => ({ok: true}), notify: async (m, k) => { sent.push([m, k]); }});
  await dw.load();
  const AT = Math.round(Date.now() / 1000);
  let answer = {confirmations: [{task_id: 'plan:ab12', at: AT, plan: 'ab12', reference: '75273ZOS-05397HZJ', label: 'Submit', job: 'T-95', detail: 'thank you'}]};
  dw.agents = {call: async (a, args) => { asked.push([a, args]); return answer; }};
  assert.equal(await dw.checkConfirmations(), 1);
  const j = dw.get('T-95');
  assert.equal(j.status, 'done'); assert.equal(j.blocked, undefined); assert.equal(j.confirmed_later.reference, '75273ZOS-05397HZJ');
  assert.match(j.result, /Update: the site now shows it went through \("Submit"\), reference 75273ZOS-05397HZJ\./);
  assert.equal(dw.get('T-96').status, 'needs_owner');
  await new Promise(r => setTimeout(r, 0));
  assert.match(sent[0][0], /^T-95 done: Regulator complaint\. Update/); assert.equal(sent[0][1], 'procurator-deepwork-confirmed:T-95');
  assert.equal(asked[0][0], 'web_confirmations');
  assert.equal(await dw.checkConfirmations(), 0, 'read at most every 2 minutes');
  dw.confAt = 0; answer = {confirmations: [{...answer.confirmations[0], job: null, task_id: 'c0ffee00c0ffee00', at: AT + 1}]};
  const w = dw.get('T-96'); w.web_tasks = ['c0ffee00c0ffee00']; dw.save(w);   // the browser task id T-96 waited on
  assert.equal(await dw.checkConfirmations(), 1); assert.equal(dw.get('T-96').status, 'done');
  assert.equal(asked[1][1].since, AT, 'asks only for newer confirmations');
});
