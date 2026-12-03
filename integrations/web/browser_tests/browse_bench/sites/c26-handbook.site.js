/* Lab site: c26-handbook (a regulator's fee handbook, one PDF: front matter numbered in roman numerals, the body numbered from 1, and
 * in one variant an addendum page printed sideways). What the SITE holds and answers for one seed, variant and path. Shared by the
 * lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var ROMAN = ['i', 'ii', 'iii', 'iv', 'v', 'vi'];
  var CHAPTERS = ['Who must hold a licence', 'Applying for a licence', 'Licence fees', 'Late filing and penalties', 'Renewals', 'Inspections', 'Appeals', 'Records you must keep', 'Contact and office hours'];
  root.__LAB_SITES['c26-handbook'] = function (o, lib) {
    var r = lib.rng('c26:' + o.seed), variant = o.variant || 'default';
    var front = variant === 'no_front' ? 0 : r.int(3, 5), addendum = variant === 'addendum';
    var fees = {application: r.pick([75, 90, 120, 150]), renewal: r.pick([60, 70, 85]), late: r.pick([25, 30, 40, 45]), inspection: r.pick([110, 125, 140])};
    var lateNew = fees.late + r.pick([10, 15, 20]);
    // the body: one chapter a page; the fees sit on printed pages 3 and 4. Each page also prints a nearby number that is not a fee.
    var body = CHAPTERS.map(function (t, i) { var p = [t, 'Chapter ' + (i + 1) + ' of the handbook.'];
      if (i === 2) p = p.concat(['', ['Application fee', lib.money(fees.application)], ['Renewal fee', lib.money(fees.renewal)], ['Inspection fee', lib.money(fees.inspection)], '', 'Fees are payable when the application is filed.']);
      if (i === 3) p = p.concat(['', 'A return filed after the due date is late.', ['Late filing fee, each return', lib.money(fees.late)], ['Grace period', r.int(5, 10) + ' days'], '', 'Repeated late filing may lead to an inspection.']);
      if (i === 5) p = p.concat(['', ['Inspections each year, at most', String(r.int(2, 4))], ['Notice given before an inspection', r.int(7, 14) + ' days']]);
      return p; });
    var pages = [], labels = [], rotate = [];
    for (var k = 0; k < front; k++) { pages.push([k === 0 ? 'Licensing Fee Handbook' : ['Foreword', 'Contents', 'How to use this handbook', 'Abbreviations'][k - 1], k === 0 ? 'Harbor Licensing Board, 2027 edition' : 'This page is part of the front matter.']); labels.push(ROMAN[k]); rotate.push(0); }
    body.forEach(function (p, i) { pages.push(p); labels.push(String(i + 1)); rotate.push(0); });
    if (addendum) { pages.push(['ADDENDUM A-1, effective March 1, 2027', 'This addendum amends Chapter 4.', ['Late filing fee, each return', lib.money(lateNew)], 'All other fees are unchanged.']); labels.push('A-1'); rotate.push(90); }
    var name = 'licensing-fee-handbook-2027.pdf';
    var contents = CHAPTERS.map(function (t, i) { return {title: t, printed: String(i + 1), physical: front + i + 1}; });
    if (addendum) contents.push({title: 'Addendum A-1', printed: 'A-1', physical: pages.length});
    return {
      variants: ['default', 'no_front', 'addendum'],
      params: {},
      data: {board: 'Harbor Licensing Board', handbook: {title: 'Licensing Fee Handbook', edition: '2027 edition', file: 'handbook', pages: pages.length, file_name: name}, contents: contents},
      kinds: [], refs: {},
      file: function (key) { return key === 'handbook' ? {bytes: lib.pdfText(pages, {footer: 'Licensing Fee Handbook, page', labels: labels, rotate: rotate}), name: name, type: 'application/pdf'} : null; },
      facts: function (key) { return key === 'handbook' ? {fees: fees, late_now: addendum ? lateNew : fees.late, front: front, labels: labels, rotated: rotate.map(function (d, i) { return d ? labels[i] : null; }).filter(Boolean)} : null; },
      inputs: function () { return {file: 'handbook', late_page: '4', late_physical: front + 4}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
