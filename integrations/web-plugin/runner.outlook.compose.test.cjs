// 0.58.5 hotfix 10 (Dec 22): a new Outlook draft, the driver's part, in a REAL Chrome against a likeness of the two pages
// (outlook.compose.mock.cjs). The driver itself is unchanged. Skips, visibly, where there is no Chrome or no real driver library.
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {run,digest,pageKey}=require('./runner.cjs');
const {PAGE}=require('./outlook.compose.mock.cjs');
const O='https://outlook.cloud.microsoft',FULL=O+'/mail/deeplink/compose';
const SUBJECT='Questions about the repair schedule for the lift';
const BODY='Hello everyone,\n'+Array.from({length:24},(_,i)=>(i+1)+'. Point '+(i+1)+': which floor comes first, on what date, and who has the keys? \u201cQuoted\u201d words \u2013 and a dash.').join('\n')+'\nThank you,\nThe tenant';
const tidy=x=>x.replace(/\s+/g,' ').trim();

async function lab(t){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1440,height:900}});
  await context.route(O+'/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:PAGE}));
  const page=await context.newPage();await page.goto(O+'/mail/sentitems');
  const base={connectUrl:'unused',origin:O,url:O+'/mail/sentitems',proto:38,relaxed:true},connect=async()=>({contexts:()=>[context],close:async()=>{}});
  return {page,go:input=>run({...base,...input},()=>{},connect),state:()=>page.evaluate(()=>({saved:window.__saved,danger:window.__danger,path:location.pathname}))};
}
const box=(snap,label)=>snap.controls.filter(c=>(c.tag==='input'||c.editable)&&c.label.startsWith(label));

test('the full-page form: opened by address, both boxes listed once, the whole text typed and kept, nothing else pressed',async t=>{
  const o=await lab(t);if(!o)return;
  const nav=await o.go({operation:'act',expected:'',expected_mode:'none',expected_page:'',steps:[{kind:'navigate',url:FULL}]});
  assert.equal(nav.ok,true,JSON.stringify(nav).slice(0,300));
  let snap=null;for(let i=0;i<20&&!(snap&&box(snap,'Message body').length);i++){if(i)await o.page.waitForTimeout(300);const r=await o.go({operation:'snapshot',wait_seconds:6});assert.equal(r.ok,true);snap=r.snapshot;}
  assert.ok(snap.total_control_count<120);assert.equal(box(snap,'Subject').length,1);assert.equal(box(snap,'Message body').length,1);
  const r=await o.go({operation:'act',expected:digest(snap),expected_mode:'page',expected_page:pageKey(snap.url),steps:[{kind:'fill',control:box(snap,'Subject')[0],value:SUBJECT},{kind:'fill',control:box(snap,'Message body')[0],value:BODY}]});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(r.fills.map(f=>[f.ok,f.method]),[[true,'fill'],[true,'fill']]);
  await o.page.waitForTimeout(700);const s=await o.state();
  assert.equal(s.path,'/mail/deeplink/compose');assert.equal(s.saved.subject,SUBJECT);
  assert.equal(tidy(s.saved.body),tidy(BODY));assert.equal(s.saved.body.split('\n').filter(l=>l.trim()).length,BODY.split('\n').length,'every line is its own line');
  assert.equal(s.saved.to,'','To is left empty');assert.deepEqual(s.danger,[],'Send, Discard and the rest were not pressed');
});

test('beside the message list the page is over the 120-control budget, and the boxes come at the very end of the list',async t=>{
  const o=await lab(t);if(!o)return;await o.page.waitForSelector('#body');
  const r=await o.go({operation:'snapshot',wait_seconds:6});assert.equal(r.ok,true);
  assert.ok(r.snapshot.total_control_count>120);assert.equal(r.snapshot.controls.length,120);
  assert.ok(r.snapshot.controls.indexOf(box(r.snapshot,'Subject')[0])>100,'the page outlook_compose stays away from');
});
