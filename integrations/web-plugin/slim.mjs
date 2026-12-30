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
//
// 0.59.24 (Dec 30; the owner: more buttons for fewer tokens). Measured in Chrome on three long pages: a line was 83 to 123 characters,
// and a quarter to a half of a list was the same words again: the row a control is in ("near", on each of a row's six controls),
// where its form sends ("sends-to", on every control of the form), the same choices on every list of a table. Now, in a whole list:
//   3. A value of 16 characters or more that an earlier line already carries is written =eN (that line's ref). Nothing is dropped.
//      A list of changes (2) keeps every value in full: its lines stand alone.
//   4. button:button, select:select-one and textarea:textarea are button, select and textarea. A type that says something stays.
//      An address on the page's own website is written from its path (/cart, not shop.example.com/cart). A tick box's value "on"
//      (what every tick box has when the page gives it none) is left out.
//   5. A wide read (driver 0.52.0: the server holds every control of the page, the first `listed` of them the classic 120) is shown by
//      size, not by count: the classic list, then more for as long as the whole list stays a tenth under what the classic list of
//      that page cost before (and under BUDGET characters). So a read costs less than it did, and shows more controls the less each
//      line needs. The rest: controls_more, found with find=.
// /pagelines classic writes the lists as before 0.59.24 (the switch file below; read at most every five seconds).
import fs from 'node:fs';
import path from 'node:path';
export const BUDGET = 12000, SHOWN_MAX = 400, SAME_FROM = 16;
const PLAIN_TYPE = {button: 'button', select: 'select-one', textarea: 'textarea'};
const SWITCH = path.join(process.env.PROCURATOR_ADMIN_DIR || '/home/node/.openclaw/procurator-admin', 'page-lines.json');
let mode = {at: 0, value: 'compact'};
export function pageLines(now = Date.now(), file = SWITCH) {
  if (now - mode.at >= 5000 || mode.file !== file) { let value = 'compact'; try { if (JSON.parse(fs.readFileSync(file, 'utf8')).mode === 'classic') value = 'classic'; } catch { } mode = {at: now, value, file}; }
  return mode.value;
}
export function setPageLines(value, file = SWITCH) {
  if (value !== 'compact' && value !== 'classic') throw new Error('Use /pagelines compact or /pagelines classic.');
  fs.mkdirSync(path.dirname(file), {recursive: true, mode: 0o700}); fs.writeFileSync(file, JSON.stringify({mode: value}) + '\n', {mode: 0o600}); mode = {at: 0, value};
  return value;
}
export const LEGEND_PACKED = 'One control per line: ref tag[:type] [role] "label" [= "value"] [-> link] [state]. Use the ref in steps. A link that starts with / is on this website. A value written =eN is the same as that value on line eN.';
export const LEGEND_COMPACT = 'One control per line: ref tag[:type] [role] "label" [= "value"] [-> link] [state]. Use the ref in steps. A link that starts with / is on this website.';
const PACKED = new WeakMap();   // the lines of a whole list -> the same list with repeated values written =eN
export const LEGEND = 'One control per line: ref tag[:type] [role] "label" [= "value"] [-> link] [state]. Use the ref in steps.';
const empty = v => v === false || v === '' || v === null || v === undefined || (Array.isArray(v) && !v.length) || (typeof v === 'object' && !Array.isArray(v) && !Object.keys(v).length);
const q = (s, n) => { const t = String(s ?? '').replace(/\s+/g, ' ').trim(); return JSON.stringify(t.length > n ? t.slice(0, n) + '…' : t); };
const CHOICE = /^(checkbox|radio|switch|menuitemcheckbox|menuitemradio)$/;
const HANDLED = new Set(['ref', 'stable_id', 'tag', 'type', 'role', 'name', 'id', 'label', 'placeholder', 'href', 'form_action', 'disabled', 'checked', 'pressed', 'selected', 'value', 'value_truncated', 'value_len', 'value_sha256', 'options', 'near', 'expanded', 'combobox', 'frame']);
function link(href, host = '') {
  try { const u = new URL(href); const s = (host && u.host === host && /^https?:$/.test(u.protocol) ? '' : u.host) + u.pathname + (u.search ? '?…' : ''); return s.length > 90 ? s.slice(0, 90) + '…' : s; } catch { return String(href).slice(0, 90); }
}
export function controlLine(c, repeated = false, ctx = null) {
  // ctx (0.59.24): {seen: Map or null}. With it the plain types are left out; with a Map, a long value seen on an earlier line is =eN.
  const same = (kind, text) => { if (!ctx?.seen || text.length < SAME_FROM) return text; const k = kind + '\n' + text, first = ctx.seen.get(k); if (first) return '=' + first; ctx.seen.set(k, c.ref); return text; };
  const out = [c.ref, c.tag + (c.type && !(ctx && PLAIN_TYPE[c.tag] === c.type) ? ':' + c.type : '')];
  if (c.role) out.push(c.role);
  out.push(q(c.label, 160));
  if (!c.label && c.name) out.push('name=' + String(c.name).slice(0, 60));
  if (!c.label && !c.name && c.id) out.push('id=' + String(c.id).slice(0, 60));
  if (!empty(c.value) && !(ctx && c.value === 'on' && CHOICE.test(c.type || ''))) out.push('= ' + q(c.value, 120) + (c.value_len ? ` (${c.value_len} characters in the box)` : c.value_truncated ? ' (cut)' : ''));   // 0.56.6: the length of a long text
  if (c.placeholder && c.placeholder !== c.label) out.push('hint ' + q(c.placeholder, 60));
  if (c.href) out.push('-> ' + link(c.href, ctx?.host));
  if (c.form_action) out.push('sends-to ' + same('s', link(c.form_action, ctx?.host)));
  if (c.disabled) out.push('disabled');
  if (c.checked === true) out.push('checked'); else if (c.checked === false && (CHOICE.test(c.type || '') || CHOICE.test(c.role || ''))) out.push('unchecked');
  if (c.pressed === true) out.push('pressed'); else if (c.pressed === false) out.push('not-pressed');
  if (c.selected === true) out.push('selected');
  if (c.expanded === true) out.push('expanded'); else if (c.expanded === false) out.push('collapsed');
  if (c.combobox && c.role !== 'combobox') out.push('combobox');
  if (c.frame && c.frame.origin) out.push('in-frame ' + String(c.frame.origin).slice(0, 80));
  if (Array.isArray(c.options) && c.options.length) out.push('options: ' + same('o', c.options.slice(0, 40).map(o => String(o?.label ?? o?.value ?? o).replace(/\s+/g, ' ').trim().slice(0, 50)).join(' | ') + (c.options.length > 40 ? ' | … ' + c.options.length + ' in all' : '')));
  if (c.near && (repeated || !c.label)) out.push('near ' + same('n', q(c.near, 70)));
  for (const k of Object.keys(c)) if (!HANDLED.has(k) && !empty(c[k])) out.push(k + '=' + (c[k] === true ? 'yes' : JSON.stringify(c[k]).slice(0, 120)));
  return out.join(' ');
}
// A page read as the model sees it: same fields, controls as lines, nothing empty.
export function slimSnapshot(snap, lines = pageLines()) {
  if (!snap || typeof snap !== 'object' || !Array.isArray(snap.controls)) return snap;
  const compact = lines !== 'classic', seen = new Map(), known = new Map();
  let host = ''; try { host = new URL(snap.url).host; } catch { }
  const twin = c => seen.get((c.tag || '') + '|' + (c.role || '') + '|' + String(c.label || '').trim()) > 1;
  for (const c of snap.controls) { const k = (c.tag || '') + '|' + (c.role || '') + '|' + String(c.label || '').trim(); seen.set(k, (seen.get(k) || 0) + 1); }
  const out = {};
  for (const [k, v] of Object.entries(snap)) {
    if (k === 'controls') {
      const full = snap.controls.map(c => (c && typeof c === 'object') ? controlLine(c, twin(c), compact ? {seen: null, host} : null) : c);
      const packed = compact ? snap.controls.map(c => (c && typeof c === 'object') ? controlLine(c, twin(c), {seen: known, host}) : c) : null;
      // A wide read: the classic list always, then as many more as the size allows.
      let keep = full.length;
      if (compact && Number.isInteger(snap.listed) && snap.listed >= 0 && snap.listed < full.length) {
        // What the classic list of this page cost before 0.59.24, less a tenth: the size the longer list may have.
        const was = snap.controls.slice(0, snap.listed).reduce((n, c) => n + (c && typeof c === 'object' ? controlLine(c, twin(c)).length : 0) + 3, 0), budget = Math.min(BUDGET, 0.9 * was);
        let size = 0; keep = 0;
        for (const l of packed) { size += String(l).length + 3; if (keep >= snap.listed && (size > budget || keep >= SHOWN_MAX)) break; keep++; }
      } else if (!compact && Number.isInteger(snap.listed) && snap.listed < full.length) keep = snap.listed;
      out.controls_format = compact ? LEGEND_COMPACT : LEGEND; out.controls = keep < full.length ? full.slice(0, keep) : full;
      if (packed) PACKED.set(out.controls, keep < packed.length ? packed.slice(0, keep) : packed);
      const more = (full.length - keep) + (Number.isInteger(snap.controls_more) ? snap.controls_more : 0);
      if (more > 0) { out.controls_more = more; out.controls_more_note = 'The page has ' + more + ' more controls than are listed here. Read with find set to a word of the one you need (its label, or the row it is in): matching controls are listed first.'; }
    }
    else if (k === 'listed' || k === 'controls_more') continue;
    else if (k === 'url' || k === 'title' || k === 'text' || !empty(v)) out[k] = v;
  }
  return out;
}
// The list as it is sent: a whole list with its repeated values written =eN (see 3 above). A list of changes is left as it is.
export function sendable(view) {
  const packed = view && typeof view === 'object' && Array.isArray(view.controls) ? PACKED.get(view.controls) : null;
  return packed ? {...view, controls_format: LEGEND_PACKED, controls: packed} : view;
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
    else { out.controls_format = slim.controls_format || LEGEND; out.controls_changed = changed; if (gone.length) out.controls_gone = gone; out.controls_total = slim.controls.length; }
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
  if (out.snapshot && Array.isArray(out.snapshot.controls)) shown = {...shown, snapshot: sendable(slimSnapshot(out.snapshot))};
  if (out.result && typeof out.result === 'object' && out.result.snapshot && Array.isArray(out.result.snapshot.controls)) shown = {...shown, result: {...out.result, snapshot: sendable(slimSnapshot(out.result.snapshot))}};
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
    shown.result = {...rest.result, snapshot: sendable(memory ? memory.delta(String(rest.session_id || '') + '|' + reader, slim) : slim)};
  }
  return shown;
}
