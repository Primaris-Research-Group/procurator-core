// 0.59.13: any file into the owner's chat (chatfile.mjs). The broker's side: integrations/web/test_chat_file_05913.py.
import {test} from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
import {ChatFile, registerChatFile, leftover, wantsHere, TOOL, NOTE, DESCRIPTION, LIMIT} from './chatfile.mjs';
import {stageAny, stageFile, registerWebExtras} from './webextras.mjs';
import {brokerRunner} from './docread.mjs'; import {DIRECT_TOOLS} from './connector-gate.mjs'; import {CARD} from './capabilities.mjs';
const read = f => fs.readFileSync(new URL(f, import.meta.url), 'utf8');
const ID = '1AbCdEfGhIjKlMnOpQrStUvWxYz012345', G = 'application/vnd.google-apps.', LIB = 'lib_0123456789ab', REF = 'm_74f7294924491c137c51d9ab';
const json = r => JSON.parse(r.content[0].text);

function rig({files = {}, find = () => ({pick: null, total: 0, words: ['x'], files: []}), search = []} = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-')), inbox = path.join(dir, 'inbox'), media = path.join(dir, 'media') + '/', ws = path.join(dir, 'workspace') + '/';
  for (const d of [inbox, media, ws, ws + 'memory']) fs.mkdirSync(d, {recursive: true});
  const calls = [], runs = [], notes = [], hooks = {}, tools = {};
  const call = async (action, a, privileged) => {
    assert.equal(action, 'chat_file'); assert.ok(!privileged, 'never the owner socket');
    if (a.find !== undefined) { calls.push(a); return find(a); }
    calls.push({...a, ...(a.file ? {data: fs.readFileSync(path.join(inbox, a.file))} : {})});
    return {sent: true, name: a.name};
  };
  const run = async (args, o) => { runs.push([args, o]); if (args[1] === 'get') { const f = files[args[2]]; if (!f) throw new Error('Google says this file or message was not found'); return JSON.stringify({file: f}); }
    if (args[1] === 'search') return JSON.stringify({files: search}); if (files[args[2]].fail) throw new Error(files[args[2]].fail); return Buffer.from('bytes of ' + args[2] + (args.includes('--format') ? ' as ' + args[args.indexOf('--format') + 1] : '')); };
  const sender = new ChatFile(call, {run, inbox, roots: [media, ws]});
  registerChatFile({registerTool: (f, o) => { tools[o.name] = f; }, on: (n, f) => { (hooks[n] ||= []).push(f); }}, call, {sender, notify: async (m, k) => { notes.push(m); }});
  const use = (args, sessionKey = 'agent:main:main') => tools[TOOL]({agentId: 'main', sessionKey}).execute('1', args);
  return {dir, inbox, media, ws, calls, runs, notes, hooks, use, sender};
}

test('a library id and a media ref go straight to the broker, and only the owner\'s chat is "direct"', async () => {
  const r = rig();
  assert.equal(json(await r.use({file: LIB})).sent, true); await r.use({file: '`' + REF + '`'}); await r.use({file: 'MEDIA:' + REF});
  await r.use({file: LIB}, 'agent:main:deepwork-7-l1'); await r.use({file: LIB}, 'agent:main:mission-taxes');
  assert.deepEqual(r.calls, [{scope: 'chat', owner_chat: true, direct: true, item: LIB}, {scope: 'chat', owner_chat: true, direct: true, media: REF}, {scope: 'chat', owner_chat: true, direct: true, media: REF}, {scope: 'chat', owner_chat: false, item: LIB}, {scope: 'packets', packet: 'taxes', owner_chat: false, item: LIB}]);
});

