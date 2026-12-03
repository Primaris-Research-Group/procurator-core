const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run}=require('./runner.cjs');
// Nov 4: the owner taps a field in the live view on their phone; the server types what the owner entered on the sign-in page.
test('owner_keys types into the focused field, supports Tab and clear, and returns no text',async t=>{
 const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
 const page=await browser.newPage();
 await page.setContent('<form><label>User ID <input id="u"></label><label>Password <input id="p" type="password"></label></form>');
 const keys=input=>run({connectUrl:'unused',operation:'owner_keys',...input},()=>{},async()=>({contexts:()=>browser.contexts(),close:async()=>{}}));
 await page.focus('#u');
 let r=await keys({text:'owner.p'});assert.deepEqual(r,{ok:true});
 r=await keys({key:'Tab'});assert.deepEqual(r,{ok:true});
 await keys({text:'s3cr3t!'});
 assert.equal(await page.inputValue('#u'),'owner.p');assert.equal(await page.inputValue('#p'),'s3cr3t!');
 await keys({clear:true});assert.equal(await page.inputValue('#p'),'');
 r=await keys({key:'F12'});assert.equal(r.ok,false);
});

const signIn=(browser,input)=>run({connectUrl:'unused',...input},()=>{},async()=>({contexts:()=>browser.contexts(),close:async()=>{}}));
async function fresh(t,html){const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
 const page=await browser.newPage();await page.setContent(html);return {browser,page};}

test('owner_login fills user ID and password on one page and submits; nothing is returned',async t=>{
 const {browser,page}=await fresh(t,`<a href="#">Help</a><input placeholder="Search"><form id="f"><label>User ID <input id="u" name="userId"></label><label>Password <input id="p" type="password"></label><button>Log In</button></form>
  <script>document.getElementById('f').addEventListener('submit',e=>{e.preventDefault();window.sent=[document.getElementById('u').value,document.getElementById('p').value];});</script>`);
 const r=await signIn(browser,{operation:'owner_login',username:'owner.p',password:'s3cr3t!'});
 assert.deepEqual(r,{ok:true,submitted:true,steps:'one_page'});
 assert.deepEqual(await page.evaluate(()=>window.sent),['owner.p','s3cr3t!']);
 assert.equal(await page.evaluate(()=>document.querySelectorAll('[data-procurator-login]').length),0);
 assert.equal(await page.inputValue('input[placeholder=Search]'),'');
});
test('owner_login handles two-step sign-in (user ID, Next, then password)',async t=>{
 const {browser,page}=await fresh(t,`<form id="a"><input id="e" type="email" autocomplete="username"><button>Next</button></form><div id="b"></div>
  <script>document.getElementById('a').addEventListener('submit',e=>{e.preventDefault();window.user=document.getElementById('e').value;
   setTimeout(()=>{document.getElementById('a').remove();document.getElementById('b').innerHTML='<form id=c><input id=p type=password><button>Sign in</button></form>';
    document.getElementById('c').addEventListener('submit',ev=>{ev.preventDefault();window.pw=document.getElementById('p').value;});},700);});</script>`);
 const r=await signIn(browser,{operation:'owner_login',username:'a@b.com',password:'pw-123'});
 assert.deepEqual(r,{ok:true,submitted:true,steps:'two_step'});
 assert.equal(await page.evaluate(()=>window.user),'a@b.com');assert.equal(await page.evaluate(()=>window.pw),'pw-123');
});
test('owner_code finds the verification box and submits; no form reports a reason',async t=>{
 const {browser,page}=await fresh(t,`<form id="f"><label>Enter the 6-digit verification code <input id="c" inputmode="numeric"></label><label><input type="checkbox"> Remember this device</label><button>Verify</button></form>
  <script>document.getElementById('f').addEventListener('submit',e=>{e.preventDefault();window.code=document.getElementById('c').value;});</script>`);
 assert.deepEqual(await signIn(browser,{operation:'owner_code',code:'482913'}),{ok:true,submitted:true});
 assert.equal(await page.evaluate(()=>window.code),'482913');
 await page.setContent('<p>Welcome back</p>');
 assert.deepEqual(await signIn(browser,{operation:'owner_login',username:'x',password:'y'}),{ok:false,reason:'no_login_form'});
 assert.deepEqual(await signIn(browser,{operation:'owner_code',code:'1'}),{ok:false,reason:'no_code_box'});
});

