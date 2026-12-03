/* Lab site: c12-transit (a regional rail operator: a departure board that fills in slowly, and seat holds). What the SITE holds
 * and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor
 * is asked to do. */
(function (root) {
  'use strict';
  var TO = ['Birch Halt', 'Cedar Quay', 'Dunmore', 'Elm Cross'], VIA = ['Hollin Moor', 'Sedge Lake', 'Tarn Bridge', 'Wick End'];
  root.__LAB_SITES['c12-transit'] = function (o, lib) {
    var r = lib.rng('c12:' + o.seed), variant = o.variant || 'default', rows = [], hh = 6, used = {};
    for (var i = 0; i < 12; i++) { hh += r.int(0, 1); var time = String(hh).padStart(2, '0') + ':' + r.pick(['05', '20', '35', '50']); if (used[time]) { hh++; time = String(hh).padStart(2, '0') + ':10'; } used[time] = 1;
      rows.push({id: r.id('dep', 7), time: time, to: r.pick(TO), via: r.pick(VIA), platform: r.int(1, 6), fare: r.int(9, 38) + 0.5, seats: r.int(3, 40), chunk: Math.floor(i / 4)}); }
    // the board comes in three parts. A row of the last part has a look-alike in the first: same time and destination, another route and fare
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
