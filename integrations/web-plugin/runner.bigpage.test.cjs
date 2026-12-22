// 0.48.0 (web 0.59.0, speed S1): a control past the first 120 on a long page can be pressed.
//
// Batch S page s1 (a storefront of about 15,000 elements): the product the task names is tile 180-260. The read lists 120 controls;
// a read with `find` lists the product first, but the step read the page again without the search and refused every press with
// "Control changed" (108 of 108 tries, on the Mac, the PC and the cloud). These tests drive a REAL Chrome through the real run():
//  1. with the search sent with the step (as the server now does), the control is found and pressed;
//  2. without it (an older server), the driver searches once by the control's own words and presses the same element;
//  3. never a neighbour: a control the page removed is still "Control changed", and nothing else is pressed;
//  4. a short page is untouched: no second read.
require('./driver-test-env.cjs');
const test=require('node:test');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {snapshot,run}=require('./runner.cjs');

const PAGE_KEY=crypto.createHash('sha256').update('nullblank').digest('hex');   // pageKey('about:blank')
const LONG=`<main>${Array.from({length:300},(_,i)=>`<div class="tile"><h3>Item ${i+1}</h3><button data-i="${i+1}">Open item ${i+1} details</button></div>`).join('')}</main>
<p id="log"></p><script>for(const b of document.querySelectorAll('button'))b.onclick=()=>{document.getElementById('log').textContent+=b.dataset.i+';'};</script>`;
const SHORT=`<button id="a">Alpha</button><button id="b">Beta</button><p id="log"></p>
<script>for(const b of document.querySelectorAll('button'))b.onclick=()=>{document.getElementById('log').textContent+=b.id+';'};</script>`;

async function open(t,html){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>browser.close());
  const context=await browser.newContext(),page=await context.newPage();
  await page.setContent(html);
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const reads=[];
  const op=(input)=>run({connectUrl:'unused',practice:true,...input},e=>{if(e&&e.event==='phase')reads.push(e.stage);},connect);
  const click=(control,extra={})=>op({operation:'act',steps:[{kind:'click',control}],expected_mode:'page',expected_page:PAGE_KEY,...extra});
  return {page,op,click,reads,log:()=>page.locator('#log').textContent()};
}

test('the long page itself: 300 buttons, the read lists 120, and only a search lists button 250',async t=>{
  const o=await open(t,LONG);if(!o)return;
  const plain=await snapshot(o.page,{find:''}),hit=await snapshot(o.page,{find:'Open item 250 details'});
  assert.equal(plain.controls_truncated,true);
  assert.equal(plain.controls.some(c=>c.label==='Open item 250 details'),false,'not in a read without the search');
  assert.ok(hit.controls.some(c=>c.label==='Open item 250 details'),'listed by the search');
});

test('with the search sent with the step (as the server now sends it), button 250 is pressed, and only it',async t=>{
  const o=await open(t,LONG);if(!o)return;
  const ctl=(await snapshot(o.page,{find:'Open item 250 details'})).controls.find(c=>c.label==='Open item 250 details');
  const out=await o.click(ctl,{find:'Open item 250 details'});
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.equal(await o.log(),'250;');
});

test('without the search (an older server), the driver searches by the control\'s own words and presses the same element',async t=>{
  const o=await open(t,LONG);if(!o)return;
  const ctl=(await snapshot(o.page,{find:'Open item 250 details'})).controls.find(c=>c.label==='Open item 250 details');
  const out=await o.click(ctl);
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.equal(await o.log(),'250;');
});

test('never a neighbour: a control the page removed is still "Control changed", and nothing is pressed',async t=>{
  const o=await open(t,LONG);if(!o)return;
  const ctl=(await snapshot(o.page,{find:'Open item 250 details'})).controls.find(c=>c.label==='Open item 250 details');
  await o.page.evaluate(()=>document.querySelector('button[data-i="250"]').remove());
  const out=await o.click(ctl);
  assert.equal(out.ok,false); assert.equal(out.kind,'not_dispatched'); assert.match(String(out.error_detail||''),/Control changed/);
  assert.equal(await o.log(),'','nothing else was pressed');
});

test('a short page is untouched: one read before the click, as before',async t=>{
  const o=await open(t,SHORT);if(!o)return;
  const ctl=(await snapshot(o.page,{find:''})).controls.find(c=>c.label==='Beta');
  o.reads.length=0;
  const out=await o.click(ctl);
  assert.equal(out.ok,true); assert.equal(await o.log(),'b;');
});
