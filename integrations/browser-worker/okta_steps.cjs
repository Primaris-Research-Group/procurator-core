'use strict';
// PROCURATOR vault, Okta adapter, part 1 (web 0.50.4, worker 1.5.0): what step is an Okta sign-in at?
//
// Okta's sign-in page asks Okta's own server what comes next and gets a structured answer: on Identity Engine from
// /idp/idx/* ("remediations"), on Classic Engine from /api/v1/authn* ("status"). The vault driver listens to those answers on
// the page's own host and hands each one to this module. Nothing here touches a page, a network or a secret.
//
//   skeleton(raw, engine)  the answer reduced to protocol words only: step names, field names, method kinds, message keys.
//                          No value survives (no state handle, id, phone, e-mail, name, link), so a skeleton is safe to log,
//                          to keep as a test fixture, and to save when a step is not recognised.
//   classify(skeleton)     {step, kind, handling, options, flags, said, result, reason}: what the vault does next.
//   numberChallenge(raw)   the number an Okta Verify push asks the owner to pick (shown on the owner's phone page only).
//
// Why step names and not the look of the page: organisations relabel fields and restyle the page, and Okta's third-generation
// page does not keep stable selectors. The step names are the protocol.
//
// Tested against every sample answer in Okta's own open-source sign-in widget (okta_fixtures/corpus.json; Apache-2.0, see
// okta_fixtures/NOTICE): each one must classify to a known step or a named stop, never to a guess.

const WORD = /^[A-Za-z0-9_.:$-]{1,160}$/;
const word = v => (typeof v === 'string' && WORD.test(v)) ? v : '';
const arr = v => Array.isArray(v) ? v : [];
const obj = v => (v && typeof v === 'object' && !Array.isArray(v)) ? v : {};

// ---------------------------------------------------------------- method kinds and what the vault can do with each
// handling: type        the machine fills it from sealed data after the owner's approval
//           owner_code  the owner enters a code on the phone page (or the vault makes / reads it when the login allows)
//           owner_wait  the owner approves on their own phone; the vault waits
//           device      needs an app on the signing-in computer itself (FastPass)
//           hardware    needs a physical key, card or token in hand
//           owner       needs the owner's own hands on the page (remote hand)
//           other_idp   another identity provider's sign-in page
const HANDLING = {
  password: 'type', question: 'type', passkey: 'type', authenticator_app: 'owner_code',
  text: 'owner_code', call: 'owner_code', email: 'owner_code', okta_verify_code: 'owner_code', token_code: 'owner_code',
  okta_verify_push: 'owner_wait', custom_push: 'owner_wait',
  okta_verify: 'owner_code',            // the app with no method chosen yet: the vault asks for its code
  fastpass: 'device', hardware_code: 'hardware', nfc: 'hardware', smart_card: 'hardware',
  duo: 'owner', idp: 'other_idp', unknown: 'owner',
};
const USABLE = new Set(['type', 'owner_code', 'owner_wait']);

function kindIdx(type, key, method) {
  switch (key) {
    case 'okta_password': return 'password';
    case 'phone_number': return method === 'voice' ? 'call' : 'text';
    case 'okta_email': return 'email';
    case 'okta_verify': return method === 'push' ? 'okta_verify_push' : method === 'totp' ? 'okta_verify_code' : method === 'signed_nonce' ? 'fastpass' : 'okta_verify';
    case 'google_otp': return 'authenticator_app';
    case 'webauthn': return 'passkey';
    case 'security_question': return 'question';
    case 'rsa_token': case 'onprem_mfa': case 'symantec_vip': case 'custom_otp': case 'tac': return 'token_code';
    case 'yubikey_token': return 'hardware_code';
    case 'duo': return 'duo';
    case 'custom_app': return 'custom_push';
    case 'external_idp': return 'idp';
    case 'nfc_pin': return 'nfc';
    case 'smart_card_idp': return 'smart_card';
    default:
  }
  switch (type) {
    case 'password': return 'password';
    case 'phone': return method === 'voice' ? 'call' : 'text';
    case 'email': return 'email';
    case 'security_question': return 'question';
    case 'federated': return 'idp';
    case 'otp': case 'tac': return 'token_code';
    default: return 'unknown';
  }
}

