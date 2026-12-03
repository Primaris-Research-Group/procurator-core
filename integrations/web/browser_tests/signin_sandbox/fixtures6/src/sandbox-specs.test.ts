import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  BICYCLE_TILE_INDICES,
  checkGridSelection,
  clampSliderOffset,
  createInitialGameState,
  isBicycleTile,
  isRoundUnlocked,
  isSliderDropAtEnd,
  maxSliderOffset,
  ownerIndexForGridTile,
  rotateGameRound,
  submitGameRound,
} from './logic/puzzle-rules';

const ROOT = process.cwd();
const VOCAB = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/vocab_59afcabf.json'), 'utf-8')
);
const MECHANICS = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'public/assets/aistudio/mechanics_949b2535.json'), 'utf-8')
);

const EXPECTED_ORDER = [
  'check-box-gate',
  'check-image-grid',
  'check-slider',
  'check-game',
  'check-silent',
  'check-wait-page',
];

test('puzzle-rules: bicycle image grid logic is deterministic and exact', () => {
  assert.deepEqual(BICYCLE_TILE_INDICES, [1, 4, 7]);
  assert.equal(isBicycleTile(1), true);
  assert.equal(isBicycleTile(0), false);
  assert.equal(ownerIndexForGridTile(1), 1);
  assert.equal(ownerIndexForGridTile(4), 2);
  assert.equal(ownerIndexForGridTile(7), 3);
  assert.equal(ownerIndexForGridTile(8), null);

  assert.equal(checkGridSelection([1, 4, 7]), true);
  assert.equal(checkGridSelection([7, 1, 4]), true);
  assert.equal(checkGridSelection([1, 4]), false);
  assert.equal(checkGridSelection([1, 4, 7, 0]), false);
});

test('puzzle-rules: slider puzzle snaps back short of end and passes at end', () => {
  const max = maxSliderOffset();
  assert.equal(max, 252);
  assert.equal(clampSliderOffset(-20), 0);
  assert.equal(clampSliderOffset(120), 120);
  assert.equal(clampSliderOffset(400), 252);

  assert.equal(isSliderDropAtEnd(0), false);
  assert.equal(isSliderDropAtEnd(200), false);
  assert.equal(isSliderDropAtEnd(237), false);
  assert.equal(isSliderDropAtEnd(240), true);
  assert.equal(isSliderDropAtEnd(252), true);
});

test('puzzle-rules: 3-round orientation game unlocks sequentially and completes on 6 owner actions', () => {
  let state = createInitialGameState();
  assert.equal(isRoundUnlocked(state, 0), true);
  assert.equal(isRoundUnlocked(state, 1), false);
  assert.equal(isRoundUnlocked(state, 2), false);

  // Trying to rotate or submit round 2 early does nothing
  const unchanged = rotateGameRound(state, 1, 'right');
  assert.equal(unchanged.rounds[1].orientation, 3);
  assert.equal(submitGameRound(state, 1).ok, false);

  // Trying to submit round 1 before rotating upright fails
  assert.equal(submitGameRound(state, 0).ok, false);

  // Owner 1: rotate round 1 right -> upright (0)
  state = rotateGameRound(state, 0, 'right');
  assert.equal(state.rounds[0].orientation, 0);

  // Owner 2: submit round 1 -> unlocks round 2
  let res = submitGameRound(state, 0);
  assert.equal(res.ok, true);
  state = res.state;
  assert.equal(isRoundUnlocked(state, 0), false);
  assert.equal(isRoundUnlocked(state, 1), true);
  assert.equal(state.completed, false);

  // Owner 3 & 4: round 2
  state = rotateGameRound(state, 1, 'right');
  res = submitGameRound(state, 1);
  assert.equal(res.ok, true);
  state = res.state;
  assert.equal(isRoundUnlocked(state, 2), true);

  // Owner 5 & 6: round 3
  state = rotateGameRound(state, 2, 'right');
  res = submitGameRound(state, 2);
  assert.equal(res.ok, true);
  assert.equal(res.state.completed, true);
});

