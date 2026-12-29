// Over budget: an agent can take over a reply (web 0.59.11, Dec 27 2026). Owner: "If a task goes over budget then an option to assign
// an agent should be given and its progress should be saved and available to the agent which is taking over the task."
//
//   1. A reply of the owner's chat ends over its budget (economy.mjs: $0.50, or the guard against loops). What it had read and called
//      is kept, in code, from the reply's own messages: reply-progress.json in the plugin's state folder, private to the gateway. No
//      model is asked. It is on disk before the owner is told, so a restart loses nothing.
//   2. The owner gets one message with the choice: "continue" (the assistant goes on here, with a new budget) or "assign an agent".
//   3. "assign an agent" (or /assign, /assign legal, /assign research sonnet) starts a background task with the request, the steps that
//      ran, everything read (its first notes, each source on its own), the answer so far, and the browser the reply had opened, if it is
//      still open. No model call is spent on starting it. The task may spend what /heavy allows for one task ($2.00 as shipped).
//   4. "continue" and over budget again: the progress adds up. The agent gets all of it, under the first request.
//
// Never kept or moved: a reply that used health records (health details do not go into task records; dw.allowed is asked for each piece
// before a task starts), and a reply that used the owner's iCloud (icloud-assets.mjs usedIcloud). Nothing starts without the owner's word.
import fs from 'node:fs';
import path from 'node:path';
import {sessionKind} from './recall.mjs';
import {ownersTurn} from './ownerturn.mjs';
import {turnTools, doneLine} from './turnfail.mjs';
import {gathered, browsersOf, ownerWords, noteChunks, replyText, SYSTEM_START} from './takeover.mjs';

export const FRESH_MS = 12 * 3600000, KEEP_MS = 7 * 86400000, KEEP = 3, READ_MAX = 160000, REQUEST_MIN = 12;
export const TASK_USD = 2;
const clean = (s, n) => String(s ?? '').replace(/\u0000/g, '').replace(/\s+/g, ' ').trim().slice(0, n);
const money = v => '$' + (Number(v) || 0).toFixed(2);
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
// "continue" is not a request of its own: it goes on with the one before it.
export const GO_ON = /^\s*(?:(?:ok(?:ay)?|yes|yep|sure|please|s[ií]|dale|vale)[\s,.!]+)*(?:continue|go on|go ahead|keep going|carry on|proceed|resume|more|next|contin[uú]a|sigue|adelante|prosigue)\b.{0,60}$/i;

// ---- the owner's words
const AGENT = "(?:(?:an?|the|another|a second|one of the|your|my|un|una|el|la|otro|al)\\s+)?(?:([a-záéíóúñ]+(?:[ -][a-záéíóúñ]+){0,2})\\s+)?(?:agent|agente)";
const AGENTE = "(?:un|el|al|otro|mi)\\s+agente(?:\\s+(?:de\\s+)?(legal|general|m[eé]dico|investigaci[oó]n|documentos|correo|correspondencia|finanzas|financiero|navegador|llamadas))?(?![a-záéíóúñ])";
const LEAD = "(?:(?:ok(?:ay)?|yes|yep|yeah|sure|please|then|and|go ahead(?: and)?|let'?s|can you|could you|i want you to|s[ií]|dale|vale|por favor)[\\s,.!:]+)*";
const FORMS = [
  new RegExp(`^\\s*${LEAD}assign\\s+(?:(?:it|this|that|the (?:rest|task|work|request)|everything)\\s+)?(?:to\\s+)?${AGENT}\\b`, 'i'),
  new RegExp(`^\\s*${LEAD}assign\\s+(?:it|this|that|one)\\s*[.!]?\\s*$`, 'i'),
  new RegExp(`^\\s*${LEAD}(?:let|have|get)\\s+${AGENT}\\s+(?:to\\s+)?(?:take (?:it |this |that )?over|finish|continue|handle|complete|go on|pick (?:it|this) up|do (?:it|this|that|the rest))\\b`, 'i'),
  new RegExp(`^\\s*${LEAD}(?:hand|give|pass|move)\\s+(?:it|this|that|the (?:rest|task|work))\\s+(?:over\\s+|off\\s+)?to\\s+${AGENT}\\b`, 'i'),
  new RegExp(`^\\s*${LEAD}(?:make|turn|move|finish|run|continue|do)\\s+(?:it|this|that|the rest)\\s+(?:in(?:to)?|as|a)?\\s*(?:(?:a|the)\\s+)?background(?:\\s+task)?\\b`, 'i'),
  new RegExp(`^\\s*${LEAD}as[ií]gna(?:r|lo|le|selo)?\\s+(?:a\\s+)?${AGENTE}`, 'i'),
  new RegExp(`^\\s*${LEAD}(?:p[aá]sa(?:lo|selo)|d[aá](?:lo|selo))\\s+(?:a\\s+)?${AGENTE}`, 'i'),
  new RegExp(`^\\s*${LEAD}que\\s+(?:lo|la)\\s+(?:termine|siga|haga|contin[uú]e)\\s+${AGENTE}`, 'i')];