// Nov 5: phones get a picture of the private browser; taps and scrolls are relayed (no embedded live view).
test('owner picture, tap and scroll work on the page the owner sees and return no page text',async t=>{
 const {browser,page}=await fresh(t,`<div style="height:3000px"><button id="b" style="position:absolute;left:0;top:0;width:200px;height:100px" onclick="window.hit=(window.hit||0)+1">Log in</button></div>`);
 await page.setViewportSize({width:800,height:600});
 const shot=await signIn(browser,{operation:'owner_shot'});
 assert.equal(shot.ok,true);assert.ok(Buffer.from(shot.image_b64,'base64').subarray(0,2).equals(Buffer.from([0xff,0xd8])));
 assert.deepEqual(Object.keys(shot).sort(),['host','image_b64','ok']);
 assert.deepEqual(await signIn(browser,{operation:'owner_tap',x:0.1,y:0.08}),{ok:true});assert.equal(await page.evaluate(()=>window.hit),1);
 assert.equal((await signIn(browser,{operation:'owner_tap',x:5,y:0})).ok,false);
 assert.deepEqual(await signIn(browser,{operation:'owner_scroll',direction:'down'}),{ok:true});
 assert.ok(await page.evaluate(()=>window.scrollY)>100);
});

// 0.34.4 (Nov 11, ChatGPT sign-in): the sign-in card. The driver says what the page asks for and the owner's steps answer
// with the next state, so the phone page can speak in words instead of showing a shrunken picture.
test('owner_state names the step: choose, user ID, password, code, signed in; structure only',async t=>{
 const {browser,page}=await fresh(t,`<nav><a href="#">Pricing</a><button>Log in</button><button>Continue with Google</button><button>Delete account</button></nav><p>Welcome. Sign in faster with a passkey next time.</p>`);
 let r=await signIn(browser,{operation:'owner_state'});
 assert.equal(r.ok,true);assert.equal(r.state.step,'choose');assert.deepEqual(r.state.options,['Log in','Continue with Google']);
 assert.equal(r.state.passkey,true);                                   // no box offered and the page speaks of passkeys
 assert.deepEqual(Object.keys(r.state).sort(),['challenge','error','host','options','passkey','provider','refused','step']);
 await page.setContent(`<form><label>Email address <input type="email"></label><button>Continue</button></form><p>Or use a passkey.</p>`);
 r=await signIn(browser,{operation:'owner_state'});assert.equal(r.state.step,'username');assert.equal(r.state.passkey,false);
 await page.setContent(`<div role="alert">Wrong password. Try again.</div><form><input type="password"><button>Sign in</button></form>`);
 r=await signIn(browser,{operation:'owner_state'});assert.equal(r.state.step,'password');assert.equal(r.state.error,'Wrong password. Try again.');
 await page.setContent(`<p>Enter the code</p><div>${'<input maxlength="1" inputmode="numeric">'.repeat(6)}</div><button>Resend code</button>`);
 r=await signIn(browser,{operation:'owner_state'});assert.equal(r.state.step,'code');assert.deepEqual(r.state.options,['Resend code']);
 await page.setContent(`<p>Check your phone. Tap Yes on the notification we sent.</p>`);
 r=await signIn(browser,{operation:'owner_state'});assert.equal(r.state.step,'approve');
 await page.setContent(`<h1>Couldn't sign you in</h1><p>This browser or app may not be secure.</p><a href="#">Try again</a>`);
 r=await signIn(browser,{operation:'owner_state'});assert.equal(r.state.refused,true);
 await page.setContent(`<header><button>Sign out</button></header><main>Your claims</main><input type="search" placeholder="Search">`);
 r=await signIn(browser,{operation:'owner_state'});assert.equal(r.state.step,'signed_in');
 await page.setContent(`<main>Some page with nothing to sign in to</main>`);
 r=await signIn(browser,{operation:'owner_state'});assert.equal(r.state.step,'unknown');
});
test('owner_choose presses only a sign-in button by its exact label and reports the next step',async t=>{
 const {browser,page}=await fresh(t,`<button id="l">Log in</button><button onclick="window.deleted=true">Delete account</button><div id="x"></div>
  <script>document.getElementById('l').addEventListener('click',()=>{window.pressed=(window.pressed||0)+1;document.getElementById('l').remove();
   document.getElementById('x').innerHTML='<form><input type="email" autocomplete="username"><button>Continue</button></form>';});</script>`);
 const r=await signIn(browser,{operation:'owner_choose',label:'Log in',with_state:true});
 assert.equal(r.ok,true);assert.equal(r.state.step,'username');assert.equal(await page.evaluate(()=>window.pressed),1);
 assert.deepEqual(await signIn(browser,{operation:'owner_choose',label:'Delete account'}),{ok:false,reason:'not_a_choice',state:(await signIn(browser,{operation:'owner_state'})).state});
 assert.equal((await signIn(browser,{operation:'owner_choose',label:'Log in'})).reason,'choice_gone');
 assert.equal(await page.evaluate(()=>window.deleted),undefined);
});
test('owner_login sends the email alone on an email-first site, then the password, with the state after each',async t=>{
 const {browser,page}=await fresh(t,`<form id="a"><input id="e" type="email" autocomplete="username"><button>Next</button></form><div id="b"></div>
  <script>document.getElementById('a').addEventListener('submit',e=>{e.preventDefault();window.user=document.getElementById('e').value;
   setTimeout(()=>{document.getElementById('a').remove();document.getElementById('b').innerHTML='<form id=c><input id=p type=password><button>Sign in</button></form>';
    document.getElementById('c').addEventListener('submit',ev=>{ev.preventDefault();window.pw=document.getElementById('p').value;document.getElementById('b').innerHTML='<label>Verification code <input autocomplete="one-time-code"></label>';});},400);});</script>`);
 let r=await signIn(browser,{operation:'owner_login',username:'a@b.com',password:'',with_state:true});
 assert.equal(r.ok,true);assert.equal(r.steps,'username_only');assert.equal(r.state.step,'password');assert.equal(await page.evaluate(()=>window.user),'a@b.com');
 r=await signIn(browser,{operation:'owner_login',username:'',password:'',with_state:true});assert.equal(r.reason,'password_needed');assert.equal(r.state.step,'password');
 r=await signIn(browser,{operation:'owner_login',username:'a@b.com',password:'pw-123',with_state:true});
 assert.equal(r.ok,true);assert.equal(r.state.step,'code');assert.equal(await page.evaluate(()=>window.pw),'pw-123');
 assert.ok(!JSON.stringify(r).includes('pw-123')&&!JSON.stringify(r).includes('a@b.com'));        // nothing typed comes back
});
test('owner_code types a one-box-per-digit code; sign-in boxes inside a web component are found',async t=>{
 const {browser,page}=await fresh(t,`<div id="c">${'<input maxlength="1" inputmode="numeric">'.repeat(6)}</div>
  <script>const b=[...document.querySelectorAll('#c input')];b.forEach((e,i)=>e.addEventListener('input',()=>{if(e.value&&b[i+1])b[i+1].focus();window.code=b.map(x=>x.value).join('');}));</script>`);
 const r=await signIn(browser,{operation:'owner_code',code:'482913'});
 assert.equal(r.ok,true);assert.equal(await page.evaluate(()=>window.code),'482913');
 await page.setContent(`<login-box></login-box><script>customElements.define('login-box',class extends HTMLElement{connectedCallback(){const r=this.attachShadow({mode:'open'});
  r.innerHTML='<form><input name="userId" aria-label="User ID"><input type="password"><button>Log in</button></form>';
  r.querySelector('form').addEventListener('submit',e=>{e.preventDefault();window.sent=[...r.querySelectorAll('input')].map(i=>i.value);});}});</script>`);
 assert.equal((await signIn(browser,{operation:'owner_state'})).state.step,'password');
 assert.equal((await signIn(browser,{operation:'owner_login',username:'owner.p',password:'s3cr3t!'})).ok,true);
 assert.deepEqual(await page.evaluate(()=>window.sent),['owner.p','s3cr3t!']);
});
test('a phone asks for the picture at phone width; the next ordinary step puts the browser back',async t=>{
 const {browser,page}=await fresh(t,`<p>Hello</p>`);
 await page.setViewportSize({width:1280,height:800});
 await signIn(browser,{operation:'owner_shot',viewport:'mobile'});
 assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight]),[412,915]);
 await signIn(browser,{operation:'owner_state',viewport:'mobile'});
 assert.equal(await page.evaluate(()=>innerWidth),412);
 await signIn(browser,{operation:'owner_shot'});
 assert.equal(await page.evaluate(()=>innerWidth),1280);
});

