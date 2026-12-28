// 0.59.12: the phrases answered in code, with the REAL owner check and the context the gateway really sends to before_agent_reply
// (taken from a run of the whole plugin on OpenClaw 2026.10.9 with a stand-in Telegram server: a channel and a sender, no isAuthorizedSender).
import test from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
import {ownersTurn} from './ownerturn.mjs'; import {ownerContext} from './register.mjs'; import {registerQuick} from './quickcmd.mjs';
import {Progress, Assign, registerAssign} from './assign.mjs';
const TELEGRAM = {runId: 'r', agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's', workspaceDir: '/ws', modelProviderId: 'anthropic', modelId: 'claude-haiku-5-5', trigger: 'user',
  channel: 'telegram', accountId: 'default', messageProvider: 'telegram', channelId: '100000001', chatId: '100000001', senderId: '100000001'};

test('the owner on Telegram is recognized without isAuthorizedSender, and nobody else is', () => {
  assert.throws(() => ownerContext(TELEGRAM), /authenticated Telegram owner/, 'a command still needs the field: approvals are as strict as before');
  assert.equal(ownersTurn(TELEGRAM, ownerContext), true);
  assert.equal(ownersTurn({...TELEGRAM, senderId: 'telegram:100000001'}, ownerContext), true);
  assert.equal(ownersTurn({...TELEGRAM, isAuthorizedSender: true}, ownerContext), true);
  for (const [why, over] of Object.entries({
    'another sender': {senderId: '999'}, 'no sender': {senderId: undefined}, 'another channel': {channel: 'slack'}, 'the gateway says no': {isAuthorizedSender: false}, 'not the owner, says the gateway': {senderIsOwner: false},
    'another agent': {agentId: 'phone'}, 'a background task': {sessionKey: 'agent:main:deepwork-t1-1'}, 'a browser task': {sessionKey: 'agent:main:webtask-1'}, 'a scheduled run': {sessionKey: 'agent:main:cron:1'}}))
    assert.equal(ownersTurn({...TELEGRAM, ...over}, ownerContext), false, why);
  assert.equal(ownersTurn({agentId: 'main', sessionKey: 'agent:main:main'}, ownerContext), true, 'the main session with no sender named, as before');
  assert.equal(ownersTurn(null, ownerContext), false);
});

test('"assign an agent" and "close the browsers" from Telegram are done in code', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ot-')), hooks = [], api = {on: (n, f) => hooks.push([n, f]), registerCommand() { }};
  const started = [], progress = new Progress(dir);
  const assign = new Assign(progress, {dw: {}, log() { }}); assign.start = async a => { started.push(a); return 'T-1 takes over'; };
  progress.open = () => ({id: 'x', rounds: 1, request: 'read the pages'});
  registerAssign(api, {assign, ownerContext, models: ['haiku']});
  registerQuick(api, {call: async () => ({sessions: []}), ownerContext, dir, log() { }});
  const fire = async (text, ctx = TELEGRAM) => { for (const [n, f] of hooks) if (n === 'before_agent_reply') { const r = await f({cleanedBody: text}, ctx); if (r) return r; } };
  assert.deepEqual(await fire('assign the legal agent'), {handled: true, reply: {text: 'T-1 takes over'}}); assert.equal(started[0].name, 'legal');
  assert.equal((await fire('close the browsers'))?.handled, true);
  assert.equal(await fire('assign an agent', {...TELEGRAM, senderId: '999'}), undefined);
  assert.equal(started.length, 1);
});

test('the four places use the one check', () => {
  const read = f => fs.readFileSync(new URL(f, import.meta.url), 'utf8');
  for (const f of ['quickcmd.mjs', 'heavy.mjs', 'workguard.mjs', 'assign.mjs']) { assert.match(read(f), /from '\.\/ownerturn\.mjs'/, f); assert.doesNotMatch(read(f), /isAuthorizedSender/, f); }
});
