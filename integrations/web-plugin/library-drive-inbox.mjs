// Drive inbox, plugin side (0.34.0). The owner picks one Drive folder; whatever they drop in it is copied into the library.
// The folder is read with the same read-only gog the document tools use (no new Google permission, nothing is written to Drive),
// every five minutes. The broker (integrations/web/library.py inbox_*) keeps the list of what was already seen and decides what to
// fetch; each file then goes through library_capture with source drive, exactly like a file sent in Telegram.
import path from 'node:path';
import { inboxFile } from './docread.mjs';

const KEY = '__procuratorDriveInbox';
export const INTERVAL = 5 * 60 * 1000;
const MAX_BYTES = 25 * 1024 * 1024;
const FOLDER_MIME = 'application/vnd.google-apps.folder';
const NATIVE = {
  'application/vnd.google-apps.document': { ext: '.txt', how: 'docs' },
  'application/vnd.google-apps.spreadsheet': { ext: '.csv', how: 'export', format: 'csv' },
  'application/vnd.google-apps.presentation': { ext: '.txt', how: 'export', format: 'txt' },
};
const pick = (o, ...names) => { for (const n of names) if (o && o[n] != null) return o[n]; return undefined; };

// gog's JSON listing: an array, or an object holding one (files / items / result / data). Unknown shapes give an empty list.
export function parseListing(json) {
  let o; try { o = typeof json === 'string' ? JSON.parse(json) : json; } catch { return []; }
  const arr = Array.isArray(o) ? o : [o?.files, o?.items, o?.result, o?.data, o?.results].find(Array.isArray) || [];
  return arr.filter(f => f && typeof f === 'object').map(f => {
    const size = Number(pick(f, 'size', 'Size', 'sizeBytes'));
    return { id: String(pick(f, 'id', 'Id', 'fileId') ?? ''), name: String(pick(f, 'name', 'title', 'Name') ?? '').replace(/[\u0000-\u001f/\\]/g, ' ').slice(0, 200),
      mime: String(pick(f, 'mimeType', 'mime_type', 'MimeType') ?? ''), size: Number.isFinite(size) && pick(f, 'size', 'Size', 'sizeBytes') !== '' ? Math.trunc(size) : null,
      version: String(pick(f, 'modifiedTime', 'modified_time', 'ModifiedTime', 'version') ?? '').replace(/[^0-9A-Za-z:.-]/g, '').slice(0, 40),
      trashed: pick(f, 'trashed') === true };
  }).filter(f => f.id);
}

const clean = e => String(e?.message || e).replace(/[\r\n]+/g, ' ').replace(/[A-Za-z0-9_-]{40,}/g, '…').slice(0, 200);

