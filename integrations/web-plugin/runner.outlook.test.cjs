// 0.40.0: the Outlook reader, driven in a REAL Chrome against a stand-in built to the live page's recorded structure
// (outlook.mock.cjs). Skips, visibly, where there is no Chrome or no real driver library.
const test=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const {chromePath}=require('./driver-test-env.cjs');
const pw=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const {run,OUTLOOK_HOST,allowOutlookStandIn}=require('./runner.cjs');
const {PAGE,IDS}=require('./outlook.mock.cjs');

async function open(t,pathname='/mail/'){
  const exe=chromePath();
  if(!exe||typeof pw.chromium?.launch!=='function'){t.skip('no Chrome or no real driver library on this machine');return null;}
  let browser;
  try{browser=await pw.chromium.launch({executablePath:exe,headless:true});}
  catch(e){t.skip('Chrome did not start here: '+String(e.message).split('\n')[0].slice(0,120));return null;}
  const server=http.createServer((q,s)=>{s.setHeader('content-type','text/html');s.end(PAGE);});await new Promise(r=>server.listen(0,'127.0.0.1',r));
  t.after(async()=>{await browser.close();server.closeAllConnections?.();server.close();});
  const origin='http://127.0.0.1:'+server.address().port;
  const context=await browser.newContext({viewport:{width:1280,height:800}}),page=await context.newPage();
  await page.goto(origin+pathname);
  const connect=async()=>({contexts:()=>[context],close:async()=>{}});
  const tool=(name,args,{standIn=true}={})=>{allowOutlookStandIn(standIn?'127.0.0.1':null);return run({connectUrl:'unused',url:origin+pathname,origin,proto:37,operation:'page_tool',tool:name,tool_args:args},()=>{},connect);};
  const state=()=>page.evaluate(()=>({danger:window.__danger,log:window.__log}));
  return {page,tool,state,origin};
}

test('search: one call types the words, runs the search, and returns the rows with their parts',async t=>{
  const o=await open(t);if(!o)return;
  const r=await o.tool('outlook_search',{query:'Alabama license',limit:12});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.equal(r.result.count,12);assert.equal(r.result.more,true);
  const [a,b]=r.result.results;
  assert.deepEqual({id:a.id,from:a.from,subject:a.subject,date:a.date,unread:a.unread,conversation:a.conversation,from_address:a.from_address},
    {id:IDS.search[0],from:'Alabama Board 0',subject:'search subject 0 license',date:'Tue 11/1/2026 1:00 PM',unread:true,conversation:true,from_address:'ana.rivera0@example.org'});
  assert.match(a.preview,/^Preview of search message 0/);
  assert.equal(b.folder,'Sent Items');assert.deepEqual(b.attachments,['License Form_1.pdf','scan1.png']);
  assert.equal(r.result.results[3].from_address,undefined,'an internal directory name is not an address');
  const many=r.result.results[6];
  assert.deepEqual([many.from,many.from_address,many.label],['Alabama Board 6',undefined,undefined],'several senders: names with no address, still read as the sender');
  assert.equal(new Set(r.result.results.map(x=>x.id)).size,12,'each row once, although the list only ever holds ten');
  const s=await o.state();
  assert.deepEqual(s.log,['search:Alabama license']);assert.deepEqual(s.danger,[],'nothing but the search box was touched');
  assert.equal(await o.page.evaluate(()=>document.querySelector('[data-testid=virtuoso-scroller]').scrollTop),0,'the list is left at the top');
});

test('search: every result when asked, by scrolling the virtual list to its end',async t=>{
  const o=await open(t);if(!o)return;
  const r=await o.tool('outlook_search',{query:'license',limit:50});
  assert.equal(r.ok,true);assert.equal(r.result.count,40);assert.equal(r.result.more,false);
  assert.deepEqual(r.result.results.map(x=>x.id),IDS.search);
});

test('search: nothing found is an answer, not a failure; empty words are refused before anything is typed',async t=>{
  const o=await open(t);if(!o)return;
  const none=await o.tool('outlook_search',{query:'zzz'});
  assert.equal(none.ok,true);assert.equal(none.result.count,0);
  const empty=await o.tool('outlook_search',{query:'   '});
  assert.equal(empty.ok,false);assert.equal(empty.kind,'page_tool_failed');
  assert.deepEqual((await o.state()).log,['search:zzz']);
});

