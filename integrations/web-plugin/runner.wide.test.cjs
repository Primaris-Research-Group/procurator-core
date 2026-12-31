// 0.52.0 (web 0.59.24, Dec 30): the wide read. A server that asks with proto 42 gets every control of a long page (up to 400), the classic
// list first and unchanged; an older server gets exactly what it got. In the exact-page check the classic list counts whole and, of
// the others, only the fields.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.wide.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,digest}=require('./runner.cjs');

const SITE='https://list.example-lab.test';
const rows=n=>`<meta charset="utf-8"><title>List</title><h1>Items</h1><main>${Array.from({length:n},(_,k)=>k+1).map(i=>`<section id="r${i}"><h3>Item ${i}</h3><input aria-label="Note for item ${i}" value="note ${i}"><button type="button" data-i="${i}">Archive item ${i}</button><a href="/item/${i}">Open item ${i}</a></section>`).join('')}</main>
<script>window.hit=[];document.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>hit.push(+b.dataset.i)));</script>`;
async function lab(t,body){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}});
  await context.route(SITE+'/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:new URL(r.request().url()).pathname==='/frame'?'<button>Inside the frame</button><input aria-label="Frame box">':body}));
  const page=await context.newPage();await page.goto(SITE+'/list');
  const connect=async()=>({contexts:()=>[context],close:async()=>{}}),base={connectUrl:'unused',origin:SITE,site_domain:'example-lab.test',url:SITE+'/list',relaxed:true};
  const read=async(proto,more={})=>(await run({...base,operation:'snapshot',proto,...more},()=>{},connect)).snapshot;
  const act=(proto,s,control,more={})=>run({...base,operation:'act',proto,expected:digest(s),expected_mode:'full',steps:[{kind:'click',control}],...more},()=>{},connect);
  return {page,read,act};
}
const refs=s=>s.controls.map(c=>c.ref);

test('an older server gets the classic 120; proto 42 gets them first, unchanged, and then the rest of the page',async t=>{
  const {read}=await lab(t,rows(80));
  const old=await read(41),wide=await read(42);
  assert.equal(old.controls.length,120);assert.equal(old.listed,undefined);assert.equal(old.controls_truncated,true);
  assert.equal(wide.total_control_count,240);assert.equal(wide.controls.length,240);assert.equal(wide.listed,120);
  assert.equal(wide.controls_truncated,false);assert.equal(wide.navigation_truncated,false);
  assert.deepEqual(refs(wide).slice(0,120),refs(old),'the classic list is the same list');
  assert.equal(new Set(refs(wide)).size,240);assert.ok(wide.controls.some(c=>c.label==='Archive item 80'));
  assert.equal(wide.driver,'0.53.0');   // the wide read came with 0.52.0
});
test('a page that fits the classic list is the same list, and says so',async t=>{
  const {read}=await lab(t,rows(20));
  const old=await read(41),wide=await read(42);
  assert.deepEqual(refs(wide),refs(old));assert.equal(wide.listed,60);assert.equal(wide.controls_truncated,false);
});
test('more than 400 controls: 400 are sent and the read says that it is cut',async t=>{
  const {read}=await lab(t,rows(200));
  const wide=await read(42);
  assert.equal(wide.controls.length,400);assert.equal(wide.listed,120);assert.equal(wide.total_control_count,600);
  assert.ok(wide.controls_truncated||wide.navigation_truncated);
  assert.ok(Buffer.byteLength(JSON.stringify(wide))<300000);
});
test('a control past the classic list is pressed with no search, and only that one',async t=>{
  const {page,read,act}=await lab(t,rows(80));
  const s=await read(42),far=s.controls.find(c=>c.label==='Archive item 77');
  assert.ok(s.controls.indexOf(far)>=120);
  const r=await act(42,s,far);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(await page.evaluate(()=>window.hit),[77]);
});
test('the exact-page check: a link that changes far down does not count; a box changed far down does; anything in the classic list does',async t=>{
  const {page,read,act}=await lab(t,rows(130));   // 130 boxes: the classic list holds 120 of them
  const s=await read(42),first=s.controls.find(c=>c.label==='Archive item 1'),was=digest(s);
  const farBox=s.controls.slice(s.listed).find(c=>c.tag==='input');assert.ok(farBox,'a field beyond the classic list');
  // (the page's text and its count of controls are part of the check, as they always were: a link that appears changes both)
  const farLink=s.controls.slice(s.listed).find(c=>c.tag==='a');
  await page.evaluate(label=>{[...document.querySelectorAll('a')].find(a=>a.textContent===label).href='/item/moved';},farLink.label);
  assert.equal(digest(await read(42)),was,'where a link far down leads is not what was approved');
  assert.equal((await act(42,s,first)).ok,true);
  await page.evaluate(label=>{document.querySelector(`input[aria-label="${label}"]`).value='changed since the card';},farBox.label);
  assert.notEqual(digest(await read(42)),was);
  const r=await act(42,s,first);assert.equal(r.ok,false);assert.equal(r.kind,'stale');assert.deepEqual(await page.evaluate(()=>window.hit),[1]);
  const {page:p2,read:read2}=await lab(t,rows(130)),s2=await read2(42);
  await p2.evaluate(()=>{document.querySelector('#r1 input').value='changed in the classic list';});
  assert.notEqual(digest(await read2(42)),digest(s2));
});
test('a frame of the page joins the classic list as before; the rest of the page follows',async t=>{
  const {read}=await lab(t,rows(80)+'<iframe src="/frame" style="width:300px;height:80px"></iframe>');
  const old=await read(41),wide=await read(42);
  assert.ok(old.controls.some(c=>c.label==='Inside the frame'));
  assert.deepEqual(refs(wide).slice(0,wide.listed),refs(old));
  assert.equal(wide.controls.length,242);assert.equal(new Set(refs(wide)).size,242);
});
