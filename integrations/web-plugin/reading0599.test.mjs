// 0.59.9 (Dec 26): a reply of the chat died twice with "Auto-compaction failed before the next model request", the second time in a
// conversation of 2,800 tokens. 0.59.10 ran the real gateway (OpenClaw 2026.10.9, a scripted model) and measured what 0.59.9 had
// read off its code: after each step the gateway adds the context the provider last reported and the results of the step just run
// at 1.66 characters a token, against the cap less 20,000 (110,000 under the 130,000 cap). Seven reads of 30,000 characters in ONE
// step of an empty conversation are refused (146,445); the same reads one after another are not. economy.mjs follows that rule;
// turnfail.mjs gives a failed reply a code and a cause, from the shapes the gateway really sends.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {TurnBudget, withTurnBudget, registerEconomy, conversationTokens, READ, READ_TEXT, READ_WARN, READ_STOP} from './economy.mjs';
import {classify, explain, turnTools, doneLine, TurnErrors, registerTurnFail, failureOf, CODES, SETTLE_MS} from './turnfail.mjs';

const CHAT = {agentId: 'main', sessionKey: 'agent:main:main'};
const KEY = CHAT.sessionKey;
const page = n => 'The reviewer compares each response against the rubric and records every deviation before moving on. '.repeat(Math.ceil(n / 100)).slice(0, n);
const result = n => ({content: [{type: 'text', text: page(n)}]});
const size = out => out.content.reduce((n, p) => n + (p.type === 'text' ? p.text.length : 0), 0);
const owner = text => ({role: 'user', content: [{type: 'text', text}]});
// The gateway's own check (measured Dec 26): the context the provider last counted, plus this step's results at 1.66 characters a token.
const GATEWAY_BUDGET = 130000 - 20000;
const gatewaySees = (realContext, stepChars) => realContext + Math.ceil(stepChars / 1.66);
// 0.59.21, the same check as it really is once the provider has reported a count: the system prompt is added a second time (4 characters a
// token, times 1.2). Run on the gateway's own function: 60,000 reported + a 70,200-character system prompt = 81,089 before any result.
const AGAIN = sysChars => Math.ceil(1.2 * (sysChars / 4 + 24));
const gatewaySeesAll = (realContext, stepChars, sysChars = READ.sysChars) => realContext + AGAIN(sysChars) + Math.ceil(stepChars / 1.66);
// A clock the tests move: a model call sits between two steps.
function clocked() { let t = 1e12; const b = new TurnBudget(null, {now: () => t}); return {b, tick: ms => { t += ms; }}; }
// One step: every tool of it starts before any ends (the gateway runs a step's tool calls together).
function step(b, sizes, name = 'web_browser_extract') { for (const _ of sizes) b.toolStart(KEY); return sizes.map(n => b.fit(KEY, name, result(n)) || result(n)); }

function fakeApi() {
  const hooks = {}, commands = {}, tools = new Map();
  return {hooks, commands, tools, on: (n, fn) => { (hooks[n] ||= []).push(fn); }, registerCommand: c => { commands[c.name] = c; },
    registerTool: (t, o) => tools.set(o?.name || t.name || 'x', t), fire: async (n, e, c) => { for (const f of hooks[n] || []) await f(e, c); }};
}

test('the numbers are the gateway\'s: the cap less 20,000, a result not yet seen by the model at 1.6 characters a token', () => {
  assert.equal(READ.reserve, 20000); assert.equal(READ.cap - READ.reserve, GATEWAY_BUDGET);
  assert.ok(READ.estCPT <= 1.66 && READ.estCPT >= 1.5, 'never lighter than the gateway counts it');
  assert.ok(READ.realCPT < 3.3 && READ.realCPT >= 2.5);
  const {b} = clocked();
  b.beginRead(KEY, []);
  assert.equal(b.limitTokens(KEY), Math.floor(GATEWAY_BUDGET * READ.share));
  assert.ok(b.limitTokens(KEY) < GATEWAY_BUDGET - 5000, 'with room to spare');
  // nothing known yet about this conversation: the standing instructions are assumed large
  assert.equal(b.usedTokens(KEY), READ.fixed);
  // tool results in a conversation weigh what the provider will count, text a little less
  assert.equal(conversationTokens([{role: 'toolResult', content: [{type: 'text', text: page(28000)}]}]), 10000);
  assert.equal(conversationTokens([{role: 'user', content: [{type: 'tool_result', content: page(28000)}]}]), 10000);
  assert.equal(conversationTokens([{role: 'assistant', content: [{type: 'text', text: page(16000)}]}]), 5000);
});

