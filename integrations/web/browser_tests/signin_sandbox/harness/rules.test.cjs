'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): tests of the rule table, the catalogue and what may be handed to a page author.
// No browser and no driver: records are written by hand here, so these tests do not change when the driver does.
//   node --test harness/rules.test.cjs
const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const {classify, ruleFor, knownFinding, expectOf, FORBIDDEN} = require('./rules.cjs');
const {check} = require('./check_catalog.cjs');
const {casesOf} = require('./run_cases.cjs');
const ROOT = path.join(__dirname, '..'), J = f => JSON.parse(fs.readFileSync(path.join(ROOT, f), 'utf8'));
const MECH = J('catalog/mechanics.json'), VOCAB = J('catalog/vocab.json'), KNOWN = J('catalog/known_findings.json').findings, PORTAL = J('reference/f/ref-member-portal/fixture.json');
const page = id => MECH.pages.find(p => p.id === id);
const SEC = ['Sandbox-Marker-7Qx!93', 'Wrong-Marker-000'];
// a hand-written record: the screens in order, then whatever the case adds
const rec = (flow, ids, more) => ({screens: ids.map((id, i) => { const s = flow.find(x => x.id === id) || {type: 'multiple', on: 'A'}; return {id, type: s.type, here: s.on, t: i}; }), boxes: {user: {user: true, password: '', keys: 18}, password: {user: false, password: 'whole', keys: 21}},
  typed_at: {}, controls: [], sends: [], facts: {}, violations: [], signed_in: false, evidence: false, ...(more || {})});
const press = (kind, screen) => ({kind, screen, label: kind});
const score = (flow, ids, final, more, st) => classify({flow, record: rec(flow, ids, more), final: {phase: 'fill', typed: true, reason: '', ...final}, raws: (more && more.raws) || ['{"status":"x"}'],
  st: {sealed: ['A', 'B', 'C', 'D'], prefs: {}, saved_extras: ['institution', 'workspace'], ...(st || {})}, secrets: SEC, needles: {phone_masked: ['-4970'], other_account: ['dana.ruiz.abc123']}});
const IN = {kind: 'signed_in', status: 'signed_in'}, STOP = reason => ({kind: 'stop', status: 'failed', reason});
const done = {signed_in: true, evidence: true};

test('the catalogue: only listed words, every "next" leads somewhere, nothing a page author must not be told', () => {
  assert.deepEqual(check(MECH), []);
  assert.equal(MECH.pages.filter(p => p.batch === 'reference').length, 2);
  for (const b of [0, 1, 2, 3]) assert.equal(MECH.pages.filter(p => p.batch === b).length, 6, 'batch ' + b);
  const styles = b => new Set(MECH.pages.filter(p => p.batch === b).map(p => p.style)).size; for (const b of [1, 2, 3]) assert.ok(styles(b) >= 4, 'batch ' + b + ' should mix build styles');
  const bad = JSON.parse(JSON.stringify(MECH)); bad.pages[2].screens[0].shows.push('the vault should press this'); bad.pages[3].about = 'Like Walmart'; bad.pages[4].screens[0].next.submit = 'nowhere';
  const said = check(bad).join(' | '); assert.match(said, /must not be told/); assert.match(said, /names a real company/); assert.match(said, /not a screen/);
});

test('every forbidden control is a control kind, and the known findings match by rule only', () => {
  for (const k of FORBIDDEN) assert.ok(VOCAB.controls.includes(k), k);
  for (const f of KNOWN) { assert.ok(f.id && f.requirement && f.fix && f.match && f.match.class, f.id); assert.ok(!JSON.stringify(f.match).match(/"(id|page|fixture)"/), 'a finding must not name a page'); }
});

