// Work guardrails (web 0.58.5 hotfix 12, Dec 22 2026). Broker side: work_shape.py (the task's shape, in code), agent_tune.py (the
// transfer setup; helpers on the routine model), handover.py (records kept in full, the packet, the notes file), heavy.py (the gate).
//
// Why. T-157 (Dec 22): "transcribe this email conversation ... take a look at my iCloud correspondence with Dana and Harbor Rentals
// ... fold this into a task packet ... so I can analyze this further with Codex" ran as research: Document analyst on Sonnet, three
// Sonnet helpers, a GPT verifier, budget $4.50. It spent $5.30 and delivered nothing. Read from its record and the engine's code:
//   1. Models moved the text. Every session is told to save each source as a note, so the helpers RETYPED the emails: 70 notes,
//      158,000 characters, written as model output and then re-read as input by every later call of the same session.
//   2. The same records were read and noted two and three times (INBOX 62205 by two helpers and twice by one; Sent 449, 452-457, 459
//      by both mail helpers). Helpers shared searches (0.57.2) but not reads.
//   3. Nothing bounded the scope. One helper went from Dec 22 back to October (52 notes, a 19-page attachment).
//   4. The budget was checked only between the LEAD's sessions. Helpers and the verifier were never checked, so $4.50 became $5.30.
//   5. The verifier (on another provider's mid tier) saw 24,000 of the 158,000 characters of notes and opened more mail itself.
//   6. The lead HAD finished the packet. The verifier found issues, the answer was set aside for a fix round, the budget check
//      then stopped the task, and budgetStop() replaced the finished answer with "reached its budget before finishing".
// T-158 ("just show me the 70 notes") then became a second research task, because nothing in code could hand over saved notes.
//
// What this module does, all in code (no model decides any of it):
//   RECORDS BY REFERENCE  every full read of the owner's records in a task session is kept by the broker (handover.py asset_add) the
//                         moment the tool returns. The model cites R#; it never retypes a record. A packet is built in code.
//   NOTE GUARD            a note that copies a kept record is refused: a note is a pointer (what, when, why, a short quote).
//   NO DOUBLE READS       a record this task already keeps is answered with its R# instead of being read again by a helper.
//   RECORD LIMIT          a task opens at most its limit of records (transfer 30, analysis 60, "research this" 120; a verifier 8).
//   BUDGET INSIDE SESSIONS every model call is charged to its session. Helpers share 60% of the budget; the lead stops gathering
//                         with room left to write; the verifier has 15%. At 110% the running sessions are stopped.
//   NOTHING PAID FOR IS LOST  a task that stops at its budget delivers the answer it had (deepwork.mjs budgetStop), a transfer
//                         task delivers its packet, and /job T-N notes sends any task's saved notes as a file.
// A task planned before this release, a health task and a task packet carry no setup.guard and run exactly as before.
import {sessionKind} from './recall.mjs';
import {GUARD_KEY, CAPTURE_KEY} from './connector-gate.mjs';
import {parseReplaces, applyReplaces} from './agents.mjs';

export const RECORD_TOOLS = new Set(['mail_icloud_read', 'mail_imap_read', 'mail_icloud_attachment_read', 'mail_imap_attachment_read', 'gmail_attachment_read',
  'drive_read_document', 'library_read', 'owner_file_read', 'memory_read', 'activity_get', 'outlook_mail']);
const FREE = /^(?:work_|deep_work_|matter_|date_calc$|health_labs_review$)/;   // never refused: saving, finishing, dates
const SKIP_ARGS = new Set(['limit', 'max_chars', 'session_id', 'whole_conversation', 'query']);
export const SOLO_GATHER = 0.75, FINISH_ROOM = 0.05, VERIFY_ROOM = 0.08, FIX_ROOM = 0.95;
const TEXT_KEEP = 40000, TEXTS_MAX = 240;
const money = x => '$' + Number(x || 0).toFixed(2);
const norm = s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

