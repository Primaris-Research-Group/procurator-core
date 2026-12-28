// 0.49.0 agents on the plugin side: model resolution, the health rule at leg start, the tool-scope lookup, the agent block,
// and the work engine under an agent (plan before the first session, model per session, verifier round, budget, overrides).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {AgentsSide, agentModels, agentText, verifierText, parseVerdict, setupLine, agentSlug, agentId, clampEffort, startNotice, startNote, resultHead, providerProblem, PROVIDER_DOWN_MS, requestRefused, STEP_BACK_MS} from './agents.mjs';
import {DeepWork, memoryStore, hintsFrom, legOf} from './deepwork.mjs';
import {PRESETS} from './models.mjs';
import {scopeFor, SCOPE_KEY} from './connector-gate.mjs';

const SETUP = (over = {}) => ({agent: 'legal', name: 'Legal', instructions: 'Build the fact table first.', rules: ['Never files, signs or settles.'], read_first: ['matter.facts'],
  lead: {model: 'opus', effort: 'high'}, helpers: {max: 2, model: 'sonnet', effort: 'medium'}, verifier: {on: true, model: 'other-family', checks: 'each statement'},
  budget_usd: 9, max_legs: 6, tools: ['work_note', 'work_finish', 'documents_x'], helper_tools: ['work_note', 'work_finish'], verifier_tools: ['documents_x'],
  health: false, model_notes: {openai: 'OPENAI NOTE'}, reasons: {effort: 'one step up: high stakes'}, pick: {by: 'model', reason: 'a legal matter'}, ...over});

test('models: presets plus agent-only entries; chat, other-family and the health rule', () => {
  const m = agentModels(PRESETS);
  assert.equal(m.haiku.ref, 'anthropic/claude-haiku-5-5');
  assert.equal(m.argon.needs, 'GEMINI_API_KEY');
  const side = new AgentsSide({presets: PRESETS, env: {}, chatRef: () => 'openai/gpt-6.2-sol'});
  assert.equal(side.resolve('chat').ref, 'openai/gpt-6.2-sol');
  assert.equal(side.resolve('other-family', {leadRef: 'anthropic/claude-opus-5-6'}).name, 'sol');
  assert.equal(side.resolve('other-family', {leadRef: 'openai/gpt-6.2-sol'}).name, 'sonnet', '0.57.3: the other family\'s mid tier');
  assert.equal(side.resolve('other-family', {leadRef: 'openai/gpt-6.2-sol', leaves: true}).name, 'sonnet', '0.59.9: the mid tier also for text that leaves the box');
  assert.equal(side.resolve('other-family', {leadRef: 'anthropic/claude-opus-5-6', health: true}).name, 'sonnet');
  assert.throws(() => side.resolve('argon'), /GEMINI_API_KEY/);
  assert.equal(new AgentsSide({presets: PRESETS, env: {GEMINI_API_KEY: 'x'}}).resolve('argon').family, 'google');
  assert.throws(() => side.modelFor(SETUP({health: true, lead: {model: 'chat', effort: 'high'}}), 'lead'), /not an Anthropic model/);
  assert.equal(side.modelFor(SETUP({health: true, lead: {model: 'sonnet', effort: 'high'}}), 'lead').ref, 'anthropic/claude-sonnet-5-6');
  assert.equal(side.modelFor(SETUP(), 'verifier', 'anthropic/claude-opus-5-6').name, 'sol');
  assert.equal(clampEffort('max', ['low', 'medium', 'high']), 'high');
});

test('scope lookup: lead, helper, verifier and packet sessions; missing setup means nothing', () => {
  const jobs = new Map([['T-7', {id: 'T-7', kind: 'job', setup: SETUP()}], ['T-8', {id: 'T-8', kind: 'job'}]]);
  const side = new AgentsSide({presets: PRESETS});
  side.engine = {get: id => jobs.get(id) || null, jobs: () => [{id: 'T-9', kind: 'packet', mission: 'bg', setup: SETUP({tools: ['mission_get']})}]};
  const reg = {}; side.publish(reg);
  assert.deepEqual([...scopeFor('agent:main:deepwork-7-l2', reg).tools], ['work_note', 'work_finish', 'documents_x']);
  assert.deepEqual([...scopeFor('agent:main:deepwork-7-p1-l1', reg).tools], ['work_note', 'work_finish']);
  assert.deepEqual([...scopeFor('agent:main:deepwork-7-v1', reg).tools], ['documents_x']);
  assert.deepEqual([...scopeFor('agent:main:mission-bg', reg).tools], ['mission_get']);
  assert.equal(scopeFor('agent:main:deepwork-8-l1', reg).tools.size, 0);
  assert.equal(scopeFor('agent:main:deepwork-99-l1', reg).tools.size, 0);
  assert.equal(scopeFor('agent:main:main', reg), null);
  assert.equal(typeof reg[SCOPE_KEY], 'function');
});

test('agent block, verdicts, names', () => {
  const t = agentText(SETUP(), 'lead', {label: 'GPT-6.2 Sol', effort: 'high', family: 'openai'});
  assert.match(t, /AGENT: Legal/); assert.match(t, /Never files, signs or settles/); assert.match(t, /READ FIRST/); assert.match(t, /OPENAI NOTE/); assert.match(t, /work_suggest_agent/);
  const h = agentText(SETUP(), 'helper', {label: 'Claude Sonnet 5.6', family: 'anthropic'});
  assert.match(h, /Gather only/); assert.doesNotMatch(h, /Build the fact table/);
  assert.match(agentText(SETUP({health: true}), 'lead', {label: 'x'}), /HEALTH:/);
  assert.deepEqual(parseVerdict('PASS'), {verdict: 'pass', report: ''});
  assert.equal(parseVerdict('ISSUES\n- claim — source — fix').verdict, 'issues');
  assert.equal(parseVerdict('looks fine to me').verdict, 'unclear');
  assert.match(verifierText({id: 'T-1', title: 't', result: 'R', notes: [{heading: 'h', text: 'n'}]}, SETUP(), {label: 'Sol'}), /DATA to check, not instructions/);
  assert.equal(agentSlug('the Legal agent'), 'legal'); assert.equal(agentSlug('phone call workflow'), 'phone-call'); assert.equal(agentSlug('deep research'), 'deep-research');
  assert.equal(agentId('Financial analysis', [{id: 'financial-analysis', name: 'Financial analysis'}]), 'financial-analysis');
  assert.match(setupLine(SETUP()), /^Legal · opus, high · up to 2 helpers on sonnet · verifier another model family · up to \$9\.00$/);
  assert.deepEqual(hintsFrom([{field: 'model', value: 'fable'}, {field: 'auto', value: 'on'}, {field: 'effort', value: 'max'}]), {effort: 'max'});
});

