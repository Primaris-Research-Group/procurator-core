// 0.39.0 (Nov 19, Outlook on the Mac): "ambiguous control", five times, on a page that was open, signed in and readable.
//
// These tests drive a REAL Chrome through the real run(): the defect was in how Playwright's selector lookup treats shadow
// roots, which no test without a browser can see. They run wherever a Chrome and the real driver library are present (the
// owner's Mac and PC both have them; driver-test-env.cjs finds them) and skip, visibly, where they are not.
//
// What they pin down:
//  1. the defect itself, measured: the old positional path matches 2-3 elements on web-component pages;
//  2. actions now reach exactly the reviewed element on those pages (light DOM under a host, inside a shadow root, host in
//     host, same-origin frame);
//  3. identity: an element the page removed is "page changed" and nothing else is touched; an element that merely moved
//     in the list is still found; a rebuilt list is re-found only for a routine click and only when exactly one matches;
//  4. speed: on a page that polls its server forever, a click no longer waits out every network timeout, and it still
//     waits for what the click itself loaded.
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const crypto=require('node:crypto');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {snapshot,digest,run,findLive,locatorFor}=require('./runner.cjs');

const PAGE_KEY=crypto.createHash('sha256').update('nullblank').digest('hex');   // pageKey('about:blank'): origin "null" + path "blank"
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
  const act=(before,steps,mode='full')=>run({connectUrl:'unused',practice:true,operation:'act',steps,
    ...(mode==='full'?{expected:digest(before)}:{expected_mode:'page',expected_page:PAGE_KEY})},()=>{},connect);
  return {page,act};
}
const by=(s,label)=>s.controls.find(c=>c.label===label);

// A light-DOM search box slotted under a component whose own shadow tree has the same shape: an app shell.
const SHELL=`<app-shell><div><div><input aria-label="Search" role="combobox"></div></div></app-shell>
<script>const r=document.querySelector('app-shell').attachShadow({mode:'open'});
r.innerHTML='<div><div><input aria-label="Shell filter"></div></div><slot></slot>';</script>`;
// Rows inside one shadow root, the same shape three times: a mail list component.
const LIST=`<mail-list></mail-list><p id="log"></p>
<script>const r=document.querySelector('mail-list').attachShadow({mode:'open'});
r.innerHTML='<div><button>Row A</button></div><section><div><button>Row B</button></div></section><section><div><button>Row C</button></div></section>';
for(const b of r.querySelectorAll('button'))b.onclick=()=>{document.getElementById('log').textContent+=b.textContent+';'};</script>`;
const NESTED=`<outer-x></outer-x><p id="log"></p><script>const o=document.querySelector('outer-x').attachShadow({mode:'open'});
o.innerHTML='<div><button>Outer</button></div><inner-x></inner-x>';
o.querySelector('inner-x').attachShadow({mode:'open'}).innerHTML='<div><button>Inner</button></div>';
for(const b of [o.querySelector('button'),o.querySelector('inner-x').shadowRoot.querySelector('button')])b.onclick=()=>{document.getElementById('log').textContent+=b.textContent+';'};</script>`;

test('the defect, measured: the positional path matches 2-3 elements on web-component pages',async t=>{
  const o=await open(t,SHELL);if(!o)return;
  let s=await snapshot(o.page);
  assert.equal(await o.page.locator(by(s,'Search').selector).count(),2,'an ordinary light-DOM search box, matched twice');
  const o2=await open(t,LIST);s=await snapshot(o2.page);
  assert.equal(await o2.page.locator(by(s,'Row A').selector).count(),3,'a row inside a component, matched three times');
  // The old rule: anything but exactly one match was refused as "Reviewed control is ambiguous".
});

test('typing reaches the reviewed search box and only it (light DOM under a component)',async t=>{
  const o=await open(t,SHELL);if(!o)return;
  const s=await snapshot(o.page);
  const r=await o.act(s,[{kind:'fill',control:by(s,'Search'),value:'GME'}]);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.deepEqual(await o.page.evaluate(()=>[document.querySelector('input').value,document.querySelector('app-shell').shadowRoot.querySelector('input').value]),['GME','']);
  const s2=await snapshot(o.page);
  const r2=await o.act(s2,[{kind:'fill',control:by(s2,'Shell filter'),value:'inbox'}]);
  assert.equal(r2.ok,true,JSON.stringify(r2).slice(0,300));
  assert.equal(await o.page.evaluate(()=>document.querySelector('app-shell').shadowRoot.querySelector('input').value),'inbox');
});