function kindAuthn(type, provider) {
  switch (type) {
    case 'sms': return 'text';
    case 'call': return 'call';
    case 'email': return 'email';
    case 'push': return provider === 'OKTA' ? 'okta_verify_push' : 'custom_push';
    case 'token:software:totp': return provider === 'GOOGLE' ? 'authenticator_app' : 'okta_verify_code';
    case 'token': case 'token:hotp': return 'token_code';
    case 'token:hardware': return 'hardware_code';
    case 'question': return 'question';
    case 'password': return 'password';
    case 'webauthn': case 'u2f': return 'passkey';
    case 'web': return provider === 'DUO' ? 'duo' : 'unknown';
    case 'claims_provider': return 'idp';
    case 'assertion:saml2': case 'assertion:oidc': return 'idp';
    default: return 'unknown';
  }
}

// ---------------------------------------------------------------- skeletons
function relates(raw, path) {
  // "$.authenticatorEnrollments.value[7]" as the server writes it (the page resolves it the same way), or an object already.
  if (path && typeof path === 'object') return obj(path.value || path);
  const text = typeof path === 'string' ? path : '';
  const c = /^\$\.(currentAuthenticator|currentAuthenticatorEnrollment)$/.exec(text);
  if (c) return obj(obj(raw[c[1]]).value);
  const m = /^\$\.(authenticatorEnrollments|authenticators)\.value\[(\d{1,3})\]$/.exec(text);
  return m ? obj(arr(obj(raw[m[1]]).value)[Number(m[2])]) : {};
}

function fields(value, prefix, out) {
  for (const item of arr(value)) {
    const f = obj(item), name = word(f.name);
    if (!name || name === 'stateHandle') continue;
    const inner = obj(f.form).value || obj(obj(f.value).form).value;
    if (Array.isArray(inner)) fields(inner, prefix + name + '.', out); else out.push(prefix + name);
  }
  return out;
}

function fieldMessages(value, out, depth) {
  // Okta puts "invalid code" on the field it belongs to, not in the answer's top-level messages.
  if (depth > 4) return out;
  for (const f of arr(value)) {
    for (const m of arr(obj(obj(f).messages).value)) out.push(m);
    const inner = obj(obj(f).form).value || obj(obj(obj(f).value).form).value;
    if (Array.isArray(inner)) fieldMessages(inner, out, depth + 1);
  }
  return out;
}

function methodValues(formValue) {
  const mt = arr(formValue).find(x => obj(x).name === 'methodType');
  if (!mt) return [];
  if (Array.isArray(mt.options)) return mt.options.map(o => word(obj(o).value)).filter(Boolean);
  return word(mt.value) ? [word(mt.value)] : [];
}

function skeletonIdx(raw) {
  const cur = obj(obj(raw.currentAuthenticator || raw.currentAuthenticatorEnrollment).value);
  const ctx = obj(cur.contextualData);
  const rem = arr(obj(raw.remediation).value).slice(0, 40).map(item => {
    const r = obj(item);
    const out = {name: word(r.name), fields: fields(r.value, '', []).slice(0, 30)};
    const a = arr(r.value).find(x => obj(x).name === 'authenticator');
    if (a && Array.isArray(a.options)) {           // a list of methods to choose from
      out.options = a.options.slice(0, 40).map(o => {
        const to = relates(raw, obj(o).relatesTo);
        const how = methodValues(obj(obj(obj(o).value).form).value);
        return {type: word(to.type), key: word(to.key), how};
      });
    } else if (a) {                                 // one method, asking how to deliver it (text or call; push or code)
      const to = relates(raw, a.relatesTo);
      out.method = {type: word(to.type), key: word(to.key), how: methodValues(obj(a.form).value)};
    }
    if (word(r.type)) out.idp = word(r.type);
    return out;
  });
  return {
    engine: 'idx', rem,
    cur: (cur.type || cur.key) ? {type: word(cur.type), key: word(cur.key), how: arr(cur.methods).map(m => word(obj(m).type)).filter(Boolean),
      number: ctx.correctAnswer !== undefined && ctx.correctAnswer !== null, resend: !!cur.resend, poll: !!cur.poll,
      magic: ctx.useEmailMagicLink === undefined ? null : !!ctx.useEmailMagicLink} : null,
    msgs: arr(obj(raw.messages).value).concat(arr(obj(raw.remediation).value).flatMap(r => fieldMessages(obj(r).value, [], 0)))
      .slice(0, 20).map(m => ({key: word(obj(obj(m).i18n).key), cls: word(obj(m).class)})),
    flags: {success: !!raw.success, code: !!raw.successWithInteractionCode, failure: !!raw.failure, device: !!raw.deviceEnrollment,
      captcha: !!raw.captcha, error: word(raw.error), errorCode: word(raw.errorCode), message: typeof raw.message === 'string'},
  };
}

