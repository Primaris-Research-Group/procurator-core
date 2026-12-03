// 0.51.1: the nightly mirror's two reader operations (mirror_list, mirror_chat) against stand-in pages that load their data the
// way the sites do (the page fetches its own JSON; the reader only listens). Invented chats only. Needs Chrome:
// PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test runner.mirror.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH||'/app/node_modules/playwright-core');
const {run,mirrorCandidates,claudeTurns,mirrorEpoch}=require('./runner.cjs');

const T=Date.parse('2026-11-23T15:00:00Z')/1000;
const gptItem=(i)=>({id:`6900aaaa-0000-0000-0000-${String(i).padStart(12,'0')}`,title:`Lease question ${i}`,create_time:new Date((T-i*3600-60)*1000).toISOString(),
  update_time:new Date((T-i*3600)*1000).toISOString(),mapping:null,current_node:null,gizmo_id:i===2?'g-p-fixture123':null,is_archived:false,workspace_id:null});
const gptConversation={title:'Lease question 0',create_time:T-3600,update_time:T,current_node:'n3',mapping:{
  n0:{id:'n0',parent:null,message:null},
  n1:{id:'n1',parent:'n0',message:{author:{role:'user'},create_time:T-3500,content:{content_type:'text',parts:['Can the landlord keep the deposit?']},metadata:{}}},
  n2:{id:'n2',parent:'n1',message:{author:{role:'assistant'},create_time:T-3490,content:{content_type:'text',parts:['Only for damage beyond normal wear.']},metadata:{}}},
  n3:{id:'n3',parent:'n2',message:{author:{role:'user'},create_time:T-100,content:{content_type:'text',parts:['Thanks.']},metadata:{attachments:[{name:'lease.pdf',mime_type:'application/pdf'}]}}}}};
const CLAUDE_CHAT='5b0c0de0-1111-4222-8333-444455556666';
const claudeConvs=[0,1,2].map(i=>({uuid:i?`5b0c0de0-1111-4222-8333-00000000000${i}`:CLAUDE_CHAT,name:`Deposit draft ${i}`,model:'claude-x',created_at:new Date((T-i*7200-60)*1000).toISOString(),
  updated_at:new Date((T-i*7200)*1000).toISOString(),is_starred:false,project_uuid:null,current_leaf_message_uuid:'m'}));
const claudeProject={uuid:'0f0f0f0f-1111-4222-8333-444455556666',name:'Lease dispute project',created_at:new Date((T-99999)*1000).toISOString(),updated_at:new Date((T-50)*1000).toISOString(),is_private:true,docs_count:3};
const claudeConversation={uuid:CLAUDE_CHAT,name:'Deposit draft 0',created_at:new Date((T-7200)*1000).toISOString(),updated_at:new Date(T*1000).toISOString(),current_leaf_message_uuid:'c4',
  chat_messages:[{uuid:'c1',parent_message_uuid:'00000000-0000-4000-8000-000000000000',sender:'human',index:0,created_at:new Date((T-7000)*1000).toISOString(),content:[{type:'text',text:'Draft a deposit demand letter.'}],files_v2:[{file_name:'photos.zip'}]},
    {uuid:'c2',parent_message_uuid:'c1',sender:'assistant',index:1,created_at:new Date((T-6990)*1000).toISOString(),content:[{type:'text',text:'Here is a first draft.'},{type:'tool_use',name:'x'}]},
    {uuid:'c3x',parent_message_uuid:'c2',sender:'human',index:2,created_at:new Date((T-6000)*1000).toISOString(),content:[{type:'text',text:'An edited-away branch.'}]},
    {uuid:'c3',parent_message_uuid:'c2',sender:'human',index:2,created_at:new Date((T-5000)*1000).toISOString(),content:[{type:'text',text:'Make it firmer.'}]},
    {uuid:'c4',parent_message_uuid:'c3',sender:'assistant',index:3,created_at:new Date((T-4990)*1000).toISOString(),content:[{type:'text',text:'Firmer draft.'}]}]};

