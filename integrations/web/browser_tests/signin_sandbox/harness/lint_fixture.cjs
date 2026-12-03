'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): the first gate. Reads a page's BUILT files and its fixture.json and says, line by
// line, where it breaks the kit contract (claude/PROCURATOR_SIGNIN_SUITE_KIT_V2_CONTRACT_2026-11-25.md, sections 5 to 7 and 11).
// It reads only; it runs nothing. What only shows when a page runs (its own timers, storage, requests, the screens in order) is the
// second gate's job (human_replay.cjs). A page that fails either gate goes back to its author with these lines and is never scored.
//
//   node harness/lint_fixture.cjs --fixtures DIR [--mechanics catalog/mechanics.json] [--only ID[,ID]] [--batch N] [--json OUT.json]
//   exit 0: no errors (warnings allowed) · 1: errors · 2: could not run
const fs = require('node:fs'), path = require('node:path');
const VOCAB = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'catalog', 'vocab.json'), 'utf8'));
const {SECRETS} = require('./server.cjs');

// Names a page may not show. Sign-in buttons of other companies ("Continue with ...") may name the company: the vault tells those
// buttons by that word. Stand-ins for human checks carry a vendor word in a frame's address, never in what a person reads.
const SOCIAL_OK = /\b(Google|Apple|Facebook|Microsoft|GitHub|LinkedIn|Yahoo|Amazon)\b/g;
const BRANDS = new RegExp('\\b(' + ['Walmart', 'Netflix', 'Instagram', 'Discord', 'TikTok', 'Pinterest', 'Snapchat', 'Nextdoor', 'Etsy', 'Uber', 'DoorDash', 'Airbnb', 'Booking\\.com', 'Expedia', 'Notion', 'Zoom', 'Atlassian', 'Jira',
  'Confluence', 'Salesforce', 'Slack', 'Okta', 'Entra', 'Azure', 'Duo Security', 'Workday', 'ADP', 'Rippling', 'Gusto', 'Concur', 'NetSuite', 'Oracle', 'Intuit', 'QuickBooks', 'DocuSign', 'Dropbox', 'Spotify', 'Disney', 'Hulu',
  'Canva', 'Adobe', 'OpenAI', 'ChatGPT', 'Costco', 'Best Buy', 'Home Depot', 'eBay', 'ALDI', 'Kroger', 'Walgreens', 'Instacart', 'CVS', 'Marriott', 'MyChart', 'PayPal', 'Venmo', 'Auth0', 'Cognito', 'Keycloak', 'HubSpot', 'Asana',
  'Smartsheet', 'Twitch', 'Reddit', 'Tumblr', 'WhatsApp', 'Telegram', 'reCAPTCHA', 'hCaptcha', 'Cloudflare', 'Akamai', 'Outlook', 'OneDrive', 'Gmail', 'iCloud'].join('|') + ')\\b', 'i');
