import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {attachedFiles,registerLibraryAutosave,AUTOSAVE_NOTE,MAX_FILES,recentInboundFiles,RECENT_MS} from './library-autosave.mjs';
import {registerLibrary} from './library.mjs';

const ROOT='/home/node/.openclaw/media/';
function setup(){
 const media=fs.mkdtempSync(path.join(os.tmpdir(),'media-')),inbox=fs.mkdtempSync(path.join(os.tmpdir(),'inb-'));
 const root=media+'/';const hooks={},calls=[];
 const api={on:(n,f,o)=>{hooks[n]={f,o};},registerTool(){},registerCommand(){}};
 const call=async(a,args)=>{calls.push([a,args,fs.existsSync(path.join(inbox,String(args.file||'x')))?fs.readFileSync(path.join(inbox,args.file)).toString():null]);return {saved:true};};
 registerLibraryAutosave(api,call,{inbox,roots:[root]});
 const put=(name,data)=>{const p=path.join(media,name);fs.writeFileSync(p,data);return p;};
 return {api,hooks,calls,put,root,media,inbox};
}
const ctx={agentId:'main',sessionKey:'agent:main:main',runId:'run7'};
const wait=()=>new Promise(r=>setTimeout(r,60));

test('attachedFiles reads only the gateway marker, only under the media root, once each',()=>{
 const roots=['/m/'];
 const t='hello\n[media attached: /m/a.pdf (application/pdf)]\n[media attached 2/3: /m/b.eml (message/rfc822) | https://x/y]\n[media attached: /m/a.pdf (application/pdf)]\n[media attached: /etc/passwd (text/plain)]\n[media attached: /m/../etc/shadow (text/plain)]';
 const f=attachedFiles(t,{roots});
 assert.deepEqual(f.map(x=>x.path),['/m/a.pdf','/m/b.eml']);
 assert.equal(f[0].mime,'application/pdf');
});
test('a message that only mentions a file or pastes a path is not an upload',()=>{
 assert.deepEqual(attachedFiles('please read /m/a.pdf and Contract.pdf',{roots:['/m/']}),[]);
 assert.deepEqual(attachedFiles('',{roots:['/m/']}),[]);
});
test('at most ten files per message',()=>{
 const t=Array.from({length:14},(_,i)=>`[media attached: /m/f${i}.txt (text/plain)]`).join('\n');
 assert.equal(attachedFiles(t,{roots:['/m/']}).length,MAX_FILES);
});
test('the hook captures each file through the inbox on the owner socket and adds a one-line note',async()=>{
 const s=setup();const p1=s.put('Rotation_Schedule---3f2a9c1b.eml','Subject: hi');const p2=s.put('a.pdf','%PDF-1.4 body');
 const r=s.hooks.before_prompt_build.f({messages:[{role:'user',content:`[media attached 1/2: ${p1} (message/rfc822)]\n[media attached 2/2: ${p2} (application/pdf)]`}]},ctx);
 assert.match(r.appendContext,/These 2 files are being saved/);assert.equal(s.hooks.before_prompt_build.o.priority,84);
 await wait();
 assert.equal(s.calls.length,2);
 for(const [a,args,body] of s.calls){assert.equal(a,'library_capture');assert.match(args.file,/^[a-f0-9]{32}\.bin$/);assert.equal(args.source,'telegram');assert.equal(args.origin_ref.startsWith('run7:'),true);}
 assert.equal(s.calls[0][1].name,'Rotation Schedule.eml');assert.equal(s.calls[0][2],'Subject: hi');
 assert.equal(s.calls[0][1].origin_ref,s.calls[1][1].origin_ref,'one message, one confirmation');
});
test('not in missions, web tasks, other agents, or when there is no marker',async()=>{
 const s=setup();const p=s.put('a.txt','x');const ev={messages:[{role:'user',content:`[media attached: ${p} (text/plain)]`}]};
 for(const c of [{agentId:'main',sessionKey:'agent:main:mission-tender-1'},{agentId:'main',sessionKey:'agent:main:webtask-ab'},{agentId:'other',sessionKey:'agent:main:main'}])assert.equal(s.hooks.before_prompt_build.f(ev,c),undefined);
 assert.equal(s.hooks.before_prompt_build.f({messages:[{role:'user',content:'just text'}]},ctx),undefined);
 await wait();assert.equal(s.calls.length,0);
});
test('a file outside the media root is never read, and one failure does not stop the next',async()=>{
 const s=setup();const good=s.put('ok.txt','fine');const bad=path.join(os.tmpdir(),'outside.txt');fs.writeFileSync(bad,'secret');
 const ev={messages:[{role:'user',content:`[media attached 1/2: ${s.root}missing.txt (text/plain)]\n[media attached 2/2: ${good} (text/plain)]`}]};
 s.hooks.before_prompt_build.f(ev,ctx);await wait();
 assert.equal(s.calls.length,1);assert.equal(s.calls[0][2],'fine');
 s.hooks.before_prompt_build.f({messages:[{role:'user',content:`[media attached: ${bad} (text/plain)]`}]},ctx);await wait();assert.equal(s.calls.length,1);
});
test('the same file in a retried turn is captured once',async()=>{
 const s=setup();const p=s.put('a.txt','same');const ev={messages:[{role:'user',content:`[media attached: ${p} (text/plain)]`}]};
 s.hooks.before_prompt_build.f(ev,ctx);await wait();s.hooks.before_prompt_build.f(ev,ctx);await wait();
 assert.equal(s.calls.length,1);
});
test('a file over 25 MB is reported to the broker, not copied',async()=>{
 const s=setup();const p=s.put('big.bin','x');
 const fsx={...fs,statSync:q=>q===fs.realpathSync(p)?{isFile:()=>true,size:26*1024*1024,mtimeMs:1}:fs.statSync(q)};
 const calls=[];const hooks={};registerLibraryAutosave({on:(n,f)=>{hooks[n]=f;}},async(a,args)=>{calls.push([a,args]);return {};},{fs:fsx,inbox:s.inbox,roots:[s.root]});
 hooks.before_prompt_build({messages:[{role:'user',content:`[media attached: ${p} (application/octet-stream)]`}]},ctx);await wait();
 assert.equal(calls.length,1);assert.equal(calls[0][1].oversize,true);assert.equal(calls[0][1].file,undefined);
});

