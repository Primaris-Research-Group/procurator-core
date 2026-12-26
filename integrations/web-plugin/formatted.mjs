// 0.59.8: a command pasted as formatted text (Dec 24 and Dec 26 2026).
//
// The owner copied "/masteranswer ID o9 Yes ..." from a chat's code block and pasted it in Telegram. Telegram keeps the formatting, so it
// marks the text as code, not as a command, and the gateway turns it into `/masteranswer ...` with backticks. That no longer begins with
// "/", so no command ran; the message went to the assistant, which answered "I received your answer". The run waited on. On Dec 24 the
// same happened to an approval line ("Your approval went through", and the build was still waiting).
//
// Hook: before_dispatch (OpenClaw), which gets the owner's own Telegram message before any model sees it. When the WHOLE message is one
// command wrapped in formatting (code, code block, bold, italic, underline, strike, spoiler, quote) or behind invisible characters:
//   * a command that only looks something up, or that answers or steers a run by that run's own id, runs as if it had been typed;
//   * every other command (approvals, sends, settings, the gateway's own such as /new) does NOT run. The owner is told so in plain
//     words, with the clean line and a button that copies it. Approvals keep the one path they have: the owner's own command line.
// Why not simply run everything: a message the owner forwards looks the same here as one he typed, and its text is someone else's.
// Prose about a command ("`/mailsend` does not work") is not a whole command and goes to the assistant as before.
import {splitCommands} from './cmdlines.mjs';
import {keep, out as inLanguage} from './i18n.mjs';

const MAX = 4096, COPY_MAX = 256;
const INVISIBLE = /^[\s\u00a0\u00ad\u200b-\u200f\u2028-\u202f\u2060-\u2064\ufeff]+/, INVISIBLE_END = /[\s\u00a0\u00ad\u200b-\u200f\u2028-\u202f\u2060-\u2064\ufeff]+$/;
const COMMAND = /^\/([a-z][a-z0-9_]{0,31})(?:@[a-z0-9_]+)?(?:\s+([\s\S]*))?$/i;
// The markers the gateway writes for Telegram's formatting (helpers: TELEGRAM_FORMATTING_MARKERS), longest first.
const MARKERS = ['**', '__', '~~', '||', '_'];

const strip = s => s.replace(INVISIBLE, '').replace(INVISIBLE_END, '');
function unwrap(s) {
  const fence = /^(`{3,})[^\n`]*\n([\s\S]*?)\n?\1$/.exec(s);
  if (fence && !fence[2].includes(fence[1])) return fence[2];
  const tick = /^`+/.exec(s)?.[0];
  if (tick) {
    if (!s.endsWith(tick) || s.length <= 2 * tick.length) return null;
    const inner = s.slice(tick.length, -tick.length);
    return inner.includes(tick) || inner.startsWith('`') && tick.length > 2 ? null : inner;
  }
  for (const m of MARKERS) if (s.startsWith(m) && s.endsWith(m) && s.length > 2 * m.length) { const inner = s.slice(m.length, -m.length); return m.length > 1 && inner.includes(m) ? null : inner; }
  if (/^>\s?/.test(s)) return s.split('\n').map(l => l.replace(/^>\s?/, '')).join('\n');
  return null;
}