function gptHome(){return `<title>ChatGPT</title><nav id="side" style="height:200px;overflow:auto"><div id="list"></div></nav><main>Home</main><script>
let offset=0,loading=false;async function more(){if(loading)return;loading=true;const r=await fetch('/backend-api/conversations?offset='+offset+'&limit=20&order=updated');const j=await r.json();
for(const c of j.items){const a=document.createElement('a');a.href='/c/'+c.id;a.textContent=c.title;a.style.display='block';a.style.height='30px';document.getElementById('list').appendChild(a);}
offset+=j.items.length;loading=false;}
more();document.getElementById('side').addEventListener('scroll',e=>{const s=e.target;if(s.scrollTop+s.clientHeight>=s.scrollHeight-5)more();});</script>`;}
function gptChatPage(id){return `<title>Lease question 0 | ChatGPT</title><main id="m"></main><script>fetch('/backend-api/conversation/${id}').then(r=>r.json()).then(j=>{document.getElementById('m').textContent=j.title;});</script>`;}
function claudeHome(){return `<title>Recents - Claude</title><main id="m"></main><script>fetch('/api/frame/frames?limit=48&org=x').then(r=>r.json()).then(j=>{
for(const c of j.data.filter(x=>x.model)){const a=document.createElement('a');a.href='/chat/'+c.uuid;a.textContent=c.name;document.getElementById('m').appendChild(a);}});</script>`;}
function claudeChatPage(){return `<title>Deposit draft 0 - Claude</title><main id="m"></main><script>fetch('/api/organizations/0a0a0a0a-1111-4222-8333-444455556666/chat_conversations/${CLAUDE_CHAT}?tree=True').then(r=>r.json()).then(j=>{document.getElementById('m').textContent=j.name;});</script>`;}

async function lab(t,{gptPages=gptHome,variant=null}={}){
  const browser=await chromium.launch({executablePath:process.env.PROCURATOR_TEST_CHROME,headless:true});t.after(()=>browser.close());
  const page=await browser.newPage();const extra=[];
  await page.route('https://chatgpt.com/**',route=>{const u=new URL(route.request().url()),p=u.pathname;
    // Signed out, ChatGPT shows its logged-out home at the same address: no chats, a Log in and a Sign up button.
    if(variant==='signin')return route.fulfill({contentType:'text/html',body:'<title>ChatGPT</title><main><h1>What can I help with?</h1><button>Log in</button><button>Sign up for free</button></main>'});
    if(variant==='challenge')return route.fulfill({contentType:'text/html',body:'<title>Just a moment...</title><div id="challenge-form"></div>'});
    if(variant==='ratelimit')return route.fulfill({contentType:'text/html',body:'<title>ChatGPT</title><p>Too many requests. Please try again later.</p>'});
    if(p==='/backend-api/conversations'){const off=Number(u.searchParams.get('offset'));const items=off>=40?[]:Array.from({length:20},(_,k)=>gptItem(off+k));
      return route.fulfill({contentType:'application/json',body:JSON.stringify({items,total:40,limit:20,offset:off})});}
    if(p.startsWith('/backend-api/conversation/'))return route.fulfill({contentType:'application/json',body:JSON.stringify(gptConversation)});
    if(p.startsWith('/backend-api/'))return (extra.push(p),route.fulfill({contentType:'application/json',body:'{}'}));
    return route.fulfill({contentType:'text/html',body:p.startsWith('/c/')?gptChatPage(p.slice(3)):gptPages()});});
  await page.route('https://claude.ai/**',route=>{const p=new URL(route.request().url()).pathname;
    if(p==='/api/frame/frames')return route.fulfill({contentType:'application/json',body:JSON.stringify({data:[claudeProject,...claudeConvs]})});
    if(p.includes('/chat_conversations/'))return route.fulfill({contentType:'application/json',body:JSON.stringify(claudeConversation)});
    return route.fulfill({contentType:'text/html',body:p.startsWith('/chat/')?claudeChatPage():claudeHome()});});
  const connect=async()=>({contexts:()=>browser.contexts(),close:async()=>{}});
  return {page,connect,extra};
}
const go=(connect,input)=>run({connectUrl:'unused',mirror:true,...input},()=>{},connect);

