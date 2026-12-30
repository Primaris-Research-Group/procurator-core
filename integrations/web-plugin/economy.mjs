// Token economy guardrails for the owner's chat (web 0.58.2, Dec 16 2026).
//
// Read in both consoles on Dec 16: GPT-6.1 Terra (the chat) made 866 calls of about 57,000 tokens each ($8.43 of the day's $14.68).
// Single turns of the chat ran 30 to 43 model calls (12:31-12:40 PM: 38; 2:57-3:03 PM: 32, 21 of them browser steps), and of 660
// calls from noon to 6:14 PM, 106 were browser steps the chat took itself and 62 were the model writing activity-log entries.
// Every model call of a turn re-reads the whole conversation and writes its new tool results to the cache, so the number of calls
// in one turn is what decides its cost. Nothing in the harness capped it.
//
// What this module does, in code (no model is asked):
//  1. TURN BUDGET. Each turn of the owner's chat (agent:main:*, not a background task, browser worker, packet or test) is metered
//     from the gateway's hooks (which one: see 4 below): model calls and their cost (reported, or estimated from list prices as usage.mjs does).
//     - SOFT limit (0.59.11: $0.50, or 40 calls; see 4 below. Until then 12 calls, or half the money limit): every tool of this plugin refuses, except handing work on
//       (work_start, work_status) and sending a card (web_task_review), and says to end the turn with what is done. A turn that
//       loops on tools cannot loop on.
//     - HARD limit (0.59.11: one and a half times the budget, or 60 calls): the run is stopped (chat.abort) and the owner gets one line saying so and how to go
//       on. Nothing that was done is undone; the broker's journal keeps every press, so nothing is pressed twice.
//     /budget shows and sets it: /budget usd 0.5 · /budget turn 40 60 · /budget off · /budget on.
//  2. ACTIVITY LOG IN CODE. When a chat turn that acted (a browser task, a card, a sign-in, mail, a call, calendar, a background
//     task) ends, its record is written here from the turn itself: what the owner asked, the tools used, references found in their
//     arguments, and the final reply. The model is told not to spend a call on activity_report (activity.mjs).
//  3. READING LIMIT (0.59.9, Dec 26 2026; measured again and rebuilt in 0.59.10). A reply of the chat died twice in one afternoon
//     with "Auto-compaction failed before the next model request", the second time in a conversation of 2,800 tokens.
//     0.59.10 ran the real gateway (OpenClaw 2026.10.9) with a scripted model and reproduced it: after each step of a reply the
//     gateway adds the context the provider last reported (real tokens) and the results of the step just run, counted at 1.66
//     characters a token. Over its budget (the context cap less 20,000: 110,000 under the 130,000 cap) it asks for a
//     compaction, which cannot shorten the reply in progress: "No complete recent message fits beside the foreground prompt".
//     Seven reads of 30,000 characters in ONE step of an empty conversation do it (146,445 against 110,000). Reads one after
//     another are counted at their real size once the model has seen them, so thirty reads of 24,000 characters went to the
//     fourteenth before the gateway cut four earlier results out of the reply, without a word, and went on.
//     0.59.9 counted every read of a reply at 1.6 characters a token: it stopped the failure, and stopped a reply that read
//     one page after another at about a third of what the gateway takes. This meter follows the gateway: the context before
//     the step (the provider's own number when the gateway reports it, an estimate at 2.8 characters a token otherwise) plus
//     the step's results at 1.6. A result that would pass the limit is cut to what still fits and says so; after two cuts a
//     read comes back as one line. The reply writes up what it has; "continue" starts the next part. /budget read off.
//  4. OVER BUDGET (0.59.11, Dec 27; owner: "set the default model to haiku and increase the reply budget to 50 cents. If a task goes
//     over budget then an option to assign an agent should be given and its progress should be saved"). `usd` is now what one reply may
//     spend before its tools stop: $0.50. Until 0.59.10 the tools stopped at HALF of `usd` ($0.30 of $0.60), and at 12 model calls, which
//     on Haiku is a few cents. The calls are now a guard against a loop (40), not the budget. The reply still writes up what it has; a
//     reply that goes on all the same is stopped at one and a half times the budget (or 60 calls). When a reply ends over budget, what
//     it read and did is kept and the owner chooses: go on here, or an agent takes over from it (assign.mjs).
//     WHERE THE COUNT COMES FROM. Until 0.59.10 it came from llm_output alone, "after every model call". Run on the real gateway
//     (OpenClaw 2026.10.9, Dec 27): llm_output comes ONCE for a whole reply, after its last model call. So no limit of this module had
//     ever stopped a reply under way: a lab reply spent $2.04 on a $0.50 budget before it was counted. The count now comes from
//     before_message_write, which carries each answer of the model with its own usage as it is written, before the tools it asks for
//     run. A tool of any plugin or connected server is refused over the budget (before_tool_call), not this plugin's alone.
//     0.59.21 (Dec 28, the owner's chat on GPT-6.2 Sol and GPT-6.1 Terra: three replies in one morning "ran out of room", by 1,000 to 4,000
//     tokens each). Read again in the gateway's code and run: once the provider has reported a count in this conversation, the gateway
//     adds the WHOLE system prompt to it a second time, at 4 characters a token times 1.2 (shouldPreemptivelyCompactBeforePrompt: 60,000
//     reported + a 70,000-character system prompt = 81,089 before any result). 0.59.10's rig had a short system prompt and did not show
//     it. The meter now counts that too (again), so a reply stops reading before the gateway's number is reached, not after.
//     The reading limit also stays under the size at which the chat's model costs more (Haiku 5.5: five times as much over 100,000
//     tokens; the gateway's own limit is about 101,000).
import fs from 'node:fs';
import path from 'node:path';
import {sessionKind} from './recall.mjs';
import {readUsage, estimateCost, turnCalls, longPrice} from './usage.mjs';

