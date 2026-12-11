// 0.57.2: research reuse and Handover on the plugin side: findings to the ledger, the research pack in every session, a follow-up that
// continues the matter's last task (lighter), handoff stop and resume, /research and /handover, the web_search trail, routing.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {AgentsSide} from './agents.mjs';
import {DeepWork, memoryStore, cleanFindings} from './deepwork.mjs';
import {PRESETS} from './models.mjs';
import {searchCalls, parseCommand as researchArgs, registerResearch, statusText, ledgerText} from './research.mjs';
import {parseCommand as handoverArgs, registerHandover, openLinks, packId, handoffText} from './handover.mjs';
import {continuationOf} from './quality.mjs';

const SETUP = (over = {}) => ({agent: 'legal', name: 'Legal', instructions: 'x', rules: [], read_first: [], lead: {model: 'opus', effort: 'high'},
  helpers: {max: 2, model: 'sonnet', effort: 'medium'}, verifier: {on: true, model: 'other-family', stakes: 'medium'}, budget_usd: 12, max_legs: 6,
  tools: ['work_note', 'work_finish'], helper_tools: ['work_note', 'work_finish'], verifier_tools: [], health: false, model_notes: {}, reasons: {}, pick: {stakes: 'medium'}, ...over});

function harness({script, plan = () => SETUP(), extra = () => null} = {}) {
  const calls = [], sent = [], broker = [];
  const runs = new Map(); let dw;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'agent') { const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(p.sessionKey, p.message, dw) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  const call = async (action, args) => {
    broker.push([action, args]);
    const x = extra(action, args); if (x) return x;
    if (action === 'agent_plan') return plan(args);
    if (action === 'agent_task_overrides') return {overrides: []};
    if (action === 'research_pack') return {text: 'RESEARCH LEDGER for lease-dispute\n<research-ledger>\nRESOLVED: - [L1] Ohio HB 123 → $25,000\n</research-ledger>'};
    if (action === 'research_findings') return {saved: ['L1'], matter: args.matter};
    return {ok: true};
  };
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'r0572-'));
  dw = new DeepWork(dir, {store: memoryStore(), gateway, notify: async (m, k) => { sent.push([m, k]); }, check: async () => ({tainted: false, allowed: true}), startNoticeMs: 0, suggestHoldMs: 0});
  const side = new AgentsSide({call, presets: PRESETS, env: {}, chatRef: () => 'anthropic/claude-sonnet-5-5'}); side.engine = dw; dw.agents = side;
  return {dw, calls, sent, broker};
}
async function settle(dw) { for (let i = 0; i < 60 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }

test('findings are cleaned, saved with the note and sent to the research ledger; the pack is in every session', async () => {
  let msg = '';
  const h = harness({script: async (key, m, dw) => {
    if (!/-l\d/.test(key)) return {status: 'ok', payloads: [{text: 'PASS'}]};
    msg = m;
    const r = await dw.note(key, {heading: 'HB 123', text: 'Limit raised.', findings: [{question: 'Ohio HB 123 magistrate limit', answer: '$25,000', status: 'resolved', sources: ['https://legis.example.gov']},
      {question: 'x', status: 'resolved'}]});
    assert.deepEqual(r.ledger.saved, ['L1']);
    await dw.finish(key, {status: 'done', result: 'The limit is $25,000 from Jan 1 2027; sue in the magistrate court.',
      findings: [{question: 'Enrolled text of Ohio HB 123', status: 'dead_end', tried: 'legis site search'}]});
  }});
  h.dw.start({title: 'Venue research', request: 'Research the venue for the lease dispute', matter: 'lease-dispute'});
  await settle(h.dw);
  assert.match(msg, /RESEARCH LEDGER for lease-dispute/);
  assert.match(msg, /2b\. When you settle a research question/);
  const j = h.dw.get('T-1');
  assert.equal(j.notes[0].findings.length, 1);                       // the 1-character question is dropped
  assert.equal(j.result_findings[0].status, 'dead_end');
  const sentF = h.broker.filter(b => b[0] === 'research_findings');
  assert.equal(sentF.length, 2);
  assert.equal(sentF[0][1].matter, 'lease-dispute');
  assert.ok(h.broker.some(b => b[0] === 'research_pack' && b[1].task === 'T-1'));
});

test('cleanFindings keeps the schema and drops bad items', () => {
  const f = cleanFindings([{question: 'A long enough question', answer: '', status: 'resolved'}, {question: 'Another question here', status: 'open', label: 'nope', recheck_days: 900}]);
  assert.equal(f.length, 1);
  assert.equal(f[0].status, 'open');
  assert.equal(f[0].label, undefined);
  assert.equal(f[0].recheck_days, undefined);
});

test('a follow-up continues the earlier task: its findings and result come along and it runs lighter', async () => {
  let msg = '';
  const h = harness({script: async (key, m, dw) => { msg = m; await dw.finish(key, {status: 'done', result: 'Answer built on T-1 without searching again.'}); }});
  const store = h.dw.store;
  await store.put({version: 1, id: 'T-1', n: 1, kind: 'job', status: 'done', title: 'Venue research', request: 'r', matter: 'lease-dispute', created_ms: Date.now(),
    finished: new Date().toISOString(), finished_ms: Date.now(), legs: [], notes: [{at: 1, leg: 1, heading: 'Venue statute', text: 't',
      findings: [{question: 'O.C.G.A. 44-7-14 venue', answer: 'county of the registered office', status: 'resolved', sources: ['statute']}]}],
    result: 'Sue in the county of the registered office.', setup: SETUP(), result_findings: []});
  await store.archive('T-1');
  h.dw.nextN = 2;
  h.dw.start({title: 'Venue follow-up', request: 'And what about the magistrate court?', matter: 'lease-dispute', continues: 'T-1'});
  await settle(h.dw);
  const j = h.dw.get('T-2');
  assert.equal(j.continues, 'T-1');
  assert.match(j.context, /EARLIER TASK T-1/);
  assert.match(j.context, /county of the registered office/);
  assert.equal(j.setup.helpers.max, 0);
  assert.equal(j.setup.budget_usd, 4);
  assert.equal(j.setup.verifier.on, false);
  assert.match(j.setup.reasons.continues, /continues T-1: no helpers, Sonnet, budget \$4\.00, no verifier/);
  assert.equal(j.setup.lead.model, 'sonnet', '0.57.3: a follow-up question runs on the mid tier');
  assert.match(msg, /EARLIER TASK T-1/);
  const notice = h.sent.find(s => /started/.test(s[0]));
  assert.match(notice[0], /Note: continues T-1/);
  assert.match(notice[0], /\/job T-2 helpers 2/);
});

test('the owner\'s own choices are not lightened, and high stakes keep the verifier', async () => {
  const h = harness({plan: () => SETUP({owner: {helpers: 3}, verifier: {on: true, model: 'other-family', stakes: 'high'}}),
    script: async (key, m, dw) => { if (/-l\d/.test(key)) await dw.finish(key, {status: 'done', result: 'Done with the full setup kept as asked.'}); else return {status: 'ok', payloads: [{text: 'PASS'}]}; }});
  await h.dw.store.put({version: 1, id: 'T-1', n: 1, kind: 'job', status: 'done', title: 't', request: 'r', matter: 'm1', created_ms: 1, finished_ms: Date.now(), legs: [], notes: [], result: 'x', setup: SETUP()});
  h.dw.nextN = 2;
  h.dw.start({title: 'Follow-up', request: 'Continue the research please', matter: 'm1', continues: 'T-1'});
  await settle(h.dw);
  const j = h.dw.get('T-2');
  assert.equal(j.setup.helpers.max, 2);           // the owner set helpers (owner.helpers): the plan's number stays
  assert.equal(j.setup.verifier.on, true);
});

test('handoff: a running task stops at the next session boundary, says so, and resumes with outside work', async () => {
  let n = 0, second = '';
  const h = harness({script: async (key, m, dw) => {
    n++;
    if (n === 1) { await dw.note(key, {heading: 'Step one', text: 'Found the statute.'}); await dw.handoffPause('T-1', ['Claude']); return {status: 'ok', payloads: [{text: 'DONE'}]}; }
    second = m; await dw.finish(key, {status: 'done', result: 'Finished with the outside work checked against its sources.'});
  }, plan: () => SETUP({verifier: {on: false}})});
  h.dw.start({title: 'Venue research', request: 'Research the venue for the lease dispute'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'needs_owner');
  assert.equal(j.blocked, 'handed_off');
  assert.equal(n, 1);                                              // no second session ran
  assert.match(h.sent.at(-1)[0], /Handed off to Claude \(Handover\)/);
  assert.ok(h.dw.resumeHandoff('T-1', 'OUTSIDE WORK (brought back ...)\n<outside-work>\nC1 from Claude: enrolled text found\n</outside-work>'));
  await settle(h.dw);
  assert.match(second, /OUTSIDE WORK/);
  assert.match(second, /Back from Handover/);
  assert.equal(h.dw.get('T-1').status, 'done');
});

test('web_search calls of the last turn are found; /research arguments', () => {
  const ev = {messages: [{role: 'user', content: [{type: 'text', text: 'old'}]}, {role: 'assistant', content: [{type: 'toolCall', id: 'a', name: 'web_search', arguments: {query: 'old query'}}]},
    {role: 'user', content: [{type: 'text', text: 'new'}]}, {role: 'assistant', content: [{type: 'toolCall', id: 'b', name: 'web_search', arguments: '{"query":"Ohio HB 123 signed"}'},
      {type: 'toolCall', id: 'c', name: 'google_search', arguments: {query: 'x'}}]}, {role: 'user', content: [{type: 'toolResult', text: 'r'}]},
    {role: 'assistant', toolCalls: [{id: 'd', name: 'web_search', input: {query: 'second one'}}]}]};
  assert.deepEqual(searchCalls(ev).map(c => c.query), ['Ohio HB 123 signed', 'second one']);
  assert.deepEqual(researchArgs(''), {action: 'research_status', args: {}});
  assert.deepEqual(researchArgs('lease-dispute dead'), {action: 'research_ledger', args: {matter: 'lease-dispute', status: 'dead_end'}});
  assert.deepEqual(researchArgs('lease-dispute seed'), {action: 'research_seed', args: {matter: 'lease-dispute'}});
  assert.deepEqual(researchArgs('forget l12'), {action: 'research_set', args: {verb: 'forget', id: 'L12'}});
  assert.equal(researchArgs('resolve L3 The limit is $25,000').args.answer, 'The limit is $25,000');
  assert.throws(() => researchArgs('do something weird now'), /Use: \/research/);
});

test('the trail hook records web_search once per call, with its task', async () => {
  const calls = [], hooks = {};
  registerResearch({on: (n, fn) => { hooks[n] = fn; }, registerCommand: () => {}}, {call: async (a, b) => { calls.push([a, b]); return {}; }, ownerContext: () => {}});
  const ev = {messages: [{role: 'user', content: [{type: 'text', text: 'go'}]}, {role: 'assistant', content: [{type: 'toolCall', id: 'x1', name: 'web_search', arguments: {query: 'county filing fee'}}]}]};
  hooks.agent_end(ev, {agentId: 'main', sessionKey: 'agent:main:deepwork-7-l2'});
  hooks.agent_end(ev, {agentId: 'main', sessionKey: 'agent:main:deepwork-7-l2'});
  await new Promise(r => setTimeout(r, 5));
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0], ['research_record', {tool: 'web_search', query: 'county filing fee', task: 'T-7', session_kind: 'job'}]);
});

