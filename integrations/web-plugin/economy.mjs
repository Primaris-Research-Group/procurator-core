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
//     from the gateway's llm_output hook: model calls and their cost (reported, or estimated from list prices as usage.mjs does).
//     - SOFT limit (default 12 calls, or half the money limit): every tool of this plugin refuses, except handing work on
//       (work_start, work_status) and sending a card (web_task_review), and says to end the turn with what is done. A turn that
//       loops on tools cannot loop on.
//     - HARD limit (default 24 calls or $0.60): the run is stopped (chat.abort) and the owner gets one line saying so and how to go
//       on. Nothing that was done is undone; the broker's journal keeps every press, so nothing is pressed twice.
//     /budget shows and sets it: /budget turn 12 24 · /budget usd 0.6 · /budget off · /budget on.
//  2. ACTIVITY LOG IN CODE. When a chat turn that acted (a browser task, a card, a sign-in, mail, a call, calendar, a background
//     task) ends, its record is written here from the turn itself: what the owner asked, the tools used, references found in their
//     arguments, and the final reply. The model is told not to spend a call on activity_report (activity.mjs).
import fs from 'node:fs';
import path from 'node:path';
import {sessionKind} from './recall.mjs';
import {readUsage, estimateCost, turnCalls} from './usage.mjs';

export const DEFAULTS = Object.freeze({on: true, soft: 12, hard: 24, usd: 0.6});
// Tools a turn over its soft limit may still use: handing the rest of the work on is cheaper than doing it here.
export const EXEMPT = new Set(['work_start', 'work_status', 'web_task_review']);
const STALE_MS = 35 * 60000;

function clean(s) {
  const o = {};
  if (typeof s?.on === 'boolean') o.on = s.on;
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
    const s = {...DEFAULTS, ...clean(saved)};
    if (s.hard <= s.soft) s.hard = s.soft + 1;
    return s;
  }
  set(patch) {
    const next = {...this.settings(), ...clean(patch)};
    if (next.hard <= next.soft) next.hard = next.soft + 1;
    this.mem = next;
    if (this.file) { const tmp = this.file + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(next)); fs.renameSync(tmp, this.file); }
    return next;
  }
  turn(key) {
    let t = this.turns.get(key);
    if (!t || this.now() - t.at > STALE_MS) { t = {calls: 0, usd: 0, at: this.now(), runId: null, stopped: false}; this.turns.set(key, t); if (this.turns.size > 200) this.turns.delete(this.turns.keys().next().value); }
    return t;
  }
  begin(key) { if (key) this.turn(key); }
  add(key, usage, model, runId = null) {
    if (!key) return null;
    const t = this.turn(key), u = readUsage(usage);
    t.calls++; if (runId) t.runId = runId;
    if (u) t.usd += u.cost > 0 ? u.cost : estimateCost(u, model);
    return t;
  }
  end(key) { this.turns.delete(key); }
  // 'hard', 'soft' or null for this turn now.
  state(key) {
    const s = this.settings(), t = this.turns.get(key);
    if (!s.on || !t || this.now() - t.at > STALE_MS) return null;
    if (t.calls >= s.hard || t.usd >= s.usd) return 'hard';
    if (t.calls >= s.soft || t.usd >= s.usd / 2) return 'soft';
    return null;
  }
  get(key) { return this.turns.get(key) || null; }
}

const money = v => '$' + (Number(v) || 0).toFixed(2);
export const SOFT_TEXT = (t, s) => `TURN BUDGET REACHED: this reply has used ${t.calls} model calls (about ${money(t.usd)}); the limit is ${s.soft} calls or ${money(s.usd / 2)} before stopping. ` +
  'This tool did NOT run, and no other tool will in this turn (except work_start to hand the rest to a background task, and web_task_review to send a card). ' +
  'End the turn now: write the owner a short reply with what is done and what is left, in one or two lines. A browser task you were stepping is carried on by the routine-step worker (reply "continue" to go on); do not apologize at length.';
export const STOP_TEXT = (t, s) => `I stopped that reply after ${t.calls} model calls (about ${money(t.usd)}), the most one reply may use (${s.hard} calls or ${money(s.usd)}; /budget). ` +
  'What was already done stays done, and nothing will be pressed twice. Say "continue" to go on, or /budget turn 12 40 to allow longer replies.';

