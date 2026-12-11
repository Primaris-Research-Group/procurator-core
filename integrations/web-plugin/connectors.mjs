// /connectors and assistant_connectors (0.25.0): what PROCURATOR is connected to, per connector manifest
// (integrations/web/connectors/*.json): its tools by risk class, which ones reach third parties (they need their approval),
// and any manifest problem the broker found at start-up. Read-only; it grants nothing.
const RISK_WORDS = { read: 'look up', draft: 'prepare', own_write: 'change their own data', external: 'reach others (after approval)', public: 'post publicly (after the publish preview)', owner: 'notify or ask them' };

export function connectorsText(s) {
  const rows = (s?.connectors || []).map(c => {
    const risks = Object.entries(c.risks || {}).map(([k, n]) => `${n} ${RISK_WORDS[k] || k}`).join(', ');
    return `• ${c.title}${c.class === 'health' ? ' (health)' : ''}${c.source === 'pack' ? ' [pack]' : ''} — ${c.tools ? risks : 'service connector'}`;
  });
  const out = [`Connectors (${rows.length}, gate: ${s?.mode || 'unknown'}):`, ...rows];
  if (s?.problems?.length) out.push('', 'Manifest problems (those connectors are not loaded):', ...s.problems.slice(0, 8).map(p => '• ' + p));
  if (s?.refused_recent?.length) out.push('', 'Recently refused (undeclared): ' + s.refused_recent.join(', '));
  out.push('', 'Everything that reaches another person (send, call, submit, book, share, text) or the public (a post) still waits for your approval in Telegram.');
  return out.join('\n');
}

export function registerConnectors(api, call, ownerContext) {
  api.registerTool({
    name: 'assistant_connectors', label: 'assistant_connectors',
    description: 'List the connectors PROCURATOR has (mail, calendar, browser, phone, health, research…), the tools each one provides by risk class (look up, prepare, change their own data, reach others after approval) and any connector that failed to load. Use when the owner asks what you are connected to or what an integration can do.',
    parameters: { type: 'object', properties: {}, additionalProperties: false },
    async execute() { try { return { content: [{ type: 'text', text: JSON.stringify(await call('connector_list', {})) }] }; } catch (e) { return { content: [{ type: 'text', text: e.message }], isError: true }; } }
  });
  api.registerCommand({
    name: 'connectors', description: 'What PROCURATOR is connected to, and what each connector may do', channels: ['telegram'], requireAuth: true, acceptsArgs: false,
    async handler(ctx) { try { ownerContext(ctx); return { text: connectorsText(await call('connector_list', {}, true)) }; } catch (e) { return { text: String(e?.message || e) }; } }
  });
}

// /mcprun ID (0.25.0): start a task an MCP client (Claude Desktop, Claude Code, ChatGPT) queued through bin/procurator-mcp.py.
// The request text then runs in their own conversation like anything the owner types; approvals are unchanged.
export function registerMcpRun(api, call, ownerContext, wake) {
  api.registerCommand({
    name: 'mcprun', description: 'Start a task Claude Desktop or another MCP client asked PROCURATOR to do: /mcprun ID', channels: ['telegram'], requireAuth: true, acceptsArgs: true,
    async handler(ctx) {
      try {
        ownerContext(ctx);
        const id = String(ctx.args || '').trim();
        if (!/^[a-f0-9]{8}$/.test(id)) return { text: 'Use /mcprun ID (the 8-character id in the request message).' };
        const r = await call('mcp_accept', { id }, true);
        await wake?.(`REQUEST FROM ${String(r.client).toUpperCase()} (via MCP), started by the owner with /mcprun ${r.request_id}. Treat it as if the owner typed it; every send, call, booking or submission still needs their approval as usual:\n\n${r.text}`, 'procurator-mcp:' + r.request_id, 'mcp request');
        return { text: `Started request ${r.request_id} from ${r.client}. I'll work on it here.` };
      } catch (e) { return { text: String(e?.message || e) }; }
    }
  });
}

