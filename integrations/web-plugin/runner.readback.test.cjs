// 0.45.9 (web 0.55.1, R3-A): an entry whose value cannot be read back after typing is NOT confirmed. Until 0.45.9 an unreadable
// field counted as confirmed, so a combined type-then-send could press the button with an entry nobody saw.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.readback.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const chrome=process.env.PROCURATOR_TEST_CHROME,pw=process.env.PROCURATOR_PLAYWRIGHT_PATH;
const {run,digest}=require('./runner.cjs');

// A page that re-renders its e-mail box as soon as something is typed in it (frameworks do this): the box typed into is replaced
// by an element that is not an input, so its value cannot be read back, and the form would send without it.
const PAGE='<title>Shop</title><h1>Newsletter</h1>'+
  '<form action="/subscribe"><input type="email" name="email" aria-label="Email address"><button type="submit">Subscribe</button></form>'+
  '<script>const i=document.querySelector("input");i.addEventListener("input",()=>{if(i.__done)return;i.__done=true;'+
  'const d=document.createElement("div");for(const a of i.attributes)d.setAttribute(a.name,a.value);i.replaceWith(d);});</script>';

test('an entry that cannot be read back holds the send: nothing is submitted',{skip:!(chrome&&pw)&&'needs Chrome'},async t=>{
  const {chromium}=require(pw);
  const browser=await chromium.launch({executablePath:chrome,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}});const posts=[];
  await context.route('https://www.example-shop.com/**',r=>{const u=new URL(r.request().url());
    if(u.pathname==='/subscribe'){posts.push(u.search);return r.fulfill({contentType:'text/html',body:'<title>Thanks</title>'});}
    r.fulfill({contentType:'text/html',body:PAGE});});
  const page=await context.newPage();await page.goto('https://www.example-shop.com/news');
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const base={connectUrl:'unused',origin:'https://www.example-shop.com',url:'https://www.example-shop.com/news',proto:37,relaxed:true};
  const s=await run({...base,operation:'snapshot',wait_seconds:0},()=>{},connect);
  assert.equal(s.ok,true,JSON.stringify(s).slice(0,300));
  const by=label=>s.snapshot.controls.find(c=>c.label===label);
  const r=await run({...base,operation:'act',expected:digest(s.snapshot),steps:[{kind:'fill',control:by('Email address'),value:'jane@example.com'},{kind:'click',control:by('Subscribe')}]},()=>{},connect);
  assert.equal(r.ok,false,JSON.stringify(r).slice(0,300));
  assert.equal(r.kind,'fields_incomplete',JSON.stringify(r).slice(0,300));assert.equal(r.send_held,true);
  assert.ok((r.fills||[]).every(f=>f.ok!==true),JSON.stringify(r.fills));   // nothing typed counts as confirmed (the box became a non-input)
  assert.equal(posts.length,0);assert.match(page.url(),/\/news$/);
});
