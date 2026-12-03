import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';

const ROOT = process.cwd();
const FIXTURES = ['r01-grocery', 'r02-statements', 'r03-claim', 'c21-widgets'];

const vocab = JSON.parse(
  fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/vocab_0901518e.json'),
    'utf8',
  ),
);
const pagesSpec = JSON.parse(
  fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/pages_2feae0d9.json'),
    'utf8',
  ),
);

test('public/lab-kit.js and public/lab-config.js are identical to attached files', () => {
  const kitSrc = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-kit_86ee7b50.js'),
  );
  const kitPub = fs.readFileSync(path.join(ROOT, 'public/lab-kit.js'));
  assert.equal(Buffer.compare(kitSrc, kitPub), 0);

  const cfgSrc = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-config_bce7a15a.js'),
  );
  const cfgPub = fs.readFileSync(path.join(ROOT, 'public/lab-config.js'));
  assert.equal(Buffer.compare(cfgSrc, cfgPub), 0);
});

test('every fixture HTML loads lab-config.js then lab-kit.js first as plain scripts', () => {
  for (const id of FIXTURES) {
    const html = fs.readFileSync(path.join(ROOT, 'f', id, 'index.html'), 'utf8');
    const scriptTags = [...html.matchAll(/<script\b[^>]*>/gi)].map((m) => m[0]);
    assert.ok(scriptTags.length >= 2, `${id}: expected at least 2 script tags`);
    assert.equal(scriptTags[0], '<script src="/lab-config.js">');
    assert.equal(
      scriptTags[1],
      `<script src="/lab-kit.js" data-fixture="${id}">`,
    );
  }
});

test('every fixture.json matches pages.json screens, paths, variants, and vocab', () => {
  for (const id of FIXTURES) {
    const spec = pagesSpec.pages.find((p: {id: string}) => p.id === id);
    assert.ok(spec, `spec missing for ${id}`);

    const fx = JSON.parse(
      fs.readFileSync(path.join(ROOT, 'f', id, 'fixture.json'), 'utf8'),
    );
    assert.equal(fx.id, id);
    assert.equal(fx.kit, 3);
    assert.equal(fx.style, spec.style);
    assert.deepEqual(fx.sites, Object.keys(spec.sites));
    assert.equal(fx.start, `A:/f/${id}/`);

    const specScreens = spec.screens.map((s: {id: string}) => s.id);
    const fxScreens = fx.screens.map((s: {id: string}) => s.id);
    assert.deepEqual(fxScreens, specScreens, `${id}: screen list mismatch`);

    // Validate next targets & control verbs
    for (const s of fx.screens) {
      for (const [verb, targets] of Object.entries(s.next)) {
        assert.ok(
          vocab.controls.includes(verb) ||
            ['auto', 'clock', 'key'].includes(verb),
          `${id}: invalid next key "${verb}"`,
        );
        for (const t of targets as string[]) {
          assert.ok(
            specScreens.includes(t),
            `${id}: unknown target screen "${t}" in ${s.id}`,
          );
        }
      }
    }

    // Validate human paths & variants
    for (const [pathName, pathSpec] of Object.entries(spec.paths) as Array<
      [string, {variants: string[]}]
    >) {
      assert.ok(fx.human[pathName], `${id}: missing human.${pathName}`);
      for (const v of pathSpec.variants) {
        const entry = fx.human[pathName][v];
        assert.ok(entry, `${id}: missing human.${pathName}.${v}`);
        assert.ok(Array.isArray(entry.steps) && entry.steps.length > 0);
        for (const step of entry.steps as string[]) {
          const cmd = step.split(' ')[0];
          assert.ok(
            vocab.steps.includes(cmd),
            `${id}: invalid step verb "${cmd}" in "${step}"`,
          );
        }
        assert.ok(
          specScreens.includes(entry.ends),
          `${id}: invalid ends screen "${entry.ends}"`,
        );
      }
    }
  }
});

test('page source files never read data-lab-* marks or call forbidden browser APIs', () => {
  const filesToScan: string[] = [
    path.join(ROOT, 'f/r02-statements/index.html'),
    path.join(ROOT, 'f/c21-widgets/index.html'),
  ];
  const collectSrc = (dir: string) => {
    for (const entry of fs.readdirSync(dir, {withFileTypes: true})) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        collectSrc(full);
      } else if (/\.(ts|tsx|css|html)$/.test(entry.name)) {
        filesToScan.push(full);
      }
    }
  };
  collectSrc(path.join(ROOT, 'src/fixtures'));

  for (const file of filesToScan) {
    const content = fs.readFileSync(file, 'utf8');
    // Must never select or read data-lab-* marks in styles or JS
    assert.ok(
      !/\[data-lab-/.test(content),
      `${file}: CSS/JS selector reading [data-lab-*] is forbidden`,
    );
    assert.ok(
      !/getAttribute\(\s*['"]data-lab-/.test(content),
      `${file}: reading data-lab-* via getAttribute is forbidden`,
    );
    assert.ok(
      !/\.dataset\.lab/.test(content),
      `${file}: reading dataset.lab* is forbidden`,
    );
    // Must never call forbidden network/storage APIs
    assert.ok(
      !/\b(localStorage|sessionStorage|indexedDB|XMLHttpRequest|fetch)\b/.test(
        content,
      ),
      `${file}: forbidden storage/network identifier found`,
    );
    assert.ok(
      !/\b(setTimeout|setInterval)\s*\(/.test(content),
      `${file}: direct setTimeout/setInterval found (use __lab.clock)`,
    );
  }
});