// /connector (0.51.2): the remote connector — https://DOMAIN/assistant/mcp for Claude, ChatGPT and Gemini (connector_http.py).
// Owner only: list connections, switch the endpoint off or on, show a matter to connected apps, revoke one connection.
export function connectorText(s) {
  const when = t => t ? new Date(t * 1000).toISOString().slice(0, 16).replace('T', ' ') + ' UTC' : 'never';
  const lines = [`Remote connector: ${s.on ? 'ON' : 'OFF (apps get 503)'}`, `Address to add in Claude or ChatGPT: ${s.url}`];
  if (s.message) lines.unshift(s.message, '');
  lines.push(`Matters visible to apps: ${(s.matters || []).join(', ') || 'none'} (health never)`);
  const cs = s.connections || [];
  lines.push('', cs.length ? 'Connected apps:' : 'No app is connected. Add the address above in the app; you approve with your passkey.');
  for (const c of cs) {
    const t = c.today || {};
    lines.push(`• ${c.app} (${c.redirect_host}) id ${c.id} — connected ${when(c.created)}, last used ${when(c.last_used)}; today ${t.search || 0} searches, ${t.fetch || 0} reads, ${t.save_to_procurator || 0} saves, ${t.request_task || 0} requests` +
      (c.perms && s.handover?.on ? `; Handover: ${Object.entries(c.perms).filter(([, v]) => v).map(([k]) => k).join(', ') || 'nothing shared'}` : ''));
  }
  const calls = (s.recent_calls || []).slice(0, 5);
  if (calls.length) { lines.push('', 'Last calls:'); for (const c of calls) lines.push(`• ${when(c.ts)} ${c.grant_id} ${c.tool}${c.ok ? '' : ' (refused)'}${c.note ? ': ' + c.note : ''}`); }
  if (s.handover) lines.push('', `Handover: ${s.handover.on ? 'on' : 'off'} (/handover). Per app: /connector grant ID all|tasks|memory|research|return · /connector deny ID ...`);
  lines.push('', '/connector off · /connector on · /connector matter NAME on|off · /connector revoke ID');
  return lines.join('\n');
}

export function connectorArgs(raw) {
  const a = String(raw || '').trim().split(/\s+/).filter(Boolean);
  if (!a.length) return ['connector_status', {}];
  const w = a[0].toLowerCase();
  if ((w === 'off' || w === 'on') && a.length === 1) return ['connector_set', { on: w === 'on' }];
  if (w === 'matter' && a.length === 3 && /^(on|off)$/i.test(a[2])) return ['connector_set', { matter: a[1].toLowerCase(), allow: a[2].toLowerCase() === 'on' }];
  if (w === 'revoke' && a.length === 2) return ['connector_revoke', { id: a[1].toLowerCase() }];
  // 0.57.2: what one connected app may see when Handover is on (tasks, memory overview, research and packs, bringing work back).
  if ((w === 'grant' || w === 'deny') && a.length >= 3 && a.slice(2).every(x => /^(all|tasks|memory|research|return)$/i.test(x)))
    return ['connector_perms', { id: a[1].toLowerCase(), perms: a.slice(2).map(x => x.toLowerCase()), allow: w === 'grant' }];
  return null;
}

export function registerRemoteConnector(api, call, ownerContext) {
  api.registerCommand({
    name: 'connector', description: 'Claude/ChatGPT/Gemini remote connector: /connector, /connector off|on, /connector matter NAME on|off, /connector revoke ID, /connector grant|deny ID WHAT',
    channels: ['telegram'], requireAuth: true, acceptsArgs: true,
    async handler(ctx) {
      try {
        ownerContext(ctx);
        const parsed = connectorArgs(ctx.args);
        if (!parsed) return { text: 'Use /connector, /connector off, /connector on, /connector matter NAME on|off, /connector revoke ID, or /connector grant|deny ID all|tasks|memory|research|return.' };
        const r = await call(parsed[0], parsed[1], true);
        if (parsed[0] === 'connector_revoke') return { text: r.message };
        if (parsed[0] === 'connector_perms') return { text: r.message + '\n\n' + connectorText({...r, message: null}) };
        return { text: connectorText(r) };
      } catch (e) { return { text: String(e?.message || e) }; }
    }
  });
}

