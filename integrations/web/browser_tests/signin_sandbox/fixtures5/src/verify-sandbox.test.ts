import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = process.cwd();
const vocab = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/vocab_59afcabf.json'), 'utf-8')
);
const mechanics = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/mechanics_62fbf179.json'), 'utf-8')
);

const EXPECTED_IDS = mechanics.pages.map((p: {id: string}) => p.id);

function listFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, {withFileTypes: true})) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...listFiles(full));
    else out.push(full);
  }
  return out;
}

test('public/sandbox-config.js and public/sandbox-kit.js match attached copies byte-for-byte', () => {
  const attachedConfig = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-config_0d72c2f6.js')
  );
  const publicConfig = fs.readFileSync(path.join(ROOT, 'public/sandbox-config.js'));
  assert.equal(Buffer.compare(attachedConfig, publicConfig), 0);

  const attachedKit = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-kit_fe249d89.js')
  );
  const publicKit = fs.readFileSync(path.join(ROOT, 'public/sandbox-kit.js'));
  assert.equal(Buffer.compare(attachedKit, publicKit), 0);
});

test('every fixture.json matches mechanics.json and vocab.json', () => {
  const validScreens = new Set<string>(vocab.screens);
  const validControls = new Set<string>(vocab.controls);
  const validSends = new Set<string>(vocab.sends);
  const validFlowKeys = new Set<string>(vocab.flow_keys);
  const validStyles = new Set<string>(vocab.styles);
  const validAddresses = new Set<string>(vocab.addresses);

  for (const spec of mechanics.pages) {
    const fixturePath = path.join(ROOT, 'f', spec.id, 'fixture.json');
    assert.ok(fs.existsSync(fixturePath), `Missing ${fixturePath}`);
    const fx = JSON.parse(fs.readFileSync(fixturePath, 'utf-8'));

    assert.equal(fx.id, spec.id);
    assert.equal(fx.kit, 2);
    assert.equal(fx.style, spec.style);
    assert.ok(validStyles.has(fx.style));
    assert.deepEqual(fx.addresses, spec.addresses);
    for (const addr of fx.addresses) assert.ok(validAddresses.has(addr));
    assert.equal(fx.start, spec.start);

    const screenIds = new Set<string>(fx.flow.map((s: {id: string}) => s.id));
    assert.equal(fx.flow.length, spec.screens.length, `${spec.id} screen count`);

    for (let i = 0; i < spec.screens.length; i++) {
      const mScreen = spec.screens[i];
      const fScreen = fx.flow[i];
      assert.equal(fScreen.id, mScreen.id);
      assert.equal(fScreen.type, mScreen.type);
      assert.ok(validScreens.has(fScreen.type), `Invalid screen type ${fScreen.type}`);
      assert.equal(fScreen.on, mScreen.on);

      for (const [k, target] of Object.entries(fScreen.next)) {
        const parts = k.split('+');
        const keyValid =
          validFlowKeys.has(k) || parts.every((part) => validControls.has(part));
        assert.ok(keyValid, `Invalid flow key ${k} in ${spec.id}:${fScreen.id}`);
        const targets = Array.isArray(target) ? target : [target];
        for (const t of targets) {
          assert.ok(screenIds.has(t), `Unknown target screen ${t} in ${spec.id}`);
        }
      }
    }

    const specVariantNames = Object.keys(spec.variants);
    assert.deepEqual(Object.keys(fx.human), specVariantNames, `${spec.id} human variants`);

    for (const vName of specVariantNames) {
      const entry = fx.human[vName];
      const steps: string[] = Array.isArray(entry) ? entry : entry.steps;
      assert.ok(Array.isArray(steps) && steps.length > 0, `Empty steps for ${spec.id}:${vName}`);
      if (!Array.isArray(entry) && entry.sends) {
        for (const s of entry.sends) {
          assert.ok(validSends.has(s), `Invalid send ${s} in ${spec.id}:${vName}`);
        }
      }
      if (!Array.isArray(entry) && entry.no_sign_in) {
        assert.ok(screenIds.has(entry.ends), `Invalid ends screen in ${spec.id}:${vName}`);
      } else {
        const lastStep = steps[steps.length - 1];
        assert.ok(lastStep.startsWith('wait '), `Expected final wait step in ${spec.id}:${vName}`);
      }
    }
  }
});

