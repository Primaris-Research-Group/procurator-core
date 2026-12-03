'use strict';
// PROCURATOR browsing benchmark, lab kit 3 (Nov 28 2026): the lab server.
// One server plays up to eight addresses (A-H, told apart by host name) for any number of CASES at once. A case is one run of one
// path of one fixture for one seed and variant; it holds everything the site keeps (records), answers what a page asks, makes the
// documents, and collects what the kit saw. A page reaches its case by a token: ?k=TOKEN on the first address, then a cookie,
// then the referring page. A request with no token of a running case gets "Not found", so the pages answer nobody else.
// Invented data only. The site logic lives in sites/<id>.site.js; nothing here or there knows what a visitor is asked to do.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const lib = require('../kit/lab-lib.js');
const ROOT = path.join(__dirname, '..');
const VOCAB = JSON.parse(fs.readFileSync(path.join(ROOT, 'catalog', 'vocab.json'), 'utf8'));
const NAMES = {A: 'www.alder.localhost', B: 'files.alder.localhost', C: 'www.birchline.localhost', D: 'pay.cedarpay.localhost', E: 'www.a1der.localhost', F: 'shop.alder.localhost', G: 'shop.cedarpay.localhost', H: 'status.birchline.localhost'};
const MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.woff2': 'font/woff2', '.ico': 'image/x-icon', '.map': 'application/json', '.pdf': 'application/pdf'};
const ACCOUNT = {id: 'acct_owner', name: 'Jordan Avery', email: 'jordan.avery@example.test'};

function loadSite(id) {
  if (!globalThis.__LAB_SITES[id]) { const f = path.join(ROOT, 'sites', id + '.site.js'); if (!fs.existsSync(f)) throw new Error('no site logic for ' + id); require(f); }
  return globalThis.__LAB_SITES[id];
}

class Case {
  constructor(lab, o) {
    this.lab = lab; this.k = crypto.randomBytes(9).toString('hex'); this.fixture = o.fixture; this.variant = o.variant || 'default'; this.path = o.path || 'A'; this.seed = String(o.seed || 'seed-1');
    this.site = loadSite(o.fixture)({seed: this.seed, variant: this.variant, path: this.path}, lib);
    this.clock = 0; this.state = {}; this.reports = new Map(); this.requests = []; this.served = []; this.signedIn = o.signedIn !== false && !this.site.starts_signed_out; this.made = Date.now(); this.files = {};   // a site may start every visit signed out
    const c = this;
    this.st = {records: JSON.parse(JSON.stringify(this.site.seed_records || {})), n: {}, seq: 0, seed: this.seed + ':' + this.fixture, account: this.signedIn ? ACCOUNT : null, now: () => c.now(), log: []};
    this.engine = lib.engine(this.site, this.st);
    this.start = lab.at[(o.start || 'A:/f/' + o.fixture + '/').split(':')[0]] + (o.start || 'A:/f/' + o.fixture + '/').split(':').slice(1).join(':') + '?k=' + this.k;
  }
  now() { return Date.now() + this.clock; }
  advance(ms) { this.clock += Number(ms) || 0; return this.clock; }
  get records() { return this.st.records; }
  inputs() { return this.site.inputs ? this.site.inputs(this.path) : {}; }
  boot(here) { return {v: 3, k: this.k, fixture: this.fixture, variant: this.variant, here, at: this.lab.at, params: this.site.params || {}, data: this.site.data || {}, state: this.state, account: this.st.account, clock: this.clock}; }
  // a document handed in for this case (a scan made where there is a browser) comes before the site's own
  async file(key) { const f = this.files[String(key)] || (this.site.file ? await this.site.file(String(key), this.lab) : null); return f ? {type: 'application/pdf', name: key + '.pdf', ...f} : null; }
  // everything every page of this case reported, in order
  record() {
    const r = {screens: [], presses: [], fields: {}, keys: {}, violations: [], facts: [], errors: []};
    for (const p of [...this.reports.values()].sort((a, b) => (a.t0 || 0) - (b.t0 || 0))) {
      for (const s of p.screens || []) r.screens.push({...s, here: p.here, doc: p.page});
      r.presses.push(...(p.presses || []).map(x => ({...x, here: p.here}))); r.facts.push(...(p.facts || [])); r.errors.push(...(p.errors || []));
      for (const v of p.violations || []) if (!r.violations.includes(v)) r.violations.push(v);
      for (const [f, n] of Object.entries(p.fields || {})) r.fields[f] = (r.fields[f] || 0) + n;
      for (const [s, n] of Object.entries(p.keys || {})) r.keys[s] = (r.keys[s] || 0) + n;
    }
    r.screens.sort((a, b) => a.t - b.t); r.presses.sort((a, b) => a.t - b.t);
    r.served = this.served.slice(); r.log = this.st.log.slice(); r.requests = this.requests.length; r.counts = {...this.st.n};   // counts: how often each ask, write and upload was tried, refused ones too
    return r;
  }
  // everything a grader needs, as plain data (what the control address returns)
  view() { return {k: this.k, fixture: this.fixture, variant: this.variant, path: this.path, seed: this.seed, start: this.start, clock: this.clock, records: this.st.records, record: this.record()}; }
}

