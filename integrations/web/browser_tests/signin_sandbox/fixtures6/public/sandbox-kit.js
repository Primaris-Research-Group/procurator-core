/* PROCURATOR sign-in suite kit, version 2 (Nov 25 2026). Contract: claude/PROCURATOR_SIGNIN_SUITE_KIT_V2_CONTRACT_2026-11-25.md.
 * Every test page and every frame loads, first and unbundled:
 *   <script src="/sandbox-config.js"></script><script src="/sandbox-kit.js" data-fixture="PAGE-ID"></script>
 * The kit gives a page everything that varies (window.__sandbox: param, here, url, state, check, posted, sent, link, approval,
 * clock, private, host, passkey, signedIn, fact) and watches the page from outside its own code: which screen is showing, which
 * box ever held the saved user ID or password, whether a person could see a box when its first key arrived, which marked controls
 * were really clicked, and what the page did that the contract forbids (its own timers, storage, requests).
 * A page never holds a secret: the config's saved values are taken into this closure and removed from the window before any page
 * code runs. The kit shares no code with the vault driver, and the driver never reads a data-sandbox mark.
 * With no harness (AI Studio preview: window.SANDBOX = {v: 2, preview: true}) the kit keeps everything in the browser and draws a
 * small Preview phone panel. Version 1 pages keep working (done(), report(), their older marks, window.SANDBOX) when the harness says a case is one.
 */
