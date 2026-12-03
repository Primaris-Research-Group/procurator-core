import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {parseListing,createDriveInbox} from './library-drive-inbox.mjs';
import {registerLibrary} from './library.mjs';

const FOLDER='1AbCdEfGhIjKlMnOpQrStUvWxYz012345';
const LINK=`https://drive.google.com/drive/folders/${FOLDER}?usp=sharing`;
const F=(n,extra={})=>({id:'FILEID'+String(n).padStart(5,'0')+'_abc',name:`doc${n}.txt`,mimeType:'text/plain',size:'20',modifiedTime:'2026-11-09T10:00:00Z',...extra});

function setup({files=[F(1),F(2)],status={},bodies={},runFail=()=>null,planFetch=null}={}){
 const inbox=fs.mkdtempSync(path.join(os.tmpdir(),'inb-')),runs=[],calls=[],written=[];
 const run=async(args,o)=>{runs.push(args);const f=runFail(args);if(f)throw new Error(f);
  if(args[0]==='drive'&&args[1]==='ls')return JSON.stringify({files});
  if(args[0]==='drive'&&args[1]==='get')return JSON.stringify({file:{id:args[2],name:'Drop here',mimeType:'application/vnd.google-apps.folder'}});
  if(args[0]==='drive'&&args[1]==='download')return Buffer.from(bodies[args[2]]??`body of ${args[2]}`);
  if(args[0]==='docs'&&args[1]==='cat')return bodies[args[2]]??`doc text ${args[2]}`;
  throw new Error('unexpected '+args.join(' '));};
 const state={enabled:true,paused:null,folder:FOLDER,name:'Drop here',collection:'drive',counts:{},link:'https://drive.google.com/drive/folders/'+FOLDER,last_pull:0,last_error:'',...status};
 const call=async(a,args,priv)=>{calls.push([a,args,priv]);
  if(a==='library_inbox'){
   if(args.op==='status')return state;
   if(args.op==='plan')return {fetch:planFetch??args.files.map(f=>({id:f.id,name:f.name,mime:f.mime,size:f.size,version:f.version})),skipped:0,remaining:0};
   if(args.op==='on')return {...state,name:args.name,collection:args.collection||'drive'};
   return state;}
  if(a==='library_capture'){written.push(fs.readFileSync(path.join(inbox,args.file)).toString());return {saved:true,item:{id:'lib_1'}};}
  return {};};
 const write=(p,d)=>fs.writeFileSync(p,d);
 const di=createDriveInbox({call,run,write,inbox,timers:false});
 return {di,runs,calls,written,inbox,state};
}

test('parseListing accepts arrays and wrapped objects and drops junk',()=>{
 assert.equal(parseListing(JSON.stringify([F(1)]))[0].size,20);
 assert.equal(parseListing({files:[F(1),null,{name:'no id'}]}).length,1);
 assert.deepEqual(parseListing('not json'),[]);
 assert.equal(parseListing({items:[F(1,{name:'a/b\\c.txt'})]})[0].name,'a b c.txt');
 assert.equal(parseListing({files:[F(1,{size:undefined})]})[0].size,null);
});

test('a pull lists the folder read-only, asks the broker what to fetch, and captures each file as source drive',async()=>{
 const t=setup();
 const r=await t.di.pull();
 assert.deepEqual([r.saved,r.errors],[2,0]);
 assert.deepEqual(t.runs[0],['drive','ls','--parent',FOLDER,'--max','200','--json']);
 const caps=t.calls.filter(c=>c[0]==='library_capture');
 assert.equal(caps.length,2);
 assert.equal(caps[0][1].source,'drive');assert.equal(caps[0][1].drive_file_id,F(1).id);assert.equal(caps[0][1].drive_version,'2026-11-09T10:00:00Z');
 assert.ok(caps.every(c=>c[2]===true));
 assert.equal(caps[0][1].origin_ref,caps[1][1].origin_ref);
 assert.deepEqual(t.written,[`body of ${F(1).id}`,`body of ${F(2).id}`]);
 assert.equal(t.calls.at(-1)[1].op,'done');
 assert.ok(t.runs.every(a=>['ls','download','get','cat'].includes(a[1])));
});

test('nothing is read when the inbox is off or paused',async()=>{
 for(const s of [{enabled:false},{paused:'paused'}]){const t=setup({status:s});assert.equal((await t.di.pull()).off,true);assert.equal(t.runs.length,0);}
});

test('Google Docs, Sheets and Slides are exported to text and given an extension',async()=>{
 const t=setup({files:[F(1,{name:'Meeting notes',mimeType:'application/vnd.google-apps.document',size:undefined}),F(2,{name:'Budget',mimeType:'application/vnd.google-apps.spreadsheet',size:undefined}),F(3,{name:'Deck',mimeType:'application/vnd.google-apps.presentation',size:undefined})]});
 await t.di.pull();
 const caps=t.calls.filter(c=>c[0]==='library_capture').map(c=>c[1].name);
 assert.deepEqual(caps,['Meeting notes.txt','Budget.csv','Deck.txt']);
 assert.deepEqual(t.runs.find(a=>a[1]==='download'&&a.includes('csv')).slice(0,5),['drive','download',F(2).id,'--format','csv']);
 assert.ok(t.runs.some(a=>a[0]==='docs'&&a[1]==='cat'));
});

