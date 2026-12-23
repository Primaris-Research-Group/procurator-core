'use strict';
// PROCURATOR vault, Okta adapter, part 2 (web 0.50.4, worker 1.5.0): drive an Okta sign-in page.
// Used by vault_driver.cjs once the owner's approval was checked on this machine. Okta's own page does the talking to Okta;
// this code only fills the page's own boxes and presses the page's own buttons, from a fixed list, one step at a time.
//
//   detect(page)                                   'idx' | 'authn' | '' (Identity Engine widget, Classic widget, not Okta)
//   fill(page, ctx)   user ID, password, then onward until the owner is needed (a code, a push) or the sign-in ends
//   code(page, ctx)   type the owner's code into Okta's code box, then onward (keep-signed-in, optional prompts) to the end
//   ctx: {origins, okOrigin, secure, clearPassword, username, password, code, prefs:{code_by:[...], keep_signed_in}, deadline}
//   Both answer {status: signed_in|needs_code|failed|refused, reason, typed, cleared?}. needs_code reasons: okta_code_<kind>.
//
// Where the step comes from: Okta's answers to its own page (same host, /idp/idx/* or /api/v1/authn*), read here through
// okta_steps.cjs (only protocol words), and the widget's own screen name (its view and form class names). Where they disagree
// the answer wins for "what Okta said" (wrong password, locked, denied) and the screen wins for "what can be pressed now".
// Never pressed: forgot password, unlock, sign up, help, FastPass / Okta Verify on this computer, another sign-in provider,
// cancel / back to sign in. Never chosen: a push (until the phone page can show it), a security question with no saved answer.
const S = require('./okta_steps.cjs');
const SM = require('./signin_map.cjs');   // 1.7.3: SEEN, the one test for "could a person see this box and click it"
const sleep = ms => new Promise(r => setTimeout(r, ms));
const originOf = u => { try { return new URL(u).origin; } catch { return ''; } };

// The order methods are tried in when the owner's saved login says nothing else. A push is left out on purpose.
const DEFAULT_ORDER = ['text', 'call', 'email', 'okta_verify_code', 'authenticator_app', 'token_code'];
const KINDS = new Set(['text', 'call', 'email', 'okta_verify_code', 'authenticator_app', 'token_code', 'okta_verify_push']);
function order(prefs) {
  const want = Array.isArray(prefs && prefs.code_by) ? prefs.code_by.filter(k => KINDS.has(k)) : [];
  return want.length ? want.concat(DEFAULT_ORDER.filter(k => !want.includes(k) && k !== 'okta_verify_push')) : DEFAULT_ORDER;
}

// ---------------------------------------------------------------- what the screen is (read inside the page; no values)
const SCREEN = () => {
  const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const root = document.querySelector('#okta-sign-in');
  if (!root || typeof window.OktaSignIn === 'undefined') return {okta: false};
  const busy = !!document.querySelector('#okta-sign-in .o-form-saving, #okta-sign-in .beacon-loading, #okta-sign-in .okta-waiting-spinner:not(.hide)');
  const mv = document.querySelector('.siw-main-view');
  const rows = [...document.querySelectorAll('.authenticator-button[data-se]')].filter(vis).map(r => r.getAttribute('data-se'));
  const has = sel => vis(document.querySelector(sel));
  const sub = [...document.querySelectorAll('#okta-sign-in input[type=submit], #okta-sign-in button[type=submit]')].filter(vis).map(e => (e.value || e.innerText || '').trim().slice(0, 60));
  const inputs = [...document.querySelectorAll('#okta-sign-in input')].filter(vis).filter(e => e.type !== 'submit' && e.type !== 'hidden').map(e => e.name);
  const err = vis(document.querySelector('#okta-sign-in .o-form-has-errors .o-form-error-container, #okta-sign-in .o-form-error-container.o-form-has-errors, #okta-sign-in .okta-form-input-error'));
  if (mv) return {okta: true, engine: 'idx', view: String(mv.className).replace(/\bsiw-main-view\b/, '').trim().slice(0, 120), rows, sub, inputs, busy, err,
    links: ['switchAuthenticator', 'skip', 'phone-authenticator-challenge__link', 'stay-signed-in-btn', 'do-not-stay-signed-in-btn'].filter(k => has('[data-se="' + k + '"]')),
    skipAll: has('.skip-all'), codeInstead: has('#okta-sign-in .enter-auth-code-instead-link')};
  const f = document.querySelector('#okta-sign-in form.o-form');
  const beacon = document.querySelector('#okta-sign-in [data-se=factor-beacon]');
  return {okta: true, engine: 'authn', view: f ? String(f.className).replace(/\bo-form(-edit-mode)?\b/g, '').trim().slice(0, 120) : '', beacon: beacon ? String(beacon.className).slice(0, 120) : '',
    sub, inputs, busy, err, dropdown: has('#okta-sign-in a.option-selected'),
    links: ['sms-send-code', 'make-call', 'inline-totp-add', 'skip-button'].filter(k => has('[data-se="' + k + '"]'))};
};

