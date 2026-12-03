'use strict';
// 1.7.14 (Nov 28, Verizon, fourth run: the choice was read and pressed, Verizon moved to another of its addresses, and the choose
// step answered "wrong address" and blanked the tab). After a choice the page may land anywhere; only typing is bound to the saved
// addresses. Before, 1.7.13 (Nov 28, Verizon, third run: 1.7.12 read NO way on the live page, whose markup is not known). Three more ways a site
// may build that screen, and the log line that says what a screen is made of when nothing is read. Before, 1.7.12 (Nov 28, Verizon live on the Mac: a DROPDOWN of numbers, remember choices none selected, a grey Send button, and a site menu
// whose items were taken for ways). The other shapes a site may use are here too. Built on the 1.7.9 test's pages. Earlier note: after the password, a site asks WHERE to send its one-time code (MyChart Central: "How would you like to receive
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
let A, B, chrome, cdpPort, dir, servers = [];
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
const MENU = `<header><nav><button>Mobile</button><button>Verizon One Mobile + Home</button><button>Bring your phone</button><a href="/shop">Shop phones</a></nav></header>`;
const COOKIE = `<div id="cookie-banner" style="position:fixed;bottom:0;left:0;right:0;background:#000;color:#fff;padding:8px">We use technologies to collect information. <button>Close</button></div>`;
// As read from the owner's screenshot of Nov 28 (names invented): a dropdown, two round choices with none selected, a grey button.
const DROP = page('Sign in', MENU + `<main><div class="card"><h1>Sign in</h1><h2>Let's make sure it's you.</h2><p>Looks like you're using a new device or your activity requires verification.</p>
  <p>You entered</p><p><b>555-010-4417</b></p><a href="/edit">Edit</a>
  <div><label for="dest">Select how you want to verify</label><div class="field"><select id="dest"><option value="a">Number ending in 4417</option><option value="b">Number ending in 0199</option></select></div></div>
  <div><label><input type="radio" name="rem" value="y"> Remember verification on this device</label><label><input type="radio" name="rem" value="n"> Don't remember this device</label></div>
  <div><button id="send" disabled>Send notification</button></div><a href="/cancel">Cancel</a></div></main>` + COOKIE,
  `const b=document.getElementById('send');document.querySelectorAll('input[name=rem]').forEach(r=>r.onchange=()=>{b.disabled=false;});
   b.onclick=()=>{const s=document.getElementById('dest');sessionStorage.remember=document.querySelector('input[name=rem]:checked').value;sessionStorage.sent=(sessionStorage.sent||'')+s.options[s.selectedIndex].text+';';location.href='/code';};`);
// A drawn dropdown: its rows exist only while it is open, and are drawn at the end of the page.
const DRAWN = page('Verify', MENU + `<main><section><h2>Verify your identity</h2><p>Choose how you want to receive your code</p>
  <button id="dd" aria-haspopup="listbox" aria-expanded="false">Choose a method</button><button id="go">Send code</button></section></main>`,
  `const dd=document.getElementById('dd');let pick='';dd.onclick=()=>{const openNow=dd.getAttribute('aria-expanded')==='true';document.querySelectorAll('#pop').forEach(x=>x.remove());dd.setAttribute('aria-expanded',String(!openNow));
     if(openNow)return;const ul=document.createElement('ul');ul.id='pop';ul.setAttribute('role','listbox');
     for(const t of ['Text (***) ***-4417','Email j***@example.com']){const li=document.createElement('li');li.setAttribute('role','option');li.tabIndex=0;li.textContent=t;li.onclick=()=>{pick=t;dd.textContent=t;dd.setAttribute('aria-expanded','false');ul.remove();};ul.appendChild(li);}
     document.body.appendChild(ul);};
   document.getElementById('go').onclick=()=>{if(!pick)return;sessionStorage.sent=(sessionStorage.sent||'')+pick+';';location.href='/code';};`);
// Rows a person taps, no buttons.
const ROWS = page('Verify', MENU + `<main><h2>Where should we send your code?</h2><ul><li tabindex="0" id="r1">Text a code to (***) ***-4417</li><li tabindex="0" id="r2">Email a code to j***@example.com</li></ul>
  <button>Use a passkey instead</button></main>`,
  `for(const [id,k] of [['r1','text'],['r2','email']])document.getElementById(id).onclick=()=>{sessionStorage.sent=(sessionStorage.sent||'')+k+';';location.href='/code';};`);
// Only a passkey in the part that asks; the site menu has "Mobile". Not a list of ways.
const NOWAYS = page('Verify', MENU + `<main><h2>How would you like to verify?</h2><button>Use a passkey</button><a href="/help">Learn more about text messages</a></main>`);
// Two steps: the method, then which number. And a menu button whose rows are menu items.
const TWO1 = page('Verify', MENU + `<main><h2>Confirm it's you</h2><p>How would you like to receive the code?</p><button id="t">Text message</button><button id="e">Email</button></main>`,
  `document.getElementById('t').onclick=()=>{location.href='/two2';};document.getElementById('e').onclick=()=>{sessionStorage.sent=(sessionStorage.sent||'')+'email;';location.href='/code';};`);
