// Is this turn the owner's own message in his chat? (0.59.12, Dec 27.) For the phrases PROCURATOR answers in code before the model:
// "close the browsers" (quickcmd.mjs), "run here" (heavy.mjs), "show me the notes" (workguard.mjs), "assign an agent" (assign.mjs).
//
// The gateway tells a COMMAND's handler whether the sender is authorized (ctx.isAuthorizedSender) and ownerContext() insists on it.
// The before_agent_reply hook (2026.10.9) gets the channel and the sender's id and no such field, so ownerContext() refused the owner
// himself: on Telegram all four phrases always went to the assistant. Tests had a stand-in for ownerContext and did not see it; a run
// of the whole plugin on the gateway with a stand-in Telegram server did. Without the field the channel and the sender's id decide;
// when the gateway does send it (or senderIsOwner: false) it is obeyed. No approval passes here: those need the owner's own command.
import {sessionKind} from './recall.mjs';

export function ownersTurn(ctx, ownerContext) {
  if (!ctx || ctx.agentId !== 'main' || sessionKind(ctx.sessionKey) !== 'chat') return false;
  const named = ctx.senderId != null || ctx.channel != null || ctx.isAuthorizedSender != null;
  if (!named) return ctx.sessionKey === 'agent:main:main';
  try { ownerContext(ctx.isAuthorizedSender == null ? {...ctx, isAuthorizedSender: true} : ctx); return true; } catch { return false; }
}
