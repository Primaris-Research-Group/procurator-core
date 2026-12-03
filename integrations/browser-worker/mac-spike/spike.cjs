// Mac sign-in spike driver (browser plan 2026-11-15, Phase 0). Prints field LENGTHS and states only, never values.
//   node spike.cjs CDP_URL fill URL [--submit] [--two-step]
//   node spike.cjs CDP_URL signed-in URL
// "fill": does Chrome's password manager fill the saved login while this driver is attached? Tried in order:
//   on_load (no gesture), after a click in the field, after ArrowDown+Enter on the field (picks the first suggestion).
// One JSON line per check on stdout.
const {chromium}=require(process.env.SPIKE_PLAYWRIGHT||'playwright-core');
const [,,cdp,mode,url,...flags]=process.argv;
const out=o=>console.log(JSON.stringify(o));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function state(loc){
  return loc.evaluate(e=>{let a=false;try{a=e.matches(':autofill')}catch{try{a=e.matches(':-webkit-autofill')}catch{}}
    return {len:e.value.length,autofill_shown:a};}).catch(()=>({len:-1,autofill_shown:false}));
}
async function tryFill(page,field,label){
  const r={field:label,on_load:await state(field)};
  if(r.on_load.len>0)return {...r,filled_by:'on_load'};
  await field.click({timeout:5000}).catch(()=>{});await sleep(1500);
  r.after_click=await state(field);if(r.after_click.len>0)return {...r,filled_by:'click'};
  // ArrowDown previews Chrome's first suggestion. Enter is pressed ONLY when a preview is showing: with no suggestion,
  // Enter would submit the empty form, which on a real site is a failed sign-in attempt.
  await field.focus().catch(()=>{});await page.keyboard.press('ArrowDown');await sleep(600);
  r.preview=await state(field);
  if(!r.preview.autofill_shown){await page.keyboard.press('Escape').catch(()=>{});return {...r,filled_by:null};}
  await page.keyboard.press('Enter');await sleep(1200);
  r.after_keys=await state(field);if(r.after_keys.len>0)return {...r,filled_by:'arrowdown_enter'};
  return {...r,filled_by:null};
}
(async()=>{
  const browser=await chromium.connectOverCDP(cdp);
  const ctx=browser.contexts()[0];const page=ctx.pages().find(p=>!p.url().startsWith('chrome'))||await ctx.newPage();
  try{
    await page.goto(url,{waitUntil:'domcontentloaded',timeout:30000});await sleep(2500);
    if(mode==='signed-in'){
      const text=await page.locator('body').innerText().catch(()=>'');
      out({check:'signed_in',url:page.url().replace(/[?#].*/,''),signed_in:/signed in as|sign out|log out/i.test(text)});return;
    }
    if(mode!=='fill')throw new Error('mode must be fill or signed-in');
    const twoStep=flags.includes('--two-step');
    const pass=()=>page.locator('input[type=password]:visible').first();
    const user=page.locator('input[autocomplete~="username"]:visible, input[type=email]:visible, input[name*=user i]:visible, input[name*=email i]:visible, input[id*=user i]:visible').first();
    if(twoStep){
      const u=await tryFill(page,user,'username_step1');
      // Chrome often has nothing to offer on an email-only page. The worker will type the username there itself (it is not a secret).
      const i=flags.indexOf('--type-user');
      if(!u.filled_by&&i>=0&&flags[i+1]){await user.fill(flags[i+1]).catch(()=>{});u.typed_by_driver=true;}
      out({check:'fill',url:url.replace(/[?#].*/,''),...u});
      if(!u.filled_by&&!u.typed_by_driver)return;
      await page.locator('button[type=submit], input[type=submit]').first().click({timeout:5000});
      await page.waitForLoadState('domcontentloaded').catch(()=>{});await sleep(2500);
    }
    if(!(await pass().count())){out({check:'fill',url:url.replace(/[?#].*/,''),error:'no visible password field on this page'});return;}
    const p=await tryFill(page,pass(),'password');
    // username length is reported too: Chrome fills both, and some sites need both.
    const u=twoStep?null:await state(user);
    out({check:'fill',url:url.replace(/[?#].*/,''),...p,username_len:u?u.len:undefined});
    if(flags.includes('--submit')&&p.filled_by){
      await pass().press('Enter').catch(()=>{});
      await page.waitForLoadState('domcontentloaded').catch(()=>{});await sleep(3000);
      const text=await page.locator('body').innerText().catch(()=>'');
      out({check:'submit',url:page.url().replace(/[?#].*/,''),signed_in:/signed in as|sign out|log out/i.test(text)});
    }
  }catch(e){out({check:mode,error:String(e.message||e).split('\n')[0].slice(0,200)});}
  finally{await browser.close().catch(()=>{});}   // closes the CDP connection only; Chrome keeps running
})();
