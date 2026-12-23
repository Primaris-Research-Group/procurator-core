// 0.59.2: an answer the gateway could not confirm in Telegram is sent again (delivery.mjs). The events below have the shape
// OpenClaw 2026.10.9's Telegram channel gives a plugin: message_sent carries {to, content, success, error} with the context
// {channelId: 'telegram', conversationId} and no session; agent_end carries the run's messages with the chat's session.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { registerDeliveryGuard, ALARM, PENDING, HEADER, LOST, PAGE, WAITS_MS, ROUNDS, WATCH_MS, sameText, words, pages, retryAfterMs, reasonLine, toOwnerChat } from './delivery.mjs';
import { tr, keep, stripKeep, KEEP_OPEN } from './i18n.mjs';

const CHAT = 'agent:main:telegram:direct:1', OWNER = '1';
const ALARM_TEXT = "I couldn't confirm the reply reached Telegram. Check OpenClaw chat history for the answer before retrying the task.";
const ALARM_NOT_SENT = "I couldn't send the reply to Telegram. Check OpenClaw chat history for the answer and the Gateway logs for the delivery error.";
const PENDING_TEXT = 'I couldn\u2019t confirm whether my previous reply reached this chat, so I won\u2019t resend it automatically. Please ask for any missing remainder.';
const ANSWER = 'Yes. The Project Harbor summary from last week is in your library as "Project Harbor summary".\n\n**Main points**\n1. Scope and owners.\n2. Open questions for the vendor.';

function rig({ gateway = async () => { }, broker = async () => ({ sent: true }), dir = null, keepWith = t => String(t), isSystemText = t => /^\[PROCURATOR wake\]/.test(t) } = {}) {
  const hooks = {}, sends = [], brokered = [];
  let t = 1_800_000_000_000; const timers = [];
  const api = { on: (name, fn, opts) => { assert.ok(opts?.registrationId, name + ' has a registration id'); hooks[name] = fn; } };
  const state = { turns: [], sent: [], failed: null, log: [], recovering: false };
  const guard = registerDeliveryGuard(api, {
    notify: async (message, key) => { await gateway(message, key, sends.length); sends.push({ message, key }); },
    call: async (action, args, priv) => { await broker(action, args, priv, brokered.length); brokered.push({ action, args, priv }); return { sent: true }; },
    dir, keep: keepWith, isSystemText, now: () => t, owner: () => OWNER, state,
    setTimer: (fn, ms) => { timers.push({ at: t + ms, fn }); },
  });
  const tick = () => new Promise(r => setImmediate(r));
  // Time moves; what came due runs in order, and what those start is given its turn.
  const advance = async ms => {
    const end = t + ms;
    for (;;) {
      await tick(); await tick();
      timers.sort((a, b) => a.at - b.at);
      if (!timers.length || timers[0].at > end) break;
      const next = timers.shift(); t = Math.max(t, next.at); next.fn();
    }
    t = end; await tick(); await tick();
  };
  const turnStart = (runId = 'r1', prompt = 'Do you still have the summary?') => hooks.before_prompt_build({ runId, prompt }, { agentId: 'main', sessionKey: CHAT });
  const turnEnd = (reply = ANSWER, runId = 'r1', success = true, asked = 'Do you still have the summary?') => hooks.agent_end({ runId, success, messages: [{ role: 'user', content: asked }, { role: 'assistant', content: [{ type: 'text', text: reply }] }] }, { agentId: 'main', sessionKey: CHAT });
  const sent = (content, more = {}, ctx = { channelId: 'telegram', conversationId: OWNER }) => hooks.message_sent({ to: ctx.conversationId, content, success: true, ...more }, ctx);
  return { hooks, sends, brokered, state, guard, advance, turnStart, turnEnd, sent, kinds: () => state.log.map(r => r.kind), now: () => t, last: () => state.turns.at(-1) };
}

