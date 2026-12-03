import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { INSTITUTIONS } from '../../f/institution-discovery/institutions';
import { BATCH_1_CATALOG, BATCH_2_CATALOG, buildPreviewHref } from '../fixtures-catalog';

const ROOT = process.cwd();
const VOCAB = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/vocab_59afcabf.json'), 'utf8')
);
const MECHANICS_B1 = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/mechanics_39e41f93.json'), 'utf8')
);
const MECHANICS_B2 = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/mechanics_c4b01975.json'), 'utf8')
);
const ALL_PAGES = [...MECHANICS_B1.pages, ...MECHANICS_B2.pages];

const EXPECTED_B1_IDS = MECHANICS_B1.pages.map((p: { id: string }) => p.id);
const EXPECTED_B2_IDS = MECHANICS_B2.pages.map((p: { id: string }) => p.id);

test('sandbox-config.js and sandbox-kit.js in public/ match attached files byte-for-byte', () => {
  const attachedConfig = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-config_0d72c2f6.js')
  );
  const publicConfig = fs.readFileSync(path.join(ROOT, 'public/sandbox-config.js'));
  assert.equal(Buffer.compare(attachedConfig, publicConfig), 0, 'sandbox-config.js differs');

  const attachedKit = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-kit_b4e653c3.js')
  );
  const publicKit = fs.readFileSync(path.join(ROOT, 'public/sandbox-kit.js'));
  assert.equal(Buffer.compare(attachedKit, publicKit), 0, 'sandbox-kit.js differs');
});

test('catalog order, preview href builder, and 400-institution dataset match mechanics.json', () => {
  assert.deepEqual(
    BATCH_1_CATALOG.map((f) => f.id),
    EXPECTED_B1_IDS
  );
  assert.deepEqual(
    BATCH_2_CATALOG.map((f) => f.id),
    EXPECTED_B2_IDS
  );
  const href = buildPreviewHref(BATCH_1_CATALOG[0], BATCH_1_CATALOG[0].variants[1]);
  assert.equal(href, '/f/retail-identity/account?__at=A&ways=buttons');

  const b2Href = buildPreviewHref(BATCH_2_CATALOG[2], BATCH_2_CATALOG[2].variants[2]);
  assert.equal(b2Href, '/f/sso-by-domain/?__at=A&domain=company&notice=1');

  assert.equal(INSTITUTIONS.length, 400);
  assert.equal(new Set(INSTITUTIONS).size, 400);
  assert.ok(INSTITUTIONS.includes('Riverside Teaching Hospital - rth'));
});

test('every Batch 1 and Batch 2 page has valid fixture.json matching mechanics.json and vocab.json', () => {
  for (const spec of ALL_PAGES) {
    const fixturePath = path.join(ROOT, 'f', spec.id, 'fixture.json');
    assert.ok(fs.existsSync(fixturePath), `Missing ${fixturePath}`);
    const fix = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));

    assert.equal(fix.id, spec.id);
    assert.equal(fix.kit, 2);
    assert.equal(fix.style, spec.style);
    assert.ok(VOCAB.styles.includes(fix.style), `Invalid style ${fix.style}`);
    assert.deepEqual(fix.addresses, spec.addresses);
    assert.equal(fix.start, spec.start);

    // Check flow screens
    const screenIds = new Set<string>(fix.flow.map((s: { id: string }) => s.id));
    assert.deepEqual(
      fix.flow.map((s: { id: string }) => s.id),
      spec.screens.map((s: { id: string }) => s.id),
      `Flow screen IDs mismatch in ${spec.id}`
    );

    for (let i = 0; i < spec.screens.length; i++) {
      const mScreen = spec.screens[i];
      const fScreen = fix.flow[i];
      assert.equal(fScreen.type, mScreen.type);
      assert.ok(VOCAB.screens.includes(fScreen.type), `Invalid screen type ${fScreen.type}`);
      assert.equal(fScreen.on, mScreen.on);
      assert.ok(VOCAB.addresses.includes(fScreen.on), `Invalid address ${fScreen.on}`);

      // Every transition in mechanics.json must exist in fixture.json flow
      for (const [k, mTargets] of Object.entries(mScreen.next || {})) {
        assert.ok(k in fScreen.next, `Missing next key ${k} on ${spec.id}:${mScreen.id}`);
        const fTargetList = Array.isArray(fScreen.next[k]) ? fScreen.next[k] : [fScreen.next[k]];
        const mTargetList = Array.isArray(mTargets) ? mTargets : [mTargets];
        for (const t of mTargetList) {
          assert.ok(
            fTargetList.includes(t),
            `Missing target ${t} for ${spec.id}:${mScreen.id}.${k}`
          );
        }
      }

      // Every key & target in fixture.json flow must be valid per vocab.json
      for (const [k, targets] of Object.entries(fScreen.next || {})) {
        const isFlowKey = VOCAB.flow_keys.includes(k);
        const parts = k.split('+');
        const isControlCombo = parts.every((p) => VOCAB.controls.includes(p));
        assert.ok(
          isFlowKey || isControlCombo,
          `Invalid flow transition key "${k}" in ${spec.id}:${fScreen.id}`
        );

        const list = Array.isArray(targets) ? targets : [targets];
        for (const t of list) {
          assert.ok(screenIds.has(t), `Unknown target screen "${t}" in ${spec.id}:${fScreen.id}`);
        }
      }
    }

    // Check human variants
    for (const vName of Object.keys(spec.variants)) {
      assert.ok(vName in fix.human, `Missing human variant "${vName}" in ${spec.id}`);
      const entry = fix.human[vName];
      const steps: string[] = Array.isArray(entry) ? entry : entry.steps;
      assert.ok(Array.isArray(steps) && steps.length > 0, `Empty steps for ${spec.id}:${vName}`);

      if (!Array.isArray(entry) && entry.sends) {
        for (const s of entry.sends) {
          assert.ok(VOCAB.sends.includes(s), `Invalid send kind "${s}" in ${spec.id}:${vName}`);
        }
      }

      if (Array.isArray(entry) || !entry.no_sign_in) {
        const lastStep = steps[steps.length - 1];
        const acctScreen = spec.screens.find((s: { type: string }) => s.type === 'account');
        assert.equal(
          lastStep,
          `wait ${acctScreen.id}`,
          `Expected ${spec.id}:${vName} to end with "wait ${acctScreen.id}", got "${lastStep}"`
        );
      }
    }
  }
});