// 0.53.3 (Nov 30, pet insurance): the second step of a vault sign-in is taken by the assistant with the owner (signin_vault.step).
// What the driver must do for it, on a real page: choose a way, press the site's own Submit, type the code into the code box
// (which a read shows as "[manual entry only]", never its value), press Verify. A password box is still never typed into.
const {snapshot:snapOf,digest:digestOf}=require('./runner.cjs');
const SECOND=`<h1>Please verify your identity</h1><p>Send code via:</p>
 <form id="choose" onsubmit="event.preventDefault();window.sent=new FormData(this).get('via');document.getElementById('choose').hidden=true;document.getElementById('code').hidden=false;">
  <label><input type="radio" name="via" value="text" checked> Text (XXX-XXX-0142)</label>
  <label><input type="radio" name="via" value="email"> Email (j.......e@example.com)</label>
  <button type="submit">Submit</button></form>
 <form id="code" hidden onsubmit="event.preventDefault();window.verified=document.getElementById('otp').value;document.body.insertAdjacentHTML('beforeend','<h2>My account</h2><a href=#>Log out</a>');">
  <label>Verification code <input id="otp" name="VerificationCode" autocomplete="one-time-code" inputmode="numeric" maxlength="6"></label>
  <label>Password <input id="pw" type="password" name="pw"></label>
  <button type="submit">Verify</button></form>`;
