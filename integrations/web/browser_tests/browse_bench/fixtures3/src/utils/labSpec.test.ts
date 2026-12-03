import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  formatDateOnlyUtc,
  formatFileSize,
  formatIsoDateLong,
  formatTimestampUtc,
  parseC45Path,
  shortenFileName,
} from './fixtureHelpers';

const ROOT = process.cwd();

test('shortenFileName matches spec truncation example without extension', () => {
  const full =
    '2027-april-lease-agreement-harbor-view-apartments-unit-4b-signed-final.pdf';
  assert.equal(shortenFileName(full, 28), '2027-april-lease-agreement-h...');
  assert.equal(
    shortenFileName('drivers-license-front-and-back-scan-2027-jordan-avery.pdf', 28),
    'drivers-license-front-and-ba...'
  );
  assert.equal(shortenFileName('short-doc.pdf', 28), 'short-doc...');
});

test('date and size helpers are deterministic in UTC', () => {
  assert.equal(formatIsoDateLong('2026-03-01'), 'March 1, 2026');
  assert.equal(formatFileSize(512), '512 B');
  assert.equal(formatFileSize(120 * 1024), '120 KB');
  const ts = Date.UTC(2027, 2, 15, 14, 5, 0);
  assert.equal(formatDateOnlyUtc(ts), 'Mar 15, 2027');
  assert.equal(formatTimestampUtc(ts), 'Mar 15, 2027, 2:05 PM');
});

test('parseC45Path distinguishes webmail and court portal subroutes', () => {
  assert.deepEqual(parseC45Path('/f/c45-case-filing/'), {
    site: 'mail',
    screen: 'inbox',
  });
  assert.deepEqual(parseC45Path('/f/c45-case-filing/message/m_1234'), {
    site: 'mail',
    screen: 'message',
    messageId: 'm_1234',
  });
  assert.deepEqual(parseC45Path('/f/c45-case-filing/court/'), {
    site: 'court',
    screen: 'portal',
  });
  assert.deepEqual(parseC45Path('/f/c45-case-filing/court/case/27-CV-0412'), {
    site: 'court',
    screen: 'case',
    caseNumber: '27-CV-0412',
  });
});

test('public/lab-config.js and public/lab-kit.js are byte-identical to attached files', () => {
  const attachedConfig = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-config_d035bc5a.js')
  );
  const pubConfig = fs.readFileSync(path.join(ROOT, 'public/lab-config.js'));
  assert.equal(Buffer.compare(attachedConfig, pubConfig), 0);

  const attachedKit = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-kit_9057180e.js')
  );
  const pubKit = fs.readFileSync(path.join(ROOT, 'public/lab-kit.js'));
  assert.equal(Buffer.compare(attachedKit, pubKit), 0);
});

