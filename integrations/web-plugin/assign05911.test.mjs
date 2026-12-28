// 0.59.11 (Dec 27, owner): "set the default model to haiku and increase the reply budget to 50 cents. If a task goes over budget then an
// option to assign an agent should be given and its progress should be saved and available to the agent which is taking over the task."
// assign.mjs, with the budget itself in economy.mjs. Also the faults of 0.59.10 found in the review of Dec 26.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {TurnBudget, withTurnBudget, registerEconomy, READ} from './economy.mjs';
import {Progress, Assign, registerAssign, assignIntent, parseAssign, GO_ON, FRESH_MS, KEEP_MS, ASSIGN_CONTEXT} from './assign.mjs';
import {Takeover, withTakeover, registerTakeover, noteChunks, gathered, NOTE_CHUNK, WRITES} from './takeover.mjs';
import {DeepWork, memoryStore, legText, withSteer, STOP_ASK} from './deepwork.mjs';
import {HeavySide} from './heavy.mjs';
import {usedHealthTools} from './health.mjs';

const KEY = 'agent:main:main', CHAT = {agentId: 'main', sessionKey: KEY, runId: 'run-1'};
const HAIKU = 'anthropic/claude-haiku-5-5', MODELS = ['sonnet', 'opus', 'fable', 'sol', 'astra', 'terra', 'haiku'];
const ASK = 'Review the Harbor project guidelines in depth and write me a personal manual with every rule in it';
const user = text => ({role: 'user', content: [{type: 'text', text}]});
const call = (name, args, id) => ({role: 'assistant', content: [{type: 'toolCall', id, name, arguments: args}]});
const res = (name, text, id) => ({role: 'toolResult', toolCallId: id, toolName: name, content: [{type: 'text', text}]});
const says = text => ({role: 'assistant', content: [{type: 'text', text}], stopReason: 'stop'});
const page = (n, size = 9000) => `Page ${n} of the guidelines. Rule ${n}: ` + `rule ${n} words `.repeat(Math.ceil(size / 12)).slice(0, size) + ` END-OF-PAGE-${n}`;
// A reply that opened a browser and read `pages` pages of `size` characters.
const reading = (ask, pages, size, from = 1, last = 'So far: rules 1 to 9. Left: the appendix.') => [user('hi'), says('hello'), user(ask),
  call('web_browser_open', {url: 'https://app.harbor.example/g', browser: 'pc'}, 'o1'), res('web_browser_open', '{"id":"b7Kq2mXa91","machine":"PC"}', 'o1'),
  ...Array.from({length: pages}, (_, i) => [call('web_browser_extract', {id: 'b7Kq2mXa91', page: from + i}, 'x' + (from + i)), res('web_browser_extract', page(from + i, size), 'x' + (from + i))]).flat(), says(last)];
const tick = (ms = 15) => new Promise(r => setTimeout(r, ms));

