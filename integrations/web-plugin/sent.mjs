// 0.54.4 (Dec 1, owner: "the live streaming progress draft has been missing since 10-15 deploys ago", "why does PROCURATOR split
// messages?"). OpenClaw 2026.10.9 turns the Telegram preview OFF for every chat as soon as any plugin registers a message_sending
// or reply_payload_sending hook (bot-message: allowProviderPreview), and then delivers the answer block by block. PROCURATOR had
// three such hooks (stop.mjs 0.51.21, gsearch.mjs 0.50.2, followup.mjs 0.51.15). They now watch message_sent, which runs after
// a message went out and changes nothing, so the progress draft (with its tool lines) is back. No PROCURATOR plugin may register
// message_sending or reply_payload_sending again (sent.test.mjs reads every plugin's source).
import { sessionKind } from './recall.mjs';
import { ownerId } from './owner-config.mjs';

const safeOwner = () => { try { return ownerId(); } catch { return null; } };

// A message that reached the owner's own chat: by its session when the gateway names one (the kinds given), else (Telegram
// names none) by the chat it went to being the owner's. A failed send is not a message he saw.
export function ownerChatSent(event, ctx, kinds = ['chat'], owner = safeOwner) {
  if (event?.success === false) return false;
  const key = ctx?.sessionKey || event?.sessionKey;
  if (key) return kinds.includes(sessionKind(key));
  if (ctx?.channelId && ctx.channelId !== 'telegram') return false;
  const to = String(ctx?.conversationId ?? event?.to ?? '');
  const id = owner();
  return !!id && to === String(id);
}
