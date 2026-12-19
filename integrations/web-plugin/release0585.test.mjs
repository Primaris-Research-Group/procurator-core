// 0.58.5 A4: the server resolves a browser ID sent as a task ID to that browser's one open task of this conversation and answers with
// the task's own id (integrations/web/test_0585_a4.py). The plugin then works with that id: the routine-step worker that takes a
// read-only task once its requirements are written is handed the task, never the browser ID.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerTasks, SPEED, CHAT_STEPS} from './tasks.mjs';
import {taskFor} from './taskbind.mjs';

const ID = '27605a5c67364070', BROWSER = 'b'.repeat(16);
const CHAT = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 'chat-1', accountId: 'default'};

function rig(answers) {
  const calls = [], tools = new Map();
  const call = async (action, args) => { calls.push([action, args]); const a = answers[action]; return typeof a === 'function' ? a(args) : a ?? {}; };
  const api = {registerTool: (factory, opts) => tools.set(opts.name, factory), registerCommand() { },
    runtime: {system: {enqueueSystemEvent: () => true, requestHeartbeat() { }}, agent: {session: {getSessionEntryAsync: async () => ({sessionId: CHAT.sessionId})}}}};
  registerTasks(api, call, () => { });
  const started = [];
  SPEED.runner = async x => { started.push(x); await x.save('accepted'); return {queued: true, status: 'accepted', lane: 'worker:claude-haiku-5-5'}; };
  SPEED.chat = null; SPEED.notify = null;
  const run = async (name, args) => JSON.parse((await tools.get(name)(CHAT).execute('t', args)).content[0].text);
  return {started, run, of: a => calls.filter(c => c[0] === a)};
}

test('requirements written with a browser ID hand the worker the task the server resolved, not the browser', async () => {
  const h = rig({
    task_requirements: () => ({id: ID, resolved: {browser: BROWSER, id: ID}, requirements: [{n: 1, requirement: 'the price'}], next: 'Now take the first step.'}),
    task_lane: a => ({id: a.id, worker: true, handoff: true, cheap_model: 'haiku', steps_used: 0, max_steps: 40, mode: 'research', browser_session: BROWSER}),
    task_resume_claim: {claimed: true}});
  const out = await h.run('web_task_requirements', {id: BROWSER, requirements: ['the price']});
  assert.equal(h.started.length, 1);
  assert.equal(h.started[0].event_id, 'autostart:' + ID);
  assert.deepEqual(h.of('task_lane').map(c => c[1].id), [ID]);
  assert.match(out.next, new RegExp('has task ' + ID));
  assert.doesNotMatch(out.next, new RegExp(BROWSER));
});

// After one resolved call the plugin keeps using the task's own id for that browser ID in this conversation: every later call is sent
// with it (task_step, task_get, task_complete, which the error path's page read also uses), the conversation's task (taskFor, which
// the failed-turn hook looks up in the captured map) is the task, and the chat's steps count for the task, so its third goes to the
// worker under the task's id.
const resolvedRig = (BROWSER) => {   // each test its own browser ID: the plugin remembers a resolution for the gateway's life
  const calls = [], tools = new Map();
  const answer = (action, a) => {
    const resolved = a.id === BROWSER ? {resolved: {browser: BROWSER, id: ID}} : {};
    if (action === 'task_lane') return {id: a.id, worker: true, cheap_model: 'haiku', steps_used: 3, max_steps: 40, mode: 'research', browser_session: BROWSER};
    if (action === 'task_handoff') return {claimed: true, event_id: 'handoff:' + a.id + ':1', n: 1};
    if (action === 'task_complete') return {id: ID, status: 'complete', ...resolved};
    return {id: ID, status: 'completed', ...resolved};
  };
  const call = async (action, args) => { calls.push([action, args]); return answer(action, args); };
  const api = {registerTool: (factory, opts) => tools.set(opts.name, factory), registerCommand() { },
    runtime: {system: {enqueueSystemEvent: () => true, requestHeartbeat() { }}, agent: {session: {getSessionEntryAsync: async () => ({sessionId: CHAT.sessionId})}}}};
  registerTasks(api, call, () => { });
  const started = [];
  SPEED.runner = async x => { started.push(x); await x.save('accepted'); return {queued: true, status: 'accepted', lane: 'worker:claude-haiku-5-5'}; };
  SPEED.chat = null; SPEED.notify = null;
  const run = async (name, args) => JSON.parse((await tools.get(name)(CHAT).execute('t', args)).content[0].text);
  return {started, run, of: a => calls.filter(c => c[0] === a)};
};