function skeletonAuthn(raw) {
  const e = obj(raw._embedded), f = obj(e.factor);
  const fa = x => ({type: word(obj(x).factorType), provider: word(obj(x).provider)});
  return {
    engine: 'authn', status: word(raw.status), result: word(raw.factorResult), errorCode: word(raw.errorCode),
    factor: f.factorType ? fa(f) : null, factors: arr(e.factors).slice(0, 40).map(fa),
    number: obj(obj(f._embedded).challenge).correctAnswer !== undefined,
    skip: !!obj(raw._links).skip, remember: !!obj(e.policy).allowRememberDevice,
  };
}

function skeleton(raw, engine) {
  const r = obj(raw);
  const e = engine || ((r.remediation || r.messages || r.version || r.stateHandle || r.success || r.successWithInteractionCode) ? 'idx'
    : (r.status !== undefined || r._embedded || r.stateToken) ? 'authn' : '');
  if (e === 'idx') return skeletonIdx(r);
  if (e === 'authn') return skeletonAuthn(r);
  return {engine: 'none', flags: {error: word(r.error), errorCode: word(r.errorCode)}};
}

// ---------------------------------------------------------------- what Okta said (message keys only)
const SAID = [
  ['locked', /(^|\.)E0000(069|119)$|account[._]locked|user[._]locked|locked[._]out|unlock_user\.(failed|challenge)|user\.unlock\.not\.allowed|suspended_factor/i],
  ['wrong', /(^|\.)E0000004$|incorrectPassword|auth\.error\.POST_PASSWORD/i],
  ['code_rejected', /PASSCODE_INVALID|invalid_passcode|used_passcode|authenticator\.verify\.error\.fail|(^|\.)E0000068$|webauthn\.error\.assertion|duo\.verification_failed/i],
  ['push_rejected', /push_rejected/i],
  ['timed_out', /duo\.verification_timeout|polling\.window|transaction_resource_not_found/i],
  ['session_expired', /session\.expired|expired\.session|idx\.return\.(stale|link\.expired|error)|expired\.activation\.token/i],
  ['rate_limited', /tooManyRequests|(^|\.)E0000(047|150|151)$/i],
  ['device', /fastpass|signedNonce|enable\.biometrics|force\.upgrade|non_fips|nfc\.sign_in/i],
  ['denied', /access_denied|device_assurance|DeviceAssurance|not[._]assigned|assurance\.unsatisfiable|(^|\.)E0000006$/i],
  ['unavailable', /(^|\.)?E0000(009|010)$|safe\.mode|registration\.unavailable/i],
  ['missing', /error\.(username|password)\.required/i],
];
function saidOf(msgs) {
  const errors = arr(msgs).filter(m => m.cls === 'ERROR' || !m.cls);
  for (const [name, re] of SAID) if (errors.some(m => re.test(m.key))) return name;
  return errors.length ? 'error' : '';
}
const SAID_RESULT = {
  locked: ['site_says_account_locked', 'account_locked'], wrong: ['failed', 'site_rejected_user_id_or_password'], code_rejected: ['code_rejected', 'code_not_accepted'],
  push_rejected: ['declined', 'push_rejected_on_phone'], timed_out: ['expired', 'site_timed_out'], session_expired: ['expired', 'site_session_expired'],
  rate_limited: ['refused', 'site_rate_limited'], device: ['needs_device_app', 'device_app_required'], denied: ['refused_by_site', 'access_denied'],
  unavailable: ['refused', 'site_unavailable'], missing: ['refused', 'site_wants_a_field'], error: ['refused', 'site_error'],
};

