// 0.38.6. A function handed to page.evaluate / evaluateHandle / waitForFunction is serialized to source and runs
// INSIDE THE BROWSER. Playwright does not carry the Node module scope across, so naming a module constant in one
// of those bodies is a ReferenceError on every page it touches.
//
// 0.38.5 shipped exactly that: SERIALIZE referenced CHOICE_ROLE, so every page read with a control threw and the
// owner saw only "the read-only page check did not complete". The test that caught it drives a real Chromium,
// which the build machine did not have; this one asks each function for its own source, so it runs anywhere in
// milliseconds and the deploy gate runs it.
//
// If this fails: do not add the name to an allow-list. Inline the value inside the function, or pass it to
// page.evaluate as an argument.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
require('./driver-test-env.cjs');
const { BROWSER_SIDE } = require('./runner.cjs');

const WHOLE = fs.readFileSync(path.join(__dirname, 'runner.cjs'), 'utf8');
// 0.60.0: the copy of hands.cjs stands inside a function of its own, so its names are not the module's. Its own browser-side function is
// checked against its own names below.
const HANDS_AT = [WHOLE.indexOf('/* hands:begin'), WHOLE.indexOf('/* hands:end */')];
const SRC = WHOLE.slice(0, HANDS_AT[0]) + WHOLE.slice(HANDS_AT[1]);

// Every name declared at the top level of the module. None of these exist in a browser.
const namesOf = src => [...src.matchAll(/^(?:const|let|var|function|async function)\s+([A-Za-z_$][\w$]*)/gm)].map(m => m[1]);
const MODULE_NAMES = namesOf(SRC);

// Function.prototype.toString returns exactly the source Playwright will send - no parsing of our own.
function usedBy(fn, names = MODULE_NAMES) {
  const body = fn.toString()
    .replace(/\/\*[\s\S]*?\*\//g, ' ')
    .replace(/(^|[^:])\/\/[^\n]*/g, '$1 ');
  const declared = new Set([...body.matchAll(/\b(?:const|let|var|function)\s+([A-Za-z_$][\w$]*)/g)].map(m => m[1]));
  return names.filter(n => !declared.has(n)
    && new RegExp('(?<![.\\w$])' + n + '(?![\\w$])').test(body));
}

test('every browser-evaluated function is self-contained', () => {
  const problems = [];
  for (const [name, fn] of Object.entries(BROWSER_SIDE)) {
    assert.equal(typeof fn, 'function', name + ' is exported for this check but is not a function');
    for (const used of usedBy(fn)) {
      if (used === name) continue;                  // naming itself is fine (recursion is not used here)
      problems.push(`${name} names module-scope "${used}"`);
    }
  }
  assert.deepEqual(problems, [],
    'these run in the browser and cannot see Node scope — inline the value or pass it as an argument:\n  '
    + problems.join('\n  '));
});

test('hands.cjs: what runs in the page names nothing of the file around it', () => {
  assert.ok(HANDS_AT[0] > 0 && HANDS_AT[1] > HANDS_AT[0]);
  const names = namesOf(WHOLE.slice(...HANDS_AT)), file = path.join(__dirname, '..', 'browser-worker', 'hands.cjs');
  assert.ok(names.includes('signature') && names.includes('type'));
  if (!fs.existsSync(file)) return;                 // the plugin's folder on its own
  const {DESCRIBE} = require(file), src = DESCRIBE.toString();
  // "const tag=…,type=…": a name declared second in a list is the function's own too
  const own = n => new RegExp('\\b(?:const|let|var)\\s[^;]*,' + n + '=').test(src);
  assert.deepEqual(usedBy(DESCRIBE, names.filter(n => n !== 'DESCRIBE' && !own(n))), []);
});

test('the guard catches the 0.38.5 defect when it is put back', () => {
  // Rebuild the exact shape that shipped and confirm the detector sees it.
  const CHOICE_ROLE = /^(?:radio|checkbox)$/;
  const broken = (c) => { const choice = CHOICE_ROLE.test(c.role || ''); return choice; };
  const found = usedBy(broken);
  assert.ok(found.includes('CHOICE_ROLE'),
    'a function naming CHOICE_ROLE must be detected; got ' + JSON.stringify(found));
});

test('a self-contained function is not flagged', () => {
  const fine = (c) => { const rx = /^(?:radio|checkbox)$/; return rx.test(c.role || ''); };
  assert.deepEqual(usedBy(fine), []);
});

test('SERIALIZE still classifies a custom radio as a choice, without the Node constant', () => {
  // The behaviour the broken line provided, proved on the source rather than in a browser.
  const body = BROWSER_SIDE.SERIALIZE.toString();
  assert.match(body, /menuitemradio/, 'the custom-choice roles are still matched inside the serializer');
  // The comment above the line names the constant on purpose, to explain the defect; what matters is that no
  // CODE references it. usedBy() strips comments, which is exactly the distinction being asserted here.
  assert.ok(!usedBy(BROWSER_SIDE.SERIALIZE).includes('CHOICE_ROLE'),
    'SERIALIZE must not reach for the Node constant in code');
});
