import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DocReader,fileMeta,registerDocRead,DOC_TOOLS,displayName,listFiles,resolveFile,FILE_HINT,FILE_GUIDANCE} from './docread.mjs';

function fixture(meta,{cached=false,files={}}={}){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'inbox-'));const runs=[],calls=[],written=[];
 const run=async(args,o)=>{runs.push(args);if(args[0]==='drive'&&args[1]==='get')return JSON.stringify(meta);
  if(args[0]==='docs')return files.docs??'Full doc text';
  if(args[0]==='drive'&&args[1]==='download')return Buffer.from(files.download??'%PDF-1.4');
  if(args[0]==='gmail'){fs.writeFileSync(args[args.indexOf('--out')+1]+'.pdf','%PDF');return '';}
  throw new Error('unexpected');};
 const call=async(a,args)=>{calls.push([a,args]);if(a==='doc_page')return cached?{cached:true,status:'file_read',content:'page '+(args.offset||0)}:{cached:false};return {cached:true,status:'file_read',content:'first page'};};
 const r=new DocReader(call,run,{inbox:dir,write:(p,d)=>{written.push([path.basename(p),String(d)]);fs.writeFileSync(p,d);}});
 return {r,runs,calls,written,dir};
}

test('a Google Doc is read whole (no 64 KB cap) and handed to the broker as text',async()=>{
 const f=fixture({id:'1AbCdEfGhIjKl',name:'Master timeline',mimeType:'application/vnd.google-apps.document',modifiedTime:'2026-11-06T12:00:00.000Z'},{files:{docs:'x'.repeat(200000)}});
 const out=await f.r.drive({file_id:'1AbCdEfGhIjKl'});
 assert.equal(out.status,'file_read');assert.equal(out.file_id,'1AbCdEfGhIjKl');
 assert.deepEqual(f.runs[1],['docs','cat','1AbCdEfGhIjKl','--all-tabs','--max-bytes','0']);
 const ingest=f.calls.find(c=>c[0]==='doc_ingest')[1];
 assert.equal(ingest.kind,'text');assert.equal(ingest.key,'drive:1AbCdEfGhIjKl@2026-11-06T12:00:00.000Z');assert.match(ingest.file,/^[a-f0-9]{32}\.bin$/);
 assert.equal(f.written[0][1].length,200000);
});

test('cached pages are served without fetching again; PDFs and Sheets download bytes; trash and folders are refused',async()=>{
 const c=fixture({name:'x.pdf',mimeType:'application/pdf',modifiedTime:'v1',size:1000},{cached:true});
 const p=await c.r.drive({file_id:'1PdfScanOnlyX',offset:20000,expected_sha256:'a'.repeat(64)});
 assert.equal(p.content,'page 20000');assert.equal(c.runs.length,1,'only metadata was fetched');
 const pdf=fixture({name:'NJ.pdf',mimeType:'application/pdf',modifiedTime:'v1',size:1000});
 await pdf.r.drive({file_id:'1PdfScanOnlyX'});assert.deepEqual(pdf.runs[1],['drive','download','1PdfScanOnlyX','--out','-']);assert.equal(pdf.calls.at(-1)[1].kind,'auto');
 const sh=fixture({name:'Ledger',mimeType:'application/vnd.google-apps.spreadsheet',modifiedTime:'v2'},{files:{download:'a,b\n1,2'}});
 const r=await sh.r.drive({file_id:'1SheetLedgerX'});assert.deepEqual(sh.runs[1],['drive','download','1SheetLedgerX','--format','csv','--out','-']);assert.match(r.note,/first sheet/);
 await assert.rejects(fixture({mimeType:'application/pdf',trashed:true}).r.drive({file_id:'1PdfScanOnlyX'}),/trash/);
 await assert.rejects(fixture({mimeType:'application/vnd.google-apps.folder',name:'Legal Matter'}).r.drive({file_id:'1FolderXXXXX'}),/no readable text/);
 await assert.rejects(fixture({mimeType:'application/pdf',size:30*1024*1024}).r.drive({file_id:'1PdfScanOnlyX'}),/20 MB/);
 await assert.rejects(fixture({}).r.drive({file_id:'../../etc'}),/file_id must be/);
 const exp=fixture({mimeType:'application/pdf',modifiedTime:'v3'});
 assert.equal((await exp.r.drive({file_id:'1PdfScanOnlyX',offset:5,expected_sha256:'b'.repeat(64)})).status,'file_changed');
});