test('after a resolved call, later calls with the browser ID go out with the task ID and the conversation\'s task is the task', async () => {
  CHAT_STEPS.clear();
  const BROWSER = 'c'.repeat(16), h = resolvedRig(BROWSER);
  await h.run('web_task_get', {id: BROWSER});
  assert.equal(taskFor(CHAT.sessionKey), ID);
  await h.run('web_task_step', {id: BROWSER, request_id: 'r-1', steps: [{kind: 'click', ref: 'e1'}]});
  await h.run('web_task_get', {id: BROWSER});
  await h.run('web_task_complete', {id: BROWSER, answer: 'Open 9 to 5', outcome: 'found'});
  assert.deepEqual(h.of('task_step').map(c => c[1].id), [ID]);
  assert.deepEqual(h.of('task_get').map(c => c[1].id), [BROWSER, ID], 'only the first call carries the browser ID');
  assert.deepEqual(h.of('task_complete').map(c => c[1].id), [ID]);
});

test('chat steps sent with the browser ID count for the task: the third goes to the worker under the task\'s id', async () => {
  CHAT_STEPS.clear();
  const BROWSER = 'd'.repeat(16), h = resolvedRig(BROWSER);
  const step = n => h.run('web_task_step', {id: BROWSER, request_id: 'r-' + n, steps: [{kind: 'click', ref: 'e1'}]});
  assert.equal((await step(1)).status, 'completed'); assert.equal((await step(2)).status, 'completed');
  const third = await step(3);
  assert.equal(third.status, 'worker_has_task'); assert.equal(third.id, ID);
  assert.equal(h.of('task_step').length, 2);
  assert.deepEqual(h.of('task_handoff').map(c => c[1].id), [ID]);
  assert.equal(h.started.length, 1); assert.equal(h.started[0].event_id, 'handoff:' + ID + ':1');
});

// A remembered resolution ends with its task: a later task on the same browser in the same conversation is reached with the
// browser ID, never sent the old task's id. The server is a small model of one browser S whose current task changes.
const T1 = '1'.repeat(16), T2 = '2'.repeat(16);
const browserRig = S => {
  const calls = [], tools = new Map(), state = {current: T1, ended: {}};
  const call = async (action, a) => {
    calls.push([action, a.id]);
    let id = a.id, resolved = {};
    if (id === S) {
      if (!state.current) throw new Error('No task yet for browser ' + S + ': call web_task_prepare first.');
      id = state.current; resolved = {resolved: {browser: S, id}};
    }
    if (state.ended[id] && action !== 'task_get') throw new Error('Task is ' + state.ended[id] + '. Check its pending question, approval, or expiry.');
    if (state.ended[id]) return {id, status: state.ended[id], ...resolved};
    if (action === 'task_complete') { state.ended[id] = 'complete'; state.current = null; return {id, status: 'complete', ...resolved}; }
    return {id, status: 'active', ...resolved};
  };
  const api = {registerTool: (factory, opts) => tools.set(opts.name, factory), registerCommand() { },
    runtime: {system: {enqueueSystemEvent: () => true, requestHeartbeat() { }}, agent: {session: {getSessionEntryAsync: async () => ({sessionId: CHAT.sessionId})}}}};
  registerTasks(api, call, () => { });
  SPEED.runner = null; SPEED.chat = null; SPEED.notify = null;
  const run = async (name, args) => JSON.parse((await tools.get(name)(CHAT).execute('t', args)).content[0].text);
  return {state, run, sent: a => calls.filter(c => c[0] === a).map(c => c[1])};
};

