'use strict';
// 1.7.4 (Nov 26): the driver fixes from the sandbox suite's first 99 cases (claude/PROCURATOR_SIGNIN_SUITE_BATCH_2_3_RESULTS_2026-11-26.md),
// each against a small local page built here. Invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_7_4.test.cjs
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const USER = 'owner@example.com', PASS = 'Right-Pass-123';
let A, B, chrome, cdpPort, dir, servers = [];
const page = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>${script}</script></body></html>`;
const OK = `document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)}`;
const SIGNED_IN = page('Your account', '<h1>Hi Owner</h1><a href="/signout">Sign out</a>');
const FORM = (said, button = 'Sign in') => page('Sign in', `<form id="f"><label>Email<input type="email" id="u" autocomplete="username"></label>
  <label>Password<input type="password" id="p" autocomplete="current-password"></label><div id="err" ${said}></div><button type="submit">${button}</button></form>`);
// a wrong password answered with words the vault did not know before (N1), or an error that names nothing (F2)
const SAYS = (words, how) => page('Sign in', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label>
  <div ${how}></div><button type="submit">Log in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();sessionStorage.n=String(Number(sessionStorage.n||0)+1);if(${OK}&&${JSON.stringify(words)}==='')location.href='/home';else document.querySelector('#f div').textContent=${JSON.stringify(words)};};`);
// N3: one box for "Email, verified username or SSO code" (autocomplete=username), then a password page
const SSO_BOX = page('Sign in', `<form id="f"><label for="u">Email, verified username or SSO code</label><input id="u" type="text" autocomplete="username"><button type="submit">Continue</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)})location.href='/pw';};`);
const PW_ONLY = page('Password', `<form id="f"><label>Password<input type="password" id="p" autocomplete="current-password"></label><button type="submit">Sign in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home';};`);
// N6: an app that draws its form again 1.2 s after the first key (both boxes empty again, the first submit forgotten)
const REDRAW = page('CRM', `<div id="app"></div>`, `let drawn=0,timer=null;
  function draw(){document.getElementById('app').innerHTML='<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label><div role="alert" id="err"></div><button type="submit">Log in</button></form>';
    const f=document.getElementById('f');f.addEventListener('keydown',()=>{if(drawn++===0)setTimeout(()=>{clearTimeout(timer);draw();},1200);},true);
    f.onsubmit=e=>{e.preventDefault();const ok=${OK};timer=setTimeout(()=>{if(ok)location.href='/home';else document.getElementById('err').textContent='Invalid email or password.';},1500);};}
  draw();`);
