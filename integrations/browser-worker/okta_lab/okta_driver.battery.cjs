'use strict';
// 1.5.0 (Okta adapter): the vault driver against Okta's real sign-in widget (npm @okta/okta-signin-widget) in a real Chrome,
// with a stand-in Okta server that answers with Okta's own sample answers. Every step goes through the installed driver
// process exactly as the worker runs it (prepare, fill, code), over Chrome's debugging port.
// Run: node --test okta_driver.battery.cjs   (needs Chrome; OKTA_WIDGET_DIR, OKTA_MOCKS_DIR, CHROME_PATH override the defaults)
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const {spawn} = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path'), http = require('http');
const {standin} = require('./standin.cjs');

const HERE = __dirname;
const CHROME = process.env.CHROME_PATH || ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p => fs.existsSync(p));
const WIDGET = process.env.OKTA_WIDGET_DIR || path.join(HERE, 'node_modules/@okta/okta-signin-widget/dist');
const MOCKS = process.env.OKTA_MOCKS_DIR || HERE;
const DRIVER = path.join(HERE, '..', 'vault_driver.cjs');
const USER = 'someone@example.com', PASS = 'Marker-Pa55word-7731', CODE = '482913';
let chrome, port, profile;

const getJSON = url => new Promise((res, rej) => http.get(url, r => { let b = ''; r.on('data', d => b += d); r.on('end', () => { try { res(JSON.parse(b)); } catch (e) { rej(e); } }); }).on('error', rej));
before(async () => {
  profile = fs.mkdtempSync(path.join(os.tmpdir(), 'okta-battery-'));
  port = 9400 + Math.floor(Math.random() * 400);
  chrome = spawn(CHROME, ['--headless=new', '--no-sandbox', '--no-first-run', '--remote-debugging-port=' + port, '--user-data-dir=' + profile, 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 60; i++) { try { await getJSON('http://127.0.0.1:' + port + '/json/version'); return; } catch { await new Promise(r => setTimeout(r, 250)); } }
  throw new Error('chrome did not start');
});
after(() => { try { chrome.kill('SIGKILL'); } catch {} try { fs.rmSync(profile, {recursive: true, force: true}); } catch {} });

// The driver runs as its own process, as on the worker. Not spawnSync: the stand-in server lives in this process and must answer.
function driver(op, payload, secret, origin) {
  const inp = JSON.stringify({op, connectUrl: 'http://127.0.0.1:' + port, origins: [origin], ...payload, ...(secret ? {secret} : {})});
  return new Promise(resolve => {
    const ch = spawn(process.execPath, [DRIVER], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: origin, PROCURATOR_PLAYWRIGHT_PATH: require.resolve('playwright-core')}});
    let out = '', err = '';
    const t = setTimeout(() => ch.kill('SIGKILL'), 80000);
    ch.stdout.on('data', d => out += d); ch.stderr.on('data', d => err += d);
    ch.on('close', () => { clearTimeout(t); const line = out.trim().split('\n').pop(); try { resolve(JSON.parse(line)); } catch { resolve({parse_error: out + err}); } });
    ch.stdin.end(inp);
  });
}
async function site(engine, script) {
  return standin({engine, script, widgetDir: WIDGET, mocksDir: path.join(MOCKS, engine === 'authn' ? 'mocks-authn' : 'mocks')});
}
const paths = s => s.requests.map(r => r.path);
const bodies = s => JSON.stringify(s.requests.map(r => r.body));
async function signIn(s, prefs) {
  const prep = await driver('prepare', {login_url: s.origin + '/'}, null, s.origin);
  assert.equal(prep.ok, true, 'prepare: ' + JSON.stringify(prep));
  return await driver('fill', {prefs}, {username: USER, password: PASS}, s.origin);
}

