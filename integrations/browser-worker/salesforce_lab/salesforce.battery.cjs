'use strict';
// The Salesforce battery (Dec 3, 2026). Pages built with Salesforce's OWN page runtime (lwc, its synthetic shadow, its base
// components and its design system, compiled by its compiler) in a real Chrome, read and operated by PROCURATOR's driver and
// signed in to by its vault, each run as the machine's worker runs it (one process per job).
// Why it exists: on Dec 2 the driver could not open a real Experience Cloud sign-in page. The look-alike pages the vault had
// been tested on since Nov 24 used the browser's shadow DOM; the real runtime replaces it with its own, which behaves
// differently (it forbids calls, hides shadow content from the page's own queries, and so on). A look-alike cannot show that.
// Every page here is therefore run twice: with the synthetic shadow (Lightning Experience and Experience Builder sites) and
// with the browser's own shadow DOM (LWC elsewhere, and components that opt in to native shadow).
// Build first: npm install --ignore-scripts && node build.mjs. Needs Chrome:
//   PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test --test-concurrency=1 salesforce.battery.cjs
// Invented account and values only. Nothing here touches a real website.
const { test, before, after, describe } = require('node:test');
const assert = require('node:assert/strict');
const L = require('./lab.cjs');
process.env.PROCURATOR_PLAYWRIGHT_PATH = L.PW;
const { digest } = require(L.RUNNER);
const SM = require('../signin_map.cjs');

const USER = 'owner@example.com', PASS = 'Right-Pass-123';
const MODES = ['synthetic', 'native'].filter(L.built);
const skip = !MODES.length && 'the lab pages are not built (npm install --ignore-scripts && node build.mjs in this folder)';
let chrome, server, A;

before(async () => {
    if (skip) return;
    chrome = await L.startChrome();
    const fs = require('node:fs'), path = require('node:path');
    server = await L.serve(u => {
        const m = /^\/(synthetic|native)\/(login|login-open)$/.exec(u.pathname);
        if (m) return L.pageHtml(m[1], 'signin', { open: m[2] === 'login-open', title: 'Login', inline: false }).replace('/lab-' + m[1] + '.js', '/lab-' + m[1] + '.js');
        if (/^\/lab-(synthetic|native)\.js$/.test(u.pathname)) return ['text/javascript', fs.readFileSync(path.join(__dirname, 'dist', u.pathname.slice(1)))];
        if (u.pathname === '/slds.css') return ['text/css', L.SLDS()];
        if (u.pathname === '/aura/login') return AURA_LOGIN;
        if (u.pathname === '/home') return '<!doctype html><html><head><meta charset="utf-8"><title>Your account</title></head><body><h1>Hi Owner</h1><p>Two orders.</p><a href="/signout">Log out</a></body></html>';
        return null;
    });
    A = 'http://127.0.0.1:' + server.address().port;
});
after(() => { if (chrome) chrome.stop(); if (server) server.close(); });

const state = () => L.inPage(chrome.connectUrl, () => window.__lab || { counts: {}, values: {} });
async function read(extra = {}) {
    const r = await L.driver({ connectUrl: chrome.connectUrl, operation: 'snapshot', ...extra });
    assert.equal(r.last.ok, true, 'the read: ' + JSON.stringify(r.last).slice(0, 300));
    const s = r.last.snapshot;
    return { s, labels: s.controls.map(c => c.label), by: (label, pick = () => true) => s.controls.find(c => c.label === label && pick(c)) };
}
async function act(steps, what) {
    const { s, by } = await read();
    const made = steps.map(st => { const c = typeof st.on === 'function' ? st.on(s) : by(st.on); assert.ok(c, what + ': no control ' + JSON.stringify(typeof st.on === 'string' ? st.on : 'matching') + ' in ' + JSON.stringify(s.controls.map(k => k.label))); const { on, ...rest } = st; return { ...rest, control: c }; });
    const a = await L.driver({ connectUrl: chrome.connectUrl, operation: 'act', expected: digest(s), steps: made });
    assert.equal(a.last.ok, true, what + ': ' + JSON.stringify({ ...a.last, snapshot: undefined }).slice(0, 400));
    return a.last;
}