test('a Gmail attachment is downloaded into the inbox (renamed back if gog adds an extension)',async()=>{
 const f=fixture({});
 const out=await f.r.attachment({message_id:'18c2a9f0b1d2e3f4',attachment_id:'ANGjdJ8_long-id',filename:'letter.pdf'});
 assert.equal(out.status,'file_read');
 const ing=f.calls.find(c=>c[0]==='doc_ingest')[1];
 assert.match(ing.key,/^gmail:18c2a9f0b1d2e3f4:[a-f0-9]{24}$/);assert.ok(fs.existsSync(path.join(f.dir,ing.file)));
 await assert.rejects(f.r.attachment({message_id:'x;rm',attachment_id:'a'}),/message_id/);
});

test('fileMeta reads the common gog JSON shapes; tools are registered for the main agent and declared',async()=>{
 assert.deepEqual(fileMeta({file:{name:'A',mimeType:'text/plain',modifiedTime:'2026-11-06T12:00:00Z',size:'12'}}),{name:'A',mime:'text/plain',modified:'2026-11-06T12:00:00Z',size:12,trashed:false});
 assert.equal(fileMeta('{"name":"B","mimeType":"application/pdf"}').mime,'application/pdf');
 const tools=[];registerDocRead({registerTool:(f,o)=>tools.push([f,o])},async()=>({}),{drive:async()=>({ok:1}),attachment:async()=>({ok:2}),local:async()=>({ok:3}),roots:[],fsx:fs});
 assert.deepEqual(tools.map(t=>t[1].name),DOC_TOOLS);
 assert.equal(tools[0][0]({agentId:'phone'}),undefined,'never available to the phone agent');
 const declared=JSON.parse(fs.readFileSync(new URL('./openclaw.plugin.json',import.meta.url))).contracts.tools;
 for(const n of DOC_TOOLS)assert.ok(declared.includes(n),n+' must be declared in openclaw.plugin.json');
 assert.deepEqual(JSON.parse((await tools[0][0]({agentId:'main'}).execute('1',{file_id:'x'})).content[0].text),{ok:1});
});

