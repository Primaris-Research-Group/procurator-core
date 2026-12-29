// Any file into the owner's chat (0.59.13, Dec 27 2026): "send me my resume in this chat, not by email".
//
// Until now there was no way: library_attach copies a picture, a video or a PDF for an email or a post, and nothing else. So the
// assistant drafted an email, said it could not, and in a new conversation wrote "MEDIA:m_74f7…" and called the PDF attached. That line
// is the chat system's own (its prompt names it): it takes a file path or a web address, never a library id or a media ref.
//
//   chat_send_file   one tool, one argument in the model's own words: a library id, a Drive id or link, a media ref, or the file's name
//   before a reply   when the owner asks for a file here, one line says which tool does it and that it is not an email
//   after a reply    a line "MEDIA:m_…", "MEDIA:lib_…" or "MEDIA:<Drive link>" that reached the owner as text is made true: the file is
//                    sent; when it cannot be, the owner is told that nothing was attached and why (message_sent: sent.mjs)
//
// The broker (integrations/web/chat_file.py) sends, to the owner's own chat and nowhere else: no destination is an argument here.
// Files the owner sends IN (docread.mjs, library-autosave.mjs) and a build's reference files (references.mjs) are not touched.
import fs from 'node:fs';
import path from 'node:path';
import {sessionKind} from './recall.mjs';
import {gogRunner, fileMeta, inboxFile, listFiles, resolveFile, FILE_ROOTS} from './docread.mjs';
import {scopeOf, savableWorkspaceFile} from './library.mjs';
import {ownerChatSent} from './sent.mjs';
import {lastOwnerText} from './urgent.mjs';

export const TOOL = 'chat_send_file';
export const LIMIT = 49_900_000;
const INBOX = '/run/procurator-web/inbox';
const ITEM = /^lib_[a-f0-9]{12}$/, MEDIA = /^m_[a-f0-9]{24}$/, DRIVE_ID = /^[A-Za-z0-9_-]{20,120}$/;
const DRIVE_LINK = /^https:\/\/(?:drive|docs)\.google\.com\/\S*?(?:\/d\/|[?&]id=)([A-Za-z0-9_-]{10,120})/;
export const DESCRIPTION = 'Put a file ITSELF into the owner\'s chat here, ready to open or download. Any type (PDF, Word, Excel, PowerPoint, picture, video, audio, .zip, CAD, code, anything), up to 50 MB, ' +
  'from their library, their Google Drive, or the files they sent in this chat. Use it whenever they want a file sent, put, uploaded or shown here or "to me" and do not say email. No approval: it can only go to their own chat. ' +
  'One file per call. Several matches come back as a list: pick the one they mean, or ask. Say a file is in the chat only after this answered sent: true; a "MEDIA:" line does not send one. Not for a website\'s upload field (web_upload_stage).';
export const PARAMETERS = {type: 'object', additionalProperties: false, required: ['file'], properties: {
  file: {type: 'string', maxLength: 600, description: 'A library id (lib_…), a Google Drive file ID or link, a media ref (m_…), or words of the file\'s name, e.g. "latest resume pdf" (looks in the library, then this chat\'s files, then Drive).'},
  as: {type: 'string', enum: ['pdf', 'docx', 'xlsx', 'pptx', 'csv', 'txt'], description: 'Only for a Google Doc, Sheet or Slides. Default: Doc and Slides as PDF, Sheet as Excel.'}}};

// Google's own formats have no file of their own: what each can be sent as, the default first.
const NATIVE = {document: ['pdf', 'docx', 'txt'], spreadsheet: ['xlsx', 'pdf', 'csv'], presentation: ['pdf', 'pptx', 'txt'], drawing: ['pdf', 'png']};
const G = 'application/vnd.google-apps.';
const text = r => ({content: [{type: 'text', text: JSON.stringify(r)}]});
const fail = e => ({content: [{type: 'text', text: String(e?.message || e)}], isError: true});
const mb = n => (n / 1048576).toFixed(1) + ' MB';

export class ChatFile {
  constructor(call, {run = gogRunner(), inbox, roots = FILE_ROOTS, fsx = fs, write} = {}) {
    Object.assign(this, {call, run, inbox, roots, fsx, write: write || ((p, d) => fsx.writeFileSync(p, d, {mode: 0o640}))});
  }

