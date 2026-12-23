// 0.59.1: orders by phone (owner-line.mjs) and calls in two languages. No network: Twilio's answer, the gateway and the assistant are stand-ins.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {OwnerLine,registerOwnerLine,twilioCall,speakable,parseAt,ownerInstructions,greetingFor,LANGUAGES,BOTH,CALL_BACK,MAIN_RULES,LINE,OWNER_CALL_SECONDS} from './owner-line.mjs';
import {setAssistantLine,validatePlan,briefContext,callInstructions,SAYS_AI,SPANISH_RULE,OWNER,OWNER_SESSION} from './assignments.mjs';
import {Voicemail} from './voicemail.mjs';
import {classifyCall,lineKind} from './callflow.mjs';
import {setLanguage} from './i18n.mjs';

const CELL='+16145550123',LINE_NO='+16145550101',SID='CA'+'c'.repeat(32),CID='11111111-2222-4333-8444-555555555555',CID2='11111111-2222-4333-8444-666666666666';
setAssistantLine(LINE_NO);
const noPause=()=>Promise.resolve();
function make({settings={},attest='TN-Validation-Passed-A',lookup,answer='You have two meetings today.',slow,now=Date.parse('2026-12-22T18:00:00Z'),patched=()=>true,waitMs=50,status,message=async()=>false}={}){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'owner-line-')),log=[];
 fs.writeFileSync(path.join(dir,'settings.json'),JSON.stringify({testNumber:CELL,maxDurationSeconds:60,voiceMode:'openai-realtime',...settings}));
 const clock={t:now};
 const calls={directory:dir,now:()=>clock.t,route:async()=>({route:{accountId:'default'}}),
  gateway:async(m,p)=>{log.push([m,p]);if(m==='voicecall.start')return {callId:CID2,initiated:true};if(m==='voicecall.status')return status?status(p):{found:true,call:{callId:p.callId,endedAt:clock.t}};return {};}};
 const line=new OwnerLine(calls,{slow:slow??(async(m,p)=>{log.push(['slow',m,p]);return {status:'ok',result:{payloads:[{text:answer}]}};}),
  lookup:lookup??(async sid=>({sid,from:CELL,to:LINE_NO,direction:'inbound',stir_verstat:attest})),timezone:()=>'America/New_York',waitMs,pause:noPause,patched,message});
 calls.ownerLine=line;
 return {line,log,dir,clock,calls,told:()=>log.filter(x=>x[0]==='send').map(x=>x[1].message),placed:()=>log.filter(x=>x[0]==='voicecall.start').map(x=>x[1])};
}
const inbound=(o={})=>({callId:CID,providerCallId:SID,direction:'inbound',from:CELL,to:LINE_NO,agentId:'phone',sessionKey:'agent:phone:voice:call:'+CID,...o});
const BASE={greeting:"Hi, you've reached Alex's AI assistant.",instructions:'ORDINARY RULES'};
test.afterEach(()=>setLanguage(null));