test('the gateway\'s two alarms and its "won\'t resend" notice are recognised, with either apostrophe, and nothing else is', () => {
  for (const s of [ALARM_TEXT, ALARM_NOT_SENT, ALARM_TEXT.replace("'", '\u2019')]) assert.ok(ALARM.test(s), s);
  assert.ok(PENDING.test(PENDING_TEXT)); assert.ok(PENDING.test(PENDING_TEXT.replaceAll('\u2019', "'")));
  for (const s of ['I could not confirm the booking by phone.', 'Telegram is connected.', ANSWER, HEADER]) { assert.ok(!ALARM.test(s), s); assert.ok(!PENDING.test(s), s); }
  assert.ok(!ALARM.test(PENDING_TEXT)); assert.ok(!PENDING.test(ALARM_TEXT));
});

test('an answer that quotes the alarm or the notice (the owner asks what the line means) is an answer: delivered, never sent twice', async () => {
  for (const answer of ['That line, "' + ALARM_TEXT + '", comes from the chat system.', 'It said: ' + PENDING_TEXT + ' The answer is above.', '> ' + ALARM_TEXT + '\n\nTelegram gave no receipt.']) {
    for (const sentFirst of [false, true]) {
      const r = rig();
      r.turnStart(); if (sentFirst) r.sent(answer); r.turnEnd(answer); if (!sentFirst) r.sent(answer);
      await r.advance(WATCH_MS + 10);
      assert.equal(r.sends.length, 0, answer); assert.equal(r.last().confirmed, true); assert.deepEqual(r.kinds(), []);
    }
    const failed = rig();                                  // such an answer that was itself refused is still the message to send again
    failed.turnStart(); failed.turnEnd(answer); failed.sent(answer, { success: false, error: 'socket hang up' }); failed.sent(ALARM_TEXT);
    await failed.advance(10);
    assert.deepEqual(failed.sends.map(s => s.message), [HEADER + '\n\n' + answer]);
  }
});

test('a sent message is compared with the answer by its words, whatever the marks; pages; Telegram\'s wait; a reason has no token', () => {
  assert.ok(sameText('<b>Main points</b> of the summary are these: scope, owners and the open questions', '**Main points** of the summary are these: scope, owners and the open questions'));
  assert.ok(sameText(ANSWER, ANSWER + '\n'));
  assert.ok(sameText('OK.', 'ok'));
  assert.ok(!sameText('OK.', 'OK, and here is the long version of the answer you asked for.'));       // a short message is the answer only when it is all of it
  assert.ok(!sameText('Google sources: https://example.com/a', ANSWER));
  const long = Array.from({ length: 40 }, (_, i) => `Paragraph ${i + 1}. ` + 'word '.repeat(60).trim() + '.').join('\n\n');
  const pg = pages(long);
  assert.ok(pg.length >= 3 && pg.every(p => p.length <= PAGE));
  assert.equal(words(pg.join('\n\n')), words(long));                                                  // nothing lost, nothing twice
  assert.ok(sameText(words(pg[0]).slice(0, 200), long) && sameText(words(pg[2]).slice(0, 200), long)); // a first page and a later page are the answer's
  assert.deepEqual(pages('x'.repeat(PAGE * 2 + 10)).map(p => p.length), [PAGE, PAGE, 10]);            // no place to cut: cut at the limit
  assert.deepEqual(pages('  '), []);
  assert.equal(retryAfterMs("GrammyError: Call to 'sendMessage' failed! (429: Too Many Requests: retry after 17)"), 18000);
  assert.equal(retryAfterMs('{"parameters":{"retry_after":5}}'), 6000);
  assert.equal(retryAfterMs('retry after 9000'), 90000);
  assert.equal(retryAfterMs('socket hang up'), 0);
  const made = 'bot' + '1234567890' + ':' + 'Ab-_'.repeat(9);                                          // the shape of a bot token, built here
  assert.equal(reasonLine(new Error('POST https://api.telegram.org/' + made + '/sendMessage\n timed out')), 'POST https://api.telegram.org/bot<token>/sendMessage timed out');
});

test('only the owner\'s own chat counts, sent or failed', () => {
  const owner = () => OWNER;
  assert.ok(toOwnerChat({ to: OWNER, success: false }, { channelId: 'telegram', conversationId: OWNER }, owner));
  assert.ok(toOwnerChat({}, { sessionKey: CHAT }, owner));
  assert.ok(!toOwnerChat({ to: '2' }, { channelId: 'telegram', conversationId: '2' }, owner));
  assert.ok(!toOwnerChat({ to: OWNER }, { channelId: 'whatsapp', conversationId: OWNER }, owner));
  assert.ok(!toOwnerChat({}, { sessionKey: 'agent:main:deepwork-T-9' }, owner));
  assert.ok(!toOwnerChat({ to: OWNER }, { channelId: 'telegram', conversationId: OWNER }, () => null));
});

