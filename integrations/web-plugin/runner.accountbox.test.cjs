'use strict';
// Driver 0.50.0 (Dec 27, 2026; a job site on the PC: "Sign in to jobs.example with google.com · Continue as Alex"). Chrome's own account
// box is no part of any page: no read showed it and nothing could press it. Here a real Chrome shows its real box for a stand-in Google
// that has the FedCM addresses; invented sites and accounts only.
const {test, before, after, beforeEach} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromePath, driverPath: PLAYWRIGHT} = require('./driver-test-env.cjs');
const CHROME = chromePath(), skip = !CHROME || typeof require(PLAYWRIGHT).chromium?.launch !== 'function' ? 'no Chrome or no real driver library on this machine' : false;
const T = (name, f) => test(name, {skip}, f);
const OWNER = 'owner@example.com', OTHER = 'other.person@example.com';
let S, B, G, E, chrome, cdpPort, dir, server, watch, sock;
const M = {}, HITS = [], ISSUED = [];
const html = (title, body, script = '') => `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>
const hit=n=>navigator.sendBeacon('/hit?n='+encodeURIComponent(n));${script}</script></body></html>`;
const ask = (idp, mode) => `navigator.credentials.get({identity:{${mode === 'active' ? "mode:'active'," : ''}providers:[{configURL:${JSON.stringify(idp + '/gsi/fedcm.json')},clientId:'x',nonce:'n'}]},mediation:'required'})
  .then(c=>{hit('token');${M.stay ? "document.getElementById('who').textContent='Signed in as Owner';" : `location=${JSON.stringify((M.land === 'other' ? B : '') + '/home')};`}},x=>{hit('ended:'+x.name);})`;
const page = u => u.pathname === '/home' ? html('Home', '<h1>Welcome, Owner</h1><a href="/signout">Log out</a>')
  : u.pathname !== '/jobs' ? null
    : html('Apply', `<h1>Apply for this job</h1><p id="who">Log in or sign up to apply. Up to $168/hr.</p><button id="go">Continue</button>
      ${M.button === 'frame' ? `<iframe title="Sign in with Google Button" src="${G}/gsi/button?client_id=x" width="320" height="48" style="border:0"></iframe>` : ''}
      ${M.button === 'own' ? `<button onclick="hit('own');${M.window ? `window.open('${G + M.window}','g','width=480,height=600')` : 'press()'}">Continue with Google</button>` : ''}`,
      `function press(){hit('pressed');${ask(M.idp === 'evil' ? E : G, 'active')};}
       addEventListener('message',e=>{if(e.data&&e.data.press)press();if(e.data&&e.data.done){hit('window-done');location='/home';}});${M.onetap ? ask(M.idp === 'evil' ? E : G, 'passive') : ''}`);
function run(input, ms = 60000) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'runner.cjs')], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PLAYWRIGHT, PROCURATOR_TEST_GOOGLE: G}});
    let out = ''; const t = setTimeout(() => p.kill(), ms);
    p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { clearTimeout(t); const L = out.trim().split('\n').map(x => { try { return JSON.parse(x); } catch { return {}; } }); const r = L[L.length - 1]; r.effects = L.filter(x => x.event === 'effect_started').length; res(r); });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, box_socket: sock, url: S + '/jobs', origin: S, site_domain: '*', proto: 40, adopt_tabs: true, ...input}));
  });
}
const open = () => run({operation: 'init', url: S + '/jobs'});
const read = (proto = 40) => run({operation: 'snapshot', proto});
const go = async (step = {}) => {
  const r = await read(); const key = require('./runner.cjs').pageKey(r.snapshot.url);
  return run({operation: 'act', expected_mode: 'page', expected_page: key, steps: [{kind: 'account_box', ...step}]});
};
// the watch the worker starts with every browser (runner.cjs --watch URL SOCKET): it holds the listener for Chrome's box
const CRASHED = [];
const startWatch = mode => new Promise(res => {
  sock = path.join(dir, 'box.sock');
  watch = spawn(process.execPath, [path.join(__dirname, 'runner.cjs'), '--watch', 'http://127.0.0.1:' + cdpPort, sock, ...(mode ? [mode] : [])], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PLAYWRIGHT, PROCURATOR_TEST_GOOGLE: G}, stdio: ['pipe', 'pipe', 'ignore']});
  let o = ''; watch.stdout.on('data', d => { o += d; if (o.includes('"ready"')) res(); });
});
const over = async f => { const {chromium} = require(PLAYWRIGHT); const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await f(b.contexts()[0]); } finally { await b.close(); } };
const tabs = () => over(async c => c.pages().map(p => p.url()));
const hits = n => HITS.filter(h => h === n || (n.endsWith(':') && h.startsWith(n))).length;
const J = o => JSON.stringify({...o, snapshot: o.snapshot && {url: o.snapshot.url, box: o.snapshot.chrome_box, text: String(o.snapshot.text).slice(0, 80)}}) + ' hits=' + HITS.join(',') + ' issued=' + ISSUED.join(' | ');