test('Google Drive: any type as it is, Google\'s own formats as a file, by id or link', async () => {
  const mime = 'application/acad', files = {[ID]: {name: 'pump housing.dwg', mimeType: mime, size: '31000000', modifiedTime: '2026-12-20T10:00:00Z'}};
  const kinds = {Doc: 'document', Sheet: 'spreadsheet', Slides: 'presentation', Draw: 'drawing', Form: 'form'};
  for (const [k, v] of Object.entries(kinds)) files[ID + k] = {name: k, mimeType: G + v, modifiedTime: '2026-12-01T00:00:00Z'};
  files[ID + 'Dir'] = {name: 'Plans', mimeType: G + 'folder'}; files[ID + 'Bin'] = {name: 'old.pdf', mimeType: 'application/pdf', trashed: true};
  files[ID + 'Big'] = {name: 'film.mov', mimeType: 'video/quicktime', size: String(LIMIT + 1)}; files[ID + 'Bad'] = {name: 'x.pdf', mimeType: 'application/pdf', size: '5', fail: 'Google fetch failed: 403'};
  const r = rig({files});
  assert.equal(json(await r.use({file: `https://drive.google.com/file/d/${ID}/view?usp=sharing`})).sent, true);
  const {file, data, ...rest} = r.calls[0];
  assert.deepEqual([rest, String(data)], [{scope: 'chat', owner_chat: true, direct: true, name: 'pump housing.dwg', mime, source: 'drive', drive_id: ID, date: '2026-12-20'}, 'bytes of ' + ID]);
  assert.match(file, /^[a-f0-9]{32}\.bin$/); assert.deepEqual(fs.readdirSync(r.inbox), [], 'no copy is left behind');
  assert.equal(r.runs.at(-1)[1].large, true, '31 MB is more than the reader takes, and Telegram takes it');
  for (const [k, as, want] of [['Doc', undefined, 'Doc.pdf'], ['Doc', 'docx', 'Doc.docx'], ['Sheet', undefined, 'Sheet.xlsx'], ['Sheet', 'csv', 'Sheet.csv'], ['Slides', undefined, 'Slides.pdf'], ['Slides', 'pptx', 'Slides.pptx'], ['Draw', undefined, 'Draw.pdf']]) {
    assert.equal(json(await r.use({file: `https://docs.google.com/document/d/${ID + k}/edit`, as})).name, want);
    assert.equal(String(r.calls.at(-1).data), `bytes of ${ID + k} as ${want.split('.')[1]}`); assert.equal(r.calls.at(-1).mime, undefined);
  }
  const n = r.calls.length;
  for (const [k, as, why] of [['Form', undefined, /no file to send.*open\?id=/], ['Dir', undefined, /folder, not a file/], ['Bin', undefined, /in the Google Drive trash/], ['Doc', 'xlsx', /can be sent as pdf, docx, txt/], ['Bad', undefined, /could not be fetched.*403.*open\?id=/], ['Nope', undefined, /not found/]]) {
    const e = await r.use({file: `https://drive.google.com/open?id=${ID + k}`, as}); assert.equal(e.isError, true, k); assert.match(e.content[0].text, why);
  }
  assert.match((await r.use({file: `https://drive.google.com/open?id=${ID}`, as: 'pdf'})).content[0].text, /sent as it is/);
  const big = json(await r.use({file: `https://drive.google.com/open?id=${ID + 'Big'}`})); assert.equal(big.sent, false); assert.match(big.link, /open\?id=/); assert.match(big.note, /50 MB/);
  assert.equal(r.calls.length, n, 'none of these sent anything');
});