export const DEFAULTS = Object.freeze({on: true, soft: 40, hard: 60, usd: 0.5, read: true});
export const HARD_SHARE = 1.5;        // a reply still running at this many times its budget is stopped
export const LONG_SHARE = 0.95;       // the reading limit against the size above which the model costs more
export const OFFER_MS = 6000, SAVE_WAIT_MS = 5000;
const SETTINGS_V = 2;                 // before 0.59.11 `usd` meant something else: numbers saved then are not read as today's
// The gateway's own numbers (measured by running its precheck, Dec 26) and this module's margins. cap: the smallest context cap a
// chat model runs under (models.mjs OPENAI_CONTEXT_CAP), replaced by the cap the gateway reports for the session when it does.
// reserve: what the running gateway holds back (effectiveReserveTokens=20000 in its log). fixed: the standing instructions and tool
// list when nothing better is known (replaced by a count of the real ones at each reply's start). estCPT: the gateway counts a
// result the model has not seen yet at 1.66 characters a token; 1.6 here. realCPT: what a result weighs once the provider has
// counted it (prose about 4, tables and markup about 3; 2.8 here). gapMs: a model call sits between two steps, so a tool that
// starts later than this after the last one ended belongs to a new step.
export const READ = Object.freeze({cap: 130000, reserve: 20000, sysChars: 80000, fixed: 30000, summary: 6000, estCPT: 1.6, realCPT: 2.8, textCPT: 3.2, share: 0.92,
  floor: 12000, gapMs: 250, keepMin: 1500, after: 800, stubs: 2, warnAt: 0.75, resultCPT: 1.6});
// Tools a turn over its soft limit may still use: handing the rest of the work on is cheaper than doing it here.
export const EXEMPT = new Set(['work_start', 'work_status', 'web_task_review']);
const STALE_MS = 35 * 60000;

function clean(s) {
  const o = {};
  if (typeof s?.on === 'boolean') o.on = s.on;
  if (typeof s?.read === 'boolean') o.read = s.read;
  for (const k of ['soft', 'hard']) if (Number.isInteger(s?.[k]) && s[k] >= 2 && s[k] <= 200) o[k] = s[k];
  if (typeof s?.usd === 'number' && s.usd >= 0.05 && s.usd <= 20) o.usd = Math.round(s.usd * 100) / 100;
  if (o.soft && o.hard && o.hard <= o.soft) o.hard = o.soft + 1;
  return o;
}

