'use strict';
// Made-up sign-in pages for the point-and-approve tests (0.60.0, Dec 31 2026). No real site, no real login.
// Every page has the same look: a user ID box, a password box and a button at the same places, in a 1000 x 700 window.
// They differ ONLY in how they are built. A page says "SIGNED IN <user>" in its title when the right user ID and password arrive.
const http = require('node:http');

const USER = 'owner@example.test', PW = 'Marker-PW-7f3a!';
// centres, in page pixels
const AT = {user: [300, 200], pw: [300, 280], go: [300, 360], org: [300, 440]};
const BOX = 'position:absolute;width:320px;height:40px;box-sizing:border-box;font:16px sans-serif;';
const at = (k, extra = '') => `style="${BOX}left:${AT[k][0] - 160}px;top:${AT[k][1] - 20}px;${extra}"`;
const HEAD = '<!doctype html><meta charset="utf-8"><title>Sign in</title><body style="margin:0;font:16px sans-serif;background:#fff">' +
  '<div style="position:absolute;left:140px;top:110px;font:bold 24px sans-serif">Log In</div>' +
  `<div style="position:absolute;left:140px;top:${AT.user[1] - 40}px;font:12px sans-serif">Email / User ID</div>` +
  `<div style="position:absolute;left:140px;top:${AT.pw[1] - 40}px;font:12px sans-serif">Password</div>`;
const CHECK = `const check=(u,p)=>{const ok=u===${JSON.stringify(USER)}&&p===${JSON.stringify(PW)};const t=ok?'SIGNED IN '+u:'WRONG '+u.length+' '+p.length;try{top.postMessage({t},'*')}catch(e){}document.title=t;if(ok)document.body.insertAdjacentHTML('beforeend','<h1 id="welcome" style="position:fixed;inset:0;margin:0;padding:40px;background:#e8f5e9;pointer-events:none">Welcome back</h1>');return ok;};`;
const FORM = `<input id="u" autocomplete="username" ${at('user')}><input id="p" type="password" ${at('pw')}>` +
  `<button id="b" ${at('go', 'background:#1a3e8c;color:#fff;border:0;border-radius:20px')}>Log In</button>`;

