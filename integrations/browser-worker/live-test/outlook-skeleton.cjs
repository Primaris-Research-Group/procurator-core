// PROCURATOR: the SHAPE of the Outlook page, without what the mail says (0.39.2 groundwork, Nov 19).
//
// Why: a dedicated Outlook reader has to know how Outlook's page is built (where the search box, the message list, a row's
// parts and the reading pane are). Claude cannot see the owner's Outlook, and must not: it is a work mailbox.
// This attaches to the assistant's own Chrome on this Mac (the one already signed in), reads the page's structure and writes
// it to a file with every piece of content masked. It presses nothing, types nothing and navigates nowhere.
//
// What is written:  element names, roles, structural ids and test ids, attribute NAMES, sizes and positions, counts.
// What is masked:   all text, labels, titles, hints: letters become x/X, digits 9 ("Xxxx Xxxxx 9/99"), except plain Outlook
//                   interface words (Search, Inbox, Unread, Reply ...). Field values: length only. Mail ids, addresses in
//                   links, and any id with digits: length only. Links: Microsoft host names and known path words only.
//   node outlook-skeleton.cjs OUT_DIR
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),readline=require('node:readline');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);

const VOCAB=`a all an and are as at be by for from has have in is it more new no not of on or the this to was with you your
 search mail email emails message messages list reading pane inbox sent items item drafts draft deleted junk archive archived folder folders
 favorites navigation reply replied forward forwarded filter filters sort sorted sorting date focused other subject body attachment attachments
 unread read flagged flag pinned pin selected select collapsed expanded collapse expand conversation conversations actions action options option
 close back results result top show hide history header content toolbar ribbon tab tabs home view help settings calendar people groups group
 meeting meetings files file suggestions suggested suggestion recent searches scope current mailbox everywhere clear exit open opened
 important importance high low external encrypted mention mentions category categories notes note outlook microsoft office app apps launcher
 menu button link image avatar profile picture account manager me my day today yesterday tomorrow week month older last earlier
 loading load press enter use arrow keys navigate navigated region main banner section heading level page pages of
 quick steps move delete deleted undo sweep report block print zoom immersive reader translate summary summarize copilot
 received cc bcc sender recipient recipients time has had contains contain includes include including only any
 previous next up down left right first collapsed newest oldest size name type
 compose discard send save add remove edit rename create
 notification notifications alert status online offline available busy away
 chat teams to do tasks onedrive word excel powerpoint
 minimize maximize restore pop out window dialog panel side left rail
 checkbox check checked unchecked toggle switch on off enabled disabled
 one two three four five
 press tab into then insert
 did mean showing see less
 and`.split(/\s+/).filter(Boolean);
const URL_VOCAB=`mail inbox sentitems drafts deleteditems junkemail archive search id q rp deeplink calendar people owa focused other 0 1
 compose read popout opx host files todo groups favorites notes clutter conversationhistory outbox scheduled msgfolderroot view item itemid
 query exsvurl ispopout path sxs`.split(/\s+/).filter(Boolean);
const SELECTORS=['#topSearchInput','input[role="combobox"]','[role="search"]','[role="searchbox"]','input[type="search"]','[role="listbox"]','[role="option"]',
 '[role="listbox"] [role="option"]','[role="option"][aria-selected="true"]','[data-convid]','[data-app-section]','[data-testid]','[data-automationid]',
 '[aria-label="Message list"]','[aria-label="Reading Pane"]','[aria-label="Message body"]','[role="document"]','[role="main"]','[role="complementary"]',
 '[role="navigation"]','[role="tree"]','[role="treeitem"]','[role="heading"]','[role="region"]','[role="tablist"]','[role="tab"]','[role="group"]','[role="list"]',
 '[role="listitem"]','[role="menuitem"]','[role="dialog"]','[role="grid"]','[role="row"]','[role="gridcell"]','[id^="UniqueMessageBody"]','[id*="MessageBody"]',
 '[id*="ReadingPane"]','[id*="MailList"]','[id*="ConversationReadingPane"]','[aria-label*="Search"]','button[aria-label="Search"]','[aria-label*="ttachment"]',
 'iframe','[contenteditable="true"]','[draggable="true"]','[aria-level]','time','[datetime]','[aria-expanded]','[aria-posinset]','[aria-setsize]','[data-is-scrollable]'];

