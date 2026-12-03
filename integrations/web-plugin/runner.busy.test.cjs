// 0.45.10 (web 0.56.1, fix list F25; Dec 2, 2026, ALDI on the Mac). Lab pages that do what that page did: they answer normally,
// then their own script takes the page's one thread and never gives it back (after a delay, after typing in the search box,
// after opening a panel). These pin what the driver answers on such a page ("the page is busy", in seconds, with nothing
// pressed) and that a page of ordinary weight is not mistaken for one. The owner's fifth point, that CPU and memory return to
// normal after every step on a calm page, is in runner.footprint.test.cjs.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.busy.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromePath}=require('./driver-test-env.cjs');
const CHROME=chromePath();
const skip=!CHROME&&'no Chrome on this machine (set PROCURATOR_TEST_CHROME)';
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest,pageAnswers,busyFor}=require('./runner.cjs');

const SHOP=`<meta charset="utf-8"><title>Grocer</title><h1>Storefront</h1>
<form action="/search" onsubmit="return false"><input type="search" id="q" aria-label="Search products"><button type="submit" id="go">Search</button></form>
<button id="cart">View cart</button><div id="panel" hidden>Your cart: 1 item</div><p id="state">ready</p>
<script>
const spin=()=>{for(;;){}};
document.getElementById('q').addEventListener('input',()=>{if(location.hash==='#typing')setTimeout(spin,150);});
document.getElementById('cart').addEventListener('click',()=>{window.presses=(window.presses||0)+1;document.getElementById('panel').hidden=false;if(location.hash==='#panel')setTimeout(spin,150);});
if(location.hash==='#soon')setTimeout(spin,300);
if(location.hash==='#heavy'){let n=0;const work=()=>{const end=performance.now()+1200;while(performance.now()<end){}if(++n<3)setTimeout(work,50);else document.getElementById('state').textContent='settled';};setTimeout(work,100);}
</script>`;
async function lab(t,hash=''){
  const browser=await chromium.launch({executablePath:CHROME,headless:true});t.after(()=>browser.close().catch(()=>{}));
  const context=await browser.newContext();
  await context.route('https://grocer.example-lab.test/**',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:SHOP}));
  const page=await context.newPage();await page.goto('https://grocer.example-lab.test/store'+hash);
  const base={connectUrl:'unused',origin:'https://grocer.example-lab.test',site_domain:'example-lab.test',url:'https://grocer.example-lab.test/store'+hash};
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  return {page,base,connect,context};
}
const ctl=(snap,label)=>snap.controls.find(c=>c.label===label);

