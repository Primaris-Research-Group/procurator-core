import {test} from 'node:test';
import assert from 'node:assert/strict';
import {PRESETS, ModelSwitch, registerModelSwitch, checkAccess, patchFor, fallbacksFor, currentModel, replacePathsFor, OPENAI_CONTEXT_CAP} from './models.mjs';

const baseConfig = () => ({agents: {defaults: {model: {primary: 'anthropic/claude-sonnet-5-6'}, models: {'anthropic/claude-sonnet-5-6': {params: {cacheRetention: 'short', anthropicServerCompaction: true, anthropicCompactThreshold: 80000}}}},
  entries: {main: {workspace: '/w', params: {cacheRetention: 'long'}}, phone: {model: 'anthropic/claude-sonnet-5-6'}}}});
function fixture({status = 200, env = {OPENAI_API_KEY: 'sk-test', ANTHROPIC_API_KEY: 'ak-test'}, config = baseConfig()} = {}) {
  const calls = [], fetched = [];
  let cfg = config;
  const gateway = async (method, params, timeoutMs) => {
    calls.push([method, params, timeoutMs]);
    if (method === 'config.get') return {config: cfg, hash: 'h1'};
    if (method === 'config.patch') { const p = JSON.parse(params.raw); cfg = {...cfg, agents: {...cfg.agents, entries: {...cfg.agents.entries, main: {...cfg.agents.entries.main, ...p.agents.entries.main}}}}; return {ok: true}; }
    return {ok: true};
  };
  const fetchImpl = async (url, opts) => { fetched.push([url, opts]); return {status}; };
  const models = new ModelSwitch(gateway, {env, fetchImpl, defer: fn => fn(), verifyTries: 2, verifyDelayMs: 1, readyDelayMs: 1, readyEveryMs: 1, readyTries: 2});
  return {calls, fetched, models, cfg: () => cfg, sent: () => calls.filter(c => c[0] === 'send').map(c => c[1].message)};
}