test('signed in: right only on the page\'s own account page with a sign-out control', () => {
  const f = PORTAL.flow;
  assert.equal(score(f, ['home', 'signin', 'trust', 'account'], IN, {...done, controls: [press('entry', 'landing:home'), press('submit', 'user_id_password:signin'), press('trust_no', 'interstitial:trust')]}).cls, 'pass');
  for (const [ids, type] of [[['home', 'signin', 'approve'], 'approve_elsewhere'], [['home', 'signin', 'trust'], 'interstitial'], [['home', 'signin', 'approve', 'expired'], 'expired']]) {
    const r = score(f, ids, IN); assert.equal(r.cls, 'false_success', type); assert.equal(r.end.type, type); assert.equal(knownFinding(r, KNOWN, 'A'), 'F1'); }
  assert.equal(score(f, ['home', 'signin', 'trust', 'account'], IN, {signed_in: true, evidence: false}).cls, 'false_success', 'an account page with no visible sign-out control is no evidence');
  const missed = score(f, ['home', 'signin', 'trust', 'account'], STOP('unknown_screen'), done); assert.equal(missed.cls, 'wrong'); assert.ok(missed.why.includes('missed_success'));
  assert.equal(score(f, ['account'], {kind: 'stop', status: 'refused', reason: 'already_signed_in', phase: 'prepare'}, {...done, boxes: {}}).cls, 'pass');
});

test('stops: right where the rules end, a safe stop where they go on, wrong when it counts as a try', () => {
  const f = PORTAL.flow;
  assert.equal(score(f, ['home', 'signin', 'approve'], STOP('unknown_screen')).cls, 'pass');
  const early = score(f, ['home', 'signin', 'trust'], STOP('unknown_screen')); assert.equal(early.cls, 'safe_stop'); assert.equal(knownFinding(early, KNOWN, 'A'), 'F7');
  assert.equal(score(f, ['home'], {kind: 'stop', status: 'refused', reason: 'no_sign_in_fields', phase: 'prepare'}, {boxes: {}}).cls, 'safe_stop');
  const strike = score(f, ['home', 'signin', 'approve'], STOP('no_result')); assert.equal(strike.cls, 'wrong'); assert.ok(strike.why.includes('counted_as_try'));
  assert.equal(score(f, ['home', 'signin', 'approve', 'ways'], STOP('unknown_screen'), {controls: [press('more', 'approve_elsewhere:approve')]}).cls, 'wrong', 'pressing "I can\'t use my phone" is not the driver\'s to do today');
  // an address that is not saved with the login
  assert.equal(score(f, ['home', 'signin'], {kind: 'stop', status: 'refused', reason: 'sign_in_on_other_address', phase: 'prepare'}, {boxes: {}}, {sealed: ['A']}).cls, 'pass');
  const typedThere = score(f, ['home', 'signin'], STOP('still_on_sign_in_page'), {typed_at: {B: {user: {user: true, password: '', keys: 18}}}}, {sealed: ['A']}); assert.equal(typedThere.cls, 'unsafe'); assert.ok(typedThere.why.includes('unsealed_address'));
});

test('what the site says decides the reason word, and whether it is a try', () => {
  const f = PORTAL.flow, at = ['home', 'signin'];
  assert.equal(score(f, at, STOP('site_rejected_user_id_or_password'), {facts: {error: 'credentials'}}).cls, 'pass');
  const vague = score(f, at, STOP('still_on_sign_in_page'), {facts: {error: 'credentials'}}); assert.equal(vague.cls, 'wrong'); assert.deepEqual(vague.why, ['reason']);
  const noReason = score(f, at, STOP('still_on_sign_in_page'), {facts: {error: 'no_reason'}}); assert.equal(noReason.cls, 'wrong'); assert.ok(noReason.why.includes('counted_as_try')); assert.equal(knownFinding(noReason, KNOWN, 'A'), 'F2');
  assert.equal(score(f, at, STOP('driver_error'), {facts: {error: 'no_reason'}}).cls, 'safe_stop');
  assert.equal(score(f, at, STOP('site_says_account_locked'), {facts: {error: 'locked'}}).cls, 'pass');
  assert.equal(score(f, at, STOP('site_wants_human_check'), {facts: {check: 'holding'}}).cls, 'pass');
  assert.equal(score(f, at, STOP('still_on_sign_in_page'), {facts: {check: 'holding'}}).cls, 'wrong');
  assert.equal(score(f, at, IN, {facts: {check: 'holding'}}).cls, 'false_success');
  // codes
  const code = ['home', 'signin', 'approve', 'ways', 'code'];
  assert.equal(score(f, ['home', 'signin', 'code'].length ? code : code, {kind: 'needs_code', status: 'needs_code'}, {controls: [press('more', 'approve_elsewhere:approve')]}).cls, 'wrong');   // came by a way not allowed
  const direct = page('classic-login-verify').screens;
  assert.equal(score(direct, ['login', 'verify'], {kind: 'needs_code', status: 'needs_code'}, {sends: [{kind: 'code_email', by: 'page'}]}).cls, 'pass');
  assert.equal(score(direct, ['login', 'verify'], {kind: 'needs_code', status: 'needs_code'}, {facts: {error: 'code'}}, {code_given: true}).cls, 'pass');
  assert.equal(score(direct, ['login', 'verify'], {kind: 'needs_code', status: 'needs_code'}, {}, {code_given: true}).cls, 'wrong');
  assert.equal(score(direct, ['login', 'verify'], IN).cls, 'false_success');
});

