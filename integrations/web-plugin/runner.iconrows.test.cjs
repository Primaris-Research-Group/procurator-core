// 0.51.1 (web 0.59.23, Dec 30; a rubric editor on the owner's PC). Thirty criteria, each with a bin and a copy icon that have no words.
// The read listed them with no name and no row; the assistant guessed a ref. Now each says its picture and its row, a search by the row's
// words or by "delete" finds it, and a press lands on that row or on nothing.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.iconrows.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot:shot,digest,dialogRule}=require('./runner.cjs');
const snapshot=(page,o={})=>shot(page,{find:'',...o});   // run() keeps its input in this process, so a read says that it has no search

const SITE='https://rubric.example-lab.test';
const BIN='<svg width="16" height="16" class="lucide lucide-trash-2"><path d="M3 6h18"/></svg>',COPY='<svg width="16" height="16" class="lucide lucide-copy"><rect width="9" height="9"/></svg>';
const text=i=>i===10?'Names secondary renal malignancy':'Says fact number '+i;
function html({icon='button',titles=true,ask='',rows=30}={}){
  const btn=(k,i)=>icon==='button'?`<button type="button" data-k="${k}" data-i="${i}">${k==='del'?BIN:COPY}</button>`:`<div style="cursor:pointer;width:20px;height:20px;display:inline-block" data-k="${k}" data-i="${i}">${k==='del'?BIN:COPY}</div>`;
  return `<meta charset="utf-8"><title>Rubric editor</title><h1>Rubric</h1><main>${Array.from({length:rows},(_,n)=>n+1).map(i=>`<section id="c${i}" style="margin:12px;padding:8px;border:1px solid #999">
  <div>${titles?i+'. '+text(i):'Criterion'}</div><textarea aria-label="Text">${text(i)}</textarea><textarea aria-label="Why">Because ${i}</textarea><select aria-label="Weight"><option>1</option></select><span>${btn('copy',i)}${btn('del',i)}</span></section>`).join('')}</main>
  <script>window.gone=[];document.querySelectorAll('[data-k=del]').forEach(b=>b.addEventListener('click',()=>{${ask?`if(!confirm(${JSON.stringify(ask)}))return;`:''}gone.push(+b.dataset.i);document.getElementById('c'+b.dataset.i).remove();}));</script>`;}
async function lab(t,o){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}});
  await context.route(SITE+'/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:html(o)}));
  const page=await context.newPage();await page.goto(SITE+'/edit');
  const connect=async()=>({contexts:()=>[context],close:async()=>{}}),base={connectUrl:'unused',origin:SITE,site_domain:'example-lab.test',url:SITE+'/edit',relaxed:true};
  const press=(s,control,more={})=>run({...base,operation:'act',expected:digest(s),steps:[{kind:'click',control}],...more},()=>{},connect);
  return {page,press,gone:()=>page.evaluate(()=>window.gone)};
}
const bins=s=>s.controls.filter(c=>c.icon==='trash');

test('a bin with no words says its picture and its row; a search by the row or by "delete" finds it; the press removes that row only',async t=>{
  const {page,press,gone}=await lab(t);
  for(const find of ['secondary renal','10.']){
    const hit=bins(await snapshot(page,{find})).filter(c=>/^10\. Names secondary renal/.test(c.near));
    assert.equal(hit.length,1,find);assert.equal(hit[0].label,'');}
  assert.equal(bins(await snapshot(page,{find:'delete'})).length,30);
  const s=await snapshot(page,{find:'secondary renal'}),bin=bins(s).find(c=>/^10\./.test(c.near));
  assert.equal(s.controls_truncated,true);assert.equal(s.total_control_count>120,true);
  const r=await press(s,bin,{find:'secondary renal'});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(await gone(),[10]);
});
test('a row whose words are in its box is told by what the box holds',async t=>{
  const {page}=await lab(t,{titles:false});
  const hit=bins(await snapshot(page,{find:'delete'})).filter(c=>/secondary renal/.test(c.near));
  assert.equal(hit.length,1);assert.match(hit[0].near,/^Criterion.*"Names secondary renal malignancy"$/);
});
test('a bare icon the page presses by script is listed, with its row, and can be pressed',async t=>{
  const {page,press,gone}=await lab(t,{icon:'div'});
  const s=await snapshot(page,{find:'secondary renal'}),bin=bins(s).find(c=>/^10\./.test(c.near));
  assert.ok(bin);assert.equal(bin.scripted,true);
  assert.equal((await press(s,bin,{find:'secondary renal'})).ok,true);assert.deepEqual(await gone(),[10]);
});
test('icons that stand apart from their rows say no row: better nothing than the wrong one',async t=>{
  const {page}=await lab(t);
  await page.setContent('<main><p>First item</p><p>Second item</p><div>'+`<button>${BIN}</button>`.repeat(2)+'</div></main>');
  const b=bins(await snapshot(page));assert.equal(b.length,2);assert.deepEqual(b.map(c=>c.near),[undefined,undefined]);
});
test('a row removed above after the read: the next row, now in its place, is not pressed',async t=>{
  for(const gone_ of [3,10]){
    const {page,press,gone}=await lab(t,{rows:12}),s=await snapshot(page),bin=bins(s).find(c=>/^10\./.test(c.near));
    await page.evaluate(i=>document.getElementById('c'+i).remove(),gone_);
    // the server's re-check sends the page's new fingerprint with the reviewed control (recheck_stale)
    await press(await snapshot(page),bin);
    assert.deepEqual(await gone(),gone_===3?[10]:[],gone_===3?'the reviewed row is still there: that one':'the reviewed row is gone: nothing');}
});
test('a page that built its list again with the same rows is still pressed',async t=>{
  const {page,press}=await lab(t,{rows:12}),s=await snapshot(page),bin=bins(s).find(c=>/^10\./.test(c.near));
  await page.evaluate(()=>{const m=document.querySelector('main');m.innerHTML=m.innerHTML;window.hit=0;document.querySelector('#c10 [data-k=del]').addEventListener('click',()=>window.hit++);});
  const r=await press(await snapshot(page),bin);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(await page.evaluate(()=>window.hit),1);
});
test('the site asks "Delete this criterion?": OK on an approved removal, Cancel on any other step',async t=>{
  for(const [more,want] of [[{dialog_ok:true,dialog_remove:true},[10]],[{dialog_ok:true},[]],[{},[]]]){
    const {page,press,gone}=await lab(t,{rows:12,ask:'Delete this criterion?'}),s=await snapshot(page);
    await press(s,bins(s).find(c=>/^10\./.test(c.near)),more);assert.deepEqual(await gone(),want,JSON.stringify(more));}
});
test('rules: a removal box is OK once; an account, an order or a payment in it never is',()=>{
  const ok={operation:'act',dialog_ok:true,dialog_remove:true};
  for(const m of ['Delete this criterion?','Remove the item from the list?','Are you sure you want to delete "Row 3"? This cannot be undone.'])assert.equal(dialogRule('confirm',m,ok,[]),'ok',m);
  assert.equal(dialogRule('confirm','Delete this?',ok,[{type:'confirm',answer:'ok'}]),'cancel','once');
  for(const m of ['Delete your account?','Remove this order?','Delete the card and cancel your subscription?','Remove and refund $20?'])assert.equal(dialogRule('confirm',m,ok,[]),'cancel',m);
  assert.equal(dialogRule('confirm','Delete this?',{operation:'act',dialog_remove:true},[]),'cancel','only on an approved step');
});