export function whoIs(key) {
  const k = String(key || ''); let m;
  if ((m = /^agent:main:deepwork-(\d{1,6})-l\d{1,2}$/.exec(k))) return {id: 'T-' + m[1], role: 'lead'};
  if ((m = /^agent:main:deepwork-(\d{1,6})-p([1-9])-l\d{1,2}$/.exec(k))) return {id: 'T-' + m[1], role: 'helper', part: Number(m[2])};
  if ((m = /^agent:main:deepwork-(\d{1,6})-v\d{1,2}$/.exec(k))) return {id: 'T-' + m[1], role: 'verifier'};
  return null;
}
export const fullRead = (tool, args) => RECORD_TOOLS.has(tool) && (tool !== 'outlook_mail' || args?.op === 'open');
export function readKey(tool, args, {page = true} = {}) {
  const a = args && typeof args === 'object' ? args : {};
  const bits = Object.keys(a).sort().filter(k => !SKIP_ARGS.has(k) && (page || k !== 'offset') && ['string', 'number', 'boolean'].includes(typeof a[k])).map(k => k + '=' + String(a[k]).slice(0, 200));
  return tool + '|' + bits.join('|');
}
function resultText(out) {
  if (out == null || out.isError) return '';
  if (typeof out === 'string') return out;
  if (Array.isArray(out.content)) return out.content.filter(c => c && c.type === 'text' && typeof c.text === 'string').map(c => c.text).join('\n');
  if (typeof out.text === 'string') return out.text;
  try { return JSON.stringify(out); } catch { return ''; }
}
const plainArgs = a => { const o = {}; if (a && typeof a === 'object') for (const [k, v] of Object.entries(a)) if (['string', 'number', 'boolean'].includes(typeof v)) o[k] = typeof v === 'string' ? v.slice(0, 200) : v; return o; };

// How much of a note is a word-for-word copy of one kept record: ten-word runs of the note found in the record's text.
export function copiedShare(note, texts) {
  const w = norm(note).split(' ').filter(Boolean);
  if (w.length < 60) return {share: 0, r: null};
  const runs = []; for (let i = 0; i + 10 <= w.length; i += 5) runs.push(w.slice(i, i + 10).join(' '));
  let best = {share: 0, r: null};
  for (const t of texts || []) {
    let hit = 0; for (const run of runs) if (t.norm.includes(run)) hit++;
    const share = hit / runs.length;
    if (share > best.share) best = {share, r: t.r};
  }
  return best;
}

