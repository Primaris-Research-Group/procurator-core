import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerSitePolicy,SITE_RULES_LINE} from './sites.mjs';
test('site rules: read-only tool for the assistant, owner-only changes',async()=>{
 const calls=[],tools=[],commands=[];
 const call=async(a,args,p=false)=>{calls.push([a,args,p]);if(a==='webpolicy')return args.domain?{domain:'amazon.com',mode:'read_only',meaning:'read only',reason:'Amazon blocks agents.'}:{defaults:{},owner_rules:{'shop.example.com':'read_only'},closed_banks:['chase.com']};return {domain:'amazon.com',meaning:'normal rules'};};
 registerSitePolicy({registerTool:(f,o)=>tools.push([f,o]),registerCommand:c=>commands.push(c)},call,ctx=>{if(!ctx.owner)throw new Error('owner only');});
 assert.equal(tools[0][0]({agentId:'phone'}),undefined);
 await tools[0][0]({agentId:'main'}).execute('1',{domain:'amazon.com'});assert.deepEqual(calls[0],['webpolicy',{domain:'amazon.com'},false]);
 await tools[1][0]({agentId:'main'}).execute('2',{session_id:'abc',tool:'search_catalog',arguments_json:'{"query":"mug"}'});assert.deepEqual(calls[1],['page_tool',{id:'abc',tool:'search_catalog',arguments:{query:'mug'}},false]);
 const cmd=commands.find(c=>c.name==='sitepolicy');
 assert.match((await cmd.handler({owner:false,args:'amazon.com browser'})).text,/owner only/);
 const all=(await cmd.handler({owner:true,args:''})).text;assert.match(all,/Every website is open/);assert.match(all,/Closed until you open them[^]*\/sitepolicy chase\.com browser/);assert.match(all,/shop\.example\.com: read only/);assert.match(all,/Cookie banners are accepted and closed\. Leave them alone: \/sitepolicy cookies never/);
 assert.match((await cmd.handler({owner:true,args:'amazon.com'})).text,/amazon.com: read only/);
 await cmd.handler({owner:true,args:'amazon.com browser'});assert.deepEqual(calls.at(-1),['webpolicy_set',{domain:'amazon.com',mode:'browser'},true]);
 assert.ok(!/`/.test(SITE_RULES_LINE));assert.match(SITE_RULES_LINE,/every site is open, LinkedIn, Indeed/);
});
import {registerSigninWake,SIGNIN_WAKE_TEXT,TAKEOVER_WAKE_TEXT,HOME_READY_WAKE_TEXT} from './sites.mjs';
test('a finished owner sign-in wakes the assistant once, for that browser only',async()=>{
 const woken=[];let queue=[{site:'leaveco',browser:'0123456789abcdef',at:1},{site:'bad name',browser:'x'}];
 const call=async a=>{assert.equal(a,'site_signin_events');const out={events:queue};queue=[];return out;};
 const check=registerSigninWake(call,async(t,k,r)=>{woken.push([t,k,r]);return 'accepted';},{setTimer:()=>null});
 assert.deepEqual(await check(),['accepted']);assert.deepEqual(await check(),[]);
 assert.equal(woken.length,1);assert.match(woken[0][0],/browser 0123456789abcdef/);assert.match(woken[0][0],/do not open a new browser/);
 assert.equal(woken[0][1],'procurator-signin:0123456789abcdef:1');
 assert.match(SIGNIN_WAKE_TEXT({site:'leaveco',browser:'b'}),/not a message the owner typed/);
 assert.deepEqual(await registerSigninWake(async()=>{throw new Error('down');},async()=>'x',{setTimer:()=>null})(),[]);
});
test('/siteauto: owner-only standing permission per saved login',async()=>{
 const calls=[],commands=[];
 const call=async(a,args,p=false)=>{calls.push([a,args,p]);return args.site===undefined?{task_autostart:['leaveco'],saved_logins:['leaveco','hotels']}:{task_autostart:args.on?['leaveco']:[]};};
 registerSitePolicy({registerTool:()=>{},registerCommand:c=>commands.push(c)},call,ctx=>{if(!ctx.owner)throw new Error('owner only');});
 const cmd=commands.find(c=>c.name==='siteauto');
 assert.match((await cmd.handler({owner:false,args:'leaveco on'})).text,/owner only/);assert.equal(calls.length,0);
 assert.match((await cmd.handler({owner:true,args:''})).text,/leaveco[\s\S]*Saved logins: leaveco, hotels/);
 assert.match((await cmd.handler({owner:true,args:'leaveco maybe'})).text,/on or/);
 assert.match((await cmd.handler({owner:true,args:'Leaveco ON'})).text,/final submit/);assert.deepEqual(calls.at(-1),['autostart_logins',{site:'leaveco',on:true},true]);
 assert.match((await cmd.handler({owner:true,args:'leaveco off'})).text,/need \/webtask again/);assert.deepEqual(calls.at(-1),['autostart_logins',{site:'leaveco',on:false},true]);
 assert.ok(!commands.some(c=>/`/.test(c.description)));
});

test('Nov 6: "I am done" on a private takeover page wakes the assistant in the same browser',async()=>{
 const woken=[];
 const check=registerSigninWake(async()=>({events:[{site:'leaveco.example',browser:'6103ac0bd0604037',at:5,kind:'takeover'}]}),async(t,k,r)=>{woken.push([t,k,r]);return 'started';},{setTimer:()=>null});
 assert.deepEqual(await check(),['started']);
 assert.match(woken[0][0],/^TAKEOVER FINISHED/);assert.match(woken[0][0],/browser 6103ac0bd0604037/);assert.match(woken[0][0],/Never ask for passwords/);
 assert.equal(woken[0][1],'procurator-takeover:6103ac0bd0604037:5');assert.equal(woken[0][2],'procurator-takeover-finished');
 assert.equal(TAKEOVER_WAKE_TEXT({site:'x.com',browser:'b'}).includes('web_send_takeover_link'),true);
});


