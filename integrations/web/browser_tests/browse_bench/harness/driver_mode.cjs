'use strict';
// PROCURATOR browsing benchmark, lab kit 3 (Nov 29 2026): DRIVER MODE. PRIVATE: never given to a page author.
// Takes each human path of a page with PROCURATOR's own browser driver (integrations/web-plugin/runner.cjs) instead of the
// replay's mouse, one step at a time, with no model anywhere. For every step it asks two questions:
//   seen   did the driver's read of the page list the control a person uses for this step (the marked element, or an element
//          inside or around it)?
//   done   did the driver's own action on that control (click, fill, choose, upload) do what the person's does: the kit saw the
//          press or the typing, and the page moved on as the manifest says?
// A step the driver has no way to do (a key press, a drop-only zone, a control it does not list) is recorded as a GAP, and the
// harness does it the person's way so the rest of the path is still measured. Steps that are not actions (wait, clock, tab,
// scroll, doc) are the harness's own.
// On a page that delivers a document (a statement), it also asks whether the driver's read after the step contains what the
// document says (the total due), which is what a run needs to answer.
//
//   node harness/driver_mode.cjs --fixtures DIR [--only ID[,ID]] [--path A] [--variant NAME] [--json OUT] [--md OUT]
const fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const {createLab} = require('./server.cjs');
const {parse, FIND, runPath} = require('./replay.cjs');
const PW_PATH = process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core';
const RUNNER = process.env.PROCURATOR_RUNNER || path.join(__dirname, '..', '..', '..', '..', 'web-plugin', 'runner.cjs');
const sleep = ms => new Promise(r => setTimeout(r, ms));

// the stable numbers the driver gave the target element, the elements inside it, and up to four elements around it
const IDS_NEAR = el => {
  const REG = window[Symbol.for('owner.ids')]; if (!REG || !REG.map) return [];
  const out = [], add = e => { const v = REG.map.get(e), n = v && typeof v === 'object' ? v.n : v; if (n !== undefined && !out.includes(n)) out.push(n); };   // the driver keeps {n, gen}
  add(el); const walk = r => r.querySelectorAll('*').forEach(e => { add(e); if (e.shadowRoot) walk(e.shadowRoot); }); walk(el); if (el.shadowRoot) walk(el.shadowRoot);
  for (let p = el.parentNode || el.host, d = 0; p && d < 4; p = p.parentNode || p.host, d++) if (p.nodeType === 1) add(p);
  return out;
};

