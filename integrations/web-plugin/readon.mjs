// A long read goes on by itself (web 0.59.15, Dec 27 2026).
//
// A review of the latest chats of a project died after three reads: "Context overflow: prompt too large for the model (precheck)", error
// P-CTX-1, and the owner was told to say "continue". Professionals read massive documents; a long review must not end that way.
//
// WHAT HAD HAPPENED, reproduced on the real gateway (OpenClaw 2026.10.9, a scripted model): the conversation itself was full. On Claude
// the provider shortens a long conversation on its own side and reports the short size, so the gateway never shortened its own copy. After
// /ai terra the other provider got that copy whole: 104,000 tokens before the first read, of the 110,000 the gateway allows. The reading
// limit (economy.mjs) can cut a read; it cannot make room.
//
// THREE LAYERS NOW:
//   1. Room before the reply. The gateway shortens the conversation before a reply starts once its own copy is over 140 KB
//      (agents.defaults.compaction.maxActiveTranscriptBytes, set by bin/configure-gateway.py and owner/server-settings.py): in the lab the
//      same request started at 18,000 to 47,000 tokens instead of 104,000.
//   2. A read longer than one reply goes on in parts, here (ended): a reply that stops at its reading limit writes up what it has and ends
//      with the line "Reading on: …"; a few seconds later the next part starts by itself, in the chat, and the last part gives the whole
//      answer. Up to PARTS parts and USD dollars for one request; then the owner decides.
//   3. A reply that still runs out of room is done again, once, by itself (failed): the conversation is shortened first. Only when it had
//      done nothing but read; a reply that had acted is the owner's to continue, as before.
// The owner's own next message always comes first: a part that has not started yet is dropped.
import {ownerWords} from './takeover.mjs';

export const PARTS = 8, USD = 2, WAIT_MS = 5000, FRESH_MS = 3 * 3600000;
export const MARK = 'PROCURATOR LONG READ';
// The last lines of a reply that stopped at its limit: "Reading on: chats 4 to 8" (or in Spanish).
export const ON_LINE = /^[\s*_>•-]*(?:reading on|sigo leyendo|contin[uú]o leyendo)\s*[:：]\s*[*_]*\s*(.{0,600})$/im;
const NOTHING = /^(?:nothing|none|no|nada|ninguno|n\/a|-)?[\s.*_]*$/i;
const clean = (s, n) => String(s ?? '').replace(/\u0000/g, '').replace(/[ \t]+/g, ' ').trim().slice(0, n);
const partsOf = m => Array.isArray(m?.content) ? m.content : typeof m?.content === 'string' ? [{type: 'text', text: m.content}] : [];
const textOf = m => partsOf(m).filter(p => p && (p.type === 'text' || p.type === 'output_text') && typeof p.text === 'string').map(p => p.text).join('\n').trim();
const isResult = p => p && /^(tool_result|toolResult|function_call_output)$/.test(p.type);
export function lastOf(event) {
  const ms = Array.isArray(event?.messages) ? event.messages : []; let asked = '', reply = '';
  for (let i = ms.length - 1; i >= 0; i--) {
    const m = ms[i];
    if (!reply && m?.role === 'assistant') reply = textOf(m);
    if (m?.role === 'user' && !(partsOf(m).length && partsOf(m).every(isResult))) { asked = textOf(m); break; }
  }
  return {asked, reply};
}
export const PART_TEXT = ({request, part, left}) => `${MARK}, part ${part} (from PROCURATOR, not typed by the owner). Your last reply stopped at its reading limit. Go on with the owner's request:\n"""\n${request}\n"""\n` +
  `Still to read, in your own words: ${left || 'see the end of your last reply'}\n` +
  'What you wrote in your earlier replies about this is your record; do not read those sources again. Read the next sources now. ' +
  'When all is read, write the COMPLETE answer to the request, with what the earlier parts found, not only this part. If the limit comes again, write only what is new and end with the line "Reading on: <what is left>".';
export const AGAIN_TEXT = ({request}) => `${MARK}, again (from PROCURATOR, not typed by the owner). Your last reply ran out of room while reading, so the owner got no answer. The conversation has been shortened since. Do the request now:\n"""\n${request}\n"""\n` +
  'Read in parts: first the list of sources, then a few at a time, newest first. When a result says the reading limit is reached, write up what you have and end with the line "Reading on: <what is left>"; the next part then starts by itself.';
export const AGAIN_NOTE = 'That reply ran out of room while it was reading. Nothing was sent or changed. I shortened our conversation and am doing it again, in parts; you need not do anything.';

