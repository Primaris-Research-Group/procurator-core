// 0.45.4 (web 0.54.1, release 3b "open the sections the task names"): a page read names its closed sections (expanded:false): a closed
// <details> summary and a button with aria-expanded="false". A dropdown is not a section. Opening one is an ordinary click.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.sections.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {snapshot}=require('./runner.cjs');
const PAGE=`<title>Guide</title><h1>Visitor guide</h1>
<details><summary>Parking and transport</summary><p>Lot B is free after 6 pm.</p></details>
<details open><summary>Opening hours</summary><p>Daily 9 to 5.</p></details>
<button aria-expanded="false" aria-controls="acc">Accessibility services</button><div id="acc" hidden>Wheelchairs at the front desk.</div>
<button aria-expanded="false" aria-haspopup="menu">Language</button>
<input role="combobox" aria-expanded="false" aria-label="Search the guide">`;
test('closed sections are named; open ones, menus and dropdowns are not',async t=>{
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const page=await (await browser.newContext()).newPage();await page.setContent(PAGE);
  const snap=await snapshot(page);
  const closed=snap.controls.filter(c=>c.expanded===false&&!c.combobox).map(c=>c.label);
  assert.deepEqual(closed,['Parking and transport','Accessibility services']);
  assert.ok(snap.controls.some(c=>c.label==='Opening hours'&&c.expanded!==false));
});
