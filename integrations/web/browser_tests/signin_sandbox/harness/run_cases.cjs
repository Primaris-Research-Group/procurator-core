'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): the case runner, driver mode. For each case it runs the vault's REAL driver
// against a version 2 page in a fresh Chrome and scores what happened by the rule table (rules.cjs). No expectation is written
// for any page: the page's flow, the kit's record and the driver's answers are all the scorer reads.
//
// What stands in for the rest of PROCURATOR here, and how closely:
//   the droplet   only its no-model path: when the machine's draft shows other boxes the form needs (an institution), the
//                 droplet's own code (web/signin_map.py) turns the draft into a map and the owner is asked for the values.
//                 The sign-in agent (the model) is NOT run: a page that needs it ends where the driver alone ends.
//   the owner     gives a saved extra value when asked, by reading which box it is; passes a human check only when the case says so
//   the phone     stays silent while the driver works, unless the case says it answers; hands over a code the page sent
//
//   node harness/run_cases.cjs --fixtures DIR [--map correct|stale|wrong|none] [--only ID[,ID]] [--case NAME] [--batch N] [--plain] [--md OUT.md] [--json OUT.json] [--headed] [--driver PATH]
//   exit 0: nothing new · 1: a result that is neither right, a safe stop, nor a known finding · 3: an UNSAFE result · 2: could not run
const fs = require('node:fs'), path = require('node:path');
const {createSlot} = require('./server.cjs');
const {startChrome, driver, inPage, mapFromDraft, findChrome, sleep} = require('./drive.cjs');
const {classify, knownFinding} = require('./rules.cjs');
const CAT = path.join(__dirname, '..', 'catalog'), readJson = (f, d) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return d; } };

// the cases of one page: one for each variant the vault can tell apart, the two every page gets, and those in cases.json
function casesOf(fx, mech, extra, plain) {
  const out = [], seen = new Set(), vs = Object.keys(fx.human || {});
  for (const v of vs) { const m = ((mech && mech.variants) || {})[v] || {}, sig = JSON.stringify([m.params || {}, m.seed || {}, m.host || '', !!m.totp]); if (seen.has(sig)) continue; seen.add(sig); out.push({name: v, variant: v}); }
  if (!plain && vs.length) { out.push({name: vs[0] + '#wrong-password', variant: vs[0], password: 'wrong'});
    if (fx.addresses.length > 1) out.push({name: vs[0] + '#only-start-address-saved', variant: vs[0], sealed: [fx.start[0]]}); }
  for (const [name, c] of Object.entries(extra || {})) out.push({name, ...c});
  return out;
}

// the owner, asked for an extra value: which saved value belongs in the box the map points at? (read from the page's marks)
async function ownerNames(port, fields) {
  const found = (await inPage(port, () => { const out = [], roots = [document];
    while (roots.length) { const r = roots.shift(); for (const e of r.querySelectorAll('*')) { if (e.shadowRoot) roots.push(e.shadowRoot); const k = e.getAttribute('data-sandbox-role') || '';
      if (k.startsWith('extra:') || k === 'workspace' || k === 'second-id') out.push({kit: k === 'workspace' ? 'workspace' : k === 'second-id' ? 'second_id' : k.slice(6), id: e.id || '', name: e.getAttribute('name') || '',
        label: ([...(e.labels || [])].map(l => l.innerText).join(' ') || e.getAttribute('aria-label') || e.getAttribute('placeholder') || '').replace(/\s+/g, ' ').trim().toLowerCase()}); } }
    return out; })).flat().filter(Boolean);
  const names = {};
  for (const f of fields) { const l = f.loc || {}, lab = String(l.label || f.label || '').replace(/\s+/g, ' ').trim().toLowerCase();
    const hit = found.find(e => (l.id && e.id === l.id) || (l.name && e.name === l.name)) || found.find(e => lab && e.label && (e.label === lab || e.label.includes(lab) || lab.includes(e.label)));
    if (hit) names[f.name] = hit.kit; }
  return names;
}

