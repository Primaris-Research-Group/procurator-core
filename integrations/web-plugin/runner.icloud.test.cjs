'use strict';
// web 0.59.20 (Dec 27, 2026): icloud.com in the owner's own browser. The page here is made up (names, notes and files too), in the shape
// Apple's web apps have: the app sits in a frame of the same website, buttons are icons with or without a name, the note is an editable
// region, the reminders have tick boxes, and the list of notes answers a click with a listener. A real Chrome reads it with the real
// driver; then the broker's rules (icloud_web.py) say of every control whether it reads or is the owner's card.
const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http'), path = require('node:path'), crypto = require('node:crypto');
const {spawnSync} = require('node:child_process');
const {chromePath} = require('./driver-test-env.cjs');
const pw = require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {run} = require('./runner.cjs');

const ICON = '<svg width="16" height="16"></svg>';
const OUTER = '<!doctype html><title>Notes - Apple iCloud</title><header><a href="/">iCloud</a><button aria-label="Help">' + ICON + '</button></header><iframe src="/applications/notes" width="1000" height="600"></iframe>';
const APP = `<!doctype html><style>div,button{min-height:22px;min-width:22px}</style>
<div role="toolbar"><button aria-label="New Note">${ICON}</button><button aria-label="Delete">${ICON}</button><button aria-label="Share note">${ICON}</button><button>${ICON}</button><button aria-label="Download selected item">${ICON}</button><input type="search" placeholder="Search all notes"></div>
<div role="tree"><div role="treeitem" tabindex="0">All iCloud</div><div role="treeitem" tabindex="0">Recently Deleted</div></div>
<div><div class="n">Lease questions for the landlord</div><div class="n">Move out checklist and the rest of the plan</div></div>
<div role="list"><div role="listitem"><span role="checkbox" aria-checked="false" tabindex="0" aria-label="Buy milk"></span> Buy milk</div></div>
<div role="grid"><div role="row" tabindex="0" aria-label="Rental agreement.pdf, 2 MB"><span>Rental agreement.pdf</span></div></div>
<div id="note" contenteditable="true" role="textbox" aria-label="Note body">Nothing open</div>
<script>for(const r of document.querySelectorAll('.n'))r.addEventListener('click',()=>{document.getElementById('note').textContent='OPENED: '+r.textContent})</script>`;
const JUDGE = `import json,sys
sys.path.insert(0,sys.argv[1])
import icloud_web as I,task_policy as TP
out={}
for c in json.load(sys.stdin):
    k='fill' if TP.text_entry(c) else 'click'
    out[c.get('label') or '']=I.judge({'kind':k,'control':c},'https://www.icloud.com/notes',TP.search_field)
print(json.dumps(out))`;
const judge = controls => {
  const r = spawnSync('python3', ['-c', JUDGE, path.join(__dirname, '../web')], {input: JSON.stringify(controls), encoding: 'utf8'});
  assert.equal(r.status, 0, r.stderr); return JSON.parse(r.stdout);
};

test('a made-up iCloud page: what reads runs, what changes is a card, and a note opens', {timeout: 60000}, async t => {
  const exe = chromePath();
  if (!exe || typeof pw.chromium?.launch !== 'function') return t.skip('no Chrome or no real driver library on this machine');
  const server = http.createServer((q, a) => { a.writeHead(200, {'content-type': 'text/html; charset=utf-8'}); a.end(q.url.startsWith('/applications') ? APP : OUTER); });
  await new Promise(r => server.listen(0, '127.0.0.1', r)); t.after(() => server.close());
  let browser; try { browser = await pw.chromium.launch({executablePath: exe, headless: true}); } catch (e) { return t.skip('Chrome did not start here: ' + String(e.message).split('\n')[0].slice(0, 120)); }
  t.after(() => browser.close());
  const context = await browser.newContext({viewport: {width: 1280, height: 800}}), page = await context.newPage();
  await page.goto('http://127.0.0.1:' + server.address().port + '/notes');
  const S = 'http://127.0.0.1:' + server.address().port;
  const call = o => run({connectUrl: 'unused', url: S + '/notes', origin: S, site_domain: '*', ...o}, () => {}, async () => ({contexts: () => [context], close: async () => {}}));
  const read = async o => { const r = await call({operation: 'snapshot', ...o}); assert.equal(r.ok, true, JSON.stringify(r).slice(0, 300)); return r.snapshot; };

  const s = await read(); const says = judge(s.controls);
  for (const label of ['iCloud', 'Help', 'Download selected item', 'Search all notes', 'All iCloud', 'Recently Deleted', 'Rental agreement.pdf, 2 MB']) assert.equal(says[label], null, label + ': ' + says[label]);
  for (const label of ['New Note', 'Delete', 'Share note', '', 'Buy milk', 'Note body']) assert.ok(says[label], 'would run without a card: ' + (label || 'an icon without a name'));
  assert.match(s.text, /Nothing open/);

  const title = 'Move out checklist and the rest of the plan';
  const found = await read({find: title}); const row = found.controls.find(c => c.label === title);
  assert.ok(row, 'the note in the list cannot be pressed: ' + JSON.stringify(found.controls.map(c => c.label)));
  assert.equal(judge([row])[title], null);
  const done = await call({operation: 'act', find: title, steps: [{kind: 'click', control: row}], expected_mode: 'page', expected_page: crypto.createHash('sha256').update(new URL(page.url()).origin + '/notes').digest('hex')});
  assert.equal(done.ok, true, JSON.stringify(done).slice(0, 400));
  assert.match((await read()).text, /OPENED: Move out checklist/);
});