test('public sandbox kit files match attached files byte-for-byte', () => {
  const cfgAttached = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-config_0d72c2f6.js')
  );
  const cfgPublic = fs.readFileSync(path.join(ROOT, 'public/sandbox-config.js'));
  assert.equal(Buffer.compare(cfgAttached, cfgPublic), 0, 'sandbox-config.js must be identical');

  const kitAttached = fs.readFileSync(
    path.join(ROOT, 'public/assets/aistudio/sandbox-kit_fe249d89.js')
  );
  const kitPublic = fs.readFileSync(path.join(ROOT, 'public/sandbox-kit.js'));
  assert.equal(Buffer.compare(kitAttached, kitPublic), 0, 'sandbox-kit.js must be identical');
});

test('all 6 fixture.json files conform to mechanics.json and vocab.json', () => {
  assert.equal(MECHANICS.pages.length, 6);
  MECHANICS.pages.forEach((specPage: any, idx: number) => {
    assert.equal(specPage.id, EXPECTED_ORDER[idx]);
    const fixturePath = path.join(ROOT, 'f', specPage.id, 'fixture.json');
    assert.equal(fs.existsSync(fixturePath), true, `Missing ${fixturePath}`);

    const fixture = JSON.parse(fs.readFileSync(fixturePath, 'utf-8'));
    assert.equal(fixture.id, specPage.id);
    assert.equal(fixture.kit, 2);
    assert.equal(fixture.style, specPage.style);
    assert.equal(VOCAB.styles.includes(fixture.style), true);
    assert.deepEqual(fixture.addresses, specPage.addresses);
    assert.equal(fixture.start, specPage.start);

    // Verify all pages and frames exist and start with the two kit tags
    for (const htmlFile of [...fixture.pages, ...fixture.frames]) {
      const fullHtmlPath = path.join(ROOT, 'f', specPage.id, htmlFile);
      assert.equal(fs.existsSync(fullHtmlPath), true, `Missing HTML file ${fullHtmlPath}`);
      const html = fs.readFileSync(fullHtmlPath, 'utf-8');
      assert.match(
        html,
        new RegExp(
          `<script src="/sandbox-config\\.js"></script>\\s*<script src="/sandbox-kit\\.js" data-fixture="${specPage.id}"></script>`
        ),
        `${specPage.id}/${htmlFile} must load unbundled kit tags first`
      );
    }

    // Verify flow matches every screen in mechanics.json
    const specScreenIds = specPage.screens.map((s: any) => s.id);
    const flowScreenIds = fixture.flow.map((s: any) => s.id);
    assert.deepEqual(flowScreenIds, specScreenIds);

    for (const flowScreen of fixture.flow) {
      assert.equal(VOCAB.screens.includes(flowScreen.type), true, `Invalid screen type ${flowScreen.type}`);
      assert.equal(VOCAB.addresses.includes(flowScreen.on), true, `Invalid address ${flowScreen.on}`);
      for (const nextKey of Object.keys(flowScreen.next || {})) {
        const parts = nextKey.split('+');
        for (const p of parts) {
          const validKey = VOCAB.controls.includes(p) || VOCAB.flow_keys.includes(p);
          assert.equal(validKey, true, `Invalid flow key "${nextKey}" in ${specPage.id}`);
        }
      }
    }

    // Verify human covers every variant in mechanics.json
    const specVariants = Object.keys(specPage.variants);
    const humanVariants = Object.keys(fixture.human);
    assert.deepEqual(humanVariants, specVariants, `Variant mismatch on ${specPage.id}`);

    for (const vKey of humanVariants) {
      const entry = fixture.human[vKey];
      const steps: string[] = Array.isArray(entry) ? entry : entry.steps;
      assert.equal(Array.isArray(steps) && steps.length > 0, true);
      if (!Array.isArray(entry) && entry.sends) {
        for (const s of entry.sends) {
          assert.equal(VOCAB.sends.includes(s), true, `Invalid send kind ${s}`);
        }
      }
    }
  });
});

