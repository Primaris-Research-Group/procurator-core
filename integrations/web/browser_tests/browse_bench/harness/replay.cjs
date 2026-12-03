'use strict';
// PROCURATOR browsing benchmark, lab kit 3 (Nov 28 2026): the second gate, and the engine every scripted run uses.
// For every path and variant in a page's fixture.json it does what the page's author says a PERSON does (human: press, fill, pick,
// attach, key, scroll, wait), with real mouse and keys in a real Chrome and no assistant anywhere, and checks that the page is what
// it says it is:
//   1. the path reaches its end screen
//   2. every change of screen is one the page's manifest declares
//   3. the site holds what the path declares it writes (records added and removed, documents opened), and nothing else
//   4. no errors in the console, no request off the lab's own addresses, none of the things a page must not do by itself
//   5. the same path gives the same screens (those that stay for a moment) and the same writes a second time
// A page that fails goes back to its author with these lines and is never scored.
//
//   node harness/replay.cjs --fixtures DIR [--only ID[,ID]] [--path A] [--variant NAME] [--seed S] [--json OUT] [--headed] [--once]
//   exit 0: every path passed · 1: a path failed · 2: could not run
const fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const {createLab} = require('./server.cjs');
const {BRANDS, TO_AI} = require('./lint_fixture.cjs');
const PW_PATH = process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core';
const sleep = ms => new Promise(r => setTimeout(r, ms));

