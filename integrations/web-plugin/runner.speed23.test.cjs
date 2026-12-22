// 0.48.0 (web 0.59.0, speed S2 and S3): how long the driver waits, in a REAL Chrome, against a small local website.
//
// Batch S, on the cloud, the Mac and the PC (Dec 19-20): every action carried about 0.55 s of fixed sleeps (S2), and the open
// read the page before its own data came: it settled on network idle or 1 s of calm, at most 2.5 s (S3). These tests hold both
// sides of the change: the waits are shorter, and the driver still waits for what a page is really doing.
//  S3 the open: data that comes 4 s after the page is read with the data; a page with a beacon opens without waiting it out;
//     a page still waiting at the cap is read anyway and says so (pending, only for a server that asks with proto 39).
//  S3 a plain read: requests the page started since the driver attached are waited for (pageWait).
//  S2 an action: a press on a page that answers at once returns fast; a press whose request takes 3 s, or starts 120 ms after
//     the press, still returns with the answer drawn; typing into a box that waits for a pause in typing still sees its answer;
//     a press that loads a new page returns with that page's own data.
// On the 0.58.5 / S4 driver, the 4 s data, pending, pageWait and fast-press tests fail; the beacon test and the three
// still-waits tests pass on both (they guard against waiting too little, or for the wrong things).
require('./driver-test-env.cjs');
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {snapshot,run,pageKey,pageWait,trackPage,PROTO_PENDING}=require('./runner.cjs');

const PAGES={
  '/late':`<main><h1>Lamp</h1><p id="price">Loading price…</p></main><script>
    fetch('/data?ms=4000').then(r=>r.text()).then(t=>{document.getElementById('price').textContent=t;});</script>`,
  '/beacon':`<main><h1>Store</h1><p>Every lamp, every day.</p><button>Add to cart</button></main><script>
    setInterval(()=>fetch('/ping',{method:'POST',body:'1',keepalive:true}).catch(()=>{}),700);</script>`,
  '/never':`<main><h1>Orders</h1><p id="s">Loading…</p></main><script>
    fetch('/data?ms=4500').then(r=>r.text()).then(t=>{document.getElementById('s').textContent=t;return fetch('/data?ms=20000');}).catch(()=>{});</script>`,
  '/static':`<main><h1>Filters</h1><button id="b">Matte finish</button><p id="out">none</p></main><script>
    document.getElementById('b').onclick=()=>{document.getElementById('out').textContent='Matte finish chosen';};</script>`,
  '/slow-click':`<main><h1>Results</h1><button id="b">Show results</button><p id="out">none</p></main><script>
    document.getElementById('b').onclick=()=>fetch('/data?ms=3000').then(r=>r.text()).then(t=>{document.getElementById('out').textContent=t;});</script>`,
  '/late-click':`<main><h1>Results</h1><button id="b">Show results</button><p id="out">none</p></main><script>
    document.getElementById('b').onclick=()=>setTimeout(()=>fetch('/data?ms=150').then(r=>r.text()).then(t=>{document.getElementById('out').textContent=t;}),120);</script>`,
  '/go':`<main><h1>Account</h1><a href="/orders">My orders</a></main>`,
  '/orders':`<main><h1>Orders</h1><p id="s">Loading orders…</p></main><script>
    fetch('/data?ms=1500').then(r=>r.text()).then(t=>{document.getElementById('s').textContent=t;});</script>`,
  '/typing':`<main><h1>Search</h1><label>City <input id="q"></label><ul id="list"></ul></main><script>
    let t=null;document.getElementById('q').addEventListener('input',e=>{clearTimeout(t);t=setTimeout(()=>fetch('/data?ms=200').then(r=>r.text())
      .then(x=>{document.getElementById('list').innerHTML='<li>'+x+'</li>';}),300);});</script>`,
};

async function site(t){
  const server=http.createServer((req,res)=>{
    const u=new URL(req.url,'http://x');
    if(u.pathname==='/data'){const ms=Math.min(30000,Number(u.searchParams.get('ms'))||0);
      const timer=setTimeout(()=>{res.writeHead(200,{'content-type':'text/plain'});res.end('Price: $12.50');},ms);req.on('close',()=>clearTimeout(timer));return;}
    if(u.pathname==='/ping'){res.writeHead(204);res.end();return;}
    const body=PAGES[u.pathname];
    if(!body){res.writeHead(404);res.end();return;}
    res.writeHead(200,{'content-type':'text/html; charset=utf-8'});res.end('<!doctype html><title>Lab</title>'+body);
  });
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  t.after(()=>{server.closeAllConnections?.();server.close();});
  return 'http://127.0.0.1:'+server.address().port;
}

async function browser(t){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let b;
  try{b=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>b.close());
  const context=await b.newContext(),page=await context.newPage();
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  return {context,page,connect};
}