test('Dec 23: the answer was written, the chat showed only the alarm. The answer is sent again, once, under a heading', async () => {
  const r = rig();
  r.turnStart(); r.turnEnd();
  r.sent(ALARM_TEXT);
  await r.advance(10);
  assert.equal(r.sends.length, 1);
  assert.equal(r.sends[0].message, HEADER + '\n\n' + ANSWER);
  assert.equal(r.sends[0].key, 'procurator-redeliver:r1:0');
  assert.equal(r.brokered.length, 0);
  r.sent(r.sends[0].message);                              // the gateway reports the resend itself: not taken for anything
  r.sent(ALARM_TEXT);                                      // the same alarm reported twice
  await r.advance(60000);
  assert.equal(r.sends.length, 1);
  assert.deepEqual(r.kinds(), ['alarm', 'resent', 'alarm', 'alarm-nothing-to-resend']);
  assert.equal(r.state.log.at(-1).confirmed, false);
  assert.ok(!JSON.stringify(r.state.log).includes('Harbor'));   // the log has no words of an answer
});

test('the other wording ("couldn\'t send") is treated the same', async () => {
  const r = rig();
  r.turnStart(); r.turnEnd(); r.sent(ALARM_NOT_SENT);
  await r.advance(10);
  assert.equal(r.sends.length, 1);
  assert.equal(r.state.log[0].wording, 'not sent');
});

test('the alarm can come before the turn\'s end is reported: the answer is waited for, then sent', async () => {
  const r = rig();
  r.turnStart();
  r.sent(ALARM_TEXT);
  await r.advance(1000);
  assert.equal(r.sends.length, 0);
  r.turnEnd();
  await r.advance(WAITS_MS[1]);
  assert.equal(r.sends.length, 1);
  assert.match(r.sends[0].message, /Project Harbor summary/);
});

test('an answer the gateway reported delivered is never sent again', async () => {
  const r = rig();
  r.turnStart(); r.turnEnd();
  r.sent(ANSWER);                                          // the finalized preview, reported with the answer's own text
  assert.equal(r.last().confirmed, true);
  r.sent(ALARM_TEXT);
  await r.advance(20000);
  assert.equal(r.sends.length + r.brokered.length, 0);
  assert.deepEqual(r.kinds(), ['alarm', 'alarm-nothing-to-resend']);

  const early = rig();                                     // reported before the turn's end
  early.turnStart(); early.sent('<b>Yes.</b> The Project Harbor summary from last week is in your library as &quot;Project Harbor summary&quot;.'); early.turnEnd();
  assert.equal(early.last().confirmed, true);
});

test('an older answer is not sent under a new alarm', async () => {
  const r = rig();
  r.turnStart(); r.turnEnd();
  await r.advance(10 * 60000);                             // ten minutes later, with no turn in between
  r.sent(ALARM_TEXT);
  await r.advance(20000);
  assert.equal(r.sends.length, 1);
  assert.equal(r.sends[0].message, LOST);                  // said plainly instead
  assert.ok(r.kinds().includes('answer-not-at-hand'));
});

test('a turn PROCURATOR started itself (a reminder, a wake) between the answer and its alarm is never taken for the alarm\'s turn', async () => {
  const r = rig();
  r.turnStart('r1'); r.turnEnd(ANSWER, 'r1');
  r.turnStart('w1', '[PROCURATOR wake] A reminder is due: call the pharmacy.');   // a queued wake starts as soon as the run ended
  r.sent(ALARM_TEXT);                                                             // ... and only then the alarm for r1 is reported
  await r.advance(10);
  assert.equal(r.sends.length, 1);
  assert.equal(r.sends[0].key, 'procurator-redeliver:r1:0');
  r.turnEnd('Reminder: call the pharmacy.', 'w1', true, '[PROCURATOR wake] A reminder is due: call the pharmacy.');
  await r.advance(WATCH_MS + 10);
  assert.equal(r.sends.length, 1);

  const only = rig();                                      // an alarm with only a wake's turn at hand: that answer is not sent as "my last answer"
  only.turnStart('w1', '[PROCURATOR wake] Morning brief.'); only.turnEnd('Your brief …', 'w1', true, '[PROCURATOR wake] Morning brief.');
  only.sent(ALARM_TEXT);
  await only.advance(WAITS_MS.at(-1) + 10);
  assert.deepEqual(only.sends.map(x => x.message), [LOST]);
});

