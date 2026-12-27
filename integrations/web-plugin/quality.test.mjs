// 0.49.1 answer quality on the plugin side: the lint, open items, the finish gate, the gap-closing round, the matter sheet in a
// session's instructions, routing in code, and the owner's commands.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {lint, openItems, gateFinish, gapText, blanks, markSystemText, isSystemText, recentTurns, lastReply, REPLY_MAX, matterNote, registerQuality, QUALITY_TOOLS, BLOCKED} from './quality.mjs';
import {AgentsSide, verifierText} from './agents.mjs';
import {DeepWork, memoryStore, legText, GUIDANCE} from './deepwork.mjs';
import {PRESETS} from './models.mjs';

const REQUEST = 'Prepare a draft reply to the deposit dispute panel using my retainer agreement and the attorney\'s invoices';
// The two replies of Nov 22, shortened.
const FIRST = 'I can\'t draft this reply yet because I can\'t find the panel\'s notice.\nI couldn\'t open your ChatGPT chats. The reader can\'t run while the PC work session is open.\n' +
  'A Nov 10 call said an appeal is usually due within 21 days of the letter. If it applies the window may already have passed.\nAny email would go only after your approval in the system message.';
const SECOND = 'The draft letter is ready: https://docs.example.com/d/1\n\nNot verified (marked in brackets in the draft)\n1. The 21-day deadline, which body hears the appeal. I couldn\'t reach the text of R. 1:20A-2 online.\n' +
  '2. The Review Board\'s mailing address and filing method are not verified.\n\nWhat I need from you\n1. The date you received the Sept 30 letter.';
const GOOD = 'The draft letter is ready: https://docs.example.com/d/1\n\nThe appeal was due Wednesday, October 21, 2026 (21 days after Sept 30), so the letter asks for leave to file late.\n' +
  'What I need from you: the date you received the letter, for the [date received] blank.';

const SETUP = (over = {}) => ({agent: 'legal', name: 'Legal', instructions: 'Build the fact table first.', rules: ['Never files, signs or settles.'], read_first: ['the matter fact sheet (matter_get)'],
  lead: {model: 'opus', effort: 'high'}, helpers: {max: 0, model: 'sonnet', effort: 'medium'}, verifier: {on: true, model: 'other-family', checks: 'Each statement against its source.'},
  budget_usd: 9, max_legs: 6, tools: ['work_note', 'work_finish'], helper_tools: ['work_note', 'work_finish'], verifier_tools: [], health: false, model_notes: {}, reasons: {}, pick: {by: 'model', reason: 'a legal matter'}, ...over});

function harness({script, plan = () => SETUP(), broker = () => undefined, tainted = () => false, gate = true} = {}) {
  const calls = [], sent = [], asked = [];
  const runs = new Map(); let dw;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'agent') { const runId = 'run-' + calls.length; runs.set(runId, params); return {runId, status: 'accepted'}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); return await script(p.sessionKey, p.message, dw, calls) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  const call = async (action, args, privileged) => {
    asked.push([action, args, privileged]);
    const own = await broker(action, args, privileged); if (own !== undefined) return own;
    if (action === 'agent_plan') return plan(args);
    if (action === 'agent_task_overrides') return {overrides: []};
    return {ok: true};
  };
  dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'quality-')), {store: memoryStore(), gateway, notify: async (m, k) => { sent.push([m, k]); },
    check: async text => ({tainted: tainted(text), allowed: !tainted(text), label_kinds: tainted(text) ? ['health'] : []})});
  const side = new AgentsSide({call, presets: PRESETS, env: {}, chatRef: () => 'anthropic/claude-sonnet-5-5'}); side.engine = dw; dw.agents = side; dw.gate = gate;
  return {dw, calls, sent, asked, call};
}
async function settle(dw) { for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }
const leadMessages = h => h.calls.filter(c => c[0] === 'agent' && /-l\d+$/.test(c[1].sessionKey)).map(c => c[1].message);

test('lint: internal names and a vague deadline are found in the first Nov 22 reply, none in a good answer', () => {
  const rules = lint(FIRST).map(i => i.rule);
  assert.deepEqual(rules, ['plain_words', 'deadline_as_date']);
  assert.match(lint(FIRST)[0].detail, /work session/); assert.match(lint(FIRST)[0].detail, /system message/);
  assert.match(lint(FIRST)[1].detail, /may already have passed/);
  assert.deepEqual(lint(GOOD), []);
  assert.deepEqual(lint('I used work_note and web_read, then the RESOURCE BUSY reply came.').map(i => i.rule), ['plain_words']);
});

