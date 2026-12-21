'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { makeService, documentHtml } = require('./core.cjs');
const ROOT = 'ROOT_FOLDER_123456';
const CHILD = 'CHILD_FOLDER_12345';
const FILE = 'WORKSPACE_FILE_1234';
const OUTSIDE = 'OUTSIDE_FOLDER_1234';
function setup(t, options = {}) {
  const stateDir = fs.mkdtempSync(path.join(os.tmpdir(), 'google-output-test-'));
  t.after(() => fs.rmSync(stateDir, { recursive: true, force: true }));
  const files = new Map([
    [ROOT, { id: ROOT, mimeType: 'application/vnd.google-apps.folder', name: 'Workspace', parents: ['MYDRIVE_ROOT_12345'] }],
    [CHILD, { id: CHILD, mimeType: 'application/vnd.google-apps.folder', name: 'Subfolder', parents: [ROOT] }],
    [FILE, { id: FILE, mimeType: 'application/vnd.google-apps.document', name: 'Existing', parents: [ROOT] }],
    [OUTSIDE, { id: OUTSIDE, mimeType: 'application/vnd.google-apps.folder', name: 'Outside', parents: [] }],
  ]);
  let mutations = 0;
  async function run(args) {
    if (args[0] === 'drive' && args[1] === 'get') return { file: files.get(args[2]) || { id: args[2], parents: [] } };
    if (args[0] === 'docs' && args[1] === 'cat') return { text: options.badContent ? 'wrong text' : 'Test document\nExample & literal <img> text.\nNext steps\nConfirm the saved link.' };
    mutations++;
    if (options.delay) await options.delay;
    if (options.fail) throw new Error('Simulated ambiguous provider timeout.');
    if (args[1] === 'upload') {
      const id = 'NEW_DOCUMENT_12345';
      files.set(id, { id, name: args[args.indexOf('--name') + 1], mimeType: 'application/vnd.google-apps.document', parents: [args[args.indexOf('--parent') + 1]] });
      return { file: files.get(id) };
    }
    if (args[1] === 'mkdir') {
      const id = 'NEW_FOLDER_1234567';
      files.set(id, { id, name: args[2], mimeType: 'application/vnd.google-apps.folder', parents: [args[args.indexOf('--parent') + 1]] });
      return { folder: files.get(id) };
    }
    if (args[1] === 'move') { files.get(args[2]).parents = [args[4]]; return {}; }
    throw new Error('Unexpected command');
  }
  const asked = [];
  const labelCheck = async (tool, text) => { asked.push({ tool, text }); return { tainted: false, allowed: true }; };
  return { service: makeService({ root: ROOT, stateDir, run, labelCheck }), files, stateDir, run, mutations: () => mutations, asked };
}
const document = { request_id: 'document-test-0001', title: 'Test document', intro: 'Example & literal <img> text.', sections: [{ heading: 'Next steps', bullets: ['Confirm the saved link.'] }] };
test('document text is escaped; arbitrary HTML cannot load remote images', () => {
  const { html } = documentHtml(document);
  assert.match(html, /&lt;img&gt;/);
  assert.doesNotMatch(html, /<img[ >]/);
  assert.match(html, /<h2>Next steps<\/h2>/);
  assert.match(html, /<ul><li>/);
});
test('a repeated completed request returns its original link without another write', async t => {
  const x = setup(t);
  const first = await x.service.call('workspace_create_document', document);
  const reordered = Object.fromEntries(Object.entries(document).reverse());
  const again = await x.service.call('workspace_create_document', reordered);
  assert.equal(first.content_verified, true);
  assert.equal(again.id, first.id);
  assert.equal(again.reused, true);
  assert.equal(x.mutations(), 1);
  await assert.rejects(x.service.call('workspace_create_document', { ...document, title: 'Different document' }), /different action details/);
  assert.equal(x.mutations(), 1);
});
test('outside destinations, outside sources, shortcuts and the workspace root cannot be moved', async t => {
  const x = setup(t);
  await assert.rejects(x.service.call('workspace_create_document', { ...document, folder_id: OUTSIDE }), /outside/);
  await assert.rejects(x.service.call('workspace_move_file', { request_id: 'move-test-0001', file_id: FILE, destination_folder_id: OUTSIDE }), /outside/);
  await assert.rejects(x.service.call('workspace_move_file', { request_id: 'move-test-0002', file_id: OUTSIDE, destination_folder_id: CHILD }), /outside/);
  await assert.rejects(x.service.call('workspace_move_file', { request_id: 'move-test-0003', file_id: ROOT, destination_folder_id: CHILD }), /root cannot be moved/);
  x.files.get(FILE).mimeType = 'application/vnd.google-apps.shortcut';
  await assert.rejects(x.service.call('workspace_move_file', { request_id: 'move-test-0004', file_id: FILE, destination_folder_id: CHILD }), /unavailable/);
  assert.equal(x.mutations(), 0);
});
test('allowed folder creation and file moves are verified', async t => {
  const x = setup(t);
  const folder = await x.service.call('workspace_create_folder', { request_id: 'folder-test-0001', name: 'Documents' });
  assert.equal(x.files.get(folder.id).parents[0], ROOT);
  const moved = await x.service.call('workspace_move_file', { request_id: 'move-test-0005', file_id: FILE, destination_folder_id: CHILD });
  assert.equal(moved.folder_id, CHILD);
  assert.equal(x.files.get(FILE).parents[0], CHILD);
});
test('uncertain writes remain blocked across a fresh process/service', async t => {
  const x = setup(t, { fail: true });
  await assert.rejects(x.service.call('workspace_create_document', document), /saved for review/);
  const fresh = makeService({ root: ROOT, stateDir: x.stateDir, run: x.run, labelCheck: async () => ({ tainted: false, allowed: true }) });
  await assert.rejects(fresh.call('workspace_create_document', document), /needs operator review/);
  assert.equal(x.mutations(), 1);
});
test('failed read-back retains the created ID and never recreates the document', async t => {
  const x = setup(t, { badContent: true });
  await assert.rejects(x.service.call('workspace_create_document', document), /Created item: NEW_DOCUMENT_12345/);
  await assert.rejects(x.service.call('workspace_create_document', document), /needs operator review/);
  assert.equal(x.mutations(), 1);
});
test('concurrent copies of an action cannot both write', async t => {
  let release;
  const delay = new Promise(resolve => { release = resolve; });
  const x = setup(t, { delay });
  const first = x.service.call('workspace_create_document', document);
  await new Promise(resolve => setImmediate(resolve));
  const other = makeService({ root: ROOT, stateDir: x.stateDir, run: x.run, labelCheck: async () => ({ tainted: false, allowed: true }) });
  await assert.rejects(other.call('workspace_create_document', document), /in progress/);
  release();
  await first;
  assert.equal(x.mutations(), 1);
});
test('unknown tool fields and shell/credential-style arguments are refused', async t => {
  const x = setup(t);
  await assert.rejects(x.service.call('workspace_create_document', { ...document, argv: ['auth', 'tokens', 'export'] }), /Unexpected/);
  await assert.rejects(x.service.call('workspace_create_folder', { request_id: 'folder-test-0002', name: '--parent=outside' }), /dash/);
  await assert.rejects(x.service.call('workspace_move_file', { request_id: 'move-test-0006', file_id: '../../credentials', destination_folder_id: CHILD }), /identifier/);
  assert.equal(x.mutations(), 0);
});

// 0.38.5 (Nov 18): a Nov 12 lab panel was written into a Google Doc because nothing checked it. The plugin
// connector gate cannot see this server — it is an in-gateway MCP process — so the check lives here and fails
// closed. These tests are the gate: do not relax them to make a write pass.
test('labeled text is refused and nothing is written to Drive', async t => {
  const x = setup(t);
  const service = makeService({ root: ROOT, stateDir: x.stateDir, run: x.run,
    labelCheck: async () => ({ tainted: true, allowed: false, hard_block: true, label_kinds: ['health'],
      reason: 'The text carries health details, and this is a store destination.' }) });
  const before = x.mutations();
  await assert.rejects(
    () => service.call('workspace_create_document', { request_id: 'r-labeled-0001', title: 'Results',
      sections: [{ heading: 'Lipids', bullets: ['Total cholesterol 201 mg/dL High'] }] }),
    /store destination|never written to Google Drive/);
  assert.equal(x.mutations(), before, 'no Drive write may happen when the text is labeled');
});