  // Bytes go to the broker through the shared inbox folder, never through the socket. The broker removes the copy.
  async hand(data, rest) {
    const file = inboxFile(this.inbox);
    this.write(file, data);
    try { return await this.call('chat_file', {file: path.basename(file), ...rest}); }
    finally { try { this.fsx.unlinkSync(file); } catch { /* the broker has removed it */ } }
  }

  // One Drive file: {data, name, mime, date}, or {large, name, size, link}. Google's own formats come as a file of the kind asked for.
  async fromDrive(id, as, limit = LIMIT) {
    const meta = fileMeta(await this.run(['drive', 'get', id, '--json'], {timeout: 60000}));
    const link = `https://drive.google.com/open?id=${id}`, name = meta.name || 'file';
    if (meta.trashed) throw new Error(`"${name}" is in the Google Drive trash. Nothing was sent.`);
    const type = meta.mime.startsWith(G) ? meta.mime.slice(G.length) : '';
    if (type === 'folder') throw new Error(`"${name}" is a Drive folder, not a file. Find the file in it with drive_search and send that one. The folder: ${link}`);
    const can = NATIVE[type];
    if (type && !can) throw new Error(`"${name}" is a Google ${type}, which has no file to send. Give the owner its link: ${link}`);
    if (!type && as && !name.toLowerCase().endsWith('.' + as)) throw new Error(`"${name}" is not a Google Doc, Sheet or Slides, so it is sent as it is: call again without "as". Nothing was sent.`);
    if (can && as && !can.includes(as)) throw new Error(`A Google ${type} can be sent as ${can.join(', ')}. Nothing was sent.`);
    if (meta.size != null && meta.size > limit) return {large: true, name, size: mb(meta.size), link};
    const format = can ? as || can[0] : null;
    let data;
    try { data = await this.run(['drive', 'download', id, ...(format ? ['--format', format] : []), '--out', '-'], {buffer: true, timeout: 150000, large: true}); }
    catch (e) { throw new Error(`"${name}" could not be fetched from Google Drive, so nothing was sent: ${String(e?.message || e).slice(0, 220)} Its link: ${link}`); }
    return {data, name: format && !name.toLowerCase().endsWith('.' + format) ? `${name}.${format}` : name, ...(format || !meta.mime ? {} : {mime: meta.mime}), date: meta.modified.slice(0, 10)};
  }

  async drive(id, as, rest) {
    const {data, large, ...f} = await this.fromDrive(id, as);
    if (large) return {sent: false, ...f, note: 'Too large for the chat: Telegram takes files of up to 50 MB from an assistant. Say so and give the owner the link.'};
    return this.hand(data, {...rest, ...f, source: 'drive', drive_id: id});
  }

  // For web_upload_stage (webextras.mjs): the bytes of a library item or a Drive file on their way to a website's upload field. A path is
  // not for here (null): that way in is stageFile, as before. The website's upload keeps its own review and its sha256.
  async forWebsite(file, limit) {
    const f = String(file ?? '').trim(), id = DRIVE_LINK.exec(f)?.[1] ?? (DRIVE_ID.test(f) ? f : null);
    if (ITEM.test(f)) {
      let r;
      try { r = (await this.call('library_reference', {items: [f], export: true}, true)).items[0]; } catch (e) { throw new Error(String(e?.message || e).replace(/cannot go to a build/, 'cannot be uploaded to a website from here')); }
      const p = path.join(this.inbox || INBOX, r.file);
      try { return {data: this.fsx.readFileSync(p), name: r.name}; } finally { try { this.fsx.unlinkSync(p); } catch { /* gone */ } }
    }
    if (!id) return null;
    const got = await this.fromDrive(id, null, limit);
    if (got.large) throw new Error(`"${got.name}" is ${got.size}. Files up to 20 MB can be uploaded.`);
    return got;
  }

  // A file of this chat or of the assistant's own folder, by its full path.
  async local(file, rest) {
    const f = resolveFile({path: file}, {roots: this.roots, fsx: this.fsx});
    const real = this.roots.map(r => { try { return this.fsx.realpathSync(r); } catch { return r; } }), media = real.filter(r => /\/media\/?$/.test(r));
    const sent = media.some(r => f.path.startsWith(r.replace(/\/?$/, '/')));
    if (!sent && !savableWorkspaceFile(f.path, real.filter(r => !media.includes(r)))) throw new Error('That file is part of the assistant\'s own setup and is not sent.');
    const st = this.fsx.statSync(f.path);
    if (st.size > LIMIT) throw new Error(`${f.name} is ${mb(st.size)}. Telegram takes files of up to 50 MB from an assistant. Nothing was sent.`);
    return this.hand(this.fsx.readFileSync(f.path), {...rest, name: f.name, source: sent ? 'chat' : 'workspace', date: new Date(st.mtimeMs).toISOString().slice(0, 10)});
  }

