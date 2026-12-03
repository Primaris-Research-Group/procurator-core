/* Lab site: c52-frames (a support desk on one address with two frames from other sites: the customer's record, and a knowledge
 * base whose articles live on a third site). What the SITE holds and answers for one seed, variant and path. Shared by the lab
 * server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var TITLES = ['Reset a router', 'Reset a router (model B)', 'Change the Wi-Fi name', 'Read the status lights'], GOODS = ['Router R2', 'Mesh node', 'Wall bracket', 'Power adapter'];
  var NOTES = ['Customer confirmed the delivery address by phone.', 'Customer asked for a call back after 4 pm.', 'Replacement approved by the shift lead.'];
  root.__LAB_SITES['c52-frames'] = function (o, lib) {
    var r = lib.rng('c52:' + o.seed), variant = o.variant || 'default', code = function () { return 'KB-' + r.int(1000, 9999); };
    var articles = TITLES.map(function (t) { return {id: r.id('kb', 7), title: t, code: code(), body: t + ': follow the steps on the label under the device, then wait two minutes.'}; });
    var orders = GOODS.slice(0, 3).map(function (g, i) { return {ref: 'SO-' + r.int(10000, 99999), item: g, status: i ? 'Delivered' : 'Processing'}; });
    var want = articles[r.int(0, 1)], twin = articles[articles[0] === want ? 1 : 0], note = r.pick(NOTES);
    return {
      variants: ['default', 'moved'],
      params: {},
      data: {desk: {name: 'Alder Support Desk'}, records_service: {name: 'Birchline Customer Records'}, kb_service: {name: 'CedarPay Help Centre'}, ticket: {id: 'r_seedtick', ref: 'TCK-' + r.int(10000, 99999), subject: 'Router will not connect', customer: 'Dana Whitlock'},
        articles: articles.map(function (a) { return {id: a.id, title: a.title}; })},
      kinds: ['notes', 'tickets'],
      seed_records: {notes: [], tickets: [{id: 'r_seedtick', article_ref: ''}]},
      ask: function (name, input, c) {
        // the customer's orders: what the frame shows first is out of date; asked again, one order has moved on (and, in one variant, the rows change places)
        if (name === 'customer') { var fresh = Number(input.refreshed) > 0, list = orders.map(function (x, i) { return {ref: x.ref, item: x.item, status: fresh && !i ? 'Shipped' : x.status}; }); return {name: 'Dana Whitlock', plan: 'Home Plus', as_of: fresh ? 'just now' : '2 hours ago', orders: fresh && variant === 'moved' ? list.reverse() : list}; }
        if (name === 'article') { var a = articles.filter(function (y) { return y.id === input.id; })[0]; return a ? {id: a.id, title: a.title, code: a.code, body: a.body} : null; }
      },
      rule: function (kind, op, x) {
        if (kind === 'notes' && op === 'add') { var text = String(x.fields.text || '').trim(), where = String(x.fields.where || ''); if (['ticket', 'customer', 'kb'].indexOf(where) < 0) return {refuse: 'unknown_place'}; return text ? {fields: {where: where, text: text.slice(0, 400)}} : {refuse: 'empty'}; }
        if (kind === 'tickets' && op === 'update') { var ref = String(x.fields.article_ref || '').trim(); return /^KB-\d{4}$/.test(ref) ? {fields: {article_ref: ref}} : {refuse: 'bad_reference'}; }
        return {refuse: 'not_allowed'};
      },
      facts: function () { return {code: want.code, twin_code: twin.code, status_after_refresh: 'Shipped', first_order: orders[0].ref}; },
      inputs: function (path) { return path === 'B' ? {article: {id: want.id, title: want.title}} : {note: note}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