// 0.32.3 (Nov 9): three HOA .eml files sent in Telegram came through as a raw-MIME preview the bot could not open.
function media(){
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'media-'));const inbound=path.join(root,'media','inbound');fs.mkdirSync(inbound,{recursive:true});
 const ws=path.join(root,'workspace');fs.mkdirSync(ws);
 const put=(name,data,ageMin=0)=>{const p=path.join(inbound,name);fs.writeFileSync(p,data);const t=new Date(Date.now()-ageMin*60000);fs.utimesSync(p,t,t);return p;};
 return {root,inbound,ws,put,roots:[path.join(root,'media')+'/',ws+'/']};
}
test('a file the owner sent in Telegram is read whole by path or by name, keyed by its content',async()=>{
 const m=media();
 const eml=m.put('Workflow_Request---3f2a1b2c-1111-2222-3333-444455556666.eml','From: a@example.org\r\nSubject: Workflow Request\r\n\r\nbody',2);
 m.put('Rotation_Sched_ICU_Make-Up_Time---aaaabbbb-1111-2222-3333-444455556666.eml','From: b@example.org\r\n\r\nicu',1);
 m.put('photo---cccc1111-1111-2222-3333-444455556666.jpg','\xff\xd8',0);
 assert.equal(displayName(eml),'Workflow Request.eml');
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'inbox-'));const calls=[];
 const call=async(a,args)=>{calls.push([a,args]);return a==='doc_page'?{cached:false}:{cached:true,status:'file_read',content:'decoded'};};
 const r=new DocReader(call,async()=>{throw new Error('no gog');},{inbox:dir,roots:m.roots});
 const byPath=await r.local({path:eml});
 assert.equal(byPath.status,'file_read');assert.equal(byPath.file,'Workflow Request.eml');
 const ing=calls.find(c=>c[0]==='doc_ingest')[1];
 assert.match(ing.key,/^file:[a-f0-9]{40}$/);assert.equal(ing.kind,'auto');assert.equal(ing.name,'Workflow Request.eml');assert.equal(ing.mime,'message/rfc822');
 assert.equal(fs.readFileSync(path.join(dir,ing.file),'utf8'),fs.readFileSync(eml,'utf8'),'the original bytes reach the broker');
 const byName=await r.local({name:'workflow request'});assert.equal(byName.path,fs.realpathSync(eml));
 assert.equal((await r.local({name:'Rotation Sched'})).file,'Rotation Sched ICU Make-Up Time.eml');
 assert.equal((await r.local({name:'photo'})).status,'image');
 await assert.rejects(r.local({name:'nothing like it'}),/owner_files_recent/);
 await assert.rejects(r.local({name:'eml'}),/Several files match/);
 const outside=path.join(m.root,'secret.txt');fs.writeFileSync(outside,'x');
 await assert.rejects(r.local({path:outside}),/Only files the owner sent/);
 const link=path.join(m.inbound,'link.txt');fs.symlinkSync(outside,link);
 await assert.rejects(r.local({path:link}),/Only files the owner sent/);
 await assert.rejects(r.local({path:'relative.eml'}),/full path/);
 assert.equal((await r.local({path:eml,offset:5,expected_sha256:'a'.repeat(64)})).status,'file_changed');
});
test('owner_files_recent lists newest first and skips old, empty and linked files; the hook steers file messages to the tool',async()=>{
 const m=media();
 m.put('old---aaaabbbb-1111-2222-3333-444455556666.pdf','%PDF',60*24*20);m.put('empty.txt','',0);
 m.put('a---aaaabbbb-1111-2222-3333-444455556666.eml','x',5);m.put('b---aaaabbbb-1111-2222-3333-444455556667.eml','y',1);
 fs.writeFileSync(path.join(m.ws,'draft.md'),'z');fs.symlinkSync('/etc/hostname',path.join(m.inbound,'evil.txt'));
 const files=listFiles({roots:m.roots,days:7});
 assert.deepEqual(files.map(f=>f.name),['draft.md','b.eml','a.eml']);
 assert.equal(files[1].where,'sent by the owner');assert.equal(files[0].where,'assistant workspace');
 const tools=[],hooks=[];const reader=new DocReader(async()=>({}),async()=>'',{roots:m.roots});
 registerDocRead({registerTool:(f,o)=>tools.push([f,o]),on:(n,fn,o)=>hooks.push([n,fn,o])},async()=>({}),reader);
 const recent=tools.find(t=>t[1].name==='owner_files_recent')[0]({agentId:'main'});
 const listed=JSON.parse((await recent.execute('1',{})).content[0].text);assert.equal(listed.files.length,3);
 const [name,hook]=hooks[0];assert.equal(name,'before_prompt_build');
 for(const t of ['Good, here are the emails from HOA, I put them in this chat','Tell me if you are able to open these files','[media attached: /home/node/.openclaw/media/inbound/x.eml (message/rfc822)]'])
  assert.equal(hook({prompt:t},{agentId:'main'})?.appendContext,FILE_GUIDANCE,t);
 for(const t of ['What is on my calendar tomorrow?','Check my emails from HOA','Draft emails and send them'])assert.equal(hook({prompt:t},{agentId:'main'}),undefined,t);
 assert.equal(hook({prompt:'here is the pdf'},{agentId:'phone'}),undefined);
 assert.ok(FILE_HINT.test('Workflow Request.eml'));
});

// 0.48.0 (Nov 22): iCloud attachments go through the same inbox and reader as Gmail's, checked against the mail service's sha256.
test('an iCloud attachment is fetched from the mail service, checked and read like a Gmail one', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'icloud-att-'));
  const crypto = await import('node:crypto');
  const pdf = Buffer.from('%PDF-1.4 termination letter');
  const asked = [], calls = [];
  const mail = async (action, args) => { asked.push([action, args]); return {filename: 'termination.pdf', content_type: 'application/pdf', size: pdf.length,
    sha256: crypto.createHash('sha256').update(pdf).digest('hex'), data_b64: pdf.toString('base64')}; };
  const call = async (action, args) => { calls.push([action, args]); return action === 'doc_page' ? null : {status: 'ok', text: 'Termination letter', complete: true}; };
  const r = new DocReader(call, async () => { throw new Error('no gog'); }, {inbox: dir, mail});
  const out = await r.icloudAttachment({uid: '4512', uidvalidity: '55', folder_id: 'inbox', index: 1});
  assert.equal(out.filename, 'termination.pdf'); assert.equal(out.text, 'Termination letter');
  assert.deepEqual(asked[0], ['icloud_attachment', {uid: '4512', uidvalidity: '55', folder_id: 'inbox', index: 1}]);
  const ingest = calls.find(c => c[0] === 'doc_ingest')[1];
  assert.equal(ingest.key, 'icloud:inbox:55:4512:1'); assert.equal(ingest.mime, 'application/pdf');
  assert.equal(fs.readFileSync(path.join(dir, ingest.file)).toString(), pdf.toString());
  // A damaged transfer is refused; bad identifiers never reach the mail service.
  const bad = new DocReader(call, async () => {}, {inbox: dir, mail: async () => ({filename: 'x.pdf', sha256: '0'.repeat(64), data_b64: pdf.toString('base64')})});
  await assert.rejects(bad.icloudAttachment({uid: '4512', uidvalidity: '55', index: 1}), /did not arrive intact/);
  for (const a of [{uid: '0', uidvalidity: '55', index: 1}, {uid: '1', uidvalidity: '55', folder_id: 'INBOX\r\nX', index: 1}, {uid: '1', uidvalidity: '55', index: 0}])
    await assert.rejects(r.icloudAttachment(a));
  assert.equal(asked.length, 1);
  assert.ok(DOC_TOOLS.includes('mail_icloud_attachment_read'));
});

