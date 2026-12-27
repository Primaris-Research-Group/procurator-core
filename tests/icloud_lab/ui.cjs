'use strict';
/* The six iCloud surfaces as one made-up page, and the two steps a browser flow has on it: find(page, job) and confirm(page, job, redeem).

   A fixture for ui.test.cjs and nothing else. PROCURATOR has no code that drives iCloud.com, and this is not a draft of any: before a line of
   it runs in a page, the address must be exactly PAGE. The .invalid ending is reserved and never resolves, so that page exists only where a
   test answers the request itself. Nothing outside tests/ may name this folder (tests/test_icloud_assets_workflow.py looks). It loads
   nothing: the caller brings the page, and `redeem`, the owner's decision on exactly this action. Only true is a yes.

   job      {kind, id, query}. A row is known by its id; its words, and all the text of the page, are data
   find     {status: 'ok', untrusted: true, id, text}, or only a status. It never touches the button
   confirm  {status: 'verified'} when the page shows the receipt for this very item after one press, or only a status:

   denied       not our page, another app, not a job, a surface that is only looked at, or no yes
   handoff      the page is not ready for us (a challenge, a sign-in): the owner's to deal with; nothing was typed or pressed
   ambiguous    two rows, details or buttons where there must be one        not_found / unavailable   other rows came / nothing came in time
   stale        what is open is not what was found or decided on, or has a receipt already; nothing was pressed
   unconfirmed  pressed, or maybe pressed, and no receipt seen. That item is not pressed again, whoever says yes */
const PAGE = 'https://assets.invalid/';
const KINDS = ['drive', 'photos', 'notes', 'reminders', 'contacts', 'devices'], WRITES = ['notes', 'reminders', 'devices'];
const WAIT = 2000, QUIET = 120;                              // ms: for something to appear; how long it must then hold still
const pressed = new Set();                                   // items whose press has no known end, for as long as this process lives

/* Runs in the page, whole. Every press comes right after its check with nothing in between, so the page cannot change under it. */
async function inside(doc, {step, page, kind, id, query, text, wait, quiet}) {
  const where = () => document !== doc ? 'stale' : location.href !== page ? 'denied' : doc.body.dataset.state !== 'ready' ? 'handoff'
    : doc.body.dataset.app !== kind ? 'denied' : 'ok';
  const all = q => [...doc.querySelectorAll(q)], rows = () => all('[role=row]').filter(r => r.dataset.id === id);
  const out = () => { const o = all('output'); return o.length === 1 ? o[0] : null; };
  const seen = () => { const o = out(); return o && o.dataset.id === id ? o.textContent : null; };      // whole: a decision covers its end too
  const buttons = () => all('button').filter(b => /^(Confirmar|Confirm)$/.test(b.textContent.trim()));
  const view = () => {                                       // may the button be pressed for this item now?
    const w = where();
    if (w !== 'ok') return w;
    if (rows().length > 1 || buttons().length > 1 || all('output').length > 1) return 'ambiguous';
    const b = buttons()[0];
    return rows().length && b && !b.disabled && b.checkVisibility() && seen() !== null && !('receipt' in out().dataset) && (text === undefined || seen() === text) ? 'ok' : 'stale';
  };
  let leaving = false;                                       // on its way to another address: what it still shows is no answer
  if (step === 'find') window.navigation?.addEventListener('navigate', () => { leaving = true; });
  const until = async (good, watched) => {                   // good() true, and watched() the same for a while; or the word for why not
    let last, since = performance.now();
    const end = since + wait;
    for (;;) {
      const w = where(), now = JSON.stringify(watched());
      if (w !== 'ok') return w;
      if (now !== last) { last = now; since = performance.now(); }
      if (good() && !leaving && performance.now() - since >= quiet) return 'ok';
      if (performance.now() >= end) return 'late';
      await new Promise(r => setTimeout(r, 15));
    }
  };
  if (step === 'where') return {status: where()};
  if (step === 'view') return {status: view(), text: seen()};
  if (step === 'find') {
    let w = where();
    if (w !== 'ok') return {status: w};
    const box = all('input[type=search]');
    if (box.length !== 1) return {status: box.length ? 'ambiguous' : 'unavailable'};
    box[0].value = query;
    box[0].dispatchEvent(new Event('input', {bubbles: true}));
    w = await until(() => rows().length, () => all('[role=row]').map(r => r.dataset.id));
    if (w !== 'ok') return {status: w !== 'late' ? w : all('[role=row]').length ? 'not_found' : 'unavailable'};
    if (rows().length > 1) return {status: 'ambiguous'};
    let fresh = false;                                       // a detail left open from before is not an answer to this press
    const eye = new MutationObserver(() => { fresh = true; });
    if (out()) eye.observe(out(), {attributes: true, childList: true, characterData: true, subtree: true});
    rows()[0].click();
    w = await until(() => fresh && seen() !== null, seen);
    eye.disconnect();
    if (w === 'ok' && rows().length !== 1) w = rows().length ? 'ambiguous' : 'stale';
    return {status: w === 'late' ? 'stale' : w, text: seen()};
  }
  const w = view();                                          // step 'press'
  if (w !== 'ok') return {status: w};
  buttons()[0].click();
  const done = () => seen() !== null && out().dataset.receipt === 'done';
  return {status: await until(done, done) === 'ok' ? 'verified' : 'unconfirmed'};
}

