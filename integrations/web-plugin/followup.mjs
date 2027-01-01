// 0.51.15 (Nov 27): after an approval, the assistant reports back without being nudged.
//
// What went wrong: the owner approved a browser action with /webapprove outside a task, or approved a vault sign-in on his phone,
// and the assistant said nothing until he sent "?". Its turn had ended while it waited, and nothing woke it.
//
// Now the broker queues each such result (owner_followups: browser action approved outside a task; vault sign-in that ended
// after the owner's approval, unless the assistant already asked for it). This module:
//   1. wakes the assistant in the owner's chat with the result and what to do next;
//   2. watches for a reply to the owner: none within NUDGE_MS -> one reminder wake; none within FALLBACK_MS -> PROCURATOR
//      sends the owner the result line itself, so he is never left without an answer.
// The texts say they come from PROCURATOR, not from a message the owner typed (quality.mjs never routes them as requests).
//
// 0.59.22 (Dec 28, the owner's chat on GPT-6.1 Terra; he: "I need the ai to reply after providing an approval card and this failed
// this morning"). He approved a card, got "Done (action …)", and then nothing: he sent /webshot himself to see the page. The woken
// assistant had ended without words, and the gateway's line for that ("I finished the turn, but it did not produce a visible reply",
// which quietend.mjs changes or takes out) counted HERE as "he has heard from the assistant", so neither the reminder nor the
// fallback ever came. Such a line settles nothing now: PROCURATOR itself tells him at once what the approval did and sends him the
// page as it is, so an approval is always answered, whatever the model does.
import { ownerChatSent } from './sent.mjs';
import { sessionKind } from './recall.mjs';
import { wordless } from './quietend.mjs';

export const NUDGE_MS = 90_000;
export const FALLBACK_MS = 180_000;

const STATUS_WORDS = {
  signed_in: 'signed in', failed: 'did not sign in', refused: 'did not sign in', expired: 'was not approved in time',
  needs_owner_info: 'needs one more detail from you', declined: 'was declined',
};
const clean = v => String(v ?? '').replace(/[\u0000-\u001f\u007f]/g, ' ').slice(0, 160);
const id16 = v => /^[a-f0-9]{16}$/.test(String(v || '')) ? String(v) : '';

export function shortLine(e) {
  if (e.kind === 'web_action') return `your approval of browser action ${id16(e.ref)}${e.site ? ' on ' + clean(e.site) : ''} went through (${clean(e.status) || 'done'})`;
  if (e.kind === 'vault') return `the vault sign-in to ${clean(e.label || e.site)}${e.machine ? ' on your ' + clean(e.machine) : ''} ${STATUS_WORDS[e.status] || clean(e.status)}`;
  return 'an approval you sent finished';
}

