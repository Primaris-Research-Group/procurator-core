import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {registerSlack} from './slack.mjs';
import {withConnectorGate,loadPolicy,SCOPE_KEY,CONV_KEY} from './connector-gate.mjs';
const MAIN={agentId:'main',sessionKey:'agent:main:main'};
function setup(call=async()=>({ok:1})){const made=[];registerSlack({registerTool:(t,o)=>made.push([t,o])},call);return made;}

test('one read tool with a closed schema, over the model socket',async()=>{
 const calls=[],made=setup(async(...a)=>{calls.push(a);return {messages:[]};});
 assert.equal(made.length,1);const [build,opts]=made[0];assert.equal(opts.name,'slack_read');
 const t=build(MAIN);assert.equal(t.name,'slack_read');assert.equal(t.parameters.additionalProperties,false);
 assert.deepEqual(t.parameters.properties.op.enum,['workspaces','channels','read','thread','search','people']);
 assert.deepEqual(Object.keys(t.parameters.properties).sort(),['channel','cursor','from','op','query','to','ts','workspace']);
 const args={op:'read',channel:'#general',from:'2026-12-01'};
 assert.deepEqual(JSON.parse((await t.execute('1',args)).content[0].text),{messages:[]});
 assert.deepEqual(calls,[['slack_read',args]],'never the owner socket');
});
test('an error is said in words, as an error',async()=>{
 const [[build]]=setup(async()=>{throw new Error('No Slack workspace is connected on this server, so nothing was read.');});
 const r=await build(MAIN).execute('1',{op:'channels'});
 assert.equal(r.isError,true);assert.match(r.content[0].text,/^No Slack workspace is connected/);
});
test('main assistant only: no task, packet, worker, scheduled run, conversation or other agent has it',()=>{
 const [[build]]=setup();
 for(const sessionKey of ['agent:main:deepwork-T-7','agent:main:mission-lease','agent:main:webtask-0123456789abcdef','agent:main:cron:x','agent:main:subagent:x','agent:main:conv-abc','',undefined])
  assert.equal(build({agentId:'main',sessionKey}),undefined,String(sessionKey));
 assert.equal(build({agentId:'phone',sessionKey:'agent:phone:main'}),undefined);assert.equal(build(undefined),undefined);
 // Through the gate too, even for a task or a conversation whose setup names the tool.
 const got=[],registry={[SCOPE_KEY]:()=>({tools:new Set(['slack_read']),agent:'x'}),[CONV_KEY]:()=>({role:'x',tools:['slack_read']})};
 registerSlack(withConnectorGate({registerTool:t=>got.push(t)},{plugin:'procurator-web',registry}),async()=>({}));
 assert.equal(got[0](MAIN).name,'slack_read');
 for(const sessionKey of ['agent:main:deepwork-T-7','agent:main:mission-lease','agent:main:conv-abc'])assert.equal(got[0]({agentId:'main',sessionKey}),undefined,sessionKey);
});
test('declared as a read, in the plugin contract, in the package and in the inventory',()=>{
 const read=f=>JSON.parse(fs.readFileSync(new URL(f,import.meta.url),'utf8'));
 const spec=loadPolicy().tools.slack_read;assert.equal(spec.risk,'read');assert.equal(spec.connector,'slack');assert.equal(spec.outbound,undefined);
 assert.ok(read('./openclaw.plugin.json').contracts.tools.includes('slack_read'));
 assert.ok(read('./package.json').files.includes('slack.mjs'));
 assert.deepEqual(read('./manual/inventory.json').tools.filter(t=>t.name==='slack_read'),[{name:'slack_read',plugin:'web'}]);
});