// Wraps registerTool: in the owner's chat, a turn over its soft limit gets a refusal instead of the tool.
export function withTurnBudget(api, budget) {
  const decorate = (tool, ctx) => {
    if (!tool || typeof tool !== 'object' || typeof tool.execute !== 'function' || EXEMPT.has(tool.name)) return tool;
    if (sessionKind(ctx?.sessionKey) !== 'chat') return tool;
    const run = tool.execute.bind(tool);
    return {...tool, async execute(...args) {
      const st = budget.state(ctx.sessionKey);
      if (st) { const t = budget.get(ctx.sessionKey); budget.refused = (budget.refused || 0) + 1; return {content: [{type: 'text', text: SOFT_TEXT(t, budget.settings())}], isError: true}; }
      return run(...args);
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

export function registerEconomy(api, {budget, call, gateway = null, notify = null, ownerContext = () => { }} = {}) {
  const on = (name, fn, id) => { try { api.on?.(name, fn, {registrationId: id}); } catch { } };
  on('before_prompt_build', (_e, ctx) => { try { if (ctx?.agentId === 'main' && sessionKind(ctx.sessionKey) === 'chat') budget.begin(ctx.sessionKey); } catch { } }, 'procurator-economy-begin');
  on('llm_output', async (event, ctx) => {
    try {
      const key = ctx?.sessionKey ?? event?.sessionKey;
      if ((ctx?.agentId ?? 'main') !== 'main' || sessionKind(key) !== 'chat') return;
      const t = budget.add(key, event?.usage ?? event?.lastAssistant?.usage ?? event?.message?.usage, event?.model ?? event?.lastAssistant?.model, event?.runId ?? ctx?.runId);
      if (!t || t.stopped || budget.state(key) !== 'hard') return;
      t.stopped = true; budget.stopped++;
      console.log(`[procurator-web] turn budget: stopping a chat turn at ${t.calls} model calls (about $${t.usd.toFixed(2)})`);
      const stop = (async () => {
        if (gateway) { try { await gateway('chat.abort', {sessionKey: key, ...(t.runId ? {runId: t.runId} : {})}, 20000); } catch { } }
        if (notify) { try { await notify(STOP_TEXT(t, budget.settings()), 'turn-budget-stop:' + (t.runId || key) + ':' + t.calls); } catch { } }
      })();
      budget.pending = stop;   // tests wait on it; the gateway's hook does not
    } catch { }
  }, 'procurator-economy-meter');
  on('agent_end', async (event, ctx) => {
    const key = ctx?.sessionKey;
    try {
      if (ctx?.agentId !== 'main' || sessionKind(key) !== 'chat') return;
      const rec = turnRecord(event, event?.runId ?? ctx?.runId ?? '');
      if (rec && call) await call('activity_report', rec).catch(() => { });
    } catch { } finally { if (ctx?.agentId === 'main' && sessionKind(key) === 'chat') budget.end(key); }
  }, 'procurator-economy-turn-end');
  api.registerCommand({name: 'budget', description: 'Limits on one reply of your chat: /budget · /budget turn SOFT HARD · /budget usd AMOUNT · /budget on|off', channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
    try {
      ownerContext(ctx);
      const a = String(ctx.args || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
      let s = budget.settings();
      if (a[0] === 'on' || a[0] === 'off') s = budget.set({on: a[0] === 'on'});
      else if (a[0] === 'turn' && a.length >= 2) {
        const soft = Number(a[1]), hard = a[2] !== undefined ? Number(a[2]) : Math.max(Number(a[1]) * 2, s.hard);
        if (!Number.isInteger(soft) || !Number.isInteger(hard) || soft < 2 || hard > 200) return {text: 'Use /budget turn SOFT HARD, for example /budget turn 12 24 (2 to 200 model calls).'};
        s = budget.set({soft, hard});
      } else if (a[0] === 'usd' && a.length === 2) {
        const v = Number(a[1].replace('$', ''));
        if (!(v >= 0.05 && v <= 20)) return {text: 'Use /budget usd AMOUNT, for example /budget usd 0.6 ($0.05 to $20).'};
        s = budget.set({usd: v});
      } else if (a.length) return {text: 'Use /budget, /budget turn 12 24, /budget usd 0.6, /budget on or /budget off.'};
      return {text: `Limits on one reply of your chat: ${s.on ? 'ON' : 'OFF'}.\n` +
        `• After ${s.soft} model calls (or ${money(s.usd / 2)}) its tools stop and it answers with what is done.\n` +
        `• At ${s.hard} model calls (or ${money(s.usd)}) the reply is stopped and you get one line saying so.\n` +
        `Since the last restart: ${budget.stopped} repl${budget.stopped === 1 ? 'y' : 'ies'} stopped, ${budget.refused || 0} tool call${budget.refused === 1 ? '' : 's'} refused.\n` +
        'Change: /budget turn 12 24 · /budget usd 0.6 · /budget off'};
    } catch (e) { return {text: String(e?.message || e)}; }
  }});
}