test('list: the rows of the folder that is open, and another folder by its address',async t=>{
  const o=await open(t);if(!o)return;
  const inbox=await o.tool('outlook_list',{limit:5});
  assert.equal(inbox.ok,true,JSON.stringify(inbox).slice(0,300));
  assert.deepEqual(inbox.result.results.map(x=>x.subject),[0,1,2,3,4].map(i=>'inbox subject '+i+(i%5===0?' license':'')));
  const sent=await o.tool('outlook_list',{folder:'sentitems',limit:50});
  assert.equal(sent.ok,true);assert.equal(sent.result.count,12);assert.match(sent.url,/\/mail\/sentitems\/$/);
  assert.equal((await o.tool('outlook_list',{folder:'../x'})).ok,false);
  assert.deepEqual((await o.state()).danger,[]);
});

test('open: the whole conversation as text, pressing only the row\'s text and the folded headers',async t=>{
  const o=await open(t);if(!o)return;
  await o.tool('outlook_search',{query:'Alabama',limit:5});
  const r=await o.tool('outlook_open',{id:IDS.search[2]});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,400));
  assert.equal(r.result.subject,'search subject 2');assert.equal(r.result.message_count,3);assert.equal(r.result.folded,0,'the two folded messages were unfolded');
  const last=r.result.messages[2];
  assert.equal(last.from,'Rivera, Ana 2');assert.equal(last.to,'Rivera, Ana; board@example.org');assert.equal(last.cc,'gme@example.org');assert.equal(last.date,'Tue 11/12/2026 1:02 PM');
  assert.match(last.body,/^Body 2 of search subject 2\.\n\nPlease send the Alabama license verification form by Friday\./);
  assert.equal(last.earlier_messages_quoted_below,true);
  assert.deepEqual(r.result.messages[1].attachments,['Return to work note.pdf'],'a file name beside the message; never one from inside the body');
  const s=await o.state();
  assert.deepEqual(s.danger,[],'no reply, forward, flag, delete, checkbox, link or history button was pressed');
  assert.deepEqual(s.log,['search:Alabama','open:search subject 2']);
});

test('open: a row further down the list than is drawn; a single message; and folded messages left folded on request',async t=>{
  const o=await open(t);if(!o)return;
  await o.tool('outlook_search',{query:'Alabama',limit:5});
  const far=await o.tool('outlook_open',{id:IDS.search[33]});
  assert.equal(far.ok,true,JSON.stringify(far).slice(0,300));assert.equal(far.result.subject,'search subject 33');assert.equal(far.result.message_count,1);
  const folded=await o.tool('outlook_open',{id:IDS.search[4],whole_conversation:false});
  assert.equal(folded.ok,true);assert.equal(folded.result.folded,2);assert.equal(folded.result.messages[0].folded,true);assert.match(folded.result.messages[0].preview,/Folded preview 0/);
  assert.deepEqual((await o.state()).danger,[]);
});

test('open: an id from an earlier search is found again by running that search; an unknown id presses nothing',async t=>{
  const o=await open(t);if(!o)return;
  const again=await o.tool('outlook_open',{id:IDS.search[1],query:'Alabama'});
  assert.equal(again.ok,true,JSON.stringify(again).slice(0,300));assert.equal(again.result.subject,'search subject 1');
  const before=(await o.state()).log.length;
  const gone=await o.tool('outlook_open',{id:'A'.repeat(40)});
  assert.equal(gone.ok,false);assert.equal(gone.kind,'not_in_list');
  const bad=await o.tool('outlook_open',{id:'"]; drop'});
  assert.equal(bad.ok,false);
  const s=await o.state();assert.equal(s.log.length,before);assert.deepEqual(s.danger,[]);
});

test('only on Outlook: on any other site the reader refuses; and it never runs as anything but a page read',async t=>{
  const o=await open(t);if(!o)return;
  const r=await o.tool('outlook_search',{query:'x'},{standIn:false});
  assert.equal(r.ok,false);assert.match(r.error,/not Outlook/);
  assert.deepEqual((await o.state()).log,[]);
  for(const h of ['outlook.cloud.microsoft','outlook.office.com','outlook.office365.com','outlook.live.com'])assert.ok(OUTLOOK_HOST.test(h));
  for(const h of ['outlook.cloud.microsoft.evil.example','evil-outlook.office.com','login.microsoftonline.com'])assert.ok(!OUTLOOK_HOST.test(h));
});