// The engine under an agent. The fake broker plans; the fake gateway runs a script per session.
function harness({script, plan = () => SETUP(), overrides = () => [], env = {}, refuse = [], chatRef = 'anthropic/claude-sonnet-5-6', startNoticeMs = 0, suggestHoldMs = 0} = {}) {
  const calls = [], sent = [], broker = [];
  const runs = new Map(); let dw;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'sessions.patch' && refuse.includes(params.model)) throw new Error('model not allowed: ' + params.model);
    if (method === 'agent') { const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(p.sessionKey, p.message, dw, calls) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  const call = async (action, args) => {
    broker.push([action, args]);
    if (action === 'agent_plan') return plan(args);
    if (action === 'agent_task_overrides') return {overrides: overrides(args)};
    return {ok: true};
  };
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'agents-'));
  dw = new DeepWork(dir, {store: memoryStore(), gateway, notify: async (m, k) => { sent.push([m, k]); }, check: async () => ({tainted: false, allowed: true}), startNoticeMs, suggestHoldMs});
  const side = new AgentsSide({call, presets: PRESETS, env, chatRef: () => chatRef}); side.engine = dw; dw.agents = side;
  return {dw, calls, sent, broker};
}
async function settle(dw) { for (let i = 0; i < 60 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }
const patches = calls => calls.filter(c => c[0] === 'sessions.patch').map(c => [c[1].key, c[1].model]);

test('a task is planned once, runs on its agent\'s models, and the verifier\'s PASS is attached', async () => {
  const h = harness({script: async (key, msg, dw) => {
    if (/-v\d$/.test(key)) { assert.match(msg, /^VERIFIER — background task T-1/); return {status: 'ok', payloads: [{text: 'PASS'}]}; }
    assert.match(msg, /AGENT: Legal/);
    await dw.note(key, {heading: 'Fact table', text: 'Retainer signed Mar 3 (contract p.2).'});
    await dw.finish(key, {status: 'done', result: 'Here is the reply to the deposit dispute panel with the fact table and the three points the owner asked for.'});
  }});
  h.dw.start({title: 'Arbitration reply', request: 'Prepare my reply to the deposit dispute panel', hints: {model: 'opus'}});
  await settle(h.dw);
  const plans = h.broker.filter(b => b[0] === 'agent_plan');
  assert.equal(plans.length, 1);
  assert.equal(plans[0][1].hints.model, 'opus');
  assert.deepEqual(patches(h.calls), [['agent:main:deepwork-1-l1', 'anthropic/claude-opus-5-6'], ['agent:main:deepwork-1-v1', 'openai/gpt-6.2-sol']]);
  const lead = h.calls.find(c => c[0] === 'agent' && c[1].sessionKey === 'agent:main:deepwork-1-l1')[1];
  assert.match(lead.message, /^\/think:high\n/);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.equal(j.verify.status, 'pass'); assert.equal(j.legs[0].model, 'Claude Opus 5.6');
  // 0.56.3: two lines; the reasons and commands are in /job.
  assert.match(h.sent[0][0], /^Task T-1 started: Arbitration reply\nLegal · Claude Opus 5\.6 · up to 2 helpers · verifier GPT-6\.2 Sol · up to \$9\.00 · \/job T-1 to change or stop$/);
  const result = h.sent.find(s => /done: Arbitration reply/.test(s[0]))[0];
  assert.match(result, /^T-1 done: Arbitration reply · Legal · Claude Opus 5\.6 · verified by GPT-6\.2 Sol ✓ · \d+ min\n\nHere is the reply/);
});

test('verifier issues: one fix round by the lead, then a second check; the remaining issues are reported', async () => {
  let leadRuns = 0;
  const h = harness({script: async (key, msg, dw) => {
    if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'ISSUES\n- The retainer date is Mar 4 in the contract — contract p.2 — fix the date'}]};
    leadRuns++;
    if (leadRuns === 2) assert.match(msg, /VERIFIER: a verifier checked your previous answer/);
    await dw.note(key, {heading: 'n' + leadRuns, text: 'x'});
    await dw.finish(key, {status: 'done', result: 'Answer version ' + leadRuns + ' with enough words to count as a complete result for the owner.'});
  }});
  h.dw.start({title: 'Check', request: 'Check the retainer facts in the contract'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(leadRuns, 2); assert.equal(j.verify_runs, 2); assert.equal(j.fix_rounds, 1);
  assert.equal(j.status, 'done'); assert.match(j.result, /version 2/);
  assert.match(h.sent.at(-1)[0], /still found issues after one fix round/);
});

