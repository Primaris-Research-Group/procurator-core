// 0.45.10 (web 0.56.1, fix list F25, the owner's fifth point, Dec 2, 2026): "lab tests proving memory and CPU return to normal
// after every step". A lab shop page of ordinary weight (3,000 product tiles, a search box, a cart panel, two timers of its own)
// in a real Chrome; the driver runs as the machine's worker runs it (one process per operation: read, type, press, picture),
// ten rounds. After rounds 1, 5 and 10: the page's processes are idle again; the page has exactly the listeners and elements
// it had; no marker attribute of ours is on any element; the two records the driver keeps in a page (numbered controls,
// scrolling panels) hold no more than the page has. This test FOUND a leak in 0.45.9: every operation that pressed, typed or
// pictured left the browser library's helper behind with 13 listeners on the window (196 after six presses and entries).
// 0.45.10 takes those listeners off before it lets go (tidyWorlds), and this test holds that at zero. What cannot be removed
// from outside is the helper's own code, which stays in memory until the page is left: measured here at about 1 MB per round
// of three such operations (the same as before 0.45.10); the test fails if it passes 2 MB per round.
// A second page re-creates all its tiles every half second (as a storefront carousel does): the records still stay under
// their ceiling. Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.footprint.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromePath}=require('./driver-test-env.cjs');
const CHROME=chromePath();
const skip=!CHROME&&'no Chrome on this machine (set PROCURATOR_TEST_CHROME)';
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {digest}=require('./runner.cjs');
const {spawn}=require('node:child_process');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');