test('Dec 26, as reproduced on the gateway: seven reads of 30,000 characters in ONE step of an empty conversation. Metered, the step fits', () => {
  const {b} = clocked();
  b.beginRead(KEY, []);
  b.noteInput(KEY, {systemPrompt: 'x'.repeat(24000), tools: [{name: 't', description: 'y'.repeat(9000)}], historyMessages: [], prompt: 'Continue the task please'});
  const base = b.usedTokens(KEY);
  assert.ok(base > 10000 && base < 12000, `the standing instructions and tools, counted: ${base}`);
  assert.ok(gatewaySees(10903, 7 * 30008) > GATEWAY_BUDGET, 'unmetered, the gateway refuses it: 146,445 against 110,000 in the lab');
  const outs = step(b, Array(7).fill(30000));
  const kept = outs.reduce((n, o) => n + size(o), 0), texts = outs.map(o => o.content.map(p => p.text).join(''));
  assert.ok(gatewaySees(base, kept) < GATEWAY_BUDGET, `metered, it passes: ${kept} characters kept, ${gatewaySees(base, kept)} tokens as the gateway counts`);
  assert.equal(texts.filter(t => /PROCURATOR READING LIMIT/.test(t)).length, 3, 'reads 5 and 6 are shortened and say so; read 7 is one line');
  assert.match(texts[3], /room for about [\d,]+ more characters of reading/, 'the fourth carries the heads-up');
  assert.equal(outs[6].content[0].text, READ_STOP);
  assert.equal(b.cut, 3);
  // a reply that keeps reading anyway gets one line a read, and still passes after forty more
  let more = 0;
  for (let i = 0; i < 40; i++) { b.toolStart(KEY); const o = b.fit(KEY, 'web_browser_extract', result(30000)); assert.deepEqual(o.content, [{type: 'text', text: READ_STOP}]); more += READ_STOP.length; }
  assert.ok(gatewaySees(base, kept + more) < GATEWAY_BUDGET);
});

test('the same reads one after another go through: each weighs its real size once the model has seen it (0.59.9 stopped at the fifth)', () => {
  const {b, tick} = clocked();
  b.beginRead(KEY, []);
  b.noteInput(KEY, {systemPrompt: 'x'.repeat(24000), tools: [{name: 't', description: 'y'.repeat(9000)}], historyMessages: [], prompt: 'Read the guidelines'});
  let whole = 0, cut = 0, real = b.usedTokens(KEY);
  for (let i = 0; i < 30; i++) {
    tick(900);                                                       // the model call between two steps
    const [o] = step(b, [24000]);
    const text = o.content.map(p => p.text).join('');
    if (/PROCURATOR READING LIMIT/.test(text)) cut++; else whole++;
    // what the gateway would see at this point: the real context so far (prose: 4 characters a token) and this step
    assert.ok(gatewaySees(real, size(o)) < GATEWAY_BUDGET, `read ${i + 1}: ${gatewaySees(real, size(o))}`);
    real += Math.ceil(size(o) / 4);
  }
  assert.ok(whole >= 8 && whole <= 12, `${whole} whole reads of 24,000 characters (about ${whole * 24000} characters) before the limit`);
  assert.ok(cut >= 1);
  assert.ok(whole * 24000 > 120000 * 1.5, 'well past the 120,000 characters 0.59.9 allowed');
});

