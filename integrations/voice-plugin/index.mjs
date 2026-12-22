import {definePluginEntry} from 'openclaw/plugin-sdk/plugin-entry';
import {callGatewayFromCli} from 'openclaw/plugin-sdk/gateway-runtime';
import {registerVoice} from './core.mjs';
import {Assignments,registerAssignments,OWNER} from './assignments.mjs';
import {Reports,registerReports} from './reports.mjs';
import {readCallRecord,readRecentCalls} from './call-records.mjs';
import {Voicemail,registerVoicemail} from './voicemail.mjs';
import {CallActivity} from './activity.mjs';
import {MenuMemory} from './callflow.mjs';
import {withConnectorGate} from './connector-gate.mjs';
import {withLanguage,sendInLanguage,restViaWeb} from './i18n.mjs';   // 0.58.7: the owner's language
export default definePluginEntry({id:'procurator-voice',name:'PROCURATOR Phone Assignments',description:'Scoped phone briefs and native owner approval; no model calling authority.',register(api){
 api=withConnectorGate(api,{plugin:'procurator-voice'});   // 0.25.0: declared tools only; phone briefs checked for health details
 api=withLanguage(api,{rest:restViaWeb});   // 0.58.7: command replies in the owner's language
 const gateway=sendInLanguage((method,params,wait=false)=>callGatewayFromCli(method,{json:true,timeout:wait?'70000':'30000',expectFinal:wait},params,{progress:false}),{rest:restViaWeb});
 const calls=new Assignments('/home/node/.openclaw/procurator-voice',gateway);
 const reports=new Reports(calls,id=>readCallRecord('/home/node/.openclaw/voice-calls/state/openclaw.sqlite',id));
 calls.reports=reports;
 // 0.9.0: voicemail. Incoming calls (the owner's unanswered calls, forwarded by his carrier) found in the provider's store.
 const voicemail=new Voicemail(calls,reports,(since,want)=>readRecentCalls('/home/node/.openclaw/voice-calls/state/openclaw.sqlite',since,want));
 reports.voicemail=voicemail;
 reports.summaryModel=api.config?.plugins?.entries?.['voice-call']?.config?.reports?.summaryModel||api.config?.agents?.defaults?.model?.primary;
 // Phone-menu key paths that reached a person, per number (offered to the next call to that number).
 calls.menus=reports.menus=new MenuMemory('/home/node/.openclaw/procurator-voice');
 // Fallback when a call summary cannot be generated: wake the main assistant in their Telegram chat.
 reports.wakeMain=async(text,contextKey)=>{
  const sys=api.runtime?.system;
  if(typeof sys?.captureSessionEventTarget!=='function'||typeof sys?.enqueueSessionEvent!=='function')throw new Error('Cannot wake the assistant');
  const options={agentId:'main',sessionKey:'agent:main:main',contextKey,deliveryContext:{channel:'telegram',to:OWNER}};
  const expectedTarget=await sys.captureSessionEventTarget('main','agent:main:main');
  const admission=await sys.enqueueSessionEvent(text,{...options,expectedTarget}).accepted;
  if(admission?.ok!==true)throw new Error('Not admitted');
 };
 // Nov 5 v2: listen-in calls ring their cell as a normal approved call; no inbound watcher (stop one left from 0.8.0).
 globalThis[Symbol.for('procurator.voice.bridge')]?.stop?.();
 registerVoice(api,calls);registerAssignments(api,calls);registerReports(api,calls,reports);registerVoicemail(api,voicemail);
 // One recovery timer per process, replaced when the plugin registry reloads.
 const KEY=Symbol.for('procurator.voice.reportSweep');
 if(globalThis[KEY])clearInterval(globalThis[KEY]);
 let busy=false;
 // Activity log (Nov 5): every ended call gets one entry in the assistant's log, updated when its summary arrives.
 const activity=new CallActivity(calls,reports);
 const tick=()=>{if(busy)return;busy=true;reports.sweepTranscripts().catch(()=>{}).then(()=>reports.sweep()).catch(()=>{}).then(()=>activity.sweep()).catch(()=>{}).finally(()=>{busy=false;});};
 globalThis[KEY]=setInterval(tick,60000);globalThis[KEY].unref?.();
 setTimeout(tick,30000).unref?.();
 // 0.9.0: every 20 s, a voicemail call that runs long is told to wrap up (150 s) and ended (210 s), and an ended one is
 // delivered to the owner (store reads only; no gateway call unless there is something to do).
 const VM=Symbol.for('procurator.voice.voicemail');
 if(globalThis[VM])clearInterval(globalThis[VM]);
 // Separate guards: a slow summary in the sweep never holds up the time limit.
 let vmWatch=false,vmSweep=false;
 globalThis[VM]=setInterval(()=>{
  if(!vmWatch){vmWatch=true;voicemail.watchdog().catch(()=>{}).finally(()=>{vmWatch=false;});}
  if(!vmSweep){vmSweep=true;voicemail.sweep().catch(()=>{}).finally(()=>{vmSweep=false;});}
 },20000);globalThis[VM].unref?.();
}});