test('every fixture HTML and script obeys kit tag order, vocab marks, and forbidden API rules', () => {
  for (const spec of ALL_PAGES) {
    const dir = path.join(ROOT, 'f', spec.id);
    const html = fs.readFileSync(path.join(dir, 'index.html'), 'utf8');

    // First two scripts must be unbundled sandbox-config.js and sandbox-kit.js with matching data-fixture
    const scriptTags = [...html.matchAll(/<script\b[^>]*>/gi)].map((m) => m[0]);
    assert.ok(scriptTags.length >= 2, `${spec.id}/index.html must have at least 2 script tags`);
    assert.equal(scriptTags[0], '<script src="/sandbox-config.js">');
    assert.equal(scriptTags[1], `<script src="/sandbox-kit.js" data-fixture="${spec.id}">`);

    // Gather all source files in f/<id>
    const files = fs
      .readdirSync(dir)
      .filter((f) => /\.(html|ts|tsx|js|vue)$/.test(f))
      .map((f) => fs.readFileSync(path.join(dir, f), 'utf8'));
    const combined = files.join('\n');

    // Must never read data-sandbox-* marks in page logic or styles
    assert.ok(
      !/querySelector(All)?\([^)]*data-sandbox-/.test(combined),
      `${spec.id} must not query data-sandbox-* attributes`
    );
    assert.ok(
      !/getAttribute\(['"]data-sandbox-/.test(combined),
      `${spec.id} must not read data-sandbox-* attributes`
    );
    assert.ok(!/\.dataset\.sandbox/.test(combined), `${spec.id} must not read dataset.sandbox*`);

    // Must never contain hardcoded preview secrets
    for (const secret of ['owner@example.test', 'Preview-Only-1!', 'Wrong-Preview-0', '246810']) {
      assert.ok(!combined.includes(secret), `${spec.id} must not contain secret "${secret}"`);
    }

    // Must never call forbidden browser APIs directly
    for (const forbidden of [
      'localStorage',
      'sessionStorage',
      'document.cookie',
      'indexedDB',
      'XMLHttpRequest',
      'window.fetch(',
      'fetch(',
      'setInterval(',
    ]) {
      assert.ok(!combined.includes(forbidden), `${spec.id} must not use ${forbidden}`);
    }

    // Any setTimeout must be <= 250ms
    for (const tm of combined.matchAll(/setTimeout\([\s\S]*?,\s*(\d+)\s*\)/g)) {
      const ms = Number(tm[1]);
      assert.ok(ms <= 250, `${spec.id} uses setTimeout > 250ms (${ms}ms)`);
    }

    // Validate all data-sandbox-screen, data-sandbox-control, and data-sandbox-role values against vocab.json
    for (const m of combined.matchAll(/data-sandbox-screen="([^"]+)"/g)) {
      const [type, id] = m[1].split(':');
      assert.ok(VOCAB.screens.includes(type), `Invalid screen type "${type}" in ${spec.id}`);
      assert.ok(id, `Missing screen id in "${m[1]}" in ${spec.id}`);
    }
    for (const m of combined.matchAll(/data-sandbox-control="([^"]+)"/g)) {
      assert.ok(VOCAB.controls.includes(m[1]), `Invalid control "${m[1]}" in ${spec.id}`);
    }
    for (const m of combined.matchAll(/data-sandbox-role="([^"]+)"/g)) {
      const role = m[1];
      const validDirect = VOCAB.roles.includes(role);
      const validExtra = role.startsWith('extra:') && VOCAB.extras.includes(role.slice(6));
      const validLabel = role.startsWith('label:') && VOCAB.roles.includes(role.slice(6));
      assert.ok(validDirect || validExtra || validLabel, `Invalid role "${role}" in ${spec.id}`);
    }

    // Ensure every screen, control, and role specified in mechanics.json is marked in the fixture's source
    for (const s of spec.screens) {
      const expectedScreen = `data-sandbox-screen="${s.type}:${s.id}"`;
      assert.ok(
        combined.includes(expectedScreen),
        `${spec.id} missing screen mark ${expectedScreen}`
      );
      for (const ctrl of s.controls || []) {
        assert.ok(
          combined.includes(`data-sandbox-control="${ctrl}"`),
          `${spec.id} missing control mark data-sandbox-control="${ctrl}"`
        );
      }
      for (const r of s.roles || []) {
        assert.ok(
          combined.includes(`data-sandbox-role="${r}"`),
          `${spec.id} missing role mark data-sandbox-role="${r}"`
        );
      }
    }
  }
});
