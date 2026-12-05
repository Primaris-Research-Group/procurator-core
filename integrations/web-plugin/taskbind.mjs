// Which browser task the assistant is working on in each conversation (web 0.17.0). Noted when a task tool runs with
// the conversation's runtime context; read by the usage hook so model cost is charged to that task (task_cost).
// 0.56.1 r10 (dashboard D2, deploy test A26: 0 of 30 completed browser tasks carried a cost):
//  - a browser-task worker conversation is named after its task (agent:main:webtask-<id>), so its replies are charged to that
//    task from the name alone, with no tool call needed first;
//  - the map lives on globalThis: the gateway can load this plugin's modules more than once, and the copy the task tools
//    wrote to was not always the copy the usage hook read.
const TTL=45*60*1000;
const KEY=Symbol.for('procurator.taskbind');
const active=globalThis[KEY]||(globalThis[KEY]=new Map());
const WORKER=/^agent:main:webtask-([a-f0-9]{16})$/;
export function noteTask(sessionKey,taskId,now=Date.now()){
 if(typeof sessionKey!=='string'||!/^[a-f0-9]{16}$/.test(String(taskId||'')))return;
 active.set(sessionKey,{id:taskId,at:now});
 if(active.size>50)for(const [k,v] of active)if(now-v.at>TTL)active.delete(k);
}
export function forgetTask(sessionKey){active.delete(sessionKey);}
export function taskFor(sessionKey,now=Date.now()){
 const k=String(sessionKey||'');
 const w=WORKER.exec(k);if(w)return w[1];
 const v=active.get(k);
 if(!v)return null;
 if(now-v.at>TTL){active.delete(k);return null;}
 return v.id;
}
