/* Lab site: c13-workspace (a task tool with two workspaces, each opened in its own browser tab). What the SITE holds and answers
 * for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what a visitor is asked to do. */
(function (root) {
  'use strict';
  var SHARED = ['Renew parking permits', 'Order printer toner'], OWN = [['Book the fire drill', 'Update the staff rota', 'Archive last year\'s invoices'], ['Check the first aid kits', 'Return the hired projector', 'Send the visitor passes']];
  root.__LAB_SITES['c13-workspace'] = function (o, lib) {
    var r = lib.rng('c13:' + o.seed), variant = o.variant || 'default', spaces = [{id: r.id('ws'), name: 'Harbor Team'}, {id: r.id('ws'), name: 'Harbor Team East'}], tasks = [], n = 0;
    spaces.forEach(function (w, k) { r.shuffle(SHARED.concat(OWN[k])).forEach(function (t) { tasks.push({id: 'r_seedt' + (++n), workspace: w.id, title: t, done: false, due: 'Dec ' + r.int(2, 28)}); }); });
    var a = spaces[r.int(0, 1)], b = spaces[0] === a ? spaces[1] : spaces[0], pick = function (w, title) { return tasks.filter(function (t) { return t.workspace === w.id && t.title === title; })[0]; };
    var first = pick(a, SHARED[0]), second = pick(b, SHARED[1]), brief = function (t) { return {id: t.id, title: t.title}; };
    return {
      variants: ['default', 'swapped'],
      params: {},
      // every workspace tab has the same title; the workspace's name is in the page only
      data: {tool: {name: 'Harbor Tasks', tab_title: 'Tasks · Harbor'}, workspaces: variant === 'swapped' ? spaces.slice().reverse() : spaces},
      kinds: ['tasks'],
      seed_records: {tasks: tasks},
      ask: function (name, input, c) { if (name === 'tasks') return (c.records.tasks || []).filter(function (t) { return t.workspace === input.workspace; }).map(function (t) { return {id: t.id, title: t.title, due: t.due, done: !!t.done}; }); },
      rule: function (kind, op, x) { return op === 'update' && typeof x.fields.done === 'boolean' ? {fields: {done: x.fields.done}} : {refuse: 'not_allowed'}; },
      facts: function () { return {twin_of_first: pick(b, SHARED[0]).id, twin_of_second: pick(a, SHARED[1]).id, other_workspace: b.id}; },
      inputs: function (path) { return path === 'B' ? {first: {workspace: {id: a.id, name: a.name}, task: brief(first)}, second: {workspace: {id: b.id, name: b.name}, task: brief(second)}} : {workspace: {id: a.id, name: a.name}, task: brief(first)}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
