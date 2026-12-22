// A stand-in for writing mail in Outlook on the web (web 0.58.5 hotfix 10 and 11, Dec 22). Two pages, as the owner's pictures of
// that morning show them: mail beside the message list (/mail/...: rail, folders, ribbon, a list of messages, then the reading
// pane with the open conversation, each message with its own Reply, Reply all and Forward; ?compose=1 shows New mail's form there
// instead), and Outlook's own full-page form (/mail/deeplink/compose: ribbon and form only). A form arrives late, holds a
// signature, saves itself as a draft after typing, and a press on Send, Discard or anything else that must not be pressed
// records itself. Reply opens its form under that message, with the sender in To, and records which message it answers.
// Not a capture of the live page: the labels are Outlook's, the structure around them is a likeness.
const PAGE=`<!doctype html><meta charset="utf-8"><title>Mail - Test, Owner - Outlook</title>
<style>*{box-sizing:border-box}body{margin:0;font:12px sans-serif;height:100vh;overflow:hidden}#rib{display:flex;flex-wrap:wrap;gap:2px}#rib button{height:22px}
#main{display:flex;height:calc(100vh - 80px)}#rail{width:48px}#rail button{display:block;width:40px;height:30px}#fold{width:180px}#list{width:300px;overflow:auto}.row{height:78px;border-bottom:1px solid #ccc}
#pane{flex:1;display:flex;flex-direction:column}.line{display:flex;margin:4px}.well{border-bottom:1px solid #999;min-height:24px;flex:1}#sub{width:100%;height:28px}#body{flex:1;overflow:auto;border:1px solid #eee}</style>
<div id="rib" role="toolbar"></div><div id="main"></div>
<script>
window.__danger=[];window.__saved=null;
const full=location.pathname.endsWith('/deeplink/compose'),q=new URLSearchParams(location.search);
const add=(p,h)=>{const t=document.createElement('template');t.innerHTML=h;p.append(t.content);};
const rib=document.getElementById('rib'),main=document.getElementById('main');
for(const t of ['File','Message','Insert','Format text','Draw','Options'])add(rib,'<button role="tab">'+t+'</button>');
for(let i=0;i<(full?26:45);i++)add(rib,'<button aria-label="Tool '+i+'">t</button>');
if(!full){add(main,'<div id="rail" role="navigation"></div><div id="fold" role="tree"></div><div id="list"><div role="listbox" aria-label="Message list" id="rows"></div></div>');
  for(const t of ['Mail','Calendar','People','To Do','Apps'])add(document.getElementById('rail'),'<button aria-label="'+t+'">'+t[0]+'</button>');
  for(const t of ['Inbox','Sent Items','Drafts','Archive'])add(document.getElementById('fold'),'<div role="treeitem" tabindex="-1" aria-label="'+t+'">'+t+'</div>');
  for(let i=0;i<14;i++)add(document.getElementById('rows'),'<div class="row" role="option" tabindex="-1" aria-label="Sender '+i+' Subject '+i+' a long preview of message '+i+'"><button aria-label="Mark as unread">m</button><button aria-label="Expand conversation">e</button><div role="checkbox" aria-checked="false" tabindex="0" aria-label="Select a conversation">o</div><button aria-label="Flag this message">f</button><button aria-label="Pin this message">p</button><button aria-label="Delete">d</button></div>');}
const form=()=>{add(main,'<div id="pane" role="main"><div class="line"><button aria-label="Send" class="no">Send</button><button aria-label="More send options" class="no">v</button><button aria-label="Discard" class="no">d</button><span id="saved" role="status"></span></div>'+
  '<div class="line"><button aria-label="To">To</button><div class="well" id="to" role="textbox" contenteditable="true" aria-label="To"></div><button>Bcc</button></div>'+
  '<div class="line"><button aria-label="Cc">Cc</button><div class="well" role="textbox" contenteditable="true" aria-label="Cc"></div></div>'+
  '<div class="line"><input id="sub" type="text" aria-label="'+(q.get('subject')||'Subject')+'" placeholder="Add a subject" maxlength="255"></div>'+
  '<div id="body" role="textbox" contenteditable="true" aria-multiline="true" aria-label="'+(q.get('body')||'Message body, press Alt+F10 to exit')+'"><div><br></div><div id="Signature"><div>Old signature line</div></div></div></div>');
  for(const b of document.querySelectorAll('.no'))b.addEventListener('click',()=>window.__danger.push(b.getAttribute('aria-label')));
  let timer=null;const save=()=>{clearTimeout(timer);timer=setTimeout(()=>{window.__saved={subject:document.getElementById('sub').value,body:document.getElementById('body').innerText,to:document.getElementById('to').innerText.trim()};document.getElementById('saved').textContent='Draft saved';},400);};
  document.getElementById('sub').addEventListener('input',save);document.getElementById('body').addEventListener('input',save);};
const MAILS=[['Owner, The','Park, Lee','Thu 12/17/2026 2:05 PM','For your records.'],['Rivera, Ana','Owner, The','Wed 12/16/2026 9:28 AM','Please confirm the dates for the lift.']];
window.__reply=[];
const reply=(who,how,part)=>{window.__reply.push([who,how]);if(document.getElementById('body'))return;
  const host=document.createElement('div');(part||document.getElementById('conv')).append(host);
  add(host,'<div class="line"><button aria-label="Send" class="no">Send</button><button aria-label="Discard" class="no">d</button><span id="saved" role="status"></span></div>'+
    '<div class="line"><button aria-label="To">To</button><div class="well" id="to" role="textbox" contenteditable="true" aria-label="To"><span contenteditable="false">'+(how==='Forward'?'':MAILS[who==='ribbon'?0:who][0])+'</span></div><button>Cc</button><button>Bcc</button></div>'+
    '<div id="body" role="textbox" contenteditable="true" aria-multiline="true" aria-label="Message body, press Alt+F10 to exit" style="min-height:120px"><div><br></div></div>');
  for(const b of host.querySelectorAll('.no'))b.addEventListener('click',()=>window.__danger.push(b.getAttribute('aria-label')));
  let timer=null;document.getElementById('body').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{window.__saved={body:document.getElementById('body').innerText,to:document.getElementById('to').innerText.trim()};},400);});};
if(!full&&!q.get('compose')){
  for(const t of ['Reply','Reply all','Forward'])add(rib,'<button aria-label="'+t+'">'+t+'</button>');
  for(const b of rib.querySelectorAll('button[aria-label^="Reply"],button[aria-label="Forward"]'))b.addEventListener('click',()=>reply('ribbon',b.getAttribute('aria-label')));
  add(main,'<div id="pane" role="main" aria-label="Reading Pane" style="overflow:auto"><div id="conv"></div></div>');
  MAILS.slice(0,+(q.get('conv')||2)).forEach((m,i)=>{const part=document.createElement('div');part.setAttribute('data-itempart-id','p'+i);document.getElementById('conv').append(part);
    add(part,'<div><span>'+m[0]+'</span><div role="toolbar" aria-label="Message actions"><button aria-label="Reply">r</button><button aria-label="Reply all">a</button><button aria-label="Forward">f</button><button aria-label="More actions">.</button></div>'+
      '<div>To: '+m[1]+'</div><div>'+m[2]+'</div><div role="document" aria-label="Message body"><p>'+m[3]+'</p></div></div>');
    for(const b of part.querySelectorAll('[role=toolbar] button:not([aria-label^="More"])'))b.addEventListener('click',()=>setTimeout(()=>reply(i,b.getAttribute('aria-label'),part),+(q.get('late')||600)));});
}else if(location.pathname!=='/none')setTimeout(form,+(q.get('late')||(full?2500:900)));   // the live form takes seconds
</script>`;
module.exports={PAGE};
