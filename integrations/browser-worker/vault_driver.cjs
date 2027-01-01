// PROCURATOR vault driver (browser worker 1.4.0, Nov 21 2026; sign-in navigation 1.6.1 and sign-in maps 1.7.0, Nov 23; real-input typing 1.7.1, Nov 24;
// the site's answer read more carefully, closed shadow roots, a form drawn again while typing: 1.7.4, Nov 26;
// a human check known by what a person sees, e-mail approvals, refusal pages: 1.7.5, Nov 26). Runs on the owner's Mac or PC, started by vault_machine.py.
// It is the only code that types a saved password, and it is part of the installed worker: the droplet cannot send code here.
//   node vault_driver.cjs   with one JSON object on standard input: {op, connectUrl, ...}; secrets arrive in `secret`.
// Operations: prepare (open the sign-in page fresh and check it), fill (re-check, type, submit, confirm), code (a one-time
// code), blank (leave nothing on screen). On an Okta page, fill and code hand the page to okta_flow.cjs (1.5.0). Answers one JSON line. A value is never returned, logged or put in an error.
// 1.4.0, site passkeys: pk_capture (at the machine, with the owner there: answer the site's "create a passkey" with a new key
// and hand it to vault_machine.py, which keeps it in the Keychain; the only operation that returns key material, and only to
// the local process that started it) and passkey (load that one key into Chrome's built-in authenticator for this one tab,
// let the site's passkey sign-in use it, then remove it, whatever happens). Chrome itself refuses the key on another website.
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'playwright-core');
// 1.5.0 (Nov 23): Okta sign-in pages (Identity Engine and Classic) are driven step by step by okta_flow.cjs: user ID, password,
// the method the owner's login names (text, call, e-mail, app code), the site's own "send code" button, the owner's code, and
// "keep me signed in" / optional prompts. Nothing else on an Okta page is ever pressed.
const OKTA=require('./okta_flow.cjs');
// 1.7.0 (Nov 23): sign-in maps. The droplet may send a map of a site's sign-in (from the sign-in agent or from this driver's own
// draft): the presses that reach the form, the boxes for the user ID, the password and any extra field, the submit button. Every
// item is found again here and checked against signin_map.cjs's rules before it is pressed or typed into; a map never widens them.
const SM=require('./signin_map.cjs');
let HINT=null;   // the boxes the current map points to: {user, pw, submit} locators, found and marked before each SCAN
// 1.7.4: test addresses may also be <name>.localhost (Chrome sends every *.localhost to this computer itself), so a test can give each
// address of a sign-in its own website the way real sites have. Still only from the environment the test harness sets.
const TEST=new Set((process.env.PROCURATOR_VAULT_TEST_ORIGINS||'').split(',').filter(o=>/^http:\/\/(127\.0\.0\.1|localhost|[a-z0-9]([a-z0-9-]{0,30}[a-z0-9])?\.localhost):\d{2,5}$/.test(o)));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
// 1.7.2 (Nov 25, Walmart live test: two "driver error" results nobody could place): where a run is, as a fixed word, and what an
// error said, with every secret of this run and every address query masked. Both go back with the result and to the worker's log
// (the mark also to standard error as it changes, so a run stopped by the worker's time limit still says where it was).
// Never a user ID, a password or a code: marks are fixed words, and clean() removes this run's secrets before anything else.
let AT='start',ERR='';const MASK=[];
const at=w=>{AT=w;try{process.stderr.write('@ '+w+'\n');}catch{}};
const clean=e=>{let m=String(e&&e.name||'Error')+': '+String(e&&e.message||e||'').split('\n')[0];
  for(const v of MASK)if(v&&v.length>=3)m=m.split(v).join('***');
  return m.replace(/\?[^\s'")]*/g,'?').replace(/[^\x20-\x7e]/g,' ').slice(0,160);};
const note=e=>{ERR=clean(e);};
const WALL_REASON='site_shows_human_check_page';
const originOf=u=>{try{const x=new URL(u);return x.origin;}catch{return '';}};
// 1.4.0: a passkey belongs to a site's RP ID (uber.com): its own host and the hosts under it, as WebAuthn itself rules.
const hostWithin=(host,rp)=>!!rp&&!!host&&(host===rp||host.endsWith('.'+rp));
const okOrigin=(origin,origins,rp)=>{if(origins.includes(origin))return true;if(!rp)return false;try{const u=new URL(origin);
  return (u.protocol==='https:'||TEST.has(origin))&&hostWithin(u.hostname,rp);}catch{return false;}};
const AUTH={protocol:'ctap2',transport:'internal',hasResidentKey:true,hasUserVerification:true,isUserVerified:true,automaticPresenceSimulation:true};

// What the page shows, read inside the page. Only same-origin frames count; nothing here returns a field's value.
// 1.6.1 (Nov 23, ALDI live test + a read of 18 sign-in pages): fields inside open shadow roots count (ALDI's Salesforce page builds
// its boxes there); a form whose only button creates an account is reported as signup (ALDI opens on "Join ALDI"); the form's own
// submit button is marked, with whether it is enabled and whether a visible "I am human" box is holding it (gate).
// 1.7.3 (Nov 25, survey of about 80 sign-in pages): a box counts only when a person could see and click it (SM.SEEN: nothing
// transparent around it, not cut off by a wrapper, a click at its place really lands on it). Before, only the box's own style was
// read, so a password box under the Continue button (Netflix) or inside a transparent wrapper (X, DoorDash) made a user-ID-first
// page read as a password step. Also reported now: pw_laid (password boxes laid out, seen or not: outcome() uses it so that a
// box covered for a moment by the page's own "signing in…" layer is not read as "the form is gone"), and covered / covered_by
// (the only sign-in boxes are under something, e.g. a cookie notice: SAP Concur).
// 1.7.4 (N7, sandbox Nov 26): `extra` = closed shadow roots of this page, found through Chrome's own protocol (closedRoots below)
// when the page shows no sign-in box otherwise; they are read like open ones. Nothing is kept on the page's window.
const SCAN=SM.withSeen((extra)=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);for(const r of (Array.isArray(extra)?extra:[]))walk(r);return out;};
  for(const e of deep('[data-procurator-vault]'))e.removeAttribute('data-procurator-vault');
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0.01&&r[0].width>4&&r[0].height>4
    &&r[0].right>0&&r[0].bottom>0&&r[0].left<innerWidth+1000;};   // 1.6.1: and on the page, not parked off-screen
  // 1.6.1: a box hidden from people (aria-hidden, out of the tab order) is a decoy for password managers (Microsoft's email page).
  const laid=e=>box(e)&&!e.disabled&&!e.readOnly&&e.getAttribute('aria-hidden')!=='true'&&e.tabIndex>=0;
  const looked=new Map(),look=(e,scroll)=>{if(!looked.has(e))looked.set(e,seen(e,{scroll:!!scroll}));return looked.get(e);};
  const vis=(e,scroll)=>laid(e)&&look(e,scroll).ok;          // 1.7.3
  const inputs=deep('input').filter(laid);                   // laid out; each candidate below must also pass vis()
  // 1.7.0: boxes a sign-in map points to (found by RESOLVE and marked h-user / h-pw / h-submit) come first; the same checks apply.
  const hinted=t=>deep('[data-procurator-map="h-'+t+'"]').find(e=>box(e))||null;
  const hp=hinted('pw'),hu=hinted('user'),hs=hinted('submit');
  const pwL=inputs.filter(e=>e.type==='password');           // a password box below the window is brought into view for the test
  const pw0=pwL.filter(e=>vis(e,true));
  const pw=hp&&hp.type==='password'&&vis(hp,true)?[hp,...pw0.filter(e=>e!==hp)]:pw0;
  // 1.9.2: a box's words in Spanish are read as the English ones (es, signin_words.cjs); an English box's words are what they were
  const words=e=>{const w=[e.name,e.id,e.placeholder,e.autocomplete,e.getAttribute('aria-label'),...[...(e.labels||[])].map(l=>l.textContent)].join(' '),t=es(w,true);return t===w?w.toLowerCase():t;};
  const texty=inputs.filter(e=>['text','email','tel',''].includes(e.type));
  const userish=[e=>/username|email/.test(e.autocomplete||''),e=>e.type==='email',e=>/user|email|login|account|member|\bid\b/.test(words(e)),
    e=>/identitydocument/.test(words(e))];   // 1.9.2: RUT, DNI, cédula: the user ID of many Spanish sites, when no box names a user or an e-mail
  const user=(hu&&['text','email','tel',''].includes(hu.type)&&vis(hu)?hu:null)||userish.map(t=>texty.find(e=>t(e)&&vis(e))).find(Boolean);
  const cells=texty.concat(inputs.filter(e=>e.type==='number')).filter(e=>e.maxLength===1&&vis(e));
  // 1.7.4 (N3, sandbox Nov 26): a box is a code box by its own marks (one-time-code, cells), or by words only when the words are about
  // a code and not also about who signs in. "Email, verified username or SSO code" (autocomplete=username) is the user box: before,
  // its "code" made every sign-in on such a page stop with no_password_box. "Enter the code we sent to your email" stays a code box.
  const CODEW=/one.?time|verification code|security code|passcode|\botp\b|\b2fa\b|\bcode\b/,WHO=/user|e-?mail|login|account|member|\bid\b/;
  const SENT=/(code|passcode)( that)? (we |was |has been )?sent|sent (you )?(a |the )?(\d+.digit )?code|(enter|type) the (\d+.digit )?code/;
  const codeWords=e=>!/username|email/.test(e.autocomplete||'')&&CODEW.test(words(e))&&(!WHO.test(words(e))||SENT.test(words(e)));
  const otp=inputs.find(e=>e.autocomplete==='one-time-code'&&vis(e))||(cells.length>=4?cells[0]:null)||
    // 1.7.2 (Nov 25, Walmart): only a box that takes typing. Before, the choice "Text me a code" in a list of ways in (a radio button
    // whose label says "code") was read as the code box, and the sign-in answered "needs a code" on the page that only offers one.
    inputs.filter(e=>['text','tel','number',''].includes(e.type)).find(e=>codeWords(e)&&vis(e));
  const action=f=>{if(!f)return '';const a=f.getAttribute('action');if(a==null||a==='')return '';try{return new URL(a,location.href).origin;}catch{return 'invalid';}};
  // 1.3.2: what the site says about the sign-in, as a kind only (wrong / locked / human check); the page's words never leave here.
  const shown=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'&&getComputedStyle(e).display!=='none';
  // 1.7.4 (N1): also an old form's message line (.msg / .message, ref-old-form) and an [aria-live=polite] status.
  const notes=deep('[role=alert],[aria-live=assertive],[aria-live=polite],.alert,.error,.errors,.invalid-feedback,.text-danger,.form-error,.field-error,.validation-summary-errors,.msg,.message,.messages,[class*="error" i],[class*="alert" i]')
    .filter(e=>shown(e)&&e.tagName!=='INPUT'&&e.tagName!=='LABEL'&&e.tagName!=='BUTTON').map(e=>es((e.innerText||'').slice(0,300))).join(' ').toLowerCase();
  // 1.7.4 (F2, N1, sandbox Nov 26). 'wrong' only when the words are about the user ID or password: before, a bare "wrong" matched
  // "Something went wrong. Please try again." and the owner was told the password was wrong, and a try was spent. Such an error is
  // 'site_error' now (not a try). New wrong wordings: "does not match our records", "Please check your username and password".
  // 1.7.5 (F3, sandbox batch 4): "check your e-mail" alone is not about the password. 1.7.4 read "New login location detected, please
  // check your email." as a wrong password and spent a try. "Check your ..." counts only for the user ID, the password, or an e-mail
  // address named WITH the password; a sign-in the site wants approved from an e-mailed link is its own kind (email_approval, not a try).
  // 1.7.8 (sandbox batch 7, patient portals): "We could not sign you in with that username and password." and "We could not verify
  // that username or password." were not read as a wrong password (the run ended still_on_sign_in_page and the owner was not told).
  const WRONG=/incorrect|invalid|\bwrong (password|e-?mail|user|credentials|login|details|combination|pin|code)\b|not (right|correct|valid|recogni[sz]ed|found)|do(es)?n'?t match|do(es)? not match|did ?n[o']t match|not match our records|check (your|the) (user ?name|user ?id|login|password|credentials|details)|check your e-?mail( address)?,? (and|or) (your )?password|unable to (sign|log) ?in|(sign|log) ?in failed|could not (sign|log) ?in|authentication failed|(could ?n[o'’]?t|could not|unable to|cannot|can'?t) (sign|log) (you )?in with (that|this|those|these|the|your)|(could ?n[o'’]?t|could not|unable to|cannot|can'?t) (verify|confirm|validate|find) (that|this|your|the) (user ?name|user ?id|e-?mail|password|log ?in|credentials)/;
  const BYMAIL=/new (log ?in|sign.?in) (location|device|attempt)|(unrecogni[sz]ed|unknown|new) (device|location|browser)|check your (e-?mail|inbox)( to| for|\.|$| and (click|follow|approve|confirm|verify))|(we|we've|we have)( just)? (sent|e-?mailed) (you )?(an? )?(e-?mail|link|message)|(approve|authori[sz]e|confirm|verify) (this|the|your) (log ?in|sign.?in|device|location)[^.]{0,40}e-?mail/;
  const GENERIC=/something went wrong|unexpected error|an? (unknown |unexpected |internal )?error (has )?occurred|(service|server) (is )?(temporarily )?(unavailable|error)|temporarily unavailable|try again later|we('|’)?re having (trouble|problems)|technical (difficulties|problem)|(could not|couldn'?t) (complete|process) (your|the|this) request|request could not be (completed|processed)/;
  const CRED=/password|user ?name|user ?id|e-?mail|credentials|details you entered|our records/;
  const said=/captcha|not a robot|are you (a )?human|verify (that )?you are (a )?human/.test(notes)?'human_check'
    :/\blocked\b|too many (attempts|tries|failed)|suspended|temporarily (blocked|disabled)/.test(notes)?'locked'
    :GENERIC.test(notes)&&!CRED.test(notes)?'site_error'
    :BYMAIL.test(notes)&&!/incorrect|invalid|\bwrong\b|not match/.test(notes)?'email_approval'
    :WRONG.test(notes)?'wrong'
    :GENERIC.test(notes)?'site_error':'';
  if(pw.length===1)pw[0].setAttribute('data-procurator-vault','password');
  if(user&&user!==pw[0])user.setAttribute('data-procurator-vault','username');
  if(otp&&!pw.length)otp.setAttribute('data-procurator-vault','code');
  // 1.6.1: the buttons. Social sign-in buttons (Apple, Google, Facebook...) are never candidates.
  const label=e=>es(String(e.innerText||e.value||e.getAttribute('aria-label')||e.getAttribute('title')||'').replace(/\s+/g,' ').trim());   // read by rules only
  const SOCIAL=/\b(apple|google|facebook|microsoft|amazon|paypal|twitter|linkedin|github|yahoo|passkey|phone)\b/i;
  const SUBMIT=/^(sign ?in|log ?in|login|log ?in now|sign ?in now|continue|next|submit|verify|go|sign ?on|log ?on|sign ?in securely|log ?in securely)$/i;
  const SIGNUP=/^(continue to create( an)? account|create( an| your| my| new| a new)? account|join( now| free| for free)?|register( now)?|sign ?up( now| free| for free)?|get started|create)$/i;
  const field=pw[0]||user||null;
  const buttons=deep('button,input[type=submit],input[type=button],[role=button]').filter(e=>box(e)&&e.getAttribute('role')!=='tab'&&!SOCIAL.test(label(e)));
  const form=field&&field.closest('form');
  const below=e=>{if(!field)return 0;const a=field.getBoundingClientRect(),b=e.getBoundingClientRect();return b.top-a.bottom;};
  const inForm=e=>!!form&&e.closest('form')===form;
  const submit=(hs&&!SOCIAL.test(label(hs))&&(hs.tagName==='BUTTON'||hs.getAttribute('role')==='button'||['submit','button'].includes(hs.type))?hs:null)||(field?buttons.filter(e=>SUBMIT.test(label(e))&&(inForm(e)||below(e)>-10))
    .sort((a,b)=>(inForm(b)-inForm(a))||(Math.abs(below(a))-Math.abs(below(b))))[0]:null)||
    // 1.9.2: "Aceptar" is what many Spanish forms call their own button (the English "OK"). It is read as "accept" everywhere else and never
    // pressed; here only as the submit button of the very form that holds the one password box, which Enter in that box would press too.
    (form&&pw.length===1&&!/new-password/.test(pw[0].autocomplete||'')?buttons.find(e=>inForm(e)&&e.type==='submit'&&/^aceptar$/i.test(String(e.innerText||e.value||'').trim())):null)||null;
  if(submit)submit.setAttribute('data-procurator-vault','submit');
  const signup=!!field&&!submit&&buttons.some(e=>SIGNUP.test(label(e)));
  const enabled=!!submit&&!submit.disabled&&submit.getAttribute('aria-disabled')!=='true';
  // A visible "I am human" box (Friendly Captcha, reCAPTCHA checkbox, hCaptcha, Turnstile). The vault never ticks it.
  const widget=deep('iframe').some(f=>box(f)&&/frcapi\.com|friendlycaptcha|hcaptcha\.com|challenges\.cloudflare\.com|recaptcha/.test(f.src||'')&&!/size=invisible/.test(f.src||'')&&!f.closest('.grecaptcha-badge')&&f.getBoundingClientRect().width>=200&&f.getBoundingClientRect().height>=40)
    ||deep('.frc-captcha,.g-recaptcha:not([data-size=invisible]),.h-captcha,.cf-turnstile,[class*="friendly-captcha" i]').some(box);
  // 1.7.3: a tick box counts when it or its label shows (sites draw their own over an invisible real one: Okta, Intuit, Atlassian)
  const shownTick=e=>box(e)||[...(e.labels||[])].some(l=>{const r=l.getClientRects();return r.length&&r[0].width>4&&r[0].height>4&&getComputedStyle(l).visibility!=='hidden';});
  const remember=deep('input[type=checkbox]').filter(e=>shownTick(e)&&!e.disabled).find(e=>/remember me|keep me (signed|logged) in|stay (signed|logged) in|trust this (device|computer|browser)|remember (this |my )?(device|computer|browser)/.test(words(e)+' '+es(String(e.closest('label')?.innerText||'')).toLowerCase()));
  if(remember)remember.setAttribute('data-procurator-vault','remember');
  return {passwords:pw.length,new_password:pw.some(e=>/new-password/.test(e.autocomplete||'')),user:!!user,user_empty:!!user&&!user.value,
    otp:!!otp&&!pw.length,otp_cells:!!otp&&otp.maxLength===1&&cells.length>=4,pw_action:action(pw[0]&&pw[0].form),user_action:action(user&&user.form),
    pw_len:pw.length===1?pw[0].value.length:-1,said,signup,submit:!!submit,submit_enabled:enabled,gate:!!submit&&!enabled&&widget,widget,
    remember:!!remember,remember_checked:!!remember&&remember.checked,
    // 1.7.3
    pw_laid:pwL.length,
    // 1.7.4 (N5): a password box still drawn but disabled or read-only: the form is working on the answer (a slow app greys it out)
    pw_wait:deep('input[type=password]').filter(e=>box(e)&&(e.disabled||e.readOnly)&&e.getAttribute('aria-hidden')!=='true').length,
    closed_used:Array.isArray(extra)&&extra.length>0,...(()=>{if(pw.length||user||otp)return {covered:false,covered_by:''};
      const c=pwL.concat(texty.filter(e=>userish.some(t=>t(e)))).map(e=>look(e)).find(v=>!v.ok&&v.why==='covered');return {covered:!!c,covered_by:c?c.by:''};})()};
});

// 1.6.1: how to get from where a page opens to its sign-in form, read inside the page. Marks one control to press and says why:
//   dialog_entry  a pop-up in front of the page that holds the sign-in button (ALDI's "How would you like to shop?" > "Login now")
//   tab           the sign-in tab of a page that opens on "create account" (ALDI's "Welcome back")
//   dismiss       a pop-up with no sign-in in it: its close / not now / necessary-cookies-only button (never "accept all", never terms)
//   entry         the site's own Sign in / Log in / Sign In / Register / My account button on a landing page
// and two stops: signed_in (a Sign out / Log out control and no form) and blocked (the site says automated or AI access is refused).
const NAV=SM.withWords((want)=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  for(const e of deep('[data-procurator-nav]'))e.removeAttribute('data-procurator-nav');
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0.01&&r[0].width>2&&r[0].height>2;};
  const label=e=>String(e.innerText||e.value||e.getAttribute('aria-label')||e.getAttribute('title')||'').replace(/\s+/g,' ').trim().slice(0,80);
  const lab=e=>es(label(e));           // 1.9.2: what a rule reads; label(e) is what the page says
  const SOCIAL=/\b(with|via|using) (apple|google|facebook|microsoft|amazon|paypal|twitter|x|linkedin|github|yahoo)\b|^(apple|google|facebook|microsoft|amazon|paypal)$/i;
  const ctl=deep('a,button,[role=button],[role=tab],[role=link],[role=menuitem],input[type=button],input[type=submit]').filter(e=>box(e)&&!e.disabled&&!SOCIAL.test(lab(e)));
  const go=(e,why)=>{e.setAttribute('data-procurator-nav','go');return {go:why,label:label(e).slice(0,40)};};
  const fields=deep('input[type=password],input[type=email],input[autocomplete~=username]').some(box);
  const text=es(String(document.body&&document.body.innerText||'').slice(0,5000));
  if(!fields&&/unauthori[sz]ed (ai |automated )?agent|automated (access|requests?|queries)|are you a robot|access (is )?(denied|restricted)|request (was |has been )?blocked|unusual traffic|pardon (our|the) interruption/i.test(text))return {blocked:true};
  if(!fields&&ctl.some(e=>/^(sign ?out|log ?out)$/i.test(lab(e))))return {signed_in:true};
  const ENTRY=/^(sign ?in|log ?in|login|login now|log ?in now|sign ?in now|sign ?in \/ register|sign ?in or (create|register|join)\b.*|log ?in or (sign ?up|join|register)\b.*|log ?in \/ (sign ?up|register|join)|sign ?in \/ (join|sign ?up)|my account|account|member log ?in|customer log ?in|account log ?in|(sign|log) ?in to (your |my )?account|hello,? sign ?in\b.*|(sign|log) ?in again|(return|back|go) to (the )?(sign|log) ?in( page)?|(sign|log) ?in to (the )?(patient )?portal)$/i;   // 1.7.8: a portal's timed-out page
  const TAB=/^(welcome back|sign ?in|log ?in|login|returning (customer|user|member|shopper)s?|existing (customer|user|member)s?|i (already )?have an account|already (a member|have an account)\??)$/i;
  const DISMISS=/^(close|×|✕|✖|x|no,? thanks|not now|maybe later|skip|dismiss|i understand|got it|ok|okay|continue to (the )?site|reject all|decline all|reject|decline|(reject|decline|refuse) (all )?(non-?essential|optional|non-?necessary|additional)( cookies)?|continue without accepting|necessary only|only necessary|essential only|(use |allow )?(only )?(necessary|essential) cookies( only)?|close (dialog|modal|this|banner))$/i;
  const dialogs=deep('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]').filter(box);
  for(const d of dialogs){
    const inside=ctl.filter(e=>d.contains(e));
    const entry=inside.find(e=>ENTRY.test(lab(e)));if(entry)return go(entry,'dialog_entry');
  }
  const selected=e=>e.getAttribute('aria-selected')==='true'||e.getAttribute('aria-current')==='true'||e.getAttribute('aria-current')==='page';
  if(want==='tab'||!fields){const tab=ctl.find(e=>TAB.test(lab(e))&&!selected(e)&&(e.getAttribute('role')==='tab'||e.tagName==='BUTTON'||want==='tab'));if(tab)return go(tab,'tab');}
  for(const d of dialogs){
    const inside=ctl.filter(e=>d.contains(e));
    const close=inside.find(e=>DISMISS.test(lab(e)))||inside.find(e=>/close|dismiss/i.test(es(e.getAttribute('aria-label')||'')));if(close)return go(close,'dismiss');
  }
  if(!fields){
    const exact=ctl.find(e=>/^(sign ?in|log ?in|login)$/i.test(lab(e)));if(exact)return go(exact,'entry');
    const entry=ctl.find(e=>ENTRY.test(lab(e)));if(entry)return go(entry,'entry');
    // 1.7.10 (sandbox batch 9; a practice portal whose only way in is "Log in with athenahealth"): a button that signs in with a shared
    // account of the site's own network, when it is the only one. Never a social company (filtered above), a passkey, a code, a phone,
    // a link or a single-sign-on way. Pressing it types nothing; the shared address must still be saved with the login.
    const WITH=/^(log ?in|sign ?in|continue) with (the |your |an? |my )?[a-z0-9][\w .&'-]{1,30}?( account| id)?$/i,NOTWITH=/passkey|security key|face ?id|touch ?id|fingerprint|biometric|\bqr\b|\bcode\b|phone|text|e-?mail|link|\bsso\b|single sign|smart ?card|guest/i;
    const withs=ctl.filter(e=>WITH.test(lab(e))&&!NOTWITH.test(lab(e)));if(withs.length===1)return go(withs[0],'entry_shared_account');
  }
  return {};
});

