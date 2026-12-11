// 0.46.3 (web 0.57.0, Dec 9, practice quiz): a look in figure mode returns the picture itself, cut out of the page and drawn at
// up to its natural size, instead of a screenshot of the whole page with the picture a few hundred pixels wide. Nothing is
// clicked, scrolled or fetched. And the point probe says when the element under a position is only a picture.
// Needs Chrome: PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.figure.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const chrome=process.env.PROCURATOR_TEST_CHROME,pw=process.env.PROCURATOR_PLAYWRIGHT_PATH;
const {run}=require('./runner.cjs');
const skip=!(chrome&&pw)&&'needs Chrome';

const zlib=require('node:zlib');
// A PNG of w x h: white, with a 6x6 red square at (w*0.625, h*0.5): one and a half pixels when a 1600-wide picture is shown 400 wide.
function png(w,h){
  const row=Buffer.alloc(1+w*3,255);row[0]=0;const rows=[];const x0=Math.round(w*0.625),y0=Math.round(h*0.5);
  const marked=Buffer.from(row);for(let x=x0;x<x0+6;x++){marked[1+x*3]=255;marked[2+x*3]=0;marked[3+x*3]=0;}
  for(let y=0;y<h;y++)rows.push(y>=y0&&y<y0+6?marked:row);
  const chunk=(type,data)=>{const len=Buffer.alloc(4);len.writeUInt32BE(data.length);const body=Buffer.concat([Buffer.from(type),data]);const crc=Buffer.alloc(4);crc.writeUInt32BE(zlib.crc32(body)>>>0);return Buffer.concat([len,body,crc]);};
  const head=Buffer.alloc(13);head.writeUInt32BE(w,0);head.writeUInt32BE(h,4);head[8]=8;head[9]=2;
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',head),chunk('IDAT',zlib.deflateSync(Buffer.concat(rows))),chunk('IEND',Buffer.alloc(0))]);
}
const FIG=(w=1600,h=1200)=>png(w,h);
const SVG=(w,h)=>`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><rect width="${w}" height="${h}" fill="#dddddd"/></svg>`;
const QUESTION=(extra='',style='width:400px;height:300px')=>'<title>Question 7</title><header><img src="/logo.svg" width="200" height="120" alt="Example Bank"></header>'+
  '<h1>Question 7</h1><p>A 54-year-old man is evaluated for abdominal pain.</p>'+
  `<img id="fig" src="/fig.png" style="${style}" alt="Abdominal CT scan">`+
  '<img src="/icon.svg" width="24" height="24" alt="flag"><form action="/answer"><label><input type="radio" name="a" value="A"> A. Observation</label>'+
  '<label><input type="radio" name="a" value="B"> B. Surgery</label><button type="submit">Submit your answer</button></form>'+extra;

async function lab(t,body,{viewport={width:1280,height:800},fig=FIG()}={}){
  const {chromium}=require(pw);
  const browser=await chromium.launch({executablePath:chrome,headless:true});t.after(()=>browser.close());
  const context=await browser.newContext({viewport});const asked=[];
  await context.route('https://quiz.example.org/**',r=>{const u=new URL(r.request().url());asked.push(u.pathname);
    if(u.pathname==='/fig.png')return r.fulfill({contentType:'image/png',body:fig});
    if(u.pathname.endsWith('.svg'))return r.fulfill({contentType:'image/svg+xml',body:SVG(200,120)});
    r.fulfill({contentType:'text/html',body});});
  const page=await context.newPage();await page.goto('https://quiz.example.org/q/7');
  await page.waitForFunction(()=>[...document.images].every(i=>i.complete));
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const base={connectUrl:'unused',origin:'https://quiz.example.org',url:'https://quiz.example.org/q/7',relaxed:true,proto:38};
  const look=async(extra={})=>run({...base,operation:'look',...extra},()=>{},connect);
  // the size of a JPEG and the colour of one of its pixels, read by the browser itself
  const read=async(b64,x,y,type='image/jpeg')=>{const p=await context.newPage();try{return await p.evaluate(async([b64,x,y,type])=>{const i=new Image();i.src='data:'+type+';base64,'+b64;await i.decode();
    const c=document.createElement('canvas');c.width=i.naturalWidth;c.height=i.naturalHeight;const g=c.getContext('2d');g.drawImage(i,0,0);
    return {w:i.naturalWidth,h:i.naturalHeight,px:[...g.getImageData(x,y,1,1).data].slice(0,3)};},[b64,x,y,type]);}finally{await p.close();}};
  return {page,context,look,read,asked,connect,base};
}
const red=px=>px[0]>150&&px[1]<90&&px[2]<90;   // a JPEG crop softens it