test('the provider\'s own count replaces the estimate: a long conversation leaves less room, a compaction gives it back, a new conversation starts over', () => {
  const {b} = clocked(); b.setCap(KEY, 200000);                                              // 0.59.21: the cap an OpenAI model now runs under
  b.beginRead(KEY, [owner('first')]);
  b.noteUsage(KEY, {input: 300, cacheRead: 79000, cacheWrite: 700, output: 500});           // the reply's last model call: 80,000 tokens of context
  assert.equal(b.usedTokens(KEY), 80500);
  b.beginRead(KEY, [owner('first'), {role: 'assistant', content: [{type: 'text', text: 'done'}]}, owner('and now the guidelines')]);
  assert.equal(b.usedTokens(KEY), 81000, 'the next reply starts from the real count');
  const room = b.readLimit(KEY);
  assert.ok(room > 90000 && room < 100000, String(room));
  assert.ok(gatewaySeesAll(81000, room) < 200000 - 20000 - 10000, String(gatewaySeesAll(81000, room)));
  b.noteUsage(KEY, {contextUsage: {promptTokens: 20000}, input: 999999, output: 100});       // contextUsage is the last call's prompt; input can be the run's total
  assert.equal(b.usedTokens(KEY), 20100);
  b.noteUsage(KEY, {contextUsage: {promptTokens: 150000}, output: 0});
  assert.equal(b.readLimit(KEY), 0, 'the conversation fills the window');
  b.toolStart(KEY);
  const o = b.fit(KEY, 'web_read', result(40000));
  assert.equal(size(o) - o.content.at(-1).text.length, READ.keepMin, 'a reply in a full conversation still gets a little, and is told');
  b.shrunk(KEY);                                                                             // the gateway compacted the conversation
  assert.equal(b.usedTokens(KEY), READ.fixed + READ.summary + Math.ceil(b.get(KEY).step / READ.estCPT));
  assert.ok(b.readLimit(KEY) > 90000);
  b.noteUsage(KEY, {contextUsage: {promptTokens: 90000}});
  b.end(KEY);
  b.beginRead(KEY, []);                                                                      // /new, or the 4 AM reset: no earlier message of the owner
  assert.equal(b.usedTokens(KEY), READ.fixed, 'the old conversation\'s count is not carried into a new one');
});

test('a shortened result keeps its start and tells the reply what to do; errors, pictures and short results pass', () => {
  const {b} = clocked();
  b.beginRead(KEY, []);
  b.noteUsage(KEY, {contextUsage: {promptTokens: 60000}});
  const room = b.readLimit(KEY);
  assert.ok(room > 25000 && room < 30000, String(room));                                     // under the old 130,000 cap: 0.59.20 allowed 65,920 here, which the gateway refused
  assert.ok(gatewaySeesAll(60000, room) < GATEWAY_BUDGET && gatewaySeesAll(60000, 65920) > GATEWAY_BUDGET, String(gatewaySeesAll(60000, room)));
  b.toolStart(KEY);
  const cut = b.fit(KEY, 'web_read', {content: [{type: 'text', text: page(90000)}, {type: 'image', data: 'x'}]});
  assert.equal(cut.content[0].text, page(90000).slice(0, room));
  assert.deepEqual(cut.content[1], {type: 'image', data: 'x'});
  assert.equal(cut.content.at(-1).text, READ_TEXT({shown: room, total: 90000}));
  assert.match(cut.content.at(-1).text, /^\n\[PROCURATOR READING LIMIT, not from the page or the owner\] This reply has read as much as one model call can hold\. This result is shortened: [\d,]+ of its 90,000 characters are above/);
  assert.match(cut.content.at(-1).text, /do NOT read more in this reply/); assert.match(cut.content.at(-1).text, /end your reply with this last line: "Reading on: <what is left to read>"\. PROCURATOR then starts the next part by itself/);
  b.toolStart(KEY);
  const after = b.fit(KEY, 'web_read', result(30000));
  assert.equal(size(after) - after.content.at(-1).text.length, READ.after, 'past the limit a read is a stub');
  b.toolStart(KEY); assert.equal(b.fit(KEY, 'date_calc', result(300)), null, 'a short answer still comes through whole');
  b.toolStart(KEY); assert.equal(b.fit(KEY, 'web_read', {content: [{type: 'text', text: page(90000)}], isError: true}), null);
  assert.equal(b.fit('agent:main:other', 'web_read', result(900000)), null, 'no reply is open there');
  assert.equal(READ_WARN(1234.4), '\n[PROCURATOR, not from the page or the owner] This reply has room for about 1,234 more characters of reading. Start writing the answer or the document from what you have read; read only what you still need.');
});

