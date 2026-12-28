'use strict';
// Driver 0.51.0 (web 0.59.15, Dec 27, 2026; a signing site on the PC: "wants to know your location"). Chrome's own permission boxes are
// no part of any page: no read showed them and nothing could close them. Here a real Chrome with a real window shows its real boxes
// (they exist only with a window, so the test brings its own screen, Xvfb); the site is a stand-in on this machine.
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http'), net = require('node:net');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromePath, driverPath: PLAYWRIGHT} = require('./driver-test-env.cjs');
const which = n => String(process.env.PATH || '').split(':').map(d => path.join(d, n)).find(p => fs.existsSync(p));
const CHROME = chromePath(), XVFB = which('Xvfb');
const skip = !CHROME || typeof require(PLAYWRIGHT).chromium?.launch !== 'function' ? 'no Chrome or no real driver library on this machine' : !XVFB ? 'no Xvfb on this machine' : false;
const T = (name, f) => test(name, {skip, timeout: 60000}, f);
let S, O2, screen, chrome, cdpPort, dir, server, watch, sock, EV = [];
const PAGE = `<!doctype html><title>Sign</title><h1>Review and sign</h1><input id="name" value=""><button id="loc" onclick="geo()">Find me</button>
<button id="note" onclick="Notification.requestPermission().then(x=>log('note '+x))">Notify</button><button id="cam" onclick="navigator.mediaDevices.getUserMedia({video:true}).then(()=>log('cam ok'),e=>log('cam '+e.name))">Camera</button><pre id="l"></pre>
<script>const log=x=>{document.getElementById('l').textContent+=x+';'};window.leaves=0;const geo=()=>navigator.geolocation.getCurrentPosition(()=>log('loc ok'),e=>log('loc '+e.code));
addEventListener('beforeunload',e=>{window.leaves++;e.preventDefault();e.returnValue='x';});</script>`;
const wait = ms => new Promise(r => setTimeout(r, ms));
const until = async (f, ms = 8000) => { for (const end = Date.now() + ms; Date.now() < end; await wait(150)) { const v = await f(); if (v) return v; } return null; };
const say = m => new Promise(r => { let b = ''; const c = net.connect(sock); c.setEncoding('utf8'); c.on('data', d => b += d); c.on('end', () => r(JSON.parse(b))); c.on('error', () => r(null)); c.write(JSON.stringify(m) + '\n'); });
const over = async f => { const {chromium} = require(PLAYWRIGHT); const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { return await f(b.contexts()[0], b); } finally { await b.close(); } };
const inPage = (url, f, a) => over(async c => { const p = c.pages().find(x => x.url().startsWith(url)); return p.evaluate(f, a); });
const press = (url, id) => over(async c => { const p = c.pages().find(x => x.url().startsWith(url)); await p.click('#' + id); });
const open = url => over(async c => { const p = c.pages().find(x => !x.isClosed()); await p.goto(url); return p.url(); });
const tabs = () => over(async c => c.pages().map(p => p.url()));
const state = (url, name) => inPage(url, n => navigator.permissions.query({name: n}).then(x => x.state), name);
const startWatch = mode => new Promise(res => {
  sock = path.join(dir, 'ask.sock'); EV = [];
  watch = spawn(process.execPath, [path.join(__dirname, 'runner.cjs'), '--watch', 'http://127.0.0.1:' + cdpPort, sock, mode], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PLAYWRIGHT}});
  let o = ''; watch.stdout.on('data', d => { o += d; let i; while ((i = o.indexOf('\n')) >= 0) { try { const e = JSON.parse(o.slice(0, i)); EV.push(e); if (e.event === 'ready') res(); } catch {} o = o.slice(i + 1); } });
});
const asked = kind => until(() => EV.find(e => e.event === 'ask' && e.kinds.includes(kind) && !EV.some(x => x.event === 'ask_closed' && x.id === e.id)));
function run(input) {
  return new Promise(res => {
    const p = spawn(process.execPath, [path.join(__dirname, 'runner.cjs')], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PLAYWRIGHT}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {});
    p.on('close', () => res(JSON.parse(out.trim().split('\n').pop())));
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, box_socket: sock, url: S + '/', origin: S, site_domain: '*', proto: 41, ...input}));
  });
}

before(async () => {
  if (skip) return;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'asks-'));
  server = await new Promise(r => { const s = http.createServer((q, a) => { a.writeHead(200, {'content-type': 'text/html'}); a.end(PAGE); }); s.listen(0, '127.0.0.1', () => r(s)); });
  S = 'http://sign.localhost:' + server.address().port; O2 = 'http://shop.localhost:' + server.address().port;
  const no = 90 + process.pid % 400; screen = spawn(XVFB, [':' + no, '-screen', '0', '1200x900x24'], {stdio: 'ignore'}); await wait(900);
  cdpPort = await new Promise(r => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)); }); });
  chrome = spawn(CHROME, ['--user-data-dir=' + path.join(dir, 'p'), '--remote-debugging-port=' + cdpPort, '--no-first-run', '--no-default-browser-check', '--window-size=1100,800', '--use-fake-device-for-media-stream',
    ...(process.getuid?.() === 0 || process.env.CI ? ['--no-sandbox'] : []), 'about:blank'], {env: {...process.env, DISPLAY: ':' + no}, stdio: 'ignore'});
  await until(async () => { try { return (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).ok; } catch { return false; } }, 20000);
  await startWatch('fresh');
});
after(async () => { for (const p of [watch, chrome, screen]) p?.kill('SIGKILL'); server?.close(); await wait(300); if (dir) fs.rmSync(dir, {recursive: true, force: true, maxRetries: 5}); });

