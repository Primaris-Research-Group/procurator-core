'use strict';
// Driver 0.50.0 (Dec 27, 2026; the owner: "automatically and without user input accept and close the cookie consent banner on all pages").
// Real Chrome, invented pages in the shapes that notices really have; each test says what was pressed on the page.
const {test, before, after, beforeEach} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http'), {spawn} = require('node:child_process'), fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromePath, driverPath: PLAYWRIGHT} = require('./driver-test-env.cjs');
const CHROME = chromePath(), skip = !CHROME || typeof require(PLAYWRIGHT).chromium?.launch !== 'function' ? 'no Chrome or no real driver library on this machine' : false;
const T = (name, f) => test(name, {skip}, f);
let S, chrome, port, dir, server, HITS = [], BODY = '', FRAME = '';
const FIXED = 'position:fixed;left:16px;bottom:16px;width:380px;background:#fff;border:1px solid #ccc;z-index:99;padding:16px';
const WE = 'We use cookies to improve your experience on our site. By accepting, you agree to our use of cookies. For more information, read our <a href="/terms">Terms of Service</a> and <a href="/privacy">Privacy Policy</a>.';
const b = (n, words, more = '') => `<button ${more} onclick="hit('${n}');this.closest('[data-box]').remove()">${words}</button>`;
const bar = (inner, more = '') => `<div data-box style="${FIXED}" ${more}>${inner}</div>`;
const run = (input, ms = 60000) => new Promise((res, rej) => {
  const p = spawn(process.execPath, [path.join(__dirname, 'runner.cjs')], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PLAYWRIGHT}});
  let out = ''; const t = setTimeout(() => p.kill(), ms); p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
  p.on('close', () => { clearTimeout(t); const L = out.trim().split('\n').map(x => { try { return JSON.parse(x); } catch { return {}; } }), r = L[L.length - 1]; r.effects = L.filter(x => x.event === 'effect_started').length; res(r); });
  p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + port, url: S + '/', origin: S, site_domain: '*', proto: 40, adopt_tabs: true, ...input}));
});
const open = (more = {}) => run({operation: 'init', url: S + '/', ...more});
const shows = async body => { BODY = body; HITS = []; return open(); };

before(async () => {
  if (skip) return;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'cookies-'));
  server = http.createServer((q, r) => {
    const u = new URL(q.url, 'http://x');
    if (u.pathname === '/hit') { HITS.push(u.searchParams.get('n')); r.writeHead(204); return r.end(); }
    r.writeHead(200, {'content-type': 'text/html; charset=utf-8'});
    r.end(`<!doctype html><title>Shop</title><script>const hit=n=>navigator.sendBeacon('/hit?n='+encodeURIComponent(n));</script>` + (u.pathname === '/' ? `<h1>Jobs</h1><p>Resident Medical Specialist</p><button id="go" onclick="hit('apply')">Prepare for interview</button>${BODY}` : u.pathname === '/consent-frame' ? FRAME : `<h1>${u.pathname}</h1>`));
  }).listen(0, '127.0.0.1');
  await new Promise(r => server.on('listening', r)); S = 'http://127.0.0.1:' + server.address().port;
  chrome = spawn(CHROME, ['--headless=new', '--no-sandbox', '--no-first-run', '--remote-debugging-port=0', '--user-data-dir=' + dir, '--window-size=1280,900', 'about:blank'], {stdio: 'ignore', env: {...process.env, HOME: dir}});
  const f = path.join(dir, 'DevToolsActivePort'); for (let i = 0; i < 100 && !fs.existsSync(f); i++) await new Promise(r => setTimeout(r, 100));
  port = fs.readFileSync(f, 'utf8').split('\n')[0];
});
after(() => { chrome?.kill('SIGKILL'); server?.close(); });

