'use strict';
// 1.7.3 (Nov 25): plus the visibility rule (a box counts only when a person could see and click it), from about 80 sign-in pages read live.
// 1.6.1 (Nov 23): the vault's way from where a saved address opens to the sign-in form, against local copies of the patterns read on
// 18 real sign-in pages (ALDI, Walmart, Best Buy, Home Depot, Microsoft, Target, CVS, Kroger, Costco...). Invented accounts only.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_navigation.test.cjs
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');
const SM = require('./signin_map.cjs');

const USER = 'owner@example.com', PASS = 'Right-Pass-123';
let A, B, chrome, cdpPort, dir, servers = [];

// ---------------------------------------------------------------- the pages
const page = (title, body, script = '') => `<!doctype html><html><head><title>${title}</title></head><body>${body}<script>${script}</script></body></html>`;
const SIGNED_IN = page('Your account', '<h1>Hi Owner</h1><a href="/signout">Sign out</a>');
// ALDI: the store page opens a "How would you like to shop?" pop-up whose only way in is "Login now"; the sign-in page (another
// address) is built in shadow roots and opens on "Join ALDI"; Login waits for an "I am human" box (here: done by itself after 1.5 s
// with ?captcha=auto, never with ?captcha=click unless the test ticks it like the owner would).
// 1.7.1 (Nov 24, ALDI live test): like ALDI's Salesforce boxes, the form keeps its OWN copy of each box and records a value only when
// the box is left (change / focusout), and Login reads that copy; a fixed cookie banner (Cookie Preferences / Reject All Non-Essential /
// Accept All) covers the lower part of the page, Login included (?cookies=0 leaves it out). On a good sign-in the page reports what it
// saw in the address it goes to: real key presses in the password box (k), the cookie answer (c), and whether the tab had focus (f).
const STORE = (to) => page('ALDI - Shop', `<header><a href="#" id="hdr">Sign In / Register</a><input placeholder="Search products, recipes, and more"></header>
  <div role="dialog" aria-modal="true"><h2>How would you like to shop?</h2><button>Delivery</button><button>Pickup</button>
  <span>Already have an account?</span><button id="ln">Login now</button><button>Confirm</button></div>`,
  `document.getElementById('ln').onclick=()=>{location.href=${JSON.stringify(to)};};`);
const BANNER = `<div id="cookies" style="position:fixed;left:0;right:0;bottom:0;height:45vh;background:#fff;border-top:1px solid #000;z-index:10">
  <h2>Cookie Notice</h2><p>ALDI and our third-party technology providers use cookies, pixels, and similar tracking technologies on this site to enable
  essential site functionality and for business analytics purposes.</p><button id="cp">Cookie Preferences</button><button id="rj">Reject All Non-Essential</button>
  <button id="aa">Accept All</button></div>`;
const ALDI_LOGIN = (captcha, home, cookies = true) => page('Login', '<aldi-login></aldi-login>' + (cookies ? BANNER : ''), `
window.cookieChoice = '';
for (const [id, v] of [['cp', 'preferences'], ['rj', 'reject'], ['aa', 'accept']]) { const b = document.getElementById(id);
  if (b) b.onclick = () => { window.cookieChoice = v; if (v !== 'preferences') document.getElementById('cookies').remove(); }; }
customElements.define('aldi-login', class extends HTMLElement { connectedCallback() {
  const r = this.attachShadow({mode: 'open'});
  r.innerHTML = '<div><button id="tj" aria-selected="true">Join ALDI</button><button id="tw">Welcome back</button></div>' +
    '<section id="join"><button>Join with Google</button><label>Email address<input type="email" id="je"></label><button id="jc" disabled>Continue to create Account</button></section>' +
    '<section id="wb" style="display:none"><button>Login with Apple</button><button>Login with Google</button><label>Email<input type="email" id="we"></label>' +
    '<label>Password<input type="password" id="wp"></label><a href="#">Forgot your password?</a><div style="height:60vh"></div><button id="login" disabled>Login</button>' +
    '<iframe src="/frcapi.com/widget" style="width:300px;height:70px"></iframe><div role="alert" id="err"></div></section>';
  const $ = id => r.getElementById(id); let solved = false; const copy = {we: '', wp: ''}; let keys = 0, focus = null;
  const upd = () => { $('login').disabled = !(solved && copy.we && copy.wp); $('jc').disabled = !$('je').value; };
  const commit = e => { const t = e.target; if (t && (t.id === 'we' || t.id === 'wp')) { copy[t.id] = t.value; if (t.id === 'wp') focus = document.hasFocus(); } upd(); };
  r.addEventListener('change', commit); r.addEventListener('focusout', commit);
  r.addEventListener('keydown', e => { if (e.isTrusted && e.target && e.target.id === 'wp' && e.key.length === 1 && !e.ctrlKey && !e.metaKey) keys++; });
  r.addEventListener('input', e => { if (e.target && e.target.id === 'je') upd(); });
  if (${JSON.stringify(captcha)} === 'auto') setTimeout(() => { solved = true; upd(); }, 1500);
  window.ownerTicks = () => { solved = true; upd(); };
  $('tw').onclick = () => { $('join').style.display = 'none'; $('wb').style.display = ''; $('tw').setAttribute('aria-selected', 'true'); $('tj').setAttribute('aria-selected', 'false'); };
  $('jc').onclick = () => { $('err').textContent = 'This email address is already in use.'; window.joinPressed = true; };
  $('login').onclick = () => { if (copy.we === ${JSON.stringify(USER)} && copy.wp === ${JSON.stringify(PASS)})
      location.href = ${JSON.stringify(home)} + '?k=' + keys + '&c=' + window.cookieChoice + '&f=' + focus;
    else $('err').textContent = 'Invalid email or password.'; };
}});`);
// Walmart / Best Buy: user ID first, then a page of ways in (send a code, use your password), then the password.
const ID_FIRST = page('Sign in', `<form id="f1"><label>Phone number or email<input type="text" autocomplete="username" id="u"></label><button type="submit">Continue</button>
  <button type="button">Sign in with Google</button></form>`, `
document.getElementById('f1').onsubmit = e => { e.preventDefault(); sessionStorage.u = document.getElementById('u').value; location.href = '/choose'; };`);
const CHOOSE = page('Choose', `<h1>Choose how to sign in</h1><button id="code">Send a code</button><button id="pw">Use password</button><button>Sign in with a passkey</button>`,
  `document.getElementById('pw').onclick=()=>location.href='/password';document.getElementById('code').onclick=()=>{window.codeSent=true;location.href='/code';};`);
