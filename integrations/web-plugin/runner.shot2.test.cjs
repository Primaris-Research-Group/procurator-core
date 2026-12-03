// 0.45.1 (web 0.53.2): the owner always gets a picture. A page whose font never loads (Playwright's own capture waits for
// fonts) is pictured by Chrome's own capture, with the password and code boxes painted grey first and put back after, also in
// a frame from another site; a single sign-on tab is followed to the app's website. Needs Chrome.
const test=require('node:test');const assert=require('node:assert/strict');
const http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn}=require('node:child_process');
const env=require('./driver-test-env.cjs');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run}=require('./runner.cjs');
const CHROME=process.env.PROCURATOR_TEST_CHROME||(env&&env.chromePath&&env.chromePath());
const skip=!CHROME||!fs.existsSync(CHROME)?'no Chrome':false;
const STALL=`<style>@font-face{font-family:Stall;src:url(/never.woff2)}body{font-family:Stall,serif}</style>`;
const box=(id,attrs,top)=>`<input id=${id} ${attrs} style="position:absolute;left:20px;top:${top}px;width:200px;height:40px;background:#f00;color:#f00;border:0">`;
async function serve(t,routes){
  const held=[];
  const srv=http.createServer((q,s)=>{const p=q.url.split('?')[0];if(p==='/never.woff2'){held.push(s);return;}   // a font that never arrives
    const body=routes[p];if(body===undefined){s.writeHead(404).end();return;}s.writeHead(200,{'content-type':'text/html'}).end(typeof body==='function'?body():body);});
  await new Promise(r=>srv.listen(0,'127.0.0.1',r));t.after(()=>{for(const s of held)s.destroy();srv.close();});
  return 'http://127.0.0.1:'+srv.address().port;
}
async function chrome(t,start){
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'shot2-'));
  const cdp=await new Promise(r=>{const x=http.createServer().listen(0,'127.0.0.1',()=>{const p=x.address().port;x.close(()=>r(p));});});
  const c=spawn(CHROME,['--headless=new','--no-first-run','--no-sandbox','--window-size=800,600','--remote-debugging-port='+cdp,'--user-data-dir='+dir,start],{stdio:'ignore'});
  t.after(()=>{try{c.kill('SIGKILL');}catch{}try{fs.rmSync(dir,{recursive:true,force:true});}catch{}});
  const connectUrl='http://127.0.0.1:'+cdp;
  for(let i=0;i<40;i++){try{const b=await chromium.connectOverCDP(connectUrl,{timeout:2000});const ok=b.contexts()[0].pages().some(p=>p.url().startsWith(start.slice(0,22)));await b.close();if(ok)break;}catch{}await new Promise(r=>setTimeout(r,250));}
  return connectUrl;
}
async function pixels(connectUrl,b64,pts){
  const b=await chromium.connectOverCDP(connectUrl);const pg=await b.contexts()[0].newPage();
  try{return await pg.evaluate(async([src,pts])=>{const i=new Image();i.src='data:image/jpeg;base64,'+src;await i.decode();const c=document.createElement('canvas');c.width=i.width;c.height=i.height;
    const x=c.getContext('2d');x.drawImage(i,0,0);return pts.map(([a,b])=>Array.from(x.getImageData(a,b,1,1).data.slice(0,3)));},[b64,pts]);}
  finally{await pg.close();await b.close();}
}
const grey=([r,g,b])=>Math.abs(r-0x88)<26&&Math.abs(g-0x88)<26&&Math.abs(b-0x88)<26, red=([r,g,b])=>r>170&&g<90&&b<90;

test('a page whose font never loads is still pictured, with password and code boxes grey, and put back after',{skip},async t=>{
  const base=await serve(t,{'/':`<title>FirstUp</title>${STALL}<body style="margin:0;background:#fff">Pay stubs${box('p','type=password value=hunter2hunter2',20)}${box('c','autocomplete=one-time-code value=123456',80)}${box('n','type=text value=name',140)}</body>`});
  const connectUrl=await chrome(t,base+'/');
  const shot=await run({connectUrl,origin:base,url:base+'/',proto:99,operation:'screenshot',shot_ms:3000});
  assert.equal(shot.ok,true,JSON.stringify(shot).slice(0,400));
  assert.notEqual(shot.method,'standard','the font stall stops the standard capture');
  const [p,c,n]=await pixels(connectUrl,shot.image_b64,[[120,40],[120,100],[120,160]]);
  assert.ok(grey(p),'password grey '+p);assert.ok(grey(c),'code grey '+c);assert.ok(red(n),'ordinary box untouched '+n);
  const b=await chromium.connectOverCDP(connectUrl);const pg=b.contexts()[0].pages().find(x=>x.url().startsWith(base));
  assert.deepEqual(await pg.evaluate(()=>[...document.querySelectorAll('input')].map(e=>[e.style.background,e.dataset.procShotStyle===undefined])),[['rgb(255, 0, 0)',true],['rgb(255, 0, 0)',true],['rgb(255, 0, 0)',true]]);
  await b.close();
});

test('a frame from another site: its password box is grey too',{skip},async t=>{
  const other=await serve(t,{'/login':`<body style="margin:0;background:#fff">${box('fp','type=password value=secret',10)}</body>`});
  const base=await serve(t,{'/':()=>`<title>Portal</title>${STALL}<body style="margin:0;background:#fff"><iframe src="${other}/login" style="position:absolute;left:0;top:200px;width:400px;height:100px;border:0"></iframe></body>`});
  const connectUrl=await chrome(t,base+'/');await new Promise(r=>setTimeout(r,800));
  const shot=await run({connectUrl,origin:base,url:base+'/',proto:99,operation:'screenshot',shot_ms:3000});
  assert.equal(shot.ok,true,JSON.stringify(shot).slice(0,400));
  const [fp]=await pixels(connectUrl,shot.image_b64,[[120,230]]);assert.ok(grey(fp),'framed password grey '+fp);
});

test('a failure says why instead of nothing',{skip},async t=>{
  const base=await serve(t,{'/':'<title>x</title>ok'});
  const connectUrl=await chrome(t,base+'/');
  const r=await run({connectUrl,origin:base,url:base+'/',proto:99,operation:'screenshot',tab:'NOSUCHTAB0000'});
  assert.equal(r.ok,false);assert.equal(r.kind,'tab_gone');
});

test('a single sign-on tab is followed to the app it lands on',{skip},async t=>{
  const app=await serve(t,{'/':'<title>FirstUp</title><h1>FirstUp home</h1>'});
  const base=await serve(t,{'/':`<title>Okta</title><a id=fu href="/home/hospitalco_firstup/0oa1/aln2" target=_blank>FirstUp</a>`,
    '/home/hospitalco_firstup/0oa1/aln2':`<title>Signing in</title>Signing you in…<script>setTimeout(()=>location.href=${JSON.stringify('APP')},2500)</script>`.replace('APP',app+'/')});
  const connectUrl=await chrome(t,base+'/');
  const b=await chromium.connectOverCDP(connectUrl);const pg=b.contexts()[0].pages().find(x=>x.url().startsWith(base));
  const {snapshot,digest}=require('./runner.cjs');const snap=await snapshot(pg);const link=snap.controls.find(c=>c.label==='FirstUp');await b.close();
  const r=await run({connectUrl,origin:base,url:base+'/',proto:99,operation:'act',adopt_tabs:true,expected:digest(snap),steps:[{kind:'click',control:link}]});
  assert.equal(r.kind,'left_site',JSON.stringify(r).slice(0,400));assert.equal(r.tab_kept,true);assert.ok(r.url.startsWith(app),r.url);
});
