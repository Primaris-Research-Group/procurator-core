// Usage meter (Nov 5 2026, from Muse's usage meter). Counts model tokens per day from the gateway's
// llm_output hook, split by where the work came from (their chat, mission sessions, phone calls, other).
// Best effort: if this OpenClaw build does not report usage on that hook, /meter says so plainly.
import fs from 'node:fs';
import path from 'node:path';
import {readJson,writeJson} from './preferences.mjs';
import {taskFor} from './taskbind.mjs';

const TZ='America/New_York';
const day=t=>new Intl.DateTimeFormat('en-CA',{timeZone:TZ,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(t));
const num=v=>Number.isFinite(v)&&v>=0?v:0;

export function readUsage(u){
 if(!u||typeof u!=='object')return null;
 const input=num(u.input??u.input_tokens??u.inputTokens??u.prompt_tokens),output=num(u.output??u.output_tokens??u.outputTokens??u.completion_tokens);
 const cacheRead=num(u.cacheRead??u.cache_read_input_tokens??u.cacheReadTokens),cacheWrite=num(u.cacheWrite??u.cache_creation_input_tokens??u.cacheWriteTokens);
 const cost=num(u.cost?.total??u.costUsd??u.cost_usd);
 if(!input&&!output&&!cacheRead&&!cacheWrite)return null;
 return {input,output,cacheRead,cacheWrite,cost};
}
// 0.51.7 (token economy): the gateway sends no cost for some models (GPT-6.1 Terra: every chat turn showed $0.000). The meter
// then estimates it from the list prices in model-catalog.json, kept apart from reported cost (est) and marked in /meter.
// Cached reads and cache writes are priced as multiples of input, per provider, from model-catalog.json's cache_pricing
// (0.56.0, checked against the consoles: OpenAI reads 5% and writes 125%; Anthropic reads 10% and writes 125%). Before 0.56.0
// reads were 10% and OpenAI writes 100%, and OpenAI's cache writes were most of its bill (Terra: $200.58 of $311.70 in 30 days).
// Only the meter and the dashboard use estimates: task and packet budgets still count what the gateway reports.
// 0.57.5: Haiku 5.5 costs 5x for a model call whose prompt is over 100K tokens (price_long, long_over in model-catalog.json).
let PRICES=null,CACHE=null,LONG=null,READS=null;
export function priceOf(model,catalog=null){
 if(!PRICES||catalog){PRICES=new Map();LONG=new Map();READS=new Map();CACHE=null;try{const c=catalog||JSON.parse(fs.readFileSync(new URL('./model-catalog.json',import.meta.url),'utf8'));
  for(const group of [c.presets,c.agent_models])for(const v of Object.values(group||{}))if(v?.ref&&Array.isArray(v.price)&&v.price.length===2){PRICES.set(v.ref,v.price);PRICES.set(v.ref.split('/').pop(),v.price);
   if(v.cache_read>0&&v.cache_read<=1)for(const k of [v.ref,v.ref.split('/').pop()])READS.set(k,v.cache_read);      // 0.59.17: the model's own
   if(Array.isArray(v.price_long)&&v.price_long.length===2&&v.long_over>0)for(const k of [v.ref,v.ref.split('/').pop()])LONG.set(k,{over:v.long_over,price:v.price_long});}
  if(c.cache_pricing&&typeof c.cache_pricing==='object')CACHE=c.cache_pricing;}catch{}}
 const m=String(model||'');return PRICES.get(m)||PRICES.get(m.split('/').pop())||null;
}
export function providerOf(model){
 const m=String(model||'').toLowerCase(),pre=m.includes('/')?m.split('/')[0]:'';
 if(['openai','anthropic','google'].includes(pre))return pre;
 return /claude/.test(m)?'anthropic':/^(gpt|o\d)|gpt-/.test(m)?'openai':/gemini/.test(m)?'google':'default';
}
export function cacheRates(model){
 priceOf(model);const c=CACHE||{},d={read:0.1,write:1,...(c.default||{})},p=c[providerOf(model)]||{};
 const ok=v=>Number.isFinite(v)&&v>=0&&v<=4;
 const m=String(model||''),own=READS?.get(m)??READS?.get(m.split('/').pop());
 return {read:own??(ok(p.read)?p.read:d.read),write:ok(p.write)?p.write:d.write};
}
export function longPrice(model){priceOf(model);const m=String(model||'');return LONG?.get(m)||LONG?.get(m.split('/').pop())||null;}
export function estimateCost(u,model){
 if(!u||u.cost>0)return 0;let p=priceOf(model);if(!p)return 0;
 const l=longPrice(model);if(l&&(u.input+u.cacheRead+u.cacheWrite)/Math.max(1,u.calls||1)>l.over)p=l.price;
 const r=cacheRates(model);
 return (u.input*p[0]+u.cacheRead*p[0]*r.read+u.cacheWrite*p[0]*r.write+u.output*p[1])/1e6;
}
// 0.51.7: how many model calls one reply took, and which tools it used (agent_end). A reply re-sends the whole conversation on
// every model call, so calls per reply is what decides its size. Tool Search control calls (search, describe) counted apart.
const SEARCH=new Set(['tool_search','tool_describe','tool_call','dispatch_action','tool_search_code']);
const partsOf=m=>Array.isArray(m?.content)?m.content:[];
const isResult=p=>p&&/^(tool_result|toolResult|function_call_output)$/.test(p.type);
export function turnCalls(event){
 const ms=Array.isArray(event?.messages)?event.messages:[];
 let start=-1;
 for(let i=ms.length-1;i>=0;i--){const m=ms[i];if(m?.role==='user'&&!(partsOf(m).length&&partsOf(m).every(isResult))){start=i;break;}}
 if(start<0)return null;
 let calls=0,searches=0;const tools=[],per=[];
 for(const m of ms.slice(start+1)){
  if(m?.role!=='assistant')continue;calls++;
  const u=readUsage(m.usage);if(u)per.push(u.input+u.cacheRead+u.cacheWrite);
  const names=[...partsOf(m).filter(p=>p&&/^(toolCall|tool_use|function_call)$/.test(p.type)).map(p=>p.name||p.toolName),
   ...(Array.isArray(m.toolCalls)?m.toolCalls.map(t=>t?.name||t?.function?.name):[])].filter(Boolean).map(String);
  for(const n of names){if(SEARCH.has(n))searches++;else if(!tools.includes(n))tools.push(n);}
 }
 return calls?{calls,searches,tools:tools.slice(0,8),per:per.slice(0,20)}:null;
}
const ZERO=()=>({calls:0,input:0,output:0,cacheRead:0,cacheWrite:0,cost:0});
const FIELDS=['calls','input','output','cacheRead','cacheWrite','cost','est','turns','model_calls','searches'];
// 0.56.0: background tasks, browser-task conversations and the test runs are their own sources (they were all "chat").
export const SOURCE_NAMES={chat:'Your chat',tasks:'Background tasks',browser:'Browser tasks',missions:'Packet work',phone:'Phone calls',tests:'Tests and pilots',composer:'Packet Composer',other:'Other'};
export function source(ctx){
 const k=String(ctx?.sessionKey||''),a=String(ctx?.agentId||'');
 if(a==='phone'||/:phone:/.test(k))return 'phone';
 if(/mission/.test(String(ctx?.contextKey||''))||/mission/.test(k))return 'missions';
 if(/:deepwork-/.test(k))return 'tasks';
 if(/:webtask-/.test(k))return 'browser';
 if(/:webbench-/.test(k))return 'tests';
 if(a==='main')return 'chat';
 return 'other';
}
// The model's short name for the per-model buckets (the gateway reports either "gpt-6.1-terra" or "openai/gpt-6.1-terra").
export const modelKey=m=>String(m||'').split('/').pop().replace(/[^A-Za-z0-9._-]/g,'').slice(0,60);
// Packet (mission) slug from a work-session context key such as procurator-mission:bg:1762440000000 (Nov 6).
export function missionOf(ctx){
 const text=String(ctx?.contextKey||'')+' '+String(ctx?.sessionKey||'');
 const m=/(?:procurator-|procurator-)mission:([a-z0-9-]{2,24})(?::|\s|$)/.exec(text)||/agent:main:mission-([a-z0-9-]{2,24})(?:\s|$)/.exec(text);
 return m?m[1]:null;
}

export class UsageMeter{
 constructor(directory,now=()=>Date.now()){this.file=path.join(directory,'usage.json');this.now=now;}
 read(){const d=readJson(this.file,()=>({version:1,days:{}}),400000);if(d.version!==1||typeof d.days!=='object')throw new Error('Usage storage needs operator inspection.');return d;}
 add(usage,src='other',model='',mission=null,key=null){
  const u=readUsage(usage);if(!u)return false;
  const est=estimateCost(u,model);
  const d=this.read(),dk=day(this.now()),t=d.days[dk]??={total:ZERO(),by:{}};
  const buckets=[t.total,t.by[src]??=ZERO()];
  if(mission&&/^[a-z0-9-]{2,24}$/.test(mission)){t.by_mission??={};buckets.push(t.by_mission[mission]??=ZERO());}
  // 0.56.0: one bucket per model and day (before, the whole day was shown under the day's last model).
  const mk=modelKey(model);if(mk){t.by_model??={};buckets.push(t.by_model[mk]??=ZERO());
   // 0.58.1: the same per model AND source, so /meter cache can say which kind of session sends input the cache does not serve
   // (Dec 3, OpenAI console: 21% of GPT-6.2 Sol's input was billed uncached, 0.5% of Terra's, and no page says from which sessions).
   t.by_model_src??={};buckets.push(t.by_model_src[mk+'|'+src]??=ZERO());}
  for(const bucket of buckets){bucket.calls++;for(const f of ['input','output','cacheRead','cacheWrite','cost'])bucket[f]+=u[f];if(est)bucket.est=(bucket.est||0)+est;}
  if(model)t.model=String(model).slice(0,60);
  if(key)this.note(d,key,src,{model:String(model||'').slice(0,40),tokens_in:u.input+u.cacheRead+u.cacheWrite,from_cache:u.cacheRead,out:u.output,cost:u.cost||est,estimated:!u.cost&&est>0});
  this.trim(d);writeJson(this.file,d);return {...u,est};
 }
 // 0.51.7: one reply's model calls and tools (from agent_end), added to the day and to the reply's line in /meter turns.
 addTurn(info,src='other',key=null){
  if(!info?.calls)return false;
  const d=this.read(),dk=day(this.now()),t=d.days[dk]??={total:ZERO(),by:{}};
  for(const bucket of [t.total,t.by[src]??=ZERO()]){bucket.turns=(bucket.turns||0)+1;bucket.model_calls=(bucket.model_calls||0)+info.calls;bucket.searches=(bucket.searches||0)+(info.searches||0);}
  if(key)this.note(d,key,src,{calls:info.calls,searches:info.searches||0,tools:info.tools||[],per_call:info.per||[]});
  this.trim(d);writeJson(this.file,d);return true;
 }
 // The last 40 replies, one line each; the token and the call halves arrive from two hooks in either order.
 note(d,key,src,patch){
  const r=d.recent??=[];const k=String(key).slice(0,80),t=this.now();
  let e=r.find(x=>x.key===k&&t-x.at<600000);
  if(!e){e={key:k,at:t,src};r.push(e);}
  Object.assign(e,patch);
  while(r.length>40)r.shift();
 }
 recent(n=12){return (this.read().recent||[]).slice(-n);}
 // A finished build's agent usage (reported by the builder), kept apart from model replies (Nov 6).
 addBuild(cost,mission=null){
  const c=num(cost);if(!c)return false;
  const d=this.read(),key=day(this.now()),t=d.days[key]??={total:ZERO(),by:{}};
  const b=t.builds??={count:0,cost:0};b.count++;b.cost+=c;
  if(mission&&/^[a-z0-9-]{2,24}$/.test(mission)){t.by_mission??={};const m=t.by_mission[mission]??=ZERO();m.cost+=c;}
  this.trim(d);writeJson(this.file,d);return true;
 }
 trim(d){const keys=Object.keys(d.days).sort();for(const k of keys.slice(0,Math.max(0,keys.length-120)))delete d.days[k];
  // 0.58.1: the model-and-source split is a diagnostic; 30 days of it are kept (the file is read whole on every model reply)
  for(const k of keys.slice(0,Math.max(0,keys.length-30)))if(d.days[k])delete d.days[k].by_model_src;}
 // 0.58.1: input by model for /meter cache: what was read from cache, written to it, or neither, and the same by source where recorded.
 cache(days=7){
  const d=this.read(),keys=Object.keys(d.days).sort().slice(-days);
  const add=(into,name,v)=>{const a=into[name]??=ZERO();for(const f of ['calls','input','output','cacheRead','cacheWrite'])a[f]+=v?.[f]||0;};
  const models={},sources={};let since=null;
  for(const key of keys){
   for(const [m,v] of Object.entries(d.days[key].by_model||{}))add(models,m,v);
   const split=d.days[key].by_model_src;if(split&&!since)since=key;
   for(const [ms,v] of Object.entries(split||{})){const i=ms.lastIndexOf('|');add(sources[ms.slice(0,i)]??={},ms.slice(i+1),v);}
  }
  return {days:keys.length,models,sources,since};
 }
 summary(days=7){
  const d=this.read(),keys=Object.keys(d.days).sort().slice(-days);
  if(!keys.length)return null;
  const sum=(list)=>list.reduce((a,b)=>{for(const f of FIELDS)a[f]+=b?.[f]||0;return a;},Object.fromEntries(FIELDS.map(f=>[f,0])));
  const today=d.days[day(this.now())];
  const by={};for(const k of keys)for(const [s,v] of Object.entries(d.days[k].by||{}))by[s]=sum([by[s],v]);
  const byMission={};for(const k of keys)for(const [s,v] of Object.entries(d.days[k].by_mission||{}))byMission[s]=sum([byMission[s],v]);
  const builds=keys.reduce((a,k)=>{const b=d.days[k].builds;return b?{count:a.count+(b.count||0),cost:a.cost+(b.cost||0)}:a;},{count:0,cost:0});
  return {today:today?.total||null,period:sum(keys.map(k=>d.days[k].total)),by,by_mission:byMission,builds,days:keys.length,model:d.days[keys.at(-1)].model};
 }
}

const k=n=>n>=1e6?(n/1e6).toFixed(2)+'M':n>=1e3?Math.round(n/1e3)+'k':String(n);
export function usageText(s,composer=null,extra=[]){
 if(!s&&composer?.calls)return `Assistant usage: the gateway meter has nothing yet.\n• Packet Composer: ${composer.calls} model repl${composer.calls===1?'y':'ies'} · about $${composer.cost.toFixed(2)}\n\nFull dashboard: /panel`;
 if(!s)return 'No usage recorded yet. The meter counts from the first model reply after this deploy; if it stays empty, this OpenClaw version does not report usage to plugins (its own /status shows the current session).';
 const money=t=>{const c=(t.cost||0)+(t.est||0);return c?` · about $${c.toFixed(2)}${t.est?'*':''}`:'';};
 const per=t=>t.turns?` · ${(t.model_calls/t.turns).toFixed(1)} model calls per reply${t.searches?` (${t.searches} tool searches)`:''}`:'';
 const line=t=>t?`${t.calls} model repl${t.calls===1?'y':'ies'} · ${k(t.input+t.cacheRead+t.cacheWrite)} tokens in (${k(t.cacheRead)} from cache) · ${k(t.output)} out`+money(t)+per(t):'nothing yet';
 const names={...SOURCE_NAMES,missions:'Mission work sessions',phone:'Phone calls (summaries)'};
 const missions=Object.entries(s.by_mission||{}).sort((a,b)=>b[1].cost-a[1].cost).slice(0,8);
 return ['Assistant usage (Eastern days):','Today: '+line(s.today),`Last ${s.days} day${s.days===1?'':'s'}: `+line(s.period),'',
  ...Object.entries(s.by).sort((a,b)=>(b[1].input+b[1].output)-(a[1].input+a[1].output)).map(([n,t])=>'• '+(names[n]||n)+': '+line(t)),
  ...(missions.length?['','By packet:',...missions.map(([n,t])=>'• '+n+': '+line(t))]:[]),
  ...(composer?.calls?[`• Packet Composer: ${composer.calls} model repl${composer.calls===1?'y':'ies'} · about $${composer.cost.toFixed(2)} (broker-side; included on the Usage tab)`]:[]),
  ...(s.builds?.count?['',`Builds: ${s.builds.count}, about $${s.builds.cost.toFixed(2)} of coding-agent usage`]:[]),
  ...(extra||[]),
  ...(s.model?['','Model: '+s.model]:[]),...(s.period.est?['','* estimated from list prices (model-catalog.json): the gateway reports no cost for that model. Billing: the provider\'s console.']:s.period.cost?[]:['','Cost is not reported by the gateway; check the provider\'s console for billing.']),
  '','Each reply, call by call: /meter turns',
  '','Full dashboard: /panel'].join('\n');
}

// 0.58.1: /meter cache. One line a model (largest first), then its sources. "Not cached" is input billed at the full input price.
export function cacheText(s){
 const rows=Object.entries(s?.models||{}).filter(([,t])=>t.calls&&t.input+t.cacheRead+t.cacheWrite>0).sort((a,b)=>(b[1].input+b[1].cacheRead+b[1].cacheWrite)-(a[1].input+a[1].cacheRead+a[1].cacheWrite));
 if(!rows.length)return 'No model calls recorded for those days. The meter counts from the first model reply after a deploy.';
 const per=(n,calls)=>k(Math.round(n/Math.max(1,calls)));
 const line=t=>{const all=t.input+t.cacheRead+t.cacheWrite,first=t.input+t.cacheWrite;
  return `${t.calls} call${t.calls===1?'':'s'} · ${per(all,t.calls)} in a call: ${per(t.cacheRead,t.calls)} from cache, ${per(t.cacheWrite,t.calls)} written, ${per(t.input,t.calls)} not cached (${all?Math.round(100*t.input/all):0}%)`+(first?` · read back ${(t.cacheRead/first).toFixed(1)}x`:'');};
 const out=[`Prompt cache by model, last ${s.days} day${s.days===1?'':'s'} (input tokens a model call, Eastern days):`];
 for(const [m,t] of rows.slice(0,8)){
  out.push('• '+m+': '+line(t));
  for(const [src,v] of Object.entries(s.sources?.[m]||{}).filter(([,v])=>v.calls).sort((a,b)=>b[1].input-a[1].input).slice(0,5))out.push('   – '+(SOURCE_NAMES[src]||src)+': '+line(v));
 }
 out.push('','"Not cached" is billed at the full input price; "written" at the cache-write price (more than input); "from cache" at a small fraction. "Read back" is how often a token, once sent, was read from cache later: low means short sessions or input the cache cannot reuse.',
  s.since?`The split by source is recorded since ${s.since}.`:'The split by source starts with the first model reply after this release (web 0.58.1).','The provider\'s console is the bill.');
 return out.join('\n');
}

const hm=t=>new Intl.DateTimeFormat('en-US',{timeZone:TZ,hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(t));
export function turnsText(rows){
 if(!rows?.length)return 'No replies recorded since this deploy.';
 const names={chat:'chat',missions:'packet',phone:'phone',other:'other',tasks:'task',browser:'browser task',tests:'test'};
 return ['Recent replies (newest last): model calls · tokens in (from cache) · out · tools',...rows.map(r=>{
  const calls=r.calls?`${r.calls} call${r.calls===1?'':'s'}${r.searches?` (${r.searches} tool search${r.searches===1?'':'es'})`:''}`:'calls ?';
  const toks=r.tokens_in!=null?`${k(r.tokens_in)} in (${k(r.from_cache||0)} cached) · ${k(r.out||0)} out`+(r.cost?` · $${r.cost.toFixed(3)}${r.estimated?'*':''}`:''):'tokens ?';
  const per=r.per_call?.length>1?` [per call: ${r.per_call.map(k).join(', ')}]`:'';
  return `• ${hm(r.at)} ${names[r.src]||r.src}: ${calls} · ${toks}${r.tools?.length?' · '+r.tools.join(', '):''}${per}`;}),
  ...(rows.some(r=>r.estimated)?['* estimated from list prices']:[])].join('\n');
}
export function registerUsage(api,meter,ownerContext,{call}={}){
 // call: broker(action,args,privileged). A packet work session's cost is also charged to that packet's budget (mission_spend).
 try{api.on?.('llm_output',(event,ctx)=>{try{
  const c={...ctx,contextKey:event?.contextKey??ctx?.contextKey,sessionKey:ctx?.sessionKey??event?.sessionKey};const src=source(c),mission=src==='missions'?missionOf(c):null;
  const u=meter.add(event?.usage??event?.lastAssistant?.usage??event?.message?.usage,src,event?.model??event?.lastAssistant?.model,mission,event?.runId??ctx?.runId??ctx?.sessionKey);
  if(u&&mission&&u.cost>0&&call)call('mission_spend',{mission,cost_usd:u.cost},true).catch(()=>{});
  // 0.49.0: a background task's sessions count toward its budget (deepwork.mjs spend; checked at the next session boundary).
  // hotfix 12: a model whose cost the gateway does not report (its verifier, a stand-in) is charged at list price, so a budget counts it too.
  if(u&&(u.cost>0||u.est>0))try{globalThis[Symbol.for('procurator.deepwork')]?.spend?.(c.sessionKey,u.cost>0?u.cost:u.est);}catch{}
  // Per-task model cost (0.17.0): replies in a conversation that is working a browser task are charged to that task.
  const task=u&&call?taskFor(c.sessionKey):null;
  // 0.56.0: an estimate (marked) where the gateway reports no cost, so the Usage tab's cost per completed task is not blank.
  if(task)call('task_cost',{id:task,cost_usd:Math.min(49,u.cost>0?Number(u.cost):Number(u.est)||0),estimated:!(u.cost>0)&&u.est>0,tokens:Math.min(4_999_999,Math.round(u.input+u.output+u.cacheRead+u.cacheWrite)),model:String(event?.model??'').slice(0,60)},true).catch(()=>{});
 }catch{}},{registrationId:'procurator-usage-meter'});}catch{}
 try{api.on?.('agent_end',(event,ctx)=>{try{const info=turnCalls(event);if(info)meter.addTurn(info,source(ctx),event?.runId??ctx?.runId??ctx?.sessionKey);}catch{}},{registrationId:'procurator-usage-turns'});}catch{}
 api.registerCommand({name:'meter',description:'How much the assistant has used (tokens, by chat / missions / calls): /meter, /meter 30, /meter turns (each recent reply: model calls, tokens, tools), or /meter cache (by model: read from cache, written, not cached)',channels:['telegram'],requireAuth:true,acceptsArgs:true,async handler(ctx){try{
  ownerContext(ctx);if(/^turns?$/i.test(String(ctx.args||'').trim()))return {text:turnsText(meter.recent(12))};
  // 0.58.1: /meter cache [days]
  const cm=/^cache(?:\s+(\d{1,3}))?$/i.exec(String(ctx.args||'').trim());if(cm){const cd=Number(cm[1]||7);return {text:cacheText(meter.cache(cd>=1&&cd<=120?cd:7))};}
  let n=Number((ctx.args||'').trim()||7);n=Number.isInteger(n)&&n>=1&&n<=120?n:7;
  // 0.24.3 ($13-01): the Packet Composer calls the model from the broker, outside this meter; add its spend like the Usage tab does.
  let comp=null;if(call)try{const d=(await call('composer_daily',{days:n},true))?.days||{};const v=Object.values(d);if(v.length)comp={calls:v.reduce((a,x)=>a+(x.calls||0),0),cost:v.reduce((a,x)=>a+(x.cost||0),0)};}catch{}
  // 0.50.2: Google Search is called from the broker too (its own ledger; charged to the Gemini key's project).
  const extra=[];if(call)try{const g=await call('gsearch_status',{days:n},true);if(g?.calls)extra.push(`• Google Search: ${g.calls} request${g.calls===1?'':'s'}, ${g.searches} search${g.searches===1?'':'es'} · about $${Number(g.cost_usd||0).toFixed(2)} (broker-side; Gemini key)`);}catch{}
  return {text:usageText(meter.summary(n),comp,extra)};
 }catch(e){return {text:String(e?.message||e)};}}});
}
