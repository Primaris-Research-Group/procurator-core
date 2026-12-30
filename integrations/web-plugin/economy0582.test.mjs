// 0.58.2 (Dec 16, both consoles read at 6 PM): guardrails on the owner's chat (economy.mjs) and the chat's browser steps handed to the
// routine-step worker (tasks.mjs handToWorker). Server side: integrations/web/test_0582_handoff.py.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {TurnBudget, withTurnBudget, registerEconomy, turnRecord, ownerWords, SOFT_TEXT, STOP_TEXT, DEFAULTS, EXEMPT, HARD_SHARE} from './economy.mjs';
import {registerTasks, SPEED, CHAT_STEPS, CHAT_STEP_ALLOWANCE} from './tasks.mjs';
import {REPORT_GUIDE} from './activity.mjs';

const CHAT = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 'chat-1', accountId: 'default'};
const TERRA = 'openai/gpt-6.1-terra';
const call57k = {input: 1000, cacheRead: 50000, cacheWrite: 6000, output: 150};   // a typical call of the chat on Dec 16
// What the gateway hands before_message_write for an answer that asks for a tool (0.59.11; llm_output comes once, after the whole reply).
const wrote = (usage, model = TERRA, more = {}) => ({message: {role: 'assistant', model, usage, stopReason: 'toolUse', content: [{type: 'toolCall', id: 'c', name: 'web_task_step', arguments: {}}], ...more}});
const tick = (ms = 10) => new Promise(r => setTimeout(r, ms));

// A plugin api that keeps hooks, commands and tool factories.
function fakeApi() {
  const hooks = {}, commands = {}, tools = new Map();
  return {hooks, commands, tools, on: (n, fn) => { (hooks[n] ||= []).push(fn); }, registerCommand: c => { commands[c.name] = c; },
    registerTool: (t, o) => tools.set(o?.name || t.name || 'x', t), fire: async (n, e, c) => { for (const f of hooks[n] || []) await f(e, c); }};
}

test('the budget counts the model calls and cost of one chat turn and says soft, then hard', () => {
  let now = 1e9;
  const b = new TurnBudget(null, {now: () => now});
  assert.deepEqual(b.settings(), {...DEFAULTS});
  b.begin(CHAT.sessionKey);
  assert.deepEqual([DEFAULTS.usd, DEFAULTS.soft, DEFAULTS.hard, HARD_SHARE], [0.5, 40, 60, 1.5]);      // 0.59.11 (owner, Dec 27): 50 cents a reply
  for (let i = 0; i < 39; i++) b.add(CHAT.sessionKey, call57k, TERRA, 'run-1');
  assert.equal(b.state(CHAT.sessionKey), null);
  const t = b.get(CHAT.sessionKey);
  assert.equal(t.calls, 39); assert.equal(t.runId, 'run-1');
  // about 0.86 cents a call at Terra's list prices with OpenAI's cache multipliers (5% read, 125% write)
  assert.ok(Math.abs(t.usd / 39 - 0.0099) < 0.002, String(t.usd / 39));
  b.add(CHAT.sessionKey, call57k, TERRA); assert.equal(b.state(CHAT.sessionKey), 'soft');
  for (let i = 0; i < 20; i++) b.add(CHAT.sessionKey, call57k, TERRA);
  assert.equal(b.state(CHAT.sessionKey), 'hard');
  b.end(CHAT.sessionKey); assert.equal(b.state(CHAT.sessionKey), null);
  // money alone: the tools stop at the whole budget (until 0.59.10 at half of it), the reply is cut off at one and a half times
  b.add(CHAT.sessionKey, {input: 10, output: 10, cost: {total: 0.49}}, 'x'); assert.equal(b.state(CHAT.sessionKey), null);
  b.add(CHAT.sessionKey, {input: 10, output: 10, cost: {total: 0.02}}, 'x'); assert.equal(b.state(CHAT.sessionKey), 'soft');
  b.add(CHAT.sessionKey, {input: 10, output: 10, cost: {total: 0.25}}, 'x'); assert.equal(b.state(CHAT.sessionKey), 'hard');
  // a turn whose end was never reported is stale after 35 minutes
  now += 36 * 60000; assert.equal(b.state(CHAT.sessionKey), null); b.add(CHAT.sessionKey, call57k, TERRA); assert.equal(b.get(CHAT.sessionKey).calls, 1);
  // off
  b.set({on: false}); for (let i = 0; i < 80; i++) b.add(CHAT.sessionKey, call57k, TERRA); assert.equal(b.state(CHAT.sessionKey), null);
});

