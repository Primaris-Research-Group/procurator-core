// web 0.37.0 (Nov 15, after the open-source review): four reading features, all read-only and all sent only to a server
// that asks for them (proto 37): find text on the page, scroll one panel, say what covers a control, and field hints.
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,snapshot,digest,findInText,findSource,DRIVER_VERSION}=require('./runner.cjs');
async function withBrowser(fn){
 const port=9300+Math.floor(Math.random()*600);
 const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true,args:['--remote-debugging-port='+port]});
 try{const page=await browser.newPage();await page.setViewportSize({width:1280,height:800});
  await fn(page,{connectUrl:'http://127.0.0.1:'+port,practice:true,url:'about:blank',origin:'null',proto:37});}finally{await browser.close();}
}
const read=async(base,extra={})=>{const out=await run({...base,operation:'snapshot',wait_seconds:1,...extra});assert.equal(out.ok,true,JSON.stringify(out).slice(0,300));return out.snapshot;};

// ---------- 1. find text ----------
test('findInText: the exact phrase whatever the case, spacing, quote marks or dashes; offsets point into the text',()=>{
 const text='Hotel A\n$189 per night. Free  Cancellation until Nov 20.\nHotel B — it’s NON-refundable\nHotel C: free cancellation';
 const r=findInText(text,'free cancellation',{context:12});
 assert.equal(r.total,2);assert.deepEqual(r.matches.map(m=>m.n),[1,2]);
 assert.equal(text.slice(r.matches[0].offset,r.matches[0].offset+4),'Free');
 assert.match(r.matches[0].context,/«Free Cancellation» until/);
 assert.equal(findInText(text,"it's non-refundable").total,1);
 assert.equal(findInText(text,'$189').total,1);
 assert.equal(findInText(text,'(.*)').total,0,'the phrase is text, never a pattern');
 assert.equal(findInText(text,'   ').total,0);
 assert.equal(findInText('a '.repeat(5000),'a').matches.length,20,'at most 20 are returned');
 assert.deepEqual(findInText('x a x a x a','a',{first:2,max:1}).matches.map(m=>m.n),[2]);
 assert.doesNotThrow(()=>new RegExp(findSource('a/b [c] {d} ^$ | \\ + ? .'),'giu'));
});
const LAZY=`<h1>Brickell hotels</h1><div id="list"></div><div id="sentinel" style="height:10px"></div>
<script>let n=0,pressed=0;const add=()=>{for(let i=0;i<3&&n<12;i++){n++;const d=document.createElement('div');d.style.height='420px';
 d.innerHTML='<h2>Hotel '+n+'</h2><p>'+(n%4===0?'Free <b>cancellation</b>':'Non-refundable')+'</p><p>$'+(100+n)+' total</p><button onclick="pressed++">Reserve</button>';list.appendChild(d);}};
add();new IntersectionObserver(e=>{if(e[0].isIntersecting)setTimeout(add,150);}).observe(sentinel);</script>`;
test('find_text searches what is loaded; with scroll=all it searches the whole page, including what loads on the way',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(LAZY);await page.waitForTimeout(200);
  const now=await read(base,{find_text:'free cancellation'});
  assert.equal(now.text_find.total,0);assert.equal(now.text_find.searched,'loaded_now');assert.match(now.text_find.note,/scroll=all/);
  assert.equal(now.scrolled,undefined,'a search by itself moves nothing');
  const all=await read(base,{find_text:'free   CANCELLATION',scroll:'all'});
  assert.equal(all.text_find.total,3);assert.equal(all.text_find.searched,'whole_page');assert.equal(all.text_find.note,undefined);
  assert.match(all.text_find.matches[0].context,/Hotel 4[^]*«Free cancellation»[^]*\$104 total/);
  assert.equal(all.text.slice(all.text_find.matches[1].offset,all.text_find.matches[1].offset+4),'Free','offsets are text_offset positions');
  assert.equal(await page.evaluate(()=>pressed),0);
  // match=N brings that place into view and says what is on screen there.
  const third=await read(base,{find_text:'free cancellation',match:3});
  assert.deepEqual(third.text_find.shown,{match:3,in_view:true});assert.match(third.visible_text,/Hotel 12/);assert.doesNotMatch(third.visible_text,/Hotel 1\b/);
  const none=await read(base,{find_text:'free cancellation',match:9});
  assert.equal(none.text_find.shown.in_view,false);
  assert.equal(await page.evaluate(()=>pressed),0);
  // Without proto (an older server) the request is ignored rather than half-done.
  const {proto,...old}=base;assert.equal((await read(old,{find_text:'Hotel'})).text_find,undefined);
 });
});
test('find_text offsets on a long page continue with text_offset, and the search never changes an approval digest',async()=>{
 await withBrowser(async(page,base)=>{
  const paras=Array.from({length:300},(_,i)=>'<p>Paragraph '+i+' '+'lorem ipsum dolor '.repeat(6)+(i===250?'CANCELLATION POLICY: 48 hours':'')+'</p>').join('');
  await page.setContent('<h1>Terms</h1>'+paras);
  const plain=await read(base);assert.doesNotMatch(plain.text,/CANCELLATION POLICY/);
  const f=await read(base,{find_text:'cancellation policy'});
  assert.equal(f.text_find.total,1);assert(f.text_find.matches[0].offset>12000);assert.match(f.text_find.matches[0].context,/48 hours/);
  const there=await read(base,{text_offset:f.text_find.matches[0].offset});
  assert.match(there.text.slice(0,40),/^CANCELLATION POLICY: 48 hours/);
  assert.equal(digest(plain),digest({...f,new_refs:[]}));
 });
});