test('the hooks: a new owner message starts a new reply; the gateway\'s cap and the provider\'s count are taken; /budget read off switches it off', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'read-')), b = new TurnBudget(dir), api = fakeApi();
  registerEconomy(api, {budget: b});
  const first = [owner('Read the guidelines')];
  await api.fire('before_prompt_build', {messages: first}, CHAT);
  await api.fire('llm_input', {systemPrompt: 'x'.repeat(32000), tools: [{name: 'a', description: 'd'.repeat(13900)}], historyMessages: first, prompt: 'continue'}, CHAT);
  const base = b.usedTokens(KEY);
  assert.ok(base > 14000 && base < 16000, String(base));
  b.toolStart(KEY); b.fit(KEY, 'web_read', result(50000));
  assert.equal(b.get(KEY).read, 50000);
  const mid = [...first, {role: 'assistant', content: [{type: 'toolCall', name: 'web_read', arguments: {}}]}, {role: 'toolResult', content: [{type: 'text', text: page(50000)}]}];
  await api.fire('before_prompt_build', {messages: mid}, CHAT);                 // the prompt built again inside the same reply
  assert.equal(b.get(KEY).read, 50000, 'nothing is reset');
  await api.fire('before_prompt_build', {messages: [...mid, {role: 'assistant', content: [{type: 'text', text: 'Part 1 is done.'}]}, owner('continue')]}, CHAT);
  assert.equal(b.get(KEY).read, 0, 'a new reply');
  assert.ok(b.usedTokens(KEY) > base + 15000, 'and the first reply\'s reading now counts as conversation');
  await api.fire('after_compaction', {}, CHAT);
  assert.ok(b.usedTokens(KEY) < base + READ.summary + 1, 'until the gateway compacts it');
  // the gateway reports this session's cap and the provider's count of the last model call
  await api.fire('llm_output', {usage: {input: 74004, output: 40}, lastAssistant: {usage: {input: 26099, output: 10, contextUsage: {promptTokens: 26099}}}, model: 'anthropic/claude-haiku-5-5', contextTokenBudget: 200000}, CHAT);
  assert.equal(b.cap(KEY), 200000);
  assert.equal(b.real.get(KEY), 26109, 'the last call\'s prompt, not the run\'s total of 74,004');
  const say = async a => (await api.commands.budget.handler({args: a})).text;
  assert.match(await say(''), /• Reading in one reply: limited to what the gateway accepts for one model call: in a short conversation about 100,000 characters in a single step/);
  assert.match(await say('read off'), /• Reading in one reply: NOT limited/);
  b.toolStart(KEY); assert.equal(b.fit(KEY, 'web_read', result(900000)), null);
  assert.match(await say('read on'), /Reading in one reply: limited/);
  assert.equal(new TurnBudget(dir).settings().read, true);
});

