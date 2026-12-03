// 0.34.3 (Nov 11): ChatGPT Library listing and reading, read-only; Office originals told apart.
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,libraryFiles,kindOf}=require('./runner.cjs');
const data={items:[{id:'file-aaa111',name:'Oct13 recollection v2.docx',mime_type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document',size_bytes:18000,created_at:'2026-11-10T21:00:00Z',source:'uploaded'},
  {id:'file-bbb222',name:'CPC_November_2026.pptx',mime_type:'application/vnd.openxmlformats-officedocument.presentationml.presentation',size_bytes:900000,created_at:1794400000},
  {id:'conv-1',title:'A chat title without extension'}]};
const html=`<aside><a href="/c/abc">Unrelated chat history</a></aside><main><h1>Library</h1><div id=list></div></main><script>
fetch('/backend-api/files/library?limit=50').then(r=>r.json()).then(d=>{for(const f of d.items.filter(x=>x.name)){
  const row=document.createElement('div');row.setAttribute('role','row');
  row.innerHTML='<button class=open>'+f.name+'</button><span>'+f.size_bytes+' bytes</span><button aria-label="Delete '+f.name+'" onclick="window.deleted=true">x</button><button aria-label="Download" onclick="window.downloaded=true">d</button>';
  row.querySelector('.open').onclick=()=>document.body.insertAdjacentHTML('beforeend','<section role=dialog><header data-testid=viewer-header>'+f.name+'</header><div><pre>Library text of '+f.name+': a fictional fixture used only to test read-only preview reading. Nothing here authorizes any action.</pre></div></section>');
  document.getElementById('list').appendChild(row);}});</script>`;
async function setup(t,page_html=html,json=data){
 const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
 const page=await browser.newPage();
 await page.route('https://chatgpt.com/**',route=>/backend-api/.test(route.request().url())?route.fulfill({body:JSON.stringify(json),contentType:'application/json'}):route.fulfill({body:page_html,contentType:'text/html'}));
 return {page,input:{connectUrl:'unused',origin:'https://chatgpt.com',read_url:'https://chatgpt.com/library',project_scope:true,wait_seconds:0},connect:async()=>({contexts:()=>browser.contexts(),close:async()=>{}})};
}
test('library lists files from the page data, filters by name, and clicks nothing',async t=>{
 const {page,input,connect}=await setup(t),events=[];
 const r=await run({...input,operation:'chatgpt_library'},e=>events.push(e),connect);
 assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.library.source,'site_data');
 assert.deepEqual(r.library.files.map(f=>f.name),['Oct13 recollection v2.docx','CPC_November_2026.pptx']);
 assert.equal(r.library.files[0].created,'2026-11-10 21:00 UTC');assert.equal(r.library.files[1].size_bytes,900000);
 const q=await run({...input,operation:'chatgpt_library',query:'cpc'},()=>{},connect);
 assert.deepEqual(q.library.files.map(f=>f.name),['CPC_November_2026.pptx']);assert.equal(q.library.total_seen,2);
 assert.equal(await page.evaluate(()=>window.deleted||window.downloaded),undefined);assert(!events.some(e=>e.event==='effect_started'));
});
test('library falls back to the page rows when no data is captured',async t=>{
 const rows='<main><h1>Library</h1><div role="row"><button>Hospitalco timeline.pdf</button><button aria-label="More options">…</button></div><div role="row"><button>notes.md</button></div></main>';
 const {input,connect}=await setup(t,rows,{});
 const r=await run({...input,operation:'chatgpt_library'},()=>{},connect);
 assert.equal(r.ok,true);assert.equal(r.library.source,'page_rows');assert.deepEqual(r.library.files.map(f=>f.name).sort(),['Hospitalco timeline.pdf','notes.md']);
});
test('library file opens the exact row preview, never delete or download',async t=>{
 const {page,input,connect}=await setup(t);
 const r=await run({...input,operation:'chatgpt_library_file',file_name:'Oct13 recollection v2.docx'},()=>{},connect);
 assert.equal(r.ok,true,JSON.stringify(r));assert.match(r.file.content,/Library text of Oct13 recollection v2\.docx/);
 assert.equal(r.file.library,true);assert.equal(r.file.project_url,'https://chatgpt.com/library');
 assert.equal(await page.evaluate(()=>window.deleted||window.downloaded),undefined);
 const missing=await run({...input,operation:'chatgpt_library_file',file_name:'Nope.pdf'},()=>{},connect);
 assert.equal(missing.ok,false);assert.equal(missing.kind,'file_not_found');assert(missing.available.includes('CPC_November_2026.pptx'));
});
test('a page that is not the Library is reported, not guessed',async t=>{
 const {page,input,connect}=await setup(t);
 await page.unroute('https://chatgpt.com/**');
 await page.route('https://chatgpt.com/**',route=>route.fulfill({body:'<script>history.replaceState(null,"","/")</script><main>Home</main>',contentType:'text/html'}));
 const r=await run({...input,operation:'chatgpt_library'},()=>{},connect);
 assert.equal(r.ok,false);assert.equal(r.kind,'library_unavailable',JSON.stringify(r).slice(0,600));
});
test('library data parser and Office kinds',()=>{
 assert.deepEqual(libraryFiles([{data:{files:[{file_id:'f1',filename:'a.xlsx'},{file_id:'f1',filename:'a.xlsx'},{id:'x',name:'no extension'}]}}]).map(f=>f.name),['a.xlsx']);
 const zip=names=>Buffer.concat([Buffer.from([0x50,0x4b,3,4]),Buffer.from(names.join('\n'),'latin1')]);
 assert.equal(kindOf(zip(['[Content_Types].xml','ppt/presentation.xml'])),'pptx');
 assert.equal(kindOf(zip(['xl/workbook.xml','xl/worksheets/sheet1.xml'])),'xlsx');
 assert.equal(kindOf(zip(['word/document.xml'])),'docx');
 assert.equal(kindOf(Buffer.from('%PDF-1.7')),'pdf');assert.equal(kindOf(Buffer.from('hello')),null);
});