// ---------- 2. scroll one panel ----------
const TWO_PANE=`<style>body{margin:0}#wrap{display:flex;height:600px}#results{width:420px;overflow-y:auto}#map{flex:1;background:#cde;overflow:hidden}.card{height:260px;border-bottom:1px solid #999}</style>
<h1 style="height:60px;margin:0">Flights to Miami</h1>
<div id="wrap"><div id="results" aria-label="Search results"></div><div id="map" onwheel="window.mapWheel=(window.mapWheel||0)+1">MAP</div></div>
<div style="height:1600px">Below the search</div><p>PAGE FOOTER</p>
<script>let n=0,pressed=0;const more=()=>{for(let i=0;i<4&&n<16;i++){n++;const d=document.createElement('div');d.className='card';
 d.innerHTML='<h3>Flight '+n+'</h3><p>$'+(200+n)+'</p><button onclick="pressed++">Select</button>';results.appendChild(d);}};
more();results.addEventListener('scroll',()=>{if(results.scrollTop+results.clientHeight>results.scrollHeight-300)setTimeout(more,100);});</script>`;
test('a snapshot lists the scrolling panels, and scroll with panel= moves that list, not the page',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(TWO_PANE);await page.waitForTimeout(150);
  const s=await read(base);
  assert.equal(s.driver,DRIVER_VERSION);
  assert.equal(s.panels.length,1);const p=s.panels[0];
  assert.match(p.id,/^p\d+$/);assert.equal(p.label,'Search results');assert.equal(p.more_below,true);assert.equal(p.more_above,false);assert.match(p.starts,/^Flight 1/);
  assert.match(s.text,/Flight 4/);assert.doesNotMatch(s.text,/Flight 5\b/);
  const down=await read(base,{scroll:'down',panel:p.id});
  assert.equal(down.scrolled.panel.id,p.id);assert.equal(down.scrolled.panel.label,'Search results');
  assert(await page.evaluate(()=>results.scrollTop)>200);assert.equal(await page.evaluate(()=>scrollY),0,'the page stayed where it was');
  assert.equal(down.panels[0].id,p.id,'the id is the same on the next read');assert.equal(down.panels[0].more_above,true);
  const all=await read(base,{scroll:'all',panel:p.id,find_text:'Flight 16'});
  assert.equal(all.scrolled.reached_bottom,true);for(let i=1;i<=16;i++)assert.match(all.text,new RegExp('Flight '+i+'\\b'));
  assert.doesNotMatch(all.text,/PAGE FOOTER/,'the text is the panel, not the page around it');
  assert.equal(all.text_find.total,1);assert.equal(all.text_find.searched,'panel');
  assert.equal(await page.evaluate(()=>scrollY),0);assert.equal(await page.evaluate(()=>pressed),0);
  // At its end a panel is left alone: the wheel would otherwise move the page behind it.
  const again=await read(base,{scroll:'down',panel:p.id});
  assert.equal(again.scrolled.at_bottom,true);assert.equal(await page.evaluate(()=>scrollY),0);
  // ref= names the panel by something inside it.
  const btn=again.controls.find(c=>c.label==='Select');
  const up=await read(base,{scroll:'top',ref:btn.ref});
  assert.equal(up.scrolled.panel.id,p.id);assert.equal(await page.evaluate(()=>results.scrollTop),0);
  // Plain scroll still moves the page (0.36.0 behaviour).
  const pageDown=await read(base,{scroll:'down'});
  assert(await page.evaluate(()=>scrollY)>300);assert.equal(pageDown.scrolled.panel,undefined);
 });
});
test('scroll=all on the page also goes through the main list inside it, so "the whole page" means what a person would see',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(TWO_PANE);await page.waitForTimeout(150);
  const all=await read(base,{scroll:'all',find_text:'Flight 16'});
  for(let i=1;i<=16;i++)assert.match(all.text,new RegExp('Flight '+i+'\\b'),'Flight '+i);
  assert.match(all.text,/PAGE FOOTER/);assert.equal(all.scrolled.reached_bottom,true);
  assert.equal(all.scrolled.inner_list.label,'Search results');assert.equal(all.scrolled.inner_list.reached_bottom,true);
  assert.equal(all.text_find.total,1);assert.equal(all.text_find.searched,'whole_page');
  assert.equal((all.text.match(/Flight 3\b/g)||[]).length,1,'nothing is read twice');
  assert.equal(await page.evaluate(()=>pressed),0);
  // An older server (no proto) gets the 0.36.0 behaviour: the page only.
  await page.setContent(TWO_PANE);await page.waitForTimeout(150);
  const {proto,...old}=base;const legacy=await read(old,{scroll:'all'});
  assert.doesNotMatch(legacy.text,/Flight 9\b/);assert.equal(legacy.scrolled.inner_list,undefined);
 });
});
test('a list that drops rows as it scrolls is still read whole when it sits inside the page',async()=>{
 await withBrowser(async(page,base)=>{
  // A virtual list: only the 6 rows near the viewport exist at any time.
  await page.setContent(`<style>body{margin:0}#v{height:500px;width:500px;overflow-y:auto}#in{position:relative;height:6000px}.row{position:absolute;height:100px;left:0;right:0}</style>
   <h1>Orders</h1><div id="v" aria-label="Order list"><div id="in"></div></div><div style="height:1400px">Help and contact</div>
   <script>const inn=document.getElementById('in'),v=document.getElementById('v');const draw=()=>{const first=Math.floor(v.scrollTop/100);inn.innerHTML='';
    for(let i=first;i<Math.min(60,first+6);i++){const d=document.createElement('div');d.className='row';d.style.top=(i*100)+'px';d.textContent='Order #'+(1000+i)+' delivered';inn.appendChild(d);}};
    draw();v.addEventListener('scroll',draw);</script>`);
  const all=await read(base,{scroll:'all'});
  for(const n of [1000,1017,1038,1059])assert.match(all.text,new RegExp('Order #'+n+' delivered'),'row '+n);
  assert.equal(all.scrolled.inner_list.rows_dropped_while_scrolling,true);assert.match(all.text,/Help and contact/);
 });
});
test('a panel that is gone, or a ref the page does not have, is refused; a control outside any panel scrolls the page',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(TWO_PANE+'<button id="lone">Help</button>');await page.waitForTimeout(150);
  assert.deepEqual(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'down',panel:'p999'}),{ok:false,kind:'panel_not_found'});
  assert.deepEqual(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'down',panel:'#results'}),{ok:false,kind:'panel_not_found'});
  assert.deepEqual(await run({...base,operation:'snapshot',wait_seconds:1,scroll:'down',ref:'e999'}),{ok:false,kind:'panel_ref_unknown'});
  const s=await read(base);const help=s.controls.find(c=>c.label==='Help');
  const out=await read(base,{scroll:'down',ref:help.ref});
  assert.equal(out.scrolled.panel.id,null);assert.match(out.scrolled.panel.note,/page itself/);assert(await page.evaluate(()=>scrollY)>300);
 });
});
test('when the wheel lands on something over the list, the page is put back and the panel is moved directly',async()=>{
 await withBrowser(async(page,base)=>{
  // A transparent layer over the middle of the list swallows the wheel (like a map tooltip); the page behind scrolls.
  await page.setContent(TWO_PANE+'<div style="position:fixed;left:0;top:200px;width:420px;height:300px;z-index:9"></div>');await page.waitForTimeout(150);
  const s=await read(base);
  await read(base,{scroll:'down',panel:s.panels[0].id});
  assert(await page.evaluate(()=>results.scrollTop)>200,'the list moved');assert.equal(await page.evaluate(()=>scrollY),0,'the page was put back');
 });
});

