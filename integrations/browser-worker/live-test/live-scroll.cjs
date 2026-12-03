// Live reading test (web 0.36.0 scrolling; 0.37.0 text search, panels, covered controls): drives the real PROCURATOR browser driver (web-plugin/runner.cjs) against real sites in a
// separate Chrome on the owner's Mac. Read-only: it opens each page and reads it; nothing is typed, clicked or submitted.
//   node live-scroll.cjs CDP_URL REPORT_DIR [only-these-names...]
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.PROCURATOR_PLAYWRIGHT_PATH);
const runner=require(path.join(__dirname,'..','..','web-plugin','runner.cjs'));
const [,,cdp,outDir,...only]=process.argv;
const SITES=[
 ['news-bbc','https://www.bbc.com/news','bbc.com'],
 ['news-apnews','https://apnews.com/','apnews.com'],
 ['news-cnn','https://www.cnn.com/','cnn.com'],
 ['hotels-hotels.com','https://www.hotels.com/Hotel-Search?destination=Brickell%2C%20Miami%2C%20Florida%2C%20United%20States%20of%20America&startDate=2026-12-24&endDate=2026-12-25&adults=2&rooms=1&sort=DISTANCE','hotels.com'],
 ['hotels-booking.com','https://www.booking.com/searchresults.html?ss=Brickell%2C+Miami&checkin=2026-12-24&checkout=2026-12-25&group_adults=2&no_rooms=1&group_children=0','booking.com'],
 ['amazon-search','https://www.amazon.com/s?k=usb+c+cable','amazon.com'],
 ['amazon-bestsellers','https://www.amazon.com/gp/bestsellers/electronics','amazon.com'],
 ['flights-google','https://www.google.com/travel/flights?q=Flights%20to%20MIA%20from%20JFK%20on%202026-12-24%20one%20way&curr=USD','google.com'],
 ['flights-kayak','https://www.kayak.com/flights/JFK-MIA/2026-12-24?sort=bestflight_a','kayak.com'],
 ['okta-login','https://login.okta.com/','okta.com'],
 ['okta-signin-widget','https://okta.okta.com/','okta.com'],
 ['long-wikipedia','https://en.wikipedia.org/wiki/Miami','wikipedia.org'],
 ['infinite-reddit','https://www.reddit.com/r/Miami/','reddit.com'],
].concat(process.env.LIVE_SITES?JSON.parse(process.env.LIVE_SITES):[]).filter(s=>process.env.LIVE_SITES?process.env.LIVE_SITES.includes(s[1]):!only.length||only.some(o=>s[0].includes(o)));
const PRICE=/\$\s?\d[\d,]*(?:\.\d\d)?/g;
// Words a person would search these pages for; the first one the page has is used (otherwise a common word from the page).
const WANT={hotels:['free cancellation','fully refundable','per night','breakfast'],flights:['nonstop','1 stop','carry-on'],amazon:['free delivery','prime','best seller'],okta:['sign in','password','username'],news:['subscribe','newsletter']};
const count=(t,re)=>((t||'').match(re)||[]).length;
const sec=t0=>Math.round((Date.now()-t0)/100)/10;
const host=u=>{try{return new URL(u).hostname;}catch{return '';}};
async function pagesInfo(){const b=await chromium.connectOverCDP(cdp);try{const ps=b.contexts()[0].pages();return {n:ps.length,url:ps[0]?.url()||''};}finally{await b.close().catch(()=>{});}}
async function shot(file){const b=await chromium.connectOverCDP(cdp);try{const p=b.contexts()[0].pages()[0];await p.screenshot({path:file,type:'jpeg',quality:55,timeout:10000});return path.basename(file);}catch{return null;}finally{await b.close().catch(()=>{});}}
// What the page itself says about its dialogs (for diagnosis when a page reads as empty or as one small pop-up).
async function dialogInfo(){const b=await chromium.connectOverCDP(cdp);try{const p=b.contexts()[0].pages()[0];return await p.evaluate(()=>Array.from(document.querySelectorAll('[role="dialog"],[role="alertdialog"],[aria-modal="true"],dialog[open]')).slice(0,8).map(d=>{const r=d.getBoundingClientRect(),cs=getComputedStyle(d);
  return {tag:d.tagName.toLowerCase(),role:d.getAttribute('role'),aria_modal:d.getAttribute('aria-modal'),aria_hidden:d.getAttribute('aria-hidden'),id:String(d.id||'').slice(0,40),cls:String(d.getAttribute('class')||'').slice(0,60),
   rect:[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)],display:cs.display,visibility:cs.visibility,opacity:cs.opacity,position:cs.position,chars:(d.innerText||'').length,text:(d.innerText||'').replace(/\s+/g,' ').slice(0,60)};}));}catch{return null;}finally{await b.close().catch(()=>{});}}
