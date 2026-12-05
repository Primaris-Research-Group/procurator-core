// 0.56.1 r10c (F5, Dec 5, task T-62): a background task parked on a busy browser now tells the owner once who has the browser and
// how to free it or stop the task. Before, it waited in silence until the owner looked at /jobs.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DeepWork, memoryStore, legOf, waitNotice, WAIT_NOTICE_MS, WAIT_MAX_MS} from './deepwork.mjs';

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'r10c-'));
async function settle(dw) { for (let i = 0; i < 80 && dw.active.size; i++) await Promise.all([...dw.active.values()]); }
function engine({holder = null, machine = 'PC', waitOn = 'pc'} = {}) {
  let t = 3_000_000;
  const inner = memoryStore({free: () => false});
  const store = {...inner, locks: async () => ({browsers: [{session_id: 's1', machine, holder, ...(holder ? {title: 'Finish Verizon billing'} : {})}]})};
  const sent = [], runs = new Map();
  let dw;
  const gateway = async (method, params) => {
    if (method === 'agent') { const id = 'r' + (runs.size + 1); runs.set(id, params); return {runId: id}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); const l = legOf(p.sessionKey); if (l.leg === 1) await dw.wait(p.sessionKey, {resource: 'browser', ...(waitOn ? {machine: waitOn} : {})}); return {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  dw = new DeepWork(tmp(), {store, gateway, notify: async m => { sent.push(m); }, check: async () => ({allowed: true}), now: () => t});
  return {dw, sent, advance: ms => { t += ms; }};
}

test('the chat holds the PC browser: after a minute the owner gets one notice with the line that frees it, and only one', async () => {
  const h = engine();
  h.dw.start({title: 'Submit pet insurance claims for Rex', request: 'submit these three claims on the PC'});
  await settle(h.dw);
  assert.ok(h.dw.get('T-1').waiting);
  const before = h.sent.length;
  h.advance(30_000); await h.dw.checkParked();
  assert.equal(h.sent.length, before, 'under a minute: nothing yet');
  h.advance(WAIT_NOTICE_MS); await h.dw.checkParked(); await new Promise(r => setTimeout(r, 5));
  const notes = h.sent.slice(before);
  assert.equal(notes.length, 1);
  assert.equal(notes[0], 'Task T-1 is waiting for the PC browser: your chat (or a browser you opened) is using it. To give it to T-1, send "close the browser on the PC". To stop the task: /jobcancel T-1');
  h.advance(10 * 60_000); await h.dw.checkParked(); await new Promise(r => setTimeout(r, 5));
  assert.equal(h.sent.length, before + 1, 'one notice per wait');
  assert.ok(h.dw.get('T-1').waiting.noticed);
});

test('another task holds it: the notice names that task and does not ask the owner to close anything', async () => {
  const h = engine({holder: 'T-61', machine: 'Mac', waitOn: null});
  h.dw.start({title: 'Read the cart', request: 'read my cart on any machine'});
  await settle(h.dw);
  const before = h.sent.length;
  h.advance(WAIT_NOTICE_MS + 1); await h.dw.checkParked(); await new Promise(r => setTimeout(r, 5));
  assert.equal(h.sent.length, before + 1);
  assert.match(h.sent.at(-1), /^Task T-1 is waiting for a browser: T-61 "Finish Verizon billing" is using it, and T-1 continues when it is done\. To stop T-1: \/jobcancel T-1$/);
  assert.doesNotMatch(h.sent.at(-1), /close the browser/);
});

test('waitNotice wording when nobody is named', () => {
  assert.equal(waitNotice({id: 'T-9'}, {resource: 'browser', machine: 'mac'}, null),
    'Task T-9 is waiting for the Mac browser. It continues by itself when one is free; /jobs shows who has it. To stop it: /jobcancel T-9');
  assert.ok(WAIT_MAX_MS > WAIT_NOTICE_MS);
});