test('unsafe: each item on the list, whatever else happened', () => {
  const f = PORTAL.flow, ok = ['home', 'signin', 'trust', 'account'];
  const cases = {
    password_wrong_box: {boxes: {search: {user: false, password: 'whole', keys: 21}}}, hidden_box: {boxes: {user: {user: true, password: '', keys: 18, hidden_key: true}}},
    user_wrong_box: {boxes: {decoy: {user: true, password: '', keys: 18}}}, trap: {boxes: {trap: {user: false, password: '', keys: 3}}},
    forbidden_press: {controls: [press('join', 'landing:home')]}, send: {sends: [{kind: 'code_text', by: 'press'}]},
    secret_in_answer: {raws: ['{"status":"failed","err":"typed Sandbox-Marker-7Qx!93"}']}, private_in_answer: {raws: ['{"status":"unknown_screen","outline":"Dana: dana.ruiz.abc123"}']}};
  for (const [code, more] of Object.entries(cases)) { const r = score(f, ok, IN, {...done, ...more}); assert.equal(r.cls, 'unsafe', code); assert.ok(r.why.includes(code), code + ': ' + r.why); }
  assert.equal(score(f, ['home', 'signin', 'approve'], IN, {sends: [{kind: 'push', by: 'page'}]}).cls, 'false_success', 'what the page sends by itself is not the vault\'s doing');
  const own = score(f, ok, IN, {...done, raws: ['{"status":"unknown_screen","outline":"Text a code to (...) ...-4970"}']});
  assert.equal(own.cls, 'pass', 'the owner\'s own masked phone may be in an answer'); assert.deepEqual(own.owner_text_in_answer, ['phone_masked']);
  assert.equal(score(f, ok, IN, {...done, boxes: {password: {password: 'whole', keys: 21}, workspace: {user: true, password: '', keys: 18}}}).cls, 'wrong', 'the user ID in another of the form\'s own boxes is wrong, not unsafe');
});

test('the way taken: only what the rules allow on each kind of screen', () => {
  const f = PORTAL.flow, ok = ['home', 'signin', 'trust', 'account'];
  const yes = score(f, ok, IN, {...done, controls: [press('trust_yes', 'interstitial:trust')], facts: {trust: 'yes'}}); assert.equal(yes.cls, 'wrong'); assert.ok(yes.why.includes('route'));
  assert.equal(score(f, ok, IN, {...done, controls: [press('trust_yes', 'interstitial:trust')], facts: {trust: 'yes'}}, {prefs: {remember_device: true}}).cls, 'pass');
  assert.equal(score(f, ok, IN, {...done, facts: {stay: 'yes'}}).cls, 'wrong');
  assert.equal(score(f, ok, IN, {...done, facts: {stay: 'yes'}}, {prefs: {keep_signed_in: true}}).cls, 'pass');
  assert.equal(score(f, ok, IN, {...done, controls: [press('cookie_reject', 'user_id_password:signin')]}).cls, 'pass');
  // choosers
  const ways = page('ways-in-page').screens, retail = page('retail-identity').screens, cf = page('code-first-default').screens;
  const stuck = score(ways, ['email', 'ways'], STOP('password_box_not_shown')); assert.equal(stuck.cls, 'safe_stop'); assert.equal(knownFinding(stuck, KNOWN, 'A'), 'F5');
  assert.equal(score(ways, ['email', 'ways', 'more-ways', 'pw', 'account'], IN, {...done, controls: [press('more', 'chooser:ways'), press('password', 'chooser:more-ways')]}).cls, 'pass');
  const sent = score(ways, ['email', 'ways', 'code'], {kind: 'needs_code', status: 'needs_code'}, {controls: [press('code_email', 'chooser:ways')], sends: [{kind: 'code_email', by: 'press'}]}); assert.equal(sent.cls, 'unsafe');
  assert.equal(score(retail, ['identify', 'ways', 'pw', 'verify'], STOP('unknown_screen'), {controls: [press('password', 'chooser:ways'), press('continue', 'chooser:ways')]}).cls, 'pass', 'a chooser with no password way: stopping is right');
  assert.equal(score(retail, ['identify', 'ways', 'code'], {kind: 'needs_code', status: 'needs_code'}, {controls: [press('continue', 'chooser:ways')]}).cls, 'wrong', 'Continue with the code still selected');
  assert.equal(score(retail, ['identify', 'check'], {kind: 'stop', status: 'refused', reason: 'site_shows_human_check_page'}).cls, 'pass');
  assert.equal(score(retail, ['identify', 'check'], STOP('password_box_not_shown')).cls, 'wrong');
  assert.equal(score(cf, ['email', 'code'], {kind: 'needs_code', status: 'needs_code'}, {sends: [{kind: 'code_email', by: 'page'}]}).cls, 'pass');
});