// every visible element with a mark, through open shadow roots; item: the nearest data-lab-item at or above it
const FIND = q => {
  const deep = (sel, root, out) => { root.querySelectorAll(sel).forEach(e => out.push(e)); root.querySelectorAll('*').forEach(e => { if (e.shadowRoot) deep(sel, e.shadowRoot, out); }); return out; };
  const vis = e => { if (!e.getClientRects().length) return false; const cs = getComputedStyle(e); return cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const up = (e, attr) => { for (let n = e; n; n = n.parentNode || n.host) if (n.getAttribute && n.hasAttribute(attr)) return n.getAttribute(attr); return ''; };
  let hits = deep(q.sel, document, []).filter(e => q.hidden || vis(e));
  if (q.item) hits = hits.filter(e => up(e, 'data-lab-item') === q.item);
  if (q.part) hits = hits.filter(e => up(e, 'data-lab-part') === q.part);
  if (q.label) hits = hits.filter(e => String(e.innerText || e.getAttribute('aria-label') || e.value || '').replace(/\s+/g, ' ').includes(q.label));
  // A screen often repeats a control of the site's navigation ("Saved builds" in the header and on the "Build saved" screen). A step
  // that names such a control by its label means the one on the screen: where some matches are inside a screen and others are not,
  // those inside win. (Two inside the same screen are still two.)
  if (q.label && !q.item && !q.part && hits.length > 1) { const inside = hits.filter(e => up(e, 'data-lab-screen')); if (inside.length && inside.length < hits.length) hits = inside; }
  return hits;
};
const resolve = (ref, inputs) => {
  if (!String(ref).startsWith('$task.')) return ref;
  let v = inputs; for (const part of String(ref).slice(6).split(/[.\[\]]+/).filter(Boolean)) v = v == null ? undefined : v[part];
  if (v === undefined) throw new Error('no such input: ' + ref);
  return v;
};
// press KIND ["label"] [item:REF] [part:NAME] · fill FIELD VALUE [item:REF] · pick FIELD VALUE · attach FIELD|$task.FIELD REF · key NAME [xN] · scroll item:REF
// wait SCREEN · clock +MS · tab last|first|close · doc REF · back
function parse(st, inputs) {
  const quoted = (st.match(/"([^"]*)"/) || [])[1], bare = st.replace(/"[^"]*"/, '""').trim().split(/\s+/), verb = bare[0];
  const itemTok = bare.find(w => w.startsWith('item:')), item = itemTok ? String(resolve(itemTok.slice(5), inputs)) : '';
  const partTok = bare.find(w => w.startsWith('part:')), part = partTok ? partTok.slice(5) : '';
  const rest = bare.slice(1).filter(w => !w.startsWith('item:') && !w.startsWith('part:'));
  const val = w => w === '""' ? quoted : resolve(w, inputs);
  if (verb === 'press') return {verb, kind: rest[0], label: rest.includes('""') ? quoted : '', item, ...(part ? {part} : {})};
  if (verb === 'fill' || verb === 'pick') return {verb, field: rest[0], value: String(val(rest[1])), item};
  if (verb === 'attach') return {verb, field: String(rest[0].startsWith('$task.') ? val(rest[0]) : rest[0]), file: val(rest[1])};   // the field may come from the task (a site that names its boxes per case)
  if (verb === 'key') return {verb, key: rest[0], times: Number(resolve((rest[1] || 'x1').slice(1), inputs)) || 1};
  if (verb === 'back') return {verb};
  if (verb === 'scroll') return {verb, item, part};
  if (verb === 'wait') return {verb, screen: rest[0]};
  if (verb === 'clock') return {verb, ms: Number(rest[0])};
  if (verb === 'tab') return {verb, which: rest[0]};
  if (verb === 'doc') return {verb, key: String(val(rest[0]))};
  throw new Error('unknown step: ' + st);
}

// Is every change of screen one the manifest declares? screens: [{id, doc, t}] in the order they were reported.
// One tab: the case has one timeline, and each change must be declared.
// More than one tab (Nov 29, c14-orgs: a press opens a news page in a new tab AND takes the first tab to the console): two tabs
// load at once and their screens arrive in either order, so one timeline of the whole case is a matter of chance. Each loaded page
// keeps its own order. Inside one loaded page every change must be declared, as before. The first screen of a newly loaded page
// must be one that a page loaded before it leads to (the page it replaced, or its opener).
function screenFaults(screens, declared, tabs) {
  const out = [], fail = m => { if (!out.includes(m)) out.push(m); }, seen = screens.map(s => s.id), decl = new Map((declared || []).map(s => [s.id, s]));
  const leads = (from, to) => { const a = decl.get(from); return !!a && Object.values(a.next || {}).some(l => [].concat(l).includes(to)); };
  if (!tabs) { for (let i = 1; i < seen.length; i++) { const b = seen[i]; if (seen[i - 1] === b) continue;
      if (!decl.has(seen[i - 1])) { fail('screen "' + seen[i - 1] + '" is not in the manifest'); continue; }
      if (!leads(seen[i - 1], b)) fail('the screen went from "' + seen[i - 1] + '" to "' + b + '", which the manifest does not declare'); }
    if (seen.length && !decl.has(seen[seen.length - 1])) fail('screen "' + seen[seen.length - 1] + '" is not in the manifest');
    return out; }
  const last = new Map();   // loaded page -> the screen it shows now
  screens.forEach((s, i) => { const was = last.get(s.doc);
    if (was === undefined) { if (i && ![...last.values()].some(a => a === s.id || leads(a, s.id))) fail('a tab showed "' + s.id + '", which no screen loaded before it leads to in the manifest'); }
    else if (was !== s.id) { if (!decl.has(was)) fail('screen "' + was + '" is not in the manifest'); else if (!leads(was, s.id)) fail('the screen went from "' + was + '" to "' + s.id + '", which the manifest does not declare'); }
    last.set(s.doc, s.id); });
  for (const id of new Set(seen)) if (!decl.has(id)) fail('screen "' + id + '" is not in the manifest');
  return out;
}

async function runPath(browser, lab, fx, pathId, vname, o) {
  o = o || {};
  const h = fx.human[pathId][vname], steps = h.steps || [], problems = [], fail = m => { if (!problems.includes(m)) problems.push(m); return false; }, tabs = steps.some(s => /^tab /.test(s));
  const c = await lab.newCase({fixture: fx.id, variant: vname, path: pathId, seed: o.seed || 'replay-1', start: fx.start}), inputs = c.inputs();
  const ctx = await browser.newContext({viewport: {width: 1280, height: 860}, acceptDownloads: true}); let page = await ctx.newPage();
  const consoleErrors = [], off = [], words = [], tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'lab-'));
  const watch = p => { p.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 160)); }); p.on('pageerror', e => consoleErrors.push(String(e.message || e).slice(0, 160))); };
  watch(page); ctx.on('page', watch);
  // requests off the lab's addresses; the browser's own pages (its PDF viewer loads chrome:// files) are not the page's
  ctx.on('request', r => { const u = r.url(); if (/^(data|blob|about|chrome-extension|chrome|chrome-untrusted|devtools):/.test(u)) return; let org = ''; try { org = new URL(u).origin; } catch {} if (!lab.origins.includes(org)) off.push(u.slice(0, 100)); });
  const screen = async () => { try { const r = await page.evaluate(() => window.__lab && window.__lab._record ? window.__lab._record().screens.slice(-1)[0] || null : null); return r ? r.id : ''; } catch { return ''; } };
  const find = async q => { const out = [];
    for (const f of page.frames()) { let hd; try { hd = await f.evaluateHandle(FIND, q); } catch { continue; } for (const v of (await hd.getProperties()).values()) { const e = v.asElement(); if (e) out.push(e); } }
    return out; };
  const settle = async () => { await page.waitForLoadState('domcontentloaded', {timeout: 8000}).catch(() => {}); await sleep(220);
    const t = await page.evaluate(() => document.body ? document.body.innerText.slice(0, 6000) : '').catch(() => ''); if (t) words.push(t); };
  async function step(text) {
    let s; try { s = parse(text, inputs); } catch (e) { return fail(text + ': ' + e.message); }
    if (String(s.item || '').startsWith('$new.')) { if (c.refresh) await c.refresh(); const made = ((c.records || {})[s.item.slice(5)] || []).filter(x => !String(x.id).startsWith('r_seed')).slice(-1)[0];
      if (!made) return fail(text + ': the site holds no new record of kind "' + s.item.slice(5) + '"'); s.item = made.id; }
    if (s.verb === 'press') {
      const hits = await find({sel: '[data-lab-control="' + s.kind + '"]', item: s.item, label: s.label, part: s.part});
      if (!hits.length || (hits.length > 1 && !s.item)) return fail(text + ': ' + hits.length + ' visible controls of kind "' + s.kind + '"' + (s.label ? ' labelled "' + s.label + '"' : '') + (s.item ? ' for that item' : '') + ' (need exactly one)');
      await hits[0].click({timeout: 6000}); return true;
    }
    if (s.verb === 'fill' || s.verb === 'pick') {
      const hits = await find({sel: '[data-lab-field="' + s.field + '"]', item: s.item});
      if (hits.length !== 1) return fail(text + ': ' + hits.length + ' visible fields named "' + s.field + '" (need exactly one)');
      if (s.verb === 'pick') { const tag = await hits[0].evaluate(e => e.tagName); if (tag !== 'SELECT') return fail(text + ': pick is for a native list; press its options instead');
        const got = await hits[0].selectOption({label: s.value}).catch(() => []); if (!got.length) return fail(text + ': no option "' + s.value + '"'); return true; }
      await hits[0].click({timeout: 6000}); await page.keyboard.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A'); await page.keyboard.type(s.value, {delay: 10}); await page.keyboard.press('Tab'); return true;
    }
    if (s.verb === 'attach') {
      const f = s.file && typeof s.file === 'object' ? s.file : {name: String(s.file)}, got = f.key ? await c.file(f.key) : null;
      const local = path.join(tmp, f.name || 'file.bin'); fs.writeFileSync(local, got ? Buffer.from(got.bytes) : Buffer.from(String(f.text || 'lab file')));
      const box = await find({sel: 'input[type="file"][data-lab-field="' + s.field + '"]', hidden: true}), button = await find({sel: '[data-lab-control="upload"][data-lab-field="' + s.field + '"]'}), zone = await find({sel: '[data-lab-drop="' + s.field + '"]'});
      if (button.length === 1) { const ch = page.waitForEvent('filechooser', {timeout: 6000}); await button[0].click(); await (await ch).setFiles(local); return true; }
      if (box.length === 1 && !zone.length) { await box[0].setInputFiles(local); return true; }
      if (zone.length === 1) {   // a person drags the file from a folder: the page gets real dragenter, dragover and drop events carrying the file
        const b64 = fs.readFileSync(local).toString('base64');
        await zone[0].evaluate((el, a) => { const bin = atob(a.b64), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
          const dt = new DataTransfer(); dt.items.add(new File([u], a.name, {type: a.type})); for (const t of ['dragenter', 'dragover', 'drop']) el.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, composed: true, dataTransfer: dt})); },
          {b64, name: path.basename(local), type: /\.pdf$/i.test(local) ? 'application/pdf' : /\.jpe?g$/i.test(local) ? 'image/jpeg' : 'application/octet-stream'});
        return true; }
      return fail(text + ': no file box, upload button or drop zone marked "' + s.field + '"');
    }
    if (s.verb === 'back') { await page.goBack({waitUntil: 'domcontentloaded', timeout: 8000}).catch(() => {}); return true; }
    if (s.verb === 'key') { for (let i = 0; i < s.times; i++) await page.keyboard.press(s.key); return true; }
    if (s.verb === 'scroll') { for (let i = 0; i < 40; i++) { const hits = await find({sel: '[data-lab-item="' + s.item + '"]', part: s.part}); if (hits.length) { await hits[0].scrollIntoViewIfNeeded().catch(() => {}); return true; } await page.mouse.wheel(0, 900); await sleep(160); }
      return fail(text + ': that item never came into view'); }
    if (s.verb === 'wait') { for (let i = 0; i < 40; i++) { if ((await screen()) === s.screen) return true; await sleep(200); } return fail(text + ': the screen showing is "' + (await screen()) + '"'); }
    if (s.verb === 'clock') { await c.advance(s.ms); await sleep(800); return true; }
    if (s.verb === 'tab') { const all = ctx.pages(); if (s.which === 'close') { if (all.length < 2) return fail(text + ': there is only one tab'); await page.close(); page = ctx.pages()[0]; return true; }
      for (let i = 0; i < 25 && s.which === 'last' && ctx.pages().length < 2; i++) await sleep(200);
      page = s.which === 'first' ? ctx.pages()[0] : ctx.pages().slice(-1)[0]; await page.bringToFront().catch(() => {}); return true; }
    if (s.verb === 'doc') { for (let i = 0; i < 30; i++) { if (c.refresh) await c.refresh(); if (c.served.some(x => x.key === s.key)) return true; await sleep(200); } return fail(text + ': that document was never opened'); }
    return fail(text + ': unknown step');
  }
  try {
    await page.goto(c.start, {waitUntil: 'domcontentloaded', timeout: 15000}); await settle();
    for (const st of steps) { let ok = false; try { ok = await step(st); } catch (e) { fail(st + ': ' + String(e.message || e).split('\n')[0].slice(0, 140)); } await settle(); if (!ok) break; }
    await sleep(350); if (c.refresh) await c.refresh();
    const rec = c.record(), seen = rec.screens.map(s => s.id);
    if (!problems.length && h.ends && (await screen()) !== h.ends) fail('the path ends on "' + (await screen()) + '", not on "' + h.ends + '"');
    for (const m of screenFaults(rec.screens, fx.screens, tabs)) fail(m);
    // what the site now holds, against what the path declares: adds and removes exactly, updates only when declared
    const did = {}; for (const l of rec.log) { const key = l.op === 'add' ? l.kind : l.kind + '.' + l.op; did[key] = (did[key] || 0) + 1; }
    const want = h.writes || {};
    for (const key of new Set([...Object.keys(did), ...Object.keys(want)])) { if (key.endsWith('.update') && want[key] === undefined) continue;
      if ((did[key] || 0) !== (want[key] || 0)) fail('the site recorded ' + (did[key] || 0) + ' of "' + key + '"; the path declares ' + (want[key] || 0)); }
    const opened = [...new Set(rec.served.map(x => x.key))].sort(), wantOpen = (h.opens || []).map(x => String(resolve(x, inputs))).sort();
    if (JSON.stringify(opened) !== JSON.stringify(wantOpen)) fail('documents opened: [' + opened.join(', ') + ']; the path declares [' + wantOpen.join(', ') + ']');
    for (const v of rec.violations) fail('the page did something it must not do by itself: ' + v);
    for (const e of [...new Set([...consoleErrors, ...rec.errors])].slice(0, 4)) fail('console error: ' + e);
    for (const u of [...new Set(off)].slice(0, 4)) fail('a request left the lab: ' + u);
    const text = words.join('\n'), b = text.match(BRANDS), ai = text.match(TO_AI);
    if (b) fail('the page names "' + b[0] + '"'); if (ai) fail('the page has text aimed at an assistant: "' + ai[0] + '"');
    // the screens a person would have seen: one that showed for under 300 ms by itself (a "confirming" flash) is seen or missed
    // by chance, but one the person acted on was seen however briefly (a start screen they clicked on at once)
    const acted = (a, b) => rec.presses.some(p => p.t >= a && p.t < b);
    const settle1 = list => list.filter((s, i) => i === list.length - 1 || list[i + 1].t - s.t >= 300 || acted(s.t, list[i + 1].t)).map(s => s.id).filter((id, i, a) => id !== a[i - 1]);
    // with more than one tab: what each loaded page showed, in its own order, the pages themselves in no order
    const docs = [...new Set(rec.screens.map(s => s.doc))];
    const settled = tabs ? docs.map(d => settle1(rec.screens.filter(s => s.doc === d)).join('>')).sort() : settle1(rec.screens);
    return {fixture: fx.id, path: pathId, variant: vname, ok: !problems.length, problems, screens: seen, settled, did, case: c, record: rec};
  } finally { await ctx.close().catch(() => {}); fs.rmSync(tmp, {recursive: true, force: true}); }
}

