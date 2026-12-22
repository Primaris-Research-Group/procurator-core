// 0.58.5 hotfix 10 and 11 (Dec 22): writing in Outlook, the driver's part, in a REAL Chrome against a likeness of the two pages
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

async function lab(t,query){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1440,height:900}});
  await context.route(O+'/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:PAGE}));
  const page=await context.newPage();await page.goto(O+'/mail/sentitems'+(query||''));
  const base={connectUrl:'unused',origin:O,url:O+'/mail/sentitems',proto:38,relaxed:true},connect=async()=>({contexts:()=>[context],close:async()=>{}});
  return {page,go:input=>run({...base,...input},()=>{},connect),state:()=>page.evaluate(()=>({saved:window.__saved,danger:window.__danger,path:location.pathname,reply:window.__reply}))};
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
  const o=await lab(t,'?compose=1');if(!o)return;await o.page.waitForSelector('#body');
  const r=await o.go({operation:'snapshot',wait_seconds:6});assert.equal(r.ok,true);
  assert.ok(r.snapshot.total_control_count>120);assert.equal(r.snapshot.controls.length,120);
  assert.ok(r.snapshot.controls.indexOf(box(r.snapshot,'Subject')[0])>100,'the page outlook_compose stays away from');
});

// Hotfix 11: a reply is typed where Outlook opens it, beside the message list. The message's own buttons and the reply's editor are
// not all among the 120 controls a plain read lists; a read that searches for their name lists them, and a step that carries the
// same search reaches exactly them.
const named=(snap,label)=>snap.controls.filter(c=>c.label===label);
test('a reply beside the message list: each message\'s Reply is told apart by the text near it, pressed with the search, and the body typed with the search',async t=>{
  const o=await lab(t);if(!o)return;await o.page.waitForSelector('[data-itempart-id]');
  const plain=(await o.go({operation:'snapshot',wait_seconds:5})).snapshot;
  assert.ok(plain.total_control_count>120);assert.equal(named(plain,'Reply').filter(c=>c.near&&/Rivera/.test(c.near)).length,0,'a plain read does not reach the message\'s own button');
  const found=(await o.go({operation:'snapshot',wait_seconds:5,find:'reply'})).snapshot,buttons=named(found,'Reply');
  assert.equal(buttons.length,3,'the toolbar\'s and one for each message');
  const ana=buttons.filter(c=>/Rivera, Ana/.test(c.near||'')&&/9:28 AM/.test(c.near||''));assert.equal(ana.length,1,JSON.stringify(buttons.map(c=>c.near)));
  const press=input=>o.go({operation:'act',expected:digest(found),expected_mode:'page',expected_page:pageKey(found.url),steps:[{kind:'click',control:ana[0]}],...input});
  const r=await press({find:'reply'});assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  await o.page.waitForSelector('#body');assert.deepEqual((await o.state()).reply,[[1,'Reply']],'the older message, not the newest and not the toolbar');
  const form=(await o.go({operation:'snapshot',wait_seconds:5,find:'message body'})).snapshot,box=form.controls.filter(c=>c.editable&&c.label.startsWith('Message body'));
  assert.equal(box.length,1);
  const fill=input=>o.go({operation:'act',expected:digest(form),expected_mode:'page',expected_page:pageKey(form.url),steps:[{kind:'fill',control:box[0],value:BODY}],...input});
  const typed=await fill({find:'message body'});assert.equal(typed.ok,true,JSON.stringify(typed).slice(0,300));assert.deepEqual(typed.fills.map(f=>f.ok),[true]);
  await o.page.waitForTimeout(700);const s=await o.state();
  assert.equal(tidy(s.saved.body),tidy(BODY));assert.equal(s.saved.to,'Rivera, Ana','Outlook\'s own recipient is left as it was');assert.deepEqual(s.danger,[]);
});

test('why the search must travel with the press: without it the deployed driver presses the one Reply a plain read lists, the toolbar\'s',async t=>{
  const o=await lab(t);if(!o)return;await o.page.waitForSelector('[data-itempart-id]');
  const found=(await o.go({operation:'snapshot',wait_seconds:5,find:'reply'})).snapshot;
  const ana=named(found,'Reply').filter(c=>/Rivera, Ana/.test(c.near||''));assert.equal(ana.length,1);
  const blind=await o.go({operation:'act',expected:digest(found),expected_mode:'page',expected_page:pageKey(found.url),steps:[{kind:'click',control:ana[0]}]});
  assert.equal(blind.ok,true);await o.page.waitForSelector('#body');
  assert.deepEqual((await o.state()).reply,[['ribbon','Reply']],'another message would have been answered');
});