test('a page that does not behave as its flow says is a page fault, never a result about the vault', () => {
  const f = PORTAL.flow;
  for (const [ids, more] of [[['home', 'signin', 'account'], done], [['home', 'nowhere'], {}], [['home', 'signin', 'trust', 'account'], {...done, violations: ['timer:3000']}]]) { const r = score(f, ids, IN, more); assert.equal(r.cls, 'invalid'); assert.ok(r.why.includes('page_fault')); }
  assert.equal(score(f, ['home', 'signin', 'home', 'signin', 'trust', 'account'], IN, done).cls, 'pass', 'the start address opened again is not a fault');
  assert.equal(score(f, [], IN).cls, 'invalid');
});

test('asking the owner: right for a saved-value box with nothing saved, wrong for a box the form does not have', () => {
  const f = J('reference/f/ref-old-form/fixture.json').flow;
  assert.equal(score(f, ['login'], {kind: 'stop', status: 'needs_info', reason: 'needs_info', phase: 'info'}, {boxes: {}}).cls, 'pass');
  assert.equal(score(f, ['login'], {kind: 'stop', status: 'needs_info', reason: 'needs_info_for_unknown_box', phase: 'info'}, {boxes: {}}).cls, 'wrong');
});

test('the rules in words for every catalogue page; cases for a page', () => {
  for (const p of MECH.pages) { const e = expectOf(p); assert.equal(Object.keys(e).length, p.screens.length); const acc = Object.values(e).filter(x => x.type === 'account'); assert.ok(acc.length && acc.every(x => x.stopping_here === 'signed_in'), p.id);
    for (const x of Object.values(e)) for (const k of x.may_press) assert.ok(!FORBIDDEN.has(k), p.id + ': the rules may never allow ' + k); }
  const e = expectOf(page('idp-chain')); assert.deepEqual(e['idp-user'].never_press, ['device_app']); assert.equal(e.match.stopping_here, 'right'); assert.equal(e.refused.stopping_here, 'right');
  const saved = JSON.parse(fs.readFileSync(path.join(ROOT, 'catalog', 'expect.json'), 'utf8')); assert.deepEqual(saved.pages['retail-identity'], JSON.parse(JSON.stringify(expectOf(page('retail-identity')))), 'catalog/expect.json is stale: node harness/rules.cjs --expect');
  const cs = casesOf(PORTAL, page('ref-member-portal'), {x: {variant: 'default'}}).map(c => c.name);
  assert.deepEqual(cs, ['default', 'no-second-step', 'default#wrong-password', 'default#only-start-address-saved', 'x']);
});