test('status and ledger texts', () => {
  assert.match(statusText({days: 30, searches_run: 10, searches_avoided: 4, bypasses: 1, repeat_share: 0.1, pages_read: 3, ledger: {'lease-dispute': {resolved: 2, open: 1}}}),
    /10 searches run, 4 avoided/);
  assert.match(ledgerText({matter: 'lease-dispute', entries: [{id: 'L1', status: 'resolved', question: 'Q one', answer: 'A one', checked: '2026-12-10', by: 'seed'}]}), /L1 ✓ Q one → A one \(2026-12-10\) · drafted/);
  assert.match(ledgerText({matter: 'x', entries: []}), /seed/);
});

test('/handover arguments, ids and links', () => {
  assert.deepEqual(handoverArgs(''), {verb: 'status'});
  assert.deepEqual(handoverArgs('t-12 claude keep'), {verb: 'handoff', id: 'T-12', apps: ['Claude'], keep: true});
  assert.deepEqual(handoverArgs('matter lease-dispute chatgpt'), {verb: 'handoff', id: 'matter:lease-dispute', apps: ['ChatGPT']});
  assert.equal(handoverArgs('chat 2026-12-10').id, 'chat:2026-12-10');
  assert.match(handoverArgs('chat today').id, /^chat:\d{4}-\d{2}-\d{2}$/);
  assert.deepEqual(handoverArgs('back T-12'), {verb: 'back', id: 'T-12'});
  assert.equal(handoverArgs('return T-12 Found the enrolled text on the clerk site.').text, 'Found the enrolled text on the clerk site.');
  assert.deepEqual(handoverArgs('off'), {verb: 'set', args: {on: false}});
  assert.throws(() => handoverArgs('share all'), /passkey/);
  assert.equal(packId('t12'), 'T-12');
  const l = openLinks('Open pack T-1 & go');
  assert.ok(l.claude.startsWith('https://claude.ai/new?q=Open%20pack%20T-1%20%26%20go'));
  assert.ok(l.chatgpt.startsWith('https://chatgpt.com/?q='));
  assert.match(handoffText({id: 'T-1', counts: {findings: 3, trail: 5, sources: 2}, prompt: 'P', tasks: ['T-1']}, {paused: {at: 'next session boundary'}}), /pauses at its next session boundary/);
});

