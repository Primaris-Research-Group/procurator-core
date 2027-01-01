"""PROCURATOR dashboard: the approval page of a sign-in on a picture (0.60.0, signin_point.py).

One picture of the website, taken on the owner's computer, with the places the assistant wants to use numbered on it. He reads the address,
moves a place by tapping it and then the right spot, and approves with his passkey; a later screen of the same sign-in needs one tap. While
the computer works the page waits and then draws itself again, so one link serves the whole sign-in. The picture is written into the page
itself (nothing else serves it) and is gone when the sign-in ends."""
import html
import json

from site_logins import site_domain


def esc(s):
    return html.escape('' if s is None else str(s), quote=True)


WORKING = ('preparing', 'surveying', 'filling', 'consulting')
WORKING_WORDS = {'preparing': 'Opening the sign-in page…', 'surveying': 'Opening the sign-in page and looking for the boxes (about half a minute)…',
                 'filling': 'Working on the page…', 'consulting': 'Done on the page. Looking at what the site shows now…'}
# why nothing was done at the last approval, above the new picture
NOT_DONE = {'page_changed': 'The page had changed since the picture, so nothing was typed. This is the page now.',
            'form_changed_while_typing': 'The page changed while I was typing, so I stopped. This is the page now.',
            'submit_never_enabled': 'The boxes were filled, but the button stayed grey. This is the page now.',
            'password_box_shows_text': 'The password was not typed: that box shows what is typed.',
            'mark_is_a_password_box': 'Nothing was typed: the place marked for the user ID is the password box.',
            'no_such_choice': 'The list on the page has no choice like the one you gave. Write it as the list shows it.'}
NOT_DONE_ELSE = 'Nothing was typed at a place that was not what it was marked as. This is the page now.'


def address(origin):
    """The address in large letters, the part that says whose website it is in bold."""
    from urllib.parse import urlsplit
    host = urlsplit(origin or '').netloc or '—'
    own = site_domain(origin) if origin else ''
    head = host[:-len(own)] if own and host.endswith(own) else ''
    return '<p class="pt-addr" id="pt-addr">%s<b>%s</b></p>' % (esc(head), esc(host[len(head):]))