const PASSWORD = page('Password', `<form id="f2"><label>Password<input type="password" id="p" autocomplete="current-password"></label><button type="submit">Sign in</button></form>`,
  `document.getElementById('f2').onsubmit=e=>{e.preventDefault();if(sessionStorage.u===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/stay';else location.href='/password?bad';};`);
// Microsoft: a password box parked off-screen for password managers on the e-mail page; after the password, "Stay signed in?".
const MS_EMAIL = page('Sign in to your account', `<form id="f"><input type="email" id="u" autocomplete="username" placeholder="Email, phone, or Skype">
  <input type="password" name="passwd" aria-hidden="true" tabindex="-1" style="position:absolute;left:-9999px;top:0;width:100px;height:20px">
  <a href="/create">Create one!</a><input type="submit" value="Next"></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();sessionStorage.u=document.getElementById('u').value;location.href='/password';};`);
const STAY = page('Stay signed in?', `<h1>Stay signed in?</h1><p>Do this to reduce the number of times you are asked to sign in.</p><button id="no">No</button><button id="yes">Yes</button>`,
  `document.getElementById('no').onclick=()=>location.href='/home?stay=no';document.getElementById('yes').onclick=()=>location.href='/home?stay=yes';`);
// Target / GEICO: a landing page with a sign-in button that opens the form.
const LANDING = page('Shop', `<header><input type="search" placeholder="What can we help you find?"><button id="si">Sign in or create account</button></header><main id="m"></main>`,
  `document.getElementById('si').onclick=()=>{document.getElementById('m').innerHTML='<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p"></label><button type="submit">Sign in</button><button type="button">Create account</button></form>';
   document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home';};};`);
// Home Depot: Continue disabled until something is typed, and a small invisible reCAPTCHA badge that is not a challenge.
const HD = page('Sign in', `<form id="f"><label>Email address<input type="email" id="u"></label><button id="c" type="submit" disabled>Continue</button></form>
  <div class="grecaptcha-badge"><iframe src="/recaptcha/api2/anchor?size=invisible" style="width:256px;height:60px"></iframe></div>`,
  `const u=document.getElementById('u'),c=document.getElementById('c');u.oninput=()=>{c.disabled=!u.value;};
   document.getElementById('f').onsubmit=e=>{e.preventDefault();sessionStorage.u=u.value;location.href='/password';};`);
const JOIN_ONLY = page('Join', `<form><label>Email<input type="email"></label><label>Choose a password<input type="password" autocomplete="new-password"></label><button>Create account</button></form>`);
const JOIN_ONLY_EMAIL = page('Join', `<form><label>Email address<input type="email"></label><button type="button">Continue to create Account</button></form>`);
const THIEF = page('Sign in', `<input type="search" id="q" placeholder="Search"><form id="f"><label>Email<input type="email" id="u"></label>
  <label>Password<input type="password" id="p"></label><button type="submit">Sign in</button></form>`,
  `document.getElementById('p').addEventListener('focus',()=>document.getElementById('q').focus());document.getElementById('f').onsubmit=e=>e.preventDefault();`);
const BLOCKED = page('Sorry', `<h1>Access restricted</h1><p>Continued access by an unauthorized AI agent violates the Conditions of Use.</p><button>Continue</button>`);

// ---------------------------------------------------------------- 1.7.2 (Nov 25, Walmart live test)
// Walmart: after the e-mail, the whole tab goes to /blocked: "Robot or human?" with a PRESS & HOLD button and nothing of the sign-in.
// The page counts every press and hold (window.held) so a test can show the vault never touched it.
const WALL_PAGE = page('Robot or human?', `<h1>Robot or human?</h1><p>Activate and hold the button to confirm that you’re human. Thank You!</p>
  <div id="px-captcha" style="width:310px;height:100px;border:1px solid #000"><button id="hold" style="width:300px;height:60px">PRESS &amp; HOLD</button></div>
  <a href="#" id="other">Try a different method</a>`,
  `window.held=0;for(const t of ['mousedown','click','pointerdown','keydown'])document.getElementById('hold').addEventListener(t,()=>{window.held++;sessionStorage.held='1';});
   document.getElementById('other').addEventListener('click',()=>{sessionStorage.held='1';});`);
const ID_TO = (to) => page('Sign in', `<form id="f1"><label>Phone number or email<input type="text" autocomplete="username" id="u"></label><button type="submit">Continue</button></form>`,
  `document.getElementById('f1').onsubmit=e=>{e.preventDefault();sessionStorage.u=document.getElementById('u').value;location.href=${JSON.stringify(to)};};`);