// The agents' Spanish names, where they are not the English ones.
const ES = {investigacion: 'research', documentos: 'documents', correo: 'correspondence', correspondencia: 'correspondence', finanzas: 'financial', financiero: 'financial', medico: 'medical', navegador: 'browser', llamadas: 'phone calls'};
const NOT_NAMES = new Set(['new', 'better', 'different', 'good', 'background', 'other', 'second', 'free', 'separate', 'nuevo', 'mejor', 'over to an', 'to an', 'to the', 'it to an', 'it to the']);
// Does this whole message ask for an agent to take over? {name, extra} or null. extra: true when it says more than that ("... and only
// use the 2026 edition"), which then goes to the task with the request. "Send my insurance agent the form" is not one of these forms.
export function assignIntent(text) {
  const t = String(text ?? '').trim();
  if (!t || t.length > 400 || /\b(?:don'?t|do not|never|not)\s+(?:assign|hand|give|pass|let|have|make|move)\b/i.test(t) || /^\s*(?:how|what|why|when|which|who|c[oó]mo|qu[eé](?!\s+l[oa]\b)|por qu[eé])\b/i.test(t)) return null;
  for (const re of FORMS) {
    const m = re.exec(t); if (!m) continue;
    const said = clean(m[1], 40).toLowerCase(), name = ES[said.normalize('NFD').replace(/[\u0300-\u036f]/g, '')] || said;
    const rest = t.slice(m[0].length).replace(/^[\s,.;:!-]+/, '').replace(/\b(?:please|thanks|thank you|por favor|gracias)\b|[\s.!]+$/gi, '').trim();
    return {name: name && !NOT_NAMES.has(name) ? name : null, extra: rest.length >= 4 && !/^(?:to |and )?(?:take (?:it |this )?over|finish(?: it| this)?|continue|do it|complete it)$/i.test(rest)};
  }
  return null;
}

// ---- what is kept of an over-budget reply
export class Progress {
  constructor(dir = null, {now = () => Date.now()} = {}) { this.file = dir ? path.join(dir, 'reply-progress.json') : null; this.now = now; this.mem = []; }
  list() {
    let rows = this.mem;
    if (this.file) { try { const v = JSON.parse(fs.readFileSync(this.file, 'utf8')); rows = Array.isArray(v) ? v : []; } catch { rows = this.mem; } }
    return rows.filter(r => r && r.id && this.now() - (r.at || 0) < KEEP_MS);
  }
  write(rows) {
    this.mem = rows.slice(-KEEP);
    if (!this.file) return;
    fs.mkdirSync(path.dirname(this.file), {recursive: true});
    const tmp = this.file + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(this.mem), {mode: 0o600}); fs.renameSync(tmp, this.file);
  }
  put(row) { this.write([...this.list().filter(r => r.id !== row.id), row]); return row; }
  // The newest progress no agent has taken yet, from this chat, not older than FRESH_MS.
  open(key = null) { return this.list().filter(r => !r.job && (!key || r.key === key) && this.now() - r.at < FRESH_MS).pop() || null; }
  last(key = null) { return this.list().filter(r => !key || r.key === key).pop() || null; }
}

const merge = (a, b) => { const m = new Map(a.acted || []); for (const [n, c] of b.acted || []) m.set(n, (m.get(n) || 0) + c); return {acted: [...m.entries()], reads: (a.reads || 0) + (b.reads || 0)}; };
// The reply without the calls that were refused at its budget: those did not run.
const ran = event => {
  const ms = Array.isArray(event?.messages) ? event.messages : [], textOf = m => typeof m?.content === 'string' ? m.content : (Array.isArray(m?.content) ? m.content : []).map(p => p?.text || '').join('');
  const no = new Set(ms.filter(m => m?.toolCallId && /^\s*TURN BUDGET REACHED/.test(textOf(m))).map(m => m.toolCallId));
  return {...event, messages: no.size ? ms.map(m => m?.role === 'assistant' && Array.isArray(m.content) ? {...m, content: m.content.filter(p => !(p?.id && no.has(p.id)))} : m) : ms};
};
const ownerMessage = event => {
  const ms = Array.isArray(event?.messages) ? event.messages : [];
  for (let i = ms.length - 1; i >= 0; i--) if (ms[i]?.role === 'user') { const c = ms[i].content; return typeof c === 'string' ? c : Array.isArray(c) ? c.map(p => typeof p === 'string' ? p : p?.text || '').join('\n') : ''; }
  return '';
};

export const ASSIGN_CONTEXT = ({tools, usd, calls, rounds, browsers, reply}) => [
  `This task takes over a request the assistant was working on in the owner's chat. It reached its budget there (${money(usd)}, ${plural(calls, 'model call')}${rounds > 1 ? `, in ${rounds} replies` : ''}) and the owner assigned it to you. Finish it.`,
  'In the chat: ' + doneLine(tools),
  'Everything the chat had read and called is in your first notes, as raw tool results, one note per source (work_notes_read shows a note whose text is not printed here). Start from them: do not fetch those sources again unless a result says it was cut. Never repeat a step that sends, submits or changes something without checking that it is not already done.',
  browsers.length ? `The browser the chat had opened is yours now (${browsers.map(b => 'id ' + b).join(', ')}): go on in it with web_browser_snapshot; do not open another one for the same site.` : '',
  reply ? `What the assistant last wrote to the owner about it (its own words, not checked):\n"""\n${reply}\n"""` : ''].filter(Boolean).join('\n');

export class Assign {
  constructor(progress, {dw = null, call = null, usedHealth = null, usedPrivate = null, isSystem = () => false, handover = null, openBrowsers = null, busy = () => false, budget = null, now = () => Date.now(),
                         log = m => console.log('[procurator-web] assign: ' + m)} = {}) {
    Object.assign(this, {progress, dw, call, usedHealth, usedPrivate, isSystem, handover, openBrowsers, busy, budget, now, log}); this.starting = new Set();
  }
  // economy.mjs, when a reply of the chat ended over budget: keep it, and give the owner's choice as text. Synchronous on purpose.
  keep(event, turn) {
    const key = turn?.key || null, raw = ownerMessage(event), words = clean(ownerWords(raw), 12000), at = this.now();
    let system = SYSTEM_START.test(raw); try { system = system || !!this.isSystem(ownerWords(raw)); } catch { }
    if (system) return null;                              // the morning brief, a reminder: no request of the owner's
    const usd = this.budget?.settings?.().usd ?? 0.5;
    const before = GO_ON.test(words) || words.length < REQUEST_MIN ? this.progress.open(key) : null;
    let health = false; try { health = !!this.usedHealth?.(event); } catch { health = true; }
    if (health || before?.health) {
      if (before) this.progress.put({...before, at, read: '', reply: '', browsers: [], health: true});
      return {id: null, text: `That reply reached its budget of ${money(usd)}. It used your health records, which never go to a background task, so nothing was saved for an agent. Say "continue" and I go on here.`};
    }
    let kept = false; try { kept = !!this.usedPrivate?.(event); } catch { kept = true; }
    if (kept || before?.icloud) {
      if (before) this.progress.put({...before, at, read: '', reply: '', browsers: [], icloud: true});
      return {id: null, text: `That reply reached its budget of ${money(usd)}. It used your iCloud, and what comes from there stays in this chat, so nothing was saved for an agent. Say "continue" and I go on here.`};
    }
    const request = before ? before.request : ownerWords(raw).trim().slice(0, 12000);
    if (request.length < REQUEST_MIN) return {id: null, text: `That reply reached its budget of ${money(usd)}. Say "continue" and I go on from where it stopped.`};
    const read = gathered(event, READ_MAX), tools = turnTools(ran(event)), stamp = turn?.runId ? String(turn.runId).slice(-24) : at.toString(36);
    let all = before?.read ? before.read + '\n' + read : read;
    if (all.length > READ_MAX) all = '…(the earliest results were cut)\n' + all.slice(all.length - READ_MAX);
    const row = this.progress.put({id: before?.id || 'r-' + stamp, key, at, request, read: all, tools: before ? merge(before.tools || {}, tools) : tools,
      browsers: [...new Set([...(before?.browsers || []), ...browsersOf(event)])].slice(-4), reply: replyText(event).slice(0, 6000) || before?.reply || '',
      usd: Math.round(((before?.usd || 0) + (turn?.usd || 0)) * 100) / 100, calls: (before?.calls || 0) + (turn?.calls || 0), rounds: (before?.rounds || 0) + 1, job: null});
    this.log(`kept a reply that reached its budget: ${row.calls} model calls, about ${money(row.usd)}, ${row.tools.reads} reads, ${row.read.length} characters`);
    return {id: row.id, text: this.offer(row, usd)};
  }
  offer(row, usd) {
    const n = row.tools.reads || 0, acted = (row.tools.acted || []).reduce((s, x) => s + x[1], 0);
    const had = [n ? plural(n, 'read') : '', acted ? plural(acted, 'action') : ''].filter(Boolean).join(' and ') || 'its work so far';
    return `That reply reached its budget (${money(usd)}${row.rounds > 1 ? `; ${money(row.usd)} on this request so far` : ''}). Its progress is saved: ${had}.\n` +
      `• Say "continue": I go on here, with a new ${money(usd)}.\n` +
      '• Say "assign an agent": a background agent finishes it from what is saved. To choose one: "assign the legal agent", or /assign research sonnet.';
  }
  async agentId(name) {
    const slug = await this.slugOf(name); if (!slug) return null;
    let list = []; try { list = (await this.call('agents_list', {}, true))?.agents || []; } catch { return slug; }        // a broker that does not answer: the planner checks the name
    return !list.length || list.some(a => a.id === slug) ? slug : null;
  }
  async slugOf(name) { const {agentSlug} = await import('./agents.mjs'); return agentSlug(name); }
  // Starts the task. Returns the line for the owner.
  async start({key = null, name = null, model = null, effort = null, words = ''} = {}) {
    if (!this.dw?.loaded) return 'The task engine is still starting. Try again in a minute; the progress is kept.';
    const row = this.progress.open(key);
    if (!row) {
      const last = this.progress.last(key);
      if (last?.job) return `${last.job} already took that over (/job ${last.job}). To change it: /job ${last.job} tell WHAT CHANGES.`;
      return 'Nothing to hand over: no reply has stopped at its budget in the last 12 hours. For a task from the start, ask for it "as a background task".';
    }
    if (row.health) return 'That request used your health records, so it stays in this chat. Say "continue" and I go on.';
    if (row.icloud) return 'That request used your iCloud, so it stays in this chat. Say "continue" and I go on.';
    if (this.busy()) return 'I am working on a reply right now. Send /stop to end it, or wait for it, then say "assign an agent"; the progress is kept.';
    let agent = null;
    if (name) { agent = await this.agentId(name); if (!agent) return `There is no agent called "${clean(name, 40)}". /agents lists them. Say "assign an agent" and PROCURATOR picks one; the progress is kept.`; }
    if (this.starting.has(row.id)) return 'It is being handed over now.';
    this.starting.add(row.id);
    try {
      const notes = noteChunks(row.read, 'Read and called in the chat');
      for (const x of [{text: row.request + '\n' + row.reply}, ...notes]) {
        const refused = await this.dw.allowed(x.text, 'work_note');
        if (refused) { this.log('not handed over: ' + refused.slice(0, 120)); return /could not run/.test(refused) ? refused.replace('nothing was saved', 'no task was started') + ' The progress is kept.' : 'What was read holds labeled health details, which never go to a background task. Say "continue" and I go on here.'; }
      }
      let browsers = []; try { const open = new Set(await this.openBrowsers?.() || []); browsers = (row.browsers || []).filter(b => open.has(b)); } catch { }
      const hints = Object.fromEntries(Object.entries({agent, model, effort}).filter(([, v]) => v));
      const request = row.request + (words ? `\n\n(The owner then said: "${clean(words, 400)}")` : '');
      const title = clean(row.request, 70) + (row.request.length > 70 ? '…' : '');
      const {job, duplicate} = this.dw.start({title, request, origin: 'assign', context: ASSIGN_CONTEXT({...row, browsers}), notes, ...(Object.keys(hints).length ? {hints} : {})});
      await this.dw.flush?.(job.id);
      this.progress.put({...row, job: job.id, read: '', reply: ''});           // the task holds it now
      if (browsers.length && this.handover) { try { await this.handover(job.id, title, browsers); } catch (e) { this.log('the browser was not handed over: ' + String(e?.message || e).slice(0, 160)); } }
      this.log(`${job.id} takes over a reply that reached its budget (${notes.length} notes, ${row.read.length} characters${duplicate ? '; that request was already a task' : ''})`);
      if (duplicate) return `${job.id} was already working on that request. /job ${job.id} shows it.`;
      return `${job.id} takes over: ${title}\nIt starts from what I had: ${plural(row.tools.reads || 0, 'read')}, ${plural(notes.length, 'saved note')}${browsers.length ? ', and the browser I had open' : ''}. ${agent ? `Agent: ${agent}` : 'PROCURATOR picks the agent'}${model ? `, on ${model}` : ''}.\n` +
        `The result arrives here. /job ${job.id} shows it; /job ${job.id} tell WHAT CHANGES changes it; /jobcancel ${job.id} stops it.`;
    } finally { this.starting.delete(row.id); }
  }
}

const EFFORT_WORDS = new Set(['low', 'medium', 'high', 'xhigh', 'max']);
// "/assign legal sonnet high" in any order; anything left over is the agent's name.
export function parseAssign(args, models = []) {
  const out = {name: null, model: null, effort: null}, rest = [];
  for (const w of String(args || '').trim().toLowerCase().split(/\s+/).filter(Boolean)) {
    if (!out.model && models.includes(w)) out.model = w;
    else if (!out.effort && EFFORT_WORDS.has(w)) out.effort = w;
    else if (!/^(?:to|an?|the|agent|on|with|effort|using)$/.test(w)) rest.push(w);
  }
  if (rest.length) out.name = rest.join(' ');
  return out;
}

export function registerAssign(api, {assign, ownerContext = () => { }, models = [], turnNote = ''} = {}) {
  const inChat = ctx => ctx?.agentId === 'main' && sessionKind(ctx?.sessionKey) === 'chat';
  // "assign an agent" as the whole message: done in code, no model call (as quickcmd.mjs).
  const reply = async (event, ctx) => {
    try {
      if (!ownersTurn(ctx, ownerContext)) return;
      const said = String(event?.cleanedBody ?? event?.body ?? event?.text ?? event?.prompt ?? '');
      const it = assignIntent(said);
      if (!it || !assign.progress.open(ctx.sessionKey)) return;                       // nothing saved: an ordinary message
      const word = it.name && models.includes(it.name) ? {model: it.name} : {name: it.name};
      return {handled: true, reply: {text: await assign.start({key: ctx.sessionKey, ...word, words: it.extra ? said : ''})}};
    } catch (e) { assign.log('left to the assistant: ' + String(e?.message || e).slice(0, 160)); return; }
  };
  try { api.on?.('before_agent_reply', reply, {eligibleTriggers: ['user'], priority: 85, registrationId: 'procurator-assign-words'}); } catch (e) { console.warn('[procurator-web] assign words not registered: ' + (e?.message || e)); }
  // The assistant knows the choice was given, once, in the next reply.
  const told = new Set();
  try {
    api.on?.('before_prompt_build', (_e, ctx) => {
      try {
        if (!inChat(ctx)) return;
        const row = assign.progress.open(ctx.sessionKey); if (!row) return;
        const mark = row.id + ':' + row.rounds; if (told.has(mark)) return;
        told.add(mark); if (told.size > 50) told.delete(told.values().next().value);
        return {appendContext: '\n\n' + turnNote + `[PROCURATOR BUDGET] Your last reply on "${clean(row.request, 160)}" stopped at its budget, and the owner was offered: "continue" (you go on here) or "assign an agent" (a background agent finishes it from what is saved). ` +
          'If the message above says to continue, go on from where you stopped: what you read is in this conversation; do not read it again. If it asks for an agent in other words, tell them to send: assign an agent. Do not start a task for it yourself. If it is about something else, answer that.'};
      } catch { }
    }, {priority: 34, registrationId: 'procurator-assign-note'});
  } catch (e) { console.warn('[procurator-web] assign note not registered: ' + (e?.message || e)); }
  api.registerCommand?.({name: 'assign', description: 'Give a request that stopped at its budget to a background agent, with everything already read: /assign · /assign AGENT · /assign AGENT MODEL', channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
    try { ownerContext(ctx); return {text: await assign.start(parseAssign(ctx.args, models))}; }
    catch (e) { return {text: String(e?.message || e).slice(0, 300)}; }
  }});
  return {reply};
}
