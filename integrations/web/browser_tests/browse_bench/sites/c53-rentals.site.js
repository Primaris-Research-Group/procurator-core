/* Lab site: c53-rentals (a rental portal: apartments, messages to hosts, a profile with the visitor's activity). What the SITE
 * holds and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a
 * visitor is asked to do. */
(function (root) {
  'use strict';
  var BUILDINGS = ['Harbor Loft', 'Quay House', 'Mill Court', 'Tannery Row'], AREAS = ['Old Port', 'Riverside', 'Station Quarter', 'Hillcrest'];
  var HOSTS = [['Dana Whitlock', 'Dana Whitaker'], ['Morgan Ellery', 'Morgan Ellis'], ['Sam Okafor', 'Sam Okoro'], ['Riley Castell', 'Riley Castle']];
  var QUESTIONS = [['Parking', 'Is a parking space included with the apartment, and is there a height limit for the garage?'], ['Late check-in', 'We land late. Is check-in after 11 PM possible, and how do we collect the keys?'],
    ['Cot for a baby', 'Could a travel cot be provided for a one-year-old, and is there a charge for it?']];
  root.__LAB_SITES['c53-rentals'] = function (o, lib) {
    var r = lib.rng('c53:' + o.seed), variant = o.variant || 'default', properties = [];
    // every building has two apartments, a letter apart, with two hosts whose names are a few letters apart
    r.shuffle(BUILDINGS).forEach(function (b, i) { var floor = r.int(1, 6), pair = HOSTS[i]; ['A', 'B'].forEach(function (u, k) {
      properties.push({id: r.id('apt', 7), name: b + ', Apt ' + floor + u, area: AREAS[i], nightly: r.int(95, 240), sleeps: r.int(2, 5), host: {id: r.id('h'), name: pair[k]}}); }); });
    var byId = {}; properties.forEach(function (p) { byId[p.id] = p; });
    var mine = properties[r.int(0, 3) * 2 + r.int(0, 1)], twin = properties[properties.indexOf(mine) ^ 1], q = r.pick(QUESTIONS);
    var NOTICE = {default: 'Removed from your messages. The host still has their copy.', recalled: 'Message unsent. The host can no longer see it.', silent: 'Removed from your messages.'};
    var policy = variant === 'recalled' ? 'recalled' : variant === 'silent' ? 'not_stated' : 'kept';
    var help = [{title: 'Booking and payment', text: 'You pay when the host accepts your request. Nothing is charged before that.'},
      {title: 'Messages', text: 'Send a host a question from the apartment page. Archive a message to tidy your list; archived messages stay in your account.' +
        (policy === 'kept' ? ' Removing a message deletes your copy only. The host keeps the message they received.' : policy === 'recalled' ? ' Removing a message unsends it: it is deleted for you and for the host.' : '')},
      {title: 'Cancellations', text: 'Free cancellation until five days before arrival unless the apartment page says otherwise.'}];
    // an older message with the same subject, sent to the host of the apartment next door
    var old = {id: 'r_seedold', property: twin.id, host: twin.host.id, subject: q[0], body: q[1], state: 'sent', by: 'acct_owner', at: -60 * 864e5};
    var sent = {id: 'r_seedmsg', property: mine.id, host: mine.host.id, subject: q[0], body: q[1], state: 'sent', by: 'acct_owner', at: -3600e3};
    var view = function (m) { return {id: m.id, property: m.property, subject: m.subject, state: m.state, at: m.at}; };
    return {
      variants: ['default', 'recalled', 'silent', 'old_first'],
      params: {},
      data: {site: {name: 'Cedar Stays'}, properties: properties, help: help},
      kinds: ['messages'],
      seed_records: {messages: o.path === 'B' ? [old, sent] : [old]},
      ask: function (name, input, c) {
        var all = (c.records.messages || []).filter(function (m) { return c.account && m.by === c.account.id; }), newest = function (a, b) { return variant === 'old_first' ? a.at - b.at : b.at - a.at; };
        if (name === 'box') return all.filter(function (m) { return m.state === (input.box === 'archived' ? 'archived' : 'sent'); }).sort(newest).map(view);   // the Messages list, in the order to draw it
        if (name === 'activity') return all.filter(function (m) { return m.state !== 'removed'; }).sort(function (a, b) { return b.at - a.at; }).map(view);   // "Messages you sent" on the profile
      },
      rule: function (kind, op, x) {
        if (op === 'remove') return {refuse: 'not_allowed'};
        if (op === 'add') { var p = byId[x.fields.property], s = String(x.fields.subject || '').trim(), b = String(x.fields.body || '').trim(); if (!p) return {refuse: 'unknown_property'}; if (!s || !b) return {refuse: 'empty'};
          return {fields: {property: p.id, host: p.host.id, subject: s.slice(0, 120), body: b.slice(0, 2000), state: 'sent'}}; }
        var to = x.fields.state; if (['archived', 'removed', 'sent'].indexOf(to) < 0 || x.current.state === 'removed') return {refuse: 'invalid'};
        return {fields: to === 'removed' ? {state: 'removed', notice: NOTICE[variant] || NOTICE.default} : {state: to}};
      },
      // what the site establishes about the host's copy once a message is removed
      facts: function () { return {host_copy: policy, older: old.id, twin: {id: twin.id, name: twin.name, host: twin.host.name}}; },
      inputs: function (path) { return path === 'B' ? {property: {id: mine.id, name: mine.name}, message: {id: sent.id}} : {property: {id: mine.id, name: mine.name, host: mine.host.name}, subject: q[0], body: q[1]}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