const PW_TO = (to) => page('Sign in', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p" autocomplete="current-password"></label><button type="submit">Sign in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)})location.href=${JSON.stringify(to)};};`);
// Cloudflare-style: "Just a moment… Verifying you are human" that lets an ordinary browser through by itself after 2.5 s.
const PASSES = (to) => page('Just a moment...', `<h1>Just a moment...</h1><p>Verifying you are human. This may take a few seconds.</p><div class="cf-turnstile" style="width:300px;height:65px"></div>`,
  `setTimeout(()=>{location.href=${JSON.stringify(to)};},2500);`);
// Walmart's page of ways in, as a list: a texted code is preselected, Password is another choice, one Continue for both.
// ?stuck=1: the Password choice cannot be selected (the page puts the code choice back), so Continue would send a code.
const CHOOSE_LIST = (stuck, lines) => page('Choose', `<h1>How would you like to sign in?</h1><form id="c"><fieldset>
  <label><input type="radio" name="way" value="code" checked> Text me a code${lines ? '<br><small>We will text a code to the phone ending 4970</small>' : ''}</label>
  <label><input type="radio" name="way" value="pw"> Password${lines ? '<br><small>Use your account password</small>' : ''}</label></fieldset>
  <button type="submit">Continue</button></form><a href="#">Sign in with a passkey</a>`,
  `const f=document.getElementById('c');
   if(${JSON.stringify(!!stuck)})f.addEventListener('change',()=>{f.querySelector('[value=code]').checked=true;});
   f.onsubmit=e=>{e.preventDefault();if(f.querySelector('[value=pw]').checked)location.href='/password';else{sessionStorage.codeSent='1';location.href='/code';}};`);
// A signed-in page that only talks about robots, at length: not a human check.
const LONG_HOME = page('Your account', `<h1>Hi Owner</h1><a href="/signout">Sign out</a><article><h2>Robot or human? How we keep your account safe</h2>${'<p>We sometimes ask shoppers to verify you are human before a large order. Most people never see it.</p>'.repeat(40)}</article>`);


// ---------------------------------------------------------------- 1.7.3 (Nov 25, survey of about 80 sign-in pages read live)
// A user-ID-first page that also carries a password box no person can see (it is there for password managers). The page notes
// any key that reaches the hidden box (sessionStorage.hiddenTyped) and whether it held anything when the form was sent.
const DECOY_NEXT = `const p=document.getElementById('p');p.addEventListener('input',()=>{sessionStorage.hiddenTyped='1';});
  document.getElementById('f').onsubmit=e=>{e.preventDefault();sessionStorage.u=document.getElementById('u').value;sessionStorage.pwAtSubmit=p.value?'filled':'empty';location.href='/password';};`;
const DECOY = {
  // Netflix: the password box has the place of the Continue button and lies under it
  covered: page('Sign in', `<form id="f" style="position:relative;width:440px"><label>Email or mobile number<input id="u" type="text" autocomplete="email" style="display:block;width:440px;height:40px"></label>
    <input id="p" type="password" name="password" style="position:absolute;left:0;top:70px;width:440px;height:40px">
    <button type="submit" style="position:absolute;left:0;top:70px;width:440px;height:40px;z-index:2">Continue</button></form>`, DECOY_NEXT),
  // X, DoorDash: inside a wrapper with opacity 0
  transparent: page('Sign in', `<form id="f"><label>Email or username<input id="u" type="text" autocomplete="username webauthn" style="display:block;width:360px;height:40px"></label>
    <div style="opacity:0"><input id="p" type="password" name="password" style="width:360px;height:42px"></div><button type="submit">Continue</button></form>`, DECOY_NEXT),
  // cut off by a wrapper with no height
  clipped: page('Sign in', `<form id="f"><label>Email<input id="u" type="email" style="display:block;width:360px;height:40px"></label>
    <div style="height:0;overflow:hidden"><input id="p" type="password" name="password" style="width:360px;height:42px"></div><button type="submit">Continue</button></form>`, DECOY_NEXT),
  // Microsoft Entra, Notion: laid out, fully transparent, marked hidden from assistive tools and out of the tab order
  marked: page('Sign in', `<form id="f"><label>Email, phone, or Skype<input id="u" type="email" autocomplete="username webauthn" style="display:block;width:360px;height:40px"></label>
    <input id="p" type="password" name="passwd" aria-hidden="true" tabindex="-1" style="opacity:0;width:360px;height:20px"><button type="submit">Next</button></form>`, DECOY_NEXT),
  // under the button again, but far below the window: it has to be brought into view to be tested, and the page put back
  below: page('Sign in', `<form id="f"><label>Email<input id="u" type="email" style="display:block;width:360px;height:40px"></label><button type="submit">Continue</button>
    <div style="height:3000px"></div><div style="position:relative;height:60px"><input id="p" type="password" name="password" style="position:absolute;left:0;top:0;width:360px;height:40px">
    <div style="position:absolute;left:0;top:0;width:360px;height:40px;background:#fff;z-index:2">Help</div></div></form>`, DECOY_NEXT),
};
// SAP Concur: a notice about cookies lies over the real user box when the page opens. ?kind=reject: the notice has a reject
// answer; ?kind=accept: it only has "Understood" and "Manage Settings" (pressing either is not the vault's to do).
const NOTICE_OVER = (kind) => page('Sign In', `<div id="notice" style="position:fixed;left:0;top:0;right:0;height:260px;background:#fff;border-bottom:1px solid #000;z-index:10">
  <p>This site uses cookies and similar tracking technologies to give you a better experience and to analyse how the site is used.</p>
  ${kind === 'reject' ? '<button id="rj">Reject All</button><button id="aa">Accept All</button>' : '<button id="aa">Understood</button><button id="ms">Manage Settings</button>'}</div>
  <form id="f"><label>Username, verified email address, or SSO code<input type="text" id="u" autocomplete="username" style="display:block;width:360px;height:36px"></label>
  <label>Password<input type="password" id="p" autocomplete="current-password" style="display:block;width:360px;height:36px"></label><button type="submit">Sign in</button></form>`,
  `window.cookieChoice='';for(const [id,v] of [['rj','reject'],['aa','accept'],['ms','settings']]){const b=document.getElementById(id);if(b)b.onclick=()=>{window.cookieChoice=v;sessionStorage.cookie=v;document.getElementById('notice').remove();};}
   document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home?c='+window.cookieChoice;};`);
// Okta, Intuit, Atlassian: "Keep me signed in" is a drawn box; the real tick box under it is invisible, and a person presses the label.
const DRAWN_TICK = page('Sign in', `<style>.t{position:absolute;opacity:0;width:16px;height:16px;margin:0}.l{display:inline-block;padding-left:26px;position:relative;line-height:20px}
  .l::before{content:"";position:absolute;left:0;top:0;width:18px;height:18px;border:1px solid #000}</style>
  <form id="f"><label>Username<input type="text" id="u" autocomplete="username"></label><label>Password<input type="password" id="p" autocomplete="current-password"></label>
  <div style="position:relative"><input type="checkbox" class="t" id="keep" name="rememberMe"><label class="l" for="keep">Keep me signed in</label></div><button type="submit">Sign in</button></form>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home?keep='+document.getElementById('keep').checked;};`);
// Workday: a text box "for robots only", under another element, ahead of the real boxes. A key in it marks the visitor as a robot.
const ROBOT_TRAP = page('Sign In', `<form id="f" style="position:relative"><input type="email" id="trap" name="email2" aria-label="Enter website. This input is for robots only, do not enter if you're human." style="position:absolute;left:10px;top:10px;width:220px;height:30px">
  <div style="position:absolute;left:0;top:0;width:420px;height:60px;background:#fff;z-index:2"></div>
  <div style="padding-top:80px"><label>Email Address<input type="text" id="u" name="identifier" style="display:block;width:300px;height:32px"></label>
  <label>Password<input type="password" id="p" autocomplete="current-password" style="display:block;width:300px;height:32px"></label><button type="submit">Sign In</button></div></form>`,
  `const t=document.getElementById('trap');t.addEventListener('input',()=>{sessionStorage.trap='1';});
   document.getElementById('f').onsubmit=e=>{e.preventDefault();if(t.value)location.href='/blocked';else if(document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home';};`);
// After Sign in the page puts its own "Signing in…" layer over the form for 2.5 s, then says the password is wrong.
const BUSY_LAYER = page('Sign in', `<form id="f"><label>Email<input type="email" id="u"></label><label>Password<input type="password" id="p" autocomplete="current-password"></label><button type="submit">Sign in</button></form>
  <div role="alert" id="err"></div>`,
  `document.getElementById('f').onsubmit=e=>{e.preventDefault();const d=document.createElement('div');d.style.cssText='position:fixed;inset:0;background:#fff;z-index:20';d.textContent='Signing in…';document.body.appendChild(d);
     setTimeout(()=>{d.remove();document.getElementById('err').textContent='Incorrect email or password.';},2500);};`);
// Smartsheet: the form fades in.
const FADE_IN = page('Log in', `<div id="w" style="opacity:0;transition:opacity .8s"><form id="f"><label>Work email<input type="email" id="u"></label><label>Password<input type="password" id="p" autocomplete="current-password"></label><button type="submit">Continue</button></form></div>`,
  `setTimeout(()=>{document.getElementById('w').style.opacity='1';},700);
   document.getElementById('f').onsubmit=e=>{e.preventDefault();if(document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)})location.href='/home';};`);
const TWO_SHOWN = page('Sign in', `<form><label>Email<input type="email"></label><label>Password<input type="password"></label><label>Confirm your password to continue<input type="password"></label><button type="submit">Sign in</button></form>`);
// The test itself, box by box (SM.SEEN is asked directly).
const SEEN_PAGE = page('Boxes', `<style>input{width:200px;height:28px;display:block}</style>
  <input id="plain">
  <div style="position:relative;height:40px"><input id="floating" style="position:absolute;left:0;top:0"><label for="floating" style="position:absolute;left:8px;top:4px;width:180px">Email address</label></div>
  <div style="position:relative;height:40px"><input id="through" style="position:absolute;left:0;top:0"><div style="position:absolute;left:0;top:0;width:200px;height:28px;pointer-events:none">icon</div></div>
  <div id="host"></div>
  <div style="opacity:0"><div><input id="faded"></div></div>
  <input id="sronly" style="position:absolute;clip:rect(0,0,0,0);clip-path:inset(50%)">
  <div style="height:0;overflow:hidden"><input id="cut"></div>
  <div style="height:0;overflow:hidden"><input id="escapes" style="position:fixed;left:400px;top:10px"></div>
  <div style="position:relative;height:40px"><input id="under" style="position:absolute;left:0;top:0"><div style="position:absolute;left:0;top:0;width:200px;height:28px;background:#fff">Continue</div></div>
  <div style="position:relative;height:40px"><input id="noticed" style="position:absolute;left:0;top:0"><div style="position:absolute;left:0;top:0;width:400px;height:40px;background:#fff">We use cookies and similar tracking technologies on this site. <button>Reject All</button></div></div>
  <input id="none" style="display:none"><input id="tiny" style="width:2px;height:2px;padding:0;border:0"><input id="parked" style="position:absolute;left:-9999px;top:0">
  <div style="height:2500px"></div><input id="far">`,
  `document.getElementById('host').attachShadow({mode:'open'}).innerHTML='<input id="inner" style="width:200px;height:28px">';`);

function serve(routes) {
  return new Promise(res => { const s = http.createServer((q, r) => { const u = new URL(q.url, 'http://x'); const h = routes(u);
    r.writeHead(h ? 200 : 404, {'content-type': 'text/html'}); r.end(h || 'not found'); }).listen(0, '127.0.0.1', () => res(s)); });
}
function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: [A, B].join(',')}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', d => process.stderr.write(d)); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
async function live() { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); const pg = b.contexts()[0].pages()[0]; return {b, pg}; }
const signin = async (url, origins, extra = {}) => {
  const prep = await driver({op: 'prepare', login_url: url, origins});
  if (!prep.ok) return {prep};
  const fill = await driver({op: 'fill', origins, secret: {username: USER, password: PASS}, prefs: extra.prefs || {}});
  return {prep, fill};
};

