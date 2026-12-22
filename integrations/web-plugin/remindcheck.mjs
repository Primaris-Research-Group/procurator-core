// 0.56.1 r10c (F3, Dec 5, owner box): a reminder the assistant only said it set.
//
// What went wrong: the owner asked "set a reminder for me to follow up on this later today at 7 PM". The reply said "I'll remind you
// here at 7:00 PM Eastern today, and I've set a Google Calendar notification too", but the turn called neither assistant_reminder nor
// calendar_add_reminder, so nothing would have arrived.
//
// This module:
//   1. at the end of each turn in the owner's chat (agent_end; it changes nothing on the way out, see sent.mjs), looks for a sentence
//      that says a reminder or alert was set or will come, and for a reminder or calendar tool call in that same turn;
//   2. when the claim has nothing behind it (and no matching reminder is already pending), wakes the assistant once to set it now;
//   3. when no reminder tool call follows within FALLBACK_MS (or the wake is refused), tells the owner plainly and gives the line
//      that sets it: /remind 7pm TEXT;
//   4. adds /remind (list, cancel N, WHEN TEXT): a reminder the owner sets himself, with no model involved.
import { sessionKind } from './recall.mjs';
import { zonedEpoch, localDate } from './brief.mjs';

export const FALLBACK_MS = 180_000;
export const WAKE_PREFIX = 'REMINDER NOT SET (PROCURATOR check';
export const WAKE_GAP_MS = 10 * 60_000;
const TZ = 'America/New_York';
const TOOL = /\b(assistant_reminder|calendar_add_reminder|calendar_[a-z_]*create[a-z_]*)\b/;

