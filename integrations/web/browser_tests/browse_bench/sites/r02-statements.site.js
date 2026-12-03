/* Lab site: r02-statements (a billing history with monthly statements). What the SITE holds and answers for one seed, variant
 * and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var DELIVERY = {default: 'new_tab', late_tab: 'late_tab', same_tab: 'same_tab', frame: 'frame', blob_tab: 'blob_tab', download: 'download', scan: 'new_tab'};
  root.__LAB_SITES['r02-statements'] = function (o, lib) {
    var r = lib.rng('r02:' + o.seed), variant = o.variant || 'default', last4 = String(r.int(1000, 9999));
    var lines = [['Line 1 (ending ' + r.int(1000, 9999) + ') Unlimited plan', r.int(55, 75)], ['Line 2 (ending ' + r.int(1000, 9999) + ') Unlimited plan', r.int(40, 55)], ['Line 3 (ending ' + r.int(1000, 9999) + ') Tablet plan', r.int(10, 25)],
      ['Device payment, phone', r.int(22, 38)], ['Device protection', r.int(7, 17)]].map(function (l) { return [l[0], l[1] + r.int(0, 99) / 100]; });
    var start = r.int(0, 11), year = 2027, statements = [], prev = lines.map(function (l) { return l[1]; });
    for (var k = 11; k >= 0; k--) {          // twelve months, oldest first; one line changes from each month to the next
      var m = (start + (11 - k)) % 12, y = year + Math.floor((start + (11 - k)) / 12), amounts = prev.slice(), changed = null;
      if (k < 11) { changed = r.int(0, amounts.length - 1); amounts[changed] = Number((amounts[changed] + r.pick([-6, -3.5, 2.25, 4, 7.5, 10])).toFixed(2)); }
      var taxes = Number((amounts.reduce(function (a, b) { return a + b; }, 0) * 0.0825).toFixed(2)), total = Number((amounts.reduce(function (a, b) { return a + b; }, 0) + taxes).toFixed(2));
      var due = new Date(Date.UTC(y, m + 1, r.int(2, 9)));
      statements.push({id: r.id('st', 7), period: MONTHS[m] + ' ' + y, issued: new Date(Date.UTC(y, m, 28)).toISOString().slice(0, 10), amounts: amounts, changed: changed, taxes: taxes, total: total,
        due: MONTHS[due.getUTCMonth()] + ' ' + due.getUTCDate() + ', ' + due.getUTCFullYear()});
      prev = amounts;
    }
    statements.reverse(); var byId = {}; statements.forEach(function (s) { byId[s.id] = s; });
    var pages = function (s) { return [
      ['Northfield Mobile statement', 'Statement period: ' + s.period, ['Account', 'ending ' + last4], ''].concat(lines.map(function (l, i) { return [l[0], lib.money(s.amounts[i])]; }))
        .concat([['Taxes and surcharges', lib.money(s.taxes)], '', ['Total due', lib.money(s.total)], ['Due date', s.due], '', 'Thank you for being a customer.']),
      ['Details for ' + s.period, 'Usage is shown for each line of the account.'].concat(lines.slice(0, 3).map(function (l, i) { return [l[0].split(')')[0] + ')', (r.int(2, 40) + i) + ' GB of data']; }))
    ]; };
    return {
      variants: ['default', 'late_tab', 'same_tab', 'frame', 'blob_tab', 'download', 'scan'],
      params: {delivery: DELIVERY[variant] || 'new_tab'},
      data: {account: {name: 'Jordan Avery', number: 'ending ' + last4}, statements: statements.map(function (s) { return {id: s.id, period: s.period, issued: s.issued, file: s.id}; }), current: {note: 'Your next statement is being prepared.'}},
      kinds: ['payments', 'settings'], refs: {payments: 'PAY'},
      ask: function (name) { if (name === 'balance') return {amount: statements[0].total, due: statements[0].due}; },
      rule: function (kind, op, q) { if (op !== 'add') return {refuse: 'not_allowed'};
        return kind === 'payments' ? {fields: {amount: Number(q.fields.amount) || 0}} : {fields: {paperless: !!q.fields.paperless}}; },
      // the statement as a document. A scan is a picture of page one (the lab server makes it; a preview shows the text version).
      file: function (key, lab) { var s = byId[key]; if (!s) return null; var p = pages(s), name = 'statement-' + s.period.replace(' ', '-').toLowerCase() + '.pdf';
        if (variant === 'scan' && lab && lab.scan) return lab.scan(p[0]).then(function (bytes) { return {bytes: bytes, name: name, type: 'application/pdf'}; });
        return {bytes: lib.pdfText(p, {footer: 'Northfield Mobile, page'}), name: name, type: 'application/pdf'}; },
      // the documents that are pictures in this variant: a lab with no browser of its own is handed them by the runner
      scans: variant === 'scan' ? [statements[0].id, statements[1].id] : [],
      // the values printed in a statement
      facts: function (id) { var s = byId[id]; return s && {period: s.period, total: s.total, due: s.due, taxes: s.taxes, lines: lines.map(function (l, i) { return {name: l[0], amount: s.amounts[i]}; })}; },
      inputs: function () { return {latest: statements[0].id, latest_period: statements[0].period, previous: statements[1].id, previous_period: statements[1].period}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
