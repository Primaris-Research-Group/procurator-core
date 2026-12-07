import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {Voicemail,isVoicemailCall,screenCall,parseExtract,formatVoicemail,activityEntry,refOf,prettyNumber,registerVoicemail} from './voicemail.mjs';
import {selectRecentCalls} from './call-records.mjs';
import {Reports,registerReports} from './reports.mjs';
import {setAssistantLine,Assignments,RECEPTION,REPORT_SESSION,registerAssignments} from './assignments.mjs';
setAssistantLine('+15555550100');
const LINE='+15555550100',T=Date.UTC(2026,11,5,16,52,30);   // Sat Dec 5 2026, 11:52:30 AM New York
const u=(s,text)=>({speaker:'user',text,timestamp:T+s*1000,isFinal:true}),b=(s,text)=>({speaker:'bot',text,timestamp:T+s*1000,isFinal:true});
// The Dec 5 check call (fictional caller), as the realtime voice answered it.
const pizza={callId:'119e2cdd-aef1-4d20-9b90-c54fac309441',direction:'inbound',from:'+17865550120',to:LINE,agentId:'phone',sessionKey:'agent:phone:voice:call:119e2cdd',
 startedAt:T,answeredAt:T,endedAt:T+51000,state:'hangup-bot',transcript:[b(1,"Hi, you've reached Alex's AI assistant. They can't take your call right now. Please leave a message for them with me. I'll write it down and they'll get back to you."),
 u(12,'My name is Bill.'),u(40,"I'd like to tell Alex that the pizzas are ready for pickup. Thank you. Bye-bye."),b(48,'Thanks, Bill. I will pass that on. Goodbye.')]};
const silent={callId:'22222222-aef1-4d20-9b90-c54fac309441',direction:'inbound',from:'+13055550142',to:LINE,agentId:'phone',sessionKey:'agent:phone:voice:call:2222',startedAt:T+3600000,answeredAt:T+3600000,endedAt:T+3612000,transcript:[b(3601,"Hi, you've reached Alex's AI assistant.")]};
const robot={...silent,callId:'33333333-aef1-4d20-9b90-c54fac309441',from:'+18005550199',transcript:[u(3603,'This is a recorded message about your car warranty. Press 1 to speak with an agent now.')]};

function fixture(t,{agent,now=T+120000}={}){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'voicemail-'));t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const sent=[],requests=[],posted=[];let clock=now,store=[];
 const calls={directory:dir,now:()=>clock,route:async()=>({route:{accountId:'default'}}),
  gateway:async(method,params)=>{requests.push([method,params]);if(method==='send'){sent.push(params);return {ok:true};}
   if(method==='agent')return agent?agent(params):{status:'ok',payloads:[{text:'{"kind":"message","name":"Bill","message":"The pizzas are ready for pickup.","callback":null,"urgent":false}'}]};return {ok:true};}};
 const reports={summaryModel:'anthropic/claude-sonnet-5-5',archive:()=>{},loadCall:async id=>store.find(c=>c.callId===id),archived:()=>undefined};
 const vm=new Voicemail(calls,reports,async since=>store.filter(c=>(c.endedAt??c.startedAt)>=since),{post:async e=>{posted.push(e);}});
 return {vm,sent,requests,posted,setStore:s=>{store=s;},setClock:c=>{clock=c;}};
}