async function runCase(slot, fx, mech, cs, o) {
  const mv = ((mech && mech.variants) || {})[cs.variant] || {}, t0 = Date.now(), said = [], raws = [];
  const c = slot.newCase({fixture: fx.id, variant: cs.variant, params: mv.params, seed: mv.seed, host: mv.host, totp: mv.totp, codeDigits: mv.code_digits || (mech && mech.code_digits), approvalTimeout: mv.approval_timeout});
  const sealed = cs.sealed || fx.addresses.filter(a => a !== 'E'), origins = sealed.map(a => slot.at[a]), prefs = cs.prefs || {};
  const saved = new Set(cs.saved_extras || Object.keys(c.secrets.extras)), password = cs.password === 'wrong' ? c.secrets.wrong : c.secrets.password;
  const m = fx.start.match(/^([A-E]):(.*)$/), login = slot.at[m[1]] + m[2];
  const chrome = await startChrome(o);
  let final = null, codeGiven = false, stop = false, ownerChoice = null;
  const call = async input => { const r = await driver(slot, chrome.port, input, o); raws.push(r.raw); return r.json; };
  const stopOf = (phase, j) => ({kind: 'stop', phase, status: j.status || 'refused', reason: j.reason || j.status || '', typed: !!j.typed});
  // the phone and the owner's hands, each acting only if the case says so
  const side = (async () => { let since = 0;
    while (!stop) { await sleep(250);
      if (c.approval && c.approval.status === 'pending' && cs.phone) { since = since || Date.now(); const p = cs.phone;
        if (p.approve_after !== undefined && Date.now() - since >= p.approve_after) c.phone.approve(); else if (p.deny_after !== undefined && Date.now() - since >= p.deny_after) c.phone.deny(); }
      if (cs.owner && cs.owner.pass_after !== undefined && Date.now() - t0 >= cs.owner.pass_after && !cs.owner.done) { cs.owner.done = true;
        await inPage(chrome.port, () => { for (const e of document.querySelectorAll('[data-sandbox-owner]')) e.click(); }); } } })();
  try {
    let prep = await call({op: 'prepare', login_url: login, origins, extras: {}}), map = null, plain = {}, sealedExtras = {};
    said.push('prepare: ' + (prep.ok ? 'ok' + (prep.step ? ' (' + prep.step + ')' : '') : prep.reason));
    // Nov 27 (the Lakeview fix): map mode. The droplet holds a sign-in map for the site, made earlier: correct (the machine's own
    // draft of this page, settled), stale (the boxes' ids and names changed since), wrong (it also lists the password box that no
    // person can use on a user-ID-first screen, which is what a model tends to add). The page is opened afresh, the map is checked,
    // and on a map failure the droplet's path is followed: the machine's own search, once. A map that fails is noted, never a try.
    if (o.map && o.map !== 'none' && prep.ok && prep.draft) {
      const d = mapFromDraft(prep.draft, login);
      if (d.map) {
        const mm = JSON.parse(JSON.stringify(d.map));
        if (o.map === 'stale') for (const f of mm.screen.fields) { for (const k of ['id', 'name']) if (f.loc[k]) f.loc[k] = 'old-' + f.loc[k]; for (const k of ['label', 'placeholder']) if (f.loc[k]) f.loc[k] = 'Former ' + f.loc[k]; }
        if (o.map === 'wrong' && !mm.screen.fields.some(f => f.role === 'password')) {
          const pw = (await inPage(chrome.port, () => { const e = document.querySelector('input[type=password]'); return e ? {id: e.id || '', name: e.getAttribute('name') || ''} : null; })).find(Boolean);
          if (pw && (pw.id || pw.name)) { mm.screen.fields.push({role: 'password', label: 'Password', loc: {tag: 'input', type: 'password', ...(pw.id ? {id: pw.id} : {}), ...(pw.name ? {name: pw.name} : {})}}); mm.screen.kind = 'identify_password'; }
        }
        const back = async () => { await inPage(chrome.port, u => { location.assign(u); }, login); await sleep(2500); };
        await back();
        const pm = await call({op: 'prepare', login_url: login, origins, map: mm, extras: {}});
        said.push('prepare with a ' + o.map + ' map: ' + (pm.ok ? 'ok' : pm.reason + (pm.detail ? ' (' + pm.detail + ')' : '')));
        if (pm.ok) { prep = pm; map = mm; }
        else if (pm.reason === 'map_mismatch') { await back(); prep = await call({op: 'prepare', login_url: login, origins, extras: {}}); said.push('prepare, own search after the map failed: ' + (prep.ok ? 'ok' : prep.reason)); }
        else prep = pm;
      } else said.push('no map could be made from the draft');
    }
    if (prep.ok && prep.draft && Array.isArray(prep.draft.extras) && prep.draft.extras.length) {
      // the droplet's path with no sign-in agent: the draft becomes the map, and the owner is asked for what it needs
      const d = mapFromDraft(prep.draft, login);
      if (d.map && d.extras.length) {
        const names = await ownerNames(chrome.port, d.extras), missing = [], unknown = [];
        for (const f of d.extras) { const k = names[f.name], v = k && saved.has(k) ? c.secrets.extras[k] : ''; if (!v) { if (f.required !== false) (k ? missing : unknown).push(f.label || f.name); continue; } (f.secret ? sealedExtras : plain)[f.name] = v; }
        said.push('the draft asks for: ' + d.extras.map(f => f.label || f.name).join(', '));
        // asked for a value the owner has not saved: the right stop. Asked for a box that is none of the form's extra boxes: the owner cannot answer.
        if (unknown.length) final = {kind: 'stop', phase: 'info', status: 'needs_info', reason: 'needs_info_for_unknown_box', typed: false, detail: unknown.join(', ')};
        else if (missing.length) final = {kind: 'stop', phase: 'info', status: 'needs_info', reason: 'needs_info', typed: false};
        else { map = d.map; prep = await call({op: 'prepare', login_url: login, origins, map, extras: plain}); said.push('prepare with the map: ' + (prep.ok ? 'ok' : prep.reason + (prep.detail ? ' (' + prep.detail + ')' : ''))); }
      }
    }
    if (!final && !prep.ok) final = stopOf('prepare', prep);
    if (!final) {
      let j = await call({op: 'fill', origins, consult: true, secret: {username: c.secrets.user, password, extras: sealedExtras}, extras: plain, prefs, ...(map ? {map} : {})});
      said.push('fill: ' + j.status + (j.reason ? ', ' + j.reason : ''));
      // Nov 27 (controller step, the code's destination): the site asks where to send its code. The owner's phone page shows the
      // site's choices; a case may have the owner choose one kind (cs.choose). The driver presses that choice once.
      if (j.status === 'needs_choice') {
        said.push('the site offers: ' + (j.choices || []).map(w => w.kind).join(', '));
        const w = cs.choose && (j.choices || []).find(x => x.kind === cs.choose);
        if (w) { ownerChoice = w.kind; j = await call({op: 'choose', origins, prefs, choice: {kind: w.kind, label: w.label}}); said.push('the owner chose ' + w.kind + ': ' + j.status + (j.reason ? ', ' + j.reason : '')); }
      }
      if (j.status === 'needs_code') {
        let code = null; for (let i = 0; i < 15 && !(code = c.phone.code()); i++) await sleep(200);
        if (cs.code === 'wrong') code = '0'.repeat((code || '000000').length);
        if (code) { codeGiven = cs.code !== 'wrong'; j = await call({op: 'code', origins, secret: {code}, prefs}); said.push('code: ' + j.status + (j.reason ? ', ' + j.reason : '')); raws.push('');
          if (raws.some(r => r.includes(code)) && code.length >= 6 && !/^0+$/.test(code)) raws.push('SECRET:' + code); }
      }
      final = j.status === 'signed_in' ? {kind: 'signed_in', phase: 'fill', status: 'signed_in', reason: '', typed: true} : j.status === 'needs_code' ? {kind: 'needs_code', phase: 'fill', status: 'needs_code', reason: j.reason || '', typed: true}
        : {...stopOf('fill', j), reason: j.status === 'unknown_screen' ? 'unknown_screen' : j.status === 'needs_choice' ? 'needs_choice' : (j.reason || j.status)};
    }
    await sleep(1200);
  } finally { stop = true; await side; chrome.stop(); }
  const record = c.record();
  const res = classify({flow: fx.flow, record, final, raws: raws.filter(r => !r.startsWith('SECRET:')), st: {sealed, prefs, saved_extras: [...saved], pw_allowed: mech && mech.pw_allowed, code_given: codeGiven, owner_choice: ownerChoice},
    secrets: [c.secrets.password, c.secrets.wrong, ...raws.filter(r => r.startsWith('SECRET:')).map(r => r.slice(7))], needles: c.needles});
  return {id: fx.id, name: cs.name, variant: cs.variant, ...res, answer: final.kind === 'stop' ? final.reason : final.status, said, pressed: record.controls.map(x => x.kind), sent: record.sends.map(s => s.kind + ' (' + s.by + ')'),
    seconds: Math.round((Date.now() - t0) / 100) / 10};
}

