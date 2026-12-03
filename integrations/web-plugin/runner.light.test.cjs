// 0.45.8 (web 0.55.0, Phase 6 release 4.2): after a read that did not complete, the server asks for a LIGHT read. It leaves out
// embedded frames and hour grids (the slow parts on heavy pages) and marks itself; an ordinary read is unchanged.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.light.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run}=require('./runner.cjs');

const PAGE='<title>Shop</title><h1>Order page</h1><button>Add to cart</button>'+
  '<iframe src="https://www.example-shop.com/frame" style="width:600px;height:200px"></iframe>';
const FRAME='<p>Inside the embedded frame</p><button>Frame button</button>';
async function lab(t){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}});
  await context.route('https://www.example-shop.com/**',r=>r.fulfill({contentType:'text/html',body:new URL(r.request().url()).pathname==='/frame'?FRAME:PAGE}));
  const page=await context.newPage();await page.goto('https://www.example-shop.com/order');
  await page.frameLocator('iframe').locator('text=Inside the embedded frame').waitFor();
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  return {connect,base:{connectUrl:'unused',origin:'https://www.example-shop.com',url:'https://www.example-shop.com/order',operation:'snapshot',wait_seconds:0}};
}
test('an ordinary read includes the embedded frame',async t=>{
  const {connect,base}=await lab(t);
  const r=await run(base,()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.match(r.snapshot.text,/Inside the embedded frame/);assert.ok(r.snapshot.controls.some(c=>c.label==='Frame button'));
  assert.equal(r.snapshot.light_read,undefined);
});
test('a light read leaves the frame out, keeps the page, and says so',async t=>{
  const {connect,base}=await lab(t);
  const r=await run({...base,light:true},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(r.snapshot.light_read,true);
  assert.match(r.snapshot.text,/Order page/);assert.ok(r.snapshot.controls.some(c=>c.label==='Add to cart'));
  assert.doesNotMatch(r.snapshot.text,/Inside the embedded frame/);assert.equal(r.snapshot.controls.some(c=>c.label==='Frame button'),false);
});
