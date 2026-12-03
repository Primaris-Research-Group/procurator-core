// 0.51.2: /connector — the remote connector's owner command (connector_http.py on the server).
import test from 'node:test';
import assert from 'node:assert/strict';
import {connectorArgs,connectorText,registerRemoteConnector} from './connectors.mjs';
const owner=ctx=>{if(ctx.senderId!=='100000001')throw new Error('Only the owner can use this command.');};
const status={on:true,url:'https://assistant.example.com/assistant/mcp',matters:['lease-dispute'],connections:[{id:'ab12cd34',app:'Claude',redirect_host:'claude.ai',created:1790000000,last_used:null,today:{search:3}}],
 recent_calls:[{ts:1790000100,grant_id:'ab12cd34',tool:'search',ok:1,note:'lease'}]};
test('arguments map to owner-only broker actions; anything else is refused before the broker',()=>{
 assert.deepEqual(connectorArgs(''),['connector_status',{}]);
 assert.deepEqual(connectorArgs('OFF'),['connector_set',{on:false}]);
 assert.deepEqual(connectorArgs('matter Lease-Dispute on'),['connector_set',{matter:'lease-dispute',allow:true}]);
 assert.deepEqual(connectorArgs('revoke AB12CD34'),['connector_revoke',{id:'ab12cd34'}]);
 for(const bad of ['off now','matter x','revoke','delete all','matter a maybe'])assert.equal(connectorArgs(bad),null,bad);
});
test('only the owner reaches the broker, always on the owner socket',async()=>{
 const calls=[],cmds={};registerRemoteConnector({registerCommand:c=>cmds[c.name]=c},async(...a)=>{calls.push(a);return a[0]==='connector_revoke'?{message:'Revoked connection ab12cd34 (Claude).'}:status;},owner);
 const c=cmds.connector;assert.equal(c.requireAuth,true);assert.deepEqual(c.channels,['telegram']);
 assert.match((await c.handler({senderId:'999',args:'off'})).text,/Only the owner/);assert.equal(calls.length,0);
 assert.match((await c.handler({senderId:'100000001',args:'nonsense here'})).text,/Use \/connector/);assert.equal(calls.length,0);
 const r=await c.handler({senderId:'100000001',args:''});
 assert.deepEqual(calls[0],['connector_status',{},true]);
 assert.match(r.text,/Remote connector: ON/);assert.match(r.text,/assistant\.example\.com\/assistant\/mcp/);assert.match(r.text,/Claude \(claude\.ai\) id ab12cd34/);assert.match(r.text,/3 searches/);
 assert.match((await c.handler({senderId:'100000001',args:'revoke ab12cd34'})).text,/Revoked/);assert.deepEqual(calls[1],['connector_revoke',{id:'ab12cd34'},true]);
});
test('status text when off and nothing connected',()=>{
 const t=connectorText({on:false,url:'https://x.example/assistant/mcp',matters:[],connections:[],recent_calls:[]});
 assert.match(t,/OFF \(apps get 503\)/);assert.match(t,/No app is connected/);assert.match(t,/none \(health never\)/);
});

// 0.51.1: /sync
import {syncArgs,syncText,registerSync} from './connectors.mjs';
test('/sync arguments',()=>{
 assert.deepEqual(syncArgs(''),['sync_status',{}]);
 assert.deepEqual(syncArgs('now'),['sync_now',{}]);assert.deepEqual(syncArgs('now Claude'),['sync_now',{service:'claude'}]);
 assert.deepEqual(syncArgs('chatgpt off'),['sync_set',{service:'chatgpt',on:false}]);
 assert.deepEqual(syncArgs('signin chatgpt'),['sync_signin',{service:'chatgpt'}]);assert.deepEqual(syncArgs('resume claude'),['sync_resume',{service:'claude'}]);
 assert.deepEqual(syncArgs('skip https://chatgpt.com/c/abcd-1234'),['sync_skip',{link:'https://chatgpt.com/c/abcd-1234'}]);
 assert.deepEqual(syncArgs('machine PC'),['sync_machine',{machine:'pc'}]);
 for(const bad of ['now gemini','gemini on','signin','skip chatgpt.com/c/x','machine cloud','delete'])assert.equal(syncArgs(bad),null,bad);
});
test('/sync is owner-only and shows each service',async()=>{
 const calls=[],cmds={};registerSync({registerCommand:c=>cmds[c.name]=c},async(...a)=>{calls.push(a);return {machine:'pc',machine_online:true,window:'1-4 AM Eastern',
  services:{chatgpt:{on:true,ready:true,paused:null,mirrored:12,last_run:{started:1790000000,ended:1790000300,counts:{new:3,updated:1,unchanged:8},note:''}},claude:{on:true,ready:false,mirrored:0,last_run:null}}};},owner);
 assert.match((await cmds.sync.handler({senderId:'999',args:''})).text,/Only the owner/);assert.equal(calls.length,0);
 const t=(await cmds.sync.handler({senderId:'100000001',args:''})).text;
 assert.deepEqual(calls[0],['sync_status',{},true]);
 assert.match(t,/ChatGPT: on; 12 chats mirrored; last run .*3 new, 1 updated, 8 unchanged, 5 min/);assert.match(t,/Claude: sign-in needed \(\/sync signin claude\)/);
});
