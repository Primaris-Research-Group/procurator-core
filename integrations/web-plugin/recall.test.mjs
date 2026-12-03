import test from 'node:test';
import assert from 'node:assert/strict';
import {registerRecall,turnFrom,sessionKind,textOf,shortened,windowText} from './recall.mjs';
import {TurnBlocks} from './turnblocks.mjs';

function fakeApi(){const hooks={},tools=[],commands=[];return {hooks,tools,commands,on:(n,f,o)=>{(hooks[n]??=[]).push({f,o});},registerTool:t=>tools.push(t),registerCommand:c=>commands.push(c)};}
const owner=ctx=>{if(!ctx.owner)throw new Error('owner only');};

test('turns are taken from the final messages of their conversation only (0.20.0)',async()=>{
 assert.equal(sessionKind('agent:main:telegram:direct:100000001'),'chat');assert.equal(sessionKind('agent:main:mission-bg'),'mission');assert.equal(sessionKind('agent:main:webtask-ab'),'webtask');assert.equal(sessionKind('agent:main:cron:nightly'),'other');assert.equal(sessionKind('agent:main:subagent:x'),'other');
 assert.equal(textOf({content:[{type:'text',text:'a'},{type:'tool_use',name:'x'},{type:'text',text:'b'}]}),'a\nb');
 assert.deepEqual(turnFrom({messages:[{role:'user',content:'old'},{role:'assistant',content:'old reply'},{role:'user',content:'What is the W-4 date?'},
  {role:'assistant',content:[{type:'tool_use',name:'web_browser_open'}]},{role:'tool',content:'page'},{role:'assistant',content:[{type:'text',text:'Rev. December 2025.'}]}]}),{owner:'What is the W-4 date?',reply:'Rev. December 2025.'});
 const api=fakeApi(),calls=[];
 const call=async(a,args,p)=>{calls.push([a,args,p]);return a==='recall_context'?{text:'MEMORY (…)\n• Thu: W-4'}:{};};
 registerRecall(api,call,owner,{setTimer:()=>null,blocks:new TurnBlocks()});await new Promise(r=>setImmediate(r));
 api.hooks.agent_end[0].f({runId:'r1',messages:[{role:'user',content:'hi'},{role:'assistant',content:'hello'}]},{agentId:'main',sessionKey:'agent:main:telegram:direct:100000001'});
 api.hooks.agent_end[0].f({runId:'r2',messages:[{role:'user',content:'MISSION TICK'},{role:'assistant',content:'NO_REPLY'}]},{agentId:'main',sessionKey:'agent:main:mission-bg'});
 api.hooks.agent_end[0].f({runId:'r3',success:false,messages:[{role:'user',content:'x'}]},{agentId:'main',sessionKey:'agent:main:main'});
 await new Promise(r=>setImmediate(r));
 const turns=calls.filter(c=>c[0]==='recall_turn');assert.equal(turns.length,1);
 assert.deepEqual(turns[0],['recall_turn',{session_kind:'chat',owner_text:'hi',reply_text:'hello',run_id:'r1'},true]);
 const built=await api.hooks.before_prompt_build[0].f({}, {agentId:'main',sessionKey:'agent:main:main'});assert.match(built.appendContext,/not typed by the owner\.\)\nMEMORY/);assert.equal(built.appendSystemContext,undefined);
 assert.equal(await api.hooks.before_prompt_build[0].f({}, {agentId:'main',sessionKey:'agent:main:mission-bg'}),undefined);
 api.hooks.before_reset[0].f({reason:'daily'},{agentId:'main',sessionKey:'agent:main:main'});await new Promise(r=>setImmediate(r));
 assert.deepEqual(calls.find(c=>c[0]==='recall_digest'),['recall_digest',{reason:'reset:daily'},true]);
 assert.deepEqual(api.tools.map(t=>t.name),['memory_search','memory_read','memory_note']);
});

test('/memory is owner-only and maps to the owner socket',async()=>{
 const api=fakeApi(),calls=[];
 const call=async(a,args,p)=>{calls.push([a,args,p]);if(a==='recall_status')return {memory:'on',turns:4,waiting:2,digests:1,open_items:1,lessons:2,facts:0,last_digest:{span:'Thu Nov 5–Thu Nov 5',model:'claude-haiku-5-5',summary:'W-4 and CVS.'}};
  if(a==='recall_digest')return {digest:2,turns:2,model:'claude-haiku-5-5',notes_added:1,summary:'Flu shot.'};if(a==='memory_forget')return {forgotten:3,by_source:{chat:2,task:1}};return {text:''};};
 registerRecall(api,call,owner,{setTimer:()=>null});const cmd=api.commands[0];
 assert.equal((await cmd.handler({owner:false,args:''})).text,'owner only');
 assert.match((await cmd.handler({owner:true,args:''})).text,/Memory: on · 4 messages kept .* 1 open items · 2 lessons/);
 assert.match((await cmd.handler({owner:true,args:'now'})).text,/Summarized 2 messages/);
 assert.match((await cmd.handler({owner:true,args:'forget Acme Telecom invoice'})).text,/Forgotten: 3/);
 assert.deepEqual(calls.find(c=>c[0]==='memory_forget'),['memory_forget',{what:'Acme Telecom invoice'},true]);
 await cmd.handler({owner:true,args:'off'});assert.deepEqual(calls.find(c=>c[0]==='recall_set'),['recall_set',{on:false},true]);
});