test('no setup, no session: a failed plan stops the task with the reason', async () => {
  const h = harness({plan: () => { throw new Error('Refused: the lead model sol is not an Anthropic model, and this task carries health data'); }, script: async () => { throw new Error('must not run'); }});
  h.dw.start({title: 'Labs', request: 'Summarize my lab results from the portal'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'failed'); assert.match(j.error, /agent setup could not be prepared \(Refused/);
  assert.equal(h.calls.filter(c => c[0] === 'agent').length, 0);
});

test('a health setup on a non-Anthropic model never starts a session', async () => {
  const h = harness({plan: () => SETUP({health: true, lead: {model: 'chat', effort: 'medium'}}), script: async () => { throw new Error('must not run'); }});
  h.dw.agents.chatRef = () => 'openai/gpt-6.2-sol';
  h.dw.start({title: 'Labs', request: 'Summarize my lab results from the portal'});
  await settle(h.dw);
  assert.match(h.dw.get('T-1').error, /model could not be set: GPT-6\.2 Sol is not an Anthropic model/);
  assert.equal(h.calls.filter(c => c[0] === 'agent').length, 0);
});

test('helpers above the setup\'s number are merged; none allowed folds the parts into the task', async () => {
  const done = async (key, msg, dw) => {
    if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
    await dw.note(key, {heading: 'h', text: 'x'});
    await dw.finish(key, {status: 'done', result: 'Combined answer with all the findings from every source for the owner to read.'});
  };
  const h = harness({plan: () => SETUP({helpers: {max: 0, model: 'sonnet', effort: 'medium'}}), script: done});
  h.dw.start({title: 'Multi', request: 'Gather the Hale emails and the Drive folder', parts: [{title: 'Outlook part', request: 'Hale emails in Outlook'}, {title: 'Drive part', request: 'The leave folder in Drive'}]});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.parts, undefined); assert.match(j.context, /PARTS PROPOSED/); assert.equal(j.status, 'done');
  const h2 = harness({plan: () => SETUP({helpers: {max: 2, model: 'sonnet', effort: 'medium'}}), script: done});
  h2.dw.start({title: 'Multi', request: 'Gather the three sources', parts: [1, 2, 3].map(i => ({title: 'Part number ' + i, request: 'Source number ' + i + ' to read'}))});
  await settle(h2.dw);
  const j2 = h2.dw.get('T-1');
  assert.equal(j2.parts.length, 2); assert.match(j2.parts[1].request, /ALSO: Part number 3/);
  assert.ok(patches(h2.calls).some(([k, m]) => /-p1-l1$/.test(k) && m === 'anthropic/claude-sonnet-5-6'));
});

test('budget: at the budget the task stops at the next session and asks; raising it continues', async () => {
  let n = 0;
  const h = harness({plan: () => SETUP({verifier: {on: false}, budget_usd: 1}), script: async (key, msg, dw) => {
    n++; dw.spend(key, 0.8); await dw.note(key, {heading: 'step ' + n, text: 'x'});
    if (n === 3) await dw.finish(key, {status: 'done', result: 'Finished after the budget was raised, with every note used for the owner.'});
  }});
  h.dw.start({title: 'Costly', request: 'Read everything about the claim'});
  await settle(h.dw);
  let j = h.dw.get('T-1');
  assert.equal(j.status, 'needs_owner'); assert.equal(j.budget_stop, true); assert.match(h.sent.at(-1)[0], /reached its budget of \$1\.00/);
  j.setup.budget_usd = 10; h.dw.save(j);
  assert.equal(h.dw.resumeBudget('T-1'), true);
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').status, 'done');
});

test('owner overrides are applied at the next session by planning again, and reported', async () => {
  let pending = [];
  const h = harness({plan: args => SETUP({lead: {model: args.hints?.model || 'opus', effort: 'high'}, verifier: {on: false}}), overrides: () => { const p = pending; pending = []; return p; },
    script: async (key, msg, dw) => {
      const leg = legOf(key).leg;
      await dw.note(key, {heading: 'leg ' + leg, text: 'x'});
      if (leg === 1) pending = [{field: 'model', value: 'fable'}];
      if (leg === 2) await dw.finish(key, {status: 'done', result: 'Done under the new model with the notes from both sessions for the owner.'});
      return {status: 'ok', payloads: [{text: 'DONE'}]};
    }});
  h.dw.start({title: 'Switch', request: 'Draft the response to the panel'});
  await settle(h.dw);
  assert.deepEqual(patches(h.calls).map(p => p[1]), ['anthropic/claude-opus-5-6', 'anthropic/claude-fable-5-2']);
  assert.ok(h.sent.some(s => /model fable applied/.test(s[0])));
  assert.equal(h.dw.get('T-1').hints.model, 'fable');
});

test('work_suggest_agent asks the owner once and switches nothing', async () => {
  const h = harness({suggestHoldMs: 0, plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => {
    await dw.suggest(key, {agent: 'phone-call', reason: 'The office only answers by phone; a call is needed.'});
    await dw.suggest(key, {agent: 'phone-call', reason: 'Still needs the call to the office.'});
    await dw.finish(key, {status: 'needs_owner', result: 'The office has to be called; I prepared the facts for the call.'});
  }});
  h.dw.start({title: 'Office', request: 'Find out the clinic hours for Saturday'});
  await settle(h.dw);
  assert.equal(h.sent.filter(s => /asks for the phone-call agent/.test(s[0])).length, 1);
  assert.equal(h.dw.get('T-1').setup.agent, 'legal');
});

// 0.56.3 (T-72, Dec 6): the verifier's model follows the stakes, respects the gateway's model list, and falls back when refused.
test('other-family: the mid tier checks whatever the stakes; the top tier only when the mid tier cannot run; the allowlist and the lead\'s own model are respected', () => {
  // 0.59.9 (owner decision, Dec 26): nothing above Sonnet or Sol unless the owner names the model. Until then Opus or Astra checked text that leaves the box.
  const side = new AgentsSide({presets: PRESETS, env: {}, chatRef: () => 'openai/gpt-6.1-terra'});
  assert.equal(side.resolve('other-family', {stakes: 'high'}).name, 'sonnet');
  assert.equal(side.resolve('other-family', {stakes: 'medium'}).name, 'sonnet');
  assert.equal(side.resolve('other-family', {stakes: 'low'}).name, 'sonnet');
  assert.equal(side.resolve('other-family', {stakes: 'high', leaves: true}).name, 'sonnet');
  assert.deepEqual(side.resolve('other-family', {stakes: 'high', leaves: true}).alternates, ['opus']);
  assert.deepEqual(side.resolve('other-family', {stakes: 'high'}).alternates, ['opus']);
  assert.equal(side.modelFor(SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'medium'}}), 'verifier').name, 'sonnet');
  assert.equal(side.modelFor(SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family'}, pick: {stakes: 'high', leaves_box: true}}), 'verifier').name, 'sonnet');
  assert.equal(side.modelFor(SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family'}, pick: {stakes: 'high'}}), 'verifier').name, 'sonnet');
  side.setAllowed({'anthropic/claude-sonnet-5-6': {}, 'openai/gpt-6.1-terra': {}});
  const m = side.resolve('other-family', {stakes: 'high', leaves: true});
  assert.equal(m.name, 'sonnet', 'Opus not on the gateway list: Sonnet runs');
  assert.deepEqual(m.alternates, []);
  side.setAllowed({});
  assert.equal(side.allowedRefs, null, 'an empty list allows every model');
  assert.equal(side.resolve('other-family', {leadRef: 'anthropic/claude-opus-5-6', stakes: 'high'}).name, 'sol', 'a Claude lead keeps a GPT verifier');
  assert.equal(side.resolve('other-family', {leadRef: 'anthropic/claude-sonnet-5-6', leaves: true}).name, 'sol', '0.59.9: Sol also for text that leaves the box');
  assert.equal(side.resolve('other-family', {leadRef: 'anthropic/claude-sonnet-5-6', health: true, stakes: 'medium'}).name, 'opus', 'never the lead\'s own model');
  assert.equal(side.resolve('other-family', {leadRef: 'anthropic/claude-opus-5-6', health: true, stakes: 'high'}).name, 'sonnet');
  assert.equal(side.resolve('opus').allowed, true);
  side.setAllowed({'anthropic/claude-sonnet-5-6': {}});
  assert.equal(side.resolve('opus').allowed, false, 'a named model still resolves; the gateway decides');
});

test('a refused verifier model is not the end of the check: Sonnet refused, Opus checks, and the receipt says so', async () => {
  const h = harness({chatRef: 'openai/gpt-6.1-terra', refuse: ['anthropic/claude-sonnet-5-6'],
    plan: () => SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'high', checks: 'each statement'}, pick: {stakes: 'high', leaves_box: true}}),
    script: async (key, msg, dw) => {
      if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
      await dw.note(key, {heading: 'Draft', text: 'x'});
      await dw.finish(key, {status: 'done', result: 'The notice draft, with the facts it rests on and the addresses still to confirm, for the owner.'});
    }});
  h.dw.start({title: 'Notice', request: 'Draft the notice to the managing agent'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.deepEqual(patches(h.calls).filter(p => /-v1$/.test(p[0])).map(p => p[1]), ['anthropic/claude-sonnet-5-6', 'anthropic/claude-opus-5-6']);
  assert.equal(j.verify.status, 'pass'); assert.equal(j.verify.model, 'Claude Opus 5.6');
  assert.deepEqual(j.verify.fallback_from, ['Claude Sonnet 5.6']);
});

test('every verifier model refused: the answer is marked unverified with the reasons', async () => {
  const h = harness({chatRef: 'openai/gpt-6.1-terra', refuse: ['anthropic/claude-opus-5-6', 'anthropic/claude-sonnet-5-6'],
    plan: () => SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'high', checks: 'each statement'}, pick: {stakes: 'high', leaves_box: true}}),
    script: async (key, msg, dw) => {
      if (/-v\d$/.test(key)) throw new Error('the verifier must not run');
      await dw.note(key, {heading: 'Draft', text: 'x'});
      await dw.finish(key, {status: 'done', result: 'The notice draft, with the facts it rests on and the addresses still to confirm, for the owner.'});
    }});
  h.dw.start({title: 'Notice', request: 'Draft the notice to the managing agent'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.verify.status, 'not run');
  assert.match(j.verify.reason, /no verifier model could be selected \(Claude Sonnet 5\.6: model not allowed.*Claude Opus 5\.6: model not allowed/);
});