test('open items: declared ones and lines of the answer that say "not verified" or "couldn\'t reach"', () => {
  const items = openItems(SECOND, [{item: 'Exact wording of R. 1:20A-2(b)(4)', tried: 'the court site'}]);
  assert.equal(items.length, 3);
  assert.match(items[0], /R\. 1:20A-2\(b\)\(4\) \(tried: the court site\)/);
  assert.ok(items.some(x => /couldn.t reach the text/.test(x)));
  assert.deepEqual(openItems(GOOD), []);
  assert.equal(openItems(Array.from({length: 30}, (_, i) => `Item ${i} is not verified yet`).join('\n')).length, 8);
});

test('finish gate: each rule sends the session back once, in order, then lets the answer through', () => {
  const job = {request: REQUEST};
  const bounce = a => { const g = gateFinish(job, a); if (g) job.gate = {bounced: {...(job.gate?.bounced || {}), [g.rule]: 1}}; return g?.rule || null; };
  assert.equal(bounce({status: 'needs_owner', result: 'I need the notice.'}), 'typed');
  assert.equal(bounce({status: 'needs_owner', result: 'I need the notice.', blocked: 'missing_input'}), 'draft_anyway');
  assert.equal(bounce({status: 'needs_owner', result: 'I need the notice.', blocked: 'missing_input'}), null);
  assert.equal(bounce({status: 'needs_owner', result: 'The court page did not open.', blocked: 'source_unreachable'}), 'other_routes');
  assert.equal(bounce({status: 'done', result: FIRST}), 'plain_words');
  assert.equal(bounce({status: 'done', result: FIRST}), null);
  assert.equal(gateFinish({request: REQUEST}, {status: 'done', result: GOOD}), null);
  assert.equal(gateFinish({request: REQUEST}, {status: 'needs_owner', result: 'Sign in to the portal first.', blocked: 'needs_signin'}), null);
  // not a drafting request: a missing input may stop it
  assert.equal(gateFinish({request: 'Which of my two flights is cheaper?'}, {status: 'needs_owner', result: 'Which flights?', blocked: 'missing_input'}), null);
  assert.match(gateFinish({request: REQUEST}, {status: 'needs_owner', result: 'x', blocked: 'missing_input'}).message, /\[brackets saying what goes there\]/);
  assert.equal(BLOCKED.length, 6);
});

test('the engine applies the gate: needs_owner on a drafting task is sent back, then the draft with blanks is accepted', async () => {
  const errors = [];
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => {
    for (const a of [{status: 'needs_owner', result: 'I cannot draft without the panel notice.'}, {status: 'needs_owner', result: 'I cannot draft without the panel notice.', blocked: 'missing_input'}]) {
      try { await dw.finish(key, a); } catch (e) { errors.push(e.message); }
    }
    await dw.finish(key, {status: 'done', result: 'Dear Members of the Board: I appeal the determination dated [date of the notice]. What I need from you: the notice.'});
  }});
  h.dw.start({title: 'Arbitration reply', request: REQUEST});
  await settle(h.dw);
  assert.equal(errors.length, 2); assert.match(errors[0], /blocked set to one of/); assert.match(errors[1], /not a reason to stop/);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.deepEqual(Object.keys(j.gate.bounced), ['typed', 'draft_anyway']);
  assert.match(h.sent.at(-1)[0], /Dear Members of the Board/);
});

test('a typed needs_owner is kept on the task; helpers are not gated', async () => {
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { await dw.finish(key, {status: 'needs_owner', result: 'Please sign in to the court portal, then I continue.', blocked: 'needs_signin'}); }});
  h.dw.start({title: 'Portal', request: 'Read my case status on the court portal and summarize it'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'needs_owner'); assert.equal(j.blocked, 'needs_signin'); assert.equal(j.gate, undefined);
});

