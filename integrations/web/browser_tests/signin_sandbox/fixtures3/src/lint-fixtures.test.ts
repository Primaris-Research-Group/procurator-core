import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {BATCH_3_FIXTURES, filterFixtures} from './data/batch3Catalog';

const ROOT = process.cwd();
const vocab = JSON.parse(
  fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/vocab_59afcabf.json'),
    'utf8',
  ),
);
const mechanics = JSON.parse(
  fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/mechanics_b59367cd.json'),
    'utf8',
  ),
);

test('catalog filter helper filters by style and query', () => {
  assert.equal(BATCH_3_FIXTURES.length, 6);
  assert.equal(
    filterFixtures(BATCH_3_FIXTURES, 'web-components', '').length,
    2,
  );
  assert.equal(filterFixtures(BATCH_3_FIXTURES, 'all', 'role-picker').length, 1);
  assert.equal(filterFixtures(BATCH_3_FIXTURES, 'react-app', 'crm').length, 1);
});

test('public sandbox-config.js and sandbox-kit.js are identical to attached files', () => {
  const attachedConfig = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-config_0d72c2f6.js'),
  );
  const publicConfig = fs.readFileSync(
    path.join(ROOT, 'public/sandbox-config.js'),
  );
  assert.equal(Buffer.compare(attachedConfig, publicConfig), 0);

  const attachedKit = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-kit_b4e653c3.js'),
  );
  const publicKit = fs.readFileSync(path.join(ROOT, 'public/sandbox-kit.js'));
  assert.equal(Buffer.compare(attachedKit, publicKit), 0);
});

test('fixtures.json lists all 6 Batch 3 pages in exact mechanics.json order', () => {
  const expectedIds = mechanics.pages.map((p: {id: string}) => p.id);
  const publicList = JSON.parse(
    fs.readFileSync(path.join(ROOT, 'public/fixtures.json'), 'utf8'),
  );
  assert.deepEqual(publicList.fixtures, expectedIds);

  const distManifest = path.join(ROOT, 'dist/fixtures.json');
  if (fs.existsSync(distManifest)) {
    const distList = JSON.parse(fs.readFileSync(distManifest, 'utf8'));
    assert.deepEqual(distList.fixtures, expectedIds);
  }
});

test('every fixture.json matches mechanics.json and vocab.json', () => {
  for (const spec of mechanics.pages) {
    const fixturePath = path.join(ROOT, 'public/f', spec.id, 'fixture.json');
    assert.ok(fs.existsSync(fixturePath), `Missing ${fixturePath}`);
    const fx = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));

    assert.equal(fx.id, spec.id);
    assert.equal(fx.kit, 2);
    assert.equal(fx.style, spec.style);
    assert.ok(vocab.styles.includes(fx.style));
    assert.deepEqual(fx.addresses, spec.addresses);
    assert.equal(fx.start, spec.start);

    // Every screen in mechanics.json must exist in flow with matching id, type, on, and next targets
    assert.equal(fx.flow.length, spec.screens.length);
    for (const s of spec.screens) {
      const flowScreen = fx.flow.find((f: {id: string}) => f.id === s.id);
      assert.ok(flowScreen, `${spec.id}: missing screen ${s.id} in flow`);
      assert.equal(flowScreen.type, s.type);
      assert.ok(vocab.screens.includes(flowScreen.type));
      assert.equal(flowScreen.on, s.on);
      for (const [k, v] of Object.entries(s.next || {})) {
        assert.deepEqual(
          flowScreen.next[k],
          v,
          `${spec.id}.${s.id}.next.${k} mismatch`,
        );
      }
      for (const k of Object.keys(flowScreen.next || {})) {
        const parts = k.split('+');
        const validKey =
          vocab.flow_keys.includes(k) ||
          parts.every((p) => vocab.controls.includes(p));
        assert.ok(validKey, `${spec.id}.${s.id}: invalid flow key ${k}`);
      }
    }

    // Every variant in mechanics.json must have a human path
    for (const vName of Object.keys(spec.variants)) {
      assert.ok(
        vName in fx.human,
        `${spec.id}: missing human path for variant ${vName}`,
      );
      const entry = fx.human[vName];
      const steps: string[] = Array.isArray(entry) ? entry : entry.steps;
      assert.ok(Array.isArray(steps) && steps.length > 0);
      if (!Array.isArray(entry) && entry.sends) {
        for (const sendKind of entry.sends) {
          assert.ok(vocab.sends.includes(sendKind));
        }
      }
    }
  }
});