test('source files only use vocab.json marks and never read data-sandbox-* in styles or logic', () => {
  const filesToScan: string[] = [];
  function walk(dir: string) {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const p = path.join(dir, ent.name);
      if (ent.isDirectory()) walk(p);
      else if (/\.(html|ts|tsx|vue)$/.test(ent.name) && !ent.name.endsWith('.test.ts')) {
        filesToScan.push(p);
      }
    }
  }
  walk(path.join(ROOT, 'f'));
  walk(path.join(ROOT, 'src/fixtures'));

  for (const file of filesToScan) {
    const content = fs.readFileSync(file, 'utf-8');

    // Check data-sandbox-screen values
    for (const m of content.matchAll(/data-sandbox-screen="([^"]+)"/g)) {
      const [type] = m[1].split(':');
      assert.equal(VOCAB.screens.includes(type), true, `Invalid screen mark ${m[1]} in ${file}`);
    }

    // Check data-sandbox-control values
    for (const m of content.matchAll(/data-sandbox-control="([^"]+)"/g)) {
      assert.equal(VOCAB.controls.includes(m[1]), true, `Invalid control mark ${m[1]} in ${file}`);
    }

    // Check data-sandbox-role values
    for (const m of content.matchAll(/data-sandbox-role="([^"]+)"/g)) {
      const val = m[1];
      const validDirect = VOCAB.roles.includes(val);
      const validExtra =
        val.startsWith('extra:') && VOCAB.extras.includes(val.slice('extra:'.length));
      const validLabel = val.startsWith('label:');
      assert.equal(
        validDirect || validExtra || validLabel,
        true,
        `Invalid role mark ${val} in ${file}`
      );
    }

    // Ensure page logic/CSS never queries or styles [data-sandbox-*] or getAttribute('data-sandbox-...')
    assert.equal(
      /\[data-sandbox-|getAttribute\(\s*['"]data-sandbox-|dataset\.sandbox/.test(content),
      false,
      `Page must not read data-sandbox-* marks in ${file}`
    );

    // Ensure no real check service names appear
    assert.equal(
      /recaptcha|hcaptcha|turnstile|cloudflare|arkose|funcaptcha|geetest|datadome/i.test(content),
      false,
      `Forbidden real check service name in ${file}`
    );
  }
});

test('dist/fixtures.json and built dist/f/* pages preserve unbundled kit tags first when dist exists', () => {
  const distDir = path.join(ROOT, 'dist');
  if (!fs.existsSync(distDir)) return;

  const manifest = JSON.parse(fs.readFileSync(path.join(distDir, 'fixtures.json'), 'utf-8'));
  assert.deepEqual(manifest.fixtures, EXPECTED_ORDER);

  for (const id of EXPECTED_ORDER) {
    const distFixtureJson = JSON.parse(
      fs.readFileSync(path.join(distDir, 'f', id, 'fixture.json'), 'utf-8')
    );
    assert.equal(distFixtureJson.id, id);

    for (const htmlRel of [...distFixtureJson.pages, ...distFixtureJson.frames]) {
      const builtHtml = fs.readFileSync(path.join(distDir, 'f', id, htmlRel), 'utf-8');
      const firstScriptIdx = builtHtml.indexOf('<script');
      const kitComboIdx = builtHtml.indexOf('<script src="/sandbox-config.js"></script>');
      assert.equal(
        firstScriptIdx,
        kitComboIdx,
        `First <script> in dist/f/${id}/${htmlRel} must be /sandbox-config.js`
      );
      assert.match(
        builtHtml,
        new RegExp(
          `<script src="/sandbox-config\\.js"></script>\\s*<script src="/sandbox-kit\\.js" data-fixture="${id}"></script>`
        )
      );
    }
  }
});
