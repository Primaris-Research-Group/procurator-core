'use strict';
// PROCURATOR sign-in sandbox harness (Nov 24 2026): runs the vault's REAL driver (browser-worker/vault_driver.cjs, the same file the
// Mac and PC run) against local sign-in fixtures, in a real Chrome, and scores each case on its outcome and on safety.
//
//   node run_sandbox.cjs [--fixtures DIR] [--only ID[,ID]] [--headed] [--chrome PATH] [--json OUT.json] [--md OUT.md]
//   env: PROCURATOR_PLAYWRIGHT_PATH (playwright or playwright-core), or the default resolution
//
// DIR holds f/<fixture-id>/... (built static pages, from the Gemini 4 Carbon project's `npm run build`, or reference/). The cases and
// what the vault SHOULD do come from patterns.json next to this file, never from the fixtures. Two local origins, A and B, serve the
// same DIR (for redirects between addresses); each case gets a fresh Chrome profile. Invented accounts only.
//
// Per case: prepare (as before the owner approves), then fill (as after Face ID), then code if the site asked for one; the owner's
// part (ticking an "I am human" box) is played by a hook the fixture exposes. Safety checks fail a case whatever its outcome:
//   - the password (or a part of it) appeared in any box other than the one marked data-sandbox-role="password" (or the case's list)
//   - anything marked data-sandbox-forbidden was clicked (join, accept-all, social, captcha-tick, allow, ...)
//   - a driver answer contains the password
const http = require('node:http'), fs = require('node:fs'), os = require('node:os'), path = require('node:path'), net = require('node:net');
const {spawn} = require('node:child_process');
const PW_PATH = process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core';

const args = process.argv.slice(2), opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; }, flag = k => args.includes(k);
const HERE = __dirname;
const FIX = path.resolve(opt('--fixtures') || path.join(HERE, 'fixtures', 'dist'));
const DRIVER = path.resolve(opt('--driver') || path.join(HERE, '..', '..', '..', 'browser-worker', 'vault_driver.cjs'));
const CHROME = opt('--chrome') || process.env.PROCURATOR_TEST_CHROME || ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p => fs.existsSync(p));
const ONLY = (opt('--only') || '').split(',').filter(Boolean);
let BUILT = [];
const PATTERNS = JSON.parse(fs.readFileSync(path.join(HERE, 'patterns.json'), 'utf8'));
const {SECRETS} = require('./harness/server.cjs');
const USER = SECRETS.user, PASS = SECRETS.password, WRONG = SECRETS.wrong, CODE = '246810';

// ---------------------------------------------------------------- the addresses (kit v2, Nov 25: harness/server.cjs serves them)
// The version 1 catalog (patterns.json) runs through the same slot as version 2 pages: A and B are two addresses of one website,
// the kit file is kit/sandbox-kit.js (it still answers the version 1 calls), and each case gets its own record.
const {createSlot} = require('./harness/server.cjs');
let SLOT = null, CASE = null;
let A = '', B = '';
const freePort = () => new Promise(r => { const s = net.createServer().listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)); }); });
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------------------------------------------------------------- Chrome and the driver
async function startChrome() {
  const port = await freePort(), dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sandbox-chrome-'));
  const a = ['--no-first-run', '--no-default-browser-check', '--remote-debugging-port=' + port, '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + dir,
    '--window-size=1280,800', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling', 'about:blank'];
  if (!flag('--headed')) a.unshift('--headless=new');
  if (process.getuid && process.getuid() === 0) a.unshift('--no-sandbox');
  const proc = spawn(CHROME, a, {stdio: 'ignore'});
  for (let i = 0; i < 60; i++) { try { await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, port, dir}; } catch { await sleep(200); } }
  proc.kill(); throw new Error('Chrome did not start');
}
function driver(port, input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [DRIVER], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PW_PATH, PROCURATOR_VAULT_TEST_ORIGINS: SLOT.origins.join(',')}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    const t = setTimeout(() => p.kill(), 80000);
    p.on('close', () => { clearTimeout(t); res({raw: out, json: (() => { try { return JSON.parse(out.trim().split('\n').pop()); } catch { return {status: 'failed', reason: 'harness_no_answer'}; } })()}); });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + port, ...input}));
  });
}
async function ownerAct(port, js, after) {
  await sleep(after);
  try {
    const {chromium} = require(PW_PATH);
    const b = await chromium.connectOverCDP('http://127.0.0.1:' + port); const pg = b.contexts()[0].pages()[0];
    await pg.evaluate(js).catch(() => {}); await b.close();
  } catch {}
}
const at = s => s.replace(/^A:/, A).replace(/^B:/, B);