test('gap-closing round: an answer with open items gets one more lead session before the verifier', async () => {
  let lead = 0, verifierSaw = '';
  const h = harness({script: async (key, msg, dw) => {
    if (/-v\d$/.test(key)) { verifierSaw = msg; return {status: 'ok', payloads: [{text: 'PASS'}]}; }
    lead++;
    if (lead === 1) { assert.doesNotMatch(msg, /OPEN ITEMS TO CLOSE/); await dw.note(key, {heading: 'Draft', text: 'Drafted from the engagement letter.'}); await dw.finish(key, {status: 'done', result: SECOND, open_items: [{item: 'Exact wording of R. 1:20A-2(b)(4)'}]}); }
    else { assert.match(msg, /OPEN ITEMS TO CLOSE/); assert.match(msg, /1\. Exact wording of R\. 1:20A-2\(b\)\(4\)/); assert.match(msg, /Your previous answer:\n<<<\nThe draft letter is ready/); await dw.finish(key, {status: 'done', result: GOOD}); }
  }});
  h.dw.start({title: 'Arbitration reply', request: REQUEST});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(lead, 2); assert.equal(j.gap_rounds, 1); assert.equal(j.gap_pending, false); assert.equal(j.status, 'done'); assert.equal(j.result, GOOD);
  assert.ok(j.notes.some(n => n.heading === 'Open items to close'));
  assert.match(verifierSaw, /THE ANSWER:\n<<<ANSWER\nThe draft letter is ready/); assert.match(verifierSaw, /October 21, 2026/);
  assert.equal(j.verify.status, 'pass');
  assert.match(h.sent.at(-1)[0], /verified by GPT-6\.2 Sol ✓/);
});

test('a gap-closing session that cannot finish delivers the answer it was improving, with a note; a clean answer gets no extra session', async () => {
  let lead = 0;
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { lead++; if (lead === 1) await dw.finish(key, {status: 'done', result: SECOND}); }});
  h.dw.start({title: 'Arbitration reply', request: REQUEST});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.status, 'done'); assert.equal(j.result, SECOND); assert.match(j.unfinished_round, /saved nothing new/);
  assert.match(h.sent.at(-1)[0], /a follow-up session meant to improve this answer did not finish/);
  let n = 0;
  const clean = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { n++; await dw.finish(key, {status: 'done', result: GOOD}); }});
  clean.dw.start({title: 'Arbitration reply', request: REQUEST});
  await settle(clean.dw);
  assert.equal(n, 1); assert.equal(clean.dw.get('T-1').gap_rounds, undefined);
});

test('the matter: resolved from the request before planning, its fact sheet in every session, and in the start notice', async () => {
  const SHEET = 'MATTER FACT SHEET: Security deposit dispute (legal-matter). Today is 2026-11-22.\nDEADLINES\n- Review Board appeal: Oct 21, 2026 (Wednesday), PASSED 32 days ago.';
  let verifierSaw = '';
  const h = harness({broker: (action, args) => action === 'matter_resolve' ? {matter: 'legal-matter'} : action === 'matter_sheet' ? {matter: args.matter, text: args.matter === 'legal-matter' ? SHEET : ''} : undefined,
    script: async (key, msg, dw) => { if (/-v\d$/.test(key)) { verifierSaw = msg; return {status: 'ok', payloads: [{text: 'PASS'}]}; } await dw.finish(key, {status: 'done', result: GOOD}); }});
  h.dw.start({title: 'Arbitration reply', request: REQUEST});
  await settle(h.dw);
  assert.equal(h.dw.get('T-1').matter, 'legal-matter');
  assert.equal(h.asked.find(a => a[0] === 'agent_plan')[1].matter, 'legal-matter');
  assert.match(leadMessages(h)[0], /MATTER FACT SHEET: Security deposit dispute[\s\S]*PASSED 32 days ago/);
  assert.match(verifierSaw, /MATTER FACT SHEET/); assert.match(verifierSaw, /2\. Blanks and unknowns FIRST\./); assert.match(verifierSaw, /3\. Dates\./);
  assert.match(h.dw.describe(h.dw.get('T-1')), /\nMatter: legal-matter \(\/matter legal-matter\)/);   // 0.56.3: in /job, not the start notice
  // a health task gets no sheet
  const hh = harness({plan: () => SETUP({health: true, verifier: {on: false}, lead: {model: 'sonnet', effort: 'medium'}}), broker: (action) => action === 'matter_sheet' ? {text: SHEET} : undefined,
    script: async (key, msg, dw) => { assert.doesNotMatch(msg, /MATTER FACT SHEET/); await dw.finish(key, {status: 'done', result: 'Your appointment request was prepared for your approval.'}); }});
  hh.dw.start({title: 'Appointment', request: 'Book my annual physical with my usual doctor'});
  await settle(hh.dw);
  assert.equal(hh.dw.get('T-1').status, 'done');
});

