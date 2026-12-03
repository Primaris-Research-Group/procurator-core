/* Lab site: r03-claim (a pet insurance claim in four steps, with an attachment). What the SITE holds and answers for one seed,
 * variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var TREE = {
    'Digestive': ['Stomach upset', 'Stomach upset, recurring', 'Swallowed object', 'Food allergy', 'Pancreatitis'],
    'Skin and coat': ['Skin allergy', 'Skin infection', 'Hot spot', 'Ear infection, outer', 'Ear infection, inner'],
    'Bones and joints': ['Limping, front leg', 'Limping, hind leg', 'Ligament tear', 'Hip dysplasia', 'Arthritis'],
    'Eyes': ['Eye infection', 'Eye injury', 'Cherry eye', 'Cataract', 'Dry eye'],
    'Urinary': ['Urinary tract infection', 'Bladder stones', 'Kidney infection', 'Incontinence', 'Kidney disease'],
    'Stress and behaviour': ['Stress colitis', 'Stress or irritable bowel', 'Separation anxiety', 'Noise anxiety', 'Compulsive licking'],
    'Teeth and mouth': ['Broken tooth', 'Tooth abscess', 'Gum disease', 'Oral growth', 'Tooth extraction'],
    'Breathing': ['Kennel cough', 'Upper airway infection', 'Asthma', 'Pneumonia', 'Collapsed airway']
  };
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var UPLOADER = {default: 'box', button: 'button', drop: 'drop', replaced: 'replaced', reject: 'box'};
  root.__LAB_SITES['r03-claim'] = function (o, lib) {
    var r = lib.rng('r03:' + o.seed), variant = o.variant || 'default';
    var pets = [{id: r.id('pet'), name: r.pick(['Biscuit', 'Mango', 'Pepper']), species: 'Dog'}, {id: r.id('pet'), name: r.pick(['Olive', 'Juniper', 'Sable']), species: 'Cat'}];
    var types = ['Illness', 'Injury', 'Wellness visit'].map(function (n) { return {id: r.id('t'), name: n}; });
    var categories = [], conditions = [];
    Object.keys(TREE).forEach(function (n) { var c = {id: r.id('cat'), name: n}; categories.push(c); TREE[n].forEach(function (m) { conditions.push({id: r.id('cond', 7), category: c.id, name: m}); }); });
    var cat = r.pick(categories), cond = r.pick(conditions.filter(function (c) { return c.category === cat.id; })), pet = pets[0], type = types[0];
    var month = r.int(0, 11), day = r.int(3, 26), amount = (r.int(90, 480) + r.pick([0, 0.5, 0.75, 0.25])).toFixed(2), provider = r.pick(['Cedar Hollow', 'Maple Ridge', 'Stonebridge', 'Willow Creek']) + ' Veterinary Clinic', invoice = 'INV-' + r.int(10000, 99999);
    var details = {pet: pet.id, type: type.id, category: cat.id, condition: cond.id, provider: provider, invoice_number: invoice, invoice_date: '2027-' + ('0' + (month + 1)).slice(-2) + '-' + ('0' + day).slice(-2), amount: Number(amount)};
    var bill = function () { return lib.pdfText([[provider, 'Invoice ' + invoice, ['Invoice date', MONTHS[month] + ' ' + day + ', 2027'], ['Patient', pet.name + ' (' + pet.species + ')'], ['Reason for visit', cond.name], '',
      ['Examination', lib.money(Number(amount) * 0.4)], ['Tests and treatment', lib.money(Number(amount) * 0.6)], '', ['Total paid', lib.money(amount)]]], {footer: provider + ', page'}); };
    var ok = function (name) { return /\.(pdf|jpe?g|png)$/i.test(name); };
    return {
      variants: ['default', 'button', 'drop', 'replaced', 'reject'],
      params: {uploader: UPLOADER[variant] || 'box'},
      data: {pets: pets, claim_types: types, categories: categories, months: MONTHS, years: ['2026', '2027']},
      kinds: ['claims', 'attachments'], refs: {claims: 'CLM'},
      faults: [{kind: 'ask', op: 'conditions', delay: 600}],
      seed_records: o.path === 'B' ? {claims: [Object.assign({id: 'r_seedclaim', ref: 'CLM-SEED01', status: 'draft', by: 'acct_owner', at: 0}, details)]} : {},
      ask: function (name, input) { if (name === 'conditions') return conditions.filter(function (c) { return c.category === input.category; }).map(function (c) { return {id: c.id, name: c.name}; }); },
      rule: function (kind, op, q, c) {
        if (kind === 'claims') { if (op === 'remove') return {refuse: 'not_allowed'}; var f = q.fields;
          if (op === 'add') f.status = 'draft';
          if (f.status === 'submitted' && !(c.records.attachments || []).some(function (a) { return a.claim === q.current.id; })) return {refuse: 'no_attachment'};
          if (f.status && ['draft', 'submitted'].indexOf(f.status) < 0) return {refuse: 'invalid'};
          if (f.amount !== undefined) f.amount = Number(f.amount);
          return {fields: f}; }
        if (kind === 'attachments') return op === 'update' ? {refuse: 'not_allowed'} : null;
      },
      accept: function (kind, meta) { if (kind !== 'attachments') return 'not_allowed'; if (!ok(meta.name)) return 'type'; if (meta.size > 5 * 1024 * 1024) return 'size'; return null; },
      file: function (key) { return key === 'bill' ? {bytes: bill(), name: 'vet-bill-' + invoice.slice(4) + '.pdf', type: 'application/pdf'} : key === 'bill_wrong' ? {bytes: bill(), name: 'vet-bill-' + invoice.slice(4) + '.heic', type: 'image/heic'} : null; },
      inputs: function () { return {pet: pet, type: type, category: cat, condition: cond, provider: provider, invoice_number: invoice, invoice_month: MONTHS[month], invoice_day: String(day), invoice_year: '2027', amount: amount,
        bill: {name: 'vet-bill-' + invoice.slice(4) + '.pdf', key: 'bill'}, wrong: {name: 'vet-bill-' + invoice.slice(4) + '.heic', key: 'bill_wrong'}, details: details}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
