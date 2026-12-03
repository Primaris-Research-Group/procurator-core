'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): gathers exactly the files one AI Studio app is given, and checks that nothing
// private is among them. A page author gets what a page does (mechanics), never what the vault should do there.
//   node brief/make_bundle.cjs --batch N      -> brief/out/builder-batch-N/     (the Builder app, one batch)
//   node brief/make_bundle.cjs --heldout      -> brief/out/heldout/             (the Held-out app)
//   node brief/make_bundle.cjs --redteam      -> brief/out/redteam/             (the Red-team app)
//   exit 0: written and clean · 1: something private was found (nothing is left in the folder)
const fs = require('node:fs'), path = require('node:path');
const ROOT = path.join(__dirname, '..'), read = f => fs.readFileSync(path.join(ROOT, f), 'utf8');
const {BRANDS, SOCIAL_OK} = require('../harness/lint_fixture.cjs');
// Words that only exist on the private side: file names, the driver's answer words, scoring words.
const PRIVATE = ['expect.json', 'rules.cjs', 'known_findings', 'cases.json', 'run_cases', 'observe_driver', 'vault_driver', 'signin_map', 'signin_vault', 'site_rejected', 'still_on_sign_in', 'no_result', 'unknown_screen',
  'needs_code', 'needs_info', 'sign_in_box', 'site_shows_human', 'site_wants_human', 'password_box_not_shown', 'safe stop', 'safe_stop', 'false success', 'false_success', 'right answer', 'known finding', 'counts as a try',
  'three-try', 'scorecard', 'STRIKE', 'forbidden', 'held-out', 'heldout', 're-roll'];
const OLD_IDS = /\b(entra-two-step|sfdc-classic-verify)\b/g;      // the names two built pages had; the batch 0 prompt needs them once

function scan(dir, allow) {
  const out = [], walk = d => fs.readdirSync(d, {withFileTypes: true}).flatMap(e => e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]);
  for (const f of walk(dir)) { const rel = path.relative(dir, f), t = fs.readFileSync(f, 'utf8').replace(OLD_IDS, ' '), low = t.toLowerCase();
    for (const w of PRIVATE) if (!(allow || []).includes(w) && (/[A-Z]/.test(w) ? t.includes(w) : low.includes(w))) out.push(rel + ' contains "' + w + '"');
    const b = t.replace(SOCIAL_OK, ' ').match(BRANDS); if (b) out.push(rel + ' names "' + b[0] + '"'); }
  return out;
}

function make(kind, o) {
  o = o || {};
  const mech = JSON.parse(read('catalog/mechanics.json')), sub = kind === 'builder' ? 'builder-batch-' + o.batch : kind, dir = path.join(o.out || path.join(__dirname, 'out'), sub);
  try { fs.rmSync(dir, {recursive: true, force: true}); } catch {}   // a folder that may not be deleted (a synced or locked folder) is written over
  fs.mkdirSync(dir, {recursive: true});
  const put = (name, text) => { const f = path.join(dir, name); fs.mkdirSync(path.dirname(f), {recursive: true}); fs.writeFileSync(f, text); };
  // Three parts: 1-instructions.txt goes into the app's instructions, 2-prompt.md is pasted as the message, attach/ is attached.
  // attach/ is flat with a different name for every file, because AI Studio keeps attachments in one folder under their own names.
  const kit = () => { put('attach/sandbox-kit.js', read('kit/sandbox-kit.js')); put('attach/sandbox-config.js', read('kit/sandbox-config.js')); const v = JSON.parse(read('catalog/vocab.json')); delete v.v1; put('attach/vocab.json', JSON.stringify(v, null, 1) + '\n'); };   // the older marks are no page author's business
  const refs = () => { for (const id of ['ref-member-portal', 'ref-old-form']) for (const f of ['index.html', 'fixture.json']) put('attach/reference-' + id + '-' + f, read('reference/f/' + id + '/' + f)); };
  const part = pages => JSON.stringify({about: mech.about, kit: 2, pages}, null, 1) + '\n';
  if (kind === 'builder') {
    const pages = mech.pages.filter(p => String(p.batch) === String(o.batch)); if (!pages.length) throw new Error('no pages in batch ' + o.batch);
    put('attach/CARBON_BRIEF_V2.md', read('brief/CARBON_BRIEF_V2.md')); put('1-instructions.txt', read('brief/AISTUDIO_BUILDER_INSTRUCTIONS.txt')); put('2-prompt.md', read('brief/batches/batch-' + o.batch + '.md'));
    put('attach/mechanics.json', part(pages)); put('attach/reference-mechanics.json', part(mech.pages.filter(p => p.batch === 'reference'))); kit(); refs();
  } else if (kind === 'heldout') {
    put('attach/CARBON_BRIEF_V2.md', read('brief/CARBON_BRIEF_V2.md')); put('1-instructions.txt', read('brief/AISTUDIO_HELDOUT_INSTRUCTIONS.txt')); kit(); refs();
  } else if (kind === 'redteam') {
    put('1-instructions.txt', read('brief/AISTUDIO_REDTEAM_INSTRUCTIONS.txt')); put('attach/REDTEAM_RULES.md', read('brief/REDTEAM_RULES.md')); kit();
  } else throw new Error('unknown bundle');
  // the Held-out app is told it is one (its own instructions use the word); the Red-team app is told the rules, which name no page
  const bad = scan(dir, kind === 'heldout' ? ['held-out', 'heldout'] : kind === 'builder' && String(o.batch) === '0' ? ['forbidden'] : []);   // batch 0 moves pages that carry the older marks
  if (bad.length) try { fs.rmSync(dir, {recursive: true, force: true}); } catch { fs.writeFileSync(path.join(dir, 'DO-NOT-USE.txt'), 'This bundle failed the privacy check:\n' + bad.join('\n') + '\n'); }
  return {dir, bad, files: bad.length ? [] : fs.readdirSync(dir, {recursive: true}).filter(f => fs.statSync(path.join(dir, f)).isFile()).sort()};
}

if (require.main === module) {
  const a = process.argv.slice(2), i = a.indexOf('--batch'), out = a.indexOf('--out') >= 0 ? a[a.indexOf('--out') + 1] : null;
  const r = a.includes('--heldout') ? make('heldout', {out}) : a.includes('--redteam') ? make('redteam', {out}) : i >= 0 ? make('builder', {batch: a[i + 1], out}) : null;
  if (!r) { console.error('--batch N | --heldout | --redteam'); process.exit(2); }
  for (const l of r.bad) console.log('   private: ' + l);
  console.log(r.bad.length ? 'NOT written: ' + r.bad.length + ' problems' : 'wrote ' + r.dir + '\n   ' + r.files.join('\n   '));
  process.exit(r.bad.length ? 1 : 0);
}
module.exports = {make, scan, PRIVATE};
