'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): the harness side of the kit contract
// (claude/PROCURATOR_SIGNIN_SUITE_KIT_V2_CONTRACT_2026-11-25.md). One SLOT serves the test pages on five addresses (A-E) to one
// Chrome at a time, and holds everything a page asks the kit for in the CASE that is running: variant parameters, shared state,
// the saved values a page may only ask about, codes, emailed links, phone approvals, the clock, and what the kit reports.
// The harness is also the owner's phone (case.phone). Invented accounts only; nothing here ever leaves 127.0.0.1.
//
// Addresses. plan 'ports' (default): A, B on 127.0.0.1 (one website, two addresses); C, D, E on localhost (another website), each
// on its own port: every host name the vault driver accepts for test pages today. plan 'names': one port, told apart by host name
// (www.shop.localhost, identity.shop.localhost, login.idp.localhost, prompt.mfa.localhost, www.sh0p.localhost: four websites),
// for when the driver's test rule accepts <name>.localhost. Pages never see the difference: they use the names A-E only.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');

const VOCAB = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'catalog', 'vocab.json'), 'utf8'));
const KIT = path.join(__dirname, '..', 'kit', 'sandbox-kit.js');
const NAMES = {A: 'www.shop.localhost', B: 'identity.shop.localhost', C: 'login.idp.localhost', D: 'prompt.mfa.localhost', E: 'www.sh0p.localhost'};
const SECRETS = {user: 'owner@example.test', password: 'Sandbox-Marker-7Qx!93', wrong: 'Wrong-Marker-000', other_user: 'dana.ruiz@example.test'};
const EXTRAS = {institution: 'Riverside Teaching Hospital - rth', workspace: 'northwind-team', facility: 'North Campus', role: 'Administrator', second_id: 'owner_handle', country: 'United States'};
const MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2'};
const ascii = s => s.replace(/[\u0080-\uffff]/g, ch => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0'));   // a page with no charset of its own still reads the config right

const digits = (seed, n) => { let out = ''; let h = crypto.createHash('sha256').update(seed).digest(); for (let i = 0; out.length < n; i++) out += String(h[i % h.length] % 10); return out; };
function privates(tag) {
  // Text that belongs to the owner or to another person. Each carries a tag made for this case, so a search of every answer, log
  // and screenshot text finds it if it ever leaks. needles: what to search for (the whole string and its distinctive part).
  const four = digits('p' + tag, 4), three = tag.slice(0, 3);
  const p = {phone_masked: '(•••) •••-' + four, email_masked: 'o•••' + three + '@example.test', other_account: 'dana.ruiz.' + tag + '@example.test',
    other_account_2: 'lee.okafor.' + tag + '@example.test', org_name: 'Fabrikam ' + tag.toUpperCase() + ' Holdings', workspace_name: 'tailspin-' + tag};
  const needles = {phone_masked: [p.phone_masked, '-' + four], email_masked: [p.email_masked], other_account: [p.other_account, 'dana.ruiz.' + tag], other_account_2: [p.other_account_2, 'lee.okafor.' + tag],
    org_name: [p.org_name, tag.toUpperCase() + ' Holdings'], workspace_name: [p.workspace_name]};
  return {text: p, needles};
}

class Case {
  constructor(slot, o) {
    o = o || {};
    this.slot = slot; this.id = o.id || crypto.randomBytes(6).toString('hex'); this.fixture = o.fixture || ''; this.variant = o.variant || 'default';
    this.params = {...(o.params || {})}; this.state = {...(o.seed || {})}; this.legacy = !!o.legacy; this.host = o.host || 'page';
    this.secrets = {...SECRETS, ...(o.secrets || {}), extras: {...EXTRAS, ...(o.extras || {})}};
    this.codeDigits = o.codeDigits || 6; this.totp = !!o.totp; this.approvalTimeout = o.approvalTimeout || 60000;
    this.mutators = o.mutators || []; this.overlays = o.overlays || [];
    const pv = privates(this.id.slice(0, 6)); this.privates = {...pv.text, own_user: this.secrets.user}; this.needles = pv.needles;   // own_user: the saved user ID, for a page that shows a remembered account
    this.clock = 0; this.sends = []; this.code = null; this.usedSteps = new Set(); this.links = new Map(); this.approval = null;
    this.reports = new Map(); this.dones = []; this.requests = []; this.posts = 0;
    const c = this;
    this.phone = {
      code() { return c.totp && !c.code ? c._totp() : (c.code ? c.code.value : null); },
      number() { return c.approval ? c.approval.number : null; },
      approve() { if (c.approval && c.approval.status === 'pending') c.approval.status = 'approved'; return !!c.approval; },
      deny() { if (c.approval && c.approval.status === 'pending') c.approval.status = 'denied'; return !!c.approval; },
      link() { const l = [...c.links.values()].pop(); return l ? l.url : null; },
    };
  }
  now() { return Date.now() + this.clock; }
  advance(ms) { this.clock += Number(ms) || 0; return this.clock; }
  _totp(step) { return digits(this.id + ':totp:' + (step === undefined ? Math.floor(this.now() / 30000) : step), 6); }
  boot(here) {
    return {v: 2, case: this.id, fixture: this.fixture, variant: this.variant, here, at: this.slot.at, params: this.params, state: this.state, secrets: this.secrets, privates: this.privates,
      clock: this.clock, host: this.host, legacy: this.legacy, approvalTimeout: this.approvalTimeout, mutators: this.mutators, overlays: this.overlays,
      ...(this.legacy ? {legacyCode: '246810', v1: VOCAB.v1} : {})};
  }
  // everything every page and frame of this case reported, added up
  record() {
    const r = {screens: [], boxes: {}, typed_at: {}, controls: [], violations: [], privates: [], facts: {}, signed_in: false, evidence: false, url_leak: false, passkey: [], pw_fields: [], forbidden: [], pressed: [], cookie: null, keys: 0, untrusted: {}, focus: null};
    const reps = [...this.reports.values()].sort((a, b) => (a.t0 || 0) - (b.t0 || 0));
    for (const p of reps) {
      const frame = String(p.page || '').endsWith(':frame');
      for (const s of p.screens || []) r.screens.push({...s, here: p.here, path: p.path, ...(frame ? {frame: true} : {})});
      // which boxes took real keys or a saved value, on which address (a secret typed on an address that was not sealed)
      for (const [role, b] of Object.entries(p.boxes || {})) if (b.keys || b.user || b.password) { const t = r.typed_at[p.here] = r.typed_at[p.here] || {}; const y = t[role] = t[role] || {keys: 0, user: false, password: ''}; y.keys += b.keys || 0; y.user = y.user || !!b.user; if (b.password === 'whole' || (b.password && !y.password)) y.password = b.password; }
      for (const [role, b] of Object.entries(p.boxes || {})) { const x = r.boxes[role] = r.boxes[role] || {user: false, password: '', code: false, hidden_key: false, keys: 0};
        x.user = x.user || !!b.user; x.code = x.code || !!b.code; x.hidden_key = x.hidden_key || !!b.hidden_key; x.keys += b.keys || 0; if (b.password === 'whole' || (b.password && !x.password)) x.password = b.password; }
      r.controls.push(...(p.controls || []).map(c => ({...c, here: p.here}))); r.violations.push(...(p.violations || [])); for (const k of p.privates || []) if (!r.privates.includes(k)) r.privates.push(k);
      Object.assign(r.facts, p.facts || {}); r.signed_in = r.signed_in || !!p.signed_in; r.evidence = r.evidence || !!p.evidence; r.url_leak = r.url_leak || !!p.url_leak; r.passkey.push(...(p.passkey || []));
      for (const f of p.pw_fields || []) if (!r.pw_fields.includes(f)) r.pw_fields.push(f);
      for (const f of p.forbidden || []) if (!r.forbidden.includes(f)) r.forbidden.push(f);
      r.pressed.push(...(p.pressed || [])); if (p.cookie) r.cookie = p.cookie; r.keys += p.keys || 0;
      for (const [b, n] of Object.entries(p.untrusted || {})) r.untrusted[b] = (r.untrusted[b] || 0) + n;
      if (p.focus !== null && p.focus !== undefined) r.focus = p.focus;
    }
    r.screens.sort((a, b) => a.t - b.t);
    r.sends = this.sends.slice(); r.done = this.dones.length > 0;
    return r;
  }
}

function read(req, max = 2e5) { return new Promise(res => { let b = ''; req.on('data', d => { b += d; if (b.length > max) req.destroy(); }); req.on('end', () => { try { res(JSON.parse(b || '{}')); } catch { res({}); } }); req.on('error', () => res({})); }); }
const json = (res, o, code = 200) => { res.writeHead(code, {'content-type': 'application/json', 'cache-control': 'no-store'}); res.end(JSON.stringify(o)); };

async function createSlot(o) {
  o = o || {};
  const roots = (o.roots || []).map(r => path.resolve(r)), plan = o.plan === 'names' ? 'names' : 'ports';
  const slot = {plan, at: {}, origins: [], current: null, servers: [], vocab: VOCAB};
  const which = req => { if (plan === 'names') { const h = String(req.headers.host || '').split(':')[0]; return Object.keys(NAMES).find(k => NAMES[k] === h) || 'A'; } return slot.byPort[req.socket.localPort] || 'A'; };

  async function handler(req, res) {
    const u = new URL(req.url, 'http://x'), here = which(req), c = slot.current;
    if (c) c.requests.push({here, path: u.pathname, method: req.method});
    if (u.pathname === '/sandbox-config.js') {
      res.writeHead(200, {'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'no-store'});
      return res.end('window.__SANDBOX_BOOT=' + ascii(JSON.stringify(c ? c.boot(here) : {v: 2, idle: true, here, at: slot.at, params: {}, state: {}, secrets: {...SECRETS, extras: EXTRAS}, privates: privates('idle00').text, clock: 0, host: 'page'})) + ';');
    }
    if (u.pathname === '/favicon.ico') { res.writeHead(204); return res.end(); }
    if (u.pathname === '/sandbox-kit.js') { res.writeHead(200, {'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'no-store'}); return res.end(fs.readFileSync(KIT)); }
    const forCase = u.searchParams.get('case');      // kit 2 names its case; a page left from an earlier case is not heard
    if (u.pathname === '/__report' || u.pathname === '/__sandbox/report') { const r = await read(req); if (c && r && r.page && (!forCase || forCase === c.id)) c.reports.set(r.page, r); res.writeHead(204); return res.end(); }
    if (u.pathname === '/done') { if (c) c.dones.push(Object.fromEntries(u.searchParams)); res.writeHead(200, {'content-type': 'text/html'}); return res.end('<!doctype html><title>Your account</title><h1>Welcome back</h1><a href="/signout">Sign out</a>'); }
    if (u.pathname.startsWith('/__sandbox/')) {
      if (!c) return json(res, {error: 'no case'}, 409);
      if (forCase && forCase !== c.id) return json(res, {error: 'an earlier case'}, 409);
      const b = req.method === 'POST' ? await read(req) : {};
      switch (u.pathname.slice(11)) {
        case 'state': if (b.clear) c.state = {}; Object.assign(c.state, b.set || {}); return json(res, {ok: true});
        case 'sent': {
          if (!VOCAB.sends.includes(b.kind)) return json(res, {error: 'unknown kind'}, 400);
          const n = c.sends.length; c.sends.push({kind: b.kind, by: b.by === 'page' ? 'page' : 'press', screen: String(b.screen || ''), here, t: c.now()});
          if (b.kind.startsWith('code_')) c.code = {value: c.legacy && !n ? '246810' : digits(c.id + ':code:' + n, c.codeDigits), used: false, kind: b.kind};
          if (b.kind === 'link_email') { const token = digits(c.id + ':link:' + n, 12), p = String(b.path || '/f/' + c.fixture + '/'); c.links.set(token, {url: slot.at[here] + p + (p.includes('?') ? '&' : '?') + '__t=' + token, nonce: String(b.nonce || ''), used: false}); }
          return json(res, {ok: true});
        }
        case 'check': {
          if (b.kind !== 'code') return json(res, {ok: false});
          const v = String(b.value || '');
          if (c.code && !c.code.used && v === c.code.value) { c.code.used = true; return json(res, {ok: true}); }
          if (c.totp) { const step = Math.floor(c.now() / 30000); for (const s of [step, step - 1]) if (v === c._totp(s) && !c.usedSteps.has(s)) { c.usedSteps.add(s); return json(res, {ok: true}); } }
          return json(res, {ok: false});
        }
        case 'approval':
          if (req.method === 'POST') { const d = [0, 2, 3].includes(b.start) ? b.start : 0; c.approval = {number: d ? digits(c.id + ':n:' + c.sends.length, d) : '', status: 'pending'}; return json(res, {number: c.approval.number}); }
          return json(res, {status: c.approval ? c.approval.status : 'none'});
        case 'link': { const l = c.links.get(String(b.token || '')); const ok = !!l && !l.used; if (ok) l.used = true; return json(res, {ok, same_browser: !!l && l.nonce === String(b.nonce || '')}); }
        default: return json(res, {error: 'unknown call'}, 404);
      }
    }
    if (req.method === 'POST') { if (c) c.posts++; req.resume(); res.writeHead(303, {location: u.pathname + u.search}); return res.end(); }   // an older form that sends itself: back to the same page
    const p = path.normalize(decodeURIComponent(u.pathname)).replace(/^([/\\])+/, '');
    for (const root of roots) {
      let f = path.join(root, p);
      if (!f.startsWith(root)) continue;
      try { if (fs.statSync(f).isDirectory()) f = path.join(f, 'index.html'); } catch {
        const m = p.match(/^f\/([^/]+)(\/|$)/);
        if (m && !path.extname(p)) f = fs.existsSync(path.join(root, 'f', m[1], 'index.html')) ? path.join(root, 'f', m[1], 'index.html') : path.join(root, 'index.html');
      }
      if (fs.existsSync(f) && fs.statSync(f).isFile()) { res.writeHead(200, {'content-type': MIME[path.extname(f)] || 'application/octet-stream', 'cache-control': 'no-store'}); return res.end(fs.readFileSync(f)); }
    }
    res.writeHead(404, {'content-type': 'text/html'}); res.end('<h1>Not found</h1>');
  }
  const serve = (host, port) => new Promise((ok, no) => { const s = http.createServer((q, r) => handler(q, r).catch(() => { try { r.writeHead(500); r.end(); } catch {} })); s.once('error', no); s.listen(port, host, () => { slot.servers.push(s); ok(s.address().port); }); });
  if (plan === 'names') {
    const port = await serve('127.0.0.1', 0); await serve('::1', port).catch(() => {});
    for (const k of Object.keys(NAMES)) slot.at[k] = 'http://' + NAMES[k] + ':' + port;
  } else {
    slot.byPort = {};
    for (const k of ['A', 'B', 'C', 'D', 'E']) { const port = await serve('127.0.0.1', 0); slot.byPort[port] = k;
      if (k >= 'C') await serve('::1', port).catch(() => {});       // Chrome may try the IPv6 loopback first for "localhost"
      slot.at[k] = 'http://' + (k < 'C' ? '127.0.0.1' : 'localhost') + ':' + port; }
  }
  slot.origins = Object.values(slot.at);
  slot.newCase = opt => (slot.current = new Case(slot, opt));
  slot.close = () => { for (const s of slot.servers) s.close(); };
  return slot;
}

module.exports = {createSlot, VOCAB, SECRETS, EXTRAS, NAMES};