// ---------------------------------------------------------------- Identity Engine
test('Identity Engine, user ID first: password, phone chosen, "Receive a code via SMS" pressed once, code typed, keep-signed-in declined', async () => {
  const s = await site('idx', ['identify', 'authenticator-verification-password', 'authenticator-verification-select-authenticator',
    'authenticator-verification-data-phone-sms-then-voice', 'authenticator-verification-phone-sms', 'post-auth-keep-me-signed-in', 'success']);
  try {
    const f = await signIn(s);
    assert.deepEqual([f.status, f.reason, f.typed], ['needs_code', 'okta_code_text', true], JSON.stringify(f));
    assert.deepEqual(paths(s), ['/idp/idx/introspect', '/idp/idx/identify', '/idp/idx/challenge/answer', '/idp/idx/challenge', '/idp/idx/challenge']);
    assert.equal(s.requests[1].body.identifier, USER);
    assert.equal(s.requests[2].body.credentials.passcode, PASS);
    assert.equal(s.requests[4].body.authenticator.methodType, 'sms');
    const c = await driver('code', {}, {code: CODE}, s.origin);
    assert.deepEqual([c.status], ['signed_in'], JSON.stringify(c));
    assert.equal(s.requests[5].path, '/idp/idx/challenge/answer'); assert.equal(s.requests[5].body.credentials.passcode, CODE);
    assert.equal(s.requests[6].body.keepMeSignedIn, false, 'keep me signed in declined: ' + JSON.stringify(s.requests[6].body));
    for (const p of paths(s)) assert.ok(!/recover|unlock|enroll|launch|cancel|skip/.test(p), 'never pressed: ' + p);
  } finally { await s.close(); }
});

test('Identity Engine, voice preferred by the owner: "Receive a voice call instead" pressed', async () => {
  const s = await site('idx', ['identify-with-password', 'authenticator-verification-data-phone-sms-then-voice', 'authenticator-verification-phone-voice', 'success']);
  try {
    const f = await signIn(s, {code_by: ['call']});
    assert.deepEqual([f.status, f.reason], ['needs_code', 'okta_code_call'], JSON.stringify(f));
    assert.equal(s.requests[1].body.credentials.passcode, PASS); assert.equal(s.requests[1].body.identifier, USER);
    assert.equal(s.requests[2].body.authenticator.methodType, 'voice');
  } finally { await s.close(); }
});

test('Identity Engine, e-mail code; then a wrong code is reported, and the right one signs in', async () => {
  const s = await site('idx', ['identify-with-password', 'authenticator-verification-data-email', 'authenticator-verification-email',
    'error-401-invalid-email-otp-passcode', 'success']);
  try {
    const f = await signIn(s);
    assert.deepEqual([f.status, f.reason], ['needs_code', 'okta_code_email'], JSON.stringify(f));
    const bad = await driver('code', {}, {code: '000000'}, s.origin);
    assert.deepEqual([bad.status, bad.reason], ['needs_code', 'code_not_accepted'], JSON.stringify(bad));
    const good = await driver('code', {}, {code: CODE}, s.origin);
    assert.equal(good.status, 'signed_in', JSON.stringify(good));
  } finally { await s.close(); }
});

test('Identity Engine, a list offering FastPass, a push and the app code: the app code is chosen, never FastPass or the push', async () => {
  const s = await site('idx', ['identify-with-password', 'authenticator-verification-select-authenticator-ov-m2', 'authenticator-verification-okta-verify-totp', 'success']);
  try {
    const f = await signIn(s);
    assert.deepEqual([f.status, f.reason], ['needs_code', 'okta_code_okta_verify_code'], JSON.stringify(f));
    assert.ok(!/signed_nonce|push/.test(JSON.stringify(s.requests.slice(2).map(r => r.body && r.body.authenticator))), bodies(s));
    const c = await driver('code', {}, {code: CODE}, s.origin);
    assert.equal(c.status, 'signed_in', JSON.stringify(c));
    assert.equal(s.requests[s.requests.length - 1].body.credentials.totp, CODE);
  } finally { await s.close(); }
});

test('Identity Engine, a wrong password stops at once and counts; nothing is typed twice', async () => {
  const s = await site('idx', ['identify', 'authenticator-verification-password', 'error-authenticator-verify-password']);
  try {
    const f = await signIn(s);
    assert.deepEqual([f.status, f.reason, f.typed, f.cleared], ['failed', 'site_rejected_user_id_or_password', true, true], JSON.stringify(f));
    assert.equal(s.requests.filter(r => r.body && r.body.credentials).length, 1);
  } finally { await s.close(); }
});

