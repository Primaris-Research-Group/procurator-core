// Agent support module (web 0.20.0; 0.56.0 the manual folder): PROCURATOR knows what it is, what it is for, how it is built,
// what each tool and command does, what is proven and what is not, and what changed in each release. Three parts:
//  - a short identity line before every turn of their conversation (the full capability card stays in capabilities.mjs),
//  - procurator_manual: the manual (./manual/*.md) by topic or by search, with the tool and command lists generated from what
//    this plugin actually registered at start-up (so they never drift from the code),
//  - /manual for the owner: the same topics in Telegram, paged, with search.
// The manual describes; it grants nothing. Approvals stay where they are (native Telegram commands).
import { liveSetupBlock } from './setup.mjs';
import fs from 'node:fs';
import {TURN_NOTE} from './capabilities.mjs';
import {sessionKind} from './recall.mjs';
import {lastOwnerText} from './urgent.mjs';

export const VERSION = (() => { try { return JSON.parse(fs.readFileSync(new URL('./package.json', import.meta.url))).version; } catch { return 'unknown'; } })();

// Records every tool and command registered after it is installed. Tool factories are probed as their conversation
// (agentId main): most of this plugin's factories return null for any other agent, so an empty probe would miss them.
const PROBE = { agentId: 'main', sessionKey: 'agent:main:main', sessionId: 'inventory', messageProvider: 'telegram' };
export function withInventory(api, inv = { tools: [], commands: [] }) {
  const note = (list, item) => { if (item?.name && !list.some(x => x.name === item.name)) list.push(item); };
  const proxy = new Proxy(api, {
    get(target, prop) {
      if (prop === 'registerTool') return (tool, opts) => {
        try {
          let t = tool;
          if (typeof tool === 'function') { try { t = tool(PROBE) || tool({}); } catch { t = {}; } }
          note(inv.tools, { name: t?.name || opts?.name, description: String(t?.description || '').slice(0, 400), optional: !!opts?.optional });
        } catch { }
        return target.registerTool(tool, opts);
      };
      if (prop === 'registerCommand') return cmd => { try { note(inv.commands, { name: cmd?.name, description: String(cmd?.description || '').slice(0, 300) }); } catch { } return target.registerCommand(cmd); };
      const v = Reflect.get(target, prop);
      return typeof v === 'function' ? v.bind(target) : v;
    }
  });
  return { api: proxy, inv };
}

// 0.51.13: the hook below sends this line without the version. The version changed with every deploy, and the gateway answers a
// changed system block by sending all of PROCURATOR's standing text again inside the conversation (7,500 tokens, seen Nov 26).
// procurator_manual still gives the version.
// 0.51.13: the hook below sends this line without the version. The version changed with every deploy, and the gateway answers a
// changed system block by sending all of PROCURATOR's standing text again inside the conversation (7,500 tokens, seen Nov 26).
// procurator_manual still gives the version. 0.56.0: one change (the manual rule and no owner name); a single cache refill.
export const IDENTITY = v => `You are PROCURATOR${v ? ' ' + v : ''}, the owner's personal administrative agent (Telegram; OpenClaw on their server). Purpose: do their administrative work end to end (email, calendar, phone calls, web forms, bookings, research, multi-step missions) with their approval at every point of no return. For how you work, what a command does, whether a feature is proven, or what changed: call procurator_manual first and answer from it; never name a command it does not list. For earlier conversations call memory_search.`;

import {ADDONS} from './addons.mjs';

