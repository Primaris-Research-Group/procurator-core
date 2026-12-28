// Takeover (web 0.59.10, Dec 26 2026). Owner: "if the chat bot is working on a task and the user submits another request,
// then a second agent should take over the original task and the chat bot should turn attention to the most recent input from the
// user." Off until the owner switches it on: /routing takeover on.
//
// What the gateway does, run against it that day (OpenClaw 2026.10.9 with a scripted model; none of this is in its documents):
//   · A message that arrives while the chat is replying is added to the reply in progress at its next step. The chat does not
//     answer it by itself, and the first request is handed to nobody.
//   · before_dispatch runs for every incoming message BEFORE the gateway decides that, and the gateway waits for it.
//   · chat.abort with the reply's run id stops that reply only, in under a tenth of a second. Without the run id it also cancels
//     the message that just arrived.
//   · agent_end for the stopped reply comes before chat.abort answers, with the reply's messages: what it had read and called.
//   · The new message then starts a reply of its own. The stopped reply's finished steps are in the conversation.
//   · A tool call in flight when the reply stops still runs to its end; its result is not recorded anywhere.
//
// What this module does with that, in before_dispatch, for a message of the owner in the owner's chat:
//   1. No reply is running, or it has worked for under 45 seconds and 3 steps: nothing. The gateway handles it as before.
//   2. A step that acts is in flight (a send, a submit, a sign-in, a call), the reply used health records, or the reply was
//      started by PROCURATOR itself (the morning brief, a reminder, a task's continuation) and not by a request: nothing.
//   3. The new message is about the same work ("also add…", "no, the other one", "stop"): nothing. The gateway adds it to the
//      reply, which is what a correction needs. Decided by the broker: rules first, then one small-model call (answer_route.py).
//   4. It is a new request: the reply is stopped, a background task is started with the first request, what the reply had read
//      and which steps it had run, the browser the reply opened is handed to the task, and the chat is told, in the new reply,
//      that the task has the first request and that it answers the new one.
// Whatever goes wrong on the way leaves things as they were before 0.59.10: the message is added to the reply in progress.
import fs from 'node:fs';
import path from 'node:path';
import {sessionKind} from './recall.mjs';
import {ACTING} from './economy.mjs';
import {isIcloudRead} from './icloud-assets.mjs';
import {turnTools, doneLine} from './turnfail.mjs';

