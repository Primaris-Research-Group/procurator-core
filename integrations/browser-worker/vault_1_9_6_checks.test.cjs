'use strict';
// 1.9.6 (Dec 25, 2026). Two things, both from that day's live runs and a read of 106 sign-in pages.
// (1) The saved sign-in address is where the search starts. An electronics shop's login had been saved with a one-time token in its
//     address; three weeks later that address answered "Sorry, something went wrong" and every sign-in stopped there.
// (2) Human checks are read from the browser's frame list (a check box in a closed shadow root has no frame in the page's tree), a
//     check stops a run only when it is in the way of the route in use, and on the password way a check that holds the form is waited
//     for before anything is typed. The driver never ticks, drags, holds or solves a check: every case asserts it.
// The pages are invented, in the shapes read live. Invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_1_9_6_checks.test.cjs
const {test, before, after, beforeEach} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const OWNER = 'owner@example.com', PASS = 'correct-horse-9';
let A, B, G, chrome, cdpPort, dir, server;
let HITS = [], REQ = [], wallAt = 0, plainHome = false;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const html = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>
const hit=n=>navigator.sendBeacon('/hit?n='+encodeURIComponent(n));${script}</script></body></html>`;
const gbtn = (extra = '') => `<button type="button" id="g" ${extra}>Continue with Google</button>`;
const gjs = () => `document.getElementById('g').onclick=()=>{hit('site-google');location=${JSON.stringify(G + '/v3/signin/accountchooser')};};`;
// a check service's box that keeps its frame in a closed shadow root
const closed = (id, src, w, h) => `(()=>{const r=document.getElementById(${JSON.stringify(id)}).attachShadow({mode:'closed'});const f=document.createElement('iframe');f.src=${JSON.stringify(src)};f.width=${w};f.height=${h};f.style.border='0';r.appendChild(f);})();`;
const TS = q => G + '/challenges.cloudflare.com/cdn-cgi/challenge-platform/h/b/turnstile/if/ov2/av0/rcv/x' + (q || '');
const passed = `addEventListener('message',e=>{if(e.data&&e.data.ts){const t=document.getElementById('tok');if(t)t.value=e.data.ts;const b=document.getElementById('go');if(b)b.disabled=false;hit('token-set');}});`;
const pwform = (inner, btn = '') => `<form id="f" onsubmit="if(window.NEED&&!document.getElementById('tok').value){hit('sent-without-check');document.getElementById('m').textContent='Please complete the captcha.';return false}hit('pw-submit');location='/home';return false">
  <label>Email <input type="email" name="email" autocomplete="username" oninput="hit('typed')"></label><label>Password <input type="password" name="password" autocomplete="current-password" oninput="hit('typed')"></label>${inner}<p id="m" role="alert"></p><button id="go" ${btn}>Log In</button></form>`;
const errorPage = () => html('Shop: Something Went Wrong', `<a href="javascript:history.back()">Return to previous page</a><h1>Sorry, something went wrong.</h1><p>Let's try that again.</p><button onclick="hit('try-again')">Go Back &amp; Try Again</button> <a href="/">Visit our homepage</a>`);

