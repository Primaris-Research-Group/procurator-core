// Pre-indexed Drive folders (web 0.50.0, memory index). The owner names folders (/memory folder add LINK, or the dashboard's Memory
// page); once a night between 1 and 4 AM Eastern the broker says which are due (memory_folders_due), this lists each folder with
// the same read-only gog the document tools use (two levels deep), the broker picks what is new or changed and not forgotten
// (memory_folder_plan, at most 40 files a night), and each file is read through drive_read_document's own path, so its text lands as
// a dated snapshot in memory (docread.py → memory_index.snapshot_put). Nothing is written to Drive.
import { parseListing } from './library-drive-inbox.mjs';

const KEY = '__procuratorMemoryFolders';
export const INTERVAL = 10 * 60 * 1000;
const FOLDER_MIME = 'application/vnd.google-apps.folder';
const clean = e => String(e?.message || e).replace(/[\r\n]+/g, ' ').replace(/[A-Za-z0-9_-]{40,}/g, '…').slice(0, 200);

export function createMemoryFolders({ call, run, reader, interval = INTERVAL, timers = true, setTimer = setInterval, clearTimer = clearInterval }) {
  let busy = false;

  async function list(folder) {
    try { return parseListing(await run(['drive', 'ls', '--parent', folder, '--max', '200', '--json'], { timeout: 60000 })); }
    catch (first) {
      try { return parseListing(await run(['drive', 'search', `'${folder}' in parents and trashed = false`, '--raw-query', '--max', '200', '--json'], { timeout: 60000 })); }
      catch { throw first; }
    }
  }

  // The folder and its subfolders, depth levels deep (depth 2: the folder and one level of subfolders), at most 400 files.
  async function walk(folder, depth) {
    const out = [], queue = [[folder, 1]];
    while (queue.length && out.length < 400) {
      const [id, level] = queue.shift();
      for (const f of await list(id)) {
        if (f.trashed) continue;
        if (f.mime === FOLDER_MIME) { if (level < depth) queue.push([f.id, level + 1]); continue; }
        out.push({ id: f.id, name: f.name, mime: f.mime, size: f.size, modified: f.version });
      }
    }
    return out;
  }

  async function pass({ force = false } = {}) {
    if (busy) return { busy: true };
    busy = true;
    const out = { folders: 0, read: 0, errors: 0 };
    try {
      const due = await call('memory_folders_due', { force }, true);
      for (const f of due.folders || []) {
        out.folders++;
        let files, read = 0, err = '';
        try { files = await walk(f.folder_id, due.depth || 2); }
        catch (e) { await call('memory_folder_done', { folder: f.folder_id, seen: 0, read: 0, error: clean(e) }, true).catch(() => { }); out.errors++; continue; }
        const plan = await call('memory_folder_plan', { folder: f.folder_id, files }, true);
        for (const x of plan.read || []) {
          try {
            const r = await reader.drive({ file_id: x.id, folder: f.folder_id });
            // A scanned PDF finishes OCR in the background; it is read (and kept) on a later pass.
            if (r && (r.status === 'file_read' || r.status === 'ocr_in_progress')) read++;
          } catch (e) { out.errors++; err = clean(e); }
        }
        out.read += read;
        await call('memory_folder_done', { folder: f.folder_id, seen: files.length, read, error: err }, true).catch(() => { });
      }
      return out;
    } finally { busy = false; }
  }

  function start() {
    if (!timers) return;
    try { if (globalThis[KEY]) clearTimer(globalThis[KEY]); } catch { /* none */ }
    const t = setTimer(() => { void pass().catch(() => { }); }, interval);
    t?.unref?.();
    globalThis[KEY] = t;
  }

  return { pass, walk, start };
}