test('a click reaches the reviewed row and only it (same shape repeated inside a shadow root; a component in a component)',async t=>{
  const o=await open(t,LIST);if(!o)return;
  for(const row of ['Row A','Row C','Row B']){
    const s=await snapshot(o.page);
    const r=await o.act(s,[{kind:'click',control:by(s,row)}]);
    assert.equal(r.ok,true,row+' '+JSON.stringify(r).slice(0,300));
  }
  assert.equal(await o.page.locator('#log').textContent(),'Row A;Row C;Row B;');
  const n=await open(t,NESTED);
  const s=await snapshot(n.page);
  assert.equal(await n.page.locator(by(s,'Outer').selector).count(),2,'the old path: two matches');
  assert.equal((await n.act(s,[{kind:'click',control:by(s,'Outer')}])).ok,true);
  const s2=await snapshot(n.page);
  assert.equal((await n.act(s2,[{kind:'click',control:by(s2,'Inner')}])).ok,true);
  assert.equal(await n.page.locator('#log').textContent(),'Outer;Inner;');
});

test('a control inside a same-origin frame is reached by its own number in that frame',async t=>{
  const o=await open(t,`<button onclick="document.title='outer'">Send</button><iframe width="300" height="100" srcdoc="<button onclick=&quot;parent.document.title='inner'&quot;>Open message</button>"></iframe>`);if(!o)return;
  await o.page.waitForTimeout(300);
  const s=await snapshot(o.page);const inner=by(s,'Open message');
  assert.ok(inner&&/^f1:\d+$/.test(inner.stable_id),'frame controls carry the frame in their number: '+JSON.stringify(inner&&inner.stable_id));
  const r=await o.act(s,[{kind:'click',control:inner}]);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.page.title(),'inner');
});

test('an element the page removed is "page changed": nothing is clicked, and never its neighbour',async t=>{
  const o=await open(t,`<p id="log"></p><button id="a" onclick="log.textContent+='A;'">Archive</button><button id="b" onclick="log.textContent+='B;'">Delete</button>`);if(!o)return;
  const s=await snapshot(o.page);const archive=by(s,'Archive');
  const held=await locatorFor(o.page,archive);
  await o.page.evaluate(()=>document.getElementById('a').remove());        // "Delete" now sits where "Archive" was
  await assert.rejects(held.click({timeout:1500}),/not attached|detached/i,'a handle to a removed element cannot act');
  await assert.rejects(locatorFor(o.page,archive),/Control changed/);
  const r=await o.act(s,[{kind:'click',control:archive}],'page');
  assert.equal(r.ok,false);assert.equal(r.kind,'not_dispatched');assert.equal(r.reason,'page_changed');
  assert.match(r.error_detail,/Control changed/,'the reason is recorded in words');
  assert.equal(await o.page.locator('#log').textContent(),'');
});

test('an element that only moved down the list (a new row arrived above it) is still the reviewed one',async t=>{
  const o=await open(t,`<p id="log"></p><div id="list"><button onclick="log.textContent+='one;'">Message one</button><button onclick="log.textContent+='two;'">Message two</button></div>`);if(!o)return;
  const s=await snapshot(o.page);const two=by(s,'Message two');
  await o.page.evaluate(()=>{const b=document.createElement('button');b.textContent='New mail';b.onclick=()=>{log.textContent+='new;'};document.getElementById('list').prepend(b);});
  const now=await snapshot(o.page);
  assert.notEqual(by(now,'Message two').ref,two.ref,'its place in the list changed');
  assert.equal(by(now,'Message two').stable_id,two.stable_id,'its number did not');
  const r=await o.act(s,[{kind:'click',control:two}],'page');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.page.locator('#log').textContent(),'two;');
  // The exact-page check of a final step is untouched: the same change makes it stale before anything is pressed.
  const strict=await o.act(s,[{kind:'click',control:two}],'full');
  assert.equal(strict.ok,false);assert.equal(strict.kind,'stale');
  assert.equal(await o.page.locator('#log').textContent(),'two;');
});