function libraryCommand(handlerResults={}){
 let cmd;const calls=[];
 registerLibrary({registerTool(){},registerCommand:c=>{cmd=c;},on(){}},async(a,args,priv)=>{if(a!=='library_pinned')calls.push([a,args,priv]);const r=handlerResults[a]??{};return typeof r==='function'?r(args):r;},()=>{},{ttl:1e9,timers:false});
 return {run:args=>cmd.handler({args}),calls};
}
test('/library auto and quiet read and change the settings (owner socket)',async()=>{
 const c=libraryCommand({library_setting:a=>a.key?{auto:a.value,quiet:false}:{auto:true,quiet:false,collection:'uploads'}});
 assert.match((await c.run('auto')).text,/Autosave is on/);
 assert.match((await c.run('auto off')).text,/Autosave is off/);
 assert.deepEqual(c.calls.at(-1),['library_setting',{key:'auto',value:false},true]);
 const q=libraryCommand({library_setting:{auto:true,quiet:true}});
 assert.match((await q.run('quiet on')).text,/Quiet on/);
});
test('/library collection and recent',async()=>{
 const c=libraryCommand({library_setting:{collection:'tenders'},library_recent:{items:[{id:'lib_aaaaaaaaaaaa',title:'a.pdf',source:'telegram',collection:'uploads',added:'2026-11-09 10:00',status:'ready'},{id:'lib_bbbbbbbbbbbb',title:'b.eml',source:'telegram',collection:'uploads',added:'2026-11-09 10:01',status:'stored_only'}]}});
 assert.match((await c.run('collection Tenders 2026')).text,/"tenders"/);
 assert.deepEqual(c.calls[0],['library_setting',{key:'collection',value:'Tenders-2026'},true]);
 const r=(await c.run('recent 5')).text;assert.match(r,/a\.pdf \(telegram/);assert.match(r,/kept without text/);
 assert.deepEqual(c.calls.at(-1),['library_recent',{limit:5,scope:'owner'},true]);
});

test('/library caption switches picture descriptions',async()=>{
 const c=libraryCommand({library_setting:a=>a.key?{caption:a.value}:{auto:true,quiet:false,caption:true}});
 assert.match((await c.run('caption off')).text,/descriptions are off/);
 assert.deepEqual(c.calls.at(-1),['library_setting',{key:'caption',value:false},true]);
 assert.match((await c.run('caption on')).text,/described once/);
 assert.match((await c.run('auto')).text,/picture descriptions are on/);
});

test('/library drive turns the mirror on, reports status and says what off means',async()=>{
 const c=libraryCommand({library_drive:a=>a.op==='off'?{enabled:false}:{enabled:true,alias:'me',paused:null,items:{mirrored:3,queued:1,skipped:1},folder_link:'https://drive.google.com/drive/folders/x',queued:2,more:false,health:a.value}});
 assert.match((await c.run('drive on')).text,/Drive mirror on for me\. 3 mirrored, 1 waiting, 1 skipped, 0 failed/);
 assert.deepEqual(c.calls.at(-1),['library_drive',{op:'on',alias:undefined,value:undefined},true]);
 await c.run('drive on work');assert.equal(c.calls.at(-1)[1].alias,'work');
 assert.match((await c.run('drive off')).text,/already in your Drive stay/);
 assert.match((await c.run('drive sync')).text,/Copying 2 existing/);
 assert.match((await c.run('drive health on')).text,/Health-labeled files will now be copied/);
 assert.match((await c.run('drive bogus')).text,/Use \/library drive/);
});

test('/library save attachments switches saving of opened email attachments',async()=>{
 const c=libraryCommand({library_setting:a=>a.key?{attachments:a.value}:{auto:true,quiet:false,caption:true,attachments:false}});
 assert.match((await c.run('save attachments on')).text,/also saved to your library/);
 assert.deepEqual(c.calls.at(-1),['library_setting',{key:'attachments',value:true},true]);
 assert.match((await c.run('attachments off')).text,/not saved/);
 assert.match((await c.run('auto')).text,/email attachments I open are not saved/);
});

// Nov 10, live box: OpenClaw 2026.10.9 writes Telegram uploads as media://inbound/ID with the owner's file name in quotes
// (src/auto-reply/media-note.ts), not as an absolute path, so nothing was captured. Fixture: fixtures/openclaw-2026.10.9-media-note.txt.
test('2026.10.9 marker: media://inbound/ID maps to MEDIA_ROOT/inbound/ID and keeps the owner\'s file name',()=>{
 const fx=fs.readFileSync(new URL('./fixtures/openclaw-2026.10.9-media-note.txt',import.meta.url),'utf8');
 assert.deepEqual(attachedFiles(fx,{roots:[ROOT]}),[{path:ROOT+'inbound/9f2c41d07a.txt',mime:'text/plain',name:'TestFile2.txt'}]);
 const album='[media attached: 2 files]\n[media attached 1/2: media://inbound/a1.pdf (application/pdf) "Contract \\"final\\".pdf"]\n[media attached 2/2: media://inbound/b2.jpg (image/jpeg) | https://x/y "photo.jpg"]';
 assert.deepEqual(attachedFiles(album,{roots:[ROOT]}).map(f=>[f.path,f.name]),[[ROOT+'inbound/a1.pdf','Contract "final".pdf'],[ROOT+'inbound/b2.jpg','photo.jpg']]);
 for(const bad of ['[media attached: media://inbound/..%2Fsecret (text/plain)]','[media attached: media://inbound/a%2Fb (text/plain)]','[media attached: media://outbound/x (text/plain)]','[media attached: media://inbound/ (text/plain)]'])
  assert.deepEqual(attachedFiles(bad,{roots:[ROOT]}),[],bad);
});
test('2026.10.9 marker through the hook: the stored file is captured under the owner\'s file name',async()=>{
 const s=setup();fs.mkdirSync(path.join(s.media,'inbound'));fs.writeFileSync(path.join(s.media,'inbound','9f2c41d07a.txt'),'This is test file 2\n');
 const r=s.hooks.before_prompt_build.f({prompt:'[media attached: media://inbound/9f2c41d07a.txt (text/plain) "TestFile2.txt"]\nPlease read it'},ctx);
 assert.match(r.appendContext,/This file is being saved/);await wait();
 assert.equal(s.calls.length,1);assert.equal(s.calls[0][1].name,'TestFile2.txt');assert.equal(s.calls[0][2],'This is test file 2\n');
});

// Nov 10 (live box): the files were in MEDIA_ROOT/inbound but no marker reached the hook. A file stored in the last few
// minutes is captured on the owner's next turn even without a marker; older files are not; a file is announced once.
test('fallback: a fresh upload in MEDIA_ROOT/inbound is saved without a marker, under its original name, once',async()=>{
 const s=setup();const inb=path.join(s.media,'inbound');fs.mkdirSync(inb);
 fs.writeFileSync(path.join(inb,'TestFile2---ea00f680-8f42-4d64-a841-f30b838b5463.txt'),'This is test file 2\n');
 const old=path.join(inb,'Old_Report---314058f7-a4e4-48ca-884e-8195bcdef4be.pdf');fs.writeFileSync(old,'%PDF old');
 const t=(Date.now()-RECENT_MS-60000)/1000;fs.utimesSync(old,t,t);
 const r=s.hooks.before_prompt_build.f({prompt:'Please tell me if you can open this file'},ctx);
 assert.match(r.appendContext,/This file is being saved/);await wait();
 assert.equal(s.calls.length,1);assert.equal(s.calls[0][1].name,'TestFile2.txt');assert.equal(s.calls[0][2],'This is test file 2\n');
 assert.equal(s.hooks.before_prompt_build.f({prompt:'thanks'},ctx),undefined,'not announced again on the next turn');await wait();
 assert.equal(s.calls.length,1);
 assert.equal(s.hooks.before_prompt_build.f({prompt:'x'},{agentId:'main',sessionKey:'agent:main:mission-tender-1'}),undefined,'never from a mission');
});
test('recentInboundFiles ignores old, empty, hidden and linked files',()=>{
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'media-'))+'/';const inb=d+'inbound/';fs.mkdirSync(inb);
 fs.writeFileSync(inb+'a---ea00f680-8f42-4d64-a841-f30b838b5463.txt','x');fs.writeFileSync(inb+'empty.txt','');fs.writeFileSync(inb+'.hidden','x');
 fs.symlinkSync('/etc/hosts',inb+'link.txt');
 assert.deepEqual(recentInboundFiles({roots:[d]}).map(f=>f.name),['a.txt']);
 assert.deepEqual(recentInboundFiles({roots:[d],now:Date.now()+RECENT_MS+120000}),[]);
});