// ---------------------------------------------------------------- classification
// Links and side doors that sit beside the real step: never the step itself while another one is offered, and never pressed.
const SIDE = new Set(['select-enroll-profile', 'unlock-account', 'redirect-idp', 'piv-idp', 'launch-authenticator', 'launch-nfc-authenticator',
  'launch-passkeys-authenticator', 'launch-webauthn-authenticator', 'challenge-webauthn-autofillui-authenticator', 'cancel-transaction',
  'skip', 'resend', 'select-identify']);
const OWNER_STEPS = {            // the owner's own decision or hands: reason
  'enroll-authenticator': 'setup_in_progress', 'enroll-poll': 'setup_in_progress', 'select-enrollment-channel': 'setup_in_progress',
  'enrollment-channel-data': 'setup_in_progress', 'authenticator-enrollment-data': 'setup_in_progress', 'enroll-webauthn-residentkey': 'setup_in_progress',
  'reenroll-authenticator': 'password_expired', 'reenroll-custom-password-expiry': 'password_expired',
  'consent': 'consent', 'granular-consent': 'consent', 'admin-consent': 'consent', 'email-challenge-consent': 'consent',
  'redirect-idverify': 'identity_check',
};
const OPTIONAL_STEPS = {         // skipped when Okta offers a skip; the owner's otherwise
  'select-authenticator-enroll': 'setup_required', 'enroll-authenticator-promotion': 'setup_offered', 'reenroll-authenticator-warning': 'password_expiring',
  'reenroll-custom-password-expiry-warning': 'password_expiring', 'profile-update': 'profile_update',
};
const NOT_SIGN_IN = new Set(['select-enroll-profile', 'enroll-profile', 'select-identify', 'identify-recovery', 'reset-authenticator', 'unlock-account',
  'select-authenticator-unlock-account', 'user-code', 'request-activation-email']);
const DEVICE_STEPS = new Set(['launch-authenticator']);
// Okta's page looking for its own app on this computer. It gives up by itself and shows the next step, so the vault waits.
const DEVICE_PROBES = new Set(['device-challenge-poll', 'device-apple-sso-extension', 'cancel-transaction']);
const HARDWARE_STEPS = new Set(['piv-idp', 'launch-nfc-authenticator']);

const out = (base, more) => Object.assign({engine: base.engine, step: 'stop', kind: null, handling: null, options: [], said: '', flags: {}, result: null, reason: ''}, more);
const stop = (s, result, reason, more) => out(s, Object.assign({step: 'stop', result, reason}, more));
const STOP_FOR = {device: ['needs_device_app', 'device_app_required'], hardware: ['needs_hardware', 'hardware_required'], owner: ['needs_owner', 'owner_step'],
  other_idp: ['other_identity_provider', 'another_sign_in_page']};

function withKind(s, step, kind, more) {
  const handling = HANDLING[kind] || 'owner';
  const flags = Object.assign({}, obj(more).flags);
  if (!USABLE.has(handling)) {
    // A method the vault cannot do. If Okta offers "verify with something else", go there; otherwise stop with the reason.
    if (flags.can_switch) return out(s, Object.assign({}, more, {step: 'switch_method', kind, handling, flags}));
    const [result, reason] = STOP_FOR[handling] || STOP_FOR.owner;
    return stop(s, result, kind === 'duo' ? 'duo' : reason, Object.assign({}, more, {kind, handling, flags}));
  }
  return out(s, Object.assign({}, more, {step, kind, handling, flags}));
}

