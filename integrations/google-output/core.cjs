'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { promisify } = require('node:util');
const net = require('node:net');
const execFile = promisify(require('node:child_process').execFile);
const BASE = '/opt/procurator';
const FOLDER = 'application/vnd.google-apps.folder';
const DOC = 'application/vnd.google-apps.document';
const tools = [
  { name: 'workspace_info', description: 'Get the assistant output folder link and write boundaries.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'workspace_create_document', description: 'Create a NEW Google Doc in the assistant workspace. Supply structured literal text, not HTML or Markdown. Up to 60,000 characters; for a longer doc, or emails copied word for word, use workspace_draft_add then workspace_draft_create. Saves a request record and verifies the document text and folder. Reuse request_id for retries; never issue a new request_id to retry an uncertain outcome. Does not edit an existing document.', inputSchema: { type: 'object', properties: {
    request_id: { type: 'string', description: 'Stable unique ID for this exact owner-requested action; reuse unchanged on retries.' },
    title: { type: 'string', description: 'The document\'s name in Drive. It is not written into the document unless title_in_body is true.' },
    title_in_body: { type: 'boolean', description: 'Also write the title as a heading at the top of the document. Only when the owner wants a visible heading; omit for supplied text (default false).' },
    intro: { type: 'string' }, folder_id: { type: 'string', description: 'Optional destination inside the assistant workspace; omit for its root.' },
    sections: { type: 'array', minItems: 1, maxItems: 20, items: { type: 'object', properties: { heading: { type: 'string' }, paragraphs: { type: 'array', items: { type: 'string' } }, bullets: { type: 'array', items: { type: 'string' } } }, additionalProperties: false } },
  }, required: ['request_id', 'title', 'sections'], additionalProperties: false } },
  // 0.56.3 (T-72): a doc the assistant made can be changed. Only the commands already allowed are used (upload, move): the revised
  // text becomes a new doc with the same name in the same folder, and the earlier version moves to the workspace's
  // "Earlier versions" folder. Nothing is deleted and nothing outside the workspace is touched.
  { name: 'workspace_revise_document', description: 'Change a Google Doc that is in the assistant workspace (one the assistant made there): supply the COMPLETE new text, structured as for workspace_create_document. The revised doc gets the same name and folder and a new link; the earlier version moves to the "Earlier versions" folder (nothing is deleted). Use it only to rewrite a short doc; to correct text in a doc, and always for a long doc, use workspace_edit_document instead (no retyping, same link). Cannot change files outside the workspace. Reuse request_id for retries.', inputSchema: { type: 'object', properties: {
    request_id: { type: 'string', description: 'Stable unique ID for this exact owner-requested change; reuse unchanged on retries.' },
    file_id: { type: 'string', description: 'The doc to revise (inside the assistant workspace).' },
    title: { type: 'string', description: 'Optional new name; omit to keep the current one.' },
    title_in_body: { type: 'boolean', description: 'Write the title as a heading at the top. Default false.' },
    intro: { type: 'string' },
    sections: { type: 'array', minItems: 1, maxItems: 20, items: { type: 'object', properties: { heading: { type: 'string' }, paragraphs: { type: 'array', items: { type: 'string' } }, bullets: { type: 'array', items: { type: 'string' } } }, additionalProperties: false } },
  }, required: ['request_id', 'file_id', 'sections'], additionalProperties: false } },
  { name: 'workspace_create_folder', description: 'Create a subfolder inside the assistant workspace. Reuse the same request_id on retries.', inputSchema: { type: 'object', properties: { request_id: { type: 'string' }, name: { type: 'string' }, parent_folder_id: { type: 'string' } }, required: ['request_id', 'name'], additionalProperties: false } },
  { name: 'workspace_move_file', description: 'Move one existing file between folders INSIDE the assistant workspace. Cannot import from outside, move the workspace root, change sharing, or delete anything. Reuse request_id on retries.', inputSchema: { type: 'object', properties: { request_id: { type: 'string' }, file_id: { type: 'string' }, destination_folder_id: { type: 'string' } }, required: ['request_id', 'file_id', 'destination_folder_id'], additionalProperties: false } },  // 0.58.5 hotfix 1 (Dec 21, T-139 to T-143): five tasks in a row could not finish a 57,087-character transcript. A correction
  // meant retyping the whole doc through workspace_revise_document (no model would, rightly), and the finished doc could not be
  // put in the owner's case folder. The three tools below close that: the server applies exact replacements to the doc in
  // place, copies a doc, and moves a finished file into a folder of the owner's own.
  { name: 'workspace_edit_document', description: 'Correct a Google Doc the assistant made WITHOUT retyping it: exact find-and-replace, applied to the doc in place by the server (same link, formatting kept, any length). Use this for every correction to an existing doc, and always for a long one; never retype a long doc to fix it. Each edit: find = the text exactly as it stands in the doc now (case-sensitive, inside one paragraph), replace = the new text (empty deletes it), occurrences = how many times find appears in the doc now (default 1); every occurrence is replaced. If any count is off, NOTHING is changed and the real counts come back, so read the doc first (drive_read_document). A copy of the doc as it was is kept in "Earlier versions". Works on docs in the assistant workspace and on docs the assistant put in an owner folder with workspace_deliver_file. Reuse request_id for retries.', inputSchema: { type: 'object', properties: {
    request_id: { type: 'string', description: 'Stable unique ID for this exact set of edits; reuse unchanged on retries.' },
    file_id: { type: 'string', description: 'The Google Doc to correct.' },
    edits: { type: 'array', minItems: 1, maxItems: 40, description: 'Applied in order; each sees the result of the ones before it.', items: { type: 'object', properties: {
      find: { type: 'string', description: 'Exact text as it is in the doc now: same case, spacing and punctuation, no line break. Long enough to be unique unless every occurrence should change.' },
      replace: { type: 'string', description: 'What to put there instead. Empty string removes the text.' },
      occurrences: { type: 'integer', minimum: 1, maximum: 500, description: 'How many times find appears now (default 1). All are replaced; a different count changes nothing.' },
    }, required: ['find', 'replace'], additionalProperties: false } },
  }, required: ['request_id', 'file_id', 'edits'], additionalProperties: false } },
  { name: 'workspace_copy_document', description: 'Make a copy of a Google Doc, with a new name, in the assistant workspace: the whole doc is copied by Google, nothing is retyped. Use it to start a final version from a draft (then correct the copy with workspace_edit_document), or to work on a copy of a doc of the owner\'s without touching the original. The source may be any Google Doc in the owner\'s Drive; it is never changed. Reuse request_id for retries.', inputSchema: { type: 'object', properties: {
    request_id: { type: 'string' }, file_id: { type: 'string', description: 'The Google Doc to copy.' },
    title: { type: 'string', description: 'Name of the copy.' },
    folder_id: { type: 'string', description: 'Optional destination inside the assistant workspace; omit for its root.' },
  }, required: ['request_id', 'file_id', 'title'], additionalProperties: false } },
  { name: 'workspace_deliver_file', description: 'Put a finished file from the assistant workspace into a folder of the owner\'s own Drive that the owner named (for example their case or project folder). The file is moved, not copied: same link, and it leaves the workspace. The folder must be the owner\'s own and private (a folder shared with other people, a shared drive or a shortcut is refused, because filing there would share the file). Finish the file first; afterwards only workspace_edit_document can still correct a doc. Nothing outside the workspace is ever changed, replaced or deleted. Reuse request_id for retries.', inputSchema: { type: 'object', properties: {
    request_id: { type: 'string' }, file_id: { type: 'string', description: 'A file in the assistant workspace.' },
    destination_folder_id: { type: 'string', description: 'The owner\'s folder (its Drive ID, from drive_search or the folder link).' },
  }, required: ['request_id', 'file_id', 'destination_folder_id'], additionalProperties: false } },
  // 0.58.5 hotfix 6 (T-150, Dec 21): a verbatim record of correspondence could not be made. One email alone held 65,365 characters;
  // workspace_create_document takes 60,000 characters retyped by the model in one call. A long document is now built on the server
  // in parts that persist across work sessions: the agent's own sections, and emails whose whole text the server copies in from the
  // mail service (read-only), so nothing is retyped. Then one call makes the Google Doc and checks it.
  { name: 'workspace_draft_add', description: 'Build a LONG document on the server in parts, before it becomes Google Docs: add your own sections and/or emails whose COMPLETE text the server copies in verbatim from the mailbox (iCloud, or a Gmail/Yahoo/AOL mailbox connected by app password), with include_attachments to copy the text of each attachment too (PDF incl. scans, Word, Excel; pictures are named). Nothing is retyped and no doc is made yet. Add in any order (workspace_draft_create puts emails in date order). Call it as often as needed with the same draft_id (each call: up to 20 sections and 6 emails; a draft holds up to 6,000,000 characters and is kept across work sessions); then workspace_draft_create. Each email gets a heading and its From, To, Cc, Date, Subject and attachment names. The owner\'s own records, health details included, may go into the owner\'s own Drive (owner setting /drivehealth, on unless they turned it off): if an earlier attempt was refused for health details, add those emails again now; a refusal names the setting when it is off.', inputSchema: { type: 'object', properties: {
    request_id: { type: 'string', description: 'Stable unique ID for this addition; reuse unchanged on retries (a repeat adds nothing twice).' },
    draft_id: { type: 'string', description: 'Name of the draft, the same in every call for one document (6 to 64 letters, digits, - or _), e.g. harbor-icloud-record.' },
    title: { type: 'string', description: 'The document\'s name in Drive (can be given in any call; the last one counts).' },
    sections: { type: 'array', maxItems: 20, items: { type: 'object', properties: { heading: { type: 'string' }, paragraphs: { type: 'array', items: { type: 'string' } }, bullets: { type: 'array', items: { type: 'string' } } }, additionalProperties: false } },
    emails: { type: 'array', maxItems: 6, description: 'Emails to copy in whole, in this order, after the sections of this call.', items: { type: 'object', properties: {
      account: { type: 'string', enum: ['icloud', 'imap'] }, mailbox: { type: 'string', description: 'imap only: the mailbox id from mail_accounts.' },
      folder_id: { type: 'string', description: 'inbox or the f_... folder id from the listing.' }, uidvalidity: { type: 'string' }, uid: { type: 'string' },
      include_attachments: { type: 'boolean', description: 'Also copy the text of every attachment of this email, after its body (read by the document reader; pictures are named, not read).' },
    }, required: ['account', 'uidvalidity', 'uid'], additionalProperties: false } },
  }, required: ['request_id', 'draft_id'], additionalProperties: false } },
  { name: 'workspace_draft_create', description: 'Make Google Docs from a draft built with workspace_draft_add: your sections first, then every email in date order (order added keeps the order of your calls). A draft over about 850,000 characters becomes several docs (Part 1 of N, Part 2 of N...), split between emails. Each doc is read back and checked, and the answer gives every link. Optional destination_folder_id: a PRIVATE folder of the owner\'s own (as for workspace_deliver_file) to put them in straight away. If it stops part-way, call it again: docs already made are kept and not made twice. The draft cannot be added to afterwards.', inputSchema: { type: 'object', properties: {
    request_id: { type: 'string' }, draft_id: { type: 'string' },
    title: { type: 'string', description: 'Optional: overrides the draft\'s title.' },
    folder_id: { type: 'string', description: 'Optional destination inside the assistant workspace; omit for its root.' },
    destination_folder_id: { type: 'string', description: 'Optional: a private folder of the owner\'s own to put the finished docs in (they then leave the assistant workspace).' },
    order: { type: 'string', enum: ['date', 'added'], description: 'date (default): emails sorted by their Date header; added: the order of your workspace_draft_add calls.' },
  }, required: ['request_id', 'draft_id'], additionalProperties: false } },
];
for (const tool of tools) tool.annotations = {
  readOnlyHint: tool.name === 'workspace_info',
  destructiveHint: ['workspace_move_file', 'workspace_edit_document', 'workspace_deliver_file', 'workspace_draft_create'].includes(tool.name),
  idempotentHint: true,
  openWorldHint: true,
};

