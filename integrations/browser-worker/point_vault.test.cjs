'use strict';
// 1.9.9 (Dec 31 2026): the vault signs in at the places the owner approved on a picture (point_vault.cjs through vault_driver.cjs, as the
// worker runs it: one process a step). Pages that look alike and are built differently must all end signed in, with the same marks.
// Made-up pages and a made-up login only. No page tells the driver anything about how it is built.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn}=require('node:child_process');
require('../web-plugin/driver-test-env.cjs');
const {chromePath}=require('../web-plugin/driver-test-env.cjs');
const P=require('./point_pages.cjs'),chrome=chromePath();
let a,b,base,other,proc,dir,port,browser;const opts={skip:chrome?false:'no Chrome here'};
const freePort=()=>new Promise(r=>{const s=net.createServer().listen(0,'127.0.0.1',()=>{const n=s.address().port;s.close(()=>r(n));});});
test.before(async()=>{if(!chrome)return;
  b=await P.serve(0,()=>'');other='http://localhost:'+b.address().port;a=await P.serve(0,()=>other);base='http://127.0.0.1:'+a.address().port;
  dir=fs.mkdtempSync(path.join(os.tmpdir(),'pv-'));port=await freePort();
  proc=spawn(chrome,['--headless=new','--no-sandbox','--remote-debugging-port='+port,'--user-data-dir='+dir,'--window-size=1000,787','about:blank'],{stdio:'ignore'});
  for(let i=0;i<60;i++){try{if((await fetch('http://127.0.0.1:'+port+'/json/version')).ok)break;}catch{}await new Promise(r=>setTimeout(r,250));}
  browser=await require(process.env.PROCURATOR_PLAYWRIGHT_PATH).chromium.connectOverCDP('http://127.0.0.1:'+port);
});
test.after(async()=>{await browser?.close().catch(()=>{});if(proc){const gone=new Promise(r=>proc.once('exit',r));proc.kill('SIGKILL');await gone;}a?.close();b?.close();
  try{if(dir)fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:200});}catch{}});     // Chrome's helpers may still be writing there: not a test result
const OUT=[];                                        // everything the driver ever answered: searched for the password at the end
function run(input,env={}){return new Promise(res=>{
  const c=spawn(process.execPath,[path.join(__dirname,'vault_driver.cjs')],{env:{...process.env,...env,PROCURATOR_VAULT_TEST_ORIGINS:base+','+other}});let o='',e='';
  c.stdout.on('data',d=>o+=d);c.stderr.on('data',d=>e+=d);c.on('close',()=>{OUT.push(o,e);let j;try{j=JSON.parse(o.trim().split('\n').pop());}catch{j={bad:o.slice(0,200)+e.slice(0,400)};}res(j);});
  c.stdin.end(JSON.stringify({connectUrl:'http://127.0.0.1:'+port,origins:[base],...input}));});}
const open=(name,x={})=>run({op:'prepare',point:true,login_url:base+'/'+name,...x});
const mk=(o,role,at,x={})=>({role,x:Math.round(P.AT[at||{user_id:'user',password:'pw',press:'go'}[role]][0]*o.w/size.w),y:Math.round(P.AT[at||{user_id:'user',password:'pw',press:'go'}[role]][1]*o.h/size.h),frame:'',label:role==='press'?'Log In':'',clear:false,...x});
let size={w:1000,h:700};
const page=()=>browser.contexts()[0].pages().filter(p=>!p.isClosed())[0];
const measure=async()=>{const p=browser.contexts()[0].pages().slice(-1)[0];size=await p.evaluate(()=>({w:innerWidth,h:innerHeight}));};
const fill=(o,marks,x={})=>run({op:'pt_fill',origin:o.origin,sig:o.sig,marks,signed:true,secret:{username:P.USER,password:P.PW},...x});
const title=async()=>{const p=browser.contexts()[0].pages().slice(-1)[0];return p.title();};