T('a location box is noticed and named with its site; a page read says so; the page can be used meanwhile', async () => {
  await open(S + '/'); await press(S, 'loc');
  const e = await asked('geolocation'); assert.ok(e, JSON.stringify(EV)); assert.equal(e.origin, S);
  const r = await run({operation: 'snapshot'}); assert.equal(r.ok, true, JSON.stringify(r).slice(0, 300));
  assert.deepEqual(r.snapshot.chrome_ask, {kinds: ['geolocation'], origin: S}); assert.match(r.snapshot.text, /Review and sign/);
  assert.equal((await run({operation: 'snapshot', proto: 40})).snapshot.chrome_ask, undefined);     // an older server is told nothing it does not know
});
T('Never: the page gets its answer, the box is gone, the page stays as it was, and the next question is answered at once', async () => {
  await inPage(S, () => { document.getElementById('name').value = 'typed before'; window.mark = 7; });
  const had = await tabs(), r = await say({cmd: 'permission', origin: S, kinds: ['geolocation'], decision: 'never'});
  assert.deepEqual(r, {ok: true, closed: 1, open: 1});
  const p = await inPage(S, () => ({log: document.getElementById('l').textContent, name: document.getElementById('name').value, mark: window.mark, url: location.href}));
  assert.deepEqual(p, {log: 'loc 1;', name: 'typed before', mark: 7, url: S + '/'}); assert.deepEqual(await tabs(), had);
  assert.equal(await state(S, 'geolocation'), 'denied'); assert.ok(await until(() => EV.some(e => e.event === 'ask_closed')));
  assert.equal((await run({operation: 'snapshot'})).snapshot.chrome_ask, undefined);
  await press(S, 'loc'); await wait(2500);                                                             // it asks again: answered at once, no box
  assert.match(await inPage(S, () => document.getElementById('l').textContent), /loc 1;loc 1;/); assert.equal(EV.filter(e => e.event === 'ask').length, 1);
  assert.ok(!EV.some(e => e.event === 'dialog'), 'no "Leave site?" box is left open');
});
T('another website still asks; "this time" allows it until its last tab is gone', async () => {
  await open(O2 + '/'); await press(O2, 'loc'); assert.equal((await asked('geolocation'))?.origin, O2);
  assert.equal((await say({cmd: 'permission', origin: O2, kinds: ['geolocation'], decision: 'once'})).closed, 1); assert.equal(await state(O2, 'geolocation'), 'granted');
  await open(S + '/'); await wait(3500); await open(O2 + '/'); assert.equal(await state(O2, 'geolocation'), 'prompt');
});
T('with several tabs the box belongs to the tab in front', async () => {
  const front = O2.replace('shop', 'maps');
  await over(async c => { const p = await c.newPage(); await p.goto(front.replace('maps', 'other') + '/?behind'); const q = await c.newPage(); await q.goto(front + '/?front'); await q.click('#loc'); });
  assert.equal((await asked('geolocation'))?.origin, front);
  assert.equal((await say({cmd: 'permission', origin: front, kinds: ['geolocation'], decision: 'never'})).closed, 1);
  await over(async c => { for (const p of c.pages()) if (/behind|front/.test(p.url())) await p.close(); });
});
T('notifications and a camera are told apart; a box that goes with its page is reported closed', async () => {
  await press(O2, 'note'); assert.ok(await asked('notifications'));
  assert.equal((await say({cmd: 'permission', origin: O2, kinds: ['notifications'], decision: 'never'})).closed, 1); assert.equal(await state(O2, 'notifications'), 'denied');
  await press(O2, 'cam'); const c = await asked('camera'); assert.ok(c);
  await open(S + '/?next'); assert.ok(await until(() => EV.some(e => e.event === 'ask_closed' && e.id === c.id)));
});
T('the owner\'s rules are set again for a new watch; a box from before it is not guessed at; nonsense is refused', async () => {
  watch.kill('SIGKILL'); await wait(800); assert.equal(await state(S, 'geolocation'), 'prompt', 'a decision lives as long as the watch');
  await startWatch('again');
  assert.deepEqual(await say({cmd: 'permission_rules', rules: {[S]: {geolocation: 'never'}, 'javascript:1': {geolocation: 'always'}, [O2]: {geolocation: 'maybe', cookies: 'never'}}}), {ok: true, set: 1});
  assert.equal(await state(S, 'geolocation'), 'denied');
  for (const bad of [{origin: 'chrome://settings', kinds: ['geolocation'], decision: 'never'}, {origin: S, kinds: ['cookies'], decision: 'never'}, {origin: S, kinds: ['geolocation'], decision: 'yes'}])
    assert.equal((await say({cmd: 'permission', ...bad})).ok, false);
  assert.deepEqual(await say({cmd: 'permission', origin: S, kinds: ['geolocation'], decision: 'forget'}), {ok: true, closed: 0, open: 0}); assert.equal(await state(S, 'geolocation'), 'prompt');
});
