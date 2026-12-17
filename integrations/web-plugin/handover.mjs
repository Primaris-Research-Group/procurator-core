// 0.57.2: Handover, plugin side (broker: integrations/web/handover.py; the apps' tools: connector_http.py).
//
// /handover hands a task, a matter's research or a day of chat research to the owner's own AI apps (Claude, ChatGPT, Codex). A
// running task stops between work sessions (DeepWork.handoffPause), unless "keep" is said. The owner gets one prompt to paste
// and links that open Claude or ChatGPT with it filled in. What the apps bring back is outside work; /handover back continues
// the task here with it (fenced as data), or starts a follow-up task when the task had finished.
export const APPS = ['claude', 'chatgpt', 'codex'];
const APP_NAME = {claude: 'Claude', chatgpt: 'ChatGPT', codex: 'Codex'};
export const PACK_ID = /^(?:T-?\d{1,6}|matter:[a-z0-9][a-z0-9-]{1,39}|chat:\d{4}-\d{2}-\d{2})$/i;
export const packId = v => { const s = String(v || '').trim(); if (!PACK_ID.test(s)) return null; return /^t-?\d/i.test(s) ? 'T-' + s.replace(/^t-?/i, '') : s.toLowerCase(); };

// Links that open a new chat with the prompt filled in. Both apps accept a q= parameter on their new-chat address (checked by the
// owner at the live gate; if one stops working, the prompt is still there to copy).
export function openLinks(prompt) {
  const q = encodeURIComponent(prompt);
  return {claude: `https://claude.ai/new?q=${q}`, chatgpt: `https://chatgpt.com/?q=${q}`};
}