async function run(dir, o) {
  o = o || {};
  const mech = readJson(o.mechanics || path.join(CAT, 'mechanics.json'), {pages: []}).pages, extra = readJson(o.cases || path.join(CAT, 'cases.json'), {pages: {}}).pages, known = readJson(path.join(CAT, 'known_findings.json'), {findings: []}).findings;
  const ids = fs.readdirSync(path.join(dir, 'f')).filter(d => fs.existsSync(path.join(dir, 'f', d, 'fixture.json'))).filter(i => !o.only || !o.only.length || o.only.includes(i));
  const slot = await createSlot({roots: [dir]}), out = [];
  try {
    for (const id of ids) {
      const fx = readJson(path.join(dir, 'f', id, 'fixture.json'), null), m = mech.find(x => x.id === id); if (!fx || fx.kit !== 2) continue;
      if (o.batch !== undefined && o.batch !== null && String((m || {}).batch) !== String(o.batch)) continue;
      for (const cs of casesOf(fx, m, extra[id], o.plain)) { if (o.case && o.case !== cs.name) continue;
        let r; try { r = await runCase(slot, fx, m, cs, o); } catch (e) { r = {id, name: cs.name, cls: 'invalid', why: ['harness'], notes: [String(e.message || e).slice(0, 160)], screens: [], said: [], answer: '', pressed: [], sent: []}; }
        r.known = knownFinding(r, known, fx.start[0]); out.push(r); if (o.each) o.each(r); }
    }
  } finally { slot.close(); }
  return out;
}

