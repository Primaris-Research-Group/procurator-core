'use strict';
// 1.9.2: the reader of Spanish sign-in pages (signin_words.cjs), held to the cases the server's reader is held to
// (web/signin_words_cases.json), and the rules that read through it. No Chrome here: vault_spanish.test.cjs drives the pages.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const W = require('./signin_words.cjs'), SM = require('./signin_map.cjs');
const CASES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'web', 'signin_words_cases.json'), 'utf8'));
const btn = label => ({found: 1, visible: true, enabled: true, tag: 'button', role: '', type: '', label});

test('every phrase is read as the rules\' own English', () => {
  for (const [es, en] of CASES.read) assert.equal(W.es(es), en, es);
  for (const [es, en] of CASES.box) assert.equal(W.es(es, true), en, es);
});
test('English, and any text with no phrase of the table, comes back as it was', () => {
  for (const t of CASES.same) assert.equal(W.es(t), t);
  // every label and sentence the English test pages show
  for (const f of require('./spanish_twins.cjs').FILES) for (const line of fs.readFileSync(path.join(__dirname, f + '.test.cjs'), 'utf8').split('\n')) if (!/[\u00c0-\u00ff]/.test(line)) assert.equal(W.es(line), line);
});
test('accents, capitals, and letters written in two parts are one', () => {
  assert.equal(W.es('Iniciar sesio\u0301n'), 'sign in'); assert.equal(W.es('INICIAR SESIÓN'), 'sign in'); assert.equal(W.es('Iniciar\u00a0sesión'), 'sign in');
});
test('a phrase is never found inside a longer word', () => {
  for (const t of ['Pagaré', 'Entrarán', 'claveles', 'Siguientemente', 'Compraventa', 'codigofuente']) assert.equal(W.es(t), t);
});
test('never looser than English: what the vault will not press in English it will not press in Spanish', () => {
  for (const [es, en] of CASES.refused) for (const page of ['before', 'after']) {
    assert.ok(SM.checkPress(btn(en), page), en + ' is refused ' + page);
    assert.ok(SM.checkPress(btn(es), page), es + ' (' + en + ') is refused ' + page);
  }
});
test('never looser, on over 300 pairs written by somebody else for the task rules (web/test_page_lang.py)', () => {
  const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'test_page_lang.py'), 'utf8');
  const pairs = [...src.matchAll(/^WIDER \+?= \[[^\n]*?'''([\s\S]*?)'''/gm)].flatMap(m => m[1].split(';')).map(x => x.trim().split('|')).concat([...src.matchAll(/\('([^']+)', '([^']+)'\)/g)].map(m => [m[1], m[2]]));
  assert.ok(pairs.length > 300 || !/WIDER \+=/.test(src) && pairs.length > 250, String(pairs.length));
  for (const [en, es] of pairs) for (const page of ['before', 'after']) if (SM.checkPress(btn(en), page)) assert.ok(SM.checkPress(btn(es), page), es + ' (' + en + ') is refused ' + page);
});
test('"Create account" and "Delete account" are refused; a button that also signs in is not', () => {
  for (const l of ['Create account', 'Create an account', 'Delete account', 'Delete my account', 'Remove account', 'Cancel my account', 'Join my account']) assert.equal(SM.checkPress(btn(l), 'before'), 'press_refused_label', l);
  for (const l of ['Sign in', 'Sign In / Register', 'Sign in or create account', 'Log in or join', 'My account', 'Account', 'Welcome back', 'Existing customer? Join', 'Iniciar sesión / Registrarse', 'Inicia sesión o crea una cuenta', 'Mi cuenta', 'Cuenta'])
    assert.equal(SM.checkPress(btn(l), 'before'), null, l);
});
test('after the password: the same short list, in both languages', () => {
  for (const [en, es] of [['Continue', 'Continuar'], ['Next', 'Siguiente'], ['Submit', 'Enviar'], ['Verify', 'Verificar'], ['Confirm', 'Confirmar'], ['Sign in', 'Iniciar sesión'], ['Not now', 'Ahora no'], ['Skip', 'Omitir'], ['Skip for now', 'Omitir por ahora'], ['Maybe later', 'Más tarde'],
    ['Remind me later', 'Recordármelo más tarde'], ['No thanks', 'No, gracias'], ['Use password', 'Usar contraseña'], ['Try another way', 'Probar otro método'], ['Send code', 'Enviar código'], ['Text me a code', 'Enviarme un código por SMS'], ['Call me', 'Llamarme'], ['Got it', 'Entendido'], ['Go to my account', 'Ir a mi cuenta']])
    for (const l of [en, es]) assert.equal(SM.checkPress(btn(l), 'after'), null, l);
  for (const l of ['Aceptar', 'Permitir', 'Autorizar', 'Denegar', 'Cerrar sesión', 'Salir', 'Guardar', 'Cambiar contraseña', 'Añadir un teléfono', 'Compartir', 'Finalizar', 'Solicitar tarjeta', 'Mantener la sesión iniciada']) assert.equal(SM.checkPress(btn(l), 'after'), 'press_not_on_allow_list', l);
  for (const l of ['Sí', 'Mantener la sesión iniciada', 'Recordarme', 'Confiar en este dispositivo']) assert.ok(SM.keepsSignedIn(l), l);
  for (const l of ['No', 'Aceptar', 'No confiar en este dispositivo', 'No recordar este dispositivo']) assert.ok(!SM.keepsSignedIn(l), l);
});
test('what is not proof of a signed-in page: "Salir" alone, and a session that ended', () => {
  for (const t of ['Salir', 'Sesión cerrada', 'Su sesión ha expirado', 'Cerrar']) assert.ok(!/^(sign ?out|log ?out|logout|signout)$/i.test(W.es(t)), t);
});
// Every word rule in the three driver files, read from their source: a list that cannot fall behind the code.
function rules() {
  const out = new Map();
  for (const f of ['vault_driver.cjs', 'signin_map.cjs', 'okta_flow.cjs']) for (const line of fs.readFileSync(path.join(__dirname, f), 'utf8').split('\n')) {
    if (/^\s*\/\//.test(line)) continue;
    for (const m of line.matchAll(/(?<=[=(&|!?:,{]\s*)\/((?![*\/])(?:\\.|\[(?:\\.|[^\]\\])*\]|[^\/\\\n])+)\/([a-z]*)(?=\.test|\.exec|;|,)/g)) if (/[a-z]{3}/i.test(m[1].replace(/\\./g, ''))) { try { out.set(m[0], new RegExp(m[1], m[2].replace('g', ''))); } catch { } }
  }
  return out;
}
test('every word rule of the driver answers a Spanish text as it answers its English twin', () => {
  const R = rules(); assert.ok(R.size > 80, R.size + ' rules read from the source'); const used = new Set();
  for (const [es, en] of CASES.twins) { const t = W.es(es);
    for (const [src, rx] of R) { const a = rx.test(en.toLowerCase()), b = rx.test(t.toLowerCase()); if (a) used.add(src);   // a rule that minds capitals is asked in small letters by the driver too
      assert.equal(b, a, es + ' -> ' + t + ' | ' + en + ' | ' + src.slice(0, 160)); } }
  assert.ok(used.size > 45, used.size + ' of ' + R.size + ' rules met by the pairs');
});
test('the path of a sign-in page', () => {
  for (const p of ['/iniciar-sesion', '/es/acceso', '/ingresar', '/inicio-de-sesion/paso-2', '/iniciarsesion', '/identificacion', '/autenticacion']) assert.ok(W.esPath(p), p);
  for (const p of ['/', '/mi-cuenta', '/accesorios', '/entradas', '/productos/entrarios', '/account', '/home']) assert.ok(!W.esPath(p), p);
});
test('the reader that travels into the page is this reader', () => {
  const page = new Function(W.SOURCE + 'return {es, esPath};')();
  for (const [es, en] of CASES.read) assert.equal(page.es(es), en);
  for (const [es, en] of CASES.box) assert.equal(page.es(es, true), en);
  assert.ok(page.esPath('/acceso')); assert.ok(W.SOURCE.length < 60000, 'small enough to send with each look at the page: ' + W.SOURCE.length);
});
test('the table: every phrase can be reached, and nothing in it is English', () => {
  const RAW = W.RAW, words = new Set(['continue', 'menu', 'sms', 'app', 'e-mail', 'email', 'login', 'puzzle', 'robot', 'bot', 'captcha', 'token', 'link', 'reset', 'error']);
  for (const [es, en] of RAW.phrases.concat(RAW.field_phrases)) { assert.ok(en && !/[\u00c0-\u00ff]/.test(es + en), es); assert.ok(!words.has(es), es); }
  assert.equal(new Set(RAW.phrases.map(x => x[0])).size, RAW.phrases.length, 'no phrase twice');
});
test('fast enough: a page of 5,000 letters in a few thousandths of a second', () => {
  const {es} = new Function(W.SOURCE + 'return {es};')(), t = 'Bienvenido a su banco. Revise los movimientos de la cuenta y las ofertas para clientes nuevos. '.repeat(60).slice(0, 5000);
  es(t); const a = process.hrtime.bigint(); for (let i = 0; i < 20; i++) es(t + i); const ms = Number(process.hrtime.bigint() - a) / 2e7;
  assert.ok(ms < 40, ms + ' ms');
});
