import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { QuietEnd, registerQuietEnd, closing, wordless, SIGN } from './quietend.mjs';

const KEY = 'agent:main:main', CTX = { agentId: 'main', sessionKey: KEY }, OWNER = '100000001';
process.env.PROCURATOR_OWNER_ID ||= OWNER;
const LINE = 'The tool run finished, but no final summary was produced. I did not repeat any completed actions.';
const OTHER = 'I finished the turn, but it did not produce a visible reply. Please try again, or start a new session if this keeps happening.';
const card = { content: [{ type: 'text', text: JSON.stringify({ id: 'c7', status: 'reviewed', review_delivered_to_owner: true }) }] };
function rig() {
  const hooks = {}, calls = [];
  registerQuietEnd({ on: (n, f) => { hooks[n] = f; } }, { call: async (...a) => { calls.push(a); return { ok: true }; } });
  return { hooks, calls, start: (runId = 'r1') => hooks.before_prompt_build({ runId }, CTX), tool: (toolName, result, error) => hooks.after_tool_call({ toolName, result, error }, CTX),
    sent: (content, more = {}) => hooks.message_sent({ to: 'telegram:' + OWNER, content, success: true, messageId: '4711', ...more }, { channelId: 'telegram', sessionKey: KEY }) };
}

test('after a card the sign and both gateway lines are taken out of the chat', async () => {
  for (const said of [SIGN, SIGN + '\n', '👆🏼', LINE, OTHER]) {
    const r = rig(); r.start(); r.tool('web_browser_snapshot', { content: [] }); r.tool('web_browser_review', card);
    await r.sent(said); assert.deepEqual(r.calls, [['chat_line', { message_id: '4711' }, true]], said);
  }
});
test('a file that went into the chat counts, an email that was sent does not', async () => {
  let r = rig(); r.start(); r.tool('chat_send_file', { content: [{ type: 'text', text: '{"sent":true}' }] }); await r.sent(LINE); assert.equal('text' in r.calls[0][1], false);
  r = rig(); r.start(); r.tool('mail_send', { content: [{ type: 'text', text: '{"sent":true}' }] }); await r.sent(LINE); assert.match(r.calls[0][1].text, /What ran: /);
});
test('when nothing reached him the line becomes what was done, and nothing is said to be done again', async () => {
  const r = rig(); r.start(); r.tool('web_read', { content: [] }); r.tool('web_read', { content: [] }); r.tool('web_task_step', { content: [{ type: 'text', text: '{"review_delivered_to_owner":false}' }] });
  await r.sent(LINE);
  assert.deepEqual(r.calls[0].slice(0, 1).concat(r.calls[0][2]), ['chat_line', true]);
  assert.equal(r.calls[0][1].text, 'I stopped there without a closing answer. What ran: task step; 2 page reads or lookups. Ask me for the result and I answer from it, without doing it again.');
  assert.equal(closing(undefined), 'I ended that reply without an answer. Please send it again.');
});
test('a card of an earlier reply does not count for this one; the same reply\'s next model call keeps it', async () => {
  const r = rig(); r.start('r1'); r.tool('web_browser_review', card); r.start('r1'); await r.sent(LINE); assert.equal('text' in r.calls[0][1], false);
  r.hooks.before_dispatch({ content: 'and now something else' }, CTX);                      // the owner wrote: a new reply
  r.start('r2'); await r.sent(LINE); assert.equal(r.calls[1][1].text, closing(undefined));
});
test('a tool that failed delivered nothing', async () => {
  const r = rig(); r.start(); r.tool('web_browser_review', card, 'socket closed'); await r.sent(LINE); assert.match(r.calls[0][1].text, /Please send it again/);
});
test('ordinary answers, other chats and failed sends are left alone', async () => {
  const r = rig(); r.start(); r.tool('web_browser_review', card);
  for (const said of ['The card is above. ' + SIGN, 'It said: "' + LINE + '" because …', 'Done.', '']) await r.sent(said);
  await r.sent(LINE, { success: false }); await r.sent(LINE, { messageId: undefined });
  await r.hooks.message_sent({ to: 'x', content: LINE, success: true, messageId: '1' }, { channelId: 'telegram', conversationId: '999' });
  assert.deepEqual(r.calls, []);
  assert.equal(wordless(null), false);
});
test('only the owner\'s chat is counted, and only a few replies are kept', () => {
  const r = rig(); r.hooks.before_prompt_build({ runId: 'x' }, { agentId: 'health', sessionKey: 'agent:health:main' });
  const s = new QuietEnd(); for (let i = 0; i < 40; i++) s.start('k' + i, 'r'); assert.equal(s.turns.size, 12);
});
test('it is registered, watches message_sent only, and a card asks for the sign', () => {
  const read = f => fs.readFileSync(new URL(f, import.meta.url), 'utf8');
  assert.match(read('./index.mjs'), /registerQuietEnd\(api,\{call:broker,state:/);
  assert.doesNotMatch(read('./quietend.mjs'), /on\('(?:message_sending|reply_payload_sending)'/);
  assert.match(read('../web/broker.py'), /end this turn with exactly 👆 and nothing else/);
});

// Dec 28, 10:47 to 10:50 AM, the owner's chat on GPT-6.1 Terra: "I ended that reply without an answer. Please send it again." three times,
// each right after a card. Gateway log: "settled-turn finalization completed without a visible answer … attempts=2/2 — using terminal fallback reply".
test('0.59.21: the gateway asks a wordless model again and builds the prompt anew; the card that went out before is not forgotten', async () => {
  const r = rig(); r.hooks.before_dispatch({ content: 'help me contact Apple developer support' }, CTX);
  r.start('r1'); r.tool('web_task_review', card);
  r.start('r1:finalize-1'); r.start(undefined);                                              // asked again, twice, with its tools off
  await r.sent(OTHER); assert.deepEqual(r.calls, [['chat_line', { message_id: '4711' }, true]], 'taken out: the card is the answer');
  const w = rig(); w.hooks.before_dispatch({ content: 'read these two pages' }, CTX); w.start('r1'); w.tool('web_read', { content: [] }); w.start('r1b');
  await w.sent(LINE); assert.match(w.calls[0][1].text, /What ran: 1 page read or lookup/, 'what the first asking did is still told');
});
test('0.59.21: a turn PROCURATOR started itself that did nothing and said nothing leaves no line; one that did something still says what', async () => {
  const r = rig(); r.hooks.before_dispatch({ content: 'contact Apple' }, CTX); r.start('r1'); r.tool('web_read', { content: [] });
  r.start('procurator-run:task:19847027a5f34733:activate:19847027a5f34733:my7gdw61');         // the wake after the approval: not the same reply
  await r.sent(OTHER); assert.deepEqual(r.calls, [['chat_line', { message_id: '4711' }, true]]);
  const d = rig(); d.start('procurator-run:task:1:activate:1:x'); d.tool('web_task_step', { content: [{ type: 'text', text: '{}' }] });
  await d.sent(OTHER); assert.match(d.calls[0][1].text, /What ran: task step/);
  const o = rig(); o.hooks.before_dispatch({ content: 'hello?' }, CTX); o.start('r9'); await o.sent(OTHER); assert.equal(o.calls[0][1].text, closing(undefined), 'his own message with no answer is still told');
});

// 0.59.24 (Dec 30, the owner: a task card at 1:49 PM and, in the same minute, "I ended that reply without an answer. Please send it again.").
// A reply was "the same reply" for four minutes counted from its FIRST model call. Work on a page before the card often takes longer;
// the gateway then asked the wordless model again under a new run id, that counted as a new reply, and the card was forgotten.
test('0.59.24: a reply that worked for more than four minutes before its card is still the same reply when the gateway asks again', async () => {
  let clock = 1_000_000; const hooks = {}, calls = [];
  registerQuietEnd({ on: (n, f) => { hooks[n] = f; } }, { state: new QuietEnd({ now: () => clock }), call: async (...a) => { calls.push(a); return { ok: true }; } });
  const sent = content => hooks.message_sent({ to: 'telegram:' + OWNER, content, success: true, messageId: '4711' }, { channelId: 'telegram', sessionKey: KEY });
  hooks.before_dispatch({ content: 'fill in the contact form' }, CTX);
  hooks.before_prompt_build({ runId: 'r1' }, CTX);
  clock += 3 * 60000; hooks.after_tool_call({ toolName: 'web_browser_snapshot', result: { content: [] } }, CTX); hooks.before_prompt_build({ runId: 'r1' }, CTX);
  clock += 3 * 60000; hooks.after_tool_call({ toolName: 'web_task_review', result: card }, CTX);                  // the card, six minutes in
  clock += 5000; hooks.before_prompt_build({ runId: 'r1:finalize-1' }, CTX); hooks.before_prompt_build({ runId: undefined }, CTX);
  await sent(OTHER);
  assert.deepEqual(calls, [['chat_line', { message_id: '4711' }, true]], 'taken out: the card is the answer');
});
test('0.59.24: a reply long after the last one, with no message of the owner between, is a new reply', async () => {
  let clock = 1_000_000; const hooks = {}, calls = [];
  registerQuietEnd({ on: (n, f) => { hooks[n] = f; } }, { state: new QuietEnd({ now: () => clock }), call: async (...a) => { calls.push(a); return { ok: true }; } });
  hooks.before_prompt_build({ runId: 'r1' }, CTX); hooks.after_tool_call({ toolName: 'web_task_review', result: card }, CTX);
  clock += 11 * 60000; hooks.before_prompt_build({ runId: 'r2' }, CTX);
  await hooks.message_sent({ to: 'telegram:' + OWNER, content: OTHER, success: true, messageId: '4712' }, { channelId: 'telegram', sessionKey: KEY });
  assert.equal(calls[0][1].text, closing(undefined));
});

// 0.60.1 (Jan 1 2027): twice in one evening "I ended that reply without an answer. Please send it again." right after a browser card. The run's
// hooks belong to one registration of the plugin and the report of a sent message may go to another, which knew nothing of the card.
test('0.60.1: two registrations share one memory of the reply', async () => {
  const state = new QuietEnd(), calls = [], call = async (...a) => { calls.push(a); return { ok: true }; }, one = {}, two = {};
  registerQuietEnd({ on: (n, f) => { one[n] = f; } }, { state, call }); registerQuietEnd({ on: (n, f) => { two[n] = f; } }, { state, call });
  one.before_dispatch({ content: 'yes, sign online' }, CTX); one.before_prompt_build({ runId: 'r1' }, CTX); one.after_tool_call({ toolName: 'web_browser_review', result: card }, CTX);
  await two.message_sent({ to: 'telegram:' + OWNER, content: LINE, success: true, messageId: '4711' }, { channelId: 'telegram', conversationId: OWNER });   // and it names no session
  assert.deepEqual(calls, [['chat_line', { message_id: '4711' }, true]]);
  const index = fs.readFileSync(new URL('./index.mjs', import.meta.url), 'utf8'); assert.match(index, /Symbol\.for\('procurator\.quietend'\)/);
});
test('0.60.1: nothing is known of the reply: a bare sign goes, and for the gateway\'s line the broker, which sent the card, decides', async () => {
  const r = rig(); await r.sent(SIGN); assert.deepEqual(r.calls[0], ['chat_line', { message_id: '4711' }, true]);
  await r.sent(LINE); assert.deepEqual(r.calls[1], ['chat_line', { message_id: '4711', text: closing(undefined), unless_card: true }, true]);
  const w = rig(); w.start(); w.tool('web_read', { content: [] }); await w.sent(SIGN); assert.match(w.calls[0][1].text, /What ran: 1 page read/, 'a reply that read and sent nothing still says so');
});