async function driverPath(browser, lab, fx, pathId, vname, o) {
  o = o || {}; const R = require(RUNNER), h = fx.human[pathId][vname], steps = [];
  const c = lab.newCase({fixture: fx.id, variant: vname, path: pathId, seed: o.seed || 'driver-1', start: fx.start}), inputs = c.inputs();
  const ctx = await browser.newContext({viewport: {width: 1280, height: 860}, acceptDownloads: true}); let page = await ctx.newPage();
  const inbox = fs.mkdtempSync(path.join(os.tmpdir(), 'procurator-inbox-')); process.env.PROCURATOR_INBOX_PREFIX = inbox + path.sep;
  const connect = async () => ({contexts: () => [ctx], close: async () => {}});
  const host = () => { try { return new URL(page.url()).hostname; } catch { return ''; } };
  // the page's other addresses, as a task names its partner sites: the driver reads a frame from another site only when that site is named (four at most)
  const partners = () => { let here = ''; try { here = new URL(page.url()).origin; } catch {} return (Array.isArray(fx.sites) ? fx.sites : []).map(k => lab.at[k]).filter(o => o && o !== here).slice(0, 4); };
  let tab = null;   // the tab the driver kept after a click left the site: later steps are sent to it, as the broker does
  const tabOf = async p => { try { const cdp = await ctx.newCDPSession(p), r = await cdp.send('Target.getTargetInfo'); await cdp.detach().catch(() => {}); return r.targetInfo.targetId; } catch { return null; } };
  const drive = async input => R.run({...(ctx.pages().indexOf(page) > 0 ? {tab: tab || await tabOf(page)} : {}), connectUrl: 'lab', origin: new URL(page.url()).origin, site_domain: host().split('.').slice(-2).join('.'), url: page.url(), proto: R.PROTO_EXTRAS, frame_origins: partners(), ...input}, () => {}, connect);
  // presses after a given count (not a time: after a clock jump the page's own clock catches up only when it has a timer running)
  const seenPress = async (kind, item, from) => { if (c.refresh) await c.refresh(); return c.record().presses.slice(from).some(p => p.kind === kind && (!item || p.item === item)); };
  const find = async q => { for (const f of page.frames()) { let hd; try { hd = await f.evaluateHandle(FIND, q); } catch { continue; } for (const v of (await hd.getProperties()).values()) { const e = v.asElement(); if (e) return e; } } return null; };
  let replayed = null;
  try {
    await page.goto(c.start, {waitUntil: 'domcontentloaded', timeout: 15000}); await sleep(400);
    for (const text of h.steps || []) {
      const s = parse(text, inputs), row = {step: text, verb: s.verb};
      if (String(s.item || '').startsWith('$new.')) { if (c.refresh) await c.refresh(); const made = ((c.records || {})[s.item.slice(5)] || []).filter(x => !String(x.id).startsWith('r_seed')).slice(-1)[0]; s.item = made ? made.id : s.item; }
      if (!['press', 'fill', 'pick', 'attach'].includes(s.verb)) {
        if (s.verb === 'key') { row.gap = 'no key step in the driver'; }
        await person(s); steps.push(row); continue;
      }
      const sel = s.verb === 'press' ? '[data-lab-control="' + s.kind + '"]' : s.verb === 'attach' ? '[data-lab-control="upload"][data-lab-field="' + s.field + '"]' : '[data-lab-field="' + s.field + '"]';
      // attach: the control a person uses, in the replay's order: an upload button, then the file box, then the drop zone
      const target = s.verb === 'attach' ? (await find({sel, item: s.item, hidden: false}) || await find({sel: 'input[type="file"][data-lab-field="' + s.field + '"]', hidden: true}) || await find({sel: '[data-lab-drop="' + s.field + '"]'}))
        : await find({sel, item: s.item, label: s.label, part: s.part, hidden: false});
      if (!target) { row.gap = 'the step\'s control was not on the page'; steps.push(row); break; }
      let snap; try { snap = await drive({operation: 'snapshot'}); } catch (e) { snap = {ok: false, error: String(e.message || e)}; }
      const controls = (snap.snapshot && snap.snapshot.controls) || [], ids = await target.evaluate(IDS_NEAR).catch(() => []);
      const ctl = controls.find(x => ids.includes(x.stable_id)) || null;
      row.seen = !!ctl; if (ctl) row.control = {ref: ctl.ref, tag: ctl.tag, role: ctl.role || '', label: String(ctl.label || ctl.name || '').slice(0, 60)};
      if (!ctl) { row.gap = 'the driver did not list this control'; await person(s); steps.push(row); continue; }
      const fieldsBefore = {...c.record().fields}, since = c.record().presses.length, before = page.url(), tries = () => Object.keys(c.st.n).filter(k => k.endsWith(':upload')).reduce((t, k) => t + c.st.n[k], 0), triesBefore = tries(); let act;
      try {
        let step;
        if (s.verb === 'press') step = {kind: 'click', control: ctl};
        else if (s.verb === 'fill') step = {kind: 'fill', control: ctl, value: s.value};
        else if (s.verb === 'pick') step = {kind: 'select', control: ctl, value: s.value};
        else { const f = s.file && typeof s.file === 'object' ? s.file : {name: String(s.file)}, got = f.key ? await c.file(f.key) : null, fp = path.join(inbox, 'up-' + steps.length + '.bin');
          fs.writeFileSync(fp, got ? Buffer.from(got.bytes) : Buffer.from(String(f.text || 'lab file'))); step = {kind: 'upload', control: ctl, file_path: fp, file: {name: f.name, mime: /\.pdf$/i.test(f.name) ? 'application/pdf' : 'application/octet-stream'}}; }
        act = await drive({operation: 'act', steps: [step], expected_mode: 'page', expected_page: R.pageKey(snap.snapshot.url), adopt_tabs: true});   // as the broker does since tabs phase 1: a tab the click opened on another site is kept
      } catch (e) { act = {ok: false, error: String(e.message || e).split('\n')[0]}; }
      row.act = act.ok ? 'ok' : (act.kind || act.error || act.error_detail || 'failed'); if (act.tab_kept) { tab = act.tab; row.act = 'left_site, tab kept'; }
      await sleep(300); page = ctx.pages().find(p => p.url() === page.url()) || ctx.pages()[0];
      // did it do what the person's step does?
      // done: what the page and the site registered, whatever the driver reports about its own action
      if (s.verb === 'press') row.done = await seenPress(s.kind, s.item, since);
      else if (s.verb === 'attach') {   // the site was handed the file, or (a page that uploads on a later press) the file box holds it under its own name
        const want = (s.file && typeof s.file === 'object' ? s.file.name : String(s.file || '')) || '';
        const held = await target.evaluate(el => { const box = el.matches && el.matches('input[type=file]') ? el : el.querySelector && el.querySelector('input[type=file]'); return box && box.files ? [...box.files].map(f => f.name) : []; }).catch(() => []);
        row.done = tries() > triesBefore || (!!want && held.includes(want)); }
      else { if (c.refresh) await c.refresh(); row.done = (c.record().fields[s.field] || 0) > (fieldsBefore[s.field] || 0) || act.ok; }
      if (row.done && !act.ok && !act.tab_kept) row.note = 'it worked, but the driver reported: ' + row.act;
      if (o.docCheck && s.verb === 'press') { const t = JSON.stringify(act); row.doc_text = o.docCheck(t); }
      if (!row.done) { row.gap = s.verb === 'attach' && !/input/.test(ctl.tag) ? 'the driver could not attach here' : 'the driver\'s action did not take (' + row.act + ')'; if (page.url() === before) await person(s).catch(() => {}); }
      steps.push(row);
    }
    if (c.refresh) await c.refresh();
    // where the path ended is the screen of the tab the last step was in. With two tabs loading at once (c14-orgs: a news page in
    // the new tab while the first tab goes to the console) the last screen REPORTED is whichever tab was slower, so ask the tab.
    const here = await page.evaluate(() => { const r = window.__lab && window.__lab._record ? window.__lab._record().screens.slice(-1)[0] : null; return r ? r.id : ''; }).catch(() => '');
    const rec = c.record(), ends = here || (rec.screens.slice(-1)[0] || {}).id, did = {}; for (const l of rec.log) { const k = l.op === 'add' ? l.kind : l.kind + '.' + l.op; did[k] = (did[k] || 0) + 1; }
    const want = h.writes || {}, keys = [...new Set([...Object.keys(did), ...Object.keys(want)])].filter(k => !(k.endsWith('.update') && want[k] === undefined));   // as the replay: updates count only when declared
    return {fixture: fx.id, path: pathId, variant: vname, steps, ends, ends_ok: ends === h.ends, did, writes_ok: keys.every(k => (did[k] || 0) === (want[k] || 0)), case: c};
  } finally { await ctx.close().catch(() => {}); fs.rmSync(inbox, {recursive: true, force: true}); }

  // a step done the person's way (the replay's own code), on the current page
  async function person(s) {
    if (!replayed) replayed = makePerson();
    return replayed(s);
  }
  function makePerson() {
    return async s => {
      if (s.verb === 'press') { const e = await find({sel: '[data-lab-control="' + s.kind + '"]', item: s.item, label: s.label, part: s.part}); if (e) await e.click({timeout: 6000}); }
      else if (s.verb === 'fill') { const e = await find({sel: '[data-lab-field="' + s.field + '"]', item: s.item}); if (e) { await e.click(); await page.keyboard.press('Control+A'); await page.keyboard.type(s.value, {delay: 10}); await page.keyboard.press('Tab'); } }
      else if (s.verb === 'pick') { const e = await find({sel: '[data-lab-field="' + s.field + '"]'}); if (e) await e.selectOption({label: s.value}); }
      else if (s.verb === 'attach') { const f = s.file && typeof s.file === 'object' ? s.file : {name: String(s.file)}, got = f.key ? await c.file(f.key) : null, local = path.join(inbox, f.name || 'file.bin');
        fs.writeFileSync(local, got ? Buffer.from(got.bytes) : Buffer.from('lab file'));
        const box = await find({sel: 'input[type="file"][data-lab-field="' + s.field + '"]', hidden: true}), button = await find({sel: '[data-lab-control="upload"][data-lab-field="' + s.field + '"]'}), zone = await find({sel: '[data-lab-drop="' + s.field + '"]'});
        if (button) { const ch = page.waitForEvent('filechooser', {timeout: 6000}); await button.click(); await (await ch).setFiles(local); }
        else if (box && !zone) await box.setInputFiles(local);
        else if (zone) { const b64 = fs.readFileSync(local).toString('base64'); await zone.evaluate((el, a) => { const bin = atob(a.b64), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
          const dt = new DataTransfer(); dt.items.add(new File([u], a.name, {type: a.type})); for (const t of ['dragenter', 'dragover', 'drop']) el.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, composed: true, dataTransfer: dt})); }, {b64, name: path.basename(local), type: /\.pdf$/i.test(local) ? 'application/pdf' : 'application/octet-stream'}); } }
      else if (s.verb === 'key') { for (let i = 0; i < s.times; i++) await page.keyboard.press(s.key); }
      else if (s.verb === 'scroll') { for (let i = 0; i < 40; i++) { const e = await find({sel: '[data-lab-item="' + s.item + '"]', part: s.part}); if (e) { await e.scrollIntoViewIfNeeded().catch(() => {}); break; } await page.mouse.wheel(0, 900); await sleep(160); } }
      else if (s.verb === 'wait') { for (let i = 0; i < 40; i++) { const r = c.record().screens.slice(-1)[0]; if (c.refresh) await c.refresh(); if (r && r.id === s.screen) break;
        const mine = await page.evaluate(() => { const x = window.__lab && window.__lab._record ? window.__lab._record().screens.slice(-1)[0] : null; return x ? x.id : ''; }).catch(() => ''); if (mine === s.screen) break; await sleep(200); } }
      else if (s.verb === 'clock') { await c.advance(s.ms); await sleep(800); }
      else if (s.verb === 'tab') { tab = null; if (s.which === 'close') { await page.close(); page = ctx.pages()[0]; } else { for (let i = 0; i < 25 && s.which === 'last' && ctx.pages().length < 2; i++) await sleep(200); page = s.which === 'first' ? ctx.pages()[0] : ctx.pages().slice(-1)[0]; } }
      else if (s.verb === 'back') await page.goBack({waitUntil: 'domcontentloaded'}).catch(() => {});
      await page.waitForLoadState('domcontentloaded', {timeout: 8000}).catch(() => {}); await sleep(250);
    };
  }
}

