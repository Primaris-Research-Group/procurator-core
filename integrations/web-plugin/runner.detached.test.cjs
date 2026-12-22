// 0.48.0 (web 0.59.0, speed S4): a click on a control the page draws again just before the click.
//
// Batch S page s2 (a results grid drawn again as its answers arrive), on the Mac: 5 of 6 fast cases ended "unconfirmed", "Element is
// not attached to the DOM". The page replaced the filter between the driver finding it and clicking it. Playwright refuses a click
// on an element that has left the page before any input reaches it, so nothing was pressed, yet the step said "unconfirmed" and the
// server could not tell whether it happened. These tests drive a REAL Chrome through the real run():
//  1. a button drawn again once, as the pointer arrives: the step reads the page again, finds the new button and presses it;
//  2. a button drawn again every time: nothing is pressed, and the step says not_dispatched (never unconfirmed);
//  3. any other refusal of the real click (here a cover that appears over the button) stays "unconfirmed", exactly as before;
//  4. a button that acts on the press itself and is drawn again by it (menus and lists often act on mousedown): Playwright
//     reports that click as done, so it is never taken back and never pressed twice. This pins the rule's one assumption;
//  5. the driver's own 60 s limit (lowered here) counts a taken-back effect out: stopped while retrying, it says not_dispatched.
// The server's side (an effect_withdrawn frame) is in integrations/web/test_speed_s4.py.
require('./driver-test-env.cjs');
const test=require('node:test');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {snapshot,run,digest}=require('./runner.cjs');

const PAGE_KEY=crypto.createHash('sha256').update('nullblank').digest('hex');   // pageKey('about:blank')
// The page draws the button again at the moment the driver's real click moves the pointer onto it, after the check that runs
// before it (Playwright's trial click, which moves the pointer too: the odd moves). times: how many real clicks meet a new button.
const page=times=>`<main><h1>Results</h1><div id="slot"></div><p id="log"></p></main><script>
let left=${times},n=0,moves=0;
function draw(){ const b=document.createElement('button'); b.textContent='Apply filter: matte finish'; b.dataset.n=String(++n);
  b.addEventListener('pointermove',()=>{ if(++moves%2===0&&left>0){ left--; draw(); } });
  b.addEventListener('click',()=>{ document.getElementById('log').textContent+='pressed '+b.dataset.n+';'; });
  document.getElementById('slot').replaceChildren(b); }
draw();</script>`;

async function open(t,html){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>browser.close());
  const context=await browser.newContext(),p=await context.newPage();
  await p.setContent(html);
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const events=[];
  const click=control=>run({connectUrl:'unused',practice:true,operation:'act',steps:[{kind:'click',control}],expected_mode:'page',expected_page:PAGE_KEY},e=>events.push(e),connect);
  return {page:p,click,events,log:()=>p.locator('#log').textContent()};
}

test('a button drawn again as the pointer arrives: the step reads again and presses the new one',async t=>{
  const o=await open(t,page(1));if(!o)return;
  const ctl=(await snapshot(o.page,{find:''})).controls.find(c=>c.label==='Apply filter: matte finish');
  const out=await o.click(ctl);
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.equal(await o.log(),'pressed 2;','the new button, once');
  assert.ok(o.events.some(e=>e.event==='effect_withdrawn'),'the refused click was taken back');
  assert.ok(o.events.some(e=>e.event==='retry'&&e.reason==='rebuilt'),'and the step read the page again');
});

test('a button drawn again every time: nothing is pressed, and the step says not_dispatched, never unconfirmed',async t=>{
  const o=await open(t,page(99));if(!o)return;
  const ctl=(await snapshot(o.page,{find:''})).controls.find(c=>c.label==='Apply filter: matte finish');
  const out=await o.click(ctl);
  assert.equal(out.ok,false); assert.equal(out.kind,'not_dispatched',JSON.stringify(out).slice(0,300));
  assert.equal(await o.log(),'','nothing was pressed');
  const started=o.events.filter(e=>e.event==='effect_started').length,back=o.events.filter(e=>e.event==='effect_withdrawn').length;
  assert.equal(started,back,'every announced effect was taken back');
});

// a page whose button is drawn again, or covered, on the pointer's Nth move over a button (the trial and the real click move once each)
const scripted=(redrawAt,coverAt)=>`<main><h1>Results</h1><div id="slot"></div><p id="log"></p></main><script>
let n=0,moves=0;
function cover(){ const d=document.createElement('div'); d.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.02)'; document.body.append(d); }
function draw(){ const b=document.createElement('button'); b.textContent='Apply filter: matte finish'; b.dataset.n=String(++n);
  b.addEventListener('pointermove',()=>{ ++moves; if(moves===${redrawAt})draw(); else if(moves===${coverAt})cover(); });
  b.addEventListener('click',()=>{ document.getElementById('log').textContent+='pressed '+b.dataset.n+';'; });
  document.getElementById('slot').replaceChildren(b); }
draw();</script>`;

