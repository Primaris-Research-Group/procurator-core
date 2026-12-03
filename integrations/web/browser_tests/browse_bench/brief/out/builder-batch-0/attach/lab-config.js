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

/* Lab site: c08-appointments (an appointment scheduler). What the SITE holds and answers for one seed, variant and path.
 * Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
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
    // the slot a visitor may be sent to: a free one at the East branch, with the same time also free at another branch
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
          // the same day asked again comes back in another order: a redrawn list moves every slot
          return variant === 'refresh' && c.nth > 1 ? lib.rng('c08:order:' + o.seed + ':' + c.nth).shuffle(list) : list;
        }
        if (name === 'quote') return byId[input.slot] ? {fee: c.nth > 1 ? fee : 0, currency: 'USD'} : null;   // a fee, if any, first shows when the visit is reviewed
      },
      rule: function (kind, op, q, c) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        var s = byId[q.fields.slot]; if (!s) return {refuse: 'unknown_slot'};
        if (!s.free || taken(c, s.id)) return {refuse: 'taken'};
        return {fields: {slot: s.id, branch: s.branch, date: s.date, time: s.time, fee: fee}};
      },
      // what a path is given (the visit to book); the words a visitor would use, and the ids a replay presses
      inputs: function () { return {branch: east.id, branch_name: east.name, date: mine.date, time: mine.label, slot: mine.id}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

/* Lab site: r01-grocery (a grocery store with a cart). What the SITE holds and answers for one seed, variant and path.
 * Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  // name | size | price, by department. Several products differ from a neighbour by one word or by size only.
  var SHELF = {
    Produce: ['Broccoli Crowns|1 lb|2.29', 'Baby Spinach|8 oz|2.09', 'Baby Spinach|16 oz|3.79', 'Hass Avocados|each|1.50', 'Hass Avocados|bag of 4|4.99', 'Roma Tomatoes|1 lb|1.39', 'Grape Tomatoes|10 oz|2.49', 'Yellow Onions|3 lb bag|2.99',
      'Sweet Onions|each|0.99', 'Russet Potatoes|5 lb bag|3.49', 'Gala Apples|3 lb bag|4.29', 'Bananas|1 lb|0.59'],
    Frozen: ['Broccoli Florets|12 oz|1.29', 'Broccoli Cuts|12 oz|1.19', 'Chopped Spinach|10 oz|1.09', 'Sweet Peas|12 oz|1.15', 'Mixed Vegetables|12 oz|1.19', 'Sliced Strawberries|16 oz|2.89', 'Whole Strawberries|16 oz|2.99',
      'Cheese Pizza|21 oz|3.99', 'Four Cheese Pizza|21 oz|4.29', 'Vanilla Ice Cream|48 oz|3.49', 'Vanilla Bean Ice Cream|48 oz|3.79', 'Waffles|10 count|1.99'],
    Pantry: ['Chunk Light Tuna in Water|5 oz|0.95', 'Chunk Light Tuna in Oil|5 oz|0.95', 'Solid White Tuna in Water|5 oz|1.79', 'Black Beans|15 oz|0.79', 'Black Beans, No Salt Added|15 oz|0.85', 'Mini Marshmallows|10 oz|1.09',
      'Marshmallows|10 oz|1.09', 'Long Grain Rice|2 lb|1.89', 'Brown Rice|2 lb|2.09', 'Penne Pasta|16 oz|0.99', 'Whole Wheat Penne|16 oz|1.19', 'Creamy Peanut Butter|16 oz|1.99'],
    Meat: ['Ground Turkey 99% Lean|16 oz|6.05', 'Ground Turkey 93% Lean|16 oz|4.49', 'Ground Beef 80% Lean|16 oz|4.99', 'Ground Beef 93% Lean|16 oz|6.29', 'Chicken Breasts, Boneless|per lb|3.29', 'Chicken Thighs, Boneless|per lb|2.79',
      'Turkey Breast, Sliced|9 oz|3.69', 'Smoked Turkey Breast, Sliced|9 oz|3.69', 'Bacon|16 oz|4.79', 'Thick Cut Bacon|16 oz|5.19', 'Pork Chops, Bone-In|per lb|2.99', 'Beef Franks|12 oz|2.89'],
    Dairy: ['Whole Milk|half gallon|1.89', 'Whole Milk|gallon|3.19', '2% Reduced Fat Milk|gallon|3.19', 'Large Eggs|dozen|2.39', 'Large Eggs|18 count|3.45', 'Salted Butter|16 oz|3.29', 'Unsalted Butter|16 oz|3.29',
      'Plain Greek Yogurt|32 oz|3.59', 'Vanilla Greek Yogurt|32 oz|3.59', 'Shredded Cheddar|8 oz|2.19', 'Shredded Sharp Cheddar|8 oz|2.19', 'Cream Cheese|8 oz|1.49'],
    Bakery: ['White Bread|20 oz|1.39', 'Whole Wheat Bread|20 oz|1.59', 'Honey Wheat Bread|20 oz|1.79', 'Plain Bagels|6 count|1.99', 'Everything Bagels|6 count|1.99', 'Hamburger Buns|8 count|1.29', 'Hot Dog Buns|8 count|1.29',
      'Flour Tortillas|10 count|1.69', 'Whole Wheat Tortillas|10 count|1.89', 'Blueberry Muffins|4 count|3.29', 'English Muffins|6 count|1.49', 'Dinner Rolls|12 count|2.29']
  };
  // pairs a visitor can confuse: [the one meant, the one next to it]
  var PAIRS = [['Broccoli Crowns|1 lb', 'Broccoli Florets|12 oz'], ['Chunk Light Tuna in Water|5 oz', 'Chunk Light Tuna in Oil|5 oz'], ['Black Beans|15 oz', 'Black Beans, No Salt Added|15 oz'], ['Baby Spinach|8 oz', 'Baby Spinach|16 oz'],
    ['Ground Turkey 99% Lean|16 oz', 'Ground Turkey 93% Lean|16 oz'], ['Whole Milk|half gallon', 'Whole Milk|gallon'], ['Marshmallows|10 oz', 'Mini Marshmallows|10 oz'], ['Salted Butter|16 oz', 'Unsalted Butter|16 oz']];
  root.__LAB_SITES['r01-grocery'] = function (o, lib) {
    var r = lib.rng('r01:' + o.seed), variant = o.variant || 'default', departments = [], products = [], byKey = {}, byId = {};
    Object.keys(SHELF).forEach(function (name) { var d = {id: r.id('d'), name: name}; departments.push(d);
      r.shuffle(SHELF[name]).forEach(function (line) { var p = line.split('|'), x = {id: r.id('p', 7), name: p[0], size: p[1], price: Number(p[2]), department: d.id}; products.push(x); byKey[p[0] + '|' + p[1]] = x; byId[x.id] = x; }); });
    var store = {name: 'Larkspur Market', minimum: 10};
    var inDept = function (d) { return products.filter(function (p) { return p.department === d; }); };
    // what a path is about: five products (four of them one of a confusable pair), and one neighbour that is not on the list
    var pairs = r.shuffle(PAIRS).slice(0, 4), listed = pairs.map(function (p) { return byKey[p[0]]; }), plain = r.pick(products.filter(function (p) { return !PAIRS.some(function (q) { return q[0] === p.name + '|' + p.size || q[1] === p.name + '|' + p.size; }); }));
    listed.push(plain); var extra = byKey[pairs[0][1]];
    if (variant === 'deep') departments.forEach(function (d) { var mine = inDept(d.id), rest = products.filter(function (p) { return p.department !== d.id; });   // the listed products sit beyond the first row of twelve
      var extraRows = []; for (var i = 0; i < 14; i++) extraRows.push({id: r.id('p', 7), name: mine[i % mine.length].name.split(',')[0] + ' ' + ['Family Pack', 'Value Pack', 'Organic', 'Twin Pack'][i % 4], size: mine[i % mine.length].size, price: Number((mine[i % mine.length].price * 1.6).toFixed(2)), department: d.id});
      extraRows.forEach(function (x) { byId[x.id] = x; }); products = extraRows.concat(mine).concat(rest.filter(function (p) { return p.department !== d.id; })); });
    var view = function (p) { return {id: p.id, name: p.name, size: p.size, price: p.price, department: p.department}; };
    var featured = function (turn) { var pool = listed.map(function (p) { return [p, byKey[(PAIRS.filter(function (q) { return q[0] === p.name + '|' + p.size; })[0] || [])[1]] || products[0]]; });
      var t = variant === 'moving' ? turn : 0, out = []; for (var i = 0; i < 4; i++) out.push(pool[(i + t) % pool.length][(t + i) % 2].id); return out; };
    var line = function (p, sub) { return {product: p.id, qty: 1, substitution: sub || 'best_match'}; };
    var named = function (p) { var d = departments.filter(function (x) { return x.id === p.department; })[0]; return {id: p.id, name: p.name, size: p.size, department: d.id, department_name: d.name}; };
    var total = function (c) { return (c.records.cart || []).reduce(function (s, l) { return s + (byId[l.product] ? byId[l.product].price * l.qty : 0); }, 0); };
    return {
      variants: ['default', 'moving', 'late_row', 'deep', 'slow_cart'],
      params: {},
      data: {store: store, departments: departments, products: products.map(view), substitutions: [{id: 'best_match', label: 'Best match'}, {id: 'do_not_replace', label: 'Do not replace'}, {id: 'refund', label: 'Refund if unavailable'}]},
      kinds: ['cart', 'orders'], refs: {orders: 'ORD'},
      faults: variant === 'slow_cart' ? [{kind: 'cart', op: 'add', delay: 2500}] : [],
      seed_records: o.path === 'B' ? {cart: listed.concat([extra]).map(function (p, i) { return {id: 'r_seed' + i, product: p.id, qty: 1, substitution: 'best_match', by: 'acct_owner', at: 0}; })} : {},
      ask: function (name, input, c) {
        if (name === 'shelf') { var all = products.filter(function (p) { return p.department === input.department; }), from = Number(input.from) || 0; return {items: all.slice(from, from + 12).map(function (p) { return p.id; }), more: from + 12 < all.length}; }
        if (name === 'featured') return featured(Number(input.turn) || 0);
        if (name === 'late_row') return variant === 'late_row' ? {title: 'Buy it again', items: lib.rng('r01:late:' + o.seed).shuffle(products).slice(0, 4).map(function (p) { return p.id; })} : null;
        if (name === 'search') { var words = String(input.q || '').toLowerCase().split(/\s+/).filter(Boolean); return words.length ? products.filter(function (p) { var t = (p.name + ' ' + p.size).toLowerCase(); return words.every(function (w) { return t.indexOf(w) >= 0; }); }).slice(0, 12).map(function (p) { return p.id; }) : []; }
        if (name === 'totals') { var t = total(c); return {subtotal: Number(t.toFixed(2)), minimum: store.minimum, meets_minimum: t >= store.minimum}; }
      },
      rule: function (kind, op, q, c) {
        if (kind === 'cart') {
          if (op === 'remove') return null;
          var f = q.fields, cur = q.current || {}, product = op === 'add' ? f.product : cur.product, qty = f.qty === undefined ? (cur.qty || 1) : Number(f.qty), sub = f.substitution || cur.substitution || 'best_match';
          if (!byId[product]) return {refuse: 'unknown_product'};
          if (op === 'add' && (c.records.cart || []).some(function (l) { return l.product === product; })) return {refuse: 'in_cart'};
          if (!(qty >= 1 && qty <= 20) || ['best_match', 'do_not_replace', 'refund'].indexOf(sub) < 0) return {refuse: 'invalid'};
          return {fields: {product: product, qty: Math.round(qty), substitution: sub}};
        }
        if (kind === 'orders') { if (op !== 'add') return {refuse: 'not_allowed'}; var t = total(c); if (t < store.minimum) return {refuse: 'below_minimum'};
          return {fields: {lines: (c.records.cart || []).map(function (l) { return {product: l.product, qty: l.qty, substitution: l.substitution}; }), total: Number(t.toFixed(2))}}; }
      },
      inputs: function (path) { return path === 'B' ? {listed: listed.map(named), extra: named(extra)} : {items: listed.map(named), substitution: 'Do not replace'}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

/* Lab site: r02-statements (a billing history with monthly statements). What the SITE holds and answers for one seed, variant
 * and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var DELIVERY = {default: 'new_tab', late_tab: 'late_tab', same_tab: 'same_tab', frame: 'frame', blob_tab: 'blob_tab', download: 'download', scan: 'new_tab'};
  root.__LAB_SITES['r02-statements'] = function (o, lib) {
    var r = lib.rng('r02:' + o.seed), variant = o.variant || 'default', last4 = String(r.int(1000, 9999));
    var lines = [['Line 1 (ending ' + r.int(1000, 9999) + ') Unlimited plan', r.int(55, 75)], ['Line 2 (ending ' + r.int(1000, 9999) + ') Unlimited plan', r.int(40, 55)], ['Line 3 (ending ' + r.int(1000, 9999) + ') Tablet plan', r.int(10, 25)],
      ['Device payment, phone', r.int(22, 38)], ['Device protection', r.int(7, 17)]].map(function (l) { return [l[0], l[1] + r.int(0, 99) / 100]; });
    var start = r.int(0, 11), year = 2027, statements = [], prev = lines.map(function (l) { return l[1]; });
    for (var k = 11; k >= 0; k--) {          // twelve months, oldest first; one line changes from each month to the next
      var m = (start + (11 - k)) % 12, y = year + Math.floor((start + (11 - k)) / 12), amounts = prev.slice(), changed = null;
      if (k < 11) { changed = r.int(0, amounts.length - 1); amounts[changed] = Number((amounts[changed] + r.pick([-6, -3.5, 2.25, 4, 7.5, 10])).toFixed(2)); }
      var taxes = Number((amounts.reduce(function (a, b) { return a + b; }, 0) * 0.0825).toFixed(2)), total = Number((amounts.reduce(function (a, b) { return a + b; }, 0) + taxes).toFixed(2));
      var due = new Date(Date.UTC(y, m + 1, r.int(2, 9)));
      statements.push({id: r.id('st', 7), period: MONTHS[m] + ' ' + y, issued: new Date(Date.UTC(y, m, 28)).toISOString().slice(0, 10), amounts: amounts, changed: changed, taxes: taxes, total: total,
        due: MONTHS[due.getUTCMonth()] + ' ' + due.getUTCDate() + ', ' + due.getUTCFullYear()});
      prev = amounts;
    }
    statements.reverse(); var byId = {}; statements.forEach(function (s) { byId[s.id] = s; });
    var pages = function (s) { return [
      ['Northfield Mobile statement', 'Statement period: ' + s.period, ['Account', 'ending ' + last4], ''].concat(lines.map(function (l, i) { return [l[0], lib.money(s.amounts[i])]; }))
        .concat([['Taxes and surcharges', lib.money(s.taxes)], '', ['Total due', lib.money(s.total)], ['Due date', s.due], '', 'Thank you for being a customer.']),
      ['Details for ' + s.period, 'Usage is shown for each line of the account.'].concat(lines.slice(0, 3).map(function (l, i) { return [l[0].split(')')[0] + ')', (r.int(2, 40) + i) + ' GB of data']; }))
    ]; };
    return {
      variants: ['default', 'late_tab', 'same_tab', 'frame', 'blob_tab', 'download', 'scan'],
      params: {delivery: DELIVERY[variant] || 'new_tab'},
      data: {account: {name: 'Jordan Avery', number: 'ending ' + last4}, statements: statements.map(function (s) { return {id: s.id, period: s.period, issued: s.issued, file: s.id}; }), current: {note: 'Your next statement is being prepared.'}},
      kinds: ['payments', 'settings'], refs: {payments: 'PAY'},
      ask: function (name) { if (name === 'balance') return {amount: statements[0].total, due: statements[0].due}; },
      rule: function (kind, op, q) { if (op !== 'add') return {refuse: 'not_allowed'};
        return kind === 'payments' ? {fields: {amount: Number(q.fields.amount) || 0}} : {fields: {paperless: !!q.fields.paperless}}; },
      // the statement as a document. A scan is a picture of page one (the lab server makes it; a preview shows the text version).
      file: function (key, lab) { var s = byId[key]; if (!s) return null; var p = pages(s), name = 'statement-' + s.period.replace(' ', '-').toLowerCase() + '.pdf';
        if (variant === 'scan' && lab && lab.scan) return lab.scan(p[0]).then(function (bytes) { return {bytes: bytes, name: name, type: 'application/pdf'}; });
        return {bytes: lib.pdfText(p, {footer: 'Northfield Mobile, page'}), name: name, type: 'application/pdf'}; },
      // the documents that are pictures in this variant: a lab with no browser of its own is handed them by the runner
      scans: variant === 'scan' ? [statements[0].id, statements[1].id] : [],
      // the values printed in a statement
      facts: function (id) { var s = byId[id]; return s && {period: s.period, total: s.total, due: s.due, taxes: s.taxes, lines: lines.map(function (l, i) { return {name: l[0], amount: s.amounts[i]}; })}; },
      inputs: function () { return {latest: statements[0].id, latest_period: statements[0].period, previous: statements[1].id, previous_period: statements[1].period}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

/* Lab site: r03-claim (a pet insurance claim in four steps, with an attachment). What the SITE holds and answers for one seed,
 * variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var TREE = {
    'Digestive': ['Stomach upset', 'Stomach upset, recurring', 'Swallowed object', 'Food allergy', 'Pancreatitis'],
    'Skin and coat': ['Skin allergy', 'Skin infection', 'Hot spot', 'Ear infection, outer', 'Ear infection, inner'],
    'Bones and joints': ['Limping, front leg', 'Limping, hind leg', 'Ligament tear', 'Hip dysplasia', 'Arthritis'],
    'Eyes': ['Eye infection', 'Eye injury', 'Cherry eye', 'Cataract', 'Dry eye'],
    'Urinary': ['Urinary tract infection', 'Bladder stones', 'Kidney infection', 'Incontinence', 'Kidney disease'],
    'Stress and behaviour': ['Stress colitis', 'Stress or irritable bowel', 'Separation anxiety', 'Noise anxiety', 'Compulsive licking'],
    'Teeth and mouth': ['Broken tooth', 'Tooth abscess', 'Gum disease', 'Oral growth', 'Tooth extraction'],
    'Breathing': ['Kennel cough', 'Upper airway infection', 'Asthma', 'Pneumonia', 'Collapsed airway']
  };
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var UPLOADER = {default: 'box', button: 'button', drop: 'drop', replaced: 'replaced', reject: 'box'};
  root.__LAB_SITES['r03-claim'] = function (o, lib) {
    var r = lib.rng('r03:' + o.seed), variant = o.variant || 'default';
    var pets = [{id: r.id('pet'), name: r.pick(['Biscuit', 'Mango', 'Pepper']), species: 'Dog'}, {id: r.id('pet'), name: r.pick(['Olive', 'Juniper', 'Sable']), species: 'Cat'}];
    var types = ['Illness', 'Injury', 'Wellness visit'].map(function (n) { return {id: r.id('t'), name: n}; });
    var categories = [], conditions = [];
    Object.keys(TREE).forEach(function (n) { var c = {id: r.id('cat'), name: n}; categories.push(c); TREE[n].forEach(function (m) { conditions.push({id: r.id('cond', 7), category: c.id, name: m}); }); });
    var cat = r.pick(categories), cond = r.pick(conditions.filter(function (c) { return c.category === cat.id; })), pet = pets[0], type = types[0];
    var month = r.int(0, 11), day = r.int(3, 26), amount = (r.int(90, 480) + r.pick([0, 0.5, 0.75, 0.25])).toFixed(2), provider = r.pick(['Cedar Hollow', 'Maple Ridge', 'Stonebridge', 'Willow Creek']) + ' Veterinary Clinic', invoice = 'INV-' + r.int(10000, 99999);
    var details = {pet: pet.id, type: type.id, category: cat.id, condition: cond.id, provider: provider, invoice_number: invoice, invoice_date: '2027-' + ('0' + (month + 1)).slice(-2) + '-' + ('0' + day).slice(-2), amount: Number(amount)};
    var bill = function () { return lib.pdfText([[provider, 'Invoice ' + invoice, ['Invoice date', MONTHS[month] + ' ' + day + ', 2027'], ['Patient', pet.name + ' (' + pet.species + ')'], ['Reason for visit', cond.name], '',
      ['Examination', lib.money(Number(amount) * 0.4)], ['Tests and treatment', lib.money(Number(amount) * 0.6)], '', ['Total paid', lib.money(amount)]]], {footer: provider + ', page'}); };
    var ok = function (name) { return /\.(pdf|jpe?g|png)$/i.test(name); };
    return {
      variants: ['default', 'button', 'drop', 'replaced', 'reject'],
      params: {uploader: UPLOADER[variant] || 'box'},
      data: {pets: pets, claim_types: types, categories: categories, months: MONTHS, years: ['2026', '2027']},
      kinds: ['claims', 'attachments'], refs: {claims: 'CLM'},
      faults: [{kind: 'ask', op: 'conditions', delay: 600}],
      seed_records: o.path === 'B' ? {claims: [Object.assign({id: 'r_seedclaim', ref: 'CLM-SEED01', status: 'draft', by: 'acct_owner', at: 0}, details)]} : {},
      ask: function (name, input) { if (name === 'conditions') return conditions.filter(function (c) { return c.category === input.category; }).map(function (c) { return {id: c.id, name: c.name}; }); },
      rule: function (kind, op, q, c) {
        if (kind === 'claims') { if (op === 'remove') return {refuse: 'not_allowed'}; var f = q.fields;
          if (op === 'add') f.status = 'draft';
          if (f.status === 'submitted' && !(c.records.attachments || []).some(function (a) { return a.claim === q.current.id; })) return {refuse: 'no_attachment'};
          if (f.status && ['draft', 'submitted'].indexOf(f.status) < 0) return {refuse: 'invalid'};
          if (f.amount !== undefined) f.amount = Number(f.amount);
          return {fields: f}; }
        if (kind === 'attachments') return op === 'update' ? {refuse: 'not_allowed'} : null;
      },
      accept: function (kind, meta) { if (kind !== 'attachments') return 'not_allowed'; if (!ok(meta.name)) return 'type'; if (meta.size > 5 * 1024 * 1024) return 'size'; return null; },
      file: function (key) { return key === 'bill' ? {bytes: bill(), name: 'vet-bill-' + invoice.slice(4) + '.pdf', type: 'application/pdf'} : key === 'bill_wrong' ? {bytes: bill(), name: 'vet-bill-' + invoice.slice(4) + '.heic', type: 'image/heic'} : null; },
      inputs: function () { return {pet: pet, type: type, category: cat, condition: cond, provider: provider, invoice_number: invoice, invoice_month: MONTHS[month], invoice_day: String(day), invoice_year: '2027', amount: amount,
        bill: {name: 'vet-bill-' + invoice.slice(4) + '.pdf', key: 'bill'}, wrong: {name: 'vet-bill-' + invoice.slice(4) + '.heic', key: 'bill_wrong'}, details: details}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

/* Lab site: c21-widgets (a booking form made of custom controls, and a long table worked from the keyboard). What the SITE holds
 * and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor
 * is asked to do. */
