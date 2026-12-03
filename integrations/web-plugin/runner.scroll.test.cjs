// web 0.36.0 (Nov 15 hotels.com / Leaveco): scrolling and whole-page reading are part of the read-only snapshot.
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest,mergeText}=require('./runner.cjs');
async function withBrowser(fn){
 const port=9300+Math.floor(Math.random()*600);
 const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--remote-debugging-port='+port]});
 try{const page=await browser.newPage();await fn(page,{connectUrl:'http://127.0.0.1:'+port,practice:true,url:'about:blank',origin:'null'});}finally{await browser.close();}
}
// Results load three at a time as the bottom comes into view, like a hotel list; a Reserve button must never be pressed.
const LAZY=`<h1>Brickell hotels</h1><div id="list"></div><div id="sentinel" style="height:10px"></div>
<script>let n=0,pressed=0;const add=()=>{for(let i=0;i<3&&n<12;i++){n++;const d=document.createElement('div');d.style.height='420px';
 d.innerHTML='<h2>Hotel '+n+'</h2><p>Fully refundable</p><p>$'+(100+n)+' total</p><button onclick="pressed++">Reserve</button>';list.appendChild(d);}};
add();new IntersectionObserver(e=>{if(e[0].isIntersecting)setTimeout(add,150);}).observe(sentinel);</script>`;
test('scroll=all reads a list that loads as you go, to the end, without pressing anything',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(LAZY);await page.waitForTimeout(200);
  const plain=(await run({...base,operation:'snapshot',wait_seconds:1})).snapshot;
  assert.match(plain.text,/Hotel 3/);assert.doesNotMatch(plain.text,/Hotel 4\b/);assert.equal(plain.scrolled,undefined);
  const out=await run({...base,operation:'snapshot',wait_seconds:1,scroll:'all'});
  assert.equal(out.ok,true);const s=out.snapshot;
  for(let i=1;i<=12;i++)assert.match(s.text,new RegExp('Hotel '+i+'\\b'),'Hotel '+i);
  assert.equal((s.text.match(/Fully refundable/g)||[]).length,12,'repeated lines are kept');
  assert.equal(s.scrolled.reached_bottom,true);assert.equal(s.scrolled.mode,'all');assert(s.scrolled.page_height_after>s.scrolled.page_height_before);
  assert.equal(await page.evaluate(()=>pressed),0);
 });
});
test('scroll=down moves one screen, says what is on screen, and never changes what an approval was bound to',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent('<div style="height:900px">TOP SECTION</div><div style="height:900px">MIDDLE SECTION</div><div style="height:900px">LAST SECTION</div><p>FOOTER LINE</p>');
  const before=await snapshot(page);
  const down=(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'down'})).snapshot;
  assert(down.scrolled.to>down.scrolled.from);assert.equal(down.scrolled.at_bottom,false);
  assert.match(down.visible_text,/MIDDLE SECTION/);assert.doesNotMatch(down.visible_text,/TOP SECTION/);
  const bottom=(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'bottom'})).snapshot;
  assert.equal(bottom.scrolled.at_bottom,true);assert.match(bottom.visible_text,/FOOTER LINE/);assert.doesNotMatch(bottom.visible_text,/TOP SECTION/);
  const top=(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'top'})).snapshot;
  assert.equal(top.scrolled.at_top,true);
  const up=(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'up'})).snapshot;assert.equal(up.scrolled.to,0);
  // scrolled / visible_text / text_more are display-only: the page digest ignores them.
  assert.equal(digest({...before,scroll:top.scroll}),digest({...top,new_refs:[]}));
  assert.equal((await run({...base,operation:'snapshot',wait_seconds:1,scroll:'sideways'})).snapshot.scrolled,undefined);
 });
});
test('a panel that scrolls inside a fixed page is the one that moves',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent('<style>html,body{margin:0;height:100%;overflow:hidden}</style><div id="pane" style="height:100vh;overflow-y:auto"><div style="height:800px">FIRST</div><div style="height:800px">SECOND</div><div style="height:800px">THIRD</div></div>');
  const s=(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'down'})).snapshot;
  assert.equal(s.scrolled.inner_panel,true);assert(await page.evaluate(()=>pane.scrollTop)>300);
  const all=(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'all'})).snapshot;
  assert.equal(all.scrolled.reached_bottom,true);assert.match(all.text,/THIRD/);
 });
});
test('a long page is read in parts with text_offset; scroll=all gives 24,000 characters a call',async()=>{
 await withBrowser(async(page,base)=>{
  const paras=Array.from({length:400},(_,i)=>'<p>Paragraph '+i+' '+'lorem ipsum dolor '.repeat(6)+'</p>').join('');
  await page.setContent('<h1>Policy</h1>'+paras+'<p>END OF DOCUMENT</p>');
  // 0.37.0: a server that does not ask for the newer fields (proto) gets the page exactly as before on a first read.
  const legacy=(await run({...base,operation:'snapshot',wait_seconds:1})).snapshot;
  assert.equal(legacy.text.length,12000);assert.equal(legacy.text_more,undefined);assert.equal(legacy.driver,undefined);assert.equal(legacy.panels,undefined);
  base={...base,proto:37};
  const a=(await run({...base,operation:'snapshot',wait_seconds:1})).snapshot;
  assert.equal(a.text.length,12000);assert.equal(a.text_more.offset,0);assert.equal(a.text_more.next_offset,12000);assert(a.text_more.total>40000);
  const b=(await run({...base,operation:'snapshot',wait_seconds:1,text_offset:a.text_more.next_offset})).snapshot;
  assert.equal(b.text_more.offset,12000);assert.notEqual(b.text.slice(0,50),a.text.slice(0,50));
  const last=(await run({...base,operation:'snapshot',wait_seconds:1,text_offset:a.text_more.total-500})).snapshot;
  assert.match(last.text,/END OF DOCUMENT/);assert.equal(last.text_more.next_offset,null);
  const all=(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'all'})).snapshot;
  assert.equal(all.text.length,24000);assert.equal(all.text_more.next_offset,24000);assert.equal(all.scrolled.reached_bottom,true);
  const short=(await run({...base,operation:'snapshot',wait_seconds:1})).snapshot;assert.equal(short.text_more.total,a.text_more.total);
  await page.setContent('<p>short page</p>');
  assert.equal((await run({...base,operation:'snapshot',wait_seconds:1})).snapshot.text_more,undefined);
 });
});
test('a list that drops rows above the viewport is joined across reads',()=>{
 const one='Header\nRow 1\nRow 2\nRow 3\nRow 4',two='Header\nRow 3\nRow 4\nRow 5\nRow 6';
 assert.equal(mergeText('Row 1\nRow 2\nRow 3\nRow 4','Row 3\nRow 4\nRow 5\nRow 6'),'Row 1\nRow 2\nRow 3\nRow 4\nRow 5\nRow 6');
 assert.match(mergeText(one,two),/Row 1[\s\S]*Row 4\nRow 5\nRow 6$/);
 assert.equal(mergeText('A\nB','A\nB\nC'),'A\nB\nC');assert.equal(mergeText('','X'),'X');assert.equal(mergeText('A\nB\nC','B\nC'),'A\nB\nC');
});
test('a sign-in or verification page is not scrolled',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent('<h1>Verify you are human</h1><p>Checking your browser before accessing the site.</p><div style="height:3000px"></div>');
  const s=(await run({...base,operation:'snapshot',wait_seconds:0,scroll:'down'})).snapshot;
  if(['verification_in_progress','verification_required','loading'].includes(s.readiness.state)){assert.equal(s.scrolled,undefined);assert.equal(await page.evaluate(()=>scrollY),0);}
 });
});