function object(value, allowed) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || Object.keys(value).some(k => !allowed.includes(k))) throw new Error('Unexpected or invalid tool fields.');
}
function text(value, label, max = 20000) {
  if (typeof value !== 'string' || !value.trim() || value.length > max || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(value)) throw new Error(`Invalid ${label}.`);
  return value;
}
function id(value) { if (typeof value !== 'string' || !/^[A-Za-z0-9_-]{10,200}$/.test(value)) throw new Error('Invalid Drive identifier.'); return value; }
function escape(value) { return value.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function canonical(value) { return JSON.stringify(value && typeof value === 'object' ? Array.isArray(value) ? value.map(v => JSON.parse(canonical(v))) : Object.fromEntries(Object.keys(value).sort().map(k => [k, JSON.parse(canonical(value[k]))])) : value); }
function strings(value) { return typeof value === 'string' ? [value] : value && typeof value === 'object' ? Object.values(value).flatMap(strings) : []; }
function normalized(value) { return value.normalize('NFC').replace(/\s+/g, ' ').trim(); }
// The text of a doc as `docs cat --json` returns it: its text field (or each tab's), else every string in the answer.
function bodyText(data) {
  if (typeof data === 'string') return data;
  for (const d of [data, data && data.document, data && data.result, data && data.data]) {
    if (!d || typeof d !== 'object') continue;
    for (const key of ['text', 'content', 'body']) if (typeof d[key] === 'string') return d[key];
    if (Array.isArray(d.tabs)) {
      const parts = d.tabs.map(t => t && (typeof t.text === 'string' ? t.text : t.content)).filter(x => typeof x === 'string');
      if (parts.length) return parts.join('\n');
    }
  }
  return strings(data).reduce((longest, x) => x.length > longest.length ? x : longest, '');   // unknown shape: the body is the longest string
}
function occurrencesOf(haystack, needle) { return haystack.split(needle).length - 1; }
// The number of replacements gog reports, when its answer carries one (the shape is not relied on: the doc is read back anyway).
function reportedCount(data) {
  for (const d of [data, data && data.result, data && data.data]) {
    if (!d || typeof d !== 'object') continue;
    for (const key of ['replacements', 'occurrencesChanged', 'occurrences_changed', 'replaced', 'count']) if (Number.isInteger(d[key])) return d[key];
  }
  return null;
}
function editList(edits) {
  if (!Array.isArray(edits) || !edits.length || edits.length > 40) throw new Error('Provide 1 to 40 edits.');
  return edits.map((e, i) => {
    const n = i + 1;
    object(e, ['find', 'replace', 'occurrences']);
    if (typeof e.find !== 'string' || !e.find.trim() || e.find.length > 2000 || /[\x00-\x1f]/.test(e.find)) throw new Error(`Edit ${n}: find must be 1 to 2,000 characters of text from inside one paragraph (no line break). Split a change that spans paragraphs into one edit per paragraph.`);
    if (typeof e.replace !== 'string' || e.replace.length > 20000 || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(e.replace)) throw new Error(`Edit ${n}: replace must be text of at most 20,000 characters (empty to delete).`);
    if (e.find === e.replace) throw new Error(`Edit ${n}: find and replace are the same text.`);
    const occurrences = e.occurrences === undefined ? 1 : e.occurrences;
    if (!Number.isInteger(occurrences) || occurrences < 1 || occurrences > 500) throw new Error(`Edit ${n}: occurrences must be a whole number from 1 to 500.`);
    return { find: e.find, replace: e.replace, occurrences };
  });
}
function documentHtml(args) {
  text(args.title, 'title', 200);
  if (!Array.isArray(args.sections) || !args.sections.length || args.sections.length > 20) throw new Error('Provide 1 to 20 document sections.');
  if (args.title_in_body !== undefined && typeof args.title_in_body !== 'boolean') throw new Error('title_in_body must be true or false.');
  // 0.56.3 (T-72): the name is the Drive file name; a heading in the body only when asked (it was always added before).
  const expected = args.title_in_body ? [args.title] : [];
  let html = args.title_in_body ? `<h1>${escape(args.title)}</h1>` : '';
  const paragraph = s => { text(s, 'document paragraph'); expected.push(s); return `<p>${escape(s).replace(/\r?\n/g, '<br>')}</p>`; };
  if (args.intro !== undefined) html += paragraph(args.intro);
  for (const section of args.sections) {
    object(section, ['heading', 'paragraphs', 'bullets']);
    if (section.heading !== undefined) { text(section.heading, 'heading', 200); expected.push(section.heading); html += `<h2>${escape(section.heading)}</h2>`; }
    if (!['paragraphs', 'bullets'].some(k => Array.isArray(section[k]) && section[k].length)) throw new Error('Each section needs paragraphs or bullets.');
    for (const key of ['paragraphs', 'bullets']) {
      if (section[key] === undefined) continue;
      if (!Array.isArray(section[key]) || section[key].length > 100) throw new Error('Invalid section text list.');
      if (key === 'paragraphs') html += section[key].map(paragraph).join('');
      else html += '<ul>' + section[key].map(s => { text(s, 'bullet'); expected.push(s); return `<li>${escape(s)}</li>`; }).join('') + '</ul>';
    }
  }
  if (!expected.length) throw new Error('The document has no text.');
  if (expected.join('').length > 60000) throw new Error('Over 60,000 characters in one call. Build a long document in parts with workspace_draft_add (any number of calls, up to 900,000 characters), then make it with workspace_draft_create.');
  return { html: '<html><head><meta charset="utf-8"><style>body{font-family:Arial;font-size:11pt}h1,h2{page-break-after:avoid}</style></head><body>' + html + '</body></html>', expected };
}

// 0.38.5 (Nov 18): labeled text — health, presence, camera — must never be written into a third-party store.
// The plugin connector gate cannot cover this server: it runs as an in-gateway MCP process, so gateTool never
// wraps it, and until 0.38.5 its tools were declared under mcp_tools and never reached connector-policy.json.
// The check therefore runs here, at the one chokepoint every write passes, and FAILS CLOSED: if the broker
// cannot be asked, nothing is written. 0.58.5 hotfix 7 (Dec 21, owner's decision after T-151): the audience is 'own_drive', the
// owner's own Drive (this connector writes nowhere else: its workspace folder, or a private folder of the owner's own). Labeled
// details are allowed there unless the owner turns it off (/drivehealth off); then labels.py refuses them as before ('store').
const TOOLS_SOCK = process.env.PROCURATOR_TOOLS_SOCK || '/run/procurator-web/tools.sock';

function socketLabelCheck(tool, text, timeoutMs = 8000) {
  return new Promise((resolve, reject) => {
    const s = net.createConnection(TOOLS_SOCK); let data = '';
    const timer = setTimeout(() => { s.destroy(); reject(new Error('label check timed out')); }, timeoutMs);
    s.on('connect', () => s.write(JSON.stringify({ action: 'health_taint_check',
      args: { tool, text: String(text || '').slice(0, 60000), destination: null, audience: 'own_drive' } }) + '\n'));
    s.on('data', d => {
      data += d;
      if (!data.includes('\n')) return;
      clearTimeout(timer); s.end();
      try { const r = JSON.parse(data.split('\n')[0]); r.ok ? resolve(r.result) : reject(new Error(String(r.error))); }
      catch (e) { reject(e); }
    });
    s.on('error', e => { clearTimeout(timer); reject(e); });
  });
}

// 0.58.5 hotfix 6: emails are read from the mail service's model-facing socket (read-only actions icloud_read and imap_read, which
// its connector gate admits), the same reads mail_icloud_read and mail_imap_read make. The text never passes through the model.
const MAIL_SOCK = process.env.PROCURATOR_MAIL_SOCK || '/run/procurator-mail/drafts.sock';
function socketMailCall(action, args, timeoutMs = 60000) { return unixCall(MAIL_SOCK, action, args, timeoutMs); }
// 0.58.5 hotfix 8: the web service's document reader (doc_page, doc_ingest; declared in documents.json, so its model socket
// admits them), for the text of email attachments: the same reader mail_icloud_attachment_read uses (PDF with OCR, Word, Excel...).
function socketToolsCall(action, args, timeoutMs = 90000) { return unixCall(process.env.PROCURATOR_TOOLS_SOCK || '/run/procurator-web/tools.sock', action, args, timeoutMs); }
function unixCall(sockPath, action, args, timeoutMs) {
  return new Promise((resolve, reject) => {
    const s = net.createConnection(sockPath); const chunks = []; let size = 0, done = false;
    const finish = (fn, v) => { if (done) return; done = true; clearTimeout(timer); s.destroy(); fn(v); };
    const timer = setTimeout(() => finish(reject, new Error('the mail service did not answer in time')), timeoutMs);
    s.on('connect', () => s.write(JSON.stringify({ action, args }) + '\n'));
    s.on('data', d => {
      chunks.push(d); size += d.length;
      if (size > 4000000) return finish(reject, new Error('the mail service answer was too large'));
      if (!d.includes(10)) return;
      try { const r = JSON.parse(Buffer.concat(chunks).toString('utf8').split('\n')[0]); r.ok ? finish(resolve, r.result) : finish(reject, new Error(String(r.error))); }
      catch (e) { finish(reject, e); }
    });
    s.on('error', e => finish(reject, e));
  });
}
// 0.58.5 hotfix 8 (T-152, Dec 21): a record of 119 emails reached the old 900,000-character draft limit. A draft now holds 6,000,000
// characters and is made into as many Google Docs as it needs ("Part 1 of 3"...), each well under Google's limit of about 1,020,000.
const DRAFT_MAX = 6000000, PART_MAX = 850000, EMAIL_MAX = 400000, ATTACH_MAX = 400000, LABEL_CHUNK = 50000;
const DOC_INBOX = process.env.PROCURATOR_DOC_INBOX || '/run/procurator-web/inbox';
const MAIL_UID = /^[1-9][0-9]{0,9}$/, MAIL_FOLDER = /^(?:inbox|f_[a-f0-9]{16})$/, MAIL_BOX = /^(?:gmail|yahoo|aol)-[a-z0-9-]{1,40}$/;
// Mail text as it can go into a doc: line ends made plain, control and invisible format characters dropped.
function plainMail(value) { return String(value || '').replace(/\r\n?/g, '\n').replace(/\t/g, '    ').replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, '').replace(/[\u200b-\u200f\u2028\u2029\u2060\ufeff]/g, ''); }
// What is compared when the doc is read back: Docs and HTML change spacing, never the characters.
function squash(value) { return String(value).normalize('NFKC').replace(/[\u200b-\u200f\u2028\u2029\u2060\ufeff\u00ad]/g, '').replace(/\s+/g, ''); }

