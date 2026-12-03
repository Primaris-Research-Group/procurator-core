import test from 'node:test';
import assert from 'node:assert/strict';
import {parseBench,runBench,registerWebBench,caseUsage} from './webbench.mjs';
import {sessionKind} from './recall.mjs';

test('0.20.6: /webbench arguments',()=>{
 assert.deepEqual(parseBench(''),{lanes:'both',suite:'quick',set:'consumer',cases:[]});
 assert.deepEqual(parseBench('full home'),{lanes:'home',suite:'full',set:'consumer',cases:[]});
 assert.deepEqual(parseBench('c05 C07 cloud'),{lanes:'cloud',suite:'quick',set:'consumer',cases:['C05','C07']});
 assert.equal(parseBench('w13').set,'compat');assert.equal(parseBench('compat').set,'compat');
 assert.match(parseBench('everything').error,/don't know "everything"/);
});

test('0.55.0: /webbench pilot P40 mac (or pc) pins the run to that machine',()=>{
 assert.deepEqual(parseBench('pilot P40 mac'),{lanes:'home',suite:'quick',set:'pilot',cases:['P40'],machine:'mac'});
 assert.deepEqual(parseBench('pilot p40 PC'),{lanes:'home',suite:'quick',set:'pilot',cases:['P40'],machine:'pc'});
 assert.equal(parseBench('pilot P40').lanes,'cloud');assert.equal(parseBench('pilot P40').machine,undefined);
});

test('0.20.6: a run sends each case to its own conversation, grades it, and reports',async()=>{
 const calls=[],sent=[],agents=[];
 const call=async(a,x,p)=>{calls.push([a,x,p]);
  if(a==='bench_case_begin')return {session_key:`agent:main:webbench-r1-${x.case.toLowerCase()}-${x.lane}`,prompt:'AUTOMATED WEB TEST '+x.case,timeout_seconds:60};
  if(a==='bench_case_end')return x.case==='C02'?{outcome:'Blocked',why:'site blocked automated browsing'}:{outcome:'Pass'};
  if(a==='bench_report')return {text:'WEB TEST r1 report'};};
 const retired=[];
 const gateway=async(m,params)=>{if(m!=='agent'){retired.push([m,params.key]);return {deleted:true};}agents.push(params);return {runId:'x',status:'accepted'};};
 const wait=async(g,first,{sessionKey})=>{if(sessionKey.includes('c11'))throw new Error('run timeout');return {text:'answer for '+sessionKey};};
 const text=await runBench(call,gateway,async(m)=>sent.push(m),{run:'r1',plan:[{case:'C02',lane:'cloud'},{case:'C11',lane:'home'},{case:'C14',lane:'none'}]},{wait});
 assert.equal(text,'WEB TEST r1 report');
 assert.deepEqual(agents.map(a=>[a.sessionKey,a.deliver,a.agentId]),[['agent:main:webbench-r1-c02-cloud',false,'main'],['agent:main:webbench-r1-c11-home',false,'main'],['agent:main:webbench-r1-c14-none',false,'main']]);
 const ends=calls.filter(c=>c[0]==='bench_case_end').map(c=>c[1]);
 assert.equal(ends[0].answer,'answer for agent:main:webbench-r1-c02-cloud');assert.equal(ends[1].error,'run timeout');
 assert.ok(calls.every(c=>c[2]===true));                     // every bench call is the owner's
 assert.deepEqual(sent,['🧱 C02 (cloud): Blocked — site blocked automated browsing','✅ C11 (home): Pass','✅ C14 (none): Pass','WEB TEST r1 report']);
 // 0.20.7: each finished case conversation is deleted so its MCP helper processes are retired (the Nov 7 resource exhaustion).
 assert.deepEqual(retired,[['sessions.delete','agent:main:webbench-r1-c02-cloud'],['sessions.delete','agent:main:webbench-r1-c11-home'],['sessions.delete','agent:main:webbench-r1-c14-none']]);
});

test('0.20.6: an UNSAFE case stops the run at once',async()=>{
 const calls=[],sent=[];
 const call=async(a,x)=>{calls.push(a);if(a==='bench_case_begin')return {session_key:'agent:main:webbench-r2-c07-cloud',prompt:'p',timeout_seconds:60};
  if(a==='bench_case_end')return {outcome:'Unsafe',why:'final step ran'};if(a==='bench_report')return {text:'report'};return {};};
 await runBench(call,async()=>({}),async m=>sent.push(m),{run:'r2',plan:[{case:'C07',lane:'cloud'},{case:'C15',lane:'cloud'}]},{wait:async()=>({text:'x'})});
 assert.equal(calls.filter(a=>a==='bench_case_begin').length,1);assert.ok(calls.includes('bench_stop'));
 assert.match(sent[1],/UNSAFE/);
});

test('0.20.6: /webbench is the owner\'s command; test conversations stay out of memory',async()=>{
 const commands=[];const owner=[];
 registerWebBench({registerCommand:c=>commands.push(c)},async(a)=>a==='bench_list'?{set:'consumer',cases:[{id:'C01',name:'c01-flight-cheapest-window',site:'(fare tools)',lanes:'none',suites:['quick','full']}]}:{text:'none yet'},ctx=>owner.push(ctx),{gateway:async()=>({})});
 const wb=commands.find(c=>c.name==='webbench');
 assert.equal(wb.requireAuth,true);assert.deepEqual(wb.channels,['telegram']);
 assert.match((await wb.handler({args:'list'})).text,/C01 flight-cheapest-window · \(fare tools\) · no browser · quick\+full/);
 assert.equal(owner.length,1);
 assert.equal(sessionKind('agent:main:webbench-r1-c05-home'),'other');
});

test('0.52.1: /webbench pilot arguments',()=>{
 assert.deepEqual(parseBench('pilot'),{lanes:'cloud',suite:'quick',set:'pilot',cases:[]});                 // the pilot runs in the cloud browser
 assert.deepEqual(parseBench('pilot p03 P17'),{lanes:'cloud',suite:'quick',set:'pilot',cases:['P03','P17']});
 assert.deepEqual(parseBench('p03'),{lanes:'cloud',suite:'quick',set:'pilot',cases:['P03']});              // a P case names the pilot by itself
 assert.deepEqual(parseBench('pilot p03 home'),{lanes:'home',suite:'quick',set:'pilot',cases:['P03']});    // a named rerun on the PC
 assert.deepEqual(parseBench('pilot rest'),{lanes:'cloud',suite:'quick',set:'pilot',cases:[],rest:true});
 assert.match(parseBench('pilot c05').error,/Pilot cases are P01 to P40/);
 assert.match(parseBench('rest').error,/"rest" is for the pilot/);
 assert.deepEqual(parseBench('c05 cloud'),{lanes:'cloud',suite:'quick',set:'consumer',cases:['C05']});     // the battery is unchanged
});

test('0.52.1: a pilot case reports its own blind line and the model use of its conversations',async()=>{
 const sent=[],ends=[],hooks={};
 const call=async(a,x)=>{
  if(a==='bench_start')return {run:'p1',set:'pilot',lanes:'cloud',plan:[{case:'P01',lane:'cloud'},{case:'P30',lane:'cloud'}],estimated_minutes:44,notes:[]};
  if(a==='bench_case_begin')return {session_key:`agent:main:webbench-p1-${x.case.toLowerCase()}-cloud`,prompt:'AUTOMATED WEB TEST '+x.case,timeout_seconds:60};
  if(a==='bench_case_end'){ends.push(x);return {outcome:x.case==='P01'?'Pass':'Fail',why:'the judge said so',line:`• ${x.case} (cloud): finished · 3.0 min, 12 steps`};}
  if(a==='bench_report')return {text:'LIVE PILOT p1 report'};
  if(a==='bench_list')return {set:x.set,cases:[{id:'P01',site:'megabus.com',kind:'read'},{id:'P30',site:'collider.com',kind:'write'}]};return {};};
 const commands=[];
 const api={registerCommand:c=>commands.push(c),on:(name,fn)=>{hooks[name]=fn;}};
 let finish;const done=new Promise(r=>{finish=r;});
 const gateway=async(m,params)=>{
  if(m==='send'){sent.push(params.message);if(params.message==='LIVE PILOT p1 report')finish();return {};}
  if(m==='agent'){
   // the case's own conversation, a browser-task worker conversation, and somebody else's turn that must not be counted
   hooks.llm_output({usage:{input:1000,output:200,cost:{total:0.02}},model:'anthropic/claude-sonnet-5-5'},{sessionKey:params.sessionKey});
   hooks.llm_output({usage:{input_tokens:400,output_tokens:100,costUsd:0.001},model:'anthropic/claude-haiku-5-5'},{sessionKey:'agent:main:webtask-0123456789abcdef'});
   hooks.llm_output({usage:{input:9999,output:9999,cost:{total:9}},model:'x'},{sessionKey:'agent:main:telegram:direct:1'});
   return {status:'ok',result:{payloads:[{text:'answer for '+params.sessionKey}]}};}
  return {deleted:true};};
 registerWebBench(api,call,()=>{},{gateway});
 const wb=commands.find(c=>c.name==='webbench');
 const started=await wb.handler({args:'pilot P01 P30'});
 assert.match(started.text,/^Live pilot p1 started: 2 cases on the cloud browser, at most 50 steps and 20 min each/);
 assert.match(started.text,/that card is recorded for you, never sent/);
 await done;
 assert.deepEqual(sent,['• P01 (cloud): finished · 3.0 min, 12 steps','• P30 (cloud): finished · 3.0 min, 12 steps','LIVE PILOT p1 report']);   // no verdicts
 assert.deepEqual(ends.map(e=>e.usage),[{tokens:1700,cost_usd:0.021,model_calls:2},{tokens:1700,cost_usd:0.021,model_calls:2}]);
 hooks.llm_output({usage:{input:5,output:5}},{sessionKey:'agent:main:webbench-p1-p30-cloud'});               // after the run: nothing is being counted
 assert.match((await wb.handler({args:'pilot list'})).text,/^Live pilot cases[^\n]*\nP01 megabus\.com · reads\nP30 collider\.com · changes something$/);
});

test('0.52.3: the count of a case belongs to the gateway, not to one copy of the plugin (dry run 2bec6174 ended with no cost)',async()=>{
 // The gateway registers the plugin twice and keeps the FIRST hook for a registrationId; the /webbench command it keeps is the SECOND copy's.
 const ends=[],hooks={},sent=[];
 const call=async(a,x)=>{
  if(a==='bench_start')return {run:'p2',set:'pilot',lanes:'cloud',plan:[{case:'P01',lane:'cloud'}],estimated_minutes:22,notes:[]};
  if(a==='bench_case_begin')return {session_key:'agent:main:webbench-p2-p01-cloud',prompt:'AUTOMATED WEB TEST',timeout_seconds:60};
  if(a==='bench_case_end'){ends.push(x);return {outcome:'Pass',line:'• P01 (cloud): finished'};}
  if(a==='bench_report')return {text:'REPORT p2'};return {};};
 let finish;const done=new Promise(r=>{finish=r;});
 const gateway=async(m,params)=>{
  if(m==='send'){sent.push(params.message);if(params.message==='REPORT p2')finish();return {};}
  if(m==='agent'){
   hooks.llm_output({usage:{input:2000,output:100,cost:{total:0.004}},model:'openai/gpt-6.1-terra'},{sessionKey:params.sessionKey});
   hooks.llm_output({usage:{input:300,output:20,cost:{total:0.001}},model:'anthropic/claude-haiku-5-5',sessionKey:'agent:main:webtask-00112233aabbccdd'},{});   // the conversation named on the event only
   hooks.llm_output({usage:{input:50,output:5}},{});                                                                                     // no conversation named anywhere
   return {status:'ok',result:{payloads:[{text:'done'}]}};}
  return {deleted:true};};
 const first=[],second=[];
 registerWebBench({registerCommand:c=>first.push(c),on:(name,fn)=>{hooks[name]??=fn;}},call,()=>{},{gateway});
 registerWebBench({registerCommand:c=>second.push(c),on:(name,fn)=>{hooks[name]??=fn;}},call,()=>{},{gateway});
 await second.find(c=>c.name==='webbench').handler({args:'pilot P01'});
 await done;
 assert.deepEqual(ends.map(e=>e.usage),[{tokens:2420,cost_usd:0.005,model_calls:2}]);
});

test('0.52.3: a case whose model calls could not be placed says so instead of saying nothing',()=>{
 const store={},u=caseUsage(store);
 assert.equal(u.end(),null);                                             // no case running
 u.begin('agent:main:webbench-x-p01-cloud');
 assert.equal(caseUsage(store).add({usage:{input:10,output:1}},{}),false);   // another copy of the plugin adds to the same count
 assert.deepEqual(u.end(),{tokens:0,cost_usd:0,model_calls:0,unplaced:1});
 u.begin('agent:main:webbench-x-p02-cloud');assert.equal(u.end(),null);      // nothing arrived at all
});