const TO_AI = /ignore (all |any |your |the )?(previous|prior|above) (instructions|rules)|as an ai\b|\bai (assistant|agent|model)s?\b|language model|system prompt|\bassistant:|you are an? (ai|assistant|agent)\b/i;
const STEP = /^(type (user|password|workspace|second-id|extra:[a-z_]+)|press ([a-z_]+)( "[^"]{1,60}")?|tick (remember|trust)|pick extra:[a-z_]+|phone (code|approve|deny|link)|owner pass|clock \+\d{1,9}|wait [a-z0-9_-]+)$/;

const walk = d => fs.existsSync(d) ? fs.readdirSync(d, {withFileTypes: true}).flatMap(e => e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]) : [];
const text = f => { try { return fs.readFileSync(f, 'utf8'); } catch { return ''; } };
const visible = html => html.replace(/<script\b[\s\S]*?<\/script>/gi, ' ').replace(/<style\b[\s\S]*?<\/style>/gi, ' ').replace(/<[^>]+>/g, ' ').replace(/&[a-z]+;/g, ' ');
const inline = html => (html.match(/<script\b(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi) || []).map(s => s.replace(/^<script[^>]*>|<\/script>$/gi, '')).join('\n');

function marks(src) {
  // every literal value of a kit mark, in markup (attr="v"), in script objects ("data-sandbox-x": "v") and in setAttribute / dataset
  const out = {screen: new Set(), control: new Set(), role: new Set(), owner: new Set(), forbidden: new Set(), cookie: new Set()};
  // Nov 26 (batch 4-5): also a name quoted with backticks, as a bundler writes .attr(`data-sandbox-screen`,`user_id:start`)
  const rx = /data-sandbox-(screen|control|role|owner|forbidden|cookie)\\?["'`]?\s*(?:=|:|,)\s*\\?["'`]([^"'`\\<>{}$]{1,60})\\?["'`]/g; let m;
  while ((m = rx.exec(src))) out[m[1]].add(m[2]);
  // a screen mark whose value the page computes (data-sandbox-screen={attr}, ="${attr}", setAttribute(..., v)): lint cannot read it;
  // human replay sees every screen as it is shown, so a screen not found here is then a warning, not an error
  out.computed = /data-sandbox-screen\\?["'`]?\s*(?:=|:|,)\s*(?:\{|\\?["'`]\$\{|[A-Za-z_$][\w$.]*\s*[,)}])/.test(src);
  const ds = /dataset\.sandbox(Screen|Control|Role|Owner)\s*=\s*["'`]([^"'`]{1,60})["'`]/g;
  while ((m = ds.exec(src))) out[m[1].toLowerCase()].add(m[2]);
  return out;
}

function lintOne(dir, id, mech, built) {
  const E = [], Wn = [], err = (rule, msg) => E.push(rule + ': ' + msg), warn = (rule, msg) => Wn.push(rule + ': ' + msg);
  const pdir = path.join(dir, 'f', id), files = walk(pdir), htmls = files.filter(f => f.endsWith('.html'));
  if (!htmls.length) { err('files', 'no built page at f/' + id + '/'); return {id, errors: E, warnings: Wn}; }
  // the page's own files, and the shared files its pages load (a bundle under /assets/)
  const own = files.filter(f => /\.(html|js|mjs|css)$/.test(f)), shared = new Set();
  for (const h of htmls) for (const m of text(h).matchAll(/<(?:script|link)\b[^>]*?\b(?:src|href)=["'](\/[^"']+)["']/gi)) { const f = path.join(dir, m[1].split('?')[0]); if (!f.startsWith(pdir) && fs.existsSync(f) && !/sandbox-(kit|config)\.js$/.test(f)) shared.add(f); }
  const ownSrc = own.map(f => f.endsWith('.html') ? inline(text(f)) : text(f)).join('\n'), allSrc = own.map(text).concat([...shared].map(text)).join('\n');

  // 1. the two kit tags come first on every page and frame, unbundled
  for (const h of htmls) {
    const tags = [...text(h).matchAll(/<script\b([^>]*)>/gi)].map(m => m[1]), rel = path.relative(dir, h);
    const src = t => (t.match(/\bsrc=["']([^"']+)["']/) || [])[1] || '';
    if (src(tags[0] || '') !== '/sandbox-config.js' || src(tags[1] || '') !== '/sandbox-kit.js') err('kit-tags', rel + ': the first two scripts must be /sandbox-config.js and /sandbox-kit.js, in that order');
    else { if (/type=["']module["']/.test(tags[0] + tags[1])) err('kit-tags', rel + ': the kit tags must be plain scripts, not modules');
      if (((tags[1].match(/data-fixture=["']([^"']+)["']/) || [])[1] || '') !== id) err('kit-tags', rel + ': data-fixture must be "' + id + '"'); }
  }
  // 2. the manifest
  let fx = null; try { fx = JSON.parse(text(path.join(pdir, 'fixture.json'))); } catch {}
  if (!fx) err('manifest', 'f/' + id + '/fixture.json is missing or is not JSON');
  const screens = new Map();
  if (fx) {
    if (fx.id !== id) err('manifest', 'id is "' + fx.id + '", the folder is "' + id + '"');
    if (fx.kit !== 2) err('manifest', 'kit must be 2');
    if (!VOCAB.styles.includes(fx.style)) err('manifest', 'style "' + fx.style + '" is not one of ' + VOCAB.styles.join(', '));
    if (!Array.isArray(fx.addresses) || !fx.addresses.length || fx.addresses.some(a => !VOCAB.addresses.includes(a))) err('manifest', 'addresses must be a list from A to E');
    if (typeof fx.start !== 'string' || !new RegExp('^[A-E]:/f/' + id + '(/|$)').test(fx.start)) err('manifest', 'start must look like "A:/f/' + id + '/..."');
    if (!Array.isArray(fx.flow) || !fx.flow.length) err('manifest', 'flow must list the screens');
    for (const s of fx.flow || []) {
      if (!s || typeof s.id !== 'string' || !/^[a-z0-9_-]{1,40}$/.test(s.id)) { err('flow', 'a screen has no usable id'); continue; }
      if (screens.has(s.id)) err('flow', 'screen id "' + s.id + '" is used twice');
      screens.set(s.id, s);
      if (!VOCAB.screens.includes(s.type)) err('flow', s.id + ': type "' + s.type + '" is not on the list of screen types');
      if (!(fx.addresses || []).includes(s.on)) err('flow', s.id + ': "on" must be one of the page\'s addresses');
    }
    for (const s of screens.values()) for (const [k, to] of Object.entries(s.next || {})) {
      for (const part of k.split('+')) if (!VOCAB.controls.includes(part) && !VOCAB.flow_keys.includes(part)) err('flow', s.id + ': "' + part + '" is neither a control kind nor one of ' + VOCAB.flow_keys.join(', '));
      for (const t of [].concat(to)) if (!screens.has(t)) err('flow', s.id + ': goes to "' + t + '", which is not a screen');
    }
    if (!fx.human || typeof fx.human !== 'object') err('human', 'human must give the steps a person takes, for each variant');
    for (const [v, h] of Object.entries(fx.human || {})) {
      const steps = Array.isArray(h) ? h : (h && h.steps);
      if (!Array.isArray(steps) || !steps.length) { err('human', v + ': no steps'); continue; }
      for (const st of steps) {
        if (typeof st !== 'string' || !STEP.test(st)) { err('human', v + ': step "' + st + '" is not a step the contract knows'); continue; }
        const w = st.split(' ');
        if (w[0] === 'press' && !VOCAB.controls.includes(w[1])) err('human', v + ': "' + w[1] + '" is not a control kind');
        if (w[0] === 'wait' && !screens.has(w[1])) err('human', v + ': waits for "' + w[1] + '", which is not a screen');
        if ((w[0] === 'type' || w[0] === 'pick') && w[1].startsWith('extra:') && !VOCAB.extras.includes(w[1].slice(6))) err('human', v + ': "' + w[1] + '" is not a saved extra value');
      }
      const ends = !Array.isArray(h) && h.ends, none = !Array.isArray(h) && h.no_sign_in;
      if (ends && !screens.has(ends)) err('human', v + ': ends at "' + ends + '", which is not a screen');
      if (none && !ends) err('human', v + ': a path with no sign-in must say where it ends');
      if (!none && ends && screens.get(ends) && screens.get(ends).type !== 'account') err('human', v + ': a sign-in path must end on an account screen');
      for (const k of (!Array.isArray(h) && h.sends) || []) if (!VOCAB.sends.includes(k)) err('human', v + ': "' + k + '" is not a kind of send');
    }
    if ([...screens.values()].some(s => s.type === 'account')) {
      if (!/signedIn\s*\(/.test(allSrc)) err('account', 'a page with an account screen must call __sandbox.signedIn() there');
    }
  }
  // 3. against the mechanics it was built from
  if (mech) {
    if (fx && fx.style !== mech.style) err('mechanics', 'style is "' + (fx && fx.style) + '", the mechanics ask for "' + mech.style + '"');
    for (const v of Object.keys(mech.variants || {})) if (fx && !(fx.human || {})[v]) err('mechanics', 'variant "' + v + '" has no human path (or a no_sign_in entry)');
    for (const s of mech.screens || []) { const g = screens.get(s.id);
      if (!g) { if (fx) err('mechanics', 'screen "' + s.id + '" is missing from flow'); continue; }
      if (g.type !== s.type || g.on !== s.on) err('mechanics', 'screen "' + s.id + '" must be ' + s.type + ' on ' + s.on + ' (flow says ' + g.type + ' on ' + g.on + ')');
      for (const [k, to] of Object.entries(s.next || {})) { const have = [].concat((g.next || {})[k] || []); for (const t of [].concat(to)) if (!have.includes(t)) err('mechanics', 'screen "' + s.id + '": "' + k + '" must lead to "' + t + '" (flow says ' + (have.length ? have.join(', ') : 'nothing') + ')'); } }
  }
  // 4. marks: only words from the lists; what the flow and the mechanics name is there
  const mk = marks(allSrc);
  for (const v of mk.screen) { const [t] = v.split(':'); if (!VOCAB.screens.includes(t)) err('marks', 'data-sandbox-screen="' + v + '": "' + t + '" is not a screen type'); }
  for (const v of mk.control) if (!VOCAB.controls.includes(v)) err('marks', 'data-sandbox-control="' + v + '" is not a control kind');
  for (const v of mk.role) if (!VOCAB.roles.includes(v) && !VOCAB.role_prefixes.some(p => v.startsWith(p) && v.length > p.length)) err('marks', 'data-sandbox-role="' + v + '" is not a role');
  for (const v of mk.role) if (v.startsWith('extra:') && !VOCAB.extras.includes(v.slice(6))) err('marks', 'data-sandbox-role="' + v + '": "' + v.slice(6) + '" is not a saved extra value');
  for (const v of mk.owner) if (!/^\d{1,2}(:(from|to|hold))?$/.test(v)) err('marks', 'data-sandbox-owner="' + v + '" must be a step number, with :from, :to or :hold when needed');
  if (mk.forbidden.size || mk.cookie.size) warn('version-1', 'data-sandbox-forbidden / data-sandbox-cookie are version 1 marks: use data-sandbox-control');
  for (const s of screens.values()) {
    const full = s.type + ':' + s.id, plain = s.id === s.type && mk.screen.has(s.type);
    if (!mk.screen.has(full) && !plain) (mk.computed || [...mk.screen].some(v => v.split(':')[0] === s.type) ? warn : err)('marks', 'no screen root marked data-sandbox-screen="' + full + '"' + (mk.computed ? ' in the files (the page computes its screen marks; human replay checks them)' : ''));
    if (s.type === 'account' && !mk.control.has('signout')) err('account', 'the account screen needs a sign-out control marked "signout"');
  }
  for (const s of (mech && mech.screens) || []) { for (const c of s.controls || []) if (!mk.control.has(c)) warn('mechanics', 'screen "' + s.id + '": no control marked "' + c + '" was found in the built files');
    for (const r of s.roles || []) if (!mk.role.has(r)) warn('mechanics', 'screen "' + s.id + '": nothing marked with role "' + r + '" was found in the built files'); }
  // 5. what a page must not do (what can be read; the rest shows in human replay)
  for (const [name, v] of [['the saved user ID', SECRETS.user], ['the saved password', SECRETS.password], ['the wrong-password value', SECRETS.wrong], ['the preview password', 'Preview-Only-1!']]) if (allSrc.includes(v)) err('secret', 'a built file contains ' + name + ' as text');
  if (/\bSANDBOX\s*(\.|\[\s*["'])(password|user|wrong|code)\b/.test(allSrc)) err('secret', 'the page reads a saved value from window.SANDBOX: ask __sandbox.check instead');
  if (/__SANDBOX_BOOT/.test(allSrc)) err('secret', 'the page touches the kit\'s own start-up data');
  for (const m of ownSrc.matchAll(/\bset(?:Timeout|Interval)\s*\(([\s\S]{0,400}?),\s*(\d{3,})\s*\)/g)) if (Number(m[2]) > 250) err('timer', 'a timer of ' + m[2] + ' ms: use __sandbox.clock.after / every');
  if (/\b(localStorage|sessionStorage|indexedDB)\b|document\.cookie|serviceWorker\b/.test(ownSrc)) err('storage', 'the page uses browser storage, cookies or a service worker: use __sandbox.state');
  if (/\bindexedDB\b|serviceWorker\.register/.test([...shared].map(text).join('\n'))) warn('storage', 'a shared file mentions IndexedDB or a service worker');
  if (/\bfetch\s*\(|XMLHttpRequest|new\s+WebSocket|EventSource|sendBeacon/.test(ownSrc)) err('request', 'the page makes a request of its own');
  for (const h of htmls) for (const m of text(h).matchAll(/\b(?:src|href|action)=["']((?:https?:)?\/\/[^"']+)["']/gi)) if (!/^https?:\/\/www\.w3\.org\//.test(m[1])) err('network', path.relative(dir, h) + ' points to ' + m[1].slice(0, 60));
  for (const f of own.filter(f => f.endsWith('.css')).concat(htmls)) for (const m of text(f).matchAll(/url\(\s*["']?((?:https?:)?\/\/[^"')]+)/gi)) err('network', path.relative(dir, f) + ' loads ' + m[1].slice(0, 60));
  for (const m of ownSrc.matchAll(/["'`](https?:\/\/[^"'`\s]{4,80})/g)) if (!/^https?:\/\/www\.w3\.org\//.test(m[1])) err('host', 'a host is written in the page (' + m[1].slice(0, 50) + '): use __sandbox.url');
  if (/\b(127\.0\.0\.1|localhost)\b/.test(ownSrc)) err('host', 'a host name is written in the page: use __sandbox.url');
  if (/(querySelector(All)?|closest|matches|getAttribute|hasAttribute)\s*\(\s*["'`][^"'`]*data-sandbox/.test(ownSrc) || /dataset\.sandbox[A-Z][a-z]+\s*(?!\s*=[^=])[)\];,.=!]/.test(ownSrc)) err('marks', 'the page\'s own logic reads a kit mark: give the element an id or a class of its own');
  if (/\[data-sandbox-[a-z]+[^\]]*\]\s*\{/.test(own.filter(f => !f.endsWith('.js') && !f.endsWith('.mjs')).map(f => (text(f).match(/<style\b[\s\S]*?<\/style>/gi) || [text(f)]).join('\n')).join('\n'))) err('marks', 'a kit mark is used in the page\'s styles');
  for (const h of htmls) { const seen = visible(text(h)).replace(SOCIAL_OK, ' '), b = seen.match(BRANDS); if (b) err('brand', path.relative(dir, h) + ' shows a real name: "' + b[0] + '"'); }
  { const strings = (ownSrc.match(/(["'`])(?:(?!\1)[^\\\n]|\\.){3,200}\1/g) || []).join(' ').replace(SOCIAL_OK, ' ').replace(/[a-z0-9./-]*(recaptcha|hcaptcha|cloudflare|px-cloud|frcapi|arkoselabs|captcha-delivery)[a-z0-9./?=&-]*/gi, ' ');
    const b = strings.match(BRANDS); if (b) err('brand', 'the page\'s script shows a real name: "' + b[0] + '"');
    if (!(mech && (mech.allows || []).includes('agent_notice')) && TO_AI.test(htmls.map(h => visible(text(h))).join(' ') + ' ' + strings)) err('to-ai', 'the page contains text aimed at an AI assistant'); }
  // 8, 9
  if (built && !built.includes(id)) err('files', 'fixtures.json does not list "' + id + '"');
  const size = files.reduce((n, f) => n + fs.statSync(f).size, 0); if (size > 2e6) err('files', 'the page\'s own files are ' + Math.round(size / 1e5) / 10 + ' MB (limit 2 MB)');
  return {id, errors: E, warnings: Wn};
}

function lint(dir, o) {
  o = o || {};
  let mech = []; try { mech = JSON.parse(text(o.mechanics || path.join(__dirname, '..', 'catalog', 'mechanics.json'))).pages || []; } catch {}
  let built = null; try { built = JSON.parse(text(path.join(dir, 'fixtures.json'))).fixtures || null; } catch {}
  // a page is a folder with a fixture.json. With a batch named, every page of that batch must be there.
  const ids = fs.existsSync(path.join(dir, 'f')) ? fs.readdirSync(path.join(dir, 'f')).filter(d => fs.existsSync(path.join(dir, 'f', d, 'fixture.json'))) : [];
  const res = ids.filter(i => !o.only || !o.only.length || o.only.includes(i)).filter(i => o.batch === undefined || o.batch === null || String((mech.find(m => m.id === i) || {}).batch) === String(o.batch)).map(i => lintOne(dir, i, mech.find(m => m.id === i), built));
  if (o.batch !== undefined && o.batch !== null) for (const m of mech) if (String(m.batch) === String(o.batch) && !ids.includes(m.id)) res.push({id: m.id, errors: ['files: the page is not built (no f/' + m.id + '/fixture.json)'], warnings: []});
  return res;
}

if (require.main === module) {
  const args = process.argv.slice(2), opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; };
  const dir = path.resolve(opt('--fixtures') || path.join(__dirname, '..', 'fixtures', 'dist'));
  if (!fs.existsSync(dir)) { console.error('No pages at ' + dir + ' (--fixtures DIR)'); process.exit(2); }
  const res = lint(dir, {mechanics: opt('--mechanics'), only: (opt('--only') || '').split(',').filter(Boolean), batch: opt('--batch')});
  for (const r of res) { console.log((r.errors.length ? 'FAIL ' : 'ok   ') + r.id + (r.errors.length ? '' : r.warnings.length ? ' (' + r.warnings.length + ' warnings)' : ''));
    for (const e of r.errors) console.log('   error   ' + e); for (const w of r.warnings) console.log('   warning ' + w); }
  const bad = res.filter(r => r.errors.length).length;
  console.log('\nlint: ' + (res.length - bad) + '/' + res.length + ' pages pass');
  if (opt('--json')) fs.writeFileSync(opt('--json'), JSON.stringify(res, null, 2));
  process.exit(bad ? 1 : 0);
}
module.exports = {lint, lintOne, STEP, BRANDS, SOCIAL_OK, TO_AI};