// 0.56.5 (Dec 8): the owner asked for the dashboard link and how PROCURATOR works, and did not get a good answer. The manual
// gave the address as "…/assistant/dashboard" (never this server's), its search sent "what can you do" nowhere, "how do you
// work" to the browser machines and "send me the link to the dashboard" to email, and the chat model reads the manual only
// when it chooses to call procurator_manual. Now the address comes from the server's settings, a few questions about the
// assistant itself go to their topic, and such a question brings that topic's opening with it (selfNote below).
export function publicBase(env = process.env) {
  const b = String(env.PROCURATOR_PUBLIC_BASE || env.PROCURATOR_PUBLIC_BASE || '').trim().replace(/\/+$/, '');
  if (!/^https:\/\/[a-z0-9.-]+(:\d+)?(\/[\w./-]*)?$/i.test(b)) return '';
  return /^https:\/\/([^/]*\.)?example\.(com|org|net)(:|\/|$)/i.test(b) ? '' : b;   // the fixture address is not an address
}
export const dashboardUrl = (env = process.env) => { const b = publicBase(env); return b ? b + '/assistant/dashboard' : ''; };
// The manual writes the address as …/assistant/dashboard; served text carries this server's own.
export const withAddress = (text, env = process.env) => {
  const u = dashboardUrl(env);
  return u ? String(text ?? '').replace(/The assistant fills in your server's own address where this page shows `…`\. ?/g, '').replace(/…\/assistant\/dashboard/g, u) : String(text ?? '');
};
// One line with the identity (constant on a server, so the cached system text does not change between turns).
export function dashboardLine(env = process.env) {
  const u = dashboardUrl(env);
  return `Your dashboard${u ? ` is ${u}` : ' is on the owner\'s server'}: the owner opens it by sending /panel (or /dashboard) in Telegram, which sends a private sign-in link that works once for 45 minutes${u ? `, or signs in with a passkey at ${u}/signin` : ''}. You cannot sign them in or send that link yourself: tell them to send /panel. It shows what is happening; approvals stay in Telegram (vault sign-ins are approved there with a passkey).`;
}

// Questions about the assistant itself, and the topic that answers each. Narrow on purpose: an errand that only mentions "you"
// ("can you call the pharmacy") is not one of these.
export const SELF_INTENTS = [
  ['dashboard', /\bdashboard\b|(^|\s)\/panel\b|\b(the|my|your|procurator'?s?) (control )?panel\b/i],
  ['releases', /\bversion\b[^.?!\n]{0,40}\b(are you|you('re| are)|procurator|running|installed)\b|\b(what|which) version (is|are) (this|you|it|procurator|running|installed)\b|\byour (version|release)\b|\bwhat(?:'s| is| has) (new|changed) (in|with|about) (you|procurator|this (version|release|update))\b|\b(changelog|release notes)\b/i],
  // Dec 25 2026: "how do I update you", "are you up to date", "I think this is an older build" bring the updating topic: the steps are the
  // administrator's, on the server, and the assistant used to answer from guesswork.
  ['updating', /\bhow (do|can|should|would) (i|we|you) (update|upgrade) (you|procurator|it|this|(the|my|this) (server|assistant|bot))\b|\b(update|upgrade) (procurator|(the|my|this) (server|assistant|bot))\b|\b(are you|is (procurator|this|it|(the|my|this) server)) (up to date|out of date|on the latest)\b|\b(newer|latest|newest) (version|release|build) of (you|procurator)\b|\b(older|old|outdated) (build|version|release) of (you|procurator)\b/i],
  ['links', /\b(resource|useful|important|helpful) links?\b|\blinks?\b[^.?!\n]{0,30}\b(docs|documentation|guide|github|repo|repository|source|website|site|home ?page)\b|\b(docs|documentation|github|repository|source code|website|home ?page)\b[^.?!\n]{0,30}\b(procurator|of yours|your own)\b|\bwhere (can|do) i (find|read|see) (the |your )?(docs|documentation|source|code|guide)\b/i],
  ['start', /\bhow (do|does|did|would|will|can) (you|procurator|this (bot|assistant|agent)) (work|function|operate|run)\b|\b(what|who) (are|is) (you|procurator)\b|\bwhat (can|could|do) (you|procurator) do\b|\b(tell me|explain) (about )?(yourself|procurator|how (you|procurator) works?)\b|\bhow (do|should|can) i (use|talk to|work with) (you|procurator)\b/i],
];
export function selfQuestions(text) {
  const t = String(text || '');
  if (!t.trim() || t.length > 600) return [];   // a long message is a request, not a question about the assistant
  return SELF_INTENTS.filter(([, re]) => re.test(t)).map(([id]) => id);
}
export const selfQuestion = text => selfQuestions(text)[0] || null;
// 0.46.1: manual sections an add-on brings (PROCURATOR-X: builds), as {key: [title, text]}.
const ADDON_SECTIONS = Object.assign({}, ...ADDONS.map(a => a.manualSections?.() ?? {}));

// 0.56.0: the manual is a folder of Markdown topics (./manual/*.md), one source for /manual and procurator_manual. Each file
// starts with a front matter block (id, title, audience, status, keywords, commands, tools, since) and then plain Markdown.
// manual/inventory.json (bin/manual-inventory.mjs) lists every command and tool of the three plugins; manual.test.mjs keeps the
// topics and the code in step. The files are read once at start-up; a missing or broken file leaves the rest working.
export const STATUS_WORDS = ['proven', 'partly proven', 'tested', 'not proven', 'limit', 'reference'];   // reference: a guide page, not a feature
const STATUS_LABEL = Object.fromEntries(STATUS_WORDS.map(w => [w, w[0].toUpperCase() + w.slice(1)]));
export const MANUAL_DIR = new URL('./manual/', import.meta.url);
// The order of the contents; topics not named here follow in file order.
const ORDER = ['about', 'start', 'setup', 'links', 'approvals', 'routines', 'status', 'browser', 'tasks', 'machines', 'signin', 'sites', 'email', 'slack', 'calls', 'work', 'packets', 'conversations', 'conversation-work',
  'memory', 'health', 'devices', 'models', 'settings', 'testing', 'troubleshooting', 'admin', 'updating', 'releases', 'assistant'];
// Section names of the manual before 0.56.0 (and common words), so older notes and habits still land on a topic.
export const ALIASES = { purpose: 'start', scope: 'start', components: 'admin', safety: 'approvals', quality: 'work', agents: 'work', routes: 'machines',
  home_browser: 'machines', missions: 'packets', composer: 'packets', phone: 'calls', costs: 'models', aichats: 'memory', legend: 'about', help: 'about',
  mail: 'email', routine: 'routines', vault: 'signin', login: 'signin', never: 'sites', policy: 'sites', history: 'releases', changelog: 'releases', install: 'admin',
  deploy: 'admin', update: 'updating', upgrade: 'updating', health_module: 'health', resources: 'links', docs: 'links', website: 'links', github: 'links', mission: 'packets', calendar: 'email', sms: 'email', costs_and_models: 'models', problems: 'troubleshooting' };

const list = v => { const m = /^\[(.*)\]$/.exec(v.trim()); return m ? m[1].split(',').map(x => x.trim()).filter(Boolean) : v.trim() ? [v.trim()] : []; };
export function parseTopic(text, file = '') {
  const m = /^---\n([\s\S]*?)\n---\n?([\s\S]*)$/.exec(String(text).replace(/\r\n/g, '\n'));
  if (!m) throw new Error(`${file}: no front matter`);
  const meta = {};
  for (const line of m[1].split('\n')) {
    const kv = /^([a-z_]+):\s*(.*)$/.exec(line); if (!kv) continue;
    meta[kv[1]] = ['keywords', 'commands', 'tools'].includes(kv[1]) ? list(kv[2]) : kv[2].trim();
  }
  for (const k of ['id', 'title', 'audience', 'status']) if (!meta[k]) throw new Error(`${file}: front matter lacks ${k}`);
  return { keywords: [], commands: [], tools: [], ...meta, status: meta.status.toLowerCase(), body: m[2].trim() };
}

export function loadManual(dir = MANUAL_DIR) {
  const topics = {}, errors = [];
  let files = [];
  try { files = fs.readdirSync(dir).filter(f => f.endsWith('.md')).sort(); } catch (e) { errors.push(String(e.message || e)); }
  for (const f of files) {
    try { const t = parseTopic(fs.readFileSync(new URL(f, dir), 'utf8'), f); topics[t.id] = t; } catch (e) { errors.push(String(e.message || e)); }
  }
  let inventory = { commands: [], tools: [], gateway: [] };
  try { inventory = { ...inventory, ...JSON.parse(fs.readFileSync(new URL('inventory.json', dir), 'utf8')) }; } catch { }
  const ids = [...ORDER.filter(id => topics[id]), ...Object.keys(topics).filter(id => !ORDER.includes(id))];
  return { topics, ids, inventory, errors };
}
const BOOK = loadManual();

// Search: a topic scores on its keywords and title (the words people use), the commands and tools it covers, then its lines.
const STOP = new Set('the a an and or of to in on for with is it its do does did i my me you your we can could how what why when where which this that not no be are was there here from about please procurator show tell get use using'.split(' '));
const words = q => (String(q).toLowerCase().match(/\/?[a-z0-9][a-z0-9_.-]*/g) || []).filter(w => !STOP.has(w) && w.length > 1).map(w => w.length > 4 && w.endsWith('s') && !w.startsWith('/') ? w.slice(0, -1) : w);
function search(book, extra, query) {
  const ws = words(query), intents = selfQuestions(query);   // 0.56.5: "what can you do", "how do you work", "the dashboard link"
  if (!ws.length && !intents.length) return [];
  const phrase = String(query).toLowerCase().trim() + ' | ' + ws.join(' ');   // the words as typed, and without plural s
  const problem = /\b(not|no|never|won'?t|can'?t|doesn'?t|didn'?t|fail\w*|error\w*|stuck|broken|offline|refused|missing|wrong|expired|slow|why)\b/.test(String(query).toLowerCase());
  const scored = [];
  for (const id of book.ids) {
    const t = book.topics[id];
    let score = intents.includes(id) ? 20 : 0;
    for (const k of t.keywords) { const kl = k.toLowerCase(); if (new RegExp('(^|[^a-z0-9])' + kl.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '($|[^a-z0-9])').test(phrase)) score += 6; else if (ws.some(w => kl.split(/\s+/).includes(w))) score += 2; }
    for (const w of ws) {
      if (t.title.toLowerCase().includes(w)) score += 2;
      const bare = w.replace(/^\//, '');
      if (t.commands.some(c => c.replace(/^\//, '') === bare)) score += w.startsWith('/') ? 8 : 3;
      if (t.tools.includes(bare)) score += 6;
    }
    // Lines that answer: not headings, not table headers; a problem question prefers rows of a Troubleshooting table.
    let part = '';
    const hits = [];
    for (const l of t.body.split('\n')) {
      const h = /^## (.*)$/.exec(l); if (h) { part = h[1].toLowerCase(); continue; }
      if (!l.trim() || /^\|[-| :]+\|$/.test(l.trim()) || /^\| (You see|Symptom|Feature|Switch|Mode|What|Setting|Part|Version|Owner asks|Word) \|/.test(l)) continue;
      const low = l.toLowerCase(), n = ws.reduce((c, w) => c + (low.includes(w) ? 1 : 0), 0);
      if (n) hits.push({ l, n: n + (problem && part.startsWith('troubleshooting') ? 1 : 0) });
    }
    score += Math.min(hits.reduce((n, x) => n + x.n, 0), 12) / 2;
    const best = hits.sort((a, b) => b.n - a.n).slice(0, 2);
    if (intents.includes(id) && !best.length) best.push(...opening(t.body, 2).map(l => ({ l })));
    if (score > 0) scored.push({ id, t, score, best });
  }
  for (const [k, [title, text]] of Object.entries(extra)) {
    const low = (title + ' ' + text).toLowerCase(), n = ws.reduce((c, w) => c + (low.includes(w) ? 1 : 0), 0);
    if (n) scored.push({ id: k, t: { title, status: '' }, score: n, best: text.split('\n').filter(l => ws.some(w => l.toLowerCase().includes(w))).slice(0, 2).map(l => ({ l })) });
  }
  scored.sort((a, b) => b.score - a.score);
  const out = [];
  for (const s of scored.slice(0, 4)) {
    const lines = s.best.length ? s.best : [{ l: s.t.title }];
    for (const { l } of lines) out.push({ section: s.id, title: s.t.title, status: STATUS_LABEL[s.t.status] || '', score: Math.round(s.score * 10) / 10, text: withAddress(l.trim().replace(/^[-*] /, '').slice(0, 500)) });
  }
  return out.slice(0, 8);
}

export function manual(inv, { section, query } = {}, book = BOOK) {
  const others = (kind, plugin) => (book.inventory[kind] || []).filter(x => x.plugin !== plugin);
  const dyn = {
    tools: ['Tools (registered at start-up)', inv.tools.map(t => `- ${t.name}${t.optional ? ' (needs allow-list)' : ''}: ${t.description.slice(0, 220)}`).join('\n')
      + (others('tools', 'web').length ? '\n\nOther plugins: ' + others('tools', 'web').map(t => `${t.name} (${t.plugin})`).join(', ') : '')],
    commands: ['Telegram commands', inv.commands.map(c => `- /${c.name}: ${c.description}`).join('\n')
      + (others('commands', 'web').length ? '\n\nMail and phone:\n' + others('commands', 'web').map(c => `- /${c.name}: ${c.description}`).join('\n') : '')
      + '\n\nGateway built-ins: ' + (book.inventory.gateway?.length ? book.inventory.gateway : ['stop', 'think', 'new']).map(c => '/' + c).join(', ') + '.'],
  };
  const extra = { ...ADDON_SECTIONS };
  const contents = () => {
    const rows = book.ids.map(id => `${id}: ${book.topics[id].title} [${STATUS_LABEL[book.topics[id].status] || book.topics[id].status}]`);
    for (const [k, [t]] of Object.entries(extra)) rows.push(`${k}: ${t}`);
    rows.push('commands: every Telegram command (live list)', 'tools: every model tool (live list)');
    return `PROCURATOR ${VERSION} manual. Topics:\n${rows.join('\n')}\nAsk for one topic by name, or search with words.` + (book.errors.length ? `\nManual problems (tell the administrator): ${book.errors.join('; ').slice(0, 400)}` : '');
  };
  const key = section ? String(section).toLowerCase().replace(/^\//, '') : '';
  if (key && key !== 'contents') {
    const id = book.topics[key] ? key : ALIASES[key];
    if (id && book.topics[id]) { const t = book.topics[id]; return { section: id, title: t.title, status: STATUS_LABEL[t.status] || t.status, text: withAddress(t.body), version: VERSION }; }
    if (dyn[key]) return { section: key, title: dyn[key][0], text: dyn[key][1], version: VERSION };
    if (extra[key]) return { section: key, title: extra[key][0], text: extra[key][1], version: VERSION };
    return { error: 'No topic "' + section + '". ' + contents() };
  }
  if (query) {
    const hits = search(book, extra, query);
    return { query, version: VERSION, hits, note: hits.length ? 'From the PROCURATOR manual. Read a whole topic with section=<topic> (/manual <topic>). Status words: /manual about.' : 'Nothing in the manual matches; say so rather than guessing. ' + contents() };
  }
  return { version: VERSION, contents: contents() };
}

// The first lines of a topic that say something (not headings, not table headers).
function opening(body, n) {
  return String(body || '').split('\n').filter(l => l.trim() && !/^#/.test(l) && !/^\|[-| :]+\|$/.test(l.trim())).slice(0, n);
}
// 0.56.5: the opening of the topic that answers a question about the assistant itself, sent with that question.
const NOTE_SECTIONS = { start: 2, links: 2 };
export function selfNote(intents, book = BOOK, env = process.env, max = 1600) {
  const parts = [];
  for (const id of [].concat(intents || [])) {
    const t = book.topics[id]; if (!t) continue;
    // The opening sections only: what a question about the assistant needs, not the whole topic.
    const keep = NOTE_SECTIONS[id] || 1, body = withAddress(t.body, env).split(/^(?=## )/m);
    let text = plain((body[0].startsWith('## ') ? body : body.slice(1).length ? [body[0], ...body.slice(1)] : body).slice(0, body[0].startsWith('## ') ? keep : keep + 1).join('').trim());
    const cap = id === 'releases' ? 900 : max;
    if (text.length > cap) text = text.slice(0, text.lastIndexOf('\n', cap) > cap / 2 ? text.lastIndexOf('\n', cap) : cap).trimEnd() + '\n…';
    // The version is the installed plugin's own number, not a line of the manual.
    const head = id === 'releases' ? `This server runs PROCURATOR ${VERSION} (the web plugin's version; the mail and phone parts have their own numbers).\n` : '';
    parts.push(`[${t.title} · ${STATUS_LABEL[t.status] || t.status}; more: procurator_manual section=${id}]\n${head}${text}`);
  }
  return parts.length ? TURN_NOTE + '[PROCURATOR MANUAL] The owner is asking about you. Answer from this, your own manual. Name only commands it lists, ' +
    'and give versions and addresses exactly as written here.\n' + parts.join('\n\n') : '';
}

// 0.56.0: Telegram shows the manual as plain text, so tables become one line per row and Markdown marks are dropped.
export function plain(text) {
  const lines = String(text || '').split('\n'), out = [];
  for (let i = 0; i < lines.length; i++) {
    const l = lines[i];
    if (/^\|[-| :]+\|$/.test(l.trim())) continue;                                      // separator row
    if (/^\|.*\|$/.test(l.trim())) {
      if (/^\|[-| :]+\|$/.test((lines[i + 1] || '').trim())) continue;               // header row (the next line is the separator)
      const cells = l.trim().slice(1, -1).split(/(?<!\\)\|/).map(c => c.trim()).filter(Boolean);
      out.push('• ' + cells.join(' — '));
      continue;
    }
    out.push(l.replace(/^## (.*)$/, '▸ $1'));
  }
  return out.join('\n').replace(/\*\*([^*]+)\*\*/g, '$1').replace(/`([^`]+)`/g, '$1').replace(/\\\|/g, '|');
}

// Splits text into Telegram-sized pages at line breaks (a single overlong line is cut).
export function pageText(text, size = 3600) {
  const pages = []; let cur = '';
  const pieces = [];
  for (let raw of String(text || '').split('\n')) {
    while (raw.length > size) {   // a long line (the release history) breaks after a sentence, else a space
      let cut = raw.lastIndexOf('. ', size - 1);
      if (cut < size / 2) cut = raw.lastIndexOf(' ', size - 1);
      if (cut < 1) cut = size - 1;
      pieces.push(raw.slice(0, cut + 1).trimEnd()); raw = raw.slice(cut + 1).trimStart();
    }
    pieces.push(raw);
  }
  for (const line of pieces) {
    if (cur && cur.length + 1 + line.length > size) { pages.push(cur); cur = ''; }
    cur = cur ? cur + '\n' + line : line;
  }
  return pages.length || cur ? [...pages, ...(cur ? [cur] : [])] : [''];
}

// 0.57.4: `call` (the broker) adds this server's live setup list to the setup topic (setup.mjs liveSetupBlock).
export function registerSupport(api, inv, ownerContext, call = null) {
  if (BOOK.errors.length) console.warn(`[procurator-web] manual: ${BOOK.errors.join('; ').slice(0, 300)}`);
  api.on?.('before_prompt_build', (_event, ctx) => {
    if (ctx.agentId !== 'main') return;
    ctx.hookInvocation?.assertActive();
    return { appendSystemContext: IDENTITY() + '\n' + dashboardLine() };
  }, { priority: 83, registrationId: 'procurator-identity' });
  // 0.56.5: a question about the assistant itself ("how do you work", "the dashboard link") brings the answering topic's opening,
  // so the answer does not depend on the chat model choosing to call procurator_manual. The owner's chat only.
  api.on?.('before_prompt_build', (event, ctx) => {
    if (ctx?.agentId !== 'main' || sessionKind(ctx?.sessionKey) !== 'chat') return;
    const text = String(lastOwnerText(event) || '').split(TURN_NOTE)[0].trim();
    if (!text || text.startsWith('/')) return;
    const intents = selfQuestions(text);
    if (!intents.length) return;
    ctx.hookInvocation?.assertActive?.();
    return { appendContext: selfNote(intents) };
  }, { priority: 82, registrationId: 'procurator-manual-turn' });
  const sections = ['contents', ...BOOK.ids, ...Object.keys(ALIASES), ...Object.keys(ADDON_SECTIONS), 'tools', 'commands'];
  api.registerTool({ name: 'procurator_manual', label: 'procurator_manual', description: 'Your own manual: what you can do and how, approvals and safety, every feature with its status (proven live, partly proven, tested, not proven, limit), troubleshooting (symptom, meaning, next step), settings, release history, and the live list of commands and tools. Call it first for any how-to, can-you, does-it-work, why-did-it-fail or what-changed question, and when a workflow stalls; answer from it, name only commands it lists, and say the feature\'s status before promising it. Search with the owner\'s words (query) or read a topic (section).',
    parameters: { type: 'object', additionalProperties: false, properties: { section: { type: 'string', enum: [...new Set(sections)] }, query: { type: 'string', maxLength: 200, description: 'Search words instead of a topic, e.g. the owner\'s question.' } } },
    async execute(_id, args) {
      const r = manual(inv, args || {});
      if (call && (args || {}).section === 'setup' && r && typeof r.text === 'string') r.text += await liveSetupBlock(call);   // 0.57.4
      return { content: [{ type: 'text', text: JSON.stringify(r) }] };
    } });
  api.registerCommand({ name: 'manual', description: 'PROCURATOR manual: /manual (topics), /manual TOPIC [PAGE] (e.g. status, troubleshooting, browser, commands), /manual find WORDS (or just /manual WORDS).', channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
    try {
      ownerContext(ctx);
      const a = String(ctx.args || '').trim(), m = /^(?:find|search)\s+(.+)$/i.exec(a);
      // 0.24.3 (B14): long sections come in pages ("/manual commands 2"); the command list used to stop at 3,900 characters.
      const pm = m ? null : /^(\S+)\s+(\d{1,2})$/.exec(a), section = pm ? pm[1] : a, page = pm ? Number(pm[2]) : 1;
      // 0.56.0: words that are not a topic are a search ("/manual card expired").
      const known = s => !s || s === 'contents' || !manual(inv, { section: s }).error;
      const query = m ? m[1] : (!pm && !known(section) ? a : null);
      const r = query ? manual(inv, { query }) : manual(inv, { section: section || 'contents' });
      if (r.error) return { text: r.error };
      if (r.hits) return { text: r.hits.length ? r.hits.map(h => `• [${h.section}${h.status ? ' · ' + h.status : ''}] ${plain(h.text).replace(/^• /, '')}`).join('\n') + '\n\nWhole topic: /manual TOPIC' : r.note };
      if (r.text) {
        const pages = pageText(plain(r.text), 3600), n = Math.min(Math.max(page, 1), pages.length);
        const nav = pages.length > 1 ? ` · page ${n} of ${pages.length}` : '';
        const next = n < pages.length ? `\n\nMore: /manual ${r.section} ${n + 1}` : '';
        return { text: `${r.title} (PROCURATOR ${r.version})${r.status ? ' · Status: ' + r.status : ''}${nav}\n\n${pages[n - 1]}${next}` };
      }
      return { text: r.contents };
    } catch (e) { return { text: String(e?.message || e) }; }
  } });
}
