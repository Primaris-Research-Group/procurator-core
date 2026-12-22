// The owner's language (0.58.7, Dec 21 2026): what PROCURATOR itself writes to the owner, in English or Spanish.
// The plugin side of integrations/web/i18n.py: the same catalogue (i18n/es.json), the same rules, the same results
// (i18n.test.mjs runs the shared cases). Read that file's header for how a message is translated and what never is.
//
//   language()            'en' or 'es' (the one-word file the web broker keeps in /run/procurator-web, then owner.json)
//   out(text)             text as the owner should see it; never with a keep mark in it
//   keep(text)            text that must reach the owner exactly as it is
//   withLanguage(api)     every command's reply goes through out(); descriptions of commands are left to the gateway
//   replyLine(lang)       the line that tells the model which language the owner reads
import fs from 'node:fs';
import net from 'node:net';

export const LANGS = {en: 'English', es: 'Español'};
export const DEFAULT = 'en';
export const LANG_FILE = process.env.PROCURATOR_LANG_FILE || '/run/procurator-web/language';
const OWNER_FILE = process.env.PROCURATOR_OWNER_FILE || '/opt/procurator/config/owner.json';
export const KEEP_OPEN = '\ue000', KEEP_CLOSE = '\ue001';

export function normalize(code) {
  const c = String(code ?? '').trim().toLowerCase();
  if (['es', 'esp', 'spa', 'espanol', 'español', 'spanish', 'castellano'].includes(c) || c.startsWith('es-') || c.startsWith('es_')) return 'es';
  if (['en', 'eng', 'english', 'ingles', 'inglés'].includes(c) || c.startsWith('en-') || c.startsWith('en_')) return 'en';
  return null;
}

const cache = {at: null, lang: null, checked: 0};
let forced = null;                                   // tests: setLanguage('es')
export function setLanguage(code) { forced = code == null ? null : normalize(code); cache.at = null; cache.checked = 0; }
export function language(now = Date.now()) {
  if (forced) return forced;
  if (now - cache.checked < 2000 && cache.lang) return cache.lang;      // one stat every two seconds at most
  cache.checked = now;
  try {
    const st = fs.statSync(LANG_FILE), key = st.mtimeMs + ':' + st.size;
    if (cache.at !== key) { cache.at = key; cache.lang = normalize(fs.readFileSync(LANG_FILE, 'utf8').slice(0, 16)); }
    if (cache.lang) return cache.lang;
  } catch { /* no file: the broker has not started yet, or this is a test */ }
  try { cache.lang = normalize(JSON.parse(fs.readFileSync(OWNER_FILE, 'utf8')).language) || DEFAULT; } catch { cache.lang = DEFAULT; }
  return cache.lang;
}

export const keep = (text, lang = language()) => lang === 'en' ? String(text ?? '') : KEEP_OPEN + String(text ?? '') + KEEP_CLOSE;
export const stripKeep = text => String(text).split(KEEP_OPEN).join('').split(KEEP_CLOSE).join('');

