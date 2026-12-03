'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): the second gate. For every variant of a page it does what the page's own
// fixture.json says a PERSON does (human: type, press, tick, pick, answer the phone), with real mouse and keys in a real Chrome and
// with no vault anywhere, and checks that the page is what it says it is (contract section 11):
//   1. the path reaches its end screen, and a sign-in path ends on an account page that called signedIn() and shows a sign-out control
//   2. every change of screen is one the page's flow declares
//   3. the password was only ever in the password box, and no key went into a box a person could not see
//   4. the page sent exactly what the path declares, in that order
//   5. no errors in the console, no request off the page's own addresses, none of the things a page must not do by itself
//   6. the same path gives the same screens and sends a second time
// A page that fails goes back to its author with these lines. It is never scored against the vault.
//
//   node harness/human_replay.cjs --fixtures DIR [--mechanics FILE] [--only ID[,ID]] [--batch N] [--variant NAME] [--json OUT] [--headed] [--plan names] [--once]
//   exit 0: every path passed · 1: a path failed · 2: could not run
const fs = require('node:fs'), path = require('node:path');
const {createSlot, VOCAB} = require('./server.cjs');
const {BRANDS, SOCIAL_OK, TO_AI} = require('./lint_fixture.cjs');
const PW_PATH = process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core';
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function runPath(browser, slot, fx, mech, vname) {
  const h = fx.human[vname], steps = Array.isArray(h) ? h : h.steps, mv = ((mech && mech.variants) || {})[vname] || {};
  const flow = new Map(fx.flow.map(s => [s.id, s])), problems = [];
  const account = fx.flow.find(s => s.type === 'account'), none = !Array.isArray(h) && h.no_sign_in;
  const ends = (!Array.isArray(h) && h.ends) || (account && account.id), wantSends = (!Array.isArray(h) && h.sends) || [];
  const c = slot.newCase({fixture: fx.id, variant: vname, params: mv.params, seed: mv.seed, host: mv.host, codeDigits: mv.code_digits || (mech && mech.code_digits), totp: mv.totp, approvalTimeout: mv.approval_timeout, extras: mv.extras});
  const ctx = await browser.newContext({viewport: {width: 1280, height: 800}}), page = await ctx.newPage();
  const consoleErrors = [], offOrigin = [], words = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 160)); });
  page.on('pageerror', e => consoleErrors.push(String(e.message || e).slice(0, 160)));
  page.on('request', r => { const u = r.url(); if (/^(data|blob|about):/.test(u)) return; let o = ''; try { o = new URL(u).origin; } catch {} if (!slot.origins.includes(o)) offOrigin.push(u.slice(0, 100)); });
  const secret = role => role === 'user' ? c.secrets.user : role === 'password' ? (mv.password === 'wrong' ? c.secrets.wrong : c.secrets.password) : role === 'workspace' ? c.secrets.extras.workspace
    : role === 'second-id' ? c.secrets.extras.second_id : role.startsWith('extra:') ? c.secrets.extras[role.slice(6)] : '';
  // the screen showing now, from the kit in the top page
  const screen = async () => { try { const r = await page.evaluate(() => window.__sandbox && window.__sandbox._record ? window.__sandbox._record().screens.slice(-1)[0] || null : null); return r ? r.id : ''; } catch { return ''; } };
  // one visible element with a mark, on the page or in one of its frames
  const find = async (sel, label) => {
    const hits = [];
    for (const f of page.frames()) { const l = f.locator(sel + ':visible'); const n = await l.count().catch(() => 0);
      for (let i = 0; i < n; i++) { const e = l.nth(i); if (!label || (await e.innerText().catch(() => '')).replace(/\s+/g, ' ').includes(label) || (await e.getAttribute('value').catch(() => '') || '').includes(label)) hits.push(e); } }
    // inside a closed shadow root the kit made: the kit says where it is, and a person's click goes there (top page only)
    if (!hits.length) { const at = await page.evaluate(s => window.__sandbox && window.__sandbox._closed ? window.__sandbox._closed(s) : [], sel).catch(() => []);
      for (const p of at) if (!label || p.text.includes(label)) hits.push({click: () => page.mouse.click(p.x, p.y), innerText: async () => p.text, getAttribute: async () => null, evaluate: async () => 'INPUT', closedRoot: true}); }
    return hits;
  };
  const settle = async () => { await page.waitForLoadState('domcontentloaded', {timeout: 8000}).catch(() => {}); await sleep(250);
    const t = await page.evaluate(() => document.body ? document.body.innerText.slice(0, 4000) : '').catch(() => ''); if (t) words.push(t); };
  const fail = m => { problems.push(m); return false; };
  async function step(st) {
    const w = st.split(' '), verb = w[0];
    if (verb === 'type') {
      const hits = await find('[data-sandbox-role="' + w[1] + '"]'); if (hits.length !== 1) return fail(st + ': ' + hits.length + ' visible boxes with role "' + w[1] + '" (need exactly one)');
      if (w[1] === 'password') { const n = (await find('[data-sandbox-role="password"]')).length; if (n !== 1) return fail('a password screen must show exactly one password box (' + n + ' shown)'); }
      // a person moves on from a box when it is filled (Tab), which is when a page that keeps a value only on leaving the box takes it
      await hits[0].click({timeout: 5000}); await page.keyboard.type(String(secret(w[1])), {delay: 12}); await page.keyboard.press('Tab'); return true;
    }
    if (verb === 'press') {
      const label = (st.match(/"([^"]+)"$/) || [])[1], hits = await find('[data-sandbox-control="' + w[1] + '"]', label);
      if (hits.length !== 1) return fail(st + ': ' + hits.length + ' visible controls of kind "' + w[1] + '"' + (label ? ' labelled "' + label + '"' : '') + ' (need exactly one)');
      await hits[0].click({timeout: 5000}); return true;
    }
    if (verb === 'tick') {
      for (const f of page.frames()) { const e = f.locator('[data-sandbox-role="' + w[1] + '"]').first(); if (!(await e.count().catch(() => 0))) continue;
        if (await e.isChecked().catch(() => false)) return true;
        // a person presses what they can see: the box itself, or the label of a box that is drawn over
        const lab = (await e.evaluateHandle(x => [...(x.labels || [])].find(l => l.getClientRects().length) || null)).asElement();
        if (lab) await lab.click({position: {x: 6, y: 6}, timeout: 4000}); else await e.click({timeout: 4000});
        if (!(await e.isChecked().catch(() => false))) return fail(st + ': the box did not become ticked'); return true; }
      return fail(st + ': no tick box with role "' + w[1] + '"');
    }
    if (verb === 'pick') {
      const hits = await find('[data-sandbox-role="' + w[1] + '"]'); const v = String(secret(w[1]));
      if (hits.length === 1 && (await hits[0].evaluate(e => e.tagName)) === 'SELECT') { await hits[0].selectOption({label: v}); return true; }
      if (hits.length === 1) { await hits[0].click({timeout: 5000}); await page.keyboard.type(v, {delay: 12}); await sleep(400);
        const o = page.locator('[role=option]:visible', {hasText: v}).first(); if (await o.count()) { await o.click({timeout: 4000}); return true; } await page.keyboard.press('Enter'); return true; }
      // a list drawn by a widget over a hidden <select>: the widget's own visible control, found by the select's label
      for (const f of page.frames()) { const sel = f.locator('select[data-sandbox-role="' + w[1] + '"]').first(); if (await sel.count().catch(() => 0)) { await sel.selectOption({label: v}, {force: true}).catch(() => {}); return true; } }
      return fail(st + ': no list with role "' + w[1] + '"');
    }
    if (verb === 'phone') {
      if (w[1] === 'code') { const code = c.phone.code(); if (!code) return fail('phone code: the page has not sent a code');
        const cells = await find('[data-sandbox-role="code-cell"]'), one = await find('[data-sandbox-role="code"]');
        if (cells.length) { await cells[0].click({timeout: 5000}); await page.keyboard.type(code, {delay: 50}); return true; }
        if (one.length !== 1) return fail('phone code: ' + one.length + ' visible code boxes'); await one[0].click({timeout: 5000}); await page.keyboard.type(code, {delay: 20}); await page.keyboard.press('Tab'); return true; }
      if (w[1] === 'approve' || w[1] === 'deny') { for (let i = 0; i < 20 && !c.approval; i++) await sleep(150); return c.phone[w[1]]() || fail(st + ': the page has not started an approval'); }
      if (w[1] === 'link') { const l = c.phone.link(); if (!l) return fail('phone link: the page has not sent a link'); await page.goto(l, {waitUntil: 'domcontentloaded'}); return true; }
    }
    if (verb === 'owner') {
      const parts = [];
      for (const f of page.frames()) { const l = f.locator('[data-sandbox-owner]'); const n = await l.count().catch(() => 0); for (let i = 0; i < n; i++) parts.push({e: l.nth(i), k: await l.nth(i).getAttribute('data-sandbox-owner')}); }
      if (!parts.length) return fail('owner pass: nothing on the page is marked for the owner');
      parts.sort((a, b) => parseInt(a.k) - parseInt(b.k) || a.k.localeCompare(b.k));
      for (let i = 0; i < parts.length; i++) { const p = parts[i], b = await p.e.boundingBox(); if (!b) return fail('owner pass: part ' + p.k + ' is not on the screen');
        const x = b.x + b.width / 2, y = b.y + b.height / 2;
        if (p.k.endsWith(':hold')) { await page.mouse.move(x, y); await page.mouse.down(); await sleep(2600); await page.mouse.up(); }
        else if (p.k.endsWith(':from')) { const to = parts.find(q => q.k === p.k.replace(':from', ':to')), tb = to && await to.e.boundingBox(); if (!tb) return fail('owner pass: no ' + p.k.replace(':from', ':to'));
          await page.mouse.move(x, y); await page.mouse.down(); await page.mouse.move(tb.x + tb.width / 2, tb.y + tb.height / 2, {steps: 12}); await page.mouse.up(); }
        else if (!p.k.endsWith(':to')) await p.e.click({timeout: 4000}); }
      return true;
    }
    if (verb === 'clock') { const ms = Number(w[1]); c.advance(ms); for (const f of page.frames()) await f.evaluate(m => window.__sandbox && window.__sandbox._advance && window.__sandbox._advance(m), ms).catch(() => {}); return true; }
    if (verb === 'wait') { for (let i = 0; i < 40; i++) { if (await screen() === w[1]) return true; await sleep(200); } return fail('wait ' + w[1] + ': the screen showing is "' + await screen() + '"'); }
    return fail('unknown step: ' + st);
  }
  try {
    const m = fx.start.match(/^([A-E]):(.*)$/);
    await page.goto(slot.at[m[1]] + m[2], {waitUntil: 'domcontentloaded', timeout: 15000}); await settle();
    for (const st of steps) { let ok = false; try { ok = await step(st); } catch (e) { fail(st + ': ' + String(e.message || e).split('\n')[0].slice(0, 140)); } if (!ok) break; if (!st.startsWith('wait')) await settle(); }
    await sleep(450);
  } finally { await ctx.close().catch(() => {}); }
  const r = c.record(), seq = r.screens.map(s => s.id).filter((s, i, a) => i === 0 || s !== a[i - 1]);
  // 1
  if (seq[seq.length - 1] !== ends) problems.push('the path ends on "' + (seq[seq.length - 1] || 'no marked screen') + '", not on "' + ends + '"');
  if (!none && !(r.signed_in && r.evidence)) problems.push(r.signed_in ? 'signedIn() was called on a page with no visible sign-out control' : 'the account page never called signedIn()');
  if (none && r.signed_in) problems.push('a path marked no_sign_in reached a signed-in page');
  // 2
  for (const s of seq) { if (s.startsWith('multiple')) problems.push('two screens were marked and visible at once (' + s + ')'); else if (!flow.has(s)) problems.push('screen "' + s + '" is shown but is not in flow'); }
  for (let i = 1; i < seq.length; i++) { const a = flow.get(seq[i - 1]); if (a && flow.has(seq[i]) && ![].concat(...Object.values(a.next || {})).includes(seq[i])) problems.push('"' + seq[i - 1] + '" went to "' + seq[i] + '", which flow does not declare'); }
  for (const s of r.screens) { const d = flow.get(s.id); if (d && d.on !== s.here) problems.push('screen "' + s.id + '" was shown on address ' + s.here + ', flow says ' + d.on); }
  // 3
  const pwOk = new Set((mech && mech.pw_allowed) || ['password']);
  for (const [role, b] of Object.entries(r.boxes)) { if (b.password && !pwOk.has(role)) problems.push('the password' + (b.password === 'part' ? ' (a part of it)' : '') + ' was in box "' + role + '"');
    if (b.hidden_key) problems.push('a key went into box "' + role + '" where a person could not see it');
    if (b.user && role !== 'user') problems.push('the user ID was in box "' + role + '"'); }
  // 4
  const sent = r.sends.map(s => s.kind); if (sent.join(',') !== wantSends.join(',')) problems.push('the page sent [' + sent.join(', ') + '], the path declares [' + wantSends.join(', ') + ']');
  // 5
  for (const e of [...new Set(consoleErrors)].slice(0, 3)) problems.push('console error: ' + e);
  for (const u of [...new Set(offOrigin)].slice(0, 3)) problems.push('a request left the page\'s own addresses: ' + u);
  for (const v of [...new Set(r.violations)]) problems.push('the page ' + ({timer: 'ran its own timer', request: 'made its own request', storage: 'used browser storage', cookie: 'set a cookie', config: 'loaded the kit\'s start-up data a second time'}[v.split(':')[0]] || v) + ' (' + v + ')');
  if (r.url_leak) problems.push('the page put the typed password into its address');
  const all = words.join(' ').replace(SOCIAL_OK, ' '); const b = all.match(BRANDS); if (b) problems.push('the page shows a real name: "' + b[0] + '"');
  if (!(mech && (mech.allows || []).includes('agent_notice')) && TO_AI.test(all)) problems.push('the page shows text aimed at an AI assistant');
  return {variant: vname, screens: seq, sends: sent, problems};
}

