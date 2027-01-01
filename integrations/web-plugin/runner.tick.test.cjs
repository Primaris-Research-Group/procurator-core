// 0.53.1 (web 0.60.1, Jan 1 2027; an insurer's e-signature page on the PC): "I have read and agree to the <link>Consent for …</link>". The
// real box was hidden, its label was pressed in the middle, and the middle was the link: the document opened, the box stayed empty, the step
// said done, twice. Made-up pages; needs Chrome, like the other driver tests.
const test=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,digest}=require('./runner.cjs');
const SITE='https://sign.example-lab.test',PROTO=43;
const LINK='<button type=button onclick="window.opened=(window.opened||0)+1;event.stopPropagation();event.preventDefault()" style="border:0;background:none;text-decoration:underline">Consent for Use of Electronic Signatures on Insurance Forms</button>';
const SQUARE='label{display:inline-flex;gap:10px;align-items:center;position:relative}label:before{content:"";width:18px;height:18px;border:2px solid #557;background:#fff}input:checked+label:before{background:#26c}';
const GONE='.in{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);clip-path:inset(50%)}';
const PAGES={
  clipped:`<style>${GONE}${SQUARE}</style><input class=in id=c type=checkbox><label for=c><span>I have read and agree to the ${LINK}</span></label>`,
  behind:`<style>.in{position:absolute;width:20px;height:20px;opacity:0;z-index:-1}${SQUARE}</style><div style="position:relative;z-index:0;background:#fff"><input class=in id=c type=checkbox><label for=c><span>I have read and agree to the ${LINK}</span></label></div>`,
  square:`<style>${GONE}.sq{display:inline-block;width:18px;height:18px;border:2px solid #557}</style><input class=in id=c type=checkbox><label for=c>${LINK}<span class=sq></span></label>`,
  alllink:`<style>${GONE}</style><input class=in id=c type=checkbox aria-label="Agree"><label for=c>${LINK}</label>`,
  nowhere:`<input id=c type=checkbox aria-label="Agree" style="position:absolute;opacity:0;width:1px;height:1px;clip-path:inset(50%)"><label for=c style="display:inline-block">${LINK}</label>`,
  anchor:`<label><input id=c type=checkbox style="position:absolute;opacity:0"><span style="padding-left:30px">I agree to the <a href="#t" onclick="window.opened=(window.opened||0)+1">Terms of Service, the Privacy Policy and the electronic delivery terms</a></span></label>`,
  native:`<label><input id=c type=checkbox> I agree to the <a href="#t" onclick="window.opened=(window.opened||0)+1">Terms of Service and the rest</a></label>`,
  role:`<div id=r role=checkbox aria-checked=false tabindex=0 onclick="this.setAttribute('aria-checked',this.getAttribute('aria-checked')!=='true')"><span style="display:inline-block;width:18px;height:18px;border:2px solid #557"></span> I accept the <a href="#t" onclick="window.opened=(window.opened||0)+1;event.stopPropagation()">very long terms and conditions of this service agreement</a></div>`,
  below:`<div style="height:1500px"></div><style>${GONE}${SQUARE}</style><input class=in id=c type=checkbox><label for=c><span>I have read and agree to the ${LINK}</span></label>`,
  slow:`<label><input id=c type=checkbox onclick="if(!window.k){event.preventDefault();setTimeout(()=>{window.k=1;c.checked=true},400)}"> Remember this computer</label>`,
  on:`<label><input id=c type=checkbox checked> Keep me posted about the <a href="#t">news</a></label>`,
  dead:`<label><input id=c type=checkbox onclick="return false"> Keep me posted</label>`,
  covered:`<label><input id=c type=checkbox> Keep me posted</label><div style="position:fixed;inset:0;background:#0008" onclick="window.cover=1"></div>`,
  radio:`<style>${GONE}${SQUARE}</style><input class=in id=c type=radio name=p><label for=c><span>Pay in full, see the ${LINK}</span></label>`,
  ring:`<div role=radiogroup><div id=r role=radio aria-checked=false tabindex=0 onclick="this.setAttribute('aria-checked','true')">Morning <a href="#t" onclick="window.opened=1;event.stopPropagation()">what this means for the appointment you are about to make</a></div></div>`,
};
async function lab(t,name){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1100,height:700}});
  await context.route(/example-lab\.test/,r=>r.fulfill({contentType:'text/html; charset=utf-8',body:'<!doctype html><meta charset=utf-8><title>Sign</title><body style="font:14px sans-serif;padding:60px">'+PAGES[name]+'<p><button id=go onclick="window.went=(window.went||0)+1">Continue</button>'}));
  const page=await context.newPage();await page.goto(SITE+'/'+name);
  const base={connectUrl:'unused',proto:PROTO,origin:SITE,site_domain:'example-lab.test',url:SITE+'/'+name,relaxed:true},connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const snap=async()=>(await run({...base,operation:'snapshot'},()=>{},connect)).snapshot,choice=s=>s.controls.find(c=>['checkbox','radio'].includes(c.type)||['checkbox','radio'].includes(c.role));
  const press=async(more=[])=>{const s=await snap(),c=choice(s),events=[];assert.ok(c,name+' is listed');
    const r=await run({...base,operation:'act',expected:digest(s),expected_mode:'full',steps:[{kind:'click',ref:c.ref,control:c},...more.map(l=>{const k=s.controls.find(x=>x.label===l);return {kind:'click',ref:k.ref,control:k};})]},e=>events.push(e),connect);return {...r,events,ref:c.ref};};
  const state=()=>page.evaluate(()=>({set:window.c?c.checked:r.getAttribute('aria-checked')==='true',opened:window.opened||0,went:window.went||0,cover:window.cover||0}));
  return {page,press,state};
}
for(const name of ['clipped','behind','square','alllink','nowhere','anchor','native','role','below','slow'])test('a tick goes on the box, never on the link in its words: '+name,async t=>{
  const {press,state}=await lab(t,name),r=await press();assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.deepEqual(await state(),{set:true,opened:0,went:0,cover:0});assert.deepEqual(r.ticks,[{ref:r.ref,ok:true,checked:true}]);assert.equal(r.events.filter(e=>e.event==='effect_started').length,1,'one press');
});
test('a box that is ticked is emptied, and the answer says so',async t=>{const {press,state}=await lab(t,'on'),r=await press();assert.equal(r.ok,true);assert.equal((await state()).set,false);assert.deepEqual(r.ticks.map(x=>[x.ok,x.checked]),[[true,false]]);});
test('a box the page keeps empty is not a step that was done, and the button after it is not pressed',async t=>{
  const {press,state}=await lab(t,'dead'),r=await press(['Continue']);
  assert.deepEqual([r.ok,r.kind,r.reason,r.steps_done,r.send_held],[false,'fields_incomplete','choice_not_registered',0,true]);assert.deepEqual(r.ticks,[{ref:r.ref,ok:false,checked:false}]);assert.deepEqual(await state(),{set:false,opened:0,went:0,cover:0});
});
test('a box that took the tick lets the next step of the action go on',async t=>{const {press,state}=await lab(t,'clipped'),r=await press(['Continue']);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(await state(),{set:true,opened:0,went:1,cover:0});});
test('a box under something else is not pressed, by mouse or by key',async t=>{const {press,state}=await lab(t,'covered'),r=await press();assert.deepEqual([r.ok,r.kind,r.reason],[false,'not_dispatched','control_not_clickable']);assert.deepEqual(await state(),{set:false,opened:0,went:0,cover:0});});
for(const name of ['radio','ring'])test('a round choice with a link in its words: '+name,async t=>{const {press,state}=await lab(t,name),r=await press();assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(await state(),{set:true,opened:0,went:0,cover:0});assert.equal(r.ticks,undefined);});