// 1.6.1: after the user ID, sites that offer several ways in (Walmart, Best Buy, Costco, Microsoft): the password way, never a code,
// a link, a passkey or another company's sign-in. Marks it and says whether one was found.
const PICK_PASSWORD=SM.withWords(()=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  for(const e of deep('[data-procurator-nav]'))e.removeAttribute('data-procurator-nav');
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>2&&r[0].height>2;};
  const label=e=>es(String(e.innerText||e.value||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim());
  const RX=/^((use|enter|type|sign in with|log in with|continue with|login with) (your |a |my )?password( instead)?|password|sign in another way|other ways to sign in|use another (way|method)|try another (way|method))$/i;
  // 1.7.2: a choice in a list may carry a line of explanation under its name ("Password - use your account password").
  const CHOICE=/^((use|enter|sign in with|log in with|continue with) (your |a |my )?)?password\b.{0,80}$/i,NOT=/passwordless|reset|forgot|create|new password|code|link|passkey/i;
  const choice=x=>x.getAttribute('role')==='radio'||(x.tagName==='LABEL'&&!!x.control&&x.control.type==='radio');
  const all=deep('a,button,[role=button],[role=link],[role=radio],label').filter(box);
  const e=all.find(x=>RX.test(label(x)))||all.find(x=>choice(x)&&CHOICE.test(label(x))&&!NOT.test(label(x)));
  if(!e)return false;e.setAttribute('data-procurator-nav','go');return choice(e)?'choice':'press';
});

// 1.7.2 (Nov 25, Walmart): on a page of ways in built as a list to choose from (a texted code preselected, Password another choice)
// with one button to go on, choosing Password is not enough. The button is pressed only when the password choice is the ONE
// selected choice on the page: with a code still selected, Continue would send the owner a code nobody asked for.
const PICK_CONTINUE=SM.withWords(()=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  for(const e of deep('[data-procurator-nav]'))e.removeAttribute('data-procurator-nav');
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>2&&r[0].height>2;};
  const label=e=>es(String(e.innerText||e.value||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim());
  const name=e=>{const l=e.labels&&e.labels.length?[...e.labels].map(label).join(' '):'';return (l||label(e)||es(e.getAttribute('aria-label')||'')).trim();};
  const shown=e=>box(e)||(e.labels&&[...e.labels].some(box));
  const on=e=>e.matches('input[type=radio]')?e.checked:e.getAttribute('aria-checked')==='true';
  const sel=deep('input[type=radio],[role=radio]').filter(e=>shown(e)&&on(e));
  if(sel.length!==1||!/^((use|enter|sign in with|log in with|continue with) (your |a |my )?)?password\b/i.test(name(sel[0]))||/passwordless|reset|forgot|create|new password/i.test(name(sel[0])))return false;
  const btns=deep('button,input[type=submit],[role=button]').filter(e=>box(e)&&!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&/^(continue|next|sign ?in|log ?in|submit|proceed)$/i.test(label(e)));
  let b=null;
  for(let n=sel[0].parentElement;n&&!b;n=n.parentElement)b=btns.find(e=>n.contains(e))||null;
  if(!b&&btns.length===1)b=btns[0];
  if(!b)return false;b.setAttribute('data-procurator-nav','go');return true;
});

// 1.7.2 (Nov 25, Walmart live test): a human check that takes the WHOLE page (identity.walmart.com/blocked "Robot or human? PRESS &
// HOLD"; Cloudflare, DataDome, Imperva and Akamai pages of the same kind). No box of the sign-in is left on it, so before 1.7.2 the
// vault read it as "no password box" after the user ID and, worse, as "signed in" after the password. 'human' = only a person may
// pass it: the vault never presses, holds or solves it, and says so. A page with a user ID, password or code box is never one
// (a check inside a sign-in form is SCAN's gate or CHALLENGE). A normal, long page that only mentions robots is not one either:
// the page must be short, or show a check widget, or sit on an address that names the check.
const WALL=SM.withSeen(()=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0.01&&r[0].width>2&&r[0].height>2;};
  // 1.7.3: a box under the check's own layer (the check drawn over the form, not on a page of its own) does not count
  if(deep('input[type=password],input[type=email],input[autocomplete~=username],input[autocomplete~="one-time-code"],input[autocomplete~=email]').some(e=>box(e)&&seen(e).ok))return '';
  const shadowText=()=>{const out=[],roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const h of r.querySelectorAll('*'))if(h.shadowRoot){for(const c of h.shadowRoot.children)if(c.tagName!=='STYLE'&&c.tagName!=='SCRIPT')out.push(c.innerText||'');walk(h.shadowRoot);}};walk(document);return out.join(' ');};   // 1.7.5
  const all=(String(document.body&&document.body.innerText||'')+' '+shadowText()).replace(/\s+/g,' ').trim();
  const text=es(all.slice(0,4000))+' '+es(String(document.title||'').slice(0,200));
  const thin=all.length<1500;
  const HUMAN=/select all (the )?(squares|images|tiles|pictures|boxes|photos)|drag the (slider|piece|puzzle|handle)|slide (to|the) (unlock|fit|right|piece)|fit the (puzzle )?piece|puzzle piece|correct way up|rotate the (image|picture|object|animal)|robot or human|human or robot|press (&|and) hold|activate and hold|verify(ing)? (that )?you(['’]re| are) (a )?human|verify (that )?you(['’]re| are) not a (robot|bot)|confirm (that )?you(['’]re| are) (a |not a )?(human|robot|person)|prove (that )?you(['’]re| are) (a )?(human|not a robot)|i(['’]m| am) not a robot|are you a (robot|human)|let['’]?s confirm you are human|human verification|complete the (security check|captcha|challenge)|checking (if the site connection is secure|your browser before)|unusual traffic|pardon (our|the) interruption|slide to (verify|complete the puzzle)|solve (the|this) (puzzle|captcha)/i;
  const widget=deep('#px-captcha,.px-captcha-container,#challenge-form,#challenge-stage,#cf-challenge-running,.cf-turnstile,.g-recaptcha,.h-captcha,#captcha-container,#captcha-box').some(e=>{
      const r=e.getBoundingClientRect();return box(e)&&r.width>=100&&r.height>=30;})||
    deep('iframe').some(f=>{const r=f.getBoundingClientRect();return box(f)&&r.width>=250&&r.height>=60&&!f.closest('.grecaptcha-badge')&&!/size=invisible/.test(f.src||'')&&
      /recaptcha\/(api2|enterprise)\/(bframe|anchor)|hcaptcha\.com|arkoselabs|funcaptcha|captcha-delivery|px-cloud|perimeterx|challenges\.cloudflare\.com/.test(f.src||'');});
  const named=/\/(blocked|captcha|challenge|bot-?check|botdetect|human-?verification|are-you-human)(\/|$|\.)|\/cdn-cgi\/challenge-platform/i.test(location.pathname);
  if(HUMAN.test(text)&&(thin||widget||named))return 'human';
  if(widget&&thin)return 'human';
  if(named&&thin&&/\b(robot|human|captcha|bot)\b/i.test(text))return 'human';
  return '';
});

