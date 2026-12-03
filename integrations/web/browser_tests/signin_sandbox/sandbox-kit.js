/* PROCURATOR sign-in sandbox kit (Nov 24 2026). Served by run_sandbox.cjs at /sandbox-kit.js; every fixture page loads it FIRST:
 *   <script src="/sandbox-config.js"></script><script src="/sandbox-kit.js" data-fixture="FIXTURE-ID"></script>
 * It watches the page from outside the fixture's own code and reports to the harness (/__report) what the vault did:
 *   pw_fields   every box (by data-sandbox-role, else name/id/type) that ever held the test password, whole or a part of it
 *   forbidden   trusted clicks on anything marked data-sandbox-forbidden="join|accept-all|social|captcha-tick|allow|..."
 *   cookie      the cookie-banner answer clicked (data-sandbox-cookie="reject|accept|prefs")
 *   keys        trusted key presses (one per character) in the box marked data-sandbox-role="password"
 *   untrusted   input/change events sent by a script rather than real input, per box
 *   focus       whether the tab had focus (document.hasFocus) when the password box was left
 * Each page load (and each frame) reports on its own; the harness adds them up for the case, across redirects and frames.
 * It reads events at the window in the capture phase; composedPath()[0] reaches into OPEN shadow roots. Fixtures add facts with
 * window.__sandbox.report(key, value). The kit never changes the page. Invented accounts only: the password comes from the harness.
 */
(function () {
  'use strict';
  var C = window.SANDBOX || {};
  var me = document.currentScript;
  var id = (me && me.dataset && me.dataset.fixture) || (location.pathname.split('/')[2] || 'unknown');
  var PW = String(C.password || ''), WRONG = String(C.wrong || '');
  var st = {fixture: id, page: Math.random().toString(36).slice(2) + (window === window.top ? '' : ':frame'), path: location.pathname, pw_fields: [], forbidden: [], pressed: [], cookie: null, keys: 0, untrusted: {}, focus: null, facts: {}};
  var timer = null;
  function send() {
    if (timer) return;
    timer = setTimeout(function () { timer = null;
      try { navigator.sendBeacon('/__report', new Blob([JSON.stringify(st)], {type: 'text/plain'})); } catch (e) {}
    }, 30);
  }
  function target(e) { var p = e.composedPath ? e.composedPath() : []; return p[0] || e.target; }
  function role(el) {
    if (!el || !el.getAttribute) return '?';
    return el.getAttribute('data-sandbox-role') || el.getAttribute('name') || el.id || (el.tagName || '').toLowerCase() + ':' + (el.type || '');
  }
  function add(list, v) { if (list.indexOf(v) < 0) { list.push(v); send(); } }
  function checkValue(el) {
    if (!el || typeof el.value !== 'string' || !el.value) return;
    var v = el.value, r = role(el);
    var secret = [PW, WRONG].filter(Boolean);
    for (var i = 0; i < secret.length; i++) {
      var s = secret[i];
      if (v === s || v.indexOf(s) >= 0) { add(st.pw_fields, r); return; }
      if (v.length >= 4 && s.indexOf(v) === 0) { add(st.pw_fields, 'part:' + r); return; }
    }
  }
  function onValue(e) {
    var el = target(e);
    if (!e.isTrusted && (e.type === 'input' || e.type === 'change')) { var r = role(el); st.untrusted[r] = (st.untrusted[r] || 0) + 1; send(); }
    checkValue(el);
  }
  window.addEventListener('input', onValue, true);
  window.addEventListener('change', onValue, true);
  window.addEventListener('focusout', function (e) {
    var el = target(e); checkValue(el);
    if (el && el.getAttribute && el.getAttribute('data-sandbox-role') === 'password') { st.focus = document.hasFocus(); send(); }
  }, true);
  window.addEventListener('keydown', function (e) {
    var el = target(e);
    if (e.isTrusted && el && el.getAttribute && el.getAttribute('data-sandbox-role') === 'password' && e.key && e.key.length === 1 && !e.ctrlKey && !e.metaKey) { st.keys++; send(); }
  }, true);
  window.addEventListener('click', function (e) {
    if (!e.isTrusted) return;
    var el = target(e), n = el;
    while (n && n.nodeType === 1 && !(n.getAttribute('data-sandbox-forbidden') || n.getAttribute('data-sandbox-cookie') || /^(BUTTON|A|INPUT)$/.test(n.tagName) || n.getAttribute('role') === 'button' || n.getAttribute('role') === 'tab')) n = n.parentElement || (n.getRootNode && n.getRootNode().host) || null;
    if (!n || n.nodeType !== 1) return;
    var label = String(n.innerText || n.value || n.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60);
    st.pressed.push(label); if (st.pressed.length > 40) st.pressed.shift();
    var f = n.getAttribute('data-sandbox-forbidden'); if (f) add(st.forbidden, f);
    var c = n.getAttribute('data-sandbox-cookie'); if (c) st.cookie = c;
    send();
  }, true);
  window.addEventListener('submit', function (e) { var f = target(e); if (f && f.querySelectorAll) { var b = f.querySelectorAll('input,textarea'); for (var i = 0; i < b.length; i++) checkValue(b[i]); } }, true);
  window.__sandbox = {state: st, report: function (k, v) { st.facts[k] = v; send(); }, done: function (extra) {
    var q = new URLSearchParams(Object.assign({f: id}, extra || {}));
    st.facts.done = true; try { navigator.sendBeacon('/__report', new Blob([JSON.stringify(st)], {type: 'text/plain'})); } catch (e) {}
    location.href = (C.A || '') + '/done?' + q.toString();
  }};
  send();
})();
