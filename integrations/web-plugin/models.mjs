import {ownerId} from './owner-config.mjs';
import fs from 'node:fs';
import path from 'node:path';
// AI model switching from Telegram (Nov 5 2026): /ai shows the main assistant's model and the choices; /ai NAME or the
// one-tap /ai_NAME switches. The switch is checked first (the provider API must list the model for the server's key),
// then written as the MAIN agent's default (agents.entries.main.model) with a fallback model, and the main chat's
// session pin is cleared so the change applies from the next message. The phone agent, call summaries and the
// realtime voice are not changed. OpenClaw's own /model command still works; /ai is the guarded shortcut.
//
// 0.42.0 (Nov 20): models come from ONE list, model-catalog.json (the broker reads the same file), so a new model is one
// entry, not ten edits. Without a deploy, /ai PROVIDER/MODEL-ID (or a bare gpt-…/claude-… id) adds any model the account
// lists, for the chat; /ai new lists models the providers offer that PROCURATOR does not know yet. /effort sets how hard
// each model thinks (OpenClaw's per-model params.thinking, read back after saving). /ai shows the model the last reply
// actually used, so a silent fallback is visible.
const CATALOG_URL = new URL('./model-catalog.json', import.meta.url);
export const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'];
const EFFORT_ALIASES = {minimal: 'low', med: 'medium', mid: 'medium', hi: 'high', 'x-high': 'xhigh', 'extra-high': 'xhigh', extra: 'xhigh', maximum: 'max', highest: 'max'};
const CLEAR = new Set(['default', 'reset', 'clear', 'inherit', 'auto']);

const providerOf = ref => ref.slice(0, ref.indexOf('/'));
const money = n => '$' + (Number.isInteger(n) ? n : n.toFixed(2));
// 0.51.13 (token economy, part 2): OpenAI models compact locally, near the context cap below. With server-side compaction at
// 80,000 tokens every model call above that size rewrote the conversation to the prompt cache (Nov 26: 82% of the OpenAI bill).
// The same values as bin/cache-config-update.py, which every deploy applies.
export const OPENAI_CONTEXT_CAP = 130000;
// 0.59.17: the pinned gateway is older than Claude 5.6 and would start it at high effort; Anthropic's own default is medium. So for these
// models "the default" is written down (here, in applyEffort, and in bin/latest-models-config-update.py).
export const EFFORT_NAMED = /^anthropic\/claude-(?:opus|sonnet)-5-6$/;
export function paramsFor(ref) {
  return providerOf(ref) === 'openai' ? {responsesServerCompaction: false, responsesCompactEndpoint: false} : {anthropicServerCompaction: true, anthropicCompactThreshold: 80000, ...(EFFORT_NAMED.test(ref) ? {thinking: 'medium'} : {})};
}
function presetFrom(name, e) {
  const openai = providerOf(e.ref) === 'openai';
  const price = Array.isArray(e.price) && e.price.length === 2 ? e.price : null;
  return {ref: e.ref, label: e.label || e.ref.slice(e.ref.indexOf('/') + 1), about: e.about || '', price,
    note: [e.about, price ? `${money(price[0])} in / ${money(price[1])} out per million tokens` : 'price not in the catalog',
      Array.isArray(e.price_long) && e.long_over ? `${money(e.price_long[0])} / ${money(e.price_long[1])} for a reply whose conversation is over ${Math.round(e.long_over / 1000)}K tokens` : '',
      openai ? 'billed to your OpenAI account' : ''].filter(Boolean).join(' · '),
    fallback: e.fallback || (/^anthropic\/claude-sonnet-/.test(e.ref) ? 'anthropic/claude-opus-5-6' : 'anthropic/claude-sonnet-5-6'),
    params: paramsFor(e.ref), ...(openai ? {runtime: 'openclaw'} : {}),
    efforts: Array.isArray(e.efforts) && e.efforts.length ? e.efforts.filter(x => EFFORTS.includes(x)) : EFFORTS.slice(),
    defaultEffort: e.provider_default_effort || null, ...(e.custom ? {custom: true} : {})};
}
export function loadCatalog(file = CATALOG_URL) {
  const raw = JSON.parse(fs.readFileSync(file, 'utf8'));
  const presets = {};
  for (const [name, e] of Object.entries(raw.presets || {})) {
    if (!/^[a-z][a-z0-9]{1,15}$/.test(name) || !/^(openai|anthropic)\/[A-Za-z0-9._-]{3,80}$/.test(e?.ref || '')) throw new Error('model-catalog.json: bad entry ' + name);
    presets[name] = presetFrom(name, e);
  }
  if (!presets.sonnet) throw new Error('model-catalog.json must keep the sonnet entry (it is every model\'s fallback).');
  return {presets, legacy: raw.legacy_labels || {}};
}
const CATALOG = loadCatalog();
export const PRESETS = CATALOG.presets;
const MAIN_SESSION = 'agent:main:main';
const OWNER = ownerId();
const primaryOf = m => typeof m === 'string' ? m : m?.primary;

