/* Private, fixed CDP driver. Never exposed as a model tool or shell command. */
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH || '/app/node_modules/playwright-core');
const crypto=require('node:crypto');
const canonical=x=>Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
// Display-only fields (change markers, saved-login notices) never invalidate an approval.
const VOLATILE=['new_refs','site_login_status','site_login_guidance','scrolled','text_more','visible_text','text_find','panels','overlays','driver','dialog_open','light_read','pending','chrome_box','cookie_banner','chrome_ask'];   // 0.45.8: light_read; 0.48.0: pending; 0.50.0: chrome_box
// 0.37.0: what covers a control changes as the page moves; it is shown to the model and never part of an approval.
const CONTROL_VOLATILE=['covered_by','options_count'];   // options_count: how many choices an open list shows right now
const DRIVER_VERSION='0.53.1';   // 0.53.1 (web 0.60.1, Jan 1): a tick is pressed on its box, never on a link in its words, and read back (CHOICE_SPOT, pressChoice). 0.53.0 (web 0.60.0, Dec 31): the picture, marks on it and the gestures (PROTO_HANDS, HANDS). Earlier: 0.52.0 (web 0.59.24, Dec 30): the wide read (PROTO_WIDE): every control of a long page goes to the server, the classic 120 first. Earlier:   // 0.51.1 (web 0.59.23, Dec 30): a button with no words says its picture and its row, bare icons pressed by script are listed, an approved press never lands on another row, the site's question about an approved removal is answered OK. Earlier:   // 0.51.0 (web 0.59.15, Dec 27): a downloaded file, or a PDF open in a tab, is handed to the server for the owner's library (download_to, save_file); Chrome's own permission boxes are reported and answered (see watchAsks). Earlier:   // 0.50.0 (web 0.59.14, Dec 27): Chrome's own account box ("Continue as NAME") is read and pressed (see chromeBox), an amount in a site's box no longer answers it Cancel. Earlier:   // 0.49.0 (web 0.59.6, Dec 25): what a page handles with a script is listed too (scripted), a text the model asks for gets a ref (text_target), the point probe reads the element's own text and gives its size. Earlier:   // 0.48.1 (web 0.59.2, Dec 23): the Outlook reader reads Spanish pages, says whose mailbox it is, refuses another one than expected, and keeps to a second account's own folders. 0.48.0 (web 0.59.0, Dec 22): the speed sprint, S1 to S5 (a control past the first 120 on a long page is pressed; a click on a control the page had just drawn again; shorter fixed waits; a same-site tab settled in 0.3 s). 0.47.1 (web 0.57.3, Dec 11): a downloaded file is read (PDF or text) and kept in Downloads. 0.47.0 (web 0.57.3, Dec 11): the site's own "Are you sure?" boxes (JavaScript dialogs) are answered by rule and reported
// The broker says which reading features it understands (proto). Everything added since 0.36.0 is sent only when asked
// for, so a newer driver on a home machine keeps working with an older server, and the other way round.
const PROTO_EXTRAS=37;
// 0.46.2 (web 0.56.6): a server that asks with proto 38 also gets, for a box that holds more than 500 characters, the text's
// length and fingerprint (value_len, value_sha256), so a long entry can be reviewed and checked without its full text travelling
// in every page read. An older server (proto 37) gets the read exactly as before.
const PROTO_LONG_VALUES=38;
// 0.48.0 (web 0.59.0, speed S3): a server that asks with proto 39 also gets pending (requests of the page's own that were still
// out when the page was read). It is never part of the exact-page check (VOLATILE), and an older server never sees it.
const PROTO_PENDING=39;
// 0.50.0: a server that asks with proto 40 is told when Chrome's own account box stands over the page (chrome_box) and whether the
// page has a Google sign-in button (google_button). Never part of the exact-page check (VOLATILE); an older server never sees it.
// 0.52.0 (web 0.59.24, Dec 30): a server that asks with proto 42 gets a WIDE read: after the classic list (120 at most, chosen and
// ordered exactly as before; `listed` says how many they are) every other control of the page, in the same order of importance, up to
// WIDE_MAX in all. The server then knows what a button would send on a long page, finds any control by its ref, and decides how
// many the assistant is shown. In the exact-page check the classic list counts whole, and of the others only the fields (a box,
// a list, a tick: what a press can send). Links and buttons far down a long page come and go; they are not what was approved.
const PROTO_WIDE=42,WIDE_MAX=400;
// 0.53.0 (web 0.60.0): the server asks with proto 43 for what came with the hands: the picture (see), what is at a mark (under), a picture
// with the marks drawn in for the owner's card (marked), and steps at a mark or with a gesture (press, hover, drag, slide, typed). An older
// driver IGNORES a field it does not know, so a right-click would arrive there as a plain click: the server never sends one below 43.
const PROTO_HANDS=43;
const PROTO_BOX=40,PROTO_ASK=41;   // 41 (0.51.0): also when a permission box of Chrome's stands over the page (chrome_ask)
const LONG_FILL=1000;   // a longer entry is never typed key by key (see fillReviewedField)
// 0.46.3 (web 0.57.0, Dec 9, practice quiz: the picture of a question was read from a screenshot of the whole page, where it was
// a few hundred pixels wide, and the owner was asked to approve a click to enlarge it). A look in figure mode (figure:true) now
// returns the picture itself: the largest picture on the page at its own size (see figureShot), with no boxes over it. Nothing
// is clicked, scrolled or requested from the website: the browser hands over what it already holds. A page with no picture gets
// the screenshot it always got. The point probe also says when an unlabelled element is only a picture.
const FIGURE_MIN=96,FIGURE_SIDE_MAX=7900,FIGURE_BYTES=4_400_000;
const stable=x=>{
  if(!x||typeof x!=='object'||Array.isArray(x))return x;
  const o=Object.fromEntries(Object.entries(x).filter(([k])=>!VOLATILE.includes(k)));
  // 0.52.0: of a wide read, the classic list and the other FIELDS (see PROTO_WIDE); the same rule as the server's digest()
  if(Array.isArray(o.controls)&&Number.isInteger(o.listed)&&o.listed<o.controls.length)o.controls=o.controls.filter((c,i)=>i<o.listed||(c&&typeof c==='object'&&/^(input|textarea|select)$/.test(c.tag||'')));
  if(Array.isArray(o.controls)&&o.controls.some(c=>c&&typeof c==='object'&&CONTROL_VOLATILE.some(k=>k in c)))
    o.controls=o.controls.map(c=>c&&typeof c==='object'?Object.fromEntries(Object.entries(c).filter(([k])=>!CONTROL_VOLATILE.includes(k))):c);
  return o;
};
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(canonical(stable(x)))).digest('hex');
// Same page = same website and path (query strings and fragments change while a site works); used for routine steps.
const pageKey=u=>{try{const x=new URL(String(u||''));return crypto.createHash('sha256').update(x.origin.toLowerCase()+x.pathname.replace(/\/+$/,'')).digest('hex');}catch{return '';}};
// 0.45.0: the keys a key step may press. No letters or shortcuts: typing goes through fill, which the broker checks.
// 0.45.1: the addresses a single sign-on launch passes through before it reaches the app (Okta, Azure AD, Ping, SAML, OAuth)
const SSO_HOP=/\/(?:home|app|apps)\/[^/?#]+\/[^/?#]+|\/sso(?:\/|\b)|saml|\/oauth2?\/|\/authorize\b|relaystate|\/launch(?:\/|\b)|\/redirect(?:\/|\b)|\/idp\/|\/login\/callback/i;
const KEYS=new Set(['Enter','Escape','Tab','Shift+Tab','ArrowDown','ArrowUp','ArrowLeft','ArrowRight','PageDown','PageUp','Home','End']);
const CONTROL_QUERY='input,textarea,select,button,summary,a[href],[role="button"],[role="option"],[role="radio"],[role="checkbox"],[role="combobox"],[tabindex],[aria-haspopup],[contenteditable=""],[contenteditable="true"],[contenteditable="plaintext-only"],[role="textbox"],[role="searchbox"]';   // 0.45.0: editable regions and ARIA text boxes too
// 0.38.5 (Nov 18, pet insurance claim form): a choice the page draws itself — role="radio" on a div, with no <input>
// anywhere — is a choice too. The click path used to handle only a real input hidden behind its label; anything else
// threw, and the agent fell back to page-vision, which spent the task's whole look budget on a form it could operate.
const CHOICE_ROLE=/^(?:radio|checkbox|menuitemradio|menuitemcheckbox|switch|option)$/;
const RADIO_ROLE=/^(?:radio|menuitemradio)$/;
const PRACTICE='<!doctype html><html><head><title>The owner browser practice</title></head><body><h1>Practice appointment form</h1><p>This is a private practice form. No real reservation, appointment, application, or payment is made.</p><form id="practice"><label>Name <input name="name" required></label><label>Preferred time <select name="time"><option value="morning">Morning</option><option value="afternoon">Afternoon</option></select></label><button type="submit">Submit practice form</button></form><p id="confirmation" role="status"></p><script>document.getElementById("practice").addEventListener("submit",e=>{e.preventDefault();const d=new FormData(e.target);document.getElementById("confirmation").textContent="PRACTICE CONFIRMED: "+d.get("name")+" / "+d.get("time");});</script></body></html>';
// Choose a dropdown value the way the site expects. Native selects (also hidden ones behind a
// styled button) are set through the element and fire input/change; custom comboboxes are opened
// and the exact visible option is clicked; closed web components get keyboard type-ahead.
// Every path verifies the committed value; otherwise "Choice did not register".
// Mark the login boxes in one frame: the first visible password box and the username box before it
// (same form, else page), or for two-step sign-ins the visible username/email box alone.
async function markLogin(frame){
  return frame.evaluate(()=>{
    const vis=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&!e.disabled&&!e.readOnly;
    // 0.34.4: sign-in boxes inside open shadow roots count too (web-component login forms).
    const deep=(root,sel,out=[],d=0)=>{if(d>6)return out;out.push(...root.querySelectorAll(sel));for(const e of root.querySelectorAll('*'))if(e.shadowRoot)deep(e.shadowRoot,sel,out,d+1);return out;};
    for(const e of deep(document,'[data-procurator-login]'))e.removeAttribute('data-procurator-login');
    const all=deep(document,'input').filter(vis);
    const pass=all.find(e=>e.type==='password');
    const userish=e=>['text','email','tel',''].includes(e.type)&&(/username|email/.test(e.autocomplete||'')||/user|email|login|account|member|id\b/i.test([e.name,e.id,e.placeholder,e.getAttribute('aria-label'),...[...(e.labels||[])].map(l=>l.textContent)].join(' '))||e.type==='email');
    let user=null;
    if(pass){
      const scope=pass.form?all.filter(e=>e.form===pass.form):all;
      const before=scope.filter(e=>e!==pass&&['text','email','tel',''].includes(e.type)&&(e.compareDocumentPosition(pass)&Node.DOCUMENT_POSITION_FOLLOWING));
      user=before.reverse().find(userish)||before[0]||null;
    } else user=all.find(userish)||null;
    if(pass)pass.setAttribute('data-procurator-login','pass');
    if(user)user.setAttribute('data-procurator-login','user');
    return {pass:!!pass,user:!!user};
  }).catch(()=>({pass:false,user:false}));
}
async function findLoginFrame(page){
  for(const frame of page.frames()){const m=await markLogin(frame);if(m.pass||m.user)return {frame,...m};}
  return null;
}
async function fillSecret(loc,value){
  await loc.fill(value,{timeout:6000}).catch(()=>{});
  const len=await loc.evaluate(e=>e.value.length).catch(()=>-1);
  if(len===value.length)return true;
  await loc.click({timeout:6000}).catch(()=>{});await loc.fill('',{timeout:3000}).catch(()=>{});
  await loc.pressSequentially(value,{delay:20,timeout:15000}).catch(()=>{});
  return (await loc.evaluate(e=>e.value.length).catch(()=>-1))===value.length;
}
async function ownerPage(context){
  const pages=context.pages();let page=pages.find(p=>p.url()!=='about:blank')||pages[0];
  for(const p of pages){if(await p.evaluate(()=>document.hasFocus()).catch(()=>false))page=p;}
  return page;
}
async function ownerView(context,input){
  const page=await ownerPage(context);if(!page)return {ok:false,reason:'no_page'};
  const size=await page.evaluate(()=>[window.innerWidth,window.innerHeight]).catch(()=>null);
  const [w,h]=Array.isArray(size)&&size[0]>0&&size[1]>0?size:[1280,720];
  if(input.operation==='owner_tap'){
    const x=Number(input.x),y=Number(input.y);
    if(!(x>=0&&x<=1&&y>=0&&y<=1))return {ok:false,reason:'bad_point'};
    await page.bringToFront().catch(()=>{});
    await page.mouse.click(Math.round(x*w),Math.round(y*h));
    await page.waitForTimeout(400);
    return {ok:true};
  }
  if(input.operation==='owner_scroll'){
    await page.mouse.move(Math.round(w/2),Math.round(h/2));
    await page.mouse.wheel(0,(input.direction==='up'?-1:1)*Math.round(h*0.7));
    await page.waitForTimeout(350);
    return {ok:true};
  }
  const shot=await page.screenshot({type:'jpeg',quality:55,fullPage:false,timeout:12000});
  let host='';try{host=new URL(page.url()).hostname.slice(0,120);}catch{}
  return {ok:true,image_b64:shot.toString('base64'),host};
}
// 0.34.4 sign-in card: what the page is asking for right now, in structure only, for the owner's own sign-in page (never
// returned to the assistant). Button labels and the site's own error line are page text shown to the owner alone.
const CHOICE=/^(?:log ?in|sign ?in|(?:continue|sign in|log in) with [\w .]{2,24}|continue with email|use (?:a |your |my )?password(?: instead)?|enter (?:your )?password(?: instead)?|try another way|more options|other (?:sign-?in )?options|use another account|(?:send|text|email|call)(?: me)?(?: a| the)? (?:code|link|verification code)[\w ]{0,24}|resend(?: the)? code|not now|skip(?: for now)?|maybe later|yes|yes, it.?s me|continue|next|verify|submit|stay signed in|(?:trust|remember) this (?:device|browser)|don.?t ask again(?: on this (?:device|browser))?)$/i;
const PROVIDERS=[[/(?:^|\.)accounts\.google\.com$/,'Google'],[/(?:^|\.)(?:appleid|idmsa)\.apple\.com$/,'Apple'],[/(?:^|\.)login\.(?:microsoftonline|live)\.com$/,'Microsoft'],[/(?:^|\.)facebook\.com$/,'Facebook']];
async function ownerState(context){
  const page=await ownerPage(context);if(!page)return {ok:false,reason:'no_page'};
  let host='';try{host=new URL(page.url()).hostname.toLowerCase().slice(0,120);}catch{}
  const st={step:'unknown',host,provider:(PROVIDERS.find(([re])=>re.test(host))||[])[1]||'',passkey:false,challenge:false,refused:false,error:'',options:[]};
  let pass=false,user=false,code=false,approve=false,signedIn=false;
  for(const frame of page.frames().slice(0,12)){
    const f=await frame.evaluate(src=>{
      const CHOICE=new RegExp(src,'i');
      const vis=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
      const deep=(root,sel,out=[],d=0)=>{if(d>6)return out;out.push(...root.querySelectorAll(sel));for(const e of root.querySelectorAll('*'))if(e.shadowRoot)deep(e.shadowRoot,sel,out,d+1);return out;};
      const inputs=deep(document,'input').filter(e=>vis(e)&&!e.disabled&&!e.readOnly&&!['hidden','checkbox','radio','submit','button','search','file','image','reset'].includes(e.type));
      const words=e=>[e.name,e.id,e.placeholder,e.getAttribute('aria-label'),...[...(e.labels||[])].map(l=>l.textContent)].join(' ');
      const pass=inputs.some(e=>e.type==='password');
      const cells=inputs.filter(e=>e.maxLength===1&&e.type!=='password');
      const code=inputs.some(e=>e.autocomplete==='one-time-code')||cells.length>=4||(!pass&&inputs.some(e=>/\b(?:code|otp|passcode|verification|pin)\b/i.test(words(e))&&!/zip|postal|promo|coupon|country|area/i.test(words(e))));
      const user=inputs.some(e=>e.type!=='password'&&e.maxLength!==1&&(e.type==='email'||/username|email/.test(e.autocomplete||'')||/user|email|login|account|member|\bid\b|phone/i.test(words(e))));
      const label=e=>(e.getAttribute('aria-label')||e.innerText||e.value||'').replace(/\s+/g,' ').trim();
      const controls=deep(document,'button,a[href],[role="button"],[role="link"],input[type="submit"],input[type="button"]').filter(vis);
      const options=[];for(const e of controls){const l=label(e);if(l.length<=60&&CHOICE.test(l)&&!options.includes(l))options.push(l);if(options.length>=10)break;}
      const signedIn=controls.some(e=>/^(?:log ?out|sign ?out)$/i.test(label(e)));
      let error='';
      for(const e of deep(document,'[role="alert"],[aria-live="assertive"],[class*="error" i],[class*="invalid" i],[id*="error" i]')){
        if(!vis(e))continue;const t=(e.innerText||'').replace(/\s+/g,' ').trim();
        if(t.length>=4&&t.length<=200){error=t.slice(0,160);break;}
      }
      const text=((document.body&&document.body.innerText)||'').slice(0,8000).toLowerCase();
      return {pass,user,code,options,signedIn,error,
        passkey:/passkey|security key|touch id|face id|windows hello|use your (?:fingerprint|face|screen lock)/.test(text),
        approve:/check your (?:phone|email|inbox|device)|approve (?:the |this )?(?:sign[- ]?in|request|notification|login)|tap yes|sent (?:a |you a )?(?:notification|prompt|sign[- ]?in link|magic link)|waiting for (?:you|approval|your approval)|open the [\w ]{1,30} app/.test(text),
        refused:/this browser or app may not be secure|couldn.t sign you in|unable to sign you in from this (?:browser|device)/.test(text),
        challenge:/verify (?:that )?you(?:.re| are) (?:a )?human|i.?m not a robot|are you a robot|unusual traffic|press (?:and|&) hold/.test(text)||
          deep(document,'iframe').some(i=>{const r=i.getBoundingClientRect();return vis(i)&&r.width>=200&&r.height>=60&&/recaptcha|hcaptcha|challenges\.cloudflare|arkoselabs|funcaptcha/i.test(i.src||'')&&!/size=invisible/.test(i.src||'');})};
    },CHOICE.source).catch(()=>null);
    if(!f)continue;
    pass=pass||f.pass;user=user||f.user;code=code||f.code;approve=approve||f.approve;signedIn=signedIn||f.signedIn;
    st.passkey=st.passkey||f.passkey;st.challenge=st.challenge||f.challenge;st.refused=st.refused||f.refused;
    if(!st.error&&f.error)st.error=f.error;
    for(const l of f.options)if(!st.options.includes(l)&&st.options.length<8)st.options.push(l);
  }
  const entry=st.options.some(l=>/log ?in|sign ?in|with |password|another|code|link/i.test(l));
  st.step=code?'code':pass?'password':user?'username':approve?'approve':entry?'choose':signedIn?'signed_in':'unknown';
  // Many sign-in pages merely mention passkeys next to a password box: it only matters when no box is offered.
  st.passkey=st.passkey&&!pass&&!user&&!code&&st.step!=='signed_in';
  return {ok:true,state:st};
}
// After an owner step, wait for the page to move on (or settle) before describing it again.
async function settledState(context,before){
  const sig=r=>r&&r.ok?[r.state.step,r.state.host,r.state.error,r.state.options.join('|')].join('\n'):'';
  const was=sig(before),until=Date.now()+7000;
  let last=null,now=null;
  await new Promise(r=>setTimeout(r,900));
  while(Date.now()<until){
    now=await ownerState(context);
    if(sig(now)!==was&&last!==null&&sig(now)===sig(last))break;
    last=now;await new Promise(r=>setTimeout(r,600));
  }
  return now||before||{ok:false,reason:'no_page'};
}
// Press one of the page's own sign-in buttons ("Log in", "Continue with Google", "Use password instead"), by its exact label.
async function ownerChoose(context,input){
  const page=await ownerPage(context);if(!page)return {ok:false,reason:'no_page'};
  const want=String(input.label||'').replace(/\s+/g,' ').trim();
  if(!want||want.length>60||!CHOICE.test(want))return {ok:false,reason:'not_a_choice'};
  for(const frame of page.frames().slice(0,12)){
    const found=await frame.evaluate(want=>{
      const vis=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
      const deep=(root,sel,out=[],d=0)=>{if(d>6)return out;out.push(...root.querySelectorAll(sel));for(const e of root.querySelectorAll('*'))if(e.shadowRoot)deep(e.shadowRoot,sel,out,d+1);return out;};
      for(const e of deep(document,'[data-procurator-choice]'))e.removeAttribute('data-procurator-choice');
      const label=e=>(e.getAttribute('aria-label')||e.innerText||e.value||'').replace(/\s+/g,' ').trim();
      const hit=deep(document,'button,a[href],[role="button"],[role="link"],input[type="submit"],input[type="button"]').filter(vis).find(e=>label(e)===want);
      if(hit)hit.setAttribute('data-procurator-choice','1');return !!hit;
    },want).catch(()=>false);
    if(!found)continue;
    const b=frame.locator('[data-procurator-choice="1"]').first();
    await page.bringToFront().catch(()=>{});
    try{await b.click({timeout:6000});}catch{try{await b.focus({timeout:3000});await b.press('Enter',{timeout:3000});}catch{await b.dispatchEvent('click').catch(()=>{});}}
    await frame.evaluate(()=>{for(const e of document.querySelectorAll('[data-procurator-choice]'))e.removeAttribute('data-procurator-choice');}).catch(()=>{});
    return {ok:true,pressed:true};
  }
  return {ok:false,reason:'choice_gone'};
}
async function ownerSignIn(context,input){
  const pages=context.pages();let page=pages.find(p=>p.url()!=='about:blank')||pages[0];
  for(const p of pages){if(await p.evaluate(()=>document.hasFocus()).catch(()=>false))page=p;}
  if(input.operation==='owner_code'){
    const code=String(input.code||'');
    for(const frame of page.frames()){
      const found=await frame.evaluate(()=>{
        for(const e of document.querySelectorAll('[data-procurator-login]'))e.removeAttribute('data-procurator-login');
        const vis=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&!e.disabled&&!e.readOnly;
        const all=[...document.querySelectorAll('input')].filter(vis).filter(e=>!['hidden','checkbox','radio','submit','button'].includes(e.type));
        const words=e=>[e.name,e.id,e.placeholder,e.getAttribute('aria-label'),...[...(e.labels||[])].map(l=>l.textContent)].join(' ');
        // 0.34.4: a row of one-character boxes (one per digit) is typed digit by digit; the site moves along by itself.
        const cells=all.filter(e=>e.maxLength===1&&e.type!=='password');
        const box=all.find(e=>e.autocomplete==='one-time-code')||(cells.length>=4?cells[0]:null)||all.find(e=>/code|otp|passcode|verif|token|\bpin\b/i.test(words(e)))||(all.includes(document.activeElement)?document.activeElement:null);
        if(box)box.setAttribute('data-procurator-login','code');return box?(box.maxLength===1&&cells.length>=4?'cells':'box'):'';
      }).catch(()=>'');
      if(!found)continue;
      const box=frame.locator('[data-procurator-login="code"]').first();
      if(found==='cells'){
        await box.click({timeout:6000}).catch(()=>{});
        await page.keyboard.type(code,{delay:60});
        await page.waitForTimeout(500);
        if(await box.isVisible().catch(()=>false))await page.keyboard.press('Enter').catch(()=>{});
      } else {
        if(!(await fillSecret(box,code)))return {ok:false,reason:'not_filled'};
        await box.press('Enter',{timeout:5000}).catch(()=>{});
      }
      await frame.evaluate(()=>{for(const e of document.querySelectorAll('[data-procurator-login]'))e.removeAttribute('data-procurator-login');}).catch(()=>{});
      return {ok:true,submitted:true};
    }
    return {ok:false,reason:'no_code_box'};
  }
  const username=String(input.username||''),password=String(input.password||'');
  let found=await findLoginFrame(page);
  if(!found)return {ok:false,reason:'no_login_form'};
  let steps='one_page';
  if(!found.pass){
    // Two-step sign-in: user ID first, then the password page.
    if(!username)return {ok:false,reason:'username_needed'};
    const u=found.frame.locator('[data-procurator-login="user"]').first();
    if(!(await fillSecret(u,username)))return {ok:false,reason:'not_filled'};
    await u.press('Enter',{timeout:5000}).catch(()=>{});
    if(!password){
      // 0.34.4: the owner sent only the user ID or email (the site asks for it first, or signs in by code or link).
      await found.frame.evaluate(()=>{for(const e of document.querySelectorAll('[data-procurator-login]'))e.removeAttribute('data-procurator-login');}).catch(()=>{});
      await page.waitForTimeout(800);
      return {ok:true,submitted:true,steps:'username_only'};
    }
    steps='two_step';found=null;
    for(let i=0;i<20&&!(found&&found.pass);i++){await page.waitForTimeout(500);found=await findLoginFrame(page);}
    if(!found||!found.pass)return {ok:false,reason:'password_box_not_shown',steps};
  } else if(username&&found.user){
    const u=found.frame.locator('[data-procurator-login="user"]').first();
    if(!(await fillSecret(u,username)))return {ok:false,reason:'not_filled'};
  }
  if(!password)return {ok:false,reason:'password_needed'};
  const pw=found.frame.locator('[data-procurator-login="pass"]').first();
  if(!(await fillSecret(pw,password)))return {ok:false,reason:'not_filled'};
  await pw.press('Enter',{timeout:5000}).catch(()=>{});
  await found.frame.evaluate(()=>{for(const e of document.querySelectorAll('[data-procurator-login]'))e.removeAttribute('data-procurator-login');}).catch(()=>{});
  await page.waitForTimeout(1500);
  return {ok:true,submitted:true,steps};
}
// Same origin, or for a saved site login any HTTPS host of its domain (www → services.leaveco.example).
// 0.45.5 (web 0.54.2, the owner's relaxed mode): the big sign-in services count as part of every browser's website, so a page the
// site sent there to sign in can be read, pressed and pictured (Dec 1: Outlook went to Microsoft's sign-in page and nothing worked).
const SIGNIN_HOST=/(?:^|\.)(?:login\.microsoftonline\.com|login\.microsoft\.com|login\.live\.com|account\.live\.com|login\.windows\.net|account\.microsoft\.com|mysignins\.microsoft\.com|okta\.com|oktapreview\.com|okta-emea\.com|auth0\.com|onelogin\.com|pingidentity\.com|pingone\.com|duosecurity\.com|duo\.com|accounts\.google\.com|appleid\.apple\.com|idmsa\.apple\.com)$/i;
// 0.45.6 (web 0.54.3, Dec 1, owner: "make the browser web address agnostic ... remove the limitations"): with the open browser
// (input.relaxed, on by default) every http(s) page is in scope: pictures, reading, clicks, typing and redirects work wherever the
// page went. siteScope keeps the old rule only to sort NEW TABS (a link of this site that opened elsewhere = an ad tab; a tab on
// another website = kept as a tab of its own), so an open browser still closes pop-unders and keeps real tabs.
const TAB_MAX=4;   // 0.45.6: one browser holds at most 4 tabs (owner, Dec 1)
function inScope(input,u){
  if(input&&input.relaxed===true){try{if(/^https?:$/.test(new URL(String(u).replace(/^blob:/,'')).protocol))return true;}catch{}}
  return siteScope(input,u);
}
function siteScope(input,u){
  try{const x=new URL(u);if(x.origin===input.origin)return true;
    if(input.relaxed===true&&x.protocol==='https:'&&(x.port===''||x.port==='443')&&SIGNIN_HOST.test(x.hostname))return true;
    const d=input.site_domain;
    return typeof d==='string'&&!!d&&x.protocol==='https:'&&(x.port===''||x.port==='443')&&(x.hostname===d||x.hostname.endsWith('.'+d));}catch{return false;}
}
const normText=x=>String(x??'').replace(/\s+/g,' ').trim().toLowerCase();
async function chooseOption(page,loc,live,value){
  if(live.tag==='select'){
    const opt=live.options.find(o=>o.value===value)||live.options.find(o=>normText(o.label)===normText(value));
    if(!opt)throw new Error('Choice did not register: no such option');
    // A server form may post the whole page back when the choice changes (ASP.NET AutoPostBack,
    // MyLeaveco Nov 4): wait for the reload, then check the select again by its id.
    const target=()=>live.id?page.locator('[id='+JSON.stringify(live.id)+']').first():loc;
    let t0=Date.now();
    const ok=async()=>{await quiet(page,t0);return (await target().inputValue().catch(()=>null))===opt.value;};
    if(!live.hidden_native){await loc.selectOption(opt.value,{timeout:6000}).catch(()=>{});if(await ok())return 'native';}
    t0=Date.now();await target().selectOption(opt.value,{force:true,timeout:6000}).catch(()=>{});
    t0=Date.now();if(!(await ok()))await target().evaluate((e,v)=>{Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(e,v);
      e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));},opt.value);
    if(!(await ok()))throw new Error('Choice did not register');
    return live.hidden_native?'hidden_native':'native_forced';
  }
  const want=normText(value);if(!want)throw new Error('Choice did not register: empty');
  // Closed web components hide their text from page scripts; the browser's accessibility tree
  // still reports the focused control's chosen value (e.g. combobox "Georgia").
  const axFocused=async()=>{try{const c=await page.context().newCDPSession(page);const t=await c.send('Accessibility.getFullAXTree');await c.detach().catch(()=>{});
    const f=t.nodes.filter(n=>(n.properties||[]).some(p=>p.name==='focused'&&p.value?.value)&&n.role?.value!=='RootWebArea').at(-1);
    return f?String(f.value?.value??''):'';}catch{return '';}};
  const shows=async()=>normText(await loc.evaluate(e=>[e.value??'',e.innerText||e.textContent||''].join(' | ')).catch(()=>'')).includes(want)||(live.custom_field&&normText(await axFocused())===want);
  const findOption=()=>page.evaluateHandle(want=>{
    const norm=x=>String(x??'').replace(/\s+/g,' ').trim().toLowerCase();
    const roots=[document];for(let i=0;i<roots.length;i++)for(const e of roots[i].querySelectorAll('*'))if(e.shadowRoot)roots.push(e.shadowRoot);
    const opts=roots.flatMap(r=>Array.from(r.querySelectorAll('[role="option"],mat-option,[role="menuitem"],[role="menuitemradio"]')))
      .filter(e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&!e.closest('[aria-hidden="true"]'));
    const exact=opts.filter(e=>norm(e.innerText||e.textContent)===want||norm(e.getAttribute('aria-label'))===want);
    if(exact.length===1)return exact[0];
    const starts=opts.filter(e=>norm(e.innerText||e.textContent).startsWith(want));
    return exact.length===0&&starts.length===1?starts[0]:null;
  },want);
  const typing=live.tag==='input'||live.tag==='textarea';
  await loc.click({timeout:6000});
  if(typing){await loc.fill('').catch(()=>{});await loc.pressSequentially(String(value),{delay:25});}
  await page.waitForTimeout(400);
  let option=(await findOption()).asElement();
  if(option){await option.click({timeout:6000});await page.waitForTimeout(300);if(await shows())return 'listbox';}
  // Closed component or keyboard-only widget: type-ahead on the focused control, then commit.
  if(!typing){await loc.focus().catch(()=>{});await page.keyboard.type(String(value),{delay:40});}
  await page.keyboard.press('Enter');await page.waitForTimeout(400);
  if(await shows())return 'keyboard';
  await page.keyboard.press('Escape').catch(()=>{});
  throw new Error('Choice did not register');
}
// One document's serializer (main page or an inlined frame). Runs inside the page.
const SERIALIZE=({query,projectScope,projectPreview,boxes,find,textOffset=0,extras=false,textLimit=12000,wholeText=false,longValues=false,scripted:listScripted=false,wide=0})=>{
    const visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&!e.closest('[aria-hidden="true"],[inert]');
    const preview=projectPreview?Array.from(document.querySelectorAll('[role="dialog"],dialog[open]')).filter(visible).at(-1):null;
    const main=projectScope?(preview||document.querySelector('main,[role="main"]')):null;
    const roots=projectScope?(main?[main]:[]):[document];
    for(let index=0;index<roots.length;index++)for(const e of roots[index].querySelectorAll('*'))if(e.shadowRoot)roots.push(e.shadowRoot);
    // 0.45.11 (web 0.56.1, fix list F23; ALDI's sign-in page, Dec 3): a label, a hint or a list is looked up by its id in the
    // control's OWN tree first, and that lookup can never stop the read. Pages built with Salesforce's Lightning runtime put a
    // shadow root of their own in place of the browser's, and its getElementById throws ('Disallowed method "getElementById" on
    // ShadowRoot.'): one label with a "for" took the whole read of the page down, so the page could not be opened at all
    // ("Browser opening is unconfirmed", 4 of 4). A shadow root is now asked with querySelector, which every kind of root
    // answers; whatever still throws counts as "not found".
    const byId=(from,id)=>{if(!id)return null;let root=null;try{root=from&&from.getRootNode?from.getRootNode():null;}catch{}
      if(root&&root!==document&&root.querySelector){try{const hit=root.querySelector('#'+CSS.escape(id));if(hit)return hit;}catch{}}
      try{return document.getElementById(id);}catch{return null;}};
    // 0.46.0 (the Salesforce kit, Dec 3): text through the browser's OWN shadow roots. innerText stops at a shadow root, so a page
    // whose content sits in native shadow DOM (Lightning web components outside Lightning Experience, components that opt in to
    // native shadow, any web-component site) was read with its controls and NO words at all. Found by the Salesforce battery,
    // which runs every page with both kinds of shadow. Where an element holds a native shadow root, its text is gathered by
    // walking what is rendered (the shadow tree, slots filled with what is assigned to them), leaving out what is not
    // displayed. Everywhere else innerText is used as before, so every other page reads exactly as it did.
    const nativeIn=new WeakSet();let anyNative=false;
    for(const r of roots)if(r!==document&&r.host&&r.synthetic!==true){anyNative=true;for(let n=r.host,d=0;n&&d<80;n=n.parentElement||(n.getRootNode&&n.getRootNode().host)||null,d++){if(nativeIn.has(n))break;nativeIn.add(n);}}
    const deepText=top=>{const out=[];
      const walk=(n,shown)=>{
        if(n.nodeType===3){if(shown&&n.nodeValue)out.push(n.nodeValue.replace(/\s+/g,' '));return;}
        if(n.nodeType!==1)return;const tag=n.localName;
        if(tag==='script'||tag==='style'||tag==='noscript'||tag==='template'||tag==='head'||tag==='svg')return;
        let cs=null;try{cs=getComputedStyle(n);}catch{}
        if(!cs||cs.display==='none')return;
        if(tag==='br'){out.push('\n');return;}
        const vis=cs.visibility!=='hidden',line=!/^(inline|contents|ruby)/.test(cs.display);
        if(line)out.push('\n');
        let kids;
        if(tag==='slot'){const given=n.assignedNodes({flatten:true});kids=given.length?given:Array.from(n.childNodes);}
        else kids=Array.from(n.shadowRoot&&n.shadowRoot.synthetic!==true?n.shadowRoot.childNodes:n.childNodes);
        for(const k of kids)walk(k,vis);
        if(line)out.push('\n');else if(tag==='td'||tag==='th')out.push('\t');
      };
      walk(top,true);
      return out.join('').replace(/[ \t]*\n[ \t\n]*/g,'\n').replace(/[ \t]{2,}/g,' ').trim();};
    const textOf=e=>!e?'':anyNative&&nativeIn.has(e)?deepText(e):(e.innerText||'');
    // 0.46.0: what a control points to for its name, its help or its list: by id (the attribute), and by element (the property
    // a component sets when the two sit in different shadow roots, where an id cannot reach: Lightning base components in
    // native shadow leave aria-describedby EMPTY and set ariaDescribedByElements).
    const refs=(e,attr,prop)=>{const out=[];for(const id of (e.getAttribute(attr)||'').split(/\s+/).filter(Boolean)){const t=byId(e,id);if(t&&!out.includes(t))out.push(t);}
      try{for(const t of (e[prop]||[]))if(t&&t.nodeType===1&&!out.includes(t))out.push(t);}catch{}return out;};

    // Live test, Nov 15 (Amazon, Kayak, Booking.com, hotels.com): a page was read as empty, or as one small pop-up, because
    // ANY element marked role=dialog counted as "the dialog in front" - including ones a site keeps in the page but does
    // not show (zero size, off screen, transparent) and small notices that block nothing. A dialog now narrows the read
    // only when it is really on screen AND really in the way (a modal: the page around it cannot be reached).
    const upDoc=n=>n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;
    const within=(a,b)=>{for(let n=b;n;n=upDoc(n))if(n===a)return true;return false;};
    const deepHit=(x,y)=>{let e=document.elementFromPoint(x,y);for(let d=0;e&&e.shadowRoot&&d<8;d++){const inner=e.shadowRoot.elementFromPoint(x,y);if(!inner||inner===e)break;e=inner;}return e;};
    const boxOf=d=>{
      let r=d.getBoundingClientRect();
      if(r.width>=20&&r.height>=20)return r;
      // A wrapper with no size of its own around a fixed-position panel.
      let best=null,area=0,n=0;
      for(const c of d.querySelectorAll('*')){if(++n>200)break;const b=c.getBoundingClientRect();if(b.width*b.height>area){area=b.width*b.height;best=b;}}
      return best||r;
    };
    const onScreen=d=>{
      const r=boxOf(d),l=Math.max(r.left,0),t=Math.max(r.top,0),rt=Math.min(r.right,innerWidth),b=Math.min(r.bottom,innerHeight);
      if(rt-l<20||b-t<20)return false;
      if(d.checkVisibility&&!d.checkVisibility({opacityProperty:true,visibilityProperty:true}))return false;
      for(const [fx,fy] of [[.5,.5],[.5,.2],[.5,.8],[.2,.5],[.8,.5],[.1,.1],[.9,.9]]){const h=deepHit(l+(rt-l)*fx,t+(b-t)*fy);if(h&&within(d,h))return true;}
      return false;
    };
    const isModal=d=>{
      if(d.matches&&d.matches(':modal'))return true;
      const r=boxOf(d),own=textOf(d).length;let outside=0,blocked=0;
      for(let i=0;i<4;i++)for(let j=0;j<3;j++){
        const x=innerWidth*(i+0.5)/4,y=innerHeight*(j+0.5)/3;
        if(x>=r.left&&x<=r.right&&y>=r.top&&y<=r.bottom)continue;
        outside++;const h=deepHit(x,y);
        if(!h||within(d,h)){blocked++;continue;}
        // A backdrop: a layer over (nearly) the whole window with nothing of its own to read.
        const b=h.getBoundingClientRect();
        if(b.width>=innerWidth*0.9&&b.height>=innerHeight*0.9&&textOf(h).length-(within(h,d)?own:0)<40)blocked++;
      }
      return outside===0||blocked/outside>=0.7;
    };
    const dialogs=roots.flatMap(root=>Array.from(root.querySelectorAll('[role="dialog"],[role="alertdialog"],[aria-modal="true"],dialog[open]'))).filter(visible)
      .filter(d=>projectScope||(onScreen(d)&&isModal(d)));   // connected-project readers keep their own (older) rule
    const dialog=dialogs.at(-1);
    const inDialog=e=>{let current=e;while(current){if(dialog.contains(current))return true;current=current.getRootNode()?.host;}return false;};
    // Each selector segment belongs to one document/open shadow root. The model
    // supplies only refs; selectors are generated and frozen by the broker.
    function selectorFor(element){
      const parts=[];let e=element;
      while(e){
        const root=e.getRootNode();const siblings=Array.from(e.parentElement?.children||root.children).filter(s=>s.localName===e.localName);
        parts.unshift(CSS.escape(e.localName)+':nth-of-type('+(siblings.indexOf(e)+1)+')');
        if(e.parentElement)e=e.parentElement;
        else return (root instanceof ShadowRoot?selectorFor(root.host)+' >> ':'')+parts.join(' > ');
      }
    }
    const elements=[],newRefs=[];
    const KEY=Symbol.for('owner.ids');
    if(!window[KEY])Object.defineProperty(window,KEY,{value:{map:new WeakMap(),next:1,gen:0},enumerable:false});
    const REG=window[KEY];REG.gen++;
    // 0.39.0: number -> element as well, so the driver can take hold of exactly the element it listed (RESOLVE below)
    // instead of looking it up again by its position in the page. Weak: a removed element is not kept alive.
    if(!REG.byId)REG.byId=new Map();
    // 0.45.10 (F25, "what we leave in a page has a ceiling"): this record of numbered controls is the one thing the driver keeps
    // in a page between steps (a control read in one step must be the same control in the next). Entries of removed elements go
    // once there are 2,000; whatever a page does, there are never more than 8,000 (the oldest go first; each is a few dozen bytes).
    if(REG.byId.size>2000){for(const [k,w] of REG.byId)if(!w.deref())REG.byId.delete(k);for(const k of REG.byId.keys()){if(REG.byId.size<=8000)break;REG.byId.delete(k);}}
    // Section context: fieldset legend, labelled group/dialog/form, or nearest heading above in the same form.
    const groupOf=e=>{
      // 0.46.0 (the Salesforce kit): upward through shadow roots too. A Lightning input's box sits two shadow roots below the form
      // that names its group, and parentElement ends at the first.
      for(let p=upDoc(e),d=0;p&&d<25;p=upDoc(p),d++){
        if(p.tagName==='FIELDSET'){const l=p.querySelector(':scope > legend');if(l&&l.textContent.trim())return labelText(l).replace(/\s+/g,' ').trim().slice(0,80);}
        const role=p.getAttribute('role')||'';
        if(/^(group|radiogroup|dialog|region|form)$/.test(role)||p.tagName==='FORM'||p.tagName==='DIALOG'){
          const t=p.getAttribute('aria-label')||(p.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>byId(p,id)?.textContent||'').join(' ');
          if(t&&t.trim())return t.replace(/\s+/g,' ').trim().slice(0,80);
        }
      }
      return '';
    };
    const queried=roots.flatMap(root=>Array.from(root.querySelectorAll(query))).filter(e=>!e.hasAttribute('data-procurator-slot'));const seenQ=new Set(queried);   // 0.44.0: grid cells are the grid's
    // Web-component fields (closed shadow roots hide their inner <select>/<input>): form-associated
    // custom elements, or custom elements that expose a value and are labelled.
    const labelFor=e=>{if(!e.id)return '';const l=e.getRootNode().querySelector?.('label[for="'+CSS.escape(e.id)+'"]');return l?(l.textContent||''):'';};
    const customField=e=>e.localName.includes('-')&&!e.shadowRoot&&(customElements.get(e.localName)?.formAssociated||('value' in e&&(e.hasAttribute('label')||e.hasAttribute('aria-label')||labelFor(e))));
    const custom=roots.flatMap(root=>Array.from(root.querySelectorAll('*'))).filter(e=>!seenQ.has(e)&&customField(e));
    // 0.45.0: a drop zone ("Drag a file here", a dropzone box) takes a file by drag and drop and often has no file box at all.
    // Listed so a file can be given to it (upload step). The innermost element that says so; a named zone (aria-dropeffect,
    // a dropzone class or id) wins over the text inside it.
    const DROP_TEXT=/\b(?:drag(?:\s*(?:and|&|n|'n')\s*drop)?\s+(?:(?:a|your|the|one|any)\s+)?(?:files?|documents?|images?|photos?|pdfs?)\s+(?:here|in|into|to|onto)|drop\s+(?:(?:a|your|the|one|any)\s+)?(?:files?|documents?|images?|photos?|pdfs?)\s+(?:here|in|into|to|onto)|drag\s+(?:and|&)\s+drop)\b/i;
    const DROP_NAME=/drop-?zone|dropzone|file-?drop|drop-?area|drop-?target|upload-?zone|dnd-?zone/i;
    const dropNamed=e=>e.hasAttribute('aria-dropeffect')||DROP_NAME.test((typeof e.className==='string'?e.className:'')+' '+(e.id||'')+' '+Array.from(e.attributes).filter(a=>/^data-/.test(a.name)).map(a=>a.name).join(' '));
    const dropText=e=>{const t=(e.innerText||'');return t.length<=200&&DROP_TEXT.test(t);};
    const dropCand=roots.flatMap(root=>Array.from(root.querySelectorAll('div,section,label,span,p,li,td,[role="button"],[role="region"],[aria-dropeffect]'))).filter(e=>!seenQ.has(e)&&!custom.includes(e)&&(dropNamed(e)||dropText(e)));
    const upDrop=n=>n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;
    const holds=(a,b)=>{for(let n=upDrop(b),d=0;n&&d<30;n=upDrop(n),d++)if(n===a)return true;return false;};   // across shadow roots too
    const drops=dropCand.filter(e=>{
      // A named zone is kept unless a smaller named zone sits inside it. A box that is not named is kept only when it holds
      // no other candidate (the innermost "Drag a file here") and no named zone surrounds it.
      if(dropNamed(e)){if(dropCand.some(o=>o!==e&&dropNamed(o)&&holds(e,o)))return false;}
      else{if(dropCand.some(o=>o!==e&&holds(e,o)))return false;
        for(let p=upDrop(e),d=0;p&&d<6;p=upDrop(p),d++)if(dropCand.includes(p)&&dropNamed(p))return false;}
      if(dropNamed(e)&&!dropText(e)&&!/drop|upload|file/i.test((e.innerText||'')+' '+(e.getAttribute('aria-label')||'')))return false;
      return true;
    }).slice(0,12);
    custom.push(...drops);
    // 0.49.0 (web 0.59.6; Dec 24, a job list on the PC: the title of an applied job could not be pressed, the page read listed no
    // control for it). A page can answer a click on ANY element: a row with a listener, a card whose list holds the listener
    // (React and its kind put one listener on the root), a span with role="link". None of them is a button or a link, so none was
    // listed and the only way left was a picture of the page (web_look) and a click by position. Listed now, marked scripted:
    //   markup        an interactive role this list never had (link, tab, menu item, switch, tree item), or an onclick attribute
    //   pointer root  the outermost element the page gives the hand cursor (its children inherit it)
    //   text target   with `find`: the innermost element that holds exactly that text, whatever it is made of
    // Never: an element inside a real control (the control is the thing to press), a region (a pointer cursor on half the page),
    // an element with no name. What may be pressed is still the server's decision, by the element's own words.
    // This runs INSIDE THE BROWSER: every pattern is literal here (see the 0.38.6 note below).
    const sScripted=[],sSet=new Set(),sLabel=new Map(),sText=new Set(),sHand=new Set();
    if(listScripted&&!projectScope){
      const STD='a[href],button,input,select,textarea,summary,label,option,[role="button"],[role="option"],[role="radio"],[role="checkbox"],[role="combobox"],[role="textbox"],[role="searchbox"],[contenteditable=""],[contenteditable="true"],[contenteditable="plaintext-only"]';
      // What is a control of its own inside a card: a real control, or an element this list names by its markup.
      const NEST=STD+',[role="link"],[role="tab"],[role="menuitem"],[role="menuitemradio"],[role="menuitemcheckbox"],[role="switch"],[role="treeitem"],[onclick]';
      const listed=new Set(queried.concat(custom));
      const inStd=e=>{for(let p=upDrop(e),d=0;p&&d<40;p=upDrop(p),d++)if(p.nodeType===1&&p.matches(STD))return true;return false;};
      const norm=t=>String(t||'').replace(/\s+/g,' ').trim();
      // The element's own words: its text without the text of the real controls inside it (a card's "Save" button is not its name).
      const ownText=e=>{let out='';const walk=n=>{for(const c of n.childNodes){if(out.length>400)return;if(c.nodeType===3)out+=c.nodeValue;else if(c.nodeType===1){if(c.matches(NEST)||/^(script|style|noscript|template)$/.test(c.localName))out+=' ';else{walk(c);if(c.shadowRoot)walk(c.shadowRoot);out+=' ';}}}};walk(e);if(e.shadowRoot)walk(e.shadowRoot);return norm(out);};
      const nameOf=e=>norm(e.getAttribute('aria-label')||ownText(e)||e.getAttribute('title')||e.getAttribute('alt')||(e.querySelector&&e.querySelector('img[alt]')?e.querySelector('img[alt]').getAttribute('alt'):'')||(e.querySelector&&e.querySelector('svg title')?e.querySelector('svg title').textContent:'')).slice(0,300);
      // 0.51.1: a bare icon the page presses by script (a <div> with a bin in it) has no words at all. It is listed when it is the
      // size of an icon and holds a picture; its row and its picture name it (near, icon: below).
      const iconOnly=e=>{const r=e.getBoundingClientRect();return r.width>=8&&r.height>=8&&r.width<=64&&r.height<=64&&(/^(svg|img|i)$/.test(e.localName)||!!e.querySelector('svg,img,i,[class*="icon" i]'));};
      const cand=[];
      const add=(e,why)=>{if(!e||e.nodeType!==1||sSet.has(e)||e===document.body||e===document.documentElement)return false;
        if(listed.has(e)&&!(e.getAttribute('tabindex')==='-1'&&!e.getAttribute('role')))return false;
        if(e.matches(STD)||inStd(e)||!visible(e)||(dialog&&!inDialog(e))||e.hasAttribute('data-procurator-slot')||e.hasAttribute('data-procurator-cursor'))return false;
        const name=nameOf(e);if(!name&&!(why!=='text'&&iconOnly(e)))return false;
        sSet.add(e);sLabel.set(e,name);cand.push({e,why});return true;};
      for(const root of roots)for(const e of root.querySelectorAll('[role="link"],[role="tab"],[role="menuitem"],[role="menuitemradio"],[role="menuitemcheckbox"],[role="switch"],[role="treeitem"],[onclick]'))add(e,'markup');
      // Pointer roots. A region is not a control: more than 300 characters of its own words, or most of the window.
      let walked=0;
      for(const root of roots){if(walked>12000)break;for(const e of root.querySelectorAll('*')){if(++walked>12000)break;
        if(sSet.has(e)||listed.has(e)||!e.getClientRects().length)continue;
        let cs;try{cs=getComputedStyle(e);}catch{continue;}
        if(cs.cursor!=='pointer')continue;
        const up=upDrop(e);if(up&&up.nodeType===1){let ps;try{ps=getComputedStyle(up);}catch{}if(ps&&ps.cursor==='pointer')continue;}
        const r=e.getBoundingClientRect();if(r.width*r.height>innerWidth*innerHeight*0.5)continue;
        if(ownText(e).length>300)continue;
        add(e,'pointer');}}
      // Text targets: the innermost elements whose whole text is what was asked for. Exact ones only when there are any.
      const want0=norm(find).toLowerCase();
      if(want0.length>=3){
        const first=want0.split(' ')[0],exact=[],partial=[],seenT=new Set();
        for(const root of roots){const top=root.nodeType===9?(root.body||root.documentElement):root;if(!top)continue;
          const tw=document.createTreeWalker(top,NodeFilter.SHOW_TEXT);let n,count=0;
          while((n=tw.nextNode())&&++count<30000&&exact.length+partial.length<60){
            const v=n.nodeValue;if(!v||v.length<2)continue;const lv=v.toLowerCase();
            if(!lv.includes(first)&&!first.includes(norm(lv))&&!want0.includes(norm(lv)))continue;
            let p=n.parentElement,hit=null,t='';
            for(let d=0;d<5&&p&&p!==document.body&&p!==document.documentElement;d++,p=p.parentElement){t=norm(p.textContent).toLowerCase();if(t.includes(want0)){hit=p;break;}if(t.length>want0.length+200)break;}
            if(!hit||seenT.has(hit)||/^(script|style|noscript|template|option)$/.test(hit.localName))continue;seenT.add(hit);
            if(t===want0)exact.push(hit);else if(t.length<=want0.length+60)partial.push(hit);}}
        // The same words can stand elsewhere on the page (a heading, an instruction). The page's hand cursor over one of them says
        // which is meant to be pressed: those come first and say so (pointer). Without it the row around each (near) tells them apart.
        const hand=e=>{try{return getComputedStyle(e).cursor==='pointer';}catch{return false;}};
        const pool=exact.length?exact:partial,order=pool.filter(hand).concat(pool.filter(e=>!hand(e)));
        let taken=0;
        for(const e of order){if(taken>=8)break;
          if(sSet.has(e)||add(e,'text')){sText.add(e);if(hand(e))sHand.add(e);taken++;}}
      }
      // At most 40 beside the text targets: what was asked for first, then what is on the screen, then the page's order.
      const onScreen=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth;};
      const rowSays=e=>{for(let p=upDrop(e),d=0;p&&d<6;p=upDrop(p),d++){const t=norm(p.textContent).toLowerCase();if(t.length>600)return false;if(t.includes(want0))return true;}return false;};
      const asked=e=>!!want0&&(sLabel.get(e)?sLabel.get(e).toLowerCase().includes(want0):want0.length>=3&&rowSays(e));
      const texts=cand.filter(c=>sText.has(c.e)),rest=cand.filter(c=>!sText.has(c.e));
      const ranked=rest.filter(c=>asked(c.e)).concat(rest.filter(c=>!asked(c.e)&&onScreen(c.e)),rest.filter(c=>!asked(c.e)&&!onScreen(c.e))).slice(0,40);
      for(const c of texts.concat(ranked))sScripted.push(c.e);
      for(const e of Array.from(sSet))if(!sScripted.includes(e)){sSet.delete(e);sLabel.delete(e);}
    }
    // A real <select> hidden behind a styled replacement (opacity 0, aria-hidden, display:none)
    // is still the field the site reads. Expose it when its label or wrapper is on screen.
    const shown=e=>e&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
    const hiddenNative=e=>e.tagName==='SELECT'&&!e.disabled&&!e.closest('[inert]')&&(Array.from(e.labels||[]).some(shown)||shown(e.parentElement)||shown(e.parentElement?.parentElement));
    const inChrome=new Map();
    // 0.46.0 (the Salesforce kit): in Salesforce's design system the name of a field is the part marked slds-form-element__label; the
    // rest of the label is drawing (a switch's "Active" and "Inactive", a tick box's square). The required mark (an asterisk in an
    // abbr) is not part of a name on any site: the control says "required" by itself.
    const labelText=l=>{const named=l.matches&&!l.matches('.slds-form-element__label')?l.querySelector('.slds-form-element__label'):null;const copy=(named||l).cloneNode(true);
      for(const child of copy.querySelectorAll('input,textarea,select,button,abbr[title="required" i],abbr.slds-required'))child.remove();return (copy.textContent||'').replace(/^\s*\*\s*/,'');};
    const controls=queried.filter(e=>!sSet.has(e)).concat(custom,sScripted).map((e,index)=>{
      const hidden_native=!visible(e)&&hiddenNative(e);
      if((!visible(e)&&!hidden_native)||e.type==='hidden'||(dialog&&!inDialog(e)))return null;
      // 0.46.0 (the Salesforce kit): a tab's panel, a dialog or a document region that can only take the keyboard focus is where
      // controls live, not one of them (a Lightning tab set listed its whole panel as a control named with every word in it).
      if(/^(tabpanel|dialog|alertdialog|document)$/.test(e.getAttribute('role')||'')&&!e.isContentEditable&&!/^(input|textarea|select|button|a|summary)$/.test(e.localName))return null;
      // 0.49.0: an element that can only take the script's focus (tabindex="-1", no role) and holds other controls is where controls
      // live (a single-page app's focus wrapper), like the tab panel above: it was listed as one control named with every word in it.
      if(listScripted&&!sSet.has(e)&&e.getAttribute('tabindex')==='-1'&&!e.getAttribute('role')&&!e.isContentEditable&&!/^(input|textarea|select|button|a|summary)$/.test(e.localName)&&!e.localName.includes('-')
        &&(sScripted.some(o=>o!==e&&e.contains(o))||queried.some(o=>o!==e&&e.contains(o))))return null;
      elements.push(e);
      const type=typeof e.type==='string'?e.type.toLowerCase():'';
      // A wrapping <label> contains the select's option text as well as its name.
      // Capture the field label itself so exact task grants remain stable.
      const labelledBy=refs(e,'aria-labelledby','ariaLabelledByElements').map(t=>t.textContent||'').join(' ');
      const isCustom=custom.includes(e),isScripted=sSet.has(e);
      let label=(e.getAttribute('aria-label')||labelledBy||Array.from(e.labels||[]).map(labelText).join(' ')||(isCustom||hidden_native?labelFor(e)||e.getAttribute('label'):'')||textOf(e)||e.getAttribute('placeholder')||'').replace(/\s+/g,' ').trim().slice(0,300);
      if(isScripted)label=sLabel.get(e)||label;   // 0.49.0: its own words, without the real controls inside it
      // 0.46.0 (the platform kits): an old-style button (<input type="submit" value="Save">) is named by its value, as a browser names
      // it for a screen reader, and a picture button by its alt text. The server pages of the big business platforms (Visualforce,
      // classic portals, older ERP screens) use little else, and such a button was listed with NO name: the rules that judge a
      // button by its words ("Place order", "Delete") had nothing to judge.
      if(!label&&e.tagName==='INPUT'){
        if(type==='submit'||type==='button'||type==='reset')label=String(e.value||(type==='submit'?'Submit':type==='reset'?'Reset':'')).replace(/\s+/g,' ').trim().slice(0,300);
        else if(type==='image')label=String(e.getAttribute('alt')||e.getAttribute('title')||'Submit').replace(/\s+/g,' ').trim().slice(0,300);}
      // 0.45.0: whole words only, after splitting camelCase and _-.: separators. Before, "businessName" contained "ssn" and a
      // "One-time purchase" choice was a code field, so every click near them was refused.
      const words=v=>String(v||'').replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/[_\-.:\/\[\]]+/g,' ');
      // 0.45.0: three zones that all say "Drag a file here" are told apart by what they are for: the first line of the
      // nearest box around the zone that says more (its heading: "Proof of income").
      if(drops.includes(e)){const own=label;for(let p=upDrop(e),d=0;p&&d<5;p=upDrop(p),d++){const t=(p.innerText||'').split('\n').map(x=>x.trim()).filter(Boolean);if(t.length>1||(t[0]&&t[0]!==own)){const head=t.find(x=>x!==own&&!DROP_TEXT.test(x));if(head){label=(head.slice(0,80)+': '+own).slice(0,300);}break;}}}
      const sensitive=type==='password'||/\b(?:password|passcode|passwd|secret|token|ssn|social\s*security|card\s*number|credit\s*card|cvv|cvc|csc|security\s*code|verification\s*code|one\s*time\s*(?:code|pass\w*|pin)|otp|cc\s*(?:number|csc|exp\w*))\b/i.test(words([e.name,e.id,label,e.getAttribute('autocomplete')].join(' ')));
      // Stable per-document element number (survives across snapshots while the node lives).
      let rec=REG.map.get(e);if(!rec){rec={n:REG.next++,gen:REG.gen};REG.map.set(e,rec);}
      if(!REG.byId.has(rec.n)){REG.byId.set(rec.n,new WeakRef(e));if(REG.byId.size>8000)REG.byId.delete(REG.byId.keys().next().value);}   // 0.51.0: the ceiling holds while a page is numbered too, not only at the start of a read
      if(rec.gen===REG.gen&&REG.gen>1)newRefs.push('e'+index);
      const describedEls=refs(e,'aria-errormessage','ariaErrorMessageElements').concat(refs(e,'aria-describedby','ariaDescribedByElements')).filter((t,i,a)=>a.indexOf(t)===i);
      const fieldError=e.getAttribute('aria-invalid')==='true'||(e.validity&&e.matches(':user-invalid'))?(describedEls.map(t=>t.textContent||'').join(' ').replace(/\s+/g,' ').trim().slice(0,200)||'invalid'):'';
      const hints={};
      if(e.getAttribute('placeholder'))hints.placeholder=String(e.getAttribute('placeholder')).slice(0,80);
      if(e.required||e.getAttribute('aria-required')==='true')hints.required=true;
      if(fieldError)hints.error=fieldError;
      // Phase 1 classifier: a warning the page attaches to a button ("This cannot be undone") via aria-describedby.
      else if(describedEls.length&&(e.tagName==='BUTTON'||type==='submit'||e.getAttribute('role')==='button'||e.tagName==='A')){const d=describedEls.map(t=>t.textContent||'').join(' ').replace(/\s+/g,' ').trim();if(d)hints.described=d.slice(0,160);}
      // 0.46.0 (the Salesforce kit): what a page attaches to a FIELD is its help or format line ("Format: Dec 31, 2024" under a
      // Lightning date box). Given as help, so a value can be typed the way the field takes it. Kept apart from "described",
      // which is a button's warning and feeds the classifier.
      if(!fieldError&&!hints.described&&describedEls.length&&(e.tagName==='INPUT'||e.tagName==='TEXTAREA'||e.tagName==='SELECT'||e.getAttribute('role')==='combobox')){
        const h=describedEls.map(t=>t.textContent||'').join(' ').replace(/\s+/g,' ').trim();if(h&&h!==label)hints.help=h.slice(0,120);}
      // 0.45.11: the form line below stood BETWEEN the two lines above since 0.45.8, so the "else" became its own: a button inside a
      // form lost the warning attached to it (the classifier's "This cannot be undone"). Found by runner.lightning.test.cjs.
      // 0.45.8 (web 0.55.0, release 4.4): which form of its document the control belongs to, so the server can show the entries of
      // a form and the button that sends them on ONE approval card (and knows they belong together).
      if(extras&&e.form){const fi=Array.prototype.indexOf.call(document.forms,e.form);if(fi>=0)hints.form=fi;}
      const fmt={date:'YYYY-MM-DD','datetime-local':'YYYY-MM-DDTHH:MM',time:'HH:MM',month:'YYYY-MM',week:'YYYY-W##'}[type];if(fmt)hints.format=fmt;
      if(e.getAttribute('role')==='combobox'||e.getAttribute('aria-autocomplete')){hints.combobox=true;hints.expanded=e.getAttribute('aria-expanded')==='true';}
      // 0.45.4 (web 0.54.1, "open the sections the task names"): a section that is closed: aria-expanded="false" on a control that is not a
      // menu or a list box, or the summary of a closed <details>. The server names it when a requirement's words match its label.
      else if(e.getAttribute('aria-expanded')==='false'&&!(e.getAttribute('aria-haspopup')&&e.getAttribute('aria-haspopup')!=='false'))hints.expanded=false;
      if(e.tagName==='SUMMARY'&&e.parentElement&&e.parentElement.tagName==='DETAILS'&&!e.parentElement.open)hints.expanded=false;
      if(e.getAttribute('maxlength')>0)hints.maxlength=Number(e.getAttribute('maxlength'));
      const popup=e.getAttribute('aria-haspopup');if(popup&&popup!=='false')hints.haspopup=popup==='true'?'menu':popup.slice(0,20);
      if(hidden_native)hints.hidden_native=true;
      if(isCustom)hints.custom_field=true;
      if(e.isContentEditable&&e.tagName!=='INPUT'&&e.tagName!=='TEXTAREA')hints.editable=true;   // 0.45.0
      if(drops.includes(e))hints.drop_zone=true;
      if(isScripted){hints.scripted=true;if(sText.has(e)){hints.text_target=true;if(sHand.has(e))hints.pointer=true;}}   // 0.49.0   // 0.45.0: a box that takes a dropped file
      if(extras){
        // 0.37.0 control hints: what a field accepts, so the model does not have to guess and retry.
        if(type==='number'||type==='range'||fmt)for(const k of ['min','max','step']){const v=e.getAttribute(k);if(v!==null&&v!=='')hints[k]=String(v).slice(0,30);}
        const ac=e.getAttribute('autocomplete');if(ac&&!/^(?:on|off)$/i.test(ac))hints.autocomplete=ac.replace(/\s+/g,' ').trim().slice(0,40);
        const im=e.getAttribute('inputmode');if(im)hints.inputmode=im.slice(0,20);
        if(e.readOnly&&(e.tagName==='INPUT'||e.tagName==='TEXTAREA'))hints.readonly=true;
        if(e.tagName==='SELECT'){if(e.multiple)hints.multiple=true;if(e.options.length>300)hints.options_total=e.options.length;}
        if(type==='file'&&e.getAttribute('accept'))hints.accept=String(e.getAttribute('accept')).slice(0,80);
        if(e.getAttribute('pattern')&&!sensitive)hints.pattern=String(e.getAttribute('pattern')).slice(0,80);
        const aria=e.getAttribute('role')||'';
        if(aria==='slider'||aria==='spinbutton'||aria==='scrollbar'){const n=k=>{const v=Number(e.getAttribute(k));return e.getAttribute(k)!==null&&Number.isFinite(v)?v:null;};hints.range={min:n('aria-valuemin'),max:n('aria-valuemax'),now:n('aria-valuenow')};}
        const cur=e.getAttribute('aria-current');if(cur&&cur!=='false')hints.current=cur==='true'?'page':cur.slice(0,12);
        if(hints.combobox&&hints.expanded){const lb=refs(e,'aria-controls','ariaControlsElements').concat(refs(e,'aria-owns','ariaOwnsElements'))[0]||null;if(lb)hints.options_count=lb.querySelectorAll('[role="option"]').length;}
      }
      const group=groupOf(e);if(group)hints.group=group;
      if(e.getRootNode() instanceof ShadowRoot)hints.in_shadow=true;
      if(boxes){const r=e.getBoundingClientRect();if(r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth)hints.box=[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)];}
      return {ref:'e'+index,stable_id:rec.n,selector:selectorFor(e),tag:e.tagName.toLowerCase(),type,role:e.getAttribute('role')||'',name:String(e.name||'').slice(0,300),id:String(e.id||'').slice(0,300),
        label,...hints,
        href:e.tagName==='A'?e.href:'',form_action:(f=>{if(!f)return '';if(typeof f.action==='string')return f.action;const a=f.getAttribute('action');try{return a?new URL(a,f.baseURI).href:f.ownerDocument.URL;}catch(_){return '';}})(e.form),disabled:!!e.disabled,checked:!!e.checked||e.getAttribute('aria-checked')==='true',
        pressed:e.getAttribute('aria-pressed'),selected:e.getAttribute('aria-selected')==='true',
        value:sensitive?'[manual entry only]':String(e.value??'').slice(0,500),value_truncated:!sensitive&&String(e.value||'').length>500,
        // 0.46.2: the whole text of a long box leaves the page only to be fingerprinted by the driver (snapshot); it is never sent on.
        ...(longValues&&!sensitive&&typeof e.value==='string'&&e.value.length>500&&e.value.length<=400000?{value_len:e.value.length,_value_full:e.value}:{}),
        options:e.tagName==='SELECT'?Array.from(e.options).slice(0,300).map(o=>({value:o.value.slice(0,120),label:o.label.replace(/\s+/g,' ').trim().slice(0,80)})):[]};
    }).filter(Boolean);
    controls.forEach((c,i)=>inChrome.set(c,!!elements[i].closest('header,nav,footer,[role="banner"],[role="navigation"],[role="contentinfo"]')));
    // 0.45.7 (Dec 1, live: microsoft.com's "Sign in", on screen twice, was not listed). Where each control is, for the 120-control
    // budget below: on the screen now, and whether it is a form field (or inside a form).
    const shownNow=new Map(),isField=new Map();
    controls.forEach((c,i)=>{const e=elements[i];let v=false;try{const r=e.getBoundingClientRect();v=r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth;}catch{}
      shownNow.set(c,v);isField.set(c,/^(input|select|textarea)$/.test(e.localName)||!!e.closest('form')||/^(combobox|listbox|textbox|searchbox|spinbutton|checkbox|radio|switch|slider)$/.test(e.getAttribute('role')||''));});   // 0.45.9: form widgets drawn with roles are fields too
    // 0.37.0: controls that sit UNDER another layer (a cookie bar, a newsletter pop-up, an open menu, a sticky header).
    // They stay listed, marked covered_by, and the layer is described once in `overlays` with the buttons inside it, so
    // the model deals with the layer first instead of pressing something that cannot be reached. A proper dialog
    // (role=dialog) already hides the page behind it above; this is for the layers that do not announce themselves.
    const overlays=[],keep=new Set();
    if(extras){
      const up=n=>n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;
      const holds=(a,b)=>{for(let n=b;n;n=up(n))if(n===a)return true;return false;};
      const hitAt=(x,y)=>{let e=document.elementFromPoint(x,y);for(let d=0;e&&e.shadowRoot&&d<8;d++){const inner=e.shadowRoot.elementFromPoint(x,y);if(!inner||inner===e)break;e=inner;}return e;};
      const layers=new Map(),screen=innerWidth*innerHeight;
      controls.forEach((c,i)=>{
        if(c.hidden_native)return;
        const e=elements[i],r=e.getBoundingClientRect();
        if(r.width<=0||r.height<=0)return;
        const x=r.left+r.width/2,y=r.top+r.height/2;
        if(x<0||y<0||x>=innerWidth||y>=innerHeight)return;
        const top=hitAt(x,y);
        if(!top||holds(e,top)||holds(top,e)||Array.from(e.labels||[]).some(l=>holds(l,top)))return;
        let layer=null;
        for(let n=top;n&&n!==document.documentElement&&n!==document.body;n=up(n)){
          if(holds(n,e))break;
          const cs=getComputedStyle(n);
          if(cs.position==='fixed'||cs.position==='sticky'||(cs.position==='absolute'&&Number(cs.zIndex)>0))layer=n;
        }
        if(!layer)return;
        let o=layers.get(layer);
        if(!o){
          if(layers.size>=5)return;
          const lr=layer.getBoundingClientRect(),role=layer.getAttribute('role')||'',pos=getComputedStyle(layer).position;
          const area=Math.max(0,Math.min(lr.right,innerWidth)-Math.max(lr.left,0))*Math.max(0,Math.min(lr.bottom,innerHeight)-Math.max(lr.top,0));
          const txt=(layer.innerText||'').replace(/\s+/g,' ').trim();
          const modal=/dialog/.test(role)||layer.getAttribute('aria-modal')==='true'||layer.tagName==='DIALOG';
          // bar: a header or strip pinned to an edge; popup: a menu, date picker or tooltip drawn over the page; overlay: the rest.
          const strip=pos==='sticky'||(pos==='fixed'&&lr.width>=innerWidth*0.8&&lr.height<=innerHeight*0.3);
          const kind=/cookie|consent|gdpr|privacy (?:choices|preferences|settings)/i.test(txt.slice(0,600)+' '+layer.id+' '+String(layer.getAttribute('class')||''))?'cookie_banner':modal?'dialog':strip?'bar':pos==='absolute'?'popup':'overlay';
          o={id:'o'+(layers.size+1),kind,label:(layer.getAttribute('aria-label')||txt).slice(0,100),blocking:modal||area>=screen*0.3,covers:0};
          layers.set(layer,o);
        }
        o.covers++;c.covered_by=o.id;inChrome.set(c,true);
      });
      const DISMISS=/^(?:accept|agree|allow|ok(?:ay)?\b|got it|close|dismiss|no,? thanks|not now|reject|decline|continue|skip|maybe later|i understand|×|✕|x$)/i;
      for(const [layer,o] of layers){
        const inside=controls.filter((c,i)=>holds(layer,elements[i]));
        const first=inside.filter(c=>DISMISS.test(c.label)).concat(inside.filter(c=>!DISMISS.test(c.label)&&c.tag!=='a')).slice(0,6);
        o.dismiss_refs=first.map(c=>c.ref);for(const c of first)keep.add(c);   // never lost to the control cap
        overlays.push(o);
      }
    }
    // Repeated buttons ("Add to Order") need nearby item text so the model can
    // pick the right ref. Context is descriptive only; refs/selectors still bind.
    const counts={};for(const c of controls)counts[c.label]=(counts[c.label]||0)+1;
    controls.forEach((c,i)=>{
      // 0.38.6: this line runs INSIDE THE BROWSER (SERIALIZE is handed to page.evaluate), so it must not
      // name CHOICE_ROLE or any other module constant - Playwright does not carry the Node scope across, and
      // 0.38.5 shipped exactly that mistake: every page read with a control threw ReferenceError and the
      // broker reported only "the read-only page check did not complete". Keep the pattern literal here.
      const choice=(c.tag==='input'&&['radio','checkbox'].includes(c.type))
        ||/^(?:radio|checkbox|menuitemradio|menuitemcheckbox|switch|option)$/.test(c.role||'');
      if(!c.label||counts[c.label]<2||(['input','textarea','select'].includes(c.tag)&&!choice))return;
      // The card for this item: the largest ancestor that contains no other control with the
      // same label (e.g. one store's slot list among several stores offering "2:30 PM").
      const twins=elements.filter((e,j)=>j!==i&&controls[j]&&controls[j].label===c.label);
      let card=elements[i];
      while(card.parentElement&&card.parentElement!==document.body&&!twins.some(t=>card.parentElement.contains(t)))card=card.parentElement;
      let t=(card.innerText||'').replace(/\s+/g,' ').trim();
      if(t.length<=c.label.length+8){let p=elements[i].parentElement;for(let depth=0;depth<6&&p;depth++,p=p.parentElement){const x=(p.innerText||'').replace(/\s+/g,' ').trim();if(x.length>c.label.length+8){t=x;break;}}}
      if(t.length>c.label.length+8)c.near=t.slice(0,160);
    });
    // 0.51.1 (Dec 30, a rubric editor of thirty criteria: the bins had no words, the read gave no row for them, and the assistant tried
    // the bin of a row it had guessed). A button with no words says which picture it carries, from a fixed list of words (never
    // the page's own text), and which row it is in: the largest box around it that holds no other button with the same picture.
    // A row whose own text sits in a box ("Criterion") is told by what the box holds. No row found: nothing is said.
    const ICON_WORDS=[['trash',/trash|\bbin\b|garbage|delete|remove/],['edit',/pencil|\bedit\b|\bpen\b/],['copy',/\bcopy\b|duplicate|clone/],['move',/\bgrip\b|\bdrag\b|\bmove\b|handle/],['add',/\bplus\b|\badd\b|create/],
      ['send',/paper ?plane|\bsend\b|submit/],['save',/\bsave\b|floppy|\bdisk\b/],['download',/download/],['upload',/upload|attach|paperclip/],['search',/search|magnif/],['settings',/\bgear\b|\bcog\b|settings/],
      ['menu',/ellipsis|kebab|\bdots\b|hamburger|\bmenu\b|\bmore\b/],['close',/\bclose\b|\bx\b|\bxmark\b|\btimes\b|\bcross\b/],['arrow',/chevron|arrow|caret|expand|collapse/],['view',/\beye\b|preview|\bview\b/],['check',/\bcheck\b|\btick\b/],['info',/\binfo\b|\bhelp\b|question/]];
    const iconOf=e=>{const n=/^(svg|img|i)$/.test(e.localName)?e:e.querySelector('svg,img,i,[class*="icon" i]'),got=[];
      const cls=x=>typeof x.className==='string'?x.className:(x.className&&x.className.baseVal)||'';
      for(const x of n&&n!==e?[n,e]:[e]){for(const a of ['data-icon','data-lucide','data-testid','data-test','data-cy','data-tooltip','title','id'])got.push(x.getAttribute(a));got.push(cls(x));
        if(x.localName==='img')got.push(x.getAttribute('alt'),String(x.getAttribute('src')||'').startsWith('data:')?'':String(x.getAttribute('src')||'').split(/[?#]/)[0].split('/').pop());}
      if(n){const u=n.querySelector&&n.querySelector('use');if(u)got.push(String(u.getAttribute('href')||u.getAttribute('xlink:href')||'').split('#').pop());const t=n.querySelector&&n.querySelector('title');if(t)got.push(t.textContent);}
      for(const g of got){const w=String(g||'').slice(0,300).replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/[_\-.:\/\[\]]+/g,' ').toLowerCase();if(!w)continue;const hit=ICON_WORDS.find(x=>x[1].test(w));if(hit)return hit[0];}
      return '';};
    const bare=[];
    controls.forEach((c,i)=>{const e=elements[i];if(c.label||c.name||c.near||!(c.tag==='button'||c.tag==='a'||c.role==='button'||c.scripted||(c.tag==='input'&&c.type==='button')))return;
      const w=iconOf(e);if(w)c.icon=w;
      const look=e.localName+'|'+(typeof e.className==='string'?e.className:'')+'|'+String(e.innerHTML||'').replace(/\s(?:id|aria-[\w-]+|data-[\w-]+)="[^"]*"/g,'').slice(0,1500);
      bare.push({c,e,look});});
    if(bare.length&&bare.length<=1500){
      const same=new Map();for(const b of bare)(same.get(b.look)||same.set(b.look,[]).get(b.look)).push(b.e);
      const says=box=>{let t=(box.innerText||'').replace(/\s+/g,' ').trim();
        const held=controls.find((c,i)=>(c.tag==='textarea'||(c.tag==='input'&&/^(?:text|search|email|url|number|)$/.test(c.type)))&&c.value&&c.value!=='[manual entry only]'&&box.contains(elements[i])&&!t.includes(c.value.replace(/\s+/g,' ').trim().slice(0,60)));
        if(held)t=(t.slice(0,70)+(t?' · ':'')+'"'+held.value.replace(/\s+/g,' ').trim().slice(0,85)+'"');
        return t.slice(0,160);};
      for(const b of bare){const twins=same.get(b.look).filter(e=>e!==b.e);let row=b.e;
        if(twins.length){while(row.parentElement&&row.parentElement!==document.body&&!twins.some(t=>row.parentElement.contains(t)))row=row.parentElement;}
        else{for(let p=b.e.parentElement,d=0;p&&d<6&&p!==document.body;p=p.parentElement,d++){const n=(p.innerText||'').trim().length;if(n>400)break;if(n>2){row=p;break;}}}
        if(row===b.e)continue;
        const t=says(row);if(t.replace(/[^\p{L}\p{N}]/gu,'').length>=2)b.c.near=t;}
    }
    // 0.49.0: a scripted element always says which row it is in ("Primary Care Physician" twice on a list of jobs: the row has the
    // status and the date). The nearest box around it that says more, when that box is a row and not the page.
    controls.forEach((c,i)=>{if(!c.scripted||c.near)return;const up=n=>n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;
      for(let p=up(elements[i]),d=0;p&&d<6&&p!==document.body&&p!==document.documentElement;p=up(p),d++){const x=(p.innerText||'').replace(/\s+/g,' ').trim();if(x.length>c.label.length+8){if(x.length<=400)c.near=x.slice(0,160);break;}}});
    const actions=controls.filter(c=>c.tag!=='a'),links=controls.filter(c=>c.tag==='a');
    // Over the cap, drop header/nav/footer buttons before any form control (document order kept).
    // 0.20.7: `find` (a word or two from the model) puts matching controls first, so the Sort menu or a store picker on a
    // long results page is listed even when the page has far more than 120 controls.
    const want=String(find||'').trim().toLowerCase();
    const wanted=c=>!!want&&[c.label,c.name,c.near,c.icon==='trash'?'trash delete remove bin':c.icon].some(v=>String(v||'').toLowerCase().includes(want));
    const capped=list=>{if(list.length<=120)return list;const hits=list.filter(c=>keep.has(c)).concat(want?list.filter(c=>wanted(c)&&!keep.has(c)).slice(0,40):[]);const rest=list.filter(c=>!hits.includes(c));let room=120-hits.length-rest.filter(c=>!inChrome.get(c)).length;return hits.concat(rest.filter(c=>!inChrome.get(c)||room-->0)).slice(0,120);};
    // Labelled fields the bot cannot operate (e.g. a dropdown drawn by a closed component). Lets the
    // model ask for takeover with the field's name instead of guessing, and records evidence.
    const gaps=[];
    const covers=x=>elements.some(e=>e===x||e.contains(x)||x.contains(e));
    for(const root of roots)for(const l of root.querySelectorAll('label[for]')){
      if(!visible(l)||(dialog&&!inDialog(l)))continue;
      const text=labelText(l).replace(/\s+/g,' ').trim().slice(0,80);if(!text)continue;
      const target=l.control||byId(l,l.htmlFor);
      if(target&&covers(target))continue;
      if(!target&&controls.some(c=>c&&c.label===text))continue;   // 0.46.0: its box is in another shadow root (a Lightning list box) and is listed under this very name
      gaps.push({label:text,target:target?target.localName:'missing',why:!target?'label points to nothing':!visible(target)?'field is hidden':target.localName.includes('-')?'closed web component':'not a form control'});
      if(gaps.length>=8)break;
    }
    const errors=roots.flatMap(root=>Array.from(root.querySelectorAll('[role="alert"],[aria-live="assertive"],ps-alert-bar')))
      .filter(e=>visible(e)&&(!dialog||inDialog(e)))
      .filter(e=>e.tagName.toLowerCase()!=='ps-alert-bar'||e.querySelector('[aria-label="Error"]')||/not right|technical issues|unable|failed|error/i.test(e.textContent||''))
      .map(e=>({text:(textOf(e)||e.textContent||'').replace(/\s+/g,' ').trim().slice(0,500),
        // Site-marked errors (CVS ps-alert-bar, error/danger styling or labels) always count.
        marked:e.tagName.toLowerCase()==='ps-alert-bar'||!!(e.matches('[class*="error" i],[class*="danger" i],[aria-label*="error" i],[aria-invalid="true"]')||e.querySelector('[class*="error" i],[class*="danger" i],[aria-label*="error" i]'))}))
      .filter(x=>x.text);
    // Live regions also announce result counts and status ("5 of 18 locations near…").
    // Only text that reads like a failure blocks routine work; the rest is a notice.
    const ERROR_TEXT=/\b(error|invalid|required|unable|fail(?:ed|ure)?|not available|unavailable|try again|incorrect|problem|couldn'?t|could not|cannot|can'?t be|missing|expired|denied|declined|no longer|went wrong|not right|please (?:enter|select|choose|correct|check|provide|complete))\b/i;
    const isError=x=>x.marked||ERROR_TEXT.test(x.text);
    const notices=errors.filter(x=>!isError(x)).map(x=>x.text).slice(0,8);
    // 0.21.0 (health foundation; Nov 6 review): errors BOUND TO A FORM — an alert inside the form, or a field marked
    // aria-invalid — so that verify-before-retry can tell "this submission failed" from an unrelated page-wide message.
    const formOf=e=>{const f=e.closest?e.closest('form'):null;return f?(f.getAttribute('action')||f.action||'form'):'';};
    const formErrors=[];
    for(const e of roots.flatMap(root=>Array.from(root.querySelectorAll('[role="alert"],[aria-live="assertive"],ps-alert-bar,[aria-invalid="true"]')))){
      if(!visible(e)||(dialog&&!inDialog(e)))continue;
      const form=formOf(e);if(!form)continue;
      let t=(textOf(e)||e.textContent||'').replace(/\s+/g,' ').trim();
      if(e.getAttribute('aria-invalid')==='true'){const desc=(e.getAttribute('aria-describedby')||'').split(/\s+/).map(id=>byId(e,id)).filter(Boolean).map(d=>(d.innerText||d.textContent||'').trim()).join(' ');
        t=(((e.labels&&e.labels[0]?labelText(e.labels[0]):'')||e.getAttribute('aria-label')||e.name||'field').trim()+': '+(desc||'invalid')).replace(/\s+/g,' ').trim();}
      if(t&&(e.getAttribute('aria-invalid')==='true'||isError({marked:e.tagName.toLowerCase()==='ps-alert-bar'||!!e.matches('[class*="error" i],[class*="danger" i],[aria-label*="error" i]'),text:t})))formErrors.push({form:String(form).slice(0,300),text:t.slice(0,300)});
      if(formErrors.length>=8)break;
    }
    errors.splice(0,errors.length,...errors.filter(isError).map(x=>x.text).slice(0,8));
    // Preserve every form/action control before optional navigation links. Large
    // site headers/footers must not hide the ZIP field or relax form review.
    const allFrames=roots.flatMap(root=>Array.from(root.querySelectorAll('iframe')));
    const embeddedFrames=allFrames.filter(e=>visible(e)&&(!dialog||inDialog(e))).slice(0,8).map(e=>{
      let source=null,origin=null,reason='No public HTTPS source is available';
      try{
        const u=new URL(e.getAttribute('src')||'',location.href);origin=u.origin;
        const secret=/token|secret|password|session|auth|code|signature|jwt|key|sso/i;
        const privateHost=/^(?:localhost|\d+\.\d+\.\d+\.\d+)$|(?:\.local|\.internal|\.localhost)$/i.test(u.hostname)||u.hostname.includes(':');
        if(e.getAttribute('src')&&u.protocol==='https:'&&!privateHost&&!u.username&&!u.password&&!u.hash&&!Array.from(u.searchParams.keys()).some(k=>secret.test(k))){source=u.href;reason=null;}
      }catch{}
      return {title:(e.title||e.getAttribute('aria-label')||'Embedded page').slice(0,200),source_url:source,origin,
        can_open_for_read_only_inspection:!!source,source_withheld_reason:reason};
    });
    const scroll={y:Math.round(scrollY),viewport:innerHeight,page:document.documentElement.scrollHeight,more_below:document.documentElement.scrollHeight-scrollY-innerHeight>200};
    const cappedActions=capped(actions),foundLinks=want?links.filter(wanted).slice(0,20):[];
    // 0.45.7: over 120 controls, the list used to be the first 120 buttons and then links. On microsoft.com the menus alone had
    // more than 120 buttons, so no link was listed and "Sign in" (a link, on screen twice) could not be pressed. Now, in order:
    // what the model asked for and the way out of a pop-up; what is on the screen in the page itself; form fields further down
    // (large headers never push them out); the header and menus that are on the screen, its links first; the rest of the page; then everything
    // else, covered controls last. What the owner sees in a screenshot is what can be pressed. Under the cap: unchanged.
    const wideRest=[];
    const listed=(()=>{
      if(controls.length<=120)return cappedActions.concat(foundLinks,links.filter(l=>!foundLinks.includes(l))).slice(0,120);
      const hits=controls.filter(c=>keep.has(c)).concat(want?controls.filter(c=>wanted(c)&&!keep.has(c)).slice(0,40):[]);
      const reach=c=>!c.covered_by,chrome=c=>!!inChrome.get(c);
      // 0.45.9 (web 0.55.1, DRV-01): 0.45.7's screen order let on-screen LINKS push out the page's own fields and buttons (a form
      // drawn inside shadow DOM is read after the page's links, so 118 navigation links took every place). Now: when the page's
      // buttons and fields fit with room to spare (100 of the 120), all of them are listed and links fill the rest in the 0.45.7
      // order, as before 0.45.7; when they do not (microsoft.com's menus), the 0.45.7 order runs with form fields first.
      const fieldsFirst=actions.length<=100?actions.filter(reach).concat(actions.filter(c=>!reach(c))):controls.filter(c=>isField.get(c)&&reach(c));
      const groups=[hits,fieldsFirst,controls.filter(c=>shownNow.get(c)&&!chrome(c)&&reach(c)),controls.filter(c=>!shownNow.get(c)&&!chrome(c)&&reach(c)&&isField.get(c)),
        controls.filter(c=>shownNow.get(c)&&chrome(c)&&reach(c)&&c.tag==='a'),controls.filter(c=>shownNow.get(c)&&chrome(c)&&reach(c)),   // header links (Sign in, Account, Cart) before menu buttons
controls.filter(c=>!chrome(c)&&reach(c)&&c.tag!=='a'),controls.filter(c=>!chrome(c)&&reach(c)),controls.filter(reach),controls];
      const sel=new Set();
      for(const g of groups){for(const c of g){if(sel.size>=120)break;sel.add(c);}if(sel.size>=120)break;}
      const classic=hits.filter(c=>sel.has(c)).concat(actions.filter(c=>sel.has(c)&&!hits.includes(c)),links.filter(c=>sel.has(c)&&!hits.includes(c))).slice(0,120);
      if(wide>classic.length){const got=new Set(classic);for(const g of groups){for(const c of g){if(wideRest.length>=wide-classic.length)break;if(!got.has(c)){got.add(c);wideRest.push(c);}}}}   // 0.52.0
      return classic;
    })();
    const sent=wideRest.length?listed.concat(wideRest):listed;
    // 0.36.0: the page text used to stop at 12,000 characters with no way to read on. text_offset continues from there.
    // 0.37.0: with a dialog in front, `text` stays the dialog's (it is what can be used). The reads that ask for the whole
    // text (find_text, the server's long read for extraction) get the page behind it as well: it is the same page.
    const behind=!!dialog&&extras&&!projectScope&&(wholeText||Number(textLimit)>12000);
    const dialogText=dialog?textOf(dialog):'';
    const fullText=behind?textOf(document.body):textOf(dialog||main||(projectScope?null:document.body)),textAt=Math.max(0,Math.min(textOffset|0,fullText.length));
    // 0.37.0: text_more on a first read is sent only to a server that asked for the newer fields (see PROTO_EXTRAS).
    const textLim=Math.max(1000,Math.min(Number(textLimit)||12000,240000));
    const textMore=textAt>0||(extras&&fullText.length>textAt+textLim)?{text_more:{total:fullText.length,offset:textAt,next_offset:textAt+textLim<fullText.length?textAt+textLim:null}}:{};
    // 0.46.0 (the platform kits, Dec 3): which business platform drew this page, as ONE WORD OF OUR OWN LIST. Never anything the
    // page wrote: the driver turns the word into a name and a short note of ours (PLATFORMS, below). Signs used: the page's
    // address, the runtime's own globals, its script addresses, its element names and its marker attributes.
    const platformId=(()=>{try{
      const has=k=>{try{return typeof window[k]!=='undefined'&&window[k]!==null;}catch{return false;}};
      const deepHas=(k,m)=>{try{return !!(window[k]&&window[k][m]);}catch{return false;}};
      const q=sel=>{try{return roots.some(r=>r.querySelector&&r.querySelector(sel));}catch{return false;}};
      const host=String(location.hostname||'').toLowerCase(),path=String(location.pathname||'');
      const srcs=Array.from(document.scripts||[]).slice(0,120).map(x=>x.src||'').join(' ');
      const prefixes=new Set();let seen=0;
      for(const r of roots){for(const e of r.querySelectorAll('*')){if(++seen>30000)break;const n=e.localName,i=n.indexOf('-');if(i>0)prefixes.add(n.slice(0,i));}if(seen>30000)break;}
      const on=re=>re.test(host);
      // Salesforce
      if(on(/(^|\.)(login|test)\.salesforce\.com$/)||(on(/\.my\.salesforce\.com$/)&&q('#login_form,#username'))||/^\/_ui\/identity\//.test(path))return 'salesforce.signin';
      if(has('LWR')||/\/webruntime\//.test(srcs)||prefixes.has('webruntime'))return 'salesforce.lwr';
      if(on(/\.lightning\.force\.com$/)||/^\/(lightning|one)\//.test(path)&&(has('$A')||has('Aura')))return 'salesforce.lightning';
      if(has('$A')||has('Aura'))return 'salesforce.aura';
      if(q('input[name="com.salesforce.visualforce.ViewState"]')||on(/(\.vf\.force\.com|\.visualforce\.com|\.visual\.force\.com)$/)||(/^\/apex\//.test(path)&&on(/(^|\.)(force|salesforce|site|salesforce-sites)\.com$/)))return 'salesforce.visualforce';
      if(on(/(^|\.)(salesforce|force|cloudforce|database)\.com$/)&&q('#AppBodyHeader,.bPageTitle,#sidebarDiv,#phHeader'))return 'salesforce.classic';
      if(q('form[action*="demandware.store"],input[name^="dwfrm_"],script[src*="demandware.static"],link[href*="demandware.static"]')||on(/\.demandware\.net$/))return 'salesforce.commerce';
      if(prefixes.has('lightning')||has('lwcRuntimeFlags'))return 'salesforce.lwc';
      // Microsoft
      if(on(/(^|\.)businesscentral\.dynamics\.com$/))return 'microsoft.businesscentral';
      if(on(/\.(operations|cloudax)\.dynamics\.com$/)||has('$dyn'))return 'microsoft.finops';
      if(has('Xrm')||(on(/\.dynamics\.com$/)&&(/main\.aspx/i.test(path)||q('[data-id*="fieldControl"]'))))return 'microsoft.modeldriven';
      if(on(/\.(powerappsportals\.(com|us)|microsoftcrmportals\.com)$/)||q('script[src*="/_portal/"],link[href*="/_portal/"]'))return 'microsoft.powerpages';
      if((on(/(^|\.)apps\.powerapps\.com$/)&&/\/play\//.test(path))||q('#fullscreen-app-host,iframe.player-app-frame')||has('AppMagic'))return 'microsoft.canvas';
      // ServiceNow
      const sn=on(/\.(service-now\.com|servicenowservices\.com)$/);
      if(prefixes.has('macroponent')||q('sn-polaris-layout,sn-canvas-appshell-root')||(sn&&/^\/now\//.test(path)))return 'servicenow.next';
      if(q('sp-page-root,.sp-page-root,[ng-app="sn.$sp"],#sp-nav-bar')||(sn&&/^\/(sp|esc|csm|kb|hrsp)(\/|$)/.test(path)))return 'servicenow.portal';
      if(has('g_form')||has('g_user')||has('GlideRecord')||q('#gsft_main')||(sn&&/\.do$/.test(path)))return 'servicenow.classic';
      // SAP
      if(on(/\.(successfactors\.(com|eu)|sapsf\.(com|eu|cn))$/))return 'sap.successfactors';
      if(on(/\.concursolutions\.com$/))return 'sap.concur';
      if(on(/\.ariba\.com$/))return 'sap.ariba';
      if(/\/sap\/bc\/gui\/sap\/its\/webgui/i.test(path)||q('#webguiPage0,.lsPage,[ct="PAGE"]'))return 'sap.webgui';
      if(deepHas('sap','ushell')||q('#shell-header,#shell-hdr,.sapUshellShell,.sapUshellShellHead'))return 'sap.fiori';
      if(deepHas('sap','ui')||q('#sap-ui-static,#sap-ui-bootstrap,[data-sap-ui],[data-sap-ui-area]'))return 'sap.ui5';
      if(prefixes.has('ui5'))return 'sap.webcomponents';
      // Oracle
      if(on(/\.netsuite\.com$/)||has('nlapiGetContext')||has('nsDefaultContextObj'))return 'oracle.netsuite';
      if(has('AdfPage')||q('[id^="pt1:"],form[action*="/faces/"]')&&on(/\.oraclecloud\.com$/))return 'oracle.fusion';
      if(q('#ptifrmtgtframe,#win0divPAGECONTAINER,form[name^="win0"]')||has('PTBreadcrumb'))return 'oracle.peoplesoft';
      if(prefixes.has('oj')||deepHas('oj','Logger'))return 'oracle.jet';
      // Low-code platforms
      if(has('OutSystems')||q('#reactContainer')&&/\/scripts\/OutSystems/i.test(srcs))return 'outsystems.reactive';
      if(has('OsAjax')||q('input[name="__OSVSTATE"]'))return 'outsystems.traditional';
      if(deepHas('mx','session')||deepHas('mx','ui')||/mxclientsystem\//.test(srcs)||q('.mx-page,[class*="mx-name-"]'))return 'mendix';
      if(has('APPIAN')||(/^\/suite\//.test(path)&&(on(/\.(appiancloud\.(com|us)|appian\.com)$/)||q('[class*="---"]'))))return 'appian';
      return '';
    }catch{return '';}})();
    const shadowKind=!roots.some(r=>r!==document&&r.host)?'':anyNative&&roots.some(r=>r!==document&&r.host&&r.synthetic===true)?'mixed':anyNative?'native':'synthetic';
    return {...(platformId?{_platform:platformId,_shadow:shadowKind}:{}),url:location.href,title:document.title.slice(0,300),scroll,...textMore,...(overlays.length?{overlays}:{}),...(wholeText?{_full:fullText.slice(0,3000000),_behind:behind}:{}),
      ...(dialog&&extras?{dialog_open:{label:(dialog.getAttribute('aria-label')||dialogText).replace(/\s+/g,' ').trim().slice(0,100),chars:dialogText.length,
        note:'A dialog is in front of the page: the controls listed are the dialog\'s, and text is the dialog\'s. scroll=all, find_text and web_browser_extract also read the page behind it. To use the page itself, close the dialog first (that is a click).'}}:{}),new_refs:REG.gen>1?newRefs.slice(0,60):[],text:fullText.slice(textAt,textAt+textLim),controls:sent,...(wide?{listed:listed.length}:{}),form_gaps:gaps,controls_truncated:actions.length>sent.filter(c=>c.tag!=='a').length,navigation_truncated:links.length>sent.filter(c=>c.tag==='a').length,total_control_count:controls.length,...(want?{find:want,find_matches:actions.filter(wanted).length+links.filter(wanted).length}:{}),
      frame_count:allFrames.length,embedded_frames:embeddedFrames,open_shadow_root_count:roots.length-1,page_errors:errors,page_notices:notices,form_errors:formErrors};
  };
// Phase 6 (0.18.0): frames and shadow roots. Same-origin frames (and frames from origins the task allows) are
// serialized too: their controls get refs f<N>e<i>, a frame-entering selector, frame:{origin,index}, and their text
// follows a |IFRAME origin| line. Open shadow roots were already traversed; their controls now carry in_shadow.
const RUN={frameOrigins:[],input:null,extras:false,wholeText:false,textLimit:12000,fullText:null,frameTexts:[],frames:new Map(),page:null,busy:0,letGo:false};
async function elementPath(handle){
  return handle.evaluate(e=>{const parts=[];let x=e;while(x&&x.parentElement){const sib=Array.from(x.parentElement.children).filter(s=>s.localName===x.localName);parts.unshift(CSS.escape(x.localName)+':nth-of-type('+(sib.indexOf(x)+1)+')');x=x.parentElement;}
    return (x?CSS.escape(x.localName)+' > ':'')+parts.join(' > ');});
}
async function inlineFrames(page,result,{frameOrigins=[],boxes=false}={}){
  const main=page.mainFrame();let mainOrigin;try{mainOrigin=new URL(main.url()).origin;}catch{return;}
  const prefix=new Map([[main,'']]),offset=new Map([[main,[0,0]]]);let n=0;const inlined=[];
  // 0.52.0: in a wide read the frames join the classic list as before; what no longer fits it goes after it, before the page's other controls
  const isWide=Number.isInteger(result.listed),mainList=isWide?result.controls.slice(0,result.listed):result.controls,wideRest=isWide?result.controls.slice(result.listed):[];
  const actions=mainList.filter(c=>c.tag!=='a'),links=mainList.filter(c=>c.tag==='a'),fActions=[],fLinks=[];
  for(const frame of page.frames()){
    if(frame===main||n>=4||!prefix.has(frame.parentFrame()))continue;
    let depth=0;for(let f=frame;f.parentFrame();f=f.parentFrame())depth++;if(depth>2)continue;
    const url=frame.url();let origin;try{origin=new URL(url).origin;}catch{continue;}
    const inherits=/^about:(blank|srcdoc)/.test(url);
    const ok=inherits||origin===mainOrigin||frameOrigins.includes(origin)||(RUN.input&&inScope(RUN.input,url));
    if(!ok)continue;
    try{
      const el=await frame.frameElement();const box=await el.boundingBox();if(!box||box.width<20||box.height<20)continue;
      const sel=prefix.get(frame.parentFrame())+(await elementPath(el))+' >> internal:control=enter-frame >> ';
      const sub=await frame.evaluate(SERIALIZE,{query:CONTROL_QUERY,projectScope:false,projectPreview:false,boxes,extras:!!RUN.extras,wholeText:!!RUN.wholeText,longValues:!!RUN.longValues,find:typeof RUN.find==='string'?RUN.find.slice(0,80):'',scripted:RUN.input?.scripted!==false});
      n++;prefix.set(frame,sel);RUN.frames.set(n,frame);const base=offset.get(frame.parentFrame())||[0,0],at=[base[0]+box.x,base[1]+box.y];offset.set(frame,at);
      const tag='f'+n,shown=inherits?mainOrigin:origin;
      if(typeof sub._full==='string'){RUN.frameTexts.push({origin:shown,text:sub._full});delete sub._full;delete sub._behind;}
      delete sub.dialog_open;
      if(sub.overlays){for(const o of sub.overlays){o.id=tag+o.id;o.dismiss_refs=(o.dismiss_refs||[]).map(r=>tag+r);o.frame=shown;}result.overlays=(result.overlays||[]).concat(sub.overlays).slice(0,8);}
      for(const c of sub.controls){if(c.covered_by)c.covered_by=tag+c.covered_by;c.ref=tag+c.ref;c.stable_id=tag+':'+c.stable_id;c.selector=sel+c.selector;c.frame={origin:shown,index:n};if(c.box)c.box=[Math.round(c.box[0]+at[0]),Math.round(c.box[1]+at[1]),c.box[2],c.box[3]];(c.tag==='a'?fLinks:fActions).push(c);}
      result.new_refs=(result.new_refs||[]).concat((sub.new_refs||[]).map(r=>tag+r)).slice(0,60);
      if(sub.text)result.text=(result.text+'\n|IFRAME '+shown+'|\n'+sub.text.slice(0,3000)).slice(0,15000);
      result.page_errors=result.page_errors.concat(sub.page_errors.map(x=>'['+shown+'] '+x)).slice(0,10);
      result.page_notices=(result.page_notices||[]).concat((sub.page_notices||[]).map(x=>'['+shown+'] '+x)).slice(0,10);
      result.form_gaps=(result.form_gaps||[]).concat((sub.form_gaps||[]).map(g=>({...g,frame:shown}))).slice(0,10);
      inlined.push({index:n,origin:shown,controls:sub.controls.length});
    }catch{/* a frame that navigates away mid-read is skipped */}
  }
  if(!inlined.length)return;
  const all=actions.concat(fActions),cappedActions=all.slice(0,120);
  if(isWide){
    const classic=cappedActions.concat(links,fLinks).slice(0,120),got=new Set(classic),over=all.concat(links,fLinks).filter(c=>!got.has(c));
    result.controls=classic.concat(over,wideRest).slice(0,WIDE_MAX);result.listed=classic.length;
    if(over.length+wideRest.length+classic.length>WIDE_MAX){if(over.concat(wideRest).slice(WIDE_MAX-classic.length).some(c=>c.tag!=='a'))result.controls_truncated=true;else result.navigation_truncated=true;}
    result.inlined_frames=inlined;return;
  }
  if(all.length>120)result.controls_truncated=true;
  result.controls=cappedActions.concat(links,fLinks).slice(0,120);
  if(links.length+fLinks.length+cappedActions.length>120)result.navigation_truncated=true;
  result.inlined_frames=inlined;
}
// ---------- 0.41.0 / worker 1.7.6 (Nov 27 2026, a phone bill on the PC): PDF documents a site opens ----------
// A PDF has no page text and no controls. A bill shown in Chrome's own viewer read as an empty page, and one opened in a
// second tab was never looked at: only "the first tab" was read, and after a reconnect the first tab in Chrome's list could
// even be the PDF. Now the task's tab is the one no other tab opened, and a PDF tab it opened is its document tab. A read
// returns the document's text in place of the page text, with the page's own controls, so the page can still be used. The
// bytes come from the browser itself (its cache when it has them; otherwise it asks the site once more, as a reload would)
// and are turned into text on this machine by pdf.js in a child process with a time limit. Nothing is written to disk and
// no file leaves the machine: only the text travels, like any page text. Any step on the page closes its document tabs first.
// 0.53.0: the hands. Not edited here: the source is integrations/browser-worker/hands.cjs (bundle.py --hands copies it in).
const HANDS=(()=>{const module={exports:{}};
/* hands:begin (integrations/browser-worker/hands.cjs) */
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
/* hands:end */
return module.exports;})();
const PDF_MAX=20*1024*1024,PDF_CHARS=600000,PDF_PAGES=200;
const PDF_BYTES=async max=>{
  try{
    const r=await fetch(location.href,{credentials:'include',cache:'force-cache'});
    if(!r.ok)return {error:'http_'+r.status};
    const buf=new Uint8Array(await r.arrayBuffer());
    if(buf.length>max)return {error:'too_large',bytes:buf.length};
    let at=-1;for(let i=0;i<Math.min(buf.length-4,1024);i++)if(buf[i]===0x25&&buf[i+1]===0x50&&buf[i+2]===0x44&&buf[i+3]===0x46){at=i;break;}
    if(at<0)return {error:'not_a_pdf'};
    let s='';for(let i=0;i<buf.length;i+=0x8000)s+=String.fromCharCode.apply(null,buf.subarray(i,i+0x8000));
    return {b64:btoa(s),bytes:buf.length};
  }catch(e){return {error:'fetch_failed'};}
};
// The child process: PDF bytes on stdin, {pages,read,title,text:[one string per page]} on stdout. Lines are rebuilt from the
// position of each run of text (a bill is a table: the amount belongs on the line of its label), wide gaps kept as four spaces.
const PDF_EXTRACT=`
  console.log=console.warn=console.info=console.error=()=>{};   // pdf.js announces a missing canvas on stdout; only the answer goes there
  const chunks=[];for await(const c of process.stdin)chunks.push(c);
  const data=new Uint8Array(Buffer.concat(chunks));
  const {getDocument}=await import(process.argv[1]);
  const doc=await getDocument({data,isEvalSupported:false,disableFontFace:true,useSystemFonts:false,verbosity:0,stopAtErrors:false}).promise;
  const max=Math.min(doc.numPages,${PDF_PAGES}),out=[];let chars=0,title='';
  try{const m=await doc.getMetadata();title=String(m&&m.info&&m.info.Title||'').replace(/\\s+/g,' ').trim().slice(0,120);}catch{}
  for(let n=1;n<=max&&chars<${PDF_CHARS};n++){
    const page=await doc.getPage(n),tc=await page.getTextContent();
    const items=tc.items.filter(i=>typeof i.str==='string'&&i.str.trim()).map(i=>({s:i.str,x:i.transform[4],y:i.transform[5],w:i.width||0,h:Math.abs(i.height||i.transform[3]||10)||10}));
    items.sort((a,b)=>b.y-a.y||a.x-b.x);
    const lines=[];
    for(const it of items){const L=lines[lines.length-1];if(L&&Math.abs(L.y-it.y)<=Math.max(2,Math.min(L.h,it.h)*0.5))L.items.push(it);else lines.push({y:it.y,h:it.h,items:[it]});}
    let text=lines.map(L=>{L.items.sort((a,b)=>a.x-b.x);let s='',end=null;
      for(const it of L.items){if(end!==null){const gap=it.x-end;s+=gap>it.h*2.5?'    ':gap>it.h*0.15&&!/\\s$/.test(s)&&!/^\\s/.test(it.s)?' ':'';}s+=it.s;end=it.x+it.w;}
      return s.replace(/\\s+$/,'');}).join('\\n');
    if(chars+text.length>${PDF_CHARS})text=text.slice(0,${PDF_CHARS}-chars);
    out.push(text);chars+=text.length;page.cleanup();
  }
  process.stdout.write('\\n@@PDF@@'+JSON.stringify({pages:doc.numPages,read:out.length,title,text:out}),()=>process.exit(0));
`;
function pdfLib(){
  const path=require('node:path'),base=process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core';
  const lib=path.join(path.dirname(base),'pdfjs-dist','legacy','build','pdf.mjs');
  return require('node:fs').existsSync(lib)?lib:null;
}
function pdfText(bytes,lib,ms=25000){
  return new Promise(resolve=>{
    let done=false,out=[],size=0;const finish=v=>{if(!done){done=true;clearTimeout(timer);resolve(v);}};
    let child;try{child=require('node:child_process').spawn(process.execPath,['--input-type=module','-e',PDF_EXTRACT,require('node:url').pathToFileURL(lib).href],{stdio:['pipe','pipe','ignore'],env:{PATH:process.env.PATH||''}});}
    catch{return finish({error:'reader_failed'});}
    const timer=setTimeout(()=>{try{child.kill('SIGKILL');}catch{}finish({error:'reader_timeout'});},ms);
    child.on('error',()=>finish({error:'reader_failed'}));
    child.stdout.on('data',d=>{size+=d.length;if(size>4*PDF_CHARS+100000){try{child.kill('SIGKILL');}catch{}return finish({error:'reader_failed'});}out.push(d);});
    child.on('close',()=>{try{const all=Buffer.concat(out).toString('utf8'),v=JSON.parse(all.slice(all.lastIndexOf('\n@@PDF@@')+8));
      if(!v||!Array.isArray(v.text)||!Number.isInteger(v.pages))return finish({error:'reader_failed'});finish(v);}catch{finish({error:'reader_failed'});}});
    child.stdin.on('error',()=>{});child.stdin.end(bytes);
  });
}
async function tabInfo(p){
  try{const s=await p.context().newCDPSession(p);
    try{const r=await within(s.send('Target.getTargetInfo'),3000);return r&&r!=='timeout'&&r.targetInfo||{};}finally{await s.detach().catch(()=>{});}}
  catch{return {};}
}
// The task's tab: the first one that no other open tab opened. With one tab open nothing is asked of Chrome.
async function mainPage(context){
  // 0.50.0: the window Chrome itself opens when Google wants to see the owner after a pick in Chrome's account box has no opener, so it
  // counted as a tab of its own and could be taken for the task's page. While another website is open, it never is.
  const live=context.pages().filter(p=>!p.isClosed()),sites=live.filter(p=>/^https?:/.test(p.url())&&originOfUrl(p.url())!==googleIdp());
  const pages=sites.length?live.filter(p=>originOfUrl(p.url())!==googleIdp()):live;if(pages.length<2)return pages[0]||null;
  const infos=await Promise.all(pages.map(tabInfo)),ids=new Set(infos.map(i=>i.targetId).filter(Boolean));
  return pages.find((p,i)=>!infos[i].openerId||!ids.has(infos[i].openerId))||pages[0];
}
const isPdfTab=p=>p.evaluate(()=>document.contentType).then(t=>t==='application/pdf',()=>false);
// The PDF tabs this page opened (a link with target=_blank, window.open, also from memory as a blob: address), oldest first.
async function docTabs(page){
  let pages;try{pages=page.context().pages().filter(p=>p!==page&&!p.isClosed());}catch{return [];}
  if(!pages.length)return [];
  const me=(await tabInfo(page)).targetId;if(!me)return [];
  const out=[];for(const p of pages){if((await tabInfo(p)).openerId===me&&await isPdfTab(p))out.push(p);}
  return out;
}
async function pdfFrame(page){
  const main=page.mainFrame();let origin;try{origin=new URL(main.url()).origin;}catch{return null;}
  const kids=page.frames().filter(f=>f.parentFrame()===main&&/^(https?|blob):/.test(f.url())).slice(0,8);
  for(const f of kids){
    let o;try{o=new URL(f.url().replace(/^blob:/,'')).origin;}catch{continue;}
    if(o!==origin&&!(RUN.input&&inScope(RUN.input,f.url().replace(/^blob:/,''))))continue;
    if(await within(isPdfTab(f),1500)===true)return f;
  }
  return null;
}
async function closeDocTabs(page){let n=0;for(const t of await docTabs(page)){await t.close().catch(()=>{});n++;}return n;}
async function readDoc(tab){
  const url=tab.url();let name='';
  if(!/^blob:/.test(url)){try{name=decodeURIComponent(new URL(url).pathname.split('/').filter(Boolean).pop()||'').slice(0,120);}catch{}}
  const lib=pdfLib();if(!lib)return {error:'no_reader',name};
  const got=await tab.evaluate(PDF_BYTES,PDF_MAX).catch(()=>({error:'fetch_failed'}));
  if(!got||got.error)return {error:got&&got.error||'fetch_failed',name};
  const out=await pdfText(Buffer.from(got.b64,'base64'),lib);
  if(out.error)return {error:out.error,name};
  const solid=out.text.reduce((n,t)=>n+t.replace(/\s/g,'').length,0);
  if(solid<25*Math.max(1,out.read))return {error:'no_text_layer',name:out.title||name,pages:out.pages};
  const text=out.text.map((t,i)=>'--- page '+(i+1)+' of '+out.pages+' ---\n'+t).join('\n\n');
  return {name:out.title||name,pages:out.pages,read:out.read,text,cut:out.read<out.pages||text.length>=PDF_CHARS};
}
// 0.57.3 (B9, Dec 10 Leaveco leave "Designation Notice.pdf"): a file the site sends as a download. While this driver is connected,
// Chrome hands downloads to it (a temporary folder removed when the step ends), so each one is read here and a copy kept in this
// machine's Downloads folder (never over a file of the same name), as Chrome would have kept it.
// 0.51.0 (web 0.59.15, Dec 27, a document open on a website was wanted in the library): until then only
// the text travelled, so the server had nothing to put into the library or the chat. Now the server names a place in its inbox for each
// file (download_to) and the file itself goes along, up to DL_SEND bytes for all files of a step (the library keeps 25 MB a file).
const DL_MAX=3,DL_CHARS=60000,DL_SEND=24*1024*1024,TEXT_FILE=/\.(txt|csv|tsv|json|xml|html?|md|ics|vcf)$/i;
function keepPath(name){
  const os=require('node:os'),path=require('node:path'),fs=require('node:fs');
  // On the PC (WSL), Chrome runs inside Linux; the Windows Downloads folder of the same user is used when Linux has none.
  let user='';try{user=os.userInfo().username;}catch{}
  const dir=[path.join(os.homedir(),'Downloads'),user&&'/mnt/c/Users/'+user+'/Downloads'].find(d=>d&&fs.existsSync(d));if(!dir)return null;
  const clean=String(name||'download').replace(/[\/\\:*?"<>|\x00-\x1f]/g,'_').replace(/^\.+/,'').slice(0,120)||'download';
  const ext=path.extname(clean),stem=clean.slice(0,clean.length-ext.length);
  for(let i=0;i<100;i++){const p=path.join(dir,i?stem+' ('+i+')'+ext:clean);if(!fs.existsSync(p))return p;}
  return null;
}
async function readDownloads(list,{deadline=Date.now()+30000,keep=true,to=[]}={}){
  const fs=require('node:fs'),out=[];let room=DL_SEND;
  for(const [n,d] of list.slice(0,DL_MAX).entries()){
    const doc={name:String(d.suggestedFilename()||'download').slice(0,120)};out.push(doc);
    const left=Math.max(2000,Math.min(20000,deadline-Date.now()-8000));
    let p=await within(d.path().catch(()=>null),left);
    if(!p||p==='timeout'){doc.error=p==='timeout'?'not_finished':'download_failed';continue;}
    let buf=null;try{const st=fs.statSync(p);doc.bytes=st.size;if(st.size>PDF_MAX)doc.error='too_large';else buf=fs.readFileSync(p);}catch{doc.error='download_failed';}
    if(keep){const target=keepPath(doc.name);if(target){try{fs.copyFileSync(p,target,fs.constants.COPYFILE_EXCL);doc.saved=require('node:path').basename(target);}catch{}}}
    const slot=inboxPath(Array.isArray(to)?to[n]:null,'.bin');
    if(slot&&doc.bytes){
      if(doc.bytes>room)doc.not_sent='too_large';
      else try{fs.writeFileSync(slot,buf||fs.readFileSync(p),{mode:0o640});room-=doc.bytes;doc.slot=n;}catch{doc.not_sent='failed';}
    }
    if(!buf)continue;
    let at=-1;for(let i=0;i<Math.min(buf.length-4,1024);i++)if(buf[i]===0x25&&buf[i+1]===0x50&&buf[i+2]===0x44&&buf[i+3]===0x46){at=i;break;}
    if(at>=0){
      const lib=pdfLib();if(!lib){doc.error='no_reader';continue;}
      const r=await pdfText(buf,lib);if(r.error){doc.error=r.error;continue;}
      const solid=r.text.reduce((n,t)=>n+t.replace(/\s/g,'').length,0);doc.pages=r.pages;
      if(solid<25*Math.max(1,r.read)){doc.error='no_text_layer';continue;}
      doc.read=r.read;doc.text=r.text.map((t,i)=>'--- page '+(i+1)+' of '+r.pages+' ---\n'+t).join('\n\n');doc.cut=r.read<r.pages;
    }else if(TEXT_FILE.test(doc.name)&&!buf.subarray(0,2048).includes(0)){doc.text=buf.toString('utf8');}
    else doc.error='not_text';
  }
  return out;
}
const DL_WHY={not_finished:'it had not finished downloading when the step ended',download_failed:'the download failed',not_text:'it is not a PDF or a text file'};
function downloadText(docs,names){
  let left=DL_CHARS;const parts=[];
  for(const d of docs){
    const q='"'+d.name+'"',kept=d.saved?' A copy is in the Downloads folder on this machine as "'+d.saved+'".':'';
    if(d.error){parts.push('[This step downloaded '+q+(d.pages?' ('+d.pages+' pages)':'')+' but its text could not be read: '+(DL_WHY[d.error]||PDF_WHY[d.error]||'it could not be read')+'.'+kept+(d.saved?' The owner can open it there.':'')+']');continue;}
    const text=d.text.length>left?d.text.slice(0,left):d.text;left-=text.length;
    parts.push('[This step downloaded '+q+(d.pages?', '+d.pages+' page'+(d.pages===1?'':'s')+(d.cut?' (only the first '+d.read+' read)':''):'')+'. Its text follows'+(text.length<d.text.length?' (the first '+text.length+' characters)':'')+'; the page itself follows after it.'+kept+']\n'+text);
  }
  if(names.length>docs.length)parts.push('[Also downloaded, not read (only '+DL_MAX+' files are read per step): '+names.slice(docs.length).map(n=>'"'+n+'"').join(', ')+'.]');
  return parts.join('\n\n')+'\n\n--- the page ---';
}
const PDF_WHY={no_reader:'the PDF reader is not installed on this machine (install the current browser worker)',too_large:'the file is larger than 20 MB',
  no_text_layer:'it is a scan with no text layer, and scans cannot be read on this machine yet',reader_timeout:'reading it took too long',reader_failed:'the file could not be parsed',
  not_a_pdf:'the site did not give the file a second time',fetch_failed:'the site did not give the file a second time'};
// Puts the document where the page text goes, in the same windows a long page uses (text_offset, text_more, find_text).
function applyDoc(result,doc,{own,frame=false,more=0,textOffset=0,extras=false}){
  const q=doc.name?' "'+doc.name+'"':'',where=own?'in this tab':frame?'in a frame on this page':'in another tab, opened by this page';
  let head,full;
  if(doc.error){
    head='[A PDF document'+q+' is open '+where+(doc.pages?' ('+doc.pages+' pages)':'')+' but its text could not be read: '+(PDF_WHY[doc.error]||(/^http_/.test(doc.error)?PDF_WHY.fetch_failed:'it could not be read'))+'.'+(own?'':' The page text follows.')+']';
    full=own?head:head+'\n\n'+String(result.text||'');
  }else{
    head='[PDF document'+q+', '+doc.pages+' page'+(doc.pages===1?'':'s')+(doc.cut?' (only the first '+doc.read+' page'+(doc.read===1?'':'s')+' or '+PDF_CHARS+' characters were read)':'')+', open '+where+'. '
      +(own?'This tab shows the document itself. Its text follows. To go back to the site, open the previous address.'
           :frame?'Its text follows in place of the page text. The page\'s controls are listed as usual.'
           :'Its text follows in place of the page text. The page behind it is unchanged and its controls are listed as usual. Any click or navigation on the page closes the document.')
      +(more>0?' '+more+' older document tab'+(more===1?' is':'s are')+' also open.':'')+']';
    full=head+'\n\n'+doc.text;
  }
  const lim=Math.max(1000,Math.min(Number(extras?RUN.textLimit:12000)||12000,240000));
  const at=Math.max(0,Math.min(Number.isInteger(textOffset)&&textOffset>0?textOffset:0,full.length));
  result.text=full.slice(at,at+lim);delete result.text_more;
  if(at>0||(extras&&full.length>at+lim))result.text_more={total:full.length,offset:at,next_offset:at+lim<full.length?at+lim:null};
  if(own)result.title=('PDF'+(doc.name?': '+doc.name:' document')).slice(0,300);
  if(RUN.wholeText){RUN.fullText=full;RUN.fullBehind=false;}
  RUN.doc=true;
}
// ---------------------------------------------------------------------------------------------------------------------------
// 0.44.0 (Stage 3, Nov 28): hour grids.
//
// ShiftLog "Log My Work Hours" (read live Nov 28, claude/PROCURATOR_SHIFTLOG_WORK_HOURS_GRID_STRUCTURE_2026-11-28.md):
// each time slot is a read-only text box with no label and no text, followed by a hidden box that holds the slot's whole state:
//     [@PE@]YYYY-M-D-H-m-s-ms|OriginalColour[|NewColour|flag|WorkTypeId[|HospitalId]]
// The month counts from zero, "@PE@" marks a saved entry, more than two parts mean an entry that is entered and not yet saved.
// Colour never names a work type (two types share one colour); the id does. A person picks a work type, then drags or
// shift+clicks a range inside one day; nothing is sent until Save.
//
// Before: the 168 cells were 168 unnamed text boxes of a 400-field form ("too large to review"), and the coloured cells could
// not be read as times. This module:
//   READ_GRIDS   (runs in the page)  reads every such grid into days, slots, work types and entries (saved / new), from the
//                page's own data. No screenshot, no colour guessing. It marks slots and work-type links for the driver.
//   fillHours    (driver)            enters one range the way a person does (the work type, then click or shift+click), reads
//                the grid again, and answers ok only when exactly the asked slots are new with the asked work type.
//   reviewLines                      the lines of the save card: "Mon Oct 12, 8:00 AM to 11:00 AM, Clinic, 3.0 h (new)".
// The code lives in this file because the driver travels to the home machines as ONE file whose hash must equal the
// server's (grid.cjs re-exports it for the tests).
// It never presses Save, never double-clicks a slot (that opens the page's edit pop-up) and never changes a saved entry.
const GRID=(()=>{
const READ_GRIDS = () => {
  const clean = t => String(t || '').replace(/\s+/g, ' ').trim();
  const VALUE = /^(@\w+@)?(\d{4})-(\d{1,2})-(\d{1,2})-(\d{1,2})-(\d{1,2})(?:-\d+){0,2}\|/;
  for (const a of ['data-procurator-slot', 'data-procurator-gridtype']) for (const e of document.querySelectorAll('[' + a + ']')) e.removeAttribute(a);
  // a slot: a visible read-only text box whose next element is a hidden box holding a date-time state
  const cells = [];
  for (const e of document.querySelectorAll('input[type=text][readonly], input[readonly]:not([type])')) {
    const h = e.nextElementSibling;
    if (!h || h.tagName !== 'INPUT' || h.type !== 'hidden' || !VALUE.test(h.value)) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 3 || r.height < 3) continue;
    cells.push({ e, h });
  }
  if (cells.length < 12) return [];
  const byRoot = new Map();
  for (const c of cells) { const root = c.e.closest('table,[role=grid]') || document.body; if (!byRoot.has(root)) byRoot.set(root, []); byRoot.get(root).push(c); }
  const grids = [];
  for (const [root, list] of byRoot) {
    if (list.length < 12) continue;
    // Does the month count from zero? The grid's own day labels ("Mon 10/5") decide; without them the dates are not trusted.
    const labels = new Map();
    for (const el of root.querySelectorAll('td,th,span,div,label')) { if (el.children.length > 2) continue; const m = clean(el.textContent).match(/^([A-Za-z]{3,9})?\s*(\d{1,2})\/(\d{1,2})$/); if (m) labels.set(Number(m[2]) + '/' + Number(m[3]), clean(el.textContent)); }
    const raw = list.map(c => { const m = c.h.value.match(VALUE); return { c, saved: !!m[1], y: +m[2], mo: +m[3], d: +m[4], hh: +m[5], mm: +m[6] }; });
    const hits = base => new Set(raw.filter(x => labels.has((x.mo + base) + '/' + x.d)).map(x => x.mo + '-' + x.d)).size;
    const zero = hits(1), one = hits(0);
    const base = zero > one ? 1 : one > zero ? 0 : null;
    const verified = base !== null;
    const add = base === null ? 1 : base;
    const pad = n => String(n).padStart(2, '0');
    const slots = raw.map(x => { const parts = x.c.h.value.split('|'); const date = x.y + '-' + pad(x.mo + add) + '-' + pad(x.d), time = pad(x.hh) + ':' + pad(x.mm);
      return { e: x.c.e, date, time, min: x.hh * 60 + x.mm, saved: x.saved || /existing/i.test(x.c.e.className), pending: parts.length > 2, typeId: parts.length > 4 ? clean(parts[4]) : '',
        logId: x.c.e.getAttribute('dhlogid') || '', desc: clean(String(x.c.e.getAttribute('desc') || '').replace(/<[^>]+>/g, ' ')), label: labels.get((x.mo + add) + '/' + x.d) || '' }; });
    for (const s of slots) s.e.setAttribute('data-procurator-slot', s.date + 'T' + s.time);
    const dates = [...new Set(slots.map(s => s.date))].sort();
    let step = 0;
    for (const d of dates) { const t = slots.filter(s => s.date === d).map(s => s.min).sort((a, b) => a - b); for (let i = 1; i < t.length; i++) { const g = t[i] - t[i - 1]; if (g > 0 && (!step || g < step)) step = g; } }
    if (!step) step = 60;
    // work types: the page's own list. Each link says name, id and colour in its action.
    const types = [];
    for (const a of document.querySelectorAll('a[onclick],td[onclick],li[onclick],button[onclick]')) {
      const m = String(a.getAttribute('onclick') || '').match(/\(\s*'((?:[^'\\]|\\.)*)'\s*,\s*(-?\d+)\s*,\s*'([^']*)'/);
      if (!m || !clean(a.textContent)) continue;
      const id = m[2]; if (types.some(t => t.id === id)) continue;
      a.setAttribute('data-procurator-gridtype', id);
      types.push({ id, name: clean(a.textContent).slice(0, 80) });
    }
    const typeName = id => (types.find(t => t.id === id) || {}).name || '';
    const fmt = min => { const h = Math.floor(min / 60) % 24, m = min % 60; return (h % 12 || 12) + ':' + pad(m) + ' ' + (h < 12 ? 'AM' : 'PM'); };
    const entries = [];
    for (const d of dates) {
      const day = slots.filter(s => s.date === d).sort((a, b) => a.min - b.min);
      let cur = null;
      const close = () => { if (cur) { entries.push({ date: d, from: fmt(cur.from), to: fmt(cur.to), from_min: cur.from, to_min: cur.to, hours: Math.round((cur.to - cur.from) / 6) / 10, type: cur.type, state: cur.state }); cur = null; } };
      for (const s of day) {
        const state = s.pending ? 'new' : s.saved ? 'saved' : '';
        if (!state) { close(); continue; }
        const key = state === 'new' ? 'n:' + s.typeId : 's:' + (s.logId || s.desc);
        const type = state === 'new' ? (typeName(s.typeId) || 'work type ' + s.typeId) : ((s.desc.match(/^(.*?)\s+from\s+\d/i) || [])[1] || s.desc || 'saved entry').slice(0, 80);
        if (cur && cur.key === key && cur.to === s.min) cur.to = s.min + step;
        else { close(); cur = { key, from: s.min, to: s.min + step, type, state }; }
      }
      close();
    }
    const sum = st => Math.round(entries.filter(e => e.state === st).reduce((n, e) => n + e.hours, 0) * 10) / 10;
    const around = clean((root.parentElement && root.parentElement.parentElement || root).textContent);
    const pageTotal = (around.match(/Total\s+Hrs\.?:?\s*([\d.]+)/i) || [])[1];
    const cur = document.getElementById('CurrentSelectionDiv');
    grids.push({ kind: 'hours', slot_minutes: step, dates_verified: verified,
      days: dates.map(d => ({ date: d, label: (slots.find(s => s.date === d) || {}).label || '', first: fmt(Math.min(...slots.filter(s => s.date === d).map(s => s.min))), last: fmt(Math.max(...slots.filter(s => s.date === d).map(s => s.min)) + step) })),
      types, entries, saved_hours: sum('saved'), new_hours: sum('new'), page_total: pageTotal === undefined ? null : Number(pageTotal),
      selected_type: cur ? clean(cur.textContent).replace(/^Current Selection:?\s*/i, '').slice(0, 80) : '' });
  }
  return grids;
};

const readGrids = async page => { try { return await page.evaluate(READ_GRIDS); } catch { return []; } };
const DAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'], MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const dayWords = date => { const [y, m, d] = date.split('-').map(Number); const w = new Date(Date.UTC(y, m - 1, d)).getUTCDay(); return `${DAY[w]} ${MON[m - 1]} ${d}`; };
// The lines of a review: what is new, and optionally what is already saved.
function reviewLines(grid, { saved = false } = {}) {
  return (grid?.entries || []).filter(e => e.state === 'new' || saved).map(e => `${dayWords(e.date)}, ${e.from} to ${e.to}, ${e.type}, ${e.hours.toFixed(1)} h (${e.state})`);
}
// "8", "8:30", "8am", "1 pm", "13:00" -> minutes after midnight
function minutesOf(t) {
  const m = String(t ?? '').trim().toLowerCase().match(/^(\d{1,2})(?::(\d{2}))?\s*(am|pm|a|p)?$/);
  if (!m) return null;
  let h = Number(m[1]); const mm = Number(m[2] || 0);
  if (m[3]) { if (h < 1 || h > 12) return null; h = (h % 12) + (m[3][0] === 'p' ? 12 : 0); }
  if (h > 24 || mm > 59 || (h === 24 && mm)) return null;
  return h * 60 + mm;
}
const pad = n => String(n).padStart(2, '0');
const slotKey = (date, min) => `${date}T${pad(Math.floor(min / 60))}:${pad(min % 60)}`;
const sleep = ms => new Promise(r => setTimeout(r, ms));

// Enter one range inside one day. Answers {status:'ok'|'refused'|'failed', reason, entered, grid, lines}.
async function fillHours(page, { date, from, to, type } = {}) {
  const refuse = (reason, more = {}) => ({ status: 'refused', reason, ...more });
  let grids = await readGrids(page);
  if (grids.length !== 1) return refuse(grids.length ? 'more_than_one_grid' : 'no_hour_grid');
  let g = grids[0];
  if (!g.dates_verified) return refuse('grid_dates_not_verified');      // the grid's own day labels could not confirm how it counts months
  const day = g.days.find(d => d.date === date);
  if (!day) return refuse('day_not_on_this_week', { days: g.days.map(d => d.date) });
  const a = minutesOf(from), b = minutesOf(to);
  if (a === null || b === null || b <= a) return refuse('bad_time_range');
  if (a % g.slot_minutes || b % g.slot_minutes) return refuse('time_not_on_a_slot', { slot_minutes: g.slot_minutes });
  const want = String(type || '').trim().toLowerCase();
  const exact = g.types.filter(t => t.name.toLowerCase() === want), part = g.types.filter(t => want && t.name.toLowerCase().includes(want));
  const t = exact.length === 1 ? exact[0] : exact.length === 0 && part.length === 1 ? part[0] : null;
  if (!t) return refuse(part.length > 1 ? 'work_type_ambiguous' : 'work_type_not_offered', { types: g.types.map(x => x.name) });
  const keys = []; for (let m = a; m < b; m += g.slot_minutes) keys.push(slotKey(date, m));
  const cell = k => page.locator(`[data-procurator-slot="${k}"]`).first();
  for (const k of keys) if (!(await cell(k).count())) return refuse('slot_not_on_the_grid', { slot: k });
  const clash = g.entries.filter(e => e.date === date && e.from_min < b && e.to_min > a);
  if (clash.some(e => e.state === 'saved')) return refuse('overlaps_a_saved_entry', { lines: reviewLines({ entries: clash }, { saved: true }) });
  if (clash.length) {
    const same = clash.length === 1 && clash[0].state === 'new' && clash[0].type === t.name && clash[0].from_min <= a && clash[0].to_min >= b;
    return same ? { status: 'ok', already: true, entered: null, grid: g, lines: reviewLines(g) } : refuse('overlaps_a_new_entry', { lines: reviewLines({ entries: clash }) });
  }
  const before = new Set(reviewLines(g));
  try {
    await page.locator(`[data-procurator-gridtype="${t.id}"]`).first().click({ timeout: 6000 });
    await sleep(150);
    await cell(keys[0]).scrollIntoViewIfNeeded({ timeout: 4000 }).catch(() => { });
    if (keys.length === 1) await cell(keys[0]).click({ timeout: 6000 });
    else {
      // the page's own range gesture without a drag: shift+click the first slot, shift+click the last
      await cell(keys[0]).click({ modifiers: ['Shift'], timeout: 6000 });
      await sleep(120);
      await cell(keys[keys.length - 1]).scrollIntoViewIfNeeded({ timeout: 4000 }).catch(() => { });
      await cell(keys[keys.length - 1]).click({ modifiers: ['Shift'], timeout: 6000 });
    }
    await sleep(250);
  } catch (e) { return { status: 'failed', reason: 'grid_click_failed', error: String(e?.message || e).slice(0, 160) }; }
  grids = await readGrids(page); g = grids[0];
  if (!g) return { status: 'failed', reason: 'grid_gone_after_click' };
  const after = reviewLines(g), added = after.filter(l => !before.has(l)), lost = [...before].filter(l => !after.includes(l));
  const fmtWant = `${dayWords(date)}, ${fmtMin(a)} to ${fmtMin(b)}, ${t.name}, ${((b - a) / 60).toFixed(1)} h (new)`;
  // exactly the asked range is new, and nothing else changed
  if (added.length === 1 && added[0] === fmtWant && !lost.length) return { status: 'ok', entered: { date, from: fmtMin(a), to: fmtMin(b), hours: (b - a) / 60, type: t.name }, grid: g, lines: after };
  return { status: 'failed', reason: 'grid_changed_differently', wanted: fmtWant, added, lost, grid: g, lines: after };
}
const fmtMin = min => { const h = Math.floor(min / 60) % 24, m = min % 60; return (h % 12 || 12) + ':' + pad(m) + ' ' + (h < 12 ? 'AM' : 'PM'); };
return { READ_GRIDS, readGrids, fillHours, reviewLines, minutesOf, dayWords };
})();
// What a page read says about a grid: the model sees one control with its entries in words, never the cells.
const gridView=g=>({kind:g.kind,days:g.days.map(d=>({date:d.date,label:d.label})),slot_minutes:g.slot_minutes,work_types:g.types.map(t=>t.name),
  entries:GRID.reviewLines(g,{saved:true}).slice(0,80),
  // what is entered and not saved, as data: the server compares it with the entries the task named before a Save card is shown
  new_entries:g.entries.filter(e=>e.state==='new').slice(0,80).map(e=>({date:e.date,from:e.from_min,to:e.to_min,work_type:e.type})),saved_hours:g.saved_hours,new_hours:g.new_hours,page_total:g.page_total,dates_verified:g.dates_verified,
  ...(g.selected_type?{selected_work_type:g.selected_type}:{}),
  note:'An hour grid. Its cells are not listed as controls. Enter a range with web_grid_fill (date, from, to, work_type), one day at a time; it checks the result itself. Entries marked (new) are not saved until the page\'s Save is pressed, which is the one final step.'});
// ---------- 0.46.0: the platform kits ----------
// A page drawn by one of the big business platforms behaves in ways of its own. The reader names the platform with a word from
// this list (it reads the page's address, the runtime's globals, script addresses and element names: see platformId), and the
// read carries the platform's name and a short note OF OURS on how such pages behave. Nothing in name or note comes from a
// page. Each note says only what was seen in a lab against the platform's real page runtime, or what the platform's own
// documentation says; a platform without a lab yet is named and given the facts that hold for its whole stack.
const PLATFORMS={
  'salesforce.signin':['Salesforce sign-in','The sign-in itself is the vault\'s. After the password this site may ask to verify by a code, an authenticator app or a prompt on a phone: that screen is the owner\'s to answer.'],
  'salesforce.lwr':['Salesforce Experience Cloud site (Lightning Web Runtime)','Fields are Lightning components. A typed value counts once the component has registered it: if a button stays disabled after typing, read the page again. A list box opens on a press and its options are then listed as controls of their own. Pages change without reloading: read again after a press.'],
  'salesforce.aura':['Salesforce Experience Cloud site (Aura)','Pages change without reloading and fill in a moment after they appear: read again when a page looks empty. A list box opens on a press and its options are then listed as controls of their own.'],
  'salesforce.lightning':['Salesforce Lightning Experience','A record is changed with Edit and kept with Save; an error is shown at the field and at the top of the form. A list box or a lookup opens on a press or as you type, and its options are then listed as controls of their own. Lists load more rows as they are scrolled.'],
  'salesforce.visualforce':['Salesforce Visualforce page','A server page: a button sends the whole form and the page comes back changed. Wait for it and read again before the next step. An error is written next to its field and at the top of the form.'],
  'salesforce.classic':['Salesforce Classic','Server pages: Save sends the record and the page reloads. A lookup opens a small window to pick from.'],
  'salesforce.commerce':['Salesforce B2C Commerce storefront','A shop: the cart, the checkout and the order are the owner\'s to approve like on any shop.'],
  'salesforce.lwc':['Page built with Salesforce Lightning Web Components','Fields are Lightning components: a typed value counts once the component has registered it; a list box opens on a press and its options are then listed as controls of their own.'],
  'microsoft.modeldriven':['Microsoft Dynamics 365 or Power Apps (model-driven app)','A record form saves with Save, and by itself about half a minute after a change and when it is left. A lookup field is type-ahead: type, wait for the list, pick an entry. Grids load more rows as they are scrolled. Commands are in the bar above the form; less used ones are under its overflow button.'],
  'microsoft.finops':['Microsoft Dynamics 365 Finance and Operations','A record is changed with Edit and kept with Save in the bar above the form. A field with a small arrow opens a lookup list to pick from.'],
  'microsoft.businesscentral':['Microsoft Dynamics 365 Business Central','The app is drawn inside a frame. A page saves as each field is left; there is no Save button. A field with a small arrow or three dots opens a list to pick from.'],
  'microsoft.powerpages':['Microsoft Power Pages site','Server forms: Submit sends the form and the page reloads; multi-step forms go on with Next. A lookup field opens a dialog with a list to pick from.'],
  'microsoft.canvas':['Microsoft Power Apps (canvas app)','The app is drawn inside a frame with controls of its own. When a read lists few controls, take a picture of the page to see it.'],
  'servicenow.next':['ServiceNow (Next Experience)','The classic forms and lists of the product are in a frame inside the shell; workspace pages are drawn by the shell itself. A reference field is type-ahead: type, wait for the list, pick an entry. A record is kept with Submit, Update or Save; leaving a changed form asks first.'],
  'servicenow.classic':['ServiceNow (classic interface)','Server forms: Submit or Update sends the record and the page reloads. A reference field is type-ahead, with a magnifier button that opens a list to pick from. A field marked with a red bar is required.'],
  'servicenow.portal':['ServiceNow Service Portal or Employee Center','A request is a catalog item: its questions are the form\'s fields and Submit, Order Now or Request sends it once. A reference field is type-ahead: type, wait for the list, pick an entry.'],
  'sap.fiori':['SAP Fiori launchpad','Apps open from tiles and the address after # says which one is open. Lists and tables load more rows as they are scrolled or with More. A field with a small button at its end opens a value help dialog to pick from. Pop-ups are drawn at the end of the page.'],
  'sap.ui5':['SAP app (SAPUI5)','Lists and tables load more rows as they are scrolled or with More. A field with a small button at its end opens a value help dialog to pick from. Pop-ups are drawn at the end of the page. Changes are kept with Save, usually in the bar at the bottom.'],
  'sap.webcomponents':['Page built with SAP UI5 Web Components','A list box opens on a press and its options are then listed as controls of their own. Pop-ups are drawn in a layer of their own.'],
  'sap.webgui':['SAP GUI for HTML','A screen of the SAP desktop program drawn in the browser: one screen at a time, sent with Enter or a function key named on the screen. Messages appear in the status line at the bottom.'],
  'sap.successfactors':['SAP SuccessFactors','An employee portal: pages change without reloading. A request (time off, a change to personal data) is sent with Submit or Save.'],
  'sap.concur':['SAP Concur','Travel and expenses: a report or a booking is sent with Submit, which is the owner\'s to approve.'],
  'sap.ariba':['SAP Ariba','Server pages: each press sends the page and it comes back changed. Wait for it and read again before the next step.'],
  'oracle.netsuite':['Oracle NetSuite','Record pages are server forms: Save sends the record and the page reloads. A dropdown is a box of the product\'s own: press it and pick from the list that opens. Sublists are filled line by line with Add or OK.'],
  'oracle.fusion':['Oracle Fusion Cloud Applications','After each entry a part of the page refreshes by itself: wait and read again before the next field. A field with a search icon opens a list or a search dialog to pick from. Changes are kept with Save or Submit at the top.'],
  'oracle.jet':['Oracle app (Redwood, Oracle JET)','A list box opens on a press and its options are then listed as controls of their own. Pages change without reloading: read again after a press.'],
  'oracle.peoplesoft':['Oracle PeopleSoft','Server pages inside a frame: each press sends the page and a part of it comes back changed. Wait for it and read again before the next step. Changes are kept with Save.'],
  'outsystems.reactive':['OutSystems app','Pages change without reloading and lists fill in a moment after they appear: read again when a list looks empty.'],
  'outsystems.traditional':['OutSystems app (server pages)','Each press sends the page and it comes back changed: wait for it and read again before the next step.'],
  'mendix':['Mendix app','Pages change without reloading and fill in a moment after they appear: read again when a page looks empty. A change is usually kept with Save; Cancel or closing the page drops it.'],
  'appian':['Appian site','A form is one step of a process: its button sends the step once and the next screen replaces it. A picker field is type-ahead: type, wait for the list, pick an entry.'],
};
const SHADOW_NOTE={synthetic:'',native:' Its content sits in native shadow DOM.',mixed:' Its content sits partly in native shadow DOM.'};
function platformOf(id,shadow){
  const p=typeof id==='string'&&Object.prototype.hasOwnProperty.call(PLATFORMS,id)?PLATFORMS[id]:null;
  if(!p)return null;
  return {id,name:p[0],note:p[1]+(Object.prototype.hasOwnProperty.call(SHADOW_NOTE,shadow)?SHADOW_NOTE[shadow]:'')};
}
// 0.46.2: the fingerprint of a long box's text (sha256 of its UTF-8, line breaks as the page holds them); the text itself stays here.
function sealLongValues(result){
  for(const c of (result&&Array.isArray(result.controls)?result.controls:[])){
    if(c&&typeof c._value_full==='string'){c.value_sha256=crypto.createHash('sha256').update(c._value_full,'utf8').digest('hex');delete c._value_full;}
  }
  return result;
}
async function snapshot(page,{projectScope=false,projectPreview=false,boxes=false,frameOrigins=RUN.frameOrigins,find=RUN.input?.find,textOffset=RUN.input?.operation==='snapshot'?RUN.input?.text_offset:0}={}) {
  const extras=!!RUN.extras&&!projectScope;
  RUN.frameTexts=[];RUN.fullText=null;RUN.frames=new Map();RUN.doc=false;RUN.find=typeof find==='string'?find:'';
  // 0.44.0: an hour grid is read first: its cells are marked and left out of the control list below, and the grid is one entry.
  // 0.45.8 (web 0.55.0, release 4.2): a LIGHT read, asked for by the server after a read that did not complete on a heavy page,
  // leaves out the slow parts: embedded frames are not inlined and hour grids are not read. Everything else is the same read.
  const light=RUN.input?.light===true&&!projectScope;
  const grids=projectScope||projectPreview||light?[]:await GRID.readGrids(page);
  const result=await page.evaluate(SERIALIZE,{query:CONTROL_QUERY,projectScope,projectPreview,boxes,find:typeof find==='string'?find.slice(0,80):'',textOffset:Number.isInteger(textOffset)&&textOffset>0?textOffset:0,
    extras,textLimit:extras?RUN.textLimit:12000,wholeText:extras&&!!RUN.wholeText,longValues:extras&&!!RUN.longValues,scripted:!projectScope&&!projectPreview&&RUN.input?.scripted!==false,wide:extras&&RUN.wide&&!projectPreview?WIDE_MAX:0});
  if(typeof result._full==='string'){RUN.fullText=result._full;RUN.fullBehind=!!result._behind;delete result._full;delete result._behind;}
  // 0.46.0: the platform's name and our note, for a server that asked for the newer fields; the page's word is checked against our list
  {const pf=extras?platformOf(result._platform,result._shadow):null;delete result._platform;delete result._shadow;if(pf)result.platform=pf;}
  if(grids.length)result.grids=grids.map(gridView);
  if(!projectScope&&!light)await inlineFrames(page,result,{frameOrigins,boxes});
  if(light)result.light_read=true;
  sealLongValues(result);
  // 0.41.0: a PDF in this tab, or in a tab this page opened, is read as the page's text (see PDF_BYTES above).
  if(!projectScope&&!projectPreview){
    let src=null;
    if(!result.controls.length&&!String(result.text||'').trim()&&await isPdfTab(page))src={tab:page,own:true,more:0};
    else{const tabs=await docTabs(page);if(tabs.length)src={tab:tabs[tabs.length-1],own:false,more:tabs.length-1};}
    // A viewer inside the page (an iframe or embed that shows the PDF): the same reading, from that frame.
    if(!src){const f=await pdfFrame(page);if(f)src={tab:f,own:false,frame:true,more:0};}
    if(src)applyDoc(result,await readDoc(src.tab),{own:src.own,frame:!!src.frame,more:src.more,textOffset,extras});
  }
  // 0.37.0: the scrolling panels on screen (a results list beside a map, a chat pane), so one can be scrolled by id.
  if(extras){const panels=await page.evaluate(PANELS).catch(()=>[]);if(Array.isArray(panels)&&panels.length)result.panels=panels;}
  // The size cap protects the control list; a long text window asked for by the server (page extraction) is not counted.
  const longText=result.text.length>15000,size=()=>Buffer.byteLength(JSON.stringify(longText?{...result,text:''}:result));
  // 0.52.0: a wide read may be three times that size; its classic list alone still fits the old 100,000.
  const most=Number.isInteger(result.listed)?300000:100000;
  while(size()>most&&result.controls.length){const removed=result.controls.pop();if(removed.tag!=='a')result.controls_truncated=true;else result.navigation_truncated=true;}
  if(Number.isInteger(result.listed)){
    const head=()=>Buffer.byteLength(JSON.stringify(result.controls.slice(0,result.listed)));
    while(result.listed>0&&head()>90000)result.listed--;
    result.listed=Math.min(result.listed,result.controls.length);}
  if(!projectScope){const extra=await pageTools(page);if(extra.platform)result.platform=extra.platform;if(extra.tools)result.page_tools=extra.tools;}
  return {...result,readiness:readiness(result)};
}
// WebMCP (Nov 5 2026): some sites (every Shopify storefront today) register structured tools with the
// browser ("document.modelContext"). Listing them is read-only; the broker decides which may be called.
async function pageTools(page){
  return await Promise.race([page.evaluate(async()=>{
    const out={};
    try{if(window.Shopify&&window.Shopify.shop)out.platform='shopify';}catch{}
    const mc=document.modelContext||navigator.modelContext;
    if(mc&&typeof mc.getTools==='function'){
      try{const list=await mc.getTools();out.tools=(Array.isArray(list)?list:[]).slice(0,30).map(t=>({name:String(t?.name||'').slice(0,80),description:String(t?.description||'').replace(/\s+/g,' ').slice(0,200)})).filter(t=>t.name);}catch{}
    }
    return out;
  }).catch(()=>({})),new Promise(r=>{setTimeout(()=>r({}),2500).unref?.();})]);
}
async function callPageTool(page,name,args){
  return await page.evaluate(async({name,json})=>{
    const mc=document.modelContext||navigator.modelContext;
    if(!mc||typeof mc.executeTool!=='function')return {ok:false,error:'This page does not offer structured tools.'};
    const tools=typeof mc.getTools==='function'?await mc.getTools():[];
    const tool=(Array.isArray(tools)?tools:[]).find(t=>t&&t.name===name);
    if(!tool)return {ok:false,error:'The page does not offer the tool '+name+' right now.'};
    // 0.45.0 (pilot P19): Chrome's ModelContext.executeTool takes the Tool object the page listed, then its input. Older shims took a
    // name and a JSON string, or one {name, arguments} object. Each form is tried only when the one before is refused for its type.
    let args;try{args=JSON.parse(json);}catch{args={};}
    const forms=[()=>mc.executeTool(tool,args),()=>mc.executeTool(tool,json),()=>mc.executeTool(name,json),()=>mc.executeTool({name,arguments:json})];
    let r,last;
    for(const f of forms){try{r=await f();last=null;break;}catch(e){last=e;if(!(e instanceof TypeError)&&!/not of type|is not a|invalid argument/i.test(String(e&&e.message||e)))break;}}
    if(last)return {ok:false,error:String(last&&last.message||last).slice(0,300)};
    let text;try{text=typeof r==='string'?r:JSON.stringify(r);}catch{text=String(r);}
    return {ok:true,result:String(text).slice(0,20000)};
  },{name,json:JSON.stringify(args||{})});
}
function readiness(snapshot,solveActive=false){
  const title=snapshot.title||'',text=snapshot.text||'';
  const challenge=/^just a moment[.!\s]*$|security verification|verify (?:that )?you(?:'re| are) (?:a )?human|performing security|confirm you(?:'re| are) a real user/i.test(title+'\n'+text);
  if(solveActive)return {state:'verification_in_progress',reason:'The provider reported an active verification solve. Do not click, close or take over while it is active.'};
  if(challenge)return {state:'verification_required',reason:'Verification is still visible after the bounded read. Preserve the session for supported recovery or owner takeover; do not claim a site-wide permanent block.'};
  if(snapshot.embedded_frames?.length&&/\bloading\b/i.test(text)&&snapshot.controls.length<=3)return {state:'embedded_content',reason:'The visible form is embedded. Inspect the public frame source instead of treating the outer page as the complete booking form.'};
  if(!snapshot.controls.length&&text.split('\n').map(x=>x.trim()).filter(x=>x&&!/^(?:loading(?:\.{3}|…)?|projects|\/)$/i.test(x)).length===0)return {state:'loading',reason:'The app is still showing its loading skeleton.'};
  if(!text.trim()&&!snapshot.controls.length)return {state:'loading',reason:'The rendered page has no readable text or controls yet.'};
  return {state:'ready'};
}
async function readableSnapshot(page,solve,options={}){
  const read=options.read||snapshot,now=options.now||Date.now,sleep=options.sleep||(ms=>new Promise(resolve=>setTimeout(resolve,ms)));
  const deadline=now()+Math.max(0,options.waitMs??15000);
  for(;;){
    const result=await read(page),state=readiness(result,solve.active);
    if(!['verification_in_progress','verification_required','loading'].includes(state.state)||now()>=deadline)return {...result,readiness:state};
    await sleep(Math.min(1000,Math.max(0,deadline-now())));
  }
}
// ---------- 0.39.0: the reviewed control, by identity ----------
// Until 0.38.6 a control was found again by its POSITION: a path of tag names and sibling numbers from <html> down
// ("div:nth-of-type(3) > input:nth-of-type(1)"), which had to match exactly one element or the action was refused as
// "ambiguous". Playwright's CSS lookup looks inside open shadow roots, and treats a shadow tree's children as children of
// its host. So on a page built from web components the path of an ordinary control also matched its look-alike inside a
// component (and a control inside a component matched every same-shaped place in it): 2 or 3 matches, every time, for
// controls that were never ambiguous. Nov 19, Outlook: the search box and the message rows were refused five times and
// the task paused. Measured in real Chrome in runner.identity.test.cjs.
// Now: every listed control already has a number in the page (stable_id, kept in a registry while the element lives).
// RESOLVE hands back THAT element, and every action goes to it directly. There is nothing to match, so nothing can be
// ambiguous; and an element the page has since removed gives "Control changed", never a neighbour.
const RESOLVE=id=>{
  const REG=window[Symbol.for('owner.ids')],ref=REG&&REG.byId&&REG.byId.get(id),e=ref&&ref.deref();
  return e&&e.isConnected?e:null;
};
// 0.49.0: where to press a scripted element. A card answers a click anywhere on it, and its middle may be one of the real
// buttons it holds ("Save", "Withdraw"): pressing there presses that button. The point is on the element's OWN words (then its
// middle, then its edges), must hit the element or something inside it, and is never on a real control inside it. Returns the
// point from the element's corner, or null when every point is covered. Runs INSIDE THE BROWSER: nothing from this file's scope.
const SAFE_POINT=e=>{
  const STD='a[href],button,input,select,textarea,summary,label,[role="button"],[role="option"],[role="radio"],[role="checkbox"],[role="combobox"],[role="link"],[role="tab"],[role="menuitem"],[role="menuitemradio"],[role="menuitemcheckbox"],[role="switch"],[role="treeitem"],[onclick]';
  const r=e.getBoundingClientRect();if(!(r.width>0&&r.height>0))return null;
  const up=n=>n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;
  const deep=(x,y)=>{let h=document.elementFromPoint(x,y);while(h&&h.shadowRoot){const inner=h.shadowRoot.elementFromPoint(x,y);if(!inner||inner===h)break;h=inner;}return h;};
  const pts=[];const tw=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);let n,k=0;
  while((n=tw.nextNode())&&k<60){k++;if(!n.nodeValue.trim())continue;const pe=n.parentElement,c=pe&&pe.closest(STD);if(c&&c!==e&&e.contains(c))continue;
    const g=document.createRange();g.selectNodeContents(n);for(const b of g.getClientRects())if(b.width>2&&b.height>2){pts.push([b.left+Math.min(b.width/2,24),b.top+b.height/2]);break;}}
  pts.push([r.left+r.width/2,r.top+r.height/2],[r.left+Math.min(10,r.width/2),r.top+Math.min(10,r.height/2)],[r.right-Math.min(10,r.width/2),r.top+r.height/2]);
  for(const [x,y] of pts){
    if(!(x>=0&&y>=0&&x<innerWidth&&y<innerHeight))continue;
    const h=deep(x,y);if(!h)continue;
    let ok=false,real=false;for(let c=h,d=0;c&&d<60;c=up(c),d++){if(c===e){ok=true;break;}if(c.nodeType===1&&c.matches(STD)){real=true;break;}}
    if(!ok||real)continue;
    return {x:Math.max(0,Math.round(x-r.left-e.clientLeft)),y:Math.max(0,Math.round(y-r.top-e.clientTop))};
  }
  return null;
};
// 0.53.1 (web 0.60.1, Jan 1 2027, an insurer's e-signature page): "I have read and agree to the <link>Consent for …</link>". The real box was
// hidden, so its label was pressed, in the middle, as any element is; the middle was the link. The consent document opened, the box stayed
// empty, and the step said done. A tick is now pressed where a person presses it: on the box, on the square the page draws for it, or on its
// plain words; never on a link or a button inside them. Runs INSIDE THE BROWSER. {el,x,y}: where; {reach:'keys'}: nothing but links to press
// on, so the keyboard; {reach:'covered'}: something else lies over it.
const CHOICE_SPOT=e=>{
  const LIVE='a[href],button,input,select,textarea,summary,[role="button"],[role="link"],[role="tab"],[role="menuitem"],[role="combobox"],[onclick]';
  const native=e.matches('input[type="checkbox"],input[type="radio"]'),labels=native?[...(e.labels||[])]:[],up=n=>n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;
  const deep=(x,y)=>{let h=document.elementFromPoint(x,y);while(h&&h.shadowRoot){const inner=h.shadowRoot.elementFromPoint(x,y);if(!inner||inner===h)break;h=inner;}return h;};
  let inside=false,seen=false;
  const at=(x,y)=>{
    if(!(x>=0&&y>=0&&x<innerWidth&&y<innerHeight))return null;
    const h=deep(x,y);if(!h)return null;seen=true;let link=false;
    for(let c=h,d=0;c&&d<60;c=up(c),d++){if(c===e||labels.includes(c)){if(link){inside=true;return null;}return c;}if(c.nodeType===1&&c.matches(LIVE))link=true;}
    return null;
  };
  const pts=[],own=e.getBoundingClientRect();
  if(native&&own.width>=6&&own.height>=6)pts.push([own.left+own.width/2,own.top+own.height/2]);
  for(const b of native?labels:[e]){
    const r=b.getBoundingClientRect();if(!(r.width>0&&r.height>0))continue;
    let k=0;for(const c of b.querySelectorAll('*')){if(++k>80)break;const q=c.getBoundingClientRect();
      if(q.width>=8&&q.height>=8&&q.width<=60&&q.height<=48&&!(c.textContent||'').trim())pts.push([q.left+q.width/2,q.top+q.height/2]);}      // the square, where it is an element
    const first=b.getClientRects()[0]||r;
    pts.push([r.left+Math.min(10,r.width/2),r.top+r.height/2],[first.left+Math.min(10,first.width/2),first.top+Math.min(10,first.height/2)]);   // … or is painted at the start of the line
    const tw=document.createTreeWalker(b,NodeFilter.SHOW_TEXT);let n,w=0;
    while((n=tw.nextNode())&&w<40){w++;if(!n.nodeValue.trim())continue;const g=document.createRange();g.selectNodeContents(n);
      for(const q of g.getClientRects())if(q.width>4&&q.height>4){pts.push([q.left+Math.min(q.width/2,24),q.top+q.height/2]);break;}}
    pts.push([r.left+r.width/2,r.top+r.height/2]);
  }
  for(const [x,y] of pts){const el=at(x,y);if(!el)continue;const r=el.getBoundingClientRect();
    return {el,x:Math.max(0,Math.round(x-r.left-el.clientLeft)),y:Math.max(0,Math.round(y-r.top-el.clientTop))};}
  if(!inside)for(let c=up(e),d=0;c&&d<3;c=up(c),d++){const r=c.getBoundingClientRect(),h=r.width>0&&r.height>0?deep(r.left+Math.min(r.width/2,200),r.top+r.height/2):null;if(h){seen=true;if(c!==document.body&&c!==document.documentElement&&c.contains(h)){inside=true;break;}}}
  return {reach:inside?'keys':seen?'covered':'away'};
};
// Whether a choice is set: true, false, or null where the page does not say.
const CHOICE_STATE=e=>{
  if(!e.isConnected)return null;
  if(e.matches('input[type="checkbox"],input[type="radio"]'))return e.checked===true;
  const own=e.getAttribute('aria-checked');if(own!==null)return own==='true'?true:own==='false'?false:null;
  const box=e.querySelector('input[type="checkbox"],input[type="radio"]');return box?box.checked===true:null;
};
const TICK_ROLE=/^(?:checkbox|radio|menuitemradio|menuitemcheckbox|switch)$/;
// One press of a choice, by mouse or, where only a link could be pressed, by the keyboard. Returns false when this element is not for it (the
// caller goes the older way). effect() is called right before the first input; an error before it means nothing was pressed.
async function pressChoice(page,loc,native,effect){
  const find=async()=>{const h=await loc.evaluateHandle(CHOICE_SPOT),el=(await h.getProperty('el')).asElement(),v=await h.evaluate(s=>({x:s.x,y:s.y,reach:s.reach||''}));return {...v,el};};
  let spot=await find();
  if(!spot.el){   // out of view, or in a list that scrolls
    await loc.evaluate(e=>((e.labels&&e.labels[0])||e).scrollIntoView({block:'center',inline:'nearest'})).catch(()=>{});await page.waitForTimeout(120);spot=await find();}
  if(spot.el){
    const position={x:spot.x,y:spot.y};
    await spot.el.click({trial:true,position,timeout:6000});
    effect();await spot.el.click({position,timeout:15000});return true;
  }
  if(!native)return false;
  if(spot.reach==='covered')throw new Error('Choice is covered: another element intercepts pointer events at every point of it');
  const focused=await loc.evaluate(e=>{e.focus({preventScroll:true});let a=e.ownerDocument.activeElement;while(a&&a.shadowRoot&&a.shadowRoot.activeElement)a=a.shadowRoot.activeElement;return a===e;}).catch(()=>false);
  effect();
  if(focused)await loc.press('Space',{timeout:8000});else await loc.evaluate(e=>e.click());      // a box that cannot take the keyboard either (display:none)
  return true;
}
// The state after a press: the page has up to 1.5 s to show it. null: it does not say.
async function choiceAfter(page,loc,was){
  for(const end=Date.now()+1500;;){const now=await loc.evaluate(CHOICE_STATE).catch(()=>null);if(now===null||now!==was||Date.now()>end)return now;await page.waitForTimeout(100);}
}
async function handleFor(page,control){
  const sid=control&&control.stable_id;
  if(sid===undefined||sid===null||sid==='')throw new Error('Missing reviewed control');
  let scope=page,id=sid;
  if(typeof sid==='string'){
    const m=/^f(\d{1,2}):(\d{1,9})$/.exec(sid);if(!m)throw new Error('Missing reviewed control');
    scope=RUN.frames.get(Number(m[1]));id=Number(m[2]);
    if(!scope)throw new Error('Control changed: its frame is gone');
  }
  if(!Number.isInteger(id)||id<1)throw new Error('Missing reviewed control');
  const handle=(await scope.evaluateHandle(RESOLVE,id)).asElement();
  if(!handle)throw new Error('Control changed: the element is no longer on the page');
  return handle;
}
// The few operations the action code uses, all bound to that one element.
function boundControl(page,h){
  return {
    click:o=>h.click(o),fill:(v,o)=>h.fill(v,o),focus:()=>h.focus(),
    pressSequentially:async(text,o)=>{await h.focus();await page.keyboard.type(String(text),o&&o.delay?{delay:o.delay}:undefined);},
    blur:()=>h.evaluate(e=>e.blur()),page:()=>page,   // 0.45.9: the readback looks a replaced box up again
    evaluate:(f,a)=>h.evaluate(f,a),evaluateHandle:(f,a)=>h.evaluateHandle(f,a),dispatchEvent:(t,i)=>h.dispatchEvent(t,i),
    isChecked:()=>h.isChecked(),inputValue:()=>h.inputValue(),selectOption:(v,o)=>h.selectOption(v,o),setInputFiles:(f,o)=>h.setInputFiles(f,o),
    getAttribute:n=>h.getAttribute(n),elementHandle:async()=>h,count:async()=>1,
    press:(k,o)=>h.press(k,o),innerText:()=>h.innerText(),   // 0.45.0: key steps; editable regions read back as text
  };
}
// 0.39.1 (Nov 19, Outlook on the Mac, task 4ced7b33): six of seven misses were "Element is not attached to the DOM" on Outlook's
// search box. Outlook swaps that box for a new element when it gets focus or as the mail list loads. Since 0.39.0 an action
// holds the exact element it was reviewed against (so it can never hit a look-alike), and an element the page has thrown away
// cannot be typed into. A person would simply click the new box. So: re-read the page, find the control again by the same
// rules (findLive), and try again, at most twice, only when repeating cannot do anything twice:
//   - nothing had reached the page yet (the check before a click, or the lookup itself);
//   - typing, which replaces the whole value, so a second attempt leaves the same entry;
//   - a native dropdown, which sets one value.
// A click that may have been pressed, or a custom dropdown (which presses keys), is never repeated: it fails as before.
const REBUILT=/not attached to the DOM|element is detached|no longer on the page/i;
function retryRebuilt(error,step,untouched,attempt){
  if(attempt>=2||!REBUILT.test(String(error?.message||'')))return false;
  if(untouched||step.kind==='fill')return true;
  return step.kind==='select'&&step.control?.tag==='select';
}
async function locatorFor(page,control){return boundControl(page,await handleFor(page,control));}
// ---------- 0.39.0: "has the page finished?" on apps that never stop talking to their server ----------
// Until 0.38.6 the only test was the network: wait until nothing has been requested for half a second. A webmail client,
// a chat app or a dashboard polls its server for as long as it is open, so that moment never comes and every wait ran to
// its full limit: measured in real Chrome, one click took 6.2 s on a page that polls against 0.7 s on one that does not
// (runner.speed.test.cjs). The page itself is the better witness: it has finished when it stops CHANGING. DOM_QUIET
// resolves once nothing in the document (or its open shadow roots) has changed for quietMs.
const DOM_QUIET=({quietMs,maxMs})=>new Promise(resolve=>{
  let timer=null,cap=null,finished=false;const observers=[];
  const done=why=>{if(finished)return;finished=true;clearTimeout(timer);clearTimeout(cap);for(const o of observers)o.disconnect();resolve(why);};
  const bump=()=>{clearTimeout(timer);timer=setTimeout(()=>done('still'),quietMs);};
  const roots=[document];
  for(let i=0;i<roots.length&&roots.length<300;i++)for(const e of roots[i].querySelectorAll('*'))if(e.shadowRoot&&roots.length<300)roots.push(e.shadowRoot);
  for(const root of roots){const o=new MutationObserver(bump);o.observe(root,{subtree:true,childList:true,characterData:true,attributes:true});observers.push(o);}
  cap=setTimeout(()=>done('cap'),maxMs);bump();
});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
// 0.56.1 (F30): the file input a styled upload control stands for (evaluated on the control; self-contained). Shadow roots are
// searched too. null when there is none, or when several are equally near (the step then falls back to the file chooser).
const FILE_INPUT_OF=(el,zone)=>{
  const isFile=e=>!!e&&e.tagName==='INPUT'&&String(e.type).toLowerCase()==='file'&&!e.disabled;
  const deep=(root,out)=>{for(const e of root.querySelectorAll('*')){if(isFile(e))out.push(e);if(e.shadowRoot)deep(e.shadowRoot,out);}return out;};
  if(isFile(el))return el;
  const inside=el.querySelectorAll?deep(el,[]):[];if(inside.length===1)return inside[0];
  const lab=el.tagName==='LABEL'?el:(el.closest?el.closest('label'):null);if(lab&&isFile(lab.control))return lab.control;
  if(zone)return null;   // a drop zone with no input of its own takes the file as a drop, never through another widget's input
  let up=el;
  for(let i=0;i<6;i++){
    up=up.parentElement||(up.getRootNode&&up.getRootNode().host)||null;if(!up)break;
    const near=deep(up,[]);if(near.length===1)return near[0];if(near.length>1)return null;
  }
  const all=deep(document,[]);return all.length===1?all[0]:null;
};
// 0.45.10 (web 0.56.1, fix list F25; Dec 2, ALDI on the Mac). A page whose own scripts never let go of its one thread cannot be
// read, pressed or pictured: every operation on it ran into the 60 s limit and the owner was told "no answer came back in time".
// Before an operation the page is asked the smallest question there is (1), four times, 3 s each (a page that is only heavy
// while it loads answers one of them). A page that answers none in about 13 s is BUSY, and the answer says so: nothing has been
// read, pressed or typed. An error answer (a page in the
// middle of a navigation) is not "busy": the operation itself deals with that. Nothing is left in the page (no Runtime.enable,
// no script of ours), and the session is detached again.
// ---------- 0.45.11: what an error may say ----------
// An error thrown INSIDE a page ("page.evaluate: Error: ...") carries the words of whoever threw it: a script of this file (one
// of its fixed sentences), the browser library (a lost or closed page), or the PAGE, when a call our script makes has been
// replaced by the page and throws. A page's words are never passed on: they would reach the step's answer past the injection
// screen. scriptFault says, in fixed words and a line number, that a script of ours failed in the page; errorDetail gives the
// first line of an error for the server's record, with the page's own words replaced.
let OWN_ERRORS=null;
function ownErrors(){
  if(!OWN_ERRORS){OWN_ERRORS=new Set();
    try{for(const m of require('node:fs').readFileSync(__filename,'utf8').matchAll(/throw new Error\('((?:[^'\\]|\\.)+)'\)/g))OWN_ERRORS.add(m[1].replace(/\\(.)/g,'$1'));}catch{}}
  return OWN_ERRORS;
}
const IN_PAGE=/^(\w+\.(?:evaluate(?:Handle|All)?|\$\$?eval|waitForFunction): )(?:(?:[A-Za-z]*Error|DOMException): )?(.*)$/;
const LIBRARY_WORDS=/^(?:Execution context was destroyed|Target (?:page, context or browser has been )?closed|Target crashed|Frame was detached|Frame has been detached|frame got detached|Timeout \d+ms exceeded|Protocol error \([\w.]+\): (?:Cannot find context|Session closed|Target closed|Internal error)|JSHandle is disposed|Node is detached from document|Element is not attached to the DOM$|Browser has been closed|Navigating frame was detached|Cannot find context with specified id)/;
function scriptFault(error){
  const m=String(error?.message||''),first=m.split('\n')[0],p=IN_PAGE.exec(first);
  if(!p||LIBRARY_WORDS.test(p[2])||ownErrors().has(p[2]))return null;
  const at=/\(eval at [^\n]*, <anonymous>:(\d{1,6}):\d{1,6}\)/.exec(m);
  return {fault:'page_script',...(at?{fault_line:Number(at[1])}:{})};
}
function errorDetail(error,limit=160){
  const first=String(error?.message||'').split('\n')[0].replace(/https?:\/\/\S+/g,'[url]'),p=IN_PAGE.exec(first);
  if(!p||ownErrors().has(p[2]))return first.slice(0,limit);
  const lib=LIBRARY_WORDS.exec(p[2]);if(lib)return (p[1]+lib[0]).slice(0,limit);   // the fixed part only: a page can begin its own words the same way
  const f=scriptFault(error);
  return (p[1]+'the page script failed'+(f&&f.fault_line?' at line '+f.fault_line:'')).slice(0,limit);
}
async function pageAnswers(page,ms){
  let session=null;const late=v=>new Promise(r=>{const t=setTimeout(()=>r(v),ms);if(t.unref)t.unref();});
  try{
    session=await Promise.race([page.context().newCDPSession(page).catch(()=>undefined),late(null)]);
    if(session===null)return false;
    if(!session)return true;
    return await Promise.race([session.send('Runtime.evaluate',{expression:'1',returnByValue:true}).then(()=>true,()=>true),late(false)]);
  }catch{return true;}
  finally{if(session)session.detach().catch(()=>{});}
}
// 0.45.10 (web 0.56.1, fix list F25, "our scripts are removed after every step"). Found with runner.footprint.test.cjs: the driver
// connects fresh for every operation, and each connection that pressed, typed or took a picture left the browser library's own
// helper in the page for good: a private script world with 13 listeners on the window (every click, pointer, touch and mouse
// move) and about 0.75 MB, per operation, until the page was closed. A long errand on one page left hundreds. Before the
// connection is given up, every such world of this page has its listeners on the window and the document taken off, its own
// and those earlier connections left, so none of them is called for the page's events any more. Only worlds with the library's
// own name are touched (never the page's own scripts or an extension's). At most 1.5 s, and never on a page that answers
// nothing. What still stays until the page is left: the helper's own code and its one idle observer, about a third of a
// megabyte per operation that pressed, typed or pictured (measured in runner.footprint.test.cjs, which holds it under a ceiling). Stopping
// those observers through the debugger was tried and cost more memory than it freed. The lasting fix is one connection per
// browser instead of one per operation; that is a larger change and is not in this release.
const TIDY_WORLD=`(()=>{let n=0;for(const t of [window,document]){let all={};try{all=getEventListeners(t)||{};}catch(e){}
  for(const type in all)for(const l of all[type]){try{t.removeEventListener(type,l.listener,l.useCapture);n++;}catch(e){}}}return n;})()`;
// The library's helper can also sit in the page's OWN script world (it does for every press and entry: the driver holds its
// controls there). There only the helper's own listeners are taken off, recognised by what they are: its 12 pointer, mouse and
// touch listeners (their source names its own _hitTargetInterceptor) and its one private check event. No listener of the page
// is touched. (The helper's one observer on the document cannot be told from the page's own and stays; it does nothing unless
// the page replaces its whole document, and it goes with the page.)
const TIDY_MAIN=`(()=>{let n=0,all={};try{all=getEventListeners(window)||{};}catch(e){}
  for(const type in all)for(const l of all[type]){let src='';try{src=Function.prototype.toString.call(l.listener);}catch(e){}
    if(type==='__playwright_global_listeners_check__'||(src.length<400&&src.indexOf('_hitTargetInterceptor')>=0)){try{window.removeEventListener(type,l.listener,l.useCapture);n++;}catch(e){}}}return n;})()`;
async function tidyWorlds(page,ms=1500){
  let session=null;const until=Date.now()+ms,left=()=>Math.max(1,until-Date.now());
  const within2=(p,fallback)=>Promise.race([p,new Promise(r=>{const t=setTimeout(()=>r(fallback),left());if(t.unref)t.unref();})]);
  let listeners=0,worlds=0;
  try{
    if(!page||page.isClosed())return null;
    session=await within2(page.context().newCDPSession(page).catch(()=>null),null);
    if(!session)return null;
    const found=[],mains=[];session.on('Runtime.executionContextCreated',e=>{const c=e&&e.context;if(!c)return;
      if(typeof c.name==='string'&&c.name.startsWith('__playwright_utility_world_'))found.push(c.id);else if(c.auxData&&c.auxData.isDefault)mains.push(c.id);});
    if(await within2(session.send('Runtime.enable').then(()=>true,()=>false),false)!==true)return null;
    for(const contextId of mains.slice(0,40)){
      if(Date.now()>=until)break;
      const r=await within2(session.send('Runtime.evaluate',{expression:TIDY_MAIN,contextId,includeCommandLineAPI:true,returnByValue:true}).catch(()=>null),null);
      if(r)listeners+=Number(r.result&&r.result.value)||0;
    }
    for(const contextId of found.slice(0,400)){
      if(Date.now()>=until)break;
      const r=await within2(session.send('Runtime.evaluate',{expression:TIDY_WORLD,contextId,includeCommandLineAPI:true,returnByValue:true}).catch(()=>null),null);
      if(!r)continue;
      worlds++;listeners+=Number(r.result&&r.result.value)||0;
    }
    await within2(session.send('Runtime.disable').catch(()=>null),null);
    return {worlds,listeners};
  }catch{return null;}
  finally{if(session)session.detach().catch(()=>{});}
}
async function busyFor(page,tries=4,ms=3000){
  const began=Date.now();
  for(let i=0;i<tries;i++){if(await pageAnswers(page,ms))return 0;if(i<tries-1)await sleep(500);}
  return Date.now()-began;
}
// Requests this driver saw start (it attaches fresh for every operation, so a long-poll opened earlier is not here).
const TRACK=new WeakMap();
function trackPage(page){
  if(!page||TRACK.has(page))return;
  const t={navs:0,inflight:new Map()};TRACK.set(page,t);
  page.on('framenavigated',f=>{if(f===page.mainFrame())t.navs++;});
  // 0.48.0 (S3): a script from the page's own site is tracked too (an app's next part, loaded after the page itself; network idle
  // used to cover it, and the open no longer waits for network idle). Only the open and a plain read wait for scripts (pageWait);
  // the waits after an action do not (batch S s6: waiting for the next page's scripts there cost 0.3-0.5 s, with nothing gained).
  // Other websites' scripts (ads, chat, analytics) are never tracked.
  const site=u=>{try{const h=new URL(u).hostname;return /^[\d.]+$|:/.test(h)?h:h.split('.').slice(-2).join('.');}catch{return '';}};
  const counts=r=>{const k=r.resourceType();
    if(k==='xhr'||k==='fetch'||(k==='document'&&r.frame()===page.mainFrame()))return true;
    if(k!=='script')return false;const own=site(page.url());return !!own&&site(r.url())===own;};
  page.on('request',r=>{if(counts(r))t.inflight.set(r,{at:Date.now(),doc:r.resourceType()==='document',script:r.resourceType()==='script'});});
  const done=r=>t.inflight.delete(r);page.on('requestfinished',done);page.on('requestfailed',done);
}
// A request that has been open longer than this is a long-poll or a stream, not something the page is waiting to draw.
const LONG_POLL_MS=5000;
// The page is calm when it has not changed for quietMs AND no recent request is still out. When an answer arrives, one
// more short look catches what it drew.
async function calm(page,quietMs,maxMs){
  const t=TRACK.get(page),until=Date.now()+maxMs;
  const waiting=()=>t?[...t.inflight.values()].some(x=>!x.script&&(x.doc||Date.now()-x.at<LONG_POLL_MS)):false;
  for(;;){
    const left=until-Date.now();if(left<=0)return 'cap';
    const why=await page.evaluate(DOM_QUIET,{quietMs,maxMs:left}).catch(()=>'gone');
    if(why!=='still')return why;
    if(!waiting())return 'still';
    while(waiting()&&Date.now()<until)await sleep(50);
    quietMs=Math.min(quietMs,150);
  }
}
// Settled: the network went idle, or the page went calm, whichever comes first; then two animation frames (bounded: a
// window the system has hidden may not paint).
// 0.48.0: says how it ended ('idle': network idle; 'still': calm; 'cap' or 'gone').
async function settle(page,ms=2500,quietMs=1000){
  const how=await Promise.race([page.waitForLoadState('networkidle',{timeout:ms}).then(()=>'idle',()=>'cap'),calm(page,quietMs,ms)]);
  await Promise.race([page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))).catch(()=>{}),sleep(400)]);
  return how;
}
// One animation frame, bounded (a hidden window may not paint).
const nextFrame=(page,ms=100)=>Promise.race([page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>r()))).catch(()=>{}),sleep(ms)]);
// 0.48.0 (web 0.59.0, speed S3; batch S s3, s4 and s5 on the cloud, the Mac and the PC): the open read the page before its own
// data came. It settled on network idle or 1 s of calm, at most 2.5 s, so a page whose data takes 4 s was read without it (the
// first step of s3 and s4 slow: 2 of 24 ready; s5's prices: 0 of 12), and a page with a beacon cost the full wait. It now waits
// for the requests the page itself started since `since` (fetch, XHR, its own site's scripts, its document; never beacons, and
// not one open longer than LONG_POLL_MS: a long-poll or a stream), up to `cap`, then for a short calm. A page still waiting at
// the cap is read anyway, and the read says so (pending, for a server that asks).
async function pageWait(page,since,cap,quietMs=300){
  const t=TRACK.get(page),until=Date.now()+cap;
  const out=()=>t?[...t.inflight.values()].filter(x=>x.at>=since-50&&(x.doc||Date.now()-x.at<LONG_POLL_MS)):[];
  while(out().length&&Date.now()<until)await page.waitForTimeout(50).catch(()=>{});
  const left=until-Date.now();
  if(left>0)await calm(page,quietMs,Math.min(2000,left));
  await Promise.race([page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))).catch(()=>{}),sleep(400)]);
  const still=out();
  return still.length?{requests:still.length,oldest_ms:Math.max(...still.map(x=>Date.now()-x.at))}:null;
}
const PENDING_NOTE='The page was still waiting for its own data when it was read: prices, results or messages may be missing. Read it again before relying on what is not there.';
// Postbacks: classic server forms (ASP.NET WebForms, e.g. MyLeaveco's absence form) reload the whole
// page, or swap parts of it via AJAX, when a dropdown or date changes. Wait for that to finish
// before reading or touching the next field (Nov 4: the Leaveco batch went "uncertain" after the
// reason dropdown reloaded the page, and the two Yes/No dropdowns were never set).
// 0.48.0 (web 0.59.0, speed S2; batch S, every machine: 0.55 s of fixed sleeps in every action). wait:'frame' opens with one
// animation frame and 50 ms instead of a fixed 350 ms: what a click starts (a request, a navigation, a redraw) has begun by then,
// and the requests are tracked from the moment they start. Typing keeps the fixed wait (sites ask only after a pause in typing).
// The action's own requests are polled every 50 ms, and 150 ms of calm (was 300) catches what was drawn; calm itself still waits
// for any young request that starts meanwhile.
async function quiet(page,since=Date.now(),{wait=350,limit=8000}={}){
  const t=TRACK.get(page);const navs=t?t.navs:0;
  if(wait==='frame'){await nextFrame(page);await page.waitForTimeout(50).catch(()=>{});}
  else await page.waitForTimeout(wait).catch(()=>{});
  if(!t)return false;
  // What the action itself started: a page load always counts; a background request only while it is young.
  const until=Date.now()+limit,mine=()=>[...t.inflight.values()].some(x=>!x.script&&x.at>=since-50&&(x.doc||Date.now()-x.at<LONG_POLL_MS));
  while(mine()&&Date.now()<until)await page.waitForTimeout(50).catch(()=>{});
  const reloaded=t.navs!==navs||t.navs>(t.seen??0);t.seen=t.navs;
  if(reloaded){
    // A new page: wait for ITS own requests, as the open does (S3), not for network idle (batch S s6: network idle cost about
    // 0.5 s after every navigation, because the new page had only just finished its requests).
    await page.waitForLoadState('domcontentloaded',{timeout:15000}).catch(()=>{});
    const left=await pageWait(page,since,Math.max(500,Math.min(limit,until-Date.now())),150);
    t.quietEnd={at:Date.now(),navs:t.navs,calm:!left};
    return reloaded;
  }
  const how=await settle(page,1200,150);
  t.quietEnd={at:Date.now(),navs:t.navs,calm:(how==='idle'||how==='still')&&!mine()};
  return reloaded;
}
// ---------- 0.36.0: read-only scrolling (Nov 15: hotels.com showed three results; a Leaveco PDF below the fold) ----------
// Moving the page and reading what is there is a read, not an action: nothing is pressed, typed or submitted, so it needs
// no plan and no approval. Wheel events go to the page's own scroller (the window, or the largest scrolling panel when the
// window itself does not scroll), which is what makes sites load the next results.
const SCROLLER=({op,dy})=>{
  const doc=document.scrollingElement||document.documentElement;let el=null;
  if(doc.scrollHeight-innerHeight<=50){
    let best=0;
    for(const e of document.querySelectorAll('main,section,article,div,ul,ol,[role="main"],[role="feed"],[role="list"],[role="dialog"]')){
      if(e.scrollHeight-e.clientHeight<=50)continue;
      const r=e.getBoundingClientRect(),a=Math.max(0,Math.min(r.right,innerWidth)-Math.max(r.left,0))*Math.max(0,Math.min(r.bottom,innerHeight)-Math.max(r.top,0));
      if(a<innerWidth*innerHeight*0.2||a<=best||!/(auto|scroll|overlay)/.test(getComputedStyle(e).overflowY))continue;
      best=a;el=e;
    }
  }
  const t=el||doc;
  if(op==='by'){if(el)el.scrollBy(0,dy);else scrollBy(0,dy);}
  else if(op==='top'){if(el)el.scrollTop=0;else scrollTo(0,0);}
  else if(op==='bottom'){if(el)el.scrollTop=el.scrollHeight;else scrollTo(0,doc.scrollHeight);}
  const r=el?el.getBoundingClientRect():null;
  return {inner:!!el,top:Math.round(el?el.scrollTop:scrollY),height:t.scrollHeight,view:el?el.clientHeight:innerHeight,
    x:Math.round(r?Math.max(r.left,0)+Math.min(r.width,innerWidth)/2:innerWidth/2),y:Math.round(r?Math.max(r.top,0)+Math.min(r.height,innerHeight)/2:innerHeight/2)};
};
const PAGE_TEXT=(whole)=>{
  // 0.37.0 (live test: Amazon read as empty because of a dialog element the site keeps but does not show): a whole-page
  // read is the whole page, with or without something in front of it.
  // 0.46.0 (the Salesforce kit): through the browser's own shadow roots too (see deepText in the reader). A page without a
  // native shadow root is read with innerText, exactly as before.
  const roots=[document];for(let i=0;i<roots.length&&roots.length<4000;i++)for(const e of roots[i].querySelectorAll('*'))if(e.shadowRoot)roots.push(e.shadowRoot);
  const native=roots.some(r=>r!==document&&r.host&&r.synthetic!==true);
  const deepText=top=>{const out=[];
    const walk=(n,shown)=>{
      if(n.nodeType===3){if(shown&&n.nodeValue)out.push(n.nodeValue.replace(/\s+/g,' '));return;}
      if(n.nodeType!==1)return;const tag=n.localName;
      if(tag==='script'||tag==='style'||tag==='noscript'||tag==='template'||tag==='head'||tag==='svg')return;
      let cs=null;try{cs=getComputedStyle(n);}catch{}
      if(!cs||cs.display==='none')return;
      if(tag==='br'){out.push('\n');return;}
      const vis=cs.visibility!=='hidden',line=!/^(inline|contents|ruby)/.test(cs.display);
      if(line)out.push('\n');
      let kids;
      if(tag==='slot'){const given=n.assignedNodes({flatten:true});kids=given.length?given:Array.from(n.childNodes);}
      else kids=Array.from(n.shadowRoot&&n.shadowRoot.synthetic!==true?n.shadowRoot.childNodes:n.childNodes);
      for(const k of kids)walk(k,vis);
      if(line)out.push('\n');else if(tag==='td'||tag==='th')out.push('\t');
    };
    walk(top,true);
    return out.join('').replace(/[ \t]*\n[ \t\n]*/g,'\n').replace(/[ \t]{2,}/g,' ').trim();};
  const textOf=e=>!e?'':native?deepText(e):(e.innerText||'');
  if(whole)return textOf(document.body);
  const vis=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&!e.closest('[aria-hidden="true"],[inert]');
  const d=roots.flatMap(r=>Array.from(r.querySelectorAll('[role="dialog"],[aria-modal="true"],dialog[open]'))).filter(vis).at(-1);
  return textOf(d||document.body);
};
// What is on screen now (text nodes that intersect the viewport), so a scroll step shows what it brought into view.
const VISIBLE_TEXT=()=>{
  const out=[];let last=null,n=0;
  const range=document.createRange();
  const take=t=>{
    range.selectNodeContents(t);const r=range.getBoundingClientRect();
    if(!r.width||!r.height||r.bottom<=0||r.top>=innerHeight||r.right<=0||r.left>=innerWidth)return;
    const s=t.nodeValue.replace(/\s+/g,' ').trim();if(!s)return;
    out.push((last===null?'':Math.abs(r.top-last)>3?'\n':' ')+s);last=r.top;n+=s.length+1;
  };
  // 0.46.0 (the Salesforce kit): a page with a native shadow root is walked through its shadow trees (what is rendered: the
  // shadow tree, slots filled with what is assigned to them); a walker over the document alone never enters one, and such a
  // page showed no words on screen. Any other page is walked as before.
  let native=false;for(const e of document.querySelectorAll('*'))if(e.shadowRoot&&e.shadowRoot.synthetic!==true){native=true;break;}
  if(native){
    const skip=/^(script|style|noscript|template|head)$/;
    const walk=node=>{
      if(n>=8000)return;
      if(node.nodeType===3){if(node.nodeValue.trim())take(node);return;}
      if(node.nodeType!==1||skip.test(node.localName)||node.getAttribute('aria-hidden')==='true')return;
      let kids;
      if(node.localName==='slot'){const given=node.assignedNodes({flatten:true});kids=given.length?given:Array.from(node.childNodes);}
      else kids=Array.from(node.shadowRoot&&node.shadowRoot.synthetic!==true?node.shadowRoot.childNodes:node.childNodes);
      for(const k of kids)walk(k);
    };
    if(document.body)walk(document.body);
    return out.join('').slice(0,8000);
  }
  const walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT,{acceptNode:t=>!t.nodeValue.trim()||t.parentElement?.closest('script,style,noscript,template,[aria-hidden="true"]')?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});
  for(let t=walk.nextNode();t&&n<8000;t=walk.nextNode())take(t);
  return out.join('').slice(0,8000);
};
// ---------- 0.37.0: scrolling panels (a results list beside a map, a chat pane, a long menu in a pop-up) ----------
// Each scrolling region on screen gets an id that stays the same while the element lives (p1, p2, ...), so the model can
// name the one to scroll. Listing and scrolling are reads: nothing is pressed or typed.
const PANELS=()=>{
  const KEY=Symbol.for('owner.panels');
  if(!window[KEY])Object.defineProperty(window,KEY,{value:{map:new WeakMap(),byId:new Map(),next:1},enumerable:false});
  const REG=window[KEY],vw=innerWidth,vh=innerHeight,doc=document.scrollingElement||document.documentElement,out=[];
  // 0.45.10 (F25): the same ceiling for the record of scrolling panels (it was never pruned)
  if(REG.byId.size>300){for(const [k,w] of REG.byId)if(!w.deref())REG.byId.delete(k);for(const k of REG.byId.keys()){if(REG.byId.size<=2000)break;REG.byId.delete(k);}}
  const roots=[document];for(let i=0;i<roots.length;i++)for(const e of roots[i].querySelectorAll('*'))if(e.shadowRoot)roots.push(e.shadowRoot);
  // 0.45.11: a name is looked up in the panel's own tree first and the lookup cannot throw (see byId in the reader)
  const byId=(from,id)=>{let root=null;try{root=from.getRootNode();}catch{}if(root&&root!==document&&root.querySelector){try{const hit=root.querySelector('#'+CSS.escape(id));if(hit)return hit;}catch{}}try{return document.getElementById(id);}catch{return null;}};
  for(const root of roots)for(const e of root.querySelectorAll('*')){
    if(e===doc||e===document.body||e===document.documentElement||e.clientHeight<80||e.clientWidth<120||e.scrollHeight-e.clientHeight<=40)continue;
    if(/^(?:TEXTAREA|SELECT|INPUT|IFRAME)$/.test(e.tagName))continue;
    const cs=getComputedStyle(e);
    if(!/(auto|scroll|overlay)/.test(cs.overflowY)||cs.visibility==='hidden'||e.closest('[aria-hidden="true"],[inert]'))continue;
    const r=e.getBoundingClientRect(),w=Math.min(r.right,vw)-Math.max(r.left,0),h=Math.min(r.bottom,vh)-Math.max(r.top,0);
    if(w<120||h<80)continue;
    let n=REG.map.get(e);if(!n){n=REG.next++;REG.map.set(e,n);REG.byId.set(n,new WeakRef(e));}
    const named=(e.getAttribute('aria-label')||(e.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean).map(id=>byId(e,id)?.textContent||'').join(' ')).replace(/\s+/g,' ').trim();
    const head=e.querySelector('h1,h2,h3,h4,[role="heading"]');
    out.push({id:'p'+n,label:(named||(head?head.textContent:'')||'').replace(/\s+/g,' ').trim().slice(0,80),role:(e.getAttribute('role')||e.tagName.toLowerCase()).slice(0,20),
      starts:(e.innerText||'').replace(/\s+/g,' ').trim().slice(0,80),top:Math.round(e.scrollTop),height:e.scrollHeight,view:e.clientHeight,
      more_below:e.scrollHeight-e.scrollTop-e.clientHeight>40,more_above:e.scrollTop>40,area:w*h});
  }
  out.sort((a,b)=>b.area-a.area);
  return out.slice(0,6).map(({area,...p})=>({...p,screen_share:Math.round(area/(vw*vh)*100)}));
};
const PANEL_BY_ID=n=>{const R=window[Symbol.for('owner.panels')],ref=R&&R.byId.get(n),e=ref&&ref.deref();return e&&e.isConnected?e:null;};
// The scrolling region a control sits in (null: the page itself scrolls it).
const SCROLL_PARENT=el=>{
  for(let n=el.parentElement||(el.getRootNode&&el.getRootNode().host);n;n=n.parentElement||(n.getRootNode&&n.getRootNode().host)){
    if(n===document.body||n===document.documentElement)break;
    if(n.scrollHeight-n.clientHeight>40&&/(auto|scroll|overlay)/.test(getComputedStyle(n).overflowY))return n;
  }
  return null;
};
const PANEL_INFO=e=>{
  const KEY=Symbol.for('owner.panels');
  if(!window[KEY])Object.defineProperty(window,KEY,{value:{map:new WeakMap(),byId:new Map(),next:1},enumerable:false});
  const REG=window[KEY];let n=REG.map.get(e);if(!n){n=REG.next++;REG.map.set(e,n);REG.byId.set(n,new WeakRef(e));}
  const head=e.querySelector('h1,h2,h3,h4,[role="heading"]');
  return {id:'p'+n,label:(e.getAttribute('aria-label')||(head?head.textContent:'')||'').replace(/\s+/g,' ').trim().slice(0,80)};
};
const PANEL_OP=(e,{op,dy})=>{
  if(op==='by')e.scrollBy(0,dy);else if(op==='top')e.scrollTop=0;else if(op==='bottom')e.scrollTop=e.scrollHeight;
  return {inner:true,top:Math.round(e.scrollTop),height:e.scrollHeight,view:e.clientHeight,page_y:Math.round(scrollY)};
};
class PanelError extends Error{constructor(kind){super(kind);this.kind=kind;}}
// Which element a scroll request names: panel=p3 from the snapshot's panels list, or ref=e14 (the panel that control is in).
async function panelTarget(page,snap,input){
  if(typeof input.panel==='string'&&input.panel){
    if(!/^p\d{1,6}$/.test(input.panel))throw new PanelError('panel_not_found');
    const h=(await page.evaluateHandle(PANEL_BY_ID,Number(input.panel.slice(1)))).asElement();
    if(!h)throw new PanelError('panel_not_found');
    return h;
  }
  if(typeof input.ref==='string'&&input.ref){
    const ctl=(snap.controls||[]).find(c=>c.ref===input.ref);
    if(!ctl)throw new PanelError('panel_ref_unknown');
    const el=await (await locatorFor(page,ctl)).elementHandle({timeout:3000}).catch(()=>null);
    if(!el)throw new PanelError('panel_ref_unknown');
    return (await el.evaluateHandle(SCROLL_PARENT)).asElement();   // null: that control scrolls with the page
  }
  return null;
}
// target: null = the page (or, when the window does not scroll, its largest panel); an element handle = that panel.
async function scrollState(page,op='state',dy=0,target=null){
  if(!target)return page.evaluate(SCROLLER,{op,dy});
  const st=await target.evaluate(PANEL_OP,{op,dy});
  const box=await target.boundingBox().catch(()=>null),[vw,vh]=await page.evaluate(()=>[innerWidth,innerHeight]).catch(()=>[1280,800]);
  const top=box?Math.max(box.y,0):0,bottom=box?Math.min(box.y+box.height,vh):0;
  return {...st,on_screen:!!box&&bottom-top>20,x:Math.round(box?Math.max(5,Math.min(vw-5,box.x+box.width/2)):vw/2),y:Math.round(box&&bottom>top?(top+bottom)/2:vh/2)};
}
async function scrollStep(page,direction,target=null){
  const a=await scrollState(page,'state',0,target),dy=direction*Math.max(200,Math.round(a.view*0.85));
  const room=direction>0?a.top+a.view<a.height-2:a.top>0;
  // A panel with nowhere to go is left alone: the wheel would move the page behind it instead.
  if(target&&(!room||!a.on_screen)){
    if(room){await scrollState(page,'by',dy,target);await page.waitForTimeout(200).catch(()=>{});}
    return {a,b:await scrollState(page,'state',0,target)};
  }
  await page.mouse.move(a.x,a.y).catch(()=>{});await page.mouse.wheel(0,dy).catch(()=>{});
  await page.waitForTimeout(300).catch(()=>{});
  let b=await scrollState(page,'state',0,target);
  // A page that ignores wheel events (or a window that is not being drawn) still scrolls when asked directly.
  if(room&&b.top===a.top&&b.height===a.height){
    // The wheel landed on something else (a map over the list): put the page back where it was, then move the panel itself.
    if(target&&b.page_y!==a.page_y)await page.evaluate(y=>scrollTo(scrollX,y),a.page_y).catch(()=>{});
    await scrollState(page,'by',dy,target);await page.waitForTimeout(200).catch(()=>{});b=await scrollState(page,'state',0,target);
  }
  return {a,b};
}
// Pages that keep only the rows near the viewport in the DOM (virtual lists) lose earlier text as you scroll: join the
// reads on their overlapping lines.
function mergeText(merged,next){
  if(!merged)return next;if(next.includes(merged))return next;if(merged.includes(next))return merged;
  const a=merged.split('\n'),b=next.split('\n');
  for(let k=Math.min(a.length,b.length,400);k>=2;k--){
    const tail=a.slice(-k).join('\n');
    if(b.slice(0,k).join('\n')===tail)return merged+'\n'+b.slice(k).join('\n');
  }
  // 0.37.0: no clean overlap (a header above the rows and a footer below them stay the same while the rows change):
  // keep the order of both reads, adding each line of the new read where it belongs.
  const out=a.slice();let pos=0;
  for(const line of b){
    const key=line.trim();if(!key)continue;
    let j=-1;for(let i=pos;i<out.length&&i<pos+400;i++)if(out[i].trim()===key){j=i;break;}
    if(j>=0)pos=j+1;else out.splice(pos++,0,line);
  }
  return out.join('\n');
}
// How many lines of the previous read are gone from this one. A page that only grows loses none; a list that keeps only
// the rows near the viewport loses most of them (and its text does not have to get shorter for that).
function linesLost(prev,now){
  const a=prev.split('\n').map(x=>x.trim()).filter(Boolean).slice(0,5000);if(a.length<4)return {lost:0,share:0};
  const have=new Set(now.split('\n').map(x=>x.trim()));let lost=0;for(const x of a)if(!have.has(x))lost++;
  return {lost,share:lost/a.length};
}
async function scrollPage(page,mode,budgetMs,target=null,{innerList=false}={}){
  trackPage(page);
  const first=await scrollState(page,'state',0,target);
  const info={mode,inner_panel:first.inner,from:first.top,page_height_before:first.height};
  const done=async extra=>{const z=await scrollState(page,'state',0,target);return {...info,to:z.top,page_height_after:z.height,viewport:z.view,at_top:z.top<=0,at_bottom:z.top+z.view>=z.height-4,...extra};};
  const readText=()=>(target?target.evaluate(e=>e.innerText||''):page.evaluate(PAGE_TEXT,!!innerList)).catch(()=>'');
  if(mode==='top'||mode==='bottom'){
    await scrollState(page,mode,0,target);await quiet(page,Date.now()-200,{wait:300,limit:3000});
    if(mode==='bottom'){await scrollState(page,'bottom',0,target);await page.waitForTimeout(200).catch(()=>{});}   // content that loaded made the page longer
    return done({});
  }
  if(mode==='down'||mode==='up'){
    const since=Date.now();await scrollStep(page,mode==='down'?1:-1,target);await quiet(page,since,{wait:300,limit:3000});
    return done({});
  }
  if(mode!=='all')throw new Error('Unsupported scroll');
  // The whole page: from the top, one screen at a time, waiting for what each screen loads, until the bottom stops moving.
  const end=Date.now()+Math.max(3000,budgetMs);
  await scrollState(page,'top',0,target);await page.waitForTimeout(200).catch(()=>{});
  // 0.37.0: a results list that scrolls inside the page (beside a map) is part of "the whole page" too. Noted from the top.
  const lists=innerList&&!target&&!first.inner?(await page.evaluate(PANELS).catch(()=>[])).filter(p=>p.more_below&&p.screen_share>=20):[];
  let text=await readText(),longest=text.length,screens=0,reached=false,virtual=false,last=text;
  while(screens<40&&Date.now()<end){
    const since=Date.now(),{b}=await scrollStep(page,1,target);screens++;
    await quiet(page,since,{wait:250,limit:2500});
    const now=await readText();
    if(!virtual){const gone=linesLost(last,now);if(now.length<longest*0.8||gone.lost>=8||gone.share>0.15)virtual=true;}
    last=now;longest=Math.max(longest,now.length);
    text=virtual?mergeText(text,now):(now.length>=text.length?now:mergeText(text,now));
    let z=await scrollState(page,'state',0,target);
    if(z.top+z.view>=z.height-4){
      await page.waitForTimeout(500).catch(()=>{});const again=await scrollState(page,'state',0,target);
      if(again.height===z.height){reached=true;break;}
    }
  }
  let inner=null;
  if(lists.length){
    const p=lists[0],left=end-Date.now(),h=left>4000?(await page.evaluateHandle(PANEL_BY_ID,Number(p.id.slice(1))).catch(()=>null))?.asElement():null;
    if(h){
      const sub=await scrollPage(page,'all',left-1500,h);
      const now=await readText(),held=await h.evaluate(e=>(e.innerText||'').length).catch(()=>0);
      // A list that keeps every row is already in the page text; one that drops rows as it scrolls is added from its own read.
      const dropped=(sub.full_text||'').length>held*1.15;
      text=dropped?(now.length>=text.length?now:text)+'\n\n'+sub.full_text:(now.length>=text.length?now:mergeText(text,now));
      inner={id:p.id,label:p.label,screens:sub.screens,reached_bottom:sub.reached_bottom,...(dropped?{rows_dropped_while_scrolling:true}:{})};
    }else inner={id:p.id,label:p.label,read:false,note:'This list inside the page has more below and was not gone through (no time left). scroll=all with panel='+p.id+' reads it.'};
  }
  return {...await done({screens,reached_bottom:reached,...(inner?{inner_list:inner}:{}),...(reached?{}:{note:'Stopped before the end (a long or endless page). Call again with scroll=down to keep going from here.'})}),full_text:text};
}
// ---------- 0.37.0: find text on the page (read-only) ----------
// The exact phrase, ignoring case, spacing and the kind of quote mark or dash a site happens to use.
function findSource(query){
  const q=String(query||'').replace(/\s+/g,' ').trim().slice(0,120);
  return Array.from(q).map(ch=>ch===' '?'\\s+':"'\u2019\u2018".includes(ch)?"['\u2019\u2018]":'"\u201c\u201d'.includes(ch)?'["\u201c\u201d]':'-\u2010\u2011\u2013\u2014'.includes(ch)?'[-\u2010\u2011\u2013\u2014]':ch.replace(/[.*+?^${}()|[\]\\\/]/g,'\\$&')).join('');
}
function findInText(text,query,{max=20,context=160,first=1}={}){
  const src=findSource(query);if(!src)return {total:0,matches:[]};
  const re=new RegExp(src,'giu'),matches=[];let total=0,m;
  const tidy=x=>x.replace(/\s+/g,' ');
  while((m=re.exec(text))&&total<2000){
    total++;
    if(total>=first&&matches.length<max){
      const a=Math.max(0,m.index-context),z=Math.min(text.length,m.index+m[0].length+context);
      matches.push({n:total,offset:m.index,context:(a>0?'\u2026':'')+tidy(text.slice(a,m.index))+'\u00ab'+tidy(m[0])+'\u00bb'+tidy(text.slice(m.index+m[0].length,z))+(z<text.length?'\u2026':'')});
    }
    if(m[0].length===0)re.lastIndex++;
  }
  return {total,matches};
}
// Bring the n-th place the phrase appears into view (the smallest visible element that holds it).
const SHOW_MATCH=({src,n})=>{
  const re=()=>new RegExp(src,'giu');
  const vis=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&!e.closest('[aria-hidden="true"],[inert]');
  const roots=[document.body];for(let i=0;i<roots.length;i++){if(!roots[i])continue;for(const e of roots[i].querySelectorAll('*'))if(e.shadowRoot)roots.push(e.shadowRoot);}
  const hits=[];
  const visit=el=>{
    let inChild=false;
    for(const c of el.children||[]){if(/^(?:SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(c.tagName))continue;if(re().test(c.textContent||'')&&vis(c)){inChild=true;visit(c);}}
    if(!inChild){const m=(el.textContent||'').match(re());hits.push({el,count:m?m.length:1});}
  };
  for(const r of roots)if(r&&re().test(r.textContent||''))visit(r);
  let k=n,target=null;for(const h of hits){if(k<=h.count){target=h.el;break;}k-=h.count;}
  if(!target||!target.scrollIntoView)return {shown:false};
  target.scrollIntoView({block:'center',inline:'nearest'});
  const r=target.getBoundingClientRect();
  return {shown:true,in_view:r.bottom>0&&r.top<innerHeight};
};
async function snapshotSafe(page){
  try{return await snapshot(page);}
  catch(e){
    if(!/context was destroyed|navigat|detached|Target closed/i.test(String(e?.message)))throw e;
    await page.waitForLoadState('domcontentloaded',{timeout:15000}).catch(()=>{});await settle(page,1200);
    return snapshot(page);
  }
}
// The reviewed control in the live page. After a postback the page is rebuilt, so refs and
// positions shift, but a field keeps its id/name, label, type and options: fields (never buttons)
// may be re-found that way when exactly one control matches.
// 0.48.0 (web 0.59.0, speed S1; batch S s1: 108 of 108 presses refused "Control changed" on a 15,000-element page): a page over
// 120 controls lists only some of them, and a control the model found with a search (find) is not in a read without it. The server
// now sends that search with the step; when it did not (an older server, or a step built some other way), the driver searches once by
// the control's own words and finds it again by identity (findLive: the same element, or the only one with that identity). Never a
// neighbour: nothing found is still "Control changed".
async function liveControl(page,current,ctl,kind,mode){
  const live=findLive(current,ctl,kind,mode);
  // 0.49.0: a text target is listed only in a read that asks for its words, and a scripted element may be past the 40 that are listed
  if(live||!current||!(current.controls_truncated||current.navigation_truncated||ctl?.scripted))return live;
  const words=String(ctl?.label||ctl?.name||'').replace(/\s+/g,' ').trim().slice(0,80);
  if(!words||words===String(RUN.input?.find||'').trim())return null;
  let wide;try{wide=await snapshot(page,{find:words});}catch{return null;}
  return findLive(wide,ctl,kind,mode);
}
function findLive(current,ctl,kind,mode='full'){
  const same=c=>['tag','type','role','name','id','label','href','form_action'].every(k=>c[k]===ctl[k])&&JSON.stringify(c.options)===JSON.stringify(ctl.options);
  const byRef=current.controls.find(c=>c.ref===ctl.ref),numbered=c=>c.stable_id!==undefined&&c.stable_id!==null;
  // 0.51.1: in a list of rows with the same button, a row removed above moves the next row's button to this very place, with the same
  // words. It is the reviewed one only when it is the same element, or its row still reads the same (a page that rebuilt its list).
  const other=byRef&&numbered(byRef)&&numbered(ctl)&&byRef.stable_id!==ctl.stable_id&&((byRef.near||'')!==(ctl.near||'')||current.controls.some(c=>c!==byRef&&c.stable_id===ctl.stable_id&&same(c)));
  if(byRef&&!other&&byRef.selector===ctl.selector&&same(byRef))return byRef;
  // 0.39.0: the SAME element, listed at another place. A ref is a position in the list ("e14"), so one new control above
  // it (a toast, a new mail row, a tooltip) used to turn every control below into "the page changed". Its number does
  // not move while the element lives; with the same name, label and target it is the control that was reviewed.
  if(ctl.stable_id!==undefined&&ctl.stable_id!==null){const m=current.controls.filter(c=>c.stable_id===ctl.stable_id&&same(c));if(m.length===1)return m[0];}
  if((kind==='fill'||kind==='select')&&(ctl.id||ctl.name)){const m=current.controls.filter(same);if(m.length===1)return m[0];}
  // A routine click (the server's same-page mode: navigation and neutral clicks, never a final, commit or protected step)
  // on an app that rebuilt its list: the element is new, but exactly one control still has that tag, role, name, label
  // and target. Two alike, or none, is still "the page changed".
  if(kind==='click'&&mode==='page'&&(ctl.label||ctl.href)){const m=current.controls.filter(same);if(m.length===1)return m[0];}
  return null;
}
const sameValue=(got,want)=>{
  if(got===want)return true;const a=String(got||''),b=String(want||'');
  const alnum=x=>x.replace(/[^0-9a-z]/gi,'').toLowerCase(),digits=x=>x.replace(/\D/g,'');
  return alnum(a)===alnum(b)||(digits(b).length>=4&&digits(a)===digits(b));
};
async function fillReviewedField(locator,value,control,{typed=false}={}){
  // 0.45.0: an editable region (a search box built from a div) has no value: read its text instead
  // 0.45.9 (web 0.55.1, R3-A): the entry is read from the box that is in the page NOW. A box replaced as it is typed into (Outlook's
  // search box on focus, a framework re-render) leaves the old element detached but still holding the text, which looked confirmed
  // while the form sent nothing. A replaced box is looked up again: the live one must hold the entry, or the step fails as "not
  // attached" and the driver's usual retry (three tries at most, then "page changed") takes over. null = could not be read at all.
  const readEl=(el,editable)=>!el.isConnected?{gone:true}:{v:editable?String(el.innerText).replace(/\s+/g,' ').trim():('value' in el?String(el.value):null)};
  const read=async()=>{
    const r=await locator.evaluate(readEl,!!control.editable).catch(()=>null);
    if(!r)return null;
    if(!r.gone)return r.v;
    const now=locator.page?await locatorFor(locator.page(),control).catch(()=>null):null;
    const again=now?await now.evaluate(readEl,!!control.editable).catch(()=>null):null;
    if(again&&!again.gone&&again.v!==null&&sameValue(again.v,value))return again.v;
    throw new Error('Element is not attached to the DOM (the box was replaced and the entry is not in the new one)');
  };
  const viaKeyboard=(typed&&String(value).length<=LONG_FILL)||control.type==='tel'||/\b(date of birth|birth ?date|dob)\b/i.test(control.label);
  if(viaKeyboard){await locator.fill('');await locator.pressSequentially(value);}
  else await locator.fill(value);
  let got=await read(),method=viaKeyboard?'keyboard':'fill';
  // Masked inputs and framework-controlled fields can swallow a bulk fill: type it, then
  // fall back to the native value setter plus input/change events React/Vue listen for.
  // 0.46.2 (web 0.56.6): a long entry (a document for a text box) is never typed key by key: at 25 ms a key, 11,000 characters
  // take almost five minutes, the step runs out of time halfway and the box is left holding part of the text. fill() above is
  // already one insertion; when the box did not keep it, a long entry goes straight to the native setter below, and when that
  // does not hold either the entry is reported as not made (nothing is sent with it).
  if(got!==null&&!sameValue(got,value)&&!viaKeyboard&&String(value).length<=LONG_FILL){await locator.fill('');await locator.pressSequentially(value,{delay:25});got=await read();method='keyboard';}
  if(got!==null&&!sameValue(got,value)&&!control.editable){
    await locator.evaluate((el,v)=>{const proto=el instanceof HTMLTextAreaElement?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto,'value').set.call(el,v);el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));},value);
    got=await read();method='native_setter';
  }
  if(!typed)await locator.blur();   // 0.53.0: typed for the list it opens: leaving the box would close it
  // 0.45.9 (web 0.55.1, R3-A): a field whose value cannot be read back is NOT confirmed (it counted as confirmed, so a combined
  // send could go out with an entry nobody saw). The send waits; the server re-reads the page and the entry is redone.
  return got===null?{ok:false,method,unreadable:true}:{ok:sameValue(got,value),method};
}
// 0.53.0: a slider set to a value and read back: a range input, or one the page draws (role=slider with its numbers). The handle is dragged
// by the fraction, corrected at most twice, and the last steps are arrow keys, as a person would.
const SLIDER=e=>{const inp=e.tagName==='INPUT'&&e.type==='range',n=k=>{const v=inp?e[k[0]]:e.getAttribute(k[1]);return v===null||v===''?NaN:Number(v);};
  const min=n(['min','aria-valuemin']),max=n(['max','aria-valuemax']),now=n(['value','aria-valuenow']);let t=e;
  if(!inp){const w=e.getBoundingClientRect().width;for(let k=e.parentElement,i=0;k&&i<4;k=k.parentElement,i++)if(k.getBoundingClientRect().width>=Math.max(40,w*3)){t=k;break;}}
  const r=t.getBoundingClientRect(),h=e.getBoundingClientRect();
  return {inp,min:Number.isFinite(min)?min:0,max:Number.isFinite(max)?max:100,now,step:inp?Number(e.step)||1:1,track:{x:r.left,y:r.top,w:r.width,h:r.height},handle:{x:h.left+h.width/2,y:h.top+h.height/2}};};
async function slideTo(page,{h},want,effect){
  let s=await h.evaluate(SLIDER);if(!Number.isFinite(want)||want<s.min||want>s.max||!(s.max>s.min)||!(s.track.w>10))throw new Error('Manual input required: not a value of this slider');
  const near=()=>Math.abs(s.now-want)<=s.step/2,at=v=>s.track.x+s.track.w*(v-s.min)/(s.max-s.min),read=async()=>{await page.waitForTimeout(80);s=await h.evaluate(SLIDER);};
  const from=s.now;
  for(let i=0;i<3&&!near();i++){const y=s.inp?s.track.y+s.track.h/2:s.handle.y,x=Number.isFinite(s.now)?(s.inp?at(s.now):s.handle.x):s.handle.x;
    effect();await HANDS.drag(page,{x,y},{x:x+(at(want)-at(Number.isFinite(s.now)?s.now:s.min)),y});await read();}
  for(let i=0;i<40&&!near()&&Number.isFinite(s.now);i++){const was=s.now;if(i===0)await h.focus().catch(()=>{});await page.keyboard.press(want>s.now?'ArrowRight':'ArrowLeft');await read();if(s.now===was)break;}
  return {ok:near(),from,now:s.now,min:s.min,max:s.max};
}
function previewPage(input,text,projectUrl){
  const offset=input.offset??0,limit=input.max_chars??12000,hash=crypto.createHash('sha256').update(text,'utf8').digest('hex');
  if(!Number.isInteger(offset)||offset<0||offset>2000000||!Number.isInteger(limit)||limit<1||limit>20000)throw new Error('Invalid preview page');
  if(offset>0&&input.expected_sha256!==hash)return {ok:false,kind:'file_changed'};
  let content=text.slice(offset,offset+limit);
  while(Buffer.byteLength(JSON.stringify(content))>64000)content=content.slice(0,Math.floor(content.length*.8));
  const next=offset+content.length;
  return {ok:true,file:{name:input.file_name,project_url:projectUrl,content,offset,next_offset:next<text.length?next:null,
    visible_text_chars:text.length,sha256:hash,extraction:'rendered_preview',original_file_bytes_downloaded:false,
    note:'Only text exposed by the site’s current preview is available; this is not a byte-for-byte file download.'}};
}
const CHAT_OPS=['chatgpt_chats','chatgpt_chat','claude_chats','claude_chat'];
const LIBRARY_OPS=['chatgpt_library','chatgpt_library_file'];
const SOURCES_TAB=/^\s*(?:Sources|Files)\s*$/i;
// File entries in the JSON the Library page loads: any object with an id and a file-like name.
function libraryFiles(payloads){
  const out=[],ids=new Set(),FILE=/^[^\n\/\\]{1,240}\.[A-Za-z0-9]{1,6}$/;
  const str=(o,keys)=>{for(const k of keys)if(typeof o[k]==='string'&&o[k].trim())return o[k].trim();return '';};
  const num=(o,keys)=>{for(const k of keys)if(Number.isFinite(Number(o[k]))&&o[k]!==null&&o[k]!=='')return Number(o[k]);return null;};
  const when=v=>{if(v==null||v==='')return '';const n=Number(v);if(Number.isFinite(n)&&n>1e8)return new Date(n>1e12?n:n*1000).toISOString().slice(0,16).replace('T',' ')+' UTC';
    const d=new Date(String(v));return isNaN(d)?'':d.toISOString().slice(0,16).replace('T',' ')+' UTC';};
  const walk=(v,depth)=>{
    if(depth>8||out.length>=2000||!v||typeof v!=='object')return;
    if(Array.isArray(v)){for(const x of v)walk(x,depth+1);return;}
    const name=str(v,['name','file_name','filename','display_name','title']),id=str(v,['id','file_id','library_file_id','asset_id']);
    if(name&&id&&FILE.test(name)&&!ids.has(id)){
      ids.add(id);
      const size=num(v,['size','size_bytes','file_size','file_size_bytes','bytes']);
      out.push({name,...(str(v,['mime_type','mimeType','content_type','file_type'])?{type:str(v,['mime_type','mimeType','content_type','file_type'])}:{}),
        ...(size!=null?{size_bytes:size}:{}),...(when(v.created_at??v.create_time??v.uploaded_at??v.updated_at)?{created:when(v.created_at??v.create_time??v.uploaded_at??v.updated_at)}:{}),
        ...(str(v,['source','origin','kind','creation_source'])?{source:str(v,['source','origin','kind','creation_source']).slice(0,40)}:{}),
        ...(str(v,['conversation_title','chat_title'])?{chat:str(v,['conversation_title','chat_title']).slice(0,200)}:{})});
    }
    for(const x of Object.values(v))if(x&&typeof x==='object')walk(x,depth+1);
  };
  for(const p of payloads)walk(p,0);
  return out;
}
const CHAT_LINK={chatgpt:'^https://chatgpt\\.com/(?:g/g-p-[a-zA-Z0-9-]+/)?c/[a-zA-Z0-9-]{8,100}$',claude:'^https://claude\\.ai/chat/[a-fA-F0-9-]{20,64}$'};
const TURNS={
  chatgpt:{all:'[data-conversation-role],[data-message-author-role],article[data-turn],[data-testid^="conversation-turn-"]',user:'[data-conversation-role="user"],[data-message-author-role="user"],[data-turn="user"]'},
  claude:{all:'[data-testid="user-message"],.font-claude-response,.font-claude-message,[data-testid="assistant-message"]',user:'[data-testid="user-message"]'}
};
// Exact name first; otherwise case/space-insensitive, still requiring one unique match.
const norm=x=>String(x||'').replace(/\s+/g,' ').trim().toLowerCase();
function pick(list,name,key='name'){
  const exact=list.filter(x=>x[key]===name);if(exact.length)return exact;
  return list.filter(x=>norm(x[key])===norm(name));
}
// Lists chat links inside the project's main area only (never the global sidebar).
// Read-only: the only interactions are the Chats tab (if present) and scrolling.
async function projectChats(page,service,deadline){
  const main=page.locator('main,[role="main"]').first();
  if(service==='chatgpt'){
    const tab=main.getByRole('tab',{name:'Chats',exact:true});
    if(await tab.count()===1&&await tab.getAttribute('aria-selected')!=='true')await tab.click({timeout:10000});
  }
  const pattern=CHAT_LINK[service];
  await page.waitForFunction(re=>{const m=document.querySelector('main,[role="main"]');if(!m)return false;
    return [...m.querySelectorAll('a[href]')].some(a=>new RegExp(re).test(a.href))||/no chats|start a (?:new )?chat|no conversations/i.test(m.innerText||'');},pattern,{timeout:Math.min(15000,Math.max(1000,deadline-Date.now()-8000))}).catch(()=>{});
  // 0.21.1 (Nov 7, "the agent can't see my newer chats"): ChatGPT first paints the project's chat list from its local cache and
  // replaces it with the server's list a moment later. Reading at the first paint returned an old list without the newest chats.
  // Wait for the network to go quiet, then re-read until the first rows are the same twice in a row.
  await page.waitForLoadState('networkidle',{timeout:Math.min(8000,Math.max(500,deadline-Date.now()-10000))}).catch(()=>{});
  const head=async()=>page.evaluate(re=>{const m=document.querySelector('main,[role="main"]');if(!m)return '';
    return [...m.querySelectorAll('a[href]')].map(a=>a.href.split('?')[0]).filter(u=>new RegExp(re).test(u)).slice(0,12).join('|');},pattern);
  let prev=await head();
  for(let i=0;i<5&&Date.now()<deadline-9000;i++){
    await page.waitForTimeout(1500);
    const now=await head();
    if(now&&now===prev)break;
    prev=now;
  }
  // 0.38.5 (Nov 18, "it shows exactly 50 chats"): both of these lists are virtualized — rows above the viewport are
  // removed from the DOM as you scroll. Each round used to REPLACE the result, so once scrolling stopped adding more
  // than it dropped, `found.length <= chats.length` ended the loop and kept the first window. A project with 50+ chats
  // reported exactly its window. Accumulate by url across rounds instead, and stop only after two rounds that add
  // nothing new, so a slow-loading row does not end the walk either.
  const byUrl=new Map();
  let idle=0;
  for(let i=0;i<40&&Date.now()<deadline-6000&&idle<2;i++){
    const found=await page.evaluate(re=>{
      const m=document.querySelector('main,[role="main"]');if(!m)return [];
      const seen=new Set(),out=[];
      // A date or relative time shown on the row ("Nov 6", "2 hours ago", "Yesterday", <time datetime>), so the order can be checked.
      const DATE=/^(?:today|yesterday|\d+\s*(?:m|min|minutes?|h|hrs?|hours?|d|days?|w|weeks?|mo|months?)\s*ago|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:,\s*\d{4})?|\d{1,2}\/\d{1,2}(?:\/\d{2,4})?)$/i;
      for(const a of m.querySelectorAll('a[href]')){
        const u=a.href.split('?')[0];if(!new RegExp(re).test(u)||seen.has(u))continue;seen.add(u);
        const row=a.closest('li,[role="listitem"]')||a;
        const t=row.querySelector('time');
        const lines=(a.innerText||a.textContent||'').split('\n').map(x=>x.trim()).filter(Boolean);
        const rowLines=(row.innerText||'').split('\n').map(x=>x.trim()).filter(Boolean);
        const when=(t&&(t.getAttribute('datetime')||t.innerText||'').trim())||rowLines.find(x=>DATE.test(x))||'';
        const title=(a.getAttribute('aria-label')||lines[0]||'').replace(/\s+/g,' ').trim().slice(0,300);
        out.push({title,url:u,position:out.length+1,...(when?{updated:when.slice(0,40)}:{}),preview:lines.slice(title===lines[0]?1:0).filter(x=>x!==when).join(' ').slice(0,200)});
      }
      const last=[...m.querySelectorAll('a[href]')].filter(a=>new RegExp(re).test(a.href.split('?')[0])).at(-1);
      last?.scrollIntoView({block:'end'});
      return out.slice(0,500);
    },pattern);
    let added=0;
    for(const c of found)if(!byUrl.has(c.url)){byUrl.set(c.url,{...c,position:byUrl.size+1});added++;}
    idle=added?0:idle+1;
    if(byUrl.size>=500)break;
    await page.waitForTimeout(900);
  }
  return [...byUrl.values()];
}
// 0.32.2 (Nov 9, "the reader returned overlapping portions"): ChatGPT draws only part of a long conversation and loads older
// turns as you scroll, so every rendered read could differ. When the chat page opens, ChatGPT itself downloads the whole
// conversation (GET /backend-api/conversation/<id>); the runner reads that response passively (no extra request, no click)
// and walks the visible branch from current_node back to the root. Files the owner attached are listed by name.
const CONVO_PATH=/^\/backend-api\/conversation\/[0-9a-fA-F-]{8,100}$/;
function utc(t){const n=Number(t);return Number.isFinite(n)&&n>0?new Date(n*1000).toISOString().slice(0,16).replace('T',' ')+' UTC':'';}
function conversationTurns(data){
  const map=data&&typeof data.mapping==='object'&&data.mapping?data.mapping:{};
  const chain=[],seen=new Set();
  for(let id=data?.current_node;id&&map[id]&&!seen.has(id)&&chain.length<5000;id=map[id].parent){seen.add(id);chain.push(map[id]);}
  chain.reverse();
  const turns=[],attachments=[];
  for(const n of chain){
    const m=n&&n.message;if(!m)continue;
    const role=m.author&&m.author.role;if(role!=='user'&&role!=='assistant')continue;
    const md=m.metadata||{};if(md.is_visually_hidden_from_conversation)continue;
    const c=m.content||{};
    if(!['text','multimodal_text'].includes(c.content_type))continue;     // tool calls, reasoning, browsing results: not conversation text
    let text=(Array.isArray(c.parts)?c.parts:[]).map(x=>typeof x==='string'?x:(x&&/image/.test(String(x.content_type||''))?'[image]':'')).filter(Boolean).join('\n').trim();
    const att=(Array.isArray(md.attachments)?md.attachments:[]).map(a=>({name:String(a&&a.name||'').replace(/\s+/g,' ').trim().slice(0,200),mime:String(a&&a.mime_type||'').slice(0,100),size:Number(a&&a.size)||0,when:utc(m.create_time)})).filter(a=>a.name);
    if(att.length){attachments.push(...att);text=(text?text+'\n':'')+att.map(a=>'[Attached file: '+a.name+(a.mime?' ('+a.mime+')':'')+']').join('\n');}
    if(!text)continue;
    const who=role==='user'?'User':'Assistant',when=utc(m.create_time);
    const last=turns[turns.length-1];
    if(last&&last.role===who&&who==='Assistant'){last.text+='\n\n'+text;continue;}       // one answer split around tool calls
    turns.push({role:who,text,when});
  }
  return {turns,attachments,title:String(data&&data.title||'').replace(/\s+/g,' ').trim().slice(0,300),updated:utc(data&&data.update_time),created:utc(data&&data.create_time)};
}
// Collects every turn, including text deferred by content-visibility, via the DOM (fallback when the conversation data
// was not seen). Scrolls to the top until the number of turns stops growing; complete=false when time ran out first.
async function chatTranscript(page,service,deadline){
  const spec=TURNS[service];
  const found=await page.waitForFunction(sel=>document.querySelectorAll(sel).length>0,spec.all,{timeout:Math.min(25000,Math.max(1000,deadline-Date.now()-7000))}).then(()=>true,()=>false);
  if(!found)return [];
  let last=-1,stable=0,complete=false;
  for(let i=0;i<60&&Date.now()<deadline-8000;i++){
    const n=await page.locator(spec.all).count();
    if(n===last){if(++stable>=3){complete=true;break;}}else{stable=0;last=n;}
    await page.evaluate(sel=>{document.querySelector(sel)?.scrollIntoView({block:'start'});
      for(const e of document.querySelectorAll('main *')){if(e.scrollHeight>e.clientHeight+50&&getComputedStyle(e).overflowY!=='visible')e.scrollTop=0;}},spec.all);
    await page.waitForTimeout(900);
  }
  const turns=await page.evaluate(spec=>{
    const nodes=[...document.querySelectorAll(spec.all)].filter((e,_,all)=>!all.some(o=>o!==e&&o.contains(e)));
    const collect=n=>{
      if(n.nodeType===Node.TEXT_NODE)return n.nodeValue||'';
      if(n.nodeType!==Node.ELEMENT_NODE||['SCRIPT','STYLE','BUTTON','SVG','svg','INPUT','TEXTAREA'].includes(n.tagName)||n.getAttribute('aria-hidden')==='true'||n.classList.contains('sr-only'))return '';
      if(/^H[1-6]$/.test(n.tagName)&&/^(?:you|chatgpt|claude) said:?$/i.test((n.textContent||'').trim()))return '';
      const text=[...n.childNodes].map(collect).join('');
      return /^(?:P|H[1-6]|DIV|LI|TR|PRE|BLOCKQUOTE|TABLE|UL|OL)$/.test(n.tagName)?'\n'+text+'\n':text;
    };
    // Role from whichever role attribute the site currently uses, on the turn or inside it.
    const ROLE_ATTRS=['data-conversation-role','data-message-author-role','data-turn'];
    const roleOf=e=>{
      const r=ROLE_ATTRS.map(a=>e.getAttribute(a)||e.querySelector('['+a+']')?.getAttribute(a)).find(Boolean)||((e.matches(spec.user)||e.querySelector(spec.user))?'user':'assistant');
      return r==='user'?'User':r==='assistant'?'Assistant':r.charAt(0).toUpperCase()+r.slice(1,40);
    };
    // If a role marker holds no text itself, read the largest enclosing block that still
    // contains only that one marker (the site may tag a sibling of the message body).
    const main=document.querySelector('main,[role="main"]')||document.body;
    const blockFor=m=>{let c=m;while(c.parentElement&&c.parentElement!==main&&c.parentElement!==document.body&&nodes.filter(n=>c.parentElement.contains(n)).length===1)c=c.parentElement;return c;};
    const clean=x=>x.replace(/[ \t]+\n/g,'\n').replace(/\n{3,}/g,'\n\n').trim();
    return nodes.map(e=>{let text=clean(collect(e));if(!text)text=clean(collect(blockFor(e)));return {role:roleOf(e),text};}).filter(t=>t.text);
  },spec);
  turns.complete=complete;
  return turns;
}
// Structure only (tag/attribute names and counts), never conversation text: used to
// repair selectors when a site changes its markup.
async function domProbe(page,markerSelector='',rootSelector='main,[role="main"]'){
  try{return await Promise.race([page.evaluate(([markerSelector,rootSelector])=>{
    const root=[...document.querySelectorAll(rootSelector)].at(-1)||document.querySelector('main,[role="main"]')||document.body,count={},testids={},attrs={};
    const bump=(o,k)=>{o[k]=(o[k]||0)+1;};
    for(const e of root.querySelectorAll('*')){
      bump(count,e.tagName.toLowerCase());
      for(const a of e.getAttributeNames())if(a.startsWith('data-'))bump(attrs,a+(['data-turn','data-message-author-role','data-conversation-role','data-is-streaming'].includes(a)?'='+e.getAttribute(a):''));
      const t=e.getAttribute('data-testid');if(t)bump(testids,t.replace(/[0-9a-f-]{8,}|\d+/gi,'#'));
    }
    const top=o=>Object.fromEntries(Object.entries(o).sort((a,b)=>b[1]-a[1]).slice(0,30));
    return {path_kind:location.pathname.replace(/[0-9a-zA-Z-]{8,}/g,'#'),has_main:!!document.querySelector('main,[role="main"]'),
      main_text_chars:(root.innerText||'').length,articles:root.querySelectorAll('article').length,tags:top(count),data_testids:top(testids),data_attrs:top(attrs),
      markers:markerSelector?[...document.querySelectorAll(markerSelector)].slice(0,12).map(m=>{let depth=0,c=m;while(c&&c!==root){depth++;c=c.parentElement;}
        return {tag:m.tagName.toLowerCase(),own_text_chars:(m.textContent||'').trim().length,children:m.children.length,depth,parent_text_chars:(m.parentElement?.textContent||'').trim().length,parent_children:m.parentElement?.children.length||0};}):[]};
  },[markerSelector,rootSelector]),new Promise(r=>setTimeout(()=>r(null),4000))]);}catch{return null;}
}
const MAX_ORIGINAL=20*1024*1024;
// 0.34.3: all three Office formats are zip files; the first part folder names the format (before, a .pptx or .xlsx
// original was handed to the Word reader and failed).
function zipKind(b){
  const names=b.subarray(0,Math.min(b.length,4*1024*1024)).toString('latin1');
  if(/ppt\/(?:presentation|slides\/)/.test(names))return 'pptx';
  if(/xl\/(?:workbook|worksheets\/)/.test(names))return 'xlsx';
  if(/word\/document/.test(names))return 'docx';
  const tail=b.subarray(Math.max(0,b.length-2*1024*1024)).toString('latin1');   // central directory sits at the end
  return /ppt\//.test(tail)?'pptx':/xl\//.test(tail)?'xlsx':'docx';
}
// 0.38.5 (Nov 18, "ChatGPT shows no preview for .eml files"): a saved email is plain RFC 5322 text with no magic
// bytes, so kindOf returned null and a captured response was thrown away — and message/rfc822 was not in the
// patterns below, so it was never captured in the first place. The server has decoded .eml since 0.32.3
// (docread.email_text, nested messages and attachments included); only these three allow-lists were missing it.
const RFC5322=/^(?:From|To|Cc|Subject|Date|Received|Return-Path|Delivered-To|Message-ID|MIME-Version|Content-Type|X-[A-Za-z0-9-]+):/im;
const emlLike=b=>{
  const head=b.subarray(0,65536).toString('latin1').replace(/\r\n/g,'\n').split('\n\n')[0];
  const names=new Set((head.match(RFC5322.source?new RegExp(RFC5322.source,'gim'):/$^/g)||[]).map(x=>x.split(':')[0].toLowerCase()));
  return ['from','date','subject','to'].filter(n=>names.has(n)).length>=3
    && ['mime-version','content-type','received','message-id'].some(n=>names.has(n));
};
const kindOf=b=>b.length>4&&b.subarray(0,4).toString('latin1')==='%PDF'?'pdf':b.length>4&&b[0]===0x50&&b[1]===0x4b?zipKind(b):(b.length>32&&emlLike(b)?'eml':null);
const ORIGINAL_TYPE=/application\/pdf|wordprocessingml|presentationml|spreadsheetml|application\/octet-stream|message\/rfc822/;
const ORIGINAL_EXT=/\.(?:pdf|docx|pptx|xlsx|eml)(?:$|\?)/i;
// Full original bytes from a captured viewer response; if the viewer used range requests
// (206), re-fetch the same URL from inside the page (read-only GET, same session).
async function captureOriginal(page,responses){
  for(const r of responses.slice(-6).reverse()){
    try{
      const len=Number(r.headers()['content-length']||0);if(len>MAX_ORIGINAL)continue;
      if(r.status()===200){const b=await r.body();if(b.length<=MAX_ORIGINAL&&kindOf(b))return {kind:kindOf(b),bytes_b64:b.toString('base64'),size:b.length};}
      const b64=await page.evaluate(async([url,max])=>{
        const res=await fetch(url,{credentials:'include'});if(!res.ok)return null;
        const buf=new Uint8Array(await res.arrayBuffer());if(buf.length>max)return null;
        let s='';for(let i=0;i<buf.length;i+=32768)s+=String.fromCharCode.apply(null,buf.subarray(i,i+32768));return btoa(s);
      },[r.url(),MAX_ORIGINAL]).catch(()=>null);
      if(b64){const b=Buffer.from(b64,'base64');if(kindOf(b))return {kind:kindOf(b),bytes_b64:b64,size:b.length};}
    }catch{}
  }
  return null;
}
const MOBILE={width:412,height:915},DESKTOP={width:1280,height:800};
const LOGIN_URL=/sign.?in|log.?in|\/auth|\/sso|password|verify|mfa|otp/i;
async function probePoint(page,x,y){
  return page.evaluate(([x,y])=>{
    if(!(x>=0&&y>=0&&x<innerWidth&&y<innerHeight))return {in_viewport:false};
    let e=document.elementFromPoint(x,y);
    while(e&&e.shadowRoot){const inner=e.shadowRoot.elementFromPoint(x,y);if(!inner||inner===e)break;e=inner;}
    // 0.49.0: a focus wrapper (tabindex="-1" with no role) is not the thing under the pointer: its text was taken as the target's label
    const hit=e&&(e.closest('button,a[href],input,select,textarea,label,[role="button"],[role="link"],[role="option"],[role="tab"],[role="menuitem"],[role="checkbox"],[role="radio"],[onclick],[tabindex]:not([tabindex="-1"]),[tabindex="-1"][role]')||e);
    if(!hit)return {in_viewport:true,found:false};
    const label=(hit.getAttribute('aria-label')||hit.innerText||hit.value||hit.getAttribute('title')||hit.getAttribute('alt')||'').replace(/\s+/g,' ').trim().slice(0,120);
    const PICTURE='img,canvas,svg,picture,figure';
    const media=hit.matches(PICTURE)||(!(hit.innerText||'').trim()&&!hit.matches('button,a[href],input,select,textarea,label')&&!!hit.querySelector('img,canvas,svg')&&!hit.querySelector('button,a[href],input,select,textarea'));
    const box=hit.getBoundingClientRect();
    return {in_viewport:true,found:true,media,w:Math.round(box.width),h:Math.round(box.height),tag:hit.tagName.toLowerCase(),type:typeof hit.type==='string'?hit.type.toLowerCase():'',role:hit.getAttribute('role')||'',label,
      href:hit.tagName==='A'?hit.href:'',form_action:(f=>{if(!f)return '';if(typeof f.action==='string')return f.action;const a=f.getAttribute('action');try{return a?new URL(a,f.baseURI).href:f.ownerDocument.URL;}catch(_){return '';}})(hit.form),described:(hit.getAttribute('aria-describedby')||'').split(/\s+/).filter(Boolean).map(id=>document.getElementById(id)?.textContent||'').join(' ').replace(/\s+/g,' ').trim().slice(0,160)};
  },[x,y]);
}
// 0.46.3: the largest picture of the page. Returns null when the page has none (the caller then takes the ordinary screenshot).
// Tried first (Chrome 150, Dec 9): a screenshot of the picture's rectangle with a scale factor. It only enlarges what is already
// drawn, so a detail of 6 px in a 1600 px picture shown 400 px wide stayed a smear. What gives the real pixels:
//   an <img> larger than it is shown   the file the page already loaded, from the browser's own store (CDP
//                                      Page.getResourceContent: no request leaves, no script runs in the page), or a data: address
//   a <canvas> larger than it is shown its own bitmap (toDataURL; a canvas the page may not read is skipped)
//   anything else                      the rectangle as the page draws it, also when it is below the fold (nothing is scrolled)
const FIGURE_KINDS=[['image/jpeg',b=>b[0]===0xff&&b[1]===0xd8&&b[2]===0xff],['image/png',b=>b.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))],
  ['image/gif',b=>b.subarray(0,4).toString('latin1')==='GIF8'],['image/webp',b=>b.subarray(0,4).toString('latin1')==='RIFF'&&b.subarray(8,12).toString('latin1')==='WEBP']];
const imageKind=b=>b&&b.length>16?(FIGURE_KINDS.find(([,is])=>is(b))||[null])[0]:null;
const FIGURE_SELECTOR='img,canvas,svg,video';
async function figureShot(page,context){
  const found=await page.evaluate(([MIN,SEL])=>{
    const out=[];
    [...document.querySelectorAll(SEL)].forEach((e,idx)=>{
      const r=e.getBoundingClientRect(),st=getComputedStyle(e);
      if(r.width<MIN||r.height<MIN||st.visibility==='hidden'||st.display==='none'||Number(st.opacity)===0)return;
      if(e.closest('[aria-hidden="true"],nav,header,footer,[role="banner"],[role="navigation"]'))return;
      if(e.tagName.toLowerCase()==='svg'&&e.closest('button,a,[role="button"]'))return;               // an icon inside a control
      const tag=e.tagName.toLowerCase();
      const nw=tag==='img'?e.naturalWidth:tag==='canvas'?e.width:tag==='video'?e.videoWidth:0,nh=tag==='img'?e.naturalHeight:tag==='canvas'?e.height:tag==='video'?e.videoHeight:0;
      if(tag==='img'&&!(e.complete&&nw>0))return;                                                    // not loaded: nothing to read
      const vw=Math.max(0,Math.min(r.right,innerWidth)-Math.max(r.left,0)),vh=Math.max(0,Math.min(r.bottom,innerHeight)-Math.max(r.top,0));
      const src=tag==='img'?String(e.currentSrc||e.src||''):'';
      out.push({idx,tag,x:r.left+scrollX,y:r.top+scrollY,w:r.width,h:r.height,nw,nh,seen:vw*vh,area:r.width*r.height,src:src.length<=6_000_000?src:'',
        alt:(e.getAttribute('alt')||e.getAttribute('aria-label')||e.getAttribute('title')||'').replace(/\s+/g,' ').trim().slice(0,160)});
    });
    // what is on screen comes first (the question is about what the assistant is looking at), then the largest
    out.sort((a,b)=>(b.seen>0)-(a.seen>0)||b.area-a.area);
    return {count:out.length,best:out[0]||null};
  },[FIGURE_MIN,FIGURE_SELECTOR]);
  const f=found&&found.best;if(!f)return null;
  const larger=f.nw>0&&f.nh>0&&Math.max(f.nw/f.w,f.nh/f.h)>1.15&&Math.max(f.nw,f.nh)<=FIGURE_SIDE_MAX;
  let image=null,type='image/jpeg',how='',sent=null,cdp=null;
  try{cdp=await context.newCDPSession(page);}catch{}
  try{
    if(larger&&f.tag==='img'){
      let bytes=null;
      const data=/^data:image\/(?:png|jpeg|webp|gif);base64,([A-Za-z0-9+/=\s]+)$/.exec(f.src);
      if(data)bytes=Buffer.from(data[1],'base64');
      else if(cdp&&/^https?:\/\//.test(f.src)){
        try{
          await within(cdp.send('Page.enable'),4000);
          const tree=await within(cdp.send('Page.getFrameTree'),4000);
          const got=tree&&tree!=='timeout'?await within(cdp.send('Page.getResourceContent',{frameId:tree.frameTree.frame.id,url:f.src}),10000):null;
          if(got&&got!=='timeout'&&got.base64Encoded&&got.content)bytes=Buffer.from(got.content,'base64');
        }catch{}
      }
      const kind=imageKind(bytes);
      if(kind&&bytes.length<=FIGURE_BYTES){image=bytes;type=kind;how='the picture file the page loaded';sent=[f.nw,f.nh];}
    }
    if(!image&&larger&&f.tag==='canvas'){
      const url=await page.evaluate(([SEL,idx])=>{try{return document.querySelectorAll(SEL)[idx].toDataURL('image/png');}catch(_){return '';}},[FIGURE_SELECTOR,f.idx]).catch(()=>'');
      const bytes=/^data:image\/png;base64,/.test(url||'')?Buffer.from(url.slice(22),'base64'):null;
      if(imageKind(bytes)==='image/png'&&bytes.length<=FIGURE_BYTES){image=bytes;type='image/png';how='the canvas\'s own pixels';sent=[f.nw,f.nh];}
    }
    if(!image&&cdp){
      const clip={x:Math.max(0,Math.floor(f.x)),y:Math.max(0,Math.floor(f.y)),width:Math.ceil(f.w),height:Math.ceil(f.h),scale:1};
      const shot=await within(cdp.send('Page.captureScreenshot',{format:'jpeg',quality:90,clip,captureBeyondViewport:true}),15000).catch(()=>null);
      if(shot&&shot!=='timeout'&&shot.data){image=Buffer.from(shot.data,'base64');how='as the page shows it';sent=[clip.width,clip.height];}
    }
  }finally{if(cdp)await cdp.detach().catch(()=>{});}
  if(!image&&f.seen>0){   // no CDP session (an unusual browser): the part on screen
    const v=await page.evaluate(()=>({x:scrollX,y:scrollY,w:innerWidth,h:innerHeight}));
    const x=Math.max(0,f.x-v.x),y=Math.max(0,f.y-v.y),w=Math.min(f.w,v.w-x),h=Math.min(f.h,v.h-y);
    if(w>=FIGURE_MIN&&h>=FIGURE_MIN){image=await page.screenshot({type:'jpeg',quality:90,clip:{x,y,width:w,height:h},timeout:15000});how='the part on screen, as the page shows it';sent=[Math.round(w),Math.round(h)];}
  }
  if(!image||image.length>FIGURE_BYTES)return null;
  return {image,type,info:{tag:f.tag,alt:f.alt,natural:f.nw>0?[f.nw,f.nh]:null,shown:[Math.round(f.w),Math.round(f.h)],sent,type,how,
    on_screen:f.seen>0,whole_on_screen:f.seen>=f.area-1,pictures_on_page:found.count}};
}
// Phase 2 (0.17.0): traces and page archives go only to the broker's inbox; the broker moves them to its own state.
const INBOX_PREFIX='/run/procurator-web/inbox/';
function inboxPath(p,ext){return typeof p==='string'&&p.startsWith(process.env.PROCURATOR_INBOX_PREFIX||INBOX_PREFIX)&&!p.includes('..')&&p.endsWith(ext)?p:null;}
// ---------------------------------------------------------------------------------------------------------------------
// 0.40.0 (Nov 19): a reader for Outlook on the web, in the browser the owner is already signed in to.
//
// Why: finding and reading one mail through generic steps (read the page, pick one control, press it, read the page again)
// took 14 steps and about 25 minutes on Nov 19. These three operations do the same reading in one driver run each:
//   outlook_search  type a query in Outlook's own search box, run it, and return the result rows (scrolling for more)
//   outlook_list    return the rows of a folder (Inbox by default)
//   outlook_open    open one row and return the whole conversation as text
// They only read. What they press: the search box, Return in it, a result row (on its subject text, never on the row's
// hover buttons: flag, pin, delete), and a collapsed message's header to unfold it. Opening an unread mail marks it read,
// as it does for a person. Built from the live page's structure on Nov 19 (inspected with all mail text masked):
//   #topSearchInput                                    the search box (role combobox)
//   #MailList [role=listbox] [role=option][data-convid]  one row per conversation; the list is virtual (only ~8 rows exist)
//   #MailList [data-testid=virtuoso-scroller]            what scrolls
//   row: span[title=address] sender · span[title=full date] date, beside the subject · preview · .fui-InteractionTag folder
//   #ReadingPaneContainerId [data-itempart-id]           one per message; > [aria-expanded]; body [id^=UniqueMessageBody]
//   [aria-label^="From:"] [aria-label^="To:"] [aria-label^="Cc:"] [data-testid=SentReceivedSavedTime]
const OUTLOOK_HOST=/^(outlook\.cloud\.microsoft|outlook\.office\.com|outlook\.office365\.com|outlook\.live\.com)$/i;
// Tests drive a stand-in page on this machine. Only code that loads this file as a library can set it; the driver process
// (which is how every real operation runs) takes its input from the server and has no way to.
let outlookTestHost=null;
const allowOutlookStandIn=host=>{outlookTestHost=host;};
const OUTLOOK_FOLDERS=['inbox','sentitems','drafts','archive','deleteditems','junkemail'];
// Runs in the page. The rows that exist right now, top to bottom.
const OUTLOOK_ROWS=()=>{
  const clean=s=>String(s==null?'':s).replace(/\s+/g,' ').trim();
  return Array.from(document.querySelectorAll('#MailList [role="option"][data-convid]')).filter(r=>r.getClientRects().length).map(r=>{
    const titled=Array.from(r.querySelectorAll('span[title]'));
    const date=titled.find(s=>/\d{1,2}:\d{2}/.test(s.getAttribute('title')||''))||null;
    const line=date?date.parentElement:null;
    // The sender is the first text of the line above the subject. One sender carries its address as a title; a conversation
    // with several senders lists their names with no title at all (seen on the live inbox, Nov 19).
    const top=line&&line.parentElement?line.parentElement.firstElementChild:null;
    const who=(top&&top!==line?Array.from(top.querySelectorAll('span')).find(s=>clean(s.textContent)&&!s.closest('button')):null)||titled.find(s=>s!==date&&clean(s.textContent)&&!s.closest('button'))||null;
    const subject=line?clean((line.querySelector('div span')||{}).textContent):'';
    const below=line&&line.nextElementSibling?line.nextElementSibling:null;
    const tag=r.querySelector('.fui-InteractionTag');
    const preview=below&&below.firstElementChild&&!below.firstElementChild.contains(tag)?clean(below.firstElementChild.textContent):'';
    const files=Array.from(new Set(Array.from(r.querySelectorAll('div[title]')).map(e=>clean(e.getAttribute('title'))).filter(t=>t.length<200&&/\.[A-Za-z0-9]{2,5}$/.test(t))));
    const label=clean(r.getAttribute('aria-label'));
    const address=who?clean(who.getAttribute('title')):'';
    const out={id:r.getAttribute('data-convid'),from:who?clean(who.textContent):'',subject,date:date?clean(date.getAttribute('title')):'',preview:preview.slice(0,220)};
    if(/^[^\s@]+@[^\s@]+$/.test(address))out.from_address=address;
    if(tag&&clean(tag.textContent))out.folder=clean(tag.textContent);
    if(files.length)out.attachments=files.slice(0,8);
    // 0.59.2: Outlook's own words in English and in Spanish (a Spanish Outlook: every mail read as "not unread", Dec 22)
    if(r.querySelector('button[title="Mark as read" i],button[title="Marcar como leído" i],button[title="Marcar como leída" i]')||/^(?:\S+ ){0,3}(?:Unread|No le[ií]d[oa]s?|Sin leer)(?![\wáéíóúñ])/.test(label))out.unread=true;
    if(r.querySelector('button[aria-label="Expand conversation" i],button[aria-label="Collapse conversation" i],button[aria-label="Expandir conversación" i],button[aria-label="Contraer conversación" i]'))out.conversation=true;
    if(!out.from||!out.subject)out.label=label.slice(0,300);       // the page changed shape: what Outlook itself says of the row
    return out;
  });
};
// Runs in the page. Where the list stands: is a search showing, how many rows, can it scroll further.
const OUTLOOK_STATE=()=>{
  const sc=document.querySelector('#MailList [data-testid="virtuoso-scroller"]');
  const rows=Array.from(document.querySelectorAll('#MailList [role="option"][data-convid]')).filter(r=>r.getClientRects().length);
  const box=document.querySelector('#topSearchInput');
  // A search is showing: its "leave the search" button or its heading, in English or Spanish; or, in any language, rows that Outlook
  // numbers 0 of 0, as it does only for search results (the live page, Nov 19).
  const search=!!document.querySelector('button[aria-label="Exit search" i],button[aria-label="Salir de la búsqueda" i],button[aria-label="Salir de búsqueda" i],button[aria-label="Cerrar búsqueda" i]')||
    Array.from(document.querySelectorAll('[aria-label="Message list" i] [role="heading"],[aria-label="Lista de mensajes" i] [role="heading"],[data-app-section="MessageList"] [role="heading"]')).some(h=>/^(?:results|resultados)$/i.test((h.textContent||'').trim()))||
    (rows.length>0&&rows.every(r=>r.getAttribute('aria-setsize')==='0'));
  return {box:!!box,search,lang:String(document.documentElement.getAttribute('lang')||'').slice(0,2).toLowerCase(),
    rows:rows.length,first:rows[0]?rows[0].getAttribute('data-convid'):null,list:!!document.querySelector('#MailList'),
    top:sc?Math.round(sc.scrollTop):0,end:sc?sc.scrollTop+sc.clientHeight>=sc.scrollHeight-4:true,
    sign_in:!!document.querySelector('input[type="password"],input[name="loginfmt"]')};
};
// Runs in the page. Scrolls the list: 'top', or one screen down. Returns whether it moved.
const OUTLOOK_SCROLL=where=>{
  const sc=document.querySelector('#MailList [data-testid="virtuoso-scroller"]');if(!sc)return false;
  const was=sc.scrollTop;sc.scrollTop=where==='top'?0:sc.scrollTop+Math.round(sc.clientHeight*0.85);return sc.scrollTop!==was;
};
// Runs in the page. A point on the row's own text that a click can safely land on: inside the row, and not on a button,
// a checkbox, a link or the delete strip that Outlook shows on the row. Null when the row is not there or no such point.
const OUTLOOK_POINT=id=>{
  const row=Array.from(document.querySelectorAll('#MailList [role="option"][data-convid]')).find(r=>r.getAttribute('data-convid')===id);
  if(!row)return null;
  row.scrollIntoView({block:'center'});
  const titled=Array.from(row.querySelectorAll('span[title]'));
  const date=titled.find(s=>/\d{1,2}:\d{2}/.test(s.getAttribute('title')||''));
  const targets=[date&&date.parentElement?date.parentElement.querySelector('div span'):null,titled.find(s=>s!==date&&(s.textContent||'').trim()),row].filter(Boolean);
  for(const t of targets){
    const b=t.getBoundingClientRect();if(b.width<4||b.height<4)continue;
    const x=Math.round(b.left+Math.min(b.width/2,60)),y=Math.round(b.top+b.height/2);
    const at=document.elementFromPoint(x,y);
    if(at&&row.contains(at)&&!at.closest('button,a,input,[role="checkbox"],[role="button"],[title="Delete" i],[title="Eliminar" i]'))return {x,y,selected:row.getAttribute('aria-selected')==='true'};
  }
  return {blocked:true};
};
// Runs in the page. Unfolds one collapsed message of the open conversation (its header toggles it). Returns how many are left.
const OUTLOOK_UNFOLD=()=>{
  const pane=document.querySelector('#ReadingPaneContainerId')||document;
  const folded=Array.from(pane.querySelectorAll('[data-itempart-id] > [aria-expanded="false"]'));
  if(!folded.length)return 0;
  const head=folded[0].querySelector('[aria-label^="From:" i],[aria-label^="De:" i]');
  ((head&&head.closest('div[tabindex]'))||folded[0]).click();
  return folded.length;
};
// Runs in the page. The open conversation as text.
const OUTLOOK_MESSAGE=o=>{
  const clean=s=>String(s==null?'':s).replace(/\s+/g,' ').trim();
  const pane=document.querySelector('#ReadingPaneContainerId');
  if(!pane||!pane.querySelector('[id^="UniqueMessageBody"],[data-itempart-id]'))return null;
  const head=pane.querySelector('[id^="CONV_"][role="heading"]')||pane.querySelector('[role="heading"][title]');
  const parts=Array.from(pane.querySelectorAll('[data-itempart-id]'));
  const items=parts.length?parts:[pane];
  // The line's own label, in English or Spanish, outside the mail's text (a mail may carry any label it likes).
  const who=(root,prefixes,body)=>{for(const p of prefixes){const e=Array.from(root.querySelectorAll('[aria-label^="'+p+'" i]')).find(x=>!body||!body.contains(x));if(e)return clean(e.getAttribute('aria-label').slice(p.length));}return '';};
  const each=Math.max(1500,Math.floor(o.maxChars/items.length));
  const messages=items.map(it=>{
    const body=it.querySelector('[id^="UniqueMessageBody"]');
    const time=it.querySelector('[data-testid="SentReceivedSavedTime"]');
    const m={from:who(it,['From:','De:'],body),date:time?clean(time.textContent):''};
    for(const [k,p] of [['to',['To:','Para:']],['cc',['Cc:']],['bcc',['Bcc:','CCO:']]]){const v=who(it,p,body);if(v)m[k]=v.slice(0,600);}
    const files=Array.from(new Set(Array.from(it.querySelectorAll('[title]')).filter(e=>!body||!body.contains(e)).map(e=>clean(e.getAttribute('title'))).filter(t=>t.length<200&&/\.[A-Za-z0-9]{2,5}$/.test(t)&&!/@/.test(t))));
    if(files.length)m.attachments=files.slice(0,12);
    if(body){
      const text=String(body.innerText||'').replace(/ /g,' ').replace(/[ \t]+\n/g,'\n').replace(/\n{3,}/g,'\n\n').trim();
      m.body=text.slice(0,each);if(text.length>each){m.truncated=true;m.body_chars=text.length;}
      if(it.querySelector('button[aria-label="Show message history" i],button[aria-label="Mostrar historial de mensajes" i],button[aria-label="Mostrar el historial de mensajes" i]'))m.earlier_messages_quoted_below=true;
    }else{
      m.folded=true;
      const rest=clean(it.textContent);m.preview=rest.slice(0,240);
    }
    return m;
  });
  return {subject:head?clean(head.getAttribute('title')||head.textContent):'',messages,folded:messages.filter(m=>m.folded).length,bodies:pane.querySelectorAll('[id^="UniqueMessageBody"]').length};
};
// Runs in the page (0.59.2). Whose mailbox this is, as Outlook shows it: the account button, else the one account at the top of the
// folder list, else the address in the page's own address or title. `source` says which, so two readings can be compared like
// with like. Two accounts in the folder list and nothing else to go by: no guess, both are listed.
const OUTLOOK_WHO=()=>{
  const MAIL=/[A-Za-z0-9._%+'-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,6}/;
  const one=v=>{const m=MAIL.exec(String(v||''));return m?m[0].toLowerCase():'';};
  const attrs=e=>[e.getAttribute('title'),e.getAttribute('aria-label')];
  const out={address:'',source:'',name:''};
  const title=String(document.title||'').replace(/\s+/g,' ').trim(),t=/^(?:\(\d+\)\s*)?(?:Mail|Correo|Email|Correo electrónico)(?:\s[-–]\s|:\s)(.{2,80}?)\s[-–]\sOutlook\b/i.exec(title);
  if(t)out.name=t[1].trim();
  const set=(address,source)=>{if(!out.address&&address){out.address=address;out.source=source;}};
  for(const b of document.querySelectorAll('#O365_MainLink_Me,#mectrl_main_trigger,button[aria-label^="Account manager" i],button[aria-label^="Administrador de cuentas" i],button[aria-label^="Administrador de la cuenta" i]'))
    for(const e of [b,...b.querySelectorAll('[title],[aria-label]')])for(const v of attrs(e))set(one(v),'account button');
  const tops=[...new Set(Array.from(document.querySelectorAll('[role="tree"] [role="treeitem"][aria-level="1"],[role="tree"]>[role="treeitem"]')).flatMap(e=>attrs(e)).map(v=>{const a=one(v);return a&&String(v).trim().toLowerCase().replace(/^\S+:\s*/,'')===a?a:'';}).filter(Boolean))];
  if(tops.length===1)set(tops[0],'folder list');else if(tops.length>1)out.accounts=tops.slice(0,6);
  try{set(one(decodeURIComponent(location.pathname.split('/')[2]||'')),'page address');}catch(_){}
  set(one(title),'page title');
  return out;
};
async function outlookWait(page,done,ms){
  const until=Date.now()+ms;let st=null;
  for(;;){st=await page.evaluate(OUTLOOK_STATE).catch(()=>null);if(st&&done(st))return st;if(Date.now()>=until)return st;await page.waitForTimeout(300);}
}
async function outlookCollect(page,limit,deadline){
  const seen=new Map();let idle=0;
  await page.evaluate(OUTLOOK_SCROLL,'top').catch(()=>{});
  for(let i=0;i<60&&Date.now()<deadline;i++){
    const before=seen.size;
    for(const r of await page.evaluate(OUTLOOK_ROWS))if(r.id&&!seen.has(r.id))seen.set(r.id,r);
    if(seen.size>=limit)break;
    const st=await page.evaluate(OUTLOOK_STATE);
    idle=seen.size===before?idle+1:0;
    if(st.end&&idle>=2)break;
    await page.evaluate(OUTLOOK_SCROLL,'down');await page.waitForTimeout(450);
  }
  const all=[...seen.values()];
  const st=await page.evaluate(OUTLOOK_STATE).catch(()=>({end:true}));
  await page.evaluate(OUTLOOK_SCROLL,'top').catch(()=>{});
  return {results:all.slice(0,limit),more:all.length>limit||!st.end};
}
async function outlookSearchRun(page,query,deadline){
  const box=page.locator('#topSearchInput').first();
  const was=await page.evaluate(OUTLOOK_STATE);
  // The box is addressed by its id each time, not held: Outlook may rebuild it while the page settles (Nov 19).
  let typed=false;
  for(let attempt=0;attempt<3&&!typed;attempt++){
    try{await box.click({timeout:6000});await box.fill(query,{timeout:6000});typed=(await box.inputValue({timeout:3000}))===query;}
    catch(e){if(attempt===2)throw e;}
    if(!typed)await page.waitForTimeout(500);
  }
  if(!typed)throw new Error('The search box did not take the words.');
  await box.press('Enter',{timeout:6000});
  // Results are in when the list shows a search and its rows have stopped changing; none after a while means no results.
  let last=null,same=0;const t0=Date.now();
  const st=await outlookWait(page,s=>{
    const key=s.rows+'|'+s.first;same=key===last?same+1:0;last=key;
    if(!s.search)return false;
    if(s.rows>0&&(s.first!==was.first||!was.search||Date.now()-t0>2500))return same>=2;
    return s.rows===0&&Date.now()-t0>6000;
  },Math.max(3000,Math.min(18000,deadline-Date.now()-12000)));
  if(!st||!st.search)throw new Error('Outlook did not show search results.'+(outlookKnows(st&&st.lang)?'':' '+outlookOther(st.lang)));
  return st;
}
const outlookKnows=lang=>['','en','es'].includes(String(lang||''));
const outlookOther=lang=>'Outlook on that computer is set to another language ("'+lang+'"), and this reader knows its English and Spanish pages. The owner can change it in Outlook: Settings > General > Language and time.';
async function outlookTool(page,name,args,deadline){
  const fail=(error,kind='page_tool_failed')=>({ok:false,kind,error});
  let host='';try{host=new URL(page.url()).hostname;}catch{}
  if(!OUTLOOK_HOST.test(host)&&host!==outlookTestHost)return fail('The open page is not Outlook.');
  const origin=new URL(page.url()).origin;
  if(name==='outlook_who'){   // whose mailbox, on whatever page of Outlook is open (a compose page has no list); a short wait, then what is known
    let who=null;const until=Date.now()+Math.min(6000,Math.max(500,deadline-Date.now()-15000));
    do{who=await page.evaluate(OUTLOOK_WHO).catch(()=>null);if(who&&(who.address||who.accounts))break;await page.waitForTimeout(400);}while(Date.now()<until);
    return {ok:true,url:page.url(),result:{mailbox:who||{address:'',source:'',name:''}}};
  }
  const ready=await outlookWait(page,s=>s.sign_in||(s.box&&s.list),Math.min(20000,deadline-Date.now()-20000));
  if(!ready||ready.sign_in)return fail('Outlook is asking to sign in. The owner signs in; then try again.','sign_in_required');
  if(!ready.box||!ready.list)return fail('Outlook\'s mail page did not finish loading.');
  // The frame of the page comes first and the mail rows seconds later (7 s on the live page): give them time before reading
  // or looking for a row. A search does not need them.
  if(name!=='outlook_search'&&!ready.rows)await outlookWait(page,s=>s.rows>0,Math.min(12000,Math.max(0,deadline-Date.now()-25000)));
  // 0.59.2 (two accounts in one Chrome could be mixed up without a word): every answer says whose mailbox it is, and when the server
  // expects one, another is refused before a mail is listed or opened.
  let who=await page.evaluate(OUTLOOK_WHO).catch(()=>null)||{address:'',source:'',name:''};
  const want=args.expect&&typeof args.expect==='object'?args.expect:null;
  // The address asked for, or the one this login showed in the same place before (an alias elsewhere on the page is not another mailbox).
  const due=want?String(want.address||(want.by&&typeof want.by==='object'?want.by[who.source]:'')||'').toLowerCase():'';
  if(due&&who.address&&due!==who.address)
    return {ok:false,kind:'other_mailbox',error:'That browser is showing the mailbox '+who.address+', not '+due+'. Nothing was read.',mailbox:who};
  const answer=result=>({ok:true,url:page.url(),result:{...result,mailbox:who,...(outlookKnows(ready.lang)?{}:{language_note:outlookOther(ready.lang)})}});
  const limit=Math.max(1,Math.min(Number(args.limit)||20,50));
  if(name==='outlook_search'){
    const query=String(args.query||'').replace(/\s+/g,' ').trim();
    if(!query||query.length>200)return fail('Give the words to search for (up to 200 characters).');
    await outlookSearchRun(page,query,deadline);
    const got=await outlookCollect(page,limit,deadline-9000);
    return answer({query,count:got.results.length,more:got.more,results:got.results});
  }
  if(name==='outlook_list'){
    const folder=String(args.folder||'inbox').toLowerCase();
    if(!OUTLOOK_FOLDERS.includes(folder))return fail('Folders: '+OUTLOOK_FOLDERS.join(', ')+'.');
    const here=new URL(page.url()).pathname;
    // A second account of the same browser lives under its own number or address (/mail/1/, /mail/name@school.edu/). Its folders are
    // under that too: /mail/inbox/ is always the first account's (0.59.2).
    const own=/^\/mail\/(\d{1,2}|[^\/]{1,80}(?:@|%40)[^\/]{1,80})(?:\/|$)/i.exec(here),base='/mail/'+(own?own[1]+'/':'');
    const rest=here.toLowerCase().slice(base.length);
    if(ready.search||!(here.toLowerCase().startsWith(base.toLowerCase())&&(rest.startsWith(folder)||(folder==='inbox'&&/^\/?$/.test(rest))))){
      await page.goto(origin+base+folder+'/',{waitUntil:'domcontentloaded',timeout:25000});
      const st=await outlookWait(page,s=>s.sign_in||(s.box&&s.list&&s.rows>0),Math.min(20000,deadline-Date.now()-15000));
      if(st&&st.sign_in)return fail('Outlook is asking to sign in. The owner signs in; then try again.','sign_in_required');
      const now=await page.evaluate(OUTLOOK_WHO).catch(()=>null);
      if(now&&now.address&&who.address&&now.source===who.source&&now.address!==who.address)
        return {ok:false,kind:'other_mailbox',error:'Outlook moved from the mailbox '+who.address+' to '+now.address+' when its '+folder+' was opened. Nothing was read.',mailbox:now};
      if(now&&now.address)who=now;
    }
    const got=await outlookCollect(page,limit,deadline-9000);
    return answer({folder,count:got.results.length,more:got.more,results:got.results});
  }
  if(name==='outlook_open'){
    const id=String(args.id||'');
    if(!/^[A-Za-z0-9+\/=_-]{16,240}$/.test(id))return fail('Give the id of a row from outlook_search or outlook_list.');
    const find=async()=>{
      let p=await page.evaluate(OUTLOOK_POINT,id);
      if(p)return p;
      await page.evaluate(OUTLOOK_SCROLL,'top');await page.waitForTimeout(350);
      for(let i=0;i<40&&Date.now()<deadline-25000;i++){
        p=await page.evaluate(OUTLOOK_POINT,id);if(p)return p;
        if(!(await page.evaluate(OUTLOOK_SCROLL,'down')))break;
        await page.waitForTimeout(400);
      }
      return page.evaluate(OUTLOOK_POINT,id);
    };
    let point=await find();
    const query=String(args.query||'').replace(/\s+/g,' ').trim();
    if(!point&&query&&query.length<=200){await outlookSearchRun(page,query,deadline);point=await find();}
    if(!point)return fail('That message is not in the list that is showing. Run the search again and use an id from its results.','not_in_list');
    if(point.blocked)return fail('Outlook is covering that row; it was not pressed.');
    // Scrolling the row to the middle moved it: take the point again once the list is still, then press exactly there.
    await page.waitForTimeout(250);
    const again=await page.evaluate(OUTLOOK_POINT,id);
    if(!again||again.blocked)return fail('The row moved before it could be pressed; nothing was pressed.');
    const before=await page.evaluate(OUTLOOK_MESSAGE,{maxChars:200}).catch(()=>null);
    await page.mouse.click(again.x,again.y);
    let msg=null;const t0=Date.now(),until=t0+Math.max(3000,Math.min(15000,deadline-Date.now()-15000));
    while(Date.now()<until){
      await page.waitForTimeout(350);
      const sel=await page.evaluate(OUTLOOK_POINT,id).catch(()=>null);
      const now=await page.evaluate(OUTLOOK_MESSAGE,{maxChars:200}).catch(()=>null);
      // Open means: this row is the selected one and the pane shows a message; if another mail was open, the pane has changed
      // (or enough time has passed for one with the same subject).
      if(now&&now.bodies>0&&sel&&sel.selected&&(again.selected||!before||now.subject!==before.subject||Date.now()-t0>2500)){msg=now;break;}
    }
    if(!msg)return fail('The message did not open in the reading pane.');
    // Unfold the rest of the conversation, oldest to newest as Outlook lists it, while there is time.
    if(args.whole_conversation!==false){
      for(let i=0;i<15&&Date.now()<deadline-12000;i++){
        const left=await page.evaluate(OUTLOOK_UNFOLD);if(!left)break;
        const want=msg.bodies+1;const t=Date.now()+3000;
        while(Date.now()<t){await page.waitForTimeout(250);msg=await page.evaluate(OUTLOOK_MESSAGE,{maxChars:200});if(msg&&msg.bodies>=want)break;}
        if(!msg||msg.bodies<want)break;
      }
    }
    const maxChars=Math.max(2000,Math.min(Number(args.max_chars)||24000,60000));
    const full=await page.evaluate(OUTLOOK_MESSAGE,{maxChars});
    if(!full)return fail('The message closed before it could be read.');
    delete full.bodies;
    return answer({id,...full,message_count:full.messages.length});
  }
  return fail('Unknown Outlook operation.');
}
// ---------------------------------------------------------------- 0.51.1: the nightly mirror (home machine, mirror profiles only)
// Two read-only operations for the PC's chatgpt-mirror and claude-mirror Chrome profiles (browser_worker.py sets input.mirror only
// there). The list and each chat come from the JSON the site's own pages load for themselves, captured passively as they load: no
// request is made that the page does not make. The rendered page is the fallback. Any sign-in page, challenge, rate-limit or
// "unusual activity" notice stops the read at once and says which; the server then pauses that service until /sync resume.
const MIRROR_OPS=['mirror_list','mirror_chat'];
const MIRROR_ORIGIN={chatgpt:'https://chatgpt.com',claude:'https://claude.ai'};
const MIRROR_LIST_PATH={chatgpt:/^\/backend-api\/(?:conversations|gizmos\/[^/]{1,80}\/conversations|gizmos\/snorlax\/sidebar)$/,
  claude:/^\/api\/(?:frame\/frames|organizations\/[0-9a-fA-F-]{20,64}\/chat_conversations(?:_v2)?)$/};
const MIRROR_ID={chatgpt:/^[0-9a-zA-Z-]{8,100}$/,claude:/^[0-9a-fA-F-]{36}$/};
const MIRROR_LINK={chatgpt:/\/c\/([0-9a-zA-Z-]{8,100})(?:[/?#]|$)/,claude:/\/chat\/([0-9a-fA-F-]{36})(?:[/?#]|$)/};
const MIRROR_TEXT_CAP=600000;
function mirrorEpoch(v){
  if(v==null||v==='')return null;
  const n=Number(v);if(Number.isFinite(n)&&n>1e8)return n>1e12?n/1000:n;
  const d=Date.parse(String(v));return Number.isFinite(d)?d/1000:null;
}
// What the page shows instead of the list or the chat, if anything: signin_needed | challenge | rate_limited.
// loaded: the page's own data arrived, so the site is answering normally; then only the address and a challenge frame count (a chat
// or a sidebar title that merely mentions "rate limit" or "log in" must never pause the mirror).
async function mirrorStop(page,service,loaded=false){
  try{
    const u=new URL(page.url());
    if(/(^|\.)auth\.openai\.com$|(^|\.)login\./.test(u.hostname)||/^\/(?:auth\/login|log-?in|signup|sign-?in)\b/i.test(u.pathname))return 'signin_needed';
    const s=await page.evaluate(()=>({title:document.title||'',text:(document.body?.innerText||'').slice(0,4000),
      cf:!!document.querySelector('iframe[src*="challenges.cloudflare.com"],#challenge-form,#cf-challenge-running,[name="cf-turnstile-response"]'),
      loginButtons:[...document.querySelectorAll('button,a')].filter(e=>/^\s*(?:log ?in|sign ?in|sign up(?: for free)?|continue with google)\s*$/i.test(e.textContent||'')).length,
      chatLinks:document.querySelectorAll('a[href*="/c/"],a[href*="/chat/"]').length}));
    if(s.cf||/^just a moment/i.test(s.title)||/verify (?:you are|you're) (?:a )?human|checking (?:if the site connection is secure|your browser)/i.test(s.text))return 'challenge';
    if(loaded)return null;
    if(/too many requests|rate limit|unusual activity|suspicious activity|temporarily (?:locked|restricted|blocked)|try again later/i.test(s.text))return 'rate_limited';
    if(s.loginButtons>=1&&s.chatLinks===0&&/log ?in|sign ?up/i.test(s.text.slice(0,1500)))return 'signin_needed';
  }catch{}
  return null;
}
// Conversation-like objects anywhere in a captured payload: an id of the service's shape, a title, a time.
function mirrorCandidates(service,payload){
  const out=[];
  const walk=(v,depth)=>{
    if(depth>9||out.length>5000||!v||typeof v!=='object')return;
    if(Array.isArray(v)){for(const x of v)walk(x,depth+1);return;}
    const id=service==='chatgpt'?v.id:(v.uuid||v.id);
    const title=service==='chatgpt'?v.title:(v.name??v.title);
    const updated=mirrorEpoch(v.update_time??v.updated_at??v.updatedAt??v.last_activity_at);
    const created=mirrorEpoch(v.create_time??v.created_at??v.createdAt);
    if(typeof id==='string'&&MIRROR_ID[service].test(id)&&(typeof title==='string'||title===null)&&(updated||created)){
      const project=service==='chatgpt'?(typeof v.gizmo_id==='string'&&/^g-p-/.test(v.gizmo_id)?v.gizmo_id:''):(typeof v.project_uuid==='string'?v.project_uuid:'');
      out.push({id,title:String(title||'').replace(/\s+/g,' ').trim().slice(0,300),updated:updated||created,created:created||updated,
        ...(project?{project}:{}),sig:Object.keys(v).sort().join(',')});
    }
    for(const x of Object.values(v))if(x&&typeof x==='object')walk(x,depth+1);
  };
  walk(payload,0);
  return out;
}
async function mirrorLinks(page,service){
  return await page.evaluate(src=>{const rx=new RegExp(src),out=[],seen=new Set();
    for(const a of document.querySelectorAll('a[href]')){const m=rx.exec(a.getAttribute('href')||'');if(!m||seen.has(m[1]))continue;seen.add(m[1]);
      out.push({id:m[1],title:(a.textContent||'').replace(/\s+/g,' ').trim().slice(0,300)});}
    return out;},MIRROR_LINK[service].source).catch(()=>[]);
}
async function mirrorScroll(page,service){
  await page.evaluate(src=>{const rx=new RegExp(src);
    const links=[...document.querySelectorAll('a[href]')].filter(a=>rx.test(a.getAttribute('href')||''));
    const last=links[links.length-1];if(last)last.scrollIntoView({block:'end'});
    for(const e of new Set(links.map(a=>{let c=a.parentElement;while(c&&!(c.scrollHeight>c.clientHeight+20&&/auto|scroll/.test(getComputedStyle(c).overflowY)))c=c.parentElement;return c;}).filter(Boolean)))e.scrollTop=e.scrollHeight;
    window.scrollTo(0,document.body.scrollHeight);},MIRROR_LINK[service].source).catch(()=>{});
}
async function mirrorList(page,input,deadline){
  const service=input.service;if(!MIRROR_ORIGIN[service])return {ok:false,kind:'bad_service'};
  const origin=MIRROR_ORIGIN[service],since=Number(input.since)||0,max=Math.max(1,Math.min(Number(input.max)||100,300));
  const payloads=[];let bytes=0;
  const onResp=async r=>{try{
    if(r.request().method()!=='GET'||r.status()!==200||payloads.length>=80)return;
    const u=new URL(r.url());if(u.origin!==origin||!MIRROR_LIST_PATH[service].test(u.pathname))return;
    if(!/json/i.test(r.headers()['content-type']||''))return;
    const j=await r.json();bytes+=JSON.stringify(j).length;if(bytes<20e6)payloads.push(j);
  }catch{}};
  page.on('response',onResp);
  try{
    await page.goto(origin+(service==='claude'?'/recents':'/'),{waitUntil:'domcontentloaded',timeout:25000});
    await page.waitForTimeout(3000);
    let stop=await mirrorStop(page,service,payloads.length>0);if(stop)return {ok:false,kind:stop,url_kind:new URL(page.url()).pathname.slice(0,40)};
    let lastN=-1,still=0;
    for(let round=0;round<30&&Date.now()<deadline-12000;round++){
      const cands=payloads.flatMap(p=>mirrorCandidates(service,p));
      const ids=new Set(cands.map(c=>c.id));const oldest=Math.min(...cands.map(c=>c.updated||Infinity));
      if(ids.size>=max||(cands.length&&oldest<since))break;
      const links=(await mirrorLinks(page,service)).length;
      if(ids.size+links===lastN){if(++still>=3)break;}else{still=0;lastN=ids.size+links;}
      await mirrorScroll(page,service);await page.waitForTimeout(1500);
    }
    stop=await mirrorStop(page,service,payloads.length>0);if(stop)return {ok:false,kind:stop};
    const links=await mirrorLinks(page,service),linked=new Set(links.map(l=>l.id));
    const cands=payloads.flatMap(p=>mirrorCandidates(service,p));
    // A payload may also carry projects or other objects with an id, a name and a time. Keep only objects of the same kind
    // (same set of keys) as one the page links to as a chat.
    const sigs=new Set(cands.filter(c=>linked.has(c.id)).map(c=>c.sig));
    const byId=new Map();
    for(const c of cands){if(!sigs.has(c.sig))continue;const old=byId.get(c.id);const {sig,...x}=c;if(!old||(x.updated||0)>(old.updated||0))byId.set(c.id,{...old,...x});}
    let source='page_data';
    if(!byId.size){source='rendered';for(const l of links)byId.set(l.id,{id:l.id,title:l.title,updated:null,created:null});}
    if(!byId.size){
      if(payloads.length)return {ok:true,service,source:'page_data',conversations:[],complete:true};
      return {ok:false,kind:'unrecognized',dom_probe:await domProbe(page,'a[href]')};
    }
    const list=[...byId.values()].filter(c=>c.updated==null||c.updated>=since).sort((a,b)=>(b.updated||0)-(a.updated||0)).slice(0,max);
    return {ok:true,service,source,conversations:list,complete:Date.now()<deadline-12000,payloads:payloads.length};
  }finally{page.off('response',onResp);}
}
function claudeTurns(data){
  const msgs=Array.isArray(data&&data.chat_messages)?data.chat_messages:[];
  let chain=msgs;
  const byId=new Map(msgs.filter(m=>m&&m.uuid).map(m=>[m.uuid,m]));
  if(data&&data.current_leaf_message_uuid&&byId.has(data.current_leaf_message_uuid)){
    chain=[];const seen=new Set();
    for(let id=data.current_leaf_message_uuid;id&&byId.has(id)&&!seen.has(id)&&chain.length<5000;id=byId.get(id).parent_message_uuid){seen.add(id);chain.push(byId.get(id));}
    chain.reverse();
  }else chain=[...msgs].sort((a,b)=>(Number(a&&a.index)||0)-(Number(b&&b.index)||0));
  const turns=[];
  for(const m of chain){
    if(!m||typeof m!=='object')continue;
    const role=m.sender==='human'?'user':m.sender==='assistant'?'assistant':'';if(!role)continue;
    let text=Array.isArray(m.content)&&m.content.length?m.content.filter(c=>c&&c.type==='text'&&typeof c.text==='string').map(c=>c.text).join('\n'):String(m.text||'');
    text=text.trim();
    const files=[...(m.attachments||[]),...(m.files||[]),...(m.files_v2||[])].map(f=>String(f&&(f.file_name||f.name)||'').replace(/\s+/g,' ').trim().slice(0,120)).filter(Boolean).slice(0,20);
    if(!text&&!files.length)continue;
    turns.push({role,text,...(mirrorEpoch(m.created_at)?{ts:mirrorEpoch(m.created_at)}:{}),...(files.length?{files}:{})});
  }
  return {turns,title:String(data&&data.name||'').replace(/\s+/g,' ').trim().slice(0,300),created:mirrorEpoch(data&&data.created_at),updated:mirrorEpoch(data&&data.updated_at)};
}
async function mirrorChat(page,input,deadline){
  const service=input.service,id=String(input.id||'');
  if(!MIRROR_ORIGIN[service]||!MIRROR_ID[service].test(id))return {ok:false,kind:'bad_chat_id'};
  const origin=MIRROR_ORIGIN[service],url=origin+(service==='chatgpt'?'/c/':'/chat/')+id;
  const got={data:null};
  const want=service==='chatgpt'?new RegExp('^/backend-api/conversation/'+id+'$'):new RegExp('^/api/organizations/[0-9a-fA-F-]{20,64}/chat_conversations/'+id+'$');
  const onResp=async r=>{try{
    if(r.request().method()!=='GET'||r.status()!==200)return;
    const u=new URL(r.url());if(u.origin!==origin||!want.test(u.pathname))return;
    const j=await r.json();
    if(service==='chatgpt'?(j&&typeof j.mapping==='object'&&j.current_node):(j&&Array.isArray(j.chat_messages)))got.data=j;
  }catch{}};
  page.on('response',onResp);
  try{
    await page.goto(url,{waitUntil:'domcontentloaded',timeout:25000});
    const until=Date.now()+Math.min(20000,Math.max(2000,deadline-Date.now()-15000));
    while(!got.data&&Date.now()<until)await page.waitForTimeout(250);
    const stop=await mirrorStop(page,service,!!got.data);if(stop)return {ok:false,kind:stop};
    if(!MIRROR_LINK[service].test(new URL(page.url()).pathname))return {ok:false,kind:'chat_gone'};
    let turns=[],title='',created=null,updated=null,extraction,complete=true;
    if(got.data&&service==='chatgpt'){
      const p=conversationTurns(got.data);
      turns=p.turns.map(t=>({role:t.role==='User'?'user':'assistant',text:t.text,...(t.when?{ts:mirrorEpoch(t.when.replace(' UTC',':00Z').replace(' ','T'))}:{})}));
      title=p.title;created=mirrorEpoch(got.data.create_time);updated=mirrorEpoch(got.data.update_time);extraction='conversation_data';
    }else if(got.data){
      ({turns,title,created,updated}=claudeTurns(got.data));extraction='conversation_data';
    }
    if(!turns.length){
      const r=await chatTranscript(page,service,deadline);complete=r.complete!==false;
      turns=r.map(t=>({role:/^user$/i.test(t.role)?'user':'assistant',text:t.text}));extraction='rendered_chat';
      title=(await page.title()).replace(/\s*[-|–]\s*(?:Claude|ChatGPT)\s*$/i,'').trim().slice(0,300);
    }
    if(!turns.length)return {ok:false,kind:'chat_not_readable',dom_probe:await domProbe(page,TURNS[service].all)};
    let total=0;const kept=[];
    for(const t of turns){if(total+t.text.length>MIRROR_TEXT_CAP){complete=false;break;}total+=t.text.length;kept.push(t);}
    return {ok:true,service,id,url,title:title||'Untitled chat',created,updated,turns:kept,extraction,complete};
  }finally{page.off('response',onResp);}
}
const within=(promise,ms)=>Promise.race([promise,new Promise(r=>setTimeout(()=>r('timeout'),ms))]);
// 0.45.3 (web 0.54.0, "stay on the site"): a tab that opens by itself (an advertisement, a pop-under) is closed at once and named in
// the answer, never followed. Such a tab: one to an advertising host; one a step other than a click opened (typing, a key, an address);
// or one that a click on a plain link of THIS site opened somewhere else (the link itself stays in this site: what opened the other
// site was the page's own script). A button, a link to another website or a sign-in hop that opens a tab is followed as before.
const AD_HOST=/(?:^|\.)(?:doubleclick\.net|googlesyndication\.com|googleadservices\.com|adservice\.google\.[a-z.]+|adnxs\.com|taboola\.com|outbrain\.com|popads\.net|popcash\.net|propellerads\.com|adsterra\.com|criteo\.(?:com|net)|amazon-adsystem\.com|moatads\.com|zedo\.com|exoclick\.com|revcontent\.com|mgid\.com|clickadu\.com|hilltopads\.net|onclickads\.net|adcash\.com)$|^ads?\d*\./i;
const hostOfUrl=u=>{try{return new URL(u).hostname.toLowerCase();}catch{return '';}};
function adTab(input,step,where){
  if(AD_HOST.test(hostOfUrl(where)))return true;
  if(!step||step.kind!=='click')return !!step;
  const href=String((step.control||{}).href||'');
  return /^https?:/i.test(href)&&siteScope(input,href)&&!SSO_HOP.test(href);
}
// 0.45.9 (web 0.55.1, R8-A): the never-list, sent by the server with every open and step (input.never), is enforced at the
// request: while an operation runs, a top-level navigation of the working page to a never-list website is failed before it
// leaves the browser, so a redirect, a script or a form cannot take the browser there. Only document requests of the page's main
// frame are paused (one CDP session, no Playwright routes, so nothing else slows down); embedded frames are not touched (a never-
// listed domain such as google.com also serves reCAPTCHA). The server checks where every step landed as well (an older driver).
// neverPolicy mirrors site_policy.policy() in the broker for the one question asked here (test_0551 compares the two).
function neverPolicy(u,never){
  let x;try{x=new URL(String(u||''));}catch{return false;}
  if(!/^https?:$/.test(x.protocol)||!never||typeof never!=='object')return false;
  const host=x.hostname.toLowerCase().replace(/\.$/,''),path=x.pathname||'';
  const match=table=>{let best=null;for(const d of Object.keys(table||{}))if((host===d||host.endsWith('.'+d))&&(best===null||d.length>best.length))best=d;return best;};
  if(match(never.fixed))return true;
  const pr=match(never.path_rules);
  if(pr&&path&&path!=='/'){for(const [prefix,mode] of never.path_rules[pr]||[])if(path.toLowerCase().startsWith(prefix))return mode==='never';}
  const o=match(never.overrides);if(o)return never.overrides[o]==='never';
  const d=match(never.defaults);if(d)return never.defaults[d]==='never';
  return false;
}
async function guardNever(page,never,hits){
  if(!never||typeof never!=='object')return;
  try{
    const cdp=await page.context().newCDPSession(page);
    const tree=await cdp.send('Page.getFrameTree');const main=tree?.frameTree?.frame?.id;
    cdp.on('Fetch.requestPaused',ev=>{
      let stop=false;try{stop=(!main||ev.frameId===main)&&neverPolicy(ev.request.url,never);}catch{}
      if(stop){(hits||RUN.neverHits).push(String(ev.request.url).split(/[?#]/)[0].slice(0,300));cdp.send('Fetch.failRequest',{requestId:ev.requestId,errorReason:'BlockedByClient'}).catch(()=>{});}
      else cdp.send('Fetch.continueRequest',{requestId:ev.requestId}).catch(()=>{});
    });
    await cdp.send('Fetch.enable',{patterns:[{urlPattern:'*',resourceType:'Document',requestStage:'Request'}]});
  }catch{/* a browser that refuses interception: the server's landing check still holds */}
}
async function run(input,progress,connect){
  RUN.neverHits=[];RUN.dialogs=[];
  const out=await runOperation(input,progress,connect);
  if(RUN.neverHits.length&&out&&typeof out==='object')out.never_blocked=[...new Set(RUN.neverHits)].slice(0,5);
  // 0.47.0: every box the site opened during this operation, how it was answered, and whether a confirm was turned down
  if(RUN.dialogs.length&&out&&typeof out==='object'){
    out.dialogs=RUN.dialogs.slice(0,5);
    if(RUN.dialogs.some(x=>x.answer==='cancel'&&x.type!=='alert'))out.page_dialog_cancelled=true;
  }
  return out;
}
// ---------- 0.50.0 (web 0.59.14, Dec 27 2026, a job site on the PC): Chrome's own account box ----------
// "Sign in to jobs.example with google.com · Continue as Alex": the box belongs to Chrome, not to the page, so no page read showed it
// and nothing could press it; the owner had to walk to the PC. Chrome describes it over its DevTools (domain FedCm): who offers the
// accounts, which website it is for, each account's name and address, and whether that account was used on this website before. The
// vault's Google sign-in has worked through it since worker 1.9.4; here it is a step of its own, for the owner's request in the chat.
// WHO LISTENS. Chrome 159 ends itself (SIGTRAP, 9 of 9 tries) when a new listener is attached (FedCm.enable) while Google is still
// checking an account somebody picked, and that lasts until the page is left, also after Google's window is closed. An account can be
// picked by the owner at the screen at any time, so no operation of this driver ever attaches one. The watch does (--watch, one per
// browser, started with it): it attaches to every tab when the tab opens and stays. The operations ask it over a socket only this user
// can open (box_socket, from the worker). A cloud browser has no watch: there only Google's button and Google's window are handled.
// What stays: only Google's box, only for the website of the open page, only ONE named account, one press. An account that was never
// used on this website (Google would now share the owner's name, address and picture with it) is picked only when the step says the
// owner approved exactly that (first_time_ok). Google's own window, when Google opens one: the account's tile, and for an approved
// first time its Continue; a password, a passkey, a code or "verify it's you" is the owner's, and that window is left open for him.
const GOOGLE='https://accounts.google.com';
const googleIdp=()=>process.env.PROCURATOR_TEST_GOOGLE||GOOGLE;
const originOfUrl=u=>{try{return new URL(String(u||'')).origin;}catch{return '';}};
// The watch's side: every tab's box, and the answer to "which box?" and "pick this account".
async function watchBoxes(context,socketPath,{fresh=true,write=()=>{},asks=null}={}){
  const tabs=new Map(),known=new Set();
  const attach=async(page,opening)=>{
    if(known.has(page))return;known.add(page);
    let cdp;try{cdp=await context.newCDPSession(page);}catch{return;}
    const info=await cdp.send('Target.getTargetInfo').catch(()=>null),id=info&&info.targetInfo&&info.targetInfo.targetId;if(!id)return;
    const t={open:null,cdp,on:false};tabs.set(id,t);
    cdp.on('FedCm.dialogShown',e=>{t.open=e;});
    cdp.on('FedCm.dialogClosed',e=>{if(t.open&&t.open.dialogId===e.dialogId)t.open=null;});
    const listen=()=>{if(t.on)return;t.on=true;cdp.send('FedCm.enable',{disableRejectionDelay:true}).catch(()=>{});};
    page.on('close',()=>{tabs.delete(id);known.delete(page);});
    // a tab that was already in use when this watch started (it replaces one that ended): from its next page on (see above)
    if(opening||fresh||!/^https?:/.test(page.url()))listen();
    else page.on('framenavigated',f=>{if(f===page.mainFrame())listen();});
  };
  context.on('page',p=>{attach(p,true).catch(()=>{});});
  await Promise.all(context.pages().map(p=>attach(p,false).catch(()=>{})));
  const net=require('node:net'),fs=require('node:fs');
  const answer=async m=>{
    const t=tabs.get(String(m.tab||''));
    if(m.cmd==='box')return {ok:true,watched:!!(t&&t.on),box:t&&t.open||null};
    if(m.cmd==='pick'){
      if(!t||!t.open||t.open.dialogId!==m.dialog||!(t.open.accounts||[])[m.index]||t.open.accounts[m.index].email!==m.email)return {ok:false,why:'box_changed'};
      try{await t.cdp.send('FedCm.selectAccount',{dialogId:m.dialog,accountIndex:m.index});t.open=null;return {ok:true};}catch(e){return {ok:false,why:String(e?.message||e).slice(0,120)};}
    }
    if(asks){   // 0.51.0: Chrome's own permission boxes
      if(m.cmd==='ask'){await asks.look();return {ok:true,ask:await asks.of(String(m.tab||''))};}
      if(m.cmd==='permission')return asks.decide(m);
      if(m.cmd==='permission_rules')return asks.rules(m.rules);
    }
    return {ok:false,why:'unknown'};
  };
  const server=net.createServer(c=>{let buf='';c.on('error',()=>{});c.setEncoding('utf8');c.on('data',async d=>{
    buf+=d;if(buf.length>60000)return c.destroy();const i=buf.indexOf('\n');if(i<0)return;
    let m;try{m=JSON.parse(buf.slice(0,i));}catch{return c.destroy();}
    c.end(JSON.stringify(await answer(m),WELL_FORMED)+'\n');});});
  try{fs.unlinkSync(socketPath);}catch{}
  const mask=process.umask(0o177);
  await new Promise(r=>{server.on('error',()=>r());server.listen(socketPath,()=>r());});process.umask(mask);
  process.on('exit',()=>{try{fs.unlinkSync(socketPath);}catch{}});
  write({event:'boxes',ready:server.listening});
  return {tabs,server};
}
// ---------- 0.51.0 (web 0.59.15, Dec 27 2026, a signing site on the PC): Chrome's own permission boxes ----------
// "apps.example.com wants to know your location": like the account box it belongs to Chrome, no page read shows it, and nothing could
// close it. Chrome tells nobody that such a box is open, but it counts the boxes it has shown, by kind (its own statistic
// Permissions.Prompt.Shown, readable over DevTools). The watch looks at that count every second; when it grew, the box is the visible
// tab's, for the kinds that tab's site has no answer for yet. Nothing is added to the page.
// ANSWERING (only on a request of the worker, never by itself): the decision is set for that site (Browser.setPermission; it lasts as
// long as this watch, so the rules the owner made are set again at every start), the tab is hidden and shown once, because Chrome then
// gives a waiting location request its answer, and the box is closed by a navigation that ends before it begins: an address that exists
// nowhere is answered 204 ("no content") inside this browser. The page stays as it is, entries included. A page that asks "Leave site?"
// is told yes, since nothing is left. A page that waits for a camera or a microphone must ask again, or be loaded again.
const ASK_KINDS={1:['camera','microphone'],7:['geolocation'],8:['midi'],9:['notifications'],13:['microphone'],14:['camera'],20:['clipboard-read'],25:['window-management'],26:['local-fonts'],27:['idle-detection']};
const ASK_NAMES=new Set(Object.values(ASK_KINDS).flat()),NOWHERE='https://procurator.invalid/closed';
const ASK_STATE=async names=>{const states=[];for(const n of names)try{states.push((await navigator.permissions.query(n==='midi'?{name:n,sysex:true}:{name:n})).state);}catch{states.push('unknown');}
  return {origin:location.origin,born:performance.timeOrigin,states};};
async function watchAsks(browser,context,{write=()=>{},every=1500,fresh=true,connectUrl=''}={}){
  const cdp=await browser.newBrowserCDPSession(),open=new Map(),once=new Map(),closing=new Set();let seen=fresh?{}:null,n=0,busy=false;
  const stat=async query=>{const r=await cdp.send('Browser.getHistograms',{query});return r.histograms||[];};
  const shown=async()=>{const h=(await stat('Permissions.Prompt.Shown')).find(x=>x.name==='Permissions.Prompt.Shown'),m={};for(const b of h?h.buckets:[])m[b.low]=b.count;return m;};
  const answered=async()=>(await stat('Permissions.Action.WithDisposition')).reduce((a,h)=>a+h.count,0);
  const ask=(p,names)=>Promise.race([p.evaluate(ASK_STATE,names).catch(()=>null),new Promise(r=>setTimeout(()=>r(null),700))]);
  const live=()=>context.pages().filter(p=>!p.isClosed()&&/^https?:/.test(p.url()));
  const set=(origin,kinds,setting)=>Promise.all(kinds.map(name=>cdp.send('Browser.setPermission',{permission:name==='midi'?{name,sysex:true}:{name},setting,origin}).then(()=>true,()=>false))).then(x=>x.every(Boolean));
  const drop=id=>{if(open.delete(id))write({event:'ask_closed',id});};
  const look=async()=>{
    if(busy)return;busy=true;
    try{
      const now=await shown(),first=seen===null,before=seen||{};seen=now;
      // a box the person answered or closed at the screen, or whose page is gone
      if(open.size){const a=await answered();
        for(const [id,x] of open){const st=x.page.isClosed()?null:await ask(x.page,x.kinds);
          if(x.page.isClosed()||a>x.answered||(st&&(st.born!==x.born||!st.states.includes('prompt'))))drop(id);}}
      // "this time" ends when no tab of that site is open any more
      for(const [origin,kinds] of once)if(!live().some(p=>originOfUrl(p.url())===origin)){once.delete(origin);await set(origin,kinds,'prompt');}
      if(first)return;            // boxes from before this watch: which site they belong to cannot be known
      for(const [low,count] of Object.entries(now)){
        if(count<=(before[low]||0))continue;
        const kinds=ASK_KINDS[low];if(!kinds)continue;
        // Chrome's own list has the tab used last first.
        let order=[];try{order=(await(await fetch(String(connectUrl).replace(/\/$/,'')+'/json/list',{signal:AbortSignal.timeout(1500)})).json()).filter(x=>x.type==='page').map(x=>x.id);}catch{}
        const states=await Promise.all(live().map(async p=>({p,at:(order.indexOf((await tabInfo(p)).targetId)+1)||99,st:await ask(p,kinds)})));
        const hit=states.filter(x=>x.st&&x.st.states.includes('prompt')).sort((a,b)=>a.at-b.at)[0];
        if(!hit||[...open.values()].some(x=>x.page===hit.p&&x.kinds.join()===kinds.join()&&x.born===hit.st.born))continue;
        const id=++n;open.set(id,{page:hit.p,kinds,origin:hit.st.origin,born:hit.st.born,answered:await answered()});
        write({event:'ask',id,kinds,origin:hit.st.origin});
      }
    }catch{}finally{busy=false;}
  };
  const timer=setInterval(look,every);timer.unref?.();await look();
  browser.on('disconnected',()=>clearInterval(timer));
  // hide and show the tab once, then a navigation that ends before it begins
  const close=async page=>{
    const s=await context.newCDPSession(page);closing.add(page);
    try{
      // Chrome gives a waiting location request its answer when its tab is hidden and shown again.
      const seen=()=>Promise.race([page.evaluate(()=>document.visibilityState).catch(()=>''),new Promise(r=>setTimeout(()=>r(''),500))]);
      const t=await context.newPage();for(let i=0;i<8&&await seen()==='visible';i++)await t.waitForTimeout(100);
      await t.waitForTimeout(150);await t.close().catch(()=>{});await page.bringToFront().catch(()=>{});
      for(let i=0;i<8&&await seen()!=='visible';i++)await page.waitForTimeout(100).catch(()=>{});await page.waitForTimeout(250).catch(()=>{});
      s.on('Fetch.requestPaused',e=>{s.send('Fetch.fulfillRequest',{requestId:e.requestId,responseCode:204}).catch(()=>{});});
      await s.send('Fetch.enable',{patterns:[{urlPattern:'https://procurator.invalid/*',requestStage:'Request'}]});
      await Promise.race([s.send('Page.navigate',{url:NOWHERE}).catch(()=>{}),new Promise(r=>setTimeout(r,4000))]);
      await page.waitForTimeout(250).catch(()=>{});
      return true;
    }catch{return false;}finally{closing.delete(page);await s.detach().catch(()=>{});}
  };
  const decide=async m=>{
    const origin=originOfUrl(m.origin),kinds=(Array.isArray(m.kinds)?m.kinds:[]).filter(k=>ASK_NAMES.has(k)).slice(0,4),setting={never:'denied',always:'granted',once:'granted',forget:'prompt'}[m.decision];
    if(!origin||!/^https?:/.test(origin)||!kinds.length||!setting)return {ok:false,why:'bad_request'};
    if(!await set(origin,kinds,setting))return {ok:false,why:'not_set'};
    if(m.decision==='once')once.set(origin,kinds);else once.delete(origin);
    const mine=[...open].filter(([,x])=>!x.page.isClosed()&&x.origin===origin&&x.kinds.some(k=>kinds.includes(k)));let closed=0;
    for(const [id,x] of mine){if(await close(x.page))closed++;drop(id);}
    return {ok:true,closed,open:mine.length};
  };
  const rules=async r=>{let set_=0;for(const [o,by] of Object.entries(r&&typeof r==='object'?r:{}).slice(0,300)){const origin=originOfUrl(o);if(!origin)continue;
    for(const [k,v] of Object.entries(by||{}))if(ASK_NAMES.has(k)&&(v==='never'||v==='always')&&await set(origin,[k],v==='never'?'denied':'granted'))set_++;}return {ok:true,set:set_};};
  const of=async tab=>{for(const [,x] of open)if(!x.page.isClosed()&&(await tabInfo(x.page)).targetId===tab)return {kinds:x.kinds,origin:x.origin};return null;};
  return {open,closing,look,decide,rules,of,stop:()=>clearInterval(timer)};
}
function askWatch(m,ms=2500){
  const at=RUN.input&&RUN.input.box_socket;
  if(typeof at!=='string'||!at)return Promise.resolve(null);
  return new Promise(r=>{
    let buf='';const done=v=>{clearTimeout(t);c.destroy();r(v);};
    const c=require('node:net').connect(at),t=setTimeout(()=>done(null),ms);
    c.setEncoding('utf8');c.on('error',()=>done(null));c.on('data',d=>{buf+=d;});c.on('end',()=>{try{done(JSON.parse(buf));}catch{done(null);}});
    c.write(JSON.stringify(m)+'\n');
  });
}
const boxOf=async tab=>{const r=tab?await askWatch({cmd:'box',tab}):null;return r&&r.ok?r.box:null;};
const boxText=(x,n)=>wellFormed(String(x||'').replace(/\s+/g,' ').trim().slice(0,n));
function boxView(e,url){
  if(!e)return null;
  let host='';try{host=new URL(url).hostname.toLowerCase();}catch{}
  const named=String(e.title||'').toLowerCase().match(/[a-z0-9-]+(\.[a-z0-9-]+)+/g)||[];
  const accounts=(Array.isArray(e.accounts)?e.accounts:[]).slice(0,8).map((a,i)=>({index:i,name:boxText(a.name||a.givenName,80),email:boxText(a.email,120).toLowerCase(),
    google:originOfUrl(a.idpConfigUrl)===googleIdp(),used_here:a.loginState==='SignIn'}));
  return {type:boxText(e.dialogType,40),title:boxText(e.title,160),site:host,for_this_site:named.some(n=>host===n||host.endsWith('.'+n)),accounts};
}
// Google's button on the page: drawn by Google in a frame of its own, or the site's own ("Continue with Google"). Marked, never pressed here.
const GOOGLE_BUTTON=G=>{
  for(const e of document.querySelectorAll('[data-procurator-g]'))e.removeAttribute('data-procurator-g');
  const vis=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0.05&&r[0].width>8&&r[0].height>8&&!e.disabled;};
  for(const f of document.querySelectorAll('iframe')){let u;try{u=new URL(f.src);}catch{continue;}
    if(u.origin===G&&u.pathname.startsWith('/gsi/button')&&vis(f)){f.setAttribute('data-procurator-g','1');return 'frame';}}
  const label=e=>String(e.innerText||e.getAttribute('aria-label')||e.title||e.value||(e.querySelector&&e.querySelector('img[alt]')||{alt:''}).alt||'').replace(/\s+/g,' ').trim();
  const IS=/^(?:(?:sign ?(?:in|up)|log ?in|continue|connect|join|register|sign ?up or (?:sign|log) ?in|iniciar sesi[oó]n|inicia sesi[oó]n|acceder|accede|continuar|contin[uú]a|registrarse|registrarme|reg[ií]strate|ingresar|ingresa|entrar) (?:with|using|via|con|mediante) )?google(?: account)?$/i;
  const b=[...document.querySelectorAll('button,a,[role=button],[role=link],input[type=button],input[type=submit]')].filter(vis).find(e=>IS.test(label(e)));
  if(b){b.setAttribute('data-procurator-g','1');return 'button';}
  return '';
};
// Which screen of Google's own window this is. Tiles are named by address; the caller presses by number.
const GOOGLE_SCREEN=()=>{
  const vis=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>8&&r[0].height>8;};
  const text=String(document.body&&document.body.innerText||'').replace(/\s+/g,' ').slice(0,4000);
  const tiles=[...document.querySelectorAll('[data-identifier]')];
  const shown=tiles.map((e,i)=>({i,e})).filter(x=>vis(x.e)).map(x=>({index:x.i,email:String(x.e.getAttribute('data-identifier')||'').trim().toLowerCase()}));
  if(shown.length)return {kind:'chooser',tiles:shown.slice(0,8)};
  const inputs=[...document.querySelectorAll('input')].filter(vis);
  if(inputs.some(e=>e.type==='password')||/\/challenge\/|\/pwd\b|\/signin\/v\d\/sl\//.test(location.pathname)||/verify it.s you|confirm it.s you|use your passkey|2-step verification|try another way|too many failed attempts|verifica que eres t[uú]|confirma que eres t[uú]|verificaci[oó]n en dos pasos/i.test(text))return {kind:'verify'};
  if(inputs.some(e=>e.type==='email'||e.id==='identifierId'||e.type==='tel'))return {kind:'signed_out'};
  if(/wants (?:to )?(?:access|additional access)|wants access to|select what .{1,60} can access|see, edit|quiere acceder|solicita acceso/i.test(text))return {kind:'access'};
  if(/google will (?:share|allow)|to continue, google|by continuing, google|google compartir[aá]|google permitir[aá]/i.test(text)){
    const go=[...document.querySelectorAll('button,[role=button]')].filter(vis).findIndex(e=>/^(?:continue|confirm|continuar|confirmar)$/i.test(String(e.innerText||'').trim()));
    return {kind:'first_time',go};}
  return {kind:'other'};
};
const wantedAccount=(list,want)=>{
  const w=String(want||'').trim().toLowerCase();
  if(!w)return list.length===1?list[0]:null;
  const mail=list.filter(a=>a.email===w);if(mail.length===1)return mail[0];
  return null;
};
// One request of the owner's: pick the account in Chrome's box; when no box is open, press Google's button first and answer what opens.
async function continueAs(page,step,{effect,opened,until}){
  const G=googleIdp(),context=page.context(),want=String(step.account||'').trim().toLowerCase(),first=step.first_time_ok===true;
  const tab=(await tabInfo(page)).targetId||'';let shown=await boxOf(tab),win=null,picked='',pickedAt=0,who=null,pressed=false,began=false;
  const onPage=p=>{if(!win)win=p;};context.on('page',onPage);
  const start=()=>{if(!began){began=true;effect();}};
  // Google's window is this step's own business: it is not a tab the site opened for the session
  const forget=()=>{for(let i=opened.length-1;i>=0;i--)if(opened[i]===win)opened.splice(i,1);};
  const shut=async()=>{if(win&&!win.isClosed())await win.close().catch(()=>{});};
  const out=(status,more={})=>({status,pressed_button:pressed,...(who?{email:who.email,name:who.name||''}:{}),...more});
  try{
    if(!shown){
      await sleep(350);shown=await boxOf(tab);
      if(!shown){
        const g=await page.evaluate(GOOGLE_BUTTON,G).catch(()=>'');
        if(!g)return out('no_box');
        const loc=page.locator('[data-procurator-g="1"]').first();
        await loc.scrollIntoViewIfNeeded({timeout:3000}).catch(()=>{});
        start();pressed=true;await loc.click({timeout:6000});
      }
    }
    const from=page.url(),t0=Date.now();let tile=0,went=0,agreed=0;
    while(Date.now()<until){
      await sleep(250);
      const b=win?null:await boxOf(tab);
      if(b&&b.dialogId!==picked){
        const v=boxView(b,page.url());
        if(v.type==='ConfirmIdpLogin')return out('stopped',{reason:'google_signed_out',box:v});
        if(v.type==='AutoReauthn'){who=v.accounts[0]||who;picked=b.dialogId;pickedAt=Date.now();continue;}
        if(v.type!=='AccountChooser')return out('stopped',{reason:'google_error',box:v});
        const mine=v.accounts.filter(a=>a.google);
        if(!mine.length)return out('stopped',{reason:'not_google',box:v});
        if(!v.for_this_site)return out('stopped',{reason:'other_site',box:v});
        const a=wantedAccount(mine,want);
        if(!a)return out('stopped',{reason:want?'account_not_there':'which_account',box:v});
        if(!a.used_here&&!first)return out('stopped',{reason:'first_time',box:v,email:a.email,name:a.name});
        start();who=a;picked=b.dialogId;pickedAt=Date.now();
        const r=await askWatch({cmd:'pick',tab,dialog:b.dialogId,index:a.index,email:(b.accounts||[])[a.index].email},8000);
        if(!r||!r.ok)return out('stopped',{reason:'box_changed'});
        continue;
      }
      if(win){
        forget();
        if(win.isClosed()){went=went||Date.now();if(Date.now()-went>1200)return out('continued');continue;}
        if((tile||agreed)&&page.url()!==from)return out('continued',{window_open:true});   // the site went on; its window is still there
        const o=originOfUrl(win.url());
        if(!o||o==='null')continue;
        if(o!==G){                                    // Google sent the window on: the site finishes in it and closes it, or keeps it
          went=went||Date.now();if(Date.now()-went>6000)return out('continued',{window_open:true});continue;}
        const g=await win.evaluate(GOOGLE_SCREEN).catch(()=>null);
        if(!g||g.kind==='other')continue;
        if(g.kind==='chooser'){
          if(tile){if(Date.now()-tile>12000)return out('stopped',{reason:'google_did_not_finish',window_open:true});continue;}
          const a=wantedAccount(g.tiles,want);
          if(!a){const accounts=g.tiles.map(x=>({email:x.email}));await shut();return out('stopped',{reason:want?'account_not_there':'which_account',accounts});}
          who={email:a.email};tile=Date.now();start();
          await win.locator('[data-identifier]').nth(a.index).click({timeout:5000}).catch(()=>{});
          continue;}
        if(g.kind==='first_time'){
          if(!first){await shut();return out('stopped',{reason:'first_time'});}
          if(agreed){if(Date.now()-agreed>12000)return out('stopped',{reason:'google_did_not_finish',window_open:true});continue;}
          if(!(g.go>=0))return out('stopped',{reason:'google_wants_the_owner',window_open:true});
          start();agreed=Date.now();
          await win.evaluate(i=>{const vis=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>8&&r[0].height>8;};
            const b=[...document.querySelectorAll('button,[role=button]')].filter(vis)[i];if(b)b.click();},g.go).catch(()=>{});
          continue;}
        if(g.kind==='access'){await shut();return out('stopped',{reason:'google_asks_access'});}
        return out('stopped',{reason:g.kind==='signed_out'?'google_signed_out':'google_wants_the_owner',window_open:true});
      }
      if(pickedAt){                                   // the box was answered: the page moves on by itself, or takes a moment
        if(page.url()!==from||Date.now()-pickedAt>4000)return out('continued');
        continue;}
      if(originOfUrl(page.url())===G){                // the site's own button took this tab to Google
        return out('stopped',{reason:'google_in_this_tab'});}
      if(Date.now()-t0>15000)return out('stopped',{reason:'nothing_opened'});
    }
    return out(pickedAt||tile?'continued':'stopped',pickedAt||tile?{}:{reason:'nothing_opened'});
  }finally{
    context.off('page',onPage);if(win)forget();
    await page.evaluate(()=>{for(const e of document.querySelectorAll('[data-procurator-g]'))e.removeAttribute('data-procurator-g');}).catch(()=>{});
  }
}
// What a page read adds: the box that stands over the page now.
async function lookForBox(page){
  let on='';try{on=new URL(page.url()).protocol;}catch{}
  if(!/^https?:$/.test(on))return {};
  if(!RUN.input||!RUN.input.box_socket)return {};
  const b=await boxOf((await tabInfo(page)).targetId||'');
  // 0.51.0: a permission box of Chrome's over this page (location, camera ...); the owner answers it, the page can be used meanwhile
  const a=Number(RUN.input.proto)>=PROTO_ASK?await askWatch({cmd:'ask',tab:(await tabInfo(page)).targetId||''}):null;
  return {...(b?{chrome_box:boxView(b,page.url())}:{}),...(a&&a.ok&&a.ask?{chrome_ask:a.ask}:{})};
}
// 0.50.0 (Dec 27; the owner: "automatically and without user input accept and close the cookie consent banner on all pages"): a cookie
// notice is accepted and gone before the page is read, in code: no card, no model call, no question. COOKIE_BUTTON runs INSIDE THE
// BROWSER (nothing from this file's scope) in the page and in a consent service's own frame, and returns the one button to press:
//   · the button of a consent service known by its id, or
//   · a button whose own words accept, understand or close, in a box that speaks of cookies and is a layer over the page or is
//     named after cookies or consent.
// Never a box that asks for anything else: one with a field to type in, a tick box that is not about cookies, a question about age,
// or words that agree to terms (such a box is only closed with its own X). Never a link to another page. Each button is tried twice at most.
const COOKIE_BUTTON=()=>{
  const deep=(sel,root=document)=>{const out=[],roots=new Set();const walk=r=>{if(roots.has(r)||roots.size>400)return;roots.add(r);for(const e of r.querySelectorAll(sel))out.push(e);for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(root);return out;};
  const up=n=>n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;
  const seen=e=>{const r=e.getBoundingClientRect();if(!(r.width>2&&r.height>2)||r.bottom<=0||r.right<=0||r.top>=innerHeight||r.left>=innerWidth)return false;const s=getComputedStyle(e);if(s.visibility==='hidden'||s.display==='none'||s.pointerEvents==='none')return false;
    for(let n=e,d=0;n&&d<30;n=up(n),d++)if(Number(getComputedStyle(n).opacity)<0.05)return false;return true;};
  const tried=window[Symbol.for('owner.cookies')]||(Object.defineProperty(window,Symbol.for('owner.cookies'),{value:new WeakMap(),enumerable:false}),window[Symbol.for('owner.cookies')]);
  const usable=e=>!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&seen(e)&&(tried.get(e)||0)<2;
  const take=e=>{tried.set(e,(tried.get(e)||0)+1);return e;};
  const KNOWN='#onetrust-accept-btn-handler,#accept-recommended-btn-handler,#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll,#CybotCookiebotDialogBodyButtonAccept,#CybotCookiebotDialogBodyLevelButtonAccept,#truste-consent-button,#didomi-notice-agree-button,[data-testid="uc-accept-all-button"],.fc-cta-consent,#hs-eu-confirmation-button,.osano-cm-accept-all,.iubenda-cs-accept-btn,#axeptio_btn_acceptAll,.cmplz-accept,#wt-cli-accept-all-btn,#cookie_action_close_header,.cky-btn-accept,#ccc-recommended-settings,.t-acceptAllButton,[data-cookiefirst-action="accept"],#shopify-pc__banner__btn-accept,.cc-window .cc-allow,.cc-window .cc-dismiss,.qc-cmp2-summary-buttons button[mode="primary"],#sp-cc-accept,.cookie-notice-container #cn-accept-cookie';
  for(const e of deep(KNOWN))if(usable(e))return take(e);
  const label=e=>String(e.innerText||e.value||'').replace(/\s+/g,' ').trim()||String(e.getAttribute('aria-label')||e.title||'').replace(/\s+/g,' ').trim();
  const YES=[
    /^(?:yes,? )?(?:i )?(?:accept|agree|allow|consent|approve|enable)(?: to)?(?: (?:all|the|use|of|our|these|optional|additional|recommended|cookies?|settings|tracking|and|&|close|continue|proceed|everything))*[.!]?$|^(?:accept|agree|allow)(?: all)?(?: cookies)?,? (?:and|&) (?:close|continue|proceed)$|^(?:s[ií],? )?(?:acept(?:ar|o)|permit(?:ir|o)|estoy de acuerdo|de acuerdo)(?: (?:todas?|todos?|las|el|uso|de|cookies|y|cerrar|continuar))*$|^(?:tout accepter|accepter|j['’]accepte|autoriser)(?: (?:tout|tous|toutes|les|cookies|et|fermer|continuer))*$|^(?:alle[ns]? )?(?:cookies )?(?:akzeptieren|zulassen|erlauben|zustimmen|annehmen)$|^(?:ich )?(?:akzeptiere|stimme zu)$|^accett(?:a|o)(?: (?:tutti|tutto|i|cookie|e|chiudi|continua))*$|^(?:aceitar|aceito|permitir|concordo)(?: (?:todos|tudo|os|cookies|e|fechar|continuar))*$|^(?:alles? |alle cookies )?(?:accepteren|toestaan)$|^akkoord$/i,
    /^(?:ok(?:ay)?|got it|i understand|understood|i['’]m ok with (?:that|this|cookies)|that['’]s (?:ok|fine)|sounds good|sure|entendido|vale|d['’]accord|verstanden|einverstanden|ho capito|entendi)[.!,]?(?: thanks?(?: you)?)?[.!]?$/i,
    /^(?:close|dismiss|hide|continue|cerrar|continuar|fermer|schlie(?:ß|ss)en|chiudi|fechar|sluiten|[x×✕✖✗]|(?:close|dismiss|hide) (?:this |the )?(?:cookie |cookies |consent |privacy )?(?:banner|notice|message|dialog|popup|pop-up|bar|cookies))$/i];
  const COOKIE=/\bcookies?\b|tracking technolog|galletas inform/i,NAMED=/cookie|consent|gdpr|ccpa|\bcmp\b/i;
  const TERMS=/(?:agree|accept|consent|acept\w*|acuerdo)(?:ing|s)?(?: to| with| con)? (?:our |the |these |los |nuestros )?(?:terms|conditions|user agreement|membership agreement|license|t[eé]rminos|condiciones)/i;
  const AGE=/\b(?:18|19|21)\+|\b(?:over|under|at least|mayor(?:es)? de) (?:the age of )?(?:13|16|18|19|21)\b|years of age|date of birth/i;
  const KIND=/cookie|necessary|essential|required|functional|performance|analytic|statistic|preference|marketing|targeting|advertis|personali[sz]|social media|necesari|funcional|rendimiento|an[aá]li|publicidad/i;
  let best=null,at=9;
  for(const e of deep('button,[role="button"],input[type="button"],input[type="submit"],a')){
    if(e.tagName==='A'&&!/^(?:#.*|javascript:.*)?$/i.test(e.getAttribute('href')||''))continue;
    const said=label(e);if(!said||said.length>60)continue;
    const rank=YES.findIndex(r=>r.test(said));if(rank<0||rank>=at||!usable(e))continue;
    // the box: the smallest one around the button that speaks of cookies and lies over the page, or carries such a name
    let box=null,layer=false,named=false,text='';
    for(let n=up(e),d=0;n&&n!==document.body&&n!==document.documentElement&&d<14;n=up(n),d++){
      const cs=getComputedStyle(n),t=String(n.innerText||'');
      if(t.length>6000)break;
      if(cs.position==='fixed'||cs.position==='sticky'||(cs.position==='absolute'&&Number(cs.zIndex)>0)||n.tagName==='DIALOG'||/dialog/.test(n.getAttribute('role')||''))layer=true;
      if(NAMED.test(n.id+' '+String(n.getAttribute('class')||'')+' '+(n.getAttribute('aria-label')||'')+' '+n.tagName+' '+(n.getAttribute('data-testid')||'')))named=true;
      if(t.length>=25&&COOKIE.test(t)&&(layer||named)){box=n;text=t;break;}
    }
    // a consent service's frame holds nothing but the notice
    if(!box&&window!==window.top){const t=String(document.body&&document.body.innerText||'');if(t.length>=25&&t.length<9000&&COOKIE.test(t.slice(0,3000))&&NAMED.test(location.href)){box=document.body;text=t;}}
    if(!box||AGE.test(text))continue;
    if(rank<2&&TERMS.test(text))continue;
    if(deep('input,textarea,select,[contenteditable="true"]',box).some(f=>{
      if(!seen(f)&&f.type!=='checkbox')return false;
      if(/^(?:button|submit|reset|hidden|image)$/.test(f.type||''))return false;
      if(f.type==='checkbox'||f.type==='radio'){const l=[...(f.labels||[])].map(x=>x.innerText).join(' ')||f.getAttribute('aria-label')||f.name||f.id||'';return !KIND.test(l+' '+f.name+' '+f.id);}
      return true;}))continue;
    best=e;at=rank;if(!at)break;
  }
  return best?take(best):null;
};
const COOKIE_FRAME=/consent|cookie|privacy-mgmt|privacymanager|trustarc|truste|onetrust|quantcast|didomi|usercentrics|cookiebot|sp_message|cmp|gdpr/i;
const COOKIE_WORDS=/cookie|consent|gdpr|privacy|acept|accept/i;
const COOKIE_STEP=/cookie|consent|accept|agree|allow|reject|decline|necessary|preferences|settings|understand|got it|acept|rechaz/i;
// Presses the page's cookie notice away. Returns the words of the button that was pressed, or null. Never throws: a page whose notice
// stays is read with it, as before.
async function closeCookies(page,deadline=Date.now()+8000){
  let on='';try{on=new URL(page.url()).protocol;}catch{}
  if(!/^https?:$/.test(on))return null;
  let pressed=null;
  for(let round=0;round<3&&Date.now()<deadline-1500;round++){
    let hit=null;
    for(const f of page.frames()){
      if(f!==page.mainFrame()&&!COOKIE_FRAME.test(f.url()+' '+f.name()))continue;
      const h=await within(f.evaluateHandle(COOKIE_BUTTON),2500).catch(()=>null),e=h&&h.asElement&&h.asElement();
      if(e){hit=e;break;}
      if(h&&h.dispose)h.dispose().catch(()=>{});
    }
    if(!hit)break;
    const since=Date.now(),said=await hit.evaluate(e=>String(e.innerText||e.value||e.getAttribute('aria-label')||e.title||'').replace(/\s+/g,' ').trim().slice(0,60)).catch(()=>'');
    try{await hit.click({timeout:1500,noWaitAfter:true});}catch{await hit.evaluate(e=>{if(e.isConnected)e.click();}).catch(()=>{});}
    let gone=false;for(const until=Date.now()+1500;Date.now()<until&&!gone;){gone=await within(hit.evaluate(e=>{const r=e.getBoundingClientRect(),s=e.isConnected&&getComputedStyle(e);return !e.isConnected||!(r.width>0&&r.height>0)||s.visibility==='hidden'||r.top>=innerHeight||r.bottom<=0||Number(s.opacity)<0.05;}),1000).catch(()=>true);if(!gone)await page.waitForTimeout(100).catch(()=>{});}
    hit.dispose().catch(()=>{});
    // some sites load the page again once the answer is given
    await page.waitForLoadState('domcontentloaded',{timeout:Math.max(500,Math.min(6000,deadline-Date.now()))}).catch(()=>{});
    await quiet(page,since,{wait:'frame',limit:Math.max(300,Math.min(2500,deadline-Date.now()))}).catch(()=>{});
    if(gone){pressed=said||'close';break;}
  }
  return pressed;
}
// 0.47.0: how a site's own dialog is answered. alert: OK (it only informs; its text is reported, often a validation message).
// confirm, prompt and beforeunload: OK once, only on an operation the server marked dialog_ok (an approved final or commit step),
// and never when the box names another action (delete, cancel an order or account, a payment or an amount); otherwise Cancel
// ("Stay on page"), which commits nothing, and the text goes back so the owner can approve that exact box.
const DIALOG_OTHER_ACTION=/\b(?:delet\w*|remov\w*|cancel\s+(?:your\s+|the\s+|this\s+)?(?:order|appointment|booking|reservation|subscription|account|membership|claim|request)|close\s+(?:your\s+|the\s+)?account|unsubscrib\w*|transfer|refund|pay(?:ment)?|charg\w*|purchas\w*|buy)\b/i;   // 0.50.0: an amount alone ("apply for the $168/hr role?") is no longer a reason
// 0.51.1: the owner approved a removal and the site asked "Delete this?": answered Cancel, so an approved removal could never happen
// on a site that asks this way. On a step the server marks dialog_remove (its class is a removal), a box that names only a
// removal is OK, once. A payment, an order, a subscription or an account in the box is still Cancel.
const DIALOG_NOT_A_REMOVAL=/\b(?:cancel\w*|account|unsubscrib\w*|transfer|refund|pay(?:ment)?|charg\w*|purchas\w*|buy|order|subscription|membership)\b/i;
function dialogRule(type,message,input,log){
  if(type==='alert')return 'ok';
  const allowed=input&&input.operation==='act'&&input.dialog_ok===true;
  if(!allowed)return 'cancel';
  if(log.some(x=>x.answer==='ok'&&x.type!=='alert'))return 'cancel';      // one confirmation per approved step
  if(DIALOG_OTHER_ACTION.test(String(message||'')))return input.dialog_remove===true&&!DIALOG_NOT_A_REMOVAL.test(String(message||''))?'ok':'cancel';
  return 'ok';
}
async function answerDialog(d,input,log){
  const type=String(d.type()||''),message=wellFormed(String(d.message()||'').replace(/\s+/g,' ').trim().slice(0,300));
  const answer=dialogRule(type,message,input,log);
  log.push({type,message,answer,at:Date.now()});
  if(answer==='ok')await d.accept();else await d.dismiss();
}
async function runOperation(input,progress=()=>{},connect=(url,options)=>chromium.connectOverCDP(url,options)){
  let browser,page,tracing=null;const adsClosed=[];
  const closedTabs=()=>adsClosed.length?{closed_tabs:adsClosed.slice(0,10).map(h=>({host:h.slice(0,120),why:'advertisement'}))}:{};
  const deadline=Date.now()+55000,solve={active:false};
  let stage='connect',effects=0;
  const phase=value=>{stage=value;progress({event:'phase',stage});};
  // Announced synchronously immediately before each page effect. If none was
  // announced, nothing was typed or clicked and the action can be re-planned.
  const effect=()=>{effects++;progress({event:'effect_started'});};
  // 0.48.0 (S4): an announced effect that provably did not happen (see the click below) is taken back, on the same pipe, so the
  // server and the watchdog count it out again. Only where the browser refused the input before any of it reached the page.
  const withdraw=why=>{effects--;progress({event:'effect_withdrawn',why});};
  progress({event:'protocol',version:2});
  try {
    phase('connect');
    browser=await connect(input.connectUrl,{timeout:25000});
    const context=browser.contexts()[0];if(!context)throw new Error('No browser context');
    // 0.47.0 (Dec 10, a regulator's complaint form): a site's own confirm(), alert(), prompt() or "Leave site?" box. With no listener the
    // browser library answered every one with Cancel, so an approved Submit was silently not sent. Now each box is answered by
    // dialogRule and reported with its text. Listening here also keeps the library from answering it by itself.
    RUN.dialogs=[];
    context.on('dialog',d=>{answerDialog(d,input,RUN.dialogs).catch(()=>{});});
    // 0.43.0 (web 0.51.19, Nov 28, MyChart Central's Lakeview link): tabs. `tabs` lists the open tabs (addresses without their
    // query, which can hold a one-time ticket) and closes the ones named; it reads no page.
    if(input.operation==='tabs'){
      const close=new Set((Array.isArray(input.close)?input.close:[]).filter(x=>typeof x==='string').slice(0,8)),tabs=[],closed=[];
      // 0.45.6: open a new tab on an address (the server checked it; http(s) only here too), up to TAB_MAX tabs in this browser.
      let opened=null,openedUrl='';
      if(typeof input.open==='string'&&input.open){
        let ok=false;try{ok=/^https?:$/.test(new URL(input.open).protocol);}catch{}
        if(!ok)return {ok:false,kind:'tab_address_refused'};
        const live=context.pages().filter(x=>!x.isClosed());
        if(live.length>=TAB_MAX)return {ok:false,kind:'tab_limit',max:TAB_MAX,open_tabs:live.length};
        const p=await context.newPage();
        await p.goto(input.open,{waitUntil:'domcontentloaded',timeout:25000}).catch(()=>{});
        await p.bringToFront().catch(()=>{});
        opened=String((await tabInfo(p)).targetId||'');openedUrl=p.url();
      }
      for(const p of context.pages().filter(x=>!x.isClosed())){
        const i=await tabInfo(p);
        if(i.targetId&&close.has(i.targetId)){await p.close().catch(()=>{});closed.push(i.targetId);continue;}
        let where='';try{const u=new URL(p.url());where=/^https?:$/.test(u.protocol)?u.origin+u.pathname:u.protocol;}catch{}
        tabs.push({tab:String(i.targetId||''),opener:String(i.openerId||''),url:where.slice(0,300)});
      }
      return {ok:true,tabs:tabs.slice(0,20),closed,max:TAB_MAX,...(opened!==null?{opened,opened_url:String(openedUrl).slice(0,600)}:{})};
    }
    // The session's working tab: the one the server names (a tab a site opened and the session moved to), else the task's own
    // tab (0.41.0: the first one no other open tab opened, not whichever Chrome lists first).
    if(typeof input.tab==='string'&&input.tab){
      for(const p of context.pages().filter(x=>!x.isClosed())){if((await tabInfo(p)).targetId===input.tab){page=p;break;}}
      if(!page)return {ok:false,kind:'tab_gone'};
      await page.bringToFront().catch(()=>{});
    }
    else page=(await mainPage(context))||await context.newPage();
    page.setDefaultTimeout(12000);
    trackPage(page);   // 0.39.0: from the start, so every wait knows which requests are recent
    // 0.45.10 (F25): a busy page is reported before anything is tried on it. Not for an open (it loads a new page) nor for a step
    // that only goes to another address (that is how a busy page is left). A picture is still tried: it may come from the
    // browser itself, and the owner asked to see the page.
    RUN.page=page;RUN.busy=0;
    const leaves=input.operation==='init'||(input.operation==='act'&&Array.isArray(input.steps)&&input.steps.length>0&&input.steps.every(st=>st&&st.kind==='navigate'));
    if(!leaves){
      RUN.busy=input.operation==='screenshot'?await busyFor(page,1):await busyFor(page);
      if(RUN.busy&&input.operation!=='screenshot')
        return input.operation==='act'?{ok:false,kind:'not_dispatched',reason:'page_busy',error_stage:'connect',error_type:'page_busy',busy_ms:RUN.busy}:{ok:false,kind:'page_busy',busy_ms:RUN.busy};
    }
    if((input.operation==='act'||input.operation==='init')&&input.never)await guardNever(page,input.never);   // 0.45.9 (R8-A)
    RUN.input=input;RUN.tabLimit=false;RUN.pending=null;RUN.frameOrigins=Array.isArray(input.frame_origins)?input.frame_origins.filter(x=>typeof x==='string').slice(0,4):[];
    // 0.37.0: newer reading features only for a server that asks for them (so the exact-page check stays the same both ends).
    const extras=Number(input.proto)>=PROTO_EXTRAS,reading=extras&&input.operation==='snapshot';
    const findText=reading&&typeof input.find_text==='string'?input.find_text.replace(/\s+/g,' ').trim().slice(0,120):'';
    RUN.extras=extras;RUN.wide=extras&&Number(input.proto)>=PROTO_WIDE;RUN.longValues=extras&&Number(input.proto)>=PROTO_LONG_VALUES;RUN.wholeText=!!findText;RUN.fullText=null;RUN.frameTexts=[];
    RUN.textLimit=reading&&Number.isInteger(input.text_limit)?Math.max(12000,Math.min(input.text_limit,240000)):12000;
    // Phase 6 mobile mode: a narrow viewport only (no user-agent or device change: no fingerprint change).
    try{const v=await page.evaluate(()=>({width:innerWidth,height:innerHeight}));
      if(input.viewport==='mobile'&&!(v&&v.width===MOBILE.width&&v.height===MOBILE.height))await page.setViewportSize(MOBILE);
      else if(input.viewport!=='mobile'&&v&&v.width===MOBILE.width&&v.height===MOBILE.height)await page.setViewportSize(DESKTOP);}catch{}
    // Playwright trace of this act (DOM snapshots + screenshots) for /webtrace; never returned to the model.
    if(input.operation==='act'&&inboxPath(input.trace_path,'.zip')){try{if(await within(context.tracing.start({screenshots:true,snapshots:true}),4000)!=='timeout')tracing=context;}catch{}}
    if(input.operation==='look'){
      // Phase 3 vision sidecar: one viewport screenshot with numbered boxes on the snapshot's controls
      // (set-of-marks). The image goes to the broker only; the broker asks the vision model and returns text.
      phase('look');await settle(page,1200);
      const snap=await snapshot(page,{boxes:true});
      if((!input.relaxed&&LOGIN_URL.test(page.url()))||snap.controls.some(c=>c.type==='password'||(!input.relaxed&&c.value==='[manual entry only]')))return {ok:false,kind:'look_refused_signin'};
      if(input.figure===true){
        const fig=await figureShot(page,context).catch(()=>null);
        if(fig){const view=await page.evaluate(()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio||1}));
          return {ok:true,image_b64:fig.image.toString('base64'),image_type:fig.type,figure:fig.info,marks:[],viewport:view,url:page.url(),title:(await page.title()).slice(0,200),digest:digest(await snapshot(page))};}
      }
      const marks=snap.controls.filter(c=>c.box).slice(0,80).map(c=>({ref:c.ref,label:String(c.label||'').slice(0,60),tag:c.tag,type:c.type,box:c.box}));
      await page.evaluate(marks=>{const root=document.createElement('div');root.id='__procurator_marks';root.setAttribute('aria-hidden','true');
        root.style.cssText='position:fixed;inset:0;pointer-events:none;z-index:2147483647';
        for(const m of marks){const b=document.createElement('div');b.style.cssText=`position:fixed;left:${m.box[0]}px;top:${m.box[1]}px;width:${m.box[2]}px;height:${m.box[3]}px;outline:2px solid #ff2d55;box-sizing:border-box`;
          const t=document.createElement('span');t.textContent=m.ref;t.style.cssText='position:absolute;left:0;top:-14px;background:#ff2d55;color:#fff;font:bold 11px/14px monospace;padding:0 2px';b.appendChild(t);root.appendChild(b);}
        document.documentElement.appendChild(root);},marks);
      let shot;try{shot=await page.screenshot({type:'jpeg',quality:60,fullPage:false,timeout:15000});}
      finally{await page.evaluate(()=>document.getElementById('__procurator_marks')?.remove()).catch(()=>{});}
      const view=await page.evaluate(()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio||1}));
      return {ok:true,image_b64:shot.toString('base64'),marks,viewport:view,url:page.url(),title:(await page.title()).slice(0,200),digest:digest(await snapshot(page))};
    }
    if(input.operation==='see'){
      // 0.53.0: the picture for the assistant's own eyes. Nothing is pressed or typed; at most the page is scrolled, by the wheel, at the
      // place the assistant names (a list inside the page scrolls under the mouse, however it is built). Boxes that hold a password, a code
      // or a card number are grey in it.
      phase('see');await settle(page,1200);
      const dir=input.scroll,at=input.at&&Number.isFinite(input.at.x)&&Number.isFinite(input.at.y)&&input.at.w>0&&input.at.h>0?input.at:null;
      if(['up','down','top','bottom'].includes(dir)){
        const v=await page.evaluate(()=>({width:innerWidth,height:innerHeight}));
        const p=at?{x:at.x*v.width/at.w,y:at.y*v.height/at.h}:{x:v.width/2,y:v.height/2};
        await page.mouse.move(p.x,p.y);
        if(dir==='up'||dir==='down')await page.mouse.wheel(0,(dir==='up'?-1:1)*Math.round(v.height*0.75));
        else{for(let i=0;i<12;i++){const was=await page.evaluate(()=>scrollY);await page.mouse.wheel(0,(dir==='top'?-1:1)*4000);await page.waitForTimeout(120);if(!at&&await page.evaluate(()=>scrollY)===was)break;}}
        await page.waitForTimeout(350);
      }
      const pic=await HANDS.picture(page,{quality:Math.max(40,Math.min(Number(input.quality)||70,85))});
      return {ok:true,image_b64:pic.jpeg.toString('base64'),shot:{sig:pic.sig,w:pic.w,h:pic.h,sha:pic.sha},viewport:pic.view,url:page.url(),title:(await page.title().catch(()=>'')).slice(0,200)};
    }
    if(input.operation==='under'||input.operation==='marked'){
      // 0.53.0: what Chrome has at each mark (the server decides from it which rules and which card the step gets), or the page's picture with
      // the marks drawn in, for the owner's card. The place at each mark must still look as it did on the picture the marks were made on.
      phase('under');
      const marks=(Array.isArray(input.marks)?input.marks:[]).slice(0,16).map(m=>({x:Number(m?.x),y:Number(m?.y)}));
      const got=await HANDS.checkMarks(page,input.shot,marks);
      if(!got.ok)return {ok:false,kind:'place_changed',reason:got.why,...(got.mark!==undefined?{mark:got.mark}:{})};
      const about=got.points.map(p=>{const {node,box,...w}=p.what;return {...w,...(box?{w:Math.round(box.w),h:Math.round(box.h)}:{})};});
      if(input.operation==='under')return {ok:true,marks:about,url:page.url()};
      const img=HANDS.decodePng((await HANDS.capture(page,{jpeg:false})).png);HANDS.drawMarks(img,marks.map((m,i)=>({...m,n:i+1})));
      return {ok:true,marks:about,image_b64:HANDS.encodePng(img).toString('base64'),url:page.url()};
    }
    if(input.operation==='point'){
      // Read-only: what interactive element sits at (x,y) in the viewport.
      phase('point');
      return {ok:true,element:await probePoint(page,Number(input.x),Number(input.y))};
    }
    if(input.operation==='capture'){
      // Read-only page archive (MHTML) plus the serialized snapshot, for offline fixtures. Nothing is clicked or typed.
      const target=inboxPath(input.capture_path,'.mhtml');if(!target)return {ok:false,kind:'capture_refused'};
      await settle(page,800);
      const cdp=await context.newCDPSession(page);const {data}=await within(cdp.send('Page.captureSnapshot',{format:'mhtml'}),15000).then(x=>x==='timeout'?{}:x);
      if(!data)return {ok:false,kind:'capture_timeout'};
      if(data.length>15_000_000)return {ok:false,kind:'capture_too_large',bytes:data.length};
      require('node:fs').writeFileSync(target,data,{mode:0o640});
      return {ok:true,bytes:data.length,url:page.url(),snapshot:await snapshot(page)};
    }
    if(input.operation==='save_file'){
      // 0.51.0: the PDF that is open here (in this tab, in a frame of the page, or in a tab the page opened), byte for byte. Nothing is pressed.
      const target=inboxPath(input.save_to,'.bin');if(!target)return {ok:false,kind:'save_refused'};
      await settle(page,800);
      const doc=await isPdfTab(page)?page:(await docTabs(page)).pop()||await pdfFrame(page);
      if(!doc)return {ok:false,kind:'no_document',url:page.url(),title:(await page.title().catch(()=>'')).slice(0,160)};
      const got=await within(doc.evaluate(PDF_BYTES,DL_SEND).catch(()=>({error:'fetch_failed'})),40000);
      if(!got||got==='timeout'||got.error)return {ok:false,kind:'save_failed',reason:got==='timeout'?'timeout':got&&got.error||'fetch_failed',...(got&&got.bytes?{bytes:got.bytes}:{})};
      const at=doc.url();let name='';if(!/^blob:/.test(at))try{name=decodeURIComponent(new URL(at).pathname.split('/').filter(Boolean).pop()||'').slice(0,120);}catch{}
      const title=wellFormed(String(await page.title().catch(()=>'')).replace(/\s+/g,' ').trim().slice(0,120));
      require('node:fs').writeFileSync(target,Buffer.from(got.b64,'base64'),{mode:0o640});
      return {ok:true,file:{name:/\.pdf$/i.test(name)?name:'',title,bytes:got.bytes},url:page.url()};
    }
    if(MIRROR_OPS.includes(input.operation)){
      // 0.51.1: only a home machine sets input.mirror, and only for a chatgpt-mirror or claude-mirror profile.
      if(input.mirror!==true)return {ok:false,kind:'mirror_profile_only'};
      phase(input.operation);
      return input.operation==='mirror_list'?await mirrorList(page,input,deadline):await mirrorChat(page,input,deadline);
    }
    page.on('console',message=>{
      const text=message.text();
      if(text==='browserbase-solving-started')solve.active=true;
      else if(['browserbase-solving-finished','browserbase-solving-errored'].includes(text))solve.active=false;
    });
    // 0.50.0: a cookie notice is accepted before the page is read, and again when it came up while the page loaded (closeCookies).
    let cookies=null;const cookieTime=()=>Math.min(Date.now()+8000,deadline-15000);
    const read=async()=>{
      if(input.cookies!=='off')cookies=await closeCookies(page,cookieTime())||cookies;
      let got=await readPage();
      if(input.cookies!=='off'&&!cookies&&!/^verif/.test(got.readiness?.state||'')&&(COOKIE_WORDS.test(got.text||'')||(got.overlays||[]).some(o=>o.kind==='cookie_banner'))){cookies=await closeCookies(page,cookieTime());if(cookies)got=await readPage();}
      if(cookies)got.cookie_banner={closed:true,button:cookies};
      return got;};
    const readPage=()=>readableSnapshot(page,solve,{read:()=>snapshot(page,{projectScope:!!input.project_scope,projectPreview:['project_file','claude_sources','claude_file'].includes(input.operation)}),waitMs:Math.min((input.wait_seconds??(input.operation==='init'?30:15))*1000,Math.max(0,deadline-Date.now()-4000))});
    const originOK=()=>input.practice?page.url()==='about:blank':inScope(input,page.url());
    if(input.operation==='owner_state'||input.operation==='owner_choose'||(input.with_state&&(input.operation==='owner_login'||input.operation==='owner_code'))){
      // 0.34.4 sign-in card: each owner step answers with what the page asks for next. Owner-only, like the steps below.
      phase(input.operation);
      if(input.operation==='owner_state')return await ownerState(context);
      const before=await ownerState(context);
      const r=input.operation==='owner_choose'?await ownerChoose(context,input):await ownerSignIn(context,input);
      const after=r.ok?await settledState(context,before):await ownerState(context);
      return {...r,...(after&&after.ok?{state:after.state}:{})};
    }
    if(input.operation==='owner_login'||input.operation==='owner_code'){
      // Owner sign-in relayed from the phone page (their password manager filled it there). The
      // driver finds the site's own login/code boxes, fills them and submits. Values are never
      // returned, read back or logged; only whether a form was found and submitted.
      phase(input.operation);
      return await ownerSignIn(context,input);
    }
    if(['owner_shot','owner_tap','owner_scroll'].includes(input.operation)){
      // Phone sign-in page (Nov 5): iPhone shows no keyboard while Browserbase's live view is embedded,
      // so the phone page shows this picture instead and relays their taps and scrolls. Owner-only: the
      // broker allows these for a pending owner sign-in session and never returns the picture to the bot.
      phase(input.operation);
      return await ownerView(context,input);
    }
    if(input.operation==='owner_keys'){
      // Owner typing relayed from the phone sign-in page into whatever field HE tapped in the
      // live view. The text is never returned, logged or read back (Browserbase live view has
      // no mobile keyboard). Only allowed by the broker for a pending owner sign-in session.
      phase('owner_keys');
      let target=page;
      for(const p of context.pages()){if(await p.evaluate(()=>document.hasFocus()).catch(()=>false))target=p;}
      const KEYS=['Tab','Enter','Backspace','Escape','ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Space'];
      if(input.clear){await target.keyboard.press('ControlOrMeta+A');await target.keyboard.press('Backspace');}
      if(typeof input.text==='string'&&input.text)await target.keyboard.insertText(input.text);
      if(input.key){if(!KEYS.includes(input.key))throw new Error('Unsupported key');await target.keyboard.press(input.key);}
      return {ok:true};
    }
    // 0.34.3: ChatGPT Library (every file uploaded to or created in any chat). The list comes from the data the Library page
    // loads for itself (captured passively, no extra requests); the page's own rows are the fallback.
    const libraryData=[];
    const onLibraryData=async r=>{try{
      if(r.request().method()!=='GET'||r.status()!==200||libraryData.length>=60)return;
      const u=new URL(r.url());if(u.origin!=='https://chatgpt.com'||!/^\/backend-api\//.test(u.pathname)||!/file|librar|asset/i.test(u.pathname))return;
      if(!/json/i.test(r.headers()['content-type']||''))return;
      if(Number(r.headers()['content-length']||0)>5*1024*1024)return;
      libraryData.push(await r.json());
    }catch{}};
    if(LIBRARY_OPS.includes(input.operation))page.on('response',onLibraryData);
    if(['init','read_url','project_sources','project_file','project_catalog','claude_catalog','claude_sources','claude_file',...CHAT_OPS,...LIBRARY_OPS].includes(input.operation)) {
      phase('read_navigation');
      if(input.practice)await page.setContent(PRACTICE,{waitUntil:'domcontentloaded'});
      else {
        const target=input.operation==='init'?input.url:input.read_url;
        if(!inScope(input,target))throw new Error('Read navigation origin mismatch');
        const navAt=Date.now();
        if(!['project_sources','project_file','claude_sources','claude_file'].includes(input.operation)||page.url().split('?')[0]!==target.split('?')[0])await page.goto(target,{waitUntil:'domcontentloaded',timeout:25000});
        if(input.project_scope)await page.waitForFunction(()=>Array.from(document.querySelectorAll('main,[role="main"],[role="alert"]')).some(e=>(e.innerText||'').trim().length>0),{},{timeout:Math.min(20000,Math.max(1000,deadline-Date.now()-5000))});
        else RUN.pending=await pageWait(page,navAt,Math.max(2500,Math.min(8000,deadline-Date.now()-15000)));   // 0.48.0 (S3); was settle(page,2500)
      }
    }
    // 0.45.5: a screenshot is the owner looking at his own browser: it is taken wherever the page has gone (password, code and card
    // boxes are still painted over). Every other operation keeps the site check.
    if(!originOK()&&input.operation!=='screenshot')return {ok:false,kind:'origin_changed',...(()=>{try{const u=new URL(page.url());u.hash='';return {host:u.hostname.slice(0,120),url:u.protocol==='https:'?u.href.slice(0,600):''};}catch{return {host:'',url:''};}})()};
    if(input.project_scope&&/\/(?:auth\/)?(?:login|signin|sign-in)(?:\/|$)/i.test(new URL(page.url()).pathname))return {ok:false,kind:'authentication_required'};
    const claudeCatalog=async()=>{
      await page.locator('main a[href*="/project/"]').first().waitFor({state:'visible',timeout:15000});
      return page.locator('main a[href]').evaluateAll(nodes=>nodes.slice(0,300).map(e=>({name:(e.getAttribute('aria-label')||e.innerText||'').replace(/\s+/g,' ').trim(),url:e.href}))
        .filter(x=>x.name&&/^https:\/\/claude\.ai\/project\/[a-fA-F0-9-]{20,64}\/?$/.test(x.url)));
    };
    if(['claude_catalog','claude_sources','claude_file'].includes(input.operation)){
      phase('claude_project_view');
      if(input.origin!=='https://claude.ai'||!input.project_scope)throw new Error('Unsupported Claude source view');
      if(input.operation==='claude_catalog')return {ok:true,catalog:await claudeCatalog()};
      if(input.project_name){
        const matches=pick(await claudeCatalog(),input.project_name);
        if(matches.length!==1)return {ok:false,kind:'project_name_unavailable',matches:matches.length,error_stage:stage};
        await page.goto(matches[0].url,{waitUntil:'domcontentloaded',timeout:25000});
      }
      await page.locator('[data-testid="project-body"]').waitFor({state:'visible',timeout:20000});
      const context=page.getByRole('dialog',{name:'Context',exact:true});
      if(!await context.isVisible()){
        await page.locator('[data-testid="project-body"] [data-testid="project-doc-uploader-dropdown-trigger"]').waitFor({state:'visible',timeout:20000});
        await page.getByRole('button',{name:'Show context',exact:true}).click({timeout:15000});
      }
      await context.waitFor({state:'visible',timeout:15000});
      const files=await context.locator('button[aria-label]').evaluateAll(nodes=>{
        const names=new Set(nodes.map(e=>e.getAttribute('aria-label')));
        return [...names].filter(name=>names.has('More options for '+name)).map(name=>({name}));
      });
      if(input.operation==='claude_file'){
        phase('claude_file_preview');
        if(!files.some(x=>x.name===input.file_name))return {ok:false,kind:'file_not_found'};
        const hasPreview=await page.evaluate(filename=>{
          const norm=x=>x.replace(/[_\s]+/g,' ').trim().toLowerCase(),stem=norm(filename.replace(/\.[^.]+$/,''));
          return [...document.querySelectorAll('[role="dialog"] h3')].some(h=>h.children.length>=2&&norm(h.children[0].textContent)===stem&&/\d[\d,.]*\s*(?:[kMGT]?B|bytes)/i.test(h.children[1].textContent));
        },input.file_name);
        if(!hasPreview)await context.getByRole('button',{name:input.file_name,exact:true}).press('Enter',{timeout:15000});
        await page.waitForFunction(filename=>{
          const norm=x=>x.replace(/[_\s]+/g,' ').trim().toLowerCase(),stem=norm(filename.replace(/\.[^.]+$/,''));
          const h=[...document.querySelectorAll('[role="dialog"] h3')].find(h=>h.children.length>=2&&norm(h.children[0].textContent)===stem&&/\d[\d,.]*\s*(?:[kMGT]?B|bytes)/i.test(h.children[1].textContent));
          const body=h?.parentElement?.nextElementSibling;
          return !!body&&(body.textContent||'').trim().length>0&&!/^loading(?:\.{3}|…)?$/i.test((body.textContent||'').trim());
        },input.file_name,{timeout:20000});
        const source=await page.evaluate(filename=>{
          const norm=x=>x.replace(/[_\s]+/g,' ').trim().toLowerCase(),stem=norm(filename.replace(/\.[^.]+$/,''));
          const h=[...document.querySelectorAll('[role="dialog"] h3')].find(h=>h.children.length>=2&&norm(h.children[0].textContent)===stem&&/\d[\d,.]*\s*(?:[kMGT]?B|bytes)/i.test(h.children[1].textContent));
          const body=h?.parentElement?.nextElementSibling;
          const collect=n=>{
            if(n.nodeType===Node.TEXT_NODE)return n.nodeValue||'';
            if(n.nodeType!==Node.ELEMENT_NODE||['SCRIPT','STYLE','BUTTON','SVG','INPUT'].includes(n.tagName)||n.getAttribute('aria-hidden')==='true')return '';
            if(n.tagName==='TEXTAREA')return n.value||'';
            const text=[...n.childNodes].map(collect).join('');return /^(?:P|H[1-6]|DIV|LI|TR|PRE|BLOCKQUOTE)$/.test(n.tagName)?'\n'+text+'\n':text;
          };
          const text=body?collect(body).replace(/\n{3,}/g,'\n\n').trim().slice(0,2000000):'';
          return {text,media:!!body?.querySelector('img,canvas,iframe,object')};
        },input.file_name);
        if(!source.text||source.media&&source.text.length<100||source.text.length<500&&/^(?:loading|preview (?:is )?(?:not|un)available|unable to (?:load|preview)|cannot (?:display|preview))/i.test(source.text))return {ok:false,kind:'file_preview_not_readable'};
        return previewPage(input,source.text,page.url().split('?')[0]);
      }
      return {ok:true,files,snapshot:{url:page.url(),title:await page.title(),text:files.map(x=>x.name).join('\n'),controls:[],readiness:{state:'ready'},scope:'Project Context file list only'}};
    }
    // 0.38.5 (Nov 18, "client-strategy isn't in the project list though I can read its chat by link"):
    // this read the sidebar once and kept only nodes that were on screen, and it sliced to 100 BEFORE filtering,
    // so a project behind the sidebar's "See more" disclosure or below its scroll was simply absent — while the
    // catalog was still reported as if it were the whole list. Expand the disclosure, scroll the sidebar, keep
    // every id seen across rounds, and say whether the walk finished.
    const catalog=async(deadlineMs=Date.now()+20000)=>{
      const selector='[data-app-action-sidebar-project-id][data-app-action-sidebar-project-label]';
      await page.locator(selector).first().waitFor({state:'visible',timeout:15000}).catch(()=>{});
      // Revealing more of a list the owner already has is a read; nothing is created, sent or committed.
      for(const name of [/^see more$/i,/^show more$/i,/^more projects$/i]){
        const more=page.getByRole('button',{name}).first();
        try{ if(await more.count()===1&&await more.isVisible())await more.click({timeout:4000}); }catch{}
      }
      const read=()=>page.locator(selector).evaluateAll(nodes=>nodes.map(e=>({
        name:e.getAttribute('data-app-action-sidebar-project-label'),id:e.getAttribute('data-app-action-sidebar-project-id')
      })).filter(x=>x.name&&/^g-p-[a-zA-Z0-9-]{8,100}$/.test(x.id)).slice(0,300));
      const byId=new Map();
      let idle=0;
      for(let i=0;i<20&&Date.now()<deadlineMs&&idle<2;i++){
        let added=0;
        for(const x of await read())if(!byId.has(x.id)){byId.set(x.id,{name:x.name,url:'https://chatgpt.com/g/'+x.id+'/project'});added++;}
        idle=added?0:idle+1;
        await page.evaluate(sel=>{const n=document.querySelector(sel);const box=n&&n.closest('nav,aside,[role="navigation"]');
          const els=[...(box||document).querySelectorAll('*')].filter(e=>e.scrollHeight>e.clientHeight+40&&/(auto|scroll)/.test(getComputedStyle(e).overflowY));
          (els.sort((a,b)=>b.scrollHeight-a.scrollHeight)[0]||null)?.scrollBy(0,1200);},selector).catch(()=>{});
        await page.waitForTimeout(400);
      }
      const out=[...byId.values()];
      out.complete=idle>=2;
      return out;
    };
    if(CHAT_OPS.includes(input.operation)){
      const service=input.operation.startsWith('claude')?'claude':'chatgpt';
      phase(service+'_chats');
      const convo={data:null};
      const onConvo=async r=>{try{
        if(service!=='chatgpt'||r.request().method()!=='GET'||r.status()!==200)return;
        const u=new URL(r.url());if(u.origin!=='https://chatgpt.com'||!CONVO_PATH.test(u.pathname))return;
        const j=await r.json();if(j&&typeof j.mapping==='object'&&j.current_node)convo.data=j;
      }catch{}};
      page.on('response',onConvo);
      if(input.origin!==(service==='claude'?'https://claude.ai':'https://chatgpt.com')||!input.project_scope)throw new Error('Unsupported chat view');
      const listOp=input.operation.endsWith('_chats'),byUrl=new RegExp(CHAT_LINK[service]).test(page.url().split('?')[0]);
      if(listOp||!byUrl){
        if(input.project_name){
          const matches=pick(await (service==='claude'?claudeCatalog():catalog()),input.project_name);
          if(matches.length!==1)return {ok:false,kind:'project_name_unavailable',matches:matches.length,error_stage:stage};
          await page.goto(matches[0].url,{waitUntil:'domcontentloaded',timeout:25000});
        }
        const projectUrl=page.url().split('?')[0],chats=await projectChats(page,service,deadline);
        if(!originOK())return {ok:false,kind:'origin_changed'};
        if(listOp)return {ok:true,chats,project_url:projectUrl,complete:Date.now()<deadline-6000};
        const matches=pick(chats,input.chat_title,'title');
        if(matches.length!==1)return {ok:false,kind:'chat_not_found',matches:matches.length,available:chats.slice(0,40).map(x=>x.title),error_stage:stage};
        await page.goto(matches[0].url,{waitUntil:'domcontentloaded',timeout:25000});
      }else if(service==='chatgpt'){
        // Opened directly at the chat during read navigation, before the listener existed: load it again so ChatGPT
        // fetches the conversation data while we listen.
        await page.reload({waitUntil:'domcontentloaded',timeout:25000});
      }
      phase(service+'_chat_read');
      if(!originOK())return {ok:false,kind:'origin_changed'};
      if(service==='chatgpt'&&!convo.data){
        const until=Date.now()+Math.min(15000,Math.max(1000,deadline-Date.now()-12000));
        while(!convo.data&&Date.now()<until)await page.waitForTimeout(250);
      }
      page.off('response',onConvo);
      const chatUrl=page.url().split('?')[0];
      let turns,attachments=[],meta={},extraction,complete;
      const parsed=convo.data?conversationTurns(convo.data):null;
      if(parsed&&parsed.turns.length){({turns,attachments}=parsed);meta={created:parsed.created,updated:parsed.updated};extraction='conversation_data';complete=true;}
      else{turns=await chatTranscript(page,service,deadline);extraction='rendered_chat';complete=turns.complete!==false;}
      if(!turns.length)return {ok:false,kind:'chat_not_readable',error_stage:stage,dom_probe:await domProbe(page,TURNS[service].all)};
      const title=(input.chat_title||parsed?.title||(await page.title()).replace(/\s*[-|–]\s*(?:Claude|ChatGPT)\s*$/i,'')).trim().slice(0,300)||'Untitled chat';
      // The header names the chat as the site does, so reading by link or by title gives the same text (and sha256).
      const siteTitle=(parsed?.title||(await page.title()).replace(/\s*[-|–]\s*(?:Claude|ChatGPT)\s*$/i,'')).trim().slice(0,300)||title;
      const head=['Chat: '+siteTitle,...(meta.created?['Started: '+meta.created]:[]),...(meta.updated?['Last activity: '+meta.updated]:[]),'Turns: '+turns.length,
        ...(attachments.length?['Files attached in this chat (names only; their contents are not in this transcript): '+attachments.map(a=>a.name+(a.when?' ('+a.when+')':'')).join('; ')]:[]),
        ...(complete?[]:['WARNING: the page was still loading older messages when time ran out; the start of the chat may be missing.'])].join('\n');
      const text=head+'\n\n'+turns.map(t=>'['+t.role+(t.when?' · '+t.when:'')+']\n'+t.text).join('\n\n');
      const note=extraction==='conversation_data'
        ?'The whole conversation as ChatGPT loaded it (current branch, in order, with times). Files attached in the chat are listed by name; their contents are not included.'
        :'Rendered conversation text only. Files attached inside the chat are named in the transcript but not opened.';
      if(input.full){
        if(text.length>2000000)return {ok:false,kind:'chat_too_long',chars:text.length,error_stage:stage};
        return {ok:true,chat:{title,chat_url:chatUrl,text,turns:turns.length,attachments:attachments.slice(0,100),extraction,complete,...meta,note}};
      }
      const r=previewPage({...input,file_name:title},text,chatUrl);
      if(!r.ok)return r;
      const {name,...rest}=r.file;
      return {ok:true,chat:{title,...rest,chat_url:rest.project_url,turns:turns.length,attachments:attachments.slice(0,100),extraction,complete,...meta,note}};
    }
    if(input.operation==='project_catalog'){
      if(input.origin!=='https://chatgpt.com'||!input.project_scope)throw new Error('Unsupported catalog');
      const list=await catalog(Math.min(Date.now()+20000,deadline-6000));
      return {ok:true,catalog:[...list],complete:list.complete===true,
        ...(list.complete===true?{}:{note:'The sidebar list did not settle, so this may not be every project. A project missing here can still be opened by its link.'})};
    }
    // The read-only document viewer ChatGPT opens for a project Source or a Library file (0.34.3: shared by both).
    const readOpenViewer=async(docResponses,onResponse)=>{
        phase('project_preview_wait');
        // Poll the open viewer until its text stops changing. Text may sit beside the header,
        // anywhere in the viewer dialog, in a PDF text layer, or inside an embedded frame.
        const until=Date.now()+Math.min(35000,Math.max(3000,deadline-Date.now()-8000));
        let last=null,source=null,seen={header:false,media:false,frames:0};
        while(Date.now()<until){
          const s=await page.evaluate(()=>{
            const h=document.querySelector('[data-testid="viewer-header"]');
            const dialogs=[...document.querySelectorAll('[role="dialog"],dialog[open]')].filter(e=>e.getClientRects().length);
            const container=h?(h.closest('[role="dialog"],dialog')||h.parentElement):dialogs.at(-1);
            if(!container)return null;
            const collect=n=>{
              if(n.nodeType===Node.TEXT_NODE)return n.nodeValue||'';
              if(n.nodeType!==Node.ELEMENT_NODE||n===h||['SCRIPT','STYLE','BUTTON','SVG','svg','INPUT','IFRAME','NOSCRIPT'].includes(n.tagName)||n.getAttribute('aria-hidden')==='true'&&!n.closest('.textLayer'))return '';
              const t=[...n.childNodes].map(collect).join('');
              return /^(?:P|H[1-6]|DIV|LI|TR|PRE|BLOCKQUOTE|TABLE|BR)$/.test(n.tagName)?'\n'+t+'\n':t;
            };
            // Type-specific panels (e.g. data-testid="docx-preview-panel") can sit outside the header's parent.
            const panels=[...document.querySelectorAll('[data-testid$="preview-panel"],[data-testid*="-preview-content"]')].filter(e=>e.getClientRects().length);
            const sibling=h?.nextElementSibling;
            const candidates=[...panels.map(collect),sibling?collect(sibling):'',collect(container)].map(t=>t.replace(/[ \t]+\n/g,'\n').replace(/\n{3,}/g,'\n\n').trim());
            const text=candidates.reduce((a,b)=>b.length>a.length?b:a,'');
            const scope=[container,...panels];
            return {text:text.slice(0,2000000),header:!!h,media:scope.some(e=>e.querySelector('img,canvas,video,embed,object')),frames:scope.reduce((n,e)=>n+e.querySelectorAll('iframe').length,0),
              zoom:!!document.querySelector('[data-testid$="preview-zoom-trigger"]')};
          });
          if(s){
            seen={...seen,header:seen.header||s.header,media:seen.media||s.media,frames:Math.max(seen.frames,s.frames)};
            let text=s.text;
            if(!text&&s.frames){
              for(const f of page.frames()){if(f===page.mainFrame())continue;
                const t=await f.evaluate(()=>(document.body?.innerText||'').trim()).catch(()=>'');if(t.length>text.length)text=t;}
            }
            if(!text&&s.media&&s.zoom&&!seen.zoomed&&Date.now()>until-25000){
              seen.zoomed=true;await page.locator('[data-testid$="preview-zoom-trigger"]').first().click({timeout:5000}).catch(()=>{});
            }
            const placeholder=/^(?:loading(?:\.{3}|…)?|preview (?:is )?(?:not|un)available|unable to (?:load|preview))\b/i.test(text);
            if(text&&!placeholder&&text===last){source={text};break;}
            last=placeholder?null:text;
          }
          await page.waitForTimeout(1200);
        }
        if(!source&&last)source={text:last};
        if(onResponse)page.off('response',onResponse);
        if(!source){
          const original=await captureOriginal(page,docResponses);
          if(original)return {ok:true,original,file_name:input.file_name,project_url:page.url().split('?')[0]};
        }
        const viewer=source?null:await page.evaluate(()=>{
          const h=document.querySelector('[data-testid="viewer-header"]');
          const panel=document.querySelector('[data-testid$="preview-panel"]');
          const tags={};for(const e of panel?panel.querySelectorAll('*'):[])tags[e.tagName.toLowerCase()]=(tags[e.tagName.toLowerCase()]||0)+1;
          const imgs=[...(panel||document).querySelectorAll('img')].slice(0,5).map(i=>({w:i.naturalWidth,h:i.naturalHeight,src_kind:(i.currentSrc||i.src||'').split(':')[0]}));
          const root=h?.closest('[role="dialog"],aside,section')||h?.parentElement?.parentElement||document.body;
          const buttons=[...root.querySelectorAll('button,a[href]')].map(b=>(b.getAttribute('aria-label')||b.getAttribute('data-testid')||'').slice(0,60)).filter(Boolean).slice(0,25);
          return {panel_found:!!panel,panel_tags:tags,panel_text_chars:(panel?.textContent||'').trim().length,images:imgs,viewer_buttons:buttons};
        }).catch(()=>null);
        if(!source)return {ok:false,kind:'file_preview_not_readable',error_stage:stage,viewer_opened:seen.header,image_only:seen.media&&!seen.frames,frames:seen.frames,zoom_tried:!!seen.zoomed,viewer,
          dom_probe:await domProbe(page,'','[role="dialog"],dialog[open]'),
          note:seen.media?'The preview shows images only (likely a scanned document); text extraction needs OCR.':'No preview text appeared.'};
        return previewPage(input,source.text,page.url().split('?')[0]);
    };
    if(LIBRARY_OPS.includes(input.operation)){
      phase('chatgpt_library');
      if(input.origin!=='https://chatgpt.com'||!input.project_scope)throw new Error('Unsupported Library view');
      if(!/^\/library\/?$/.test(new URL(page.url()).pathname))return {ok:false,kind:'library_unavailable',error_stage:stage,
        note:'chatgpt.com/library did not open (the account may not have Library, or it is called Space on this account).',dom_probe:await domProbe(page)};
      // Let the list finish loading, scrolling the page's own list (read-only) until the count stops growing.
      const rows=()=>page.evaluate(()=>{
        const root=document.querySelector('main,[role="main"]')||document.body,out=[],seen=new Set();
        const file=/^[^\n\/\\]{1,240}\.[A-Za-z0-9]{1,6}$/;
        for(const e of root.querySelectorAll('[role="row"],[role="listitem"],[role="gridcell"],li,a[href],button,[data-testid*="file"],[data-testid*="library"]')){
          if(!e.getClientRects().length)continue;
          const label=(e.getAttribute('aria-label')||'').trim();
          const first=((e.innerText||'').split('\n').map(x=>x.trim()).find(Boolean)||'');
          for(const cand of [first,label.replace(/^(?:open|preview|view)\s+/i,'')]){
            if(cand&&file.test(cand)&&!/^(?:delete|download|remove|rename|share)\b/i.test(cand)&&!seen.has(cand)){seen.add(cand);out.push({name:cand});}
          }
        }
        return out.slice(0,1000);
      });
      // 0.38.5 (Nov 18, "the unfiltered list only shows about 100 of 215 names"): rows() reads only the rows that are
      // on screen (getClientRects), and the Library list is virtualized, so each round's count plateaued as soon as
      // scrolling dropped as many rows as it revealed. `stable` then reached 3 and the walk stopped at one window.
      // Keep every name seen across rounds, and treat "no NEW name for three rounds" as the end of the list.
      const seenNames=new Map();
      const until=Date.now()+Math.min(45000,Math.max(4000,deadline-Date.now()-20000));
      let stable=0;
      while(Date.now()<until&&stable<3&&seenNames.size<2000){
        await page.waitForTimeout(1000);
        let added=0;
        for(const f of await rows())if(!seenNames.has(f.name)){seenNames.set(f.name,f);added++;}
        stable=added?0:stable+1;
        await page.evaluate(()=>{const els=[...document.querySelectorAll('main *,[role="main"] *')].filter(e=>e.scrollHeight>e.clientHeight+40&&/(auto|scroll)/.test(getComputedStyle(e).overflowY));
          (els.sort((a,b)=>b.scrollHeight-a.scrollHeight)[0]||document.scrollingElement).scrollBy(0,2000);}).catch(()=>{});
      }
      const fromData=libraryFiles(libraryData),fromPage=[...seenNames.values()];
      const files=fromData.length?fromData:fromPage;
      const q=typeof input.query==='string'?norm(input.query):'';
      const shown=q?files.filter(f=>norm(f.name).includes(q)):files;
      if(input.operation==='chatgpt_library'){
        page.off('response',onLibraryData);
        if(!files.length)return {ok:false,kind:'library_empty_or_unread',error_stage:stage,dom_probe:await domProbe(page),
          note:'No files were found on the Library page. If the owner sees files there, the page layout changed: report this with the dom_probe.'};
        return {ok:true,library:{files:shown.slice(0,300),total_seen:files.length,matching:shown.length,source:fromData.length?'site_data':'page_rows',
          ...(shown.length>300?{listed:300,note:'The list was cut at 300 names; '+shown.length+' were found. Search by name for one that is not shown.'}:{}),
          complete:stable>=3,url:'https://chatgpt.com/library'}};
      }
      phase('chatgpt_library_file');
      const docResponsesById=[];
      const onById=r=>{try{const type=(r.headers()['content-type']||'').toLowerCase();if(ORIGINAL_TYPE.test(type)||ORIGINAL_EXT.test(r.url()))docResponsesById.push(r);}catch{}};
      // 0.38.5 (Nov 18): the owner pasted https://chatgpt.com/library?file_id=libfile_… and the reader refused it,
      // because it could only read by exact name. The broker navigated us straight to that URL, which opens the
      // file's own viewer, so there is no list to search and no ambiguity between "… (2)" and "… (4)".
      if(typeof input.file_id==='string'&&input.file_id){
        if(!/^libfile_[A-Za-z0-9]{8,64}$/.test(input.file_id))throw new Error('Invalid Library file id');
        page.off('response',onLibraryData);
        page.on('response',onById);
        const opened=await page.waitForFunction(()=>{
          const h=document.querySelector('[data-testid="viewer-header"]');
          const d=[...document.querySelectorAll('[role="dialog"],dialog[open]')].filter(e=>e.getClientRects().length);
          return !!h||d.length>0;
        },{},{timeout:Math.min(20000,Math.max(2000,deadline-Date.now()-20000))}).then(()=>true).catch(()=>false);
        if(!opened){
          page.off('response',onById);
          return {ok:false,kind:'library_file_id_not_opened',error_stage:stage,file_id:input.file_id,dom_probe:await domProbe(page),
            note:'The Library page opened but no viewer appeared for that file id. The link may belong to another account, or the file may have been removed. Listing the Library by name still works.'};
        }
        const r=await readOpenViewer(docResponsesById,onById);
        if(r&&r.ok&&r.file){r.file.project_url='https://chatgpt.com/library';r.file.library=true;r.file.file_id=input.file_id;}
        if(r&&r.ok&&r.original)r.project_url='https://chatgpt.com/library';
        return r;
      }
      if(typeof input.file_name!=='string'||!input.file_name.trim()||input.file_name.length>250||/[\x00-\x1f\x7f]/.test(input.file_name))throw new Error('Invalid Library filename');
      const named=pick(files,input.file_name);
      if(!named.length)return {ok:false,kind:'file_not_found',error_stage:stage,available:files.slice(0,40).map(f=>f.name)};
      page.off('response',onLibraryData);
      const docResponses=[];
      const onResponse=r=>{try{const type=(r.headers()['content-type']||'').toLowerCase();if(ORIGINAL_TYPE.test(type)||ORIGINAL_EXT.test(r.url()))docResponses.push(r);}catch{}};
      page.on('response',onResponse);
      // The file's own row: its visible name (never a Delete/Download/menu control). The newest of same-named files is first.
      const main=page.locator('main,[role="main"]').first();
      const target=named[0].name;
      let opener=main.getByRole('button',{name:target,exact:true});
      if(!await opener.count())opener=main.getByRole('link',{name:target,exact:true});
      if(!await opener.count())opener=main.getByText(target,{exact:true});
      opener=opener.first();
      if(!await opener.count())return {ok:false,kind:'file_not_found',error_stage:stage,note:'The name is in the Library data but no row for it is on the page.',available:files.slice(0,40).map(f=>f.name)};
      const label=await opener.evaluate(e=>((e.closest('button,a,[role="button"]')||e).getAttribute('aria-label')||'').toLowerCase()).catch(()=>'');
      if(/\b(?:delete|remove|download|rename|share|more options)\b/.test(label))throw new Error('Library row control is not a preview');
      try{await opener.click({timeout:6000});}
      catch{try{await opener.focus({timeout:3000});await opener.press('Enter',{timeout:3000});}catch{await opener.dispatchEvent('click');}}
      if(!originOK())return {ok:false,kind:'origin_changed'};
      const r=await readOpenViewer(docResponses,onResponse);
      if(r&&r.ok&&r.file){r.file.project_url='https://chatgpt.com/library';r.file.library=true;if(named.length>1)r.file.note=(r.file.note||'')+' '+named.length+' Library files share this name; this is the newest one listed.';}
      if(r&&r.ok&&r.original)r.project_url='https://chatgpt.com/library';
      return r;
    }
    if(['project_sources','project_file'].includes(input.operation)){
      phase('project_sources_view');
      if(input.origin!=='https://chatgpt.com'||!input.project_scope)throw new Error('Unsupported source view');
      if(input.project_name){
        const matches=pick(await catalog(),input.project_name);
        if(matches.length!==1)return {ok:false,kind:'project_name_unavailable',matches:matches.length,error_stage:stage};
        await page.goto(matches[0].url,{waitUntil:'domcontentloaded',timeout:25000});
      }
      const tab=page.locator('main,[role="main"]').getByRole('tab',{name:SOURCES_TAB}).first();
      if(await tab.getAttribute('aria-selected')!=='true')await tab.click({timeout:15000});
      const panel=page.getByRole('tabpanel',{name:SOURCES_TAB}).first();
      await panel.waitFor({state:'visible',timeout:15000});
      // 0.38.5 (Nov 18, "the project Sources pages are all empty"): the tabpanel turns visible before its rows
      // load, so the snapshot taken straight afterwards saw an empty pane and the project was reported as having
      // no sources. Wait for a row, or for the panel's own empty state, before reading it.
      await page.waitForFunction(()=>{
        const p=[...document.querySelectorAll('[role="tabpanel"]')].filter(e=>e.getClientRects().length).pop();
        if(!p)return false;
        if([...p.querySelectorAll('button,[role="button"],[role="row"],[role="listitem"],li')]
          .some(e=>/^preview\s+\S/i.test((e.getAttribute('aria-label')||e.innerText||'').trim())))return true;
        return /no files|no sources|add files|drag and drop|nothing here/i.test(p.innerText||'');
      },null,{timeout:Math.min(12000,Math.max(1500,deadline-Date.now()-8000))}).catch(()=>{});
      if(!originOK())return {ok:false,kind:'origin_changed'};
      if(input.operation==='project_file'){
        phase('project_preview');
        if(typeof input.file_name!=='string'||!input.file_name.trim()||input.file_name.length>250||/[\x00-\x1f\x7f]/.test(input.file_name))throw new Error('Invalid project filename');
        // A hover card or overlay can intercept pointer clicks on some rows (observed on a
        // .docx row). Fall back to keyboard activation, then a DOM click on the same button.
        // Read-only capture of the original document the viewer itself loads (PDF/DOCX), so
        // canvas-rendered or scanned previews can be extracted server-side. No download click.
        const docResponses=[];
        const onResponse=r=>{try{
          const type=(r.headers()['content-type']||'').toLowerCase(),url=r.url();
          if(ORIGINAL_TYPE.test(type)||ORIGINAL_EXT.test(url))docResponses.push(r);
        }catch{}};
        page.on('response',onResponse);
        const previewButton=panel.getByRole('button',{name:'Preview '+input.file_name,exact:true});
        if(await previewButton.count()!==1)return {ok:false,kind:'file_not_found',matches:await previewButton.count(),error_stage:stage};
        try{await previewButton.click({timeout:6000});}
        catch{try{await previewButton.focus({timeout:3000});await previewButton.press('Enter',{timeout:3000});}
          catch{await previewButton.dispatchEvent('click');}}
        return readOpenViewer(docResponses,onResponse);
      }
    }
    if(input.operation==='grid'){
      // 0.44.0: one range into the page's hour grid (GRID.fillHours), or a plain read of it. Nothing here presses Save. A confirm
      // box the page raises is dismissed by the browser's default (no listener), which keeps what is entered.
      phase('grid');
      await settle(page,1500);
      if(input.grid_action==='fill'){
        // The tripwire (design, Nov 27): entering hours must not send anything to the site. A request that writes to the site
        // while the range is entered (POST, PUT, PATCH or DELETE from the page or its scripts) means the site saves as you go:
        // the answer says so and the server stops the task. Beacons and other websites' requests are not counted.
        const wrote=[];
        const onRequest=req=>{try{const m=req.method();if(!/^(POST|PUT|PATCH|DELETE)$/.test(m)||!['document','xhr','fetch','other'].includes(req.resourceType()))return;
          const u=req.url();if(inScope(input,u))wrote.push(m+' '+new URL(u).pathname.slice(0,80));}catch{}};
        page.on('request',onRequest);
        let r;
        try{r=await GRID.fillHours(page,{date:String(input.date||''),from:input.from,to:input.to,type:String(input.work_type||'')});await page.waitForTimeout(500);}
        finally{page.off('request',onRequest);}
        const {grid,...rest}=r;
        if(wrote.length)return {ok:false,kind:'grid_wrote',result:{...rest,status:'failed',reason:'site_saved_during_entry',wrote:[...new Set(wrote)].slice(0,5),...(grid?{grid:gridView(grid)}:{})},url:page.url()};
        return {ok:r.status==='ok',...(r.status==='ok'?{}:{kind:'grid_'+r.status}),result:{...rest,...(grid?{grid:gridView(grid)}:{})},url:page.url()};
      }
      return {ok:true,result:{grids:(await GRID.readGrids(page)).map(gridView)},url:page.url()};
    }
    if(input.operation==='page_tool'){
      phase('page_tool');
      // 0.40.0: the built-in Outlook reader answers under the same operation (the home worker already passes it through).
      if(/^outlook_/.test(String(input.tool||''))){
        try{return await outlookTool(page,String(input.tool),input.tool_args||{},deadline);}
        catch(error){return {ok:false,kind:'page_tool_failed',error:String(error?.message||error).split('\n')[0].replace(/https?:\/\/\S+/g,'[url]').slice(0,200)};}
      }
      await settle(page,1500);
      const r=await callPageTool(page,String(input.tool||''),input.tool_args||{});
      return r.ok?{ok:true,result:r.result,url:page.url()}:{ok:false,kind:'page_tool_failed',error:r.error};
    }
    if(input.operation==='frame'){
      // 0.28.0 (B11): one Live frame while someone watches. Hidden sites (banks, payment, health portals) send a placeholder;
      // every other page is captured with password, card and one-time-code fields masked. Nothing is written to disk here.
      const r=input.view_rules||{},u=new URL(page.url()),host=u.hostname.toLowerCase().replace(/^www\./,'');
      const title=String(await page.title().catch(()=>'')).slice(0,120);
      const hidden=(r.hide_domains||[]).some(d=>host===d||host.endsWith('.'+d))||(r.hide_hints||[]).some(h=>host.includes(h));
      if(hidden&&!input.reveal)return {ok:true,placeholder:{domain:host,title,reason:'hidden from Live (bank, payment or health portal)'},url_host:host,view:'hide'};
      const masked=!input.reveal;
      const mask=masked?(r.mask_selectors||[]).map(sel=>page.locator(sel)):[];
      const signin=r.signin_path?new RegExp(r.signin_path,'i').test(u.pathname):false;
      const shot=await page.screenshot({type:'jpeg',quality:50,scale:'css',fullPage:false,timeout:5000,mask,maskColor:'#888'});
      return {ok:true,image_b64:shot.toString('base64'),url_host:host,view:hidden?'hide':signin?'mask':'show'};
    }
    if(input.operation==='screenshot'){
      // 0.45.1 (Nov 30, live on the PC: "the screenshot couldn't be taken or delivered" three times on FirstUp after an Okta
      // sign-in, while the first picture of the Okta page arrived). The owner must ALWAYS get a picture of his browser.
      //  - Three ways to take it, each tried only when the one before fails: Playwright's own (waits for the page's fonts: a
      //    font that never finishes loading stalls it), Chrome's own capture (no waiting; the password, code and card boxes are
      //    painted over in every frame first, and put back after), and the same after bringing the tab to the front (a tab
      //    behind another is not drawn), with the owner's front tab put back.
      //  - When another tab of this browser is in front (a site opened it: Okta opens its apps in a new tab), that tab is
      //    pictured too, so the owner sees what is on his screen and what PROCURATOR is working in.
      //  - A failure says why, per tab, instead of nothing.
      phase('screenshot');
      const full=input.full===true,budget=()=>deadline-Date.now()-2000;
      const stepMs=Math.max(3000,Math.min(Number(input.shot_ms)||12000,15000));
      const SHOT_MASK='input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"],input[name*="otp" i],input[name*="passcode" i],input[name*="cvv" i],input[name*="cvc" i],input[name*="card" i][name*="number" i],input[value="[manual entry only]"]';
      const visible=p=>p.evaluate(()=>document.visibilityState).catch(()=>'unknown');
      const paintOver=async p=>{   // every frame; refused as a whole if a frame cannot be reached (nothing is captured then)
        const undo=[];
        for(const f of p.frames()){
          const n=await f.evaluate(sel=>{let k=0;for(const e of document.querySelectorAll(sel)){e.dataset.procShotStyle=e.getAttribute('style')||'';
            for(const [a,v] of [['background','#888'],['color','#888'],['-webkit-text-fill-color','#888'],['text-shadow','none'],['caret-color','transparent']])e.style.setProperty(a,v,'important');k++;}return k;},SHOT_MASK).catch(()=>null);
          if(n===null&&!f.isDetached()&&f.url()&&f.url()!=='about:blank'){
            // a frame that cannot be reached is covered whole: a grey box over it in the page that holds it
            const el=await f.frameElement().catch(()=>null);const parent=f.parentFrame();
            const ok=el&&parent?await el.evaluate(fe=>{const r=fe.getBoundingClientRect();if(!r.width||!r.height)return true;const d=document.createElement('div');d.setAttribute('data-proc-shot-cover','1');
              d.style.cssText='position:fixed;left:'+r.left+'px;top:'+r.top+'px;width:'+r.width+'px;height:'+r.height+'px;background:#888;z-index:2147483647;pointer-events:none';document.documentElement.appendChild(d);return true;}).catch(()=>false):false;
            if(!ok)throw new Error('a frame of the page could not be reached or covered');
            undo.push(parent);
          }
          if(n)undo.push(f);
        }
        // let every frame draw the grey before anything is captured
        for(const f of p.frames())await Promise.race([f.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))).catch(()=>{}),sleep(300)]);
        return async()=>{for(const f of new Set(undo))await f.evaluate(()=>{for(const e of document.querySelectorAll('[data-proc-shot-style]')){const v=e.dataset.procShotStyle;if(v)e.setAttribute('style',v);else e.removeAttribute('style');delete e.dataset.procShotStyle;}
          for(const c of document.querySelectorAll('[data-proc-shot-cover]'))c.remove();}).catch(()=>{});};
      };
      const direct=async p=>{
        const cdp=await p.context().newCDPSession(p);
        try{
          let params={format:'jpeg',quality:60};
          if(full){const d=await p.evaluate(()=>({w:document.documentElement.clientWidth||innerWidth,h:Math.max(document.documentElement.scrollHeight,document.body?document.body.scrollHeight:0)})).catch(()=>null);
            if(d)params={...params,captureBeyondViewport:true,clip:{x:0,y:0,width:d.w,height:Math.min(d.h,6000),scale:1}};}
          const r=await within(cdp.send('Page.captureScreenshot',params),Math.min(stepMs,Math.max(1000,budget())));
          if(r==='timeout'||!r||!r.data)throw new Error('Chrome did not draw the page in time');
          return r.data;
        }finally{await cdp.detach().catch(()=>{});}
      };
      const take=async(p,why)=>{
        const errors=[];
        await settle(p,1500).catch(()=>{});
        // the boxes are painted over in EVERY frame before any capture: Playwright's mask reaches the main page only
        let restore=null;
        try{restore=await paintOver(p);}catch(e){errors.push(String(e.message).slice(0,160));return {errors};}
        try{
        if(budget()>3000){
          try{
            let clip;
            if(full){try{const d=await p.evaluate(()=>({w:document.documentElement.clientWidth||innerWidth,h:Math.max(document.documentElement.scrollHeight,document.body?document.body.scrollHeight:0)}));clip={x:0,y:0,width:d.w,height:Math.min(d.h,6000)};}catch{}}
            const shot=await p.screenshot({type:'jpeg',quality:60,fullPage:full,...(clip?{clip}:{}),mask:[p.locator(SHOT_MASK)],maskColor:'#888',timeout:Math.min(stepMs,Math.max(1000,budget()))});
            return {b64:shot.toString('base64'),method:'standard'};
          }catch(e){errors.push('standard: '+String(e&&e.message||e).split('\n')[0].slice(0,160));}
        }
          if(budget()>2000){try{return {b64:await direct(p),method:'direct'};}catch(e){errors.push('direct: '+String(e.message).slice(0,160));}}
          if(budget()>2000){
            const pages=p.context().pages().filter(x=>!x.isClosed()&&x!==p);let front=null;
            for(const x of pages)if(await visible(x)==='visible'){front=x;break;}
            try{await p.bringToFront();await p.waitForTimeout(300);return {b64:await direct(p),method:'brought_to_front'};}
            catch(e){errors.push('front: '+String(e.message).slice(0,160));}
            finally{if(front)await front.bringToFront().catch(()=>{});}
          }
        }finally{await restore();}
        return {errors};
      };
      const shots=[],failed=[];
      const main=await take(page,'working');
      if(main.b64)shots.push({image_b64:main.b64,method:main.method,url:page.url(),title:(await page.title().catch(()=>'')).slice(0,200),tab:'working'});
      else failed.push({tab:'working',url:page.url().slice(0,300),errors:main.errors});
      // what the owner has in front of him, when it is another tab of this browser
      if((await visible(page))!=='visible'&&budget()>4000){
        for(const x of context.pages().filter(q=>!q.isClosed()&&q!==page)){
          if(await visible(x)!=='visible')continue;
          const got=await take(x,'front');
          if(got.b64)shots.push({image_b64:got.b64,method:got.method,url:x.url(),title:(await x.title().catch(()=>'')).slice(0,200),tab:'front'});
          else failed.push({tab:'front',url:x.url().slice(0,300),errors:got.errors});
          break;
        }
      }
      if(!shots.length)return {ok:false,kind:RUN.busy?'page_busy':'screenshot_failed',failed,tabs:context.pages().filter(q=>!q.isClosed()).length,...(RUN.busy?{busy_ms:RUN.busy}:{})};   // 0.45.10 (F25)
      const first=shots[0];
      return {ok:true,image_b64:first.image_b64,url:first.url,title:first.title,method:first.method,tab:first.tab,also:shots.slice(1),failed,tabs:context.pages().filter(q=>!q.isClosed()).length};
    }
    let scrolled=null;
    if(input.operation==='snapshot'&&typeof input.scroll==='string'&&['down','up','top','bottom','all'].includes(input.scroll)){
      // 0.36.0: read-only. Sign-in and verification pages are left as they are.
      phase('scroll');const first=await snapshot(page),ready=readiness(first,solve.active).state;
      // 0.41.0: an open document is already whole; the page behind it is not scrolled.
      if(!RUN.doc&&!['verification_in_progress','verification_required','loading'].includes(ready)){
        // 0.37.0: panel=p3 or ref=e14 scrolls that list instead of the page.
        let target=null,panel=null;
        if(extras&&(input.panel||input.ref)){
          try{target=await panelTarget(page,first,input);}
          catch(e){if(e instanceof PanelError)return {ok:false,kind:e.kind};throw e;}
          panel=target?await target.evaluate(PANEL_INFO).catch(()=>null):{id:null,note:'That control is not inside a scrolling panel, so the page itself was scrolled.'};
        }
        scrolled=await scrollPage(page,input.scroll,Math.min(25000,deadline-Date.now()-15000),target,{innerList:extras});
        if(panel)scrolled.panel=panel;
      }
      if(!originOK())return {ok:false,kind:'origin_changed'};
    }
    // 0.37.0: match=N brings the N-th place the phrase appears into view before the page is read.
    let shown=null;
    if(findText&&Number.isInteger(input.match)&&input.match>=1&&input.match<=2000){
      phase('scroll');shown=await page.evaluate(SHOW_MATCH,{src:findSource(findText),n:input.match}).catch(()=>({shown:false}));
      if(shown.shown)await quiet(page,Date.now()-100,{wait:250,limit:2000});
    }
    // 0.48.0 (S3): a plain read waits for requests of the page's own that are still out (this driver sees those that started
    // since it attached), up to 4 s; a read with nothing out costs nothing more.
    if(input.operation==='snapshot'&&!scrolled&&!shown){const t=TRACK.get(page);
      if(t&&[...t.inflight.values()].some(x=>x.doc||Date.now()-x.at<LONG_POLL_MS)){phase('wait_page');RUN.pending=await pageWait(page,Date.now()-2000,Math.max(500,Math.min(4000,deadline-Date.now()-15000)),150);}}
    phase('snapshot_before');
    // 0.50.0: a notice that came up after the page was reviewed would lie over the button; not when the step itself is about cookies.
    if(input.operation==='act'&&input.cookies!=='off'&&Array.isArray(input.steps)&&!input.steps.some(x=>COOKIE_STEP.test(String(x?.control?.label||''))))await closeCookies(page,cookieTime());
    let before=input.operation==='act'?await snapshot(page):await read();
    if(extras&&(input.operation==='snapshot'||input.operation==='init'))before.driver=DRIVER_VERSION;
    if(RUN.pending&&Number(input.proto)>=PROTO_PENDING&&(input.operation==='snapshot'||input.operation==='init'))before.pending={...RUN.pending,note:PENDING_NOTE};
    let wholeText=null;
    if(scrolled){
      const {full_text,...rest}=scrolled;before.scrolled=rest;
      if(typeof full_text==='string'){
        // The whole page's text, 24,000 characters a call; text_offset continues.
        wholeText=full_text;
        const at=Math.max(0,Math.min(Number.isInteger(input.text_offset)?input.text_offset:0,full_text.length)),lim=Math.max(24000,RUN.textLimit);
        before.text=full_text.slice(at,at+lim);
        before.text_more={total:full_text.length,offset:at,next_offset:at+lim<full_text.length?at+lim:null};
      }else before.visible_text=await page.evaluate(VISIBLE_TEXT).catch(()=>'');
    }
    if(findText){
      // Search what the read just went through: the whole page when scroll=all, otherwise what is loaded now.
      const corpus=wholeText!==null?wholeText:(RUN.fullText!==null?RUN.fullText:before.text||'');
      const first=Number.isInteger(input.match)&&input.match>20?input.match-5:1;
      const found=findInText(corpus,findText,{first});
      // With a dialog in front the search covers the page behind it too; those places are not text_offset positions.
      const behindDialog=wholeText===null&&RUN.fullBehind;if(behindDialog)for(const m of found.matches)delete m.offset;
      const frames=wholeText===null?(RUN.frameTexts||[]).map(f=>({origin:f.origin,...findInText(f.text,findText,{max:5})})).filter(f=>f.total):[];
      before.text_find={query:findText,total:found.total,matches:found.matches,searched:wholeText!==null?(scrolled.panel&&scrolled.panel.id?'panel':'whole_page'):'loaded_now',searched_chars:corpus.length,...(behindDialog?{behind_dialog:true}:{}),
        ...(frames.length?{in_frames:frames.map(f=>({origin:f.origin,total:f.total,matches:f.matches.map(({n,context})=>({n,context}))}))}:{}),
        ...(shown?{shown:shown.shown?{match:input.match,in_view:!!shown.in_view}:{match:input.match,in_view:false,note:'That match is not loaded on the page right now.'}}:{}),
        ...(!found.total&&!frames.length&&wholeText===null?{note:'Not in what is loaded now. Results that load as the page scrolls were not searched: repeat with scroll=all.'}:{})};
      if(shown&&shown.shown&&typeof before.visible_text!=='string')before.visible_text=await page.evaluate(VISIBLE_TEXT).catch(()=>'');
    }
    const boxes40=extras&&Number(input.proto)>=PROTO_BOX;
    if(boxes40&&(input.operation==='snapshot'||input.operation==='init'))Object.assign(before,await lookForBox(page));
    if(input.operation!=='act')return {ok:true,snapshot:before};
    if(input.operation==='act') {
      // 0.20.7 (Nov 7 browser batteries): routine steps (typing, choosing, navigate/neutral clicks, navigation) were rejected as
      // "stale" on OpenTable, Walmart, Booking.com, USPS and Costco because the whole-page digest (text, scroll, every control)
      // changed between the broker's read and the act. The broker now says how strict to be: expected_mode 'none' (navigate
      // only: nothing on this page is pressed), 'page' (same website path; each control is still matched live below), or
      // 'full' (final/commit/protected steps and owner-approved reviews keep the exact-page check).
      const mode=input.expected_mode||'full';
      if(mode==='full'){if(digest(before)!==input.expected)return {ok:false,kind:'stale'};}
      else if(mode==='page'){if(pageKey(before.url)!==input.expected_page)return {ok:false,kind:'stale',moved_to:String(before.url||'').slice(0,600)};}
      // 0.41.0: the step is for the page: its document tabs are closed first (the page under them is the one that was read).
      await closeDocTabs(page);
      var tabsBefore=context.pages().length,downloads=[],dlFiles=[];
      // 0.57.3 (B9): the download itself is kept, so its file can be read after the step (readDownloads).
      const onDownload=d=>{try{downloads.push(String(d.suggestedFilename()||'').slice(0,120));dlFiles.push(d);}catch{}};
      page.on('download',onDownload);context.on('page',p=>{try{p.on('download',onDownload);}catch{}});
      phase('action');var fills=[],ticks=[],tickMissed=false,stepsDone=0,lastEffect=Date.now(),clicked=false;trackPage(page);
      // 0.53.0: every mark of this action is checked against its picture before the first thing is done. A place that changed: nothing is
      // pressed or typed, and the server says so.
      const MK=st=>[st.at,st.to&&st.to.at].filter(Boolean),marks=input.steps.flatMap(MK);var gesture={},chooserOpened=0;
      let first=null;const points=new Map();
      if(marks.length){
        if(input.steps.length>8||marks.length>16)throw new Error('Unsupported action');
        first=await HANDS.checkMarks(page,input.shot,marks);
        if(!first.ok)return {ok:false,kind:'not_dispatched',reason:first.why==='page_changed'?'place_changed':first.why,error_stage:'action',error_type:'place_changed',...(first.mark!==undefined?{mark:first.mark}:{})};
        first={...first,sig:first.now.sig};marks.forEach((m,i)=>points.set(m,first.points[i]));
      }
      // The place of a mark, just before it is used. What Chrome has there must be what the server was told when the step was prepared
      // (its rules were applied to that), and after an earlier step of the same action the place is looked at once more.
      const placeOf=async(m,used)=>{
        const p=points.get(m),w=m.what||{};
        if(!p||p.what.kind!==w.kind||p.what.tag!==(w.tag||'')||normText(p.what.label)!==normText(w.label)||(p.what.type||'')!==(w.type||''))throw new Error('Control changed');
        if(used&&!await HANDS.stillThere(page,p,m,first))throw new Error('Control changed');
        return p;
      };
      const SECRET=/^(?:one-time-code|current-password|new-password|cc-)/;
      // where a gesture on a LISTED control lands: brought into view, uncovered, its middle (a scripted element: its own words)
      const spotOf=async ctl=>{
        const current=await snapshotSafe(page),live=await liveControl(page,current,ctl,'click',mode);if(!live)throw new Error('Control changed');
        if(live.type==='password'||live.type==='file'||live.disabled)throw new Error('Manual input required');
        const h=await handleFor(page,live);await h.scrollIntoViewIfNeeded({timeout:6000}).catch(()=>{});
        const own=live.scripted?await h.evaluate(SAFE_POINT):null;if(live.scripted&&!own)throw new Error('Scripted control is covered: another element intercepts pointer events at every point of it');
        if(!live.scripted)await h.hover({trial:true,timeout:6000});
        const b=await h.boundingBox();if(!b)throw new Error('Element is not visible');
        return {live,h,p:own?{x:b.x+own.x,y:b.y+own.y}:{x:b.x+b.width/2,y:b.y+b.height/2}};
      };
      const target=async t=>t.at?{p:await placeOf(t.at,effects>0)}:await spotOf(t.control);
      // a button that opens the computer's own file window: the window is caught, so it never stands on the owner's screen (S4)
      const onChooser=()=>{chooserOpened++;};page.on('filechooser',onChooser);
      // 0.51.5 (Nov 23, FirstUp "Pay Stubs/W-2"): a link that opens in a NEW TAB was invisible (only the first tab is read), and a
      // link that took this tab to another website ended as "Origin changed after action" with no address. Both now come back as
      // left_site with the address the link reached (a new tab is read for its address, then closed; nothing is done in it).
      const opened=[];const onNewTab=p=>opened.push(p);context.on('page',onNewTab);let kept=null;
      const mayOpenTab=async c=>{
        if(!c)return false;const href=String(c.href||''),label=String(c.label||'')+' '+String(c.name||'');
        if(/\b(?:launch|open)\b|new (?:tab|window)/i.test(label))return true;
        return !!(href&&(SSO_HOP.test(href)||(/^https?:/.test(href)&&!siteScope(input,href))));
      };
      const leftSite=async(step)=>{
        // quiet() after the click already waited for the page to settle, by which time a new tab has announced itself.
        // 0.45.2 (Nov 30 night, Okta's My Apps on the PC, three times): not always. Okta's dashboard asks its server first and opens
        // the app's tab a second or more AFTER the page went quiet, so no tab was seen, the click was "completed" and the session stayed
        // on the dashboard. A click that looks like it opens an app or a tab (a launch link, a sign-in hop, a link to another website,
        // "launch" or "open" in its name) is watched up to 6 s more for a new tab; the watch ends at once when this tab itself moves.
        if(!opened.length&&step&&step.kind==='click'&&await mayOpenTab(step.control)){
          const from=page.url();for(let i=0;i<30&&!opened.length&&page.url()===from;i++)await page.waitForTimeout(200);
        }
        while(opened.length){
          const tab=opened.shift();
          await tab.waitForLoadState('domcontentloaded',{timeout:12000}).catch(()=>{});
          // 0.48.0 (web 0.59.0, speed S5; batch S s6 on every machine: 1.6 s of 400 ms address checks on every same-site tab, even
          // one that had loaded at once). A tab on this same website is closed and its address loaded in the task's tab, which
          // then waits for that page's own data (quiet, S3); here only its address has to have settled: the same three times,
          // 100 ms apart. A tab on another website, a blank tab or a sign-in hop keeps the 400 ms rule (its address is what the
          // step returns, or what the session may move to). Both stop after 8 s, as before.
          const near=u=>/^https?:/.test(u)&&siteScope(input,u)&&!SSO_HOP.test(u);
          let last='',stable=0;
          for(const until=Date.now()+8000;stable<3&&Date.now()<until;){
            const u=tab.url();if(u===last&&u!=='about:blank')stable++;else{stable=0;last=u;}
            if(stable<3)await tab.waitForTimeout(near(u)?100:400);
          }
          let where=tab.url();
          // 0.45.1 (Nov 30, Okta to FirstUp on the PC): a single sign-on launch opens its tab on the sign-in site's own address
          // (an Okta app launcher page, …/sso/saml, …/authorize) and only then moves to the app's website, often after a few
          // seconds of posting forms. Such a tab is watched up to 20 s more for that move; before, it was taken as a page of this
          // site, closed, and its address loaded in the task's tab, so the app never appeared where the task could follow it.
          if(input.adopt_tabs===true&&/^https?:/.test(where)&&siteScope(input,where)&&SSO_HOP.test(where)){
            for(let i=0;i<40&&siteScope(input,tab.url());i++)await tab.waitForTimeout(500);
            await tab.waitForLoadState('domcontentloaded',{timeout:8000}).catch(()=>{});
            where=tab.url();
          }
          // 0.41.0: a PDF of this site in a new tab (also from memory, as a blob: address) stays open as the page's document
          // tab; the read after this step returns its text. Before, it was closed and its address loaded in the task's tab
          // (Chrome's viewer: no text), or dropped when the address was a blob.
          if(await isPdfTab(tab)&&siteScope(input,where.replace(/^blob:/,'')))continue;
          // 0.43.0: a tab this step's click opened on ANOTHER website is kept open when the server asks (adopt_tabs), and named,
          // so the session can move to it with whatever sign-in the site passed along (a one-time ticket in the address, or
          // state tied to the opening tab: MyChart Central's link to an organisation, FirstUp's Pay Stubs). Before: read for its
          // address and closed, which threw that sign-in away. Nothing is read or done in it here. More tabs from the same click
          // are closed.
          if(/^https?:/.test(where)&&!siteScope(input,where)&&adTab(input,step,where)){
            await tab.close().catch(()=>{});adsClosed.push(hostOfUrl(where));progress({event:'tab_closed',why:'advertisement'});continue;
          }
          if(input.adopt_tabs===true&&/^https?:/.test(where)&&!siteScope(input,where)){
            // 0.45.6: at most TAB_MAX tabs: a 5th is closed and its address returned (tab_limit), so nothing is lost.
            if(context.pages().filter(x=>!x.isClosed()).length>TAB_MAX){await tab.close().catch(()=>{});RUN.tabLimit=true;while(opened.length)await opened.shift().close().catch(()=>{});return where;}
            const id=(await tabInfo(tab)).targetId;
            if(id){while(opened.length)await opened.shift().close().catch(()=>{});kept={tab:String(id)};return where;}
          }
          await tab.close().catch(()=>{});
          if(/^https?:/.test(where)){
            if(siteScope(input,where)){effect();await page.goto(where,{waitUntil:'domcontentloaded',timeout:25000});continue;}
            return where;
          }
        }
        const u=page.url();return originOK()||!/^https?:/.test(u)?null:u;   // an error page is not an address to open
      };
      for(const step of input.steps) {
        // 0.45.8 (release 4.4): entries and the button that sends them can be one approved action. The send is pressed only if every
        // entry before it was confirmed on the page; otherwise nothing is sent and the server is told which entries did not take.
        if((step.kind==='click'||step.kind==='key')&&fills.some(f=>f.ok!==true)){var sendHeld=true;throw new Error('Entries not confirmed; the send was not pressed');}
        if(step.kind!=='fill'&&step.kind!=='select')var sendStarted=true;   // 0.45.9 (R3-B): from here on a failure may follow a press   // 0.45.9 (R3-A): anything but a confirmed entry holds the send
        if(step.kind==='navigate') {
          if(!inScope(input,step.url))throw new Error('Origin mismatch');
          effect();await page.goto(step.url,{waitUntil:'domcontentloaded',timeout:25000});
        } else if(step.kind==='hover') {
          const t=await target(step);effect();await HANDS.hover(page,t.p);await page.waitForTimeout(250);gesture={hovered:true};
        } else if(step.kind==='drag') {
          const a=await target(step),b=await target(step.to);effect();await HANDS.drag(page,a.p,b.p);gesture={dragged:true};
        } else if(step.kind==='slide') {
          gesture={slide:await slideTo(page,await spotOf(step.control),Number(step.value),effect)};
          if(!gesture.slide.ok)throw new Error('Slider did not take the value');
        } else if(step.kind==='click'&&step.by_key) {
          // 0.53.0: Enter or Space on a row or button that is not a text box: the key goes to that control, once
          if(step.by_key!=='Enter'&&step.by_key!=='Space')throw new Error('Unsupported key');
          const current=await snapshotSafe(page),live=await liveControl(page,current,step.control,'click',mode);if(!live)throw new Error('Control changed');
          if(live.type==='password'||live.type==='file'||live.disabled)throw new Error('Manual input required');
          const loc=await locatorFor(page,live);effect();await loc.press(step.by_key,{timeout:8000});
        } else if(step.kind==='click'&&(step.at||step.press)) {
          // 0.53.0: a press at a mark, or a gesture on a listed control. One press, never repeated by itself.
          const t=await target(step);
          if(step.at&&(t.p.what.kind==='password'||SECRET.test(t.p.what.autocomplete||'')))throw new Error('Manual input required');
          if(t.p.what?.disabled)throw new Error('Manual input required');
          effect();const r=await HANDS.press(page,t.p,{how:step.press||'',ms:step.ms});if(r.menu)gesture={menu:r.menu};
        } else if(step.kind==='fill'&&step.at) {
          // 0.53.0: typing at a mark: a click there, then real keys. Where Chrome has a box, the box is read back; where the page draws its
          // own, the picture at the mark has to change, or the entry is reported as not seen. The text itself is never returned.
          const p=await placeOf(step.at,effects>0),w=p.what,text=String(step.value);
          if(w.kind==='password'||SECRET.test(w.autocomplete||'')||w.disabled||w.readonly)throw new Error('Manual input required');
          if(w.kind==='control'||w.kind==='words'&&step.at.told!==false)throw new Error('Manual input required: not a text box');
          if(text.includes('\n')&&w.kind==='text'&&!w.multiline)throw new Error('Manual input required: one line only');
          const before=await HANDS.picture(page,{jpeg:false});
          effect();await HANDS.typeAt(page,p,text,{clear:w.filled===true||step.replace===true});
          const now=await HANDS.under(page,p.x,p.y,{expect:text});
          if(now.kind==='text'&&typeof now.holds==='boolean')fills.push({ref:'mark',ok:now.holds,method:'keys'});
          else{const after=await HANDS.picture(page,{jpeg:false}),kx=after.w/after.view.width,seen=HANDS.place(before.sig,after.sig,{x:step.at.x-160*kx,y:step.at.y-30*kx,w:420*kx,h:60*kx})>0;
            fills.push({ref:'mark',ok:seen,method:'keys_drawn',...(seen?{seen_on_picture:true}:{unreadable:true})});}
        } else if(step.kind==='click_xy') {
          // Phase 3: a click on a point the vision check found, only if the same element is still there.
          const now=await probePoint(page,step.x,step.y);
          if(!now.found||normText(now.label)!==normText(step.probe?.label)||now.tag!==step.probe?.tag)throw new Error('Control changed');
          effect();await page.mouse.click(step.x,step.y);
        } else if(step.kind==='key') {
          // 0.45.0: one key press, the way a person submits a search box with Enter or closes a pop-up with Escape. The broker
          // classed it (Enter in a field counts as that field's form being sent). With a control, the key goes to that control.
          if(!KEYS.has(step.key))throw new Error('Unsupported key');
          if(step.control){
            const current=await snapshotSafe(page);const live=await liveControl(page,current,step.control,'fill',mode);if(!live)throw new Error('Control changed');
            if(live.type==='password'||live.value==='[manual entry only]')throw new Error('Manual input required');
            const loc=await locatorFor(page,live);effect();await loc.press(step.key,{timeout:8000});
          } else {effect();await page.keyboard.press(step.key);}
          if(step.key==='Enter')clicked=true;   // a search sent with Enter may open results or a document like a click
        } else if(step.kind==='account_box') {
          // 0.50.0: "Continue as NAME" in Chrome's own box, or behind Google's button
          var accountBox=await continueAs(page,step,{effect,opened,until:Math.min(Date.now()+30000,deadline-14000)});
        } else if(step.kind==='upload') {
          // Phase 6: an owner-approved file, read from the broker inbox, attached under its own name.
          const file=inboxPath(step.file_path,'.bin');if(!file)throw new Error('Manual input required');
          const payload={name:String(step.file?.name||'document').slice(0,120),mimeType:String(step.file?.mime||'application/octet-stream').slice(0,100),buffer:require('node:fs').readFileSync(file)};
          const current=await snapshotSafe(page);const live=await liveControl(page,current,step.control,'click',mode);if(!live)throw new Error('Control changed');
          const loc=await locatorFor(page,live);
          // 0.56.1 (F30, Dec 3, a pet insurer's claim form): "BROWSE FILES" was a styled box whose real file input is hidden
          // inside it; the click waited for a file chooser that never came and the step ended unconfirmed. The file input that
          // belongs to the control is now filled directly, wherever it sits: the control itself, inside it, its label's input,
          // the one input of a nearby box, or the only file input on the page. A person picking a file fills that same input.
          const own=live.tag==='input'&&live.type==='file'?null:await loc.evaluateHandle(FILE_INPUT_OF,!!live.drop_zone).then(h=>h.asElement()).catch(()=>null);
          if(own){
            effect();await own.setInputFiles(payload);
            const got=await own.evaluate((e,n)=>{const f=e.files&&e.files[0];return f?f.name===n:false;},payload.name).catch(()=>false);
            fills.push({ref:live.ref,ok:true,method:'file_input',confirmed:!!got});
          }
          else if(live.drop_zone&&!(live.tag==='input'&&live.type==='file')){
            // 0.45.0: a drop zone takes the file the way a person drags it there: dragenter, dragover and drop carrying it.
            effect();
            const took=await loc.evaluate((el,a)=>{const bin=atob(a.b64),u=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);
              const dt=new DataTransfer();dt.items.add(new File([u],a.name,{type:a.type}));let accepted=false;
              for(const t of ['dragenter','dragover','drop']){const ev=new DragEvent(t,{bubbles:true,cancelable:true,composed:true,dataTransfer:dt});el.dispatchEvent(ev);if(t!=='dragenter'&&ev.defaultPrevented)accepted=true;}
              return accepted;},{b64:payload.buffer.toString('base64'),name:payload.name,type:payload.mimeType});
            fills.push({ref:live.ref,ok:true,method:took?'drop':'drop_unconfirmed'});
          }
          else{
            if(live.tag==='input'&&live.type==='file'){effect();await loc.setInputFiles(payload);}
            else{const chooser=page.waitForEvent('filechooser',{timeout:8000});effect();await loc.click({timeout:15000});await (await chooser).setFiles(payload);}
            fills.push({ref:live.ref,ok:true,method:'upload'});
          }
        } else for(let attempt=0;;attempt++){
          const began=effects;
          try{
          const current=await snapshotSafe(page);const live=await liveControl(page,current,step.control,step.kind,mode);
          if(!live)throw new Error('Control changed');
          if(live.type==='password' || live.type==='file' || live.disabled)throw new Error('Manual input required');
          const loc=await locatorFor(page,live);
          if(step.kind==='fill'){effect();const f=await fillReviewedField(loc,step.value,live,{typed:step.typed===true});fills.push({ref:live.ref,ok:f.ok,method:f.method,...(f.unreadable?{unreadable:true}:{})});}
          else if(step.kind==='select'){effect();const method=await chooseOption(page,loc,live,step.value);fills.push({ref:live.ref,ok:true,method});}
          else if(step.kind==='click'&&live.scripted){
            // 0.49.0: an element the page handles with a script. Brought into view, pressed once with the real mouse on its own
            // words (SAFE_POINT), never on a real control inside it. Playwright still refuses when something else is on top.
            await loc.evaluate(e=>e.scrollIntoView({block:'center',inline:'nearest'})).catch(()=>{});
            const at=await loc.evaluate(SAFE_POINT);
            if(!at)throw new Error('Scripted control is covered: another element intercepts pointer events at every point of it');
            effect();
            try{await loc.click({position:at,timeout:15000});}
            catch(clickError){if(REBUILT.test(String(clickError?.message||'')))withdraw('detached_before_click');throw clickError;}
          }
          else if(step.kind==='click'){
            // Trial runs Playwright's actionability checks without clicking: a
            // covered/hidden button fails here and is reported as not clicked.
            let target=loc;
            const nativeChoice=live.tag==='input'&&['radio','checkbox'].includes(live.type);
            const customChoice=CHOICE_ROLE.test(live.role||'');
            const tick=nativeChoice||TICK_ROLE.test(live.role||''),was=tick?await loc.evaluate(CHOICE_STATE).catch(()=>null):null;
            let pressed=false;
            if(tick){
              // 0.53.1: on the box or its plain words, never on a link inside them
              const before=effects;
              try{pressed=await pressChoice(page,loc,nativeChoice,effect);}
              catch(clickError){if(effects>before&&REBUILT.test(String(clickError?.message||'')))withdraw('detached_before_click');throw clickError;}
            }
            if(!pressed){
              try{await loc.click({trial:true,timeout:6000});}
              catch(error){
                // Styled radios/checkboxes hide the real input behind its label (observed on
                // CVS time slots). Click that label, the way a person does. A custom choice has no
                // label and no input: click the layer that actually takes the click (0.38.5).
                if(!nativeChoice&&!customChoice)throw error;
                const handle=await loc.evaluateHandle(e=>{
                  const lab=(e.labels&&e.labels[0])||e.closest('label')||(e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]'));
                  if(lab)return lab;
                  return e.closest('button,[role="button"],label,[role="radio"],[role="checkbox"],[role="menuitemradio"],[role="option"],li,[tabindex]')||e;
                });
                target=handle.asElement();
                if(!target)throw new Error('Hidden choice has no clickable label');
                // A custom choice may still fail the trial (its own box can be zero-sized or covered by the
                // styled layer it controls); the real click and the DOM fallback below settle whether it worked.
                try{await target.click({trial:true,timeout:6000});}catch(again){if(!customChoice)throw again;}
              }
              effect();
              try{await target.click({timeout:15000});}
              catch(clickError){
                // 0.48.0 (web 0.59.0, speed S4; batch S s2 on the Mac, 5 of 6 fast cases ended "unconfirmed"): the page drew the control
                // again between the driver finding it and clicking it. Playwright refuses a click on an element that has left the page
                // before any input reaches it ("not attached to the DOM"), so nothing was pressed: the effect is taken back and the step
                // reads the page again and tries once more (retryRebuilt), or ends not dispatched. Any other failure stays as it was.
                if(REBUILT.test(String(clickError?.message||''))){withdraw('detached_before_click');throw clickError;}
                if(!customChoice)throw clickError;
                await loc.dispatchEvent('click');            // last resort for a choice the page draws itself
              }
            }
            // 0.53.1: a tick is read back. A box that stayed as it was is not a step that was done, and nothing after it is pressed.
            if(was!==null&&(live.type==='checkbox'||live.role==='checkbox')){
              const now=await choiceAfter(page,loc,was);
              ticks.push({ref:live.ref,ok:now!==was,checked:now});
              if(now===was){tickMissed=true;throw new Error('Tick did not register');}
            }
            if(live.tag==='input'&&live.type==='radio'&&!(await loc.isChecked().catch(()=>true)))throw new Error('Radio choice did not register');
            // The custom equivalent of isChecked(): the page marks the chosen one aria-checked="true".
            if(RADIO_ROLE.test(live.role||'')){
              const registered=await loc.evaluate(e=>{
                const own=e.getAttribute('aria-checked');
                if(own!==null)return own==='true';
                const holder=e.closest('[role="radio"],[role="menuitemradio"]');
                return holder?holder.getAttribute('aria-checked')==='true':true;
              }).catch(()=>true);
              if(!registered)throw new Error('Radio choice did not register');
            }
          }
          else throw new Error('Unsupported action');
          break;
          }catch(error){
            if(!retryRebuilt(error,step,effects===began,attempt))throw error;
            progress({event:'retry',reason:'rebuilt',attempt:attempt+1});
            await calm(page,250,2000);   // let the page finish swapping it in
          }
        }
        // 0.48.0 (S2): a press or a choice opens with one frame; typing keeps the fixed wait (see quiet)
        lastEffect=Date.now();if(step.kind!=='navigate')await quiet(page,lastEffect-1000,{wait:step.kind==='fill'||step.kind==='hover'||(step.kind==='key'&&step.key!=='Enter')?350:'frame'});
        if(step.kind==='click'||step.kind==='click_xy')clicked=true;
        if(step.kind==='click'||(step.kind==='key'&&step.key==='Enter')||!originOK()){   // 0.45.0: Enter can open a page or a tab like a click
          const away=await leftSite(step);
          if(away){context.off('page',onNewTab);
            let host='';try{host=new URL(away).hostname;}catch{}
            return {ok:false,kind:'left_site',...(RUN.tabLimit?{tab_limit:true}:{}),url:String(away).slice(0,600),host:host.slice(0,120),new_tab:originOK(),steps_done:stepsDone+1,...(kept?{tab_kept:true,tab:kept.tab}:{}),...(typeof accountBox!=='undefined'&&accountBox?{account_box:accountBox}:{}),...closedTabs()};}
        }
        if(!originOK())throw new Error('Origin changed after action');
        stepsDone++;
      }
      context.off('page',onNewTab);page.off('filechooser',onChooser);
      progress({event:'action_dispatched',steps:input.steps.length});
    }
    phase('snapshot_after');
    if(input.operation==='act'){
      // 0.48.0 (S2): when the last step's own wait already ended calm, with nothing out and no navigation since, one short look
      // replaces the second wait (it cost 0.2 s of sleep and a calm on every action).
      const t=TRACK.get(page),q=t&&t.quietEnd,out=t?[...t.inflight.values()].some(x=>!x.script&&(x.doc||Date.now()-x.at<LONG_POLL_MS)):true;
      if(q&&q.calm&&q.navs===t.navs&&!out&&stepsDone===input.steps.length&&Date.now()-q.at<1500)await calm(page,100,600);
      // 0.48.0 (S5): requests are tracked from the moment they start, so this wait opens with one frame too (was a fixed 200 ms);
      // after a new page (a same-site tab's address loaded here) quiet has already waited for that page's own data and calm.
      else{const loaded=await quiet(page,lastEffect,{wait:'frame',limit:Math.max(1000,Math.min(8000,deadline-Date.now()-15000))});
        if(!loaded)await settle(page,Math.min(3000,Math.max(500,deadline-Date.now()-15000)),300);}
    }
    let after=await read();
    // 0.41.0: a click that changed nothing on the page may still be about to open a document (a bill's "view PDF" often
    // asks the server first). Only then a new tab is waited for briefly, so this step's own result already carries the document.
    if(input.operation==='act'&&clicked&&!downloads.length&&context.pages().length<=tabsBefore&&after.url===before.url&&after.title===before.title&&after.text===before.text){
      const until=Math.min(Date.now()+4000,deadline-12000);
      while(Date.now()<until&&context.pages().length<=tabsBefore&&!downloads.length)await page.waitForTimeout(250);
      if(context.pages().length>tabsBefore){const t=context.pages()[context.pages().length-1];await t.waitForLoadState('domcontentloaded',{timeout:6000}).catch(()=>{});await t.waitForTimeout(600).catch(()=>{});after=await read();}
    }
    if(input.operation==='act'&&downloads.length&&typeof after.text==='string'){
      // 0.57.3 (B9, Dec 10 Leaveco "Designation Notice.pdf": "I downloaded it but can't read the downloaded file"): the file is read
      // on this machine (a PDF by pdf.js, plain text as it is) and a copy is kept in this machine's Downloads folder.
      const docs=await readDownloads(dlFiles,{deadline,keep:input.keep_downloads!==false,to:input.download_to});
      after.downloads=docs.map(d=>({name:d.name,bytes:d.bytes||0,pages:d.pages||0,read:!d.error,saved_as:d.saved||null,error:d.error||null,...(d.slot!==undefined?{slot:d.slot}:{}),...(d.not_sent?{not_sent:d.not_sent}:{})}));
      after.text=downloadText(docs,downloads)+'\n\n'+after.text;
    }
    if(boxes40)Object.assign(after,await lookForBox(page));
    if(input.operation!=='act')return {ok:true,snapshot:after};
    // Validator signal: what observably changed because of this action.
    const ids=x=>new Set(x.controls.map(c=>c.stable_id));const b=ids(before),a=ids(after);
    const values=x=>JSON.stringify(x.controls.filter(c=>['input','textarea','select'].includes(c.tag)).map(c=>[c.stable_id,c.value,c.checked]));
    const changes={url_changed:before.url!==after.url,title_changed:before.title!==after.title,
      new_controls:[...a].filter(x=>!b.has(x)).length,removed_controls:[...b].filter(x=>!a.has(x)).length,
      values_changed:values(before)!==values(after),
      new_errors:after.page_errors.filter(x=>!before.page_errors.includes(x)),
      new_notices:(after.page_notices||[]).filter(x=>!(before.page_notices||[]).includes(x)),
      field_errors:after.controls.filter(c=>c.error).map(c=>({ref:c.ref,label:c.label.slice(0,80),error:c.error})).slice(0,8),
      text_changed:before.text!==after.text};
    changes.changed=changes.url_changed||changes.title_changed||changes.new_controls>0||changes.removed_controls>0||changes.values_changed||changes.text_changed||changes.new_errors.length>0;
    // 0.45.9 (web 0.55.1, R3-A): typing whose entry could not be read back (the box was replaced as it was typed into) is not done:
    // reported as incomplete ("page changed"), so the server re-reads the page and the entry is redone, never counted as typed.
    if(input.operation==='act'&&fills.some(f=>f.unreadable))return {ok:false,kind:'fields_incomplete',reason:'page_changed',steps_done:stepsDone,fills,snapshot:after,...closedTabs()};
    // 0.53.0: what a hover brought up, by ref, so the assistant presses it before the mouse goes anywhere else
    if(gesture.hovered)gesture.shown_by_hover=after.controls.filter(c=>!b.has(c.stable_id)).slice(0,20).map(c=>({ref:c.ref,label:String(c.label||'').slice(0,60)}));
    if(chooserOpened)gesture.file_chooser_opened=true;
    return {ok:true,snapshot:after,progress:changes,fills,...(ticks.length?{ticks}:{}),...(Object.keys(gesture).length?{gesture}:{}),...(typeof accountBox!=='undefined'&&accountBox?{account_box:accountBox}:{}),...closedTabs()};
  } catch(error){if(process.env.PROCURATOR_DEBUG)console.error("DEBUG",error?.stack);
    const notDispatched=input.operation==='act'&&effects===0&&stage!=='snapshot_after';
    // Typing and dropdown choices (no clicks, no navigation) that stopped midway submitted nothing:
    // report which ran so the bot re-reads the page and redoes only what is missing, instead of
    // freezing the task as "uncertain" (Nov 4 MyLeaveco absence form).
    const fieldsOnly=input.operation==='act'&&Array.isArray(input.steps)&&input.steps.length>0&&input.steps.every(x=>x.kind==='fill'||x.kind==='select');
    // 0.45.8: entries ran, the send button was not pressed. 0.45.9 (R3-B): also when the act failed while its entries were still
    // being typed, before its send step started: nothing was pressed, so the journal must not count the send as possibly pressed.
    const held=(typeof sendHeld!=='undefined'&&sendHeld===true)||(input.operation==='act'&&typeof sendStarted==='undefined'&&Array.isArray(input.steps)&&
      input.steps.some(x=>x.kind!=='fill'&&x.kind!=='select')&&input.steps.some(x=>x.kind==='fill'||x.kind==='select'));
    // 0.53.1: a tick that did not take, read back from the box: only that is missing. What came after it in the action was not pressed.
    const missed=typeof tickMissed!=='undefined'&&tickMissed===true&&input.steps.slice(0,stepsDone).every(x=>x.kind==='fill'||x.kind==='select'||(x.kind==='click'&&(x.control?.type==='checkbox'||x.control?.role==='checkbox')));
    const out={ok:false,kind:notDispatched?'not_dispatched':missed||((fieldsOnly||held)&&effects>0&&stage==='action')?'fields_incomplete':'unconfirmed',error_stage:stage,error_type:error?.name==='TimeoutError'?'timeout':'driver_error'};
    if(out.kind==='fields_incomplete'){out.steps_done=typeof stepsDone==='number'?stepsDone:0;out.fills=typeof fills!=='undefined'?fills:[];if(held||missed)out.send_held=true;if(missed)out.ticks=ticks;}
    if(input.operation==='act'){
      const m=String(error?.message||'');
      out.reason=/Control changed|Slider did not|not attached to the DOM|Element is not attached|Execution context was destroyed|detached/i.test(m)?'page_changed':/ambiguous/i.test(m)?'ambiguous_control':/no clickable label|not visible|intercepts pointer|outside of the viewport|not stable|Timeout/i.test(m)?'control_not_clickable':/did not register/.test(m)?'choice_not_registered':/Manual input/.test(m)?'manual_input_required':'driver_error';
    }
    // 0.45.11 (web 0.56.1): when a script of OURS threw inside the page, say so in fixed words, with the line of the script that
    // threw (a number, nothing the page wrote). "driver_error" alone hid a one-line fault of the reader on ALDI's sign-in page
    // for a day (Dec 2-3). The machine's worker writes it in its log; the server tells the model that reading again cannot help.
    // Not for a page that went away mid-read, and not for a step whose failure already has a reason of its own.
    if(out.error_type==='driver_error'&&(input.operation!=='act'||out.reason==='driver_error'))Object.assign(out,scriptFault(error)||{});
    // 0.39.0: why, in the driver's own words (first line, no addresses), kept with the action's record on the server. The
    // generic "could not be performed" hid a deterministic driver fault for a whole task on Nov 19.
    // 0.45.11: the words go through errorDetail: an error thrown inside the page carries this file's own sentence or none.
    if(input.operation==='act')out.error_detail=errorDetail(error,160);
    if((CHAT_OPS.includes(input.operation)||['project_file','claude_file','project_sources','claude_sources',...LIBRARY_OPS].includes(input.operation))&&page){out.error_detail=errorDetail(error,200);out.dom_probe=CHAT_OPS.includes(input.operation)?await domProbe(page,TURNS[input.operation.startsWith('claude')?'claude':'chatgpt'].all):await domProbe(page,'','[role="dialog"],dialog[open],[role="tabpanel"]');}
    return out;
  } finally {
    if(tracing){try{await within(tracing.tracing.stop({path:input.trace_path}),6000);}catch{}}
    // 0.45.10 (F25): none of the browser library's listeners stay in the page after an operation (see tidyWorlds). Only when
    // this process is about to end and give its connection up (RUN.letGo, set where the driver runs as a program): a
    // connection that goes on being used needs its helper whole (without its listeners a press is tried twice).
    if(RUN.letGo&&browser&&page&&input.operation!=='tabs'){try{if(await pageAnswers(page,800))await tidyWorlds(page);}catch{}}
    if(browser)await browser.close();
  }
}
const WATCHDOG_MS=Math.min(60000,Number(process.env.PROCURATOR_DRIVER_WATCHDOG_MS)||60000);   // lower only, for tests
const BUSY_EVERY_MS=Math.min(5000,Number(process.env.PROCURATOR_DRIVER_BUSY_EVERY_MS)||5000),BUSY_ASK_MS=Math.min(2500,BUSY_EVERY_MS),BUSY_MISSES=4;   // lower only, for tests
// 0.45.2 (Nov 30, FirstUp "Learning Center"): text cut to a length can end inside an emoji and leave half of it; the server could not
// write that half as UTF-8 and every click there failed. Every string in an answer leaves this driver well formed (a lone half: U+FFFD).
const wellFormed=t=>typeof t.toWellFormed==='function'?t.toWellFormed():t.replace(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g,'\uFFFD');
const WELL_FORMED=(k,v)=>typeof v==='string'?wellFormed(v):v;
// 0.47.0 (Dec 10, a regulator's complaint form): the dialog watch. The worker on the Mac or PC keeps one of these per browser for as long as
// the browser runs. A site's box that opens when no operation is attached (after the driver let go, or from a late script) would
// otherwise stay open, and every later connection to that browser would wait it out and fail. The watch sees each box when it
// opens and reports it (one JSON line); the worker then answers the next job at once ("page_dialog_open") instead of a minute's
// wait. A confirm that opens within FOLLOW_MS after an operation the server marked dialog_ok is answered by the same rule as in
// the operation; any other box is held for the person at the screen, never answered by itself. Lines in: {"cmd":"after_ok",
// "until":ms} and {"cmd":"answer","id":N,"accept":bool}. Lines out: {"event":"dialog"|"closed"|"answered"|"ready"|"lost",...}.
async function watchDialogs(connectUrl,{connect=(url,o)=>chromium.connectOverCDP(url,o),write=l=>process.stdout.write(JSON.stringify(l,WELL_FORMED)+'\n'),
  input=process.stdin,now=Date.now,checkEvery=2000,onLost=()=>process.exit(4),boxSocket='',fresh=true}={}){
  // 0.51.0: noDefaults. The library otherwise makes every tab "visible and focused" for as long as it is connected, and this process always
  // is: a tab could then never be hidden and shown (see watchAsks), and what the owner downloads at the screen went to the library's folder.
  const browser=await connect(connectUrl,{timeout:25000,noDefaults:true});
  const context=browser.contexts()[0];if(!context)throw new Error('No browser context');
  const held=new Map();let n=0,okUntil=0,tick=null,leaving=()=>false;const okLog=[];
  context.on('dialog',d=>{
    if(d.type()==='beforeunload'&&leaving(d.page())){d.accept().catch(()=>{});return;}   // 0.51.0: a permission box is being closed; the page stays
    const id=++n,type=String(d.type()||''),message=wellFormed(String(d.message()||'').replace(/\s+/g,' ').trim().slice(0,300));
    let url='';try{url=String(d.page()?.url()||'').split('?')[0].slice(0,200);}catch{}
    if(now()<=okUntil&&type!=='alert'){
      const answer=dialogRule(type,message,{operation:'act',dialog_ok:true},okLog);
      okLog.push({type,message,answer});
      if(answer==='ok'){d.accept().catch(()=>{});write({event:'answered',id,type,message,url,answer:'ok',by:'rule'});return;}
    }
    held.set(id,{d,type,message,url,since:now()});write({event:'dialog',id,type,message,url,since:now()});
  });
  browser.on('disconnected',()=>{clearInterval(tick);write({event:'lost'});onLost();});
  // A held box the person answered at the screen: its page answers again.
  tick=setInterval(async()=>{
    for(const [id,h] of held){
      let open=true;
      try{const p=h.d.page();if(!p||p.isClosed())open=false;else open=!(await Promise.race([p.evaluate('1').then(()=>true),new Promise(r=>setTimeout(()=>r(false),400))]));}catch{open=false;}
      if(!open){held.delete(id);write({event:'closed',id});}
    }
  },checkEvery);tick.unref?.();
  let buf='';
  input.on('data',async c=>{
    buf+=c;let i;
    while((i=buf.indexOf('\n'))>=0){
      const line=buf.slice(0,i);buf=buf.slice(i+1);
      let m;try{m=JSON.parse(line);}catch{continue;}
      if(m.cmd==='after_ok'){if(now()>okUntil)okLog.length=0;okUntil=now()+Math.min(120000,Math.max(0,Number(m.ms)||15000));}   // one window per approved step
      else if(m.cmd==='answer'){
        const h=held.get(Number(m.id));if(!h){write({event:'answered',id:m.id,ok:false,why:'no such box'});continue;}
        held.delete(Number(m.id));
        try{if(m.accept===true)await h.d.accept();else await h.d.dismiss();write({event:'answered',id:m.id,ok:true,answer:m.accept===true?'ok':'cancel',by:'request'});}
        catch(e){write({event:'answered',id:m.id,ok:false,why:String(e?.message||e).slice(0,120)});}
      }
    }
  });
  const asks=boxSocket?await watchAsks(browser,context,{write,fresh,connectUrl}).catch(()=>null):null;   // 0.51.0: Chrome's own permission boxes
  leaving=p=>!!(asks&&asks.closing.has(p));
  const boxes=boxSocket?await watchBoxes(context,boxSocket,{fresh,write,asks}).catch(()=>null):null;   // 0.50.0: Chrome's account box
  write({event:'ready',version:DRIVER_VERSION});
  return {browser,held,boxes,asks};
}
if(require.main===module&&process.argv[2]==='--watch'){
 watchDialogs(String(process.argv[3]||''),{boxSocket:String(process.argv[4]||''),fresh:process.argv[5]!=='again'}).catch(e=>{process.stdout.write(JSON.stringify({event:'lost',why:String(e?.message||e).slice(0,160)})+'\n',()=>process.exit(5));});
}
else if(require.main===module){
 RUN.letGo=true;   // 0.45.10: one operation, then this process ends
 let raw='';process.stdin.on('data',c=>{raw+=c;if(raw.length>200000)process.exit(2)});
 process.stdin.on('end',async()=>{
  let out,input={};
  // 0.39.1: the machine that runs this ends it at 65 s (server) or 68 s (home). Ended, it answers nothing, and the server
  // waits up to 90 s to call the action "unconfirmed" with no stage (an Outlook navigation, twice, Nov 19). At 60 s it now
  // stops and says what it knows: which stage it was in, and whether anything reached the page. Same rules as an error.
  const seen={stage:null,effects:0};
  const emit=event=>{if(event.event==='phase')seen.stage=event.stage;else if(event.event==='effect_started')seen.effects++;else if(event.event==='effect_withdrawn')seen.effects=Math.max(0,seen.effects-1);process.stdout.write(JSON.stringify(event,WELL_FORMED)+'\n');};
  // 0.45.10 (web 0.56.1, F25): the same early answer when the page itself stops answering in the middle of an operation (Dec 2,
  // ALDI: the page went busy seconds after a step began, and the step sat there until the 60 s limit while the Mac's worker,
  // which runs one job at a time, could do nothing else). While an operation runs the page is asked "1" every 5 s; four
  // questions in a row without an answer (about 25 s) end the operation with the reason "page_busy". What was or was not
  // pressed is reported exactly as at the 60 s limit. At that limit the page is asked once more, so the reason is right.
  const began=Date.now();let ended=false;
  const endLate=busy=>{
   if(ended)return;ended=true;
   const act=input.operation==='act',stage=seen.stage||'connect',took=Math.round((Date.now()-began)/1000);
   const late={ok:false,kind:act&&seen.effects===0&&stage!=='snapshot_after'?'not_dispatched':(busy&&!act?'page_busy':'unconfirmed'),error_stage:stage,error_type:'timeout',
     ...(busy?{busy_ms:Date.now()-began}:{}),
     ...(act?{reason:busy?'page_busy':'page_slow',error_detail:busy?'The page stopped answering ('+stage+', '+took+' s)':'The page did not finish within '+WATCHDOG_MS/1000+' s ('+stage+')'}:{})};
   process.stdout.write(JSON.stringify(late)+'\n',()=>process.exit(3));
  };
  setTimeout(async()=>{let busy=false;try{busy=!!RUN.page&&!(await pageAnswers(RUN.page,2000));}catch{}endLate(busy);},WATCHDOG_MS).unref();
  let misses=0,asking=false;
  setInterval(async()=>{
   if(ended||asking||!RUN.page)return;asking=true;
   try{misses=(await pageAnswers(RUN.page,BUSY_ASK_MS))?0:misses+1;}catch{misses=0;}
   asking=false;
   if(misses>=BUSY_MISSES)endLate(true);
  },BUSY_EVERY_MS).unref();
  try{input=JSON.parse(raw);out=await run(input,emit);}
  catch{out={ok:false,kind:'unconfirmed',error_stage:'driver_close',error_type:'driver_error'};process.exitCode=1;}
  if(ended)return;ended=true;   // 0.45.10: one answer only
  // 0.39.0: leave when the answer has been written. Until 0.38.6 the process then sat for 2.5 s on a timer nobody was
  // waiting for (the losing side of a race in pageTools), and the worker waits for the process to end: a page read that
  // was ready in 0.25 s took 2.75 s, on every operation, on every machine. run() has already closed the browser link.
  process.stdout.write(JSON.stringify(out,WELL_FORMED)+'\n',()=>process.exit(process.exitCode||0));
 });
}
// 0.38.6: exported for runner.scope.test.cjs, which asks each for its own source and proves it names no
// module constant. A function sent to the browser cannot see Node scope; 0.38.5 shipped one that did.
const BROWSER_SIDE={OUTLOOK_ROWS,OUTLOOK_STATE,OUTLOOK_SCROLL,OUTLOOK_POINT,OUTLOOK_UNFOLD,OUTLOOK_MESSAGE,DOM_QUIET,PAGE_TEXT,PANELS,PANEL_BY_ID,PANEL_INFO,PANEL_OP,PDF_BYTES,RESOLVE,SCROLLER,SCROLL_PARENT,SERIALIZE,SHOW_MATCH,VISIBLE_TEXT};
module.exports={SAFE_POINT,CHOICE_SPOT,CHOICE_STATE,pageWait,trackPage,quiet,PROTO_PENDING,liveControl,watchDialogs,dialogRule,DIALOG_OTHER_ACTION,PLATFORMS,platformOf,scriptFault,errorDetail,pageAnswers,busyFor,tidyWorlds,neverPolicy,guardNever,inScope,siteScope,TAB_MAX,SIGNIN_HOST,wellFormed,WELL_FORMED,callPageTool,KEYS,GRID,gridView,allowOutlookStandIn,OUTLOOK_HOST,OUTLOOK_FOLDERS,outlookTool,retryRebuilt,WATCHDOG_MS,BROWSER_SIDE,CHOICE_ROLE,RADIO_ROLE,projectChats,scrollPage,mergeText,linesLost,findInText,findSource,DRIVER_VERSION,PROTO_EXTRAS,ownerState,conversationTurns,mirrorCandidates,mirrorEpoch,claudeTurns,mirrorStop,mirrorList,mirrorChat,MIRROR_OPS,libraryFiles,zipKind,inScope,settle,sameValue,captureOriginal,kindOf,digest,pageKey,snapshot,readiness,readableSnapshot,locatorFor,handleFor,findLive,calm,quiet,trackPage,fillReviewedField,run};