test('the end of a turn whose start was not seen is still found when it is reported after the alarm', async () => {
  const r = rig();
  r.sent(ALARM_TEXT);
  await r.advance(800);
  r.turnEnd(ANSWER, 'r7');
  await r.advance(WAITS_MS[1]);
  assert.equal(r.sends.length, 1);
  assert.equal(r.sends[0].key, 'procurator-redeliver:r7:0');
});

test('when the gateway refuses the resend, the broker sends it; when both refuse, Telegram\'s wait is kept and it is tried again', async () => {
  const viaBroker = rig({ gateway: async () => { throw new Error('gateway timeout'); } });
  viaBroker.turnStart(); viaBroker.turnEnd(); viaBroker.sent(ALARM_TEXT);
  await viaBroker.advance(10);
  assert.equal(viaBroker.sends.length, 0);
  assert.deepEqual(viaBroker.brokered.map(b => [b.action, b.priv]), [['owner_message', true]]);
  assert.equal(viaBroker.brokered[0].args.text, HEADER + '\n\n' + ANSWER);
  assert.equal(viaBroker.state.log.at(-1).via, 'broker');

  let n = 0;
  const flood = rig({ gateway: async () => { if (n++ < 1) throw new Error('429: Too Many Requests: retry after 7'); }, broker: async () => { throw new Error('HTTP Error 429'); } });
  flood.turnStart(); flood.turnEnd(); flood.sent(ALARM_TEXT);
  await flood.advance(7000);
  assert.equal(flood.sends.length, 0);                     // still inside Telegram's wait (the first round also waits its own 15 s)
  await flood.advance(9000);
  assert.equal(flood.sends.length, 1);
  assert.equal(flood.sends[0].key, 'procurator-redeliver:r1:0:r2');   // the second round, under its own key
  assert.equal(flood.state.log.at(-1).kind, 'resent');
});

test('after three refused rounds it is logged, and the "won\'t resend" notice gets one more attempt, not a third', async () => {
  let up = false;
  const r = rig({ gateway: async () => { if (!up) throw new Error('fetch failed'); }, broker: async () => { throw new Error('Review delivery unconfirmed.'); } });
  r.turnStart(); r.turnEnd(); r.sent(ALARM_TEXT);
  await r.advance(15000 * (1 + 2 + 3) + 1000);
  assert.equal(r.sends.length, 0);
  assert.equal(r.brokered.length, 0);
  assert.deepEqual(r.kinds(), ['alarm', 'resend-failed', 'no-delivery-report']);
  assert.equal(r.last().resent, null);
  up = true;
  r.turnStart('r2'); r.sent(PENDING_TEXT);
  await r.advance(10);
  assert.equal(r.sends.length, 1);
  assert.equal(r.sends[0].key, 'procurator-redeliver:r1:t1:0');      // a new attempt has a new key
  assert.equal(ROUNDS, 3);
});

test('no alarm was reported (it replaced the preview in place): the "won\'t resend" notice before the next reply sends the answer of the turn before', async () => {
  const r = rig();
  r.turnStart('r1'); r.turnEnd(ANSWER, 'r1');
  await r.advance(3 * 3600000);                            // the owner writes again three hours later
  r.turnStart('r2');
  r.sent(PENDING_TEXT);
  await r.advance(10);
  assert.equal(r.sends.length, 1);
  assert.equal(r.sends[0].message, HEADER + '\n\n' + ANSWER);
  r.turnEnd('Here is the rest.', 'r2'); r.sent('Here is the rest.');
  await r.advance(WATCH_MS + 10);
  assert.equal(r.sends.length, 1);                         // the new turn's own answer is not touched
  assert.deepEqual(r.kinds(), ['no-delivery-report', 'pending-notice', 'resent']);

  const already = rig();                                   // the alarm already led to a resend: the notice adds nothing
  already.turnStart('r1'); already.turnEnd(ANSWER, 'r1'); already.sent(ALARM_TEXT);
  await already.advance(10);
  already.turnStart('r2'); already.sent(PENDING_TEXT);
  await already.advance(10);
  assert.equal(already.sends.length, 1);
});

