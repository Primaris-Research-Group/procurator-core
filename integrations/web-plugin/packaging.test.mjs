// 0.21.0 (public-release readiness, build-plans/health/README.md): the plugin manifest must list every module the entry point
// imports — the 0.20.x manifest listed 7 files while index.mjs imported ~25, so a clean install from the archive would fail.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here=fileURLToPath(new URL('.',import.meta.url));   // fileURLToPath: works when the checkout path has spaces
function imports(file,seen=new Set()){
 if(seen.has(file)||!fs.existsSync(path.join(here,file)))return seen;
 seen.add(file);
 const src=fs.readFileSync(path.join(here,file),'utf8');
 for(const m of src.matchAll(/from\s+'\.\/([^']+)'|import\('\.\/([^']+)'\)|require\('\.\/([^']+)'\)/g))imports(m[1]||m[2]||m[3],seen);
 return seen;
}
test('package.json lists every module index.mjs imports, the driver and the manifest; versions agree',()=>{
 const pkg=JSON.parse(fs.readFileSync(path.join(here,'package.json'),'utf8'));
 const manifest=JSON.parse(fs.readFileSync(path.join(here,'openclaw.plugin.json'),'utf8'));
 const need=new Set([...imports('index.mjs'),'runner.cjs','openclaw.plugin.json','package.json']);
 // 0.46.1: an add-on's plugin modules are listed in its manifest (integrations/web/addons/*.json), not in core's package.json.
 const addonDir=path.join(here,'..','web','addons');
 // 0.59.0: and the other plugin files an add-on lays here (its files list), such as a module its own module imports (X 0.2.0's master.mjs).
 const addonFiles=fs.existsSync(addonDir)?fs.readdirSync(addonDir).filter(f=>f.endsWith('.json')).flatMap(f=>{const m=JSON.parse(fs.readFileSync(path.join(addonDir,f),'utf8'));
  return [...(m.plugin?.modules??[]),...(m.files??[]).filter(p=>p.startsWith('integrations/web-plugin/')).map(p=>p.slice('integrations/web-plugin/'.length))];}):[];
 const missing=[...need].filter(f=>!pkg.files.includes(f)&&!addonFiles.includes(f));
 assert.ok(!pkg.files.some(f=>addonFiles.includes(f)),'core package.json must not list add-on modules');
 assert.deepEqual(missing,[],'add to package.json files: '+missing.join(', '));
 for(const f of pkg.files)assert.ok(fs.existsSync(path.join(here,f)),f+' listed but missing');
 assert.ok(!pkg.files.some(f=>/\.test\./.test(f)),'tests are not shipped');
 assert.equal(pkg.version,manifest.version);
});