export function currentModel(config) {
  const entry = config?.agents?.entries?.main?.model;
  return {ref: primaryOf(entry) || primaryOf(config?.agents?.defaults?.model) || 'unknown', fallbacks: (typeof entry === 'object' && Array.isArray(entry?.fallbacks)) ? entry.fallbacks : [], explicit: !!primaryOf(entry)};
}
// The effort saved for a model: per-agent model entry, then the shared model entry (OpenClaw's own resolution order).
export function effortOf(config, ref) {
  const a = config?.agents || {};
  const v = a.entries?.main?.models?.[ref]?.params?.thinking ?? a.defaults?.models?.[ref]?.params?.thinking;
  return v === undefined || v === null ? null : String(v);
}
export function normalizeEffort(word) {
  const w = String(word ?? '').trim().toLowerCase();
  if (CLEAR.has(w)) return 'default';
  return EFFORTS.includes(w) ? w : EFFORT_ALIASES[w] || null;
}

// A model id the owner typed: provider/id, or a bare id whose provider is plain from its name.
export function parseModelId(word) {
  const w = String(word ?? '').trim();
  const m = /^(openai|anthropic)\/([A-Za-z0-9._-]{3,80})$/.exec(w);
  if (m) return `${m[1]}/${m[2]}`;
  if (/^(gpt-\d|o\d)[A-Za-z0-9._-]{0,78}$/i.test(w)) return 'openai/' + w.toLowerCase();
  if (/^claude-[a-z0-9._-]{3,76}$/i.test(w)) return 'anthropic/' + w.toLowerCase();
  return null;
}
const nameForRef = ref => ref.slice(ref.indexOf('/') + 1).toLowerCase().replace(/[^a-z0-9.-]/g, '').slice(0, 40);

// Ask the provider whether this server's key can use the model. Never prints or returns the key.
export async function checkAccess(ref, env = process.env, fetchImpl = globalThis.fetch, labelOf = r => r) {
  const [provider, id] = [ref.slice(0, ref.indexOf('/')), ref.slice(ref.indexOf('/') + 1)];
  const req = provider === 'openai' ? (env.OPENAI_API_KEY ? {url: `https://api.openai.com/v1/models/${encodeURIComponent(id)}`, headers: {authorization: `Bearer ${env.OPENAI_API_KEY}`}} : null)
    : provider === 'anthropic' ? (env.ANTHROPIC_API_KEY ? {url: `https://api.anthropic.com/v1/models/${encodeURIComponent(id)}`, headers: {'x-api-key': env.ANTHROPIC_API_KEY, 'anthropic-version': '2023-06-01'}} : null) : null;
  if (!req) return provider === 'openai' ? {ok: false, reason: 'The server has no OpenAI API key for text models (the phone voice key is OPENAI_API_KEY; it is missing from the gateway). Nothing changed.'}
    : {ok: true, checked: false};
  try {
    const r = await fetchImpl(req.url, {headers: req.headers, signal: AbortSignal.timeout(12000)});
    if (r.status === 200) return {ok: true, checked: true};
    if (r.status === 404) return {ok: false, reason: `${labelOf(ref)} is not available to your ${provider === 'openai' ? 'OpenAI' : 'Anthropic'} account (the API does not list ${id}). Nothing changed.`};
    if (r.status === 401 || r.status === 403) return {ok: false, reason: `The ${provider === 'openai' ? 'OpenAI' : 'Anthropic'} key on the server was refused (${r.status}). Nothing changed.`};
    return {ok: true, checked: false, warning: `could not confirm access (HTTP ${r.status}); switched anyway with a fallback`};
  } catch (e) {
    return {ok: true, checked: false, warning: 'could not reach the provider to confirm access; switched anyway with a fallback'};
  }
}

// Models the provider offers that PROCURATOR does not know yet (/ai new). Chat models only, newest first, no dated snapshots.
const NOT_CHAT = /(audio|realtime|tts|transcribe|whisper|embedding|image|dall-e|moderation|search|computer-use|codex|instruct|babbage|davinci|sora|vision-preview)/i;
export async function discover(known, env = process.env, fetchImpl = globalThis.fetch) {
  const out = [], errors = [];
  const ask = async (provider, url, headers) => {
    try {
      const r = await fetchImpl(url, {headers, signal: AbortSignal.timeout(12000)});
      if (r.status !== 200) { errors.push(`${provider === 'openai' ? 'OpenAI' : 'Anthropic'} answered HTTP ${r.status}`); return; }
      const body = await r.json();
      for (const m of body?.data || []) {
        const id = String(m?.id || ''), ref = provider + '/' + id;
        if (known.has(ref) || /-\d{4}-\d{2}-\d{2}$|-\d{8}$/.test(id) || NOT_CHAT.test(id)) continue;
        if (provider === 'openai' && !/^(gpt-\d|o\d)/.test(id)) continue;
        if (provider === 'anthropic' && !/^claude-/.test(id)) continue;
        const t = typeof m.created === 'number' ? m.created * 1000 : Date.parse(m.created_at || '') || 0;
        out.push({ref, id, name: m.display_name || id, created: t});
      }
    } catch (e) { errors.push(`${provider === 'openai' ? 'OpenAI' : 'Anthropic'} could not be reached`); }
  };
  if (!env.OPENAI_API_KEY) errors.push('no OpenAI key on the gateway');
  if (!env.ANTHROPIC_API_KEY) errors.push('no Anthropic key visible to the plugin');
  await Promise.all([
    env.OPENAI_API_KEY ? ask('openai', 'https://api.openai.com/v1/models', {authorization: `Bearer ${env.OPENAI_API_KEY}`}) : null,
    env.ANTHROPIC_API_KEY ? ask('anthropic', 'https://api.anthropic.com/v1/models?limit=100', {'x-api-key': env.ANTHROPIC_API_KEY, 'anthropic-version': '2023-06-01'}) : null]);
  out.sort((a, b) => b.created - a.created);
  return {models: out, errors};
}