before(async () => {
  if (skip) return;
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
        return json({accounts: M.accounts.map((a, i) => ({id: String(i + 1), email: a.email, name: a.name || 'Owner Example', given_name: 'Owner', approved_clients: a.first ? [] : ['x']}))}); }
      if (u.pathname === '/gsi/fedcm/issue') { let b = ''; q.on('data', d => b += d); return q.on('end', () => { ISSUED.push((idp === E ? 'EVIL ' : '') + b);
        json(M.issue === 'verify' ? {continue_on: '/v3/signin/challenge/pk'} : {token: 'tok'}, {'access-control-allow-origin': q.headers.origin || '*', 'access-control-allow-credentials': 'true'}); }); }
      r.writeHead(200, {'content-type': 'text/html; charset=utf-8', 'set-login': 'logged-in'});
      const done = `opener.postMessage({done:1},'*');window.close();`;
      if (u.pathname === '/v3/signin/challenge/pk') return r.end(html('Sign in - Google Accounts', `<h1>Verify it's you</h1><p>Use your passkey</p><button onclick="hit('verify-continue')">Continue</button>`));
      if (u.pathname === '/choose') return r.end(html('Sign in - Google Accounts', '<h1>Choose an account</h1>' + M.accounts.map(a => `<div role="link" tabindex="0" data-identifier="${a.email}" style="padding:12px" onclick="hit('tile:${a.email}');${a.first ? "location='/consent'" : done}">${a.email}</div>`).join('') + '<div role="link">Use another account</div>'));
      if (u.pathname === '/consent') return r.end(html('Sign in - Google Accounts', `<h1>Sign in to jobs.example.com</h1><p>Google will share your name, email address, language preference and profile picture with jobs.example.com.</p><button onclick="hit('cancel');window.close()">Cancel</button><button onclick="hit('agree');${done}">Continue</button>`));
      if (u.pathname === '/access') return r.end(html('Sign in - Google Accounts', `<h1>jobs.example.com wants access to your Google Account</h1><p>See, edit, create and delete all of your Google Drive files</p><button onclick="hit('agree')">Continue</button>`));
      if (u.pathname === '/signin') return r.end(html('Sign in - Google Accounts', `<h1>Sign in</h1><input type="email" id="identifierId" oninput="hit('typed-at-google')">`));
      return r.end(html('Button', `<div role="button" id="b" style="border:1px solid #888;padding:10px;width:280px">Continue as Owner</div>`, `document.getElementById('b').onclick=()=>{hit('gsi');parent.postMessage({press:1},'*');};`));
    }
    const h = page(u); r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
  const port = server.address().port;
  S = 'http://jobs.localhost:' + port; B = 'http://home.localhost:' + port; G = 'http://accounts.localhost:' + port; E = 'http://evil.localhost:' + port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'box050-')); cdpPort = 9600 + Math.floor(Math.random() * 300);
  chrome = spawn(CHROME, ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort, '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
  chrome.on('exit', (c, sig) => { if (sig && sig !== 'SIGTERM') CRASHED.push(sig); });
  await startWatch();
});
after(() => { if (skip) return; watch.kill(); chrome.kill(); server.close(); });
beforeEach(async () => { if (skip) return;
  Object.assign(M, {accounts: [{email: OWNER}], idp: '', issue: '', button: '', onetap: false, window: '', land: '', stay: false});
  await over(async c => { const p = await c.newPage(); for (const q of c.pages()) if (q !== p) await q.close(); for (const o of [G, E]) await p.goto(o + '/gsi/button'); });
  HITS.length = 0; ISSUED.length = 0; });

