#!/usr/bin/env node
// PROCURATOR voice 0.8.11 (Dec 4 2026): stop OpenClaw from cutting the voice off mid-sentence when it ends a call.
//
// Bug (OpenClaw @openclaw/voice-call 2026.10.9, still present on main and 2026.12.x):
// the realtime model sends its final sentence and the openclaw_end_call tool call in the same response. The audio
// is paced to Twilio in real time, but the tool call arrives as soon as the model finishes generating (well before
// the caller has heard the sentence). executeEndCallTool() hangs up through the Twilio REST API at once and closes
// the audio pacer, so every word still queued is dropped. The transcript still shows the whole sentence because it
// is the model's text, not what was played.
//
// Fix: before hanging up, executeEndCallTool waits for playout. A Twilio "mark" is queued behind the remaining
// audio; Twilio acknowledges it when playback reaches it. The wait ends when the mark is acknowledged (plus a short
// tail), when the stream closes (the other side hung up), or at a cap (15 s). New audio during the wait (the model
// answering something the caller said) gets a fresh mark.
//
// Usage: node patch-openclaw-endcall.mjs --check <file>   exit 0 patched, 3 patchable, 2 not recognised
//        node patch-openclaw-endcall.mjs --apply <file>   patches in place (idempotent); refuses unknown code
import fs from 'node:fs';

export const MARKER = '/* PROCURATOR-PATCH endcall-playout v1 */';
export const MAX_WAIT_MS = 15000;

// Inserted into the telephonyBinding object literal (closure has audioPacer, pendingMarkAcks, ws).
export const BINDING_METHOD = `
			${MARKER}
			waitForPlayout: (maxMs) => new Promise((resolve) => {
				const started = Date.now();
				let markName = null;
				let acked = false;
				let drainedAt = 0;
				let finished = false;
				let timer = null;
				const finish = (why) => {
					if (finished) return;
					finished = true;
					if (timer) clearInterval(timer);
					if (markName) pendingMarkAcks.delete(markName);
					resolve({ why, waitedMs: Date.now() - started });
				};
				const sendEndMark = () => {
					const name = \`procurator-endcall-\${started}-\${Math.random().toString(36).slice(2, 8)}\`;
					markName = name;
					acked = false;
					pendingMarkAcks.set(name, () => {
						if (markName === name) acked = true;
					});
					audioPacer.sendMark(name);
				};
				const tick = () => {
					if (ws.readyState !== WebSocket.OPEN) return finish("stream-closed");
					const now = Date.now();
					if (now - started >= maxMs) return finish("timeout");
					if (audioPacer.hasPendingAudio()) {
						drainedAt = 0;
						if (acked || !markName || !pendingMarkAcks.has(markName)) sendEndMark();
						return;
					}
					if (!drainedAt) drainedAt = now;
					if (acked) return finish("played");
					if (markName && !pendingMarkAcks.has(markName)) markName = null;
					if (now - drainedAt >= 1500) return finish("drained");
				};
				sendEndMark();
				timer = setInterval(tick, 50);
				tick();
			}),`;

// Inserted at the top of executeEndCallTool, after its ownership check.
// Inserted right after the end-call ownership check (2026.10.9: executeEndCallTool(params); 2026.12.x: inlined).
export const endCallWait = (callId, bridge) => `
		${MARKER}
		if (typeof binding.waitForPlayout === "function") {
			const playout = await binding.waitForPlayout(${MAX_WAIT_MS});
			console.log(\`[voice-call] end-call waited for playout callId=\${${callId}} result=\${playout.why} waitedMs=\${playout.waitedMs}\`);
			if (playout.why === "played") await new Promise((resolve) => setTimeout(resolve, 300));
			if (this.activeTelephonyBindingsByCallId.get(${callId}) !== binding || !this.isActiveBridgeOwner(${callId}, ${bridge})) return;
		}`;
export const END_CALL_WAIT = endCallWait('params.callId', 'params.bridge');

