'use strict';
// 1.9.2 (Dec 22 2026): sign-in pages in Spanish.
//
// Every rule that decides what a sign-in screen is, which button is its own, what may be pressed and what must not (vault_driver.cjs,
// signin_map.cjs, okta_flow.cjs) is a list of ENGLISH words. On a Spanish page the rules that allow found nothing, and, worse, the
// one that refuses ("Buy", "Pay", "Register", "Continue with Google") refused nothing: "Pagar" and "Registrarse" were presses like
// any other. This module lets the same rules read Spanish:
//
//   es(text)          the text with the Spanish phrases of signin_words.json written in the rules' own English ("Iniciar sesión" ->
//                     "sign in"). Everything else stays as it is, and a text with no such phrase comes back UNCHANGED, so an English
//                     page takes exactly the path it took before.
//   es(text, true)    the words of a box (its name, id, label, placeholder): a few more phrases (RUT, DNI, cédula), and names written
//                     as one word (txtUsuario).
//   esPath(path)      the path of an address names a sign-in in Spanish (/iniciar-sesion, /acceso).
//
// Only what a rule READS goes through es(). What the driver reports, shows the owner or uses to find a control again is always the
// site's own words. SOURCE is the reader as text, put in front of a function that runs in the page (signin_map.cjs withSeen): nothing
// is left on the page's window. The server reads the same table (integrations/web/signin_words.py).
const fs = require('node:fs'), path = require('node:path');

// On a computer the table sits next to this file (bundle.py); in the repository it is the server's, one copy for both.
const FILE = [path.join(__dirname, 'signin_words.json'), path.join(__dirname, '..', 'web', 'signin_words.json')].find(f => fs.existsSync(f));
const RAW = JSON.parse(fs.readFileSync(FILE, 'utf8'));