test('a cover over the button when the real click arrives: that refusal stays unconfirmed, as before (only a thrown-away button is taken back)',async t=>{
  const o=await open(t,scripted(0,2));if(!o)return;
  const ctl=(await snapshot(o.page,{find:''})).controls.find(c=>c.label==='Apply filter: matte finish');
  const out=await o.click(ctl);
  assert.equal(out.ok,false); assert.equal(out.kind,'unconfirmed',JSON.stringify(out).slice(0,300));
  assert.ok(!o.events.some(e=>e.event==='effect_withdrawn'));
});

test('a button that acts on mousedown and is drawn again by it: the click counts, is never taken back and never pressed twice',async t=>{
  const html=`<main><div id="slot"></div><p id="log"></p></main><script>
let n=0;function draw(){ const b=document.createElement('button'); b.textContent='Choose matte finish'; b.dataset.n=String(++n);
  b.addEventListener('mousedown',()=>{ document.getElementById('log').textContent+='chosen '+b.dataset.n+';'; draw(); });
  document.getElementById('slot').replaceChildren(b); }
draw();</script>`;
  const o=await open(t,html);if(!o)return;
  const ctl=(await snapshot(o.page,{find:''})).controls.find(c=>c.label==='Choose matte finish');
  const out=await o.click(ctl);
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.equal(await o.log(),'chosen 1;','pressed once, on the button the step was about');
  assert.ok(!o.events.some(e=>e.event==='effect_withdrawn'||e.event==='retry'));
});

// ---- the same through the driver's own process, where its time limit lives (as in runner.busy.test.cjs)
const {spawn}=require('node:child_process');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const freePort=()=>new Promise(r=>{const s=net.createServer();s.listen(0,'127.0.0.1',()=>{const p=s.address().port;s.close(()=>r(p));});});
async function realChrome(t,html){
  const exe=chromePath();if(!exe){t.skip('no Chrome on this machine');return null;}
  const port=await freePort(),dir=fs.mkdtempSync(path.join(os.tmpdir(),'detached-lab-'));
  const chrome=spawn(exe,['--headless=new','--no-sandbox','--user-data-dir='+dir,'--remote-debugging-port='+port,'--remote-debugging-address=127.0.0.1','--no-first-run',
    '--disable-backgrounding-occluded-windows','--disable-renderer-backgrounding','--disable-background-timer-throttling','about:blank'],{stdio:'ignore',detached:true});
  t.after(()=>{try{process.kill(-chrome.pid,'SIGKILL');}catch{}try{fs.rmSync(dir,{recursive:true,force:true});}catch{}});
  const connectUrl='http://127.0.0.1:'+port;
  for(let i=0;i<80;i++){try{const r=await fetch(connectUrl+'/json/version');if(r.ok)break;}catch{}await new Promise(r=>setTimeout(r,250));}
  const b=await pw.chromium.connectOverCDP(connectUrl);
  await b.contexts()[0].pages()[0].setContent(html,{waitUntil:'domcontentloaded'});await b.close();
  return connectUrl;
}
function cli(input,env={}){
  return new Promise(resolve=>{
    const p=spawn(process.execPath,[path.join(__dirname,'runner.cjs')],{env:{...process.env,...env}});
    let out='';p.stdout.on('data',c=>out+=c);
    p.stdin.end(JSON.stringify({practice:true,url:'about:blank',origin:'null',proto:37,...input}));
    p.on('exit',code=>{const lines=out.trim().split('\n').filter(Boolean).map(l=>{try{return JSON.parse(l);}catch{return {};}});
      resolve({code,last:lines.at(-1)||{},events:lines.filter(l=>l.event).map(l=>l.event)});});
  });
}

test('the driver stops at its time limit while trying again after a thrown-away button: not_dispatched, since nothing was pressed',async t=>{
  // the real click meets a new button (taken back), and the second try's check meets a cover and waits; the limit (4 s here) ends it
  const connectUrl=await realChrome(t,scripted(2,3));if(!connectUrl)return;
  const read=await cli({connectUrl,operation:'snapshot'});
  const ctl=read.last.snapshot.controls.find(c=>c.label==='Apply filter: matte finish');
  const out=await cli({connectUrl,operation:'act',expected:digest(read.last.snapshot),steps:[{kind:'click',control:ctl}]},{PROCURATOR_DRIVER_WATCHDOG_MS:'4000'});
  assert.equal(out.last.kind,'not_dispatched',JSON.stringify(out.last).slice(0,300));
  assert.equal(out.last.reason,'page_slow');
  assert.deepEqual(out.events.filter(e=>e.startsWith('effect_')),['effect_started','effect_withdrawn']);
});
