// 0.45.8 (web 0.55.0, Phase 6 release 4.4): a form's entries and the button that sends them can be one approved action. The driver
// reports which form each control is in, and presses the button only if every entry was confirmed on the page.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.typesend.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,digest}=require('./runner.cjs');

const PAGE=swallow=>'<title>Shop</title><h1>Newsletter</h1>'+
  '<form action="/search"><input type="search" aria-label="Search the shop"><button type="submit">Search</button></form>'+
  '<form action="/subscribe"><input type="email" aria-label="Email address"'+(swallow?' oninput="this.value=\'\'"':'')+'><button type="submit">Subscribe</button></form>';
async function lab(t,swallow=false){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}});const posts=[];
  await context.route('https://www.example-shop.com/**',r=>{const u=new URL(r.request().url());
    if(u.pathname==='/subscribe'){posts.push(u.search);return r.fulfill({contentType:'text/html',body:'<title>Thanks</title><p>Thanks for subscribing</p>'});}
    r.fulfill({contentType:'text/html',body:PAGE(swallow)});});
  const page=await context.newPage();await page.goto('https://www.example-shop.com/news');
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const base={connectUrl:'unused',origin:'https://www.example-shop.com',url:'https://www.example-shop.com/news',proto:37,relaxed:true};
  const r=await run({...base,operation:'snapshot',wait_seconds:0},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  return {page,connect,base,posts,snap:r.snapshot};
}
const by=(s,label)=>s.controls.find(c=>c.label===label);
test('each control says which form it is in',async t=>{
  const {snap}=await lab(t);
  assert.equal(by(snap,'Search the shop').form,0);assert.equal(by(snap,'Search').form,0);
  assert.equal(by(snap,'Email address').form,1);assert.equal(by(snap,'Subscribe').form,1);
  assert.equal(by(snap,'Subscribe').form_action,'https://www.example-shop.com/subscribe');
});
test('the entry is typed and its button pressed in one action',async t=>{
  const {page,connect,base,posts,snap}=await lab(t);
  const r=await run({...base,operation:'act',expected:digest(snap),steps:[{kind:'fill',control:by(snap,'Email address'),value:'jane@example.com'},{kind:'click',control:by(snap,'Subscribe')}]},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.match(page.url(),/\/subscribe/);assert.equal(posts.length,1);
});
test('an entry that did not take holds the send: nothing is submitted',async t=>{
  const {page,connect,base,posts,snap}=await lab(t,true);
  const r=await run({...base,operation:'act',expected:digest(snap),steps:[{kind:'fill',control:by(snap,'Email address'),value:'jane@example.com'},{kind:'click',control:by(snap,'Subscribe')}]},()=>{},connect);
  assert.equal(r.ok,false);assert.equal(r.kind,'fields_incomplete',JSON.stringify(r).slice(0,300));assert.equal(r.send_held,true);
  assert.equal(r.fills[0].ok,false);assert.equal(posts.length,0);assert.match(page.url(),/\/news$/);
});
