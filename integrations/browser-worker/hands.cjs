'use strict';
// PROCURATOR hands (web 0.60.0, driver 0.53.0, browser worker 1.9.9, Dec 31 2026): a picture, the mouse and the keyboard.
//
// Until now everything the browser tools and the vault could touch had to be an element the page could LIST: a control with a tag, a
// label, a place in the document. A page that draws its own boxes (a canvas, several app frameworks), or keeps them inside a closed
// component or another website's frame, has nothing to list, and both answered "no fields". This module uses only what every page has.
//
//   picture(page)            the visible page as a JPEG, at most 1,200 pixels a side (the gateway's own limit, so what the model is
//                            shown is never resized behind its back), and a SIGNATURE of it: the average colour of each 8 x 8 cell.
//   place(sig, now, box)     did this place on the page change since that picture? A step at a place the owner or the assistant saw is
//                            taken only while the place still looks the same.
//   under(page, x, y)        what Chrome has at that point, asked of Chrome itself, so through closed shadow roots and frames too.
//                            It is asked AFTER the place is chosen: it never finds a box, it only says what is there.
//   press / move / drag / type / right-click   the real mouse and the real keyboard, no script on the page.
//
// Two drivers use it: runner.cjs (the browser tools; the block between hands:begin and hands:end there is this file, byte for byte,
// see bundle.py) and vault_driver.cjs. Nothing here logs, returns or keeps a typed value. Nothing here tries to look like a person:
// no random paths, no random timing. A human check is never pressed, held or dragged by either caller.
const zlib=require('node:zlib'),crypto=require('node:crypto');
const SIDE=1200,CELL=8,COLOUR=14;      // COLOUR: how far a cell's average may move before the cell counts as changed (0 to 255)
const sleep=ms=>new Promise(r=>setTimeout(r,ms));