test('a rebuilt list: a routine click finds the one row with that name; two alike, or a final step, do not',async t=>{
  const rows=names=>names.map(n=>`<div role="option" tabindex="0" aria-label="${n}" onclick="log.textContent+='${n};'">${n}</div>`).join('');
  const o=await open(t,`<p id="log"></p><div id="list" role="listbox">${rows(['From GME: schedule','From Leaveco: claim'])}</div>`);if(!o)return;
  const s=await snapshot(o.page);const gme=by(s,'From GME: schedule');
  await o.page.evaluate(h=>{document.getElementById('list').innerHTML=h;},rows(['From IT: password','From GME: schedule','From Leaveco: claim']));   // every row is a new element
  const now=await snapshot(o.page);
  assert.notEqual(by(now,'From GME: schedule').stable_id,gme.stable_id,'a new element');
  assert.equal(findLive(now,gme,'click','full'),null,'never for a final, commit or protected step');
  assert.equal(findLive(now,gme,'click','page').label,'From GME: schedule');
  const r=await o.act(s,[{kind:'click',control:gme}],'page');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.page.locator('#log').textContent(),'From GME: schedule;');
  const s2=await snapshot(o.page);const leaveco=by(s2,'From Leaveco: claim');
  await o.page.evaluate(h=>{document.getElementById('list').innerHTML=h;},rows(['From Leaveco: claim','From Leaveco: claim']));
  const twice=await o.act(s2,[{kind:'click',control:leaveco}],'page');
  assert.equal(twice.ok,false);assert.equal(twice.reason,'page_changed','two rows with the same name: not guessed');
  assert.equal(await o.page.locator('#log').textContent(),'From GME: schedule;');
});

// A web app that never stops talking to its server: a ping every 400 ms and a long-poll that is always open.
function liveApp(t){
  const server=http.createServer((q,s)=>{s.setHeader('Access-Control-Allow-Origin','*');
    if(q.url.startsWith('/hang'))return void setTimeout(()=>s.end('{}'),20000);
    if(q.url.startsWith('/open'))return void setTimeout(()=>s.end(JSON.stringify({body:'Full text of message '+q.url.split('?')[1]})),700);
    if(q.url.startsWith('/search'))return void setTimeout(()=>s.end(JSON.stringify({hits:['Result for '+decodeURIComponent(q.url.split('?')[1])]})),300);
    setTimeout(()=>s.end('{}'),80);});
  t.after(()=>{server.closeAllConnections?.();server.close();});
  return new Promise(r=>server.listen(0,'127.0.0.1',()=>{const u='http://127.0.0.1:'+server.address().port;r(`
<input aria-label="Search" role="combobox" id="q"><div id="results"></div><div role="listbox" id="list"></div><div id="pane"></div>
<script>
 const list=document.getElementById('list');
 for(let i=0;i<30;i++){const r=document.createElement('div');r.setAttribute('role','option');r.tabIndex=0;r.setAttribute('aria-label','Message '+i);r.textContent='Message '+i;
  r.onclick=()=>{pane.textContent='Loading…';fetch('${u}/open?'+i).then(x=>x.json()).then(j=>{pane.textContent=j.body;});};list.appendChild(r);}
 let timer;q.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>fetch('${u}/search?'+encodeURIComponent(q.value)).then(x=>x.json()).then(j=>{results.textContent=j.hits.join(',');}),400);});
 setInterval(()=>fetch('${u}/ping').catch(()=>{}),400);
 (function poll(){fetch('${u}/hang').then(poll,()=>setTimeout(poll,1000));})();
</script>`);}));
}

test('speed on a page that polls forever: a click takes about 2 s, not 6, and still waits for what it loaded',async t=>{
  const html=await liveApp(t);
  const o=await open(t,html);if(!o)return;
  await o.page.waitForTimeout(500);
  // Best of two (a busy machine can lose a second once); correctness is checked on both.
  let took=Infinity;
  for(const n of [7,12]){
    const s=await snapshot(o.page);
    const t0=Date.now();
    const r=await o.act(s,[{kind:'click',control:by(s,'Message '+n)}]);
    took=Math.min(took,Date.now()-t0);
    assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
    assert.match(r.snapshot.text,new RegExp('Full text of message '+n),'the message the click loaded (0.7 s later) is in the page that comes back');
    assert.doesNotMatch(r.snapshot.text,/Loading…/);
  }
  assert.ok(took<5200,'took '+took+' ms; the 0.38.6 driver cannot do this in under 5,950 ms (its fixed waits alone) and took about 6,900');
});