test('a label check that cannot run fails closed', async t => {
  const x = setup(t);
  const service = makeService({ root: ROOT, stateDir: x.stateDir, run: x.run,
    labelCheck: async () => { throw new Error('socket missing'); } });
  const before = x.mutations();
  await assert.rejects(
    () => service.call('workspace_create_document', { request_id: 'r-nocheck-0001', title: 'Anything',
      sections: [{ heading: 'H', paragraphs: ['text'] }] }),
    /label check could not run/);
  assert.equal(x.mutations(), before, 'an unavailable check must not fall open');
});

test('the check sees the written text and not the bookkeeping ids', async t => {
  const x = setup(t);
  await x.service.call('workspace_create_document', document);
  const seen = x.asked.find(a => a.tool === 'workspace_create_document');
  assert.ok(seen, 'the document write asks the label check');
  assert.match(seen.text, /Test document/);
  assert.match(seen.text, /Confirm the saved link\./);
  assert.ok(!seen.text.includes(document.request_id), 'the request id is bookkeeping, not written text');
});

test('folder creation is checked too', async t => {
  const x = setup(t);
  await x.service.call('workspace_create_folder', { request_id: 'r-folder-00001', name: 'Lab results Nov 12' });
  assert.ok(x.asked.some(a => a.tool === 'workspace_create_folder' && /Lab results Nov 12/.test(a.text)));
});

// 0.56.3 (T-72, Dec 6): no title above the owner's text unless asked; a doc the assistant made can be revised.
test('the title is the file name; a heading in the body only with title_in_body', () => {
  assert.doesNotMatch(documentHtml(document).html, /<h1>/);
  assert.match(documentHtml({ ...document, title_in_body: true }).html, /<h1>Test document<\/h1>/);
  assert.deepEqual(documentHtml(document).expected.includes('Test document'), false);
  assert.throws(() => documentHtml({ ...document, title_in_body: 'yes' }), /true or false/);
});
test('revise: a verified new version in the same folder, the earlier one moved to Earlier versions, nothing deleted', async t => {
  const x = setup(t);
  const r = await x.service.call('workspace_revise_document', { request_id: 'revise-test-0001', file_id: FILE, intro: document.intro, sections: document.sections });
  assert.equal(r.id, 'NEW_DOCUMENT_12345'); assert.equal(r.title, 'Existing'); assert.equal(r.folder_id, ROOT); assert.equal(r.content_verified, true);
  assert.equal(x.files.get('NEW_DOCUMENT_12345').name, 'Existing');
  assert.deepEqual(x.files.get(FILE).parents, ['NEW_FOLDER_1234567']);
  assert.equal(x.files.get('NEW_FOLDER_1234567').name, 'Earlier versions');
  assert.deepEqual(r.earlier_version, { id: FILE, folder_id: 'NEW_FOLDER_1234567', url: `https://docs.google.com/document/d/${FILE}/edit` });
  assert.equal(JSON.parse(fs.readFileSync(path.join(x.stateDir, 'earlier-versions.json'), 'utf8')).folder_id, 'NEW_FOLDER_1234567');
  assert.equal(x.asked.at(-1).tool, 'workspace_revise_document');
  const again = await x.service.call('workspace_revise_document', { request_id: 'revise-test-0001', file_id: FILE, intro: document.intro, sections: document.sections });
  assert.equal(again.reused, true);
});
test('revise refuses folders and anything outside the workspace', async t => {
  const x = setup(t);
  await assert.rejects(x.service.call('workspace_revise_document', { request_id: 'revise-test-0002', file_id: CHILD, sections: document.sections }), /Only Google Docs/);
  await assert.rejects(x.service.call('workspace_revise_document', { request_id: 'revise-test-0003', file_id: OUTSIDE, sections: document.sections }), /outside the assistant workspace/);
  await assert.rejects(x.service.call('workspace_revise_document', { request_id: 'revise-test-0004', file_id: ROOT, sections: document.sections }), /not a document/);
  assert.equal(x.mutations(), 0);
});
test('revise: unverified text is not followed by a move', async t => {
  const x = setup(t, { badContent: true });
  await assert.rejects(x.service.call('workspace_revise_document', { request_id: 'revise-test-0005', file_id: FILE, intro: document.intro, sections: document.sections }), /could not be verified/);
  assert.deepEqual(x.files.get(FILE).parents, [ROOT], 'the earlier version stays where it was');
});

// 0.58.5 hotfix 1 (Dec 21, T-139 to T-143): a long doc is corrected in place by exact find-and-replace, a doc is copied by
// Google, and a finished file goes into a private folder of the owner's own. Five tasks in a row had stopped at "the only
// edit tool replaces the whole 57,087-character document" and "the move tool is confined to the assistant workspace".
const { tools: TOOLS, bodyText, editList } = require('./core.cjs');
const DOCUMENT = 'application/vnd.google-apps.document';
const FOLDER_TYPE = 'application/vnd.google-apps.folder';
const DRAFT = 'TRANSCRIPT_DRAFT_01';
const OWNER_FOLDER = 'OWNER_CASE_FOLDER1';
const SHARED_FOLDER = 'SHARED_FOLDER_1234';
const OTHERS_FOLDER = 'OTHERS_FOLDER_1234';
const OWNER_DOC = 'OWNER_OWN_DOC_1234';
const DRAFT_TEXT = 'Index\n1. Aug 14 undefined\n2. Aug 21 undefined\nMESSAGE 9\nThe meeting was on day of the hearing.\nCounsel stated the file was complete.\nSent 2:51 pm';
function desk(t, options = {}) {
  const stateDir = fs.mkdtempSync(path.join(os.tmpdir(), 'google-output-edit-'));
  t.after(() => fs.rmSync(stateDir, { recursive: true, force: true }));
  const files = new Map([
    [ROOT, { id: ROOT, mimeType: FOLDER_TYPE, name: 'Workspace', parents: ['MYDRIVE_ROOT_12345'], ownedByMe: true, shared: false }],
    [CHILD, { id: CHILD, mimeType: FOLDER_TYPE, name: 'Subfolder', parents: [ROOT], ownedByMe: true, shared: false }],
    [DRAFT, { id: DRAFT, mimeType: DOCUMENT, name: 'Working transcript', parents: [ROOT], ownedByMe: true, shared: false }],
    [OWNER_FOLDER, { id: OWNER_FOLDER, mimeType: FOLDER_TYPE, name: 'Case folder', parents: ['MYDRIVE_ROOT_12345'], ownedByMe: true, shared: false }],
    [SHARED_FOLDER, { id: SHARED_FOLDER, mimeType: FOLDER_TYPE, name: 'Shared with counsel', parents: ['MYDRIVE_ROOT_12345'], ownedByMe: true, shared: true }],
    [OTHERS_FOLDER, { id: OTHERS_FOLDER, mimeType: FOLDER_TYPE, name: 'Someone else\'s', parents: [], ownedByMe: false, shared: true }],
    [OWNER_DOC, { id: OWNER_DOC, mimeType: DOCUMENT, name: 'Owner\'s own notes', parents: [OWNER_FOLDER], ownedByMe: true, shared: false }],
    ['MYDRIVE_ROOT_12345', { id: 'MYDRIVE_ROOT_12345', mimeType: FOLDER_TYPE, name: 'My Drive', parents: [], ownedByMe: true, shared: false }],
  ]);
  const texts = new Map([[DRAFT, DRAFT_TEXT], [OWNER_DOC, 'Owner text.']]);
  const calls = [];
  let made = 0;
  async function run(args) {
    calls.push(args);
    if (args[0] === 'drive' && args[1] === 'get') {
      const f = files.get(args[2]) || { id: args[2], parents: [] };
      const wanted = args[args.indexOf('--fields') + 1].split(',');
      // Like gog: Drive's Go structs leave out false yes/no fields (omitempty), so a private folder has no "shared" at all.
      return { file: Object.fromEntries(Object.entries(f).filter(([k, v]) => wanted.includes(k) && v !== false && !(options.noOwnerFields && ['ownedByMe', 'shared'].includes(k)))) };
    }
    if (args[0] === 'docs' && args[1] === 'cat') return options.catShape ? options.catShape(texts.get(args[2])) : { text: texts.get(args[2]) };
    if (args[1] === 'mkdir') {
      const id = `MADE_FOLDER_${String(++made).padStart(6, '0')}`;
      files.set(id, { id, name: args[2], mimeType: FOLDER_TYPE, parents: [args[args.indexOf('--parent') + 1]], ownedByMe: true, shared: false });
      return { folder: files.get(id) };
    }
    if (args[1] === 'copy') {
      if (options.failCopy) throw new Error('Simulated provider failure.');
      const id = `MADE_COPY_${String(++made).padStart(8, '0')}`;
      files.set(id, { ...files.get(args[2]), id, name: args[3], parents: [args[args.indexOf('--parent') + 1]], ownedByMe: true, shared: false });
      texts.set(id, texts.get(args[2]));
      return { file: files.get(id) };
    }
    if (args[1] === 'move') { files.get(args[2]).parents = [args[args.indexOf('--parent') + 1]]; return {}; }
    if (args[1] === 'find-replace') {
      const [docId, find, replace = ''] = args.slice(args.indexOf('--') + 1);
      const before = texts.get(docId);
      const count = before.split(find).length - 1;
      if (options.failAtEdit && calls.filter(c => c[1] === 'find-replace').length === options.failAtEdit) throw new Error('Simulated provider failure.');
      if (!options.silentNoop) texts.set(docId, before.split(find).join(replace));
      return options.report === false ? {} : { replacements: options.misreport ?? count };
    }
    throw new Error('Unexpected command ' + args.slice(0, 2).join(' '));
  }
  const asked = [];
  const labelCheck = options.labelCheck || (async (tool, text) => { asked.push({ tool, text }); return { tainted: false, allowed: true }; });
  const writes = () => calls.filter(c => !(c[0] === 'drive' && c[1] === 'get') && !(c[0] === 'docs' && c[1] === 'cat'));
  return { service: makeService({ root: ROOT, stateDir, run, labelCheck }), files, texts, calls, writes, asked, stateDir, run };
}
const FIXES = [
  { find: ' undefined', replace: '', occurrences: 2 },
  { find: 'was on day of', replace: 'was on the day of' },
  { find: 'Sent 2:51 pm', replace: 'Sent 3:51 pm (Eastern; the quoted chain shows 2:51 pm Central)' },
];

