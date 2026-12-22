// 0.51.7 (token economy): a few exact short messages are answered in code, with no model call.
//
// Measured Nov 24: "close the browser" took one chat turn of about 250,000 input tokens on GPT-6.1 Terra, because every model call
// of a reply re-sends the whole conversation and the reply needed several calls (find the tool, then call it, then answer). When
// the WHOLE message is one of the phrases below, PROCURATOR does it itself through the same broker action the tool uses and answers
// in one line: no tokens. Anything else, any doubt (two browsers open and "the browser" could be either) or any error goes to the
// assistant exactly as before. /quick off turns this off.
//
//   close the browser / close my browser / close browser        the one open browser (two or more: the assistant asks which)
//   close all browsers / close the browsers / close both browsers   every open browser
//   what's running / what is running / what are you working on      background tasks and open browsers
//
// Hook: before_agent_reply (OpenClaw: "short-circuit the model turn with a synthetic reply"), user messages only, the owner's own
// conversation only. On a gateway without that hook nothing changes.
import fs from 'node:fs';
import path from 'node:path';
import {sessionKind} from './recall.mjs';

const POLITE = /\b(please|pls|plz|thanks|thank you|thx|now|for me|procurator|hey|hi|ok|okay|can you|could you|would you|go ahead and|just)\b/g;
export function quickIntent(text) {
  const raw = String(text ?? '');
  if (!raw || raw.length > 80 || raw.includes('\n')) return null;
  const t = raw.toLowerCase().replace(/[’`]/g, "'").replace(/[^a-z' ]+/g, ' ').replace(POLITE, ' ').replace(/\s+/g, ' ').trim();
  if (!t || t.length > 40) return quickIntentEs(raw);
  if (/^(close|shut|shut down|quit|exit|end) (all|all the|all my|all of the|every|both|both the|both my|the|my) browsers( windows| sessions)?$/.test(t) ||
      /^(close|shut|shut down|quit|exit|end) browsers$/.test(t)) return {kind: 'close', all: true};
  if (/^(close|shut|shut down|quit|exit|end)( the| my| that| this| your)? browser( window| session)?$/.test(t)) return {kind: 'close', all: false};
  if (/^(what's|whats|what is|what are you) (running|working on|doing)$/.test(t)) return {kind: 'status'};
  return quickIntentEs(raw);
}
// 0.58.7: the same three requests in Spanish ("cierra el navegador", "cierra todos los navegadores", "qué está corriendo").
const POLITE_ES = /\b(por favor|porfa|gracias|ahora|ya|procurator|hola|oye|ok|vale|puedes|podrias|podria|puede|me)\b/g;
export function quickIntentEs(text) {
  const raw = String(text ?? '');
  if (!raw || raw.length > 80 || raw.includes('\n')) return null;
  const t = raw.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z ]+/g, ' ').replace(POLITE_ES, ' ').replace(/\s+/g, ' ').trim();
  if (!t || t.length > 45) return null;
  const CLOSE = '(?:cierra|cierre|cerrar|cierren|termina|terminar|apaga|apagar)';
  if (new RegExp('^' + CLOSE + ' (?:todos |todas )?(?:los |las |mis )?(?:navegadores|ventanas del navegador|sesiones del navegador)$').test(t) ||
      new RegExp('^' + CLOSE + ' (?:los dos|ambos) navegadores$').test(t)) return {kind: 'close', all: true};
  if (new RegExp('^' + CLOSE + ' (?:el |mi |ese |este |tu |la )?(?:navegador|ventana del navegador|sesion del navegador)$').test(t)) return {kind: 'close', all: false};
  if (/^que (?:esta|estas|hay) (?:corriendo|ejecutando|ejecutandose|en marcha|haciendo|trabajando|en curso)$/.test(t) || /^en que (?:estas|esta) (?:trabajando)?$/.test(t)) return {kind: 'status'};
  return null;
}

const host = u => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return ''; } };
const label = s => [s.site_login || host(s.url) || 'a page', s.lane === 'home' ? 'home computer' : 'cloud'].join(', ');

export async function closeBrowsers(call, all) {
  const st = await call('status', {});
  const all_ = (st?.sessions || []).filter(Boolean), open = all_.filter(s => s.status === 'open');
  if (all_.length > open.length) return null;                   // one still starting or unconfirmed: the assistant handles it
  if (!open.length) return 'No browser is open.';
  if (!all && open.length > 1) return null;                     // which one? the assistant asks
  const done = [];
  for (const s of open) { await call('close', {id: s.id}); done.push(label(s)); }
  return done.length === 1 ? `Closed the browser (${done[0]}).` : `Closed ${done.length} browsers: ${done.join('; ')}.`;
}

export async function whatsRunning(call, dw) {
  let lines = [];
  try { lines = dw?.contextLines?.() || []; } catch { }
  let open = [];
  try { open = ((await call('status', {}))?.sessions || []).filter(s => s && s.status === 'open'); } catch { }
  const out = [];
  out.push(lines.length ? 'Background tasks:\n' + lines.map(l => '• ' + l).join('\n') : 'No background tasks running or finished in the last 12 hours.');
  out.push(open.length ? 'Open browsers:\n' + open.map(s => '• ' + label(s) + (s.lane !== 'home' && s.browser_time?.closes ? ` (closes ${s.browser_time.closes})` : '')).join('\n') : 'No browser is open.');
  out.push('Details: /jobs');
  return out.join('\n\n');
}

export class QuickSwitch {
  constructor(dir) { this.file = path.join(dir, 'quick-commands.json'); }
  on() { try { return JSON.parse(fs.readFileSync(this.file, 'utf8')).on !== false; } catch { return true; } }
  set(on) { fs.mkdirSync(path.dirname(this.file), {recursive: true, mode: 0o700}); fs.writeFileSync(this.file, JSON.stringify({on: !!on}) + '\n', {mode: 0o600}); }
}

// The owner's own conversation: the main agent's chat session, a user message, and the owner as sender when the gateway says who
// sent it. A sender the gateway names who is not the owner is never answered here.
function ownersTurn(ctx, ownerContext) {
  if (!ctx || ctx.agentId !== 'main' || sessionKind(ctx.sessionKey) !== 'chat') return false;
  const named = ctx.senderId != null || ctx.channel != null || ctx.isAuthorizedSender != null;
  if (!named) return ctx.sessionKey === 'agent:main:main';
  try { ownerContext(ctx); return true; } catch { return false; }
}

export function registerQuick(api, {call, ownerContext, dw = null, dir, log = m => console.log('[procurator-web] ' + m)}) {
  const sw = new QuickSwitch(dir);
  const handler = async (event, ctx) => {
    try {
      if (!sw.on() || !ownersTurn(ctx, ownerContext)) return;
      const intent = quickIntent(event?.cleanedBody ?? event?.body ?? event?.text ?? event?.prompt);
      if (!intent) return;
      const text = intent.kind === 'close' ? await closeBrowsers(call, intent.all) : await whatsRunning(call, dw);
      if (text == null) return;
      log('quick command answered without a model call: ' + intent.kind + (intent.all ? ' all' : ''));
      return {handled: true, reply: {text}};
    } catch (e) {
      log('quick command left to the assistant: ' + String(e?.message || e).slice(0, 120));
      return;
    }
  };
  try { api.on?.('before_agent_reply', handler, {eligibleTriggers: ['user'], priority: 90, registrationId: 'procurator-quick-commands'}); }
  catch (e) { console.warn('[procurator-web] quick commands not registered: ' + (e?.message || e)); }
  api.registerCommand?.({name: 'quick', description: 'Short messages answered without the AI (close the browser, close all browsers, what\'s running): /quick, /quick on, /quick off',
    channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
      try {
        ownerContext(ctx);
        const a = String(ctx.args || '').trim().toLowerCase();
        if (a === 'on' || a === 'off') sw.set(a === 'on');
        else if (a) return {text: 'Use /quick, /quick on or /quick off.'};
        return {text: `Quick commands are ${sw.on() ? 'ON' : 'OFF'}. When a whole message is one of these, PROCURATOR does it without the AI (no tokens):\n` +
          '• close the browser (one open browser; with two or more the assistant asks which)\n• close all browsers\n• what\'s running\n' +
          'Anything else goes to the assistant as usual.'};
      } catch (e) { return {text: String(e?.message || e)}; }
    }});
  return {handler, sw};
}