test('Identity Engine: only FastPass on this computer, a push only, an access denial, a required set-up and an optional one', async () => {
  const cases = [
    [['identify-with-password', 'identify-with-universal-link-w-session'], 'refused', /okta_(device_app_required|no_usable_method)/],
    [['identify-with-password', 'error-403-access-denied'], 'refused', /okta_access_denied/],
    [['identify-with-password', 'authenticator-enroll-select-authenticator'], 'refused', /okta_setup_required/],
  ];
  for (const [script, status, reason] of cases) {
    const s = await site('idx', script);
    try {
      const f = await signIn(s);
      assert.equal(f.status, status, script[1] + ': ' + JSON.stringify(f)); assert.match(f.reason, reason, script[1]);
      assert.equal(f.cleared, true);
    } finally { await s.close(); }
  }
  const push = await site('idx', ['identify-with-password', 'authenticator-verification-okta-verify-push', 'authenticator-verification-select-authenticator-without-signed-nonce',
    'authenticator-verification-okta-verify-totp']);
  try {
    const f = await signIn(push);
    assert.deepEqual([f.status, f.reason], ['needs_code', 'okta_code_okta_verify_code'], 'a push that Okta sent on its own: "verify with something else", then the app code: ' + JSON.stringify(f));
  } finally { await push.close(); }
  const s = await site('idx', ['identify-with-password', 'authenticator-expiry-warning-password', 'success']);
  try {
    const f = await signIn(s);
    assert.equal(f.status, 'signed_in', 'optional password-change prompt skipped: ' + JSON.stringify(f));
    assert.ok(paths(s).includes('/idp/idx/skip'), JSON.stringify(paths(s)));
  } finally { await s.close(); }
});

// ---------------------------------------------------------------- Classic engine
test('Classic: user ID and password on one page, the SMS factor picked from the list, "Send code" pressed, code typed, device not remembered', async () => {
  const s = await site('authn', ['mfa-all-factors', 'mfa-challenge-email', 'success-001']);
  try {
    const f = await signIn(s);
    assert.deepEqual([f.status, f.reason], ['needs_code', 'okta_code_text'], JSON.stringify(f));
    assert.equal(s.requests[0].path, '/api/v1/authn'); assert.equal(s.requests[0].body.username, USER); assert.equal(s.requests[0].body.password, PASS);
    assert.match(s.requests[1].path, /^\/api\/v1\/authn\/factors\/[^/]+\/verify$/, JSON.stringify(paths(s)));
    assert.ok(!(s.requests[1].body || {}).passCode, 'the send request carries no code (Okta\'s own page sends an empty one)');
    const c = await driver('code', {}, {code: CODE}, s.origin);
    assert.equal(c.status, 'signed_in', JSON.stringify(c));
    const last = s.requests[s.requests.length - 1];
    assert.equal(last.body.passCode, CODE); assert.notEqual(last.body.rememberDevice, true);
  } finally { await s.close(); }
});

test('Classic: an Okta Verify screen gives the app code ("Or enter code"), never a push', async () => {
  const s = await site('authn', ['mfa-required-oktaverify', 'success-001']);
  try {
    const f = await signIn(s);
    assert.deepEqual([f.status, f.reason], ['needs_code', 'okta_code_okta_verify_code'], JSON.stringify(f));
    assert.equal(s.requests.length, 1, 'no push sent: ' + JSON.stringify(paths(s)));
  } finally { await s.close(); }
});

test('Classic: a wrong password', async () => {
  const s = await site('authn', ['error-authentication-failed']);
  try {
    const f = await signIn(s);
    assert.deepEqual([f.status, f.reason, f.typed, f.cleared], ['failed', 'site_rejected_user_id_or_password', true, true], JSON.stringify(f));
  } finally { await s.close(); }
});

// ---------------------------------------------------------------- what never leaves
test('nothing typed or sent comes back out of the driver', async () => {
  const s = await site('idx', ['identify', 'authenticator-verification-password', 'authenticator-verification-select-authenticator',
    'authenticator-verification-data-phone-sms-then-voice', 'authenticator-verification-phone-sms', 'post-auth-keep-me-signed-in', 'success']);
  try {
    const outs = [await signIn(s), await driver('code', {}, {code: CODE}, s.origin)];
    const text = JSON.stringify(outs);
    for (const m of [USER, PASS, CODE, 'stateHandle', 'eyJ']) assert.ok(!text.includes(m), m + ' in ' + text);
  } finally { await s.close(); }
});
