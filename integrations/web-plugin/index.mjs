import {ownerId} from './owner-config.mjs';
import {definePluginEntry} from 'openclaw/plugin-sdk/plugin-entry';
import {callGatewayFromCli} from 'openclaw/plugin-sdk/gateway-runtime';
import {chatRunner} from './directrun.mjs';
import {registerRecall} from './recall.mjs';
import {registerConversations} from './conversations.mjs';   // v0.4.0 MA-01
import {withInventory,registerSupport,dashboardUrl} from './support.mjs';
import {registerWeb,ownerContext,broker,LATE} from './register.mjs';
import {Workflows,registerWorkflows} from './workflow.mjs';
import {OwnerProfile,registerProfile} from './profile.mjs';
import {Welcome,registerWelcome} from './welcome.mjs';
import {registerProjectSources} from './project-sources.mjs';
import {registerNews} from './news.mjs';
import {registerCapabilities} from './capabilities.mjs';
import {OwnerPreferences,registerPreferences} from './preferences.mjs';
import {MorningBrief,registerBrief,Reminders,registerReminders} from './brief.mjs';
import {registerMissions} from './missions.mjs';
import {registerActivity,mailBroker} from './activity.mjs';
import {UsageMeter,registerUsage} from './usage.mjs';
import {registerSitePolicy,registerSigninWake} from './sites.mjs';
import {registerRoutines} from './routines.mjs';
import {registerSetup} from './setup.mjs';
import {registerFollowups} from './followup.mjs';
import {registerRemindCheck} from './remindcheck.mjs';
import {registerStop,currentTurn} from './stop.mjs';
import {registerDeliveryGuard} from './delivery.mjs';
import {registerQuietEnd,QuietEnd} from './quietend.mjs';
import {SPEED as TASK_SPEED} from './tasks.mjs';
import {registerCalculators} from './calculators.mjs';
import {registerEvidence} from './evidence.mjs';
import {ADDONS} from './addons.mjs';   // 0.46.1: add-ons present on this box (generated)
import {ModelSwitch,registerModelSwitch,PRESETS,currentModel} from './models.mjs';
import {packetRunner} from './missions.mjs';
import {registerDashboard} from './dashboard.mjs';
import {registerDocRead} from './docread.mjs';
import {createMemoryFolders} from './memory-folders.mjs';
import {registerWebExtras} from './webextras.mjs';
import {registerWebBench} from './webbench.mjs';
import {registerHealth,usedHealthTools} from './health.mjs';
import {withConnectorGate} from './connector-gate.mjs';
import {withToolScope,WORKER_TOOLS} from './toolscope.mjs';
import {registerConnectors,registerMcpRun,registerRemoteConnector,registerSync} from './connectors.mjs';
import {registerUrgentCare} from './urgent.mjs';
import {registerLookups} from './lookups.mjs';
import {registerSlack} from './slack.mjs';
import {registerSocial} from './social.mjs';
import {registerHome} from './home.mjs';
import {registerLibrary} from './library.mjs';
import {registerChatFile} from './chatfile.mjs';
import {registerLibraryAutosave} from './library-autosave.mjs';
import {registerAccounts} from './accounts.mjs';
import {registerCoach} from './coach.mjs';
import {DeepWork,TurnClock,withTurnClock,withSteer,registerDeepWork,brokerStore} from './deepwork.mjs';
import {Takeover,withTakeover,registerTakeover} from './takeover.mjs';
import {TURN_NOTE} from './capabilities.mjs';
import {withWorkHolder} from './workholder.mjs';
import {AgentsSide,registerAgents} from './agents.mjs';
import {registerQuality,markSystemText,isSystemText} from './quality.mjs';
import {registerGoogleSearch} from './gsearch.mjs';
import {registerResearch} from './research.mjs';
import {registerHandover} from './handover.mjs';
import {registerHeavy} from './heavy.mjs';
import {registerWorkGuard} from './workguard.mjs';
import {registerQuick} from './quickcmd.mjs';
import {registerFormatted} from './formatted.mjs';
import {registerTurnBlocks} from './turnblocks.mjs';
import {withCommandLines} from './cmdlines.mjs';
import {TurnBudget,withTurnBudget,registerEconomy} from './economy.mjs';
import {TurnErrors,registerTurnFail} from './turnfail.mjs';
import {ToolErrors,withReasons} from './toolfail.mjs';
import {withOwnerWordTools} from './ownerword.mjs';
import {Progress,Assign,registerAssign} from './assign.mjs';
import {ReadOn,registerReadOn} from './readon.mjs';
import {sessionKind} from './recall.mjs';
import {withLanguage,sendInLanguage,keep} from './i18n.mjs';
import {registerLanguage} from './lang.mjs';
export default definePluginEntry({id:'procurator-web',name:'PROCURATOR Web and Administrative Workflows',description:'Private workflow checkpoints, bounded owner-approved browser tasks and exact final-action approvals.',register(api){
 // 0.20.0: record every tool and command this plugin registers, for the manual (support.mjs).
 // 0.25.0: every tool passes the connector gate (declared in a manifest; outbound tools checked for health details).
 // 0.41.0: a session gets the tools it can use (toolscope.mjs): the browser-task worker gets its twelve, not two hundred.
 // Innermost, so the gate, the turn clock and the manual's inventory above it see every tool as it was registered.
 // 0.47.0: a background task's browser calls say which task asks (workholder.mjs), so the broker can hold the browser for it.
 // 0.59.23: a tool step that fails always carries a reason, says to pass it on, and is kept for /errors (toolfail.mjs). Innermost of all,
 // so it sees each tool's own answer before any other wrapper.
 const toolErrors=new ToolErrors('/home/node/.openclaw/procurator-admin');
 api=withReasons(api,{errors:toolErrors});
 api=withWorkHolder(api,{title:h=>globalThis[Symbol.for('procurator.deepwork')]?.titleOf(h)});
 api=withOwnerWordTools(api);   // 0.59.23: web_browser_prepare and web_browser_review carry the owner's own recent words (ownerword.mjs; /cards word)
 const narrowed=new Set();
 api=withToolScope(api,{stats:(ctx,_name,ok)=>{if(!ok&&!narrowed.has(ctx.sessionKey)){narrowed.add(ctx.sessionKey);if(narrowed.size>500)narrowed.clear();console.log('[procurator-web] tool scope: '+ctx.sessionKey+' gets the '+WORKER_TOOLS.size+' browser-task tools only');}}});
 api=withConnectorGate(api,{plugin:'procurator-web'});
 // 0.39.0: the turn clock behind the background-work hand-off reminder (deepwork.mjs). One per process.
 const CLOCK=Symbol.for('procurator.deepwork.clock');const clock=globalThis[CLOCK]||(globalThis[CLOCK]=new TurnClock());
 api=withTurnClock(api,clock);
 // 0.58.2: limits on one turn of the owner's chat (economy.mjs): over the soft limit its tools refuse, at the hard limit the turn is stopped.
 const BUDGET=Symbol.for('procurator.turnBudget');const budget=globalThis[BUDGET]||(globalThis[BUDGET]=new TurnBudget('/home/node/.openclaw/procurator-admin'));
 api=withTurnBudget(api,budget);
 // 0.59.10: the owner's change to a running task reaches it in its next tool result (deepwork.mjs withSteer); the steps of a chat
 // reply are counted for a takeover (takeover.mjs).
 api=withSteer(api,()=>globalThis[Symbol.for('procurator.deepwork')]);
 const TAKEOVER=Symbol.for('procurator.takeover');const takeover=globalThis[TAKEOVER]||(globalThis[TAKEOVER]=new Takeover('/home/node/.openclaw/procurator-admin'));
 api=withTakeover(api,takeover);
 const inventory=withInventory(api);api=inventory.api;
 // 0.56.1 r10 (B6): several commands in one message run one by one (cmdlines.mjs).
 api=withCommandLines(api);
 // 0.58.7: the owner's language (i18n.mjs): every command's reply, and every message this plugin sends the owner, is put into it.
 const restOf=async(original,text)=>(await broker('language_rest',{original,text},true))?.text;
 api=withLanguage(api,{rest:restOf});
 registerWeb(api);registerWorkflows(api,new Workflows('/home/node/.openclaw/procurator-admin'));
 registerLanguage(api,{call:broker,ownerContext});   // 0.58.7: /language, /idioma, and the reply-language line
 const ownerProfile=new OwnerProfile('/home/node/.openclaw/procurator-admin');
 registerProfile(api,ownerProfile,ownerContext);
 registerWelcome(api,new Welcome('/home/node/.openclaw/procurator-admin',ownerProfile),ownerContext);   // 0.30.0: first-run interview, name + pronouns
 registerProjectSources(api,broker,ownerContext);
 // Whole Drive files and Gmail attachments in pages (Nov 6): docs_get stops at 64 KB and drive_get gives only metadata.
 const docReader=registerDocRead(api,broker);
 // 0.50.0: pre-indexed Drive folders (memory-folders.mjs): once a night, new or changed files are read into memory as dated snapshots.
 try{createMemoryFolders({call:broker,run:docReader.run,reader:docReader}).start();}catch(e){console.warn('[procurator-web] memory folders not started: '+(e?.message||e));}
 registerNews(api);registerCalculators(api);registerEvidence(api);
 // 0.25.0: places_search and npi_lookup (verified business and clinician listings before a call or booking).
 registerLookups(api,broker);
 registerSlack(api,broker);   // slack_read: the owner's Slack, read only, for the main assistant only
 registerSocial(api,broker,ownerContext);   // 0.27.0: public posts (/postsend), media, connections, inbound events
 registerHome(api,broker,ownerContext);     // 0.28.0: home policy (/homeapprove, /homeoff, /homegrant), devices, /livereveal
 registerAccounts(api,broker,ownerContext);  // 0.29.0: Apple account tools (calendar_apple_*, contacts_apple_search, accounts_list)
 registerLibraryAutosave(api,broker);  // 0.33.0: every file the owner sends in Telegram is saved to the library
 registerLibrary(api,broker,ownerContext);  // 0.28.0: reference library the owner uploads (library_*), pinned project context
 // 0.52.2: LIVE STATUS, MISSIONS, MEMORY and BACKGROUND TASKS are in a conversation once, and again when they change or a
 // compaction removed them (turnblocks.mjs). Registered before the modules that add those blocks.
 registerTurnBlocks(api);
 registerCapabilities(api,broker,undefined,ownerContext);
 registerPreferences(api,new OwnerPreferences('/home/node/.openclaw/procurator-admin'),ownerContext);
 const brief=new MorningBrief('/home/node/.openclaw/procurator-admin',api);
 registerBrief(api,brief,ownerContext);
 const reminders=new Reminders('/home/node/.openclaw/procurator-admin',brief);registerReminders(api,reminders);
 const gateway=sendInLanguage((method,params,timeoutMs=30000)=>callGatewayFromCli(method,{json:true,timeout:String(timeoutMs)},params,{progress:false}),{rest:restOf});
 // 0.19.2: brief, reminders, mission and sign-in wakes run the assistant directly in their conversation (see directrun.mjs).
 // 0.49.1: text PROCURATOR itself puts into the owner's conversation (brief, reminders, packet and sign-in wakes) is marked,
 // so routing in code (quality.mjs) never takes it for a request the owner typed.
 const chat0=chatRunner(gateway);const chat=(text,opts)=>{markSystemText(text);return chat0(text,opts);};brief.runner=chat;
 {const wake0=brief.wake.bind(brief);brief.wake=(text,...rest)=>{markSystemText(text);return wake0(text,...rest);};}
 LATE.wake=(text,key,reason)=>brief.wake(text,key,reason);      // 0.59.22: an approval that came after the card's 10 minutes brings a fresh card
 // 0.39.0: background work (/jobs). Heavy multi-source requests run as durable tasks in bounded, checkpointed work sessions
 // instead of one chat turn that dies at the time limit. One DeepWork per process: a re-registration reuses it, because the work
 // sessions in flight belong to it. 0.47.0: the work engine; task records in the broker's store (work.py), one pool of work
 // sessions shared with the task packets, and the browser held by the task that opened it.
 const DW=Symbol.for('procurator.deepwork');const dw=globalThis[DW]||(globalThis[DW]=new DeepWork('/home/node/.openclaw/procurator-admin/deepwork',{store:brokerStore(broker)}));
 // Phase 3 (Nov 6): a packet with its own model (Model: opus, /mission model, dashboard) runs in its own session; their chat keeps the /ai model.
 registerMissions(api,broker,ownerContext,{wake:(text,key,reason)=>brief.wake(text,key,reason),mail:mailBroker,runAgent:packetRunner(gateway,PRESETS,broker,{engine:dw}),engine:dw,
  notify:message=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:'procurator-mission-model:'+Date.now()})});
 Object.assign(dw,{gateway,notify:(message,key)=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:key}),
  check:(text,tool)=>broker('health_taint_check',{tool,text:String(text||'').slice(0,60000),destination:null,audience:'self'})});
 // 0.49.0: agents. Tasks run under an agent the broker chooses and tunes (agent_profiles.py); this side resolves models, writes the
 // agent block of each session and publishes the tool-scope lookup every plugin's connector gate reads (fail closed).
 const agentsSide=new AgentsSide({call:broker,presets:PRESETS,chatRef:()=>dw.chatRef||'anthropic/claude-sonnet-5-5'}).publish();agentsSide.engine=dw;dw.agents=agentsSide;
 registerAgents(api,{side:agentsSide,call:broker,ownerContext});
 registerDeepWork(api,{dw,clock,ownerContext,exclude:usedHealthTools});
 // 0.49.1: answer quality (quality.mjs): routing in code, the finish gate, the gap-closing round, web_read, matter fact sheets and
 // deadline dates, and the answer bench (/routing, /matters, /matter, /weak, /grade, /answerbench).
 dw.gate=true;registerQuality(api,{dw,clock,call:broker,ownerContext});
 // 0.50.2: google_search (Google Search through Gemini grounding; broker google_search.py), its card line and /gsearch.
 registerGoogleSearch(api,{call:broker,ownerContext,dw,notify:(message,key)=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:key})});
 // 0.57.2: research reuse (research.mjs; broker research.py): the web_search trail and /research. Handover (handover.mjs; broker handover.py):
 // hand a task, a matter's research or a day of chat research to Claude, ChatGPT or Codex, and take their work back (/handover).
 registerResearch(api,{call:broker,ownerContext});
 registerHandover(api,{call:broker,ownerContext,dw});
 // 0.58.0: the heavy-research gate (heavy.mjs; broker heavy.py): research likely to cost more than the owner's limit does not start by itself;
 // PROCURATOR prepares a work-order pack for his own ChatGPT or Claude plan, takes the return file back, and checks and summarizes it (/heavy).
 registerHeavy(api,{dw,call:broker,ownerContext});
 // 0.58.5 hotfix 12: work guardrails (workguard.mjs; broker work_shape.py). Records a task opens are kept and moved by code, never retyped
 // by a model; a note is a pointer; a helper does not reread a kept record; each session is charged to the task's budget as it runs; a
 // task that reaches its budget delivers what it has. Registered after the heavy gate: its capture hook wraps the prep run's.
 registerWorkGuard(api,{dw,call:broker,ownerContext});
 // 0.51.7: "close the browser", "close all browsers", "what's running" as the whole message are answered in code, no model call (quickcmd.mjs; /quick off).
 registerQuick(api,{call:broker,ownerContext,dw,dir:'/home/node/.openclaw/procurator-admin'});
 // 0.59.8: a command pasted as formatted text (a copied code block) runs when it only shows or answers something; any other is answered
 // with "NOT RUN" and the plain line to send. Before, it went to the assistant, which said it had gone through (formatted.mjs).
 registerFormatted(api,{handlers:api.commandHandlers,owner:ownerId(),notify:(text,copy)=>broker('owner_message',{text,...(copy?{copy}:{})},true).then(r=>r?.sent===true)});
 registerSigninWake(broker,(text,key,reason)=>brief.wake(text,key,reason));
 // 0.51.15: after an approval (a browser action outside a task, a vault sign-in), the assistant is woken to report; if it stays silent,
 // one reminder, then PROCURATOR sends the owner the result line itself (followup.mjs).
 const FUP=Symbol.for('procurator.followup.pending');
 registerFollowups(api,broker,(text,key,reason)=>brief.wake(text,key,reason),{notify:(message,key)=>TASK_SPEED.notify?.(message,key),pending:globalThis[FUP]||(globalThis[FUP]=new Map())});
 // 0.56.1 r10c (F3, Dec 5): a reminder a reply only claimed is set for real, or the owner is told; /remind sets one without the model.
 registerRemindCheck(api,{reminders,brief,wake:(text,key,reason)=>brief.wake(text,key,reason),notify:(message,key)=>TASK_SPEED.notify?.(message,key),ownerContext});
 // 0.51.21: what the gateway's own /stop leaves running is said and cleaned up; /stopall; the chat's own turn in /jobs (stop.mjs).
 registerChatFile(api,broker,{notify:(message,key)=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:key})});   // 0.59.13: a file itself into the owner's chat
 registerStop(api,{call:broker,dw,ownerContext,gateway,notify:(message,key)=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:key})});
 // 0.59.2: an answer whose delivery the gateway could not confirm ("I couldn't confirm the reply reached Telegram", Dec 10, 14 and 23)
 // is sent again, once, with a heading; failed sends are logged with Telegram's reason (delivery.mjs).
 registerDeliveryGuard(api,{call:broker,keep,isSystemText,dir:'/home/node/.openclaw/procurator-admin',notify:(message,key)=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:key})});
 // 0.59.14: a reply that ends without words: the sign after a card and the gateway's "no final summary was produced" line are taken out of the chat (quietend.mjs).
 const QUIET=Symbol.for('procurator.quietend');registerQuietEnd(api,{call:broker,state:globalThis[QUIET]||(globalThis[QUIET]=new QuietEnd())});   // 0.60.1: one for the process, as the others
 registerActivity(api,broker,ownerContext);
 // 0.58.2: the turn meter, the hard stop, the activity record of a chat turn written in code, and /budget (economy.mjs).
 // 0.59.11: over its budget ($0.50) a reply is kept and the owner chooses: go on, or an agent takes over from what is saved (assign.mjs; /assign).
 budget.chatModel=()=>dw.chatRef||null;
 const assign=new Assign(new Progress('/home/node/.openclaw/procurator-admin'),{dw,call:broker,budget,usedHealth:usedHealthTools,isSystem:isSystemText,busy:()=>!!currentTurn(),
  openBrowsers:async()=>((await broker('status',{}))?.sessions||[]).filter(s=>s?.status==='open').map(s=>s.id),handover:(holder,title,sessions)=>broker('work_handover',{holder,title,sessions},true)});
 registerAssign(api,{assign,ownerContext,models:Object.keys(PRESETS),turnNote:TURN_NOTE});
 // 0.59.15: a read longer than one reply goes on in parts by itself, and a reply that ran out of room is done again once (readon.mjs).
 const readOn=new ReadOn({run:(text,key)=>chat(text,{sessionKey:key,key:'procurator-readon:'+Date.now()}),compact:key=>gateway('sessions.compact',{key},240000),busy:()=>!!currentTurn(),on:()=>budget.settings().read,
  notify:(message,key)=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:'procurator-'+key})});
 registerReadOn(api,readOn,{isChat:key=>sessionKind(key)==='chat'});
 registerEconomy(api,{budget,call:broker,gateway,ownerContext,readOn,over:(event,turn)=>assign.keep(event,turn),notify:(message,key)=>gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:'procurator-budget:'+key})});
 // 0.59.9: a reply of the chat that fails gets a code, its cause, what had run and what to do next (turnfail.mjs; /errors).
 registerTurnFail(api,{errors:new TurnErrors('/home/node/.openclaw/procurator-admin'),toolErrors,budget,ownerContext,recover:(key,event,out)=>readOn.failed(key,event,out),notify:async(message,key)=>{if(/^PROCURATOR error P-MOD-429/.test(message)){try{dw.rateHold();}catch{}}return gateway('send',{channel:'telegram',to:ownerId(),message,idempotencyKey:'procurator-turn-error:'+key});}});
 // 0.59.10: a new request sent while the chat is working on one (takeover.mjs; off until /routing takeover on).
 Object.assign(takeover,{gateway,dw,usedHealth:usedHealthTools,isSystem:isSystemText,
  isOwner:(event,ctx)=>{const who=String(event?.senderId??ctx?.senderId??''),me=String(ownerId());return String(ctx?.channelId||event?.channel||'')==='telegram'&&!!me&&(who===me||who.endsWith(':'+me));},
  relate:(first,second)=>broker('answer_relate',{first,second},true),
  handover:(holder,title,sessions)=>broker('work_handover',{holder,title,sessions},true)});
 dw.takeover=takeover;registerTakeover(api,{tk:takeover,turnNote:TURN_NOTE});
 const meter=new UsageMeter('/home/node/.openclaw/procurator-admin');
 registerUsage(api,meter,ownerContext,{call:broker});
 registerSitePolicy(api,broker,ownerContext);
 // 0.57.0: Routines in Telegram: look and tighten only (routines.mjs). Anything that lets more run without a card is the dashboard, with a passkey.
 registerRoutines(api,broker,ownerContext);
 // 0.57.4: the Install Manager's list in Telegram (setup.mjs; read-only).
 registerSetup(api,broker,ownerContext,dashboardUrl);
 // 0.46.1: add-ons (addons.mjs, generated from integrations/web/addons/*.json). PROCURATOR-X registers code builds here;
 // core passes what an add-on may use and nothing else.
 for(const a of ADDONS)a.register(api,{broker,gateway,ownerContext,meter});
 // /dashboard: single-use sign-in link for the private dashboard (web/dashboard.py).
 registerDashboard(api,broker,ownerContext);
 // /ai: switch the main assistant's AI model from Telegram (checked, with a fallback; phone agent unchanged).
 // 0.42.0: /ai also says which model the last reply really used (the usage meter), and /effort jobs sets the background-work effort.
 const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 const modelSwitch=new ModelSwitch(gateway,{stateDir:'/home/node/.openclaw/procurator-admin',jobs:dw,lastModel:()=>{try{return meter.read().days?.[today()]?.model||null;}catch{return null;}}});registerModelSwitch(api,modelSwitch,ownerContext,broker);
 // 0.42.0: background capacity follows the gateway's own limit on agent runs (sized to the droplet by the deploy), and the jobs
 // effort steps down to what the chat's model accepts. Read shortly after start (the gateway may still be starting), then every 10 min.
 const LANE=Symbol.for('procurator.deepwork.lane');
 const refreshLane=async()=>{try{const r=await gateway('config.get',{},20000);const c=r?.config??r?.parsed??{};
  const n=dw.setLane(c?.agents?.defaults?.maxConcurrent);const ref=currentModel(c).ref;dw.chatRef=ref;agentsSide.setAllowed(c?.agents?.defaults?.models);   // 0.56.3: the model allowlist the verifier's choice respects
  dw.modelEfforts=()=>modelSwitch.presets()[modelSwitch.nameOf(ref)]?.efforts??null;
  if(globalThis[LANE]!==n){globalThis[LANE]=n;console.log('[procurator-web] background work: up to '+n+' sessions at once (gateway runs '+(dw.lane??'?')+')');}}catch{}};
 setTimeout(()=>{void refreshLane();},20000).unref?.();
 const LANEI=Symbol.for('procurator.deepwork.laneTimer');if(globalThis[LANEI])clearInterval(globalThis[LANEI]);globalThis[LANEI]=setInterval(()=>{void refreshLane();},600000);globalThis[LANEI].unref?.();
 setTimeout(()=>{void modelSwitch.resume()?.catch?.(()=>{});},5000).unref?.();   // 0.24.3: send Ready after a model-switch restart   // 0.24.0: also /ai packets MODEL and /ai composer MODEL
 // 0.18.0: page-vision checks, owner-fact keys, uploads, watch-only live view, router/adapters, two-speed task loop.
 registerWebExtras(api,broker,ownerContext,{gateway,chat});
 // 0.20.6: /webbench, the consumer web battery (web/bench.py grades; cases in web/bench/*.json).
 registerWebBench(api,broker,ownerContext,{gateway});
 // 0.21.0 (Nov 7): consumer health module — grants, effects, receipts; health turns stay out of memory (recall.mjs).
 registerHealth(api,broker,ownerContext,{gateway,wake:(text,key,reason)=>brief.wake(text,key,reason)});
 // 0.25.0 (F5): a fixed 911/988 notice when their message describes an emergency; health tasks pause for that turn.
 registerUrgentCare(api,{gateway});
 // 0.26.0: optional health and wellness coach (/coach on): questionnaire, calorie plan, energy balance, metrics, fixed-text reminders.
 registerCoach(api,broker,ownerContext,{gateway,wake:(text,key,reason)=>brief.wake(text,key,reason)});
 // 0.20.0: conversation memory (recall.mjs + broker recall.py) and the agent support module (manual, identity, /manual).
 registerRecall(api,broker,ownerContext,{exclude:usedHealthTools});
 // v0.4.0 (MA-01): conversations with their own threads and routes (conversations.mjs + broker conversations.py). Off until
 // `sudo procurator features on conversations`; until then no conversation session has a scope, so none gets tools.
 registerConversations(api,broker,{gateway,ownerContext,posts:true});   // MA-03: /x, /xrun, /shared and the shared-context tools; MA-05: dashboard messages
 registerSupport(api,inventory.inv,ownerContext,broker);   // 0.57.4: broker for the setup topic's live list
 // 0.25.0: /connectors — what is connected, each connector's tools by risk, and any manifest problems.
 registerConnectors(api,broker,ownerContext);
 // 0.25.0: /mcprun — tasks queued by Claude Desktop / Claude Code / ChatGPT through bin/procurator-mcp.py start only when the owner says so.
 registerMcpRun(api,broker,ownerContext,(text,key,reason)=>brief.wake(text,key,reason));
 // 0.51.2: /connector — the remote connector (Claude, ChatGPT, Gemini over HTTPS with passkey-approved OAuth).
 registerRemoteConnector(api,broker,ownerContext);
 // 0.51.1: /sync — the nightly ChatGPT and Claude mirror on the PC.
 registerSync(api,broker,ownerContext);
 // Tap-to-approve buttons need OpenClaw's plugin interactive handler; log what this gateway offers (deploy check reads it).
 try{console.log('[procurator-web] interactive api: '+(Object.keys(api).filter(k=>/interactive|callback|button/i.test(k)).join(',')||'none'));}catch{}
}});