// Every string the owner would actually read in the finished item, before escaping.
function writtenText(args) {
  const parts = [];
  const walk = v => {
    if (typeof v === 'string') parts.push(v);
    else if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === 'object') Object.entries(v).forEach(([k, vv]) => { if (k !== 'request_id' && k !== 'folder_id' && k !== 'parent_folder_id' && k !== 'file_id' && k !== 'destination_folder_id') walk(vv); });
  };
  walk(args);
  return parts.join('\n');
}

function makeService({ root, stateDir, run, labelCheck = socketLabelCheck, mailCall = socketMailCall, toolsCall = socketToolsCall, docInbox = DOC_INBOX, sleep = ms => new Promise(r => setTimeout(r, ms)) }) {
  async function refuseLabeled(tool, args) {
    let verdict;
    try { verdict = await labelCheck(tool, writtenText(args)); }
    catch (error) {
      throw new Error(`The label check could not run (${String(error && error.message || error).slice(0, 80)}), so nothing was written to Drive. `
        + 'Every write is checked for labeled details first. Try again in a minute.');
    }
    if (verdict && verdict.tainted && !verdict.allowed) {
      throw new Error(verdict.reason
        || 'This text carries labeled details (health, presence or camera), and the owner has turned off saving them to their Drive (/drivehealth). Nothing was created.');
    }
  }

  id(root);
  fs.mkdirSync(stateDir, { recursive: true, mode: 0o700 });
  async function metadata(fileId) {
    const data = await run(['drive', 'get', id(fileId), '--fields', 'id,name,mimeType,parents,trashed,driveId']);
    const file = data.file || data;
    if (file.id !== fileId || file.trashed || file.driveId || file.mimeType === 'application/vnd.google-apps.shortcut') throw new Error('File is unavailable or outside the supported personal workspace.');
    return file;
  }
  async function within(fileId, folderOnly = false) {
    let current = await metadata(fileId);
    const first = current;
    if (folderOnly && current.mimeType !== FOLDER) throw new Error('Destination must be a folder.');
    const seen = new Set();
    for (let n = 0; n < 32; n++) {
      if (seen.has(current.id)) break;
      seen.add(current.id);
      if (current.id === root) {
        if (current.mimeType !== FOLDER) throw new Error('Configured workspace is not a folder.');
        return first;
      }
      if (!Array.isArray(current.parents) || current.parents.length !== 1) break;
      current = await metadata(current.parents[0]);
    }
    throw new Error('Operation refused: file or folder is outside the assistant workspace.');
  }
  // 0.58.5 hotfix 1: who owns an item and whether anyone else can see it. Both fields come from Drive; a missing one counts as "no".
  async function ownerItem(fileId) {
    const data = await run(['drive', 'get', id(fileId), '--fields', 'id,name,mimeType,parents,trashed,driveId,ownedByMe,shared']);
    const file = data.file || data;
    if (file.id !== fileId || file.trashed || file.driveId || file.mimeType === 'application/vnd.google-apps.shortcut') throw new Error('File or folder is unavailable, in a shared drive, or a shortcut.');
    return file;
  }
  // gog prints Drive's Go structs, which leave out every yes/no field that is false (omitempty): a private folder comes back
  // with no "shared" at all. ownedByMe is not a default field, so seeing it true shows this field list was honoured, and a
  // missing "shared" in the same answer means not shared. Without ownedByMe true, nothing is assumed (Dec 21: the owner's
  // private case folder was refused because the check wanted shared: false spelled out).
  const privateToOwner = file => file.ownedByMe === true && file.shared !== true;
  const notPrivateWhy = file => file.ownedByMe !== true ? 'Drive does not show it as the owner\'s own' : 'it is shared with other people';
  // Files the assistant itself moved from the workspace into an owner folder: the only files outside the workspace it may still correct.
  const deliveredRecord = fileId => path.join(stateDir, 'delivered', `${id(fileId)}.json`);
  function wasDelivered(fileId) { try { return JSON.parse(fs.readFileSync(deliveredRecord(fileId), 'utf8')).file_id === fileId; } catch { return false; } }
  async function editable(fileId) {
    try { return await within(fileId); }
    catch (error) {
      if (!wasDelivered(fileId)) throw error;
      const file = await ownerItem(fileId);
      if (!privateToOwner(file)) throw new Error(`The assistant will not change this doc any more: ${notPrivateWhy(file)}. The owner can edit it directly.`);
      return file;
    }
  }
  const READ_MAX = 500000;
  async function docText(fileId) {
    const body = bodyText(await run(['docs', 'cat', fileId, '--max-bytes', String(READ_MAX)]));
    if (Buffer.byteLength(body) > READ_MAX - 20000) throw new Error('This doc is too long to correct in place (over about 480,000 bytes of text).');
    return body;
  }
  function save(file, data) {
    const tmp = `${file}.${crypto.randomUUID()}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(data), { mode: 0o600 });
    fs.renameSync(tmp, file);
  }
  async function once(name, args, action) {
    if (typeof args.request_id !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_:-]{7,79}$/.test(args.request_id)) throw new Error('request_id must be a stable 8 to 80 character action identifier.');
    const digest = crypto.createHash('sha256').update(canonical({ name, args })).digest('hex');
    const key = crypto.createHash('sha256').update(args.request_id).digest('hex');
    const file = path.join(stateDir, `${key}.json`);
    const lock = `${file}.lock`;
    let fd;
    try { fd = fs.openSync(lock, 'wx', 0o600); } catch (e) { if (e.code === 'EEXIST') throw new Error('This request is in progress or needs operator recovery. Do not retry with a new request_id.'); throw e; }
    try {
      if (fs.existsSync(file)) {
        const old = JSON.parse(fs.readFileSync(file, 'utf8'));
        if (old.digest !== digest) throw new Error('request_id is already bound to different action details.');
        if (old.status === 'completed') return { ...old.result, reused: true };
        throw new Error(`Previous request needs operator review; do not repeat it with a new ID.${old.created_id ? ' Created item: ' + old.created_id : ''}`);
      }
      const record = { request_id: args.request_id, digest, tool: name, status: 'started', started_at: new Date().toISOString() };
      save(file, record);
      const checkpoint = itemId => { record.created_id = id(itemId); save(file, record); };
      try {
        const result = await action(checkpoint);
        record.status = 'completed'; record.result = result; record.completed_at = new Date().toISOString(); save(file, record);
        return result;
      } catch (error) {
        record.status = 'needs_review'; save(file, record);
        throw new Error(`${error.message} Request saved for review; do not retry with a new ID.${record.created_id ? ' Created item: ' + record.created_id : ''}`);
      }
    } finally { fs.closeSync(fd); fs.unlinkSync(lock); }
  }
  // A request_id that already has a saved record: once() answers it (the saved result, or why it needs review) without acting.
  function recorded(args) {
    return typeof args.request_id === 'string' && fs.existsSync(path.join(stateDir, `${crypto.createHash('sha256').update(args.request_id).digest('hex')}.json`));
  }
  // The "Earlier versions" folder at the workspace root, made once and remembered (made again if it was moved out or trashed).
  async function versionsFolder() {
    const file = path.join(stateDir, 'earlier-versions.json');
    try {
      const known = JSON.parse(fs.readFileSync(file, 'utf8')).folder_id;
      const f = await within(known, true);
      if (f.parents.includes(root)) return known;
    } catch { }
    const made = await run(['drive', 'mkdir', 'Earlier versions', '--parent', root]);
    const folderId = id((made.folder || made.file || made).id);
    const f = await within(folderId, true);
    if (!f.parents.includes(root)) throw new Error('The Earlier versions folder could not be verified.');
    save(file, { folder_id: folderId });
    return folderId;
  }
  // ---- 0.58.5 hotfix 6: long documents built in parts (workspace_draft_add / workspace_draft_create) ----
  const draftsDir = path.join(stateDir, 'drafts');
  const draftFile = draftId => path.join(draftsDir, crypto.createHash('sha256').update(draftId).digest('hex') + '.json');
  function draftName(value) {
    if (typeof value !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_-]{5,63}$/.test(value)) throw new Error('draft_id must be 6 to 64 letters, digits, - or _ (the same in every call for one document).');
    return value;
  }
  function loadDraft(draftId) { try { return JSON.parse(fs.readFileSync(draftFile(draftId), 'utf8')); } catch { return null; } }
  async function withDraftLock(draftId, action) {
    fs.mkdirSync(draftsDir, { recursive: true, mode: 0o700 });
    const lock = draftFile(draftId) + '.lock';
    let fd = null;
    for (let i = 0; i < 150 && fd === null; i++) {
      try { fd = fs.openSync(lock, 'wx', 0o600); }
      catch (e) {
        if (e.code !== 'EEXIST') throw e;
        try { if (Date.now() - fs.statSync(lock).mtimeMs > 1800000) fs.unlinkSync(lock); } catch { }   // left by a crash (making many parts can take minutes)
        await new Promise(r => setTimeout(r, 100));
      }
    }
    if (fd === null) throw new Error('Another call is changing this draft right now; try again in a moment.');
    try { return await action(); } finally { fs.closeSync(fd); try { fs.unlinkSync(lock); } catch { } }
  }
  // Labeled text (health, presence, camera) is refused in pieces the label check takes whole; the check fails closed.
  async function refuseLabeledText(tool, value) {
    for (let i = 0; i < value.length; i += LABEL_CHUNK) await refuseLabeled(tool, { text: value.slice(i, i + LABEL_CHUNK) });
  }
  // One email, whole: every page of its text from the mail service, checked to add up to the length the service reports.
  async function fetchEmail(ref) {
    object(ref, ['account', 'mailbox', 'folder_id', 'uidvalidity', 'uid', 'include_attachments']);
    if (ref.include_attachments !== undefined && typeof ref.include_attachments !== 'boolean') throw new Error('include_attachments is true or false.');
    const account = ref.account, uid = String(ref.uid || ''), uidvalidity = String(ref.uidvalidity || ''), folder = ref.folder_id === undefined ? 'inbox' : String(ref.folder_id);
    if (!['icloud', 'imap'].includes(account)) throw new Error('account is icloud or imap.');
    if (account === 'imap' && !MAIL_BOX.test(String(ref.mailbox || ''))) throw new Error('For imap, mailbox is the id from mail_accounts (e.g. gmail-pat).');
    if (account === 'icloud' && ref.mailbox !== undefined) throw new Error('mailbox is only for imap.');
    if (!MAIL_UID.test(uid) || !MAIL_UID.test(uidvalidity)) throw new Error('uid and uidvalidity are the numbers from the mailbox listing or search.');
    if (!MAIL_FOLDER.test(folder)) throw new Error('folder_id is inbox or the f_... id from the listing.');
    const action = account === 'icloud' ? 'icloud_read' : 'imap_read';
    let offset = 0, body = '', first = null, last = null, folderName = null;
    for (let pages = 0; ; pages++) {
      if (pages >= 60) throw new Error(`Email ${uid} did not finish in 60 pages; nothing was added.`);
      let got;
      try { got = await mailCall(action, { ...(account === 'imap' ? { mailbox: ref.mailbox } : {}), uid, uidvalidity, folder_id: folder, offset }); }
      catch (e) { throw new Error(`Email ${uid} could not be read from ${account === 'icloud' ? 'iCloud' : ref.mailbox} (${String(e && e.message || e).slice(0, 160)}). Nothing was added.`); }
      const m = got && Array.isArray(got.untrusted_email_data) ? got.untrusted_email_data[0] : null;
      if (!m || String(m.uid) !== uid) throw new Error(`Email ${uid} is not in that folder (check folder_id, uidvalidity and uid). Nothing was added.`);
      if (m.body_offset !== offset || typeof m.body !== 'string') throw new Error(`Email ${uid} came back out of order; nothing was added. Try again.`);
      first = first || m; last = m; folderName = got.folder_name || folderName;
      body += m.body;
      if (body.length > EMAIL_MAX) throw new Error(`Email ${uid} has more than ${EMAIL_MAX.toLocaleString('en-US')} characters of text; it is too long for one document part. Nothing was added.`);
      if (m.next_offset === null || m.next_offset === undefined) break;
      offset = m.next_offset;
    }
    if (Number.isInteger(last.body_chars) && body.length !== last.body_chars) throw new Error(`Email ${uid}: the pages read do not add up to its ${last.body_chars} characters; nothing was added. Try again.`);
    const email = { type: 'email', account, ...(account === 'imap' ? { mailbox: ref.mailbox } : {}), folder_id: folder, folder_name: folderName ? String(folderName).slice(0, 120) : null,
      uidvalidity, uid, from: plainMail(first.from).slice(0, 4000), to: plainMail(first.to).slice(0, 4000), cc: plainMail(first.cc).slice(0, 4000),
      date: plainMail(first.date).slice(0, 120), subject: plainMail(first.subject).slice(0, 400),
      attachments: (Array.isArray(first.attachments_seen) ? first.attachments_seen : []).map(x => plainMail(x).slice(0, 120)).slice(0, 10),
      body: plainMail(body), complete: last.body_complete === true };
    if (ref.include_attachments) email.attachment_texts = await attachmentTexts(email);
    const size = email.body.length + (email.attachment_texts || []).reduce((n, a) => n + (a.text || '').length, 0);
    if (size > PART_MAX - 20000) throw new Error(`Email ${uid} with its attachments has ${size.toLocaleString('en-US')} characters, more than one Google Doc part holds; add it without include_attachments. Nothing was added.`);
    return email;
  }
  // 0.58.5 hotfix 8: the text of each attachment of one email, read by the web service's document reader (cached when an agent
  // read it before; otherwise the bytes come from the mail service, checked by sha256, through the reader's inbox). Pictures are
  // named, not read (document_look looks at them). A scan still being read by OCR adds nothing: the call is repeated later.
  async function attachmentTexts(e) {
    const where = { ...(e.account === 'imap' ? { mailbox: e.mailbox } : {}), uid: e.uid, uidvalidity: e.uidvalidity, folder_id: e.folder_id };
    let listed;
    try { listed = await mailCall(e.account === 'icloud' ? 'icloud_attachments' : 'imap_attachments', where); }
    catch (err) { throw new Error(`The attachments of email ${e.uid} could not be listed (${String(err && err.message || err).slice(0, 160)}). Nothing was added.`); }
    const out = [];
    for (const a of (listed && Array.isArray(listed.attachments) ? listed.attachments : []).slice(0, 30)) {
      const index = a.index, name = plainMail(a.filename).slice(0, 200) || `attachment ${a.index}`, type = String(a.content_type || '').slice(0, 100);
      if (!Number.isInteger(index) || index < 1 || index > 30) continue;
      const item = { index, name, content_type: type, size: Number(a.size) || 0 };
      if (/^image\//i.test(type)) { out.push({ ...item, status: 'picture' }); continue; }
      const key = e.account === 'icloud' ? `icloud:${e.folder_id}:${e.uidvalidity}:${e.uid}:${index}` : `imap:${e.mailbox}:${e.folder_id}:${e.uidvalidity}:${e.uid}:${index}`;
      let page = await toolsCall('doc_page', { key });
      if (!page || page.cached !== true) {
        let got;
        try { got = await mailCall(e.account === 'icloud' ? 'icloud_attachment' : 'imap_attachment', { ...where, index }); }
        catch (err) { throw new Error(`Attachment ${index} ("${name}") of email ${e.uid} could not be fetched (${String(err && err.message || err).slice(0, 160)}). Nothing was added.`); }
        const data = Buffer.from(String(got && got.data_b64 || ''), 'base64');
        if (!data.length || data.length > 20 * 1048576 || crypto.createHash('sha256').update(data).digest('hex') !== got.sha256) throw new Error(`Attachment ${index} ("${name}") of email ${e.uid} did not arrive intact. Nothing was added; try again.`);
        const file = crypto.randomBytes(16).toString('hex') + '.bin';
        fs.writeFileSync(path.join(docInbox, file), data, { mode: 0o640 });
        page = await toolsCall('doc_ingest', { key, kind: 'auto', file, name: name.slice(0, 200), ...(type ? { mime: type } : {}) });
      }
      for (let waited = 0; page && page.status === 'ocr_in_progress'; waited++) {
        if (waited >= 9) throw new Error(`Attachment ${index} ("${name}") of email ${e.uid} is a scan still being read by text recognition. Nothing was added; call again with the same request_id in a minute or two.`);
        await sleep(20000);
        page = await toolsCall('doc_page', { key });
      }
      if (!page || page.status !== 'file_read') { out.push({ ...item, status: page && page.status === 'picture' ? 'picture' : 'unreadable', note: String(page && page.note || 'No text could be read from this file.').slice(0, 300) }); continue; }
      let text = String(page.content || ''), sha = page.sha256, next = page.next_offset;
      while (next !== null && next !== undefined) {
        if (text.length > ATTACH_MAX) throw new Error(`Attachment ${index} ("${name}") of email ${e.uid} has more than ${ATTACH_MAX.toLocaleString('en-US')} characters of text; add the email without include_attachments. Nothing was added.`);
        const more = await toolsCall('doc_page', { key, offset: next, expected_sha256: sha });
        if (!more || more.status !== 'file_read' || more.sha256 !== sha) throw new Error(`Attachment ${index} ("${name}") of email ${e.uid} changed while it was read. Nothing was added; try again.`);
        text += String(more.content || ''); next = more.next_offset;
      }
      out.push({ ...item, status: 'text', text: plainMail(text), pages: page.pages_total || null });
    }
    return out;
  }
  const emailKey = e => [e.account, e.mailbox || '', e.folder_id, e.uidvalidity, e.uid].join(':');
  const emailLines = e => [`From: ${e.from}`, `To: ${e.to}`, ...(e.cc ? [`Cc: ${e.cc}`] : []), `Date: ${e.date}`, `Subject: ${e.subject}`,
    ...(e.attachments.length ? [`Attachments: ${e.attachments.join(', ')}`] : []),
    `Source: ${e.account === 'icloud' ? 'iCloud' : e.mailbox} ${e.folder_name || e.folder_id}, UID ${e.uid}`,
    ...(e.complete ? [] : ['Note: this message is larger than 8 MB; its text was read from its first 8 MB (attachments are not part of this record).'])];
  const partChars = p => p.type === 'email' ? emailLines(p).join('\n').length + p.body.length + (p.attachment_texts || []).reduce((n, a) => n + (a.text || '').length + a.name.length + 40, 0) : p.chars;
  function draftStatus(d, extra = {}) {
    const emails = d.parts.filter(p => p.type === 'email');
    const total = d.parts.reduce((n, p) => n + partChars(p), 0);
    return { draft_id: d.draft_id, title: d.title, parts: d.parts.length, emails: emails.length, characters: total, room_left: Math.max(0, DRAFT_MAX - total),
      emails_in_draft: emails.map((e, i) => ({ n: i + 1, date: e.date, from: e.from.slice(0, 120), subject: e.subject.slice(0, 160), characters: e.body.length })).slice(-40),
      ...extra, next: 'Add more with workspace_draft_add (same draft_id), or make the doc with workspace_draft_create.' };
  }
  // The doc's blocks, and what must be found in each when read back (in order, so the check runs once along the doc).
  // 0.58.5 hotfix 8: order 'date' (default) puts the agent's sections first, then every email by its Date header (undated last),
  // whatever order they were added in (T-152 had to write "chronology correction" notes). 'added' keeps the order of the calls.
  function emailBlock(p, n) {
    let html = '';
    const checks = [];
    const check = (where, value) => { const t = squash(value); if (t) checks.push({ where, text: t }); };
    const where = `email ${n} (${p.date || 'undated'}, UID ${p.uid})`;
    const head = `${n}. ${p.date || 'Undated'} — ${p.subject || '(no subject)'}`.slice(0, 300);
    html += `<h2>${escape(head)}</h2>`; check(where, head);
    const lines = emailLines(p);
    html += `<p>${lines.map(escape).join('<br>')}</p>`; lines.forEach(l => check(where, l));
    const paras = text => { for (const para of text.split(/\n{2,}/)) { if (!para.trim()) continue; html += `<p>${escape(para).replace(/\n/g, '<br>')}</p>`; check(where, para); } };
    paras(p.body);
    for (const a of p.attachment_texts || []) {
      const label = `Attachment ${a.index}: ${a.name}`;
      html += `<h3>${escape(label)}</h3>`; check(where, label);
      if (a.status === 'text') paras(a.text);
      else { const note = a.status === 'picture' ? '(A picture; its text is not part of this record.)' : `(Its text could not be read: ${a.note || 'unreadable file'})`; html += `<p>${escape(note)}</p>`; check(where, note); }
    }
    return { kind: 'email', n, date: p.date, html, checks, chars: partChars(p) };
  }
  function sectionBlock(p) {
    let html = '';
    const checks = [];
    const check = (where, value) => { const t = squash(value); if (t) checks.push({ where, text: t }); };
    for (const sec of p.sections) {
      const where = sec.heading ? `section "${sec.heading.slice(0, 60)}"` : 'a section';
      if (sec.heading) { html += `<h2>${escape(sec.heading)}</h2>`; check(where, sec.heading); }
      for (const para of sec.paragraphs || []) { html += `<p>${escape(para).replace(/\r?\n/g, '<br>')}</p>`; check(where, para); }
      if ((sec.bullets || []).length) html += '<ul>' + sec.bullets.map(b => { check(where, b); return `<li>${escape(b)}</li>`; }).join('') + '</ul>';
    }
    return { kind: 'sections', html, checks, chars: p.chars };
  }
  function draftBlocks(d, order) {
    if (order === 'added') { let n = 0; return d.parts.map(p => p.type === 'email' ? emailBlock(p, ++n) : sectionBlock(p)); }
    const when = e => { const t = Date.parse(e.date); return Number.isFinite(t) ? t : Infinity; };
    const emails = d.parts.map((p, i) => ({ p, i })).filter(x => x.p.type === 'email').sort((a, b) => (when(a.p) - when(b.p)) || (a.i - b.i));
    return [...d.parts.filter(p => p.type === 'sections').map(sectionBlock), ...emails.map((x, k) => emailBlock(x.p, k + 1))];
  }
  // Blocks grouped into docs of at most PART_MAX characters, split only between blocks.
  function draftLayout(d, order) {
    const groups = [];
    let cur = null;
    for (const b of draftBlocks(d, order)) {
      if (!cur || (cur.chars + b.chars > PART_MAX && cur.blocks.length)) { cur = { blocks: [], chars: 0 }; groups.push(cur); }
      cur.blocks.push(b); cur.chars += b.chars;
    }
    const n = groups.length;
    return groups.map((g, i) => {
      const mails = g.blocks.filter(b => b.kind === 'email');
      const intro = n > 1 ? `Part ${i + 1} of ${n}.` + (mails.length ? ` Emails ${mails[0].n} to ${mails[mails.length - 1].n} (${mails[0].date || 'undated'} to ${mails[mails.length - 1].date || 'undated'}).` : '') : '';
      const checks = [...(intro ? [{ where: `part ${i + 1} heading`, text: squash(intro) }] : []), ...g.blocks.flatMap(b => b.checks)];
      const html = '<html><head><meta charset="utf-8"><style>body{font-family:Arial;font-size:11pt}h1,h2,h3{page-break-after:avoid}</style></head><body>'
        + (intro ? `<p><b>${escape(intro)}</b></p>` : '') + g.blocks.map(b => b.html).join('') + '</body></html>';
      return { index: i, of: n, html, checks, chars: g.chars, emails: mails.length ? [mails[0].n, mails[mails.length - 1].n] : null };
    });
  }
  async function ownerFolder(folderId) {
    id(folderId);
    if (folderId === root) throw new Error('That is the assistant workspace itself; use folder_id for a place inside it.');
    const folder = await ownerItem(folderId);
    if (folder.mimeType !== FOLDER) throw new Error('Destination must be a folder.');
    let inside = false;
    try { await within(folderId, true); inside = true; } catch { }
    if (inside) throw new Error('That folder is inside the assistant workspace; use folder_id for it.');
    if (!privateToOwner(folder)) throw new Error(`Refused: ${notPrivateWhy(folder)}, so putting the file there could share it. Nothing was moved. Give the owner the link and say they can move it themselves, or ask for a private folder.`);
    return folder;
  }

  async function call(name, args) {
    const spec = tools.find(t => t.name === name);
    if (!spec) throw new Error('Unknown tool.');
    object(args, Object.keys(spec.inputSchema.properties));
    if (name === 'workspace_info') {
      await within(root, true);
      return { folder_id: root, url: `https://drive.google.com/drive/folders/${root}`, allowed: ['create documents', 'correct a document the assistant made by exact find-and-replace, in place (a copy of it as it was is kept in Earlier versions)', 'revise documents in this workspace (a new version; the earlier one is kept in Earlier versions)', 'copy a Google Doc into this workspace', 'create subfolders', 'move files within this workspace', 'move a finished file from this workspace into a private folder of the owner\'s own'], disallowed: ['creating, changing or deleting anything else outside this workspace', 'filing into a folder that other people can see', 'deletion', 'sharing changes', 'email sending', 'calls'] };
    }
    if (name === 'workspace_create_document') {
      await refuseLabeled(name, args);
      const { html, expected } = documentHtml(args);
      const parent = args.folder_id === undefined ? root : id(args.folder_id);
      await within(parent, true);
      return once(name, args, async checkpoint => {
        const temp = fs.mkdtempSync(path.join(stateDir, 'document-'));
        const source = path.join(temp, 'content.html');
        fs.writeFileSync(source, html, { mode: 0o600 });
        try {
          const created = await run(['drive', 'upload', source, '--name', args.title, '--parent', parent, '--mime-type', 'text/html', '--convert-to', 'doc']);
          const fileId = id((created.file || created).id); checkpoint(fileId);
          const file = await within(fileId);
          if (file.mimeType !== DOC || !file.parents.includes(parent)) throw new Error('Saved document metadata did not match the requested destination.');
          const content = normalized(strings(await run(['docs', 'cat', fileId, '--max-bytes', '500000'])).join('\n'));
          if (!expected.every(s => content.includes(normalized(s)))) throw new Error('Saved document content could not be verified.');
          return { id: fileId, title: file.name, folder_id: parent, url: `https://docs.google.com/document/d/${fileId}/edit`, content_verified: true };
        } finally { fs.rmSync(temp, { recursive: true, force: true }); }
      });
    }
    if (name === 'workspace_revise_document') {
      id(args.file_id);
      if (args.file_id === root) throw new Error('The workspace root is a folder, not a document.');
      const before = await within(args.file_id);
      if (before.mimeType !== DOC) throw new Error('Only Google Docs in the assistant workspace can be revised.');
      const title = args.title === undefined ? before.name : args.title;
      await refuseLabeled(name, { ...args, title });
      const { html, expected } = documentHtml({ ...args, title });
      const parent = before.parents[0];
      return once(name, args, async checkpoint => {
        const temp = fs.mkdtempSync(path.join(stateDir, 'document-'));
        const source = path.join(temp, 'content.html');
        fs.writeFileSync(source, html, { mode: 0o600 });
        let fileId;
        try {
          const created = await run(['drive', 'upload', source, '--name', title, '--parent', parent, '--mime-type', 'text/html', '--convert-to', 'doc']);
          fileId = id((created.file || created).id); checkpoint(fileId);
          const file = await within(fileId);
          if (file.mimeType !== DOC || !file.parents.includes(parent)) throw new Error('Saved document metadata did not match the requested destination.');
          const content = normalized(strings(await run(['docs', 'cat', fileId, '--max-bytes', '500000'])).join('\n'));
          if (!expected.every(s => content.includes(normalized(s)))) throw new Error('Saved document content could not be verified.');
        } finally { fs.rmSync(temp, { recursive: true, force: true }); }
        const versions = await versionsFolder();
        await run(['drive', 'move', args.file_id, '--parent', versions]);
        const moved = await within(args.file_id);
        if (!moved.parents.includes(versions)) throw new Error('The revised doc was saved, but the earlier version could not be moved to Earlier versions.');
        return { id: fileId, title, folder_id: parent, url: `https://docs.google.com/document/d/${fileId}/edit`, content_verified: true,
          earlier_version: { id: args.file_id, folder_id: versions, url: `https://docs.google.com/document/d/${args.file_id}/edit` } };
      });
    }
    if (name === 'workspace_edit_document') {
      id(args.file_id);
      if (args.file_id === root) throw new Error('The workspace root is a folder, not a document.');
      const edits = editList(args.edits);
      // A repeat of a finished request gets its saved result: the doc already carries the edits, so they would no longer match.
      if (recorded(args)) return once(name, args, async () => { throw new Error('This request has a saved record.'); });
      const before = await editable(args.file_id);
      if (before.mimeType !== DOC) throw new Error('Only a Google Doc can be corrected this way.');
      await refuseLabeled(name, { replace: edits.map(e => e.replace) });
      // Work the edits out on the text as it stands. Anything that does not match exactly stops here, before a single write.
      let expected = await docText(args.file_id);
      if (!expected.trim()) throw new Error('The doc has no text to correct.');
      const problems = [];
      edits.forEach((e, i) => {
        const found = occurrencesOf(expected, e.find);
        if (found === e.occurrences) { expected = expected.split(e.find).join(e.replace); return; }
        let why = '';
        if (!found) {
          if (normalized(expected).includes(normalized(e.find))) why = ' The words are there, but with different spacing or across a line break; use text from inside one paragraph, exactly as the doc has it.';
          else if (expected.toLowerCase().includes(e.find.toLowerCase())) why = ' The doc has it with different capital letters.';
          else why = ' That text is not in the doc as it stands (after the edits before this one).';
        }
        problems.push(`Edit ${i + 1}: find appears ${found} time${found === 1 ? '' : 's'}, not ${e.occurrences}.${why}`);
      });
      if (problems.length) throw new Error(`Nothing was changed. ${problems.join(' ')} Read the doc again (drive_read_document), then send the edits with the right text and counts.`);
      return once(name, args, async checkpoint => {
        const versions = await versionsFolder();
        const stamp = new Date().toISOString().slice(0, 16).replace('T', ' ');
        const copy = await run(['drive', 'copy', args.file_id, `Before edit ${stamp} UTC - ${before.name}`.slice(0, 200), '--parent', versions]);
        const copyId = id((copy.file || copy).id); checkpoint(copyId);
        const kept = await within(copyId);
        if (!kept.parents.includes(versions)) throw new Error('The copy of the doc as it was could not be verified, so nothing was changed.');
        const earlier = { id: copyId, folder_id: versions, url: `https://docs.google.com/document/d/${copyId}/edit` };
        let applied = 0, replacements = 0;
        try {
          for (const e of edits) {
            // Flags first, then "--": the texts are data and may start with a dash. No replacement argument means "remove".
            const out = await run(['docs', 'find-replace', '--match-case', '--force', '--', args.file_id, e.find, ...(e.replace === '' ? [] : [e.replace])]);
            const reported = reportedCount(out);
            if (reported !== null && reported !== e.occurrences) throw new Error(`Edit ${applied + 1} changed ${reported} place${reported === 1 ? '' : 's'}, not ${e.occurrences}.`);
            applied++; replacements += e.occurrences;
          }
          if (normalized(await docText(args.file_id)) !== normalized(expected)) throw new Error('The edits were sent, but the doc as it reads now is not the expected text.');
        } catch (error) {
          throw new Error(`${error.message} ${applied} of ${edits.length} edits had been applied when this stopped. The doc as it was before them is kept here: ${earlier.url}`);
        }
        return { id: args.file_id, title: before.name, url: `https://docs.google.com/document/d/${args.file_id}/edit`, same_link: true,
          edits_applied: applied, replacements, content_verified: true, earlier_version: earlier };
      });
    }
    if (name === 'workspace_copy_document') {
      id(args.file_id);
      text(args.title, 'title', 200);
      if (args.title.startsWith('-')) throw new Error('The title cannot start with a dash.');
      const source = await ownerItem(args.file_id);
      if (source.mimeType !== DOC) throw new Error('Only a Google Doc can be copied this way.');
      const parent = args.folder_id === undefined ? root : id(args.folder_id);
      await within(parent, true);
      await refuseLabeled(name, { title: args.title });
      return once(name, args, async checkpoint => {
        const copy = await run(['drive', 'copy', args.file_id, args.title, '--parent', parent]);
        const fileId = id((copy.file || copy).id); checkpoint(fileId);
        const file = await within(fileId);
        if (file.mimeType !== DOC || !file.parents.includes(parent)) throw new Error('The copy could not be verified in the requested folder.');
        return { id: fileId, title: file.name, folder_id: parent, url: `https://docs.google.com/document/d/${fileId}/edit`, copied_from: args.file_id };
      });
    }
    if (name === 'workspace_deliver_file') {
      id(args.file_id); id(args.destination_folder_id);
      if (args.file_id === root) throw new Error('The assistant workspace root cannot be moved.');
      if (args.destination_folder_id === root) throw new Error('That is the assistant workspace itself; the file is already in it.');
      const file = await within(args.file_id);
      if (file.mimeType === FOLDER) throw new Error('Only single files can be put in an owner folder, not folders.');
      const folder = await ownerItem(args.destination_folder_id);
      if (folder.mimeType !== FOLDER) throw new Error('Destination must be a folder.');
      let inside = false;
      try { await within(args.destination_folder_id, true); inside = true; } catch { }
      if (inside) throw new Error('That folder is inside the assistant workspace; use workspace_move_file.');
      if (!privateToOwner(folder)) throw new Error(`Refused: ${notPrivateWhy(folder)}, so putting the file there could share it. Nothing was moved. Give the owner the link and say they can move it themselves, or ask for a private folder.`);
      return once(name, args, async () => {
        // The record is written first: a file that reached the folder is always one the assistant may still correct.
        fs.mkdirSync(path.join(stateDir, 'delivered'), { recursive: true, mode: 0o700 });
        save(deliveredRecord(args.file_id), { file_id: args.file_id, folder_id: args.destination_folder_id, at: new Date().toISOString() });
        await run(['drive', 'move', args.file_id, '--parent', args.destination_folder_id]);
        const after = await ownerItem(args.file_id);
        if (!Array.isArray(after.parents) || !after.parents.includes(args.destination_folder_id)) throw new Error('The file could not be verified in the owner folder.');
        return { id: after.id, name: after.name, folder_id: args.destination_folder_id, folder_name: folder.name, left_workspace: true,
          url: file.mimeType === DOC ? `https://docs.google.com/document/d/${after.id}/edit` : `https://drive.google.com/file/d/${after.id}/view`,
          folder_url: `https://drive.google.com/drive/folders/${args.destination_folder_id}` };
      });
    }
    if (name === 'workspace_draft_add') {
      const draftId = draftName(args.draft_id);
      if (typeof args.request_id !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_:-]{7,79}$/.test(args.request_id)) throw new Error('request_id must be a stable 8 to 80 character action identifier.');
      if (args.title !== undefined) { text(args.title, 'title', 200); if (args.title.startsWith('-')) throw new Error('The title cannot start with a dash.'); }
      const sections = args.sections === undefined ? [] : args.sections, emails = args.emails === undefined ? [] : args.emails;
      if (!Array.isArray(sections) || sections.length > 20) throw new Error('Up to 20 sections per call.');
      if (!Array.isArray(emails) || emails.length > 6) throw new Error('Up to 6 emails per call; add the rest in further calls with the same draft_id.');
      const digest = crypto.createHash('sha256').update(canonical({ title: args.title || null, sections, emails })).digest('hex');
      const earlier = loadDraft(draftId);
      if (earlier && earlier.created) throw new Error(`This draft was already made into a doc (${earlier.created.url}). Use a new draft_id for another document.`);
      if (earlier && earlier.applied && earlier.applied[args.request_id]) {
        if (earlier.applied[args.request_id] !== digest) throw new Error('request_id is already bound to different content. Use a new request_id for a new addition.');
        return draftStatus(earlier, { reused: true });
      }
      if (!sections.length && !emails.length && args.title === undefined) {
        if (!earlier) throw new Error('No draft with that draft_id yet: give sections, emails or a title to start it.');
        return draftStatus(earlier);
      }
      let sectionPart = null;
      if (sections.length) {
        const { expected } = documentHtml({ title: 'Draft part', sections });   // same rules as a new doc: up to 60,000 characters a call
        await refuseLabeled(name, { sections, ...(args.title !== undefined ? { title: args.title } : {}) });
        sectionPart = { type: 'sections', sections, chars: expected.join('').length };
      } else if (args.title !== undefined) await refuseLabeled(name, { title: args.title });
      const fetched = [];
      for (const ref of emails) fetched.push(await fetchEmail(ref));   // read before the draft is touched: a failure adds nothing
      for (const e of fetched) await refuseLabeledText(name, [e.from, e.to, e.cc, e.subject, e.attachments.join(', '), e.body].join('\n'));
      return withDraftLock(draftId, async () => {
        const d = loadDraft(draftId) || { draft_id: draftId, title: null, parts: [], applied: {}, created: null, started_at: new Date().toISOString() };
        if (d.created) throw new Error(`This draft was already made into a doc (${d.created.url}). Use a new draft_id for another document.`);
        if (d.applied[args.request_id]) {
          if (d.applied[args.request_id] !== digest) throw new Error('request_id is already bound to different content. Use a new request_id for a new addition.');
          return draftStatus(d, { reused: true });
        }
        const have = new Set(d.parts.filter(p => p.type === 'email').map(emailKey));
        const skipped = [];
        const fresh = fetched.filter(e => { if (have.has(emailKey(e))) { skipped.push(e.uid); return false; } have.add(emailKey(e)); return true; });
        const parts = [...(sectionPart ? [sectionPart] : []), ...fresh];
        const total = d.parts.reduce((n, p) => n + partChars(p), 0) + parts.reduce((n, p) => n + partChars(p), 0);
        if (total > DRAFT_MAX) throw new Error(`This would take the draft to ${total.toLocaleString('en-US')} characters, over the ${DRAFT_MAX.toLocaleString('en-US')} a draft holds. Nothing was added. Make this draft into docs now (workspace_draft_create) and start a second draft for the rest.`);
        d.parts.push(...parts);
        if (args.title !== undefined) d.title = args.title;
        d.applied[args.request_id] = digest; d.updated_at = new Date().toISOString();
        save(draftFile(draftId), d);
        const first = d.parts.filter(p => p.type === 'email').length - fresh.length;
        return draftStatus(d, { added: { sections: sectionPart ? sections.length : 0,
          emails: fresh.map((e, i) => ({ n: first + i + 1, date: e.date, from: e.from.slice(0, 120), subject: e.subject.slice(0, 160), characters: e.body.length, whole_text: true, ...(e.complete ? {} : { note: 'over 8 MB: text read from its first 8 MB' }) })),
          ...(skipped.length ? { already_in_draft: skipped } : {}) } });
      });
    }
    if (name === 'workspace_draft_create') {
      const draftId = draftName(args.draft_id);
      if (typeof args.request_id !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_:-]{7,79}$/.test(args.request_id)) throw new Error('request_id must be a stable 8 to 80 character action identifier.');
      if (recorded(args)) return once(name, args, async () => { throw new Error('This request has a saved record.'); });
      const order = args.order === undefined ? 'date' : args.order;
      if (!['date', 'added'].includes(order)) throw new Error('order is date or added.');
      const first = loadDraft(draftId);
      if (!first || !first.parts.length) throw new Error('There is no draft with that draft_id, or it is empty. Add parts with workspace_draft_add first.');
      if (first.created) return { ...first.created.result, reused: true, note: 'This draft was already made into these docs.' };
      const title = args.title !== undefined ? text(args.title, 'title', 200) : first.title;
      if (!title) throw new Error('Give the document a title (here, or in workspace_draft_add).');
      if (title.startsWith('-')) throw new Error('The title cannot start with a dash.');
      if (args.title !== undefined) await refuseLabeled(name, { title });
      const parent = args.folder_id === undefined ? root : id(args.folder_id);
      await within(parent, true);
      const destination = args.destination_folder_id === undefined ? null : await ownerFolder(args.destination_folder_id);
      // 0.58.5 hotfix 8: not a once() record. Each part made is written to the draft as it is made, so a call that stops part-way
      // (a timeout, a Google error) is resumed by calling again, with any request_id: the parts already made are not made twice.
      return withDraftLock(draftId, async () => {
        const d = loadDraft(draftId);
        if (d.created) return { ...d.created.result, reused: true, note: 'This draft was already made into these docs.' };
        const layout = draftLayout(d, order);
        const shape = crypto.createHash('sha256').update(canonical({ order, title, parent, destination: destination ? destination.id : null, parts: layout.map(l => [l.chars, l.checks.length]) })).digest('hex');
        if (d.making && d.making.shape !== shape) {
          if (Object.keys(d.making.docs || {}).length) throw new Error(`This draft was partly made into docs with a different title, folder, order or content (${Object.values(d.making.docs).map(x => x.url).join(', ')}). Call again with the same title, folder and order to finish it, or start a new draft_id.`);
          d.making = null;
        }
        d.making = d.making || { shape, docs: {} };
        const made = [];
        for (const part of layout) {
          const done = d.making.docs[part.index];
          if (done) { made.push(done); continue; }
          const partTitle = part.of > 1 ? `${title.slice(0, 170)} — Part ${part.index + 1} of ${part.of}` : title;
          const temp = fs.mkdtempSync(path.join(stateDir, 'document-'));
          const source = path.join(temp, 'content.html');
          fs.writeFileSync(source, part.html, { mode: 0o600 });
          let fileId;
          try {
            const created = await run(['drive', 'upload', source, '--name', partTitle, '--parent', parent, '--mime-type', 'text/html', '--convert-to', 'doc'], { timeout: 180000 });
            fileId = id((created.file || created).id);
          } catch (error) {
            throw new Error(`${error.message} ${made.length} of ${layout.length} docs were made before this stopped${made.length ? ': ' + made.map(m => m.url).join(', ') : ''}. Call workspace_draft_create again to finish; the docs already made are kept and not made again.`);
          } finally { fs.rmSync(temp, { recursive: true, force: true }); }
          const file = await within(fileId);
          if (file.mimeType !== DOC || !file.parents.includes(parent)) throw new Error(`Part ${part.index + 1} was saved, but its metadata did not match the requested folder: https://docs.google.com/document/d/${fileId}/edit`);
          // Read back and check every piece in order. A piece not found is reported, not hidden: the doc exists and is kept.
          const doc = squash(bodyText(await run(['docs', 'cat', fileId, '--max-bytes', '6000000'], { timeout: 180000 })));
          const missing = [];
          let cursor = 0;
          for (const c of part.checks) {
            const at = doc.indexOf(c.text, cursor);
            if (at < 0) { if (!missing.includes(c.where)) missing.push(c.where); continue; }
            cursor = at + c.text.length;
          }
          if (destination) {
            fs.mkdirSync(path.join(stateDir, 'delivered'), { recursive: true, mode: 0o700 });
            save(deliveredRecord(fileId), { file_id: fileId, folder_id: destination.id, at: new Date().toISOString() });
            await run(['drive', 'move', fileId, '--parent', destination.id]);
            const after = await ownerItem(fileId);
            if (!Array.isArray(after.parents) || !after.parents.includes(destination.id)) throw new Error(`Part ${part.index + 1} was made (https://docs.google.com/document/d/${fileId}/edit) but could not be verified in the owner folder.`);
          }
          const entry = { part: part.index + 1, of: part.of, id: fileId, title: file.name, url: `https://docs.google.com/document/d/${fileId}/edit`, characters: part.chars,
            ...(part.emails ? { emails: `${part.emails[0]} to ${part.emails[1]}` } : {}), content_verified: !missing.length,
            ...(missing.length ? { not_found_in_doc: missing.slice(0, 20) } : {}) };
          d.making.docs[part.index] = entry; save(draftFile(draftId), d);
          made.push(entry);
        }
        const emails = d.parts.filter(p => p.type === 'email').length, characters = d.parts.reduce((n, p) => n + partChars(p), 0);
        const verified = made.every(m => m.content_verified);
        const result = { title, order, emails, characters, docs: made, url: made[0].url, id: made[0].id,
          ...(destination ? { folder_id: destination.id, folder_name: destination.name, left_workspace: true, folder_url: `https://drive.google.com/drive/folders/${destination.id}` } : { folder_id: parent }),
          content_verified: verified,
          ...(verified ? {} : { note: 'The docs were made, but some parts could not be found in them as Google saved them (not_found_in_doc). Open those and check them before relying on them.' }),
          ...(made.length > 1 ? { split: `The record is ${made.length} Google Docs (Part 1 of ${made.length}...); one doc holds about 1,000,000 characters at most.` } : {}) };
        d.created = { at: new Date().toISOString(), url: made[0].url, id: made[0].id, result };
        save(draftFile(draftId), d);
        return result;
      });
    }
    if (name === 'workspace_create_folder') {
      await refuseLabeled(name, args);
      text(args.name, 'folder name', 200);
      if (args.name.startsWith('-')) throw new Error('Folder name cannot start with a dash.');
      const parent = args.parent_folder_id === undefined ? root : id(args.parent_folder_id);
      await within(parent, true);
      return once(name, args, async checkpoint => {
        const created = await run(['drive', 'mkdir', args.name, '--parent', parent]);
        const fileId = id((created.folder || created.file || created).id); checkpoint(fileId);
        const file = await within(fileId, true);
        if (!file.parents.includes(parent)) throw new Error('Folder destination could not be verified.');
        return { id: fileId, name: file.name, url: `https://drive.google.com/drive/folders/${fileId}` };
      });
    }
    id(args.file_id); id(args.destination_folder_id);
    if (args.file_id === root) throw new Error('The assistant workspace root cannot be moved.');
    const file = await within(args.file_id);
    await within(args.destination_folder_id, true);
    if (file.mimeType === FOLDER) throw new Error('Moving folders is not enabled in this version. Move individual files instead.');
    return once(name, args, async () => {
      if (!file.parents.includes(args.destination_folder_id)) await run(['drive', 'move', args.file_id, '--parent', args.destination_folder_id]);
      const after = await within(args.file_id);
      if (!after.parents.includes(args.destination_folder_id)) throw new Error('File destination could not be verified.');
      return { id: after.id, name: after.name, folder_id: args.destination_folder_id, url: `https://drive.google.com/file/d/${after.id}/view` };
    });
  }
  return { call };
}