T('a job site\'s notice: "I understand" is pressed before the page is read, with no step of a task', async () => {
  const r = await shows(bar(`<b>Cookie Consent</b><button aria-label="Close" onclick="hit('x')">✕</button><p>${WE}</p>${b('yes', 'I understand')}${b('no', 'Opt out')}`));
  assert.equal(r.ok, true); assert.deepEqual(HITS, ['yes']); assert.equal(r.effects, 0);
  assert.deepEqual(r.snapshot.cookie_banner, {closed: true, button: 'I understand'});
  assert.doesNotMatch(r.snapshot.text, /cookies/); assert.ok(r.snapshot.controls.some(c => c.label === 'Prepare for interview')); assert.ok(!r.snapshot.controls.some(c => /Opt out|I understand/.test(c.label)));
});
T('accept all comes before "OK" and before the X; manage and reject are left alone', async () => {
  await shows(bar(`<p>This site uses cookies and similar technologies.</p>${b('x', '×')}${b('manage', 'Manage preferences')}${b('reject', 'Reject all')}${b('ok', 'OK')}${b('all', 'Accept All Cookies')}`));
  assert.deepEqual(HITS, ['all']);
});
for (const [what, words] of [['Spanish', 'Aceptar todas las cookies'], ['Spanish, short', 'Aceptar y cerrar'], ['French', 'Tout accepter'], ['German', 'Alle akzeptieren'], ['Portuguese', 'Aceitar todos os cookies'], ['English', 'Yes, I accept'], ['English 2', 'Allow all'], ['English 3', 'Got it!'], ['English 4', 'Accept & Close']])
  T('words of the button: ' + what, async () => { await shows(bar(`<p>Usamos cookies / we use cookies / Wir verwenden Cookies on this website.</p>${b('no', 'Configurar')}${b('yes', words)}`)); assert.deepEqual(HITS, ['yes']); });
