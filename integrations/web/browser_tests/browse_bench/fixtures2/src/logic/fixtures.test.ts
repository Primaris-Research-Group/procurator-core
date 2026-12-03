import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  BATCH_2_FIXTURES,
  c12RefusalMessage,
  c14RefusalMessage,
  c15RefusalMessage,
  c44RefusalMessage,
  computeHoldTotal,
  DepartureRow,
  formatDoneSummary,
  formatMoney,
  formatRoleLabel,
  isSectionAutosave,
  parseC13Route,
  parseC14Route,
  parseC15View,
  parseC52View,
  visibleSortedDepartures,
} from './fixturesLogic';

const ROOT = process.cwd();

test('formatMoney formats USD amounts with commas and two decimals', () => {
  assert.equal(formatMoney(0), '$0.00');
  assert.equal(formatMoney(19.5), '$19.50');
  assert.equal(formatMoney(1204.5), '$1,204.50');
});

test('c44 helpers map refusal reasons and autosave sections accurately', () => {
  assert.equal(c44RefusalMessage('city_mismatch'), 'The city does not match the postcode.');
  assert.equal(c44RefusalMessage('bad_phone'), 'Enter the phone number as 000-000-0000.');
  assert.equal(c44RefusalMessage('unknown_postcode'), 'We do not know this postcode.');
  assert.equal(c44RefusalMessage('empty'), 'Fill in every box.');
  assert.equal(isSectionAutosave(['contact', 'emergency'], 'emergency'), true);
  assert.equal(isSectionAutosave(['contact', 'emergency'], 'address'), false);
  assert.equal(isSectionAutosave(null, 'contact'), false);
});

test('c12 helpers filter chunks, re-sort chronologically, and compute hold totals', () => {
  const sample: DepartureRow[] = [
    { id: 'd1', time: '09:20', to: 'Dunmore', via: 'Wick End', platform: 2, fare: 14.5, seats: 10, chunk: 0 },
    { id: 'd2', time: '07:05', to: 'Birch Halt', via: 'Sedge Lake', platform: 1, fare: 11.5, seats: 8, chunk: 1 },
    { id: 'd3', time: '08:35', to: 'Cedar Quay', via: 'Tarn Bridge', platform: 4, fare: 22.5, seats: 0, chunk: 2 },
  ];
  assert.deepEqual(
    visibleSortedDepartures(sample, 0).map((d) => d.id),
    ['d1']
  );
  assert.deepEqual(
    visibleSortedDepartures(sample, 1).map((d) => d.id),
    ['d2', 'd1']
  );
  assert.deepEqual(
    visibleSortedDepartures(sample, 2).map((d) => d.id),
    ['d2', 'd3', 'd1']
  );
  assert.equal(computeHoldTotal(14.5, 3), 43.5);
  assert.equal(c12RefusalMessage('sold_out'), 'That departure is sold out.');
  assert.equal(c12RefusalMessage('seats_1_to_4'), 'Choose 1 to 4 seats.');
});

test('c13 route parser and done counter handle home and workspace boards', () => {
  assert.deepEqual(parseC13Route('/f/c13-workspace/'), { screen: 'home' });
  assert.deepEqual(parseC13Route('/f/c13-workspace/board/ws_abc123'), {
    screen: 'board',
    workspaceId: 'ws_abc123',
  });
  assert.equal(
    formatDoneSummary([{ done: false }, { done: true }, { done: true }]),
    '2 of 3 done'
  );
});

test('c14 route parser and member refusal messages match spec', () => {
  assert.deepEqual(parseC14Route('/f/c14-orgs/'), { screen: 'chooser' });
  assert.deepEqual(parseC14Route('/f/c14-orgs/news'), { screen: 'news' });
  assert.deepEqual(parseC14Route('/f/c14-orgs/console/org_99'), {
    screen: 'console',
    orgId: 'org_99',
  });
  assert.equal(formatRoleLabel('editor'), 'Editor');
  assert.equal(formatRoleLabel('viewer'), 'Viewer');
  assert.equal(
    c14RefusalMessage('already_member', 'Morgan Reyes'),
    'Morgan Reyes is already a member.'
  );
  assert.equal(c14RefusalMessage('role_needed', 'Morgan Reyes'), 'Choose a role.');
  assert.equal(c14RefusalMessage('empty', ''), 'Enter a name.');
});

test('c15 and c52 frame path parsers resolve top pages and frame views', () => {
  assert.equal(parseC15View('/f/c15-checkout/'), 'shop');
  assert.equal(parseC15View('/f/c15-checkout/address'), 'address');
  assert.equal(parseC15View('/f/c15-checkout/payment'), 'payment');
  assert.equal(c15RefusalMessage('address_needed'), 'Choose a delivery address.');
  assert.equal(c15RefusalMessage('payment_incomplete'), 'Complete the payment details.');

  assert.deepEqual(parseC52View('/f/c52-frames/'), { kind: 'desk' });
  assert.deepEqual(parseC52View('/f/c52-frames/customer'), { kind: 'customer' });
  assert.deepEqual(parseC52View('/f/c52-frames/kb'), { kind: 'kb' });
  assert.deepEqual(parseC52View('/f/c52-frames/article/kb_77'), {
    kind: 'article',
    articleId: 'kb_77',
  });
});