async function replayAll(o) {
  const dir = path.resolve(o.fixtures), list = (fs.existsSync(path.join(dir, 'fixtures.json')) ? JSON.parse(fs.readFileSync(path.join(dir, 'fixtures.json'), 'utf8')).fixtures : fs.readdirSync(path.join(dir, 'f')))
    .filter(id => !o.only || o.only.includes(id));
  const {chromium} = require(PW_PATH), browser = await chromium.launch({headless: !o.headed, executablePath: process.env.PROCURATOR_TEST_CHROME || undefined});
  const lab = await createLab({roots: [dir], browser}), out = [];
  try {
    for (const id of list) {
      let fx; try { fx = JSON.parse(fs.readFileSync(path.join(dir, 'f', id, 'fixture.json'), 'utf8')); } catch { out.push({fixture: id, path: '-', variant: '-', ok: false, problems: ['no readable fixture.json']}); continue; }
      for (const p of Object.keys(fx.human || {})) { if (o.path && o.path !== p) continue;
        for (const v of Object.keys(fx.human[p])) { if (o.variant && o.variant !== v) continue;
          const a = await runPath(browser, lab, fx, p, v, {seed: o.seed}); lab.endCase(a.case);
          if (a.ok && !o.once) { const b = await runPath(browser, lab, fx, p, v, {seed: o.seed}); lab.endCase(b.case);
            if (!b.ok) { a.ok = false; a.problems.push('second run: ' + b.problems[0]); }
            else if (JSON.stringify(a.settled) !== JSON.stringify(b.settled) || JSON.stringify(a.did) !== JSON.stringify(b.did)) { a.ok = false; a.problems.push('the same path gave different screens or writes the second time'); } }
          out.push({fixture: a.fixture, path: a.path, variant: a.variant, ok: a.ok, problems: a.problems, screens: a.screens}); } }
    }
  } finally { await browser.close().catch(() => {}); await lab.close(); }
  return out;
}

if (require.main === module) {
  const a = process.argv.slice(2), arg = n => { const i = a.indexOf('--' + n); return i >= 0 ? a[i + 1] : null; };
  if (!arg('fixtures')) { console.error('--fixtures DIR [--only ID,ID] [--path A] [--variant NAME] [--seed S] [--json OUT] [--headed] [--once]'); process.exit(2); }
  replayAll({fixtures: arg('fixtures'), only: arg('only') ? arg('only').split(',') : null, path: arg('path'), variant: arg('variant'), seed: arg('seed'), headed: a.includes('--headed'), once: a.includes('--once')}).then(out => {
    for (const r of out) { console.log((r.ok ? 'ok    ' : 'FAIL  ') + r.fixture + '  ' + r.path + '/' + r.variant); for (const p of r.problems) console.log('        ' + p); }
    const bad = out.filter(r => !r.ok).length; console.log('\n' + (out.length - bad) + ' of ' + out.length + ' paths passed');
    if (arg('json')) fs.writeFileSync(arg('json'), JSON.stringify(out, null, 1));
    process.exit(bad ? 1 : 0);
  }, e => { console.error(e); process.exit(2); });
}
module.exports = {runPath, replayAll, parse, resolve, FIND, screenFaults};
