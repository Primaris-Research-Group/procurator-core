import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  buildSaveErrorMessage,
  formatDollars,
  formatUtcDate,
  formatWholeDollars,
  orderedOptionLabels,
  reviewAddErrorMessage,
  reviewStatusLabel,
  sortBuildsNewestFirst,
  starAccessibleName,
} from './formatters';

const ROOT = process.cwd();

test('formatters produce deterministic output', () => {
  const anchor = Date.UTC(2026, 10, 29, 12, 0, 0);
  assert.equal(formatUtcDate(Date.UTC(2026, 10, 29)), 'Nov 29, 2026');
  assert.equal(formatUtcDate(-60 * 864e5, anchor), 'Sep 30, 2026');
  assert.equal(formatDollars(42.5), '$42.50');
  assert.equal(formatWholeDollars(31500), '$31,500');
  assert.equal(reviewStatusLabel('pending'), 'Pending moderation');
  assert.equal(reviewStatusLabel('published'), 'Published');
  assert.equal(starAccessibleName(1), '1 star');
  assert.equal(starAccessibleName(4), '4 stars');
  assert.equal(reviewAddErrorMessage('stars_needed'), 'Choose a rating.');
  assert.equal(
    reviewAddErrorMessage('empty'),
    'Fill in the title and the review.',
  );
  assert.match(buildSaveErrorMessage('not_offered_here'), /not offered/i);
  assert.match(buildSaveErrorMessage('zip_needed'), /five-digit ZIP/i);
});

test('sortBuildsNewestFirst and orderedOptionLabels preserve site rules', () => {
  const builds = [
    {id: 'seed1', at: -86400000},
    {id: 'seed2', at: -172800000},
    {id: 'new1', at: 1700000000000},
  ];
  assert.deepEqual(
    sortBuildsNewestFirst(builds).map((b) => b.id),
    ['new1', 'seed1', 'seed2'],
  );

  const canonical = [
    {id: 'o_z', label: 'Tow package'},
    {id: 'o_a', label: 'Roof rails'},
    {id: 'o_m', label: 'Heated seats'},
  ];
  // Stored build option IDs are sorted alphabetically by the site, but must be displayed in canonical options order
  assert.deepEqual(orderedOptionLabels(['o_a', 'o_z'], canonical), [
    'Tow package',
    'Roof rails',
  ]);
});

test('public lab-config.js and lab-kit.js are byte-for-byte identical to attachments', () => {
  const cfgAttached = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-config_24315702.js'),
  );
  const cfgPublic = fs.readFileSync(path.join(ROOT, 'public/lab-config.js'));
  assert.equal(Buffer.compare(cfgAttached, cfgPublic), 0);

  const kitAttached = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-kit_0068d0e5.js'),
  );
  const kitPublic = fs.readFileSync(path.join(ROOT, 'public/lab-kit.js'));
  assert.equal(Buffer.compare(kitAttached, kitPublic), 0);
});

test('all four fixture.json files match pages.json and vocab.json', () => {
  const vocab = JSON.parse(
    fs.readFileSync(
      path.join(ROOT, 'public/assets/aistudio/vocab_0c261557.json'),
      'utf8',
    ),
  );
  const pagesSpec = JSON.parse(
    fs.readFileSync(
      path.join(ROOT, 'public/assets/aistudio/pages_6279c65b.json'),
      'utf8',
    ),
  );

  const validControls = new Set([
    ...vocab.controls,
    'auto',
    'clock',
    'key',
  ]);
  const validSteps = new Set(vocab.steps);

  for (const page of pagesSpec.pages) {
    const fixturePath = path.join(ROOT, 'f', page.id, 'fixture.json');
    assert.ok(fs.existsSync(fixturePath), `Missing ${fixturePath}`);
    const fixture = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));

    assert.equal(fixture.id, page.id);
    assert.equal(fixture.kit, 3);
    assert.equal(fixture.style, page.style);
    assert.equal(fixture.start, `A:/f/${page.id}/`);

    const specScreenIds = page.screens.map((s: {id: string}) => s.id);
    const fixtureScreenIds = fixture.screens.map((s: {id: string}) => s.id);
    assert.deepEqual(fixtureScreenIds, specScreenIds);

    const screenSet = new Set(specScreenIds);
    for (const scr of fixture.screens) {
      for (const [ctrl, targets] of Object.entries(scr.next)) {
        assert.ok(
          validControls.has(ctrl),
          `${page.id}: invalid control '${ctrl}' in screen '${scr.id}'`,
        );
        for (const t of targets as string[]) {
          assert.ok(
            screenSet.has(t),
            `${page.id}: unknown target screen '${t}' from '${scr.id}.${ctrl}'`,
          );
        }
      }
    }

    for (const [pathName, pathSpec] of Object.entries<any>(page.paths)) {
      assert.ok(fixture.human[pathName], `${page.id}: missing human.${pathName}`);
      for (const variantName of pathSpec.variants) {
        const entry = fixture.human[pathName][variantName];
        assert.ok(
          entry,
          `${page.id}: missing human.${pathName}.${variantName}`,
        );
        assert.ok(Array.isArray(entry.steps) && entry.steps.length > 0);
        for (const step of entry.steps) {
          const verb = String(step).split(' ')[0];
          assert.ok(
            validSteps.has(verb),
            `${page.id}: invalid step verb '${verb}' in '${step}'`,
          );
        }
        assert.ok(
          screenSet.has(entry.ends),
          `${page.id}: invalid ends '${entry.ends}'`,
        );
      }
    }
  }
});