// The screen as a step, when no answer was seen in this run (a new process for each step, so the page is the memory).
const IDX_KEY = {phone_number: 'phone', okta_email: 'email', google_otp: 'authenticator_app', okta_verify: 'okta_verify_code', security_question: 'question',
  webauthn: 'passkey', okta_password: 'password', rsa_token: 'token_code', onprem_mfa: 'token_code', symantec_vip: 'token_code', custom_otp: 'token_code', tac: 'token_code',
  yubikey_token: 'hardware_code', duo: 'duo', custom_app: 'custom_push'};
function screenStep(sc) {
  if (!sc || !sc.okta) return {step: 'none'};
  if (sc.engine === 'idx') {
    const [name, key] = sc.view.split(/\s+/)[0].split('--');
    const kind = IDX_KEY[key] || (key ? 'unknown' : null);
    switch (name) {
      case 'identify': return {step: sc.inputs.includes('credentials.passcode') ? 'identify_password' : 'identify'};
      case 'challenge-authenticator':
        if (kind === 'password') return {step: 'password', kind};
        if (kind === 'question' || kind === 'passkey') return {step: kind === 'question' ? 'security_question' : 'passkey', kind};
        return {step: 'enter_code', kind};
      case 'authenticator-verification-data': return kind === 'okta_verify_code' ? {step: 'choose_method', kind} : {step: 'send_code', kind};
      case 'select-authenticator-authenticate': return {step: 'choose_method'};
      case 'challenge-poll': return {step: 'wait_push', kind: kind === 'okta_verify_code' ? 'okta_verify_push' : kind};
      case 'keep-me-signed-in': return {step: 'keep_signed_in'};
      case 'device-challenge-poll': return {step: 'device_probe'};
      case 'device-assurance-grace-period': case 'reenroll-authenticator-warning': return {step: 'skip_optional'};
      case 'select-authenticator-enroll': return sc.skipAll ? {step: 'skip_optional'} : {step: 'stop', result: 'needs_owner', reason: 'setup_required'};
      default: return {step: 'unknown', name};
    }
  }
  const v = sc.view, b = sc.beacon || '';
  if (/primary-auth/.test(v)) return {step: 'identify_password'};
  const beaconKind = /mfa-okta-sms/.test(b) ? 'text' : /mfa-okta-call/.test(b) ? 'call' : /mfa-okta-email/.test(b) ? 'email' : /mfa-google-auth/.test(b) ? 'authenticator_app'
    : /mfa-okta-verify/.test(b) ? 'okta_verify_code' : /mfa-okta-security-question/.test(b) ? 'question' : /mfa-(rsa|symantec|onprem|hotp|custom)/.test(b) ? 'token_code' : 'unknown';
  if (/mfa-verify-passcode/.test(v)) return {step: 'enter_code', kind: beaconKind};
  if (/mfa-verify-email/.test(v)) return {step: 'send_code', kind: 'email'};
  if (/mfa-verify-push/.test(v)) return {step: 'choose_method', kind: 'okta_verify_code'};
  if (/mfa-verify-totp/.test(v)) return {step: 'enter_code', kind: beaconKind};
  if (/mfa-verify-question/.test(v)) return {step: 'security_question', kind: 'question'};
  if (/mfa-verify/.test(v)) return {step: 'enter_code', kind: beaconKind};
  return {step: 'unknown', name: v.split(/\s+/)[0] || ''};
}

