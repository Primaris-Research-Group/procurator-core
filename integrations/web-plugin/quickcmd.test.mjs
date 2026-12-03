import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {quickIntent, closeBrowsers, whatsRunning, registerQuick} from './quickcmd.mjs';

test('only a whole short message that is exactly one of the phrases is a quick command', () => {
  for (const m of ['close the browser', 'Close the browser.', 'please close my browser', 'close browser', 'Close the browser please!', 'close the browser now', 'PROCURATOR, close the browser'])
    assert.deepEqual(quickIntent(m), {kind: 'close', all: false}, m);
  for (const m of ['close all browsers', 'close the browsers', 'close both browsers', 'close all the browsers please'])
    assert.deepEqual(quickIntent(m), {kind: 'close', all: true}, m);
  for (const m of ["what's running", 'What is running?', 'what are you working on']) assert.deepEqual(quickIntent(m), {kind: 'status'}, m);
  for (const m of ['close the browser and open aldi', 'close the browser after you check my order', 'do not close the browser',
    'close the tab', 'close the browser on the PC and the Mac and then tell me', "why didn't you close the browser", 'close', 'browser',
    'close the browser\nthen email Sam', '', null, 'x'.repeat(90), 'what is running on my calendar'])
    assert.equal(quickIntent(m), null, String(m));
});

const broker = (sessions, log = []) => async (action, args) => {
  log.push([action, args]);
  if (action === 'status') return {sessions};
  if (action === 'close') return {id: args.id, status: 'closed'};
  throw new Error('unexpected ' + action);
};

test('closing: one open browser is closed; none says so; two with "the browser" go to the assistant; all closes each', async () => {
  const one = [{id: 'a1', status: 'open', url: 'https://www.aldi.us/store', lane: 'home'}];
  const log = [];
  assert.equal(await closeBrowsers(broker(one, log), false), 'Closed the browser (aldi.us, home computer).');
  assert.deepEqual(log, [['status', {}], ['close', {id: 'a1'}]]);
  assert.equal(await closeBrowsers(broker([]), false), 'No browser is open.');
  const two = [...one, {id: 'b2', status: 'open', url: 'https://x.example.com/', lane: 'cloud', site_login: 'okta'}];
  const log2 = [];
  assert.equal(await closeBrowsers(broker(two, log2), false), null);
  assert.deepEqual(log2, [['status', {}]], 'nothing closed when it is unclear which');
  assert.equal(await closeBrowsers(broker(two), true), 'Closed 2 browsers: aldi.us, home computer; okta, cloud.');
  assert.equal(await closeBrowsers(broker([{id: 'c', status: 'creating'}]), true), null, 'a browser still starting: the assistant');
});

test('what is running lists background tasks and open browsers', async () => {
  const dw = {contextLines: () => ['T-7 running 4 min, work session 1, 2 notes: Pay stubs']};
  const t = await whatsRunning(broker([{id: 'a', status: 'open', url: 'https://www.aldi.us/', lane: 'cloud', browser_time: {closes: '7:40 PM ET (12 min left)'}}]), dw);
  assert.match(t, /Background tasks:\n• T-7 running 4 min/);
  assert.match(t, /Open browsers:\n• aldi\.us, cloud \(closes 7:40 PM ET \(12 min left\)\)/);
  assert.match(await whatsRunning(broker([]), {contextLines: () => []}), /No background tasks[\s\S]*No browser is open/);
});

test('the hook answers only the owner, only in the chat, and leaves errors and doubt to the assistant; /quick turns it off', async t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'quick-')); t.after(() => fs.rmSync(dir, {recursive: true, force: true}));
  const hooks = {}, commands = [], logs = [];
  const owner = ctx => { if (ctx.senderId !== '100000001' || ctx.channel !== 'telegram') throw new Error('Only the owner.'); };
  let sessions = [{id: 'a1', status: 'open', url: 'https://www.aldi.us/', lane: 'home'}];
  const calls = [];
  const call = async (a, args) => { calls.push(a); if (a === 'status') return {sessions}; if (a === 'close') { if (args.id === 'boom') throw new Error('provider down'); return {}; } };
  registerQuick({on: (n, f, o) => { hooks[n] = [f, o]; }, registerCommand: c => commands.push(c)}, {call, ownerContext: owner, dir, log: m => logs.push(m)});
  const [h, opts] = hooks.before_agent_reply;
  assert.deepEqual(opts.eligibleTriggers, ['user']);
  const chat = {agentId: 'main', sessionKey: 'agent:main:main', channel: 'telegram', senderId: '100000001'};
  assert.deepEqual(await h({cleanedBody: 'close the browser'}, chat), {handled: true, reply: {text: 'Closed the browser (aldi.us, home computer).'}});
  assert.equal(await h({cleanedBody: 'close the browser'}, {...chat, senderId: '999'}), undefined, 'not the owner');
  assert.equal(await h({cleanedBody: 'close the browser'}, {...chat, sessionKey: 'agent:main:webtask-abc'}), undefined, 'not the chat');
  assert.equal(await h({cleanedBody: 'close the browser'}, {...chat, agentId: 'phone'}), undefined);
  assert.equal(await h({cleanedBody: 'close the browser and check my mail'}, chat), undefined, 'more than the phrase');
  assert.ok((await h({cleanedBody: 'close the browser'}, {agentId: 'main', sessionKey: 'agent:main:main'}))?.handled, 'no sender fields: the owner\'s own session');
  assert.equal(await h({cleanedBody: 'close the browser'}, {agentId: 'main', sessionKey: 'agent:main:telegram:direct:5'}), undefined, 'no sender fields elsewhere: the assistant');
  sessions = [{id: 'boom', status: 'open', url: 'https://x.example/'}];
  assert.equal(await h({cleanedBody: 'close the browser'}, chat), undefined, 'an error: the assistant handles it');
  assert.match(logs.at(-1), /left to the assistant: provider down/);
  const cmd = commands.find(c => c.name === 'quick');
  assert.match((await cmd.handler({args: '', channel: 'telegram', senderId: '100000001'})).text, /ON/);
  assert.match((await cmd.handler({args: 'off', channel: 'telegram', senderId: '100000001'})).text, /OFF/);
  sessions = [{id: 'a1', status: 'open', url: 'https://www.aldi.us/'}];
  assert.equal(await h({cleanedBody: 'close the browser'}, chat), undefined, 'off: the assistant');
  assert.match((await cmd.handler({args: 'on', channel: 'telegram', senderId: '999'})).text, /Only the owner/);
  assert.match((await cmd.handler({args: 'on', channel: 'telegram', senderId: '100000001'})).text, /ON/);
});