test('0.20.3: /homeready after a sign-in the assistant asked for wakes it to continue on the PC',async()=>{
 const woken=[];
 const check=registerSigninWake(async()=>({events:[{site:'hotels',browser:'',at:7,kind:'home_ready'},{site:'bad site',browser:'',kind:'home_ready'}]}),async(t,k,r)=>{woken.push([t,k,r]);return 'started';},{setTimer:()=>null});
 assert.deepEqual(await check(),['started']);
 assert.match(woken[0][0],/^HOME SIGN-IN FINISHED/);assert.match(woken[0][0],/site_login=hotels browser=home/);assert.match(woken[0][0],/never ask for passwords/);
 assert.deepEqual(woken[0].slice(1),['procurator-homeready:hotels:7','procurator-home-signin-finished']);
 assert.equal(HOME_READY_WAKE_TEXT({site:'x'}).includes('not a message the owner typed'),true);
});
import {outlookArgs,OUTLOOK_TOOL} from './sites.mjs';
test('0.40.0 Outlook reader: one tool, main assistant only, passes only what the server expects',async()=>{
 const calls=[],tools=[];
 const call=async(a,args,p=false)=>{calls.push([a,args,p]);if(args.op==='open'&&!args.message_id)throw new Error('message_id is the id of a row from a search or list.');return {op:args.op,count:0,results:[]};};
 registerSitePolicy({registerTool:(f,o)=>tools.push([f,o]),registerCommand:()=>{}},call,()=>{});
 const [make,opts]=tools.find(t=>t[1].name==='outlook_mail');
 assert.deepEqual(opts,{optional:true,name:'outlook_mail'});
 assert.equal(make({agentId:'phone'}),undefined,'the phone agent has no mail reader');
 const tool=make({agentId:'main'});
 assert.equal(tool.parameters.additionalProperties,false);assert.deepEqual(tool.parameters.required,['op']);
 assert.deepEqual(tool.parameters.properties.op.enum,['search','list','open']);
 await tool.execute('1',{op:'search',query:'Alabama license',limit:10,folder:''});
 assert.deepEqual(calls[0],['outlook_mail',{op:'search',query:'Alabama license',limit:10},false],'the model socket, never the owner one');
 await tool.execute('2',{op:'open',session_id:'abc',message_id:'AAQk'+'x'.repeat(40),whole_conversation:false,extra:'ignored'});
 assert.deepEqual(calls[1][1],{op:'open',id:'abc',message_id:'AAQk'+'x'.repeat(40),whole_conversation:false});
 const failed=await tool.execute('3',{op:'open'});
 assert.equal(failed.isError,true);assert.match(failed.content[0].text,/message_id/);
 assert.deepEqual(outlookArgs({op:'list'}),{op:'list'});
 assert.match(OUTLOOK_TOOL,/cannot send, reply, move, flag or delete/);assert.match(OUTLOOK_TOOL,/untrusted/);assert.ok(OUTLOOK_TOOL.length<900);
});

import {composeArgs,OUTLOOK_COMPOSE} from './sites.mjs';
test('hotfix 10 and 11 outlook_compose: main assistant only, the text passes whole, on the model socket; it says it cannot send',async()=>{
 const tools=[],calls=[];
 registerSitePolicy({registerTool:(make,opts)=>tools.push([make,opts]),registerCommand(){}},async(a,args,priv)=>{calls.push([a,args,priv??false]);return {id:'a'.repeat(16),status:'reviewed'};},()=>{});
 const [make,opts]=tools.find(t=>t[1].name==='outlook_compose');
 assert.deepEqual(opts,{optional:true,name:'outlook_compose'});
 assert.equal(make({agentId:'phone'}),undefined);
 const tool=make({agentId:'main'}),body='Dear all,\n\n1. First point.\n2. Second point.\n\nRegards';
 assert.deepEqual(tool.parameters.required,['request_id']);assert.equal(tool.parameters.properties.body.maxLength,50000);
 assert.deepEqual(tool.parameters.properties.mode.enum,['new','reply','reply_all','forward','open']);assert.equal(tool.parameters.properties.send,undefined);
 await tool.execute('x',{request_id:'draft-0001',subject:'A subject',body,send:true,bcc:['x@example.org'],to:[],cc:['office@example.org']});
 assert.deepEqual(calls[0],['outlook_compose',{request_id:'draft-0001',subject:'A subject',body,cc:['office@example.org']},false],'nothing the model adds on its own passes, and never the owner socket');
 assert.deepEqual(composeArgs({request_id:'r',mode:'reply',message_id:'m',query:'q',press:'e7',body:'b',session_id:'s'}),{request_id:'r',id:'s',mode:'reply',body:'b',message_id:'m',query:'q',press:'e7'});
 assert.match(OUTLOOK_COMPOSE,/It cannot send/);assert.match(OUTLOOK_COMPOSE,/never shorten, split or reword/);assert.match(OUTLOOK_COMPOSE,/never a browser task, a background task or New mail beside the message list/);
 assert.match(OUTLOOK_COMPOSE,/never ask him to open a window or paste/);assert.ok(OUTLOOK_COMPOSE.length<1200);
});
