'use strict';
// 1.7.5 (Nov 26): the driver fixes from sandbox batches 4 to 6 (claude/PROCURATOR_SIGNIN_SUITE_BATCH_4_6_RESULTS_2026-11-26.md), each
// against a small local page built here. The human checks are stand-ins by invented makers: the vault must NAME them and stop,
// never tick, drag or solve one. Invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_7_5.test.cjs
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
const FORM = `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label><div role="alert" id="err"></div><button type="submit" id="go">Log in</button></form>`;
// H2: after Log in, a puzzle by an unknown maker in a dialog over the form (the form stays under it)
const DIALOG = (inner) => page('Sign in', FORM, `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(!(${OK})){document.getElementById('err').textContent='Incorrect email or password.';return;}
  const d=document.createElement('div');d.setAttribute('role','dialog');d.setAttribute('aria-modal','true');d.style.cssText='position:fixed;left:80px;top:40px;width:420px;height:380px;background:#fff;border:1px solid #000;z-index:9';
  d.innerHTML=${JSON.stringify(inner)};document.body.appendChild(d);for(const b of d.querySelectorAll('button,[data-part]'))b.addEventListener('click',()=>{sessionStorage.pressed='1';});};`);
const GRID = '<h2>Select all squares with bicycles</h2><div style="display:grid;grid-template-columns:repeat(3,90px)">' + '<button data-part style="height:70px">▦</button>'.repeat(9) + '</div><button>Verify</button>';
const SLIDER_FRAME = (src) => `<iframe title="Security challenge" src="${src}" style="width:400px;height:300px;border:0"></iframe>`;
// the puzzle inside a component (shadow root), as a page of its own: used in a frame from another address, and as a whole page
const SLIDER_DOC = page('Challenge', '<x-puzzle></x-puzzle>', `customElements.define('x-puzzle',class extends HTMLElement{constructor(){super();this.attachShadow({mode:'open'}).innerHTML='<h2>Drag the slider to fit the puzzle piece</h2><div style="width:300px;height:30px;background:#ddd"><div id="h" style="width:40px;height:30px;background:#333"></div></div>';
  this.shadowRoot.getElementById('h').addEventListener('mousedown',()=>{sessionStorage.pressed='1';});}});`);
const TO = (to) => page('Sign in', FORM, `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(${OK})location.href=${JSON.stringify(to)};};`);
// H1: Log in waits for an "I am human" box by an unknown maker: in the page, or in a frame from another address
const GATE = (frame) => page('Sign in', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label>
  <div style="border:1px solid #999;width:300px;height:70px">${frame ? `<iframe title="Northwind Shield" src="${frame}" style="width:298px;height:68px;border:0"></iframe>` : '<input type="checkbox" id="t"><label for="t">I am human</label> <small>Northwind Shield</small>'}</div>
  <button type="submit" id="go" disabled>Log in</button></form><p><small>This site is protected by Northwind Shield.</small></p>`,
  `const go=document.getElementById('go'),t=document.getElementById('t');if(t)t.onchange=()=>{sessionStorage.ticked='1';go.disabled=!t.checked;};
   addEventListener('message',e=>{if(e.data==='human')go.disabled=false;});
   document.getElementById('f').onsubmit=e=>{e.preventDefault();if(${OK})location.href='/home';};`);
const TICK_DOC = page('Shield', '<input type="checkbox" id="t"><label for="t">I\'m not a robot</label>', `document.getElementById('t').onchange=()=>{parent.postMessage('human','*');};`);
// not a check: a line about a check service, a "Remember me" box, and a button that is enabled once both boxes hold something
const NOT_A_CHECK = page('Sign in', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label>
  <label><input type="checkbox" id="r"> Remember me</label><label><input type="checkbox" id="n"> Send me news and offers</label><button type="submit" id="go" disabled>Log in</button></form>
  <p><small>This site is protected by a captcha service and its privacy policy applies. Select all the offers you like in your account later.</small></p>`,
  `const go=document.getElementById('go');for(const id of ['u','p'])document.getElementById(id).addEventListener('input',()=>{go.disabled=!(document.getElementById('u').value&&document.getElementById('p').value);});
   document.getElementById('f').onsubmit=e=>{e.preventDefault();if(${OK})location.href='/home?r='+document.getElementById('r').checked+'&n='+document.getElementById('n').checked;};`);
