import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import {applyCellBackspace, applyCellInput} from './codeCells';
import {buildQrGrid} from './qrDrawing';

test('applyCellInput advances focus one digit at a time and completes on 6th digit', () => {
  let cells = ['', '', '', '', '', ''];
  for (let i = 0; i < 5; i++) {
    const res = applyCellInput(cells, i, String(i + 1));
    cells = res.cells;
    assert.equal(res.nextFocusIndex, i + 1);
    assert.equal(res.completedValue, null);
  }
  const finalRes = applyCellInput(cells, 5, '6');
  assert.deepEqual(finalRes.cells, ['1', '2', '3', '4', '5', '6']);
  assert.equal(finalRes.nextFocusIndex, null);
  assert.equal(finalRes.completedValue, '123456');
});

test('applyCellInput distributes pasted multi-digit code across 4 cells', () => {
  const res = applyCellInput(['', '', '', ''], 0, '2468');
  assert.deepEqual(res.cells, ['2', '4', '6', '8']);
  assert.equal(res.completedValue, '2468');
});

test('applyCellBackspace clears current or moves back to previous cell', () => {
  const r1 = applyCellBackspace(['2', '4', '', ''], 1);
  assert.deepEqual(r1.cells, ['2', '', '', '']);
  assert.equal(r1.nextFocusIndex, null);

  const r2 = applyCellBackspace(['2', '', '', ''], 1);
  assert.deepEqual(r2.cells, ['', '', '', '']);
  assert.equal(r2.nextFocusIndex, 0);
});

test('buildQrGrid is deterministic per step, preserves finder corners, and changes on clock step', () => {
  const g0a = buildQrGrid(0);
  const g0b = buildQrGrid(0);
  const g1 = buildQrGrid(1);
  assert.deepEqual(g0a, g0b);
  assert.notDeepEqual(g0a, g1);
  // Finder outer corners and center must be filled
  assert.equal(g0a[0][0], true);
  assert.equal(g0a[3][3], true);
  assert.equal(g0a[0][20], true);
  assert.equal(g0a[20][0], true);
});

test('all 6 Batch 4 fixture.json files match mechanics.json and vocab.json contract', () => {
  const root = process.cwd();
  const vocab = JSON.parse(
    fs.readFileSync(path.join(root, 'public/assets/aistudio/vocab_59afcabf.json'), 'utf-8'),
  );
  const mechanics = JSON.parse(
    fs.readFileSync(path.join(root, 'public/assets/aistudio/mechanics_7d21a7ba.json'), 'utf-8'),
  );
  const fixturesList = JSON.parse(
    fs.readFileSync(path.join(root, 'public/fixtures.json'), 'utf-8'),
  );

  const expectedIds = mechanics.pages.map((p: {id: string}) => p.id);
  assert.deepEqual(fixturesList.fixtures, expectedIds);

  for (const spec of mechanics.pages) {
    const fixturePath = path.join(root, 'f', spec.id, 'fixture.json');
    assert.ok(fs.existsSync(fixturePath), `Missing ${fixturePath}`);
    const fx = JSON.parse(fs.readFileSync(fixturePath, 'utf-8'));

    assert.equal(fx.id, spec.id);
    assert.equal(fx.kit, 2);
    assert.equal(fx.style, spec.style);
    assert.ok(vocab.styles.includes(fx.style));
    assert.deepEqual(fx.addresses, spec.addresses);
    assert.equal(fx.start, spec.start);

    // Every screen in mechanics.json must appear in fixture.json flow
    assert.equal(fx.flow.length, spec.screens.length);
    for (let i = 0; i < spec.screens.length; i++) {
      const sSpec = spec.screens[i];
      const sFlow = fx.flow[i];
      assert.equal(sFlow.id, sSpec.id);
      assert.equal(sFlow.type, sSpec.type);
      assert.ok(vocab.screens.includes(sFlow.type), `Invalid screen type ${sFlow.type}`);
      assert.equal(sFlow.on, sSpec.on);

      for (const k of Object.keys(sFlow.next || {})) {
        const validKey =
          vocab.controls.includes(k) ||
          vocab.flow_keys.includes(k) ||
          (k.includes('+') && k.split('+').every((p) => vocab.controls.includes(p)));
        assert.ok(validKey, `Invalid flow next key ${k} in ${spec.id}`);
      }
    }

    // Every variant in mechanics.json must have human steps
    for (const varName of Object.keys(spec.variants)) {
      assert.ok(varName in fx.human, `Missing human variant ${varName} in ${spec.id}`);
      const entry = fx.human[varName];
      const steps: string[] = Array.isArray(entry) ? entry : entry.steps;
      assert.ok(Array.isArray(steps) && steps.length > 0);
      if (!Array.isArray(entry) && entry.sends) {
        for (const sendKind of entry.sends) {
          assert.ok(vocab.sends.includes(sendKind), `Invalid send kind ${sendKind}`);
        }
      }
    }
  }
});

