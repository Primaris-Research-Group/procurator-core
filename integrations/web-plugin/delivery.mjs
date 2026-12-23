// 0.59.2 (Dec 23, owner: "another major and recurring bug … critical"; seen Dec 10, Dec 14 and Dec 23): an answer was written,
// but the chat showed only "I couldn't confirm the reply reached Telegram. Check OpenClaw chat history for the answer before
// retrying the task." That line is the gateway's (OpenClaw 2026.10.9, the pinned version): when the send of a final answer
// ends failed or unconfirmed (a preview send cut off by the final, a timeout after the request left, a flood refusal, a
// restart), the gateway reports it and, by design, never sends the answer again. The answer stayed in the session only.
//
// This module sends it again. It changes nothing on the way out (no message_sending hook: that switches off the Telegram
// preview, see sent.mjs); it only watches what the gateway reports after the fact:
//   - agent_end in the owner's chat: the turn's final answer is kept in memory (never on disk). A turn PROCURATOR started
//     itself (the brief, a reminder, a wake after an approval) is delivered another way and is never the alarm's turn;
//   - message_sent to the owner's chat:
//       · a successful message whose words are the answer's marks the turn as delivered;
//       · the gateway's alarm (either wording), sent or itself refused, starts a resend of that turn's answer;
//       · the gateway's "I won't resend it automatically" notice before the next reply does the same for the turn before it,
//         if nothing was resent yet;
//       · a failed send is written to the delivery log with Telegram's own reason.
// A resend is one message through the gateway's ordinary send, headed so a duplicate explains itself; when the gateway
// refuses, the web broker sends it (owner_message, plain text); when both refuse, it is tried again after Telegram's wait,
// three rounds. One resend per turn. A turn the gateway reported delivered is never resent.
// The log (kinds, reasons and lengths; never an answer's words) is in memory and in delivery-log.jsonl, and each line is
// also printed to the gateway's log as "[procurator-web] delivery: …".
import fs from 'node:fs';
import path from 'node:path';
import { sessionKind, turnFrom } from './recall.mjs';
import { ownerId } from './owner-config.mjs';