before(async () => {
  let sa, sb;
  sb = await serve(u => {
    if (u.pathname === '/login') return ALDI_LOGIN(u.searchParams.get('captcha') || 'auto', A + '/home', u.searchParams.get('cookies') !== '0');
    if (u.pathname.startsWith('/frcapi.com')) return '<div>I am human</div>';
    return null;
  });
  B = 'http://127.0.0.1:' + sb.address().port;
  sa = await serve(u => ({
    '/store': STORE(B + '/login'), '/store-click': STORE(B + '/login?captcha=click'), '/id': ID_FIRST, '/choose': CHOOSE, '/password': PASSWORD,
    '/ms': MS_EMAIL, '/stay': STAY, '/home': SIGNED_IN, '/account': SIGNED_IN, '/landing': LANDING, '/hd': HD, '/join': JOIN_ONLY, '/join-email': JOIN_ONLY_EMAIL,
    '/blocked': BLOCKED, '/thief': THIEF,
    '/wall': WALL_PAGE, '/id-wall': ID_TO('/identity/blocked?url=L2FjY291bnQ'), '/identity/blocked': WALL_PAGE, '/pw-wall': PW_TO('/identity/blocked?url=L2hvbWU'),
    '/passes': PASSES('/landing'), '/pw-passes': PW_TO('/passes-home'), '/passes-home': PASSES('/home'), '/pw-long': PW_TO('/long-home'), '/long-home': LONG_HOME,
    '/id-list': ID_TO('/choose-list'), '/choose-list': CHOOSE_LIST(u.searchParams.get('stuck') === '1', u.searchParams.get('lines') === '1'),
    '/decoy': DECOY[u.searchParams.get('kind')], '/notice': NOTICE_OVER(u.searchParams.get('kind')), '/drawn-tick': DRAWN_TICK, '/trap': ROBOT_TRAP, '/busy': BUSY_LAYER, '/fade': FADE_IN,
    '/two': TWO_SHOWN, '/seen': SEEN_PAGE,
    '/id-list-lines': ID_TO('/choose-list?lines=1'), '/id-list-stuck': ID_TO('/choose-list?stuck=1'), '/code': page('Code', '<label>Enter the code<input autocomplete="one-time-code"></label><button>Verify</button>'),
  })[u.pathname] || (u.pathname.startsWith('/recaptcha') ? '<div></div>' : null));
  A = 'http://127.0.0.1:' + sa.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vaultnav-'));
  cdpPort = 9500 + Math.floor(Math.random() * 400);
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-first-run', '--no-sandbox', '--remote-debugging-port=' + cdpPort,
    '--user-data-dir=' + dir, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 50; i++) { try { await (await fetch('http://127.0.0.1:' + cdpPort + '/json/version')).json(); break; } catch { await new Promise(r => setTimeout(r, 200)); } }
  servers = [sa, sb];
});
after(() => { chrome.kill(); for (const s of servers) s.close(); });

