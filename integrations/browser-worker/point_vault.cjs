'use strict';
// PROCURATOR vault: sign in at the places the owner approved on a picture (browser worker 1.9.9, web 0.60.0, Dec 31 2026).
//
// The owner: "I need a solution which works always on any webpage regardless of how the page is built. I want the AI to pick the fields
// directly under the supervision and approval of the user." Every earlier way needed the box to exist as something the page can list.
// This one uses what every page has: a picture, the mouse and the keyboard (hands.cjs).
//
//   open    the sign-in page (a fresh tab, or the page that is open), and its picture. Nothing is typed.
//   press   one step on the way to the form, at a place the sign-in agent marked: a press (Sign in, close a notice), a choice in a list (which
//           policy, which account), a scroll, or the website's front page. Nothing is typed.
//   fill    after the owner's passkey, checked by vault_machine.py: the user ID, the password or a code at the marks he approved, then the
//           press, then a new picture. The same step serves the next screen of the same sign-in.
//
// What does not depend on how a page is built stays: the address, https and its certificate; the place at each mark must still look as it
// did on the approved picture; a password goes into no box that would show it as text; no other company's sign-in; a human check is the
// owner's. vault_driver.cjs loads this file and is still the only program that types a saved password. Nothing here returns, logs or keeps
// a value; on later pictures every place that was typed into is covered before the picture leaves this computer.
module.exports=({H,SM,originOf,hostOf,siteOf,secure,anyPasswordTyped,wallState,sleep,at,note,TEST,KEY_DELAY})=>{
  const ROLES=new Set(['user_id','password','code','extra','extra2','press']);
  const words=(...v)=>v.map(x=>String(x||'')).join(' ').replace(/\s+/g,' ').trim();
  const human=/captcha|not a robot|i am (?:a )?human|human check|press (?:and|&) hold|slide to (?:verify|unlock)|no soy un robot/i;
  // a press is refused by its words: the element's own, and what the agent called it (on a drawn page that is all there is)
  function refusedPress(what,label,stage){
    const own=words(what.label),said=words(label),all=[own,said].filter(Boolean);
    if(what.kind==='password'||what.kind==='text')return 'press_target_not_a_button';
    if(what.disabled&&stage==='before')return 'press_target_not_usable';     // after: many forms wake their button up once the boxes are filled
    if(!all.length)return 'press_target_has_no_label';
    for(const t of all){const e=SM.es(t);if(human.test(t)||human.test(e))return 'site_wants_human_check';if(SM.SOCIAL.test(t)||SM.SOCIAL.test(e))return 'press_refused_social_sign_in';
      if((SM.DENY.test(t)||SM.DENY.test(e))&&!SM.SIGNIN_WORDS.test(e)&&!(stage==='before'&&/cookie/i.test(e)))return 'press_refused_label';}
    return null;
  }
  // Wait until two pictures in a row are alike (a page still drawing its form is not shown to anyone), at most ms.
  async function calmPicture(page,ms,o){
    const end=Date.now()+ms;let last=await H.picture(page,{...o,jpeg:false});
    for(;;){await sleep(450);const now=await H.picture(page,{...o,jpeg:false});
      if(H.place(last.sig,now.sig,{x:0,y:0,w:now.w,h:now.h})<0.01||Date.now()>=end)return now;last=now;}
  }
  // The places typed into so far, covered while the picture is taken, as long as they still show what was typed there.
  const shade=async(page,areas)=>{await page.evaluate(list=>{const r=document.createElement('div');r.id='__owner_shade';r.setAttribute('aria-hidden','true');r.style.cssText='position:fixed;inset:0;pointer-events:none;z-index:2147483647';
    for(const a of list){const d=document.createElement('div');d.style.cssText=`position:fixed;left:${a.x}px;top:${a.y}px;width:${a.w}px;height:${a.h}px;background:#888`;r.appendChild(d);}document.documentElement.appendChild(r);},areas);};
  const unshade=page=>page.evaluate(()=>document.getElementById('__owner_shade')?.remove()).catch(()=>{});
  const EVERY_BOX='input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=button]),textarea';
  const HIDE_USER=u=>{const K=Symbol.for('owner.user'),keep=[];if(!u||u.length<3||!document.body)return;const low=u.toLowerCase(),w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;
    while((t=w.nextNode()))if(t.nodeValue&&t.nodeValue.toLowerCase().includes(low)){keep.push([t,t.nodeValue]);const i=t.nodeValue.toLowerCase().split(low);let v='',p=0;for(let k=0;k<i.length;k++){v+=t.nodeValue.slice(p,p+i[k].length)+(k<i.length-1?'•••':'');p+=i[k].length+low.length;}t.nodeValue=v;}window[K]=keep;};
  const SHOW_USER=()=>{const K=Symbol.for('owner.user');for(const [t,v] of window[K]||[])t.nodeValue=v;delete window[K];};
  async function shown(page,{ms=5000,typed=null,user=''}={}){
    const o={quality:75,secrets:typed?EVERY_BOX:H.SECRET_BOXES};
    await calmPicture(page,ms,o);
    let areas=[];
    if(typed&&typed.areas.length){const now=await H.picture(page,{...o,jpeg:false});areas=typed.areas.filter(a=>H.place(typed.sig,now.sig,a.pic)<0.5);}
    // What a later step is compared with is the page as it is, without the grey: a box that was filled and covered is still the same place.
    // That comparison stays on this computer; what leaves it is the covered picture.
    const plain=typed?await H.picture(page,{jpeg:false}):null;
    if(areas.length)await shade(page,areas.map(a=>a.page));
    for(const f of user?page.frames():[])await f.evaluate(HIDE_USER,user).catch(()=>{});
    try{const p=await H.picture(page,o);return {shot:p.jpeg.toString('base64'),sha:p.sha,sig:plain&&plain.w===p.w&&plain.h===p.h?plain.sig:p.sig,w:p.w,h:p.h};}
    finally{for(const f of user?page.frames():[])await f.evaluate(SHOW_USER).catch(()=>{});if(areas.length)await unshade(page);}
  }
  // Is this page one the login may be used on? The saved addresses; another address of the SAME website (named to the owner, who signs it);
  // any other only when he switched that on at this computer.
  async function addressOf(page,origins,any){
    const origin=originOf(page.url());
    if(!(page.url().startsWith('https://')||TEST.has(origin)))return {ok:false,reason:'not_https',origin};
    if(!(await secure(page)))return {ok:false,reason:'certificate_problem',origin};
    if(origins.includes(origin))return {ok:true,origin};
    const same=origins.some(o=>siteOf(hostOf(o))===siteOf(hostOf(origin)));
    if(same||any)return {ok:true,origin,off_list:true,...(same?{same_site:true}:{})};
    return {ok:false,reason:'sign_in_moved_to_other_site',origin};
  }
  // A box inside a frame of another website is typed into only when that address belongs to this login too (or he switched any address on here).
  // how much had changed, for this computer's own log
  const why=c=>c.now?{share:Math.round((c.share||0)*100)/100,mark:c.mark,size:[c.now.w,c.now.h],was:c.was}:undefined;
  const frameOk=(frame,origin,input)=>!frame||frame===origin||(input.origins||[]).includes(frame)||[origin,...(input.origins||[])].some(o=>siteOf(hostOf(o))===siteOf(hostOf(frame)))||input.any_address===true;
  // What Chrome says is at each mark, for the owner's page and the agent's second look: what it is, never what it holds.
  async function marksOnce(page,input){
    const list=(Array.isArray(input.marks)?input.marks:[]).slice(0,6),origin=originOf(page.url()),c=await H.checkMarks(page,input.sig,list);
    if(!c.ok)return {ok:false,reason:c.why==='page_changed'?'place_changed':c.why,changed:why(c)};
    return {ok:true,marks:c.points.map((p,i)=>({role:String(list[i].role||''),kind:p.what.kind,tag:String(p.what.tag||'').slice(0,20),label:words(p.what.label).slice(0,80),frame:p.what.frame||'',filled:p.what.filled===true,disabled:p.what.disabled===true,
      ...(frameOk(p.what.frame,origin,input)?{}:{frame_refused:true}),...(list[i].role==='press'?{problem:refusedPress(p.what,list[i].label,'after')||''}:{})}))};
  }
  // A page whose words or parts read like a human check is waited for (many let an ordinary browser through by themselves) and then SHOWN, with
  // `wall`: a form that mentions "robots" in small print reads the same to a script and looks quite different. The model says which it is
  // (signin_point.py: human_check); nothing here ever presses a check.
  // A page that loads while it is read takes the reading with it ("Execution context was destroyed"): read again once it stands.
  const LOADING=/context was destroyed|because of a navigation|frame (?:was|got) detached|navigating/i;
  const steady=fn=>async(page,...a)=>{for(let n=0;;n++){try{return await fn(page,...a);}catch(e){if(n>=4||page.isClosed()||!LOADING.test(String(e&&e.message)))throw e;note(e);
    await page.waitForLoadState('domcontentloaded',{timeout:12000}).catch(()=>{});await sleep(900);}}};
  async function lookOnce(page,input,extra={}){
    const wall=await wallState(page,4000)==='stays';
    const a=await addressOf(page,input.origins||[],input.any_address===true);if(!a.ok)return a;
    if(await anyPasswordTyped(page))return {ok:false,reason:'password_on_page',origin:a.origin};
    const s=await shown(page);
    if(originOf(page.url())!==a.origin)return await lookOnce(page,input,extra);     // it moved while it was read
    return {...a,...extra,...s,...(wall?{wall:true}:{})};
  }
  const look=steady(lookOnce);
  // Some pages lay their own words over a box, or keep it "read only" until it is clicked. There the click is made first, and what then has
  // the keyboard decides: 'password', 'text', or '' (no box took it, so nothing is typed).
  async function focusKind(page){
    for(const f of page.frames()){
      const k=await f.evaluate(()=>{let e=document.hasFocus()?document.activeElement:null;while(e&&e.shadowRoot&&e.shadowRoot.activeElement)e=e.shadowRoot.activeElement;if(!e||e===document.body||e.tagName==='IFRAME')return '';
        const t=(e.type||'').toLowerCase();if(e.disabled||e.readOnly)return '';if(e.tagName==='INPUT')return t==='password'?'password':['text','email','tel','number','search','url',''].includes(t)?'text':'';return e.tagName==='TEXTAREA'||e.isContentEditable?'text':'';}).catch(()=>'');
      if(k)return {kind:k,frame:f===page.mainFrame()?'':originOf(f.url())};
    }
    return {kind:'',frame:''};
  }
  const scroll=async(page,dir)=>{const v=await page.evaluate(()=>[innerWidth,innerHeight]);await page.mouse.move(v[0]/2,v[1]/2);await page.mouse.wheel(0,(dir==='up'?-1:1)*Math.round(v[1]*0.6));await sleep(400);};
  // The website's own front page: the way in when a saved address is old or shows no form. www first; a shared sign-in service has only its own.
  const homesOf=u=>{const o=originOf(u),h=hostOf(u);if(TEST.has(o))return [o+'/'];const s=siteOf(h);return !s||s===h&&s.split('.').length>2?[o+'/']:['https://www.'+s+'/','https://'+s+'/'];};
  async function goHome(page,input){
    for(const u of homesOf(String(input.login_url||''))){at('pt_press:home');
      const r=await page.goto(u,{waitUntil:'domcontentloaded',timeout:20000}).catch(e=>{note(e);return null;});
      if(r&&r.status()<400){await page.waitForLoadState('load',{timeout:6000}).catch(()=>{});await sleep(600);return true;}}
    return false;
  }
  async function press(page,input){
    if(await anyPasswordTyped(page))return {ok:false,reason:'password_on_page'};
    const a=await addressOf(page,input.origins||[],input.any_address===true);if(!a.ok)return a;
    if(input.scroll==='none')return await look(page,input);        // the page once more, nothing pressed
    if(input.scroll==='down'||input.scroll==='up'){await scroll(page,input.scroll);return await look(page,input);}
    if(input.home===true)return await goHome(page,input)?await look(page,input):{ok:false,reason:'page_did_not_load',origin:originOf(page.url())};
    const m={x:Number(input.mark&&input.mark.x),y:Number(input.mark&&input.mark.y)},c=await H.checkMarks(page,input.sig,[m]);
    if(!c.ok){
      // Nothing is typed yet and nobody approved a picture: when the element there is called what the agent called it, it is the one it saw
      const q=c.why==='page_changed'&&c.now&&H.okMark(m,c.now)?H.toPage(m,c.now,c.now.view):null,w=q&&await H.under(page,q.x,q.y);
      if(!w||w.kind!=='control'||!H.sameWords(w.label,input.label))return {ok:false,reason:c.why==='page_changed'?'place_changed':c.why,changed:why(c)};
      c.points=[{...q,what:w}];
    }
    const p=c.points[0],want=typeof input.choose==='string'?input.choose:'';
    if(p.what.frame&&siteOf(hostOf(p.what.frame))!==siteOf(hostOf(a.origin)))return {ok:false,reason:'press_target_in_other_site'};
    if(p.what.tag==='select'){
      const l=await H.choose(page,p,want);
      if(!l.chosen)return {ok:false,reason:want?'press_no_such_choice':'press_target_is_a_list',choices:l.choices||[],now:l.now||''};
      at('pt_press:choose');await sleep(600);return await look(page,input);
    }
    // a list the page draws itself is opened by a press; its choices are on the next picture
    const opens=want&&(p.what.role==='combobox'||p.what.readonly)&&p.what.kind!=='password'&&!p.what.disabled,no=opens?null:refusedPress(p.what,input.label,'before');if(no)return {ok:false,reason:no};
    const tabs=new Set(page.context().pages());
    at('pt_press:press');await H.press(page,p);
    await sleep(500);await page.waitForLoadState('domcontentloaded',{timeout:12000}).catch(()=>{});await sleep(500);
    // Many sites open their sign-in in a new tab. It becomes the page of this sign-in when it is on an address of this login; else it is closed.
    const fresh=page.context().pages().filter(q=>!tabs.has(q)&&!q.isClosed()).pop();
    if(fresh){
      at('pt_press:new_tab');await fresh.waitForURL(u=>/^https?:/i.test(String(u)),{timeout:8000}).catch(()=>{});await fresh.waitForLoadState('domcontentloaded',{timeout:12000}).catch(()=>{});await sleep(700);
      const o=await look(fresh,input).catch(e=>{note(e);return {ok:false};});
      for(const q of page.context().pages())if(q!==(o.ok?fresh:page)&&!q.isClosed())await q.close().catch(()=>{});
      if(o.ok)return o;
    }
    return await look(page,input);
  }
  async function fill(page,input){
    const secret=input.secret||{},value={user_id:String(secret.username||''),password:String(secret.password||''),code:String(secret.code||''),extra:String(secret.extra||''),extra2:String(secret.extra2||'')};
    const marks=(Array.isArray(input.marks)?input.marks:[]).slice(0,6),roles=marks.map(m=>m&&m.role);
    if(!marks.length||roles.some(r=>!ROLES.has(r))||new Set(roles).size!==roles.length)return {status:'refused',reason:'marks_malformed',typed:false};
    const origin=originOf(page.url());
    if(origin!==input.origin)return {status:'refused',reason:'wrong_address',typed:false,origin};
    if(!(page.url().startsWith('https://')||TEST.has(origin)))return {status:'refused',reason:'not_https',typed:false};
    if(!(await secure(page)))return {status:'refused',reason:'certificate_problem',typed:false};
    if(marks.some(m=>m.role==='user_id')&&!value.user_id)return {status:'refused',reason:'no_user_id_saved',typed:false};
    if(marks.some(m=>m.role==='code')&&!value.code)return {status:'refused',reason:'no_code_given',typed:false};
    if(marks.some(m=>m.role.startsWith('extra')&&!value[m.role]))return {status:'refused',reason:'extra_value_missing',typed:false};
    at('pt_fill:check');
    const c=await H.checkMarks(page,input.sig,marks);
    if(!c.ok)return {status:'place_changed',reason:c.why,typed:false,changed:why(c)};
    // Everything is checked before the first key.
    for(const [i,m] of marks.entries()){
      const w=c.points[i].what;
      if((w.frame||'')!==(m.frame||''))return {status:'refused',reason:'box_in_another_frame',typed:false,origin:w.frame||''};
      if(m.role!=='press'&&!frameOk(w.frame,origin,input))return {status:'refused',reason:'box_in_frame_of_other_site',typed:false,origin:w.frame};
      if(m.role==='press'){const no=refusedPress(w,m.label,'after');if(no)return {status:'refused',reason:no,typed:false};continue;}
      if(human.test(words(w.label)))return {status:'refused',reason:'site_wants_human_check',typed:false};
      const list=m.role.startsWith('extra')&&w.tag==='select';
      if(w.kind==='nothing')return {status:'refused',reason:'mark_is_not_a_box',typed:false};
      w.loose=!list&&(w.kind==='control'||w.kind==='words'||w.readonly===true);
      if(w.disabled)return {status:'refused',reason:'box_not_usable',typed:false};
      if(m.role==='password'&&w.kind==='text'&&!(input.signed===true&&m.clear===true))return {status:'refused',reason:'password_box_shows_text',typed:false};
      if(m.role==='user_id'&&w.kind==='password')return {status:'refused',reason:'mark_is_a_password_box',typed:false};
    }
    const first={...c,sig:c.now.sig},order=['extra','extra2','user_id','password','code'],k=c.now.w/c.now.view.width;let typed=false,begun=false;const spots=[],filled=[];let last='';
    // the places typed into so far, as they look now: covered on the next picture
    const coverOf=async()=>{const after=await H.picture(page,{jpeg:false,secrets:EVERY_BOX}),sees=p=>{const x=p.what.box&&p.what.kind!=='drawn'&&p.what.box.w<700?{x:p.what.box.x,y:p.what.box.y,w:p.what.box.w,h:p.what.box.h}:{x:p.x-260,y:p.y-22,w:520,h:44};
      return {page:x,pic:{x:Math.max(0,x.x*k),y:Math.max(0,x.y*k),w:x.w*k,h:x.h*k},...(p.what.kind==='drawn'?{drawn:true}:{})};};
      const at=[];for(const p of spots)at.push(sees(await H.whereNow(page,p)||p));return {sig:after.sig,areas:at,pic:after};};
    for(const role of order){
      const i=marks.findIndex(m=>m.role===role);if(i<0)continue;let p=c.points[i];if(last)filled.push(last);last=role;
      at('pt_fill:'+role);
      if(begun&&!await H.stillThere(page,p,marks[i],first)){p=await H.whereNow(page,p);if(!p)return {status:'place_changed',reason:'form_changed_while_typing',typed,filled,...await afterShot(page,await coverOf(),value.user_id)};}      // moved by what was typed: the same element, where it is now
      begun=true;const before=typed;typed=typed||role==='password';
      if(p.what.tag==='select'){                    // an ordinary list: the choice with these words
        const l=await H.choose(page,p,value[role]);if(!l.chosen)return {status:'refused',reason:'no_such_choice',typed:before};
        await sleep(150);spots.push(p);continue;
      }
      if(p.what.loose){
        await H.press(page,p);await sleep(300);const f=await focusKind(page),clear=marks[i].clear===true&&input.signed===true;
        if(!f.kind||(role==='password'&&f.kind!=='password'&&!clear)||(role==='user_id'&&f.kind==='password')||!frameOk(f.frame,origin,input))return {status:'refused',reason:'mark_is_not_a_box',typed:before};
        await H.type(page,value[role],{delay:KEY_DELAY});await sleep(80);spots.push(p);continue;
      }
      // a drawn place has no box to read back: what is typed must show there, or it went nowhere and nothing more is typed
      let blank=null;const spot=p.what.kind==='drawn'?H.aroundMark(marks[i],p.what,c.now,c.now.view):null;
      if(spot){await H.press(page,p);await sleep(200);blank=await H.picture(page,{jpeg:false});}
      await H.typeAt(page,p,value[role],{delay:KEY_DELAY,wait:200,clear:p.what.filled===true});
      if(spot){await sleep(120);const now=await H.picture(page,{jpeg:false});if(H.place(blank.sig,now.sig,spot)===0)return {status:'refused',reason:'not_typed_as_expected',typed};}
      spots.push(p);
      const now=await H.under(page,p.x,p.y,{expect:value[role]});
      if(now.kind==='text'&&now.holds===false)return {status:'refused',reason:'not_typed_as_expected',typed};
    }
    const cover=await coverOf(),after=cover.pic;
    const i=marks.findIndex(m=>m.role==='press');
    at('pt_fill:press');
    if(i>=0){
      // the button may only just have woken up (it waits for the boxes); a drawn one is pressed where he approved it
      let p=c.points[i];
      if(!await H.stillThere(page,p,marks[i],first))p=await H.whereNow(page,p);
      if(!p)return {status:'place_changed',reason:'form_changed_while_typing',typed,filled:[...filled,last].filter(Boolean),...await afterShot(page,cover,value.user_id)};
      for(let n=0;n<12;n++){const w=await H.under(page,p.x,p.y),no=refusedPress({...w,disabled:false},marks[i].label,'after');
        if(no)return {status:'refused',reason:no,typed,...await afterShot(page,cover,value.user_id)};      // what stands there now was not known to Chrome before
        if(!w.disabled)break;if(n===11)return {status:'refused',reason:'submit_never_enabled',typed,...await afterShot(page,cover,value.user_id)};await sleep(400);}
      await H.press(page,p);
    }else await page.keyboard.press('Enter');
    // What follows: the picture has to change (or the address), and then to come to rest. Up to 14 s; a slow site is looked at again by the caller.
    at('pt_fill:after');
    const url=page.url(),t0=Date.now();let moved=false;
    while(Date.now()-t0<14000){await sleep(500);if(page.url()!==url){moved=true;break;}
      const n=await H.picture(page,{jpeg:false,secrets:EVERY_BOX}).catch(()=>null);if(n&&H.place(after.sig,n.sig,{x:0,y:0,w:n.w,h:n.h})>0.02){moved=true;break;}}
    await page.waitForLoadState('domcontentloaded',{timeout:8000}).catch(()=>{});await sleep(600);
    const wall=await wallState(page,4000)==='stays';
    return {status:'next',typed,moved,...(wall?{wall:true}:{}),...await afterShot(page,cover,value.user_id,input)};
  }
  async function afterShot(page,cover,user,input){try{const s=await shown(page,{ms:6000,typed:cover,user});return {origin:originOf(page.url()),...s,typed_at:{sig:cover.sig,areas:cover.areas},...(input?{address:await addressOf(page,input.origins||[],input.any_address===true)}:{})};}
    catch(e){note(e);return {origin:originOf(page.url())};}}
  // The same page once more, nothing done (a slow site, or a form that moved before the owner approved).
  // ...or moved up or down by a part of the window, when the next box lies below it. Filled boxes stay covered wherever they stand; on a page that
  // draws its boxes only the place is known, so there it is not moved.
  async function againOnce(page,input){
    const typedAt=input.typed_at&&Array.isArray(input.typed_at.areas)?input.typed_at:null;
    if((input.scroll==='down'||input.scroll==='up')&&!(typedAt&&typedAt.areas.some(a=>a.drawn))){const dir=input.scroll;input.scroll='';await scroll(page,dir);}      // once, also when the look is made again
    const wall=await wallState(page,3000)==='stays';
    const s=await shown(page,{ms:6000,typed:typedAt,user:String((input.secret||{}).username||'')});
    return {ok:true,origin:originOf(page.url()),...(wall?{wall:true}:{}),...s,address:await addressOf(page,input.origins||[],input.any_address===true)};
  }
  const marks=steady(marksOnce),again=steady(againOnce);
  return {look,marks,press,fill,again,goHome,homesOf,refusedPress,shown};
};