// {name, args, line} when the whole text is one command that the gateway did not take for one, else null. plain: it begins with "/" as it
// should, and Telegram still did not mark it. (The gateway's own commands pass here in
// that form every time, and another plugin's command may not be there at all: the handler leaves both.)
const HEAD = /^(`+|\*\*|__|~~|\|\||_)(\/[a-z][a-z0-9_]{0,31})\1(\s+[a-f0-9]{16}(?:\s[\s\S]*)?)$/i;   // only the word is formatted, and an id follows: not prose
export function formattedCommand(text) {
  const raw = String(text ?? '');
  if (!raw || raw.length > MAX) return null;
  let s = strip(raw);
  if (s.startsWith('/')) { const m = COMMAND.exec(s); return m ? {name: m[1].toLowerCase(), args: (m[2] ?? '').trim(), line: s, plain: raw.trim().startsWith('/')} : null; }
  const head = HEAD.exec(s);
  if (head) s = head[2] + head[3];
  for (let i = 0; i < 5 && s && !s.startsWith('/'); i++) { const inner = unwrap(s); if (inner === null) return null; s = strip(inner); }
  const m = COMMAND.exec(s);
  return m ? {name: m[1].toLowerCase(), args: (m[2] ?? '').trim(), line: s} : null;
}

// Commands that run from formatted text. LOOK: shows something, whatever its arguments. BARE: shows something when it has none (with
// arguments it changes something). BY_ID: an answer, a note or a pause for one build or run, named by its own 16-character id.
export const LOOK = new Set(['manual', 'buildstatus', 'buildlog', 'buildreview', 'masterstatus']);
export const BARE = new Set(['activity', 'ai', 'brief', 'budget', 'effort', 'jobs', 'keyexpiry', 'library', 'memory', 'mission', 'permissions', 'prefs', 'quick', 'research', 'routines', 'sitelogins',
  'spendcap', 'spendcard', 'webguard', 'webrelaxed', 'webstats']);
export const BY_ID = new Set(['buildnote', 'masteranswer', 'masterpause']);
export function runsFormatted({name, args}) {
  if (/\n\s*\//.test(args)) return false;                                   // more commands behind it: each is judged on its own, so send them again
  return LOOK.has(name) || (BARE.has(name) && !args) || (BY_ID.has(name) && /^[a-f0-9]{16}(?:\s|$)/.test(args));
}

// Commands this plugin does not register itself: the mail and phone plugins' (test: read from their sources) and the gateway's own.
export const OTHERS = ['smssend', 'mailsend', 'mailautocc', 'mailtrash', 'calapprove', 'assistantemail', 'mailname', 'mailcancel', 'mailreview',
  'callquiet', 'callreview', 'callme', 'llamame', 'calltranscript', 'callreport', 'voicemail', 'calltest', 'callapprove', 'callcancel', 'callstatus', 'callend'];
export const GATEWAY = ['new', 'reset', 'stop', 'status', 'help', 'commands', 'model', 'models', 'compact', 'context', 'usage', 'whoami', 'restart', 'approve'];

export const NOT_RUN = 'NOT RUN';
const WHY = 'Telegram did not read it as a command. That happens when a line is pasted with its formatting, for example out of a code block. Nothing was done.';
const SEND = 'Send it as this plain line:', SEND_EACH = 'Send these as plain lines, one message each:';

export function registerFormatted(api, {handlers, owner, notify = null, words = inLanguage, log = m => console.log('[procurator-web] ' + m)}) {
  const known = name => handlers.has(name) || OTHERS.includes(name) || GATEWAY.includes(name);
  const handler = async (event, ctx) => {
    try {
      const who = String(event?.senderId ?? ctx?.senderId ?? '').replace(/^telegram:/, '');
      // The owner's own Telegram message in the private chat: the sender's number, a real Telegram message id, no group.
      if ((event?.channel ?? ctx?.channelId) !== 'telegram' || event?.isGroup || !owner || who !== String(owner) || !/^\d{1,18}$/.test(String(event?.messageId ?? ctx?.messageId ?? ''))) return;
      const c = formattedCommand(event?.content);
      if (!c || !known(c.name) || (c.plain && !handlers.has(c.name))) return;
      const run = handlers.get(c.name);
      if (run && runsFormatted(c)) {
        log(`/${c.name} came as formatted text and is run`);
        // From here on the message is a command: an error is its answer, never a reason to hand it to the assistant.
        try { return {handled: true, text: (await run({args: c.args, commandBody: c.line, channel: 'telegram', senderId: who, isAuthorizedSender: true, sessionKey: event?.sessionKey ?? ctx?.sessionKey}))?.text || 'Done.'}; }
        catch (e) { return {handled: true, text: `/${c.name}: ${String(e?.message || e).slice(0, 300)}`}; }
      }
      log(`/${c.name} came as formatted text and was not run`);
      const {first, rest} = splitCommands(c.args, new Set([...handlers.keys(), ...OTHERS, ...GATEWAY]));
      const lines = rest.length ? [`/${c.name}${first ? ' ' + first : ''}`, ...rest.map(x => `/${x.name}${x.args ? ' ' + x.args : ''}`)] : [c.line];
      const text = `${NOT_RUN} — /${c.name}\n\n${WHY}\n\n${lines.length > 1 ? SEND_EACH : SEND}\n${lines.map(l => l.split('\n').map((x, i) => i ? keep(x) : x).join('\n')).join('\n')}`;
      if (notify && text.length <= MAX) try { if (await notify(text, lines.length === 1 && c.line.length <= COPY_MAX ? c.line : null)) return {handled: true}; } catch { /* answered below, without the button */ }
      return {handled: true, text: await words(text)};
    } catch (e) {
      log('formatted command left to the assistant: ' + String(e?.message || e).slice(0, 120));
      return;
    }
  };
  try { api.on?.('before_dispatch', handler, {priority: 100, registrationId: 'procurator-formatted-commands'}); }
  catch (e) { console.warn('[procurator-web] formatted commands not registered: ' + (e?.message || e)); }
  return {handler};
}