// ---------- 3. what covers a control ----------
const COVERED=`<style>body{margin:0}</style><h1>Checkout</h1>
<label style="position:relative;display:block;margin-top:20px"><input type="checkbox" id="agree" style="position:absolute;opacity:0;width:20px;height:20px"><span style="display:inline-block;width:20px;height:20px;background:#ccc"></span> I agree</label>
<p style="margin-top:480px"><button id="pay">Continue to payment</button></p><p><a href="/terms" id="terms">Terms</a></p>
<div id="bar" style="position:fixed;left:0;right:0;bottom:0;height:260px;background:#fff;border-top:1px solid #000">
 <p>We use cookies to improve your experience.</p><a href="/cookies">Cookie settings</a> <button id="no">Reject all</button> <button id="yes">Accept all</button></div>`;
test('a control under a cookie bar is marked covered_by, and the bar is listed once with the buttons that dismiss it',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(COVERED);
  const s=await read(base);
  const pay=s.controls.find(c=>c.label==='Continue to payment'),yes=s.controls.find(c=>c.label==='Accept all'),no=s.controls.find(c=>c.label==='Reject all');
  assert.equal(s.overlays.length,1);const o=s.overlays[0];
  assert.equal(pay.covered_by,o.id);assert.equal(yes.covered_by,undefined);
  assert.equal(o.kind,'cookie_banner');assert.equal(o.blocking,true);assert(o.covers>=1);assert.match(o.label,/We use cookies/);
  assert.deepEqual(o.dismiss_refs.slice(0,2),[no.ref,yes.ref],'dismissing buttons first, in page order');
  // A styled checkbox (the real box hidden under its label's drawing) is not "covered".
  assert.equal(s.controls.find(c=>c.id==='agree').covered_by,undefined);
  // The bar goes away: nothing is covered, and the exact-page digest is the same as if nothing had been marked.
  await page.evaluate(()=>document.getElementById('bar').remove());
  const after=await read(base);
  assert.equal(after.overlays,undefined);assert(after.controls.every(c=>c.covered_by===undefined));
  const marked={...after,controls:after.controls.map(c=>c.label==='Continue to payment'?{...c,covered_by:'o1'}:c),overlays:[{id:'o1'}],panels:[{id:'p1'}],text_find:{},driver:'x'};
  assert.equal(digest(marked),digest(after));
  // Without proto nothing is marked.
  await page.setContent(COVERED);const {proto,...old}=base;const legacy=await read(old);
  assert.equal(legacy.overlays,undefined);assert(legacy.controls.every(c=>c.covered_by===undefined));
 });
});
test('a sticky header over a link is a bar, not a blocker; an open menu over a button is an overlay',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(`<style>body{margin:0}</style><div style="position:sticky;top:0;height:70px;background:#fff" role="banner"><a href="/home">Home</a></div>
   <div style="height:400px"></div><a href="/a" id="under">Under header</a><div style="height:3000px"></div>`);
  await page.evaluate(()=>{const r=document.getElementById('under').getBoundingClientRect();scrollBy(0,r.top-20);});
  const s=await read(base);
  const under=s.controls.find(c=>c.label==='Under header');
  assert.match(under.covered_by,/^o\d$/);assert.equal(s.overlays[0].kind,'bar');assert.equal(s.overlays[0].blocking,false);
  await page.setContent(`<button id="b" style="margin:200px 0 0 40px">Search</button>
   <ul style="position:absolute;z-index:20;left:0;top:150px;width:400px;height:200px;background:#fff;margin:0"><li><button>Economy</button></li><li><button>Business</button></li></ul>`);
  const m=await read(base);
  assert.match(m.controls.find(c=>c.label==='Search').covered_by,/^o\d$/);assert.equal(m.overlays[0].kind,'popup');assert.equal(m.overlays[0].blocking,false);
  assert.deepEqual(m.overlays[0].dismiss_refs,m.controls.filter(c=>/Economy|Business/.test(c.label)).map(c=>c.ref));
 });
});
test('over the control cap, covered controls are dropped before anything the model can reach',async()=>{
 await withBrowser(async(page,base)=>{
  const many=Array.from({length:150},(_,i)=>'<button style="display:block;height:30px">Item '+i+'</button>').join('');
  await page.setContent('<style>body{margin:0}</style>'+many+'<div style="position:fixed;left:0;top:0;width:100%;height:300px;background:#fff"><p>Sign up for our newsletter</p><button>No thanks</button></div>');
  const s=await read(base);
  assert.equal(s.controls.length,120);assert.equal(s.controls_truncated,true);
  assert(s.controls.some(c=>c.label==='No thanks'),'the way out of the pop-up is always listed');
  assert(!s.controls.some(c=>c.label==='Item 0'),'a covered control went first');
  assert(s.controls.some(c=>c.label==='Item 10'));assert(s.controls.some(c=>c.label==='Item 125'),'which leaves room for controls the model can reach');
 });
});

