import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {gateTool,withConnectorGate,outboundText,loadPolicy} from './connector-gate.mjs';
import {DIRECT_TOOLS,direct,directToolsOn,WORKER_TOOLS as GATE_WORKER_TOOLS} from './connector-gate.mjs';

const policy={mode:'enforce',tools:{
 lookup:{risk:'read'},
 mail_create_draft:{risk:'draft',outbound:true,destination:'to'},
 calendar_create_event:{risk:'own_write',outbound:true,destination:'guests'},
 web_task_step:{risk:'external',outbound:true,destination:'id'}}};
const tool=(name)=>({name,description:'',parameters:{},async execute(_id,a){return {content:[{type:'text',text:'ran '+name+' '+JSON.stringify(a)}]};}});

test('undeclared tools are registered but refuse to run',async()=>{
 const t=gateTool(tool('mystery_tool'),policy,{check:async()=>{throw new Error('not called');}});
 const r=await t.execute('1',{});
 assert.equal(r.isError,true);assert.match(r.content[0].text,/not declared by any connector manifest/);
});

test('read tools run without a health check',async()=>{
 let calls=0;const t=gateTool(tool('lookup'),policy,{check:async()=>{calls++;return {tainted:true,allowed:false};}});
 assert.match((await t.execute('1',{q:'x'})).content[0].text,/^ran lookup/);assert.equal(calls,0);
});

test('an outbound draft carrying health details to an unlisted recipient is refused; nothing runs',async()=>{
 let seen;const t=gateTool(tool('mail_create_draft'),policy,{check:async a=>{seen=a;return {tainted:true,allowed:false,reason:'carries health details'};}});
 const r=await t.execute('1',{request_id:'req-1',to:['friend@example.com'],subject:'Dr. Rivera',body:'Cardiology on Tuesday'});
 assert.equal(r.isError,true);assert.match(r.content[0].text,/health details/);
 assert.deepEqual(seen.destination,['friend@example.com']);assert.match(seen.text,/Dr\. Rivera/);assert.doesNotMatch(seen.text,/req-1/);
});

test('allowed or untainted outbound tools run',async()=>{
 const ok=gateTool(tool('mail_create_draft'),policy,{check:async()=>({tainted:true,allowed:true})});
 assert.match((await ok.execute('1',{to:['clinic@example.org'],body:'x'})).content[0].text,/^ran/);
 const clean=gateTool(tool('mail_create_draft'),policy,{check:async()=>({tainted:false,allowed:true})});
 assert.match((await clean.execute('1',{to:['a@b.co'],body:'hi'})).content[0].text,/^ran/);
});

test('the check failing refuses the tool (fails closed)',async()=>{
 const t=gateTool(tool('mail_create_draft'),policy,{check:async()=>{throw new Error('socket down');}});
 const r=await t.execute('1',{to:['a@b.co'],body:'x'});
 assert.equal(r.isError,true);assert.match(r.content[0].text,/could not run.*Nothing was sent/);
});

test('own-account changes with no other recipient skip the check; with guests they are checked',async()=>{
 let calls=0;const t=gateTool(tool('calendar_create_event'),policy,{check:async()=>{calls++;return {tainted:true,allowed:false,reason:'no'};}});
 assert.match((await t.execute('1',{title:'Cardiology'})).content[0].text,/^ran/);
 assert.match((await t.execute('1',{title:'Cardiology',guests:[]})).content[0].text,/^ran/);
 assert.equal(calls,0);
 assert.equal((await t.execute('1',{title:'Cardiology',guests:['x@y.co']})).isError,true);assert.equal(calls,1);
});

test('browser steps send the session id as a session destination',async()=>{
 let seen;const t=gateTool(tool('web_task_step'),policy,{check:async a=>{seen=a;return {tainted:false};}});
 await t.execute('1',{id:'abcdef0123456789',steps:[{kind:'fill',ref:'e1',value:'Lisinopril'}]});
 assert.equal(seen.destination_kind,'session');assert.equal(seen.destination,'abcdef0123456789');assert.match(seen.text,/Lisinopril/);assert.doesNotMatch(seen.text,/e1/);
});

test('audit mode lets everything run',async()=>{
 const t=gateTool(tool('mystery'),{...policy,mode:'audit'});
 assert.match((await t.execute('1',{})).content[0].text,/^ran/);
});

