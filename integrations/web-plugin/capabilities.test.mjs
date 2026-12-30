import {test} from 'node:test';
import assert from 'node:assert/strict';
process.env.PROCURATOR_EDITION='x';   // 0.30.0: the card tests describe PROCURATOR-X (the full card); the standard edition drops the builds line
const {CARD,statusLines,registerCapabilities,configLines,permissionsText}=await import('./capabilities.mjs');
const regCaps=registerCapabilities;
const {ADDONS}=await import('./addons.mjs');
const X=ADDONS.some(a=>a.id==='x');   // 0.46.1: PROCURATOR-X brings the code-builds line as an add-on

test('the card names every tool family the Nov 4 summary forgot, and what is not available',()=>{
 for(const want of ['drive_search','docs_get','workspace_create_document','calendar_create_event','tasks_add','mail_request_review','project_sources','news_headlines','market_quotes','web_site_logins','phone_read_call','owner_profile','web_continue_as'])assert.ok(CARD.includes(want),want);
 assert.match(CARD,/NOT available[^]*locating people/);assert.match(CARD,/places_search/);assert.match(CARD,/\/healthread/);assert.match(CARD,/bank or card access beyond read-only balances/);assert.match(CARD,/web_look/);assert.match(CARD,/flight_search/);
 assert.match(CARD,/web_browser_extract/);assert.match(CARD,/find_text/);assert.match(CARD,/Outlook: read with outlook_mail, write\/reply\/forward with outlook_compose \(one card\), never a browser task/);assert.match(CARD,/never append it to replies about something else/);assert.match(CARD,/Read the mailbox named, say which it was; never repeat a sign-in code unasked/);assert.ok(CARD.length<8040,CARD.length);   // 0.59.23: +icloud.com in the browser; 0.56.3: +one line: an open browser or pending step is said once (Dec 6: a checkout reminder was appended to two unrelated answers); 0.50.3: +Outlook through outlook_mail and no mailbox substitution (Nov 23: the assistant told the owner the browser was blocked on mail sites and read iCloud instead); 0.37.0: +find_text and web_browser_extract; 0.36.0: +scroll / whole page (the assistant told the owner it could not scroll); 0.34.0: +Drive inbox and save-output, trimmed wording; 0.33.0: +library recent/attach, -stale attachments limit; 0.32.3: +owner_file_read; 0.30.0: neutral owner wording ("the owner" for "he") and the welcome line; 0.29.0: +Apple account line; 0.28.0: +library and home line; 0.27.0: +public posts and events line (0.25.0: +lookups, texts, MCP and health safeguards)
 if(X)assert.ok(CARD.includes('build_prepare')&&CARD.includes('/buildapprove'));
 else assert.ok(!CARD.includes('build_prepare')&&!CARD.includes('/buildapprove'),'a core box never names build tools');
});
test('live status says what is ready and the exact one-time step for what is not',()=>{
 const s=statusLines({gmail_send_authorized:false,gmail_modify_authorized:false,google_calendar_tasks_authorized:true,icloud_connected:true,icloud_send_enabled:false},
  {saved_site_logins:[{site:'leaveco',status:'awaiting_owner_sign_in'},{site:'hotels',status:'owner_connected'}],purchase_cards:['5005']},{sources:[{service:'chatgpt',status:'owner_connected'},{service:'claude',status:'owner_connected'}]});
 assert.match(s,/Gmail sending: NOT yet — the owner runs once .*connect-google\.py --start --force-consent --all/);
 assert.match(s,/Google Calendar and Tasks: ready/);assert.match(s,/iCloud mail: connected, sending not set up/);
 assert.match(s,/leaveco \(awaiting owner sign in\), hotels \(signed in\)/);assert.match(s,/only cards ending 5005/);assert.match(s,/chatgpt connected, claude connected/);
 assert.match(statusLines(null,null,null),/Gmail sending: unknown/);
 // 0.19.1 (QA T2-10): the home PC browser and uploads appear in the live status.
 assert.match(statusLines(null,{home_browser:{registered:true,online:true,signed_in:['leaveco']}},null),/Home PC browser: online; signed in at the PC: leaveco\. Uploads \(web_upload_stage\)/);
 assert.match(statusLines(null,{home_browser:{registered:false}},null),/Home PC browser: not set up/);
});
test('hook injects card + live status for the main agent only; tool refreshes',async()=>{
 const hooks=[],tools=[];
 const api={on:(name,fn,opts)=>hooks.push({name,fn,opts}),registerTool:(f,o)=>tools.push(f)};
 const web=async a=>a==='status'?{saved_site_logins:[],purchase_cards:['3003']}:{sources:[]};
 const mail=async()=>({gmail_send_authorized:true,gmail_modify_authorized:true,google_calendar_tasks_authorized:true,icloud_connected:true,icloud_send_enabled:true});
 const c=registerCapabilities(api,web,mail);
 assert.equal(hooks[0].name,'before_prompt_build');assert.equal(hooks[0].fn({}, {agentId:'phone'}),undefined);
 await c.refresh();
 const built=hooks[0].fn({}, {agentId:'main'}),out=built.appendSystemContext;assert.match(out,/ASSISTANT CAPABILITIES/);
 // 0.20.4: the system prompt part is fixed (cacheable); the live status goes with the turn's message, marked as not typed by them.
 assert.doesNotMatch(out,/LIVE STATUS|Gmail sending/);assert.match(built.appendContext,/^\(Context added by PROCURATOR's system for this turn, not typed by the owner\.\)\nLIVE STATUS/);
 assert.match(built.appendContext,/Gmail sending: ready/);assert.match(built.appendContext,/only cards ending 3003/);
 await c.refresh();assert.equal(hooks[0].fn({}, {agentId:'main'}).appendSystemContext,out);
 // 0.52.2: in a conversation the status is added once; a later check with the same lines adds nothing; a changed line does.
 {const {TurnBlocks}=await import('./turnblocks.mjs');const {stableStatus}=await import('./capabilities.mjs');const hk=[];let cap=300;
  const c2=registerCapabilities({on:(n,f)=>hk.push(f),registerTool(){}},async a=>a==='status'?{saved_site_logins:[],purchase_cards:[String(cap)]}:{sources:[]},mail,null,new TurnBlocks());
  await c2.refresh();const chat={agentId:'main',sessionKey:'agent:main:main',sessionId:'s1'};const seen=[];
  const run=n=>{const r=hk[0]({prompt:'m'+n,currentUserMessageId:'u'+n,messages:[...seen]},chat);seen.push({role:'user',content:'m'+n+(r.appendContext?'\n\n'+r.appendContext:'')});return r;};
  const first=run(1);assert.match(first.appendContext,/LIVE STATUS \(checked [^)]+ UTC\):[\s\S]*\(block live-status [0-9a-f]{10}: sent once/);assert.match(first.appendSystemContext,/ASSISTANT CAPABILITIES/);
  await c2.refresh();const second=run(2);assert.equal(second.appendContext,undefined);assert.equal(second.appendSystemContext,first.appendSystemContext,'the card is unchanged');
  assert.equal(stableStatus('x\nLIVE STATUS (checked 2026-11-29 12:05 UTC):\n• a'),'x\nLIVE STATUS:\n• a');
  cap=250;await c2.refresh();assert.match(run(3).appendContext,/only cards ending 250/);assert.equal(run(4).appendContext,undefined);}
 const tool=tools[0]({agentId:'main'});assert.equal(tool.name,'assistant_capabilities');assert.equal(tools[0]({agentId:'phone'}),undefined);
 assert.match((await tool.execute()).content[0].text,/Calendar and Tasks: ready/);
 clearInterval(globalThis[Symbol.for('procurator.capabilities.refresh')]);
});

test('config check reports which Google connectors and optional tools are really on',()=>{
 const off=configLines({mcp:{servers:{google:{command:'node',args:['/opt/procurator/bin/google-mcp.cjs']}}},tools:{alsoAllow:['project_sources','news_headlines']}});
 assert.match(off,/read connector \(Gmail\/Drive\/Docs\): configured/);assert.match(off,/Docs creation .*NOT configured/);
 assert.match(off,/not switched on yet .*calendar_events/);assert.doesNotMatch(off,/project_sources/);
 const on=configLines({mcp:{servers:{a:{args:['google-mcp.cjs']},b:{args:['/opt/x/integrations/google-output/index.cjs']}}}});
 assert.match(on,/Docs creation \(assistant Drive folder\): configured/);assert.equal(configLines(null),'');
});
test('/permissions shows each connection in plain words with live status and is owner-only',async()=>{
 const t=permissionsText({gmail_send_authorized:true,gmail_modify_authorized:false,google_calendar_tasks_authorized:true,icloud_send_enabled:false,assistant_address:'owner+assistant@example.com (send ready)'},
  {purchase_cards:['4242'],saved_site_logins:[{site:'hotels',status:'owner_connected'},{site:'leaveco',status:'awaiting_owner_sign_in'}]});
 for(const want of ['Asks you: every email sent (/mailsend)','mark read/unread, move to/from Junk (not switched on yet)','owner+assistant@example.com','Spending cap: none · only cards ending 4242','Signed-in sites (hotels)','logs into wellsfargo.com','/callapprove'])assert.ok(t.includes(want),want);
 assert.ok(!/`/.test(t));
 const commands=[];regCaps({registerCommand:c=>commands.push(c),registerTool(){},on(){}},async()=>({}),async()=>({}),ctx=>{if(!ctx.owner)throw new Error('owner only');});
 const cmd=commands.find(c=>c.name==='permissions');
 assert.match((await cmd.handler({owner:false})).text,/owner only/);
 assert.match((await cmd.handler({owner:true})).text,/What your assistant can do/);
});

test('standard edition: the card has no code-builds line and is shorter',async()=>{
 // The module is evaluated once per process, so a fresh evaluation needs a cache-busting import.
 process.env.PROCURATOR_EDITION='standard';
 const {CARD:STD}=await import('./capabilities.mjs?edition=standard');
 process.env.PROCURATOR_EDITION='x';
 assert.ok(!STD.includes('build_prepare')&&!STD.includes('/buildapprove'));
 if(X)assert.ok(STD.length<CARD.length);else assert.equal(STD.length,CARD.length);
});

test('0.59.1: a server with the panel sign-in names its mailboxes and Google features, and a stale status is checked again first',async()=>{
 const mail={gmail_send_authorized:false,gmail_modify_authorized:false,google_calendar_tasks_authorized:false,mailboxes:[{mailbox:'gmail-carla',provider:'gmail',email:'carla@example.com'},{mailbox:'gmail-c-2',provider:'gmail',email:'c@uni.example.edu'}],
  google:{by:'signin',connected:false,address:null,features:{}}};
 const s=statusLines(mail,null,null);
 assert.match(s,/Connected mailboxes, read-only .*carla@example\.com = gmail-carla, c@uni\.example\.edu = gmail-c-2/);
 assert.match(s,/Google Calendar and Tasks: NOT yet/);assert.match(s,/Gmail sending: NOT yet — the owner connects Google on the dashboard/);assert.doesNotMatch(s,/droplet console/);
 assert.match(s,/Google Drive and Docs: NOT yet/);assert.equal(configLines({mcp:{servers:{google:{args:['google-mcp.cjs']}}}},mail),'','the tool servers are always there; the sign-in decides');
 const on=statusLines({...mail,gmail_send_authorized:true,google_calendar_tasks_authorized:true,google:{by:'signin',connected:true,address:'carla@example.com',features:{contacts:true,drive:true}}},null,null);
 assert.match(on,/Google Contacts: ready/);assert.match(on,/Google Drive and Docs \(carla@example\.com\): ready/);assert.match(on,/Calendar and Tasks: ready/);
 // the first server (gog): as before
 assert.match(statusLines({...mail,mailboxes:[],google:{by:'gog'}},null,null),/connect-google\.py/);
 const hooks=[];let n=0;const c=registerCapabilities({on:(_,f)=>hooks.push(f),registerTool(){}},async a=>a==='status'?{purchase_cards:[String(++n)]}:{sources:[]},async()=>mail);
 assert.match((await hooks[0]({}, {agentId:'main'})).appendContext,/only cards ending 1[^]*|gmail-carla/,'the first turn does not start with "not checked yet"');
 const real=Date.now;const fresh=hooks[0]({}, {agentId:'main'});assert.equal(typeof fresh.then,'undefined','a fresh status costs nothing');
 Date.now=()=>real()+61000;try{assert.match((await hooks[0]({}, {agentId:'main'})).appendContext,/only cards ending 2/);}finally{Date.now=real;}
 clearInterval(globalThis[Symbol.for('procurator.capabilities.refresh')]);
});