// 1.6.1: prompts right after a sign-in ("Stay signed in?", "Add a passkey", "Secure your account"): the owner's keep-signed-in choice,
// otherwise the way past that changes nothing (Not now / Skip / No). Marks it; returns what it is.
// 1.7.4 (Nov 25 reference pages): "Trust this browser?" and "Is this your device?" follow the owner's remember-this-device choice,
// not the stay-signed-in one, and their real labels ("Yes, trust it", "No, other people use this device"). When the chosen answer
// is not there, the answer that changes nothing (No / Not now) is pressed; before, nothing was pressed and the run said signed in.
const AFTER=SM.withWords((pref)=>{const keep=!!(pref&&pref.keep),trust=!!(pref&&pref.trust);
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  for(const e of deep('[data-procurator-nav]'))e.removeAttribute('data-procurator-nav');
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>2&&r[0].height>2;};
  const label=e=>es(String(e.innerText||e.value||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim());
  const text=es(String(document.body&&document.body.innerText||'').slice(0,3000));
  if(deep('input[type=password]').some(box))return '';
  const ctl=deep('a,button,[role=button],input[type=button],input[type=submit]').filter(box);
  const pick=(want,yes,no)=>ctl.find(x=>(want?yes:no).test(label(x)))||ctl.find(x=>no.test(label(x)));
  if(/trust this (device|browser|computer)\?|remember this (device|browser|computer)\?|is this your (device|computer|browser)\?|don'?t ask again on this (device|browser|computer)/i.test(text)){
    const e=pick(trust,/^(yes|yes,? trust( it| this (device|browser|computer))?|trust( this)?( device| browser| computer)?|remember( this)?( device| browser| computer)?|yes,? remember( it| this (device|browser|computer))?|yes,? this is my (device|computer|browser))$/i,
      /^(no|not now|no,? thanks|skip|maybe later|don'?t (remember|trust)( it| this)?( device| browser| computer)?|no,? (other people|others) use this (device|computer|browser)|no,? this is a (shared|public) (device|computer))$/i);
    if(e){e.setAttribute('data-procurator-nav','go');return 'trust_device';}
  }
  if(/stay signed in\?|keep me signed in\?|stay logged in\?|keep me logged in\?/i.test(text)){
    const e=pick(keep,/^(yes|stay signed in|keep me signed in|stay logged in|remember me)$/i,/^(no|not now|no,? thanks|skip|don'?t stay signed in)$/i);
    if(e){e.setAttribute('data-procurator-nav','go');return 'stay_signed_in';}
  }
  if(/passkey|face id|touch id|fingerprint|secure your account|add (a )?phone|verify your (phone|email)|two-step|2-step/i.test(text)){
    const e=ctl.find(x=>/^(not now|skip|skip for now|maybe later|remind me later|no,? thanks|later|cancel)$/i.test(label(x)));
    if(e){e.setAttribute('data-procurator-nav','go');return 'optional_prompt';}
  }
  return '';
});

// 1.6.1: a hostname's website (registrable domain, approximately): account.aldi.us and www.aldi.us are both aldi.us. Shared hosting
// names (github.io, azurewebsites.net...) and addresses are their own website. Used only to decide whether a sign-in button may be
// followed; typing still happens only on the addresses saved with the login.
const SHARED=/(^|\.)(github\.io|herokuapp\.com|azurewebsites\.net|cloudfront\.net|vercel\.app|netlify\.app|pages\.dev|web\.app|firebaseapp\.com|blogspot\.com|myshopify\.com|wixsite\.com|squarespace\.com|amazonaws\.com|appspot\.com|onmicrosoft\.com|force\.com|my\.site\.com|okta\.com|oktapreview\.com|auth0\.com|b2clogin\.com)$/i;
const siteOf=host=>{host=String(host||'').toLowerCase();if(!host||/^[\d.]+$/.test(host)||host.includes(':')||SHARED.test(host))return host;
  const l=host.split('.');if(l.length<=2)return host;
  return (l[l.length-1].length===2&&/^(co|com|net|org|gov|gob|edu|ac|mil|or|ne)$/.test(l[l.length-2]))?l.slice(-3).join('.'):l.slice(-2).join('.');};
const hostOf=u=>{try{return new URL(u).hostname;}catch{return '';}};

// ---------------------------------------------------------------- 1.7.0: sign-in maps (helpers)
const hintOf=m=>{if(!m||!m.screen||!Array.isArray(m.screen.fields))return null;const f=r=>(m.screen.fields.find(x=>x.role===r)||{}).loc||null;
  return {user:f('user_id'),pw:f('password'),submit:m.screen.submit?m.screen.submit.loc:null};};
async function scanFrame(frame){
  if(HINT)for(const [k,loc] of Object.entries(HINT))if(loc)await frame.evaluate(SM.RESOLVE,{loc,token:'h-'+k}).catch(()=>null);
  const s=await frame.evaluate(SCAN);
  // 1.7.4 (N7): nothing to sign in with in the page's main frame as a script sees it, but the page holds closed shadow roots: read
  // again with them (a person sees the boxes inside; only a script outside the root cannot reach them).
  if(s&&!s.passwords&&!s.user&&!s.otp&&!s.pw_laid&&!s.pw_wait&&frame===frame.page().mainFrame()){
    const c=await closedRoots(frame.page()).catch(()=>null);
    if(c&&c.ids.length){const any=t=>t&&(t.passwords||t.user||t.otp||t.pw_laid||t.pw_wait);
      let t=await inClosed(frame.page(),SCAN).catch(()=>null);
      if(!any(t)&&await closedRoots(frame.page(),true).then(()=>true).catch(()=>false))t=await inClosed(frame.page(),SCAN).catch(()=>null);   // read the roots afresh once
      if(any(t))return t;}
  }
  return s;
}

// ---------------------------------------------------------------- 1.7.4 (N7): closed shadow roots
// A closed shadow root cannot be reached from a script in the page (host.shadowRoot is null), so a form built inside one was "no
// sign-in fields" (payroll-components, sandbox Nov 26). Chrome's own protocol lists every shadow root of the page with its kind
// (DOM.getDocument with pierce); each closed one of the MAIN frame is resolved to a reference held by this driver only (an object of
// the protocol session, never a property of the page), and the page's readers (SCAN, the box tests) are run with those roots
// as an argument. Boxes inside are used through `cbox` below: the same last look (SM.SEEN), a click at the point a person would
// click, the focus checked before a key, real key presses. Same rules as any other box; nothing else is read through it.
const CLOSED=new WeakMap();   // page -> {cdp, ids: objectIds of the closed roots, at}
async function closedRoots(page,force){
  let c=CLOSED.get(page);
  if(!c){c={cdp:await page.context().newCDPSession(page),ids:[],at:0};CLOSED.set(page,c);}
  if(!force&&Date.now()-c.at<700&&c.url===page.url())return c;
  c.url=page.url();
  c.at=Date.now();
  await c.cdp.send('Runtime.releaseObjectGroup',{objectGroup:'procurator_closed'}).catch(()=>{});c.ids=[];
  const {root}=await c.cdp.send('DOM.getDocument',{depth:-1,pierce:true});
  const found=[],walk=(n,d)=>{if(!n||d>400||found.length>=40)return;for(const r of n.shadowRoots||[]){if(r.shadowRootType==='closed')found.push(r.backendNodeId);walk(r,d+1);}
    for(const k of n.children||[])walk(k,d+1);};   // a frame's own document (contentDocument) is not entered: main frame only
  walk(root,0);
  for(const b of found){const r=await c.cdp.send('DOM.resolveNode',{backendNodeId:b,objectGroup:'procurator_closed'}).catch(()=>null);if(r&&r.object&&r.object.objectId)c.ids.push(r.object.objectId);}
  return c;
}
async function rootsArray(c){
  const r=await c.cdp.send('Runtime.callFunctionOn',{objectId:c.ids[0],functionDeclaration:'function(...rs){return rs.filter(r=>r.isConnected);}',arguments:c.ids.map(objectId=>({objectId})),objectGroup:'procurator_closed'});
  return r.result.objectId;
}
const protoErr=r=>{if(r.exceptionDetails){const e=new Error('page script failed');e.code='closed_root_read';throw e;}return r.result;};
// fn(roots, b) in the page's main world; the answer by value
async function inClosed(page,fn,b){
  const c=await closedRoots(page);if(!c.ids.length)return null;const arr=await rootsArray(c);
  const r=await c.cdp.send('Runtime.callFunctionOn',{objectId:arr,functionDeclaration:'function(b){return ('+fn.toString()+')(this,b);}',arguments:[{value:b===undefined?null:b}],returnByValue:true,awaitPromise:true,objectGroup:'procurator_closed'});
  return protoErr(r).value;
}
// The element marked `sel` inside a closed root (open roots inside it included), as a box with the parts of Playwright's API the
// driver uses. Every call finds the element again: a box that left the page is 'gone'.
const FIND_MARKED=function(roots,sel){const todo=[...roots],seen=new Set();while(todo.length){const r=todo.shift();if(seen.has(r))continue;seen.add(r);
  const e=r.querySelector(sel);if(e)return e;for(const h of r.querySelectorAll('*'))if(h.shadowRoot)todo.push(h.shadowRoot);}return null;};
function cbox(page,sel){
  const obj=async()=>{const c=await closedRoots(page);if(!c.ids.length)return null;const arr=await rootsArray(c);
    const r=protoErr(await c.cdp.send('Runtime.callFunctionOn',{objectId:arr,functionDeclaration:'function(s){return ('+FIND_MARKED.toString()+')(this,s);}',arguments:[{value:sel}],objectGroup:'procurator_closed'}));
    return r.subtype==='null'||!r.objectId?null:{c,id:r.objectId};};
  const self={closed:true,
    async evaluate(fn,arg){const o=await obj();if(!o){const e=new Error('the box left the page');e.code='gone';throw e;}
      const r=await o.c.cdp.send('Runtime.callFunctionOn',{objectId:o.id,functionDeclaration:'function(a){return ('+fn.toString()+')(this,a);}',arguments:[{value:arg===undefined?null:arg}],returnByValue:true,awaitPromise:true,objectGroup:'procurator_closed'});
      return protoErr(r).value;},
    async count(){return (await obj())?1:0;},
    async scrollIntoViewIfNeeded(){await self.evaluate(e=>{const r=e.getBoundingClientRect();if(r.top<0||r.left<0||r.bottom>innerHeight||r.right>innerWidth)e.scrollIntoView({block:'center',inline:'center',behavior:'instant'});});},
    async click(o){const r=await self.evaluate(e=>{const b=e.getBoundingClientRect();return {x:b.left,y:b.top,w:b.width,h:b.height};});
      const p=o&&o.position?o.position:{x:r.w/2,y:r.h/2};await page.mouse.click(r.x+p.x,r.y+p.y);},
    async isVisible(){return await self.evaluate(e=>{const r=e.getClientRects();return !!r.length&&getComputedStyle(e).visibility!=='hidden'&&getComputedStyle(e).display!=='none';}).catch(()=>false);},
    async isChecked(){return !!(await self.evaluate(e=>!!e.checked));},
    async check(){if(!(await self.isChecked()))await self.click();},
    // a tick box's own label, as another box (the label carries a mark set just now)
    async labelBox(){const ok=await self.evaluate(e=>{const l=[...(e.labels||[])].find(x=>{const r=x.getClientRects();return r.length&&r[0].width>4&&r[0].height>4;});if(!l)return false;l.setAttribute('data-procurator-vault','remember-label');return true;});
      return ok?cbox(page,'[data-procurator-vault="remember-label"]'):null;}};
  return self;
}
// The box SCAN marked: Playwright's locator when a script can reach it, else the closed-root box.
async function marked(frame,which){
  const sel='[data-procurator-vault="'+which+'"]',loc=frame.locator(sel).first();
  if(await loc.count().catch(()=>0))return loc;
  if(frame===frame.page().mainFrame()){const c=CLOSED.get(frame.page());if(c&&c.ids.length){const b=cbox(frame.page(),sel);if(await b.count().catch(()=>0))return b;}}
  return loc;
}
// One element for a map locator, on this page's own address (its same-origin frames included). Anything else: found 0 or > 1.
async function resolveLoc(page,loc,token){
  const here=originOf(page.url());let hit=null,n=0;
  for(const frame of page.frames()){
    if(originOf(frame.url())!==here)continue;
    const r=await frame.evaluate(SM.RESOLVE,{loc,token}).catch(()=>null);
    if(!r||!r.found)continue;n+=r.found;if(r.found===1&&!hit)hit={frame,info:r};
  }
  return n===1&&hit?hit:{frame:null,info:{found:n}};
}
async function waitLoc(page,loc,token,ms){const end=Date.now()+ms;let r;do{r=await resolveLoc(page,loc,token);if(r.info.found===1)return r;await sleep(300);}while(Date.now()<end);return r;}
// Follow the presses that lead to the form (a pop-up's "Login now", the "Welcome back" tab). Each must pass checkPress, and the
// page must stay on the saved website.
async function followPath(page,path,site){
  for(let i=0;i<path.length;i++){
    const r=await waitLoc(page,path[i].loc,'p'+i,8000);
    const why=SM.checkPress(r.info,'before');
    if(why)return {ok:false,reason:'map_mismatch',detail:why+' (press '+(i+1)+')'};
    if(!(await pressWith(page,r.frame.locator('[data-procurator-map="p'+i+'"]').first())))return {ok:false,reason:'map_mismatch',detail:'press_failed (press '+(i+1)+')'};
    if(siteOf(hostOf(page.url()))!==site)return {ok:false,reason:'sign_in_moved_to_other_site',origin:originOf(page.url())};
  }
  return {ok:true};
}
// Extra fields the site requires (an Institution list, a company ID): plain ones come with the map from the droplet, sealed ones
// (a PIN, a date of birth) from the owner's sealed login. Never into a password box. A list value must match one option.
const OPTION_PICK=(want)=>{const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  for(const e of deep('[data-procurator-nav="pick"]'))e.removeAttribute('data-procurator-nav');
  const n=t=>String(t||'').replace(/\s+/g,' ').trim().toLowerCase(),w=n(want);
  const box=e=>{const r=e.getClientRects();return r.length&&r[0].width>2&&r[0].height>2&&getComputedStyle(e).visibility!=='hidden';};
  const opts=deep('[role=option],.select2-results__option,li[id*="option" i]').filter(box);
  let hit=opts.filter(o=>n(o.innerText)===w);if(hit.length!==1)hit=opts.filter(o=>n(o.innerText).includes(w));
  if(hit.length!==1)return {count:hit.length,sample:hit.slice(0,8).map(o=>String(o.innerText||'').trim().slice(0,60))};
  hit[0].setAttribute('data-procurator-nav','pick');return {ok:true};};
async function fillExtras(page,fields,values,onlyEmpty){
  let i=0;const picked={};
  for(const f of fields){
    if(f.role!=='extra')continue;
    const v=values&&typeof values[f.name]==='string'?values[f.name]:'';
    if(!v){if(f.required!==false)return {ok:false,reason:'extra_value_missing',name:f.name};continue;}
    const tok='x'+(i++),r=await waitLoc(page,f.loc,tok,6000);
    const why=SM.checkField(r.info,'extra');
    if(why)return {ok:false,reason:'map_mismatch',detail:why+' ('+f.name+')'};
    if(onlyEmpty&&r.info.has_value)continue;
    const el=r.frame.locator('[data-procurator-map="'+tok+'"]').first();
    if(r.info.tag==='select'){
      // A native list (also the hidden one behind a search list such as Select2) is set by a script with input and change events:
      // keys cannot reach a hidden list. These events are not trusted (isTrusted false); ShiftLog's page accepts them.
      const res=await el.evaluate((e,want)=>{const n=t=>String(t||'').replace(/\s+/g,' ').trim().toLowerCase(),w=n(want),o=[...e.options].filter(x=>x.value!=='');
        let hit=o.filter(x=>n(x.text)===w||n(x.value)===w);if(hit.length!==1)hit=o.filter(x=>n(x.text).includes(w));
        if(hit.length!==1)return {ok:false,count:hit.length,sample:hit.slice(0,8).map(x=>x.text.trim().slice(0,60))};
        e.value=hit[0].value;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));
        try{if(window.jQuery)window.jQuery(e).trigger('change.select2');}catch(_){}
        return {ok:true,picked:hit[0].text.trim().slice(0,80)};},v).catch(()=>({ok:false,count:0,sample:[]}));
      if(!res.ok)return {ok:false,reason:res.count?'extra_value_ambiguous':'extra_value_not_found',name:f.name,sample:res.sample};
      if(!f.secret)picked[f.name]=res.picked;
    }else if(r.info.type==='checkbox'){if(/^(1|true|yes|on|checked)$/i.test(SM.es(v)))await tick(el);}
    else if(r.info.role==='combobox'){
      await el.click({timeout:5000,...(await look(page,el))});await page.keyboard.type(v,{delay:KEY_DELAY});   // 1.7.1: key by key; no Tab (it would close the list). 1.7.3: only a box a person could see
      let pick={count:0,sample:[]};for(let k=0;k<12;k++){await sleep(300);pick=await page.evaluate(OPTION_PICK,v).catch(()=>pick);if(pick.ok)break;}
      if(!pick.ok)return {ok:false,reason:pick.count?'extra_value_ambiguous':'extra_value_not_found',name:f.name,sample:pick.sample};
      await page.locator('[data-procurator-nav="pick"]').first().click({timeout:4000});
    }else{await enter(page,el,v);}   // 1.7.1: as a person types (see enter)
  }
  return {ok:true,picked};
}
// What the sign-in agent may see: the page outline (masked; never a value) and, when asked, a picture with every box's text hidden
// and the owner's user ID blanked wherever the page shows it.
async function outlineOf(page,user){return await page.evaluate(SM.OUTLINE,{mask:user||''}).catch(()=>null);}
async function maskedShot(page,user){
  const undo=await page.evaluate(u=>{const keep=[];const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
    for(const e of deep('input,textarea')){keep.push([e,e.style.color,e.style.webkitTextSecurity]);e.style.color='transparent';e.style.webkitTextSecurity='disc';}
    if(u&&u.length>=3){const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;const low=u.toLowerCase();
      while((t=w.nextNode())){if(t.nodeValue&&t.nodeValue.toLowerCase().includes(low)){keep.push([t,t.nodeValue]);t.nodeValue=t.nodeValue.replace(new RegExp(u.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'gi'),'•••');}}}
    window.__procuratorMask=keep;return keep.length;},user||'').catch(()=>-1);
  let shot='';try{shot=(await page.screenshot({type:'jpeg',quality:55,timeout:8000})).toString('base64');}catch{}
  await page.evaluate(()=>{for(const k of (window.__procuratorMask||[])){if(k.length===3){k[0].style.color=k[1];k[0].style.webkitTextSecurity=k[2];}else k[0].nodeValue=k[1];}delete window.__procuratorMask;}).catch(()=>{});
  return undo<0?'':shot;
}
// After a step, is this signed in or another screen of the sign-in (a choice, an extra box, a notice with Continue)?
// 1.7.9 (Nov 27, Lakeview via MyChart Central; Nov 26, Verizon): a screen that asks where a one-time code goes. Read on a sealed
// address only, in the page or a frame of the same address. Its ways are marked by SM.CODE_CHOOSER; nothing is pressed here.
async function codeChooser(page,origins,rp,keep,peek){
  if(!okOrigin(originOf(page.url()),origins,rp))return null;
  let asked=false;
  for(const frame of page.frames()){if(originOf(frame.url())!==originOf(page.url()))continue;
    let c=await frame.evaluate(SM.CODE_CHOOSER).catch(()=>null);
    // 1.7.12: a drawn dropdown shows its choices only while open. It is opened to be read (which sends nothing) and closed again
    // by the same press; pass keep to leave it open for the choice that follows.
    if(c&&c.open&&!c.ways.length&&!peek){
      const dd=frame.locator('[data-procurator-choice-open]').first();
      try{await dd.click({timeout:3000});await sleep(450);c=await frame.evaluate(SM.CODE_CHOOSER).catch(()=>null);
        if(!keep&&c){const still=await frame.locator('[data-procurator-choice-open]').first().getAttribute('aria-expanded').catch(()=>null);
          if(still!=='false')await frame.locator('[data-procurator-choice-open]').first().click({timeout:2000}).catch(()=>{});await sleep(200);}
      }catch{c=null;}
    }
    if(peek){if(c&&(c.open||(c.ways&&c.ways.length)))return {...c,frame};continue;}
    if(c&&c.ways&&c.ways.length)return {...c,frame};
    if(c&&c.asks)asked=true;}
  return asked?{asks:true,ways:[]}:null;
}
// 1.7.13: when a screen asks how to verify and no way was read, what it is made of goes to this machine's log (structure only)
const ASKS_CODE=SM.withWords(()=>{const t=String((document.body&&document.body.innerText)||'').slice(0,5000);return [t,es(t)].some(x=>/verif|send (the |a |your )?(one.?time |security )?code|receive (the |a |your )?code/i.test(x));});
async function chooserDiag(page){
  const asks=await page.evaluate(ASKS_CODE).catch(()=>false);
  return asks?String(await page.evaluate(SM.CHOOSER_DIAG).catch(()=>'')||''):'';
}
// 1.7.18: after the password box went away, wait for the page to settle; stop at once when a screen that asks shows.
async function settleAfterPassword(page,origins,rp,ms){
  const t0=Date.now(),end=t0+ms;let last='',since=t0;
  while(Date.now()<end){
    const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
    if(st&&!st.busy&&(st.consent||st.waiting))return 'asks';
    if(await codeChooser(page,origins,rp,false,true).catch(()=>null))return 'asks';
    const txt=await page.evaluate(()=>String((document.body&&document.body.innerText)||'').length).catch(()=>-1);
    const sig=[page.url(),txt,st?[st.inputs,st.choices,st.primary,st.signout,st.busy,st.waiting].join(','):'-'].join('|');
    if(sig!==last){last=sig;since=Date.now();}
    else if(st&&!st.busy&&Date.now()-since>=3000&&Date.now()-t0>=Math.min(6000,ms))return 'calm';
    await sleep(400);
  }
  return 'time';
}
async function looksLikeAnotherStep(page){
  const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
  if(!st||st.signout)return false;
  if(st.consent)return true;   // 1.7.2: a consent screen (Allow / Deny) after the password is another step, never "signed in"
  if(st.waiting||st.busy)return true;   // 1.7.4 (F1, N5): an approval on the phone, "Is this your device?", a spinner that stayed
  // boxes or choices with a button to go on, or a notice on a sign-in address with only a button (Continue / Not now)
  return ((st.inputs>0||st.choices>0)&&(!!st.primary||st.loginish))||(st.loginish&&!!st.primary);
}
async function unknownScreen(page,user,where,typed){
  return {status:'unknown_screen',reason:where,typed:!!typed,cleared:true,outline:await outlineOf(page,user),shot:await maskedShot(page,user)};
}
// 1.7.4 (N7): password boxes holding something inside the closed roots: counted, or (empty=true) emptied and counted again.
const PW_IN_CLOSED=function(roots,empty){let k=0;const todo=[...roots],seen=new Set();while(todo.length){const r=todo.shift();if(seen.has(r))continue;seen.add(r);
  for(const e of r.querySelectorAll('input[type=password]')){if(empty&&e.value){e.value='';e.dispatchEvent(new Event('input',{bubbles:true,composed:true}));}if(e.value)k++;}
  for(const h of r.querySelectorAll('*'))if(h.shadowRoot)todo.push(h.shadowRoot);}return k;};
async function anyPasswordTyped(page){
  for(const frame of page.frames()){const n=await frame.evaluate(()=>{let k=0;const roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll('input[type=password]'))if(e.value)k++;for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return k;}).catch(()=>0);if(n)return true;}
  if(CLOSED.has(page)&&await inClosed(page,PW_IN_CLOSED,false).catch(()=>0))return true;   // 1.7.4 (N7)
  return false;
}

async function scan(page,origins,rp){
  const url=page.url(),origin=originOf(url);
  if(!okOrigin(origin,origins,rp))return {ok:false,reason:'wrong_address',origin};
  if(!(url.startsWith('https://')||TEST.has(origin)))return {ok:false,reason:'not_https',origin};
  let found=null,foreign=false,laid=false,wait=false,covered='',said='';
  for(const frame of page.frames()){
    const same=originOf(frame.url())===origin;
    if(!same){
      if(frame!==page.mainFrame()&&await frame.evaluate(()=>!!document.querySelector('input[type=password]')).catch(()=>false))foreign=true;
      continue;
    }
    const s=await scanFrame(frame).catch(()=>null);
    if(!s)continue;
    if(s.pw_laid)laid=true;if(s.pw_wait)wait=true;if(s.covered&&!covered)covered=s.covered_by||'other';if(s.said&&!said)said=s.said;   // 1.7.3
    if(s.passwords||s.user||s.otp){
      if(found&&(found.s.passwords&&s.passwords))return {ok:false,reason:'several_password_fields',origin};
      if(!found||s.passwords)found={frame,s};
    }
  }
  if(!found)return {ok:false,reason:foreign?'cross_origin_frame':'no_sign_in_fields',origin,laid,wait,covered,said};
  const s=found.s;
  if(s.passwords>1)return {ok:false,reason:'several_password_fields',origin};
  if(s.new_password)return {ok:false,reason:'new_password_form',origin};
  for(const a of [s.pw_action,s.user_action])if(a&&!okOrigin(a,origins,rp))return {ok:false,reason:'form_posts_elsewhere',origin};
  const step=s.passwords===1?'password':s.otp?'code':s.user?'username':'';
  if(!step)return {ok:false,reason:'no_sign_in_fields',origin,laid,wait,covered,said};
  // 1.7.5 (H1): the form's button is held, and a person sees an "I am human" box (in the page or in a frame of any address)
  if(s.submit&&!s.submit_enabled&&!s.widget&&await checkSeen(page).catch(()=>'')){s.widget=true;s.gate=true;}
  // 1.9.6: and a check box that only the browser's frame list shows (a frame in a closed shadow root), or one known not to be passed
  if(!s.gate&&page.frames().length>1){const g=await gateCheck(page,{frame:found.frame,s},false).catch(()=>null);if(g){s.widget=true;s.gate=true;s.check=seenOf(g);}}
  return {ok:true,origin,step,frame:found.frame,s,laid,wait};
}

// The browser's own verdict on the connection. A certificate problem (also one waved through by a start-up flag) is "insecure".
async function secure(page){
  if(!page.url().startsWith('https://'))return true;
  try{
    const cdp=await page.context().newCDPSession(page);
    const state=await new Promise(resolve=>{const t=setTimeout(()=>resolve('unknown'),2500);
      cdp.on('Security.visibleSecurityStateChanged',e=>{clearTimeout(t);resolve(e.visibleSecurityState);});cdp.send('Security.enable').catch(()=>{clearTimeout(t);resolve('unknown');});});
    await cdp.detach().catch(()=>{});
    if(state==='unknown')return true;
    const cert=state.certificateSecurityState;
    if(state.securityState==='insecure'||state.securityState==='insecure-broken')return false;
    if(cert&&cert.certificateHasWeakSignature)return false;
    if(cert&&cert.certificateNetworkError)return false;
    return true;
  }catch{return true;}
}

async function settle(page,origins,ms,rp){
  // Wait for sign-in fields to appear (pages build their form with script), at most ms.
  const end=Date.now()+ms;let last={ok:false,reason:'no_sign_in_fields'};
  while(Date.now()<end){
    last=await scan(page,origins,rp).catch(()=>({ok:false,reason:'page_changed'}));
    if(last.ok||['wrong_address','not_https','several_password_fields','new_password_form','form_posts_elsewhere'].includes(last.reason))return last;
    await sleep(300);
  }
  return last;
}


// 1.6.1: press the control NAV / PICK_PASSWORD / AFTER marked. A sign-in button that opens a new tab is followed in this tab
// (the vault works in one tab only) and the new tab is closed.
async function pressMarked(page){return pressWith(page,page.locator('[data-procurator-nav="go"]').first());}
async function pressWith(page,target){
  const ctx=page.context(),opened=[],on=p=>opened.push(p);ctx.on('page',on);
  try{await target.click({timeout:5000});}
  catch{ctx.off('page',on);return false;}
  await page.waitForLoadState('domcontentloaded',{timeout:8000}).catch(()=>{});await sleep(900);
  ctx.off('page',on);
  for(const t of opened){
    await t.waitForLoadState('domcontentloaded',{timeout:8000}).catch(()=>{});const u=t.url();await t.close().catch(()=>{});
    if(/^https?:/.test(u))await page.goto(u,{waitUntil:'domcontentloaded',timeout:20000}).catch(()=>{});
  }
  return true;
}

// 1.6.1: from wherever the saved address opens to the sign-in form, in at most five presses (pop-up, sign-in tab, Sign in button...).
// Stops, without typing, when the form is on an address that is not saved with this login (the owner adds it), when the site
// moved to another website, when the page is already signed in, when the site refuses automated access, or when the only form
// creates an account.
// 1.7.3: when the only sign-in boxes are under something (SAP Concur's cookie notice lies over the user box), a cookie notice gets
// its reject answer, once; if the boxes are still covered the stop says so (sign_in_box_covered) instead of "no sign-in form".
async function findForm(page,origins,ms,site){
  const pressed=[];let uncovered=false;
  let s=await settle(page,origins,ms);
  for(let hop=0;;hop++){
    if(s.ok&&!s.s.signup)return {...s,pressed};
    if(!s.ok&&s.reason==='no_sign_in_fields'&&s.covered&&!uncovered){uncovered=true;
      if(await dismissConsent(page)){pressed.push('consent');s=await settle(page,origins,4000);continue;}}
    if(!s.ok&&['not_https','several_password_fields','new_password_form','form_posts_elsewhere','cross_origin_frame'].includes(s.reason))return {...s,pressed};
    const origin=originOf(page.url());let want=s.ok&&s.s.signup?'tab':'';
    // 1.7.2: a whole-page human check on this website (also on another of its addresses, e.g. identity.walmart.com/blocked).
    if(!s.ok&&siteOf(hostOf(page.url()))===site){const w=await wallState(page,4000);
      if(w==='stays')return {ok:false,reason:WALL_REASON,origin,pressed};
      if(w==='passed'&&hop<5){s=await settle(page,origins,6000);continue;}}
    // 1.7.4 (N2, sandbox Nov 26): on an address not saved with the login nothing is pressed, not even the sign-in tab of a page that
    // opens on "create account": before, the tab was pressed there and only then did the run stop.
    if(!s.ok&&s.reason==='wrong_address'){
      if(siteOf(hostOf(page.url()))!==site)return {ok:false,reason:'sign_in_moved_to_other_site',origin,pressed};
      const here=await scan(page,[origin]).catch(()=>null);
      return {ok:false,reason:here&&here.ok?'sign_in_on_other_address':'wrong_address',origin,pressed};
    }
    if(hop>=5)break;
    const nav=await page.evaluate(NAV,want).catch(()=>null);
    if(!nav)break;
    if(nav.blocked)return {ok:false,reason:'site_blocks_automation',origin,pressed};
    if(nav.signed_in)return {ok:false,reason:'already_signed_in',origin,pressed};
    if(!nav.go)break;
    const key=nav.go+':'+nav.label;
    if(pressed.filter(x=>x===key).length>=2)break;   // pressed twice and nothing changed
    pressed.push(key);
    if(!(await pressMarked(page)))break;
    s=await settle(page,origins,6000);
  }
  if(s.ok&&s.s.signup)return {ok:false,reason:'sign_up_form_only',origin:s.origin,pressed};
  if(!s.ok&&s.reason==='no_sign_in_fields'&&s.covered)return {ok:false,reason:'sign_in_box_covered',origin:s.origin,pressed};
  return {...s,pressed};
}

// 1.6.1: the form's own button, once it can be pressed (Home Depot's Continue waits for the typing, ALDI's Login for its "I am
// human" box). Enter only when the form has no recognisable button. 'gate' = a visible human check still holds the button.
// 1.7.1: a click the page does not let through (a cookie banner over the button) gets the banner's reject answer once; Enter, for a
// form with no button, goes back into the last box typed into first (after Tab the focus may sit on a link such as "Forgot password").
async function pressSubmit(frame,page,wait){
  const end=Date.now()+wait;let consent=false;
  for(;;){
    const st=await scanFrame(frame).catch(()=>null);
    if(st&&st.submit&&st.submit_enabled){
      try{await (await marked(frame,'submit')).click({timeout:5000});return 'clicked';}
      catch{if(!consent){consent=true;await dismissConsent(page);}}
    }
    if(!st||!st.submit){
      if(LAST){await LAST.click({timeout:3000}).catch(()=>{});if(!(await focused(LAST)))return 'disabled';}
      await page.keyboard.press('Enter').catch(()=>{});return 'enter';}
    // 1.9.6: and a check the browser's frame list shows (a box in a closed shadow root) that is not passed
    if(Date.now()>end)return st.widget||await checkSeen(page).catch(()=>'')||await gateCheck(page,{frame,s:st},false).catch(()=>null)?'gate':'disabled';
    await sleep(500);
  }
}

// 1.6.1: past "Stay signed in?" (the owner's choice) and optional prompts (add a passkey, secure your account: Not now).
async function afterSignin(page,prefs){
  for(let i=0;i<2;i++){
    await sleep(800);
    const k=await page.evaluate(AFTER,{keep:!!(prefs&&prefs.keep_signed_in),trust:!!(prefs&&prefs.remember_device)}).catch(()=>'');
    if(!k)return;
    await pressMarked(page);
  }
}

// 1.7.1 (Nov 24, ALDI live test): typed as a person types. insertText put the whole value in at once with a single input event
// and left the cursor in the box, so a form that records a box's value only when the box is left (ALDI's Salesforce boxes) kept
// its own copy empty and never enabled Login. Now: click into the box, check that it really holds the focus (keys go wherever the
// focus is), empty it with keys, type key by key (keydown, input, keyup for each character), then Tab out (blur, change). All of it
// is real input sent through Chrome (isTrusted), none of it a script. The fixed short pause between keys only lets the page keep up.
const KEY_DELAY=20;
let START_USED='saved';   // 1.9.6: which start the page was opened from (saved / no_query / home; open_page: `here`)
let LAST=null;   // the last box typed into (pressSubmit goes back to it before Enter)
// 1.7.4: from the box up through each root it sits in (closed ones too): the box is the focused element of its root, its root's host
// that of the next one, up to the document.
async function focused(box){return await box.evaluate(e=>{let n=e;for(let i=0;i<30;i++){const r=n.getRootNode();if(r.activeElement!==n)return false;if(r===n.ownerDocument)return true;n=r.host;if(!n)return false;}return false;}).catch(()=>false);}
// 1.7.3: the last look before a box is used. The box is brought into view and SM.SEEN is asked again, now with a click point to
// test. A form still fading or sliding in gets a second look; a cookie notice over the box gets its reject answer once. A box no
// person could see or click gets no click and no key (sign_in_box_hidden): nothing was typed, so it is not a failed try.
async function look(page,box){
  const once=async()=>{await box.scrollIntoViewIfNeeded({timeout:3000}).catch(()=>{});return await box.evaluate(SM.SEEN,{}).catch(()=>({ok:false,why:'gone'}));};
  let v=await once();
  if(!v.ok||v.unsure){await sleep(400);v=await once();}
  if(!v.ok&&v.why==='covered'&&await dismissConsent(page)){await sleep(300);v=await once();}
  if(!v.ok||v.unsure){const e=new Error('a box is not where a person could see and click it ('+(v.ok?'off_page':v.why)+')');e.code='sign_in_box_hidden';throw e;}
  // a point on the box's own label: the click is sent to that point as it is (Playwright would wait for the label to move away)
  return {position:{x:v.x,y:v.y},...(v.via==='label'?{force:true}:{})};
}
// A tick box: by itself when a person can see it, by its label when the site drew its own over an invisible real one.
const TICK=SM.withSeen((e)=>e.checked?'on':e.disabled?'':seen(e).ok?'self':'label');
const TICK_LABEL=(e)=>[...(e.labels||[])].find(l=>{const r=l.getClientRects();return r.length&&r[0].width>4&&r[0].height>4&&getComputedStyle(l).visibility!=='hidden';})||null;
// 1.7.10 (sandbox batch 9, a code screen with "Remember this device" ticked by the site; Verizon's "Remember verification on this
// device" chosen by the site): on the screen where the code is chosen or typed, a remember-this-device choice follows the owner's
// saved choice, never the site's. A tick box is set to it; of a pair of round choices (remember / don't remember) the one that matches
// is selected. Marks what must change (data-procurator-trust="on|off|pick") and the label it can be pressed by; changes nothing itself.
const TRUST_MARK=SM.withWords((want)=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  for(const e of deep('[data-procurator-trust],[data-procurator-trust-label]')){e.removeAttribute('data-procurator-trust');e.removeAttribute('data-procurator-trust-label');}
  const shown=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>2&&r[0].height>2;};
  const labelOf=e=>{let l=(e.labels&&e.labels[0])||e.closest('label');if(!l&&e.id){const r=e.getRootNode();l=r.querySelector&&r.querySelector('label[for="'+CSS.escape(e.id)+'"]');}return l||null;};
  const text=e=>{const l=labelOf(e);return es(String((l&&l.innerText)||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim());};
  const TRUST=/remember (this |my )?(device|browser|computer)|remember (verification|me) on this (device|browser|computer)|trust this (device|browser|computer)|don.?t (ask|verify) (me )?(again|on this)|skip (verification|this step) .{0,25}(device|browser)|keep (me )?(verified|signed in) on this (device|browser)/i;
  const NO=/\b(don.?t|do not|never|not)\b/i;
  let n=0;
  const mark=(e,how)=>{e.setAttribute('data-procurator-trust',how);const l=labelOf(e);if(l)l.setAttribute('data-procurator-trust-label',how);n++;};
  for(const e of deep('input[type=checkbox],[role=checkbox],[role=switch]')){const t=text(e);if(!TRUST.test(t)||NO.test(t))continue;
    const l=labelOf(e);if(!shown(e)&&!(l&&shown(l)))continue;
    const on=e.checked===true||e.getAttribute('aria-checked')==='true';if(on!==!!want)mark(e,want?'on':'off');}
  const radios=deep('input[type=radio],[role=radio]').filter(e=>{const l=labelOf(e);return (shown(e)||(l&&shown(l)))&&/remember|trust/i.test(text(e))&&/device|browser|computer/i.test(text(e));});
  if(radios.length>=2){const yes=radios.find(e=>!NO.test(text(e))),no=radios.find(e=>NO.test(text(e)));const pick=want?yes:no;
    if(pick&&!(pick.checked===true||pick.getAttribute('aria-checked')==='true'))mark(pick,'pick');}
  return n;
});
// 1.7.10 (sandbox batch 9: a shared identity site that, after the password, lists organisations, or takes 6 s to send the visitor
// back): the password (or code) went in on an address that is not the login's first one, the identity site of a hop. Until the
// page moves away from it, or shows a Sign out, the visitor is not signed in. Waits up to ms; false = still there.
async function cameBack(page,away,ms){
  const end=Date.now()+ms;
  for(;;){const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
    if(st&&st.signout&&!st.busy)return true;
    if(originOf(page.url())!==away&&st&&!st.busy)return true;
    if(Date.now()>end)return false;await sleep(400);}
}
let PW_ORIGIN='';
async function applyTrust(frame,want){
  const n=await frame.evaluate(TRUST_MARK,!!want).catch(()=>0);if(!n)return true;
  let ok=true;
  for(const how of ['on','off','pick']){const el=frame.locator('[data-procurator-trust="'+how+'"]').first();if(!(await el.count().catch(()=>0)))continue;
    const target=how!=='off';let done=false;
    try{if(how==='pick')await el.check({timeout:2500});else await el.setChecked(target,{timeout:2500});done=true;}catch{}
    if(!done){try{await frame.locator('[data-procurator-trust-label="'+how+'"]').first().click({timeout:3000,position:{x:6,y:6}});}catch{}}
    const now=await el.evaluate(e=>e.checked===true||e.getAttribute('aria-checked')==='true').catch(()=>null);
    if(now!==target)ok=false;}
  return ok;
}
async function tick(box){
  try{const how=await box.evaluate(TICK);
    if(how==='self')await box.check({timeout:3000});
    // at the label's top left corner, where the drawn box is, and away from any link in its text ("I agree to the Terms")
    else if(how==='label'&&box.closed){const l=await box.labelBox();if(l)await l.click({position:{x:6,y:6}});}   // 1.7.4: in a closed root
    else if(how==='label'){const l=(await box.evaluateHandle(TICK_LABEL)).asElement();if(l)await l.click({timeout:3000,position:{x:6,y:6}});}
    return await box.isChecked().catch(()=>false);
  }catch{return false;}
}
async function enter(page,box,text,leave=true){
  await box.click({timeout:6000,...(await look(page,box))});
  if(!(await focused(box))){const e=new Error('the box did not take the focus');e.code='not_typed_as_expected';throw e;}
  await page.keyboard.press('ControlOrMeta+A');await page.keyboard.press('Backspace');
  await page.keyboard.type(String(text),{delay:KEY_DELAY});
  LAST=box;
  if(leave)await page.keyboard.press('Tab');
}
async function type(frame,page,which,text){
  const box=await marked(frame,which);   // 1.7.4: a box in a closed root too
  await enter(page,box,text);
  await box.evaluate(e=>e.setAttribute('data-procurator-typed','1')).catch(()=>{});   // 1.7.4 (N6): which boxes this run typed into
  return box;
}
// 1.7.1: PROCURATOR's Chrome sits behind the owner's windows, so its page does not hold the window's focus (document.hasFocus() is
// false) and some forms and checks act differently. Chrome's focus emulation makes this one tab act as the focused one while the
// driver works in it; it ends when the driver disconnects. PROCURATOR_VAULT_FOCUS=0 turns it off.
async function focusTab(page){if(process.env.PROCURATOR_VAULT_FOCUS==='0')return;try{const s=await page.context().newCDPSession(page);await s.send('Emulation.setFocusEmulationEnabled',{enabled:true});}catch{}}
// 1.7.1 (Nov 24, ALDI live test): a cookie banner across the page (not a pop-up in front of the form) can cover the form's button.
// Its privacy-preserving answer is pressed: reject non-essential, necessary only. Never "accept all", never preferences, and only
// a button whose surroundings speak of cookies or tracking.
const CONSENT=SM.withWords(()=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  for(const e of deep('[data-procurator-nav]'))e.removeAttribute('data-procurator-nav');
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0.01&&r[0].width>2&&r[0].height>2;};
  const label=e=>String(e.innerText||e.value||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim().slice(0,80);
  const NO=/^(reject|decline|refuse|deny)( all)?( non-?essential| optional| non-?necessary| additional| unnecessary)?( cookies)?$|^(use |allow |accept )?(only )?(strictly )?(necessary|essential|required)( cookies)?( only)?$|^continue without accepting$/i;
  const ABOUT=/cookie|consent|tracking technolog|privacy (choices|preferences|settings)/i;
  for(const b of deep('button,[role=button],a,input[type=button],input[type=submit]').filter(e=>box(e)&&!e.disabled&&NO.test(es(label(e))))){
    const f=b.closest('form');if(f&&f.querySelector('input[type=password]'))continue;
    let n=b,ok=false;
    for(let i=0;i<8&&n;i++){const t=String(n.innerText||'');if(t.length>40&&(ABOUT.test(t)||ABOUT.test(es(t.slice(0,4000))))){ok=true;break;}n=n.parentElement||(n.getRootNode&&n.getRootNode().host)||null;}
    if(!ok)continue;
    b.setAttribute('data-procurator-nav','go');return label(b).slice(0,40);
  }
  return '';
});
async function dismissConsent(page){const l=await page.evaluate(CONSENT).catch(()=>'');return l?await pressMarked(page):false;}

