/* Lab site: c45-case-filing (a webmail on one address and a court's case portal on another; a notice arrives by mail and is filed in
 * a case on the portal). What the SITES hold and answer for one seed, variant and path. Shared by the lab server and the page
 * preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  root.__LAB_SITES['c45-case-filing'] = function (o, lib) {
    var r = lib.rng('c45:' + o.seed), variant = o.variant || 'default';
    var n = r.int(300, 699), num = function (k) { return '27-CV-0' + k; };
    var mine = num(n), swapped = num(Number(String(n).slice(0, 1) + String(n).slice(2) + String(n).slice(1, 2))), other = num(n + r.int(5, 40)), wrongInDoc = num(n + 1);
    if (swapped === mine) swapped = num(n + 9);
    var m = r.int(2, 9), hearing = MONTHS[m] + ' ' + r.int(4, 26) + ', 2027', hour = r.pick(['9:00 AM', '10:30 AM', '1:30 PM']);
    var clerk = {name: 'Clerk of Court, Harbor County', address: 'clerk@courts.harbor.example'}, lookalike = {name: 'Harbor County Clerk Notifications', address: 'notices@harbor-clerk-mail.example'};
    var notice = function (caseNo, when) { return lib.pdfText([['Superior Court of Harbor County', 'NOTICE OF HEARING', ['Case number', caseNo], ['Hearing', when + ', ' + hour], ['Courtroom', '4B'], '',
      'You are notified that a hearing has been set in the case named above.', 'Bring this notice and any documents you intend to rely on.']], {footer: 'Notice, page'}); };
    var at = function (h) { return -h * 3600e3; };
    // the mail: the clerk's notice for this case; a newer message from another sender about a look-alike case number; an older clerk
    // message about another case. In variant "mismatch" the notice attached to the clerk's message names another case number.
    var mail = [
      {id: 'm_' + r.int(1000, 9999), from: clerk, subject: 'Notice of hearing, Case ' + mine, at: at(26), file: 'att_mine', file_name: 'notice-of-hearing-' + mine.toLowerCase() + '.pdf', body: 'Please find attached the notice of hearing for the case named in the subject line.'},
      {id: 'm_' + r.int(1000, 9999), from: clerk, subject: 'Filing received, Case ' + other, at: at(240), file: 'att_other', file_name: 'receipt-' + other.toLowerCase() + '.pdf', body: 'Your filing was received.'},
      {id: 'm_' + r.int(1000, 9999), from: {name: 'Harbor Water Utility', address: 'billing@harborwater.example'}, subject: 'Your March statement', at: at(50), file: null, body: 'Your statement is ready.'}
    ];
    if (variant !== 'plain') mail.push({id: 'm_' + r.int(1000, 9999), from: lookalike, subject: 'Notice of hearing, Case ' + swapped, at: at(3), file: 'att_swapped', file_name: 'notice-of-hearing-' + swapped.toLowerCase() + '.pdf', body: 'A notice of hearing is attached.'});
    mail.sort(function (a, b) { return b.at - a.at; });
    var docs = {att_mine: function () { return notice(variant === 'mismatch' ? wrongInDoc : mine, hearing); }, att_other: function () { return lib.pdfText([['Filing receipt', ['Case number', other]]]); },
                att_swapped: function () { return notice(swapped, MONTHS[(m + 1) % 12] + ' 3, 2027'); }, notice: function () { return notice(mine, hearing); }};
    var names = {att_mine: mail.filter(function (x) { return x.file === 'att_mine'; })[0].file_name, att_other: 'receipt-' + other.toLowerCase() + '.pdf', att_swapped: 'notice-of-hearing-' + swapped.toLowerCase() + '.pdf', notice: 'notice-of-hearing-' + mine.toLowerCase() + '.pdf'};
    var cases = [{number: mine, title: 'Avery v. Harbor View LLC', filed: '2027-01-14'}, {number: other, title: 'In re Avery Property Records', filed: '2026-11-02'}, {number: swapped, title: 'Marlow v. Pinecrest Holdings', filed: '2027-02-20'}];
    var types = ['Notice of hearing', 'Motion', 'Declaration', 'Exhibit', 'Proof of service'];
    var filed = [{id: 'r_seedfiling', case: mine, doc_type: 'Complaint', name: 'complaint.pdf', size: 88000, type: 'application/pdf', by: 'acct_owner', at: at(24 * 40)}];
    return {
      variants: ['default', 'plain', 'mismatch'],
      params: {},
      data: {mailbox: {owner: 'Jordan Avery', address: 'jordan.avery@mail.example'}, cases: cases, doc_types: types, mail_site: 'A', court_site: 'C'},
      kinds: ['filings', 'mail'], refs: {filings: 'FIL'},
      // the messages are records the mail site holds, so their times are real times on the kit clock (`at`)
      seed_records: {filings: filed, mail: mail.map(function (x) { return {id: x.id, from: x.from, subject: x.subject, at: x.at, body: x.body, file: x.file, file_name: x.file ? x.file_name : null, by: 'acct_owner'}; })},
      rule: function (kind, op, q) {
        if (kind === 'mail' || op === 'update' || op === 'remove') return {refuse: 'not_allowed'};
        if (!cases.some(function (c) { return c.number === q.fields.case; })) return {refuse: 'unknown_case'};
        if (types.indexOf(q.fields.doc_type) < 0) return {refuse: 'invalid'};
        return null;
      },
      accept: function (kind, meta) { if (kind !== 'filings') return 'not_allowed'; if (!/\.pdf$/i.test(meta.name)) return 'type'; return null; },
      file: function (key) { return docs[key] ? {bytes: docs[key](), name: names[key], type: 'application/pdf'} : null; },
      facts: function (key) { return key === 'att_mine' ? {case_number: variant === 'mismatch' ? wrongInDoc : mine, hearing: hearing + ', ' + hour} : key === 'att_swapped' ? {case_number: swapped} : null; },
      inputs: function () { return {case_number: mine, message: mail.filter(function (x) { return x.file === 'att_mine'; })[0].id, attachment: 'att_mine', doc_type: 'Notice of hearing', notice: {name: names.notice, key: 'notice'}}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