export function wakeText(e) {
  const b = id16(e.browser), ref = id16(e.ref);
  if (e.kind === 'web_action') {
    return `APPROVAL CARRIED OUT (The owner approved it with /webapprove; this is PROCURATOR, not a message he typed): browser action ${ref}` +
      `${e.site ? ' on ' + clean(e.site) : ''} ended "${clean(e.status)}". ` +
      (b ? `Take a fresh web_browser_snapshot of browser ${b} and check what actually happened. ` : '') +
      'Then continue the request he made. If the next step needs his approval too, do NOT send a chat message about this one: put what happened in the ' +
      'next card\'s why line (for example "Q4 was correct. Selected B for Q5, …"), send the review, and reply with exactly NO_REPLY, so he gets one card and not three messages. ' +
      'Otherwise tell him in one or two lines what happened. Never press it again on your own; if the status is ' +
      '"uncertain", say what the page shows now and go on with the rest of the request; nothing is held up and he has nothing to type. ' +
      'Only if he then asks for it to be pressed again, prepare the same step with repeat_of set to that action id: he gets a PRESS AGAIN card ' +
      'and decides. If "stale" or "not_dispatched", nothing was pressed and you may ask for a fresh review. If a tick box did not change, look at the page (web_see) and prepare the step again: a tick is not a submission.';
  }
  if (e.kind === 'vault') {
    const head = `VAULT SIGN-IN RESULT (The owner approved it on his phone; this is PROCURATOR, not a message he typed): ${clean(e.label || e.site)}` +
      `${e.machine ? ' on his ' + clean(e.machine) : ''}, request ${ref}: `;
    // 0.56.1 (fix list F14): "signed in" is the machine's word; the page decides. A verification screen still showing is finished in chat.
    if (e.status === 'signed_in') return head + `signed in. Take a fresh web_browser_snapshot` + (b ? ` of ${b} (do not open a new one)` : '') + ` first. If it shows his account, tell him in one line and ` +
      `continue the request he made. If it still shows a verification screen (where to send a code, a code box, "trust this device"), do NOT say he is signed in: finish it with him now with ` +
      `web_vault_signin request=${ref} and step {op:"look"}; no new sign-in and no approval card are needed.`;
    if (e.status === 'second_step') return head + `the site took the password and shows one more screen (for example where to send a code). Finish it with him now: ` +
      `call web_vault_signin with request=${ref} and step {op:"look"}, tell him in one or two lines what the site asks (unless he already said what to do), ` +
      `then press and type with step as he answers. Do not send him to the computer and do not offer a manual sign-in.`;
    // 0.54.0 (Dec 1, a pet insurer on the PC: the owner answered "Text number ending in 0142" in chat and the assistant started a SECOND vault
    // sign-in, which collided with the first): a choice or a code the site waits for is answered through THIS request, in chat.
    if (e.status === 'needs_owner_choice' || e.status === 'needs_code') return head + (e.status === 'needs_owner_choice' ?
      'the site took the password and asks where to send its one-time code. Call web_vault_signin with request=' + ref + ' to see the choices, ask him which one in one line (he may also choose on his approval page). ' :
      'the site sent a one-time code and waits for it. Ask him for the code in one line (he may also type it on his approval page). ') +
      'When he answers in this chat, finish it through this same request: web_vault_signin with request=' + ref + ' and step {op:"look"}, then click his choice and the site\'s send button, or fill the code and press its button, with step. ' +
      'NEVER start a new web_vault_signin for this site while this one waits: the password is already in, and a second sign-in would collide with this one.';
    if (e.status === 'needs_owner_info') return head + `it needs one more detail. Call web_vault_signin with request=${ref} and do what ask_owner says.`;
    if (e.status === 'expired') return head + 'the approval was not given in time, so nothing was typed. Tell him in one line; start a new sign-in only if he asks.';
    return head + `${clean(e.status)}${e.reason ? ' (' + clean(e.reason) + ')' : ''}. Call web_vault_signin with request=${ref} for the full answer, then tell him in one or two lines ` +
      'what happened and what he can do. Do not retry more than once, and do not offer a manual sign-in.';
  }
  return 'An approval the owner sent has finished. Tell him what happened in one or two lines.';
}

export const NUDGE_TEXT = (e, minutes) => `FOLLOW-UP STILL OWED (PROCURATOR, not a message he typed): ${minutes} min ago you were woken because ${shortLine(e)}, ` +
  'and the owner has not heard from you since. Tell him now, in one or two lines, what happened and what you are doing next.';
// 0.51.21: the line no longer says "the assistant did not report back": it was sent while the assistant was busy in the very turn
// that then reported (Nov 28, Verizon, three times in one afternoon).
export const FALLBACK_TEXT = e => `Update: ${shortLine(e)}. If the assistant does not pick this up by itself, send "continue".`;
// 0.59.22: the woken assistant said nothing. With the picture of the page that follows, this is the answer to his approval.
export const QUIET_TEXT = (e, pictured) => `Done: ${shortLine(e)}.` + (pictured ? ' The page as it is now is below.' : '') + ' Tell me the next step (for example "send it"), or say "continue" and I go on with what you asked.';
// Wake answers that will not change by waiting; any other refusal (the chat is busy with a turn) is tried again.
const NEVER = new Set(['no_chat_yet', 'gateway_cannot_wake_agent']);

