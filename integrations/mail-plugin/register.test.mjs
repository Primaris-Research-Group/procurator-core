import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerMail,ownerContext} from './register.mjs';
const owner={channel:'telegram',senderId:'100000001',isAuthorizedSender:true};
test('owner native context checks reject other users and non-Telegram channels',()=>{
  ownerContext(owner);
  for(const ctx of [{...owner,senderId:'123'},{...owner,channel:'webchat'},{...owner,isAuthorizedSender:false},{...owner,senderIsOwner:false}]) assert.throws(()=>ownerContext(ctx));
});
test('model tools have no approval or send action; only trusted native command can send',async()=>{
  const tools=[],commands=[],calls=[];
  registerMail({registerTool:t=>tools.push(t),registerCommand:c=>commands.push(c)},async(...args)=>{calls.push(args);return {id:'a'.repeat(16),status:'sent',receipt:'fake'};});
  assert.equal(tools.length,37);   // 0.57.4: + five mail_imap_* tools; 0.25.0: + contacts_search and four sms_* tools; 0.38.0: + mail_icloud_links; 0.9.3: + mail_icloud_attachments
  for(const t of tools) await t.execute('fake',{});
  assert.ok(calls.every(([a,,p])=>a!=='send'&&a!=='trash'&&a!=='sms_send'&&a!=='assistant_address_set'&&!p));
  const send=commands.find(c=>c.name==='mailsend');
  const args='a'.repeat(16)+' '+'b'.repeat(16);
  await send.handler({...owner,senderId:'attacker',args});
  assert.equal(calls.length,37);   // 0.57.4: + mail_imap_*; 0.9.3: + mail_icloud_attachments
  await send.handler({...owner,args});
  assert.deepEqual(calls.at(-1),['send',{id:'a'.repeat(16),hash:'b'.repeat(16)},true]);
  const sms=commands.find(c=>c.name==='smssend');
  await sms.handler({...owner,senderId:'attacker',args});assert.notEqual(calls.at(-1)[0],'sms_send');
  await sms.handler({...owner,args});assert.deepEqual(calls.at(-1),['sms_send',{id:'a'.repeat(16),hash:'b'.repeat(16)},true]);
});
test('only the owner native command can move mail to Trash, with the exact review id and code',async()=>{
  const tools=[],commands=[],calls=[];
  registerMail({registerTool:t=>tools.push(t),registerCommand:c=>commands.push(c)},async(...args)=>{calls.push(args);return {id:'c'.repeat(16),status:'done',account:'icloud',result:{changed:['1','2']}};});
  const trash=commands.find(c=>c.name==='mailtrash');const args='c'.repeat(16)+' '+'d'.repeat(16);
  assert.match((await trash.handler({...owner,senderId:'attacker',args})).text,/Only the authenticated/);
  assert.match((await trash.handler({...owner,args:'c'.repeat(16)})).text,/complete \/mailtrash/);assert.equal(calls.length,0);
  assert.match((await trash.handler({...owner,args})).text,/Moved 2 message\(s\) to Trash in iCloud/);
  assert.deepEqual(calls.at(-1),['trash',{id:'c'.repeat(16),hash:'d'.repeat(16)},true]);
  const request=tools.find(t=>t.name==='mail_request_trash');assert.ok(!('action' in request.parameters.properties));
  const manage=tools.find(t=>t.name==='mail_manage');assert.deepEqual(manage.parameters.properties.action.enum,['mark_read','mark_unread','junk','not_junk','flag','unflag','archive','move']);assert.ok(!manage.parameters.properties.action.enum.includes('trash'));
});

