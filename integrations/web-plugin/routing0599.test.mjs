// 0.59.9 (owner, Dec 26): "the main assistant does all tasks unless specifically requested by the user". Plugin side: the same
// sentences as the broker (fixtures/routing0599.json), what the chat is told, and the chat's own work_start, which runs only on
// the owner's word. Broker side: integrations/web/test_routing_0599.py.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {registerQuality, taskAsked, previousOwnerText, SELF_NOTE, ACCEPT_NOTE, TASK_ASK, NOT_TASK} from './quality.mjs';
import {DeepWork, TurnClock, registerDeepWork, memoryStore, GUIDANCE, NUDGE, START_REFUSED} from './deepwork.mjs';
import {SOFT_TEXT, DEFAULTS} from './economy.mjs';

const FIX = JSON.parse(fs.readFileSync(new URL('./fixtures/routing0599.json', import.meta.url), 'utf8'));
const MANUAL = FIX.not_asks[0];
const CHAT = {agentId: 'main', sessionKey: 'agent:main:telegram:1'};
const OFFER = 'I read the first three sections; the rest is long. Want me to finish it as a background task?';

// The plugin with a real work engine whose sessions never end, and a broker that answers as the given routing mode does.
function plugin({policy = 'ask', decide = null} = {}) {
  const tools = [], commands = {}, hooks = {}, routed = [], sent = [];
  let clockNow = Date.now();      // work_start compares the routed task's time with the real clock
  const gateway = async method => method === 'agent' ? {runId: 'r', status: 'accepted'} : method === 'agent.wait' ? new Promise(() => { }) : {ok: true};
  const dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'routing0599-')), {store: memoryStore(), gateway, notify: async m => { sent.push(m); },
    check: async () => ({tainted: false, allowed: true, label_kinds: []})});
  const api = {registerTool: (t, o) => tools.push([t, o]), registerCommand: c => { commands[c.name] = c; }, on: (name, fn) => { (hooks[name] ||= []).push(fn); }};
  const call = async (action, args) => {
    if (action === 'answer_route') {
      routed.push(args);
      if (decide) return decide(args);
      if (policy !== 'ask') return {mode: 'task', by: 'model', policy, title: 'Harbor manual', reason: 'a document, 2 sources'};
      if (NOT_TASK.test(args.text)) return {mode: 'chat', by: 'owner', policy, reason: 'you asked me to do it myself, here', self: true};
      if (taskAsked(args.text)) return {mode: 'task', by: 'owner', policy, asked: true, short_ask: args.text.length < 60, title: 'Task', reason: 'you asked for a background task'};
      if (taskAsked(args.text, args.last_reply)) return {mode: 'chat', by: 'owner', policy, reason: 'you accepted the offer of a background task', task_ok: true};
      return {mode: 'chat', by: 'rule', policy, reason: 'the main assistant does the work; a background task starts when you ask for one'};
    }
    if (action === 'routing_get') return {mode: policy, counts: {task: 1, chat: 4}, recent: []};
    if (action === 'routing_set') { policy = args.mode; return {mode: policy}; }
    return {ok: true};
  };
  const clock = new TurnClock(() => clockNow);
  registerDeepWork(api, {dw, clock, ownerContext: () => { }});
  registerQuality(api, {dw, clock, call, ownerContext: () => ({}), now: () => clockNow});
  const say = async (text, messages = [{role: 'user', content: text}]) => { let out; for (const f of hooks.before_prompt_build) { const r = await f({prompt: text, messages}, CHAT); if (r?.appendContext && /PROCURATOR ROUTING|PROCURATOR MATTER/.test(r.appendContext)) out = r; } return out; };
  const endTurn = async () => { for (const f of hooks.agent_end || []) await f({success: true, messages: []}, CHAT); };
  const start = async (args = {title: 'Harbor manual', request: MANUAL}) => {
    const t = tools.find(([, o]) => o?.name === 'work_start')[0](CHAT);
    const r = await t.execute('id', args);
    return {isError: !!r.isError, ...JSON.parse(r.content[0].text)};
  };
  const run = async (name, args) => (await commands[name].handler({args})).text;
  return {dw, say, endTurn, start, run, routed, sent, tick: ms => { clockNow += ms; }};
}

