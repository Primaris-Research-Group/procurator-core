/* Lab site: c02-hotels (a hotel directory with filters, a long list, recently viewed hotels and favourites). What the SITE holds
 * and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is
 * asked to do. */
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
      // the ranked hotels that have every wanted amenity
      facts: function (wanted) { return results(wanted).map(function (id) { return {id: id, name: byId[id].name, address: byId[id].address}; }); },
      inputs: function (path) { return path === 'B' ? {hotel: {id: planted[0].id, name: planted[0].name, address: planted[0].address}} : {amenity: {id: A['Free Wi-Fi'], label: 'Free Wi-Fi'}}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