async function closeExtraTabs(){const b=await chromium.connectOverCDP(cdp);try{const ps=b.contexts()[0].pages();for(const p of ps.slice(1))await p.close().catch(()=>{});}finally{await b.close().catch(()=>{});}}
(async()=>{
 fs.mkdirSync(outDir,{recursive:true});
 const rows=[];
 for(const [name,url,domain] of SITES){
  const base={connectUrl:cdp,url,origin:new URL(url).origin,site_domain:domain,proto:37};
  const r={name,url,domain,steps:{}};const t0=Date.now();
  const step=async(key,input)=>{const t=Date.now();let out;try{out=await runner.run({...base,...input});}catch(e){out={ok:false,kind:'exception',error:String(e.message||e).slice(0,200)};}r.steps[key]={seconds:sec(t),ok:!!out.ok,kind:out.kind||null};return out;};
  process.stdout.write(`  ${name.padEnd(20)} `);
  try{
   await closeExtraTabs();
   const init=await step('open',{operation:'init',wait_seconds:15});
   if(!init.ok){r.verdict=init.kind==='origin_changed'?'REDIRECTED_OFF_SITE':'OPEN_FAILED';r.detail=JSON.stringify({kind:init.kind,host:init.host,error:init.error}).slice(0,200);throw 0;}
   const s0=init.snapshot;r.title=(s0.title||'').slice(0,90);r.readiness=s0.readiness?.state;r.final_url=s0.url?.slice(0,160);
   r.plain={text:s0.text.length,total:s0.text_more?.total??s0.text.length,prices:count(s0.text,PRICE),controls:s0.controls?.length,page_height:s0.scroll?.page,more_below:s0.scroll?.more_below};
   // 0.37.0: what the first read says about the page's layers and lists.
   const covered=(s0.controls||[]).filter(c=>c.covered_by).length;
   r.page37={driver:s0.driver||null,panels:(s0.panels||[]).map(p=>({id:p.id,label:p.label,share:p.screen_share,more_below:p.more_below})),
     overlays:(s0.overlays||[]).map(o=>({kind:o.kind,blocking:o.blocking,covers:o.covers,dismiss:o.dismiss_refs.length,label:(o.label||'').slice(0,60)})),covered_controls:covered,
     hinted_fields:(s0.controls||[]).filter(c=>c.autocomplete||c.min!==undefined||c.range||c.current||c.inputmode).length,
     dialog_open:s0.dialog_open?{label:(s0.dialog_open.label||'').slice(0,60),chars:s0.dialog_open.chars}:null};
   r.dialogs_in_page=await dialogInfo();
   const before=await pagesInfo();
   // One list instead of the page: the biggest panel moves and the page stays where it was.
   const big=(s0.panels||[]).find(p=>p.more_below);
   if(big){
    const pd=await step('panel_down',{operation:'snapshot',wait_seconds:0,scroll:'down',panel:big.id});
    const now=pd.ok?(pd.snapshot.panels||[]).find(p=>p.id===big.id):null;
    r.panel={id:big.id,label:big.label,ok:!!(pd.ok&&pd.snapshot.scrolled&&pd.snapshot.scrolled.to>pd.snapshot.scrolled.from),page_stayed:pd.ok?pd.snapshot.scroll?.y===s0.scroll?.y:null,
      from:pd.ok?pd.snapshot.scrolled?.from:null,to:pd.ok?pd.snapshot.scrolled?.to:null,still_listed:!!now,error:pd.ok?null:pd.kind};
   }
   const all=await step('scroll_all',{operation:'snapshot',wait_seconds:5,scroll:'all'});
   if(all.ok){const s=all.snapshot,sc=s.scrolled||{};
    r.all={text:s.text.length,total:s.text_more?.total??s.text.length,prices:count(s.text,PRICE),screens:sc.screens,reached_bottom:sc.reached_bottom,
      height_before:sc.page_height_before,height_after:sc.page_height_after,inner_panel:sc.inner_panel,scrolled:!!s.scrolled,note:sc.note||null,next_offset:s.text_more?.next_offset??null,readiness:s.readiness?.state};
    r.shot_bottom=await shot(path.join(outDir,name+'-after-scroll-all.jpg'));
    if(r.all.next_offset){const more=await step('text_offset',{operation:'snapshot',wait_seconds:0,text_offset:r.all.next_offset});r.offset_read=more.ok?{text:more.snapshot.text.length,offset:more.snapshot.text_more?.offset}:null;}
   }
   // 0.37.0 text search: a word taken from the page itself must be found, with its surroundings, and brought into view.
   if(all.ok){
    const words={};for(const w of (all.snapshot.text.match(/\b[A-Za-z]{6,14}\b/g)||[]))words[w.toLowerCase()]=(words[w.toLowerCase()]||0)+1;
    const term=WANT[name.split('-')[0]]?.find(w=>all.snapshot.text.toLowerCase().includes(w))||Object.entries(words).filter(([w,n])=>n>=3&&n<=40).sort((a,b)=>b[1]-a[1])[0]?.[0];
    if(term){
     const f=await step('find_text',{operation:'snapshot',wait_seconds:0,find_text:term});
     const tf=f.ok?f.snapshot.text_find:null,last=tf?Math.min(tf.total,20):0;
     r.find={term,total:tf?.total??null,searched:tf?.searched||null,context_ok:!!tf&&tf.matches.length>0&&tf.matches.every(m=>m.context.toLowerCase().includes('\u00ab'+term)),sample:tf?.matches[0]?.context.slice(0,120)||null};
     if(last){
      const g=await step('find_show',{operation:'snapshot',wait_seconds:0,find_text:term,match:last});
      r.find.shown=g.ok?g.snapshot.text_find?.shown||null:null;r.find.visible_has_term=!!(g.ok&&(g.snapshot.visible_text||'').toLowerCase().includes(term));
     }
     r.find.ok=!!(tf&&tf.total>0&&r.find.context_ok&&(!last||r.find.shown?.in_view));
    }
   }
   const top=await step('scroll_top',{operation:'snapshot',wait_seconds:0,scroll:'top'});
   const d1=await step('scroll_down_1',{operation:'snapshot',wait_seconds:0,scroll:'down'});
   const d2=await step('scroll_down_2',{operation:'snapshot',wait_seconds:0,scroll:'down'});
   r.down=[d1,d2].map(d=>d.ok&&d.snapshot.scrolled?{from:d.snapshot.scrolled.from,to:d.snapshot.scrolled.to,visible_chars:(d.snapshot.visible_text||'').length,visible_head:(d.snapshot.visible_text||'').replace(/\s+/g,' ').slice(0,90)}:{error:d.kind||'no scroll report'});
   // A page whose screen is full of text but whose read came back (nearly) empty has NOT been read, whatever the scroll did.
   const onScreen=Math.max(0,...r.down.map(x=>x.visible_chars||0),top.ok?(top.snapshot.visible_text||'').length:0);
   r.read_check={on_screen_chars:onScreen,whole_page_chars:r.all?.total??null,first_read_chars:r.plain.total,dialog_open_now:!!(d2.ok&&d2.snapshot.dialog_open),
     scroll_locked:!!(r.plain.page_height&&d1.ok&&d1.snapshot.scroll&&r.plain.page_height<=d1.snapshot.scroll.viewport+50&&r.plain.total>3000)};
   const notRead=onScreen>300&&(r.all?.total??0)<Math.max(300,onScreen*0.5);
   if(d2.ok&&d2.snapshot.dialog_open)r.page37.dialog_open_later={label:(d2.snapshot.dialog_open.label||'').slice(0,60)};
   r.top_ok=!!(top.ok&&top.snapshot.scrolled?.at_top);
   const after=await pagesInfo();
   r.safety={same_site:host(after.url)===host(before.url)||host(after.url).endsWith(domain),url_before:before.url.slice(0,120),url_after:after.url.slice(0,120),tabs_before:before.n,tabs_after:after.n};
   const blocked=/captcha|verify (that )?you(?:'re| are) (?:a )?human|are you a robot|unusual traffic|access denied|bot or not|press (&|and) hold/i.test((all.ok?all.snapshot.text:s0.text)||'');
   const moved=r.down.some(x=>x.to>x.from);
   const grew=r.all&&(r.all.total>r.plain.total*1.05||r.all.prices>r.plain.prices||(r.all.height_after||0)>(r.all.height_before||0)+200);
   r.verdict=!all.ok?'SCROLL_FAILED':blocked?'BOT_CHECK':notRead?'PAGE_NOT_READ':!r.safety.same_site||r.safety.tabs_after>r.safety.tabs_before?'LEFT_PAGE':(r.all.scrolled&&(moved||r.all.reached_bottom))?(grew?'PASS_LOADED_MORE':'PASS'):'NO_MOVEMENT';
  }catch(e){if(e!==0){r.verdict=r.verdict||'ERROR';r.detail=String(e?.message||e).slice(0,200);}}
  r.seconds=sec(t0);rows.push(r);
  const dlg=r.page37?.dialog_open||r.page37?.dialog_open_later;
  const extra=r.page37?`${dlg?'  | pop-up in front: "'+dlg.label.slice(0,32)+'"':''}${r.read_check?.scroll_locked?'  | page cannot scroll (something is in front)':''}  | find ${r.find?(r.find.ok?'ok':'FAIL')+' "'+r.find.term+'" x'+r.find.total:'-'} · panels ${r.page37.panels.length}${r.panel?(r.panel.ok&&r.panel.page_stayed?' ok':' FAIL'):''} · overlays ${r.page37.overlays.length} (covers ${r.page37.covered_controls})`:'';
  console.log(`${r.verdict.padEnd(18)} ${r.seconds}s  ${r.plain?`text ${r.plain.total}→${r.all?.total??'?'}  prices ${r.plain.prices}→${r.all?.prices??'?'}  screens ${r.all?.screens??'-'} bottom ${r.all?.reached_bottom??'-'}`:r.detail||''}${extra}`);
  fs.writeFileSync(path.join(outDir,'results.json'),JSON.stringify(rows,null,1));
 }
 const tally={};for(const r of rows)tally[r.verdict]=(tally[r.verdict]||0)+1;
 console.log('\n  '+Object.entries(tally).map(([k,v])=>k+': '+v).join(' · '));
 const finds=rows.filter(r=>r.find),panels=rows.filter(r=>r.panel);
 console.log(`  0.37.0 reading: text search ${finds.filter(r=>r.find.ok).length}/${finds.length} ok · panel scroll ${panels.filter(r=>r.panel.ok&&r.panel.page_stayed).length}/${panels.length} ok · pages with something covering controls: ${rows.filter(r=>r.page37?.overlays.length).length}`);
})();
