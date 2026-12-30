// A failed reply gets a code, a cause and a next step (web 0.59.9, Dec 26 2026).
//
// On Dec 26 a reply of the owner's chat ended with the gateway's own words: "Context compaction succeeded, but the later model
// request still failed. Auto-compaction failed before the next model request. Try again or run /compact. Completed tool actions
// were not replayed; verify their effects before retrying." It names no cause (the gateway keeps the reason in its log), it does
// not say which actions had run, and its advice did not work: /compact, then "continue", failed the same way.
//
// What this module does, in code (no model is asked): when a reply of the owner's chat ends in failure, it
//   1. gives the failure a CODE from the gateway's error text (the list below; P-RUN-0 when nothing matches);
//   2. reads from the reply itself what had run: steps that act (a press, a card, a draft, a call) by name and count, or
//      "only reading";
//   3. sends the owner one message: the code, what happened, what ran before it stopped, and what to do next;
//   4. keeps the last 50 in turn-errors.json for /errors.
// The gateway's own line still arrives first: changing it on the way out needs a message_sending hook, which switches off the
// Telegram preview for every chat on OpenClaw 2026.10.9 (sent.mjs).
//
// 0.59.10: how a failure reaches a plugin, read off the running gateway (OpenClaw 2026.10.9 with a scripted model, Dec 26). 0.59.9
// was written from the gateway's code and tested with made-up events, and had two of the three wrong.
//   · A provider error (500, 429, a bad key): agent_end says success TRUE and carries no error. The failure is in the reply's
//     last assistant message: stopReason "error" and errorMessage. agent_end comes once per attempt, and the gateway tries up to
//     five times over about 40 seconds. 0.59.9 said nothing. Now the last attempt is reported, once no later attempt has come.
//   · The context check refusing the next model call: success false, error "Context overflow: prompt too large for the model
//     (precheck)". 0.59.9 called that P-CTX-2 and advised /compact; in a reply that had read something it is P-CTX-1.
//   · A stop (the owner's /stop, a takeover): success false and NO error text. 0.59.9 answered every stop with P-RUN-0.
import fs from 'node:fs';
import path from 'node:path';
import {sessionKind} from './recall.mjs';
import {ACTING} from './economy.mjs';
import {toolLines} from './toolfail.mjs';

// [code, what the gateway's text looks like, title, what happened, what to do next]. The first match wins.
export const CODES = [
  ['P-CTX-1', /auto-compaction (?:failed|timed out) before the next model request|compaction[_ ]failure|compaction succeeded, but the later model request/i,
    'the reply ran out of room',
    'That reply read more than the model can take in one call. A reply in progress cannot be shortened, so the gateway stopped it.',
    'Say "continue" and I go on from where it stopped. I now stop reading at the limit and write up what I have, so a long document goes through in parts. If it fails again at once, send /compact, then "continue".'],
  ['P-CTX-2', /context overflow|prompt (?:is )?too large|context window exceeded|exceeds the model'?s context window|maximum context length/i,
    'the conversation is too long for the model',
    'The conversation together with this request no longer fits the model.',
    'Send /compact (it keeps a summary) or /new (a fresh conversation), then ask again.'],
  ['P-MOD-BILL', /credit balance|billing|insufficient (?:funds|quota|credits?)|quota exceeded|payment required|\b402\b/i,
    'the AI provider refused for billing',
    'The provider of the model this chat runs on refused the request over the account\'s balance or quota.',
    'Top up that provider\'s API account, or switch the chat to another model with /ai, then say "continue".'],
  ['P-MOD-AUTH', /invalid (?:x-)?api[- ]key|incorrect api key|authentication (?:failed|error)|unauthori[sz]ed|\b401\b|no api key found/i,
    'the AI provider refused the key',
    'The provider of the model this chat runs on did not accept its API key.',
    'Replace that key on the dashboard (Keys), or switch the chat to another model with /ai, then say "continue".'],
  ['P-MOD-429', /\b429\b|rate.?limit|too many requests/i,
    'the AI provider is limiting requests',
    'The provider of the model this chat runs on answered that too many requests or tokens were sent in a short time.',
    'Wait a minute and say "continue". If it keeps happening, /ai switches the chat to another model.'],
  ['P-MOD-5XX', /overloaded|service unavailable|bad gateway|internal server error|\b(?:http|status)[ :]*5\d\d\b|\b(?:500|502|503|504|529)\b/i,
    'the AI provider had an outage',
    'The provider of the model this chat runs on failed on its side.',
    'Say "continue" in a minute. /ai switches the chat to another model if it lasts.'],
  ['P-TIME', /time ?out|timed out|deadline/i,
    'the reply ran out of time',
    'The reply was still working when its time ended (30 minutes at most).',
    'Say "continue" and I go on from what is done. For work longer than half an hour, ask for it "as a background task".'],
  ['P-NET', /ECONNRESET|ENOTFOUND|ECONNREFUSED|EAI_AGAIN|socket hang up|fetch failed|network error/i,
    'a connection dropped',
    'The connection to the model\'s provider dropped in the middle of the reply.',
    'Say "continue".']];
