/* Lab site: c56-configurator (a vehicle configurator whose options depend on the ZIP code, with saved builds). What the SITE holds
 * and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor
 * is asked to do. */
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
    // each region lacks two options; the region a visit starts in lacks one that the other two offer
    var target = REGIONS[r.int(0, 2)], start = REGIONS[(REGIONS.indexOf(target) + 1) % 3], sh = r.shuffle(options), lacks = {};
    lacks[start.id] = [sh[0].id, sh[1].id]; lacks[target.id] = [sh[2].id, sh[3].id]; lacks[REGIONS[(REGIONS.indexOf(target) + 2) % 3].id] = [sh[1].id, sh[4].id];
    var offered = function (region) { return options.filter(function (x) { return lacks[region.id].indexOf(x.id) < 0; }); };
    var model = r.pick(models), trim = model.trims[r.int(1, 2)], zip = r.pick(target.zips), a = sh[0], b = sh[5], c3 = sh[6];        // sh[0]: not offered where the visit starts
    var priced = function (m, t, ids, region) { var opt = ids.reduce(function (s, id) { return s + byOpt[id].price; }, 0), dest = {east: 1095, central: 1195, west: 1295}[region.id]; return {base: m.base + t.adds, options: opt, destination: dest, total: m.base + t.adds + opt + dest}; };
    var check = function (f) { var m = models.filter(function (x) { return x.id === f.model; })[0], t = m && m.trims.filter(function (x) { return x.id === f.trim; })[0], region = regionOf(f.zip), ids = Array.isArray(f.options) ? f.options.slice().sort() : null;
      if (!t) return {refuse: 'unknown_model'}; if (!region) return {refuse: 'zip_needed'}; if (!ids || ids.some(function (id) { return !byOpt[id]; })) return {refuse: 'invalid'};
      if (ids.some(function (id) { return lacks[region.id].indexOf(id) >= 0; })) return {refuse: 'not_offered_here'};
      return {m: m, t: t, region: region, ids: ids}; };
    var seedBuild = function (i, ids) { var p = priced(model, trim, ids, target); return {id: 'r_seedb' + i, ref: 'BLD-SEED0' + i, model: model.id, trim: trim.id, options: ids.slice().sort(), zip: zip, region: target.id, total: p.total, by: 'acct_owner', at: -i * 864e5}; };
    // two saved builds of the same model and trim, one option apart from each other and from the build a path makes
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
