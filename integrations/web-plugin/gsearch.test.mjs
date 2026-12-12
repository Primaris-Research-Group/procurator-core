import test from 'node:test';
import assert from 'node:assert/strict';
import {registerGoogleSearch, CardLines, parseCommand, statusText, taskOf, DESCRIPTION} from './gsearch.mjs';

function fakeApi() {
  const api = {tools: [], hooks: {}, commands: {}};
  api.registerTool = (t, opts) => api.tools.push({t, opts});
  api.on = (name, fn) => { api.hooks[name] = fn; };
  api.registerCommand = c => { api.commands[c.name] = c; };
  return api;
}
const reply = {available: true, searched: true, card: 'g#1', card_link: 'https://a.example/assistant/dashboard/searches/1'};

test('the session decides, not the model', async () => {
  const api = fakeApi(), sent = [];
  registerGoogleSearch(api, {call: async (a, args, p) => { sent.push({a, args, p}); return reply; }, ownerContext: () => {}});
  const {t, opts} = api.tools[0];
  assert.equal(opts.name, 'google_search');
  await t({sessionKey: 'agent:main:telegram:direct:1'}).execute('x', {query: 'q', session_kind: 'chat', task: 'T-1'});
  assert.deepEqual(sent[0], {a: 'google_search', args: {query: 'q', since: undefined, session_kind: 'chat', task: undefined}, p: undefined});
  await t({sessionKey: 'agent:main:mission-weekly'}).execute('x', {query: 'q'});
  assert.equal(sent[1].args.session_kind, 'mission');
  await t({sessionKey: 'agent:main:deepwork-12-l1'}).execute('x', {query: 'q', since: '2026-11-01'});
  assert.equal(sent[2].args.session_kind, 'job');
  assert.equal(sent[2].args.task, 'T-12');
  assert.equal(sent[2].args.since, '2026-11-01');
});

test('a refusal comes back as an error result', async () => {
  const api = fakeApi();
  registerGoogleSearch(api, {call: async () => { throw new Error('That search carries labeled health details'); }, ownerContext: () => {}});
  const r = await api.tools[0].t({sessionKey: 'agent:main:telegram:direct:1'}).execute('x', {query: 'q'});
  assert.equal(r.isError, true);
  assert.match(r.content[0].text, /health/);
});

test('card line sent once, as its own message right after the next reply in the same chat, not when the model already gave it (0.54.4)', async () => {
  const api = fakeApi(), sent = [];
  registerGoogleSearch(api, {call: async () => reply, ownerContext: () => {}, notify: async (m, k) => { sent.push([m, k]); }, now: () => 7});
  const chat = 'agent:main:telegram:direct:1';
  assert.equal(api.hooks.message_sending, undefined);                       // nothing rewrites outgoing messages
  await api.tools[0].t({sessionKey: chat}).execute('x', {query: 'q'});
  api.hooks.message_sent({content: 'Answer', success: true}, {sessionKey: 'agent:main:deepwork-3-l1'});
  api.hooks.message_sent({content: 'Answer.\n', success: true}, {sessionKey: chat});
  api.hooks.message_sent({content: 'Second chunk', success: true}, {sessionKey: chat});
  await new Promise(r => setTimeout(r, 5));
  assert.deepEqual(sent, [['Google sources: ' + reply.card_link, 'procurator-gsearch:7']]);
  await api.tools[0].t({sessionKey: chat}).execute('x', {query: 'q'});
  api.hooks.message_sent({content: 'See ' + reply.card_link, success: true}, {sessionKey: chat});
  await new Promise(r => setTimeout(r, 5));
  assert.equal(sent.length, 1);
  // Telegram names no session: the owner's chat entries are taken
  const lines = new CardLines();
  lines.add(chat, 'L9'); lines.add('agent:main:deepwork-3-l1', 'L8');
  assert.equal(lines.takeChat('x'), 'Google sources: L9');
});