// Sentences that say a reminder exists or will come. Questions, offers, conditions and negations are not claims.
const CLAIMS = [
  /\bI(?:['’]ll| will| am going to|['’]m going to)\s+(?:also\s+)?(?:remind you|send you a reminder)\b/i,
  /\bI(?:['’]ll| will)\s+(?:also\s+)?(?:ping|message|text)\s+you\b.*\b(?:at \d|tomorrow|tonight|later today|this (?:evening|afternoon)|in \d+\s*(?:min|hour))/i,
  /\bI(?:['’]ve| have)\s+(?:also\s+)?(?:set|scheduled|created|added|put in)\s+(?:up\s+)?(?:a|an|the|your)?\s*(?:[\w-]+\s+){0,3}?(?:reminder|notification|alert|calendar event)s?\b/i,
  /\b(?:reminder|alert|notification)s?\s+(?:#?\d+\s+)?(?:is\s+|are\s+|has been\s+|have been\s+|was\s+|were\s+)?(?:now\s+)?(?:set|scheduled|created|added)\b/i,
  /(?:^|[^\p{L}])(?:te lo recordar[ée]|te recordar[ée]|te avisar[ée]|recordatorio (?:listo|creado|programado|configurado))(?![\p{L}])/iu,
];
const NOT_A_CLAIM = /\b(?:not|never|no reminder|couldn['’]t|could not|can['’]t|cannot|unable|failed|if you|want me to|would you like|should I|shall I|can I|could I|let me know|once you|no (?:he|pude)|no te (?:lo )?(?:recordar|avisar))\b|n['’]t\b|\?/i;

export function claimSentence(text) {
  for (const s of String(text || '').split(/(?<=[.!\n])\s+/)) {
    const t = s.trim();
    if (!t || NOT_A_CLAIM.test(t)) continue;
    if (CLAIMS.some(r => r.test(t))) return t.slice(0, 300);
  }
  return '';
}

// "7:00 PM", "7 pm", "19:00" in the claim → "19:00" (24-hour), plus "tomorrow" when it says so.
export function claimTime(sentence) {
  const s = String(sentence || '');
  const m = /\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?=\W|$)/i.exec(s) || /\b([01]?\d|2[0-3]):([0-5]\d)\b/.exec(s);
  if (!m) return null;
  let h = Number(m[1]); const mi = Number(m[2] || 0), ap = (m[3] || '').toLowerCase().replace(/\./g, '');
  if (ap) { if (h < 1 || h > 12) return null; h = h % 12 + (ap === 'pm' ? 12 : 0); }
  if (h > 23 || mi > 59) return null;
  return { hm: String(h).padStart(2, '0') + ':' + String(mi).padStart(2, '0'), tomorrow: /\btomorrow\b|\bmañana\b/i.test(s) };
}
const words12 = hm => { const [h, m] = hm.split(':').map(Number); return `${h % 12 || 12}${m ? ':' + String(m).padStart(2, '0') : ''}${h < 12 ? 'am' : 'pm'}`; };

// The turn's tool calls (names and arguments, so a call made through tool search's dispatcher counts) and its last reply.
const partsOf = m => Array.isArray(m?.content) ? m.content : [];
const isResult = p => p && /^(tool_result|toolResult|function_call_output)$/.test(p.type);
const textOf = m => typeof m?.content === 'string' ? m.content : partsOf(m).filter(p => p && p.type === 'text').map(p => p.text || '').join('\n');
export function turnFacts(event) {
  const ms = Array.isArray(event?.messages) ? event.messages : [];
  let start = -1;
  for (let i = ms.length - 1; i >= 0; i--) { const m = ms[i]; if (m?.role === 'user' && !(partsOf(m).length && partsOf(m).every(isResult))) { start = i; break; } }
  const owner = start >= 0 ? textOf(ms[start]).trim() : '';
  let reply = '', calls = '';
  for (const m of ms.slice(start + 1)) {
    if (m?.role !== 'assistant') continue;
    const t = textOf(m).trim(); if (t) reply = t;
    for (const p of partsOf(m)) if (p && /^(toolCall|tool_use|function_call)$/.test(p.type)) calls += ' ' + (p.name || p.toolName || '') + ' ' + JSON.stringify(p.input ?? p.arguments ?? p.args ?? '');
    if (Array.isArray(m.toolCalls)) for (const c of m.toolCalls) calls += ' ' + (c?.name || c?.function?.name || '') + ' ' + JSON.stringify(c?.arguments ?? c?.function?.arguments ?? c?.input ?? '');
  }
  return { owner, reply, called: TOOL.test(calls) };
}

// 0.58.7: the same arguments in Spanish: "en 20 min TEXTO", "mañana 9am TEXTO", "hoy 19:30 TEXTO", "lista", "cancelar 3".
// Only the leading words that set the time are read; the reminder's own text is never changed.
export function remindWordsEs(s) {
  if (/^(?:lista|listar|ver)$/i.test(s)) return 'list';
  let m = /^(?:cancelar|cancela|borrar|quitar)\s+#?(\d{1,6})$/i.exec(s);
  if (m) return 'cancel ' + m[1];
  m = /^(?:en|dentro de)\s+(\d{1,4})\s*(m|min|mins|minutos?|h|hrs?|horas?)\s+(.+)$/i.exec(s);
  if (m) return 'in ' + m[1] + (/^h/i.test(m[2]) ? 'h' : 'm') + ' ' + m[3];
  m = /^(hoy|ma[ñn]ana|pasado ma[ñn]ana)?\s*(?:a las?\s+)?(\d{1,2}(?::\d{2})?)\s*(am|pm|a\.\s?m\.|p\.\s?m\.|de la (?:ma[ñn]ana|tarde|noche))?(?=\s)\s+(.+)$/i.exec(s);
  if (m && (m[1] || /^(?:a las?\s)/i.test(s) || /de la /i.test(m[3] || ''))) {
    const day = !m[1] ? '' : /^hoy$/i.test(m[1]) ? 'today ' : /^pasado/i.test(m[1]) ? '' : 'tomorrow ';
    if (m[1] && /^pasado/i.test(m[1])) return s;                       // "pasado mañana": not read; the usage line answers
    const ap = !m[3] ? '' : /^a|ma[ñn]ana/i.test(m[3].replace(/^de la /i, '')) ? 'am' : 'pm';
    return day + m[2] + ap + ' ' + m[4];
  }
  return s;
}

// /remind arguments → {action:'list'} | {action:'cancel', id} | {action:'add', at:'YYYY-MM-DD HH:MM' or RFC3339, text, rolled}.
export function parseRemind(args, now = Date.now()) {
  const s = remindWordsEs(String(args ?? '').trim().replace(/\s+/g, ' '));
  if (!s || /^list$/i.test(s)) return { action: 'list' };
  let m = /^cancel\s+#?(\d{1,6})$/i.exec(s);
  if (m) return { action: 'cancel', id: Number(m[1]) };
  m = /^in\s+(\d{1,4})\s*(m|mins?|minutes?|h|hrs?|hours?)\s+(.+)$/i.exec(s);
  if (m) {
    const ms = Number(m[1]) * (/^h/i.test(m[2]) ? 3600000 : 60000);
    return { action: 'add', at: new Date(now + ms).toISOString().replace(/\.\d{3}Z$/, 'Z'), text: m[3].trim() };
  }
  m = /^(?:(today|tomorrow|\d{4}-\d{2}-\d{2})\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?(?=\s)\s+(.+)$/i.exec(s);
  if (!m || (!m[3] && !m[4])) throw new Error('Use /remind 7pm TEXT, /remind tomorrow 9:30am TEXT, /remind 2026-12-08 14:00 TEXT, /remind in 30m TEXT, /remind list or /remind cancel N.');
  let h = Number(m[2]); const mi = Number(m[3] || 0), ap = (m[4] || '').toLowerCase().replace(/\./g, '');
  if (ap) { if (h < 1 || h > 12) throw new Error('With am/pm the hour is 1 to 12.'); h = h % 12 + (ap === 'pm' ? 12 : 0); }
  if (h > 23 || mi > 59) throw new Error('That is not a time of day.');
  const hm = String(h).padStart(2, '0') + ':' + String(mi).padStart(2, '0');
  const today = localDate(now), day = (m[1] || '').toLowerCase();
  let date = /^\d{4}/.test(day) ? day : day === 'tomorrow' ? localDate(now + 86400000) : today, rolled = false;
  if (!day && zonedEpoch(date, hm) <= now + 60000) { date = localDate(zonedEpoch(today, '12:00') + 86400000); rolled = true; }   // "7am" at night: tomorrow
  return { action: 'add', at: date + ' ' + hm, text: m[5].trim(), rolled };
}

export const wakeText = sentence => `${WAKE_PREFIX}, not a message the owner typed): your last reply told the owner "${sentence.replace(/"/g, "'")}", ` +
  'but that turn made no assistant_reminder or calendar_add_reminder call, so nothing will arrive. Do it now: call assistant_reminder (action add, ' +
  'the time the owner asked for, Eastern; find it with tool search if it is not loaded) and, only if you promised a phone or calendar alert, ' +
  'calendar_add_reminder. Then tell the owner in one line what was set: the reminder number and its time. If it cannot be set, say so plainly in one line.';
export const fallbackText = sentence => {
  const t = claimTime(sentence);
  return 'Heads-up: an earlier reply said a reminder was set' + (t ? ` for ${words12(t.hm)}${t.tomorrow ? ' tomorrow' : ''}` : '') + ', but none was, so nothing will arrive. ' +
    `To set it yourself, send /remind ${t ? (t.tomorrow ? 'tomorrow ' : '') + words12(t.hm) : '7pm'} followed by what it is about.`;
};

// A pending reminder that already answers the claim: at the time it names, or (no time named) one set in the last two hours.
function alreadyPending(reminders, sentence, since, now) {
  let list = [];
  try { list = reminders?.list?.() || []; } catch { return false; }
  const t = claimTime(sentence);
  return list.some(r => {
    if (!t) return Date.parse(r.created || 0) >= now - 2 * 3600000;
    const hm = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date(r.at));
    return hm === t.hm || Date.parse(r.created || 0) >= since;
  });
}

export function registerRemindCheck(api, { reminders, brief = null, wake, notify, ownerContext = () => { }, now = Date.now,
  setTimer = (f, ms) => setTimeout(f, ms), fallbackMs = FALLBACK_MS } = {}) {
  const KEY = Symbol.for('procurator.remindcheck');
  const st = globalThis[KEY] || (globalThis[KEY] = { pending: new Map() });
  const settle = () => st.pending.clear();
  const tell = async (sentence, key) => { st.pending.delete(key); try { await notify?.(fallbackText(sentence), 'procurator-remindcheck:' + key); } catch { } };
  const check = async key => {
    const p = st.pending.get(key); if (!p) return;
    if (alreadyPending(reminders, p.sentence, p.at, now())) { st.pending.delete(key); return; }
    await tell(p.sentence, key);
  };

  try {
    api.on?.('agent_end', (event, ctx) => {
      try {
        if ((ctx?.agentId && ctx.agentId !== 'main') || sessionKind(ctx?.sessionKey) !== 'chat' || event?.success === false) return;
        const { owner, reply, called } = turnFacts(event);
        if (called) { settle(); return; }
        const sentence = claimSentence(reply);
        if (!sentence) return;
        const at = now();
        if (alreadyPending(reminders, sentence, at - 120000, at)) return;
        const key = String(at);
        st.pending.set(key, { sentence, at });
        // The wake's own reply claimed it again with nothing behind it (or a wake went out in the last 10 minutes): no second wake,
        // the owner is told. The gateway may put a time stamp in front of a woken message, so the marker is looked for anywhere.
        if (owner.includes(WAKE_PREFIX) || at - (st.lastWake || 0) < WAKE_GAP_MS) { void tell(sentence, key); return; }
        st.lastWake = at;
        void Promise.resolve().then(() => wake?.(wakeText(sentence), 'procurator-remindcheck:' + key, 'procurator-reminder-check')).then(status => {
          if (status !== 'accepted') return tell(sentence, key);
          const t = setTimer(() => { void check(key); }, fallbackMs); t?.unref?.();
        }, () => tell(sentence, key));
      } catch { }
    }, { registrationId: 'procurator-reminder-check' });
  } catch (e) { console.warn('[procurator-web] reminder check not registered: ' + (e?.message || e)); }

  try {
    api.registerCommand?.({ name: 'remind', description: 'A reminder you set yourself: /remind 7pm TEXT · /remind tomorrow 9:30am TEXT · /remind in 30m TEXT · /remind list · /remind cancel N',
      channels: ['telegram'], requireAuth: true, acceptsArgs: true,
      async handler(ctx) {
        try {
          ownerContext(ctx);
          try { brief?.remember?.(ctx); } catch { }
          const a = parseRemind(ctx.args, now());
          if (a.action === 'list') {
            const l = reminders.list();
            return { text: l.length ? 'Reminders:\n' + l.slice(0, 20).map(r => `#${r.id} · ${r.at_local} · ${r.text}`).join('\n') + '\nCancel one: /remind cancel N' : 'No reminders are set. Set one: /remind 7pm TEXT' };
          }
          if (a.action === 'cancel') { const r = reminders.cancel(a.id); return { text: `Cancelled reminder #${r.cancelled.id} (${r.cancelled.at_local}).` }; }
          const r = reminders.add({ text: a.text, at: a.at });
          settle();
          if (!r.added) return { text: `Reminder #${r.already.id} is already set for ${r.already.at_local}.` };
          return { text: `Reminder #${r.reminder.id} set for ${r.reminder.at_local}${a.rolled ? ' (that time has passed today)' : ''}: "${r.reminder.text}". I'll message you here then.` };
        } catch (e) { return { text: String(e?.message || e).slice(0, 300) }; }
      } });
  } catch (e) { console.warn('[procurator-web] command /remind not registered: ' + (e?.message || e)); }
  return { pending: st.pending, check };
}
