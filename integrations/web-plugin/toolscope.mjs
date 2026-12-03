// 0.41.0 (speed): a session gets the tools it can use, not all of them.
//
// Every model call carries the description of every tool the session has. The routine-step worker of a browser task
// (session agent:main:webtask-ID, the cheaper model, one call per step) was given all ~200 of this plugin's tools: phone,
// mail, calendar, health, missions, builds. Its instructions let it use twelve. Fewer tools is a smaller prompt on every
// step, so each step's model call starts sooner and costs less, and the gateway holds less per session.
//
// How: a tool is registered as a function of the session it is for; returning nothing means the tool does not exist there.
// (deepwork.mjs already registers its tools this way.) This wraps registration so that rule applies to every tool here.
// It fails open: a session this file does not recognise, or a registration with no session to look at, gets every tool,
// exactly as before. The owner's conversation is not narrowed here: which groups it needs depends on what is asked, and
// choosing wrong would cost a turn. That needs measuring on the live gateway first.
import {sessionKind} from './recall.mjs';

// What the worker's own instructions name (webextras.mjs WORKER_TEXT), and reading tools around them. No review, open, close,
// complete, sign-in or sending tool: the worker is told to stop for those, and the server refuses them from it anyway.
// 0.51.7: the one list lives in connector-gate.mjs, which every plugin carries, so mail and phone tools are hidden from it too.
import {WORKER_TOOLS} from './connector-gate.mjs';
export {WORKER_TOOLS};

export function toolAllowed(ctx, name) {
  if (!name || !ctx || typeof ctx.sessionKey !== 'string') return true;
  return sessionKind(ctx.sessionKey) === 'webtask' ? WORKER_TOOLS.has(name) : true;
}
export function withToolScope(api, {allowed = toolAllowed, stats = null} = {}) {
  return new Proxy(api, {
    get(target, prop, receiver) {
      if (prop !== 'registerTool') return Reflect.get(target, prop, receiver);
      return (tool, opts) => {
        const name = (opts && opts.name) || (typeof tool === 'object' && tool ? tool.name : null);
        if (!name) return target.registerTool(tool, opts);            // nothing to decide by: registered as it was
        const scoped = ctx => {
          const ok = allowed(ctx, name);
          if (stats) stats(ctx, name, ok);
          if (!ok) return undefined;
          return typeof tool === 'function' ? tool(ctx) : tool;
        };
        return target.registerTool(scoped, {...opts, name});
      };
    },
  });
}
