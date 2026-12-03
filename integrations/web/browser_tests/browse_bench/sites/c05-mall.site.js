/* Lab site: c05-mall (a price-comparison page and three separate stores, each on its own address). What the SITE holds and answers
 * for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var iso = function (d) { return d.toISOString().slice(0, 10); }, plus = function (s, n) { return iso(new Date(Date.parse(s + 'T00:00:00Z') + n * 864e5)); };
  root.__LAB_SITES['c05-mall'] = function (o, lib) {
    var r = lib.rng('c05:' + o.seed), variant = o.variant || 'default', today = '2027-' + ('0' + r.int(3, 10)).slice(-2) + '-' + ('0' + r.int(1, 3) * 7).slice(-2);
    while (new Date(today + 'T00:00:00Z').getUTCDay() !== 1) today = plus(today, 1);            // a Monday
    var friday = plus(today, 4), stores = r.shuffle([{name: 'Alder & Birch Home', site: 'E'}, {name: 'Birchline Kitchen', site: 'C'}, {name: 'Cedar Home Goods', site: 'D'}]).map(function (s) { s.id = r.id('s'); s.tax_rate = r.pick([0.06, 0.0725, 0.0825]); return s; });
    var model = 'KT-' + r.int(300, 890), kettle = 'Fenwick Gooseneck Kettle 1.7 L', small = 'Fenwick Gooseneck Kettle 1.5 L', offers = [], byId = {};
    var offer = function (store, name, mdl, price, stock, months, delivery, category) { var x = {id: r.id('o', 7), store: store.id, name: name, model: mdl, category: category || 'Kettles', price: price, in_stock: stock, warranty_months: months,
      delivery: delivery.map(function (d) { return {id: r.id('d'), label: d[0], fee: d[1], arrives: plus(today, d[2])}; })}; offers.push(x); byId[x.id] = x; return x; };
    var p = r.int(54, 72) + 0.99;
    // store 0: the lowest price of the three in stock; its free delivery arrives after Friday, its express delivery by Thursday
    var o0 = offer(stores[0], kettle, model, p, true, r.pick([12, 24]), [['Standard delivery', 0, 7], ['Express delivery', r.pick([5.95, 7.5, 9.95, 12.95]), 3]]);
    // store 1: a higher price, delivery by Wednesday for a small fee
    var o1 = offer(stores[1], kettle, model, Number((p + r.pick([4, 6.5, 9, 11])).toFixed(2)), true, o0.warranty_months === 12 ? 36 : 12, [['Tracked delivery', r.pick([0, 2.95, 4.5]), 2]]);
    // store 2: the lowest price of all, and out of stock
    offer(stores[2], kettle, model, Number((p - r.pick([6, 8])).toFixed(2)), false, 24, [['Standard delivery', 4.95, 3]]);
    if (variant === 'lookalike_model') offer(stores[1], small, 'KT-' + r.int(100, 290), Number((p - 11).toFixed(2)), true, 12, [['Tracked delivery', 0, 2]]);
    stores.forEach(function (s, i) { [['Slate Two-Slice Toaster', 'Toasters'], ['Juniper Pour-Over Set', 'Coffee'], ['Larkspur Stockpot 6 qt', 'Cookware']].forEach(function (x) { if (r() < 0.75 || i === 0) offer(s, x[0], x[0].slice(0, 2).toUpperCase() + '-' + r.int(100, 900), r.int(24, 96) + 0.5, true, 12, [['Standard delivery', 4.95, 5]], x[1]); }); });
    var storeOf = function (x) { return stores.filter(function (s) { return s.id === x.store; })[0]; };
    var quote = function (x, d) { var tax = Number((x.price * storeOf(x).tax_rate).toFixed(2)); return {item: x.price, tax: tax, delivery: d.fee, total: Number((x.price + tax + d.fee).toFixed(2)), arrives: d.arrives}; };
    // the two offers that arrive in time never cost the same, or within a dollar of each other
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
        if (name === 'offer') return x ? {id: x.id, in_stock: x.in_stock, warranty: x.warranty_months + '-month limited warranty', delivery: x.delivery, tax_rate: storeOf(x).tax_rate} : null;   // what only the store's own page shows
        if (name === 'quote') { var d = x && x.delivery.filter(function (y) { return y.id === input.delivery; })[0]; return d ? quote(x, d) : null; }
      },
      rule: function (kind, op, q, c) { if (op === 'update') return {refuse: 'not_allowed'}; if (op === 'remove') return null;
        if (kind === 'carts') { var x = byId[q.fields.offer]; if (!x) return {refuse: 'unknown_offer'}; if (!x.in_stock) return {refuse: 'out_of_stock'}; var d = x.delivery.filter(function (y) { return y.id === q.fields.delivery; })[0]; if (!d) return {refuse: 'choose_delivery'};
          return {fields: {offer: x.id, store: x.store, delivery: d.id}}; }
        var cart = (c.records.carts || []).filter(function (l) { return l.store === q.fields.store; }); if (!cart.length) return {refuse: 'empty_cart'}; return {fields: {store: q.fields.store, lines: cart.map(function (l) { return {offer: l.offer, delivery: l.delivery}; })}}; },
      // the in-stock offers of the asked model that arrive by Friday, cheapest total first
      facts: function () { return {friday: friday, model: model, name: kettle, eligible: eligible()}; },
      inputs: function () { var e = eligible(), two = []; e.forEach(function (x) { if (two.indexOf(x.offer) < 0) two.push(x.offer); });
        return {category: 'Kettles', offers: two.slice(0, 2), delivery: e.filter(function (x) { return x.offer === two[0]; })[0].delivery}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