test('both sides read the shared sentences the same way', () => {
  for (const t of FIX.asks) assert.equal(taskAsked(t), true, t);
  for (const t of FIX.not_asks) assert.equal(taskAsked(t), false, t);
  for (const t of FIX.refusals) { assert.equal(NOT_TASK.test(t), true, t); assert.equal(taskAsked(t), false, t); }
  assert.equal(taskAsked('yes', OFFER), true); assert.equal(taskAsked('yes', 'Done. Anything else?'), false);
  assert.equal(taskAsked('yes please, but do it yourself, not as a task', OFFER), false);
  assert.equal(TASK_ASK.test('What tasks are running in the background?'), false);
});

test('Dec 26, replayed: the manual request stays with the chat, nothing is started, and the chat cannot start a task on its own', async () => {
  const p = plugin();
  await p.dw.load();
  assert.equal(await p.say(MANUAL), undefined, 'the chat gets no routing note: it simply does the work');
  assert.equal(p.dw.jobs().length, 0);
  const r = await p.start();
  assert.equal(r.isError, true); assert.equal(r.started, false); assert.equal(r.note, START_REFUSED);
  assert.equal(p.dw.jobs().length, 0); assert.equal(p.dw.refusedStarts, 1);
  await p.endTurn();
  // "This is not a heavy research task ... Use terra 6.1": until 0.59.8 the model's name alone started T-160.
  assert.match((await p.say(FIX.not_asks[1])).appendContext, /do this yourself/);
  assert.equal(p.dw.jobs().length, 0);
  await p.endTurn();
  // "Can you do the review yourself and not assign it as a background task?": read as a request for a task until 0.59.8.
  const note = await p.say(FIX.not_asks[2]);
  assert.ok(note.appendContext.includes(SELF_NOTE));
  assert.equal((await p.start()).started, false);
  assert.equal(p.dw.jobs().length, 0);
});

