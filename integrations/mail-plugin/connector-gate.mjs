// Connector gate (0.25.0; audiences 0.27.0). Source of truth: integrations/web-plugin/connector-gate.mjs; mail-plugin and voice-plugin carry
// byte-identical copies (connector-gate.test.mjs checks). Policy: connector-policy.json in the same directory, generated from
// integrations/web/connectors/*.json by `python3 integrations/web/connectors.py policy`.
//
// Every tool a plugin registers goes through here:
//  - a tool no connector manifest declares is still registered (so the model sees the refusal) but refuses to run;
//  - an outbound tool (its arguments may carry text to a third party) first asks the web broker whether the text carries
//    labeled health values and, if so, whether its destination is a recipient a health grant allows (health_taint_check).
//    If the check cannot run, the tool refuses: the health promise does not fail open.
import fs from 'node:fs';
import net from 'node:net';

export function loadPolicy(url = new URL('./connector-policy.json', import.meta.url)) {
  try { return JSON.parse(fs.readFileSync(url, 'utf8')); } catch { return null; }
}

export function webCheck(args, socketPath = '/run/procurator-web/tools.sock', timeoutMs = 8000) {
  return new Promise((resolve, reject) => {
    const s = net.createConnection(socketPath); let data = '';
    const timer = setTimeout(() => { s.destroy(); reject(new Error('health check timed out')); }, timeoutMs);
    s.on('connect', () => s.write(JSON.stringify({ action: 'health_taint_check', args }) + '\n'));
    s.on('data', d => { data += d; if (data.includes('\n')) { clearTimeout(timer); s.end(); try { const r = JSON.parse(data.split('\n')[0]); r.ok ? resolve(r.result) : reject(new Error(String(r.error))); } catch (e) { reject(e); } } });
    s.on('error', e => { clearTimeout(timer); reject(e); });
  });
}

const refuse = text => ({ content: [{ type: 'text', text }], isError: true });
export const edition = () => (String(process.env.PROCURATOR_EDITION || 'standard').toLowerCase() === 'x' ? 'x' : 'standard');
const SESSION_DEST = new Set(['id', 'session_id']);

// Text of the arguments without the request id and other bookkeeping, so the check sees what would actually leave.
export function outboundText(args) {
  const skip = new Set(['request_id', 'id', 'session_id', 'look_id', 'target', 'ref']);
  const parts = [];
  const walk = (v, k, depth) => {
    if (depth > 6 || parts.length > 400) return;
    if (typeof v === 'string') { if (!skip.has(k)) parts.push(v); }
    else if (Array.isArray(v)) v.forEach(x => walk(x, k, depth + 1));
    else if (v && typeof v === 'object') for (const [kk, vv] of Object.entries(v)) walk(vv, kk, depth + 1);
  };
  walk(args, '', 0);
  return parts.join('\n').slice(0, 60000);
}

export function gateTool(tool, policy, { plugin = 'plugin', check = webCheck } = {}) {
  if (!tool || typeof tool !== 'object' || !tool.name || typeof tool.execute !== 'function') return tool;
  const spec = policy?.tools?.[tool.name];
  const audit = policy?.mode === 'audit';
  const run = tool.execute.bind(tool);
  if (!spec) {
    if (audit) { console.warn(`[connectors] ${plugin}: tool ${tool.name} is not declared (audit mode)`); return tool; }
    return { ...tool, async execute() { return refuse(`Tool ${tool.name} is not declared by any connector manifest, so it does not run (deny by default). Nothing was done.`); } };
  }
  // Editions (0.30.0): a tool from an "edition": "x" connector (the coding orchestrator) exists only on PROCURATOR-X.
  if (spec.edition === 'x' && edition() !== 'x') {
    return { ...tool, async execute() { return refuse(`Tool ${tool.name} is part of PROCURATOR-X (the developer edition); this box runs the standard edition, so it does not run. Nothing was done.`); } };
  }
  if (!spec.outbound) return tool;
  return {
    ...tool,
    async execute(id, args, ...rest) {
      const a = args && typeof args === 'object' ? args : {};
      const key = spec.destination;
      const destination = key ? a[key] : undefined;
      // An own-account change with no other recipient (a calendar event without guests) has no one to disclose to.
      const empty = destination === undefined || destination === null || destination === '' || (Array.isArray(destination) && !destination.length);
      if (spec.risk === 'own_write' && empty && !['public', 'workspace'].includes(spec.audience)) return run(id, args, ...rest);
      let verdict;
      try {
        // 0.27.0: the audience goes with the text; for public and workspace audiences labeled health text is refused outright.
        verdict = await check({ tool: tool.name, text: outboundText(a), destination: empty ? null : destination, destination_kind: SESSION_DEST.has(key) ? 'session' : undefined, ...(spec.audience ? { audience: spec.audience } : {}) });
      } catch (e) {
        if (audit) return run(id, args, ...rest);
        return refuse(`The health-data check could not run (${String(e?.message || e).slice(0, 80)}), so ${tool.name} did not run. Nothing was sent. Try again in a minute.`);
      }
      if (verdict?.tainted && !verdict.allowed) {
        if (audit) { console.warn(`[connectors] ${plugin}: ${tool.name} would carry health details to an unlisted recipient (audit mode)`); return run(id, args, ...rest); }
        return refuse(verdict.reason || 'This would send health details to a recipient no health grant allows. Nothing was sent.');
      }
      return run(id, args, ...rest);
    }
  };
}

