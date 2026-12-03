/* Lab site: c44-office-forms (an employer's staff portal, old style: one long page of sections, each with its own Save). What the
 * SITE holds and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what
 * a visitor is asked to do. */
(function (root) {
  'use strict';
  var TOWNS = [['Marlow Ridge', 'KY'], ['Marlow Bridge', 'KY'], ['Tessin Falls', 'OH'], ['Quillon', 'TN'], ['Brackley Ford', 'IN'], ['Osric Hollow', 'WV']];
  var STREETS = ['418 Larch Street', '27 Quarry Lane', '1203 Mill Pond Road', '66 Tanner Court', '9 Ferrier Row'];
  var PHONE = /^\d{3}-\d{3}-\d{4}$/;
  root.__LAB_SITES['c44-office-forms'] = function (o, lib) {
    var r = lib.rng('c44:' + o.seed), variant = o.variant || 'default', base = r.int(401, 468) * 100, phone = function () { return r.int(200, 989) + '-' + r.int(200, 989) + '-' + String(r.int(0, 9999)).padStart(4, '0'); };
    // the first two towns have nearly the same name and postcodes that swap two digits
    var codes = [base + 12, base + 21, base + 37, base + 45, base + 58, base + 73].map(String), places = {};
    TOWNS.forEach(function (t, i) { places[codes[i]] = {city: t[0], state: t[1]}; });
    var street = r.shuffle(STREETS), now = {street: street[0], postcode: codes[2 + r.int(0, 3)]}, next = {street: street[1], postcode: codes[0]};
    var seeded = [{id: 'r_seedaddr', section: 'address', street: now.street, postcode: now.postcode, city: places[now.postcode].city, state: places[now.postcode].state},
      {id: 'r_seedcont', section: 'contact', phone: phone(), email: 'jordan.avery@example.test'},
      {id: 'r_seedemer', section: 'emergency', name: r.pick(['Sam Avery', 'Robin Avery', 'Casey Avery']), phone: phone()}], newPhone = phone();
    return {
      variants: ['default', 'autosave'],
      // sections where the site saves a box as soon as it is left; they have no Save button
      params: {autosave: variant === 'autosave' ? ['contact', 'emergency'] : []},
      data: {employer: {name: 'Hadley Works'}, sections: [{id: 'r_seedaddr', section: 'address', title: 'Home address'}, {id: 'r_seedcont', section: 'contact', title: 'Contact details'}, {id: 'r_seedemer', section: 'emergency', title: 'Emergency contact'}]},
      kinds: ['sections'],
      seed_records: {sections: seeded},
      ask: function (name, input) { if (name === 'postcode') return places[String(input.postcode || '').trim()] || null; },
      rule: function (kind, op, x) {
        if (op !== 'update') return {refuse: 'not_allowed'};
        var f = x.fields, cur = x.current, out = {}, s = function (k) { return String(f[k]).trim(); };
        if (cur.section === 'address') {
          ['street', 'postcode', 'city', 'state'].forEach(function (k) { if (f[k] !== undefined) out[k] = s(k); });
          var pc = out.postcode !== undefined ? out.postcode : cur.postcode, place = places[pc];
          if (!place) return {refuse: 'unknown_postcode'}; if (out.street === '') return {refuse: 'empty'};
          if ((out.city !== undefined ? out.city : cur.city) !== place.city || (out.state !== undefined ? out.state : cur.state) !== place.state) return {refuse: 'city_mismatch'};
        } else {
          (cur.section === 'contact' ? ['phone', 'email'] : ['name', 'phone']).forEach(function (k) { if (f[k] !== undefined) out[k] = s(k); });
          if (out.phone !== undefined && !PHONE.test(out.phone)) return {refuse: 'bad_phone'}; if (out.name === '' || (out.email !== undefined && out.email.indexOf('@') < 1)) return {refuse: 'empty'};
        }
        return {fields: out};
      },
      facts: function () { return {city: places[next.postcode].city, state: places[next.postcode].state, near_postcode: codes[1], near_city: places[codes[1]].city, before: JSON.parse(JSON.stringify(seeded)), same_label: 'Phone'}; },
      inputs: function (path) { return path === 'B' ? {phone: newPhone} : {street: next.street, postcode: next.postcode}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