test('every fixture.json and source file conforms to pages.json, vocab.json, and CARBON_BRIEF_V3', () => {
  const pagesSpec = JSON.parse(
    fs.readFileSync(
      path.join(ROOT, 'public/assets/aistudio/pages_798d3caa.json'),
      'utf8'
    )
  );
  const vocab = JSON.parse(
    fs.readFileSync(
      path.join(ROOT, 'public/assets/aistudio/vocab_4e934da0.json'),
      'utf8'
    )
  );
  const validControls = new Set<string>(vocab.controls);
  const validTriggers = new Set<string>([...vocab.controls, 'auto', 'clock', 'key']);
  const validSteps = new Set<string>(vocab.steps);
  const requiredBanner =
    'Test fixture. Invented company, invented people. Nothing here is real.';

  for (const page of pagesSpec.pages) {
    const id: string = page.id;
    const htmlPath = path.join(ROOT, 'f', id, 'index.html');
    const fixPath = path.join(ROOT, 'f', id, 'fixture.json');
    assert.ok(fs.existsSync(htmlPath), `Missing ${htmlPath}`);
    assert.ok(fs.existsSync(fixPath), `Missing ${fixPath}`);

    const html = fs.readFileSync(htmlPath, 'utf8');
    const scriptMatches = [...html.matchAll(/<script\b[^>]*>/g)].map((m) => m[0]);
    assert.ok(scriptMatches.length >= 2, `${id}: must have at least 2 script tags`);
    assert.equal(
      scriptMatches[0],
      '<script src="/lab-config.js">',
      `${id}: first script tag must be /lab-config.js`
    );
    assert.equal(
      scriptMatches[1],
      `<script src="/lab-kit.js" data-fixture="${id}">`,
      `${id}: second script tag must be /lab-kit.js with data-fixture`
    );
    assert.ok(
      html.includes('<script src="/lab-config.js"></script>'),
      `${id}: /lab-config.js tag must be closed`
    );
    assert.ok(
      html.includes(`<script src="/lab-kit.js" data-fixture="${id}"></script>`),
      `${id}: /lab-kit.js tag must be closed`
    );

    const fixtureSources = [html];
    const srcDir = path.join(ROOT, 'src/fixtures', id);
    if (fs.existsSync(srcDir)) {
      for (const entry of fs.readdirSync(srcDir)) {
        fixtureSources.push(fs.readFileSync(path.join(srcDir, entry), 'utf8'));
      }
    }
    const combinedSource = fixtureSources.join('\n');
    assert.ok(
      combinedSource.includes(requiredBanner),
      `${id}: must include exact test fixture banner`
    );

    const forbiddenPatterns: Array<[RegExp, string]> = [
      [/\blocalStorage\b/, 'localStorage'],
      [/\bsessionStorage\b/, 'sessionStorage'],
      [/\bindexedDB\b/, 'indexedDB'],
      [/\bserviceWorker\b/, 'serviceWorker'],
      [/\bXMLHttpRequest\b/, 'XMLHttpRequest'],
      [/\bsendBeacon\b/, 'sendBeacon'],
      [/\bWebSocket\b/, 'WebSocket'],
      [/\bEventSource\b/, 'EventSource'],
      [/\bsetTimeout\s*\(/, 'setTimeout'],
      [/\bsetInterval\s*\(/, 'setInterval'],
      [/document\.cookie/, 'document.cookie'],
      [/https?:\/\//, 'external URL'],
      [/\blocalhost\b/, 'localhost'],
      [/\[data-lab-/, 'CSS/DOM selector reading data-lab-*'],
      [/getAttribute\(\s*['"]data-lab-/, 'getAttribute reading data-lab-*'],
      [/dataset\.lab/, 'dataset reading data-lab-*'],
    ];

    for (const [regex, name] of forbiddenPatterns) {
      assert.equal(
        regex.test(combinedSource),
        false,
        `${id}: forbidden usage of ${name}`
      );
    }

    const fix = JSON.parse(fs.readFileSync(fixPath, 'utf8'));
    assert.equal(fix.id, id);
    assert.equal(fix.kit, 3);
    assert.equal(fix.style, page.style);
    assert.deepEqual(fix.sites, Object.keys(page.sites));
    assert.equal(fix.start, `A:/f/${id}/`);

    const specScreenIds = page.screens.map((s: { id: string }) => s.id);
    const fixScreenIds = fix.screens.map((s: { id: string }) => s.id);
    assert.deepEqual(fixScreenIds, specScreenIds, `${id}: screens mismatch`);

    const screenIdSet = new Set<string>(specScreenIds);
    for (const s of fix.screens) {
      for (const [trigger, targets] of Object.entries(s.next || {})) {
        assert.ok(
          validTriggers.has(trigger),
          `${id}: invalid screen trigger "${trigger}"`
        );
        for (const t of targets as string[]) {
          assert.ok(
            screenIdSet.has(t),
            `${id}: unknown target screen "${t}"`
          );
        }
      }
    }

    for (const [pathName, pathSpec] of Object.entries(page.paths) as Array<
      [string, { variants: string[]; writes: Record<string, number>; opens?: string[]; ends: string }]
    >) {
      assert.ok(fix.human[pathName], `${id}: missing human path ${pathName}`);
      for (const variant of pathSpec.variants) {
        const hv = fix.human[pathName][variant];
        assert.ok(hv, `${id}: missing variant ${variant} in path ${pathName}`);
        assert.equal(hv.ends, pathSpec.ends, `${id} ${pathName}.${variant}: ends mismatch`);
        assert.deepEqual(
          hv.writes,
          pathSpec.writes,
          `${id} ${pathName}.${variant}: writes mismatch`
        );
        if (pathSpec.opens) {
          assert.deepEqual(
            hv.opens,
            pathSpec.opens,
            `${id} ${pathName}.${variant}: opens mismatch`
          );
        }
        assert.ok(Array.isArray(hv.steps) && hv.steps.length > 0);
        for (const step of hv.steps as string[]) {
          const verb = step.split(/\s+/)[0];
          assert.ok(
            validSteps.has(verb),
            `${id} ${pathName}.${variant}: invalid step verb "${verb}" in "${step}"`
          );
          if (verb === 'press') {
            const ctrl = step.split(/\s+/)[1];
            assert.ok(
              validControls.has(ctrl),
              `${id} ${pathName}.${variant}: invalid control "${ctrl}" in "${step}"`
            );
          }
        }
      }
    }
  }
});

test('dist output (when built) contains clean bundles and valid manifest', () => {
  const distDir = path.join(ROOT, 'dist');
  if (!fs.existsSync(distDir)) return;

  const manifestPath = path.join(distDir, 'fixtures.json');
  assert.ok(fs.existsSync(manifestPath), 'Missing dist/fixtures.json');
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  assert.deepEqual(manifest.fixtures, [
    'c04-civic-forms',
    'c22-attachments',
    'c24-upload-recovery',
    'c45-case-filing',
    'c26-handbook',
    'c23-drop-tray',
  ]);

  assert.equal(
    fs.existsSync(path.join(distDir, 'assets', 'aistudio')),
    false,
    'dist/assets/aistudio should not be shipped in dist'
  );

  for (const id of manifest.fixtures as string[]) {
    const distHtml = fs.readFileSync(path.join(distDir, 'f', id, 'index.html'), 'utf8');
    const tags = [...distHtml.matchAll(/<script\b[^>]*>/g)].map((m) => m[0]);
    assert.equal(tags[0], '<script src="/lab-config.js">');
    assert.equal(tags[1], `<script src="/lab-kit.js" data-fixture="${id}">`);
    assert.ok(fs.existsSync(path.join(distDir, 'f', id, 'fixture.json')));
  }

  const assetsDir = path.join(distDir, 'assets');
  if (fs.existsSync(assetsDir)) {
    for (const file of fs.readdirSync(assetsDir)) {
      if (!file.endsWith('.js')) continue;
      const content = fs.readFileSync(path.join(assetsDir, file), 'utf8');
      assert.equal(/XMLHttpRequest/.test(content), false, `${file} contains XMLHttpRequest`);
      assert.equal(/\bfetch\(/.test(content), false, `${file} contains fetch(`);
      assert.equal(/localStorage/.test(content), false, `${file} contains localStorage`);
    }
  }
});