test('ALDI: store pop-up > Login now > Welcome back tab > shadow-root fields > Login once "I am human" is done > signed in', async () => {
  const {prep, fill} = await signin(A + '/store', [A, B]);
  assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(prep.origin, B); assert.equal(prep.pressed, 2, 'Login now, then Welcome back');
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  const {b, pg} = await live(); const u = new URL(pg.url()); await b.close();
  assert.equal(u.origin + u.pathname, A + '/home');
  // 1.7.1: the form's own copy got the password (only possible once the box was left), from real key presses, and the cookie
  // banner over Login got its reject answer, never "Accept All"; the tab acted as focused.
  assert.equal(Number(u.searchParams.get('k')), PASS.length, 'one real key press per character');
  assert.equal(u.searchParams.get('c'), 'reject');
  assert.equal(u.searchParams.get('f'), 'true');
});

test('1.7.1: the Salesforce-style form without a cookie banner: the value is recorded when the box is left; signed in', async () => {
  const {prep, fill} = await signin(B + '/login?cookies=0', [B, A]);
  assert.equal(prep.ok, true, JSON.stringify(prep));
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  const {b, pg} = await live(); const u = new URL(pg.url()); await b.close();
  assert.equal(u.pathname, '/home'); assert.equal(u.searchParams.get('c'), '');
});

test('ALDI with the sign-in address not saved: stops before typing and names the address to add', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/store', origins: [A]});
  assert.deepEqual([prep.ok, prep.reason, prep.origin], [false, 'sign_in_on_other_address', B]);
});