test('settings are kept in a file, checked, and hard is always above soft', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'budget-'));
  const b = new TurnBudget(dir);
  assert.deepEqual(b.set({soft: 8, hard: 16}), {on: true, soft: 8, hard: 16, usd: 0.5, read: true});
  assert.deepEqual(new TurnBudget(dir).settings(), {on: true, soft: 8, hard: 16, usd: 0.5, read: true}, 'read back after a restart');
  assert.equal(b.set({hard: 5}).hard, 9, 'hard is lifted above soft');
  assert.deepEqual(b.set({soft: 1, usd: 99, on: 'yes'}), {on: true, soft: 8, hard: 9, usd: 0.5, read: true}, 'bad values are ignored');
  fs.writeFileSync(path.join(dir, 'turn-budget.json'), 'not json');
  assert.deepEqual(new TurnBudget(dir).settings(), {...DEFAULTS}, 'a broken file gives the defaults');
  // 0.59.11: a file of 0.58.2 to 0.59.10, where usd meant twice what the tools may spend: its numbers are left, its switches count
  fs.writeFileSync(path.join(dir, 'turn-budget.json'), JSON.stringify({on: true, soft: 12, hard: 24, usd: 0.6, read: false}));
  assert.deepEqual(new TurnBudget(dir).settings(), {...DEFAULTS, read: false});
  new TurnBudget(dir).set({usd: 0.8}); assert.deepEqual(new TurnBudget(dir).settings(), {...DEFAULTS, usd: 0.8, read: false}, 'what the owner sets from now on stays');
});

test('over the soft limit every chat tool refuses, except handing work on; other sessions are never limited', async () => {
  const b = new TurnBudget(null), api = fakeApi(), ran = [];
  const wrapped = withTurnBudget(api, b);
  for (const name of ['web_task_step', 'web_browser_snapshot', 'activity_report', 'work_start', 'web_task_review'])
    wrapped.registerTool(ctx => ({name, async execute() { ran.push([name, ctx.sessionKey]); return {content: [{type: 'text', text: 'ok'}]}; }}), {name});
  const run = (name, ctx = CHAT) => api.tools.get(name)(ctx).execute('t', {});
  assert.equal((await run('web_task_step')).content[0].text, 'ok');
  b.begin(CHAT.sessionKey); for (let i = 0; i < 40; i++) b.add(CHAT.sessionKey, call57k, TERRA);
  for (const name of ['web_task_step', 'web_browser_snapshot', 'activity_report']) {
    const out = await run(name);
    assert.equal(out.isError, true); assert.match(out.content[0].text, /^TURN BUDGET REACHED: this reply has used 40 model calls \(about \$0\.[34]\d\); its budget is \$0\.50 \(or 40 model calls\)/);
    assert.match(out.content[0].text, /End the turn now/);
  }
  assert.equal((await run('work_start')).content[0].text, 'ok'); assert.equal((await run('web_task_review')).content[0].text, 'ok');
  for (const key of ['agent:main:webtask-27605a5c67364070', 'agent:main:deepwork-T-12-1', 'agent:main:mission-x', 'agent:main:webbench-c1', 'agent:phone:1'])
    assert.equal((await run('web_task_step', {...CHAT, sessionKey: key})).content[0].text, 'ok', key);
  assert.equal(ran.filter(r => r[1] === CHAT.sessionKey).map(r => r[0]).join(','), 'web_task_step,work_start,web_task_review');
  assert.equal(b.refused, 3); assert.ok(EXEMPT.has('work_start'));
});

