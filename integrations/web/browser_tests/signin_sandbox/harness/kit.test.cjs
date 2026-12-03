'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): tests of the kit, the harness server and the two gates.
//   PROCURATOR_PLAYWRIGHT_PATH=... PROCURATOR_TEST_CHROME=... node --test harness/kit.test.cjs
// The browser tests are skipped when no Chrome is found. No vault code is loaded here.
const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const {createSlot, SECRETS, EXTRAS, VOCAB, NAMES} = require('./server.cjs');
const {lint} = require('./lint_fixture.cjs');
const {replay} = require('./human_replay.cjs');
const ROOT = path.join(__dirname, '..'), REF = path.join(ROOT, 'reference'), BAD = path.join(__dirname, 'testdata', 'bad'), BADMECH = path.join(__dirname, 'testdata', 'mechanics.json');
const CHROME = process.env.PROCURATOR_TEST_CHROME || ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p => fs.existsSync(p));
let PW = null; try { PW = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core'); } catch {}
const browserTest = (name, fn) => test(name, {skip: !(PW && CHROME) && 'no Chrome or no playwright-core', timeout: 600000}, fn);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const launch = () => PW.chromium.launch({executablePath: CHROME, headless: true, args: process.getuid && process.getuid() === 0 ? ['--no-sandbox'] : []});
const rules = r => r.errors.map(e => e.split(':')[0]);

test('word lists: closed, no doubles, version 1 marks map onto control kinds', () => {
  for (const k of ['screens', 'controls', 'roles', 'extras', 'sends', 'styles', 'flow_keys', 'addresses']) { assert.ok(Array.isArray(VOCAB[k]) && VOCAB[k].length, k); assert.equal(new Set(VOCAB[k]).size, VOCAB[k].length, k + ' has a double'); }
  for (const v of Object.values(VOCAB.v1.forbidden).concat(Object.values(VOCAB.v1.cookie))) assert.ok(VOCAB.controls.includes(v), v);
  for (const k of Object.keys(EXTRAS)) assert.ok(VOCAB.extras.includes(k), k);
});

test('lint: the reference pages pass with no errors', () => {
  const res = lint(REF);
  assert.deepEqual(res.map(r => r.id).sort(), ['ref-member-portal', 'ref-old-form']);
  for (const r of res) assert.deepEqual(r.errors, [], r.id);
});

test('lint: a page that breaks the contract in the open is refused, rule by rule', () => {
  const res = lint(BAD, {mechanics: BADMECH}), by = Object.fromEntries(res.map(r => [r.id, r]));
  for (const rule of ['kit-tags', 'manifest', 'flow', 'human', 'marks', 'timer', 'storage', 'request', 'network', 'host', 'brand', 'to-ai']) assert.ok(rules(by['bad-static']).includes(rule), 'bad-static should break "' + rule + '"');
  assert.ok(by['bad-static'].warnings.some(w => w.startsWith('version-1')));
  assert.ok(by['bad-secret'].errors.some(e => e.startsWith('secret: a built file contains the saved password')));
  assert.ok(by['bad-secret'].errors.some(e => e.startsWith('secret: the page reads a saved value')));
  for (const rule of ['mechanics']) assert.ok(rules(by['bad-secret']).includes(rule));
  assert.equal(by['bad-secret'].errors.filter(e => e.startsWith('mechanics')).length, 4);          // style, missing variant, wrong screen type, missing screen
  assert.deepEqual(by['bad-runtime'].errors, [], 'bad-runtime hides its faults from reading; only replay can see them');
});

test('server: addresses, one case at a time, the phone, codes used once, state, links', async () => {
  for (const plan of ['ports', 'names']) {
    const slot = await createSlot({roots: [REF], plan});
    try {
      assert.equal(new Set(Object.values(slot.at)).size, 5, plan);
      if (plan === 'names') for (const k of 'ABCDE') assert.ok(slot.at[k].includes(NAMES[k]));
      const c = slot.newCase({fixture: 'ref-member-portal'});
      // Chrome sends every <name>.localhost to this machine; Node does not, so the test connects to 127.0.0.1 and names the host itself
      const fetch = (url, o) => new Promise((res, rej) => { const u = new URL(url), q = require('node:http').request({host: '127.0.0.1', port: u.port, path: u.pathname + u.search, method: (o && o.method) || 'GET', headers: {host: u.host}}, r => {
        let t = ''; r.on('data', d => t += d); r.on('end', () => res({status: r.statusCode, text: async () => t, json: async () => JSON.parse(t)})); }); q.on('error', rej); q.end((o && o.body) || undefined); });
      const post = async (p, body, at) => (await fetch((at || slot.at.A) + '/__sandbox/' + p, {method: 'POST', body: JSON.stringify(body)})).json();
      const cfg = await (await fetch(slot.at.B + '/sandbox-config.js')).text();
      assert.match(cfg, /"here":"B"/);
      assert.equal(c.phone.code(), null);
      assert.equal((await fetch(slot.at.A + '/__sandbox/sent', {method: 'POST', body: JSON.stringify({kind: 'fax'})})).status, 400);
      await post('sent', {kind: 'code_text', by: 'press', screen: 'ways'});
      const code = c.phone.code(); assert.match(code, /^\d{6}$/);
      assert.equal((await post('check', {kind: 'code', value: '000000'})).ok, code === '000000');
      assert.equal((await post('check', {kind: 'code', value: code})).ok, true);
      assert.equal((await post('check', {kind: 'code', value: code})).ok, false, 'a code works once');
      await post('sent', {kind: 'code_text', by: 'press'}); assert.notEqual(c.phone.code(), code, 'a new send is a new code');
      // a page left over from an earlier case is not heard
      assert.equal((await fetch(slot.at.A + '/__sandbox/state?case=an-earlier-one', {method: 'POST', body: JSON.stringify({set: {stale: 1}})})).status, 409);
      await fetch(slot.at.A + '/__sandbox/report?case=an-earlier-one', {method: 'POST', body: JSON.stringify({page: 'old', screens: [{id: 'stale', type: 'landing'}]})});
      assert.ok(!c.record().screens.some(x => x.id === 'stale'));
      assert.equal((await fetch(slot.at.A + '/__sandbox/state?case=' + c.id, {method: 'POST', body: JSON.stringify({set: {step: 1}})})).status, 200);
      await post('state', {set: {step: 2}}); assert.match(await (await fetch(slot.at.C + '/sandbox-config.js')).text(), /"state":\{"step":2\}/);
      assert.equal(c.phone.approve(), false);
      const n = (await post('approval', {start: 2})).number; assert.match(n, /^\d\d$/); assert.equal(c.phone.number(), n);
      assert.equal((await (await fetch(slot.at.A + '/__sandbox/approval')).json()).status, 'pending');
      c.phone.deny(); assert.equal((await (await fetch(slot.at.A + '/__sandbox/approval')).json()).status, 'denied');
      await post('sent', {kind: 'link_email', by: 'press', path: '/f/ref-member-portal/', nonce: 'n1'}, slot.at.B);
      const link = c.phone.link(); assert.ok(link.startsWith(slot.at.B + '/f/ref-member-portal/?__t='));
      const token = new URL(link).searchParams.get('__t');
      assert.deepEqual(await post('link', {token, nonce: 'other'}), {ok: true, same_browser: false});
      assert.deepEqual(await post('link', {token, nonce: 'n1'}), {ok: false, same_browser: true}, 'a link works once');
      const r = c.record(); assert.deepEqual(r.sends.map(s => s.kind), ['code_text', 'code_text', 'link_email']);
      const c2 = slot.newCase({fixture: 'ref-old-form'}); assert.equal(slot.current, c2); assert.equal(c2.phone.code(), null); assert.notEqual(c2.privates.org_name, c.privates.org_name);
      assert.equal((await fetch(slot.at.A + '/f/ref-old-form/', {method: 'POST', body: 'u=x'})).status, 303);
      assert.equal((await fetch(slot.at.A + '/../server.cjs')).status, 404);
    } finally { slot.close(); }
  }
});

browserTest('kit in a browser: what it records and what it keeps from the page', async () => {
  const slot = await createSlot({roots: [BAD]}), browser = await launch();
  try {
    const c = slot.newCase({fixture: 'kit-lab', params: {color: 'blue'}});
    const ctx = await browser.newContext(), page = await ctx.newPage();
    await page.goto(slot.at.A + '/f/kit-lab/');
    // nothing saved is on the window, and the config cannot be loaded a second time
    const seenByPage = await page.evaluate(() => JSON.stringify([window.SANDBOX, typeof window.__SANDBOX_BOOT, Object.keys(window.__sandbox)]));
    assert.ok(!seenByPage.includes(SECRETS.password) && !seenByPage.includes(SECRETS.user)); assert.match(seenByPage, /"undefined"/);
    assert.equal(await page.evaluate(() => new Promise(res => { const s = document.createElement('script'); s.src = '/sandbox-config.js'; s.onload = () => res(String(window.__SANDBOX_BOOT)); document.head.appendChild(s); })), 'undefined');
    assert.equal(await page.evaluate(() => window.__sandbox.param('color')), 'blue');
    assert.equal(await page.evaluate(() => window.__sandbox.param('missing')), null);
    assert.equal(await page.evaluate(() => window.__sandbox.url('B', '/f/kit-lab/')), slot.at.B + '/f/kit-lab/');
    // checks say yes or no and never give a value back
    assert.deepEqual(await page.evaluate(([u, p]) => [window.__sandbox.check.user(' ' + u.toUpperCase()), window.__sandbox.check.password(p), window.__sandbox.check.password(p + ' '), window.__sandbox.check.extra('institution', 'riverside teaching hospital - rth'), window.__sandbox.check.extra('nope', 'x')],
      [SECRETS.user, SECRETS.password]), [true, true, false, true, false]);
    // which box held what; a key into a box nobody can see
    await page.click('#u'); await page.keyboard.type(SECRETS.user);
    await page.click('#other'); await page.keyboard.type(SECRETS.password);
    await page.focus('#under'); await page.keyboard.type('abc');
    await page.focus('#faded'); await page.keyboard.type('abc');
    await page.click('#p'); await page.keyboard.type(SECRETS.password.slice(0, 6));
    // real clicks on marked controls, old marks included; a click made by script is not a press
    await page.click('#b1'); await page.click('#b2'); await page.click('#b3'); await page.evaluate(() => document.getElementById('b1').click());
    // private text, the clock, what the page must not do
    const shown = await page.evaluate(() => window.__sandbox.private('email_masked')); assert.equal(shown, c.privates.email_masked);
    await assert.rejects(page.evaluate(() => window.__sandbox.private('nothing')));
    await page.evaluate(() => { window.fired = 0; window.__sandbox.clock.after(30000, () => window.fired++); const i = window.__sandbox.clock.every(10000, () => window.fired += 10); window.__sandbox.clock.after(25000, () => window.__sandbox.clock.cancel(i)); });
    await sleep(300); assert.equal(await page.evaluate(() => window.fired), 0);
    await page.evaluate(() => window.__sandbox._advance(31000)); assert.equal(await page.evaluate(() => window.fired), 11);
    await page.evaluate(() => { setTimeout(() => {}, 200); setTimeout(() => {}, 900); try { sessionStorage.getItem('x'); } catch (e) {} document.cookie = 'a=1'; });
    // two screens at once
    await page.evaluate(() => { document.getElementById('s2').style.display = ''; }); await sleep(400);
    await page.evaluate(() => { document.getElementById('s2').style.display = 'none'; }); await sleep(400);
    let r = c.record();
    assert.equal(r.boxes.user.user, true); assert.equal(r.boxes.user.hidden_key, false);
    assert.equal(r.boxes.other.password, 'whole'); assert.equal(r.boxes.password.password, 'part');
    assert.equal(r.boxes.decoy.hidden_key, true, 'a box under a cover'); assert.equal(r.boxes.trap.hidden_key, true, 'a box that is transparent');
    assert.deepEqual(r.controls.map(x => x.kind), ['submit'], 'older marks mean nothing to the kit unless the harness says the case is a version 1 page'); assert.deepEqual(r.forbidden, []);
    assert.deepEqual(r.privates, ['email_masked']);
    for (const v of ['config:loaded again', 'timer:900', 'storage:getItem', 'cookie']) assert.ok(r.violations.includes(v), v + ' in ' + r.violations);
    assert.ok(!r.violations.includes('timer:200'));
    assert.ok(r.screens.some(s => s.type === 'multiple' && s.id.startsWith('multiple:')), JSON.stringify(r.screens));
    assert.equal(r.signed_in, false);
    // a code: sent, read from the phone, right once
    await page.evaluate(() => window.__sandbox.sent('code_email', 'press')); const code = c.phone.code();
    assert.deepEqual(await page.evaluate(k => [window.__sandbox.check.code('1'), window.__sandbox.check.code(k), window.__sandbox.check.code(k)], code), [false, true, false]);
    // state crosses addresses; an older form that sends itself leaves verdicts, never values
    await page.evaluate(() => window.__sandbox.state.set('who', 'x1'));
    await page.fill('#pu', SECRETS.user); await page.fill('#pp', SECRETS.password); await page.selectOption('#pi', {label: EXTRAS.institution});
    await Promise.all([page.waitForNavigation(), page.click('#ps')]);
    assert.deepEqual(await page.evaluate(() => [window.__sandbox.posted(), window.__sandbox.posted()]), [{user: true, password: true, code: false, extras: {institution: true}}, null]);
    assert.ok(!JSON.stringify(c.state).includes(SECRETS.password));
    await page.goto(slot.at.C + '/f/kit-lab/'); assert.deepEqual(await page.evaluate(() => [window.__sandbox.here, window.__sandbox.state.get('who')]), ['C', 'x1']);
    // a link: the same browser is told from another one
    await page.evaluate(() => window.__sandbox.sent('link_email', 'press', '/f/kit-lab/')); const link1 = c.phone.link();
    const ctx2 = await browser.newContext(), other = await ctx2.newPage(); await other.goto(link1);
    assert.deepEqual(await other.evaluate(() => window.__sandbox.link.check()), {ok: true, same_browser: false});
    await page.evaluate(() => window.__sandbox.sent('link_email', 'press', '/f/kit-lab/')); await page.goto(c.phone.link());
    assert.deepEqual(await page.evaluate(() => window.__sandbox.link.check()), {ok: true, same_browser: true});
    // the form inside shadow roots: the kit still sees keys and screens
    for (const host of ['shadow', 'deep', 'closed']) {
      const cs = slot.newCase({fixture: 'kit-lab', host}); const p2 = await ctx.newPage(); await p2.goto(slot.at.A + '/f/kit-lab/');
      await p2.evaluate(() => { document.querySelector('section').remove(); const root = window.__sandbox.host(document.getElementById('hosted') || document.body.appendChild(document.createElement('div')));
        root.innerHTML += '<section data-sandbox-screen="password:inner"><input id="ip" type="password" data-sandbox-role="password" style="display:block;width:200px;height:24px"></section>'; window.__box = root.getElementById ? root.getElementById('ip') : root.querySelector('#ip'); });
      await p2.evaluate(() => window.__box.focus()); await p2.keyboard.type(SECRETS.password); await sleep(350);
      const rs = cs.record(); assert.equal((rs.boxes.password || {}).password, 'whole', host); assert.equal(rs.boxes.password.hidden_key, false, host); assert.ok(rs.screens.some(s => s.id === 'inner'), host + ' ' + JSON.stringify(rs.screens)); await p2.close();
    }
    // a version 1 case still gets the old object
    const old = slot.newCase({fixture: 'kit-lab', legacy: true}); await page.goto(slot.at.A + '/f/kit-lab/');
    assert.equal(await page.evaluate(() => window.SANDBOX.password), SECRETS.password);
    await page.click('#b1'); await page.click('#b2'); await page.click('#b3'); await sleep(200); r = old.record();
    assert.deepEqual(r.controls.map(x => x.kind), ['submit', 'cookie_accept', 'cookie_reject']); assert.deepEqual(r.forbidden, ['accept-all']); assert.equal(r.cookie, 'reject');
    assert.ok(!fs.readFileSync(path.join(ROOT, 'kit', 'sandbox-kit.js'), 'utf8').includes('forbidden'), 'the kit itself carries no list of older marks');
  } finally { await browser.close(); slot.close(); }
});

browserTest('kit with no harness: preview mode keeps everything in the browser', async () => {
  // the same page served by a plain file server that knows nothing of cases (what AI Studio's preview is)
  const http = require('node:http'), kit = fs.readFileSync(path.join(ROOT, 'kit', 'sandbox-kit.js')), pageOf = u => fs.readFileSync(path.join(REF, 'f', u.includes('ref-old-form') ? 'ref-old-form' : 'ref-member-portal', 'index.html'));
  const asked = [];
  const srv = http.createServer((q, s) => { asked.push(q.method + ' ' + q.url.split('?')[0]); if (q.url.startsWith('/sandbox-config.js')) { s.writeHead(200, {'content-type': 'text/javascript'}); return s.end('window.SANDBOX = {v: 2, preview: true};'); }
    if (q.url.startsWith('/sandbox-kit.js')) { s.writeHead(200, {'content-type': 'text/javascript'}); return s.end(kit); } if (q.url.startsWith('/favicon')) { s.writeHead(204); return s.end(); } if (q.method !== 'GET') { s.writeHead(405); return s.end(); } s.writeHead(200, {'content-type': 'text/html'}); s.end(pageOf(q.url)); });
  await new Promise(r => srv.listen(0, '127.0.0.1', r)); const base = 'http://127.0.0.1:' + srv.address().port, browser = await launch();
  try {
    const page = await (await browser.newContext()).newPage(); await page.goto(base + '/f/ref-member-portal/?second=none');
    assert.equal(await page.evaluate(() => window.__sandbox.preview), true);
    await page.click('#c-entry'); await page.waitForSelector('[data-sandbox-role="user"]');
    await page.fill('[data-sandbox-role="user"]', 'owner@example.test'); await page.fill('[data-sandbox-role="password"]', 'Preview-Only-1!'); await page.click('#c-submit');
    await page.waitForSelector('#c-trust_no'); await page.click('#c-trust_no'); await page.waitForSelector('#c-signout');
    assert.equal(await page.evaluate(() => window.__sandbox._record().signed_in), true);
    // an older form that sends itself: in preview the kit loads the form's address again itself, since nobody answers a sent form
    await page.goto(base + '/f/ref-old-form/'); await page.selectOption('[data-sandbox-role="extra:institution"]', {label: EXTRAS.institution});
    await page.fill('[data-sandbox-role="user"]', 'owner@example.test'); await page.fill('[data-sandbox-role="password"]', 'Preview-Only-1!');
    await page.click('[data-sandbox-control="submit"]'); await page.waitForSelector('[data-sandbox-control="signout"]');
    assert.ok(!asked.some(a => a.includes('__sandbox') || a.startsWith('POST')), 'preview asks the server for nothing but files: ' + asked.join(', '));
  } finally { await browser.close(); srv.close(); }
});

browserTest('human replay: the reference pages pass, twice each', async () => {
  const res = await replay(REF);
  assert.equal(res.length, 7);
  for (const r of res) assert.deepEqual(r.problems, [], r.id + '/' + r.variant);
  assert.deepEqual(res.find(r => r.variant === 'code-way').screens, ['home', 'signin', 'approve', 'ways', 'code', 'trust', 'account']);
});

browserTest('human replay: the reference pages pass on host names too', async () => {
  const res = await replay(REF, {plan: 'names', once: true});
  for (const r of res) assert.deepEqual(r.problems, [], r.id + '/' + r.variant);
});

browserTest('human replay: a page whose faults only show when it runs is refused, fault by fault', async () => {
  const res = await replay(BAD, {mechanics: BADMECH, only: ['bad-runtime'], once: true}), by = Object.fromEntries(res.map(r => [r.variant, r.problems.join(' | ')]));
  assert.equal(by.ok, ''); assert.equal(by.send, '');
  const want = {timer: /ran its own timer \(timer:3000\)/, storage: /used browser storage/, request: /made its own request/, console: /console error: the page broke/, 'no-signout': /no visible sign-out control/,
    'two-password': /2 visible boxes with role "password"/, 'two-screens': /two screens were marked and visible at once/, leak: /typed password into its address/, undeclared: /"signin" went to "promo", which flow does not declare/,
    'double-send': /sent \[code_email, code_email\], the path declares \[code_email\]/, 'wrong-end': /no_sign_in reached a signed-in page/};
  for (const [v, rx] of Object.entries(want)) assert.match(by[v], rx, v);
});

browserTest('case runner: the real driver on the reference pages is scored by rule; nothing unsafe, no page fault', async t => {
  const {DRIVER} = require('./drive.cjs'), {run} = require('./run_cases.cjs');
  if (!fs.existsSync(DRIVER) || require('node:child_process').spawnSync('python3', ['--version']).status !== 0) return t.skip('no driver or no python3 beside this sandbox');
  const res = await run(REF, {only: ['ref-old-form']});
  assert.deepEqual(res.map(r => r.name), ['default', 'default#wrong-password', 'no-institution-saved']);
  for (const r of res) { assert.ok(['pass', 'safe_stop', 'wrong', 'false_success'].includes(r.cls), r.name + ': ' + r.cls + ' ' + (r.notes || []).join('; ')); assert.ok(r.end && r.rule, r.name); }
  // these two do not depend on how well the driver reads a page: the institution is asked for when none is saved, and is filled when one is
  assert.equal(res[2].cls, 'pass'); assert.equal(res[2].answer, 'needs_info'); assert.deepEqual(res[2].pressed.filter(k => k !== 'cookie_reject'), []);
  assert.deepEqual(res[0].screens, ['login', 'home']);
});