test('only a mirror profile may run these',async t=>{
  const {connect}=await lab(t);
  const r=await run({connectUrl:'unused',operation:'mirror_list',service:'chatgpt'},()=>{},connect);
  assert.equal(r.kind,'mirror_profile_only');
});
test('ChatGPT list: the data the sidebar loads, paged by scrolling, newest first, only since the given time',async t=>{
  const {connect}=await lab(t);
  const r=await go(connect,{operation:'mirror_list',service:'chatgpt',since:T-30.5*3600,max:100});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(r.source,'page_data');
  assert.equal(r.conversations.length,31,'0..30 hours back: needs the second page');
  assert.equal(r.conversations[0].id,gptItem(0).id);assert.equal(r.conversations[0].updated,T);assert.equal(r.conversations[0].title,'Lease question 0');
  assert.equal(r.conversations[2].project,'g-p-fixture123');
  const few=await go(connect,{operation:'mirror_list',service:'chatgpt',since:0,max:5});
  assert.equal(few.conversations.length,5);
});
test('ChatGPT chat: the conversation data the page loads, current branch, times and file names',async t=>{
  const {connect}=await lab(t);
  const id=gptItem(0).id;
  const r=await go(connect,{operation:'mirror_chat',service:'chatgpt',id});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));assert.equal(r.extraction,'conversation_data');
  assert.deepEqual(r.turns.map(x=>x.role),['user','assistant','user']);
  assert.equal(r.turns[0].text,'Can the landlord keep the deposit?');assert.match(r.turns[2].text,/lease\.pdf/);
  assert.equal(r.updated,T);assert.equal(r.url,'https://chatgpt.com/c/'+id);
  assert.equal((await go(connect,{operation:'mirror_chat',service:'chatgpt',id:'bad id!'})).kind,'bad_chat_id');
});
test('Claude list keeps conversations and leaves out projects that share id, name and time',async t=>{
  const {connect}=await lab(t);
  const r=await go(connect,{operation:'mirror_list',service:'claude',since:0});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.deepEqual(r.conversations.map(c=>c.title),['Deposit draft 0','Deposit draft 1','Deposit draft 2']);
  assert(!JSON.stringify(r).includes('Lease dispute project'));
});
test('Claude chat: the branch that is shown, text blocks only, attachment names',async t=>{
  const {connect}=await lab(t);
  const r=await go(connect,{operation:'mirror_chat',service:'claude',id:CLAUDE_CHAT});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,300));
  assert.deepEqual(r.turns.map(x=>x.text),['Draft a deposit demand letter.','Here is a first draft.','Make it firmer.','Firmer draft.']);
  assert.deepEqual(r.turns[0].files,['photos.zip']);assert.equal(r.title,'Deposit draft 0');assert.equal(r.updated,T);
});
test('stop rules: sign-in page, challenge, rate limit',async t=>{
  for(const [variant,kind] of [['signin','signin_needed'],['challenge','challenge'],['ratelimit','rate_limited']]){
    const {connect}=await lab(t,{variant});
    assert.equal((await go(connect,{operation:'mirror_list',service:'chatgpt'})).kind,kind,variant);
    assert.equal((await go(connect,{operation:'mirror_chat',service:'chatgpt',id:gptItem(0).id})).kind,kind,variant+' (chat)');
  }
});
test('a chat that talks about rate limits or logging in does not stop the mirror',async t=>{
  const {connect}=await lab(t,{gptPages:()=>'<title>ChatGPT</title><nav><button>Log in to my bank (chat title)</button></nav><main>'+'Too many requests? Try again later. Unusual activity. '.repeat(5)+'</main><script>fetch("/backend-api/conversations?offset=0")</script>'});
  const r=await go(connect,{operation:'mirror_list',service:'chatgpt',since:0,max:3});
  assert.equal(r.ok,true,JSON.stringify(r).slice(0,200));
});
test('rendered links are the fallback when no data is seen',async t=>{
  const {connect}=await lab(t,{gptPages:()=>'<title>ChatGPT</title><nav><a href="/c/6900cccc-0000-0000-0000-000000000001">Plain link chat</a></nav>'});
  const r=await go(connect,{operation:'mirror_list',service:'chatgpt',since:T});
  assert.equal(r.source,'rendered');assert.deepEqual(r.conversations.map(c=>[c.title,c.updated]),[['Plain link chat',null]]);
});
test('pure helpers',()=>{
  assert.equal(mirrorEpoch('2026-11-23T15:00:00Z'),T);assert.equal(mirrorEpoch(T*1000),T);assert.equal(mirrorEpoch(''),null);
  assert.equal(mirrorCandidates('claude',{a:[claudeProject,claudeConvs[0]]}).length,2,'both look alike; the page links decide');
  assert.deepEqual(claudeTurns({chat_messages:[]}).turns,[]);
});