test('the wrapper: a chat tool\'s result passes the meter, with the step known from when its tools start; a task session\'s does not', async () => {
  const b = new TurnBudget(null), api = fakeApi(), wrapped = withTurnBudget(api, b);
  wrapped.registerTool(() => ({name: 'web_read', async execute() { await new Promise(r => setTimeout(r, 5)); return result(40000); }}), {name: 'web_read'});
  wrapped.registerTool(() => ({name: 'web_fail', async execute() { throw new Error('page gone'); }}), {name: 'web_fail'});
  b.beginRead(KEY, []);
  b.noteUsage(KEY, {contextUsage: {promptTokens: 20000}});
  const tool = api.tools.get('web_read')(CHAT);
  const outs = await Promise.all([1, 2, 3, 4, 5].map(i => tool.execute(String(i), {})));          // five reads in one step
  assert.equal(b.get(KEY).open, 0);
  const kept = outs.reduce((n, o) => n + size(o), 0);
  assert.ok(outs.some(o => /PROCURATOR READING LIMIT/.test(o.content.at(-1).text)), 'the step is cut where the gateway would refuse it');
  assert.ok(gatewaySees(20000, kept) < GATEWAY_BUDGET, String(gatewaySees(20000, kept)));
  await assert.rejects(api.tools.get('web_fail')(CHAT).execute('x', {}), /page gone/);
  assert.equal(b.get(KEY).open, 0, 'a tool that throws is no longer in flight');
  const task = api.tools.get('web_read')({agentId: 'main', sessionKey: 'agent:main:deepwork-7-l1'});
  for (let i = 0; i < 4; i++) assert.equal(size(await task.execute('t', {})), 40000);
});

// ---- a failed reply gets a code
const GATEWAY_TEXT = 'Auto-compaction failed before the next model request: nothing to compact';
const failed = (error, steps = ['web_browser_extract', 'web_browser_extract']) => ({success: false, error, runId: 'run-9', messages: [owner('earlier'), {role: 'assistant', content: [{type: 'text', text: 'ok'}]},
  owner('Continue the task please'), {role: 'assistant', content: steps.map(name => ({type: 'toolCall', name, arguments: {}}))}]});

test('codes: the Dec 26 failure is P-CTX-1, and each known cause has its own', () => {
  assert.equal(classify(GATEWAY_TEXT)[0], 'P-CTX-1');
  assert.equal(classify('⚠️ Context compaction succeeded, but the later model request still failed. Auto-compaction failed before the next model request. Try again or run /compact.')[0], 'P-CTX-1');
  assert.equal(classify('Auto-compaction timed out before the next model request.')[0], 'P-CTX-1');
  for (const [text, code] of [['Context overflow: prompt too large for the model. Try /reset', 'P-CTX-2'], ['This message exceeds the model\'s context window on its own.', 'P-CTX-2'],
    ['429 {"type":"rate_limit_error"}', 'P-MOD-429'], ['Your credit balance is too low to access the Anthropic API', 'P-MOD-BILL'], ['401 invalid x-api-key', 'P-MOD-AUTH'],
    ['529 overloaded_error', 'P-MOD-5XX'], ['LLM request timed out after 600s', 'P-TIME'], ['fetch failed: ECONNRESET', 'P-NET'], ['something nobody has seen', 'P-RUN-0'], ['', 'P-RUN-0']])
    assert.equal(classify(text)[0], code, text);
  assert.equal(new Set(CODES.map(c => c[0])).size, CODES.length);
});

