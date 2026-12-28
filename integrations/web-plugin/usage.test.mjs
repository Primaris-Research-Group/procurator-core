import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {UsageMeter,registerUsage,readUsage,usageText,source,missionOf} from './usage.mjs';

test('usage is read from either field style and summed per Eastern day and source',t=>{
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'usage-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 let now=Date.parse('2026-11-05T15:00:00Z');const m=new UsageMeter(d,()=>now);
 assert.equal(readUsage({}),null);
 assert.ok(m.add({input:1000,output:200,cacheRead:5000},'chat','claude-opus'));
 assert.ok(m.add({input_tokens:300,output_tokens:50,cache_read_input_tokens:0},'missions'));
 now=Date.parse('2026-11-06T04:30:00Z');                 // still Nov 5 in Eastern time
 m.add({input:10,output:10},'chat');
 const s=m.summary(7);
 assert.equal(s.days,1);assert.equal(s.today.calls,3);assert.equal(s.by.chat.calls,2);assert.equal(s.by.missions.input,300);
 const text=usageText(s);
 assert.match(text,/Today: 3 model replies · 6k tokens in \(5k from cache\) · 260 out/);assert.match(text,/Mission work sessions/);assert.ok(!/`/.test(text));
 assert.equal(source({agentId:'phone'}),'phone');assert.equal(source({agentId:'main',contextKey:'procurator-mission:bg:1'}),'missions');
});
test('/meter is owner-only and the hook never throws',async t=>{
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'usage-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 const hooks=[],commands=[];const m=new UsageMeter(d);
 registerUsage({on:(n,f)=>hooks.push([n,f]),registerCommand:c=>commands.push(c)},m,ctx=>{if(ctx.owner!==true)throw new Error('owner only');});
 hooks[0][1]({usage:{input:5,output:5}},{agentId:'main'});hooks[0][1](null,null);
 assert.match((await commands[0].handler({owner:false})).text,/owner only/);
 assert.match((await commands[0].handler({owner:true,args:''})).text,/Today: 1 model reply/);
 assert.match(usageText(null),/No usage recorded yet/);
});
test('packet work sessions are grouped by packet and charged to its budget; builds are kept apart (Nov 6)',async t=>{
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'usage-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 const m=new UsageMeter(d,()=>Date.parse('2026-11-06T15:00:00Z'));
 const hooks=[],calls=[];
 registerUsage({on:(n,f)=>hooks.push([n,f]),registerCommand:()=>{}},m,()=>{},{call:async(a,args,p)=>{calls.push([a,args,p]);return {};}});
 hooks[0][1]({usage:{input:1000,output:100,cost:{total:0.02}},contextKey:'procurator-mission:bg:1762440000000'},{agentId:'main',sessionKey:'agent:main:main'});
 hooks[0][1]({usage:{input:10,output:1}},{agentId:'main',sessionKey:'agent:main:main'});
 await new Promise(r=>setTimeout(r,5));
 assert.deepEqual(calls,[['mission_spend',{mission:'bg',cost_usd:0.02},true]]);
 assert.ok(m.addBuild(0.5,'bg'));assert.equal(m.addBuild(0),false);
 const s=m.summary(1);
 assert.equal(s.by_mission.bg.calls,1);assert.equal(s.by_mission.bg.cost.toFixed(2),'0.52');assert.equal(s.by.chat.calls,1);
 assert.deepEqual(s.builds,{count:1,cost:0.5});
 assert.match(usageText(s),/By packet:\n• bg: 1 model reply/);assert.match(usageText(s),/Builds: 1, about \$0.50/);assert.match(usageText(s),/\/panel/);
 assert.equal(m.read().days['2026-11-06'].builds.cost,0.5);
});
test('a packet running in its own session (own model) is still counted as packet work (phase 3)',()=>{
 assert.equal(missionOf({sessionKey:'agent:main:mission-sb'}),'sb');assert.equal(missionOf({sessionKey:'agent:main:main'}),null);
 assert.equal(source({agentId:'main',sessionKey:'agent:main:mission-sb'}),'missions');
});
test('model usage in a conversation working a browser task is charged to that task',async()=>{
 const {noteTask,taskFor,forgetTask}=await import('./taskbind.mjs');
 const fs=await import('node:fs'),os=await import('node:os'),path=await import('node:path');
 const {UsageMeter,registerUsage}=await import('./usage.mjs');
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'u-'));const calls=[];let hook;
 registerUsage({on:(n,f)=>{if(n==='llm_output')hook=f;},registerCommand:()=>{}},new UsageMeter(dir),()=>{},{call:async(a,b,p)=>{calls.push([a,b,p]);return {};}});
 noteTask('agent:main:telegram:direct:1','0123456789abcdef');
 assert.equal(taskFor('agent:main:telegram:direct:1'),'0123456789abcdef');
 hook({usage:{input:1000,output:200,cost:{total:0.012}},model:'claude-sonnet-5-6'},{agentId:'main',sessionKey:'agent:main:telegram:direct:1'});
 assert.deepEqual(calls.find(c=>c[0]==='task_cost'),['task_cost',{id:'0123456789abcdef',cost_usd:0.012,estimated:false,tokens:1200,model:'claude-sonnet-5-6'},true]);
 forgetTask('agent:main:telegram:direct:1');calls.length=0;
 hook({usage:{input:10,output:2}},{agentId:'main',sessionKey:'agent:main:telegram:direct:1'});
 assert.equal(calls.filter(c=>c[0]==='task_cost').length,0);
 assert.equal(taskFor('x',Date.now()),null);noteTask('k','not-a-task');assert.equal(taskFor('k'),null);
});
test('0.24.3: /meter includes the Packet Composer spend kept by the broker',async t=>{
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'usage-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 const hooks=[],commands=[],calls=[];const m=new UsageMeter(d);
 registerUsage({on:(n,f)=>hooks.push([n,f]),registerCommand:c=>commands.push(c)},m,()=>{},{call:async(a,args,p)=>{calls.push([a,args,p]);return a==='composer_daily'?{days:{'2026-11-08':{calls:4,cost:0.2}}}:{};}});
 hooks[0][1]({usage:{input:5,output:5}},{agentId:'main'});
 const text=(await commands[0].handler({args:'30'})).text;
 assert.match(text,/• Packet Composer: 4 model replies · about \$0\.20/);
 assert.deepEqual(calls.find(c=>c[0]==='composer_daily'),['composer_daily',{days:30},true]);
});

test('0.51.7: a model the gateway prices at nothing is estimated from the catalog, apart from reported cost',async t=>{
 const {priceOf,estimateCost}=await import('./usage.mjs');
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'usage-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 assert.deepEqual(priceOf('gpt-6.1-terra'),[1,5]);assert.deepEqual(priceOf('openai/gpt-6.1-terra'),[1,5]);assert.equal(priceOf('nobody/unknown'),null);
 // The live Nov 24 "close the browser": 5,651 in, 244,672 uncached, 403 out on Terra: about $0.25.
 assert.equal(estimateCost({input:5651,cacheRead:0,cacheWrite:244672,output:403,cost:0},'gpt-6.1-terra').toFixed(3),'0.314');   // 0.56.0: OpenAI cache writes at 1.25x input (was 1x: 0.252)
 assert.equal(estimateCost({input:1000,cacheRead:0,cacheWrite:0,output:0,cost:0.5},'gpt-6.1-terra'),0,'a reported cost is never replaced');
 assert.equal(estimateCost({input:0,cacheRead:1e6,cacheWrite:1e6,output:0,cost:0},'anthropic/claude-sonnet-5-6').toFixed(2),'2.60');
 const m=new UsageMeter(d,()=>Date.parse('2026-11-24T05:16:00Z'));
 m.add({input:5651,cacheWrite:244672,output:403},'chat','gpt-6.1-terra',null,'run-1');
 const s=m.summary(1);assert.equal(s.by.chat.cost,0);assert.equal(s.by.chat.est.toFixed(3),'0.314');
 const text=usageText(s);assert.match(text,/about \$0\.31\*/);assert.match(text,/estimated from list prices/);assert.match(text,/\/meter turns/);
});
test('0.51.7: model calls per reply and the tools they used, from agent_end; /meter turns lists each reply',async t=>{
 const {turnCalls,turnsText}=await import('./usage.mjs');
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'usage-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 const turn={runId:'run-7',messages:[
  {role:'user',content:'earlier'},{role:'assistant',content:[{type:'text',text:'old reply'}]},
  {role:'user',content:'close the browser'},
  {role:'assistant',content:[{type:'toolCall',name:'tool_search',arguments:{query:'close browser'}}],usage:{input:500,cacheWrite:60000,output:20}},
  {role:'toolResult',content:'hits'},
  {role:'assistant',content:[{type:'toolCall',name:'tool_describe'}],usage:{input:300,cacheRead:60000,output:10}},
  {role:'user',content:[{type:'tool_result',content:'schema'}]},
  {role:'assistant',content:[{type:'toolCall',name:'web_browser_close'}]},{role:'toolResult',content:'closed'},
  {role:'assistant',content:[{type:'text',text:'Done.'}]}]};
 const info=turnCalls(turn);
 assert.deepEqual({calls:info.calls,searches:info.searches,tools:info.tools,per:info.per},{calls:4,searches:2,tools:['web_browser_close'],per:[60500,60300]});
 assert.equal(turnCalls({messages:[{role:'assistant',content:'x'}]}),null);
 const hooks={},commands=[];const m=new UsageMeter(d,()=>Date.parse('2026-11-24T05:16:00Z'));
 registerUsage({on:(n,f)=>{hooks[n]=f;},registerCommand:c=>commands.push(c)},m,()=>{});
 hooks.agent_end(turn,{agentId:'main',sessionKey:'agent:main:main'});
 hooks.llm_output({runId:'run-7',usage:{input:5651,cacheWrite:244672,output:403},model:'gpt-6.1-terra'},{agentId:'main',sessionKey:'agent:main:main'});
 hooks.agent_end(null,null);hooks.agent_end({messages:'nope'},{});
 const s=m.summary(1);assert.equal(s.by.chat.turns,1);assert.equal(s.by.chat.model_calls,4);assert.equal(s.by.chat.searches,2);
 assert.match(usageText(s),/4\.0 model calls per reply \(2 tool searches\)/);
 const r=m.recent();assert.equal(r.length,1);assert.equal(r[0].calls,4);assert.equal(r[0].tokens_in,250323);
 const txt=(await commands[0].handler({args:'turns'})).text;
 assert.match(txt,/00:16 chat: 4 calls \(2 tool searches\) · 250k in \(0 cached\) · 403 out · \$0\.314\* · web_browser_close \[per call: 61k, 60k\]/);
 assert.equal(turnsText([]),'No replies recorded since this deploy.');
});

test('0.56.0: cache prices per provider (checked against the consoles), sources, per-model buckets, estimated task cost',async()=>{
 const {cacheRates,providerOf,estimateCost,source,modelKey,UsageMeter,registerUsage}=await import('./usage.mjs');
 const fs=await import('node:fs'),os=await import('node:os'),path=await import('node:path');
 assert.deepEqual(cacheRates('openai/gpt-6.1-terra'),{read:0.05,write:1.25});
 assert.deepEqual(cacheRates('claude-sonnet-5-6'),{read:0.05,write:1.25});
 assert.equal(providerOf('gpt-6.2-sol'),'openai');assert.equal(providerOf('anthropic/claude-opus-5-6'),'anthropic');assert.equal(providerOf('mystery'),'default');
 // The OpenAI console's line items for GPT-6.1 Terra, Nov 26 - Dec 2: 2.68M uncached input $2.68, 131.8M cached $6.59, 18.9M cache writes $23.62, 0.478M out $2.39.
 const terra=estimateCost({input:2.68e6,cacheRead:131.8e6,cacheWrite:18.896e6,output:0.478e6,cost:0},'gpt-6.1-terra');
 assert.ok(Math.abs(terra-35.28)<0.05,String(terra));
 assert.equal(source({agentId:'main',sessionKey:'agent:main:deepwork-43-l1'}),'tasks');
 assert.equal(source({agentId:'main',sessionKey:'agent:main:webtask-0123456789abcdef'}),'browser');
 assert.equal(source({agentId:'main',sessionKey:'agent:main:webbench-a821fd34-P01'}),'tests');
 assert.equal(source({agentId:'main',sessionKey:'agent:main:mission-bg'}),'missions');
 assert.equal(source({agentId:'main',sessionKey:'agent:main:telegram:direct:1'}),'chat');
 assert.equal(modelKey('openai/gpt-6.1-terra'),'gpt-6.1-terra');
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'u56-'));const m=new UsageMeter(dir);
 m.add({input:100,output:10,cacheRead:1000,cacheWrite:0},'chat','openai/gpt-6.1-terra');
 m.add({input:200,output:20,cacheRead:0,cacheWrite:0,cost:{total:0.01}},'tasks','claude-sonnet-5-6');
 const day=Object.values(m.read().days)[0];
 assert.deepEqual(Object.keys(day.by_model).sort(),['claude-sonnet-5-6','gpt-6.1-terra']);
 assert.equal(day.by_model['gpt-6.1-terra'].calls,1);assert.ok(day.by_model['gpt-6.1-terra'].est>0);assert.equal(day.by.tasks.cost,0.01);
 const calls=[];let hook;
 registerUsage({on:(n,f)=>{if(n==='llm_output')hook=f;},registerCommand:()=>{}},new UsageMeter(dir),()=>{},{call:async(a,b,p)=>{calls.push([a,b,p]);return {};}});
 const {noteTask,forgetTask}=await import('./taskbind.mjs');noteTask('agent:main:webtask-x','fedcba9876543210');
 hook({usage:{input:1e6,output:0},model:'gpt-6.1-terra'},{agentId:'main',sessionKey:'agent:main:webtask-x'});
 const tc=calls.find(c=>c[0]==='task_cost')[1];assert.equal(tc.estimated,true);assert.equal(tc.cost_usd,1);forgetTask('agent:main:webtask-x');
});
test('0.59.17: a new Claude the gateway has no price for is estimated with its own cache price',async()=>{
 const {estimateCost,cacheRates}=await import('./usage.mjs');
 const u={calls:1,input:1e6,output:0,cacheRead:1e6,cacheWrite:1e6,cost:0};
 assert.equal(estimateCost(u,'anthropic/claude-sonnet-5-6').toFixed(3),(2+0.1+2.5).toFixed(3));assert.equal(estimateCost(u,'claude-opus-5-6').toFixed(3),(4+0.2+5).toFixed(3));
 assert.equal(cacheRates('claude-haiku-5-5').read,0.1);
});