export class TurnBudget {
  constructor(dir = null, {now = () => Date.now()} = {}) {
    this.file = dir ? path.join(dir, 'turn-budget.json') : null;
    this.now = now; this.turns = new Map(); this.mem = {}; this.stopped = 0;
  }
  settings() {
    let saved = this.mem;
    if (this.file) { try { saved = JSON.parse(fs.readFileSync(this.file, 'utf8')); } catch { saved = this.mem; } }
    const kept = clean(saved);
    if (saved?.v !== SETTINGS_V) for (const k of ['soft', 'hard', 'usd']) delete kept[k];
    const s = {...DEFAULTS, ...kept};
    if (s.hard <= s.soft) s.hard = s.soft + 1;
    return s;
  }
  set(patch) {
    const next = {...this.settings(), ...clean(patch)};
    if (next.hard <= next.soft) next.hard = next.soft + 1;
    this.mem = {...next, v: SETTINGS_V};
    if (this.file) { const tmp = this.file + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(this.mem)); fs.renameSync(tmp, this.file); }
    return next;
  }
  turn(key) {
    let t = this.turns.get(key);
    if (!t || this.now() - t.at > STALE_MS) { t = {calls: 0, usd: 0, at: this.now(), runId: null, stopped: false, refused: 0}; this.turns.set(key, t); if (this.turns.size > 200) this.turns.delete(this.turns.keys().next().value); }
    return t;
  }
  // A run id other than the one counted so far is another reply, whether or not the end of the last one was reported.
  begin(key, runId = null) {
    if (!key) return;
    const old = this.turns.get(key);
    if (old && runId && old.runId !== runId && (old.runId || old.calls)) { this.turns.delete(key); }
    const t = this.turn(key); if (runId) t.runId = runId;
  }
  add(key, usage, model, runId = null) {
    if (!key) return null;
    const t = this.turn(key), u = readUsage(usage);
    t.calls++; if (runId) t.runId = runId;
    if (model) { (this.models || (this.models = new Map())).set(key, String(model)); if (this.models.size > 200) this.models.delete(this.models.keys().next().value); }
    if (u) t.usd += u.cost > 0 ? u.cost : estimateCost(u, model);
    return t;
  }
  // One answer of the model, as the gateway writes it down: its cost, and the context as the provider counted it.
  message(key, m) {
    if (!key || m?.role !== 'assistant' || m.provider === 'openclaw') return null;       // the gateway's own copies of what it delivered
    const u = readUsage(m.usage); if (!u || !((u.input || 0) + (u.output || 0) + (u.cacheRead || 0) + (u.cacheWrite || 0) > 0)) return null;
    const t = this.add(key, m.usage, m.model);
    this.noteUsage(key, m.usage);
    return t;
  }
  // A tool of an over-budget reply: counted, and what the model is told.
  refuse(key) { const t = this.turn(key); this.refused = (this.refused || 0) + 1; t.refused = (t.refused || 0) + 1; return SOFT_TEXT(t, this.settings()); }
  end(key) { this.turns.delete(key); }
  // 'hard', 'soft' or null for this turn now.
  state(key) {
    const s = this.settings(), t = this.turns.get(key);
    if (!s.on || !t || this.now() - t.at > STALE_MS) return null;
    if (t.calls >= s.hard || t.usd >= s.usd * HARD_SHARE) return 'hard';
    if (t.calls >= s.soft || t.usd >= s.usd) return 'soft';
    return null;
  }
  get(key) { return this.turns.get(key) || null; }

  // ---- 3. the reading limit of one reply
  cap(key) { return this.caps?.get(key) || READ.cap; }
  setCap(key, n) {
    if (!key || !Number.isFinite(n) || n < 20000) return;
    (this.caps || (this.caps = new Map())).set(key, Math.floor(n));
    if (this.caps.size > 200) this.caps.delete(this.caps.keys().next().value);
  }
  // Called at each prompt build: a new owner message starts a new reply. ctx is the context before the step now running, in
  // tokens; step is the characters the step now running has returned.
  beginRead(key, messages) {
    if (!key) return null;
    const t = this.turn(key), ms = Array.isArray(messages) ? messages : [];
    let n = 0, last = '';
    for (const m of ms) if (isOwnerMessage(m)) { n++; last = textOf(m); }
    const sig = n + ':' + last.length;
    if (t.sig !== sig) {
      // The provider's count of the last reply stands for the conversation so far; a conversation with no earlier message of the
      // owner is a new one (the 4 AM reset, /new), where that count is stale.
      const real = n >= 1 ? this.real?.get(key) : null;
      const ctx = real ? real + 500 : this.fixedOf(key) + conversationTokens(ms);
      Object.assign(t, {sig, ctx, measured: !!real, step: 0, open: 0, lastEnd: 0, read: 0, cuts: 0, warned: false});
    }
    return t;
  }
  fixedOf(key) { return this.fixed?.get(key) || READ.fixed; }
  // What the gateway adds to the provider's own count after every step: the system prompt once more (see 3 at the top, 0.59.21).
  // Only then: a context this meter estimated itself already holds the system prompt once, as the gateway's own estimate does.
  again(key) { return this.turns.get(key)?.measured ? Math.ceil(1.2 * ((this.sys?.get(key) ?? READ.sysChars) / 4 + 24)) : 0; }
  // The reply's first model call, as the gateway is about to send it: the standing instructions, the tool list and the
  // conversation. Counted here when the provider's own number is not known.
  noteInput(key, event) {
    if (!key || !event) return;
    const sys = typeof event.systemPrompt === 'string' ? event.systemPrompt.length : 0;
    let tools = 0; try { tools = Array.isArray(event.tools) ? JSON.stringify(event.tools).length : 0; } catch { }
    if (!sys && !tools) return;
    if (sys) { (this.sys || (this.sys = new Map())).set(key, sys); if (this.sys.size > 200) this.sys.delete(this.sys.keys().next().value); }
    const fixed = Math.ceil(sys / READ.textCPT + tools / READ.realCPT);
    (this.fixed || (this.fixed = new Map())).set(key, fixed);
    if (this.fixed.size > 200) this.fixed.delete(this.fixed.keys().next().value);
    const t = this.turns.get(key);
    if (t && !this.real?.get(key) && !t.step && !t.read) {
      const prompt = typeof event.prompt === 'string' ? event.prompt.length : 0;
      t.ctx = fixed + conversationTokens(event.historyMessages) + Math.ceil(prompt / READ.textCPT);
    }
  }
  // The provider's own count of the last model call's prompt: the context as it really is.
  noteUsage(key, usage) {
    if (!key || !usage) return;
    const p = Number(usage?.contextUsage?.promptTokens) || (Number(usage?.input) || 0) + (Number(usage?.cacheRead) || 0) + (Number(usage?.cacheWrite) || 0);
    if (!(p > 0)) return;
    const now = p + (Number(usage?.output) || 0);
    (this.real || (this.real = new Map())).set(key, now);
    if (this.real.size > 200) this.real.delete(this.real.keys().next().value);
    const t = this.turns.get(key);
    if (t) { t.ctx = now; t.step = 0; t.measured = true; }
  }
  // A compaction replaced the conversation before this reply with a summary.
  shrunk(key) {
    this.real?.delete(key);
    const t = this.turns.get(key), low = this.fixedOf(key) + READ.summary;
    if (t) t.measured = false;
    if (t && (t.ctx || 0) > low) t.ctx = low;
  }
  // 0.59.11: and never past the size at which the chat's model costs more. chatModel (index.mjs) is the model of a chat that has not
  // answered since the start; when that is not known either, the gateway's limit alone counts.
  limitTokens(key) {
    const gate = Math.floor((this.cap(key) - READ.reserve) * READ.share) - this.again(key);
    let over = 0; try { over = Number(longPrice(this.models?.get(key) || this.chatModel?.() || '')?.over) || 0; } catch { }
    return over > 20000 ? Math.min(gate, Math.floor(over * LONG_SHARE)) : gate;
  }
  usedTokens(key) { const t = this.turns.get(key); return t ? Math.ceil((t.ctx || 0) + (t.step || 0) / READ.estCPT) : 0; }
  // Characters the step now running can still return.
  readLimit(key) { return Math.max(0, Math.floor((this.limitTokens(key) - this.usedTokens(key)) * READ.estCPT)); }
  // A tool of this reply starts. A tool that starts while another runs, or right after one ended, is in the same step; after a
  // gap a model call has seen the last step's results, which then weigh what they really weigh.
  toolStart(key) {
    const t = this.turns.get(key); if (!t) return;
    if (!(t.open > 0) && t.step && this.now() - (t.lastEnd || 0) > READ.gapMs) { t.ctx = (t.ctx || 0) + t.step / READ.realCPT; t.step = 0; }
    t.open = (t.open || 0) + 1;
  }
  toolEnd(key) { const t = this.turns.get(key); if (t) { t.open = Math.max(0, (t.open || 0) - 1); t.lastEnd = this.now(); } }
  // A tool result on its way into the reply: null (it goes through as it is) or the result to return instead.
  fit(key, name, out) {
    this.toolEnd(key);
    if (!this.settings().read || !out || out.isError || !Array.isArray(out.content)) return null;
    const t = this.turns.get(key); if (!t) return null;
    const size = out.content.reduce((n, p) => n + (p && p.type === 'text' && typeof p.text === 'string' ? p.text.length : 0), 0);
    if (!size) return null;
    const lim = this.limitTokens(key), room = this.readLimit(key);
    const took = n => { t.step = (t.step || 0) + n; t.read = (t.read || 0) + n; };
    if (size <= room) {
      took(size);
      if (!t.warned && this.usedTokens(key) >= lim * READ.warnAt) { t.warned = true; return {...out, content: [...out.content, {type: 'text', text: READ_WARN(this.readLimit(key))}]}; }
      return null;
    }
    // A reply whose conversation already fills the window still gets READ.floor characters, a little at a time.
    const floorLeft = Math.max(0, READ.floor - (t.read || 0));
    const keep = Math.max(room, t.cuts ? Math.min(READ.after, floorLeft || READ.after) : Math.min(READ.keepMin, Math.max(floorLeft, READ.keepMin)));
    if (size <= keep) { took(size); return null; }       // a short result past the limit goes through whole
    // After READ.stubs shortened results the reply has been told twice: a further read comes back as one line, so a reply that
    // keeps reading cannot creep over the gateway's budget a stub at a time.
    if ((t.cuts || 0) >= READ.stubs) {
      took(READ_STOP.length); t.cuts++; this.cut = (this.cut || 0) + 1;
      return {...out, content: [{type: 'text', text: READ_STOP}]};
    }
    let left = keep;
    const content = out.content.map(p => {
      if (!(p && p.type === 'text' && typeof p.text === 'string')) return p;
      const cut = p.text.slice(0, Math.max(0, left)); left -= cut.length;
      return {...p, text: cut};
    }).filter(p => !(p && p.type === 'text' && p.text === ''));
    const note = READ_TEXT({shown: keep, total: size});
    took(keep + note.length); Object.assign(t, {cuts: (t.cuts || 0) + 1, warned: true});
    this.cut = (this.cut || 0) + 1;
    if (t.cuts === 1) console.log(`[procurator-web] reading limit: ${name} shortened to ${keep} of ${size} characters (context about ${Math.round(t.ctx || 0)} tokens, limit ${lim}); later reads of this reply are shortened too`);
    return {...out, content: [...content, {type: 'text', text: note}]};
  }
}

