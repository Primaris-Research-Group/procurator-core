// 0.60.0 (Dec 31 2026): the picture, the place check, the hit-test and the gestures (hands.cjs), on made-up pages in real Chrome.
// Pages that LOOK the same and are BUILT differently must answer the same way. No real site, no real login.
const test=require('node:test'),assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs');
require('../web-plugin/driver-test-env.cjs');
const {chromePath}=require('../web-plugin/driver-test-env.cjs');
const H=require('./hands.cjs'),P=require('./point_pages.cjs');
const chrome=chromePath();let browser,a,b,base;
const launch=()=>require(process.env.PROCURATOR_PLAYWRIGHT_PATH).chromium.launch({executablePath:chrome,headless:true,args:['--no-sandbox']});
const opts={skip:chrome?false:'no Chrome here'};
test.before(async()=>{if(!chrome)return;b=await P.serve(0,()=>'');a=await P.serve(0,()=>'http://localhost:'+b.address().port);base='http://127.0.0.1:'+a.address().port;browser=await launch();});
test.after(async()=>{await browser?.close();a?.close();b?.close();});
async function open(name,o={}){const c=await browser.newContext({viewport:{width:1000,height:700},...o});const p=await c.newPage();await p.goto(base+'/'+name);await p.waitForTimeout(150);return p;}
const mk=(k,pic)=>({x:P.AT[k][0]*pic.w/1000,y:P.AT[k][1]*pic.h/700});

