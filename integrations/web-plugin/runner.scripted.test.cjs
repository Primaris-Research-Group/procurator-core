// 0.49.0 (web 0.59.6; Dec 24, a job list on the PC: "the site doesn't expose the job title as a normal link").
//
// A page can answer a click on any element: a row with a listener, a card whose LIST holds the listener, a span with
// role="link". None of them was in the page read, so there was no ref to press. These tests drive a REAL Chrome through the
// real run(), like runner.identity.test.cjs, and skip, visibly, where no Chrome or no driver library is present.
//
// What they pin down:
//  1. what is listed as scripted (a role this list never had, an onclick attribute, the outermost element with the hand
//     cursor) and what never is (anything inside a real control, a region, an element with no name);
//  2. a text that is asked for (find) gets a ref when nothing else names it, exact matches only, each with its row;
//  3. a scripted element is pressed once, on its own words, never on a real control inside it, never when covered;
//  4. a focus wrapper (tabindex="-1") is neither a control nor the label of what is under the pointer;
//  5. the owner's switch gives the read of driver 0.48.1 back.
const test=require('node:test');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {run,SAFE_POINT}=require('./runner.cjs');

const PAGE_KEY=crypto.createHash('sha256').update('nullblank').digest('hex');   // pageKey('about:blank')
async function open(t,html){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}}),page=await context.newPage();
  await page.setContent(html);
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const call=o=>run({connectUrl:'unused',practice:true,...o},()=>{},connect);
  const read=async(o={})=>{const r=await call({operation:'snapshot',...o});assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));return r.snapshot;};
  const click=(control,o={})=>call({operation:'act',steps:[{kind:'click',control}],expected_mode:'page',expected_page:PAGE_KEY,...o});
  const log=()=>page.evaluate(()=>document.getElementById('log').textContent);
  return {page,call,read,click,log};
}
const by=(s,label)=>s.controls.find(c=>c.label===label);
const LOG='<p id="log"></p><script>const hit=x=>{document.getElementById("log").textContent+=x+";"}</script>';

const LISTED=LOG+`<style>.ptr{cursor:pointer}</style>
<div id="row" class="ptr">Plain row</div><script>document.getElementById('row').addEventListener('click',()=>hit('row'))</script>
<span role="link" id="rl">Role link</span><script>document.getElementById('rl').addEventListener('click',()=>hit('rl'))</script>
<span onclick="hit('inline')">Inline handler</span>
<div role="tab">Applied tab</div><div role="switch" aria-checked="false" aria-label="Email alerts" style="width:40px;height:20px"></div>
<button class="ptr"><span class="ptr">Inside a button</span></button>
<a href="/x" class="ptr"><b>Inside a link</b></a>
<div class="ptr" style="width:20px;height:20px;background:#333"></div>
<div class="ptr" id="region">${'A long region of the page that happens to carry the hand cursor. '.repeat(8)}</div>
<div>Plain text nobody listens to</div>`;

test('a row with a listener, a role and an onclick are listed as scripted; a real control and its inside are not',async t=>{
  const o=await open(t,LISTED);if(!o)return;
  const s=await o.read();
  for(const label of ['Plain row','Role link','Inline handler','Applied tab','Email alerts']){
    const c=by(s,label);assert.ok(c,'listed: '+label);assert.equal(c.scripted,true,label);assert.ok(c.stable_id,label);}
  assert.equal(by(s,'Role link').role,'link');assert.equal(by(s,'Plain row').tag,'div');
  assert.equal(by(s,'Inside a button').tag,'button');assert.equal(by(s,'Inside a button').scripted,undefined,'the button itself, once, not scripted');
  assert.equal(s.controls.filter(c=>c.label==='Inside a button').length,1);
  assert.equal(by(s,'Inside a link').tag,'a');assert.equal(s.controls.filter(c=>c.label==='Inside a link').length,1);
  assert.ok(!s.controls.some(c=>c.scripted&&!c.label),'an element with no name is never listed');
  assert.ok(!s.controls.some(c=>/A long region/.test(c.label)),'a region with the hand cursor is not a control');
  assert.ok(!by(s,'Plain text nobody listens to'),'plain text is not listed without being asked for');
});

test('a scripted element is pressed by its ref, once',async t=>{
  const o=await open(t,LISTED);if(!o)return;
  const s=await o.read();
  for(const [label,want] of [['Plain row','row;'],['Role link','row;rl;'],['Inline handler','row;rl;inline;']]){
    const r=await o.click(by(await o.read(),label));assert.equal(r.ok,true,label+' '+JSON.stringify(r).slice(0,200));assert.equal(await o.log(),want);}
  assert.ok(s);
});

