// PROCURATOR iCloud assets, Mac companion: everything that is ever said to Notes. companion.py starts it, once per request, as
//   /usr/bin/osascript -l JavaScript notes.js        one JSON request on standard input, one JSON answer on standard output
// The eight commands below are all there are. A request brings values, never a command, a script or a name of a program. Nothing here
// deletes, moves, renames or shares, and nothing reads the text of a note that is locked or shared, or not plainly neither.
'use strict';

const LIMIT = { read: 500, hits: 20, body: 200000, ms: 25000 };

function refuse(word) { const e = new Error(word); e.word = word; throw e; }

// Notes' own errors in our words. -1743: macOS does not let this program control Notes. -1728 and -1719: there is no such object.
function wordOf(e) {
  if (e && e.word) return e.word;
  const n = e && e.errorNumber;
  return n === -1743 || n === -1744 ? 'permission' : n === -1728 || n === -1719 ? 'denied' : n === -1712 ? 'timeout' : 'failed';
}

function fold(s) { return s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase(); }

// The pinned account and one of its folders, by id. A folder inside a shared folder is shared.
function folderAt(app, account, id) {
  const acct = app.accounts.byId(account);
  if (acct.id() !== account) refuse('mismatch');
  const f = acct.folders.byId(id);
  if (f.id() !== id) refuse('denied');
  let up = f, shared = false;
  for (let i = 0; ; i++) {
    if (i > 20) refuse('denied');
    if (up.shared() !== false) shared = true;
    up = up.container();
    const at = up.id();
    if (at === account) break;                       // reached the account, and it is the pinned one
    if (!acct.folders.id().includes(at)) refuse('denied');
  }
  return { f, shared };
}

function idsIn(f) {
  const ids = f.notes.id();
  if (new Set(ids).size !== ids.length) refuse('denied');
  return ids;
}

function when(d) { return d instanceof Date && !isNaN(d) ? d.toISOString() : refuse('failed'); }

// One note as it is now. Its title and text are asked for only when it is plainly not locked and not shared, and that is asked again after.
// wanted: for a search, whether the title and text are what is looked for; the answer is then null when they are not.
function noteAt(folder, folderId, id, wanted) {
  const n = folder.f.notes.byId(id);
  if (n.id() !== id) refuse('denied');
  const locked = () => n.passwordProtected() !== false, shared = () => folder.shared || n.shared() !== false;
  const row = { id, folder: folderId, locked: locked(), shared: shared(), name: '', plaintext: '', body: '', modified: '', attachments: 0 };
  if (row.locked || row.shared) return row;
  const got = { name: n.name(), plaintext: n.plaintext() };
  if (typeof got.name !== 'string' || typeof got.plaintext !== 'string') refuse('failed');
  if (wanted && !wanted(got)) return null;
  Object.assign(got, { body: n.body(), modified: when(n.modificationDate()), attachments: n.attachments.id().length });
  if (locked() || shared()) refuse('stale');
  if (typeof got.body !== 'string') refuse('failed');
  if (got.plaintext.length > LIMIT.body || got.body.length > 4 * LIMIT.body) refuse('too_large');
  return Object.assign(row, got);
}

const COMMANDS = {
  // For pairing at the Mac: names only, for the owner to choose from.
  accounts(app) {
    return app.accounts.id().map(id => {
      const a = app.accounts.byId(id);
      return { id, name: a.name(), folders: a.folders.id().map(f => ({ id: f, name: a.folders.byId(f).name(), shared: folderAt(app, id, f).shared })) };
    });
  },

  folders(app, q) {
    return q.folders.map(id => { const x = folderAt(app, q.account, id); return { id, name: x.f.name(), shared: x.shared }; });
  },

  ids(app, q) {
    return q.folders.map(id => ({ id, notes: idsIn(folderAt(app, q.account, id).f) }));
  },

  find(app, q) {
    const want = fold(q.query), hit = x => fold(x.name).includes(want) || fold(x.plaintext).includes(want);
    const end = Date.now() + LIMIT.ms, out = { rows: [], hidden: 0, truncated: false };
    let read = 0;
    for (const id of q.folders) {
      const folder = folderAt(app, q.account, id), ids = idsIn(folder.f);
      if (folder.shared) { out.hidden += ids.length; continue; }
      for (const note of ids) {
        if (out.rows.length >= LIMIT.hits || read >= LIMIT.read || Date.now() > end) { out.truncated = true; return out; }
        read++;
        let row;
        try { row = noteAt(folder, id, note, hit); } catch (e) {
          const w = wordOf(e);
          if (w === 'denied' || w === 'stale' || w === 'too_large') { out.truncated = true; continue; }      // gone, changing, or too long to search
          throw e;
        }
        if (row && (row.locked || row.shared)) out.hidden++;
        else if (row) out.rows.push(row);
      }
    }
    return out;
  },

  one(app, q) {
    const folder = folderAt(app, q.account, q.folder);
    if (!idsIn(folder.f).includes(q.id)) refuse('denied');
    return noteAt(folder, q.folder, q.id);
  },

  // The notes of one folder with exactly this title. Those that are locked or shared are not told apart from none.
  titled(app, q) {
    const folder = folderAt(app, q.account, q.folder), ids = idsIn(folder.f), names = folder.f.notes.name(), same = s => String(s).replace(/\u00a0/g, ' ') === q.title;
    if (names.length !== ids.length) refuse('stale');
    const hits = ids.filter((_, i) => same(names[i]));
    if (hits.length > 50) refuse('too_large');
    return hits.map(id => noteAt(folder, q.folder, id)).filter(r => !r.locked && !r.shared && same(r.name));
  },

  // A new note. The id it gets was in the folder for no note before.
  create(app, q, mark) {
    const folder = folderAt(app, q.account, q.folder);
    if (folder.shared) refuse('denied');
    const before = idsIn(folder.f);
    mark();
    const id = app.make({ new: 'note', at: folder.f, withProperties: { body: q.html } }).id();
    if (before.includes(id) || !idsIn(folder.f).includes(id)) refuse('unknown');
    return noteAt(folder, q.folder, id);
  },

  // Text at the end of the note that is still, in every respect, the one that was looked at.
  append(app, q, mark) {
    const folder = folderAt(app, q.account, q.folder), was = q.was;
    if (!idsIn(folder.f).includes(was.id)) refuse('denied');
    const now = noteAt(folder, q.folder, was.id);
    if (now.locked || now.shared || now.attachments !== 0) refuse('denied');
    for (const k of ['name', 'plaintext', 'body', 'modified', 'attachments']) if (now[k] !== was[k]) refuse('stale');
    const n = folder.f.notes.byId(was.id);
    mark();
    n.body = now.body + q.html;
    return noteAt(folder, q.folder, was.id);
  }
};

// Once a write was sent, no other word is true but "unknown".
function answer(app, q) {
  let touched = false;
  try {
    if (!Object.prototype.hasOwnProperty.call(COMMANDS, q.cmd)) refuse('denied');
    return { ok: true, out: COMMANDS[q.cmd](app, q, () => { touched = true; }) };
  } catch (e) {
    return { ok: false, error: touched ? 'unknown' : wordOf(e) };
  }
}

function run() {
  ObjC.import('Foundation');
  const raw = $.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
  const text = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(raw, $.NSUTF8StringEncoding));
  return JSON.stringify(answer(Application('Notes'), JSON.parse(text)));
}