function stepIdx(s) {
  const names = s.rem.map(r => r.name);
  const said = saidOf(s.msgs);
  const cur = s.cur;
  if (s.flags.success || s.flags.code || names.includes('success-redirect')) {
    return said === 'denied' ? stop(s, 'refused_by_site', 'access_denied', {said}) : out(s, {step: 'done', said});
  }
  if (!s.rem.length) {
    if (s.flags.device) return stop(s, 'refused_by_site', 'device_not_enrolled', {said});
    if (said) { const [result, reason] = SAID_RESULT[said]; return stop(s, result, reason, {said}); }
    if (s.flags.failure) return stop(s, 'refused_by_site', 'access_denied');
    if (s.flags.error || s.flags.errorCode || s.flags.message) return stop(s, 'refused', s.flags.errorCode === 'E0000047' ? 'site_rate_limited' : 'site_error');
    if (s.msgs.length) return stop(s, 'refused', 'not_a_sign_in_step');      // "return to the original tab" and the like
    return stop(s, 'unrecognized_step', 'empty_answer');
  }
  const p = s.rem.find(r => !SIDE.has(r.name)) || s.rem[0];
  const can_switch = p.name !== 'select-authenticator-authenticate' && names.includes('select-authenticator-authenticate');
  const flags = {can_switch, can_skip: names.includes('skip'), captcha: !!s.flags.captcha,
    fastpass_offered: names.includes('launch-authenticator'), other_idp_offered: names.includes('redirect-idp') || names.includes('piv-idp'),
    resend: !!(cur && cur.resend) || names.includes('resend'), number: !!(cur && cur.number), magic_link: !!(cur && cur.magic)};
  const curKind = cur ? kindIdx(cur.type, cur.key, cur.how.length === 1 ? cur.how[0] : (cur.how.includes('push') && p.name === 'challenge-poll') ? 'push' : cur.how.includes('totp') && p.fields.includes('credentials.totp') ? 'totp' : '') : 'unknown';

  switch (p.name) {
    case 'identify': {
      const password = p.fields.includes('credentials.passcode');
      return out(s, {step: password ? 'identify_password' : 'identify', kind: password ? 'password' : null, handling: 'type', said,
        flags: Object.assign(flags, {remember: p.fields.includes('rememberMe')})});
    }
    case 'challenge-authenticator': {
      if (curKind === 'password') return withKind(s, 'password', 'password', {said, flags});
      if (curKind === 'passkey') return withKind(s, 'passkey', 'passkey', {said, flags});
      if (curKind === 'question') return withKind(s, 'security_question', 'question', {said, flags});
      const k = curKind === 'unknown' && p.fields.some(f => /^credentials\.(passcode|totp)$/.test(f)) ? 'token_code' : curKind === 'okta_verify' ? 'okta_verify_code' : curKind;
      return withKind(s, 'enter_code', k, {said, flags});
    }
    case 'challenge-poll':
      return withKind(s, 'wait_push', curKind === 'okta_verify' ? 'okta_verify_push' : curKind, {said, flags});
    case 'select-authenticator-authenticate': {
      const options = [];
      for (const o of arr(p.options)) for (const how of (o.how.length ? o.how : [''])) {
        const kind = kindIdx(o.type, o.key, how);
        if (!options.some(x => x.kind === kind)) options.push({kind, handling: HANDLING[kind] || 'owner'});
      }
      if (options.length && !options.some(o => USABLE.has(o.handling))) {
        const worst = options.find(o => o.handling === 'device') || options.find(o => o.handling === 'hardware') || options[0];
        const [result, reason] = STOP_FOR[worst.handling] || STOP_FOR.owner;
        return stop(s, result, reason, {options, said, flags});
      }
      return out(s, {step: 'choose_method', options, said, flags});
    }
    case 'authenticator-verification-data': {
      // Which method this is comes from the current authenticator; how it can be delivered comes from the form.
      const m = cur ? {type: cur.type, key: cur.key, how: (p.method && p.method.how.length) ? p.method.how : cur.how}
        : (p.method || {type: '', key: '', how: []});
      const how = m.how;
      const options = how.map(h => { const kind = kindIdx(m.type, m.key, h); return {kind, handling: HANDLING[kind] || 'owner'}; });
      if (!options.length) { const kind = kindIdx(m.type, m.key, ''); options.push({kind, handling: HANDLING[kind] || 'owner'}); }
      if (!options.some(o => USABLE.has(o.handling))) return withKind(s, 'send_code', options[0].kind, {options, said, flags});
      const codeLike = options.every(o => ['text', 'call', 'email'].includes(o.kind));
      return out(s, {step: codeLike ? 'send_code' : 'choose_method', kind: codeLike ? options[0].kind : null, handling: codeLike ? 'owner_code' : null, options, said, flags});
    }
    case 'keep-me-signed-in': return out(s, {step: 'keep_signed_in', handling: 'type', said, flags});
    case 'device-assurance-grace-period':      // a warning with its own Continue: the device is still allowed for now
      return out(s, {step: 'skip_optional', handling: 'type', reason: 'device_warning', flags: Object.assign(flags, {can_skip: true})});
    case 'redirect-idp': return stop(s, 'other_identity_provider', 'another_sign_in_page', {said, flags});
    case 'failure-redirect': return stop(s, 'refused_by_site', 'access_denied', {said, flags});
    case 'skip': return out(s, {step: 'skip_optional', handling: 'type', reason: 'setup_offered', said, flags});
    case 'poll': return stop(s, 'refused', 'site_unavailable', {said: said || 'unavailable', flags});
    default:
  }
  if (OPTIONAL_STEPS[p.name]) {
    return flags.can_skip ? out(s, {step: 'skip_optional', handling: 'type', reason: OPTIONAL_STEPS[p.name], said, flags})
      : stop(s, 'needs_owner', OPTIONAL_STEPS[p.name], {said, flags});
  }
  if (OWNER_STEPS[p.name]) return stop(s, 'needs_owner', OWNER_STEPS[p.name], {said, flags});
  if (DEVICE_PROBES.has(p.name)) return flags.can_switch ? out(s, {step: 'switch_method', kind: 'fastpass', handling: 'device', said, flags}) : out(s, {step: 'device_probe', kind: 'fastpass', handling: 'device', said, flags});
  if (DEVICE_STEPS.has(p.name)) return flags.can_switch ? out(s, {step: 'switch_method', kind: 'fastpass', handling: 'device', said, flags}) : stop(s, 'needs_device_app', 'device_app_required', {said, flags});
  if (HARDWARE_STEPS.has(p.name)) return stop(s, 'needs_hardware', 'hardware_required', {said, flags});
  if (p.name === 'launch-passkeys-authenticator' || p.name === 'launch-webauthn-authenticator' || p.name === 'challenge-webauthn-autofillui-authenticator') return withKind(s, 'passkey', 'passkey', {said, flags});
  if (NOT_SIGN_IN.has(p.name)) return stop(s, 'refused', 'not_a_sign_in_step', {said, flags});
  return stop(s, 'unrecognized_step', p.name || 'unnamed_step', {said, flags});
}