// F3 and its neighbour
const SAYS = (words) => page('Sign in', FORM, `document.getElementById('f').onsubmit=e=>{e.preventDefault();document.getElementById('err').textContent=${JSON.stringify(words)};};`);
const REFUSED = page('Sorry', '<h1>We can\'t process your request right now</h1><p>Reference number 7f3a-0c21-99be. Please try again later.</p><a href="/form-to-refused">Back to sign in</a>');
const UNANSWERED = page('Approve', '<h1>We didn\'t hear from you</h1><p>We sent a sign-in request to your phone and got no answer.</p><button>Send another request</button><button>Sign in another way</button>');
// P2: after the user ID, a screen that waits for the phone and also offers "Try another way"
const ID_TO = (to) => page('Sign in', `<form id="f"><label>Email<input type="email" id="u" autocomplete="username"></label><button type="submit">Next</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)})location.href=${JSON.stringify(to)};};`);
const TAP = page('2-Step Verification', '<h1>Check your phone</h1><p>We sent a notification to your phone. Tap Yes on the notification to verify it\'s you.</p><button id="o">Try another way</button>',
  `document.getElementById('o').onclick=()=>{sessionStorage.other='pressed';location.href='/pw';};`);
const PASSKEY = page('Passkey', '<h1>Use your passkey to confirm it\'s really you</h1><p>Your device will ask for your fingerprint, face or screen lock.</p><button>Continue</button><button id="o">Try another way</button>',
  `document.getElementById('o').onclick=()=>{location.href='/pw';};`);
const PW_ONLY = page('Password', `<form id="f"><label>Password<input type="password" id="p" autocomplete="current-password"></label><button type="submit">Sign in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home';};`);

