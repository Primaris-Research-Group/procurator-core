import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {registerLibrary,savableWorkspaceFile,OUTPUTS_NOTE} from './library.mjs';

function setup({outputs=false}={}){
 const ws=fs.mkdtempSync(path.join(os.tmpdir(),'ws-'))+'/',inbox=fs.mkdtempSync(path.join(os.tmpdir(),'inb-')),tools={},hooks=[],calls=[];let cmd;
 const api={registerTool:(f,m)=>{tools[m.name]=f;},registerCommand:c=>{cmd=c;},on:(n,f,o)=>{hooks.push({n,f,o});}};
 const state={outputs};
 const call=async(a,args,priv)=>{calls.push([a,args,priv,args.file&&fs.existsSync(path.join(inbox,args.file))?fs.readFileSync(path.join(inbox,args.file)).toString():null]);
  if(a==='library_setting')return args.key?{...state,[args.key]:args.value}:state;
  if(a==='library_save_output')return {saved:true,item:{id:'lib_1'}};
  return {};};
 registerLibrary(api,call,()=>{},{timers:false,ttl:0,inbox,workspaceRoots:[ws]});
 const tool=(sk='agent:main:main')=>tools.library_save_output({sessionKey:sk});
 return {ws,inbox,calls,tool,cmd:()=>cmd,hooks,state};
}
const parse=r=>JSON.parse(r.content[0].text);

test('the tool passes title and text with the chat scope; a packet session is marked as packets',async()=>{
 const t=setup();
 await t.tool().execute('1',{title:'Plan',text:'body'});
 const a=t.calls.find(c=>c[0]==='library_save_output');
 assert.deepEqual([a[1].title,a[1].text,a[1].scope],['Plan','body','chat']);
 await t.tool('agent:main:mission-acme-run1').execute('2',{title:'Plan',text:'body'});
 assert.equal(t.calls.filter(c=>c[0]==='library_save_output')[1][1].scope,'packets');
});

test('a workspace file goes through the inbox; files outside the workspace, hidden files and setup files are refused',async()=>{
 const t=setup();
 fs.writeFileSync(t.ws+'report.md','# Report');fs.writeFileSync(t.ws+'AGENTS.md','secret setup');fs.mkdirSync(t.ws+'memory');fs.writeFileSync(t.ws+'memory/2026-11-09.md','x');
 const ok=await t.tool().execute('1',{title:'Report',path:t.ws+'report.md'});
 const c=t.calls.find(x=>x[0]==='library_save_output');
 assert.equal(c[3],'# Report');assert.equal(c[1].name,'report.md');assert.equal(c[1].path,undefined);assert.ok(!ok.isError);
 for(const p of [t.ws+'AGENTS.md',t.ws+'memory/2026-11-09.md','/etc/passwd']){
  const r=await t.tool().execute('2',{title:'x',path:p});assert.equal(r.isError,true);
 }
 assert.equal(t.calls.filter(x=>x[0]==='library_save_output').length,1);
});

test('the model cannot reach the Telegram uploads folder through path',async()=>{
 const t=setup();
 const r=await t.tool().execute('1',{title:'x',path:'/home/node/.openclaw/media/inbound/file.pdf'});
 assert.equal(r.isError,true);
});

test('savableWorkspaceFile',()=>{
 assert.equal(savableWorkspaceFile('/w/a/b.md',['/w/']),true);
 for(const f of ['/w/.env','/w/x/.git/c','/w/node_modules/x/i.js','/w/memory/a.md','/w/MEMORY.md','/w2/a.md','/w/user.md'])assert.equal(savableWorkspaceFile(f,['/w/']),false,f);
});

test('/library outputs on|off sets the switch and says what it does',async()=>{
 const t=setup();
 const on=await t.cmd().handler({args:'outputs on'});
 assert.match(on.text,/can now be saved/);assert.match(on.text,/not pinned/);
 assert.deepEqual(t.calls.find(c=>c[0]==='library_setting'&&c[1].key)[1],{key:'outputs',value:true});
 assert.match((await t.cmd().handler({args:'outputs off'})).text,/will not save/);
 assert.match((await t.cmd().handler({args:'auto'})).text,/documents I write are not saved/);
});

test('the assistant is only told to save outputs when the owner turned it on, in the main chat',async()=>{
 const hook=t=>t.hooks.find(h=>h.o?.registrationId==='procurator-library-outputs').f;
 const off=setup();assert.equal(await hook(off)({}, {agentId:'main',sessionKey:'agent:main:main'}),undefined);
 const on=setup({outputs:true});
 assert.equal((await hook(on)({}, {agentId:'main',sessionKey:'agent:main:main'})).appendContext,OUTPUTS_NOTE);
 assert.equal(await hook(on)({}, {agentId:'main',sessionKey:'agent:main:mission-acme-run1'}),undefined);
 assert.equal(await hook(on)({}, {agentId:'worker',sessionKey:'agent:main:main'}),undefined);
});

test('/library encrypt reports plainly and tells the owner to back up the key',async()=>{
 const t=setup();
 const base={sealed:3,plain:0,rewritten:3,key:'present',available:true};
 const call2=async(a,args)=>{t.calls.push([a,args]);return a==='library_encrypt'?{...base,on:args.op!=='off'}:{}};
 let cmd;registerLibrary({registerTool(){},registerCommand:c=>{cmd=c;},on(){}},call2,()=>{},{timers:false});
 const on=(await cmd.handler({args:'encrypt on'})).text;
 assert.match(on,/3 existing file\(s\) were encrypted/);assert.match(on,/libcrypt\.py export/);assert.match(on,/text used for search is not encrypted/);
 assert.match((await cmd.handler({args:'encrypt status'})).text,/Encryption is on\./);
 assert.match((await cmd.handler({args:'encrypt off'})).text,/turned back into plain files/);
 assert.match((await cmd.handler({args:'encrypt wat'})).text,/Use \/library encrypt/);
});

test('only the owner\'s own chat may see iCloud imports, and the model cannot claim to be it',async()=>{
 const {scopeOf}=await import('./library.mjs');
 for(const k of ['agent:main:main','agent:main:telegram:direct:100000001'])assert.deepEqual(scopeOf(k),{scope:'chat',owner_chat:true},k);
 for(const k of ['','other','agent:other:main','agent:main:subagent:1','agent:main:cron:1','agent:main:deepwork-4-l1','agent:main:webtask-1','agent:main:conv-1','agent:main:telegram:group:-100'])
  assert.deepEqual(scopeOf(k),{scope:'chat',owner_chat:false},k);
 assert.deepEqual(scopeOf('agent:main:mission-trip'),{scope:'packets',packet:'trip',owner_chat:false});
 const made=[],calls=[];
 registerLibrary({registerTool:f=>made.push(f({sessionKey:'agent:main:subagent:1'})),registerCommand(){}},async(a,x)=>{calls.push([a,x]);return {};},()=>{},{timers:false});
 await made.find(t=>t.name==='library_search').execute('1',{query:'x',owner_chat:true,scope:'chat'});
 assert.equal(calls.at(-1)[1].owner_chat,false);
});