for (const mode of MODES.length ? MODES : ['synthetic']) describe('Salesforce runtime, ' + mode + ' shadow', { skip }, () => {
    test('the sign-in page as it opens: both tabs by their names, the JOIN boxes, and the words of the page', async () => {
        await L.show(chrome.connectUrl, L.pageHtml(mode, 'signin'));
        const { s, labels, by } = await read();
        for (const want of ['Join us', 'Welcome back', 'Email address', 'Create a password', 'Join', 'Help']) assert.ok(labels.includes(want), want + ' in ' + JSON.stringify(labels));
        assert.equal(by('Join us').selected, true); assert.equal(by('Welcome back').selected, false);
        assert.match(s.text, /Login/); assert.match(s.text, /Create your account/, 'the page\'s words are read through its shadow roots');
        assert.deepEqual(s.form_gaps, [], 'no field is reported as out of reach');
        assert.ok(labels.every(l => !/^\*/.test(l)), 'the required mark is not part of a name: ' + JSON.stringify(labels));
    });
    test('the "Welcome back" tab is pressed once and the sign-in boxes are read: required, the password box closed to the driver, the button disabled', async () => {
        await L.show(chrome.connectUrl, L.pageHtml(mode, 'signin'));
        await act([{ kind: 'click', on: 'Welcome back' }], 'the tab');
        const { s, by } = await read();
        assert.equal(by('Welcome back').selected, true);
        const email = by('Email address'), pw = by('Password'), go = by('Log in');
        assert.ok(email && pw && go && by('Remember me'), JSON.stringify(s.controls.map(c => c.label)));
        assert.equal(email.name, 'email'); assert.equal(email.required, true); assert.equal(email.group, 'Sign in to your account');
        assert.equal(pw.type, 'password'); assert.equal(pw.value, '[manual entry only]');
        assert.equal(go.disabled, true, 'the button waits for both values');
        assert.match(s.text, /Sign in to your account/);
        await act([{ kind: 'fill', on: 'Email address', value: USER }], 'the address');
        await act([{ kind: 'click', on: 'Remember me' }], 'the tick box');
        const st = await state();
        assert.equal(st.counts.tabs, 1); assert.equal(st.values.remember, true, 'the component registered the tick');
        assert.equal((await read()).by('Log in').disabled, true, 'still disabled: the password is the vault\'s to type');
        assert.equal(st.counts.joinTyped, undefined, 'nothing was typed in the JOIN boxes');
    });
    test('a profile form of base components: every field is read with its name and kind', async () => {
        await L.show(chrome.connectUrl, L.pageHtml(mode, 'form'));
        const { s, labels, by } = await read();
        for (const want of ['First name', 'Mobile phone', 'Date of birth', 'Household size', 'State', 'Preferred store', 'Delivery notes', 'Details', 'Preferences', 'More about your orders', 'Save', 'Contact us', 'Start a chat'])
            assert.ok(labels.includes(want), want + ' in ' + JSON.stringify(labels));
        assert.equal(by('State').combobox, true); assert.equal(by('State').expanded, false);
        assert.deepEqual(by('Preferred store').options.map(o => o.label), ['North store', 'South store', 'Harbor store']);
        assert.equal(by('Details').selected, true);
        assert.match(by('Date of birth').help || '', /^Format: /, 'the date box says which format it takes');
        assert.deepEqual(s.form_gaps, [], 'no false "out of reach" field: ' + JSON.stringify(s.form_gaps));
        assert.ok(!s.controls.some(c => c.role === 'tabpanel'), 'a tab\'s panel is not a control');
        assert.match(s.text, /Your profile/); assert.match(s.text, /Need a hand\?/);
    });
    test('the form is filled as a person would: typing, a date, a number, the list box, the plain list, tabs, radio, tick boxes, a switch, a folded section, and Save once', async () => {
        await L.show(chrome.connectUrl, L.pageHtml(mode, 'form'));
        await act([{ kind: 'fill', on: 'First name', value: 'Jane' }], 'first name');
        await act([{ kind: 'fill', on: 'Mobile phone', value: '201-555-0100' }], 'phone');
        await act([{ kind: 'fill', on: 'Date of birth', value: 'Dec 31, 1990' }], 'date');
        await act([{ kind: 'fill', on: 'Household size', value: '4' }], 'number');
        await act([{ kind: 'fill', on: 'Delivery notes', value: 'Ring twice' }], 'notes');
        await act([{ kind: 'select', on: 'Preferred store', value: 'south' }], 'the plain list');
        await act([{ kind: 'click', on: 'State' }], 'open the list box');
        const open = await read();
        assert.equal(open.by('State').expanded, true);
        for (const want of ['Florida', 'New Jersey', 'New York', 'Texas']) assert.ok(open.labels.includes(want), 'option ' + want + ' in ' + JSON.stringify(open.labels));
        await act([{ kind: 'click', on: 'New Jersey' }], 'pick an option');
        await act([{ kind: 'click', on: 'Preferences' }], 'the second tab');
        const prefs = await read();
        for (const want of ['Email', 'Text message', 'Phone call', 'Weekly offers', 'New recipes', 'Store news', 'Paperless', 'Leave at the door']) assert.ok(prefs.labels.includes(want), want + ' in ' + JSON.stringify(prefs.labels));
        assert.equal(prefs.by('Email').checked, true); assert.equal(prefs.by('Email').group, 'Contact me by');
        assert.equal(prefs.by('Weekly offers').checked, true); assert.equal(prefs.by('New recipes').checked, false);
        await act([{ kind: 'click', on: 'Text message' }], 'radio');
        await act([{ kind: 'click', on: 'New recipes' }], 'tick box in a group');
        await act([{ kind: 'click', on: 'Paperless' }], 'the switch');
        await act([{ kind: 'click', on: 'Leave at the door' }], 'tick box');
        await act([{ kind: 'click', on: 'More about your orders' }], 'the folded section');
        await act([{ kind: 'fill', on: 'Gate code', value: '4471' }], 'a box inside the section');
        await act([{ kind: 'click', on: 'Start a chat' }], 'a button of a component without a shadow root');
        await act([{ kind: 'click', on: 'Save' }], 'Save');
        const st = await state();
        assert.deepEqual({ first: st.values.first, phone: st.values.phone, dob: st.values.dob, size: String(st.values.size), notes: st.values.notes, store: st.values.store, state: st.values.state,
            contact: st.values.contact, topics: [...(st.values.topics || [])].sort(), paperless: st.values.paperless, door: st.values.door, gate: st.values.gate },
            { first: 'Jane', phone: '201-555-0100', dob: '1990-12-31', size: '4', notes: 'Ring twice', store: 'south', state: 'NJ', contact: 'text', topics: ['offers', 'recipes'], paperless: true, door: true, gate: '4471' },
            'the components registered every value');
        assert.equal(st.counts.saves, 1); assert.equal(st.counts.chats, 1);
        assert.match((await read()).s.text, /Your profile was saved\./);
    });
    test('a screen flow: a refused Next shows its error, the steps go on, the dialog is read as a dialog, and the report is sent once', async () => {
        await L.show(chrome.connectUrl, L.pageHtml(mode, 'flow'));
        let r = await read();
        assert.equal(r.by('An item was missing').group, 'What went wrong?');
        await act([{ kind: 'click', on: 'Next' }], 'Next with nothing chosen');
        r = await read();
        assert.match(r.s.text, /Complete this field\./, 'the field\'s own error is in the page\'s words');
        await act([{ kind: 'click', on: 'An item was damaged' }], 'the choice');
        await act([{ kind: 'click', on: 'Next' }], 'Next');
        await L.sleep(900);
        r = await read();
        assert.ok(r.by('Tell us what happened'), JSON.stringify(r.labels)); assert.equal(r.by('Tell us what happened').required, true);
        await act([{ kind: 'fill', on: 'Tell us what happened', value: 'The jar arrived cracked.' }], 'the story');
        await act([{ kind: 'click', on: 'Next' }], 'Next');
        await L.sleep(900);
        r = await read();
        assert.match(r.s.text, /Review: damaged\. The jar arrived cracked\./);
        await act([{ kind: 'click', on: 'Finish' }], 'Finish');
        r = await read();
        assert.ok(r.s.dialog_open, 'a dialog is in front');
        assert.deepEqual(r.labels.filter(l => ['Cancel', 'Send report', 'Finish', 'Previous'].includes(l)).sort(), ['Cancel', 'Send report'], 'only the dialog\'s buttons can be pressed');
        assert.equal(r.by('Send report').described, 'Send this report?', 'what the page attaches to the button, found in its own tree');
        assert.match(r.s.text, /You cannot change it afterwards\./);
        await act([{ kind: 'click', on: 'Send report' }], 'Send report');
        r = await read();
        assert.match(r.s.text, /We received your report\. Reference LAB-0001\./);
        const st = await state();
        assert.deepEqual([st.counts.refused, st.counts.next, st.counts.asked, st.counts.finished, st.counts.cancelled], [1, 2, 1, 1, undefined]);
    });
    test('a picture of the page, and the words now on screen', async () => {
        await L.show(chrome.connectUrl, L.pageHtml(mode, 'form'));
        const shot = await L.driver({ connectUrl: chrome.connectUrl, operation: 'screenshot' });
        assert.equal(shot.last.ok, true, JSON.stringify({ ...shot.last, image_b64: undefined }).slice(0, 300));
        const { s } = await read({ scroll: 'down' });
        assert.match(String(s.visible_text || s.text), /Your profile|Need a hand\?|Save/, 'the words on screen are read through the shadow roots');
    });
    test('the vault\'s sign-in map sees the page: the tabs by name on the first view, the sign-in boxes once open', async () => {
        await L.show(chrome.connectUrl, L.pageHtml(mode, 'signin'));
        const first = await L.inPage(chrome.connectUrl, SM.OUTLINE, { mask: '' });
        const names = first.controls.map(c => c.label);
        for (const want of ['Join us', 'Welcome back', 'Email address', 'Create a password', 'Join']) assert.ok(names.includes(want), want + ' in ' + JSON.stringify(names));
        const tab = await L.inPage(chrome.connectUrl, SM.RESOLVE, { loc: { tag: 'button', role: 'tab', label: 'Welcome back' }, token: 't' });
        assert.equal(tab.found, 1, JSON.stringify(tab));
    });
    test('the vault signs in: it opens "Welcome back" itself, types only into the sign-in boxes, and presses Log in once', async () => {
        await L.inPage(chrome.connectUrl, () => { try { sessionStorage.clear(); } catch (e) { } });
        const b = await require(L.PW).chromium.connectOverCDP(chrome.connectUrl);
        try { const pg = b.contexts()[0].pages()[0]; await pg.goto(A + '/home'); await pg.evaluate(() => sessionStorage.clear()); } finally { await b.close(); }
        const prep = await L.vault({ connectUrl: chrome.connectUrl, op: 'prepare', login_url: A + '/' + mode + '/login', origins: [A] }, A);
        assert.ok(prep.ok, 'prepare: ' + JSON.stringify(prep).slice(0, 400));
        const out = await L.vault({ connectUrl: chrome.connectUrl, op: 'fill', origins: [A], secret: { username: USER, password: PASS }, prefs: {} }, A);
        assert.equal(out.status, 'signed_in', JSON.stringify(out).slice(0, 400));
        const s = await L.inPage(chrome.connectUrl, () => ({ url: location.pathname, ss: { ...sessionStorage } }));
        assert.equal(s.url, '/home');
        assert.deepEqual(s.ss, { 'lab.tabs': '1', 'lab.signs': '1' }, 'one tab press, one Log in; nothing typed in the JOIN boxes, no failed attempt');
        assert.ok(!JSON.stringify(out).includes(PASS), 'the password is not in the vault driver\'s answer');
    });
});

