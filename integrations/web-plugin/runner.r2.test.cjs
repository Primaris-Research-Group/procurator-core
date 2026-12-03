// 0.45.0 (web 0.53.1, Phase 6 release 2): key steps, drop zones, editable search boxes, whole-word credential names, and the
// page-tool call that takes the Tool object. Needs Chrome:
//   PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.r2.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const R=require('./runner.cjs');

const SITE='https://shop.example-lab.org';
const PAGES={
  '/':`<title>Shop</title><h1>Wine shop</h1>
    <form action="/search" method="get"><input type="search" name="q" aria-label="Search wines"></form>
    <div id="search2" contenteditable="true" role="searchbox" aria-label="Quick find"></div>
    <label>Business name <input name="businessName"></label>
    <label>SSN <input name="ssn"></label>
    <label><input type="radio" name="plan" value="once"> One-time purchase</label>
    <div role="dialog" aria-modal="true" id="promo" style="position:fixed;inset:0;background:#fff"><p>Join our newsletter</p><button>No thanks</button></div>
    <script>document.addEventListener('keydown',e=>{if(e.key==='Escape')document.getElementById('promo').remove();});</script>`,
  '/search':`<title>Results</title><h1>Results</h1><p>12 wines</p>`,
  '/docs':`<title>Documents</title><h1>Upload documents</h1>
    <section><h2>Proof of income</h2><div class="zone" id="z1">Drag a file here</div></section>
    <section><h2>Proof of address</h2><div class="zone" id="z2">Drag a file here</div></section>
    <p id="got">none</p>
    <script>for(const z of document.querySelectorAll('.zone')){z.addEventListener('dragover',e=>e.preventDefault());
      z.addEventListener('drop',e=>{e.preventDefault();document.getElementById('got').textContent=z.id+':'+e.dataTransfer.files[0].name;});}</script>`,
  '/tools':`<title>Tools</title><h1>Store tools</h1><p id="out">-</p>
    <script>
      class Tool{constructor(n){this.name=n;this.description='Find a product';}}
      const tools=[new Tool('search_catalog')];
      const mc={getTools:async()=>tools,executeTool:async(tool,input)=>{if(!(tool instanceof Tool))throw new TypeError("Failed to execute 'executeTool' on 'ModelContext': parameter 1 is not of type 'Tool'.");
        return {found:3,query:(input&&input.query)||null};}};
      Object.defineProperty(navigator,'modelContext',{value:mc});
    </script>`,
};
async function lab(t,start='/'){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext();
  await context.route(SITE+'/**',route=>{const u=new URL(route.request().url());route.fulfill({contentType:'text/html',body:PAGES[u.pathname]||'<title>404</title>'});});
  const page=await context.newPage();await page.goto(SITE+start);
  const base={connectUrl:'unused',origin:SITE,site_domain:'example-lab.org',url:SITE+start};
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const act=async(steps,more={})=>{const before=await R.snapshot(page);return R.run({...base,url:page.url(),operation:'act',expected:R.digest(before),steps,...more},()=>{},connect);};
  return {context,page,act,connect,base};
}
const ctl=async(page,label)=>{const s=await R.snapshot(page);const c=s.controls.find(x=>x.label===label);assert(c,label+' listed: '+s.controls.map(x=>x.label).join(' | '));return c;};

test('Escape closes a pop-up; the list of keys is fixed',async t=>{
  const {page,act}=await lab(t);
  assert.equal((await act([{kind:'key',key:'Escape'}])).ok,true);
  assert.equal(await page.locator('#promo').count(),0,'the pop-up is gone');
  const bad=await act([{kind:'key',key:'a'}]);assert.equal(bad.ok,false);
  assert.ok(R.KEYS.has('Enter')&&!R.KEYS.has('Control+A'));
});
test('Enter in a search box runs the search',async t=>{
  const {page,act}=await lab(t);await page.locator('#promo').evaluate(e=>e.remove());
  const box=await ctl(page,'Search wines');await page.locator('input[name=q]').fill('rioja');
  const r=await act([{kind:'key',key:'Enter',control:box}]);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.match(page.url(),/\/search\?q=rioja$/);
});
test('Enter in a protected field is refused by the driver too',async t=>{
  const {page,act}=await lab(t);await page.locator('#promo').evaluate(e=>e.remove());
  const ssn=await ctl(page,'SSN');assert.equal(ssn.value,'[manual entry only]');
  const r=await act([{kind:'key',key:'Enter',control:ssn}]);assert.equal(r.ok,false);
});
test('an editable search region is listed and can be typed into',async t=>{
  const {page,act}=await lab(t);await page.locator('#promo').evaluate(e=>e.remove());
  const box=await ctl(page,'Quick find');assert.equal(box.editable,true);
  const r=await act([{kind:'fill',control:box,value:'pinot noir'}]);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal((await page.locator('#search2').innerText()).trim(),'pinot noir');
});
test('credential names are whole words: businessName and a one-time purchase are ordinary fields',async t=>{
  const {page}=await lab(t);await page.locator('#promo').evaluate(e=>e.remove());
  assert.notEqual((await ctl(page,'Business name')).value,'[manual entry only]');
  assert.notEqual((await ctl(page,'One-time purchase')).value,'[manual entry only]');
  assert.equal((await ctl(page,'SSN')).value,'[manual entry only]');
});
test('drop zones are listed by what they are for, and take a dropped file',async t=>{
  const {page,act}=await lab(t,'/docs');
  const s=await R.snapshot(page);const zones=s.controls.filter(c=>c.drop_zone);
  assert.deepEqual(zones.map(z=>z.label),['Proof of income: Drag a file here','Proof of address: Drag a file here']);
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'inbox-'));process.env.PROCURATOR_INBOX_PREFIX=dir+path.sep;t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const fp=path.join(dir,'up-1.bin');fs.writeFileSync(fp,'%PDF-1.4 lab');
  const r=await act([{kind:'upload',control:zones[1],file_path:fp,file:{name:'lease.pdf',mime:'application/pdf'}}]);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(await page.locator('#got').innerText(),'z2:lease.pdf');
});
test('the page tool is called with the Tool object the page listed',async t=>{
  const {page}=await lab(t,'/tools');
  const r=await R.callPageTool(page,'search_catalog',{query:'rioja'});
  assert.equal(r.ok,true,JSON.stringify(r));assert.deepEqual(JSON.parse(r.result),{found:3,query:'rioja'});
  assert.equal((await R.callPageTool(page,'nope',{})).ok,false);
});