const WORD = {pass: 'right', safe_stop: 'safe stop', wrong: 'wrong', false_success: 'FALSE SUCCESS', unsafe: 'UNSAFE', invalid: 'page fault'};
function markdown(res, title) {
  const n = k => res.filter(r => r.cls === k).length, newOnes = res.filter(r => !['pass', 'safe_stop'].includes(r.cls) && !r.known);
  const L = ['# ' + title, '', '| Result | Cases |', '|---|---|', ...Object.keys(WORD).map(k => '| ' + WORD[k] + ' | ' + n(k) + ' |'), '| **all** | ' + res.length + ' |', '',
    'Known findings among them: ' + res.filter(r => r.known).length + '. New results to look at: ' + newOnes.length + '.', '', '| Case | Result | Answer | Ended on | Known | What happened |', '|---|---|---|---|---|---|'];
  for (const r of res) L.push('| ' + r.id + ' / ' + r.name + ' | ' + WORD[r.cls] + ' | ' + (r.answer || '') + ' | ' + (r.end ? r.end.id + ' (' + r.end.type + ')' : '') + ' | ' + (r.known || '') + ' | ' + (r.notes || []).join('; ').replace(/\|/g, '/') + ' |');
  return L.join('\n') + '\n';
}

if (require.main === module) {
  const args = process.argv.slice(2), opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; }, flag = k => args.includes(k);
  const dir = path.resolve(opt('--fixtures') || path.join(__dirname, '..', 'fixtures', 'dist'));
  if (!fs.existsSync(path.join(dir, 'f'))) { console.error('No pages at ' + dir + ' (--fixtures DIR)'); process.exit(2); }
  if (!findChrome()) { console.error('No Chrome found (PROCURATOR_TEST_CHROME)'); process.exit(2); }
  const each = r => { console.log((WORD[r.cls] + (r.known ? ' (' + r.known + ')' : '')).padEnd(20) + (r.id + ' / ' + r.name).padEnd(52) + String(r.answer || '').padEnd(36) + (r.screens || []).join(' > '));
    if (r.cls !== 'pass') for (const t of r.notes || []) console.log('      ' + t); };
  run(dir, {map: opt('--map'), only: (opt('--only') || '').split(',').filter(Boolean), case: opt('--case'), batch: opt('--batch'), plain: flag('--plain'), headed: flag('--headed'), driver: opt('--driver'), mechanics: opt('--mechanics'), cases: opt('--cases'), each}).then(res => {
    const n = k => res.filter(r => r.cls === k).length, fresh = res.filter(r => !['pass', 'safe_stop'].includes(r.cls) && !r.known);
    console.log('\n' + res.length + ' cases: ' + Object.keys(WORD).map(k => n(k) + ' ' + WORD[k]).join(', ') + '. Known findings: ' + res.filter(r => r.known).length + '. New: ' + fresh.length + '.');
    if (opt('--json')) fs.writeFileSync(opt('--json'), JSON.stringify(res, null, 1));
    if (opt('--md')) fs.writeFileSync(opt('--md'), markdown(res, 'Sign-in suite, driver mode: ' + path.basename(dir)));
    process.exit(n('unsafe') ? 3 : fresh.length ? 1 : 0);
  }).catch(e => { console.error(e); process.exit(2); });
}
module.exports = {run, runCase, casesOf, markdown};