const key = s => String(s).split(/\s+/).filter(Boolean).join(' ');
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export class Catalogue {
  constructor(data) {
    this.lines = new Map(Object.entries(data.lines || {}).map(([k, v]) => [key(k), v]));
    this.heads = data.heads || {};
    this.labels = data.labels || {};
    this.items = new Map(Object.entries(data.items || {}).map(([k, v]) => [key(k), v]));
    const pats = [], PLACE = /\{(\w+)(?:\*([^}]*))?\}/g;      // {name} is data; {name*; } is a list of our own phrases (see i18n.py)
    for (const [en, es] of data.patterns || []) {
      let src = '', last = 0; const seps = {};
      for (const m of en.matchAll(PLACE)) { src += esc(en.slice(last, m.index)) + '(?<' + m[1] + '>.+?)'; if (m[2] !== undefined) seps[m[1]] = m[2]; last = m.index + m[0].length; }
      src += esc(en.slice(last));
      pats.push([new RegExp('^(?:' + src + ')$', 'u'), es, seps, en.replace(PLACE, '').length]);
    }
    pats.sort((a, b) => b[3] - a[3]);
    this.patterns = pats.map(([rx, es, seps]) => [rx, es, seps]);
  }
  sentence(s) {
    const k = key(s);
    if (!k) return null;
    if (this.lines.has(k)) return this.lines.get(k);
    for (const [rx, es, seps] of this.patterns) {
      const m = rx.exec(k);
      if (m) {
        let bad = false;
        const groups = {...(m.groups || {})};
        for (const [name, sep] of Object.entries(seps)) if (groups[name] !== undefined) groups[name] = groups[name].split(sep).map(x => this.item(x)).join(sep);
        const out = es.replace(/\{(\w+)(?:\*[^}]*)?\}/g, (_a, name) => { const v = groups[name]; if (v === undefined) { bad = true; return ''; } return v; });
        return bad ? null : out;
      }
    }
    return null;
  }
  item(x) { const k = key(x); if (this.items.has(k)) return this.items.get(k); const s = this.sentence(x); return s === null ? x : s; }
  line(raw) {
    if (!raw.trim() || raw.includes(KEEP_OPEN)) return raw;
    const whole = this.sentence(raw.trim());        // a line of ours that begins with its own mark ("✅ Copy approval line")
    if (whole !== null) return raw.slice(0, raw.length - raw.trimStart().length) + whole + raw.slice(raw.trimEnd().length);
    const lm = /^(\s*(?:[^A-Za-z0-9\s"'(/\ue000]{1,4}\s+|\d{1,2}[.)]\s+)?)(.*)$/su.exec(raw);
    const lead = lm[1]; let core = lm[2];
    const trimmed = core.replace(/\s+$/u, ''), tail = core.slice(trimmed.length); core = trimmed;
    let got = this.sentence(core);
    if (got !== null) return lead + got + tail;
    let m = /^([A-Z][A-Z0-9 \-'/&]{2,60}?)( — | - |: )(.*)$/u.exec(core);
    if (m && Object.hasOwn(this.heads, m[1])) { const rest = this.sentence(m[3]); return lead + this.heads[m[1]] + m[2] + (rest !== null ? rest : m[3]) + tail; }
    if (Object.hasOwn(this.heads, core)) return lead + this.heads[core] + tail;
    m = /^([^:\n]{1,48}):(\s+)(.*)$/u.exec(core);
    if (m && Object.hasOwn(this.labels, m[1]) && !m[1].startsWith('/')) return lead + this.labels[m[1]] + ':' + m[2] + m[3] + tail;      // the value is data: never changed
    if (core.endsWith(':') && Object.hasOwn(this.labels, core.slice(0, -1))) return lead + this.labels[core.slice(0, -1)] + ':' + tail;
    const parts = core.split(/(?<=[.!?:])(\s+)/u);
    if (parts.length > 1 && parts.length <= 41) {      // sentences (even places) and the spaces between them (odd places)
      const out = []; let changed = false, i = 0;
      while (i < parts.length) {
        if (i % 2) { out.push(parts[i]); i++; continue; }
        let hit = false;
        for (let j = parts.length - 1; j >= i; j -= 2) {   // the longest run of sentences the catalogue knows, first
          const g = this.sentence(parts.slice(i, j + 1).join(''));
          if (g !== null) { out.push(g); changed = true; i = j + 1; hit = true; break; }
        }
        if (!hit) { out.push(parts[i]); i++; }
      }
      if (changed) return lead + out.join('') + tail;
    }
    return raw;
  }
  text(text) { return String(text).split('\n').map(x => this.line(x)).join('\n'); }
}

const catalogues = new Map();
// 0.58.8: an add-on's own words, i18n/es.<id>.json beside ours (i18n.py with_addons). Ours win; a file that cannot be read is left out.
function withAddons(data, lang) {
  let names = [];
  try { names = fs.readdirSync(new URL('./i18n/', import.meta.url)).filter(n => n.startsWith(lang + '.') && n.endsWith('.json') && n.split('.').length === 3).sort(); } catch { return data; }
  for (const n of names) {
    try {
      const more = JSON.parse(fs.readFileSync(new URL('./i18n/' + n, import.meta.url), 'utf8'));
      for (const k of ['lines', 'heads', 'labels', 'items']) data[k] = {...(more[k] || {}), ...(data[k] || {})};
      data.patterns = [...(data.patterns || []), ...(more.patterns || [])];
    } catch { /* that add-on's words stay in English */ }
  }
  return data;
}
export function catalogue(lang) {
  if (!catalogues.has(lang)) {
    try { catalogues.set(lang, new Catalogue(withAddons(JSON.parse(fs.readFileSync(new URL('./i18n/' + lang + '.json', import.meta.url), 'utf8')), lang))); }
    catch { catalogues.set(lang, null); }
  }
  return catalogues.get(lang);
}

export function tr(text, lang = language()) {
  if (lang === 'en' || typeof text !== 'string' || !text) return text;
  const cat = catalogue(lang);
  if (!cat) return text;
  const held = [];
  const marked = text.replace(/\ue000([\s\S]*?)\ue001/gu, (_a, inner) => { held.push(inner); return KEEP_OPEN + (held.length - 1) + KEEP_CLOSE; });
  return cat.text(marked).replace(/\ue000(\d+)\ue001/gu, (_a, i) => KEEP_OPEN + held[Number(i)] + KEEP_CLOSE);
}
const units = s => { let n = 0; for (let i = 0; i < s.length; i++) n++; return n; };      // JavaScript strings are UTF-16 already
export function out(text, lang = language(), limit = 4096) {
  if (typeof text !== 'string') return text;
  const done = stripKeep(tr(text, lang));
  if (limit && units(done) > limit) { const plain = stripKeep(text); if (units(plain) <= limit) return plain; }
  return done;
}
export function T(text, values = null, lang = language()) {
  let s = text;
  if (lang !== 'en') { const cat = catalogue(lang); const got = cat?.lines.get(key(text)); if (got !== undefined && got !== null) s = got; }
  return values ? s.replace(/\{(\w+)\}/g, (a, name) => Object.hasOwn(values, name) ? String(values[name]) : a) : s;
}

// The line every conversation carries so the model answers in the owner's language. English: nothing is added.
export function replyLine(lang = language()) {
  if (lang !== 'es') return '';
  return 'OWNER LANGUAGE: Spanish (es). Write everything you say to the owner in Spanish (neutral Latin American, "usted"), including summaries of tool results, ' +
    'questions and status lines, even though your instructions and tool results are in English. Keep exactly as they are: command lines (/mailsend …), approval codes, ' +
    'ids, addresses, file names, amounts, and the words a website, email or document itself uses (quote them as written). Text you write TO OTHER PEOPLE on the ' +
    "owner's behalf (emails, messages, forms, calls) is in the language of the person or site it goes to, not necessarily Spanish; ask if unsure. " +
    'If the owner writes to you in English, answer in English for that message.';
}

// Every command's reply, and every message this plugin sends the owner through the gateway, in the owner's language.
// rest (optional): async (original, translated) => text. The web broker's "language_rest" action: lines the catalogue left in
// English, put into Spanish under lang_rest.py's rules (never an approval card; numbers, codes, links and quotes checked).
// It is asked only for a Spanish owner and only when a line stayed as it was; when it fails the catalogue's text is used.
async function finish(text, rest) {
  const lang = language();
  if (lang === 'en' || typeof text !== 'string') return text;
  const done = tr(text, lang);
  let final = done;
  if (rest && !done.includes(KEEP_OPEN)) {
    const a = text.split('\n'), b = done.split('\n');
    if (a.length === b.length && a.some((x, i) => x === b[i] && /[A-Za-z]{2,}\s+[A-Za-z]{2,}/.test(x))) {
      try { const r = await rest(text, done); if (typeof r === 'string' && r.split('\n').length === b.length) final = r; } catch { /* the catalogue's text */ }
    }
  }
  final = stripKeep(final);
  if (final.length > 4096 && stripKeep(text).length <= 4096) return stripKeep(text);
  return final;
}
// The web broker's owner socket, for the mail and phone plugins (the web plugin has its own caller): one request, 12 seconds.
export function restViaWeb(original, text, path = '/run/procurator-web/approval.sock') {
  return new Promise(resolve => {
    let data = '', done = false;
    const end = v => { if (!done) { done = true; resolve(v); } };
    try {
      const socket = net.createConnection(path);
      socket.setTimeout(12000);
      socket.on('connect', () => socket.write(JSON.stringify({action: 'language_rest', args: {original, text}}) + '\n'));
      socket.on('data', chunk => { data += chunk.toString('utf8'); if (data.length > 200000) { socket.destroy(); end(text); return; }
        if (data.includes('\n')) { socket.end(); try { const r = JSON.parse(data.split('\n')[0]); end(r.ok && typeof r.result?.text === 'string' ? r.result.text : text); } catch { end(text); } } });
      socket.on('timeout', () => { socket.destroy(); end(text); });
      socket.on('error', () => end(text));
      socket.on('end', () => end(text));
    } catch { end(text); }
  });
}
export function withLanguage(api, {rest = null} = {}) {
  return new Proxy(api, {
    get(target, prop, receiver) {
      if (prop !== 'registerCommand') return Reflect.get(target, prop, receiver);
      return (cmd, ...more) => {
        if (!cmd || typeof cmd.handler !== 'function') return target.registerCommand(cmd, ...more);
        const handler = cmd.handler;
        return target.registerCommand({...cmd, async handler(ctx) {
          const r = await handler(ctx);
          try { if (r && typeof r.text === 'string') return {...r, text: await finish(r.text, rest)}; } catch { /* the English reply */ }
          return r;
        }}, ...more);
      };
    },
  });
}
export function sendInLanguage(gateway, {rest = null} = {}) {
  return async (method, params, ...more) => {
    try { if (method === 'send' && params && typeof params.message === 'string') params = {...params, message: await finish(params.message, rest)}; } catch { /* as it was */ }
    return gateway(method, params, ...more);
  };
}
