// v0.4.0 (MA-08, the part that needs no Telegram topics): Telegram and the dashboard are one conversation. The real plugin
// (/xrun, the dashboard message loop) against the real store on a scratch database; only the model is a stand-in.
//   * start in Telegram and continue on the dashboard, then the other way round: one ordered conversation;
//   * a duplicate Telegram update adds nothing; an owner check that fails stores nothing;
//   * /xrun never creates a run's conversation and never guesses one: with no run named it lists them (two runs with the
//     same title on two projects are told apart), and an ID with no conversation is refused.
// Synthetic records only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {registerConversations, ConvScopes} from './conversations.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const BRIDGE = `
import json, sys
sys.path.insert(0, sys.argv[1])
import conversations as C, features as F
req = json.load(sys.stdin)
feats = F.Features(req['dir'] + '/features.json')
conv = C.Conversations(req['dir'] + '/conversations.sqlite3', installation='inst-e2e', features=feats)
try:
    a, args = req['action'], req['args']
    if a == 'dash_post':
        out = conv.post(conv.box_owner, args['thread'], args['text'], args['request_id'])
    elif a == 'dash_view':
        out = conv.dash_view(conv.box_owner, args['thread'], 0)
    elif a == 'count':
        with conv.db() as db:
            out = {'threads': db.execute('SELECT COUNT(*) FROM threads').fetchone()[0], 'turns': db.execute('SELECT COUNT(*) FROM turns').fetchone()[0]}
    else:
        out = conv.call(a, args, req['privileged'])
    print(json.dumps({'ok': True, 'result': out}))
except ValueError as e:
    print(json.dumps({'ok': False, 'error': str(e)}))
`;

function setup() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'continuity-'));
  fs.writeFileSync(path.join(dir, 'features.json'), JSON.stringify({version: 1, on: {conversations: true}}));
  const call = async (action, args = {}, privileged = false) => {
    const r = spawnSync('python3', ['-c', BRIDGE, WEB], {input: JSON.stringify({dir, action, args, privileged: !!privileged}), encoding: 'utf8'});
    if (r.status !== 0) throw new Error('bridge: ' + r.stderr.slice(-400));
    const out = JSON.parse(r.stdout);
    if (!out.ok) throw new Error(out.error);
    return out.result;
  };
  let n = 0;
  const gateway = async (method, params) => ({runId: 'r' + (++n), status: 'ok', payloads: [{text: 'Answer ' + n + ' from ' + params.sessionKey.slice(-6)}]});
  const commands = {};
  const owner = {ok: true};
  const reg = registerConversations({on: () => {}, registerTool: () => {}, registerCommand: c => { commands[c.name] = c; }}, call,
    {scopes: new ConvScopes(call), setTimer: () => null, registry: {}, gateway, owner: 'owner-chat', turnGate: {run: (_t, fn) => fn()},
      ownerContext: () => { if (!owner.ok) throw new Error('Only the owner can use this command.'); }});
  return {call, commands, reg, owner};
}
const xrun = (commands, args, messageId) => commands.xrun.handler({args, messageId});
const serveOnce = async reg => { let k = 0; await reg.servePosts(() => k++ >= 1); };
async function settle(call, thread, want) {
  for (let i = 0; i < 100; i++) { const v = await call('dash_view', {thread}); if (v.turns.length >= want) return v; await new Promise(r => setTimeout(r, 30)); }
  return call('dash_view', {thread});
}

test('Telegram then the dashboard, then the other way round: one ordered conversation', async () => {
  const {call, commands, reg} = setup();
  const t = await call('conv_thread_ensure', {role: 'run', job: 'a1b2c3d4e5f60718', project: 'atlas', title: 'Atlas installer'}, true);   // as X makes it
  assert.match((await xrun(commands, 'a1b2c3d4e5f60718 Status?', 'tg-1')).text, /^Run a1b2c3d4e5f60718: Answer 1/);
  await call('dash_post', {thread: t.id, text: 'And the Windows signing?', request_id: 'dash-0000000001'});
  await serveOnce(reg);
  await settle(call, t.id, 4);
  assert.match((await xrun(commands, 'a1b2c3d4e5f60718 Thanks, carry on.', 'tg-2')).text, /^Run a1b2c3d4e5f60718: Answer 3/);
  const v = await call('dash_view', {thread: t.id});
  assert.deepEqual(v.turns.map(u => [u.speaker, u.body.replace(/ from .*/, '')]),
    [['owner', 'Status?'], ['agent', 'Answer 1'], ['owner', 'And the Windows signing?'], ['agent', 'Answer 2'], ['owner', 'Thanks, carry on.'], ['agent', 'Answer 3']]);
  assert.deepEqual(v.turns.map(u => u.seq), [1, 2, 3, 4, 5, 6]);
});

test('a duplicate Telegram update adds nothing; a failed owner check stores nothing', async () => {
  const {call, commands, owner} = setup();
  await call('conv_thread_ensure', {role: 'run', job: 'a1b2c3d4e5f60718', title: 'Atlas installer'}, true);
  await xrun(commands, 'a1b2c3d4e5f60718 Status?', 'tg-7');
  assert.match((await xrun(commands, 'a1b2c3d4e5f60718 Status?', 'tg-7')).text, /already received/);
  owner.ok = false;
  assert.match((await xrun(commands, 'a1b2c3d4e5f60718 Hello?', 'tg-8')).text, /Only the owner/);
  assert.equal((await call('count')).turns, 2, 'one message and its answer');
});

test('/xrun never creates or guesses a run\'s conversation', async () => {
  const {call, commands} = setup();
  assert.match((await xrun(commands, 'ffffffffffffffff Status?', 'tg-20')).text, /has no conversation: only an approved Master Run has one/);
  assert.match((await xrun(commands, '', 'tg-21')).text, /No run has a conversation yet/);
  assert.deepEqual(await call('count'), {threads: 0, turns: 0}, 'nothing was created');
  await call('conv_thread_ensure', {role: 'run', job: 'a1b2c3d4e5f60718', project: 'atlas', title: 'Installer'}, true);
  await call('conv_thread_ensure', {role: 'run', job: 'b1b2c3d4e5f60718', project: 'beacon', title: 'Installer'}, true);
  const pick = (await xrun(commands, 'Status?', 'tg-22')).text;
  assert.match(pick, /Installer \(atlas\): \/xrun a1b2c3d4e5f60718/);
  assert.match(pick, /Installer \(beacon\): \/xrun b1b2c3d4e5f60718/);
  assert.match((await xrun(commands, 'a1b2c3d4e5f60718', 'tg-23')).text, /Write the message after the ID/);
  assert.equal((await call('count')).turns, 0, 'a picker answer stores no turn');
});