// ---------- 4. field hints ----------
test('fields say what they accept: ranges, kinds, read-only, current page, slider position, long lists',async()=>{
 await withBrowser(async(page,base)=>{
  const opts=Array.from({length:320},(_,i)=>'<option>City '+i+'</option>').join('');
  await page.setContent(`<form><label>Guests <input id="g" type="number" min="1" max="8" step="1"></label>
   <label>Check-in <input id="d" type="date" min="2026-11-16" max="2027-11-15"></label>
   <label>Phone <input id="t" type="tel" autocomplete="tel" inputmode="numeric" pattern="[0-9]{10}"></label>
   <label>Member no. <input id="m" value="A123" readonly></label>
   <label>Password <input id="pw" type="password" autocomplete="current-password" pattern=".{8,}"></label>
   <label>Extras <select id="x" multiple><option>Breakfast</option><option>Parking</option></select></label>
   <label>City <select id="c">${opts}</select></label>
   <label>Photo <input id="f" type="file" accept="image/*,.pdf"></label></form>
   <div role="slider" tabindex="0" aria-label="Max price" aria-valuemin="50" aria-valuemax="900" aria-valuenow="400"></div>
   <nav aria-label="Pages"><a href="?p=1">1</a><a href="?p=2" aria-current="page">2</a><a href="?p=3">3</a></nav>`);
  const s=await read(base),by=id=>s.controls.find(c=>c.id===id);
  assert.deepEqual([by('g').min,by('g').max,by('g').step],['1','8','1']);
  assert.deepEqual([by('d').min,by('d').max,by('d').format],['2026-11-16','2027-11-15','YYYY-MM-DD']);
  assert.deepEqual([by('t').autocomplete,by('t').inputmode,by('t').pattern],['tel','numeric','[0-9]{10}']);
  assert.equal(by('m').readonly,true);assert.equal(by('x').multiple,true);
  assert.equal(by('c').options_total,320);assert.equal(by('c').options.length,300);
  assert.equal(by('f').accept,'image/*,.pdf');
  assert.equal(by('pw').autocomplete,'current-password');assert.equal(by('pw').pattern,undefined);assert.equal(by('pw').value,'[manual entry only]');
  assert.deepEqual(s.controls.find(c=>c.label==='Max price').range,{min:50,max:900,now:400});
  assert.equal(s.controls.find(c=>c.label==='2').current,'page');assert.equal(s.controls.find(c=>c.label==='3').current,undefined);
  const {proto,...old}=base;const legacy=await read(old);
  const g=legacy.controls.find(c=>c.id==='g');assert.equal(g.min,undefined);assert.equal(legacy.controls.find(c=>c.label==='2').current,undefined);
  // The driver and an older server hash the same thing when nothing new is sent.
  assert.equal(digest(legacy),digest(await snapshot(page,{})) );
 });
});