test('withConnectorGate wraps tools and tool factories',async()=>{
 const reg=[];const api={registerTool:(t,o)=>reg.push([t,o]),registerCommand(){}};
 const g=withConnectorGate(api,{policy,check:async()=>({tainted:false})});
 g.registerTool(tool('mystery'));g.registerTool(ctx=>ctx.agentId==='main'?tool('lookup'):undefined,{optional:true});
 assert.equal((await reg[0][0]({}).execute('1',{})).isError,true);   // 0.49.0: every named tool is a function of the session
 assert.equal(reg[1][0]({agentId:'other'}),undefined);
 assert.match((await reg[1][0]({agentId:'main'}).execute('1',{})).content[0].text,/^ran lookup/);
 assert.equal(reg[1][1].optional,true);
});

test('outboundText skips bookkeeping fields',()=>{
 assert.equal(outboundText({request_id:'r',id:'s',to:['a@b.co'],body:'hello',steps:[{ref:'e3',value:'v'}]}),'a@b.co\nhello\nv');
});

test('the shipped policy declares every tool this plugin registers and copies are identical',()=>{
 const p=loadPolicy();assert.ok(p&&p.tools.web_task_prepare&&p.tools.mail_create_draft&&p.tools.phone_prepare_call);
 assert.equal(p.mode,'enforce');
 for(const dir of ['../mail-plugin/','../voice-plugin/']){
  assert.equal(fs.readFileSync(new URL(dir+'connector-gate.mjs',import.meta.url),'utf8'),fs.readFileSync(new URL('./connector-gate.mjs',import.meta.url),'utf8'));
  assert.deepEqual(JSON.parse(fs.readFileSync(new URL(dir+'connector-policy.json',import.meta.url),'utf8')),p);
 }
});

test('editions: an x-only tool refuses on a standard box and runs on PROCURATOR-X',async()=>{
 const pol={mode:'enforce',tools:{build_prepare:{risk:'draft',edition:'x'}}};
 const prev=process.env.PROCURATOR_EDITION;
 try{
  process.env.PROCURATOR_EDITION='standard';
  const r=await gateTool(tool('build_prepare'),pol,{check:async()=>{throw new Error('not called');}}).execute('1',{});
  assert.equal(r.isError,true);assert.match(r.content[0].text,/PROCURATOR-X/);
  process.env.PROCURATOR_EDITION='x';
  assert.match((await gateTool(tool('build_prepare'),pol,{check:async()=>{throw new Error('not called');}}).execute('1',{})).content[0].text,/^ran build_prepare/);
 }finally{if(prev===undefined)delete process.env.PROCURATOR_EDITION;else process.env.PROCURATOR_EDITION=prev;}
});