test('calendar approval is a native owner command; model tools cannot approve',async()=>{
  const tools=[],commands={},calls=[];
  registerMail({registerTool:t=>tools.push(t),registerCommand:c=>commands[c.name]=c},async(...args)=>{calls.push(args);return {id:'b'.repeat(16),op:'create',status:'done',result:{summary:'Lunch',start:'2026-11-14T12:00:00-05:00'}};});
  assert.ok(tools.some(t=>t.name==='calendar_create_event'));assert.ok(tools.some(t=>t.name==="calendar_add_reminder"));assert.ok(!tools.some(t=>/approve/.test(t.name)));
  const r=await commands.calapprove.handler({...owner,args:'b'.repeat(16)+' '+'c'.repeat(16)});
  assert.match(r.text,/Done: Lunch/);assert.deepEqual(calls[0],['cal_approve',{id:'b'.repeat(16),hash:'c'.repeat(16)},true]);
  const denied=await commands.calapprove.handler({...owner,senderId:'1',args:'b'.repeat(16)+' '+'c'.repeat(16)});
  assert.doesNotMatch(denied.text,/Done/);assert.equal(calls.length,1);
});
test('/assistantemail is owner-only and uses the approval socket',async()=>{
  const commands=[],calls=[];
  registerMail({registerTool(){},registerCommand:c=>commands.push(c)},async(...args)=>{calls.push(args);return {address:'owner+assistant@example.com',send:true};});
  const cmd=commands.find(c=>c.name==='assistantemail');
  assert.match((await cmd.handler({...owner,senderId:'attacker',args:'x@y.z'})).text,/Only the authenticated/);
  assert.equal(calls.length,0);
  const r=await cmd.handler({...owner,args:'owner+assistant@example.com'});
  assert.deepEqual(calls[0],['assistant_address_set',{address:'owner+assistant@example.com',send_as:false},true]);
  assert.match(r.text,/can also send/);assert.ok(!/`/.test(r.text));
});
test('0.24.3 (B17): a replayed /mailsend says already sent and sends nothing new',async()=>{
  const commands=[];
  registerMail({registerTool(){},registerCommand:c=>commands.push(c)},async()=>({id:'a'.repeat(16),status:'sent',receipt:'r1',already:true}));
  const r=await commands.find(c=>c.name==='mailsend').handler({...owner,args:'a'.repeat(16)+' '+'b'.repeat(16)});
  assert.match(r.text,/^Already sent earlier; nothing was sent again\.\nSent\n/);assert.match(r.text,/Ref: draft a{16}$/);
});
test('0.32.4: the /mailsend confirmation is readable, never raw JSON',async()=>{
  const {sentConfirmation}=await import('./register.mjs');
  const receipt=JSON.stringify({id:'4174901828904922',accepted_recipients:['counsel@law.example','owner@example.com'],refused_recipients:[],smtp_accepted_at:'2026-11-09T16:34:09.854242+00:00'});
  const t=sentConfirmation({id:'4174901828904922',status:'sent',receipt,draft:{to:['counsel@law.example'],subject:'Forms',auto_cc:{mode:'bcc',address:'owner@example.com'}}});
  assert.equal(t,'✅ Email sent: “Forms”\nTo: counsel@law.example\nCopy to you: owner@example.com (BCC)\nAccepted by the mail server: Nov 9, 11:34 AM\nRef: draft 4174901828904922');
  assert.ok(!/[{}\[\]"]/.test(t.replace(/“|”/g,'')));
  const g=sentConfirmation({id:'b'.repeat(16),status:'sent',receipt:'18c2f0a1b2c3d4e5',draft:{to:['a@x.example'],cc:['b@x.example'],subject:'Hi'}});
  assert.equal(g,'✅ Email sent: “Hi”\nTo: a@x.example, b@x.example\nRef: draft '+'b'.repeat(16));
  const p=sentConfirmation({id:'c',receipt:JSON.stringify({accepted_recipients:['a@x.example'],refused_recipients:['z@x.example']}),draft:{}});
  assert.match(p,/Refused by the server: z@x\.example\. Do not resend/);
});
test('Dec 23: a refusal by the iCloud relay is told as NOT sent, with the reason, never as unconfirmed',async()=>{
  const commands=[];let answer={id:'a'.repeat(16),status:'not_sent',refused_because:'Unexpected email header.'};
  registerMail({registerTool:()=>{},registerCommand:c=>commands.push(c)},async()=>answer);
  const send=()=>commands.find(c=>c.name==='mailsend').handler({...owner,args:'a'.repeat(16)+' '+'b'.repeat(16)});
  const r=await send();
  assert.match(r.text,/^NOT sent: nothing reached the recipient\. The iCloud relay refused this email \(Unexpected email header\)\./);
  assert.doesNotMatch(r.text,/unconfirmed/);
  answer={id:'a'.repeat(16),status:'send_uncertain'};
  assert.match((await send()).text,/Delivery is unconfirmed/);
});
test('Dec 23: what Apple refused is NOT sent with the reason; an unknown outcome says so and never says "ask again"',async()=>{
  const commands=[];let answer={id:'a'.repeat(16),status:'not_sent',not_sent_by:'apple',refused_because:'Apple refused the sign-in: the app-specific password is not accepted.'};
  registerMail({registerTool:()=>{},registerCommand:c=>commands.push(c)},async()=>answer);
  const send=()=>commands.find(c=>c.name==='mailsend').handler({...owner,args:'a'.repeat(16)+' '+'b'.repeat(16)});
  let r=await send();
  assert.match(r.text,/^NOT sent: nothing reached the recipient\. Apple refused the sign-in: the app-specific password is not accepted\. Make a new app-specific password/);
  answer={id:'a'.repeat(16),status:'not_sent',not_sent_by:'apple',refused_because:'Apple refused the message (code 552).'};
  r=await send();assert.match(r.text,/Apple refused the message \(code 552\)\. When that is dealt with/);assert.doesNotMatch(r.text,/password/);
  answer={id:'a'.repeat(16),status:'send_uncertain',outcome_unknown:true,draft:{auto_cc:{address:'owner@example.com'}}};
  r=await send();assert.match(r.text,/may or may not have been delivered/);assert.match(r.text,/If your own copy arrives at owner@example\.com, it was delivered/);
  assert.doesNotMatch(r.text,/couple of minutes/);
});
test('mail 0.9.6: /mailname is owner-only, sets the name on the approval socket and turns it off',async()=>{
  const commands=[],calls=[];
  registerMail({registerTool(){},registerCommand:c=>commands.push(c)},async(...args)=>{calls.push(args);return {name:args[0]==='mail_name_set'?(args[1].name||null):'the owner, MD'};});
  const cmd=commands.find(c=>c.name==='mailname');
  assert.match((await cmd.handler({...owner,senderId:'attacker',args:'Mallory'})).text,/Only the authenticated/);
  assert.equal(calls.length,0);
  assert.match((await cmd.handler({...owner,args:'the owner, MD'})).text,/the owner, MD <your address>/);
  assert.deepEqual(calls[0],['mail_name_set',{name:'the owner, MD'},true]);
  await cmd.handler({...owner,args:'off'});assert.deepEqual(calls[1],['mail_name_set',{name:''},true]);
  assert.match((await cmd.handler({...owner,args:''})).text,/Your email shows: the owner, MD/);
});
