'use strict';
// A stand-in Okta server for tests: serves Okta's real sign-in widget (from npm) on a local page and answers its requests
// with a scripted list of Okta's own sample answers (hrefs rewritten to this server). Records every request (path, body).
//   const s = await standin({engine:'idx'|'authn'|'gen3', script:[...names], widgetDir, mocksDir})
//   s.origin, s.requests, s.close()
// script entries: a file name, or {file, when: pathRegex} to answer only on a matching path (others get the next entry).
const http = require('http'), fs = require('fs'), path = require('path');

function standin(opt) {
  const engine = opt.engine || 'idx';
  const mocksDir = opt.mocksDir;
  const widgetDir = opt.widgetDir;
  const script = (opt.script || []).map(x => typeof x === 'string' ? {file: x} : x);
  const requests = [];
  let i = 0, origin = '', last = '';
  const load = name => {
    let text = fs.readFileSync(path.join(mocksDir, name + '.json'), 'utf8');
    text = text.replace(/https?:\/\/localhost:3000/g, origin).replace(/https?:\/\/([a-z0-9.-]*okta[a-z0-9.-]*\.com|foo\.com|rain\.okta1\.com)(?=[/"?])/gi, origin);
    return text;
  };
  const page = () => {
    const js = engine === 'authn' ? 'okta-sign-in.classic.min.js' : engine === 'gen3' ? 'okta-sign-in.next.js' : 'okta-sign-in.min.js';
    const cfg = engine === 'authn'
      ? Object.assign({baseUrl: origin, useClassicEngine: true, features: {rememberMe: true}}, opt.stateToken ? {stateToken: 'stand-in-state'} : {})
      : {baseUrl: origin, stateToken: 'stand-in-state', useClassicEngine: false, features: {rememberMe: true}};
    return '<!doctype html><html><head><meta charset="utf-8"><title>Stand-in - Sign In</title>' +
      '<link rel="stylesheet" href="/w/css/okta-sign-in.min.css"></head><body><div id="okta-login-container"></div>' +
      '<script src="/w/js/' + js + '"></script><script>' +
      'var signIn=new OktaSignIn(' + JSON.stringify(cfg) + ');' +
      'signIn.renderEl({el:"#okta-login-container"},function(){},function(e){console.log("widget error",e&&e.message)});' +
      '</script></body></html>';
  };
  const server = http.createServer((req, res) => {
    let body = '';
    req.on('data', d => { body += d; });
    req.on('end', () => {
      const u = new URL(req.url, origin);
      if (u.pathname === '/' || u.pathname === '/login') { res.writeHead(200, {'content-type': 'text/html'}); return res.end(page()); }
      if (u.pathname === '/done' || u.pathname.startsWith('/app/')) { res.writeHead(200, {'content-type': 'text/html'}); return res.end('<!doctype html><title>Signed in</title><h1>Home</h1>'); }
      if (u.pathname.startsWith('/w/')) {
        const f = path.join(widgetDir, u.pathname.slice(3));
        if (!f.startsWith(widgetDir) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
        res.writeHead(200, {'content-type': f.endsWith('.css') ? 'text/css' : 'application/javascript'}); return res.end(fs.readFileSync(f));
      }
      if (req.method === 'OPTIONS') { res.writeHead(204); return res.end(); }
      if (/^\/(idp\/idx|api\/v1\/authn)/.test(u.pathname) || u.pathname.startsWith('/oauth2/')) {
        let parsed = null; try { parsed = JSON.parse(body || 'null'); } catch { parsed = body; }
        requests.push({method: req.method, path: u.pathname, body: parsed});
        // Okta's page keeps asking while it waits (a push, a device probe): answer with the current state, script unchanged.
        if (/\/poll$/.test(u.pathname) && last) { res.writeHead(200, {'content-type': 'application/ion+json; okta-version=1.0.0'}); return res.end(load(last)); }
        let entry = script[i];
        while (entry && entry.when && !new RegExp(entry.when).test(u.pathname)) entry = null;
        if (!entry) { res.writeHead(500, {'content-type': 'application/json'}); return res.end('{"errorSummary":"stand-in script ended at ' + u.pathname + '"}'); }
        i++; last = entry.file;
        const status = entry.status || (/^error-(\d{3})/.exec(entry.file) || [])[1] || (entry.file === 'error-authentication-failed' ? 401 : 200);
        res.writeHead(Number(status) || 200, {'content-type': engine === 'authn' ? 'application/json' : 'application/ion+json; okta-version=1.0.0'});
        return res.end(load(entry.file));
      }
      res.writeHead(404); res.end();
    });
  });
  return new Promise(resolve => server.listen(0, '127.0.0.1', () => {
    origin = 'http://127.0.0.1:' + server.address().port;
    resolve({origin, requests, get step() { return i; }, close: () => new Promise(r => server.close(r)), server});
  }));
}
module.exports = {standin};