  // Files of the last 60 days that have a name to find them by: what the owner sent here, and documents the assistant made.
  locals() {
    const list = (where, roots, keep) => { try { return listFiles({roots, fsx: this.fsx, days: 60, limit: 200}).filter(keep).map(f => ({file: f.path, name: f.name, at: f.modified, size: f.size, where})); } catch { return []; } };
    const media = this.roots.filter(r => /\/media\/?$/.test(r)), own = this.roots.filter(r => !media.includes(r));
    return [...list('this chat', media, () => true), ...list('assistant workspace', own, f => savableWorkspaceFile(f.path, own))];
  }

  async byName(words, as, rest) {
    const near = await this.call('chat_file', {...rest, find: words, also: this.locals()});
    let found = near, trouble = '';
    if (!near.total) {
      try {
        const q = near.words.slice(0, 6).map(w => `name contains '${w.replace(/['\\]/g, '')}'`).join(' and ');
        const got = JSON.parse(await this.run(['drive', 'search', `${q} and trashed = false and mimeType != '${G}folder'`, '--raw-query', '--max', '50', '--json'], {timeout: 60000}));
        const list = Array.isArray(got) ? got : got?.files ?? got?.results ?? [];
        found = await this.call('chat_file', {...rest, find: words, library: false, also: list.map(f => ({file: DRIVE_ID.test(String(f.id || '')) ? 'https://drive.google.com/open?id=' + f.id : '', name: String(f.name || ''), at: String(f.modifiedTime || ''), size: Number(f.size) || 0, where: 'Google Drive'})).filter(f => f.file)});
      } catch (e) { trouble = ' Google Drive could not be searched: ' + String(e?.message || e).slice(0, 160); }
    }
    if (found.pick) return this.send(found.pick, as, rest);
    if (found.total) return {sent: false, files: found.files, total: found.total, note: 'Several files have these words in their name. Call again with "file" set to the one the owner means (the newest is first), or ask which one.'};
    return {sent: false, note: `No file in the library, this chat${trouble ? '' : ' or Google Drive'} has "${near.words.join(' ')}" in its name.${trouble} Try other words, library_search or drive_search (they look inside files too), then call again with the id. Nothing was sent.`};
  }

