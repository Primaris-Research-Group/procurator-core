// A reply that ends without words (web 0.59.14, Dec 27 2026; the owner, about a line he got after a review card: "Why do we get this
// error message?"). Seen since Nov 26: "The tool run finished, but no final summary was produced. I did not repeat any completed actions."
//
// The line is the gateway's (OpenClaw 2026.10.9). To a message of the owner it requires words, and there it does not accept the model's
// NO_REPLY: it asks the model twice more, with its tools off, and then posts the line. PROCURATOR caused most of them itself: since
// 0.58.2 a delivered card told the model to end its turn "with exactly NO_REPLY", which holds only in a turn PROCURATOR started (a wake
// after an approval). Shown on the running gateway in the lab, together with what does not help: a tool result with the gateway's own
// terminate flag brings another line ("I finished the turn, but it did not produce a visible reply…").
//
// So a card now tells the model to end with the sign 👆 (broker.py CARD_SENT_REPLY): words as far as the gateway is concerned, no extra
// model call, and it points at the card above if it ever stays. Once it is out, this module takes it away:
//   · the sign or one of the gateway's lines, when a card, a file or a message of this reply is in the chat: the message is deleted;
//   · the same when nothing of this reply reached the owner: the message is changed into what was done.
// message_sent only: a message_sending hook would switch off the Telegram preview (sent.mjs).
//
// 0.59.21 (Dec 28, the owner's chat on GPT-6.1 Terra: "I ended that reply without an answer. Please send it again." three times in two
// minutes, each right after a card). Two causes, both in the gateway's log of that morning:
//   · A model that ends without words is asked again by the gateway ("settled-turn finalization … attempts=2/2"), and each asking
//     builds the prompt anew. This module took that for a new reply and forgot that the card had gone out. A reply now keeps what the
//     askings before it did, until the owner writes again.
//   0.59.24 (Dec 30, a task card and the line in the same minute, on work that had taken longer): "the same reply" was four minutes
//   counted from the reply's FIRST model call, so a reply that worked on a page for longer before its card was forgotten when the
//   gateway asked again. The four minutes now count from the reply's last model call or tool.
//   0.60.1 (Jan 1, twice in one evening, each time right after a browser card): the line still came. What a reply did was kept in one
//   registration of this plugin, and the gateway may report a sent message to another (its hooks run in the registry of the run, a sent
//   message in the current one), which knew of no card and wrote "send it again". Now there is one memory for the process; a bare sign
//   from a reply nothing is known of is taken out (only a card asks for it); and for the gateway's own lines the web broker decides,
//   which sent the card itself (chat_line, unless_card).
//   · A turn PROCURATOR started itself (a wake after an approval, runId "procurator-run:…") that does nothing and says nothing has
//     nothing to report, and nobody to "send it again": its line is taken out.
import {sessionKind} from './recall.mjs';
import {ownerChatSent} from './sent.mjs';
import {ACTING} from './economy.mjs';

export const SIGN = '👆';
const SIGN_ONLY = /^\s*👆[\u{1F3FB}-\u{1F3FF}\uFE0F]?\s*$/u;
export const LINES = [/^\s*The tool run finished, but no final summary was produced\. I did not repeat any completed actions\.\s*$/,
  /^\s*I finished the turn, but it did not produce a visible reply\. Please try again, or start a new session if this keeps happening\.\s*$/];
export const wordless = text => SIGN_ONLY.test(String(text ?? '')) || LINES.some(l => l.test(String(text ?? '')));
// What a tool answers when something of this reply reached the owner's chat.
const REACHED = /"(?:review_delivered_to_owner|sent_to_owner)"\s*:\s*true/, FILE = 'chat_send_file';
const KEEP = 12, SAME_REPLY_MS = 4 * 60000;
const OWN_RUN = /^procurator-run:/;

const words = name => String(name).replace(/^web_/, '').replace(/_/g, ' ');
const textOf = r => typeof r === 'string' ? r : Array.isArray(r?.content) ? r.content.map(c => c?.text ?? '').join('\n') : r == null ? '' : JSON.stringify(r);