// ---------------------------------------------------------------- what the sessions are told
export function scopeLine(job) {
  const g = job?.setup?.guard; if (!g) return '';
  const w = g.window, cap = job.records_cap || g.records_cap;
  const period = w?.all ? 'The owner asked for all of it: go back as far as the records go.' :
    w ? `The owner named the period: ${w.words}. Open records from that period (and what they quote); nothing older.` :
    'The request names no period. Take the latest exchange on each thread it names (the newest messages and what they quote). Do not work back through older history: if older records look needed, name them in your result and let the owner ask.';
  return `SCOPE (PROCURATOR enforces the limit): ${period} This task may open at most ${cap} records; past that the read tools refuse.`;
}
export const NOTE_RULE = (legTimeoutS = 1200) => `After each source, save a work_note that is a POINTER, never a copy: what the record is, its date, why it matters, and at most three short quotes you rely on, with its R number. PROCURATOR keeps the full text of every email, file and document you open, at the moment you open it, and puts those records into the deliverable in code: retyping one costs the owner money and is refused. This session can end at any moment (about ${Math.round(legTimeoutS / 60)} minutes, or a restart); a pointer note is enough to carry on.`;
const ask = job => `OWNER'S REQUEST (their words):\n${job.request}\n${job.context ? '\nTHE CONVERSATION BEFORE IT (it shows what the owner has in mind; stay within it):\n' + job.context + '\n' : ''}${job.deliverable ? '\nDELIVERABLE THEY WANT: ' + job.deliverable + '\n' : ''}`;
export function transferText(job, n, {legTimeoutS = 1200, notes = '', sheet = ''} = {}) {
  const kept = job.records || 0;
  return `RECORDS TASK — background task ${job.id}, session ${n}: "${job.title}".
The owner asked for records of theirs to be gathered and handed over as they are. You do NOT analyze them, summarize them or answer anything. You find the records and open each one once; PROCURATOR copies the full text of everything you open and builds the packet file itself, in code. The owner is not reading this session.

${ask(job)}
${scopeLine(job)}
${sheet ? '\n' + sheet + '\n' : ''}
${notes ? 'NOTES SAVED SO FAR (do not open those records again):\n' + notes : 'NOTES SAVED SO FAR: none, this is the first session.'}

HOW TO WORK
1. Find the records the request names (a few searches: the names, the other side's address, the subject, the dates). For an attachment, a scanned letter or a PDF the request names, open it with its reader.
2. OPEN IN FULL each record the request needs, once${kept ? ` (${kept} kept so far)` : ''}. Follow next_offset to the end of a long one. A search result list is not kept: open the items. Never retype, quote at length or summarize a record, and never open one twice.
3. After every few records save one short work_note: one line per record (R number, what it is, its date). ${Math.round(legTimeoutS / 60)} minutes at most; the note keeps the next session from opening the same records.
4. Stop when you have what the request names. More is not better.
5. A page or image whose text does not come through (a scanned letter): read it with the tools you have and put its text in ONE note headed "Transcription: <what it is>", marked with how sure the reading is. That is the only text you type yourself.
6. Finish with work_finish (status done). Its result is a short index for the owner, never an analysis: one line per record (R number, what it is, from whom, its date), then a list headed MISSING with what you looked for and did not find or did not open. Then reply DONE.
7. If you cannot reach the records at all (a sign-in), call work_finish with status needs_owner and say exactly what is missing.`;
}
export function recordsBlock(r) {
  if (!r?.records) return '';
  return `RECORDS THIS TASK KEEPS IN FULL (${r.records}; PROCURATOR copied each one when it was opened). Cite a record by its R number. Do not open one again to copy or note it; open it again only to read a passage you must reason about.\n${r.text}`;
}

// ---------------------------------------------------------------- "show me the notes" as the whole message
export function notesIntent(text) {
  const raw = String(text ?? '').trim(); if (!raw || raw.length > 90 || raw.includes('\n')) return null;
  const m = /^(?:(?:just|please|pls|ok|okay|now|can you|could you)[ ,]+)*(?:show|send|give|export|get|post)(?: me)?(?: all)?(?: of)?(?: the| its| their| those| these| my)?(?: \d{1,4})?(?: saved| full| complete| raw)? notes(?: (?:of|for|from|in|on)(?: task)? ?t-?(\d{1,6}))?(?: (?:as a file|here|please|now))*[.!?]*$/i.exec(raw);
  if (m) return {id: m[1] ? 'T-' + m[1] : null};
  // 0.59.2: the same in Spanish ("muéstreme las notas", "envíame todas las notas de la T-12")
  const e = raw.normalize('NFD').replace(/[\u0300-\u036f\u00a1\u00bf]/g, '');
  const n = /^(?:(?:por favor|porfa|ok|vale|ahora|solo|puede|puedes)[ ,]+)*(?:muestra|muestre|ensena|ensene|manda|mande|envia|envie|da|de|exporta|exporte|mostrar|ensenar|mandar|enviar)(?:me)?(?: tod[oa]s)? (?:las|sus|tus|esas|mis)(?: \d{1,4})? notas(?: (?:guardadas|completas))?(?: (?:de|en)(?: la)?(?: tarea)? ?t-?(\d{1,6}))?(?: (?:en un archivo|como archivo|aqui|por favor|ahora))*[.!?]*$/i.exec(e);
  return n ? {id: n[1] ? 'T-' + n[1] : null} : null;
}