test('a resolution ends with its task: after T1 completes, a call with the browser ID reaches T2 prepared there', async () => {
  const S = 'e'.repeat(16), h = browserRig(S);
  assert.equal((await h.run('web_task_get', {id: S})).id, T1);
  assert.equal((await h.run('web_task_complete', {id: S, answer: 'Open 9 to 5', outcome: 'found'})).status, 'complete');
  h.state.current = T2;                                                   // T2 prepared and started on S
  assert.equal((await h.run('web_task_get', {id: S})).id, T2);
  assert.deepEqual(h.sent('task_get'), [S, S]);
  assert.deepEqual(h.sent('task_complete'), [T1]);
  assert.equal(taskFor(CHAT.sessionKey), T2);
});

test('a task that ended out of sight (stopped, expired) is dropped when the server says so, and the call goes once more with the browser ID', async () => {
  const S = 'f'.repeat(16), h = browserRig(S);
  await h.run('web_task_get', {id: S});
  h.state.ended[T1] = 'cancelled'; h.state.current = T2;                  // the owner's /webstop, then a new task on S
  assert.equal((await h.run('web_task_step', {id: S, request_id: 'r-1', steps: [{kind: 'click', ref: 'e1'}]})).id, T2);
  assert.deepEqual(h.sent('task_step'), [T1, S]);
  const S2 = '9'.repeat(16), g = browserRig(S2);
  await g.run('web_task_get', {id: S2});
  g.state.ended[T1] = 'expired'; g.state.current = T2;
  assert.equal((await g.run('web_task_get', {id: S2})).id, T2);
  assert.deepEqual(g.sent('task_get'), [S2, T1, S2]);
  await g.run('web_task_get', {id: S2});
  assert.deepEqual(g.sent('task_get'), [S2, T1, S2, T2], 'the new resolution is kept');
});

// 0.58.5 A5: web_task_complete states the limits the server enforces (task_controller.COMPLETE_LIMITS), in its schema and its
// description, so the assistant never meets "Unsupported text or length" for a limit it was not told.
test('web_task_complete states the server\'s own limits for each field', async () => {
  const fs = await import('node:fs');
  const py = fs.readFileSync(new URL('../web/task_controller.py', import.meta.url), 'utf8');
  const m = /^COMPLETE_LIMITS=\{([^}]*)\}/m.exec(py);
  assert.ok(m, 'task_controller.py keeps COMPLETE_LIMITS');
  const server = Object.fromEntries([...m[1].matchAll(/'(\w+)':(\d+)/g)].map(x => [x[1], Number(x[2])]));
  assert.deepEqual(Object.keys(server).sort(), ['answer', 'note', 'page']);
  const tools = new Map();
  registerTasks({registerTool: (factory, opts) => tools.set(opts.name, factory), registerCommand() { }}, async () => ({}), () => { });
  const tool = tools.get('web_task_complete')(CHAT), p = tool.parameters.properties, item = p.requirements_check.items.properties;
  assert.equal(p.answer.maxLength, server.answer); assert.equal(item.page.maxLength, server.page); assert.equal(item.note.maxLength, server.note);
  const n = x => x.toLocaleString('en-US');
  assert.match(tool.description, new RegExp(`answer: up to ${n(server.answer)} characters, line breaks allowed`));
  assert.match(tool.description, new RegExp(`note: up to ${n(server.note)} characters, line breaks allowed`));
  assert.match(tool.description, new RegExp(`page: up to ${n(server.page)} characters`));
  assert.match(tool.description, /no other control or direction characters/);
});