test('edit: exact replacements are applied in place, in order, with the same link and a kept copy', async t => {
  const x = desk(t);
  const r = await x.service.call('workspace_edit_document', { request_id: 'edit-test-0001', file_id: DRAFT, edits: FIXES });
  assert.equal(r.id, DRAFT); assert.equal(r.same_link, true); assert.equal(r.content_verified, true);
  assert.equal(r.edits_applied, 3); assert.equal(r.replacements, 4);
  assert.equal(x.texts.get(DRAFT), 'Index\n1. Aug 14\n2. Aug 21\nMESSAGE 9\nThe meeting was on the day of the hearing.\nCounsel stated the file was complete.\nSent 3:51 pm (Eastern; the quoted chain shows 2:51 pm Central)');
  assert.deepEqual(x.files.get(DRAFT).parents, [ROOT], 'the doc stays where it is');
  const kept = x.files.get(r.earlier_version.id);
  assert.match(kept.name, /^Before edit \d{4}-\d\d-\d\d \d\d:\d\d UTC - Working transcript$/);
  assert.equal(x.files.get(kept.parents[0]).name, 'Earlier versions');
  assert.equal(x.texts.get(r.earlier_version.id), DRAFT_TEXT, 'the copy holds the doc as it was');
  const sent = x.calls.filter(c => c[1] === 'find-replace');
  assert.equal(sent.length, 3);
  assert.deepEqual(sent[0], ['docs', 'find-replace', '--match-case', '--force', '--', DRAFT, ' undefined'], 'an empty replacement sends no replacement argument');
  assert.deepEqual(sent[1].slice(0, 5), ['docs', 'find-replace', '--match-case', '--force', '--']);
  assert.ok(x.calls.findIndex(c => c[1] === 'copy') < x.calls.findIndex(c => c[1] === 'find-replace'), 'the copy is made before the first change');
  const again = await x.service.call('workspace_edit_document', { request_id: 'edit-test-0001', file_id: DRAFT, edits: FIXES });
  assert.equal(again.reused, true);
  assert.equal(x.calls.filter(c => c[1] === 'find-replace').length, 3, 'a repeated request writes nothing more');
});
test('edit: a 57,000-character doc is corrected without its text passing through the tool call', async t => {
  const x = desk(t);
  const long = Array.from({ length: 24 }, (_, i) => `MESSAGE ${i + 1} undefined\n` + 'Verbatim text of the message. '.repeat(79)).join('\n');
  assert.ok(long.length > 57000);
  x.texts.set(DRAFT, long);
  const args = { request_id: 'edit-test-long1', file_id: DRAFT, edits: [{ find: ' undefined', replace: '', occurrences: 24 }] };
  assert.ok(JSON.stringify(args).length < 200);
  const r = await x.service.call('workspace_edit_document', args);
  assert.equal(r.replacements, 24);
  assert.equal(x.texts.get(DRAFT).length, long.length - 24 * ' undefined'.length);
  assert.ok(!x.texts.get(DRAFT).includes('undefined'));
});
test('edit: a wrong count or text that is not there changes nothing, and says what the doc has', async t => {
  const x = desk(t);
  const call = edits => x.service.call('workspace_edit_document', { request_id: 'edit-test-0002', file_id: DRAFT, edits });
  await assert.rejects(call([{ find: ' undefined', replace: '' }]), /Nothing was changed\. Edit 1: find appears 2 times, not 1\./);
  await assert.rejects(call([FIXES[1], { find: 'was  on day of', replace: 'x' }]), /Edit 2: find appears 0 times, not 1\. That text is not in the doc as it stands \(after the edits before this one\)/);
  await assert.rejects(call([{ find: 'the file  was complete', replace: 'x' }]), /different spacing or across a line break/);
  await assert.rejects(call([{ find: 'counsel stated', replace: 'x' }]), /different capital letters/);
  await assert.rejects(call([{ find: 'never written', replace: 'x' }]), /not in the doc/);
  assert.equal(x.writes().length, 0, 'not one write, not even the copy');
  assert.equal(x.texts.get(DRAFT), DRAFT_TEXT);
  const r = await call(FIXES);   // a refusal before any write leaves the request_id free
  assert.equal(r.edits_applied, 3);
});
test('edit: malformed edits are refused before the doc is read', async t => {
  const x = desk(t);
  const call = (edits, extra = {}) => x.service.call('workspace_edit_document', { request_id: 'edit-test-0003', file_id: DRAFT, edits, ...extra });
  await assert.rejects(call([]), /1 to 40 edits/);
  await assert.rejects(call(Array.from({ length: 41 }, () => FIXES[1])), /1 to 40 edits/);
  await assert.rejects(call([{ find: 'on day of\nthe hearing', replace: 'x' }]), /Edit 1: find must be .* \(no line break\)/);
  await assert.rejects(call([{ find: '   ', replace: 'x' }]), /Edit 1: find must be/);
  await assert.rejects(call([{ find: 'a', replace: 'a' }]), /the same text/);
  await assert.rejects(call([{ find: 'a', replace: 'b', occurrences: 0 }]), /whole number from 1 to 500/);
  await assert.rejects(call([{ find: 'a', replace: 'b', all: true }]), /Unexpected/);
  await assert.rejects(call([{ find: 'a' }]), /replace must be text/);
  await assert.rejects(call(FIXES, { argv: ['auth', 'tokens'] }), /Unexpected/);
  assert.equal(x.calls.length, 0);
  assert.equal(editList([{ find: 'a', replace: '' }])[0].occurrences, 1);
});
test('edit: text that starts with a dash is data, sent after "--"', async t => {
  const x = desk(t);
  x.texts.set(DRAFT, 'Fee: --force 5\nEnd');
  await x.service.call('workspace_edit_document', { request_id: 'edit-test-0004', file_id: DRAFT, edits: [{ find: '--force 5', replace: '--readonly -5%' }] });
  const sent = x.calls.find(c => c[1] === 'find-replace');
  assert.deepEqual(sent.slice(sent.indexOf('--') + 1), [DRAFT, '--force 5', '--readonly -5%']);
  assert.equal(x.texts.get(DRAFT), 'Fee: --readonly -5%\nEnd');
});
test('edit: only docs the assistant made; never a folder, the root, or an owner doc it did not file', async t => {
  const x = desk(t);
  const call = file_id => x.service.call('workspace_edit_document', { request_id: 'edit-test-0005', file_id, edits: FIXES });
  await assert.rejects(call(OWNER_DOC), /outside the assistant workspace/);
  await assert.rejects(call(CHILD), /Only a Google Doc/);
  await assert.rejects(call(ROOT), /not a document/);
  await assert.rejects(call('../../credentials'), /identifier/);
  assert.equal(x.writes().length, 0);
  assert.equal(x.texts.get(OWNER_DOC), 'Owner text.');
});
test('edit: a labeled replacement is refused and nothing is written; a check that cannot run fails closed', async t => {
  const refused = desk(t, { labelCheck: async () => ({ tainted: true, allowed: false, reason: 'The text carries health details, and this is a store destination.' }) });
  await assert.rejects(refused.service.call('workspace_edit_document', { request_id: 'edit-test-0006', file_id: DRAFT, edits: FIXES }), /store destination/);
  assert.equal(refused.writes().length, 0);
  const down = desk(t, { labelCheck: async () => { throw new Error('socket missing'); } });
  await assert.rejects(down.service.call('workspace_edit_document', { request_id: 'edit-test-0007', file_id: DRAFT, edits: FIXES }), /label check could not run/);
  assert.equal(down.writes().length, 0);
  const x = desk(t);
  await x.service.call('workspace_edit_document', { request_id: 'edit-test-0008', file_id: DRAFT, edits: FIXES });
  const seen = x.asked.find(a => a.tool === 'workspace_edit_document');
  assert.match(seen.text, /was on the day of/);
  assert.ok(!seen.text.includes('was on day of'), 'the check sees what is written, not what is removed');
});
test('edit: a result that cannot be verified is an error that names the kept copy, and is not repeated', async t => {
  const wrongCount = desk(t, { misreport: 7 });
  await assert.rejects(wrongCount.service.call('workspace_edit_document', { request_id: 'edit-test-0009', file_id: DRAFT, edits: FIXES }),
    /Edit 1 changed 7 places, not 2\. 0 of 3 edits had been applied when this stopped\. The doc as it was before them is kept here: https:\/\/docs\.google\.com\/document\/d\/MADE_COPY_\d+\/edit Request saved for review/);
  const noop = desk(t, { silentNoop: true, report: false });
  await assert.rejects(noop.service.call('workspace_edit_document', { request_id: 'edit-test-0010', file_id: DRAFT, edits: FIXES }), /is not the expected text\. 3 of 3 edits/);
  await assert.rejects(noop.service.call('workspace_edit_document', { request_id: 'edit-test-0010', file_id: DRAFT, edits: FIXES }), /needs operator review/);
  const midway = desk(t, { failAtEdit: 2 });
  await assert.rejects(midway.service.call('workspace_edit_document', { request_id: 'edit-test-0011', file_id: DRAFT, edits: FIXES }), /1 of 3 edits had been applied when this stopped\. The doc as it was before them is kept here/);
  const noCopy = desk(t, { failCopy: true });
  await assert.rejects(noCopy.service.call('workspace_edit_document', { request_id: 'edit-test-0012', file_id: DRAFT, edits: FIXES }), /Simulated/);
  assert.equal(noCopy.calls.filter(c => c[1] === 'find-replace').length, 0, 'no copy of the doc as it was, no change');
  const quiet = desk(t, { report: false });   // gog's answer carries no count: the read-back alone decides
  assert.equal((await quiet.service.call('workspace_edit_document', { request_id: 'edit-test-0013', file_id: DRAFT, edits: FIXES })).content_verified, true);
});
test('the text of a doc is found in whatever shape the reader returns', () => {
  assert.equal(bodyText('plain'), 'plain');
  assert.equal(bodyText({ text: 'a' }), 'a');
  assert.equal(bodyText({ document: { content: 'b' } }), 'b');
  assert.equal(bodyText({ tabs: [{ title: 'One', text: 'c' }, { title: 'Two', text: 'd' }] }), 'c\nd');
  assert.equal(bodyText({ documentId: 'DOC_ID_1234567890', title: 'Short', payload: { value: 'The long body of the document.' } }), 'The long body of the document.');
});
test('edit works when the reader wraps the text in an unknown shape', async t => {
  const x = desk(t, { catShape: text => ({ documentId: DRAFT, revision: String(Math.random()), payload: { value: text } }) });
  assert.equal((await x.service.call('workspace_edit_document', { request_id: 'edit-test-0014', file_id: DRAFT, edits: FIXES })).content_verified, true);
});