test('a picture keeps to 1,200 pixels a side, on an ordinary screen, a dense one and a large window; the page is left as it was',opts,async()=>{
  for(const [o,w,h] of [[{},1000,700],[{deviceScaleFactor:2},1000,700],[{viewport:{width:1600,height:900}},1200,675]]){
    const p=await open('plain',o),pic=await H.picture(p);
    assert.ok(Math.abs(pic.w-w)<=1&&Math.abs(pic.h-h)<=1,`${pic.w} x ${pic.h}`);assert.match(pic.sha,/^[0-9a-f]{64}$/);assert.equal(pic.jpeg[0],0xff);
    assert.equal(await p.evaluate(()=>document.getElementById('__owner_caret')),null);
    await p.context().close();
  }
});
// Dec 31, the first run on real sign-in pages, on a Mac: its dense screen put the page in the top left quarter of every picture, and every
// click went beside its box. An emulated dense screen (above) does not show that; a Chrome started on one does. Same for a page made larger.
test('a real dense screen, a page made larger, scroll bars: a box seen in the picture is where the click lands',opts,async()=>{
  const {spawn}=require('node:child_process'),os=require('node:os'),path=require('node:path'),pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
  for(const [dense,zoom] of [[1,1],[1.25,1],[2,1],[2,1.25]]){
    const dir=fs.mkdtempSync(path.join(os.tmpdir(),'dense-')),name=`screen ${dense}, page at ${zoom*100}%`;
    fs.mkdirSync(path.join(dir,'Default'));fs.writeFileSync(path.join(dir,'Default','Preferences'),JSON.stringify({partition:{default_zoom_level:{x:Math.log(zoom)/Math.log(1.2)}}}));
    const c=spawn(chrome,['--headless=new','--no-sandbox','--no-first-run','--remote-debugging-port=0','--user-data-dir='+dir,'--window-size=1280,800','--force-device-scale-factor='+dense,'about:blank'],{stdio:'ignore'});
    const gone=new Promise(r=>c.once('exit',r));let far;
    try{
      let port='';for(let i=0;i<80&&!port;i++){try{port=fs.readFileSync(path.join(dir,'DevToolsActivePort'),'utf8').split('\n')[0];}catch{}if(!port)await new Promise(r=>setTimeout(r,150));}
      far=await pw.chromium.connectOverCDP('http://127.0.0.1:'+port);const p=far.contexts()[0].pages()[0];
      await p.setContent('<body style="margin:0;background:#fff;height:3000px"><input id=i style="position:absolute;left:600px;top:300px;width:200px;height:40px;border:4px solid #000;box-sizing:border-box">');
      for(const y of [0,250]){
        await p.evaluate(y=>{document.activeElement.blur();scrollTo(0,y);},y);
        const pic=await H.picture(p),img=H.decodePng((await H.capture(p,{jpeg:false})).png);let x0=1e9,x1=0,y0=1e9,y1=0;
        for(let r=0;r<img.h;r++)for(let q=0;q<img.w-20;q++)if(img.px[(r*img.w+q)*img.bpp]<90){x0=Math.min(x0,q);x1=Math.max(x1,q);y0=Math.min(y0,r);y1=Math.max(y1,r);}
        const mark={x:(x0+x1)/2,y:(y0+y1)/2},r=await H.checkMarks(p,pic.sig,[mark]);
        assert.ok(r.ok,name+': '+JSON.stringify(r));assert.equal(r.points[0].what.kind,'text',name);
        assert.ok(Math.abs(r.points[0].x-700)<2&&Math.abs(r.points[0].y+y-320)<2,`${name}: ${r.points[0].x}, ${r.points[0].y+y}`);
        await H.typeAt(p,r.points[0],'ab');assert.equal(await p.evaluate(()=>i.value),y?'abab':'ab',name);
      }
    }finally{await far?.close().catch(()=>{});c.kill();await gone;try{fs.rmSync(dir,{recursive:true,force:true,maxRetries:5,retryDelay:200});}catch{}}
  }
});
test('a drawn button in another colour is the same place; an emptied place, or another thing there, is not',opts,async()=>{
  const c=await browser.newContext({viewport:{width:1000,height:700}}),p=await c.newPage();await p.setContent('<body style="margin:0"><canvas id=c width=1000 height=700></canvas>');
  const draw=(bg,ink,x=200,words='Continue')=>p.evaluate(([bg,ink,x,words])=>{const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,1000,700);if(!bg)return;g.fillStyle=bg;g.fillRect(x,300,200,40);g.fillStyle=ink;g.font='bold 22px sans-serif';g.fillText(words,x+50,328);},[bg,ink,x,words]);
  const sig=async()=>(await H.picture(p,{jpeg:false})).sig,box={x:180,y:286,w:240,h:68};
  await draw('#a5c0f0','#fff');const a=await sig();
  await draw('#2f6fde','#fff');assert.equal(H.recoloured(a,await sig(),box),true,'awake');
  await draw('');assert.equal(H.recoloured(a,await sig(),box),false,'gone');
  await draw('#2f6fde','#fff',300);assert.equal(H.recoloured(a,await sig(),box),false,'moved');
  assert.equal(H.sameWords('Log in','LOG IN ›'),true);assert.equal(H.sameWords('Continue','Continue with Google'),true);assert.equal(H.sameWords('Log in','Get a quote'),false);assert.equal(H.sameWords('x','x'),false);
  await c.close();
});
test('Chrome says what is under a point: ordinary boxes, a closed component, a frame of another website, a drawn page',opts,async()=>{
  const want={plain:['text','password','control'],shadow:['text','password','control'],frame:['text','password','control'],canvas:['drawn','drawn','drawn'],canvasinput:['drawn','drawn','drawn']};
  for(const [name,kinds] of Object.entries(want)){
    const p=await open(name),got=[];
    for(const k of ['user','pw','go']){const u=await H.under(p,...P.AT[k]);got.push(u.kind);if(name==='frame')assert.match(u.frame,/^http:\/\/localhost:/);
      if(kinds[0]==='text'&&k!=='go')assert.equal(u.label,k==='user'?'Email / User ID':'Password',name+' '+k);if(kinds[0]==='text'&&k==='go')assert.equal(u.label,'Log In');}
    assert.deepEqual(got,kinds,name);await p.context().close();
  }
});
test('a scrolled page: the point is still the point the picture shows',opts,async()=>{
  const p=await open('plain');await p.evaluate(()=>{document.body.style.height='3000px';u.style.top='900px';scrollTo(0,700);});await p.waitForTimeout(100);
  const u=await H.under(p,300,220);assert.equal(u.kind,'text');assert.equal(u.id,'u');
  const pic=await H.picture(p);assert.equal(pic.h,700);await p.context().close();
});
test('the place check: the same page passes, a form that moved or a box that filled up does not, the caret does not count',opts,async()=>{
  const p=await open('plain'),pic=await H.picture(p);
  await p.click('#u');await p.mouse.move(5,5);
  let r=await H.checkMarks(p,pic.sig,[mk('pw',pic),mk('go',pic)]);assert.equal(r.ok,true,JSON.stringify(r));
  await p.fill('#p','x'.repeat(8));r=await H.checkMarks(p,pic.sig,[mk('pw',pic)]);assert.equal(r.why,'page_changed');
  const q=await open('moves'),before=await H.picture(q);await q.waitForTimeout(1100);
  r=await H.checkMarks(q,before.sig,[mk('user',before)]);assert.equal(r.why,'page_changed');
  r=await H.checkMarks(q,before.sig,[{x:5000,y:1}]);assert.equal(r.why,'outside_the_picture');
  r=await H.checkMarks(q,{v:1,w:1,h:1,cols:1,rows:1,data:'!!'},[mk('user',before)]);assert.equal(r.ok,false);
  await p.context().close();await q.context().close();
});
test('a place that looks different for a moment is waited for; one that stays different is not the place',opts,async()=>{
  const p=await open('plain'),pic=await H.picture(p),marks=[mk('user',pic),mk('go',pic)];
  const ring=(ms,end)=>p.evaluate(([ms,end])=>{const a=u.animate([{boxShadow:'0 0 0 16px #06f',background:'#06f'},{boxShadow:end,background:end==='none'?'#fff':'#06f'}],{duration:ms,fill:end==='none'?'none':'forwards'});return a.finished&&null;},[ms,end]);
  await ring(900,'none');const first=await H.checkOnce(p,pic.sig,marks);assert.equal(first.why,'page_changed','in the middle of it');
  let r=await H.checkMarks(p,pic.sig,marks);assert.equal(r.ok,true,JSON.stringify({...r,now:0}));
  await ring(100,'0 0 0 16px #06f');const t0=Date.now();r=await H.checkMarks(p,pic.sig,marks);assert.equal(r.why,'page_changed');assert.ok(Date.now()-t0<6000);
  await p.context().close();
});
test('typing at a mark, page by page: the same marks work however the page is built',opts,async()=>{
  for(const name of ['plain','shadow','frame','canvas','canvasinput']){
    const p=await open(name),pic=await H.picture(p),r=await H.checkMarks(p,pic.sig,['user','pw','go'].map(k=>mk(k,pic)));assert.equal(r.ok,true,name);
    await H.typeAt(p,r.points[0],P.USER);await H.typeAt(p,r.points[1],P.PW);await H.press(p,r.points[2]);await p.waitForTimeout(150);
    assert.equal(await p.title(),'SIGNED IN '+P.USER,name);
    if(name==='plain'||name==='shadow'){const u=await H.under(p,...P.AT.user,{expect:P.USER});assert.equal(u.holds,true);assert.equal('value' in u,false);
      assert.equal((await H.under(p,...P.AT.user,{expect:'other'})).holds,false);}
    await p.context().close();
  }
});
test('a filled password, code or card box is grey in the picture, and gets its look back',opts,async()=>{
  const p=await open('plain');await p.evaluate(()=>{p.type='text';p.name='card_number';p.value='4111 1111';p.setAttribute('style',p.getAttribute('style')+';border:3px solid red');});
  const style=await p.getAttribute('#p','style'),pic=await H.picture(p),shot=H.decodePng((await H.capture(p,{jpeg:false})).png);
  const i=(280*shot.w+200)*shot.bpp;assert.ok(Math.abs(shot.px[i]-0x88)<4,'grey');assert.equal(await p.getAttribute('#p','style'),style);assert.ok(pic.sig);await p.context().close();
});
test('gestures: double, hold, right-click with and without a menu of the page, hover, drag and drop, a slider, a list',opts,async()=>{
  const p=await open('gestures'),log=()=>p.evaluate(()=>L.splice(0));
  await H.press(p,{x:60,y:415},{how:'double'});assert.deepEqual(await log(),['click','click','double']);
  await H.press(p,{x:60,y:465},{how:'hold',ms:900});assert.match((await log())[0],/^held:(0\.9|1)$/);
  assert.equal((await H.press(p,{x:560,y:220},{how:'right'})).menu,'page');assert.deepEqual(await log(),['own menu']);
  assert.equal((await H.press(p,{x:720,y:220},{how:'right'})).menu,'none');
  assert.equal(await p.evaluate(()=>Object.getOwnPropertySymbols(window).filter(s=>/owner\.(menu|covered)/.test(String(s))).length),0,'nothing left on the page');
  await H.hover(p,{x:60,y:35});assert.equal(await p.evaluate(()=>getComputedStyle(sub).display),'block');
  await H.drag(p,{x:60,y:165},{x:370,y:190});assert.deepEqual(await log(),['drop:x']);
  await H.drag(p,{x:22,y:305},{x:170,y:305});assert.deepEqual(await log(),['slide:50']);
  await H.drag(p,{x:560,y:35},{x:560,y:98});assert.deepEqual(await log(),['sort:two,three,one']);await p.context().close();
});
test('the marks are drawn into the picture, never into the page; a PNG written here is read back the same',opts,async()=>{
  const p=await open('plain'),before=await p.content(),c=await H.capture(p,{jpeg:false}),img=H.decodePng(c.png),was=Buffer.from(img.px);
  H.drawMarks(img,[{x:300,y:200,n:1},{x:300,y:280,n:2},{x:2,y:2,n:3}]);assert.notDeepEqual(img.px,was);
  const back=H.decodePng(H.encodePng(img));assert.deepEqual([back.w,back.h,Buffer.compare(back.px,img.px)],[img.w,img.h,0]);assert.equal(await p.content(),before);await p.context().close();
});
test('the driver carries this file byte for byte',()=>{
  const run=fs.readFileSync(require.resolve('../web-plugin/runner.cjs'),'utf8'),own=fs.readFileSync(require.resolve('./hands.cjs'),'utf8');
  const m=/\/\* hands:begin[^\n]*\n([\s\S]*?)\n?\/\* hands:end \*\//.exec(run);assert.ok(m,'runner.cjs has the block');assert.equal(m[1].trim(),own.trim(),'run python3 integrations/browser-worker/bundle.py --hands');
});