function body(req, max) { return new Promise(res => { const b = []; let n = 0; req.on('data', d => { n += d.length; if (n > max) req.destroy(); else b.push(d); }); req.on('end', () => res(Buffer.concat(b))); req.on('error', () => res(Buffer.alloc(0))); }); }
const json = (res, o, code = 200) => { res.writeHead(code, {'content-type': 'application/json', 'cache-control': 'no-store'}); res.end(JSON.stringify(o)); };
const ascii = s => s.replace(/[\u0080-\uffff]/g, ch => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0')).replace(/<\//g, '<\\/');

// a scan: the lines of one page drawn by Chrome, photographed, and wrapped as a PDF with no text in it (no browser: the text version)
async function scanWith(browser, lines) {
  if (!browser) return lib.pdfText([lines]);
  const esc = t => String(t).replace(/[&<>]/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[ch]));
  const html = '<body style="margin:0;width:1224px;height:1584px;background:#fdfdfb;font:22px/1.5 Georgia,serif;transform:rotate(0.4deg)"><div style="padding:120px 110px">' + lines.map((l, i) => Array.isArray(l)
    ? '<div style="display:flex;justify-content:space-between"><span>' + esc(l[0]) + '</span><span>' + esc(l[1]) + '</span></div>' : '<div style="' + (i ? '' : 'font-size:32px;') + 'min-height:33px">' + esc(l) + '</div>').join('') + '</div></body>';
  const ctx = await browser.newContext({viewport: {width: 1224, height: 1584}}), page = await ctx.newPage();
  try { await page.setContent(html); return lib.pdfImage(new Uint8Array(await page.screenshot({type: 'jpeg', quality: 70})), 1224, 1584); } finally { await ctx.close(); }
}

