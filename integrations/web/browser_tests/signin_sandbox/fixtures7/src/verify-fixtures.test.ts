import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = process.cwd();
const mechanics = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/mechanics_551ed6c5.json'), 'utf8'),
);
const vocab = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/vocab_59afcabf.json'), 'utf8'),
);

test('sandbox-config.js and sandbox-kit.js match attached copies byte-for-byte', () => {
  const attachedCfg = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-config_0d72c2f6.js'),
  );
  const publicCfg = fs.readFileSync(path.join(ROOT, 'public/sandbox-config.js'));
  assert.equal(Buffer.compare(attachedCfg, publicCfg), 0);

  const attachedKit = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-kit_fe249d89.js'),
  );
  const publicKit = fs.readFileSync(path.join(ROOT, 'public/sandbox-kit.js'));
  assert.equal(Buffer.compare(attachedKit, publicKit), 0);
});

test('fixtures.json lists all six Batch 7 pages in exact mechanics.json order', () => {
  const expectedIds = mechanics.pages.map((p: { id: string }) => p.id);
  const pubList = JSON.parse(fs.readFileSync(path.join(ROOT, 'public/fixtures.json'), 'utf8'));
  assert.deepEqual(pubList, { fixtures: expectedIds });

  const distFixturesPath = path.join(ROOT, 'dist/fixtures.json');
  if (fs.existsSync(distFixturesPath)) {
    const distList = JSON.parse(fs.readFileSync(distFixturesPath, 'utf8'));
    assert.deepEqual(distList, { fixtures: expectedIds });
  }
});

test('every page fixture.json matches mechanics.json and vocab.json', () => {
  const validScreens = new Set<string>(vocab.screens);
  const validControls = new Set<string>(vocab.controls);
  const validFlowKeys = new Set<string>(vocab.flow_keys);
  const validAddresses = new Set<string>(vocab.addresses);
  const validStyles = new Set<string>(vocab.styles);

  for (const page of mechanics.pages) {
    const fixturePath = path.join(ROOT, 'public/f', page.id, 'fixture.json');
    assert.ok(fs.existsSync(fixturePath), `Missing ${fixturePath}`);
    const fix = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));

    assert.equal(fix.id, page.id);
    assert.equal(fix.kit, 2);
    assert.equal(fix.style, page.style);
    assert.ok(validStyles.has(fix.style));
    assert.deepEqual(fix.addresses, page.addresses);
    assert.equal(fix.start, page.start);

    const screenIds = new Set<string>(fix.flow.map((s: { id: string }) => s.id));
    assert.equal(fix.flow.length, page.screens.length);

    for (let i = 0; i < page.screens.length; i++) {
      const mScreen = page.screens[i];
      const fScreen = fix.flow[i];
      assert.equal(fScreen.id, mScreen.id);
      assert.equal(fScreen.type, mScreen.type);
      assert.ok(validScreens.has(fScreen.type), `Invalid screen type ${fScreen.type}`);
      assert.equal(fScreen.on, mScreen.on);
      assert.ok(validAddresses.has(fScreen.on));

      // Every transition in mechanics.json must exist in fixture.json flow
      for (const [k, v] of Object.entries(mScreen.next || {})) {
        assert.deepEqual(fScreen.next[k], v, `${page.id}.${mScreen.id}.next.${k}`);
      }

      // Every key and target in fixture.json flow must be valid
      for (const [k, v] of Object.entries(fScreen.next || {})) {
        const parts = k.split('+');
        for (const p of parts) {
          assert.ok(
            validControls.has(p) || validFlowKeys.has(p),
            `Invalid flow key ${k} in ${page.id}`,
          );
        }
        const targets = Array.isArray(v) ? v : [v];
        for (const t of targets) {
          assert.ok(screenIds.has(t as string), `Unknown target screen ${t} in ${page.id}`);
        }
      }
    }

    // Check every variant in mechanics.json has a human path in fixture.json
    for (const variantName of Object.keys(page.variants)) {
      assert.ok(
        variantName in fix.human,
        `Missing human path for ${page.id} variant ${variantName}`,
      );
      const entry = fix.human[variantName];
      const steps: string[] = Array.isArray(entry) ? entry : entry.steps;
      assert.ok(Array.isArray(steps) && steps.length > 0);
      assert.equal(steps[steps.length - 1], 'wait account');
    }

    const distFixturePath = path.join(ROOT, 'dist/f', page.id, 'fixture.json');
    if (fs.existsSync(distFixturePath)) {
      const distFix = JSON.parse(fs.readFileSync(distFixturePath, 'utf8'));
      assert.deepEqual(distFix, fix);
    }
  }
});

