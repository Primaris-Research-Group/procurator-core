'use strict';
// PROCURATOR browsing benchmark, lab kit 3: the lab server as a service, for a machine on the internet.
//   node harness/serve.cjs /etc/procurator-lab/lab.json
// lab.json: {"port": 8600, "names": {"A": "host", ...}, "roots": ["/opt/procurator-lab/pages"], "control_key_file": "/etc/procurator-lab/control.key", "case_hours": 6}
// It listens on 127.0.0.1 only; a web server in front (Caddy) holds the certificates and passes the Host header through.
// Pages answer only a request that carries the token of a running case; cases are started only through the control address,
// with the key. This machine holds pages and site logic, never a task's wording or a check.
const fs = require('node:fs'), {createLab} = require('./server.cjs');
(async () => {
  const cfg = JSON.parse(fs.readFileSync(process.argv[2] || '/etc/procurator-lab/lab.json', 'utf8')), key = fs.readFileSync(cfg.control_key_file, 'utf8').trim();
  if (key.length < 32) throw new Error('the control key is too short');
  const pub = {}; for (const [k, h] of Object.entries(cfg.names || {})) { if (!/^[a-z0-9.-]{4,120}$/.test(h)) throw new Error('bad host name for ' + k); pub[k] = 'https://' + h; }
  const lab = await createLab({roots: cfg.roots, names: cfg.names, public: pub, exact: true, port: cfg.port || 8600, secure: true, control: {key, max: cfg.max_cases || 50}});
  setInterval(() => lab.sweep((cfg.case_hours || 6) * 36e5), 60000).unref();
  console.log('lab kit 3 listening on 127.0.0.1:' + lab.port + ' for ' + Object.values(cfg.names || {}).join(', '));
  for (const s of ['SIGTERM', 'SIGINT']) process.on(s, () => lab.close().then(() => process.exit(0)));
})().catch(e => { console.error('lab server did not start: ' + (e && e.message)); process.exit(1); });
