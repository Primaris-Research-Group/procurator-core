// 0.41.0 (speed): send the model less per browser step.
//
// Measured on a page shaped like Outlook's: 56 controls were 20,500 characters of a 22,300-character page read, about 365
// characters per control, most of it the same empty fields repeated ("form_action":"","disabled":false,"checked":false,
// "pressed":null,"selected":false,"value":"","value_truncated":false,"options":[]). A task step also echoed the whole plan
// it had just run, each control again. Every step sent all of it, and the model read all of it before choosing one press.
//
// Two changes, both only in what the model is shown; the server and the driver keep working on the full data:
//   1. One line per control, with only what is set:   e12 button "Reply"     e0 input:text combobox "Search" = "Alabama"
//      Nothing that is set is dropped: a field this file does not know is written as key=value.
//   2. In a task, a step's result lists only what CHANGED since the previous step's result: controls whose line is new or
//      different under their ref, the refs that are gone, and the new lines of page text. Applying that to the previous
//      list by ref gives exactly the current list, so a ref always means the same control the server holds.
//      The whole list is sent again when most of it changed, on a new page, every fourth step, after any other browser tool
//      was used (its result is then the newest list the model holds), and for whoever reads next (the worker, then the main
//      model). A model that no longer has the earlier list reads the page with web_browser_snapshot.
export const LEGEND = 'One control per line: ref tag[:type] [role] "label" [= "value"] [-> link] [state]. Use the ref in steps.';
const empty = v => v === false || v === '' || v === null || v === undefined || (Array.isArray(v) && !v.length) || (typeof v === 'object' && !Array.isArray(v) && !Object.keys(v).length);
const q = (s, n) => { const t = String(s ?? '').replace(/\s+/g, ' ').trim(); return JSON.stringify(t.length > n ? t.slice(0, n) + '…' : t); };
const CHOICE = /^(checkbox|radio|switch|menuitemcheckbox|menuitemradio)$/;
const HANDLED = new Set(['ref', 'stable_id', 'tag', 'type', 'role', 'name', 'id', 'label', 'placeholder', 'href', 'form_action', 'disabled', 'checked', 'pressed', 'selected', 'value', 'value_truncated', 'value_len', 'value_sha256', 'options', 'near', 'expanded', 'combobox', 'frame']);
function link(href) {
  try { const u = new URL(href); const s = u.host + u.pathname + (u.search ? '?…' : ''); return s.length > 90 ? s.slice(0, 90) + '…' : s; } catch { return String(href).slice(0, 90); }
}
export function controlLine(c, repeated = false) {
  const out = [c.ref, c.tag + (c.type ? ':' + c.type : '')];
  if (c.role) out.push(c.role);
  out.push(q(c.label, 160));
  if (!c.label && c.name) out.push('name=' + String(c.name).slice(0, 60));
  if (!c.label && !c.name && c.id) out.push('id=' + String(c.id).slice(0, 60));
  if (!empty(c.value)) out.push('= ' + q(c.value, 120) + (c.value_len ? ` (${c.value_len} characters in the box)` : c.value_truncated ? ' (cut)' : ''));   // 0.56.6: the length of a long text
  if (c.placeholder && c.placeholder !== c.label) out.push('hint ' + q(c.placeholder, 60));
  if (c.href) out.push('-> ' + link(c.href));
  if (c.form_action) out.push('sends-to ' + link(c.form_action));
  if (c.disabled) out.push('disabled');
  if (c.checked === true) out.push('checked'); else if (c.checked === false && (CHOICE.test(c.type || '') || CHOICE.test(c.role || ''))) out.push('unchecked');
  if (c.pressed === true) out.push('pressed'); else if (c.pressed === false) out.push('not-pressed');
  if (c.selected === true) out.push('selected');
  if (c.expanded === true) out.push('expanded'); else if (c.expanded === false) out.push('collapsed');
  if (c.combobox && c.role !== 'combobox') out.push('combobox');
  if (c.frame && c.frame.origin) out.push('in-frame ' + String(c.frame.origin).slice(0, 80));
  if (Array.isArray(c.options) && c.options.length) out.push('options: ' + c.options.slice(0, 40).map(o => String(o?.label ?? o?.value ?? o).replace(/\s+/g, ' ').trim().slice(0, 50)).join(' | ') + (c.options.length > 40 ? ' | … ' + c.options.length + ' in all' : ''));
  if (c.near && (repeated || !c.label)) out.push('near ' + q(c.near, 70));
  for (const k of Object.keys(c)) if (!HANDLED.has(k) && !empty(c[k])) out.push(k + '=' + (c[k] === true ? 'yes' : JSON.stringify(c[k]).slice(0, 120)));
  return out.join(' ');
}
// A page read as the model sees it: same fields, controls as lines, nothing empty.
export function slimSnapshot(snap) {
  if (!snap || typeof snap !== 'object' || !Array.isArray(snap.controls)) return snap;
  const seen = new Map();
  for (const c of snap.controls) { const k = (c.tag || '') + '|' + (c.role || '') + '|' + String(c.label || '').trim(); seen.set(k, (seen.get(k) || 0) + 1); }
  const out = {};
  for (const [k, v] of Object.entries(snap)) {
    if (k === 'controls') { out.controls_format = LEGEND; out.controls = snap.controls.map(c => (c && typeof c === 'object') ? controlLine(c, seen.get((c.tag || '') + '|' + (c.role || '') + '|' + String(c.label || '').trim()) > 1) : c); }
    else if (k === 'url' || k === 'title' || k === 'text' || !empty(v)) out[k] = v;
  }
  return out;
}
const refOf = line => String(line).split(' ', 1)[0];
const pathOf = url => { try { const u = new URL(url); return u.origin + u.pathname; } catch { return String(url || ''); } };
// What each reader was last sent, per browser. In memory: after a gateway restart the next result is simply whole.
export class StepMemory {
  constructor({fullEvery = 4, max = 60} = {}) { this.fullEvery = fullEvery; this.max = max; this.m = new Map(); }
  clear() { this.m.clear(); }
  // slim: an already slimmed snapshot. Returns what to send, and remembers the whole of it.
  delta(key, slim) {
    if (!slim || !Array.isArray(slim.controls)) return slim;
    const was = this.m.get(key), now = {path: pathOf(slim.url), lines: new Map(slim.controls.map(l => [refOf(l), l])), text: String(slim.text ?? ''), n: was ? was.n + 1 : 0};
    this.m.delete(key); this.m.set(key, now);
    while (this.m.size > this.max) this.m.delete(this.m.keys().next().value);
    if (!was || was.path !== now.path || now.n % this.fullEvery === 0 || now.lines.size !== slim.controls.length) return slim;
    const changed = slim.controls.filter(l => was.lines.get(refOf(l)) !== l), gone = [...was.lines.keys()].filter(r => !now.lines.has(r));
    if (changed.length + gone.length > Math.max(8, 0.4 * slim.controls.length)) return slim;
    const out = {};
    for (const [k, v] of Object.entries(slim)) if (k !== 'controls' && k !== 'controls_format' && k !== 'text') out[k] = v;
    out.changes_only = 'Only what changed since your previous step result is listed. Everything else is as it was there, under the same refs. If you no longer have that list, call web_browser_snapshot.';
    if (!changed.length && !gone.length) out.controls_unchanged = slim.controls.length;
    else { out.controls_format = LEGEND; out.controls_changed = changed; if (gone.length) out.controls_gone = gone; out.controls_total = slim.controls.length; }
    if (was.text === now.text) out.text_unchanged = true;
    else {
      const old = new Set(was.text.split('\n').map(x => x.trim())), fresh = now.text.split('\n').filter(x => x.trim() && !old.has(x.trim()));
      const kept = new Set(now.text.split('\n').map(x => x.trim())), lost = [...old].filter(x => x && !kept.has(x)).length;
      const added = fresh.join('\n');
      if (added.length > 0.6 * now.text.length) out.text = slim.text;
      else { out.text_new_lines = added; if (lost) out.text_lines_gone = lost; }
    }
    return out;
  }
}
// One memory for the plugin: tasks.mjs sends changes from it; any other browser tool empties it (see the header).
export const STEP_MEMORY = new StepMemory();
// A result of any other browser tool, as the model sees it: its page reads slimmed, whole.
export function slimResult(out) {
  if (!out || typeof out !== 'object') return out;
  let shown = out;
  if (out.snapshot && Array.isArray(out.snapshot.controls)) shown = {...shown, snapshot: slimSnapshot(out.snapshot)};
  if (out.result && typeof out.result === 'object' && out.result.snapshot && Array.isArray(out.result.snapshot.controls)) shown = {...shown, result: {...out.result, snapshot: slimSnapshot(out.result.snapshot)}};
  return shown;
}
const stepLine = st => !st || typeof st !== 'object' ? String(st) : st.kind === 'navigate' ? 'navigate ' + link(st.url || '') :
  [st.kind, st.control ? [st.control.tag, st.control.role, q(st.control.label, 80)].filter(Boolean).join(' ') : '', 'value' in st ? '= ' + q(st.owner_fact ? '(owner fact)' : st.value, 80) + (st.value_chars ? ` (${st.value_chars} characters)` : '') : ''].filter(Boolean).join(' ');
// A task step's answer as the model sees it: what was done in a line, and the page after it as changes.
export function slimStep(out, memory, reader = '') {
  if (!out || typeof out !== 'object' || !out.plan || typeof out.plan !== 'object') return out;
  const {plan, ...rest} = out;
  const shown = {...rest, did: (plan.steps || []).map(stepLine)};
  const snap = rest.result && typeof rest.result === 'object' ? rest.result.snapshot : null;
  if (snap && typeof snap === 'object') {
    const slim = slimSnapshot(snap);
    shown.result = {...rest.result, snapshot: memory ? memory.delta(String(rest.session_id || '') + '|' + reader, slim) : slim};
  }
  return shown;
}
