// 0.51.5 (Nov 23, FirstUp "Pay Stubs/W-2"): links that open a new tab, or that take the tab to another website.
// Before: a new tab was never looked at (the click "did nothing"), and a link to another site threw "Origin changed after action".
// Now: a same-site new tab is followed in the task's own tab; another website comes back as left_site with the address it reached.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.leftsite.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest}=require('./runner.cjs');

const HOME=`<title>FirstUp</title><h1>Work</h1>
<a href="https://payroll.example-pay.com/sso?to=stubs" target="_blank">Pay Stubs/W-2</a>
<a href="/learning" target="_blank">Learning Center</a>
<a href="https://payroll.example-pay.com/w2">Tax forms here</a>
<a href="/benefits">Benefits</a>
<button onclick="window.open('https://www.onfirstup.com/news','_blank')">News</button>`;
async function lab(t){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext();
  await context.route('https://www.onfirstup.com/**',route=>{const p=new URL(route.request().url()).pathname;
    route.fulfill({contentType:'text/html',body:p==='/'?HOME:`<title>${p.slice(1)}</title><h1>${p.slice(1)} page</h1>`});});
  // The payroll site signs in through a redirect first, the way an SSO hop does, before it settles on its own page.
  await context.route('https://payroll.example-pay.com/**',route=>{const u=new URL(route.request().url());
    if(u.pathname==='/sso')return route.fulfill({status:302,headers:{location:'https://payroll.example-pay.com/'+u.searchParams.get('to')}});
    route.fulfill({contentType:'text/html',body:'<title>Payroll</title><h1>Pay statements</h1>'});});
  const page=await context.newPage();await page.goto('https://www.onfirstup.com/');
  const base={connectUrl:'unused',origin:'https://www.onfirstup.com',site_domain:'onfirstup.com',url:'https://www.onfirstup.com/'};
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const click=async label=>{const before=await snapshot(page);const control=before.controls.find(c=>c.label===label);assert(control,label+' on the page');
    return run({...base,operation:'act',expected:digest(before),steps:[{kind:'click',control}]},()=>{},connect);};
  return {context,page,click};
}
test('a link to another website in a new tab comes back as left_site with the address it settled on',async t=>{
  const {context,page,click}=await lab(t);
  const r=await click('Pay Stubs/W-2');
  assert.equal(r.ok,false);assert.equal(r.kind,'left_site',JSON.stringify(r).slice(0,300));
  assert.equal(r.url,'https://payroll.example-pay.com/stubs');assert.equal(r.host,'payroll.example-pay.com');assert.equal(r.new_tab,true);
  assert.equal(context.pages().length,1,'the new tab is closed; nothing is done in it');
  assert.equal(page.url(),'https://www.onfirstup.com/','the task tab stays where it was');
});
test('a link that takes this tab to another website is left_site too, not a thrown error',async t=>{
  const {click}=await lab(t);
  const r=await click('Tax forms here');
  assert.equal(r.kind,'left_site',JSON.stringify(r).slice(0,300));assert.equal(r.url,'https://payroll.example-pay.com/w2');assert.equal(r.new_tab,false);
});
test('a same-site new tab (link or script) is followed in the task tab',async t=>{
  const {context,page,click}=await lab(t);
  const r=await click('Learning Center');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(page.url(),'https://www.onfirstup.com/learning');
  assert.equal(context.pages().length,1);assert.match(r.snapshot.text,/learning page/);
  await page.goto('https://www.onfirstup.com/');
  const n=await click('News');
  assert.equal(n.ok,true,JSON.stringify(n).slice(0,300));assert.equal(page.url(),'https://www.onfirstup.com/news');
});
test('an ordinary same-tab link is unchanged',async t=>{
  const {page,click}=await lab(t);
  const r=await click('Benefits');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(page.url(),'https://www.onfirstup.com/benefits');
});
