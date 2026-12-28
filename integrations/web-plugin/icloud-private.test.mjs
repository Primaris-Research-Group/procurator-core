// 0.59.16: what a reply read from the owner's iCloud stays in the owner's chat. Made-up data.
import test from 'node:test';
import assert from 'node:assert/strict';
import { usedIcloud, isIcloudRead, registerIcloudAssets, TOOLS } from './icloud-assets.mjs';
import { Assign, Progress } from './assign.mjs';
import { registerRecall } from './recall.mjs';
import { registerChatFile } from './chatfile.mjs';

const SECRET = 'the spare key is under the blue pot';
const turn = (name, result, first = 'Look in my Apple notes for the lease terms and write a long summary') => ({ messages: [
  { role: 'user', content: first },
  { role: 'assistant', content: [{ type: 'toolCall', id: 't1', name, arguments: { op: 'read' } }] },
  { role: 'toolResult', toolCallId: 't1', toolName: name, content: [{ type: 'text', text: result }] },
  { role: 'assistant', content: [{ type: 'text', text: 'Working on it.' }] }] });
const plain = turn('web_read', JSON.stringify({ text: 'A public page that explains icloud_notes_read.' }), 'Read this page and write a long summary of it');

test('a reply that read iCloud is known by the tool, by the mark, and through the gateway\'s tool_call', () => {
  for (const [n] of TOOLS) assert.equal(isIcloudRead(n), !['icloud_status', 'icloud_find_my'].includes(n), n);
  assert.equal(isIcloudRead('mail_icloud_read'), false);
  assert.equal(usedIcloud(turn('icloud_notes_read', '{}')), true);
  assert.equal(usedIcloud(turn('openclaw:procurator-web:icloud_files', '{}')), true);
  assert.equal(usedIcloud(turn('library_read', JSON.stringify({ item: 'lib_1', text: SECRET, icloud_private: true }))), true);
  const nested = JSON.stringify({ result: JSON.stringify({ text: SECRET, icloud_private: true }) });
  assert.equal(usedIcloud(turn('tool_call', nested)), true);
  assert.equal(usedIcloud(turn('icloud_status', '{"parts":[]}')), false);
  assert.equal(usedIcloud(turn('library_read', JSON.stringify({ item: 'lib_2', text: 'An uploaded file' }))), false);
  assert.equal(usedIcloud(plain), false);
  assert.equal(usedIcloud(null), false);
});

test('only the current reply counts, and the owner\'s own words do not', () => {
  const later = { messages: [...turn('icloud_notes_read', '{}').messages, ...plain.messages] };
  assert.equal(usedIcloud(later), false);
  assert.equal(usedIcloud({ messages: [{ role: 'user', content: 'what does "icloud_private": true mean?' }, { role: 'assistant', content: 'It is "icloud_private": true.' }] }), false);
});

test('"assign an agent": nothing from iCloud is saved or handed over', async () => {
  const started = [], p = new Progress(null);
  const a = new Assign(p, { dw: { loaded: true, allowed: async () => null, start: j => { started.push(j); return { job: { id: 'T-1' } }; } }, budget: { settings: () => ({ usd: 0.5 }) }, usedPrivate: usedIcloud, log: () => {} });
  const kept = a.keep(turn('icloud_notes_read', JSON.stringify({ text: SECRET })), { key: 'k', runId: 'r1', usd: .5, calls: 3 });
  assert.match(kept.text, /used your iCloud/);
  assert.doesNotMatch(kept.text, /assign an agent/);
  assert.equal(JSON.stringify(p.list()).includes(SECRET), false);
  assert.match(await a.start({ key: 'k' }), /Nothing to hand over/);
  // An earlier part without iCloud was saved; the part after "continue" read a note: the saved part goes too.
  a.keep(plain, { key: 'k', runId: 'r2', usd: .5, calls: 3 });
  assert.match(p.open('k').read, /public page/);
  a.keep(turn('icloud_notes_read', JSON.stringify({ text: SECRET }), 'continue'), { key: 'k', runId: 'r3', usd: .5, calls: 3 });
  assert.equal(p.open('k').read, '');
  assert.match(await a.start({ key: 'k' }), /used your iCloud, so it stays in this chat/);
  assert.deepEqual(started, []);
  // Without iCloud it works as before.
  const b = new Assign(new Progress(null), { dw: { loaded: true, allowed: async () => null, start: j => { started.push(j); return { job: { id: 'T-2' } }; } }, budget: { settings: () => ({ usd: 0.5 }) }, usedPrivate: usedIcloud, log: () => {} });
  b.keep(plain, { key: 'k', runId: 'r4', usd: .5, calls: 3 });
  assert.match(await b.start({ key: 'k' }), /T-2 takes over/);
});

test('a guard that fails keeps the reply here', () => {
  const a = new Assign(new Progress(null), { budget: { settings: () => ({ usd: 0.5 }) }, usedPrivate: () => { throw new Error('x'); }, log: () => {} });
  assert.match(a.keep(plain, { key: 'k', runId: 'r', usd: .5, calls: 3 }).text, /iCloud/);
});

test('chat memory: an iCloud reply is not recorded, also with /healthpolicy recall on', async () => {
  const on = {}, sent = [], api = { on: (n, f) => { (on[n] ||= []).push(f); }, registerTool() {}, registerCommand() {} };
  const call = async (action, a) => { if (action === 'health_policy') return { recall: 'on' }; if (action === 'recall_turn') sent.push(a); return {}; };
  registerRecall(api, call, () => {}, { exclude: e => usedIcloud(e) ? 'icloud' : e.health ? 'health' : false, setTimer: () => null });
  await new Promise(r => setTimeout(r, 20));
  const ctx = { agentId: 'main', sessionKey: 'agent:main:main' };
  for (const f of on.agent_end) f({ ...turn('icloud_notes_read', '{}'), success: true }, ctx);
  await new Promise(r => setTimeout(r, 5));
  assert.equal(sent.length, 0);
  for (const f of on.agent_end) { f({ ...plain, success: true }, ctx); f({ ...plain, health: true, success: true }, ctx); }
  await new Promise(r => setTimeout(r, 5));
  assert.equal(sent.length, 2);
});

test('every iCloud answer carries the mark; the two that show nothing of the owner\'s do not', async () => {
  const tools = {}, api = { registerTool: (f, { name }) => { tools[name] = f({ sessionKey: 'agent:main:main' }); }, registerCommand() {} };
  registerIcloudAssets(api, async () => ({ ok: 1 }), () => {});
  for (const [name] of TOOLS) {
    const r = JSON.parse((await tools[name].execute('1', {})).content[0].text);
    assert.equal(r.icloud_private === true, isIcloudRead(name), name);
  }
});

test('a file into the chat: the broker is told whether the owner\'s own chat asks', async () => {
  const calls = []; let tool;
  registerChatFile({ registerTool: f => { tool = f; }, on() {} }, async (action, a) => { calls.push(a); return { sent: true }; });
  for (const [key, owner] of [['agent:main:main', true], ['agent:main:subagent:x', false], ['agent:main:telegram:group:5', false]]) {
    await tool({ sessionKey: key }).execute('1', { file: 'lib_abcdef012345' });
    assert.equal(calls.pop().owner_chat, owner, key);
  }
});