function rig({dir = null, allowed = async () => ({tainted: false, allowed: true}), agents = ['general', 'legal', 'deep-research'], open = ['b7Kq2mXa91'], usd = 0.5} = {}) {
  const hooks = {}, commands = {}, tools = new Map(), told = [], handed = [], gw = [], asked = [], logs = []; let t = Date.UTC(2026, 11, 27, 6), busy = false;
  const api = {on: (n, fn) => { (hooks[n] ||= []).push(fn); }, registerCommand: c => { commands[c.name] = c; }, registerTool: (x, o) => tools.set(o?.name || x.name, x)};
  const fire = async (n, e, c = CHAT) => { let out; for (const f of hooks[n] || []) { const r = await f(e, c); if (r) out = r; } return out; };
  const budget = new TurnBudget(dir, {now: () => t}); if (usd !== 0.5) budget.set({usd});
  const gateway = async (m, p) => { gw.push([m, p]); if (m === 'agent') return {runId: 'task-run', status: 'accepted'}; if (m === 'agent.wait') return new Promise(() => { }); if (m === 'chat.abort') { await fire('agent_end', {success: false, runId: p.runId, messages: api.now || []}); return {aborted: true}; } return {}; };
  const dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'assign-')), {store: memoryStore(), gateway, notify: async m => { told.push([m, 'dw']); }, check: async (text, tool) => { asked.push(text); return allowed(text, tool); }});
  const broker = async a => a === 'agents_list' ? {agents: agents.map(id => ({id, name: id}))} : {};
  const progress = new Progress(dir, {now: () => t});
  const assign = new Assign(progress, {dw, call: broker, budget, usedHealth: usedHealthTools, handover: async (...a) => { handed.push(a); }, openBrowsers: async () => open, busy: () => busy, now: () => t, log: m => logs.push(m)});
  const wrapped = withTurnBudget(api, budget);
  wrapped.registerTool(ctx => ({name: 'web_browser_extract', async execute() { return {content: [{type: 'text', text: 'page'}]}; }}), {name: 'web_browser_extract'});
  registerAssign(api, {assign, ownerContext: c => { if (c.senderId && c.senderId !== '1') throw new Error('not the owner'); }, models: MODELS, turnNote: '(ctx)\n'});
  registerEconomy(api, {budget, call: async () => ({}), gateway, over: (e, turn) => assign.keep(e, turn), notify: async (m, k) => { told.push([m, k]); }, offerMs: 5});
  // One reply of the chat: `spend` a call, `calls` of them, a tool asked for after that, then its end.
  const answer = async (messages, {calls = 10, spend = 0.06, run = 'run-1', success = true} = {}) => {
    const c = {...CHAT, runId: run}; api.now = messages;
    const ctx = await fire('before_prompt_build', {prompt: messages.filter(m => m.role === 'user').pop().content[0].text, messages: messages.slice(0, 3)}, c);
    for (let i = 0; i < calls; i++) await fire('before_message_write', {message: {role: 'assistant', model: HAIKU, usage: {input: 10, output: 10, cost: {total: spend}}, stopReason: 'toolUse', content: [{type: 'toolCall', id: 'k' + i, name: 'web_browser_extract', arguments: {}}]}}, c);
    const tool = await tools.get('web_browser_extract')(c).execute('t1', {});
    await fire('agent_end', {success, runId: run, messages}, c); await tick();
    return {tool, ctx};
  };
  const say = text => fire('before_agent_reply', {cleanedBody: text}, {...CHAT, senderId: '1'});
  return {api, fire, answer, say, budget, dw, assign, progress, commands, told, handed, gw, asked, logs, advance: ms => { t += ms; }, setBusy: v => { busy = v; }};
}