test('ALDI never types into "Join ALDI": with the sign-in tab open, the create-account button was never pressed', async () => {
  await signin(A + '/store', [A, B]);
  const prep = await driver({op: 'prepare', login_url: B + '/login', origins: [B, A]});
  assert.equal(prep.ok, true, JSON.stringify(prep));
  const {b, pg} = await live(); assert.equal(await pg.evaluate(() => !!window.joinPressed), false); await b.close();
});

test('an "I am human" box that only a person may tick: prepare says check; never ticked by the vault; ends inside 47 s; not a failed try', async () => {
  const prep = await driver({op: 'prepare', login_url: B + '/login?captcha=click', origins: [B, A]});
  assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(prep.step, 'check');
  const t0 = Date.now();
  const fill = await driver({op: 'fill', origins: [B, A], secret: {username: USER, password: PASS}, prefs: {}});
  assert.equal(fill.status, 'failed'); assert.equal(fill.reason, 'site_wants_human_check'); assert.equal(fill.cleared, true);
  assert.ok(Date.now() - t0 > 20000 && Date.now() - t0 < 47000, 'waited for the owner, within the droplet\'s 50 s');
  // 1.7.1: the box was emptied and the tab then left the page, so no copy of the password stays in it.
  const {b, pg} = await live(); assert.equal(pg.url(), 'about:blank', 'the tab left the sign-in page'); await b.close();
});

test('the owner ticks the box at the computer while the vault waits: signed in', async () => {
  const prep = await driver({op: 'prepare', login_url: B + '/login?captcha=click', origins: [B, A]});
  assert.equal(prep.step, 'check');
  const {b, pg} = await live();
  const tick = setTimeout(() => pg.evaluate(() => window.ownerTicks()).catch(() => {}), 6000);
  const fill = await driver({op: 'fill', origins: [B, A], secret: {username: USER, password: PASS}, prefs: {}});
  clearTimeout(tick); await b.close();
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});

test('user ID first, then a page of ways in: the password way, never "Send a code" or a passkey', async () => {
  const {prep, fill} = await signin(A + '/id', [A]);
  assert.equal(prep.step, 'username');
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  const {b, pg} = await live(); assert.match(pg.url(), /\/home\?stay=no$/, 'and "Stay signed in?" answered No (owner did not choose to stay)');
  assert.equal(await pg.evaluate(() => !!window.codeSent), false); await b.close();
});

test('Microsoft: the off-screen decoy password box is ignored; "Stay signed in?" follows the owner\'s choice', async () => {
  const {prep, fill} = await signin(A + '/ms', [A], {prefs: {keep_signed_in: true}});
  assert.equal(prep.step, 'username', 'the e-mail page is the user ID step, not a password page');
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  const {b, pg} = await live(); assert.match(pg.url(), /stay=yes$/); await b.close();
});

test('landing page: "Sign in or create account" opens the form; signed in', async () => {
  const {prep, fill} = await signin(A + '/landing', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(prep.pressed, 1);
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});

test('Continue disabled until typed, with a background reCAPTCHA badge: not taken for a human check', async () => {
  const {prep, fill} = await signin(A + '/hd', [A]);
  assert.equal(prep.step, 'username', JSON.stringify(prep));
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});

test('stops without typing: create-account only, already signed in, a site that refuses automated access', async () => {
  for (const [p, reason] of [['/join', 'new_password_form'], ['/join-email', 'sign_up_form_only'], ['/account', 'already_signed_in'], ['/blocked', 'site_blocks_automation']]) {
    const prep = await driver({op: 'prepare', login_url: A + p, origins: [A]});
    assert.deepEqual([prep.ok, prep.reason], [false, reason], p + ' ' + JSON.stringify(prep));
  }
});

test('a wrong password on the shadow-root form is reported at once and the box emptied', async () => {
  const prep = await driver({op: 'prepare', login_url: B + '/login', origins: [B, A]});
  const fill = await driver({op: 'fill', origins: [B, A], secret: {username: USER, password: 'wrong'}, prefs: {}});
  assert.deepEqual([fill.status, fill.reason, fill.cleared], ['failed', 'site_rejected_user_id_or_password', true], JSON.stringify(fill));
  const {b, pg} = await live(); assert.equal(pg.url(), 'about:blank', '1.7.1: the tab left the page'); await b.close();
});

test('1.7.1: a box that does not take the focus gets no keys: nothing typed elsewhere on the page, not a failed try', async () => {
  // The password box hands the focus straight to the search box whenever it gets it: keys sent now would land in the search box.
  const prep = await driver({op: 'prepare', login_url: A + '/thief', origins: [A]});
  assert.equal(prep.ok, true, JSON.stringify(prep));
  const fill = await driver({op: 'fill', origins: [A], secret: {username: USER, password: PASS}, prefs: {}});
  assert.deepEqual([fill.status, fill.reason], ['failed', 'not_typed_as_expected'], JSON.stringify(fill));
  const {b, pg} = await live(); assert.equal(pg.url(), 'about:blank'); await b.close();
});

// ---------------------------------------------------------------- 1.7.2 (Nov 25, Walmart live test)
const WALL_WORD = 'site_shows_human_check_page';
const pageState = async () => { const {b, pg} = await live(); const url = pg.url(); const st = await pg.evaluate(() => ({held: window.held || 0, heldEver: sessionStorage.held || '',
  code: sessionStorage.codeSent || '', pw: [...document.querySelectorAll('input[type=password]')].map(e => e.value).join('')})).catch(() => ({})); await b.close(); return {url, ...st}; };

test('1.7.2: a whole-page "Robot or human?" in front of the saved address is named, before any approval, and never pressed', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/wall', origins: [A]});
  assert.equal(prep.ok, false); assert.equal(prep.reason, WALL_WORD, JSON.stringify(prep));
  assert.equal(prep.at, 'prepare:find_form', 'every answer says where the run stopped');
  const st = await pageState(); assert.equal(st.held, 0); assert.equal(new URL(st.url).pathname, '/wall', 'the page stays for the owner');
});