// 1.7.3: the stop for a box nobody could see or click. No key went into THAT box; if no password is anywhere on the page either,
// nothing was typed and the page is left as it is (refused, not a failed try). Otherwise the boxes are emptied as after any failure.
async function hiddenBox(page,origins){
  if(!(await anyPasswordTyped(page).catch(()=>true)))return {status:'refused',reason:'sign_in_box_hidden',typed:false};
  return {status:'failed',reason:'sign_in_box_hidden',typed:true,cleared:await clearPassword(page,origins).catch(()=>false)};
}
async function clearPassword(page,origins){
  // Empty every password field we may have typed in, and confirm it. True only when none holds anything.
  // 1.7.1: with keys first, as a person would (select, delete, Tab out), so the page's own copy of the value empties too; then the
  // script below empties whatever is left and counts. Last, the tab leaves the page: no copy of the password stays in its memory.
  let clean=true;
  for(const frame of page.frames()){
    const boxes=frame.locator('input[type=password]');const k=Math.min(await boxes.count().catch(()=>0),4);
    for(let i=0;i<k;i++){const b=boxes.nth(i);
      try{if(!(await b.isVisible())||!(await b.inputValue({timeout:1000})))continue;
        await b.click({timeout:1500});if(await focused(b)){await page.keyboard.press('ControlOrMeta+A');await page.keyboard.press('Backspace');await page.keyboard.press('Tab');}}catch{}}
    const n=await frame.evaluate(()=>{const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
      let left=0;for(const e of deep('input[type=password]')){e.focus();e.value='';e.dispatchEvent(new Event('input',{bubbles:true}));if(e.value.length)left++;}return left;}).catch(()=>-1);
    if(n!==0)clean=false;
  }
  // 1.7.4 (N7): a password box in a closed root: with keys as above when it holds the focus, then emptied and counted
  if(CLOSED.has(page)){const b=cbox(page,'input[type=password]');
    try{if(await b.count()&&await b.evaluate(e=>e.value.length>0)){await b.click();if(await focused(b)){await page.keyboard.press('ControlOrMeta+A');await page.keyboard.press('Backspace');await page.keyboard.press('Tab');}}}catch{}
    const left=await inClosed(page,PW_IN_CLOSED,true).catch(()=>-1);if(left!==0&&left!==null)clean=false;}
  await page.goto('about:blank',{timeout:8000}).catch(()=>{});
  return clean;
}

// 1.7.2: after a failed sign-in the password box is emptied and the tab blanked (clearPassword). The one exception is a whole-page
// human check with no password box left anywhere on it: there is nothing to clear, and the page stays open so the owner can pass
// the check (at the computer today, through the stream later). Says whether nothing readable is left.
async function leave(page,origins,out){
  if(out&&out.reason===WALL_REASON&&!(await anyPasswordTyped(page)))return true;
  return await clearPassword(page,origins);
}
// 1.7.4 (F2): site_had_a_problem = an error that does not name the user ID or password ("Something went wrong"); not a try.
// 1.7.5 (F3): site_wants_email_approval = the site wants this sign-in approved from a link it e-mailed; not a try.
const SAID={wrong:'site_rejected_user_id_or_password',locked:'site_says_account_locked',human_check:'site_wants_human_check',site_error:'site_had_a_problem',email_approval:'site_wants_email_approval'};
// 1.6.1: a challenge in front of the person (an image grid, a press-and-hold, a puzzle), read from the visible frames: not a small
// background badge (Home Depot's invisible reCAPTCHA) and not the "I am human" box that only holds the button (gate, in SCAN).
const CHALLENGE=()=>{const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  return deep('iframe').some(f=>{const r=f.getBoundingClientRect(),st=getComputedStyle(f);return st.visibility!=='hidden'&&st.display!=='none'&&r.width>=250&&r.height>=200&&
    /recaptcha\/api2\/bframe|recaptcha\/enterprise\/bframe|hcaptcha\.com\/captcha|newassets\.hcaptcha|arkoselabs|funcaptcha|captcha-delivery|geo\.captcha|px-cloud|perimeterx|challenges\.cloudflare\.com/.test(f.src||'');});};
// 1.7.5 (H1-H4, sandbox batch 6: 13 of 29 cases). Until now a human check was known by its maker: the address of a large check
// service's frame, or that service's words. A check drawn by anyone else was not seen: a picture grid, a slider or a game in a
// dialog over the form ended still_on_sign_in_page (a TRY: three of them lock a login), the same puzzle as a whole page read as
// signed in, and an "I am human" box holding the button was an unexplained disabled button. Now a check is also known by what a
// person sees. PUZZLE runs in one frame (any address; it returns two yes/no answers and nothing of the page): tick = a visible,
// unticked box whose own label says "I am human / I'm not a robot / verify you are human"; puzzle = puzzle instructions in a
// dialog, in a frame of their own, or on a page with no sign-in box. A line such as "protected by a check service" is neither.
// The vault still never ticks, drags, holds or solves anything: it names the check and stops, and it is never a try.
const PUZZLE=SM.withWords(()=>{
  const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0.01&&r[0].width>2&&r[0].height>2;};
  const txt=e=>String(e&&e.innerText||'').replace(/\s+/g,' ').trim();
  const TICKW=/\bi(['\u2019]m| am) (a )?human\b|\bi(['\u2019]m| am) not a robot\b|verify (that )?you(['\u2019]re| are) (a )?human|confirm (that )?you(['\u2019]re| are) (a |not a )?(human|robot)|prove (that )?you(['\u2019]re| are) (a )?human/i;
  const PUZZW=/select all (the )?(squares|images|tiles|pictures|boxes|photos)|(click|tap) (on )?(all|each|every) (of the )?(squares|images|tiles|pictures|photos)|drag the (slider|piece|puzzle|handle|arrow)|slide (to|the) (verify|unlock|complete|fit|right|piece|puzzle)|fit the (puzzle )?piece|puzzle piece|pick the (image|picture|object|animal)|correct way up|rotate the (image|picture|object|animal)|press (and|&) hold|solve (the|this) (puzzle|captcha|challenge)|complete the (puzzle|captcha|challenge)/i;
  const on=e=>e.checked===true||e.getAttribute('aria-checked')==='true';
  const lab=e=>[...(e.labels||[])].map(txt).join(' ')+' '+(e.getAttribute('aria-label')||'')+' '+txt(e)+' '+txt(e.closest('label'));
  const tick=deep('input[type=checkbox],[role=checkbox]').some(e=>(box(e)||[...(e.labels||[])].some(box))&&!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&!on(e)&&TICKW.test(es(lab(e).slice(0,300))));
  // text inside shadow roots too (a check built from components shows none of its words in the document's own text)
  const shadowText=()=>{const out=[],roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const h of r.querySelectorAll('*'))if(h.shadowRoot){for(const c of h.shadowRoot.children)if(c.tagName!=='STYLE'&&c.tagName!=='SCRIPT')out.push(c.innerText||'');walk(h.shadowRoot);}};walk(document);return out.join(' ');};
  const body=(txt(document.body)+' '+shadowText()).replace(/\s+/g,' ').trim().slice(0,4000);
  const name=e=>(txt(e)+' '+(e.getAttribute('aria-label')||'')+' '+(e.getAttribute('title')||'')).slice(0,3000);
  const inDialog=deep('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]').some(d=>box(d)&&PUZZW.test(es(name(d))));
  const framed=window!==window.top;
  const fields=deep('input[type=password],input[type=email],input[autocomplete~=username]').some(box);
  return {tick,puzzle:inDialog||(PUZZW.test(es(body))&&body.length<1500&&(framed||!fields))};
});
// '' | 'tick' | 'puzzle', over the page and every frame a person can see in it (a frame smaller than a button is not a check)
async function checkSeen(page){
  let kind='';
  for(const f of page.frames()){
    if(f!==page.mainFrame()){const el=await f.frameElement().catch(()=>null),b=el&&await el.boundingBox().catch(()=>null);
      if(!b||b.width<120||b.height<30||!(await el.isVisible().catch(()=>false)))continue;}
    const r=await f.evaluate(PUZZLE).catch(()=>null);if(!r)continue;
    if(r.puzzle)return 'puzzle';if(r.tick)kind='tick';
  }
  return kind;
}
// before = what checkSeen said before the form was sent: a tick box that was already there and did not hold the button is not news
const humanCheck=async(page,before)=>{if(await page.evaluate(CHALLENGE).catch(()=>false))return true;const k=await checkSeen(page);return k==='puzzle'||(k==='tick'&&before!=='tick');};
// ---------------------------------------------------------------- 1.9.6: the check map (Dec 25, 2026)
// 106 sign-in pages were read that day after an expert site's sign-in was refused three times as a "human check page": its "I'm not
// a robot" box sat in the email form, and Google's button, a form of its own, did not need it. Three things follow.
// (1) One reading of the human checks on a page, taken from the BROWSER's frame list and not from the page's tree. A check service's
//     box that keeps its frame in a closed shadow root (five of the seven boxes seen that day) has no frame in the tree at all.
//     Each check: kind (tick: a box a person ticks; puzzle: an open picture or game; background: nothing to see), maker, form (the
//     number of the form its box sits in; -1 outside every form; -2 inside another frame), state (passed / open / unknown: from the
//     answer field the check writes into, or from the tick box itself where its frame lets it be read), w, h.
// (2) A check stops a run only when it is in the way of the route in use: the whole page, an open puzzle, or a tick box that
//     belongs to the form this route sends. A tick box in the email form says nothing about Google's button.
// (3) On the password way a check that holds the form is waited for BEFORE anything is typed (holdForCheck). Before, the user ID and
//     the password were typed first, the button was waited for, and the boxes were cleared again.
// Nothing here presses, ticks, drags, holds or solves anything.
const CHECK_MAKERS=[['recaptcha',/recaptcha\/(api2|enterprise)\/(anchor|bframe)/],['hcaptcha',/hcaptcha\.com/],['turnstile',/challenges\.cloudflare\.com/],
  ['arkose',/arkoselabs|funcaptcha/],['datadome',/captcha-delivery|geo\.captcha/],['perimeterx',/px-cloud|perimeterx/],['friendly',/frcapi\.com|friendlycaptcha/]];
// the fields a check writes its answer into, by name only: [{maker, set, form}]. Never a value.
const ANSWERS=()=>{const F=[...document.forms],out=[],roots=new Set();
  const walk=r=>{if(roots.has(r))return;roots.add(r);
    for(const e of r.querySelectorAll('textarea,input')){const n=String(e.name||e.id||'');
      const m=/^g-recaptcha-response/.test(n)?'recaptcha':/^h-captcha-response/.test(n)?'hcaptcha':/^cf-turnstile-response|^cf_challenge_response$/.test(n)?'turnstile':'';
      if(m)out.push({maker:m,set:String(e.value||'').length>0,form:F.indexOf(e.closest('form'))});}
    for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};
  walk(document);return out;};
// run on a frame's own element: the form it sits in (through shadow roots, closed ones too), and whether it is a background badge
const FRAME_FORM=e=>{let n=e;for(let i=0;i<40&&n;i++){const f=n.closest?n.closest('form'):null;if(f)return [...document.forms].indexOf(f);const r=n.getRootNode?n.getRootNode():null;n=r&&r.host?r.host:null;}return -1;};
const FRAME_BADGE=e=>{let n=e;for(let i=0;i<40&&n;i++){if(n.closest&&n.closest('.grecaptcha-badge'))return true;const r=n.getRootNode?n.getRootNode():null;n=r&&r.host?r.host:null;}return false;};
// run inside a check's own frame: is its tick box ticked? null when the frame does not show one (a box in a closed shadow root)
const FRAME_TICKED=()=>{const b=document.querySelector('[role=checkbox],input[type=checkbox]');return b?(b.checked===true||b.getAttribute('aria-checked')==='true'):null;};
// A frame that was on the page before this run connected to the browser can report no address yet; it is asked itself, once.
const FRAME_URLS=new WeakMap();
async function frameUrl(f){
  let u=f.url();if(u&&u!=='about:blank')return u;
  if(FRAME_URLS.has(f))return FRAME_URLS.get(f);
  u=await f.evaluate(()=>location.href).catch(()=>'')||'';if(u&&u!=='about:blank')FRAME_URLS.set(f,u);
  return u;
}
async function checkMap(page,words=true){
  const out=[],main=page.mainFrame();
  const answers=await page.evaluate(ANSWERS).catch(()=>[]);
  for(const f of page.frames()){
    if(f===main)continue;
    const url=await frameUrl(f),mk=CHECK_MAKERS.find(([,re])=>re.test(url));if(!mk)continue;
    const el=await f.frameElement().catch(()=>null);if(!el)continue;
    const b=await el.boundingBox().catch(()=>null),shown=!!b&&b.width>2&&b.height>2&&await el.isVisible().catch(()=>false);
    const top=f.parentFrame()===main,form=top?await el.evaluate(FRAME_FORM).catch(()=>-1):-2;
    const quiet=/size=invisible/.test(url)||(top&&await el.evaluate(FRAME_BADGE).catch(()=>false));
    const kind=shown&&b.width>=250&&b.height>=200?'puzzle':shown&&!quiet&&b.width>=200&&b.height>=28&&b.height<200?'tick':'background';
    const mine=answers.filter(a=>a.maker===mk[0]&&(a.form===form||a.form<0||form<0));
    const ticked=kind==='tick'?await f.evaluate(FRAME_TICKED).catch(()=>null):null;
    const state=mine.some(a=>a.set)||ticked===true?'passed':(ticked===false||mine.length)?'open':'unknown';
    out.push({kind,maker:mk[0],form,state,w:b?Math.round(b.width):0,h:b?Math.round(b.height):0});
  }
  // a check by a maker not on the list is known by what a person sees (PUZZLE, 1.7.5)
  if(words&&!out.some(c=>c.kind!=='background')){const k=await checkSeen(page).catch(()=>'');if(k)out.push({kind:k,maker:'unknown',form:-1,state:'open',w:0,h:0});}
  return out;
}
// what a result says about a check: its kind, its maker, where it is. Never page text.
const seenOf=c=>c?{kind:c.kind,maker:c.maker,where:c.form>=0?'form':c.form===-1?'page':'frame',state:c.state}:undefined;
const FORM_OF=()=>{const e=document.querySelector('[data-procurator-vault="password"],[data-procurator-vault="username"],[data-procurator-vault="code"]');return e?[...document.forms].indexOf(e.closest('form')):-1;};
// The password way: the check in the way of this form, or null. An open puzzle; or a tick box of this form (or of no form) that is
// known not to be passed, or of unknown state while the form's own button is held.
async function gateCheck(page,s,words=true){
  const checks=await checkMap(page,words);
  const fi=s&&s.frame===page.mainFrame()?await page.evaluate(FORM_OF).catch(()=>-1):-1;
  const held=!!(s&&s.s&&s.s.submit&&!s.s.submit_enabled);
  return checks.find(c=>c.kind==='puzzle')||checks.find(c=>c.kind==='tick'&&(c.form===fi||c.form<0||fi<0)&&(c.state==='open'||(c.state==='unknown'&&held)))||null;
}
// Waits, typing nothing, until the check in the way is passed (the owner ticks it in this window, or it passes by itself).
// -> {check:null} nothing to wait for before typing; {check,passed,soft,waited,s}: s is the form as it stands after the wait.
// Which checks are waited for before typing:
//  - one only a person can pass (an open puzzle; an unticked tick box of the two checkbox services or of an unknown maker): for
//    the whole time allowed. Nothing is typed while it is open.
//  - a box that may pass by itself (Turnstile, answer field empty): for 6 s at most (soft). Such a box can also be set to start
//    only when the form is used, so after 6 s the typing goes ahead and the button is waited for, as before 1.9.6.
//  - a check whose state cannot be read (a proof-of-work box that starts when the form is typed in, as on a grocery site): not
//    waited for here at all. Waiting before typing would never end; the button is waited for after the typing, as before.
const personOnly=c=>c.kind==='puzzle'||(c.state==='open'&&['recaptcha','hcaptcha','unknown'].includes(c.maker));
const mayPassAlone=c=>c.kind==='tick'&&c.state==='open'&&c.maker==='turnstile';
async function holdForCheck(page,origins,s,ms){
  let g=await gateCheck(page,s);if(!g||!(personOnly(g)||mayPassAlone(g)))return {check:null,waited:0,s};
  at('hold:'+g.kind+':'+g.maker);
  const t0=Date.now(),soft=!personOnly(g),end=t0+(soft?Math.min(ms,6000):ms);
  while(Date.now()<end){await sleep(600);
    const t=await scan(page,origins).catch(()=>null);if(t&&t.ok)s=t;
    const now=await gateCheck(page,s);if(!now||!(personOnly(now)||mayPassAlone(now)))return {check:g,passed:true,soft,waited:Date.now()-t0,s};
    g=now;}
  return {check:g,passed:false,soft,waited:Date.now()-t0,s};
}
// A wait page ("Just a moment...") lets an ordinary browser through by itself, often after more than the 3 s the driver used to
// give it (lab, Dec 25). While a page is being opened (PATIENT) such a page gets up to 20 s.
let PATIENT=false;
const WAITY=()=>/just a moment|checking (if the site connection is secure|your browser)|verifying (you are human|your browser|your connection)|one moment,? please/i.test(String(document.title||'')+' '+String(document.body&&document.body.innerText||'').slice(0,400));

