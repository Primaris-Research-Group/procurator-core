// 0.46.2 (web 0.56.6, Dec 9, T-95): a document for a web form's text box. A text of 11,327 characters with paragraphs goes into
// a textarea whole and is read back exactly; a box that holds a long text reports its length and fingerprint to a server that
// asks for them (proto 38) and nothing new to one that does not (proto 37); and a box that swallows a bulk fill is never typed
// into key by key when the entry is long (at 25 ms a key that is almost five minutes, and a step that ends halfway): it goes to
// the native setter, and a short entry is typed as before.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.longtext.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const chrome=process.env.PROCURATOR_TEST_CHROME,pw=process.env.PROCURATOR_PLAYWRIGHT_PATH;
const {run,digest}=require('./runner.cjs');

const sha=t=>crypto.createHash('sha256').update(t,'utf8').digest('hex');
const END='\n\nPlease tell me when the repair is booked.';
const letter=(n=11327)=>{let b='';for(let i=1;b.length<n;i++)b+='WHAT NEEDS REPAIR\nParagraph '+i+' describes one room, with the dates the heating failed and who was told. "Quoted" words, an em dash — and a tab\there.\n\n';
  return b.slice(0,n-END.length)+END;};
const FORM=extra=>'<title>Repair request</title><h1>Repair request</h1><form action="/send" method="get">'+
  '<label>Building name <input name="building" value="Example Court"></label>'+
  '<label>Describe the problem <textarea name="problem" maxlength="15000" rows="8" cols="80"></textarea></label>'+
  '<button type="submit">Submit</button></form>'+(extra||'');
// A box whose script undoes any text that arrives as one insertion (a masked or "controlled" field): a key at a time is kept, and
// so is a value the page is told about with a plain input event.
const STUBBORN='<script>const t=document.querySelector("textarea");window.__keys=0;'+
  't.addEventListener("keydown",()=>{window.__keys++;});'+
  't.addEventListener("input",e=>{if(e.inputType==="insertText"&&e.data&&e.data.length>1)t.value="";});</script>';

async function lab(t,body){
  const {chromium}=require(pw);
  const browser=await chromium.launch({executablePath:chrome,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext({viewport:{width:1280,height:800}});const sent=[];
  await context.route('https://housing.example.org/**',r=>{const u=new URL(r.request().url());
    if(u.pathname==='/send'){sent.push(u.search);return r.fulfill({contentType:'text/html',body:'<title>Thanks</title>'});}
    r.fulfill({contentType:'text/html',body});});
  const page=await context.newPage();await page.goto('https://housing.example.org/repairs');
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const base={connectUrl:'unused',origin:'https://housing.example.org',url:'https://housing.example.org/repairs',relaxed:true};
  const read=async proto=>{const s=await run({...base,proto,operation:'snapshot',wait_seconds:0},()=>{},connect);assert.equal(s.ok,true,JSON.stringify(s).slice(0,300));return s.snapshot;};
  const box=snap=>snap.controls.find(c=>c.tag==='textarea');
  return {page,connect,base,read,box,sent};
}

test('a letter of 11,327 characters goes into the box whole, paragraphs included',{skip:!(chrome&&pw)&&'needs Chrome'},async t=>{
  const {page,connect,base,read,box,sent}=await lab(t,FORM());const text=letter();
  assert.equal(text.length,11327);
  const before=await read(38);
  assert.equal(box(before).maxlength,15000);assert.equal(box(before).value_len,undefined);
  const began=Date.now();
  const r=await run({...base,proto:38,operation:'act',expected:digest(before),steps:[{kind:'fill',control:box(before),value:text}]},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.deepEqual(r.fills.map(f=>[f.ok,f.method]),[[true,'fill']]);
  assert.ok(Date.now()-began<20000,'a long entry is put in at once');
  assert.equal(await page.locator('textarea').inputValue(),text);              // every character, every line break
  assert.equal(sent.length,0);
  // what a page read now says about the box
  const after=await read(38);
  assert.equal(box(after).value.length,500);assert.equal(box(after).value_truncated,true);
  assert.equal(box(after).value_len,11327);assert.equal(box(after).value_sha256,sha(text));
  assert.equal(JSON.stringify(after).includes('_value_full'),false);
  assert.equal(JSON.stringify(after).includes('Please tell me when the repair'),false,'the full text does not travel in a page read');
  // one character changed far into the text: the first 500 characters are the same, the page is not
  await page.locator('textarea').evaluate(e=>{e.value=e.value.slice(0,9000)+'X'+e.value.slice(9001);});
  const edited=await read(38);
  assert.equal(box(edited).value,box(after).value);assert.notEqual(box(edited).value_sha256,box(after).value_sha256);
  assert.notEqual(digest(edited),digest(after));
});

test('a server that does not ask (proto 37) gets the read it always got',{skip:!(chrome&&pw)&&'needs Chrome'},async t=>{
  const {page,read,box}=await lab(t,FORM());
  await page.locator('textarea').fill(letter(3000));
  const old=await read(37),now=await read(38);
  assert.equal(box(old).value_truncated,true);assert.equal('value_len' in box(old),false);assert.equal('value_sha256' in box(old),false);
  assert.equal(box(now).value_len,3000);
  // a short box never carries the new fields
  await page.locator('textarea').fill('A short note.');
  const short=await read(38);
  assert.equal(box(short).value,'A short note.');assert.equal('value_len' in box(short),false);assert.equal('value_sha256' in box(short),false);
});

test('a box that undoes a bulk fill never gets a long entry key by key',{skip:!(chrome&&pw)&&'needs Chrome'},async t=>{
  const {page,connect,base,read,box}=await lab(t,FORM(STUBBORN));const text=letter(6000).replace(/\t/g,' ');
  const before=await read(38);const began=Date.now();
  const r=await run({...base,proto:38,operation:'act',expected:digest(before),steps:[{kind:'fill',control:box(before),value:text}]},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.deepEqual(r.fills.map(f=>[f.ok,f.method]),[[true,'native_setter']]);
  assert.equal(await page.locator('textarea').inputValue(),text);
  assert.equal(await page.evaluate(()=>window.__keys),0,'no key was pressed');
  assert.ok(Date.now()-began<20000);
});

test('a short entry in such a box is still typed, as before',{skip:!(chrome&&pw)&&'needs Chrome'},async t=>{
  const {page,connect,base,read,box}=await lab(t,FORM(STUBBORN));
  const before=await read(38);
  const r=await run({...base,proto:38,operation:'act',expected:digest(before),steps:[{kind:'fill',control:box(before),value:'A short note.'}]},()=>{},connect);
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.deepEqual(r.fills.map(f=>[f.ok,f.method]),[[true,'keyboard']]);
  assert.equal(await page.locator('textarea').inputValue(),'A short note.');
  assert.ok(await page.evaluate(()=>window.__keys)>=13);
});
