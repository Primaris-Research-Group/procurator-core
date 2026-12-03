import {test} from 'node:test';
import assert from 'node:assert/strict';
import {controlLine, slimSnapshot, slimStep, StepMemory, LEGEND} from './slim.mjs';

const C = (ref, extra = {}) => ({ref, stable_id: Number(ref.slice(1)) + 1, tag: 'div', type: '', role: 'option', name: '', id: 'r' + ref, label: 'Row ' + ref, href: '', form_action: '', disabled: false, checked: false, pressed: null, selected: false, value: '', value_truncated: false, options: [], near: 'Inbox list', ...extra});
const BOX = {ref: 'e0', stable_id: 1, tag: 'input', type: 'text', role: 'combobox', name: '', id: 'topSearchInput', label: 'Search for email, meetings, files and more.', placeholder: 'Search', combobox: true, expanded: false, href: '', form_action: '', disabled: false, checked: false, pressed: null, selected: false, value: '', value_truncated: false, options: []};
const page = (n, extra = {}) => ({url: 'https://outlook.cloud.microsoft/mail/', title: 'Mail', text: Array.from({length: 12}, (_, i) => 'Line ' + i).join('\n'), controls: [BOX, ...Array.from({length: n}, (_, i) => C('e' + (i + 1)))], form_gaps: [], page_errors: [], readiness: {state: 'ready'}, controls_truncated: false, ...extra});
const step = (snap, extra = {}) => ({id: 'p1', status: 'completed', session_id: 's1', task_id: 't1', plan: {url: snap.url, expected: 'x'.repeat(64), steps: [{kind: 'click', control: C('e3'), target_class: {class: 'neutral'}}], review_view: {controls: snap.controls}, visible_form_values: []}, result: {ok: true, snapshot: snap, progress: {changed: true}, fills: []}, validate: 'State what changed.', ...extra});

test('a control is one line with only what is set, and nothing set is lost', () => {
  assert.equal(controlLine(BOX), 'e0 input:text combobox "Search for email, meetings, files and more." hint "Search" collapsed');
  assert.equal(controlLine({...BOX, value: 'Alabama', expanded: true}), 'e0 input:text combobox "Search for email, meetings, files and more." = "Alabama" hint "Search" expanded');
  assert.equal(controlLine(C('e7')), 'e7 div option "Row e7"');
  assert.equal(controlLine(C('e7'), true), 'e7 div option "Row e7" near "Inbox list"', 'what is around it, only when another control has the same name');
  assert.equal(controlLine({ref: 'e2', tag: 'a', type: '', role: '', label: 'Terms', href: 'https://example.org/a/b?x=1#y', form_action: '', disabled: true}), 'e2 a "Terms" -> example.org/a/b?… disabled');
  assert.equal(controlLine({ref: 'e3', tag: 'input', type: 'checkbox', label: 'Remember', checked: false}), 'e3 input:checkbox "Remember" unchecked');
  assert.equal(controlLine({ref: 'e4', tag: 'button', type: 'button', label: 'Bold', pressed: false}), 'e4 button:button "Bold" not-pressed');
  assert.equal(controlLine({ref: 'e5', tag: 'select', type: '', label: 'State', value: 'GA', options: [{value: 'GA', label: 'Georgia'}, {value: 'AL', label: 'Alabama'}]}), 'e5 select "State" = "GA" options: Georgia | Alabama');
  assert.equal(controlLine({ref: 'e6', tag: 'input', type: 'text', label: '', name: 'zip', form_action: 'https://pay.example.com/charge', frame: {origin: 'https://pay.example.com'}}), 'e6 input:text "" name=zip sends-to pay.example.com/charge in-frame https://pay.example.com');
  // A field this file has never heard of still reaches the model.
  assert.equal(controlLine({ref: 'e8', tag: 'button', type: '', label: 'Pay', covered_by: 'Cookie banner', custom_field: true, error: ''}), 'e8 button "Pay" covered_by="Cookie banner" custom_field=yes');
});

test('a page read keeps every field that says something, and is several times smaller', () => {
  const snap = page(55), slim = slimSnapshot(snap);
  assert.equal(slim.controls.length, 56); assert.equal(slim.controls_format, LEGEND); assert.equal(slim.text, snap.text); assert.deepEqual(slim.readiness, {state: 'ready'});
  assert.ok(!('form_gaps' in slim) && !('controls_truncated' in slim), 'empty lists and false flags are not sent');
  assert.equal(slimSnapshot({...snap, controls_truncated: true, page_errors: ['Enter a date']}).controls_truncated, true);
  const before = JSON.stringify(snap).length, after = JSON.stringify(slim).length;
  assert.ok(after < before / 4, `${before} → ${after} characters`);
  assert.deepEqual(slimSnapshot(null), null); assert.deepEqual(slimSnapshot({ok: 1}), {ok: 1});
});