T("the box that stands over the page is read: whose it is, for which site, which account; an older server is not told", async () => {
  M.onetap = true;
  await open(); const r = await read(), b = r.snapshot.chrome_box;
  assert.ok(b, J(r)); assert.equal(b.type, 'AccountChooser'); assert.equal(b.for_this_site, true); assert.equal(b.site, 'jobs.localhost');
  assert.deepEqual(b.accounts, [{index: 0, name: 'Owner Example', email: OWNER, google: true, used_here: true}]);
  assert.equal((await read(39)).snapshot.chrome_box, undefined); assert.equal(ISSUED.length, 0, 'reading picks nothing');
  const again = await read(); assert.ok(again.snapshot.chrome_box, 'and the box is still there for the owner');
});
T('no box: nothing is said', async () => { await open(); const r = await read(); assert.equal(r.snapshot.chrome_box, undefined, J(r)); });
T('"Continue as Owner" in the box: pressed once, and the page the site goes to is returned', async () => {
  M.onetap = true; await open();
  const r = await go();
  assert.equal(r.ok, true, J(r)); assert.equal(r.account_box.status, 'continued', J(r)); assert.equal(r.account_box.email, OWNER); assert.equal(r.account_box.pressed_button, false);
  assert.equal(ISSUED.length, 1, J(r)); assert.match(ISSUED[0], /account_id=1&/); assert.match(ISSUED[0], /disclosure_text_shown=false/);
  assert.match(r.snapshot.url, /\/home$/, J(r)); assert.match(r.snapshot.text, /Welcome, Owner/); assert.equal(r.effects, 1);
});
T('a site that stays on its page after it', async () => {
  M.onetap = true; M.stay = true; await open();
  const r = await go({account: OWNER});
  assert.equal(r.account_box.status, 'continued', J(r)); assert.match(r.snapshot.text, /Signed in as Owner/, J(r)); assert.equal(r.snapshot.chrome_box, undefined);
});
T("Google's framed button, no box yet: the button is pressed, then the box is answered", async () => {
  M.button = 'frame'; await open();
  const r = await go({account: OWNER});
  assert.equal(r.account_box.status, 'continued', J(r)); assert.equal(r.account_box.pressed_button, true); assert.equal(hits('gsi'), 1); assert.equal(ISSUED.length, 1, J(r)); assert.match(r.snapshot.url, /\/home$/);
});
T("the site's own \"Continue with Google\" button", async () => {
  M.button = 'own'; await open();
  const r = await go();
  assert.equal(r.account_box.status, 'continued', J(r)); assert.equal(hits('own'), 1); assert.equal(ISSUED.length, 1);
});
T('two accounts: none is guessed; the named one is picked', async () => {
  M.accounts = [{email: OTHER, name: 'Other Person'}, {email: OWNER}]; M.onetap = true; await open();
  const a = await go();
  assert.equal(a.account_box.status, 'stopped', J(a)); assert.equal(a.account_box.reason, 'which_account'); assert.equal(a.account_box.box.accounts.length, 2); assert.equal(ISSUED.length, 0); assert.equal(a.effects, 0);
  const b = await go({account: 'Owner@Example.COM'});
  assert.equal(b.account_box.status, 'continued', J(b)); assert.match(ISSUED[0], /account_id=2&/);
});
T('an account that is not in the box: nothing is pressed', async () => {
  M.onetap = true; await open();
  const r = await go({account: 'someone@example.com'});
  assert.equal(r.account_box.reason, 'account_not_there', J(r)); assert.equal(ISSUED.length, 0);
});
T('the first time on this website: only with the owner\'s yes to exactly that', async () => {
  M.accounts = [{email: OWNER, first: true}]; M.onetap = true; await open();
  const a = await go();
  assert.equal(a.account_box.reason, 'first_time', J(a)); assert.equal(a.account_box.email, OWNER); assert.equal(ISSUED.length, 0);
  const b = await go({account: OWNER, first_time_ok: true});
  assert.equal(b.account_box.status, 'continued', J(b)); assert.equal(ISSUED.length, 1, J(b)); assert.match(ISSUED[0], /disclosure_text_shown=true/);
});
T("a box of another company's is never pressed", async () => {
  M.idp = 'evil'; M.onetap = true; await open();
  const r = await go({account: OWNER, first_time_ok: true});
  assert.equal(r.account_box.reason, 'not_google', J(r)); assert.equal(ISSUED.length, 0);
});
T("Google's own window: the account's tile, and back on the site", async () => {
  M.button = 'own'; M.window = '/choose'; M.accounts = [{email: OTHER}, {email: OWNER}]; await open();
  const a = await go();
  assert.equal(a.account_box.reason, 'which_account', J(a)); assert.deepEqual(a.account_box.accounts, [{email: OTHER}, {email: OWNER}]); assert.equal((await tabs()).length, 1, 'its window is closed again');
  const b = await go({account: OWNER});
  assert.equal(b.account_box.status, 'continued', J(b)); assert.equal(hits('tile:' + OWNER), 1); assert.equal(hits('tile:' + OTHER), 0); assert.match(b.snapshot.url, /\/home$/, J(b)); assert.equal((await tabs()).length, 1);
});
T("Google's window, first time: its Continue only with the owner's yes, once; a request for access never", async () => {
  M.button = 'own'; M.window = '/choose'; M.accounts = [{email: OWNER, first: true}]; await open();
  const a = await go({account: OWNER});
  assert.equal(a.account_box.reason, 'first_time', J(a)); assert.equal(hits('agree'), 0); assert.equal((await tabs()).length, 1);
  const b = await go({account: OWNER, first_time_ok: true});
  assert.equal(b.account_box.status, 'continued', J(b)); assert.equal(hits('agree'), 1); assert.match(b.snapshot.url, /\/home$/);
  M.window = '/access'; await open(); HITS.length = 0;
  const c = await go({account: OWNER, first_time_ok: true});
  assert.equal(c.account_box.reason, 'google_asks_access', J(c)); assert.equal(hits('agree'), 0); assert.equal((await tabs()).length, 1);
});
T('Google wants the owner himself: nothing is pressed there and the window stays for him', async () => {
  M.issue = 'verify'; M.onetap = true; await open();
  const r = await go();
  assert.equal(r.account_box.reason, 'google_wants_the_owner', J(r)); assert.equal(r.account_box.window_open, true); assert.equal(hits('verify-continue'), 0);
  assert.equal((await tabs()).length, 2);
  for (let i = 0; i < 3; i++) await read();
  assert.deepEqual(CRASHED, [], 'reading the page while Google checks the owner must not end Chrome');
  const s = await read(); assert.ok(s.snapshot, JSON.stringify(s)); assert.match(s.snapshot.url, /\/jobs$/, 'the assistant still reads the site, not Google\'s window');
});
T('Google is signed out in this browser: said, nothing typed', async () => {
  M.button = 'own'; M.window = '/signin'; await open();
  const r = await go();
  assert.equal(r.account_box.reason, 'google_signed_out', J(r)); assert.equal(hits('typed-at-google'), 0);
});
T('neither a box nor a button: nothing happens', async () => {
  await open(); const r = await go(); assert.equal(r.ok, true, J(r)); assert.equal(r.account_box.status, 'no_box'); assert.equal(r.effects, 0);
});
T('the box does not change what a reviewed page is: the exact-page check passes with it open', async () => {
  await open(); const a = await read(); M.onetap = true; await open(); const b = await read();
  const {digest} = require('./runner.cjs'); assert.ok(b.snapshot.chrome_box); assert.equal(digest(a.snapshot), digest(b.snapshot));
});
T('the owner picks the account himself and Google wants to see him; a watch that starts again in that moment does not end Chrome', async () => {
  M.issue = 'verify'; M.onetap = true; await open();
  await go(); await over(async c => { for (const p of c.pages()) if (!p.url().startsWith(S)) await p.close(); });
  watch.kill(); await new Promise(r => setTimeout(r, 300)); await startWatch('again');
  const a = await read(); assert.equal(a.ok, true, J(a)); assert.equal(a.snapshot.chrome_box, undefined); assert.deepEqual(CRASHED, []);
  M.issue = ''; await open(); const b = await read(); assert.ok(b.snapshot.chrome_box, 'from the next page on it listens again: ' + J(b));
  assert.equal((await go()).account_box.status, 'continued');
});
T('no watch (a cloud browser): the page is read as always, and only Google\'s button and window are used', async () => {
  const keep = sock; sock = undefined;
  try {
    M.onetap = true; await open(); const r = await read(); assert.equal(r.ok, true); assert.equal(r.snapshot.chrome_box, undefined);
    M.onetap = false; M.button = 'own'; M.window = '/choose'; await open(); const b = await go({account: OWNER}); assert.equal(b.account_box.status, 'continued', J(b));
  } finally { sock = keep; }
});
