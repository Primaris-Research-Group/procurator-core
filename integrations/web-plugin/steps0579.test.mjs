// 0.57.9, from the server's record of the Dec 13 ALDI errand (browser task 4b2df8d2: 10 products in 81 steps, 38 failed attempts).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerTasks, TASK_TEXT, SHOP_TEXT, STALE_CONTROL} from './tasks.mjs';
import {WORKER_TEXT, speedRunner} from './webextras.mjs';

const ID = '4b2df8d2468f407b', BROWSER = '63e4837330e74132';
const CTX = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's1'};
const PAGE = {id: BROWSER, snapshot: {url: 'https://www.example-shop.com/products/1', title: 'Lentils', text: '<untrusted>Lentils 16 oz</untrusted>',
  controls: [{ref: 'e7', tag: 'button', type: '', role: '', label: 'View Cart. Items in cart: 22, Saving $2.80', disabled: false, value: '', options: []},
             {ref: 'e31', tag: 'button', type: '', role: 'combobox', label: 'Quantity 1', disabled: false, value: '', options: []},
             {ref: 'e32', tag: 'button', type: '', role: '', label: 'Add to cart', disabled: false, value: '', options: []}]}};

function tool(name, call) {
  const tools = {};
  const api = {registerTool: (make, o) => { tools[o.name] = make(CTX); }, registerCommand: () => {}, on: () => {}};
  registerTasks(api, call, () => {});
  return tools[name];
}
function broker(stepError, {read = PAGE, task = {id: ID, spec: {session_id: BROWSER}}} = {}) {
  const calls = [];
  const call = async (action, args) => {
    calls.push([action, args]);
    if (action === 'task_step') throw new Error(stepError);
    if (action === 'task_get') return task;
    if (action === 'snapshot') { if (read instanceof Error) throw read; return read; }
    return {};
  };
  return {calls, call};
}
const STEP = {id: ID, request_id: 'r-0001', steps: [{kind: 'click', ref: 'e41'}]};

test('a step refused for naming a control the page read does not hold answers with the page as it is now', async () => {
  for (const error of ['Use an enabled control from the latest snapshot. ROUTE LADDER: a refused or empty step is not the end of the task.',
    '"View Cart. Items in cart: 21, Saving $2.80" is no longer on the page (the page changed since your last read). Nothing was done. Take a fresh web_browser_snapshot and use a ref from it.',
    '"Add" now matches more than one control (the page changed since your last read). Nothing was done.']) {
    assert.match(error, STALE_CONTROL);
    const b = broker(error);
    const r = await tool('web_task_step', b.call).execute('x', STEP);
    assert.equal(r.isError, true);
    const text = r.content[0].text;
    assert.ok(text.startsWith(error), 'the refusal itself comes first, whole');
    assert.match(text, new RegExp('The page as it is NOW follows \\(a fresh read of browser ' + BROWSER));
    assert.match(text, /e32 button \\"Add to cart\\"/);
    assert.match(text, /Items in cart: 22/, 'the count the model was after is on the page it is given');
    assert.match(text, /<untrusted>Lentils 16 oz<\/untrusted>/, 'page text arrives fenced, as in any read');
    assert.deepEqual(b.calls.map(c => c[0]), ['task_step', 'task_get', 'snapshot']);
    assert.deepEqual(b.calls[2][1], {id: BROWSER}, 'a plain read of the task\'s own browser');
    assert.deepEqual(b.calls[1][1].runtime_context, {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's1'});
  }
});

test('any other refusal, and a read that fails, leave the message as it was', async () => {
  for (const error of ['Task action limit reached. A fresh owner-approved task is required.', 'This task is bound to another conversation. Request a fresh owner task review.',
    'Review each click/navigation/upload/key press separately from entering fields.', 'That control is disabled on the page right now.']) {
    const b = broker(error);
    const r = await tool('web_task_step', b.call).execute('x', STEP);
    assert.deepEqual([r.isError, r.content[0].text], [true, error]);
    assert.deepEqual(b.calls.map(c => c[0]), ['task_step']);
  }
  const stale = 'Use an enabled control from the latest snapshot.';
  for (const b of [broker(stale, {read: new Error('page_busy')}), broker(stale, {task: {id: ID, spec: {}}}), broker(stale, {read: {ok: true}})]) {
    const r = await tool('web_task_step', b.call).execute('x', STEP);
    assert.deepEqual([r.isError, r.content[0].text], [true, stale]);
  }
});

