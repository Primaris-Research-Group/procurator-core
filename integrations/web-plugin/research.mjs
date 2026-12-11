// 0.57.2: research reuse, plugin side (broker: integrations/web/research.py).
//
//  - The gateway's own web_search (DuckDuckGo) runs inside the gateway, where no PROCURATOR code sees it before it runs. Its
//    queries are put in the research trail after the turn (agent_end), so the matter's search history is complete. google_search,
//    web_read and cite_fetch are recorded by the broker itself.
//  - /research for the owner: the searches run and avoided, and each matter's research ledger (settled, open, dead ends), with
//    reopen, forget, recheck, resolve and seed (one Sonnet pass over the matter's finished task reports).
import {sessionKind} from './recall.mjs';

const TOOL_PART = /^(toolCall|tool_use|function_call)$/;
const parts = m => Array.isArray(m?.content) ? m.content : [];
const argsOf = p => { const a = p?.arguments ?? p?.input ?? p?.args ?? p?.function?.arguments; if (typeof a === 'string') { try { return JSON.parse(a); } catch { return {}; } } return a && typeof a === 'object' ? a : {}; };
const isResult = p => p && /^(toolResult|tool_result|function_call_output)$/.test(p.type);
export const taskOfKey = key => { const m = /^agent:main:deepwork-(\d{1,6})-/.exec(String(key || '')); return m ? 'T-' + m[1] : null; };

// The web_search calls of the last turn: [{id, query}]
export function searchCalls(event, names = ['web_search']) {
  const ms = Array.isArray(event?.messages) ? event.messages : [];
  let start = -1;
  for (let i = ms.length - 1; i >= 0; i--) { const m = ms[i]; if (m?.role === 'user' && !(parts(m).length && parts(m).every(isResult))) { start = i; break; } }
  const out = [];
  for (const m of ms.slice(start + 1)) {
    if (m?.role !== 'assistant') continue;
    const calls = [...parts(m).filter(p => p && TOOL_PART.test(p.type)), ...(Array.isArray(m.toolCalls) ? m.toolCalls : [])];
    for (const c of calls) {
      const name = String(c?.name || c?.toolName || c?.function?.name || '');
      if (!names.includes(name)) continue;
      const q = String(argsOf(c).query || argsOf(c).q || '').trim();
      if (q) out.push({id: String(c.id || c.toolCallId || c.callId || q), query: q.slice(0, 300)});
    }
  }
  return out;
}

export function parseCommand(text) {
  const a = String(text || '').trim().replace(/\s+/g, ' ');
  if (!a) return {action: 'research_status', args: {}};
  let m;
  if ((m = /^(reopen|forget|recheck) (L\d{1,9})$/i.exec(a))) return {action: 'research_set', args: {verb: m[1].toLowerCase(), id: m[2].toUpperCase()}};
  if ((m = /^resolve (L\d{1,9}) ([\s\S]{3,1500})$/i.exec(a))) return {action: 'research_set', args: {verb: 'resolve', id: m[1].toUpperCase(), answer: m[2]}};
  if ((m = /^([a-z0-9][a-z0-9-]{1,39}) seed$/i.exec(a))) return {action: 'research_seed', args: {matter: m[1].toLowerCase()}};
  if ((m = /^([a-z0-9][a-z0-9-]{1,39})(?: (open|resolved|dead_end|dead))?$/i.exec(a))) return {action: 'research_ledger', args: {matter: m[1].toLowerCase(), ...(m[2] ? {status: m[2].toLowerCase() === 'dead' ? 'dead_end' : m[2].toLowerCase()} : {})}};
  throw new Error('Use: /research · /research MATTER [open|resolved|dead] · /research MATTER seed · /research reopen|forget|recheck L12 · /research resolve L12 ANSWER');
}