// ------------------------------------------------------------------------------------------------ pictures
// A PNG as pixels: 8-bit RGB or RGBA, not interlaced, which is what Chrome's own capture gives.
function decodePng(buf){
  let p=8,w=0,h=0,ct=0;const idat=[];
  while(p<buf.length){
    const len=buf.readUInt32BE(p),type=buf.toString('latin1',p+4,p+8),d=buf.subarray(p+8,p+8+len);
    if(type==='IHDR'){w=d.readUInt32BE(0);h=d.readUInt32BE(4);ct=d[9];if(d[8]!==8||d[12]!==0||(ct!==2&&ct!==6))throw new Error('unexpected picture format');}
    else if(type==='IDAT')idat.push(d);
    p+=12+len;
  }
  const bpp=ct===6?4:3,raw=zlib.inflateSync(Buffer.concat(idat)),row=w*bpp,px=Buffer.alloc(h*row);
  for(let y=0;y<h;y++){
    const f=raw[y*(row+1)],s=y*(row+1)+1,o=y*row;
    if(f===0){raw.copy(px,o,s,s+row);continue;}
    for(let x=0;x<row;x++){
      const a=x>=bpp?px[o+x-bpp]:0,b=y?px[o-row+x]:0,c=x>=bpp&&y?px[o-row+x-bpp]:0;let v=raw[s+x];
      if(f===1)v+=a;else if(f===2)v+=b;else if(f===3)v+=(a+b)>>1;
      else if(f===4){const q=a+b-c,pa=Math.abs(q-a),pb=Math.abs(q-b),pc=Math.abs(q-c);v+=pa<=pb&&pa<=pc?a:pb<=pc?b:c;}
      px[o+x]=v&255;
    }
  }
  return {w,h,bpp,px};
}
const CRC=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xedb88320^(c>>>1):c>>>1;t[n]=c>>>0;}return t;})();
function encodePng({w,h,bpp,px}){
  const crc=b=>{let c=0xffffffff;for(const x of b)c=CRC[(c^x)&255]^(c>>>8);return (c^0xffffffff)>>>0;};
  const chunk=(type,d)=>{const head=Buffer.alloc(4);head.writeUInt32BE(d.length);const body=Buffer.concat([Buffer.from(type,'latin1'),d]),end=Buffer.alloc(4);end.writeUInt32BE(crc(body));return Buffer.concat([head,body,end]);};
  const ihdr=Buffer.alloc(13);ihdr.writeUInt32BE(w,0);ihdr.writeUInt32BE(h,4);ihdr[8]=8;ihdr[9]=bpp===4?6:2;
  const raw=Buffer.alloc(h*(w*bpp+1));for(let y=0;y<h;y++)px.copy(raw,y*(w*bpp+1)+1,y*w*bpp,(y+1)*w*bpp);
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',ihdr),chunk('IDAT',zlib.deflateSync(raw,{level:6})),chunk('IEND',Buffer.alloc(0))]);
}
// The owner's card: a ring and a number at each marked place, drawn into the picture (never into the page).
function drawMarks(img,marks){
  const set=(x,y,c)=>{x=Math.round(x);y=Math.round(y);if(x<0||y<0||x>=img.w||y>=img.h)return;const i=(y*img.w+x)*img.bpp;img.px[i]=c[0];img.px[i+1]=c[1];img.px[i+2]=c[2];if(img.bpp===4)img.px[i+3]=255;};
  const RED=[230,0,60],WHITE=[255,255,255];
  // digits as 3 x 5 dots, two-sided contrast (white under red) so the mark shows on any page
  const DIGIT={1:'010110010010111',2:'111001111100111',3:'111001111001111',4:'101101111001001',5:'111100111001111',6:'111100111101111',7:'111001010010010',8:'111101111101111',9:'111101111001111'};
  for(const m of marks){
    for(let r=9;r<=17;r++){const c=r>=11&&r<=15?RED:WHITE;for(let a=0;a<720;a++)set(m.x+r*Math.cos(a*Math.PI/360),m.y+r*Math.sin(a*Math.PI/360),c);}
    for(let d=-3;d<=3;d++){set(m.x+d,m.y,RED);set(m.x,m.y+d,RED);}
    const bits=DIGIT[m.n];if(!bits)continue;const ox=m.x+20,oy=m.y-26;
    for(let y=-3;y<18;y++)for(let x=-3;x<12;x++)set(ox+x,oy+y,RED);
    for(let i=0;i<15;i++)if(bits[i]==='1')for(let y=0;y<3;y++)for(let x=0;x<3;x++)set(ox+(i%3)*3+x,oy+Math.floor(i/3)*3+y,WHITE);
  }
  return img;
}
function signature(img){
  const cols=Math.ceil(img.w/CELL),rows=Math.ceil(img.h/CELL),out=Buffer.alloc(cols*rows*3);
  for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){
    let R=0,G=0,B=0,n=0;const y1=Math.min(img.h,(r+1)*CELL),x1=Math.min(img.w,(c+1)*CELL);
    for(let y=r*CELL;y<y1;y++)for(let x=c*CELL,i=(y*img.w+x)*img.bpp;x<x1;x++,i+=img.bpp){R+=img.px[i];G+=img.px[i+1];B+=img.px[i+2];n++;}
    const o=(r*cols+c)*3;out[o]=R/n;out[o+1]=G/n;out[o+2]=B/n;
  }
  return {v:1,w:img.w,h:img.h,cols,rows,data:zlib.deflateRawSync(out,{level:9}).toString('base64')};
}
function openSig(s){
  if(!s||s.v!==1||!Number.isInteger(s.cols)||!Number.isInteger(s.rows)||s.cols<1||s.rows<1||s.cols>200||s.rows>200||typeof s.data!=='string'||s.data.length>400000)return null;
  try{const d=zlib.inflateRawSync(Buffer.from(s.data,'base64'),{maxOutputLength:s.cols*s.rows*3+1});return d.length===s.cols*s.rows*3?{...s,cells:d}:null;}catch{return null;}
}
// The share of cells that changed inside a box of the picture (0 to 1). Another size of picture is another page view: all of it changed.
function place(a,b,box){
  const A=a&&a.cells?a:openSig(a),B=b&&b.cells?b:openSig(b);
  if(!A||!B||A.w!==B.w||A.h!==B.h)return 1;
  const c0=Math.max(0,Math.floor(box.x/CELL)),c1=Math.min(A.cols-1,Math.floor((box.x+box.w-1)/CELL)),r0=Math.max(0,Math.floor(box.y/CELL)),r1=Math.min(A.rows-1,Math.floor((box.y+box.h-1)/CELL));
  let n=0,bad=0;
  for(let r=r0;r<=r1;r++)for(let c=c0;c<=c1;c++){const i=(r*A.cols+c)*3;n++;if(Math.abs(A.cells[i]-B.cells[i])>COLOUR||Math.abs(A.cells[i+1]-B.cells[i+1])>COLOUR||Math.abs(A.cells[i+2]-B.cells[i+2])>COLOUR)bad++;}
  return n?bad/n:1;
}

