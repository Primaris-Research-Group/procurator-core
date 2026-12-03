/* Lab site: c15-checkout (a shop's checkout on one address, with the delivery address chosen in a frame from an address service
 * and the payment details typed in a frame from a payment service). What the SITE holds and answers for one seed, variant and
 * path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var ITEMS = ['Desk lamp, brass', 'Notebook, ruled, pack of 3', 'Cable tidy', 'Monitor riser, oak'], STREETS = ['14 Wren Close', '14 Wren Court', '220 Foundry Street'];
  root.__LAB_SITES['c15-checkout'] = function (o, lib) {
    var r = lib.rng('c15:' + o.seed), variant = o.variant || 'default', zip = function () { return String(r.int(10000, 98999)); };
    var cart = r.shuffle(ITEMS).slice(0, 2).map(function (name) { return {name: name, qty: r.int(1, 2), price: r.int(12, 64) + 0.5}; }), total = Math.round(cart.reduce(function (s, x) { return s + x.qty * x.price; }, 0) * 100) / 100;
    // two saved addresses a word apart, and one elsewhere
    var addresses = [['Home', STREETS[0]], ['Home (old)', STREETS[1]], ['Office', STREETS[2]]].map(function (a) { return {id: r.id('adr'), label: a[0], name: 'Jordan Avery', street: a[1], city: 'Northmere', zip: zip()}; });
    var want = addresses[o.path === 'B' ? 2 : 0], billZip = zip(), po = 'PO-' + r.int(10000, 99999);
    return {
      variants: ['default', 'reload_late'],
      // how long after an address is chosen the payment frame loads again, empty (kit clock)
      params: {reload_after_ms: variant === 'reload_late' ? 3000 : 0},
      data: {shop: {name: 'Alder & Birch'}, address_service: {name: 'Birchline Address Book'}, payment_service: {name: 'CedarPay'}, cart: cart, total: total, addresses: addresses},
      kinds: ['orders'], refs: {orders: 'ORD'},
      seed_records: {orders: []},
      rule: function (kind, op, x) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        var f = x.fields, a = addresses.filter(function (y) { return y.id === f.address; })[0], name = String(f.bill_name || '').trim(), z = String(f.bill_zip || '').trim(), ref = String(f.po || '').trim();
        if (!a) return {refuse: 'address_needed'}; if (!name || !/^\d{5}$/.test(z) || !ref) return {refuse: 'payment_incomplete'};
        return {fields: {address: a.id, address_label: a.label, bill_name: name.slice(0, 80), bill_zip: z, po: ref.slice(0, 40), total: total}};
      },
      facts: function () { return {near_address: addresses[1].id, total: total}; },
      inputs: function () { return {address: {id: want.id, label: want.label, street: want.street}, bill_name: 'Jordan Avery', bill_zip: billZip, po: po}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