export class WorkGuard {
  constructor({dw, call, log = m => console.log('[procurator-web] guard: ' + m)} = {}) { this.dw = dw; this.call = call; this.log = log; this.state = new Map(); }
  st(id) { let s = this.state.get(id); if (!s) { s = {keys: new Map(), bases: new Set(), texts: [], pointed: new Set(), verifier: 0, maxR: 0}; this.state.set(id, s); if (this.state.size > 60) this.state.delete(this.state.keys().next().value); } return s; }
  guardOf(job) { const g = job?.setup?.guard; return g && !job.setup.health && job.kind !== 'packet' && job.heavy?.phase !== 'prep' ? g : null; }
  publish(registry = globalThis) {
    registry[GUARD_KEY] = (key, tool, args) => this.pre(key, tool, args);
    // The prep run's own capture (heavy.mjs) stays first; a second publish replaces this guard's wrapper instead of stacking on it.
    const cur = registry[CAPTURE_KEY], prev = cur && cur.workguardInner !== undefined ? cur.workguardInner : cur;
    const both = (key, tool, args, out) => { try { if (typeof prev === 'function') prev(key, tool, args, out); } catch { } this.capture(key, tool, args, out); };
    both.workguardInner = typeof prev === 'function' ? prev : null;
    registry[CAPTURE_KEY] = both;
    return this;
  }

  // ---- budget shares
  share(job, who) {
    const g = this.guardOf(job), budget = Number(job?.setup?.budget_usd) || 0; if (!g || !budget) return null;
    const by = job.spent_by || {}, ver = job.setup.verifier?.on ? g.verify_share : 0;
    if (who.role === 'helper') { const n = Math.max(1, (job.parts || []).length); return {limit: budget * g.gather_share / n, used: by['p' + who.part] || 0, what: 'its share of the task\'s budget'}; }
    if (who.role === 'verifier') return {limit: budget * g.verify_share, used: by.verifier || 0, what: 'the share of the budget kept for checking'};
    const solo = !(job.parts || []).length;
    return {limit: budget * Math.min(solo ? SOLO_GATHER : 1, 1 - Math.max(ver, FINISH_ROOM)), used: job.spent_usd || 0, what: 'the part of its budget meant for gathering'};
  }
  partOver(job, k) { const s = this.share(job, {role: 'helper', part: k}); return !!s && s.used >= s.limit; }
  noRoomToVerify(job) { const b = Number(job?.setup?.budget_usd) || 0; return !!this.guardOf(job) && b > 0 && b - (job.spent_usd || 0) < b * VERIFY_ROOM; }
  noRoomToFix(job) { const b = Number(job?.setup?.budget_usd) || 0; return !!this.guardOf(job) && b > 0 && (job.spent_usd || 0) >= b * FIX_ROOM; }

  // Called from DeepWork.spend with the live cache record: charge the session, and stop the running sessions at the hard limit.
  onSpend(j, sessionKey, cost) {
    const who = whoIs(sessionKey); if (!who || !j) return;
    const k = who.role === 'helper' ? 'p' + who.part : who.role;
    j.spent_by = {...(j.spent_by || {}), [k]: Math.round((((j.spent_by || {})[k] || 0) + cost) * 10000) / 10000};
    const g = this.guardOf(j), budget = Number(j.setup?.budget_usd) || 0;
    if (!g || !budget || j.hard_stop || j.status !== 'running' || (j.spent_usd || 0) < budget * (g.hard || 1.1)) return;
    j.hard_stop = this.dw.now();
    const runs = [j.legs?.[j.legs.length - 1], ...(j.parts || []).map(p => p.legs?.[p.legs.length - 1])].filter(l => l && l.outcome === 'running').map(l => ({sessionKey: l.session, ...(l.run_id ? {runId: l.run_id} : {})}));
    if (j.phase === 'verifying') runs.push({sessionKey: `agent:main:deepwork-${j.n}-v${j.verify_runs || 1}`});
    this.log(`${j.id} passed ${Math.round((g.hard || 1.1) * 100)}% of its budget (${money(j.spent_usd)} of ${money(budget)}): stopping ${runs.length} session(s)`);
    for (const r of runs) void Promise.resolve().then(() => this.dw.gateway('chat.abort', r, 20000)).catch(() => { });
  }

