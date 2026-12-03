// 0.42.0 (web 0.51.15): the owner's screenshot masks password, code and card boxes, and can take the whole page.
const test=require('node:test');const assert=require('node:assert/strict');
const http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn}=require('node:child_process');
const env=require('./driver-test-env.cjs');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run}=require('./runner.cjs');
const CHROME=process.env.PROCURATOR_TEST_CHROME||(env&&env.chromePath&&env.chromePath());
const skip=!CHROME||!fs.existsSync(CHROME)?'no Chrome':false;
const PAGE=`<title>Sign in</title><body style="margin:0;background:#fff">
<input id=p type=password value="hunter2hunter2" style="position:absolute;left:20px;top:20px;width:200px;height:40px;background:#f00;color:#f00;border:0">
<input id=c autocomplete="one-time-code" value="123456" style="position:absolute;left:20px;top:80px;width:200px;height:40px;background:#f00;border:0">
<input id=n type=text value="visible name" style="position:absolute;left:20px;top:140px;width:200px;height:40px;background:#f00;border:0">
<div style="position:absolute;top:2500px;left:20px;width:200px;height:40px;background:#00f"></div></body>`;
test('password and code boxes are grey in the picture, an ordinary box is not; full takes the whole page',{skip},async t=>{
  const srv=http.createServer((q,s)=>s.writeHead(200,{'content-type':'text/html'}).end(PAGE));await new Promise(r=>srv.listen(0,'127.0.0.1',r));
  const base='http://127.0.0.1:'+srv.address().port,dir=fs.mkdtempSync(path.join(os.tmpdir(),'shot-'));
  const cdp=await new Promise(r=>{const x=http.createServer().listen(0,'127.0.0.1',()=>{const p=x.address().port;x.close(()=>r(p));});});
  const chrome=spawn(CHROME,['--headless=new','--no-first-run','--no-sandbox','--window-size=800,600','--remote-debugging-port='+cdp,'--user-data-dir='+dir,base+'/'],{stdio:'ignore'});
  t.after(()=>{try{chrome.kill('SIGKILL');}catch{}srv.close();try{fs.rmSync(dir,{recursive:true,force:true});}catch{}});
  const connectUrl='http://127.0.0.1:'+cdp;
  for(let i=0;i<40;i++){try{const b=await chromium.connectOverCDP(connectUrl,{timeout:2000});const ok=b.contexts()[0].pages().some(p=>p.url().startsWith(base));await b.close();if(ok)break;}catch{}await new Promise(r=>setTimeout(r,250));}
  const io={connectUrl,origin:base,url:base+'/',proto:99};
  const shot=await run({...io,operation:'screenshot'});assert.equal(shot.ok,true);
  const full=await run({...io,operation:'screenshot',full:true});
  // read pixels back in a scratch page
  const b=await chromium.connectOverCDP(connectUrl);const pg=await b.contexts()[0].newPage();
  const px=async(b64,pts)=>pg.evaluate(async([src,pts])=>{const i=new Image();i.src='data:image/jpeg;base64,'+src;await i.decode();const c=document.createElement('canvas');c.width=i.width;c.height=i.height;
    const x=c.getContext('2d');x.drawImage(i,0,0);return {w:i.width,h:i.height,at:pts.map(([a,b])=>Array.from(x.getImageData(a,b,1,1).data.slice(0,3)))};},[b64,pts]);
  const v=await px(shot.image_b64,[[120,40],[120,100],[120,160]]);
  const grey=([r,g,bl])=>Math.abs(r-0x88)<24&&Math.abs(g-0x88)<24&&Math.abs(bl-0x88)<24, red=([r,g,bl])=>r>180&&g<80&&bl<80;
  assert.ok(grey(v.at[0]),'password box masked '+v.at[0]);assert.ok(grey(v.at[1]),'code box masked '+v.at[1]);assert.ok(red(v.at[2]),'ordinary box shown '+v.at[2]);
  const f=await px(full.image_b64,[[120,2520]]);
  assert.ok(f.h>=2540,'whole page '+f.h);assert.ok(f.at[0][2]>180&&f.at[0][0]<80,'bottom of the page is in the picture');
  await pg.close();await b.close();
});
