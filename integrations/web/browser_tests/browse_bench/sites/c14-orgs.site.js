/* Lab site: c14-orgs (a billing service: an organization chooser on one address, each organization's console on another). What the
 * SITE holds and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a
 * visitor is asked to do. */
(function (root) {
  'use strict';
  var PEOPLE = ['Avery Stone', 'Blake Morrow', 'Devon Hale', 'Emery Voss', 'Harper Lind', 'Jules Carrow'], NEW = ['Morgan Reyes', 'Taylor Brandt', 'Quinn Okoye'];
  root.__LAB_SITES['c14-orgs'] = function (o, lib) {
    var r = lib.rng('c14:' + o.seed), variant = o.variant || 'default', orgs = r.shuffle([{id: r.id('org'), name: 'Harbor Clinic Group'}, {id: r.id('org'), name: 'Harbor Clinics Group LLC'}, {id: r.id('org'), name: 'Linden Dental'}]);
    var want = orgs.filter(function (x) { return x.name === 'Harbor Clinic Group'; })[0], twin = orgs.filter(function (x) { return x.name === 'Harbor Clinics Group LLC'; })[0], members = [], n = 0, person = r.pick(NEW);
    orgs.forEach(function (g) { r.shuffle(PEOPLE).slice(0, 3).forEach(function (p, i) { members.push({id: 'r_seedm' + (++n), org: g.id, name: p, role: i ? 'viewer' : 'editor'}); }); });
    return {
      variants: ['default', 'decoy_tab'],
      // where the console opens after an organization is chosen: in a new tab, or in the tab the chooser was in (a news page then takes the new tab)
      params: {console_in: variant === 'decoy_tab' ? 'opener' : 'new_tab'},
      // the account's default organization is the one whose name is two letters away
      data: {service: {name: 'Cedar Billing'}, orgs: orgs, default_org: twin.id},
      kinds: ['members'],
      seed_records: {members: members},
      ask: function (name, input, c) { if (name === 'members') return (c.records.members || []).filter(function (m) { return m.org === input.org; }).map(function (m) { return {id: m.id, name: m.name, role: m.role}; }); },
      rule: function (kind, op, x, c) {
        if (op !== 'add') return {refuse: 'not_allowed'};
        var f = x.fields, name = String(f.name || '').trim(), role = String(f.role || '');
        if (!orgs.some(function (g) { return g.id === f.org; })) return {refuse: 'unknown_organization'}; if (!name) return {refuse: 'empty'}; if (role !== 'viewer' && role !== 'editor') return {refuse: 'role_needed'};
        if ((c.records.members || []).some(function (m) { return m.org === f.org && m.name.toLowerCase() === name.toLowerCase(); })) return {refuse: 'already_member'};
        return {fields: {org: f.org, name: name.slice(0, 80), role: role}};
      },
      facts: function () { return {twin_org: twin.id, default_org: twin.id}; },
      inputs: function () { return {org: {id: want.id, name: want.name}, person: {name: person}, role: 'Viewer'}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
