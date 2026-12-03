// 0.52.2 (token economy, part 3): a standing block is in a conversation once.
//
// PROCURATOR adds blocks to the message that starts each run of the owner's chat: LIVE STATUS, MISSIONS, MEMORY, BACKGROUND
// TASKS. They were added to every run, changed or not, and every copy stayed in the conversation: about 1,000 tokens a run,
// written to the prompt cache each time and read again on every later model call (OpenAI logs, Nov 29).
//
// Now a block is added when the conversation does not already hold this exact block:
//   - the first time, and whenever its content changes (the new copy follows the old one, as before);
//   - when the conversation lost it: a compaction or a reset removed the message that carried it. That is seen in the
//     conversation itself (each copy ends in a tag; the tag is looked for in the messages the gateway hands the hook), and
//     the gateway's after_compaction, before_reset and session_end hooks say so too;
//   - as a safeguard, when the copy is older than three hours or forty runs.
// Otherwise nothing is added: the copy already there is still true.
//
// It fails towards sending. No conversation key, a hook the gateway does not have, messages it does not hand over: the block is
// sent, as before 0.52.2. Nothing is ever withheld from a conversation that is known not to show it.
//
// The same prompt built twice (the gateway rebuilds a prompt after a retry) gets the same answer both times, so a rebuilt
// prompt never loses a block the first build carried.
import crypto from 'node:crypto';

const sha = text => crypto.createHash('sha256').update(String(text)).digest('hex');
export const messageText = m => typeof m === 'string' ? m
  : typeof m?.content === 'string' ? m.content
  : Array.isArray(m?.content) ? m.content.map(p => typeof p === 'string' ? p : typeof p?.text === 'string' ? p.text : '').join('\n')
  : typeof m?.text === 'string' ? m.text : '';
// The tag a copy ends in. It names the block and its content, so "is this exact block in the conversation?" is one search.
export const tagStart = (name, stableText) => '(block ' + name + ' ' + sha(stableText).slice(0, 10);
export const TAG_END = ': sent once; a new copy follows only when it changes)';
// Which prompt build this is. The gateway's own identity for the request is exact; the prompt's text is a fallback that two
// different requests can share, so callers trust it for half a minute only.
export function buildId(event, ctx) {
  const exact = event?.currentUserMessageId || ctx?.runId || '';
  return {exact: !!exact, id: String(exact || (typeof event?.prompt === 'string' && event.prompt ? 'p:' + sha(event.prompt).slice(0, 16) : ''))};
}

export class TurnBlocks {
  constructor({now = () => Date.now(), maxAgeMs = 3 * 3600000, maxBuilds = 40, maxSessions = 300, memoMs = 600000, log = null} = {}) {
    Object.assign(this, {now, maxAgeMs, maxBuilds, maxSessions, memoMs, log});
    this.sessions = new Map();
    // Does this gateway show hooks the context added to earlier messages? Known only once a tag has been seen there. Until
    // then the conversation cannot be used to tell a lost block from one the gateway simply does not show.
    this.shown = false;
    this.counts = {sent: 0, kept: 0};
  }

  #session(key, sessionId) {
    let s = this.sessions.get(key);
    if (s && sessionId && s.sessionId && s.sessionId !== sessionId) s = null;     // a new conversation under the same key (/new, the 4 AM reset)
    if (!s) {
      s = {sessionId: sessionId || null, epoch: 0, blocks: new Map()};
      this.sessions.delete(key); this.sessions.set(key, s);
      while (this.sessions.size > this.maxSessions) this.sessions.delete(this.sessions.keys().next().value);
    }
    if (sessionId && !s.sessionId) s.sessionId = sessionId;
    return s;
  }

  // What to add for this block at this prompt build: the block with its tag, or '' when the conversation already holds it.
  once(ctx, event, name, text, {stable = t => t} = {}) {
    if (!text) return '';
    const start = tagStart(name, stable(text));
    const full = text + '\n' + start + TAG_END;
    const key = typeof ctx?.sessionKey === 'string' && ctx.sessionKey ? ctx.sessionKey : null;
    if (!key) { this.counts.sent++; return full; }
    const t = this.now();
    const s = this.#session(key, ctx?.sessionId);
    const {id: build, exact} = buildId(event, ctx);
    const b = s.blocks.get(name);
    if (b && build && b.build === build && b.start === start && b.epoch === s.epoch && t - b.builtAt < (exact ? this.memoMs : 30000)) return b.out ? full : '';
    const msgs = Array.isArray(event?.messages) ? event.messages : null;
    const present = msgs ? msgs.some(m => messageText(m).includes(start)) : null;
    if (present) this.shown = true;
    let why = null;
    if (!b) why = present ? null : 'first';                   // after a gateway restart the conversation may still hold it
    else if (b.start !== start) why = 'changed';
    else if (present) why = null;                             // it is there: nothing else matters
    else if (b.epoch !== s.epoch) why = 'compacted';
    else if (this.shown && msgs) why = 'gone';                // this gateway shows added context, and this conversation no longer has it
    else if (t - b.at > this.maxAgeMs) why = 'old';
    else if (b.builds >= this.maxBuilds) why = 'many';
    if (why) {
      s.blocks.set(name, {start, at: t, builds: 0, epoch: s.epoch, build, builtAt: t, out: true});
      this.counts.sent++;
      if (this.log && why !== 'first' && why !== 'changed') this.log(`[procurator-web] turn blocks: ${name} sent again to ${key} (${why})`);
      return full;
    }
    s.blocks.set(name, {start, at: b ? b.at : t, builds: b ? b.builds + 1 : 0, epoch: s.epoch, build, builtAt: t, out: false});
    this.counts.kept++;
    return '';
  }

  // A compaction shortened this conversation: whatever it carried may be gone. Each block goes out again at the next build
  // unless the conversation still shows it.
  compacted(sessionKey) { const s = sessionKey && this.sessions.get(sessionKey); if (s) s.epoch++; return !!s; }
  // The conversation ended or was reset: nothing is remembered about it.
  forget(sessionKey) { return this.sessions.delete(sessionKey); }
  // How many compactions this conversation has had since it was first seen (recall.mjs: the chat window).
  epochOf(sessionKey) { return this.sessions.get(sessionKey)?.epoch ?? 0; }
  status() { return {sessions: this.sessions.size, shown: this.shown, ...this.counts}; }
}

const KEY = Symbol.for('procurator.turnblocks');
// One per process: every module that adds a block asks the same object, and a plugin reload keeps what it knows.
export function turnBlocks() {
  return globalThis[KEY] || (globalThis[KEY] = new TurnBlocks({log: line => console.log(line)}));
}

// The gateway's own word that a conversation was shortened or ended. Each hook is registered on its own: a hook name an older
// gateway does not know must not take the others down, and without them the tag in the conversation still decides.
export function registerTurnBlocks(api, blocks = turnBlocks()) {
  const on = (name, fn) => { try { api.on?.(name, fn, {registrationId: 'procurator-turn-blocks-' + name}); } catch (e) { console.warn('[procurator-web] turn blocks hook ' + name + ' not registered: ' + (e?.message || e)); } };
  on('after_compaction', (_event, ctx) => { try { if (ctx?.sessionKey) blocks.compacted(ctx.sessionKey); } catch { } });
  on('before_reset', (_event, ctx) => { try { if (ctx?.sessionKey) blocks.forget(ctx.sessionKey); } catch { } });
  on('session_end', (_event, ctx) => { try { if (ctx?.sessionKey) blocks.forget(ctx.sessionKey); } catch { } });
  return blocks;
}