test('no card line for task sessions (the task message gets it) and none after the time limit', async () => {
  let now = 0;
  const lines = new CardLines({ttlMs: 1000, now: () => now});
  lines.add('k', 'L1'); lines.add('k', 'L1'); lines.add('k', 'L2');
  assert.equal(lines.take('k'), 'Google sources: L1 · L2');
  lines.add('k', 'L3'); now = 5000;
  assert.equal(lines.take('k'), '');
  const api = fakeApi(), dw = {};
  registerGoogleSearch(api, {call: async (a, args) => a === 'gsearch_task_line' ? {line: 'Google sources: X (' + args.task + ')'} : reply, ownerContext: () => {}, dw});
  await api.tools[0].t({sessionKey: 'agent:main:deepwork-3-l1'}).execute('x', {query: 'q'});
  assert.equal(api.hooks.message_sent({content: 'x', success: true}, {sessionKey: 'agent:main:deepwork-3-l1'}), undefined);
  assert.equal(await dw.cardLine({id: 'T-3'}), 'Google sources: X (T-3)');
});

test('/gsearch commands', async () => {
  assert.equal(parseCommand(''), null);
  assert.deepEqual(parseCommand('off'), {action: 'gsearch_set', args: {enabled: false}});
  assert.deepEqual(parseCommand('Finder Off'), {action: 'gsearch_set', args: {finder: false}});
  assert.deepEqual(parseCommand('cap 1200'), {action: 'gsearch_set', args: {month_cap: 1200}});
  assert.deepEqual(parseCommand('budget $2.50'), {action: 'gsearch_set', args: {daily_usd: 2.5}});
  assert.deepEqual(parseCommand('forget g#14'), {action: 'gsearch_forget', args: {card: 'g#14'}});
  assert.throws(() => parseCommand('cap lots'), /Use: \/gsearch/);
  const api = fakeApi(), seen = [];
  const status = {key_set: true, enabled: true, model: 'gemini-3.6-flash', searches_month: 3, month_cap: 4000, free_month: 5000, spent_24h_usd: 0.01,
    daily_usd: 1, finder: true, finder_pages: 3, card_days: 30, cards: 3, last: [{card: 'g#3', when: '2026-11-23 08:00', query: 'q', searched: true}]};
  registerGoogleSearch(api, {call: async (a, args, p) => { seen.push([a, p]); return a === 'gsearch_forget' ? {forgotten: 'g#3'} : status; }, ownerContext: () => {}});
  const c = api.commands.gsearch;
  assert.match((await c.handler({args: ''})).text, /Google Search: on\. Model gemini-3\.6-flash\.\nThis month: 3 of 4000/);
  assert.match((await c.handler({args: 'cap 10'})).text, /^Saved\. /);
  assert.equal((await c.handler({args: 'forget g#3'})).text, 'Card g#3 deleted.');
  assert.ok(seen.every(([, p]) => p === true), 'owner actions go to the owner socket');
  const refused = fakeApi();
  registerGoogleSearch(refused, {call: async () => status, ownerContext: () => { throw new Error('Owner only.'); }});
  assert.equal((await refused.commands.gsearch.handler({args: 'off'})).text, 'Owner only.');
});

test('status text without a key, and the task pattern', () => {
  assert.match(statusText({key_set: false, enabled: true, model: 'm', searches_month: 0, month_cap: 1, free_month: 5000, spent_24h_usd: 0, daily_usd: 1,
    finder: false, finder_pages: 3, card_days: 30, cards: 0}), /NOT SET UP \(dashboard › Settings › API keys › Google Gemini\)[\s\S]*finder\): off/);
  assert.equal(taskOf('agent:main:deepwork-7-p2-l1'), 'T-7');
  assert.equal(taskOf('agent:main:deepwork-7-v1'), 'T-7');
  assert.equal(taskOf('agent:main:telegram:direct:1'), null);
  assert.match(DESCRIPTION, /search_web/);
});
