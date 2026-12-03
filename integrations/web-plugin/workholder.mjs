// 0.47.0 (work engine): tell the broker which background task is asking for the browser.
//
// The broker runs one browser per machine (0.51.15; one in all before). Each browser a background session opens is held by its task (work.py); another task
// that asks for the browser gets RESOURCE BUSY and parks itself (work_wait), and no task can close a browser another task
// holds. For that the broker must know who asks: this wraps the two browser tools that open and close a browser so that a
// call from a background task's session carries _work {holder, title}. The holder comes from the session key only (T-7, a
// helper T-7/p2, a task packet packet:NAME); a value the model puts in the arguments is always dropped first (the tools'
// schemas do not allow it either). The owner's conversation carries nothing and is treated as the owner.
import {holderOf} from './deepwork.mjs';

export const HOLDER_TOOLS = new Set(['web_browser_open', 'web_browser_close']);

export function withHolder(args, sessionKey, title = () => null) {
  const a = {...(args && typeof args === 'object' ? args : {})};
  delete a._work;
  const holder = holderOf(sessionKey);
  if (holder) { let t = null; try { t = title(holder); } catch { } a._work = {holder, title: String(t || '').slice(0, 80)}; }
  return a;
}

export function withWorkHolder(api, {title = () => null} = {}) {
  const wrap = (tool, ctx) => {
    if (!tool || typeof tool !== 'object' || typeof tool.execute !== 'function') return tool;
    const run = tool.execute.bind(tool);
    return {...tool, execute: (id, args, ...rest) => run(id, withHolder(args, ctx?.sessionKey, title), ...rest)};
  };
  return new Proxy(api, {
    get(target, prop, receiver) {
      if (prop !== 'registerTool') return Reflect.get(target, prop, receiver);
      return (tool, opts) => {
        const name = (opts && opts.name) || (typeof tool === 'object' && tool ? tool.name : null);
        if (!HOLDER_TOOLS.has(name)) return target.registerTool(tool, opts);
        return target.registerTool(ctx => wrap(typeof tool === 'function' ? tool(ctx) : tool, ctx), {...opts, name});
      };
    },
  });
}