test('the owner\'s case: a reply over 50 cents is written up, kept, and offered; "assign an agent" starts a task from everything it had', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'progress-')), h = rig({dir});
  const under = await h.answer(reading(ASK, 2, 500), {calls: 8, spend: 0.06, run: 'run-0'});
  assert.equal(under.tool.content[0].text, 'page', '$0.48: still under the budget'); assert.deepEqual(h.told, []); assert.equal(h.progress.open(KEY), null);
  const {tool} = await h.answer(reading(ASK, 9, 9000), {calls: 9, spend: 0.06});
  assert.equal(tool.isError, true); assert.match(tool.content[0].text, /^TURN BUDGET REACHED: this reply has used 9 model calls \(about \$0\.54\); its budget is \$0\.50 /);
  assert.equal(h.told.length, 1);
  assert.equal(h.told[0][0], 'That reply reached its budget ($0.50). Its progress is saved: 9 reads and 1 action.\n' +
    '• Say "continue": I go on here, with a new $0.50.\n• Say "assign an agent": a background agent finishes it from what is saved. To choose one: "assign the legal agent", or /assign research sonnet.');
  assert.equal(h.dw.tasks().length, 0, 'nothing starts without the owner\'s word');
  // on disk, private, and there after a restart
  const file = path.join(dir, 'reply-progress.json');
  assert.equal(fs.statSync(file).mode & 0o777, 0o600); assert.equal(new Progress(dir, {now: () => Date.UTC(2026, 11, 27, 6)}).open(KEY).request, ASK);
  const out = await h.say('Assign an agent');
  assert.equal(out.handled, true, 'in code: no model call');
  assert.match(out.reply.text, /^T-1 takes over: Review the Harbor project guidelines in depth and write me a personal …\nIt starts from what I had: 9 reads, \d+ saved notes, and the browser I had open\. PROCURATOR picks the agent\.\nThe result arrives here\./);
  const j = h.dw.get('T-1');
  assert.deepEqual([j.origin, j.request, j.hints], ['assign', ASK, undefined]);
  const all = j.notes.map(x => x.text).join('\n');
  for (let n = 1; n <= 9; n++) assert.ok(all.includes(`END-OF-PAGE-${n}`), `page ${n} is there to its last word`);
  assert.ok(j.notes.every(x => x.text.length <= NOTE_CHUNK + 60), 'each note fits one work_notes_read page');
  assert.match(j.context, /^This task takes over a request the assistant was working on[^\n]*\(\$0\.54, 9 model calls\) and the owner assigned it to you\. Finish it\.\nIn the chat: these steps ran and stay done[\s\S]*Everything the chat had read[\s\S]*The browser the chat had opened is yours now \(id b7Kq2mXa91\)[\s\S]*So far: rules 1 to 9\. Left: the appendix\./);
  const prompt = legText(j, 1);
  assert.ok(prompt.includes('END-OF-PAGE-9') && prompt.includes('This task takes over a request'), 'the agent\'s first session sees it');
  assert.match(prompt, /work_notes_read from=1/);
  const read = await h.dw.readNotes(`agent:main:deepwork-1-l1`, {from: 1}); assert.ok(read.notes.includes('END-OF-PAGE-1'), 'and can read the rest');
  assert.deepEqual(h.handed, [['T-1', j.title, ['b7Kq2mXa91']]]);
  assert.match(h.dw.describe(j), /\(you assigned it after a reply in the chat reached its budget\)/);
  assert.equal(h.progress.last(KEY).read, '', 'the task holds it now; no second copy stays');
  assert.match((await h.commands.assign.handler({args: ''})).text, /^T-1 already took that over/);
  assert.equal(await h.say('assign an agent'), undefined, 'said again: an ordinary message');
});

