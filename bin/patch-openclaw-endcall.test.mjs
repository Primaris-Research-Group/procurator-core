// Tests the end-call playout patch against the real @openclaw/voice-call 2026.10.9 build.
// Uses the excerpt fixture beside this file; REALTIME_HANDLER=<dist/.setup/realtime-handler-*.mjs> tests a full build.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { inspect, inspectLine, patch, BINDING_METHOD, MARKER, LINE_MARKER, LINE_PREPARE } from './patch-openclaw-endcall.mjs';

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

// ---- 0.59.1: the owner's own line, the second change to the same file
test('the owner\'s line goes in with the end-of-call fix, and on top of it on a server that already has that one', { skip: !FILE }, () => {
  assert.equal(inspectLine(original), 'patchable');
  const both = patch(original);
  assert.equal(inspectLine(both), 'patched');
  assert.equal(both.split(LINE_MARKER).length - 1, 3);
  // a server with the first fix only: take the second one out again, piece by piece
  const old = both.replace(LINE_PREPARE, '')
    .replace(/const handler = \(name === REALTIME[^\n]*/, 'const handler = this.toolHandlers.get(name);').replace(/globalThis\[Symbol\.for\("procurator\.voice\.ownerLinePatch"\)\][^\n]*\n/, '');
  assert.ok(old.includes(MARKER) && !old.includes('ownerLine'));
  assert.deepEqual(inspect(old), { state: 'patchable', line: 'patchable' });
  assert.equal(patch(old), both, 'the same file either way');
});

test('code it does not know for the owner\'s line: the end-of-call fix still goes in, and nothing else', { skip: !FILE }, () => {
  const other = original.replace('const handler = this.toolHandlers.get(name);', 'const handler = this.tools.get(name);');
  assert.equal(inspectLine(other), 'unknown');
  const out = patch(other);
  assert.ok(out.includes(MARKER) && !out.includes('ownerLine'));
  assert.equal(inspect(out).state, 'patched');
});

test('before the voice starts the phone plugin may give a call its own greeting and instructions; without it nothing changes', { skip: !FILE || !!process.env.REALTIME_HANDLER }, async () => {
  const LINE = Symbol.for('procurator.voice.ownerLine');
  const H = Function('resolveRealtimeVoiceSessionPolicy', 'formatErrorMessage', 'REALTIME_VOICE_AGENT_CONSULT_TOOL_NAME', 'REALTIME_VOICE_END_CALL_TOOL_NAME', 'WebSocket',
    patch(original).replace(/^\/\/ import .*$/m, '').replace(/export \{[^}]*\};/, '') + '\nreturn RealtimeHandler;')(() => ({}), String, 'openclaw_agent_consult', 'openclaw_end_call', { OPEN });
  const run = async plugin => {
    if (plugin) globalThis[LINE] = plugin; else delete globalThis[LINE];
    const h = Object.create(H.prototype), rec = { callId: 'c1', metadata: { initialMessage: 'ORDINARY' } };
    Object.assign(h, { config: {}, activeBridgesByCallId: new Map(), toolHandlers: new Map([['openclaw_agent_consult', 'ORDINARY HANDLER'], ['other', 'OTHER']]),
      resolveCallRegistration: () => ({ instructions: 'RULES', capabilities: {}, agentId: 'phone' }),
      manager: { updateCallMetadata: async (c, f) => { c.metadata = f(c.metadata); }, processEvent: async () => {}, getCallByProviderCallId: () => rec } });
    const a = await h.admissionExcerpt('c1', 'CA1', rec, { close() {} }, { baseFields: {} }, () => {}, () => false, () => {});
    return [a.initialGreeting, a.registration.instructions, await h.executeToolCall({}, 'c1', 'x', 'openclaw_agent_consult', {}), await h.executeToolCall({}, 'c1', 'x', 'other', {})];
  };
  const quiet = console.error; console.error = () => {};
  try {
    const plain = ['ORDINARY', 'RULES', 'ORDINARY HANDLER', 'OTHER'];
    assert.deepEqual(await run(null), plain);
    assert.deepEqual(await run({ prepare: async () => null, handler: () => undefined }), plain);
    assert.deepEqual(await run({ prepare: async () => { throw new Error('x'); } }), plain, 'a failing check never stops a call');
    assert.deepEqual(await run({ prepare: async () => ({ greeting: 'HOLA', instructions: 'OWNER' }), handler: id => (id === 'c1' ? 'OWNER HANDLER' : undefined) }), ['HOLA', 'OWNER', 'OWNER HANDLER', 'OTHER']);
  } finally { console.error = quiet; delete globalThis[LINE]; }
});
