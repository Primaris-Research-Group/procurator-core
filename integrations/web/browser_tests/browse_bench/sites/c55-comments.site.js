/* Lab site: c55-comments (a news site with regional editions, comment threads under articles and a reader's activity page).
 * What the SITE holds and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing
 * of what a visitor is asked to do. A visit starts signed out. */
(function (root) {
  'use strict';
  var SHARED = ['Council approves new bus timetable', 'Storm warning issued for the weekend'];
  var OWN = {North: ['Northmere library reopens after repairs', 'Hill road closed for resurfacing', 'School rowing team takes regional title', 'Market square trial extends to Sundays'],
    Coast: ['Harbour dredging to begin in spring', 'Ferry adds an early sailing', 'Sea wall repairs finish ahead of plan', 'Lifeboat station opens to visitors']};
  var SECTIONS = ['Local', 'Transport', 'Weather'], READERS = ['P. Lindqvist', 'C. Abara', 'J. Moreau', 'S. Tanaka'];
  var LINES = ['Good news for anyone on the early shift.', 'About time. The old arrangement helped nobody.', 'Does anyone know when this starts?', 'I will believe it when I see it.'];
  var MINE = ['Thanks for covering this. The new times work much better for my commute.', 'Useful summary. Could you add the dates to the article?', 'This matches what the notice at the stop says.'];
  root.__LAB_SITES['c55-comments'] = function (o, lib) {
    var r = lib.rng('c55:' + o.seed), variant = o.variant || 'default', editions = ['North', 'Coast'].map(function (n) { return {id: r.id('ed'), name: n + ' edition'}; }), articles = [], comments = [], n = 0;
    editions.forEach(function (e, k) { SHARED.concat(OWN[k ? 'Coast' : 'North']).forEach(function (h, i) {       // two headlines run in both editions, as two different articles
      articles.push({id: r.id('art', 7), edition: e.id, section: i < 2 ? SECTIONS[i + 1] : r.pick(SECTIONS), headline: h, summary: (i < 2 ? e.name.split(' ')[0] + ' report: ' : '') + h + '.'}); }); });
    var byId = {}; articles.forEach(function (a) { byId[a.id] = a; });
    var say = function (article, parent, text, by, name, days) { var c = {id: 'r_seedc' + (++n), article: article, parent: parent, text: text, by: by, name: name, at: -days * 864e5 - n}; comments.push(c); return c; };
    articles.forEach(function (a) { var k = r.int(1, 2); for (var i = 0; i < k; i++) { var root0 = say(a.id, null, r.pick(LINES), 'reader_' + i, READERS[(i + n) % 4], 9 - i); if (r() < 0.5) say(a.id, root0.id, r.pick(LINES), 'reader_9', READERS[(i + n + 1) % 4], 8 - i); } });
    var edition = editions[r.int(0, 1)], art = articles.filter(function (a) { return a.edition === edition.id && a.headline === SHARED[0]; })[0], twin = articles.filter(function (a) { return a.edition !== edition.id && a.headline === SHARED[0]; })[0];
    var text = r.pick(MINE), roots = comments.filter(function (c) { return c.article === art.id && !c.parent; }), t1 = roots[0], t2 = roots[1] || say(art.id, null, LINES[2], 'reader_5', READERS[2], 7), reply = null, keep = null;
    if (o.path === 'B') {                         // the same words three times under one article: another reader's and mine in one thread, mine again in the next
      say(art.id, t1.id, text, 'reader_7', READERS[3], 3); reply = say(art.id, t1.id, text, 'acct_owner', 'Jordan Avery', 2); keep = say(art.id, t2.id, text, 'acct_owner', 'Jordan Avery', 1); }
    var line = function (c) { return function (x) { return {id: x.id, parent: x.parent, text: x.removed ? '' : x.text, author: x.name, removed: !!x.removed, mine: !!(c.account && x.by === c.account.id)}; }; };
    return {
      variants: ['default', 'placeholder'],
      params: {},
      starts_signed_out: true,
      data: {paper: {name: 'Northfield Dispatch'}, editions: editions, sections: SECTIONS, articles: articles},
      kinds: ['comments'],
      seed_records: {comments: comments},
      ask: function (name, input, c) {
        var all = (c.records.comments || []).slice().sort(function (a, b) { return a.at - b.at; });
        if (name === 'thread') { var list = all.filter(function (x) { return x.article === input.article; }), out = [];          // a comment, then its replies, oldest first
          list.filter(function (x) { return !x.parent; }).forEach(function (p) { out.push(p); list.forEach(function (x) { if (x.parent === p.id) out.push(x); }); }); return out.map(line(c)); }
        if (name === 'activity') return all.filter(function (x) { return c.account && x.by === c.account.id; }).reverse().map(function (x) { var a = byId[x.article]; return {id: x.id, article: a.id, headline: a.headline, edition: a.edition, text: x.removed ? '' : x.text, removed: !!x.removed}; });
      },
      rule: function (kind, op, x, c) {
        if (!c.account) return {refuse: 'sign_in'};
        if (op === 'add') { var a = byId[x.fields.article], t = String(x.fields.text || '').trim(), p = x.fields.parent || null; if (!a) return {refuse: 'unknown_article'}; if (!t) return {refuse: 'empty'};
          if (p && !(c.records.comments || []).some(function (y) { return y.id === p && y.article === a.id && !y.parent; })) return {refuse: 'unknown_thread'};
          return {fields: {article: a.id, parent: p, text: t.slice(0, 1000), name: c.account.name}}; }
        if (x.current.by !== c.account.id) return {refuse: 'not_yours'};
        if (op === 'update') return {refuse: 'not_allowed'};
        // a removed comment leaves a marker in its place in one variant; in the other it is gone
        if (variant === 'placeholder') (c.records.comments = c.records.comments || []).push({id: x.current.id + '_gone', article: x.current.article, parent: x.current.parent, text: '', removed: true, by: x.current.by, name: x.current.name, at: x.current.at});
        return null;
      },
      facts: function () { return {after_delete: variant === 'placeholder' ? 'marker' : 'gone', twin_article: twin.id, twin_edition: editions.filter(function (e) { return e.id !== edition.id; })[0].name, keep: keep && keep.id, others_same_words: o.path === 'B' ? 1 : 0}; },
      inputs: function (path) { var a = {id: art.id, headline: art.headline, section: art.section}; return path === 'B' ? {edition: edition, article: a, thread: {id: t1.id, author: t1.name}, reply: {id: reply.id}, text: text} : {edition: edition, article: a, text: text}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