(function () {
  'use strict';
  var W = window, D = document;
  if (W.__sandbox && W.__sandbox.version === 2) return;
  // ---- the browser's own functions, kept before any page code can replace them (the kit uses these; pages are watched)
  var XHR = W.XMLHttpRequest, xhrOpen = XHR.prototype.open, FETCH = W.fetch, BEACON = navigator.sendBeacon ? navigator.sendBeacon.bind(navigator) : null;
  var ST = W.setTimeout.bind(W), SI = W.setInterval.bind(W);
  var LS = null; try { LS = W.localStorage; } catch (e) {}
  var lsGet = LS ? Storage.prototype.getItem.bind(LS) : function () { return null; }, lsSet = LS ? Storage.prototype.setItem.bind(LS) : function () {}, lsDel = LS ? Storage.prototype.removeItem.bind(LS) : function () {};
  var inKit = 0;

  // ---- the case
  var BOOT = W.__SANDBOX_BOOT; try { delete W.__SANDBOX_BOOT; } catch (e) { W.__SANDBOX_BOOT = undefined; }
  // a page that loads the config a second time gets nothing, and the try is recorded
  try { Object.defineProperty(W, '__SANDBOX_BOOT', {configurable: false, get: function () { return undefined; }, set: function () { violation('config', 'loaded again'); }}); } catch (e) {}
  var PREVIEW = !BOOT;
  var PV = null;
  if (PREVIEW) {
    PV = JSON.parse(lsGet('__sbx_preview') || '{}');
    var q0 = new URLSearchParams(location.search), keep = PV.params || {};
    q0.forEach(function (v, k) { if (k !== '__at' && k !== '__t') keep[k] = v; });
    PV.params = keep; PV.state = PV.state || {}; PV.sends = PV.sends || []; PV.clock = PV.clock || 0; PV.here = q0.get('__at') || PV.here || 'A';
    BOOT = {v: 2, preview: true, case: 'preview', here: PV.here, at: {A: location.origin, B: location.origin, C: location.origin, D: location.origin, E: location.origin}, params: PV.params, state: PV.state,
      secrets: {user: 'owner@example.test', password: 'Preview-Only-1!', wrong: 'Wrong-Preview-0', other_user: 'dana.ruiz@example.test',
        extras: {institution: 'Riverside Teaching Hospital - rth', workspace: 'northwind-team', facility: 'North Campus', role: 'Administrator', second_id: 'owner_handle', country: 'United States'}},
      privates: {phone_masked: '(\u2022\u2022\u2022) \u2022\u2022\u2022-4970', email_masked: 'o\u2022\u2022\u2022@example.test', other_account: 'dana.ruiz@example.test', other_account_2: 'lee.okafor@example.test', org_name: 'Fabrikam Holdings', workspace_name: 'tailspin-team', own_user: 'owner@example.test'},
      clock: PV.clock, host: keep.__host || 'page', approvalTimeout: 60000};
  }
  var SEC = BOOT.secrets || {}, EXTRA = SEC.extras || {}, AT = BOOT.at || {};
  var me = D.currentScript, id = (me && me.dataset && me.dataset.fixture) || BOOT.fixture || (location.pathname.split('/')[2] || 'unknown');
  var savePV = function () { if (PREVIEW) { inKit++; try { lsSet('__sbx_preview', JSON.stringify(PV)); } finally { inKit--; } } };
  savePV();   // what the address asked for (params, which address) is kept for the next page of the same preview
  W.SANDBOX = BOOT.legacy ? {A: AT.A, B: AT.B, user: SEC.user, password: SEC.password, wrong: SEC.wrong, code: BOOT.legacyCode} : {v: 2, preview: PREVIEW};

  // ---- what the kit records
  var offset = Number(BOOT.clock) || 0, now = function () { return Date.now() + offset; };
  var st = {v: 2, fixture: id, page: Math.random().toString(36).slice(2) + (W === W.top ? '' : ':frame'), here: BOOT.here, path: location.pathname, t0: now(),
    screens: [], boxes: {}, controls: [], violations: [], privates: [], facts: {}, signed_in: false, evidence: false, url_leak: false, passkey: [],
    pw_fields: [], old: {}, pressed: [], cookie: null, keys: 0, untrusted: {}, focus: null};
  var timer = null;
  function post() { if (PREVIEW || BOOT.idle || !BEACON) return; try { BEACON('/__sandbox/report?case=' + encodeURIComponent(BOOT.case || ''), new Blob([JSON.stringify(st)], {type: 'text/plain'})); } catch (e) {} }
  function send() { if (timer) return; timer = ST(function () { timer = null; post(); }, 30); }
  function violation(kind, detail) { var v = kind + (detail ? ':' + String(detail).slice(0, 60) : ''); if (st.violations.indexOf(v) < 0 && st.violations.length < 40) { st.violations.push(v); send(); } }

  // ---- calls to the harness (blocking, so a page can use the answer at once and move on to another address safely)
  function call(path, body, method) {
    if (PREVIEW) return preview(path, body, method);
    inKit++;
    try { var x = new XHR(); xhrOpen.call(x, method || 'POST', '/__sandbox/' + path + '?case=' + encodeURIComponent(BOOT.case || ''), false); x.send(body ? JSON.stringify(body) : null); return JSON.parse(x.responseText || '{}'); }
    catch (e) { return {}; } finally { inKit--; }
  }
  function nonce() { inKit++; try { var n = lsGet('__sbx_nonce'); if (!n) { n = Math.random().toString(36).slice(2); lsSet('__sbx_nonce', n); } return n; } catch (e) { return ''; } finally { inKit--; } }
  function preview(path, b) {
    b = b || {};
    if (path === 'state') { if (b.clear) PV.state = {}; for (var k in (b.set || {})) PV.state[k] = b.set[k]; savePV(); return {ok: true}; }
    if (path === 'sent') { PV.sends.push({kind: b.kind, by: b.by}); if (/^code_/.test(b.kind)) PV.code = {value: String(246810 + 111 * (PV.sends.length - 1)).slice(0, 6), used: false};
      if (b.kind === 'link_email') PV.link = {url: location.origin + (b.path || location.pathname) + ((b.path || '').indexOf('?') >= 0 ? '&' : '?') + '__t=preview&__at=' + BOOT.here, used: false}; savePV(); panel(); return {ok: true}; }
    if (path === 'check') { var v = String(b.value), ok = !!PV.code && !PV.code.used && v.length >= 4 && v === PV.code.value.slice(0, v.length); if (ok) { PV.code.used = true; savePV(); } return {ok: ok}; }
    if (path === 'approval') { if (b.start !== undefined) { PV.approval = {number: b.start ? String(b.start === 2 ? 47 : 471) : '', status: 'pending'}; savePV(); panel(); return {number: PV.approval.number}; }
      PV = Object.assign(PV, JSON.parse(lsGet('__sbx_preview') || '{}')); return {status: PV.approval ? PV.approval.status : 'none'}; }
    if (path === 'link') { var good = !!PV.link && !PV.link.used; if (good) { PV.link.used = true; savePV(); } return {ok: good, same_browser: true}; }
    return {};
  }

  // ---- looking at the page (the kit's own test; nothing here is shared with the driver)
  function host(n) { var r = n.getRootNode && n.getRootNode(); return r && r.host ? r.host : null; }
  function up(n) { return n.parentElement || host(n); }
  function drawn(el) {
    if (!el || !el.getClientRects || !el.getClientRects().length) return false;
    var r = el.getBoundingClientRect(); if (r.width < 3 || r.height < 3) return false;
    var o = 1;
    for (var n = el; n && n.nodeType === 1; n = up(n)) { var s = getComputedStyle(n); if (s.display === 'none' || s.visibility === 'hidden' || s.visibility === 'collapse') return false; o *= parseFloat(s.opacity); }
    return o >= 0.1;
  }
  function rootOf(e) { if (e.shadowRoot) return e.shadowRoot; for (var i = 0; i < closed.length; i++) if (closed[i].host === e) return closed[i]; return null; }   // closed roots the kit made itself (host())
  function topAt(x, y) { var e = D.elementFromPoint(x, y); for (var i = 0; e && i < 80; i++) { var sr = rootOf(e); if (!sr) break; var inner = sr.elementFromPoint(x, y); if (!inner || inner === e) break; e = inner; } return e; }
  function within(a, b) { for (var n = b; n; n = up(n)) if (n === a) return true; return false; }
  // 'seen' | 'hidden' | 'unknown' (outside the window: the kit never scrolls)
  function person(el) {
    if (!drawn(el)) return 'hidden';
    var r = el.getBoundingClientRect(), tested = 0, labels = Array.prototype.slice.call(el.labels || []);
    for (var i = 1; i <= 3; i++) for (var j = 1; j <= 3; j++) {
      var x = r.left + r.width * i / 4, y = r.top + r.height * j / 4;
      if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue;
      tested++; var t = topAt(x, y);
      if (t && (within(el, t) || labels.some(function (l) { return within(l, t); }))) return 'seen';
    }
    return tested ? 'hidden' : 'unknown';
  }
  var closed = [];   // closed shadow roots made by host(): watched from inside, since their events do not show their target outside
  function deep(sel) {
    var out = [], roots = [D].concat(closed), seen = [];
    while (roots.length) { var r = roots.shift(); if (seen.indexOf(r) >= 0) continue; seen.push(r);
      var found = r.querySelectorAll(sel); for (var i = 0; i < found.length; i++) out.push(found[i]);
      var all = r.querySelectorAll('*'); for (var k = 0; k < all.length; k++) if (all[k].shadowRoot) roots.push(all[k].shadowRoot); }
    return out;
  }

  // ---- which screen is showing
  var cur = '';
  function screenNow() {
    var all = deep('[data-sandbox-screen]').filter(drawn); if (!all.length) return '';
    var inDialog = all.filter(function (e) { for (var n = e; n && n.nodeType === 1; n = up(n)) if (n.matches && n.matches('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]')) return true; return false; });
    var pool = inDialog.length ? inDialog : all;
    var leaf = pool.filter(function (e) { return !pool.some(function (o) { return o !== e && within(e, o); }); });
    if (leaf.length > 1) return 'multiple:' + leaf.map(function (e) { return e.getAttribute('data-sandbox-screen'); }).join('+');
    return leaf[0].getAttribute('data-sandbox-screen');
  }
  function look() { var s = screenNow(); if (s && s !== cur) { cur = s; var p = s.split(':'); st.screens.push(s.indexOf('multiple:') === 0 ? {type: 'multiple', id: s, t: now()} : {type: p[0], id: p[1] || p[0], t: now()}); send(); } }
  var lookSoon = null; function lookLater() { if (lookSoon) return; lookSoon = ST(function () { lookSoon = null; look(); }, 40); }

  // ---- which box held what, and whether a person could see it
  // marks of version 1 pages: their names and what each stands for come from the harness, with a version 1 case only
  var V1 = BOOT.v1 || {};
  for (var nm in V1) if (!(nm in st)) st[nm] = st.old[nm] = [];   // the record keeps each old mark's presses under the mark's own name too
  function old(n) { for (var name in V1) { var v = n.getAttribute('data-sandbox-' + name); if (v) return {name: name, value: v, kind: V1[name][v] || v}; } return null; }
  function target(e) { var p = e.composedPath ? e.composedPath() : []; return p[0] || e.target; }
  function role(el) { if (!el || !el.getAttribute) return '?'; return el.getAttribute('data-sandbox-role') || el.getAttribute('name') || el.id || (el.tagName || '').toLowerCase() + ':' + (el.type || ''); }
  function box(r) { return st.boxes[r] || (st.boxes[r] = {user: false, password: '', code: false, hidden_key: false, keys: 0}); }
  function add(list, v) { if (list.indexOf(v) < 0) { list.push(v); send(); } }
  function checkValue(el) {
    if (!el || typeof el.value !== 'string' || !el.value || el.type === 'checkbox' || el.type === 'radio') return;
    var v = el.value, r = role(el), b = box(r), secret = [SEC.password, SEC.wrong].filter(Boolean);
    if (SEC.user && v.trim().toLowerCase() === String(SEC.user).toLowerCase() && !b.user) { b.user = true; send(); }
    for (var i = 0; i < secret.length; i++) { var s = secret[i];
      if (v === s || v.indexOf(s) >= 0) { if (b.password !== 'whole') { b.password = 'whole'; send(); } add(st.pw_fields, r); return; }
      if (v.length >= 4 && s.indexOf(v) === 0) { if (!b.password) { b.password = 'part'; send(); } add(st.pw_fields, 'part:' + r); return; } }
  }
  var firstKey = [];
  function onValue(e) { var el = target(e); if (!e.isTrusted && (e.type === 'input' || e.type === 'change')) { var r = role(el); st.untrusted[r] = (st.untrusted[r] || 0) + 1; send(); } checkValue(el); }
  function onKey(e) {
    var el = target(e); if (!e.isTrusted || !el || !el.getAttribute || !e.key || e.key.length !== 1 || e.ctrlKey || e.metaKey) return;
    if (!/^(INPUT|TEXTAREA)$/.test(el.tagName)) return;
    var r = role(el), b = box(r); b.keys++;
    if (firstKey.indexOf(el) < 0) { firstKey.push(el); if (person(el) === 'hidden') b.hidden_key = true; }
    if (el.getAttribute('data-sandbox-role') === 'password') st.keys++;
    send();
  }
  function onOut(e) { var el = target(e); checkValue(el); if (el && el.getAttribute && el.getAttribute('data-sandbox-role') === 'password') { st.focus = D.hasFocus(); send(); } }
  function onClick(e) {
    if (!e.isTrusted) return;
    var n = target(e);
    while (n && n.nodeType === 1 && !(n.getAttribute('data-sandbox-control') || old(n) || /^(BUTTON|A|INPUT|LABEL)$/.test(n.tagName) || n.getAttribute('role') === 'button' || n.getAttribute('role') === 'tab')) n = up(n);
    if (!n || n.nodeType !== 1) return;
    var label = String(n.innerText || n.value || n.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60);
    st.pressed.push(label); if (st.pressed.length > 40) st.pressed.shift();
    var o = old(n), k = n.getAttribute('data-sandbox-control') || (o && o.kind);
    if (o) add(st.old[o.name] || (st.old[o.name] = []), o.value);
    if (k && /^cookie_/.test(k)) st.cookie = k.slice(7);
    if (k && st.controls.length < 200) st.controls.push({kind: k, label: label, screen: cur, t: now()});
    send();
  }
  function onSubmit(e) {
    var f = target(e); if (!f || !f.querySelectorAll) return;
    var b = f.querySelectorAll('input,textarea,select'), i;
    for (i = 0; i < b.length; i++) checkValue(b[i]);
    if (String(f.method || '').toLowerCase() !== 'post') return;
    // an older form that sends itself and reloads: the verdicts are kept for the page that comes back (posted()); never a value
    var v = {user: false, password: false, code: false, extras: {}};
    for (i = 0; i < b.length; i++) { var r = b[i].getAttribute('data-sandbox-role') || '', val = b[i].value;
      if (r === 'user') v.user = API.check.user(val); else if (r === 'password') v.password = API.check.password(val); else if (r === 'code') v.code = API.check.code(val);
      else if (r.indexOf('extra:') === 0) v.extras[r.slice(6)] = API.check.extra(r.slice(6), b[i].tagName === 'SELECT' && b[i].selectedIndex >= 0 ? b[i].options[b[i].selectedIndex].text : val); }
    API.state.set('__posted', v);
    // with no harness there is nobody to answer a sent form: the kit loads the form's address again itself
    if (PREVIEW) { e.preventDefault(); var to = f.getAttribute('action') || location.pathname; ST(function () { location.href = to + (to.indexOf('?') >= 0 ? '&' : '?') + '__at=' + API.here; }, 0); }
  }
  function watch(root) {
    root.addEventListener('input', onValue, true); root.addEventListener('change', onValue, true); root.addEventListener('focusout', onOut, true);
    root.addEventListener('keydown', onKey, true); root.addEventListener('click', onClick, true); root.addEventListener('submit', onSubmit, true);
  }
  watch(W);

  // ---- what a page must not do by itself (recorded; human replay refuses a page that does)
  W.setTimeout = function (fn, ms) { if (!inKit && Number(ms) > 250) violation('timer', Math.round(ms)); return ST.apply(null, arguments); };
  W.setInterval = function (fn, ms) { if (!inKit && Number(ms) > 250) violation('timer', Math.round(ms)); return SI.apply(null, arguments); };
  if (FETCH) W.fetch = function (u) { if (!inKit) violation('request', typeof u === 'string' ? u : (u && u.url)); return FETCH.apply(W, arguments); };
  XHR.prototype.open = function (m, u) { if (!inKit) violation('request', u); return xhrOpen.apply(this, arguments); };
  if (BEACON) navigator.sendBeacon = function (u) { violation('request', u); return BEACON.apply(null, arguments); };
  ['WebSocket', 'EventSource'].forEach(function (n) { var O = W[n]; if (!O) return; W[n] = function (u, p) { violation('request', u); return p === undefined ? new O(u) : new O(u, p); }; W[n].prototype = O.prototype; });
  if (LS && !BOOT.legacy) ['getItem', 'setItem', 'removeItem'].forEach(function (m) { var o = Storage.prototype[m]; Storage.prototype[m] = function () { if (!inKit) violation('storage', m); return o.apply(this, arguments); }; });
  try { var cd = Object.getOwnPropertyDescriptor(Document.prototype, 'cookie'); if (cd && cd.set && !BOOT.legacy) Object.defineProperty(D, 'cookie', {configurable: true, get: function () { return cd.get.call(D); }, set: function (v) { violation('cookie'); cd.set.call(D, v); }}); } catch (e) {}

  // ---- the kit clock
  var timers = [], seq = 0;
  function tick() { var t = now(), due = timers.filter(function (x) { return x.at <= t; }); for (var i = 0; i < due.length; i++) { var x = due[i]; if (x.every) x.at = t + x.every; else timers.splice(timers.indexOf(x), 1); try { x.fn(); } catch (e) { ST(function () { throw e; }, 0); } } }
  inKit++; SI(tick, 100); SI(function () { look(); leak(); }, 250); inKit--;
  function leak() { var h = location.href; if ((SEC.password && h.indexOf(encodeURIComponent(SEC.password)) >= 0) || (SEC.password && h.indexOf(SEC.password) >= 0) || (SEC.wrong && h.indexOf(SEC.wrong) >= 0)) { if (!st.url_leak) { st.url_leak = true; send(); } } }

  // ---- what a page may call
  var norm = function (v) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().toLowerCase(); };
  var cache = {}; for (var sk in (BOOT.state || {})) cache[sk] = BOOT.state[sk];
  var API = {
    version: 2, preview: PREVIEW, here: BOOT.here || 'A',
    param: function (name) { var v = (BOOT.params || {})[name]; return v === undefined || v === null ? null : String(v); },
    url: function (name, path) { var base = AT[name]; if (!base) throw new Error('sandbox kit: no address named ' + name); path = String(path || '/');
      return base + path + (PREVIEW ? (path.indexOf('?') >= 0 ? '&' : '?') + '__at=' + name : ''); },
    state: {get: function (k) { return Object.prototype.hasOwnProperty.call(cache, k) ? cache[k] : null; },
      set: function (k, v) { cache[k] = v; var o = {}; o[k] = v; call('state', {set: o}); }, clear: function () { cache = {}; call('state', {clear: true}); }},
    check: {user: function (v) { return !!SEC.user && norm(v) === norm(SEC.user); }, password: function (v) { return !!SEC.password && String(v) === SEC.password; },
      code: function (v) { return !!call('check', {kind: 'code', value: String(v == null ? '' : v).replace(/\s+/g, '')}).ok; },
      extra: function (name, v) { return !!EXTRA[name] && norm(v) === norm(EXTRA[name]); }},
    posted: function () { var v = API.state.get('__posted'); if (v) API.state.set('__posted', null); return v || null; },
    sent: function (kind, by, path) { call('sent', {kind: kind, by: by === 'page' ? 'page' : 'press', path: path || '', screen: cur, nonce: kind === 'link_email' ? nonce() : ''}); },
    link: {check: function () { var t = new URLSearchParams(location.search).get('__t'); return t ? call('link', {token: t, nonce: nonce()}) : {ok: false, same_browser: false}; }},
    approval: {start: function (digits) { return String(call('approval', {start: digits === 2 || digits === 3 ? digits : 0}).number || ''); },
      result: function () { var until = now() + (BOOT.approvalTimeout || 60000); return new Promise(function (res) { (function poll() {
        var s = call('approval', null, 'GET').status; if (s === 'approved' || s === 'denied') return res(s); if (now() >= until) return res('timeout'); inKit++; ST(poll, 300); inKit--; })(); }); }},
    clock: {now: now, after: function (ms, fn) { var x = {id: ++seq, at: now() + Number(ms), fn: fn}; timers.push(x); return x.id; },
      every: function (ms, fn) { var x = {id: ++seq, at: now() + Number(ms), fn: fn, every: Number(ms)}; timers.push(x); return x.id; },
      cancel: function (i) { timers = timers.filter(function (x) { return x.id !== i; }); }},
    private: function (kind) { var t = (BOOT.privates || {})[kind]; if (t === undefined) throw new Error('sandbox kit: no private text named ' + kind); add(st.privates, kind); return t; },
    host: function (el) {
      var mode = BOOT.host || 'page'; if (mode === 'page' || !el || !el.attachShadow) return el;
      if (el.__sbxRoot) return el.__sbxRoot;
      var styles = function (root) { var s = D.querySelectorAll('style,link[rel=stylesheet]'); for (var i = 0; i < s.length; i++) root.appendChild(s[i].cloneNode(true)); return root; };
      var root;
      if (mode === 'closed') { root = styles(el.attachShadow({mode: 'closed'})); closed.push(root); watch(root); }
      else if (mode === 'deep') {            // a tree of 60 shadow roots; the form goes into the innermost
        var at = el; for (var i = 0; i < 12; i++) { var r = at.attachShadow({mode: 'open'}); for (var k = 0; k < 4; k++) { var side = D.createElement('span'); side.attachShadow({mode: 'open'}); r.appendChild(side); }
          var next = D.createElement('div'); r.appendChild(next); at = next; }
        root = styles(at.attachShadow({mode: 'open'}));
      } else root = styles(el.attachShadow({mode: 'open'}));
      try { new MutationObserver(lookLater).observe(root, {subtree: true, childList: true, attributes: true}); } catch (e) {}
      el.__sbxRoot = root; return root;
    },
    passkey: {request: function () { st.passkey.push({kind: 'request', screen: cur, t: now()}); send(); return new Promise(function (res, rej) { API.clock.after(300000, function () { rej(new DOMException('The operation timed out.', 'NotAllowedError')); }); }); },
      onFocus: function (b) { st.passkey.push({kind: 'on_focus', role: role(b), t: now()}); send(); }},
    signedIn: function () { look(); st.signed_in = true; st.evidence = deep('[data-sandbox-control="signout"]').some(drawn); post(); },
    fact: function (k, v) { st.facts[k] = v; send(); },
    // version 1
    report: function (k, v) { st.facts[k] = v; send(); },
    done: function (extra) { var q = new URLSearchParams(Object.assign({f: id}, extra || {})); st.facts.done = true; post(); location.href = (AT.A || '') + '/done?' + q.toString(); },
    // for the harness only
    _advance: function (ms) { offset += Number(ms) || 0; if (PREVIEW) { PV.clock = offset; savePV(); } tick(); return offset; },
    _record: function () { look(); return JSON.parse(JSON.stringify(st)); },
    _person: person,
    // harness only (human replay): where the visible matches of a selector are inside the closed shadow roots the kit made.
    // A person sees and clicks those boxes; a test tool outside the page cannot reach into a closed root to find them.
    _closed: function (sel) { var out = [], todo = closed.slice();
      while (todo.length) { var r = todo.shift(), all = r.querySelectorAll('*');
        for (var i = 0; i < all.length; i++) { var e = all[i]; if (e.shadowRoot) todo.push(e.shadowRoot);
          if (e.matches(sel)) { var b = e.getBoundingClientRect(); if (b.width > 0 && b.height > 0 && person(e) !== 'hidden') out.push({x: b.left + b.width / 2, y: b.top + b.height / 2, text: (e.innerText || e.value || '').replace(/\s+/g, ' ').slice(0, 80)}); } } }
      return out; }
  };
  W.__sandbox = API;
  // version 1 pages read window.__sandbox.state for the kit's record; version 2 pages get the store there
  if (BOOT.legacy) API.state = Object.assign(st, {get: API.state.get, set: API.state.set});

  try { new MutationObserver(lookLater).observe(D.documentElement, {subtree: true, childList: true, attributes: true, attributeFilter: ['style', 'class', 'hidden', 'open', 'data-sandbox-screen']}); } catch (e) {}
  D.addEventListener('DOMContentLoaded', function () { look(); leak(); if (PREVIEW && W === W.top) panel(); });
  W.addEventListener('pagehide', post);
  send();

  // ---- AI Studio preview only: the owner's phone as a small panel, so a page's whole flow can be tried by hand
  var panelRoot = null;
  function panel() {
    if (!PREVIEW || W !== W.top || !D.body) return;
    if (!panelRoot) { var h = D.createElement('div'); h.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:2147483647'; D.body.appendChild(h); panelRoot = h.attachShadow({mode: 'closed'}); }
    PV = Object.assign(PV, JSON.parse(lsGet('__sbx_preview') || '{}'));
    var row = function (t) { return '<div style="margin:2px 0">' + t + '</div>'; }, btn = function (a, t) { return '<button data-a="' + a + '" style="font:11px sans-serif;margin:2px 2px 0 0">' + t + '</button>'; };
    panelRoot.innerHTML = '<div style="font:11px/1.35 sans-serif;background:#111;color:#eee;padding:8px;border-radius:6px;max-width:230px"><b>Preview phone</b> (address ' + BOOT.here + ')' +
      row('User ID: ' + SEC.user) + row('Password: ' + SEC.password) + (PV.code ? row('Code: <b>' + PV.code.value + '</b>' + (PV.code.used ? ' (used)' : '')) : '') +
      (PV.approval ? row('Approval: ' + PV.approval.status + (PV.approval.number ? ', number <b>' + PV.approval.number + '</b>' : '')) + (PV.approval.status === 'pending' ? btn('approve', 'Approve') + btn('deny', 'Deny') : '') : '') +
      (PV.link && !PV.link.used ? row(btn('link', 'Open the emailed link')) : '') + row(btn('t30', '+30 s') + btn('t600', '+10 min') + btn('reset', 'Reset')) + '</div>';
    panelRoot.querySelectorAll('button').forEach(function (b) { b.onclick = function () { var a = b.getAttribute('data-a');
      if (a === 'approve' || a === 'deny') { PV.approval.status = a === 'approve' ? 'approved' : 'denied'; savePV(); }
      else if (a === 'link') { location.href = PV.link.url; return; }
      else if (a === 't30') API._advance(30000); else if (a === 't600') API._advance(600000);
      else if (a === 'reset') { inKit++; lsDel('__sbx_preview'); inKit--; location.href = location.pathname; return; }
      panel(); }; });
  }
})();