// 0.49.0 agents: a task session gets only its run setup's tools, hidden and refused; the chat is not narrowed; fail closed.
test('agent scope: task sessions get only their tools; chat unchanged; no lookup means no tools',async()=>{
 const {scopeFor,SCOPE_KEY}=await import('./connector-gate.mjs');
 const reg=[];const api={registerTool:(t,o)=>reg.push([t,o]),registerCommand(){}};
 const registry={};
 const g=withConnectorGate(api,{policy,check:async()=>({tainted:false}),registry});
 g.registerTool(tool('lookup'));g.registerTool(ctx=>tool('mail_create_draft'),{name:'mail_create_draft'});
 const lead={sessionKey:'agent:main:deepwork-7-l1'},chat={sessionKey:'agent:main:main'},pkt={sessionKey:'agent:main:mission-bg'};
 assert.equal(reg[0][0](lead),undefined,'no lookup published: hidden');
 assert.ok(reg[0][0](chat),'the chat is not narrowed');
 let allowed=new Set(['lookup']);
 registry[SCOPE_KEY]=k=>k.startsWith('agent:main:deepwork-7')||k==='agent:main:mission-bg'?{tools:allowed,agent:'Legal'}:null;
 assert.ok(reg[0][0](lead));assert.equal(reg[1][0](lead),undefined);assert.ok(reg[1][0](chat));assert.ok(reg[0][0](pkt));
 const t=reg[0][0](lead);allowed=new Set();
 const r=await t.execute('1',{});assert.equal(r.isError,true);assert.match(r.content[0].text,/not part of this task's agent \(Legal\)/);
 registry[SCOPE_KEY]=()=>{throw new Error('x');};
 assert.equal(reg[0][0](lead),undefined,'a lookup that throws: hidden');
 assert.equal(scopeFor('agent:main:webtask-abc',registry).agent,'browser-task worker','0.51.7: the browser-task worker gets its task tools only, from every plugin');
 assert.equal(reg[0][1].name,'lookup');
});

// 0.52.2: the tools behind most requests are marked direct-only, so the gateway keeps them model-visible (no tool_search round).
test('0.52.2 direct tools: listed tools are marked for every session that may use them; nothing else is; the switch turns it off',async()=>{
 const reg=[];const api={registerTool:(t,o)=>reg.push([t,o])};
 const pol={mode:'enforce',tools:{web_read:{risk:'read'},web_task_step:{risk:'external',outbound:true,destination:'id'},lookup:{risk:'read'},mail_create_draft:{risk:'draft',outbound:true,destination:'to'}}};
 const g=withConnectorGate(api,{policy:pol,check:async()=>({tainted:false}),registry:{}});
 g.registerTool(tool('web_read'));g.registerTool(ctx=>ctx.agentId==='main'?tool('web_task_step'):undefined,{name:'web_task_step'});
 g.registerTool(tool('lookup'));g.registerTool(tool('mail_create_draft'));g.registerTool(tool('mystery'));
 const chat={agentId:'main',sessionKey:'agent:main:main'},worker={agentId:'main',sessionKey:'agent:main:webtask-abc'};
 assert.equal(reg[0][0](chat).catalogMode,'direct-only');
 assert.match((await reg[0][0](chat).execute('1',{q:'x'})).content[0].text,/^ran web_read/,'a marked tool still runs');
 assert.equal(reg[1][0](chat).catalogMode,'direct-only','a tool built per session is marked too');
 assert.equal(reg[1][0]({agentId:'phone',sessionKey:'agent:phone:x'}),undefined,'a tool that does not exist in a session stays absent');
 assert.equal(reg[1][0](worker).catalogMode,'direct-only','the worker sees its step tool directly');
 assert.equal(reg[0][0](worker),undefined,'the mark never adds a tool: web_read is not one of the worker\'s twelve');
 assert.equal(reg[2][0](chat).catalogMode,undefined,'an unlisted tool stays behind search');
 assert.equal(reg[3][0](chat).catalogMode,undefined);
 assert.equal(reg[4][0](chat).catalogMode,undefined);
 assert.equal((await reg[4][0](chat).execute('1',{})).isError,true,'an undeclared tool still refuses');
 // the gate's health check still runs on a marked outbound tool
 let seen=0;const g2=withConnectorGate({registerTool:(t,o)=>reg.push([t,o])},{policy:pol,check:async()=>{seen++;return {tainted:true,allowed:false,reason:'carries health details'};},registry:{}});
 g2.registerTool(tool('web_task_step'));
 const marked=reg.at(-1)[0](chat);assert.equal(marked.catalogMode,'direct-only');
 assert.equal((await marked.execute('1',{id:'abc',steps:[{kind:'fill',value:'A1c 7.2'}]})).isError,true);assert.equal(seen,1);
 // the list
 for(const n of GATE_WORKER_TOOLS)assert.ok(DIRECT_TOOLS.has(n),'every worker tool is direct: '+n);
 assert.ok(DIRECT_TOOLS.size<=40,'the list stays short: each entry is a schema on every call');
 for(const n of ['web_browser_open','web_vault_signin','activity_report','memory_search','calendar_events','date_calc'])assert.ok(DIRECT_TOOLS.has(n),n);
 for(const n of ['health_labs_list','mail_send','phone_prepare_call','web_purchase'])assert.equal(DIRECT_TOOLS.has(n),false,n+' stays behind search');
 // every name on the list is a tool some connector manifest declares (a misspelt name would silently stay behind search)
 {const shipped=loadPolicy();for(const n of DIRECT_TOOLS)assert.ok(shipped.tools[n],n+' is declared in connector-policy.json');}
 // the switch
 assert.equal(directToolsOn({}),true);assert.equal(directToolsOn({PROCURATOR_DIRECT_TOOLS:'off'}),false);assert.equal(directToolsOn({PROCURATOR_DIRECT_TOOLS:'0'}),false);
 assert.equal(direct(tool('web_read'),null,{PROCURATOR_DIRECT_TOOLS:'off'}).catalogMode,undefined);
 const same=tool('lookup');assert.equal(direct(same),same,'an unlisted tool is returned as it was');
 assert.equal(direct({description:'x'},'web_read').catalogMode,'direct-only','a tool named only at registration is matched by that name');
 assert.equal(direct(undefined),undefined);assert.deepEqual(direct([tool('web_read'),tool('lookup')]).map(t=>t.catalogMode),['direct-only',undefined]);
});
