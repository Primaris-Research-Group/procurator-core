// 0.58.3 (Dec 16): fewer approval cards on routine errands, plugin side: what the tool offers, what the models are told, and /cards.
// The rules and that day's 62 cards are in integrations/web/test_0583_cards.py.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {TASK_TEXT, GRANT_RULES, GRANT_WORKER, registerTasks} from './tasks.mjs';
import {WORKER_TEXT} from './webextras.mjs';

test('web_task_prepare offers the repeated step, the owner\'s files as a source, and "show me each step"', () => {
  const src = fs.readFileSync(new URL('./tasks.mjs', import.meta.url), 'utf8');
  assert.match(src, /prepare\[3\]\.properties\.repeat_step=\{type:'object',additionalProperties:false,required:\['label','count'\]/);
  assert.match(src, /Never a button that pays, orders, books, agrees, claims credit, applies, sends, deletes or finishes an exam/);
  assert.match(src, /prepare\[3\]\.properties\.source_files=\{type:'array',maxItems:5/);
  assert.match(src, /prepare\[3\]\.properties\.cards=\{type:'string',enum:\['fewer','all'\]/);
});

test('both models are told what the task card covers and what still needs a card', () => {
  assert.match(GRANT_RULES, /ONE task approval also covers plain saves of his own content/);
  assert.match(GRANT_RULES, /you do NOT send a review or ask in chat for them/);
  assert.match(GRANT_RULES, /agreements, applications and other submissions to a person or an organization, deleting, who can see something, payment and sign-in always do/);
  assert.ok(TASK_TEXT('abc').includes(GRANT_RULES));
  assert.ok(WORKER_TEXT('abc', 'Haiku').includes(GRANT_WORKER));
  assert.doesNotMatch(GRANT_WORKER, /web_browser_review/);   // the worker has no review tool
  assert.match(GRANT_WORKER, /A step that returns needs_separate_review still ends your turn: agreements/);
});

test('/cards shows the mode, changes it as the owner only, and refuses anything else', async () => {
  const commands = [], calls = [];
  let mode = 'fewer';
  const api = {registerCommand: c => commands.push(c), registerTool: () => {}, on: () => {}, logger: {info() {}, warn() {}, error() {}}};
  const call = async (action, args, privileged) => { calls.push([action, args, privileged]); if (args.mode) mode = args.mode; return {mode}; };
  try { registerTasks(api, call, ctx => { if (!ctx.owner) throw new Error('Owner only.'); }); } catch (_) { /* other registrations may need more of the api */ }
  const cmd = commands.find(c => c.name === 'cards');
  assert.ok(cmd && cmd.requireAuth && cmd.acceptsArgs);
  assert.match((await cmd.handler({owner: true, args: ''})).text, /^Approval cards: FEWER\./);
  assert.deepEqual(calls.at(-1), ['cards_mode', {}, undefined]);
  const all = await cmd.handler({owner: true, args: ' ALL '});
  assert.match(all.text, /^Approval cards: ALL\. Every save, tick and submit comes to you as its own card/);
  assert.deepEqual(calls.at(-1), ['cards_mode', {mode: 'all'}, true]);
  assert.match((await cmd.handler({owner: true, args: 'fewer'})).text, /Still a card every time: money, agreements, sign-in/);
  const word = await cmd.handler({owner: true, args: 'word'});      // 0.59.23: on the owner's word
  assert.match(word.text, /^Approval cards: ON YOUR WORD\.[^]*Still a card: an order or a payment[^]*Back to cards: \/cards fewer/);
  assert.deepEqual(calls.at(-1), ['cards_mode', {mode: 'word'}, true]);
  assert.equal((await cmd.handler({owner: true, args: 'none'})).text, 'Use /cards fewer, /cards all or /cards word.');
  assert.equal((await cmd.handler({owner: false, args: 'all'})).text, 'Owner only.');
});
