// 0.51.21 (Nov 28): Stop.
//
// The owner asked for a stop "like the stop button on Claude or ChatGPT". The gateway already has one: /stop aborts the turn
// running in the chat and answers "Agent was aborted." (checked live Nov 28). What it left open:
//   - sign-ins waiting for his approval, a code or a choice stayed open, and their follow-ups still woke the assistant;
//   - background tasks went on, and nothing said so;
//   - the Google sources line of the stopped answer was glued to the abort notice;
//   - /jobs did not show the request running in the chat itself ("isn't this also a job?").
// This module:
//   1. sees the gateway's abort notice on its way to the owner's chat, adds what was stopped and what is still running, and
//      has the broker withdraw sign-ins that only wait on him and drop queued follow-ups (owner_stop);
//   2. /stopall: the same, plus every running background task and, when the gateway accepts it, the turn in the chat;
//   3. keeps the start time of the turn running in the chat, for /jobs and for /stopall.
// Nothing already done is undone, and browsers stay open and signed in.
// Not built here: a Stop button on a long turn, and dropping messages queued behind a turn.
import { sessionKind } from './recall.mjs';
import { ownerChatSent } from './sent.mjs';

export const ABORT_NOTICE = /^\s*(?:⚙️?\s*)?Agent was aborted\.?\s*$/u;
const KEY = Symbol.for('procurator.stop');
const TURN_MAX_MS = 35 * 60_000;      // the gateway ends a turn at 30 minutes; an older mark is a turn whose end was missed
export const stopState = () => globalThis[KEY] || (globalThis[KEY] = { turn: null });
const chatSession = ctx => (!ctx?.agentId || ctx.agentId === 'main') && (!ctx?.sessionKey || sessionKind(ctx.sessionKey) === 'chat');

export function currentTurn(now = Date.now()) {
  const st = stopState();
  if (st.turn && now - st.turn.since > TURN_MAX_MS) st.turn = null;
  return st.turn;
}
export function turnLine(now = Date.now()) {
  const t = currentTurn(now);
  if (!t) return '';
  const min = Math.floor((now - t.since) / 60000);
  return `In chat now: a request running for ${min < 1 ? 'under a minute' : min + ' min'}. Send /stop to end it.`;
}
const running = dw => { try { return (dw?.jobs?.() || []).filter(j => ['running', 'queued'].includes(j.status)); } catch { return []; } };
const jobWord = j => j.kind === 'packet' ? `${j.id} (task packet ${j.mission})` : `${j.id}${j.title ? ' "' + String(j.title).slice(0, 50) + '"' : ''}`;

// What is added under the gateway's "Agent was aborted."
export function stopText(jobs = []) {
  return 'Stopped: the request in this chat. Nothing already done was undone. Browsers stay open and signed in (say "close the browsers" to end them).' +
    (jobs.length ? `\nStill running in the background: ${jobs.slice(0, 6).map(jobWord).join(', ')}. Send /stopall to stop ${jobs.length === 1 ? 'it' : 'these'} too, or /jobcancel ID for one.` : '');
}
export const withdrawnText = names => names.length ? `Also withdrawn: the sign-in request${names.length === 1 ? '' : 's'} for ${names.join(', ')} that ${names.length === 1 ? 'was' : 'were'} waiting for you. Nothing was typed.` : '';

export function registerStop(api, { call, dw, ownerContext, gateway = null, notify = null, now = Date.now } = {}) {
  const st = stopState();
  const on = (name, fn, opts) => { try { api.on?.(name, fn, opts); } catch (e) { console.warn('[procurator-web] stop hook ' + name + ' not registered: ' + (e?.message || e)); } };
  const cleanup = async () => { try { const r = await call('owner_stop', {}, true); return Array.isArray(r?.vault) ? r.vault.map(x => String(x).slice(0, 60)) : []; } catch { return []; } };

  // The turn running in the owner's chat: marked at its first prompt, cleared at its end.
  on('before_prompt_build', (event, ctx) => {
    try { if (chatSession(ctx) && ctx?.sessionKey && !currentTurn(now())) st.turn = { since: now(), sessionKey: ctx.sessionKey, runId: event?.runId ?? ctx?.runId ?? null }; } catch { }
  }, { priority: 5, registrationId: 'procurator-stop-turn-start' });
  on('agent_end', (_event, ctx) => { try { if (chatSession(ctx) && ctx?.sessionKey) st.turn = null; } catch { } }, { registrationId: 'procurator-stop-turn-end' });

  // The gateway's own /stop answered: say what that covers, and clean up what it does not. 0.54.4: watched after it was sent
  // (message_sent) and answered in a message of its own; a message_sending hook switched off the Telegram preview (sent.mjs).
  on('message_sent', (event, ctx) => {
    try {
      if (!ownerChatSent(event, ctx, ['chat'])) return;
      const content = String(event?.content || '');
      if (!ABORT_NOTICE.test(content)) return;
      st.turn = null;
      const what = stopText(running(dw)), at = now();
      void cleanup().then(names => notify?.([what, withdrawnText(names)].filter(Boolean).join('\n'), 'procurator-stop:' + at)).catch(() => { });
    } catch { }
  }, { registrationId: 'procurator-stop-notice' });

  try {
    api.registerCommand?.({ name: 'stopall', description: 'Stop everything: the request in this chat, every background task, and any sign-in waiting for you. Browsers stay open.',
      channels: ['telegram'], requireAuth: true, acceptsArgs: false,
      async handler(ctx) {
        try {
          ownerContext?.(ctx);
          const lines = [];
          const t = currentTurn(now());
          if (t) {
            let ok = false;
            try { if (gateway) { await gateway('chat.abort', { sessionKey: t.sessionKey, ...(t.runId ? { runId: t.runId } : {}) }, 20000); ok = true; } } catch { }
            if (ok) st.turn = null;
            lines.push(ok ? 'Stopped: the request in this chat.' : 'A request is still running in this chat: send /stop to end it (this command could not).');
          }
          const done = [], kept = [];
          for (const j of running(dw)) { try { const r = await dw.cancel(j.id); (r && !r.already ? done : kept).push(jobWord(j)); } catch { kept.push(jobWord(j)); } }
          if (done.length) lines.push('Stopped in the background: ' + done.join(', ') + '. Their saved notes are kept.');
          if (kept.length) lines.push('Could not stop: ' + kept.join(', ') + ' (/jobs).');
          const w = withdrawnText(await cleanup());
          if (w) lines.push(w.replace(/^Also withdrawn/, 'Withdrawn'));
          if (!lines.length) return { text: 'Nothing is running: no request in this chat, no background task, no sign-in waiting for you.' };
          return { text: lines.join('\n') + '\nNothing already done was undone. Browsers stay open and signed in.' };
        } catch (e) { return { text: String(e?.message || e).slice(0, 300) }; }
      } });
  } catch (e) { console.warn('[procurator-web] command /stopall not registered: ' + (e?.message || e)); }
  return { cleanup };
}