test('/handover hands off a running task (pausing it) and brings outside work back', async () => {
  const cmds = {}, calls = [];
  let paused = null, resumed = null, started = null;
  const job = {id: 'T-5', status: 'running', title: 'Venue', request: 'r'};
  const dw = {loaded: true, get: id => id === 'T-5' ? job : null, handoffPause: async (id, apps) => { paused = [id, apps]; job.status = 'needs_owner'; job.handed_off = {}; return {paused: true, at: 'next session boundary'}; },
    resumeHandoff: (id, text) => { resumed = [id, text]; return true; }, start: a => { started = a; return {job: {id: 'T-9'}}; }, archivedTask: async () => null};
  const call = async (action, args) => {
    calls.push([action, args]);
    if (action === 'handover_status') return {settings: {on: true, pause_running: true, share: 'handoff', days: 30}, handoffs: []};
    if (action === 'handover_handoff') return {id: args.id, counts: {findings: 2, trail: 4, sources: 1}, prompt: 'Use the PROCURATOR connector. Open Handover pack T-5', tasks: ['T-5']};
    if (action === 'handover_outside') return {items: [{id: 'C1'}], text: 'OUTSIDE WORK ...'};
    return {};
  };
  registerHandover({registerCommand: c => { cmds[c.name] = c; }}, {call, ownerContext: () => {}, dw});
  let r = await cmds.handover.handler({args: 'T-5 claude'});
  assert.deepEqual(paused, ['T-5', ['Claude']]);
  assert.match(r.text, /T-5 handed off: 2 findings/);
  assert.match(r.text, /Open in Claude: https:\/\/claude\.ai\/new\?q=/);
  assert.equal(calls.find(c => c[0] === 'handover_handoff')[1].state, 'paused for the handoff');
  r = await cmds.handover.handler({args: 'back T-5'});
  assert.deepEqual(resumed, ['T-5', 'OUTSIDE WORK ...']);
  assert.match(r.text, /T-5 continues here with 1 piece of outside work/);
  r = await cmds.handover.handler({args: 'back matter:lease-dispute'});
  assert.equal(started.matter, 'lease-dispute');
  assert.equal(started.outside, 'OUTSIDE WORK ...');
});

