// 0.53.0 (web 0.60.0, Dec 31): the picture for the assistant, steps at a mark on it, and the gestures, through the driver's own run().
// Made-up pages that look the same and are built differently (../browser-worker/point_pages.cjs). Needs Chrome, like the other driver tests.
const test=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,digest,snapshot}=require('./runner.cjs'),{PAGES,AT}=require('../browser-worker/point_pages.cjs');
const SITE='https://forms.example-lab.test',PROTO=43;
const FORM=`<!doctype html><meta charset=utf-8><title>Form</title><body style="margin:0;font:14px sans-serif">
<div style="position:absolute;left:40px;top:40px">Contact</div><input id=a style="position:absolute;left:40px;top:60px;width:220px;height:28px"><div style="position:absolute;left:40px;top:100px">Phone</div><input id=ph style="position:absolute;left:40px;top:120px;width:220px;height:28px">
<div style="position:absolute;left:300px;top:40px">Notes</div><textarea id=n style="position:absolute;left:300px;top:60px;width:220px;height:60px"></textarea>
<input id=sec name=pin type=password style="position:absolute;left:40px;top:200px;width:220px;height:28px"><button id=go style="position:absolute;left:40px;top:260px;width:120px;height:30px" onclick="window.sent=(window.sent||0)+1">Submit</button>
<input id=sg role=combobox aria-label="City" aria-autocomplete=list aria-controls=lb style="position:absolute;left:300px;top:200px;width:220px;height:28px"><ul id=lb role=listbox style="position:absolute;left:300px;top:230px"></ul>
<div id=row role=button tabindex=0 aria-label="Open record" style="position:absolute;left:300px;top:300px;width:200px;height:30px;background:#eee">Open record</div>
<script>sg.addEventListener('keyup',()=>{lb.innerHTML=sg.value?'<li role=option>'+sg.value+' City</li>':''});row.onkeydown=e=>{if(e.key===' '||e.key==='Enter'){window.opened=e.key;e.preventDefault()}};</script>`;
async function lab(t,name,o={}){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1000,height:700},...o});
  await context.route(/example-lab\.test/,r=>{const u=new URL(r.request().url()),k=u.pathname.slice(1);r.fulfill({contentType:'text/html; charset=utf-8',body:k==='form'?FORM:PAGES[k]('','https://other.example-lab.test')});});
  const page=await context.newPage();await page.goto(SITE+'/'+name);await page.waitForTimeout(150);
  const connect=async()=>({contexts:()=>[context],close:async()=>{}}),base={connectUrl:'unused',proto:PROTO,origin:SITE,site_domain:'example-lab.test',url:SITE+'/'+name,relaxed:true};
  const op=(operation,more={})=>run({...base,operation,...more},()=>{},connect);
  const act=async(steps,more={})=>{const s=(await op('snapshot')).snapshot;return op('act',{expected:digest(s),expected_mode:'full',steps:typeof steps==='function'?steps(s):steps,...more});};
  // a mark as the server makes it: the place, and what the driver said is there
  const at=async(see,x,y)=>{const m={x:x*see.shot.w/1000,y:y*see.shot.h/700},u=await op('under',{shot:see.shot.sig,marks:[m]});assert.equal(u.ok,true,JSON.stringify(u));return {...m,what:u.marks[0]};};
  return {page,op,act,at};
}
const find=(s,label)=>s.controls.find(c=>c.label===label);