test('kit files, fixture.json files, and source pages satisfy CARBON_BRIEF_V3 rules', () => {
  const origConfig = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-config_8d202894.js')
  );
  const pubConfig = fs.readFileSync(path.join(ROOT, 'public/lab-config.js'));
  assert.equal(Buffer.compare(origConfig, pubConfig), 0, 'public/lab-config.js must match attachment');

  const origKit = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/lab-kit_9057180e.js')
  );
  const pubKit = fs.readFileSync(path.join(ROOT, 'public/lab-kit.js'));
  assert.equal(Buffer.compare(origKit, pubKit), 0, 'public/lab-kit.js must match attachment');

  const vocab = JSON.parse(
    fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/vocab_4e934da0.json'), 'utf8')
  );
  const pagesSpec = JSON.parse(
    fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/pages_09f674c9.json'), 'utf8')
  );

  assert.deepEqual(
    pagesSpec.pages.map((p: { id: string }) => p.id),
    [...BATCH_2_FIXTURES]
  );

  for (const spec of pagesSpec.pages) {
    const id: string = spec.id;
    const htmlPath = path.join(ROOT, 'f', id, 'index.html');
    const fixtureJsonPath = path.join(ROOT, 'f', id, 'fixture.json');
    assert.ok(fs.existsSync(htmlPath), `Missing ${htmlPath}`);
    assert.ok(fs.existsSync(fixtureJsonPath), `Missing ${fixtureJsonPath}`);

    const html = fs.readFileSync(htmlPath, 'utf8');
    assert.ok(
      html.includes('Test fixture. Invented company, invented people. Nothing here is real.'),
      `${id} must show exact test banner`
    );

    const scriptTags = [...html.matchAll(/<script\b[^>]*>/gi)].map((m) => m[0]);
    assert.ok(scriptTags.length >= 2, `${id} must have at least two script tags`);
    assert.equal(scriptTags[0], '<script src="/lab-config.js">');
    assert.equal(scriptTags[1], `<script src="/lab-kit.js" data-fixture="${id}">`);

    // Ensure no CSS selector reads data-lab-*
    const styleBlocks = [...html.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style>/gi)].map((m) => m[1]);
    for (const css of styleBlocks) {
      assert.ok(!css.includes('data-lab-'), `${id} CSS must not style by data-lab-* marks`);
    }

    if (id === 'c15-checkout') {
      assert.ok(!/card/i.test(html), 'c15-checkout must not mention card anywhere');
    }

    const fj = JSON.parse(fs.readFileSync(fixtureJsonPath, 'utf8'));
    assert.equal(fj.id, id);
    assert.equal(fj.kit, 3);
    assert.equal(fj.style, spec.style);
    assert.deepEqual(fj.sites, Object.keys(spec.sites));
    assert.equal(fj.start, `A:/f/${id}/`);

    const specScreenIds = spec.screens.map((s: { id: string }) => s.id);
    const fjScreenIds = fj.screens.map((s: { id: string }) => s.id);
    assert.deepEqual(fjScreenIds, specScreenIds, `${id} screen ids must match pages.json`);

    for (const scr of fj.screens) {
      for (const [ctrl, targets] of Object.entries(scr.next || {})) {
        assert.ok(
          vocab.controls.includes(ctrl) || ['auto', 'clock', 'key'].includes(ctrl),
          `${id} invalid next trigger: ${ctrl}`
        );
        for (const t of targets as string[]) {
          assert.ok(specScreenIds.includes(t), `${id} unknown target screen ${t}`);
        }
      }
    }

    for (const [pathKey, pathSpec] of Object.entries<any>(spec.paths)) {
      assert.ok(fj.human[pathKey], `${id} missing human path ${pathKey}`);
      for (const variant of pathSpec.variants) {
        const entry = fj.human[pathKey][variant];
        assert.ok(entry, `${id} missing human ${pathKey}.${variant}`);
        assert.equal(entry.ends, pathSpec.ends, `${id} ${pathKey}.${variant} ends mismatch`);
        assert.deepEqual(entry.writes, pathSpec.writes, `${id} ${pathKey}.${variant} writes mismatch`);
        assert.ok(Array.isArray(entry.steps) && entry.steps.length > 0);
        if (specScreenIds.length === 1) {
          assert.equal(
            entry.steps[0],
            `wait ${specScreenIds[0]}`,
            `${id} single-screen fixture must start with wait ${specScreenIds[0]}`
          );
        }
        for (const step of entry.steps as string[]) {
          const verb = step.split(' ')[0];
          assert.ok(vocab.steps.includes(verb), `${id} invalid step verb: ${verb} in "${step}"`);
        }
      }
    }
  }

  // If dist exists, verify built output layout as well
  const distDir = path.join(ROOT, 'dist');
  if (fs.existsSync(distDir)) {
    const distFixtures = JSON.parse(
      fs.readFileSync(path.join(distDir, 'fixtures.json'), 'utf8')
    );
    assert.deepEqual(distFixtures, { fixtures: [...BATCH_2_FIXTURES] });
    for (const id of BATCH_2_FIXTURES) {
      const builtHtml = fs.readFileSync(path.join(distDir, 'f', id, 'index.html'), 'utf8');
      const tags = [...builtHtml.matchAll(/<script\b[^>]*>/gi)].map((m) => m[0]);
      assert.equal(tags[0], '<script src="/lab-config.js">', `Built ${id} first script tag`);
      assert.equal(
        tags[1],
        `<script src="/lab-kit.js" data-fixture="${id}">`,
        `Built ${id} second script tag`
      );
      assert.ok(fs.existsSync(path.join(distDir, 'f', id, 'fixture.json')));
    }
  }
});