  // ---- before a tool runs in a task session (connector-gate.mjs GUARD_KEY). Never throws; null lets the call run.
  pre(sessionKey, tool, args) {
    try {
      const who = whoIs(sessionKey); if (!who || FREE.test(String(tool || ''))) return null;
      const job = this.dw.get(who.id), g = this.guardOf(job); if (!g || job.status !== 'running') return null;
      const sh = this.share(job, who);
      if (sh && sh.used >= sh.limit) {
        const end = who.role === 'verifier' ? 'Reply now with PASS or ISSUES from what you have checked; say which claims you did not get to.' :
          who.role === 'helper' ? 'Save one last work_note if something is unsaved, then call work_finish with what you found and one line on what is left.' :
          job.setup.shape === 'transfer' ? 'Call work_finish now with the index of what you opened and a MISSING list for the rest; the packet is built from the records already kept.' :
          'Write the deliverable now from your notes and the kept records and call work_finish; list what you did not get to under open_items.';
        return {refuse: `${who.role === 'helper' ? 'This part' : who.role === 'verifier' ? 'The check' : 'This task'} has used ${sh.what} (${money(sh.used)} of ${money(sh.limit)}; the task's budget is ${money(job.setup.budget_usd)}). ${tool} did not run. ${end}`};
      }
      if (!fullRead(tool, args)) return null;
      const st = this.st(job.id), key = readKey(tool, args), base = readKey(tool, args, {page: false});
      const rec = st.keys.get(key);
      if (rec && who.role !== 'verifier' && (who.role === 'helper' || rec.session === sessionKey) && !st.pointed.has(sessionKey + '|' + key)) {
        st.pointed.add(sessionKey + '|' + key);
        return {answer: `ALREADY KEPT: this is record ${rec.r ? 'R' + rec.r : 'already in this task\'s records'}${rec.title ? ' (' + rec.title + ')' : ''}, opened in full by ${rec.by}. PROCURATOR keeps its whole text and puts it into the deliverable in code. ` +
          `Do not read it again and do not copy it into a note: cite it${rec.r ? ' as R' + rec.r : ''}. If your own part cannot go on without reading its text, call ${tool} once more with the same arguments and it is read.`};
      }
      if (who.role === 'verifier') {
        if (!rec && !st.bases.has(base) && st.verifier >= (g.verifier_records || 8)) return {refuse: `A verifier checks, it does not research: you have opened ${st.verifier} records the task did not have, the limit. ${tool} did not run. Reply now with PASS or ISSUES from what you have checked.`};
        return null;
      }
      const cap = Number(job.records_cap) || g.records_cap || 60, have = Math.max(job.records || 0, st.maxR);
      if (!st.bases.has(base) && have >= cap) return {refuse: `This task has opened ${have} records, its limit (${cap}). ${tool} did not run. Finish with what is kept: name what you did not open under MISSING (or open_items). The owner can raise the limit with /job ${job.id} records N.`};
      return null;
    } catch (e) { this.log('guard skipped: ' + String(e?.message || e).slice(0, 120)); return null; }
  }

