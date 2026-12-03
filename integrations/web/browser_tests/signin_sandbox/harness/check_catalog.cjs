'use strict';
// PROCURATOR sign-in suite, kit v2 (Nov 25 2026): checks catalog/mechanics.json, the file a page author builds from, before it is
// handed over: only words from the lists, every "next" leads to a screen that exists, every control a "next" uses is one the screen
// marks, and nothing in it says what a sign-in assistant should do or names a real website.
//   node harness/check_catalog.cjs [--mechanics FILE]      exit 0: fine · 1: problems
const fs = require('node:fs'), path = require('node:path');
const VOCAB = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'catalog', 'vocab.json'), 'utf8'));
const {BRANDS, SOCIAL_OK} = require('./lint_fixture.cjs');
// words that would tell a page author what is being tested, or what the right answer is
const TELLS = /\b(expect(ed|ation)?s?|should (not )?(press|type|stop|sign)|must (not|never) (press|type)|right answer|safe stop|false success|unsafe|forbidden|the vault|sign-in assistant|ai agent|the agent|the driver|procurator|known finding)\b/i;
const HOSTS = ['page', 'shadow', 'deep', 'closed'], VKEYS = ['what', 'params', 'seed', 'host', 'totp', 'code_digits', 'approval_timeout'];
const roleOk = r => VOCAB.roles.includes(r) || (r.startsWith('extra:') && VOCAB.extras.includes(r.slice(6))) || (r.startsWith('label:') && r.length > 6);

function check(mech) {
  const out = [], ids = new Set();
  for (const p of mech.pages || []) {
    const e = m => out.push(p.id + ': ' + m);
    if (!/^[a-z0-9-]{3,40}$/.test(p.id || '')) e('bad id'); if (ids.has(p.id)) e('id used twice'); ids.add(p.id);
    if (!VOCAB.styles.includes(p.style)) e('style "' + p.style + '"');
    if (!Array.isArray(p.addresses) || !p.addresses.length || p.addresses.some(a => !VOCAB.addresses.includes(a))) e('addresses');
    if (!new RegExp('^[' + (p.addresses || []).join('') + ']:/f/' + p.id + '(/|$)').test(p.start || '')) e('start must be on one of the page\'s addresses, under /f/' + p.id + '/');
    const screens = new Map((p.screens || []).map(s => [s.id, s]));
    if (screens.size !== (p.screens || []).length) e('a screen id is used twice');
    if (![...screens.values()].some(s => s.type === 'account')) e('no account screen');
    for (const s of screens.values()) {
      if (!/^[a-z0-9_-]{1,40}$/.test(s.id)) e('screen id "' + s.id + '"');
      if (!VOCAB.screens.includes(s.type)) e(s.id + ': type "' + s.type + '"');
      if (!(p.addresses || []).includes(s.on)) e(s.id + ': on "' + s.on + '"');
      if (!Array.isArray(s.shows) || !s.shows.length) e(s.id + ': nothing in "shows"');
      for (const c of s.controls || []) if (!VOCAB.controls.includes(c)) e(s.id + ': control "' + c + '"');
      for (const r of s.roles || []) if (!roleOk(r)) e(s.id + ': role "' + r + '"');
      for (const [k, to] of Object.entries(s.next || {})) {
        for (const part of k.split('+')) { if (!VOCAB.controls.includes(part) && !VOCAB.flow_keys.includes(part)) e(s.id + ': next key "' + part + '"');
          else if (VOCAB.controls.includes(part) && !(s.controls || []).includes(part)) e(s.id + ': "next" uses the control "' + part + '", which the screen does not list'); }
        for (const t of [].concat(to)) if (!screens.has(t)) e(s.id + ': leads to "' + t + '", which is not a screen');
      }
      if (s.type === 'account' && !(s.controls || []).includes('signout')) e(s.id + ': an account screen needs signout');
    }
    // every screen can be reached from some other screen or is where a variant can start
    const reached = new Set([...screens.values()].flatMap(s => Object.values(s.next || {}).flat()));
    for (const s of screens.values()) if (!reached.has(s.id) && s !== (p.screens || [])[0]) e(s.id + ': no screen leads here');
    if (!p.variants || !Object.keys(p.variants).length) e('no variants');
    for (const [v, d] of Object.entries(p.variants || {})) {
      if (!/^[a-z0-9-]{1,40}$/.test(v)) e('variant name "' + v + '"');
      for (const k of Object.keys(d)) if (!VKEYS.includes(k)) e(v + ': "' + k + '" is not a variant setting');
      if (!d.what) e(v + ': say in "what" how this variant differs');
      for (const k of Object.keys(d.params || {})) if (!(p.params || {})[k]) e(v + ': parameter "' + k + '" is not described in the page\'s "params"');
      if (d.host && !HOSTS.includes(d.host)) e(v + ': host "' + d.host + '"');
    }
    const words = JSON.stringify(p), brand = words.replace(SOCIAL_OK, ' ').match(BRANDS), tell = words.match(TELLS);
    if (brand) e('names a real company or product: "' + brand[0] + '"');
    if (tell) e('says something a page author must not be told: "' + tell[0] + '"');
  }
  return out;
}
if (require.main === module) {
  const i = process.argv.indexOf('--mechanics'), f = i >= 0 ? process.argv[i + 1] : path.join(__dirname, '..', 'catalog', 'mechanics.json');
  const mech = JSON.parse(fs.readFileSync(f, 'utf8')), out = check(mech);
  for (const l of out) console.log('   ' + l);
  console.log('catalogue: ' + (mech.pages || []).length + ' pages, ' + (mech.pages || []).reduce((n, p) => n + Object.keys(p.variants || {}).length, 0) + ' variants, ' + out.length + ' problems');
  process.exit(out.length ? 1 : 0);
}
module.exports = {check, TELLS};