// 0.59.1: a server without the gog program: the same commands go to the web service, which holds the owner's Google sign-in
// (integrations/web/google_api.py), and nothing else than these commands is accepted there. The folder is the assistant's own, made
// in the owner's Drive the first time it is needed. A prepared page travels through the shared inbox folder, by name.
const hasGog = () => { try { return fs.statSync(path.join(BASE, 'vendor/gog-0.47.1')).isFile(); } catch { return false; } };
async function signinRun(args, { timeout = 45000 } = {}, ask = askWeb, inbox = DOC_INBOX) {
  const words = [...args];
  if (words[0] === 'drive' && words[1] === 'upload') {
    const name = crypto.randomBytes(16).toString('hex') + '.bin';
    fs.writeFileSync(path.join(inbox, name), fs.readFileSync(words[2]), { mode: 0o640 });
    words[2] = name;
  }
  const r = await ask('google_docs', { args: words }, timeout + 5000);
  if (r.json !== undefined) return r.json;
  if (!/^[a-f0-9]{32}\.bin$/.test(String(r.file))) throw new Error('Google sent an answer that could not be read.');
  const file = path.join(inbox, r.file);
  try { return fs.readFileSync(file, 'utf8'); } finally { fs.rmSync(file, { force: true }); }
}
function askWeb(action, args, timeout = 60000) {
  return new Promise((resolve, reject) => {
    const s = require('node:net').createConnection('/run/procurator-web/tools.sock'); let data = '';
    s.setTimeout(timeout);
    s.on('connect', () => s.write(JSON.stringify({ action, args }) + '\n'));
    s.on('data', c => { data += c; if (data.includes('\n')) { s.end(); try { const r = JSON.parse(data.split('\n')[0]); r.ok ? resolve(r.result) : reject(new Error(r.error)); } catch (e) { reject(e); } } });
    s.on('timeout', () => { s.destroy(); reject(new Error('Google did not answer in time. Check the saved request before retrying.')); });
    s.on('error', () => reject(new Error('Google could not be asked right now (the private service did not answer).')));
  });
}
function signinService(ask = askWeb, stateDir = path.join(process.env.OPENCLAW_STATE_DIR || '/home/node/.openclaw', 'google-output')) {
  let made = null;
  return { async call(name, args) {
    const { folder_id: root } = await ask('google_docs_info', {});          // refuses in plain words when Google is not connected
    if (!made || made.root !== root) made = { root, service: makeService({ root, stateDir, run: (a, o) => signinRun(a, o, ask) }) };
    return made.service.call(name, args);
  } };
}