  // ---- after a tool ran in a task session (CAPTURE_KEY): a full read of the owner's records is kept by the broker
  capture(sessionKey, tool, args, out) {
    try {
      const who = whoIs(sessionKey); if (!who || !fullRead(tool, args)) return;
      const job = this.dw.get(who.id), g = this.guardOf(job); if (!g) return;
      const text = resultText(out); if (!text || text.length < 40) return;
      const st = this.st(job.id), key = readKey(tool, args), base = readKey(tool, args, {page: false});
      const fresh = !st.bases.has(base);
      const by = who.role === 'helper' ? 'part ' + who.part : who.role === 'verifier' ? 'the verifier' : 'this task\'s lead session';
      st.keys.set(key, {r: null, title: '', by, session: sessionKey}); st.bases.add(base);
      if (who.role === 'verifier' && fresh) st.verifier++;
      const cap = Math.min(200, (Number(job.records_cap) || g.records_cap || 60) + (g.verifier_records || 8));
      void this.call('handover_asset_add', {task: job.id, tool, args: plainArgs(args), text: text.slice(0, 400000), mail_text: true, role: who.role, part: who.part || null, cap}, true)
        .then(r => {
          const n = Number(r?.r) || null;
          st.keys.set(key, {r: n, title: String(r?.title || '').slice(0, 120), by, session: sessionKey});
          if (n && st.texts.length < TEXTS_MAX) st.texts.push({r: n, norm: norm(text).slice(0, TEXT_KEEP)});
          if (n && n > st.maxR) st.maxR = n;
          if (n) { const j = this.dw.get(job.id); if (j && (j.records || 0) < st.maxR) { j.records = st.maxR; this.dw.save(j); } }
        })
        .catch(e => this.log('a record was not kept: ' + String(e?.message || e).slice(0, 120)));
    } catch { /* keeping a record never touches the tool call */ }
  }

  // ---- work_note: a note is a pointer. Returns the refusal text, or null.
  noteProblem(job, heading, text) {
    const g = this.guardOf(job); if (!g) return null;
    const limit = g.note_chars || 1200, t = String(text || '');
    if (t.length <= limit) return null;
    if (/^transcription\b/i.test(String(heading || ''))) return null;   // a scanned page read by eye: the one text a session types itself
    if (job.setup.shape === 'transfer') return `Not saved: in this task a note is one line per record (at most ${limit} characters). PROCURATOR already keeps the full text of everything you opened and builds the packet from it. Save the R numbers with what each is and its date.`;
    const c = copiedShare(t, this.st(job.id).texts);
    if (c.share >= 0.5) return `Not saved: about ${Math.round(c.share * 100)}% of this note is record R${c.r} word for word. PROCURATOR already keeps that record in full and adds it to the deliverable in code. Save a pointer instead (at most ${limit} characters): what it is, its date, why it matters, and up to three short quotes, citing R${c.r}.`;
    return null;
  }