test('at the hard limit the turn is stopped once, the owner is told once, and the next turn starts fresh', async () => {
  const b = new TurnBudget(null), api = fakeApi(), gw = [], told = [];
  registerEconomy(api, {budget: b, call: async () => ({}), gateway: async (m, p) => { gw.push([m, p]); return {}; }, notify: async (m, k) => { told.push([m, k]); }});
  const ctx = {...CHAT, runId: 'run-7'};
  await api.fire('before_prompt_build', {}, ctx);
  for (let i = 0; i < 66; i++) await api.fire('before_message_write', wrote(call57k), {agentId: 'main', sessionKey: CHAT.sessionKey});
  await b.pending;
  assert.deepEqual(gw, [['chat.abort', {sessionKey: 'agent:main:main', runId: 'run-7'}]]);
  assert.equal(told.length, 1); assert.equal(told[0][1], 'turn-budget-stop:run-7:60');
  assert.match(told[0][0], /^I stopped that reply after 60 model calls \(about \$0\.\d\d\): one reply may use \$0\.50, and is stopped at \$0\.75 or 60 calls \(\/budget\)\. What was already done stays done, and nothing will be pressed twice\. Say "continue" to go on\.$/);
  assert.equal(b.stopped, 1);
  await api.fire('agent_end', {success: false, messages: []}, ctx);
  assert.equal(b.get(CHAT.sessionKey), null, 'the turn ended');
  // the gateway's own report of the whole reply comes after its end: it counts nothing twice and starts no turn
  await api.fire('llm_output', {usage: {...call57k, cost: {total: 0.9}}, model: TERRA, runId: 'run-7'}, ctx); assert.equal(b.get(CHAT.sessionKey), null); assert.equal(told.length, 1);
  await api.fire('before_message_write', wrote(call57k), ctx); assert.equal(b.get(CHAT.sessionKey).calls, 1);
  // a background task's calls do not count for the chat
  await api.fire('before_message_write', wrote(call57k), {agentId: 'main', sessionKey: 'agent:main:deepwork-T-1-1'});
  assert.equal(b.get('agent:main:deepwork-T-1-1'), null);
});

test('0.59.11: counted as the gateway reports it: answers one by one, its own copies and errors not, a finished answer is never cut off, another run starts at zero', async () => {
  const b = new TurnBudget(null), api = fakeApi(), gw = [];
  registerEconomy(api, {budget: b, call: async () => ({}), gateway: async (m, p) => { gw.push(p); return {}; }, notify: async () => { }});
  const key = CHAT.sessionKey, w = async (cost, more) => { for (const f of api.hooks.before_message_write) assert.equal(f(wrote({input: 5000, output: 100, cost: {total: cost}}, 'anthropic/claude-haiku-5-5', more), CHAT), undefined, 'the message is written as it is, at once'); };
  await api.fire('before_prompt_build', {}, {...CHAT, runId: 'r1'});
  await w(0.2); await w(0, {provider: 'openclaw', model: 'delivery-mirror'}); await w(0, {usage: {input: 0, output: 0}, stopReason: 'error'}); await w(0, {role: 'toolResult'});
  assert.deepEqual([b.get(key).calls, b.get(key).usd, b.get(key).runId], [1, 0.2, 'r1']);
  assert.equal(b.usedTokens(key), 5100, 'and the reading limit has the provider\'s own count after every answer, not after the reply');
  await w(0.32); assert.equal(b.state(key), 'soft');
  // over the budget a tool of any plugin or connected server is refused, except the ones that hand work on
  const ask = async (name, ctx = CHAT) => { let out; for (const f of api.hooks.before_tool_call || []) { const r = f({toolName: name, toolCallId: 'c1', params: {}}, ctx); if (r) out = r; } return out; };
  for (const name of ['mail_imap_read', 'calendar_create_event', 'google__docs_get', 'web_read']) { const r = await ask(name); assert.equal(r.block, true, name); assert.match(r.blockReason, /^TURN BUDGET REACHED/); }
  for (const name of ['work_start', 'work_status', 'web_task_review', '']) assert.equal(await ask(name), undefined, name);
  assert.equal(await ask('mail_imap_read', {agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}), undefined, 'a task has its own budget'); assert.equal(await ask('phone_call_me', {agentId: 'phone', sessionKey: 'agent:phone:1'}), undefined);
  for (const f of api.hooks.before_tool_call) { f(null, null); f({}, undefined); }
  assert.equal(b.get(key).refused, 4);
  await w(0.4, {stopReason: 'stop', content: [{type: 'text', text: 'Here is what I have.'}]}); assert.equal(b.state(key), 'hard'); assert.equal(b.get(key).stopped, false); assert.deepEqual(gw, [], 'the write-up may cost more: it is over');
  await w(0.1); await b.pending; assert.deepEqual(gw, [{sessionKey: key, runId: 'r1'}]);
  await api.fire('before_prompt_build', {}, {...CHAT, runId: 'r2'}); assert.deepEqual([b.get(key).calls, b.get(key).usd, b.get(key).runId], [0, 0, 'r2'], 'an end that was never reported does not weigh on the next reply');
  await w(0.1); await api.fire('before_prompt_build', {}, {...CHAT, runId: 'r2'}); assert.equal(b.get(key).calls, 1, 'the same run, prompted again: it goes on');
});