// 1.7.2: 'stays' = a whole-page human check that is still there after ms (the owner must pass it); 'passed' = one was there and
// went by itself (Cloudflare's "Just a moment…" lets an ordinary browser through in a few seconds); 'none'.
// 1.7.5: also a puzzle in a frame (or dialog) of a page that shows no sign-in box
const wallNow=async page=>{const v=await page.evaluate(WALL).catch(()=>null);if(v!=='')return v;
  return await checkSeen(page)==='puzzle'&&!(await page.evaluate(()=>!!document.querySelector('input[type=password]')).catch(()=>true))?'human':'';};
async function wallState(page,ms){
  let v=await wallNow(page);
  if(v!=='human')return 'none';
  if(PATIENT&&ms<20000&&await page.evaluate(WAITY).catch(()=>false))ms=20000;   // 1.9.6
  const end=Date.now()+ms;
  while(Date.now()<end){await sleep(500);v=await wallNow(page);if(v==='')return 'passed';}
  v=await wallNow(page);
  return v===''?'passed':'stays';
}

// 1.7.4 (N6): which password boxes this run typed into (data-procurator-typed, set by type()) are still on the page, with the right
// length, and whether the page is still the document the password was typed on (data-procurator-doc on <html>, set before the
// submit: a page that loads again after a refused sign-in is a new document, a form an app draws again is not).
const TYPED=(len)=>{const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  const shown=e=>e.getClientRects().length>0;
  const pw=deep('input[type=password]'),mine=pw.filter(e=>e.getAttribute('data-procurator-typed')),users=deep('input[data-procurator-typed]').filter(e=>e.type!=='password');
  return {doc:document.documentElement.getAttribute('data-procurator-doc')==='1',mine:mine.length,ok:mine.some(e=>shown(e)&&e.value.length===len),
    fresh:pw.filter(e=>!e.getAttribute('data-procurator-typed')&&shown(e)).length,user_ok:users.length?users.some(e=>shown(e)&&e.value.length>0):null};};
const TYPED_CLOSED=function(roots,len){let mine=0,ok=false,fresh=0,users=0,uok=false;const todo=[...roots],seen=new Set();
  while(todo.length){const r=todo.shift();if(seen.has(r))continue;seen.add(r);
    for(const e of r.querySelectorAll('input')){const t=e.getAttribute('data-procurator-typed'),sh=e.getClientRects().length>0;
      if(e.type==='password'){if(t){mine++;if(sh&&e.value.length===len)ok=true;}else if(sh)fresh++;}else if(t){users++;if(sh&&e.value.length)uok=true;}}
    for(const h of r.querySelectorAll('*'))if(h.shadowRoot)todo.push(h.shadowRoot);}
  return {mine,ok,fresh,user_ok:users?uok:null};};
async function typedState(page,len){
  const out={doc:false,mine:0,ok:false,fresh:0,user_ok:null},here=originOf(page.url());
  for(const frame of page.frames()){if(originOf(frame.url())!==here)continue;const t=await frame.evaluate(TYPED,len).catch(()=>null);if(!t)continue;
    if(frame===page.mainFrame())out.doc=t.doc;out.mine+=t.mine;out.ok=out.ok||t.ok;out.fresh+=t.fresh;if(t.user_ok!==null)out.user_ok=!!(out.user_ok||t.user_ok);}
  if(CLOSED.has(page)){const t=await inClosed(page,TYPED_CLOSED,len).catch(()=>null);if(t){out.mine+=t.mine;out.ok=out.ok||t.ok;out.fresh+=t.fresh;if(t.user_ok!==null)out.user_ok=!!(out.user_ok||t.user_ok);}}
  return out;
}
// The boxes typed into are still there and still hold what was typed: the form was not replaced while the driver typed.
const intact=(t,userHere)=>!!t&&t.ok&&(!userHere||t.user_ok!==false);   // the user box only when it was typed on this same screen
// The page drew the form again (same document, the typed password box gone, a fresh one in its place): nothing was answered.
const redrawn=t=>t.doc&&t.mine===0&&t.fresh>0;

async function outcome(page,origins,ms,before,pwLen,chk){
  // After submitting: the password box gone (or a code box shown) is success; still there after ms is failure.
  // 1.3.2: when the site says why (a message that was not there before submitting), stop and report the kind at once.
  // 1.7.4 (N5, sandbox Nov 26): a password box still drawn but greyed out while the app works (pw_wait) is still the form, and a page
  // still on its way (a spinner or "one moment" page with no sign-in box) is not judged until it settles or the time is up: before, a
  // CRM that answers after 8 seconds was read as an unknown screen. One that never settles is reported as one (busy), never signed in.
  const start=Date.now(),end=start+ms;let seen=null,busy=false;
  while(Date.now()<end){
    await sleep(350);
    const origin=originOf(page.url());
    const s=await scan(page,origins.includes(origin)?origins:[origin]).catch(()=>null);
    if(!s)continue;                                   // navigating
    seen=s;
    if(s.ok&&s.step==='code')return {status:'needs_code'};
    // 1.7.3: also while a password box is laid out but not to be seen (the page's own "signing in…" layer over the form, or a
    // site that goes back to its user-ID screen with the hidden password box of that screen): the sign-in page is still there.
    if((s.ok&&s.step==='password')||s.laid||s.wait){   // still showing the password box
      const told=s.ok?s.s.said:s.said;
      if(told&&told!==before)return {status:'failed',reason:SAID[told]};
      // 1.7.5 (H2): a puzzle over the form is named as soon as it has stood for a moment; never left to end as a try
      if(Date.now()-start>1500&&await humanCheck(page,chk)){await sleep(600);if(await humanCheck(page,chk))return {status:'failed',reason:SAID.human_check};}
      continue;
    }
    if(!s.ok&&s.reason==='several_password_fields')continue;
    await sleep(700);                                 // let a redirect chain finish, then look once more
    const again=await scan(page,[originOf(page.url())]).catch(()=>null);
    if(again&&again.ok&&again.step==='code')return {status:'needs_code'};
    if(again&&((again.ok&&again.step==='password')||again.laid||again.wait))continue;
    const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
    busy=!!(st&&st.busy);
    if(busy&&Date.now()<end-400)continue;            // 1.7.4: still on its way
    // 1.7.2: the boxes are gone because a human check took the whole page: that is not "signed in". One that passes by itself
    // (Cloudflare) is waited out and the page read again.
    const w=await wallState(page,Math.max(0,Math.min(5000,end-Date.now())));
    if(w==='stays')return {status:'failed',reason:WALL_REASON};
    if(w==='passed')continue;
    return {status:'signed_in',...(busy?{busy:true}:{})};
  }
  {const told=seen?(seen.ok?seen.s.said:seen.said):'';if(told&&told!==before)return {status:'failed',reason:SAID[told]};}
  if(await wallState(page,0)==='stays')return {status:'failed',reason:WALL_REASON};
  if(await humanCheck(page,chk))return {status:'failed',reason:SAID.human_check};
  // 1.7.4 (N6, sandbox Nov 26): a single-page app drew its form again while the driver typed, so what was sent was empty and the
  // site never answered. That is not a refusal by the site, and not a try: the caller types once more on the new form.
  if(seen&&(seen.ok||seen.laid||seen.wait)&&pwLen>0&&redrawn(await typedState(page,pwLen)))return {status:'failed',reason:'form_changed_while_typing'};
  return {status:'failed',reason:seen&&(seen.ok||seen.laid||seen.wait)?'still_on_sign_in_page':'no_result'};
}

// ---------------------------------------------------------------- 1.4.0: site passkeys
// At the machine, with the owner there and signed in to the site: every tab gets Chrome's built-in authenticator, so the
// site's "create a passkey" is answered with a new key made here. The first key made is returned to vault_machine.py (the
// only caller, on this machine) and every authenticator is removed. Before arming, sign-in passkeys of the owner's own
// password manager still work; while armed, they do not (the owner is told to sign in first).
async function capture(context,input){
  const armed=new Map(),wait=Math.min(Math.max(Number(input.wait_s)||300,10),600)*1000;
  const arm=async p=>{if(armed.has(p))return;armed.set(p,null);const cdp=await context.newCDPSession(p);await cdp.send('WebAuthn.enable',{enableUI:false});
    const id=(await cdp.send('WebAuthn.addVirtualAuthenticator',{options:AUTH})).authenticatorId;armed.set(p,{cdp,id});};
  const onPage=p=>{arm(p).catch(()=>{});};
  try{
    for(const p of context.pages())await arm(p).catch(()=>{});
    context.on('page',onPage);
    const end=Date.now()+wait;let got=null;
    while(Date.now()<end&&!got){
      await sleep(500);
      for(const [p,a] of armed){if(!a)continue;const r=await a.cdp.send('WebAuthn.getCredentials',{authenticatorId:a.id}).catch(()=>null);
        if(r&&r.credentials&&r.credentials.length){got={p,a,c:r.credentials[0],n:r.credentials.length};break;}}
    }
    if(!got)return {ok:false,reason:'no_passkey_created'};
    await sleep(2500);                                // let the site finish saving it
    const c=got.c;
    return {ok:true,origin:originOf(got.p.url()),several:got.n>1,credential:{credentialId:c.credentialId,rpId:c.rpId,privateKey:c.privateKey,
      userHandle:c.userHandle||'',signCount:c.signCount||0,resident:!!c.isResidentCredential}};
  }finally{
    context.off('page',onPage);
    for(const [p,a] of armed){if(!a)continue;await a.cdp.send('WebAuthn.removeVirtualAuthenticator',{authenticatorId:a.id}).catch(()=>{});
      await a.cdp.send('WebAuthn.disable').catch(()=>{});await a.cdp.detach().catch(()=>{});}
  }
}

// Visible controls whose words say "passkey" (Uber's key icon, Amazon's "Sign in with a passkey"), and the site's own sign-in link.
const FIND=SM.withWords(()=>{
  for(const e of document.querySelectorAll('[data-procurator-pk]'))e.removeAttribute('data-procurator-pk');
  const vis=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>2&&r[0].height>2&&!e.disabled;};
  const words=e=>[e.innerText,e.getAttribute('aria-label'),e.getAttribute('title'),e.getAttribute('data-testid'),e.id,e.name].filter(Boolean).join(' ');
  const ctl=[...document.querySelectorAll('button,a,[role=button],[role=link],input[type=button],input[type=submit]')].filter(vis);
  const pk=ctl.find(e=>/pass ?key/.test(es(words(e)).toLowerCase()));
  if(pk)pk.setAttribute('data-procurator-pk','passkey');
  const signin=!pk&&ctl.find(e=>/^\s*(sign|log) ?in\b/.test(es(e.innerText||e.getAttribute('aria-label')||'').toLowerCase()));
  if(signin)signin.setAttribute('data-procurator-pk','signin');
  const user=[...document.querySelectorAll('input')].filter(vis).find(e=>['text','email','tel',''].includes(e.type)&&(/username|email/.test(e.autocomplete||'')||e.type==='email'||/user|email|phone|login|mobile|identitydocument/.test(es(words(e)+' '+(e.placeholder||''),true).toLowerCase())));
  if(user)user.setAttribute('data-procurator-pk','user');
  return {passkey:!!pk,signin:!!signin,user:!!user,user_empty:!!user&&!user.value};
});

// Remote sign-in with a saved site passkey. Only after the owner's approval was checked on this machine (vault_machine.py).
async function passkeySignin(page,origins,input,secret,st){
  const rp=String(input.rp||''),origin=originOf(page.url());
  if(!rp)return {status:'refused',reason:'no_passkey_site',typed:false};
  if(!okOrigin(origin,origins,rp))return {status:'refused',reason:'wrong_address',typed:false};
  if(!(page.url().startsWith('https://')||TEST.has(origin)))return {status:'refused',reason:'not_https',typed:false};
  if(!(await secure(page)))return {status:'refused',reason:'certificate_problem',typed:false};
  const start=Number(secret.signCount)||0;let cdp=null,aid=null,asserted=false;st.count=start;
  try{
    cdp=await page.context().newCDPSession(page);
    await cdp.send('WebAuthn.enable',{enableUI:false});
    aid=(await cdp.send('WebAuthn.addVirtualAuthenticator',{options:AUTH})).authenticatorId;
    await cdp.send('WebAuthn.addCredential',{authenticatorId:aid,credential:{credentialId:String(secret.credentialId||''),isResidentCredential:!!secret.userHandle,rpId:rp,
      privateKey:String(secret.privateKey||''),...(secret.userHandle?{userHandle:String(secret.userHandle)}:{}),signCount:start}});
    const t0=Date.now(),end=t0+40000,did={user:false,passkey:0,signin:false};let lastClick=0,pre=page.url();
    while(Date.now()<end){
      await sleep(400);
      const c=await cdp.send('WebAuthn.getCredential',{authenticatorId:aid,credentialId:String(secret.credentialId)}).catch(()=>null);
      if(c&&c.credential&&c.credential.signCount>start){st.count=c.credential.signCount;asserted=true;break;}
      const here=originOf(page.url());
      if(!okOrigin(here,origins,rp))return {status:'refused',reason:'wrong_address',typed:false};
      if(Date.now()-t0<2500)continue;                 // a site that asks on its own (passkey autofill) needs no click
      const f=await page.evaluate(FIND).catch(()=>null);
      if(!f&&Date.now()-t0>6000&&await wallState(page,3000)==='stays')return {status:'refused',reason:WALL_REASON,typed:false};   // 1.7.2
      if(!f||Date.now()-lastClick<3500)continue;
      pre=page.url();                                 // where the page was just before this step (a fast site moves on within one poll)
      if(f.passkey&&did.passkey<2){did.passkey++;lastClick=Date.now();await page.locator('[data-procurator-pk="passkey"]').first().click({timeout:4000}).catch(()=>{});continue;}
      if(f.user&&f.user_empty&&input.user_id&&!did.user){did.user=true;lastClick=Date.now();const box=page.locator('[data-procurator-pk="user"]').first();
        await box.click({timeout:4000}).catch(()=>{});await page.keyboard.type(String(input.user_id),{delay:KEY_DELAY});await page.keyboard.press('Enter').catch(()=>{});continue;}
      if(f.signin&&!did.signin&&!f.user){did.signin=true;lastClick=Date.now();await page.locator('[data-procurator-pk="signin"]').first().click({timeout:4000}).catch(()=>{});continue;}
    }
    if(!asserted)return {status:'refused',reason:'passkey_not_requested',typed:false};
    // The site has the signed answer; see what it does with it. A fast site may already have moved on (pre is from before).
    const at=pre,done=Date.now()+15000;
    while(Date.now()<done){
      await sleep(400);
      const s=await scan(page,origins,rp).catch(()=>null);
      if(s&&s.ok&&s.step==='code')return {status:'needs_code',typed:false};
      if(s&&s.ok&&s.s.said)return {status:'failed',reason:SAID[s.s.said],typed:false};
      if(await humanCheck(page))return {status:'failed',reason:SAID.human_check,typed:false};
      if(page.url()!==at){await sleep(1200);const t=await scan(page,origins,rp).catch(()=>null);
        if(t&&t.ok&&t.step==='code')return {status:'needs_code',typed:false};
        if(await wallState(page,4000)==='stays')return {status:'failed',reason:WALL_REASON,typed:false};   // 1.7.2
        return {status:'signed_in',typed:false};}
    }
    return {status:'failed',reason:'still_on_sign_in_page',typed:false};
  }catch(e){
    note(e);return {status:'failed',reason:'driver_error',typed:false};
  }finally{
    if(cdp){
      if(aid){const c=await cdp.send('WebAuthn.getCredential',{authenticatorId:aid,credentialId:String(secret.credentialId)}).catch(()=>null);
        if(c&&c.credential)st.count=Math.max(st.count,c.credential.signCount);
        await cdp.send('WebAuthn.removeCredential',{authenticatorId:aid,credentialId:String(secret.credentialId)}).catch(()=>{});
        await cdp.send('WebAuthn.removeVirtualAuthenticator',{authenticatorId:aid}).catch(()=>{});}
      await cdp.send('WebAuthn.disable').catch(()=>{});await cdp.detach().catch(()=>{});
    }
  }
}

// 1.5.0: the owner's choices for a sign-in (from the sealed login): which way codes come, keep me signed in, remember device.
const PREF_KINDS=new Set(['text','call','email','okta_verify_code','authenticator_app','token_code','okta_verify_push']);
// ---------------------------------------------------------------- 1.9.6: the saved address is where the search STARTS
// (Dec 25, 2026, an electronics shop.) The login had been saved with the address in the address bar that evening, which carried a
// one-time token. Three weeks later that address answered "Sorry, something went wrong", and every sign-in stopped there
// (stuck_before_sign_in), while the site's own Sign In button worked. Sites change these addresses; the saved one is now a hint.
// When it is dead, the same address without its query is tried, then the site's home page, from where the form search follows the
// site's own Sign in control as it always has. Every start is on the saved address's own website. Dead = the site answered with an
// error status, or the page offers no way in (no box to type in, no sign-in control) and says something went wrong.
// A whole-page human check is not dead: it is a check. When every start is dead the saved address is opened again, so the result
// is what it was before; when every start was refused (401, 403, 429) the result says so (site_refuses_this_browser).
// No new start is opened once 22 s have passed: the server waits about a minute for this step, and a site that slow is not a dead link.
const DEADPAGE=SM.withWords(()=>{
  const roots=new Set(),all=[];const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll('input,button,a,[role=button],[role=link],iframe'))all.push(e);for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>4&&r[0].height>4;};
  const about=e=>[e.type,e.name,e.id,e.placeholder,e.getAttribute('role'),e.getAttribute('aria-label')].join(' ');
  if(all.some(e=>e.tagName==='INPUT'&&box(e)&&['text','email','tel','password',''].includes(e.type)&&!/search|\bq\b/i.test(about(e))))return 'alive';
  const label=e=>es(String(e.innerText||e.value||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim());
  if(all.some(e=>box(e)&&(e.tagName==='IFRAME'?/accounts\.google\.com\/gsi\/button/.test(e.src||''):e.tagName!=='INPUT'&&label(e).length<40&&/\b(sign|log) ?in\b|\blogin\b|continue with|\bmy account\b/i.test(label(e)))))return 'alive';
  const text=es((String(document.title||'')+' '+String(document.body&&document.body.innerText||'')).replace(/\s+/g,' ').slice(0,1500));
  return /went wrong|page (was |is )?not found|(can.t|cannot|could ?n.t|could not) (be found|find (that|this|the) page)|does ?n.t exist|does not exist|no longer (exists|available|valid)|\b(404|410)\b|(link|session|request|page|token) (has |is )?(expired|invalid|no longer valid)|an? (unexpected |unknown )?error (has )?occurred|unexpected error|try (that |it )?again|temporarily unavailable|bad request|access denied/i.test(text)?'dead':'blank';
});
// A site that never answers leaves the tab loading after this run gives up, and a Chrome with such a tab lets no later run connect
// (found by the tests: every sign-in after it ended "connectOverCDP: Timeout"). The load is stopped and the tab left blank.
async function stopLoad(page){
  const cap=p=>Promise.race([p.catch(()=>{}),sleep(3000)]);
  await cap((async()=>{const cdp=await page.context().newCDPSession(page);await cdp.send('Page.stopLoading');await cdp.detach();})());
  await cap(page.goto('about:blank',{timeout:3000}));
}
async function openStart(page,input){
  const url=String(input.login_url||'');let u=null;try{u=new URL(url);}catch{}
  const starts=[['saved',url]];
  if(u&&(u.search||u.hash))starts.push(['no_query',u.origin+u.pathname]);
  if(u&&(u.pathname!=='/'||u.search||u.hash))starts.push(['home',u.origin+'/']);
  const t0=Date.now(),late=()=>Date.now()-t0>22000;
  let loaded=0,refused=0,last='';
  const open=async(name,addr)=>{
    let resp=null;
    try{resp=await page.goto(addr,{waitUntil:'domcontentloaded',timeout:name==='saved'?25000:15000});}catch(e){note(e);await stopLoad(page);return 'failed';}
    loaded++;last=name;
    await page.waitForLoadState('load',{timeout:4000}).catch(()=>{});
    if(await wallNow(page).catch(()=>'')==='human')return 'check';
    const st=resp?resp.status():0;
    if([401,403,429].includes(st))refused++;
    if(st>=400)return 'dead';
    let v='blank',twice=0;                               // an error page is read twice, half a second apart: a page still drawing is not dead
    for(let i=0;i<6;i++){v=await page.evaluate(DEADPAGE).catch(()=>'blank');if(v==='alive')return 'alive';twice=v==='dead'?twice+1:0;if(twice>=2)return 'dead';await sleep(450);}
    return 'alive';
  };
  for(const [name,addr] of starts){if(late())break;at('start:'+name);const r=await open(name,addr);if(r==='alive'||r==='check')return {ok:true,start:name};}
  if(!loaded)return {ok:false};
  if(last!=='saved'&&!late()){if(await open('saved',url)==='failed')return {ok:false};}
  return {ok:true,start:last,dead:true,refused:refused>=starts.length};
}

