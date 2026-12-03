// Library autosave, plugin side (0.33.0). Every file the owner sends in Telegram is copied to the server library by the broker
// (integrations/web/library.py capture). This hook only finds the files the gateway saved for the owner's message and hands each one
// to the broker through the inbox; it never blocks or fails the owner's turn. Broker: library_capture on the owner socket.
import fs from 'node:fs';
import path from 'node:path';
import { sessionKind } from './recall.mjs';
import { lastOwnerText } from './urgent.mjs';
import { FILE_ROOTS, displayName, resolveFile, inboxFile } from './docread.mjs';

// Nov 10 (live box): files reached MEDIA_ROOT/inbound but the hook never handed them on, and every failure was silent.
// Now (1) files that landed in the inbound folder just before an owner turn are captured even when no marker is seen,
// (2) the hook writes one log line per turn with files (counts and outcomes only, never names or content).
export const RECENT_MS = 5 * 60 * 1000;
const log = (...a) => { try { console.log('[procurator-web] library autosave:', ...a); } catch { } };

export const MAX_FILES = 10;
export const MAX_BYTES = 25 * 1024 * 1024;
// The gateway's attachment marker, one per file. OpenClaw 2026.10.9 (src/auto-reply/media-note.ts) writes Telegram uploads as
//   [media attached: media://inbound/ID (MIME) "Original name.pdf"]   or, for an album, [media attached 2/3: … ]
// (the stored file is MEDIA_ROOT/inbound/ID; the quoted name is the owner's file name, JSON-escaped; a " | URL" part may precede it).
// Older builds and other channels wrote an absolute path instead: [media attached: /path (MIME) | URL]. Both are read.
// Nov 10: only the absolute form was read, so on the live box nothing was ever captured (the Phase 0 check of 0.33.0).
const MARKER = /\[media attached(?: \d+\/\d+)?: ((?:\/|media:\/\/inbound\/)[^\]\n|"]+?)(?: \(([^)\n]*)\))?(?: \|[^\]\n]*?)?(?: ("(?:[^"\\\]\n]|\\.)*"))?\]/g;

function fileNameOf(quoted) {
  if (!quoted) return '';
  try { const n = JSON.parse(quoted); return typeof n === 'string' ? n.replace(/[\/\\]/g, '_').slice(0, 200) : ''; } catch { return ''; }
}

// media://inbound/ID -> MEDIA_ROOT/inbound/ID (one plain file name; anything else is ignored).
function localPath(ref, roots) {
  if (!ref.startsWith('media://inbound/')) return ref;
  let id; try { id = decodeURIComponent(ref.slice('media://inbound/'.length)); } catch { return ''; }
  if (!id || id.includes('/') || id.includes('\\') || id === '.' || id === '..') return '';
  const root = roots[0];
  return root ? root.replace(/\/?$/, '/') + 'inbound/' + id : '';
}

// Paths from the gateway's marker only, under the media root, once each. Text the owner typed that merely names a path is not an upload,
// but the gateway puts its marker in the same text, so a typed copy of the marker would only ever point at a file that is already in
// the media folder (resolveFile refuses everything else).
export function attachedFiles(text, { roots = FILE_ROOTS.filter(r => /\/media\/?$/.test(r)) } = {}) {
  const seen = new Set(), out = [];
  for (const m of String(text || '').slice(0, 40000).matchAll(MARKER)) {
    const p = localPath(m[1].trim(), roots);
    if (!p || seen.has(p) || p.split('/').includes('..') || !roots.some(r => p.startsWith(r.replace(/\/?$/, '/')))) continue;
    seen.add(p);
    const name = fileNameOf(m[3]);
    out.push({ path: p, mime: (m[2] || '').trim(), ...(name ? { name } : {}) });
  }
  return out.slice(0, MAX_FILES);
}

// Files the gateway stored in MEDIA_ROOT/inbound during the last few minutes, newest first (regular files only, no links).
export function recentInboundFiles({ roots = FILE_ROOTS.filter(r => /\/media\/?$/.test(r)), fsx = fs, now = Date.now(), windowMs = RECENT_MS } = {}) {
  const out = [];
  for (const r of roots) {
    const dir = r.replace(/\/?$/, '/') + 'inbound/';
    let names = [];
    try { names = fsx.readdirSync(dir); } catch { continue; }
    for (const n of names) {
      if (n.startsWith('.')) continue;
      try {
        const st = fsx.lstatSync(dir + n);
        if (!st.isFile() || st.size === 0 || now - st.mtimeMs > windowMs || st.mtimeMs - now > 60000) continue;
        out.push({ path: dir + n, mime: '', name: displayName(n), mtime: st.mtimeMs });
      } catch { }
    }
  }
  return out.sort((a, b) => b.mtime - a.mtime).slice(0, MAX_FILES).map(({ mtime, ...f }) => f);
}

export const AUTOSAVE_NOTE = n => `\n[LIBRARY] ${n === 1 ? 'This file is' : `These ${n} files are`} being saved to the owner's library automatically, and the owner gets a confirmation line from the system. Do not tell them to upload ${n === 1 ? 'it' : 'them'} again, and do not claim a file is saved unless the system line says so.`;

export function registerLibraryAutosave(api, call, options = {}) {
  const o = options && typeof options === 'object' ? options : {};
  const fsx = o.fs || fs, resolve = o.resolve || (a => resolveFile(a, { fsx, ...(o.roots ? { roots: o.roots } : {}) })), inbox = o.inbox, write = o.write || ((p, d) => fsx.writeFileSync(p, d, { mode: 0o640 }));
  const roots = o.roots, handled = new Map();
  async function capture(files, origin) {
    const tally = { saved: 0, duplicate: 0, refused: 0, failed: 0, skipped: 0 };
    for (const f of files) {
      try {
        const real = resolve({ path: f.path });
        const st = fsx.statSync(real.path);
        if (!st.isFile() || st.size === 0) continue;
        const key = real.path + ':' + st.mtimeMs + ':' + st.size;
        if (handled.has(key)) { tally.skipped++; continue; }
        handled.set(key, Date.now());
        if (handled.size > 200) for (const k of [...handled.keys()].slice(0, 100)) handled.delete(k);
        if (st.size > MAX_BYTES) { await call('library_capture', { name: f.name || real.name, origin_ref: origin, oversize: true }, true).catch(() => { }); continue; }
        const file = inboxFile(inbox);
        write(file, fsx.readFileSync(real.path));
        const r = await call('library_capture', { file: path.basename(file), name: f.name || real.name || displayName(real.path), source: 'telegram', origin_ref: origin }, true);
        if (r?.duplicate || r?.item?.duplicate) tally.duplicate++; else if (r?.saved === false) { tally.refused++; log('refused:', String(r.reason || '').slice(0, 160)); } else tally.saved++;
      } catch (e) { tally.failed++; log('failed:', String(e?.message || e).slice(0, 200)); /* one file failing never stops the rest or the turn */ }
    }
    log(`${files.length} file(s): ${tally.saved} saved, ${tally.duplicate} already there, ${tally.refused} refused, ${tally.failed} failed, ${tally.skipped} already handled`);
    return tally;
  }
  api.on?.('before_prompt_build', (event, ctx) => {
    if (ctx?.agentId !== 'main' || sessionKind(ctx?.sessionKey) !== 'chat') return;
    const text = lastOwnerText(event);
    const marked = attachedFiles(text, roots ? { roots } : undefined);
    // Fallback: whatever the gateway stored for this message in the last few minutes (the marker was not seen on the live box).
    const recent = (o.recent || recentInboundFiles)(roots ? { roots, fsx } : { fsx });
    const files = [...marked];
    for (const f of recent) if (!files.some(x => x.path === f.path)) files.push(f);
    // Only files not handed on yet (a recent file stays in the window for a few turns).
    const fresh = files.filter(f => { try { const real = resolve({ path: f.path }); const st = fsx.statSync(real.path); return !handled.has(real.path + ':' + st.mtimeMs + ':' + st.size); } catch { return false; } }).slice(0, MAX_FILES);
    if (!fresh.length) { if (!files.length && /media attached|media:\/\/inbound/.test(text)) log('a marker was in the message but no file was found'); return; }
    log(`turn with ${fresh.length} new file(s) (${marked.length} marked in the message)`);
    ctx.hookInvocation?.assertActive?.();
    const origin = (String(ctx.runId || 'chat').slice(0, 60) + ':' + Date.now().toString(36)).slice(0, 80);
    void capture(fresh, origin).catch(() => { });
    return { appendContext: AUTOSAVE_NOTE(fresh.length) };
  }, { priority: 84, registrationId: 'procurator-library-autosave' });
  return { attachedFiles, capture };
}