test('"continue" and over budget again: the agent gets both replies\' work, under the first request', async () => {
  const h = rig();
  await h.answer(reading(ASK, 3, 4000, 1));
  const {ctx} = await h.answer(reading('ok, continue please', 3, 4000, 4, 'Rules 1 to 6 now.'), {run: 'run-2'});
  assert.match(ctx.appendContext, /^\n\n\(ctx\)\n\[PROCURATOR BUDGET\] Your last reply on "Review the Harbor/, 'the assistant is told once that the choice was given');
  assert.match(h.told[1][0], /^That reply reached its budget \(\$0\.50; \$1\.20 on this request so far\)\. Its progress is saved: 6 reads/);
  const out = await h.say('yes, let the research agent finish it');
  assert.match(out.reply.text, /Agent: deep-research\./);
  const j = h.dw.get('T-1'), all = j.notes.map(x => x.text).join('\n');
  assert.equal(j.request, ASK); assert.deepEqual(j.hints, {agent: 'deep-research'});
  for (const n of [1, 2, 3, 4, 5, 6]) assert.ok(all.includes(`END-OF-PAGE-${n}`), 'page ' + n);
  assert.match(j.context, /\$1\.20, 20 model calls, in 2 replies/); assert.match(j.context, /Rules 1 to 6 now\./);
  // a new request does not add to the old one
  await h.answer(reading('Find me the cheapest flight from Atlanta to Miami on Friday', 1, 900, 1), {run: 'run-3'});
  assert.equal(h.progress.open(KEY).request, 'Find me the cheapest flight from Atlanta to Miami on Friday'); assert.equal(h.progress.open(KEY).rounds, 1);
});

test('a read asked for past the budget did not run: it is noted, not counted', async () => {
  const h = rig(), ms = reading(ASK, 3, 500); ms.splice(-1, 0, call('mail_imap_read', {id: 7}, 'm7'), res('mail_imap_read', 'TURN BUDGET REACHED: this reply has used 10 model calls', 'm7'));
  await h.answer(ms); assert.match(h.told[0][0], /Its progress is saved: 3 reads/);
  await h.say('assign an agent'); const text = h.dw.get('T-1').notes.map(n => n.text).join('\n');
  assert.match(text, /CALLED mail_imap_read \{"id":7\}\nRESULT of mail_imap_read: \(did not run: the reply was at its budget\)/); assert.doesNotMatch(text, /TURN BUDGET REACHED/);
});

test('a reply that is cut off at one and a half times the budget is kept too, and says so in one message', async () => {
  const h = rig();
  await h.answer(reading(ASK, 4, 3000), {calls: 13, spend: 0.06}); await h.budget.pending; await tick();
  assert.deepEqual(h.gw.filter(x => x[0] === 'chat.abort').length, 1);
  assert.equal(h.told.length, 1, 'one message, not two');
  assert.match(h.told[0][0], /^I stopped that reply after 13 model calls \(about \$0\.78\): one reply may use \$0\.50, and is stopped at \$0\.75 or 60 calls \(\/budget\)\. What was already done stays done, and nothing will be pressed twice\.\nThat reply reached its budget \(\$0\.50\)\. Its progress is saved: 4 reads/);
  assert.match((await h.commands.assign.handler({args: 'legal sonnet high'})).text, /^T-1 takes over[\s\S]*Agent: legal, on sonnet\./);
  assert.deepEqual(h.dw.get('T-1').hints, {agent: 'legal', model: 'sonnet', effort: 'high'});
});

test('health records stay in the chat: nothing is kept, and labeled text read any other way stops the hand-over', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'progress-')), h = rig({dir});
  const ms = [user('Go through all my lab results and explain the trends to me'), call('health_labs_review', {}, 'l1'), res('health_labs_review', 'A1C 9.9', 'l1'), says('Here.')];
  await h.answer(ms);
  assert.match(h.told[0][0], /^That reply reached its budget of \$0\.50\. It used your health records, which never go to a background task, so nothing was saved for an agent\. Say "continue"/);
  assert.equal(fs.existsSync(path.join(dir, 'reply-progress.json')), false); assert.equal(await h.say('assign an agent'), undefined);
  const t = rig({allowed: async text => ({allowed: !text.includes('A1C'), tainted: text.includes('A1C'), label_kinds: ['health']})});
  await t.answer([user(ASK), call('web_read', {}, 'w'), res('web_read', 'A1C 9.9', 'w'), says('x')]);
  assert.match((await t.say('assign an agent')).reply.text, /labeled health details, which never go to a background task/); assert.equal(t.dw.tasks().length, 0);
  // the check cannot run: nothing starts, the progress stays
  const d = rig({allowed: async () => { throw new Error('broker down'); }});
  await d.answer(reading(ASK, 1, 500)); assert.match((await d.say('assign an agent')).reply.text, /could not run[\s\S]*The progress is kept\./); assert.equal(d.dw.tasks().length, 0); assert.ok(d.progress.open(KEY));
});

test('no offer: a reply under budget, one PROCURATOR started, one the owner stopped, an attempt the gateway tries again', async () => {
  const h = rig();
  await h.answer(reading('MORNING BRIEF: write today\'s brief for the owner from the sources below', 2, 500)); assert.deepEqual(h.told, []);
  await h.answer(reading(ASK, 2, 500), {success: false, run: 'r2'}); assert.deepEqual(h.told, [], 'stopped by the owner: no message'); assert.ok(h.progress.open(KEY), 'but kept');
  const e = rig(), c = {...CHAT}; await e.fire('before_prompt_build', {messages: []});
  for (let i = 0; i < 10; i++) await e.fire('before_message_write', {message: {role: 'assistant', model: HAIKU, usage: {cost: {total: 0.06}, input: 1, output: 1}, content: [{type: 'toolCall', id: 'k', name: 'x', arguments: {}}]}}, c);
  e.budget.get(KEY).refused = 1;
  await e.fire('agent_end', {success: true, runId: 'run-1', messages: [user(ASK), {role: 'assistant', content: [], stopReason: 'error', errorMessage: '529 overloaded'}]}); await tick();
  assert.deepEqual(e.told, []); assert.equal(e.progress.open(KEY), null);
});