test('copy: Google copies the doc into the workspace under a new name; the source is not touched', async t => {
  const x = desk(t);
  const r = await x.service.call('workspace_copy_document', { request_id: 'copy-test-0001', file_id: DRAFT, title: 'Final transcript' });
  assert.equal(x.files.get(r.id).name, 'Final transcript'); assert.deepEqual(x.files.get(r.id).parents, [ROOT]);
  assert.equal(x.texts.get(r.id), DRAFT_TEXT); assert.equal(r.copied_from, DRAFT);
  const own = await x.service.call('workspace_copy_document', { request_id: 'copy-test-0002', file_id: OWNER_DOC, title: 'Working copy', folder_id: CHILD });
  assert.deepEqual(x.files.get(own.id).parents, [CHILD]);
  assert.deepEqual(x.files.get(OWNER_DOC).parents, [OWNER_FOLDER]); assert.equal(x.texts.get(OWNER_DOC), 'Owner text.');
  await x.service.call('workspace_edit_document', { request_id: 'copy-test-0003', file_id: own.id, edits: [{ find: 'Owner text.', replace: 'Owner text, corrected.' }] });
  assert.equal(x.texts.get(OWNER_DOC), 'Owner text.', 'the copy is corrected, never the owner\'s original');
  const before = x.writes().length;
  await assert.rejects(x.service.call('workspace_copy_document', { request_id: 'copy-test-0004', file_id: DRAFT, title: 'x', folder_id: OWNER_FOLDER }), /outside the assistant workspace/);
  await assert.rejects(x.service.call('workspace_copy_document', { request_id: 'copy-test-0005', file_id: CHILD, title: 'x' }), /Only a Google Doc/);
  await assert.rejects(x.service.call('workspace_copy_document', { request_id: 'copy-test-0006', file_id: DRAFT, title: '--parent=elsewhere' }), /dash/);
  assert.equal(x.writes().length, before);
});

