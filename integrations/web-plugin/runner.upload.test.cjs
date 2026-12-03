// 0.56.1 (F30, Dec 3 live test on a pet insurer's claim form): "BROWSE FILES" was a styled box whose real file input was hidden
// inside it. The step clicked the box, waited for a file chooser that never came, and ended unconfirmed. Plain pages, no packages.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const inbox=fs.mkdtempSync(path.join(os.tmpdir(),'inbox-'))+'/';
process.env.PROCURATOR_INBOX_PREFIX=inbox;
const {run,snapshot,digest}=require('./runner.cjs');
async function withBrowser(fn){
 const port=9300+Math.floor(Math.random()*600);
 const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--remote-debugging-port='+port]});
 try{const page=await browser.newPage();await fn(page,{connectUrl:'http://127.0.0.1:'+port,practice:true,url:'about:blank',origin:'null'});}finally{await browser.close();}
}
const LIST=`<p id="got">no file</p><script>for(const i of document.querySelectorAll('input[type=file]'))i.addEventListener('change',e=>{document.getElementById('got').textContent=e.target.id+':'+(e.target.files[0]||{}).name;});</script>`;
const file=()=>{const f=inbox+'invoice-'+Math.random().toString(36).slice(2)+'.bin';fs.writeFileSync(f,'%PDF-1.4 invoice');return f;};
async function upload(page,base,label,name){
 const s=await snapshot(page);const c=s.controls.find(x=>String(x.label||'').toLowerCase().includes(label));assert(c,'control '+label+' listed: '+s.controls.map(x=>x.label).join(' | '));
 return await run({...base,operation:'act',expected:digest(s),steps:[{kind:'upload',control:c,file_path:file(),file:{name,mime:'image/jpeg'}}]});
}
test('a styled box with its file input hidden inside takes the file (the claim form shape)',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(`<h1>Submit a Claim</h1><div class="zone" role="button" tabindex="0" style="padding:40px;border:1px dashed #999"><span>BROWSE FILES</span><input type="file" id="hidden" style="display:none" accept=".pdf,.jpg"></div>`+LIST);
  const out=await upload(page,base,'browse files','vet-bill.jpg');
  assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));
  assert.equal(await page.textContent('#got'),'hidden:vet-bill.jpg');
 });
});
test('a label pointing at a file input elsewhere, and a box with a nearby input, both take the file',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(`<section><label for="doc" class="btn">Add invoice</label></section><div><input type="file" id="doc" style="position:absolute;left:-9999px"></div>`+LIST);
  let out=await upload(page,base,'add invoice','a.jpg');assert.equal(out.ok,true);assert.equal(await page.textContent('#got'),'doc:a.jpg');
  await page.setContent(`<div class="card"><div class="drop"><button type="button">Choose a file</button></div><input type="file" id="near" hidden></div>`+LIST);
  out=await upload(page,base,'choose a file','b.jpg');assert.equal(out.ok,true);assert.equal(await page.textContent('#got'),'near:b.jpg');
 });
});
test('two upload widgets: each button fills its own input, never the other one',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(`<div class="w"><button type="button">Upload invoice</button><input type="file" id="inv" hidden></div><div class="w"><button type="button">Upload receipt</button><input type="file" id="rec" hidden></div>`+LIST);
  const out=await upload(page,base,'upload receipt','r.jpg');assert.equal(out.ok,true);assert.equal(await page.textContent('#got'),'rec:r.jpg');
  assert.equal(await page.evaluate(()=>document.getElementById('inv').files.length),0);
 });
});
test('an input inside a shadow root is found too',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(`<x-up id="host"></x-up>`+LIST);
  await page.evaluate(()=>{const r=document.getElementById('host').attachShadow({mode:'open'});r.innerHTML='<div role="button" tabindex="0">Browse files</div><input type="file" id="sh" style="display:none">';
   r.getElementById('sh').addEventListener('change',e=>{document.getElementById('got').textContent='sh:'+e.target.files[0].name;});});
  const out=await upload(page,base,'browse files','s.jpg');assert.equal(out.ok,true);assert.equal(await page.textContent('#got'),'sh:s.jpg');
 });
});
test('a button that creates its input only when clicked still goes through the file chooser',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(`<button id="b" onclick="const i=document.createElement('input');i.type='file';i.id='late';i.onchange=e=>{document.getElementById('got').textContent='late:'+e.target.files[0].name};i.click()">Attach document</button><p id="got">no file</p>`);
  const out=await upload(page,base,'attach document','late.jpg');assert.equal(out.ok,true);assert.equal(await page.textContent('#got'),'late:late.jpg');
 });
});