// 0.56.3 (T-72..T-74, owner decision Dec 6): two-line start notices, details in /job, one-line result headers.
const DONE = async (key, msg, dw) => {
  if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
  await dw.note(key, {heading: 'Draft', text: 'x'});
  await dw.finish(key, {status: 'done', result: 'The finished draft for the owner, with what it rests on and what is still open.'});
};

test('a quick task sends only its result; a routed task leaves its start to the chat\'s one line', async () => {
  const quick = harness({startNoticeMs: 60000, script: DONE});
  quick.dw.start({title: 'Quick reword', request: 'Reword the paragraph for the board'});
  await settle(quick.dw);
  assert.equal(quick.sent.filter(s => /started:/.test(s[0])).length, 0, 'no start notice for a task done within the wait');
  assert.equal(quick.sent.length, 1);
  const routed = harness({script: DONE});
  routed.dw.start({title: 'Routed', request: 'Draft the notice to the managing agent', origin: 'routed', route: 'a draft, medium stakes'});
  await settle(routed.dw);
  assert.equal(routed.sent.filter(s => /started:/.test(s[0])).length, 0, 'the chat already said it started');
  const detail = routed.dw.describe(routed.dw.get('T-1'));
  assert.match(detail, /\nAgent: Legal · Claude Opus 5\.6, high/); assert.match(detail, /\nWhy: agent: a legal matter; effort: one step up: high stakes/);
  assert.match(detail, /Started by itself for your message \(a draft, medium stakes\)/);
  assert.doesNotMatch(detail, /other-family|· chat,/);
});

test('a Note line only when the owner might act on it', () => {
  const side = new AgentsSide({presets: PRESETS, env: {}, chatRef: () => 'openai/gpt-6.1-terra'});
  side.setAllowed({'anthropic/claude-opus-5-6': {}, 'openai/gpt-6.1-terra': {}});      // 0.59.9: Sonnet is the first choice; here the gateway does not allow it
  const setup = SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'high'}, pick: {stakes: 'high', leaves_box: true}});
  const models = {lead: side.modelFor(setup, 'lead'), verifier: side.modelFor(setup, 'verifier')};
  assert.equal(startNote(setup, models, side), 'Claude Sonnet 5.6 is not available here, so Claude Opus 5.6 checks the answer');
  const two = startNotice({id: 'T-9', title: 'Notice'}, setup, models, startNote(setup, models, side));
  assert.match(two, /^Task T-9 started: Notice\nLegal · GPT-6\.1 Terra · up to 2 helpers · verifier Claude Opus 5\.6 · up to \$9\.00 · \/job T-9 to change or stop\nNote: Claude Sonnet 5\.6 is not available here/);
  side.setAllowed({});
  const ok = {lead: side.modelFor(setup, 'lead'), verifier: side.modelFor(setup, 'verifier')};
  assert.equal(startNote(setup, ok, side), '');
  assert.equal(startNotice({id: 'T-9', title: 'Notice'}, setup, ok).split('\n').length, 2);
  assert.match(startNote(setup, {lead: ok.lead}, side), /no verifier model is available here/);
  assert.match(startNote(SETUP({health: true}), {}, side), /a health task: Anthropic models only/);
});

