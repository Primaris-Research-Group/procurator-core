'use strict';
// 1.9.5 (Dec 24, 2026; an electronics shop on the PC: five refusals in a row, nothing typed). The shop's sign-in address carries a
// token it makes anew at every visit (/identity/signin?token=tid:…), read live that evening: its entry address hands out a new
// token each time, and the same address with an older token, or with none, answers "Sorry, something went wrong. Let's try that
// again." with no form. Saved with the login, such an address is an old token by the next visit, so the fresh tab the vault loads
// for itself is that error page, while the owner has the real form open in the same browser.
// `here`: prepare runs on THE PAGE AS IT IS. Nothing is loaded. Every check a fresh page gets still applies. A page on an address
// that is not among the login's own is refused unless the machine passes `any_address` (its owner's switch); then that one
// address is reported back (off_list) for the owner's approval, and only it is added.
// The pages are invented: a shop with that token behaviour (A), a second sign-in address (B), and an address that is not a test
// address at all (C, plain http).
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_9_5_here.test.cjs
const {test, before, after, beforeEach} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const USER = 'owner@example.com', PASS = 'Right-Pass-123';
let A, B, C, chrome, cdpPort, dir, servers = [];
let TOKEN = '', issued = 0;
const HITS = [];
const html = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>${script}</script></body></html>`;
const HOME = html('Shop', `<header><a href="/identity/global/signin" id="si">Sign In</a> <a href="/cart">Cart</a></header><main><h1>Deals of the day</h1><p>Laptops, phones and more.</p></main>`);
const SORRY = html('Shop', `<main><h1>Sorry, something went wrong.</h1><p>Let's try that again.</p><button onclick="history.back()">Go Back &amp; Try Again</button> <a href="/">Visit our homepage</a></main>`);
const ACCOUNT = html('Your account', `<h1>Hi Owner</h1><p>Two orders are on their way.</p><a href="/signout">Sign out</a>`);
// user ID first; the password box exists only after Continue (the shop's shape)
const FORM = (action = '') => html('Sign in', `<main><h1>Sign in or create your account</h1>
  <form id="f"${action ? ` action="${action}"` : ''}><label>Phone number or email address <input type="text" id="u" autocomplete="username"></label><div id="pw"></div>
  <label><input type="checkbox" checked> Keep me signed in.</label><button type="submit" id="go">Continue</button></form>
  <p>Don't have an account? <a href="/identity/newAccount">Create an account</a></p></main>`,
  `const f=document.getElementById('f');f.onsubmit=e=>{e.preventDefault();const u=document.getElementById('u'),p=document.getElementById('p');
     if(!p){if(!u.value)return;document.getElementById('pw').innerHTML='<label>Password <input type="password" id="p" autocomplete="current-password"></label>';document.getElementById('go').textContent='Sign In';return;}
     if(u.value===${JSON.stringify(USER)}&&p.value===${JSON.stringify(PASS)}){navigator.sendBeacon('/hit?n=right-password');location.href='/account';}};`);
const PLAIN = html('Sign in', `<form id="f"><label>Email <input type="email" id="u"></label><label>Password <input type="password" id="p"></label><button type="submit">Log in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)}){navigator.sendBeacon('/hit?n=right-password');location.href='/account';}};`);
const FILLED = html('Sign in', `<form><label>Email <input type="email" id="u"></label><label>Password <input type="password" id="p" value="left-here"></label><button type="submit">Log in</button></form>`);