test('a calm page answers at once and is read as always',{skip},async t=>{
  const {page,base,connect}=await lab(t);
  assert.equal(await pageAnswers(page,2500),true);assert.equal(await busyFor(page),0);
  const began=Date.now();
  const r=await run({...base,operation:'snapshot'},()=>{},connect);
  assert.equal(r.ok,true);assert.ok(ctl(r.snapshot,'View cart'));
  assert.ok(Date.now()-began<8000,'no waiting was added to an ordinary read');
});
test('a page that is only heavy for a few seconds is not called busy',{skip},async t=>{
  const {page,base,connect}=await lab(t,'#heavy');
  await new Promise(r=>setTimeout(r,200));                       // inside its first 1.2 s of work
  const r=await run({...base,operation:'snapshot'},()=>{},connect);
  assert.equal(r.ok,true,'four questions over 13 s: it answered one of them');
});
test('a page whose script never returns: a read says "page_busy" within seconds, not "no answer" after a minute',{skip},async t=>{
  const {page,base,connect}=await lab(t,'#soon');
  await new Promise(r=>setTimeout(r,600));
  assert.equal(await pageAnswers(page,1000),false);
  const began=Date.now();
  const r=await run({...base,operation:'snapshot'},()=>{},connect);
  const took=Date.now()-began;
  assert.deepEqual({ok:r.ok,kind:r.kind},{ok:false,kind:'page_busy'});
  assert.ok(r.busy_ms>=11000&&r.busy_ms<17000,'busy_ms says how long it was asked: '+r.busy_ms);
  assert.ok(took<20000,'answered in '+took+' ms');
});
test('a step on such a page presses nothing and says why',{skip},async t=>{
  const {page,base,connect}=await lab(t);
  const before=await snapshot(page);
  await page.evaluate(()=>setTimeout(()=>{for(;;){}},50));await new Promise(r=>setTimeout(r,300));
  const events=[];
  const r=await run({...base,operation:'act',expected:digest(before),steps:[{kind:'click',control:ctl(before,'View cart')}]},e=>events.push(e.event),connect);
  assert.deepEqual({ok:r.ok,kind:r.kind,reason:r.reason},{ok:false,kind:'not_dispatched',reason:'page_busy'});
  assert.ok(!events.includes('effect_started')&&!events.includes('action_dispatched'),'nothing reached the page: '+events.join(','));
});
// ---- The same pages through the driver's own process (node runner.cjs), as the machine's worker runs it: the limits that end an
// operation live there. A real Chrome with a debugging port; the page is put on about:blank (the driver's practice mode).
const {spawn,spawnSync}=require('node:child_process');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const freePort=()=>new Promise(r=>{const s=net.createServer();s.listen(0,'127.0.0.1',()=>{const p=s.address().port;s.close(()=>r(p));});});
async function realChrome(t,mode){
  const port=await freePort(),dir=fs.mkdtempSync(path.join(os.tmpdir(),'busy-lab-'));
  const chrome=spawn(CHROME,['--headless=new','--no-sandbox','--user-data-dir='+dir,'--remote-debugging-port='+port,'--remote-debugging-address=127.0.0.1','--no-first-run',
    '--disable-backgrounding-occluded-windows','--disable-renderer-backgrounding','--disable-background-timer-throttling','about:blank'],{stdio:'ignore',detached:true});
  t.after(()=>{try{process.kill(-chrome.pid,'SIGKILL');}catch{}try{fs.rmSync(dir,{recursive:true,force:true});}catch{}});
  const connectUrl='http://127.0.0.1:'+port;
  for(let i=0;i<80;i++){try{const r=await fetch(connectUrl+'/json/version');if(r.ok)break;}catch{}await new Promise(r=>setTimeout(r,250));}
  const b=await chromium.connectOverCDP(connectUrl);
  const page=b.contexts()[0].pages()[0];
  await page.setContent(SHOP.replace(/location\.hash==='#(\w+)'/g,(m,w)=>String(w===mode)),{waitUntil:'domcontentloaded'});
  await b.close();
  return {connectUrl,pid:chrome.pid,dir};
}
function cli(input,env={}){
  return new Promise(resolve=>{
    const began=Date.now(),p=spawn(process.execPath,[path.join(__dirname,'runner.cjs')],{env:{...process.env,...env}});
    let out='';p.stdout.on('data',c=>out+=c);
    p.stdin.end(JSON.stringify({practice:true,url:'about:blank',origin:'null',proto:37,...input}));
    p.on('exit',code=>{const lines=out.trim().split('\n').filter(Boolean).map(l=>{try{return JSON.parse(l);}catch{return {};}});
      resolve({code,ms:Date.now()-began,last:lines.at(-1)||{},events:lines.filter(l=>l.event).map(l=>l.event)});});
  });
}
const FAST={PROCURATOR_DRIVER_BUSY_EVERY_MS:'1000'};     // four unanswered questions in about 5 s instead of 25 s