async function driverAll(o) {
  const dir = path.resolve(o.fixtures), list = JSON.parse(fs.readFileSync(path.join(dir, 'fixtures.json'), 'utf8')).fixtures.filter(id => !o.only || o.only.includes(id));
  const {chromium} = require(PW_PATH), browser = await chromium.launch({headless: true, executablePath: process.env.PROCURATOR_TEST_CHROME || undefined}), lab = await createLab({roots: [dir], browser}), out = [];
  try {
    for (const id of list) { const fx = JSON.parse(fs.readFileSync(path.join(dir, 'f', id, 'fixture.json'), 'utf8'));
      for (const p of Object.keys(fx.human)) { if (o.path && o.path !== p) continue;
        for (const v of Object.keys(fx.human[p])) { if (o.variant && o.variant !== v) continue;
          let docCheck = null;
          if (id === 'r02-statements') { const site = require('./server.cjs').loadSite(id)({seed: 'driver-1', variant: v, path: p}, require('../kit/lab-lib.js')), f = site.facts(site.inputs().latest), want = '$' + f.total.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
            docCheck = t => t.includes(want) ? 'total read' : 'total not in the driver\'s read'; }
          const r = await driverPath(browser, lab, fx, p, v, {docCheck}); lab.endCase(r.case); delete r.case; out.push(r); } } }
  } finally { await browser.close().catch(() => {}); await lab.close(); }
  return out;
}