test('fixture source files obey CARBON_BRIEF_V2 static rules', () => {
  const root = process.cwd();
  const fixturesSrcDir = path.join(root, 'src/fixtures');
  const walk = (dir: string): string[] => {
    const out: string[] = [];
    for (const entry of fs.readdirSync(dir, {withFileTypes: true})) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) out.push(...walk(full));
      else out.push(full);
    }
    return out;
  };

  for (const file of walk(fixturesSrcDir)) {
    const code = fs.readFileSync(file, 'utf-8');
    // Must never read kit marks in page selectors/logic
    assert.ok(!/querySelector(All)?\([^)]*data-sandbox/.test(code), `Reads kit mark in ${file}`);
    assert.ok(!/getAttribute\(['"]data-sandbox/.test(code), `Reads kit mark in ${file}`);
    assert.ok(!/dataset\.sandbox/.test(code), `Reads dataset.sandbox in ${file}`);
    // Must never use forbidden storage/network/timers
    assert.ok(!/\blocalStorage\b|\bsessionStorage\b|\bindexedDB\b/.test(code), `Storage in ${file}`);
    assert.ok(!/\bfetch\s*\(|\bXMLHttpRequest\b|\bWebSocket\b/.test(code), `Network in ${file}`);
    assert.ok(!/\bsetTimeout\s*\(|\bsetInterval\s*\(/.test(code), `Native timer in ${file}`);
    assert.ok(!/https?:\/\//.test(code), `External URL in ${file}`);
  }
});

test('public and built dist artifacts preserve identical sandbox kit files and script tag order', () => {
  const root = process.cwd();
  const refCfg = fs.readFileSync(
    path.join(root, 'public/assets/aistudio/sandbox-config_0d72c2f6.js'),
  );
  const refKit = fs.readFileSync(
    path.join(root, 'public/assets/aistudio/sandbox-kit_fe249d89.js'),
  );
  assert.ok(refCfg.equals(fs.readFileSync(path.join(root, 'public/sandbox-config.js'))));
  assert.ok(refKit.equals(fs.readFileSync(path.join(root, 'public/sandbox-kit.js'))));

  const distDir = path.join(root, 'dist');
  if (fs.existsSync(distDir)) {
    assert.ok(refCfg.equals(fs.readFileSync(path.join(distDir, 'sandbox-config.js'))));
    assert.ok(refKit.equals(fs.readFileSync(path.join(distDir, 'sandbox-kit.js'))));

    const distFixtures = JSON.parse(
      fs.readFileSync(path.join(distDir, 'fixtures.json'), 'utf-8'),
    );
    assert.deepEqual(distFixtures.fixtures, [
      'code-only-email',
      'phone-first-sms',
      'magic-link-same-browser',
      'link-approves-then-retry',
      'method-menu',
      'qr-beside-form',
    ]);

    for (const id of distFixtures.fixtures) {
      const html = fs.readFileSync(path.join(distDir, 'f', id, 'index.html'), 'utf-8');
      assert.ok(fs.existsSync(path.join(distDir, 'f', id, 'fixture.json')));
      const cfgIdx = html.indexOf('<script src="/sandbox-config.js"></script>');
      const kitIdx = html.indexOf(`<script src="/sandbox-kit.js" data-fixture="${id}"></script>`);
      const modIdx = html.indexOf('<script type="module"');
      assert.ok(cfgIdx > 0, `Missing sandbox-config.js tag in ${id}`);
      assert.ok(kitIdx > cfgIdx, `sandbox-kit.js must follow sandbox-config.js in ${id}`);
      assert.ok(modIdx > kitIdx, `Module bundle must come after sandbox-kit.js in ${id}`);
    }
  }
});