export const UNKNOWN = ['P-RUN-0', null, 'the reply stopped with an error', 'The reply ended with an error PROCURATOR has no code for yet.',
  'Say "continue" to try again. If it repeats, send this message to whoever maintains your PROCURATOR.'];
// The owner stopped it (/stop), or the turn budget did and said so itself: not a failure to explain.
const STOPPED = /abort|cancel|stopp?ed by|interrupt/i;

// tools: what had run in the reply (turnTools). A context refusal in a reply that had read or done something is the reply's own
// reading (P-CTX-1); with nothing run it is the conversation (P-CTX-2).
export function classify(err, tools = null) {
  const text = String(err || '');
  for (const row of CODES) if (row[1].test(text)) {
    if (row[0] === 'P-CTX-2' && tools && ((tools.reads || 0) > 0 || (tools.acted || []).length)) return CODES[0];
    return row;
  }
  return UNKNOWN;
}
// How this attempt of a reply ended, as the gateway reports it: null (it did not fail, or it was stopped), or {err, soft}.
// soft: a provider error inside a reply the gateway still calls successful; it may try again.
export function failureOf(event) {
  const said = String(event?.error?.message || event?.error || event?.reason || '').trim();
  if (event?.success === false) return said && !(STOPPED.test(said) && !/time ?out|timed out|deadline|compaction/i.test(said)) ? {err: said, soft: false} : null;
  const ms = Array.isArray(event?.messages) ? event.messages : [], last = ms[ms.length - 1];
  if (last?.role === 'assistant' && last.stopReason === 'error') return {err: String(last.errorMessage || 'the model call failed').trim(), soft: true};
  return null;
}

const partsOf = m => Array.isArray(m?.content) ? m.content : typeof m?.content === 'string' ? [{type: 'text', text: m.content}] : [];
const isResult = p => p && /^(tool_result|toolResult|function_call_output)$/.test(p.type);
// What ran in the reply that failed: {acted: [[name, count]], reads: n}. A step that acts is one of economy.mjs ACTING.
export function turnTools(event) {
  const ms = Array.isArray(event?.messages) ? event.messages : [];
  let start = -1;
  for (let i = ms.length - 1; i >= 0; i--) { const m = ms[i]; if (m?.role === 'user' && !(partsOf(m).length && partsOf(m).every(isResult))) { start = i; break; } }
  const acted = new Map(); let reads = 0;
  const seen = name => { if (!name) return; if (ACTING.test(name)) acted.set(name, (acted.get(name) || 0) + 1); else reads++; };
  for (const m of ms.slice(start + 1)) {
    if (m?.role !== 'assistant') continue;
    for (const p of partsOf(m)) if (p && /^(toolCall|tool_use|function_call)$/.test(p.type)) seen(String(p.name || p.toolName || ''));
    if (Array.isArray(m.toolCalls)) for (const c of m.toolCalls) seen(String(c?.name || c?.function?.name || ''));
  }
  return {acted: [...acted.entries()], reads};
}
const words = name => String(name).replace(/^web_/, '').replace(/_/g, ' ');
export function doneLine({acted = [], reads = 0} = {}) {
  if (acted.length) return 'these steps ran and stay done, so check before repeating them: ' + acted.map(([n, c]) => words(n) + (c > 1 ? ' ×' + c : '')).join(', ') + (reads ? `; plus ${reads} read${reads === 1 ? '' : 's'}` : '') + '.';
  return reads ? `only reading (${reads} read${reads === 1 ? '' : 's'} or lookup${reads === 1 ? '' : 's'}). Nothing was sent, submitted or changed.` : 'nothing had run yet.';
}
export function explain({err = '', tools = {}} = {}) {
  const [code, , title, what, next] = classify(err, tools);
  const said = String(err || '').replace(/\s+/g, ' ').trim();
  return {code, title, text: [`PROCURATOR error ${code}: ${title}`, `What happened: ${what}`, `Before it stopped: ${doneLine(tools)}`, `Next: ${next}`,
    said ? `The gateway's own words: "${said.length > 220 ? said.slice(0, 219) + '…' : said}"` : null, 'Earlier errors: /errors'].filter(Boolean).join('\n')};
}

