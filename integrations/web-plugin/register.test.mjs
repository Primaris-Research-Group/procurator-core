import test from 'node:test';
import assert from 'node:assert/strict';
import {registerWeb} from './register.mjs';
const context={channel:'telegram',isAuthorizedSender:true,senderId:'100000001'};
test('browser tools never expose execution or takeover',async()=>{
 const tools=[],commands=[];registerWeb({registerTool:t=>tools.push(t),registerCommand:c=>commands.push(c)},async()=>({}));
 assert.equal(tools.length,29);   // 0.60.0: web_see; 0.59.15: web_save_file; 0.59.14: web_continue_as; 0.51.15: web_owner_screenshot; 0.54.0: web_task_requirements; 0.54.3: web_browser_tab
 assert(tools.some(t=>t.name==='web_vault_extra'));assert(!tools.filter(t=>t.name!=='web_send_takeover_link').some(t=>/approve|execute|takeover|evaluate|connect/.test(t.name)));assert(tools.some(t=>t.name==='web_send_signin_link'));assert.equal(commands.length,23/* 0.60.0: vaultroute */);   // hotfix 7: /drivehealth
   /* 0.56.1: /keyexpiry; 0.58.3: /cards */ assert(commands.some(c=>c.name==='webtrace')&&commands.some(c=>c.name==='webguard'));
});
test('only actual Telegram owner can invoke exact browser approval',async()=>{
 let calls=[];const commands=[];registerWeb({registerTool(){},registerCommand:c=>commands.push(c)},async(...args)=>{calls.push(args);return {id:'a'.repeat(16),status:'completed'}});
 const cmd=commands.find(c=>c.name==='webapprove');const args='a'.repeat(16)+' '+'b'.repeat(16);
 for(const bad of [{channel:'other'},{senderId:'123'},{isAuthorizedSender:false},{senderIsOwner:false}])await cmd.handler({...context,...bad,args});
 assert.equal(calls.length,0);await cmd.handler({...context,args:''});assert.equal(calls.length,0);
 await cmd.handler({...context,args});assert.deepEqual(calls[0],['get',{id:'a'.repeat(16)}]);assert.deepEqual(calls[1],['execute',{id:'a'.repeat(16),hash:'b'.repeat(16)},true]);
});
test('saved site logins: only the owner connects, confirms or deletes; the model can only list',async()=>{
 const calls=[],tools=[],commands=[];
 registerWeb({registerTool:t=>tools.push(t),registerCommand:c=>commands.push(c)},async(...args)=>{calls.push(args);return {site:'leaveco',origin:'https://www.leaveco.example',live_view_url:'https://live.example/x',sites:[]};});
 const connect=commands.find(c=>c.name==='siteconnect');
 await connect.handler({...context,senderId:'999',args:'leaveco https://www.leaveco.example/'});assert.equal(calls.length,0);
 assert.match((await connect.handler({...context,args:'LEAVECO!! nope'})).text,/PRIVATE sign-in link/);assert.equal(calls.length,0);
 const r=await connect.handler({...context,args:'leaveco https://www.leaveco.example/'});
 assert.deepEqual(calls.at(-1),['site_connect',{site:'leaveco',url:'https://www.leaveco.example/'},true]);assert.match(r.text,/sign in yourself/);assert.match(r.text,/\/siteready leaveco/);
 await commands.find(c=>c.name==='siteready').handler({...context,args:'leaveco'});assert.deepEqual(calls.at(-1),['site_ready',{site:'leaveco'},true]);
 const list=tools.find(t=>t.name==='web_site_logins');await list.execute('x',{});assert.deepEqual(calls.at(-1),['site_list',{}]);
 assert.ok(tools.find(t=>t.name==='web_browser_open').parameters.properties.site_login);
});

