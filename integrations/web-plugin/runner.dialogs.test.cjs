// 0.47.0 (web 0.57.3, Dec 11 2026; a regulator's complaint form, Dec 10): a site's own "Are you sure you want to submit?"
// box. Before, the browser library answered every such box with Cancel when no listener was attached, so an approved Submit was
// silently not sent; a box that opened after the driver let go stayed open and blocked every later connection. Reproduced on Dec 11
// with playwright-core 1.66 and Chrome over CDP. These pin the rules: OK once on an approved final step, Cancel otherwise, alerts
// OK and reported, a box that names another action (delete, cancel an order, pay) never OK'd; and the dialog watch.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.dialogs.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {PassThrough}=require('node:stream');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest,dialogRule,watchDialogs}=require('./runner.cjs');

const FORM=(question,extra='')=>`<meta charset="utf-8"><title>Incident report</title><h1>Report a patient safety event</h1>
<form id="f" action="/ReportConfirm.aspx" onsubmit="window.sent=(window.sent||0)+1;return false">
<label>Narrative <textarea name="n">Text</textarea></label>
<input type="submit" id="send" value="Submit" onclick="window.asked=(window.asked||0)+1;return confirm('${question.replace(/'/g,"\\'")}')">
</form>${extra}`;
async function lab(t,question,extra){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext();
  await context.route('https://qms.example-lab.test/**',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:FORM(question,extra)}));
  const page=await context.newPage();await page.goto('https://qms.example-lab.test/Incident.aspx');
  const base={connectUrl:'unused',origin:'https://qms.example-lab.test',site_domain:'example-lab.test',url:'https://qms.example-lab.test/Incident.aspx'};
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const button=snap=>snap.controls.find(c=>c.label==='Submit'||c.name==='Submit'||c.type==='submit');
  return {page,base,connect,button};
}
const counts=page=>page.evaluate(()=>({asked:window.asked||0,sent:window.sent||0}));

test('rules: alert OK; confirm OK once only on an approved act; another action is never OK',()=>{
  const ok={operation:'act',dialog_ok:true};
  assert.equal(dialogRule('alert','Please fill in the date',{operation:'read'},[]),'ok');
  assert.equal(dialogRule('confirm','Are you sure you want to submit?',ok,[]),'ok');
  assert.equal(dialogRule('confirm','Are you sure you want to submit?',{operation:'act'},[]),'cancel');
  assert.equal(dialogRule('confirm','Are you sure you want to submit?',{operation:'read',dialog_ok:true},[]),'cancel');
  assert.equal(dialogRule('confirm','Are you sure?',ok,[{type:'confirm',answer:'ok'}]),'cancel','one confirmation per approved step');
  for(const m of ['Delete this draft?','Cancel your appointment?','Confirm payment of $43.11?','Remove the item from your cart?'])
    assert.equal(dialogRule('confirm',m,ok,[]),'cancel',m);
  assert.equal(dialogRule('beforeunload','',ok,[]),'ok');
  assert.equal(dialogRule('beforeunload','',{operation:'act'},[]),'cancel');
});

test('an approved final Submit answers "Are you sure you want to submit?" with OK, once, and the form is sent',async t=>{
  const {page,base,connect,button}=await lab(t,'Are you sure you want to submit?');
  const before=await snapshot(page);
  const r=await run({...base,operation:'act',dialog_ok:true,expected:digest(before),steps:[{kind:'click',control:button(before)}]},()=>{},connect);
  assert.deepEqual(await counts(page),{asked:1,sent:1});
  assert.equal(r.dialogs.length,1);
  assert.deepEqual([r.dialogs[0].type,r.dialogs[0].message,r.dialogs[0].answer],['confirm','Are you sure you want to submit?','ok']);
  assert.equal(r.page_dialog_cancelled,undefined);
});

test('the same press without the approval: Cancel, nothing sent, and the question is reported',async t=>{
  const {page,base,connect,button}=await lab(t,'Are you sure you want to submit?');
  const before=await snapshot(page);
  const r=await run({...base,operation:'act',expected:digest(before),steps:[{kind:'click',control:button(before)}]},()=>{},connect);
  assert.deepEqual(await counts(page),{asked:1,sent:0});
  assert.equal(r.page_dialog_cancelled,true);
  assert.equal(r.dialogs[0].answer,'cancel');
});

