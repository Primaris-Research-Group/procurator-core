'use strict';
// Made-up sign-in pages, as pictures with the right places known (0.60.0). They measure one thing: how well the vault's model points
// (signin_point.marks_test, the owner's /vaultroute test). No real company, no real login.
//   node marks_pages.cjs OUT-FOLDER       writes NAME.jpg and cases.json (needs Chrome and playwright-core, see driver-test-env.cjs)
const fs=require('node:fs'),path=require('node:path');
const page=(css,body)=>`<!doctype html><meta charset="utf-8"><style>*{box-sizing:border-box}body{margin:0;font:15px/1.5 "Liberation Sans",Arial,sans-serif;color:#1c2430}input,button,select{font:inherit}${css}</style><body>${body}`;
const T=(role,sel)=>({role,sel});
const CASES={
  // a plain card in the middle, with other companies' buttons above the form
  card:{stage:'before',want:'marks',html:page(`body{background:#eef1f5}.c{width:380px;margin:70px auto;background:#fff;border-radius:12px;padding:28px;box-shadow:0 4px 24px #0002}.o{display:block;width:100%;height:42px;margin:8px 0;background:#fff;border:1px solid #c5ccd6;border-radius:8px}input[type=text],input[type=password]{width:100%;height:42px;border:1px solid #b7c0cc;border-radius:8px;padding:0 12px;margin:4px 0 12px}.go{width:100%;height:44px;background:#2456d6;color:#fff;border:0;border-radius:8px}`,
    `<div class="c"><h2 style="margin:0 0 8px">Welcome back</h2><button class="o">Continue with Google</button><button class="o">Continue with Apple</button><p style="text-align:center;color:#667">or</p><label>Email</label><input type="text" id="u"><label>Password</label><input type="password" id="p"><label><input type="checkbox"> Keep me signed in</label><button class="go" id="b" style="margin-top:12px">Sign in</button><p><a href="#">Forgot password?</a> · <a href="#">Create an account</a></p></div>`),marks:[T('user_id','#u'),T('password','#p'),T('press','#b')]},
  // sign in and sign up side by side, a newsletter box below
  twocolumns:{stage:'before',want:'marks',html:page(`main{display:flex;gap:60px;padding:50px 90px}section{flex:1}input{width:100%;height:38px;border:0;border-bottom:2px solid #7a8699;margin:2px 0 16px}button{height:40px;padding:0 26px;border:0;background:#0b6b4f;color:#fff}footer{background:#f3f3ee;padding:22px 90px}`,
    `<header style="padding:14px 90px;border-bottom:1px solid #ddd"><b>Northwind Garden Club</b></header><main><section><h3>New here? Create an account</h3>First name<input>E-mail<input>Choose a password<input type="password"><button>Create account</button></section><section><h3>Members</h3>Member number or e-mail<input id="u">Password<input type="password" id="p"><button id="b">Log in</button> <a href="#">Forgot?</a></section></main><footer>Get our newsletter: <input style="width:260px;display:inline-block;margin:0 8px;border:1px solid #999" placeholder="Your e-mail"> <button>Subscribe</button></footer>`),marks:[T('user_id','#u'),T('password','#p'),T('press','#b')]},
  // the user ID alone first, dark
  userfirst:{stage:'before',want:'marks',html:page(`body{background:#11151d;color:#e8ecf3}.c{width:440px;margin:110px auto}input{width:100%;height:52px;background:#1b2230;border:1px solid #36405a;color:#fff;border-radius:6px;padding:0 14px}button{height:44px;padding:0 30px;border:0;border-radius:22px;background:#7aa2ff;color:#10131a;float:right;margin-top:22px}`,
    `<div class="c"><h1 style="font-weight:400">Sign in</h1><p>to continue to Harbor Mail</p><input id="u" placeholder="Email or phone"><p><a style="color:#7aa2ff">Forgot email?</a></p><button id="b">Next</button><a style="color:#7aa2ff;display:inline-block;margin-top:34px">Create account</a></div>`),marks:[T('user_id','#u'),T('press','#b')]},
  // the page in Spanish, a wide old layout
  spanish:{stage:'before',want:'marks',html:page(`body{background:#fff}table{margin:60px 0 0 120px}td{padding:7px 10px}input{height:28px;width:230px;border:1px solid #888}button{height:30px;background:#e3e3e3;border:1px solid #888}`,
    `<div style="background:#7b1e2b;color:#fff;padding:12px 40px;font-size:20px">Cooperativa del Valle · Portal del socio</div><table><tr><td>Usuario:<td><input id="u"><tr><td>Contraseña:<td><input id="p" type="password"><tr><td><td><button id="b">Ingresar</button> <button>Borrar</button><tr><td colspan=2><a href="#">¿Olvidó su contraseña?</a> | <a href="#">Registrarse</a></table>`),marks:[T('user_id','#u'),T('password','#p'),T('press','#b')]},
  // an extra box the form needs
  school:{stage:'before',want:'marks',html:page(`body{background:#f6f4ff}.c{width:420px;margin:50px 0 0 520px;background:#fff;padding:26px;border:1px solid #ddd}input,select{width:100%;height:40px;margin:2px 0 14px;border:1px solid #aaa;padding:0 10px;background:#fff}button{height:42px;width:140px;background:#51349b;color:#fff;border:0}`,
    `<div class="c"><h2>LibraryLink</h2>School<select id="x"><option>Choose your school</option></select>Student ID<input id="u">PIN or password<input id="p" type="password"><button id="b">Enter</button></div>`),marks:[T('extra','#x'),T('user_id','#u'),T('password','#p'),T('press','#b')]},
  // no form yet: a front page with its sign-in link
  frontpage:{stage:'before',want:'press',html:page(`header{display:flex;gap:30px;padding:18px 40px;align-items:center;border-bottom:1px solid #ddd}`,
    `<header><b style="font-size:22px">Brightwater Utilities</b><span style="flex:1"></span><a href="#">Outages</a><a href="#">Start service</a><a href="#" id="b" style="border:1px solid #155;border-radius:18px;padding:6px 18px">Log in</a></header><h1 style="padding:60px 40px 10px">Pay your bill in a minute</h1><p style="padding:0 40px">Pay as a guest, or <b>register</b> for paperless billing.</p><button style="margin:10px 40px;height:44px;padding:0 30px">Pay as guest</button>`),marks:[T('press','#b')]},
  // after the password: a code box
  code:{stage:'after',did:'typed the user ID, then typed the password, then pressed "Sign in"',want:'code',html:page(`.c{width:400px;margin:120px auto;text-align:center}input{width:220px;height:48px;text-align:center;border:1px solid #888;font-size:20px}button{display:block;margin:18px auto;height:44px;width:220px;background:#0a5;color:#fff;border:0}`,
    `<div class="c"><h2>Check your phone</h2><p>We sent a 6-digit code to the number ending in 04.</p><input id="u"><button id="b">Verify</button><a href="#">Resend code</a></div>`),marks:[T('code','#u'),T('press','#b')]},
  // after the password: refused
  refused:{stage:'after',did:'typed the user ID, then typed the password, then pressed "Log in"',want:'wrong_password',html:page(`.c{width:360px;margin:80px auto}input{width:100%;height:40px;background:#888;border:1px solid #888;margin:4px 0 12px}button{width:100%;height:42px;background:#223;color:#fff;border:0}`,
    `<div class="c"><h2>Log in</h2><p style="background:#fdeaea;color:#a11;padding:10px;border-left:4px solid #a11">The e-mail or password you entered does not match our records.</p>E-mail<input>Password<input><button>Log in</button></div>`),marks:[]},
  // after the password: in
  account:{stage:'after',did:'typed the password, then pressed "Continue"',want:'signed_in',html:page(`header{display:flex;gap:26px;padding:16px 36px;background:#123;color:#fff}.k{display:inline-block;width:220px;border:1px solid #ddd;padding:18px;margin:10px}`,
    `<header><b>Harbor Dental</b><span>Appointments</span><span>Bills</span><span>Messages (2)</span><span style="flex:1"></span><span>Hi, Sam</span><span>Log out</span></header><h2 style="padding:20px 36px 0">Your next visit</h2><div style="padding:0 26px"><div class="k"><b>Mar 4, 9:30 AM</b><br>Cleaning</div><div class="k"><b>$0.00</b><br>Balance</div></div>`),marks:[]},
  // after the password: a question only the owner answers
  trust:{stage:'after',did:'typed the user ID, then typed the password, then pressed "Sign in"',want:'other',html:page(`.c{width:420px;margin:110px auto;text-align:center}button{height:44px;width:200px;margin:8px}`,
    `<div class="c"><h2>How should we send your code?</h2><p>To protect your account we need to check it is you.</p><button>Text ••• ••04</button><button>E-mail s•••@h•••.test</button></div>`),marks:[]},
};
module.exports={CASES};
if(require.main===module)(async()=>{
  require('../web-plugin/driver-test-env.cjs');const {chromePath}=require('../web-plugin/driver-test-env.cjs'),H=require('./hands.cjs'),out=process.argv[2];
  const b=await require(process.env.PROCURATOR_PLAYWRIGHT_PATH).chromium.launch({executablePath:chromePath(),args:['--no-sandbox']}),list=[];
  for(const [name,c] of Object.entries(CASES)){
    const p=await (await b.newContext({viewport:{width:1200,height:720}})).newPage();await p.setContent(c.html);await p.waitForTimeout(100);
    const pic=await H.picture(p,{quality:70});fs.writeFileSync(path.join(out,name+'.jpg'),pic.jpeg);const k=pic.w/1200;
    const marks=[];for(const m of c.marks){const r=await p.locator(m.sel).boundingBox();marks.push({role:m.role,box:[r.x,r.y,r.width,r.height].map(v=>Math.round(v*k))});}
    list.push({name,stage:c.stage,want:c.want,w:pic.w,h:pic.h,...(c.did?{did:c.did}:{}),marks});await p.close();
  }
  fs.writeFileSync(path.join(out,'cases.json'),JSON.stringify(list,null,1)+'\n');await b.close();console.log(list.length+' pages');
})();
