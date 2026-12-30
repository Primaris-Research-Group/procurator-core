import {test} from 'node:test';
import assert from 'node:assert/strict';
import {controlLine, slimSnapshot, slimStep, slimResult, sendable, StepMemory, LEGEND, LEGEND_COMPACT, LEGEND_PACKED, pageLines, setPageLines} from './slim.mjs';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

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
  assert.equal(slim.controls.length, 56); assert.equal(slim.controls_format, LEGEND_COMPACT); assert.equal(slimSnapshot(snap, 'classic').controls_format, LEGEND); assert.equal(slim.text, snap.text); assert.deepEqual(slim.readiness, {state: 'ready'});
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

// ---------- 0.59.24: repeated values once, shorter types and addresses, a wide read shown by size, and the way back ----------
const F = {form_action: 'https://app.example.com/rubric/save', form: 0};
const row = (i, base) => [
  {ref: 'e' + base, tag: 'textarea', type: 'textarea', label: 'Criterion', value: 'Says fact ' + i, ...F},
  {ref: 'e' + (base + 1), tag: 'select', type: 'select-one', label: 'Weight', value: '5', options: ['Not scored', 'One point', 'Three points', 'Five points'].map(x => ({value: x, label: x})), ...F},
  {ref: 'e' + (base + 2), tag: 'input', type: 'checkbox', label: 'Required', value: 'on', checked: false, near: i + '. Says fact ' + i + ' of the answer key', ...F},
  {ref: 'e' + (base + 3), tag: 'button', type: 'button', label: '', icon: 'trash', near: i + '. Says fact ' + i + ' of the answer key', ...F},
  {ref: 'e' + (base + 4), tag: 'a', type: '', label: 'History', href: 'https://app.example.com/rubric/history/' + i + '?tab=all'}];
const rubric = (rows, extra = {}) => ({url: 'https://app.example.com/rubric/edit', title: 'Rubric', text: 'Rubric', controls: Array.from({length: rows}, (_, i) => row(i + 1, i * 5)).flat(), ...extra});

test('0.59.24: in a whole list a value an earlier line carries is =eN; types and own-site addresses are short; nothing else changes', () => {
  const snap = rubric(3), out = sendable(slimSnapshot(snap, 'compact'));
  assert.equal(out.controls_format, LEGEND_PACKED);
  assert.deepEqual(out.controls.slice(0, 5), [
    'e0 textarea "Criterion" = "Says fact 1" sends-to /rubric/save form=0',
    'e1 select "Weight" = "5" sends-to /rubric/save options: Not scored | One point | Three points | Five points form=0',
    'e2 input:checkbox "Required" sends-to /rubric/save unchecked near "1. Says fact 1 of the answer key" form=0',
    'e3 button "" sends-to /rubric/save near =e2 icon="trash" form=0',
    'e4 a "History" -> /rubric/history/1?…']);
  assert.equal(out.controls[6], 'e6 select "Weight" = "5" sends-to /rubric/save options: =e1 form=0');
  assert.match(out.controls[8], /near =e7 /, 'the second row points to its own first line, not to the first row');
  // every pointer leads back to a line that carries the value in full
  for (const l of out.controls) for (const m of l.matchAll(/ (near|options:|sends-to) =(e\d+)/g)) assert.ok(out.controls.some(x => x.startsWith(m[2] + ' ') && new RegExp(' ' + m[1].replace(':', ':') + ' (?!=e)').test(x)), l);
  const classic = slimSnapshot(snap, 'classic');
  assert.equal(classic.controls[3], 'e3 button:button "" sends-to app.example.com/rubric/save near "1. Says fact 1 of the answer key" icon="trash" form=0', 'the classic way is what it was');
  assert.equal(sendable(classic), classic); assert.equal(classic.controls_format, LEGEND);
  assert.ok(JSON.stringify(out.controls).length < 0.75 * JSON.stringify(classic.controls).length);
  // another website's address keeps its host; a short value is never pointed to; a type that says something stays
  assert.equal(controlLine({ref: 'e1', tag: 'a', type: '', label: 'Pay', href: 'https://pay.example.net/x'}, false, {seen: new Map(), host: 'app.example.com'}), 'e1 a "Pay" -> pay.example.net/x');
  assert.equal(controlLine({ref: 'e2', tag: 'button', type: 'submit', label: 'Save'}, false, {seen: null, host: ''}), 'e2 button:submit "Save"');
  assert.equal(controlLine({ref: 'e3', tag: 'input', type: 'radio', label: 'Yes', value: 'yes', checked: true}, false, {seen: null}), 'e3 input:radio "Yes" = "yes" checked');
});

test('0.59.24: a list of changes keeps every value in full, and the page after another tool is a whole packed list again', () => {
  const m = new StepMemory(), a = rubric(3), b = rubric(3); b.controls[3] = {...b.controls[3], disabled: true};
  const first = slimStep(step(a), m, 'r').result.snapshot, second = slimStep(step(b), m, 'r').result.snapshot;
  assert.equal(first.controls_format, LEGEND_PACKED); assert.match(first.controls[3], /near =e2/);
  assert.deepEqual(second.controls_changed, ['e3 button "" sends-to /rubric/save disabled near "1. Says fact 1 of the answer key" icon="trash" form=0']);
  assert.equal(second.controls_format, LEGEND_COMPACT);
  assert.match(slimResult({snapshot: a}).snapshot.controls[3], /near =e2/);
});

test('0.59.24: a wide read is shown by size: the classic list always, more while it stays a tenth under what that list cost before', () => {
  const snap = rubric(60, {listed: 120, total_control_count: 300, controls_more: 0}), out = sendable(slimSnapshot(snap, 'compact'));
  const before = JSON.stringify(slimSnapshot({...rubric(24)}, 'classic').controls).length, now = JSON.stringify(out.controls).length;
  assert.ok(out.controls.length > 130 && out.controls.length < 300, String(out.controls.length));
  assert.ok(now < before, `${before} → ${now} characters for ${out.controls.length} controls instead of 120`);
  assert.equal(out.controls_more, 300 - out.controls.length); assert.match(out.controls_more_note, /find/); assert.ok(!('listed' in out));
  assert.equal(slimSnapshot(snap, 'classic').controls.length, 120, 'the classic way shows the classic list');
  assert.equal(slimSnapshot(rubric(60, {listed: 300}), 'compact').controls.length, 300, 'nothing to cut');
  const few = rubric(60, {listed: 290}); assert.equal(slimSnapshot(few, 'compact').controls.length, 290, 'never fewer than the classic list');
  assert.equal(slimSnapshot(rubric(4, {listed: 20, controls_more: 7}), 'compact').controls_more, 7, 'what the server left out is counted');
});

test('0.59.24: /pagelines: compact unless the owner chose classic; a broken switch file is compact', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'lines-')), file = path.join(dir, 'page-lines.json');
  assert.equal(pageLines(1, file), 'compact');
  assert.equal(setPageLines('classic', file), 'classic'); assert.equal(pageLines(2, file), 'classic'); assert.equal(fs.statSync(file).mode & 0o777, 0o600);
  setPageLines('compact', file); assert.equal(pageLines(3, file), 'compact');
  fs.writeFileSync(file, '{broken'); assert.equal(pageLines(9000, file), 'compact');
  assert.throws(() => setPageLines('short', file), /compact or \/pagelines classic/);
  assert.equal(pageLines(Date.now() + 99999), 'compact');
});
