'use strict';
// 1.7.27 (Dec 3, 2026; ALDI's sign-in page on the Mac). That page is built with Salesforce's Lightning runtime, whose shadow roots
// throw when asked for an element by its id ('Disallowed method "getElementById" on ShadowRoot.'). The vault's sign-in map
// (signin_map.cjs: OUTLINE, what the sign-in agent may see of a page, and RESOLVE, which finds the item a map points to) asked
// exactly that for every control named by reference (aria-labelledby). Both failed on such a page, and the vault driver takes a
// failed outline as "nothing there", so a map had nothing to go by and said nothing about why. A name given by reference is
// now looked up in the control's own tree with querySelector, and the lookup cannot throw.
// The lab page forbids the calls on the browser's own shadow roots, in the runtime's words. Invented account only. The same
// functions were also run, in the lab only, on a page built with the real runtime (lwc 6.7.2, synthetic shadow): both failed
// before the fix with the Mac's exact words and both work after it.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_7_27.test.cjs
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');
const SM = require('./signin_map.cjs');

const USER = 'owner@example.com', PASS = 'Right-Pass-123';
let A, chrome, cdpPort, dir, server;
const FORBID = `for(const name of ['getElementById','getSelection','cloneNode','append','prepend'])
  Object.defineProperty(ShadowRoot.prototype,name,{configurable:true,value(){throw new Error('Disallowed method "'+name+'" on ShadowRoot.');}});`;
// Two tabs named by reference; the second opens the form. Everything sits in one shadow root.
const LOGIN = `<!doctype html><html><head><meta charset="utf-8"><title>Login</title></head><body><div id="main"></div><script>
${FORBID}
const host=document.createElement('x-login');document.getElementById('main').appendChild(host);
const root=host.attachShadow({mode:'open'});
root.innerHTML=\`<h1>Login</h1><div role="tablist">
  <button type="button" role="tab" aria-labelledby="t1" aria-selected="true"><span id="t1">Create account</span></button>
  <button type="button" role="tab" id="back" aria-labelledby="t2" aria-selected="false"><span id="t2">Welcome back</span></button></div>
  <form id="f" hidden><h2>Sign in to your account</h2>
    <label for="u">Email address</label><input id="u" type="email" name="email">
    <label for="p">Password</label><input id="p" type="password" name="pw">
    <span id="showname">Show password</span><button type="button" aria-labelledby="showname">*</button>
    <button type="submit">Sign in</button></form>\`;
root.querySelector('#back').addEventListener('click',()=>{sessionStorage.tabs=String(Number(sessionStorage.tabs||0)+1);root.querySelector('#f').hidden=false;});
root.querySelector('#f').addEventListener('submit',e=>{e.preventDefault();sessionStorage.signs=String(Number(sessionStorage.signs||0)+1);
  if(root.querySelector('#u').value===${JSON.stringify(USER)}&&root.querySelector('#p').value===${JSON.stringify(PASS)})location.href='/home';else sessionStorage.bad='1';});
</script></body></html>`;
const HOME = '<!doctype html><html><head><meta charset="utf-8"><title>Your account</title></head><body><h1>Hi Owner</h1><p>Two orders.</p><a href="/signout">Log out</a></body></html>';

function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
async function tab(fn) { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await fn(b.contexts()[0].pages()[0]); } finally { await b.close(); } }

before(async () => {
  server = await new Promise(res => { const s = http.createServer((q, r) => { const h = {'/login': LOGIN, '/home': HOME}[new URL(q.url, 'http://x').pathname];
    r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
  A = 'http://127.0.0.1:' + server.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault1727-'));
  cdpPort = 9300 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
});
after(() => { chrome.kill(); server.close(); try { fs.rmSync(dir, {recursive: true, force: true}); } catch {} });

test('the lab page does what the Mac met: its shadow root throws when asked for an element by its id', async () => {
  const said = await tab(async pg => { await pg.goto(A + '/login');
    return pg.evaluate(() => { try { document.querySelector('x-login').shadowRoot.getElementById('u'); return 'no error'; } catch (e) { return e.message; } }); });
  assert.equal(said, 'Disallowed method "getElementById" on ShadowRoot.');
});
test('the outline of such a page lists its controls with the names given by reference, on the first view and with the form open', async () => {
  const first = await tab(async pg => { await pg.goto(A + '/login'); return pg.evaluate(SM.OUTLINE, {mask: ''}); });
  assert.ok(first && Array.isArray(first.controls), 'the outline is there');
  assert.deepEqual(first.controls.map(c => c.label).sort(), ['Create account', 'Welcome back']);
  const open = await tab(async pg => { await pg.evaluate(() => document.querySelector('x-login').shadowRoot.querySelector('#back').click()); return pg.evaluate(SM.OUTLINE, {mask: ''}); });
  const labels = open.controls.map(c => c.label);
  for (const want of ['Email address', 'Password', 'Show password', 'Sign in', 'Welcome back']) assert.ok(labels.includes(want), want + ' in ' + JSON.stringify(labels));
});
test('an item a sign-in map points to by its name is found on such a page', async () => {
  const r = await tab(async pg => { await pg.goto(A + '/login'); return pg.evaluate(SM.RESOLVE, {loc: {tag: 'button', role: 'tab', label: 'Welcome back'}, token: 't'}); });
  assert.equal(r.found, 1, JSON.stringify(r)); assert.equal(r.label, 'Welcome back');
});
test('a whole sign-in on such a page: the tab is pressed once, the two boxes are filled, Sign in is pressed once', async () => {
  await tab(async pg => { await pg.goto(A + '/home'); await pg.evaluate(() => sessionStorage.clear()); });
  const prep = await driver({op: 'prepare', login_url: A + '/login', origins: [A]});
  assert.ok(prep.ok, JSON.stringify(prep));
  const out = await driver({op: 'fill', origins: [A], secret: {username: USER, password: PASS}, prefs: {}});
  assert.equal(out.status, 'signed_in', JSON.stringify(out));
  const s = await tab(async pg => ({url: pg.url(), ss: await pg.evaluate(() => ({...sessionStorage}))}));
  assert.equal(s.url, A + '/home'); assert.deepEqual(s.ss, {tabs: '1', signs: '1'});
  assert.ok(!JSON.stringify(out).includes(PASS), 'the password is not in the answer');
});