test('five builds of one form, one list of marks: each ends signed in',opts,async()=>{
  for(const name of ['plain','shadow','frame','canvas','canvasinput']){
    const o=await open(name);assert.equal(o.ok,true,name+' '+JSON.stringify(o).slice(0,300));assert.equal(o.origin,base);await measure();
    const frame=name==='frame'?other:'',marks=[mk(o,'user_id','',{frame}),mk(o,'password','',{frame}),mk(o,'press','',{frame})];
    if(name==='frame'){
      const no=await fill(o,marks);assert.equal(no.reason,'box_in_frame_of_other_site',JSON.stringify(no).slice(0,200));assert.equal(no.typed,false);
    }
    const x=name==='frame'?{origins:[base,other]}:{};
    const w=await run({op:'pt_marks',sig:o.sig,marks,...x});assert.equal(w.ok,true,JSON.stringify(w));
    assert.deepEqual(w.marks.map(m=>m.kind),name.startsWith('canvas')?['drawn','drawn','drawn']:['text','password','control'],name);
    const r=await fill(o,marks,x);assert.equal(r.status,'next',name+' '+JSON.stringify(r).slice(0,300));assert.equal(r.typed,true);assert.match(await title(),/^SIGNED IN /,name);
    assert.ok(r.shot.length>1000);assert.equal(r.address.ok,true);
  }
});
test('typing that shows nowhere stops before the password',opts,async()=>{
  const o=await open('plain');await measure();const off=[{...mk(o,'user_id'),x:Math.round(700*o.w/size.w)},{...mk(o,'password'),x:Math.round(700*o.w/size.w)}];
  const r=await fill(o,off);assert.equal(r.reason,'not_typed_as_expected',JSON.stringify(r).slice(0,200));assert.equal(r.typed,false);
});
test('two screens: the user ID, then the password on the next one',opts,async()=>{
  const o=await open('twostep');await measure();
  const r=await fill(o,[mk(o,'user_id'),mk(o,'press','go',{label:'Continue'})]);assert.equal(r.status,'next',JSON.stringify(r).slice(0,200));assert.equal(r.typed,false);assert.equal(r.moved,true);
  const n=await fill(r,[mk(r,'password'),mk(r,'press')],{signed:false});assert.equal(n.status,'next',JSON.stringify(n).slice(0,200));assert.match(await title(),/^SIGNED IN /);
});
test('boxes a site guards: read only until clicked, words over the box, a list, a button that wakes up',opts,async()=>{
  const o=await open('guarded');await measure();
  const marks=[mk(o,'user_id'),mk(o,'password'),mk(o,'extra','org'),mk(o,'press')];
  const w=await run({op:'pt_marks',sig:o.sig,marks});assert.deepEqual(w.marks.map(m=>m.kind),['text','control','control','control'],JSON.stringify(w));assert.equal(w.marks[2].tag,'select');assert.equal(w.marks[3].disabled,true);
  const r=await fill(o,marks,{secret:{username:P.USER,password:P.PW,extra:'South'}});assert.equal(r.status,'next',JSON.stringify(r).slice(0,200));assert.match(await title(),/^SIGNED IN /);
});
test('nothing is typed when the page is not the one he approved',opts,async()=>{
  let o=await open('plain');await measure();
  await page().evaluate(()=>{const n=document.createElement('div');n.style='height:60px;background:#fde68a';document.body.prepend(n);u.style.top='260px';});
  let r=await fill(o,[mk(o,'user_id'),mk(o,'password'),mk(o,'press')]);assert.equal(r.status,'place_changed');assert.equal(r.typed,false);
  o=await open('plain');r=await fill({...o,origin:'https://bank.example'},[mk(o,'password')]);assert.equal(r.reason,'wrong_address');
  o=await open('cleartext');const pw=[mk(o,'user_id'),mk(o,'password'),mk(o,'press')];
  r=await fill(o,pw);assert.equal(r.reason,'password_box_shows_text');assert.equal(r.typed,false);assert.equal(await page().evaluate(()=>u.value+p.value),'');
  r=await fill(o,[pw[0],{...pw[1],clear:true},pw[2]],{signed:false});assert.equal(r.reason,'password_box_shows_text','only his passkey can allow that box');
  o=await open('plain');r=await fill(o,[mk(o,'password','go'),mk(o,'press')]);assert.equal(r.reason,'mark_is_not_a_box',JSON.stringify(r).slice(0,200));
  o=await open('plain');r=await fill(o,[mk(o,'user_id','pw')]);assert.equal(r.reason,'mark_is_a_password_box');
  o=await open('plain');r=await fill(o,[mk(o,'user_id'),{...mk(o,'password'),frame:'https://other.example'}]);assert.equal(r.reason,'box_in_another_frame');
});
test('on the way to the form: one press at a time, never another company, a purchase, or with a password on the page',opts,async()=>{
  const o=await open('front');await measure();const at=(x,y)=>({x:Math.round(x*o.w/size.w),y:Math.round(y*o.h/size.h)});
  const p=(m,label)=>run({op:'pt_press',sig:o.sig,mark:m,label});
  assert.equal((await p(at(610,220),'Sign in')).reason,'press_refused_social_sign_in');assert.equal((await p(at(610,280),'Sign in')).reason,'press_refused_label');
  const n=await p(at(610,520),'Reject optional cookies');assert.equal(n.ok,true,JSON.stringify(n).slice(0,200));
  const f=await run({op:'pt_press',sig:n.sig,mark:at(740,34),label:'Sign in'});assert.equal(f.ok,true,JSON.stringify(f).slice(0,200));assert.equal(await page().evaluate(()=>location.pathname),'/plain');
  await page().fill('#p','left here');assert.equal((await run({op:'pt_press',sig:f.sig,mark:at(300,360),label:'Log In'})).reason,'password_on_page');
});
test('the way in: the front page, its Log In, a list set by its words, Continue, then the form',opts,async()=>{
  const go=(o,x)=>run({op:'pt_press',sig:o.sig,login_url:base+'/plain',...x}),px=(o,x,y)=>({x:Math.round(x*o.w/size.w),y:Math.round(y*o.h/size.h)});
  let o=await open('gone');assert.equal(o.ok,true);await measure();                                  // an old saved address (404): the driver already went to the front page, or shows the error page
  o=await go(o,{home:true});assert.equal(o.ok,true,JSON.stringify(o).slice(0,200));assert.equal(await page().title(),'Insurer');await measure();
  o=await go(o,{mark:px(o,860,40),label:'Log In'});assert.equal(o.ok,true);
  const list=px(o,780,140);
  let r=await go(o,{mark:list,label:'Access your policy'});assert.equal(r.reason,'press_target_is_a_list');assert.deepEqual(r.choices,['Auto','Homeowners and renters','Umbrella']);assert.equal(r.now,'Auto');
  r=await go(o,{mark:list,label:'',choose:'Boat'});assert.equal(r.reason,'press_no_such_choice');assert.equal(await page().evaluate(()=>pr.value),'Auto');
  o=await go(o,{mark:list,label:'Access your policy',choose:'homeowners'});assert.equal(o.ok,true,JSON.stringify(o).slice(0,200));assert.equal(await page().evaluate(()=>pr.value),'Homeowners and renters');
  o=await go(o,{mark:px(o,700,210),label:'Continue'});assert.equal(o.ok,true);await measure();
  assert.match(await page().evaluate(()=>document.body.innerText),/Homeowners and renters/);
  const f=await fill(o,[mk(o,'user_id'),mk(o,'password'),mk(o,'press')]);assert.equal(f.status,'next');assert.equal(await page().title(),'SIGNED IN '+P.USER);
  // a list the page draws: choose opens it, its choices are on the next picture and are pressed
  o=await open('drawnlist');await measure();o=await go(o,{mark:px(o,300,200),label:'Choose an account type',choose:'Personal'});assert.equal(o.ok,true);assert.equal(await page().evaluate(()=>m.hidden),false);
  o=await go(o,{mark:px(o,300,240),label:'Personal'});assert.equal(o.ok,true);assert.equal(await page().title(),'PERSONAL');
});
test('the same place though it looks different: a button that wakes up, a form that moves, a box that is filled, a page behind a notice',opts,async()=>{
  for(const name of ['wakes','pushes','fades']){
    const o=await open(name);await measure();await new Promise(r=>setTimeout(r,900));const see=await run({op:'pt_marks',sig:o.sig,marks:[mk(o,'user_id'),mk(o,'press')]});assert.equal(see.ok,true,name+' '+JSON.stringify(see));await new Promise(r=>setTimeout(r,900));const f=await fill(o,[mk(o,'user_id'),mk(o,'password'),mk(o,'press')]);
    assert.equal(f.status,'next',name+' '+JSON.stringify({...f,shot:0,sig:0,typed_at:0}).slice(0,300));assert.equal(await page().title(),'SIGNED IN '+P.USER,name);
  }
  // the second screen: the filled box is grey on the picture, and marking it again is no "change"
  let o=await open('again');await measure();let f=await fill(o,[mk(o,'user_id'),mk(o,'press')]);assert.equal(f.status,'next');
  const m=await run({op:'pt_marks',sig:f.sig,marks:[mk(f,'user_id'),mk(f,'password'),mk(f,'press')]});assert.equal(m.ok,true,JSON.stringify(m).slice(0,300));assert.deepEqual(m.marks.map(x=>x.kind),['text','password','control']);
  f=await fill(f,[mk(f,'user_id'),mk(f,'password'),mk(f,'press')]);assert.equal(f.status,'next');assert.equal(await page().title(),'SIGNED IN '+P.USER);
  // before anything is typed, a control with the words the agent gave is the one it saw; with other words it is not
  o=await open('notice');await measure();await page().evaluate(()=>{document.body.style.background='#335';si.style.color='#fff';});
  const at={x:Math.round(740*o.w/size.w),y:Math.round(40*o.h/size.h)};
  let r=await run({op:'pt_press',sig:o.sig,mark:at,label:'Register here'});assert.equal(r.reason,'place_changed');assert.ok(r.changed.share>0.08);
  r=await run({op:'pt_press',sig:o.sig,mark:at,label:'Sign In (top right)'});assert.equal(r.ok,true,JSON.stringify({...r,shot:0,sig:0}));assert.match(page().url(),/plain$/);
});
test('a sign-in that opens in a new tab, one of another website, and pages that send the reader on',opts,async()=>{
  const px=(o,x,y)=>({x:Math.round(x*o.w/size.w),y:Math.round(y*o.h/size.h)}),tabs=()=>browser.contexts()[0].pages().filter(p=>!p.isClosed());
  let o=await open('tabs');await measure();let r=await run({op:'pt_press',sig:o.sig,mark:px(o,720,30),label:'Sign in'});
  assert.equal(r.ok,true,JSON.stringify({...r,shot:0,sig:0}));assert.equal(tabs().length,1);assert.match(tabs()[0].url(),/plain$/);await measure();
  const f=await fill(r,[mk(r,'user_id'),mk(r,'password'),mk(r,'press')]);assert.equal(f.status,'next');assert.equal(await page().title(),'SIGNED IN '+P.USER);
  o=await open('tabs');await measure();r=await run({op:'pt_press',sig:o.sig,mark:px(o,520,30),label:'Log in partner'});
  assert.equal(r.ok,true);assert.equal(tabs().length,1);assert.match(tabs()[0].url(),/tabs$/,'the other website\'s tab is closed');
  o=await open('tabs');await measure();r=await run({op:'pt_press',sig:o.sig,mark:px(o,320,30),label:'Member log in'});
  assert.equal(r.ok,true,JSON.stringify({...r,shot:0,sig:0}));assert.match(tabs()[0].url(),/(hop2|plain)$/);
});
test('a page that keeps Chrome busy does not hold the step; the next look finds the form',opts,async()=>{
  let o=await open('busy');await measure();const t0=Date.now();
  let r=await run({op:'pt_press',sig:o.sig,mark:{x:Math.round(740*o.w/size.w),y:Math.round(40*o.h/size.h)},label:'Log in'},{PROCURATOR_VAULT_LIMIT_MS:'5000'});
  assert.equal(r.reason,'place_changed');assert.equal(r.slow,true);assert.ok(Date.now()-t0<8000);
  r=await run({op:'pt_press',sig:null,scroll:'none'});assert.equal(r.ok,true,JSON.stringify({...r,shot:0,sig:0}));assert.match(page().url(),/plain$/);
});
test('the next box lies below the window: scrolled to after the typing, the filled box still covered',opts,async()=>{
  let o=await open('below');await measure();let f=await fill(o,[mk(o,'user_id')]);assert.equal(f.status,'next');
  let r=await run({op:'pt_again',typed_at:f.typed_at,scroll:'down',secret:{username:P.USER}});assert.equal(r.ok,true,JSON.stringify({...r,shot:0,sig:0}).slice(0,200));
  const y=await page().evaluate(()=>scrollY);assert.ok(y>200,'scrolled '+y);const at=(x,py)=>({x:Math.round(x*r.w/size.w),y:Math.round((py-y)*r.h/size.h)});
  f=await run({op:'pt_fill',origin:r.origin,sig:r.sig,marks:[{role:'password',...at(300,900),frame:'',label:'Password'},{role:'press',...at(300,960),frame:'',label:'Log In'}],signed:true,secret:{password:P.PW}});
  assert.equal(f.status,'next',JSON.stringify({...f,shot:0,sig:0,typed_at:0}).slice(0,300));assert.equal(await page().title(),'SIGNED IN '+P.USER);
  // a page that draws its boxes is not moved: only their places are known
  o=await open('canvas');await measure();f=await fill(o,[mk(o,'user_id')]);assert.ok(f.typed_at.areas.every(a=>a.drawn));
  await page().evaluate(()=>{document.body.style.height='3000px';});r=await run({op:'pt_again',typed_at:f.typed_at,scroll:'down',secret:{username:P.USER}});assert.equal(await page().evaluate(()=>scrollY),0);
});
test('a page that reads like a human check is shown, with a note; nothing on it is pressed',opts,async()=>{
  let o=await open('robot');assert.equal(o.ok,true,JSON.stringify(o).slice(0,300));assert.equal(o.wall,true);assert.ok(o.shot.length>1000);
  await measure();const m={x:Math.round(150*o.w/size.w),y:Math.round(150*o.h/size.h)};
  const r=await run({op:'pt_press',sig:o.sig,mark:m,label:'Press and hold'});assert.equal(r.ok,false);assert.equal(r.reason,'site_wants_human_check');
  o=await open('smallprint');assert.equal(o.ok,true);assert.equal(o.wall,true,'a script cannot tell this form from a check');await measure();
  const f=await fill(o,[mk(o,'user_id'),mk(o,'press')],{username:P.USER});assert.equal(f.status,'next',JSON.stringify({...f,shot:0,sig:0,typed_at:0}).slice(0,300));assert.equal(await page().title(),'NEXT');
  assert.equal((await open('plain')).wall,undefined);
});
test('a refused password: the picture hides what was typed and his user ID; then the box is emptied',opts,async()=>{
  const H=require('./hands.cjs'),o=await open('wrong');await measure();
  const r=await fill(o,[mk(o,'user_id'),mk(o,'password'),mk(o,'press')]);assert.equal(r.status,'next',JSON.stringify(r).slice(0,200));assert.equal(await title(),'REFUSED');
  // the page's own words are back after the picture
  assert.match(await page().evaluate(()=>m.textContent),new RegExp(P.USER));
  if(process.env.KEEP_PICTURES)fs.writeFileSync(process.env.KEEP_PICTURES,Buffer.from(r.shot,'base64'));
  const again=await run({op:'pt_again',typed_at:r.typed_at,secret:{username:P.USER}});assert.equal(again.ok,true);assert.ok(again.shot.length>1000);
  assert.equal((await run({op:'pt_clear'})).ok,true);
});
test('the password is in no answer and no error line of the driver',opts,()=>{const all=OUT.join('\n');assert.ok(OUT.length>30);assert.equal(all.includes(P.PW),false);assert.equal(all.includes(P.USER),false);assert.equal(all.includes(Buffer.from(P.PW).toString('base64').slice(0,12)),false);});
