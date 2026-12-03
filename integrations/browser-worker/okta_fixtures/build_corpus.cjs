'use strict';
// Builds okta_fixtures/corpus.json: skeletons (protocol words only, no values) of every sample answer in Okta's open-source
// sign-in widget. Usage: node build_corpus.cjs /path/to/okta-signin-widget/playground/mocks/data COMMIT OUT.json
const fs = require('fs'), path = require('path');
const {skeleton} = require('../okta_steps.cjs');
const [root, commit, outFile] = process.argv.slice(2);
const read = (dir, engine) => { const o = {}; for (const f of fs.readdirSync(dir).sort()) { if (!f.endsWith('.json')) continue;
  let raw; try { raw = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')); } catch { continue; }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) continue; o[f.replace(/\.json$/, '')] = skeleton(raw, engine); } return o; };
const corpus = {source: 'https://github.com/okta/okta-signin-widget playground/mocks/data', commit, license: 'Apache-2.0 (see NOTICE)',
  note: 'Skeletons only: step names, field names, method kinds and message keys. No sample value from the source is kept.',
  idx: read(path.join(root, 'idp/idx'), 'idx'), authn: read(path.join(root, 'api/v1/authn'), 'authn')};
fs.writeFileSync(outFile, JSON.stringify(corpus));
console.log(Object.keys(corpus.idx).length, 'idx,', Object.keys(corpus.authn).length, 'authn,', fs.statSync(outFile).size, 'bytes');