function sitePage(u, host) {
  const p = u.pathname;
  if (host.startsWith('localhost')) return {status: 403, body: html('Error Page', '<h1>Access Denied</h1><p>You do not have permission to access this page.</p>')};
  if (p === '/home') return html('Home', '<h1>Hi Owner</h1><p>Two orders are on the way.</p><a href="/signout">Log out</a>');
  if (p === '/cb') return html('One moment', '<p>Signing you in</p>', `location='/home';`);
  // ---- the shop: its home page, and a sign-in address that only works with a fresh token
  if (p === '/' && plainHome) return html('Shop', `<input type="search" name="q" placeholder="Search"><a href="/identity/signin?token=fresh">Account</a><h1>Deals of the day</h1><p>${'A fine thing at a fine price. '.repeat(40)}</p>`);
  if (p === '/') return html('Shop', `<input type="search" name="q" placeholder="Search"><a href="/identity/signin?token=fresh">Sign In</a><h1>Deals of the day</h1><p>${'A fine thing at a fine price. '.repeat(40)}</p>`);
  if (p === '/identity/signin') return u.searchParams.get('token') === 'fresh' ? html('Sign in', `<h1>Sign in</h1><form onsubmit="return false">${gbtn()}</form>${pwform('')}`, gjs()) : errorPage();
  if (p === '/slow/login') return 'never';                       // the server accepts the request and never answers
  if (p === '/moved/login') return {status: 404, body: html('Not found', '<h1>Page not found</h1><a href="/">Home</a>')};
  if (p === '/ok/login') return html('Sign in', `<h1>Sign in</h1>${pwform('')}`);
  // ---- Google's way
  // user box type=text autocomplete=off (two job sites), an "I'm not a robot" frame in the email form; Google's button outside it
  if (p === '/g1') return html('Log in', `<h1>Log in</h1><form onsubmit="hit('email-submit');return false"><label>Username or email <input type="text" name="login[username]" autocomplete="off" oninput="hit('typed')"></label>
    <iframe title="reCAPTCHA" src="${G}/recaptcha/enterprise/anchor?size=normal" width="304" height="78" style="border:0"></iframe><input type="password" style="display:none"><button>Continue</button></form><p>or</p>${gbtn()}`, gjs());
  // a wait page in front of the sign-in page ("Just a moment..."), its box in a closed shadow root: one that stays, one that clears after 6.5 s
  if (p === '/g3' || p === '/g3b') { const pass = p === '/g3b';
    if (pass && wallAt && Date.now() - wallAt > 6000) return html('Log in', `<h1>Log in</h1><form onsubmit="return false"><label>Email <input type="email" name="email"></label><button>Continue</button></form>${gbtn()}`, gjs());
    if (!wallAt) wallAt = Date.now();
    return {status: 403, body: html('Just a moment...', `<h1>127.0.0.1</h1><p>Verify you are human by completing the action below.</p><div id="ts" style="width:300px;height:65px"></div><input type="hidden" name="cf-turnstile-response"><p>This site needs to review the security of your connection before proceeding.</p>`,
      closed('ts', TS(), 300, 65) + (pass ? `setTimeout(()=>location.reload(),6500);` : ''))};
  }
  // Google's own button is disabled when the page opens: enabled 3 s later (a page still loading), or never
  if (p === '/ghold') return html('Sign in', `<h1>Welcome</h1>${gbtn('disabled')}`, gjs() + `setTimeout(()=>{document.getElementById('g').disabled=false;},3000);`);
  if (p === '/gnever') return html('Sign in', `<h1>Welcome</h1>${gbtn('disabled')}`, gjs());
  // Google's button is held by a tick box
  if (p === '/gtick') return html('Sign in', `<h1>Welcome</h1><iframe id="ts" title="Widget containing checkbox for hCaptcha security challenge" src="${G}/hcaptcha.com/captcha/v1/x/static/hcaptcha.html?size=normal" width="302" height="76" style="border:0"></iframe>${gbtn('disabled')}`,
    gjs() + `addEventListener('message',e=>{if(e.data&&e.data.ts){document.getElementById('g').disabled=false;hit('token-set');}});`);
  // ---- the password way
  // a box in a closed shadow root in the email form, its answer field empty, Log In held (a network company, a company-data site)
  if (p === '/p1' || p === '/p1auto') return html('Log In', `<h1>Log In</h1>${pwform(`<div class="field login-box-xyz" id="ts" style="width:300px;height:65px"></div><input type="hidden" name="cf-turnstile-response" id="tok">`, 'disabled')}`,
    closed('ts', TS(p === '/p1auto' ? '?auto=1' : ''), 300, 65) + passed);
  // a tick box frame in the page's own tree holds Log in (an events site)
  if (p === '/p2') return html('Login', `<h1>Log in</h1>${pwform(`<iframe id="ts" title="Widget containing checkbox for hCaptcha security challenge" src="${G}/hcaptcha.com/captcha/v1/x/static/hcaptcha.html?size=normal" width="302" height="76" style="border:0"></iframe><textarea name="h-captcha-response" id="tok" style="display:none"></textarea>`, 'disabled')}`, passed);
  // the box is in the email form, its answer field empty, and the button is NOT held: the site refuses what is sent without it (a code site)
  if (p === '/p3') return html('Log In', `<h1>Log In</h1>${pwform(`<div class="field turnstile-field" id="ts" style="width:300px;height:65px"></div><input type="hidden" name="cf-turnstile-response" id="tok">`)}`,
    `window.NEED=true;` + closed('ts', TS(), 300, 65) + passed);
  // a background check: a badge, an empty answer field, and a button that only waits for typing (a site-builder). Not a human check
  if (p === '/p4') return html('Log in', `<h1>Log in</h1>${pwform(`<textarea name="g-recaptcha-response" id="tok" style="display:none"></textarea>`, 'disabled')}
    <div class="grecaptcha-badge" style="position:fixed;right:0;bottom:10px;width:256px;height:60px"><iframe title="reCAPTCHA" src="${G}/recaptcha/enterprise/anchor?size=invisible" width="256" height="60" style="border:0"></iframe></div>`,
    `for(const e of document.querySelectorAll('#f input'))e.addEventListener('input',()=>{document.getElementById('go').disabled=![...document.querySelectorAll('#f input')].every(x=>x.value);});`);
  // a tick box that belongs to another form (a newsletter box at the foot of the page)
  if (p === '/p5') return html('Log in', `<h1>Log in</h1>${pwform('')}<hr><form onsubmit="return false"><label>News by email <input type="text" name="news"></label>
    <iframe title="reCAPTCHA" src="${G}/recaptcha/api2/anchor?size=normal" width="304" height="78" style="border:0"></iframe><textarea name="g-recaptcha-response" style="display:none"></textarea><button>Subscribe</button></form>`);
  return null;
}
function googlePage(u) {
  const p = u.pathname;
  if (p === '/v3/signin/accountchooser') return html('Sign in - Google Accounts', `<h1>Choose an account</h1><ul><li><div role="link" tabindex="0" data-identifier="${OWNER}"><div>Owner Example</div><div>${OWNER}</div></div></li></ul>`,
    `for(const t of document.querySelectorAll('[data-identifier]'))t.onclick=()=>{hit('tile');location=${JSON.stringify(A)}+'/cb';};`);
  if (p.startsWith('/recaptcha/') && u.searchParams.get('size') === 'invisible') return html('reCAPTCHA', '<div>protected by reCAPTCHA</div><a href="#">Privacy</a> - <a href="#">Terms</a>');
  if (p.startsWith('/recaptcha/') || p.startsWith('/hcaptcha.com/')) return html('check', `<div id="c" role="checkbox" tabindex="0" aria-checked="false" aria-label="I'm not a robot" style="width:24px;height:24px;border:2px solid #555"></div><span>I'm not a robot</span>`,
    `document.getElementById('c').onclick=e=>{e.target.setAttribute('aria-checked','true');hit('ticked');parent.postMessage({ts:'t'},'*');};`);
  // the real box keeps its tick box in a closed shadow root inside its own frame; with ?auto it passes by itself after 3 s
  if (p.startsWith('/challenges.cloudflare.com/')) return html('Widget', `<div id="h"></div>`, `(()=>{const r=document.getElementById('h').attachShadow({mode:'closed'});r.innerHTML='<label><input type="checkbox"> Verify you are human</label>';
    r.querySelector('input').onclick=()=>{hit('ticked');parent.postMessage({ts:'t'},'*');};${u.searchParams.has('auto') ? `setTimeout(()=>parent.postMessage({ts:'t'},'*'),3000);` : ''}})();`);
  return null;
}