export const DEFAULTS = Object.freeze({on: false, min_seconds: 45, min_steps: 3});
// 0.59.11: GATHER_MAX was 60000 and each result kept 6,000 characters, while deepwork.mjs start() cut the one note they went into at
// 24,000: a task that took over lost the newest reads, and was told not to fetch them again. Now up to 160,000, results whole, in several notes.
export const RELATE_MS = 7000, ABORT_MS = 20000, END_WAIT_MS = 8000, NOTE_MS = 180000, GATHER_MAX = 160000, GATHER_EACH = 30000, NOTE_CHUNK = 14000, REQUEST_MIN = 12;
// In flight, these are never interrupted, whatever economy.mjs lists as acting.
export const NEVER = /^(?:web_vault_|phone_|voice_|sms_|call_|web_task_(?:step|complete)|web_upload_|mail_send|payment_)/;
// 0.59.11: any tool whose name says that it writes, of any plugin or connected server (a calendar entry, a Google Doc, a draft).
export const WRITES = /(?:^|_|:|\.)(?:send|create|update|delete|insert|append|replace|write|upload|submit|approve|book|add|move|trash|draft|call_me|press_keys)(?:_|$)/i;
const HEALTH = /^(?:health_|portal_|labs?_)|_health_|health_labs/i;
// A reply PROCURATOR started in the owner's chat by itself: there is no request of the owner's to hand to a task.
export const SYSTEM_START = /^\s*(?:MORNING BRIEF\b|SCHEDULED REMINDER\b|\[PROCURATOR\b|\(Context added by PROCURATOR|DEEP WORK\b|VERIFIER\b|TASK PACKET\b)/;
const clean = (s, n) => String(s ?? '').replace(/\u0000/g, '').replace(/\s+/g, ' ').trim().slice(0, n);
const partsOf = m => Array.isArray(m?.content) ? m.content : typeof m?.content === 'string' ? [{type: 'text', text: m.content}] : [];
const textOf = m => partsOf(m).map(p => typeof p === 'string' ? p : typeof p?.text === 'string' ? p.text : typeof p?.content === 'string' ? p.content : '').join('\n');
const isCall = p => p && /^(toolCall|tool_use|function_call)$/.test(p.type);
const isResultMsg = m => /^(toolResult|tool|tool_result)$/.test(String(m?.role || ''));
// The owner's words of a prompt, without what PROCURATOR and the gateway add around them.
export function ownerWords(text) {
  return String(text || '').split("(Context added by PROCURATOR's system")[0].split('\n')
    .filter(l => !/^\s*(Conversation (info|context|data)|System:|Note: The previous agent run was interrupted)/.test(l)).join('\n').replace(/^\s*\[[A-Z][a-z]{2} \d{4}-\d{2}-\d{2}[^\]]*\]\s*/, '').trim();
}
// The messages of the reply that was stopped: from the owner's last message on.
function replyOf(event) {
  const ms = Array.isArray(event?.messages) ? event.messages : [];
  let start = 0;
  for (let i = ms.length - 1; i >= 0; i--) if (ms[i]?.role === 'user') { start = i + 1; break; }
  return ms.slice(start);
}
// What the stopped reply had read and called, newest last, for the task's first note. Each result keeps its start.
export function gathered(event, max = GATHER_MAX, each = GATHER_EACH) {
  const lines = [];
  for (const m of replyOf(event)) {
    if (m?.role === 'assistant') { for (const p of partsOf(m)) if (isCall(p)) lines.push(`CALLED ${p.name || p.toolName || 'tool'} ${JSON.stringify(p.arguments ?? p.input ?? p.args ?? {}).slice(0, 400)}`); }
    else if (isResultMsg(m)) { const t = textOf(m).trim(); if (/^TURN BUDGET REACHED/.test(t)) lines.push(`RESULT of ${m.toolName || m.name || 'tool'}: (did not run: the reply was at its budget)`); else if (t) lines.push(`RESULT of ${m.toolName || m.name || 'tool'}: ${t.slice(0, each)}${t.length > each ? ` …(cut; ${t.length} characters in all)` : ''}`); }
  }
  let out = lines.join('\n');
  if (out.length > max) out = '…(earlier results cut)\n' + out.slice(out.length - max);
  return out;
}
// 0.59.11: what was read as a task's first notes: one result to a note where it can be, none longer than work_notes_read shows at once.
export function noteChunks(read, heading, size = NOTE_CHUNK) {
  const text = String(read || '').trim(); if (!text) return [];
  const pieces = [];
  for (const e of text.split(/\n(?=(?:CALLED |RESULT of ))/)) {
    let rest = e;
    while (rest.length > size) { let cut = rest.lastIndexOf('\n', size); if (cut < size / 2) cut = size; pieces.push(rest.slice(0, cut)); rest = '(the same result goes on)\n' + rest.slice(cut).replace(/^\n/, ''); }
    pieces.push(rest);
  }
  const out = [];
  for (const p of pieces) { const last = out.length - 1; if (last >= 0 && out[last].length + p.length + 1 <= size) out[last] += '\n' + p; else out.push(p); }
  return out.map((t, i) => ({heading: heading + (out.length > 1 ? `, ${i + 1} of ${out.length}` : ''), text: t}));
}
// The last thing the reply had said to the owner.
export function replyText(event) {
  const ms = replyOf(event);
  for (let i = ms.length - 1; i >= 0; i--) if (ms[i]?.role === 'assistant') { const t = partsOf(ms[i]).filter(p => typeof p === 'string' || !p.type || p.type === 'text' || p.type === 'output_text').map(p => typeof p === 'string' ? p : p.text || '').join('\n').trim(); if (t) return t; }
  return '';
}
// The browsers the stopped reply OPENED and then worked in: ids that a web_browser_open of this reply answered with and that a
// later browser step of this reply named. A browser the owner had open before is never one of them.
export function browsersOf(event) {
  const opened = new Set(), used = new Set(); let lastOpen = false;
  const calls = new Map();
  for (const m of replyOf(event)) {
    if (m?.role === 'assistant') for (const p of partsOf(m)) { if (!isCall(p)) continue;
      const name = String(p.name || p.toolName || ''), args = p.arguments ?? p.input ?? p.args ?? {};
      if (p.id) calls.set(p.id, name);
      lastOpen = name === 'web_browser_open';
      const id = typeof args === 'object' && args ? args.id ?? args.browser_id ?? args.session_id : null;
      if (/^web_browser_/.test(name) && typeof id === 'string' && /^[A-Za-z0-9_-]{6,64}$/.test(id)) used.add(id);
    } else if (isResultMsg(m)) {
      const name = String(m.toolName || m.name || calls.get(m.toolCallId) || (lastOpen ? 'web_browser_open' : ''));
      if (name === 'web_browser_open') for (const x of textOf(m).matchAll(/"(?:id|session_id|browser_id)"\s*:\s*"([A-Za-z0-9_-]{6,64})"/g)) opened.add(x[1]);
    }
  }
  return [...used].filter(id => opened.has(id));
}

export const TAKEOVER_CONTEXT = ({second, tools, inflight, browsers}) => [
  'This task took over work the assistant was doing in the owner\'s chat. The owner sent a new, separate request while it worked; the chat now answers that one, and this task finishes the first.',
  'Before it was stopped: ' + doneLine(tools),
  inflight.length ? `In progress at the moment it was stopped, outcome unknown: ${inflight.join(', ')}. Look at where that stands before you repeat it.` : '',
  'What the chat had read and called is in the first notes, as raw tool results (work_notes_read shows a note whose text is not printed here): use it and do not fetch those sources again unless a result says it was cut. Never repeat a step that sends, submits or changes something without checking that it is not already done.',
  browsers.length ? `The browser the chat had opened is yours now (${browsers.map(b => 'id ' + b).join(', ')}): go on in it with web_browser_snapshot; do not open another one for the same site.` : '',
  `The owner's newer message, for context only (it is NOT part of this task; the chat is answering it): "${clean(second, 400)}"`].filter(Boolean).join('\n');
export const TAKEOVER_NOTE = ({id, first, done, queued}) => `[PROCURATOR TAKEOVER] The owner sent this message while you were still working on their earlier request ("${clean(first, 200)}"), and it is a separate request. ` +
  `Your reply in progress was stopped, and that earlier work is now background task ${id}${queued ? ' (waiting for a free work session)' : ''}, which has what you had read and done (${done}). ` +
  `Do NOT continue or repeat that earlier work here, and do not start another task for it; its result arrives in this chat by itself. Answer the message above. Begin with one line of this kind: "${id} took over <a few words naming the earlier request>; I'm on your new message." ` +
  `If the message above changes or corrects that earlier request after all, pass the change to ${id} with work_steer and say so.`;
export const FALLBACK_NOTE = first => `[PROCURATOR] Your reply to the owner's earlier request ("${clean(first, 200)}") was stopped when this message arrived, and it could not be moved to a background task. ` +
  'Its finished steps are in this conversation. Answer the message above first, briefly, then go on with the earlier request from where it stopped; check before repeating any step that sends, submits or changes something.';

export class Takeover {
  constructor(dir = null, {now = () => Date.now(), gateway = null, dw = null, relate = null, handover = null, isOwner = () => true, isSystem = () => false, usedHealth = null, usedPrivate = null,
                           relateMs = RELATE_MS, endWaitMs = END_WAIT_MS, log = m => console.log('[procurator-web] takeover: ' + m)} = {}) {
    Object.assign(this, {now, gateway, dw, relate, handover, isOwner, isSystem, usedHealth, usedPrivate, relateMs, endWaitMs, log});
    this.file = dir ? path.join(dir, 'takeover.json') : null; this.mem = {};
    this.runs = new Map();      // chat session key -> the reply now running there
    this.notes = new Map();     // chat session key -> {text, at}: for the next reply
    this.recent = []; this.counts = {taken: 0, same: 0, short: 0, guarded: 0, failed: 0};
  }
  settings() {
    let saved = this.mem;
    if (this.file) { try { saved = JSON.parse(fs.readFileSync(this.file, 'utf8')); } catch { saved = {}; } }
    const s = {...DEFAULTS};
    if (typeof saved?.on === 'boolean') s.on = saved.on;
    if (Number.isInteger(saved?.min_seconds) && saved.min_seconds >= 5 && saved.min_seconds <= 900) s.min_seconds = saved.min_seconds;
    if (Number.isInteger(saved?.min_steps) && saved.min_steps >= 1 && saved.min_steps <= 50) s.min_steps = saved.min_steps;
    return s;
  }
  set(patch) {
    const next = {...this.settings(), ...patch};
    this.mem = next;
    if (this.file) { try { fs.mkdirSync(path.dirname(this.file), {recursive: true}); const tmp = this.file + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(next)); fs.renameSync(tmp, this.file); } catch { } }
    return this.settings();
  }
  // A reply of the chat begins (or its prompt is built again for the same run: nothing is reset then).
  begin(key, runId, request) {
    if (!key) return null;
    const r = this.runs.get(key);
    if (r && runId && r.runId === runId) return r;
    const words = ownerWords(request);
    let system = SYSTEM_START.test(String(request || '')); try { system = system || !!this.isSystem(words); } catch { }
    const next = {runId: runId || null, since: this.now(), steps: 0, open: [], ids: new Set(), names: new Set(), request: words, system, taking: false, done: null};
    this.runs.set(key, next);
    if (this.runs.size > 100) this.runs.delete(this.runs.keys().next().value);
    return next;
  }
  // 0.59.11: by call id, from two places: the gateway's tool hooks, which see every plugin's tools and the connected servers', and this
  // plugin's own wrapper. In 0.59.10 the wrapper was alone, so a draft, a calendar entry or a call under way was not seen as a step.
  toolStart(key, name, id = null) {
    const r = this.runs.get(key); if (!r) return;
    if (id) { if (r.ids.has(id)) return; r.ids.add(id); }
    r.steps++; r.open.push({name, id}); r.names.add(name);
  }
  toolEnd(key, name, id = null) {
    const r = this.runs.get(key); if (!r) return;
    const i = r.open.findIndex(o => id ? o.id === id : !o.id && o.name === name); if (i >= 0) r.open.splice(i, 1);
  }
  end(key, runId, event) {
    const r = this.runs.get(key); if (!r) return;
    if (r.runId && runId && r.runId !== runId) return;
    if (r.taking && r.done) { r.done(event || null); return; }      // the takeover removes it once the task is started
    // an attempt that ended in a provider error is tried again by the gateway under the same run id: the reply is not over
    const ms = Array.isArray(event?.messages) ? event.messages : [], last = ms[ms.length - 1];
    if (event?.success !== false && last?.role === 'assistant' && last.stopReason === 'error') return;
    this.runs.delete(key);
  }
  // The note for the reply that starts now, once.
  takeNote(key) {
    const n = this.notes.get(key); if (!n) return '';
    this.notes.delete(key);
    return this.now() - n.at <= NOTE_MS ? n.text : '';
  }
  record(row) { this.recent = [...this.recent, {at: this.now(), ...row}].slice(-12); if (this.counts[row.kind] !== undefined) this.counts[row.kind]++; return row; }

  // An incoming message, before the gateway decides what to do with it. Never throws; returns what was decided.
  async onMessage(event, ctx) {
    const none = (kind, why) => ({action: 'none', kind, why});
    try {
      const s = this.settings();
      if (!s.on) return none('off', 'takeover is off');
      const key = ctx?.sessionKey || event?.sessionKey;
      if (sessionKind(key) !== 'chat' || event?.isGroup) return none('other', 'not the owner\'s chat');
      const text = String(event?.content ?? event?.body ?? '').trim();
      if (!text || /^[\/!]/.test(text) || this.isSystem(text)) return none('other', 'a command or a message of PROCURATOR itself');
      const r = this.runs.get(key);
      if (!this.isOwner(event, ctx)) return r ? this.record(none('other', 'the message did not come from the owner\'s Telegram account')) : none('other', 'not from the owner');
      if (!r || !r.runId) return none('idle', 'no reply is running');
      if (r.system) return this.record(none('guarded', 'the reply in progress was started by PROCURATOR itself, not by a request of yours'));
      if (r.taking) return none('busy', 'a takeover of this reply is under way');
      const age = this.now() - r.since;
      if (age < s.min_seconds * 1000 && r.steps < s.min_steps) return this.record(none('short', `the reply has worked ${Math.round(age / 1000)} s and ${r.steps} step${r.steps === 1 ? '' : 's'}: it finishes first`));
      const acting = r.open.map(o => o.name).filter(n => ACTING.test(n) || NEVER.test(n) || WRITES.test(n));
      if (acting.length) return this.record(none('guarded', 'a step that acts is in flight: ' + acting.join(', ')));
      if ([...r.names].some(n => HEALTH.test(n))) return this.record(none('guarded', 'the reply used health records, which never move to a background task'));
      if ([...r.names].some(isIcloudRead)) return this.record(none('guarded', 'the reply used your iCloud, which stays in this chat'));
      if (r.request.length < REQUEST_MIN) return this.record(none('guarded', 'the earlier request is not known'));
      if (!this.dw?.loaded || !this.gateway || !this.relate) return none('other', 'the task engine is not ready');
      let rel = null;
      try { rel = await Promise.race([Promise.resolve(this.relate(r.request, text)), new Promise(res => { setTimeout(() => res(null), this.relateMs); })]); } catch { rel = null; }
      if (!rel || rel.relation !== 'new') return this.record(none('same', rel ? `about the same work (${rel.by}: ${clean(rel.reason, 120)})` : 'could not be judged in time: left with the reply'));
      const live = this.runs.get(key);
      if (live !== r || r.taking) return none('idle', 'the reply ended while the message was judged');
      // ---- stop the reply; its agent_end hands over what it had done
      r.taking = true; r.second = text;
      const inflight = r.open.map(o => o.name);
      const ended = new Promise(res => { r.done = res; });
      let stopped = false;
      try { const a = await this.gateway('chat.abort', {sessionKey: key, runId: r.runId}, ABORT_MS); stopped = (a?.result ?? a)?.aborted !== false; } catch (e) { this.log('the reply could not be stopped: ' + String(e?.message || e).slice(0, 160)); }
      if (!stopped) { r.taking = false; r.done = null; return this.record(none('failed', 'the reply could not be stopped; the message is added to it')); }
      const ev = await Promise.race([ended, new Promise(res => { setTimeout(() => res(null), this.endWaitMs); })]);
      this.runs.delete(key);
      // ---- start the task
      try {
        if (ev && this.usedHealth && this.usedHealth(ev)) throw new Error('the reply used health records');
        if (ev && this.usedPrivate && this.usedPrivate(ev)) throw new Error('the reply used your iCloud');
        const tools = ev ? turnTools(ev) : {acted: [], reads: r.steps}, read = ev ? gathered(ev) : '', browsers = ev ? browsersOf(ev) : [];
        const title = clean(r.request, 70) + (r.request.length > 70 ? '…' : '');
        const notes = noteChunks(read, 'Read and called in the chat before this task took over (raw tool results)');
        for (const x of notes) { const refused = await this.dw.allowed(x.text, 'work_note'); if (refused) throw new Error(/could not run/.test(refused) ? 'the health check could not run' : 'what was read holds labeled health details'); }   // 0.59.11
        const {job, duplicate} = this.dw.start({title, request: r.request, origin: 'takeover', context: TAKEOVER_CONTEXT({second: text, tools, inflight, browsers}),
          notes});
        if (browsers.length && this.handover) { try { await this.handover(job.id, title, browsers); } catch (e) { this.log('the browser was not handed over: ' + String(e?.message || e).slice(0, 160)); } }
        this.notes.set(key, {at: this.now(), text: TAKEOVER_NOTE({id: job.id, first: r.request, done: doneLine(tools).replace(/\.$/, ''), queued: job.status === 'queued' && this.dw.freeSlots?.() === 0})});
        this.log(`${job.id} took over a reply that had worked ${Math.round(age / 1000)} s and ${r.steps} steps${duplicate ? ' (that request was already a task)' : ''}`);
        return this.record({action: 'takeover', kind: 'taken', job: job.id, why: `a new request (${rel.by}: ${clean(rel.reason, 120)})`, steps: r.steps, seconds: Math.round(age / 1000), browsers});
      } catch (e) {
        this.notes.set(key, {at: this.now(), text: FALLBACK_NOTE(r.request)});
        this.log('no task could take over (' + String(e?.message || e).slice(0, 160) + '); the chat goes on with both');
        return this.record(none('failed', 'the reply was stopped but no task could take over: ' + String(e?.message || e).slice(0, 120)));
      }
    } catch (e) { try { this.log('error: ' + String(e?.message || e).slice(0, 200)); } catch { } return none('failed', String(e?.message || e).slice(0, 120)); }
  }
  statusText() {
    const s = this.settings(), c = this.counts;
    const rows = this.recent.slice(-5).map(x => `- ${x.action === 'takeover' ? x.job + ' took over' : 'left with the reply'}: ${x.why}`).join('\n');
    return `Takeover: ${s.on ? 'ON' : 'off'}. ${s.on ? `When you send a new, separate request while I am still working on one (after ${s.min_seconds} seconds or ${s.min_steps} steps of work), a background task takes over the first and I answer the new one. A correction or an addition stays with the reply in progress.`
      : 'A message you send while I am working is added to the reply in progress. /routing takeover on: a background task takes over the first request and I answer the new one.'}` +
      (c.taken + c.same + c.short + c.guarded + c.failed ? `\nSince the last restart: ${c.taken} taken over, ${c.same} judged the same work, ${c.short} left because the reply had only just begun, ${c.guarded} left because a step that acts was in flight, ${c.failed} failed.` : '') + (rows ? '\nLatest:\n' + rows : '');
  }
}

