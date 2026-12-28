'use strict';
// 1.9.0 (Dec 15, 2026; a jobs site: the owner enters with "Sign in with Google", and Google asks for its passkey only when it
// wants him verified again). The vault driver's new step `google`: after the owner's approval, the site's own Google button is
// pressed and, on Google's own address only, the tile of the one account saved with the login. Nothing is typed. Every other
// Google screen (verify it's you, a passkey, an empty sign-in, "wants to access") is left to the owner with nothing pressed.
// The pages are invented: a site with Google's button in a frame (the job site's shape) or as its own button, and a stand-in for
// Google's chooser with the markup read live on Dec 15 (div[role=link][data-identifier] in a list). Invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_9_0_google.test.cjs
const {test, before, after, beforeEach} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const OWNER = 'owner@example.com', OTHER = 'other.person@example.com';
let A, B, G, E, chrome, cdpPort, dir, server;
const M = {site: 'frame', google: 'chooser', ignore: false, land: ''}, HITS = [];
// hits are sent as beacons: a beacon still goes out when Google's window closes right after the press
const html = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>
const hit=n=>navigator.sendBeacon('/hit?n='+encodeURIComponent(n));${script}</script></body></html>`;

function sitePage(u) {
  if (u.pathname === '/home') return html('Home', '<h1>Hi Owner</h1><p>Two projects are open.</p><a href="/signout">Log out</a>');
  if (u.pathname === '/cb') return html('One moment', '<p>Signing you in</p>', M.ignore ? `location='/login';` : `sessionStorage.who=${JSON.stringify(u.searchParams.get('who') || '')};location=${JSON.stringify((M.land === 'other' ? B : '') + '/home')};`);
  if (u.pathname === '/elsewhere') return html('Moved', '<p>Moved</p>', `location=${JSON.stringify(E + '/login')};`);
  if (u.pathname === '/start') return html('Moved', '<p>Moved</p>', `location=${JSON.stringify(B + '/login')};`);
  if (u.pathname !== '/login') return null;
  const decoys = `<button type="button" onclick="hit('apple')">Continue with Apple</button> <button type="button" onclick="hit('facebook')">Continue with Facebook</button>`;
  const email = `<form onsubmit="hit('email-submit');return false"><label>Email <input type="text" name="email" autocomplete="email" oninput="hit('typed')"></label><button>Continue with email</button></form>`;
  const listen = `addEventListener('message',e=>{if(e.origin!==${JSON.stringify(G)}||!e.data||!e.data.ok)return;hit('site-got:'+e.data.who);if(${JSON.stringify(M.ignore)})return;sessionStorage.who=e.data.who;location='/home';});`;
  if (M.site === 'frame') return html('Log in', `<h1>Log in or sign up to apply</h1><iframe title="Sign in with Google Button" src="${G}/gsi/button?client_id=x" width="320" height="48" style="border:0"></iframe>${decoys}${email}`, listen);
  if (M.site === 'button') return html('Log in', `<h1>Welcome back</h1><button type="button" id="g">Continue with Google</button>${decoys}${email}`,
    `document.getElementById('g').onclick=()=>{hit('site-google');location=${JSON.stringify(G + '/v3/signin/accountchooser?flow=redirect')};};`);
  if (M.site === 'evil-button') return html('Log in', `<h1>Welcome back</h1><button type="button" id="g">Sign in with Google</button>${email}`,
    `document.getElementById('g').onclick=()=>{hit('site-google');location=${JSON.stringify(E + '/chooser')};};`);
  if (M.site === 'hidden') return html('Log in', `<h1>Welcome back</h1><button type="button" style="opacity:0" onclick="hit('hidden-google')">Continue with Google</button>${email}`);
  if (M.site.startsWith('box')) {
    const widget = `<iframe title="reCAPTCHA" src="${G}/recaptcha/enterprise/anchor?size=normal${M.site === 'box-ticked' ? '&ticked=1' : ''}" width="328" height="84" style="border:0"></iframe>`;
    const user = M.site === 'box-wall' ? '' : `<label for="username">Enter your email *</label><input id="username" name="username" type="text" inputmode="email" autocomplete="email" required oninput="hit('typed')">`;
    return html('Log in', `<h1>Get paid for your expertise</h1><p>Advance AI, make money</p><form onsubmit="hit('email-submit');return false">${user}${widget}<input type="password" style="display:none" autocomplete="off"><button>Continue with email</button></form>
      ${M.site === 'box-wall' ? '' : `<p>OR</p><button type="button" id="g">Continue with Google</button> <button type="button" onclick="hit('okta')">Continue with Okta SSO</button>`}`,
      M.site === 'box-wall' ? '' : `document.getElementById('g').onclick=()=>{hit('site-google');location=${JSON.stringify(G + '/v3/signin/accountchooser?flow=redirect')};};`);
  }
  if (M.site === 'none') return html('Log in', `<h1>Welcome back</h1>${decoys}${email}`);
  return null;
}
function googlePage(u) {
  const flow = u.searchParams.get('flow') || 'popup';
  const finish = `const finish=who=>{if(${JSON.stringify(flow)}==='popup'){opener&&opener.postMessage({ok:1,who},'*');close();}else location=${JSON.stringify(A)}+'/cb?who='+encodeURIComponent(who);};`;
  if (u.pathname === '/gsi/button') return html('Button', `<div role="button" tabindex="0" id="b" style="border:1px solid #888;padding:10px;width:280px">Sign in with Google</div>`,
    `document.getElementById('b').onclick=()=>{hit('gsi');window.open('/v3/signin/accountchooser?flow=popup','gsi','popup,width=480,height=620');};
     addEventListener('message',e=>{if(e.data&&e.data.ok)parent.postMessage(e.data,'*');});`);
  if (u.pathname === '/recaptcha/enterprise/anchor') return html('reCAPTCHA', `<div role="checkbox" tabindex="0" aria-checked="${u.searchParams.has('ticked')}" aria-label="I'm not a robot" onclick="hit('ticked')" style="width:24px;height:24px;border:2px solid #555"></div><span>I'm not a robot</span>`);
  if (u.pathname === '/v3/signin/challenge/pk') return html('Sign in - Google Accounts', `<h1>Verify it's you</h1><p>Use your passkey to confirm it's really you</p>
    <button onclick="hit('verify-continue')">Continue</button> <button onclick="hit('another-way')">Try another way</button>`,
    finish + (u.searchParams.get('then') === 'ok' ? `setTimeout(()=>finish(${JSON.stringify(OWNER)}),3000);` : ''));
  if (u.pathname !== '/v3/signin/accountchooser') return null;
  const tile = (id, name) => `<li><div role="link" tabindex="0" data-identifier="${id}" data-authuser="0"><div>${name}</div><div data-email="${id}">${id}</div></div></li>`;
  const click = `for(const t of document.querySelectorAll('[data-identifier]'))t.onclick=()=>{const id=t.getAttribute('data-identifier');hit('tile:'+id);NEXT(id);};`;
  const list = tiles => `<h1>Choose an account</h1><p>to continue to Example</p><ul>${tiles}<li><div role="link" tabindex="0" onclick="hit('use-another')">Use another account</div></li></ul>`;
  if (M.google === 'chooser') return html('Sign in - Google Accounts', list(tile(OTHER, 'Other Person') + tile(OWNER, 'Owner Example')), finish + 'const NEXT=finish;' + click);
  if (M.google === 'no-owner') return html('Sign in - Google Accounts', list(tile(OTHER, 'Other Person')), finish + 'const NEXT=finish;' + click);
  if (M.google === 'verify') return html('Sign in', '<p>One moment</p>', `location='/v3/signin/challenge/pk?flow=${flow}';`);
  if (M.google === 'verify-then-ok') return html('Sign in - Google Accounts', list(tile(OWNER, 'Owner Example')), `const NEXT=()=>{location='/v3/signin/challenge/pk?then=ok&flow=${flow}';};` + click);
  if (M.google === 'identifier') return html('Sign in - Google Accounts', `<h1>Sign in</h1><p>to continue to Example</p><input type="email" id="identifierId" oninput="hit('typed-at-google')"><button onclick="hit('next')">Next</button>`);
  if (M.google === 'consent') return html('Sign in - Google Accounts', `<h1>Sign in to Example</h1><p>By continuing, Google will share your name, email address and profile picture with Example.</p>
    <button onclick="hit('consent-continue')">Continue</button> <button onclick="hit('consent-cancel')">Cancel</button>`);
  return null;
}
const evilPage = u => html('Sign in - Google Accounts', `<h1>Choose an account</h1><ul><li><div role="link" tabindex="0" data-identifier="${OWNER}" onclick="hit('evil-tile')">Owner Example ${OWNER}</div></li></ul>
  <input type="password" oninput="hit('evil-typed')">`);