export function createDriveInbox({ call, run, write, inbox, interval = INTERVAL, timers = true, setTimer = setInterval, clearTimer = clearInterval }) {
  let busy = false;

  async function list(folder) {
    try { return parseListing(await run(['drive', 'ls', '--parent', folder, '--max', '200', '--json'], { timeout: 60000 })); }
    catch (first) {
      // Older gog builds: the same listing as a search (the folder id is validated by the broker; it holds only [A-Za-z0-9_-]).
      try { return parseListing(await run(['drive', 'search', `'${folder}' in parents and trashed = false`, '--raw-query', '--max', '200', '--json'], { timeout: 60000 })); }
      catch { throw first; }
    }
  }

  async function fetchFile(f) {
    const g = NATIVE[f.mime];
    let data, name = f.name || 'file';
    if (g) {
      if (g.how === 'docs') {
        try { data = Buffer.from(await run(['docs', 'cat', f.id, '--all-tabs', '--max-bytes', '0'], { timeout: 120000 }), 'utf8'); }
        catch { data = await run(['drive', 'download', f.id, '--format', 'txt', '--out', '-'], { buffer: true, timeout: 120000 }); }
      } else data = await run(['drive', 'download', f.id, '--format', g.format, '--out', '-'], { buffer: true, timeout: 120000 });
      if (!name.toLowerCase().endsWith(g.ext)) name += g.ext;
    } else data = await run(['drive', 'download', f.id, '--out', '-'], { buffer: true, timeout: 300000 });
    data = Buffer.isBuffer(data) ? data : Buffer.from(String(data), 'utf8');
    return { data, name };
  }

  // One pass. Safe to call at any time (overlapping calls return immediately).
  async function pull({ force = false } = {}) {
    if (busy) return { busy: true };
    busy = true;
    const out = { saved: 0, duplicates: 0, refused: 0, errors: 0, remaining: 0 };
    try {
      const st = await call('library_inbox', { op: 'status' }, true);
      if (!st.enabled || st.paused) return { ...out, off: true };
      let files;
      try { files = await list(st.folder); }
      catch (e) { await call('library_inbox', { op: 'done', error: clean(e) }, true).catch(() => { }); return { ...out, error: clean(e) }; }
      const plan = await call('library_inbox', { op: 'plan', files }, true);
      out.remaining = plan.remaining || 0;
      const tick = Date.now().toString(36);
      for (const f of plan.fetch || []) {
        try {
          const { data, name } = await fetchFile(f);
          if (!data.length) { await call('library_inbox', { op: 'mark', file_id: f.id, version: f.version, outcome: 'skipped', reason: 'empty' }, true); continue; }
          if (data.length > MAX_BYTES) { await call('library_inbox', { op: 'mark', file_id: f.id, version: f.version, outcome: 'skipped', reason: 'too large' }, true); continue; }
          const file = inboxFile(inbox);
          write(file, data);
          const r = await call('library_capture', { file: path.basename(file), name, source: 'drive', origin_ref: 'drive:' + tick, drive_file_id: f.id, drive_version: f.version }, true);
          if (r.duplicate) out.duplicates++; else if (r.saved) out.saved++; else out.refused++;
        } catch (e) {
          out.errors++;
          await call('library_inbox', { op: 'mark', file_id: f.id, version: f.version, outcome: 'error', reason: clean(e) }, true).catch(() => { });
        }
      }
      await call('library_inbox', { op: 'done', error: out.errors ? `${out.errors} file(s) could not be fetched; they are retried.` : '' }, true).catch(() => { });
      return out;
    } finally { busy = false; }
  }

  function start() {
    if (!timers) return;
    try { if (globalThis[KEY]) clearTimer(globalThis[KEY]); } catch { /* none */ }
    const t = setTimer(() => { void pull().catch(() => { }); }, interval);
    t?.unref?.();
    globalThis[KEY] = t;
  }

  const describe = st => {
    if (!st.enabled) return 'The Drive inbox is off. /library drive inbox set FOLDER_LINK turns it on.';
    const c = st.counts || {}, n = (c.saved || 0) + (c.duplicate || 0);
    const when = st.last_pull ? new Date(st.last_pull * 1000).toISOString().slice(0, 16).replace('T', ' ') + ' UTC' : 'not yet';
    return [`Drive inbox ${st.paused ? 'paused (' + st.paused + ')' : 'on'}: ${st.name ? '"' + st.name + '" ' : ''}${st.link}`,
      `${n} file(s) copied so far, collection "${st.collection}"${c.refused ? `, ${c.refused} refused` : ''}${c.error ? `, ${c.error} waiting to retry` : ''}. Last check: ${when}.${st.last_error ? ' Problem: ' + st.last_error : ''}`].join('\n');
  };

  // /library drive inbox ...  (args = words after "inbox")
  async function command(p) {
    const op = (p[0] || 'status').toLowerCase();
    if (op === 'status') return { text: describe(await call('library_inbox', { op: 'status' }, true)) };
    if (op === 'off') { await call('library_inbox', { op: 'off' }, true); return { text: 'Drive inbox off. Files already copied stay in your library; nothing more is read from that folder.' }; }
    if (op === 'pause' || op === 'resume') return { text: describe(await call('library_inbox', { op }, true)) };
    if (op === 'pull') {
      const r = await pull();
      if (r.off) return { text: 'The Drive inbox is off (or paused).' };
      if (r.error) return { text: 'Could not read the folder: ' + r.error };
      return { text: `Checked the folder: ${r.saved} new, ${r.duplicates} already in the library, ${r.refused} not saved, ${r.errors} to retry${r.remaining ? `; ${r.remaining} more waiting (next check pulls them)` : ''}.` };
    }
    if (op === 'set' || op === 'on') {
      const rest = p.slice(1), link = rest.find(w => /[A-Za-z0-9_-]{10,}/.test(w) && !/^(new|collection)$/i.test(w));
      if (!link) return { text: 'Use /library drive inbox set FOLDER_LINK [new] [collection NAME]. Open the folder in Drive, copy its address, paste it here. Add "new" to leave the files already in it out.' };
      const ci = rest.findIndex(w => w.toLowerCase() === 'collection'), collection = ci >= 0 ? rest[ci + 1] : undefined;
      const id = /\/folders\/([A-Za-z0-9_-]{10,120})/.exec(link)?.[1] || /[?&]id=([A-Za-z0-9_-]{10,120})/.exec(link)?.[1] || (/^[A-Za-z0-9_-]{10,120}$/.test(link) ? link : '');
      if (!id) return { text: 'That does not look like a Drive folder link. Open the folder in Drive and copy the address from the browser.' };
      let meta;
      try { meta = JSON.parse(await run(['drive', 'get', id, '--json'], { timeout: 60000 })); } catch (e) { return { text: 'Could not open that folder with your Google connection: ' + clean(e) }; }
      const f = meta?.file ?? meta?.result ?? meta?.data ?? meta, mime = String(pick(f, 'mimeType', 'mime_type', 'MimeType') ?? '');
      if (mime && mime !== FOLDER_MIME) return { text: 'That link is a file, not a folder. Pick the folder you drop files into.' };
      const st = await call('library_inbox', { op: 'on', folder: id, name: String(pick(f, 'name', 'title', 'Name') ?? '').slice(0, 120), existing: !rest.some(w => w.toLowerCase() === 'new'), collection }, true);
      void pull().catch(() => { });
      return { text: `Drive inbox on for "${st.name || 'that folder'}". ${rest.some(w => w.toLowerCase() === 'new') ? 'Only files added from now on are copied.' : 'Files already in it are being copied too (10 per check).'} I look again every 5 minutes. Sub-folders are not read. It uses your existing read-only Google connection; nothing is written to Drive.` };
    }
    return { text: 'Use /library drive inbox set FOLDER_LINK [new] [collection NAME] · status · pull · pause · resume · off' };
  }

  return { pull, start, command, list, fetchFile, describe };
}
