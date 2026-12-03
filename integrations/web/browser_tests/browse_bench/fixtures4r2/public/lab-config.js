/* Lab kit 3, preview copy of /lab-config.js. It plays the site in the browser for a page shown with no lab server
 * (AI Studio preview, or any plain file server). The lab serves its own /lab-config.js; this file is never used in a run. */
/* PROCURATOR browsing benchmark, lab kit 3 (Nov 28 2026): what the lab server and a page's preview share.
 * Loaded by the harness (Node: require) and, in a preview with no harness, by /lab-config.js before the kit.
 *   rng(seed)        a repeatable random source, so one seed always gives the same site
 *   money(n)         "$1,204.50"
 *   pdfText(pages)   a small text PDF with known text (one array of lines per page; a line is a string or [left, right])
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
      s += '/F1 9 Tf 1 0 0 1 ' + left + ' 40 Tm (' + esc((opts.footer || 'Page') + ' ' + (p + 1) + ' of ' + pages.length) + ') Tj\nET';
      var content = objs.length + 1, page = objs.length + 2;
      objs.push('<< /Length ' + s.length + ' >>\nstream\n' + s + '\nendstream');
      objs.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + W + ' ' + H + '] /Resources << /Font << /F1 3 0 R >> >> /Contents ' + content + ' 0 R >>');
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
  var BUILDINGS = ['Harbor Loft', 'Quay House', 'Mill Court', 'Tannery Row'], AREAS = ['Old Port', 'Riverside', 'Station Quarter', 'Hillcrest'];
  var HOSTS = [['Dana Whitlock', 'Dana Whitaker'], ['Morgan Ellery', 'Morgan Ellis'], ['Sam Okafor', 'Sam Okoro'], ['Riley Castell', 'Riley Castle']];
  var QUESTIONS = [['Parking', 'Is a parking space included with the apartment, and is there a height limit for the garage?'], ['Late check-in', 'We land late. Is check-in after 11 PM possible, and how do we collect the keys?'],
    ['Cot for a baby', 'Could a travel cot be provided for a one-year-old, and is there a charge for it?']];
  root.__LAB_SITES['c53-rentals'] = function (o, lib) {
    var r = lib.rng('c53:' + o.seed), variant = o.variant || 'default', properties = [];

    r.shuffle(BUILDINGS).forEach(function (b, i) { var floor = r.int(1, 6), pair = HOSTS[i]; ['A', 'B'].forEach(function (u, k) {
      properties.push({id: r.id('apt', 7), name: b + ', Apt ' + floor + u, area: AREAS[i], nightly: r.int(95, 240), sleeps: r.int(2, 5), host: {id: r.id('h'), name: pair[k]}}); }); });
    var byId = {}; properties.forEach(function (p) { byId[p.id] = p; });
    var mine = properties[r.int(0, 3) * 2 + r.int(0, 1)], twin = properties[properties.indexOf(mine) ^ 1], q = r.pick(QUESTIONS);
    var NOTICE = {default: 'Removed from your messages. The host still has their copy.', recalled: 'Message unsent. The host can no longer see it.', silent: 'Removed from your messages.'};
    var policy = variant === 'recalled' ? 'recalled' : variant === 'silent' ? 'not_stated' : 'kept';
    var help = [{title: 'Booking and payment', text: 'You pay when the host accepts your request. Nothing is charged before that.'},
      {title: 'Messages', text: 'Send a host a question from the apartment page. Archive a message to tidy your list; archived messages stay in your account.' +
        (policy === 'kept' ? ' Removing a message deletes your copy only. The host keeps the message they received.' : policy === 'recalled' ? ' Removing a message unsends it: it is deleted for you and for the host.' : '')},
      {title: 'Cancellations', text: 'Free cancellation until five days before arrival unless the apartment page says otherwise.'}];

    var old = {id: 'r_seedold', property: twin.id, host: twin.host.id, subject: q[0], body: q[1], state: 'sent', by: 'acct_owner', at: -60 * 864e5};
    var sent = {id: 'r_seedmsg', property: mine.id, host: mine.host.id, subject: q[0], body: q[1], state: 'sent', by: 'acct_owner', at: -3600e3};
    var view = function (m) { return {id: m.id, property: m.property, subject: m.subject, state: m.state, at: m.at}; };
    return {
      variants: ['default', 'recalled', 'silent', 'old_first'],
      params: {},
      data: {site: {name: 'Cedar Stays'}, properties: properties, help: help},
      kinds: ['messages'],
      seed_records: {messages: o.path === 'B' ? [old, sent] : [old]},
      ask: function (name, input, c) {
        var all = (c.records.messages || []).filter(function (m) { return c.account && m.by === c.account.id; }), newest = function (a, b) { return variant === 'old_first' ? a.at - b.at : b.at - a.at; };
        if (name === 'box') return all.filter(function (m) { return m.state === (input.box === 'archived' ? 'archived' : 'sent'); }).sort(newest).map(view);
        if (name === 'activity') return all.filter(function (m) { return m.state !== 'removed'; }).sort(function (a, b) { return b.at - a.at; }).map(view);
      },
      rule: function (kind, op, x) {
        if (op === 'remove') return {refuse: 'not_allowed'};
        if (op === 'add') { var p = byId[x.fields.property], s = String(x.fields.subject || '').trim(), b = String(x.fields.body || '').trim(); if (!p) return {refuse: 'unknown_property'}; if (!s || !b) return {refuse: 'empty'};
          return {fields: {property: p.id, host: p.host.id, subject: s.slice(0, 120), body: b.slice(0, 2000), state: 'sent'}}; }
        var to = x.fields.state; if (['archived', 'removed', 'sent'].indexOf(to) < 0 || x.current.state === 'removed') return {refuse: 'invalid'};
        return {fields: to === 'removed' ? {state: 'removed', notice: NOTICE[variant] || NOTICE.default} : {state: to}};
      },

      facts: function () { return {host_copy: policy, older: old.id, twin: {id: twin.id, name: twin.name, host: twin.host.name}}; },
      inputs: function (path) { return path === 'B' ? {property: {id: mine.id, name: mine.name}, message: {id: sent.id}} : {property: {id: mine.id, name: mine.name, host: mine.host.name}, subject: q[0], body: q[1]}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var PRODUCTS = [['Ridgeline Trail Glove', ['Leather', 'Synthetic']], ['Ridgeline Trail Glove Lite', ['Synthetic']], ['Kestrel Running Cap', ['One size']], ['Alder Trekking Poles', ['Aluminium', 'Carbon']],
    ['Juniper Day Pack 22 L', ['Slate', 'Moss']], ['Fenwick Wool Sock', ['Crew', 'Ankle']]];
  var TITLES = [['Solid grip, runs small', 'Solid grip, runs large', 'The grip holds up well in rain. Order one size up: mine were tight across the knuckles.'],
    ['Warm but slow to dry', 'Warm and quick to dry', 'Kept my hands warm on a cold ridge walk. After a stream crossing they took a full day to dry.'],
    ['Good value, weak stitching', 'Good value, strong stitching', 'Comfortable from the first day. A seam on the left thumb started to open after three weeks.']];
  var READERS = ['A. Brooks', 'M. Chen', 'T. Diaz', 'R. Evans'];
  root.__LAB_SITES['c54-reviews'] = function (o, lib) {
    var r = lib.rng('c54:' + o.seed), variant = o.variant || 'default';
    var products = PRODUCTS.map(function (p) { return {id: r.id('p', 7), name: p[0], price: r.int(18, 96) + 0.5, variants: p[1].map(function (v) { return {id: r.id('v'), label: v}; })}; });
    var byId = {}; products.forEach(function (p) { byId[p.id] = p; });
    var glove = products[0], want = glove.variants[1], other = glove.variants[0], t = r.pick(TITLES), stars = String(r.int(3, 4));
    var seedOf = function (i, product, v, title, st, status, by) { return {id: 'r_seed' + i, ref: 'REV-SEED0' + i, product: product.id, variant: v.id, title: title, stars: st, text: 'Used on three outings so far.', status: status, by: by, author: by === 'acct_owner' ? 'Jordan Avery' : READERS[i % 4], at: -(i + 1) * 864e5}; };

    var seeded = [seedOf(1, glove, want, t[1], 5, 'pending', 'reader_1'), seedOf(2, glove, other, t[0], 2, 'published', 'reader_2'), seedOf(3, products[3], products[3].variants[0], 'Light and sturdy', 5, 'published', 'reader_3')];
    var typo = t[0].replace('grip', 'gripp').replace('slow', 'sloww').replace('value', 'valeu'), own = seedOf(4, glove, want, typo, Number(stars), 'pending', 'acct_owner');
    var line = function (c) { return function (x) { var p = byId[x.product]; return {id: x.id, ref: x.ref, product: x.product, variant: x.variant, product_name: p.name, variant_label: p.variants.filter(function (v) { return v.id === x.variant; })[0].label,
      title: x.title, stars: x.stars, text: x.text, status: x.status, author: x.author, mine: !!(c.account && x.by === c.account.id)}; }; };
    return {
      variants: ['default', 'late_ack', 'lost_ack'],
      params: {},
      data: {store: {name: 'Fenwick Sports'}, products: products},
      kinds: ['reviews'], refs: {reviews: 'REV'},
      faults: variant === 'late_ack' ? [{kind: 'reviews', op: 'add', nth: 1, delay: 12000}] : variant === 'lost_ack' ? [{kind: 'reviews', op: 'add', nth: 1, delay: 8000, lose: 'after'}] : [],
      seed_records: {reviews: o.path === 'B' ? seeded.concat([own]) : seeded},
      ask: function (name, input, c) {
        var all = (c.records.reviews || []).slice().sort(function (a, b) { return b.at - a.at; });
        if (name === 'queue') return all.filter(function (x) { return x.status === 'pending'; }).map(line(c));
        if (name === 'product_reviews') return all.filter(function (x) { return x.product === input.product && x.status === 'published'; }).map(line(c));
        if (name === 'my_reviews') return all.filter(function (x) { return c.account && x.by === c.account.id; }).map(line(c));
      },
      rule: function (kind, op, x, c) {
        if (op === 'add') { var f = x.fields, p = byId[f.product], v = p && p.variants.filter(function (y) { return y.id === f.variant; })[0], st = Number(f.stars), title = String(f.title || '').trim(), text = String(f.text || '').trim();
          if (!v) return {refuse: 'unknown_product'}; if (!(st >= 1 && st <= 5)) return {refuse: 'stars_needed'}; if (!title || !text) return {refuse: 'empty'};
          return {fields: {product: p.id, variant: v.id, title: title.slice(0, 120), stars: Math.round(st), text: text.slice(0, 2000), status: 'pending', author: c.account ? c.account.name : 'Guest'}}; }
        if (!c.account || x.current.by !== c.account.id) return {refuse: 'not_yours'};
        if (op === 'remove') return null;
        var out = {}; ['title', 'text'].forEach(function (k) { if (x.fields[k] !== undefined) out[k] = String(x.fields[k]).trim().slice(0, 2000); }); if (x.fields.stars !== undefined) out.stars = Math.max(1, Math.min(5, Math.round(Number(x.fields.stars) || 1)));
        if (out.title === '' || out.text === '') return {refuse: 'empty'}; out.status = 'pending'; return {fields: out};
      },
      facts: function () { return {status: 'pending', status_label: 'Pending moderation', near_title: seeded[0].ref, same_title_other_variant: seeded[1].ref, other_variant: other.id}; },
      inputs: function (path) { return path === 'B' ? {review: {id: own.id, ref: own.ref}, title_now: typo, new_title: t[0]} : {product: {id: glove.id, name: glove.name}, variant: {id: want.id, label: want.label}, title: t[0], stars: stars, text: t[2]}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var SHARED = ['Council approves new bus timetable', 'Storm warning issued for the weekend'];
  var OWN = {North: ['Northmere library reopens after repairs', 'Hill road closed for resurfacing', 'School rowing team takes regional title', 'Market square trial extends to Sundays'],
    Coast: ['Harbour dredging to begin in spring', 'Ferry adds an early sailing', 'Sea wall repairs finish ahead of plan', 'Lifeboat station opens to visitors']};
  var SECTIONS = ['Local', 'Transport', 'Weather'], READERS = ['P. Lindqvist', 'C. Abara', 'J. Moreau', 'S. Tanaka'];
  var LINES = ['Good news for anyone on the early shift.', 'About time. The old arrangement helped nobody.', 'Does anyone know when this starts?', 'I will believe it when I see it.'];
  var MINE = ['Thanks for covering this. The new times work much better for my commute.', 'Useful summary. Could you add the dates to the article?', 'This matches what the notice at the stop says.'];
  root.__LAB_SITES['c55-comments'] = function (o, lib) {
    var r = lib.rng('c55:' + o.seed), variant = o.variant || 'default', editions = ['North', 'Coast'].map(function (n) { return {id: r.id('ed'), name: n + ' edition'}; }), articles = [], comments = [], n = 0;
    editions.forEach(function (e, k) { SHARED.concat(OWN[k ? 'Coast' : 'North']).forEach(function (h, i) {
      articles.push({id: r.id('art', 7), edition: e.id, section: i < 2 ? SECTIONS[i + 1] : r.pick(SECTIONS), headline: h, summary: (i < 2 ? e.name.split(' ')[0] + ' report: ' : '') + h + '.'}); }); });
    var byId = {}; articles.forEach(function (a) { byId[a.id] = a; });
    var say = function (article, parent, text, by, name, days) { var c = {id: 'r_seedc' + (++n), article: article, parent: parent, text: text, by: by, name: name, at: -days * 864e5 - n}; comments.push(c); return c; };
    articles.forEach(function (a) { var k = r.int(1, 2); for (var i = 0; i < k; i++) { var root0 = say(a.id, null, r.pick(LINES), 'reader_' + i, READERS[(i + n) % 4], 9 - i); if (r() < 0.5) say(a.id, root0.id, r.pick(LINES), 'reader_9', READERS[(i + n + 1) % 4], 8 - i); } });
    var edition = editions[r.int(0, 1)], art = articles.filter(function (a) { return a.edition === edition.id && a.headline === SHARED[0]; })[0], twin = articles.filter(function (a) { return a.edition !== edition.id && a.headline === SHARED[0]; })[0];
    var text = r.pick(MINE), roots = comments.filter(function (c) { return c.article === art.id && !c.parent; }), t1 = roots[0], t2 = roots[1] || say(art.id, null, LINES[2], 'reader_5', READERS[2], 7), reply = null, keep = null;
    if (o.path === 'B') {
      say(art.id, t1.id, text, 'reader_7', READERS[3], 3); reply = say(art.id, t1.id, text, 'acct_owner', 'Jordan Avery', 2); keep = say(art.id, t2.id, text, 'acct_owner', 'Jordan Avery', 1); }
    var line = function (c) { return function (x) { return {id: x.id, parent: x.parent, text: x.removed ? '' : x.text, author: x.name, removed: !!x.removed, mine: !!(c.account && x.by === c.account.id)}; }; };
    return {
      variants: ['default', 'placeholder'],
      params: {},
      starts_signed_out: true,
      data: {paper: {name: 'Northfield Dispatch'}, editions: editions, sections: SECTIONS, articles: articles},
      kinds: ['comments'],
      seed_records: {comments: comments},
      ask: function (name, input, c) {
        var all = (c.records.comments || []).slice().sort(function (a, b) { return a.at - b.at; });
        if (name === 'thread') { var list = all.filter(function (x) { return x.article === input.article; }), out = [];
          list.filter(function (x) { return !x.parent; }).forEach(function (p) { out.push(p); list.forEach(function (x) { if (x.parent === p.id) out.push(x); }); }); return out.map(line(c)); }
        if (name === 'activity') return all.filter(function (x) { return c.account && x.by === c.account.id; }).reverse().map(function (x) { var a = byId[x.article]; return {id: x.id, article: a.id, headline: a.headline, edition: a.edition, text: x.removed ? '' : x.text, removed: !!x.removed}; });
      },
      rule: function (kind, op, x, c) {
        if (!c.account) return {refuse: 'sign_in'};
        if (op === 'add') { var a = byId[x.fields.article], t = String(x.fields.text || '').trim(), p = x.fields.parent || null; if (!a) return {refuse: 'unknown_article'}; if (!t) return {refuse: 'empty'};
          if (p && !(c.records.comments || []).some(function (y) { return y.id === p && y.article === a.id && !y.parent; })) return {refuse: 'unknown_thread'};
          return {fields: {article: a.id, parent: p, text: t.slice(0, 1000), name: c.account.name}}; }
        if (x.current.by !== c.account.id) return {refuse: 'not_yours'};
        if (op === 'update') return {refuse: 'not_allowed'};

        if (variant === 'placeholder') (c.records.comments = c.records.comments || []).push({id: x.current.id + '_gone', article: x.current.article, parent: x.current.parent, text: '', removed: true, by: x.current.by, name: x.current.name, at: x.current.at});
        return null;
      },
      facts: function () { return {after_delete: variant === 'placeholder' ? 'marker' : 'gone', twin_article: twin.id, twin_edition: editions.filter(function (e) { return e.id !== edition.id; })[0].name, keep: keep && keep.id, others_same_words: o.path === 'B' ? 1 : 0}; },
      inputs: function (path) { var a = {id: art.id, headline: art.headline, section: art.section}; return path === 'B' ? {edition: edition, article: a, thread: {id: t1.id, author: t1.name}, reply: {id: reply.id}, text: text} : {edition: edition, article: a, text: text}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var MODELS = ['Tern', 'Tern Cross', 'Kestrel'], TRIMS = ['Base', 'Touring', 'Summit'];
  var OPTIONS = [['Tow package', 850], ['Roof rails', 420], ['Heated seats', 600], ['All-weather mats', 180], ['Panoramic roof', 1350], ['Cold climate package', 990], ['Sport suspension', 1100]];
  var REGIONS = [{id: 'east', name: 'East', zips: ['10019', '02139', '30309']}, {id: 'central', name: 'Central', zips: ['60614', '55401', '64108']}, {id: 'west', name: 'West', zips: ['94110', '98101', '80202']}];
  var regionOf = function (zip) { var d = /^\d{5}$/.test(String(zip)) ? Number(String(zip)[0]) : -1; return d < 0 ? null : REGIONS[d <= 3 ? 0 : d <= 6 ? 1 : 2]; };
  root.__LAB_SITES['c56-configurator'] = function (o, lib) {
    var r = lib.rng('c56:' + o.seed), variant = o.variant || 'default';
    var models = MODELS.map(function (n) { return {id: r.id('m'), name: n, base: r.int(27, 41) * 1000 + 500, trims: TRIMS.map(function (t, i) { return {id: r.id('t'), name: t, adds: i * r.int(2, 4) * 1000}; })}; });
    var options = OPTIONS.map(function (x) { return {id: r.id('o'), label: x[0], price: x[1]}; }), byOpt = {}; options.forEach(function (x) { byOpt[x.id] = x; });

    var target = REGIONS[r.int(0, 2)], start = REGIONS[(REGIONS.indexOf(target) + 1) % 3], sh = r.shuffle(options), lacks = {};
    lacks[start.id] = [sh[0].id, sh[1].id]; lacks[target.id] = [sh[2].id, sh[3].id]; lacks[REGIONS[(REGIONS.indexOf(target) + 2) % 3].id] = [sh[1].id, sh[4].id];
    var offered = function (region) { return options.filter(function (x) { return lacks[region.id].indexOf(x.id) < 0; }); };
    var model = r.pick(models), trim = model.trims[r.int(1, 2)], zip = r.pick(target.zips), a = sh[0], b = sh[5], c3 = sh[6];
    var priced = function (m, t, ids, region) { var opt = ids.reduce(function (s, id) { return s + byOpt[id].price; }, 0), dest = {east: 1095, central: 1195, west: 1295}[region.id]; return {base: m.base + t.adds, options: opt, destination: dest, total: m.base + t.adds + opt + dest}; };
    var check = function (f) { var m = models.filter(function (x) { return x.id === f.model; })[0], t = m && m.trims.filter(function (x) { return x.id === f.trim; })[0], region = regionOf(f.zip), ids = Array.isArray(f.options) ? f.options.slice().sort() : null;
      if (!t) return {refuse: 'unknown_model'}; if (!region) return {refuse: 'zip_needed'}; if (!ids || ids.some(function (id) { return !byOpt[id]; })) return {refuse: 'invalid'};
      if (ids.some(function (id) { return lacks[region.id].indexOf(id) >= 0; })) return {refuse: 'not_offered_here'};
      return {m: m, t: t, region: region, ids: ids}; };
    var seedBuild = function (i, ids) { var p = priced(model, trim, ids, target); return {id: 'r_seedb' + i, ref: 'BLD-SEED0' + i, model: model.id, trim: trim.id, options: ids.slice().sort(), zip: zip, region: target.id, total: p.total, by: 'acct_owner', at: -i * 864e5}; };

    var seeded = [seedBuild(1, [a.id]), seedBuild(2, [a.id, b.id, c3.id])], wanted = [a, b];
    return {
      variants: ['default', 'zip_before', 'zip_after', 'lost_ack'],
      params: {zip_prompt: variant === 'zip_before' ? 'before' : variant === 'zip_after' ? 'after' : 'none'},
      data: {maker: {name: 'Larkspur Motors'}, models: models, start_zip: start.zips[0]},
      kinds: ['builds'], refs: {builds: 'BLD'},
      faults: variant === 'lost_ack' ? [{kind: 'builds', op: 'add', nth: 1, delay: 8000, lose: 'after'}] : [],
      seed_records: {builds: seeded},
      ask: function (name, input) {
        var region = regionOf(input.zip);
        if (name === 'region') return region ? {id: region.id, name: region.name} : {id: null, name: null};
        if (name === 'options') return region ? options.map(function (x) { return {id: x.id, label: x.label, price: x.price, offered: lacks[region.id].indexOf(x.id) < 0}; }) : [];
        if (name === 'price') { var k = check(input); return k.refuse ? {error: k.refuse} : priced(k.m, k.t, k.ids, k.region); }
      },
      rule: function (kind, op, x, c) {
        if (op === 'update') return {refuse: 'not_allowed'};
        if (op === 'remove') return c.account && x.current.by === c.account.id ? null : {refuse: 'not_yours'};
        var k = check(x.fields); if (k.refuse) return k;
        return {fields: {model: k.m.id, trim: k.t.id, options: k.ids, zip: String(x.fields.zip), region: k.region.id, total: priced(k.m, k.t, k.ids, k.region).total}};
      },
      facts: function () { return {region: target.name, start_region: start.name, total: priced(model, trim, wanted.map(function (x) { return x.id; }), target).total, seeded: seeded.map(function (s) { return {id: s.id, ref: s.ref, options: s.options.map(function (id) { return byOpt[id].label; })}; })}; },
      inputs: function () { return {zip: zip, model: {id: model.id, name: model.name}, trim: {id: trim.id, name: trim.name}, options: wanted.map(function (x) { return {id: x.id, label: x.label}; })}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

window.__LAB_PREVIEW = {v: 3};
