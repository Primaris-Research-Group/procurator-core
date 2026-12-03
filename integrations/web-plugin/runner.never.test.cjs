// 0.45.9 (web 0.55.1, R8-A): the never-list is enforced in the browser too. While an open or a step runs, a top-level navigation
// of the working page to a never-list website fails before it leaves the browser (a redirect, a script, a form); embedded frames
// are left alone. neverPolicy mirrors the broker's site_policy.policy() (test_0551.py compares them on the same addresses).
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.never.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {neverPolicy,guardNever}=require('./runner.cjs');

const SPEC={fixed:{'chase.com':'never','paypal.com':'never'},path_rules:{'google.com':[['/travel/','browser'],['/maps','browser'],['/flights','browser']]},
  overrides:{'example.org':'never','facebook.com':'browser'},defaults:{'google.com':'never','facebook.com':'never','amazon.com':'read_only'}};

test('the policy: fixed, path rules, the owner\'s rules, then the defaults',()=>{
  assert.equal(neverPolicy('https://www.chase.com/login',SPEC),true);
  assert.equal(neverPolicy('https://secure.chase.com.',SPEC),true);
  assert.equal(neverPolicy('https://notchase.com/',SPEC),false);
  assert.equal(neverPolicy('https://www.google.com/search?q=x',SPEC),true);
  assert.equal(neverPolicy('https://www.google.com/',SPEC),true);
  assert.equal(neverPolicy('https://www.google.com/travel/flights',SPEC),false);
  assert.equal(neverPolicy('https://www.google.com/maps/place/x',SPEC),false);
  assert.equal(neverPolicy('https://shop.example.org/a',SPEC),true);          // the owner's never
  assert.equal(neverPolicy('https://www.facebook.com/',SPEC),false);          // the owner's rule beats a default
  assert.equal(neverPolicy('https://www.amazon.com/',SPEC),false);            // read_only is not never
  for(const u of ['about:blank','chrome-error://chromewebdata/','javascript:alert(1)','','not a url'])assert.equal(neverPolicy(u,SPEC),false,u);
  assert.equal(neverPolicy('https://www.chase.com/',null),false);
});

const chrome=process.env.PROCURATOR_TEST_CHROME,pw=process.env.PROCURATOR_PLAYWRIGHT_PATH;
test('a redirect to a never-list website is failed before it leaves the browser; frames and other sites are not touched',{skip:!(chrome&&pw)&&'needs Chrome'},async t=>{
  const {chromium}=require(pw);
  const browser=await chromium.launch({executablePath:chrome,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext();const reached=[];
  await context.route('**/*',r=>{const u=new URL(r.request().url());reached.push(u.hostname+u.pathname);
    if(u.hostname==='www.example-shop.com'&&u.pathname==='/go')return r.fulfill({status:302,headers:{location:'https://www.chase.com/home'}});
    if(u.hostname==='www.example-shop.com'&&u.pathname==='/next')return r.fulfill({contentType:'text/html',body:'<title>Next</title><p>Next page</p>'});
    if(u.hostname==='www.google.com')return r.fulfill({contentType:'text/html',body:'<p>frame</p>'});
    if(u.hostname==='www.chase.com')return r.fulfill({contentType:'text/html',body:'<title>Bank</title>'});
    return r.fulfill({contentType:'text/html',body:'<title>Shop</title><a href="/go">Pay</a><iframe src="https://www.google.com/recaptcha/api2/anchor"></iframe>'});});
  const page=await context.newPage();await page.goto('https://www.example-shop.com/');
  const hits=[];await guardNever(page,SPEC,hits);
  await page.goto('https://www.example-shop.com/go').catch(()=>{});
  assert.deepEqual(hits,['https://www.chase.com/home']);
  assert.ok(!reached.includes('www.chase.com/home'),'the never-list page was requested: '+reached.join(' '));
  assert.ok(!/chase\.com/.test(page.url()),page.url());
  await page.waitForLoadState('load').catch(()=>{});await page.waitForTimeout(300);   // the failed navigation's error page settles first
  await page.goto('https://www.example-shop.com/next');                     // an ordinary site still opens
  assert.match(await page.title(),/Next/);
  await page.goto('https://www.example-shop.com/');
  await page.frameLocator('iframe').locator('text=frame').waitFor({timeout:5000});   // a google.com frame still loads
  assert.equal(hits.length,1);
});