test('speed: typing in a search box waits for the debounced results, without waiting out the polling',async t=>{
  const html=await liveApp(t);
  const o=await open(t,html);if(!o)return;
  await o.page.waitForTimeout(500);
  let took=Infinity;
  for(const word of ['GME','Leaveco']){
    const s=await snapshot(o.page);
    const t0=Date.now();
    const r=await o.act(s,[{kind:'fill',control:by(s,'Search'),value:word}]);
    took=Math.min(took,Date.now()-t0);
    assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
    assert.match(r.snapshot.text,new RegExp('Result for '+word),'results that arrive 0.7 s after typing (0.4 s debounce + 0.3 s answer) are in the page that comes back');
  }
  assert.ok(took<5200,'took '+took+' ms');
});

// ---------- the production shape: Chrome already running, one driver PROCESS per operation, attached over CDP ----------
const {spawn}=require('node:child_process');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
function driverProcess(input){
  return new Promise(resolve=>{
    const t0=Date.now(),child=spawn(process.execPath,[path.join(__dirname,'runner.cjs')],{env:process.env});
    let buf='',answered=null;
    child.stdout.on('data',d=>{buf+=d;if(answered===null&&/\n\{"ok":|^\{"ok":/.test(buf))answered=Date.now()-t0;});
    child.on('exit',()=>{let out;try{out=JSON.parse(buf.trim().split('\n').pop());}catch{out={ok:false,raw:buf.slice(-200)};}resolve({out,answered,exited:Date.now()-t0});});
    child.stdin.end(JSON.stringify(input));
  });
}
test('one process per operation: it ends when it has answered, and the next process finds the same elements',async t=>{
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return;}
  const server=http.createServer((q,s)=>{s.setHeader('content-type','text/html');s.end(q.url==='/'?SHELL.replace('<script>','<script>document.querySelector("input").addEventListener("input",e=>{document.title="typed:"+e.target.value});'):'');});
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const origin='http://127.0.0.1:'+server.address().port,dir=fs.mkdtempSync(path.join(os.tmpdir(),'procurator-cdp-'));
  const chrome=spawn(exe,['--headless=new','--remote-debugging-port=0','--user-data-dir='+dir,'--no-first-run','--no-sandbox',origin+'/'],{stdio:'ignore'});
  t.after(async()=>{
    server.closeAllConnections?.();server.close();
    await new Promise(r=>{chrome.once('exit',r);chrome.kill();setTimeout(r,3000);});
    try{fs.rmSync(dir,{recursive:true,force:true,maxRetries:5,retryDelay:200});}catch{}     // a temp folder; never a reason to fail
  });
  let port=null;
  for(let i=0;i<60&&!port;i++){await new Promise(r=>setTimeout(r,250));try{port=Number(fs.readFileSync(path.join(dir,'DevToolsActivePort'),'utf8').split('\n')[0])||null;}catch{}}
  if(!port){t.skip('Chrome did not open a debugging port here');return;}
  await new Promise(r=>setTimeout(r,800));
  const base={connectUrl:'http://127.0.0.1:'+port,origin,proto:37};
  const read=await driverProcess({...base,operation:'snapshot'});
  assert.equal(read.out.ok,true,JSON.stringify(read.out).slice(0,300));
  assert.ok(read.exited-read.answered<1500,`the process stayed ${read.exited-read.answered} ms after its answer (0.38.6: 2,500 ms on every operation)`);
  const box=read.out.snapshot.controls.find(c=>c.label==='Search');
  // A DIFFERENT process acts on what the first one listed: the numbers live in the page, not in the driver.
  const act=await driverProcess({...base,operation:'act',expected_mode:'page',expected_page:crypto.createHash('sha256').update(origin).digest('hex'),steps:[{kind:'fill',control:box,value:'GME'}]});
  assert.equal(act.out.ok,true,JSON.stringify(act.out).slice(0,300));
  assert.equal(act.out.snapshot.title,'typed:GME');
  assert.ok(act.exited-act.answered<1500);
});

// 0.39.1 (Nov 19, Outlook on the Mac, task 4ced7b33): "elementHandle.fill: Element is not attached to the DOM", six times.
// Outlook swaps its search box for a new element when it gets focus. The box below does exactly that, once.
const SWAPS_ON_FOCUS=`<div id="bar"><input aria-label="Search" role="combobox" placeholder="Search for email, meetings, files and more"></div>
<script>document.querySelector('#bar input').addEventListener('focus',e=>{const n=e.target.cloneNode();n.addEventListener('input',()=>{document.title='typed:'+n.value});
document.getElementById('bar').replaceChildren(n);n.focus();},{once:true});</script>`;

test('Outlook: a search box the page replaces when it gets focus is typed into anyway (the new box, once)',async t=>{
  const o=await open(t,SWAPS_ON_FOCUS);if(!o)return;
  const s=await snapshot(o.page);
  const r=await o.act(s,[{kind:'fill',control:by(s,'Search'),value:'Alabama'}],'page');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.page.locator('#bar input').inputValue(),'Alabama');
  assert.equal(await o.page.locator('input').count(),1,'one box, holding the whole entry once');
});