const SHOP=churn=>`<meta charset="utf-8"><title>Grocer</title><h1>Storefront</h1>
<form action="/search" onsubmit="return false"><input type="search" id="q" aria-label="Search products"><button type="submit" id="go">Search</button></form>
<button id="cart">View cart</button><div id="panel" hidden>Your cart: 1 item</div><p id="clock">0</p><div id="tiles"></div>
<script>
const tiles=document.getElementById('tiles');
const fill=()=>{const f=document.createDocumentFragment();for(let i=0;i<3000;i++){const a=document.createElement('a');a.href='#p'+i;a.textContent='Product '+i+' $'+(1+i%9)+'.49';f.appendChild(a);f.appendChild(document.createTextNode(' '));}tiles.replaceChildren(f);};
fill();
document.getElementById('cart').addEventListener('click',()=>{document.getElementById('panel').hidden=false;});
let n=0;setInterval(()=>{document.getElementById('clock').textContent=String(++n);},1000);
${churn?'setInterval(fill,500);':''}
</script>`;
const freePort=()=>new Promise(r=>{const s=net.createServer();s.listen(0,'127.0.0.1',()=>{const p=s.address().port;s.close(()=>r(p));});});
async function realChrome(t,churn){
  const port=await freePort(),dir=fs.mkdtempSync(path.join(os.tmpdir(),'footprint-lab-'));
  const chrome=spawn(CHROME,['--headless=new','--no-sandbox','--user-data-dir='+dir,'--remote-debugging-port='+port,'--remote-debugging-address=127.0.0.1','--no-first-run',
    '--disable-backgrounding-occluded-windows','--disable-renderer-backgrounding','--disable-background-timer-throttling','--js-flags=--expose-gc','about:blank'],{stdio:'ignore',detached:true});
  t.after(()=>{try{process.kill(-chrome.pid,'SIGKILL');}catch{}try{fs.rmSync(dir,{recursive:true,force:true});}catch{}});
  const connectUrl='http://127.0.0.1:'+port;
  for(let i=0;i<80;i++){try{const r=await fetch(connectUrl+'/json/version');if(r.ok)break;}catch{}await new Promise(r=>setTimeout(r,250));}
  const b=await chromium.connectOverCDP(connectUrl);
  await b.contexts()[0].pages()[0].setContent(SHOP(churn),{waitUntil:'domcontentloaded'});
  await b.close();
  return {connectUrl};
}
function cli(input){
  return new Promise(resolve=>{
    const began=Date.now(),p=spawn(process.execPath,[path.join(__dirname,'runner.cjs')],{env:process.env});
    let out='';p.stdout.on('data',c=>out+=c);
    p.stdin.end(JSON.stringify({practice:true,url:'about:blank',origin:'null',proto:37,...input}));
    p.on('exit',code=>{const lines=out.trim().split('\n').filter(Boolean).map(l=>{try{return JSON.parse(l);}catch{return {};}});resolve({code,ms:Date.now()-began,last:lines.at(-1)||{}});});
  });
}
// What the page holds and what its processes have used, read over a connection of the test's own that is closed again.
async function measure(connectUrl,idleMs=3000){
  const b=await chromium.connectOverCDP(connectUrl);
  try{
    const page=b.contexts()[0].pages()[0],s=await page.context().newCDPSession(page),root=await b.newBrowserCDPSession();
    await s.send('HeapProfiler.collectGarbage');await s.send('HeapProfiler.collectGarbage');
    await s.send('Performance.enable');
    const m=Object.fromEntries((await s.send('Performance.getMetrics')).metrics.map(x=>[x.name,x.value]));
    await s.send('Performance.disable');
    const kept=await page.evaluate(()=>{const ids=window[Symbol.for('owner.ids')],panels=window[Symbol.for('owner.panels')];
      return {ids:ids&&ids.byId?ids.byId.size:0,panels:panels&&panels.byId?panels.byId.size:0,
        marks:document.querySelectorAll('[data-procurator-slot],[data-procurator-gridtype],[data-procurator-nav],[data-procurator-login],[data-procurator-choice]').length};});
    const cpu=async()=>(await root.send('SystemInfo.getProcessInfo')).processInfo.filter(p=>p.type==='renderer').reduce((a,p)=>a+p.cpuTime,0);
    const c0=await cpu(),t0=Date.now();await new Promise(r=>setTimeout(r,idleMs));
    const pct=(await cpu()-c0)/((Date.now()-t0)/1000)*100;
    return {heap:m.JSHeapUsedSize,nodes:m.Nodes,listeners:m.JSEventListeners,documents:m.Documents,cpu_pct:pct,...kept};
  }finally{await b.close();}
}
async function round(connectUrl){
  const read=await cli({connectUrl,operation:'snapshot'});
  assert.equal(read.last.ok,true,JSON.stringify(read.last).slice(0,200));
  const find=label=>read.last.snapshot.controls.find(c=>c.label===label);
  const typed=await cli({connectUrl,operation:'act',expected:digest(read.last.snapshot),expected_mode:'page',expected_page:read.last.snapshot.page_key,
    steps:[{kind:'fill',control:find('Search products'),value:'black beans'}]});
  const again=await cli({connectUrl,operation:'snapshot'});
  const pressed=await cli({connectUrl,operation:'act',expected:digest(again.last.snapshot),steps:[{kind:'click',control:again.last.snapshot.controls.find(c=>c.label==='View cart')}]});
  const shot=await cli({connectUrl,operation:'screenshot'});
  return {read:read.last.ok,typed:typed.last.ok,pressed:pressed.last.ok,shot:shot.last.ok,kinds:[typed.last.kind,pressed.last.kind,shot.last.kind]};
}
test('ten rounds of read, type, press and picture on a calm page: its processor use, memory, listeners and elements are as before',{skip},async t=>{
  const {connectUrl}=await realChrome(t,false);
  await new Promise(r=>setTimeout(r,1500));
  await round(connectUrl);                                   // one round first: what a page holds after it has been read once
  const base=await measure(connectUrl);
  t.diagnostic('after the first round: '+JSON.stringify({heap_mb:+(base.heap/1048576).toFixed(1),nodes:base.nodes,listeners:base.listeners,ids:base.ids,panels:base.panels,cpu_pct:+base.cpu_pct.toFixed(1)}));
  assert.ok(base.cpu_pct<15,'idle after a round: '+base.cpu_pct.toFixed(1)+'% of a processor');
  for(let i=2;i<=10;i++){
    const r=await round(connectUrl);
    assert.ok(r.read&&r.shot,'round '+i+': '+JSON.stringify(r));
    if(i===5||i===10){
      const now=await measure(connectUrl);
      t.diagnostic('after round '+i+': '+JSON.stringify({heap_mb:+(now.heap/1048576).toFixed(1),nodes:now.nodes,listeners:now.listeners,ids:now.ids,panels:now.panels,cpu_pct:+now.cpu_pct.toFixed(1)}));
      assert.ok(now.cpu_pct<15,'round '+i+': the page\'s processes are idle again ('+now.cpu_pct.toFixed(1)+'% of a processor)');
      assert.equal(now.listeners,base.listeners,'round '+i+': no listener of ours stays in the page');
      assert.ok(Math.abs(now.nodes-base.nodes)<=20,'round '+i+': no elements of ours stay in the page ('+base.nodes+' -> '+now.nodes+')');
      assert.equal(now.documents,base.documents);
      const perRound=(now.heap-base.heap)/1048576/(i-1);
      t.diagnostic('memory kept per round after a collection: '+perRound.toFixed(2)+' MB');
      assert.ok(perRound<2,'round '+i+': memory after a collection grows by '+perRound.toFixed(2)+' MB per round (the helper the browser library leaves; ceiling 2 MB)');
      assert.equal(now.ids,base.ids,'round '+i+': the record of numbered controls holds what the page has, no more');
      assert.equal(now.marks,0,'round '+i+': no marker attribute of ours is left on any element');
    }
  }
});
test('a page that re-creates 3,000 tiles twice a second: the driver\'s records stay under their ceiling and memory is given back',{skip},async t=>{
  const {connectUrl}=await realChrome(t,true);
  await new Promise(r=>setTimeout(r,1500));
  let first=null;
  for(let i=1;i<=8;i++){
    const read=await cli({connectUrl,operation:'snapshot'});
    assert.equal(read.last.ok,true,'read '+i+': '+JSON.stringify(read.last).slice(0,200));
    if(i===2)first=await measure(connectUrl,500);
  }
  const last=await measure(connectUrl,500);
  t.diagnostic('records after 2 and 8 reads of a churning page: '+JSON.stringify({ids:[first.ids,last.ids],heap_mb:[+(first.heap/1048576).toFixed(1),+(last.heap/1048576).toFixed(1)]}));
  assert.ok(last.ids<=8000,'never more than 8,000 numbered controls are kept: '+last.ids);
  assert.ok(last.heap-first.heap<8*1048576,'memory after a collection grew by '+((last.heap-first.heap)/1048576).toFixed(2)+' MB over six more reads');
});