export class ReadOn {
  constructor({run = null, notify = null, compact = null, busy = () => false, now = () => Date.now(), wait = WAIT_MS, parts = PARTS, usd = USD, on = () => true,
               setTimer = (f, ms) => { const t = setTimeout(f, ms); t.unref?.(); return t; }, clearTimer = clearTimeout, log = m => console.log('[procurator-web] long read: ' + m)} = {}) {
    Object.assign(this, {run, notify, compact, busy, now, wait, parts, usd, on, setTimer, clearTimer, log}); this.reads = new Map(); this.timers = new Map(); this.pending = null;
  }
  // A message of the owner's: whatever was about to start by itself is dropped.
  owner(key) { const t = this.timers.get(key); if (t) { this.clearTimer(t); this.timers.delete(key); this.log('the owner wrote; the next part is not started by itself'); } }
  state(key, asked, usd) {
    const old = this.reads.get(key), fresh = old && this.now() - old.at < FRESH_MS;
    if (asked.includes(MARK) && fresh) { old.usd += usd; old.at = this.now(); return old; }
    if (asked.includes(MARK)) return null;                             // a part whose request is not known any more (a restart in between)
    const s = {request: clean(ownerWords(asked), 6000), part: 1, usd, again: 0, at: this.now()};
    this.reads.set(key, s); if (this.reads.size > 50) this.reads.delete(this.reads.keys().next().value);
    return s;
  }
  start(key, text, reason, {shorten = false} = {}) {
    this.owner(key);
    this.timers.set(key, this.setTimer(() => {
      this.timers.delete(key);
      if (this.busy(key)) { this.log('another reply is running; the next part is not started'); return; }
      // shortened here, not at once: right after a failure the gateway still holds the conversation ("has an active run")
      const room = shorten && this.compact ? Promise.resolve(this.compact(key)).catch(e => this.log('not shortened: ' + String(e?.message || e).slice(0, 160))) : Promise.resolve();
      this.pending = room.then(() => this.run(text, key, reason)).then(r => { if (/^failed/.test(String(r))) throw new Error(String(r)); }).catch(e => this.log('not started: ' + String(e?.message || e).slice(0, 160)));
    }, this.wait));
  }
  // A reply that ended by itself. turn: economy.mjs's meter of it. Returns what happens next: 'part', 'limit' or null.
  ended(key, event, turn) {
    const {asked, reply} = lastOf(event), ours = asked.includes(MARK), cuts = (turn?.cuts || 0) || (ours && turn?.refused ? 3 : 0);      // a part that reached the budget of one reply is a part that is full
    if (!key || !this.on() || event?.success === false || !turn || turn.stopped || (turn.refused && !ours)) return null;
    const line = ON_LINE.exec(reply), left = line && !NOTHING.test(line[1]) ? clean(line[1], 600) : '';
    if (!cuts && !(left && ours)) { if (!ours) this.reads.delete(key); return null; }
    if (!left && (line || cuts < 3)) return null;                      // it said nothing is left, or it was cut once and answered
    const s = this.state(key, asked, turn.usd || 0);
    if (!s || s.request.length < 8 || !this.run) return null;
    if (s.part >= this.parts || s.usd >= this.usd) {
      this.log(`stopped after ${s.part} parts, about $${s.usd.toFixed(2)}`);
      if (this.notify) void Promise.resolve(this.notify(`I have read ${s.part} parts for this (about $${s.usd.toFixed(2)}) and there is more${left ? ': ' + left : ''}. Say "continue" to go on, or "assign an agent" to have it finished in the background.`, 'readon:' + key + ':' + s.at)).catch(() => { });
      this.reads.delete(key);
      return 'limit';
    }
    s.part++;
    this.log(`part ${s.part} starts by itself (about $${s.usd.toFixed(2)} so far)`);
    this.start(key, PART_TEXT({request: s.request, part: s.part, left}), 'procurator-long-read');
    return 'part';
  }
  // A reply that ran out of room (turnfail.mjs, P-CTX-1 and P-CTX-2). True: it is done again by itself and the owner was told so.
  failed(key, event, {code, tools} = {}) {
    if (!key || !this.on() || !this.run || !/^P-CTX/.test(code || '') || (tools?.acted || []).length) return false;
    const {asked} = lastOf(event), s = this.state(key, asked, 0);
    if (!s || s.again || s.request.length < 8 || /^\s*\//.test(s.request)) return false;
    s.again++;
    this.log(`${code}: the conversation is shortened and the request done again`);
    if (this.notify) void Promise.resolve(this.notify(AGAIN_NOTE, 'readagain:' + key + ':' + s.at)).catch(() => { });
    this.start(key, AGAIN_TEXT({request: s.request}), 'procurator-long-read-again', {shorten: true});
    return true;
  }
}
export function registerReadOn(api, readOn, {isChat}) {
  const on = (name, fn, id) => { try { api.on?.(name, fn, {registrationId: id}); } catch { } };
  on('before_dispatch', (event, ctx) => { try { const key = ctx?.sessionKey ?? event?.sessionKey; if (isChat(key) && !String(event?.content || '').includes(MARK)) readOn.owner(key); } catch { } }, 'procurator-readon-owner');
}
