// 0.38.5 (Nov 18, pet insurance claim form). "The option is a custom radio button with no clickable handle, so I have
// to find it by screenshot" — and the task's six page-vision looks were then spent operating a form the driver
// should drive directly. A custom choice is role="radio" (or menuitemradio/checkbox/option/switch) on an ordinary
// element with no <input> anywhere. The click path now treats those as choices: label, then the layer that takes
// the click, then a DOM click; and aria-checked is the custom equivalent of isChecked().
// The click path itself needs a browser — runner.test.cjs covers that on the Mac. These pin the classification,
// which is what decided whether the fallback ran at all.
const { test } = require('node:test');
const assert = require('node:assert/strict');
require('./driver-test-env.cjs');
const { CHOICE_ROLE, RADIO_ROLE } = require('./runner.cjs');

const isChoice = c => (c.tag === 'input' && ['radio', 'checkbox'].includes(c.type)) || CHOICE_ROLE.test(c.role || '');

test('a custom radio is a choice, so the click fallback runs for it', () => {
  for (const role of ['radio', 'menuitemradio', 'checkbox', 'menuitemcheckbox', 'switch', 'option'])
    assert.equal(isChoice({ tag: 'div', type: '', role }), true, role);
});

test('native radios and checkboxes are still choices', () => {
  assert.equal(isChoice({ tag: 'input', type: 'radio', role: '' }), true);
  assert.equal(isChoice({ tag: 'input', type: 'checkbox', role: '' }), true);
});

test('ordinary controls are not choices, so a failed click still reports honestly', () => {
  for (const c of [
    { tag: 'button', type: '', role: 'button' },
    { tag: 'a', type: '', role: '' },
    { tag: 'input', type: 'text', role: '' },
    { tag: 'div', type: '', role: 'combobox' },
    { tag: 'div', type: '', role: 'tab' },
    { tag: 'div', type: '', role: '' },
  ]) assert.equal(isChoice(c), false, JSON.stringify(c));
});

test('only radio-like roles get the aria-checked verification', () => {
  assert.equal(RADIO_ROLE.test('radio'), true);
  assert.equal(RADIO_ROLE.test('menuitemradio'), true);
  for (const role of ['checkbox', 'switch', 'option', 'button', ''])
    assert.equal(RADIO_ROLE.test(role), false, role);
});

test('the roles are matched whole, not as substrings', () => {
  for (const role of ['radiogroup', 'myradio', 'radio button', 'optional'])
    assert.equal(CHOICE_ROLE.test(role), false, role);
});
