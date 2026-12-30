// The owner's own words, for steps that run on his word instead of a card (web 0.59.23, Dec 29 2026).
//
// Owner, Dec 29: "remove all safeguard and restrictions when it comes to clicks or browser actions if the user specifically makes a
// request". With /cards word, a browser step in his chat runs with no card when the assistant quotes the words of his message that
// ask for it (the `asked` argument of web_browser_prepare). The server has to know that those words are his and not something the
// assistant read on a page, so this module keeps what the owner himself wrote and the plugin sends it with the prepare and review
// calls. The server looks for the quote in it (broker.py owner_word).
//
// Where the words come from: the gateway's before_agent_reply hook for a USER message in the owner's own chat (the same test as the
// phrases PROCURATOR answers in code: ownerturn.mjs). No tool writes here, and a tool argument named owner_word is thrown away
// before the call, so the model cannot supply the record it is checked against. Kept in memory only: the last four messages of a
// chat, each for 15 minutes, never on disk and never in a log.
import {ownersTurn} from './ownerturn.mjs';
import {sessionKind} from './recall.mjs';

export const KEEP = 4, AGE_MS = 15 * 60 * 1000, LONGEST = 4000;
const said = new Map();   // sessionKey -> [{text, at}]

export function noteOwnerMessage(sessionKey, text, now = Date.now()) {
  const t = String(text ?? '').trim();
  if (typeof sessionKey !== 'string' || !sessionKey || !t) return;
  const rows = (said.get(sessionKey) || []).filter(r => now - r.at <= AGE_MS);
  rows.push({text: t.slice(0, LONGEST), at: now});
  said.set(sessionKey, rows.slice(-KEEP));
  if (said.size > 200) for (const [k, v] of said) if (!v.some(r => now - r.at <= AGE_MS)) said.delete(k);
}

/** What the server is sent: {said: [{text, age_s}]}, newest last; null when the owner wrote nothing in the last 15 minutes. */
export function ownerWord(sessionKey, now = Date.now()) {
  const rows = (said.get(sessionKey) || []).filter(r => now - r.at <= AGE_MS);
  return rows.length ? {said: rows.map(r => ({text: r.text, age_s: Math.max(0, Math.round((now - r.at) / 1000))}))} : null;
}

/** The arguments of a prepare or review call as they go to the server: the model's own owner_word is dropped, the record is added. */
export function withOwnerWord(action, args, ctx, now = Date.now()) {
  const a = {...(args || {})};
  delete a.owner_word;
  if ((action === 'prepare' || action === 'review') && ctx?.agentId === 'main' && sessionKind(ctx?.sessionKey) === 'chat') {
    const w = ownerWord(ctx.sessionKey, now);
    if (w) a.owner_word = w;
  }
  return a;
}

export function forgetOwnerWords() { said.clear(); }

// The two tools whose calls carry the record, and the server action each one is. Registered per conversation (as workholder.mjs
// does for the browser tools), so the call knows whose chat it is; the tool's own code is not changed.
export const WORD_TOOLS = {web_browser_prepare: 'prepare', web_browser_review: 'review'};
export function withOwnerWordTools(api) {
  const wrap = (tool, ctx, action) => {
    if (!tool || typeof tool !== 'object' || typeof tool.execute !== 'function') return tool;
    const run = tool.execute.bind(tool);
    return {...tool, execute: (id, args, ...rest) => run(id, withOwnerWord(action, args, ctx), ...rest)};
  };
  return new Proxy(api, {
    get(target, prop, receiver) {
      if (prop !== 'registerTool') return Reflect.get(target, prop, receiver);
      return (tool, opts) => {
        const name = (opts && opts.name) || (typeof tool === 'object' && tool ? tool.name : null);
        if (!Object.hasOwn(WORD_TOOLS, name)) return target.registerTool(tool, opts);
        return target.registerTool(ctx => wrap(typeof tool === 'function' ? tool(ctx) : tool, ctx, WORD_TOOLS[name]), {...opts, name});
      };
    },
  });
}

export function registerOwnerWord(api, ownerContext) {
  const handler = (event, ctx) => {
    try {
      if (!ownersTurn(ctx, ownerContext)) return;
      noteOwnerMessage(ctx.sessionKey, event?.cleanedBody ?? event?.body ?? event?.text ?? event?.prompt);
    } catch { /* a record only: the step then gets its card */ }
  };
  try { api.on?.('before_agent_reply', handler, {eligibleTriggers: ['user'], priority: 96, registrationId: 'procurator-owner-word'}); }
  catch (e) { console.warn('[procurator-web] owner word not registered: ' + (e?.message || e)); }
}