function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A + ',' + B + ',' + G, PROCURATOR_VAULT_TEST_GOOGLE: G}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
const google = async (url, origins) => { const prep = await driver({op: 'prepare', login_url: url, origins: origins || [A], google: true}); if (!prep.ok) return prep; return driver({op: 'google', origins: origins || [A], account: OWNER}); };
const fill = () => driver({op: 'fill', origins: [A], secret: {username: OWNER, password: PASS}, prefs: {}});
async function withPage(fn) { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await fn(b.contexts()[0].pages()[0], b.contexts()[0]); } finally { await b.close(); } }
const tabs = () => withPage((p, c) => c.pages().map(x => x.url()));
// the owner, at the computer: a real click on the tick box, after ms
const ownerTicks = ms => sleep(ms).then(() => withPage(async page => { const [x, y] = await page.evaluate(() => { const r = document.getElementById('ts').getBoundingClientRect(); return [r.x, r.y]; }); await page.mouse.click(x + 18, y + 20); }));
const hits = n => HITS.filter(h => h === n).length;
const J = o => { const c = {...o}; delete c.draft; return JSON.stringify(c) + ' hits=' + [...new Set(HITS)].join(',') + ' req=' + REQ.join(' '); };

before(async () => {
  server = await new Promise(res => { const s = http.createServer((q, r) => {
    const host = String(q.headers.host || ''), u = new URL(q.url, 'http://x');
    if (u.pathname === '/hit') { HITS.push(u.searchParams.get('n')); r.writeHead(204, {'access-control-allow-origin': '*'}); return r.end(); }
    if (u.pathname === '/favicon.ico') { r.writeHead(204); return r.end(); }
    const g = host.startsWith('accounts.localhost');
    if (!g) REQ.push(u.pathname + u.search);
    let h = g ? googlePage(u) : sitePage(u, host), status = h ? 200 : 404;
    if (h === 'never') return;
    if (h && typeof h === 'object') { status = h.status; h = h.body; }
    r.writeHead(status, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
  const port = server.address().port;
  A = 'http://127.0.0.1:' + port; B = 'http://localhost:' + port; G = 'http://accounts.localhost:' + port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault196-'));
  cdpPort = 9300 + Math.floor(Math.random() * 300);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await sleep(200); } }
});
after(() => { chrome.kill(); server.close(); });
beforeEach(() => { HITS = []; REQ = []; wallAt = 0; plainHome = false; });

// ---------------------------------------------------------------- (1) the saved address is where the search starts
test('a saved address with a dead one-time token: the home page is opened, the site\'s own Sign In is followed, and the sign-in completes', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/identity/signin?token=tid%3Aold', origins: [A]});
  assert.equal(prep.ok, true, J(prep)); assert.equal(prep.start, 'home', J(prep)); assert.equal(prep.step, 'password', J(prep));
  assert.deepEqual(REQ.slice(0, 3), ['/identity/signin?token=tid%3Aold', '/identity/signin', '/'], 'saved, then without its query, then home: ' + REQ.join(' '));
  assert.equal(hits('try-again'), 0, 'nothing is pressed on the error page');
  const out = await fill();
  assert.equal(out.status, 'signed_in', J(out));
  assert.deepEqual(await tabs(), [A + '/home']);
});
test('the survey (the sign-in agent\'s reading) starts from the home page too, not from the error page', async () => {
  const out = await driver({op: 'outline', login_url: A + '/identity/signin?token=tid%3Aold', origins: [A], fresh: true});
  assert.equal(out.ok, true, J(out));
  const text = JSON.stringify(out.outline);
  assert.ok(!/went wrong/i.test(text), 'the outline is not the error page');
  assert.ok(/Sign In/.test(text), 'the outline shows the home page\'s Sign In');
});
test('Sign in with Google from a dead saved address: home, the site\'s Sign In, then Google\'s button', async () => {
  const out = await google(A + '/identity/signin?token=tid%3Aold');
  assert.equal(out.status, 'signed_in', J(out));
  assert.equal(hits('site-google'), 1); assert.equal(hits('tile'), 1); assert.equal(hits('typed'), 0, J(out));
});
test('Google login, dead saved address, a home page that says only "Account": not taken for "already signed in"', async () => {
  plainHome = true;
  const prep = await driver({op: 'prepare', login_url: A + '/identity/signin?token=tid%3Aold', origins: [A], google: true});
  assert.equal(prep.ok, true, J(prep)); assert.equal(prep.start, 'home', J(prep)); assert.equal(prep.step, 'google', J(prep));
});
test('a saved address that works is used as it is: nothing else is opened', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/ok/login', origins: [A]});
  assert.equal(prep.ok, true, J(prep)); assert.equal(prep.start, 'saved'); assert.deepEqual(REQ, ['/ok/login'], REQ.join(' '));
});
test('a saved address the site answers with 404: the home page, then the form', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/moved/login', origins: [A]});
  assert.equal(prep.ok, true, J(prep)); assert.equal(prep.start, 'home', J(prep)); assert.equal(prep.step, 'password');
});
test('a saved address that never answers: one start, "did not load", inside the time the server waits', async () => {
  const t0 = Date.now(), out = await driver({op: 'prepare', login_url: A + '/slow/login?x=1', origins: [A]});
  assert.equal(out.ok, false, J(out)); assert.equal(out.reason, 'page_did_not_load', J(out));
  assert.ok(Date.now() - t0 < 40000, String(Date.now() - t0));
  assert.equal(REQ.filter(r => r === '/').length, 0, 'the home page is not tried after 22 s: ' + REQ.join(','));
});
test('a site that refuses every start with 403 and shows no check: said so, nothing pressed', async () => {
  const prep = await driver({op: 'prepare', login_url: B + '/signin?x=1', origins: [B]});
  assert.equal(prep.ok, false, J(prep)); assert.equal(prep.reason, 'site_refuses_this_browser', J(prep));
});

