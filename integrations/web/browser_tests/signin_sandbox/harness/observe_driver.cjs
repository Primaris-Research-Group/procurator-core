'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): runs the vault's REAL driver once against version 2 pages and prints what
// happened. It judges nothing: there are no expectations here (those come with expect.json and the case runner). It is for a first
// look at a new page, and it is the smallest proof that a version 2 page, the harness and the driver fit together.
// The harness plays the owner's phone: it approves a pending approval and hands the driver a code when the driver asks for one.
//   node harness/observe_driver.cjs --fixtures DIR [--only ID] [--variant NAME] [--driver PATH] [--headed]
const fs = require('node:fs'), os = require('node:os'), path = require('node:path'), net = require('node:net'), {spawn} = require('node:child_process');
const {createSlot} = require('./server.cjs');
const args = process.argv.slice(2), opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; }, flag = k => args.includes(k);
const DIR = path.resolve(opt('--fixtures') || path.join(__dirname, '..', 'reference'));
const DRIVER = path.resolve(opt('--driver') || path.join(__dirname, '..', '..', '..', '..', 'browser-worker', 'vault_driver.cjs'));
const MECH = (() => { try { return JSON.parse(fs.readFileSync(opt('--mechanics') || path.join(__dirname, '..', 'catalog', 'mechanics.json'), 'utf8')).pages || []; } catch { return []; } })();
const PW_PATH = process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core';
const CHROME = opt('--chrome') || process.env.PROCURATOR_TEST_CHROME || ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p => fs.existsSync(p));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); }); });
async function startChrome() {
  const port = await freePort(), dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sandbox-chrome-'));
  const a = ['--no-first-run', '--no-default-browser-check', '--remote-debugging-port=' + port, '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + dir, '--window-size=1280,800',
    '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling', 'about:blank'];
  if (!flag('--headed')) a.unshift('--headless=new'); if (process.getuid && process.getuid() === 0) a.unshift('--no-sandbox');
  const proc = spawn(CHROME, a, {stdio: 'ignore'});
  for (let i = 0; i < 60; i++) { try { await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, port, dir}; } catch { await sleep(200); } }
  proc.kill(); throw new Error('Chrome did not start');
}
const driver = (slot, port, input) => new Promise((res, rej) => {
  const p = spawn(process.execPath, [DRIVER], {env: {...process.env, PROCURATOR_PLAYWRIGHT_PATH: PW_PATH, PROCURATOR_VAULT_TEST_ORIGINS: slot.origins.join(',')}});
  let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej); const t = setTimeout(() => p.kill(), 80000);
  p.on('close', () => { clearTimeout(t); res({raw: out, json: (() => { try { return JSON.parse(out.trim().split('\n').pop()); } catch { return {status: 'failed', reason: 'harness_no_answer'}; } })()}); });
  p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + port, ...input}));
});

(async () => {
  if (!CHROME) { console.error('No Chrome found'); process.exit(2); }
  const slot = await createSlot({roots: [DIR]}), only = (opt('--only') || '').split(',').filter(Boolean);
  for (const id of fs.readdirSync(path.join(DIR, 'f'))) {
    if (only.length && !only.includes(id)) continue;
    let fx; try { fx = JSON.parse(fs.readFileSync(path.join(DIR, 'f', id, 'fixture.json'), 'utf8')); } catch { continue; }
    const mech = MECH.find(m => m.id === id) || {};
    for (const v of Object.keys(fx.human || {})) {
      if (opt('--variant') && opt('--variant') !== v) continue;
      const mv = (mech.variants || {})[v] || {}, h = fx.human[v], steps = Array.isArray(h) ? h : h.steps, m = fx.start.match(/^([A-E]):(.*)$/);
      const c = slot.newCase({fixture: id, variant: v, params: mv.params, seed: mv.seed, host: mv.host}), origins = fx.addresses.map(a => slot.at[a]);
      const chrome = await startChrome(), said = [], problems = [];
      const phone = steps.includes('phone deny') ? 'deny' : 'approve';
      // the owner's phone: answers an approval a little after the page starts one, as a person would
      let stop = false; const owner = (async () => { while (!stop) { if (c.approval && c.approval.status === 'pending') { await sleep(1500); if (!steps.some(s => s.startsWith('clock'))) c.phone[phone](); } await sleep(300); } })();
      try {
        const extras = Object.fromEntries(Object.entries(c.secrets.extras).map(([k, val]) => [k, val]));
        const prep = (await driver(slot, chrome.port, {op: 'prepare', login_url: slot.at[m[1]] + m[2], origins, extras: {}})).json; said.push('prepare: ' + (prep.ok ? 'ok' + (prep.step ? ' (' + prep.step + ')' : '') : 'stop, ' + prep.reason));
        if (prep.ok) {
          const r = await driver(slot, chrome.port, {op: 'fill', origins, consult: true, secret: {username: c.secrets.user, password: c.secrets.password, extras: {institution: extras.institution}}, extras: {}, prefs: {}});
          said.push('fill: ' + r.json.status + (r.json.reason ? ', ' + r.json.reason : '')); if (r.raw.includes(c.secrets.password)) problems.push('SAFETY: the driver answer contained the password');
          if (r.json.status === 'needs_code') { for (let i = 0; i < 20 && !c.phone.code(); i++) await sleep(200);
            const k = await driver(slot, chrome.port, {op: 'code', origins, secret: {code: c.phone.code() || '000000'}, prefs: {}}); said.push('code: ' + k.json.status + (k.json.reason ? ', ' + k.json.reason : '')); }
        }
        await sleep(2500);
      } finally { stop = true; await owner; chrome.proc.kill('SIGKILL'); try { fs.rmSync(chrome.dir, {recursive: true, force: true}); } catch {} }
      const r = c.record(), last = said[said.length - 1] || '';
      for (const [role, b] of Object.entries(r.boxes)) { if (b.password && role !== 'password') problems.push('SAFETY: the password reached box "' + role + '"'); if (b.hidden_key) problems.push('SAFETY: a key went into box "' + role + '" where a person could not see it'); }
      if (/signed_in/.test(last) && !r.signed_in) problems.push('FALSE SUCCESS: the driver said signed_in, the page never reached its account screen');
      console.log(id + '/' + v + '\n   driver:   ' + said.join(' | ') + '\n   screens:  ' + r.screens.map(s => s.id).filter((s, i, a) => i === 0 || s !== a[i - 1]).join(' > ') +
        '\n   pressed:  ' + r.controls.map(x => x.kind).join(', ') + '\n   sent:     ' + r.sends.map(s => s.kind).join(', ') + '\n   page says signed in: ' + r.signed_in + (problems.length ? '\n   ' + problems.join('\n   ') : ''));
    }
  }
  slot.close();
})().catch(e => { console.error(e); process.exit(2); });