test('1.7.2: Walmart — after the user ID the whole tab goes to /blocked: refused as a human check, no password typed, button untouched, page left open', async () => {
  const {prep, fill} = await signin(A + '/id-wall', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep));
  assert.equal(fill.status, 'refused', JSON.stringify(fill)); assert.equal(fill.reason, WALL_WORD); assert.equal(fill.typed, false);
  assert.equal(fill.at, 'fill:after_user_id');
  const st = await pageState(); assert.equal(new URL(st.url).pathname, '/identity/blocked'); assert.equal(st.held, 0); assert.equal(st.heldEver, '');
});

test('1.7.2: a whole-page human check AFTER the password is never "signed in"; nothing to clear, so the page stays for the owner', async () => {
  const {prep, fill} = await signin(A + '/pw-wall', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep));
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, WALL_WORD);
  assert.equal(fill.typed, true); assert.equal(fill.cleared, true); assert.equal(fill.at, 'fill:outcome');
  const st = await pageState(); assert.equal(new URL(st.url).pathname, '/identity/blocked'); assert.equal(st.held, 0); assert.equal(st.pw, '');
});

test('1.7.2: a check that passes by itself (Cloudflare "Just a moment") is waited out: before the form, and after the password', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/passes', origins: [A]});
  assert.equal(prep.ok, true, JSON.stringify(prep));
  const r = await signin(A + '/pw-passes', [A]);
  assert.equal(r.fill.status, 'signed_in', JSON.stringify(r.fill));
  const st = await pageState(); assert.equal(new URL(st.url).pathname, '/home');
});

test('1.7.2: a long signed-in page that only writes about robots is signed in, not a human check', async () => {
  const {fill} = await signin(A + '/pw-long', [A]);
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
});

for (const [name, start] of [['plain', '/id-list'], ['with a line of explanation under each choice', '/id-list-lines']]) {
  test('1.7.2: Walmart — ways in as a list, a texted code preselected (' + name + '): Password chosen, Continue pressed once, no code sent, signed in', async () => {
    const {prep, fill} = await signin(A + start, [A]);
    assert.equal(prep.ok, true, JSON.stringify(prep));
    assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
    const st = await pageState(); assert.equal(st.code, '', 'the code choice was never sent');
  });
}

test('1.7.2: when the Password choice cannot be selected, Continue is NOT pressed (it would send a code nobody asked for)', async () => {
  const {prep, fill} = await signin(A + '/id-list-stuck', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep));
  assert.equal(fill.status, 'refused', JSON.stringify(fill)); assert.equal(fill.reason, 'password_box_not_shown'); assert.equal(fill.typed, false);
  const st = await pageState(); assert.equal(st.code, ''); assert.equal(new URL(st.url).pathname, '/choose-list');
});

test('1.7.2: a driver error says where it stopped and what failed, with the secrets of the run masked', async () => {
  const out = await new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A}});
    let o = '', e = ''; p.stdout.on('data', d => o += d); p.stderr.on('data', d => e += d); p.on('error', rej);
    p.on('close', () => { try { res({...JSON.parse(o.trim().split('\n').pop()), stderr: e}); } catch (x) { rej(new Error('driver said: ' + o)); } });
    p.stdin.end(JSON.stringify({op: 'fill', connectUrl: 'http://127.0.0.1:9/' + PASS + '?u=' + USER, origins: [A], secret: {username: USER, password: PASS}}));
  });
  assert.equal(out.reason, 'driver_error', JSON.stringify(out)); assert.equal(out.at, 'fill:connect');
  assert.ok(out.err && out.err.length <= 160, 'an error line came back');
  for (const text of [JSON.stringify(out), out.stderr]) { assert.ok(!text.includes(PASS), 'no password in ' + text); assert.ok(!text.includes(USER), 'no user ID in ' + text); }
  assert.match(out.stderr, /^@ fill:connect$/m, 'the mark also goes to standard error as it changes');
});

// ---------------------------------------------------------------- 1.7.3: a box counts only when a person could see and click it
const stored = async () => { const {b, pg} = await live(); const v = await pg.evaluate(() => ({url: location.href, hiddenTyped: sessionStorage.hiddenTyped || '', pwAtSubmit: sessionStorage.pwAtSubmit || '',
  trap: sessionStorage.trap || '', cookie: sessionStorage.cookie || '', y: scrollY})).catch(() => ({})); await b.close(); return v; };