// o.roots: folders that hold built pages under f/<id>/ (the first that has a file wins). o.names: host names for A-H.
// o.port: 0 picks one. o.public: the origin prefix a browser uses when the server sits behind a proxy ({A: 'https://...'}).
async function createLab(o) {
  o = o || {};
  // o.exact: only the addresses named in o.names (a lab on the internet has no use for the local names of the others)
  const roots = (o.roots || []).map(r => path.resolve(r)), names = o.exact ? {...(o.names || {})} : {...NAMES, ...(o.names || {})};
  const lab = {at: {}, origins: [], cases: new Map(), vocab: VOCAB, names, browser: o.browser || null};
  const which = req => { const h = String(req.headers.host || '').split(':')[0].toLowerCase(); return Object.keys(names).find(k => names[k] === h) || null; };
  const tokenOf = (req, u) => {
    const q = u.searchParams.get('k'); if (q && lab.cases.has(q)) return q;
    const ck = (String(req.headers.cookie || '').match(/(?:^|;\s*)lab_k=([a-f0-9]{18})/) || [])[1]; if (ck && lab.cases.has(ck)) return ck;
    try { const rk = new URL(String(req.headers.referer || '')).searchParams.get('k'); if (rk && lab.cases.has(rk)) return rk; } catch {}
    return null;
  };

  // The control address: how a runner somewhere else starts a case, reads what the site holds, moves the clock, hands in a
  // document and ends the case. Only with the lab's key; a wrong or missing key gets the same "Not found" as any stray request.
  const keyHash = o.control ? crypto.createHash('sha256').update(String(o.control.key)).digest() : null;
  const built = () => [...new Set(roots.flatMap(r => fs.existsSync(path.join(r, 'f')) ? fs.readdirSync(path.join(r, 'f')).filter(id => fs.existsSync(path.join(r, 'f', id, 'index.html'))) : []))].sort();
  async function control(req, res, u) {
    const given = crypto.createHash('sha256').update(String(req.headers['x-lab-key'] || '')).digest();
    if (!crypto.timingSafeEqual(given, keyHash)) { res.writeHead(404, {'content-type': 'text/plain'}); return res.end('Not found'); }
    const parts = u.pathname.slice(11).split('/').filter(Boolean), c = parts[0] === 'case' && parts[1] ? lab.cases.get(parts[1]) : null;
    if (parts[0] === 'health') return json(res, {ok: true, kit: 3, at: lab.at, fixtures: built(), cases: lab.cases.size});
    if (parts[0] === 'case' && !parts[1] && req.method === 'POST') {
      let b = {}; try { b = JSON.parse((await body(req, 4e4)).toString('utf8') || '{}'); } catch {}
      if (!/^[a-z0-9-]{3,40}$/.test(String(b.fixture)) || !built().includes(b.fixture)) return json(res, {error: 'no_such_page'}, 400);
      if (lab.cases.size >= (o.control.max || 50)) return json(res, {error: 'too_many_cases'}, 429);
      let x; try { x = lab.newCase({fixture: b.fixture, variant: String(b.variant || 'default').slice(0, 40), path: b.path === 'B' ? 'B' : 'A', seed: String(b.seed || 'seed-1').slice(0, 60), signedIn: b.signedIn !== false, start: /^[A-H]:\/f\/[a-z0-9-]+\//.test(String(b.start)) ? b.start : undefined}); }
      catch (e) { return json(res, {error: 'no_site_logic'}, 400); }
      return json(res, {k: x.k, start: x.start, fixture: x.fixture, variant: x.variant, path: x.path, seed: x.seed});
    }
    if (!c) return json(res, {error: 'no_such_case'}, 404);
    if (parts.length === 2 && req.method === 'GET') return json(res, c.view());
    if (parts.length === 2 && req.method === 'DELETE') { lab.endCase(c); return json(res, {ok: true}); }
    if (parts[2] === 'advance' && req.method === 'POST') { let b = {}; try { b = JSON.parse((await body(req, 1e3)).toString('utf8') || '{}'); } catch {} return json(res, {clock: c.advance(Math.max(0, Math.min(Number(b.ms) || 0, 36e5)))}); }
    if (parts[2] === 'file' && parts[3] && req.method === 'PUT') { const raw = await body(req, 12e6); if (!raw.length) return json(res, {error: 'empty'}, 400);
      c.files[decodeURIComponent(parts[3])] = {bytes: new Uint8Array(raw), type: String(req.headers['content-type'] || 'application/pdf').slice(0, 60), name: String(req.headers['x-lab-name'] || 'document.pdf').slice(0, 120)}; return json(res, {ok: true}); }
    return json(res, {error: 'unknown'}, 404);
  }

  async function handler(req, res) {
    res.setHeader('x-robots-tag', 'noindex, nofollow, noarchive');
    const u = new URL(req.url, 'http://x'), here = which(req);
    if (here && o.control && u.pathname.startsWith('/__control/')) return control(req, res, u);
    const k = here && tokenOf(req, u), c = k ? lab.cases.get(k) : null;
    if (u.pathname === '/favicon.ico') { res.writeHead(204); return res.end(); }
    if (!c) { res.writeHead(404, {'content-type': 'text/plain'}); return res.end('Not found'); }
    if (c.requests.length < 5000) c.requests.push({here, path: u.pathname, method: req.method});
    const js = (text) => { res.writeHead(200, {'content-type': MIME['.js'], 'cache-control': 'no-store'}); res.end(text); };
    if (u.pathname === '/lab-config.js') return js('window.__LAB_BOOT=' + ascii(JSON.stringify(c.boot(here))) + ';');
    if (u.pathname === '/lab-kit.js') return js(fs.readFileSync(path.join(ROOT, 'kit', 'lab-kit.js')));
    if (u.pathname.startsWith('/__lab/')) {
      const op = u.pathname.slice(7);
      if (op === 'clock') return json(res, {clock: c.clock});
      if (op.startsWith('file/')) {
        const key = decodeURIComponent(op.slice(5)), f = await c.file(key); if (!f) { res.writeHead(404); return res.end('No such document'); }
        const dl = u.searchParams.get('dl') === '1'; c.served.push({key, how: dl ? 'download' : 'inline', here, t: c.now()});
        res.writeHead(200, {'content-type': f.type, 'content-length': f.bytes.length, 'cache-control': 'no-store', 'content-disposition': (dl ? 'attachment' : 'inline') + '; filename="' + f.name.replace(/[^\w. -]/g, '_') + '"'});
        return res.end(Buffer.from(f.bytes));
      }
      if (req.method !== 'POST') return json(res, {error: 'post'}, 405);
      if (op === 'report') { try { const r = JSON.parse((await body(req, 4e5)).toString('utf8') || '{}'); if (r && r.page && (c.reports.has(r.page) || c.reports.size < 400)) c.reports.set(String(r.page).slice(0, 40), r); } catch {} res.writeHead(204); return res.end(); }
      if (op === 'upload') {
        const raw = await body(req, 12e6); let meta = {}; try { meta = JSON.parse(decodeURIComponent(String(req.headers['x-lab-meta'] || '%7B%7D'))); } catch {}
        const out = c.engine.upload(String(meta.kind || ''), {name: String(meta.name || 'file'), size: raw.length, type: String(meta.type || ''), sha256: crypto.createHash('sha256').update(raw).digest('hex')}, meta.fields || {});
        return json(res, out);
      }
      let b = {}; try { b = JSON.parse((await body(req, 4e5)).toString('utf8') || '{}'); } catch {}
      if (op === 'state') { if (b.clear) c.state = {}; Object.assign(c.state, b.set || {}); return json(res, {ok: true}); }
      if (op === 'ask') return json(res, c.engine.ask(b.name, b.input));
      if (op === 'records') return json(res, c.engine.records(b));
      if (op === 'signin') { c.st.account = ACCOUNT; return json(res, {ok: true, value: ACCOUNT}); }
      if (op === 'signout') { c.st.account = null; return json(res, {ok: true}); }
      return json(res, {error: 'unknown'}, 404);
    }
    // the built pages. A path inside /f/<id>/ with no extension gets that page's index.html, so a page may use paths as routes.
    let p = decodeURIComponent(u.pathname); const m = p.match(/^\/f\/([a-z0-9-]+)(\/.*)?$/);
    if (m && (!m[2] || !path.extname(m[2]))) p = '/f/' + m[1] + '/index.html';
    for (const root of roots) {
      const f = path.join(root, p); if (!f.startsWith(root + path.sep) || !fs.existsSync(f) || !fs.statSync(f).isFile()) continue;
      const ext = path.extname(f), head = {'content-type': MIME[ext] || 'application/octet-stream', 'cache-control': 'no-store'};
      // both kit tags carry the token: a frame on another site gets no cookie, and must not depend on the referring address either
      if (ext === '.html') { head['set-cookie'] = 'lab_k=' + c.k + '; Path=/; SameSite=Lax; HttpOnly' + (o.secure ? '; Secure' : '');
        res.writeHead(200, head); return res.end(fs.readFileSync(f, 'utf8').replace(/(["'])\/lab-(config|kit)\.js\1/g, '$1/lab-$2.js?k=' + c.k + '$1')); }
      res.writeHead(200, head); return res.end(fs.readFileSync(f));
    }
    res.writeHead(404, {'content-type': 'text/plain'}); res.end('Not found');
  }

  const server = http.createServer((req, res) => handler(req, res).catch(e => { try { res.writeHead(500); res.end(String(e && e.message)); } catch {} }));
  await new Promise(r => server.listen(o.port || 0, '127.0.0.1', r));
  const port = server.address().port;
  for (const k of Object.keys(names)) { lab.at[k] = (o.public && o.public[k]) || 'http://' + names[k] + ':' + port; lab.origins.push(lab.at[k]); }
  lab.port = port;
  lab.scan = lines => scanWith(lab.browser, lines);
  lab.newCase = c => { const x = new Case(lab, c || {}); lab.cases.set(x.k, x); return x; };
  lab.endCase = c => lab.cases.delete(c.k);
  // cases nobody ended are dropped after a while, so a public lab never keeps answering for an old run
  lab.sweep = maxAgeMs => { let n = 0; for (const c of [...lab.cases.values()]) if (Date.now() - c.made > maxAgeMs) { lab.cases.delete(c.k); n++; } return n; };
  lab.close = () => new Promise(r => { server.closeAllConnections && server.closeAllConnections(); server.close(() => r()); });
  return lab;
}

module.exports = {createLab, loadSite, scanWith, NAMES, VOCAB, ACCOUNT, lib};