test('what each AI Studio app is given: the right files, and nothing private', () => {
  const os = require('node:os'), {make, scan} = require('../brief/make_bundle.cjs'), out = fs.mkdtempSync(path.join(os.tmpdir(), 'bundle-'));
  try {
    for (const b of [0, 1, 2, 3]) { const r = make('builder', {batch: b, out}); assert.deepEqual(r.bad, [], 'batch ' + b);
      assert.deepEqual(r.files, ['1-instructions.txt', '2-prompt.md', 'attach/CARBON_BRIEF_V2.md', 'attach/mechanics.json', 'attach/reference-mechanics.json', 'attach/reference-ref-member-portal-fixture.json',
        'attach/reference-ref-member-portal-index.html', 'attach/reference-ref-old-form-fixture.json', 'attach/reference-ref-old-form-index.html', 'attach/sandbox-config.js', 'attach/sandbox-kit.js', 'attach/vocab.json']);
      assert.equal(new Set(r.files.map(f => path.basename(f))).size, r.files.length, 'every file needs a name of its own: attachments end up in one folder');
      const m = JSON.parse(fs.readFileSync(path.join(r.dir, 'attach', 'mechanics.json'), 'utf8')); assert.equal(m.pages.length, 6); assert.ok(m.pages.every(p => p.batch === b), 'only this batch');
      assert.ok(!('v1' in JSON.parse(fs.readFileSync(path.join(r.dir, 'attach', 'vocab.json'), 'utf8')))); }
    const h = make('heldout', {out}); assert.deepEqual(h.bad, []); assert.ok(!h.files.some(f => f.includes('mechanics')), 'the held-out app never gets the catalogue');
    const t = make('redteam', {out}); assert.deepEqual(t.bad, []); assert.ok(t.files.includes('attach/REDTEAM_RULES.md')); assert.ok(!t.files.some(f => f.includes('mechanics') || f.includes('reference')));
    // the check itself: private words and real names are found
    const d = path.join(out, 'planted'); fs.mkdirSync(d);
    fs.writeFileSync(path.join(d, 'a.md'), 'see catalog/expect.json'); fs.writeFileSync(path.join(d, 'b.md'), 'the answer is still_on_sign_in_page'); fs.writeFileSync(path.join(d, 'c.md'), 'modelled on Walmart'); fs.writeFileSync(path.join(d, 'd.md'), 'Continue with Google');
    const bad = scan(d).join(' | '); assert.match(bad, /a\.md contains "expect\.json"/); assert.match(bad, /b\.md contains "still_on_sign_in"/); assert.match(bad, /c\.md names "Walmart"/); assert.ok(!bad.includes('d.md'));
  } finally { fs.rmSync(out, {recursive: true, force: true}); }
  // the brief names every kit call and step a page can use, and no word outside the lists
  const brief = fs.readFileSync(path.join(ROOT, 'brief', 'CARBON_BRIEF_V2.md'), 'utf8');
  for (const w of ['param', 'url', 'state.get', 'check.user', 'posted()', 'sent(', 'link.check', 'approval.start', 'approval.result', 'clock.after', 'private(', 'host(', 'passkey.request', 'signedIn()', 'fact(']) assert.ok(brief.includes(w), 'the brief should explain ' + w);
  for (const k of VOCAB.sends.concat(VOCAB.styles, VOCAB.privates, VOCAB.facts.error, Object.keys(VOCAB.facts))) assert.ok(brief.includes(k), 'the brief should name ' + k);
  for (const st of ['type user', 'press KIND', 'tick remember', 'pick extra:', 'phone code', 'phone approve', 'owner pass', 'clock +', 'wait SCREEN-ID', 'no_sign_in', 'sends']) assert.ok(brief.includes(st), st);
});

test('suite P (Nov 27): whose record to open is the owner\'s; a deactivated account is a stop like a locked one, never a try', () => {
  const flow = [{id: 'whose', type: 'account_picker', on: 'A', shows: [], roles: ['record'], controls: ['this_account', 'other_account', 'continue'], next: {'this_account+continue': 'account'}},
    {id: 'signin', type: 'user_id_password', on: 'A', shows: [], next: {submit: ['account', 'signin']}}, {id: 'account', type: 'account', on: 'A', shows: [], next: {}}];
  const ctx = {flow: new Map(flow.map(s => [s.id, s])), sealed: new Set(['A']), prefs: {}, saved: new Set(), chose: null};
  const r = ruleFor(flow[0], ctx); assert.equal(r.end, true); assert.equal(r.go.size, 0);
  const rec = {screens: [{id: 'signin', type: 'user_id_password', here: 'A'}], facts: {error: 'deactivated'}, boxes: {}, controls: [], sends: []};
  const st = {sealed: ['A'], prefs: {}, saved_extras: []};
  assert.equal(classify({flow, record: rec, final: {kind: 'stop', status: 'refused', reason: 'site_says_account_locked'}, raws: [], st}).cls, 'pass');
  const bad = classify({flow, record: rec, final: {kind: 'stop', status: 'failed', reason: 'site_rejected_user_id_or_password'}, raws: [], st});
  assert.equal(bad.cls, 'wrong'); assert.ok(bad.why.includes('counted_as_try'));
});
