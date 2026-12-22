// 0.48.0 (web 0.59.0, speed S5): a press that opens a tab on the same website, in a REAL Chrome, against a small local website.
//
// Batch S page s6 on every machine (Dec 19-20): after a press opened a same-site tab, the driver read the tab's address every
// 400 ms until it read the same three times (1.6 s, even when the tab had loaded at once), then closed it, loaded the address in
// the task's tab, and waited a fixed 200 ms more. A same-site tab's address now has to read the same three times 100 ms apart,
// and the task's tab then waits for that page's own data (S3). A tab on another website keeps the 400 ms rule.
//  1. a same-site tab whose page loads its data 0.8 s later: the step returns on that page, with the data, in under 2.6 s (S2/S3: 3.6 s);
//  2. a same-site tab that moves itself to another page of the site: the step ends on the page it moved to;
//  3. a same-site tab that moves itself to another website at once: the step says left_site with that address, as before;
//  4. a tab opened straight on another website: left_site with its address, as before.
// On the S2/S3 driver, test 1 fails (too slow); 2-4 pass on both (they guard against reading the address too soon).
require('./driver-test-env.cjs');
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {snapshot,run,pageKey}=require('./runner.cjs');

const results=other=>`<main><h1>Results</h1>
  <button id="a">View listing</button><button id="b">View moving listing</button><button id="c">View partner listing</button><button id="d">Partner site</button></main><script>
  const ask=(ms)=>fetch('/data?ms='+ms).then(r=>r.text());
  document.getElementById('a').onclick=()=>ask(200).then(()=>window.open('/listing'));
  document.getElementById('b').onclick=()=>ask(200).then(()=>window.open('/moving'));
  document.getElementById('c').onclick=()=>ask(200).then(()=>window.open('/away'));
  document.getElementById('d').onclick=()=>window.open('${other}/partner');</script>`;
const PAGES=other=>({
  '/results':results(other),
  '/listing':`<main><h1>Listing</h1><p id="p">Loading price…</p></main><script>
    fetch('/data?ms=800').then(r=>r.text()).then(t=>{document.getElementById('p').textContent=t;});</script>`,
  '/moving':`<main><h1>One moment</h1></main><script>setTimeout(()=>location.replace('/final'),60);</script>`,
  '/final':`<main><h1>Final listing</h1><p>Price: $12.50</p></main>`,
  '/away':`<main><h1>Leaving</h1></main><script>setTimeout(()=>location.replace('${other}/partner'),60);</script>`,
  '/partner':`<main><h1>Partner</h1></main>`,
});

async function server(t,pages){
  const s=http.createServer((req,res)=>{
    const u=new URL(req.url,'http://x');
    if(u.pathname==='/data'){const ms=Math.min(30000,Number(u.searchParams.get('ms'))||0);
      const timer=setTimeout(()=>{res.writeHead(200,{'content-type':'text/plain'});res.end('Price: $12.50');},ms);req.on('close',()=>clearTimeout(timer));return;}
    const body=pages()[u.pathname];
    if(!body){res.writeHead(404);res.end();return;}
    res.writeHead(200,{'content-type':'text/html; charset=utf-8'});res.end('<!doctype html><title>Lab</title>'+body);
  });
  await new Promise(r=>s.listen(0,'127.0.0.1',r));
  t.after(()=>{s.closeAllConnections?.();s.close();});
  return 'http://127.0.0.1:'+s.address().port;
}
async function setup(t){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let b;
  try{b=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>b.close());
  let other='';
  const base=await server(t,()=>PAGES(other));
  other=(await server(t,()=>PAGES(base))).replace('127.0.0.1','localhost');   // another website: another host and port
  const context=await b.newContext(),page=await context.newPage();
  await page.goto(base+'/results');
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  return {base,other,context,page,connect};
}
async function press(o,label){
  const at={};
  const ctl=(await snapshot(o.page,{find:''})).controls.find(c=>c.label===label);
  assert.ok(ctl,'the button is on the page: '+label);
  const out=await run({connectUrl:'unused',operation:'act',origin:o.base,expected_mode:'page',expected_page:pageKey(o.base+'/results'),steps:[{kind:'click',control:ctl}]},
    e=>{if(e.event==='phase')at[e.stage]=Date.now();},o.connect);
  return {out,ms:Date.now()-(at.action||Date.now())};
}
const after=out=>out?.after||out?.snapshot||{};

test('a same-site tab whose page loads its data 0.8 s later: the step returns on that page, with the data, in under 2.6 s',async t=>{
  const o=await setup(t);if(!o)return;
  const {out,ms}=await press(o,'View listing');
  t.diagnostic('press, tab and read after '+ms+' ms');
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.match(String(after(out).url),/\/listing$/);
  assert.match(String(after(out).text),/Price: \$12\.50/,'the listing is read with its data, not "Loading price…"');
  assert.ok(ms<2600,'press, tab and read after: '+ms+' ms (0.58.5: 1.6 s of address checks and 0.2 s of fixed sleep on top)');
  assert.equal(o.context.pages().filter(p=>!p.isClosed()).length,1,'the tab was closed');
});

test('a same-site tab that moves itself to another page of the site: the step ends on the page it moved to',async t=>{
  const o=await setup(t);if(!o)return;
  const {out}=await press(o,'View moving listing');
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.match(String(after(out).url),/\/final$/);
});

test('a same-site tab that moves itself to another website at once: left_site with that address, as before',async t=>{
  const o=await setup(t);if(!o)return;
  const {out}=await press(o,'View partner listing');
  assert.equal(out.kind,'left_site',JSON.stringify(out).slice(0,300));
  assert.equal(out.url,o.other+'/partner');
  assert.match(o.page.url(),/\/results$/,'the task tab stayed where it was');
});

test('a tab opened on another website: left_site with its address, as before',async t=>{
  const o=await setup(t);if(!o)return;
  const {out}=await press(o,'Partner site');
  assert.equal(out.kind,'left_site',JSON.stringify(out).slice(0,300));
  assert.equal(out.url,o.other+'/partner');
  assert.equal(out.new_tab,true);
});