(function (root) {
  'use strict';
  var TOWNS = ['Springfield', 'Riverton', 'Lakewood', 'Fairview', 'Ashford', 'Milbrook', 'Kingsport', 'Brookhaven', 'Westfield', 'Glenwood', 'Oakdale', 'Harborview'];
  var PARTS = ['North', 'Northgate', 'North Annex', 'South', 'Central'];
  var FIRMS = ['Harbor Supply', 'Juniper Freight', 'Alder Tools', 'Birchline Foods', 'Cedar Print', 'Dover Glass', 'Elm Street Dental', 'Fenwick Motors'];
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  root.__LAB_SITES['c21-widgets'] = function (o, lib) {
    var r = lib.rng('c21:' + o.seed), variant = o.variant || 'default', branches = [], rows = [], i;
    TOWNS.forEach(function (t) { PARTS.forEach(function (p) { branches.push({id: r.id('br', 7), label: t + ' ' + p}); }); });
    branches = r.shuffle(branches);
    for (i = 0; i < 400; i++) rows.push({id: r.id('row', 7), label: 'Case 2027-' + ('000' + r.int(1, 480)).slice(-4) + ' · ' + r.pick(FIRMS), owner: r.pick(['Avery', 'Brooks', 'Chen', 'Diaz', 'Evans']), amount: r.int(120, 9800)});
    var m = r.int(1, 10), d = r.int(1, 12), iso = '2027-' + ('0' + (m + 1)).slice(-2) + '-' + ('0' + d).slice(-2);   // day 1-12: the day and month can be read both ways round
    var branch = r.pick(variant === 'auto_single' ? branches.filter(function (b) { return /(South|Central)$/.test(b.label); }) : branches), times = ['09:00', '10:30', '13:00', '14:30', '16:00'], slots = {};
    var slotsFor = function (b, date) { var k = b + date; if (!slots[k]) slots[k] = times.map(function (t) { return {id: lib.rng('c21:slot:' + o.seed + k + t).id('sl', 7), label: t}; }); return slots[k]; };
    var slot = slotsFor(branch.id, iso)[r.int(0, 4)], first = r.int(30, 45), second = first + r.int(180, 260);
    return {
      variants: ['default', 'reindex', 'auto_single', 'locale_gb'],
      params: {locale: variant === 'locale_gb' ? 'en-GB' : 'en-US', auto_single: variant === 'auto_single'},
      data: {opens_on: {year: 2027, month: m}, months: MONTHS, rows: rows, branch_count: branches.length},   // the calendar opens one month before the day a visitor is likely to want (month is 1-12)
      kinds: ['bookings', 'row_picks'], refs: {bookings: 'BKG'},
      ask: function (name, input, c) {
        if (name === 'branch_options') { var q = String(input.q || '').toLowerCase(), list = branches.filter(function (b) { return b.label.toLowerCase().indexOf(q) >= 0; });
          // asked again, the same options come back in another order: a redrawn list moves every option
          return (variant === 'reindex' ? lib.rng('c21:order:' + o.seed + ':' + c.nth).shuffle(list) : list).slice(0, 40); }
        if (name === 'slots') return /^\d{4}-\d\d-\d\d$/.test(String(input.date)) && branches.some(function (b) { return b.id === input.branch; }) ? slotsFor(input.branch, input.date) : [];
      },
      rule: function (kind, op, q) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        if (kind === 'bookings') { var f = q.fields; if (!/^\d{4}-\d\d-\d\d$/.test(String(f.date)) || !branches.some(function (b) { return b.id === f.branch; }) || !slotsFor(f.branch, f.date).some(function (s) { return s.id === f.slot; })) return {refuse: 'invalid'};
          return {fields: {date: f.date, branch: f.branch, slot: f.slot}}; }
        if (kind === 'row_picks') { var ids = (q.fields.rows || []).filter(function (x) { return rows.some(function (w) { return w.id === x; }); }); return ids.length ? {fields: {rows: ids.slice().sort()}} : {refuse: 'invalid'}; }
      },
      inputs: function () { return {date_iso: iso, date_words: d + ' ' + MONTHS[m] + ' 2027', branch: branch, branch_query: variant === 'auto_single' ? branch.label : branch.label.split(' ')[0], slot: slot,
        rows: [{id: rows[first].id, label: rows[first].label, down: first}, {id: rows[second].id, label: rows[second].label, down: second - first}]}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

window.__LAB_PREVIEW = {v: 3};