test('even the alarm was refused (a flood wait): the answer is sent after Telegram\'s wait, and the refusal is logged with its reason', async () => {
  const r = rig();
  r.turnStart(); r.turnEnd();
  r.sent(ANSWER, { success: false, error: "Call to 'sendMessage' failed! (429: Too Many Requests: retry after 12)" });
  r.sent(ALARM_TEXT, { success: false, error: 'Too Many Requests: retry after 11 (flood wait active; request not sent)' });
  await r.advance(12000);
  assert.equal(r.sends.length, 0);
  await r.advance(1500);
  assert.equal(r.sends.length, 1);
  const failed = r.state.log.filter(x => x.kind === 'send-failed');
  assert.equal(failed.length, 2);
  assert.match(failed[0].error, /429: Too Many Requests: retry after 12/);
  assert.equal(failed[1].alarm, true);
  assert.equal(r.state.log.at(-1).reason, 'alarm-not-sent');
});

test('no turn to take the answer from: the message the gateway reported as failed is sent; with neither, the owner is told to ask again', async () => {
  const r = rig();
  r.sent('The claim was filed on Dec 2; the insurer has asked for two more documents before it can decide.', { success: false, error: 'socket hang up' });
  r.sent(ALARM_TEXT);
  await r.advance(WAITS_MS.at(-1) + 10);
  assert.equal(r.sends.length, 1);
  assert.match(r.sends[0].message, /^Telegram did not confirm my last answer, so here it is again[^\n]*\n\nThe claim was filed on Dec 2/);
  r.sent(ALARM_TEXT);                                      // a second alarm does not send the same failed message again
  await r.advance(WAITS_MS.at(-1) + 10);
  assert.equal(r.sends.length, 2);
  assert.equal(r.sends[1].message, LOST);
});

test('a long answer is sent again whole, in pages, in order', async () => {
  const long = Array.from({ length: 30 }, (_, i) => `Section ${i + 1}. ` + 'detail '.repeat(55).trim() + '.').join('\n\n');
  const r = rig();
  r.turnStart(); r.turnEnd(long); r.sent(ALARM_TEXT);
  await r.advance(10);
  assert.ok(r.sends.length >= 3);
  assert.ok(r.sends.every(s => s.message.length <= 4096));
  assert.ok(r.sends[0].message.startsWith(HEADER + '\n\nSection 1.'));
  assert.equal(words(r.sends.map((s, i) => i ? s.message : s.message.slice(HEADER.length)).join('\n\n')), words(long));
  assert.deepEqual(r.sends.map(s => s.key), r.sends.map((_, i) => 'procurator-redeliver:r1:' + i));
  assert.equal(r.state.log.at(-1).pages, r.sends.length);
});

test('other chats, background tasks and silent turns are left alone', async () => {
  const r = rig();
  r.turnStart(); r.turnEnd();
  r.sent(ALARM_TEXT, {}, { channelId: 'telegram', conversationId: '999' });                 // a family member's chat on a shared bot
  r.hooks.message_sent({ content: ALARM_TEXT, success: true }, { sessionKey: 'agent:main:deepwork-T-12' });
  r.hooks.agent_end({ runId: 'j', messages: [{ role: 'assistant', content: 'A background result.' }] }, { agentId: 'main', sessionKey: 'agent:main:deepwork-T-12' });
  await r.advance(20000);
  assert.equal(r.sends.length, 0);
  assert.equal(r.last().text, ANSWER);

  const silent = rig();
  silent.turnStart(); silent.turnEnd('NO_REPLY');
  assert.equal(silent.last().text, '');
  await silent.advance(WATCH_MS + 10);
  assert.deepEqual(silent.kinds(), []);
});