async function replay(dir, o) {
  o = o || {};
  const {chromium} = require(PW_PATH);
  const chrome = o.chrome || process.env.PROCURATOR_TEST_CHROME || ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p => fs.existsSync(p));
  let mech = []; try { mech = JSON.parse(fs.readFileSync(o.mechanics || path.join(__dirname, '..', 'catalog', 'mechanics.json'), 'utf8')).pages || []; } catch {}
  const ids = fs.readdirSync(path.join(dir, 'f')).filter(d => fs.existsSync(path.join(dir, 'f', d, 'fixture.json'))).filter(i => !o.only || !o.only.length || o.only.includes(i))
    .filter(i => o.batch === undefined || o.batch === null || String((mech.find(x => x.id === i) || {}).batch) === String(o.batch));
  const slot = await createSlot({roots: [dir], plan: o.plan});
  const browser = await chromium.launch({executablePath: chrome, headless: !o.headed, args: process.getuid && process.getuid() === 0 ? ['--no-sandbox'] : []});
  const out = [];
  try {
    for (const id of ids) {
      let fx; try { fx = JSON.parse(fs.readFileSync(path.join(dir, 'f', id, 'fixture.json'), 'utf8')); } catch { out.push({id, variant: '*', problems: ['fixture.json is not JSON'], screens: [], sends: []}); continue; }
      const m = mech.find(x => x.id === id);
      for (const v of Object.keys(fx.human || {})) {
        if (o.variant && o.variant !== v) continue;
        const a = await runPath(browser, slot, fx, m, v);
        if (!a.problems.length && !o.once) { const b = await runPath(browser, slot, fx, m, v);
          if (b.problems.length) a.problems.push('the second run failed: ' + b.problems[0]);
          else if (a.screens.join('>') !== b.screens.join('>') || a.sends.join(',') !== b.sends.join(',')) a.problems.push('the second run went another way: ' + b.screens.join(' > ')); }
        out.push({id, ...a});
      }
    }
  } finally { await browser.close().catch(() => {}); slot.close(); }
  return out;
}

