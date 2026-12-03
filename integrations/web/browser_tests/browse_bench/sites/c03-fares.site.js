/* Lab site: c03-fares (a round-trip fare search with fare rules and a separate bag-fee page). What the SITE holds and answers for
 * one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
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
    // the first checked bag, each way: free on Flex everywhere, free on Standard with one carrier, charged on Basic everywhere
    var bagFree = r.pick(carriers).id, bags = []; carriers.forEach(function (k) { FAMILIES.forEach(function (f) { bags.push({carrier: k.id, family: f.id, first_bag: f.id === 'flex' || (f.id === 'standard' && k.id === bagFree) ? 0 : f.id === 'basic' ? r.pick([35, 40, 45]) : r.pick([25, 30])}); }); });
    var bag = function (k, f) { return bags.filter(function (b) { return b.carrier === k && b.family === f; })[0].first_bag; };
    var search = function (from, to, dep, back) {
      if (!from || !to || from === to || !/^\d{4}-\d\d-\d\d$/.test(dep) || !/^\d{4}-\d\d-\d\d$/.test(back) || back <= dep) return [];
      var q = lib.rng('c03:search:' + o.seed + from + to + dep + back), list = [], i;
      for (i = 0; i < 6; i++) { var k = carriers[i % 3], out = q.int(360, 1080), dur = q.int(95, 250), late = variant === 'overnight' ? i % 2 === 0 : i === 4, bk = late ? q.int(1290, 1410) : q.int(420, 1100), base = q.int(118, 260);
        list.push({id: q.id('it', 7), carrier: k.id, out: {date: dep, dep: hm(out), arr: hm(out + dur), plus: out + dur >= 1440 ? 1 : 0}, back: {date: back, dep: hm(bk), arr: hm(bk + dur), plus: bk + dur >= 1440 ? 1 : 0},
          fares: FAMILIES.map(function (f, n) { return {family: f.id, base: base + [0, q.int(28, 60), q.int(95, 150)][n], taxes: Number((18 + base * 0.11).toFixed(2)), available: true}; })}); }
      // the lowest base fare is a Basic fare whose bags make it dearer than another fare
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
      // the lowest total for one traveller with one checked bag each way, for a pair of dates
      facts: function (dep, back) { var list = search(pair[0].code, pair[1].code, dep, back), b = best(list), k = carriers.filter(function (c) { return c.id === b.itinerary.carrier; })[0];
        return {itinerary: b.itinerary.id, carrier: k.name, family: b.fare.family, total: b.total, out: b.itinerary.out, back: b.itinerary.back, rules: rules(b.itinerary, b.fare.family, pair[0].code), lowest_base: list[0].fares[0].base}; },
      inputs: function () { return {from: {code: pair[0].code, label: pair[0].label}, to: {code: pair[1].code, label: pair[1].label}, depart: depart, return: ret, new_return: ret2}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