// a phrase as a full regular expression: macros filled in, a space for any run of spaces, hyphens or underscores (runs in the page too)
const EXPAND = function (p, macros) { let s = p; for (let i = 0; i < 6 && /\{[A-Z]+\}/.test(s); i++) s = s.replace(/\{([A-Z]+)\}/g, (m, k) => macros[k]); return s.replace(/ /g, '[ \\u00a0_\\-]+'); };
// Three hundred phrases tried at every word of a long page took 20 ms. A phrase can only start at a word that begins the way it does,
// so the phrases are filed by first letter (read from their own patterns) and a word is tried against its file only, in the table's
// order. firsts() reads the few constructs the table uses; anything else is an error here, never a phrase silently lost.
function firsts(src) {
  let i = 0;
  const alt = () => { const set = new Set(); let empty = false; for (;;) { const [s, e] = seq(); s.forEach(c => set.add(c)); empty = empty || e; if (src[i] === '|') { i++; continue; } return [set, empty]; } };
  const seq = () => { const set = new Set(); let open = true; while (i < src.length && src[i] !== '|' && src[i] !== ')') { const [s, e] = atom(); if (open) s.forEach(c => set.add(c)); if (!e) open = false; } return [set, open]; };
  const atom = () => { let r; const c = src[i];
    if (c === '^' || c === '$') { i++; return [new Set(), true]; }
    if (c === '(') { const look = /^\(\?[=!]/.test(src.slice(i, i + 3)); if (!look && src.slice(i, i + 3) !== '(?:') throw new Error('signin_words.json: only (?: (?= (?! groups: ' + src); i += 3; r = alt(); if (src[i] !== ')') throw new Error('unbalanced: ' + src); i++; if (look) return [new Set(), true]; }
    else if (c === '[') { const e = src.indexOf(']', i), body = src.slice(i + 1, e); i = e + 1; const set = new Set(); if (body[0] === '^') throw new Error('a phrase cannot start with [^: ' + src);
      for (let k = 0; k < body.length; k++) { if (body[k] === '\\') { k++; continue; } if (body[k + 1] === '-' && k + 2 < body.length) { for (let x = body.charCodeAt(k); x <= body.charCodeAt(k + 2); x++) set.add(String.fromCharCode(x)); k += 2; } else set.add(body[k]); } r = [set, false]; }
    else if (c === '\\') throw new Error('no escapes in signin_words.json: ' + src);
    else { i++; r = [new Set([c]), false]; }
    if (src[i] === '?' || src[i] === '*') { i++; r = [r[0], true]; } else if (src[i] === '+') i++; else if (src[i] === '{') i = src.indexOf('}', i) + 1;
    return r; };
  const [set, empty] = alt(); if (empty || i !== src.length) throw new Error('signin_words.json: a phrase that can be empty or was not read: ' + src);
  return [...set];
}
function files(list) {                                                // letter -> the numbers of the phrases that can start with it
  const out = {};
  list.forEach(([p], n) => { const used = p.match(/\{([A-Z]+)\}/g) || []; for (const m of used) if (!(m.slice(1, -1) in RAW.macros)) throw new Error('signin_words.json: no macro ' + m);
    let full = p; for (let i = 0; i < 6 && /\{[A-Z]+\}/.test(full); i++) full = full.replace(/\{([A-Z]+)\}/g, (m, k) => RAW.macros[k]);
    for (const c of firsts(full)) { if (!/[a-z0-9]/.test(c)) throw new Error('a phrase starts with "' + c + '": ' + p); (out[c] = out[c] || []).push(n); } });
  return out;
}
const TABLE = {macros: RAW.macros, main: RAW.phrases, mainAt: files(RAW.phrases), field: RAW.field_phrases, fieldAt: files(RAW.field_phrases), inside: RAW.field_inside, paths: RAW.paths};

// Runs in the page and here. No outer names: it travels as text.
const READER = function (T, expand) {
  const FOLD = {'á': 'a', 'à': 'a', 'ä': 'a', 'â': 'a', 'ã': 'a', 'é': 'e', 'è': 'e', 'ë': 'e', 'ê': 'e', 'í': 'i', 'ì': 'i', 'ï': 'i', 'î': 'i', 'ó': 'o', 'ò': 'o', 'ö': 'o', 'ô': 'o', 'õ': 'o', 'ú': 'u', 'ù': 'u', 'ü': 'u', 'û': 'u', 'ñ': 'n', 'ç': 'c'};
  const fold = t => t.toLowerCase().replace(/[\u00e0-\u00fc]/g, c => FOLD[c] || c);
  const seen = new Map(), made = {}, WORD = /[a-z0-9]+/g;
  const run = (t, set) => {
    const f = fold(t); if (f.length !== t.length) return null;        // a letter whose small form is longer: change nothing
    let r = '', last = 0, hits = 0, w; WORD.lastIndex = 0;
    while ((w = WORD.exec(f))) {
      const c = w[0][0], at = T[set + 'At'][c]; if (!at) continue;
      const rx = made[set + c] = made[set + c] || new RegExp('(?:' + at.map(n => '(' + expand(T[set][n][0], T.macros) + ')').join('|') + ')(?![a-z0-9])', 'y'); rx.lastIndex = w.index;
      const m = rx.exec(f); if (!m || !m[0]) continue;
      WORD.lastIndex = w.index + m[0].length;
      let i = 1; while (m[i] === undefined) i++;
      let en = T[set][at[i - 1]][1]; if (en.includes('{PROV}')) en = en.replace('{PROV}', (m[0].match(new RegExp(T.macros.PROV + '$')) || [''])[0]);
      if (en === m[0]) continue;
      r += t.slice(last, w.index) + en; last = w.index + m[0].length; hits++;
    }
    return hits ? r + t.slice(last) : null;
  };
  const es = (text, box) => {
    if (typeof text !== 'string' || !text) return text;
    const key = (box ? '1' : '0') + text; if (seen.has(key)) return seen.get(key);
    let t = text.normalize('NFC').replace(/[\u00bf\u00a1]/g, '');     // without the opening marks of a Spanish question
    if (box) t = t.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/\s+/g, ' ');
    let r = null;
    if (box) r = run(t, 'field');                                      // first: "número de documento" is one thing, not "number"
    const m = run(r === null ? t : r, 'main'); if (m !== null) r = m;
    if (box) {
      const low = fold(t); for (const [part, en] of T.inside) if (low.includes(part) && !(r || '').includes(en)) r = (r === null ? t : r) + ' ' + en;
      if (r !== null) r = r.toLowerCase();
    }
    r = r === null ? text : r.trim();
    if (seen.size > 4000) seen.clear(); seen.set(key, r); return r;
  };
  const esPath = p => new RegExp(T.paths, 'i').test(fold(String(p || '')));
  return {es, esPath};
};
const SOURCE = 'const {es, esPath} = (' + READER.toString() + ')(' + JSON.stringify(TABLE) + ', ' + EXPAND.toString() + ');\n';
const {es, esPath} = READER(TABLE, EXPAND);
module.exports = {es, esPath, SOURCE, RAW, FILE};
