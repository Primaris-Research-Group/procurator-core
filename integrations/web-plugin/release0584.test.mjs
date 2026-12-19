// 0.58.4 (Dec 17, live pilot de54c7ca): 33 of 40 read-only test tasks stopped at "Task has not been activated by its owner" because
// the assistant never called web_task_review. web_task_prepare now carries the conversation, so the server can start a read-only
// task at once (integrations/web/test_0584.py), and the tool texts say to finish with web_task_complete alone before closing the
// browser, and to type the owner's own email as {{owner.email}} on a sign-up form he asked for.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerTasks, SPEED} from './tasks.mjs';

const ID = '27605a5c67364070';
const CHAT = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 'chat-1', accountId: 'default'};

function rig(answers = {}) {
  const calls = [], tools = new Map();
  const call = async (action, args, privileged) => { calls.push([action, args, privileged]); const a = answers[action]; return typeof a === 'function' ? a(args) : a ?? {}; };
  const api = {registerTool: (factory, opts) => tools.set(opts.name, factory), registerCommand() { },
    runtime: {system: {enqueueSystemEvent: () => true, requestHeartbeat() { }}, agent: {session: {getSessionEntryAsync: async () => ({sessionId: CHAT.sessionId})}}}};
  registerTasks(api, call, () => { });
  SPEED.runner = null; SPEED.chat = null; SPEED.notify = null;
  const run = async (name, args, ctx = CHAT) => JSON.parse((await tools.get(name)(ctx).execute('t', args)).content[0].text);
  return {calls, run, tools, of: a => calls.filter(c => c[0] === a)};
}
const PREP = {request_id: 'read-0584-01', session_id: 'b'.repeat(16), title: 'Cable price', goal: 'Read the price.', mode: 'research'};

test('web_task_prepare sends the conversation, so a read-only task can start without a review', async () => {
  const h = rig({task_prepare: {id: ID, status: 'active', autostarted: true, next: 'Started read-only; no /webtask is needed …'}, task_lane: {id: ID, worker: false, handoff: false}});
  const out = await h.run('web_task_prepare', PREP);
  assert.equal(out.autostarted, true);
  const sent = h.of('task_prepare')[0][1];
  assert.deepEqual(sent.runtime_context, {agentId: 'main', sessionKey: CHAT.sessionKey, sessionId: CHAT.sessionId, accountId: 'default'});
  assert.equal(sent.request_id, PREP.request_id);
});

test('without a task conversation, preparing still works and simply sends none', async () => {
  const h = rig({task_prepare: {id: ID, status: 'draft'}});
  const out = await h.run('web_task_prepare', PREP, {agentId: 'phone', sessionKey: 'agent:phone:call-1', sessionId: 'p'});
  assert.equal(out.status, 'draft');
  assert.equal('runtime_context' in h.of('task_prepare')[0][1], false);
});

test('a task that starts at prepare is offered to the worker like one started at review', async () => {
  const h = rig({task_prepare: {id: ID, status: 'active', autostarted: true, next: 'Started'}, task_lane: {id: ID, worker: true, handoff: false}});
  SPEED.runner = async () => ({queued: true});      // two-speed on; the server's task_lane says whether it is due (not yet: no requirements)
  const out = await h.run('web_task_prepare', PREP);
  SPEED.runner = null;
  assert.equal(out.worker, undefined);
  assert.deepEqual(h.of('task_lane').map(c => c[1]), [{id: ID}], 'the id comes from the answer: prepare has no id of its own yet');
});

test('the tool texts: research starts at once, complete alone before closing, the owner\'s email as a placeholder', () => {
  const h = rig();
  const desc = n => h.tools.get(n)(CHAT).description;
  const params = n => JSON.stringify(h.tools.get(n)(CHAT).parameters);
  assert.match(params('web_task_prepare'), /it starts at once \(no web_task_review, no card\) unless the owner set \/cards all/);
  assert.match(desc('web_task_complete'), /Call it ALONE \(never in the same batch as web_browser_close\)/);
  const reg = readFileSync(new URL('./register.mjs', import.meta.url), 'utf8');
  assert.match(reg, /type HIS email as \{\{owner\.email\}\} \(never a plain, guessed or made-up address\)/);
  assert.match(reg, /Dashboard › Settings › Your details for forms/);
});
