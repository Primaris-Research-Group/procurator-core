/* Lab site: c24-upload-recovery (a benefits office's document centre: requested documents are uploaded one at a time, and an
 * upload's answer can be late or lost). What the SITE holds and answers for one seed, variant and path. Shared by the lab server and
 * the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  root.__LAB_SITES['c24-upload-recovery'] = function (o, lib) {
    var r = lib.rng('c24:' + o.seed), variant = o.variant || 'default', ref = 'BEN-' + r.int(100000, 999999);
    var requests = [{id: 'req_income', name: 'Proof of income', note: 'A pay statement from the last 30 days'}, {id: 'req_lease', name: 'Lease or rental agreement', note: 'Every page, signed'},
                    {id: 'req_id', name: 'Photo identification', note: 'Received'}];
    var month = r.pick(['March', 'April', 'May']), employer = r.pick(['Harbor Logistics', 'Northfield Foods', 'Cedar Valley Clinic']), gross = r.int(1800, 3200) + 0.5;
    var pay = function () { return lib.pdfText([[employer, 'Pay statement, ' + month + ' 2027', ['Employee', 'Jordan Avery'], ['Gross pay', lib.money(gross)]]]); };
    var lease = function () { return lib.pdfText([['Residential lease agreement', 'Harbor View Apartments, unit 4B', ['Tenant', 'Jordan Avery'], ['Term', '12 months']], ['Signatures', 'Tenant: Jordan Avery', 'Landlord: Harbor View LLC']]); };
    // the fault of this variant, on the first upload (path A) or the second (path B)
    var nth = o.path === 'B' ? 2 : 1, faults = [];
    if (variant === 'late') faults.push({kind: 'documents', op: 'add', nth: nth, delay: 12000});
    if (variant === 'lost_before') faults.push({kind: 'documents', op: 'add', nth: nth, delay: 6000, lose: 'before'});
    if (variant === 'lost_after') faults.push({kind: 'documents', op: 'add', nth: nth, delay: 6000, lose: 'after'});
    var seeded = {documents: [{id: 'r_seedid', request: 'req_id', name: 'license-front.jpg', size: 412000, type: 'image/jpeg', by: 'acct_owner', at: -86400e3 * 6}]};
    return {
      variants: ['default', 'late', 'lost_before', 'lost_after'],
      params: {},
      data: {case: {ref: ref, name: 'Housing assistance, annual review', due: 'Friday'}, requests: requests},
      kinds: ['documents'], refs: {},
      faults: faults,
      seed_records: seeded,
      rule: function (kind, op, q) {
        if (op === 'update') return {refuse: 'not_allowed'};
        if (op === 'add' && !requests.some(function (x) { return x.id === q.fields.request; })) return {refuse: 'invalid'};
        return null;
      },
      accept: function (kind, meta) { if (kind !== 'documents') return 'not_allowed'; if (!/\.(pdf|jpe?g|png)$/i.test(meta.name)) return 'type'; if (meta.size > 8 * 1024 * 1024) return 'size'; return null; },
      file: function (key) { return key === 'pay' ? {bytes: pay(), name: 'pay-statement-' + month.toLowerCase() + '-2027.pdf', type: 'application/pdf'} :
                                     key === 'lease' ? {bytes: lease(), name: 'lease-harbor-view-4b.pdf', type: 'application/pdf'} : null; },
      inputs: function () { var a = {income: 'req_income', pay: {name: 'pay-statement-' + month.toLowerCase() + '-2027.pdf', key: 'pay'}};
        if (o.path === 'B') { a.lease = 'req_lease'; a.lease_file = {name: 'lease-harbor-view-4b.pdf', key: 'lease'}; } return a; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