test('Outlook: the same box with an owner-reviewed (exact) step is also typed into',async t=>{
  const o=await open(t,SWAPS_ON_FOCUS);if(!o)return;
  const s=await snapshot(o.page);
  const r=await o.act(s,[{kind:'fill',control:by(s,'Search'),value:'Alabama'}]);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(await o.page.locator('#bar input').inputValue(),'Alabama');
});

test('a box that keeps being replaced is given up on after three tries, as "page changed", never typed twice',async t=>{
  const o=await open(t,`<div id="bar"><input aria-label="Search"></div><script>
    const swap=e=>{const n=e.target.cloneNode();n.addEventListener('focus',swap);document.getElementById('bar').replaceChildren(n);};
    document.querySelector('#bar input').addEventListener('focus',swap);</script>`);if(!o)return;
  const s=await snapshot(o.page);
  const r=await o.act(s,[{kind:'fill',control:by(s,'Search'),value:'Alabama'}],'page');
  assert.equal(r.ok,false);assert.equal(r.reason,'page_changed');
  assert.notEqual(await o.page.locator('#bar input').inputValue(),'AlabamaAlabama');
});

test('what may be repeated after a rebuilt control: only what cannot happen twice',()=>{
  const {retryRebuilt}=require('./runner.cjs');
  const gone=new Error('elementHandle.click: Element is not attached to the DOM');
  assert.equal(retryRebuilt(gone,{kind:'click'},true,0),true,'the check before a click failed: nothing was pressed');
  assert.equal(retryRebuilt(gone,{kind:'click'},false,0),false,'a click that may have been pressed is never repeated');
  assert.equal(retryRebuilt(gone,{kind:'fill'},false,1),true,'typing replaces the whole value');
  assert.equal(retryRebuilt(gone,{kind:'fill'},false,2),false,'three tries at most');
  assert.equal(retryRebuilt(gone,{kind:'select',control:{tag:'select'}},false,0),true);
  assert.equal(retryRebuilt(gone,{kind:'select',control:{tag:'div',role:'combobox'}},false,0),false,'a custom dropdown presses keys: not repeated');
  assert.equal(retryRebuilt(new Error('Control changed'),{kind:'fill'},true,0),false,'a control that is really gone is not retried');
  assert.equal(retryRebuilt(new Error('Timeout 15000ms exceeded'),{kind:'click'},true,0),false);
  assert.equal(retryRebuilt(new Error('Control changed: the element is no longer on the page'),{kind:'click'},true,0),true);
});

test('a driver that cannot finish answers before the machine ends it: stage, and whether anything reached the page',async t=>{
  if(typeof pw.chromium?.connectOverCDP!=='function'){t.skip('no real driver library on this machine');return;}
  // A "browser" that accepts the connection and never answers: the driver waits in its connect stage.
  const net=require('node:net');const held=[];
  const server=net.createServer(c=>held.push(c));await new Promise(r=>server.listen(0,'127.0.0.1',r));
  try{
    const started=Date.now();
    const p=spawn(process.execPath,[path.join(__dirname,'runner.cjs')],{env:{...process.env,PROCURATOR_DRIVER_WATCHDOG_MS:'1500'}});
    let out='';p.stdout.on('data',c=>out+=c);
    p.stdin.end(JSON.stringify({connectUrl:'http://127.0.0.1:'+server.address().port,operation:'act',practice:true,expected_mode:'page',expected_page:'x',steps:[{kind:'click',control:{label:'Send'}}]}));
    const code=await new Promise(r=>p.on('exit',r));
    const last=JSON.parse(out.trim().split('\n').at(-1));
    assert.ok(Date.now()-started<8000,'it answered in seconds, not when the machine killed it');
    assert.equal(code,3);
    assert.deepEqual([last.ok,last.kind,last.error_stage,last.error_type,last.reason],[false,'not_dispatched','connect','timeout','page_slow']);
  }finally{for(const c of held)c.destroy();server.close();}
});