const num = n => Math.max(0, Math.round(n)).toLocaleString('en-US');
export const READ_WARN = left => `\n[PROCURATOR, not from the page or the owner] This reply has room for about ${num(left)} more characters of reading. Start writing the answer or the document from what you have read; read only what you still need.`;
export const READ_STOP = '[PROCURATOR READING LIMIT, not from the page or the owner] Not read: this reply is at its reading limit. Write up what you have now and end with the line "Reading on: <what is left to read>": PROCURATOR then starts the next part by itself.';
export const READ_TEXT = ({shown, total}) => `\n[PROCURATOR READING LIMIT, not from the page or the owner] This reply has read as much as one model call can hold. ` +
  `This result is shortened: ${num(shown)} of its ${num(total)} characters are above, the rest was left out. Past this limit the next model call is refused and the whole reply is lost, so do NOT read more in this reply. ` +
  'Now: (1) put what you have learned so far into your answer, or into the document the owner asked for; (2) if something the owner asked for is still unread, end your reply with this last line: "Reading on: <what is left to read>". PROCURATOR then starts the next part by itself; do not ask the owner to say anything. ' +
  'What you read in this reply is not kept word for word in later replies: anything you will need must be in what you write now.';
// A conversation in tokens, as the provider will count it: tool results at READ.realCPT characters a token, everything else at READ.textCPT.
export function conversationTokens(messages) {
  let tokens = 0;
  for (const m of Array.isArray(messages) ? messages : []) {
    const whole = /^(toolResult|tool)$/.test(String(m?.role || ''));
    for (const p of partsOf(m)) {
      if (!p) continue;
      const result = whole || isResult(p);
      const chars = typeof p.text === 'string' ? p.text.length : typeof p.content === 'string' ? p.content.length : p.type === 'image' ? 0 : JSON.stringify(p.arguments ?? p.input ?? p.content ?? '').length;
      tokens += chars / (result ? READ.realCPT : READ.textCPT);
    }
  }
  return Math.ceil(tokens);
}
// 0.59.22 (Dec 28, the owner: "let's cut down on the tokens per request. Only cut what you think will not deteriorate performance
// significantly especially on haiku"). What to cut is decided from what his server really sends and really uses, not from a lab copy:
// two lines in the gateway's log. Sizes and tool names only, never the text of a message.
//   prompt weight: once in 30 minutes, what every model call of the chat carries: the system prompt by section, the tool list by tool.
//   tools used:    after each reply, the tools it called.
export const WEIGHT_EVERY_MS = 30 * 60000;
export function promptWeight(event) {
  const sys = typeof event?.systemPrompt === 'string' ? event.systemPrompt : '', tools = Array.isArray(event?.tools) ? event.tools : [];
  if (!sys && !tools.length) return '';
  const head = s => s.split('\n', 1)[0].replace(/[^\x20-\x7e]/g, '').trim().slice(0, 28);
  const parts = sys.split(/\n(?=#{1,3} )|\n\s*\n(?=[A-Z][A-Z' ,-]{8,}[.:(])/).map(p => [p.length, head(p)]).sort((a, b) => b[0] - a[0]).slice(0, 14);
  let sizes = []; try { sizes = tools.map(t => [JSON.stringify({name: t?.name, description: t?.description, parameters: t?.parameters ?? t?.input_schema}).length, String(t?.name || '?')]).sort((a, b) => b[0] - a[0]); } catch { }
  const total = sizes.reduce((n, x) => n + x[0], 0);
  return `system ${sys.length} chars [${parts.map(([n, h]) => `${n} ${h}`).join(' | ')}]; tools ${tools.length} / ${total} chars [${sizes.map(([n, h]) => `${h} ${n}`).join(', ')}]`;
}
export function toolsUsed(event) {
  const ms = Array.isArray(event?.messages) ? event.messages : []; let start = -1;
  for (let i = ms.length - 1; i >= 0; i--) if (isOwnerMessage(ms[i])) { start = i; break; }
  const n = new Map();
  for (const m of ms.slice(start + 1)) {
    if (m?.role === 'assistant') for (const p of partsOf(m)) if (p && /^(toolCall|tool_use|function_call)$/.test(p.type)) { const k = String(p.name || p.toolName || ''); if (k) n.set(k, (n.get(k) || 0) + 1); }
    if (Array.isArray(m?.toolCalls)) for (const c of m.toolCalls) { const k = String(c?.name || c?.function?.name || ''); if (k) n.set(k, (n.get(k) || 0) + 1); }
  }
  return [...n].map(([k, c]) => c > 1 ? `${k}×${c}` : k).join(', ');
}
const isOwnerMessage = m => m?.role === 'user' && !(partsOf(m).length && partsOf(m).every(isResult));

const money = v => '$' + (Number(v) || 0).toFixed(2);
export const SOFT_TEXT = (t, s) => `TURN BUDGET REACHED: this reply has used ${t.calls} model calls (about ${money(t.usd)}); its budget is ${money(s.usd)} (or ${s.soft} model calls). ` +
  'This tool did NOT run, and no other tool will in this turn (except web_task_review to send a card, and work_start when the owner asked for a background task). ' +
  'End the turn now: write the owner a short reply with what you found so far, what is done and what is left. PROCURATOR keeps what you read and did, and asks the owner itself whether you go on or an agent takes over: do not ask that, and do not apologize at length. A browser task you were stepping is carried on by the routine-step worker.';
export const STOP_TEXT = (t, s, offer = '') => `I stopped that reply after ${t.calls} model calls (about ${money(t.usd)}): one reply may use ${money(s.usd)}, and is stopped at ${money(s.usd * HARD_SHARE)} or ${s.hard} calls (/budget). ` +
  'What was already done stays done, and nothing will be pressed twice.' + (offer ? '\n' + offer : ' Say "continue" to go on.');

// Wraps registerTool: in the owner's chat, a turn over its soft limit gets a refusal instead of the tool.
export function withTurnBudget(api, budget) {
  const decorate = (tool, ctx) => {
    if (!tool || typeof tool !== 'object' || typeof tool.execute !== 'function' || EXEMPT.has(tool.name)) return tool;
    if (sessionKind(ctx?.sessionKey) !== 'chat') return tool;
    const run = tool.execute.bind(tool);
    return {...tool, async execute(...args) {
      const st = budget.state(ctx.sessionKey);
      if (st) return {content: [{type: 'text', text: budget.refuse(ctx.sessionKey)}], isError: true};
      try { budget.toolStart(ctx.sessionKey); } catch { }
      let out;
      try { out = await run(...args); } catch (e) { try { budget.toolEnd(ctx.sessionKey); } catch { } throw e; }
      try { return budget.fit(ctx.sessionKey, tool.name, out) || out; } catch { return out; }      // 0.59.9: the reading limit
    }};
  };
  return new Proxy(api, {
    get(target, prop) {
      if (prop === 'registerTool') return (tool, opts) => target.registerTool(typeof tool === 'function' ? (ctx => {
        const t = tool(ctx);
        return Array.isArray(t) ? t.map(x => decorate(x, ctx)) : decorate(t, ctx);
      }) : tool, opts);
      const v = Reflect.get(target, prop);
      return typeof v === 'function' ? v.bind(target) : v;
    }
  });
}

// ---- the activity record of a chat turn that acted (2.)
export const ACTING = /^(web_task_(prepare|review|step|complete|playbook)|web_browser_(review|open)|web_vault_signin|web_grid_fill|web_upload_stage|mail_(request_review|request_trash|create_draft|save_icloud_draft|manage)|sms_review|phone_review_call|calendar_(create_event|update_event|request_delete|add_reminder|apple_create_event)|tasks_(add|update|complete)|work_start|social_post_review|home_command|assistant_reminder)$/;
const partsOf = m => Array.isArray(m?.content) ? m.content : typeof m?.content === 'string' ? [{type: 'text', text: m.content}] : [];
const textOf = m => partsOf(m).filter(p => p && (p.type === 'text' || p.type === 'output_text') && typeof p.text === 'string').map(p => p.text).join('\n').trim();
const isToolCall = p => !!p && /^(toolCall|tool_use|function_call)$/.test(p.type);
const isResult = p => p && /^(tool_result|toolResult|function_call_output)$/.test(p.type);
const squeeze = (s, n) => { const t = String(s || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1) + '…' : t; };
// The owner's words with the gateway's own blocks left out ("Conversation info", "Conversation context", timestamps in brackets).
export function ownerWords(text) {
  return String(text || '').split('\n').filter(l => !/^\s*(Conversation (info|context|data)|System:|\[[A-Z][a-z]{2} \d{4}-\d{2}-\d{2})/.test(l)).join(' ').replace(/\s+/g, ' ').trim();
}
export function turnRecord(event, runId = '') {
  const ms = Array.isArray(event?.messages) ? event.messages : [];
  let start = -1;
  for (let i = ms.length - 1; i >= 0; i--) { const m = ms[i]; if (m?.role === 'user' && !(partsOf(m).length && partsOf(m).every(isResult))) { start = i; break; } }
  if (start < 0) return null;
  const info = turnCalls(event);
  const used = [];
  for (const m of ms.slice(start + 1)) if (m?.role === 'assistant') for (const p of partsOf(m)) {
    if (!p || !/^(toolCall|tool_use|function_call)$/.test(p.type)) continue;
    const name = String(p.name || p.toolName || ''); if (!name) continue;
    used.push({name, args: p.arguments ?? p.input ?? p.args ?? null});
  }
  for (const m of ms.slice(start + 1)) if (Array.isArray(m?.toolCalls)) for (const c of m.toolCalls) { const name = String(c?.name || c?.function?.name || ''); if (name) used.push({name, args: c?.arguments ?? c?.function?.arguments ?? null}); }
  const names = [...new Set(used.map(u => u.name))];
  if (names.includes('activity_report') || !names.some(n => ACTING.test(n))) return null;
  const asked = squeeze(ownerWords(textOf(ms[start])), 400);
  let reply = '';
  for (let i = ms.length - 1; i > start; i--) if (ms[i]?.role === 'assistant') { const t = textOf(ms[i]); if (t) { reply = t; break; } }
  if (/^NO_REPLY\b/.test(reply)) reply = '(no new message to the owner)';
  const refs = [];
  for (const u of used) { const s = typeof u.args === 'string' ? u.args : JSON.stringify(u.args || {}); for (const m of s.matchAll(/\b([a-f0-9]{16}|T-\d{1,5})\b/g)) if (!refs.includes(m[1]) && refs.length < 8) refs.push(m[1]); }
  const id = String(runId || '').replace(/[^A-Za-z0-9_-]/g, '').slice(-40) || Date.now().toString(36);
  return {request_id: 'auto-' + id, kind: 'report', status: 'recorded', title: squeeze(asked ? 'Asked: ' + asked : 'Chat turn that acted', 200),
    details: ['Asked: ' + (asked || '(a message from PROCURATOR itself)'), 'Done with: ' + names.join(', ') + (info?.calls ? ' (' + info.calls + ' model calls)' : ''), 'Reply: ' + (squeeze(reply, 2400) || '(none)')].join('\n').slice(0, 5800),
    refs};
}

// The last attempt of a reply ended in a provider's error: the gateway tries again under the same run id, so the reply is not over.
const providerError = event => { const ms = Array.isArray(event?.messages) ? event.messages : [], last = ms[ms.length - 1]; return event?.success !== false && last?.role === 'assistant' && last.stopReason === 'error'; };

// over(event, turn): keeps what an over-budget reply had read and done and returns {text}, the owner's choice (assign.mjs), or null.
export function registerEconomy(api, {budget, call, gateway = null, notify = null, ownerContext = () => { }, over = null, readOn = null, offerMs = OFFER_MS, saveWaitMs = SAVE_WAIT_MS,
                                      setTimer = (fn, ms) => { const t = setTimeout(fn, ms); t.unref?.(); return t; }} = {}) {
  const on = (name, fn, id) => { try { api.on?.(name, fn, {registrationId: id}); } catch { } };
  on('before_prompt_build', (e, ctx) => { try { if (ctx?.agentId === 'main' && sessionKind(ctx.sessionKey) === 'chat') { budget.begin(ctx.sessionKey, ctx.runId ?? e?.runId ?? null); budget.beginRead(ctx.sessionKey, e?.messages); } } catch { } }, 'procurator-economy-begin');
  // 0.59.9: a compaction shortened the conversation before this reply, so the reply has more room.
  on('after_compaction', (_e, ctx) => { try { if (ctx?.agentId === 'main' && sessionKind(ctx?.sessionKey) === 'chat') budget.shrunk(ctx.sessionKey); } catch { } }, 'procurator-economy-compacted');
  // 0.59.10: the standing instructions, the tool list and the conversation as the reply's first model call carries them.
  let weighed = 0;
  on('llm_input', (event, ctx) => { try { const key = ctx?.sessionKey ?? event?.sessionKey; if ((ctx?.agentId ?? 'main') === 'main' && sessionKind(key) === 'chat') { budget.noteInput(key, event);
    if (Date.now() - weighed > WEIGHT_EVERY_MS) { const w = promptWeight(event); if (w) { weighed = Date.now(); console.log('[procurator-web] prompt weight (' + String(ctx?.modelId || event?.model || '') + '): ' + w); } } } } catch { } }, 'procurator-economy-input');
  const stopIfOver = (key, t) => {
    if (!t || t.stopped || budget.state(key) !== 'hard') return;
    t.stopped = true; budget.stopped++;
    const kept = new Promise(res => { t.keep = res; });          // agent_end hands over what the reply had done, before the stop answers
    console.log(`[procurator-web] turn budget: stopping a chat turn at ${t.calls} model calls (about $${t.usd.toFixed(2)})`);
    budget.pending = (async () => {                              // tests wait on it; the gateway's hook does not
      if (gateway) { try { await gateway('chat.abort', {sessionKey: key, ...(t.runId ? {runId: t.runId} : {})}, 20000); } catch { } }
      const saved = over ? await Promise.race([kept, new Promise(res => { setTimer(() => res(null), saveWaitMs); })]) : null;
      if (notify) { try { await notify(STOP_TEXT(t, budget.settings(), saved?.text || ''), 'turn-budget-stop:' + (t.runId || key) + ':' + t.calls); } catch { } }
    })();
  };
  const ours = (key, agent) => (agent ?? 'main') === 'main' && sessionKind(key) === 'chat';
  // 0.59.11: each answer of the model as it is written (see 4 at the top). The gateway calls this one synchronously and takes what it
  // returns as a changed message: it returns nothing.
  on('before_message_write', (event, ctx) => {
    try {
      const key = ctx?.sessionKey ?? event?.sessionKey;
      if (!ours(key, ctx?.agentId ?? event?.agentId)) return;
      const t = budget.message(key, event?.message);
      if (t && partsOf(event.message).some(isToolCall)) stopIfOver(key, t);      // an answer that asks for no tool is the reply's last: it is over
    } catch { }
  }, 'procurator-economy-call');
  // Over the budget no tool runs, whichever plugin or server it belongs to. withTurnBudget() refuses this plugin's own the same way; a
  // handler that throws here would block the tool, so it cannot.
  on('before_tool_call', (event, ctx) => {
    try {
      const key = ctx?.sessionKey, name = String(event?.toolName || '');
      if (!name || EXEMPT.has(name) || !ours(key, ctx?.agentId) || !budget.state(key)) return;
      return {block: true, blockReason: budget.refuse(key)};
    } catch { }
  }, 'procurator-economy-tool');
  on('llm_output', async (event, ctx) => {
    try {
      const key = ctx?.sessionKey ?? event?.sessionKey;
      if (!ours(key, ctx?.agentId)) return;
      budget.setCap(key, Number(event?.contextTokenBudget));      // 0.59.9: the context cap this session's model runs under
      budget.noteUsage(key, event?.lastAssistant?.usage);          // 0.59.10: the provider's own count of the context
    } catch { }
  }, 'procurator-economy-meter');
  on('agent_end', async (event, ctx) => {
    const key = ctx?.sessionKey;
    try {
      if (ctx?.agentId !== 'main' || sessionKind(key) !== 'chat') return;
      const t = budget.get(key);
      if (over && t && (t.stopped || t.refused) && !providerError(event)) {
        let saved = null; try { saved = over(event, {key, runId: event?.runId ?? ctx?.runId ?? t.runId ?? null, calls: t.calls, usd: t.usd, stopped: t.stopped, refused: t.refused || 0}); } catch (e) { console.warn('[procurator-web] over-budget reply not kept: ' + String(e?.message || e).slice(0, 160)); }
        if (t.keep) t.keep(saved);
        // A reply that wrote itself up: the choice follows it. One the owner stopped (success false) is kept without a word.
        else if (saved?.text && notify && event?.success !== false) setTimer(() => { void Promise.resolve(notify(saved.text, 'over:' + (saved.id || Date.now()))).catch(() => { }); }, offerMs);
      }
      if (readOn && t && !providerError(event)) { try { readOn.ended(key, event, t); } catch (e) { console.warn('[procurator-web] long read: ' + String(e?.message || e).slice(0, 160)); } }      // 0.59.15: a read longer than one reply goes on by itself
      if (readOn) { try { readOn.room(key, event); } catch (e) { console.warn('[procurator-web] long read: ' + String(e?.message || e).slice(0, 160)); } }      // 0.59.19: a long conversation is shortened between two messages
      try { const used = toolsUsed(event); console.log('[procurator-web] tools used: ' + (used || 'none')); } catch { }
      const rec = turnRecord(event, event?.runId ?? ctx?.runId ?? '');
      if (rec && call) await call('activity_report', rec).catch(() => { });
    } catch { } finally { if (ctx?.agentId === 'main' && sessionKind(key) === 'chat') budget.end(key); }
  }, 'procurator-economy-turn-end');
  api.registerCommand({name: 'budget', description: 'Limits on one reply of your chat: /budget · /budget turn SOFT HARD · /budget usd AMOUNT · /budget read on|off · /budget on|off', channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
    try {
      ownerContext(ctx);
      const a = String(ctx.args || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
      let s = budget.settings();
      if (a[0] === 'on' || a[0] === 'off') s = budget.set({on: a[0] === 'on'});
      else if (a[0] === 'read' && (a[1] === 'on' || a[1] === 'off')) s = budget.set({read: a[1] === 'on'});
      else if (a[0] === 'turn' && a.length >= 2) {
        const soft = Number(a[1]), hard = a[2] !== undefined ? Number(a[2]) : Math.max(Number(a[1]) * 2, s.hard);
        if (!Number.isInteger(soft) || !Number.isInteger(hard) || soft < 2 || hard > 200) return {text: 'Use /budget turn SOFT HARD, for example /budget turn 40 60 (2 to 200 model calls).'};
        s = budget.set({soft, hard});
      } else if (a[0] === 'usd' && a.length === 2) {
        const v = Number(a[1].replace('$', ''));
        if (!(v >= 0.05 && v <= 20)) return {text: 'Use /budget usd AMOUNT, for example /budget usd 0.5 ($0.05 to $20).'};
        s = budget.set({usd: v});
      } else if (a.length) return {text: 'Use /budget, /budget usd 0.5, /budget turn 40 60, /budget read on|off, /budget on or /budget off.'};
      return {text: `Limits on one reply of your chat: ${s.on ? 'ON' : 'OFF'}.\n` +
        `• At ${money(s.usd)} (or ${s.soft} model calls, against loops) its tools stop, it writes up what it has, and you choose: "continue", or "assign an agent" to finish it from what is saved (/assign).\n` +
        `• A reply still running at ${money(s.usd * HARD_SHARE)} (or ${s.hard} calls) is stopped; what it had is saved too.\n` +
        `• Reading in one reply: ${s.read ? 'limited to what the gateway accepts for one model call: in a short conversation about 100,000 characters in a single step and two to three times that read one after another, less in a long conversation; past it a result is shortened and the reply writes up what it has' : 'NOT limited (a reply that reads too much is lost)'}.\n` +
        `Since the last restart: ${budget.stopped} repl${budget.stopped === 1 ? 'y' : 'ies'} stopped, ${budget.refused || 0} tool call${budget.refused === 1 ? '' : 's'} refused, ${budget.cut || 0} result${budget.cut === 1 ? '' : 's'} shortened.\n` +
        'Change: /budget usd 0.5 · /budget turn 40 60 · /budget read on|off · /budget off'};
    } catch (e) { return {text: String(e?.message || e)}; }
  }});
}