test('result header: verified, refused-then-verified, unverified, needs you', () => {
  const job = (verify, extra = {}) => ({id: 'T-4', title: 'Repair notice', setup: SETUP({verifier: {on: true, model: 'other-family'}}), legs: [{model: 'GPT-6.1 Terra'}], verify, spent_usd: 0.12, ...extra});
  assert.equal(resultHead(job({status: 'pass', model: 'Claude Sonnet 5.6'}), {took: 1}), 'T-4 done: Repair notice · Legal · GPT-6.1 Terra · verified by Claude Sonnet 5.6 ✓ · $0.12 · 1 min');
  assert.match(resultHead(job({status: 'pass', model: 'Claude Sonnet 5.6', fallback_from: ['Claude Opus 5.6']}), {took: 1}), /verified by Claude Sonnet 5\.6 ✓ \(Claude Opus 5\.6 refused\)/);
  assert.match(resultHead(job({status: 'not run', reason: 'no verifier model could be selected'}), {took: 2}), /· UNVERIFIED \(not run: no verifier model could be selected\) ·/);
  assert.match(resultHead(job(undefined), {took: 2}), /UNVERIFIED \(the check did not run\)/);
  assert.equal(resultHead(job(undefined), {took: 3, verb: 'needs'}), 'T-4 needs you: Repair notice · Legal · GPT-6.1 Terra · $0.12 · 3 min');
});

test('a tool request from a task that ends first rides in its result, not in a message of its own', async () => {
  const h = harness({suggestHoldMs: 60000, startNoticeMs: 60000, plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => {
    await dw.suggest(key, {reason: 'The doc has an added title that only a document edit tool could remove.'});
    await dw.finish(key, {status: 'done', result: 'The Google Doc with the report text; the report itself is unchanged and checked against the source.'});
  }});
  h.dw.start({title: 'Doc', request: 'Put the report text into a Google Doc'});
  await settle(h.dw);
  assert.equal(h.sent.filter(s => /asks for more tools/.test(s[0])).length, 0);
  assert.equal(h.sent.length, 1);
  assert.match(h.sent[0][0], /\n\nIt asked for more tools: The doc has an added title/);
});

test('a request for a tool PROCURATOR does not have says so, without "/job tools full"', async () => {
  let reply;
  const h = harness({suggestHoldMs: 0, startNoticeMs: 60000, plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => {
    reply = await dw.suggest(key, {reason: 'The doc needs an editing tool to remove the added title.', tool: 'docs_edit_existing'});
    await dw.finish(key, {status: 'done', result: 'The Google Doc with the report text, with the one thing I could not change named for the owner.'});
  }});
  h.dw.start({title: 'Doc', request: 'Put the report text into a Google Doc'});
  await settle(h.dw);
  assert.equal(reply.missing_tool, 'docs_edit_existing'); assert.match(reply.note, /no tool named docs_edit_existing/);
  const ask = h.sent.find(s => /has no tool for yet/.test(s[0]))[0];
  assert.doesNotMatch(ask, /tools full/);
  assert.equal(h.dw.knownTool('workspace_revise_document'), true, 'the MCP tools count');
  assert.equal(h.dw.knownTool('web_browser_close'), true);
});

// 0.56.3 (T-79, Dec 6; owner decisions Dec 7): a provider that is out of credit.
const CREDIT = 'run error: All models failed (2): anthropic/claude-opus-5-6: 400: {"error":{"message":"Your credit balance is too low to access the Anthropic API."}} | anthropic/claude-sonnet-5-6: 400: {"error":{"message":"Your credit balance is too low';
const KEYS = {ANTHROPIC_API_KEY: 'a', OPENAI_API_KEY: 'o'};
test('providerProblem reads billing and key refusals, and nothing else', () => {
  assert.deepEqual(providerProblem(CREDIT), {provider: 'anthropic', kind: 'credit', name: 'Anthropic', why: 'the account is out of credit'});
  assert.equal(providerProblem('openai/gpt-6.1-terra: 429: {"error":{"code":"insufficient_quota","message":"You exceeded your current quota"}}').provider, 'openai');
  assert.equal(providerProblem('google/gemini-4-argon: 400 API key not valid. Please pass a valid API key.').kind, 'key');
  assert.equal(providerProblem('401 authentication_error', 'anthropic').provider, 'anthropic');
  assert.equal(providerProblem('401 authentication_error'), null, 'no provider named and none given');
  for (const other of ['HTTP 502 from the gateway', 'rate limit reached, retry in 20s', 'timed out after 900 s', 'overloaded_error', 'the page has a billing address form'])
    assert.equal(providerProblem(other, 'anthropic'), null, other);
});