test('siteconnect accepts friendly input: any case, no https, or just an address',async()=>{
 const {parseSiteConnect}=await import('./register.mjs');
 assert.deepEqual(parseSiteConnect('LEAVECO www.leaveco.example'),{site:'leaveco',url:'https://www.leaveco.example'});
 assert.deepEqual(parseSiteConnect('leaveco https://services.leaveco.example/login?x=1'),{site:'leaveco',url:'https://services.leaveco.example/login?x=1'});
 assert.deepEqual(parseSiteConnect('https://portal.example.co'),{site:'example',url:'https://portal.example.co'});
 assert.deepEqual(parseSiteConnect('www.leaveco.example/claims'),{site:'leaveco',url:'https://www.leaveco.example/claims'});
 assert.deepEqual(parseSiteConnect('LEAVECO'),{site:'leaveco',url:undefined});
 for(const bad of ['', 'u', 'leaveco http://x.com', 'a b c', 'leaveco javascript:alert(1)'])assert.equal(parseSiteConnect(bad),null,bad);
});

test('siteconnect help has no tappable web address; siteready explains a still-signed-out browser',async()=>{
 const commands={},calls=[];
 registerWeb({registerTool(){},registerCommand:c=>commands[c.name]=c,on(){}},async(action,args)=>{calls.push([action,args]);
  if(action==='site_connect')return {site:'leaveco',origin:'https://www.leaveco.example',live_view_url:'https://www.browserbase.com/devtools-fullscreen/abc'};
  if(action==='site_ready')return {site:'leaveco',status:'still_signed_out',note:'The private browser still shows a sign-in page.'};});
 const help=(await commands.siteconnect.handler({...context,args:''})).text;
 assert.doesNotMatch(help,/https?:|www\.|\.com/);
 const r=(await commands.siteconnect.handler({...context,args:'leaveco'})).text;
 assert.deepEqual(calls[0],['site_connect',{site:'leaveco'}]);
 assert.match(r,/browserbase\.com\/devtools-fullscreen\/abc/);assert.match(r,/\/siteready leaveco/);
 const ready=(await commands.siteready.handler({...context,args:'leaveco'})).text;
 assert.match(ready,/still shows a sign-in page/);assert.doesNotMatch(ready,/is ready/);
});