// ---------------------------------------------------------------- (2) Google's way: a check counts only when it is in the way
test('a user box the old rule did not know (type=text, autocomplete=off) and a tick box in the email form: Google\'s button is pressed, the box never', async () => {
  const out = await google(A + '/g1');
  assert.equal(out.status, 'signed_in', J(out));
  assert.equal(hits('ticked') + hits('typed') + hits('email-submit'), 0, J(out));
});
test('a wait page that stays is a whole-page check: refused, nothing pressed', async () => {
  const out = await google(A + '/g3');
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'site_shows_human_check_page', J(out)); assert.equal(HITS.length, 0, J(out));
});
test('a wait page that clears by itself after 6.5 s is waited for (before: refused after 3 s)', async () => {
  const out = await google(A + '/g3b');
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(hits('ticked'), 0);
});
test('Google\'s button disabled while the page loads: waited for, then pressed', async () => {
  const out = await google(A + '/ghold');
  assert.equal(out.status, 'signed_in', J(out));
});
test('Google\'s button held by a tick box: the owner ticks it and the sign-in goes on, on the same page', async () => {
  const [out] = await Promise.all([google(A + '/gtick'), ownerTicks(6000)]);
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(hits('ticked'), 1, 'the owner\'s tick, once: ' + J(out));
});
test('Google\'s button held by a tick box nobody ticks: the check is named, nothing pressed', async () => {
  const out = await google(A + '/gtick');
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'site_wants_human_check', J(out));
  assert.deepEqual(out.check, {kind: 'tick', maker: 'hcaptcha', where: 'page', state: 'open'}, J(out)); assert.equal(HITS.length, 0, J(out));
});
test('Google\'s button disabled for good with no check on the page: its own word', async () => {
  const out = await google(A + '/gnever');
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'google_button_disabled', J(out));
});