test('instructions: the lead is told to draft with blanks, date deadlines and take other routes; the chat guidance says the same', () => {
  const text = legText({id: 'T-1', title: 't', request: REQUEST, notes: [], created: 'x'}, 1, 6, 1200, null, 'SHEET HERE');
  for (const part of ['SHEET HERE', 'marked [blank saying what goes there]', 'date_calc does the arithmetic', 'web_read (the page, a PDF, an archived copy)', 'blocked set to the reason']) assert.ok(text.includes(part), part);
  for (const part of ['[PROCURATOR ROUTING]', 'marked [blanks]', 'never compute dates yourself']) assert.ok(GUIDANCE.includes(part), part);
  assert.doesNotMatch(GUIDANCE, /short drafts stay in chat/);
  assert.match(verifierText({id: 'T-1', title: 't', result: 'r', notes: []}, SETUP(), {label: 'GPT'}, 'SHEET'), /6\. A draft that was asked for and not delivered[\s\S]*SHEET/);
});

test('gapText only while a gap round is pending', () => {
  assert.equal(gapText({gap_pending: false, draft_result: 'x', gap_items: ['a']}), '');
  assert.equal(gapText({gap_pending: true, result: 'already', draft_result: 'x', gap_items: ['a']}), '');
  assert.match(gapText({gap_pending: true, draft_result: 'the draft', gap_items: ['R. 1:20A-2 text']}), /1\. R\. 1:20A-2 text[\s\S]*try these in order[\s\S]*<<<\nthe draft\n>>>/);
});

test('system text and conversation helpers', () => {
  markSystemText('MORNING BRIEF for the owner, 2026-11-22 (scheduled; the owner did not just write). Read-only: do not send anything.');
  assert.equal(isSystemText('[Telegram] MORNING BRIEF for the owner, 2026-11-22 (scheduled; the owner did not just write). Read-only: do not send anything. More text'), true);
  assert.equal(isSystemText(REQUEST), false);
  const event = {messages: [{role: 'user', content: 'Which panel wrote to me?'}, {role: 'assistant', content: [{type: 'text', text: 'Small Claims Court, on Sept 30.'}]}, {role: 'toolResult', content: 'x'}, {role: 'user', content: REQUEST}]};
  assert.equal(lastReply(event), 'Small Claims Court, on Sept 30.');
  const turns = recentTurns(event, REQUEST);
  assert.match(turns, /OWNER: Which panel wrote to me\?\nASSISTANT: Small Claims Court, on Sept 30\.$/); assert.doesNotMatch(turns, /Prepare a draft reply/);
  assert.equal(recentTurns({messages: []}, REQUEST), '');
});

// 0.59.9: the broker of these tests answers as "auto" routing does (a task by itself); "ask" routing is routing0599.test.mjs.
function plugin(h, {route = () => ({mode: 'task', policy: 'auto', title: 'Deposit dispute reply', reason: 'a draft, specialist work, high stakes'}), now = () => 1000} = {}) {
  const tools = [], commands = {}, hooks = {}, routed = [];
  const api = {registerTool: t => tools.push(t), registerCommand: c => { commands[c.name] = c; }, on: (name, fn, opts) => { hooks[name] = [fn, opts]; }};
  const call = async (action, args, privileged) => { if (action === 'answer_route') { routed.push(args); return route(args); } return h.call(action, args, privileged); };
  const clock = {begun: [], handed: [], begin(k) { this.begun.push(k); }, handoff(k) { this.handed.push(k); }};
  registerQuality(api, {dw: h.dw, clock, call, ownerContext: () => ({}), now});
  const say = async (text, messages = []) => hooks.before_prompt_build[0]({prompt: text, messages}, {agentId: 'main', sessionKey: 'agent:main:telegram:1'});
  const run = async (name, args) => (await commands[name].handler({args})).text;
  return {tools, commands, hooks, routed, clock, say, run};
}