def page(r, point, can, root, label_of_site=''):
    """The section for one request; r is signin_vault.view(), point is signin_point.view() or None."""
    state = r['state']
    data = {k: r[k] for k in ('id', 'entry', 'machine', 'machine_key', 'mode', 'state')}
    data.update(where=r['machine_label'])
    if point:
        data['point'] = {k: x for k, x in point.items() if k != 'shot'}
    head = '<h2>Sign-in request</h2><p class="pt-who"><b>%s</b> on your %s%s</p>' % (esc(r['label']), esc(r['machine_label']), (' · ' + esc(r['task'])) if r['task'] else '')
    body = ''
    if state in WORKING:
        body = '<p class="msg" role="status" id="pt-wait">%s</p>' % esc(WORKING_WORDS[state])
    elif state in ('waiting_owner', 'needs_ok', 'needs_code') and not point:
        body = '<p class="msg warn">The picture of that page is gone (the server was restarted). Ask for the sign-in again.</p>'
    elif state in ('waiting_owner', 'needs_ok', 'needs_code'):
        first = point['stage'] == 'first'
        body = address(point['origin'])
        if r.get('unsaved') or not point['known']:
            body += ('<div class="msg bad" role="alert"><b>This address is not saved with this login.</b> Read it letter by letter: a look-alike address would get the real password. '
                     'Approve only if that is the website you mean.</div>')
        if point['reason']:
            body += '<p class="msg warn">%s</p>' % esc(NOT_DONE.get(point['reason'], NOT_DONE_ELSE))
        if r.get('step') == 'check' and first:
            body += '<p class="msg warn">The site has an "I am human" box. Tick it in the PROCURATOR browser window on your %s first, tap New picture, then approve. The vault never ticks it.</p>' % esc(r['machine_label'])
        if point['lost']:
            body += '<p class="msg warn">I could not tell where to type. Add the places yourself: choose one below, then tap its spot on the picture.</p>'
        elif point['doubt']:
            body += '<p class="msg warn">I am not sure of these places. Look closely before you approve.</p>'
        if point['say']:
            body += '<p class="sub">The assistant says: %s</p>' % esc(point['say'])
        body += ('<div class="pt-view" id="pt-view" tabindex="0" role="group" aria-label="Picture of the page"><div class="pt-in" id="pt-in"><img id="pt-img" alt="The sign-in page as it is on your computer" src="data:image/jpeg;base64,%s"></div></div>'
                 '<div class="pt-tools"><button type="button" id="pt-less" aria-label="Smaller">−</button><button type="button" id="pt-more" aria-label="Larger">+</button>'
                 '<button type="button" id="pt-new">New picture</button></div>'
                 '<p class="pt-hint" id="pt-hint" role="status" aria-live="polite" hidden></p><ol class="pt-list" id="pt-list"></ol><div class="pt-add" id="pt-add"></div>') % point['shot']
        if not can:
            body += '<p class="msg warn">Approving needs a passkey sign-in. <a href="%s/signin?next=/vault/approve/%s">Sign in with a passkey</a>.</p>' % (root, esc(r['id']))
        elif state == 'needs_code':
            body += ('<form id="pt-code"><label for="pt-code-in">One-time code from the site</label><input id="pt-code-in" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="12">'
                     '<div class="actions"><button class="primary" type="submit">Send code</button><button class="danger" type="button" id="pt-stop">Stop</button></div></form>')
        else:
            ask = ('<p class="small">Your iPhone first offers this dashboard\'s own login: tap User ID, then <b>Passwords</b>, and pick the login for %s.</p>' % esc(r['label'])
                   + '<label for="pt-user">User ID</label><input id="pt-user" type="text" autocomplete="username" autocapitalize="none" spellcheck="false">'
                   '<label for="pt-pass">Password</label><input id="pt-pass" type="password" autocomplete="current-password" spellcheck="false">') if r['mode'] == 'ask' and first else ''
            body += ('<form id="pt-form">%s<div id="pt-extras"></div><div class="actions"><button class="primary" type="submit" id="pt-ok">%s</button><button class="danger" type="button" id="pt-stop">%s</button></div></form>'
                     % (ask, 'Approve with passkey' if point['passkey'] else 'Continue', 'Decline' if first else 'Stop'))
    return ('<section class="card wide" id="vault-point" data-request="%s">%s%s<p id="pt-msg" class="msg" role="status" aria-live="polite" tabindex="-1" hidden></p>'
            '<p class="sub"><a href="%s/vault">Vault</a></p></section>') % (esc(json.dumps(data)), head, body, root)


CSS = '''
.pt-who{margin:0 0 4px}.pt-addr{font-size:20px;line-height:1.25;overflow-wrap:anywhere;margin:0 0 8px;color:var(--muted)}.pt-addr b{color:var(--fg)}
.pt-view{overflow:auto;max-height:62vh;border:1px solid var(--line);border-radius:10px;background:#fff;-webkit-overflow-scrolling:touch}
.pt-view.placing{outline:3px solid var(--focus);outline-offset:1px;cursor:crosshair}
.pt-in{position:relative;transform-origin:0 0}.pt-in img{display:block;width:100%;height:auto}
.pt-m{position:absolute;width:44px;height:44px;margin:-22px 0 0 -22px;padding:0;background:transparent;border:0;border-radius:50%}
.pt-m i{position:absolute;inset:13px;border:2px solid #0A0C12;border-radius:50%;background:rgba(241,164,41,.55);box-shadow:0 0 0 2px #fff}
.pt-m b{position:absolute;left:31px;top:-5px;min-width:22px;height:22px;padding:0 6px;border-radius:11px;background:#0A0C12;color:#fff;font:700 13px/22px system-ui,sans-serif;white-space:nowrap;box-shadow:0 0 0 2px #fff}
.pt-m.on i{background:#F1A429}.pt-m.on b{background:#F1A429;color:#0A0C12}
.pt-tools{display:flex;gap:8px;margin:8px 0}.pt-tools button{min-width:44px;min-height:40px}#pt-new{margin-left:auto}
.pt-hint{margin:8px 0;font-weight:600}
#pt-list{list-style:none;margin:0;padding:0}.pt-list .x{min-width:44px;padding:0}.pt-m.l b{left:auto;right:31px}.pt-list li{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center;padding:8px 0;border-top:1px solid var(--line)}
.pt-list .n{flex:0 0 24px;height:24px;border-radius:12px;background:var(--signal);color:#0A0C12;font-weight:700;text-align:center;line-height:24px}
.pt-list .t{flex:1 1 150px;min-width:0;overflow-wrap:anywhere}.pt-list button{min-height:40px}.pt-list .note{flex:1 0 100%;font-size:14px;color:var(--warn)}.pt-list .note.bad{color:var(--bad)}
.pt-list label{flex:1 0 100%;display:flex;gap:8px;align-items:center;min-height:40px;color:var(--fg);font-size:14px}
.pt-add{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}.pt-add button{min-height:40px}
#vault-point form input[type=text],#vault-point form input[type=password]{width:100%;font-size:16px;padding:10px;border:1px solid var(--line2);border-radius:9px;background:var(--field);color:var(--fg)}
#vault-point form label{display:block;margin:10px 0 4px}
'''