/* A page that went away, or that never answers, is not an error of ours: null. */
async function within(ms, asking) {
  let timer;
  const late = new Promise(r => { timer = setTimeout(r, ms, null); });
  try { return await Promise.race([asking, late]); } catch { return null; } finally { clearTimeout(timer); }
}
const document_of = page => within(WAIT, page.evaluateHandle(() => document));
const run = (doc, job, step, more) => within(2 * WAIT + 1500, doc && doc.evaluate(inside, {step, page: PAGE, ...job, wait: WAIT, quiet: QUIET, ...more}));

/* Nothing was pressed and the document is gone: say where the page is now. Between two documents there may be nobody to ask for a moment. */
async function gone(page, job) {
  for (const end = Date.now() + WAIT; ;) {
    if (page.url() !== PAGE) return {status: 'denied'};
    const at = await run(await document_of(page), job, 'where');
    if (at) return {status: at.status === 'ok' ? 'stale' : at.status};
    if (Date.now() >= end) return {status: 'unavailable'};
    await new Promise(r => setTimeout(r, 25));
  }
}

const ours = (page, job) => page.url() === PAGE && !!job && KINDS.includes(job.kind) && typeof job.id === 'string' && /^[\w-]{1,64}$/.test(job.id)
  && typeof job.query === 'string' && !!job.query.trim() && job.query.length <= 200;

async function find(page, asked) {
  if (!ours(page, asked)) return {status: 'denied'};
  const job = {kind: asked.kind, id: asked.id, query: asked.query};
  const r = await run(await document_of(page), job, 'find');
  if (!r) return gone(page, job);
  return r.status === 'ok' ? {status: 'ok', untrusted: true, id: job.id, text: r.text} : {status: r.status};
}

async function confirm(page, asked, redeem) {
  if (!ours(page, asked) || !WRITES.includes(asked.kind)) return {status: 'denied'};
  const job = {kind: asked.kind, id: asked.id, query: asked.query}, key = job.kind + ':' + job.id;
  if (pressed.has(key)) return {status: 'unconfirmed'};
  const doc = await document_of(page), before = await run(doc, job, 'view');
  if (!before) return gone(page, job);
  if (before.status !== 'ok') return {status: before.status};
  let yes = false;
  try { yes = await redeem(Object.freeze({...job, text: before.text})); } catch { /* no answer is no */ }
  if (yes !== true) return {status: 'denied'};
  const now = await run(doc, job, 'view', {text: before.text});      // the decision took time: the same document, the same words
  if (!now) return gone(page, job);
  if (now.status !== 'ok') return {status: now.status};
  if (pressed.has(key)) return {status: 'unconfirmed'};
  pressed.add(key);
  const end = await run(doc, job, 'press', {text: before.text});
  if (end && end.status !== 'unconfirmed') pressed.delete(key);            // verified, or refused before the press
  return {status: end ? end.status : 'unconfirmed'};
}

module.exports = {find, confirm};