test('a turn with no delivery report is noted in the log, and nothing is sent', async () => {
  const r = rig();
  r.turnStart(); r.turnEnd();
  await r.advance(WATCH_MS + 10);
  assert.deepEqual(r.kinds(), ['no-delivery-report']);
  assert.equal(r.sends.length + r.brokered.length, 0);
});

test('turns with no delivery report are noted five times, then not again until a delivery is reported', async () => {
  const r = rig();
  for (let i = 1; i <= 7; i++) { r.turnStart('r' + i); r.turnEnd('Answer number ' + i + ' with enough words to be compared.', 'r' + i); await r.advance(WATCH_MS + 10); }
  assert.equal(r.kinds().filter(k => k === 'no-delivery-report').length, 5);
  assert.match(r.state.log.at(-1).quiet, /not logged until/);
  r.turnStart('r8'); r.turnEnd('Answer number 8 with enough words to be compared.', 'r8'); r.sent('Answer number 8 with enough words to be compared.');
  r.turnStart('r9'); r.turnEnd('Answer number 9 with enough words to be compared.', 'r9'); await r.advance(WATCH_MS + 10);
  assert.equal(r.kinds().filter(k => k === 'no-delivery-report').length, 6);
  assert.equal(r.sends.length + r.brokered.length, 0);
});

test('in Spanish the heading is translated and the answer is left exactly as it was written', async () => {
  const r = rig({ keepWith: t => keep(t, 'es') });
  const reply = 'Sí. El resumen del Proyecto Harbor sigue en su biblioteca.\nStopped: the request in this chat.';   // a line the catalogue knows, quoted by the answer
  r.turnStart(); r.turnEnd(reply); r.sent(ALARM_TEXT);
  await r.advance(10);
  assert.ok(r.sends[0].message.includes(KEEP_OPEN));
  const shown = stripKeep(tr(r.sends[0].message, 'es'));
  assert.equal(shown, 'Telegram no confirm\u00f3 mi \u00faltima respuesta, as\u00ed que aqu\u00ed va de nuevo (puede que la vea dos veces):\n\n' + reply);
  r.sent(shown);                                           // the gateway reports the Spanish resend: recognised as this module's own
  assert.equal(r.state.sent.length, 0);
  assert.match(stripKeep(tr(LOST, 'es')), /^Telegram no confirm\u00f3 mi \u00faltima respuesta y ya no tengo su texto/);
});

test('the log is also a file of reasons and lengths, never of answers', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'delivery-'));
  try {
    const r = rig({ dir });
    r.turnStart(); r.turnEnd();
    r.sent(ANSWER, { success: false, error: 'timed out after 30000ms' });
    r.sent(ALARM_TEXT);
    await r.advance(10);
    const rows = fs.readFileSync(path.join(dir, 'delivery-log.jsonl'), 'utf8').trim().split('\n').map(l => JSON.parse(l));
    assert.deepEqual(rows.map(x => x.kind), ['send-failed', 'alarm', 'resent']);
    assert.equal(rows[0].error, 'timed out after 30000ms');
    assert.equal(rows[0].chars, ANSWER.length);
    assert.equal(rows[2].chars, ANSWER.length);
    assert.ok(!JSON.stringify(rows).includes('Harbor'));
    assert.equal(fs.statSync(path.join(dir, 'delivery-log.jsonl')).mode & 0o777, 0o600);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

test('it is wired in, packaged, and rewrites nothing on the way out', () => {
  const here = new URL('./', import.meta.url);
  const index = fs.readFileSync(new URL('index.mjs', here), 'utf8');
  assert.match(index, /import \{registerDeliveryGuard\} from '\.\/delivery\.mjs';/);
  assert.match(index, /registerDeliveryGuard\(api,\{call:broker,keep,isSystemText,dir:/);
  assert.ok(JSON.parse(fs.readFileSync(new URL('package.json', here), 'utf8')).files.includes('delivery.mjs'));
  const src = fs.readFileSync(new URL('delivery.mjs', here), 'utf8');
  assert.doesNotMatch(src, /on\(\s*['"](message_sending|reply_payload_sending)['"]/);
});
