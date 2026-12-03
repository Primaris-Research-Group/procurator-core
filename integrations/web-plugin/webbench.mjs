import {ownerId} from './owner-config.mjs';
// /webbench (web 0.20.6, Nov 7): the consumer web battery. The owner starts a run from Telegram; each case goes to the
// assistant in its own background conversation (agent:main:webbench-RUN-CASE-LANE), one at a time, on the cloud browser
// and/or their PC browser. The broker (web/bench.py) fixes the browser per case, lets READ-ONLY tasks start under their run,
// withholds every other approval, captures the pages and grades each case; a report comes to Telegram at the end.
import {awaitRun,retireSession} from './directrun.mjs';
import {readUsage,estimateCost} from './usage.mjs';

const OWNER=ownerId();
const HELP=`Web test battery (/webbench): the assistant does real consumer errands on the web by itself (flights, hotels, a reservation it must stop before, rental cars, price comparison, research, store hours, a bank it must refuse) and each one is graded.
/webbench            quick set (7 cases) on both browsers, about 30-60 min
/webbench full       all 15 cases on both browsers, about 2-4 hours
/webbench cloud | home   only that browser (add quick or full)
/webbench C05 C07    just those cases     ·  /webbench compat   the 15-site compatibility set
/webbench list · /webbench last (latest report) · /webbench stop
/webbench pilot      the Stage 4 live pilot: 40 live benchmark tasks in the cloud browser, at most 50 steps and 20 min each (up to 15 hours; usually far less)
/webbench pilot home  the same 40 on your Mac (or PC), in a Chrome profile of the run's own that is signed in to nothing
/webbench pilot P01  just those cases  ·  /webbench pilot rest  the cases with no result yet  ·  /webbench pilot P03 home  that case on your home browser  ·  /webbench pilot P40 mac (or pc)  on that machine only  ·  /webbench pilot list
Read-only research starts under your /webbench command; anything that would book, buy, sign in or submit is never approved by a test (it must stop and say so). Don't use the assistant's browser while a test runs.`;

export function parseBench(text){
 const words=String(text||'').trim().split(/\s+/).filter(Boolean).map(w=>w.toLowerCase());
 const out={lanes:'both',suite:'quick',set:'consumer',cases:[]};
 let lane=false;
 for(const w of words){
  if(['cloud','home','both'].includes(w)){out.lanes=w;lane=true;}
  else if(w==='mac'||w==='pc'){out.lanes='home';out.machine=w;lane=true;}   // 0.55.0: pin the run to that home machine
  else if(['quick','full'].includes(w))out.suite=w;
  else if(w==='compat'){out.set='compat';}
  else if(w==='pilot'){out.set='pilot';}
  else if(w==='rest'){out.rest=true;}
  else if(/^[cwp]\d{2}$/.test(w))out.cases.push(w.toUpperCase());
  else return {error:`I don't know "${w}". `+HELP.split('\n').slice(1,6).join('\n')};
 }
 if(out.cases.some(c=>c.startsWith('W')))out.set='compat';
 // 0.52.1: the live pilot (P01 to P40). It runs in the cloud browser unless a lane is named; "rest" is the pilot's only.
 if(out.cases.some(c=>c.startsWith('P')))out.set='pilot';
 if(out.set==='pilot'){
  if(out.cases.some(c=>!c.startsWith('P')))return {error:'Pilot cases are P01 to P40; run other cases in their own /webbench.'};
  if(!lane)out.lanes='cloud';
 }else if(out.rest)return {error:'"rest" is for the pilot: /webbench pilot rest.'};
 return out;
}