// 0.56.4 (T-84, Dec 8): one page of a Drive PDF, looked at with a question.
test('document_look downloads the Drive file and asks the broker to look at one page; bad requests never download',async()=>{
 const f=fixture({id:'1AbCdEfGhIjKl',name:'Evaluations.pdf',mimeType:'application/pdf',size:'1200',modifiedTime:'2026-11-06T12:00:00.000Z'});
 const out=await f.r.look({file_id:'1AbCdEfGhIjKl',page:15,question:'Which rating is marked for each item?'});
 const [action,args]=f.calls.at(-1);
 assert.equal(action,'doc_look');assert.equal(args.page,15);assert.match(args.question,/Which rating/);assert.match(args.file,/^[a-f0-9]{32}\.bin$/);
 assert.equal(out.file_id,'1AbCdEfGhIjKl');assert.equal(out.name,'Evaluations.pdf');
 assert.ok(f.runs.some(r=>r[0]==='drive'&&r[1]==='download'));
 const g=fixture({id:'1AbCdEfGhIjKl',name:'Notes',mimeType:'application/vnd.google-apps.document'});
 await assert.rejects(()=>g.r.look({file_id:'1AbCdEfGhIjKl',page:1,question:'Which rating is marked?'}),/no fixed pages/);
 await assert.rejects(()=>g.r.look({file_id:'1AbCdEfGhIjKl',page:0,question:'Which rating is marked?'}),/page number/);
 await assert.rejects(()=>g.r.look({file_id:'1AbCdEfGhIjKl',page:2,question:'x'}),/question/);
 assert.ok(!g.runs.some(r=>r[1]==='download'));assert.ok(!g.calls.some(c=>c[0]==='doc_look'));
});

