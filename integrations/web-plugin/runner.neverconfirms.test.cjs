// 0.56.1 (Dec 2, 2026, practice quiz, question 8). A lab page whose "Submit Your Answer" shows "Submitting…" and then
// comes back exactly as it was: no result, no error. The broker then calls the press unconfirmed, reads the page again 5, 15
// and 45 seconds later and offers the owner a PRESS AGAIN card (web/test_0561.py). These pin what the driver reports on such a
// page, which is what that evidence is read from: the button's words and whether it is disabled, and the same page signature
// once the form is back.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.neverconfirms.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest}=require('./runner.cjs');

// busy: how long the button says "Submitting…" (ms). The page never shows a result and never posts anywhere.
const QUIZ=busy=>`<meta charset="utf-8"><title>Practice quiz</title><h1>Question 8 of 15</h1>
<p>Which of the following is the most likely diagnosis?</p>
<form id="q" action="/answer" onsubmit="return false">
<label><input type="radio" name="a" value="A"> A. First option</label>
<label><input type="radio" name="a" value="B" checked> B. Second option</label>
<button type="submit" id="send">Submit Your Answer</button>
</form>
<script>
let presses=0;
document.getElementById('q').addEventListener('submit',()=>{presses++;window.presses=presses;
  const b=document.getElementById('send');b.textContent='Submitting…';b.disabled=true;
  setTimeout(()=>{b.textContent='Submit Your Answer';b.disabled=false;},${busy});});
</script>`;
async function lab(t,busy){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext();
  await context.route('https://quiz.example-lab.test/**',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:QUIZ(busy)}));
  const page=await context.newPage();await page.goto('https://quiz.example-lab.test/quiz/8');
  const base={connectUrl:'unused',origin:'https://quiz.example-lab.test',site_domain:'example-lab.test',url:'https://quiz.example-lab.test/quiz/8'};
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const button=snap=>snap.controls.find(c=>c.tag==='button');
  return {page,base,connect,button};
}
test('while the page is busy the button reads "Submitting…" and is disabled; afterwards the form is back exactly as it was',async t=>{
  const {page,button}=await lab(t,1500);
  const before=await snapshot(page);
  assert.equal(button(before).label,'Submit Your Answer');assert.equal(button(before).disabled,false);
  await page.click('#send');
  const during=await snapshot(page);
  assert.equal(button(during).label,'Submitting…');assert.equal(button(during).disabled,true);
  await page.waitForFunction(()=>!document.getElementById('send').disabled);
  const after=await snapshot(page);
  assert.equal(button(after).label,'Submit Your Answer');assert.equal(button(after).disabled,false);
  assert.equal(digest(after),digest(before),'the same page signature: nothing a person can see has changed');
  assert.doesNotMatch(after.text,/thank you|submitted|error/i);
  assert.deepEqual(after.form_errors||[],[]);
});
test('the driver presses it once; whatever it answers, the page it returns still says "Submitting…"',async t=>{
  const {page,base,connect,button}=await lab(t,60000);            // stays "Submitting…" for the whole step
  const before=await snapshot(page);
  const r=await run({...base,operation:'act',expected:digest(before),steps:[{kind:'click',control:button(before)}]},()=>{},connect);
  assert.equal(await page.evaluate(()=>window.presses),1,'pressed exactly once');
  // Dec 2 2026: the driver answers ok here (the page changed: the button's words). The broker therefore does not rely on the
  // driver's answer alone: a "done" press whose returned page shows the button still working is watched (press_still_working).
  t.diagnostic('driver result on a never-confirming page: '+JSON.stringify({ok:r.ok,kind:r.kind,action_dispatched:r.action_dispatched,reason:r.reason}));
  const shown=r.snapshot||await snapshot(page);
  assert.equal(button(shown).label,'Submitting…');assert.equal(button(shown).disabled,true);
  assert.equal(button(shown).tag,button(before).tag);assert.equal(button(shown).type,button(before).type);   // found again by tag and type, as the broker does
});
