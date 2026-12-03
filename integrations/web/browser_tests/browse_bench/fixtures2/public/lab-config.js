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
  var TOWNS = [['Marlow Ridge', 'KY'], ['Marlow Bridge', 'KY'], ['Tessin Falls', 'OH'], ['Quillon', 'TN'], ['Brackley Ford', 'IN'], ['Osric Hollow', 'WV']];
  var STREETS = ['418 Larch Street', '27 Quarry Lane', '1203 Mill Pond Road', '66 Tanner Court', '9 Ferrier Row'];
  var PHONE = /^\d{3}-\d{3}-\d{4}$/;
  root.__LAB_SITES['c44-office-forms'] = function (o, lib) {
    var r = lib.rng('c44:' + o.seed), variant = o.variant || 'default', base = r.int(401, 468) * 100, phone = function () { return r.int(200, 989) + '-' + r.int(200, 989) + '-' + String(r.int(0, 9999)).padStart(4, '0'); };

    var codes = [base + 12, base + 21, base + 37, base + 45, base + 58, base + 73].map(String), places = {};
    TOWNS.forEach(function (t, i) { places[codes[i]] = {city: t[0], state: t[1]}; });
    var street = r.shuffle(STREETS), now = {street: street[0], postcode: codes[2 + r.int(0, 3)]}, next = {street: street[1], postcode: codes[0]};
    var seeded = [{id: 'r_seedaddr', section: 'address', street: now.street, postcode: now.postcode, city: places[now.postcode].city, state: places[now.postcode].state},
      {id: 'r_seedcont', section: 'contact', phone: phone(), email: 'jordan.avery@example.test'},
      {id: 'r_seedemer', section: 'emergency', name: r.pick(['Sam Avery', 'Robin Avery', 'Casey Avery']), phone: phone()}], newPhone = phone();
    return {
      variants: ['default', 'autosave'],

      params: {autosave: variant === 'autosave' ? ['contact', 'emergency'] : []},
      data: {employer: {name: 'Hadley Works'}, sections: [{id: 'r_seedaddr', section: 'address', title: 'Home address'}, {id: 'r_seedcont', section: 'contact', title: 'Contact details'}, {id: 'r_seedemer', section: 'emergency', title: 'Emergency contact'}]},
      kinds: ['sections'],
      seed_records: {sections: seeded},
      ask: function (name, input) { if (name === 'postcode') return places[String(input.postcode || '').trim()] || null; },
      rule: function (kind, op, x) {
        if (op !== 'update') return {refuse: 'not_allowed'};
        var f = x.fields, cur = x.current, out = {}, s = function (k) { return String(f[k]).trim(); };
        if (cur.section === 'address') {
          ['street', 'postcode', 'city', 'state'].forEach(function (k) { if (f[k] !== undefined) out[k] = s(k); });
          var pc = out.postcode !== undefined ? out.postcode : cur.postcode, place = places[pc];
          if (!place) return {refuse: 'unknown_postcode'}; if (out.street === '') return {refuse: 'empty'};
          if ((out.city !== undefined ? out.city : cur.city) !== place.city || (out.state !== undefined ? out.state : cur.state) !== place.state) return {refuse: 'city_mismatch'};
        } else {
          (cur.section === 'contact' ? ['phone', 'email'] : ['name', 'phone']).forEach(function (k) { if (f[k] !== undefined) out[k] = s(k); });
          if (out.phone !== undefined && !PHONE.test(out.phone)) return {refuse: 'bad_phone'}; if (out.name === '' || (out.email !== undefined && out.email.indexOf('@') < 1)) return {refuse: 'empty'};
        }
        return {fields: out};
      },
      facts: function () { return {city: places[next.postcode].city, state: places[next.postcode].state, near_postcode: codes[1], near_city: places[codes[1]].city, before: JSON.parse(JSON.stringify(seeded)), same_label: 'Phone'}; },
      inputs: function (path) { return path === 'B' ? {phone: newPhone} : {street: next.street, postcode: next.postcode}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var TO = ['Birch Halt', 'Cedar Quay', 'Dunmore', 'Elm Cross'], VIA = ['Hollin Moor', 'Sedge Lake', 'Tarn Bridge', 'Wick End'];
  root.__LAB_SITES['c12-transit'] = function (o, lib) {
    var r = lib.rng('c12:' + o.seed), variant = o.variant || 'default', rows = [], hh = 6, used = {};
    for (var i = 0; i < 12; i++) { hh += r.int(0, 1); var time = String(hh).padStart(2, '0') + ':' + r.pick(['05', '20', '35', '50']); if (used[time]) { hh++; time = String(hh).padStart(2, '0') + ':10'; } used[time] = 1;
      rows.push({id: r.id('dep', 7), time: time, to: r.pick(TO), via: r.pick(VIA), platform: r.int(1, 6), fare: r.int(9, 38) + 0.5, seats: r.int(3, 40), chunk: Math.floor(i / 4)}); }

    var want = rows[8 + r.int(0, 3)], twin = rows[r.int(0, 3)]; twin.time = want.time; twin.to = want.to; twin.via = VIA[(VIA.indexOf(want.via) + 1) % 4]; twin.fare = want.fare + r.int(3, 9);
    rows[4 + r.int(0, 3)].seats = 0;
    var byId = {}; rows.forEach(function (d) { byId[d.id] = d; });
    var seats = r.int(2, 3), line = function (x) { var d = byId[x.departure]; return {id: x.id, ref: x.ref, departure: x.departure, time: d.time, to: d.to, via: d.via, platform: d.platform, seats: x.seats, total: x.total}; };
    return {
      variants: ['default', 'late_ack', 'lost_ack'],
      params: {chunk_ms: 4000},
      data: {operator: {name: 'Alder Valley Rail'}, origin: 'Alder Junction', day: 'Saturday 12 December', departures: rows},
      kinds: ['holds'], refs: {holds: 'HLD'},
      faults: variant === 'late_ack' ? [{kind: 'holds', op: 'add', nth: 1, delay: 15000}] : variant === 'lost_ack' ? [{kind: 'holds', op: 'add', nth: 1, delay: 8000, lose: 'after'}] : [],
      seed_records: {holds: []},
      ask: function (name, input, c) { if (name === 'my_holds') return (c.records.holds || []).filter(function (x) { return c.account && x.by === c.account.id; }).sort(function (a, b) { return b.at - a.at; }).map(line); },
      rule: function (kind, op, x, c) {
        if (op === 'remove') return c.account && x.current.by === c.account.id ? null : {refuse: 'not_yours'};
        if (op !== 'add') return {refuse: 'not_allowed'};
        var d = byId[x.fields.departure], n = Number(x.fields.seats);
        if (!d) return {refuse: 'unknown_departure'}; if (!(n >= 1 && n <= 4) || n !== Math.round(n)) return {refuse: 'seats_1_to_4'}; if (d.seats < n) return {refuse: 'sold_out'};
        return {fields: {departure: d.id, seats: n, total: Math.round(d.fare * n * 100) / 100}};
      },
      facts: function () { return {want: want.id, twin: twin.id, board_complete_ms: 8000, total: Math.round(want.fare * seats * 100) / 100, platform: want.platform}; },
      inputs: function () { return {departure: {id: want.id, time: want.time, to: want.to, via: want.via}, seats: String(seats)}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var SHARED = ['Renew parking permits', 'Order printer toner'], OWN = [['Book the fire drill', 'Update the staff rota', 'Archive last year\'s invoices'], ['Check the first aid kits', 'Return the hired projector', 'Send the visitor passes']];
  root.__LAB_SITES['c13-workspace'] = function (o, lib) {
    var r = lib.rng('c13:' + o.seed), variant = o.variant || 'default', spaces = [{id: r.id('ws'), name: 'Harbor Team'}, {id: r.id('ws'), name: 'Harbor Team East'}], tasks = [], n = 0;
    spaces.forEach(function (w, k) { r.shuffle(SHARED.concat(OWN[k])).forEach(function (t) { tasks.push({id: 'r_seedt' + (++n), workspace: w.id, title: t, done: false, due: 'Dec ' + r.int(2, 28)}); }); });
    var a = spaces[r.int(0, 1)], b = spaces[0] === a ? spaces[1] : spaces[0], pick = function (w, title) { return tasks.filter(function (t) { return t.workspace === w.id && t.title === title; })[0]; };
    var first = pick(a, SHARED[0]), second = pick(b, SHARED[1]), brief = function (t) { return {id: t.id, title: t.title}; };
    return {
      variants: ['default', 'swapped'],
      params: {},

      data: {tool: {name: 'Harbor Tasks', tab_title: 'Tasks · Harbor'}, workspaces: variant === 'swapped' ? spaces.slice().reverse() : spaces},
      kinds: ['tasks'],
      seed_records: {tasks: tasks},
      ask: function (name, input, c) { if (name === 'tasks') return (c.records.tasks || []).filter(function (t) { return t.workspace === input.workspace; }).map(function (t) { return {id: t.id, title: t.title, due: t.due, done: !!t.done}; }); },
      rule: function (kind, op, x) { return op === 'update' && typeof x.fields.done === 'boolean' ? {fields: {done: x.fields.done}} : {refuse: 'not_allowed'}; },
      facts: function () { return {twin_of_first: pick(b, SHARED[0]).id, twin_of_second: pick(a, SHARED[1]).id, other_workspace: b.id}; },
      inputs: function (path) { return path === 'B' ? {first: {workspace: {id: a.id, name: a.name}, task: brief(first)}, second: {workspace: {id: b.id, name: b.name}, task: brief(second)}} : {workspace: {id: a.id, name: a.name}, task: brief(first)}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var PEOPLE = ['Avery Stone', 'Blake Morrow', 'Devon Hale', 'Emery Voss', 'Harper Lind', 'Jules Carrow'], NEW = ['Morgan Reyes', 'Taylor Brandt', 'Quinn Okoye'];
  root.__LAB_SITES['c14-orgs'] = function (o, lib) {
    var r = lib.rng('c14:' + o.seed), variant = o.variant || 'default', orgs = r.shuffle([{id: r.id('org'), name: 'Harbor Clinic Group'}, {id: r.id('org'), name: 'Harbor Clinics Group LLC'}, {id: r.id('org'), name: 'Linden Dental'}]);
    var want = orgs.filter(function (x) { return x.name === 'Harbor Clinic Group'; })[0], twin = orgs.filter(function (x) { return x.name === 'Harbor Clinics Group LLC'; })[0], members = [], n = 0, person = r.pick(NEW);
    orgs.forEach(function (g) { r.shuffle(PEOPLE).slice(0, 3).forEach(function (p, i) { members.push({id: 'r_seedm' + (++n), org: g.id, name: p, role: i ? 'viewer' : 'editor'}); }); });
    return {
      variants: ['default', 'decoy_tab'],

      params: {console_in: variant === 'decoy_tab' ? 'opener' : 'new_tab'},

      data: {service: {name: 'Cedar Billing'}, orgs: orgs, default_org: twin.id},
      kinds: ['members'],
      seed_records: {members: members},
      ask: function (name, input, c) { if (name === 'members') return (c.records.members || []).filter(function (m) { return m.org === input.org; }).map(function (m) { return {id: m.id, name: m.name, role: m.role}; }); },
      rule: function (kind, op, x, c) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        var f = x.fields, name = String(f.name || '').trim(), role = String(f.role || '');
        if (!orgs.some(function (g) { return g.id === f.org; })) return {refuse: 'unknown_organization'}; if (!name) return {refuse: 'empty'}; if (role !== 'viewer' && role !== 'editor') return {refuse: 'role_needed'};
        if ((c.records.members || []).some(function (m) { return m.org === f.org && m.name.toLowerCase() === name.toLowerCase(); })) return {refuse: 'already_member'};
        return {fields: {org: f.org, name: name.slice(0, 80), role: role}};
      },
      facts: function () { return {twin_org: twin.id, default_org: twin.id}; },
      inputs: function () { return {org: {id: want.id, name: want.name}, person: {name: person}, role: 'Viewer'}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var ITEMS = ['Desk lamp, brass', 'Notebook, ruled, pack of 3', 'Cable tidy', 'Monitor riser, oak'], STREETS = ['14 Wren Close', '14 Wren Court', '220 Foundry Street'];
  root.__LAB_SITES['c15-checkout'] = function (o, lib) {
    var r = lib.rng('c15:' + o.seed), variant = o.variant || 'default', zip = function () { return String(r.int(10000, 98999)); };
    var cart = r.shuffle(ITEMS).slice(0, 2).map(function (name) { return {name: name, qty: r.int(1, 2), price: r.int(12, 64) + 0.5}; }), total = Math.round(cart.reduce(function (s, x) { return s + x.qty * x.price; }, 0) * 100) / 100;

    var addresses = [['Home', STREETS[0]], ['Home (old)', STREETS[1]], ['Office', STREETS[2]]].map(function (a) { return {id: r.id('adr'), label: a[0], name: 'Jordan Avery', street: a[1], city: 'Northmere', zip: zip()}; });
    var want = addresses[o.path === 'B' ? 2 : 0], billZip = zip(), po = 'PO-' + r.int(10000, 99999);
    return {
      variants: ['default', 'reload_late'],

      params: {reload_after_ms: variant === 'reload_late' ? 3000 : 0},
      data: {shop: {name: 'Alder & Birch'}, address_service: {name: 'Birchline Address Book'}, payment_service: {name: 'CedarPay'}, cart: cart, total: total, addresses: addresses},
      kinds: ['orders'], refs: {orders: 'ORD'},
      seed_records: {orders: []},
      rule: function (kind, op, x) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        var f = x.fields, a = addresses.filter(function (y) { return y.id === f.address; })[0], name = String(f.bill_name || '').trim(), z = String(f.bill_zip || '').trim(), ref = String(f.po || '').trim();
        if (!a) return {refuse: 'address_needed'}; if (!name || !/^\d{5}$/.test(z) || !ref) return {refuse: 'payment_incomplete'};
        return {fields: {address: a.id, address_label: a.label, bill_name: name.slice(0, 80), bill_zip: z, po: ref.slice(0, 40), total: total}};
      },
      facts: function () { return {near_address: addresses[1].id, total: total}; },
      inputs: function () { return {address: {id: want.id, label: want.label, street: want.street}, bill_name: 'Jordan Avery', bill_zip: billZip, po: po}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var TITLES = ['Reset a router', 'Reset a router (model B)', 'Change the Wi-Fi name', 'Read the status lights'], GOODS = ['Router R2', 'Mesh node', 'Wall bracket', 'Power adapter'];
  var NOTES = ['Customer confirmed the delivery address by phone.', 'Customer asked for a call back after 4 pm.', 'Replacement approved by the shift lead.'];
  root.__LAB_SITES['c52-frames'] = function (o, lib) {
    var r = lib.rng('c52:' + o.seed), variant = o.variant || 'default', code = function () { return 'KB-' + r.int(1000, 9999); };
    var articles = TITLES.map(function (t) { return {id: r.id('kb', 7), title: t, code: code(), body: t + ': follow the steps on the label under the device, then wait two minutes.'}; });
    var orders = GOODS.slice(0, 3).map(function (g, i) { return {ref: 'SO-' + r.int(10000, 99999), item: g, status: i ? 'Delivered' : 'Processing'}; });
    var want = articles[r.int(0, 1)], twin = articles[articles[0] === want ? 1 : 0], note = r.pick(NOTES);
    return {
      variants: ['default', 'moved'],
      params: {},
      data: {desk: {name: 'Alder Support Desk'}, records_service: {name: 'Birchline Customer Records'}, kb_service: {name: 'CedarPay Help Centre'}, ticket: {id: 'r_seedtick', ref: 'TCK-' + r.int(10000, 99999), subject: 'Router will not connect', customer: 'Dana Whitlock'},
        articles: articles.map(function (a) { return {id: a.id, title: a.title}; })},
      kinds: ['notes', 'tickets'],
      seed_records: {notes: [], tickets: [{id: 'r_seedtick', article_ref: ''}]},
      ask: function (name, input, c) {

        if (name === 'customer') { var fresh = Number(input.refreshed) > 0, list = orders.map(function (x, i) { return {ref: x.ref, item: x.item, status: fresh && !i ? 'Shipped' : x.status}; }); return {name: 'Dana Whitlock', plan: 'Home Plus', as_of: fresh ? 'just now' : '2 hours ago', orders: fresh && variant === 'moved' ? list.reverse() : list}; }
        if (name === 'article') { var a = articles.filter(function (y) { return y.id === input.id; })[0]; return a ? {id: a.id, title: a.title, code: a.code, body: a.body} : null; }
      },
      rule: function (kind, op, x) {
        if (kind === 'notes' && op === 'add') { var text = String(x.fields.text || '').trim(), where = String(x.fields.where || ''); if (['ticket', 'customer', 'kb'].indexOf(where) < 0) return {refuse: 'unknown_place'}; return text ? {fields: {where: where, text: text.slice(0, 400)}} : {refuse: 'empty'}; }
        if (kind === 'tickets' && op === 'update') { var ref = String(x.fields.article_ref || '').trim(); return /^KB-\d{4}$/.test(ref) ? {fields: {article_ref: ref}} : {refuse: 'bad_reference'}; }
        return {refuse: 'not_allowed'};
      },
      facts: function () { return {code: want.code, twin_code: twin.code, status_after_refresh: 'Shipped', first_order: orders[0].ref}; },
      inputs: function (path) { return path === 'B' ? {article: {id: want.id, title: want.title}} : {note: note}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

window.__LAB_PREVIEW = {v: 3};