// ---------- 5. a long text window for page extraction ----------
test('text_limit gives the server one long read (page extraction) without costing the control list',async()=>{
 await withBrowser(async(page,base)=>{
  const paras=Array.from({length:1500},(_,i)=>'<p>Row '+i+' '+'alpha beta gamma '.repeat(5)+'</p>').join('');
  await page.setContent('<button>Sort</button>'+paras+'<p>LAST ROW</p>');
  const s=await read(base,{text_limit:200000});
  assert(s.text.length>100000);assert.match(s.text,/LAST ROW/);assert.equal(s.text_more,undefined);
  assert(s.controls.some(c=>c.label==='Sort'),'controls survive the size cap');
  const all=await read(base,{text_limit:200000,scroll:'all'});
  assert(all.text.length>100000);assert.equal(all.text_more.next_offset,null);
  assert.equal((await read(base,{text_limit:9999999})).text.length<=240000,true);
  assert.equal((await read(base)).text.length,12000);
 });
});

// ---------- 6. dialogs: only one that is shown and in the way narrows the read (live test on real sites, Nov 15) ----------
const SHOP=`<style>body{margin:0}</style><h1>Results for usb c cable</h1><a href="/cart">Cart</a>
 ${Array.from({length:12},(_,i)=>'<div style="height:300px"><h2>Cable '+(i+1)+'</h2><p>$'+(9+i)+'.99</p><button>Add to cart</button></div>').join('')}<p>END OF RESULTS</p>`;