// 0.49.0 (agents): a background task's sessions get only the tools of the task's run setup (agent_profiles.py on the broker;
// agents.mjs publishes the lookup). Hidden: the tool does not exist in that session. Refused: a call that reaches it anyway
// (the setup changed since the session started) does not run. The owner's chat and other sessions are not narrowed here.
// Fail closed: a task or packet session with no lookup, no setup, or a lookup that throws gets no tools from this plugin.
export const SCOPE_KEY = Symbol.for('procurator.agentScope');
// 0.58.0 (heavy-research gate): after a tool ran in a task session, its result is offered to the web plugin's capture hook
// (heavy.mjs). A prep run's full reads of the owner's records are copied into the work-order pack by code, so the model never
// retypes a record. Offered, never awaited; a missing or failing hook changes nothing about the call.
export const CAPTURE_KEY = Symbol.for('procurator.assetCapture');
// 0.58.5 hotfix 12 (work guardrails, workguard.mjs): before a tool runs in a task session, the web plugin's guard is asked. It may
// refuse the call (the task's budget share is used, its record limit is reached) or answer it in code (a record this task already
// keeps is not read twice). {refuse: text} or {answer: text}; anything else, a missing hook or a hook that throws: the call runs.
export const GUARD_KEY = Symbol.for('procurator.taskGuard');
const SCOPED = /^agent:main:(?:deepwork-|mission-)/;
// v0.4.0 (MA-01, conversations): a conversation session (agent:main:conv-<thread>: Core, PROCURATOR-X or one run) gets tools
// and context only from its binding on the server (broker conversations.py; web-plugin conversations.mjs publishes the lookup
// under CONV_KEY). The Core thread is the owner's own conversation: the chat's tools and context. Another role gets the tools
// its add-on granted by name and no personal context. No lookup, no binding, a malformed key, a revoked or switched-off
// binding: no tools from any plugin and nothing from any context hook but the conversation's own note. Fail closed.
export const CONV_KEY = Symbol.for('procurator.convScope');
export const CONV = /^agent:main:conv-/;
export const CONV_OPEN_HOOKS = new Set(['procurator-conversation']);   // the conversation's own note and thread turns
const CONV_BOUND_HOOKS = new Set(['procurator-identity', 'procurator-language']);   // who the assistant is, and the owner's language: any bound conversation
export const ANY_TOOL = Object.freeze({has: () => true});
export function convScope(sessionKey, registry = globalThis) {
  const fn = registry[CONV_KEY];
  if (typeof fn !== 'function') return null;
  try { return fn(String(sessionKey || '')) || null; } catch { return null; }
}
// A context hook (before_prompt_build, before_agent_reply) as a conversation session may see it.
export function convContext(fn, opts, registry = globalThis) {
  const id = String(opts?.registrationId || '');
  if (typeof fn !== 'function' || CONV_OPEN_HOOKS.has(id)) return fn;
  return function (event, ctx, ...rest) {
    if (!CONV.test(String(ctx?.sessionKey || ''))) return fn.call(this, event, ctx, ...rest);
    const s = convScope(ctx.sessionKey, registry);
    return s && (s.personal === true || CONV_BOUND_HOOKS.has(id)) ? fn.call(this, event, ctx, ...rest) : undefined;
  };
}
// 0.51.7 (token economy): the browser-task worker (agent:main:webtask-ID, one model call per page step) uses only its task tools,
// as its instructions say (web-plugin toolscope.mjs). The web plugin already hid the rest; here, every plugin does, so the mail and
// phone tools (about 7,000 tokens of definitions) stop riding on each step.
export const WORKER_TOOLS = new Set(['web_task_get', 'web_task_step', 'web_task_playbook', 'web_task_list', 'web_browser_snapshot', 'web_browser_extract',
  'web_browser_status', 'web_browser_action_status', 'web_look', 'web_see', 'web_page_tool', 'web_site_policy', 'web_owner_facts']);