test('routing in code: the harness starts the task, tells the chat model, and does it once per message', async () => {
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: GOOD}); }});
  const p = plugin(h);
  assert.deepEqual(p.hooks.before_prompt_build[1], {priority: 75, registrationId: 'procurator-answer-routing'});
  const out = await p.say(REQUEST, [{role: 'user', content: 'Which panel wrote to me?'}, {role: 'assistant', content: 'Small Claims Court, on Sept 30.'}, {role: 'user', content: REQUEST}]);
  assert.match(out.appendContext, /\[PROCURATOR ROUTING\] This request was handed to background task T-1 \(a draft, specialist work, high stakes\)/);
  assert.match(out.appendContext, /do NOT call work_start/);
  assert.equal(p.routed[0].last_reply, 'Small Claims Court, on Sept 30.');
  const again = await p.say(REQUEST);                                  // the same message after a tool result in the same turn
  assert.equal(again.appendContext, out.appendContext); assert.equal(p.routed.length, 1);
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(j.origin, 'routed'); assert.equal(j.request, REQUEST); assert.equal(j.route, 'a draft, specialist work, high stakes');
  assert.match(j.context, /OWNER: Which panel wrote to me\?/);
  assert.deepEqual(p.clock.handed, ['agent:main:telegram:1']);
  assert.equal(h.dw.routed.get('agent:main:telegram:1').id, 'T-1');
  // 0.56.3: the chat's one line is the routed task's start notice; the "here:" hint once a day; the reason in /job.
  assert.match(out.appendContext, /Answer in ONE short line/); assert.match(out.appendContext, /start a message with "here:"/);
  assert.equal(h.sent.filter(s => /started:/.test(s[0])).length, 0);
  assert.match(h.dw.describe(j), /Started by itself for your message \(a draft, specialist work, high stakes\)/);
  assert.equal(h.dw.jobs().length, 1);
});

test('0.56.3: the "here:" hint is given with the first routed task of the day only', async () => {
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: GOOD}); }});
  const p = plugin(h);
  const first = await p.say(REQUEST);
  const second = await p.say('Prepare a second draft reply to the review board using the lease and the landlord letters, for the hearing');
  assert.match(first.appendContext, /start a message with "here:"/);
  assert.doesNotMatch(second.appendContext, /here:/);
  await settle(h.dw);
});

test('routing: chat answers, short messages, commands, system text, other sessions and errors start nothing', async () => {
  const h = harness({script: async () => { }});
  const p = plugin(h, {route: () => ({mode: 'chat', by: 'model', reason: 'answerable in chat'})});
  assert.equal(await p.say('What is the Saturday closing time of the Orlando public library?'), undefined);
  assert.equal(await p.say('yes'), undefined); assert.equal(await p.say('/jobs please show me all of them now'), undefined);
  markSystemText('SCHEDULED REMINDER that the owner asked for (set 2026-11-22 10:00 UTC): "call the board".');
  assert.equal(await p.say('SCHEDULED REMINDER that the owner asked for (set 2026-11-22 10:00 UTC): "call the board". Remind them now.'), undefined);
  assert.equal(await p.hooks.before_prompt_build[0]({prompt: REQUEST}, {agentId: 'main', sessionKey: 'agent:main:deepwork-3-l1'}), undefined);
  assert.equal(p.routed.length, 1);
  const boom = plugin(harness({script: async () => { }}), {route: () => { throw new Error('broker down'); }});
  assert.equal(await boom.say(REQUEST), undefined);
  assert.equal(h.dw.jobs().length, 0);
});

test('routing: a conversation that carries health details is not copied into the task', async () => {
  const h = harness({plan: () => SETUP({verifier: {on: false}}), tainted: text => /potassium/.test(text), script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: GOOD}); }});
  const p = plugin(h);
  await p.say(REQUEST, [{role: 'user', content: 'my potassium was 5.9'}, {role: 'assistant', content: 'Noted.'}, {role: 'user', content: REQUEST}]);
  assert.equal(h.dw.get('T-1').context, '');
  await settle(h.dw);
});