// React and its kind: ONE listener on the list. The rows carry no attribute, no role, no cursor.
const JOBS=LOG+`<h1>Applied jobs</h1><p>Open <strong>Primary Care Physician</strong> and read it.</p>
<ul id="jobs" style="list-style:none">
 <li data-job="O02"><div class="t">Outpatient Primary Care Physician</div><span>Selected · applied Dec 18</span></li>
 <li data-job="P01"><div class="t">Primary Care Physician</div><span>Interview pending · applied Dec 17</span></li></ul>
<script>document.getElementById('jobs').addEventListener('click',e=>{const r=e.target.closest('[data-job]');if(r)hit(r.dataset.job)})</script>`;

test('a text that is asked for gets a ref: exact matches only, each with its row',async t=>{
  const o=await open(t,JOBS);if(!o)return;
  const plain=await o.read();
  assert.ok(!plain.controls.some(c=>/Primary Care/.test(c.label)),'no cursor, no role, no attribute: nothing to list without being asked');
  const s=await o.read({find:'Primary Care Physician'});
  const hits=s.controls.filter(c=>c.text_target);
  assert.deepEqual(hits.map(c=>c.label),['Primary Care Physician','Primary Care Physician'],'the heading\'s words and the row\'s; never the longer title');
  assert.ok(hits.every(c=>c.scripted===true));
  const mine=hits.filter(c=>/Interview pending/.test(c.near||''));
  assert.equal(mine.length,1,'the row tells them apart: '+JSON.stringify(hits.map(c=>c.near)));
  const r=await o.click(mine[0],{find:'Primary Care Physician'});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.log(),'P01;','the requested job, once, and not the other one');
});

test('a text target is still found when the step carries no search (the driver asks for its words itself)',async t=>{
  const o=await open(t,JOBS);if(!o)return;
  const s=await o.read({find:'Outpatient Primary Care Physician'});
  const c=s.controls.find(x=>x.text_target&&x.label==='Outpatient Primary Care Physician');assert.ok(c);
  const r=await o.click(c);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.log(),'O02;');
});

test('the same words under the hand cursor come first and say so',async t=>{
  const o=await open(t,LOG+`<h2>Primary Care Physician</h2><article style="cursor:pointer" id="card"><h3><span>Primary Care Physician</span></h3><div>Waiting for interview</div></article>
<script>document.getElementById('card').addEventListener('click',()=>hit('card'))</script>`);if(!o)return;
  const s=await o.read({find:'Primary Care Physician'});
  const hits=s.controls.filter(c=>c.text_target);
  assert.equal(hits.length,2);assert.equal(hits[0].pointer,true);assert.equal(hits[1].pointer,undefined);
  assert.equal((await o.click(hits[0],{find:'Primary Care Physician'})).ok,true);assert.equal(await o.log(),'card;');
});

// A card answers a click anywhere on it; its middle is a real button.
const CARD=LOG+`<div id="card" style="cursor:pointer;width:420px;border:1px solid #888;text-align:center">
 <div style="text-align:left">Outpatient role card</div>
 <button id="w" style="width:400px;height:90px">Withdraw application</button>
 <div style="text-align:left">Selected</div></div>
<script>document.getElementById('card').addEventListener('click',()=>hit('card'));document.getElementById('w').addEventListener('click',e=>{e.stopPropagation();hit('WITHDRAW')})</script>`;

test('a card is pressed on its own words, never on the real button in its middle',async t=>{
  const o=await open(t,CARD);if(!o)return;
  const s=await o.read();
  const card=s.controls.find(c=>c.scripted);assert.ok(card);
  assert.equal(card.label,'Outpatient role card Selected','its own words, without the button\'s');
  assert.ok(by(s,'Withdraw application'),'the button is its own control');
  const mid=await o.page.evaluate(()=>{const r=document.getElementById('card').getBoundingClientRect();return document.elementFromPoint(r.left+r.width/2,r.top+r.height/2).id;});
  assert.equal(mid,'w','the fixture: the middle of the card IS the button');
  const r=await o.click(card);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.log(),'card;','the card opened; Withdraw was not pressed');
});