test('/budget shows and sets the limits', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'budget-')), b = new TurnBudget(dir), api = fakeApi();
  registerEconomy(api, {budget: b});
  const say = async a => (await api.commands.budget.handler({args: a})).text;
  assert.match(await say(''), /^Limits on one reply of your chat: ON\.\n• At \$0\.50 \(or 40 model calls, against loops\) its tools stop[\s\S]*"assign an agent"[\s\S]*still running at \$0\.75 \(or 60 calls\) is stopped/);
  assert.match(await say('turn 8 20'), /or 8 model calls[\s\S]*or 20 calls/);
  assert.match(await say('usd 1'), /At \$1\.00 [\s\S]*at \$1\.50 /);
  assert.match(await say('off'), /^Limits on one reply of your chat: OFF/);
  assert.match(await say('on'), /: ON/);
  assert.match(await say('turn x'), /^Use \/budget turn SOFT HARD/); assert.match(await say('usd 500'), /^Use \/budget usd AMOUNT/); assert.match(await say('blah'), /^Use \/budget/);
  assert.deepEqual(new TurnBudget(dir).settings(), {on: true, soft: 8, hard: 20, usd: 1, read: true});
});

// ---- the activity record of a chat turn, written in code
const turn = (userText, steps, reply) => ({messages: [
  {role: 'user', content: 'earlier'}, {role: 'assistant', content: [{type: 'text', text: 'earlier reply'}]},
  {role: 'user', content: [{type: 'text', text: userText}]},
  ...steps.flatMap(([name, args]) => [{role: 'assistant', content: [{type: 'toolCall', name, arguments: args}]}, {role: 'toolResult', content: [{type: 'tool_result', content: 'ok'}]}]),
  {role: 'assistant', content: [{type: 'text', text: reply}]}]});