test('an approved step whose box names a payment: Cancel and reported',async t=>{
  const {page,base,connect,button}=await lab(t,'Confirm payment of $43.11 now?');
  const before=await snapshot(page);
  const r=await run({...base,operation:'act',dialog_ok:true,expected:digest(before),steps:[{kind:'click',control:button(before)}]},()=>{},connect);
  assert.deepEqual(await counts(page),{asked:1,sent:0});
  assert.equal(r.page_dialog_cancelled,true);
});

test('the dialog watch: a box that opens with no operation attached is reported, held, and answered on request',async t=>{
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--remote-debugging-port=9347']});t.after(()=>browser.close());
  const context=browser.contexts()[0]||await browser.newContext();
  await context.route('https://qms.example-lab.test/**',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:FORM('Are you sure you want to submit?')}));
  // The test's own connection must not answer the box (with no listener the library would press Cancel itself); in production the
  // other connections are the driver's, which listen (0.47.0), and the owner's own Chrome window.
  context.on('dialog',()=>{});
  const page=await context.newPage();await page.goto('https://qms.example-lab.test/Incident.aspx');
  const lines=[],input=new PassThrough();
  const w=await watchDialogs('http://127.0.0.1:9347',{write:l=>lines.push(l),input,checkEvery:300,onLost:()=>{}});
  t.after(()=>w.browser.close().catch(()=>{}));
  assert.equal(lines[0].event,'ready');
  // a late script opens the box with nobody else attached
  await page.evaluate(()=>setTimeout(()=>document.getElementById('send').click(),100)).catch(()=>{});
  for(let i=0;i<50&&!lines.some(l=>l.event==='dialog');i++)await new Promise(r=>setTimeout(r,100));
  const d=lines.find(l=>l.event==='dialog');
  assert.ok(d,'reported');assert.equal(d.message,'Are you sure you want to submit?');assert.match(d.url,/Incident\.aspx$/);
  input.write(JSON.stringify({cmd:'answer',id:d.id,accept:true})+'\n');
  for(let i=0;i<50&&!lines.some(l=>l.event==='answered');i++)await new Promise(r=>setTimeout(r,100));
  assert.equal(lines.find(l=>l.event==='answered').answer,'ok');
  assert.deepEqual(await counts(page),{asked:1,sent:1});
});

test('the dialog watch: right after an approved final operation, a late confirm is answered by the same rule',async t=>{
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--remote-debugging-port=9348']});t.after(()=>browser.close());
  const context=browser.contexts()[0]||await browser.newContext();
  await context.route('https://qms.example-lab.test/**',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:FORM('Are you sure you want to submit?')}));
  // The test's own connection must not answer the box (with no listener the library would press Cancel itself); in production the
  // other connections are the driver's, which listen (0.47.0), and the owner's own Chrome window.
  context.on('dialog',()=>{});
  const page=await context.newPage();await page.goto('https://qms.example-lab.test/Incident.aspx');
  const lines=[],input=new PassThrough();
  const w=await watchDialogs('http://127.0.0.1:9348',{write:l=>lines.push(l),input,checkEvery:300,onLost:()=>{}});
  t.after(()=>w.browser.close().catch(()=>{}));
  input.write(JSON.stringify({cmd:'after_ok',ms:5000})+'\n');
  await new Promise(r=>setTimeout(r,50));
  await page.evaluate(()=>setTimeout(()=>document.getElementById('send').click(),100)).catch(()=>{});
  for(let i=0;i<50&&!lines.some(l=>l.event==='answered');i++)await new Promise(r=>setTimeout(r,100));
  const a=lines.find(l=>l.event==='answered');
  assert.deepEqual([a.answer,a.by],['ok','rule']);
  assert.deepEqual(await counts(page),{asked:1,sent:1});
  assert.equal(lines.filter(l=>l.event==='dialog').length,0,'nothing held');
});
