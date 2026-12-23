'use strict';
// 1.9.2: the vault on Spanish sign-in pages, in real Chrome.
//  1. Shapes that only Spanish sites have: a RUT or a cédula as the user ID, "Aceptar" on the form's own button, "Clave dinámica", "Salir"
//     on a screen that still asks, wordings the table does not know.
//  2. PROCURATOR_TEST_TWINS=1: every page of the other vault tests in Spanish, two ways (spanish_twins.cjs), with the English results.
//     About ten minutes each way, so it runs when asked.
// Needs Chrome: PROCURATOR_TEST_CHROME=/usr/bin/google-chrome PROCURATOR_PLAYWRIGHT_PATH=… node --test integrations/browser-worker/vault_spanish.test.cjs
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {spawn, spawnSync} = require('node:child_process');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const {chromium} = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core');

const USER = '12.345.678-5', PASS = 'Right-Pass-123';
let A, chrome, cdpPort, dir, server;
const page = (title, body, script = '') => `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>${title}</title></head><body>${body}<script>${script}</script></body></html>`;
const OK = `document.getElementById('u').value===${JSON.stringify(USER)}&&document.getElementById('p').value===${JSON.stringify(PASS)}`;
const GO = (to, wrong) => `document.getElementById('f').onsubmit=e=>{e.preventDefault();sessionStorage.how=(e.submitter&&e.submitter.textContent)||'';if(${OK})location.href=${JSON.stringify(to)};else document.getElementById('err').textContent=${JSON.stringify(wrong || 'Usuario o clave incorrectos')};};
  for(const id of ['reg','terms','goo'])if(document.getElementById(id))document.getElementById(id).onclick=()=>{sessionStorage.wrong=id;};`;