function productionService() {
  if (!hasGog()) return signinService();
  const google = path.join(BASE, 'google');
  const account = JSON.parse(fs.readFileSync(path.join(google, 'account.json'), 'utf8')).email;
  const root = JSON.parse(fs.readFileSync(path.join(google, 'workspace.json'), 'utf8')).folder_id;
  const env = { ...process.env, GOG_HOME: path.join(google, 'home'), GOG_CLIENT: 'procurator-admin', GOG_ACCOUNT: account, GOG_KEYRING_BACKEND: 'file', GOG_KEYRING_PASSWORD: fs.readFileSync(path.join(google, 'keyring-password'), 'utf8') };
  for (const key of ['GOG_ACCESS_TOKEN', 'GOG_AUTH_MODE', 'GOG_GOOGLE_API_BASE_URL']) delete env[key];
  // 0.58.5 hotfix 1: drive.copy and docs.find-replace added (both are in the pinned gog 0.47.1). Still exact names only: no delete, no share.
  const commands = 'drive.get,drive.mkdir,drive.upload,drive.move,docs.cat,drive.copy,docs.find-replace';
  const rootArgs = ['--home', env.GOG_HOME, '--client', env.GOG_CLIENT, '--account', account, '--json', '--no-input', '--gmail-no-send', '--enable-commands-exact', commands];
  // 0.58.5 hotfix 6: a long doc (workspace_draft_create) uploads and reads back up to ~900,000 characters: a longer wait for those two
  // calls, and room for the answer (the 1 MB buffer failed any doc longer than about 500,000 characters as "Google request failed").
  async function run(args, { timeout = 45000 } = {}) {
    let output;
    try { output = await execFile(path.join(BASE, 'vendor/gog-0.47.1'), [...rootArgs, ...args], { env, timeout, maxBuffer: 16 * 1048576 }); }
    catch (error) {
      const diagnostics = path.join(google, 'operations', 'diagnostics');
      fs.mkdirSync(diagnostics, { recursive: true, mode: 0o700 });
      fs.writeFileSync(path.join(diagnostics, `${crypto.randomUUID()}.json`), JSON.stringify({ at: new Date().toISOString(), command: args.slice(0, 2), code: error.code, signal: error.signal, stderr: error.stderr }), { mode: 0o600 });
      throw new Error('Google request failed or timed out. The operator must check the saved request before retrying.');
    }
    try { return JSON.parse(output.stdout); } catch { return output.stdout; }
  }
  return makeService({ root, stateDir: path.join(google, 'operations'), run });
}
module.exports = { tools, makeService, productionService, signinService, signinRun, askWeb, hasGog, documentHtml, bodyText, editList, socketLabelCheck };