// Mail release (Dec 21): a received attachment goes into the file store (media_ingest) so a new email, reply or forward can carry it.
test('an attachment from iCloud, an IMAP mailbox or Gmail is copied into the file store, checked, and nothing is sent', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'att-media-'));
  const crypto = await import('node:crypto');
  const docx = Buffer.from('PK\u0003\u0004 procedures');
  const asked = [], calls = [];
  const mail = async (action, args) => { asked.push([action, args]); return {filename: 'Procedures.docx', sha256: crypto.createHash('sha256').update(docx).digest('hex'), data_b64: docx.toString('base64')}; };
  const call = async (action, args) => { calls.push([action, args, fs.readFileSync(path.join(dir, args.file))]); return {ref: 'm_' + 'a'.repeat(24), name: args.name, mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}; };
  const gog = [];
  const run = async args => { gog.push(args); fs.writeFileSync(args[args.indexOf('--out') + 1], docx); return ''; };
  const r = new DocReader(call, run, {inbox: dir, mail});
  const ic = await r.toMedia({source: 'icloud', uid: '4512', uidvalidity: '55', index: 2});
  assert.equal(ic.ref, 'm_' + 'a'.repeat(24)); assert.match(ic.note, /mail_create_draft attachments/); assert.match(ic.note, /Nothing was sent/);
  assert.deepEqual(asked[0], ['icloud_attachment', {uid: '4512', uidvalidity: '55', folder_id: 'inbox', index: 2}]);
  assert.equal(calls[0][0], 'media_ingest'); assert.equal(calls[0][1].source, 'email'); assert.equal(calls[0][1].name, 'Procedures.docx');
  assert.deepEqual(calls[0][2], docx, 'the stored bytes are the mailbox bytes');
  await r.toMedia({source: 'imap', mailbox: 'yahoo-main', uid: '9', uidvalidity: '3', folder_id: 'f_' + '0'.repeat(16), index: 1});
  assert.equal(asked[1][0], 'imap_attachment'); assert.equal(asked[1][1].mailbox, 'yahoo-main');
  await r.toMedia({source: 'gmail', message_id: '18c2f0a1b2c3d4e5', attachment_id: 'ANGjdJ_x', filename: 'Letter.docx'});
  assert.deepEqual(gog[0].slice(0, 4), ['gmail', 'attachment', '18c2f0a1b2c3d4e5', 'ANGjdJ_x']);
  assert.equal(calls[2][1].name, 'Letter.docx');
  // Damaged transfers and bad identifiers store nothing.
  const bad = new DocReader(call, run, {inbox: dir, mail: async () => ({filename: 'x.docx', sha256: '0'.repeat(64), data_b64: docx.toString('base64')})});
  await assert.rejects(bad.toMedia({source: 'icloud', uid: '1', uidvalidity: '5', index: 1}), /did not arrive intact/);
  for (const a of [{source: 'outlook'}, {source: 'imap', mailbox: 'evil', uid: '1', uidvalidity: '5', index: 1}, {source: 'icloud', uid: '0', uidvalidity: '5', index: 1},
                   {source: 'gmail', message_id: '../x', attachment_id: 'a'}])
    await assert.rejects(r.toMedia(a));
  assert.equal(calls.length, 3);
  assert.ok(DOC_TOOLS.includes('mail_attachment_to_media'));
});

// 0.58.5 hotfix 6 (T-150, Dec 21): a picture attached to an iCloud or IMAP email is looked at by the vision model, fetched from the
// mail service and checked by sha256 like any attachment; bad identifiers and damaged transfers never reach the look.
test('document_look looks at a picture attached to an iCloud or IMAP email', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'mail-look-'));
  const crypto = await import('node:crypto');
  const png = Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.from('scanned letter')]);
  const asked = [], calls = [];
  const mail = async (action, args) => { asked.push([action, args]); return {filename: 'image008.png', content_type: 'image/png', sha256: crypto.createHash('sha256').update(png).digest('hex'), data_b64: png.toString('base64')}; };
  const call = async (action, args) => { calls.push([action, args, fs.readFileSync(path.join(dir, args.file))]); return {page: 1, answer: 'It reads: notice of hearing.'}; };
  const r = new DocReader(call, async () => { throw new Error('no gog'); }, {inbox: dir, mail});
  const out = await r.look({source: 'icloud', uid: '61955', uidvalidity: '1', folder_id: 'inbox', index: 2, page: 1, question: 'Transcribe all text in this picture.'});
  assert.deepEqual(asked[0], ['icloud_attachment', {uid: '61955', uidvalidity: '1', folder_id: 'inbox', index: 2}]);
  assert.equal(calls[0][0], 'doc_look'); assert.equal(calls[0][1].page, 1); assert.deepEqual(calls[0][2], png, 'the vision model sees the mailbox bytes');
  assert.equal(out.source, 'icloud'); assert.equal(out.name, 'image008.png'); assert.match(out.answer, /notice of hearing/);
  await r.look({source: 'imap', mailbox: 'yahoo-main', uid: '9', uidvalidity: '3', index: 1, page: 1, question: 'What does this picture show?'});
  assert.equal(asked[1][0], 'imap_attachment'); assert.equal(asked[1][1].mailbox, 'yahoo-main');
  const bad = new DocReader(call, async () => {}, {inbox: dir, mail: async () => ({filename: 'x.png', sha256: '0'.repeat(64), data_b64: png.toString('base64')})});
  await assert.rejects(bad.look({source: 'icloud', uid: '1', uidvalidity: '1', index: 1, page: 1, question: 'What does it show?'}), /did not arrive intact/);
  await assert.rejects(r.look({source: 'imap', mailbox: 'BAD BOX', uid: '1', uidvalidity: '1', index: 1, page: 1, question: 'What does it show?'}), /mailbox is the id/);
  await assert.rejects(r.look({source: 'icloud', uid: '0', uidvalidity: '1', index: 1, page: 1, question: 'What does it show?'}), /uid and uidvalidity/);
  assert.equal(asked.length, 2); assert.equal(calls.length, 2);
});