test('a task step: the plan is one line, the first page whole, then only what changed, exactly', () => {
  const m = new StepMemory({fullEvery: 100});
  const a = slimStep(step(page(55)), m, 'worker');
  assert.deepEqual(a.did, ['click div option "Row e3"']); assert.ok(!('plan' in a)); assert.equal(a.validate, 'State what changed.'); assert.equal(a.result.progress.changed, true);
  assert.equal(a.result.snapshot.controls.length, 56, 'the first result lists everything');
  // Nothing changed.
  const b = slimStep(step(page(55)), m, 'worker').result.snapshot;
  assert.equal(b.controls_unchanged, 56); assert.equal(b.text_unchanged, true); assert.ok(!('controls' in b) && !('text' in b)); assert.match(b.changes_only, /web_browser_snapshot/);
  // One row selected, one removed, a line of text added.
  const next = page(55); next.controls[3] = C('e3', {selected: true}); next.controls.pop(); next.text += '\nOpened: Row e3';
  const c = slimStep(step(next), m, 'worker').result.snapshot;
  assert.deepEqual(c.controls_changed, ['e3 div option "Row e3" selected']); assert.deepEqual(c.controls_gone, ['e55']); assert.equal(c.controls_total, 55);
  assert.equal(c.text_new_lines, 'Opened: Row e3'); assert.equal(c.url, next.url);
  // Rebuilding the list from what was sent gives exactly what the server holds.
  const held = new Map(a.result.snapshot.controls.map(l => [l.split(' ', 1)[0], l]));
  for (const l of c.controls_changed) held.set(l.split(' ', 1)[0], l); for (const r of c.controls_gone) held.delete(r);
  assert.deepEqual([...held.values()].sort(), slimSnapshot(next).controls.sort());
  assert.ok(JSON.stringify(c).length < 700, 'a small change is a small answer: ' + JSON.stringify(c).length);
});

test('a row inserted at the top renumbers every ref: the whole list is sent, never a misleading part', () => {
  const m = new StepMemory({fullEvery: 100}); slimStep(step(page(20)), m, 'w');
  const shifted = page(20); shifted.controls = [BOX, C('e1', {label: 'A new mail'}), ...Array.from({length: 20}, (_, i) => C('e' + (i + 2), {label: 'Row e' + (i + 1), id: 're' + (i + 1)}))];
  const out = slimStep(step(shifted), m, 'w').result.snapshot;
  assert.equal(out.controls.length, 22); assert.ok(!('changes_only' in out));
});

test('the whole page again: on a new page, every fourth step, for another reader, after another browser tool, after a restart', () => {
  const m = new StepMemory(); const whole = s => Array.isArray(s.result.snapshot.controls);
  assert.deepEqual([1, 2, 3, 4, 5, 6, 7, 8, 9].map(() => whole(slimStep(step(page(30)), m, 'w'))), [true, false, false, false, true, false, false, false, true]);
  assert.equal(whole(slimStep(step(page(30)), m, 'main')), true, 'the main model has not seen what the worker saw');
  assert.equal(whole(slimStep(step(page(30)), m, 'w')), false);
  assert.equal(whole(slimStep(step(page(30, {url: 'https://outlook.cloud.microsoft/mail/sentitems/'})), m, 'w')), true);
  assert.equal(whole(slimStep(step(page(30, {url: 'https://outlook.cloud.microsoft/mail/sentitems/'})), m, 'w')), false);
  m.clear(); assert.equal(whole(slimStep(step(page(30)), m, 'w')), true);
  assert.equal(whole(slimStep({...step(page(30)), session_id: 's2'}, m, 'w')), true, 'another browser');
});

test('answers that are not a finished step pass through untouched; a failed step keeps its reason', () => {
  const m = new StepMemory();
  const refused = {id: 't1', status: 'refused_read_only', stop_reason: 'read_only', reason: 'Read-only task.'};
  assert.deepEqual(slimStep(refused, m, 'w'), refused); assert.equal(slimStep('text', m, 'w'), 'text'); assert.equal(slimStep(null, m, 'w'), null);
  const failed = slimStep({...step(page(3)), status: 'not_dispatched', result: {ok: false, kind: 'not_dispatched', reason: 'page_changed', error_detail: 'Control changed'}}, m, 'w');
  assert.deepEqual(failed.result, {ok: false, kind: 'not_dispatched', reason: 'page_changed', error_detail: 'Control changed'}); assert.deepEqual(failed.did, ['click div option "Row e3"']);
  const typed = slimStep({...step(page(3)), plan: {steps: [{kind: 'fill', control: BOX, value: 'Alabama'}, {kind: 'fill', control: BOX, value: '{{owner.phone}}', owner_fact: true}, {kind: 'navigate', url: 'https://outlook.cloud.microsoft/mail/sentitems/?a=1'}]}}, null, 'w');
  assert.deepEqual(typed.did, ['fill input combobox "Search for email, meetings, files and more." = "Alabama"', 'fill input combobox "Search for email, meetings, files and more." = "(owner fact)"', 'navigate outlook.cloud.microsoft/mail/sentitems/?…']);
});