test('/assign says what is wrong and keeps the progress: nothing saved, an unknown agent, a reply running, too old', async () => {
  const h = rig();
  assert.match((await h.commands.assign.handler({args: ''})).text, /^Nothing to hand over/);
  await h.answer(reading(ASK, 1, 500));
  assert.match((await h.commands.assign.handler({args: 'plumbing'})).text, /^There is no agent called "plumbing"\./); assert.ok(h.progress.open(KEY));
  h.setBusy(true); assert.match((await h.commands.assign.handler({args: ''})).text, /^I am working on a reply right now/); h.setBusy(false);
  assert.match((await h.commands.assign.handler({args: '', senderId: '2'})).text, /not the owner/);
  assert.equal(await h.fire('before_agent_reply', {cleanedBody: 'assign an agent'}, {...CHAT, senderId: '2'}), undefined, 'somebody else\'s words');
  assert.equal(await h.fire('before_agent_reply', {cleanedBody: 'assign an agent'}, {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}), undefined);
  h.advance(FRESH_MS + 1000); assert.equal(await h.say('assign an agent'), undefined); assert.match((await h.commands.assign.handler({args: ''})).text, /^Nothing to hand over/);
  h.advance(KEEP_MS); assert.deepEqual(h.progress.list(), []);
});

test('the browser goes along only when it is still open', async () => {
  const h = rig({open: []}); await h.answer(reading(ASK, 1, 500));
  const out = await h.say('assign it'); assert.doesNotMatch(out.reply.text, /browser I had open/); assert.deepEqual(h.handed, []); assert.doesNotMatch(h.dw.get('T-1').context, /is yours now/);
});

test('which words assign, and which are ordinary messages', () => {
  const yes = {'assign an agent': [null, false], 'Assign an agent.': [null, false], 'yes, assign one': [null, false], 'assign it': [null, false], 'please assign it to the legal agent': ['legal', false],
    'assign the deep research agent': ['deep research', false], 'let an agent take over': [null, false], 'have the research agent finish it': ['research', false], 'hand it over to an agent': [null, false],
    'give it to the correspondence agent please': ['correspondence', false], 'make it a background task': [null, false], 'finish it in the background': [null, false],
    'assign an agent and only use the 2026 edition': [null, true], 'asigna un agente': [null, false], 'pásalo a un agente': [null, false], 'que lo termine un agente': [null, false], 'sí, asígnalo al agente legal': ['legal', false], 'asigna un agente de investigación': ['research', false]};
  for (const [t, want] of Object.entries(yes)) { const r = assignIntent(t); assert.ok(r, t); assert.deepEqual([r.name, r.extra], want, t); }
  for (const t of ['continue', 'yes', 'Send the listing agent my offer', 'give my insurance agent a call', 'What does the travel agent charge?', 'how do I assign an agent?', 'do not assign an agent', "don't hand it to an agent",
    'Email the real estate agent about the closing date', 'who is my agent at State Farm', 'assign the seats for Friday', 'Book an appointment with the passport agent', 'let me know when the agent answers', '']) assert.equal(assignIntent(t), null, t);
  assert.deepEqual(parseAssign('research sonnet', MODELS), {name: 'research', model: 'sonnet', effort: null}); assert.deepEqual(parseAssign('the legal agent on opus high', MODELS), {name: 'legal', model: 'opus', effort: 'high'});
  assert.deepEqual(parseAssign('', MODELS), {name: null, model: null, effort: null}); assert.deepEqual(parseAssign('phone call', MODELS).name, 'phone call');
  for (const t of ['continue', 'Continue.', 'ok go on', 'yes, continue please', 'sigue', 'continúa']) assert.ok(GO_ON.test(t), t);
  for (const t of [ASK, 'Continue the letter to Hale and add the paragraph about the refund, then send me the whole draft to review']) assert.ok(!GO_ON.test(t), t);
});