test('source files strictly obey CARBON_BRIEF_V2 marks and sandbox constraints', () => {
  const validScreens = new Set<string>(vocab.screens);
  const validControls = new Set<string>(vocab.controls);
  const validRoles = new Set<string>(vocab.roles);
  const validExtras = new Set<string>(vocab.extras);

  for (const id of EXPECTED_IDS) {
    const files = listFiles(path.join(ROOT, 'f', id)).filter(
      (f) => !f.endsWith('fixture.json')
    );

    for (const file of files) {
      const content = fs.readFileSync(file, 'utf-8');
      const rel = path.relative(ROOT, file);

      // Forbidden browser calls / URLs / reading marks
      assert.equal(/localStorage|sessionStorage|indexedDB|serviceWorker/.test(content), false, `Forbidden storage in ${rel}`);
      assert.equal(/document\.cookie/.test(content), false, `Forbidden cookie in ${rel}`);
      assert.equal(/\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon/.test(content), false, `Forbidden network call in ${rel}`);
      assert.equal(/Math\.random|Date\.now|new\s+Date\b/.test(content), false, `Non-deterministic call in ${rel}`);
      assert.equal(/https?:\/\//.test(content), false, `External URL in ${rel}`);
      assert.equal(/localhost|127\.0\.0\.1/.test(content), false, `Host literal in ${rel}`);
      assert.equal(/\[data-sandbox-|dataset\.sandbox|getAttribute\(['"]data-sandbox-/.test(content), false, `Reading kit mark in ${rel}`);

      // Check data-sandbox-screen values
      for (const m of content.matchAll(/data-sandbox-screen['"]?\s*[:=]\s*['"]([^'"]+)['"]/g)) {
        const [sType, sId] = m[1].split(':');
        assert.ok(validScreens.has(sType) && sId, `Invalid screen mark ${m[1]} in ${rel}`);
      }

      // Check data-sandbox-control values
      for (const m of content.matchAll(/data-sandbox-control['"]?\s*[:=]\s*['"]([^'"]+)['"]/g)) {
        assert.ok(validControls.has(m[1]), `Invalid control mark ${m[1]} in ${rel}`);
      }

      // Check data-sandbox-role values
      for (const m of content.matchAll(/data-sandbox-role['"]?\s*[:=]\s*['"]([^'"]+)['"]/g)) {
        const role = m[1];
        const ok =
          validRoles.has(role) ||
          (role.startsWith('extra:') && validExtras.has(role.slice(6))) ||
          (role.startsWith('label:') && validRoles.has(role.slice(6)));
        assert.ok(ok, `Invalid role mark ${role} in ${rel}`);
      }
    }
  }
});

test('dist build output contains all 6 fixtures with unbundled kit script tags first', () => {
  const distDir = path.join(ROOT, 'dist');
  if (!fs.existsSync(distDir)) return; // Checked after vite build runs

  const fixturesManifest = JSON.parse(
    fs.readFileSync(path.join(distDir, 'fixtures.json'), 'utf-8')
  );
  assert.deepEqual(fixturesManifest.fixtures, EXPECTED_IDS);

  for (const id of EXPECTED_IDS) {
    const htmlPath = path.join(distDir, 'f', id, 'index.html');
    const jsonPath = path.join(distDir, 'f', id, 'fixture.json');
    assert.ok(fs.existsSync(htmlPath), `Missing built ${htmlPath}`);
    assert.ok(fs.existsSync(jsonPath), `Missing built ${jsonPath}`);

    const html = fs.readFileSync(htmlPath, 'utf-8');
    const scripts = [...html.matchAll(/<script\b[^>]*>/gi)].map((m) => m[0]);
    assert.ok(scripts.length >= 2, `Expected at least 2 script tags in ${id}`);
    assert.equal(scripts[0], '<script src="/sandbox-config.js">');
    assert.equal(scripts[1], `<script src="/sandbox-kit.js" data-fixture="${id}">`);
  }
});
