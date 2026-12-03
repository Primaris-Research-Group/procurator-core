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
