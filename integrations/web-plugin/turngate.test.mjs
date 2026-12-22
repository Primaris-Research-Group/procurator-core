// v0.4.0 plan, MA-04: X and run turns never take the owner's chat slot. With the gateway's limit at 2 or more, one slot stays
// Core's and the conversations share the rest, one turn per thread at a time, in order. With the limit at 1, a conversation
// turn starts only while the chat is idle. A queue that is too long refuses; a turn that waits past its deadline is dropped,
// and says so. Fixed-latency stubs only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {TurnGate} from './conversations.mjs';

const tick = (ms = 0) => new Promise(r => setTimeout(r, ms));
function stub(ms) {
  const log = [];
  let live = 0, peak = 0;
  const fn = name => async () => { live++; peak = Math.max(peak, live); log.push('start ' + name); await tick(ms); log.push('end ' + name); live--; return name; };
  return {fn, log, peak: () => peak};
}

test('limit 2: one slot is the chat\'s; two conversations take turns, never both at once', async () => {
  const s = stub(20), g = new TurnGate({capacity: async () => 2, chatBusy: () => true});
  const all = await Promise.all([g.run('x', s.fn('x1')), g.run('run-a', s.fn('a1')), g.run('x', s.fn('x2'))]);
  assert.deepEqual(all, ['x1', 'a1', 'x2']);
  assert.equal(s.peak(), 1, 'Core keeps its slot while the chat is busy');
});

test('limit 3: conversations use the two slots Core does not need, one turn per thread, in order', async () => {
  const s = stub(20), g = new TurnGate({capacity: async () => 3, chatBusy: () => false});
  await Promise.all([g.run('x', s.fn('x1')), g.run('x', s.fn('x2')), g.run('run-a', s.fn('a1'))]);
  assert.equal(s.peak(), 2);
  assert.ok(s.log.indexOf('end x1') < s.log.indexOf('start x2'), 'one thread: one turn at a time, in order');
});

test('limit 1: a conversation turn waits while the owner\'s chat is running', async () => {
  let busy = true;
  const s = stub(5), g = new TurnGate({capacity: async () => 1, chatBusy: () => busy, pollMs: 5});
  const p = g.run('x', s.fn('x1'));
  await tick(30);
  assert.deepEqual(s.log, [], 'not started while the chat runs');
  busy = false;
  assert.equal(await p, 'x1');
  assert.match(g.status().note, /one model slot/);
});

test('backpressure and deadlines: a long queue refuses at once, a stale wait is dropped and says so', async () => {
  const s = stub(50), g = new TurnGate({capacity: async () => 2, chatBusy: () => false, maxQueue: 2, maxWaitMs: 30, pollMs: 5});
  const first = g.run('x', s.fn('x1'));
  const second = g.run('x', s.fn('x2'));
  await assert.rejects(g.run('x', s.fn('x3')), /already has 2 messages waiting/);
  await assert.rejects(second, /waited too long/);
  assert.equal(await first, 'x1');
  assert.ok(!s.log.includes('start x2'), 'a dropped turn never runs');
});

test('an idle conversation costs nothing: no capacity read, no model call', async () => {
  let reads = 0;
  const g = new TurnGate({capacity: async () => { reads++; return 2; }, chatBusy: () => false});
  await tick(20);
  assert.equal(reads, 0);
  assert.deepEqual(g.status().running, 0);
});