export function parseCommand(text) {
  const a = String(text || '').trim().replace(/\s+/g, ' ');
  if (!a || a === 'status') return {verb: 'status'};
  let m;
  if ((m = /^(on|off)$/i.exec(a))) return {verb: 'set', args: {on: m[1].toLowerCase() === 'on'}};
  if (/^share handoff$/i.test(a)) return {verb: 'set', args: {share: 'handoff'}};
  if (/^share all$/i.test(a)) throw new Error('Letting apps see all your research is set on the dashboard with your passkey (Settings, Handover).');
  if ((m = /^(end|back|export|show|brief) (\S+)$/i.exec(a))) { const id = packId(m[2]); if (!id) throw new Error('Name a task (T-12), matter:NAME or chat:YYYY-MM-DD.'); return {verb: m[1].toLowerCase(), id}; }
  // 0.58.0: prepare a task that stopped as heavy research for the owner's own app (heavy.mjs): /handover prep T-12 [app] [more: WORDS].
  if ((m = /^prep (\S+)(?: (claude|chatgpt|codex))?(?: more:?\s*([\s\S]{3,600}))?$/i.exec(a))) {
    const id = packId(m[1]); if (!id || !id.startsWith('T-')) throw new Error('Name the task: /handover prep T-12 [chatgpt|claude|codex] [more: what to look for].');
    return {verb: 'prep', id, app: m[2] ? m[2].toLowerCase() : null, hint: (m[3] || '').trim()};
  }
  // 0.57.10: the pack as a file in this chat (one Markdown file by default, or the zip), to share into ChatGPT or Claude on the phone.
  if ((m = /^send (\S+)(?: (md|markdown|file|zip))?$/i.exec(a))) { const id = packId(m[1]); if (!id) throw new Error('Name the pack: /handover send T-12 [zip].'); return {verb: 'send', id, format: (m[2] || 'md').toLowerCase() === 'zip' ? 'zip' : 'md'}; }
  if ((m = /^return (\S+) ([\s\S]{10,60000})$/i.exec(a))) { const id = packId(m[1]); if (!id) throw new Error('Name the pack: /handover return T-12 TEXT.'); return {verb: 'return', id, text: m[2]}; }
  if ((m = /^matter ([a-z0-9][a-z0-9-]{1,39})((?: (?:claude|chatgpt|codex))*)$/i.exec(a))) return {verb: 'handoff', id: 'matter:' + m[1].toLowerCase(), apps: appsOf(m[2])};
  if ((m = /^chat (\d{4}-\d{2}-\d{2}|today|yesterday)((?: (?:claude|chatgpt|codex))*)$/i.exec(a))) return {verb: 'handoff', id: 'chat:' + dayOf(m[1]), apps: appsOf(m[2])};
  if ((m = /^(T-?\d{1,6}|matter:\S+|chat:\S+)((?: (?:claude|chatgpt|codex|keep))*)$/i.exec(a))) {
    const id = packId(m[1]); if (!id) throw new Error('Name a task (T-12), matter:NAME or chat:YYYY-MM-DD.');
    return {verb: 'handoff', id, apps: appsOf(m[2]), keep: /\bkeep\b/i.test(m[2] || '')};
  }
  throw new Error('Use: /handover T-12 [claude|chatgpt|codex] [keep] · /handover matter NAME · /handover chat DATE · /handover back ID · /handover return ID TEXT · ' +
    '/handover prep T-12 [app] · /handover send ID [zip] · /handover brief ID · /handover export ID · /handover end ID · /handover on|off · /handover');
}
const appsOf = s => [...new Set(String(s || '').toLowerCase().split(/\s+/).filter(x => APPS.includes(x)))].map(x => APP_NAME[x]);
function dayOf(v, now = Date.now()) {
  const f = t => new Intl.DateTimeFormat('en-CA', {timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit'}).format(new Date(t));
  return v === 'today' ? f(now) : v === 'yesterday' ? f(now - 86400000) : v;
}

export function statusText(s, dashboard = '') {
  const st = s.settings || {};
  const hs = (s.handoffs || []).map(h => `- ${h.id}: ${h.state || 'open'}, open until ${String(h.expires).slice(0, 10)}${h.opened?.length ? ' · opened by ' + h.opened.map(o => o.app).join(', ') : ' · not opened yet'}`);
  return [`Handover: ${st.on ? 'ON' : 'OFF'}. Apps see ${st.share === 'all' ? 'all your research (open matters)' : 'only what you hand off'}. A running task ${st.pause_running ? 'pauses' : 'keeps running'} when handed off; handoffs stay open ${st.days} days.`,
    ...(hs.length ? ['Handed off:', ...hs] : ['Nothing handed off.']),
    'Hand off: /handover T-12 · /handover matter NAME · /handover chat today. Bring back: /handover back ID. Settings: dashboard, Settings, Handover' + (dashboard ? ' (' + dashboard + ')' : '') + '.'].join('\n');
}

export function handoffText(r, {paused = null, dashboard = ''} = {}) {
  const c = r.counts || {};
  const links = openLinks(r.prompt);
  return [`${r.id} handed off: ${c.findings || 0} findings, ${c.trail || 0} searches and pages, ${c.sources || 0} sources${r.tasks?.length > 1 ? ', ' + r.tasks.length + ' tasks' : ''}.` +
    (paused ? ` It ${paused.at === 'now' ? 'is paused' : 'pauses at its next session boundary'}; /handover back ${r.id} continues it here.` : ''),
    'Paste this in Claude, ChatGPT or Codex (the PROCURATOR connector must be connected there):', r.prompt,
    `Open in Claude: ${links.claude}`, `Open in ChatGPT: ${links.chatgpt}`,
    `As a file in this chat, to share into an app on your phone: /handover send ${r.id}`,
    `For Codex or Claude Code in a repo: the files are on the dashboard${dashboard ? ' (' + dashboard + '/handover/' + encodeURIComponent(r.id) + ')' : ''} (Download).`].join('\n');
}

// 0.57.10: the reply under the file /handover send posted (the file itself arrives just before it, from the broker).
export function sentText(r) {
  const kb = Math.max(1, Math.round((r.bytes || 0) / 1024));
  const n = r.counts?.outside || 0;
  return [`Sent ${r.sent} as ${r.file} (${kb} KB)${n ? ', with ' + n + ' piece' + (n === 1 ? '' : 's') + ' of outside work' : ''}.`,
    'On your phone: tap the file, then Share, then ChatGPT or Claude, and ask your question with it. Everything in it is data from PROCURATOR; outside work is not checked by PROCURATOR.',
    r.format === 'zip' ? 'A chat app may not open a zip: /handover send ' + r.sent + ' sends one Markdown file.' : 'With the page text PROCURATOR kept: /handover send ' + r.sent + ' zip.',
    'The file now sits in this Telegram chat as well.'].join('\n');
}

export function registerHandover(api, {call, ownerContext, dw, dashboard = () => ''} = {}) {
  const loaded = async () => { if (dw && !dw.loaded) await dw.load(); };
  // Bring a pack's outside work back into PROCURATOR: a handed-off task continues; a finished task or a matter starts a follow-up.
  async function back(id) {
    await loaded();
    // 0.58.0: a task prepared for the owner's app is finished here by one mid-tier session (the check and the summary), not continued in full.
    if (id.startsWith('T-') && dw.heavy?.isPrepared(dw.get(id))) { const line = await dw.heavy.finishStart(id); if (line) return line; }
    const o = await call('handover_outside', {id, take: true}, true);
    const n = (o.items || []).length;
    if (id.startsWith('T-')) {
      const j = dw.get(id) || await dw.archivedTask?.(id);
      if (j && j.handed_off && j.status === 'needs_owner' && dw.get(id)) {
        dw.resumeHandoff(id, o.text || '');
        return `${id} continues here${n ? ' with ' + n + ' piece' + (n === 1 ? '' : 's') + ' of outside work (checked against their sources as it goes)' : ''}.`;
      }
      if (!j) throw new Error('No task ' + id + '.');
      if (['queued', 'running'].includes(j.status)) throw new Error(`${id} is still ${j.status}; it was not paused for the handoff (keep). Its outside work waits until it finishes: /handover back ${id} then.`);
      const {job} = dw.start({title: ('Continue: ' + (j.title || id)).slice(0, 80), request: `Continue ${id} ("${j.title}") with the work the owner brought back from their own AI apps. ${j.request || ''}`.slice(0, 12000),
        origin: 'handover', continues: id, ...(j.matter ? {matter: j.matter} : {}), outside: o.text || ''});
      return `${id} had finished, so ${job.id} continues it${n ? ' with ' + n + ' piece' + (n === 1 ? '' : 's') + ' of outside work' : ''}. Its result arrives here.`;
    }
    if (!n) return `Nothing was brought back to ${id} yet.`;
    const matter = id.startsWith('matter:') ? id.slice(7) : null;
    const last = matter ? (await call('research_last_task', {matter}, true))?.task : null;
    const {job} = dw.start({title: `Continue ${id} with outside work`, request: `Continue the research of ${id} with the work the owner brought back from their own AI apps: check each finding against its source and update the matter's research.`,
      origin: 'handover', ...(matter ? {matter} : {}), ...(last ? {continues: last} : {}), outside: o.text || ''});
    return `${job.id} continues ${id} with ${n} piece${n === 1 ? '' : 's'} of outside work. Its result arrives here.`;
  }
  try {
    api.registerCommand?.({name: 'handover', description: 'Handover: continue PROCURATOR research in Claude, ChatGPT or Codex. /handover T-12 · matter NAME · chat today · prep T-12 · send ID [zip] · brief ID · back ID · return ID TEXT · export ID · end ID · on|off',
      channels: ['telegram'], requireAuth: true, acceptsArgs: true,
      async handler(ctx) {
        try {
          ownerContext(ctx);
          const p = parseCommand(ctx.args);
          const dash = dashboard() || '';
          if (p.verb === 'status') return {text: statusText(await call('handover_status', {}, true), dash)};
          if (p.verb === 'set') { const r = await call('handover_set', p.args, true); return {text: 'Saved. ' + statusText(await call('handover_status', {}, true), dash) + (p.args.on === false ? '\nOpen handoffs were closed; connected apps no longer see Handover tools.' : '')}; }
          if (p.verb === 'end') { await call('handover_end', {id: p.id}, true); return {text: `${p.id}: handoff ended. Apps can no longer open it; its record and outside work stay.`}; }
          if (p.verb === 'back') return {text: await back(p.id)};
          if (p.verb === 'prep') { await loaded(); if (!dw?.heavy) throw new Error('The heavy-research gate is not loaded on this gateway.'); return {text: await dw.heavy.choose(p.id, 'prep', {app: p.app, hint: p.hint})}; }
          if (p.verb === 'return' && String(p.text || '').trim().length >= 80) { await loaded(); if (dw?.heavy?.isPrepared(dw.get(p.id))) return {text: (await dw.heavy.takeReturn({id: p.id, name: 'pasted', text: p.text})).text}; }
          if (p.verb === 'return') { const r = await call('handover_return_owner', {id: p.id, text: p.text}, true); return {text: `Kept on ${p.id} as outside work (${r.kept}). /handover back ${p.id} continues with it.`}; }
          if (p.verb === 'export' || p.verb === 'show') { const r = await call('handover_summary', {id: p.id}, true); return {text: handoffText(r, {dashboard: dash}).split('\n').slice(-1)[0] + '\n' + r.prompt + `\nOr as a file in this chat: /handover send ${p.id}`}; }
          if (p.verb === 'send') return {text: sentText(await call('handover_send', {id: p.id, format: p.format}, true))};
          if (p.verb === 'brief') return {text: (await call('handover_brief', {id: p.id}, true)).text};
          // handoff
          await loaded();
          const st = (await call('handover_status', {}, true)).settings || {};
          if (!st.on) return {text: 'Handover is off. Switch it on: dashboard, Settings, Handover (or /handover on).'};
          let paused = null;
          const j = p.id.startsWith('T-') ? dw.get(p.id) : null;
          const running = j && ['queued', 'running'].includes(j.status);
          const r = await call('handover_handoff', {id: p.id, apps: p.apps, state: running && !p.keep && st.pause_running ? 'paused for the handoff' : running ? 'running (snapshot)' : 'open'}, true);
          if (running && !p.keep && st.pause_running) paused = await dw.handoffPause(p.id, p.apps);
          return {text: handoffText(r, {paused, dashboard: dash})};
        } catch (e) { return {text: String(e?.message || e)}; }
      }});
  } catch (e) { console.warn('[procurator-web] command /handover not registered: ' + (e?.message || e)); }
  // A finished Deep research or Legal task's message ends with one line offering the handoff (when Handover is on and the owner wants the offer).
  if (dw) dw.handoverLine = async job => {
    try {
      if (!job || job.kind === 'packet' || job.setup?.health || !['deep-research', 'legal'].includes(job.setup?.agent)) return '';
      const st = (await call('handover_status', {}, true))?.settings || {};
      return st.on && st.offer ? `Continue elsewhere: /handover ${job.id} (Claude, ChatGPT or Codex picks up its findings).` : '';
    } catch { return ''; }
  };
  return {back};
}