const WORKER = /^agent:main:webtask-/;
export function scopeFor(sessionKey, registry = globalThis) {
  const k = String(sessionKey || '');
  if (CONV.test(k)) {
    const look = registry[CONV_KEY];
    if (typeof look !== 'function') return { tools: new Set(), agent: 'conversation', why: 'conversations are not loaded, so this conversation gets no tools' };
    let s;
    try { s = look(k); } catch { return { tools: new Set(), agent: 'conversation', why: 'the conversation scope could not be read' }; }
    if (!s) return { tools: new Set(), agent: 'conversation', why: 'this conversation has no authorized binding' };
    return { tools: s.tools === '*' ? ANY_TOOL : new Set(Array.isArray(s.tools) ? s.tools : []), agent: 'conversation: ' + String(s.role || '?'),
      why: s.lifecycle === 'archived' ? 'this conversation is archived (questions only)' : 'its role was not granted this tool' };
  }
  if (WORKER.test(k)) return { tools: WORKER_TOOLS, agent: 'browser-task worker', why: 'the browser-task worker uses only its task tools' };
  if (!SCOPED.test(k)) return null;
  const fn = registry[SCOPE_KEY];
  if (typeof fn !== 'function') return { tools: new Set(), agent: null, why: 'the agent scope is not loaded, so this task session gets no tools' };
  try { return fn(k) || { tools: new Set(), agent: null, why: 'this session has no agent setup' }; }
  catch { return { tools: new Set(), agent: null, why: 'the agent scope could not be read' }; }
}
// 0.52.2 (token economy, part 3): the tools behind most requests stay directly visible to the model, with their full schemas.
// Read in the OpenAI logs on Nov 29: every call offered only tool_search, tool_describe and tool_call, and about a quarter of all
// model calls were lookups (the morning brief: 7 of 10). The 0.51.13 setting for this (tools.toolSearch.exclude) is not in
// OpenClaw 2026.10.9: its settings check refuses the key, so the deploy never applied it. What 2026.10.9 does have is a mark on
// the tool itself, catalogMode "direct-only" (docs: plugins/tool-plugins, tools/tool-search): such a tool stays model-visible and
// is called by its own name. Presentation only: a tool a session may not use (allow-list, this gate, the worker's twelve, a
// task's agent) still does not exist there. The worker's twelve are all on the list, so a browser-task step needs no lookup.
// Off without a release: PROCURATOR_DIRECT_TOOLS=off in the gateway's environment (every tool goes back behind search).
export const DIRECT_TOOLS = new Set([
  // browser, in the owner's chat and in the browser-task worker
  'web_browser_status', 'web_browser_open', 'web_browser_snapshot', 'web_browser_extract', 'web_browser_close', 'web_browser_tab',
  'web_browser_action_status', 'web_browser_prepare', 'web_browser_review', 'web_look', 'web_see', 'web_page_tool',
  // browser tasks
  'web_task_prepare', 'web_task_review', 'web_task_get', 'web_task_step', 'web_task_complete', 'web_task_list',
  'web_task_playbook', 'web_site_policy', 'web_owner_facts',
  // sign-in
  'web_vault_logins', 'web_vault_signin', 'web_continue_as', 'web_site_logins',
  // reading and search
  'web_read', 'google_search', 'search_web',
  // a file into the chat (0.59.13: behind the search the assistant did not look for it, and drafted an email)
  'chat_send_file', 'web_save_file',
  // memory and the activity log
  'memory_search', 'memory_read', 'activity_report',
  // background work
  'work_start', 'work_status',
  // mail and calendar (the morning brief's own)
  'outlook_mail', 'outlook_compose', 'mail_icloud_search', 'mail_icloud_read', 'calendar_events',
  // dates (the guidance asks for it in every reply that states a deadline)
  'date_calc',
]);
export const directToolsOn = (env = process.env) => !/^(0|off|false|no)$/i.test(String(env.PROCURATOR_DIRECT_TOOLS || '').trim());
export function direct(tool, name = null, env = process.env) {
  if (Array.isArray(tool)) return tool.map(t => direct(t, null, env));
  if (!tool || typeof tool !== 'object' || !directToolsOn(env)) return tool;
  const n = tool.name || name;
  return n && DIRECT_TOOLS.has(n) && tool.catalogMode !== 'direct-only' ? { ...tool, catalogMode: 'direct-only' } : tool;
}
function nameOf(tool, opts) { return (opts && opts.name) || (tool && typeof tool === 'object' ? tool.name : null) || null; }
export function scoped(tool, opts, ctx, wrap, registry = globalThis) {
  const sc = scopeFor(ctx?.sessionKey, registry);
  const built = wrap(typeof tool === 'function' ? tool(ctx) : tool);
  if (!sc || !built) return direct(built, nameOf(tool, opts));
  const allow = t => t && t.name && sc.tools.has(t.name);
  const guard = t => (!t || typeof t.execute !== 'function') ? t : { ...t, async execute(...args) {
    const now = scopeFor(ctx?.sessionKey, registry);
    if (now && !now.tools.has(t.name)) return refuse(`Tool ${t.name} is not part of this task's agent${now.agent ? ' (' + now.agent + ')' : ''}${now.why ? ': ' + now.why : ''}. Nothing was done. If the task needs it, say so with work_suggest_agent.`);
    try {
      const g = registry[GUARD_KEY];
      const v = typeof g === 'function' ? await g(ctx?.sessionKey, t.name, args[1]) : null;
      if (v && typeof v.refuse === 'string' && v.refuse) return refuse(v.refuse);
      if (v && typeof v.answer === 'string' && v.answer) return { content: [{ type: 'text', text: v.answer }] };
    } catch { }
    const out = await t.execute(...args);
    try { const cap = registry[CAPTURE_KEY]; if (typeof cap === 'function') cap(ctx?.sessionKey, t.name, args[1], out); } catch { }
    return out;
  } };
  if (Array.isArray(built)) return direct(built.filter(allow).map(guard));
  if (!built.name && nameOf(tool, opts)) built.name = nameOf(tool, opts);
  return allow(built) ? direct(guard(built)) : undefined;
}

