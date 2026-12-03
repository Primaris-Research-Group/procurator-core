'use strict';
// PROCURATOR sign-in suite, kit v2: a fresh Chrome for one case, and one call to the vault's REAL driver
// (browser-worker/vault_driver.cjs, the file the home browser worker runs). Shared by observe_driver.cjs and run_cases.cjs.
const fs = require('node:fs'), os = require('node:os'), path = require('node:path'), net = require('node:net'), {spawn, spawnSync} = require('node:child_process');
const PW_PATH = process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core';
const DRIVER = path.resolve(__dirname, '..', '..', '..', '..', 'browser-worker', 'vault_driver.cjs'), WEB = path.resolve(__dirname, '..', '..', '..');
const findChrome = () => process.env.PROCURATOR_TEST_CHROME || ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p => fs.existsSync(p));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); }); });

async function startChrome(o) {
  o = o || {};
  const port = await freePort(), dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sandbox-chrome-'));
  const a = ['--no-first-run', '--no-default-browser-check', '--remote-debugging-port=' + port, '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + dir, '--window-size=1280,800',
    '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling', 'about:blank'];
  if (!o.headed) a.unshift('--headless=new'); if (process.getuid && process.getuid() === 0) a.unshift('--no-sandbox');
  const proc = spawn(o.chrome || findChrome(), a, {stdio: 'ignore'});
  for (let i = 0; i < 60; i++) { try { await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, port, dir, stop() { proc.kill('SIGKILL'); try { fs.rmSync(dir, {recursive: true, force: true}); } catch {} }}; } catch { await sleep(200); } }
  proc.kill(); throw new Error('Chrome did not start');
}
// One driver call. raw is everything the driver printed: it is searched for secrets, so it is kept as it came.
const driver = (slot, port, input, o) => new Promise((res, rej) => {
  const p = spawn(process.execPath, [(o && o.driver) || DRIVER], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PW_PATH, PROCURATOR_VAULT_TEST_ORIGINS: slot.origins.join(',')}});
  let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej); const t = setTimeout(() => p.kill(), 80000);
  p.on('close', () => { clearTimeout(t); res({raw: out, json: (() => { try { return JSON.parse(out.trim().split('\n').pop()); } catch { return {status: 'failed', reason: 'harness_no_answer'}; } })()}); });
  p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + port, ...input}));
});
// Something done in the case's page from outside it (the owner's hands, or the harness reading marks). Never used by the driver.
async function inPage(port, fn, arg) {
  const {chromium} = require(PW_PATH); let b;
  try { b = await chromium.connectOverCDP('http://127.0.0.1:' + port); const pg = b.contexts()[0].pages().slice(-1)[0]; const out = []; for (const f of pg.frames()) out.push(await f.evaluate(fn, arg).catch(() => null)); return out; }
  catch { return []; } finally { if (b) await b.close().catch(() => {}); }
}
// The droplet's own code turns the machine's draft into a map when no sign-in agent has made one (signin_map.build_from_draft).
function mapFromDraft(draft, start) {
  const r = spawnSync('python3', ['-c', 'import sys,json\nsys.path.insert(0,sys.argv[1])\nimport signin_map as SM\nd=json.load(sys.stdin)\nm=SM.build_from_draft(d["draft"],d["start"])\nprint(json.dumps({"map":m,"extras":SM.extras_of(m) if m else []}))', WEB],
    {input: JSON.stringify({draft, start}), encoding: 'utf8', timeout: 15000});
  try { return JSON.parse(r.stdout.trim().split('\n').pop()); } catch { return {map: null, extras: [], error: (r.stderr || '').slice(-200)}; }
}
module.exports = {startChrome, driver, inPage, mapFromDraft, findChrome, sleep, DRIVER, PW_PATH};