const day = t => t ? new Date(t * 1000).toISOString().slice(0, 10) : '';
export function statusText(s) {
  const per = Object.entries(s.ledger || {}).map(([m, c]) => `- ${m}: ${c.resolved || 0} settled, ${c.open || 0} open, ${c.dead_end || 0} dead ends`);
  return [`Research, last ${s.days} days: ${s.searches_run} searches run, ${s.searches_avoided} avoided (already answered, a dead end, or a repeat inside one task), ${s.bypasses} rechecks.`,
    `Repeated questions: ${Math.round((s.repeat_share || 0) * 100)}% of the searches run asked a question an earlier search on the same matter had asked (target under 10%). Pages read: ${s.pages_read}.`,
    ...(s.settled_searched_again ? [`Settled questions searched again through web_search: ${s.settled_searched_again}.`] : []),
    ...spendLines(s.spend),
    ...(per.length ? ['Ledgers:', ...per] : ['No ledger yet. Tasks fill it as they settle questions; /research MATTER seed drafts one from finished tasks.']),
    'One matter: /research MATTER · Search history: dashboard, Records, Searches, Trail.'].join('\n');
}
// 0.57.3: what background tasks cost, per matter (status) or per task of one matter (ledger).
export function spendLines(sp) {
  if (!sp) return [];
  if (Array.isArray(sp.tasks)) {
    if (!sp.tasks.length) return [];
    return [`Spend on ${sp.matter}, last ${sp.days} days: $${Number(sp.total).toFixed(2)} over ${sp.n} task${sp.n === 1 ? '' : 's'} (` +
      sp.tasks.slice(-12).map(t => `${t.task} $${Number(t.cost).toFixed(2)}`).join(', ') + ')'];
  }
  const ms = (sp.matters || []).filter(m => m.total > 0).slice(0, 6);
  return ms.length ? [`Spend, last ${sp.days} days: ` + ms.map(m => `${m.matter || 'no matter'} $${m.total.toFixed(2)} (${m.n} tasks)`).join(' · ')] : [];
}
export function ledgerText(r) {
  const rows = r.entries || [];
  if (!rows.length) return [`No research ledger for ${r.matter || 'this matter'} yet. /research ${r.matter} seed drafts one from its finished tasks.`, ...spendLines(r.spend)].join('\n');
  const line = e => `${e.id} ${e.status === 'resolved' ? '✓' : e.status === 'open' ? '?' : '✗'} ${e.question}` +
    (e.status === 'resolved' ? ` → ${String(e.answer).slice(0, 220)}${e.checked ? ' (' + e.checked + (e.due ? ', recheck due' : '') + ')' : ''}` : '') +
    (e.status === 'dead_end' && e.tried?.length ? ` · tried: ${e.tried.slice(-2).join(' | ').slice(0, 200)}` : '') + (e.by === 'owner' ? ' · yours' : e.by === 'seed' ? ' · drafted' : e.by === 'outside' ? ' · outside work, not yet checked' : '');
  return [`Research ledger: ${r.matter} (${rows.length})`, ...rows.slice(0, 40).map(line),
    rows.length > 40 ? `…and ${rows.length - 40} more on the dashboard.` : '', ...spendLines(r.spend), 'Change: /research reopen|forget|recheck L12 · /research resolve L12 ANSWER'].filter(Boolean).join('\n');
}

export function registerResearch(api, {call, ownerContext, seen = new Set()} = {}) {
  try {
    api.on?.('agent_end', (event, ctx) => {
      try {
        if (ctx?.agentId && ctx.agentId !== 'main') return;
        const key = ctx?.sessionKey || '', kind = sessionKind(key);
        if (!['chat', 'job'].includes(kind) && !taskOfKey(key)) return;
        for (const c of searchCalls(event)) {
          const k = key + '|' + c.id;
          if (seen.has(k)) continue;
          seen.add(k); if (seen.size > 2000) seen.delete(seen.values().next().value);
          void Promise.resolve(call('research_record', {tool: 'web_search', query: c.query, task: taskOfKey(key) || undefined, session_kind: kind}, true)).catch(() => {});
        }
      } catch { }
    }, {registrationId: 'procurator-research-trail'});
  } catch (e) { console.warn('[procurator-web] research trail hook not registered: ' + (e?.message || e)); }
  try {
    api.registerCommand?.({name: 'research', description: 'Research reuse: searches avoided, and each matter\'s ledger of settled questions. /research · /research MATTER · /research MATTER seed · /research reopen|forget|recheck L12',
      channels: ['telegram'], requireAuth: true, acceptsArgs: true,
      async handler(ctx) {
        try {
          ownerContext(ctx);
          const p = parseCommand(ctx.args);
          const r = await call(p.action, p.args, true);
          // 0.57.3: spend per matter, from the agents' task log (a missing answer leaves the line out)
          const spend = async m => { try { return await call('agent_spend', m ? {matter: m, days: 30} : {days: 30}, true); } catch { return null; } };
          if (p.action === 'research_status') return {text: statusText({...r, spend: await spend(null)})};
          if (p.action === 'research_ledger') return {text: ledgerText({...r, spend: await spend(p.args.matter)})};
          if (p.action === 'research_seed') return {text: `Drafted ${r.saved.length} ledger entries for ${r.matter} from ${r.read} finished task reports. Check them: /research ${r.matter}`};
          const verb = Object.keys(r)[0];
          return {text: `${r[verb]}: ${verb}.`};
        } catch (e) { return {text: String(e?.message || e)}; }
      }});
  } catch (e) { console.warn('[procurator-web] command /research not registered: ' + (e?.message || e)); }
}
