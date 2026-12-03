// 0.38.5 (Nov 18). A project with 50+ chats reported exactly 50; the Library reported ~100 of 215 names.
// Both lists are virtualized: rows above the viewport leave the DOM as you scroll. The readers re-read only
// what was on screen and REPLACED their result each round, so the walk ended as soon as scrolling dropped as
// many rows as it revealed. These tests simulate that DOM without a browser. If they fail, the reader has gone
// back to trusting one window — do not raise the window size to make them pass; keep accumulating.
const { test } = require('node:test');
const assert = require('node:assert/strict');
require('./driver-test-env.cjs');
const { projectChats } = require('./runner.cjs');

// A list of `total` chats where only `window` rows exist in the DOM at a time; each read scrolls the window on.
function virtualPage(total, window = 50) {
  let at = 0;
  const url = i => `https://chatgpt.com/c/${String(i).padStart(8, '0')}-aaaa-bbbb-cccc-dddddddddddd`;
  return {
    reads: 0,
    locator() { return { first: () => ({ getByRole: () => ({ count: async () => 0 }) }) }; },
    getByRole() { return { count: async () => 0 }; },
    async waitForFunction() { return true; },
    async waitForLoadState() { return true; },
    async waitForTimeout() { return true; },
    async evaluate(fn) {
      const src = String(fn);
      if (src.includes('slice(0,12)')) return url(0);                 // head(): stability probe
      if (!src.includes('position')) return undefined;                 // the scroll helper
      this.reads++;
      const rows = [];
      for (let i = at; i < Math.min(at + window, total); i++) rows.push({ title: 'Chat ' + i, url: url(i), position: rows.length + 1 });
      at = Math.min(at + window, Math.max(0, total - window));         // the window slides and old rows leave the DOM
      return rows;
    },
  };
}

test('every chat is collected even though the DOM only ever holds one window', async () => {
  const page = virtualPage(120, 50);
  const chats = await projectChats(page, 'chatgpt', Date.now() + 120000);
  assert.equal(chats.length, 120, 'all 120 chats, not the 50 that fit on screen');
  assert.equal(new Set(chats.map(c => c.url)).size, 120, 'no duplicates across rounds');
  assert.equal(chats[0].position, 1);
  assert.equal(chats[119].position, 120, 'positions are assigned in the order rows were first seen');
});

test('a list that fits in one window still reads once and stops', async () => {
  const page = virtualPage(12, 50);
  const chats = await projectChats(page, 'chatgpt', Date.now() + 120000);
  assert.equal(chats.length, 12);
});

test('an empty list returns nothing rather than looping to the deadline', async () => {
  const page = virtualPage(0, 50);
  const started = Date.now();
  const chats = await projectChats(page, 'chatgpt', started + 120000);
  assert.equal(chats.length, 0);
  assert.ok(page.reads <= 4, 'stops after a couple of empty rounds, not 40');
});