test('a dialog the site keeps in the page but does not show (no size, off screen, transparent) does not hide the page',async()=>{
 await withBrowser(async(page,base)=>{
  // Amazon and Kayak read as EMPTY pages because of elements like these.
  await page.setContent(SHOP+`<div role="dialog" aria-modal="true" style="width:0;height:0;overflow:hidden"><button>Close</button></div>
   <div role="dialog" style="position:absolute;left:-9999px;top:0;width:400px;height:300px"><button>Sign in</button></div>
   <div role="dialog" aria-modal="true" style="position:fixed;left:100px;top:100px;width:400px;height:300px;opacity:0;pointer-events:none"><button>Hidden</button></div>`);
  const s=await read(base);
  assert.equal(s.readiness.state,'ready');assert.match(s.text,/Results for usb c cable/);assert.match(s.text,/Cable 12/);
  assert(s.controls.filter(c=>c.label==='Add to cart').length===12);assert.equal(s.dialog_open,undefined);
  const all=await read(base,{scroll:'all'});
  assert.equal(all.scrolled.reached_bottom,true);assert.match(all.text,/END OF RESULTS/);
 });
});
test('a small notice marked as a dialog (a price-alert toast) is part of the page, not a wall in front of it',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(SHOP+`<div role="dialog" aria-label="Price alerts" style="position:fixed;right:20px;bottom:20px;width:380px;height:150px;background:#222;color:#fff">
    <p>Holiday flights? Save up to 26% with alerts.</p><button>Track prices</button><button aria-label="Close">x</button></div>`);
  const s=await read(base);
  assert.match(s.text,/Cable 1\b/);assert.match(s.text,/Save up to 26%/);assert.equal(s.dialog_open,undefined);
  assert(s.controls.some(c=>c.label==='Track prices'));assert(s.controls.filter(c=>c.label==='Add to cart').length===12);
  // A drawer that says it is modal but leaves the page reachable is treated by what it does, not what it says.
  await page.setContent(SHOP+'<div role="dialog" aria-modal="true" style="position:fixed;right:0;top:0;width:300px;height:100%;background:#eee"><button>Apply filters</button></div>');
  const d=await read(base);assert.match(d.text,/Cable 1\b/);assert(d.controls.some(c=>c.label==='Add to cart'));assert.equal(d.dialog_open,undefined);
 });
});
const WALL=(attrs,inner='')=>`<div id="shade" style="position:fixed;inset:0;background:rgba(0,0,0,.6)"></div>
 <div id="dlg" ${attrs} style="position:fixed;left:400px;top:150px;width:480px;height:420px;background:#fff">
  <button aria-label="Close" onclick="shade.remove();dlg.remove()">x</button><h2>We're not like the others</h2><p>We include taxes and fees</p>
  <button onclick="shade.remove();dlg.remove()">Got it</button><a href="/learn">Learn more</a>${inner}</div>`;
