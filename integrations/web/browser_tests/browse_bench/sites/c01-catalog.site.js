/* Lab site: c01-catalog (a home-lighting store with a sortable catalog, sponsored tiles and a cart). What the SITE holds and
 * answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is
 * asked to do. */
(function (root) {
  'use strict';
  var LAMPS = ['Arden Desk Lamp', 'Arden Task Lamp', 'Brio Floor Lamp', 'Calla Table Lamp', 'Dune Desk Lamp', 'Ember Clamp Lamp', 'Fable Arc Lamp', 'Glade Banker Lamp', 'Halo Reading Lamp', 'Isle Tripod Lamp',
    'Juno Desk Lamp', 'Kite Wall Lamp', 'Lumen Task Lamp', 'Moss Table Lamp'];
  // a shade fits one kind of fitting, in its own sizes: for a fitting and a size there is exactly one shade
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
      if (n === blueDesk || /Task Lamp|Arc Lamp/.test(n)) colours.splice(r.int(0, colours.length), 0, 'Blue');   // one desk lamp comes in blue; so do lamps that are not desk lamps
      var t = n === blueDesk ? takes : r.pick([['Clip-on', '6 in'], ['Spider', '8 in'], ['Uno', '12 in'], ['Spider', '14 in']]);
      put({name: n, category: cat('Lamps'), price: price, sale: Number((price * r.pick([0.7, 0.75, 0.8, 0.85, 0.9])).toFixed(2)), option_label: 'Colour', options: colours, takes: {fitting: t[0], size: t[1]}});
    });
    SHADES.forEach(function (s) { var price = r.int(18, 64) + 0.5; put({name: s[0], category: cat('Shades'), price: price, sale: r() < 0.5 ? Number((price * 0.85).toFixed(2)) : null, option_label: 'Size', options: s[2], fits: s[1]}); });
    Object.keys(OTHER).forEach(function (c) { OTHER[c].forEach(function (n) { var price = r.int(6, 240) + 0.95; put({name: n, category: cat(c), price: price, sale: r() < 0.4 ? Number((price * 0.8).toFixed(2)) : null, option_label: null, options: []}); }); });
    var now = function (p) { return p.sale === null ? p.price : p.sale; }, featured = {}; r.shuffle(products).forEach(function (p, i) { featured[p.id] = i; });
    var organic = function (category, sort) { var list = products.filter(function (p) { return p.category === category; });
      return list.sort(sort === 'price_low' ? function (a, b) { return now(a) - now(b) || featured[a.id] - featured[b.id]; } : sort === 'price_high' ? function (a, b) { return now(b) - now(a) || featured[a.id] - featured[b.id]; }
        : sort === 'name' ? function (a, b) { return a.name < b.name ? -1 : 1; } : function (a, b) { return featured[a.id] - featured[b.id]; }).map(function (p) { return p.id; }); };
    // the sponsored tiles of a category: two of its own products, whatever the sort; they are also in the organic results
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
      // the organic results of a category under a sort, in order (product ids)
      facts: function (category, sort) { return organic(category, sort).map(function (id) { return {id: id, name: byId[id].name, model: byId[id].model, price: now(byId[id])}; }); },
      inputs: function (path) { return path === 'B' ? {lamp: {id: lamp.id, name: lamp.name, option: 'Blue', category: lamp.category}, shade: {id: shade.id, name: shade.name, option: lamp.takes.size, category: shade.category}}
        : {category: brief(cats[0]), sort: sortA}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
