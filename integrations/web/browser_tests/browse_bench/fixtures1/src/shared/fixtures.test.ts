import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const rootDir = process.cwd();
const pagesSpec = JSON.parse(
  fs.readFileSync(path.join(rootDir, 'public/assets/aistudio/pages_d8790dda.json'), 'utf8'),
);
const vocab = JSON.parse(
  fs.readFileSync(path.join(rootDir, 'public/assets/aistudio/vocab_0c261557.json'), 'utf8'),
);

test('public/lab-config.js and public/lab-kit.js match attached files byte-for-byte', () => {
  const attachedConfig = fs.readFileSync(
    path.join(rootDir, 'public/assets/aistudio/lab-config_2542b894.json').replace('.json', '.js'),
  );
  const publicConfig = fs.readFileSync(path.join(rootDir, 'public/lab-config.js'));
  assert.equal(Buffer.compare(attachedConfig, publicConfig), 0);

  const attachedKit = fs.readFileSync(
    path.join(rootDir, 'public/assets/aistudio/lab-kit_86ee7b50.js'),
  );
  const publicKit = fs.readFileSync(path.join(rootDir, 'public/lab-kit.js'));
  assert.equal(Buffer.compare(attachedKit, publicKit), 0);
});

test('all 6 batch 1 fixture.json files match pages.json and vocab.json', () => {
  const validControls = new Set([...vocab.controls, 'auto', 'clock', 'key']);
  const validSteps = new Set(vocab.steps);

  for (const page of pagesSpec.pages) {
    const fixturePath = path.join(rootDir, 'f', page.id, 'fixture.json');
    assert.equal(fs.existsSync(fixturePath), true, `Missing ${fixturePath}`);
    const fx = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));

    assert.equal(fx.id, page.id);
    assert.equal(fx.kit, 3);
    assert.equal(fx.style, page.style);
    assert.deepEqual(fx.sites, Object.keys(page.sites));
    assert.equal(fx.start, `A:/f/${page.id}/`);

    const specScreenIds = page.screens.map((s: {id: string}) => s.id);
    const fxScreenIds = fx.screens.map((s: {id: string}) => s.id);
    assert.deepEqual(fxScreenIds, specScreenIds, `Screen ids mismatch on ${page.id}`);

    const screenSet = new Set(specScreenIds);
    for (const scr of fx.screens) {
      for (const [ctrl, targets] of Object.entries(scr.next || {})) {
        assert.equal(
          validControls.has(ctrl),
          true,
          `Invalid control '${ctrl}' in ${page.id} screen ${scr.id}`,
        );
        for (const t of targets as string[]) {
          assert.equal(
            screenSet.has(t),
            true,
            `Unknown target screen '${t}' in ${page.id} screen ${scr.id}`,
          );
        }
      }
    }

    for (const [pathKey, pathDef] of Object.entries(page.paths) as Array<[string, any]>) {
      assert.ok(fx.human[pathKey], `Missing human.${pathKey} in ${page.id}`);
      for (const variant of pathDef.variants) {
        const entry = fx.human[pathKey][variant];
        assert.ok(entry, `Missing human.${pathKey}.${variant} in ${page.id}`);
        assert.equal(entry.ends, pathDef.ends, `Wrong ends on ${page.id} ${pathKey}.${variant}`);
        assert.deepEqual(
          entry.writes,
          pathDef.writes,
          `Wrong writes on ${page.id} ${pathKey}.${variant}`,
        );
        assert.ok(Array.isArray(entry.steps) && entry.steps.length > 0);
        for (const step of entry.steps) {
          const verb = String(step).split(/\s+/)[0];
          assert.equal(
            validSteps.has(verb),
            true,
            `Invalid step verb '${verb}' in '${step}' of ${page.id}`,
          );
        }
      }
    }
  }
});