test('SAFE_POINT returns no point when a real control or another element covers every part',async t=>{
  const o=await open(t,LOG+`<div id="a" style="cursor:pointer;position:relative;width:300px;height:30px">Covered row<div style="position:absolute;inset:0;background:#fff"></div></div>
<div id="cover" style="position:fixed;left:0;top:0;width:100%;height:100%;display:none;background:rgba(0,0,0,.4)"></div>
<script>document.getElementById('a').addEventListener('click',()=>hit('a'))</script>`);if(!o)return;
  assert.ok(await o.page.evaluate(SAFE_POINT,await o.page.$('#a')),'the layer is inside the row: the row still takes the click');
  const s=await o.read();const c=by(s,'Covered row');assert.ok(c&&c.scripted);
  await o.page.evaluate(()=>{document.getElementById('cover').style.display='block';});
  assert.equal(await o.page.evaluate(SAFE_POINT,await o.page.$('#a')),null,'something else is on top at every point');
  const r=await o.click(c);
  assert.equal(r.ok,false);assert.equal(r.kind,'not_dispatched');assert.equal(r.reason,'control_not_clickable',JSON.stringify(r).slice(0,300));
  assert.equal(await o.log(),'','nothing was pressed, the cover included');
});

// A single-page app's focus wrapper: tabindex="-1", no role, around everything.
const WRAP=LOG+`<div id="app" tabindex="-1"><nav>Sign in · Delete account · Pay now</nav>
 <div id="row" style="cursor:pointer;margin-top:40px">Quiet job row</div><button>Real button</button></div>
<script>document.getElementById('row').addEventListener('click',()=>hit('row'))</script>`;

test('a focus wrapper is not a control, and not the label of what is under the pointer',async t=>{
  const o=await open(t,WRAP);if(!o)return;
  const s=await o.read();
  assert.ok(!s.controls.some(c=>/Sign in/.test(c.label)),'the wrapper is not listed with every word in it: '+JSON.stringify(s.controls.map(c=>c.label)));
  assert.equal(by(s,'Quiet job row').scripted,true);assert.ok(by(s,'Real button'));
  const box=await (await o.page.$('#row')).boundingBox();
  const p=(await o.call({operation:'point',x:Math.round(box.x+20),y:Math.round(box.y+box.height/2)})).element;
  assert.equal(p.label,'Quiet job row','its own words, not the wrapper\'s');assert.equal(p.tag,'div');
  assert.equal(p.w,Math.round(box.width));assert.equal(p.h,Math.round(box.height));
});

test('an element that takes the script\'s focus and has a role is still what is under the pointer',async t=>{
  const o=await open(t,LOG+'<div role="option" tabindex="-1" style="width:200px"><span id="in">Georgia</span></div>');if(!o)return;
  const box=await (await o.page.$('#in')).boundingBox();
  const p=(await o.call({operation:'point',x:Math.round(box.x+5),y:Math.round(box.y+5)})).element;
  assert.equal(p.role,'option');assert.equal(p.label,'Georgia');
});

test('the owner\'s switch: scripted:false reads the page as driver 0.48.1 did',async t=>{
  const o=await open(t,LISTED);if(!o)return;
  const on=await o.read(),off=await o.read({scripted:false});
  assert.ok(on.controls.some(c=>c.scripted));assert.ok(!off.controls.some(c=>c.scripted));
  assert.deepEqual(off.controls.map(c=>c.label),on.controls.filter(c=>!c.scripted).map(c=>c.label),'the real controls, the same, in the same order');
  const jobs=await open(t,JOBS);if(!jobs)return;
  assert.ok(!(await jobs.read({find:'Primary Care Physician',scripted:false})).controls.some(c=>c.text_target));
});

test('forty at most beside what was asked for; what was asked for is among them on a long page',async t=>{
  const rows=Array.from({length:300},(_,i)=>`<div class="r" style="cursor:pointer">Result row ${i+1}</div>`).join('');
  const o=await open(t,LOG+rows+'<script>for(const e of document.querySelectorAll(".r"))e.addEventListener("click",()=>hit(e.textContent))</script>');if(!o)return;
  const s=await o.read();
  assert.equal(s.controls.filter(c=>c.scripted).length,40);
  const f=await o.read({find:'Result row 250'});
  const c=by(f,'Result row 250');assert.ok(c&&c.scripted,'listed when asked for, 250 rows down');
  assert.ok(f.controls.filter(x=>x.scripted).length<=48);
  assert.equal((await o.click(c,{find:'Result row 250'})).ok,true);assert.equal(await o.log(),'Result row 250;');
});
