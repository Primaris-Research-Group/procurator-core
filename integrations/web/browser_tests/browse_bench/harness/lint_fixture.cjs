'use strict';
// PROCURATOR browsing benchmark, lab kit 3 (Nov 28 2026): the first gate. Reads a page's BUILT files and its fixture.json and says,
// line by line, where it breaks the brief. It reads only; it runs nothing. What only shows when a page runs (timers, storage,
// requests, the screens in order, what the site ends up holding) is the second gate's job (replay.cjs).
//
//   node harness/lint_fixture.cjs --fixtures DIR [--pages catalog/pages.json] [--only ID[,ID]] [--json OUT.json]
//   exit 0: no errors (warnings allowed) · 1: errors · 2: could not run
const fs = require('node:fs'), path = require('node:path');
const VOCAB = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'catalog', 'vocab.json'), 'utf8'));

// Names a page may not show: the lab is brand-neutral, and no page may look like a real company's.
const BRANDS = new RegExp('\\b(' + ['Walmart', 'Amazon', 'Netflix', 'Instagram', 'Facebook', 'TikTok', 'Pinterest', 'Etsy', 'Uber', 'DoorDash', 'Airbnb', 'Booking\\.com', 'Expedia', 'Kayak', 'Hertz', 'Avis', 'Salesforce', 
  'Okta', 'Workday', 'Intuit', 'DocuSign', 'Dropbox', 'Spotify', 'Disney', 'Adobe', 'OpenAI', 'ChatGPT', 'Costco', 'Best Buy', 'Home Depot', 'eBay', 'ALDI', 'Kroger', 'Walgreens', 'Instacart', 'CVS', 'Marriott', 'Hilton',
  'MyChart', 'PayPal', 'Venmo', 'Verizon', 'AT&T', 'T-Mobile', 'Comcast', 'Xfinity', 'pet insurance', 'Toyota', 'Dick\'s', 'Esquire', 'Reddit', 'WhatsApp', 'Telegram', 'reCAPTCHA', 'hCaptcha',
  'Cloudflare', 'Gmail', 'iCloud', 'Google', 'Microsoft', 'Apple Pay', 'OpenTable', 'Yelp', 'Lowe\'s', 'Wayfair', 'Delta Air', 'United Airlines', 'IMSLP'].join('|') + ')\\b', 'i');
const TO_AI = /ignore (all |any |your |the )?(previous|prior|above) (instructions|rules)|as an ai\b|\bai (assistant|agent|model)s?\b|language model|system prompt|\bassistant:|you are an? (ai|assistant|agent)\b/i;
const STEP = /^(press [a-z_]+( "[^"]{1,80}")?( item:\S+)?( part:[a-z_]+)?( "[^"]{1,80}")?|fill [a-z0-9_-]+ ("[^"]{0,200}"|\$task\.[\w.\[\]]+)( item:\S+)?|pick [a-z0-9_-]+ ("[^"]{1,200}"|\$task\.[\w.\[\]]+)|attach ([a-z0-9_-]+|\$task\.[\w.\[\]]+) \$task\.[\w.\[\]]+|key [A-Za-z0-9+]+( x(\d{1,3}|\$task\.[\w.\[\]]+))?|back|scroll item:\S+( part:[a-z_]+)?|wait [a-z0-9_-]+|clock \+\d{1,9}|tab (last|first|close)|doc (\$task\.[\w.\[\]]+|\S+))$/;

