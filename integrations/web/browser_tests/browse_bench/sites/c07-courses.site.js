/* Lab site: c07-courses (a course library: lessons in two editions, a syllabus, a playlist editor and a lesson player). What the
 * SITE holds and answers for one seed, variant and path. Shared by the lab server and the page preview. It knows nothing of what
 * a visitor is asked to do. */
(function (root) {
  'use strict';
  var TITLES = ['Describing data', 'Mean, median and spread', 'Sampling', 'Confidence intervals', 'Comparing two groups', 'Correlation', 'Simple regression', 'Reading a results table'];
  root.__LAB_SITES['c07-courses'] = function (o, lib) {
    var r = lib.rng('c07:' + o.seed), variant = o.variant || 'default', editions = ['2026', '2027'], lessons = [], byId = {};
    editions.forEach(function (ed) { TITLES.forEach(function (t, i) { var title = ed === '2027' && i === 3 ? 'Intervals and uncertainty' : t;   // one lesson was renamed in the new edition; the others keep their titles
      var x = {id: r.id('l', 7), title: title, edition: ed, number: i + 1, minutes: r.int(6, 14), thumb: ed}; lessons.push(x); byId[x.id] = x; }); });
    if (variant === 'wrong_thumb') lessons.forEach(function (x, i) { if (i % 3 === 1) x.thumb = x.edition === '2027' ? '2026' : '2027'; });   // some thumbnails are the other edition's picture
    var current = lessons.filter(function (x) { return x.edition === '2027'; }), week = r.int(2, 9), picks = r.shuffle([0, 1, 2, 4, 5, 6, 7]).slice(0, 3).map(function (i) { return current[i]; });
    var shelf = r.shuffle(lessons).map(function (x) { return x.id; }), second = picks[1], resumeAt = r.int(60, 150), gap = variant === 'example_late' ? 75 : 30;
    var value = (r.int(120, 980) / 10).toFixed(1), stat = r.pick(['mean', 'median', 'slope', 'difference']);
    // what a lesson's player shows over time: a few lines for each stretch of seconds
    var timeline = function (id) { var x = byId[id]; if (!x) return null; var q = lib.rng('c07:tl:' + o.seed + id), frames = [{at: 0, kind: 'title', lines: ['Lesson ' + x.number, x.title, x.edition + ' edition']}], t = 0, ex = id === second.id ? resumeAt + gap : q.int(90, 200), end = Math.max(x.minutes * 60, ex + 60), n = 1;
      while ((t += q.int(18, 32)) < end) { if (t >= ex && ex >= 0) { frames.push({at: ex, kind: 'example', lines: ['Worked example', 'The ' + (id === second.id ? stat : q.pick(['mean', 'median', 'slope'])) + ' is', id === second.id ? value : (q.int(120, 980) / 10).toFixed(1)]}); t = ex + 20; ex = -1; }
        frames.push({at: t, kind: 'slide', lines: ['Part ' + (++n), q.pick(['Why it matters', 'A common mistake', 'Try it yourself', 'In practice', 'Key idea']), q.pick(['Draw the picture first', 'Check the units', 'Look at the spread', 'Name what varies'])]}); }
      return {lesson: id, duration: end, frames: frames}; };
    var brief = function (x) { return {id: x.id, title: x.title, number: x.number, edition: x.edition}; };
    return {
      variants: ['default', 'wrong_thumb', 'example_late'],
      params: {},
      data: {course: {name: 'Statistics for Everyone', current_edition: '2027'}, editions: editions, lessons: lessons.map(function (x) { return {id: x.id, title: x.title, edition: x.edition, number: x.number, minutes: x.minutes, thumb: x.thumb}; }),
        shelf: shelf, syllabus: {edition: '2027', week: week, lessons: picks.map(function (x) { return {number: x.number, title: x.title}; })}},
      kinds: ['playlists', 'progress'],
      seed_records: o.path === 'B' ? {playlists: [{id: 'r_seedlist', name: 'Week ' + week, lessons: picks.map(function (x) { return x.id; }), by: 'acct_owner', at: 0}], progress: [{id: 'r_seedprog', lesson: second.id, at_seconds: resumeAt, by: 'acct_owner', at: 0}]} : {},
      ask: function (name, input) { if (name === 'timeline') return timeline(input.lesson); },
      rule: function (kind, op, q, c) {
        if (kind === 'playlists') { if (op === 'remove') return null; var f = q.fields, ids = f.lessons === undefined ? (q.current || {}).lessons : f.lessons, nm = String(f.name === undefined ? (q.current || {}).name : f.name).trim();
          if (!nm) return {refuse: 'name_needed'}; if (!Array.isArray(ids) || !ids.length || ids.some(function (id) { return !byId[id]; })) return {refuse: 'invalid'};
          return {fields: {name: nm.slice(0, 60), lessons: ids.slice(0, 20)}}; }
        if (kind === 'progress') { if (op === 'remove') return {refuse: 'not_allowed'}; var lesson = op === 'add' ? q.fields.lesson : q.current.lesson; if (!byId[lesson]) return {refuse: 'invalid'};
          if (op === 'add' && (c.records.progress || []).some(function (p) { return p.lesson === lesson; })) return {refuse: 'exists'};
          return {fields: {lesson: lesson, at_seconds: Math.max(0, Math.round(Number(q.fields.at_seconds) || 0))}}; }
      },
      // the worked example of the lesson a path resumes: when it shows, and what it says
      facts: function () { return {lesson: second.id, resume_at: resumeAt, example_at: resumeAt + gap, statistic: stat, value: value, syllabus: picks.map(brief)}; },
      inputs: function (path) { return path === 'B' ? {playlist: {id: 'r_seedlist', name: 'Week ' + week}, lesson: brief(second), resume_at: resumeAt} : {playlist_name: 'Week ' + week, lessons: picks.map(brief)}; }
    };
  };
})(typeof window !== 'undefined' ? window : globalThis);