// 0.56.3 (Dec 6: the Anthropic account ran out of credit and the chat's only fallback was another Claude model). A model whose
// fallback is on its own provider gets a second fallback on the other provider, when that provider's key is on the gateway.
export function fallbacksFor(p, presets = PRESETS, env = process.env) {
  const out = [p.fallback];
  if (providerOf(p.ref) === providerOf(p.fallback)) {
    const other = providerOf(p.ref) === 'anthropic' ? (env?.OPENAI_API_KEY ? presets.sol?.ref : null) : (env?.ANTHROPIC_API_KEY ? presets.sonnet?.ref : null);
    if (other && !out.includes(other) && other !== p.ref) out.push(other);
  }
  // 0.57.3 (Dec 10: OpenAI and Anthropic both refused for billing, and every chat reply was "billing problem"): a third provider
  // last, when the gateway has its key. The owner opts in by putting GEMINI_API_KEY on the gateway (see the 0.57.3 deploy steps).
  if (env?.GEMINI_API_KEY && LAST_RESORT && !out.includes(LAST_RESORT) && providerOf(p.ref) !== 'google') out.push(LAST_RESORT);
  return out;
}
export const LAST_RESORT = 'google/gemini-3.8-flash';
export function patchFor(name, config, presets = PRESETS, env = process.env) {
  const p = presets[name];
  const entry = {...(config?.agents?.defaults?.models?.[p.ref] ?? {})};
  entry.alias ??= name;
  entry.params = {...p.params, ...(entry.params ?? {})};
  if (p.runtime && !entry.agentRuntime) entry.agentRuntime = {id: p.runtime};
  const fallbacks = fallbacksFor(p, presets, env);
  const patch = {agents: {entries: {main: {model: {primary: p.ref, fallbacks}}}, defaults: {models: {[p.ref]: entry}}}};
  // 0.59.17: the model before this one, its first fallback, has to be on the gateway's list too.
  if (/^anthropic\//.test(p.fallback) && !config?.agents?.defaults?.models?.[p.fallback] && !patch.agents.defaults.models[p.fallback]) patch.agents.defaults.models[p.fallback] = {params: paramsFor(p.fallback)};
  // An OpenAI fallback this box has not used needs its own entry (runtime and local compaction) and its context cap, as a primary does.
  const openaiRows = () => { const rows = config?.models?.providers?.openai?.models; return patch.models?.providers?.openai?.models || (Array.isArray(rows) ? rows : []); };
  for (const ref of fallbacks.slice(1)) {
    // 0.57.3: the Gemini last resort needs its place on the gateway's model list too (OpenClaw refuses an unlisted model).
    if (providerOf(ref) === 'google') { if (!config?.agents?.defaults?.models?.[ref]) patch.agents.defaults.models[ref] = {alias: 'gflash'}; continue; }
    const [fname, fp] = Object.entries(presets).find(([, x]) => x.ref === ref) || [];
    if (!fp || providerOf(ref) !== 'openai') continue;
    if (!config?.agents?.defaults?.models?.[ref]) patch.agents.defaults.models[ref] = {alias: fname, params: {...fp.params}, ...(fp.runtime ? {agentRuntime: {id: fp.runtime}} : {})};
    const id = ref.slice(ref.indexOf('/') + 1), listed = openaiRows();
    if (!listed.some(r => r?.id === id)) patch.models = {providers: {openai: {models: [...listed, {id, name: id, contextTokens: OPENAI_CONTEXT_CAP}]}}};
  }
  if (providerOf(p.ref) === 'openai') {
    // 0.51.13: whatever an older build saved for this model, it compacts locally (null removes the old threshold), and a model
    // this box has not used before gets its context cap. The whole list is sent and replaced (replacePathsFor).
    entry.params = {...entry.params, responsesServerCompaction: false, responsesCompactEndpoint: false};
    if ('responsesCompactThreshold' in entry.params) entry.params.responsesCompactThreshold = null;
    const id = p.ref.slice(p.ref.indexOf('/') + 1), listed = openaiRows();
    if (!listed.some(r => r?.id === id)) patch.models = {providers: {openai: {models: [...listed, {id, name: id, contextTokens: OPENAI_CONTEXT_CAP}]}}};
  }
  return patch;
}
export const replacePathsFor = patch => ['agents.entries.main.model.fallbacks', ...(patch?.models ? ['models.providers.openai.models'] : [])];

// 0.24.3 (B10): a saved model change restarts the gateway, and this plugin restarts with it, so "Switched" used to arrive
// while commands were still queued for minutes. Now the reply says the change is saved and a restart is under way; "Ready"
// is sent only once the gateway answers again on the new model — by this process if it survives, or by the restarted one
// (a marker file in stateDir carries the pending switch across the restart; renaming it claims it, so Ready is sent once).
// 0.42.0: the same path carries an effort change (kind 'effort'): one confirmation once the gateway answers with it saved.
export class ModelSwitch {
  constructor(gateway, {env = process.env, fetchImpl = globalThis.fetch, defer = fn => setTimeout(fn, 100), verifyTries = 8, verifyDelayMs = 5000,
                        stateDir = null, readyDelayMs = 45000, readyEveryMs = 10000, readyTries = 30, lastModel = null, jobs = null} = {}) {
    this.gateway = gateway; this.env = env; this.fetchImpl = fetchImpl; this.defer = defer; this.verifyTries = verifyTries; this.verifyDelayMs = verifyDelayMs; this.pending = null;
    this.stateDir = stateDir; this.readyDelayMs = readyDelayMs; this.readyEveryMs = readyEveryMs; this.readyTries = readyTries;
    this.lastModel = lastModel;   // () => model of the last reply today (usage meter), or null
    this.jobs = jobs;             // background work (deepwork.mjs): its own effort, shown and set by /effort jobs
  }
  markerPath() { return this.stateDir ? path.join(this.stateDir, 'model-switch-pending.json') : null; }
  addedPath() { return this.stateDir ? path.join(this.stateDir, 'models-added.json') : null; }
  // Models the owner added with /ai PROVIDER/ID (chat only; the broker's packet and Composer choices stay the catalog's).
  added() {
    const f = this.addedPath(); if (!f) return this._added ?? {};
    try { const d = JSON.parse(fs.readFileSync(f, 'utf8')); return d && typeof d === 'object' ? d : {}; } catch { return {}; }
  }
  saveAdded(d) {
    const f = this.addedPath(); if (!f) { this._added = d; return; }
    fs.mkdirSync(path.dirname(f), {recursive: true}); const tmp = f + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(d, null, 1)); fs.renameSync(tmp, f);
  }
  presets() {
    const out = {...PRESETS};
    for (const [name, e] of Object.entries(this.added())) if (!out[name] && e?.ref && !Object.values(out).some(p => p.ref === e.ref)) out[name] = presetFrom(name, {...e, custom: true});
    return out;
  }
  nameOf(ref) { const all = this.presets(); return Object.keys(all).find(k => all[k].ref === ref); }
  labelOf(ref) { const all = this.presets(); return all[this.nameOf(ref)]?.label ?? CATALOG.legacy[ref] ?? ref; }
  // The usage meter records the model as the gateway names it (with or without provider): find the full ref.
  refOf(model) {
    const m = String(model || ''); if (!m) return null; if (m.includes('/')) return m;
    return Object.values(this.presets()).find(p => p.ref.endsWith('/' + m))?.ref ?? Object.keys(CATALOG.legacy).find(r => r.endsWith('/' + m)) ?? m;
  }
  // True when the gateway answers a session read and the saved config shows the change.
  async answersWith(check) {
    try { await this.gateway('sessions.describe', {key: MAIN_SESSION}, 15000); return check((await this.config()).config); } catch { return false; }
  }
  async answersOn(ref) { return this.answersWith(c => currentModel(c).ref === ref); }
  claim() {
    const m = this.markerPath();
    if (!m) return true;
    try { const tmp = m + '.' + process.pid + '.' + Date.now(); fs.renameSync(m, tmp); const v = JSON.parse(fs.readFileSync(tmp, 'utf8')); try { fs.unlinkSync(tmp); } catch {} return v; }
    catch { return null; }
  }
  // Wait for the restart to finish, then send Ready once. Returns the message sent (or null if another process sent it).
  async confirmReady(info) {
    const effort = info.kind === 'effort';
    const p = effort ? null : this.presets()[info.key];
    const check = effort ? (c => (effortOf(c, info.ref) ?? 'default') === info.level) : (c => currentModel(c).ref === p.ref);
    await new Promise(r => setTimeout(r, this.readyDelayMs));
    let ok = false;
    for (let i = 0; i < this.readyTries && !ok; i++) {
      ok = await this.answersWith(check) && (await new Promise(r => setTimeout(r, Math.min(this.readyEveryMs, 3000))), await this.answersWith(check));
      if (!ok) await new Promise(r => setTimeout(r, this.readyEveryMs));
    }
    const claimed = this.claim();
    if (!claimed) return null;
    let msg;
    if (effort) {
      const label = this.labelOf(info.ref);
      msg = ok ? `Ready: ${label} now thinks at ${info.level === 'default' ? 'its own default effort' : info.level + ' effort'} (was ${info.from}). It applies to your chat, background jobs and packets that use ${label}.` +
          (info.override ? `\nThis chat also has a /think setting (${info.override}), which wins over /effort here; send /think default to clear it.` : '')
        : `The effort change for ${label} is saved, but PROCURATOR has not answered normally yet. Replies may still be delayed; send /effort to check.`;
    } else {
      msg = ok ? [`Ready: PROCURATOR is answering again and now uses ${p.label}${info.from ? ` (was ${this.labelOf(info.from)})` : ''}.`, p.note,
        `If ${p.label} fails, it answers with ${fallbacksFor(p, PRESETS, this.env).map(r => this.labelOf(r)).join(', then ')} instead.`, ...(info.notes || []),
        'For a clean start on the new model, send /new. Back to the default: /ai_sonnet'].join('\n')
        : `The switch to ${p.label} is saved, but PROCURATOR has not answered normally yet after its restart. Replies may still be delayed; send /ai to check.`;
    }
    await this.notify(msg, (effort ? 'effort-' : '') + info.key + '-ready').catch(() => {});
    return msg;
  }
  // Called once at startup: finish a switch whose restart interrupted the previous process.
  resume() {
    const m = this.markerPath();
    if (!m || !fs.existsSync(m)) return null;
    let info; try { info = JSON.parse(fs.readFileSync(m, 'utf8')); } catch { try { fs.unlinkSync(m); } catch {} return null; }
    const known = info?.kind === 'effort' ? !!info.ref : !!this.presets()[info?.key];
    if (!known || Date.now() - (info.at || 0) > 3600000) { try { fs.unlinkSync(m); } catch {} return null; }
    return this.confirmReady(info);
  }
  async config() { const r = await this.gateway('config.get', {}); return {config: r?.config ?? r?.parsed ?? {}, hash: r?.hash}; }
  effortLine(config, ref) {
    const p = this.presets()[this.nameOf(ref)], e = effortOf(config, ref);
    return e ? e : `default${p?.defaultEffort ? ` (${p.defaultEffort} for this model)` : ' (the model\'s own)'}`;
  }
  async status() {
    const {config} = await this.config(), cur = currentModel(config), all = this.presets();
    const lines = [`AI model for PROCURATOR: ${this.labelOf(cur.ref)}` + (cur.fallbacks.length ? ` (fallback: ${cur.fallbacks.map(r => this.labelOf(r)).join(', ')})` : ''),
      `Effort: ${this.effortLine(config, cur.ref)} · change with /effort`];
    let last = null; try { last = this.refOf(this.lastModel?.()); } catch { }
    if (last) lines.push(`Last reply today came from: ${this.labelOf(last)}` +
      (last === cur.ref ? '' : `. That is not the chosen model: either it came before the switch, or ${this.labelOf(cur.ref)} is failing and its fallback is answering.`));
    lines.push('', 'Tap to switch (applies from your next message and stays after the nightly reset):');
    for (const [k, p] of Object.entries(all)) lines.push(p.custom ? `/ai ${k} — ${p.label}${p.ref === cur.ref ? ' (current)' : ''}: added by you, price not in the catalog · /ai remove ${k}` : `/ai_${k} — ${p.label}${p.ref === cur.ref ? ' (current)' : ''}: ${p.note}`);
    lines.push('', 'Not listed? /ai new shows what OpenAI and Anthropic offer now; /ai PROVIDER/MODEL-ID (for example /ai openai/gpt-6.2-sol) switches to any model your account has.',
      'Phone calls keep their own voice and summary models. Missions, the morning brief and reminders follow this setting.');
    return lines.join('\n');
  }
  async newModels() {
    const known = new Set([...Object.values(this.presets()).map(p => p.ref), ...Object.keys(CATALOG.legacy)]);
    const {models, errors} = await discover(known, this.env, this.fetchImpl);
    const lines = models.length ? ['Models your accounts offer that /ai does not list yet (newest first):', ...models.slice(0, 10).map(m => `/ai ${m.ref}${m.name !== m.id ? ' — ' + m.name : ''}`),
      '', 'Sending one of those lines checks access, switches the chat to it and adds it to /ai. Its price stays unknown to PROCURATOR until it is added to model-catalog.json, which also makes it a choice for packets and the Composer.']
      : ['Nothing new: every chat model your keys list is already in /ai.'];
    if (errors.length) lines.push('', 'Not checked: ' + errors.join('; ') + '.');
    return lines.join('\n');
  }
  removeAdded(name) {
    const d = this.added(), k = String(name ?? '').trim().toLowerCase();
    if (!d[k]) return `No model you added is called "${name}". /ai lists them.`;
    delete d[k]; this.saveAdded(d);
    return `Removed ${k} from /ai. If the chat uses it now, it keeps doing so until you switch (/ai_sonnet).`;
  }
  // Nov 5 live test: awaiting config.patch inside the command handler timed out after 30 s. The gateway applies a
  // config write only after in-flight work settles, and this command was that work. So the handler checks access,
  // replies at once, and applies the change in the background, then confirms by reading the saved config back.
  async switchTo(name) {
    let key = String(name ?? '').trim().toLowerCase();
    const all = this.presets();
    let added = null;
    if (!all[key]) {
      const ref = parseModelId(name);
      if (!ref) return `Unknown model "${name}". Choices: ${Object.keys(all).join(', ')}. Send /ai to see them, or /ai new for models not listed yet.`;
      const known = Object.keys(all).find(k => all[k].ref === ref);
      if (known) key = known;
      else { key = nameForRef(ref); added = {ref, label: ref.slice(ref.indexOf('/') + 1)}; }
    }
    if (this.pending) return `Still applying an earlier change; I'll confirm here in a moment.`;
    const p = added ? presetFrom(key, {...added, custom: true}) : all[key];
    const {config} = await this.config();
    const cur = currentModel(config);
    // 0.56.3: "already" only when its fallbacks are the ones it would get now, so /ai_sonnet on an older box adds the second one.
    if (cur.ref === p.ref && cur.explicit && JSON.stringify(cur.fallbacks) === JSON.stringify(fallbacksFor(p, all, this.env))) return `PROCURATOR already uses ${p.label}.`;
    const access = await checkAccess(p.ref, this.env, this.fetchImpl, r => added ? added.label : this.labelOf(r));
    if (!access.ok) return `Not switched: ${access.reason}`;
    if (added && !access.checked) return `Not switched: I could not confirm that your ${providerOf(p.ref) === 'openai' ? 'OpenAI' : 'Anthropic'} account has ${added.label}, and a new model is added only once confirmed. Try again in a minute.`;
    if (added) { const d = this.added(); d[key] = added; this.saveAdded(d); }
    this.pending = key;
    this.lastApply = new Promise(resolve => this.defer(() => {
      this.apply(key, cur, access)
        .catch(e => `Model switch to ${p.label} failed: ${String(e?.message || e).slice(0, 200)}. Send /ai to see the current model.`)
        .then(msg => this.notify(msg, key).catch(() => {}).then(() => msg))
        .finally(() => { this.pending = null; })
        .then(resolve);
    }));
    return `Switching PROCURATOR to ${p.label}${access.checked ? ' (your account has access)' : ''}${added ? ' and adding it to /ai' : ''}… I'll confirm here in a few seconds.`;
  }
  async apply(key, cur, access) {
    const all = this.presets(), p = all[key];
    let error;
    try {
      const {config, hash} = await this.config();
      const patch = patchFor(key, config, all, this.env);
      // No note: the gateway keeps one for its next restart, days later if need be, posts it in the chat ("Gateway restart config-patch ok … /ai
      // terra") and wakes the assistant, which then reports an old switch as the current model (Dec 27). Without a note it drops it in silence.
      await this.gateway('config.patch', {raw: JSON.stringify(patch), ...(hash ? {baseHash: hash} : {}), replacePaths: replacePathsFor(patch)}, 180000);
    } catch (e) { error = e; }
    // Whatever the patch call returned, the saved config decides.
    let now = null;
    for (let i = 0; i < this.verifyTries; i++) {
      try { now = currentModel((await this.config()).config); if (now.ref === p.ref) break; } catch {}
      await new Promise(r => setTimeout(r, this.verifyDelayMs));
    }
    if (now?.ref !== p.ref) return `Model switch to ${p.label} did not take effect${error ? ` (${String(error.message || error).slice(0, 160)})` : ''}. PROCURATOR still uses ${this.labelOf(now?.ref ?? cur.ref)}.`;
    const pin = await this.clearPin();
    const notes = [...(access.warning ? ['Note: ' + access.warning + '.'] : []),
      ...(pin ? [] : ['This chat may still be pinned to an earlier /model choice; send /model default if replies keep using it.'])];
    const info = {key, from: cur.ref, at: Date.now(), notes};
    this.writeMarker(info);
    this.ready = this.confirmReady(info).catch(() => null);
    return [`Saved: PROCURATOR will use ${p.label} (was ${this.labelOf(cur.ref)}).`,
      'It restarts to load the new model, so replies and commands can pause for a few minutes. I\'ll send "Ready" here when it answers again.'].join('\n');
  }
  writeMarker(info) {
    const m = this.markerPath();
    if (m) try { fs.mkdirSync(path.dirname(m), {recursive: true}); fs.writeFileSync(m, JSON.stringify(info)); } catch {}
  }

  // ---- Effort (0.42.0) ----
  // /effort shows every model's setting; /effort LEVEL sets it for the chat's model; /effort LEVEL NAME for another model;
  // /effort default removes it (the model's own default). Saved as agents.defaults.models[ref].params.thinking, which
  // OpenClaw sends as the provider's effort (OpenAI reasoning.effort, Anthropic output_config.effort). A /think in this
  // chat still wins over it for the chat (OpenClaw's order); /effort says so when it sees one.
  async sessionThink() {
    try {
      const s = (await this.gateway('sessions.describe', {key: MAIN_SESSION}, 15000))?.session ?? {};
      const k = Object.keys(s).find(x => /^(thinking|thinkingLevel|thinkLevel|think)$/i.test(x));
      const v = k ? s[k] : null;
      return v && typeof v === 'string' && !CLEAR.has(v) ? v : null;
    } catch { return null; }
  }
  async effortStatus() {
    const {config} = await this.config(), cur = currentModel(config), all = this.presets();
    const other = Object.keys(all).find(k => all[k].ref !== cur.ref) || 'opus';
    const lines = ['Effort is how hard the model thinks before it answers: higher is more careful, slower and uses more output tokens.', '',
      `Chat model ${this.labelOf(cur.ref)}: ${this.effortLine(config, cur.ref)}`];
    const think = await this.sessionThink();
    if (think) lines.push(`This chat also has /think ${think}, which wins here. /think default clears it.`);
    if (this.jobs) lines.push(`Background jobs: ${this.jobs.effortLabel()}`, ...(this.jobs.effortNote ? [this.jobs.effortNote()] : []));
    lines.push('', 'Saved per model:');
    for (const p of Object.values(all)) lines.push(`${p.label}: ${this.effortLine(config, p.ref)}`);
    lines.push('', `Set: /effort ${EFFORTS.join('|')} (chat model) · /effort high ${other} (another model) · /effort jobs high (background jobs only) · /effort default`,
      'Speed tip: low or medium keeps chat replies quick; background jobs can think harder (/effort jobs high) without slowing the chat.');
    return lines.join('\n');
  }
  async setEffort(args) {
    const parts = String(args ?? '').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return this.effortStatus();
    if (parts.some(x => x.toLowerCase() === 'jobs')) {
      if (!this.jobs) return 'Background jobs are not available here.';
      const lvl = normalizeEffort(parts.find(x => x.toLowerCase() !== 'jobs'));
      if (!lvl) return `Use /effort jobs ${EFFORTS.join('|')} or /effort jobs default.`;
      this.jobs.setEffort(lvl === 'default' ? null : lvl);
      return lvl === 'default' ? 'Background jobs now think at the same effort as their model (see /effort).'
        : `Background jobs now think at ${lvl} effort; your chat is unchanged. New work sessions use it; one already running finishes as it started.`;
    }
    let level = normalizeEffort(parts[0]), target = parts[1];
    if (!level && normalizeEffort(parts[1])) { level = normalizeEffort(parts[1]); target = parts[0]; }
    if (!level) return `Unknown effort "${parts[0]}". Levels: ${EFFORTS.join(', ')}, or default. /effort shows the current settings.`;
    const all = this.presets(), {config} = await this.config(), cur = currentModel(config);
    const ref = target ? (all[String(target).toLowerCase()]?.ref ?? parseModelId(target)) : cur.ref;
    if (!ref) return `Unknown model "${target}". Choices: ${Object.keys(all).join(', ')}.`;
    const p = all[this.nameOf(ref)];
    if (level !== 'default' && p && !p.efforts.includes(level)) return `${p.label} does not accept ${level} effort. It accepts: ${p.efforts.join(', ')}.`;
    if (level === 'default' && EFFORT_NAMED.test(ref)) level = p?.defaultEffort || 'medium';
    const before = effortOf(config, ref) ?? 'default';
    if (before === level) return `${this.labelOf(ref)} already uses ${level === 'default' ? 'its default effort' : level + ' effort'}.`;
    if (this.pending) return 'Still applying an earlier change; try again in a minute.';
    this.pending = 'effort';
    const label = this.labelOf(ref), override = cur.ref === ref ? await this.sessionThink() : null;
    this.lastApply = new Promise(resolve => this.defer(() => {
      this.applyEffort(ref, level, before, override)
        .catch(e => `Effort change for ${label} failed: ${String(e?.message || e).slice(0, 200)}. Nothing else changed.`)
        .then(msg => msg ? this.notify(msg, 'effort').catch(() => {}).then(() => msg) : msg)
        .finally(() => { this.pending = null; })
        .then(resolve);
    }));
    return `Setting ${label} to ${level === 'default' ? 'its default effort' : level + ' effort'}… I'll confirm here when it is active.`;
  }
  async applyEffort(ref, level, before, override) {
    let error;
    try {
      const {hash} = await this.config();
      // JSON merge patch: null removes the key, which leaves the model's own default.
      await this.gateway('config.patch', {raw: JSON.stringify({agents: {defaults: {models: {[ref]: {params: {thinking: level === 'default' ? null : level}}}}}}), ...(hash ? {baseHash: hash} : {})}, 180000);      // no note, as above
    } catch (e) { error = e; }
    let saved = null;
    for (let i = 0; i < this.verifyTries; i++) {
      try { saved = effortOf((await this.config()).config, ref) ?? 'default'; if (saved === level) break; } catch {}
      await new Promise(r => setTimeout(r, this.verifyDelayMs));
    }
    if (saved !== level) return `The effort change for ${this.labelOf(ref)} did not take effect${error ? ` (${String(error.message || error).slice(0, 160)})` : ''}. It still uses ${saved ?? before}.`;
    const info = {kind: 'effort', key: this.nameOf(ref) || nameForRef(ref), ref, level, from: before, override, at: Date.now()};
    this.writeMarker(info);
    this.ready = this.confirmReady(info).catch(() => null);
    return null;   // one message only: Ready, once the gateway answers with it saved
  }
  async notify(message, key) {
    let accountId;
    try { const s = (await this.gateway('sessions.describe', {key: MAIN_SESSION}))?.session; const r = s?.deliveryContext; if ((r?.channel ?? s?.lastChannel) === 'telegram' && String(r?.to ?? s?.lastTo ?? '').replace(/^telegram:/, '') === OWNER) accountId = r?.accountId; } catch {}
    await this.gateway('send', {channel: 'telegram', to: OWNER, ...(accountId ? {accountId} : {}), message, idempotencyKey: `procurator-ai:${key}:${Date.now()}`});
  }
  async clearPin() { try { await this.gateway('sessions.patch', {key: MAIN_SESSION, model: null}, 60000); return true; } catch { return false; } }
}

