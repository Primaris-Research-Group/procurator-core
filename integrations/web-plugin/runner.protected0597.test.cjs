// 0.59.7 (Dec 25, a store's purchase history on the PC): "View order details" was refused three times with the note about payment
// forms. The rule that refused it lives in the server (task_policy.sends_protected) and judges what THIS driver lists, so the pages
// are read here with a real Chrome and compared with the reads the server's tests use (web/fixtures/protected0597-reads.json).
// Runs where a Chrome and the real driver library are present; skips, visibly, where they are not.
// To record the reads again after a change to the driver's page read: PROCURATOR_RECORD=1 node --test runner.protected0597.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {snapshot,digest,run}=require('./runner.cjs');
const PAGES=require('./fixtures/protected0597/pages.cjs');
const READS=path.join(__dirname,'..','web','fixtures','protected0597-reads.json');
const KEEP=['ref','tag','type','role','name','id','label','href','form_action','disabled','checked','value','options','selector','group','frame','editable','custom_field','haspopup','combobox'];
const slim=c=>Object.fromEntries(KEEP.filter(k=>c[k]!==undefined&&c[k]!==null).map(k=>[k,k==='href'&&c[k]?c[k].replace(/^about:blank/,'https://shop.example'):c[k]]));

async function read(t){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>browser.close());
  const out={};
  for(const [name,html] of Object.entries(PAGES)){
    const context=await browser.newContext(),page=await context.newPage();
    await page.setContent(html);
    const s=await snapshot(page);
    out[name]={text:s.text,controls:s.controls.map(slim)};
    await context.close();
  }
  return out;
}

test('the pages, as this driver lists them, are the reads the server tests judge',async t=>{
  const got=await read(t);if(!got)return;
  if(process.env.PROCURATOR_RECORD){fs.writeFileSync(READS,JSON.stringify(got,null,1)+'\n');t.diagnostic('recorded '+READS);return;}
  const want=JSON.parse(fs.readFileSync(READS,'utf8'));
  assert.deepEqual(Object.keys(got),Object.keys(want));
  for(const name of Object.keys(want))assert.deepEqual(got[name].controls,want[name].controls,name);
});

test('what the driver marks: words that name a card mark a tile, a link and a box alike',async t=>{
  const got=await read(t);if(!got)return;
  const marked=name=>got[name].controls.filter(c=>c.value==='[manual entry only]').map(c=>c.tag+':'+c.label.slice(0,24));
  assert.deepEqual(marked('plain'),['a:Shop Credit Card']);
  assert.deepEqual(marked('promo_tabindex'),['div:Earn rewards on this pur','a:Shop Credit Card'],'the tile is listed (tabindex) and marked like a card box; the server decides it is not one');
  assert.deepEqual(marked('lookup_box'),['input:Credit card number','a:Shop Credit Card']);
  // every control carries its place in the page, which the server uses to tell a button in the box from one elsewhere
  for(const name of Object.keys(got))for(const c of got[name].controls)assert.match(c.selector,/^html:nth-of-type\(1\) > body:nth-of-type\(1\) > /,name+' '+c.label);
});

test('the press itself: the second order\'s "View order details" opens that order and no other, beside the tile and beside the card box',async t=>{
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return;}
  t.after(()=>browser.close());
  for(const name of ['promo_tabindex','lookup_box']){
    const context=await browser.newContext(),page=await context.newPage();
    await page.setContent(PAGES[name]);
    const s=await snapshot(page);
    const control=s.controls.filter(c=>c.label==='View order details')[1];
    const connect=async()=>({contexts:()=>[context],close:async()=>{}});
    const r=await run({connectUrl:'unused',practice:true,operation:'act',steps:[{kind:'click',control}],expected:digest(s)},()=>{},connect);
    assert.equal(r.ok,true,name+' '+JSON.stringify(r).slice(0,300));
    assert.equal(await page.evaluate(()=>document.getElementById('log').textContent),'details 100 2 0002 030224;',name);
    await context.close();
  }
});
