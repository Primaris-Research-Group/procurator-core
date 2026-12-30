// 0.51.7 (token economy): which standing blocks of the owner's chat each kind of session is sent.
//
// The workflow guidance (11,500 characters), the capability card (7,300), the project-sources rules (3,000) and the preferences
// were sent to every session of the main agent: the owner's chat, and also the browser-task worker (one model call per page step,
// with instructions of its own) and every background-task session (lead, helpers, verifier, each with its agent block and only
// its agent's tools). Measured on 0.51.6: about 6,000 tokens on every worker step and every background call that it cannot use.
//
//   owner's chat, task packets, other sessions   everything, as before
//   browser-task worker                           profile and identity only
//   background task sessions                      no capability card (it lists chat tools the task may not have); the
//                                                 project-sources rules only when the task's agent has project_sources
import {sessionKind} from './recall.mjs';
import {scopeFor} from './connector-gate.mjs';

export function wants(ctx, block, registry = globalThis) {
  if (!ctx || ctx.agentId !== 'main') return false;
  const kind = sessionKind(ctx.sessionKey);
  if (block === 'owner-chat') return kind === 'chat' || kind === 'conv';   // 0.59.23: who is writing (welcome.mjs); nobody writes in the others
  if (kind === 'webtask') return block === 'profile' || block === 'identity';
  if (kind === 'job') {
    if (block === 'capabilities') return false;
    if (block === 'project-sources') { const sc = scopeFor(ctx.sessionKey, registry); return !!sc && sc.tools.has('project_sources'); }
  }
  return true;
}