const TWO2 = page('Verify', MENU + `<main><form id="f"><h2>Which number should we text?</h2><label><input type="radio" name="n" value="4417"> (***) ***-4417</label><label><input type="radio" name="n" value="0199"> (***) ***-0199</label><button type="submit">Continue</button></form></main>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();const r=document.querySelector('input[name=n]:checked');if(!r)return;sessionStorage.sent=(sessionStorage.sent||'')+r.value+';';location.href='/code';};`);
const MENUBTN = page('Verify', MENU + `<main><section><h2>Where should we send your code?</h2><button id="dd" aria-haspopup="menu" aria-expanded="false">Select</button><div id="pop" role="menu" hidden><div role="menuitem" tabindex="0">Text ***-4417</div><div role="menuitem" tabindex="0">Call ***-4417</div></div><button id="go" disabled>Next</button></section></main>`,
  `const dd=document.getElementById('dd'),pop=document.getElementById('pop'),go=document.getElementById('go');let pick='';dd.onclick=()=>{pop.hidden=!pop.hidden;dd.setAttribute('aria-expanded',String(!pop.hidden));};
   pop.querySelectorAll('[role=menuitem]').forEach(m=>m.onclick=()=>{pick=m.textContent;dd.textContent=pick;pop.hidden=true;dd.setAttribute('aria-expanded','false');go.disabled=false;});
   go.onclick=()=>{sessionStorage.sent=(sessionStorage.sent||'')+pick+';';location.href='/code';};`);
const CARD = (control, script) => page('Sign in', MENU + `<div id="app" class="cookie-consent-enabled"><main><form onsubmit="return false"><header><h1>Sign in</h1></header><h2>Let's make sure it's you.</h2><p>You entered</p><p><b>555-010-4417</b></p>
  <div class="grp"><label>Select how you want to verify</label>${control}</div>
  <div><label><input type="radio" name="rem" value="y"> Remember verification on this device</label><label><input type="radio" name="rem" value="n"> Don't remember this device</label></div>
  <div><button id="send" type="button" disabled>Send notification</button></div><a href="/cancel">Cancel</a></form></main></div>` + COOKIE,
  `const b=document.getElementById('send');document.querySelectorAll('input[name=rem]').forEach(r=>r.onchange=()=>{b.disabled=false;});
   b.onclick=()=>{sessionStorage.remember=document.querySelector('input[name=rem]:checked').value;sessionStorage.sent=(sessionStorage.sent||'')+window.picked()+';';location.href='/code';};` + script);
// the browser's own dropdown kept see-through above the site's own drawing; the page's wrapper is named after cookies
const SEETHRU = CARD(`<div style="position:relative;width:260px;height:36px"><div class="fake" style="border:1px solid #000;height:34px">Number ending in 4417</div><select id="dest" style="position:absolute;inset:0;opacity:0;width:100%;height:100%"><option value="">Number ending in 4417</option><option value="b">Number ending in 0199</option></select></div>`,
  `window.picked=()=>{const s=document.getElementById('dest');return s.options[s.selectedIndex].text;};`);
// a drawn dropdown with no roles at all: only the shown destination can be read
const NOROLES = CARD(`<div class="dropdown" id="dd"><span class="value">Number ending in 4417</span><i class="chev"></i></div>`, `window.picked=()=>document.querySelector('#dd .value').textContent;`);
// the dropdown lives inside a component's shadow root
const SHADOW = CARD(`<x-drop id="xd"></x-drop>`, `const r=document.getElementById('xd').attachShadow({mode:'open'});r.innerHTML='<select id="dest"><option value="a">Number ending in 4417</option><option value="b">Number ending in 0199</option></select>';window.picked=()=>{const s=r.getElementById('dest');return s.options[s.selectedIndex].text;};`);
// the whole card sits inside what would be taken for furniture
const INASIDE = SEETHRU.replace('<main>', '<aside>').replace('</main>', '</aside>');
// The site sends its request to an app. The wait screen is on the sign-in address; once the phone approves, the browser goes to
// the site's OTHER address (the account site), which is not one of the login's saved addresses.
const GO = (to) => page('Sign in', MENU + `<main><h2>Let's make sure it's you.</h2><label for="dest">Select how you want to verify</label><select id="dest"><option value="a">Number ending in 4417</option></select>
  <div><label><input type="radio" name="rem" value="y"> Remember verification on this device</label><label><input type="radio" name="rem" value="n"> Don't remember this device</label></div>
  <button id="send" disabled>Send notification</button></main>`,
  `const b=document.getElementById('send');document.querySelectorAll('input[name=rem]').forEach(r=>r.onchange=()=>{b.disabled=false;});b.onclick=()=>{location.href='/wait2?to='+encodeURIComponent(${JSON.stringify(to)});};`);