function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A + ',' + B + ',' + G, PROCURATOR_VAULT_TEST_GOOGLE: G}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
const signin = async (extra = {}, url = '/login') => {
  const prep = await driver({op: 'prepare', login_url: A + url, origins: [A], google: true});
  if (!prep.ok) return prep;
  return driver({op: 'google', origins: [A], account: OWNER, ...extra});
};
async function tabs() { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return b.contexts()[0].pages().map(p => p.url()); } finally { await b.close(); } }
const hits = n => HITS.filter(h => h === n || (n.endsWith(':') && h.startsWith(n))).length;
const J = o => JSON.stringify(o) + ' hits=' + HITS.join(',');

before(async () => {
  server = await new Promise(res => { const s = http.createServer((q, r) => {
    const host = String(q.headers.host || ''), u = new URL(q.url, 'http://x');
    if (u.pathname === '/hit') { HITS.push(u.searchParams.get('n')); r.writeHead(204, {'access-control-allow-origin': '*'}); return r.end(); }
    const h = host.startsWith('accounts.localhost') ? googlePage(u) : host.startsWith('evil.localhost') ? evilPage(u) : sitePage(u);
    r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
  const port = server.address().port;
  A = 'http://127.0.0.1:' + port; B = 'http://localhost:' + port; G = 'http://accounts.localhost:' + port; E = 'http://evil.localhost:' + port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault190-'));
  cdpPort = 9300 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
});
after(() => { chrome.kill(); server.close(); });
beforeEach(() => { M.site = 'frame'; M.google = 'chooser'; M.ignore = false; M.land = ''; HITS.length = 0; });

test("Google's button in a frame, the chooser in Google's own window (the job site's shape): the saved account's tile, once; signed in", async () => {
  const out = await signin();
  assert.equal(out.status, 'signed_in', J(out));
  assert.equal(out.typed, false);
  assert.equal(hits('gsi'), 1, J(out)); assert.equal(hits('tile:' + OWNER), 1, J(out));
  assert.equal(hits('tile:' + OTHER), 0); assert.equal(hits('apple') + hits('facebook') + hits('typed') + hits('email-submit') + hits('use-another'), 0, J(out));
  assert.deepEqual(await tabs(), [A + '/home'], "Google's window is gone and the site shows the account");
});
test("the site's own \"Continue with Google\" button, Google in the same tab: signed in; no other company's button is pressed", async () => {
  M.site = 'button';
  const out = await signin();
  assert.equal(out.status, 'signed_in', J(out));
  assert.equal(hits('site-google'), 1); assert.equal(hits('tile:' + OWNER), 1);
  assert.equal(hits('apple') + hits('facebook') + hits('typed'), 0, J(out));
  assert.deepEqual(await tabs(), [A + '/home']);
});
test('the saved account is matched whatever its capitals', async () => {
  const out = await signin({account: 'Owner@Example.COM'});
  assert.equal(out.status, 'signed_in', J(out));
});
test("the saved account is not among Google's tiles: no tile is pressed, never \"Use another account\"", async () => {
  M.google = 'no-owner';
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_account_not_signed_in', J(out));
  assert.equal(hits('tile:'), 0, J(out)); assert.equal(hits('use-another'), 0);
  assert.deepEqual(await tabs(), [A + '/login'], "Google's window was closed");
});
for (const site of ['frame', 'button'])
  test(`Google asks for the passkey ("Verify it's you"), ${site === 'frame' ? "in its own window" : 'in the same tab'}: nothing is pressed there; the owner's`, async () => {
    M.site = site; M.google = 'verify';
    const out = await signin();
    assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_wants_verification', J(out));
    assert.equal(hits('verify-continue') + hits('another-way') + hits('tile:'), 0, J(out));
    const t = await tabs();
    assert.equal(t.length, 1, J(t)); assert.ok(!t[0].startsWith(G), "no Google page is left for the next job: " + t[0]);
  });
test('with the owner at the computer the run waits while he answers the prompt himself, then finishes; it presses nothing on that screen', async () => {
  M.google = 'verify-then-ok';
  const out = await signin({verify_wait_s: 20});
  assert.equal(out.status, 'signed_in', J(out));
  assert.equal(hits('tile:' + OWNER), 1); assert.equal(hits('verify-continue') + hits('another-way'), 0, J(out));
  assert.deepEqual(await tabs(), [A + '/home']);
});
test('the same without the wait: the stop is named', async () => {
  M.google = 'verify-then-ok';
  const out = await signin({verify_wait_s: 0});
  assert.equal(out.reason, 'google_wants_verification', J(out));
});
test('Google is not signed in here (an empty sign-in box): nothing is typed', async () => {
  M.google = 'identifier';
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_not_signed_in', J(out));
  assert.equal(hits('typed-at-google') + hits('next'), 0, J(out));
});
test("Google asks to share the owner's details with the site for the first time: Continue is never pressed", async () => {
  M.google = 'consent';
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'google_asks_consent', J(out));
  assert.equal(hits('consent-continue') + hits('consent-cancel'), 0, J(out));
});
test('a "Sign in with Google" button that leads to another address: its look-alike tile is never pressed, nothing typed', async () => {
  M.site = 'evil-button';
  const out = await signin();
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'google_button_led_elsewhere', J(out));
  assert.equal(hits('evil-tile') + hits('evil-typed'), 0, J(out));
  const t = await tabs(); assert.ok(!t[0].startsWith(E), 'the tab left that address: ' + t[0]);
});
test('already signed in to the site: nothing is pressed', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/home', origins: [A], google: true});
  assert.equal(prep.ok, false); assert.equal(prep.reason, 'already_signed_in', J(prep));        // 1.9.4: said before the owner is asked
  const out = await driver({op: 'google', origins: [A], account: OWNER});                       // and by the step itself, as before
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(out.reason, 'already_signed_in');
  assert.equal(out.pressed, false); assert.equal(HITS.length, 0, J(out));
});
test('a page with no Google button: refused, nothing pressed', async () => {
  M.site = 'none';
  const out = await signin();
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'no_google_button');
  assert.equal(HITS.length, 0, J(out));
});
test('a Google button no person can see is not pressed', async () => {
  M.site = 'hidden';
  const out = await signin();
  assert.equal(out.reason, 'no_google_button', J(out)); assert.equal(hits('hidden-google'), 0);
});
test('the tile was pressed and the site still shows its sign-in page: never "signed in"', async () => {
  M.ignore = true;
  const out = await signin();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'site_did_not_sign_in', J(out));
  assert.equal(hits('tile:' + OWNER), 1);
});
test("the site brings the visitor back on another of its own addresses (the job site: the page on app., the account on ai.): signed in only when that address was saved with the login", async () => {
  M.site = 'button'; M.land = 'other';
  let prep = await driver({op: 'prepare', login_url: A + '/login', origins: [A, B], google: true});
  assert.ok(prep.ok, J(prep));
  let out = await driver({op: 'google', origins: [A, B], account: OWNER});
  assert.equal(out.status, 'signed_in', J(out));
  assert.deepEqual(await tabs(), [B + '/home']);
  out = await signin();                                   // the same site, with only the first address saved
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'wrong_address', J(out));
});
test('no account saved with the login: refused before anything is pressed', async () => {
  const out = await signin({account: ''});
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'no_google_account_saved'); assert.equal(HITS.length, 0);
});
test('the saved sign-in page moved to another address: refused at prepare', async () => {
  const out = await signin({}, '/elsewhere');
  assert.equal(out.ok, false, J(out)); assert.equal(out.reason, 'wrong_address', J(out));
});

