// 0.56.1 r10 (B6, the member's install Dec 3): Telegram delivers "/sync machine mac" and "/sync signin chatgpt" sent in one
// message as one /sync whose arguments run on into the second line, so the owner got the usage text and neither ran.
// Each later line that starts with one of this plugin's commands now runs as its own command, in order (at most 5), and the
// answers come back together. Lines that are not a command stay with the command above them (multi-line arguments keep
// working). A line naming a command this plugin does not have is reported, not guessed.
const MAX = 5;
const LINE = /^\/([a-z][a-z0-9_]{0,31})(?:@[A-Za-z0-9_]+)?(?:\s+([\s\S]*))?$/;

export function splitCommands(args, known) {
  const lines = String(args ?? '').split(/\r?\n/);
  const out = [{name: null, args: []}], skipped = [];
  lines.forEach((raw, i) => {
    const line = raw.trim(), m = i > 0 ? LINE.exec(line) : null;
    if (m && known.has(m[1])) out.push({name: m[1], args: m[2] ? [m[2]] : []});
    else if (m) skipped.push('/' + m[1]);
    else out[out.length - 1].args.push(raw);
  });
  return {first: out[0].args.join('\n').trim(), rest: out.slice(1).map(x => ({name: x.name, args: x.args.join('\n').trim()})), skipped};
}

export function withCommandLines(api) {
  const handlers = new Map();
  const wrapped = Object.create(api);
  wrapped.commandHandlers = handlers;   // 0.59.8: name -> handler, for a command that came as formatted text (formatted.mjs)
  wrapped.registerCommand = def => {
    if (!def || typeof def.handler !== 'function' || !def.name) return api.registerCommand(def);
    handlers.set(def.name, def.handler);
    const own = def.handler;
    return api.registerCommand({...def, async handler(ctx) {
      const s = String(ctx?.args ?? '');
      if (!/\n\s*\//.test(s)) return own(ctx);
      const {first, rest, skipped} = splitCommands(s, handlers);
      if (!rest.length && !skipped.length) return own(ctx);
      const replies = [];
      const r0 = await own({...ctx, args: first});
      replies.push(r0?.text ?? '');
      for (const [i, c] of rest.entries()) {
        if (i >= MAX - 1) { replies.push(`(Stopped after ${MAX} commands; send the rest again.)`); break; }
        try { const r = await handlers.get(c.name)({...ctx, args: c.args}); replies.push(`/${c.name}${c.args ? ' ' + c.args : ''}\n${r?.text ?? ''}`); }
        catch (e) { replies.push(`/${c.name}: ${String(e?.message || e).slice(0, 300)}`); }
      }
      if (skipped.length) replies.push(`Not run (send each on its own): ${skipped.join(', ')}`);
      return {...(r0 && typeof r0 === 'object' ? r0 : {}), text: replies.filter(Boolean).join('\n\n')};
    }});
  };
  return wrapped;
}