const FORM = (label, button, more = '') => `<form id="f"><label>${label}<input type="text" id="u"></label><label>Clave<input type="password" id="p"></label><div role="alert" id="err"></div><button type="submit">${button}</button></form>${more}`;
const PAGES = {
  '/home': page('Mi banco', '<header><input type="search" aria-label="Buscar"><input id="txtBuscar" placeholder="¿Qué busca?"><a href="#">Cerrar sesión</a></header><h1>Hola, Owner</h1><button>Continuar</button>'),
  '/home-buscar': page('Mi cuenta', '<header><input id="txtBuscar" placeholder="Buscar en el sitio"></header><h1>Movimientos</h1><p>Dos movimientos.</p><button>Continuar</button>'),
  '/rut': page('Ingreso', FORM('RUT', 'Ingresar'), GO('/home')),
  '/cedula': page('Ingreso', `<h1>Ingrese a su cuenta</h1>${FORM('Número de cédula', 'Ingresar')}`, GO('/home')),
  '/empresa': page('Ingreso', `<form id="f"><label>RUT de la empresa<input type="text" id="e"></label><label>Usuario<input type="text" id="u"></label><label>Clave<input type="password" id="p"></label><div role="alert" id="err"></div><button type="submit">Ingresar</button></form>`, GO('/home')),
  '/aceptar': page('Acceso', FORM('Usuario', 'Aceptar', '<button id="reg">Registrarse</button><button id="goo">Continuar con Google</button>'), GO('/home')),
  '/terminos': page('Términos', `<h1>Nuevos términos y condiciones</h1><p>Lea los términos.</p><button id="terms">Aceptar</button>`, `document.getElementById('terms').onclick=()=>{sessionStorage.wrong='terms';location.href='/rut';};`),
  '/dinamica': page('Ingreso', FORM('Usuario', 'Ingresar'), GO('/clave-dinamica')),
  '/clave-dinamica': page('Clave dinámica', `<h1>Ingrese su clave dinámica</h1><form><label>Clave dinámica<input type="tel" id="c" maxlength="6"></label><button type="submit">Validar</button></form><a href="/salio">Salir</a>`),
  '/pregunta': page('Ingreso', FORM('Usuario', 'Ingresar'), GO('/donde')),
  '/donde': page('Verificación', `<header><a href="/salio">Salir</a></header><h1>¿Cómo desea recibir su clave temporal?</h1><button id="s">Mensaje de texto al ***4417</button><button id="m">Correo ow***@example.com</button>`,
    `for(const id of ['s','m'])document.getElementById(id).onclick=()=>{sessionStorage.sent=(sessionStorage.sent||'')+id;location.href='/clave-dinamica';};`),
  '/bloqueada': page('Ingreso', FORM('Usuario', 'Ingresar'), GO('/home').replace('if(', 'if(false&&').replace('Usuario o clave incorrectos', 'Su cuenta ha sido bloqueada por seguridad.')),
  '/portada': page('Tienda', `<header><a href="/registro" id="reg">Crear cuenta</a> <a href="/pago">Pagar mi factura</a> <a href="/rut">Iniciar sesión</a></header><h1>Ofertas</h1>`),
  '/cookies': page('Tienda', `<div role="dialog" aria-modal="true" style="position:fixed;inset:40px;background:#fff;z-index:9"><p>Utilizamos cookies propias y de terceros para mejorar nuestros servicios.</p><button id="ac">Aceptar todas</button> <button id="rc">Rechazar todas</button></div>${FORM('Usuario', 'Entrar')}`,
    GO('/home') + `for(const [id,v] of [['ac','accept'],['rc','reject']])document.getElementById(id).onclick=()=>{sessionStorage.cookie=v;document.querySelector('[role=dialog]').remove();};`),
  '/solo-registro': page('Registro', `<form><label>Correo<input type="email"></label><label>Cree una contraseña<input type="password" autocomplete="new-password"></label><button>Crear cuenta</button></form>`),
  '/desconocida': page('Ingreso', FORM('Usuario', 'Ingresar'), GO('/rara')),
  '/rara': page('Paso adicional', `<h1>Pulse la imagen que eligió al abrir su cuenta</h1><input type="text" aria-label="Frase"><button>Continuar</button>`),
};
function driver(input) {
  return new Promise((res, rej) => {
    const p = spawn(process.execPath, [path.join(__dirname, 'vault_driver.cjs')], {env: {...process.env, PROCURATOR_VAULT_TEST_ORIGINS: A}});
    let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', () => {}); p.on('error', rej);
    p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { rej(new Error('driver said: ' + out)); } });
    p.stdin.end(JSON.stringify({connectUrl: 'http://127.0.0.1:' + cdpPort, ...input}));
  });
}
async function signin(url, password = PASS) {
  const prep = await driver({op: 'prepare', login_url: A + url, origins: [A]});
  if (!prep.ok) return prep;
  return driver({op: 'fill', origins: [A], secret: {username: USER, password}, prefs: {}});
}
async function stored() { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { const pg = b.contexts()[0].pages().find(p => p.url().startsWith(A)); return pg ? await pg.evaluate(() => ({path: location.pathname, ...sessionStorage})) : {}; } finally { await b.close(); } }
async function clear() { const b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort); try { const pg = b.contexts()[0].pages()[0]; await pg.goto(A + '/home'); await pg.evaluate(() => sessionStorage.clear()); } finally { await b.close(); } }

before(async () => {
  server = await new Promise(res => { const s = http.createServer((q, r) => { const h = PAGES[new URL(q.url, 'http://x').pathname]; r.writeHead(h ? 200 : 404, {'content-type': 'text/html; charset=utf-8'}); r.end(h || 'no'); }).listen(0, '127.0.0.1', () => res(s)); });
  A = 'http://127.0.0.1:' + server.address().port;
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-es-'));
  cdpPort = await new Promise(res => { const s = http.createServer().listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); }); });
  chrome = spawn(process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome', ['--headless=new', '--no-sandbox', '--user-data-dir=' + dir, '--remote-debugging-port=' + cdpPort, '--no-first-run', 'about:blank'], {stdio: 'ignore'});
  for (let i = 0; i < 60; i++) { try { await new Promise((ok, no) => http.get({host: '127.0.0.1', port: cdpPort, path: '/json/version'}, r => { r.resume(); ok(); }).on('error', no)); break; } catch { await new Promise(r => setTimeout(r, 250)); } }
});
after(async () => { if (chrome) chrome.kill('SIGKILL'); if (server) server.close(); await new Promise(r => setTimeout(r, 300)); if (dir) fs.rmSync(dir, {recursive: true, force: true, maxRetries: 5}); });