test('figure mode returns the picture at its natural size, with nothing drawn over it and nothing moved',{skip},async t=>{
  const {page,look,read,asked}=await lab(t,QUESTION());
  const before=asked.length,scroll=await page.evaluate(()=>scrollY);
  const r=await look({figure:true});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.deepEqual(r.marks,[]);
  assert.deepEqual(r.figure.natural,[1600,1200]);assert.deepEqual(r.figure.shown,[400,300]);assert.deepEqual(r.figure.sent,[1600,1200]);
  assert.equal(r.figure.how,'the picture file the page loaded');assert.equal(r.image_type,'image/png');assert.equal(r.figure.type,'image/png');
  assert.equal(r.figure.tag,'img');assert.equal(r.figure.alt,'Abdominal CT scan');
  assert.equal(r.figure.on_screen,true);assert.equal(r.figure.whole_on_screen,true);assert.equal(r.figure.pictures_on_page,1,'the logo in the header and the 24 px icon are not figures');
  const got=await read(r.image_b64,1003,603,r.image_type);
  assert.deepEqual([got.w,got.h],[1600,1200]);
  assert.ok(red(got.px),'the 6 px detail is there, in red: '+got.px);
  assert.equal(asked.length,before,'nothing was fetched again');
  assert.equal(await page.evaluate(()=>scrollY),scroll);
  assert.equal(await page.evaluate(()=>!!document.getElementById('__procurator_marks')),false);
  assert.equal(typeof r.digest,'string');assert.equal(r.url,'https://quiz.example.org/q/7');
  // the same page without the flag: the screenshot it always was
  const old=await look();
  assert.equal(old.ok,true);assert.equal(old.figure,undefined);assert.ok(old.marks.length>=3);
  const shot=await read(old.image_b64,1,1);
  assert.deepEqual([shot.w,shot.h],[1280,800]);
});

test('a picture below the fold is read whole without scrolling; the one on screen is preferred to a larger one further down',{skip},async t=>{
  const tall='<div style="height:1400px"></div><img id="low" src="/fig.png" style="width:800px;height:600px" alt="Second figure">';
  const {page,look,read}=await lab(t,QUESTION(tall));
  const r=await look({figure:true});
  assert.equal(r.figure.alt,'Abdominal CT scan','on screen wins over larger');
  assert.equal(r.figure.pictures_on_page,2);
  await page.evaluate(()=>document.getElementById('fig').remove());
  const low=await look({figure:true});
  assert.equal(low.figure.alt,'Second figure');assert.equal(low.figure.on_screen,false);
  assert.deepEqual(low.figure.sent,[1600,1200]);
  const got=await read(low.image_b64,1003,603,low.image_type);
  assert.ok(red(got.px),String(got.px));
  assert.equal(await page.evaluate(()=>scrollY),0,'not scrolled');
});