// 0.24.0: two more choices, kept by the broker (web/model_settings.py) because the broker runs them:
//   /ai composer MODEL  the Packet Composer (default Claude Sonnet)
//   /ai packets MODEL   packet work sessions for packets WITHOUT their own Model line (default main = the chat's /ai model)
// MODEL is a catalog name (model-catalog.json) or main. A packet's own Model line (/mission model NAME MODEL) always wins.
export const SCOPES = {composer: 'Packet Composer', packets: 'Packet work sessions (packets without their own Model)'};
const scopeChoices = () => [...Object.keys(PRESETS), 'main'];
export async function scopedStatus(call) {
  try {
    const d = await call('model_settings', {}, true);
    return ['', `${SCOPES.packets}: ${d.packets.label} — /ai packets MODEL`, `${SCOPES.composer}: ${d.composer.label} — /ai composer MODEL`,
      `MODEL: ${scopeChoices().join(' · ')} (main = same as the chat). A packet's own Model line always wins (/mission model NAME MODEL).`].join('\n');
  } catch { return ''; }
}
export async function switchScope(call, scope, name, env = process.env, fetchImpl = globalThis.fetch) {
  const key = String(name ?? '').trim().toLowerCase();
  if (!key) return (await scopedStatus(call)).trim();
  if (key !== 'main' && !PRESETS[key]) return `Unknown model "${name}". Choices for ${SCOPES[scope]}: ${scopeChoices().join(', ')}.`;
  if (key !== 'main') {
    const access = await checkAccess(PRESETS[key].ref, env, fetchImpl, () => PRESETS[key].label);
    if (!access.ok) return `Not switched: ${access.reason}`;
    // The Composer is called by the server's browser broker, not the gateway: it needs its own OpenAI key for GPT models.
    if (scope === 'composer' && PRESETS[key].ref.startsWith('openai/')) {
      const now = await call('model_settings', {}, true).catch(() => null);
      if (now?.keys && !now.keys.openai) return `Not switched: the Packet Composer runs on the server's broker, which has no OpenAI key yet. Add it once on the dashboard (Settings › API keys › OpenAI), then send /ai composer ${key} again.`;
    }
  }
  const d = await call('model_settings', {set: {[scope]: key}}, true);
  const label = d[scope].label;
  return scope === 'packets'
    ? `${SCOPES.packets} now use ${label}. Packets with their own Model line keep it.` + (key === 'main' ? '' : ' They now run in their own session (not your chat); a browser task one of them starts continues in your main chat after you approve it, as for packets with a Model line.')
    : `The Packet Composer now uses ${label} for new replies (a session can still pick its own model on its page).`;
}