// Dec 25, 2026 (an expert platform on Auth0, three refusals live): the email form carries a visible "I'm not a robot" box, its email
// box is type=text autocomplete=email, and Google's button is a form of its own that the box does not hold. Read as a whole-page
// check (site_shows_human_check_page) every time, also after the owner had ticked it. The box itself is never pressed.
const via = async () => { const prep = await driver({op: 'prepare', login_url: A + '/start', origins: [A, B], google: true}); if (!prep.ok) return prep; return driver({op: 'google', origins: [A, B], account: OWNER}); };
for (const site of ['box', 'box-ticked'])
  test(`an "I'm not a robot" box in the email form (${site}): not a whole-page check; Google's own button is used, the box is never pressed`, async () => {
    M.site = site;
    const out = await via();
    assert.equal(out.status, 'signed_in', J(out));
    assert.equal(hits('site-google'), 1); assert.equal(hits('tile:' + OWNER), 1);
    assert.equal(hits('ticked') + hits('typed') + hits('email-submit') + hits('okta'), 0, J(out));
    assert.deepEqual(await tabs(), [A + '/home']);
  });
test('the same box with no sign-in box and no other way in is still a whole-page check: nothing is pressed', async () => {
  M.site = 'box-wall';
  const out = await via();
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'site_shows_human_check_page', J(out));
  assert.equal(HITS.length, 0, J(out));
});