test('tools and commands: the four tools pass through; /routing, /matter, /weak, /grade and /answerbench call the broker as the owner', async () => {
  const seen = [];
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: GOOD}); },
    broker: (action, args, privileged) => {
      seen.push([action, args, !!privileged]);
      if (action === 'routing_get') return {mode: 'auto', counts: {task: 2, chat: 9}, recent: [{mode: 'task', by: 'model', reason: 'a draft'}]};
      if (action === 'routing_set') return {mode: args.mode};
      if (action === 'matter_save') return {matter: 'legal-matter', saved: [args.facts?.[0]?.key || args.deadlines?.[0]?.label]};
      if (action === 'matter_get') return {matter: 'legal-matter', title: 'Security deposit dispute', aliases: ['deposit dispute'], facts: [{key: 'Docket', value: 'SC-26-0101A', source: 'letter', by: 'agent'}],
        deadlines: [{label: 'Review Board appeal', when: 'Oct 21, 2026 (Wednesday), PASSED 32 days ago', days: 21, kind: 'calendar', base: '2026-09-30', rule: 'R. 1:20A-3(d)', verified: true}]};
      if (action === 'answer_case_add') return {case: 'own-1', rubric: ['The answer does not repeat this problem: it stopped instead of drafting']};
      if (action === 'answer_grade') return {summary: 'Case own-1: 5 of 5 checks passed.'};
      if (action === 'answer_case_get') return {id: 'deadline-date', title: 'A deadline as a date', request: 'A decision letter is dated September 30, 2026. When is the appeal due?', rubric: ['Gives the date'], source: 'shipped'};
      if (action === 'date_calc') return {due: '2026-10-21'};
      return undefined;
    }});
  const p = plugin(h);
  // 0.57.2: web_read and cite_fetch are registered per session (their task goes to the research trail).
  const named = p.tools.map(t => typeof t === 'function' ? t({sessionKey: 'agent:main:deepwork-4-l1'}) : t);
  assert.deepEqual(named.map(t => t.name), ['web_read', 'cite_fetch', 'matter_get', 'matter_save', 'date_calc']);
  assert.deepEqual(QUALITY_TOOLS.map(t => t[0]), named.map(t => t.name));
  await named[0].execute('id', {url: 'https://example.org/a'});
  assert.deepEqual(seen.at(-1), ['web_read', {url: 'https://example.org/a', task: 'T-4', session_kind: 'job'}, false]);
  assert.match((await named[4].execute('id', {base_date: '2026-09-30', days: 21})).content[0].text, /2026-10-21/);
  assert.deepEqual(seen.at(-1), ['date_calc', {base_date: '2026-09-30', days: 21}, false]);          // the model's own socket
  assert.match(await p.run('routing', ''), /^Routing: auto\. [\s\S]*Since the last restart: 2 started as tasks, 9 kept in chat/);
  assert.match(await p.run('routing', 'off'), /^Routing: off/);
  assert.deepEqual(seen.at(-1), ['routing_set', {mode: 'off'}, true]);
  assert.match(await p.run('matter', 'legal-matter'), /Review Board appeal: Oct 21, 2026 \(Wednesday\), PASSED 32 days ago\. 21 calendar days after 2026-09-30 under R\. 1:20A-3\(d\)/);
  assert.match(await p.run('matter', 'legal-matter fact Refund sought = $16,000'), /Saved in legal-matter: Refund sought/);
  assert.deepEqual(seen.at(-1), ['matter_save', {matter: 'legal-matter', by: 'owner', facts: [{key: 'Refund sought', value: '$16,000'}]}, true]);
  assert.match(await p.run('matter', 'legal-matter deadline Review Board appeal = 2026-09-30 + 21 days'), /Review Board appeal is Oct 21, 2026 \(Wednesday\), PASSED 32 days ago/);
  assert.match(await p.run('matter', 'legal-matter deadline oops'), /Use \/matter legal-matter deadline/);
  h.dw.start({title: 'Arbitration reply', request: REQUEST});
  await settle(h.dw);
  assert.match(await p.run('weak', 'T-1 it stopped instead of drafting'), /Saved as case own-1[\s\S]*\/answerbench run own-1/);
  assert.equal(seen.find(s => s[0] === 'answer_case_add')[1].request, REQUEST);
  assert.equal(await p.run('grade', 'T-1'), 'Case own-1: 5 of 5 checks passed.');
  assert.match(await p.run('grade', 'T-99'), /Use a background task id/);
  // a bench run is a task whose delivery carries the grade
  assert.match(await p.run('answerbench', 'run deadline-date'), /Case deadline-date started as task T-2/);
  await settle(h.dw);
  const j = h.dw.get('T-2');
  assert.equal(j.origin, 'bench'); assert.equal(j.bench, 'deadline-date');
  assert.match(h.sent.at(-1)[0], /Answer bench, case deadline-date: Case own-1: 5 of 5 checks passed\./);
});

