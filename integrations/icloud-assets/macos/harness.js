// Made-up notes in a JSON file, in the shape Notes shows to scripts, for tests and for "companion.py diagnose". It runs the real notes.js
// next to it and never says a word to the Notes app. Not used by "serve": nothing there names this file.
//   osascript -l JavaScript harness.js NOTES_JS WORLD_JSON        on a Mac
//   node harness.js NOTES_JS WORLD_JSON                           in Core's tests
// World: {accounts: [{id, name, folders: [{id, name, shared, parent, notes: [{id, html, locked, shared, modified, attachments, plain}]}]}], faults, log}
// faults: {denied: true} macOS says no; {append|create: "before"|"lost"|"garble"}; {"race": {note, html}} an edit just before a note is read again.
'use strict';

function objects(world, save) {
  const fail = n => { const e = new Error('synthetic'); e.errorNumber = n; throw e; };
  const faults = world.faults || {};
  const lines = html => html.replace(/<\/div>\n/g, '</div>').split('</div>').slice(0, -1).map(x => x.replace(/<br>$/, '').replace(/<br>/g, '\n').replace(/<[^>]*>/g, '')).join('\n')
    .replace(/&nbsp;/g, '\u00a0').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  const plain = n => n.plain !== undefined ? n.plain : lines(n.html);
  const list = (rows, make, props) => {
    const l = { byId: id => { const r = rows().find(x => x.id === id); return r ? make(r) : new Proxy({}, { get: () => () => fail(-1728) }); } };
    for (const [k, f] of Object.entries(props)) l[k] = () => { if (faults.denied) fail(-1743); return rows().map(f); };
    return l;
  };
  const tick = n => { world.clock = (world.clock || 0) + 1; n.modified = new Date(1.8e12 + world.clock * 1000).toISOString(); };
  const noteObject = n => {
    const read = (what, v) => () => { (world.log = world.log || []).push(what + ' ' + n.id); const x = v(); save(); return x; };
    const o = {
      id: () => n.id, name: read('name', () => plain(n).split('\n')[0]), plaintext: read('plaintext', () => plain(n)),
      passwordProtected: () => 'locked' in n ? n.locked : false, shared: () => 'shared' in n ? n.shared : false,
      modificationDate: () => new Date(n.modified || 1.8e12), attachments: { id: () => Array.from({ length: n.attachments || 0 }, (_, i) => 'a' + i) }
    };
    Object.defineProperty(o, 'body', {
      get: () => read('body', () => {
        if (faults.race && faults.race.note === n.id) { const at = faults.race.after--; if (at === 0) { n.html = faults.race.html; tick(n); } }
        return n.html;
      }),
      set: html => {
        if (faults.append === 'before') fail(-10000);
        // As Notes does it: the whole note is made again from the HTML, and what is not in it is gone.
        n.html = faults.append === 'garble' ? html.replace(/<\/?b>/g, '') : html; n.attachments = 0; delete n.plain; tick(n);
        world.log.push('SET ' + n.id); save();
        if (faults.append === 'lost') fail(-1712);
      }
    });
    return o;
  };
  const folderObject = (a, f) => ({
    id: () => f.id, name: () => f.name, shared: () => 'shared' in f ? f.shared : false, raw: f,
    container: () => f.parent ? folderObject(a, a.folders.find(x => x.id === f.parent)) : { id: () => a.id },
    notes: list(() => f.notes || (f.notes = []), noteObject, { id: n => n.id, name: n => plain(n).split('\n')[0] })
  });
  const accountObject = a => ({ id: () => a.id, name: () => a.name, folders: list(() => a.folders, f => folderObject(a, f), { id: f => f.id }) });
  return {
    accounts: list(() => world.accounts, accountObject, { id: a => a.id }),
    make: q => {
      if (faults.create === 'before') fail(-10000);
      const n = { id: 'made-' + ((world.made = (world.made || 0) + 1)), html: q.withProperties.body };
      tick(n); q.at.raw.notes.push(n); (world.log = world.log || []).push('MAKE ' + n.id); save();
      if (faults.create === 'lost') fail(-1712);
      return noteObject(n);
    }
  };
}

function synthetic(io, script, file) {
  const world = JSON.parse(io.read(file)), save = () => io.write(file, JSON.stringify(world));
  const answer = new Function(io.read(script) + '\nreturn answer;')();
  return JSON.stringify(answer(objects(world, save), JSON.parse(io.input())));
}

function run(argv) {
  ObjC.import('Foundation');
  const text = d => ObjC.unwrap($.NSString.alloc.initWithDataEncoding(d, $.NSUTF8StringEncoding));
  return synthetic({
    read: p => text($.NSData.dataWithContentsOfFile(p)),
    write: (p, s) => { $(s).writeToFileAtomicallyEncodingError(p, true, $.NSUTF8StringEncoding, null); },
    input: () => text($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile)
  }, argv[0], argv[1]);
}

if (typeof process !== 'undefined' && typeof require !== 'undefined') {
  const fs = require('fs');
  process.stdout.write(synthetic({ read: p => fs.readFileSync(p, 'utf8'), write: (p, s) => fs.writeFileSync(p, s), input: () => fs.readFileSync(0, 'utf8') }, process.argv[2], process.argv[3]));
}