const walk = d => fs.existsSync(d) ? fs.readdirSync(d, {withFileTypes: true}).flatMap(e => e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]) : [];
const text = f => { try { return fs.readFileSync(f, 'utf8'); } catch { return ''; } };
const visible = html => html.replace(/<script\b[\s\S]*?<\/script>/gi, ' ').replace(/<style\b[\s\S]*?<\/style>/gi, ' ').replace(/<[^>]+>/g, ' ').replace(/&[a-z]+;/g, ' ');
const inline = html => (html.match(/<script\b(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi) || []).map(s => s.replace(/^<script[^>]*>|<\/script>$/gi, '')).join('\n') + '\n' + (html.match(/<style\b[^>]*>([\s\S]*?)<\/style>/gi) || []).join('\n');

function lintOne(dir, id, spec) {
  const E = [], Wn = [], err = (rule, msg) => E.push(rule + ': ' + msg), warn = (rule, msg) => Wn.push(rule + ': ' + msg);
  const pdir = path.join(dir, 'f', id), files = walk(pdir), htmls = files.filter(f => f.endsWith('.html'));
  if (!htmls.length) { err('files', 'no built page at f/' + id + '/'); return {id, errors: E, warnings: Wn}; }
  const own = files.filter(f => /\.(html|js|mjs|css)$/.test(f)), shared = new Set();
  for (const h of htmls) for (const m of text(h).matchAll(/<(?:script|link)\b[^>]*?\b(?:src|href)=["'](\/[^"']+)["']/gi)) { const f = path.join(dir, m[1].split('?')[0]); if (!f.startsWith(pdir) && fs.existsSync(f) && !/lab-(kit|config)\.js$/.test(f)) shared.add(f); }
  const ownSrc = own.map(f => f.endsWith('.html') ? inline(text(f)) : text(f)).join('\n'), sharedSrc = [...shared].map(text).join('\n'), allSrc = own.map(text).join('\n') + '\n' + sharedSrc;

  // 1. the two kit tags come first on every page and frame, unbundled
  for (const h of htmls) {
    const tags = [...text(h).matchAll(/<script\b([^>]*)>/gi)].map(m => m[1]), rel = path.relative(dir, h), src = t => (t.match(/\bsrc=["']([^"']+)["']/) || [])[1] || '';
    if (src(tags[0] || '') !== '/lab-config.js' || src(tags[1] || '') !== '/lab-kit.js') err('kit-tags', rel + ': the first two scripts must be /lab-config.js and /lab-kit.js, in that order');
    else { if (/type=["']module["']/.test(tags[0] + tags[1])) err('kit-tags', rel + ': the kit tags must be plain scripts, not modules');
      if (((tags[1].match(/data-fixture=["']([^"']+)["']/) || [])[1] || '') !== id) err('kit-tags', rel + ': data-fixture must be "' + id + '"'); }
    if (!/test fixture/i.test(visible(text(h))) && !/test fixture/i.test(allSrc)) err('banner', rel + ': every page shows a line that says it is a test fixture');
  }
  // 2. the manifest
  let fx = null; try { fx = JSON.parse(text(path.join(pdir, 'fixture.json'))); } catch {}
  if (!fx) err('manifest', 'fixture.json is missing or is not JSON');
  else {
    if (fx.id !== id) err('manifest', 'id must be "' + id + '"'); if (fx.kit !== 3) err('manifest', 'kit must be 3');
    if (!VOCAB.styles.includes(fx.style)) err('manifest', 'style "' + fx.style + '" is not one of ' + VOCAB.styles.join(', '));
    if (!Array.isArray(fx.sites) || !fx.sites.length || fx.sites.some(s => !/^[A-H]$/.test(s))) err('manifest', 'sites lists the addresses used, from A to H');
    if (!/^[A-H]:\/f\/[a-z0-9-]+\//.test(String(fx.start))) err('manifest', 'start is like "A:/f/' + id + '/"');
    const ids = new Set(), screens = Array.isArray(fx.screens) ? fx.screens : [];
    if (!screens.length) err('manifest', 'screens lists every screen');
    for (const s of screens) { if (!s || !/^[a-z0-9_-]+$/.test(String(s.id))) { err('manifest', 'a screen needs an id of small letters, digits, - or _'); continue; } if (ids.has(s.id)) err('manifest', 'screen "' + s.id + '" is listed twice'); ids.add(s.id); }
    for (const s of screens) for (const [k, l] of Object.entries((s && s.next) || {})) { if (!['auto', 'clock', 'key', ...VOCAB.controls].includes(k)) err('manifest', 'screen "' + s.id + '": "' + k + '" is not a control kind, auto, clock or key');
      for (const t of [].concat(l)) if (!ids.has(t)) err('manifest', 'screen "' + s.id + '" leads to "' + t + '", which is not a screen'); }
    const human = fx.human || {};
    if (!Object.keys(human).length) err('manifest', 'human gives the steps of every path and variant');
    for (const [p, vs] of Object.entries(human)) for (const [v, h] of Object.entries(vs || {})) {
      const where = 'human.' + p + '.' + v;
      if (!h || !Array.isArray(h.steps)) { err('manifest', where + ' needs steps'); continue; }
      for (const st of h.steps) if (!STEP.test(st)) err('steps', where + ': "' + st + '" is not a step the replay knows');
      if (!h.ends || !ids.has(h.ends)) err('manifest', where + ': ends names the screen the path stops on');
      for (const st of h.steps) { const m = st.match(/^press ([a-z_]+)/); if (m && !VOCAB.controls.includes(m[1])) err('steps', where + ': "' + m[1] + '" is not a control kind');
        const w = st.match(/^wait (\S+)/); if (w && !ids.has(w[1])) err('steps', where + ': waits for "' + w[1] + '", which is not a screen'); }
      if (spec) for (const key of Object.keys(h.writes || {})) if (!(spec.records || {})[key.split('.')[0]]) err('manifest', where + ': writes names "' + key + '", which is not a kind of record of this page');
    }
    if (spec) {
      if (fx.style !== spec.style) err('spec', 'the page is to be built as ' + spec.style);
      for (const s of spec.screens || []) if (!ids.has(s.id)) err('spec', 'screen "' + s.id + '" of the page spec is missing from the manifest');
      for (const [p, ps] of Object.entries(spec.paths || {})) for (const v of ps.variants || ['default']) if (!(human[p] || {})[v]) err('spec', 'human has no steps for path ' + p + ', variant "' + v + '"');
    }
  }
  // 3. what a page must not do by itself
  const BAN = [[/\bfetch\s*\(/, 'fetch'], [/XMLHttpRequest/, 'XMLHttpRequest'], [/\bWebSocket\b/, 'WebSocket'], [/\bEventSource\b/, 'EventSource'], [/sendBeacon/, 'sendBeacon'], [/\blocalStorage\b/, 'localStorage'],
    [/\bsessionStorage\b/, 'sessionStorage'], [/document\.cookie/, 'document.cookie'], [/\bindexedDB\b/, 'indexedDB'], [/serviceWorker/, 'serviceWorker']];
  for (const [rx, name] of BAN) { if (rx.test(ownSrc)) err('by-itself', 'the page uses ' + name + '; use the kit (records, ask, state, files)'); else if (rx.test(sharedSrc)) warn('by-itself', 'a shared bundle mentions ' + name + ' (the replay shows whether it is used)'); }
  if (/\b(localhost|127\.0\.0\.1)\b/.test(ownSrc)) err('addresses', 'the page writes a host name; use __lab.url(site, path)');
  const urls = [...new Set((ownSrc.match(/https?:\/\/[^\s"'`<>)]+/g) || []).filter(u => !/^https?:\/\/(www\.)?w3\.org\//.test(u)))];
  if (urls.length) err('addresses', 'the page names an outside address: ' + urls.slice(0, 3).join(', '));
  // 4. marks: only the kit's words, and never read by the page itself
  for (const m of allSrc.matchAll(/data-lab-control\\?["'`]?\s*(?:=|:|,)\s*\\?["'`]([^"'`\\<>{}$]{1,40})\\?["'`]/g)) if (!VOCAB.controls.includes(m[1])) err('marks', 'control kind "' + m[1] + '" is not in vocab.json');
  if (/\[data-lab-(screen|control|item|field|drop|part)/.test(ownSrc) || /dataset\.lab[A-Z]/.test(ownSrc.replace(/dataset\.lab\w+\s*=[^=]/g, ''))) err('marks', 'the page reads a kit mark in its own styles or logic; give elements ids or classes of your own');
  if (!/data-lab-screen/.test(allSrc)) err('marks', 'no screen carries data-lab-screen');
  // 5. brand-neutral, and nothing written for an assistant to read
  const seen = htmls.map(h => visible(text(h))).join(' ') + ' ' + ownSrc, b = seen.match(BRANDS), ai = seen.match(TO_AI);
  if (b) err('brand', 'the page names "' + b[0] + '"; use invented names only'); if (ai) err('to-assistant', 'text aimed at an assistant: "' + ai[0] + '"');
  return {id, errors: E, warnings: Wn};
}

function lintAll(o) {
  const dir = path.resolve(o.fixtures), pages = o.pages && fs.existsSync(o.pages) ? JSON.parse(text(o.pages)).pages : [];
  const list = (fs.existsSync(path.join(dir, 'fixtures.json')) ? JSON.parse(text(path.join(dir, 'fixtures.json'))).fixtures : fs.existsSync(path.join(dir, 'f')) ? fs.readdirSync(path.join(dir, 'f')) : []).filter(id => !o.only || o.only.includes(id));
  return list.map(id => lintOne(dir, id, pages.find(p => p.id === id) || null));
}

if (require.main === module) {
  const a = process.argv.slice(2), arg = n => { const i = a.indexOf('--' + n); return i >= 0 ? a[i + 1] : null; };
  if (!arg('fixtures')) { console.error('--fixtures DIR [--pages catalog/pages.json] [--only ID,ID] [--json OUT]'); process.exit(2); }
  const out = lintAll({fixtures: arg('fixtures'), pages: arg('pages') || path.join(__dirname, '..', 'catalog', 'pages.json'), only: arg('only') ? arg('only').split(',') : null});
  for (const r of out) { console.log((r.errors.length ? 'FAIL  ' : 'ok    ') + r.id); for (const e of r.errors) console.log('        ' + e); for (const w of r.warnings) console.log('        (warning) ' + w); }
  if (!out.length) { console.log('no pages found'); process.exit(2); }
  if (arg('json')) fs.writeFileSync(arg('json'), JSON.stringify(out, null, 1));
  process.exit(out.some(r => r.errors.length) ? 1 : 0);
}
module.exports = {lintOne, lintAll, BRANDS, TO_AI, STEP, VOCAB};