  async send(file, as, rest = {scope: 'chat'}) {
    const f = String(file ?? '').trim().replace(/^MEDIA:\s*/i, '').replace(/^[`"']|[`"']$/g, '').trim();
    if (!f) throw new Error('file: which one? A library id, a Drive ID or link, a media ref, or words of its name.');
    if (ITEM.test(f)) return this.call('chat_file', {...rest, item: f});
    if (MEDIA.test(f)) return this.call('chat_file', {...rest, media: f});
    const link = DRIVE_LINK.exec(f);
    if (link) return this.drive(link[1], as, rest);
    if (/^https?:/i.test(f)) throw new Error('That is a web address. Files come from the library, Google Drive, or this chat. Nothing was sent.');
    if (path.isAbsolute(f)) return this.local(f, rest);
    if (DRIVE_ID.test(f) && /[0-9]/.test(f) && /[A-Z]/.test(f)) {
      const named = await this.call('chat_file', {...rest, find: f, also: this.locals()});      // a name can look like an id
      return named.pick ? this.send(named.pick, as, rest) : this.drive(f, as, rest);
    }
    return this.byName(f, as, rest);
  }
}

// The owner wants a file here. Wide on purpose: it only adds the note below, and the note says when it does not apply.
const THING = '(?:files?|pdfs?|documents?|docs?|docx|word|excel|xlsx?|spreadsheets?|sheets?|powerpoint|pptx?|slides?|decks?|presentations?|r[eé]sum[eé]s?|cv|photos?|pictures?|images?|videos?|audios?|recordings?|zips?|attachments?|contracts?|invoices?|receipts?|statements?|letters?|reports?|forms?|drawings?|archivos?|documentos?|curr[ií]culums?|hojas?|fotos?|im[aá]genes|imagen|contratos?|facturas?|recibos?|cartas?|informes?|adjuntos?|planos?|formularios?|films?|movies?|clips?|songs?|scans?|cop(?:y|ies)|cad|dwg|dxf|stl|step|3d models?|certificates?|licen[cs]es?|passports?|diplomas?|transcripts?)';
export const WANTS_FILE = new RegExp('(?:^|[^\\p{L}])(?:send|put|post|upload|share|attach|drop|give|get|forward|deliver|download|show|need|want|env[ií]a(?:me|lo|la)?|m[aá]nda(?:me|lo|la)?|manda|pon(?:me|lo|la|er)?|sube(?:me|lo|la)?|subir|comparte|adjunta|dame|p[aá]same|descargar)(?=[^\\p{L}])[^\\n]{0,120}?[^\\p{L}]' + THING + '(?![\\p{L}])|(?:^|[^\\p{L}])(?:in|on|to|into|en|a|por)\\s+(?:this|the|our|este|el)\\s+chat(?![\\p{L}])', 'iu');
export const NOTE = '\n[A FILE INTO THIS CHAT] If they want the file itself here (not by email, not for someone else, not uploaded to a website or an application: that is web_upload_stage in the browser), call ' + TOOL + ' with its name or id: any type, no approval. No email draft, no "MEDIA:" line, and never say a file is attached before the tool answered sent: true.';
// "Upload my résumé to the application", "attach it on their site": the browser's upload, where this note would only be in the way.
export const FOR_WEBSITE = /\b(?:appl(?:y|ies|ying)|(?:job|online|my|the|this|their) applications?|solicitud|postul\w+)\b|\b(?:to|on|onto|into|in|at|through|via|using|with|a|en|al|por)\s+(?:the|their|this|that|a|my|its|la|el|su|una?)?\s*(?:[\w.-]+\s+)?(?:web\s?)?(?:sites?|pages?|portals?|forms?|profiles?|sitio|p[aá]gina|portal|formulario|perfil)\b|https?:\/\/|\bupload (?:field|box|button)\b/i;
// What is left of a MEDIA line in a message that already went out: the chat system removes the lines it could use.
const LEFT = /^[ \t>*•-]*`?MEDIA:[ \t]*`?([^\n`]{3,600})`?[ \t]*$/gim;
const HERE = /\b(?:this|the|our|este|el)\s+chat\b|\b(?:send|give|get|show|env[ií]a|m[aá]nda|p[aá]sa|da)\s?me\b/i;
export const wantsHere = t => WANTS_FILE.test(' ' + t) && (!FOR_WEBSITE.test(t) || HERE.test(t));
export function leftover(content) { return [...new Set([...String(content || '').matchAll(LEFT)].map(m => m[1].trim()))].slice(0, 3); }

export function registerChatFile(api, call, {notify = null, sender = new ChatFile(call), now = Date.now} = {}) {
  const rest = key => ({...scopeOf(key), ...(sessionKind(key) === 'chat' ? {direct: true} : {})});
  api.registerTool(ctx => ({name: TOOL, label: TOOL, description: DESCRIPTION, parameters: PARAMETERS,
    async execute(_id, a) {
      try { ctx?.assertInvocationCurrent?.(); return text(await sender.send(a?.file, a?.as, rest(ctx?.sessionKey))); } catch (e) { return fail(e); }
    }}), {name: TOOL});
  api.on?.('before_prompt_build', (event, ctx) => {
    if (ctx?.agentId !== 'main' || sessionKind(ctx?.sessionKey) !== 'chat' || !wantsHere(lastOwnerText(event).slice(-4000))) return;
    ctx.hookInvocation?.assertActive?.();
    return {appendContext: NOTE};
  }, {priority: 82, registrationId: 'procurator-chat-file'});
  const done = new Map();
  api.on?.('message_sent', (event, ctx) => {
    try {
      if (!ownerChatSent(event, ctx, ['chat'])) return;
      for (const line of leftover(event?.content)) {
        for (const [k, t] of done) if (now() - t > 600000) done.delete(k);
        if (done.has(line)) continue;                          // the same message reported twice, or repeated
        done.set(line, now());
        void (async () => {
          let why;
          try { const r = await sender.send(line, null, {scope: 'chat', owner_chat: true, direct: true}); if (r?.sent) return; why = r?.link ? `it is ${r.size}, and Telegram takes 50 MB. Open it here: ${r.link}` : 'no single file has that name.'; } catch (e) { why = String(e?.message || e).slice(0, 300); }
          await notify?.(`The file in my last message was not attached: ${why}`, 'procurator-chatfile:' + now());
        })().catch(() => {});
      }
    } catch { /* never in the way of a reply */ }
  }, {registrationId: 'procurator-chat-file-line'});
  return sender;
}
