// 0.56.1 (Dec 2, 2026): fixes from the live practice quiz run.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const {replayedLine,approvedLine,keysLines}=await import('./register.mjs');
const TASKS=readFileSync(new URL('./tasks.mjs',import.meta.url),'utf8');
const {wakeText}=await import('./followup.mjs');
const SRC=readFileSync(new URL('./register.mjs',import.meta.url),'utf8');

test('a /webapprove line sent twice says it was already done, when, and that nothing was pressed again',()=>{
 const line=replayedLine({id:'ca949c13aaaa0001',status:'completed',replayed:true,replayed_at:'1:02 PM'});
 assert.equal(line,'Already done at 1:02 PM (action ca949c13aaaa0001). Nothing was pressed again.');
 assert.doesNotMatch(line,/checking the page|I’m reading/);
});

test('every used-card state has its own plain line, and none promises a new check',()=>{
 for(const status of ['completed','executing','verification_pending','uncertain','acknowledged_uncertain','stale','not_dispatched','fields_incomplete','refused_duplicate','left_site','something_new']){
  const line=replayedLine({id:'a1',status,replayed:true});
  assert.match(line,/\(action a1\)\. Nothing was pressed again\.$/,status);
  assert.doesNotMatch(line,/undefined|I’m checking|will tell you/,status);
 }
 assert.match(replayedLine({id:'a1',status:'uncertain',replayed:true,replayed_at:'9:15 AM'}),/^Already pressed at 9:15 AM; whether it went through is still unconfirmed/);
});

test('the handler answers a replay before it continues a task or wakes the assistant',()=>{
 const handler=SRC.slice(SRC.indexOf("name:'webapprove'"),SRC.indexOf("['webcancel','cancel']"));
 const replay=handler.indexOf('if(r.replayed)return'),resume=handler.indexOf('continueTask('),done=handler.indexOf("r.status==='completed'");
 assert.ok(replay>0&&replay<resume&&replay<done);
});

test('the first approval still reads as before',()=>{
 assert.match(approvedLine({id:'a',status:'completed'},true,{queued:true}),/reading the page to confirm/);
});

test('the review tool takes the assistant’s note and what it could not see, and says not to ask twice',()=>{
 const def=SRC.slice(SRC.indexOf("['web_browser_review'"),SRC.indexOf("['web_browser_action_status'"));
 assert.match(def,/why:str\([^)]*,140\)/);
 assert.match(def,/not_seen:str\([^)]*,80\)/);
 assert.match(def,/do not ask them to approve it in your reply/);
 assert.match(def,/\['id'\]\)\],\s*$/);          // only id is required
});