const PAGES = {
  // 1. ordinary boxes
  plain: () => HEAD + FORM + `<script>${CHECK}b.onclick=()=>check(u.value,p.value)</script>`,

  // 2. the boxes live inside a CLOSED shadow root: page scripts and most tools cannot list them
  shadow: () => HEAD + `<x-login></x-login><script>${CHECK}
customElements.define('x-login',class extends HTMLElement{constructor(){super();const r=this.attachShadow({mode:'closed'});
r.innerHTML=${JSON.stringify(FORM)};r.getElementById('b').onclick=()=>check(r.getElementById('u').value,r.getElementById('p').value);}});</script>`,

  // 3. the form is inside a frame served by another website (another origin)
  frame: (q, other) => '<!doctype html><meta charset="utf-8"><title>Sign in</title><body style="margin:0">' +
    `<iframe src="${other}/inner" style="position:absolute;left:0;top:0;width:1000px;height:700px;border:0"></iframe>` +
    `<script>addEventListener('message',e=>{if(e.data&&e.data.t)document.title=e.data.t})</script>`,
  inner: () => HEAD + FORM + `<script>${CHECK}b.onclick=()=>check(u.value,p.value)</script>`,

  // 4. everything is DRAWN on a canvas: the page has no box and no button at all. Clicks choose a box; keys are read from the window.
  canvas: () => '<!doctype html><meta charset="utf-8"><title>Sign in</title><body style="margin:0"><canvas id="c" width="1000" height="700"></canvas><script>' + CHECK + `
const g=c.getContext('2d'),A=${JSON.stringify(AT)};let f=null,v={user:'',pw:''};
const inb=(k,x,y)=>Math.abs(x-A[k][0])<=160&&Math.abs(y-A[k][1])<=20;
const draw=()=>{g.fillStyle='#fff';g.fillRect(0,0,1000,700);g.fillStyle='#000';g.font='bold 24px sans-serif';g.fillText('Log In',140,130);
 g.font='12px sans-serif';g.fillText('Email / User ID',140,A.user[1]-28);g.fillText('Password',140,A.pw[1]-28);
 for(const k of ['user','pw']){g.strokeStyle=f===k?'#1a3e8c':'#888';g.lineWidth=f===k?2:1;g.strokeRect(A[k][0]-160,A[k][1]-20,320,40);
  g.font='16px sans-serif';g.fillText(k==='pw'?'\\u2022'.repeat(v.pw.length):v.user,A[k][0]-150,A[k][1]+6);}
 g.fillStyle='#1a3e8c';g.fillRect(A.go[0]-160,A.go[1]-20,320,40);g.fillStyle='#fff';g.font='16px sans-serif';g.fillText('Log In',A.go[0]-22,A.go[1]+6);};
c.addEventListener('mousedown',e=>{const x=e.offsetX,y=e.offsetY;f=inb('user',x,y)?'user':inb('pw',x,y)?'pw':null;if(inb('go',x,y))check(v.user,v.pw);draw();});
addEventListener('keydown',e=>{if(!f)return;if(e.key==='Backspace')v[f]=v[f].slice(0,-1);else if(e.key.length===1)v[f]+=e.key;e.preventDefault();draw();});draw();</script>`,

  // 5. drawn on a canvas, with ONE invisible text area that takes every key (how several app frameworks build a web page)
  canvasinput: () => '<!doctype html><meta charset="utf-8"><title>Sign in</title><body style="margin:0"><canvas id="c" width="1000" height="700"></canvas>' +
    '<textarea id="t" style="position:fixed;left:-5000px;top:0;opacity:0;width:1px;height:1px" aria-hidden="true"></textarea><script>' + CHECK + `
const g=c.getContext('2d'),A=${JSON.stringify(AT)};let f=null,v={user:'',pw:''};
const inb=(k,x,y)=>Math.abs(x-A[k][0])<=160&&Math.abs(y-A[k][1])<=20;
const draw=()=>{g.fillStyle='#fff';g.fillRect(0,0,1000,700);g.fillStyle='#000';g.font='bold 24px sans-serif';g.fillText('Log In',140,130);
 g.font='12px sans-serif';g.fillText('Email / User ID',140,A.user[1]-28);g.fillText('Password',140,A.pw[1]-28);
 for(const k of ['user','pw']){g.strokeStyle=f===k?'#1a3e8c':'#888';g.lineWidth=f===k?2:1;g.strokeRect(A[k][0]-160,A[k][1]-20,320,40);
  g.font='16px sans-serif';g.fillText(k==='pw'?'\\u2022'.repeat(v.pw.length):v.user,A[k][0]-150,A[k][1]+6);}
 g.fillStyle='#1a3e8c';g.fillRect(A.go[0]-160,A.go[1]-20,320,40);g.fillStyle='#fff';g.font='16px sans-serif';g.fillText('Log In',A.go[0]-22,A.go[1]+6);};
c.addEventListener('mousedown',e=>{const x=e.offsetX,y=e.offsetY;f=inb('user',x,y)?'user':inb('pw',x,y)?'pw':null;if(inb('go',x,y))check(v.user,v.pw);
 if(f){t.value=v[f];setTimeout(()=>t.focus(),0);}draw();});
t.addEventListener('input',()=>{if(f){v[f]=t.value;draw();}});draw();</script>`,

  // 6. the user ID first; the password is asked on a second screen. The first screen also holds a password box nobody can see.
  twostep: () => '<!doctype html><meta charset="utf-8"><title>Sign in</title><body style="margin:0;font:16px sans-serif;background:#fff">' +
    '<div style="position:absolute;left:140px;top:110px;font:bold 24px sans-serif">Log In</div>' +
    `<div id="ul" style="position:absolute;left:140px;top:${AT.user[1] - 40}px;font:12px sans-serif">Email / User ID</div>` +
    `<div id="pl" style="position:absolute;left:140px;top:${AT.pw[1] - 40}px;font:12px sans-serif;display:none">Password</div>` +
    `<input id="u" autocomplete="username" ${at('user')}><input id="p" type="password" tabindex="-1" ${at('pw', 'opacity:0;pointer-events:none')}>` +
    `<button id="b" ${at('go', 'background:#1a3e8c;color:#fff;border:0;border-radius:20px')}>Continue</button><script>${CHECK}
let step=1,uu='';b.onclick=()=>{if(step===1){uu=u.value;step=2;setTimeout(()=>{u.style.display='none';ul.textContent='Welcome back';
 pl.style.display='';p.style.opacity=1;p.style.pointerEvents='auto';p.tabIndex=0;b.textContent='Log In';document.title='Password';},400);}else check(uu,p.value);}</script>`,

  // 7. the form MOVES 0.8 s after the page opened (a notice appears above it): what was approved is no longer where it was
  moves: () => HEAD + `<div id="w" style="position:absolute;left:0;top:0">${FORM}</div><script>${CHECK}
const B=()=>document.getElementById('b');B().onclick=()=>check(u.value,p.value);
setTimeout(()=>{const n=document.createElement('div');n.textContent='Notice: we updated our terms.';n.style='position:absolute;left:0;top:0;width:1000px;height:90px;background:#fde68a';
 document.body.appendChild(n);w.style.top='90px';},800);</script>`,

  // the gestures (spikes S1 to S5 of the hands plan)
  gestures: () => `<!doctype html><meta charset=utf-8><title>g</title><body style="margin:0;font:14px sans-serif;height:1600px"><style>
#menu{position:absolute;left:20px;top:20px;width:120px;height:30px;background:#ddd}#sub{display:none;position:absolute;left:0;top:30px;width:160px;height:40px;background:#fc9}#menu:hover #sub{display:block}
.it{position:absolute;width:80px;height:30px;background:#9cf}#track{position:absolute;left:20px;top:300px;width:300px;height:10px;background:#ccc}#h{position:absolute;left:0;top:-5px;width:20px;height:20px;background:#36c}
#list div{height:30px;width:200px;border:1px solid #999}</style>
<div id=menu aria-haspopup=menu>Menu<div id=sub><button id=inner>Inner</button></div></div>
<div class=it id=d1 draggable=true style="left:20px;top:150px">Drag</div><div class=it id=t1 style="left:300px;top:150px;width:150px;height:80px;background:#cfc">Drop</div>
<div id=track><div id=h role=slider tabindex=0 aria-label="Price" aria-valuemin=0 aria-valuemax=100 aria-valuenow=0></div></div>
<input type=range id=rg aria-label="Distance" min=0 max=50 value=0 style="position:absolute;left:20px;top:340px;width:300px">
<div id=list style="position:absolute;left:500px;top:20px"><div>one</div><div>two</div><div>three</div></div>
<div id=rc style="position:absolute;left:500px;top:200px;width:120px;height:40px;background:#eee">has menu</div><div id=nm style="position:absolute;left:660px;top:200px;width:120px;height:40px;background:#eee">no menu</div>
<button id=dbl style="position:absolute;left:20px;top:400px;width:90px;height:30px">Open row</button><button id=hold style="position:absolute;left:20px;top:450px;width:90px;height:30px">Hold</button>
<button id=pick style="position:absolute;left:600px;top:300px">Choose file</button><input id=f type=file style="display:none">
<script>window.L=[];const log=x=>L.push(x);inner.onclick=()=>log('inner');dbl.onclick=()=>log('click');dbl.ondblclick=()=>log('double');
d1.ondragstart=e=>e.dataTransfer.setData('text','x');t1.ondragover=e=>e.preventDefault();t1.ondrop=e=>{e.preventDefault();log('drop:'+e.dataTransfer.getData('text'))};
let on=false;const at=v=>{v=Math.max(0,Math.min(300,v));h.style.left=v-10+'px';h.setAttribute('aria-valuenow',Math.round(v/3))};
h.onpointerdown=e=>{on=true;h.setPointerCapture(e.pointerId)};h.onpointermove=e=>{if(on)at(e.clientX-20)};h.onpointerup=()=>{on=false;log('slide:'+h.getAttribute('aria-valuenow'))};
let g=null;list.onmousedown=e=>{g=e.target;e.preventDefault()};document.addEventListener('mousemove',e=>{if(!g)return;const o=document.elementFromPoint(e.clientX,e.clientY);if(o&&o!==g&&o.parentNode===list){const a=[...list.children];list.insertBefore(g,a.indexOf(o)>a.indexOf(g)?o.nextSibling:o)}});document.addEventListener('mouseup',()=>{if(g){log('sort:'+[...list.children].map(x=>x.textContent));g=null}});
rc.oncontextmenu=e=>{e.preventDefault();log('own menu')};
let t0;hold.onpointerdown=()=>{t0=performance.now()};hold.onpointerup=()=>log('held:'+Math.round((performance.now()-t0)/100)/10);pick.onclick=()=>f.click();f.onchange=()=>log('file:'+f.files[0].name);</script>`,

  // what sites do to keep programs out of their boxes: "read only" until clicked, words laid over the box, a button that wakes up late, one more list
  guarded: () => HEAD + `<input id="u" readonly onfocus="this.removeAttribute('readonly')" ${at('user')}><input id="p" type="password" ${at('pw')}>` +
    `<div id="pl" onclick="p.focus();this.style.display='none'" ${at('pw', 'padding:10px;color:#666')}>Enter your password</div>` +
    `<select id="o" ${at('org')}><option value="">Choose your school</option><option>North College</option><option>South College</option></select>` +
    `<button id="b" disabled ${at('go', 'border:0;border-radius:20px')}>Log In</button><script>${CHECK}
document.addEventListener('input',()=>{b.disabled=!(u.value&&p.value&&o.value);b.style.background=b.disabled?'#ddd':'#1a3e8c'});b.onclick=()=>{if(o.value==='South College')check(u.value,p.value)}</script>`,

  // after the password, a box for a code (246810)
  code: () => HEAD + `<div id="w">${FORM}</div><script>${CHECK}b.onclick=()=>{if(!check(u.value,p.value))return;document.title='CODE';welcome.remove();
w.innerHTML='<p style="position:absolute;left:140px;top:440px">Enter the code we sent to your phone.</p><input id="c" ${at('user')}><button id="v" ${at('go')}>Verify</button>';
v.onclick=()=>{document.title=c.value==='246810'?'SIGNED IN WITH CODE':'BAD CODE '+c.value}}</script>`,

  // the site refuses the password and says so; the user ID stands in the page's own words
  wrong: () => HEAD + FORM + `<p id="m" style="position:absolute;left:140px;top:400px;color:red"></p><script>b.onclick=()=>{m.textContent='We could not sign in '+u.value+'. The password is not right.';document.title='REFUSED'}</script>`,

  // a front page: the form comes after one press; a notice about cookies lies over it, and a button of another company stands beside it
  front: () => `<!doctype html><meta charset="utf-8"><title>Home</title><body style="margin:0;font:16px sans-serif"><h1>Shop</h1>
<a id="in" href="/plain" style="position:absolute;left:700px;top:20px;width:100px;height:30px;display:block">Sign in</a><button id="g" style="position:absolute;left:500px;top:200px;width:220px;height:40px">Continue with Google</button>
<button id="bu" style="position:absolute;left:500px;top:260px;width:220px;height:40px">Buy now</button><button id="ck" style="position:absolute;left:500px;top:500px;width:220px;height:40px" onclick="this.remove()">Reject optional cookies</button>`,

  // a page that is nothing but a human check, and a short form whose small print reads like one
  robot: () => '<!doctype html><meta charset="utf-8"><title>Robot or human?</title><body style="margin:0;font:16px sans-serif"><h1>Robot or human?</h1><p>Activate and hold the button to confirm that you are human.</p><div id="px-captcha" style="width:300px;height:60px;border:1px solid #333"></div>',
  smallprint: () => HEAD + FORM.replace(' autocomplete="username"', '').replace('type="password"', 'type="text" style2=""').replace(/<input id="p"[^>]*>/, '') +
    `<p style="position:absolute;left:140px;top:440px;font-size:11px">We may ask you to verify that you are human.</p><script>${CHECK}b.onclick=()=>{document.title='NEXT'}</script>`,

  // the button is pale and takes no click until the boxes are filled (an account page, Dec 31); here Chrome sees nothing at its place before that
  wakes: () => HEAD + FORM.replace('border:0;border-radius:20px', 'border:0;border-radius:20px;opacity:.35;pointer-events:none') + `<script>${CHECK}
document.addEventListener('input',()=>{if(u.value&&p.value){b.style.opacity=1;b.style.pointerEvents='auto'}});b.onclick=()=>check(u.value,p.value)</script>`,
  // typing the user ID brings in a line of help, and everything below it moves down
  pushes: () => HEAD + `<div id="h" style="display:none;height:34px;position:absolute;left:140px;top:224px">That looks like an e-mail address.</div>` + FORM + `<script>${CHECK}
u.addEventListener('input',()=>{if(h.style.display==='none'){h.style.display='block';for(const e of [p,b])e.style.top=(parseInt(e.style.top)+34)+'px'}});b.onclick=()=>check(u.value,p.value)</script>`,
  // the second screen shows the user ID again, filled, above the password
  again: () => HEAD + FORM + `<script>${CHECK}p.style.display='none';b.onclick=()=>{if(p.style.display==='none'){p.style.display='';return}check(u.value,p.value)}</script>`,
  // Sign in opens a new tab; the other link opens one of another website; the third leaves for a page that sends the reader on twice
  tabs: (q, other) => `<!doctype html><meta charset="utf-8"><title>Tabs</title><body style="margin:0;font:16px sans-serif">
<a href="/plain" target="_blank" style="position:absolute;left:700px;top:20px;width:100px;height:40px;display:block">Sign in</a>
<a href="${other}/inner" target="_blank" style="position:absolute;left:500px;top:20px;width:100px;height:40px;display:block">Log in partner</a>
<a href="/hop1" style="position:absolute;left:300px;top:20px;width:100px;height:40px;display:block">Member log in</a>`,
  hop1: () => `<!doctype html><title>1</title><h1>Please wait</h1><script>setTimeout(()=>location.href='/hop2',900)</script>`,
  hop2: () => `<!doctype html><title>2</title><h1>One moment</h1><script>setTimeout(()=>location.href='/plain',700)</script>`,
  // Log in keeps the page busy for a while, and only then leads on
  busy: () => `<!doctype html><meta charset="utf-8"><title>Busy</title><body style="margin:0;font:16px sans-serif"><button style="position:absolute;left:700px;top:20px;width:100px;height:40px" onclick="setTimeout(()=>{const t=Date.now();while(Date.now()-t<9000);location.href='/plain'},50)">Log in</button>`,
  // the password box comes up under the user ID, below the edge of the window
  below: () => HEAD.replace(/<div style="position:absolute;left:140px;top:240px[^>]*>Password<\/div>/, '') + `<div style="height:1700px"></div><input id="u" autocomplete="username" ${at('user')}>
<div id="w" hidden><div style="position:absolute;left:140px;top:860px;font:12px sans-serif">Password</div><input id="p" type="password" style="${BOX}left:140px;top:880px"><button id="b" style="${BOX}left:140px;top:940px">Log In</button></div><script>${CHECK}
u.addEventListener('keydown',e=>{if(e.key==='Enter')w.hidden=false});b.onclick=()=>check(u.value,p.value)</script>`,
  // the ring around the box fades in again each time the window gets the focus (an account page, Dec 31): every step of the vault brings it anew
  fades: () => HEAD + '<style>#u{border:5px solid #ccc;box-shadow:0 0 0 8px #eee;transition:all .7s linear}#u:focus{border-color:#06f;box-shadow:0 0 0 8px #06f}</style>' + FORM + `<script>${CHECK}u.focus();b.onclick=()=>check(u.value,p.value)</script>`,
  // a notice comes in a moment after the page was pictured: Sign in stays where it is, the page behind it does not
  notice: () => `<!doctype html><meta charset="utf-8"><title>Front</title><body style="margin:0;font:16px sans-serif"><a id="si" href="/plain" style="position:absolute;left:700px;top:20px;width:100px;height:40px;line-height:40px;display:block">Sign in</a><p style="position:absolute;top:300px">Welcome</p>`,

  // a company's front page (an insurer, Dec 31): Log In opens a small panel, a list says which product, Continue leads to that product's form
  insurer: () => `<!doctype html><meta charset="utf-8"><title>Insurer</title><body style="margin:0;font:16px sans-serif"><h1>Coverage that grows</h1><button id="lg" style="position:absolute;left:800px;top:20px;width:120px;height:40px" onclick="pn.hidden=false">Log In</button>
<button style="position:absolute;left:140px;top:560px;width:200px;height:40px" onclick="document.title='QUOTE'">Get a quote</button>
<div id="pn" hidden style="position:absolute;left:620px;top:80px;width:320px;height:200px;background:#049;color:#fff">Access your policy<select id="pr" style="position:absolute;left:20px;top:40px;width:280px;height:40px"><option>Auto</option><option>Homeowners and renters</option><option>Umbrella</option></select>
<button id="go" style="position:absolute;left:20px;top:110px;width:120px;height:40px" onclick="location.href='/product?p='+encodeURIComponent(pr.value)">Continue</button></div>`,
  product: q => HEAD + `<p style="position:absolute;left:140px;top:60px">${decodeURIComponent(String(q).split('p=')[1] || '')}</p>` + FORM + `<script>${CHECK}b.onclick=()=>check(u.value,p.value)</script>`,
  // a list the page draws itself
  drawnlist: () => `<!doctype html><meta charset="utf-8"><title>List</title><body style="margin:0;font:16px sans-serif"><div id="c" role="combobox" tabindex="0" style="position:absolute;left:140px;top:180px;width:320px;height:40px;border:1px solid #333" onclick="m.hidden=false">Choose an account type</div>
<div id="m" hidden role="listbox" style="position:absolute;left:140px;top:222px;width:320px"><div role="option" style="height:40px" onclick="c.textContent='Personal';document.title='PERSONAL';m.hidden=true">Personal</div><div role="option" style="height:40px">Business</div></div>`,

  // 8. the place marked for the password holds an ordinary text box, which shows what is typed
  cleartext: () => HEAD + `<input id="u" autocomplete="username" ${at('user')}><input id="p" type="text" placeholder="Search" ${at('pw')}>` +
    `<button id="b" ${at('go', 'background:#1a3e8c;color:#fff;border:0;border-radius:20px')}>Log In</button><script>${CHECK}b.onclick=()=>check(u.value,p.value)</script>`,
};

function serve(port, other, host = '127.0.0.1') {
  return new Promise(res => {
    const s = http.createServer((req, rsp) => {
      const name = new URL(req.url, 'http://x').pathname.slice(1) || 'insurer';
      if (!PAGES[name]) { rsp.writeHead(404); return rsp.end('no'); }
      rsp.writeHead(200, {'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store'});
      rsp.end(PAGES[name](req.url, other()));
    }).listen(port, host, () => res(s));
  });
}

module.exports = {USER, PW, AT, PAGES, serve};
