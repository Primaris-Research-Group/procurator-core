// v0.4.0 (MA-03 acceptance, end to end): two agents with shared context. The real plugin (conversations.mjs, the connector
// gate) against the real broker store (conversations.py, shared_context.py, features.py) on a scratch database; only the
// model is a stand-in. Monday: the owner tells Core a preference; Tuesday: the owner decides with X over /x. X sees Core's
// preference before it answers, Core sees X's decision in its next turn and finds X's words, and a session with no binding
// sees none of it. Synthetic records only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {registerConversations, ConvScopes} from './conversations.mjs';
import {withConnectorGate} from './connector-gate.mjs';
import {TurnBlocks} from './turnblocks.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const BRIDGE = `
import json, sys, time
sys.path.insert(0, sys.argv[1])
import conversations as C, features as F, shared_context as S
req = json.load(sys.stdin)
feats = F.Features(req['dir'] + '/features.json')
conv = C.Conversations(req['dir'] + '/conversations.sqlite3', installation='inst-e2e', features=feats)
shared = S.SharedContext(conv, features=feats)
try:
    a = req['action']
    out = (shared if a.startswith('conv_shared_') else conv).call(a, req['args'], req['privileged'])
    print(json.dumps({'ok': True, 'result': out}))
except ValueError as e:
    print(json.dumps({'ok': False, 'error': str(e)}))
`;

function broker(dir) {
  const calls = [];
  const call = async (action, args = {}, privileged = false) => {
    calls.push({action, privileged});
    const r = spawnSync('python3', ['-c', BRIDGE, WEB], {input: JSON.stringify({dir, action, args, privileged: !!privileged}), encoding: 'utf8'});
    if (r.status !== 0) throw new Error('bridge: ' + r.stderr.slice(-400));
    const out = JSON.parse(r.stdout);
    if (!out.ok) throw new Error(out.error);
    return out.result;
  };
  return {call, calls};
}

test('two agents with shared context: Core and PROCURATOR-X, end to end', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'two-agents-'));
  fs.writeFileSync(path.join(dir, 'features.json'), JSON.stringify({version: 1, on: {conversations: true, shared_recall: true}}));
  const {call} = broker(dir);
  const registry = {}, hooks = {}, tools = [], commands = {};
  const raw = {on: (n, fn, o) => { (hooks[n] ||= []).push({fn, o}); }, registerTool: (t, o) => tools.push([t, o]), registerCommand: c => { commands[c.name] = c; }};
  const api = withConnectorGate(raw, {policy: {mode: 'enforce', tools: {shared_context_save: {risk: 'own_write'}, shared_context_search: {risk: 'read'}}},
    check: async () => ({tainted: false}), registry});
  const prompt = async (ctx, text) => {
    let out = '';
    for (const {fn} of hooks.before_prompt_build) { const r = await fn({prompt: text, messages: [{role: 'user', content: text}]}, ctx); if (r?.appendContext) out += r.appendContext + '\n'; }
    return out;
  };
  const toolFor = (name, ctx) => { const [t] = tools.find(([, o]) => o?.name === name); return t(ctx); };
  let xSaw = '';
  const gateway = async (method, params) => {
    if (method !== 'agent') throw new Error('unexpected ' + method);
    // The X agent's turn, as the gateway would run it: its prompt hooks, then the model saves the owner's decision.
    const ctx = {agentId: 'main', sessionKey: params.sessionKey, sessionId: 'x-1', runId: params.idempotencyKey};
    xSaw = await prompt(ctx, params.message);
    const saved = JSON.parse((await toolFor('shared_context_save', ctx).execute('t1', {kind: 'decision', project: 'atlas', text: 'SSO is deferred until after the pilot.'})).content[0].text);
    assert.equal(saved.kind, 'decision', 'the owner said it in this conversation, so it is a decision');
    return {runId: 'r1', status: 'ok', payloads: [{text: 'Noted: SSO waits until after the pilot. Updates to Jordan stay short, without internal links.'}]};
  };
  const scopes = new ConvScopes(call);
  registerConversations(api, call, {scopes, blocks: new TurnBlocks(), setTimer: () => null, gateway, ownerContext: () => {}, owner: 'owner-chat', registry,
    turnGate: {run: (_t, fn) => fn()}});

  // Monday, in the owner's chat (Core).
  const chat = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 'c-1', runId: 'c1'};
  const said = 'For Atlas, keep stakeholder updates short and leave out internal links.';
  await prompt(chat, said);
  const pref = JSON.parse((await toolFor('shared_context_save', chat).execute('t0', {kind: 'preference', project: 'atlas', text: 'Atlas stakeholder updates: short, no internal links.'})).content[0].text);
  assert.equal(pref.kind, 'preference');

  // Tuesday, with X.
  const reply = await commands.x.handler({args: 'Defer SSO until after the pilot.', messageId: 'tg-1001'});
  assert.match(reply.text, /^PROCURATOR-X: Noted/);
  assert.match(xSaw, /no internal links/, "X knew Core's preference before it answered");
  assert.match(xSaw, /PROCURATOR-X agent/, 'and who it is');
  assert.doesNotMatch(xSaw, /MISSIONS|RECENT PHONE CALLS/);

  // Thursday, a new Core session.
  const core2 = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 'c-2', runId: 'c2'};
  const seen = await prompt(core2, 'Email Jordan an update on the Atlas installer since Monday.');
  assert.match(seen, /SSO is deferred until after the pilot/, "Core knows X's decision");
  assert.match(seen, /owner said: "Defer SSO/, 'resting on the owner\'s own words');
  const found = JSON.parse((await toolFor('shared_context_search', core2).execute('t2', {query: 'Defer SSO'})).content[0].text);
  assert.ok(found.hits.some(h => h.kind === 'turn' && h.conversation === 'x'), "Core can read what was said to X");

  // A session with no binding gets nothing, and no tool.
  const fake = {agentId: 'main', sessionKey: 'agent:main:conv-ffffffffffffffff', sessionId: 'f', runId: 'f'};
  const fakeSaw = await prompt(fake, 'Status?');
  assert.doesNotMatch(fakeSaw, /SSO|internal links/);
  assert.equal(tools.find(([, o]) => o?.name === 'shared_context_search')[0](fake), undefined);
});