const BINDING_ANCHOR = /(\n(\s*)endCall: \(\) => \{\s*\n\s*closeBinding\(\);\s*\n\s*if \(ws\.readyState === WebSocket\.OPEN\) ws\.close\(1e3, "Call ended"\);\s*\n\s*\},)/g;
const ENDCALL_ANCHOR = /(async executeEndCallTool\(params\) \{\s*\n\s*const binding = this\.activeTelephonyBindingsByCallId\.get\(params\.callId\);\s*\n\s*if \(!binding \|\| binding\.bridge !== params\.bridge \|\| !this\.isActiveBridgeOwner\(params\.callId, params\.bridge\)\) return;)/g;
// 2026.12.x inlines the same code in executeToolCall.
const ENDCALL_INLINE_ANCHOR = /(if \(name === "openclaw_end_call"\) \{\s*\n\s*const binding = this\.activeTelephonyBindingsByCallId\.get\(callId\);\s*\n\s*if \(!binding \|\| binding\.bridge !== bridge \|\| !this\.isActiveBridgeOwner\(callId, bridge\)\) return;)/g;
const PACER_API = ['hasPendingAudio() {', 'sendMark(name) {', 'acknowledgeMark(name) {'];

// 0.60.0, the second change to the same file: the owner's own line (integrations/voice-plugin/owner-line.mjs). OpenClaw gives every
// call the same voice instructions and sends every question the voice asks to the "phone" agent, which has no tools of its own on
// purpose. Two places ask PROCURATOR's phone plugin first, over a symbol both plugins share in the gateway:
//   - before the voice starts: may this call have its own greeting and instructions (the owner calling in; two languages)?
//   - when the voice asks its question: is this the owner's checked call? Then the answer comes from the owner's assistant.
// With the phone plugin off, or for any other call, both do nothing and the file behaves as OpenClaw wrote it.
export const LINE_MARKER = '/* PROCURATOR-PATCH owner-line v1 */';
export const LINE_PREPARE = `
		${LINE_MARKER}
		try {
			const line = await globalThis[Symbol.for("procurator.voice.ownerLine")]?.prepare?.(callRecord, { greeting: initialGreeting, instructions: registration.instructions });
			if (typeof line?.greeting === "string") initialGreeting = line.greeting;
			if (typeof line?.instructions === "string" && line.instructions) registration = { ...registration, instructions: line.instructions };
		} catch (error) {
			console.error("[voice-call] PROCURATOR line check failed; the call goes on as an ordinary one:", String(error?.message ?? error).slice(0, 200));
		}`;
const LINE_ANCHOR = /(id: `realtime-answered-\$\{callSid\}`,\s*\n\s*callId,\s*\n\s*type: "call\.answered",\s*\n\s*\.\.\.baseFields\s*\n\s*\}\);)/g;
const LINE_HANDLER = 'const handler = this.toolHandlers.get(name);';
const LINE_HANDLER_NEW = `const handler = (name === REALTIME_VOICE_AGENT_CONSULT_TOOL_NAME ? globalThis[Symbol.for("procurator.voice.ownerLine")]?.handler?.(callId) : void 0) ?? this.toolHandlers.get(name); ${LINE_MARKER}`;
const LINE_EXPORT = 'export { RealtimeCallHandler };';
const LINE_NEEDS = ['let initialGreeting;', 'let registration;', 'registration = this.resolveCallRegistration(callRecord);', 'const REALTIME_VOICE_AGENT_CONSULT_TOOL_NAME', 'REALTIME_VOICE_AGENT_CONSULT_TOOL_NAME,'];

export function inspectLine(src) {
  if (src.includes(LINE_MARKER)) return 'patched';
  const n = s => src.split(s).length - 1;
  return [...src.matchAll(LINE_ANCHOR)].length === 1 && n(LINE_HANDLER) === 1 && n(LINE_EXPORT) === 1
    && LINE_NEEDS.slice(0, 3).every(s => n(s) === 1) && LINE_NEEDS.slice(3).some(s => src.includes(s)) ? 'patchable' : 'unknown';
}
function patchLine(src) {
  return src.replace(LINE_ANCHOR, m => m + LINE_PREPARE).replace(LINE_HANDLER, () => LINE_HANDLER_NEW)
    .replace(LINE_EXPORT, () => `globalThis[Symbol.for("procurator.voice.ownerLinePatch")] = 1; ${LINE_MARKER}\n${LINE_EXPORT}`);
}

// The end-of-call fix decides whether the file is known; the owner's line goes in with it, or on top of it on a server that already
// has the first fix. `line` says how the second one stands.
export function inspect(src) {
  const line = inspectLine(src);
  if (src.includes(MARKER)) return line === 'patchable' ? { state: 'patchable', line } : { state: 'patched', line };
  const b = [...src.matchAll(BINDING_ANCHOR)].length;
  const e = [...src.matchAll(ENDCALL_ANCHOR)].length + [...src.matchAll(ENDCALL_INLINE_ANCHOR)].length;
  const apiMissing = PACER_API.filter((s) => !src.includes(s));
  const ackRoute = /acknowledgeCarrierMark: \(markName\) => \{[\s\S]{0,300}pendingMarkAcks\.get\(markName\)/.test(src);
  if (b === 1 && e === 1 && !apiMissing.length && ackRoute) return { state: 'patchable', line };
  return { state: 'unknown', detail: { bindingAnchors: b, endCallAnchors: e, pacerApiMissing: apiMissing, markAckRoute: ackRoute } };
}

export function patch(src) {
  const st = inspect(src);
  if (st.state === 'patched') return src;
  if (st.state !== 'patchable') throw new Error('Unrecognised OpenClaw voice-call code; nothing changed: ' + JSON.stringify(st.detail));
  if (st.line === 'patchable') src = patchLine(src);
  if (src.includes(MARKER)) return src;
  return src.replace(BINDING_ANCHOR, (m) => m + BINDING_METHOD)
    .replace(ENDCALL_ANCHOR, (m) => m + END_CALL_WAIT)
    .replace(ENDCALL_INLINE_ANCHOR, (m) => m + endCallWait('callId', 'bridge'));
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const [mode, file] = process.argv.slice(2);
  if (!['--check', '--apply'].includes(mode) || !file) {
    console.error('usage: patch-openclaw-endcall.mjs --check|--apply <realtime-handler file>');
    process.exit(64);
  }
  const src = fs.readFileSync(file, 'utf8');
  const st = inspect(src);
  if (mode === '--check') {
    console.log(st.state + (st.detail ? ' ' + JSON.stringify(st.detail) : ''));
    process.exit(st.state === 'patched' ? 0 : st.state === 'patchable' ? 3 : 2);
  }
  if (st.state === 'patched') { console.log('already patched'); process.exit(0); }
  try {
    fs.writeFileSync(file, patch(src));
    console.log('patched ' + file);
  } catch (e) {
    console.error(e.message);
    process.exit(2);
  }
}