test('a picture shown at its own size, an oversized one, a data: picture, a canvas, and a page with no picture',{skip},async t=>{
  const same=await lab(t,QUESTION('','width:400px;height:300px'),{fig:FIG(400,300)});
  const s=await same.look({figure:true});
  assert.deepEqual(s.figure.sent,[400,300]);assert.equal(s.figure.how,'as the page shows it');assert.equal(s.image_type,'image/jpeg');
  const got=await same.read(s.image_b64,251,151);
  assert.deepEqual([got.w,got.h],[400,300]);assert.ok(red(got.px),'the crop is the picture, in place: '+got.px);
  // wider than a vision model takes: not sent as a file; the page's own drawing instead
  const huge=await lab(t,QUESTION('','width:820px;height:30px;min-height:100px'),{fig:FIG(8200,300)});
  const h=await huge.look({figure:true});
  assert.deepEqual(h.figure.natural,[8200,300]);assert.equal(h.figure.how,'as the page shows it');assert.deepEqual(h.figure.sent,[820,100]);
  // a picture carried in the page itself
  const inline=await lab(t,QUESTION().replace('src="/fig.png"','src="data:image/png;base64,'+FIG(1200,900).toString('base64')+'"'));
  const d=await inline.look({figure:true});
  assert.deepEqual(d.figure.sent,[1200,900]);assert.equal(d.figure.how,'the picture file the page loaded');
  assert.ok(red((await inline.read(d.image_b64,753,453,d.image_type)).px));
  const canvas=await lab(t,'<title>Chart</title><h1>Chart</h1><canvas id="c" width="1200" height="600" style="width:400px;height:200px"></canvas>'+
    '<script>const g=document.getElementById("c").getContext("2d");g.fillStyle="#fff";g.fillRect(0,0,1200,600);g.fillStyle="#f00";g.fillRect(900,300,4,4);</script><button>Next</button>');
  const c=await canvas.look({figure:true});
  assert.equal(c.figure.tag,'canvas');assert.deepEqual(c.figure.sent,[1200,600]);assert.equal(c.image_type,'image/png');assert.equal(c.figure.how,"the canvas's own pixels");
  assert.ok(red((await canvas.read(c.image_b64,902,302,'image/png')).px));
  const none=await lab(t,'<title>Text only</title><h1>Question 8</h1><p>No figure here.</p><img src="/icon.svg" width="24" height="24" alt="flag"><button>Next</button>');
  const n=await none.look({figure:true});
  assert.equal(n.ok,true);assert.equal(n.figure,undefined);assert.equal(n.image_type,undefined);assert.ok(n.marks.length>=1,'the ordinary look, with its boxes');
});

test('a sign-in page is refused in figure mode as in any look',{skip},async t=>{
  const {look}=await lab(t,'<title>Sign in</title><img src="/fig.png" width="400" height="300"><form><input type="password" name="p"><button>Sign in</button></form>');
  assert.deepEqual(await look({figure:true}),{ok:false,kind:'look_refused_signin'});
});

test('the point probe says when the element at a position is only a picture',{skip},async t=>{
  const page_=QUESTION('<div id="wrap" tabindex="0" style="width:300px;height:200px"><img src="/fig.png" width="300" height="200" alt=""></div>'+
    '<div id="card" tabindex="0" style="width:300px"><img src="/fig.png" width="300" height="100" alt=""><a href="/buy">Buy now</a></div>');
  const {page,connect,base}=await lab(t,page_,{viewport:{width:1280,height:1400}});
  const at=async sel=>{const b=await page.locator(sel).boundingBox();
    return (await run({...base,operation:'point',x:Math.round(b.x+b.width/2),y:Math.round(b.y+b.height/2)},()=>{},connect)).element;};
  const fig=await at('#fig');
  assert.equal(fig.tag,'img');assert.equal(fig.media,true);assert.equal(fig.label,'Abdominal CT scan');assert.equal(fig.form_action,'');
  const wrap=await at('#wrap img');
  assert.equal(wrap.tag,'div');assert.equal(wrap.media,true,'an unlabelled wrapper that holds only a picture');
  const card=await at('#card img');
  assert.equal(card.media,false,'a wrapper that also holds a link is not a picture');
  const button=await at('button[type=submit]');
  assert.equal(button.tag,'button');assert.equal(button.media,false);
});