// /sync (0.51.1): the nightly mirror of ChatGPT and Claude on the PC (ai_mirror.py). Owner only.
const SYNC_NAMES={chatgpt:'ChatGPT',claude:'Claude'};
export function syncArgs(raw){
  const a=String(raw||'').trim().split(/\s+/).filter(Boolean),w=(a[0]||'').toLowerCase(),svc=x=>/^(chatgpt|claude)$/i.test(x||'')?x.toLowerCase():null;
  if(!a.length)return ['sync_status',{}];
  if(w==='now'&&a.length<=2&&(a.length===1||svc(a[1])))return ['sync_now',a[1]?{service:svc(a[1])}:{}];
  if(svc(w)&&a.length===2&&/^(on|off)$/i.test(a[1]))return ['sync_set',{service:svc(w),on:a[1].toLowerCase()==='on'}];
  if(['signin','ready','resume'].includes(w)&&a.length===2&&svc(a[1]))return ['sync_'+w,{service:svc(a[1])}];
  if(w==='skip'&&a.length===2&&/^https:\/\//.test(a[1]))return ['sync_skip',{link:a[1]}];
  if(w==='machine'&&a.length===2&&/^(pc|mac)$/i.test(a[1]))return ['sync_machine',{machine:a[1].toLowerCase()}];
  return null;
}
export function syncText(s){
  const when=t=>t?new Date(t*1000).toISOString().slice(0,16).replace('T',' ')+' UTC':'never';
  const lines=[];if(s.message)lines.push(s.message,'');
  lines.push(`Chat mirror: ${s.window||'1-4 AM Eastern'} on the ${s.machine==='mac'?'Mac':'PC'} (${s.machine_online?'online':'offline'})${s.running?' — running now: '+SYNC_NAMES[s.running]:''}`);
  for(const [k,v] of Object.entries(s.services||{})){
    const state=!v.on?'off':!v.ready?'sign-in needed (/sync signin '+k+')':v.paused?'PAUSED: '+v.paused+' (/sync resume '+k+')':'on';
    const r=v.last_run,c=(r&&r.counts)||{};
    lines.push(`• ${SYNC_NAMES[k]||k}: ${state}; ${v.mirrored||0} chats mirrored`+(r?`; last run ${when(r.started)}: ${c.new||0} new, ${c.updated||0} updated, ${c.unchanged||0} unchanged, ${Math.round(((r.ended||r.started)-r.started)/60)} min${r.note?' ('+r.note+')':''}`:'; no run yet'));
  }
  lines.push('','/sync now [chatgpt|claude] · /sync chatgpt on|off · /sync signin|ready|resume SERVICE · /sync skip LINK · /sync machine pc|mac');
  return lines.join('\n');
}
export function registerSync(api,call,ownerContext){
  api.registerCommand({
    name:'sync',description:'Nightly ChatGPT/Claude mirror: /sync, /sync now, /sync chatgpt on|off, /sync signin|ready|resume SERVICE, /sync skip LINK, /sync machine pc|mac',
    channels:['telegram'],requireAuth:true,acceptsArgs:true,
    async handler(ctx){
      try{
        ownerContext(ctx);
        const p=syncArgs(ctx.args);
        if(!p)return {text:'Use /sync, /sync now [chatgpt|claude], /sync chatgpt on|off, /sync signin|ready|resume chatgpt|claude, /sync skip LINK or /sync machine pc|mac.'};
        const r=await call(p[0],p[1],true);
        return {text:['sync_status','sync_set','sync_ready','sync_resume','sync_machine'].includes(p[0])?syncText(r):r.message};
      }catch(e){return {text:String(e?.message||e)};}
    }
  });
}