test('/spendcap says there is no cap any more, for the owner only, and sets nothing (0.59.14)',async()=>{
 const commands={},calls=[];
 registerWeb({registerTool(){},registerCommand:c=>commands[c.name]=c,on(){}},async(...a)=>{calls.push(a);return {};});
 for(const args of ['','$1,200'])assert.match((await commands.spendcap.handler({...context,args})).text,/There is no spending cap[^]*Every order still comes to you as a card/);
 assert.doesNotMatch((await commands.spendcap.handler({...context,senderId:'999',args:''})).text,/no spending cap/);
 assert.equal(calls.length,0);
});
test('web_continue_as: one tool for Chrome\'s account box and the Google button (0.59.14)',async()=>{
 const tools=[],calls=[];registerWeb({registerTool:t=>tools.push(t),registerCommand(){},on(){}},async(...a)=>{calls.push(a);return {status:'completed',account_box:{status:'continued'},result:{snapshot:{url:'https://jobs.example.com/home',title:'Home',text:'Welcome',controls:[],chrome_box:{title:'Sign in to example.com with google.com'}}}};});
 const t=tools.find(x=>x.name==='web_continue_as');assert.deepEqual(t.parameters.required,['id','request_id']);assert.deepEqual(Object.keys(t.parameters.properties),['id','request_id','account','note']);
 const out=await t.execute('1',{id:'a'.repeat(16),request_id:'jobs-signin-1',account:'Alex'});
 assert.deepEqual(calls[0].slice(0,2),['continue_as',{id:'a'.repeat(16),request_id:'jobs-signin-1',account:'Alex'}]);assert.match(out.content[0].text,/continued/);assert.match(out.content[0].text,/chrome_box/,'the model is told of a box that stands over the page');
 const prepare=tools.find(x=>x.name==='web_browser_prepare');assert.ok(!JSON.stringify(prepare.parameters).includes('account_box'),'the step has one way in');
});
test('siteconnect leads with the phone sign-in page when available',async()=>{
 const commands={};
 registerWeb({registerTool(){},registerCommand:c=>commands[c.name]=c,on(){}},async()=>({site:'leaveco',origin:'https://www.leaveco.example',live_view_url:'https://www.browserbase.com/devtools-fullscreen/abc',signin_url:'https://assistant.example.com/assistant/signin/'+'T'.repeat(43)}));
 const r=(await commands.siteconnect.handler({...context,args:'leaveco'})).text;
 assert.ok(r.indexOf('assistant.example.com/assistant/signin/')<r.indexOf('browserbase.com'));
 assert.match(r,/works on your phone/);assert.match(r,/I'm signed in/);
});

test('web_site_signup is registered, declared and calls the site_signup broker action (Nov 6 Publix)',async()=>{
 const {readFileSync}=await import('node:fs');
 const tools=[],calls=[];
 registerWeb({registerTool:t=>tools.push(t),registerCommand:()=>{},on:()=>{}},async(a,args)=>{calls.push([a,args]);return {status:'signing_up'};});
 const t=tools.find(x=>x.name==='web_site_signup');
 assert.ok(t);assert.match(t.description,/never click the final Create account button/);
 await t.execute('1',{site:'publix'});assert.deepEqual(calls.at(-1),['site_signup',{site:'publix'}]);
 assert.match(tools.find(x=>x.name==='web_send_signin_link').description,/NO account on the site yet, use web_site_signup/);
 const declared=JSON.parse(readFileSync(new URL('./openclaw.plugin.json',import.meta.url))).contracts.tools;
 for(const x of tools.filter(t=>t.name))assert.ok(declared.includes(x.name),x.name+' must be declared in openclaw.plugin.json');
});
test('/webstats week shows the three numbers per site',async()=>{
 const {weekText}=await import('./register.mjs');
 const w={sites:[{site:'cvs.com',started:3,completed:2,completion_without_takeover:0.333,approvals_per_completed:1,cost_per_completed_usd:0.45}],total:{started:3,completed:2,completion_without_takeover:0.333,approvals_per_completed:1,cost_per_completed_usd:0.45},notes:'n'};
 const t=weekText(w);assert.match(t,/cvs\.com: 3 started, 2 done → 33% · 1 · \$0\.45/);assert.match(t,/All: 3 started/);
 assert.equal(weekText({sites:[],total:{},notes:''}),'No browser tasks started in the last 7 days.');
 // 0.19.1 (QA T2-01): lanes and playbooks are always listed.
 assert.match(t,/Browsers: cloud 0, home PC 0 task\(s\)\./);assert.match(t,/Playbooks: 0 yet/);
 const t2=weekText({...w,sites:[{...w.sites[0],lanes:{cloud:1,home:2}}],total:{...w.total,playbooks:[{site:'leaveco.example',steps:5,runs:3,hit_rate:null,demoted:false}]}});
 assert.match(t2,/Browsers: cloud 1, home PC 2 task\(s\) \(cvs\.com 2\)/);assert.match(t2,/Playbooks: 1 — leaveco\.example \(5 steps, 3 runs\)/);
});

test('Nov 6: /webtakeover answers with the private phone page, never the raw live view',async()=>{
 const calls=[],commands=[];
 registerWeb({registerTool(){},registerCommand:c=>commands.push(c)},async(a,x,p)=>{calls.push([a,x,p]);
  if(a==='site_takeover_page')return {id:'6103ac0bd0604037',site:'leaveco.example',page_url:'https://assistant.example.com/assistant/signin/'+'t'.repeat(43),minutes:44};
  return {id:'6103ac0bd0604037',live_view_url:'https://www.browserbase.com/devtools-fullscreen/inspector.html?x'};});
 const out=await commands.find(c=>c.name==='webtakeover').handler({...context,args:'6103ac0bd0604037'});
 assert.match(out.text,/assistant\.example\.com\/assistant\/signin\//);assert.doesNotMatch(out.text,/browserbase\.com/);assert.match(out.text,/password manager/);
 assert.deepEqual(calls.map(c=>[c[0],c[2]]),[['takeover',true],['site_takeover_page',true]]);
});
test('0.37.0: the snapshot tool carries find_text, match, panel and ref, says they need no approval, and passes them through unchanged',async()=>{
 const tools=[],calls=[];registerWeb({registerTool:t=>tools.push(t),registerCommand(){}},async(a,x)=>{calls.push([a,x]);return {snapshot:{text:'ok'}};});
 const snap=tools.find(t=>t.name==='web_browser_snapshot'),p=snap.parameters.properties;
 assert.deepEqual(Object.keys(p).sort(),['find','find_text','id','match','panel','ref','scroll','text_offset','wait_seconds']);
 assert.equal(snap.parameters.additionalProperties,false);assert.equal(p.text_limit,undefined,'the long text window is the server\'s own');
 assert.equal(p.panel.pattern,'^p[0-9]{1,6}$');assert.equal(p.find_text.maxLength,120);assert.equal(p.match.minimum,1);
 for(const want of [/NEED NO APPROVAL/,/find_text=/,/panel=p2/,/covered_by/,/dismiss_refs/,/dialog_open/,/web_browser_extract/])assert.match(snap.description,want);
 const args={id:'0123456789abcdef',scroll:'all',panel:'p2',find_text:'free cancellation',match:2};
 await snap.execute('x',args);assert.deepEqual(calls.at(-1),['snapshot',args]);
});
test('0.45.0 sign-in vault: the model names a site and gets a status; no tool takes or returns a secret',async()=>{
 const tools=[],calls=[];registerWeb({registerTool:t=>tools.push(t),registerCommand(){}},async(...args)=>{calls.push(args);return {status:'waiting_for_owner',request:'a'.repeat(16),site:'benefits',note:'x'};});
 const signin=tools.find(t=>t.name==='web_vault_signin'),list=tools.find(t=>t.name==='web_vault_logins');
 assert.deepEqual(Object.keys(signin.parameters.properties).sort(),['browser','here','reason','request','session_id','site','step']);   // 0.51.14: browser; session_id optional; 0.53.3: step; 0.59.4: here
 assert.equal(signin.parameters.properties.here.type,'boolean');assert.match(signin.description,/here=true: SIGN IN ON THE PAGE THAT IS OPEN/);
 assert.match(signin.description,/never tell him an address is safe or the right website yourself/);
 assert.deepEqual(signin.parameters.properties.browser.enum,['mac','pc']);
 assert.match(signin.description,/DEFAULT WAY TO SIGN IN/);assert.match(signin.description,/never offer a manual sign-in/);
 assert.equal(signin.parameters.additionalProperties,false);
 assert.deepEqual(list.parameters.properties,{});
 for(const t of [signin,list])assert(!/password|secret|code|username/i.test(Object.keys(t.parameters.properties).join(' ')));
 const out=await signin.execute('id',{site:'benefits',session_id:'s1',reason:'renew the plan'});
 assert.deepEqual(calls[0],['signin_vault_request',{site:'benefits',session_id:'s1',reason:'renew the plan'}]);
 assert.match(out.content[0].text,/waiting_for_owner/);
 await list.execute('id',{});assert.equal(calls[1][0],'signin_vault_logins');
 // 0.53.3: the password rule is unchanged; a one-time code may come through the chat, in a second step only
 assert.match(signin.description,/Never ask the owner for a password and never type one/);assert.match(signin.description,/second_step/);
 const step=signin.parameters.properties.step;
 assert.deepEqual(step.properties.op.enum,['look','click','fill','select','done']);assert.deepEqual(Object.keys(step.properties).sort(),['at','op','ref','shot','value','what']);
 assert.equal(step.additionalProperties,false);assert.equal(step.properties.value.maxLength,64);
 await signin.execute('id',{request:'a'.repeat(16),step:{op:'fill',ref:'e3',value:'482913'}});
 assert.deepEqual(calls[2],['signin_vault_request',{request:'a'.repeat(16),step:{op:'fill',ref:'e3',value:'482913'}}]);
});

test('0.51.15 /webshot picks the browser by machine and the assistant can send one only to the owner',async()=>{
 const {parseWebshot}=await import('./register.mjs');
 assert.deepEqual(parseWebshot(''),{});assert.deepEqual(parseWebshot('mac full'),{which:'mac',full:true});assert.deepEqual(parseWebshot('home'),{which:'pc'});
 assert.deepEqual(parseWebshot('ab'.repeat(8)),{id:'ab'.repeat(8)});assert.equal(parseWebshot('mac pc'),null);assert.equal(parseWebshot('rm -rf'),null);
 const tools=[],calls=[];registerWeb({registerTool:t=>tools.push(t),registerCommand(){}},async(...a)=>{calls.push(a);return {sent:1,browsers:[{id:'x',browser:'Mac'}],skipped:[],note:'n'};});
 const t=tools.find(x=>x.name==='web_owner_screenshot');
 assert.deepEqual(Object.keys(t.parameters.properties).sort(),['full','which']);assert.equal(t.parameters.additionalProperties,false);
 await t.execute('id',{which:'mac'});assert.deepEqual(calls[0],['owner_screenshot',{which:'mac'}]);
 assert.match(t.description,/you never do/);assert.match(t.description,/Never for a health portal/);
});
test('0.54.3: web_browser_tab passes op, url and tab to the broker\'s tab action',async()=>{
 const tools=[],calls=[];registerWeb({registerTool:t=>tools.push(t),registerCommand(){}},async(...args)=>{calls.push(args);return {id:'a'.repeat(16),tabs:[]};});
 const tab=tools.find(t=>t.name==='web_browser_tab');assert(tab);assert.deepEqual(tab.parameters.properties.op.enum,['list','open','switch','close']);
 await tab.execute('x',{id:'a'.repeat(16),op:'open',url:'https://www.walmart.com/'});
 assert.deepEqual(calls[0].slice(0,2),['tab',{id:'a'.repeat(16),op:'open',url:'https://www.walmart.com/'}]);
 assert.match(tools.find(t=>t.name==='web_browser_open').description,/NEW TAB/);
});

// Dec 28, 11:01 AM: the owner approved a card eleven minutes after it came, got "A fresh Telegram review is required." and had to ask for one.
test('0.59.22: an approval that comes after the card\'s 10 minutes brings a fresh card by itself; nothing is done on the old one', async () => {
 const {LATE, LATE_SENT, LATE_ASK, lateText} = await import('./register.mjs');
 const commands = [], woke = [], calls = [];
 registerWeb({registerTool() { }, registerCommand: c => commands.push(c)}, async (action, args) => { calls.push(action); if (action === 'execute') throw new Error('A fresh Telegram review is required.'); return {id: 'a'.repeat(16), session_id: 'c'.repeat(16), plan: {steps: [{kind: 'fill', control: {label: 'Message', type: 'textarea'}, value: 'Hello   there'}, {kind: 'fill', control: {label: 'Password', type: 'password'}, value: 'hunter2'}, {kind: 'click', control: {label: 'Send'}}]}}; });
 const cmd = commands.find(c => c.name === 'webapprove'), ctx = {...context, args: 'a'.repeat(16) + ' ' + 'b'.repeat(16)};
 const old = LATE.wake;
 try {
  LATE.wake = async (text, key, reason) => { woke.push({text, key, reason}); return 'accepted'; };
  assert.equal((await cmd.handler(ctx)).text, LATE_SENT);
  assert.equal(woke.length, 1); assert.match(woke[0].text, /Browser c{16}\. Its steps were: fill "Message" = "Hello there"; fill "Password"; click "Send"\./); assert.doesNotMatch(woke[0].text, /hunter2/); assert.equal(lateText('a'.repeat(16)).includes('Its steps'), false); assert.match(woke[0].text, /^APPROVAL CAME TOO LATE .*not a message he typed.*nothing was done.*prepare the SAME steps again.*send the review now\. Do not ask him/s);
  assert.equal(woke[0].reason, 'procurator-late-approval'); assert.ok(calls.includes('execute'), 'the approval itself was refused by the server, as before');
  LATE.wake = async () => 'not_admitted'; assert.equal((await cmd.handler(ctx)).text, LATE_ASK, 'the assistant could not be woken: he is told to ask');
  LATE.wake = null; assert.equal((await cmd.handler(ctx)).text, LATE_ASK);
  LATE.wake = async () => { woke.push('stranger'); return 'accepted'; }; await cmd.handler({...ctx, senderId: '123'}); assert.ok(!woke.includes('stranger'), 'only the owner\'s own late approval does this');
 } finally { LATE.wake = old; }
});