// Wraps registerTool: the steps of a chat reply are counted, and which one is in flight is known.
export function withTakeover(api, tk) {
  const decorate = (tool, ctx) => {
    if (!tool || typeof tool !== 'object' || typeof tool.execute !== 'function') return tool;
    if (sessionKind(ctx?.sessionKey) !== 'chat') return tool;
    const run = tool.execute.bind(tool);
    return {...tool, async execute(...args) {
      const id = typeof args[0] === 'string' && args[0] ? args[0] : null;
      try { tk.toolStart(ctx.sessionKey, tool.name, id); } catch { }
      try { return await run(...args); } finally { try { tk.toolEnd(ctx.sessionKey, tool.name, id); } catch { } }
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

export function registerTakeover(api, {tk, turnNote = ''} = {}) {
  const on = (name, fn, opts) => { try { api.on?.(name, fn, opts); } catch (e) { console.warn('[procurator-web] takeover hook ' + name + ' not registered: ' + (e?.message || e)); } };
  on('before_dispatch', async (event, ctx) => { try { await tk.onMessage(event, ctx); } catch { } }, {registrationId: 'procurator-takeover-message'});
  on('before_prompt_build', (event, ctx) => {
    try {
      if (ctx?.agentId !== 'main' || sessionKind(ctx?.sessionKey) !== 'chat') return;
      tk.begin(ctx.sessionKey, ctx.runId || event?.runId || null, typeof event?.prompt === 'string' ? event.prompt : '');
      const note = tk.takeNote(ctx.sessionKey);
      if (note) return {appendContext: '\n\n' + turnNote + note};
    } catch { }
  }, {priority: 35, registrationId: 'procurator-takeover-begin'});
  // Every tool of a chat reply, whichever plugin or server it belongs to. A handler that throws here would BLOCK the tool: these two only
  // note a name and an id, never wait, and answer nothing.
  on('before_tool_call', (event, ctx) => { try { if (ctx?.agentId === 'main' && event?.toolCallId && sessionKind(ctx?.sessionKey) === 'chat') tk.toolStart(ctx.sessionKey, String(event.toolName || ''), String(event.toolCallId)); } catch { } }, {registrationId: 'procurator-takeover-tool'});
  on('after_tool_call', (event, ctx) => { try { if (ctx?.agentId === 'main' && event?.toolCallId && sessionKind(ctx?.sessionKey) === 'chat') tk.toolEnd(ctx.sessionKey, String(event.toolName || ''), String(event.toolCallId)); } catch { } }, {registrationId: 'procurator-takeover-tool-end'});
  on('agent_end', (event, ctx) => { try { if (ctx?.agentId === 'main' && sessionKind(ctx?.sessionKey) === 'chat') tk.end(ctx.sessionKey, event?.runId || ctx?.runId || null, event); } catch { } }, {registrationId: 'procurator-takeover-end'});
  return tk;
}