// Classic's factor list closes with its own toggle; confirm no option is left over the form.
async function closeList(page) {
  const open = () => page.evaluate(() => [...document.querySelectorAll('#okta-sign-in a.factor-option')].some(a => a.getClientRects().length > 0)).catch(() => false);
  for (let i = 0; i < 3 && await open(); i++) { await page.locator('#okta-sign-in a.option-selected').first().click({timeout: 3000}).catch(() => {}); await sleep(300); }
}
// After pressing a send button: Okta never answered and the form shows its error box.
async function notSent(page) { const sc = await screen(page); return !!(sc && sc.okta && sc.err); }
async function screen(page) { return await page.evaluate(SCREEN).catch(() => null); }
async function detect(page) { const s = await screen(page); return s && s.okta ? s.engine : ''; }

// ---------------------------------------------------------------- Okta's answers, as they arrive (this run only)
function listen(page) {
  const st = {seq: 0, last: null, number: ''};
  const h = async resp => {
    try {
      const req = resp.request();
      if (req.method() !== 'POST') return;
      const u = new URL(resp.url());
      if (u.origin !== originOf(page.url())) return;            // only the page's own host speaks for the sign-in
      const engine = S.engineOf(u.pathname);
      if (!engine) return;
      if (!/json/.test(resp.headers()['content-type'] || '')) return;
      const raw = await resp.json();
      st.last = S.classify(S.skeleton(raw, engine)); st.number = S.numberChallenge(raw); st.seq++;
    } catch {}
  };
  page.on('response', h);
  st.stop = () => page.off('response', h);
  return st;
}

// ---------------------------------------------------------------- pressing and typing (fixed selectors only)
async function typeInto(page, sel, text) {
  const box = page.locator(sel).first();
  // 1.7.3: only into a box a person could see and click, and the click goes where it lands on the box (as in vault_driver.cjs)
  await box.scrollIntoViewIfNeeded({timeout: 3000}).catch(() => {});
  let v = await box.evaluate(SM.SEEN, {}).catch(() => ({ok: false, why: 'gone'}));
  if (!v.ok || v.unsure) { await sleep(400); v = await box.evaluate(SM.SEEN, {}).catch(() => ({ok: false, why: 'gone'})); }
  if (!v.ok || v.unsure) { const e = new Error('a box is not where a person could see and click it (' + (v.ok ? 'off_page' : v.why) + ')'); e.code = 'sign_in_box_hidden'; throw e; }
  await box.click({timeout: 6000, position: {x: v.x, y: v.y}, ...(v.via === 'label' ? {force: true} : {})});
  await page.keyboard.press('ControlOrMeta+A'); await page.keyboard.press('Backspace');
  // 1.7.1: key by key, then Tab out, as a person types (keydown, input, keyup; then blur and change), as in vault_driver.cjs.
  await page.keyboard.type(text, {delay: 20});
  await page.keyboard.press('Tab');
  return box;
}
const press = (page, sel) => page.locator(sel).first().click({timeout: 6000});
const SUBMIT = '#okta-sign-in form.o-form input[type=submit].button-primary, #okta-sign-in form.o-form button[type=submit].button-primary';
const SEND_WORDS = /\b(send|receive|text me|call me|email me|get a code|resend)\b/i;

// Wait until Okta answers after an action (or the screen changes), at most ms. Returns the newest answer or null.
async function settled(page, st, seq, before, ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    await sleep(250);
    if (st.seq > seq) { await sleep(500); const sc = await screen(page); if (!sc || !sc.busy) return st.last; }
    const sc = await screen(page);
    if (!sc || !sc.okta) return st.seq > seq ? st.last : null;   // the page moved on (a redirect after success)
    if (sc.view !== before && !sc.busy && st.seq === seq) { await sleep(400); if (st.seq === seq) return null; }
  }
  return st.seq > seq ? st.last : null;
}

const STOP_STATUS = {needs_owner: 'refused', needs_device_app: 'refused', needs_hardware: 'refused', other_identity_provider: 'refused', refused_by_site: 'refused',
  refused: 'refused', unrecognized_step: 'refused', declined: 'refused', expired: 'refused', code_rejected: 'needs_code', failed: 'failed', site_says_account_locked: 'failed'};
// Only a password Okta turned down, or Okta saying the account is locked, counts toward the vault's 3-strike lock (status failed).
const STOP_REASON = {failed: 'site_rejected_user_id_or_password', site_says_account_locked: 'site_says_account_locked'};
function stopOut(c, typed) {
  const status = STOP_STATUS[c.result] || 'refused';
  const reason = STOP_REASON[c.result] || ('okta_' + (c.reason || c.result || 'stop')).slice(0, 60);
  return {status, reason, typed};
}

