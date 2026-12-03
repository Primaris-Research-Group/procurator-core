// 0.45.2 (web 0.53.4; Nov 30 night, Okta's My Apps dashboard on the PC, three times: "launch app FirstUp for Hospitalco" was clicked,
// the action came back completed with no new tab named, and the session stayed on the dashboard). Okta's dashboard opens the app's tab
// a moment AFTER the click (it asks its server first), and some dashboards open an empty tab first and give it an address later.
// The driver looked for a new tab once, as soon as the page went quiet. Now a click is watched a little longer for a tab it opened.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.tabs3.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest}=require('./runner.cjs');

const LAUNCH='https://login.example-id.org/home/acme_feedtesting_1/0oaABCDEF12345/alnABCDEF12345';
const DASH0=`<title>My Apps Dashboard | Workspace</title><h1>My Apps</h1><input aria-label="Search your apps" type="search">
<a id="late" href="${LAUNCH}" aria-label="launch app Feed for Acme" target="_blank" rel="noopener">Feed for Acme</a>
<a id="blank" href="${LAUNCH}" aria-label="launch app Feed blank first" target="_blank">Feed blank first</a>
<button aria-label="launch app Feed slow">Feed slow</button>
<a id="news" href="/app/news">Company news</a>
<button id="promo">Show offers</button>
<script>
document.getElementById('late').onclick=e=>{e.preventDefault();setTimeout(()=>window.open('${LAUNCH}','_blank','noopener'),1500);};
document.getElementById('blank').onclick=e=>{e.preventDefault();const w=window.open('','_blank');setTimeout(()=>{w.location='${LAUNCH}';},1500);};
document.getElementById('news').addEventListener('click',()=>{window.open('https://ads.example-ads.com/pop','_blank');});
document.getElementById('promo').onclick=()=>{window.open('https://stats.g.doubleclick.net/x','_blank');};
document.querySelector('[aria-label="launch app Feed slow"]').onclick=()=>{setTimeout(()=>window.open('${LAUNCH}','_blank'),3500);};
</script>`;
async function lab(t){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--disable-popup-blocking']});t.after(()=>browser.close());
  const context=await browser.newContext();
  await context.route('https://login.example-id.org/app/**',route=>{const u=new URL(route.request().url());route.fulfill({contentType:'text/html',body:u.pathname==='/app/news'?'<title>News</title><h1>Company news</h1>':DASH0});});
  // the launch address is the sign-in site's own: it posts on to the app's website after a moment
  await context.route('https://login.example-id.org/home/**',route=>route.fulfill({contentType:'text/html',body:'<title>Redirecting</title><p>Signing you in</p><script>setTimeout(()=>{location.href="https://acme.feed-app.com/home"},1200)</script>'}));
  await context.route('https://ads.example-ads.com/**',route=>route.fulfill({contentType:'text/html',body:'<title>Win a prize</title>'}));
  await context.route('https://stats.g.doubleclick.net/**',route=>route.fulfill({contentType:'text/html',body:'<title>ad</title>'}));
  await context.route('https://acme.feed-app.com/**',route=>route.fulfill({contentType:'text/html',body:'<title>Feed</title><h1>Feed home 🎉</h1><a href="/learn">Learning Center 📚</a>'}));
  const page=await context.newPage();await page.goto('https://login.example-id.org/app/UserHome');
  const base={connectUrl:'unused',origin:'https://login.example-id.org',site_domain:'example-id.org',url:'https://login.example-id.org/app/UserHome'};
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const click=async(label,more={})=>{const before=await snapshot(page);const control=before.controls.find(c=>c.label===label);assert(control,label+' on the page');
    return run({...base,operation:'act',expected:digest(before),steps:[{kind:'click',control}],...more},()=>{},connect);};
  return {context,page,click};
}
for(const [label,what] of [['launch app Feed for Acme','a tab opened 1.5 s after the click'],['launch app Feed blank first','an empty tab given its address 1.5 s later'],['launch app Feed slow','a tab opened 3.5 s after the click']])
  test('Okta dashboard: '+what+' is found, kept and named',async t=>{
    const {context,page,click}=await lab(t);
    const r=await click(label,{adopt_tabs:true});
    assert.equal(r.kind,'left_site',JSON.stringify(r).slice(0,300));assert.equal(r.tab_kept,true);assert.equal(r.host,'acme.feed-app.com');
    assert.equal(context.pages().length,2);assert.equal(page.url(),'https://login.example-id.org/app/UserHome');
  });

test('stay on the site: a pop-up advertisement a same-site link opened is closed and named; the click itself goes on here',async t=>{
  const {context,page,click}=await lab(t);
  const r=await click('Company news',{adopt_tabs:true});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(r.closed_tabs,[{host:'ads.example-ads.com',why:'advertisement'}]);
  assert.equal(context.pages().length,1);assert.equal(page.url(),'https://login.example-id.org/app/news');
});
test('stay on the site: a tab to an advertising host is closed even from a button, and never adopted',async t=>{
  const {context,click}=await lab(t);
  const r=await click('Show offers',{adopt_tabs:true});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(r.tab_kept,undefined);
  assert.deepEqual(r.closed_tabs,[{host:'stats.g.doubleclick.net',why:'advertisement'}]);assert.equal(context.pages().length,1);
});
