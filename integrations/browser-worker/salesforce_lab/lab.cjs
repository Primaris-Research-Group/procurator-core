// Shared by the battery: a real Chrome, the lab pages, the driver and the vault run as the machine's worker runs them.
const fs = require('node:fs'), os = require('node:os'), path = require('node:path'), net = require('node:net'), http = require('node:http');
const { spawn } = require('node:child_process');
const PW = process.env.PROCURATOR_PLAYWRIGHT_PATH || 'playwright-core';
const CHROME = process.env.PROCURATOR_TEST_CHROME || '/usr/bin/google-chrome';
const RUNNER = path.join(__dirname, '..', '..', 'web-plugin', 'runner.cjs');
const VAULT = path.join(__dirname, '..', 'vault_driver.cjs');
const built = mode => fs.existsSync(path.join(__dirname, 'dist', 'lab-' + mode + '.js'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const SLDS = () => { try { return fs.readFileSync(path.join(__dirname, 'node_modules', '@salesforce-ux', 'design-system', 'assets', 'styles', 'salesforce-lightning-design-system.min.css'), 'utf8').replace(/<\/style/gi, '<\\/style'); } catch { return ''; } };
// One lab page as a document: the design system's stylesheet, the page's settings, then the runtime and the components.
function pageHtml(mode, page, { open = false, title = 'Lab', inline = true } = {}) {
    const js = inline ? '<script>' + fs.readFileSync(path.join(__dirname, 'dist', 'lab-' + mode + '.js'), 'utf8').replace(/<\/script/gi, '<\\/script') + '</script>' : '<script src="/lab-' + mode + '.js"></script>';
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>' + title + '</title>' + (inline ? '<style>' + SLDS() + '</style>' : '<link rel="stylesheet" href="/slds.css">') + '</head><body><div id="main"></div>'
        + '<script>window.__LAB_PAGE=' + JSON.stringify(page) + ';window.__LAB_OPEN=' + (open ? 'true' : 'false') + ';</script>' + js + '</body></html>';
}
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)); }); });
async function startChrome() {
    const port = await freePort(), dir = fs.mkdtempSync(path.join(os.tmpdir(), 'salesforce-lab-'));
    const chrome = spawn(CHROME, ['--headless=new', '--no-sandbox', '--user-data-dir=' + dir, '--remote-debugging-port=' + port, '--remote-debugging-address=127.0.0.1', '--no-first-run', '--window-size=1280,1000', 'about:blank'], { stdio: 'ignore', detached: true });
    const connectUrl = 'http://127.0.0.1:' + port;
    for (let i = 0; i < 80; i++) { try { const r = await fetch(connectUrl + '/json/version'); if (r.ok) break; } catch { } await sleep(250); }
    return { connectUrl, port, stop() { try { process.kill(-chrome.pid, 'SIGKILL'); } catch { } try { fs.rmSync(dir, { recursive: true, force: true }); } catch { } } };
}
async function inPage(connectUrl, fn, arg) { const { chromium } = require(PW); const b = await chromium.connectOverCDP(connectUrl); try { const pages = b.contexts()[0].pages(); return await pages[pages.length - 1].evaluate(fn, arg); } finally { await b.close(); } }
async function show(connectUrl, html) {
    const { chromium } = require(PW); const b = await chromium.connectOverCDP(connectUrl);
    try { const ctx = b.contexts()[0]; for (const p of ctx.pages().slice(1)) await p.close().catch(() => { }); const pg = ctx.pages()[0]; await pg.goto('about:blank'); await pg.setContent(html, { waitUntil: 'domcontentloaded' }); } finally { await b.close(); }
    await sleep(700);
}
// The driver, one process per job, as the worker starts it.
function driver(input) {
    return new Promise(resolve => {
        const p = spawn(process.execPath, [RUNNER], { env: process.env }); let out = '';
        p.stdout.on('data', c => out += c); p.stdin.end(JSON.stringify({ practice: true, url: 'about:blank', origin: 'null', proto: 37, ...input }));
        p.on('exit', code => { const lines = out.trim().split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return {}; } }); resolve({ code, out, last: lines.at(-1) || {} }); });
    });
}
// The vault's driver on a served page (it navigates itself); invented account only.
function vault(input, origin) {
    return new Promise((res, rej) => {
        const p = spawn(process.execPath, [VAULT], { env: { ...process.env, PROCURATOR_VAULT_TEST_ORIGINS: origin } }); let out = '';
        p.stdout.on('data', d => out += d); p.stderr.on('data', () => { }); p.on('error', rej);
        p.on('close', () => { try { res(JSON.parse(out.trim().split('\n').pop())); } catch (e) { res({ ok: false, said: out.slice(0, 300) }); } });
        p.stdin.end(JSON.stringify(input));
    });
}
function serve(routes) {
    return new Promise(res => { const s = http.createServer((q, r) => { const u = new URL(q.url, 'http://x'); const h = routes(u);
        if (!h) { r.writeHead(404); r.end('not found'); return; } const [type, body] = Array.isArray(h) ? h : ['text/html; charset=utf-8', h]; r.writeHead(200, { 'content-type': type }); r.end(body); }).listen(0, '127.0.0.1', () => res(s)); });
}
module.exports = { PW, RUNNER, VAULT, built, sleep, SLDS, pageHtml, startChrome, inPage, show, driver, vault, serve };
