// Tests the end-call playout patch against the real @openclaw/voice-call 2026.10.9 build.
// Uses the excerpt fixture beside this file; REALTIME_HANDLER=<dist/.setup/realtime-handler-*.mjs> tests a full build.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { inspect, patch, BINDING_METHOD, MARKER } from './patch-openclaw-endcall.mjs';

const FILE = process.env.REALTIME_HANDLER || path.join(path.dirname(fileURLToPath(import.meta.url)), 'realtime-handler-2026.10.9.fixture.mjs');
const original = FILE ? fs.readFileSync(FILE, 'utf8') : null;

test('the pinned 2026.10.9 build is recognised and patched exactly once', { skip: !FILE }, () => {
  assert.equal(inspect(original).state, 'patchable');
  const out = patch(original);
  assert.equal(out.split(MARKER).length - 1, 2);
  assert.equal(inspect(out).state, 'patched');
  assert.equal(patch(out), out, 'idempotent');
});

test('unknown code is refused, not half-patched', () => {
  assert.equal(inspect('class X { async executeEndCallTool(params) {} }').state, 'unknown');
  assert.throws(() => patch('nothing here'), /Unrecognised/);
});

// ---- behaviour: the real patched executeEndCallTool with a fake pacer, Twilio stream and manager ----
const OPEN = 1;
function fakeCall({ audioMs, ackDelayMs = 20, hangupAfterMs = null }) {
  const log = [];
  const pendingMarkAcks = new Map();
  const ws = { readyState: OPEN };
  const t0 = Date.now();
  // Audio "plays" in real time: queued until t0 + audioMs; marks are acknowledged after playback reaches them.
  const audioPacer = {
    hasPendingAudio: () => Date.now() < t0 + audioMs,
    sendMark(name) {
      const playAt = Math.max(Date.now(), t0 + audioMs) + ackDelayMs;
      setTimeout(() => { const a = pendingMarkAcks.get(name); if (a) { pendingMarkAcks.delete(name); a(); } }, playAt - Date.now());
    },
  };
  if (hangupAfterMs != null) setTimeout(() => { ws.readyState = 3; }, hangupAfterMs);
  const binding = Function('audioPacer', 'pendingMarkAcks', 'ws', 'WebSocket', `return { bridge: 'B', ${BINDING_METHOD}
    endCall: () => {} };`)(audioPacer, pendingMarkAcks, ws, { OPEN });
  binding.endCall = () => log.push(['carrier-closed', Date.now() - t0]);
  return { binding, log, t0, ws };
}

function patchedExecuteEndCallTool(src) {
  const start = src.indexOf('async executeEndCallTool(params) {');
  const end = src.indexOf('async executeToolCall(', start);
  const body = src.slice(start, end);
  return Function('formatErrorMessage', 'REALTIME_VOICE_END_CALL_TOOL_NAME',
    `return class H { ${body} }`)((e) => String(e), 'openclaw_end_call');
}

async function runEndCall(opts) {
  const H = patchedExecuteEndCallTool(patch(original));
  const call = fakeCall(opts);
  const h = new H();
  h.activeTelephonyBindingsByCallId = new Map([['c1', call.binding]]);
  h.isActiveBridgeOwner = () => true;
  h.manager = { endCall: async () => { call.log.push(['hangup', Date.now() - call.t0]); return { success: true }; } };
  const harness = { emit: () => {} };
  const logs = []; const orig = console.log; console.log = (m) => logs.push(m);
  try { await h.executeEndCallTool({ bridge: 'B', callId: 'c1', bridgeCallId: 'x', turnId: 't', harness }); }
  finally { console.log = orig; }
  return { ...call, logs };
}

test('hangs up only after the final sentence has played', { skip: !FILE }, async () => {
  const { log, logs } = await runEndCall({ audioMs: 1200 });
  const hangup = log.find((e) => e[0] === 'hangup');
  assert.ok(hangup, 'call was ended');
  assert.ok(hangup[1] >= 1200, `hung up at ${hangup[1]} ms, before the 1200 ms of audio finished`);
  assert.ok(hangup[1] < 2500, `hung up at ${hangup[1]} ms: waited too long`);
  assert.match(logs.join('\n'), /result=played/);
});

test('with nothing left to play it hangs up promptly', { skip: !FILE }, async () => {
  const { log } = await runEndCall({ audioMs: 0 });
  assert.ok(log.find((e) => e[0] === 'hangup')[1] < 800);
});

test('if the other side hangs up while it is speaking, it stops waiting', { skip: !FILE }, async () => {
  const { log, logs } = await runEndCall({ audioMs: 10000, hangupAfterMs: 300 });
  assert.ok(log.find((e) => e[0] === 'hangup')[1] < 800);
  assert.match(logs.join('\n'), /result=stream-closed/);
});

test('a lost mark (barge-in reset) does not hang the call: it ends after local drain', { skip: !FILE }, async () => {
  const H = patchedExecuteEndCallTool(patch(original));
  const call = fakeCall({ audioMs: 400 });
  // Simulate the pacer reset clearing pendingMarkAcks: acknowledgements never arrive.
  call.binding; const h = new H();
  h.activeTelephonyBindingsByCallId = new Map([['c1', call.binding]]);
  h.isActiveBridgeOwner = () => true;
  let at = null; const t0 = Date.now();
  h.manager = { endCall: async () => { at = Date.now() - t0; return { success: true }; } };
  const orig = console.log; console.log = () => {};
  // Override sendMark so no acknowledgement is ever delivered.
  try {
    const fresh = Function('audioPacer', 'pendingMarkAcks', 'ws', 'WebSocket', `return { bridge: 'B', ${BINDING_METHOD} endCall: () => {} };`)(
      { hasPendingAudio: () => Date.now() < t0 + 400, sendMark: () => {} }, new Map(), { readyState: OPEN }, { OPEN });
    h.activeTelephonyBindingsByCallId.set('c1', fresh);
    await h.executeEndCallTool({ bridge: 'B', callId: 'c1', bridgeCallId: 'x', turnId: 't', harness: { emit() {} } });
  } finally { console.log = orig; }
  assert.ok(at >= 400 + 1400 && at < 3000, `ended at ${at} ms`);
});

test('the wait is capped', { skip: !FILE }, async () => {
  // 15 s cap is too slow for a unit test: check the constant is wired in.
  assert.match(patch(original), /binding\.waitForPlayout\(15000\)/);
});
