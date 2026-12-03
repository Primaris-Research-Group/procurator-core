'use strict';
// 1.7.10 (Nov 27, sandbox batch 9 and the two Verizon gaps). Built on the 1.7.9 test's pages. Earlier note: after the password, a site asks WHERE to send its one-time code (MyChart Central: "How would you like to receive
// the code?" with "Text to my phone" / "Send to my email"; Verizon: "Select how you want to verify", a list of masked numbers,
// "Remember verification on this device", "Send notification"). The driver reads the ways, presses nothing, and answers
// needs_choice; the owner chooses on the phone page; the driver presses exactly that way once. Invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_7_9.test.cjs
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const USER = 'owner@example.com', PASS = 'Right-Pass-123';
let A, chrome, cdpPort, dir, servers = [];
const page = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>${script}</script></body></html>`;
const OK = `document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)}`;
const SIGNED_IN = page('Your account', '<h1>Hi Owner</h1><a href="/signout">Sign out</a>');
const TO = (to) => page('Sign in', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label><button type="submit">Log in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(${OK})location.href=${JSON.stringify(to)};};`);
const sent = (kind, to) => `sessionStorage.sent=(sessionStorage.sent||'')+${JSON.stringify(kind)}+';';location.href=${JSON.stringify(to)};`;
// MyChart Central's shape: each way is a button that sends at once
const BUTTONS = page('Extra Security', `<h1>Verify your identity</h1><p>You will now be required to enter a one-time use security code to verify your identity. <a href="/learn">Learn more</a></p>
  <h2>How would you like to receive the code?</h2><button id="t">Text to my phone</button><button id="m">Send to my email</button>
  <p>Message and data rates may apply.</p><a href="/terms">Terms and Conditions</a> <a href="/privacy">Privacy Policy</a>`,
  `document.getElementById('t').onclick=()=>{${sent('text', '/code')}};document.getElementById('m').onclick=()=>{${sent('email', '/code')}};`);
// Verizon's shape: a list to pick from, remember-this-device choices, and one send button
const RADIOS = page('Verify', `<h1>Let's make sure it's you</h1><p>Looks like you're using a new device.</p><h2>Select how you want to verify</h2>
  <label><input type="radio" name="d" value="t"> Text (***) ***-4417</label>
  <fieldset><label><input type="radio" name="r" value="y" checked> Remember verification on this device</label><label><input type="radio" name="r" value="n"> Don't remember this device</label></fieldset>
  <button id="s">Send notification</button>`,
  `document.getElementById('s').onclick=()=>{const c=document.querySelector('input[name=d]:checked');sessionStorage.remember=document.querySelector('input[name=r]:checked').value;if(c){${sent('text', '/code')}}};`);
const CODE_TRUST = page('Enter code', `<h1>Enter the code we sent</h1><form id="f"><input id="c" autocomplete="one-time-code" inputmode="numeric">
  <label><input type="checkbox" id="trust" checked> Remember this device</label><button type="submit">Verify</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('c').value==='482913'){sessionStorage.trust=document.getElementById('trust').checked?'yes':'no';location.href='/home';}};`);
const SHARED = page('Northwind Family Practice', `<h1>Northwind Family Practice</h1><p>Open Monday to Friday.</p><button id="go">Log in with the Larkspur account</button>
  <a href="/join">Sign up today</a> <a href="/pay">Pay a bill without logging in</a>`, `document.getElementById('go').onclick=()=>{location.href='/to-home';};`);
const APP = page('Extra Security', `<h1>Verify your identity</h1><h2>How would you like to receive the code?</h2><button id="a">Send a notification to my app</button><button id="t">Text to my phone</button>`,
  `document.getElementById('a').onclick=()=>{${sent('push', '/wait')}};document.getElementById('t').onclick=()=>{${sent('text', '/code-trust')}};`);
const WAIT = page('Check your phone', `<h1>Check your phone</h1><p>We sent a notification to your app. Tap Yes to approve the sign-in.</p>`, `setTimeout(()=>{location.href='/home';},4000);`);
const CODE = page('Enter code', `<h1>Enter your code</h1><form id="f"><input id="c" autocomplete="one-time-code" inputmode="numeric"><button type="submit">Verify</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('c').value==='482913')location.href='/home';};`);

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
  const sa = await serve(u => ({'/home': SIGNED_IN, '/code': CODE, '/buttons': BUTTONS, '/radios': RADIOS, '/to-buttons': TO('/buttons'), '/to-radios': TO('/radios'), '/code-trust': CODE_TRUST, '/to-trust': TO('/code-trust'), '/shared': SHARED, '/to-home': TO('/home'), '/app': APP, '/to-app': TO('/app'), '/wait': WAIT})[u.pathname] || null);
  A = 'http://127.0.0.1:' + sa.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault1710-'));
  cdpPort = 9000 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
  servers = [sa];
});
after(() => { chrome.kill(); for (const s of servers) s.close(); });

test('a code screen with "Remember this device" ticked by the site: unticked unless the owner chose it; ticked when chosen', async () => {
  const fill = await signin(A + '/to-trust');
  assert.equal(fill.status, 'needs_code', JSON.stringify(fill));
  const code = await driver({op: 'code', origins: [A], prefs: {}, secret: {code: '482913'}});
  assert.equal(code.status, 'signed_in', JSON.stringify(code)); assert.equal((await stored()).ss.trust, 'no');
  await signin(A + '/to-trust');
  const code2 = await driver({op: 'code', origins: [A], prefs: {remember_device: true}, secret: {code: '482913'}});
  assert.equal(code2.status, 'signed_in', JSON.stringify(code2)); assert.equal((await stored()).ss.trust, 'yes');
});
test('"Log in with the Larkspur account", the only way in on a practice page, is pressed; sign-up and pay-a-bill are not', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/shared', origins: [A]});
  assert.ok(prep.ok, JSON.stringify(prep));
  const fill = await driver({op: 'fill', origins: [A], secret: {username: USER, password: PASS}, prefs: {}});
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill)); assert.match((await stored()).url, /\/home$/);
});
test('a way the owner approves in an app: nothing pressed on the waiting screen, signed in once approved', async () => {
  const fill = await signin(A + '/to-app');
  assert.equal(fill.status, 'needs_choice', JSON.stringify(fill));
  const way = fill.choices.find(w => /notification/i.test(w.label)); assert.ok(way, JSON.stringify(fill.choices));
  const ch = await driver({op: 'choose', origins: [A], prefs: {}, choice: {kind: way.kind, label: way.label}});
  assert.equal(ch.status, 'signed_in', JSON.stringify(ch)); assert.equal((await stored()).ss.sent, 'push;', 'one send, the one chosen');
});