test('continuation words in a request', () => {
  assert.deepEqual(continuationOf('Continue from T-104 and check the fee'), {id: 'T-104'});
  assert.deepEqual(continuationOf('continuing t105 please'), {id: 'T-105'});
  assert.deepEqual(continuationOf('Run this as a new task from scratch'), {fresh: true});
  assert.equal(continuationOf('Research venue again'), null);
});

import {registerQuality} from './quality.mjs';
function routing({route, last = 'T-3'}) {
  const hooks = {}, started = [];
  const dw = {loaded: true, routed: new Map(), allowed: async () => null, start: a => { started.push(a); return {job: {id: 'T-9'}, duplicate: false}; }, get: () => null};
  const call = async action => action === 'answer_route' ? route : action === 'research_last_task' ? {task: last} : {};
  registerQuality({registerTool: () => {}, registerCommand: () => {}, on: (n, fn) => { (hooks[n] ||= []).push(fn); }}, {dw, clock: {begin() {}, handoff() {}}, call, ownerContext: () => ({}), now: () => 1000});
  const say = text => hooks.before_prompt_build[0]({prompt: text, messages: [{role: 'user', content: text}]}, {agentId: 'main', sessionKey: 'agent:main:telegram:1'});
  return {say, started};
}

test('routing: research on a matter continues its last task; a short question is answered from its report; "new task" starts fresh', async () => {
  const route = {mode: 'task', by: 'rule', reason: 'research or a report on the matter lease-dispute', matter: 'lease-dispute', title: 'Venue', deliverable: 'analysis', stakes: 'medium', sources: 2};
  let r = routing({route});
  let out = await r.say('Research again where the lease dispute should be filed and what the magistrate limit means for my claim amount');
  assert.equal(r.started[0].continues, 'T-3');
  assert.match(out.appendContext, /it continues T-3 and starts from its findings/);
  r = routing({route});
  out = await r.say('Does the magistrate limit cover my claim in the lease dispute?');
  assert.equal(r.started.length, 0);
  assert.match(out.appendContext, /Answer from that task's report first \(work_get T-3/);
  r = routing({route});
  await r.say('Run a new task from scratch on the lease dispute venue: research every county option and write it up');
  assert.equal(r.started[0].continues, undefined);
  r = routing({route, last: null});
  await r.say('Research again where the lease dispute should be filed and what the magistrate limit means for my claim amount');
  assert.equal(r.started[0].continues, undefined);
});

import {connectorArgs, connectorText} from './connectors.mjs';
test('/connector grant and deny, and the Handover line in /connector', () => {
  assert.deepEqual(connectorArgs('grant AB12CD34 all'), ['connector_perms', {id: 'ab12cd34', perms: ['all'], allow: true}]);
  assert.deepEqual(connectorArgs('deny ab12cd34 return tasks'), ['connector_perms', {id: 'ab12cd34', perms: ['return', 'tasks'], allow: false}]);
  assert.equal(connectorArgs('grant ab12cd34 everything'), null);
  const t = connectorText({on: true, url: 'https://x/assistant/mcp', matters: [], handover: {on: true}, connections: [{id: 'ab12cd34', app: 'Claude', redirect_host: 'claude.ai', created: 1, last_used: 2, today: {}, perms: {tasks: true, memory: false, research: true, return: false}}]});
  assert.match(t, /Handover: tasks, research/);
  assert.match(t, /\/connector grant ID all/);
});