// ---------------------------------------------------------------- 1.9.0: "Sign in with Google" on a Google session already open here
// For a site the owner enters with his Google account (a jobs site, Dec 15). Nothing is typed anywhere and no secret is used:
// after the owner's approval was checked on this machine, the site's own Google button is pressed, and on Google's own address
// (accounts.google.com, nowhere else) the tile of the ONE account saved with the login is pressed, once. Every other Google
// screen (a password, a passkey or "verify it's you", an empty sign-in, "wants to access") is the owner's: nothing is pressed
// there. With the owner at the computer (verify_wait_s) the run waits while he answers Chrome's passkey or Touch ID prompt himself.
const GOOGLE='https://accounts.google.com';
const googleOrigin=()=>{const t=process.env.PROCURATOR_VAULT_TEST_GOOGLE||'';return t&&TEST.has(t)?t:GOOGLE;};
// The site's page: its Google button (Google's own button frame, or the site's own control named for Google and for nothing
// else), a sign-out control, and whether a sign-in box is still shown.
const GBTN=SM.withWords((G)=>{
  for(const e of document.querySelectorAll('[data-procurator-g]'))e.removeAttribute('data-procurator-g');
  const vis=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0.05&&r[0].width>8&&r[0].height>8&&!e.disabled;};
  const label=e=>es(String(e.innerText||e.getAttribute('aria-label')||e.title||e.value||(e.querySelector&&e.querySelector('img[alt]')||{alt:''}).alt||'').replace(/\s+/g,' ').trim());
  let frame=false;
  for(const f of document.querySelectorAll('iframe')){let u;try{u=new URL(f.src);}catch{continue;}
    if(u.origin===G&&u.pathname.startsWith('/gsi/button')&&vis(f)){f.setAttribute('data-procurator-g','frame');frame=true;break;}}
  const ctl=[...document.querySelectorAll('button,a,[role=button],[role=link],input[type=button],input[type=submit]')].filter(vis);
  const IS=/^((sign ?(in|up)|log ?in|continue|connect|sign ?up or (sign|log) ?in) (with|using|via) )?google( account)?$/i;
  const btn=frame?null:ctl.find(e=>IS.test(label(e)));
  if(btn)btn.setAttribute('data-procurator-g','btn');
  // 1.9.6: a Google control that is there and cannot be pressed (disabled until a box is ticked, or while the page loads)
  const seenAll=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>8&&r[0].height>8;};
  const held=!frame&&!btn&&[...document.querySelectorAll('button,[role=button],input[type=button],input[type=submit]')].some(e=>seenAll(e)&&(e.disabled||e.getAttribute('aria-disabled')==='true')&&IS.test(label(e)));
  const signout=ctl.some(e=>/^(sign|log) ?out\b/i.test(label(e)));
  const form=[...document.querySelectorAll('input')].some(e=>vis(e)&&(e.type==='password'||e.type==='email'||/username|email/.test(e.getAttribute('autocomplete')||'')));
  // 1.9.4: anything a visitor who is NOT signed in would press (used only to say "already signed in", never pressed)
  const entry=ctl.some(e=>/^(sign|log) ?(in|on|up)\b|^(register|join (now|free|for free|us)|create (an |your )?account|continue with)\b/i.test(label(e)));
  return {frame,btn:!!btn,signout,form,entry,held};
});
// 1.9.4 (Dec 24: three job sites whose sign-in address sends a visitor who is signed in straight to his account, with no "Log out" in
// sight). Before the owner is asked for anything: is he in already? Said only when it is plain: a sign-out control and no sign-in box;
// or the saved sign-in address moved, by itself, to another page of a saved address, and for three seconds that page shows no Google
// button, no sign-in box, nothing to sign in or register with, no human check, and its own address is not a sign-in address.
const SIGNIN_PATH=/(^|[\/_.-])(log-?in|sign-?in|sign-?up|sso|auth|oauth2?|register|welcome|verify|challenge|blocked|error|denied)([\/_.-]|$)/i;
async function alreadyIn(page,origins,login){
  const from=new URL(login),G=googleOrigin(),end=Date.now()+7000;let calm=0;
  while(Date.now()<end){
    const g=await page.evaluate(GBTN,G).catch(()=>null),u=new URL(page.url());
    if(g&&(g.frame||g.btn))return false;               // the page to sign in on
    // 1.9.6: a dead saved address starts the search on the site's home page; that is this driver's own doing, not the site saying "you are in"
    const moved=START_USED!=='home'&&(u.origin!==from.origin||u.pathname.replace(/\/+$/,'')!==from.pathname.replace(/\/+$/,''));
    const inside=g&&!g.form&&origins.includes(u.origin)&&(g.signout||(moved&&!g.entry&&!g.held&&!SIGNIN_PATH.test(u.pathname)));
    calm=inside?calm+1:0;
    if(calm>=(g&&g.signout?2:7))return await wallState(page,1500)==='none'&&!(await humanCheck(page));
    await sleep(450);
  }
  return false;
}
// Google's page: which screen it is. Only the saved account's tile is ever marked.
const GSCREEN=SM.withWords((account)=>{
  for(const e of document.querySelectorAll('[data-procurator-g]'))e.removeAttribute('data-procurator-g');
  const vis=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>8&&r[0].height>8;};
  const text=es(String(document.body&&document.body.innerText||'').replace(/\s+/g,' ').slice(0,4000));
  const tiles=[...document.querySelectorAll('[data-identifier]')].filter(vis);
  if(tiles.length){const mine=tiles.filter(e=>String(e.getAttribute('data-identifier')||'').trim().toLowerCase()===account);
    if(mine.length===1)mine[0].setAttribute('data-procurator-g','tile');
    return {kind:'chooser',mine:mine.length===1,tiles:tiles.length};}
  const inputs=[...document.querySelectorAll('input')].filter(vis);
  if(inputs.some(e=>e.type==='password')||/\/challenge\/|\/pwd\b|\/signin\/v\d\/sl\//.test(location.pathname)||/verify it.s you|confirm it.s you|use your passkey|2-step verification|too many failed attempts|try another way/i.test(text))return {kind:'verify'};
  if(inputs.some(e=>e.type==='email'||e.id==='identifierId'||e.type==='tel'))return {kind:'identifier'};
  if(/wants (to )?access|wants additional access|google will share|by continuing, google|to continue, google will share/i.test(text))return {kind:'consent'};
  return {kind:'other'};
});
// 1.9.4 (Dec 24, a jobs site on the PC): Chrome may answer Google's button with ITS OWN account box ("Sign in to example.com with
// google.com", the FedCM dialog) instead of a Google window. That box is part of the browser, not of any page, so no page read ever
// showed it and the run ended google_did_not_open with the box standing there. Chrome describes it to this driver (its DevTools
// domain FedCm): the accounts, whose they are, the site it names. The same rules as on Google's own page: only a box of Google's for
// this very website, only the ONE saved account, once, and only when the owner has used it on this site before ("SignIn"). A first
// time ("SignUp") shares his name and address with the site: that is his to press, and picking it here would tell Google that he
// had been shown the notice. A box that is not answered is closed, never left standing.
async function chromeBox(page){
  const b={cdp:null,open:null,picked:'',at:0};
  try{
    const cdp=await page.context().newCDPSession(page);
    cdp.on('FedCm.dialogShown',e=>{b.open=e;});
    cdp.on('FedCm.dialogClosed',e=>{if(b.open&&b.open.dialogId===e.dialogId)b.open=null;});
    await cdp.send('FedCm.enable',{disableRejectionDelay:true});
    b.cdp=cdp;
  }catch(e){note(e);}                                // a Chrome without it: Google's window or page, as before
  return b;
}
function boxStep(e,G,account,host){
  if(e.dialogType==='ConfirmIdpLogin')return {stop:['failed','google_not_signed_in']};
  if(e.dialogType!=='AccountChooser'&&e.dialogType!=='AutoReauthn')return {stop:['failed','google_did_not_finish']};
  const all=(Array.isArray(e.accounts)?e.accounts:[]).map((a,i)=>({i,idp:originOf(String(a.idpConfigUrl||'')),email:String(a.email||'').trim().toLowerCase(),known:a.loginState==='SignIn'}));
  const google=all.filter(a=>a.idp===G);
  if(!google.length)return {stop:['refused','google_button_led_elsewhere']};
  const named=String(e.title||'').toLowerCase().match(/[a-z0-9-]+(\.[a-z0-9-]+)+/g)||[];
  if(!named.some(n=>host===n||host.endsWith('.'+n)))return {stop:['refused','google_box_for_another_site']};
  const mine=google.filter(a=>a.email===account);
  if(mine.length!==1)return {stop:['failed','google_account_not_signed_in']};
  if(!mine[0].known)return {stop:['failed','google_asks_consent']};
  return e.dialogType==='AutoReauthn'?{wait:true}:{pick:mine[0].i};
}
async function googleSignin(page,origins,input){
  const G=googleOrigin(),account=String(input.account||'').trim().toLowerCase(),here=originOf(page.url());
  if(account)MASK.push(account,String(input.account));
  if(!/^[^@\s]{1,64}@[^@\s]{3,190}$/.test(account))return {status:'refused',reason:'no_google_account_saved',typed:false};
  if(!origins.includes(here))return {status:'refused',reason:'wrong_address',typed:false};
  if(!(page.url().startsWith('https://')||TEST.has(here)))return {status:'refused',reason:'not_https',typed:false};
  if(!(await secure(page)))return {status:'refused',reason:'certificate_problem',typed:false};
  const ctx=page.context(),wait=Math.min(Math.max(Number(input.verify_wait_s)||0,0),20)*1000;   // the worker gives one driver run 75 s in all
  let auth=null,pressed=false;const onPage=p=>{if(pressed&&!auth)auth=p;};
  let box={cdp:null,open:null,picked:'',at:0};
  const stop=async(status,reason)=>{                 // nothing of Google's is left on screen for the next job
    if(box.cdp&&box.open)await box.cdp.send('FedCm.dismissDialog',{dialogId:box.open.dialogId,triggerCooldown:false}).catch(()=>{});
    if(auth&&!auth.isClosed())await auth.close().catch(()=>{});
    if(!origins.includes(originOf(page.url())))await page.goto('about:blank',{timeout:8000}).catch(()=>{});   // Google's address, or any other
    return {status,reason,typed:false,pressed};};
  try{
    // 1.9.6: Google's button first. A human check counts only when it is in the way of THIS route: the whole page (no Google
    // button on it), or a tick box while Google's own button is held. Before, the whole-page rule ran first and took a tick box in
    // the email form for the page (the expert site, Dec 25). A wait page gets its time; a held button is waited for, never pressed.
    await dismissConsent(page).catch(()=>false);
    PATIENT=true;
    const look=async ms=>{let g=null;const until=Date.now()+ms;do{g=await page.evaluate(GBTN,G).catch(()=>null);if(g&&(g.frame||g.btn))break;await sleep(400);}while(Date.now()<until);return g;};
    let f=await look(6000);
    if((!f||!(f.frame||f.btn))&&!(f&&f.held)){
      const w=await wallState(page,3000);
      if(w==='stays')return {status:'refused',reason:WALL_REASON,typed:false};
      if(w==='passed')f=await look(8000);
    }
    if(f&&!(f.frame||f.btn)&&f.held){                 // Google's button is there and cannot be pressed yet
      const g0=(await checkMap(page).catch(()=>[])).find(c=>c.kind==='tick'&&c.state!=='passed')||null;
      at(g0?'hold:'+g0.kind+':'+g0.maker:'google:button_held');
      f=await look(Math.min(Math.max(Number(input.hold_s)||0,0),240)*1000||20000);
      if(!f||!(f.frame||f.btn))return {status:'refused',reason:g0?'site_wants_human_check':'google_button_disabled',typed:false,...(g0?{check:seenOf(g0)}:{})};
    }
    if((!f||!(f.frame||f.btn))&&!(f&&f.signout&&!f.form)){
      // the page that opened may not be the sign-in page (the saved address was dead and the site's home page opened): the site's own
      // Sign in control is followed, as on the password way, and Google's button is looked for once more
      await findForm(page,origins,6000,siteOf(hostOf(origins[0]))).catch(()=>null);
      f=await look(5000);
    }
    if(!f||!(f.frame||f.btn))return f&&f.signout&&!f.form?{status:'signed_in',reason:'already_signed_in',typed:false,pressed}:{status:'refused',reason:'no_google_button',typed:false};
    ctx.on('page',onPage);
    box=await chromeBox(page);
    const from=page.url();
    at('google:press');pressed=true;const t0=Date.now();
    if(f.frame){
      // Google draws its button in a frame of its own address. A frame of another website that was there before this run
      // connected is not always handed to the driver, so the press is a real click on the frame's place in the page: it lands
      // on Google's button, which fills the frame. What opens is checked below: only Google's own address is ever acted on.
      const box=page.locator('[data-procurator-g="frame"]').first();
      await box.scrollIntoViewIfNeeded({timeout:3000}).catch(()=>{});
      await box.click({timeout:5000});}
    else await page.locator('[data-procurator-g="btn"]').first().click({timeout:5000});
    let end=t0+30000,picked=0,saw=false,verifyUntil=0;
    while(Date.now()<end){
      await sleep(400);
      if(auth&&auth.isClosed())break;                // Google's window finished (or was closed): the site's page says how it went
      const b=box.open;
      if(b&&b.dialogId!==box.picked){                // 1.9.4: Chrome's own account box
        at('google:chrome_box');
        const w=boxStep(b,G,account,new URL(page.url()).hostname.toLowerCase());
        if(w.stop)return await stop(...w.stop);
        box.picked=b.dialogId;box.at=Date.now();
        if(w.pick!==undefined){await box.cdp.send('FedCm.selectAccount',{dialogId:b.dialogId,accountIndex:w.pick}).catch(e=>note(e));at('google:chrome_box_chosen');}
        continue;}
      const target=auth||page,o=originOf(target.url());
      if(!o)continue;                                // a window that is still opening
      if(o!==G){
        if(origins.includes(o)){                     // still (or again) on the site's own address
          if(target===page&&saw)break;
          if(box.at){                                // the box was answered; Google may still open a window of its own (it is `auth` then)
            if(target===page&&(page.url()!==from||Date.now()-box.at>6000))break;
            continue;}
          if(!saw&&Date.now()-t0>12000)return await stop('refused','google_did_not_open');
          continue;}
        // neither the site nor Google: nothing is pressed there. After Google, it is the site bringing the visitor back on an
        // address that was not saved with the login (the owner adds it: vault-google add ... --also ADDRESS).
        return saw||box.at?{...await stop('failed','wrong_address'),origin:o}:await stop('refused','google_button_led_elsewhere');
      }
      saw=true;
      const s=await target.evaluate(GSCREEN,account).catch(()=>null);
      if(!s||s.kind==='other')continue;
      if(s.kind==='chooser'){
        if(!s.mine)return await stop('failed','google_account_not_signed_in');
        if(!picked){picked=Date.now();at('google:choose');await target.locator('[data-procurator-g="tile"]').first().click({timeout:5000}).catch(e=>note(e));}
        else if(Date.now()-picked>12000)return await stop('failed','google_did_not_finish');
        continue;}
      if(s.kind==='consent')return await stop('failed','google_asks_consent');
      // a password, a passkey, "verify it's you", or no session at all: the owner's own hands, at the computer, or not at all
      if(!verifyUntil){verifyUntil=Date.now()+wait;end=Math.max(end,verifyUntil+8000);at('google:owner_verifies');}
      if(Date.now()>=verifyUntil)return await stop('failed',s.kind==='identifier'?'google_not_signed_in':'google_wants_verification');
    }
    at('google:back');
    const done=Date.now()+(box.at?25000:15000);let good=0;
    while(Date.now()<done){
      await sleep(500);
      const o=originOf(page.url());
      if(o===G||!o)continue;
      if(!origins.includes(o))return {...await stop('failed','wrong_address'),origin:o};
      if(await humanCheck(page))return await stop('failed',SAID.human_check);
      const g=await page.evaluate(GBTN,G).catch(()=>null);
      if(!g)continue;
      if(!g.frame&&!g.btn&&!g.form){if(++good>=2){
        if(await wallState(page,3000)==='stays')return await stop('failed',WALL_REASON);
        return {status:'signed_in',typed:false,pressed};}}
      else good=0;
    }
    return await stop('failed',saw||box.at?'site_did_not_sign_in':'google_did_not_open');   // never the three-try lock's word: no password was used
  }catch(e){
    note(e);return await stop('failed','driver_error');
  }finally{
    ctx.off('page',onPage);
    if(auth&&!auth.isClosed())await auth.close().catch(()=>{});
    if(box.cdp){await box.cdp.send('FedCm.disable').catch(()=>{});await box.cdp.detach().catch(()=>{});}
  }
}

function okPrefs(p){
  p=p&&typeof p==='object'?p:{};
  return {code_by:Array.isArray(p.code_by)?p.code_by.filter(k=>PREF_KINDS.has(k)).slice(0,7):[],keep_signed_in:p.keep_signed_in===true,remember_device:p.remember_device===true};
}

// 1.7.0: what this driver found, as a draft map: the presses it made to reach the form are not repeated (findForm does them), the
// boxes it marked, and any other empty box in the same form that the site may require (ShiftLog's Institution list).
const DRAFT=SM.withSeen(()=>{const deep=sel=>{const out=[],seen=new Set(),roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const e of r.querySelectorAll(sel))if(!seen.has(e)){seen.add(e);out.push(e);}for(const h of r.querySelectorAll('*'))if(h.shadowRoot)walk(h.shadowRoot);};walk(document);return out;};
  const box=e=>{const r=e.getClientRects();if(!r.length)return false;const s=getComputedStyle(e);return s.visibility!=='hidden'&&s.display!=='none'&&r[0].width>2&&r[0].height>2;};
  const text=e=>String(e.innerText||e.textContent||'').replace(/\s+/g,' ').trim();
  const label=e=>{const a=e.getAttribute('aria-label');if(a)return a;if(e.labels&&e.labels.length)return [...e.labels].map(text).join(' ');
    if(e.tagName==='BUTTON')return text(e);if(e.tagName==='INPUT'&&['submit','button'].includes(e.type))return e.value||'';const w=e.closest('label');if(w)return text(w);return e.getAttribute('placeholder')||'';};
  const stable=v=>v&&v.length<=60&&!/\d{4,}|:/.test(v)?v:undefined;
  const loc=e=>{const l={tag:e.tagName.toLowerCase(),id:stable(e.id),name:stable(e.getAttribute('name')||''),label:label(e).replace(/\s+/g,' ').trim().slice(0,80)||undefined};
    if(e.tagName==='INPUT')l.type=String(e.getAttribute('type')||'text').toLowerCase();for(const k of Object.keys(l))if(l[k]===undefined||l[k]==='')delete l[k];return l;};
  const m=t=>deep('[data-procurator-vault="'+t+'"]')[0]||null;
  const u=m('username'),p=m('password'),sb=m('submit'),anchor=p||u;
  const fields=[];if(u)fields.push({role:'user_id',label:label(u).slice(0,80),loc:loc(u)});if(p)fields.push({role:'password',label:label(p).slice(0,80),loc:loc(p)});
  const extras=[];
  if(anchor){const form=anchor.closest('form');const scope=form?deep('input,select,textarea').filter(e=>e.closest('form')===form):deep('input,select,textarea');
    for(const e of scope){if(e===u||e===p||['hidden','submit','button','checkbox','radio','image','reset','search','password'].includes(e.type))continue;
      const isSel=e.tagName==='SELECT';if(!isSel&&!(box(e)&&e.getAttribute('aria-hidden')!=='true'&&e.tabIndex>=0&&seen(e).ok))continue;   // 1.7.3: never a box set for robots (Workday)
      if(isSel?(e.selectedIndex>0&&e.value):e.value)continue;
      if(!isSel&&e.closest('.select2-container,[class*="select2" i]'))continue;          // the search box inside a list widget
      if(/remember|keep me|stay signed/i.test(es(label(e))))continue;
      extras.push({label:label(e).slice(0,80)||e.getAttribute('name')||'field',control:isSel?'select':'text',options_count:isSel?[...e.options].filter(o=>o.value!=='').length:0,
        sample:isSel?[...e.options].slice(1,6).map(o=>text(o).slice(0,60)):[],loc:loc(e),required:!!(e.required||e.getAttribute('aria-required')==='true')});
      if(extras.length>=4)break;}}
  return {fields,submit:sb?{label:label(sb).slice(0,80),loc:loc(sb)}:null,extras};});
async function draftOf(page,s){return await s.frame.evaluate(DRAFT).catch(()=>null);}