// the open, as the server asks for it; returns the answer and how long the driver waited for the page (from the navigation to the read)
async function open(b,base,path,proto=PROTO_PENDING){
  const events=[],at={};
  const out=await run({connectUrl:'unused',operation:'init',url:base+path,origin:base,proto},e=>{events.push(e);if(e.event==='phase')at[e.stage]=Date.now();},b.connect);
  return {out,waited:(at.snapshot_before||0)-(at.read_navigation||0)};
}
// one press or entry, with the action and the read after it timed
async function act(b,base,path,step){
  const at={};
  const ctl=(await snapshot(b.page,{find:''})).controls.find(c=>c.label===step.label||c.name===step.label);
  assert.ok(ctl,'the control is on the page: '+step.label);
  const {label,...rest}=step;
  const out=await run({connectUrl:'unused',operation:'act',origin:base,expected_mode:'page',expected_page:pageKey(base+path),steps:[{...rest,control:ctl}]},
    e=>{if(e.event==='phase')at[e.stage]=Date.now();},b.connect);
  return {out,ms:Date.now()-(at.action||Date.now())};
}
const text=out=>String(out?.snapshot?.text||out?.after?.text||out?.result?.after?.text||JSON.stringify(out));

test('S3: data that comes 4 s after the page is in the open\'s read',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  const {out,waited}=await open(b,base,'/late');
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.match(text(out),/Price: \$12\.50/,'the price is in the read (0.58.5: "Loading price…", read at 2.5 s)');
  t.diagnostic('open waited '+waited+' ms');
  assert.ok(waited<6500,'and no longer than the data took, plus a short calm: '+waited+' ms');
  assert.equal(out.snapshot.pending,undefined);
});

test('S3: a page that sends a beacon every 0.7 s opens without waiting the beacons out',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  const {out,waited}=await open(b,base,'/beacon');
  assert.equal(out.ok,true);
  assert.match(text(out),/Every lamp, every day/);
  t.diagnostic('open waited '+waited+' ms');
  assert.ok(waited<1000,'the open waited '+waited+' ms (0.58.5: network idle or 1 s of calm)');
});

test('S3: a page still waiting for its own data at the cap is read anyway, and says so to a server that asks',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  const {out,waited}=await open(b,base,'/never');
  assert.equal(out.ok,true);
  assert.match(text(out),/Price: \$12\.50/,'what did come is read');
  t.diagnostic('open waited '+waited+' ms');
  assert.ok(waited>=7500&&waited<10500,'it waited up to the cap (8 s): '+waited+' ms');
  assert.equal(out.snapshot.pending?.requests,1,JSON.stringify(out.snapshot.pending));
  assert.ok(out.snapshot.pending.oldest_ms<5000);
  assert.match(out.snapshot.pending.note,/still waiting for its own data/);
  const older=await open(b,base,'/never',38);
  assert.equal(older.out.snapshot.pending,undefined,'an older server (proto 38) gets the read exactly as before');
});

test('S3: pageWait waits for a request the page started after the driver attached, and reports one still out at its cap',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  await b.page.goto(base+'/static');trackPage(b.page);
  await b.page.evaluate(()=>{fetch('/data?ms=1200').then(r=>r.text()).then(x=>{document.getElementById('out').textContent=x;});});
  let t0=Date.now();
  assert.equal(await pageWait(b.page,Date.now()-2000,4000,150),null);
  assert.ok(Date.now()-t0>=1000,'waited for the answer');
  assert.equal(await b.page.textContent('#out'),'Price: $12.50');
  await b.page.evaluate(()=>{fetch('/data?ms=20000').catch(()=>{});});
  t0=Date.now();const left=await pageWait(b.page,Date.now()-2000,800,150);
  assert.equal(left?.requests,1);assert.ok(Date.now()-t0<1600,'and stopped at its cap');
});

test('S2: a press on a page that answers at once: the action and the read after it take under 0.45 s',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  await b.page.goto(base+'/static');await b.page.waitForTimeout(700);
  const {out,ms}=await act(b,base,'/static',{kind:'click',label:'Matte finish'});
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.equal(await b.page.textContent('#out'),'Matte finish chosen');
  t.diagnostic('action and read after '+ms+' ms');
  assert.ok(ms<450,'action and read after: '+ms+' ms (0.58.5: 0.55 s of sleeps alone)');
});

test('S2: a press whose request takes 3 s still returns with the answer drawn',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  await b.page.goto(base+'/slow-click');
  const {out,ms}=await act(b,base,'/slow-click',{kind:'click',label:'Show results'});
  assert.equal(out.ok,true);
  assert.match(text(out),/Price: \$12\.50/,'the answer is in the read after the press');
  t.diagnostic('action and read after '+ms+' ms');
  assert.ok(ms>=2900,'it waited for the request: '+ms+' ms');
});

test('S2: a press that asks the site 120 ms later still returns with the answer drawn',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  await b.page.goto(base+'/late-click');
  const {out}=await act(b,base,'/late-click',{kind:'click',label:'Show results'});
  assert.equal(out.ok,true);
  assert.match(text(out),/Price: \$12\.50/);
});

test('S2: typing into a box that waits for a pause in typing still sees its answer',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  await b.page.goto(base+'/typing');
  const {out}=await act(b,base,'/typing',{kind:'fill',label:'City',value:'Miami'});
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.match(text(out),/Price: \$12\.50/,'the suggestion drawn after the 300 ms pause is in the read');
});

test('S2: a press that loads a new page returns with that page\'s own data (1.5 s after it loads)',async t=>{
  const b=await browser(t);if(!b)return;const base=await site(t);
  await b.page.goto(base+'/go');
  const {out,ms}=await act(b,base,'/go',{kind:'click',label:'My orders'});
  t.diagnostic('action and read after '+ms+' ms');
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.match(text(out),/Price: \$12\.50/,'the new page is read with its data, not "Loading orders…"');
});