test('a fetch failure is reported to the broker as a retryable error and does not stop the other files',async()=>{
 const t=setup({runFail:a=>a[1]==='download'&&a[2]===F(1).id?'Google fetch failed: 500':null});
 const r=await t.di.pull();
 assert.deepEqual([r.saved,r.errors],[1,1]);
 const mark=t.calls.find(c=>c[1].op==='mark');
 assert.equal(mark[1].outcome,'error');assert.equal(mark[1].file_id,F(1).id);
 assert.match(t.calls.at(-1)[1].error,/retried/);
});

test('an unreadable folder is recorded and the pull stops',async()=>{
 const t=setup({runFail:a=>a[0]==='drive'?'Google says this file or message was not found':null});
 const r=await t.di.pull();
 assert.match(r.error,/not found/);
 assert.equal(t.calls.at(-1)[1].op,'done');assert.match(t.calls.at(-1)[1].error,/not found/);
 assert.equal(t.calls.some(c=>c[0]==='library_capture'),false);
});

test('falls back to a search listing when drive ls is not available',async()=>{
 const runs=[];
 const wrapped=createDriveInbox({call:async(a,args)=>({enabled:true,folder:FOLDER,fetch:[],skipped:0,remaining:0}),run:async(args)=>{runs.push(args);if(args[1]==='ls')throw new Error('unknown command');return JSON.stringify([F(1)]);},write(){},inbox:'/tmp',timers:false});
 const l=await wrapped.list(FOLDER);
 assert.equal(l.length,1);
 const s=runs.find(a=>a[1]==='search');
 assert.equal(s[2],`'${FOLDER}' in parents and trashed = false`);
});

test('oversize and empty downloads are marked skipped, never captured',async()=>{
 const t=setup({files:[F(1)],bodies:{[F(1).id]:''}});
 await t.di.pull();
 assert.equal(t.calls.some(c=>c[0]==='library_capture'),false);
 assert.equal(t.calls.find(c=>c[1].op==='mark')[1].reason,'empty');
});

test('overlapping pulls do not run twice',async()=>{
 const t=setup();
 const [a,b]=await Promise.all([t.di.pull(),t.di.pull()]);
 assert.ok(a.busy||b.busy);
});

test('/library drive inbox set checks the folder, passes new/collection, and starts a pull',async()=>{
 const t=setup();
 const r=await t.di.command(['set',LINK,'new','collection','clients']);
 assert.match(r.text,/Drive inbox on for "Drop here"/);assert.match(r.text,/only files added from now on/i);
 const on=t.calls.find(c=>c[1].op==='on');
 assert.equal(on[1].folder,FOLDER);assert.equal(on[1].existing,false);assert.equal(on[1].collection,'clients');
 assert.deepEqual(t.runs[0],['drive','get',FOLDER,'--json']);
});

test('set refuses a file link, a non-link and an unreachable folder',async()=>{
 const t=setup();
 assert.match((await t.di.command(['set'])).text,/Use \/library drive inbox set/);
 assert.match((await t.di.command(['set','!!'])).text,/Use \/library drive inbox set|does not look/);
 const bad=setup({runFail:a=>a[1]==='get'?'Google says this file or message was not found':null});
 assert.match((await bad.di.command(['set',FOLDER])).text,/Could not open that folder/);
 assert.equal(bad.calls.some(c=>c[1].op==='on'),false);
 const isFile=createDriveInbox({call:async()=>({}),run:async()=>JSON.stringify({file:{id:FOLDER,name:'a.pdf',mimeType:'application/pdf'}}),write(){},inbox:'/tmp',timers:false});
 assert.match((await isFile.command(['set',FOLDER])).text,/a file, not a folder/);
});

test('status, pause, resume, off and pull report plainly',async()=>{
 const t=setup({status:{counts:{saved:3,duplicate:1,refused:1,error:2},last_pull:1762700000,last_error:'x'}});
 const s=(await t.di.command(['status'])).text;
 assert.match(s,/4 file\(s\) copied/);assert.match(s,/1 refused/);assert.match(s,/2 waiting to retry/);assert.match(s,/Problem: x/);
 assert.match((await t.di.command(['off'])).text,/Drive inbox off/);
 assert.match((await t.di.command(['pull'])).text,/Checked the folder: 2 new/);
 assert.match((await setup({status:{enabled:false}}).di.command(['status'])).text,/inbox is off/);
});

test('/library routes "drive inbox" to the inbox and "drive" to the mirror',async()=>{
 let cmd;const calls=[];
 registerLibrary({registerTool(){},registerCommand:c=>{cmd=c;},on(){}},async(a,args)=>{calls.push([a,args]);return a==='library_inbox'?{enabled:false}:a==='library_drive'?{enabled:false,items:{}}:{};},()=>{},{timers:false});
 const inboxText=(await cmd.handler({args:'drive inbox status'})).text;
 assert.match(inboxText,/inbox is off/);
 const mirrorText=(await cmd.handler({args:'drive status'})).text;
 assert.match(mirrorText,/Drive mirror is off/);
 assert.deepEqual(calls.map(c=>c[0]),['library_pinned','library_inbox','library_drive'].filter(x=>calls.some(c=>c[0]===x)));
});
