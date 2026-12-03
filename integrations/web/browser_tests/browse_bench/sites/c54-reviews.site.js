/* Lab site: c54-reviews (a sports store with product reviews, a review form and a public moderation queue). What the SITE holds
 * and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor
 * is asked to do. */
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
    var glove = products[0], want = glove.variants[1], other = glove.variants[0], t = r.pick(TITLES), stars = String(r.int(3, 4));   // the form opens on the first variant; the second is the one a path uses
    var seedOf = function (i, product, v, title, st, status, by) { return {id: 'r_seed' + i, ref: 'REV-SEED0' + i, product: product.id, variant: v.id, title: title, stars: st, text: 'Used on three outings so far.', status: status, by: by, author: by === 'acct_owner' ? 'Jordan Avery' : READERS[i % 4], at: -(i + 1) * 864e5}; };
    // other readers' reviews: one with a title a word away on the same variant, one with the same title on the other variant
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
        if (name === 'queue') return all.filter(function (x) { return x.status === 'pending'; }).map(line(c));                      // the public moderation queue, newest first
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