JS = r'''
(function(){
// 0.60.0: the approval page of a sign-in on a picture. A tap moves a mark; nothing leaves this page but places, and values only sealed.
const box=document.querySelector('#vault-point');if(!box)return;
const V=window.procuratorVault,R=JSON.parse(box.dataset.request),$=s=>box.querySelector(s),msg=$('#pt-msg'),path='/vault/requests/'+R.id;
let P=R.point||null,busy=false,placing='',zoom=0;
const NAME={user_id:'User ID',password:'Password',code:'One-time code',extra:'Another box',extra2:'Another box',press:'Button to press'};
const WORK={preparing:'Opening the sign-in page…',surveying:'Opening the sign-in page and looking for the boxes (about half a minute)…',filling:'Working on the page…',consulting:'Done on the page. Looking at what the site shows now…'};
const say=(t,k)=>{msg.textContent=t;msg.className='msg '+(k||'');msg.hidden=!t;if(t&&k==='bad')msg.focus();};
const working=s=>['preparing','surveying','filling','consulting'].includes(s);
// the computer is at work: wait for the next thing to show, then draw the page again (one link for the whole sign-in)
function follow(state,text){
 say('');const w=$('#pt-wait')||msg;w.hidden=false;w.className='msg';w.textContent=text||WORK[state]||'';
 for(const e of box.querySelectorAll('.pt-view,.pt-tools,.pt-list,.pt-add,.pt-hint,form'))e.hidden=true;
 let n=0;const tick=async()=>{n++;try{const v=(await (await fetch('/assistant/dashboard/api'+path,{credentials:'same-origin'})).json()).request;
   if(v&&!working(v.state)){location.reload();return;}if(v&&WORK[v.state]&&n>1)w.textContent=WORK[v.state];}catch(e){}
  if(n<200)setTimeout(tick,1500);else location.reload();};setTimeout(tick,1500);}
if(working(R.state)){follow(R.state);return;}
if(!P||!$('#pt-view'))return;
const view=$('#pt-view'),inn=$('#pt-in'),hint=$('#pt-hint'),list=$('#pt-list'),add=$('#pt-add'),ok=$('#pt-ok');
// ---- the picture: zoomed so that the marks fill the width of the screen
function fit(){const k=P.marks,w=view.clientWidth||340;let x0=0,x1=P.w;if(k.length){x0=Math.min(...k.map(m=>m.x))-190;x1=Math.max(...k.map(m=>m.x))+190;}
 const span=Math.max(360,Math.min(P.w,x1-x0));zoom=Math.max(w/P.w,Math.min(2,w/span));size();
 if(k.length){view.scrollLeft=Math.max(0,(x0+x1)/2*zoom-w/2);view.scrollTop=Math.max(0,Math.min(...k.map(m=>m.y))*zoom-90);}}
function size(){inn.style.width=P.w*zoom+'px';inn.style.height=P.h*zoom+'px';}
function grow(f){const w=view.clientWidth,h=view.clientHeight,cx=(view.scrollLeft+w/2)/zoom,cy=(view.scrollTop+h/2)/zoom;zoom=Math.max(w/P.w,Math.min(3,zoom*f));size();view.scrollLeft=cx*zoom-w/2;view.scrollTop=cy*zoom-h/2;}
$('#pt-less').onclick=()=>grow(1/1.4);$('#pt-more').onclick=()=>grow(1.4);
// ---- the marks and what is known about each
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e;};
function notes(m){const o=[],n=m.notes||[];
 if(n.includes('frame_refused'))o.push(['This box belongs to another website that is not saved with this login. Nothing is typed there.',1]);
 if(n.includes('never'))o.push(['The vault never presses this button. Move it to the form\'s own button.',1]);
 if(n.includes('blank'))o.push(['I see nothing at this place. Move it, unless the picture shows it there.',1]);
 if(n.includes('notbutton'))o.push(['This is a box, not a button. Move it.',1]);
 if(n.includes('notbox'))o.push(['I cannot confirm that this is a box to type in. Move it if it is not.',0]);
 if(n.includes('shows'))o.push(['This box shows what is typed, so the password would be readable there.',1]);
 if(n.includes('frame'))o.push(['This box is in a part of the page that comes from another address of this login.',0]);
 return o;}
function draw(){
 for(const b of inn.querySelectorAll('.pt-m'))b.remove();list.textContent='';add.textContent='';
 for(const m of P.marks){
  const b=el('button','pt-m'+(placing===m.role?' on':'')+(m.x>P.w*.62?' l':''));b.type='button';b.style.left=m.x/P.w*100+'%';b.style.top=m.y/P.h*100+'%';b.setAttribute('aria-label',m.n+' '+NAME[m.role]);
  b.append(el('i'),el('b','',m.n+' '+NAME[m.role]));b.onclick=e=>{e.stopPropagation();choose(placing===m.role?'':m.role);};inn.appendChild(b);
  const li=el('li'),t=el('span','t');t.append(el('b','',NAME[m.role]));if(m.label)t.append(' ',el('span','sub','“'+m.label+'”'));
  const mv=el('button','',placing===m.role?'Cancel':'Move'),rm=el('button','x','✕');rm.setAttribute('aria-label','Remove '+NAME[m.role]);mv.type=rm.type='button';mv.onclick=()=>choose(placing===m.role?'':m.role);rm.onclick=()=>send(P.marks.filter(x=>x!==m));
  li.append(el('span','n',m.n),t,mv,rm);
  for(const [x,bad] of notes(m))li.append(el('span','note'+(bad?' bad':''),x));
  if((m.notes||[]).includes('shows')){const l=el('label'),c=el('input');c.type='checkbox';c.checked=!!m.clear;c.onchange=()=>send(P.marks.map(x=>x===m?{...x,clear:c.checked}:x));l.append(c,el('span','','Type the password there anyway'));li.append(l);}
  list.appendChild(li);}
 if(P.marks.some(m=>(m.notes||[]).includes('drawn')))list.appendChild(el('li','sub','This page draws its boxes itself, so nothing but your eyes can confirm these places.'));
 const have=P.marks.map(m=>m.role),can=(R.state==='needs_code'?['code','press']:['user_id','password','press','extra','extra2']).filter(r=>!have.includes(r)&&(r!=='extra2'||have.includes('extra')));
 if(can.length)add.append(el('span','sub','Add:'));
 for(const r of can){const b=el('button','',NAME[r]);b.type='button';if(placing===r)b.className='primary';b.onclick=()=>choose(placing===r?'':r);add.appendChild(b);}
 extras();
 if(ok){ok.textContent=P.passkey?'Approve with passkey':'Continue';ok.disabled=!P.marks.length||P.marks.some(m=>(m.notes||[]).some(n=>n==='frame_refused'||n==='never'||n==='notbutton'))||P.marks.some(m=>(m.notes||[]).includes('shows')&&!m.clear);}}
function choose(r){placing=r;view.classList.toggle('placing',!!r);hint.hidden=!r;hint.textContent=r?'Now tap the place on the picture: '+NAME[r]:'';draw();}
// other boxes the form needs: he types the value here, and it is sealed for that computer
function extras(){const h=$('#pt-extras');if(!h)return;const want=P.marks.filter(m=>m.role.startsWith('extra')),keep={};for(const i of h.querySelectorAll('input'))keep[i.dataset.role]=i.value;h.textContent='';
 for(const m of want){const l=el('label','',m.label||NAME[m.role]),i=el('input');i.type='text';i.id='pt-x-'+m.role;i.dataset.role=m.role;i.maxLength=200;i.value=keep[m.role]||'';i.autocomplete='off';l.htmlFor=i.id;h.append(l,i);}}
inn.addEventListener('click',e=>{if(!placing||busy)return;const q=$('#pt-img').getBoundingClientRect(),x=Math.round((e.clientX-q.left)/q.width*P.w),y=Math.round((e.clientY-q.top)/q.height*P.h);
 if(x<0||y<0||x>=P.w||y>=P.h)return;const r=placing,old=P.marks.find(m=>m.role===r);placing='';view.classList.remove('placing');hint.hidden=true;
 send([...P.marks.filter(m=>m.role!==r),{...(old||{role:r}),x,y,label:''}]);});
async function send(marks){if(busy)return;busy=true;const was=P.marks;P.marks=marks.map((m,i)=>({n:i+1,notes:[],...m}));draw();if(ok)ok.disabled=true;
 try{if(!marks.length){P.marks=was;throw new Error('Keep at least one place, or decline.');}
  P=(await V.post(path+'/point/move',{marks:marks.map(({role,x,y,label,clear})=>({role,x,y,label:label||'',clear:!!clear}))})).point;say('');}
 catch(err){P.marks=was;say(err.message,'bad');}finally{busy=false;draw();}}
$('#pt-new').onclick=async()=>{if(busy)return;busy=true;try{const j=await V.post(path+'/point/again',{});follow(j.state,j.message);}catch(err){say(err.message,'bad');}finally{busy=false;}};
const next=j=>{if(working(j.state))follow(j.state,j.message);else location.reload();};
const seal=(kind,data)=>window.__procuratorVaultSeal(R.machine_key,{v:1,kind,entry:R.entry,machine:R.machine,request:R.id},data);
// ---- approve, continue, code, stop
const form=$('#pt-form'),code=$('#pt-code'),stop=$('#pt-stop');
if(form)form.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;busy=true;ok.disabled=true;
 try{const body={marks_sha:P.marks_sha,picture:P.sha},x=[...box.querySelectorAll('#pt-extras input')],u=$('#pt-user'),w=$('#pt-pass');
  if(x.length){if(x.some(i=>!i.value.trim()))throw new Error('Fill the other boxes first.');body.extras=await seal('extras',Object.fromEntries(x.map(i=>[i.dataset.role,i.value.trim()])));}
  if(w){if(!w.value)throw new Error('Fill the password (your iPhone can do it).');body.once=await seal('once',{username:u.value,password:w.value});}
  if(P.passkey){const o=await V.post(path+'/approve/begin',body),c=await navigator.credentials.get(V.pubGet(o));if(w){w.value='';u.value='';}
   say('Approved. Working on your '+R.where+'…','');next(await V.post(path+'/approve',{...body,once:undefined,ceremony:o.ceremony,...V.asResp(c)}));}
  else{say('Working on your '+R.where+'…','');next(await V.post(path+'/point/tap',body));}
 }catch(err){say((window.__procuratorPasskeyError||(e=>e.message))(err),'bad');ok.disabled=false;}finally{busy=false;}});
if(code)code.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;const i=$('#pt-code-in'),v=i.value.trim();if(!/^[A-Za-z0-9-]{1,12}$/.test(v)){say('Enter the code exactly as you received it.','bad');return;}
 busy=true;try{const sealed=await seal('code',{code:v});i.value='';say('Working on your '+R.where+'…','');next(await V.post(path+'/code',{sealed}));}catch(err){say(err.message,'bad');}finally{busy=false;}});
if(stop)stop.addEventListener('click',async()=>{if(busy)return;busy=true;try{await V.post(path+'/decline',{});location.reload();}catch(err){say(err.message,'bad');}finally{busy=false;}});
draw();fit();addEventListener('resize',fit);
})();
'''