// ---- Pages drawn by Salesforce's two older engines. Neither engine is published, so these two pages are written by hand from
// the markup those engines produce (a Visualforce form with its colon ids, hidden view state, required blocks and error
// blocks; the Aura login form of an Experience Cloud site). They show the reader and the vault handle that markup; they are
// not the engines themselves.
const VISUALFORCE = `<!doctype html><html><head><meta charset="utf-8"><title>New Request</title></head><body>
<form id="j_id0:theForm" name="j_id0:theForm" method="post" action="/apex/RequestForm">
<input type="hidden" name="com.salesforce.visualforce.ViewState" id="com.salesforce.visualforce.ViewState" value="i:AAAAWXsidCI6IjAwRDAwMDAwMDAwMDAwMCJ9">
<div class="pbHeader"><h2 class="mainTitle">New Request</h2></div>
<div class="message errorM3" role="alert" id="j_id0:theForm:msgs" hidden><h4>Error:</h4> Review the errors on this page.</div>
<table class="detailList"><tbody>
<tr><th class="labelCol"><label for="j_id0:theForm:pb:name"><span class="assistiveText">*</span>Request Name</label></th>
<td class="dataCol"><div class="requiredInput"><div class="requiredBlock"></div><input id="j_id0:theForm:pb:name" name="j_id0:theForm:pb:name" type="text" maxlength="80"><div class="errorMsg" id="j_id0:theForm:pb:name:err" hidden><strong>Error:</strong> You must enter a value</div></div></td></tr>
<tr><th class="labelCol"><label for="j_id0:theForm:pb:prio">Priority</label></th><td class="dataCol"><select id="j_id0:theForm:pb:prio" name="j_id0:theForm:pb:prio"><option value="">--None--</option><option value="High">High</option><option value="Low">Low</option></select></td></tr>
<tr><th class="labelCol"><label for="j_id0:theForm:pb:due">Due Date</label></th><td class="dataCol"><span class="dateInput dateOnlyInput"><input id="j_id0:theForm:pb:due" name="j_id0:theForm:pb:due" type="text" size="12"><span class="dateFormat">[&nbsp;<a href="javascript:void(0)">12/3/2026</a>&nbsp;]</span></span></td></tr>
</tbody></table>
<div class="pbBottomButtons"><input type="submit" class="btn" name="j_id0:theForm:pb:save" value="Save"> <input type="button" class="btn" name="j_id0:theForm:pb:cancel" value="Cancel"></div>
</form>
<script>
window.__lab={counts:{},values:{}};
const f=document.getElementById('j_id0:theForm');
f.addEventListener('submit',e=>{e.preventDefault();const name=document.getElementById('j_id0:theForm:pb:name');const bad=!name.value.trim();
  document.getElementById('j_id0:theForm:msgs').hidden=!bad;document.getElementById('j_id0:theForm:pb:name:err').hidden=!bad;name.setAttribute('aria-invalid',bad?'true':'false');
  if(bad){name.setAttribute('aria-describedby','j_id0:theForm:pb:name:err');window.__lab.counts.refused=(window.__lab.counts.refused||0)+1;return;}
  window.__lab.counts.saves=(window.__lab.counts.saves||0)+1;window.__lab.values={name:name.value,prio:document.getElementById('j_id0:theForm:pb:prio').value,due:document.getElementById('j_id0:theForm:pb:due').value};});
</script></body></html>`;
const AURA_LOGIN = `<!doctype html><html><head><meta charset="utf-8"><title>Login</title></head><body class="siteforceBody">
<div data-aura-rendered-by="3:0" class="salesforceIdentityLoginForm2 forceCommunityLoginForm">
<div id="error" class="error uiOutputRichText" role="alert" hidden></div>
<div class="sfdc_username_container sfdc"><div class="inputContainer uiInput uiInputText" data-aura-rendered-by="12:0"><label class="uiLabel-hidden form-element__label uiLabel" for="12:0;a"><span>Username</span></label><input class="input sfdc_usernameinput sfdc" type="text" id="12:0;a" placeholder="Username" aria-describedby=""></div></div>
<div class="sfdc_password_container sfdc"><div class="inputContainer uiInput uiInputSecret" data-aura-rendered-by="22:0"><label class="uiLabel-hidden form-element__label uiLabel" for="22:0;a"><span>Password</span></label><input class="input sfdc_passwordinput sfdc" type="password" id="22:0;a" placeholder="Password" aria-describedby=""></div></div>
<div class="sfdc"><button class="slds-button slds-button--brand loginButton uiButton--none uiButton" type="button" data-aura-rendered-by="30:0"><span class="label bBody" dir="ltr">Log in</span></button></div>
<div class="sfdc_forgot"><a href="/s/login/ForgotPassword">Forgot your password?</a> <a href="/s/login/SelfRegister">Not a member?</a></div>
</div>
<script>
window.$A={getRoot(){return {};}};window.Aura={};
const note=n=>{try{sessionStorage.setItem('lab.'+n,String(Number(sessionStorage.getItem('lab.'+n)||0)+1));}catch(e){}};
document.querySelector('.loginButton').addEventListener('click',()=>{note('signs');
  if(document.getElementById('12:0;a').value==='owner@example.com'&&document.getElementById('22:0;a').value==='Right-Pass-123')location.href='/home';
  else{note('bad');const e=document.getElementById('error');e.hidden=false;e.textContent='Your login attempt has failed. Make sure the username and password are correct.';}});
for(const a of document.querySelectorAll('.sfdc_forgot a'))a.addEventListener('click',e=>{e.preventDefault();note('left');});
</script></body></html>`;
describe('Salesforce pages of the older engines (written by hand from their markup)', { skip: !!skip }, () => {
    test('a Visualforce form: colon ids, names without the required mark, the plain list, and the page is named', async () => {
        await L.show(chrome.connectUrl, VISUALFORCE);
        const { s, by } = await read();
        assert.ok(by('Request Name') && by('Priority') && by('Due Date') && by('Save') && by('Cancel'), JSON.stringify(s.controls.map(c => c.label)));
        assert.deepEqual(by('Priority').options.map(o => o.label), ['--None--', 'High', 'Low']);
        assert.equal(s.platform && s.platform.id, 'salesforce.visualforce');
        assert.deepEqual(s.form_gaps, []);
    });
    test('a refused Save shows its error at the field; the form is then filled and saved once', async () => {
        await L.show(chrome.connectUrl, VISUALFORCE);
        await act([{ kind: 'click', on: 'Save' }], 'Save with nothing entered');
        let r = await read();
        assert.match(r.by('Request Name').error || '', /You must enter a value/);
        assert.match(r.s.text, /Review the errors on this page\./);
        await act([{ kind: 'fill', on: 'Request Name', value: 'Replace badge' }], 'the name');
        await act([{ kind: 'select', on: 'Priority', value: 'High' }], 'the list');
        await act([{ kind: 'fill', on: 'Due Date', value: '12/10/2026' }], 'the date');
        await act([{ kind: 'click', on: 'Save' }], 'Save');
        const st = await state();
        assert.deepEqual([st.counts.refused, st.counts.saves], [1, 1]);
        assert.deepEqual(st.values, { name: 'Replace badge', prio: 'High', due: '12/10/2026' });
    });
    test('an Aura login form: the page is named, and the vault signs in with one press and leaves the other links alone', async () => {
        const b = await require(L.PW).chromium.connectOverCDP(chrome.connectUrl);
        try { const pg = b.contexts()[0].pages()[0]; await pg.goto(A + '/home'); await pg.evaluate(() => sessionStorage.clear()); await pg.goto(A + '/aura/login'); } finally { await b.close(); }
        const page = await L.driver({ connectUrl: chrome.connectUrl, operation: 'snapshot', practice: true, url: A + '/aura/login', origin: A });
        if (page.last.ok) assert.equal(page.last.snapshot.platform && page.last.snapshot.platform.id, 'salesforce.aura');
        const prep = await L.vault({ connectUrl: chrome.connectUrl, op: 'prepare', login_url: A + '/aura/login', origins: [A] }, A);
        assert.ok(prep.ok, 'prepare: ' + JSON.stringify(prep).slice(0, 400));
        const out = await L.vault({ connectUrl: chrome.connectUrl, op: 'fill', origins: [A], secret: { username: USER, password: PASS }, prefs: {} }, A);
        assert.equal(out.status, 'signed_in', JSON.stringify(out).slice(0, 400));
        const s = await L.inPage(chrome.connectUrl, () => ({ url: location.pathname, ss: { ...sessionStorage } }));
        assert.equal(s.url, '/home'); assert.deepEqual(s.ss, { 'lab.signs': '1' });
    });
});