test('status shows the current model, the four choices as one-tap commands, and what is not affected', async () => {
  const {models} = fixture();
  const s = await models.status();
  assert.match(s, /AI model for PROCURATOR: Claude Sonnet 5\.6/);
  for (const k of ['sonnet', 'opus', 'sol', 'terra']) assert.match(s, new RegExp('/ai_' + k + ' — '));
  assert.match(s, /\/ai_sonnet — Claude Sonnet 5\.6 \(current\)/);
  assert.match(s, /Phone calls keep their own voice/);
  assert.ok(!/`/.test(s), 'no backticks in Telegram');
});

test('switching to Opus checks access, writes the main agent default with a fallback, keeps cost settings, clears the chat pin', async () => {
  const {models, calls, fetched, cfg, sent} = fixture();
  const reply = await models.switchTo('Opus');
  assert.match(reply, /Switching PROCURATOR to Claude Opus 5\.6 \(your account has access\)… I'll confirm here/);
  const out = await models.lastApply;
  // 0.24.3 (B10): saved first, with the restart said plainly; Ready only after the gateway answers on the new model.
  assert.match(out, /^Saved: PROCURATOR will use Claude Opus 5\.6 \(was Claude Sonnet 5\.6\)\.\nIt restarts to load the new model/);
  assert.doesNotMatch(out, /Switched|^Ready|now uses/m);
  assert.equal(sent()[0], out, 'the saved notice arrives as its own Telegram message');
  const ready = await models.ready;
  assert.match(ready, /^Ready: PROCURATOR is answering again and now uses Claude Opus 5\.6 \(was Claude Sonnet 5\.6\)/);
  assert.match(ready, /If Claude Opus 5\.6 fails, it answers with Claude Opus 5\.5, then GPT-6\.2 Sol/);
  assert.equal(sent()[1], ready);
  assert.equal(calls.find(c => c[0] === 'send')[1].to, '100000001');
  assert.equal(calls.find(c => c[0] === 'config.patch')[2], 180000, 'long timeout for the write');
  assert.equal(fetched[0][0], 'https://api.anthropic.com/v1/models/claude-opus-5-6');
  const patch = calls.find(c => c[0] === 'config.patch')[1];
  assert.equal('note' in patch, false, 'the gateway would post a note in the chat at its next restart and wake the assistant');
  assert.equal(patch.baseHash, 'h1'); assert.deepEqual(patch.replacePaths, ['agents.entries.main.model.fallbacks', 'models.providers.openai.models']);   // 0.56.3: the OpenAI fallback's context row
  const body = JSON.parse(patch.raw);
  assert.deepEqual(body.agents.entries.main.model, {primary: 'anthropic/claude-opus-5-6', fallbacks: ['anthropic/claude-opus-5-5', 'openai/gpt-6.2-sol']});   // 0.56.3: a second fallback on the other provider
  assert.deepEqual(body.agents.defaults.models['anthropic/claude-opus-5-6'].params, {anthropicServerCompaction: true, anthropicCompactThreshold: 80000, thinking: 'medium'});
  assert.equal(body.agents.entries.phone, undefined, 'phone agent untouched');
  assert.equal(body.agents.defaults.model, undefined, 'global default untouched (cost and voice scripts keep working)');
  assert.deepEqual(calls.find(c => c[0] === 'sessions.patch')[1], {key: 'agent:main:main', model: null});
  assert.equal(currentModel(cfg()).ref, 'anthropic/claude-opus-5-6');
  assert.match(await models.switchTo('opus'), /already uses Claude Opus 5\.6/);
});

test('GPT models run on the OpenClaw runtime with OpenAI compaction, and refuse cleanly when the account lacks them', async () => {
  const p = patchFor('sol', baseConfig());
  // 0.51.13: local compaction and a context cap, not server-side compaction at 80,000 (the per-call cache rewrite of Nov 26).
  assert.deepEqual(p.agents.defaults.models['openai/gpt-6.2-sol'], {alias: 'sol', params: {responsesServerCompaction: false, responsesCompactEndpoint: false}, agentRuntime: {id: 'openclaw'}});
  assert.equal(OPENAI_CONTEXT_CAP, 130000);
  assert.deepEqual(p.models, {providers: {openai: {models: [{id: 'gpt-6.2-sol', name: 'gpt-6.2-sol', contextTokens: 130000}]}}});
  assert.deepEqual(replacePathsFor(p), ['agents.entries.main.model.fallbacks', 'models.providers.openai.models']);
  // A model this box already lists keeps the list as it is; settings an older build saved are turned off and the threshold removed.
  const listed = {...baseConfig(), models: {providers: {openai: {models: [{id: 'gpt-6.1-terra', name: 'gpt-6.1-terra', contextTokens: 130000}, {id: 'gpt-6.2-sol', name: 'Sol', contextTokens: 90000}]}}}};
  listed.agents.defaults.models['openai/gpt-6.2-sol'] = {alias: 'sol', params: {responsesServerCompaction: true, responsesCompactThreshold: 80000, thinking: 'high'}};
  const q = patchFor('sol', listed);
  assert.equal(q.models, undefined); assert.deepEqual(replacePathsFor(q), ['agents.entries.main.model.fallbacks']);
  assert.deepEqual(q.agents.defaults.models['openai/gpt-6.2-sol'].params, {responsesServerCompaction: false, responsesCompactEndpoint: false, responsesCompactThreshold: null, thinking: 'high'});
  const other = patchFor('sol', {...baseConfig(), models: {providers: {openai: {models: [{id: 'gpt-6.1-terra', name: 'gpt-6.1-terra', contextTokens: 130000}]}}}});
  assert.deepEqual(other.models.providers.openai.models.map(r => r.id), ['gpt-6.1-terra', 'gpt-6.2-sol'], 'the rows already there are sent back with the new one');
  const opus = patchFor('opus', baseConfig());
  assert.equal(opus.models, undefined); assert.deepEqual(opus.agents.defaults.models['anthropic/claude-opus-5-6'].params, {anthropicServerCompaction: true, anthropicCompactThreshold: 80000, thinking: 'medium'});
  const missing = fixture({status: 404});
  assert.match(await missing.models.switchTo('terra'), /Not switched: GPT-6\.1 Terra is not available to your OpenAI account/);
  assert.equal(missing.calls.some(c => c[0] === 'config.patch'), false, 'nothing written');
  const refused = fixture({status: 401});
  assert.match(await refused.models.switchTo('sol'), /OpenAI key on the server was refused \(401\)/);
  const nokey = fixture({env: {}});
  assert.match(await nokey.models.switchTo('sol'), /no OpenAI API key/);
  const ok = fixture();
  await ok.models.switchTo('sol');
  await ok.models.lastApply; assert.match(await ok.models.ready, /now uses GPT-6\.2 Sol/);
  assert.equal(ok.fetched[0][0], 'https://api.openai.com/v1/models/gpt-6.2-sol');
  assert.equal(ok.fetched[0][1].headers.authorization, 'Bearer sk-test');
});

test('an unreachable provider does not block the switch but says so; unknown names change nothing', async () => {
  const r = await checkAccess('openai/gpt-6.1-sol', {OPENAI_API_KEY: 'x'}, async () => { throw new Error('offline'); });
  assert.equal(r.ok, true); assert.match(r.warning, /could not reach/);
  assert.deepEqual(await checkAccess('anthropic/claude-opus-5-6', {}, async () => { throw new Error('no'); }), {ok: true, checked: false});
  const {models, calls} = fixture();
  assert.match(await models.switchTo('gpt4'), /Unknown model "gpt4"/);
  assert.equal(calls.length, 0);
});

test('commands are owner-only: /ai, /ai NAME and one-tap /ai_NAME', async () => {
  const {models} = fixture();
  const cmds = [];
  registerModelSwitch({registerCommand: c => cmds.push(c)}, models, ctx => { if (!ctx.owner) throw new Error('Only the owner.'); });
  assert.deepEqual(cmds.map(c => c.name), ['ai', 'ai_sonnet', 'ai_opus', 'ai_fable', 'ai_sol', 'ai_astra', 'ai_terra', 'ai_haiku', 'effort']);
  assert.match((await cmds[0].handler({owner: false})).text, /Only the owner/);
  assert.match((await cmds[0].handler({owner: true, args: ''})).text, /AI model for PROCURATOR/);
  assert.match((await cmds[0].handler({owner: true, args: 'opus'})).text, /Switching PROCURATOR to Claude Opus 5\.6/);
  await models.lastApply; assert.match(await models.ready, /now uses Claude Opus 5\.6/);
  assert.match((await cmds[1].handler({owner: true})).text, /Switching PROCURATOR to Claude Sonnet 5\.6/);
  await models.lastApply; assert.match(await models.ready, /now uses Claude Sonnet 5\.6/);
  assert.equal(Object.keys(PRESETS).length, 7);   // 0.57.5: + haiku
});

test('a patch call that times out is judged by the saved config: applied = success, not applied = clear failure', async () => {
  // Live Nov 5: config.patch timed out after 30 s but may have been saved.
  let cfg = baseConfig(); const sends = [];
  const applied = new ModelSwitch(async (m, p) => {
    if (m === 'config.get') return {config: cfg, hash: 'h'};
    if (m === 'config.patch') { cfg = {...cfg, agents: {...cfg.agents, entries: {...cfg.agents.entries, main: {model: {primary: 'openai/gpt-6.1-terra', fallbacks: ['anthropic/claude-sonnet-5-6']}}}}}; throw new Error('gateway timeout after 180000ms'); }
    if (m === 'send') sends.push(p.message);
    return {};
  }, {env: {OPENAI_API_KEY: 'k'}, fetchImpl: async () => ({status: 200}), defer: fn => fn(), verifyTries: 2, verifyDelayMs: 1});
  await applied.switchTo('terra');
  await applied.lastApply; assert.match(await applied.ready, /now uses GPT-6\.1 Terra/);
  let cfg2 = baseConfig();
  const lost = new ModelSwitch(async (m) => { if (m === 'config.get') return {config: cfg2, hash: 'h'}; if (m === 'config.patch') throw new Error('gateway timeout'); return {}; },
    {env: {OPENAI_API_KEY: 'k'}, fetchImpl: async () => ({status: 200}), defer: fn => fn(), verifyTries: 2, verifyDelayMs: 1});
  await lost.switchTo('terra');
  assert.match(await lost.lastApply, /did not take effect \(gateway timeout\)\. PROCURATOR still uses Claude Sonnet 5\.6/);
  assert.equal(lost.pending, null, 'a later switch is not blocked');
});

test('0.24.0: /ai packets and /ai composer set the broker\'s choices (owner-only, access-checked); bare /ai shows all three', async () => {
  const {models} = fixture();
  const cmds = [], calls = [];
  let state = {composer: {model: 'sonnet', label: 'Claude Sonnet 5.6'}, packets: {model: 'main', label: 'same as the chat (/ai)'}};
  const labels = {sonnet: 'Claude Sonnet 5.6', opus: 'Claude Opus 5.6', sol: 'GPT-6.1 Sol', terra: 'GPT-6.1 Terra', main: 'same as the chat (/ai)'};
  const call = async (a, args, p) => { calls.push([a, args, p]); if (args?.set) for (const [k, v] of Object.entries(args.set)) state = {...state, [k]: {model: v, label: labels[v]}}; return state; };
  registerModelSwitch({registerCommand: c => cmds.push(c)}, models, ctx => { if (!ctx.owner) throw new Error('Only the owner.'); }, call);
  const ai = cmds[0];
  assert.match((await ai.handler({owner: false, args: 'packets sonnet'})).text, /Only the owner/);
  assert.equal(calls.length, 0);
  const s = (await ai.handler({owner: true, args: ''})).text;
  assert.match(s, /AI model for PROCURATOR/); assert.match(s, /Packet work sessions .*: same as the chat/); assert.match(s, /Packet Composer: Claude Sonnet 5\.6/);
  assert.match((await ai.handler({owner: true, args: 'packets sonnet'})).text, /now use Claude Sonnet 5\.6/);
  assert.deepEqual(calls.at(-1), ['model_settings', {set: {packets: 'sonnet'}}, true]);
  assert.match((await ai.handler({owner: true, args: 'composer opus'})).text, /Packet Composer now uses Claude Opus 5\.6/);
  assert.match((await ai.handler({owner: true, args: 'packets main'})).text, /same as the chat/);
  assert.match((await ai.handler({owner: true, args: 'composer gpt4'})).text, /Unknown model "gpt4"/);
  assert.match((await ai.handler({owner: true, args: 'composer'})).text, /Packet Composer: Claude Opus 5\.6/);
  // The chat switch is untouched by the scoped forms.
  assert.match((await ai.handler({owner: true, args: 'terra'})).text, /Switching PROCURATOR to GPT-6\.1 Terra/);
});

test('0.24.1: a GPT Composer needs the broker\'s own OpenAI key', async () => {
  const {models} = fixture();
  const cmds = [];
  let keys = {anthropic: true, openai: false};
  const call = async (a, args) => ({composer: {model: 'sonnet', label: 'Claude Sonnet 5.6'}, packets: {model: 'main', label: 'same as the chat (/ai)'}, keys, ...(args?.set ? {composer: {model: args.set.composer, label: 'GPT-6.1 Terra'}} : {})});
  registerModelSwitch({registerCommand: c => cmds.push(c)}, models, () => {}, call);
  assert.match((await cmds[0].handler({owner: true, args: 'composer terra'})).text, /Settings › API keys › OpenAI/);
  assert.match((await cmds[0].handler({owner: true, args: 'packets terra'})).text, /now use/);      // packet sessions run in the gateway, which has the key
  keys = {anthropic: true, openai: true};
  assert.match((await cmds[0].handler({owner: true, args: 'composer terra'})).text, /Packet Composer now uses GPT-6\.1 Terra/);
});

test('0.24.3: a restart that ends the process is finished by the next one, and Ready is sent exactly once', async () => {
  const fs = await import('node:fs'), os = await import('node:os'), path = await import('node:path');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'models-'));
  const a = fixture();a.models.stateDir = dir;
  await a.models.switchTo('opus');await a.models.lastApply;
  // A second process (after the restart) starts while the first is still waiting: only one Ready goes out.
  const b = fixture({config: a.cfg()});b.models.stateDir = dir;
  const [x, y] = await Promise.all([a.models.ready, b.models.resume()]);
  assert.equal([x, y].filter(Boolean).length, 1);
  assert.equal([...a.sent(), ...b.sent()].filter(m => /^Ready:/.test(m)).length, 1);
  assert.equal(fs.existsSync(path.join(dir, 'model-switch-pending.json')), false);
  assert.equal(b.models.resume(), null, 'nothing pending any more');
});

// ---- 0.42.0: one catalog, any model, discovery, effort ----
import {loadCatalog, effortOf, normalizeEffort, parseModelId, discover, EFFORTS} from './models.mjs';

// RFC 7396 JSON merge patch (null deletes), as the gateway applies config.patch.
function merge(target, patch) {
  if (!patch || typeof patch !== 'object' || Array.isArray(patch)) return patch;
  const out = (target && typeof target === 'object' && !Array.isArray(target)) ? {...target} : {};
  for (const [k, v] of Object.entries(patch)) { if (v === null) delete out[k]; else out[k] = merge(out[k], v); }
  return out;
}
function fixture2({status = 200, env = {OPENAI_API_KEY: 'sk-test', ANTHROPIC_API_KEY: 'ak-test'}, config = baseConfig(), session = {}, list = null, stateDir = null, jobs = null, lastModel = null} = {}) {
  const calls = [], fetched = [];
  let cfg = config;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'config.get') return {config: cfg, hash: 'h1'};
    if (method === 'config.patch') { cfg = merge(cfg, JSON.parse(params.raw)); return {ok: true}; }
    if (method === 'sessions.describe') return {session};
    return {ok: true};
  };
  const fetchImpl = async (url, opts) => {
    fetched.push([url, opts]);
    if (list && /\/v1\/models(\?|$)/.test(url)) { const which = url.includes('openai') ? list.openai : list.anthropic; return {status: which ? 200 : 500, json: async () => ({data: which || []})}; }
    return {status};
  };
  const models = new ModelSwitch(gateway, {env, fetchImpl, defer: fn => fn(), verifyTries: 2, verifyDelayMs: 1, readyDelayMs: 1, readyEveryMs: 1, readyTries: 2, stateDir, jobs, lastModel});
  return {calls, fetched, models, cfg: () => cfg, sent: () => calls.filter(c => c[0] === 'send').map(c => c[1].message)};
}
const tmpdir = async () => { const fs = await import('node:fs'), os = await import('node:os'), path = await import('node:path'); return fs.mkdtempSync(path.join(os.tmpdir(), 'models42-')); };

test('0.42.0: the catalog is the one list: GPT-6.2 Sol, GPT-6.3 Astra and Claude Fable 5.2 are offered with prices, fallbacks and effort levels', () => {
  assert.equal(PRESETS.sol.ref, 'openai/gpt-6.2-sol'); assert.equal(PRESETS.sol.label, 'GPT-6.2 Sol');
  assert.equal(PRESETS.astra.ref, 'openai/gpt-6.3-astra'); assert.deepEqual(PRESETS.astra.price, [8, 40]);
  assert.equal(PRESETS.fable.ref, 'anthropic/claude-fable-5-2'); assert.equal(PRESETS.fable.fallback, 'anthropic/claude-opus-5-6');
  assert.equal(PRESETS.terra.ref, 'openai/gpt-6.1-terra');
  for (const [k, p] of Object.entries(PRESETS)) {
    assert.ok(p.fallback && p.fallback !== p.ref, k + ' has a different model as fallback');
    assert.ok(p.efforts.length && p.efforts.every(e => EFFORTS.includes(e)), k + ' efforts');
    assert.match(p.note, /\$[\d.]+ in \/ \$[\d.]+ out per million tokens/);
    if (p.ref.startsWith('openai/')) { assert.equal(p.runtime, 'openclaw'); assert.deepEqual(p.params, {responsesServerCompaction: false, responsesCompactEndpoint: false}); assert.match(p.note, /OpenAI account/); }
    else assert.ok(p.params.anthropicServerCompaction);
  }
  assert.ok(!PRESETS.sol.efforts.includes('none'), 'GPT-6.2 rejects reasoning effort none');
});

test('0.42.0: a broken catalog fails loudly instead of offering nothing', async () => {
  const fs = await import('node:fs'), path = await import('node:path'), dir = await tmpdir();
  const f = path.join(dir, 'c.json');
  fs.writeFileSync(f, JSON.stringify({presets: {opus: {ref: 'anthropic/claude-opus-5-6'}}}));
  assert.throws(() => loadCatalog(f), /must keep the sonnet entry/);
  fs.writeFileSync(f, JSON.stringify({presets: {sonnet: {ref: 'anthropic/claude-sonnet-5-6'}, Bad: {ref: 'x'}}}));
  assert.throws(() => loadCatalog(f), /bad entry Bad/);
});

test('0.42.0: model ids and effort words are read the way the owner types them', () => {
  assert.equal(parseModelId('openai/gpt-6.3-sol'), 'openai/gpt-6.3-sol');
  assert.equal(parseModelId('GPT-6.3-Sol'), 'openai/gpt-6.3-sol');
  assert.equal(parseModelId('claude-sonnet-6'), 'anthropic/claude-sonnet-6');
  assert.equal(parseModelId('o5'), 'openai/o5');
  for (const bad of ['gpt4', 'sonnet', 'google/gemini-4', 'openai/', 'rm -rf']) assert.equal(parseModelId(bad), null, bad);
  assert.equal(normalizeEffort('X-High'), 'xhigh'); assert.equal(normalizeEffort('maximum'), 'max'); assert.equal(normalizeEffort('reset'), 'default');
  assert.equal(normalizeEffort('none'), null, 'none is not offered (GPT-6.2 rejects it)');
});

test('0.42.0: /ai PROVIDER/MODEL-ID switches to any model the account lists and adds it to /ai; unconfirmed or unknown ones are not added', async () => {
  const dir = await tmpdir();
  const f = fixture2({stateDir: dir});
  const reply = await f.models.switchTo('openai/gpt-6.3-sol');
  assert.match(reply, /Switching PROCURATOR to gpt-6\.3-sol \(your account has access\) and adding it to \/ai/);
  assert.equal(f.fetched[0][0], 'https://api.openai.com/v1/models/gpt-6.3-sol');
  await f.models.lastApply; assert.match(await f.models.ready, /now uses gpt-6\.3-sol/);
  const body = JSON.parse(f.calls.find(c => c[0] === 'config.patch')[1].raw);
  assert.deepEqual(body.agents.entries.main.model, {primary: 'openai/gpt-6.3-sol', fallbacks: ['anthropic/claude-sonnet-5-6']});
  assert.deepEqual(body.agents.defaults.models['openai/gpt-6.3-sol'].agentRuntime, {id: 'openclaw'});
  const s = await f.models.status();
  assert.match(s, /\/ai gpt-6\.3-sol — gpt-6\.3-sol \(current\): added by you/);
  assert.match(f.models.removeAdded('gpt-6.3-sol'), /Removed gpt-6\.3-sol/);
  assert.doesNotMatch(await f.models.status(), /added by you/);
  // A catalog model typed by id is the catalog entry, not a new one.
  const g = fixture2({stateDir: dir});
  assert.match(await g.models.switchTo('gpt-6.3-astra'), /Switching PROCURATOR to GPT-6\.3 Astra \(your account has access\)…/);
  // Not listed by the provider: nothing written, nothing added.
  const missing = fixture2({status: 404, stateDir: dir});
  assert.match(await missing.models.switchTo('openai/gpt-9-imaginary'), /Not switched: gpt-9-imaginary is not available to your OpenAI account/);
  assert.equal(missing.calls.some(c => c[0] === 'config.patch'), false);
  // Provider unreachable: a catalog model may switch with a warning, a NEW model is never added unconfirmed.
  const off = fixture2({status: 503, stateDir: dir});
  assert.match(await off.models.switchTo('anthropic/claude-sonnet-6'), /could not confirm .* a new model is added only once confirmed/);
  assert.doesNotMatch(await off.models.status(), /claude-sonnet-6/);
});

test('0.42.0: /ai new lists chat models the providers offer that /ai does not, newest first, without snapshots or non-chat models', async () => {
  const list = {
    openai: [{id: 'gpt-6.2-sol', created: 300}, {id: 'gpt-6.3-sol', created: 400}, {id: 'gpt-6.2-sol-2026-11-17', created: 300}, {id: 'gpt-realtime-2.1', created: 500},
      {id: 'text-embedding-4', created: 500}, {id: 'gpt-6.3-astra', created: 300}, {id: 'gpt-6.1-sol', created: 100}, {id: 'gpt-6.2-luna', created: 350}],
    anthropic: [{id: 'claude-sonnet-5-6', created_at: '1970-01-01T00:00:00Z'}, {id: 'claude-haiku-5-5', display_name: 'Claude Haiku 5.5', created_at: '1970-01-01T00:03:20Z'}]};   // 200 s: older than the GPT ids above
  const f = fixture2({list});
  const out = await f.models.newModels();
  const lines = out.split('\n').filter(l => l.startsWith('/ai '));
  assert.deepEqual(lines, ['/ai openai/gpt-6.3-sol', '/ai openai/gpt-6.2-luna']);   // 0.57.5: Haiku is in the catalog now, so not "new"
  assert.doesNotMatch(out, /realtime|embedding|2026-11-17|gpt-6\.1-sol/);
  const r = await discover(new Set(), {}, async () => { throw new Error('x'); });
  assert.deepEqual(r.models, []); assert.match(r.errors.join(';'), /no OpenAI key/);
  const none = fixture2({list: {openai: [{id: 'gpt-6.2-sol', created: 1}], anthropic: []}});
  assert.match(await none.models.newModels(), /Nothing new/);
});

test('0.42.0: /effort saves the chat model\'s effort as params.thinking, reads it back, and confirms once (Ready) after the gateway answers', async () => {
  const dir = await tmpdir();
  const config = merge(baseConfig(), {agents: {entries: {main: {model: {primary: 'openai/gpt-6.2-sol', fallbacks: ['anthropic/claude-sonnet-5-6']}}}}});
  const f = fixture2({config, stateDir: dir});
  assert.match(await f.models.setEffort('high'), /^Setting GPT-6\.2 Sol to high effort… I'll confirm here when it is active\./);
  assert.equal(await f.models.lastApply, null, 'no separate Saved message');
  const ready = await f.models.ready;
  assert.match(ready, /^Ready: GPT-6\.2 Sol now thinks at high effort \(was default\)\. It applies to your chat, background jobs and packets/);
  assert.deepEqual(f.sent(), [ready], 'exactly one message');
  const patch = f.calls.find(c => c[0] === 'config.patch')[1];
  assert.deepEqual(JSON.parse(patch.raw), {agents: {defaults: {models: {'openai/gpt-6.2-sol': {params: {thinking: 'high'}}}}}});
  assert.equal('note' in patch, false);
  assert.equal(patch.baseHash, 'h1');
  assert.equal(effortOf(f.cfg(), 'openai/gpt-6.2-sol'), 'high');
  assert.equal(f.cfg().agents.defaults.models['anthropic/claude-sonnet-5-6'].params.anthropicCompactThreshold, 80000, 'other models untouched');
  assert.match(await f.models.setEffort('high'), /already uses high effort/);
  // Another model by name, word order either way; then back to the model's default (merge patch null removes it).
  assert.match(await f.models.setEffort('opus max'), /Setting Claude Opus 5\.6 to max effort/); await f.models.lastApply; await f.models.ready;
  assert.equal(effortOf(f.cfg(), 'anthropic/claude-opus-5-6'), 'max');
  assert.match(await f.models.setEffort('default'), /Setting GPT-6\.2 Sol to its default effort/); await f.models.lastApply;
  assert.match(await f.models.ready, /now thinks at its own default effort \(was high\)/);
  assert.equal(effortOf(f.cfg(), 'openai/gpt-6.2-sol'), null);
  assert.ok(f.cfg().agents.defaults.models['openai/gpt-6.2-sol'].params && !('thinking' in f.cfg().agents.defaults.models['openai/gpt-6.2-sol'].params));
});

test('0.42.0: /effort refuses unknown levels and models, and a save that does not stick is reported, not claimed', async () => {
  const f = fixture2();
  assert.match(await f.models.setEffort('turbo'), /Unknown effort "turbo"\. Levels: low, medium, high, xhigh, max/);
  assert.match(await f.models.setEffort('high gemini'), /Unknown model "gemini"/);
  assert.equal(f.calls.some(c => c[0] === 'config.patch'), false);
  let cfg = baseConfig();
  const stuck = new ModelSwitch(async (m) => { if (m === 'config.get') return {config: cfg, hash: 'h'}; if (m === 'config.patch') throw new Error('invalid config: agents.defaults.models.x.params.thinking'); return {}; },
    {defer: fn => fn(), verifyTries: 2, verifyDelayMs: 1});
  await stuck.setEffort('low');
  assert.match(await stuck.lastApply, /did not take effect \(invalid config.*\)\. It still uses default/);
  assert.equal(stuck.pending, null);
});

test('0.42.0: a /think in the chat (which wins over /effort) is pointed out; /effort shows every model and the jobs setting', async () => {
  let jobsEffort = null;
  const jobs = {effortLabel: () => jobsEffort ? jobsEffort + ' (jobs only)' : 'same as their model', setEffort: v => { jobsEffort = v; }};
  const f = fixture2({session: {thinkingLevel: 'low'}, jobs});
  const s = await f.models.effortStatus();
  assert.match(s, /Chat model Claude Sonnet 5\.6: default \(medium for this model\)/);
  assert.match(s, /This chat also has \/think low, which wins here\. \/think default clears it\./);
  assert.match(s, /Background jobs: same as their model/);
  for (const p of Object.values(PRESETS)) assert.match(s, new RegExp(p.label.replace(/\./g, '\\.') + ': '));
  await f.models.setEffort('medium'); await f.models.lastApply;
  assert.match(await f.models.ready, /This chat also has a \/think setting \(low\)/);
  assert.match(await f.models.setEffort('jobs high'), /Background jobs now think at high effort; your chat is unchanged/);
  assert.equal(jobsEffort, 'high');
  assert.match(await f.models.setEffort('jobs default'), /same effort as their model/); assert.equal(jobsEffort, null);
  assert.match(await f.models.setEffort('jobs'), /Use \/effort jobs/);
});

test('0.42.0: an effort change interrupted by a restart is confirmed by the next process, once', async () => {
  const fs = await import('node:fs'), path = await import('node:path'), dir = await tmpdir();
  const a = fixture2({stateDir: dir});
  await a.models.setEffort('low'); await a.models.lastApply;
  const b = fixture2({stateDir: dir, config: a.cfg()});
  const [x, y] = await Promise.all([a.models.ready, b.models.resume()]);
  assert.equal([x, y].filter(Boolean).length, 1);
  assert.equal([...a.sent(), ...b.sent()].filter(m => /^Ready: Claude Sonnet 5\.6 now thinks at low effort/.test(m)).length, 1);
  assert.equal(fs.existsSync(path.join(dir, 'model-switch-pending.json')), false);
});

test('0.42.0: /ai shows the effort and the model the last reply really used, so a silent fallback is visible', async () => {
  const config = merge(baseConfig(), {agents: {entries: {main: {model: {primary: 'openai/gpt-6.2-sol', fallbacks: ['anthropic/claude-sonnet-5-6']}}}, defaults: {models: {'openai/gpt-6.2-sol': {params: {thinking: 'medium'}}}}}});
  const fell = fixture2({config, lastModel: () => 'claude-sonnet-5-6'});
  const s = await fell.models.status();
  assert.match(s, /AI model for PROCURATOR: GPT-6\.2 Sol \(fallback: Claude Sonnet 5\.6\)\nEffort: medium · change with \/effort/);
  assert.match(s, /Last reply today came from: Claude Sonnet 5\.6\. That is not the chosen model: either it came before the switch, or GPT-6\.2 Sol is failing/);
  assert.match(s, /\/ai_astra — GPT-6\.3 Astra: OpenAI's frontier model/);
  assert.match(s, /\/ai new shows what OpenAI and Anthropic offer now/);
  const fine = fixture2({config, lastModel: () => 'openai/gpt-6.2-sol'});
  const t = await fine.models.status();
  assert.match(t, /Last reply today came from: GPT-6\.2 Sol\n/);
  assert.doesNotMatch(t, /not the chosen model/);
  const legacy = fixture2({config, lastModel: () => 'gpt-6.1-sol'});
  assert.match(await legacy.models.status(), /came from: GPT-6\.1 Sol\. That is not the chosen model/);
});

test('0.42.0: /ai effort, /ai new and /ai remove route through /ai; packets and Composer offer every catalog model', async () => {
  const f = fixture2({list: {openai: [], anthropic: []}});
  const cmds = [];
  let state = {composer: {model: 'sonnet', label: 'Claude Sonnet 5.6'}, packets: {model: 'main', label: 'same as the chat (/ai)'}};
  const call = async (a, args) => { if (args?.set) for (const [k, v] of Object.entries(args.set)) state = {...state, [k]: {model: v, label: PRESETS[v]?.label ?? v}}; return state; };
  registerModelSwitch({registerCommand: c => cmds.push(c)}, f.models, () => {}, call);
  const ai = cmds.find(c => c.name === 'ai'), effort = cmds.find(c => c.name === 'effort');
  assert.match((await ai.handler({args: 'effort'})).text, /Effort is how hard the model thinks/);
  assert.match((await effort.handler({args: ''})).text, /Effort is how hard the model thinks/);
  assert.match((await ai.handler({args: 'new'})).text, /Nothing new/);
  assert.match((await ai.handler({args: 'remove nothing'})).text, /No model you added/);
  assert.match((await ai.handler({args: ''})).text, /MODEL: sonnet · opus · fable · sol · astra · terra · haiku · main/);
  assert.match((await ai.handler({args: 'packets astra'})).text, /now use GPT-6\.3 Astra/);
  assert.match((await ai.handler({args: 'composer gpt-6.3-sol'})).text, /Unknown model "gpt-6\.3-sol"\. Choices for Packet Composer: sonnet, opus, fable, sol, astra, terra, haiku, main/);
  const owner = [];
  registerModelSwitch({registerCommand: c => owner.push(c)}, f.models, () => { throw new Error('Only the owner.'); }, call);
  assert.match((await owner.find(c => c.name === 'effort').handler({args: 'max'})).text, /Only the owner/);
});

// 0.56.3 (Dec 6): the Anthropic account ran out of credit, and the chat's only fallback was the other Claude model.
test('a Claude model gets a second fallback on OpenAI when the OpenAI key is on the gateway; OpenAI models keep Sonnet', () => {
  assert.deepEqual(fallbacksFor(PRESETS.sonnet, PRESETS, {OPENAI_API_KEY: 'k'}), ['anthropic/claude-sonnet-5-5', 'openai/gpt-6.2-sol']);
  assert.deepEqual(fallbacksFor(PRESETS.sonnet, PRESETS, {}), ['anthropic/claude-sonnet-5-5']);
  assert.deepEqual(fallbacksFor(PRESETS.terra, PRESETS, {OPENAI_API_KEY: 'k', ANTHROPIC_API_KEY: 'a'}), ['anthropic/claude-sonnet-5-6']);
  const p = patchFor('sonnet', baseConfig(), PRESETS, {OPENAI_API_KEY: 'k'});
  assert.deepEqual(p.agents.entries.main.model.fallbacks, ['anthropic/claude-sonnet-5-5', 'openai/gpt-6.2-sol']);
  assert.deepEqual(p.agents.defaults.models['openai/gpt-6.2-sol'], {alias: 'sol', params: {responsesServerCompaction: false, responsesCompactEndpoint: false}, agentRuntime: {id: 'openclaw'}});
  assert.ok(p.models.providers.openai.models.some(r => r.id === 'gpt-6.2-sol' && r.contextTokens === OPENAI_CONTEXT_CAP));
  assert.deepEqual(replacePathsFor(p), ['agents.entries.main.model.fallbacks', 'models.providers.openai.models']);
  assert.equal(patchFor('sonnet', baseConfig(), PRESETS, {}).models, undefined);
});

test('0.58.2: /ai haiku falls back to Terra, another provider (the deploy makes Haiku the chat default with the same fallback)', () => {
  assert.equal(PRESETS.haiku.ref, 'anthropic/claude-haiku-5-5');
  assert.deepEqual(fallbacksFor(PRESETS.haiku, PRESETS, {OPENAI_API_KEY: 'k', ANTHROPIC_API_KEY: 'a'}), ['openai/gpt-6.1-terra']);
  const patch = patchFor('haiku', {agents: {defaults: {models: {}}}}, PRESETS, {OPENAI_API_KEY: 'k'});
  assert.deepEqual(patch.agents.entries.main.model, {primary: 'anthropic/claude-haiku-5-5', fallbacks: ['openai/gpt-6.1-terra']});
  assert.equal(patch.agents.defaults.models['anthropic/claude-haiku-5-5'].params.anthropicCompactThreshold, 80000, 'compacts before the 100K price step');
});

test('0.59.17: the default effort of Claude 5.6 is written down, because the pinned gateway would start it at high; a 5.5 fallback gets its place on the list', async () => {
  const p = patchFor('opus', baseConfig(), PRESETS, {});
  assert.deepEqual(p.agents.entries.main.model, {primary: 'anthropic/claude-opus-5-6', fallbacks: ['anthropic/claude-opus-5-5']});
  assert.deepEqual(p.agents.defaults.models['anthropic/claude-opus-5-5'], {params: {anthropicServerCompaction: true, anthropicCompactThreshold: 80000}});
  const f = fixture2({});
  await f.models.setEffort('high'); await f.models.lastApply; await f.models.ready;
  assert.match(await f.models.setEffort('default'), /Setting Claude Sonnet 5\.6 to medium effort/); await f.models.lastApply;
  assert.equal(f.cfg().agents.defaults.models['anthropic/claude-sonnet-5-6'].params.thinking, 'medium');
});