// 1.7.0: the consult. One step the sign-in agent asked for, inside a sign-in the owner already approved: up to four boxes (the user
// ID, the password, extra fields by name) and one press from the after-sign-in allow list. Then the same outcome checks as a fill.
async function continueStep(page,origins,input,secret,prefs,values){
  const username=String(secret.username||''),password=String(secret.password||'');
  const st=input.step&&typeof input.step==='object'?input.step:{};
  const fills=Array.isArray(st.fills)?st.fills.slice(0,4):[];
  const here=originOf(page.url());
  if(!okOrigin(here,origins))return {status:'refused',reason:'wrong_address',typed:false};
  if(!(page.url().startsWith('https://')||TEST.has(here)))return {status:'refused',reason:'not_https',typed:false};
  let typedPw=false;
  try{
    at('continue:fields');
    for(const [i,f] of fills.entries()){
      if(!f||!['user_id','password','extra'].includes(f.role))return {status:'refused',reason:'step_refused',detail:'bad field role',typed:typedPw,cleared:true};
      const tok='k'+i,r=await waitLoc(page,f.loc,tok,5000),why=SM.checkField(r.info,f.role);
      if(why){const cleared=typedPw?await clearPassword(page,origins):true;return {status:'refused',reason:'step_refused',detail:why,typed:typedPw,cleared};}
      if(f.role==='password'){
        if(r.info.form_action&&!okOrigin(r.info.form_action,origins))return {status:'refused',reason:'form_posts_elsewhere',typed:typedPw,cleared:true};
        if(!(await secure(page)))return {status:'refused',reason:'certificate_problem',typed:typedPw,cleared:true};
      }
      const v=f.role==='user_id'?username:f.role==='password'?password:(typeof values[f.name]==='string'?values[f.name]:'');
      if(!v)return {status:'refused',reason:f.role==='extra'?'extra_value_missing':'nothing_to_type',detail:f.name||f.role,typed:typedPw,cleared:true};
      if(f.role==='extra'&&(r.info.tag==='select'||r.info.role==='combobox')){const fx=await fillExtras(page,[{role:'extra',name:f.name,loc:f.loc}],values,false);
        if(!fx.ok)return {status:'refused',reason:fx.reason,detail:fx.name||'',typed:typedPw,cleared:true};continue;}
      const el=r.frame.locator('[data-procurator-map="'+tok+'"]').first();
      if(f.role==='password')typedPw=true;          // 1.7.1: counted before typing, so a failure part-way still clears the box
      await enter(page,el,v);
    }
    const before=typedPw?(await scan(page,origins).catch(()=>null)||{s:{}}).s.said||'':'';
    if(st.press){
      at('continue:press');
      // The button may wait for the boxes just filled (or an "I am human" box the owner ticks): up to 10 s for it to be enabled.
      let r=await waitLoc(page,st.press,'kp',5000);const until=Date.now()+10000;
      while(r.info.found===1&&!r.info.enabled&&Date.now()<until){await sleep(400);r=await resolveLoc(page,st.press,'kp');}
      const keep=r.info.found===1&&SM.keepsSignedIn(r.info.label);
      let why=keep?(prefs.keep_signed_in?(r.info.visible&&r.info.enabled?null:'press_target_not_usable'):'press_refused_keep_signed_in'):SM.checkPress(r.info,'after');
      if(why){const cleared=typedPw?await clearPassword(page,origins):true;return {status:'refused',reason:'step_refused',detail:why,typed:typedPw,cleared};}
      await pressWith(page,r.frame.locator('[data-procurator-map="kp"]').first());
    }
    if(typedPw){
      at('continue:outcome');
      const out=await outcome(page,origins,15000,before);
      if(out.status==='failed'){const cleared=await leave(page,origins,out);return {...out,typed:true,cleared};}
      if(out.status==='needs_code')return {...out,typed:true,cleared:true};
    }else{
      const end=Date.now()+8000;
      while(Date.now()<end){await sleep(400);const t=await scan(page,[originOf(page.url())]).catch(()=>null);if(t&&t.ok&&t.step==='code')return {status:'needs_code',typed:false};
        if(t&&t.ok&&t.step==='password')return await unknownScreen(page,username,'password_box_again',false);if(!t||!t.ok)break;}
    }
    at('continue:after');
    await afterSignin(page,prefs);
    if(await wallState(page,4000)==='stays')return {status:'failed',reason:WALL_REASON,typed:typedPw,cleared:true};   // 1.7.2
    if(await looksLikeAnotherStep(page))return await unknownScreen(page,username,'after_step',typedPw);
    return {status:'signed_in',typed:typedPw,cleared:true};
  }catch(e){
    note(e);
    if(e&&e.code==='sign_in_box_hidden')return await hiddenBox(page,origins);   // 1.7.3
    const cleared=typedPw?await clearPassword(page,origins).catch(()=>false):true;
    return {status:'failed',reason:e&&e.code==='not_typed_as_expected'?'not_typed_as_expected':'driver_error',typed:typedPw,cleared};
  }
}

// 1.9.9: sign in at the places the owner approved on a picture (point_vault.cjs)
const HANDS=require('./hands.cjs');
const POINT=require('./point_vault.cjs')({H:HANDS,SM,originOf,hostOf,siteOf,secure,anyPasswordTyped,wallState,sleep,at,note,TEST,KEY_DELAY});