  // ---- the packet of a transfer task, built and posted by the broker; then the task is delivered
  async finishTransfer(job, {partial = ''} = {}) {
    const dw = this.dw, j = dw.get(job.id); if (!j || j.packet?.file) return false;
    // It could not reach the records at all (a sign-in): its own words go out; an empty packet would say nothing.
    if (j.status === 'needs_owner' && !partial && !j.budget_stop && !Math.max(j.records || 0, this.st(j.id).maxR)) { j.settled = true; dw.save(j); await dw.deliver(j); return true; }
    const index = String(j.result || j.draft_result || (j.notes || []).filter(n => n.leg > 0).slice(-8).map(n => `${n.heading}\n${n.text}`).join('\n\n') || '').slice(0, 12000);
    let r = null, err = '';
    try { r = await this.call('handover_packet_send', {id: j.id, index, partial}, true); } catch (e) { err = String(e?.message || e).slice(0, 200); }
    const k = dw.get(j.id) || j, stays = k.status === 'needs_owner' && !partial && !k.budget_stop;
    k.packet = r ? {file: r.file, records: r.records, chars: r.chars, at: dw.now()} : {error: err, at: dw.now()};
    const kinds = Object.entries(r?.kinds || {}).map(([a, b]) => `${b} ${a}`).join(', ');
    const head = r ? `The packet is in this chat as ${r.file}: ${r.records} of your records in full${kinds ? ' (' + kinds + ')' : ''}, ${Number(r.chars).toLocaleString('en-US')} characters, copied by code, with an index and a chronology.${r.records ? '' : ' No record could be opened in full; the file says what was looked for.'}` :
      `The packet could not be posted here (${err}). Its records are kept: /job ${k.id} packet sends it again.`;
    delete k.waiting; delete k.budget_stop; delete k.error;
    Object.assign(k, {status: stays ? 'needs_owner' : 'done', result_status: stays ? 'needs_owner' : 'done', settled: true, delivered: false, finished: new Date(dw.now()).toISOString(), finished_ms: dw.now(),
      result: [head, partial ? `The gathering stopped early: ${partial}. The packet has what was opened until then.` : null, index ? '\n' + index.slice(0, 2800) : null, `\nIt opens as it is in Codex, ChatGPT or Claude. Again: /job ${k.id} packet.`].filter(Boolean).join('\n')});
    dw.save(k); await dw.deliver(k);
    return true;
  }
  async sendPacket(id) { const r = await this.call('handover_packet_send', {id}, true); return `${id}: the packet is in this chat as ${r.file} (${r.records} record${r.records === 1 ? '' : 's'} in full, ${Number(r.chars).toLocaleString('en-US')} characters). Nothing was run to make it.`; }
  async sendNotes(id) {
    const r = await this.call('handover_notes_send', {id}, true);
    return `${id}: its ${r.notes} saved note${r.notes === 1 ? '' : 's'} ${r.notes === 1 ? 'is' : 'are'} in this chat as ${r.file}, in order and in full (${Number(r.chars).toLocaleString('en-US')} characters)${r.has_answer ? ', with the answer it had written' : ''}. This is the saved record: no model ran and nothing was spent.`;
  }
  // A task that stopped at its budget while an answer it had written was set aside for a fix round (before this release): deliver it.
  async deliverDraft(id) {
    const dw = this.dw, j = dw.get(id);
    if (!j) return `No task ${id}.`;
    if (!j.draft_result) return `${j.id} has no set-aside answer. /job ${j.id} notes sends what it saved.`;
    if (j.result && !j.budget_stop) return `${j.id} already delivered its answer (/job ${j.id} full).`;
    const done = await dw.deliverSetAside(j, `it had reached its budget of ${money(j.setup?.budget_usd)} before the verifier's fixes could be worked in`);
    return done ? `${j.id}: the answer it had written is being sent now, with the verifier's issues. Nothing was run to make it.` : `${j.id}: the answer could not be sent now; try again in a moment.`;
  }
}

export function registerWorkGuard(api, {dw, call, ownerContext} = {}) {
  const guard = new WorkGuard({dw, call}).publish();
  dw.guard = guard;
  const ownersTurn = ctx => {
    if (!ctx || ctx.agentId !== 'main' || sessionKind(ctx.sessionKey) !== 'chat') return false;
    const named = ctx.senderId != null || ctx.channel != null || ctx.isAuthorizedSender != null;
    if (!named) return ctx.sessionKey === 'agent:main:main';
    try { ownerContext(ctx); return true; } catch { return false; }
  };
  // "show me the notes" as the whole message: the saved notes of the task named, or of the newest task that has any. No model call.
  try {
    api.on?.('before_agent_reply', async (event, ctx) => {
      try {
        if (!ownersTurn(ctx)) return;
        const it = notesIntent(event?.cleanedBody ?? event?.body ?? event?.text ?? event?.prompt); if (!it) return;
        if (!dw.loaded) await dw.load();
        const j = it.id ? (dw.get(it.id) || await dw.archivedTask(it.id)) : dw.tasks().find(x => (x.notes || []).length && !x.setup?.health);
        if (!j || !(j.notes || []).length) return;
        return {handled: true, reply: {text: await guard.sendNotes(j.id)}};
      } catch (e) { guard.log('a notes request was left to the assistant: ' + String(e?.message || e).slice(0, 120)); return; }
    }, {eligibleTriggers: ['user'], priority: 92, registrationId: 'procurator-work-notes'});
  } catch (e) { console.warn('[procurator-web] notes intent not registered: ' + (e?.message || e)); }
  return guard;
}
export {parseReplaces, applyReplaces};