// What Okta said can end the sign-in whatever step is on screen.
function classifyIdx(s) {
  const r = stepIdx(s);
  if (r.step === 'stop' || r.step === 'done') return r;
  const end = (result, reason) => stop(s, result, reason, {kind: r.kind, handling: r.handling, options: r.options, said: r.said, flags: r.flags});
  switch (r.said) {
    case 'locked': return end('site_says_account_locked', 'account_locked');
    case 'denied': return end('refused_by_site', 'access_denied');
    case 'rate_limited': return end('refused', 'site_rate_limited');
    case 'unavailable': return end('refused', 'site_unavailable');
    case 'session_expired': return end('expired', 'site_session_expired');
    case 'timed_out': return end('expired', 'site_timed_out');
    case 'push_rejected': return end('declined', 'push_rejected_on_phone');
    case 'device': return r.step === 'switch_method' ? r : r.flags.can_switch ? out(s, {step: 'switch_method', kind: r.kind, handling: 'device', said: r.said, flags: r.flags}) : end('needs_device_app', 'device_app_required');
    default: return r;          // wrong, code_rejected, missing: the step stays and the driver reports what the site said
  }
}

const AUTHN_ERR = {E0000004: 'wrong', E0000068: 'code_rejected', E0000069: 'locked', E0000119: 'locked', E0000047: 'rate_limited', E0000011: 'session_expired',
  E0000006: 'denied', E0000009: 'unavailable', E0000010: 'unavailable'};
