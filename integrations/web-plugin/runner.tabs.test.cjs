// 0.43.0 (web 0.51.19, Nov 28, MyChart Central on the Mac): tabs, phase 1. A shared sign-in site's home lists the owner's health
// systems; opening one starts a NEW TAB on that system's website with a one-time ticket that signs the tab in. Before: the driver
// read the tab's address and closed it, so the ticket was spent for nothing. Now, when the server asks (adopt_tabs), the tab is
// kept and named; later steps run in the tab the server names (input.tab). Step 0 on real Chrome (Nov 28): Chrome names the
// opening tab for target=_blank, rel=noopener, window.open and window.open(...,'noopener') alike.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.tabs.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest}=require('./runner.cjs');

const HOME=`<title>Shared ID</title><h1>Linked organisations</h1>
<button onclick="window.open('https://chart.lakeside-health.org/sso?ticket=T1','_blank','noopener')">Lakeside Health System</button>
<button onclick="window.open('https://chart.lakeside-health.org/sso?ticket=T2');window.open('https://ads.example-ads.com/x')">Two at once</button>`;
async function lab(t){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--disable-popup-blocking']});t.after(()=>browser.close());
  const context=await browser.newContext();const used=new Set();
  await context.route('https://central.example-id.org/**',route=>route.fulfill({contentType:'text/html',body:HOME}));
  await context.route('https://ads.example-ads.com/**',route=>route.fulfill({contentType:'text/html',body:'<title>Ad</title>'}));
  // A ticket signs in once: the first load of /sso?ticket=… lands on the signed-in home; any later load of /Home shows the sign-in form.
  let session=false;
  await context.route('https://chart.lakeside-health.org/**',route=>{const u=new URL(route.request().url());
    if(u.pathname==='/sso'){const k=u.searchParams.get('ticket');const fresh=!used.has(k);used.add(k);
      return route.fulfill({contentType:'text/html',body:fresh?'<title>Lakeside</title><h1>Welcome back</h1><a href="/out">Log out</a><a href="/results">Test results</a>':'<title>Lakeside</title><h1>Log in</h1><input type="password">'});}
    route.fulfill({contentType:'text/html',body:'<title>Lakeside</title><h1>'+u.pathname.slice(1)+' page</h1><a href="/out">Log out</a>'});});
  const page=await context.newPage();await page.goto('https://central.example-id.org/app/home');
  const base={connectUrl:'unused',origin:'https://central.example-id.org',site_domain:'example-id.org',url:'https://central.example-id.org/app/home'};
  const there={connectUrl:'unused',origin:'https://chart.lakeside-health.org',site_domain:'lakeside-health.org',url:'https://chart.lakeside-health.org/Home'};
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const click=async(label,more={})=>{const before=await snapshot(page);const control=before.controls.find(c=>c.label===label);assert(control,label+' on the page');
    return run({...base,operation:'act',expected:digest(before),steps:[{kind:'click',control}],...more},()=>{},connect);};
  return {context,page,click,connect,base,there};
}
test('a tab the click opened on another website is kept and named; the next read runs in it, still signed in by its one-time ticket',async t=>{
  const {context,page,click,connect,there}=await lab(t);
  const r=await click('Lakeside Health System',{adopt_tabs:true});
  assert.equal(r.kind,'left_site',JSON.stringify(r).slice(0,300));assert.equal(r.tab_kept,true);assert.match(r.tab,/^[A-Za-z0-9]{8,64}$/);
  assert.equal(r.host,'chart.lakeside-health.org');assert.equal(r.new_tab,true);
  assert.equal(context.pages().length,2,'the tab stays open');assert.equal(page.url(),'https://central.example-id.org/app/home');
  const s=await run({...there,operation:'snapshot',tab:r.tab},()=>{},connect);
  assert.equal(s.ok,true,JSON.stringify(s).slice(0,300));assert.match(s.snapshot.text,/Welcome back/,'the ticket was not spent twice');
  assert.ok(s.snapshot.controls.some(c=>c.label==='Log out'));
  // a step in that tab
  const link=s.snapshot.controls.find(c=>c.label==='Test results');
  const a=await run({...there,operation:'act',tab:r.tab,expected:digest(s.snapshot),steps:[{kind:'click',control:link}],adopt_tabs:true},()=>{},connect);
  assert.equal(a.ok,true,JSON.stringify(a).slice(0,300));assert.match(a.snapshot.text,/results page/);
  assert.equal(page.url(),'https://central.example-id.org/app/home','the opening tab was not touched');
});
test('without the server asking, the tab is closed as before',async t=>{
  const {context,click}=await lab(t);
  const r=await click('Lakeside Health System');
  assert.equal(r.kind,'left_site');assert.equal(r.tab_kept,undefined);assert.equal(context.pages().length,1);
});
test('two tabs from one click: the first is kept, the other closed',async t=>{
  const {context,click}=await lab(t);
  const r=await click('Two at once',{adopt_tabs:true});
  assert.equal(r.tab_kept,true,JSON.stringify(r).slice(0,300));assert.equal(context.pages().length,2);
  assert.ok(context.pages().some(p=>p.url().startsWith('https://chart.lakeside-health.org/')));assert.ok(!context.pages().some(p=>p.url().includes('example-ads')));
});
test('tabs lists the open tabs without their query and closes the one named; a named tab that is gone is said so',async t=>{
  const {context,click,connect,base,there}=await lab(t);
  const r=await click('Lakeside Health System',{adopt_tabs:true});
  const list=await run({...base,operation:'tabs'},()=>{},connect);
  assert.equal(list.ok,true);assert.equal(list.tabs.length,2);
  const kept=list.tabs.find(x=>x.tab===r.tab);assert.equal(kept.url,'https://chart.lakeside-health.org/sso','no ticket in the list');assert.ok(kept.opener);
  const closed=await run({...base,operation:'tabs',close:[r.tab]},()=>{},connect);
  assert.deepEqual(closed.closed,[r.tab]);assert.equal(context.pages().length,1);
  const gone=await run({...there,operation:'snapshot',tab:r.tab},()=>{},connect);
  assert.equal(gone.ok,false);assert.equal(gone.kind,'tab_gone');
});