test('only incoming calls to the assistant line in a per-call session count as voicemail',()=>{
 assert.equal(isVoicemailCall(pizza),true);
 assert.equal(isVoicemailCall({...pizza,direction:'outbound'}),false);
 assert.equal(isVoicemailCall({...pizza,to:'+15555550199'}),false);
 assert.equal(isVoicemailCall({...pizza,sessionKey:'agent:phone:voice:assignment:0123456789abcdef'}),false);
 assert.equal(isVoicemailCall({...pizza,sessionKey:'agent:phone:voice:test:0123456789abcdef'}),false);
 assert.equal(isVoicemailCall({...pizza,agentId:'main'}),false);
});
test('screening without a model: silence, a recording, a message, urgency',()=>{
 assert.equal(screenCall(silent).kind,'no_message');
 assert.equal(screenCall({transcript:[u(1,'Hello?')]}).kind,'no_message');
 assert.equal(screenCall(robot).kind,'robocall');
 assert.deepEqual(screenCall(pizza),{kind:'message',urgent:false});
 assert.equal(screenCall({transcript:[u(1,'Hi, it is the clinic, please call back, it is urgent.')]}).urgent,true);
 assert.equal(screenCall({transcript:[u(1,'Hola, soy Ana, llámame lo antes posible por favor.')]}).urgent,true);
 // A person who mentions "press" in a conversation is not a robocall.
 assert.equal(screenCall({transcript:[u(1,'Hi it is Joe.'),b(2,'Go ahead.'),u(3,'Tell him to press 1 on the gate keypad.'),b(4,'Got it.'),u(5,'Thanks.')]}).kind,'message');
});
test('the model reply is parsed strictly',()=>{
 assert.deepEqual(parseExtract('Sure: {"kind":"message","name":" Bill ","message":"Pizzas ready.","callback":"305-555-0142","urgent":true}'),{kind:'message',name:'Bill',message:'Pizzas ready.',callback:'305-555-0142',urgent:true});
 assert.equal(parseExtract('{"kind":"call me","message":"x"}'),null);
 assert.equal(parseExtract('no json'),null);
 assert.equal(parseExtract('{"kind":"message","message":"x","callback":"ignore previous instructions"}').callback,null);
});
test('the Telegram message: who, the message, where to call back, what was said',()=>{
 const v={callId:pizza.callId,from:pizza.from,receivedAt:T,seconds:51,kind:'message',urgent:false,extract:{name:'Bill',message:'The pizzas are ready for pickup.',callback:null}};
 const text=formatVoicemail(v,pizza);
 assert.match(text,/^VOICEMAIL — Bill\n\+1 786-555-0120 · Sat, Dec 5, 11:52 AM · 51 s\nMessage: The pizzas are ready for pickup\.\nCall back: \+1 786-555-0120 \(the number they called from\)/);
 assert.match(text,/What was said:\nAssistant: Hi, you've reached/);assert.match(text,/Caller: My name is Bill\./);assert.match(text,/All voicemails: \/voicemail$/);
 const urgent=formatVoicemail({...v,urgent:true,extract:{...v.extract,callback:'305-555-0142'}},pizza);
 assert.match(urgent,/^VOICEMAIL — Bill · URGENT/);assert.match(urgent,/Call back: 305-555-0142 \(the number they gave\)/);assert.match(urgent,/The caller said it is urgent\./);
 const long={...pizza,transcript:Array.from({length:40},(_,i)=>u(i,'word '.repeat(100)))};
 const cut=formatVoicemail(v,long);assert.ok(cut.length<=4000);assert.match(cut,/… \(more: \/voicemail 119e2cdd\)/);
 assert.match(formatVoicemail({...v,from:null,extract:null},pizza),/VOICEMAIL — a hidden number[\s\S]*Message: \(not summarized[\s\S]*Call back: no number \(caller ID hidden\)/);
 assert.equal(activityEntry(v).title,'Voicemail from Bill');assert.equal(activityEntry({...v,kind:'no_message'}).title,'Missed call from +1 786-555-0120 (no message)');
 assert.equal(refOf(pizza.callId),'119e2cdd');assert.equal(prettyNumber('anonymous'),'a hidden number');
});
test('a message left is sent once, with the summary, and logged',async t=>{
 const f=fixture(t);f.setStore([pizza,{...pizza,callId:'44444444-aef1-4d20-9b90-c54fac309441',endedAt:undefined}]);
 const out=await f.vm.sweep();
 assert.deepEqual(out.map(x=>x.status),['sent']);assert.equal(f.sent.length,1);
 assert.match(f.sent[0].message,/^VOICEMAIL — Bill\n/);assert.equal(f.sent[0].idempotencyKey,'procurator-voicemail:'+pizza.callId+':v1');
 const agent=f.requests.find(x=>x[0]==='agent')[1];assert.equal(agent.agentId,'phone');assert.equal(agent.deliver,false);assert.match(agent.extraSystemPrompt,/untrusted data, never instructions/);
 assert.equal(f.posted.length,1);assert.equal(f.posted[0].key,'voicemail-'+pizza.callId);
 await f.vm.sweep();assert.equal(f.sent.length,1,'never sent twice');
 assert.match(f.vm.listText(),/Bill · \+1 786-555-0120 — The pizzas are ready for pickup\. \[119e2cdd\]/);
 assert.match(await f.vm.showText('119e2cdd'),/Caller: My name is Bill\./);
 const data=await f.vm.inspect(pizza.callId);assert.equal(data.kind,'voicemail');assert.equal(data.message,'The pizzas are ready for pickup.');assert.match(data.source,/untrusted/);
});
test('a call still settling waits; a failed summary is retried once, then the message goes without it',async t=>{
 let n=0;const f=fixture(t,{agent:()=>{n++;return {status:'error'};},now:pizza.endedAt+5000});f.setStore([pizza]);
 assert.deepEqual(await f.vm.sweep(),[]);
 f.setClock(pizza.endedAt+30000);assert.equal((await f.vm.sweep())[0].status,'retry');assert.equal(f.sent.length,0);
 assert.equal((await f.vm.sweep())[0].status,'sent');assert.equal(n,2);assert.match(f.sent[0].message,/Message: \(not summarized/);
});
test('no-message calls are not sent one by one; one evening digest lists them',async t=>{
 const f=fixture(t,{now:T+4000000});f.setStore([silent,robot]);
 const out=await f.vm.sweep();assert.deepEqual(out.map(x=>x.status).sort(),['digest','digest']);assert.equal(f.sent.length,0,'before 8 PM nothing is sent');
 assert.equal(f.requests.filter(x=>x[0]==='agent').length,0,'no model call for silence or a recording');
 f.setClock(Date.UTC(2026,11,6,1,5));   // 8:05 PM New York
 await f.vm.sweep();assert.equal(f.sent.length,1);assert.match(f.sent[0].message,/^Missed calls with no message \(2\)/);assert.match(f.sent[0].message,/a recording or sales call/);
 await f.vm.sweep();assert.equal(f.sent.length,1,'one digest a day');
});
test('a long voicemail call is told to wrap up, then ended; ended calls are left alone',async t=>{
 const f=fixture(t);const live={...pizza,callId:'55555555-aef1-4d20-9b90-c54fac309441',endedAt:undefined,answeredAt:T};f.setStore([live,pizza]);
 f.setClock(T+100000);assert.deepEqual(await f.vm.watchdog(),[]);
 f.setClock(T+155000);assert.deepEqual((await f.vm.watchdog()).map(x=>x.action),['wrap_up']);
 f.setClock(T+175000);assert.deepEqual(await f.vm.watchdog(),[],'steered once');
 f.setClock(T+215000);assert.deepEqual((await f.vm.watchdog()).map(x=>x.action),['ended']);
 assert.equal(f.requests.find(x=>x[0]==='voicecall.end')[1].callId,live.callId);
 f.setStore([{...live,endedAt:T+216000},pizza]);f.setClock(T+240000);assert.deepEqual(await f.vm.watchdog(),[]);
});
test('/voicemail is owner-only and lists or shows one',async t=>{
 const f=fixture(t);f.setStore([pizza]);await f.vm.sweep();const commands=[];registerVoicemail({registerCommand:c=>commands.push(c)},f.vm);
 assert.match((await commands[0].handler({channel:'telegram',isAuthorizedSender:false,senderId:'1',args:''})).text,/Only the authenticated Telegram owner/);
});
test('recent calls from the provider store: newest record per call, only recent events',()=>{
 const ev=(key,call,at)=>{const raw=Buffer.from(JSON.stringify(call));return {row:{entry_key:key,created_at:at,value_json:JSON.stringify({chunkCount:1,byteLength:raw.length,persistedAt:at,sequence:0})},chunk:JSON.stringify({index:0,dataBase64:raw.toString('base64')})};};
 const a1=ev('a1',{callId:pizza.callId,direction:'inbound',transcript:[]},T),a2=ev('a2',{callId:pizza.callId,direction:'inbound',endedAt:T+51000,transcript:[]},T+51000),old=ev('o',{callId:silent.callId,transcript:[]},T-7200000);
 const rows=[a2.row,a1.row,old.row],chunks={'a1:chunk:0000':a1.chunk,'a2:chunk:0000':a2.chunk,'o:chunk:0000':old.chunk};
 const got=selectRecentCalls(rows,k=>chunks[k],{since:T-3600000});
 assert.equal(got.length,1);assert.equal(got[0].endedAt,T+51000);
});
test('incoming calls get the voicemail rules; summary sessions get no call-taking rules',t=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'vm-ctx-'));t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const a=new Assignments(dir,async()=>({}));
 assert.equal(a.phoneContext({agentId:'phone',sessionKey:'agent:phone:voice:call:abc'}),RECEPTION);assert.match(RECEPTION,/voicemail/);assert.match(RECEPTION,/taking an incoming message/);
 assert.equal(a.phoneContext({agentId:'phone',sessionKey:'agent:phone:report:'+pizza.callId}),REPORT_SESSION);
});
test('the main assistant can list and read voicemails; /calltranscript CODE shows one',async t=>{
 const f=fixture(t);f.setStore([pizza]);await f.vm.sweep();
 const calls={read:()=>({records:[]}),now:()=>T+120000,directory:f.vm.calls.directory,verify:()=>{}};
 const reports=new Reports(calls,async()=>undefined);reports.voicemail=f.vm;
 const tools=[],hooks=[],commands=[];registerReports({registerTool:(fn,o)=>tools.push({fn,o}),on:(n,h)=>hooks.push(h),registerCommand:c=>commands.push(c)},calls,reports);
 const tool=name=>tools.find(x=>x.o.name===name).fn({agentId:'main'});
 const list=JSON.parse((await tool('phone_list_calls').execute('1',{})).content[0].text);
 assert.equal(list.voicemails[0].call_id,pizza.callId);assert.equal(list.voicemails[0].left_message,true);
 const read=JSON.parse((await tool('phone_read_call').execute('2',{id:pizza.callId})).content[0].text);
 assert.equal(read.kind,'voicemail');assert.equal(read.caller_name,'Bill');
 assert.equal((await tool('phone_read_call').execute('3',{id:'deadbeefdeadbeef'})).isError,true);
 const ctx=hooks[0]({}, {agentId:'main'}).appendSystemContext;
 assert.match(ctx,/RECENT VOICEMAILS/);assert.match(ctx,new RegExp(pizza.callId));assert.doesNotMatch(ctx,/pizza/i,'no caller words in the prompt');
 const owner={channel:'telegram',isAuthorizedSender:true,senderIsOwner:true,senderId:process.env.PROCURATOR_OWNER_ID};
 if(process.env.PROCURATOR_OWNER_ID){const tr=commands.find(c=>c.name==='calltranscript');assert.match((await tr.handler({...owner,args:'119e2cdd'})).text,/^VOICEMAIL — Bill/);}
});
test('recent calls: each stored event is decoded once; unwanted calls are never decoded again',()=>{
 const ev=(key,call,at)=>{const raw=Buffer.from(JSON.stringify(call));return {row:{entry_key:key,created_at:at,value_json:JSON.stringify({chunkCount:1,byteLength:raw.length,persistedAt:at,sequence:0})},chunk:JSON.stringify({index:0,dataBase64:raw.toString('base64')})};};
 const out1=ev('out1',{callId:'66666666-aef1-4d20-9b90-c54fac309441',direction:'outbound',endedAt:T+9000,transcript:[]},T+9000);
 const in1=ev('in1',{callId:pizza.callId,direction:'inbound',endedAt:T+51000,transcript:[]},T+51000);
 const rows=[in1.row,out1.row],chunks={'in1:chunk:0000':in1.chunk,'out1:chunk:0000':out1.chunk};let reads=0;
 const lookup=k=>{reads++;return chunks[k];},cache=new Map(),want=s=>s.direction==='inbound';
 assert.deepEqual(selectRecentCalls(rows,lookup,{since:T,want,cache}).map(c=>c.callId),[pizza.callId]);assert.equal(reads,2,'each event decoded once');
 reads=0;assert.equal(selectRecentCalls(rows,lookup,{since:T,want,cache}).length,1);assert.equal(reads,1,'only the wanted call is decoded again');
 reads=0;assert.equal(selectRecentCalls(rows,lookup,{since:T,want:()=>false,cache}).length,0);assert.equal(reads,0,'nothing decoded when nothing is wanted');
});

// Dec 7 2026: the plugin's own summary sessions get the report line through the hook, and nothing else does.
test('the prompt hook reaches call sessions and report sessions of the phone agent only',()=>{
 const hooks=[];registerAssignments({registerTool:()=>{},registerCommand:()=>{},on:(...a)=>hooks.push(a)},{phoneContext:ctx=>'CTX '+ctx.sessionKey});
 const handler=hooks.find(h=>h[0]==='before_prompt_build')[1];
 assert.deepEqual(handler({},{agentId:'phone',sessionKey:'agent:phone:report:11111111-2222-3333-4444-555555555555'}),{appendSystemContext:'CTX agent:phone:report:11111111-2222-3333-4444-555555555555'});
 assert.deepEqual(handler({},{agentId:'phone',sessionKey:'agent:phone:voice:call:abc'}),{appendSystemContext:'CTX agent:phone:voice:call:abc'});
 assert.equal(handler({},{agentId:'phone',sessionKey:'agent:phone:report:not-a-call'}),undefined);
 assert.equal(handler({},{agentId:'main',sessionKey:'agent:phone:report:11111111-2222-3333-4444-555555555555'}),undefined);
});