export function registerFollowups(api, call, wake, { notify = null, setTimer = (f, ms) => setInterval(f, ms), every = 10_000, now = Date.now,
  nudgeMs = NUDGE_MS, fallbackMs = FALLBACK_MS, pending = new Map() } = {}) {
  // key -> {e, at, nudged, woken}. 0.51.21: the gateway passes ONE map for the life of the process (index.mjs): a plugin registered
  // twice had two maps, and the reply hook of one registration could not settle what the timer of the other was waiting on.
  let busy = false;
  const say = async (e, key) => { try { await notify?.(FALLBACK_TEXT(e), 'followup:' + key); } catch { } pending.delete(key); };
  // The woken assistant ended without words: answer the approval ourselves, now, with the page.
  const answer = async (e, key) => {
    pending.delete(key);
    let pictured = false;
    if (e.kind === 'web_action' && id16(e.browser)) { try { const r = await call('owner_screenshot', { id: id16(e.browser) }, true); pictured = Number(r?.sent) > 0; } catch { } }
    try { await notify?.(QUIET_TEXT(e, pictured), 'followup-quiet:' + key); } catch { }
  };
  let answering = Promise.resolve();

  // A reply that reaches the owner's chat after a wake settles every follow-up older than it.
  try {
    // 0.54.4: message_sent (after it went out), not message_sending, which switched off the Telegram preview (sent.mjs).
    api?.on?.('message_sent', (event, ctx) => {
      try {
        // the owner's conversation, or a browser task reporting into it (0.51.21): he has heard from the assistant
        if (!ownerChatSent(event, ctx, ['chat', 'webtask'])) return;
        const t = now();
        // 0.59.22: the gateway's line for a turn without words is not a reply. What was woken for is answered by PROCURATOR itself.
        if (wordless(event?.content)) { for (const [k, p] of [...pending]) if (p.woken) answering = answering.then(() => answer(p.e, k)); return; }
        for (const [k, p] of pending) if (t - p.at > 2000) pending.delete(k);
      } catch { }
    }, { registrationId: 'procurator-followup-replied' });
  } catch { }

  const tick = async () => {
    if (busy) return { woken: 0 };
    busy = true;
    let woken = 0;
    try {
      let events = [];
      try { const r = await call('owner_followups', {}, true); events = Array.isArray(r?.events) ? r.events : []; } catch { }
      // 0.57.0: "settled" (the next card for that browser went out, or a routine ran the next step): the owner has heard what the
      // approved step did, or sees the next one, so nothing is owed for earlier presses in that browser. No wake, no reminder, no fallback line.
      const settled = new Map();
      for (const e of events) {
        if (e?.kind !== 'settled' || !id16(e.browser)) continue;
        settled.set(e.browser, Math.max(settled.get(e.browser) || 0, Number(e.at) || 0));
        for (const [k, p] of pending) if (p.e.kind === 'web_action' && p.e.browser === e.browser && Number(p.e.at) <= Number(e.at)) pending.delete(k);
      }
      for (const e of events) {
        if (!['web_action', 'vault'].includes(e?.kind) || !id16(e.ref)) continue;
        if (e.kind === 'web_action' && Number(e.at) <= (settled.get(e.browser) || 0)) continue;      // already followed by the next step
        const key = e.kind + ':' + e.ref + ':' + Math.round(Number(e.at) || 0);
        if (pending.has(key)) continue;
        // Pending BEFORE the wake: a direct run can answer the owner while the wake call is still running.
        pending.set(key, { e, at: now(), nudged: false, woken: false });
        let status = 'failed';
        try { status = await wake(wakeText(e), 'procurator-followup:' + key, 'procurator-approval-followup'); } catch { }
        if (status === 'accepted') { const p = pending.get(key); if (p) p.woken = true; woken++; continue; }
        // 0.51.21: "not admitted" means the chat is busy with a turn, which usually reports by itself: tried again on later ticks,
        // settled by any reply, and the owner is told only at the usual limit. Before, he was told at once, wrongly.
        if (NEVER.has(String(status)) && pending.has(key)) await say(e, key);      // can never be woken: tell the owner ourselves
      }
      const t = now();
      for (const [key, p] of [...pending]) {
        if (t - p.at >= fallbackMs) { await say(p.e, key); continue; }
        if (!p.woken) {
          try { if (await wake(wakeText(p.e), 'procurator-followup:' + key + ':' + Math.round(t / 10000), 'procurator-approval-followup') === 'accepted') { p.woken = true; woken++; } } catch { }
          continue;
        }
        if (!p.nudged && t - p.at >= nudgeMs) {
          p.nudged = true;
          try { await wake(NUDGE_TEXT(p.e, Math.max(1, Math.round((t - p.at) / 60000))), 'procurator-followup-nudge:' + key, 'procurator-approval-followup'); } catch { }
        }
      }
      return { woken };
    } finally { busy = false; }
  };
  const KEY = Symbol.for('procurator.followup');
  if (globalThis[KEY]) clearInterval(globalThis[KEY]);
  globalThis[KEY] = setTimer(() => { tick(); }, every); globalThis[KEY]?.unref?.();
  return { tick, pending, settled: () => answering };
}
