'use strict';
// 1.9.4 (Dec 24, 2026; a jobs site, live on the PC: google_did_not_open). Chrome answered Google's framed button with its OWN
// account box (FedCM: "Sign in to example.com with google.com. Choose an account to continue"), which is no part of any page. The
// driver now reads that box through Chrome's own description of it and picks the one saved account, under the rules it has for
// Google's page. Here a real Chrome shows its real box for a stand-in Google with the FedCM addresses; invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_9_4_google_box.test.cjs
const {test, before, after, beforeEach} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const OWNER = 'owner@example.com', OTHER = 'other.person@example.com';
let A, B, G, E, chrome, cdpPort, dir, server;
const M = {}, HITS = [], ISSUED = [];
const html = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>
const hit=n=>navigator.sendBeacon('/hit?n='+encodeURIComponent(n));${script}</script></body></html>`;
const ask = (idp, mode) => `navigator.credentials.get({identity:{${mode === 'active' ? "mode:'active'," : ''}providers:[{configURL:${JSON.stringify(idp + '/gsi/fedcm.json')},clientId:'x',nonce:'n'}]},mediation:'required'})
  .then(c=>{hit('token');if(${JSON.stringify(M.ignore)})return;setTimeout(()=>{location=${JSON.stringify((M.land === 'other' ? B : '') + '/home')};},${M.slow || 0});},x=>{hit('ended:'+x.name);})`;
function sitePage(u) {
  if (u.pathname === '/home') return html('Home', '<h1>Hi Owner</h1><a href="/signout">Log out</a>');
  // where the sign-in address of a site goes when the visitor is signed in, or is only sent on (M.go): invented pages
  if (u.pathname === '/fellow/projects') return html('Projects', '<h1>Good evening, Owner</h1><p>Two projects are open.</p><button>Get started</button><a href="/inbox">Inbox</a>');
  if (u.pathname === '/landing') return html('Work with us', '<h1>Find work</h1><button onclick="hit(\'entry\')">Sign up</button><a href="/login2" onclick="hit(\'entry\')">Log in</a>');
  if (u.pathname === '/login/choose') return html('One moment', '<h1>Choose how to go on</h1><button onclick="hit(\'entry\')">Use my organization</button>');
  if (u.pathname === '/account/late') return html('Account', '<h1>Loading</h1><div id="x"></div>', `setTimeout(()=>{document.getElementById('x').innerHTML='<input type="email" autocomplete="email"><button>Next</button>';},1500);`);
  if (u.pathname !== '/login') return null;
  if (M.go) return html('One moment', '<p>One moment</p>', `setTimeout(()=>{location=${JSON.stringify((M.go.startsWith('B') ? B : '') + M.go.replace(/^B/, ''))};},${M.after || 200});`);
  return html('Log in', `<h1>Log in or sign up</h1><iframe title="Sign in with Google Button" src="${G}/gsi/button?client_id=x" width="320" height="48" style="border:0"></iframe>
    <form onsubmit="hit('email-submit');return false"><input type="text" name="email" autocomplete="email" oninput="hit('typed')"><button>Continue with email</button></form>`,
    `addEventListener('message',e=>{if(e.data&&e.data.press){hit('pressed');${ask(M.idp === 'evil' ? E : G, 'active')};}});${M.onetap ? ask(G, 'passive') : ''}`);
}
function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A + ',' + B + ',' + G, PROCURATOR_VAULT_TEST_GOOGLE: G}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
const signin = async (extra = {}, origins = [A]) => {
  const prep = await driver({op: 'prepare', login_url: A + '/login', origins, google: true});
  assert.ok(prep.ok, JSON.stringify(prep));
  return driver({op: 'google', origins, account: OWNER, ...extra});
};
const over = async f => { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await f(b.contexts()[0]); } finally { await b.close(); } };
const tabs = () => over(async c => c.pages().map(p => p.url()));
// is a box of Chrome's still standing over the page? (Chrome tells a new listener of a box that is already open)
const standing = () => over(async c => { const x = await c.newCDPSession(c.pages()[0]); let e = null; x.on('FedCm.dialogShown', v => { e = v; }); await x.send('FedCm.enable', {disableRejectionDelay: true}); await new Promise(r => setTimeout(r, 700)); return e; });
const hits = n => HITS.filter(h => h === n || (n.endsWith(':') && h.startsWith(n))).length;
const J = o => JSON.stringify(o) + ' hits=' + HITS.join(',') + ' issued=' + ISSUED.join(' | ');

before(async () => {
  server = await new Promise(res => { const s = http.createServer((q, r) => {
    const host = String(q.headers.host || ''), u = new URL(q.url, 'http://x');
    const json = (o, h = {}) => { r.writeHead(200, {'content-type': 'application/json', ...h}); r.end(JSON.stringify(o)); };
    if (u.pathname === '/hit') { HITS.push(u.searchParams.get('n')); r.writeHead(204, {'access-control-allow-origin': '*'}); return r.end(); }
    const idp = host.startsWith('accounts.localhost') ? G : host.startsWith('evil.localhost') ? E : null;
    if (u.pathname === '/.well-known/web-identity') return json({provider_urls: ['http://' + host + '/gsi/fedcm.json']});
    if (idp) {
      if (u.pathname === '/gsi/fedcm.json') return json({accounts_endpoint: '/gsi/fedcm/listaccounts', client_metadata_endpoint: '/gsi/fedcm/clientmetadata', id_assertion_endpoint: '/gsi/fedcm/issue', login_url: '/signin'});
      if (u.pathname === '/gsi/fedcm/clientmetadata') return json({privacy_policy_url: 'http://127.0.0.1/p', terms_of_service_url: 'http://127.0.0.1/t'});
      if (u.pathname === '/gsi/fedcm/listaccounts') { if (!M.accounts.length) { r.writeHead(401); return r.end(); }
        return json({accounts: M.accounts.map((a, i) => ({id: String(i + 1), email: a.email, name: a.email.split('@')[0], given_name: a.email.split('@')[0], approved_clients: a.first ? [] : ['x']}))}); }
      if (u.pathname === '/gsi/fedcm/issue') { let b = ''; q.on('data', d => b += d); return q.on('end', () => { ISSUED.push((idp === E ? 'EVIL ' : '') + b);
        const h = {'access-control-allow-origin': q.headers.origin || '*', 'access-control-allow-credentials': 'true'};
        if (M.issue === 'refuse') { r.writeHead(401, {'content-type': 'application/json', ...h}); return r.end(JSON.stringify({error: {code: 'access_denied'}})); }
        json(M.issue === 'verify' || M.issue === 'verify-then-ok' ? {continue_on: '/v3/signin/challenge/pk'} : {token: 'tok'}, h); }); }
      r.writeHead(200, {'content-type': 'text/html; charset=utf-8', 'set-login': 'logged-in'});
      if (u.pathname === '/v3/signin/challenge/pk') return r.end(html('Sign in - Google Accounts', `<h1>Verify it's you</h1><p>Use your passkey to confirm it's really you</p><button onclick="hit('verify-continue')">Continue</button>`,
        M.issue === 'verify-then-ok' ? `setTimeout(()=>IdentityProvider.resolve('tok2'),3000);` : ''));
      if (u.pathname === '/signin') return r.end(html('Sign in - Google Accounts', `<h1>Sign in</h1><input type="email" id="identifierId" oninput="hit('typed-at-google')">`));
      return r.end(html('Button', `<div role="button" id="b" style="border:1px solid #888;padding:10px;width:280px">Continue as Owner</div>`, `document.getElementById('b').onclick=()=>{hit('gsi');parent.postMessage({press:1},'*');};`));
    }
    const h = sitePage(u); r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
  const port = server.address().port;
  A = 'http://app-jobs.localhost:' + port; B = 'http://ai-jobs.localhost:' + port; G = 'http://accounts.localhost:' + port; E = 'http://evil.localhost:' + port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault194-'));
  cdpPort = 9300 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort, '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
});
after(() => { chrome.kill(); server.close(); });
beforeEach(async () => { Object.assign(M, {accounts: [{email: OWNER}], idp: '', issue: '', ignore: false, land: '', slow: 0, onetap: false, go: '', after: 0}); HITS.length = 0; ISSUED.length = 0;
  await over(async c => { const p = c.pages()[0] || await c.newPage(); for (const o of [G, E]) await p.goto(o + '/gsi/button'); }); });      // both stand-ins say "signed in here"

test("Chrome's own account box: the saved account is picked, once; signed in", async () => {
  const out = await signin();
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(out.typed, false);
  assert.equal(ISSUED.length, 1, J(out)); assert.match(ISSUED[0], /account_id=1&/); assert.match(ISSUED[0], /disclosure_text_shown=false/);
  assert.equal(hits('typed') + hits('email-submit'), 0, J(out));
  assert.deepEqual(await tabs(), [A + '/home']);
});
test('two accounts in the box: only the saved one, whatever its place and capitals', async () => {
  M.accounts = [{email: OTHER}, {email: OWNER}];
  const out = await signin({account: 'Owner@Example.COM'});
  assert.equal(out.status, 'signed_in', J(out)); assert.match(ISSUED[0], /account_id=2&/, J(out));
});
test('the site needs a while and comes back on another saved address', async () => {
  M.land = 'other'; M.slow = 9000;
  const out = await signin({}, [A, B]);
  assert.equal(out.status, 'signed_in', J(out)); assert.deepEqual(await tabs(), [B + '/home']);
});
test('the saved account is not in the box: nothing is picked and the box is closed', async () => {
  M.accounts = [{email: OTHER}];
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_account_not_signed_in', J(out));
  assert.equal(ISSUED.length, 0, J(out)); assert.equal(await standing(), null, 'no box is left for the next job');
});
test("the first time on this site (Google would share the owner's details): the owner's to press, never picked; the box is closed", async () => {
  M.accounts = [{email: OWNER, first: true}];
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_asks_consent', J(out));
  assert.equal(ISSUED.length, 0, J(out)); assert.equal(await standing(), null);
});
test("a box of another company's, with the same address in it: nothing is picked", async () => {
  M.idp = 'evil';
  const out = await signin();
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'google_button_led_elsewhere', J(out));
  assert.equal(ISSUED.length, 0, J(out)); assert.equal(await standing(), null);
});
test('Google wants the owner verified after the pick (its own window): nothing is pressed there', async () => {
  M.issue = 'verify';
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_wants_verification', J(out));
  assert.equal(hits('verify-continue'), 0, J(out));
  const t = await tabs(); assert.ok(t.length === 1 && !t[0].startsWith(G), JSON.stringify(t));
});
test('the same with the owner at the computer: the run waits while he answers, then finishes', async () => {
  M.issue = 'verify-then-ok';
  const out = await signin({verify_wait_s: 20});
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(hits('verify-continue'), 0, J(out));
});
test('Google is not signed in here: nothing is typed', async () => {
  M.accounts = [];
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_not_signed_in', J(out));
  assert.equal(hits('typed-at-google'), 0, J(out)); assert.equal(await standing(), null);
});
test('Google refuses after the pick: named, never "signed in", and the pick is not repeated', async () => {
  M.issue = 'refuse';
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.ok(['google_did_not_finish', 'site_did_not_sign_in'].includes(out.reason), J(out));
  assert.equal(ISSUED.length, 1, J(out)); assert.equal(await standing(), null);
});
test('the box was answered and the site still shows its sign-in page: never "signed in"', async () => {
  M.ignore = true;
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'site_did_not_sign_in', J(out)); assert.equal(ISSUED.length, 1);
});
test("the site also shows Chrome's box by itself at load (One Tap): one pick, signed in", async () => {
  M.onetap = true;
  const out = await signin();
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(ISSUED.length, 1, J(out));
});

// ---- signed in already: said before the owner is asked for anything
const prepare = origins => driver({op: 'prepare', login_url: A + '/login', origins, google: true});
test('the sign-in address goes straight to the account (no "Log out" in sight): already signed in, said at prepare', async () => {
  M.go = '/fellow/projects';
  const out = await prepare([A]);
  assert.equal(out.ok, false, J(out)); assert.equal(out.reason, 'already_signed_in', J(out)); assert.equal(HITS.length, 0);
  assert.deepEqual(await tabs(), [A + '/fellow/projects'], 'the page is left where the assistant can go on');
});
test('the same on another saved address, after a slow move', async () => {
  M.go = 'B/fellow/projects'; M.after = 2500;
  const out = await prepare([A, B]);
  assert.equal(out.reason, 'already_signed_in', J(out)); assert.equal(out.origin, B);
});
test('it goes to an address that was not saved: refused with that address, never "already signed in"', async () => {
  M.go = 'B/fellow/projects'; M.after = 2500;
  const out = await prepare([A]);
  assert.equal(out.ok, false); assert.equal(out.reason, 'wrong_address', J(out)); assert.equal(out.origin, B);
});
for (const [name, go] of [['a page that offers "Sign up" and "Log in"', '/landing'], ['another step of the sign-in address', '/login/choose'], ['a page whose sign-in box is drawn late', '/account/late']])
  test('sent on to ' + name + ': never "already signed in"', async () => {
    M.go = go;
    const out = await prepare([A]);
    assert.ok(out.ok && out.step === 'google', J(out)); assert.equal(HITS.length, 0, J(out));
  });
test('a site that answers on an address that was not saved after Google: the address is named', async () => {
  M.land = 'other';
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'wrong_address'); assert.equal(out.origin, B, J(out));
});