test('the owner\'s message: the code, what happened, what had run, what to do, and the gateway\'s own words', () => {
  const out = explain({err: GATEWAY_TEXT, tools: turnTools(failed(GATEWAY_TEXT))});
  assert.equal(out.text, ['PROCURATOR error P-CTX-1: the reply ran out of room',
    'What happened: That reply read more than the model can take in one call. A reply in progress cannot be shortened, so the gateway stopped it.',
    'Before it stopped: only reading (2 reads or lookups). Nothing was sent, submitted or changed.',
    'Next: Say "continue" and I go on from where it stopped. I now stop reading at the limit and write up what I have, so a long document goes through in parts. If it fails again at once, send /compact, then "continue".',
    'The gateway\'s own words: "Auto-compaction failed before the next model request: nothing to compact"', 'Earlier errors: /errors'].join('\n'));
  // steps that act are named, so "verify their effects before retrying" has something to verify
  const acted = turnTools(failed('x', ['web_task_step', 'web_task_step', 'mail_create_draft', 'web_browser_snapshot']));
  assert.deepEqual(acted, {acted: [['web_task_step', 2], ['mail_create_draft', 1]], reads: 1});
  assert.equal(doneLine(acted), 'these steps ran and stay done, so check before repeating them: task step ×2, mail create draft; plus 1 read.');
  assert.equal(doneLine({acted: [], reads: 0}), 'nothing had run yet.');
  assert.doesNotMatch(explain({err: '', tools: {}}).text, /gateway's own words/);
});

test('the hook: one message per failed reply of the chat, kept for /errors; a stop, a success and other sessions say nothing', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'errors-')), api = fakeApi(), sent = [];
  const errors = new TurnErrors(dir, {now: () => Date.UTC(2026, 11, 26, 21, 42)});
  registerTurnFail(api, {errors, notify: async (m, k) => { sent.push([m, k]); }});
  const noErrors = (await api.commands.errors.handler({args: ''})).text;
  assert.match(noErrors, /^No reply has failed/);
  await api.fire('agent_end', failed(GATEWAY_TEXT), CHAT);
  await api.fire('agent_end', failed(GATEWAY_TEXT), CHAT);                      // the same run reported twice
  assert.equal(sent.length, 1); assert.match(sent[0][0], /^PROCURATOR error P-CTX-1: the reply ran out of room\n/); assert.equal(sent[0][1], 'run-9');
  await api.fire('agent_end', {...failed('Run aborted by the owner'), runId: 'run-10'}, CHAT);
  await api.fire('agent_end', {success: true, messages: [], runId: 'run-11'}, CHAT);
  await api.fire('agent_end', {...failed(GATEWAY_TEXT), runId: 'run-12'}, {agentId: 'main', sessionKey: 'agent:main:deepwork-3-l1'});
  await api.fire('agent_end', {...failed(GATEWAY_TEXT), runId: 'run-13'}, {agentId: 'phone', sessionKey: 'agent:phone:main'});
  assert.equal(sent.length, 1);
  await api.fire('agent_end', {...failed('LLM request timed out', ['web_task_step']), runId: 'run-14'}, CHAT);
  assert.match(sent[1][0], /^PROCURATOR error P-TIME: the reply ran out of time\n[\s\S]*these steps ran and stay done, so check before repeating them: task step\./);
  const kept = JSON.parse(fs.readFileSync(path.join(dir, 'turn-errors.json'), 'utf8'));
  assert.deepEqual(kept.map(r => r.code), ['P-CTX-1', 'P-TIME']);
  const list = (await api.commands.errors.handler({args: ''})).text;
  assert.match(list, /^Replies that failed, newest first:\n• Dec 26, 4:42 PM · P-TIME · the reply ran out of time\.[\s\S]*\n• Dec 26, 4:42 PM · P-CTX-1 · the reply ran out of room\. Before it stopped: only reading \(2 reads or lookups\)/);
  assert.match(list, /Codes: P-CTX-1 a reply read more than one model call holds/);
  // a reply the turn budget stopped is explained by the budget's own line
  const api2 = fakeApi(), sent2 = [];
  registerTurnFail(api2, {notify: async m => { sent2.push(m); }, budget: {get: () => ({stopped: true})}});
  await api2.fire('agent_end', failed('LLM request timed out'), CHAT);
  assert.equal(sent2.length, 0);
});

// ---- 0.59.10: the shapes the running gateway sends (OpenClaw 2026.10.9, a scripted model, Dec 26)
const toolTurn = (...names) => [owner('Read these'), {role: 'assistant', content: names.map((name, i) => ({type: 'toolCall', id: 'c' + i, name, arguments: {}}))}, ...names.map((name, i) => ({role: 'toolResult', toolCallId: 'c' + i, toolName: name, content: [{type: 'text', text: 'x'}]}))];
const PRECHECK = 'Context overflow: prompt too large for the model (precheck).';
const providerError = (msg, runId = 'run-p') => ({success: true, runId, messages: [owner('hello'), owner('hello'), {role: 'assistant', content: [], stopReason: 'error', errorMessage: msg}]});

