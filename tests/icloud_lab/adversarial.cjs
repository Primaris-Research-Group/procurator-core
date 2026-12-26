'use strict';
// iCloud assets, more attempts to break the browser flows of ui.cjs. Run by integrations/web/test_con_icloud_adversarial.py, which reads the
// one line of JSON printed here:  node adversarial.cjs six|long
// Every request is answered in this file, in a sandboxed browser. Synthetic pages only: no iCloud, no account, no real address.
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');
const {find, confirm} = require('./ui.cjs');
const PAGE = 'https://assets.invalid/', KINDS = ['drive', 'photos', 'notes', 'reminders', 'contacts', 'devices'];

/* The page: rows, each with a detail of its own, one button and a receipt for what is open when it is pressed. */
function app(o) {
  window.pressed = [];
  const out = document.querySelector('output'), main = document.querySelector('main');
  document.querySelector('input').oninput = e => {
    window.query = e.target.value;
    main.replaceChildren(...Object.keys(o.rows).map(id => {
      const r = document.createElement('div');
      r.setAttribute('role', 'row'); r.dataset.id = id; r.textContent = 'viaje';
      r.onclick = () => { out.dataset.id = id; delete out.dataset.receipt; out.textContent = o.rows[id]; };
      return r;
    }));
  };
  document.querySelector('button').onclick = () => { window.pressed.push([out.dataset.id, out.textContent.slice(-20)]); out.dataset.receipt = 'done'; };
}

async function open(browser, kind, rows, stray) {
  const context = await browser.newContext({serviceWorkers: 'block'});
  const body = '<!doctype html><body data-app="' + kind + '" data-state="ready"><input type=search><main></main><output></output><button>Confirm</button><script>('
    + app + ')(' + JSON.stringify({rows}).replace(/</g, '\\u003c') + ')</script>';
  await context.route('**/*', r => {
    if (r.request().url() === PAGE) return r.fulfill({contentType: 'text/html; charset=utf-8', body});
    stray.push(r.request().url()); return r.abort();
  });
  const page = await context.newPage();
  await page.goto(PAGE);
  return page;
}

const CASES = {
  // Ids that begin or end alike, or differ in case only, and words with quotes and brackets in the query and the details.
  async six(browser, stray) {
    const query = '"] viaje <b> \' \\ 🛒';
    return Promise.all(KINDS.map(async kind => {
      const rows = {'item-1': 'one', 'item-10': 'ten', 'ITEM-1': 'upper', 'xitem-1': 'x'};
      const page = await open(browser, kind, rows, stray), job = {kind, id: 'item-1', query};
      const found = await find(page, job), asked = [];
      const end = await confirm(page, job, async a => { asked.push(a.id + ':' + a.text); return true; });
      return {kind, found, end: end.status, asked, typed: await page.evaluate(() => window.query) === query, pressed: await page.evaluate(() => window.pressed)};
    }));
  },
  // A detail longer than what is handed to the owner: its end changes while the owner decides.
  async long(browser, stray) {
    const start = 'made up '.repeat(560), page = await open(browser, 'notes', {'long-1': start + 'KEEP'}, stray), job = {kind: 'notes', id: 'long-1', query: 'viaje'};
    const found = await find(page, job);
    let shown = '';
    const end = await confirm(page, job, async a => {
      shown = a.text;
      await page.evaluate(t => { document.querySelector('output').textContent = t; }, start + 'REPLACED');
      return true;
    });
    return {found: found.status, end: end.status, shownEnd: shown.endsWith('KEEP'), pressed: await page.evaluate(() => window.pressed)};
  }
};

(async () => {
  const browser = await chromium.launch({headless: true, chromiumSandbox: true, executablePath: process.env.PROCURATOR_TEST_CHROME || undefined}), stray = [];
  try { process.stdout.write(JSON.stringify({result: await CASES[process.argv[2]](browser, stray), stray}) + '\n'); } finally { await browser.close(); }
})().catch(e => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
