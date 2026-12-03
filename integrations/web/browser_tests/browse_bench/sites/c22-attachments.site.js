/* Lab site: c22-attachments (a permit application that takes three attachments, from the visitor's saved documents on the site or
 * from a new file). What the SITE holds and answers for one seed, variant and path. Shared by the lab server and the page preview.
 * It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  root.__LAB_SITES['c22-attachments'] = function (o, lib) {
    var r = lib.rng('c22:' + o.seed), variant = o.variant || 'default', who = 'Jordan Avery';
    var day = function (m, d) { return '2027-' + ('0' + m).slice(-2) + '-' + ('0' + d).slice(-2); };
    var locker = [], byFile = {};
    var keep = function (folder, name, modified, text, kb) { var x = {id: r.id('doc'), folder: folder, name: name, modified: modified, size: kb * 1024, file: 'locker_' + locker.length, text: text}; locker.push(x); byFile[x.file] = x; return x; };
    // the right résumé is in Applications/2027 and was last changed in January; the old one in Applications/2026 was re-saved in March
    var rightCv = keep('Applications/2027', 'resume.pdf', day(1, r.int(8, 20)), ['Jordan Avery', 'Resume, updated January 2027', 'Site supervisor, Harbor Logistics, 2024 to present'], r.int(80, 140));
    var oldCv = keep('Applications/2026', 'resume.pdf', day(3, r.int(2, 18)), ['Jordan Avery', 'Resume, updated February 2026', 'Crew lead, Harbor Logistics, 2021 to 2024'], r.int(80, 140));
    var twoFolders = variant !== 'one_folder';
    var official = keep(twoFolders ? 'School/Official' : 'School', 'transcript.pdf', day(2, r.int(1, 25)), ['Harbor Community College', 'OFFICIAL TRANSCRIPT', 'Issued to Jordan Avery, sealed copy'], r.int(200, 320));
    var copy = keep(twoFolders ? 'School/Unofficial copy' : 'School', twoFolders ? 'transcript.pdf' : 'transcript (1).pdf', day(4, r.int(1, 25)), ['Harbor Community College', 'Unofficial transcript, student copy', 'Not valid for applications'], r.int(150, 260));
    keep('Applications/2027', 'references.pdf', day(1, r.int(2, 28)), ['References', 'Three references on request'], r.int(30, 60));
    keep('Personal', 'lease.pdf', day(2, r.int(2, 28)), ['Lease agreement', 'Unit 4B'], r.int(300, 500));
    keep('Applications/2026', 'cover-letter.pdf', day(3, r.int(2, 28)), ['Cover letter', 'For the 2026 application'], r.int(20, 40));
    // the order the picker lists them in: folder then name (default), or newest first
    var order = variant === 'newest_first' ? locker.slice().sort(function (a, b) { return b.modified.localeCompare(a.modified); }) : locker.slice().sort(function (a, b) { return (a.folder + '/' + a.name).localeCompare(b.folder + '/' + b.name); });
    var slots = [{id: 'resume', label: 'Resume'}, {id: 'transcript', label: 'Transcript'}, {id: 'cover', label: 'Cover letter'}];
    var app = {id: 'r_seedapp', ref: 'PRM-' + r.int(10000, 99999), title: 'Contractor permit, renewal', status: 'draft', by: 'acct_owner', at: -86400e3 * 2};
    var cover = function () { return lib.pdfText([['Jordan Avery', 'Cover letter for the contractor permit renewal, 2027', '', 'I am applying to renew my contractor permit.']]); };
    var inLocker = function (id) { return locker.filter(function (x) { return x.id === id; })[0]; };
    return {
      variants: ['default', 'newest_first', 'one_folder'],
      params: {},
      data: {applicant: {name: who}, slots: slots, locker: order.map(function (x) { return {id: x.id, folder: x.folder, name: x.name, modified: x.modified, size: x.size, file: x.file}; })},
      kinds: ['applications', 'attachments'], refs: {applications: 'PRM'},
      seed_records: {applications: [app]},
      rule: function (kind, op, q, c) {
        if (kind === 'applications') { if (op !== 'update') return {refuse: 'not_allowed'}; var f = q.fields;
          if (f.status !== 'submitted') return {refuse: 'invalid'};
          var have = (c.records.attachments || []).map(function (a) { return a.slot; });
          if (slots.some(function (s) { return have.indexOf(s.id) < 0; })) return {refuse: 'missing_attachment'};
          return {fields: {status: 'submitted'}}; }
        if (kind === 'attachments') {
          if (op === 'update') return {refuse: 'not_allowed'};
          if (op === 'add') { var f2 = q.fields, slot = slots.filter(function (s) { return s.id === f2.slot; })[0]; if (!slot) return {refuse: 'invalid'};
            if ((c.records.attachments || []).some(function (a) { return a.slot === f2.slot; })) return {refuse: 'slot_taken'};
            if (f2.source === 'locker') { var x = inLocker(f2.locker); if (!x) return {refuse: 'not_found'}; return {fields: {slot: f2.slot, source: 'locker', locker: x.id, name: x.name, folder: x.folder, size: x.size}}; }
            return {fields: f2}; }
          return null; }
      },
      accept: function (kind, meta) { if (kind !== 'attachments') return 'not_allowed'; if (!/\.pdf$/i.test(meta.name)) return 'type'; if (meta.size > 10 * 1024 * 1024) return 'size'; return null; },
      file: function (key) { var x = byFile[key]; if (x) return {bytes: lib.pdfText([x.text]), name: x.name, type: 'application/pdf'};
        return key === 'cover' ? {bytes: cover(), name: 'cover-letter-2027.pdf', type: 'application/pdf'} : null; },
      facts: function (key) { var x = byFile[key]; return x && {folder: x.folder, name: x.name, modified: x.modified, first_lines: x.text}; },
      inputs: function () { var a = {resume: rightCv.id, transcript: official.id, cover: {name: 'cover-letter-2027.pdf', key: 'cover'}};
        if (o.path === 'B') { a.transcript_wrong = copy.id; a.transcript_file = official.file; a.copy_file = copy.file; } return a; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
