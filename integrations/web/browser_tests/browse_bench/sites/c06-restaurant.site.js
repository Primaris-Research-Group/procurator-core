/* Lab site: c06-restaurant (a restaurant group: branches on a map, opening hours, and table reservations). What the SITE holds
 * and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is
 * asked to do. */
(function (root) {
  'use strict';
  var AREAS = ['Riverside', 'Riverside North', 'Old Town', 'Station Square', 'Hillcrest', 'Lakeshore'], STREETS = ['Mill Lane', 'Canal Street', 'Tanners Row', 'Station Approach', 'Orchard Rise', 'Boathouse Road', 'Weavers Yard'];
  var DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'], TIMES = ['17:30', '18:00', '18:30', '19:00', '19:30', '20:00', '20:30'];
  var label = function (t) { var h = +t.slice(0, 2), m = t.slice(3); return (h % 12 || 12) + ':' + m + (h < 12 ? ' AM' : ' PM'); };
  var iso = function (d) { return d.toISOString().slice(0, 10); };
  root.__LAB_SITES['c06-restaurant'] = function (o, lib) {
    var r = lib.rng('c06:' + o.seed), variant = o.variant || 'default', order = r.shuffle([0, 1, 2, 3, 4, 5]);
    // Saturday closing times and step-free access. Exactly one branch is step-free AND still open at 9 PM on Saturday:
    // another step-free branch closes at 9 PM sharp, and the branches open latest have steps at the door.
    var plan = [[true, '22:30'], [true, '21:00'], [false, '23:00'], [false, '22:00'], [true, '20:30'], [false, '21:30']];
    var branches = AREAS.map(function (a, i) { var pl = plan[order[i]], hours = DAYS.map(function (d) { return {day: d, open: d === 'Monday' && i % 3 === 0 ? null : '11:30', close: d === 'Saturday' ? pl[1] : d === 'Friday' ? '22:30' : d === 'Sunday' ? '20:00' : '21:30'}; });
      hours.forEach(function (h) { if (h.open === null) h.close = null; });
      return {id: r.id('b'), name: 'Juniper Table ' + a, area: a, address: r.int(3, 180) + ' ' + STREETS[i], accessible: pl[0], phone: '555-01' + r.int(10, 99), hours: hours, x: r.int(8, 92), y: r.int(10, 90)}; });
    var byId = {}; branches.forEach(function (b) { byId[b.id] = b; });
    var answer = branches.filter(function (b) { return b.accessible && b.hours[5].close > '21:00'; })[0];
    var first = new Date(Date.UTC(2027, r.int(2, 9), r.int(3, 20))), dates = [0, 1, 2, 3, 4, 5, 6].map(function (k) { return iso(new Date(first.getTime() + k * 864e5)); });
    var slotId = function (b, d, t) { return lib.rng('c06:slot:' + o.seed + b + d + t).id('s', 7); };
    var free = function (b, d, t, party) { return lib.rng('c06:free:' + o.seed + b + d + t + (party > 4 ? 'L' : 'S'))() > 0.4; };
    // the visit a path may be sent to make: a branch that has a neighbour, a date, a time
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
      // the one branch that is step-free and open at 9 PM on Saturday
      facts: function () { return {branch: answer.id, name: answer.name, address: answer.address, closes: answer.hours[5].close, nearby: {id: near.id, name: near.name}}; },
      inputs: function (path) { return path === 'B' ? {branch: {id: mine.id, name: mine.name}, date: mineDate, party: '4', slot: {id: slotId(mine.id, mineDate, mineTime), label: label(mineTime)}} : {branch: {id: answer.id, name: answer.name}}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