function serve(routes) {
  return new Promise(res => { const s = http.createServer((q, r) => { const u = new URL(q.url, 'http://x'); const h = routes(u);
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
  if (extra.then) setTimeout(extra.then, extra.after || 5000);
  const fill = await driver({op: 'fill', origins, secret: {username: USER, password: extra.password || PASS}, prefs: extra.prefs || {}, ...(extra.consult ? {consult: true} : {})});
  return {prep, fill};
};
async function tab(fn) { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await fn(b.contexts()[0].pages()[0]); } finally { await b.close(); } }
const stored = () => tab(async pg => { const u = pg.url(); let ss = {}; try { if (/^http/.test(u)) ss = await pg.evaluate(() => ({...sessionStorage})); } catch {} return {url: u, ss}; });

before(async () => {
  const sb = await serve(u => ({'/slider': SLIDER_DOC, '/tick': TICK_DOC})[u.pathname] || null);
  B = 'http://localhost:' + sb.address().port;          // another website than A (127.0.0.1)
  const sa = await serve(u => ({
    '/home': SIGNED_IN, '/pw': PW_ONLY,
    '/grid': DIALOG(GRID), '/slider-frame': DIALOG(SLIDER_FRAME(B + '/slider')), '/to-puzzle-page': TO('/puzzle-page'), '/puzzle-page': SLIDER_DOC,
    '/gate': GATE(''), '/gate-frame': GATE(B + '/tick'), '/plain': NOT_A_CHECK,
    '/new-place': SAYS('New login location detected, please check your email.'), '/check-both': SAYS('Please check your email and password and try again.'),
    '/form-to-refused': TO('/refused'), '/refused': REFUSED, '/form-to-unanswered': TO('/unanswered'), '/unanswered': UNANSWERED,
    '/id-tap': ID_TO('/tap'), '/tap': TAP, '/id-passkey': ID_TO('/passkey'), '/passkey': PASSKEY,
  })[u.pathname] || null);
  A = 'http://127.0.0.1:' + sa.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault175-'));
  cdpPort = 8700 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
  servers = [sa, sb];
});
after(() => { chrome.kill(); for (const s of servers) s.close(); });

test('H2: a picture puzzle by an unknown maker over the form after Log in is a human check, never a try; nothing in it is pressed; the box is emptied', async () => {
  const {fill} = await signin(A + '/grid', [A]);
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'site_wants_human_check'); assert.equal(fill.cleared, true);
  assert.equal((await stored()).url, 'about:blank');
});
test('H2: the same for a slider built from components inside a frame from another address', async () => {
  const {fill} = await signin(A + '/slider-frame', [A]);
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'site_wants_human_check');
});
test('H2: a wrong password on such a site is still a wrong password', async () => {
  const {fill} = await signin(A + '/grid', [A], {password: 'wrong'});
  assert.equal(fill.reason, 'site_rejected_user_id_or_password', JSON.stringify(fill));
});
test('H3, H4: a puzzle that takes the whole page is named as a human check page: after the password (never "signed in"), and before the form', async () => {
  const {fill} = await signin(A + '/to-puzzle-page', [A]);
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'site_shows_human_check_page');
  const st = await stored(); assert.equal(new URL(st.url).pathname, '/puzzle-page', 'the page stays for the owner'); assert.equal(st.ss.pressed, undefined, 'the slider was not touched');
  const prep = await driver({op: 'prepare', login_url: A + '/puzzle-page', origins: [A]});
  assert.equal(prep.ok, false, JSON.stringify(prep)); assert.equal(prep.reason, 'site_shows_human_check_page');
});
test('H1: an "I am human" box by an unknown maker that holds Log in is a human check (in the page, and in a frame from another address); never ticked', async () => {
  for (const p of ['/gate', '/gate-frame']) {
    const prep = await driver({op: 'prepare', login_url: A + p, origins: [A]});
    assert.equal(prep.ok, true, p + JSON.stringify(prep)); assert.equal(prep.step, 'check', p);
  }
  const fill = await driver({op: 'fill', origins: [A], secret: {username: USER, password: PASS}, prefs: {}});
  // 1.9.6: the check is waited for BEFORE anything is typed, so the run ends "refused" with nothing typed (before: the user ID and
  // password were typed, the button was waited for, the boxes were cleared, and the run ended "failed")
  assert.equal(fill.status, 'refused', JSON.stringify(fill)); assert.equal(fill.reason, 'site_wants_human_check'); assert.equal(fill.typed, false);
  const prep = await driver({op: 'prepare', login_url: A + '/gate', origins: [A]}); assert.equal(prep.step, 'check');
  const t0 = Date.now(), f2 = await driver({op: 'fill', origins: [A], secret: {username: USER, password: PASS}, prefs: {}});
  assert.equal(f2.reason, 'site_wants_human_check', JSON.stringify(f2)); assert.ok(Date.now() - t0 < 47000);
});
test('H1: when the owner ticks the box at the computer while the vault waits, it signs in', async () => {
  const {fill} = await signin(A + '/gate', [A], {after: 6000, then: () => tab(pg => pg.locator('#t').check()).catch(() => {})});
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill)); assert.equal(new URL((await stored()).url).pathname, '/home');
});
test('not a check: a line about a check service, "Remember me" and a news box, a button enabled by typing: signed in, no box ticked', async () => {
  const {prep, fill} = await signin(A + '/plain', [A]);
  assert.equal(prep.step, 'password', JSON.stringify(prep)); assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  assert.match((await stored()).url, /r=false&n=false$/);
});
test('F3: "New login location detected, please check your email." is an approval by e-mail, not a wrong password and not a try', async () => {
  let {fill} = await signin(A + '/new-place', [A]);
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'site_wants_email_approval'); assert.equal(fill.cleared, true);
  ({fill} = await signin(A + '/check-both', [A]));
  assert.equal(fill.reason, 'site_rejected_user_id_or_password', '"check your email and password" is still a wrong password: ' + JSON.stringify(fill));
});
test('H5, P1: a refusal page, and "We didn\'t hear from you", after the password are never "signed in" and never a try', async () => {
  let {fill} = await signin(A + '/form-to-refused', [A]);
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'site_had_a_problem');
  ({fill} = await signin(A + '/form-to-unanswered', [A]));
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'another_screen_after_password');
  ({fill} = await signin(A + '/form-to-unanswered', [A], {consult: true}));
  assert.equal(fill.status, 'unknown_screen', JSON.stringify(fill));
});
test('P2: on a screen that waits for the phone nothing is pressed, not "Try another way"; on a passkey prompt it still is', async () => {
  let {fill} = await signin(A + '/id-tap', [A]);
  assert.equal(fill.status, 'refused', JSON.stringify(fill)); assert.equal(fill.typed, false);
  const st = await stored(); assert.equal(new URL(st.url).pathname, '/tap'); assert.equal(st.ss.other, undefined, '"Try another way" was not pressed');
  ({fill} = await signin(A + '/id-passkey', [A]));
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});