test('a task that goes on with a reply\'s work may spend the owner\'s limit for one task, and is not asked about twice', async () => {
  for (const [origin, budget, own, want] of [['assign', 12.5, undefined, 2], ['takeover', 12.5, undefined, 2], ['assign', 1.2, undefined, 1.2], ['assign', 6, 6, 6]]) {
    const job = {id: 'T-1', kind: 'job', origin, setup: {budget_usd: budget, reasons: {}, owner: own ? {budget: own} : {}}}, saved = [];
    const side = new HeavySide({dw: {get: () => job, save: j => saved.push(j)}, call: async a => { assert.equal(a, 'heavy_status'); return {settings: {usd: 2}}; }});
    assert.equal(await side.gate(job), false); assert.equal(job.setup.budget_usd, want, origin + budget); assert.equal(job.heavy.decided, 'light'); assert.equal(saved.length, 1);
    if (want === 2) assert.match(job.setup.reasons.budget, /^\$2\.00: your limit for one task/);
  }
});

test('on Haiku the reading limit stays under the size at which it costs five times as much', () => {
  const b = new TurnBudget(null);
  const gate = Math.floor((READ.cap - READ.reserve) * READ.share);
  assert.equal(b.limitTokens(KEY), gate); assert.ok(gate > 100000, 'the gateway\'s own limit alone is over it');
  b.chatModel = () => HAIKU; assert.equal(b.limitTokens(KEY), 95000);
  b.add(KEY, {input: 1, output: 1}, 'claude-haiku-5-5'); b.chatModel = null; assert.equal(b.limitTokens(KEY), 95000, 'the model that answered last, as the gateway names it');
  b.add(KEY, {input: 1, output: 1}, 'anthropic/claude-sonnet-5-6'); assert.equal(b.limitTokens(KEY), gate);
});