test('what counts as a failure: a provider error inside a "successful" reply, a refusal with its reason; a stop is not one', () => {
  assert.deepEqual(failureOf(providerError('500 upstream exploded')), {err: '500 upstream exploded', soft: true});
  assert.deepEqual(failureOf({success: false, error: PRECHECK, messages: toolTurn('web_read')}), {err: PRECHECK, soft: false});
  assert.equal(failureOf({success: false, error: '', messages: toolTurn('web_read')}), null, 'the owner\'s /stop and a takeover: success false and no words');
  assert.equal(failureOf({success: false, messages: []}), null);
  assert.equal(failureOf({success: false, error: 'Run aborted by the owner'}), null);
  assert.equal(failureOf({success: true, messages: [owner('hi'), {role: 'assistant', content: [{type: 'text', text: 'ok'}], stopReason: 'stop'}]}), null);
  assert.equal(failureOf({success: true, messages: [...toolTurn('web_read')]}), null, 'an attempt the gateway recovered from ends on a tool result');
  assert.deepEqual(failureOf({success: false, error: {message: 'LLM request timed out'}}), {err: 'LLM request timed out', soft: false});
});

test('the context refusal: P-CTX-1 when the reply had read something (the Dec 26 case), P-CTX-2 when nothing had run', () => {
  const read = {success: false, error: PRECHECK, runId: 'r1', messages: toolTurn('web_browser_extract', 'web_browser_extract', 'web_browser_extract')};
  assert.deepEqual(turnTools(read), {acted: [], reads: 3});
  assert.equal(classify(PRECHECK, turnTools(read))[0], 'P-CTX-1');
  assert.equal(classify(PRECHECK, {acted: [], reads: 0})[0], 'P-CTX-2');
  assert.equal(classify(PRECHECK)[0], 'P-CTX-2');
  const out = explain({err: PRECHECK, tools: turnTools(read)});
  assert.match(out.text, /^PROCURATOR error P-CTX-1: the reply ran out of room\nWhat happened: That reply read more than the model can take in one call\.[^\n]*\nBefore it stopped: only reading \(3 reads or lookups\)\. Nothing was sent, submitted or changed\.\nNext: Say "continue"/);
  assert.match(out.text, /The gateway's own words: "Context overflow: prompt too large for the model \(precheck\)\."/);
});

test('a provider error is told once, after the gateway\'s last attempt; an attempt that succeeds cancels it; a stop says nothing', async () => {
  const api = fakeApi(), sent = [], timers = [];
  const setTimer = (fn, ms) => { const t = {fn, ms, live: true}; timers.push(t); return t; };
  const clearTimer = t => { if (t) t.live = false; };
  const fire = async () => { for (const t of timers.splice(0)) if (t.live) { t.live = false; await t.fn(); } await new Promise(r => setImmediate(r)); };
  const {waiting} = registerTurnFail(api, {errors: new TurnErrors(null), notify: async (m, k) => { sent.push([m, k]); }, setTimer, clearTimer});
  assert.equal(SETTLE_MS, 30000);
  // five attempts of one reply, each ending in the provider's 500 (as measured: about 40 seconds in all)
  for (let i = 0; i < 5; i++) await api.fire('agent_end', providerError('500 upstream exploded'), CHAT);
  assert.equal(sent.length, 0, 'nothing while the gateway may still try again');
  assert.equal(waiting.size, 1); assert.equal(timers.filter(t => t.live).length, 1); assert.equal(timers.at(-1).ms, 30000);
  await fire();
  assert.equal(sent.length, 1);
  assert.match(sent[0][0], /^PROCURATOR error P-MOD-5XX: the AI provider had an outage\n[\s\S]*Before it stopped: nothing had run yet\.[\s\S]*The gateway's own words: "500 upstream exploded"/);
  assert.equal(sent[0][1], 'run-p');
  // a rate limit that clears on the second attempt: no message
  await api.fire('agent_end', providerError('429 rate_limit_error', 'run-q'), CHAT);
  await api.fire('agent_end', {success: true, runId: 'run-q', messages: [owner('hello'), {role: 'assistant', content: [{type: 'text', text: 'Here you go.'}], stopReason: 'stop'}]}, CHAT);
  await fire();
  assert.equal(sent.length, 1);
  // the owner's /stop, and a reply a takeover stopped: success false, no words (0.59.9 answered P-RUN-0)
  await api.fire('agent_end', {success: false, runId: 'run-s', messages: toolTurn('web_read')}, CHAT);
  await fire();
  assert.equal(sent.length, 1);
  // the context refusal is final: told at once
  await api.fire('agent_end', {success: false, error: PRECHECK, runId: 'run-c', messages: toolTurn('web_read', 'web_read')}, CHAT);
  assert.equal(sent.length, 2); assert.match(sent[1][0], /^PROCURATOR error P-CTX-1: /);
  // a provider error in a task session or another agent is not the chat's
  await api.fire('agent_end', providerError('500 x', 'run-t'), {agentId: 'main', sessionKey: 'agent:main:deepwork-3-l1'});
  await fire();
  assert.equal(sent.length, 2);
});

test('0.59.21, Dec 28: after the first model call of a reply the gateway counts the system prompt twice; the meter stops the reading before that', () => {
  // The owner's chat on GPT-6.2 Sol, 10:05 AM: five messages in the conversation, and 30 seconds of reading later the gateway counted
  // 113,968 tokens against 110,000. 0.59.20 had measured the room without the second system prompt.
  const {b} = clocked(); b.setCap(KEY, 130000);
  b.beginRead(KEY, [owner('review the PDF, the emails and the chats')]);
  b.noteInput(KEY, {systemPrompt: 'x'.repeat(96000), tools: [{name: 't', description: 'd'.repeat(90000)}], historyMessages: [], prompt: 'review'});
  assert.equal(b.again(KEY), 0, 'a context this meter estimated holds the system prompt once already');
  b.noteUsage(KEY, {contextUsage: {promptTokens: 66000}, output: 400});                      // the reply's first model call, as OpenAI counted it
  assert.equal(b.again(KEY), AGAIN(96000));
  b.toolStart(KEY); b.toolStart(KEY); b.toolStart(KEY);
  const kept = [40000, 40000, 40000].map(n => size(b.fit(KEY, 'web_browser_extract', result(n)) || result(n))).reduce((a, n) => a + n, 0);
  assert.ok(gatewaySeesAll(66400, kept, 96000) < GATEWAY_BUDGET, `the gateway's own count stays under its budget: ${gatewaySeesAll(66400, kept, 96000)}`);
  assert.ok(gatewaySeesAll(66400, 55000, 96000) > GATEWAY_BUDGET, 'what 0.59.20 let through here was over it');
  // Under the 200,000 cap the same reply reads all three whole.
  const c = clocked().b; c.setCap(KEY, 200000); c.beginRead(KEY, [owner('review')]); c.noteInput(KEY, {systemPrompt: 'x'.repeat(96000), tools: [], historyMessages: [], prompt: 'review'});
  c.noteUsage(KEY, {contextUsage: {promptTokens: 66000}, output: 400});
  c.toolStart(KEY); c.toolStart(KEY); c.toolStart(KEY);
  assert.deepEqual([30000, 30000, 30000].map(n => (c.fit(KEY, 'web_browser_extract', result(n)) || result(n)).content[0].text.length), [30000, 30000, 30000], 'none is shortened');
  assert.ok(gatewaySeesAll(66400, 90000, 96000) < 180000 - 20000);
  c.shrunk(KEY); assert.equal(c.again(KEY), 0, 'after a compaction no count of the provider is left');
});