export class TurnErrors {
  constructor(dir = null, {now = () => Date.now(), keep = 50} = {}) { this.file = dir ? path.join(dir, 'turn-errors.json') : null; this.now = now; this.keep = keep; this.mem = []; }
  list() { if (!this.file) return this.mem; try { const v = JSON.parse(fs.readFileSync(this.file, 'utf8')); return Array.isArray(v) ? v : []; } catch { return []; } }
  add(row) {
    const all = [...this.list(), {at: this.now(), ...row}].slice(-this.keep);
    this.mem = all;
    if (this.file) { try { const tmp = this.file + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(all)); fs.renameSync(tmp, this.file); } catch { } }
    return all;
  }
}

// settleMs: how long after a provider error to wait for the gateway's next attempt before telling the owner (its attempts came up
// to 23 seconds apart). A failure the gateway itself calls final is told at once.
export const SETTLE_MS = 30000;
export function registerTurnFail(api, {errors = new TurnErrors(), toolErrors = null, notify = null, ownerContext = () => { }, budget = null, recover = null, timeZone = 'America/New_York',
                                      settleMs = SETTLE_MS, setTimer = (fn, ms) => { const t = setTimeout(fn, ms); t.unref?.(); return t; }, clearTimer = clearTimeout} = {}) {
  const sent = new Set(), waiting = new Map();      // run id -> {timer, out}
  const tell = async (id, out, again = null) => {
    if (sent.has(id)) return null;
    sent.add(id); if (sent.size > 200) sent.delete(sent.values().next().value);
    errors.add({code: out.code, title: out.title, err: out.err.slice(0, 400), acted: out.tools.acted, reads: out.tools.reads});
    console.log(`[procurator-web] turn error ${out.code} (${out.title}): ${out.err.slice(0, 200) || 'no error text'}`);
    if (again && again()) return {...out, again: true};      // 0.59.15: done again by itself, and the owner was told so (readon.mjs)
    if (notify) await Promise.resolve(notify(out.text, id)).catch(() => { });
    return out;
  };
  const hook = async (event, ctx) => {
    try {
      const key = ctx?.sessionKey;
      if (ctx?.agentId !== 'main' || sessionKind(key) !== 'chat') return null;
      const id = String(event?.runId || ctx?.runId || key);
      const f = failureOf(event);
      const held = waiting.get(id);
      if (held) { clearTimer(held.timer); waiting.delete(id); }       // a later attempt of the same reply: it decides
      if (!f) return null;
      if (budget?.get?.(key)?.stopped) return null;            // the turn budget stopped it and told the owner so (economy.mjs)
      if (sent.has(id)) return null;
      const tools = turnTools(event), out = {...explain({err: f.err, tools}), err: f.err, tools};
      const again = recover ? () => { try { return !!recover(key, event, out); } catch { return false; } } : null;
      if (!f.soft || !(settleMs > 0)) return await tell(id, out, again);
      waiting.set(id, {out, timer: setTimer(() => { waiting.delete(id); void tell(id, out, again); }, settleMs)});
      if (waiting.size > 50) { const [old, w] = waiting.entries().next().value; clearTimer(w.timer); waiting.delete(old); }
      return out;
    } catch { return null; }
  };
  try { api.on?.('agent_end', hook, {registrationId: 'procurator-turn-errors'}); } catch (e) { console.warn('[procurator-web] turn errors hook not registered: ' + (e?.message || e)); }
  try {
    api.registerCommand?.({name: 'errors', description: 'The last replies that failed, each with its code and cause: /errors', channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
      try {
        ownerContext(ctx);
        const rows = errors.list().slice(-8).reverse();
        const tools = toolErrors ? toolLines(toolErrors, {timeZone}) : '';      // 0.59.23: single tool steps that failed, each with its reason
        if (!rows.length) return {text: (tools ? tools + '\n\n' : '') + 'No reply has failed since this was installed. When one does, you get its code, what happened, what had run, and what to do next.'};
        const when = t => new Intl.DateTimeFormat('en-US', {timeZone, month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'}).format(new Date(t));
        return {text: (tools ? tools + '\n\n' : '') + 'Replies that failed, newest first:\n' + rows.map(r => `• ${when(r.at)} · ${r.code} · ${r.title}. Before it stopped: ${doneLine(r)}${r.err ? ' Gateway: "' + String(r.err).slice(0, 140) + '"' : ''}`).join('\n') +
          '\nCodes: P-CTX-1 a reply read more than one model call holds · P-CTX-2 the conversation is too long · P-MOD-429 provider rate limit · P-MOD-BILL provider billing · P-MOD-AUTH provider key · P-MOD-5XX provider outage · P-TIME out of time · P-NET connection · P-RUN-0 other'};
      } catch (e) { return {text: String(e?.message || e)}; }
    }});
  } catch (e) { console.warn('[procurator-web] command /errors not registered: ' + (e?.message || e)); }
  return {hook, errors, waiting};
}
