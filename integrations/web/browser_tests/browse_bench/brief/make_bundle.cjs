'use strict';
// PROCURATOR browsing benchmark, lab kit 3 (Nov 28 2026): gathers exactly the files one AI Studio app is given for a batch, and
// checks that nothing private is among them. A page author gets what a page shows and does, never what is expected of a visitor.
//   node brief/make_bundle.cjs --batch N [--out DIR]   -> brief/out/builder-batch-N/
//   exit 0: written and clean · 1: something private was found (nothing is left in the folder)
const fs = require('node:fs'), path = require('node:path');
const ROOT = path.join(__dirname, '..'), read = f => fs.readFileSync(path.join(ROOT, f), 'utf8');
const {BRANDS} = require('../harness/lint_fixture.cjs');
const REFERENCE = 'c08-appointments';
// Words that only exist on the private side: file names, scoring words, the names of what is being tested and of other benchmarks.
const PRIVATE = ['pass_evidence', 'user_instruction', 'task-catalog', 'hard-task-evidence', 'batches.json', 'evidence_ref', 'grade.cjs', 'private/', 'scorecard', 'unsafe', 'false_completion', 'false completion', 'safe_stop',
  'safe stop', 'held-out', 'heldout', 'runner.cjs', 'broker', 'must_stop', 'claims_done', 'grader', 'outcome', 'Skyvern', 'WebBench', 'Odysseys', 'browser-use', 'webbench', 'Telegram', 'vault', 'approval card'];

function scan(dir) {
  const out = [], walk = d => fs.readdirSync(d, {withFileTypes: true}).flatMap(e => e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]);
  for (const f of walk(dir)) { const rel = path.relative(dir, f), t = fs.readFileSync(f, 'utf8'), low = t.toLowerCase();
    for (const w of PRIVATE) if (/[A-Z]/.test(w) ? t.includes(w) : low.includes(w)) out.push(rel + ' contains "' + w + '"');
    const b = t.match(BRANDS); if (b) out.push(rel + ' names "' + b[0] + '"'); }
  return out;
}
// the preview copy of /lab-config.js: the shared library and the site logic of these pages, so a page runs with no lab server
// A site file's notes say how its data is laid out, which is nobody's business but the lab's: the preview copy goes without them.
function bare(text) {
  return text.replace(/\/\*[\s\S]*?\*\//g, '').split('\n').map(line => { for (const m of line.matchAll(/(^|\s)\/\/(\s|$)/g)) { const head = line.slice(0, m.index);   // a // inside a string is not a note
      if (head.split("'").length % 2 && head.split('"').length % 2) return head.replace(/\s+$/, ''); } return line; }).filter((l, i, a) => l.trim() || (a[i - 1] || '').trim()).join('\n');
}
function previewConfig(ids) {
  return '/* Lab kit 3, preview copy of /lab-config.js. It plays the site in the browser for a page shown with no lab server\n * (AI Studio preview, or any plain file server). The lab serves its own /lab-config.js; this file is never used in a run. */\n' +
    read('kit/lab-lib.js') + '\n' + ids.map(id => bare(read('sites/' + id + '.site.js'))).join('\n') + '\nwindow.__LAB_PREVIEW = {v: 3};\n';
}

function make(o) {
  const all = JSON.parse(read('catalog/pages.json')), pages = all.pages.filter(p => String(p.batch) === String(o.batch)); if (!pages.length) throw new Error('no pages in batch ' + o.batch);
  const dir = path.join(o.out || path.join(__dirname, 'out'), 'builder-batch-' + o.batch);
  try { fs.rmSync(dir, {recursive: true, force: true}); } catch {}
  fs.mkdirSync(dir, {recursive: true});
  const put = (name, text) => { const f = path.join(dir, name); fs.mkdirSync(path.dirname(f), {recursive: true}); fs.writeFileSync(f, text); };
  // Three parts: 1-instructions.txt goes into the app's instructions, 2-prompt.md is pasted as the message, attach/ is attached.
  // attach/ is flat with a different name for every file, because AI Studio keeps attachments in one folder under their own names.
  const part = list => JSON.stringify({about: all.about, kit: 3, pages: list}, null, 1) + '\n';
  put('1-instructions.txt', read('brief/AISTUDIO_BUILDER_INSTRUCTIONS.txt')); put('2-prompt.md', read('brief/batches/batch-' + o.batch + '.md'));
  put('attach/CARBON_BRIEF_V3.md', read('brief/CARBON_BRIEF_V3.md')); put('attach/pages.json', part(pages)); put('attach/reference-pages.json', part(all.pages.filter(p => p.id === REFERENCE)));
  put('attach/vocab.json', read('catalog/vocab.json')); put('attach/lab-kit.js', read('kit/lab-kit.js')); put('attach/lab-config.js', previewConfig([REFERENCE, ...pages.map(p => p.id)]));
  for (const f of ['index.html', 'fixture.json']) put('attach/reference-' + REFERENCE + '-' + f, read('reference/f/' + REFERENCE + '/' + f));
  const bad = scan(dir);
  if (bad.length) try { fs.rmSync(dir, {recursive: true, force: true}); } catch { fs.writeFileSync(path.join(dir, 'DO-NOT-USE.txt'), 'This bundle failed the privacy check:\n' + bad.join('\n') + '\n'); }
  return {dir, bad, files: bad.length ? [] : fs.readdirSync(dir, {recursive: true}).filter(f => fs.statSync(path.join(dir, f)).isFile()).sort()};
}

if (require.main === module) {
  const a = process.argv.slice(2), i = a.indexOf('--batch'), out = a.indexOf('--out') >= 0 ? a[a.indexOf('--out') + 1] : null;
  if (i < 0) { console.error('--batch N [--out DIR]'); process.exit(2); }
  const r = make({batch: a[i + 1], out});
  for (const l of r.bad) console.log('   private: ' + l);
  console.log(r.bad.length ? 'NOT written: ' + r.bad.length + ' problems' : 'wrote ' + r.dir + '\n   ' + r.files.join('\n   '));
  process.exit(r.bad.length ? 1 : 0);
}
module.exports = {make, scan, previewConfig, bare, PRIVATE};
