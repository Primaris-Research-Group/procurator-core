import test from 'node:test';
import assert from 'node:assert/strict';
import {ReadOn, registerReadOn, ON_LINE, MARK, PART_TEXT} from './readon.mjs';
import {TurnBudget, registerEconomy, READ_TEXT, READ_STOP} from './economy.mjs';
import {TurnErrors, registerTurnFail} from './turnfail.mjs';

// Dec 27, 8:04 PM: a review of a project's latest chats died after three reads (P-CTX-1). The whole chain ran on the real gateway in the lab.
const KEY = 'agent:main:telegram:direct:100000001', ASK = 'review the latest chats on my project and give me a brief overview of where I left off';
const reply = (asked, said, more = {}) => ({success: true, messages: [{role: 'user', content: asked}, {role: 'assistant', content: [{type: 'toolCall', name: 'project_sources', arguments: {}}]}, {role: 'toolResult', content: [{type: 'text', text: 'x'}]}, {role: 'assistant', content: [{type: 'text', text: said}]}], ...more});
const lab = (o = {}) => {
  const ran = [], told = [], timers = [];
  const r = new ReadOn({run: async (text, key) => { ran.push({text, key}); return 'started'; }, notify: async m => told.push(m), log: () => { }, setTimer: f => { const t = {f, on: true}; timers.push(t); return t; }, clearTimer: t => { t.on = false; }, ...o});
  return {r, ran, told, fire: async () => { for (const t of timers.splice(0)) if (t.on) t.f(); await new Promise(x => setTimeout(x, 5)); }};
};

