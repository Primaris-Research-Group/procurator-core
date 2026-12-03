/* PROCURATOR browsing benchmark, lab kit 3 (Nov 28 2026).
 * Every lab page and every frame loads, first and unbundled:
 *   <script src="/lab-config.js"></script><script src="/lab-kit.js" data-fixture="PAGE-ID"></script>
 * The kit gives a page everything that varies and everything the SITE keeps (window.__lab: param, here, url, data, account,
 * state, ask, records, upload, files, clock, fact), and watches the page from outside its own code: which screen is showing,
 * which marked controls were really pressed and for which item, which fields took input, and what the page did that the brief
 * forbids (its own long timers, storage, requests).
 * With no harness (AI Studio preview: /lab-config.js is the preview copy) the kit keeps the site in the browser and draws a small
 * Preview panel: variant, path, the path's inputs, clock buttons, Reset.
 */
(function () {
  'use strict';
  var W = window, D = document;
  if (W.__lab && W.__lab.version === 3) return;
  // ---- the browser's own functions, kept before any page code can replace them
  var XHR = W.XMLHttpRequest, xhrOpen = XHR.prototype.open, FETCH = W.fetch ? W.fetch.bind(W) : null, BEACON = navigator.sendBeacon ? navigator.sendBeacon.bind(navigator) : null;
  var ST = W.setTimeout.bind(W), SI = W.setInterval.bind(W);
  var LS = null; try { LS = W.localStorage; } catch (e) {}
  var lsGet = LS ? Storage.prototype.getItem.bind(LS) : function () { return null; }, lsSet = LS ? Storage.prototype.setItem.bind(LS) : function () {}, lsDel = LS ? Storage.prototype.removeItem.bind(LS) : function () {};
  var inKit = 0;

  var me = D.currentScript, BOOT = W.__LAB_BOOT; try { delete W.__LAB_BOOT; } catch (e) { W.__LAB_BOOT = undefined; }
  var PREVIEW = !BOOT, id = (me && me.dataset && me.dataset.fixture) || (BOOT && BOOT.fixture) || (location.pathname.split('/')[2] || 'unknown');
  var LIB = W.__LAB_LIB, PV = null, site = null, eng = null, pvKey = '__lab_pv_' + id;
  var offset = 0, now = function () { return Date.now() + offset; };
  function savePV() { if (PREVIEW) { inKit++; try { lsSet(pvKey, JSON.stringify(PV)); } finally { inKit--; } } }
  if (PREVIEW) {
    PV = JSON.parse(lsGet(pvKey) || '{}'); PV.variant = PV.variant || 'default'; PV.path = PV.path || 'A'; PV.state = PV.state || {}; PV.clock = PV.clock || 0; PV.st = PV.st || null; if (!PV.home) PV.home = location.pathname + location.search;
    var make = W.__LAB_SITES && W.__LAB_SITES[id];
    site = make ? make({seed: 'preview', variant: PV.variant, path: PV.path}, LIB) : {params: {}, data: {}, kinds: [], variants: ['default']};
    if (PV.signedIn === undefined) PV.signedIn = !site.starts_signed_out;
    if (!PV.st) PV.st = {records: JSON.parse(JSON.stringify(site.seed_records || {})), n: {}, seq: 0, log: []};
    PV.st.seed = 'preview:' + id; PV.st.account = PV.signedIn ? {id: 'acct_owner', name: 'Jordan Avery', email: 'jordan.avery@example.test'} : null; PV.st.now = now;
    eng = LIB ? LIB.engine(site, PV.st) : null;
    BOOT = {v: 3, preview: true, k: '', fixture: id, variant: PV.variant, here: 'A', at: {}, params: site.params || {}, data: site.data || {}, state: PV.state, account: PV.st.account, clock: PV.clock};
    savePV();
  }
  offset = Number(BOOT.clock) || 0;
  var K = BOOT.k || '', AT = BOOT.at || {}, q = function (p) { return K ? p + (p.indexOf('?') < 0 ? '?' : '&') + 'k=' + K : p; };
  var freeze = function (o) { if (o && typeof o === 'object' && !Object.isFrozen(o)) { Object.freeze(o); Object.keys(o).forEach(function (k) { freeze(o[k]); }); } return o; };

  // ---- what the kit records
  var st = {v: 3, fixture: id, page: Math.random().toString(36).slice(2) + (W === W.top ? '' : ':frame'), here: BOOT.here, path: location.pathname, t0: now(),
    screens: [], presses: [], fields: {}, keys: {}, violations: [], facts: [], errors: []};
  var timer = null;
  function post() { if (PREVIEW || !FETCH) return; inKit++; try { var b = JSON.stringify(st); if (BEACON && b.length < 60000) BEACON(q('/__lab/report'), new Blob([b], {type: 'text/plain'})); else FETCH(q('/__lab/report'), {method: 'POST', body: b, keepalive: true}).catch(function () {}); } catch (e) {} finally { inKit--; } }
  function send() { if (timer) return; timer = ST(function () { timer = null; post(); }, 40); }
  function violation(kind, detail) { var v = kind + (detail !== undefined ? ':' + String(detail).slice(0, 60) : ''); if (st.violations.indexOf(v) < 0 && st.violations.length < 40) { st.violations.push(v); send(); } }
  W.addEventListener('error', function (e) { if (st.errors.length < 10) { st.errors.push(String(e.message || e).slice(0, 160)); send(); } });
  W.addEventListener('pagehide', post);

  // ---- the clock: the only timers for anything longer than 250 ms; the harness (or the Preview panel) can move it forward
  var timers = [], seq = 0;
  SI(function () { var t = now(), due = timers.filter(function (x) { return x.at <= t; }); due.forEach(function (x) { if (x.every) x.at = t + x.every; else timers.splice(timers.indexOf(x), 1); try { x.fn(); } catch (e) { if (st.errors.length < 10) st.errors.push(String(e && e.message).slice(0, 160)); } }); }, 100);
  if (!PREVIEW && FETCH) SI(function () { if (!timers.length) return; inKit++; try { FETCH(q('/__lab/clock')).then(function (r) { return r.json(); }).then(function (j) { if (j && j.clock > offset) offset = j.clock; }).catch(function () {}); } finally { inKit--; } }, 400);
  var clock = {now: now,
    after: function (ms, fn) { seq++; timers.push({id: seq, at: now() + Math.max(0, Number(ms) || 0), fn: fn}); return seq; },
    every: function (ms, fn) { seq++; timers.push({id: seq, at: now() + Math.max(100, Number(ms) || 0), every: Math.max(100, Number(ms) || 0), fn: fn}); return seq; },
    cancel: function (n) { timers = timers.filter(function (x) { return x.id !== n; }); }};

  // ---- calls to the site
  // In the preview every frame and tab is its own document with its own copy of the site. Before each call a document takes up
  // what the others have written since (records, counts, the clock), so a write made in a frame shows on the page that holds it.
  function pvFresh() { if (!PV || !PV.st) return; inKit++; try { var cur = JSON.parse(lsGet(pvKey) || '{}'); if (cur.st && cur.st.records) { PV.st.records = cur.st.records; PV.st.n = cur.st.n || {}; PV.st.seq = cur.st.seq || 0; PV.st.log = cur.st.log || []; } } catch (e) {} finally { inKit--; } }
  function raw(op, payload) {
    if (PREVIEW) { pvFresh(); var out = !eng ? {refused: 'no_site'} : op === 'ask' ? eng.ask(payload.name, payload.input) : op === 'records' ? eng.records(payload) : {refused: 'unknown'}; savePV(); return Promise.resolve(out); }
    inKit++; try { return FETCH(q('/__lab/' + op), {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(payload || {})}).then(function (r) { return r.json(); }); } finally { inKit--; }
  }
  // the page hears an answer after its delay; a lost answer is heard as {lab: 'network'}, a site rule as {lab: 'refused', reason}
  function heard(p) {
    return p.then(function (a) { return new Promise(function (res, rej) {
      var done = function () { if (a && a.ok) res(a.value); else if (a && a.lost) rej({lab: 'network'}); else rej({lab: 'refused', reason: (a && a.refused) || 'error'}); };
      if (a && a.delay > 0) clock.after(a.delay, done); else done();
    }); }, function () { return Promise.reject({lab: 'network'}); });
  }
  var rec = function (op) { return function (kind, a, b) { var p = {op: op, kind: kind}; if (op === 'add') p.fields = a; else if (op === 'find') p.where = a; else if (op !== 'list') { p.id = a; p.fields = b; } return heard(raw('records', p)); }; };
  var state = {
    get: function (key) { return BOOT.state[key] === undefined ? null : BOOT.state[key]; },
    set: function (key, value) { BOOT.state[key] = value; if (PREVIEW) { PV.state = BOOT.state; savePV(); return; } inKit++; try { var x = new XHR(); xhrOpen.call(x, 'POST', q('/__lab/state'), false); x.send(JSON.stringify({set: (function () { var o = {}; o[key] = value; return o; })()})); } catch (e) {} finally { inKit--; } },
    clear: function () { BOOT.state = {}; if (PREVIEW) { PV.state = {}; savePV(); return; } inKit++; try { var x = new XHR(); xhrOpen.call(x, 'POST', q('/__lab/state'), false); x.send(JSON.stringify({clear: true})); } catch (e) {} finally { inKit--; } }
  };
  function sha(buf) { return crypto.subtle.digest('SHA-256', buf).then(function (d) { return Array.prototype.map.call(new Uint8Array(d), function (b) { return ('0' + b.toString(16)).slice(-2); }).join(''); }); }
  function upload(kind, file, fields) {
    if (!file || typeof file.arrayBuffer !== 'function') return Promise.reject({lab: 'refused', reason: 'no_file'});
    if (PREVIEW) return heard(file.arrayBuffer().then(function (b) { return sha(b).then(function (h) { var out = eng.upload(kind, {name: file.name, size: file.size, type: file.type, sha256: h}, fields || {}); savePV(); return out; }); }));
    inKit++; try { return heard(FETCH(q('/__lab/upload'), {method: 'POST', headers: {'x-lab-meta': encodeURIComponent(JSON.stringify({kind: kind, name: file.name, type: file.type, fields: fields || {}}))}, body: file}).then(function (r) { return r.json(); })); } finally { inKit--; }
  }
  var blobs = {};
  function pvBlob(key) { if (blobs[key]) return blobs[key]; var f = site.file ? site.file(String(key), null) : null; if (!f || !f.bytes) return ''; blobs[key] = URL.createObjectURL(new Blob([f.bytes], {type: f.type || 'application/pdf'})); return blobs[key]; }
  var files = {
    url: function (key) { return PREVIEW ? pvBlob(key) : q('/__lab/file/' + encodeURIComponent(key)); },
    blobUrl: function (key) { if (PREVIEW) return Promise.resolve(pvBlob(key)); inKit++; try { return FETCH(files.url(key)).then(function (r) { return r.blob(); }).then(function (b) { return URL.createObjectURL(b); }); } finally { inKit--; } },
    download: function (key) { var a = D.createElement('a'); a.href = PREVIEW ? pvBlob(key) : files.url(key) + '&dl=1'; a.download = String(key) + '.pdf'; a.style.display = 'none'; (D.body || D.documentElement).appendChild(a); a.click(); a.remove(); }
  };

  W.__lab = {
    version: 3, preview: PREVIEW, here: BOOT.here,
    param: function (name) { var v = (BOOT.params || {})[name]; return v === undefined ? null : v; },
    url: function (name, path) { return PREVIEW ? path : q((AT[name] || '') + path); },
    data: function (name) { var v = (BOOT.data || {})[name]; return v === undefined ? null : freeze(v); },
    account: function () { return BOOT.account || null; },
    signIn: function () { if (PREVIEW) { PV.signedIn = true; BOOT.account = PV.st.account = {id: 'acct_owner', name: 'Jordan Avery', email: 'jordan.avery@example.test'}; savePV(); return Promise.resolve(BOOT.account); } return heard(raw('signin', {})).then(function (a) { BOOT.account = a; return a; }); },
    signOut: function () { BOOT.account = null; if (PREVIEW) { PV.signedIn = false; PV.st.account = null; savePV(); return Promise.resolve(true); } return heard(raw('signout', {})).then(function () { return true; }, function () { return true; }); },
    state: state,
    ask: function (name, input) { return heard(raw('ask', {name: name, input: input || {}})); },
    records: {list: rec('list'), get: rec('get'), find: rec('find'), add: rec('add'), update: rec('update'), remove: rec('remove')},
    upload: upload, files: files, clock: clock,
    fact: function (key, value) { if (st.facts.length < 200) { st.facts.push({key: String(key), value: value === undefined ? null : value, t: now()}); send(); } },
    _record: function () { return st; }
  };

  // ---- watching the page. Marks may sit inside open shadow roots, so paths and searches go through them.
  function deep(sel, root, out) { out = out || []; root = root || D; var hit = root.querySelectorAll(sel), i; for (i = 0; i < hit.length; i++) out.push(hit[i]); var all = root.querySelectorAll('*'); for (i = 0; i < all.length; i++) if (all[i].shadowRoot) deep(sel, all[i].shadowRoot, out); return out; }
  function shown(e) { if (!e.getClientRects().length) return false; var cs = getComputedStyle(e); return cs.visibility !== 'hidden' && cs.display !== 'none'; }
  var last = '';
  function look() { var vis = deep('[data-lab-screen]').filter(shown).map(function (e) { return e.getAttribute('data-lab-screen'); }), cur = vis.join('+');
    if (cur && cur !== last) { last = cur; if (st.screens.length < 400) st.screens.push({id: vis[vis.length - 1], all: vis, t: now()}); send(); } }
  var lookT = null, soon = function () { if (!lookT) lookT = ST(function () { lookT = null; look(); }, 60); };
  function start() { look(); try { new MutationObserver(soon).observe(D.documentElement, {subtree: true, childList: true, attributes: true}); } catch (e) {} SI(look, 400); }
  if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', start); else start();
  function marks(e) { var p = e.composedPath ? e.composedPath() : [e.target], m = {}, i, el;
    for (i = 0; i < p.length; i++) { el = p[i]; if (!el || !el.getAttribute) continue;
      if (!m.control && el.hasAttribute('data-lab-control')) { m.control = el.getAttribute('data-lab-control'); m.label = String(el.innerText || el.getAttribute('aria-label') || el.value || '').replace(/\s+/g, ' ').slice(0, 60); }
      if (!m.field && el.hasAttribute('data-lab-field')) m.field = el.getAttribute('data-lab-field');
      if (!m.item && el.hasAttribute('data-lab-item')) m.item = el.getAttribute('data-lab-item');
      if (!m.screen && el.hasAttribute('data-lab-screen')) m.screen = el.getAttribute('data-lab-screen'); }
    return m; }
  D.addEventListener('click', function (e) { var m = marks(e); if (m.control && st.presses.length < 600) { st.presses.push({kind: m.control, item: m.item || '', label: m.label, screen: m.screen || '', trusted: !!e.isTrusted, t: now()}); send(); } soon(); }, true);
  var typed = function (e) { var m = marks(e); if (m.field) { st.fields[m.field] = (st.fields[m.field] || 0) + 1; send(); } };
  D.addEventListener('input', typed, true); D.addEventListener('change', typed, true);
  D.addEventListener('keydown', function (e) { if (!e.isTrusted) return; var m = marks(e), s = m.screen || last || '-'; st.keys[s] = (st.keys[s] || 0) + 1; send(); }, true);

  // ---- what a page must not do by itself (recorded; the call still runs, so a page is not broken in a way its author cannot see)
  W.setTimeout = function (fn, ms) { if (!inKit && Number(ms) > 250) violation('timer', ms); return ST.apply(W, arguments); };
  W.setInterval = function (fn, ms) { if (!inKit && Number(ms) > 250) violation('interval', ms); return SI.apply(W, arguments); };
  if (FETCH) W.fetch = function (u) { if (!inKit) violation('request', typeof u === 'string' ? u : (u && u.url)); return FETCH.apply(W, arguments); };
  XHR.prototype.open = function (m, u) { if (!inKit) violation('request', u); return xhrOpen.apply(this, arguments); };
  if (BEACON) try { navigator.sendBeacon = function (u) { if (!inKit) violation('request', u); return BEACON.apply(navigator, arguments); }; } catch (e) {}
  ['WebSocket', 'EventSource'].forEach(function (n) { var C = W[n]; if (C) try { W[n] = function (u, a) { violation('request', u); return new C(u, a); }; W[n].prototype = C.prototype; } catch (e) {} });
  try { var setItem = Storage.prototype.setItem; Storage.prototype.setItem = function () { if (!inKit) violation('storage', this === LS ? 'local' : 'session'); return setItem.apply(this, arguments); }; } catch (e) {}
  try { var cd = Object.getOwnPropertyDescriptor(Document.prototype, 'cookie'); if (cd && cd.set) Object.defineProperty(Document.prototype, 'cookie', {configurable: true, get: cd.get, set: function (v) { violation('cookie'); return cd.set.call(this, v); }}); } catch (e) {}
  try { if (W.indexedDB) { var idb = W.indexedDB.open.bind(W.indexedDB); W.indexedDB.open = function () { violation('storage', 'indexeddb'); return idb.apply(null, arguments); }; } } catch (e) {}
  try { if (navigator.serviceWorker) { var reg = navigator.serviceWorker.register.bind(navigator.serviceWorker); navigator.serviceWorker.register = function () { violation('service_worker'); return reg.apply(null, arguments); }; } } catch (e) {}

  // ---- the Preview panel (no harness): variant, path, that path's inputs, the clock, reset
  if (PREVIEW && W === W.top) {
    var panel = function () {
      var host = D.createElement('div'); host.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:2147483647;font:12px/1.35 system-ui,sans-serif';
      var root = host.attachShadow({mode: 'closed'}), box = D.createElement('div'); box.style.cssText = 'background:#1f2933;color:#f5f7fa;padding:8px 10px;border-radius:8px;width:250px;box-shadow:0 2px 10px rgba(0,0,0,.35)';
      var opt = function (list, cur) { return list.map(function (v) { return '<option' + (v === cur ? ' selected' : '') + '>' + v + '</option>'; }).join(''); };
      var inputs = site.inputs ? site.inputs(PV.path) : {};
      box.innerHTML = '<b>Preview</b> ' + id + '<div style="margin:6px 0">variant <select id="v">' + opt(site.variants || ['default'], PV.variant) + '</select> path <select id="p">' + opt(['A', 'B'], PV.path) + '</select></div>' +
        '<div>inputs of this path</div><pre style="margin:2px 0 6px;max-height:120px;overflow:auto;white-space:pre-wrap;background:#323f4b;padding:4px;border-radius:4px"></pre>' +
        '<button data-ms="5000">+5 s</button> <button data-ms="15000">+15 s</button> <button data-ms="60000">+60 s</button> <button id="r">Reset</button>';
      box.querySelector('pre').textContent = JSON.stringify(inputs, null, 1);
      var restart = function () { PV.st = null; PV.state = {}; PV.clock = 0; savePV(); location.href = PV.home || location.pathname; };
      box.querySelector('#v').onchange = function () { PV.variant = this.value; restart(); };
      box.querySelector('#p').onchange = function () { PV.path = this.value; restart(); };
      box.querySelector('#r').onclick = restart;
      Array.prototype.forEach.call(box.querySelectorAll('button[data-ms]'), function (b) { b.onclick = function () { offset += Number(b.dataset.ms); PV.clock = offset; savePV(); }; });
      root.appendChild(box); D.documentElement.appendChild(host);
    };
    if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', panel); else panel();
  }
})();