test('see: a picture of at most 1,200 pixels, with what a later step needs to know the place again; scrolling goes by the wheel',async t=>{
  const {page,op}=await lab(t,'gestures'),r=await op('see');
  assert.equal(r.ok,true);assert.equal(Buffer.from(r.image_b64,'base64')[0],0xff);assert.deepEqual([r.shot.w,r.shot.h],[1000,700]);assert.match(r.shot.sha,/^[0-9a-f]{64}$/);assert.ok(r.shot.sig.data.length<60000);
  assert.equal((await op('see',{scroll:'down'})).ok,true);assert.ok(await page.evaluate(()=>scrollY)>300);
  await op('see',{scroll:'top'});assert.equal(await page.evaluate(()=>scrollY),0);
});
test('typing and pressing at marks: a form of ordinary boxes, read back; two boxes and a third in one action',async t=>{
  const {page,op,act,at}=await lab(t,'form'),see=await op('see');
  const A=await at(see,150,74),P=await at(see,150,134),N=await at(see,400,90);assert.deepEqual([A.what.label,P.what.label,N.what.label],['Contact','Phone','Notes']);assert.equal(N.what.multiline,true);
  const r=await act([{kind:'fill',at:A,value:'Pat Example'},{kind:'fill',at:P,value:'555 010 0199'},{kind:'fill',at:N,value:'Line one\nline two'}],{shot:see.shot.sig});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));assert.deepEqual(r.fills.map(f=>[f.ok,f.method]),[[true,'keys'],[true,'keys'],[true,'keys']]);
  assert.deepEqual(await page.evaluate(()=>[a.value,ph.value,n.value]),['Pat Example','555 010 0199','Line one\nline two']);assert.equal(JSON.stringify(r.fills).includes('Pat'),false);
  // the picture is old now: the same marks are refused, nothing is pressed
  const again=await act([{kind:'fill',at:A,value:'Other'}],{shot:see.shot.sig});assert.deepEqual([again.ok,again.kind,again.reason],[false,'not_dispatched','place_changed']);
  const see2=await op('see'),go=await at(see2,100,275);const sent=await act([{kind:'click',at:go}],{shot:see2.shot.sig});assert.equal(sent.ok,true);assert.equal(await page.evaluate(()=>window.sent),1);
});
test('a drawn page: the text is typed at the mark, and counts as typed only when the picture there changed',async t=>{
  const {page,op,act,at}=await lab(t,'canvasinput'),see=await op('see'),U=await at(see,...AT.user);assert.equal(U.what.kind,'drawn');assert.equal(U.what.label,'');
  const r=await act([{kind:'fill',at:U,value:'Pat'}],{shot:see.shot.sig});assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(r.fills[0].seen_on_picture,true);
  const see2=await op('see'),off=await at(see2,700,600),n=await act([{kind:'fill',at:off,value:'zzz'}],{shot:see2.shot.sig});
  assert.deepEqual([n.ok,n.kind],[false,'fields_incomplete']);await page.close();
});
test('never at a mark: a password box, a code or card box, a line break into a one-line box, a button typed into',async t=>{
  const {page,op,act,at}=await lab(t,'form');await page.evaluate(()=>{a.autocomplete='cc-number'});const see=await op('see');
  for(const [x,y,value] of [[150,214,'secret'],[150,74,'4111'],[150,134,'one\ntwo'],[100,275,'x']]){
    const r=await act([{kind:'fill',at:await at(see,x,y),value}],{shot:see.shot.sig});assert.deepEqual([r.ok,r.kind,r.reason],[false,'not_dispatched','manual_input_required'],x+','+y);}
  const r=await act([{kind:'click',at:await at(see,150,214)}],{shot:see.shot.sig});assert.equal(r.reason,'manual_input_required');
  assert.deepEqual(await page.evaluate(()=>[a.value,ph.value,sec.value,window.sent]),['','','',undefined]);
});
test('what the server was told must be what is there: a mark whose element was swapped is not pressed',async t=>{
  const {page,op,act,at}=await lab(t,'form'),see=await op('see'),go=await at(see,100,275);
  await page.evaluate(()=>{go.setAttribute('aria-label','Delete account')});
  const s=(await op('snapshot')).snapshot,r=await op('act',{expected:digest(s),steps:[{kind:'click',at:go}],shot:see.shot.sig});
  assert.deepEqual([r.ok,r.kind,r.reason],[false,'not_dispatched','page_changed']);assert.equal(await page.evaluate(()=>window.sent),undefined);
});
test('marked: the card\'s picture has the marks, the page does not',async t=>{
  const {page,op}=await lab(t,'form'),see=await op('see'),before=await page.content();
  const r=await op('marked',{shot:see.shot.sig,marks:[{x:150,y:74},{x:100,y:275}]});assert.equal(r.ok,true);assert.equal(Buffer.from(r.image_b64,'base64').toString('latin1',1,4),'PNG');assert.equal(await page.content(),before);
  await page.evaluate(()=>{document.body.style.marginTop='80px';for(const e of document.querySelectorAll('input,div,button,textarea'))e.style.top=parseInt(e.style.top)+80+'px'});
  assert.deepEqual((({ok,kind,reason,mark})=>({ok,kind,reason,mark}))(await op('marked',{shot:see.shot.sig,marks:[{x:150,y:74}]})),{ok:false,kind:'place_changed',reason:'page_changed',mark:0});
});
test('gestures on listed controls: double, hold, hover and what it shows, a page-drawn slider and a range, a caught file window',async t=>{
  const {page,op,act}=await lab(t,'gestures'),L=()=>page.evaluate(()=>window.L.splice(0));
  let r=await act(s=>[{kind:'click',control:find(s,'Open row'),press:'double'}]);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(await L(),['click','click','double']);
  r=await act(s=>[{kind:'click',control:find(s,'Hold'),press:'hold',ms:700}]);assert.equal(r.ok,true);assert.match((await L())[0],/^held:0\.[78]$/);
  r=await act(s=>[{kind:'hover',control:s.controls.find(c=>/^Menu/.test(c.label))}]);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(r.gesture.shown_by_hover.map(x=>x.label),['Inner']);
  const inner=r.gesture.shown_by_hover[0].ref;r=await act(s=>[{kind:'click',control:s.controls.find(c=>c.ref===inner)}]);assert.equal(r.ok,true);assert.deepEqual(await L(),['inner'],'the hover outlived the read');
  r=await act(s=>[{kind:'slide',control:find(s,'Price'),value:62}]);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(r.gesture.slide.now,62);
  r=await act(s=>[{kind:'slide',control:find(s,'Distance'),value:17}]);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(await page.evaluate(()=>rg.value),'17');
  r=await act(s=>[{kind:'slide',control:find(s,'Distance'),value:900}]);assert.equal(r.reason,'manual_input_required');
  r=await act(s=>[{kind:'click',control:find(s,'Choose file')}]);assert.equal(r.gesture.file_chooser_opened,true);
});
test('drag from a mark to a mark; right-click says whether the page has a menu of its own',async t=>{
  const {page,op,act,at}=await lab(t,'gestures'),L=()=>page.evaluate(()=>window.L.splice(0));let see=await op('see');
  let r=await act([{kind:'drag',at:await at(see,60,165),to:{at:await at(see,370,190)}}],{shot:see.shot.sig});assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.deepEqual(await L(),['drop:x']);
  see=await op('see');r=await act([{kind:'click',press:'right',at:await at(see,560,220)}],{shot:see.shot.sig});assert.deepEqual([r.ok,r.gesture.menu],[true,'page']);
  see=await op('see');r=await act([{kind:'click',press:'right',at:await at(see,720,220)}],{shot:see.shot.sig});assert.deepEqual([r.ok,r.gesture.menu],[true,'none']);
});
test('typed: a list that answers to keys opens and stays; Space presses a row that is not a text box',async t=>{
  const {page,act}=await lab(t,'form');
  let r=await act(s=>[{kind:'fill',control:find(s,'City'),value:'Macon',typed:true}]);assert.equal(r.ok,true);assert.ok(r.snapshot.controls.some(c=>c.role==='option'&&c.label==='Macon City'));
  r=await act(s=>[{kind:'click',by_key:'Space',control:find(s,'Open record')}]);assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(await page.evaluate(()=>window.opened),' ');
});
