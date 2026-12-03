// 0.45.5 (web 0.54.2, Dec 1: Outlook on the PC went to Microsoft's sign-in page; the screenshot was refused because "the site changed",
// and nothing on that page could be read or pressed). A screenshot is taken wherever the page has gone; with the owner's relaxed mode
// the big sign-in services count as part of the site. Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=… node --test runner.relaxed.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,inScope}=require('./runner.cjs');
const OUTLOOK={origin:'https://outlook.office.com',site_domain:'office.com'};
test('the sign-in services count as the site only in relaxed mode (0.45.6: relaxed = any web address; siteScope keeps the old rule)',()=>{
  const {siteScope}=require('./runner.cjs');
  assert.equal(inScope(OUTLOOK,'https://login.microsoftonline.com/common/oauth2/authorize'),false);
  assert.equal(inScope({...OUTLOOK,relaxed:true},'https://login.microsoftonline.com/common/oauth2/authorize'),true);
  assert.equal(siteScope({...OUTLOOK,relaxed:true},'https://acme.okta.com/app/x'),true);
  assert.equal(siteScope({...OUTLOOK,relaxed:true},'https://login.microsoftonline.com.evil.example/x'),false);
  assert.equal(siteScope({...OUTLOOK,relaxed:true},'https://shop.example.com/'),false);
  assert.equal(inScope({...OUTLOOK,relaxed:true},'https://shop.example.com/'),true);
});
async function lab(t){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext();
  await context.route('https://outlook.office.com/**',r=>r.fulfill({contentType:'text/html',body:'<title>Outlook</title><script>location.href="https://login.microsoftonline.com/common/oauth2/authorize?client_id=x"</script>'}));
  await context.route('https://login.microsoftonline.com/**',r=>r.fulfill({contentType:'text/html',body:'<title>Sign in to your account</title><h1>Approve sign in request</h1><p>Open your Authenticator app.</p><button>Send notification</button><a href="#">I can\'t use my Microsoft Authenticator app right now</a>'}));
  const page=await context.newPage();await page.goto('https://outlook.office.com/mail/');await page.waitForURL(/microsoftonline/);
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const base={connectUrl:'unused',...OUTLOOK,url:'https://outlook.office.com/mail/'};
  return {page,connect,base};
}
test('a screenshot is taken although the page went to another website',async t=>{
  const {connect,base}=await lab(t);
  const r=await run({...base,operation:'screenshot'},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,200));assert.ok(r.image_b64&&r.image_b64.length>1000);
});
test('the Microsoft sign-in page is read only in relaxed mode',async t=>{
  const {connect,base}=await lab(t);
  const off=await run({...base,operation:'snapshot'},()=>{},connect);
  assert.equal(off.kind,'origin_changed');
  const on=await run({...base,operation:'snapshot',relaxed:true},()=>{},connect);
  assert.equal(on.ok,true,JSON.stringify(on).slice(0,200));assert.ok(on.snapshot.controls.some(c=>c.label==='Send notification'));
});