test('0.50.0: /memory find takes filters; hits show their source, id and date; folders and pins go to the owner socket',async()=>{
 const {findArgs,hitLine,memoryRef}=await import('./recall.mjs');
 assert.deepEqual(findArgs('fee letter in:task matter:lease-dispute since:2026-11-01'),{query:'fee letter',source:'task',matter:'lease-dispute',after:'2026-11-01'});
 assert.deepEqual(findArgs('in:drive'),{source:'drive'});
 assert.equal(memoryRef({id:'m#12'}),'m#12');assert.equal(memoryRef({kind:'turn',id:4}),'t#4');
 assert.match(hitLine({id:'m#3',label:'task',when:'Nov 21, 2026',matter:'lease-dispute',title:'Draft reply',text:'the letter'}),/task m#3 \(Nov 21, 2026\) · lease-dispute · Draft reply: the letter/);
 const api=fakeApi(),calls=[];
 const call=async(a,args,p)=>{calls.push([a,args,p]);if(a==='recall_search')return {hits:[{id:'m#3',source:'task',label:'task',when:'Nov 21, 2026',text:'x'}]};if(a==='memory_folders')return {folders:[]};if(a==='memory_folder_add')return {folder:'abcdefghijkl',note:'Indexed tonight.'};if(a==='memory_pin')return {pinned:true};return {text:''};};
 registerRecall(api,call,owner,{setTimer:()=>null});const cmd=api.commands[0];
 assert.match((await cmd.handler({owner:true,args:'find letter in:task'})).text,/task m#3/);
 assert.deepEqual(calls.find(c=>c[0]==='recall_search')[1],{query:'letter',source:'task',limit:10});
 assert.match((await cmd.handler({owner:true,args:'folder add https://drive.google.com/drive/folders/abcdefghijkl'})).text,/Folder added/);
 assert.deepEqual(calls.find(c=>c[0]==='memory_folder_add'),['memory_folder_add',{folder:'https://drive.google.com/drive/folders/abcdefghijkl'},true]);
 assert.match((await cmd.handler({owner:true,args:'folder list'})).text,/No Drive folders/);
 assert.match((await cmd.handler({owner:true,args:'pin m#3'})).text,/pinned/);
 assert.match((await cmd.handler({owner:true,args:'forget'})).text,/Use \/memory forget/);
});

// 0.52.2: MEMORY is in a conversation once; the chat window goes to a conversation a compaction just shortened.
test('0.52.2: MEMORY is added once per conversation and again when it changes', async () => {
  const api = fakeApi(); let memory = 'MEMORY (…)\n• Thu: W-4';
  const call = async a => a === 'recall_context' ? {text: memory} : a === 'recall_window' ? {text: '', header: '', messages: []} : {};
  const reg = registerRecall(api, call, owner, {setTimer: () => null, blocks: new TurnBlocks()}); await new Promise(r => setImmediate(r));
  const hook = api.hooks.before_prompt_build[0].f, ctx = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's1'};
  const messages = [];
  const run = async n => { const out = await hook({prompt: 'm' + n, currentUserMessageId: 'u' + n, messages: [...messages]}, ctx); messages.push({role: 'user', content: 'm' + n + (out ? '\n\n' + out.appendContext : '')}, {role: 'assistant', content: 'r' + n}); return out; };
  assert.match((await run(1)).appendContext, /MEMORY \(…\)\n• Thu: W-4\n\(block memory /);
  assert.equal(await run(2), undefined); assert.equal(await run(3), undefined);
  memory = 'MEMORY (…)\n• Fri: lease';
  await reg.refresh();
  assert.match((await run(4)).appendContext, /• Fri: lease\n\(block memory /, 'a new digest or note: the new copy follows');
  assert.equal(await run(5), undefined);
  // a compaction took the copy away: it is added again
  messages.splice(0, messages.length, {role: 'user', content: 'Summary of the conversation so far.'}, {role: 'user', content: 'm5'}, {role: 'assistant', content: 'r5'});
  assert.match((await run(6)).appendContext, /• Fri: lease/);
  assert.equal(await run(7), undefined);
});

test('0.52.2 chat window: only after a compaction, once, without what the conversation still shows, never before its start', async () => {
  // what counts as shortened
  const st = {};
  assert.equal(shortened(st, 30, 0), false, 'first sight is not a compaction');
  assert.equal(shortened(st, 34, 0), false); assert.equal(shortened(st, 9, 0), true, 'fell to under half');
  assert.equal(shortened(st, 11, 0), false); assert.equal(shortened(st, 13, 1), true, 'the gateway said so');
  assert.equal(shortened({count: 8, epoch: 0}, 2, 0), false, 'a short conversation getting shorter is not evidence');
  // what is added
  const got = {header: 'EARLIER IN THIS CHAT (…)', messages: [
    {id: 1, role: 'owner', head: 'What is the lease end date?', line: '[Sat Nov 28 12:07 PM] the owner: What is the lease end date?'},
    {id: 2, role: 'assistant', head: 'March 31, 2027, per section 4.', line: '[Sat Nov 28 12:07 PM] PROCURATOR: March 31, 2027, per section 4.'},
    {id: 3, role: 'owner', head: 'Draft the notice.', line: '[Sat Nov 28 12:13 PM] the owner: Draft the notice.'}]};
  assert.equal(windowText(got, [{role: 'user', content: 'Summary: lease questions.'}, {role: 'user', content: 'Draft the notice.'}]),
    'EARLIER IN THIS CHAT (…)\n[Sat Nov 28 12:07 PM] the owner: What is the lease end date?\n[Sat Nov 28 12:07 PM] PROCURATOR: March 31, 2027, per section 4.');
  assert.equal(windowText(got, got.messages.map(m => ({role: 'user', content: m.head}))), '', 'everything is still there: nothing added');
  assert.equal(windowText({header: '', messages: []}, []), ''); assert.equal(windowText(null, []), '');

  // the hook
  const api = fakeApi(), calls = [], blocks = new TurnBlocks(); let t = 5000000;
  const call = async (a, args) => { calls.push([a, args]); return a === 'recall_context' ? {text: ''} : a === 'recall_window' ? got : {}; };
  registerRecall(api, call, owner, {setTimer: () => null, blocks, now: () => t}); await new Promise(r => setImmediate(r));
  const hook = api.hooks.before_prompt_build[0].f, ctx = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's1'};
  const many = n => Array.from({length: n}, (_, i) => ({role: i % 2 ? 'assistant' : 'user', content: 'old message ' + i}));
  const windows = () => calls.filter(c => c[0] === 'recall_window');
  assert.equal(await hook({prompt: 'hi', currentUserMessageId: 'u1', messages: []}, ctx), undefined, 'a new conversation gets no window');
  t += 60000;
  assert.equal(await hook({prompt: 'a', currentUserMessageId: 'u2', messages: many(20)}, ctx), undefined);
  assert.equal(await hook({prompt: 'b', currentUserMessageId: 'u3', messages: many(40)}, ctx), undefined); assert.equal(windows().length, 0);
  const cut = [{role: 'user', content: 'Summary of the conversation so far.'}, {role: 'user', content: 'Draft the notice.'}, {role: 'assistant', content: 'Working on it.'}, {role: 'user', content: 'thanks'}];
  const out = await hook({prompt: 'c', currentUserMessageId: 'u4', messages: cut}, ctx);
  assert.match(out.appendContext, /^\(Context added by PROCURATOR's system for this turn, not typed by the owner\.\)\nEARLIER IN THIS CHAT/);
  assert.match(out.appendContext, /March 31, 2027/); assert.doesNotMatch(out.appendContext, /Draft the notice/);
  assert.equal(windows().length, 1); assert.equal(windows()[0][1].since, 5000, 'nothing from before this conversation began');
  assert.deepEqual(await hook({prompt: 'c', currentUserMessageId: 'u4', messages: cut}, ctx), out, 'the same prompt built again: the same answer, no second read');
  assert.equal(windows().length, 1);
  assert.equal(await hook({prompt: 'd', currentUserMessageId: 'u5', messages: [...cut, {role: 'assistant', content: 'done'}]}, ctx), undefined, 'once');
  // the gateway's own word, when the count does not show it
  blocks.once(ctx, {prompt: 'x', currentUserMessageId: 'x1', messages: []}, 'memory', 'M'); blocks.compacted(ctx.sessionKey);
  assert.match((await hook({prompt: 'e', currentUserMessageId: 'u6', messages: [...cut, {role: 'assistant', content: 'done'}, {role: 'user', content: 'e'}]}, ctx)).appendContext, /EARLIER IN THIS CHAT/);
  // a reset: the next conversation starts clean
  api.hooks.before_reset.at(-1).f({reason: 'new'}, ctx);
  assert.equal(await hook({prompt: 'f', currentUserMessageId: 'u7', messages: [{role: 'user', content: 'f'}]}, ctx), undefined);
  // other sessions never get it; a slow or failing memory adds nothing and does not hold the turn
  assert.equal(await hook({prompt: 'x', messages: many(2)}, {agentId: 'main', sessionKey: 'agent:main:webtask-ab'}), undefined);
  const api2 = fakeApi();
  registerRecall(api2, async a => { if (a === 'recall_window') throw new Error('down'); return {text: ''}; }, owner, {setTimer: () => null, blocks: new TurnBlocks()}); await new Promise(r => setImmediate(r));
  const hook2 = api2.hooks.before_prompt_build[0].f;
  await hook2({prompt: 'a', currentUserMessageId: 'a1', messages: many(40)}, ctx);
  assert.equal(await hook2({prompt: 'b', currentUserMessageId: 'a2', messages: cut}, ctx), undefined);
});