// ---------------------------------------------------------------- (3) the password way: the check first, the typing after
test('a box in a closed shadow root holds Log In: seen and named at prepare (before: step "password")', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/p1', origins: [A]});
  assert.equal(prep.ok, true, J(prep)); assert.equal(prep.step, 'check', J(prep));
  assert.deepEqual(prep.check, {kind: 'tick', maker: 'turnstile', where: 'form', state: 'open'}, J(prep));
});
test('…nobody ticks it: named as a human check and the boxes cleared (before: "submit_never_enabled", no word about a check)', async () => {
  await driver({op: 'prepare', login_url: A + '/p1', origins: [A]});
  const out = await fill();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'site_wants_human_check', J(out)); assert.equal(out.cleared, true, J(out));
  assert.equal(hits('ticked') + hits('pw-submit'), 0, J(out));
});
test('…the owner ticks it while the vault waits: typed only after the tick, signed in on the same page', async () => {
  await driver({op: 'prepare', login_url: A + '/p1', origins: [A]});
  const [out] = await Promise.all([fill(), ownerTicks(3500)]);
  assert.equal(out.status, 'signed_in', J(out));
  assert.equal(hits('ticked'), 1, J(out)); assert.ok(HITS.indexOf('ticked') < HITS.indexOf('typed'), 'tick before typing: ' + HITS.join(','));
  assert.deepEqual(REQ.filter(r => r === '/p1'), ['/p1'], 'the page was not loaded again');
});
test('…the box passes by itself after 3 s: no owner needed', async () => {
  await driver({op: 'prepare', login_url: A + '/p1auto', origins: [A]});
  const out = await fill();
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(hits('ticked'), 0);
  assert.ok(HITS.indexOf('token-set') < HITS.indexOf('typed'), HITS.join(','));
});
test('a tick box frame in the page\'s own tree holds Log in: named with its maker; the owner\'s tick lets it through', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/p2', origins: [A]});
  assert.equal(prep.step, 'check', J(prep)); assert.equal(prep.check && prep.check.maker, 'hcaptcha', J(prep));
  const [out] = await Promise.all([fill(), ownerTicks(4000)]);
  assert.equal(out.status, 'signed_in', J(out)); assert.ok(HITS.indexOf('ticked') < HITS.indexOf('typed'), HITS.join(','));
});
test('a box that may pass by itself, with a button that is NOT held, and the site refuses what is sent without it: 6 s of waiting, sent once, named as a human check, never a wrong password', async () => {
  await driver({op: 'prepare', login_url: A + '/p3', origins: [A]});
  const out = await fill();
  assert.equal(out.status, 'failed', J(out)); assert.equal(out.reason, 'site_wants_human_check', J(out));
  assert.equal(hits('sent-without-check'), 1, J(out)); assert.equal(hits('ticked'), 0, J(out));
  assert.ok(HITS.indexOf('typed') >= 0, 'typed after the 6 s: ' + J(out));
});
test('…the owner ticks that box in the first seconds: typed after the tick, signed in', async () => {
  await driver({op: 'prepare', login_url: A + '/p3', origins: [A]});
  const [out] = await Promise.all([fill(), ownerTicks(3000)]);
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(hits('sent-without-check'), 0, J(out));
  assert.ok(HITS.indexOf('ticked') < HITS.indexOf('typed'), HITS.join(','));
});
test('a tick box only a person can pass, nobody ticks it: nothing is typed at all', async () => {
  await driver({op: 'prepare', login_url: A + '/p2', origins: [A]});
  const out = await fill();
  assert.equal(out.status, 'refused', J(out)); assert.equal(out.reason, 'site_wants_human_check', J(out)); assert.equal(out.typed, false);
  assert.deepEqual(out.check, {kind: 'tick', maker: 'hcaptcha', where: 'form', state: 'open'}, J(out));
  assert.equal(hits('typed') + hits('ticked'), 0, J(out));
});
test('a background check (a badge, an empty answer field) and a button that only waits for typing: not a human check', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/p4', origins: [A]});
  assert.equal(prep.step, 'password', J(prep)); assert.equal(prep.check, undefined, J(prep));
  const out = await fill();
  assert.equal(out.status, 'signed_in', J(out));
});
test('a tick box that belongs to another form on the page (a newsletter box): not in the way', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/p5', origins: [A]});
  assert.equal(prep.step, 'password', J(prep));
  const out = await fill();
  assert.equal(out.status, 'signed_in', J(out)); assert.equal(hits('ticked'), 0);
});