export function closing(turn) {
  const did = [...(turn?.acted?.entries?.() || [])].map(([n, c]) => words(n) + (c > 1 ? ' ×' + c : '')).join(', '), n = turn?.reads || 0, looked = n ? `${n} page read${n === 1 ? '' : 's'} or lookup${n === 1 ? '' : 's'}` : '';
  const ran = [did, looked].filter(Boolean).join('; ');
  return ran ? `I stopped there without a closing answer. What ran: ${ran}. Ask me for the result and I answer from it, without doing it again.` : 'I ended that reply without an answer. Please send it again.';
}

export class QuietEnd {
  constructor({now = Date.now} = {}) { this.now = now; this.turns = new Map(); this.fresh = new Set(); this.last = null; }   // last: the owner's chat, for a report that names no session
  // The owner wrote: whatever comes next is a new reply.
  asked(key) { if (key) { this.fresh.add(key); if (this.fresh.size > 50) this.fresh.delete(this.fresh.values().next().value); } }        // session key -> the reply in progress, or the last one
  start(key, runId = null) {
    const t = this.turns.get(key);
    if (t && runId && t.runId === runId) { t.at = this.now(); return t; }                // the same reply's next model call (0.59.24: and it is still at work)
    // The same reply asked again by the gateway (no message of the owner in between): what it did so far stays known.
    const same = t && !this.fresh.has(key) && this.now() - t.at < SAME_REPLY_MS && !(OWN_RUN.test(String(runId || '')) && !OWN_RUN.test(String(t.runId || '')));
    this.fresh.delete(key);
    const n = same ? {...t, runId, at: this.now(), acted: new Map(t.acted)} : {runId, at: this.now(), reached: false, acted: new Map(), reads: 0};
    this.turns.delete(key); this.turns.set(key, n);
    if (this.turns.size > KEEP) this.turns.delete(this.turns.keys().next().value);
    return n;
  }
  tool(key, name, result, failed = false) {
    const t = this.turns.get(key) || this.start(key);
    t.at = this.now();                                                                   // 0.59.24: a reply is counted from its last step, not its first
    if (failed) return t;
    const said = textOf(result).slice(0, 200000);
    if (REACHED.test(said) || (name === FILE && /"sent"\s*:\s*true/.test(said))) t.reached = true;
    if (ACTING.test(name)) t.acted.set(name, (t.acted.get(name) || 0) + 1); else t.reads++;
    return t;
  }
}

export function registerQuietEnd(api, {state = new QuietEnd(), call = null} = {}) {
  const on = (name, fn, id) => { try { api?.on?.(name, fn, {registrationId: id}); } catch (e) { console.warn('[procurator-web] quiet end hook ' + name + ' not registered: ' + (e?.message || e)); } };
  const chat = ctx => ctx?.agentId === 'main' && sessionKind(ctx?.sessionKey) === 'chat';
  on('before_prompt_build', (event, ctx) => { try { if (chat(ctx)) { state.last = ctx.sessionKey; state.start(ctx.sessionKey, event?.runId ?? ctx?.runId ?? null); } } catch { /* the reply goes on */ } }, 'procurator-quiet-end-start');
  on('before_dispatch', (event, ctx) => { try { const key = ctx?.sessionKey ?? event?.sessionKey; if (key && sessionKind(key) === 'chat') state.asked(key); } catch { /* the reply goes on */ } }, 'procurator-quiet-end-owner');
  on('after_tool_call', (event, ctx) => { try { if (chat(ctx)) state.tool(ctx.sessionKey, String(event?.toolName || ''), event?.result, !!event?.error || event?.result?.isError === true); } catch { /* counting only */ } }, 'procurator-quiet-end-tool');
  const sent = async (event, ctx) => {
    try {
      if (!wordless(event?.content) || !ownerChatSent(event, ctx, ['chat'])) return null;
      const id = String(event?.messageId ?? ''), t = state.turns.get(ctx?.sessionKey || event?.sessionKey || state.last);
      if (!/^\d{1,18}$/.test(id) || !call) return null;
      const nothing = !t?.acted?.size, own = OWN_RUN.test(String(t?.runId || ''));
      const unknown = nothing && !t?.reads;
      return await call('chat_line', t?.reached || (own && nothing) || (unknown && SIGN_ONLY.test(String(event.content))) ? {message_id: id} : {message_id: id, text: closing(t), unless_card: true}, true);
    } catch (e) { console.warn('[procurator-web] a closing line without words was not taken out: ' + (e?.message || e)); return null; }
  };
  on('message_sent', sent, 'procurator-quiet-end-line');
  return {state, sent};
}