test('a reply that stopped at its reading limit goes on by itself, part after part, with the request in full', async () => {
  const {r, ran, fire} = lab();
  assert.equal(r.ended(KEY, reply(ASK, 'So far: A, B.\n\n**Reading on:** chats 4 to 9'), {cuts: 1, usd: 0.2}), 'part');
  await fire(); assert.equal(ran.length, 1); assert.equal(ran[0].key, KEY); assert.ok(ran[0].text.startsWith(MARK + ', part 2')); assert.ok(ran[0].text.includes(ASK)); assert.ok(ran[0].text.includes('chats 4 to 9'));
  assert.equal(r.ended(KEY, reply(ran[0].text, 'C, D.\nReading on: chats 8 and 9'), {cuts: 2, usd: 0.2}), 'part');
  await fire(); assert.ok(ran[1].text.startsWith(MARK + ', part 3')); assert.ok(ran[1].text.includes(ASK), 'the owner\'s request, not the text of the part before');
  assert.equal(r.ended(KEY, reply(ran[1].text, 'The complete answer.'), {cuts: 0, usd: 0.2}), null); await fire(); assert.equal(ran.length, 2);
});
test('nothing starts when nothing is left, when it was only cut once, when the reply failed, was stopped or is over budget, or /budget read off', async () => {
  const {r, ran, fire} = lab();
  for (const [said, turn, more] of [['Done.\nReading on: nothing', {cuts: 3}], ['The answer.', {cuts: 1}], ['x\nReading on: y', {cuts: 2, stopped: true}], ['x\nReading on: y', {cuts: 2, refused: 1}], ['x\nReading on: y', {cuts: 2}, {success: false}], ['The answer. Reading on: this subject is fun', {cuts: 0}]])
    assert.equal(r.ended(KEY, reply(ASK, said, more), {usd: 0.1, ...turn}), null, said);
  const off = lab({on: () => false}); assert.equal(off.r.ended(KEY, reply(ASK, 'x\nReading on: y'), {cuts: 3, usd: 0}), null);
  await fire(); assert.equal(ran.length, 0);
});
test('it kept trying to read after the limit and forgot the line: it goes on all the same', () => {
  const {r} = lab(); assert.equal(r.ended(KEY, reply(ASK, 'What I have so far.'), {cuts: 4, usd: 0.1}), 'part');
});
test('it ends: after eight parts or two dollars the owner is asked', async () => {
  const {r, ran, told, fire} = lab({parts: 3});
  r.ended(KEY, reply(ASK, 'a\nReading on: b'), {cuts: 1, usd: 0.1}); await fire();
  r.ended(KEY, reply(ran[0].text, 'a\nReading on: c'), {cuts: 1, usd: 0.1}); await fire();
  assert.equal(r.ended(KEY, reply(ran[1].text, 'a\nReading on: d'), {cuts: 1, usd: 0.1}), 'limit'); assert.match(told[0], /3 parts.*there is more: d\. Say "continue"/);
  const m = lab(); assert.equal(m.r.ended(KEY, reply(ASK, 'a\nReading on: b'), {cuts: 1, usd: 2.1}), 'limit');
});
test('a part that reaches the budget of one reply is a full part, not a question to the owner', async () => {
  const {r, ran, fire} = lab(); r.ended(KEY, reply(ASK, 'a\nReading on: b'), {cuts: 1, usd: 0.1}); await fire();
  assert.equal(r.ended(KEY, reply(ran[0].text, 'more'), {cuts: 0, refused: 2, usd: 0.5}), 'part');
});
test('the owner\'s own message comes first: a part that has not started is dropped; so is one while a reply runs', async () => {
  const {r, ran, fire} = lab(), hooks = {}; registerReadOn({on: (n, f) => { hooks[n] = f; }}, r, {isChat: k => k === KEY});
  r.ended(KEY, reply(ASK, 'a\nReading on: b'), {cuts: 1, usd: 0.1}); hooks.before_dispatch({content: 'stop, do this instead'}, {sessionKey: KEY}); await fire(); assert.equal(ran.length, 0);
  const b = lab({busy: () => true}); b.r.ended(KEY, reply(ASK, 'a\nReading on: b'), {cuts: 1, usd: 0.1}); await b.fire(); assert.equal(b.ran.length, 0);
});
test('P-CTX-1 after reading only: the conversation is shortened, the request done again once, and no error is shown', async () => {
  const order = [], {r, ran, told, fire} = lab({compact: async k => { order.push('compact ' + k); }}), errors = new TurnErrors(null), shown = [], hooks = {};
  registerTurnFail({on: (n, f) => { hooks[n] = f; }}, {errors, notify: async t => shown.push(t), recover: (k, e, o) => r.failed(k, e, o)});
  const died = asked => ({success: false, runId: 'r' + Math.random(), error: 'Context overflow: prompt too large for the model (precheck).', messages: reply(asked, '').messages.slice(0, 3)});
  await hooks.agent_end(died(ASK), {agentId: 'main', sessionKey: KEY}); assert.equal(shown.length, 0); assert.match(told[0], /ran out of room.*Nothing was sent or changed.*doing it again/s);
  await fire(); assert.deepEqual(order, ['compact ' + KEY]); assert.ok(ran[0].text.startsWith(MARK + ', again')); assert.ok(ran[0].text.includes(ASK)); assert.equal(errors.list()[0].code, 'P-CTX-1', '/errors still lists it');
  await hooks.agent_end(died(ran[0].text), {agentId: 'main', sessionKey: KEY}); assert.equal(shown.length, 1, 'a second time the owner is told, with the code'); assert.match(shown[0], /P-CTX-1/);
});
test('a reply that had acted is not repeated by itself, and other failures are told as before', async () => {
  const {r} = lab(); assert.equal(r.failed(KEY, reply(ASK, ''), {code: 'P-CTX-1', tools: {acted: [['mail_create_draft', 1]], reads: 3}}), false);
  assert.equal(r.failed(KEY, reply(ASK, ''), {code: 'P-MOD-429', tools: {acted: [], reads: 3}}), false); assert.equal(r.failed(KEY, reply('/new', ''), {code: 'P-CTX-1', tools: {acted: []}}), false);
});
test('economy.mjs hands a finished reply over with its meter, and the limit texts ask for the line', async () => {
  const seen = [], hooks = {}, budget = new TurnBudget(null), k = KEY;
  registerEconomy({on: (n, f) => { hooks[n] = f; }, registerCommand() { }}, {budget, readOn: {ended: (key, e, t) => seen.push([key, t.cuts]), room() { }}});
  budget.begin(k, 'r1'); budget.beginRead(k, [{role: 'user', content: ASK}]); budget.turn(k).cuts = 2;
  await hooks.agent_end(reply(ASK, 'x'), {agentId: 'main', sessionKey: k, runId: 'r1'}); assert.deepEqual(seen, [[k, 2]]);
  for (const t of [READ_STOP, READ_TEXT({shown: 1, total: 2})]) { assert.match(t, /Reading on: </); assert.doesNotMatch(t, /"continue"/); }
  assert.equal(ON_LINE.exec('Sigo leyendo: chats 4 a 9')[1], 'chats 4 a 9'); assert.ok(PART_TEXT({request: 'r', part: 2, left: ''}).includes('COMPLETE answer'));
});
// 0.59.15 as first built asked the gateway itself for this (compaction.maxActiveTranscriptBytes). On Claude the gateway writes the whole system
// prompt into its copy, so the setting was over its limit on every message (found Dec 27 on the real gateway, before it was installed).
const LONG = {success: true, messages: [{role: 'user', content: 'x'.repeat(90000)}, {role: 'assistant', content: 'y'.repeat(90000)}]}, SHORT = {success: true, messages: [{role: 'user', content: 'Hello'}, {role: 'assistant', content: 'Hi'}]};
test('a long conversation is shortened once after the reply, between two messages; a short one never', async () => {
  const done = [], {r, fire} = lab({compact: async k => { done.push(k); return {ok: true, compacted: true}; }});
  assert.equal(r.room(KEY, SHORT), false); await fire(); assert.deepEqual(done, []);
  assert.equal(r.room(KEY, LONG), true); assert.deepEqual(done, [], 'not during the reply'); await fire(); assert.deepEqual(done, [KEY]);
  assert.equal(r.room(KEY, SHORT), false, 'shortened: nothing more to do');
  const off = lab({compact: async k => done.push(k), on: () => false}); assert.equal(off.r.room(KEY, LONG), false, '/budget read off');
});
test('it waits for a reply that is running, leaves the shortening to a part that follows, and does not ask again after every reply when it failed', async () => {
  const done = []; let busy = true, ok = false;
  const {r, fire} = lab({busy: () => busy, compact: async k => { done.push(k); return ok ? {compacted: true} : {compacted: false, reason: 'guard_blocked'}; }});
  r.room(KEY, LONG); await fire(); assert.deepEqual(done, [], 'the owner wrote again; the end of that reply comes back here');
  busy = false; r.room(KEY, LONG); await fire(); assert.equal(done.length, 1);
  assert.equal(r.room(KEY, LONG), false, 'the same conversation is not asked for again'); ok = true;
  const grown = {messages: [...LONG.messages, {role: 'user', content: 'z'.repeat(90000)}]}; assert.equal(r.room(KEY, grown), true); await fire(); assert.equal(done.length, 2); assert.equal(r.room(KEY, LONG), true, 'it worked: the ordinary limit again');
  const p = lab({compact: async k => { done.push('part ' + k); }});
  p.r.ended(KEY, {success: true, messages: [{role: 'user', content: ASK}, ...LONG.messages.slice(1), {role: 'assistant', content: 'y'.repeat(60000) + '\nReading on: the rest'}]}, {cuts: 1, usd: 0.1});
  assert.equal(p.r.room(KEY, LONG), false); await p.fire(); assert.equal(done.at(-1), 'part ' + KEY); assert.equal(p.ran.length, 1);
});
test('economy.mjs reports every reply\'s end, a failed one too', async () => {
  const seen = [], hooks = {}, budget = new TurnBudget(null);
  registerEconomy({on: (n, f) => { hooks[n] = f; }, registerCommand() { }}, {budget, readOn: {ended: () => null, room: (k, e) => seen.push([k, e.success])}});
  for (const success of [true, false]) { budget.begin(KEY, 'r'); await hooks.agent_end({success, messages: LONG.messages}, {agentId: 'main', sessionKey: KEY, runId: 'r'}); }
  assert.deepEqual(seen, [[KEY, true], [KEY, false]]);
});