// Item 2: the Anthropic key expired on Dec 1 and the page screen ran on keywords alone without a word.
test('the gates line names a refused key and how to replace it, and never prints a key',()=>{
 const keys={refused:[{provider:'anthropic',name:'Anthropic',since:1,code:401,use:'the page-injection screen',fix:'python3 bin/connect-accounts.py --anthropic-only   (on the server)'}],
  expiry:[{provider:'openai',name:'OpenAI',expires:'2027-06-01',days_left:200},{provider:'gemini',name:'Google Gemini',expires:'2026-12-05',days_left:3}]};
 const text=keysLines(keys);
 assert.match(text,/^\nKEY REFUSED: Anthropic refuses this server's key \(last seen during the page-injection screen\)\. Replace it: python3 bin\/connect-accounts\.py --anthropic-only/);
 assert.match(text,/Google Gemini key: expires 2026-12-05 \(in 3 days\)\./);
 assert.doesNotMatch(text,/OpenAI key/);                         // far-off dates stay out of the gates line
 assert.match(keysLines(keys,true),/OpenAI key: expires 2027-06-01 \(in 200 days\)\./);   // /keyexpiry lists them all
 assert.doesNotMatch(text,/sk-|undefined/);
});

test('with nothing refused and no date near, the gates line is unchanged',()=>{
 assert.equal(keysLines({refused:[],expiry:[]}),'');
 assert.equal(keysLines(undefined),'');assert.equal(keysLines(null,true),'');
 assert.match(keysLines({expiry:[{name:'Anthropic',expires:'2026-12-02',days_left:0}]}),/expires 2026-12-02 \(today\)/);
 assert.match(keysLines({expiry:[{name:'Anthropic',expires:'2026-12-01',days_left:-1}]}),/\(1 days ago\)/);
 assert.match(keysLines({expiry:[{name:'Anthropic',expires:'2026-12-03',days_left:1}]}),/\(in 1 day\)/);
});

test('/keyexpiry is an owner command on Telegram that only passes a provider and a date to the broker',()=>{
 const at=SRC.indexOf("name:'keyexpiry'");assert.ok(at>0);
 const cmd=SRC.slice(at,SRC.indexOf('api.registerCommand(',at+10));
 assert.match(cmd,/channels:\['telegram'\],requireAuth:true/);
 assert.match(cmd,/ownerContext\(ctx\)/);
 assert.match(cmd,/call\('key_expiry',parts\.length===2\?\{provider:parts\[0\],date:parts\[1\]\}:\{\},true\)/);
 assert.match(SRC,/Link previews are off on every bot message\.`\+keysLines\(g\.keys\)/);
});

// Items 1 and 3: an unconfirmed "Submit Your Answer" left no way forward; the owner asked four times and was told it was impossible.
test('both step tools take repeat_of, described as the owner\'s request and never the assistant\'s own idea',()=>{
 for(const [src,tool] of [[SRC,"'web_browser_prepare'"],[TASKS,"'web_task_step'"]]){
  const at=src.indexOf(tool);assert.ok(at>0,tool);
  const def=src.slice(at,src.indexOf("['id','request_id','steps'])",at)+30);
  assert.match(def,/repeat_of:str\('ONLY when the owner has asked you to press again/,tool);
  assert.match(def,/Never use it on your own initiative\.',16\)/,tool);
  assert.match(def,/\['id','request_id','steps'\]\)/,tool);            // still optional
 }
});

test('after an unconfirmed press the owner is told what happens next, and that nothing is held up (0.59.16)',()=>{
 const line=approvedLine({id:'a1',status:'uncertain'},true,{queued:false,status:'needs_attention'});
 assert.match(line,/reading the page again over the next 45 seconds/);
 assert.match(line,/not pressed a second time unless you ask for that and approve a PRESS AGAIN card/);
 assert.doesNotMatch(line,/webresolve/);assert.match(line,/Everything else goes on/);
 assert.match(approvedLine({id:'a1',status:'uncertain'},true,{queued:true}),/Everything else goes on\. I’m continuing the task\.$/);
 assert.match(SRC,/name==='webresolve'\?'Not needed any more/);
});

test('the assistant is woken with the same rule: report, and repeat only at the owner\'s request',()=>{
 const text=wakeText({kind:'web_action',ref:'a1b2c3d4e5f60718',browser:'1122334455667788',status:'uncertain',site:'quiz.example.org'});
 assert.match(text,/Never press it again on your own/);
 assert.match(text,/Only if he then asks for it to be pressed again, prepare the same step with repeat_of set to that action id/);
 assert.match(text,/nothing is held up and he has nothing to type/);
});

test('after an approved repeat outside the task, the reply gives the line that continues the task',()=>{
 assert.match(SRC,/r\.paused_task\?`\\nThe task is still paused from the first press\. To continue it, send:\\n\/webcontinue \$\{r\.paused_task\}`:''/);
});

// Item 5: question 13 was answered without seeing its biopsy image.
test('web_look can read a picture, and its budget is told as it now is',()=>{
 const X=readFileSync(new URL('./webextras.mjs',import.meta.url),'utf8');
 const at=X.indexOf("['web_look'");assert.ok(at>0);
 const def=X.slice(at,X.indexOf("['id'])],",at));
 assert.match(def,/mode "figure" READS A PICTURE on the page/);
 assert.match(def,/say so on the review with not_seen/);
 assert.match(def,/mode:\{type:'string',enum:\['page','figure'\]/);
 assert.match(def,/30 per task and 6 on one unchanged page/);
 assert.match(X,/at most 6 of each on one unchanged page\. Vision: \$\{r\.vision\}\. \/weblook N \(0-30\) changes the task total\./);
});

// Fix list F11: the task card said "add to cart, press Next/Continue/Checkout" for an errand that ruled both out.
test('web_task_prepare can carry what the owner ruled out',()=>{
 const at=TASKS.indexOf("never:{type:'array'");assert.ok(at>0);
 const def=TASKS.slice(at,TASKS.indexOf('free_booking_auto_confirm:',at));
 assert.match(def,/items:\{type:'string',enum:\['cart','checkout'\]\}/);
 assert.match(def,/What the owner RULED OUT for this errand/);
 assert.match(def,/the server refuses those steps inside the task/);
});