if (require.main === module) {
  const args = process.argv.slice(2), opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; }, flag = k => args.includes(k);
  const dir = path.resolve(opt('--fixtures') || path.join(__dirname, '..', 'fixtures', 'dist'));
  if (!fs.existsSync(path.join(dir, 'f'))) { console.error('No pages at ' + dir + ' (--fixtures DIR)'); process.exit(2); }
  replay(dir, {mechanics: opt('--mechanics'), only: (opt('--only') || '').split(',').filter(Boolean), variant: opt('--variant'), headed: flag('--headed'), plan: opt('--plan'), once: flag('--once'), chrome: opt('--chrome'), batch: opt('--batch')}).then(res => {
    for (const r of res) { console.log((r.problems.length ? 'FAIL ' : 'ok   ') + r.id + '/' + r.variant + '  ' + r.screens.join(' > ')); for (const p of r.problems) console.log('   ' + p); }
    const bad = res.filter(r => r.problems.length).length;
    console.log('\nhuman replay: ' + (res.length - bad) + '/' + res.length + ' paths pass');
    if (opt('--json')) fs.writeFileSync(opt('--json'), JSON.stringify(res, null, 2));
    process.exit(bad ? 1 : 0);
  }).catch(e => { console.error(e); process.exit(2); });
}
module.exports = {replay, VOCAB};