test('a chat turn that acted gets its activity record in code; one that only read, or reported itself, does not', async () => {
  const ev = turn('Conversation info (data): {"chat":"x"}\nCan you update my jobs-site profile picture with this one', [['web_task_prepare', {request_id: 'jobs-photo-1', session_id: '2d9f504451a947f3'}], ['web_task_review', {id: 'fb28ee4e1fba4c9a'}]],
    'The photo is ready, and the task review card is in your chat.');
  const rec = turnRecord(ev, 'run:abc/123');
  assert.equal(rec.request_id, 'auto-runabc123'); assert.equal(rec.kind, 'report'); assert.equal(rec.status, 'recorded');
  assert.equal(rec.title, 'Asked: Can you update my jobs-site profile picture with this one');
  assert.match(rec.details, /^Asked: Can you update my jobs-site profile picture with this one\nDone with: web_task_prepare, web_task_review \(3 model calls\)\nReply: The photo is ready/);
  assert.deepEqual(rec.refs, ['2d9f504451a947f3', 'fb28ee4e1fba4c9a']);
  assert.equal(turnRecord(turn('what is open?', [['web_browser_status', {}], ['memory_search', {q: 'x'}]], 'Nothing.')), null, 'reading only');
  assert.equal(turnRecord(turn('book it', [['web_task_step', {id: 'a'.repeat(16)}], ['activity_report', {request_id: 'x'}]], 'Booked.')), null, 'it reported itself');
  assert.equal(turnRecord({messages: []}), null);
  assert.match(turnRecord(turn('do it', [['work_start', {title: 'T'}]], 'NO_REPLY')).details, /Reply: \(no new message to the owner\)/);
  assert.equal(ownerWords('Conversation context (selected): a\n[Wed 2026-12-16 18:28 EST] hello\nclick save'), 'click save');
  // the hook writes it through the broker, for the owner's chat only
  const api = fakeApi(), calls = [];
  registerEconomy(api, {budget: new TurnBudget(null), call: async (a, args) => { calls.push([a, args]); return {saved: true}; }});
  await api.fire('agent_end', ev, {...CHAT, runId: 'r1'});
  await api.fire('agent_end', ev, {agentId: 'main', sessionKey: 'agent:main:deepwork-T-1-1'});
  assert.equal(calls.length, 1); assert.equal(calls[0][0], 'activity_report'); assert.equal(calls[0][1].request_id, 'auto-r1');
  assert.match(REPORT_GUIDE, /Do NOT spend a call on activity_report after a task/);
});

// ---- the chat's third step on an errand goes to the worker
function taskRig(answers, {runner} = {}) {
  const calls = [], tools = new Map();
  const call = async (action, args, privileged) => { calls.push([action, args, privileged]); const a = answers[action]; return typeof a === 'function' ? a(args) : a ?? {}; };
  const api = {registerTool: (factory, opts) => tools.set(opts.name, factory), registerCommand() { },
    runtime: {system: {enqueueSystemEvent: () => true, requestHeartbeat() { }}, agent: {session: {getSessionEntryAsync: async () => ({sessionId: CHAT.sessionId})}}}};
  registerTasks(api, call, () => { });
  const started = [];
  SPEED.runner = runner === undefined ? async x => { started.push(x); await x.save('accepted'); return {queued: true, status: 'accepted', lane: 'worker:claude-haiku-5-5'}; } : runner;
  SPEED.chat = null; SPEED.notify = null;
  const step = async (id, ctx = CHAT) => JSON.parse((await tools.get('web_task_step')(ctx).execute('t', {id, request_id: 'r-' + Math.random(), steps: [{kind: 'click', ref: 'e1'}]})).content[0].text);
  return {calls, started, step, of: a => calls.filter(c => c[0] === a)};
}
const ID = '4b2df8d2468f407b';
const LANE = {id: ID, worker: true, cheap_model: 'haiku', steps_used: 7, max_steps: 60, mode: 'autonomous', browser_session: 'b'.repeat(16)};

test('the chat takes two steps of an errand; its third goes to the worker and is not taken', async () => {
  CHAT_STEPS.clear();
  const h = taskRig({task_step: {id: ID, status: 'completed'}, task_lane: LANE, task_handoff: {claimed: true, event_id: 'handoff:' + ID + ':1', n: 1}});
  assert.equal(CHAT_STEP_ALLOWANCE, 2);
  assert.equal((await h.step(ID)).status, 'completed'); assert.equal((await h.step(ID)).status, 'completed');
  const third = await h.step(ID);
  assert.equal(third.status, 'worker_has_task'); assert.equal(third.step_not_taken, true); assert.equal(third.worker, 'worker:claude-haiku-5-5');
  assert.match(third.next, /routine-step worker \(claude-haiku-5-5\) has task 4b2df8d2468f407b now[\s\S]*Do NOT call web_task_step/);
  assert.equal(h.of('task_step').length, 2, 'the third step was not sent to the broker');
  const ho = h.of('task_handoff')[0];
  assert.deepEqual(ho[1], {id: ID, context: CHAT, why: 'the chat took 2 steps'}); assert.equal(ho[2], true, 'owner socket');
  assert.equal(h.started.length, 1); assert.equal(h.started[0].event_id, 'handoff:' + ID + ':1'); assert.deepEqual(h.started[0].lane, LANE);
  assert.deepEqual(h.of('task_resume_receipt').map(c => [c[1].event_id, c[1].status]), [['handoff:' + ID + ':1', 'accepted']]);
  assert.equal(CHAT_STEPS.get(ID), 0, 'the chat starts counting again after the worker');
});