// Each is a whole message of its own that starts with these words (bot-message, settleFailedFinalDelivery; PENDING_DELIVERY_NOTICE).
// Only the start counts: an answer that explains the line quotes it, and such an answer was sent a second time.
export const ALARM = /^\s*I couldn['\u2019]t (?:confirm the reply reached|send the reply to) Telegram\. Check OpenClaw chat history/i;
export const PENDING = /^\s*I couldn['\u2019]t confirm whether my previous reply reached this chat, so I won['\u2019]t resend it/i;
export const HEADER = 'Telegram did not confirm my last answer, so here it is again (you may see it twice):';
export const LOST = 'Telegram did not confirm my last answer, and its text is no longer at hand to send again. Please ask me again.';
const OURS = /^(?:Telegram did not confirm my last answer|Telegram no confirm\u00f3 mi \u00faltima respuesta)/i;
const SILENT = /^(?:NO_REPLY|HEARTBEAT_OK)$/;

export const PAGE = 3400;                       // a resent page, under Telegram's 4,096 with room for the heading
export const ALARM_WINDOW_MS = 180000;          // an alarm belongs to a turn that ended at most this long before it
export const PENDING_WINDOW_MS = 24 * 3600000;  // the "won't resend" notice comes with the owner's next message, maybe hours later
export const WAITS_MS = [0, 1500, 5000, 12000]; // an alarm can arrive before its turn's end is reported: looked for this often
export const ROUNDS = 3;                        // tries of one page, each through the gateway and then the broker
export const WATCH_MS = 60000;                  // a turn with no delivery report after this long is noted in the log (nothing is sent)

const STATE = Symbol.for('procurator.delivery');
export function deliveryState() {
  return globalThis[STATE] || (globalThis[STATE] = { turns: [], sent: [], failed: null, log: [], recovering: false });
}

// Words only: the gateway reports a sent message as its source text on one path and as rendered text on another, so marks,
// tags, entities and spacing are left out of the comparison.
export const words = s => String(s ?? '').replace(/<[^>]{0,200}>/g, ' ').replace(/&[a-z#0-9]{2,8};/gi, ' ').replace(/[^\p{L}\p{N}]+/gu, ' ').trim().toLowerCase();
// A sent message is (part of) the answer: the whole of it, its first page, or a later page.
export function sameText(sent, answer) {
  const a = words(sent), b = words(answer);
  if (!a || !b) return false;
  if (a === b) return true;
  const ha = a.slice(0, 80), hb = b.slice(0, 80);
  return (ha.length >= 24 && b.includes(ha)) || (hb.length >= 24 && a.startsWith(hb));
}

// An answer in pages of at most `limit` characters, cut at a paragraph, then a line, then a space.
export function pages(text, limit = PAGE) {
  const out = []; let rest = String(text ?? '').trim();
  while (rest.length > limit) {
    const head = rest.slice(0, limit);
    let cut = head.lastIndexOf('\n\n');
    if (cut < limit * 0.5) cut = head.lastIndexOf('\n');
    if (cut < limit * 0.5) cut = head.lastIndexOf(' ');
    if (cut < limit * 0.5) cut = limit;
    out.push(rest.slice(0, cut).trimEnd()); rest = rest.slice(cut).trimStart();
  }
  if (rest) out.push(rest);
  return out;
}

// Telegram's own wait, when its refusal names one ("Too Many Requests: retry after 17").
export function retryAfterMs(error) {
  const m = /retry[ _]after[^0-9]{0,4}(\d{1,4})/i.exec(String(error ?? ''));
  return m ? Math.min(90, Number(m[1]) + 1) * 1000 : 0;
}
// A reason fit for a log: one line, no bot token, no address with one.
export const reasonLine = e => String(e?.message ?? e ?? '').replace(/bot\d{5,}:[\w-]{20,}/g, 'bot<token>').replace(/\s+/g, ' ').slice(0, 220);

const safeOwner = () => { try { return ownerId(); } catch { return null; } };
// The owner's own chat, whether the send succeeded or not (sent.mjs's ownerChatSent drops failed sends; here they matter).
export function toOwnerChat(event, ctx, owner = safeOwner) {
  const key = ctx?.sessionKey || event?.sessionKey;
  if (key) return sessionKind(key) === 'chat';
  if (ctx?.channelId && ctx.channelId !== 'telegram') return false;
  const to = String(ctx?.conversationId ?? event?.to ?? '');
  const id = owner();
  return !!id && to === String(id);
}

export function registerDeliveryGuard(api, { notify = null, call = null, dir = null, keep = t => String(t ?? ''), isSystemText = () => false, now = Date.now,
  setTimer = (fn, ms) => { const t = setTimeout(fn, ms); t?.unref?.(); return t; }, owner = safeOwner, state = deliveryState() } = {}) {
  const st = state;
  const on = (name, fn, id) => { try { api?.on?.(name, fn, { registrationId: id }); } catch (e) { console.warn('[procurator-web] delivery hook ' + name + ' not registered: ' + (e?.message || e)); } };
  const chat = ctx => ctx?.agentId === 'main' && sessionKind(ctx?.sessionKey) === 'chat';
  const sleep = ms => new Promise(resolve => setTimer(resolve, ms));

  function note(kind, more = {}) {
    const row = { at: new Date(now()).toISOString(), kind, ...more };
    st.log.push(row); while (st.log.length > 60) st.log.shift();
    try { console.warn('[procurator-web] delivery: ' + JSON.stringify(row)); } catch { }
    if (dir) {
      try {
        const file = path.join(dir, 'delivery-log.jsonl');
        try { if (fs.statSync(file).size > 512 * 1024) fs.renameSync(file, file + '.1'); } catch { }
        fs.appendFileSync(file, JSON.stringify(row) + '\n', { mode: 0o600 });
      } catch { }
    }
    return row;
  }

  // One page: the gateway's send (the answer keeps its formatting and waits in the gateway's own flood limiter), then the
  // broker's own send, then again after Telegram's wait.
  async function page(message, key) {
    let wait = 0, last = '';
    for (let round = 1; round <= ROUNDS; round++) {
      if (wait) await sleep(wait);
      if (notify) { try { await notify(message, round === 1 ? key : key + ':r' + round); return 'gateway'; } catch (e) { last = reasonLine(e); wait = Math.max(wait, retryAfterMs(e)); } }
      if (call) { try { await call('owner_message', { text: message }, true); return 'broker'; } catch (e) { last = reasonLine(e); wait = Math.max(wait, retryAfterMs(e)); } }
      wait = Math.max(wait, 15000 * round);
    }
    throw new Error(last || 'no way to send');
  }
  async function resend(turn, reason) {
    turn.resent = now();
    const parts = pages(turn.text);
    const id = String(turn.runId || turn.endedAt || now()) + (turn.tries ? ':t' + turn.tries : '');   // a new key for a new attempt: the gateway remembers keys
    const first = retryAfterMs(st.failed && now() - st.failed.at < ALARM_WINDOW_MS ? st.failed.error : '');
    try {
      if (first) await sleep(first);
      const via = new Set();
      for (let i = 0; i < parts.length; i++) {
        const head = i === 0 ? HEADER + '\n\n' : '';
        via.add(await page(head + keep(parts[i]), 'procurator-redeliver:' + id + ':' + i));
      }
      note('resent', { reason, pages: parts.length, chars: turn.text.length, via: [...via].join('+') });
      return true;
    } catch (e) {
      turn.resent = null; turn.tries = (turn.tries || 0) + 1;
      if (turn.tries >= 2) turn.resent = now();      // given up: the "won't resend" notice does not start a third attempt
      note('resend-failed', { reason, error: reasonLine(e), chars: turn.text.length });
      return false;
    }
  }
  // The turns of the owner's chat, newest last. An answer can be sent again when its turn ended, has words, was not reported
  // delivered, was not resent, and was not started by PROCURATOR itself.
  const mine = t => !!t && !t.wake;
  const owed = t => !!t && !t.open && !!t.text && !t.confirmed && !t.resent && mine(t);
  const newest = test => { for (let i = st.turns.length - 1; i >= 0; i--) if (test(st.turns[i])) return st.turns[i]; return null; };
  const system = text => { try { return !!text && !!isSystemText(text); } catch { return false; } };

  // The gateway's alarm. It follows the end of its own turn, so that turn is the newest one that ended at most three minutes
  // ago. When none ended yet (the end is reported late), the turn that is open now is waited for; no older turn is taken.
  function onAlarm(reason, at) {
    if (st.recovering) return;
    st.recovering = true;
    const ended = newest(t => owed(t) && at - t.endedAt <= ALARM_WINDOW_MS);
    if (ended) { st.recovering = false; void resend(ended, reason); return; }
    // Not ended yet: the turn open now, or (its start not seen) one whose end is reported while this waits.
    const awaited = newest(t => t.open && mine(t));
    const late = () => awaited && !awaited.open ? (owed(awaited) ? awaited : null) : newest(t => owed(t) && t !== awaited && t.endedAt >= at && t.since <= at);
    let i = 0;
    const step = () => {
      try {
        const t = late();
        if (t) { st.recovering = false; void resend(t, reason); return; }
        if (!(awaited && !awaited.open) && ++i < WAITS_MS.length) { setTimer(step, WAITS_MS[i] - WAITS_MS[i - 1]); return; }
        st.recovering = false;
        const last = newest(t => !t.open && mine(t) && at - t.endedAt <= ALARM_WINDOW_MS);
        if (last && (last.confirmed || last.resent)) { note('alarm-nothing-to-resend', { reason, confirmed: !!last.confirmed }); return; }
        // No turn to take the answer from: the message the gateway itself reported as failed, if it was just now.
        const f = st.failed;
        if (f && f.text && !f.used && Math.abs(at - f.at) <= ALARM_WINDOW_MS) { f.used = true; void resend({ text: f.text, endedAt: f.at, runId: 'failed-' + f.at }, reason + ':failed-message'); return; }
        note('answer-not-at-hand', { reason });
        void page(LOST, 'procurator-redeliver-lost:' + at).catch(e => note('resend-failed', { reason: reason + ':notice', error: reasonLine(e) }));
      } catch (e) { st.recovering = false; note('guard-error', { error: reasonLine(e) }); }
    };
    step();
  }

  on('before_prompt_build', (event, ctx) => {
    try {
      if (!chat(ctx)) return;
      const runId = event?.runId ?? ctx?.runId ?? null, t = st.turns[st.turns.length - 1];
      if (t?.open && (runId && t.runId ? t.runId === runId : now() - t.since < 35 * 60000)) return;   // the same turn's next prompt
      if (t?.open) t.open = false, t.endedAt = now(), t.text = t.text || '';                           // its end was never reported
      st.turns.push({ open: true, since: now(), runId, text: null, wake: system(event?.prompt) });
      while (st.turns.length > 8) st.turns.shift();
    } catch { }
  }, 'procurator-delivery-turn-start');

  on('agent_end', (event, ctx) => {
    try {
      if (!chat(ctx)) return;
      const at = now(), runId = event?.runId ?? ctx?.runId ?? null;
      let t = newest(x => x.open && (!runId || !x.runId || x.runId === runId));
      if (!t) { t = { since: at - 15000, runId, wake: false }; st.turns.push(t); while (st.turns.length > 8) st.turns.shift(); }   // its start was not seen
      const said = turnFrom(event), reply = String(said.reply || '').trim();
      Object.assign(t, { open: false, endedAt: at, runId: runId ?? t.runId ?? null, text: SILENT.test(reply) ? '' : reply.slice(0, 60000), ok: event?.success !== false, wake: t.wake || system(said.owner) });
      if (!t.text || t.wake) return;
      if (st.sent.some(s => s.at >= t.since - 2000 && sameText(s.head, t.text))) { t.confirmed = true; st.unreported = 0; }
      // Noted, never acted on. Five in a row with no report between them: said once, then quiet until a report comes.
      else setTimer(() => { try {
        if (t.confirmed || t.resent) return;
        st.unreported = (st.unreported || 0) + 1;
        if (st.unreported <= 5) note('no-delivery-report', { chars: t.text.length, ...(st.unreported === 5 ? { quiet: 'further ones are not logged until a delivery is reported' } : {}) });
      } catch { } }, WATCH_MS);
    } catch { }
  }, 'procurator-delivery-turn-end');

  on('message_sent', (event, ctx) => {
    try {
      if (!toOwnerChat(event, ctx, owner)) return;
      const content = String(event?.content ?? ''), at = now();
      if (OURS.test(content.trimStart())) return;                       // this module's own resend
      if (event?.success === false) {
        note('send-failed', { error: reasonLine(event?.error), chars: content.length, alarm: ALARM.test(content) || undefined });
        if (ALARM.test(content)) { onAlarm('alarm-not-sent', at); return; }     // even the alarm was refused (a flood wait)
        if (!PENDING.test(content)) st.failed = { at, text: content.slice(0, 60000), error: reasonLine(event?.error) };
        return;
      }
      if (ALARM.test(content)) { note('alarm', { wording: /couldn['\u2019]t send/i.test(content) ? 'not sent' : 'not confirmed' }); onAlarm('alarm', at); return; }
      if (PENDING.test(content)) {
        // Sent before the reply to the owner's next message: it is about the newest turn that ended before now.
        const t = newest(x => owed(x) && x.endedAt <= at - 1000 && at - x.endedAt <= PENDING_WINDOW_MS);
        note('pending-notice', { resend: !!t });
        if (t) void resend(t, 'pending-notice');
        return;
      }
      if (!content.trim()) return;
      const head = words(content).slice(0, 200);
      st.sent.push({ at, head }); while (st.sent.length > 30) st.sent.shift();
      for (const t of st.turns) if (!t.open && t.text && !t.confirmed && at - t.endedAt <= 10 * 60000 && sameText(head, t.text)) { t.confirmed = true; st.unreported = 0; }
    } catch { }
  }, 'procurator-delivery-sent');

  return { state: st, note };
}
