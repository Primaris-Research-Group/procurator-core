'use strict';
// PROCURATOR sign-in maps, machine side (browser worker 1.7.0, Nov 23 2026; consent screens 1.7.2, Nov 24; the visibility rule 1.7.3, Nov 25).
//
// A sign-in map is a small description of a website's sign-in: how to reach the form (presses: a pop-up's "Login now", the
// "Welcome back" tab, the site's Sign in button), which box takes the user ID, which takes the password, which other boxes the
// site requires (an Institution list, a company ID), and which button submits. The droplet builds maps (from the sign-in agent's
// reading of a page outline, or from this machine's own draft); this machine NEVER trusts one. Every item is found again on the
// live page and checked against the rules below before anything is pressed or typed.
//
// This file holds what runs in the page (OUTLINE, RESOLVE, AFTER_STATE: self-contained, serialized into the browser) and the
// rules (checkPress, checkField, DENY, SOCIAL, ALLOW_AFTER). vault_driver.cjs uses them.

// Every rule reads English and, since 1.9.2, Spanish (signin_words.cjs).
const W = require('./signin_words.cjs');

// ---------------------------------------------------------------- in the page
// 1.7.3 (Nov 25; survey of about 80 sign-in pages read live): ONE test for "could a person see this box and click it", used
// wherever the vault chooses a box to type into, and once more just before the first key. Most sign-in pages that ask for the user
// ID first also carry a password box no person can see (it is there for password managers), and they hide it in different ways:
// under the Continue button (Netflix), inside a fully transparent wrapper (X, DoorDash), cut off by a wrapper with no height,
// marked aria-hidden or taken out of the tab order (Microsoft, Notion, Zoom, Google; refused since 1.6.1), or not displayed at all.
// Before 1.7.3 only the box's OWN style was read, so the first three passed: the page was taken for a password step, and with the
// transparent one the password was typed where nobody could see it. Some sites also plant a text box "for robots only" (Workday).
//
// SEEN(e, o) -> {ok:true, x, y, unsure?} | {ok:false, why, by}
//   why: not_displayed | too_small | transparent (the box or anything around it, through shadow roots) | clipped (cut off by a
//        wrapper, or by a clip that leaves nothing) | off_page | covered (a click at five points of the box lands on something else)
//   by : for covered, what is on top: 'consent' (a cookie or privacy notice), 'dialog', 'other'
//   x,y: a point of the box, counted from its top left corner, where a click really lands on it; via:'label' when the only
//        such points land on the box's own label (the click then goes to the label, as a person's would)
//   unsure: the box is outside the window, so no click point could be tested (o.scroll brings it into view for the test and
//           puts every scroll position back; the driver tests again, in view, before it types)
// It never reads a value. A tick box or radio button is NOT judged by this: sites draw their own over an invisible real one
// (Okta, Intuit, Atlassian), and a person presses the label.
const SEEN = function (e, o) {
  o = o || {};
  const win = e.ownerDocument.defaultView || window;
  const no = (why, by) => ({ok: false, why, by: by || ''});
  const up = n => n.parentElement || (n.getRootNode && n.getRootNode().host) || null;
  const style = n => n.ownerDocument.defaultView.getComputedStyle(n);
  const chain = el => {
    if (!el.getClientRects().length) return 'not_displayed';
    let op = 1;
    for (let n = el; n && n.nodeType === 1; n = up(n)) {
      const s = style(n);
      if (s.display === 'none') return 'not_displayed';
      if (n === el && (s.visibility === 'hidden' || s.visibility === 'collapse')) return 'not_displayed';
      op *= Number(s.opacity);
      if (/inset\(\s*(50|100)%/.test(s.clipPath || '') || /rect\(\s*0(px)?[, ]+0(px)?[, ]+0(px)?[, ]+0(px)?\s*\)/.test(s.clip || '')) return 'clipped';
    }
    return op >= 0.05 ? '' : 'transparent';
  };
  let why = chain(e); if (why) return no(why);
  let frame = null; try { frame = win.frameElement; } catch (_) {}
  if (frame) { why = chain(frame); if (why) return no(why); const fr = frame.getBoundingClientRect(); if (fr.width <= 4 || fr.height <= 4) return no('too_small'); }
  // what is left of the box once every wrapper that cuts off its overflow has cut
  const area = () => {
    const r = e.getBoundingClientRect(); let L = r.left, T = r.top, R = r.right, B = r.bottom;
    for (let n = up(e); n && n.nodeType === 1; n = up(n)) {
      const s = style(n), b = n.getBoundingClientRect();
      if (/hidden|clip/.test(s.overflowX)) { L = Math.max(L, b.left); R = Math.min(R, b.right); }
      if (/hidden|clip/.test(s.overflowY)) { T = Math.max(T, b.top); B = Math.min(B, b.bottom); }
    }
    return {r, L, T, R, B, cut: R - L < 5 || B - T < 5};
  };
  let a = area();
  if (a.r.width <= 4 || a.r.height <= 4) return no('too_small');
  const inside = (x, y) => x >= 0 && y >= 0 && x < win.innerWidth && y < win.innerHeight;
  const points = () => { const w = a.cut ? a.r : {left: a.L, top: a.T, width: a.R - a.L, height: a.B - a.T};
    return [[0.5, 0.5], [0.15, 0.5], [0.85, 0.5], [0.5, 0.25], [0.5, 0.75]].map(([fx, fy]) => [w.left + w.width * fx, w.top + w.height * fy]).filter(([x, y]) => inside(x, y)); };
  let pts = points(), back = null;
  if (!pts.length) {
    // outside the window. Parked where no scrolling reaches (1.6.1: Microsoft's decoy at left -9999px) is off the page.
    if (a.r.right + win.scrollX <= 0 || a.r.bottom + win.scrollY <= 0 || a.r.left >= win.innerWidth + 1000) return no('off_page');
    if (a.cut) return no('clipped');
    if (!o.scroll) return {ok: true, unsure: true, x: a.r.width / 2, y: a.r.height / 2};
    const saved = []; for (let n = up(e); n && n.nodeType === 1; n = up(n)) saved.push([n, n.scrollLeft, n.scrollTop]);
    const wx = win.scrollX, wy = win.scrollY;
    back = () => { for (const [n, l, t] of saved) { if (n.scrollLeft !== l) n.scrollLeft = l; if (n.scrollTop !== t) n.scrollTop = t; } win.scrollTo({left: wx, top: wy, behavior: 'instant'}); };
    try { e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'}); } catch (_) {}
    a = area(); pts = points();
    if (!pts.length) { back(); return no(a.cut ? 'clipped' : 'off_page'); }
  }
  const root = e.getRootNode && e.getRootNode().elementFromPoint ? e.getRootNode() : e.ownerDocument;
  const labels = [...(e.labels || [])];
  // a point on the box itself is preferred; one on the box's own label (a label drawn over the box's middle) is second best
  let first = null, hit = null, onLabel = null;
  for (const [x, y] of pts) { const h = root.elementFromPoint(x, y); if (first === null) first = h || false; if (!h) continue;
    if (h === e || e.contains(h)) { hit = [x - a.r.left, y - a.r.top]; break; }
    if (!onLabel && labels.some(l => l === h || l.contains(h))) onLabel = [x - a.r.left, y - a.r.top]; }
  if (back) back();
  const at = hit || onLabel;
  if (at) return {ok: true, x: Math.max(1, Math.min(a.r.width - 1, at[0])), y: Math.max(1, Math.min(a.r.height - 1, at[1])), ...(hit ? {} : {via: 'label'})};
  if (a.cut) return no('clipped');
  let by = 'other';
  for (let n = first || null, i = 0; n && n.nodeType === 1 && i < 10 && n !== e.ownerDocument.body; n = up(n), i++) {
    const t = String(n.innerText || '');
    if (n.matches && n.matches('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]')) { by = /cookie|consent|tracking|privacy|privacidad/i.test(t.slice(0, 2000)) ? 'consent' : 'dialog'; break; }
    if (t.length > 40 && t.length < 4000 && /cookie|consent|tracking technolog|privacy (choices|preferences|settings)|de privacidad/i.test(t)) { by = 'consent'; break; }
  }
  return no('covered', by);
};
// A function that runs in the page, given `seen` (the test above) and `typable` (the boxes it applies to). Built here, in Node, so
// that nothing is evaluated from a string inside the page and nothing is left on the page's window.
const TYPABLE = function (e) { return e.tagName === 'TEXTAREA' || (e.tagName === 'INPUT' && !['checkbox', 'radio', 'submit', 'button', 'image', 'reset', 'file', 'range', 'color', 'hidden'].includes(e.type)); };
// 1.9.2: and `es` / `esPath`, the reader of Spanish sign-in pages (signin_words.cjs), for a function that names them. es(x) is x itself on
// an English page. A rule reads es(label); what is reported, shown to the owner or looked for again stays the site's own words.
const WORDS = fn => /\bes(Path)?\(/.test(fn.toString()) ? W.SOURCE : '';
const withSeen = fn => new Function('a', 'b', WORDS(fn) + 'const seen = ' + SEEN.toString() + ';\nconst typable = ' + TYPABLE.toString() + ';\nreturn (' + fn.toString() + ')(a, b);');
const withWords = fn => new Function('a', 'b', W.SOURCE + 'return (' + fn.toString() + ')(a, b);');
// What the sign-in agent may see of a page: every visible control with its tag, type, role, label, name, id, placeholder,
// autocomplete hint, whether it is enabled, required, checked or selected, whether it sits in a pop-up, a form or a shadow root,
// its position; select lists with their option count and up to 50 option texts; headings; a masked excerpt of the visible text;
// frames (host and size). NEVER a field's value (only has_value), cookies or storage. E-mail addresses and long numbers are masked
// everywhere, and so is the owner's user ID when the machine passes it (o.mask).
const OUTLINE = withSeen((o) => {
  o = o || {};
  const deep = sel => { const out = [], seen = new Set(), roots = new Set(); const walk = r => { if (roots.has(r)) return; roots.add(r); for (const e of r.querySelectorAll(sel)) if (!seen.has(e)) { seen.add(e); out.push(e); } for (const h of r.querySelectorAll('*')) if (h.shadowRoot) walk(h.shadowRoot); }; walk(document); return out; };   // a root reached twice (synthetic shadow DOM, e.g. Salesforce sites such as ALDI) is read once
  for (const e of deep('[data-procurator-ref]')) e.removeAttribute('data-procurator-ref');
  const own = String(o.mask || '').toLowerCase();
  const mask = t => { let s = String(t == null ? '' : t); if (own && own.length >= 3) s = s.split(own).join('[user id]').replace(new RegExp(own.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), '[user id]');
    return s.replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[email]').replace(/\d[\d\s().-]{5,}\d/g, '[number]'); };
  const box = e => { const r = e.getClientRects(); if (!r.length) return false; const s = getComputedStyle(e);
    return s.visibility !== 'hidden' && s.display !== 'none' && Number(s.opacity) > 0.01 && r[0].width > 2 && r[0].height > 2 && r[0].right > 0 && r[0].bottom > 0 && r[0].left < innerWidth + 1000; };
  const text = e => String(e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim();
  // 1.7.27 (ALDI's sign-in page, Dec 3): a name given by reference is looked up in the control's own tree with querySelector, and the
  // lookup cannot throw. Pages built with Salesforce's Lightning runtime forbid getElementById on their shadow roots ('Disallowed
  // method "getElementById" on ShadowRoot.'): this whole function failed on them, silently, and a sign-in map had nothing to go by.
  const byId = (from, id) => { if (!id) return null; let root = null; try { root = from.getRootNode(); } catch {}
    if (root && root !== document && root.querySelector) { try { const hit = root.querySelector('#' + CSS.escape(id)); if (hit) return hit; } catch {} }
    try { return document.getElementById(id); } catch { return null; } };
  const label = e => {
    const a = e.getAttribute('aria-label'); if (a) return a;
    const by = e.getAttribute('aria-labelledby'); if (by) { const t = by.split(/\s+/).map(id => byId(e, id)).filter(Boolean).map(text).join(' '); if (t) return t; }
    if (e.labels && e.labels.length) return [...e.labels].map(text).join(' ');
    if (['BUTTON', 'A', 'SUMMARY', 'OPTION'].includes(e.tagName) || ['button', 'tab', 'link', 'option', 'menuitem'].includes(e.getAttribute('role'))) { const t = text(e); if (t) return t; }
    if (e.tagName === 'INPUT' && ['submit', 'button'].includes(e.type)) return e.value || '';
    const wrap = e.closest('label'); if (wrap) return text(wrap);
    return e.getAttribute('placeholder') || e.getAttribute('title') || (e.querySelector && e.querySelector('img[alt]') ? e.querySelector('img[alt]').alt : '') || '';
  };
  const forms = []; const formOf = e => { const f = e.closest('form'); if (!f) return null; let i = forms.indexOf(f); if (i < 0) { forms.push(f); i = forms.length - 1; } return i; };
  const SEL = 'input,select,textarea,button,a[href],[role=button],[role=tab],[role=link],[role=combobox],[role=checkbox],[role=radio],[role=option],[role=menuitem],[role=switch],summary';
  const dialog = e => !!e.closest('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]') || (e.getRootNode() !== document && !!e.getRootNode().host && !!e.getRootNode().host.closest && !!e.getRootNode().host.closest('[role=dialog],[aria-modal="true"],dialog[open]'));
  const all = deep(SEL).filter(e => !(e.tagName === 'INPUT' && e.type === 'hidden'));
  const keep = all.filter(e => box(e) || (e.tagName === 'SELECT' && e.options.length > 1));   // a hidden <select> behind a search-list (select2) is the real field
  const rank = e => (dialog(e) ? 0 : 10) + (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.tagName) ? 0 : e.tagName === 'BUTTON' || e.getAttribute('role') === 'tab' || e.getAttribute('role') === 'button' ? 1 : 3);
  const sorted = keep.map((e, i) => [rank(e), i, e]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2]).slice(0, o.max || 120);
  const controls = sorted.map((e, i) => {
    const ref = 'c' + i; e.setAttribute('data-procurator-ref', ref);
    // 1.7.3: for a box that takes typing, visible means a person could see and click it (SEEN), not only that it is laid out
    const vis = box(e) && (!typable(e) || seen(e).ok), r = vis ? e.getBoundingClientRect() : null, t = e.tagName.toLowerCase();
    const item = {ref, tag: t, type: String(e.getAttribute('type') || (t === 'input' ? 'text' : '')).toLowerCase().slice(0, 20), role: String(e.getAttribute('role') || '').slice(0, 20),
      label: mask(label(e)).replace(/\s+/g, ' ').trim().slice(0, 80), name: mask(e.getAttribute('name') || '').slice(0, 60), id: mask(e.id || '').slice(0, 60),
      placeholder: mask(e.getAttribute('placeholder') || '').slice(0, 60), autocomplete: String(e.getAttribute('autocomplete') || '').slice(0, 40),
      enabled: !e.disabled && e.getAttribute('aria-disabled') !== 'true', visible: vis, required: !!(e.required || e.getAttribute('aria-required') === 'true'),
      in_dialog: dialog(e), in_shadow: e.getRootNode() !== document, form: formOf(e), box: r ? [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)] : null};
    if (t === 'input' || t === 'textarea') { item.has_value = !!e.value; if (['checkbox', 'radio'].includes(e.type)) item.checked = !!e.checked; }
    if (t === 'select') { item.options_count = [...e.options].filter(x => x.value !== '').length; item.options = [...e.options].slice(0, 50).map(x => mask(text(x)).slice(0, 60)); item.has_value = e.selectedIndex > 0 && !!e.value; }
    if (t === 'a') { try { const u = new URL(e.href, location.href); item.href = u.origin === location.origin ? u.pathname.slice(0, 80) : u.origin.slice(0, 80); } catch {} }
    const sel = e.getAttribute('aria-selected') || e.getAttribute('aria-current'); if (sel) item.selected = sel === 'true' || sel === 'page';
    if (e.getAttribute('aria-expanded')) item.expanded = e.getAttribute('aria-expanded') === 'true';
    return item;
  });
  const frames = deep('iframe').slice(0, 10).map(f => { let host = ''; try { host = new URL(f.src, location.href).host; } catch {} const r = f.getBoundingClientRect();
    return {host: host.slice(0, 80), path: (() => { try { return new URL(f.src, location.href).pathname.slice(0, 60); } catch { return ''; } })(), visible: box(f), size: [Math.round(r.width), Math.round(r.height)]}; });
  // Sign-in widgets recognised by their own markup (the model may not see a name on the page): Okta's sign-in widget.
  const widgets = []; if (document.querySelector('#okta-sign-in, .okta-sign-in-header, [data-se="o-form"]') || window.OktaSignIn) widgets.push('okta');
  return {url: location.origin + location.pathname.slice(0, 120), origin: location.origin, title: mask(document.title).slice(0, 100), widgets,
    headings: deep('h1,h2,h3,[role=heading]').filter(box).slice(0, 8).map(h => mask(text(h)).slice(0, 100)),
    text: mask(text(document.body || document.documentElement)).slice(0, 1500), controls, frames,
    dialogs: deep('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]').filter(box).length, truncated: keep.length > controls.length};
});

// Find the ONE element a locator describes and mark it data-procurator-map=TOKEN. Tried in order: id, name, label, placeholder;
// the first that names exactly one element wins (a visible one, or the hidden <select> behind a search list). Returns what the
// machine needs to check it, never a value.
const RESOLVE = withSeen((args) => {
  const loc = args.loc || {}, token = String(args.token || 'x');
  const deep = sel => { const out = [], seen = new Set(), roots = new Set(); const walk = r => { if (roots.has(r)) return; roots.add(r); for (const e of r.querySelectorAll(sel)) if (!seen.has(e)) { seen.add(e); out.push(e); } for (const h of r.querySelectorAll('*')) if (h.shadowRoot) walk(h.shadowRoot); }; walk(document); return out; };   // a root reached twice (synthetic shadow DOM, e.g. Salesforce sites such as ALDI) is read once
  for (const e of deep('[data-procurator-map="' + token + '"]')) e.removeAttribute('data-procurator-map');
  const box = e => { const r = e.getClientRects(); if (!r.length) return false; const s = getComputedStyle(e);
    return s.visibility !== 'hidden' && s.display !== 'none' && Number(s.opacity) > 0.01 && r[0].width > 2 && r[0].height > 2 && r[0].right > 0 && r[0].bottom > 0 && r[0].left < innerWidth + 1000; };
  const norm = t => String(t || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const text = e => String(e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim();
  // 1.7.27 (ALDI's sign-in page, Dec 3): a name given by reference is looked up in the control's own tree with querySelector, and the
  // lookup cannot throw. Pages built with Salesforce's Lightning runtime forbid getElementById on their shadow roots ('Disallowed
  // method "getElementById" on ShadowRoot.'): this whole function failed on them, silently, and a sign-in map had nothing to go by.
  const byId = (from, id) => { if (!id) return null; let root = null; try { root = from.getRootNode(); } catch {}
    if (root && root !== document && root.querySelector) { try { const hit = root.querySelector('#' + CSS.escape(id)); if (hit) return hit; } catch {} }
    try { return document.getElementById(id); } catch { return null; } };
  const label = e => {
    const a = e.getAttribute('aria-label'); if (a) return a;
    const by = e.getAttribute('aria-labelledby'); if (by) { const t = by.split(/\s+/).map(id => byId(e, id)).filter(Boolean).map(text).join(' '); if (t) return t; }
    if (e.labels && e.labels.length) return [...e.labels].map(text).join(' ');
    if (['BUTTON', 'A', 'SUMMARY', 'OPTION'].includes(e.tagName) || ['button', 'tab', 'link', 'option', 'menuitem'].includes(e.getAttribute('role'))) { const t = text(e); if (t) return t; }
    if (e.tagName === 'INPUT' && ['submit', 'button'].includes(e.type)) return e.value || '';
    const wrap = e.closest('label'); if (wrap) return text(wrap);
    return e.getAttribute('placeholder') || e.getAttribute('title') || '';
  };
  const SEL = 'input,select,textarea,button,a[href],[role=button],[role=tab],[role=link],[role=combobox],[role=checkbox],[role=radio],[role=option],[role=menuitem],[role=switch],summary';
  const usable = e => box(e) || (e.tagName === 'SELECT' && e.options.length > 1);
  let pool = deep(SEL).filter(e => !(e.tagName === 'INPUT' && e.type === 'hidden') && usable(e));
  if (loc.tag) pool = pool.filter(e => e.tagName.toLowerCase() === loc.tag);
  if (loc.type) pool = pool.filter(e => String(e.getAttribute('type') || (e.tagName === 'INPUT' ? 'text' : '')).toLowerCase() === loc.type);
  if (loc.role) pool = pool.filter(e => String(e.getAttribute('role') || '') === loc.role);
  // Each clue the locator has (id, name, label, placeholder) narrows the candidates; a clue that matches nothing is skipped (an id
  // a page made up again), one that matches several narrows (two buttons named "go": the label decides). One element, or nothing.
  const tries = [['id', e => e.id === loc.id, loc.id], ['name', e => e.getAttribute('name') === loc.name, loc.name],
    ['label', e => norm(label(e)) === norm(loc.label), loc.label], ['placeholder', e => norm(e.getAttribute('placeholder')) === norm(loc.placeholder), loc.placeholder]];
  let cand = pool, how = '', used = 0;
  for (const [k, test, want] of tries) {
    if (!want) continue;
    const f = cand.filter(test);
    if (!f.length) continue;
    cand = f; how = how ? how + '+' + k : k; used++;
    if (cand.length === 1) break;
  }
  if (!used) return {found: 0};
  {
    let hit = cand;
    const sees = e => box(e) && (!typable(e) || seen(e).ok);   // 1.7.3
    if (hit.length > 1) { const v = hit.filter(sees); if (v.length) hit = v; else { const w = hit.filter(box); if (w.length) hit = w; } }
    if (hit.length > 1 && loc.in_dialog != null) { const d = hit.filter(e => !!e.closest('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]') === !!loc.in_dialog); if (d.length) hit = d; }
    if (hit.length === 1) {
      const e = hit[0]; e.setAttribute('data-procurator-map', token);
      const f = e.closest('form'); let action = '';
      if (f) { const a = f.getAttribute('action'); if (a) { try { action = new URL(a, location.href).origin; } catch { action = 'invalid'; } } }
      return {found: 1, how, tag: e.tagName.toLowerCase(), type: String(e.getAttribute('type') || (e.tagName === 'INPUT' ? 'text' : '')).toLowerCase(), role: e.getAttribute('role') || '',
        label: label(e).replace(/\s+/g, ' ').trim().slice(0, 80), autocomplete: e.getAttribute('autocomplete') || '', visible: sees(e), hidden_why: typable(e) && box(e) ? (seen(e).why || '') : '', enabled: !e.disabled && e.getAttribute('aria-disabled') !== 'true',
        readonly: !!e.readOnly, aria_hidden: e.getAttribute('aria-hidden') === 'true', tabindex: e.tabIndex, form_action: action, has_value: 'value' in e ? !!e.value : false,
        options: e.tagName === 'SELECT' ? e.options.length : 0, in_dialog: !!e.closest('[role=dialog],[role=alertdialog],[aria-modal="true"],dialog[open]')};
    }
    if (hit.length > 1) return {found: hit.length, how};
  }
  return {found: 0};
});

// After a step: does the page look signed in, or is it another screen of the sign-in (a choice, an extra box, a notice)?
const AFTER_STATE = withWords(() => {
  const deep = sel => { const out = [], seen = new Set(), roots = new Set(); const walk = r => { if (roots.has(r)) return; roots.add(r); for (const e of r.querySelectorAll(sel)) if (!seen.has(e)) { seen.add(e); out.push(e); } for (const h of r.querySelectorAll('*')) if (h.shadowRoot) walk(h.shadowRoot); }; walk(document); return out; };   // a root reached twice (synthetic shadow DOM, e.g. Salesforce sites such as ALDI) is read once
  const box = e => { const r = e.getClientRects(); if (!r.length) return false; const s = getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && r[0].width > 2 && r[0].height > 2; };
  const label = e => String(e.innerText || e.value || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
  const lab = e => es(label(e));      // 1.9.2: what a rule reads
  const ctl = deep('a,button,[role=button],[role=link],[role=menuitem],input[type=submit],input[type=button]').filter(box);
  const signout = ctl.some(e => /^(sign ?out|log ?out|logout|signout)$/i.test(lab(e)) || /sign.?out|log.?out/i.test(es(e.getAttribute('href') || '')));
  const inputs = deep('input,select,textarea').filter(e => box(e) && !['hidden', 'search', 'submit', 'button', 'image', 'reset'].includes(e.type) && !/search/i.test((e.name || '') + (e.id || '') + (e.getAttribute('placeholder') || '') + (e.getAttribute('aria-label') || '')) && !/search/i.test(es([e.name, e.id, e.getAttribute('placeholder'), e.getAttribute('aria-label')].filter(Boolean).join(' '), true)));
  const choices = deep('[role=radio],[role=option],input[type=radio]').filter(box).length;
  const primary = ctl.find(e => /^(continue|next|submit|confirm|verify|ok|done|save|sign ?in|log ?in|login|proceed|skip|not now)$/i.test(lab(e)));
  const loginish = /log.?in|sign.?in|signon|auth|sso|identity|account\/login|session/i.test(location.pathname + location.hostname.split('.')[0]) || esPath(location.pathname);
  // 1.7.2 (sandbox, Nov 24): an app asking for consent after the password ("Crm Connector wants to access your account" with
  // Allow / Deny) is not signed in: it is one more screen, and only the owner may answer it.
  // 1.7.5: with the text inside shadow roots (an app built from components shows none of it in the document's own text)
  const shadowText=()=>{const out=[],roots=new Set();const walk=r=>{if(roots.has(r))return;roots.add(r);for(const h of r.querySelectorAll('*'))if(h.shadowRoot){for(const c of h.shadowRoot.children)if(c.tagName!=='STYLE'&&c.tagName!=='SCRIPT')out.push(c.innerText||'');walk(h.shadowRoot);}};walk(document);return out.join(' ');};
  const said = (String((document.body && document.body.innerText) || '') + ' ' + shadowText()).slice(0, 4000), long = said.replace(/\s+/g, ' ').length, words = es(said);
  const decide = ctl.some(e => /^(allow|allow access|accept|authori[sz]e|approve|grant( access)?|agree|i agree|deny|decline|don.?t allow)$/i.test(lab(e)));
  const consent = !signout && decide && (/authori[sz]e|consent|oauth|grant|approve/i.test(location.pathname) ||
    /wants? to (access|use)|would like to (access|use)|is requesting (access|permission)|access your (account|data|profile)|allow .{1,60} to (access|use)/i.test(words));
  // 1.7.4 (F1, sandbox Nov 25-26): screens after the password that are not the account: an approval waiting on the owner's phone,
  // a number to tap, "Is this your device?", "Where should we send your code?", a request that ran out. Before, the password box was
  // gone, so the driver answered signed_in on them (6 cases). And (N4, N5) a page still on its way: a spinner or "one moment" page.
  const text = words.replace(/\s+/g, ' ').toLowerCase();
  const waiting = !signout && /check your (phone|device|app|authenticator)|approve (the |this )?(sign.?in|request|notification|login)|(we )?(sent|pushed) (a |you a )?(notification|push|request)|(sent|pushed) .{0,30}(notification|push|request) to (it|your)|open (the |your )?.{0,40}app (and|to) (approve|confirm|tap|sign in)|waiting for (your )?(approval|confirmation)|tap (yes|approve|this number|the number)|(approve|confirm) (it )?on your (phone|device|other device)|is this (your|a trusted) (device|computer|browser)|(was|is) this you\?|where should we send|how (should we|do you want (us )?to|would you like (us )?to) (send|get|receive)|choose (how|where) (to|we) (get|send|receive)|choose a (way|method) to (verify|get)|verify (it'?s|that it'?s) you|(request|attempt|session|login|sign.?in) (has )?(timed out|expired|ended)|you took too long|(sign.?in|request) (was )?(denied|declined|refused)/.test(text);
  // 1.7.5 (P1, P2, H5; sandbox batches 5 and 6). After the phone turned a request down: "We didn't hear from you", "Send another
  // request" (was read as signed in). phone = the screen waits for the owner's phone right now. refused = a short page that says the
  // site would not handle the request.
  const unanswered = !signout && /we didn'?t hear from you|send another request|you denied|denied the (sign.?in|log ?in|request|attempt)|(request|approval|sign.?in attempt) (was |has been )?(denied|declined|rejected|not approved)|that took too long|didn'?t (approve|respond)/.test(text);
  const phone = !signout && /check your (phone|device)|tap yes|(sent|pushed) (a |you a )?(notification|push|request)|(sent|pushed) .{0,30}(notification|push|request) to (it|your)|approve (the |this )?(sign.?in|request|notification|log ?in)|open (the |your )?.{0,40}app (and|to) (approve|confirm|tap|enter)|waiting for (your )?(approval|confirmation)|enter (the|this) number (shown|in|on)/.test(text);
  const refused = !signout && long < 900 && /(can'?t|cannot|could ?n[o']t|unable to) (process|complete|handle) (your|this|the) request|request (was |has been |is )?(blocked|denied|refused|rejected)|access (is |was |has been )?(denied|blocked|restricted)|we'?re unable to (sign|log) you in/.test(text);
  const spin = deep('[aria-busy="true"],[role=progressbar],.spinner,.loading,[class*="spinner" i],.animate-spin').some(box);
  const busy = !signout && (spin && long < 600 || long < 200 && /\b(loading|signing (you )?in|logging (you )?in|one moment|please wait|just a moment|redirecting|verifying|taking you|returning you|sending you back|bringing you back|opening your|connecting you|almost (there|done))\b/.test(text));   // 1.7.10: 'Returning you to your organisation...' (sandbox batch 9)
  return {signout, inputs: inputs.length, choices, primary: primary ? label(primary).slice(0, 40) : '', loginish, consent, waiting: waiting || unanswered, busy, phone, refused, path: location.pathname.slice(0, 80)};
});

// 1.7.9 (Nov 27; MyChart Central "How would you like to receive the code?" with "Text to my phone" / "Send to my email", and
// Verizon's "Select how you want to verify" with a list of numbers and "Send notification"): a screen that asks WHERE a one-time
// code goes, before any code is sent. Read, never pressed here. Each way is marked (data-procurator-choice="cN"), with the site's
// own words for the owner's phone page; a list of choices that needs a separate send button marks that button "send".
// CODE_CHOOSER() -> null | {ways: [{id, kind: text|email|call|app|push|other, label, how: 'button'|'radio'}], send: label|'', remember: bool, question}
// Never a screen with a code box, a password box, or a sign-out control. At most six ways.
const CODE_CHOOSER = withWords(() => {
  // 1.7.12 (Nov 28, Verizon live on the Mac): rewritten. Verizon asks "Select how you want to verify" with a DROPDOWN of numbers, two
  // remember-this-device choices (none selected) and a "Send notification" button that stays grey until one is; 1.7.9 found no
  // list, then took three items of Verizon's site menu ("Mobile", "Bring your phone") for ways, and one was pressed. Now: only the
  // part of the page that asks is read, never the site's menus, header, footer or cookie notice; and the ways may be buttons that
  // act at once, a list of round choices with a send button, a dropdown (the browser's own, or a drawn one the driver opens to
  // read), or rows a person taps. Passkeys and remember choices are never ways. The send button may be disabled for now.
  const deep = sel => { const out = [], seen = new Set(), roots = new Set(); const walk = r => { if (roots.has(r)) return; roots.add(r); for (const e of r.querySelectorAll(sel)) if (!seen.has(e)) { seen.add(e); out.push(e); } for (const h of r.querySelectorAll('*')) if (h.shadowRoot) walk(h.shadowRoot); }; walk(document); return out; };
  const box = e => { const r = e.getClientRects(); if (!r.length) return false; const s = getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && Number(s.opacity) > 0.01 && r[0].width > 2 && r[0].height > 2; };
  const clean = t => String(t || '').replace(/\s+/g, ' ').trim();
  const label = e => { if (e.tagName === 'OPTION') return clean(e.textContent);
    if (e.matches && e.matches('input[type=radio],input[type=checkbox]')) { const l = (e.labels && e.labels[0]) || e.closest('label'); return clean(l ? l.innerText : e.getAttribute('aria-label') || e.value); }
    return clean(e.innerText || e.value || e.getAttribute('aria-label')); };
  const lab = e => es(label(e));      // 1.9.2: what a rule reads; the owner is shown label(e), the site's own words
  for (const a of ['data-procurator-choice', 'data-procurator-choice-label', 'data-procurator-choice-open']) for (const e of deep('[' + a + ']')) e.removeAttribute(a);
  const said = clean(((document.body && document.body.innerText) || '')).toLowerCase().slice(0, 5000), text = es(said);
  const ASK = /(how|where) (would|do|should|can|shall) (you|we) (like to )?(receive|get|send|deliver)|(how|where) (do you want|would you like) (us )?to (receive|get|send|verify)|(choose|select|pick) (how|where|a (method|way|option|device|number|phone|destination)|your (method|preferred))|send (the |a |your )?(one.?time |security |verification )?(pass)?code to|(receive|get) (the |a |your )?(one.?time |security |verification )?(pass)?code|verification method|verify (your identity|it'?s you)|how you want to verify|where should we send|how (do|would) you (want|like) to verify|select how you want to|which (phone |mobile |e-?mail )?(number|address|e-?mail|phone|device) (should|do|would|can|shall) (we|you)|confirm (your identity|it.?s (really )?you)|where can we reach you|(select|choose|pick) (an option|one of the)/i;
  if (!ASK.test(text)) return null;
  // no box to type a code into, no password box, not signed in
  const inputs = deep('input,textarea').filter(e => box(e) && !['hidden', 'radio', 'checkbox', 'submit', 'button', 'image', 'reset', 'search'].includes(e.type));
  if (inputs.length) return null;
  // 1.7.18 (Nov 30, pet insurance, twice): a sign-out control means signed in, unless the question sits in a dialog or a box laid over
  // the page: pet insurance asks "Please verify your identity" over its account page, whose header already shows Log Out.
  const signedOut = deep('a,button,[role=button],[role=menuitem]').filter(box).some(e => /^(sign ?out|log ?out|logout)$/i.test(lab(e)));
  const kindOf = t => { const l = es(t).toLowerCase();
    if (/sign ?up|create|register|social|google|facebook|apple|microsoft|cancel|back|help|learn more|terms|privacy|not you|use (a )?password|try (a )?password|sign ?out|log ?out|passkey|security key|face ?id|touch ?id|fingerprint|biometric|remember|trust|don.?t ask|^edit\b|resend|send (a )?new|didn.?t (get|receive)/.test(l)) return '';
    if (/authenticat|(use|open) (the |your |an? )?app|totp/.test(l)) return 'app';
    if (/\b(call|voice|phone call)\b/.test(l) && !/\btext\b|\bsms\b/.test(l)) return 'call';
    if (/\btext\b|\bsms\b|\bmessage\b|\bphone\b|\bmobile\b|\bcell\b|\(\*{2,}|\*{3}.?\d{2,4}|ending (in|with) \d|x{2,}\d{2,}|\bnumber\b/.test(l)) return 'text';
    if (/e-?mail|@|inbox/.test(l)) return 'email';
    if (/notification|push|approve (on|with)|prompt|\bapp\b/.test(l)) return 'push';
    return ''; };
  // ---- the part of the page that asks
  // 1.7.13 (Nov 28, Verizon again: no way was read on the live page). Site furniture is judged per element, so that a page-wide
  // wrapper is never taken for it: a menu or side panel always; a header or footer unless it sits inside the page's main part, a
  // form or a dialog (a card's own header); an element named after cookies or consent unless it is the page itself or holds a form.
  const HARD = 'nav,aside,[role=navigation],[role=banner],[role=contentinfo],[role=menubar],[role=search]';
  const SOFT = '[aria-label*="cookie" i],[id*="cookie" i],[class*="cookie" i],[id*="consent" i],[class*="consent" i],[id*="onetrust" i]';
  const INNER = 'main,form,[role=main],[role=dialog],dialog,article';
  const up = n => n.parentNode || n.host || null;
  const within = (R, e) => { for (let n = e; n; n = up(n)) if (n === R) return true; return false; };
  const inAny = (e, sel) => { for (let n = e; n; n = up(n)) if (n.nodeType === 1 && n.matches(sel)) return true; return false; };
  const memo = new Map();
  const furniture = n => { if (memo.has(n)) return memo.get(n); let f = false;
    if (n === document.body || n === document.documentElement) f = false;
    else if (n.matches(HARD)) f = true;
    else if (n.matches('header,footer')) f = !inAny(up(n) || n, INNER);
    else if (n.matches(SOFT)) f = !n.querySelector('main,form,[role=main],select,input[type=password],input[type=radio]');
    memo.set(n, f); return f; };
  const inFurniture = e => { for (let n = e; n; n = up(n)) if (n.nodeType === 1 && furniture(n)) return true; return false; };
  const inChrome = e => inFurniture(e) || inAny(e, '[role=menu]');
  const cand = deep('h1,h2,h3,h4,h5,h6,p,label,legend,span,div,strong,b,li').filter(box).filter(e => { const t = clean(e.innerText); return t && t.length <= 400 && ASK.test(es(t)); });
  // the innermost elements that carry the question; the question is the anchor: if it sits only inside what was taken for
  // furniture, that part of the page is not furniture
  const inner = cand.filter(e => !cand.some(o => o !== e && within(e, o)));
  if (inner.length && inner.every(inChrome)) for (let n = inner[0]; n; n = up(n)) if (n.nodeType === 1) memo.set(n, false);
  const q = inner.find(e => !inChrome(e)) || null;
  const overlaid = e => { for (let n = e; n; n = up(n)) { if (n.nodeType !== 1) continue; if (n.matches('dialog,[role=dialog],[role=alertdialog],[aria-modal=true]')) return true;
    const st = getComputedStyle(n); if (st.position === 'fixed' || (st.position === 'absolute' && Number(st.zIndex) > 0)) return true; } return false; };
  if (signedOut && !(q && overlaid(q))) return null;
  const SEND = /^(send|send (me )?(the |a |my )?(code|security code|verification code|one.?time code|passcode|text|email|notification|link)|text me|email me|call me|continue|next|submit|verify|get (the |a |my )?code)$/i;
  const DROPS = '[role=combobox],[aria-haspopup=listbox],[aria-haspopup=menu],[aria-haspopup=true]';
  const PICK = 'select,input[type=radio],[role=radio],' + DROPS;
  const TAP = 'button,a,[role=button],[role=link],input[type=submit],input[type=button]';
  const inR = (R, sel) => deep(sel).filter(e => within(R, e) && !inChrome(e));
  const there = e => { const r = e.getClientRects(); if (!r.length) return false; const st = getComputedStyle(e); return st.visibility !== 'hidden' && st.display !== 'none' && r[0].width > 2 && r[0].height > 2; };
  const hasWay = R => inR(R, PICK).some(e => box(e) || (e.tagName === 'SELECT' && there(e)) || (e.labels && e.labels[0] && box(e.labels[0]))) || inR(R, TAP).some(e => box(e) && !SEND.test(lab(e)) && kindOf(label(e)));
  const sendIn = R => inR(R, 'button,input[type=submit],[role=button]').filter(box).find(e => SEND.test(lab(e))) || null;
  const top = n => !n || n === document.body || n === document.documentElement;
  let R = q;
  for (let i = 0; R && i < 14 && !hasWay(R); i++) { R = up(R); if (R && R.nodeType !== 1) R = up(R); if (top(R)) R = null; }
  if (R && !sendIn(R)) for (let i = 0, P = up(R); P && i < 8 && !top(P); i++, P = up(P)) { if (P.nodeType === 1 && sendIn(P)) { R = P; break; } }
  if (!R) R = document.body;
  const all = sel => inR(R, sel);
  const send = sendIn(R);
  const ways = [];
  // (3) a dropdown of the browser's own: each choice is a way; the site's own first choice stays where it is
  for (const s of all('select').filter(e => (box(e) || there(e)) && !e.disabled))
    for (const o of [...s.options].filter(o => !o.disabled && !o.hidden)) { const t = label(o), k = kindOf(t); if (k && t.length <= 120 && !/^[\s-]*(select|choose|pick|please)\b/i.test(es(t))) ways.push({e: o, kind: k, label: t, how: 'option'}); }
  // (4) a drawn dropdown: its choices exist only while it is open. Closed: the driver opens it, reads and closes it again.
  let open = false;
  const combo = ways.length ? null : all(DROPS).filter(e => box(e) && !e.matches('select,input') && !/help|language|idioma|country|region/i.test(lab(e)))[0] || null;
  if (combo) {
    combo.setAttribute('data-procurator-choice-open', '1');
    // its rows are often drawn at the end of the page, outside the part that asks; never inside the site's menus or footer
    for (const o of deep('[role=option],[role=menuitem],[role=menuitemradio]').filter(e => box(e) && !inFurniture(e) && e !== combo)) { const t = label(o), k = kindOf(t); if (k && t.length <= 120) ways.push({e: o, kind: k, label: t, how: 'listoption'}); }
    if (!ways.length) open = true;
  }
  // (2) a list of round choices and one button that sends
  const radios = all('input[type=radio],[role=radio]').filter(e => box(e) || (e.labels && e.labels[0] && box(e.labels[0])));
  const radioWays = radios.map(e => ({e, kind: kindOf(label(e)), label: label(e), how: 'radio'})).filter(w => w.kind && w.label && w.label.length <= 120);
  if (radioWays.length && send) for (const w of radioWays) ways.push(w);
  // (1) each way is its own button or link that sends at once; never the list's own send button
  for (const e of all(TAP).filter(box)) {
    if (e === send) continue;
    const t = label(e); if (!t || t.length > 80) continue; const k = kindOf(t); if (!k) continue;
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') continue;
    ways.push({e, kind: k, label: t, how: 'button'});
  }
  // (5) rows a person taps (a list of ways drawn without buttons)
  if (!ways.length && !open) for (const e of all('li,[role=listitem],[tabindex="0"]').filter(box)) { const t = label(e); if (!t || t.length > 120) continue; const k = kindOf(t); if (k) ways.push({e, kind: k, label: t, how: 'button'}); }
  // (6) 1.7.13: nothing above, a send button, and the page shows where the code would go ("Number ending in 12", a masked
  // address) in a control this reader does not know: that shown destination is the one way. Choosing it changes nothing on the
  // page; the site's send button is pressed once.
  if (!ways.length && !open && send) {
    const shown = [];
    for (const s of all('select')) { const o = s.selectedOptions && s.selectedOptions[0]; if (o) shown.push([s, label(o)]); }
    for (const e of all('div,span,p,button,li,strong,b,input[readonly],[role=button],[role=textbox]').filter(box)) { if (e === send || e === q || within(e, q) || [...e.children].some(c => clean(c.innerText))) continue; shown.push([e, label(e)]); }
    for (const [e, t] of shown) { if (!t || t.length > 80 || !/\d|@/.test(t) || !/ending (in|with)|\*{2,}|x{2,}\d|•{2,}|@/i.test(es(t))) continue; const k = kindOf(t); if (k) { ways.push({e, kind: k, label: t, how: 'shown'}); break; } }
  }
  const uniq = []; for (const w of ways) if (!uniq.some(u => u.e === w.e || (u.label === w.label && u.how === w.how))) uniq.push(w);
  uniq.splice(6);
  // 1.7.12: it asks, in the page's own part, and nothing here can be read as a way (a passkey only, a layout not known): never
  // "signed in"; the driver stops or asks the sign-in agent
  if (!uniq.length && !open) return q ? {asks: true, ways: [], question: clean(q.innerText).slice(0, 120)} : null;
  uniq.forEach((w, i) => { w.e.setAttribute('data-procurator-choice', 'c' + (i + 1));
    // a round choice a person picks through its label (the round box itself takes no clicks on many sites)
    const l = w.how === 'radio' && ((w.e.labels && w.e.labels[0]) || (w.e.closest && w.e.closest('label'))); if (l) l.setAttribute('data-procurator-choice-label', 'c' + (i + 1)); });
  if (send && uniq.some(w => w.how !== 'button')) send.setAttribute('data-procurator-choice', 'send');
  const remember = deep('input[type=checkbox],input[type=radio],[role=checkbox]').some(e => /remember|trust|don.?t ask (again|me)|this (device|browser|computer)/i.test(lab(e)));
  const qt = (q && clean(q.innerText)) || (said.match(/(how|where)[^.?]{0,80}\?/) || said.match(/\u00bf[^.?]{0,100}\?/) || [''])[0];
  return {asks: !!q, ways: uniq.map((w, i) => ({id: 'c' + (i + 1), kind: w.kind, label: w.label.slice(0, 120), how: w.how})), send: send ? label(send).slice(0, 40) : '', open, remember, question: qt.slice(0, 120)};
});

// ---------------------------------------------------------------- rules (Node side)
// Presses before the password is sent (the path to the form): never create an account, buy, pay, accept terms, delete; a label
// that also says sign in / log in is a sign-in entry ("Sign In / Register"), not a sign-up.
const DENY = /\b(create( an| your| a| my| new)? account|join|register|sign ?up|buy|purchase|pay|checkout|check out|place order|subscribe|delete|remove|cancel (my )?account|accept( all)?|agree|i am human|not a robot|verify (that )?you are (a )?human|book now|reserve)\b/i;
// 1.9.2: "account" and "my account" are no longer sign-in words here. They are in the very labels DENY names, so "Create account",
// "Delete account" and "Cancel my account" were allowed on the way to the form.
const SIGNIN_WORDS = /\b(sign ?in|log ?in|login|welcome back|returning|existing (customer|member|user))\b/i;
const SOCIAL = /\b(with|via|using) (apple|google|facebook|microsoft|amazon|paypal|twitter|x|linkedin|github|yahoo)\b|^(apple|google|facebook|microsoft|amazon|paypal|twitter|linkedin|github|yahoo)$/i;
const PRESS_TAGS = new Set(['button', 'a', 'summary']), PRESS_ROLES = new Set(['button', 'tab', 'link', 'menuitem']);
// Presses during a sign-in that is already approved (the consult): only these labels, and "Stay signed in" by the owner's choice.
const ALLOW_AFTER = /^(continue|next|submit|verify|confirm|sign ?in|log ?in|login|ok|okay|done|proceed|not now|skip|skip for now|maybe later|remind me later|no,? thanks|no|use (your |my |a )?password( instead)?|password|sign in with (a |your )?password|log in with (a |your )?password|other ways to sign in|sign in another way|use another (way|method)|try another (way|method)|send( me)?( a)? code|text me( a code)?|email me( a code)?|call me|i understand|got it|go to (my )?account|continue to (the )?site)$/i;
const KEEP = /^(yes|stay signed in|keep me signed in|remember( me)?|trust( this (device|browser))?)$/i;

const keepsSignedIn = label => KEEP.test(W.es(String(label || '')).trim());   // "Stay signed in", in either language
function checkPress(info, page = 'before') {
  if (!info || info.found !== 1) return info && info.found > 1 ? 'press_target_ambiguous' : 'press_target_not_found';
  if (!info.visible || !info.enabled) return 'press_target_not_usable';
  if (!(PRESS_TAGS.has(info.tag) || PRESS_ROLES.has(info.role) || (info.tag === 'input' && ['submit', 'button'].includes(info.type)))) return 'press_target_not_a_button';
  const l = String(info.label || '');
  if (!l) return 'press_target_has_no_label';
  const t = W.es(l);                      // 1.9.2: "Pagar" is read as "pay", "Continuar con Google" as "continue with google"
  if (SOCIAL.test(l) || SOCIAL.test(t)) return 'press_refused_social_sign_in';
  if (page === 'before') { if ((DENY.test(l) || DENY.test(t)) && !SIGNIN_WORDS.test(t)) return 'press_refused_label'; return null; }
  if (ALLOW_AFTER.test(t.trim())) return null;
  return 'press_not_on_allow_list';
}
// What may be typed where. user_id: a visible text/email/phone box; password: one visible password box that is not for a new
// password (the page and form address are checked by the driver); extra: anything but a password box.
function checkField(info, role) {
  if (!info || info.found !== 1) return info && info.found > 1 ? 'field_ambiguous' : 'field_not_found';
  // A text box hidden from people (aria-hidden, out of the tab order) is a decoy for password managers (Microsoft's e-mail page).
  // A <select> hidden behind a visible search list (select2: ShiftLog's Institution) is the real field and is allowed.
  if ((info.aria_hidden || info.tabindex < 0) && !(role === 'extra' && info.tag === 'select')) return 'field_hidden_decoy';
  if (role === 'password') {
    if (!(info.tag === 'input' && info.type === 'password')) return 'password_target_not_a_password_box';
    if (!info.visible || !info.enabled || info.readonly) return 'password_box_not_usable';
    if (/new-password/.test(info.autocomplete)) return 'new_password_form';
    return null;
  }
  if (role === 'user_id') {
    if (!(info.tag === 'input' && ['text', 'email', 'tel', ''].includes(info.type))) return 'user_id_target_not_a_text_box';
    if (!info.visible || !info.enabled || info.readonly) return 'user_id_box_not_usable';
    return null;
  }
  if (role === 'extra') {
    if (info.type === 'password') return 'extra_target_is_a_password_box';
    if (!(['input', 'select', 'textarea'].includes(info.tag) || info.role === 'combobox')) return 'extra_target_not_a_field';
    if (info.tag !== 'select' && (!info.visible || !info.enabled)) return 'extra_box_not_usable';
    return null;
  }
  return 'unknown_field_role';
}

// The shape of a map, checked here before any part of it is used (the droplet checks it too; this copy decides).
const ROLES = new Set(['user_id', 'password', 'extra']), PATHS = new Set(['press_entry', 'press_tab', 'dismiss_popup']);
const LOCKEYS = new Set(['tag', 'type', 'role', 'id', 'name', 'label', 'placeholder', 'in_dialog']);
function okLoc(l) {
  if (!l || typeof l !== 'object' || Array.isArray(l)) return false;
  for (const [k, v] of Object.entries(l)) { if (!LOCKEYS.has(k)) return false; if (k === 'in_dialog' ? typeof v !== 'boolean' : (typeof v !== 'string' || v.length > 80)) return false; }
  return !!(l.id || l.name || l.label || l.placeholder);
}
function validateMap(m) {
  if (!m || typeof m !== 'object' || m.v !== 1) return 'map_bad_version';
  if (!['form', 'okta'].includes(m.engine)) return 'map_bad_engine';
  if (!Array.isArray(m.path) || m.path.length > 5) return 'map_bad_path';
  for (const p of m.path) if (!p || !PATHS.has(p.kind) || !okLoc(p.loc)) return 'map_bad_path_step';
  const s = m.screen; if (!s || typeof s !== 'object') return 'map_no_screen';
  if (!Array.isArray(s.fields) || s.fields.length > 6) return 'map_bad_fields';
  let users = 0, pws = 0, extras = 0;
  for (const f of s.fields) {
    if (!f || !ROLES.has(f.role) || !okLoc(f.loc)) return 'map_bad_field';
    if (f.role === 'user_id') users++; if (f.role === 'password') pws++;
    if (f.role === 'extra') { extras++; if (typeof f.name !== 'string' || !/^[a-z0-9_]{1,30}$/.test(f.name)) return 'map_bad_extra_name'; }
  }
  if (users > 1 || pws > 1 || extras > 4) return 'map_too_many_fields';
  if (s.submit != null && !okLoc(s.submit.loc)) return 'map_bad_submit';
  return null;
}

// 1.7.13: what the "where should the code go" screen is made of, for the worker's own log when no way could be read: tags, roles,
// sizes and class names only; every digit is masked; no values. One line, at most 900 characters.
const CHOOSER_DIAG = withWords(() => {
  const deep = sel => { const out = [], seen = new Set(), roots = new Set(); const walk = r => { if (roots.has(r)) return; roots.add(r); for (const e of r.querySelectorAll(sel)) if (!seen.has(e)) { seen.add(e); out.push(e); } for (const h of r.querySelectorAll('*')) if (h.shadowRoot) walk(h.shadowRoot); }; walk(document); return out; };
  const clean = t => String(t || '').replace(/\s+/g, ' ').trim();
  const m = (t, n) => clean(t).replace(/\d/g, '#').replace(/[^A-Za-z#_ .-]/g, '').slice(0, n || 24);
  const tag = e => e.tagName.toLowerCase() + (e.id ? '#' + m(e.id, 16) : '') + (typeof e.className === 'string' && e.className.trim() ? '.' + m(e.className.trim().split(/\s+/).slice(0, 2).join('.'), 26) : '') + (e.getAttribute('role') ? '(' + m(e.getAttribute('role'), 12) + ')' : '');
  const path = (e, n) => { const p = []; for (let x = e; x && p.length < n; x = x.parentNode || x.host) { if (x.nodeType === 1) p.push(tag(x)); else if (x.host) p.push('SHADOW'); } return p.join(' < '); };
  const vis = e => { const r = e.getClientRects(), st = getComputedStyle(e); return (r.length ? Math.round(r[0].width) + 'x' + Math.round(r[0].height) : 'norect') + ' op' + st.opacity + (st.display === 'none' ? ' none' : '') + (st.visibility === 'hidden' ? ' hidden' : ''); };
  const own = e => clean([...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' '));
  const out = [];
  const sels = deep('select');
  out.push('select=' + sels.length + sels.slice(0, 2).map(e => ' [' + vis(e) + ' n' + e.options.length + (e.disabled ? ' dis' : '') + ' ' + path(e, 4) + ']').join(''));
  const dd = deep('[role=combobox],[aria-haspopup],[role=listbox]');
  out.push('drop=' + dd.length + dd.slice(0, 2).map(e => ' [' + vis(e) + ' ' + path(e, 3) + ']').join(''));
  out.push('radio=' + deep('input[type=radio],[role=radio]').length);
  const btn = deep('button,input[type=submit],[role=button],a').filter(e => /^(send|continue|next|verify|submit)/i.test(es(clean(e.innerText || e.value))));
  out.push('send=' + btn.length + btn.slice(0, 2).map(e => ' [' + m(e.innerText || e.value, 20) + (e.disabled || e.getAttribute('aria-disabled') === 'true' ? ' dis' : '') + ' ' + vis(e) + ' ' + tag(e) + ']').join(''));
  const dest = deep('*').filter(e => /ending (in|with)|\*{3}/i.test(es(own(e))) || (e.tagName === 'OPTION' && /ending (in|with)|\*{3}/i.test(es(e.textContent))));
  out.push('dest=' + dest.length + dest.slice(0, 2).map(e => ' [' + (e.tagName === 'OPTION' ? 'option' : vis(e)) + ' ' + path(e, 4) + ']').join(''));
  const ask = deep('label,legend,p,span,div,h1,h2,h3,h4').filter(e => /how (you|do you|would you) (want|like) to (verify|receive|get)|where should we send/i.test(es(own(e))));
  out.push('ask=' + ask.length + ask.slice(0, 1).map(e => ' [' + vis(e) + ' ' + path(e, 9) + ']').join(''));
  out.push('body=' + tag(document.body) + ' html=' + tag(document.documentElement) + ' frames=' + window.frames.length);
  return out.join(' | ').slice(0, 900);
});

module.exports = {SEEN, withSeen, withWords, es: W.es, keepsSignedIn, OUTLINE, RESOLVE, AFTER_STATE, CODE_CHOOSER, CHOOSER_DIAG, checkPress, checkField, validateMap, DENY, SOCIAL, ALLOW_AFTER, KEEP, SIGNIN_WORDS};