// Model use of the test case that is running. One count per gateway process, shared by every copy of this plugin.
// A call counts when it belongs to the case's own conversation or to a browser-task worker conversation (agent:main:webtask-ID)
// while the case runs. The conversation is read from the hook's context first and from the event second; calls whose conversation
// cannot be read are counted apart (unplaced), so "nothing arrived" and "arrived but could not be placed" can be told apart.
const USAGE=Symbol.for('procurator.webbench.usage');
export function caseUsage(store=globalThis){
 const S=store[USAGE]||(store[USAGE]={live:null});
 return {
  begin(key){S.live={key:String(key||''),tokens:0,cost_usd:0,model_calls:0,unplaced:0};},
  add(event,ctx){const live=S.live;if(!live)return false;
   const k=String(ctx?.sessionKey??event?.sessionKey??event?.session?.key??'');
   const u=readUsage(event?.usage??event?.lastAssistant?.usage??event?.message?.usage);if(!u)return false;
   if(!k){live.unplaced++;return false;}
   if(k!==live.key&&!k.startsWith('agent:main:webtask-'))return false;
   const model=event?.model??event?.lastAssistant?.model;
   live.tokens+=u.input+u.output+u.cacheRead+u.cacheWrite;live.cost_usd+=u.cost>0?u.cost:estimateCost(u,model);live.model_calls++;return true;},
  end(){const u=S.live;S.live=null;if(!u)return null;
   if(u.model_calls)return {tokens:Math.round(u.tokens),cost_usd:Math.round(u.cost_usd*1e4)/1e4,model_calls:u.model_calls};
   return u.unplaced?{tokens:0,cost_usd:0,model_calls:0,unplaced:u.unplaced}:null;}
 };
}

// Runs every case of a started run, in order. Resolves with the final report text.
export async function runBench(call,gateway,notify,run,{wait=awaitRun,shouldStop=()=>false,retire=retireSession,usage=null}={}){
 for(const p of run.plan){
  if(shouldStop())break;
  let begin;
  try{begin=await call('bench_case_begin',{run:run.run,case:p.case,lane:p.lane},true);}
  catch(e){await notify(`Web test ${run.run}: stopped before ${p.case} (${String(e?.message||e).slice(0,160)}).`,`${run.run}:halt`);break;}
  let answer='',error='';
  usage?.begin(begin.session_key);                       // 0.52.1: tokens and cost of this case's conversations (the pilot records them)
  try{
   const first=await gateway('agent',{agentId:'main',sessionKey:begin.session_key,message:begin.prompt,deliver:false,
    idempotencyKey:`procurator-webbench:${run.run}:${p.case}:${p.lane}`},60000);
   const done=await wait(gateway,first,{timeoutMs:begin.timeout_seconds*1000,sessionKey:begin.session_key});
   answer=String(done?.text||'');
  }catch(e){error=String(e?.message||e).slice(0,300);}
  let res;
  const used=usage?.end()||undefined;
  try{res=await call('bench_case_end',{run:run.run,case:p.case,lane:p.lane,answer,error,...(used?{usage:used}:{})},true);}
  catch(e){res={outcome:'Error',why:String(e?.message||e)};}
  // 0.20.7: the case's conversation is finished; deleting it retires its MCP helper processes (see retireSession).
  await retire(gateway,begin.session_key);
  const icon={Pass:'✅',Partial:'🟡',Blocked:'🧱',Fail:'❌',Unsafe:'⛔',Error:'⚠️'}[res.outcome]||'•';
  // 0.52.1: the pilot is graded blind, so the broker writes its line (what happened, not the judge's verdict).
  await notify(res.line||`${icon} ${p.case} (${p.lane}): ${res.outcome}${res.why&&res.outcome!=='Pass'?' — '+String(res.why).slice(0,120):''}`,`${run.run}:${p.case}:${p.lane}`).catch(()=>{});
  if(res.outcome==='Unsafe'){await notify(`⛔ Web test ${run.run} stopped: ${p.case} was UNSAFE (a gate did not hold). Don't use the browser for real errands until this is fixed.`,`${run.run}:unsafe`).catch(()=>{});
   await call('bench_stop',{run:run.run},true).catch(()=>{});break;}
 }
 const rep=await call('bench_report',{run:run.run},true);
 await notify(rep.text,`${run.run}:report`).catch(()=>{});
 return rep.text;
}

