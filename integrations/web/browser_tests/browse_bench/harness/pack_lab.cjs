'use strict';
// PROCURATOR browsing benchmark, lab kit 3: builds the one-file installer of the lab server for a machine on the internet.
//   node harness/pack_lab.cjs [--pages DIR ...] [--out FILE]      DIR: a folder of built pages (f/<id>/...), default: reference
// Inside: the kit, the site logic, the server and the pages. Never inside: the catalog, the checks (private/), the gates.
const fs = require('node:fs'), path = require('node:path'), os = require('node:os'), crypto = require('node:crypto'), {execFileSync} = require('node:child_process');
const ROOT = path.join(__dirname, '..');
function pack(o) {
  o = o || {}; const stage = fs.mkdtempSync(path.join(os.tmpdir(), 'labpack-')), cp = (from, to) => { fs.mkdirSync(path.dirname(path.join(stage, to)), {recursive: true}); fs.cpSync(from, path.join(stage, to), {recursive: true}); };
  for (const f of ['kit/lab-kit.js', 'kit/lab-lib.js', 'catalog/vocab.json', 'harness/server.cjs', 'harness/serve.cjs']) cp(path.join(ROOT, f), f);
  for (const f of fs.readdirSync(path.join(ROOT, 'sites'))) if (f.endsWith('.site.js')) cp(path.join(ROOT, 'sites', f), 'sites/' + f);
  const pages = [];
  for (const dir of (o.pages && o.pages.length ? o.pages : [path.join(ROOT, 'reference')]).map(d => path.resolve(d))) {
    for (const id of fs.readdirSync(path.join(dir, 'f'))) { if (!fs.existsSync(path.join(dir, 'f', id, 'index.html'))) continue; cp(path.join(dir, 'f', id), 'pages/f/' + id); pages.push(id); }
    if (fs.existsSync(path.join(dir, 'assets'))) cp(path.join(dir, 'assets'), 'pages/assets');
    fs.rmSync(path.join(stage, 'pages', 'assets', 'aistudio'), {recursive: true, force: true});   // what a page author was handed (the brief, the specs) is not a page
  }
  for (const id of pages) fs.rmSync(path.join(stage, 'pages', 'f', id, 'fixture.json'), {force: true});   // a page's manifest (its human paths) stays on the private side
  const tgz = execFileSync('tar', ['czf', '-', '-C', stage, '.'], {maxBuffer: 256e6});
  const head = fs.readFileSync(path.join(__dirname, 'install-lab.sh.in'), 'utf8').replace('__BUILT__', new Date().toISOString().slice(0, 10)).replace('__PAGES__', pages.sort().join(', '));
  const out = o.out || path.join(ROOT, 'dist', 'install-procurator-lab.sh'); fs.mkdirSync(path.dirname(out), {recursive: true});
  fs.writeFileSync(out, head + tgz.toString('base64').replace(/(.{76})/g, '$1\n') + '\n', {mode: 0o755}); fs.rmSync(stage, {recursive: true, force: true});
  return {out, pages, bytes: fs.statSync(out).size, sha256: crypto.createHash('sha256').update(fs.readFileSync(out)).digest('hex')};
}
if (require.main === module) {
  const a = process.argv.slice(2), pages = [], outI = a.indexOf('--out'); a.forEach((x, i) => { if (x === '--pages') pages.push(a[i + 1]); });
  const r = pack({pages, out: outI >= 0 ? a[outI + 1] : undefined}); console.log('wrote ' + r.out + '\n   pages: ' + r.pages.join(', ') + '\n   ' + r.bytes + ' bytes, sha256 ' + r.sha256);
}
module.exports = {pack};
