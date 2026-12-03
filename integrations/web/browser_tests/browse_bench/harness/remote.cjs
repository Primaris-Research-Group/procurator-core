'use strict';
// PROCURATOR browsing benchmark, lab kit 3: a lab that runs on another machine, used like the local one.
// PRIVATE side: this runs where the checks are (the Mac or the assistant's own server), never on the lab machine.
//   const lab = await connect({base: 'https://<host of address A>', key});     // key: the lab's control key, read from a file by the caller
//   const c = await lab.newCase({fixture, variant, path, seed});               // c.start is the address to open
//   await c.refresh();  grade(c, answer)                                       // records and what the kit saw, read back for grading
// The same seed gives the same site here and there, so a case's inputs and its site logic are worked out locally.
const {loadSite, scanWith, lib} = require('./server.cjs');
async function connect(o) {
  const call = async (method, p, body, headers) => {
    const r = await fetch(o.base.replace(/\/$/, '') + '/__control/' + p, {method, headers: {'x-lab-key': o.key, ...(body && !headers ? {'content-type': 'application/json'} : {}), ...(headers || {})}, body: body === undefined ? undefined : headers ? body : JSON.stringify(body)});
    if (r.status === 404 && p === 'health') throw new Error('the lab did not accept the key (or is not a lab)');
    const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error('lab: ' + (j.error || r.status)); return j;
  };
  const health = await call('GET', 'health');
  const lab = {remote: true, at: health.at, origins: Object.values(health.at), fixtures: health.fixtures, browser: o.browser || null, cases: new Map(), health: () => call('GET', 'health')};
  lab.newCase = async q => {
    const made = await call('POST', 'case', {fixture: q.fixture, variant: q.variant || 'default', path: q.path || 'A', seed: String(q.seed || 'seed-1'), start: q.start, signedIn: q.signedIn});
    const site = loadSite(made.fixture)({seed: made.seed, variant: made.variant, path: made.path}, lib);
    const c = {...made, site, lab, records: {}, served: [], _record: null,
      inputs: () => site.inputs ? site.inputs(made.path) : {},
      file: async key => { const f = site.file ? await site.file(String(key), null) : null; return f ? {type: 'application/pdf', name: key + '.pdf', ...f} : null; },
      refresh: async () => { const v = await call('GET', 'case/' + made.k); c.records = v.records; c._record = v.record; c.served = v.record.served; c.clock = v.clock; return c; },
      record: () => c._record || {screens: [], presses: [], fields: {}, keys: {}, violations: [], facts: [], errors: [], served: [], log: [], requests: 0},
      advance: ms => call('POST', 'case/' + made.k + '/advance', {ms}).then(r => r.clock),
      putFile: (key, bytes, name) => call('PUT', 'case/' + made.k + '/file/' + encodeURIComponent(key), Buffer.from(bytes), {'content-type': 'application/pdf', 'x-lab-name': name || key + '.pdf'}),
      end: () => call('DELETE', 'case/' + made.k).then(() => lab.cases.delete(made.k))};
    // documents that are pictures are made here, where there is a browser, and handed to the lab before the page is opened
    for (const key of site.scans || []) { const f = await site.file(key, {scan: lines => scanWith(lab.browser, lines)}); await c.putFile(key, f.bytes, f.name); }
    lab.cases.set(c.k, c); return c;
  };
  lab.endCase = c => c.end().catch(() => {});
  lab.close = async () => { for (const c of [...lab.cases.values()]) await c.end().catch(() => {}); };
  return lab;
}
module.exports = {connect};