test('by name: the library and the chat first, then Drive; one meaning is sent, several are listed', async () => {
  const files = {[ID]: {name: 'budget 2027.xlsx', mimeType: 'application/x', size: '9', modifiedTime: '2026-12-02T00:00:00Z'}};
  let r = rig({find: a => ({pick: LIB, total: 1, words: ['resume'], files: []})});
  assert.equal(json(await r.use({file: 'my latest resume pdf'})).sent, true); assert.equal(r.calls.at(-1).item, LIB); assert.equal(r.runs.length, 0, 'Drive is not asked');
  r = rig({files, search: [{id: ID, name: 'budget 2027.xlsx', size: '9', modifiedTime: '2026-12-02T00:00:00Z'}], find: a => a.library === false ? {pick: a.also[0].file, total: 1, words: [], files: []} : {pick: null, total: 0, words: ["Pat's", 'budget'], files: []}});
  assert.equal(json(await r.use({file: 'budget'})).sent, true); assert.equal(r.calls.at(-1).name, 'budget 2027.xlsx');
  assert.equal(r.runs[0][0][2], "name contains 'Pats' and name contains 'budget' and trashed = false and mimeType != 'application/vnd.google-apps.folder'"); assert.equal(r.runs[0][0][3], '--raw-query');
  r = rig({find: () => ({pick: null, total: 2, words: ['resume'], files: [{file: LIB, name: 'a.pdf'}, {file: 'lib_ffffffffffff', name: 'b.pdf'}]})});
  const many = json(await r.use({file: 'resume'})); assert.equal(many.sent, false); assert.equal(many.files.length, 2); assert.match(many.note, /Call again/);
  r = rig(); const none = json(await r.use({file: 'x'})); assert.equal(none.sent, false); assert.match(none.note, /No file in the library, this chat or Google Drive/);
  r.sender.run = async () => { throw new Error('Google is not connected'); }; assert.match(json(await r.use({file: 'x'})).note, /could not be searched: Google is not connected/);
  assert.equal((await r.use({file: 'https://example.com/a.pdf'})).isError, true); assert.equal((await r.use({})).isError, true);
});

test('a file of this chat by its path; nothing of the assistant\'s own setup, and nothing outside its folders', async () => {
  const r = rig(), z = Buffer.from('PK\x03\x04 a build archive');
  fs.writeFileSync(r.media + 'pump_controller---3f2a11111111.zip', z); fs.writeFileSync(r.ws + 'report.docx', 'made here'); fs.writeFileSync(r.ws + 'MEMORY.md', 'm'); fs.writeFileSync(r.ws + 'memory/x.md', 'm'); fs.writeFileSync(r.dir + '/secret.env', 's');
  assert.equal(json(await r.use({file: r.media + 'pump_controller---3f2a11111111.zip'})).sent, true);
  assert.deepEqual([r.calls[0].name, r.calls[0].source, Buffer.compare(r.calls[0].data, z)], ['pump controller.zip', 'chat', 0]);
  assert.ok(fs.existsSync(r.media + 'pump_controller---3f2a11111111.zip'), 'the file he sent in stays where a build and the reader find it');
  await r.use({file: r.ws + 'report.docx'}); assert.equal(r.calls[1].source, 'workspace');
  for (const bad of [r.ws + 'MEMORY.md', r.ws + 'memory/x.md', r.dir + '/secret.env', r.media + '../secret.env', '/etc/passwd']) assert.equal((await r.use({file: bad})).isError, true, bad);
  assert.equal(r.calls.length, 2);
  assert.deepEqual(r.sender.locals().map(f => f.name).sort(), ['pump controller.zip', 'report.docx']);
});

test('Dec 27, 10:31: the reply that said "attached below" over a MEDIA line now has the file under it', async () => {
  const r = rig(), out = (content, over = {}) => r.hooks.message_sent.forEach(f => f({content, success: true, to: '100000001', ...over}, {channelId: 'telegram', conversationId: '100000001', sessionKey: 'agent:main:main'}));
  const settle = () => new Promise(k => setTimeout(k, 20));
  const said = `Your latest resume PDF is attached below: Pat Doe resume.pdf (305 KB).\n\nMEDIA:${REF}\n\nIf you want the other version, tell me.`;
  out(said); out(said); await settle();
  assert.deepEqual(r.calls, [{scope: 'chat', owner_chat: true, direct: true, media: REF}]); assert.deepEqual(r.notes, []);
  out('MEDIA:resume of someone.pdf'); await settle();
  assert.equal(r.notes.length, 1); assert.match(r.notes[0], /^The file in my last message was not attached: /);
  const n = r.calls.length;
  out('The gateway has a `MEDIA:` line; do not write MEDIA: lines.'); out(said.replace(REF, 'm_' + '0'.repeat(24)), {success: false}); await settle(); assert.equal(r.calls.length, n);
  assert.deepEqual(leftover('a\n- `MEDIA:lib_0123456789ab`\nMEDIA: x.zip'), [LIB, 'x.zip']);
});