const WAIT2 = page('Approve', `<h1>Check your phone</h1><p>We sent a notification to your device. Approve the sign-in to continue.</p>`,
  `setTimeout(()=>{location.href=window.__B+new URLSearchParams(location.search).get('to');},2500);`);
const ACCOUNT_PLAIN = page('My account', MENU + `<main><h1>Welcome back</h1><p>Your bill is ready.</p><a href="/bill">View bill</a></main>`);
const ELSE_CODE = page('Enter code', `<h1>Enter your code</h1><form><input id="c" autocomplete="one-time-code" inputmode="numeric"><button type="submit">Verify</button></form>`);
const ELSE_LOGIN = page('Sign in', `<form><label>Email<input type="email"></label><label>Password<input type="password"></label><button type="submit">Log in</button></form>`);
const CODE = page('Enter code', `<h1>Enter your code</h1><form id="f"><input id="c" autocomplete="one-time-code" inputmode="numeric"><button type="submit">Verify</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('c').value==='482913')location.href='/home';};`);

function serve(routes) {
  return new Promise(res => { const s = http.createServer((q, r) => { const u = new URL(q.url, 'http://x'); const h = routes(u);
    r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
}
function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A + ',' + B}});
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
  const sb = await serve(u => ({'/account': ACCOUNT_PLAIN, '/home': SIGNED_IN, '/code': ELSE_CODE, '/login': ELSE_LOGIN})[u.pathname]);
  B = 'http://127.0.0.1:' + sb.address().port;
  const sa = await serve(u => ({'/wait2': WAIT2.replace('window.__B', JSON.stringify(B)), '/go-account': GO('/account'), '/to-go-account': TO('/go-account'), '/go-home': GO('/home'), '/to-go-home': TO('/go-home'), '/go-code': GO('/code'), '/to-go-code': TO('/go-code'), '/go-login': GO('/login'), '/to-go-login': TO('/go-login'),'/home': SIGNED_IN, '/code': CODE, '/buttons': BUTTONS, '/radios': RADIOS, '/two1': TWO1, '/to-two1': TO('/two1'), '/two2': TWO2, '/menubtn': MENUBTN, '/to-menubtn': TO('/menubtn'), '/inaside': INASIDE, '/to-inaside': TO('/inaside'), '/seethru': SEETHRU, '/to-seethru': TO('/seethru'), '/noroles': NOROLES, '/to-noroles': TO('/noroles'), '/shadow': SHADOW, '/to-shadow': TO('/shadow'), '/drop': DROP, '/to-drop': TO('/drop'), '/drawn': DRAWN, '/to-drawn': TO('/drawn'), '/rows': ROWS, '/to-rows': TO('/rows'), '/noways': NOWAYS, '/to-noways': TO('/noways'), '/to-buttons': TO('/buttons'), '/to-radios': TO('/radios'), '/code-trust': CODE_TRUST, '/to-trust': TO('/code-trust'), '/shared': SHARED, '/to-home': TO('/home'), '/app': APP, '/to-app': TO('/app'), '/wait': WAIT})[u.pathname] || null);
  A = 'http://127.0.0.1:' + sa.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault1714-'));
  cdpPort = 9000 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
  servers = [sa, sb];
});
after(() => { chrome.kill(); for (const s of servers) s.close(); });

const choose = () => driver({op: 'choose', origins: [A], prefs: {}, choice: {kind: 'text', label: 'Number ending in 4417'}});
test('after the choice the owner approves on the phone and the site lands on its other address: signed in, the tab is left as it is', async () => {
  const fill = await signin(A + '/to-go-account');
  assert.equal(fill.status, 'needs_choice', JSON.stringify(fill));
  const ch = await choose();
  assert.equal(ch.status, 'signed_in', JSON.stringify(ch));
  assert.equal((await stored()).url, B + '/account', 'not blanked');
});
test('the same with a Sign out control on the landing page', async () => {
  await signin(A + '/to-go-home');
  const ch = await choose();
  assert.equal(ch.status, 'signed_in', JSON.stringify(ch)); assert.equal((await stored()).url, B + '/home');
});
test('a code box on an address that is not saved is still refused, named, and the tab is not blanked', async () => {
  await signin(A + '/to-go-code');
  const ch = await choose();
  assert.deepEqual([ch.status, ch.reason, ch.origin, ch.cleared], ['refused', 'wrong_address', B, true], JSON.stringify(ch));
  assert.equal((await stored()).url, B + '/code');
});
test('a sign-in form on another address after the choice is never "signed in"', async () => {
  await signin(A + '/to-go-login');
  const ch = await choose();
  assert.deepEqual([ch.status, ch.reason], ['failed', 'another_screen_after_choice'], JSON.stringify(ch));
});