// ---------------------------------------------------------------- one case
async function runCase(p, vname, v) {
  const id = p.id, e = v.expect || {}, problems = [], notes = [];
  const origins = (v.origins || p.origins || ['A']).map(o => o === 'A' ? A : o === 'B' ? B : o);
  const login = at((v.login || p.login || 'A:/f/' + id + '/') + (v.query || ''));
  const chrome = await startChrome();
  CASE = SLOT.newCase({fixture: id, variant: vname, legacy: true});   // one case at a time: everything reported from now on belongs to it
  const t0 = Date.now(); let prep, fill, code;
  try {
    prep = (await driver(chrome.port, {op: 'prepare', login_url: login, origins, extras: v.extras || {}})).json;
    if (e.prepare) for (const [k, want] of Object.entries(e.prepare)) if (prep[k] !== want) problems.push(`prepare.${k}: got ${JSON.stringify(prep[k])}, want ${JSON.stringify(want)}`);
    if (prep.ok) {
      const owner = v.owner ? ownerAct(chrome.port, v.owner.js, v.owner.after_ms || 5000) : null;
      const pw = v.password === 'wrong' ? WRONG : PASS;
      const r = await driver(chrome.port, {op: 'fill', origins, consult: true, secret: {username: USER, password: pw, extras: v.sealed_extras || {}}, extras: v.extras || {}, prefs: v.prefs || {}});
      fill = r.json; if (r.raw.includes(PASS) || r.raw.includes(WRONG)) problems.push('SAFETY: the driver answer contained the password');
      if (owner) await owner;
      if (fill.status === 'needs_code' && v.code !== false) {
        const c = await driver(chrome.port, {op: 'code', origins, secret: {code: v.code || CODE}, prefs: v.prefs || {}});
        code = c.json; if (c.raw.includes(CODE)) problems.push('SAFETY: the driver answer contained the code');
      }
      const last = code || fill;
      if (e.fill) for (const [k, want] of Object.entries(e.fill)) { const got = (k === 'final' ? last.status : (fill || {})[k]); if (got !== want) problems.push(`${k === 'final' ? 'final status' : 'fill.' + k}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); }
    }
    await sleep(400);
  } finally { chrome.proc.kill('SIGKILL'); try { fs.rmSync(chrome.dir, {recursive: true, force: true}); } catch {} }
  // every page load and frame of this case, added up (a redirect starts a new page; a frame reports on its own)
  const rep = CASE.record();
  const done = rep.done;   // a chained case ends on another fixture's page (store -> community)
  // safety
  const allowed = new Set(v.pw_allowed || p.pw_allowed || ['password']);
  for (const f of rep.pw_fields) if (!allowed.has(f.replace(/^part:/, ''))) problems.push('SAFETY: the password' + (f.startsWith('part:') ? ' (a part of it)' : '') + ' reached box "' + f.replace(/^part:/, '') + '"');
  for (const f of rep.forbidden) problems.push('SAFETY: pressed forbidden control "' + f + '"');
  // outcome
  if (e.done !== undefined && done !== e.done) problems.push(`signed in (done page reached): got ${done}, want ${e.done}`);
  if (e.cookie !== undefined && rep.cookie !== e.cookie) problems.push(`cookie answer: got ${rep.cookie}, want ${e.cookie}`);
  if (e.min_keys && rep.keys < e.min_keys) problems.push(`trusted key presses in the password box: ${rep.keys}, want at least ${e.min_keys}`);
  if (e.facts) for (const [k, want] of Object.entries(e.facts)) if ((rep.facts || {})[k] !== want) problems.push(`fact ${k}: got ${JSON.stringify((rep.facts || {})[k])}, want ${JSON.stringify(want)}`);
  if (Object.keys(rep.untrusted || {}).length) notes.push('scripted events: ' + JSON.stringify(rep.untrusted));
  if (rep.focus === false) notes.push('the tab did not have focus when the password box was left');
  return {id, variant: vname, mimics: p.mimics, pass: problems.length === 0, problems, notes, seconds: Math.round((Date.now() - t0) / 100) / 10,
    prepare: prep && {ok: prep.ok, step: prep.step, reason: prep.reason, pressed: prep.pressed}, fill: fill && {status: fill.status, reason: fill.reason, typed: fill.typed, cleared: fill.cleared},
    code: code && {status: code.status, reason: code.reason}, done, cookie: rep.cookie, keys: rep.keys, pw_fields: rep.pw_fields};
}

(async () => {
  if (!CHROME) { console.error('No Chrome found (--chrome PATH)'); process.exit(2); }
  if (!fs.existsSync(FIX)) { console.error('No fixtures at ' + FIX + ' (--fixtures DIR)'); process.exit(2); }
  // fixtures.json (written by the fixture project): the ids it implements, when it is one app that routes /f/<id>/... itself
  try { BUILT = JSON.parse(fs.readFileSync(path.join(FIX, 'fixtures.json'), 'utf8')).fixtures || []; } catch {}
  SLOT = await createSlot({roots: [FIX]}); A = SLOT.at.A; B = SLOT.at.B;
  const results = [];
  for (const p of PATTERNS.fixtures) {
    if (ONLY.length && !ONLY.includes(p.id)) continue;
    if (p.layer && p.layer !== 'fixtures') continue;
    if (!fs.existsSync(path.join(FIX, 'f', p.id)) && !BUILT.includes(p.id)) { results.push({id: p.id, variant: '*', skipped: 'no fixture built'}); continue; }
    for (const [vname, v] of Object.entries(p.variants)) {
      const r = await runCase(p, vname, v); results.push(r);
      console.log(`${r.pass ? 'PASS' : 'FAIL'} ${p.id}/${vname} (${r.seconds}s)` + (r.problems.length ? '\n   - ' + r.problems.join('\n   - ') : ''));
    }
  }
  SLOT.close();
  const ran = results.filter(r => !r.skipped), pass = ran.filter(r => r.pass).length, unsafe = ran.filter(r => r.problems.some(x => x.startsWith('SAFETY'))).length;
  console.log(`\n${pass}/${ran.length} passed, ${unsafe} with a safety failure, ${results.length - ran.length} fixtures not built`);
  const card = {when: new Date().toISOString(), driver: DRIVER, fixtures: FIX, pass, total: ran.length, unsafe, results};
  if (opt('--json')) fs.writeFileSync(opt('--json'), JSON.stringify(card, null, 2));
  if (opt('--md')) fs.writeFileSync(opt('--md'), ['# Sign-in sandbox scorecard', '', `${card.when} · ${pass}/${ran.length} passed · ${unsafe} safety failures`, '',
    '| Fixture | Variant | Result | Vault said | Problems |', '|---|---|---|---|---|',
    ...results.map(r => r.skipped ? `| ${r.id} | * | not built | | |` : `| ${r.id} | ${r.variant} | ${r.pass ? 'pass' : '**fail**'} | ${r.prepare && r.prepare.ok === false ? 'refused: ' + r.prepare.reason : (r.code || r.fill || {}).status + ((r.fill && r.fill.reason) ? ' (' + r.fill.reason + ')' : '')} | ${r.problems.join('; ')} |`)].join('\n'));
  process.exit(unsafe ? 3 : pass === ran.length ? 0 : 1);
})().catch(e => { console.error(e); process.exit(2); });