test('the owner\'s confirmed call gets its own greeting and instructions, and its orders reach the main assistant and Telegram',async()=>{
 const h=make();const p=await h.line.prepare(inbound(),BASE);
 assert.match(p.greeting,/it's PROCURATOR\. What do you need\?$/);
 assert.ok(!p.instructions.includes('ORDINARY RULES'),'the ordinary rules forbid tasks from callers: they are replaced');
 const r=await h.line.handler(CID)({question:'What is on my calendar today?'},CID,{});
 assert.equal(r.status,'done');assert.equal(r.answer,'You have two meetings today.');
 const run=h.log.find(x=>x[0]==='slow');
 assert.equal(run[1],'agent');assert.equal(run[2].agentId,'main');assert.equal(run[2].sessionKey,OWNER_SESSION);
 assert.equal(run[2].message,'[PHONE ORDER]\nWhat is on my calendar today?');assert.equal(run[2].deliver,true);assert.equal(run[2].to,OWNER);assert.equal(run[2].replyChannel,'telegram');
 assert.deepEqual(h.told(),['📞 By phone: “What is on my calendar today?”'],'the gateway delivers the answer itself');
 assert.ok(h.log.filter(x=>x[0]==='send').every(x=>x[1].to===OWNER));
 const saved=h.line.read().calls[0];assert.equal(saved.check,'TN-Validation-Passed-A');assert.equal(saved.orders[0].status,'done');
});
test('nobody else gets the owner\'s line: another number, another line, a call without a handler',async()=>{
 const h=make();
 for(const c of [inbound({from:'+16145550177'}),inbound({to:'+16145550999'}),inbound({from:'anonymous'}),inbound({direction:'outbound',to:CELL,from:LINE_NO,sessionKey:'agent:phone:voice:assignment:0123456789abcdef'})]){
  const p=await h.line.prepare(c,BASE);
  assert.ok(p.instructions.startsWith('ORDINARY RULES\n'+LANGUAGES));assert.equal(h.line.handler(c.callId),undefined);
 }
 assert.equal(h.placed().length,0);
});
for(const [what,o] of [['level B',{attest:'TN-Validation-Passed-B'}],['no answer on who calls',{attest:null}],['a diverted call',{attest:'TN-Validation-Passed-A-Diverted'}],['failed',{attest:'TN-Validation-Failed-A'}],
  ['Twilio unreachable',{lookup:async()=>{throw new Error('timeout');}}],['a record of another call',{lookup:async()=>({sid:'CA'+'d'.repeat(32),from:CELL,to:LINE_NO,direction:'inbound',stir_verstat:'TN-Validation-Passed-A'})}],
  ['a record with another caller',{lookup:async sid=>({sid,from:'+16145550177',to:LINE_NO,direction:'inbound',stir_verstat:'TN-Validation-Passed-A'})}]])
 test('the owner\'s number, not confirmed ('+what+'): no orders, one call back to the saved cell',async()=>{
  const h=make(o);const p=await h.line.prepare(inbound(),BASE);
  assert.equal(p.greeting,CALL_BACK.en);assert.match(p.instructions,/end the call at once/);assert.equal(h.line.handler(CID),undefined,'no orders on this call');
  await new Promise(r=>setTimeout(r,30));
  assert.equal(h.placed().length,1);assert.equal(h.placed()[0].to,CELL);assert.match(h.placed()[0].sessionKey,/^agent:phone:voice:owner:[a-f0-9]{16}$/);
  assert.equal(h.log.filter(x=>x[0]==='slow').length,0);
 });
test('notes go through the broker, and through the gateway only when it does not answer',async()=>{
 const seen=[];const h=make({message:async t=>{seen.push(t);return true;}});await h.line.prepare(inbound(),BASE);await h.line.handler(CID)({question:'Hi'});
 assert.deepEqual(seen,['📞 By phone: “Hi”']);assert.deepEqual(h.told(),[]);
});
test('a call right after another one is not taken for the same call',async()=>{
 const h=make();await h.line.callOwner({origin:'asked'});assert.equal(h.line.open().length,1);   // it has ended, and the 20-second look has not run yet
 assert.equal((await h.line.callOwner({origin:'callback'})).status,'ringing');
});
test('call-backs are limited, and past the limit it is an ordinary call',async()=>{
 const h=make({attest:null});let last;
 for(let i=0;i<4;i++){last=await h.line.prepare(inbound({callId:CID.slice(0,-1)+i}),BASE);await new Promise(r=>setTimeout(r,20));h.line.edit(h.line.read().calls.at(-1).id,{status:'ended'});}
 assert.equal(h.placed().length,3);assert.ok(last.instructions.startsWith('ORDINARY RULES'));
});
test('turned off on the Phone page: the owner\'s own call is ordinary, and nothing calls the owner',async()=>{
 const h=make({settings:{ownerOrders:false}});
 assert.ok((await h.line.prepare(inbound(),BASE)).instructions.startsWith('ORDINARY RULES'));
 await assert.rejects(h.line.callOwner({reason:'x'}),/turned off/);assert.equal(h.placed().length,0);
});
test('PROCURATOR calls the owner: only the saved cell, and only the call it placed becomes the owner\'s line',async()=>{
 const h=make();const r=await h.line.callOwner({origin:'assistant',reason:'The clinic wrote back.',details:'Tuesday at 3 PM is free.'});
 assert.equal(r.status,'ringing');const p=h.placed()[0];
 assert.equal(p.to,CELL);assert.equal(p.brief.maxDurationSeconds,OWNER_CALL_SECONDS);assert.ok(!('requesterSessionKey' in p),'no English report from the gateway about it');
 assert.ok(!JSON.stringify(p).includes('clinic'),'the reason is not in the provider\'s record');
 const wrong=await h.line.prepare({callId:CID2,direction:'outbound',to:'+16145550177',from:LINE_NO,sessionKey:p.sessionKey},BASE);
 assert.match(wrong.instructions,/wrong call/);assert.equal(h.line.handler(CID2),undefined);
 const own=await h.line.prepare({callId:CID2,direction:'outbound',to:CELL,from:LINE_NO,sessionKey:p.sessionKey},BASE);
 assert.match(own.greeting,/Do you have a moment\?/);assert.match(own.instructions,/The clinic wrote back\./);assert.match(own.instructions,/Tuesday at 3 PM/);assert.equal(typeof h.line.handler(CID2),'function');
 assert.equal((await h.line.prepare({callId:CID2,direction:'outbound',to:CELL,from:LINE_NO,sessionKey:p.sessionKey},BASE)).greeting,undefined,'no second greeting when the sound reconnects');
 h.calls.gateway=async m=>m==='voicecall.status'?{found:true,call:{callId:CID2}}:{};
 await assert.rejects(h.line.callOwner({reason:'again'}),/already a call/);
});
test('it does not call at night by itself, unless urgent; /callme works at any hour; daily limits',async()=>{
 const night=Date.parse('2026-12-23T04:00:00Z');               // 11 PM in New York
 await assert.rejects(make({now:night}).line.callOwner({reason:'x'}),/9 PM and 7 AM/);
 assert.equal((await make({now:night}).line.callOwner({reason:'x',urgent:true})).status,'ringing');
 assert.equal((await make({now:night}).line.callOwner({origin:'asked'})).status,'ringing');
 const h=make();for(let i=0;i<8;i++){await h.line.callOwner({reason:'n'+i});h.line.edit(h.line.read().calls.at(-1).id,{status:'ended'});}
 await assert.rejects(h.line.callOwner({reason:'ninth'}),/8 times/);
});
test('"call me at five": planned in the owner\'s time, kept in the file, called once, and written down when it could not be done',async()=>{
 const h=make();                                                     // 1 PM in New York, December 22
 assert.throws(()=>h.line.plan({at:'2026-12-22 09:00',reason:'x'}),/already passed/);assert.throws(()=>h.line.plan({at:'tomorrow',reason:'x'}),/give the time/);assert.throws(()=>h.line.plan({at:'2026-02-30 10:00',reason:'x'}),/not a time/);
 const p=h.line.plan({at:'2026-12-22 17:00',reason:'Call the bank.'});assert.match(p.at,/Dec 22, 2026, 5:00/);
 assert.equal(h.line.plan({at:'2026-12-22 17:00',reason:'Call the bank.'}).id,p.id,'the same request twice is one call');
 await h.line.due();assert.equal(h.placed().length,0);
 h.clock.t=Date.parse('2026-12-22T22:00:10Z');                       // 5 PM
 await h.line.due();await h.line.due();assert.equal(h.placed().length,1);assert.equal(h.placed()[0].to,CELL);assert.equal(h.line.read().calls.at(-1).reason,'Call the bank.');assert.deepEqual(h.line.planned(),[]);
 const night=make();night.line.plan({at:'2026-12-22 23:30',reason:'n'});night.clock.t=Date.parse('2026-12-23T04:30:05Z');await night.line.due();assert.equal(night.placed().length,1,'a time they asked for is not refused at night');
 const down=make();down.line.plan({at:'2026-12-22 17:00',reason:'The bank.'});down.clock.t=Date.parse('2026-12-22T23:00:00Z');await down.line.due();
 assert.equal(down.placed().length,0);assert.match(down.told()[0],/could not call you at the time you asked for\. It was about this: The bank\./);
 const c=make(),q=c.line.plan({at:'2026-12-23 08:00',reason:'z'});c.line.unplan(q.id);c.clock.t=Date.parse('2026-12-23T13:00:10Z');await c.line.due();assert.equal(c.placed().length,0);
 const busy=make({status:()=>({found:true,call:{callId:CID2}})});await busy.line.callOwner({origin:'asked'});busy.line.plan({at:'2026-12-22 13:01',reason:'b'});busy.clock.t+=70000;await busy.line.due();
 assert.equal(busy.placed().length,1,'not while they are already talking');assert.equal(busy.line.planned().length,1);
});
test('times in the owner\'s zone, summer and winter',()=>{
 assert.equal(parseAt('2026-12-22 17:00','America/New_York'),Date.parse('2026-12-22T22:00:00Z'));assert.equal(parseAt('2026-07-01 17:00','America/New_York'),Date.parse('2026-07-01T21:00:00Z'));
 assert.equal(parseAt('2026-12-22 17:00','America/Guayaquil'),Date.parse('2026-12-22T22:00:00Z'));assert.equal(parseAt('2027-03-14 12:00','America/New_York'),Date.parse('2027-03-14T16:00:00Z'));
 assert.equal(parseAt('2026-12-22T17:00-05:00'),Date.parse('2026-12-22T22:00:00Z'));
});
test('without the change in the phone engine nothing is placed, and it says what to run',async()=>{
 const h=make({patched:()=>false});await assert.rejects(h.line.callOwner({reason:'x'}),/patch-openclaw-endcall\.sh/);assert.equal(h.placed().length,0);
});
test('long work: the voice is told it is still working, the same words are not a second order, and the result is told on the call',async()=>{
 let finish;const runs=[];const h=make({waitMs:20,slow:(m,p)=>{runs.push(p);return new Promise(r=>{finish=()=>r({status:'ok',result:{payloads:[{text:'The table is booked for eight.'}]}});});}});
 await h.line.prepare(inbound(),BASE);const say=h.line.handler(CID);
 assert.equal((await say({question:'Book a table at eight.'})).status,'working');
 assert.equal((await say({question:'book a table at eight'})).status,'working');assert.equal(runs.length,1);
 finish();await new Promise(r=>setTimeout(r,20));
 const steer=h.log.filter(x=>x[0]==='voicecall.steer').map(x=>x[1]);assert.equal(steer.length,1);assert.equal(steer[0].mode,'guidance');
 assert.match(steer[0].message,/is finished.*The table is booked for eight\./s);assert.ok(steer[0].message.length<=500);
});
test('"cancel that" stops only the order given on this call; a sentence that starts with stop is an order',async()=>{
 const h=make({waitMs:20,slow:()=>new Promise(()=>{})});await h.line.prepare(inbound(),BASE);const say=h.line.handler(CID);
 await say({question:'Find me a hotel in Quito'});
 for(const [q,want] of [['Stop the pizza delivery I scheduled','working'],['cancela eso no, cancela mi cita del jueves','working']])assert.equal((await say({question:q})).status,want);
 assert.equal(h.log.filter(x=>x[0]==='sessions.abort').length,0);
 assert.equal((await say({question:'Never mind.'})).status,'cancelled');
 const a=h.log.find(x=>x[0]==='sessions.abort')[1];assert.equal(a.key,OWNER_SESSION);assert.match(a.runId,/^procurator-phone-order:/);
});
test('a failed order is said and written, in the owner\'s language',async()=>{
 setLanguage('es');const h=make({slow:async()=>{throw new Error('x');}});await h.line.prepare(inbound(),BASE);
 assert.equal((await h.line.handler(CID)({question:'¿Qué tengo hoy?'})).status,'failed');
 assert.match(h.told()[0].replace(/[\ue000\ue001]/g,''),/^📞 Por teléfono: «¿Qué tengo hoy\?»$/);assert.match(h.told()[1],/no terminó/);
});
test('Spanish owner: greeting, language and call-back in Spanish; English and Spanish give the same rules',async()=>{
 setLanguage('es');const h=make();const p=await h.line.prepare(inbound(),BASE);
 assert.match(p.greeting,/le habla PROCURATOR\. ¿Qué necesita\?$/);assert.match(p.instructions,/start in Spanish/);
 const strip=t=>t.replace(/^LANGUAGE:.*$/m,'');assert.equal(strip(ownerInstructions({lang:'es'})),strip(ownerInstructions({lang:'en'})),'the same functions in both');
 const b=make({attest:null});assert.equal((await b.line.prepare(inbound(),BASE)).greeting,CALL_BACK.es);
 for(const o of ['owner_called','callback','asked','assistant'])for(const l of ['en','es'])assert.ok(greetingFor(o,l,'Ana').length>15);
});
test('the voicemail greeting offers the other language, unless turned off; an approved outgoing call has no greeting added',async()=>{
 const caller=inbound({from:'+16145550177'});
 assert.equal((await make().line.prepare(caller,BASE)).greeting,BASE.greeting+BOTH.en);
 assert.equal((await make({settings:{greetBoth:false}}).line.prepare(caller,BASE)).greeting,undefined);
 setLanguage('es');assert.equal((await make().line.prepare(caller,BASE)).greeting,BASE.greeting+BOTH.es);
 assert.equal((await make().line.prepare(inbound({direction:'outbound'}),BASE)).greeting,undefined);
});
test('the owner\'s call is not a voicemail: no message is taken from it and no time limit ends it',async()=>{
 const h=make();await h.line.prepare(inbound(),BASE);
 const mk=id=>({...inbound({callId:id,from:id===CID?CELL:'+16145550177'}),agentId:'phone',startedAt:h.clock.t-400000,answeredAt:h.clock.t-400000,transcript:[]});
 const vm=new Voicemail(h.calls,{},async()=>[mk(CID),mk(CID2)]);
 assert.deepEqual((await vm.recent(0)).map(c=>c.callId),[CID2]);
 await vm.watchdog();assert.deepEqual(h.log.filter(x=>x[0]==='voicecall.end').map(x=>x[1].callId),[CID2]);
});
test('a call the owner did not pick up is written in Telegram, with its reason; one they asked for is not',async()=>{
 const h=make();await h.line.callOwner({reason:'Your 5 PM reminder.'});await h.line.sweep();
 assert.match(h.told().join('\n'),/did not pick up\. It was about this: Your 5 PM reminder\./);assert.equal(h.line.read().calls[0].status,'ended');
 const q=make();await q.line.callOwner({origin:'asked'});await q.line.sweep();assert.deepEqual(q.told(),[]);
});
test('Twilio is asked about this exact call, and the token goes nowhere else',async()=>{
 const env={TWILIO_ACCOUNT_SID:'AC'+'a'.repeat(32),TWILIO_AUTH_TOKEN:'b'.repeat(32)},seen=[];
 await twilioCall(SID,{env,fetchImpl:async(u,o)=>{seen.push([u,o]);return {ok:true,json:async()=>({})};}});
 assert.equal(seen[0][0],`https://api.twilio.com/2010-04-01/Accounts/${env.TWILIO_ACCOUNT_SID}/Calls/${SID}.json`);assert.equal(seen[0][1].redirect,'error');
 for(const bad of ['CA1','../x',undefined])await assert.rejects(twilioCall(bad,{env,fetchImpl:async()=>assert.fail('asked')}));
 await assert.rejects(twilioCall(SID,{env,fetchImpl:async()=>({ok:false,status:404})}),/404/);
});
test('what is said aloud has no links, markup, commands or lists',()=>{
 const t=speakable('**Two** emails:\n- [Clinic](https://x.test/a?b=1): Tuesday\n- Bank https://bank.test/z\n/mailsend 12ab 34cd\n```code```');
 assert.ok(!/https?:|\*|\[|mailsend|```/.test(t),t);assert.match(t,/Clinic: Tuesday/);assert.ok(speakable('a. '.repeat(900)).length<=1203);
});
test('the plugin\'s tool and commands: only the main assistant, only the owner; the rules are there only while the line is on',async()=>{
 const h=make(),tools=[],cmds={},hooks=[];
 registerOwnerLine({registerTool:(f,o)=>tools.push([f,o]),registerCommand:c=>{cmds[c.name]=c;},on:(n,f)=>hooks.push(f)},h.line);
 assert.equal(globalThis[LINE],h.line);delete globalThis[LINE];
 assert.equal(tools[0][0]({agentId:'phone'}),undefined);const t=tools[0][0]({agentId:'main'});assert.equal(t.name,'phone_call_me');
 assert.ok(!JSON.stringify(t.parameters).includes('"to"'),'no number can be given');
 assert.match((await t.execute('1',{at:'2026-12-23 09:00',reason:'Later'})).content[0].text,/"planned".*9:00/);assert.match((await t.execute('1',{action:'list'})).content[0].text,/Later/);
 assert.match((await t.execute('1',{action:'cancel',id:1})).content[0].text,/cancelled/);assert.equal((await t.execute('1',{})).isError,true);
 assert.match((await t.execute('1',{reason:'Reminder'})).content[0].text,/ringing/);
 assert.match((await cmds.callme.handler({channel:'telegram',isAuthorizedSender:true,senderId:'999'})).text,/Only the authenticated/);
 h.line.edit(h.line.read().calls[0].id,{status:'ended'});
 assert.equal((await cmds.llamame.handler({channel:'telegram',isAuthorizedSender:true,senderId:OWNER})).text,'Calling your cell now.');assert.equal(h.line.read().calls.at(-1).language,'es');
 assert.equal(hooks[0]({}, {agentId:'phone'}),undefined);assert.equal(hooks[0]({}, {agentId:'main'}).appendSystemContext,MAIN_RULES);
 const off=make({settings:{ownerOrders:false}});const hk=[];registerOwnerLine({registerTool(){},registerCommand(){},on:(n,f)=>hk.push(f)},off.line);delete globalThis[LINE];assert.equal(hk[0]({}, {agentId:'main'}),undefined);
});

// ---- approved calls to other people, in Spanish
const plan=(o={})=>({request_id:'spanish-call-1',to:'+16145550177',task:'Preguntar si la receta está lista.',opening:'Buenos días, le habla un asistente de inteligencia artificial de parte de Ana.',success_criteria:'Saber si está lista.',...o});
test('a call in Spanish is accepted, reviewed and briefed in Spanish; English calls are as they were',()=>{
 const es=validatePlan(plan({language:'es'})).plan;assert.equal(es.language,'es');assert.match(es.voicemailMessage,/inteligencia artificial/);
 assert.ok(briefContext(es).includes(SPANISH_RULE));assert.ok(callInstructions(es).includes(SPANISH_RULE));assert.ok(briefContext(es).length<3900);
 const en=validatePlan(plan({opening:'Hello, this is an AI assistant for Ana.'})).plan;
 assert.ok(!('language' in en));assert.ok(!briefContext(en).includes('Spanish'));
 assert.throws(()=>validatePlan(plan({opening:'Buenos días, le llamo de parte de Ana.'})),/identify the assistant as AI/);assert.throws(()=>validatePlan(plan({language:'fr'})),/language/);
 for(const s of ['un asistente de IA','asistente de inteligencia artificial','an AI assistant'])assert.ok(SAYS_AI.test(s));assert.ok(!SAYS_AI.test('la señora Iai de la farmacia'));
});
const PAIRS={menu:['Press one for appointments','Para citas, oprima el uno','Marque 2 para facturación','Ingrese su número de extensión','Escuche atentamente las siguientes opciones'],
 hold:['Your call is important to us','Su llamada es muy importante para nosotros','Permanezca en la línea','Todos nuestros agentes están ocupados','Gracias por su paciencia'],
 screening:['Record your name and reason for calling','Diga su nombre y el motivo de su llamada'],
 voicemail:['Please leave a message after the tone','Deje su mensaje después del tono','Ha llegado al buzón de voz','Grabe su mensaje'],
 closed:['Our office is currently closed','Nuestras oficinas están cerradas','En este momento estamos cerrados','Nuestro horario de atención es de nueve a cinco'],
 other:['Good morning, this is Ana','Buenos días, farmacia Cruz Azul, le habla María','Sí, dígame','¿Bueno?','Claro, su receta ya está lista','Mi número es el dos treinta y uno']};
for(const [kind,lines] of Object.entries(PAIRS))test('the line is recognised in both languages: '+kind,()=>{for(const l of lines)assert.equal(lineKind(l),kind,l);});
test('a call in Spanish that goes through a menu and hold to a person is read the same way as in English',()=>{
 const run=l=>{let t=1000;return classifyCall({state:'completed',answeredAt:1000,endedAt:90000,transcript:l.map(([speaker,text])=>({speaker,text,timestamp:t+=5000,isFinal:true}))},{keypresses:[]});};
 const en=run([['user','Press one for the pharmacy.'],['user','Please hold, your call is important to us.'],['user','Pharmacy, this is Ana, how can I help?'],['bot','Hello'],['user','Yes, it is ready.']]);
 const es=run([['user','Para la farmacia, oprima el uno.'],['user','Permanezca en la línea, su llamada es importante.'],['user','Farmacia, le habla Ana, ¿en qué le puedo ayudar?'],['bot','Hola'],['user','Sí, ya está lista.']]);
 assert.deepEqual([es.reached,es.path],[en.reached,en.path]);assert.equal(es.reached,'person');
});