// What is covered with grey in every picture: boxes that hold a password, a code or a card number. An empty one stays as it looks (the
// owner and the model have to see that it is a box). Undone right after; a frame that cannot be reached is another website's and shows
// what that website shows (dots for a password).
const SECRET_BOXES='input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"],input[name*="otp" i],input[name*="passcode" i],input[name*="cvv" i],input[name*="cvc" i],input[name*="card" i][name*="number" i],input[name*="ssn" i],input[id*="ssn" i]';
const COVER=sel=>{const K=Symbol.for('owner.covered'),list=[];const walk=r=>{for(const e of r.querySelectorAll(sel))if(e.value)list.push([e,e.getAttribute('style')]);for(const e of r.querySelectorAll('*'))if(e.shadowRoot)walk(e.shadowRoot);};walk(document);
  for(const [e] of list)for(const [a,v] of [['background','#888'],['color','#888'],['-webkit-text-fill-color','#888'],['text-shadow','none'],['caret-color','transparent']])e.style.setProperty(a,v,'important');window[K]=list;return list.length;};
const UNCOVER=()=>{const K=Symbol.for('owner.covered');for(const [e,s] of window[K]||[]){if(s===null)e.removeAttribute('style');else e.setAttribute('style',s);}delete window[K];};

// The caret blinks: it is hidden for the length of the picture, or a place would "change" by itself twice a second.
const NO_CARET=()=>{const s=document.createElement('style');s.id='__owner_caret';s.textContent='*{caret-color:transparent!important}';document.documentElement.appendChild(s);};
const CARET=()=>{document.getElementById('__owner_caret')?.remove();};

const SCALE=new WeakMap();
async function capture(page,{jpeg=true,quality=70,secrets=SECRET_BOXES}={}){
  const view=await page.evaluate(()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio||1}));
  const cdp=await page.context().newCDPSession(page);
  const frames=page.frames();
  for(const f of frames)await f.evaluate(COVER,secrets).catch(()=>{});
  for(const f of frames)await f.evaluate(NO_CARET).catch(()=>{});
  try{
    // The css sizes: the older visualViewport counts the SCREEN's pixels, and on a dense screen (every Mac laptop) that made a picture with the
    // page in its top left quarter (Dec 31, the first real sign-in pages). What is pictured is the page without its scroll bars, so that is
    // also what a place on the picture is measured against (innerWidth counts the bar: 15 pixels off at the right edge).
    const m=await cdp.send('Page.getLayoutMetrics'),v=m.cssVisualViewport||m.cssLayoutViewport||{};
    const width=view.width=v.clientWidth||view.width,height=view.height=v.clientHeight||view.height;
    const k=Math.min(1,SIDE/Math.max(view.width,view.height)),want=Math.round(view.width*k);
    const z=v.zoom||1,clip={x:(v.pageX||0)*z,y:(v.pageY||0)*z,width:width*z,height:height*z,scale:SCALE.get(page)||k/z};     // zoom: the owner made this page larger in Chrome
    const shoot=async o=>Buffer.from((await cdp.send('Page.captureScreenshot',{...o,clip,captureBeyondViewport:false})).data,'base64');
    // How many picture pixels a page pixel gives depends on the screen (a dense one doubles them, an emulated one may not): measured, not assumed.
    let P=await shoot({format:'png'});const got=P.readUInt32BE(16);
    if(Math.abs(got-want)>1){clip.scale*=want/got;P=await shoot({format:'png'});}
    SCALE.set(page,clip.scale);
    const J=jpeg?await shoot({format:'jpeg',quality}):null;
    return {png:P,jpeg:J,view};
  }finally{
    for(const f of frames)await f.evaluate(CARET).catch(()=>{});
    for(const f of frames)await f.evaluate(UNCOVER).catch(()=>{});
    await cdp.detach().catch(()=>{});
  }
}
// {jpeg, sig, sha, w, h, view}. sha is the hash of what the model and the owner were shown.
async function picture(page,o={}){
  const c=await capture(page,o),img=decodePng(c.png),sig=signature(img);
  return {jpeg:c.jpeg,sig,sha:c.jpeg?crypto.createHash('sha256').update(c.jpeg).digest('hex'):'',w:img.w,h:img.h,view:c.view};
}

