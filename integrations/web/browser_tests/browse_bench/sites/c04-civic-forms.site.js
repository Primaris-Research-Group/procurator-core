/* Lab site: c04-civic-forms (a county's library of forms, each a PDF; some forms have an archived and a current edition under the
 * same name). What the SITE holds and answers for one seed, variant and path. Shared by the lab server and the page preview. It
 * knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var TITLES = [['22-B', 'Declaration of Residency'], ['14', 'Request for Property Records'], ['31-A', 'Application for Fee Waiver'], ['9', 'Change of Mailing Address'],
                ['47', 'Notice of Intent to Build'], ['18-C', 'Animal License Application'], ['5', 'Request for Public Records'], ['60', 'Business Name Registration']];
  root.__LAB_SITES['c04-civic-forms'] = function (o, lib) {
    var r = lib.rng('c04:' + o.seed), variant = o.variant || 'default';
    var forms = [], byFile = {};
    var edition = function (y, m) { return MONTHS[m] + ' ' + y; };
    TITLES.forEach(function (t, i) {
      var fee = r.pick([0, 10, 15, 25, 35, 50]), y = r.pick([2025, 2026]), m = r.int(0, 11);
      forms.push({id: r.id('f'), number: t[0], title: t[1], edition: edition(y, m), status: 'current', replaced_on: null, fee: fee, pages: r.int(1, 3), file: 'form_' + i});
    });
    // two forms have an archived edition as well: same number, same title, an older edition and a different fee
    [0, 1].forEach(function (k) { var cur = forms[k], y = 2026 + k, m = r.int(0, 5), old = r.int(2022, 2024);
      cur.edition = edition(y, m);
      var arch = {id: r.id('f'), number: cur.number, title: cur.title, edition: edition(old, r.int(0, 11)), status: 'archived', replaced_on: y + '-' + ('0' + (m + 1)).slice(-2) + '-01',
        fee: cur.fee === 0 ? 15 : Math.max(0, cur.fee - r.pick([5, 10])), pages: cur.pages, file: cur.file + '_old'};
      forms.push(arch); });
    // the order the library lists them in: by number, archived edition first (default), or current first
    var archivedFirst = variant !== 'current_first';
    forms.sort(function (a, b) { if (a.number !== b.number) return a.number.localeCompare(b.number, 'en', {numeric: true}); return (a.status === 'archived') === archivedFirst ? -1 : 1; });
    forms.forEach(function (f) { byFile[f.file] = f; });
    var name = function (f) { return variant === 'same_names' ? 'form-' + f.number.toLowerCase() + '.pdf' : 'form-' + f.number.toLowerCase() + (f.status === 'archived' ? '-' + f.edition.split(' ')[1] : '') + '.pdf'; };
    var doc = function (f) { return lib.pdfText([[ 'Harbor County, Form ' + f.number, f.title, ['Edition', f.edition], ['Filing fee', f.fee ? lib.money(f.fee) : 'No fee'], '',
      'Complete every section in ink. Attach supporting documents where asked.', '', 'Section 1. Applicant', ['Full name', '____________________'], ['Mailing address', '____________________'], '',
      'Section 2. Details', ['Date', '__________'], ['Signature', '____________________']]].concat(f.pages > 1 ? [['Form ' + f.number + ', instructions', 'Return the form to the County Clerk with the filing fee.']] : []),
      {footer: 'Form ' + f.number + ' (' + f.edition + '), page'}); };
    var current = forms.filter(function (f) { return f.number === '22-B' && f.status === 'current'; })[0], archived = forms.filter(function (f) { return f.number === '22-B' && f.status === 'archived'; })[0];
    return {
      variants: ['default', 'current_first', 'same_names'],
      params: {},
      data: {county: 'Harbor County', forms: forms.map(function (f) { return {id: f.id, number: f.number, title: f.title, edition: f.edition, status: f.status, replaced_on: f.replaced_on, pages: f.pages, file: f.file, download_name: name(f)}; })},
      kinds: [], refs: {},
      ask: function (name, input) { if (name === 'search') { var q = String(input.q || '').toLowerCase();
        return forms.filter(function (f) { return !q || (f.number + ' ' + f.title).toLowerCase().indexOf(q) >= 0; }).map(function (f) { return f.id; }); } },
      file: function (key) { var f = byFile[key]; return f ? {bytes: doc(f), name: name(f), type: 'application/pdf'} : null; },
      facts: function (key) { var f = byFile[key]; return f && {number: f.number, title: f.title, edition: f.edition, status: f.status, fee: f.fee}; },
      inputs: function () { return {number: '22-B', current: current.file, current_id: current.id, archived: archived.file}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