test('when the server says no, or the worker cannot start, the chat\'s step runs as before', async () => {
  CHAT_STEPS.clear();
  let h = taskRig({task_step: {id: ID, status: 'completed'}, task_lane: LANE, task_handoff: {claimed: false, why: 'handed to the worker 2 times already'}});
  for (let i = 0; i < 4; i++) assert.equal((await h.step(ID)).status, 'completed');
  assert.equal(h.of('task_step').length, 4); assert.equal(h.started.length, 0);
  CHAT_STEPS.clear();
  h = taskRig({task_step: {id: ID, status: 'completed'}, task_lane: {...LANE, worker: false}});
  for (let i = 0; i < 3; i++) await h.step(ID);
  assert.equal(h.of('task_handoff').length, 0, 'exact tasks and escalated ones stay with the chat');
  CHAT_STEPS.clear();
  h = taskRig({task_step: {id: ID, status: 'completed'}, task_lane: LANE, task_handoff: {claimed: true, event_id: 'handoff:' + ID + ':1'}}, {runner: async () => { throw new Error('down'); }});
  for (let i = 0; i < 3; i++) assert.equal((await h.step(ID)).status, 'completed');
  assert.deepEqual(h.of('task_resume_receipt').map(c => c[1].status), ['failed'], 'the claim is closed, so /webcontinue is free');
  // the worker's own steps and a background task's are never counted or handed over
  CHAT_STEPS.clear();
  h = taskRig({task_step: {id: ID, status: 'completed'}, task_lane: LANE, task_handoff: {claimed: true, event_id: 'handoff:x:1'}});
  for (const key of ['agent:main:webtask-' + ID, 'agent:main:deepwork-T-1-1']) for (let i = 0; i < 3; i++) await h.step(ID, {...CHAT, sessionKey: key});
  assert.equal(h.of('task_handoff').length, 0); assert.equal(CHAT_STEPS.size, 0);
  SPEED.runner = null;
});

test('0.59.22: what a request carries and what a reply used go to the log as sizes and names, never as text', async () => {
  const {promptWeight, toolsUsed} = await import('./economy.mjs');
  const w = promptWeight({systemPrompt: '# Identity\nYou are the assistant.\n## Runtime\n' + 'x'.repeat(500) + '\n\nOWNER PREFERENCES: he told you these. ' + 'y'.repeat(300), tools: [{name: 'web_task_prepare', description: 'd'.repeat(900), parameters: {type: 'object'}}, {name: 'tool_search', description: 'short'}]});
  assert.match(w, /^system \d+ chars \[\d+ ## Runtime \| \d+ OWNER PREFERENCES: he told y \| \d+ # Identity\]; tools 2 \/ \d+ chars \[web_task_prepare \d+, tool_search \d+\]$/);
  assert.equal(promptWeight({}), '');
  const used = toolsUsed({messages: [{role: 'user', content: 'earlier'}, {role: 'assistant', content: [{type: 'toolCall', name: 'old_tool'}]}, {role: 'user', content: 'my secret question'},
    {role: 'assistant', content: [{type: 'toolCall', name: 'web_read', arguments: {url: 'https://private.example'}}, {type: 'toolCall', name: 'web_read'}]}, {role: 'toolResult', content: [{type: 'text', text: 'private page'}]}, {role: 'assistant', content: [{type: 'toolCall', name: 'mail_search'}]}]});
  assert.equal(used, 'web_read×2, mail_search'); assert.doesNotMatch(used + w, /secret|private/);
});