// Pick the method to use from what is offered, by the owner's order. Never a push (unless the owner listed it), never FastPass.
function pick(kinds, prefs, password_left) {
  if (password_left && kinds.includes('password')) return 'password';
  for (const k of order(prefs)) if (kinds.includes(k)) return k;
  return '';
}
const IDX_ROW = {text: ['phone_number'], call: ['phone_number'], email: ['okta_email'], authenticator_app: ['google_otp'], password: ['okta_password'],
  okta_verify_code: ['okta_verify-totp', 'okta_verify'], okta_verify_push: ['okta_verify-push'],
  token_code: ['rsa_token', 'onprem_mfa', 'symantec_vip', 'custom_otp', 'tac']};
const IDX_ROW_KIND = se => { if (/^okta_verify-totp$/.test(se)) return 'okta_verify_code'; if (/^okta_verify-push$/.test(se)) return 'okta_verify_push';
  if (/^okta_verify(-signed_nonce)?$/.test(se)) return se === 'okta_verify' ? 'okta_verify_code' : 'fastpass';
  const k = IDX_KEY[se]; return k === 'phone' ? 'text' : k || 'unknown'; };
const CLASSIC_ICON = {text: 'mfa-sms-30', call: 'mfa-call-30', email: 'mfa-email-30', okta_verify_code: 'mfa-okta-verify-30', authenticator_app: 'mfa-google-auth-30'};

