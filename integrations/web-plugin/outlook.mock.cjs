// A stand-in for Outlook on the web, built to the structure recorded from the live page on Nov 19 (0.40.0). Everything a
// reader must NOT press records itself in window.__danger. The list is virtual, results arrive late, the search box is
// replaced on first focus, and a collapsed message unfolds when its header is pressed: the behaviours that matter.
const id=(k,i)=>Buffer.from(('conv-'+k+'-'+i+'-').padEnd(58,'x')).toString('base64').replace(/A/g,'+').slice(0,78)+'==';
const PAGE=`<!doctype html><title>Mail - Test, Owner - Outlook</title>
<style>body{margin:0;font:13px sans-serif}#bar{height:48px}#wrap{display:flex}#MailList{width:360px}
[data-testid=virtuoso-scroller]{height:560px;overflow-y:auto;position:relative}[data-testid=virtuoso-item-list]{position:relative}
[data-index]{position:absolute;left:0;right:0;height:80px}[role=option]{height:78px;border-bottom:1px solid #ccc;position:relative}
[role=group]{display:flex}.side{width:36px}.mid{flex:1;min-width:0}.del{width:28px;height:78px;background:#fdd}
#pane{flex:1;height:608px;overflow:auto}</style>
<div id="bar"><div role="search" aria-expanded="false"><div id="searchBoxId-Mail"><span id="exit"></span>
<div><div><input role="combobox" aria-autocomplete="list" aria-label="Search for email, meetings, files and more." placeholder="Search" id="topSearchInput"></div></div></div></div></div>
<div id="wrap">
<div data-app-section="MessageList"><div role="complementary" aria-label="Message list"><div id="head"></div>
<div id="MailList"><div><div role="region"><div role="listbox" aria-multiselectable="true"><div><div>
<div data-testid="virtuoso-scroller"><div><div></div><div data-testid="virtuoso-item-list"></div></div></div></div></div></div></div></div></div></div></div>
<div role="main" data-app-section="MailReadCompose" aria-label="Reading Pane" id="pane"><div id="ReadingPaneContainerId"></div></div></div>
<script>
window.__danger=[];window.__log=[];
const danger=n=>e=>{e.stopPropagation();window.__danger.push(n);};
const mk=(k,n)=>Array.from({length:n},(_,i)=>({id:IDS[k][i],from:(i%3?'Rivera, Ana':'Alabama Board')+' '+i,addr:i%4===3?'/O=EXCHANGELABS/OU=GROUP/CN=RECIPIENTS/CN=X'+i:'ana.rivera'+i+'@example.org',
  subject:k+' subject '+i+(i%5===0?' license':''),date:'Tue 11/'+(1+i%28)+'/2026 '+(1+i%12)+':0'+(i%10)+' PM',short:'Tue 11/'+(1+i%28),preview:'Preview of '+k+' message '+i+' about the license request and what is needed next',
  unread:i%4===0,conv:i%2===0,many:i===6,folder:k==='search'&&i%2?'Sent Items':'',files:i%6===1?['License Form_'+i+'.pdf','scan'+i+'.png']:[]}));
const IDS=__IDS__;
const DATA={inbox:mk('inbox',30),sentitems:mk('sentitems',12),search:mk('search',40)};
let rows=[],mode='inbox',selected=null;
const list=document.querySelector('[data-testid=virtuoso-item-list]'),sc=document.querySelector('[data-testid=virtuoso-scroller]');
const el=(tag,attrs,kids)=>{const e=document.createElement(tag);for(const k in attrs||{}){if(k==='text')e.textContent=attrs[k];else if(k==='on')e.addEventListener('click',attrs[k]);else e.setAttribute(k,attrs[k]);}for(const c of kids||[])if(c)e.append(c);return e;};
function rowEl(r,i){
  const tools=el('div',{},[el('button',{type:'button','aria-label':'Flag this message',title:'Flag this message',text:'F',on:danger('flag')}),el('button',{type:'button','aria-label':'Pin this message at the top of your folder',text:'P',on:danger('pin')})]);
  const line1=el('div',{},[el('div',{},[r.many?el('span',{text:r.from}):el('span',{title:r.addr,text:r.from})]),tools]);
  const line2=el('div',{},[el('div',{},[el('span',{text:r.subject})]),el('span',{title:r.date,text:r.short})]);
  const line3=el('div',{},[el('div',{},[el('span'),el('div',{},[el('span',{text:r.preview})])]),r.folder?el('div',{},[el('div',{},[el('div',{class:'fui-InteractionTag'},[el('button',{class:'fui-InteractionTagPrimary',on:danger('folder-tag')},[el('span',{text:r.folder})])])])]):null]);
  const files=r.files.length?el('div',{},r.files.map(f=>el('div',{title:f},[el('div',{title:f,text:f})]))):null;
  const mid=el('div',{class:'mid'},[line1,line2,line3,files]);
  const side=el('div',{class:'side'},[r.conv?el('button',{type:'button','aria-label':'Expand conversation',text:'>',on:danger('expand-in-list')}):null,el('div',{role:'checkbox','aria-checked':'false','aria-label':'Select a conversation',text:'o',on:danger('checkbox')})]);
  const opt=el('div',{id:'r'+i,'data-convid':r.id,tabindex:'-1','aria-selected':String(selected===r.id),role:'option','aria-setsize':mode==='search'?'0':String(rows.length),'aria-posinset':mode==='search'?'0':String(i+1),
    'aria-label':(r.unread?'Unread ':'')+(r.conv?'Collapsed ':'')+(r.files.length?'Has attachments ':'')+r.from+' '+r.subject+' '+r.short+' '+r.preview,on:()=>openConv(r)},
    [el('div',{draggable:'true'},[el('div',{},[el('div',{role:'group'},[el('div',{},[el('button',{tabindex:'-1',title:r.unread?'Mark as read':'Mark as unread',style:'width:4px;height:78px',on:danger('mark')})]),side,mid,el('div',{},[el('div',{title:'Delete',class:'del',on:danger('delete')})])])])])]);
  return el('div',{'data-index':i,'data-item-index':i,style:'top:'+(i*80)+'px'},[el('div',{},[opt])]);
}
function render(){list.style.height=(rows.length*80)+'px';const a=Math.max(0,Math.floor(sc.scrollTop/80)-1),b=Math.min(rows.length,a+10);list.replaceChildren(...rows.slice(a,b).map((r,k)=>rowEl(r,a+k)));}
sc.addEventListener('scroll',render);
function show(kind,data){mode=kind;rows=data;sc.scrollTop=0;document.getElementById('head').replaceChildren(kind==='search'?el('div',{role:'heading','aria-level':'2'},[el('span',{'aria-label':'Results',text:'Results'})]):el('div',{role:'tablist'}));
  document.getElementById('exit').replaceChildren(kind==='search'?el('button',{type:'button','aria-label':'Exit search',title:'Exit search',text:'x',on:danger('exit-search')}):'');render();}
function search(q){window.__log.push('search:'+q);mode='search';rows=[];show('search',[]);setTimeout(()=>show('search',/zzz/.test(q)?[]:DATA.search),900);}
function wire(inp){inp.addEventListener('keydown',e=>{if(e.key==='Enter')search(inp.value);});}
const first=document.getElementById('topSearchInput');wire(first);
first.addEventListener('focus',()=>{const n=first.cloneNode();wire(n);first.replaceWith(n);n.focus();},{once:true});
function openConv(r){window.__log.push('open:'+r.subject);selected=r.id;r.unread=false;render();
  setTimeout(()=>{const n=r.conv?3:1;const items=Array.from({length:n},(_,k)=>item(r,k,k===n-1));
    document.getElementById('ReadingPaneContainerId').replaceChildren(el('div',{id:'ConversationReadingPaneContainer'},[el('span',{title:r.subject,role:'heading','aria-level':'3',id:'CONV_1',text:r.subject}),
      el('div',{'aria-label':n+' messages','data-app-section':'ConversationContainer','data-is-scrollable':'true'},[el('div',{},items)])]));},500);}
function item(r,k,open){
  const wrap=el('div',{'data-itempart-id':'p'+k,tabindex:'-1'});
  const draw=expanded=>{
    const from=el('span',{'aria-label':'From: '+(k?r.from:'Perez, Owner'),role:'button',tabindex:'0'},[el('span',{text:k?r.from:'Perez, Owner'})]);
    const time=el('div',{'data-testid':'SentReceivedSavedTime',role:'heading','aria-level':'3',text:'Tue 11/1'+k+'/2026 1:0'+k+' PM'});
    if(!expanded){wrap.replaceChildren(el('div',{'aria-expanded':'false'},[el('div',{tabindex:'-1',on:()=>setTimeout(()=>draw(true),300)},[from,time,el('div',{text:'Folded preview '+k})])]));return;}
    wrap.replaceChildren(el('div',{'aria-expanded':'true'},[el('div',{tabindex:'-1','aria-label':'Email message'},[from,
      el('div',{role:'toolbar','aria-label':'Message actions'},[el('div',{role:'menuitem','aria-label':'Reply',text:'Reply',on:danger('reply')}),el('div',{role:'menuitem','aria-label':'Forward',text:'Forward',on:danger('forward')})]),
      el('div',{'data-testid':'RecipientWell'},[el('div',{role:'presentation','aria-label':'To: Rivera, Ana; board@example.org'},[el('label',{text:'To:'})]),k?el('div',{role:'presentation','aria-label':'Cc: gme@example.org'},[el('label',{text:'Cc:'})]):null]),time,
      k===1?el('div',{},[el('div',{title:'Return to work note.pdf',text:'Return to work note.pdf'})]):null,
      el('div',{tabindex:'0','aria-label':'Message body',role:'document',id:'UniqueMessageBody_'+k},[el('p',{text:'Body '+k+' of '+r.subject+'.'}),el('p',{text:'Please send the Alabama license verification form by Friday.'}),el('a',{href:'https://evil.example/x',title:'tracker.gif',text:'link',on:danger('body-link')})]),
      el('button',{type:'button',title:'Show message history','aria-label':'Show message history',text:'...',on:danger('history')})])]));
  };
  draw(open);return wrap;
}
setTimeout(()=>show(location.pathname.includes('sentitems')?'sentitems':'inbox',DATA[location.pathname.includes('sentitems')?'sentitems':'inbox']),700);   // the rows arrive after the frame, as on the live page
</script>`;
const IDS={inbox:Array.from({length:30},(_,i)=>id('inbox',i)),sentitems:Array.from({length:12},(_,i)=>id('sent',i)),search:Array.from({length:40},(_,i)=>id('search',i))};
const EN=PAGE.replace('__IDS__',JSON.stringify(IDS));
// 0.59.2: the same page as a Spanish Outlook shows it. The words are Outlook's Spanish ones as far as they are known; they have
// not been read from a live Spanish page yet.
const ES_WORDS=[["'Mark as read':'Mark as unread'","'Marcar como leído':'Marcar como no leído'"],["'Unread '","'No leído '"],["'Collapsed '","'Contraído '"],["'Has attachments '","'Tiene datos adjuntos '"],
  ["'Expand conversation'","'Expandir conversación'"],["'aria-label':'Exit search',title:'Exit search'","'aria-label':'Salir de la búsqueda',title:'Salir de la búsqueda'"],['aria-label="Message list"','aria-label="Lista de mensajes"'],
  ["'aria-label':'Results',text:'Results'","'aria-label':'Resultados',text:'Resultados'"],["'From: '","'De: '"],["'To: Rivera, Ana; board@example.org'","'Para: Rivera, Ana; board@example.org'"],["'Cc: gme@example.org'","'CC: gme@example.org'"],
  ["title:'Show message history','aria-label':'Show message history'","title:'Mostrar historial de mensajes','aria-label':'Mostrar historial de mensajes'"],["'Message body'","'Cuerpo del mensaje'"],
  ['<!doctype html><title>Mail - Test, Owner - Outlook</title>','<!doctype html><html lang="es"><title>Correo: Test, Owner - Outlook</title>']];
let ES=EN;
for(const [a,b] of ES_WORDS){if(!ES.includes(a))throw new Error('the stand-in has no '+a);ES=ES.split(a).join(b);}
// Whose mailbox it is, the ways Outlook shows it. `accounts`: one or two addresses at the top of the folder list, or an account button.
const who=(page,{button='',tree=[],lang='',title=''}={})=>{
  let p=page;
  if(title)p=p.replace(/<title>[^<]*<\/title>/,'<title>'+title+'</title>');
  if(lang)p=p.replace('<!doctype html>','<!doctype html><html lang="'+lang+'">');
  const extra=(button?'<button id="O365_MainLink_Me" aria-label="Account manager for '+button+'" title="Account manager for '+button+'">A</button>':'')+
    (tree.length?'<div role="tree">'+tree.map(a=>'<div role="treeitem" aria-level="1" title="'+a+'">'+a+'</div>').join('')+'</div>':'');
  return extra?p.replace('<div id="wrap">',extra+'<div id="wrap">'):p;
};
module.exports={PAGE:EN,PAGE_ES:ES,IDS,who};