// Runs INSIDE the page. Self-contained: everything it needs is declared in it or passed in `o`.
const SKELETON=o=>{
  const VOCAB=new Set(o.vocab),URLV=new Set(o.urlVocab);
  const MS=/(^|\.)(cloud\.microsoft|office\.com|office365\.com|live\.com|microsoft\.com|office\.net|outlook\.com|microsoftonline\.com)$/i;
  const shape=w=>w.replace(/[\s\S]/gu,ch=>/\p{Lu}/u.test(ch)?'X':/\p{L}/u.test(ch)?'x':/\p{N}/u.test(ch)?'9':/[\x21-\x7E]/.test(ch)?ch:'?');
  const mask=(s,limit=90)=>{
    s=String(s==null?'':s).replace(/\s+/g,' ').trim();if(!s)return '';
    const len=s.length;
    const out=s.slice(0,limit).split(' ').map(w=>{const m=/^([("'\[]*)([A-Za-z]+)([)"'\].,:;!?]*)$/.exec(w);return m&&VOCAB.has(m[2].toLowerCase())?w:shape(w);}).join(' ');
    return out+(len>limit?'...['+len+']':'');
  };
  const ident=v=>String(v).split(/\s+/).filter(Boolean).map(x=>{
    if(x.length<=40&&/^[A-Za-z][A-Za-z_\-]*$/.test(x))return x;
    if(/@/.test(x))return '<id:'+x.length+'>';
    const m=/^((?:[A-Za-z]{2,24}[_\-.:])+)/.exec(x);
    return m?m[1]+'<'+(x.length-m[1].length)+'>':'<id:'+x.length+'>';
  }).join(' ');
  const tok=v=>{v=String(v);return v.length<=60&&/^[A-Za-z0-9_.:\- ]*$/.test(v)&&!/\d{5,}/.test(v)?v:'<'+v.length+'>';};
  const urlMask=v=>{
    let u;try{u=new URL(v,location.href);}catch{return '<url:'+String(v).length+'>';}
    if(!/^https?:$/.test(u.protocol))return u.protocol+'<'+String(v).length+'>';
    const host=MS.test(u.hostname)?u.hostname:'<host>';
    const p=u.pathname.split('/').map(seg=>!seg?'':URLV.has(seg.toLowerCase())?seg:'<'+seg.length+'>').join('/');
    const q=[...new Set(u.searchParams.keys())].map(k=>(/^[A-Za-z_\-]{1,24}$/.test(k)?k:'<k>')+'=<'+String(u.searchParams.get(k)).length+'>').join('&');
    return (u.origin===location.origin?'':'//'+host)+p+(q?'?'+q:'')+(u.hash?'#<'+u.hash.length+'>':'');
  };
  const VERB=new Set(`role type aria-selected aria-expanded aria-checked aria-pressed aria-haspopup aria-level aria-multiselectable aria-orientation aria-hidden
   aria-modal aria-current aria-disabled aria-readonly aria-autocomplete aria-setsize aria-posinset aria-live aria-atomic aria-busy aria-sort aria-required aria-invalid
   aria-colcount aria-rowcount aria-colindex aria-rowindex tabindex contenteditable draggable autocomplete spellcheck maxlength dir disabled hidden readonly required
   checked selected open inert colspan rowspan scope target rel method inputmode loading decoding name autocapitalize autocorrect enterkeyhint multiple
   data-app-section data-testid data-test-id data-automationid data-automation-id data-tid data-is-focusable data-is-scrollable data-animatable data-focuszone-id
   data-tabster data-is-visible data-portal-element data-popper-placement data-max-width`.split(/\s+/).filter(Boolean));
  const IDS=new Set(['id','for','aria-controls','aria-owns','aria-labelledby','aria-describedby','aria-activedescendant','aria-details','aria-flowto','list','form','headers']);
  const TEXTY=new Set(['aria-label','title','placeholder','alt','aria-valuetext','aria-description','aria-roledescription','aria-placeholder','label','aria-keyshortcuts','datetime']);
  const URLS=new Set(['href','src','action','poster','data','formaction','cite','ping','xlink:href']);
  const SKIPA=new Set(['class','style','srcset','d','points','viewbox','xmlns','fill','stroke','transform','width','height','nonce','integrity','crossorigin','content','charset','sizes','focusable','xmlns:xlink','stroke-width','cx','cy','r','x','y','rx','ry','clip-rule','fill-rule']);
  const SKIPT=new Set(['script','style','link','meta','noscript','template','path','circle','rect','g','defs','lineargradient','stop','polygon','line','use','ellipse','mask','clippath','title','br','wbr']);
  const structural=e=>e.id||e.getAttribute('role')||e.hasAttribute('data-testid')||e.hasAttribute('data-app-section')||e.hasAttribute('data-automationid')||/^(input|textarea|button|select|main|nav|header|iframe|form|dialog)$/i.test(e.tagName);
  let active=document.activeElement;while(active&&active.shadowRoot&&active.shadowRoot.activeElement)active=active.shadowRoot.activeElement;
  const attrs=e=>{
    const out=[];
    for(const a of e.attributes){
      const n=a.name.toLowerCase(),v=a.value;
      if(SKIPA.has(n)||n.startsWith('on'))continue;
      if(n==='value')out.push('value=<'+v.length+'>');
      else if(IDS.has(n))out.push(n+'='+ident(v));
      else if(TEXTY.has(n))out.push(n+'="'+mask(v,n==='aria-label'&&/^(option|row|listitem|treeitem|gridcell)$/.test(e.getAttribute('role')||'')?400:90)+'"');
      else if(URLS.has(n))out.push(n+'='+urlMask(v));
      else if(VERB.has(n))out.push(n+(v===''?'':'='+tok(v)));
      else if(/^(true|false|-?\d{1,4})?$/.test(v))out.push(n+(v===''?'':'='+v));
      else out.push(n+'=<'+v.length+'>');
    }
    return out;
  };
  const sig=e=>e.tagName+'|'+(e.getAttribute('role')||'')+'|'+(e.getAttribute('data-testid')||e.getAttribute('data-app-section')||'')+'|'+[...e.attributes].map(a=>a.name).sort().join(',');
  const lines=[];let count=0,shadows=0,truncated=false,maxDepth=0;
  const line=(e,depth)=>{
    const tag=e.tagName.toLowerCase();
    const cls=String(e.getAttribute('class')||'').split(/\s+/).filter(c=>/^(ms|fui)-[A-Za-z\-]{2,40}$/.test(c)).slice(0,3).map(c=>'.'+c).join('');
    let text='';for(const n of e.childNodes)if(n.nodeType===3)text+=n.nodeValue+' ';
    text=mask(text,90);
    let box='';
    if(structural(e)){const r=e.getBoundingClientRect();box=e.getClientRects().length?' @'+[r.left,r.top,r.width,r.height].map(x=>Math.round(x)).join(','):' @hidden';}
    const a=attrs(e);
    return '  '.repeat(depth)+tag+cls+(a.length?' ['+a.join(' ')+']':'')+(text?' "'+text+'"':'')+box+(e===active?' *FOCUS':'');
  };
  const ROWISH=/^(option|row|listitem|treeitem)$/;
  const walk=(e,depth,inRow=false)=>{
    if(count>=o.maxNodes){truncated=true;return;}
    count++;maxDepth=Math.max(maxDepth,depth);lines.push(line(e,depth));
    const tag=e.tagName.toLowerCase();inRow=inRow||ROWISH.test(e.getAttribute('role')||'');
    if(depth>=90){lines.push('  '.repeat(depth+1)+'(deeper levels not listed)');return;}
    if(e.shadowRoot){shadows++;lines.push('  '.repeat(depth+1)+'#shadow-root');kids([...e.shadowRoot.children],depth+2,inRow);}
    if(tag==='iframe'){let d=null;try{d=e.contentDocument;}catch{}
      if(d&&d.body){lines.push('  '.repeat(depth+1)+'#document (same origin, '+d.body.querySelectorAll('*').length+' elements)');walk(d.body,depth+2);}
      else lines.push('  '.repeat(depth+1)+'#document (another origin: listed separately if it could be read)');return;}
    if(tag==='svg')return;
    kids([...e.children],depth+1,inRow);
  };
  const kids=(list,depth,inRow=false)=>{
    list=list.filter(c=>!SKIPT.has(c.tagName.toLowerCase()));
    for(let i=0;i<list.length;){
      const s=sig(list[i]);let j=i;while(j<list.length&&sig(list[j])===s)j++;
      // Every part of a message row is listed (they are few and each means something); long runs elsewhere are shortened.
      const keep=inRow?10:/^(option|row|listitem|treeitem|tab|menuitem)$/.test(list[i].getAttribute('role')||'')?3:2;
      for(let k=i;k<Math.min(j,i+keep);k++)walk(list[k],depth,inRow);
      if(j-i>keep)lines.push('  '.repeat(depth)+'... and '+(j-i-keep)+' more like the one above ('+list[i].tagName.toLowerCase()+')');
      i=j;
    }
  };
  if(document.body)walk(document.body,0);
  // Probes: counts and distinct structural values, cheap to compare between states.
  const all=[...document.querySelectorAll('*')];
  const hist=(get,cap=200)=>{const m=new Map();for(const e of all){const v=get(e);if(v)m.set(v,(m.get(v)||0)+1);}return Object.fromEntries([...m].sort((a,b)=>b[1]-a[1]).slice(0,cap));};
  const pathOf=e=>{const out=[];for(let x=e,i=0;x&&x.nodeType===1&&i<6;x=x.parentElement,i++){
    out.unshift(x.tagName.toLowerCase()+(x.id&&/^[A-Za-z][A-Za-z_\-]*$/.test(x.id)?'#'+x.id:'')+(x.getAttribute('role')?'[role='+tok(x.getAttribute('role'))+']':'')+(x.getAttribute('data-app-section')?'[section='+tok(x.getAttribute('data-app-section'))+']':'')+(x.getAttribute('data-testid')?'[testid='+tok(x.getAttribute('data-testid'))+']':''));}
    return out.join(' > ');};
  const counts={};for(const s of o.selectors){try{counts[s]=document.querySelectorAll(s).length;}catch{counts[s]=-1;}}
  const uiLabel=e=>{for(const n of ['aria-label','title','placeholder']){const v=e.getAttribute(n);if(v&&v.length<=60){const t=v.replace(/\s+/g,' ').trim();if(t&&mask(t)===t)return n+': '+t+'  <'+e.tagName.toLowerCase()+(e.getAttribute('role')?' role='+tok(e.getAttribute('role')):'')+'>';}}return null;};
  const scrollers=all.filter(e=>{if(e.scrollHeight<=e.clientHeight+40||e.clientHeight<80)return false;const y=getComputedStyle(e).overflowY;return y==='auto'||y==='scroll';})
    .slice(0,20).map(e=>({path:pathOf(e),client_height:e.clientHeight,scroll_height:e.scrollHeight,scroll_top:Math.round(e.scrollTop),children:e.children.length,options_inside:e.querySelectorAll('[role="option"]').length}));
  const rows=[...document.querySelectorAll('[role="option"]')].filter(e=>e.getClientRects().length).slice(0,6).map(e=>({path:pathOf(e),label:mask(e.getAttribute('aria-label'),400),
    label_length:(e.getAttribute('aria-label')||'').length,attribute_names:[...e.attributes].map(a=>a.name).sort(),descendants:e.querySelectorAll('*').length,
    text_parts:[...e.querySelectorAll('*')].filter(x=>x.children.length===0&&(x.textContent||'').trim()).slice(0,14).map(x=>x.tagName.toLowerCase()+(x.getAttribute('title')?'[title]':'')+': '+mask(x.textContent,60)),
    height:Math.round(e.getBoundingClientRect().height)}));
  return {lines,probes:{url:location.origin+urlMask(location.href),title:mask(document.title),elements:all.length,listed:count,truncated,deepest:maxDepth,open_shadow_roots:shadows,
    frames_in_page:document.querySelectorAll('iframe').length,counts,
    roles:hist(e=>e.getAttribute('role')&&tok(e.getAttribute('role')),80),
    app_sections:hist(e=>e.getAttribute('data-app-section')&&tok(e.getAttribute('data-app-section'))),
    test_ids:hist(e=>e.getAttribute('data-testid')&&tok(e.getAttribute('data-testid'))),
    automation_ids:hist(e=>(e.getAttribute('data-automationid')||e.getAttribute('data-automation-id'))&&tok(e.getAttribute('data-automationid')||e.getAttribute('data-automation-id'))),
    structural_ids:hist(e=>e.id&&/^[A-Za-z][A-Za-z_\-]{1,40}$/.test(e.id)?e.id:null,300),
    id_prefixes:hist(e=>e.id&&!/^[A-Za-z][A-Za-z_\-]{1,40}$/.test(e.id)?ident(e.id):null,120),
    interface_labels:hist(uiLabel,300),
    scrollable:scrollers,first_rows:rows,
    focus:active&&active!==document.body?{path:pathOf(active),tag:active.tagName.toLowerCase(),role:active.getAttribute('role')||'',value_length:('value' in active)?String(active.value||'').length:null}:null}};
};
const TYPED=()=>{let a=document.activeElement;while(a&&a.shadowRoot&&a.shadowRoot.activeElement)a=a.shadowRoot.activeElement;
  if(!a||!(a.tagName==='INPUT'||a.tagName==='TEXTAREA'||a.isContentEditable))return 0;return String(('value' in a?a.value:a.textContent)||'').length;};

const OUTLOOK=/^(outlook\.cloud\.microsoft|outlook\.office\.com|outlook\.office365\.com|outlook\.live\.com)$/i;
const isOutlook=u=>{try{const h=new URL(u).hostname;return OUTLOOK.test(h)||(!!process.env.PROCURATOR_CAPTURE_TEST_HOST&&h===process.env.PROCURATOR_CAPTURE_TEST_HOST);}catch{return false;}};
const get=(port,p)=>new Promise(r=>{const q=http.get({host:'127.0.0.1',port,path:p,timeout:500},s=>{let b='';s.on('data',c=>b+=c);s.on('end',()=>{try{r(JSON.parse(b));}catch{r(null);}});});q.on('error',()=>r(null));q.on('timeout',()=>{q.destroy();r(null);});});
async function findChrome(){
  const ports=[];for(let p=9301;p<9399;p++)ports.push(p);
  const lists=await Promise.all(ports.map(p=>get(p,'/json/list').then(l=>({p,l}))));
  const open=lists.filter(x=>Array.isArray(x.l));
  const hit=open.find(x=>x.l.some(t=>t.type==='page'&&isOutlook(t.url)));
  return {port:hit?hit.p:null,browsers:open.length};
}
async function capture(page,name,outDir){
  const parts=[];let probes=null;
  for(const f of page.frames().slice(0,10)){
    let r=null;try{r=await f.evaluate(SKELETON,{vocab:VOCAB,urlVocab:URL_VOCAB,selectors:SELECTORS,maxNodes:9000});}catch{}
    if(!r)continue;
    if(f===page.mainFrame())probes=r.probes;else if(r.probes.elements<15)continue;
    parts.push('===== '+(f===page.mainFrame()?'MAIN PAGE':'FRAME')+' · '+r.probes.url+' · '+r.probes.elements+' elements, '+r.probes.listed+' listed'+(r.probes.truncated?' (cut at the limit)':'')+' =====');
    parts.push(...r.lines,'');
    if(f!==page.mainFrame())parts.push('----- frame probes -----',JSON.stringify(r.probes,null,1),'');
  }
  if(!probes)throw new Error('The page could not be read.');
  fs.writeFileSync(path.join(outDir,name+'.tree.txt'),parts.join('\n'),{mode:0o600});
  fs.writeFileSync(path.join(outDir,name+'.probes.json'),JSON.stringify(probes,null,1),{mode:0o600});
  const c=probes.counts;
  console.log('   saved: '+probes.elements+' elements · search box '+(c['#topSearchInput']||c['input[role="combobox"]']||c['[role="searchbox"]']?'found':'NOT found')+' · message rows '+(c['[role="option"]']||c['[role="row"]']||0)+' · reading area '+(c['[role="document"]']||c['[aria-label="Reading Pane"]']||c['[aria-label="Message body"]']?'found':'not open'));
  return probes;
}
(async()=>{
  const outDir=process.argv[2];if(!outDir){console.error('usage: node outlook-skeleton.cjs OUT_DIR');process.exit(2);}
  const {port,browsers}=await findChrome();
  if(!port){
    console.log(browsers?'The assistant\'s browser is open on this Mac, but not on Outlook.':'The assistant\'s browser is not open on this Mac right now.');
    console.log('Ask PROCURATOR in Telegram:  open Outlook on the Mac and leave it open');
    console.log('When the Outlook window is up and shows your mail, run this again.');process.exit(1);
  }
  fs.mkdirSync(outDir,{recursive:true,mode:0o700});
  const browser=await chromium.connectOverCDP('http://127.0.0.1:'+port);
  const rl=readline.createInterface({input:process.stdin,output:process.stdout});
  let waiter=null;rl.on('line',()=>{const w=waiter;waiter=null;if(w)w();});rl.on('close',()=>{const w=waiter;waiter=null;if(w)w();});
  const enter=()=>new Promise(r=>{waiter=r;});
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  try{
    const page=browser.contexts().flatMap(c=>c.pages()).find(p=>isOutlook(p.url()));
    if(!page)throw new Error('The Outlook tab closed.');
    const typed=async()=>{let n=0;for(const f of page.frames().slice(0,10)){try{n=Math.max(n,await f.evaluate(TYPED));}catch{}}return n;};
    console.log('\nFound Outlook in the assistant\'s browser. This only looks at the page; it presses and types nothing.\n');
    console.log('1 of 3  The page as it is now');
    await capture(page,'1-as-found',outDir);
    console.log('\n2 of 3  In the Outlook window: click the search box and type any word. Do NOT press Return there yet.');
    console.log('        I will notice the typing by myself (waiting up to 2 minutes; press Return HERE to skip this one).');
    let skipped=false;const skip=enter().then(()=>{skipped=true;});
    const until=Date.now()+120000;let seen=false;
    while(Date.now()<until&&!skipped){if(await typed()>=2){seen=true;break;}await Promise.race([sleep(600),skip]);}
    waiter=null;
    if(seen){await sleep(1500);await capture(page,'2-typing-in-search',outDir);}else console.log('   skipped');
    console.log('\n3 of 3  Now press Return in Outlook to run the search, wait for the results, and click one result so it opens.');
    console.log('        Then come back and press Return HERE.');
    await enter();await sleep(500);
    await capture(page,'3-results-with-a-message-open',outDir);
    console.log('\nDone. Nothing was pressed, typed or changed in Outlook.');
  }catch(e){console.log('Stopped: '+String(e&&e.message||e).split('\n')[0]);process.exitCode=1;}
  finally{rl.close();await browser.close().catch(()=>{});}
})();