// ------------------------------------------------------------------------------------------------ what is at a point
// Runs on the element Chrome names, wherever it lives. o.expect: the text just typed; the answer says only whether the box holds it.
const DESCRIBE=function(o){
  let n=this;if(n&&n.nodeType===3)n=n.parentElement;if(!n||n.nodeType!==1)n=document.documentElement;
  const up=(e,sel)=>{for(let k=e;k;){const c=k.closest&&k.closest(sel);if(c)return c;const r=k.getRootNode&&k.getRootNode();k=r&&r.host||null;}return null;};
  const words=s=>String(s==null?'':s).replace(/\s+/g,' ').trim();
  const SEL='button,a[href],input,select,textarea,label,summary,[contenteditable=""],[contenteditable="true"],[contenteditable="plaintext-only"],[role="button"],[role="link"],[role="option"],[role="tab"],[role="menuitem"],[role="menuitemcheckbox"],[role="menuitemradio"],[role="checkbox"],[role="radio"],[role="switch"],[role="slider"],[role="textbox"],[role="searchbox"],[role="combobox"],[role="treeitem"],[role="gridcell"],[onclick],[tabindex]:not([tabindex="-1"])';
  let e=up(n,SEL);if(e&&e.tagName==='LABEL'&&e.control)e=e.control;
  const known=!!e;e=e||n;
  const tag=e.tagName.toLowerCase(),type=tag==='input'||tag==='button'?String(e.type||'').toLowerCase():'',role=e.getAttribute('role')||'';
  const TEXT=['text','email','tel','search','url','number','date','datetime-local','month','week','time',''];
  const editable=!!e.isContentEditable||role==='textbox'||role==='searchbox';
  const root=e.getRootNode&&e.getRootNode(),by=id=>{try{return (root.getElementById?root:document).getElementById(id);}catch{return null;}};
  const labelled=words((e.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean).map(i=>words(by(i)&&by(i).textContent)).join(' '));
  const own=tag==='input'||tag==='textarea'||tag==='select'||editable;
  // A box with no label of its own is named by the nearest short words above it or to its left, as a person reads it. By where they
  // stand on the screen, not by their order in the document: a page may list its labels first and its boxes after.
  const before=()=>{const b=e.getBoundingClientRect();let best='',far=1e9,n=0;
    const near=[];for(let r=root;r&&r.querySelectorAll;r=r.host?r.host.getRootNode():null)near.push(...r.querySelectorAll('label,legend,span,div,p,td,th,dt,b,strong,h1,h2,h3,h4,h5,h6,li'));
    for(const k of near){
      if(++n>4000)break;if(k===e||k.contains(e)||k.childElementCount>2)continue;const t=words(k.textContent);if(!t||t.length>120)continue;
      const r=k.getBoundingClientRect();if(!r.width||!r.height)continue;
      const above=b.top-r.bottom,left=b.left-r.right;let d=1e9;
      if(above>=-4&&above<=48&&r.left<b.right&&r.right>b.left)d=above+Math.abs(r.left-b.left)/8;
      else if(left>=-4&&left<=260&&r.top<b.bottom&&r.bottom>b.top)d=left/2+4;
      if(d<far){far=d;best=t;}
    }return best;};
  const label=words(e.getAttribute('aria-label')||labelled||(own?words([...(e.labels||[])].map(l=>l.innerText||l.textContent).join(' '))||e.getAttribute('placeholder')||e.getAttribute('title')||(type==='submit'||type==='button'||type==='reset'?e.value:'')||before():words(e.innerText)||e.getAttribute('title')||e.getAttribute('alt')||(e.querySelector&&e.querySelector('img[alt]')?e.querySelector('img[alt]').alt:''))).slice(0,160);
  const r=e.getBoundingClientRect(),area=r.width*r.height/Math.max(1,innerWidth*innerHeight);
  const DRAWN=/^(?:canvas|embed|object|video|iframe|frame)$/;
  let kind;
  if(tag==='input'&&type==='password')kind='password';
  else if((tag==='input'&&TEXT.includes(type))||tag==='textarea'||editable)kind='text';
  else if(known&&!(DRAWN.test(tag)||(area>0.5&&!label)))kind='control';
  else if(!DRAWN.test(tag)&&label&&label.length<=120&&area<0.4&&tag!=='html'&&tag!=='body')kind='words';
  else kind='drawn';      // Chrome cannot tell what is drawn there
  const f=e.form||null;let act='';if(f){const a=f.getAttribute('action');try{act=a?new URL(a,f.baseURI).href:document.URL;}catch{act='';}}
  const out={kind,tag,type,role,label:kind==='drawn'?'':label,name:String(e.getAttribute('name')||'').slice(0,80),id:String(e.id||'').slice(0,80),autocomplete:String(e.getAttribute('autocomplete')||'').slice(0,40),
    href:tag==='a'?String(e.href||'').slice(0,2048):'',form_action:act.slice(0,2048),disabled:!!e.disabled||e.getAttribute('aria-disabled')==='true',readonly:!!e.readOnly,checked:!!e.checked,multiline:tag==='textarea'||(editable&&role!=='searchbox'&&e.getAttribute('aria-multiline')!=='false'),
    described:words((e.getAttribute('aria-describedby')||'').split(/\s+/).filter(Boolean).map(i=>words(by(i)&&by(i).textContent)).join(' ')).slice(0,160),
    box:{x:r.left,y:r.top,w:r.width,h:r.height},origin:location.origin};
  if(own&&tag!=='select'){const v=tag==='input'||tag==='textarea'?String(e.value):String(e.innerText||'');out.filled=v.length>0;
    if(o&&typeof o.expect==='string'){const flat=s=>s.replace(/\r\n/g,'\n').trim(),d=s=>s.replace(/\D/g,'');
      out.holds=flat(v)===flat(o.expect)||words(v)===words(o.expect)||(/\d{4}/.test(d(o.expect))&&!/[a-z]/i.test(o.expect)&&d(v).endsWith(d(o.expect)));}}
  return out;
};
// An ordinary list (select) at a point: set to the one choice that has these words. Opening it would show the computer's own menu, which is in
// no picture and, on a Mac, takes the keys. Without a match the answer carries the list's choices.
const CHOOSE=function(want){
  let e=this.nodeType===3?this.parentElement:this;if(e&&e.tagName==='IFRAME')return {frame:true};e=e&&e.closest?e.closest('select,option'):null;if(e&&e.tagName==='OPTION')e=e.closest('select');
  if(!e||e.disabled)return {list:false};
  const w=s=>String(s==null?'':s).replace(/\s+/g,' ').trim(),of=x=>w(x.label||x.text),low=x=>of(x).toLowerCase(),all=[...e.options].filter(x=>!x.disabled&&of(x)),t=w(want).toLowerCase();
  const out={list:true,choices:all.slice(0,20).map(x=>of(x).slice(0,60)),now:e.selectedOptions[0]?of(e.selectedOptions[0]).slice(0,60):''};
  if(!t)return out;
  let hit=all.filter(x=>low(x)===t).slice(0,1);if(!hit.length)hit=all.filter(x=>low(x).startsWith(t));if(!hit.length)hit=all.filter(x=>low(x).includes(t)||(low(x).length>2&&t.includes(low(x))));
  if(hit.length!==1)return out;
  e.focus();hit[0].selected=true;for(const k of ['input','change'])e.dispatchEvent(new Event(k,{bubbles:true,composed:true}));
  return {...out,chosen:of(hit[0]).slice(0,60)};
};
async function choose(page,p,want){
  let r=await askNode(page,page,p.x,p.y,String(want||''),CHOOSE);
  if(r&&r.frame){let found=null;
    for(const f of page.frames()){if(f===page.mainFrame())continue;const el=await f.frameElement().catch(()=>null),b=el&&await el.boundingBox().catch(()=>null);
      if(b&&p.x>=b.x&&p.x<b.x+b.width&&p.y>=b.y&&p.y<b.y+b.height&&(!found||b.width*b.height<found.b.width*found.b.height))found={f,b};}
    r=found?await askNode(page,found.f,p.x-found.b.x,p.y-found.b.y,String(want||''),CHOOSE):null;}
  return r&&r.list?r:{list:false};
}
async function askNode(page,target,x,y,o,fn=DESCRIBE){
  const s=await page.context().newCDPSession(target);
  try{
    await s.send('DOM.getDocument',{depth:0});
    const {result:{value:off}}=await s.send('Runtime.evaluate',{expression:'({x:scrollX,y:scrollY})',returnByValue:true});
    const hit=await s.send('DOM.getNodeForLocation',{x:Math.round(x+off.x),y:Math.round(y+off.y),includeUserAgentShadowDOM:false});
    const {object}=await s.send('DOM.resolveNode',{backendNodeId:hit.backendNodeId});
    const {result}=await s.send('Runtime.callFunctionOn',{objectId:object.objectId,functionDeclaration:fn.toString(),arguments:[{value:o===undefined?{}:o}],returnByValue:true});
    const v=result&&result.value;return v?{...v,node:hit.backendNodeId}:null;
  }catch{return null;}finally{await s.detach().catch(()=>{});}
}
async function under(page,x,y,o){
  let d=await askNode(page,page,x,y,o),dx=0,dy=0,frame='';
  for(let hop=0;d&&hop<4&&(d.tag==='iframe'||d.tag==='frame');hop++){
    // a frame of another website is a page of its own to Chrome: the same question is asked there
    let found=null;
    for(const f of page.frames()){
      if(f===page.mainFrame())continue;
      const el=await f.frameElement().catch(()=>null),b=el&&await el.boundingBox().catch(()=>null);
      if(b&&x>=b.x&&x<b.x+b.width&&y>=b.y&&y<b.y+b.height&&(!found||b.width*b.height<found.b.width*found.b.height))found={f,b};
    }
    if(!found)break;
    const inner=await askNode(page,found.f,x-found.b.x,y-found.b.y,o);
    if(!inner)break;
    d=inner;dx=found.b.x;dy=found.b.y;frame=inner.origin;
    if(d.tag!=='iframe'&&d.tag!=='frame')break;
  }
  if(!d)return {kind:'nothing',tag:'',type:'',role:'',label:'',box:null};
  const main=await page.evaluate(()=>location.origin).catch(()=>'');
  if(d.origin&&d.origin!==main)frame=d.origin;
  return {...d,box:d.box?{x:d.box.x+dx,y:d.box.y+dy,w:d.box.w,h:d.box.h}:null,...(frame&&frame!==main?{frame}:{})};
}

