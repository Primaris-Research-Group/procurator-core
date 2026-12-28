// 0.41.0 / worker 1.7.6 (Nov 27 2026, a phone bill on the PC): a PDF a site opens can be read.
// Before: a bill opened in a second tab was never looked at, or was loaded into Chrome's viewer, which has no page text;
// after a reconnect "the first tab" could be the PDF itself. Real Chrome over its own protocol, as the worker uses it.
// Needs Chrome and pdf.js next to the Playwright driver:
//   PROCURATOR_PLAYWRIGHT_PATH=…/node_modules/playwright-core PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.pdf.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn}=require('node:child_process');
const env=require('./driver-test-env.cjs');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,digest,pageKey,DRIVER_VERSION}=require('./runner.cjs');
const CHROME=process.env.PROCURATOR_TEST_CHROME||(env&&env.chromePath&&env.chromePath());
const LIB=path.join(path.dirname(process.env.PROCURATOR_PLAYWRIGHT_PATH||''),'pdfjs-dist','legacy','build','pdf.mjs');
const skip=!CHROME||!fs.existsSync(CHROME)?'no Chrome':!fs.existsSync(LIB)?'pdf.js is not installed next to the Playwright driver':false;

// A two-page bill with a text layer, written by hand (no library): label left, amount right, as bills are.
function pdf(pages){
  const objs=[];const add=s=>{objs.push(s);return objs.length;};
  const font=add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
  const kids=[];const pagesId=objs.length+1+pages.length*2;
  for(const lines of pages){
    const body=lines.map(([x,y,t])=>`BT /F1 10 Tf ${x} ${y} Td (${t.replace(/[()\\]/g,'\\$&')}) Tj ET`).join('\n');
    const c=add(`<< /Length ${body.length} >>\nstream\n${body}\nendstream`);
    kids.push(add(`<< /Type /Page /Parent ${pagesId} 0 R /MediaBox [0 0 612 792] /Contents ${c} 0 R /Resources << /Font << /F1 ${font} 0 R >> >> >>`));
  }
  add(`<< /Type /Pages /Kids [${kids.map(k=>k+' 0 R').join(' ')}] /Count ${kids.length} >>`);
  const cat=add(`<< /Type /Catalog /Pages ${pagesId} 0 R >>`);
  let out='%PDF-1.4\n';const offs=[];
  objs.forEach((o,i)=>{offs.push(out.length);out+=`${i+1} 0 obj\n${o}\nendobj\n`;});
  const xref=out.length;out+=`xref\n0 ${objs.length+1}\n0000000000 65535 f \n`+offs.map(o=>String(o).padStart(10,'0')+' 00000 n \n').join('')+`trailer\n<< /Size ${objs.length+1} /Root ${cat} 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out,'latin1');
}
const BILL=pdf([[[72,720,'Northwind Wireless'],[400,720,'Billing period: Oct 25 - Nov 24, 2026'],[72,660,'Monthly charges'],[500,660,'$180.00'],[72,644,'Total due Dec 16'],[500,644,'$203.45']],
  [[72,720,'Line details'],[72,700,'Line ending 0101'],[500,700,'$90.00'],[72,660,'MARKER-PAGE-TWO zebra quartz']]]);
const SCAN=pdf([[]]);
const LONG=pdf(Array.from({length:6},(_,p)=>Array.from({length:60},(_,i)=>[72,740-i*11,`Page ${p+1} row ${i+1} call to 555-0100 lasted ${i+3} minutes and cost $0.${String(i).padStart(2,'0')} on plan NEEDLE-${p+1}-${i+1}`])));
const HOME=`<title>Bills</title><h1>Bill history</h1><p>Latest bill and earlier bills.</p>
<a href="/doc/bill.pdf" target="_blank">Review bill PDF Oct</a>
<button onclick="setTimeout(()=>window.open('/doc/bill.pdf?m=sep','_blank'),2200)">Review bill PDF Sep</button>
<button onclick="const i=document.createElement('iframe');i.src='/doc/bill.pdf?frame=1';i.width=600;i.height=300;document.body.appendChild(i)">Show statement here</button>
<a href="/doc/bill.pdf?same=1">Open bill here</a>
<a href="/doc/scan.pdf" target="_blank">Scanned letter</a>
<a href="/doc/long.pdf" target="_blank">Call details</a>
<a href="/dl/bill.pdf">Download Jul</a>
<a href="/other" target="_blank">Help page</a><button id="plain" onclick="document.title='Bills (pressed)'">Refresh list</button>`;
let served=[];
async function lab(t){
  const srv=http.createServer((q,s)=>{const u=new URL(q.url,'http://x');served.push(u.pathname+u.search);
    if(u.pathname==='/')return s.writeHead(200,{'content-type':'text/html'}).end(HOME);
    if(u.pathname==='/other')return s.writeHead(200,{'content-type':'text/html'}).end('<title>Help</title><h1>Help page text</h1>');
    const body=u.pathname.endsWith('scan.pdf')?SCAN:u.pathname.endsWith('long.pdf')?LONG:BILL;
    if(u.pathname.startsWith('/doc/'))return s.writeHead(200,{'content-type':'application/pdf','cache-control':'no-store'}).end(body);
    if(u.pathname.startsWith('/dl/'))return s.writeHead(200,{'content-type':'application/pdf','content-disposition':'attachment; filename="bill-jul.pdf"'}).end(body);
    s.writeHead(404).end();});
  await new Promise(r=>srv.listen(0,'127.0.0.1',r));
  const base='http://127.0.0.1:'+srv.address().port,dir=fs.mkdtempSync(path.join(os.tmpdir(),'pdf-lab-'));
  const cdp=await new Promise(r=>{const x=http.createServer().listen(0,'127.0.0.1',()=>{const p=x.address().port;x.close(()=>r(p));});});
  const chrome=spawn(CHROME,['--headless=new','--no-first-run','--no-sandbox','--remote-debugging-port='+cdp,'--user-data-dir='+dir,base+'/'],{stdio:'ignore'});
  t.after(()=>{try{chrome.kill('SIGKILL');}catch{}srv.close();try{fs.rmSync(dir,{recursive:true,force:true});}catch{}});
  const connectUrl='http://127.0.0.1:'+cdp;
  for(let i=0;i<40;i++){try{const b=await chromium.connectOverCDP(connectUrl,{timeout:2000});const ok=b.contexts()[0].pages().some(p=>p.url().startsWith(base));await b.close();if(ok)break;}catch{}await new Promise(r=>setTimeout(r,250));}
  served=[];
  // Every call is a new connection, as on the worker: nothing is remembered between them but the browser itself.
  const io={connectUrl,origin:base,url:base+'/',proto:99};
  const read=(extra={})=>run({...io,operation:'snapshot',wait_seconds:0,...extra});
  const click=async(label,mode='page',extra={})=>{const s=(await read()).snapshot;const control=s.controls.find(c=>c.label===label);assert(control,label+' is on the page: '+s.controls.map(c=>c.label).join(' | '));
    return run({...io,operation:'act',expected:digest(s),expected_mode:mode,expected_page:pageKey(s.url),steps:[{kind:'click',control}],...extra});};
  const tabs=async()=>{const b=await chromium.connectOverCDP(connectUrl);const u=b.contexts()[0].pages().map(p=>p.url());await b.close();return u;};
  return {base,read,click,tabs,io};
}

test('a bill opened in a new tab: the click result already carries its text, and the page keeps its controls',{skip},async t=>{
  const {base,click,read,tabs}=await lab(t);
  const r=await click('Review bill PDF Oct');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  const s=r.snapshot;
  assert.equal(s.url,base+'/','the task tab stays on the bill list');
  assert.match(s.text,/^\[PDF document "bill\.pdf", 2 pages, open in another tab, opened by this page\./);
  assert.match(s.text,/Total due Dec 16\s+\$203\.45/,'label and amount are on one line');
  assert.match(s.text,/--- page 2 of 2 ---\nLine details/);assert.match(s.text,/MARKER-PAGE-TWO zebra quartz/);
  assert(s.controls.some(c=>c.label==='Review bill PDF Sep'),'the list page can still be used');
  assert.equal((await tabs()).length,2,'the document tab stays open while it is being read');
  // a second, separate read (a new connection) gives the same document, whichever tab Chrome lists first
  const again=(await read()).snapshot;assert.equal(again.url,base+'/');assert.match(again.text,/Total due Dec 16/);assert.equal(again.driver,DRIVER_VERSION);
});
test('a bill that opens seconds after the click (the server is asked first) is waited for',{skip},async t=>{
  const {base,click,read}=await lab(t);
  const r=await click('Review bill PDF Sep');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.match(r.snapshot.text,/Total due Dec 16\s+\$203\.45/,r.snapshot.text.slice(0,200));
  assert.equal((await read()).snapshot.url,base+'/');
});
test('a bill shown inside the page (a viewer frame) is read from that frame',{skip},async t=>{
  const {base,click}=await lab(t);
  const r=await click('Show statement here');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.match(r.snapshot.text,/^\[PDF document "bill\.pdf", 2 pages, open in a frame on this page\./,r.snapshot.text.slice(0,200));
  assert.match(r.snapshot.text,/MARKER-PAGE-TWO/);assert.equal(r.snapshot.url,base+'/');
});
test('the next step on the page closes the document tab and works on the page',{skip},async t=>{
  const {base,click,read,tabs}=await lab(t);
  await click('Review bill PDF Oct');assert.equal((await tabs()).length,2);
  const r=await click('Refresh list','full');   // an exact-page step planned while the document was open is not called stale
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.deepEqual(await tabs(),[base+'/']);
  assert.equal(r.snapshot.title,'Bills (pressed)');assert.doesNotMatch(r.snapshot.text,/PDF document/);assert.match(r.snapshot.text,/Bill history/);
});
test('a PDF shown in the task tab itself is read; its title says what it is',{skip},async t=>{
  const {base,click,read}=await lab(t);
  const r=await click('Open bill here');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.equal(r.snapshot.url,base+'/doc/bill.pdf?same=1');assert.equal(r.snapshot.title,'PDF: bill.pdf');
  assert.match(r.snapshot.text,/^\[PDF document "bill\.pdf", 2 pages, open in this tab\./);assert.match(r.snapshot.text,/Monthly charges\s+\$180\.00/);
});
test('a long document is read in windows and searched whole, like a long page',{skip},async t=>{
  const {click,read}=await lab(t);
  const first=(await click('Call details')).snapshot;
  assert.match(first.text,/6 pages/);assert(first.text_more&&first.text_more.next_offset>0,'more text is announced');
  assert.doesNotMatch(first.text,/NEEDLE-6-60/);
  const next=(await read({text_offset:first.text_more.next_offset})).snapshot;
  assert.equal(next.text_more.offset,first.text_more.next_offset);assert.match(next.text,/Page \d row \d+/);
  const found=(await read({find_text:'NEEDLE-6-60'})).snapshot.text_find;
  assert.equal(found.total,1,JSON.stringify(found).slice(0,300));
  const all=(await read({scroll:'all'})).snapshot;assert.match(all.text,/^\[PDF document/,'scroll=all does not swap the document for the page behind it');
});
test('a scan says it is a scan; the page text is still there',{skip},async t=>{
  const {click}=await lab(t);
  const s=(await click('Scanned letter')).snapshot;
  assert.match(s.text,/^\[A PDF document "scan\.pdf" is open in another tab, opened by this page \(1 pages\) but its text could not be read: it is a scan with no text layer/);
  assert.match(s.text,/Bill history/);
});
test('a download is read and a copy is kept in Downloads (0.57.3, B9: Leaveco "Designation Notice.pdf")',{skip},async t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'dl-home-'));fs.mkdirSync(path.join(home,'Downloads'));
  fs.writeFileSync(path.join(home,'Downloads','bill-jul.pdf'),'an older file of the same name');
  const old=process.env.HOME;process.env.HOME=home;t.after(()=>{process.env.HOME=old;fs.rmSync(home,{recursive:true,force:true});});
  const {click}=await lab(t);
  const s=(await click('Download Jul')).snapshot;
  assert.match(s.text,/^\[This step downloaded "bill-jul\.pdf", 2 pages\. Its text follows; the page itself follows after it\. A copy is in the Downloads folder on this machine as "bill-jul \(1\)\.pdf"\.\]/);
  assert.match(s.text,/Total due Dec 16\s+\$203\.45/);assert.match(s.text,/--- the page ---\n[\s\S]*Bill history/);
  assert.deepEqual(s.downloads,[{name:'bill-jul.pdf',bytes:BILL.length,pages:2,read:true,saved_as:'bill-jul (1).pdf',error:null}]);
  assert.equal(fs.readFileSync(path.join(home,'Downloads','bill-jul.pdf'),'utf8'),'an older file of the same name','never over a file of the same name');
  assert.deepEqual(fs.readFileSync(path.join(home,'Downloads','bill-jul (1).pdf')),BILL);
});
test('an ordinary same-site new tab is still followed in the task tab, and a plain page is read as before',{skip},async t=>{
  const {base,click,read,tabs}=await lab(t);
  const plain=(await read()).snapshot;assert.match(plain.text,/Bill history/);assert.doesNotMatch(plain.text,/PDF document/);
  const r=await click('Help page');
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(r.snapshot.url,base+'/other');assert.match(r.snapshot.text,/Help page text/);
  assert.deepEqual(await tabs(),[base+'/other']);
});
test('without pdf.js on the machine the read says so instead of showing an empty page',{skip},async t=>{
  const {click}=await lab(t);
  const keep=process.env.PROCURATOR_PLAYWRIGHT_PATH,fake=fs.mkdtempSync(path.join(os.tmpdir(),'no-pdfjs-'));
  fs.symlinkSync(keep,path.join(fake,'playwright-core'));process.env.PROCURATOR_PLAYWRIGHT_PATH=path.join(fake,'playwright-core');
  t.after(()=>{process.env.PROCURATOR_PLAYWRIGHT_PATH=keep;fs.rmSync(fake,{recursive:true,force:true});});
  const s=(await click('Review bill PDF Oct')).snapshot;
  assert.match(s.text,/but its text could not be read: the PDF reader is not installed on this machine/);
});

// 0.51.0 (web 0.59.15, Dec 27): the file itself goes to the server too, to the places the server named in its inbox.
const inbox=t=>{const d=fs.mkdtempSync(path.join(os.tmpdir(),'inbox-'))+'/',old=process.env.PROCURATOR_INBOX_PREFIX;process.env.PROCURATOR_INBOX_PREFIX=d;
  t.after(()=>{if(old===undefined)delete process.env.PROCURATOR_INBOX_PREFIX;else process.env.PROCURATOR_INBOX_PREFIX=old;fs.rmSync(d,{recursive:true,force:true});});return d;};
test('a downloaded file is put where the server said, byte for byte; a place outside the inbox is not written',{skip},async t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'dl-home-'));fs.mkdirSync(path.join(home,'Downloads'));
  const old=process.env.HOME;process.env.HOME=home;t.after(()=>{process.env.HOME=old;fs.rmSync(home,{recursive:true,force:true});});
  const box=inbox(t),{click}=await lab(t);
  const s=(await click('Download Jul','page',{download_to:[box+'web-a.bin',box+'web-b.bin']})).snapshot;
  assert.equal(s.downloads[0].slot,0);assert.deepEqual(fs.readFileSync(box+'web-a.bin'),BILL);assert(!fs.existsSync(box+'web-b.bin'));
  assert.deepEqual(fs.readFileSync(path.join(home,'Downloads','bill-jul.pdf')),BILL,'and the copy on this computer stays');
  const out=path.join(home,'web-x.bin'),r=(await click('Download Jul','page',{download_to:[out]})).snapshot;
  assert.equal(r.downloads[0].slot,undefined);assert(!fs.existsSync(out));
});
test('save_file: the PDF open in a tab this page opened, in a frame, or nothing to save; nothing is pressed',{skip},async t=>{
  const box=inbox(t),{click,io,tabs}=await lab(t),save=n=>run({...io,operation:'save_file',save_to:box+n});
  const none=await save('web-1.bin');assert.deepEqual([none.ok,none.kind],[false,'no_document']);
  assert.deepEqual([(await run({...io,operation:'save_file',save_to:'/tmp/web-1.bin'})).kind],['save_refused']);
  await click('Show statement here');
  const f=await save('web-2.bin');assert.equal(f.ok,true,JSON.stringify(f));assert.deepEqual(fs.readFileSync(box+'web-2.bin'),BILL);assert.equal(f.file.name,'bill.pdf');
  await click('Review bill PDF Oct');const before=await tabs();
  const r=await save('web-3.bin');assert.equal(r.ok,true,JSON.stringify(r));assert.deepEqual(fs.readFileSync(box+'web-3.bin'),BILL);assert.equal(r.file.bytes,BILL.length);
  assert.deepEqual(await tabs(),before,'the tabs are as they were');
});
