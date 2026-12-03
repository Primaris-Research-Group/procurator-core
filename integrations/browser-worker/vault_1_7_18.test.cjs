'use strict';
// 1.7.18 (Nov 30 night, pet insurance on the PC, twice: the vault answered "signed in" while the page showed "Please verify your identity.
// Send code via: Text (XXX-XXX-0142) / Email [Submit]"). The driver judged the page about a second after the password box went away,
// on the page the site shows on its way to that screen; the screen that asks came a moment later. Now the page is watched until it
// settles (or a screen that asks shows) before anything is called signed in. Invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_7_18.test.cjs
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const USER = 'owner@example.com', PASS = 'Right-Pass-123';
let A, chrome, cdpPort, dir, server;
const page = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>${script}</script></body></html>`;
const OK = `document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)}`;
const TO = (to) => page('Log In', `<form id="f"><label>User ID<input type="text" id="u" name="userid"></label><label>Password<input type="password" id="p"></label><button type="submit">Log In</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(${OK})location.href=${JSON.stringify(to)};};`);
// pet insurance's shape, as read from the owner's screenshot (number and address invented)
const VERIFY_BODY = `<main><form id="v" onsubmit="return false"><h1>Please verify your identity</h1><p>Send code via:</p>
  <label><input type="radio" name="via" value="text" checked> Text (XXX-XXX-0142)</label>
  <label><input type="radio" name="via" value="email"> Email (j***@example.com)</label>
  <button id="go" type="submit">Submit</button></form></main>`;
const VERIFY_SCRIPT = `document.getElementById('go').onclick=()=>{sessionStorage.sent=(sessionStorage.sent||'')+document.querySelector('input[name=via]:checked').value+';';location.href='/code';};`;
const VERIFY = page('Verify', VERIFY_BODY, VERIFY_SCRIPT);
// the page on the way there: no box, no spinner, no "loading" words; it moves on by itself
const LANDING = page('My Account', `<header><a href="/">Home</a></header><main><h1>Welcome back</h1><p>Your policies are on their way.</p></main>`,
  `setTimeout(()=>{location.href='/verify';},1500);`);
// a one-page app: the same address draws the question a moment later
const SPA = page('My Account', `<div id="app"><main><h1>Welcome back</h1><p>Your policies are on their way.</p></main></div>`,
  `setTimeout(()=>{document.getElementById('app').innerHTML=${JSON.stringify(VERIFY_BODY)};${VERIFY_SCRIPT}},1500);`);
// (a) the verify screen comes several seconds later
const LANDING4 = LANDING.replace('},1500);', '},4000);');
// (b) the account page itself, with Log Out in its header, and the question in a dialog over it
const MODAL = page('My Account', `<header><a href="/">Home</a> <a href="/signout">Log Out</a></header><main><h1>Welcome back</h1><p>Two policies.</p></main>
  <div class="overlay"><div role="dialog" aria-modal="true" class="modal">${VERIFY_BODY}</div></div>`, VERIFY_SCRIPT);
// (b') the same drawn a moment after the account page
const MODAL_LATE = page('My Account', `<header><a href="/">Home</a> <a href="/signout">Log Out</a></header><main><h1>Welcome back</h1><p>Two policies.</p></main><div id="m"></div>`,
  `setTimeout(()=>{document.getElementById('m').innerHTML='<div role="dialog" aria-modal="true">'+${JSON.stringify(VERIFY_BODY)}+'</div>';${VERIFY_SCRIPT}},2000);`);
// (b'') a dialog with no role at all, a plain box over the page
const MODAL_PLAIN = MODAL.replace('<div role="dialog" aria-modal="true" class="modal">', '<div class="modal-box" style="position:fixed;top:10%;left:20%;background:#fff;z-index:9">');
const CODE = page('Enter code', `<h1>Enter the code we sent</h1><form id="f"><input id="c" autocomplete="one-time-code" inputmode="numeric"><button type="submit">Verify</button></form>`);
const HOME = page('Your account', '<h1>Hi Owner</h1><p>Two policies.</p><a href="/signout">Log out</a>');
// a site whose account page takes a moment and then stays: still signed in
const SLOWHOME = page('My Account', `<div id="app"><p>Welcome</p></div>`, `setTimeout(()=>{document.getElementById('app').innerHTML='<h1>Hi Owner</h1><a href="/signout">Log out</a>';},1200);`);

function serve(routes) {
  return new Promise(res => { const s = http.createServer((q, r) => { const u = new URL(q.url, 'http://x'); const h = routes(u);
    r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
}
function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
const signin = async (url) => {
  const prep = await driver({op: 'prepare', login_url: url, origins: [A]});
  assert.ok(prep.ok, JSON.stringify(prep));
  return driver({op: 'fill', origins: [A], secret: {username: USER, password: PASS}, prefs: {}});
};
async function tab(fn) { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await fn(b.contexts()[0].pages()[0]); } finally { await b.close(); } }
const stored = () => tab(async pg => { let ss = {}; try { ss = await pg.evaluate(() => ({...sessionStorage})); } catch {} return {url: pg.url(), ss}; });

before(async () => {
  server = await serve(u => ({'/to-landing': TO('/landing'), '/landing': LANDING, '/verify': VERIFY, '/to-spa': TO('/spa'), '/spa': SPA, '/code': CODE,
    '/to-home': TO('/home'), '/to-landing4': TO('/landing4'), '/landing4': LANDING4, '/to-modal': TO('/modal'), '/modal': MODAL,
    '/to-modal-late': TO('/modal-late'), '/modal-late': MODAL_LATE, '/to-modal-plain': TO('/modal-plain'), '/modal-plain': MODAL_PLAIN, '/home': HOME, '/to-slowhome': TO('/slowhome'), '/slowhome': SLOWHOME})[u.pathname]);
  A = 'http://127.0.0.1:' + server.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault1718-'));
  cdpPort = 9300 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
});
after(() => { chrome.kill(); server.close(); });

const kinds = out => (out.choices || []).map(c => c.kind).join(',');
test('pet insurance: the verify screen comes a moment after a plain landing page: needs_choice, never signed in, nothing sent', async () => {
  const out = await signin(A + '/to-landing');
  assert.equal(out.status, 'needs_choice', JSON.stringify(out));
  assert.equal(kinds(out), 'text,email');
  const s = await stored();
  assert.equal(s.url, A + '/verify'); assert.equal(s.ss.sent, undefined, 'Submit was not pressed');
});
test('the same on a one-page app (the address stays, the question is drawn later)', async () => {
  const out = await signin(A + '/to-spa');
  assert.equal(out.status, 'needs_choice', JSON.stringify(out));
  assert.equal(kinds(out), 'text,email');
});
for (const [name, url] of [['four seconds later', '/to-landing4'], ['in a dialog over the account page (Log Out in its header)', '/to-modal'],
  ['in a dialog drawn two seconds after the account page', '/to-modal-late'], ['in a plain box over the account page', '/to-modal-plain']])
  test('pet insurance, the verify screen ' + name + ': needs_choice, never signed in', async () => {
    const out = await signin(A + url);
    assert.equal(out.status, 'needs_choice', JSON.stringify(out));
    assert.equal(kinds(out), 'text,email');
    assert.equal((await stored()).ss.sent, undefined, 'Submit was not pressed');
  });
test('the owner\'s choice is pressed once on that screen: the code screen follows', async () => {
  await signin(A + '/to-landing');
  const ch = await driver({op: 'choose', origins: [A], prefs: {}, choice: {kind: 'text', label: 'Text (XXX-XXX-0142)'}});
  assert.equal(ch.status, 'needs_code', JSON.stringify(ch));
  assert.equal((await stored()).ss.sent, 'text;');
});
test('the owner\'s choice on the dialog over the account page: pressed once, the code screen follows', async () => {
  await signin(A + '/to-modal');
  const ch = await driver({op: 'choose', origins: [A], prefs: {}, choice: {kind: 'email', label: 'Email (j***@example.com)'}});
  assert.equal(ch.status, 'needs_code', JSON.stringify(ch));
  assert.equal((await stored()).ss.sent, 'email;');
});
test('an account page is still signed in, also one that draws itself a moment late', async () => {
  const a = await signin(A + '/to-home');
  assert.equal(a.status, 'signed_in', JSON.stringify(a));
  const b = await signin(A + '/to-slowhome');
  assert.equal(b.status, 'signed_in', JSON.stringify(b));
});