// ------------------------------------------------------------------------------------------------ marks
// A mark is a place on one picture: {x, y} in that picture's pixels. toPage gives the point in the page's own pixels.
const okMark=(m,pic)=>!!m&&Number.isFinite(m.x)&&Number.isFinite(m.y)&&m.x>=0&&m.y>=0&&m.x<pic.w&&m.y<pic.h;
const toPage=(m,pic,view)=>({x:m.x*view.width/pic.w,y:m.y*view.height/pic.h});
// The part of the picture that has to look the same: the element's own box when Chrome knows one of ordinary size, else a box around the mark.
function aroundMark(m,what,pic,view){
  const kx=pic.w/view.width,ky=pic.h/view.height,b=what&&what.box;
  if(b&&['text','password','control','words'].includes(what.kind)&&b.w>=4&&b.h>=4&&b.w*b.h<view.width*view.height*0.25){
    const w=Math.min(b.w,420),h=Math.min(b.h,120),cx=Math.min(Math.max(m.x/kx,b.x+w/2),b.x+b.w-w/2),cy=Math.min(Math.max(m.y/ky,b.y+h/2),b.y+b.h-h/2);
    return {x:(cx-w/2-6)*kx,y:(cy-h/2-6)*ky,w:(w+12)*kx,h:(h+12)*ky};
  }
  return {x:m.x-110*kx,y:m.y-26*ky,w:220*kx,h:52*ky};
}
const MOVED=0.08;     // more than 8% of the cells around a mark: it is not the place that was seen
// Every mark against its picture, all of them before anything is done. Returns {ok, points:[{page point, what}]} or the first that moved.
// A place that looks different is looked at again a few times first: the ring around a box fades in when the window gets the focus, a menu
// slides. What counts is what the page comes to rest at.
async function checkMarks(page,shot,marks){
  for(let n=0;;n++){const c=await checkOnce(page,shot,marks);if(c.ok||c.why!=='page_changed'||n>=4)return c;await sleep(350);}
}
async function checkOnce(page,shot,marks){
  const now=await picture(page,{jpeg:false}),sig=openSig(shot),cur=openSig(now.sig),points=[];
  if(!sig)return {ok:false,why:'no_picture'};
  if(sig.w!==now.w||sig.h!==now.h)return {ok:false,why:'page_changed',mark:0,share:1,now,was:[sig.w,sig.h]};
  for(const [i,m] of marks.entries()){
    if(!okMark(m,now))return {ok:false,why:'outside_the_picture',mark:i};
    const p=toPage(m,now,now.view),what=await under(page,p.x,p.y),share=place(sig,cur,aroundMark(m,what,now,now.view));
    if(share>MOVED)return {ok:false,why:'page_changed',mark:i,share,now,was:[sig.w,sig.h]};
    points.push({...p,what});
  }
  return {ok:true,points,now};
}
// Just before a later mark of the same action: typing in one box may have moved the others. The element Chrome had there must be there still;
// for a drawn place, a small patch at the mark itself must look as it did.
// The same shapes in other colours: a button that was pale until the boxes were filled. Every colour of the old place has to have become ONE
// new colour, and colours that were different have to have stayed different (a place left empty turns everything into the background).
function recoloured(a,b,box){
  const A=openSig(a),B=openSig(b);if(!A||!B||A.w!==B.w||A.h!==B.h)return false;
  const c0=Math.max(0,Math.floor(box.x/CELL)),c1=Math.min(A.cols-1,Math.floor((box.x+box.w-1)/CELL)),r0=Math.max(0,Math.floor(box.y/CELL)),r1=Math.min(A.rows-1,Math.floor((box.y+box.h-1)/CELL));
  const at=(S,r,c)=>{const i=(r*S.cols+c)*3;return [S.cells[i],S.cells[i+1],S.cells[i+2]];},near=(p,q)=>Math.abs(p[0]-q[0])<=COLOUR&&Math.abs(p[1]-q[1])<=COLOUR&&Math.abs(p[2]-q[2])<=COLOUR,groups=[];let n=0;
  for(let r=r0;r<=r1;r++)for(let c=c0;c<=c1;c++){n++;const o=at(A,r,c),w=at(B,r,c),g=groups.find(g=>near(g.old,o));if(g)g.now.push(w);else groups.push({old:o,now:[w]});}
  const big=groups.filter(g=>g.now.length>=Math.max(3,n*0.08));if(big.length<2)return false;
  const mid=g=>[0,1,2].map(k=>g.now.map(x=>x[k]).sort((x,y)=>x-y)[g.now.length>>1]);let same=0,all=0;
  for(const g of big){g.mid=mid(g);all+=g.now.length;same+=g.now.filter(w=>near(w,g.mid)).length;}
  return same/all>=0.85&&big.every((g,i)=>big.every((h,j)=>i===j||!near(g.mid,h.mid)));
}
// The element that was at an approved place, when the page has moved it since (a line of help came in above it): where it is now. The same
// element of the same page, not one that looks like it, and nothing may lie over it. null when it is gone, hidden or cannot be asked for.
async function whereNow(page,point){
  const w=point.what;if(!w||!w.node||!['text','password','control'].includes(w.kind))return null;
  let target=page,dx=0,dy=0;
  if(w.frame){const f=page.frames().find(f=>{try{return f!==page.mainFrame()&&new URL(f.url()).origin===w.frame;}catch{return false;}}),b=f&&await (await f.frameElement().catch(()=>null))?.boundingBox().catch(()=>null);if(b){target=f;dx=b.x;dy=b.y;}}
  let s;try{s=await page.context().newCDPSession(target);}catch{return null;}
  try{
    await s.send('DOM.getDocument',{depth:0});
    const {quads}=await s.send('DOM.getContentQuads',{backendNodeId:w.node}),q=quads&&quads[0];if(!q)return null;
    const p={x:(q[0]+q[4])/2+dx,y:(q[1]+q[5])/2+dy},v=await page.evaluate(()=>[innerWidth,innerHeight]);
    if(p.x<1||p.y<1||p.x>v[0]-1||p.y>v[1]-1)return null;
    const u=await under(page,p.x,p.y);return u.node===w.node&&u.kind===w.kind?{...p,what:u}:null;
  }catch{return null;}finally{await s.detach().catch(()=>{});}
}
const plainWords=t=>String(t||'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
// what the model called a place and what Chrome says is there: the same words, or one inside the other
const sameWords=(a,b)=>{a=plainWords(a);b=plainWords(b);return a.length>1&&b.length>1&&(a===b||(Math.min(a.length,b.length)>=3&&(` ${a} `.includes(` ${b} `)||` ${b} `.includes(` ${a} `))));};
async function stillThere(page,point,mark,first){
  const w=await under(page,point.x,point.y);
  // a button no click reached until the boxes were filled stands there for Chrome only now (before, what lay behind it did)
  if(mark.role==='press'&&w.kind==='control'&&!w.disabled&&sameWords(w.label,mark.label))return true;
  if(point.what.kind!=='drawn'&&point.what.kind!=='nothing')return w.node===point.what.node||(w.kind===point.what.kind&&w.label===point.what.label&&w.name===point.what.name&&w.tag===point.what.tag);
  const now=await picture(page,{jpeg:false}),kx=now.w/now.view.width,box={x:mark.x-70*kx,y:mark.y-22*kx,w:140*kx,h:44*kx};
  if(place(first.sig,now.sig,box)<=0.2)return true;
  // on a drawn page only its colours can say that a button woke up
  return mark.role==='press'&&!(w.kind==='control'&&!w.disabled)&&recoloured(first.sig,now.sig,{x:mark.x-120*kx,y:mark.y-34*kx,w:240*kx,h:68*kx});
}

// ------------------------------------------------------------------------------------------------ the mouse and the keyboard
// Right-click: Chrome's own menu would open where the page has none of its own, and stand on the owner's screen. A listener that runs
// after the page's sees whether the page took the click (own menu) and otherwise stops Chrome's menu.
const MENU_ON=()=>{const K=Symbol.for('owner.menu');if(window[K])return;const s={own:null};s.f=e=>{s.own=e.defaultPrevented;e.preventDefault();};addEventListener('contextmenu',s.f);window[K]=s;};
const MENU_OFF=()=>{const K=Symbol.for('owner.menu'),s=window[K];if(!s)return null;removeEventListener('contextmenu',s.f);delete window[K];return s.own;};
const HOLD_MAX=5000;
async function press(page,p,{how='',ms=0}={}){
  if(how==='right'){
    const frames=page.frames();for(const f of frames)await f.evaluate(MENU_ON).catch(()=>{});
    await page.mouse.click(p.x,p.y,{button:'right'});await sleep(120);
    let own=null;for(const f of frames){const r=await f.evaluate(MENU_OFF).catch(()=>null);if(r!==null)own=own||r;}
    return {menu:own===null||own===true?'page':'none'};      // null: the page stopped the event itself, so it has a menu of its own
  }
  if(how==='double'){await page.mouse.click(p.x,p.y,{clickCount:2,delay:20});return {};}
  if(how==='hold'){await page.mouse.click(p.x,p.y,{delay:Math.max(300,Math.min(HOLD_MAX,Number(ms)||1000))});return {};}
  await page.mouse.click(p.x,p.y);return {};
}
async function hover(page,p){await page.mouse.move(p.x-3,p.y-3);await page.mouse.move(p.x,p.y);}
async function drag(page,a,b,steps=12){
  await page.mouse.move(a.x,a.y);await page.mouse.down();
  try{for(let i=1;i<=steps;i++){await page.mouse.move(a.x+(b.x-a.x)*i/steps,a.y+(b.y-a.y)*i/steps);await sleep(16);}await page.mouse.move(b.x,b.y);await sleep(60);}
  finally{await page.mouse.up();}
}
const KEY_MAX=1000;
// Key by key; a long text, or one with line breaks, goes in as one insertion (a line break as a key would send many forms).
async function type(page,text,{delay=15}={}){
  if(text.length>KEY_MAX||text.includes('\n'))await page.keyboard.insertText(text);else await page.keyboard.type(text,{delay});
}
// Click a box, give the page a moment to put the caret there (some set it a tick later: the first letter was lost), then type.
async function typeAt(page,p,text,o={}){await press(page,p);await sleep(o.wait||150);if(o.clear)await clear(page);await type(page,text,o);await sleep(80);}
async function clear(page){await page.keyboard.press('ControlOrMeta+A');await page.keyboard.press('Backspace');}

module.exports={choose,checkOnce,whereNow,recoloured,sameWords,SIDE,CELL,MOVED,HOLD_MAX,SECRET_BOXES,decodePng,encodePng,drawMarks,signature,openSig,place,capture,picture,under,DESCRIBE,okMark,toPage,aroundMark,checkMarks,stillThere,press,hover,drag,type,typeAt,clear,sleep};