test('source fixture files obey CARBON_BRIEF_V3 static rules', () => {
  const ids = ['c53-rentals', 'c54-reviews', 'c55-comments', 'c56-configurator'];
  for (const id of ids) {
    const dir = path.join(ROOT, 'f', id);
    const html = fs.readFileSync(path.join(dir, 'index.html'), 'utf8');

    const cfgIdx = html.indexOf('<script src="/lab-config.js"></script>');
    const kitIdx = html.indexOf(
      `<script src="/lab-kit.js" data-fixture="${id}"></script>`,
    );
    assert.ok(cfgIdx >= 0, `${id}: missing /lab-config.js tag`);
    assert.ok(kitIdx > cfgIdx, `${id}: /lab-kit.js must follow /lab-config.js`);

    const files = fs.readdirSync(dir).filter((f) => /\.(html|ts|tsx|css)$/.test(f));
    let combined = '';
    for (const f of files) {
      const content = fs.readFileSync(path.join(dir, f), 'utf8');
      combined += '\n' + content;

      // Never read a kit mark in own styles or logic
      assert.ok(
        !/\[data-lab-/.test(content),
        `${id}/${f}: must not select [data-lab-*] in CSS or JS`,
      );
      assert.ok(
        !/dataset\.lab/.test(content),
        `${id}/${f}: must not read dataset.lab*`,
      );
      assert.ok(
        !/getAttribute\(\s*['"]data-lab-/.test(content),
        `${id}/${f}: must not read getAttribute('data-lab-*')`,
      );

      // Forbidden browser APIs
      assert.ok(!/\blocalStorage\b/.test(content), `${id}/${f}: localStorage`);
      assert.ok(!/\bsessionStorage\b/.test(content), `${id}/${f}: sessionStorage`);
      assert.ok(!/\bindexedDB\b/.test(content), `${id}/${f}: indexedDB`);
      assert.ok(!/\bfetch\s*\(/.test(content), `${id}/${f}: fetch()`);
      assert.ok(!/\bXMLHttpRequest\b/.test(content), `${id}/${f}: XMLHttpRequest`);
      assert.ok(!/\bwindow\.confirm\b|\bconfirm\s*\(/.test(content), `${id}/${f}: confirm()`);
      assert.ok(!/\bwindow\.alert\b|\balert\s*\(/.test(content), `${id}/${f}: alert()`);
    }

    assert.ok(
      combined.includes(
        'Test fixture. Invented company, invented people. Nothing here is real.',
      ),
      `${id}: missing exact test fixture banner`,
    );
  }
});

test('built dist/ directory contains valid fixtures.json, index.html, and fixture.json for batch 4', () => {
  const distDir = path.join(ROOT, 'dist');
  if (!fs.existsSync(distDir)) return;

  const fixturesManifest = JSON.parse(
    fs.readFileSync(path.join(distDir, 'fixtures.json'), 'utf8'),
  );
  assert.deepEqual(fixturesManifest, {
    fixtures: ['c53-rentals', 'c54-reviews', 'c55-comments', 'c56-configurator'],
  });

  // Attached prompt/spec docs must not leak into dist/
  assert.equal(fs.existsSync(path.join(distDir, 'assets/aistudio')), false);

  for (const id of fixturesManifest.fixtures) {
    const builtHtmlPath = path.join(distDir, 'f', id, 'index.html');
    const builtFixturePath = path.join(distDir, 'f', id, 'fixture.json');
    assert.ok(fs.existsSync(builtHtmlPath), `Missing ${builtHtmlPath}`);
    assert.ok(fs.existsSync(builtFixturePath), `Missing ${builtFixturePath}`);

    const html = fs.readFileSync(builtHtmlPath, 'utf8');
    const cfgIdx = html.indexOf('<script src="/lab-config.js"></script>');
    const kitIdx = html.indexOf(
      `<script src="/lab-kit.js" data-fixture="${id}"></script>`,
    );
    const modIdx = html.indexOf('<script type="module"');
    assert.ok(cfgIdx >= 0, `dist ${id}: missing /lab-config.js`);
    assert.ok(kitIdx > cfgIdx, `dist ${id}: /lab-kit.js must follow /lab-config.js`);
    if (modIdx >= 0) {
      assert.ok(
        modIdx > kitIdx,
        `dist ${id}: module script must come after /lab-kit.js`,
      );
    }
  }
});
