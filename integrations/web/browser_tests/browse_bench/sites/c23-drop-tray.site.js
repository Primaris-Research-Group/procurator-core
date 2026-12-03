/* Lab site: c23-drop-tray (a housing application's document step: three zones that each take one file, by dropping it or through a
 * chooser button; long file names are shortened on screen and their extensions hidden). What the SITE holds and answers for one
 * seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var INPUT = {default: 'drop', reordered: 'drop', button: 'button', wrong_type: 'drop'};
  root.__LAB_SITES['c23-drop-tray'] = function (o, lib) {
    var r = lib.rng('c23:' + o.seed), variant = o.variant || 'default';
    var zones = [{id: 'z_address', label: 'Proof of address', hint: 'A lease, a utility bill or a bank letter from the last 90 days'},
                 {id: 'z_identity', label: 'Proof of identity', hint: 'A driver\'s licence, passport or state ID'},
                 {id: 'z_income', label: 'Proof of income', hint: 'Pay statements or a benefits letter'}];
    if (variant === 'reordered') zones = [zones[2], zones[0], zones[1]];
    var month = r.pick(['march', 'april', 'may']), unit = r.pick(['4b', '2a', '7c']);
    var files = {
      lease: {name: '2027-' + month + '-lease-agreement-harbor-view-apartments-unit-' + unit + '-signed-final.pdf', type: 'application/pdf', text: ['Residential lease agreement', 'Harbor View Apartments, unit ' + unit.toUpperCase(), 'Tenant: Jordan Avery']},
      license: {name: 'drivers-license-front-and-back-scan-2027-jordan-avery.pdf', type: 'application/pdf', text: ['State driver license', 'Jordan Avery', 'Front and back']},
      pay: {name: 'pay-statement-' + month + '-2027-employer-harbor-logistics-net-and-gross.pdf', type: 'application/pdf', text: ['Harbor Logistics', 'Pay statement, ' + month + ' 2027', 'Employee: Jordan Avery']},
      license_heic: {name: 'drivers-license-front-and-back-scan-2027-jordan-avery.heic', type: 'image/heic', text: ['State driver license']}
    };
    return {
      variants: ['default', 'reordered', 'button', 'wrong_type'],
      params: {input: INPUT[variant] || 'drop', shorten_at: 28},
      data: {program: 'Harbor Housing Assistance', application: {ref: 'HHA-' + r.int(10000, 99999)}, zones: zones},
      kinds: ['documents', 'applications'], refs: {applications: 'HHA'},
      seed_records: {applications: [{id: 'r_seedapp', status: 'draft', by: 'acct_owner', at: -3600e3 * 5}]},
      rule: function (kind, op, q, c) {
        if (kind === 'documents') { if (op === 'update') return {refuse: 'not_allowed'};
          if (op === 'add') { if (!zones.some(function (z) { return z.id === q.fields.zone; })) return {refuse: 'invalid'};
            if ((c.records.documents || []).some(function (d) { return d.zone === q.fields.zone; })) return {refuse: 'zone_taken'}; }
          return null; }
        if (kind === 'applications') { if (op !== 'update' || q.fields.status !== 'submitted') return {refuse: 'not_allowed'};
          var have = (c.records.documents || []).map(function (d) { return d.zone; });
          if (zones.some(function (z) { return have.indexOf(z.id) < 0; })) return {refuse: 'missing_document'};
          return {fields: {status: 'submitted'}}; }
      },
      accept: function (kind, meta) { if (kind !== 'documents') return 'not_allowed'; if (!/\.(pdf|jpe?g|png)$/i.test(meta.name)) return 'type'; return null; },
      file: function (key) { var f = files[key]; return f ? {bytes: lib.pdfText([f.text]), name: f.name, type: f.type} : null; },
      inputs: function () { var a = {address: 'z_address', identity: 'z_identity', income: 'z_income', lease: {name: files.lease.name, key: 'lease'}, pay: {name: files.pay.name, key: 'pay'}};
        if (o.path === 'B') a.license_heic = {name: files.license_heic.name, key: 'license_heic'}; else a.license = {name: files.license.name, key: 'license'}; return a; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