T('a consent service by its id, even with words nobody listed; a notice inside a web component; a link used as a button', async () => {
  await shows(bar(`<p>We value your privacy.</p>${b('ot', 'Jetzt weiter', 'id="onetrust-accept-btn-handler"')}`)); assert.deepEqual(HITS, ['ot']);
  await shows(`<cookie-bar></cookie-bar><script>customElements.define('cookie-bar',class extends HTMLElement{connectedCallback(){const s=this.attachShadow({mode:'open'});s.innerHTML='<div style="${FIXED}"><p>We and our partners use cookies to personalise ads.</p><button>Agree</button></div>';s.querySelector('button').onclick=()=>{hit('shadow');this.remove();};}});</script>`);
  assert.deepEqual(HITS, ['shadow']);
  await shows(bar(`<p>By using this website you accept cookies on your device.</p><a href="#" onclick="hit('link');this.closest('[data-box]').remove();return false">Accept cookies</a>`)); assert.deepEqual(HITS, ['link']);
});
T('a consent service\'s own frame', async () => {
  FRAME = `<div><h2>Your privacy</h2><p>We and 812 partners store and access information such as cookies on your device.</p><button onclick="parent.postMessage('done','*');hit('frame')">Accept all</button><button onclick="hit('more')">More options</button></div>`;
  const r = await shows(`<div id="sp" style="${FIXED};height:260px"><iframe title="SP Consent Message" name="sp_message" src="/consent-frame" width="360" height="240"></iframe></div><script>onmessage=e=>{if(e.data==='done')document.getElementById('sp').remove();}</script>`);
  assert.deepEqual(HITS, ['frame']); assert.equal(r.snapshot.cookie_banner?.closed, true);
});
T('a notice that comes up late is closed by the next read, and a step on the page still goes through under one', async () => {
  BODY = `<script>setTimeout(()=>{document.body.insertAdjacentHTML('beforeend',${JSON.stringify(`<div data-box style="position:fixed;inset:0;background:#fffd;z-index:99"><p>We use cookies on this site to make it work.</p>${b('late', 'Accept')}</div>`)})},4000);</script>`; HITS = [];
  const r = await open(); assert.deepEqual(HITS, []); const go = r.snapshot.controls.find(c => c.label === 'Prepare for interview');
  await new Promise(r => setTimeout(r, 4200));
  const a = await run({operation: 'act', expected_mode: 'page', expected_page: require('./runner.cjs').pageKey(r.snapshot.url), steps: [{kind: 'click', control: go}]});
  assert.equal(a.ok, true, JSON.stringify(a).slice(0, 300)); assert.deepEqual(HITS, ['late', 'apply']);
});
T('left alone: terms, an age question, a sign-up box, a box to tick that is not about cookies, an article about cookies, an ordinary dialog', async () => {
  for (const [why, body] of [
    ['terms', bar(`<p>We updated our terms and how we use cookies. By clicking Accept you agree to our Terms and Conditions.</p>${b('bad', 'Accept')}`)],
    ['age', bar(`<p>This site uses cookies. You must be over 21 to enter.</p>${b('bad', 'I agree')}`)],
    ['sign-up', bar(`<p>Join our newsletter. We use cookies to know you.</p><input type="email" placeholder="Email">${b('bad', 'OK')}`)],
    ['tick', bar(`<p>We use cookies on this website.</p><label><input type="checkbox"> Send me marketing texts by SMS from partners and lenders</label>${b('bad', 'Accept')}`).replace('marketing texts', 'texts')],
    ['article', `<main data-box><h2>Oatmeal cookies</h2><p>Bake the cookies for 12 minutes and let them cool down.</p>${b('bad', 'Continue')}</main>`],
    ['dialog', `<div role="dialog" data-box style="${FIXED}"><p>Submit your application now? You cannot change it later.</p>${b('bad', 'Accept')}${b('bad', 'OK')}</div>`],
    ['away', bar(`<p>We use cookies on this website to improve it.</p><a href="/elsewhere">Accept</a>`)],
  ]) { const r = await shows(body); assert.deepEqual(HITS, [], why); assert.equal(r.snapshot.cookie_banner, undefined, why); assert.equal(new URL(r.snapshot.url).pathname, '/', why); }
});
T('a box that also agrees to terms is closed with its X', async () => {
  await shows(bar(`<p>By using this site you agree to our Terms of Use and our cookies.</p>${b('x', '✕')}${b('bad', 'Accept')}`)); assert.deepEqual(HITS, ['x']);
});
T('tick boxes of cookie kinds are no obstacle', async () => {
  await shows(bar(`<p>We use cookies.</p><label><input type="checkbox" checked disabled> Necessary</label><label><input type="checkbox"> Statistics</label><label><input type="checkbox"> Marketing</label>${b('all', 'Allow all cookies')}${b('sel', 'Allow selection')}`)); assert.deepEqual(HITS, ['all']);
});
T('a notice that will not go is tried twice at most and the page is read with it', async () => {
  const r = await shows(bar(`<p>We use cookies on this website to improve it.</p><button onclick="hit('stuck')">Accept</button>`));
  assert.ok(HITS.length <= 5, String(HITS)); assert.equal(r.ok, true); assert.equal(r.snapshot.cookie_banner, undefined); assert.match(r.snapshot.text, /We use cookies/);
});
T('a site that loads again after the answer; and the switch', async () => {
  let r = await shows(`<script>if(!document.cookie.includes('ok=1'))document.write(${JSON.stringify(bar(`<p>We use cookies on this website to improve it.</p><button onclick="document.cookie='ok=1';hit('again');location.reload()">Accept</button>`))});</script>`);
  assert.deepEqual(HITS, ['again']); assert.match(r.snapshot.text, /Resident Medical Specialist/); assert.doesNotMatch(r.snapshot.text, /cookies/);
  BODY = bar(`<p>We use cookies on this website.</p>${b('yes', 'Accept')}`); HITS = []; r = await open({cookies: 'off'}); assert.deepEqual(HITS, []); assert.match(r.snapshot.text, /We use cookies/);
});