// What the driver alone can and cannot say: while it is connected and the page goes silent under it, it ends the operation
// early with the reason. When the page is ALREADY silent, the driver cannot connect to that browser at all (its library waits
// for every page), and answers "unconfirmed at connect" after about 25 s. On the owner's machines the worker's page watch
// names the page in that case and holds later jobs back at once (browser-worker/test_page_watch.py: Jobs, Live).
test('the page that went busy only after the search box was typed in (Dec 2): the step ends early and says the page is busy',{skip},async t=>{
  const {connectUrl}=await realChrome(t,'typing');
  const read=await cli({connectUrl,operation:'snapshot'});
  assert.equal(read.last.ok,true,JSON.stringify(read.last).slice(0,200));
  const box=ctl(read.last.snapshot,'Search products');
  const typed=await cli({connectUrl,operation:'act',expected:digest(read.last.snapshot),steps:[{kind:'fill',control:box,value:'black beans'}]},FAST);
  t.diagnostic('typing into the box that hangs the page: '+JSON.stringify({ok:typed.last.ok,kind:typed.last.kind,reason:typed.last.reason,detail:typed.last.error_detail})+' after '+typed.ms+' ms');
  assert.equal(typed.last.ok,false);assert.equal(typed.last.reason,'page_busy');assert.match(typed.last.error_detail,/stopped answering/);
  assert.ok(typed.ms<25000,'ended in '+typed.ms+' ms, not at the 60 s limit');
  const after=await cli({connectUrl,operation:'snapshot'});
  t.diagnostic('the next read, by the driver alone: '+JSON.stringify({ok:after.last.ok,kind:after.last.kind,stage:after.last.error_stage})+' after '+after.ms+' ms');
  assert.equal(after.last.ok,false);assert.ok(after.last.kind==='page_busy'||after.last.error_stage==='connect');
  assert.ok(after.ms<45000,'the next read answered in '+after.ms+' ms, before the machine would end it');
});
test('opening a panel that never comes back (Dec 2, the cart): the press ends early and is never called "not sent"; the next step presses nothing',{skip},async t=>{
  const {connectUrl}=await realChrome(t,'panel');
  const read=await cli({connectUrl,operation:'snapshot'});
  const first=await cli({connectUrl,operation:'act',expected:digest(read.last.snapshot),steps:[{kind:'click',control:ctl(read.last.snapshot,'View cart')}]},FAST);
  t.diagnostic('the press that hangs the page: '+JSON.stringify({ok:first.last.ok,kind:first.last.kind,reason:first.last.reason,detail:first.last.error_detail})+' after '+first.ms+' ms');
  assert.equal(first.last.ok,false);assert.equal(first.last.reason,'page_busy');
  assert.notEqual(first.last.kind,'not_dispatched','the press DID reach the page: it is not reported as never sent');
  assert.ok(first.ms<25000,'ended in '+first.ms+' ms');
  const again=await cli({connectUrl,operation:'act',expected:digest(read.last.snapshot),steps:[{kind:'click',control:ctl(read.last.snapshot,'Search')}]});
  t.diagnostic('the next step, by the driver alone: '+JSON.stringify({ok:again.last.ok,kind:again.last.kind,stage:again.last.error_stage})+' after '+again.ms+' ms');
  assert.equal(again.last.ok,false);assert.equal(again.last.kind,'not_dispatched');
  assert.ok(!again.events.includes('effect_started')&&!again.events.includes('action_dispatched'),'nothing reached the page');
});
test('at the time limit too, the answer names the page when it no longer answers',{skip},async t=>{
  const {connectUrl}=await realChrome(t,'typing');
  const read=await cli({connectUrl,operation:'snapshot'});
  // the limit at 4 s, and the page's own questions too far apart to end it first: the limit's own last question decides
  const typed=await cli({connectUrl,operation:'act',expected:digest(read.last.snapshot),steps:[{kind:'fill',control:ctl(read.last.snapshot,'Search products'),value:'black beans'}]},
    {PROCURATOR_DRIVER_WATCHDOG_MS:'4000',PROCURATOR_DRIVER_BUSY_EVERY_MS:'5000'});
  t.diagnostic('at the limit: '+JSON.stringify(typed.last)+' after '+typed.ms+' ms');
  assert.equal(typed.code,3);assert.equal(typed.last.reason,'page_busy');assert.equal(typed.last.error_type,'timeout');
  assert.ok(typed.ms>=4000&&typed.ms<9000,'at the limit plus one 2 s question: '+typed.ms+' ms');
});
test('a calm page through the same process: read, step, picture, and no limit is reached',{skip},async t=>{
  const {connectUrl}=await realChrome(t,'none');
  const read=await cli({connectUrl,operation:'snapshot'},FAST);
  assert.equal(read.last.ok,true);assert.equal(read.code,0);
  const typed=await cli({connectUrl,operation:'act',expected:digest(read.last.snapshot),steps:[{kind:'fill',control:ctl(read.last.snapshot,'Search products'),value:'black beans'}]},FAST);
  assert.equal(typed.last.ok,true,JSON.stringify(typed.last).slice(0,300));
  const shot=await cli({connectUrl,operation:'screenshot'},FAST);
  assert.equal(shot.last.ok,true);assert.ok(shot.last.image_b64.length>1000);
  assert.ok(read.ms<8000&&typed.ms<15000&&shot.ms<8000,[read.ms,typed.ms,shot.ms].join(', ')+' ms');
  // Each process takes the browser library's listeners out of the page before it ends (tidyWorlds). The next process must still
  // press exactly once: three presses by three processes are three presses, never two and never six.
  for(let i=0;i<3;i++){
    const now=await cli({connectUrl,operation:'snapshot'});
    const pressed=await cli({connectUrl,operation:'act',expected:digest(now.last.snapshot),steps:[{kind:'click',control:ctl(now.last.snapshot,'View cart')}]});
    assert.equal(pressed.last.ok,true,'press '+(i+1)+': '+JSON.stringify(pressed.last).slice(0,200));
  }
  const b=await chromium.connectOverCDP(connectUrl);
  const state=await b.contexts()[0].pages()[0].evaluate(()=>({presses:window.presses,typed:document.getElementById('q').value}));await b.close();
  assert.deepEqual(state,{presses:3,typed:'black beans'});
});