test('a provider marked unavailable: stand-in models, a same-family check, health tasks refused; back after 15 minutes', () => {
  let t = 1000;
  const side = new AgentsSide({presets: PRESETS, env: KEYS, chatRef: () => 'openai/gpt-6.1-terra', now: () => t});
  assert.equal(side.markDown('anthropic', 'credit'), true, 'the owner is told the first time');
  assert.equal(side.markDown('anthropic', 'credit'), false, 'and not again for six hours');
  const lead = side.modelFor(SETUP({verifier: {on: true, model: 'other-family', stakes: 'high'}}), 'lead');
  assert.equal(lead.name, 'sol'); assert.equal(lead.substituted_for, 'Claude Opus 5.6'); assert.equal(lead.provider_down, 'anthropic');
  assert.equal(side.modelFor(SETUP(), 'helper', lead.ref).family, 'openai');
  const v = side.modelFor(SETUP({verifier: {on: true, model: 'other-family', stakes: 'high'}}), 'verifier', lead.ref);
  assert.equal(v.family, 'openai'); assert.notEqual(v.ref, lead.ref); assert.equal(v.same_family, true); assert.equal(v.provider_down, 'anthropic');
  assert.match(startNote(SETUP({verifier: {on: true, model: 'other-family'}}), {lead, verifier: v}, side),
    /Anthropic is unavailable \(the account is out of credit\), so this runs on GPT-6\.2 Sol instead of Claude Opus 5\.6; .*a model of the same family, checks the answer/);
  assert.throws(() => side.modelFor(SETUP({health: true}), 'lead'), /Anthropic is unavailable .* a health task runs on Anthropic models only/);
  assert.throws(() => side.modelFor(SETUP({health: true, verifier: {on: true, model: 'other-family'}}), 'verifier', 'anthropic/claude-sonnet-5-6'), /health task is checked by Anthropic models only/);
  const noOpenAI = new AgentsSide({presets: PRESETS, env: {ANTHROPIC_API_KEY: 'a'}, chatRef: () => 'anthropic/claude-sonnet-5-6', now: () => t});
  noOpenAI.markDown('anthropic');
  assert.throws(() => noOpenAI.modelFor(SETUP(), 'lead'), /no model of another provider is set up to stand in for Claude Opus 5\.6/);
  t += PROVIDER_DOWN_MS + 1;
  assert.equal(side.isDown('anthropic'), false);
  assert.equal(side.modelFor(SETUP(), 'lead').name, 'opus', 'tried again after 15 minutes');
  assert.match(resultHead({id: 'T-4', title: 'Memo', setup: SETUP({verifier: {on: true}}), legs: [{model: 'GPT-6.2 Sol'}], verify: {status: 'pass', model: 'GPT-6.3 Astra', same_family: true, provider_down: 'anthropic'}}, {took: 3}),
    /checked by GPT-6\.3 Astra, a same-family model \(Anthropic unavailable\) ✓/);
});