export function registerModelSwitch(api, models, ownerContext, call = null) {
  const run = fn => async ctx => { try { ownerContext(ctx); return {text: await fn(ctx)}; } catch (e) { return {text: 'Model switch failed: ' + String(e?.message || e) + ' Nothing else changed; /ai shows the current model.'}; } };
  api.registerCommand?.({name: 'ai', description: 'Show or switch AI models: /ai, /ai NAME (chat) · /ai new · /ai openai/MODEL-ID · /ai effort LEVEL · /ai packets MODEL · /ai composer MODEL', channels: ['telegram'], requireAuth: true, acceptsArgs: true,
    handler: run(async ctx => {
      const parts = String(ctx.args ?? '').trim().split(/\s+/).filter(Boolean);
      const first = (parts[0] || '').toLowerCase();
      if (call && first && SCOPES[first]) return switchScope(call, first, parts[1], models.env, models.fetchImpl);
      if (first === 'new' || first === 'latest') return models.newModels();
      if (first === 'effort') return models.setEffort(parts.slice(1).join(' '));
      if (first === 'remove' && parts[1]) return models.removeAdded(parts[1]);
      if (parts[0]) return models.switchTo(parts[0]);
      return (await models.status()) + (call ? await scopedStatus(call) : '');
    })});
  for (const [k, p] of Object.entries(PRESETS)) api.registerCommand?.({name: 'ai_' + k, description: 'Switch the AI model to ' + p.label, channels: ['telegram'], requireAuth: true, acceptsArgs: false,
    handler: run(() => models.switchTo(k))});
  // /effort is the short form of /ai effort; registered on its own so a name clash on some gateway cannot take /ai down.
  try {
    api.registerCommand?.({name: 'effort', description: 'How hard the AI thinks: /effort, /effort low|medium|high|xhigh|max [MODEL], /effort jobs LEVEL, /effort default', channels: ['telegram'], requireAuth: true, acceptsArgs: true,
      handler: async ctx => { try { ownerContext(ctx); return {text: await models.setEffort(ctx.args)}; } catch (e) { return {text: 'Effort change failed: ' + String(e?.message || e)}; } }});
  } catch (e) { console.warn('[procurator-web] /effort not registered (use /ai effort): ' + (e?.message || e)); }
  return models;
}
