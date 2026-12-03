// 0.46.1 (D0): the generated add-on list. Core imports addons.mjs and nothing an add-on owns (the Python boundary test,
// integrations/web/test_addons.py, checks every core file); here, every add-on keeps the shape index.mjs relies on.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {ADDONS} from './addons.mjs';

test('the add-on list is frozen and each add-on has an id and a register function', () => {
  assert.ok(Object.isFrozen(ADDONS));
  for (const a of ADDONS) {
    assert.match(a.id, /^[a-z][a-z0-9-]{0,30}$/);
    assert.equal(typeof a.register, 'function');
    for (const k of ['capabilityLines', 'boundaryLines']) if (a[k]) assert.ok(Array.isArray(a[k]()), a.id + '.' + k);
    if (a.manualSections) for (const [key, v] of Object.entries(a.manualSections())) {
      assert.match(key, /^[a-z]+$/); assert.equal(v.length, 2); assert.equal(typeof v[1], 'string');
    }
  }
});

test('index.mjs registers add-ons through the list, with only what core passes', () => {
  const src = fs.readFileSync(new URL('./index.mjs', import.meta.url), 'utf8');
  assert.match(src, /import \{ADDONS\} from '\.\/addons\.mjs'/);
  assert.match(src, /for\(const a of ADDONS\)a\.register\(api,\{broker,gateway,ownerContext,meter\}\);/);
});

test('every add-on module the list imports is present', () => {
  const src = fs.readFileSync(new URL('./addons.mjs', import.meta.url), 'utf8');
  for (const m of src.matchAll(/from '\.\/([^']+)'/g)) assert.ok(fs.existsSync(new URL('./' + m[1], import.meta.url)), m[1]);
});