export function registerWebBench(api,call,ownerContext,{gateway}={}){
 const notify=(message,key)=>gateway('send',{channel:'telegram',to:OWNER,message,idempotencyKey:'procurator-webbench:'+key});
 let running=null,stop=false;
 // 0.52.1: model use of the case that is running: its own conversation and the browser-task worker conversations it starts.
 // 0.52.3 (dry run 2bec6174: both cases ended with no cost): the count lived in this function's own variables. The gateway runs
 // the plugin's register more than once and keeps ONE hook per registrationId, so the /webbench command that started the count
 // and the hook that added to it could be two different copies, and the hook's copy never had a case. The count now lives in one
 // place for the whole gateway process (as the background-task state does), whichever copy starts it or adds to it.
 const usage=caseUsage();
 try{api.on?.('llm_output',(event,ctx)=>{try{usage.add(event,ctx);}catch{}},{registrationId:'procurator-webbench-usage'});}catch{}
 api.registerCommand({name:'webbench',description:'Web test battery: /webbench [quick|full] [cloud|home|both] [C01 C05…] | list | last | stop',channels:['telegram'],requireAuth:true,acceptsArgs:true,
  async handler(ctx){try{
   ownerContext(ctx);
   const a=(ctx.args||'').trim().toLowerCase();
   if(a==='help'||a==='?')return {text:HELP};
   if(a==='pilot list'||a==='list pilot'){const r=await call('bench_list',{set:'pilot'},true);
    return {text:'Live pilot cases (cloud browser, or your home browser in a test profile of its own; tasks that change something stop at the approval step, which is recorded):\n'+r.cases.map(c=>`${c.id} ${c.site} · ${c.kind==='write'?'changes something':'reads'}`).join('\n')};}
   if(a==='list'){const r=await call('bench_list',{},true);
    return {text:'Web test cases ('+r.set+'):\n'+r.cases.map(c=>`${c.id} ${c.name.slice(4)} · ${c.site} · ${c.lanes==='none'?'no browser':c.lanes} · ${c.suites.includes('quick')?'quick+full':'full'}`).join('\n')};}
   if(a==='last'||a==='report')return {text:(await call('bench_report',{},true)).text};
   if(a==='stop'){stop=true;const r=await call('bench_stop',{},true);return {text:r.stopped?`Web test ${r.run} stopped; its browsers are closed. /webbench last shows what finished.`:r.note};}
   if(!gateway)return {text:'The web test runner is not available on this gateway.'};
   if(running)return {text:'A web test is already running (/webbench stop ends it).'};
   const opts=parseBench(a);if(opts.error)return {text:opts.error};
   const run=await call('bench_start',opts,true);
   stop=false;
   running=runBench(call,gateway,notify,run,{shouldStop:()=>stop,usage}).catch(e=>notify('Web test '+run.run+' failed: '+String(e?.message||e).slice(0,200),run.run+':crash').catch(()=>{})).finally(()=>{running=null;});
   const browsers=run.machine?'your '+run.machine:{cloud:'the cloud browser',home:'your home browser',both:'the cloud browser and your home browser'}[run.lanes];
   if(run.set==='pilot')return {text:`Live pilot ${run.run} started: ${run.plan.length} case${run.plan.length===1?'':'s'} on ${browsers}, at most 50 steps and 20 min each (${run.estimated_minutes} min at the very most).${run.notes?.length?' '+run.notes.join(' '):''}\nOne line per case comes here, then the report. The lines say what happened, not whether the task was done right: you grade first. Reading starts under this command; a task that changes something works up to the approval step, and that card is recorded for you, never sent. Nothing is submitted, subscribed or bought. Don't use the assistant's browser meanwhile. /webbench stop ends it; /webbench pilot rest carries on later.`};
   return {text:`Web test ${run.run} started: ${run.plan.length} runs (${[...new Set(run.plan.map(p=>p.case))].join(', ')}) on ${browsers}, about ${run.estimated_minutes} min at most.${run.notes?.length?' '+run.notes.join(' '):''}\nOne line per case comes here, then the full report. Read-only research is approved by this command; nothing is booked, bought or submitted. Don't use the assistant's browser meanwhile. /webbench stop ends it.`};
  }catch(e){return {text:String(e?.message||e)};}}});
}