test('the owner asks for a background task: the harness starts it once, and the line no longer claims it is running', async () => {
  const p = plugin();
  await p.dw.load();
  const out = await p.say(FIX.asks[0]);
  assert.match(out.appendContext, /\[PROCURATOR ROUTING\] This request was handed to background task T-1 \(you asked for a background task\)/);
  assert.match(out.appendContext, /Do not say it is running, working or in progress/);
  assert.match(out.appendContext, /If the task needs a decision from the owner before it runs \(a cost choice for heavy research/);
  assert.doesNotMatch(out.appendContext, /here:/, 'the hint is for "auto" routing');
  const j = p.dw.get('T-1');
  assert.equal(j.request, FIX.asks[0]); assert.equal(j.origin, 'routed');
  assert.equal(j.route, 'you asked for a background task');
  const again = await p.start();                                     // the chat calls work_start anyway: no second task
  assert.equal(again.duplicate, true); assert.equal(p.dw.jobs().length, 1);
});

test('a short ask is about the request before it; with none, the chat is told to start the task itself', async () => {
  const p = plugin();
  await p.dw.load();
  const convo = [{role: 'user', content: MANUAL}, {role: 'assistant', content: 'Here are the first three sections.'}, {role: 'user', content: 'make it a task'}];
  assert.equal(previousOwnerText({messages: convo}, 'make it a task'), MANUAL);
  const out = await p.say('make it a task', convo);
  assert.match(out.appendContext, /handed to background task T-1/);
  const j = p.dw.get('T-1');
  assert.ok(j.request.startsWith(MANUAL)); assert.match(j.request, /\(The owner then said: "make it a task"\)$/);
  assert.equal(j.title, MANUAL.slice(0, 69) + '…');
  await p.endTurn();
  const q = plugin(); await q.dw.load();
  const alone = await q.say('make it a task');
  assert.ok(alone.appendContext.includes(ACCEPT_NOTE)); assert.equal(q.dw.jobs().length, 0);
  assert.equal((await q.start()).isError, false, 'the chat may start it');
  assert.equal(q.dw.jobs().length, 1);
});

test('yes to the assistant\'s offer lets the chat start the task; the permission ends with the next message', async () => {
  const p = plugin();
  await p.dw.load();
  const convo = [{role: 'user', content: MANUAL}, {role: 'assistant', content: OFFER}, {role: 'user', content: 'yes'}];
  const out = await p.say('yes', convo);
  assert.ok(out.appendContext.includes(ACCEPT_NOTE));
  const r = await p.start();
  assert.equal(r.isError, false); assert.equal(p.dw.jobs().length, 1);
  await p.endTurn();
  await p.say('Now check my calendar for tomorrow and tell me what is first');
  assert.equal((await p.start({title: 'Calendar', request: 'x'})).started, false);
  assert.equal(p.dw.jobs().length, 1);
});

test('a permission is not kept past a chat turn\'s longest life, and "auto" and "off" leave work_start alone', async () => {
  const p = plugin({decide: () => ({mode: 'chat', by: 'owner', policy: 'ask', task_ok: true, reason: 'you accepted the offer of a background task'})});
  await p.dw.load();
  await p.say('yes, go ahead with that', [{role: 'assistant', content: OFFER}, {role: 'user', content: 'yes, go ahead with that'}]);
  p.tick(41 * 60000);
  assert.equal((await p.start()).started, false);
  for (const policy of ['auto', 'off']) {
    const q = plugin({decide: () => ({mode: 'chat', by: 'rule', policy, reason: 'x'})});
    await q.dw.load();
    await q.say(MANUAL);
    assert.equal((await q.start()).isError, false, policy);
  }
});

test('heavy work: the harness starts it by itself with its kind, and the chat may start an analysis of 25 or more documents it found', async () => {
  // owner, Dec 26: "tasks are first done by the chat AI, unless deemed to be very heavy (defined as legal tasks, research tasks,
  // data analysis involving 25+ documents)"
  const p = plugin({decide: a => /research/i.test(a.text) ? {mode: 'task', by: 'rule', policy: 'ask', heavy: 'research', reason: 'heavy work: research', title: 'Home batteries', sources: 3, stakes: 'medium'}
    : {mode: 'chat', by: 'rule', policy: 'ask', reason: 'the main assistant does the work'}});
  await p.dw.load();
  const out = await p.say('Please research the best home battery systems for a 2,000 sq ft house and compare the top five');
  assert.match(out.appendContext, /handed to background task T-1 \(heavy work: research\)/);
  assert.deepEqual(p.dw.get('T-1').estimate, {sources: 3, stakes: 'medium', heavy: 'research'});
  const q = plugin({decide: () => ({mode: 'chat', by: 'rule', policy: 'ask', reason: 'the main assistant does the work'})});
  await q.dw.load();
  await q.say('Summarize the invoices in the Northwind folder and tell me which were paid late');
  assert.equal((await q.start({title: 'Invoices', request: 'x', documents: 24})).started, false, '24 documents is the chat\'s own work');
  const r = await q.start({title: 'Northwind invoices', request: 'Summarize the invoices in the Northwind folder and tell me which were paid late', documents: 40});
  assert.equal(r.isError, false);
  const j = q.dw.jobs().find(x => x.title === 'Northwind invoices');
  assert.deepEqual(j.estimate, {sources: 3, stakes: 'medium', heavy: 'documents'});
  assert.equal(j.documents, undefined, 'the count is not kept on the task');
  assert.match(START_REFUSED, /or the work is heavy \(legal work, research, or an analysis of 25 or more documents/);
});

test('/routing shows and sets the three modes', async () => {
  const p = plugin();
  assert.match(await p.run('routing', ''), /^Routing: ask\. I do the work myself, in this chat\. A background task starts when you ask for one[\s\S]*by itself for heavy work: legal work, research, and an analysis of 25 or more documents[\s\S]*Since the last restart: 1 started as tasks, 4 kept in chat\./);
  assert.match(await p.run('routing', 'auto'), /^Routing: auto\./);
  assert.equal(p.dw.routingPolicy, 'auto');
  assert.match(await p.run('routing', 'off'), /^Routing: off\./);
  assert.match(await p.run('routing', 'on'), /^Routing: ask\./);
  assert.match(await p.run('routing', 'sometimes'), /^Use \/routing/);
});

test('what the chat is told: it does the work; a task is for when the owner asks', () => {
  assert.match(GUIDANCE, /^YOUR WORK, HERE: you do what the owner asks yourself, in this conversation/);
  assert.match(GUIDANCE, /Never hand a request to a background task on your own judgment/);
  assert.match(GUIDANCE, /is only for: the owner asking for one in their message/);
  assert.match(GUIDANCE, /heavy work, which is legal work, research, and an analysis of 25 or more documents/);
  assert.doesNotMatch(GUIDANCE, /Hand off BEFORE you start|more than about 3 minutes/);
  assert.doesNotMatch(NUDGE(12), /call work_start/); assert.match(NUDGE(12), /Start a background task \(work_start\) only if they asked for one/);
  assert.match(SOFT_TEXT({calls: 12, usd: 0.3}, DEFAULTS), /work_start when the owner asked for a background task/);
});
