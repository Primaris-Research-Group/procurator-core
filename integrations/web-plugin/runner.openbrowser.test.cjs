// 0.45.6 (web 0.54.3, Dec 1, owner on the Mac: "make the browser web address agnostic ... remove the limitations" and "multi-tab,
// max 4"). Outlook went to Microsoft's sign-in page: the picture, the read and "Send notification" all work there now, a link to
// another website just goes on in the same tab, and the browser opens, keeps and closes up to 4 tabs. Ad tabs are still closed.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.openbrowser.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,inScope,siteScope,snapshot,digest,TAB_MAX}=require('./runner.cjs');
const OUTLOOK={origin:'https://outlook.live.com',site_domain:'live.com'};

test('open browser: every web address is in scope, nothing else is; the site rule stays for sorting tabs',()=>{
  const on={...OUTLOOK,relaxed:true};
  for(const u of ['https://login.microsoftonline.com/x','https://www.walmart.com/','http://intranet.example.org/','blob:https://x.example.com/1'])assert.equal(inScope(on,u),true,u);
  for(const u of ['file:///etc/passwd','javascript:alert(1)','chrome://settings','data:text/html,x'])assert.equal(inScope(on,u),false,u);
  assert.equal(inScope(OUTLOOK,'https://www.walmart.com/'),false);
  assert.equal(siteScope(on,'https://www.walmart.com/'),false);assert.equal(TAB_MAX,4);
});
async function lab(t){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--disable-popup-blocking']});t.after(()=>browser.close());
  const context=await browser.newContext();
  await context.route('https://outlook.live.com/**',r=>r.fulfill({contentType:'text/html',body:'<title>Outlook</title><script>location.href="https://login.microsoftonline.com/common/oauth2/authorize?client_id=x"</script>'}));
  await context.route('https://login.microsoftonline.com/**',r=>r.fulfill({contentType:'text/html',body:'<title>Sign in to your account</title><h1>Approve sign in request</h1>'+
    '<button onclick="document.body.insertAdjacentHTML(\'beforeend\',\'<p id=sent>Notification sent</p>\')">Send notification</button>'+
    '<a href="https://www.walmart.com/">Walmart</a> <a href="https://www.target.com/" target="_blank">Target</a> <a id="pop" href="/help">Help</a>'+
    '<script>document.getElementById("pop").addEventListener("click",()=>window.open("https://stats.g.doubleclick.net/x","_blank"))</script>'}));
  for(const h of ['www.walmart.com','www.target.com','www.cvs.com','www.kroger.com','www.aldi.us','stats.g.doubleclick.net'])
    await context.route('https://'+h+'/**',r=>r.fulfill({contentType:'text/html',body:'<title>'+h+'</title><h1>'+h+'</h1>'}));
  const page=await context.newPage();await page.goto('https://outlook.live.com/mail/');await page.waitForURL(/microsoftonline/);
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const base={connectUrl:'unused',...OUTLOOK,url:'https://outlook.live.com/mail/',relaxed:true};
  const click=async(label,more={})=>{const before=await snapshot(page);const control=before.controls.find(c=>c.label===label);assert(control,label+' on the page');
    return run({...base,operation:'act',expected:digest(before),steps:[{kind:'click',control}],...more},()=>{},connect);};
  return {context,page,connect,base,click};
}
test('the redirected Microsoft page: picture, reading and "Send notification" all work',async t=>{
  const {page,connect,base,click}=await lab(t);
  const shot=await run({...base,operation:'screenshot'},()=>{},connect);assert.equal(shot.ok,true,JSON.stringify(shot).slice(0,200));
  const snap=await run({...base,operation:'snapshot'},()=>{},connect);
  assert.equal(snap.ok,true,JSON.stringify(snap).slice(0,200));assert.ok(snap.snapshot.controls.some(c=>c.label==='Send notification'));
  const r=await click('Send notification',{adopt_tabs:true});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.ok(await page.locator('#sent').count());
});
test('a link to another website goes on in the same tab (no left_site, no origin error)',async t=>{
  const {page,click}=await lab(t);
  const r=await click('Walmart',{adopt_tabs:true});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(r.kind,undefined);assert.match(page.url(),/walmart/);
});
test('a link opening another website in a new tab keeps that tab; a pop-up ad is still closed',async t=>{
  const {context,click}=await lab(t);
  const r=await click('Target',{adopt_tabs:true});
  assert.equal(r.kind,'left_site');assert.equal(r.tab_kept,true);assert.equal(r.host,'www.target.com');assert.equal(context.pages().length,2);
  const {context:c2,click:click2}=await lab(t);
  const ad=await click2('Help',{adopt_tabs:true});
  assert.deepEqual(ad.closed_tabs,[{host:'stats.g.doubleclick.net',why:'advertisement'}]);assert.equal(c2.pages().length,1);
});
test('tabs: open up to 4, list, refuse a 5th, close one, open again; web addresses only',async t=>{
  const {context,connect,base}=await lab(t);
  const tabs=o=>run({...base,operation:'tabs',...o},()=>{},connect);
  for(const h of ['www.walmart.com','www.target.com','www.cvs.com']){
    const r=await tabs({open:'https://'+h+'/'});assert.equal(r.ok,true,JSON.stringify(r));assert.ok(r.opened);assert.match(r.opened_url,new RegExp(h));
  }
  const list=await tabs({});assert.equal(list.tabs.length,4);assert.equal(list.max,4);
  const full=await tabs({open:'https://www.kroger.com/'});assert.deepEqual([full.ok,full.kind],[false,'tab_limit']);assert.equal(context.pages().length,4);
  const bad=await tabs({open:'javascript:alert(1)'});assert.equal(bad.kind,'tab_address_refused');
  const walmart=list.tabs.find(x=>/walmart/.test(x.url)).tab;
  const closed=await tabs({close:[walmart]});assert.deepEqual(closed.closed,[walmart]);assert.equal(closed.tabs.length,3);
  const again=await tabs({open:'https://www.kroger.com/'});assert.equal(again.ok,true);assert.equal(again.tabs.length,4);
  // the working tab is chosen by id: a snapshot there reads that tab
  const snap=await run({...base,operation:'snapshot',tab:again.opened},()=>{},connect);assert.equal(snap.snapshot.title,'www.kroger.com');
});
test('a site opening a 5th tab: it is closed and its address returned (tab_limit), nothing lost',async t=>{
  const {connect,base,click}=await lab(t);
  for(const h of ['www.walmart.com','www.cvs.com','www.aldi.us'])await run({...base,operation:'tabs',open:'https://'+h+'/'},()=>{},connect);
  const r=await click('Target',{adopt_tabs:true});
  assert.equal(r.kind,'left_site');assert.equal(r.tab_limit,true);assert.equal(r.tab_kept,undefined);assert.match(r.url,/target/);
});