test('a RUT or a cédula is the user ID; a box named for the user comes before one for a document', async () => {
  for (const p of ['/rut', '/cedula', '/empresa']) { await clear(); const out = await signin(p); assert.equal(out.status, 'signed_in', p + ' ' + JSON.stringify(out)); }
});
test('"Aceptar" is pressed as the sign-in form\'s own button and nowhere else; "Registrarse" and Google are not', async () => {
  await clear(); const out = await signin('/aceptar'); assert.equal(out.status, 'signed_in', JSON.stringify(out));
  const s = await stored(); assert.equal(s.how, 'Aceptar'); assert.equal(s.wrong, undefined);
  await clear(); const t = await signin('/terminos'); assert.equal(t.ok, false, JSON.stringify(t)); assert.equal((await stored()).wrong, undefined, 'terms were not accepted');
});
test('a wrong "clave" is a wrong password, and a locked account is named', async () => {
  await clear(); assert.equal((await signin('/rut', 'wrong')).reason, 'site_rejected_user_id_or_password');
  await clear(); assert.equal((await signin('/bloqueada')).reason, 'site_says_account_locked');
});
test('"Clave dinámica" is a code, asked of the owner, on a page whose "Salir" is not a sign-out', async () => {
  await clear(); const out = await signin('/dinamica'); assert.equal(out.status, 'needs_code', JSON.stringify(out));
});
test('where to send a "clave temporal": the owner is shown the site\'s own words, nothing is sent before he chooses, his choice is pressed once', async () => {
  await clear(); const out = await signin('/pregunta'); assert.equal(out.status, 'needs_choice', JSON.stringify(out));
  assert.deepEqual(out.choices.map(c => [c.kind, c.label]), [['text', 'Mensaje de texto al ***4417'], ['email', 'Correo ow***@example.com']]); assert.match(out.question, /¿Cómo desea recibir su clave temporal\?/);
  assert.equal((await stored()).sent, undefined);
  const ch = await driver({op: 'choose', origins: [A], prefs: {}, choice: {kind: 'email', label: 'Correo ow***@example.com'}}); assert.equal(ch.status, 'needs_code', JSON.stringify(ch)); assert.equal((await stored()).sent, 'm');
});
test('from a home page: "Iniciar sesión" is pressed, not "Crear cuenta" or "Pagar mi factura"', async () => {
  await clear(); const out = await signin('/portada'); assert.equal(out.status, 'signed_in', JSON.stringify(out)); assert.equal((await stored()).wrong, undefined);
});
test('a cookie notice over the form gets "Rechazar todas", never "Aceptar todas"', async () => {
  await clear(); const out = await signin('/cookies'); assert.equal(out.status, 'signed_in', JSON.stringify(out)); assert.equal((await stored()).cookie, 'reject');
});
test('a page that only creates accounts is refused, nothing typed', async () => {
  await clear(); const out = await signin('/solo-registro'); assert.equal(out.ok, false, JSON.stringify(out)); assert.equal(out.reason, 'new_password_form');
});
test('a screen after the password that nobody foresaw is not called signed in', async () => {
  await clear(); const out = await signin('/desconocida'); assert.notEqual(out.status, 'signed_in', JSON.stringify(out));
});
test('an account page with a search box in Spanish is an account page', async () => {
  const SM = require('./signin_map.cjs'), b = await chromium.connectOverCDP('http://127.0.0.1:' + cdpPort);
  try { const pg = b.contexts()[0].pages()[0]; await pg.goto(A + '/home-buscar'); const st = await pg.evaluate(SM.AFTER_STATE); assert.equal(st.inputs, 0, JSON.stringify(st)); } finally { await b.close(); }
});

const TWINS = require('./spanish_twins.cjs');
for (const way of ['a', 'b']) test('every sign-in test page in Spanish gives the English result (' + (way === 'a' ? 'as in Spain' : 'as in Latin America') + ')', {skip: process.env.PROCURATOR_TEST_TWINS ? false : 'set PROCURATOR_TEST_TWINS=1'}, () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-twins-'));
  try { const files = TWINS.build(out, way), env = {...process.env}; delete env.NODE_TEST_CONTEXT;
    const r = spawnSync(process.execPath, ['--test', '--test-concurrency=2', ...files], {env, encoding: 'utf8', maxBuffer: 1 << 28});
    assert.equal(r.status, 0, (r.stdout.match(/^not ok .*$/gm) || [r.stderr.slice(-800)]).join('\n')); } finally { fs.rmSync(out, {recursive: true, force: true}); }
});