test('the shopping guidance reaches the main model and the worker, and says the three things the record showed', () => {
  for (const text of [TASK_TEXT(ID), WORKER_TEXT(ID, 'claude-haiku-5-5'), WORKER_TEXT(ID, 'claude-haiku-5-5', {round: 3, prior: 'added lentils'})]) assert.ok(text.includes(SHOP_TEXT));
  assert.match(SHOP_TEXT, /Open the product through its link/);
  assert.match(SHOP_TEXT, /do not press product tiles or Add buttons inside a results grid or carousel/);
  assert.match(SHOP_TEXT, /as a SEPARATE step, press Enter/);
  assert.match(SHOP_TEXT, /Do NOT open the cart after each product/);
  assert.match(SHOP_TEXT, /Open the cart once, at the end/);
  assert.doesNotMatch(SHOP_TEXT, /[`$]\{?/, 'plain words: it sits inside two templates');
  assert.ok(SHOP_TEXT.length < 1300, String(SHOP_TEXT.length));
});

// From the server's record of browser task a2b80ac00ba645ea (the first errand on 0.57.8): the worker began three of its four runs with a
// page read under a wrong browser id ("Unknown browser session"), and ended its runs after 1, 19, 8 and 5 steps.
function worker({report, lanes}) {
  const calls = [], woke = [], notes = [];
  let run = 0, asked = 0;
  const gateway = async (m, p) => { calls.push([m, p]); if (m === 'agent') return {runId: 'w' + (++run), status: 'accepted'}; if (m === 'agent.wait') return {status: 'ok', terminalReply: report}; return {}; };
  const call = async (a, b) => { calls.push(['broker', a, b]); if (a === 'task_lane' && b.after) return lanes[asked++] ?? {}; return {}; };
  const runner = speedRunner(gateway, call, {notify: async (m, k) => { notes.push([m, k]); }});
  const start = () => runner({id: ID, lane: {cheap_model: 'haiku', steps_used: 5, browser_session: BROWSER}, event_id: 'activate:' + ID, save: async () => {}, wake: async t => { woke.push(t); }});
  return {calls, woke, notes, start};
}
const tick = (ms = 25) => new Promise(r => setTimeout(r, ms));

test('the worker is told which browser is the task\'s, in every round', async () => {
  const h = worker({report: 'Added eggs and milk.', lanes: [{again: true, steps_used: 13, max_steps: 120}, {again: false, why: 'the round took 1 steps'}]});
  await h.start(); await tick();
  const sent = h.calls.filter(c => c[0] === 'agent').map(c => c[1].message);
  assert.equal(sent.length, 2);
  for (const m of sent) assert.match(m, new RegExp('The task\'s browser is ' + BROWSER + ': web_browser_snapshot id=' + BROWSER));
  assert.doesNotMatch(WORKER_TEXT(ID, 'claude-haiku-5-5', {browser: 'not-an-id'}), /The task's browser is/);
  assert.match(sent[0], /do NOT end your turn while routine work of the task remains/);
});

test('a worker that says the main model is needed ends the rounds itself; otherwise the server is asked as before', async () => {
  let h = worker({report: 'NEEDS MAIN: the cart is empty but the task says to leave what is in it. Ask the owner.', lanes: [{again: true, steps_used: 30, max_steps: 120}]});
  await h.start(); await tick();
  assert.equal(h.calls.filter(c => c[1] === 'task_lane' && c[2].after).length, 0, 'the server is not asked for another round');
  assert.equal(h.calls.filter(c => c[0] === 'agent').length, 1); assert.equal(h.woke.length, 1); assert.match(h.woke[0], /NEEDS MAIN: the cart is empty/);
  h = worker({report: 'Added oats. The main thing left is spaghetti; no one NEEDS MAIN here.', lanes: [{again: true, steps_used: 13, max_steps: 120}, {again: false}]});
  await h.start(); await tick();
  assert.equal(h.calls.filter(c => c[0] === 'agent').length, 2, 'the words must open the report to count');
  assert.equal(h.notes.length, 1); assert.match(h.notes[0][0], /still working, 13 of 120 steps used/);
});