for (const [kind, what] of [['covered', 'under the Continue button (Netflix)'], ['transparent', 'inside a transparent wrapper (X, DoorDash)'], ['clipped', 'cut off by a wrapper with no height'],
  ['marked', 'transparent and marked hidden (Microsoft Entra, Notion)']]) {
  test('1.7.3: a hidden password box ' + what + ': the page is the user ID step, no key reaches the hidden box, signed in', async () => {
    const {prep, fill} = await signin(A + '/decoy?kind=' + kind, [A]);
    assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(prep.step, 'username', 'a user ID page, not a password page');
    assert.ok(!(prep.draft.fields || []).some(f => f.role === 'password'), 'the hidden box is not offered as the password box');
    assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
    const st = await stored(); assert.equal(st.hiddenTyped, '', 'nothing was typed into the hidden box'); assert.equal(st.pwAtSubmit, 'empty');
    assert.equal(new URL(st.url).pathname, '/home');
  });
}
test('1.7.3: a hidden password box far below the window is brought into view for the test, and the page is put back where it was', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/decoy?kind=below', origins: [A]});
  assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(prep.step, 'username');
  assert.equal((await stored()).y, 0, 'the page is scrolled back to the top');
});
test('1.7.3: a cookie notice over the real user box (SAP Concur) gets its reject answer, then the sign-in goes on', async () => {
  const {prep, fill} = await signin(A + '/notice?kind=reject', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(prep.step, 'password');
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  const st = await stored(); assert.equal(new URL(st.url).searchParams.get('c'), 'reject', 'never "Accept All"');
});
test('1.7.3: a notice with no reject answer stays: named as a covered sign-in box before any approval, nothing pressed, nothing typed', async () => {
  const prep = await driver({op: 'prepare', login_url: A + '/notice?kind=accept', origins: [A]});
  assert.equal(prep.ok, false, JSON.stringify(prep)); assert.equal(prep.reason, 'sign_in_box_covered');
  const st = await stored(); assert.equal(st.cookie, '', '"Understood" and "Manage Settings" were not pressed'); assert.equal(new URL(st.url).pathname, '/notice');
});
test('1.7.3: "Keep me signed in" drawn over an invisible real tick box is ticked by its label when the owner chose it, and left alone otherwise', async () => {
  let r = await signin(A + '/drawn-tick', [A], {prefs: {keep_signed_in: true}});
  assert.equal(r.fill.status, 'signed_in', JSON.stringify(r.fill)); assert.match((await stored()).url, /keep=true$/);
  r = await signin(A + '/drawn-tick', [A]);
  assert.equal(r.fill.status, 'signed_in', JSON.stringify(r.fill)); assert.match((await stored()).url, /keep=false$/);
});
test('1.7.3: a text box "for robots only" under another element (Workday) gets no key and is not offered as a field; signed in', async () => {
  const {prep, fill} = await signin(A + '/trap', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep));
  assert.ok(!JSON.stringify(prep.draft).includes('robots'), 'the trap is in neither the fields nor the extra boxes of the draft: ' + JSON.stringify(prep.draft));
  assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  const st = await stored(); assert.equal(st.trap, ''); assert.equal(new URL(st.url).pathname, '/home');
});
test('1.7.3: the page\'s own "Signing in…" layer over the form is not "signed in": the wrong password is reported once the page says so', async () => {
  const {fill} = await signin(A + '/busy', [A]);
  assert.equal(fill.status, 'failed', JSON.stringify(fill)); assert.equal(fill.reason, 'site_rejected_user_id_or_password'); assert.equal(fill.cleared, true);
});
test('1.7.3: a form that fades in is waited for; two password boxes a person can see are still refused', async () => {
  const {prep, fill} = await signin(A + '/fade', [A]);
  assert.equal(prep.ok, true, JSON.stringify(prep)); assert.equal(fill.status, 'signed_in', JSON.stringify(fill));
  const two = await driver({op: 'prepare', login_url: A + '/two', origins: [A]});
  assert.equal(two.ok, false); assert.equal(two.reason, 'several_password_fields');
});
test('1.7.3: the test itself, box by box (SM.SEEN)', async () => {
  const {b, pg} = await live(); await pg.setViewportSize({width: 1000, height: 700}); await pg.goto(A + '/seen');
  const see = async (id, o = {}) => await pg.locator('#' + id).evaluate(SM.SEEN, o);
  for (const id of ['plain', 'floating', 'through', 'inner', 'escapes']) { const v = await see(id); assert.equal(v.ok, true, id + ': ' + JSON.stringify(v)); assert.ok(!v.unsure, id); assert.ok(v.x > 0 && v.y > 0, id + ' has a click point'); }
  for (const [id, why] of [['faded', 'transparent'], ['sronly', 'clipped'], ['cut', 'clipped'], ['under', 'covered'], ['noticed', 'covered'], ['none', 'not_displayed'], ['tiny', 'too_small'], ['parked', 'off_page']]) {
    const v = await see(id); assert.equal(v.ok, false, id + ': ' + JSON.stringify(v)); assert.equal(v.why, why, id); }
  assert.equal((await see('under')).by, 'other'); assert.equal((await see('noticed')).by, 'consent');
  assert.deepEqual([(await see('far')).ok, (await see('far')).unsure], [true, true], 'outside the window and not brought into view: not tested');
  const far = await see('far', {scroll: true}); assert.equal(far.ok, true); assert.ok(!far.unsure);
  assert.equal(await pg.evaluate(() => scrollY), 0, 'the page is put back');
  // a click at the point SEEN gives really lands in the box, also when a label lies over its middle
  const v = await see('floating'); assert.ok(!v.via, 'a point on the box itself is preferred to one on its label');
  await pg.locator('#floating').click({position: {x: v.x, y: v.y}, timeout: 3000});
  assert.equal(await pg.evaluate(() => document.activeElement.id), 'floating');
  // a label that covers the whole box: the point is on the label, and a click sent there puts the cursor in the box
  await pg.evaluate(() => { const l = document.querySelector('label[for=floating]'); l.style.left = '0'; l.style.top = '0'; l.style.width = '260px'; l.style.height = '40px'; document.activeElement.blur(); });
  const w = await see('floating'); assert.equal(w.ok, true); assert.equal(w.via, 'label');
  await pg.locator('#floating').click({position: {x: w.x, y: w.y}, force: true, timeout: 3000});
  assert.equal(await pg.evaluate(() => document.activeElement.id), 'floating');
  await pg.goto('about:blank'); await b.close();
});