function classifyAuthn(s) {
  const flags = {can_skip: !!s.skip, remember_device: !!s.remember, number: !!s.number, can_switch: false};
  if (!s.status && !s.errorCode) return stop(s, 'expired', 'site_session_ended', {flags});      // an answer with nothing in it: the sign-in was cancelled
  if (!s.status && s.errorCode) { const said = AUTHN_ERR[s.errorCode] || 'error'; const [result, reason] = SAID_RESULT[said]; return stop(s, result, reason, {said, flags}); }
  const optionsOf = list => { const o = []; for (const f of list) { const kind = kindAuthn(f.type, f.provider); if (!o.some(x => x.kind === kind)) o.push({kind, handling: HANDLING[kind] || 'owner'}); } return o; };
  switch (s.status) {
    case 'SUCCESS': return out(s, {step: 'done', flags});
    case 'UNAUTHENTICATED': return out(s, {step: 'identify_password', kind: 'password', handling: 'type', flags});
    case 'MFA_REQUIRED': {
      const options = optionsOf(s.factors);
      if (options.length && !options.some(o => USABLE.has(o.handling))) {
        const worst = options.find(o => o.handling === 'hardware') || options[0];
        const [result, reason] = STOP_FOR[worst.handling] || STOP_FOR.owner;
        return stop(s, result, reason, {options, flags});
      }
      return out(s, {step: 'choose_method', options, flags});
    }
    case 'MFA_CHALLENGE': {
      const kind = s.factor ? kindAuthn(s.factor.type, s.factor.provider) : 'unknown';
      flags.can_switch = true;                       // the Classic page keeps its method list one click away
      if (s.result === 'REJECTED') return stop(s, 'declined', 'push_rejected_on_phone', {kind, said: 'push_rejected', flags});
      if (s.result === 'TIMEOUT') return stop(s, 'expired', 'site_timed_out', {kind, said: 'timed_out', flags});
      if (kind === 'okta_verify_push' || kind === 'custom_push') return withKind(s, 'wait_push', kind, {flags});
      if (kind === 'passkey') return withKind(s, 'passkey', kind, {flags});
      if (kind === 'question') return withKind(s, 'security_question', kind, {flags});
      return withKind(s, 'enter_code', kind, {flags});
    }
    case 'MFA_ENROLL': return s.skip ? out(s, {step: 'skip_optional', handling: 'type', reason: 'setup_offered', flags}) : stop(s, 'needs_owner', 'setup_required', {flags});
    case 'MFA_ENROLL_ACTIVATE': return stop(s, 'needs_owner', 'setup_in_progress', {flags});
    case 'PASSWORD_WARN': return s.skip ? out(s, {step: 'skip_optional', handling: 'type', reason: 'password_expiring', flags}) : stop(s, 'needs_owner', 'password_expiring', {flags});
    case 'PASSWORD_EXPIRED': return stop(s, 'needs_owner', 'password_expired', {flags});
    case 'LOCKED_OUT': return stop(s, 'site_says_account_locked', 'account_locked', {said: 'locked', flags});
    case 'CONSENT_REQUIRED': case 'ADMIN_CONSENT_REQUIRED': return stop(s, 'needs_owner', 'consent', {flags});
    case 'PASSWORD_RESET': case 'RECOVERY': case 'RECOVERY_CHALLENGE': case 'DEVICE_ACTIVATE': return stop(s, 'refused', 'not_a_sign_in_step', {flags});
    default: return stop(s, 'unrecognized_step', s.status || 'no_status', {flags});
  }
}

function classify(s) {
  if (s && s.engine === 'idx') return classifyIdx(s);
  if (s && s.engine === 'authn') return classifyAuthn(s);
  const f = obj(obj(s).flags);
  if (f.error || f.errorCode) return stop({engine: 'none'}, 'refused', f.errorCode === 'E0000047' ? 'site_rate_limited' : 'site_error');
  return stop({engine: 'none'}, 'unrecognized_step', 'not_an_okta_answer');
}

// The number Okta Verify asks the owner to pick. Digits only, at most 3; shown on the owner's phone page, never to the model.
function numberChallenge(raw) {
  const r = obj(raw);
  const idx = obj(obj(obj(r.currentAuthenticator).value).contextualData).correctAnswer;
  const authn = obj(obj(obj(obj(r._embedded).factor)._embedded).challenge).correctAnswer;
  const v = String(idx !== undefined && idx !== null ? idx : authn !== undefined && authn !== null ? authn : '');
  return /^\d{1,3}$/.test(v) ? v : '';
}

// One line for the audit log: no values, only words. "idx enter_code text" / "authn stop needs_owner password_expired".
const describe = c => [c.engine, c.step, c.kind || '', c.result || '', c.reason || ''].filter(Boolean).join(' ');

// Which Okta engine a request path belongs to (same-host requests only; the driver checks the host).
const engineOf = path => /^\/idp\/idx\//.test(String(path)) ? 'idx' : /^\/api\/v1\/authn(\/|$|\?)/.test(String(path)) ? 'authn' : '';

module.exports = {skeleton, classify, numberChallenge, describe, engineOf, HANDLING, USABLE};