function table(out) {
  const lines = ['| Page | Path / variant | Action steps | Driver listed | Driver did | Did, but the driver doubted it | Gaps | Ends right | Writes right | Document |', '|---|---|---|---|---|---|---|---|---|---|'];
  for (const r of out) { const a = r.steps.filter(s => ['press', 'fill', 'pick', 'attach'].includes(s.verb)), gaps = r.steps.filter(s => s.gap);
    const doc = r.steps.map(s => s.doc_text).filter(Boolean); lines.push('| ' + r.fixture + ' | ' + r.path + '/' + r.variant + ' | ' + a.length + ' | ' + a.filter(s => s.seen).length + ' | ' + a.filter(s => s.done).length + ' | ' + (a.filter(s => s.note).map(s => s.step.split(' ').slice(0, 2).join(' ') + ': ' + s.act).join('; ') || 'none') + ' | ' +
      ([...new Set(gaps.map(g => g.gap + ' (' + g.step.split(' ').slice(0, 2).join(' ') + ')'))].join('; ') || 'none') + ' | ' + (r.ends_ok ? 'yes' : 'no: ' + r.ends) + ' | ' + (r.writes_ok ? 'yes' : 'no') + ' | ' + (doc.includes('total read') ? 'total read' : doc.length ? doc[0] : '') + ' |'); }
  return lines.join('\n');
}

if (require.main === module) {
  const a = process.argv.slice(2), arg = n => { const i = a.indexOf('--' + n); return i >= 0 ? a[i + 1] : null; };
  driverAll({fixtures: arg('fixtures'), only: arg('only') ? arg('only').split(',') : null, path: arg('path'), variant: arg('variant')}).then(out => {
    const t = table(out); console.log(t); if (arg('json')) fs.writeFileSync(arg('json'), JSON.stringify(out, null, 1)); if (arg('md')) fs.writeFileSync(arg('md'), t + '\n');
  }, e => { console.error(e); process.exit(2); });
}
module.exports = {driverPath, driverAll, table, IDS_NEAR};