test('source and built HTML/code obey CARBON_BRIEF_V2 marks, script order, and bans', () => {
  const validScreens = new Set<string>(vocab.screens);
  const validControls = new Set<string>(vocab.controls);
  const validRoles = new Set<string>(vocab.roles);

  for (const page of mechanics.pages) {
    const pageDir = path.join(ROOT, 'f', page.id);
    const files = fs.readdirSync(pageDir).map((f) => path.join(pageDir, f));
    const combinedSource = files.map((f) => fs.readFileSync(f, 'utf8')).join('\n');

    const checkHtmlScriptOrder = (html: string, label: string) => {
      const scriptMatches = [...html.matchAll(/<script\b[^>]*>/gi)].map((m) => m[0]);
      assert.ok(scriptMatches.length >= 2, `${label}: expected at least 2 script tags`);
      assert.equal(
        scriptMatches[0],
        '<script src="/sandbox-config.js">',
        `${label}: first script must be /sandbox-config.js`,
      );
      assert.equal(
        scriptMatches[1],
        `<script src="/sandbox-kit.js" data-fixture="${page.id}">`,
        `${label}: second script must be /sandbox-kit.js with data-fixture`,
      );
      assert.ok(
        html.includes('<script src="/sandbox-config.js"></script>'),
        `${label}: /sandbox-config.js tag must be empty plain script`,
      );
      assert.ok(
        html.includes(`<script src="/sandbox-kit.js" data-fixture="${page.id}"></script>`),
        `${label}: /sandbox-kit.js tag must be empty plain script`,
      );
    };

    const srcHtml = fs.readFileSync(path.join(pageDir, 'index.html'), 'utf8');
    checkHtmlScriptOrder(srcHtml, `f/${page.id}/index.html`);

    const distHtmlPath = path.join(ROOT, 'dist/f', page.id, 'index.html');
    if (fs.existsSync(distHtmlPath)) {
      const distHtml = fs.readFileSync(distHtmlPath, 'utf8');
      checkHtmlScriptOrder(distHtml, `dist/f/${page.id}/index.html`);
    }

    // Validate all static marks in source against vocab.json
    for (const m of combinedSource.matchAll(/data-sandbox-screen="([^"]+)"/g)) {
      const [type, id] = m[1].split(':');
      assert.ok(validScreens.has(type), `${page.id}: invalid screen type ${type}`);
      assert.ok(id && id.length > 0, `${page.id}: missing screen id in ${m[1]}`);
    }
    for (const m of combinedSource.matchAll(/data-sandbox-control="([^"]+)"/g)) {
      assert.ok(validControls.has(m[1]), `${page.id}: invalid control ${m[1]}`);
    }
    for (const m of combinedSource.matchAll(/data-sandbox-role="([^"]+)"/g)) {
      const r = m[1];
      const ok =
        validRoles.has(r) ||
        (r.startsWith('label:') && validRoles.has(r.slice(6))) ||
        (r.startsWith('extra:') && vocab.extras.includes(r.slice(6)));
      assert.ok(ok, `${page.id}: invalid role ${r}`);
    }

    // Check required screens, controls, and roles from mechanics.json appear in source
    for (const scr of page.screens) {
      assert.ok(
        combinedSource.includes(`${scr.type}:${scr.id}`),
        `${page.id}: missing screen mark ${scr.type}:${scr.id}`,
      );
      for (const ctrl of scr.controls || []) {
        assert.ok(
          combinedSource.includes(`data-sandbox-control="${ctrl}"`),
          `${page.id}: missing control mark ${ctrl}`,
        );
      }
      for (const role of scr.roles || []) {
        assert.ok(
          combinedSource.includes(`data-sandbox-role="${role}"`),
          `${page.id}: missing role mark ${role}`,
        );
      }
    }

    // Forbidden APIs, secret literals, reading marks, external URLs, real brands
    const forbiddenPatterns: Array<[RegExp, string]> = [
      [/\[data-sandbox-/i, 'CSS selector reading data-sandbox mark'],
      [/getAttribute\(\s*['"]data-sandbox-/i, 'JS reading data-sandbox mark'],
      [/dataset\.sandbox/i, 'JS reading dataset.sandbox'],
      [/\blocalStorage\b/, 'localStorage usage'],
      [/\bsessionStorage\b/, 'sessionStorage usage'],
      [/\bindexedDB\b/, 'indexedDB usage'],
      [/document\.cookie/, 'document.cookie usage'],
      [/\bfetch\s*\(/, 'fetch() usage'],
      [/\bXMLHttpRequest\b/, 'XMLHttpRequest usage'],
      [/\bsetTimeout\s*\(/, 'setTimeout usage'],
      [/\bsetInterval\s*\(/, 'setInterval usage'],
      [/https?:\/\//i, 'external URL literal'],
      [/owner@example\.test/i, 'hardcoded user secret'],
      [/Preview-Only-1!/, 'hardcoded password secret'],
      [/\b(mychart|epic|cerner|athenahealth|healow|followmyhealth|kaiser|mayo)\b/i, 'real healthcare brand'],
      [/\b(ai assistant|llm|language model|chatgpt|gemini|claude)\b/i, 'AI assistant text'],
    ];

    for (const [re, reason] of forbiddenPatterns) {
      assert.equal(
        re.test(combinedSource),
        false,
        `${page.id} failed forbidden pattern check: ${reason}`,
      );
    }
  }

  const distAssetsDir = path.join(ROOT, 'dist/assets');
  if (fs.existsSync(distAssetsDir)) {
    const assetFiles = fs.readdirSync(distAssetsDir).filter((f) => f.endsWith('.js'));
    for (const file of assetFiles) {
      assert.equal(
        file.includes('jsx-dev-runtime'),
        false,
        `Unexpected dev runtime bundle in dist/assets: ${file}`,
      );
      const code = fs.readFileSync(path.join(distAssetsDir, file), 'utf8');
      assert.equal(
        code.includes('__VUE_DEVTOOLS_HOOK_REPLAY__'),
        false,
        `Unexpected Vue devtools 3s replay timer in ${file}`,
      );
    }
  }
});