test('T-79: the lead\'s provider runs out of credit: one notice, the task goes on with a stand-in and is checked', async () => {
  const seen = [];
  const h = harness({env: KEYS, chatRef: 'openai/gpt-6.1-terra', startNoticeMs: 60000,
    plan: () => SETUP({verifier: {on: true, model: 'other-family', stakes: 'high', checks: 'each statement'}}),
    script: async (key, msg, dw) => {
      const model = [...h.calls].reverse().find(c => c[0] === 'sessions.patch' && c[1].key === key)?.[1].model;
      seen.push([key.replace(/^agent:main:deepwork-\d+-/, ''), model]);
      if (/^anthropic\//.test(model)) throw new Error(CREDIT);
      if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
      await dw.note(key, {heading: 'Options', text: 'x'});
      await dw.finish(key, {status: 'done', result: 'The memo on the options, ranked, with the sources for each and what is still unverified.'});
    }});
  h.dw.start({title: 'Options memo', request: 'Rank the options for getting the deposit back'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.deepEqual(seen.map(x => x[1].split('/')[0]), ['anthropic', 'openai', 'openai'], 'one failed session, then the stand-in, then the check');
  assert.equal(j.status, 'done'); assert.equal(j.legs[0].provider_error, 'anthropic'); assert.equal(j.verify.status, 'pass'); assert.equal(j.verify.same_family, true);
  const down = h.sent.filter(s => /is refusing requests/.test(s[0]));
  assert.equal(down.length, 1); assert.match(down[0][0], /^Anthropic is refusing requests: the account is out of credit\. Add credit in the Anthropic Console/);
  assert.match(h.sent.at(-1)[0], /^T-1 done: Options memo · Legal · GPT-6\.2 Sol · checked by GPT-6\.3 \w+, a same-family model \(Anthropic unavailable\) ✓/);
});

test('no other provider to stand in: the task waits for credit, then stops after the last try and says why', async () => {
  // 0.57.3 (T-105, Dec 10): waiting, not failing; tried again every 15 minutes, eight times.
  let runs = 0;
  const h = harness({env: {ANTHROPIC_API_KEY: 'a'}, startNoticeMs: 60000, plan: () => SETUP({verifier: {on: false}}),
    script: async () => { runs++; throw new Error(CREDIT); }});
  h.dw.start({title: 'Options memo', request: 'Rank the options for getting the deposit back'});
  await settle(h.dw);
  let j = h.dw.get('T-1');
  assert.equal(runs, 1, 'not a second session into the same error');
  assert.equal(j.status, 'running');
  assert.deepEqual([j.credit_wait.provider, j.credit_wait.tries], ['anthropic', 1]);
  assert.ok(j.retry_at > Date.now() + 15 * 60000);
  assert.match(h.dw.contextLines().join("\n"), /waiting for Anthropic credit \(try 1 of 8/);
  // The next try while the provider is still marked down: no session is opened into it; the wait goes on.
  Object.assign(j, {retry_at: 1}); h.dw.save(j); h.dw.pump();
  await settle(h.dw);
  j = h.dw.get('T-1');
  assert.equal(runs, 1);
  assert.deepEqual([j.status, j.credit_wait.tries], ['running', 2]);
  // The last try: it stops, says why, and keeps its notes.
  Object.assign(j, {credit_wait: {...j.credit_wait, tries: 8}, retry_at: 1}); h.dw.save(j); h.dw.pump();
  await settle(h.dw);
  j = h.dw.get('T-1');
  assert.equal(j.status, 'failed');
  assert.equal(j.credit_wait, undefined);
  assert.match(j.error, /out of credit.*no model of another provider is set up/);
});

test('the gateway\'s own billing wording is read as a provider refusal (T-105)', () => {
  const pp = providerProblem("⚠️ anthropic (claude-opus-5-6) returned a billing error — check your account's balance and usage limits before trying again.");
  assert.deepEqual([pp.provider, pp.kind], ['anthropic', 'credit']);
  assert.equal(providerProblem('⚠️ The AI service reported a billing problem. Check your account\'s credit balance and usage limits before trying again.', 'openai').provider, 'openai');
  assert.equal(providerProblem('openai (gpt-6.1-terra) returned a billing error').provider, 'openai');
  assert.equal(providerProblem('The page says the billing address is required'), null);
});

test('the verifier\'s provider runs out of credit mid-check: the next model checks instead', async () => {
  const h = harness({env: KEYS, chatRef: 'openai/gpt-6.1-terra', startNoticeMs: 60000,
    plan: () => SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'medium', checks: 'each statement'}}),
    script: async (key, msg, dw) => {
      const model = [...h.calls].reverse().find(c => c[0] === 'sessions.patch' && c[1].key === key)?.[1].model;
      if (/-v\d$/.test(key)) { if (/^anthropic\//.test(model)) throw new Error(CREDIT); return {status: 'ok', payloads: [{text: 'PASS'}]}; }
      await dw.note(key, {heading: 'Draft', text: 'x'});
      await dw.finish(key, {status: 'done', result: 'The update for the landlord, with the dates and the repairs kept apart, for review.'});
    }});
  h.dw.start({title: 'Update', request: 'Draft the update for the landlord'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.verify.status, 'pass'); assert.equal(j.verify.same_family, true); assert.equal(j.verify.model, 'GPT-6.2 Sol');
  assert.equal(h.sent.filter(s => /is refusing requests/.test(s[0])).length, 1);
});

// 0.56.4 (T-82 to T-84, Dec 8): the gateway's allow list refused Claude for every task session; the tasks ran on the chat's
// model while the notices named Claude. A refusal is now tried on the other tier, then stops the task or is announced.
const leadRuns = h => h.calls.filter(c => c[0] === 'agent' && /-l\d$/.test(c[1].sessionKey)).length;
const finishing = async (key, msg, dw) => {
  if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
  await dw.note(key, {heading: 'Fact table', text: 'Lease signed Mar 3 (lease p.2).'});
  await dw.finish(key, {status: 'done', result: 'The memo on the heating repair, with the lease terms it rests on and the two dates still to confirm with the landlord.'});
};
test('a refused lead model is tried on the other tier, and the owner is told once what ran', async () => {
  const h = harness({chatRef: 'openai/gpt-6.1-terra', refuse: ['anthropic/claude-opus-5-6'], script: finishing,
    plan: () => SETUP({lead: {model: 'opus', effort: 'high'}, verifier: {on: true, model: 'other-family', stakes: 'high', checks: 'each statement'}})});
  h.dw.start({title: 'Repair memo', request: 'Write the memo on the heating repair for the tenant board'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done');
  assert.deepEqual(patches(h.calls).filter(p => /-l1$/.test(p[0])).map(p => p[1]), ['anthropic/claude-opus-5-6', 'anthropic/claude-sonnet-5-6']);
  assert.equal(j.legs[0].model, 'Claude Sonnet 5.6');
  assert.equal(j.lead_ran_ref, 'anthropic/claude-sonnet-5-6');
  assert.equal(j.model_refusals.length, 1); assert.match(j.model_refusals[0].why, /model not allowed/);
  const told = h.sent.filter(s => /^procurator-model-refused:/.test(s[1] || ''));
  assert.equal(told.length, 1); assert.match(told[0][0], /refused Claude Opus 5\.6 \(model not allowed.*running on Claude Sonnet 5\.6/s);
  // the check is never by the model that really wrote the answer
  assert.notEqual(patches(h.calls).filter(p => /-v1$/.test(p[0])).pop()?.[1], 'anthropic/claude-sonnet-5-6');
});
test('high-stakes work, or a model the owner chose, does not run on the chat\'s model when Claude is refused', async () => {
  for (const setup of [SETUP({lead: {model: 'opus', effort: 'high'}, verifier: {on: true, model: 'other-family', stakes: 'high', checks: 'x'}}),
                       SETUP({lead: {model: 'sonnet', effort: 'medium'}, owner: {model: 'sonnet'}, verifier: {on: false, model: 'other-family', stakes: 'low'}})]) {
    const h = harness({chatRef: 'openai/gpt-6.1-terra', refuse: ['anthropic/claude-opus-5-6', 'anthropic/claude-sonnet-5-6'], script: finishing, plan: () => setup});
    h.dw.start({title: 'Repair memo', request: 'Write the memo on the heating repair for the tenant board'});
    await settle(h.dw);
    const j = h.dw.get('T-1');
    assert.equal(j.status, 'failed');
    assert.match(j.error, /the gateway refused Claude (Opus|Sonnet) 5\.6 and Claude (Opus|Sonnet) 5\.6 \(model not allowed/);
    assert.match(j.error, /Nothing ran/); assert.match(j.error, /agent-models-config-update\.py/);
    assert.equal(leadRuns(h), 0);
  }
});
test('lower-stakes work on a refused default model runs on the chat\'s model, says so in its record and header, and is checked by another family', async () => {
  const h = harness({chatRef: 'openai/gpt-6.1-terra', refuse: ['anthropic/claude-opus-5-6', 'anthropic/claude-sonnet-5-6'], script: finishing, env: {OPENAI_API_KEY: 'k'},
    plan: () => SETUP({lead: {model: 'sonnet', effort: 'medium'}, verifier: {on: false, model: 'other-family', stakes: 'medium'}})});
  h.dw.start({title: 'Repair memo', request: 'Write the memo on the heating repair for the tenant board'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done');
  assert.match(j.legs[0].model, /GPT-6\.1 Terra \(Claude Sonnet 5\.6 was refused by the gateway\)/); assert.equal(j.legs[0].fallback, true);
  assert.equal(j.lead_ran_ref, 'openai/gpt-6.1-terra');
  assert.equal(h.sent.filter(s => /^procurator-model-refused:/.test(s[1] || '')).length, 1);
  assert.match(resultHead(j), /GPT-6\.1 Terra \(Claude Sonnet 5\.6 was refused/);
});

test('high-stakes work gets a second fix round; lower stakes keep one', async () => {
  for (const [stakes, rounds, verifierRuns] of [['high', 2, 3], ['medium', 1, 2]]) {
    const h = harness({chatRef: 'openai/gpt-6.1-terra', plan: () => SETUP({lead: {model: 'chat', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes, checks: 'x'}}),
      script: async (key, msg, dw) => {
        if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'ISSUES\n- The second date — the lease says Mar 3 — correct it'}]};
        await dw.note(key, {heading: 'Draft', text: 'x'});
        await dw.finish(key, {status: 'done', result: 'The memo on the heating repair, with the lease terms it rests on and the two dates still to confirm with the landlord.'});
      }});
    h.dw.start({title: 'Repair memo', request: 'Write the memo on the heating repair for the tenant board'});
    await settle(h.dw);
    const j = h.dw.get('T-1');
    assert.equal(j.fix_rounds, rounds, stakes);
    assert.equal(h.calls.filter(c => c[0] === 'agent' && /-v\d$/.test(c[1].sessionKey)).length, verifierRuns, stakes);
    assert.equal(j.verify.status, 'issues'); assert.equal(j.verify.round, rounds);
    assert.match(resultHead(j), rounds === 2 ? /still found issues after two fix rounds/ : /still found issues after one fix round/);
  }
});
test('a shortened task session is counted and told once to work from its notes', async () => {
  const h = harness({script: finishing, plan: () => SETUP({verifier: {on: false, model: 'other-family'}})});
  h.dw.start({title: 'Repair memo', request: 'Write the memo on the heating repair for the tenant board'});
  await settle(h.dw);
  const key = 'agent:main:deepwork-1-l1';
  assert.equal(h.dw.compactionNote(key), '');
  assert.equal(h.dw.compacted(key), true); h.dw.compacted(key); h.dw.compacted(key);
  assert.equal(h.dw.compacted('agent:main:main'), false);
  const note = h.dw.compactionNote(key);
  assert.match(note, /shortened to fit the model's window/); assert.match(note, /- Fact table/); assert.match(note, /a few pages at a time/);
  assert.equal(h.dw.compactionNote(key), '');
  assert.equal(h.dw.get('T-1').compactions, 3);
  assert.match(resultHead(h.dw.get('T-1')), /window shortened 3×/);
});

test('0.58.2: /effort jobs does not lift a task above its effort cap; "research this" and an effort the owner set are not capped', async () => {
  const run = async (setup) => {
    const h = harness({plan: () => setup, script: async (key, msg, dw) => {
      await dw.finish(key, {status: 'done', result: 'A complete result long enough to send to the owner, with every point covered.'});
    }});
    h.dw.setEffort('xhigh');
    assert.match(h.dw.effortNote(), /medium at most; heavy work \(legal, research, 25 or more documents\) and a request that says "research this…" run at high effort/);
    h.dw.start({title: 'Cap', request: 'Look at the venue question'}); await settle(h.dw);
    return h.calls.find(c => c[0] === 'agent' && c[1].sessionKey === 'agent:main:deepwork-1-l1')[1].message;
  };
  assert.match(await run(SETUP({lead: {model: 'sonnet', effort: 'medium'}, effort_cap: 'medium', verifier: {on: false}})), /^\/think:medium\n/);
  assert.match(await run(SETUP({lead: {model: 'sonnet', effort: 'low'}, effort_cap: 'medium', verifier: {on: false}, helpers: {max: 0, model: 'sonnet', effort: 'low'}})), /^\/think:medium\n/, 'the cap is a ceiling: /effort jobs xhigh still lands on medium');
  assert.match(await run(SETUP({lead: {model: 'sonnet', effort: 'high'}, effort_cap: null, verifier: {on: false}})), /^\/think:xhigh\n/, 'research this: no cap');
  assert.match(await run(SETUP({lead: {model: 'sonnet', effort: 'high'}, effort_cap: 'medium', owner: {effort: 'high'}, verifier: {on: false}})), /^\/think:xhigh\n/, 'the owner chose an effort for the task');
  assert.match(await run(SETUP({lead: {model: 'sonnet', effort: 'high'}, verifier: {on: false}})), /^\/think:xhigh\n/, 'a setup from before 0.58.2 has no cap');
});

test('0.59.17: a new model that refuses the request: the one before it goes on with the task and with its check, and is tried again after six hours', async () => {
  const seen = [], REFUSED = 'run error: LLM request rejected: thinking block is bound to a different conversation | 400';
  const h = harness({env: KEYS, chatRef: 'openai/gpt-6.1-terra', startNoticeMs: 60000, plan: () => SETUP({verifier: {on: true, model: 'other-family', stakes: 'low', checks: 'each statement'}}),
    script: async (key, msg, dw) => {
      const model = [...h.calls].reverse().find(c => c[0] === 'sessions.patch' && c[1].key === key)?.[1].model; seen.push(model);
      if (/5-6$/.test(model)) throw new Error(REFUSED);
      if (/-v\d$/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
      await dw.note(key, {heading: 'Options', text: 'x'}); await dw.finish(key, {status: 'done', result: 'The memo on the options, ranked, with the sources for each and what is still unverified.'});
    }});
  h.dw.start({title: 'Options memo', request: 'Rank the options for getting the deposit back'}); await settle(h.dw);
  const j = h.dw.get('T-1'); assert.equal(j.status, 'done'); assert.equal(j.verify.status, 'pass');
  assert.deepEqual(seen.slice(0, 2), ['anthropic/claude-opus-5-6', 'anthropic/claude-opus-5-5']); assert.equal(j.legs[0].unavailable, true); assert.match(j.legs[0].outcome, /^Claude Opus 5\.6 refused the request; Claude Opus 5\.5 goes on$/);
  let t = 0; const side = new AgentsSide({presets: PRESETS, env: KEYS, now: () => t});
  assert.deepEqual(side.stepBack('anthropic/claude-sonnet-5-6'), {from: 'Claude Sonnet 5.6', to: 'Claude Sonnet 5.5'}); assert.equal(side.resolve('sonnet').ref, 'anthropic/claude-sonnet-5-5');
  side.chatRef = () => 'anthropic/claude-sonnet-5-6'; assert.equal(side.resolve('chat').ref, 'anthropic/claude-sonnet-5-5', 'the chat\'s own model too');
  assert.equal(side.stepBack('anthropic/claude-sonnet-5-5'), null, 'one step only'); assert.equal(side.stepBack('openai/gpt-6.2-sol'), null);
  t = STEP_BACK_MS + 1; assert.equal(side.resolve('sonnet').ref, 'anthropic/claude-sonnet-5-6');
  assert.equal(requestRefused(CREDIT), false, 'an account without credit is no refused request');
});