// N5: the app greys its form out and answers after 8 seconds
const SLOW = (ok) => page('CRM', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label><div role="alert" id="err"></div><button type="submit" id="b">Log in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();const good=${OK};for(const x of document.querySelectorAll('input,button'))x.disabled=true;
   setTimeout(()=>{if(good)location.href='/home';else{for(const x of document.querySelectorAll('input,button'))x.disabled=false;document.getElementById('err').textContent='Invalid email or password.';}},8000);};`);
// N7: the whole form inside a CLOSED shadow root (a vendor's component)
const CLOSED_FORM = page('Payroll', `<cp-login></cp-login>`, `customElements.define('cp-login',class extends HTMLElement{constructor(){super();const r=this.attachShadow({mode:'closed'});
  r.innerHTML='<form id="f"><label>User ID<input id="u" type="text" autocomplete="username"></label><label>Password<input id="p" type="password" autocomplete="current-password"></label><div role="alert" id="err"></div><button type="submit">Sign in</button></form>';
  r.getElementById('f').onsubmit=e=>{e.preventDefault();if(r.getElementById('u').value===${JSON.stringify(USER)}&&r.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home';else r.getElementById('err').textContent='The user ID or password you entered does not match our records.';};}});`);
// F1: after the password, an approval waiting on the phone; "Trust this browser?" with its real labels
const TO = (to) => page('Sign in', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label><button type="submit">Sign in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(${OK})location.href=${JSON.stringify(to)};};`);
const APPROVE = page('Check your phone', '<h1>Check your phone</h1><p>We sent a request to your phone. Approve it to sign in.</p><button>Other options</button>');
const TRUST = page('Trust', `<h1>Trust this browser?</h1><p>We will ask for your phone less often here.</p><button id="y">Yes, trust it</button><button id="n">Not now</button>`,
  `document.getElementById('y').onclick=()=>{location.href='/home?trust=yes';};document.getElementById('n').onclick=()=>{location.href='/home?trust=no';};`);
const DEVICE = page('Device', `<h1>Is this your device?</h1><button id="y">Yes, this is my device</button><button id="n">No, other people use this device</button>`,
  `document.getElementById('y').onclick=()=>{location.href='/home?trust=yes';};document.getElementById('n').onclick=()=>{location.href='/home?trust=no';};`);
// N2: the saved address sends the browser to another address of the same website, which opens on "create account" with a sign-in tab
const JOIN_TAB = page('Join', `<div role="tablist"><button role="tab" id="t">Sign in</button><button role="tab" aria-selected="true">Create account</button></div>
  <form><label>Email<input type="email"></label><label>Choose a password<input type="password"></label><button>Create account</button></form>`,
  `document.getElementById('t').onclick=()=>{sessionStorage.tab='pressed';};`);
// N4: after the user ID, a session still open at the identity provider: the page goes on to the account by itself
const SESSION_OPEN = page('Sign in', `<form id="f"><label>Email<input type="email" id="u" autocomplete="username"></label><button type="submit">Next</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)}){document.body.innerHTML='<p>One moment…</p>';setTimeout(()=>{location.href='/home';},1500);}};`);

function serve(routes) {
  return new Promise(res => { const s = http.createServer((q, r) => { const u = new URL(q.url, 'http://x'); const h = routes(u);
    if (h && h.redirect) { r.writeHead(302, {location: h.redirect}); return r.end(); }
    r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
}
function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: [A, B].join(',')}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
const signin = async (url, origins, extra = {}) => {
  const prep = await driver({op: 'prepare', login_url: url, origins});
  if (!prep.ok) return {prep};
  const fill = await driver({op: 'fill', origins, secret: {username: USER, password: extra.password || PASS}, prefs: extra.prefs || {}, ...(extra.consult ? {consult: true} : {})});
  return {prep, fill};
};
// what the page's own tab holds now: its address and its sessionStorage (read by the test, never by the driver)
async function stored() { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); const pg = b.contexts()[0].pages()[0];
  const u = pg.url(); let ss = {}; try { if (/^http/.test(u)) ss = await pg.evaluate(() => ({...sessionStorage})); } catch {} await b.close(); return {url: u, ss}; }

before(async () => {
  const sb = await serve(u => ({'/join': JOIN_TAB})[u.pathname] || null);
  B = 'http://127.0.0.1:' + sb.address().port;
  const sa = await serve(u => ({
    '/home': SIGNED_IN, '/pw': PW_ONLY, '/sso': SSO_BOX, '/redraw': REDRAW, '/slow': SLOW(true), '/closed': CLOSED_FORM,
    '/match': SAYS('The user ID or password you entered does not match our records.', 'role="alert"'),
    '/check': SAYS('Please check your username and password. If you still cannot log in, contact your administrator.', 'class="error-msg" role="alert"'),
    '/msg': SAYS('The details you entered did not match our records.', 'class="msg"'),
    '/oops': SAYS('Something went wrong. Please try again.', 'role="alert"'),
    '/to-approve': TO('/approve'), '/approve': APPROVE, '/to-trust': TO('/trust'), '/trust': TRUST, '/to-device': TO('/device'), '/device': DEVICE,
    '/session': SESSION_OPEN, '/goes-to-join': {redirect: B + '/join'},
  })[u.pathname] || null);
  A = 'http://127.0.0.1:' + sa.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault174-'));
  cdpPort = 9100 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
  servers = [sa, sb];
});
after(() => { chrome.kill(); for (const s of servers) s.close(); });

test('N1: "does not match our records", "Please check your username and password" and an old form\'s message line are a rejected password', async () => {
  for (const p of ['/match', '/check', '/msg']) {
    const {fill} = await signin(A + p, [A], {password: 'wrong'});
    assert.equal(fill.status, 'failed', p + ' ' + JSON.stringify(fill)); assert.equal(fill.reason, 'site_rejected_user_id_or_password', p); assert.equal(fill.cleared, true);
  }
});
test('F2: "Something went wrong. Please try again." is a site problem, not a rejected password, and not a try', async () => {
  const {fill} = await signin(A + '/oops', [A]);
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'site_had_a_problem'); assert.equal(fill.cleared, true);
});
test('N3: a user box labelled "Email, verified username or SSO code" is the user ID box, not a code box; signed in', async () => {
  const {prep, fill} = await signin(A + '/sso', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(prep.step, 'username');
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});
test('N6: a form drawn again while typing gets the user ID and password once more, before anything is sent; signed in', async () => {
  const {fill} = await signin(A + '/redraw', [A]);
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill)); assert.match(fill.at, /fill:after/);
});
test('N5: an app that greys its form out and answers after 8 seconds is waited for; signed in', async () => {
  const {fill} = await signin(A + '/slow', [A]);
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});
test('N7: a form inside a closed shadow root is read and used like any other; a wrong password there is named and the box emptied', async () => {
  let r = await signin(A + '/closed', [A]);
  assert.equal(r.prep.ok, true, JSON.stringify(r.prep)); assert.equal(r.fill.status, 'signed_in', JSON.stringify(r.fill));
  r = await signin(A + '/closed', [A], {password: 'wrong'});
  assert.equal(r.fill.status, 'failed', JSON.stringify(r.fill)); assert.equal(r.fill.reason, 'site_rejected_user_id_or_password'); assert.equal(r.fill.cleared, true);
  assert.equal((await stored()).url, 'about:blank');
});
test('F1: an approval waiting on the phone after the password is never "signed in": another screen (consult) or a stop that is not a try', async () => {
  let {fill} = await signin(A + '/to-approve', [A], {consult: true});
  assert.equal(fill.status, 'unknown_screen', JSON.stringify(fill)); assert.equal(fill.reason, 'after_password');
  ({fill} = await signin(A + '/to-approve', [A]));
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'another_screen_after_password');
});
test('"Trust this browser?" and "Is this your device?" follow remember-this-device, not stay-signed-in; otherwise the answer that changes nothing', async () => {
  for (const p of ['/to-trust', '/to-device']) {
    let r = await signin(A + p, [A], {prefs: {remember_device: true}});
    assert.equal(r.fill.status, 'signed_in', p + JSON.stringify(r.fill)); assert.match((await stored()).url, /trust=yes$/, p);
    r = await signin(A + p, [A], {prefs: {keep_signed_in: true}});
    assert.equal(r.fill.status, 'signed_in', p + JSON.stringify(r.fill)); assert.match((await stored()).url, /trust=no$/, p + ': keep signed in is not trust this device');
  }
});
test('N2: on an address not saved with the login nothing is pressed, not even a sign-in tab; the stop names the other address', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/goes-to-join', origins: [A]});
  assert.equal(prep.ok, false, JSON.stringify(prep)); assert.equal(prep.reason, 'sign_in_on_other_address'); assert.equal(prep.origin, B);
  assert.equal((await stored()).ss.tab, undefined, 'the sign-in tab was not pressed');
});
test('N4: after the user ID, a session still open at the identity provider carries the page to the account: signed in, nothing more typed', async () => {
  const {fill} = await signin(A + '/session', [A]);
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill)); assert.equal(fill.typed, false);
});
test('the driver never reads a sandbox kit mark, and only the test harness may name <name>.localhost test addresses', () => {
  for (const f of ['vault_driver.cjs', 'signin_map.cjs', 'okta_flow.cjs', 'okta_steps.cjs']) {
    const src = fs.readFileSync(path.join(__dirname, f), 'utf8');
    assert.ok(!/data-sandbox|__sandbox|sandbox-kit/.test(src), f + ' reads a mark only test pages carry');
  }
  const src = fs.readFileSync(path.join(__dirname, 'vault_driver.cjs'), 'utf8');
  const rx = new RegExp(src.match(/const TEST=new Set\(\(process\.env\.PROCURATOR_VAULT_TEST_ORIGINS\|\|''\)\.split\(','\)\.filter\(o=>\/(.+)\/\.test\(o\)\)\);/)[1]);
  for (const o of ['http://127.0.0.1:8080', 'http://localhost:4100', 'http://a.localhost:4100', 'http://idp-c.localhost:51234']) assert.ok(rx.test(o), o);
  for (const o of ['https://a.localhost:4100', 'http://a.localhost', 'http://a.b.localhost:4100', 'http://localhost.evil.com:80', 'http://evil.com:80', 'http://-a.localhost:4100']) assert.ok(!rx.test(o), o);
});
