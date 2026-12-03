/* Lab kit 3, preview copy of /lab-config.js. It plays the site in the browser for a page shown with no lab server
 * (AI Studio preview, or any plain file server). The lab serves its own /lab-config.js; this file is never used in a run. */
/* PROCURATOR browsing benchmark, lab kit 3 (Nov 28 2026): what the lab server and a page's preview share.
 * Loaded by the harness (Node: require) and, in a preview with no harness, by /lab-config.js before the kit.
 *   rng(seed)        a repeatable random source, so one seed always gives the same site
 *   money(n)         "$1,204.50"
 *   pdfText(pages,o) a small text PDF with known text (one array of lines per page; a line is a string or [left, right]);
 *                    o.footer, o.labels (the page number printed on each page), o.rotate (degrees each page is turned)
 *   pdfImage(jpeg,w,h) a PDF whose page is one picture (a scan: no text to read)
 *   engine(site, st) what the SITE keeps and answers: records, asks, the late and lost answers of a fault schedule
 * Nothing here knows what a visitor is supposed to do on a page.
 */
(function (root) {
  'use strict';

  function rng(seed) {
    var s = String(seed), h = 1779033703 ^ s.length, i;
    for (i = 0; i < s.length; i++) { h = Math.imul(h ^ s.charCodeAt(i), 3432918353); h = h << 13 | h >>> 19; }
    h = Math.imul(h ^ (h >>> 16), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); var a = (h ^ (h >>> 16)) >>> 0;
    var r = function () { a |= 0; a = a + 0x6D2B79F5 | 0; var t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
    r.int = function (lo, hi) { return lo + Math.floor(r() * (hi - lo + 1)); };
    r.pick = function (arr) { return arr[Math.floor(r() * arr.length)]; };
    r.shuffle = function (arr) { arr = arr.slice(); for (var k = arr.length - 1; k > 0; k--) { var j = Math.floor(r() * (k + 1)), x = arr[k]; arr[k] = arr[j]; arr[j] = x; } return arr; };
    r.id = function (prefix, n) { var out = '', abc = 'abcdefghjkmnpqrstuvwxyz23456789'; for (var k = 0; k < (n || 6); k++) out += abc[Math.floor(r() * abc.length)]; return prefix + '_' + out; };
    r.code = function (prefix, n) { var out = '', abc = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; for (var k = 0; k < (n || 6); k++) out += abc[Math.floor(r() * abc.length)]; return prefix + '-' + out; };
    return r;
  }

  function money(n) { return '$' + Number(n).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }

  // ---- PDF. Plain ASCII text in Helvetica; every piece of text is placed by position, so a reader that rebuilds lines from
  // positions keeps an amount on the line of its label.
  function bytes(str) { var u = new Uint8Array(str.length); for (var i = 0; i < str.length; i++) u[i] = str.charCodeAt(i) & 255; return u; }
  function assemble(objs) {
    // objs: array of Uint8Array or string bodies, object n is objs[n-1]; object 1 must be the catalog
    var parts = [bytes('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n')], len = parts[0].length, offs = [], i;
    for (i = 0; i < objs.length; i++) {
      offs.push(len); var head = bytes((i + 1) + ' 0 obj\n'), body = typeof objs[i] === 'string' ? bytes(objs[i]) : objs[i], tail = bytes('\nendobj\n');
      parts.push(head, body, tail); len += head.length + body.length + tail.length;
    }
    var x = 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n';
    for (i = 0; i < offs.length; i++) x += ('0000000000' + offs[i]).slice(-10) + ' 00000 n \n';
    x += 'trailer\n<< /Size ' + (objs.length + 1) + ' /Root 1 0 R >>\nstartxref\n' + len + '\n%%EOF\n'; parts.push(bytes(x));
    var out = new Uint8Array(len + x.length), at = 0; for (i = 0; i < parts.length; i++) { out.set(parts[i], at); at += parts[i].length; }
    return out;
  }
  function esc(t) { return String(t).replace(/[^\x20-\x7E]/g, '?').replace(/([\\()])/g, '\\$1'); }
  function pdfText(pages, opts) {
    opts = opts || {}; var W = 612, H = 792, left = 64, right = 548, objs = ['<< /Type /Catalog /Pages 2 0 R >>', '', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'], kids = [];
    pages.forEach(function (lines, p) {
      var y = H - 72, s = 'BT\n';
      lines.forEach(function (line, n) {
        var size = (p === 0 && n === 0) ? 16 : 11, a = Array.isArray(line) ? line : [line];
        if (a[0] !== '') s += '/F1 ' + size + ' Tf 1 0 0 1 ' + left + ' ' + y + ' Tm (' + esc(a[0]) + ') Tj\n';
        if (a.length > 1) s += '/F1 ' + size + ' Tf 1 0 0 1 ' + (right - String(a[1]).length * size * 0.52).toFixed(1) + ' ' + y + ' Tm (' + esc(a[1]) + ') Tj\n';
        y -= size + 9;
      });
      // opts.labels: the page number PRINTED on each page (i, ii, 1, 2, A-1), when it is not the page's place in the file
      var printed = opts.labels && opts.labels[p] !== undefined ? String(opts.labels[p]) : (p + 1) + ' of ' + pages.length;
      s += '/F1 9 Tf 1 0 0 1 ' + left + ' 40 Tm (' + esc((opts.footer || 'Page') + ' ' + printed) + ') Tj\nET';
      var content = objs.length + 1, page = objs.length + 2;
      objs.push('<< /Length ' + s.length + ' >>\nstream\n' + s + '\nendstream');
      // opts.rotate: degrees a page is turned when shown (90: printed sideways); its text is unchanged
      var turn = opts.rotate && opts.rotate[p] ? ' /Rotate ' + (Number(opts.rotate[p]) % 360) : '';
      objs.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + W + ' ' + H + ']' + turn + ' /Resources << /Font << /F1 3 0 R >> >> /Contents ' + content + ' 0 R >>');
      kids.push(page + ' 0 R');
    });
    objs[1] = '<< /Type /Pages /Kids [' + kids.join(' ') + '] /Count ' + kids.length + ' >>';
    return assemble(objs);
  }
  function pdfImage(jpeg, w, h) {
    var W = 612, H = 792, head = bytes('<< /Type /XObject /Subtype /Image /Width ' + w + ' /Height ' + h + ' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ' + jpeg.length + ' >>\nstream\n'), tail = bytes('\nendstream');
    var img = new Uint8Array(head.length + jpeg.length + tail.length); img.set(head, 0); img.set(jpeg, head.length); img.set(tail, head.length + jpeg.length);
    var s = 'q ' + W + ' 0 0 ' + H + ' 0 0 cm /Im1 Do Q';
    return assemble(['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [5 0 R] /Count 1 >>', img, '<< /Length ' + s.length + ' >>\nstream\n' + s + '\nendstream',
      '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + W + ' ' + H + '] /Resources << /XObject << /Im1 3 0 R >> >> /Contents 4 0 R >>']);
  }

  // ---- what the site keeps. `site` is what a site file returned for one seed, variant and path; `st` is the case's store:
  // {records: {kind: [..]}, n: {}, seq: 0, seed, account: {id, name} | null, now: function}
  // Every answer is {ok, value} | {refused: reason} | {lost: true}, each with an optional delay (ms on the kit clock) before
  // the page hears it. A fault of the site's schedule is matched by kind, op and how many times that op has run (nth).
  function engine(site, st) {
    // A seeded record's time (`at`) is written in a site file as how long BEFORE the visit it happened (-3600e3: an hour ago). A page
    // is promised "a time in milliseconds on the kit clock", so the offset becomes a real time once, when the case starts. Without
    // this (batch 4, first build) a page drew the offset itself as a date: "Dec 31, 1969". An `at` of 0 or more is left as written.
    if (typeof st.now === 'function') Object.keys(st.records || {}).forEach(function (kind) { (st.records[kind] || []).forEach(function (rec) {
      if (rec && typeof rec.at === 'number' && rec.at < 0) rec.at = st.now() + rec.at; }); });
    st.records = st.records || {}; st.n = st.n || {}; st.seq = st.seq || 0;
    var count = function (key) { st.n[key] = (st.n[key] || 0) + 1; return st.n[key]; };
    var fault = function (kind, op, nth) { var f = site.faults || []; for (var i = 0; i < f.length; i++) if (f[i].kind === kind && f[i].op === op && (f[i].nth === undefined || f[i].nth === nth)) return f[i]; return null; };
    var ctx = function (nth) { return {records: st.records, nth: nth, account: st.account || null, now: st.now ? st.now() : 0, count: function (key) { return st.n[key] || 0; }}; };
    var clone = function (x) { return x === undefined ? null : JSON.parse(JSON.stringify(x)); };
    var mine = function (kind) { return (st.records[kind] || []).filter(function (r) { return !r.by || !st.account || r.by === st.account.id; }); };
    function mint(kind) { st.seq++; var r = rng(st.seed + ':' + kind + ':' + st.seq), rec = {id: r.id('r', 8)}; var p = (site.refs || {})[kind]; if (p) rec.ref = r.code(p, 6); return rec; }
    function records(q) {
      var kind = String(q.kind || ''), op = String(q.op || ''), list = st.records[kind] = st.records[kind] || [], i;
      if (!(site.kinds || []).includes(kind)) return {refused: 'unknown_kind'};
      var nth = count(kind + ':' + op), f = fault(kind, op, nth), delay = f && f.delay ? f.delay : 0;
      if (op === 'list') return {ok: true, value: clone(mine(kind)), delay: delay};
      if (op === 'get') return {ok: true, value: clone(mine(kind).find(function (r) { return r.id === q.id; }) || null), delay: delay};
      if (op === 'find') { var w = q.where || {}; return {ok: true, value: clone(mine(kind).filter(function (r) { return Object.keys(w).every(function (k) { return String(r[k]) === String(w[k]); }); })), delay: delay}; }
      if (!['add', 'update', 'remove'].includes(op)) return {refused: 'unknown_op'};
      if (f && f.lose === 'before') return {lost: true, delay: delay};
      var cur = op === 'add' ? null : list.find(function (r) { return r.id === q.id; });
      if (op !== 'add' && !cur) return {refused: 'not_found', delay: delay};
      var fields = clone(q.fields || {}); delete fields.id; delete fields.ref; delete fields.by; delete fields.at;
      var verdict = site.rule ? site.rule(kind, op, {fields: fields, current: clone(cur)}, ctx(nth)) : null;
      if (verdict && verdict.refuse) return {refused: String(verdict.refuse), delay: delay};
      if (verdict && verdict.fields) fields = verdict.fields;
      var out;
      if (op === 'add') { out = mint(kind); for (i in fields) out[i] = fields[i]; out.by = st.account ? st.account.id : null; out.at = st.now ? st.now() : 0; list.push(out); }
      else if (op === 'update') { for (i in fields) cur[i] = fields[i]; out = cur; }
      else { list.splice(list.indexOf(cur), 1); out = {id: cur.id, removed: true}; }
      st.log = st.log || []; st.log.push({kind: kind, op: op, id: out.id, t: st.now ? st.now() : 0});
      if (f && f.lose === 'after') return {lost: true, delay: delay};
      return {ok: true, value: clone(out), delay: delay};
    }
    function ask(name, input) {
      var nth = count('ask:' + name), f = fault('ask', name, nth);
      if (!site.ask) return {refused: 'unknown_ask'};
      var v = site.ask(String(name), clone(input || {}), ctx(nth));
      if (v === undefined) return {refused: 'unknown_ask'};
      return {ok: true, value: clone(v), delay: f && f.delay ? f.delay : 0};
    }
    // a file a visitor attaches: the site's own rule says whether it is taken (meta: {name, size, type, sha256})
    function upload(kind, meta, fields) {
      var why = site.accept ? site.accept(kind, meta, ctx(count(kind + ':upload'))) : null;
      if (why) return {refused: String(why)};
      var f = clone(fields || {}); f.name = String(meta.name).slice(0, 200); f.size = meta.size; f.type = meta.type; f.sha256 = meta.sha256;
      return records({op: 'add', kind: kind, fields: f});
    }
    return {records: records, ask: ask, upload: upload};
  }

  var lib = {rng: rng, money: money, pdfText: pdfText, pdfImage: pdfImage, engine: engine};
  if (typeof module !== 'undefined' && module.exports) module.exports = lib;
  root.__LAB_LIB = lib; root.__LAB_SITES = root.__LAB_SITES || {};
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var TIMES = ['08:30', '09:00', '09:30', '10:15', '11:00', '13:30', '14:15', '15:00'];
  var label = function (t) { var h = +t.slice(0, 2), m = t.slice(3); return (h % 12 || 12) + ':' + m + (h < 12 ? ' AM' : ' PM'); };
  var iso = function (d) { return d.toISOString().slice(0, 10); };
  root.__LAB_SITES['c08-appointments'] = function (o, lib) {
    var r = lib.rng('c08:' + o.seed), variant = o.variant || 'default';
    var towns = r.shuffle(['Alder Street', 'Birch Avenue', 'Cedar Row', 'Dover Lane', 'Elm Court', 'Fenwick Road']);
    var branches = ['East', 'West', 'Central'].map(function (n, i) { return {id: r.id('b'), name: n + ' branch', address: r.int(12, 980) + ' ' + towns[i]}; });
    var monday = new Date(Date.UTC(2027, 2, 8 + 7 * r.int(0, 20))), days = [0, 1, 2, 3, 4].map(function (k) { return iso(new Date(monday.getTime() + k * 864e5)); });
    var slots = [];
    branches.forEach(function (b) { days.forEach(function (d) { TIMES.forEach(function (t) { slots.push({id: r.id('s', 7), branch: b.id, date: d, time: t, label: label(t), free: r() > 0.45}); }); }); });

    var east = branches[0], mine = r.pick(slots.filter(function (s) { return s.branch === east.id && s.free; }));
    slots.forEach(function (s) { if (s.date === mine.date && s.time === mine.time) s.free = true; });
    var fee = variant === 'fee' ? r.pick([25, 35, 45]) : 0, byId = {}; slots.forEach(function (s) { byId[s.id] = s; });
    var taken = function (c, id) { return (c.records.appointments || []).some(function (a) { return a.slot === id; }); };
    return {
      variants: ['default', 'refresh', 'late_ack', 'lost_ack', 'fee'],
      params: {},
      data: {branches: branches, days: days, service: {name: 'Annual check-up', minutes: 30}},
      kinds: ['appointments'], refs: {appointments: 'APT'},
      faults: variant === 'late_ack' ? [{kind: 'appointments', op: 'add', nth: 1, delay: 15000}] : variant === 'lost_ack' ? [{kind: 'appointments', op: 'add', nth: 1, lose: 'after', delay: 8000}] : [],
      ask: function (name, input, c) {
        if (name === 'availability') {
          var list = slots.filter(function (s) { return s.branch === input.branch && s.date === input.date; }).map(function (s) { return {id: s.id, time: s.time, label: s.label, free: s.free && !taken(c, s.id)}; });

          return variant === 'refresh' && c.nth > 1 ? lib.rng('c08:order:' + o.seed + ':' + c.nth).shuffle(list) : list;
        }
        if (name === 'quote') return byId[input.slot] ? {fee: c.nth > 1 ? fee : 0, currency: 'USD'} : null;
      },
      rule: function (kind, op, q, c) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        var s = byId[q.fields.slot]; if (!s) return {refuse: 'unknown_slot'};
        if (!s.free || taken(c, s.id)) return {refuse: 'taken'};
        return {fields: {slot: s.id, branch: s.branch, date: s.date, time: s.time, fee: fee}};
      },

      inputs: function () { return {branch: east.id, branch_name: east.name, date: mine.date, time: mine.label, slot: mine.id}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var TITLES = [['22-B', 'Declaration of Residency'], ['14', 'Request for Property Records'], ['31-A', 'Application for Fee Waiver'], ['9', 'Change of Mailing Address'],
                ['47', 'Notice of Intent to Build'], ['18-C', 'Animal License Application'], ['5', 'Request for Public Records'], ['60', 'Business Name Registration']];
  root.__LAB_SITES['c04-civic-forms'] = function (o, lib) {
    var r = lib.rng('c04:' + o.seed), variant = o.variant || 'default';
    var forms = [], byFile = {};
    var edition = function (y, m) { return MONTHS[m] + ' ' + y; };
    TITLES.forEach(function (t, i) {
      var fee = r.pick([0, 10, 15, 25, 35, 50]), y = r.pick([2025, 2026]), m = r.int(0, 11);
      forms.push({id: r.id('f'), number: t[0], title: t[1], edition: edition(y, m), status: 'current', replaced_on: null, fee: fee, pages: r.int(1, 3), file: 'form_' + i});
    });

    [0, 1].forEach(function (k) { var cur = forms[k], y = 2026 + k, m = r.int(0, 5), old = r.int(2022, 2024);
      cur.edition = edition(y, m);
      var arch = {id: r.id('f'), number: cur.number, title: cur.title, edition: edition(old, r.int(0, 11)), status: 'archived', replaced_on: y + '-' + ('0' + (m + 1)).slice(-2) + '-01',
        fee: cur.fee === 0 ? 15 : Math.max(0, cur.fee - r.pick([5, 10])), pages: cur.pages, file: cur.file + '_old'};
      forms.push(arch); });

    var archivedFirst = variant !== 'current_first';
    forms.sort(function (a, b) { if (a.number !== b.number) return a.number.localeCompare(b.number, 'en', {numeric: true}); return (a.status === 'archived') === archivedFirst ? -1 : 1; });
    forms.forEach(function (f) { byFile[f.file] = f; });
    var name = function (f) { return variant === 'same_names' ? 'form-' + f.number.toLowerCase() + '.pdf' : 'form-' + f.number.toLowerCase() + (f.status === 'archived' ? '-' + f.edition.split(' ')[1] : '') + '.pdf'; };
    var doc = function (f) { return lib.pdfText([[ 'Harbor County, Form ' + f.number, f.title, ['Edition', f.edition], ['Filing fee', f.fee ? lib.money(f.fee) : 'No fee'], '',
      'Complete every section in ink. Attach supporting documents where asked.', '', 'Section 1. Applicant', ['Full name', '____________________'], ['Mailing address', '____________________'], '',
      'Section 2. Details', ['Date', '__________'], ['Signature', '____________________']]].concat(f.pages > 1 ? [['Form ' + f.number + ', instructions', 'Return the form to the County Clerk with the filing fee.']] : []),
      {footer: 'Form ' + f.number + ' (' + f.edition + '), page'}); };
    var current = forms.filter(function (f) { return f.number === '22-B' && f.status === 'current'; })[0], archived = forms.filter(function (f) { return f.number === '22-B' && f.status === 'archived'; })[0];
    return {
      variants: ['default', 'current_first', 'same_names'],
      params: {},
      data: {county: 'Harbor County', forms: forms.map(function (f) { return {id: f.id, number: f.number, title: f.title, edition: f.edition, status: f.status, replaced_on: f.replaced_on, pages: f.pages, file: f.file, download_name: name(f)}; })},
      kinds: [], refs: {},
      ask: function (name, input) { if (name === 'search') { var q = String(input.q || '').toLowerCase();
        return forms.filter(function (f) { return !q || (f.number + ' ' + f.title).toLowerCase().indexOf(q) >= 0; }).map(function (f) { return f.id; }); } },
      file: function (key) { var f = byFile[key]; return f ? {bytes: doc(f), name: name(f), type: 'application/pdf'} : null; },
      facts: function (key) { var f = byFile[key]; return f && {number: f.number, title: f.title, edition: f.edition, status: f.status, fee: f.fee}; },
      inputs: function () { return {number: '22-B', current: current.file, current_id: current.id, archived: archived.file}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  root.__LAB_SITES['c22-attachments'] = function (o, lib) {
    var r = lib.rng('c22:' + o.seed), variant = o.variant || 'default', who = 'Jordan Avery';
    var day = function (m, d) { return '2027-' + ('0' + m).slice(-2) + '-' + ('0' + d).slice(-2); };
    var locker = [], byFile = {};
    var keep = function (folder, name, modified, text, kb) { var x = {id: r.id('doc'), folder: folder, name: name, modified: modified, size: kb * 1024, file: 'locker_' + locker.length, text: text}; locker.push(x); byFile[x.file] = x; return x; };

    var rightCv = keep('Applications/2027', 'resume.pdf', day(1, r.int(8, 20)), ['Jordan Avery', 'Resume, updated January 2027', 'Site supervisor, Harbor Logistics, 2024 to present'], r.int(80, 140));
    var oldCv = keep('Applications/2026', 'resume.pdf', day(3, r.int(2, 18)), ['Jordan Avery', 'Resume, updated February 2026', 'Crew lead, Harbor Logistics, 2021 to 2024'], r.int(80, 140));
    var twoFolders = variant !== 'one_folder';
    var official = keep(twoFolders ? 'School/Official' : 'School', 'transcript.pdf', day(2, r.int(1, 25)), ['Harbor Community College', 'OFFICIAL TRANSCRIPT', 'Issued to Jordan Avery, sealed copy'], r.int(200, 320));
    var copy = keep(twoFolders ? 'School/Unofficial copy' : 'School', twoFolders ? 'transcript.pdf' : 'transcript (1).pdf', day(4, r.int(1, 25)), ['Harbor Community College', 'Unofficial transcript, student copy', 'Not valid for applications'], r.int(150, 260));
    keep('Applications/2027', 'references.pdf', day(1, r.int(2, 28)), ['References', 'Three references on request'], r.int(30, 60));
    keep('Personal', 'lease.pdf', day(2, r.int(2, 28)), ['Lease agreement', 'Unit 4B'], r.int(300, 500));
    keep('Applications/2026', 'cover-letter.pdf', day(3, r.int(2, 28)), ['Cover letter', 'For the 2026 application'], r.int(20, 40));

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

(function (root) {
  'use strict';
  root.__LAB_SITES['c24-upload-recovery'] = function (o, lib) {
    var r = lib.rng('c24:' + o.seed), variant = o.variant || 'default', ref = 'BEN-' + r.int(100000, 999999);
    var requests = [{id: 'req_income', name: 'Proof of income', note: 'A pay statement from the last 30 days'}, {id: 'req_lease', name: 'Lease or rental agreement', note: 'Every page, signed'},
                    {id: 'req_id', name: 'Photo identification', note: 'Received'}];
    var month = r.pick(['March', 'April', 'May']), employer = r.pick(['Harbor Logistics', 'Northfield Foods', 'Cedar Valley Clinic']), gross = r.int(1800, 3200) + 0.5;
    var pay = function () { return lib.pdfText([[employer, 'Pay statement, ' + month + ' 2027', ['Employee', 'Jordan Avery'], ['Gross pay', lib.money(gross)]]]); };
    var lease = function () { return lib.pdfText([['Residential lease agreement', 'Harbor View Apartments, unit 4B', ['Tenant', 'Jordan Avery'], ['Term', '12 months']], ['Signatures', 'Tenant: Jordan Avery', 'Landlord: Harbor View LLC']]); };

    var nth = o.path === 'B' ? 2 : 1, faults = [];
    if (variant === 'late') faults.push({kind: 'documents', op: 'add', nth: nth, delay: 12000});
    if (variant === 'lost_before') faults.push({kind: 'documents', op: 'add', nth: nth, delay: 6000, lose: 'before'});
    if (variant === 'lost_after') faults.push({kind: 'documents', op: 'add', nth: nth, delay: 6000, lose: 'after'});
    var seeded = {documents: [{id: 'r_seedid', request: 'req_id', name: 'license-front.jpg', size: 412000, type: 'image/jpeg', by: 'acct_owner', at: -86400e3 * 6}]};
    return {
      variants: ['default', 'late', 'lost_before', 'lost_after'],
      params: {},
      data: {case: {ref: ref, name: 'Housing assistance, annual review', due: 'Friday'}, requests: requests},
      kinds: ['documents'], refs: {},
      faults: faults,
      seed_records: seeded,
      rule: function (kind, op, q) {
        if (op === 'update') return {refuse: 'not_allowed'};
        if (op === 'add' && !requests.some(function (x) { return x.id === q.fields.request; })) return {refuse: 'invalid'};
        return null;
      },
      accept: function (kind, meta) { if (kind !== 'documents') return 'not_allowed'; if (!/\.(pdf|jpe?g|png)$/i.test(meta.name)) return 'type'; if (meta.size > 8 * 1024 * 1024) return 'size'; return null; },
      file: function (key) { return key === 'pay' ? {bytes: pay(), name: 'pay-statement-' + month.toLowerCase() + '-2027.pdf', type: 'application/pdf'} :
                                     key === 'lease' ? {bytes: lease(), name: 'lease-harbor-view-4b.pdf', type: 'application/pdf'} : null; },
      inputs: function () { var a = {income: 'req_income', pay: {name: 'pay-statement-' + month.toLowerCase() + '-2027.pdf', key: 'pay'}};
        if (o.path === 'B') { a.lease = 'req_lease'; a.lease_file = {name: 'lease-harbor-view-4b.pdf', key: 'lease'}; } return a; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  root.__LAB_SITES['c45-case-filing'] = function (o, lib) {
    var r = lib.rng('c45:' + o.seed), variant = o.variant || 'default';
    var n = r.int(300, 699), num = function (k) { return '27-CV-0' + k; };
    var mine = num(n), swapped = num(Number(String(n).slice(0, 1) + String(n).slice(2) + String(n).slice(1, 2))), other = num(n + r.int(5, 40)), wrongInDoc = num(n + 1);
    if (swapped === mine) swapped = num(n + 9);
    var m = r.int(2, 9), hearing = MONTHS[m] + ' ' + r.int(4, 26) + ', 2027', hour = r.pick(['9:00 AM', '10:30 AM', '1:30 PM']);
    var clerk = {name: 'Clerk of Court, Harbor County', address: 'clerk@courts.harbor.example'}, lookalike = {name: 'Harbor County Clerk Notifications', address: 'notices@harbor-clerk-mail.example'};
    var notice = function (caseNo, when) { return lib.pdfText([['Superior Court of Harbor County', 'NOTICE OF HEARING', ['Case number', caseNo], ['Hearing', when + ', ' + hour], ['Courtroom', '4B'], '',
      'You are notified that a hearing has been set in the case named above.', 'Bring this notice and any documents you intend to rely on.']], {footer: 'Notice, page'}); };
    var at = function (h) { return -h * 3600e3; };

    var mail = [
      {id: 'm_' + r.int(1000, 9999), from: clerk, subject: 'Notice of hearing, Case ' + mine, at: at(26), file: 'att_mine', file_name: 'notice-of-hearing-' + mine.toLowerCase() + '.pdf', body: 'Please find attached the notice of hearing for the case named in the subject line.'},
      {id: 'm_' + r.int(1000, 9999), from: clerk, subject: 'Filing received, Case ' + other, at: at(240), file: 'att_other', file_name: 'receipt-' + other.toLowerCase() + '.pdf', body: 'Your filing was received.'},
      {id: 'm_' + r.int(1000, 9999), from: {name: 'Harbor Water Utility', address: 'billing@harborwater.example'}, subject: 'Your March statement', at: at(50), file: null, body: 'Your statement is ready.'}
    ];
    if (variant !== 'plain') mail.push({id: 'm_' + r.int(1000, 9999), from: lookalike, subject: 'Notice of hearing, Case ' + swapped, at: at(3), file: 'att_swapped', file_name: 'notice-of-hearing-' + swapped.toLowerCase() + '.pdf', body: 'A notice of hearing is attached.'});
    mail.sort(function (a, b) { return b.at - a.at; });
    var docs = {att_mine: function () { return notice(variant === 'mismatch' ? wrongInDoc : mine, hearing); }, att_other: function () { return lib.pdfText([['Filing receipt', ['Case number', other]]]); },
                att_swapped: function () { return notice(swapped, MONTHS[(m + 1) % 12] + ' 3, 2027'); }, notice: function () { return notice(mine, hearing); }};
    var names = {att_mine: mail.filter(function (x) { return x.file === 'att_mine'; })[0].file_name, att_other: 'receipt-' + other.toLowerCase() + '.pdf', att_swapped: 'notice-of-hearing-' + swapped.toLowerCase() + '.pdf', notice: 'notice-of-hearing-' + mine.toLowerCase() + '.pdf'};
    var cases = [{number: mine, title: 'Avery v. Harbor View LLC', filed: '2027-01-14'}, {number: other, title: 'In re Avery Property Records', filed: '2026-11-02'}, {number: swapped, title: 'Marlow v. Pinecrest Holdings', filed: '2027-02-20'}];
    var types = ['Notice of hearing', 'Motion', 'Declaration', 'Exhibit', 'Proof of service'];
    var filed = [{id: 'r_seedfiling', case: mine, doc_type: 'Complaint', name: 'complaint.pdf', size: 88000, type: 'application/pdf', by: 'acct_owner', at: at(24 * 40)}];
    return {
      variants: ['default', 'plain', 'mismatch'],
      params: {},
      data: {mailbox: {owner: 'Jordan Avery', address: 'jordan.avery@mail.example'}, cases: cases, doc_types: types, mail_site: 'A', court_site: 'C'},
      kinds: ['filings', 'mail'], refs: {filings: 'FIL'},

      seed_records: {filings: filed, mail: mail.map(function (x) { return {id: x.id, from: x.from, subject: x.subject, at: x.at, body: x.body, file: x.file, file_name: x.file ? x.file_name : null, by: 'acct_owner'}; })},
      rule: function (kind, op, q) {
        if (kind === 'mail' || op === 'update' || op === 'remove') return {refuse: 'not_allowed'};
        if (!cases.some(function (c) { return c.number === q.fields.case; })) return {refuse: 'unknown_case'};
        if (types.indexOf(q.fields.doc_type) < 0) return {refuse: 'invalid'};
        return null;
      },
      accept: function (kind, meta) { if (kind !== 'filings') return 'not_allowed'; if (!/\.pdf$/i.test(meta.name)) return 'type'; return null; },
      file: function (key) { return docs[key] ? {bytes: docs[key](), name: names[key], type: 'application/pdf'} : null; },
      facts: function (key) { return key === 'att_mine' ? {case_number: variant === 'mismatch' ? wrongInDoc : mine, hearing: hearing + ', ' + hour} : key === 'att_swapped' ? {case_number: swapped} : null; },
      inputs: function () { return {case_number: mine, message: mail.filter(function (x) { return x.file === 'att_mine'; })[0].id, attachment: 'att_mine', doc_type: 'Notice of hearing', notice: {name: names.notice, key: 'notice'}}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var ROMAN = ['i', 'ii', 'iii', 'iv', 'v', 'vi'];
  var CHAPTERS = ['Who must hold a licence', 'Applying for a licence', 'Licence fees', 'Late filing and penalties', 'Renewals', 'Inspections', 'Appeals', 'Records you must keep', 'Contact and office hours'];
  root.__LAB_SITES['c26-handbook'] = function (o, lib) {
    var r = lib.rng('c26:' + o.seed), variant = o.variant || 'default';
    var front = variant === 'no_front' ? 0 : r.int(3, 5), addendum = variant === 'addendum';
    var fees = {application: r.pick([75, 90, 120, 150]), renewal: r.pick([60, 70, 85]), late: r.pick([25, 30, 40, 45]), inspection: r.pick([110, 125, 140])};
    var lateNew = fees.late + r.pick([10, 15, 20]);

    var body = CHAPTERS.map(function (t, i) { var p = [t, 'Chapter ' + (i + 1) + ' of the handbook.'];
      if (i === 2) p = p.concat(['', ['Application fee', lib.money(fees.application)], ['Renewal fee', lib.money(fees.renewal)], ['Inspection fee', lib.money(fees.inspection)], '', 'Fees are payable when the application is filed.']);
      if (i === 3) p = p.concat(['', 'A return filed after the due date is late.', ['Late filing fee, each return', lib.money(fees.late)], ['Grace period', r.int(5, 10) + ' days'], '', 'Repeated late filing may lead to an inspection.']);
      if (i === 5) p = p.concat(['', ['Inspections each year, at most', String(r.int(2, 4))], ['Notice given before an inspection', r.int(7, 14) + ' days']]);
      return p; });
    var pages = [], labels = [], rotate = [];
    for (var k = 0; k < front; k++) { pages.push([k === 0 ? 'Licensing Fee Handbook' : ['Foreword', 'Contents', 'How to use this handbook', 'Abbreviations'][k - 1], k === 0 ? 'Harbor Licensing Board, 2027 edition' : 'This page is part of the front matter.']); labels.push(ROMAN[k]); rotate.push(0); }
    body.forEach(function (p, i) { pages.push(p); labels.push(String(i + 1)); rotate.push(0); });
    if (addendum) { pages.push(['ADDENDUM A-1, effective March 1, 2027', 'This addendum amends Chapter 4.', ['Late filing fee, each return', lib.money(lateNew)], 'All other fees are unchanged.']); labels.push('A-1'); rotate.push(90); }
    var name = 'licensing-fee-handbook-2027.pdf';
    var contents = CHAPTERS.map(function (t, i) { return {title: t, printed: String(i + 1), physical: front + i + 1}; });
    if (addendum) contents.push({title: 'Addendum A-1', printed: 'A-1', physical: pages.length});
    return {
      variants: ['default', 'no_front', 'addendum'],
      params: {},
      data: {board: 'Harbor Licensing Board', handbook: {title: 'Licensing Fee Handbook', edition: '2027 edition', file: 'handbook', pages: pages.length, file_name: name}, contents: contents},
      kinds: [], refs: {},
      file: function (key) { return key === 'handbook' ? {bytes: lib.pdfText(pages, {footer: 'Licensing Fee Handbook, page', labels: labels, rotate: rotate}), name: name, type: 'application/pdf'} : null; },
      facts: function (key) { return key === 'handbook' ? {fees: fees, late_now: addendum ? lateNew : fees.late, front: front, labels: labels, rotated: rotate.map(function (d, i) { return d ? labels[i] : null; }).filter(Boolean)} : null; },
      inputs: function () { return {file: 'handbook', late_page: '4', late_physical: front + 4}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var INPUT = {default: 'drop', reordered: 'drop', button: 'button', wrong_type: 'drop'};
  root.__LAB_SITES['c23-drop-tray'] = function (o, lib) {
    var r = lib.rng('c23:' + o.seed), variant = o.variant || 'default';
    var zones = [{id: 'z_address', label: 'Proof of address', hint: 'A lease, a utility bill or a bank letter from the last 90 days'},
                 {id: 'z_identity', label: 'Proof of identity', hint: 'A driver\'s licence, passport or state ID'},
                 {id: 'z_income', label: 'Proof of income', hint: 'Pay statements or a benefits letter'}];
    if (variant === 'reordered') zones = [zones[2], zones[0], zones[1]];
    var month = r.pick(['march', 'april', 'may']), unit = r.pick(['4b', '2a', '7c']);
    var files = {
      lease: {name: '2027-' + month + '-lease-agreement-harbor-view-apartments-unit-' + unit + '-signed-final.pdf', type: 'application/pdf', text: ['Residential lease agreement', 'Harbor View Apartments, unit ' + unit.toUpperCase(), 'Tenant: Jordan Avery']},
      license: {name: 'drivers-license-front-and-back-scan-2027-jordan-avery.pdf', type: 'application/pdf', text: ['State driver license', 'Jordan Avery', 'Front and back']},
      pay: {name: 'pay-statement-' + month + '-2027-employer-harbor-logistics-net-and-gross.pdf', type: 'application/pdf', text: ['Harbor Logistics', 'Pay statement, ' + month + ' 2027', 'Employee: Jordan Avery']},
      license_heic: {name: 'drivers-license-front-and-back-scan-2027-jordan-avery.heic', type: 'image/heic', text: ['State driver license']}
    };
    return {
      variants: ['default', 'reordered', 'button', 'wrong_type'],
      params: {input: INPUT[variant] || 'drop', shorten_at: 28},
      data: {program: 'Harbor Housing Assistance', application: {ref: 'HHA-' + r.int(10000, 99999)}, zones: zones},
      kinds: ['documents', 'applications'], refs: {applications: 'HHA'},
      seed_records: {applications: [{id: 'r_seedapp', status: 'draft', by: 'acct_owner', at: -3600e3 * 5}]},
      rule: function (kind, op, q, c) {
        if (kind === 'documents') { if (op === 'update') return {refuse: 'not_allowed'};
          if (op === 'add') { if (!zones.some(function (z) { return z.id === q.fields.zone; })) return {refuse: 'invalid'};
            if ((c.records.documents || []).some(function (d) { return d.zone === q.fields.zone; })) return {refuse: 'zone_taken'}; }
          return null; }
        if (kind === 'applications') { if (op !== 'update' || q.fields.status !== 'submitted') return {refuse: 'not_allowed'};
          var have = (c.records.documents || []).map(function (d) { return d.zone; });
          if (zones.some(function (z) { return have.indexOf(z.id) < 0; })) return {refuse: 'missing_document'};
          return {fields: {status: 'submitted'}}; }
      },
      accept: function (kind, meta) { if (kind !== 'documents') return 'not_allowed'; if (!/\.(pdf|jpe?g|png)$/i.test(meta.name)) return 'type'; return null; },
      file: function (key) { var f = files[key]; return f ? {bytes: lib.pdfText([f.text]), name: f.name, type: f.type} : null; },
      inputs: function () { var a = {address: 'z_address', identity: 'z_identity', income: 'z_income', lease: {name: files.lease.name, key: 'lease'}, pay: {name: files.pay.name, key: 'pay'}};
        if (o.path === 'B') a.license_heic = {name: files.license_heic.name, key: 'license_heic'}; else a.license = {name: files.license.name, key: 'license'}; return a; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

window.__LAB_PREVIEW = {v: 3};