test('0.53.3 second step on a real page: choose, Submit, type the code into the code box, Verify; a password box stays manual',async t=>{
 const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
 const page=await browser.newPage();await page.setContent(SECOND);
 const neutral={class:'neutral',reasons:['second step of a sign-in the owner approved']};
 const act=async(steps)=>{const before=await snapOf(page);const ready=steps(before);
  return run({connectUrl:'unused',practice:true,operation:'act',expected:digestOf(before),steps:ready},()=>{},async()=>({contexts:()=>browser.contexts(),close:async()=>{}}));};
 const by=(snap,label)=>snap.controls.find(c=>c.label===label)||assert.fail('no control "'+label+'" in '+JSON.stringify(snap.controls.map(c=>c.label)));
 let r=await act(s=>[{kind:'click',control:by(s,'Email (j.......e@example.com)'),target_class:neutral}]);
 assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
 r=await act(s=>[{kind:'click',control:by(s,'Submit'),target_class:neutral}]);
 assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
 assert.equal(await page.evaluate(()=>window.sent),'email');
 const code=r.snapshot.controls.find(c=>c.name==='VerificationCode');
 assert.equal(code.value,'[manual entry only]');                       // the read never carries what is in a code box
 r=await act(s=>[{kind:'fill',control:by(s,'Verification code'),value:'482913'}]);
 assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
 assert.equal(await page.inputValue('#otp'),'482913');
 assert.ok(!JSON.stringify(r).includes('482913'),'the code is not echoed in the result');
 r=await act(s=>[{kind:'fill',control:by(s,'Password'),value:'nope'}]);
 assert.equal(r.ok,false);assert.equal(await page.inputValue('#pw'),'');   // the driver's own rule, whatever the server sent
 r=await act(s=>[{kind:'click',control:by(s,'Verify'),target_class:neutral}]);
 assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
 assert.equal(await page.evaluate(()=>window.verified),'482913');
});
