// 0.45.7 (web 0.54.5, Dec 1, live on the Mac: microsoft.com/outlook showed "Sign in" twice on the screen, and PROCURATOR said "the
// browser hasn't exposed it as a control I can click"). The page had more than 120 buttons in its menus; the read listed the first
// 120 buttons and then links, so no link was listed. Now what is on the screen is listed first.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.budget.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest}=require('./runner.cjs');

const MENUS='<header><nav>'+Array.from({length:130},(_,i)=>`<button style="font-size:9px;padding:0;margin:0">Menu ${i}</button>`).join('')+
  '<a href="https://www.example-soft.com/signin?from=header">Sign in</a></nav></header>';
const HERO='<main><h1>Mail and calendar</h1><a id="hero" href="https://www.example-soft.com/signin?from=hero" style="display:inline-block;padding:12px">Sign in</a>'+
  '<a href="https://www.example-soft.com/buy">Buy now</a>'+Array.from({length:40},(_,i)=>`<p style="margin-top:400px"><a href="/more/${i}">More ${i}</a></p>`).join('')+'</main>';
async function lab(t){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}});
  await context.route('https://www.example-soft.com/**',r=>{const u=new URL(r.request().url());
    r.fulfill({contentType:'text/html',body:u.pathname==='/signin'?'<title>Sign in</title><h1>Signed in page from '+u.searchParams.get('from')+'</h1>':'<title>Outlook</title>'+MENUS+HERO});});
  const page=await context.newPage();await page.goto('https://www.example-soft.com/outlook');
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  return {page,connect,base:{connectUrl:'unused',origin:'https://www.example-soft.com',url:'https://www.example-soft.com/outlook',relaxed:true}};
}
test('over 120 controls, the links on the screen are listed (both "Sign in"), and pressing one works',async t=>{
  const {page,connect,base}=await lab(t);
  const s=await snapshot(page);
  assert.equal(s.controls.length,120);assert.equal(s.total_control_count>120,true);
  const signins=s.controls.filter(c=>c.label==='Sign in');
  assert.equal(signins.length,2,'header and hero "Sign in" both listed');
  assert.ok(s.controls.some(c=>c.label==='Buy now'));
  assert.equal(s.controls.some(c=>c.label==='More 39'),false,'far below the screen gives way first');
  const control=signins.find(c=>/hero/.test(c.href||''))||signins[1];
  const r=await run({...base,operation:'act',expected:digest(s),steps:[{kind:'click',control}]},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.match(page.url(),/signin\?from=hero/);
});
test('under the cap nothing changes: every control is listed in the same order',async t=>{
  const {page}=await lab(t);
  await page.setContent('<button>One</button><a href="/x">Link</a><button>Two</button>');
  const s=await snapshot(page);
  assert.deepEqual(s.controls.map(c=>c.label),['One','Two','Link']);assert.equal(s.controls_truncated,false);assert.equal(s.navigation_truncated,false);
});