export function withConnectorGate(api, { plugin = 'plugin', policy = loadPolicy(), check = webCheck, registry = globalThis } = {}) {
  const pol = policy || { mode: 'enforce', tools: {} };
  if (!policy) console.warn(`[connectors] ${plugin}: connector-policy.json missing; every tool refuses until it is deployed`);
  const wrap = t => Array.isArray(t) ? t.map(x => gateTool(x, pol, { plugin, check })) : gateTool(t, pol, { plugin, check });
  return new Proxy(api, {
    get(target, prop) {
      if (prop === 'registerTool') return (tool, opts) => {
        const name = nameOf(tool, opts);
        // A tool with no name to decide by is registered as before (gate only); every named tool becomes a function of the session.
        if (!name && typeof tool !== 'function') return target.registerTool(wrap(tool), opts);
        return target.registerTool(ctx => scoped(tool, opts, ctx, wrap, registry), name ? { ...(opts || {}), name } : opts);
      };
      // v0.4.0 (MA-01): every context hook of every plugin passes the conversation fence (convContext above).
      if (prop === 'on' && typeof target.on === 'function') return (name, fn, opts) =>
        target.on(name, name === 'before_prompt_build' || name === 'before_agent_reply' ? convContext(fn, opts, registry) : fn, opts);
      const v = Reflect.get(target, prop);
      return typeof v === 'function' ? v.bind(target) : v;
    }
  });
}