// ---------------------------------------------------------------- the loop
async function run(page, ctx, mode) {
  const st = listen(page);
  const deadline = ctx.deadline || (Date.now() + 40000);
  const prefs = ctx.prefs || {};
  let typed = false, idSent = false, pwSent = false, codeSent = false, sentCode = '', switched = 0, chosen = '', probes = 0, last = null, sameCount = 0, lastView = '';
  const done = async () => {                                     // let the page leave Okta, then report
    const end = Date.now() + 8000;
    while (Date.now() < end) { await sleep(400); const sc = await screen(page); if (!sc || !sc.okta) break; }
    return {status: 'signed_in', typed, cleared: true};
  };
  try {
    for (let n = 0; n < 16 && Date.now() < deadline; n++) {
      const origin = originOf(page.url());
      if (!ctx.okOrigin(origin)) return {status: 'refused', reason: 'wrong_address', typed};
      const sc = await screen(page);
      if (!sc || !sc.okta) {
        if (st.last && st.last.step === 'done') return await done();
        if (n > 0 || pwSent || codeSent) return {status: 'signed_in', typed, cleared: true};     // the sign-in left Okta's page
        return {status: 'refused', reason: 'okta_page_gone', typed};
      }
      const net = st.last;
      if (net && net.step === 'stop' && net.result === 'failed' && pwSent) return {status: 'failed', reason: 'site_rejected_user_id_or_password', typed};
      if (sc.busy) { await sleep(400); continue; }
      if (sc.view === lastView) sameCount++; else { sameCount = 0; lastView = sc.view; }
      const view = screenStep(sc);
      // What Okta said decides first.
      if (net && net.step === 'done') return await done();
      if (net && net.step === 'stop' && net.result !== 'code_rejected') {
        if (net.result === 'failed' && !pwSent) return {status: 'failed', reason: 'site_rejected_user_id_or_password', typed};
        return stopOut(net, typed);
      }
      if (net && (net.said === 'wrong') && (pwSent || idSent) && ['identify', 'identify_password', 'password'].includes(view.step)) {
        return {status: 'failed', reason: 'site_rejected_user_id_or_password', typed};
      }
      if (net && (net.said === 'code_rejected' || net.result === 'code_rejected') && codeSent) return {status: 'needs_code', reason: 'code_not_accepted', typed};
      if (sameCount >= 3 && !['wait_push', 'device_probe'].includes(view.step)) return {status: 'refused', reason: 'okta_screen_did_not_change', typed};
      let step = view.step;
      // Classic opens on the account's default factor (it may be a security question or a push): pick from the list first.
      // (In the code step the method was already chosen by the fill step: never pick again.)
      if (mode === 'fill' && sc.engine === 'authn' && sc.dropdown && !chosen && ['enter_code', 'security_question', 'send_code', 'choose_method'].includes(step)) step = 'choose_method';
      const seq = st.seq, before = sc.view;
      if (step === 'stop') return {status: 'refused', reason: ('okta_' + view.reason).slice(0, 60), typed};

      if (step === 'identify' || step === 'identify_password') {
        if (idSent && step === 'identify') return {status: 'failed', reason: 'site_rejected_user_id_or_password', typed};
        if (!ctx.username) return {status: 'refused', reason: 'site_asks_for_user_id_but_none_saved', typed};
        const idSel = sc.engine === 'idx' ? '#okta-sign-in input[name="identifier"]' : '#okta-sign-in input[name="username"]';
        await typeInto(page, idSel, ctx.username);
        if (step === 'identify_password') {
          if (!ctx.password) return {status: 'refused', reason: 'no_password_saved', typed};
          if (pwSent) return {status: 'failed', reason: 'site_rejected_user_id_or_password', typed};
          const pwSel = sc.engine === 'idx' ? '#okta-sign-in input[name="credentials.passcode"]' : '#okta-sign-in input[name="password"]';
          typed = true; await typeInto(page, pwSel, ctx.password); pwSent = true;
        }
        idSent = true;
        await press(page, SUBMIT);
        await settled(page, st, seq, before, 15000);
        continue;
      }
      if (step === 'password') {
        if (pwSent) return {status: 'failed', reason: 'site_rejected_user_id_or_password', typed};
        if (!ctx.password) return {status: 'refused', reason: 'no_password_saved', typed};
        typed = true; await typeInto(page, '#okta-sign-in input[name="credentials.passcode"]', ctx.password); pwSent = true;
        await press(page, SUBMIT);
        await settled(page, st, seq, before, 15000);
        continue;
      }
      if (step === 'choose_method' || step === 'switch_method') {
        if (sc.engine === 'idx') {
          if (!sc.rows.length) {                                   // a screen for one method we cannot use: "verify with something else"
            if (sc.links.includes('switchAuthenticator') && switched < 2) { switched++; await press(page, '#okta-sign-in [data-se="switchAuthenticator"]'); await settled(page, st, seq, before, 10000); continue; }
            return {status: 'refused', reason: 'okta_no_usable_method', typed};
          }
          const kinds = sc.rows.map(IDX_ROW_KIND);
          const want = pick(kinds, prefs, !pwSent && !!ctx.password);
          if (!want) return stopOut({result: kinds.includes('fastpass') ? 'needs_device_app' : kinds.includes('question') ? 'needs_owner' : 'needs_owner',
            reason: kinds.includes('fastpass') ? 'device_app_required' : kinds.includes('question') ? 'security_question' : 'no_usable_method'}, typed);
          const se = sc.rows.find(r => (IDX_ROW[want] || []).includes(r)) || sc.rows[kinds.indexOf(want)];
          if (!se) return {status: 'refused', reason: 'okta_no_usable_method', typed};
          chosen = want;
          await press(page, '#okta-sign-in .authenticator-button[data-se="' + se + '"] [data-se="button"]');
          await settled(page, st, seq, before, 12000);
          continue;
        }
        // Classic: the factor list is a dropdown; a push screen has "Or enter code" for the app's code.
        const current = view.kind;
        if (/mfa-verify-push/.test(sc.view)) {
          const want = pick(['okta_verify_code'].concat(sc.dropdown ? ['text', 'call', 'email', 'authenticator_app'] : []), prefs, false);
          if (want === 'okta_verify_code' && sc.links.includes('inline-totp-add')) { chosen = want; await press(page, '#okta-sign-in [data-se="inline-totp-add"]'); await sleep(800); return {status: 'needs_code', reason: 'okta_code_okta_verify_code', typed}; }
        }
        if (!sc.dropdown) return {status: 'refused', reason: 'okta_no_usable_method', typed};
        await press(page, '#okta-sign-in a.option-selected');
        await sleep(300);
        const offered = await page.evaluate(() => [...document.querySelectorAll('#okta-sign-in a.factor-option')].filter(a => a.getClientRects().length)
          .map(a => ((a.querySelector('.factor-icon') || {}).className || '').match(/mfa-[a-z-]+-30/) ? a.querySelector('.factor-icon').className.match(/mfa-[a-z-]+-30/)[0] : '')).catch(() => []);
        const kinds = Object.entries(CLASSIC_ICON).filter(([, icon]) => offered.includes(icon)).map(([k]) => k);
        const want = pick(kinds, prefs, false);
        if (!want) { await closeList(page); return stopOut({result: 'needs_owner', reason: offered.includes('mfa-okta-security-question-30') ? 'security_question' : 'no_usable_method'}, typed); }
        chosen = want;
        if (current === want && want !== 'okta_verify_code') { await closeList(page); continue; }   // already showing
        await press(page, '#okta-sign-in a.factor-option:has(.' + CLASSIC_ICON[want] + ')');
        await sleep(900);
        if (want === 'okta_verify_code') {
          const sc2 = await screen(page);
          if (sc2 && sc2.links.includes('inline-totp-add')) { await press(page, '#okta-sign-in [data-se="inline-totp-add"]'); await sleep(800); }
          return {status: 'needs_code', reason: 'okta_code_okta_verify_code', typed};
        }
        continue;
      }
      if (step === 'send_code') {
        if (sentCode) return {status: 'needs_code', reason: 'okta_code_' + sentCode, typed};
        let kind = view.kind === 'phone' ? '' : view.kind;
        if (sc.engine === 'idx') {
          const offered = net && net.step === 'send_code' && net.options.length ? net.options.map(o => o.kind) : [];
          const say = SM.es(sc.sub[0] || '');      // 1.9.2: the widget's button in Spanish ("Recibir un código por SMS")
          const primary = /voice call|^call me$/i.test(say) ? 'call' : /sms|text/i.test(say) ? 'text' : /email/i.test(say) ? 'email' : (view.kind === 'email' ? 'email' : 'text');
          const other = primary === 'text' ? 'call' : primary === 'call' ? 'text' : '';
          const kinds = offered.length ? offered : [primary].concat(other && sc.links.includes('phone-authenticator-challenge__link') ? [other] : []);
          kind = pick(kinds, prefs, false) || primary;
          if (kind === other && sc.links.includes('phone-authenticator-challenge__link')) {
            await press(page, '#okta-sign-in [data-se="phone-authenticator-challenge__link"]');
          } else {
            if (!SEND_WORDS.test(SM.es(sc.sub[0] || ''))) return {status: 'refused', reason: 'okta_unexpected_button', typed};
            await press(page, SUBMIT);
          }
        } else {
          const sel = kind === 'text' || (!kind && sc.links.includes('sms-send-code')) ? '[data-se="sms-send-code"]' : kind === 'call' || sc.links.includes('make-call') ? '[data-se="make-call"]' : null;
          if (sel) await press(page, '#okta-sign-in ' + sel);
          else { if (!SEND_WORDS.test(SM.es(sc.sub[0] || ''))) return {status: 'refused', reason: 'okta_unexpected_button', typed}; await press(page, SUBMIT); }
          kind = kind || (sel === '[data-se="make-call"]' ? 'call' : 'text');
        }
        sentCode = kind;
        const a = await settled(page, st, seq, before, 12000);
        if (a && a.step === 'stop') return stopOut(a, typed);
        if (st.seq === seq && await notSent(page)) return {status: 'refused', reason: 'okta_code_not_sent', typed};
        if (mode === 'fill') return {status: 'needs_code', reason: 'okta_code_' + kind, typed};
        continue;
      }
      if (step === 'enter_code') {
        // Classic shows the code box before the code is sent: press its own send button first.
        if (sc.engine === 'authn' && !sentCode && !codeSent && (sc.links.includes('sms-send-code') || sc.links.includes('make-call')) && mode === 'fill') {
          const kind = sc.links.includes('sms-send-code') ? 'text' : 'call';
          await press(page, '#okta-sign-in [data-se="' + (kind === 'text' ? 'sms-send-code' : 'make-call') + '"]');
          sentCode = kind;
          const a = await settled(page, st, seq, before, 12000);
          if (a && a.step === 'stop') return stopOut(a, typed);
          if (st.seq === seq && await notSent(page)) return {status: 'refused', reason: 'okta_code_not_sent', typed};
          return {status: 'needs_code', reason: 'okta_code_' + kind, typed};
        }
        const kind = sentCode || (view.kind === 'phone' ? 'text' : view.kind) || 'code';
        if (mode !== 'code' || !ctx.code) return {status: 'needs_code', reason: ('okta_code_' + kind).slice(0, 60), typed};
        if (codeSent) return {status: 'needs_code', reason: 'code_not_accepted', typed};
        if (sc.engine === 'idx' && sc.codeInstead && !sc.inputs.some(n => /^credentials\.(passcode|totp)$/.test(n))) {
          await press(page, '#okta-sign-in .enter-auth-code-instead-link');     // e-mail: Okta shows its "magic link" first
          await sleep(600); continue;
        }
        const sel = sc.engine === 'idx'
          ? (sc.inputs.includes('credentials.totp') ? '#okta-sign-in input[name="credentials.totp"]' : '#okta-sign-in input[name="credentials.passcode"]')
          : '#okta-sign-in input[name="answer"]';
        await typeInto(page, sel, ctx.code); codeSent = true;
        if (sc.engine === 'authn') {                                 // "do not challenge me on this device": only if the owner said so
          const box = page.locator('#okta-sign-in input[name="rememberDevice"]').first();
          // 1.7.3: Okta draws its own tick box over the real one, so the press goes to its label; three seconds at most (before, a
          // click on the covered box could wait out Playwright's 30 s)
          if (await box.count().catch(() => 0)) { const on = await box.isChecked().catch(() => false);
            if (on !== !!prefs.remember_device) { const l = (await box.evaluateHandle(e => [...(e.labels || [])].find(x => x.getClientRects().length) || null).catch(() => null));
              const el = l && l.asElement(); if (el) await el.click({timeout: 3000, position: {x: 6, y: 6}}).catch(() => {}); else await box.click({timeout: 3000}).catch(() => {}); } }
        }
        await press(page, SUBMIT);
        const a = await settled(page, st, seq, before, 15000);
        if (a && (a.said === 'code_rejected' || a.result === 'code_rejected')) return {status: 'needs_code', reason: 'code_not_accepted', typed};
        continue;
      }
      if (step === 'keep_signed_in') {
        await press(page, '#okta-sign-in [data-se="' + (prefs.keep_signed_in ? 'stay-signed-in-btn' : 'do-not-stay-signed-in-btn') + '"]');
        await settled(page, st, seq, before, 12000);
        continue;
      }
      if (step === 'skip_optional') {
        if (sc.links.includes('skip')) await press(page, '#okta-sign-in [data-se="skip"]');
        else if (sc.skipAll) await press(page, '#okta-sign-in .skip-all');
        else if (/device-assurance-grace-period/.test(sc.view) && /continue/i.test(SM.es(sc.sub[0] || ''))) await press(page, SUBMIT);
        else return {status: 'refused', reason: 'okta_setup_required', typed};
        await settled(page, st, seq, before, 12000);
        continue;
      }
      if (step === 'device_probe') { if (++probes > 12) return {status: 'refused', reason: 'okta_device_app_required', typed}; await sleep(1500); continue; }
      if (step === 'wait_push') {
        if (sc.links.includes('switchAuthenticator') && switched < 2 && !(prefs.code_by || []).includes('okta_verify_push')) {
          switched++; await press(page, '#okta-sign-in [data-se="switchAuthenticator"]'); await settled(page, st, seq, before, 10000); continue;
        }
        return {status: 'refused', reason: 'okta_push_not_supported_yet', typed};
      }
      if (step === 'security_question') return {status: 'refused', reason: 'okta_security_question', typed};
      if (step === 'passkey') return {status: 'refused', reason: 'okta_passkey_not_saved', typed};
      // A screen this adapter does not know: if Okta's answer says something usable, wait for the screen to catch up once.
      if (net && net.step !== 'stop' && sameCount < 2) { await sleep(800); continue; }
      return {status: 'refused', reason: ('okta_unrecognized_' + (view.name || 'screen')).slice(0, 60), typed};
    }
    return {status: 'refused', reason: 'okta_took_too_long', typed};
  } finally { st.stop(); }
}

async function fill(page, ctx) {
  const out = await run(page, ctx, 'fill');
  if (out.status === 'failed' || out.status === 'refused') out.cleared = out.typed ? await ctx.clearPassword(page).catch(() => false) : true;
  else out.cleared = true;
  return out;
}
async function code(page, ctx) {
  const out = await run(page, ctx, 'code');
  out.cleared = true;
  return out;
}

module.exports = {detect, fill, code, screenStep, order, SCREEN};