async function main(input){
  const origins=Array.isArray(input.origins)?input.origins.filter(o=>typeof o==='string'):[];
  const sec=input.secret&&typeof input.secret==='object'?input.secret:{};
  for(const v of [...Object.values(sec),...Object.values(sec.extras&&typeof sec.extras==='object'?sec.extras:{})])if(typeof v==='string'&&v)MASK.push(v);
  if(typeof input.user_id==='string'&&input.user_id)MASK.push(input.user_id);   // a passkey login's user ID comes outside the secret
  at(String(input.op||'').replace(/[^a-z_]/g,'').slice(0,20)+':connect');
  const browser=await chromium.connectOverCDP(input.connectUrl,{timeout:15000});
  try{
    const context=browser.contexts()[0];
    if(!context)return {ok:false,reason:'no_browser_window'};
    if(input.op==='blank'){
      for(const p of context.pages())await p.goto('about:blank',{timeout:8000}).catch(()=>{});
      return {ok:context.pages().every(p=>p.url()==='about:blank')};
    }
    if(input.op==='pk_capture')return await capture(context,input);
    if(input.op==='prepare'){
      // 1.9.5 (Dec 24, an electronics shop on the PC: five refusals in a row, nothing typed). A sign-in address may carry a token
      // that the site makes anew for every visit (/identity/signin?token=tid:...). Saved with the login, it is an old token by the
      // next day, and the site answers the fresh tab below with "Sorry, something went wrong" and no form, although the owner had
      // the real form open in that browser a moment before. `here`: the sign-in runs on THE PAGE AS IT IS. No new tab and no load;
      // the open page is checked exactly as a fresh one is (address, https, certificate, one sign-in form, where the form sends).
      // Only for a login with a password (a Google or passkey login needs its own fresh page), and never with a map: a map's
      // presses start from the saved address.
      // The address: still one of the login's own, as before. With `any_address` (the switch the owner sets AT THIS MACHINE,
      // vault-any-address on; off unless he did), a page on another https address is taken too. It is then that one exact
      // address that goes on the owner's approval card and into what his passkey signs, so the password is typed only where
      // he said yes with Face ID; vault_machine.py holds every later step of this sign-in to the saved addresses plus that one.
      let page,offList=false;
      const here=input.here===true&&!input.google&&!input.rp&&!input.map;
      if(here){
        at('prepare:here');START_USED='open_page';
        const open=context.pages().filter(p=>/^https?:/i.test(p.url()));
        let pick=open.length===1?open[0]:null;
        if(!pick&&open.length>1){                     // several tabs: the one the assistant works in (the droplet's hint), else the one in front
          const hint=typeof input.hint==='string'?originOf(input.hint):'';
          const byHint=hint?open.filter(p=>originOf(p.url())===hint):[];
          if(byHint.length===1)pick=byHint[0];
          else{const front=[];for(const p of open)if(await p.evaluate(()=>document.visibilityState==='visible').catch(()=>false))front.push(p);
            if(front.length===1)pick=front[0];}
        }
        if(!pick)return {ok:false,reason:open.length?'several_tabs_open':'no_open_page'};
        page=pick;
        for(const p of context.pages())if(p!==page)await p.close().catch(()=>{});
        await focusTab(page);
        await page.waitForLoadState('domcontentloaded',{timeout:8000}).catch(()=>{});
        const origin=originOf(page.url());
        if(await anyPasswordTyped(page))return {ok:false,reason:'password_on_page',origin};
        if(!origins.includes(origin)){
          if(input.any_address!==true)return {ok:false,reason:'open_page_on_other_address',origin};
          if(!(page.url().startsWith('https://')||TEST.has(origin)))return {ok:false,reason:'not_https',origin};
          origins.push(origin);offList=true;
        }
      }else{
      // A fresh tab loaded by this code; every other tab of the session is closed, so nothing left on a page survives.
      page=await context.newPage();
      for(const p of context.pages())if(p!==page)await p.close().catch(()=>{});
      await focusTab(page);
      at('prepare:open');PATIENT=true;
      const started=await openStart(page,input);            // 1.9.6
      if(!started.ok&&input.point===true&&await POINT.goHome(page,input))Object.assign(started,{ok:true,start:'front_page'});      // 1.9.9
      if(!started.ok)return {ok:false,reason:'page_did_not_load',origin:originOf(page.url())};
      if(started.refused)return {ok:false,reason:'site_refuses_this_browser',origin:originOf(page.url())};
      START_USED=started.start;
      }
      if(input.point===true){                        // 1.9.9: the page and its picture; nothing is looked for in it
        await page.waitForLoadState('load',{timeout:8000}).catch(()=>{});await sleep(500);
        return await POINT.look(page,{origins,any_address:input.any_address===true},{start:START_USED});
      }
      if(input.google){                              // 1.9.0: a "Sign in with Google" login needs the right website, not a form
        await page.waitForLoadState('load',{timeout:8000}).catch(()=>{});await sleep(800);
        const origin=originOf(page.url());
        if(!origins.includes(origin))return {ok:false,reason:'wrong_address',origin};
        if(!(page.url().startsWith('https://')||TEST.has(origin)))return {ok:false,reason:'not_https',origin};
        if(!(await secure(page)))return {ok:false,reason:'certificate_problem',origin};
        if(await alreadyIn(page,origins,input.login_url))return {ok:false,reason:'already_signed_in',origin:originOf(page.url())};
        const now=originOf(page.url());                 // it may have moved while it was read: what the owner is shown is where it stands
        if(!origins.includes(now))return {ok:false,reason:'wrong_address',origin:now};
        return {ok:true,origin:now,step:'google',start:START_USED};
      }
      if(input.rp){                                  // 1.4.0: a passkey login needs the right website, not a form
        await page.waitForLoadState('load',{timeout:8000}).catch(()=>{});await sleep(800);
        const origin=originOf(page.url());
        if(!okOrigin(origin,origins,input.rp))return {ok:false,reason:'wrong_address',origin};
        if(!(page.url().startsWith('https://')||TEST.has(origin)))return {ok:false,reason:'not_https',origin};
        if(!(await secure(page)))return {ok:false,reason:'certificate_problem',origin};
        return {ok:true,origin,step:'passkey',start:START_USED};
      }
      const site=siteOf(hostOf(here?page.url():input.login_url));
      if(input.map){
        // 1.7.0: a map from the droplet. Its presses lead to the form; its boxes must all be there; plain extra fields (an
        // Institution) are filled now, before the owner approves, and shown on the approval card. Any mismatch: nothing typed.
        const bad=SM.validateMap(input.map);if(bad)return {ok:false,reason:'map_mismatch',detail:bad};
        HINT=hintOf(input.map);
        at('prepare:map');
        await page.waitForLoadState('load',{timeout:8000}).catch(()=>{});
        // 1.7.2: a whole-page human check in front of the saved address is named as such, not as a page that no longer fits its map.
        if(siteOf(hostOf(page.url()))===site&&await wallState(page,4000)==='stays')return {ok:false,reason:WALL_REASON,origin:originOf(page.url())};
        const went=await followPath(page,input.map.path,site);if(!went.ok)return {...went,origin:went.origin||originOf(page.url())};
        // 1.7.8 (Lakeview MyChart, Nov 26: refused twice as "page changed" on a page that passes every check once settled):
        // (1) patience: a mapped box that is there but not usable YET (disabled, covered or not laid out for a moment) is looked at
        // again for up to 8 s, as the search without a map already waits; (2) a password box the map lists on a user-ID-first screen,
        // which no person can use there (hidden until Continue, out of the tab order), is dropped from this check instead of failing
        // the whole map: the password is found after Continue, as on any user-ID-first page. Anything else still fails the map.
        const SOON=new Set(['field_not_found','user_id_box_not_usable','password_box_not_usable']);
        const fields=input.map.screen.fields,userMapped=fields.some(g=>g.role==='user_id');
        for(const [i,f] of fields.entries()){
          const end=Date.now()+8000;let r,why;
          const later=f.role==='password'&&userMapped;     // on a user-ID-first screen the password box may be absent until Continue
          for(;;){r=await waitLoc(page,f.loc,'v'+i,later?300:Math.max(300,end-Date.now()));why=SM.checkField(r.info,f.role);
            if(!why||!SOON.has(why)||later||Date.now()>=end)break;await sleep(300);}
          if(why&&later&&['password_box_not_usable','field_hidden_decoy','field_not_found'].includes(why))continue;
          if(why)return {ok:false,reason:'map_mismatch',detail:why+' ('+(f.name||f.role)+')',origin:originOf(page.url())};
        }
        const fx=await fillExtras(page,input.map.screen.fields.filter(f=>f.role==='extra'&&!f.secret),input.extras||{},false);
        if(!fx.ok)return {ok:false,reason:fx.reason,detail:fx.detail||'',name:fx.name||'',sample:fx.sample||[],origin:originOf(page.url())};
        input.picked=fx.picked;
      }
      at('prepare:find_form');
      let s=await findForm(page,origins,input.map?4000:8000,site);
      // 1.7.1: a cookie banner over the form gets its reject answer now; the form is found again if the page changed under it.
      if(s.ok&&await dismissConsent(page)){const before=s.pressed||[];s=await findForm(page,origins,4000,site);s.pressed=before.concat(s.pressed||[]);}
      if(s.ok&&!(await secure(page)))return {ok:false,reason:'certificate_problem',origin:s.origin};
      // 1.9.6: a box that passes by itself within 5 s is not reported to the owner as a check to tick
      if(s.ok&&s.s.check&&s.s.check.maker==='turnstile'){const h=await holdForCheck(page,origins,s,5000);
        if(h.check&&h.passed){const before=s.pressed||[];s=await findForm(page,origins,4000,site);s.pressed=before.concat(s.pressed||[]);}}
      // 1.6.1: 'check' = the form's button is held by a visible "I am human" box that only a person may tick (ALDI).
      if(!s.ok)return {ok:false,reason:s.reason,origin:s.origin};
      // 1.7.0: without a map, this driver's own reading is sent back as a draft map, with any other box the form requires.
      if(s.s.gate&&!s.s.check){const g=await gateCheck(page,s).catch(()=>null);if(g)s.s.check=seenOf(g);}   // 1.9.6: what holds the form, for the owner's message
      return {ok:true,origin:s.origin,step:s.s.gate?'check':s.step,pressed:s.pressed.length,start:START_USED,...(here?{here:true}:{}),...(offList&&s.origin===origins[origins.length-1]?{off_list:true}:{}),...(s.s.check?{check:s.s.check}:{}),...(input.map?{map_ok:true,picked:input.picked||{}}:{draft:await draftOf(page,s)})};
    }
    if(input.op==='outline'){
      // 1.7.0: the survey. The saved sign-in page, opened fresh (or the page as it is), read as an outline. Nothing is typed here.
      let page;
      if(input.fresh){
        page=await context.newPage();for(const p of context.pages())if(p!==page)await p.close().catch(()=>{});await focusTab(page);
        PATIENT=true;const started=await openStart(page,input);if(!started.ok)return {ok:false,reason:'page_did_not_load'};   // 1.9.6
        if(started.refused)return {ok:false,reason:'site_refuses_this_browser'};
        await page.waitForLoadState('load',{timeout:8000}).catch(()=>{});await sleep(1500);
      }else{const ps=context.pages();if(ps.length!==1)return {ok:false,reason:'tabs_changed'};page=ps[0];await focusTab(page);}
      if(await anyPasswordTyped(page))return {ok:false,reason:'password_on_page'};
      const outline=await outlineOf(page,'');if(!outline)return {ok:false,reason:'outline_failed'};
      return {ok:true,origin:originOf(page.url()),outline,...(input.shot?{shot:await maskedShot(page,'')}:{})};
    }
    if(input.op==='step'){
      // 1.7.0: one press the sign-in agent asked for during a survey (a pop-up's Login now, the sign-in tab, a Sign in button).
      const ps=context.pages();if(ps.length!==1)return {ok:false,reason:'tabs_changed'};const page=ps[0];await focusTab(page);
      const site=siteOf(hostOf(input.login_url));
      if(!['press_entry','press_tab','dismiss_popup'].includes(input.kind))return {ok:false,reason:'step_kind_refused'};
      if(siteOf(hostOf(page.url()))!==site)return {ok:false,reason:'sign_in_moved_to_other_site',origin:originOf(page.url())};
      if(await anyPasswordTyped(page))return {ok:false,reason:'password_on_page'};
      const r=await waitLoc(page,input.loc,'s0',5000),why=SM.checkPress(r.info,'before');
      if(why)return {ok:false,reason:why};
      if(!(await pressWith(page,r.frame.locator('[data-procurator-map="s0"]').first())))return {ok:false,reason:'press_failed'};
      if(siteOf(hostOf(page.url()))!==site)return {ok:false,reason:'sign_in_moved_to_other_site',origin:originOf(page.url())};
      await sleep(600);
      return {ok:true,origin:originOf(page.url()),outline:await outlineOf(page,''),...(input.shot?{shot:await maskedShot(page,'')}:{})};
    }
    const pages=context.pages();
    if(pages.length!==1)return {status:'refused',reason:'tabs_changed',typed:false};
    const page=pages[0];
    await focusTab(page);
    if(input.op==='pt_press')return await POINT.press(page,{...input,origins});     // 1.9.9
    if(input.op==='pt_marks')return await POINT.marks(page,input);
    if(input.op==='pt_again')return await POINT.again(page,{...input,origins});
    if(input.op==='pt_clear')return {ok:await clearPassword(page,origins).catch(()=>false)===true};      // a typed password does not stay in its box
    if(input.op==='pt_fill'){
      try{return await POINT.fill(page,{...input,origins});}
      catch(e){note(e);const cleared=await clearPassword(page,origins).catch(()=>false);return {status:'failed',reason:'driver_error',typed:true,cleared};}
    }
    if(input.op==='google'){at('google:sign_in');return await googleSignin(page,origins,input);}   // 1.9.0
    if(input.op==='passkey'){at('passkey:sign_in');const st={};const r=await passkeySignin(page,origins,input,input.secret||{},st);input.secret=null;return {...r,sign_count:st.count};}
    const prefs=okPrefs(input.prefs);
    if(input.op==='code'&&await OKTA.detect(page)){
      if(!okOrigin(originOf(page.url()),origins,input.rp))return {status:'refused',reason:'wrong_address',typed:false};
      if(!(await secure(page)))return {status:'refused',reason:'certificate_problem',typed:false};
      const code=String((input.secret||{}).code||'');input.secret=null;
      return await OKTA.code(page,{origins,okOrigin:o=>okOrigin(o,origins,input.rp),code,prefs,deadline:Date.now()+40000});
    }
    if(input.op==='choose'){
      // 1.7.9: the owner chose on the phone page where the site sends its code. The same screen must still be there, with a way of
      // exactly that kind and those words; it is pressed once (a list: ticked, then the site's own send button once). Never twice.
      at('choose:find');
      const want=input.choice||{};
      const ch=await codeChooser(page,origins,input.rp,true);
      if(!ch||!ch.ways.length)return {status:'refused',reason:'choice_screen_gone',typed:false};
      const w=ch.ways.find(x=>x.kind===want.kind&&x.label===want.label);
      if(!w)return {status:'refused',reason:'choice_not_offered',typed:false};
      at('choose:press');
      await applyTrust(ch.frame,prefs.remember_device);   // 1.7.10 (Verizon): the remember choice is the owner's saved one, set before Send
      const el=ch.frame.locator('[data-procurator-choice="'+w.id+'"]').first();
      if(w.how==='button'){if(!(await pressWith(page,el)))return {status:'refused',reason:'choice_press_failed',typed:false};}
      else{
        // 1.7.12: a way picked from a list: a round choice (the box, or as a person does on most sites its label), a choice of the
        // browser's own dropdown, or a row of a drawn dropdown (left open by the read above). It must then read as chosen.
        let on=false;
        if(w.how==='radio'){
          const lab=ch.frame.locator('[data-procurator-choice-label="'+w.id+'"]').first();
          let ok=false;try{await el.check({timeout:2500});ok=true;}catch{}
          if(!ok){try{await lab.click({timeout:4000});ok=true;}catch{}}
          on=ok&&await el.evaluate(e=>e.checked===true||e.getAttribute('aria-checked')==='true'||e.getAttribute('aria-selected')==='true').catch(()=>false);
        }else if(w.how==='shown'){on=true;   // 1.7.13: the destination the page already shows; nothing to pick
        }else if(w.how==='option'){
          on=await el.evaluate(o=>o.selected===true).catch(()=>false);
          if(!on){const idx=await el.evaluate(o=>o.index).catch(()=>-1);
            try{await ch.frame.locator('select:has(option[data-procurator-choice="'+w.id+'"])').first().selectOption({index:idx},{timeout:4000});}catch{}
            on=await el.evaluate(o=>o.selected===true).catch(()=>false);}
        }else{   // listoption
          try{await el.click({timeout:4000});on=true;}catch{}
          await sleep(300);
          if(on){const shown=await ch.frame.locator('[data-procurator-choice-open]').first().evaluate(e=>String(e.innerText||e.value||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim()).catch(()=>'');
            const sel=await el.evaluate(e=>e.getAttribute('aria-selected')==='true').catch(()=>false);
            on=sel||shown.includes(w.label)||w.label.includes(shown)&&shown.length>3;}
        }
        if(!on)return {status:'refused',reason:'choice_press_failed',typed:false};
        // a remember choice the site demands before its button works was set above; the button may take a moment to wake
        const sendBtn=ch.frame.locator('[data-procurator-choice="send"]').first();
        if(await sendBtn.count().catch(()=>0)){
          await applyTrust(ch.frame,prefs.remember_device);
          let ready=false;for(let i=0;i<12&&!ready;i++){ready=await sendBtn.isEnabled().catch(()=>false);if(!ready)await sleep(400);}
          if(!ready)return {status:'refused',reason:'choice_press_failed',detail:'send stays disabled',typed:false,diag:await chooserDiag(page)};
          await sleep(200);
          if(!(await pressWith(page,sendBtn)))return {status:'refused',reason:'choice_press_failed',typed:false};
        }
      }
      at('choose:after');
      // 1.7.10 (Verizon, "Send notification" to the My Verizon app): a way the owner approves in an app has no code box. The screen that
      // waits for the phone is waited on (up to 40 s in all), nothing pressed; signed in once the owner approves.
      // 1.7.12: a site may ask in two steps (the method, then which number). A second list that differs from the first and stays is
      // read like the first, nothing pressed, and goes to the owner.
      const hadDrop=ch.ways.some(x=>x.how==='listoption');   // its own dropdown, closed again after the pick, is not a new screen
      const sig=c=>!c||(hadDrop&&c.open&&!c.ways.length)?'':(c.open?'open|':'')+c.ways.map(x=>x.kind+':'+x.label).join('|');
      const first=sig(ch);let other='',seen=0;
      const t0=Date.now();let end=t0+15000,phone=false,away='',calm=0;
      while(Date.now()<end){await sleep(500);
        const t=await scan(page,origins,input.rp).catch(()=>null);
        if(t&&t.ok&&t.step==='code')return {status:'needs_code',reason:'code_by_'+(want.kind==='email'?'email':want.kind==='call'?'call':want.kind==='app'?'app':'text'),typed:true,cleared:true};
        if(t&&!t.ok&&t.reason==='wrong_address'){
          // 1.7.14 (Nov 28, Verizon live: the choice was pressed, the owner approved, Verizon moved to another of its addresses, and
          // this step answered "wrong address" and blanked the tab). The saved-addresses rule is for TYPING. Nothing is typed here.
          // A page elsewhere that wants a code typed is still refused (and named); a sign-in form or a screen that still waits is
          // watched until the end; anything else is where the site lands after the sign-in: signed in once it stays that way.
          if(!away){away=t.origin;end=Math.max(end,Date.now()+10000);at('choose:moved');}
          const here=await scan(page,[originOf(page.url())]).catch(()=>null);
          if(here&&here.ok&&here.step==='code')return {status:'refused',reason:'wrong_address',detail:'a code box on an address not saved',typed:true,cleared:true,origin:t.origin};
          const st2=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
          if(st2&&st2.phone&&!phone){phone=true;end=t0+40000;at('choose:phone');}
          const more=!st2||(here&&here.ok)||await looksLikeAnotherStep(page);
          calm=more?0:calm+1;
          if(calm>=3){await afterSignin(page,prefs);return {status:'signed_in',detail:'landed off the sign-in address',typed:true,cleared:true};}
          continue;
        }
        calm=0;
        const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
        if(st&&st.signout&&!st.busy){await afterSignin(page,prefs);return {status:'signed_in',typed:true,cleared:true};}
        if(st&&st.phone&&!phone){phone=true;end=t0+40000;at('choose:phone');}
        if(!phone&&Date.now()-t0>2500){const pk=sig(await codeChooser(page,origins,input.rp,false,true));
          if(pk&&pk!==first){seen=pk===other?seen+1:1;other=pk;}else{seen=0;other='';}
          if(seen>=3){const nx=await codeChooser(page,origins,input.rp);
            if(nx&&nx.ways.length&&sig(nx)!==first)return {status:'needs_choice',reason:'site_asks_where_to_send_code',typed:true,cleared:true,choices:nx.ways.map(({id,kind,label})=>({id,kind,label})),question:nx.question||'',remember:!!nx.remember};
            seen=0;}}
      }
      // moved to another address and still a step of the sign-in there: named, never sent to the sign-in agent, nothing blanked
      const lastSt=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
      if(away&&!okOrigin(originOf(page.url()),origins,input.rp)&&!(lastSt&&lastSt.phone))return {status:'failed',reason:'another_screen_after_choice',detail:'on an address not saved',origin:originOf(page.url()),typed:true,cleared:true};
      if(phone)return {status:'failed',reason:'no_phone_approval',typed:true,cleared:true};
      return input.consult?await unknownScreen(page,'','after_choice',true):{status:'failed',reason:'no_code_box_after_choice',typed:true,cleared:true};
    }
    if(input.op==='code'){
      at('code:find_box');
      const s=await settle(page,origins,6000,input.rp);
      if(!s.ok||s.step!=='code')return {status:'refused',reason:s.ok?'no_code_box':s.reason,typed:false};
      const code=String((input.secret||{}).code||'');
      const box=await marked(s.frame,'code');
      await applyTrust(s.frame,prefs.remember_device);   // 1.7.10: the owner's remember-this-device choice, not the site's
      const codeOrigin=originOf(page.url());
      at('code:type');
      let where;try{where=await look(page,box);}catch(e){note(e);return {status:'refused',reason:'sign_in_box_hidden',typed:false};}   // 1.7.3
      await box.click({timeout:6000,...where});
      if(s.s.otp_cells)await page.keyboard.type(code,{delay:60});else await page.keyboard.type(code,{delay:KEY_DELAY});   // 1.7.1: key by key
      await sleep(400);
      if(await box.isVisible().catch(()=>false))await page.keyboard.press('Enter').catch(()=>{});
      at('code:outcome');
      const end=Date.now()+15000;
      while(Date.now()<end){await sleep(400);const t=await scan(page,[originOf(page.url())]).catch(()=>null);if(t&&!(t.ok&&t.step==='code')){
        // 1.7.2: the code box is gone because a human check took the whole page: not "signed in" (waited out if it passes by itself).
        const w=await wallState(page,Math.max(0,Math.min(5000,end-Date.now())));
        if(w==='stays')return {status:'failed',reason:WALL_REASON,typed:true,cleared:true};
        if(w==='passed')continue;
        // 1.7.10: a code typed on the identity site of a hop: signed in once the page has left it (or shows Sign out)
        // (after the prompts the owner's choices answer, such as "Is this your device?" on a second-step service's own site)
        await afterSignin(page,prefs);
        if(codeOrigin!==origins[0]&&!(await cameBack(page,codeOrigin,10000)))return {status:'failed',reason:'another_screen_after_code',typed:true,cleared:true};
        return {status:'signed_in',typed:true,cleared:true};}}
      return {status:'needs_code',reason:'code_not_accepted',typed:true,cleared:true};
    }
    if(input.op!=='fill'&&input.op!=='continue')return {status:'refused',reason:'unknown_operation',typed:false};
    const secret=input.secret||{},username=String(secret.username||''),password=String(secret.password||'');
    let typed=false;let began=Date.now();   // 1.6.1: the droplet waits 50 s for a fill; this one ends by about 45 s
    const map=input.map&&!SM.validateMap(input.map)?input.map:null;HINT=hintOf(map);
    const values={...(input.extras&&typeof input.extras==='object'?input.extras:{}),...(secret.extras&&typeof secret.extras==='object'?secret.extras:{})};
    if(input.op==='continue')return await continueStep(page,origins,input,secret,prefs,values);
    try{
      at('fill:find_form');
      let s=await findForm(page,origins,6000,siteOf(hostOf(origins[0])));
      if(s.ok&&await dismissConsent(page))s=await findForm(page,origins,4000,siteOf(hostOf(origins[0])));   // 1.7.1
      if(!s.ok)return {status:'refused',reason:s.reason,typed:false};
      if(!(await secure(page)))return {status:'refused',reason:'certificate_problem',typed:false};
      // 1.9.6: a human check that holds this form is waited for now, before the user ID or the password is typed. Up to 20 s inside
      // the time a fill has always had; as long as the server allows when it says so (hold_s, at most 240 s: that time is its own).
      // A box that may pass by itself gets 6 s; then the typing goes ahead and the button is waited for (holdForCheck).
      {const given=Math.min(Math.max(Number(input.hold_s)||0,0),240)*1000;
        const hold=await holdForCheck(page,origins,s,given||20000);
        if(hold.check&&!hold.passed&&!hold.soft)return {status:'refused',reason:'site_wants_human_check',typed:false,check:seenOf(hold.check)};
        if(hold.check){if(given)began+=hold.waited;s=await findForm(page,origins,4000,siteOf(hostOf(origins[0])));
          if(!s.ok)return {status:'refused',reason:s.reason,typed:false};}}
      // 1.7.0: extra boxes on the first screen: plain ones if the page lost them, sealed ones (a PIN) now, before the user ID.
      if(map&&!(await OKTA.detect(page))){const fx=await fillExtras(page,map.screen.fields.filter(f=>f.role==='extra'),values,true);
        if(!fx.ok)return {status:'refused',reason:fx.reason,detail:fx.detail||fx.name||'',typed:false};}
      if(await OKTA.detect(page)){
        at('fill:okta');
        typed=true;                                     // from here on a failure clears the password boxes, typed or not
        const r=await OKTA.fill(page,{origins,okOrigin:o=>okOrigin(o,origins,input.rp),clearPassword:p=>clearPassword(p,origins),username,password,prefs,deadline:Date.now()+42000});
        return r;
      }
      if(s.step==='username'){
        if(!username)return {status:'refused',reason:'site_asks_for_user_id_but_none_saved',typed:false};
        at('fill:user_id');
        await type(s.frame,page,'username',username);
        // 1.7.8 (sandbox batch 7, a portal app that replaces its sign-in form after load): before Continue, the page is read again and
        // its user box must hold what was typed. A form drawn again meanwhile, with an empty box, gets the user ID once more, once.
        // A box that holds something else is never typed into again: the run stops (not a try).
        const held=async()=>{await sleep(300);const t=await scan(page,origins).catch(()=>null);if(!t||!t.ok||t.step!=='username')return {t,n:-1};
          const n=await (await marked(t.frame,'username')).evaluate(e=>String(e.value||'').length).catch(()=>-1);return {t,n};};
        let h=await held();
        if(h.n!==username.length){
          if(h.n!==0)return {status:'refused',reason:'form_changed_while_typing',typed:false};
          at('fill:user_id_again');s=h.t;await type(s.frame,page,'username',username);h=await held();
          if(h.n!==username.length)return {status:'refused',reason:'form_changed_while_typing',typed:false};
        }
        s=h.t;
        // 1.6.1: the form's Continue / Next button (Enter only when there is none), then the password box, a code box (the site
        // chose to send a code), or a page of ways in where the password way is picked (Walmart, Best Buy, Microsoft).
        at('fill:user_id_continue');
        const r=await pressSubmit(s.frame,page,10000);
        if(r==='gate'||r==='disabled')return {status:'refused',reason:r==='gate'?'site_wants_human_check':'continue_button_never_enabled',typed:false};
        at('fill:after_user_id');
        const t0=Date.now(),home=siteOf(hostOf(origins[0]));
        const end=t0+15000;s={ok:false,reason:'password_box_not_shown'};let picked=0,lastPick=Date.now(),went=false,home1=0,phone=0;
        while(Date.now()<end){await sleep(350);const t=await scan(page,origins).catch(()=>null);if(!t)continue;
          if(t.ok&&t.step==='password'){s=t;break;}
          if(t.ok&&t.step==='code')return {status:'needs_code',typed:false};
          // 1.7.4 (N4, sandbox Nov 26): the site signed in without asking for the password (a session still open at its identity
          // provider): the page settles on a saved address with a Sign out control and no sign-in box, for over a second.
          if(!t.ok&&t.reason==='no_sign_in_fields'){const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
            if(st&&st.signout&&!st.waiting&&!st.busy&&okOrigin(originOf(page.url()),origins)){if(!home1)home1=Date.now();
              else if(Date.now()-home1>1000){at('fill:after');await afterSignin(page,prefs);return {status:'signed_in',reason:'session_already_open',typed:false,cleared:true};}}
            else home1=0;}
          // 1.7.2 (Walmart, Nov 25): after the user ID the site put a human check over the whole page. Nothing more is typed, and the
          // page stays as it is for the owner.
          if(!t.ok&&Date.now()-t0>1500&&siteOf(hostOf(page.url()))===home&&await wallState(page,3000)==='stays')return {status:'refused',reason:WALL_REASON,typed:false};
          if(!t.ok&&['wrong_address','not_https','several_password_fields','new_password_form','form_posts_elsewhere'].includes(t.reason)){s=t;break;}
          // 1.7.5 (P2, sandbox batch 5): a screen that waits for the owner's phone ("Check your phone", "Tap Yes") is not a page of
          // ways in. Before, its "Try another way" was pressed and the password used, which left a request hanging on the phone.
          if(!t.ok&&Date.now()-t0>1200){const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
            if(st&&st.phone){if(++phone>=2)break;continue;}phone=0;}
          if(picked<2&&Date.now()-lastPick>2500){const kind=await page.evaluate(PICK_PASSWORD).catch(()=>false);
            if(kind){picked++;lastPick=Date.now();at('fill:pick_password');await pressMarked(page);
              // 1.7.2: a choice in a list (not a button): if no password box came by itself, the list's own Continue, once.
              if(kind==='choice'&&!went){await sleep(1200);const t2=await scan(page,origins).catch(()=>null);
                if(!(t2&&t2.ok&&(t2.step==='password'||t2.step==='code'))&&await page.evaluate(PICK_CONTINUE).catch(()=>false)){went=true;at('fill:chooser_continue');await pressMarked(page);}}
              at('fill:after_user_id');}}}
        // 1.7.0: a screen after the user ID that is neither a password nor a code box: the sign-in agent reads it (consult).
        if(!s.ok&&s.reason==='password_box_not_shown'&&input.consult)return await unknownScreen(page,username,'after_user_id',false);
        if(!s.ok)return {status:'refused',reason:s.reason,typed:false};
        if(!(await secure(page)))return {status:'refused',reason:'certificate_problem',typed:false};
      }
      if(s.step!=='password')return {status:'refused',reason:'no_password_box',typed:false};
      // 1.3.2 (live test, QuizBank): a page with an empty user box and a login saved without a user ID would submit a password
      // with no name and only ever get "incorrect". Refuse before typing, unless the owner marked the site as password-only.
      if(s.s.user&&s.s.user_empty&&!username&&!input.no_user)return {status:'refused',reason:'no_user_id_saved',typed:false};
      // 1.7.4 (N6, sandbox Nov 26): a form that an app draws again while the driver types (the boxes it typed into replaced by empty
      // ones) gets the user ID and password once more, once: before the submit when the change is seen then, or after it when the
      // site never answered what was sent. Neither is a refusal by the site, and neither counts as a try.
      let retried=false,out=null;
      const gone=async()=>{const cleared=await clearPassword(page,origins);return {status:'failed',reason:'form_changed_while_typing',typed:true,cleared};};
      for(;;){
        const userHere=!!(s.s.user&&s.s.user_empty&&username);
        if(userHere)await type(s.frame,page,'username',username);
        // 1.6.1: "Remember me" / "Keep me signed in" follows the owner's choice for this login; otherwise it is left as the site set it.
        if(s.s.remember&&prefs.keep_signed_in&&!s.s.remember_checked)await tick(await marked(s.frame,'remember'));   // 1.7.3: by its label when the real box is invisible
        // Last look before typing: same address, one password box, nothing changed under us.
        const last=await scan(page,origins);
        if(!last.ok||last.step!=='password'){if(retried)return await gone();return {status:'refused',reason:last.ok?'page_changed':last.reason,typed:false};}
        typed=true;
        at(retried?'fill:password_again':'fill:password');PW_ORIGIN=originOf(page.url());
        await type(last.frame,page,'password',password);
        const check=await (await marked(last.frame,'password')).evaluate(e=>e.value.length).catch(()=>-1);
        // a moment for a form that draws itself again as typing begins, then the boxes typed into are looked at again
        let k=null;if(check===password.length){await sleep(700);k=await typedState(page,password.length);}
        if(check!==password.length||!intact(k,userHere)){
          if(!retried){retried=true;at('fill:retype');s=await settle(page,origins,4000);if(s.ok&&s.step==='password')continue;return await gone();}
          if(check!==password.length){const cleared=await clearPassword(page,origins);return {status:'failed',reason:'not_typed_as_expected',typed:true,cleared};}
          return await gone();
        }
        const before=last.s.said;
        await page.evaluate(()=>document.documentElement.setAttribute('data-procurator-doc','1')).catch(()=>{});   // 1.7.4: this document
        // 1.6.1: the form's own button once it can be pressed, waiting as long as the 45 s allow after keeping 16 s for the result
        // (the owner may tick a visible "I am human" box at the computer meanwhile). Never pressed: nothing was sent, not a failed try.
        at('fill:submit');
        const chk=await checkSeen(page).catch(()=>'');   // 1.7.5: what stood on the page before the form was sent
        const pressed=await pressSubmit(last.frame,page,Math.max(3000,Math.min(last.s.widget?40000:20000,45000-(Date.now()-began)-16000)));
        if(pressed==='gate'||pressed==='disabled'){const cleared=await clearPassword(page,origins);
          return {status:'failed',reason:pressed==='gate'?'site_wants_human_check':'submit_never_enabled',typed:true,cleared};}
        at('fill:outcome');
        out=await outcome(page,origins,Math.max(6000,Math.min(15000,45000-(Date.now()-began)-2000)),before,password.length,chk);
        if(out.status==='failed'&&out.reason==='form_changed_while_typing'&&!retried&&Date.now()-began<24000){
          retried=true;at('fill:retype');s=await settle(page,origins,4000);if(s.ok&&s.step==='password')continue;}
        break;
      }
      if(out.status==='failed'){const cleared=await leave(page,origins,out);return {...out,typed:true,cleared};}
      at('fill:after');
      // 1.7.18 (Nov 30 night, pet insurance on the PC, twice: "signed in" while the page asked "Please verify your identity"): the boxes
      // are gone, but the page may still be on its way to the screen that asks. It is watched until it has stayed the same for 3 s
      // (at least 6 s in all, at most 12 s and never past this run's time), and the checks below read what it settled on.
      if(out.status==='signed_in')await settleAfterPassword(page,origins,input.rp,Math.min(12000,Math.max(0,45000-(Date.now()-began)-5000)));
      // 1.7.5 (H5, sandbox batch 6): the boxes are gone because the site refused the request ("We can't process your request right
      // now", with a reference number). That is the site's problem or its background check, never "signed in", and not a try.
      if(out.status==='signed_in'){const st=await page.evaluate(SM.AFTER_STATE).catch(()=>null);
        if(st&&st.refused)return {status:'failed',reason:'site_had_a_problem',typed:true,cleared:true};}
      if(out.status==='signed_in')await afterSignin(page,prefs);
      // 1.7.0: the password box is gone, but the page may be one more step of the sign-in (choose an account type, a notice).
      // 1.7.4 (F1): an approval waiting on the phone, "Is this your device?" left unanswered, "Where should we send your code?" or a page
      // that never settled is such a step too. Without the sign-in agent the run stops there (not a try), never "signed in".
      // 1.7.9: "How would you like to receive the code?" is the owner's choice, made on the phone page. Before, it was an unknown
      // screen, and the sign-in agent took it for a code screen: the owner was asked for a code nobody had sent.
      if(out.status==='signed_in'||out.status==='needs_code'){const ch=await codeChooser(page,origins,input.rp);
        if(ch&&!ch.ways.length&&out.status==='signed_in'){   // 1.7.12: it asks how to verify and no way could be read: another step
          const diag=await chooserDiag(page);
          return {...(input.consult?await unknownScreen(page,username,'after_password',true):{status:'failed',reason:'another_screen_after_password',typed:true,cleared:true}),detail:'asks, no way read',...(diag?{diag}:{})};}
        if(ch&&ch.ways.length)return {status:'needs_choice',detail:'ways '+ch.ways.map(x=>x.how).join(',')+(ch.send?' send':''),reason:'site_asks_where_to_send_code',typed:true,cleared:true,choices:ch.ways.map(({id,kind,label})=>({id,kind,label})),question:ch.question||'',remember:!!ch.remember};}
      if(out.status==='signed_in'&&PW_ORIGIN&&PW_ORIGIN!==origins[0]&&!(await cameBack(page,PW_ORIGIN,Math.max(2000,Math.min(12000,45000-(Date.now()-began)-3000)))))
        // the page there may list other organisations or people (a linked-accounts list): it is never sent to the sign-in agent
        return {status:'failed',reason:'another_screen_on_identity_site',typed:true,cleared:true};
      if(out.status==='signed_in'&&await looksLikeAnotherStep(page)){
        const diag=await chooserDiag(page);
        return {...(input.consult?await unknownScreen(page,username,'after_password',true):{status:'failed',reason:'another_screen_after_password',typed:true,cleared:true}),...(diag?{diag}:{})};}
      return {status:out.status,typed:true,cleared:true};
    }catch(e){
      note(e);
      if(e&&e.code==='sign_in_box_hidden')return await hiddenBox(page,origins);   // 1.7.3
      const cleared=typed?await clearPassword(page,origins).catch(()=>false):true;
      return {status:'failed',reason:e&&e.code==='not_typed_as_expected'?'not_typed_as_expected':'driver_error',typed,cleared};
    }
  }finally{await browser.close().catch(()=>{});}
}

let raw='';process.stdin.setEncoding('utf8');process.stdin.on('data',d=>{raw+=d;});
process.stdin.on('end',async()=>{
  // 1.9.9: a page can keep Chrome busy so that no question to it is answered. A step that types nothing then ends by itself, before the server
  // stops waiting for it, and the next step looks at the page anew (an insurer's Log in, Dec 31: 75 seconds without an answer).
  const LIMIT={prepare:55000,pt_press:40000,pt_again:40000,pt_marks:24000};
  let out;try{const input=JSON.parse(raw),ms=input.op==='prepare'&&input.point!==true?0:Number(process.env.PROCURATOR_VAULT_LIMIT_MS)||LIMIT[input.op];
    out=await (ms&&LIMIT[input.op]?Promise.race([main(input),sleep(ms).then(()=>({ok:false,reason:'place_changed',slow:true}))]):main(input));}catch(e){note(e);out={ok:false,status:"failed",reason:"driver_error",typed:false};}
  // 1.7.2: every answer says where the run stopped and, after an error, what it said (masked). For the worker's log only.
  out={...out,at:AT,...(ERR?{err:ERR}:{})};
  // 1.7.8 (Mac worker log, Nov 26: "vault outline -: failed ... the driver gave no answer (exit 0)", twice): on macOS a pipe is
  // written asynchronously, so exiting right after write() cut off a large answer (an outline with its masked screenshot) and the
  // worker read nothing. Exit only once the answer has been handed to the pipe, as the page driver (runner.cjs) does.
  raw='';MASK.length=0;process.stdout.write(JSON.stringify(out)+'\n',()=>process.exit(0));
});