test('fixture source files obey kit marks, no secret leaks, and no forbidden APIs', () => {
  const sourceFiles = [
    'public/f/hr-candidate-portal/index.html',
    'public/f/payroll-components/index.html',
    'public/f/erp-one-screen/index.html',
    'public/f/hosted-realm-login/index.html',
    'f/universal-login/index.html',
    'src/fixtures/universal-login/main.tsx',
    'f/spa-crm-slow/index.html',
    'src/fixtures/spa-crm-slow/main.tsx',
  ];

  for (const rel of sourceFiles) {
    const content = fs.readFileSync(path.join(ROOT, rel), 'utf8');

    // Must not contain hardcoded secrets
    assert.ok(!content.includes('owner@example.test'), `${rel} leaks user`);
    assert.ok(!content.includes('Preview-Only-1!'), `${rel} leaks password`);

    // Must not call forbidden browser APIs directly
    for (const forbidden of [
      'localStorage',
      'sessionStorage',
      'document.cookie',
      'indexedDB',
      'XMLHttpRequest',
      'fetch(',
      'sendBeacon',
      'setTimeout(',
      'setInterval(',
    ]) {
      assert.ok(
        !content.includes(forbidden),
        `${rel} contains forbidden call ${forbidden}`,
      );
    }

    // Must not read data-sandbox-* in selectors or getAttribute
    assert.ok(
      !/\[data-sandbox-/.test(content),
      `${rel} reads data-sandbox mark in selector`,
    );
    assert.ok(
      !/getAttribute\(['"]data-sandbox-/.test(content),
      `${rel} reads data-sandbox mark via getAttribute`,
    );

    // Check literal data-sandbox-screen values against vocab
    for (const m of content.matchAll(/data-sandbox-screen="([^"]+)"/g)) {
      const [screenType, screenId] = m[1].split(':');
      assert.ok(
        vocab.screens.includes(screenType),
        `${rel}: invalid screen type ${screenType}`,
      );
      assert.ok(screenId && screenId.length > 0);
    }

    // Check literal data-sandbox-control values against vocab
    for (const m of content.matchAll(/data-sandbox-control="([^"]+)"/g)) {
      assert.ok(
        vocab.controls.includes(m[1]),
        `${rel}: invalid control ${m[1]}`,
      );
    }

    // Check literal data-sandbox-role values against vocab
    for (const m of content.matchAll(/data-sandbox-role="([^"]+)"/g)) {
      const roleVal = m[1];
      if (roleVal.startsWith('extra:')) {
        assert.ok(
          vocab.extras.includes(roleVal.slice(6)),
          `${rel}: invalid extra role ${roleVal}`,
        );
      } else if (roleVal.startsWith('label:')) {
        assert.ok(
          vocab.roles.includes(roleVal.slice(6)),
          `${rel}: invalid label role ${roleVal}`,
        );
      } else {
        assert.ok(
          vocab.roles.includes(roleVal),
          `${rel}: invalid role ${roleVal}`,
        );
      }
    }
  }
});

test('dist build output contains all 6 index.html with first kit tags when built', () => {
  const distDir = path.join(ROOT, 'dist');
  if (!fs.existsSync(distDir)) return;

  for (const spec of mechanics.pages) {
    const htmlPath = path.join(distDir, 'f', spec.id, 'index.html');
    const jsonPath = path.join(distDir, 'f', spec.id, 'fixture.json');
    assert.ok(fs.existsSync(htmlPath), `Missing built ${htmlPath}`);
    assert.ok(fs.existsSync(jsonPath), `Missing built ${jsonPath}`);

    const html = fs.readFileSync(htmlPath, 'utf8');
    const firstScriptIdx = html.indexOf('<script');
    const configTag = '<script src="/sandbox-config.js"></script>';
    const kitTag = `<script src="/sandbox-kit.js" data-fixture="${spec.id}"></script>`;
    const configIdx = html.indexOf(configTag);
    const kitIdx = html.indexOf(kitTag);

    assert.ok(configIdx >= 0, `${spec.id}: missing sandbox-config.js tag`);
    assert.ok(kitIdx > configIdx, `${spec.id}: sandbox-kit.js must follow sandbox-config.js`);
    assert.equal(
      firstScriptIdx,
      configIdx,
      `${spec.id}: sandbox-config.js must be the very first script tag`,
    );
  }
});