test('0.50.0: the memory pack is built once, frozen on the task, rides with every session and shows in the start notice; none for health', async () => {
  const PACK = 'MEMORY PACK (built in code)\n<memory-pack>\n- m#4 · task · Nov 20, 2026 · lease-dispute: the landlord letter arrived Sept 30\n</memory-pack>';
  let packs = 0, verifierSaw = '';
  const h = harness({broker: (action, args) => action === 'matter_resolve' ? {matter: 'lease-dispute'} : action === 'context_pack' ? (packs++, {text: PACK, items: 3, from_matter: 2, refs: ['m#4']}) : undefined,
    script: async (key, msg, dw) => {
      if (/-v\d$/.test(key)) { verifierSaw = msg; return {status: 'ok', payloads: [{text: 'PASS'}]}; }
      await dw.note(key, {heading: 'Letter', text: 'Landlord letter dated Sept 30', sources: [{kind: 'mail', ref: 'gmail:18c0', title: 'Landlord letter', quote: 'Fees are due within 21 days', date: '2026-09-30'}, {kind: 'bogus', ref: ''}]});
      await dw.finish(key, {status: 'done', result: GOOD, sources: [{kind: 'web', ref: 'https://court.example/r', title: 'Tenant rules'}]});
    }});
  h.dw.start({title: 'Lease reply', request: 'Draft a reply to the landlord about the lease fees using the ledger and the lease'});
  await settle(h.dw);
  const j = h.dw.get('T-1');
  assert.equal(packs, 1);
  assert.equal(j.memory.items, 3);
  assert.match(leadMessages(h)[0], /<memory-pack>/);
  assert.match(verifierSaw, /<memory-pack>/);
  assert.match(h.dw.describe(j), /\nMemory: 3 earlier items, 2 from lease-dispute/);   // 0.56.3: in /job, not the start notice
  assert.deepEqual(j.notes[0].sources, [{kind: 'mail', ref: 'gmail:18c0', title: 'Landlord letter', date: '2026-09-30', quote: 'Fees are due within 21 days'}], 'an empty source is dropped');
  assert.equal(j.result_sources[0].ref, 'https://court.example/r');
  const hh = harness({plan: () => SETUP({health: true, verifier: {on: false}, lead: {model: 'sonnet', effort: 'medium'}}), broker: (action) => action === 'context_pack' ? assert.fail('no pack for health') : undefined,
    script: async (key, msg, dw) => { assert.doesNotMatch(msg, /memory-pack/); await dw.finish(key, {status: 'done', result: 'Your appointment request was prepared for your approval.'}); }});
  hh.dw.start({title: 'Appointment', request: 'Book my annual physical with my usual doctor'});
  await settle(hh.dw);
  assert.equal(hh.dw.get('T-1').status, 'done');
});

// 0.56.3 (T-74): the routing step reads everything the assistant said since the owner's previous message.
test('lastReply joins the whole previous turn and keeps the start and the end of a long one', () => {
  const draft = 'I am writing about the heating in the flat, which has not worked since the first week of the month. ' +
    'The engineer has visited twice and the radiators in both bedrooms are still cold.';
  const event = {messages: [
    {role: 'user', content: 'Reword it as a formal complaint. Also close the browser on the PC'},
    {role: 'assistant', content: [{type: 'text', text: draft}]},
    {role: 'assistant', content: [{type: 'toolCall', name: 'web_browser_close'}]},
    {role: 'toolResult', content: 'closed'},
    {role: 'assistant', content: [{type: 'text', text: 'Closed the Outlook browser on your PC.'}]},
    {role: 'user', content: 'Okay can you frame this in a way that the managing agent would take seriously'}]};
  assert.equal(lastReply(event), draft + '\n\nClosed the Outlook browser on your PC.');
  const long = {messages: [{role: 'user', content: 'go'}, {role: 'assistant', content: 'A'.repeat(2000) + 'MIDDLE' + 'Z'.repeat(2000)}, {role: 'user', content: 'shorten it'}]};
  const r = lastReply(long);
  assert.ok(r.length <= REPLY_MAX); assert.ok(r.startsWith('AAAA')); assert.ok(r.endsWith('ZZZZ')); assert.match(r, /\n…\n/); assert.doesNotMatch(r, /MIDDLE/);
  assert.equal(lastReply({messages: [{role: 'user', content: 'first message'}]}), '');
});