test('deliver: a finished file moves into a private folder of the owner\'s own, and can still be corrected there', async t => {
  const x = desk(t);
  const r = await x.service.call('workspace_deliver_file', { request_id: 'deliver-test-001', file_id: DRAFT, destination_folder_id: OWNER_FOLDER });
  assert.deepEqual(x.files.get(DRAFT).parents, [OWNER_FOLDER]);
  assert.equal(r.id, DRAFT); assert.equal(r.folder_name, 'Case folder'); assert.equal(r.left_workspace, true);
  assert.equal(r.url, `https://docs.google.com/document/d/${DRAFT}/edit`); assert.equal(r.folder_url, `https://drive.google.com/drive/folders/${OWNER_FOLDER}`);
  assert.equal(JSON.parse(fs.readFileSync(path.join(x.stateDir, 'delivered', `${DRAFT}.json`), 'utf8')).folder_id, OWNER_FOLDER);
  assert.deepEqual(x.writes().map(c => c[1]), ['move'], 'one move; nothing created, changed or deleted in the owner folder');
  const edited = await x.service.call('workspace_edit_document', { request_id: 'deliver-test-002', file_id: DRAFT, edits: [FIXES[1]] });
  assert.equal(edited.content_verified, true);
  assert.deepEqual(x.files.get(DRAFT).parents, [OWNER_FOLDER]);
  assert.equal(x.files.get(x.files.get(edited.earlier_version.id).parents[0]).name, 'Earlier versions', 'the kept copy goes to the workspace, not the owner folder');
  // The same file is no longer the assistant's to move or rewrite wholesale.
  await assert.rejects(x.service.call('workspace_move_file', { request_id: 'deliver-test-003', file_id: DRAFT, destination_folder_id: CHILD }), /outside/);
  await assert.rejects(x.service.call('workspace_revise_document', { request_id: 'deliver-test-004', file_id: DRAFT, sections: document.sections }), /outside/);
  // If the owner later shares it, the assistant stops changing it.
  x.files.get(DRAFT).shared = true;
  await assert.rejects(x.service.call('workspace_edit_document', { request_id: 'deliver-test-005', file_id: DRAFT, edits: [FIXES[2]] }), /will not change this doc any more: it is shared with other people/);
});
test('deliver: never into a folder other people can see, never from outside, never a folder', async t => {
  const x = desk(t);
  const call = (file_id, destination_folder_id, n) => x.service.call('workspace_deliver_file', { request_id: `deliver-test-1${n}0`, file_id, destination_folder_id });
  await assert.rejects(call(DRAFT, SHARED_FOLDER, 1), /Refused: it is shared with other people, so .* Nothing was moved/);
  await assert.rejects(call(DRAFT, OTHERS_FOLDER, 2), /Drive does not show it as the owner's own/);
  await assert.rejects(call(DRAFT, CHILD, 3), /use workspace_move_file/);
  await assert.rejects(call(DRAFT, ROOT, 4), /already in it/);
  await assert.rejects(call(DRAFT, OWNER_DOC, 5), /must be a folder/);
  await assert.rejects(call(OWNER_DOC, OWNER_FOLDER, 6), /outside the assistant workspace/);
  await assert.rejects(call(CHILD, OWNER_FOLDER, 7), /not folders/);
  await assert.rejects(call(ROOT, OWNER_FOLDER, 8), /root cannot be moved/);
  x.files.get(OWNER_FOLDER).driveId = 'SHARED_DRIVE_12345';
  await assert.rejects(call(DRAFT, OWNER_FOLDER, 9), /shared drive/);
  assert.equal(x.writes().length, 0);
  assert.deepEqual(x.files.get(DRAFT).parents, [ROOT]);
  assert.equal(fs.existsSync(path.join(x.stateDir, 'delivered')), false);
  const blind = desk(t, { noOwnerFields: true });   // Drive does not say who owns the folder: refuse
  await assert.rejects(blind.service.call('workspace_deliver_file', { request_id: 'deliver-test-200', file_id: DRAFT, destination_folder_id: OWNER_FOLDER }), /Drive does not show it as the owner's own/);
  assert.equal(blind.writes().length, 0);
});
test('the workspace boundary of the older tools is unchanged', async t => {
  const x = desk(t);
  await assert.rejects(x.service.call('workspace_move_file', { request_id: 'boundary-test-01', file_id: DRAFT, destination_folder_id: OWNER_FOLDER }), /outside/);
  await assert.rejects(x.service.call('workspace_create_document', { ...document, request_id: 'boundary-test-02', folder_id: OWNER_FOLDER }), /outside/);
  await assert.rejects(x.service.call('workspace_create_folder', { request_id: 'boundary-test-03', name: 'New', parent_folder_id: OWNER_FOLDER }), /outside/);
  assert.equal(x.writes().length, 0);
});
test('the new tools are listed with honest hints', () => {
  const by = Object.fromEntries(TOOLS.map(tool => [tool.name, tool]));
  for (const name of ['workspace_edit_document', 'workspace_copy_document', 'workspace_deliver_file']) {
    assert.ok(by[name], name); assert.equal(by[name].annotations.readOnlyHint, false); assert.equal(by[name].inputSchema.additionalProperties, false);
  }
  assert.equal(by.workspace_edit_document.annotations.destructiveHint, true);
  assert.equal(by.workspace_deliver_file.annotations.destructiveHint, true);
  assert.equal(by.workspace_copy_document.annotations.destructiveHint, false);
  assert.match(by.workspace_edit_document.description, /WITHOUT retyping/);
  assert.equal(TOOLS.length, 10);   // hotfix 6: workspace_draft_add, workspace_draft_create
});
test('deliver: a private folder is recognised in the shape gog prints it (no "shared" field at all; Dec 21, the case folder)', async t => {
  const x = desk(t);
  const seen = [];
  const run = async args => { const r = await x.run(args); if (args[1] === 'get' && args[2] === OWNER_FOLDER) seen.push(r.file); return r; };
  const service = makeService({ root: ROOT, stateDir: x.stateDir, run, labelCheck: async () => ({ tainted: false, allowed: true }) });
  const r = await service.call('workspace_deliver_file', { request_id: 'deliver-test-300', file_id: DRAFT, destination_folder_id: OWNER_FOLDER });
  assert.equal(r.folder_id, OWNER_FOLDER);
  assert.ok(seen.some(f => f.ownedByMe === true) && seen.every(f => !('shared' in f)), 'the fake answers as gog does: ownedByMe true, no shared');
  assert.deepEqual(x.files.get(DRAFT).parents, [OWNER_FOLDER]);
});
test('deliver: "shared" left out is never read as private unless the same answer says the owner owns it', async t => {
  const x = desk(t);
  x.files.get(OWNER_FOLDER).ownedByMe = false;   // printed by gog as no ownedByMe and no shared
  await assert.rejects(x.service.call('workspace_deliver_file', { request_id: 'deliver-test-301', file_id: DRAFT, destination_folder_id: OWNER_FOLDER }), /Drive does not show it as the owner's own/);
  assert.equal(x.writes().length, 0);
});

// 0.58.5 hotfix 6 (T-150, Dec 21): a verbatim record of iCloud correspondence. One email held 65,365 characters, and the only way
// to make a doc was 60,000 characters retyped by the model in one call. Drafts are built on the server in parts that persist;
// email text is copied in from the mail service (never retyped), then one call makes the doc, reads it back and checks it.
function unhtml(html) {
  return html.replace(/<br>/g, '\n').replace(/<\/(?:p|h1|h2|li)>/g, '\n').replace(/<[^>]+>/g, '')
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
}
function mailbox(messages, log) {
  return async (action, args) => {
    log.push([action, args]);
    if (!['icloud_read', 'imap_read'].includes(action)) throw new Error('unexpected mail action ' + action);
    const m = messages[(args.mailbox || 'icloud') + ':' + args.uid];
    if (!m) return { folder_name: 'INBOX', untrusted_email_data: [] };
    if (m.fail) throw new Error('iCloud sign-in failed');
    const total = m.body.length, end = Math.min(total, args.offset + 20000);
    return { folder_name: 'INBOX', untrusted_email_data: [{ uid: args.uid, from: m.from, to: m.to, ...(m.cc ? { cc: m.cc } : {}), subject: m.subject, date: m.date,
      body: m.body.slice(args.offset, end), body_offset: args.offset, body_chars: total, next_offset: end < total ? end : null, body_complete: end >= total,
      ...(m.attachments ? { attachments_seen: m.attachments } : {}) }] };
  };
}
function longThread(n) { let s = ''; for (let i = 0; s.length < n; i++) s += `[${i}] From: Caitlin. Sent: Thursday. The file was complete; see the attached notice.\n\n`; return s.slice(0, n); }
const MESSAGES = {
  'icloud:61955': { from: 'Caitlin <caitlin@example.com>', to: 'Owner <owner@example.com>', cc: 'Kevin <kevin@example.com>', subject: 'Fwd: Bodnar chain', date: 'Thu, 18 Dec 2026 09:14:00 -0500',
    body: longThread(65365), attachments: ['image003.png', 'Notice.pdf'] },
  'icloud:61960': { from: 'Kevin <kevin@example.com>', to: 'Owner <owner@example.com>', subject: 'Re: hearing <date> & venue', date: 'Fri, 19 Dec 2026 11:02:00 -0500',
    body: 'Owner,\r\n\r\nThe hearing is set for December 30.\r\nPlease confirm.\u200b\r\n\r\nKevin' },
  'yahoo-main:9': { from: 'Clerk <clerk@example.com>', to: 'owner@example.com', subject: 'Filing receipt', date: 'Mon, 21 Dec 2026 08:00:00 -0500', body: 'Received your filing.' },
};
function draftDesk(t, options = {}) {
  const x = desk(t, options);
  const log = [];
  let made = 0;
  const run = async (args, opts) => {
    if (args[0] === 'drive' && args[1] === 'upload') {
      x.calls.push(args); x.uploads = (x.uploads || 0) + 1; x.timeouts = [...(x.timeouts || []), opts && opts.timeout];
      const id = `MADE_DOC_${String(++made).padStart(9, '0')}`;
      let txt = unhtml(fs.readFileSync(args[2], 'utf8'));
      if (options.dropText) txt = txt.replace(options.dropText, '');
      x.files.set(id, { id, name: args[args.indexOf('--name') + 1], mimeType: DOCUMENT, parents: [args[args.indexOf('--parent') + 1]], ownedByMe: true, shared: false });
      x.texts.set(id, txt); x.lastHtml = fs.readFileSync(args[2], 'utf8');
      return { file: { id } };
    }
    return x.run(args);
  };
  const service = makeService({ root: ROOT, stateDir: x.stateDir, run, labelCheck: options.labelCheck || (async (tool, text) => { x.asked.push({ tool, text }); return { tainted: false, allowed: true }; }),
    mailCall: mailbox(options.messages || MESSAGES, log) });
  return Object.assign(x, { service, log });
}

test('a long verbatim record is built from whole emails and sections, made into one checked doc, and filed in the owner folder', async t => {
  const x = draftDesk(t);
  const first = await x.service.call('workspace_draft_add', { request_id: 'scion-add-0001', draft_id: 'scion-icloud-record', title: 'Scion iCloud correspondence (verbatim)',
    sections: [{ heading: 'About this record', paragraphs: ['Every email below is copied whole from the mailbox.'] }],
    emails: [{ account: 'icloud', folder_id: 'inbox', uidvalidity: '1', uid: '61955' }, { account: 'icloud', uidvalidity: '1', uid: '61960' }] });
  assert.equal(first.emails, 2); assert.equal(first.added.emails[0].characters, 65365); assert.equal(first.added.emails[0].n, 1);
  assert.equal(x.log.filter(l => l[1].uid === '61955').length, 4, 'four pages of 20,000 characters');
  assert.deepEqual(x.log.filter(l => l[1].uid === '61955').map(l => l[1].offset), [0, 20000, 40000, 60000]);
  assert.equal(x.uploads, undefined, 'no doc yet');
  const second = await x.service.call('workspace_draft_add', { request_id: 'scion-add-0002', draft_id: 'scion-icloud-record',
    emails: [{ account: 'imap', mailbox: 'yahoo-main', uidvalidity: '3', uid: '9' }] });
  assert.equal(second.emails, 3); assert.equal(x.log.at(-1)[0], 'imap_read'); assert.equal(x.log.at(-1)[1].mailbox, 'yahoo-main');
  // A retry adds nothing twice; the same email under a new request is skipped.
  const again = await x.service.call('workspace_draft_add', { request_id: 'scion-add-0002', draft_id: 'scion-icloud-record',
    emails: [{ account: 'imap', mailbox: 'yahoo-main', uidvalidity: '3', uid: '9' }] });
  assert.equal(again.reused, true); assert.equal(again.emails, 3);
  const dup = await x.service.call('workspace_draft_add', { request_id: 'scion-add-0003', draft_id: 'scion-icloud-record', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960' }] });
  assert.deepEqual(dup.added.already_in_draft, ['61960']); assert.equal(dup.emails, 3);
  // The label check saw every email's whole text, in pieces it takes whole.
  const seen = x.asked.filter(a => a.tool === 'workspace_draft_add').map(a => a.text).join('');
  assert.ok(seen.includes(MESSAGES['icloud:61955'].body.slice(60000)), 'the end of the long email was checked too');
  assert.ok(x.asked.every(a => a.text.length <= 60000));

  const made = await x.service.call('workspace_draft_create', { request_id: 'scion-make-0001', draft_id: 'scion-icloud-record', destination_folder_id: OWNER_FOLDER });
  assert.equal(made.content_verified, true); assert.equal(made.emails, 3); assert.equal(made.folder_id, OWNER_FOLDER); assert.equal(made.left_workspace, true);
  assert.deepEqual(x.files.get(made.id).parents, [OWNER_FOLDER]);
  assert.deepEqual(x.timeouts, [180000]);
  const doc = x.texts.get(made.id);
  assert.ok(doc.includes('Cc: Kevin <kevin@example.com>')); assert.ok(doc.includes('Attachments: image003.png, Notice.pdf'));
  assert.ok(doc.includes('Subject: Re: hearing <date> & venue'), 'mail text is escaped, not taken as markup');
  assert.ok(doc.includes('1. Thu, 18 Dec 2026 09:14:00 -0500 — Fwd: Bodnar chain')); assert.ok(doc.includes('3. Mon, 21 Dec 2026'));
  assert.ok(doc.replace(/\s+/g, '').includes(MESSAGES['icloud:61955'].body.replace(/\s+/g, '')), 'all 65,365 characters, verbatim');
  assert.ok(!x.lastHtml.includes('\u200b'), 'invisible characters dropped');
  assert.ok(doc.indexOf('About this record') < doc.indexOf('1. Thu') && doc.indexOf('1. Thu') < doc.indexOf('2. Fri') && doc.indexOf('2. Fri') < doc.indexOf('3. Mon'));
  // Corrections stay possible: the doc was delivered by the assistant, so workspace_edit_document may still change it.
  assert.ok(fs.existsSync(path.join(x.stateDir, 'delivered', `${made.id}.json`)));
  // Made once: a repeat answers from the record; the draft takes no more parts.
  assert.equal((await x.service.call('workspace_draft_create', { request_id: 'scion-make-0001', draft_id: 'scion-icloud-record', destination_folder_id: OWNER_FOLDER })).reused, true);
  assert.equal((await x.service.call('workspace_draft_create', { request_id: 'scion-make-0002', draft_id: 'scion-icloud-record' })).reused, true);
  await assert.rejects(x.service.call('workspace_draft_add', { request_id: 'scion-add-0004', draft_id: 'scion-icloud-record', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61955' }] }), /already made into a doc/);
  assert.equal(x.uploads, 1);
});

test('drafts refuse labeled text, mail failures, bad references, too much text and shared folders, and change nothing', async t => {
  const labeled = draftDesk(t, { labelCheck: async (tool, text) => /December 30/.test(text) ? { tainted: true, allowed: false, reason: 'Labeled health details.' } : { tainted: false, allowed: true } });
  await assert.rejects(labeled.service.call('workspace_draft_add', { request_id: 'lab-add-00001', draft_id: 'labeled-draft', title: 'X', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960' }] }), /Labeled health/);
  await assert.rejects(labeled.service.call('workspace_draft_create', { request_id: 'lab-make-0001', draft_id: 'labeled-draft' }), /no draft with that draft_id, or it is empty/);

  const x = draftDesk(t, { messages: { ...MESSAGES, 'icloud:5': { fail: true } } });
  await assert.rejects(x.service.call('workspace_draft_add', { request_id: 'bad-add-00001', draft_id: 'record-two', title: 'Record',
    emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960' }, { account: 'icloud', uidvalidity: '1', uid: '5' }] }), /could not be read from iCloud.*Nothing was added/);
  await assert.rejects(x.service.call('workspace_draft_add', { request_id: 'bad-add-00002', draft_id: 'record-two', emails: [{ account: 'icloud', uidvalidity: '1', uid: '77' }] }), /not in that folder/);
  for (const [ref, why] of [[{ account: 'imap', uidvalidity: '1', uid: '2' }, /mailbox is the id/], [{ account: 'icloud', uidvalidity: '1', uid: '0' }, /uid and uidvalidity/],
    [{ account: 'icloud', uidvalidity: '1', uid: '2', folder_id: 'INBOX\r\nX' }, /folder_id/], [{ account: 'outlook', uidvalidity: '1', uid: '2' }, /icloud or imap/]])
    await assert.rejects(x.service.call('workspace_draft_add', { request_id: 'bad-add-00003', draft_id: 'record-two', emails: [ref] }), why);
  await assert.rejects(x.service.call('workspace_draft_add', { request_id: 'bad-add-00004', draft_id: 'no', title: 'X' }), /draft_id must be/);
  await assert.rejects(x.service.call('workspace_draft_add', { request_id: 'bad-add-00005', draft_id: 'record-two', emails: Array(7).fill({ account: 'icloud', uidvalidity: '1', uid: '61960' }) }), /Up to 6 emails/);
  await assert.rejects(x.service.call('workspace_draft_add', { request_id: 'bad-add-00006', draft_id: 'record-two' }), /No draft with that draft_id yet/);

  // Over what a draft holds (6,000,000 characters since hotfix 8): nothing is added, and the answer says to start a second draft.
  const big = n => ({ from: 'a@example.com', to: 'b@example.com', subject: 'Big ' + n, date: 'Mon, ' + n + ' Dec 2026 10:00:00 -0500', body: longThread(399000) });
  const bigs = Object.fromEntries(Array.from({ length: 16 }, (_, i) => ['icloud:' + (i + 1), big(i + 1)]));
  const y = draftDesk(t, { messages: bigs });
  for (let k = 0; k < 15; k += 5)
    await y.service.call('workspace_draft_add', { request_id: 'big-add-0000' + k, draft_id: 'big-record', title: 'Big', emails: Array.from({ length: 5 }, (_, i) => ({ account: 'icloud', uidvalidity: '1', uid: String(k + i + 1) })) });
  await assert.rejects(y.service.call('workspace_draft_add', { request_id: 'big-add-00099', draft_id: 'big-record', emails: [{ account: 'icloud', uidvalidity: '1', uid: '16' }] }), /over the 6,000,000.*Nothing was added.*second draft/);
  assert.equal((await y.service.call('workspace_draft_add', { request_id: 'big-add-00100', draft_id: 'big-record' })).emails, 15);

  // A shared or someone else's folder is refused before anything is uploaded.
  const z = draftDesk(t);
  await z.service.call('workspace_draft_add', { request_id: 'fold-add-0001', draft_id: 'folder-record', title: 'Record', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960' }] });
  for (const folder of [SHARED_FOLDER, OTHERS_FOLDER, ROOT, CHILD])
    await assert.rejects(z.service.call('workspace_draft_create', { request_id: 'fold-make-' + folder.slice(0, 6), draft_id: 'folder-record', destination_folder_id: folder }));
  assert.equal(z.uploads, undefined);
});

test('a part that cannot be found in the doc as Google saved it is reported, not hidden', async t => {
  const x = draftDesk(t, { dropText: 'The hearing is set for December 30.' });
  await x.service.call('workspace_draft_add', { request_id: 'miss-add-0001', draft_id: 'missing-record', title: 'Record', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960' }, { account: 'imap', mailbox: 'yahoo-main', uidvalidity: '3', uid: '9' }] });
  const made = await x.service.call('workspace_draft_create', { request_id: 'miss-make-001', draft_id: 'missing-record' });
  assert.equal(made.content_verified, false); assert.deepEqual(made.docs[0].not_found_in_doc, ['email 1 (Fri, 19 Dec 2026 11:02:00 -0500, UID 61960)']);
  assert.match(made.note, /check them before relying on them/); assert.equal(made.folder_id, ROOT);
  assert.ok(TOOLS.find(t => t.name === 'workspace_draft_create').annotations.destructiveHint);
});

// 0.58.5 hotfix 7 (T-151, Dec 21): the owner decided their own records, health details included, may be kept in their own Drive.
// The connector now asks the label check for audience 'own_drive' (labels.py allows it unless the owner turned it off with
// /drivehealth off); a refusal from the check still stops every write (the tests above).
test('the label check is asked for the owner\'s own Drive', async t => {
  const net = require('node:net');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'labels-sock-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const sock = path.join(dir, 'tools.sock'), seen = [];
  const server = net.createServer(c => c.on('data', d => { seen.push(JSON.parse(String(d).split('\n')[0])); c.end(JSON.stringify({ ok: true, result: { tainted: true, allowed: true } }) + '\n'); }));
  await new Promise(r => server.listen(sock, r)); t.after(() => server.close());
  const old = process.env.PROCURATOR_TOOLS_SOCK; process.env.PROCURATOR_TOOLS_SOCK = sock;
  delete require.cache[require.resolve('./core.cjs')];
  const fresh = require('./core.cjs');
  process.env.PROCURATOR_TOOLS_SOCK = old === undefined ? '' : old; if (old === undefined) delete process.env.PROCURATOR_TOOLS_SOCK;
  const r = await fresh.socketLabelCheck('workspace_draft_add', 'FMLA leave approved through Jan 5');
  assert.deepEqual(r, { tainted: true, allowed: true });
  assert.equal(seen[0].action, 'health_taint_check'); assert.equal(seen[0].args.audience, 'own_drive'); assert.equal(seen[0].args.tool, 'workspace_draft_add');
});


// 0.58.5 hotfix 8 (T-152, Dec 21): 119 emails filled the 900,000-character draft, the emails landed in the order the agent added
// them (two "chronology corrections"), and attachment text could not go in. Drafts now hold 6,000,000 characters and become as
// many checked docs as needed; emails are put in date order; include_attachments copies each attachment's text.
test('emails are put in date order, whatever order they were added in; order added keeps the calls', async t => {
  const x = draftDesk(t);
  await x.service.call('workspace_draft_add', { request_id: 'ord-add-00001', draft_id: 'order-record', title: 'Record', emails: [{ account: 'imap', mailbox: 'yahoo-main', uidvalidity: '3', uid: '9' }] });
  await x.service.call('workspace_draft_add', { request_id: 'ord-add-00002', draft_id: 'order-record', sections: [{ heading: 'Note', paragraphs: ['Added last, shown first.'] }],
    emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960' }, { account: 'icloud', uidvalidity: '1', uid: '61955' }] });
  const made = await x.service.call('workspace_draft_create', { request_id: 'ord-make-0001', draft_id: 'order-record' });
  const doc = x.texts.get(made.id);
  assert.equal(made.order, 'date'); assert.equal(made.docs.length, 1);
  assert.ok(doc.indexOf('Note') < doc.indexOf('1. Thu, 18 Dec') && doc.indexOf('1. Thu, 18 Dec') < doc.indexOf('2. Fri, 19 Dec') && doc.indexOf('2. Fri, 19 Dec') < doc.indexOf('3. Mon, 21 Dec'));
  const y = draftDesk(t);
  await y.service.call('workspace_draft_add', { request_id: 'ord-add-00003', draft_id: 'added-record', title: 'Record', emails: [{ account: 'imap', mailbox: 'yahoo-main', uidvalidity: '3', uid: '9' }, { account: 'icloud', uidvalidity: '1', uid: '61960' }] });
  const kept = await y.service.call('workspace_draft_create', { request_id: 'ord-make-0002', draft_id: 'added-record', order: 'added' });
  assert.ok(y.texts.get(kept.id).indexOf('1. Mon, 21 Dec') < y.texts.get(kept.id).indexOf('2. Fri, 19 Dec'));
  await assert.rejects(y.service.call('workspace_draft_create', { request_id: 'ord-make-0003', draft_id: 'added-record', order: 'random' }), /order is date or added/);
});

test('a draft bigger than one doc becomes several checked parts, filed together, and a stop part-way resumes without repeats', async t => {
  const big = (n, day) => ({ from: 'Caitlin <caitlin@example.com>', to: 'owner@example.com', subject: 'Thread ' + n, date: `Mon, ${day} Dec 2026 10:00:00 -0500`, body: longThread(380000) });
  let failSecond = true;
  const x = draftDesk(t, { messages: { 'icloud:1': big(1, 3), 'icloud:2': big(2, 1), 'icloud:3': big(3, 2) } });
  const inner = x.service;
  // The second upload fails once, as a Google timeout would.
  const realRun = x.run;
  x.run = async args => realRun(args);
  await inner.call('workspace_draft_add', { request_id: 'split-add-001', draft_id: 'split-record', title: 'Scion iCloud record', emails: [{ account: 'icloud', uidvalidity: '1', uid: '1' }, { account: 'icloud', uidvalidity: '1', uid: '2' }, { account: 'icloud', uidvalidity: '1', uid: '3' }] });
  const flaky = makeService({ root: ROOT, stateDir: x.stateDir, labelCheck: async () => ({ tainted: false, allowed: true }), mailCall: async () => { throw new Error('no mail needed'); },
    run: async (args, opts) => {
      if (args[0] === 'drive' && args[1] === 'upload') {
        x.uploads = (x.uploads || 0) + 1;
        if (x.uploads === 2 && failSecond) { failSecond = false; throw new Error('Google request failed or timed out.'); }
        const id = `SPLIT_DOC_${String(x.uploads).padStart(9, '0')}`;
        x.files.set(id, { id, name: args[args.indexOf('--name') + 1], mimeType: DOCUMENT, parents: [args[args.indexOf('--parent') + 1]], ownedByMe: true, shared: false });
        x.texts.set(id, unhtml(fs.readFileSync(args[2], 'utf8')));
        return { file: { id } };
      }
      return x.run(args);
    } });
  await assert.rejects(flaky.call('workspace_draft_create', { request_id: 'split-make-001', draft_id: 'split-record', destination_folder_id: OWNER_FOLDER }), /1 of 2 docs were made.*Call workspace_draft_create again/);
  const made = await flaky.call('workspace_draft_create', { request_id: 'split-make-002', draft_id: 'split-record', destination_folder_id: OWNER_FOLDER });
  assert.equal(made.docs.length, 2); assert.equal(x.uploads, 3, 'part 1 is not made twice');
  assert.deepEqual(made.docs.map(d => d.title), ['Scion iCloud record — Part 1 of 2', 'Scion iCloud record — Part 2 of 2']);   // two 380,000-character emails share a part
  assert.ok(made.docs.every(d => d.content_verified)); assert.equal(made.content_verified, true); assert.match(made.split, /2 Google Docs/);
  assert.ok(made.docs.every(d => x.files.get(d.id).parents[0] === OWNER_FOLDER));
  assert.match(x.texts.get(made.docs[0].id), /Part 1 of 2\. Emails 1 to 2 \(Mon, 1 Dec 2026/); assert.match(x.texts.get(made.docs[0].id), /1\. Mon, 1 Dec 2026 10:00:00 -0500 — Thread 2/, 'the earliest email first');
  assert.match(x.texts.get(made.docs[1].id), /Part 2 of 2\. Emails 3 to 3/); assert.match(x.texts.get(made.docs[1].id), /3\. Mon, 3 Dec 2026 10:00:00 -0500 — Thread 1/);
  assert.equal((await flaky.call('workspace_draft_create', { request_id: 'split-make-003', draft_id: 'split-record' })).reused, true);
});

test('include_attachments copies each attachment\'s text through the document reader; pictures are named; a scan in OCR adds nothing yet', async t => {
  const pdf = Buffer.from('%PDF-1.7 notice'), sha = require('node:crypto').createHash('sha256').update(pdf).digest('hex');
  const inbox = fs.mkdtempSync(path.join(os.tmpdir(), 'doc-inbox-')); t.after(() => fs.rmSync(inbox, { recursive: true, force: true }));
  const notice = 'NOTICE OF HEARING\n\n' + 'The hearing is set for December 30 at 9:00 AM in Room 4. '.repeat(500);
  const toolLog = [];
  let ocrRounds = 0;
  const tools = async (action, args) => {
    toolLog.push([action, args]);
    if (action === 'doc_page' && !args.offset) {
      if (args.key.endsWith(':3') && ocrRounds++ < 1) return { cached: true, status: 'ocr_in_progress' };
      if (args.key.endsWith(':3')) return { cached: true, status: 'file_read', content: 'Scanned page text.', offset: 0, next_offset: null, sha256: 's3' };
      if (args.key.endsWith(':4')) return { cached: true, status: 'ocr_in_progress' };
      return { cached: false };
    }
    if (action === 'doc_ingest') {
      assert.deepEqual(fs.readFileSync(path.join(inbox, args.file)), pdf, 'the reader gets the mailbox bytes');
      return { cached: true, status: 'file_read', content: notice.slice(0, 20000), offset: 0, next_offset: 20000, sha256: 'n1', pages_total: 9 };
    }
    if (action === 'doc_page') return { cached: true, status: 'file_read', content: notice.slice(args.offset, args.offset + 20000), offset: args.offset, next_offset: args.offset + 20000 < notice.length ? args.offset + 20000 : null, sha256: 'n1' };
    throw new Error('unexpected ' + action);
  };
  const x = draftDesk(t);
  const mail = async (action, args) => {
    if (action === 'icloud_attachments') return { attachments: [{ index: 1, filename: 'Notice.pdf', content_type: 'application/pdf', size: pdf.length }, { index: 2, filename: 'image003.png', content_type: 'image/png', size: 3397 }, { index: 3, filename: 'Scan.pdf', content_type: 'application/pdf', size: 900 }] };
    if (action === 'icloud_attachment') return { filename: 'Notice.pdf', sha256: sha, data_b64: pdf.toString('base64') };
    return mailbox(MESSAGES, [])(action, args);
  };
  const service = makeService({ root: ROOT, stateDir: x.stateDir, run: x.service ? undefined : undefined, labelCheck: async () => ({ tainted: false, allowed: true }), mailCall: mail, toolsCall: tools, docInbox: inbox, sleep: async () => {} });
  const svc = makeService({ root: ROOT, stateDir: x.stateDir, run: async (args, opts) => {
      if (args[0] === 'drive' && args[1] === 'upload') { const id = 'ATT_DOC_0000000001'; x.files.set(id, { id, name: 'r', mimeType: DOCUMENT, parents: [ROOT], ownedByMe: true, shared: false }); x.texts.set(id, unhtml(fs.readFileSync(args[2], 'utf8'))); return { file: { id } }; }
      return x.run(args); }, labelCheck: async () => ({ tainted: false, allowed: true }), mailCall: mail, toolsCall: tools, docInbox: inbox, sleep: async () => {} });
  void service;
  const added = await svc.call('workspace_draft_add', { request_id: 'att-add-00001', draft_id: 'attach-record', title: 'Record', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960', include_attachments: true }] });
  assert.ok(added.characters > notice.length);
  assert.equal(toolLog.filter(l => l[0] === 'doc_ingest').length, 1); assert.equal(toolLog.filter(l => l[0] === 'doc_ingest')[0][1].key, 'icloud:inbox:1:61960:1');
  const made = await svc.call('workspace_draft_create', { request_id: 'att-make-0001', draft_id: 'attach-record' });
  const doc = x.texts.get(made.id);
  assert.equal(made.content_verified, true);
  assert.ok(doc.includes('Attachment 1: Notice.pdf')); assert.ok(doc.replace(/\s+/g, '').includes(notice.replace(/\s+/g, '')), 'the whole attachment text');
  assert.ok(doc.includes('Attachment 2: image003.png') && doc.includes('(A picture; its text is not part of this record.)'));
  assert.ok(doc.includes('Attachment 3: Scan.pdf') && doc.includes('Scanned page text.'), 'a scan read after OCR finished');
  // A scan whose OCR does not finish in time adds nothing, and says to call again.
  const mail4 = async (action, args) => action === 'icloud_attachments' ? { attachments: [{ index: 4, filename: 'Long scan.pdf', content_type: 'application/pdf', size: 900 }] } : mail(action, args);
  const svc4 = makeService({ root: ROOT, stateDir: x.stateDir, run: x.run, labelCheck: async () => ({ tainted: false, allowed: true }), mailCall: mail4, toolsCall: tools, docInbox: inbox, sleep: async () => {} });
  await assert.rejects(svc4.call('workspace_draft_add', { request_id: 'att-add-00002', draft_id: 'attach-two', title: 'R', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960', include_attachments: true }] }), /still being read by text recognition.*Nothing was added.*same request_id/);
  await assert.rejects(svc4.call('workspace_draft_add', { request_id: 'att-add-00003', draft_id: 'attach-two' }), /No draft with that draft_id yet/);
  await assert.rejects(svc4.call('workspace_draft_add', { request_id: 'att-add-00004', draft_id: 'attach-two', title: 'R', emails: [{ account: 'icloud', uidvalidity: '1', uid: '61960', include_attachments: 'yes' }] }), /include_attachments is true or false/);
});

test('the draft tools tell the agent that health details may go into the owner\'s own Drive', () => {
  const add = TOOLS.find(t => t.name === 'workspace_draft_add');
  assert.match(add.description, /health details included.*\/drivehealth.*add those emails again/);
  assert.ok(add.inputSchema.properties.emails.items.properties.include_attachments);
  assert.deepEqual(TOOLS.find(t => t.name === 'workspace_draft_create').inputSchema.properties.order.enum, ['date', 'added']);
});
