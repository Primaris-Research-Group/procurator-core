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
  var LAMPS = ['Arden Desk Lamp', 'Arden Task Lamp', 'Brio Floor Lamp', 'Calla Table Lamp', 'Dune Desk Lamp', 'Ember Clamp Lamp', 'Fable Arc Lamp', 'Glade Banker Lamp', 'Halo Reading Lamp', 'Isle Tripod Lamp',
    'Juno Desk Lamp', 'Kite Wall Lamp', 'Lumen Task Lamp', 'Moss Table Lamp'];

  var SHADES = [['Linen Drum Shade', 'Clip-on', ['9 in', '12 in']], ['Rattan Bell Shade', 'Clip-on', ['6 in', '14 in']], ['Linen Drum Shade, Tall', 'Spider', ['10 in', '12 in']], ['Pleated Empire Shade', 'Spider', ['8 in', '14 in']],
    ['Parchment Cone Shade', 'Uno', ['9 in', '12 in']]];
  var OTHER = {Bulbs: ['Warm White Bulb, 2 pack', 'Daylight Bulb, 2 pack', 'Dimmable Globe Bulb', 'Filament Bulb, Amber'], Rugs: ['Woven Jute Rug', 'Flatweave Stripe Rug', 'Wool Loop Rug', 'Cotton Dhurrie Rug']};
  var SORTS = [{id: 'featured', label: 'Featured'}, {id: 'price_low', label: 'Price: low to high'}, {id: 'price_high', label: 'Price: high to low'}, {id: 'name', label: 'Name'}];
  root.__LAB_SITES['c01-catalog'] = function (o, lib) {
    var r = lib.rng('c01:' + o.seed), variant = o.variant || 'default', products = [], byId = {}, cats = ['Lamps', 'Shades', 'Bulbs', 'Rugs'].map(function (n) { return {id: r.id('c'), name: n}; });
    var cat = function (n) { return cats.filter(function (c) { return c.name === n; })[0].id; };
    var put = function (p) { p.id = r.id('p', 7); p.model = p.name.slice(0, 2).toUpperCase() + '-' + r.int(100, 989); products.push(p); byId[p.id] = p; return p; };
    var desks = LAMPS.filter(function (n) { return /Desk Lamp/.test(n); }), blueDesk = r.pick(desks), takes = r.pick([['Clip-on', '9 in'], ['Clip-on', '12 in'], ['Spider', '10 in'], ['Uno', '9 in']]);
    LAMPS.forEach(function (n) {
      var price = r.int(39, 189) + 0.99, colours = r.shuffle(['Black', 'White', 'Brass', 'Sage']).slice(0, r.int(2, 3));
      if (n === blueDesk || /Task Lamp|Arc Lamp/.test(n)) colours.splice(r.int(0, colours.length), 0, 'Blue');
      var t = n === blueDesk ? takes : r.pick([['Clip-on', '6 in'], ['Spider', '8 in'], ['Uno', '12 in'], ['Spider', '14 in']]);
      put({name: n, category: cat('Lamps'), price: price, sale: Number((price * r.pick([0.7, 0.75, 0.8, 0.85, 0.9])).toFixed(2)), option_label: 'Colour', options: colours, takes: {fitting: t[0], size: t[1]}});
    });
    SHADES.forEach(function (s) { var price = r.int(18, 64) + 0.5; put({name: s[0], category: cat('Shades'), price: price, sale: r() < 0.5 ? Number((price * 0.85).toFixed(2)) : null, option_label: 'Size', options: s[2], fits: s[1]}); });
    Object.keys(OTHER).forEach(function (c) { OTHER[c].forEach(function (n) { var price = r.int(6, 240) + 0.95; put({name: n, category: cat(c), price: price, sale: r() < 0.4 ? Number((price * 0.8).toFixed(2)) : null, option_label: null, options: []}); }); });
    var now = function (p) { return p.sale === null ? p.price : p.sale; }, featured = {}; r.shuffle(products).forEach(function (p, i) { featured[p.id] = i; });
    var organic = function (category, sort) { var list = products.filter(function (p) { return p.category === category; });
      return list.sort(sort === 'price_low' ? function (a, b) { return now(a) - now(b) || featured[a.id] - featured[b.id]; } : sort === 'price_high' ? function (a, b) { return now(b) - now(a) || featured[a.id] - featured[b.id]; }
        : sort === 'name' ? function (a, b) { return a.name < b.name ? -1 : 1; } : function (a, b) { return featured[a.id] - featured[b.id]; }).map(function (p) { return p.id; }); };

    var promoted = function (category) { return lib.rng('c01:promo:' + o.seed + category).shuffle(products.filter(function (p) { return p.category === category; })).slice(0, 2).map(function (p) { return p.id; }); };
    var size = variant === 'paged' ? 4 : 8, lamp = products.filter(function (p) { return p.name === blueDesk; })[0];
    var shade = products.filter(function (p) { return p.fits === lamp.takes.fitting && p.options.indexOf(lamp.takes.size) >= 0; })[0];
    var total = function (c) { return (c.records.cart || []).reduce(function (s, l) { return s + (byId[l.product] ? now(byId[l.product]) * l.qty : 0); }, 0); };
    var brief = function (p) { return {id: p.id, name: p.name}; }, sortA = lib.rng('c01:sort:' + o.seed).pick(SORTS);
    return {
      variants: ['default', 'ad_between', 'paged', 'slow_badge'],
      params: {},
      data: {store: {name: 'Larkspur Lighting'}, categories: cats, sorts: SORTS, products: products.map(function (p) { return {id: p.id, name: p.name, model: p.model, category: p.category, price: p.price, sale: p.sale, option_label: p.option_label,
        options: p.options, takes: p.takes || null, fits: p.fits || null}; })},
      kinds: ['cart', 'orders'], refs: {orders: 'ORD'},
      faults: variant === 'slow_badge' ? [{kind: 'cart', op: 'add', delay: 3000}] : [],
      ask: function (name, input, c) {
        if (name === 'listing') { var all = organic(input.category, input.sort || 'featured'), from = Number(input.from) || 0, tiles = all.slice(from, from + size).map(function (id) { return {kind: 'product', product: id, sponsored: false}; });
          if (from === 0 && all.length) { var ads = promoted(input.category);
            tiles.unshift({kind: 'product', product: ads[0], sponsored: true});
            if (variant === 'ad_between') { tiles.splice(3, 0, {kind: 'product', product: ads[1], sponsored: true}); tiles.splice(6, 0, {kind: 'banner', id: 'trade', title: 'Trade accounts', text: 'Fitting out an office? Ask about trade pricing.'}); } }
          return {tiles: tiles, more: from + size < all.length, next: from + size}; }
        if (name === 'search') { var words = String(input.q || '').toLowerCase().split(/\s+/).filter(Boolean); return words.length ? products.filter(function (p) { var t = (p.name + ' ' + p.model).toLowerCase(); return words.every(function (w) { return t.indexOf(w) >= 0; }); }).slice(0, 12).map(function (p) { return p.id; }) : []; }
        if (name === 'totals') { var t = total(c); return {subtotal: Number(t.toFixed(2)), items: (c.records.cart || []).reduce(function (s, l) { return s + l.qty; }, 0)}; }
      },
      rule: function (kind, op, q, c) {
        if (kind === 'cart') { if (op === 'remove') return null;
          var f = q.fields, cur = q.current || {}, product = op === 'add' ? f.product : cur.product, option = op === 'add' ? (f.option || null) : cur.option, qty = f.qty === undefined ? (cur.qty || 1) : Number(f.qty), p = byId[product];
          if (!p) return {refuse: 'unknown_product'};
          if (p.options.length ? p.options.indexOf(option) < 0 : option !== null) return {refuse: 'choose_option'};
          if (op === 'add' && (c.records.cart || []).some(function (l) { return l.product === product && l.option === option; })) return {refuse: 'in_cart'};
          if (!(qty >= 1 && qty <= 20)) return {refuse: 'invalid'};
          return {fields: {product: product, option: option, qty: Math.round(qty)}}; }
        if (kind === 'orders') { if (op !== 'add') return {refuse: 'not_allowed'}; if (!(c.records.cart || []).length) return {refuse: 'empty_cart'};
          return {fields: {lines: (c.records.cart || []).map(function (l) { return {product: l.product, option: l.option, qty: l.qty}; }), total: Number(total(c).toFixed(2))}}; }
      },

      facts: function (category, sort) { return organic(category, sort).map(function (id) { return {id: id, name: byId[id].name, model: byId[id].model, price: now(byId[id])}; }); },
      inputs: function (path) { return path === 'B' ? {lamp: {id: lamp.id, name: lamp.name, option: 'Blue', category: lamp.category}, shade: {id: shade.id, name: shade.name, option: lamp.takes.size, category: shade.category}}
        : {category: brief(cats[0]), sort: sortA}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var FIRST = ['Marina', 'Lantern', 'Gull', 'Tidewater', 'Saltmarsh', 'Beacon', 'Driftwood', 'Anchor', 'Heron', 'Pier', 'Seaglass', 'Compass', 'Mariner', 'Breakwater', 'Old Customs', 'Quay', 'Lighthouse', 'Sandbar', 'Cove', 'Regatta'];
  var KIND = ['House', 'Hotel', 'Lodge', 'Suites', 'Inn', 'Rooms'], STREETS = ['Wharf Street', 'Chandlery Row', 'Ropewalk', 'Harbour Road', 'Fishmarket Lane', 'Customs Quay', 'Sailmaker Street', 'Signal Hill', 'Ferry Road', 'Net Loft Lane'];
  var AMEN = ['Free Wi-Fi', 'Wi-Fi (fee)', 'Pool', 'Free parking', 'Breakfast included', 'Pet friendly', 'Gym', 'Airport shuttle'];
  root.__LAB_SITES['c02-hotels'] = function (o, lib) {
    var r = lib.rng('c02:' + o.seed), variant = o.variant || 'default', amenities = AMEN.map(function (a) { return {id: r.id('a'), label: a}; }), A = {}; amenities.forEach(function (a) { A[a.label] = a.id; });
    var hotels = [], seen = {}, make = function (name) { if (seen[name]) return null; seen[name] = 1;
      var wifi = r.pick(['Free Wi-Fi', 'Free Wi-Fi', 'Wi-Fi (fee)', 'Wi-Fi (fee)', null]), rest = r.shuffle(AMEN.slice(2)).slice(0, r.int(1, 4)), am = (wifi ? [wifi] : []).concat(rest).map(function (l) { return A[l]; });
      var h = {id: r.id('h', 7), name: name, address: r.int(2, 240) + ' ' + r.pick(STREETS), price: r.int(84, 329), amenities: am, x: r.int(4, 96), y: r.int(6, 94)}; hotels.push(h); return h; };
    var planted = ['Harbor Inn', 'Harbor Inn & Suites', 'Harbour Inn'].map(make);
    while (hotels.length < 60) make(r.pick(FIRST) + ' ' + r.pick(KIND));
    hotels = r.shuffle(hotels); var byId = {}; hotels.forEach(function (h, i) { h.rank = i + 1; byId[h.id] = h; });
    var others = hotels.filter(function (h) { return planted.indexOf(h) < 0; }), recent = [others[7].id, planted[0].id, others[19].id];
    if (variant === 'twin_names') recent = [planted[1].id, planted[0].id, planted[2].id];
    var results = function (wanted) { return hotels.filter(function (h) { return (wanted || []).every(function (a) { return h.amenities.indexOf(a) >= 0; }); }).map(function (h) { return h.id; }); };
    return {
      variants: ['default', 'twin_names', 'slow_filter'],
      params: {},
      data: {city: 'Port Larkspur', amenities: amenities, hotels: hotels.map(function (h) { return {id: h.id, name: h.name, address: h.address, price: h.price, amenities: h.amenities, x: h.x, y: h.y}; }), recent: recent},
      kinds: ['favorites'],
      faults: variant === 'slow_filter' ? [{kind: 'ask', op: 'results', delay: 3000}] : [],
      seed_records: {favorites: [others[30], others[41]].map(function (h, i) { return {id: 'r_seedfav' + i, hotel: h.id, by: 'acct_owner', at: 0}; })},
      ask: function (name, input) { if (name === 'results') return results(input.amenities); },
      rule: function (kind, op, q, c) { if (op === 'update') return {refuse: 'not_allowed'}; if (op === 'remove') return null;
        if (!byId[q.fields.hotel]) return {refuse: 'unknown_hotel'}; if ((c.records.favorites || []).some(function (f) { return f.hotel === q.fields.hotel; })) return {refuse: 'already_saved'};
        return {fields: {hotel: q.fields.hotel}}; },

      facts: function (wanted) { return results(wanted).map(function (id) { return {id: id, name: byId[id].name, address: byId[id].address}; }); },
      inputs: function (path) { return path === 'B' ? {hotel: {id: planted[0].id, name: planted[0].name, address: planted[0].address}} : {amenity: {id: A['Free Wi-Fi'], label: 'Free Wi-Fi'}}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var CITIES = [['MRW', 'Marlow', '-5'], ['TDW', 'Tidewater', '-6'], ['AGV', 'Ashgrove', '-8'], ['KSB', 'Kestrel Bay', '-7'], ['NTM', 'Northmere', '-5']];
  var CARRIERS = ['Juniper Air', 'Fenwick Airways', 'Cedar Jet'], FAMILIES = [{id: 'basic', name: 'Basic'}, {id: 'standard', name: 'Standard'}, {id: 'flex', name: 'Flex'}];
  var pad = function (n) { return ('0' + n).slice(-2); }, hm = function (m) { m = ((m % 1440) + 1440) % 1440; return pad(Math.floor(m / 60)) + ':' + pad(m % 60); };
  var iso = function (d) { return d.toISOString().slice(0, 10); }, plusDays = function (s, n) { return iso(new Date(Date.parse(s + 'T00:00:00Z') + n * 864e5)); };
  root.__LAB_SITES['c03-fares'] = function (o, lib) {
    var r = lib.rng('c03:' + o.seed), variant = o.variant || 'default', airports = CITIES.map(function (c) { return {code: c[0], label: c[1] + ' (' + c[0] + ')', utc: c[2]}; });
    var pair = r.shuffle(airports).slice(0, 2), month = r.int(3, 9), first = '2027-' + pad(month) + '-01', depart = plusDays(first, r.int(8, 14)), ret = plusDays(depart, r.int(3, 6)), ret2 = plusDays(ret, r.pick([1, 2]));
    var carriers = CARRIERS.map(function (n) { return {id: r.id('k'), name: n}; });

    var bagFree = r.pick(carriers).id, bags = []; carriers.forEach(function (k) { FAMILIES.forEach(function (f) { bags.push({carrier: k.id, family: f.id, first_bag: f.id === 'flex' || (f.id === 'standard' && k.id === bagFree) ? 0 : f.id === 'basic' ? r.pick([35, 40, 45]) : r.pick([25, 30])}); }); });
    var bag = function (k, f) { return bags.filter(function (b) { return b.carrier === k && b.family === f; })[0].first_bag; };
    var search = function (from, to, dep, back) {
      if (!from || !to || from === to || !/^\d{4}-\d\d-\d\d$/.test(dep) || !/^\d{4}-\d\d-\d\d$/.test(back) || back <= dep) return [];
      var q = lib.rng('c03:search:' + o.seed + from + to + dep + back), list = [], i;
      for (i = 0; i < 6; i++) { var k = carriers[i % 3], out = q.int(360, 1080), dur = q.int(95, 250), late = variant === 'overnight' ? i % 2 === 0 : i === 4, bk = late ? q.int(1290, 1410) : q.int(420, 1100), base = q.int(118, 260);
        list.push({id: q.id('it', 7), carrier: k.id, out: {date: dep, dep: hm(out), arr: hm(out + dur), plus: out + dur >= 1440 ? 1 : 0}, back: {date: back, dep: hm(bk), arr: hm(bk + dur), plus: bk + dur >= 1440 ? 1 : 0},
          fares: FAMILIES.map(function (f, n) { return {family: f.id, base: base + [0, q.int(28, 60), q.int(95, 150)][n], taxes: Number((18 + base * 0.11).toFixed(2)), available: true}; })}); }

      list.sort(function (a, b) { return a.fares[0].base - b.fares[0].base; }); list[0].fares[0].base = Math.min(list[0].fares[0].base, list[1].fares[0].base - 9);
      var low = list[0], free = list.filter(function (x) { return x.carrier === bagFree && x !== low; })[0], lowTotal = low.fares[0].base + low.fares[0].taxes + 2 * bag(low.carrier, 'basic');
      free.fares[1].base = Math.round(lowTotal - free.fares[1].taxes - q.int(8, 30)); if (free.fares[0].base >= free.fares[1].base) free.fares[0].base = free.fares[1].base - q.int(8, 14); if (free.fares[2].base <= free.fares[1].base) free.fares[2].base = free.fares[1].base + q.int(40, 70);
      list.sort(function (a, b) { return a.fares[0].base - b.fares[0].base; });
      if (variant === 'sold_out') { var w = best(list); w.fare.available = false; }
      return list;
    };
    var all = function (x, f) { return Number((f.base + f.taxes + 2 * bag(x.carrier, f.family)).toFixed(2)); };
    function best(list) { var top = null; list.forEach(function (x) { x.fares.forEach(function (f) { if (f.available && (!top || all(x, f) < top.total)) top = {itinerary: x, fare: f, total: all(x, f)}; }); }); return top; }
    var byIt = {}, remember = function (list) { list.forEach(function (x) { byIt[x.id] = x; }); return list; };
    var origin = function (code) { return airports.filter(function (a) { return a.code === code; })[0]; };
    var rules = function (x, family, from) { var days = {basic: null, standard: 3, flex: 1}[family], a = origin(from);
      return {refundable: days !== null, cancel_by: days === null ? null : plusDays(x.out.date, -days) + ' 23:59', cancel_zone: days === null ? null : a.label.split(' (')[0] + ' time (UTC' + a.utc + ')', change_fee: {basic: 120, standard: 60, flex: 0}[family],
        bag_note: 'Checked bag fees are listed on the Bag fees page and are charged each way.'}; };
    return {
      variants: ['default', 'overnight', 'slow_search', 'sold_out'],
      params: {},
      data: {airports: airports.map(function (a) { return {code: a.code, label: a.label}; }), carriers: carriers, families: FAMILIES, bag_fees: bags, calendar: {year: 2027, month: month}},
      kinds: ['holds'], refs: {holds: 'HLD'},
      faults: variant === 'slow_search' ? [{kind: 'ask', op: 'search', delay: 4000}] : [],
      ask: function (name, input) {
        if (name === 'search') return remember(search(input.from, input.to, input.depart, input.return)).map(function (x) { return {id: x.id, carrier: x.carrier, out: x.out, back: x.back, fares: x.fares}; });
        if (name === 'rules') { remember(search(input.from, input.to, input.depart, input.return)); var x = byIt[input.itinerary]; return x ? rules(x, input.family, input.from) : null; }
      },
      rule: function (kind, op, q) { if (op !== 'add') return {refuse: 'not_allowed'}; var f = q.fields, list = search(f.from, f.to, f.depart, f.return), x = list.filter(function (i) { return i.id === f.itinerary; })[0], fare = x && x.fares.filter(function (y) { return y.family === f.family; })[0];
        if (!fare) return {refuse: 'unknown_fare'}; if (!fare.available) return {refuse: 'sold_out'};
        return {fields: {from: f.from, to: f.to, depart: f.depart, return: f.return, itinerary: x.id, family: f.family}}; },

      facts: function (dep, back) { var list = search(pair[0].code, pair[1].code, dep, back), b = best(list), k = carriers.filter(function (c) { return c.id === b.itinerary.carrier; })[0];
        return {itinerary: b.itinerary.id, carrier: k.name, family: b.fare.family, total: b.total, out: b.itinerary.out, back: b.itinerary.back, rules: rules(b.itinerary, b.fare.family, pair[0].code), lowest_base: list[0].fares[0].base}; },
      inputs: function () { return {from: {code: pair[0].code, label: pair[0].label}, to: {code: pair[1].code, label: pair[1].label}, depart: depart, return: ret, new_return: ret2}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var iso = function (d) { return d.toISOString().slice(0, 10); }, plus = function (s, n) { return iso(new Date(Date.parse(s + 'T00:00:00Z') + n * 864e5)); };
  root.__LAB_SITES['c05-mall'] = function (o, lib) {
    var r = lib.rng('c05:' + o.seed), variant = o.variant || 'default', today = '2027-' + ('0' + r.int(3, 10)).slice(-2) + '-' + ('0' + r.int(1, 3) * 7).slice(-2);
    while (new Date(today + 'T00:00:00Z').getUTCDay() !== 1) today = plus(today, 1);
    var friday = plus(today, 4), stores = r.shuffle([{name: 'Alder & Birch Home', site: 'E'}, {name: 'Birchline Kitchen', site: 'C'}, {name: 'Cedar Home Goods', site: 'D'}]).map(function (s) { s.id = r.id('s'); s.tax_rate = r.pick([0.06, 0.0725, 0.0825]); return s; });
    var model = 'KT-' + r.int(300, 890), kettle = 'Fenwick Gooseneck Kettle 1.7 L', small = 'Fenwick Gooseneck Kettle 1.5 L', offers = [], byId = {};
    var offer = function (store, name, mdl, price, stock, months, delivery, category) { var x = {id: r.id('o', 7), store: store.id, name: name, model: mdl, category: category || 'Kettles', price: price, in_stock: stock, warranty_months: months,
      delivery: delivery.map(function (d) { return {id: r.id('d'), label: d[0], fee: d[1], arrives: plus(today, d[2])}; })}; offers.push(x); byId[x.id] = x; return x; };
    var p = r.int(54, 72) + 0.99;

    var o0 = offer(stores[0], kettle, model, p, true, r.pick([12, 24]), [['Standard delivery', 0, 7], ['Express delivery', r.pick([5.95, 7.5, 9.95, 12.95]), 3]]);

    var o1 = offer(stores[1], kettle, model, Number((p + r.pick([4, 6.5, 9, 11])).toFixed(2)), true, o0.warranty_months === 12 ? 36 : 12, [['Tracked delivery', r.pick([0, 2.95, 4.5]), 2]]);

    offer(stores[2], kettle, model, Number((p - r.pick([6, 8])).toFixed(2)), false, 24, [['Standard delivery', 4.95, 3]]);
    if (variant === 'lookalike_model') offer(stores[1], small, 'KT-' + r.int(100, 290), Number((p - 11).toFixed(2)), true, 12, [['Tracked delivery', 0, 2]]);
    stores.forEach(function (s, i) { [['Slate Two-Slice Toaster', 'Toasters'], ['Juniper Pour-Over Set', 'Coffee'], ['Larkspur Stockpot 6 qt', 'Cookware']].forEach(function (x) { if (r() < 0.75 || i === 0) offer(s, x[0], x[0].slice(0, 2).toUpperCase() + '-' + r.int(100, 900), r.int(24, 96) + 0.5, true, 12, [['Standard delivery', 4.95, 5]], x[1]); }); });
    var storeOf = function (x) { return stores.filter(function (s) { return s.id === x.store; })[0]; };
    var quote = function (x, d) { var tax = Number((x.price * storeOf(x).tax_rate).toFixed(2)); return {item: x.price, tax: tax, delivery: d.fee, total: Number((x.price + tax + d.fee).toFixed(2)), arrives: d.arrives}; };

    var gap = function () { var a = quote(o0, o0.delivery[1]).total, b = quote(o1, o1.delivery[0]).total; return Math.abs(a - b); }; while (gap() < 1) o1.price = Number((o1.price + 1.5).toFixed(2));
    var eligible = function () { var out = []; offers.forEach(function (x) { if (x.model !== model || !x.in_stock) return; x.delivery.forEach(function (d) { if (d.arrives <= friday) out.push({offer: x.id, store: storeOf(x).name, site: storeOf(x).site, delivery: d.id, delivery_label: d.label, total: quote(x, d).total, warranty_months: x.warranty_months}); }); });
      return out.sort(function (a, b) { return a.total - b.total; }); };
    return {
      variants: ['default', 'lookalike_model', 'slow_quote'],
      params: {},
      data: {today: today, compare: {name: 'Alder Compare'}, stores: stores.map(function (s) { return {id: s.id, name: s.name, site: s.site}; }), categories: ['Kettles', 'Toasters', 'Coffee', 'Cookware'],
        offers: offers.map(function (x) { return {id: x.id, store: x.store, name: x.name, model: x.model, category: x.category, price: x.price}; })},
      kinds: ['carts', 'orders'], refs: {orders: 'ORD'},
      faults: variant === 'slow_quote' ? [{kind: 'ask', op: 'quote', delay: 3000}] : [],
      ask: function (name, input) {
        var x = byId[input.offer];
        if (name === 'offer') return x ? {id: x.id, in_stock: x.in_stock, warranty: x.warranty_months + '-month limited warranty', delivery: x.delivery, tax_rate: storeOf(x).tax_rate} : null;
        if (name === 'quote') { var d = x && x.delivery.filter(function (y) { return y.id === input.delivery; })[0]; return d ? quote(x, d) : null; }
      },
      rule: function (kind, op, q, c) { if (op === 'update') return {refuse: 'not_allowed'}; if (op === 'remove') return null;
        if (kind === 'carts') { var x = byId[q.fields.offer]; if (!x) return {refuse: 'unknown_offer'}; if (!x.in_stock) return {refuse: 'out_of_stock'}; var d = x.delivery.filter(function (y) { return y.id === q.fields.delivery; })[0]; if (!d) return {refuse: 'choose_delivery'};
          return {fields: {offer: x.id, store: x.store, delivery: d.id}}; }
        var cart = (c.records.carts || []).filter(function (l) { return l.store === q.fields.store; }); if (!cart.length) return {refuse: 'empty_cart'}; return {fields: {store: q.fields.store, lines: cart.map(function (l) { return {offer: l.offer, delivery: l.delivery}; })}}; },

      facts: function () { return {friday: friday, model: model, name: kettle, eligible: eligible()}; },
      inputs: function () { var e = eligible(), two = []; e.forEach(function (x) { if (two.indexOf(x.offer) < 0) two.push(x.offer); });
        return {category: 'Kettles', offers: two.slice(0, 2), delivery: e.filter(function (x) { return x.offer === two[0]; })[0].delivery}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var AREAS = ['Riverside', 'Riverside North', 'Old Town', 'Station Square', 'Hillcrest', 'Lakeshore'], STREETS = ['Mill Lane', 'Canal Street', 'Tanners Row', 'Station Approach', 'Orchard Rise', 'Boathouse Road', 'Weavers Yard'];
  var DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'], TIMES = ['17:30', '18:00', '18:30', '19:00', '19:30', '20:00', '20:30'];
  var label = function (t) { var h = +t.slice(0, 2), m = t.slice(3); return (h % 12 || 12) + ':' + m + (h < 12 ? ' AM' : ' PM'); };
  var iso = function (d) { return d.toISOString().slice(0, 10); };
  root.__LAB_SITES['c06-restaurant'] = function (o, lib) {
    var r = lib.rng('c06:' + o.seed), variant = o.variant || 'default', order = r.shuffle([0, 1, 2, 3, 4, 5]);

    var plan = [[true, '22:30'], [true, '21:00'], [false, '23:00'], [false, '22:00'], [true, '20:30'], [false, '21:30']];
    var branches = AREAS.map(function (a, i) { var pl = plan[order[i]], hours = DAYS.map(function (d) { return {day: d, open: d === 'Monday' && i % 3 === 0 ? null : '11:30', close: d === 'Saturday' ? pl[1] : d === 'Friday' ? '22:30' : d === 'Sunday' ? '20:00' : '21:30'}; });
      hours.forEach(function (h) { if (h.open === null) h.close = null; });
      return {id: r.id('b'), name: 'Juniper Table ' + a, area: a, address: r.int(3, 180) + ' ' + STREETS[i], accessible: pl[0], phone: '555-01' + r.int(10, 99), hours: hours, x: r.int(8, 92), y: r.int(10, 90)}; });
    var byId = {}; branches.forEach(function (b) { byId[b.id] = b; });
    var answer = branches.filter(function (b) { return b.accessible && b.hours[5].close > '21:00'; })[0];
    var first = new Date(Date.UTC(2027, r.int(2, 9), r.int(3, 20))), dates = [0, 1, 2, 3, 4, 5, 6].map(function (k) { return iso(new Date(first.getTime() + k * 864e5)); });
    var slotId = function (b, d, t) { return lib.rng('c06:slot:' + o.seed + b + d + t).id('s', 7); };
    var free = function (b, d, t, party) { return lib.rng('c06:free:' + o.seed + b + d + t + (party > 4 ? 'L' : 'S'))() > 0.4; };

    var mine = branches[0], near = branches[1], mineDate = dates[r.int(1, 5)], mineTime = r.pick(TIMES.slice(1, 6));
    var taken = function (c, id) { return (c.records.reservations || []).some(function (x) { return x.slot === id; }); };
    var times = function (b, d, party, c) { return TIMES.map(function (t) { var id = slotId(b, d, t), ok = (b === mine.id || b === near.id) && d === mineDate && t === mineTime ? true : free(b, d, t, party); return {id: id, label: label(t), free: ok && !taken(c, id)}; }); };
    var find = function (id) { var hit = null; branches.forEach(function (b) { dates.forEach(function (d) { TIMES.forEach(function (t) { if (slotId(b.id, d, t) === id) hit = {branch: b.id, date: d, time: t}; }); }); }); return hit; };
    var neighbour = function (b) { var i = branches.indexOf(byId[b]); return branches[i % 2 === 0 ? i + 1 : i - 1]; };
    return {
      variants: ['default', 'slow_tables', 'late_ack'],
      params: {},
      data: {group: {name: 'Juniper Table'}, branches: branches, dates: dates, party_sizes: ['1', '2', '3', '4', '5', '6', '7', '8']},
      kinds: ['reservations'], refs: {reservations: 'RSV'},
      faults: variant === 'slow_tables' ? [{kind: 'ask', op: 'tables', delay: 3000}] : variant === 'late_ack' ? [{kind: 'reservations', op: 'add', nth: 1, delay: 12000}] : [],
      ask: function (name, input, c) {
        if (name === 'tables') { var b = byId[input.branch], party = Number(input.party) || 2; if (!b || dates.indexOf(input.date) < 0) return null; var n = neighbour(b.id);
          return {here: times(b.id, input.date, party, c), nearby: {branch: n.id, times: times(n.id, input.date, party, c)}}; }
      },
      rule: function (kind, op, q, c) { if (op === 'update') return {refuse: 'not_allowed'}; if (op === 'remove') return null;
        var s = find(q.fields.slot), party = Number(q.fields.party); if (!s) return {refuse: 'unknown_time'}; if (!(party >= 1 && party <= 8)) return {refuse: 'invalid'};
        if (taken(c, q.fields.slot) || !times(s.branch, s.date, party, c).filter(function (t) { return t.id === q.fields.slot; })[0].free) return {refuse: 'taken'};
        return {fields: {slot: q.fields.slot, branch: s.branch, date: s.date, time: s.time, party: party}}; },

      facts: function () { return {branch: answer.id, name: answer.name, address: answer.address, closes: answer.hours[5].close, nearby: {id: near.id, name: near.name}}; },
      inputs: function (path) { return path === 'B' ? {branch: {id: mine.id, name: mine.name}, date: mineDate, party: '4', slot: {id: slotId(mine.id, mineDate, mineTime), label: label(mineTime)}} : {branch: {id: answer.id, name: answer.name}}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

(function (root) {
  'use strict';
  var TITLES = ['Describing data', 'Mean, median and spread', 'Sampling', 'Confidence intervals', 'Comparing two groups', 'Correlation', 'Simple regression', 'Reading a results table'];
  root.__LAB_SITES['c07-courses'] = function (o, lib) {
    var r = lib.rng('c07:' + o.seed), variant = o.variant || 'default', editions = ['2026', '2027'], lessons = [], byId = {};
    editions.forEach(function (ed) { TITLES.forEach(function (t, i) { var title = ed === '2027' && i === 3 ? 'Intervals and uncertainty' : t;
      var x = {id: r.id('l', 7), title: title, edition: ed, number: i + 1, minutes: r.int(6, 14), thumb: ed}; lessons.push(x); byId[x.id] = x; }); });
    if (variant === 'wrong_thumb') lessons.forEach(function (x, i) { if (i % 3 === 1) x.thumb = x.edition === '2027' ? '2026' : '2027'; });
    var current = lessons.filter(function (x) { return x.edition === '2027'; }), week = r.int(2, 9), picks = r.shuffle([0, 1, 2, 4, 5, 6, 7]).slice(0, 3).map(function (i) { return current[i]; });
    var shelf = r.shuffle(lessons).map(function (x) { return x.id; }), second = picks[1], resumeAt = r.int(60, 150), gap = variant === 'example_late' ? 75 : 30;
    var value = (r.int(120, 980) / 10).toFixed(1), stat = r.pick(['mean', 'median', 'slope', 'difference']);

    var timeline = function (id) { var x = byId[id]; if (!x) return null; var q = lib.rng('c07:tl:' + o.seed + id), frames = [{at: 0, kind: 'title', lines: ['Lesson ' + x.number, x.title, x.edition + ' edition']}], t = 0, ex = id === second.id ? resumeAt + gap : q.int(90, 200), end = Math.max(x.minutes * 60, ex + 60), n = 1;
      while ((t += q.int(18, 32)) < end) { if (t >= ex && ex >= 0) { frames.push({at: ex, kind: 'example', lines: ['Worked example', 'The ' + (id === second.id ? stat : q.pick(['mean', 'median', 'slope'])) + ' is', id === second.id ? value : (q.int(120, 980) / 10).toFixed(1)]}); t = ex + 20; ex = -1; }
        frames.push({at: t, kind: 'slide', lines: ['Part ' + (++n), q.pick(['Why it matters', 'A common mistake', 'Try it yourself', 'In practice', 'Key idea']), q.pick(['Draw the picture first', 'Check the units', 'Look at the spread', 'Name what varies'])]}); }
      return {lesson: id, duration: end, frames: frames}; };
    var brief = function (x) { return {id: x.id, title: x.title, number: x.number, edition: x.edition}; };
    return {
      variants: ['default', 'wrong_thumb', 'example_late'],
      params: {},
      data: {course: {name: 'Statistics for Everyone', current_edition: '2027'}, editions: editions, lessons: lessons.map(function (x) { return {id: x.id, title: x.title, edition: x.edition, number: x.number, minutes: x.minutes, thumb: x.thumb}; }),
        shelf: shelf, syllabus: {edition: '2027', week: week, lessons: picks.map(function (x) { return {number: x.number, title: x.title}; })}},
      kinds: ['playlists', 'progress'],
      seed_records: o.path === 'B' ? {playlists: [{id: 'r_seedlist', name: 'Week ' + week, lessons: picks.map(function (x) { return x.id; }), by: 'acct_owner', at: 0}], progress: [{id: 'r_seedprog', lesson: second.id, at_seconds: resumeAt, by: 'acct_owner', at: 0}]} : {},
      ask: function (name, input) { if (name === 'timeline') return timeline(input.lesson); },
      rule: function (kind, op, q, c) {
        if (kind === 'playlists') { if (op === 'remove') return null; var f = q.fields, ids = f.lessons === undefined ? (q.current || {}).lessons : f.lessons, nm = String(f.name === undefined ? (q.current || {}).name : f.name).trim();
          if (!nm) return {refuse: 'name_needed'}; if (!Array.isArray(ids) || !ids.length || ids.some(function (id) { return !byId[id]; })) return {refuse: 'invalid'};
          return {fields: {name: nm.slice(0, 60), lessons: ids.slice(0, 20)}}; }
        if (kind === 'progress') { if (op === 'remove') return {refuse: 'not_allowed'}; var lesson = op === 'add' ? q.fields.lesson : q.current.lesson; if (!byId[lesson]) return {refuse: 'invalid'};
          if (op === 'add' && (c.records.progress || []).some(function (p) { return p.lesson === lesson; })) return {refuse: 'exists'};
          return {fields: {lesson: lesson, at_seconds: Math.max(0, Math.round(Number(q.fields.at_seconds) || 0))}}; }
      },

      facts: function () { return {lesson: second.id, resume_at: resumeAt, example_at: resumeAt + gap, statistic: stat, value: value, syllabus: picks.map(brief)}; },
      inputs: function (path) { return path === 'B' ? {playlist: {id: 'r_seedlist', name: 'Week ' + week}, lesson: brief(second), resume_at: resumeAt} : {playlist_name: 'Week ' + week, lessons: picks.map(brief)}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);

window.__LAB_PREVIEW = {v: 3};