// 0.56.3 (Dec 6-7): a chat message about a matter is pointed to the matter's sheet and folder; a letter on it runs as a task with the matter.
test('matter: the chat gets a pointer note; a routed letter carries the matter', async () => {
  assert.equal(matterNote({mode: 'chat'}), '');
  assert.equal(matterNote({matter: 'Not A Slug'}), '');
  const note = matterNote({matter: 'lease-dispute', matter_title: 'Lease dispute\nwith the landlord', matter_folder: 'Heating claim (Google Drive)'});
  assert.match(note, /\[PROCURATOR MATTER\] This message is about the owner's matter "Lease dispute with the landlord" \(lease-dispute\)\. Before you answer: read its fact sheet \(matter_get matter=lease-dispute\), and look for documents in its Drive folder \(Heating claim \(Google Drive\)\)/);
  assert.match(note, /search their sent mail for earlier letters to the same party/);
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: GOOD}); }});
  const chat = plugin(h, {route: () => ({mode: 'chat', by: 'model', reason: 'answerable in chat', matter: 'lease-dispute', matter_title: 'Lease dispute'})});
  const out = await chat.say('Summarize where we are on the heating claim and what is due this week');
  assert.match(out.appendContext, /\[PROCURATOR MATTER\].*\(lease-dispute\)/); assert.ok(!h.dw.get('T-1'), 'nothing started');
  const task = plugin(h, {route: () => ({mode: 'task', by: 'rule', reason: 'a letter or memo on the matter lease-dispute', title: 'Letter', sources: 2, stakes: 'medium', matter: 'lease-dispute'})});
  await task.say('Look at the heating claim folder and help me get started with the letter');
  assert.equal(h.dw.get('T-1').matter, 'lease-dispute');
  await settle(h.dw);
});

// 0.56.4 (T-84): the closure session is told the order of things to try before a blank may stay.
test('the closure session gets the steps to close a blank, the four confidence words and the document rule', () => {
  const open = 'The landlord letter names three visits. Their dates are [blank: dates of the three visits]. The approval remains unverified; ratings were unreadable. See [the letter](https://example.com/x).';
  assert.equal(blanks(open).length, 3);
  const gap = gapText({gap_pending: true, draft_result: 'x', gap_items: ['dates of the three visits']});
  assert.match(gap, /other files in the folder of every document you already cite/);
  assert.match(gap, /a count or description in one record and the dates in another/);
  assert.match(gap, /established \(a document says it\), strongly supported, possible, unknown/); assert.match(gap, /revise that document/);
});

test('0.56.4: a routing decision lasts one chat turn; the same words sent again are routed again, and the owner\'s model choice rides on the task', async () => {
  const h = harness({plan: () => SETUP({verifier: {on: false}}), script: async (key, msg, dw) => { await dw.finish(key, {status: 'done', result: GOOD}); }});
  let answer = {mode: 'chat', by: 'model', reason: 'answerable in chat'};
  const p = plugin(h, {route: () => answer});
  const ctx = {agentId: 'main', sessionKey: 'agent:main:telegram:1'};
  assert.equal(await p.say(REQUEST), undefined); assert.equal(await p.say(REQUEST), undefined);
  assert.equal(p.routed.length, 1, 'the repeats inside one turn reuse the decision');
  p.hooks.agent_end[0]({}, ctx);                                 // the turn ended (or was stopped)
  answer = {mode: 'task', by: 'owner', title: 'Deposit dispute reply', reason: 'you named the model (opus)', model: 'opus', sources: 2, stakes: 'medium'};
  const again = await p.say(REQUEST);
  assert.equal(p.routed.length, 2); assert.match(again.appendContext, /background task T-1/);
  assert.deepEqual(h.dw.get('T-1').hints, {model: 'opus'});
});