function serve(routes, log) {
  return new Promise(res => { const s = http.createServer((q, r) => { const u = new URL(q.url, 'http://x');
    if (u.pathname === '/hit') { HITS.push(log + ':' + u.searchParams.get('n')); r.writeHead(204); return r.end(); }
    if (u.pathname !== '/favicon.ico') HITS.push(log + ' ' + u.pathname);
    const h = routes(u, r); if (h === true) return;
    r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
}
function shop(u, r) {
  if (u.pathname === '/') return HOME;
  if (u.pathname === '/identity/global/signin') {                 // a new token at every visit; the one before is dead
    TOKEN = 'tid:' + String(++issued).padStart(8, '0') + '-0000-11f2-9b43-12ffff590fcb';
    r.writeHead(302, {location: '/identity/signin?token=' + encodeURIComponent(TOKEN)}); r.end(); return true;
  }
  if (u.pathname === '/identity/signin') return TOKEN && u.searchParams.get('token') === TOKEN ? FORM() : SORRY;
  if (u.pathname === '/account') return ACCOUNT;
  if (u.pathname === '/plain') return PLAIN;
  if (u.pathname === '/filled') return FILLED;
  return null;
}
function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A + ',' + B}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
async function browser(fn) { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await fn(b.contexts()[0]); } finally { await b.close(); } }
// The assistant's part: one tab per address given, each reached the way a person would (the last one stays in front).
const tabs = (...urls) => browser(async ctx => {
  const ps = ctx.pages(); while (ps.length < urls.length) ps.push(await ctx.newPage());
  for (const p of ps.slice(urls.length)) await p.close();
  for (const [i, u] of urls.entries()) await ps[i].goto(u, {waitUntil: 'load'});
});
const urls = () => browser(async ctx => ctx.pages().map(p => p.url()));
// the owner leads the assistant: the shop's homepage, then its own Sign In link
const toTheForm = () => browser(async ctx => { const ps = ctx.pages(); for (const p of ps.slice(1)) await p.close();
  await ps[0].goto(A + '/', {waitUntil: 'load'}); await ps[0].click('#si'); await ps[0].waitForSelector('#u'); return ps[0].url(); });
const STALE = () => A + '/identity/signin?token=' + encodeURIComponent('tid:00000000-0000-11f2-9b43-12ffff590fcb');
const secret = {username: USER, password: PASS};

before(async () => {
  const sa = await serve(shop, 'A'); A = 'http://127.0.0.1:' + sa.address().port;
  const sb = await serve(u => ({'/login': PLAIN, '/account': ACCOUNT, '/posts-away': null})[u.pathname] || (u.pathname === '/posts-away' ? FORM(C + '/collect') : null), 'B');
  B = 'http://127.0.0.1:' + sb.address().port;
  const sc = await serve(u => ({'/login': PLAIN})[u.pathname], 'C'); C = 'http://localhost:' + sc.address().port;      // never a test address
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault195-'));
  cdpPort = 9300 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
  servers = [sa, sb, sc];
});
after(() => { chrome.kill(); for (const s of servers) s.close(); });
beforeEach(() => { HITS.length = 0; });

test('as live: the saved address holds an old token. Until 1.9.6 the vault stopped on the shop\'s error page; now it reaches the form from the home page and signs in', async () => {
  await toTheForm();                                           // the owner has the real form open in that very browser
  const prep = await driver({op: 'prepare', login_url: STALE(), origins: [A]});
  assert.deepEqual([prep.ok, prep.origin, prep.step, prep.start, prep.here], [true, A, 'username', 'home', undefined], JSON.stringify(prep));
  assert.equal((await urls()).length, 1, 'one tab');
  assert.notEqual((await urls())[0], STALE());
  const fill = await driver({op: 'fill', origins: [A], secret, prefs: {}});
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});

test('here: the form the owner led the assistant to is signed in on, and nothing is loaded', async () => {
  const at = await toTheForm();
  HITS.length = 0;
  const prep = await driver({op: 'prepare', here: true, login_url: STALE(), origins: [A], hint: A});
  assert.deepEqual([prep.ok, prep.origin, prep.step, prep.here, prep.off_list], [true, A, 'username', true, undefined], JSON.stringify(prep));
  assert.deepEqual(HITS, [], 'not one request went to the shop');
  assert.deepEqual(await urls(), [at], 'the same tab, the same address, the token of this visit');
  const fill = await driver({op: 'fill', origins: [A], secret, prefs: {}});
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  assert.ok(HITS.includes('A:right-password'), JSON.stringify(HITS));
  assert.deepEqual(await urls(), [A + '/account']);
  assert.ok(!JSON.stringify(prep).includes(PASS) && !JSON.stringify(fill).includes(PASS));
});

test('here on the error page itself: refused, nothing typed, the page left as it is', async () => {
  await tabs(STALE());
  const prep = await driver({op: 'prepare', here: true, login_url: STALE(), origins: [A]});
  assert.deepEqual([prep.ok, prep.reason], [false, 'no_sign_in_fields'], JSON.stringify(prep));
  assert.deepEqual(await urls(), [STALE()]);
});

test('here with no page open, and here with a password already in a box', async () => {
  await tabs('about:blank');
  let prep = await driver({op: 'prepare', here: true, login_url: A + '/plain', origins: [A]});
  assert.deepEqual([prep.ok, prep.reason], [false, 'no_open_page'], JSON.stringify(prep));
  await tabs(A + '/filled');
  prep = await driver({op: 'prepare', here: true, login_url: A + '/plain', origins: [A]});
  assert.deepEqual([prep.ok, prep.reason, prep.origin], [false, 'password_on_page', A], JSON.stringify(prep));
});

test('several tabs: the one the assistant works in is taken and the others are closed; without a way to tell, nothing is done', async () => {
  await tabs(B + '/login', A + '/plain');
  let prep = await driver({op: 'prepare', here: true, login_url: STALE(), origins: [A], hint: A + '/anything'});
  assert.deepEqual([prep.ok, prep.origin, prep.step], [true, A, 'password'], JSON.stringify(prep));
  assert.deepEqual(await urls(), [A + '/plain']);
  await tabs(A + '/plain', A + '/plain');
  prep = await driver({op: 'prepare', here: true, login_url: STALE(), origins: [A], hint: A});
  if (prep.ok) assert.deepEqual(await urls(), [A + '/plain']);          // a Chrome that says which tab is in front
  else { assert.equal(prep.reason, 'several_tabs_open', JSON.stringify(prep)); assert.equal((await urls()).length, 2, 'no tab was closed'); }
});

test('an open page on an address that is not the login\'s: refused and named, unless the machine says any address', async () => {
  await tabs(B + '/login');
  let prep = await driver({op: 'prepare', here: true, login_url: STALE(), origins: [A]});
  assert.deepEqual([prep.ok, prep.reason, prep.origin], [false, 'open_page_on_other_address', B], JSON.stringify(prep));
  assert.deepEqual(await urls(), [B + '/login'], 'left as it is');
  for (const flag of ['true', 1, 'yes']) {                                 // only the machine's own true counts
    prep = await driver({op: 'prepare', here: true, any_address: flag, login_url: STALE(), origins: [A]});
    assert.equal(prep.reason, 'open_page_on_other_address', JSON.stringify(flag));
  }
  prep = await driver({op: 'prepare', here: true, any_address: true, login_url: STALE(), origins: [A]});
  assert.deepEqual([prep.ok, prep.origin, prep.here, prep.off_list, prep.step], [true, B, true, true, 'password'], JSON.stringify(prep));
  // typing stays bound to what the machine hands over: the saved addresses alone do not cover this page
  let fill = await driver({op: 'fill', origins: [A], secret, prefs: {}});
  assert.deepEqual([fill.status, fill.reason, fill.typed], ['refused', 'sign_in_on_other_address', false], JSON.stringify(fill));
  assert.ok(!HITS.includes('B:right-password'));
  await tabs(B + '/login');
  prep = await driver({op: 'prepare', here: true, any_address: true, login_url: STALE(), origins: [A]});
  assert.deepEqual([prep.ok, prep.off_list], [true, true], JSON.stringify(prep));
  fill = await driver({op: 'fill', origins: [A, B], secret, prefs: {}});
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  assert.ok(HITS.includes('B:right-password'), JSON.stringify(HITS));
});

test('any address is not any page: plain http is refused, and so is a form that sends the password to a third address', async () => {
  await tabs(C + '/login');
  let prep = await driver({op: 'prepare', here: true, any_address: true, login_url: STALE(), origins: [A]});
  assert.deepEqual([prep.ok, prep.reason, prep.origin], [false, 'not_https', C], JSON.stringify(prep));
  await tabs(B + '/posts-away');
  prep = await driver({op: 'prepare', here: true, any_address: true, login_url: STALE(), origins: [A]});
  assert.deepEqual([prep.ok, prep.reason], [false, 'form_posts_elsewhere'], JSON.stringify(prep));
});

test('without here, any_address changes nothing: the fresh load is held to the login\'s own addresses', async () => {
  const prep = await driver({op: 'prepare', any_address: true, login_url: B + '/login', origins: [A]});
  assert.equal(prep.ok, false, JSON.stringify(prep));
  assert.ok(['wrong_address', 'sign_in_on_other_address', 'sign_in_moved_to_other_site'].includes(prep.reason), JSON.stringify(prep));
  assert.equal(prep.off_list, undefined);
});

test('a passkey login, a Google login and a login with a map keep their own fresh page', async () => {
  for (const extra of [{rp: '127.0.0.1'}, {google: true}]) {
    await tabs(B + '/login');
    const prep = await driver({op: 'prepare', here: true, any_address: true, login_url: A + '/plain', origins: [A], ...extra});
    assert.deepEqual([prep.ok, prep.origin, prep.here], [true, A, undefined], JSON.stringify(prep));
    assert.deepEqual(await urls(), [A + '/plain'], 'loaded fresh, as before');
  }
  await tabs(B + '/login');
  const map = {v: 1, path: [], screen: {kind: 'password', fields: [{role: 'user_id', loc: {tag: 'input', attrs: {id: 'u'}}}], submit: {loc: {tag: 'button'}}}};
  const prep = await driver({op: 'prepare', here: true, any_address: true, login_url: A + '/plain', origins: [A], map});
  assert.equal(prep.here, undefined, JSON.stringify(prep));
  assert.deepEqual(await urls(), [A + '/plain'], 'a map starts from the saved address');
});