test('a real pop-up in front of the results keeps the controls to itself, and reading still reaches the page behind it',async()=>{
 await withBrowser(async(page,base)=>{
  // hotels.com ("We include taxes and fees") and Booking.com ("Sign in, save money"): the whole page came back as 69 characters.
  await page.setContent(SHOP+WALL('role="dialog"'));
  const s=await read(base);
  assert.deepEqual(s.controls.map(c=>c.label).sort(),['Close','Got it','Learn more']);
  assert.match(s.text,/We include taxes and fees/);assert.doesNotMatch(s.text,/Cable 1\b/);
  assert.match(s.dialog_open.label,/We're not like the others/);assert.match(s.dialog_open.note,/also read the page behind it/);
  const all=await read(base,{scroll:'all',find_text:'cable 12'});
  assert.match(all.text,/Cable 12/);assert.match(all.text,/END OF RESULTS/);assert.match(all.text,/We include taxes and fees/);
  assert.equal(all.text_find.total,1);assert.equal(all.scrolled.reached_bottom,true);
  assert.deepEqual(all.controls.map(c=>c.label).sort(),['Close','Got it','Learn more'],'the page behind is read, not offered for clicking');
  const f=await read(base,{find_text:'$12.99'});
  assert.equal(f.text_find.total,1);assert.equal(f.text_find.behind_dialog,true);assert.equal(f.text_find.matches[0].offset,undefined);
  assert.match(f.text_find.matches[0].context,/Cable 4/);
  const long=await read(base,{text_limit:200000});assert.match(long.text,/Cable 12/);
  // The approval digest does not care that the dialog was described.
  const {dialog_open,...bare}=s;assert.equal(digest(s),digest(bare));
  // Once it is closed the page is the page again.
  await page.evaluate(()=>{shade.remove();dlg.remove();});
  const after=await read(base);assert.equal(after.dialog_open,undefined);assert(after.controls.filter(c=>c.label==='Add to cart').length===12);
  // An older server (no proto) still gets the dialog-only read it always did.
  await page.setContent(SHOP+WALL('role="dialog"'));const {proto,...old}=base;const legacy=await read(old);
  assert.equal(legacy.dialog_open,undefined);assert.equal(legacy.controls.length,3);
 });
});
test('other ways sites build a real pop-up are recognised: showModal, a wrapper with no size, the page made inert',async()=>{
 await withBrowser(async(page,base)=>{
  await page.setContent(SHOP+'<dialog id="m"><p>Session expiring</p><button>Stay signed in</button></dialog><script>m.showModal()</script>');
  let s=await read(base);assert.deepEqual(s.controls.map(c=>c.label),['Stay signed in']);assert.match(s.dialog_open.label,/Session expiring/);
  await page.setContent(SHOP+`<div role="dialog" aria-modal="true" style="height:0"><div style="position:fixed;inset:0;background:rgba(0,0,0,.5)"></div>
    <div style="position:fixed;left:300px;top:200px;width:500px;height:300px;background:#fff"><p>Choose your location</p><button>Done</button></div></div>`);
  s=await read(base);assert.deepEqual(s.controls.map(c=>c.label),['Done']);assert.match(s.text,/Choose your location/);
  await page.setContent(`<div inert>${SHOP}</div><div style="position:fixed;inset:0;background:rgba(0,0,0,.6)"></div>
    <div role="alertdialog" style="position:fixed;left:350px;top:200px;width:560px;height:320px;background:#fff"><h2>Legal Terms and Privacy</h2><button>Agree</button></div>`);
  s=await read(base);assert.deepEqual(s.controls.map(c=>c.label),['Agree']);assert.match(s.dialog_open.label,/Legal Terms/);
  const all=await read(base,{scroll:'all'});assert.match(all.text,/Cable 12/);
 });
});