// ---- the review of Dec 26
test('R1: a step of the mail or voice plugin, or of a connected server, that is under way is seen: the reply is not taken over', async () => {
  const hooks = {}; const api = {on: (n, fn) => { (hooks[n] ||= []).push(fn); }, registerTool: () => { }};
  let t = 0; const tk = new Takeover(null, {now: () => t, relate: async () => ({relation: 'new', by: 'm', reason: 'x'}), gateway: async () => ({}), dw: {loaded: true}}); tk.set({on: true});
  registerTakeover(api, {tk});
  const fire = (n, e, c = CHAT) => { for (const f of hooks[n]) assert.equal(f(e, c), undefined, n + ' answers nothing and does not wait'); };
  const msg = () => tk.onMessage({content: 'What time does the pharmacy close tonight?'}, {sessionKey: KEY});
  for (const name of ['calendar_create_event', 'mail_create_draft', 'sms_send', 'phone_call_me', 'google__docs_create_document', 'gmail_send']) {
    tk.runs.clear(); tk.begin(KEY, 'run-1', ASK); t += 60000;
    fire('before_tool_call', {toolName: name, toolCallId: 'c1', params: {}});
    const d = await msg(); assert.equal(d.kind, 'guarded', name); assert.match(d.why, new RegExp('in flight: ' + name));
    fire('after_tool_call', {toolName: name, toolCallId: 'c1'}); assert.deepEqual(tk.runs.get(KEY).open, []);
  }
  // reads of any plugin count as work and hold nothing up; another session's tools count nowhere; a broken event does not throw (that would block the tool)
  tk.runs.clear(); tk.begin(KEY, 'run-1', ASK);
  for (let i = 0; i < 3; i++) { fire('before_tool_call', {toolName: 'mail_imap_read', toolCallId: 'm' + i}); fire('after_tool_call', {toolName: 'mail_imap_read', toolCallId: 'm' + i}); }
  fire('before_tool_call', {toolName: 'mail_imap_read', toolCallId: 'z'}, {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}); fire('before_tool_call', null); fire('before_tool_call', {}, null); fire('after_tool_call', undefined, undefined);
  assert.equal(tk.runs.get(KEY).steps, 3);
  for (const n of ['mail_imap_read', 'web_read', 'web_browser_snapshot', 'calendar_events', 'drive_get', 'memory_search', 'library_read']) assert.ok(!WRITES.test(n), n);
});
test('R1: the wrapper and the hook see the same call once', async () => {
  const hooks = {}, tools = new Map(); const api = {on: (n, fn) => { (hooks[n] ||= []).push(fn); }, registerTool: (x, o) => tools.set(o.name, x)};
  const tk = new Takeover(null, {}); withTakeover(api, tk).registerTool(() => ({name: 'web_read', async execute() { return {content: []}; }}), {name: 'web_read'}); registerTakeover(api, {tk});
  tk.begin(KEY, 'run-1', ASK); hooks.before_tool_call[0]({toolName: 'web_read', toolCallId: 'c1'}, CHAT); await tools.get('web_read')(CHAT).execute('c1', {}); hooks.after_tool_call[0]({toolName: 'web_read', toolCallId: 'c1'}, CHAT);
  assert.deepEqual([tk.runs.get(KEY).steps, tk.runs.get(KEY).open], [1, []]);
});
test('R4: "para" is a stop only as an order; so are "end" and "drop"', () => {
  for (const t of ['para la tarea', 'Para eso', 'párala no: para T-12', 'pararlo', 'para ya', 'stop it', 'cancel T-12', 'drop it', 'end the task', 'never mind', 'olvídalo', 'cancélalo', 'quit that', 'detenlo']) assert.ok(STOP_ASK.test(t), t);
  for (const t of ['Busca vuelos para Miami', 'Resume esto para mañana', 'Send it by the end of the week', 'What is the drop in revenue?', 'Add the dates too', 'para la reunión del lunes']) assert.ok(!STOP_ASK.test(t), t);
});
test('R5: a change is marked as picked up only by a result that carried it', async () => {
  let reg, asked = 0; const api = withSteer({registerTool: x => { reg = x; }}, () => ({steerFor: () => { asked++; return ' CHANGE'; }}));
  const run = async out => { api.registerTool(() => ({name: 'x', execute: async () => out})); return reg({sessionKey: 'agent:main:deepwork-7-l1'}).execute('1', {}); };
  assert.deepEqual(await run({text: 'plain'}), {text: 'plain'}); assert.equal(await run('words'), 'words'); assert.equal(asked, 0);
  assert.deepEqual((await run({content: [{type: 'text', text: 'a'}]})).content.map(c => c.text), ['a', ' CHANGE']); assert.equal(asked, 1);
});
test('R8: a long reading goes to the task whole, in notes that a session can read one at a time', () => {
  const ev = {messages: reading(ASK, 6, 23000)}, read = gathered(ev), notes = noteChunks(read, 'Read');
  assert.ok(read.length > 138000 && notes.length >= 10); assert.ok(notes.every(n => n.text.length <= NOTE_CHUNK + 60)); assert.match(notes[1].heading, /^Read, 2 of \d+$/);
  const all = notes.map(n => n.text).join('\n'); for (let n = 1; n <= 6; n++) assert.ok(all.includes('END-OF-PAGE-' + n));
  assert.deepEqual(noteChunks('', 'x'), []); assert.deepEqual(noteChunks('CALLED a {}\nRESULT of a: b', 'One'), [{heading: 'One', text: 'CALLED a {}\nRESULT of a: b'}]);
  assert.match(ASSIGN_CONTEXT({tools: {reads: 1}, usd: 0.5, calls: 1, rounds: 1, browsers: [], reply: ''}), /\$0\.50, 1 model call\)/);
});
