// The narrow layout and the driver, as they really behave (rewritten in 0.57.9).
//
// 0.57.8 shipped this file with tests that kept ONE browser connection open across operations. They passed, and the release notes
// said a site on the narrow layout "is sized once and stays". The second ALDI recording (Dec 13, on 0.57.8) showed otherwise: 116
// narrow-strip spells in 31 minutes. The home worker and the cloud lane start one driver process per operation; each connects to the
// browser, and the narrow layout is an emulation that ends with that connection. So every operation on such a site resizes the page
// twice (full width -> 412 -> full width), whatever the server names. These tests run the driver the way the worker does: as its own
// process, over the browser's debugging port. Since 0.57.9 the server puts no site on the narrow layout by itself
// (web/broker.py NARROW_TRIALS, web/test_0579_steps.py); only the owner's /webview SITE mobile does.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.layout0578.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {spawn,spawnSync}=require('node:child_process');
const http=require('node:http'),path=require('node:path'),os=require('node:os'),fs=require('node:fs');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');

const PAGE='<title>Shop</title><meta name="viewport" content="width=device-width"><h1>Groceries</h1><button>Add to cart</button>'+
  '<script>window.__sizes=[innerWidth];addEventListener("resize",()=>__sizes.push(innerWidth));</script>';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function lab(t){
  const srv=http.createServer((q,r)=>{r.setHeader('content-type','text/html');r.end(PAGE);});
  await new Promise(r=>srv.listen(0,'127.0.0.1',r));const web=srv.address().port;
  const port=9400+Math.floor(Math.random()*400),prof=fs.mkdtempSync(path.join(os.tmpdir(),'layout-'));
  const chrome=spawn(process.env.PROCURATOR_TEST_CHROME,['--headless=new','--no-sandbox','--remote-debugging-port='+port,'--user-data-dir='+prof,'--window-size=1280,800','http://127.0.0.1:'+web+'/store'],{stdio:'ignore'});
  t.after(()=>{try{chrome.kill();}catch{}srv.close();try{fs.rmSync(prof,{recursive:true,force:true});}catch{}});
  const cdp='http://127.0.0.1:'+port;
  for(let i=0;i<40;i++){try{const b=await chromium.connectOverCDP(cdp);const p=b.contexts()[0]?.pages()[0];if(p&&/Shop/.test(await p.title())){await b.close();break;}await b.close();}catch{}await sleep(250);}
  // One driver process for one operation, as browser_worker.py runs it.
  const op=(operation,extra={})=>{
    const r=spawnSync(process.execPath,[path.join(__dirname,'runner.cjs')],{input:JSON.stringify({connectUrl:cdp,operation,practice:false,origin:'http://127.0.0.1:'+web,url:'http://127.0.0.1:'+web+'/store',wait_seconds:0,proto:38,...extra}),encoding:'utf8',timeout:60000,env:process.env});
    let last=null;for(const l of String(r.stdout||'').split('\n')){try{const j=JSON.parse(l);if(j&&typeof j==='object'&&'ok' in j)last=j;}catch{}}
    assert.equal(last&&last.ok,true,operation+': '+String(r.stdout||'').slice(-300)+String(r.stderr||'').slice(-200));
  };
  const sizes=async()=>{const b=await chromium.connectOverCDP(cdp);const p=b.contexts()[0].pages()[0];const v=await p.evaluate(()=>({now:innerWidth,seen:window.__sizes.filter((w,i,a)=>i===0||w!==a[i-1])}));await b.close();return v;};
  return {op,sizes};
}
const M={viewport:'mobile'};
test('the narrow layout ends with each operation: three operations that all name it resize the page six times',async t=>{
  const {op,sizes}=await lab(t);
  op('snapshot',M);op('screenshot',M);op('snapshot',M);
  assert.deepEqual(await sizes(),{now:1280,seen:[1280,412,1280,412,1280,412,1280]});
});
test('a site at full width is never resized',async t=>{
  const {op,sizes}=await lab(t);
  op('snapshot');op('screenshot');op('snapshot');
  assert.deepEqual(await sizes(),{now:1280,seen:[1280]});
});
