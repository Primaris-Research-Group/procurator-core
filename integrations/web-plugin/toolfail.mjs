// A reason for every tool step that fails (web 0.59.23, Dec 29 2026).
//
// Owner, Dec 29: "implement a reason for each time a tool fails". That afternoon the chat said a step on a pizza site "was refused by the
// same page check" and offered the cloud browser; which check, and why, was not said, and nothing kept it. A reply that fails as a
// whole has had a code and a cause since 0.59.9 (turnfail.mjs). A single tool step that fails had only what the assistant chose
// to pass on.
//
// What this module does, in code (no model is asked), for every tool this plugin registers:
//   1. a failed step always carries a reason. The server's own words are kept as they are; a failure that came back with no words
//      ("", "Error", "unknown", "{}") is given one that says so and that it is PROCURATOR's fault to fix, not the website's;
//   2. the failed step tells the assistant to pass the reason on in plain words (one line, only on a failure);
//   3. the last 60 failures are kept for the owner: the tool, the time and the reason (/errors lists them under the replies).
// A step that works is returned untouched.
import fs from 'node:fs';
import path from 'node:path';

export const TELL = '\n[Tell the owner which step failed and this reason in plain words. Do not call it only "a check" or "an error", and do not offer another browser or doing it by hand before the reason is said.]';
const EMPTY = /^(?:error|failed?|failure|unknown|null|undefined|none|false|\{\}|\[\]|\[object Object\])?[.:!]?$/i;

export function noReason(name) {
  return `${name} failed and gave no reason: the server's answer had no words. That is a fault in PROCURATOR, not in the website and not in your request. ` +
         'Nothing is known about whether the step ran, so read the page before repeating it. It is listed in /errors with the time.';
}
export const textOf = r => (Array.isArray(r?.content) ? r.content : []).map(p => (p && typeof p.text === 'string') ? p.text : '').join('\n').trim();

/** The reason of a failed result or a thrown error: {reason, given}. given is false when the tool said nothing usable. */
export function reasonOf(name, failure) {
  const raw = (failure instanceof Error ? String(failure.message || '') : typeof failure === 'string' ? failure : textOf(failure)).replace(TELL, '').trim();
  const given = !EMPTY.test(raw.replace(/\s+/g, ' '));
  return {reason: given ? raw : noReason(name), given};
}

export class ToolErrors {
  constructor(dir = null, {now = () => Date.now(), keep = 60} = {}) { this.file = dir ? path.join(dir, 'tool-errors.json') : null; this.now = now; this.keep = keep; this.mem = []; }
  list() { if (!this.file) return this.mem; try { const v = JSON.parse(fs.readFileSync(this.file, 'utf8')); return Array.isArray(v) ? v : []; } catch { return []; } }
  add(row) {
    const all = [...this.list(), {at: this.now(), ...row}].slice(-this.keep);
    this.mem = all;
    if (this.file) { try { const tmp = this.file + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(all)); fs.renameSync(tmp, this.file); } catch { } }
    return all;
  }
}

// What is kept of a reason: one line, 240 characters. Long page lists that some refusals carry (a fresh page read) are not kept.
export const kept = reason => { const one = String(reason).split('\n')[0].replace(/\s+/g, ' ').trim(); return one.length > 240 ? one.slice(0, 239) + '…' : one; };

export function withReasons(api, {errors = new ToolErrors(), log = console.log} = {}) {
  const note = (name, reason, given, ctx) => {
    try { errors.add({tool: String(name || 'tool'), reason: kept(reason), given, ...(typeof ctx?.sessionKey === 'string' ? {where: ctx.sessionKey.split(':').slice(0, 3).join(':')} : {})}); } catch { }
    try { log(`[procurator-web] tool failed: ${name}${given ? '' : ' (no reason given)'}`); } catch { }
  };
  const decorate = (tool, ctx) => {
    if (!tool || typeof tool !== 'object' || typeof tool.execute !== 'function') return tool;
    const run = tool.execute.bind(tool), name = tool.name;
    return {...tool, async execute(...args) {
      let out;
      try { out = await run(...args); }
      catch (e) {
        const {reason, given} = reasonOf(name, e instanceof Error ? e : String(e ?? ''));
        note(name, reason, given, ctx);
        if (given && e instanceof Error) throw e;
        throw new Error(reason);
      }
      if (!out || out.isError !== true) return out;
      const {reason, given} = reasonOf(name, out);
      note(name, reason, given, ctx);
      const parts = Array.isArray(out.content) ? out.content.filter(p => !(p && p.type === 'text')) : [];
      return {...out, content: [{type: 'text', text: reason + TELL}, ...parts]};
    }};
  };
  return new Proxy(api, {
    get(target, prop) {
      if (prop === 'registerTool') return (tool, opts) => target.registerTool(typeof tool === 'function' ? (ctx => {
        const t = tool(ctx);
        return Array.isArray(t) ? t.map(x => decorate(x, ctx)) : decorate(t, ctx);
      }) : decorate(tool, null), opts);
      const v = target[prop];
      return typeof v === 'function' ? v.bind(target) : v;
    },
  });
}

/** Lines for /errors. */
export function toolLines(errors, {timeZone = 'America/New_York', n = 8} = {}) {
  const rows = errors.list().slice(-n).reverse();
  if (!rows.length) return '';
  const when = t => new Intl.DateTimeFormat('en-US', {timeZone, month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'}).format(new Date(t));
  return 'Tool steps that failed, newest first:\n' + rows.map(r => `• ${when(r.at)} · ${String(r.tool).replace(/_/g, ' ')} · ${r.reason}`).join('\n');
}