test('the owner asks for a file here: one line says how; other messages get none', () => {
  const r = rig(), ask = (prompt, sessionKey = 'agent:main:main') => r.hooks.before_prompt_build[0]({prompt}, {agentId: 'main', sessionKey})?.appendContext;
  for (const t of ['please put my latest resume pdf in this chat so i can download it', 'can you just put it on this chat?', 'just send me the pdf', 'send on this chat directly not as an email just send the file', 'send me the Excel from my Drive', 'give me the DWG', 'send me that lab scan', 'mándame el currículum', 'ponlo en este chat', 'I need the zip I sent yesterday'])
    assert.equal(ask(t), NOTE, t);
  for (const t of ['what is on my calendar', 'read my email from Pat', 'book the hotel for Friday', 'call the pharmacy']) assert.equal(ask(t), undefined, t);
  assert.equal(ask('send me the pdf', 'agent:main:deepwork-7-l1'), undefined);
  assert.ok(NOTE.length < 400);
});

// Owner, Dec 27, 11:01: "PROCURATOR should still be able to upload documents to web pages such as resumes for job applications".
test('a résumé for a job application still goes to the website: no note about the chat, and the tool says which is which', () => {
  for (const t of ['upload my resume to the job application', 'attach my resume on their website', 'apply to this job and upload my latest resume', 'fill out the application and attach the pdf', 'upload the pdf to https://jobs.example.com/apply',
    'upload my photo to my LinkedIn profile', 'put my CV in the form', 'sube mi currículum al formulario', 'send my resume to the company through their portal']) assert.equal(wantsHere(t), false, t);
  for (const t of ['send me the job application pdf', 'put my resume in this chat, I will upload it to the site myself', 'mándame el formulario', 'send me the form from my Drive']) assert.equal(wantsHere(t), true, t);
  assert.match(NOTE, /not uploaded to a website or an application: that is web_upload_stage/); assert.match(DESCRIPTION, /Not for a website's upload field \(web_upload_stage\)/);
  assert.match(CARD, /uploads: web_upload_stage/); assert.ok(DIRECT_TOOLS.has('web_task_step') && DIRECT_TOOLS.has('web_browser_prepare'));
});

test('the website upload takes a chat file as before, and now a library or Drive file; nothing goes into the chat', async () => {
  const doc = {name: 'Resume', mimeType: G + 'document', modifiedTime: '2026-12-01T00:00:00Z'}, r = rig({files: {[ID]: {name: 'cover letter.docx', mimeType: 'x', size: '9'}, [ID + 'Doc']: doc, [ID + 'Big']: {name: 'b.pdf', mimeType: 'application/pdf', size: String(21 * 1024 * 1024)}}});
  const asked = [], call = async (action, a, privileged) => {
    asked.push([action, privileged]);
    if (action === 'upload_stage') return {file: a.name, inbox: a.inbox_name};
    assert.equal(action, 'library_reference'); if (a.items[0] !== LIB) throw new Error('"x" is labelled as health information; it stays on this server and cannot go to a build.');
    const f = 'c'.repeat(32) + '.bin'; fs.writeFileSync(path.join(r.inbox, f), '%PDF resume'); return {items: [{name: 'Pat Doe resume.pdf', file: f}]};
  };
  const sender = new ChatFile(call, {run: r.sender.run, inbox: r.inbox, roots: [r.media, r.ws]}), bytes = st => fs.readFileSync(path.join(r.inbox, st.inbox_name), 'utf8');
  fs.writeFileSync(r.media + 'resume.pdf', '%PDF from the chat');
  const stage = f => stageFile(f, {roots: [r.media, r.ws], inbox: r.inbox});
  let st = await stageAny(r.media + 'resume.pdf', {sender, inbox: r.inbox, stage}); assert.equal(st.original, 'resume.pdf'); assert.equal(bytes(st), '%PDF from the chat'); assert.deepEqual(asked, [], 'a path goes the old way');
  st = await stageAny(LIB, {sender, inbox: r.inbox, stage}); assert.match(st.inbox_name, /^upload-[a-f0-9]{32}\.bin$/); assert.equal(st.original, 'Pat Doe resume.pdf'); assert.equal(bytes(st), '%PDF resume'); assert.ok(!fs.existsSync(path.join(r.inbox, 'c'.repeat(32) + '.bin')));
  st = await stageAny(ID, {sender, inbox: r.inbox, stage}); assert.equal(st.original, 'cover letter.docx');
  st = await stageAny(`https://docs.google.com/document/d/${ID}Doc/edit`, {sender, inbox: r.inbox, stage}); assert.equal(st.original, 'Resume.pdf'); assert.match(bytes(st), / as pdf$/);
  await assert.rejects(stageAny(ID + 'Big', {sender, inbox: r.inbox, stage}), /up to 20 MB/);
  await assert.rejects(stageAny('lib_ffffffffffff', {sender, inbox: r.inbox, stage}), /health information.*cannot be uploaded to a website/);
  await assert.rejects(stageAny('resume.pdf', {sender, inbox: r.inbox, stage}), /full path/); await assert.rejects(stageAny('/etc/passwd', {sender, inbox: r.inbox, stage}), /Only files the owner sent/);
  assert.ok(!asked.some(([a]) => a === 'chat_file'));
  const tools = {}; registerWebExtras({registerTool: t => { tools[t.name || 'x'] = t; }, registerCommand() { }, on() { }}, call, () => { }, {});
  assert.match(tools.web_upload_stage.description, /full path of a file the owner sent in Telegram .*library id.*Google Drive/); assert.deepEqual(tools.web_upload_stage.parameters.required, ['session_id', 'path']);
});

test('the assistant sees the tool without looking for it, and the words that sent it to email are gone', () => {
  assert.ok(DIRECT_TOOLS.has(TOOL)); assert.match(CARD, /a file for them HERE: chat_send_file \(any type, Drive too\), not by email/);
  assert.ok(DESCRIPTION.length < 700); assert.match(read('./library.mjs'), /a file for the owner here in the chat goes with chat_send_file/);
  assert.equal(JSON.parse(read('./connector-policy.json')).tools[TOOL].risk, 'own_write'); assert.ok(JSON.parse(read('./openclaw.plugin.json')).contracts.tools.includes(TOOL));
  assert.ok(JSON.parse(read('./package.json')).files.includes('chatfile.mjs')); assert.match(read('./index.mjs'), /registerChatFile\(api,broker/);
  assert.doesNotMatch(read('./chatfile.mjs'), /on\?\.\('(?:message_sending|reply_payload_sending)'/, 'these switch off the live preview (sent.mjs)');
});

test('reading keeps its 20 MB; only a file for the chat may be larger', async () => {
  const asked = [], dir = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-')), run = brokerRunner(async args => { asked.push(args); const f = 'a'.repeat(32) + '.bin'; fs.writeFileSync(path.join(dir, f), 'x'); return {file: f}; }, dir);
  await run(['drive', 'download', ID, '--out', '-'], {buffer: true}); await run(['drive', 'download', ID, '--out', '-'], {buffer: true, large: true});
  assert.deepEqual(asked.map(a => a.includes('--large')), [false, true]);
});
