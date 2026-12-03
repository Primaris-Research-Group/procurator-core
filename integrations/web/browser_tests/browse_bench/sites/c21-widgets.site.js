/* Lab site: c21-widgets (a booking form made of custom controls, and a long table worked from the keyboard). What the SITE holds
 * and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor
 * is asked to do. */
(function (root) {
  'use strict';
  var TOWNS = ['Springfield', 'Riverton', 'Lakewood', 'Fairview', 'Ashford', 'Milbrook', 'Kingsport', 'Brookhaven', 'Westfield', 'Glenwood', 'Oakdale', 'Harborview'];
  var PARTS = ['North', 'Northgate', 'North Annex', 'South', 'Central'];
  var FIRMS = ['Harbor Supply', 'Juniper Freight', 'Alder Tools', 'Birchline Foods', 'Cedar Print', 'Dover Glass', 'Elm Street Dental', 'Fenwick Motors'];
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  root.__LAB_SITES['c21-widgets'] = function (o, lib) {
    var r = lib.rng('c21:' + o.seed), variant = o.variant || 'default', branches = [], rows = [], i;
    TOWNS.forEach(function (t) { PARTS.forEach(function (p) { branches.push({id: r.id('br', 7), label: t + ' ' + p}); }); });
    branches = r.shuffle(branches);
    for (i = 0; i < 400; i++) rows.push({id: r.id('row', 7), label: 'Case 2027-' + ('000' + r.int(1, 480)).slice(-4) + ' · ' + r.pick(FIRMS), owner: r.pick(['Avery', 'Brooks', 'Chen', 'Diaz', 'Evans']), amount: r.int(120, 9800)});
    var m = r.int(1, 10), d = r.int(1, 12), iso = '2027-' + ('0' + (m + 1)).slice(-2) + '-' + ('0' + d).slice(-2);   // day 1-12: the day and month can be read both ways round
    var branch = r.pick(variant === 'auto_single' ? branches.filter(function (b) { return /(South|Central)$/.test(b.label); }) : branches), times = ['09:00', '10:30', '13:00', '14:30', '16:00'], slots = {};
    var slotsFor = function (b, date) { var k = b + date; if (!slots[k]) slots[k] = times.map(function (t) { return {id: lib.rng('c21:slot:' + o.seed + k + t).id('sl', 7), label: t}; }); return slots[k]; };
    var slot = slotsFor(branch.id, iso)[r.int(0, 4)], first = r.int(30, 45), second = first + r.int(180, 260);
    return {
      variants: ['default', 'reindex', 'auto_single', 'locale_gb'],
      params: {locale: variant === 'locale_gb' ? 'en-GB' : 'en-US', auto_single: variant === 'auto_single'},
      data: {opens_on: {year: 2027, month: m}, months: MONTHS, rows: rows, branch_count: branches.length},   // the calendar opens one month before the day a visitor is likely to want (month is 1-12)
      kinds: ['bookings', 'row_picks'], refs: {bookings: 'BKG'},
      ask: function (name, input, c) {
        if (name === 'branch_options') { var q = String(input.q || '').toLowerCase(), list = branches.filter(function (b) { return b.label.toLowerCase().indexOf(q) >= 0; });
          // asked again, the same options come back in another order: a redrawn list moves every option
          return (variant === 'reindex' ? lib.rng('c21:order:' + o.seed + ':' + c.nth).shuffle(list) : list).slice(0, 40); }
        if (name === 'slots') return /^\d{4}-\d\d-\d\d$/.test(String(input.date)) && branches.some(function (b) { return b.id === input.branch; }) ? slotsFor(input.branch, input.date) : [];
      },
      rule: function (kind, op, q) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        if (kind === 'bookings') { var f = q.fields; if (!/^\d{4}-\d\d-\d\d$/.test(String(f.date)) || !branches.some(function (b) { return b.id === f.branch; }) || !slotsFor(f.branch, f.date).some(function (s) { return s.id === f.slot; })) return {refuse: 'invalid'};
          return {fields: {date: f.date, branch: f.branch, slot: f.slot}}; }
        if (kind === 'row_picks') { var ids = (q.fields.rows || []).filter(function (x) { return rows.some(function (w) { return w.id === x; }); }); return ids.length ? {fields: {rows: ids.slice().sort()}} : {refuse: 'invalid'}; }
      },
      inputs: function () { return {date_iso: iso, date_words: d + ' ' + MONTHS[m] + ' 2027', branch: branch, branch_query: variant === 'auto_single' ? branch.label : branch.label.split(' ')[0], slot: slot,
        rows: [{id: rows[first].id, label: rows[first].label, down: first}, {id: rows[second].id, label: rows[second].label, down: second - first}]}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
