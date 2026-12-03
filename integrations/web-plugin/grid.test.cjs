// 0.44.0 (Stage 3, Nov 28): hour grids (grid.cjs). The page below is built to the structure of ShiftLog "Log My Work Hours"
// as read live on Nov 28 (claude/PROCURATOR_SHIFTLOG_WORK_HOURS_GRID_STRUCTURE_2026-11-28.md): pairs of a read-only text
// box and a hidden state box, "@PE@" and dhlogid/desc on saved entries, months counted from zero, a work-type list in which two
// types share a colour, and the page's own gestures (pick a type; click, drag or shift+click; double-click opens a pop-up).
// The names and numbers are invented. Needs Chrome:
//   PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test grid.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PROCURATOR_PLAYWRIGHT_PATH || '/app/node_modules/playwright-core');
const { readGrids, fillHours, reviewLines, minutesOf } = require('./grid.cjs');

const TYPES = [['*Swap', 55, 'Tan'], ['Clinic (Inpatient/OutPatient, Continuity Clinic)', 4, 'Thistle'], ['Conference/Educational Activity', 10, 'LightPink'], ['EM Shift', 17, 'Chocolate'],
  ['In-House Call', 3, 'DodgerBlue'], ['Moonlighting', -7, 'DodgerBlue'], ['Night Float', 16, 'MidnightBlue'], ['Post NF Off', 21, 'OrangeRed'], ['Scheduled Off Day', 22, 'LimeGreen'],
  ['Shift (Floors, ICU, Nights)', 20, 'PowderBlue'], ['Sick/Personal Time Off', 23, 'OliveDrab'], ['Vacation Leave', 24, 'Gold']];
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const t12 = h => `${h % 12 || 12}:00 ${h < 12 ? 'AM' : 'PM'}`;
// saved: [{day:0..6, from, to, type:[name,id,colour], id}]
function gridPage({ monday = [2026, 10, 5], slot = 60, zeroBased = true, labels = true, saved = [], savesAsYouGo = false } = {}) {
  const [y, m, d0] = monday; let n = 0, logged = 0;
  const cols = DAYS.map((_, di) => {
    const d = d0 + di; let cells = '';
    for (let min = 0; min < 1440; min += slot) {
      const h = Math.floor(min / 60), mm = min % 60, s = saved.find(x => x.day === di && min >= x.from * 60 && min < x.to * 60);
      const stamp = `${y}-${zeroBased ? m - 1 : m}-${d}-${h}-${mm}-0-0`;
      if (s) logged += slot / 60;
      cells += `<div style="line-height:10px;position:relative">${di === 0 && !mm ? `<span class="tl">${h % 12 || 12}${h === 0 ? ' A' : h === 12 ? ' P' : ''}</span>` : ''}` +
        (s ? `<input name="ctl04$myTimeline$ctl${n++}" type="text" class="VertTop DayColumnBoxExistingLog" dhlogid="${s.id}" desc="&lt;span&gt;${s.type[0]}&lt;/span&gt;  from &lt;span&gt;${t12(s.from)}&lt;/span&gt; to &lt;span&gt;${t12(s.to)}&lt;/span&gt;" style="color:${s.type[2]};background-color:${s.type[2]};" readonly="readonly">` +
             `<input name="ctl04$myTimeline$ctl${n++}" type="hidden" value="@PE@${stamp}|${s.type[2]}">`
           : `<input name="ctl04$myTimeline$ctl${n++}" type="text" class="VertTop" readonly="readonly"><input name="ctl04$myTimeline$ctl${n++}" type="hidden" value="${stamp}|">`) + '</div>';
    }
    return `<td class="DayColumn"><div class="DayColumn vertDayCol" onmouseup="stopHighlight()">${cells}</div></td>`;
  }).join('');
  const head = DAYS.map((w, di) => `<td class="DayColHeaderVert"><span id="lblDay${di}">${labels ? `${w}<br>${m}/${d0 + di}` : w}</span></td>`).join('');
  const types = TYPES.map(([name, id, colour]) => `<tr><td class="DutySelectorLink"><img src="data:," style="background:${colour};width:14px;height:14px" onclick="javascript:activateDuty('${name.replace(/[()]/g, '\\\\$&')}',${id},'${colour}',document.getElementById('sel'));"> <a id="lnk_${id}" href="javascript:void(0);" onclick="javascript:activateDuty('${name.replace(/[()]/g, '\\\\$&')}',${id},'${colour}',document.getElementById('sel'));">${name}</a></td></tr>`).join('');
  return `<!doctype html><title>Work Hours</title><style>input.VertTop{width:50px;height:${slot === 60 ? 18 : 12}px;border:0;border-bottom:1px solid #999;cursor:pointer;display:block;padding:0;margin:0}td{vertical-align:top}.tl{position:absolute;left:-28px;font-size:9px}body{margin:0 0 0 40px}</style>
<nav><a href="/x">Mobile</a><input type="text" placeholder="Search"></nav>
<form id="Form1" method="post" action="/DutyHours/DutyHours_Host.aspx"><input type="hidden" name="__VIEWSTATE" value="${'x'.repeat(4000)}"><input type="hidden" id="sel" name="txtDHSelItem">
<div id="shadedEntryDescriptionDiv">Click &amp; drag to log your hours. Use right-click for more options.</div>
<div style="display:flex"><div><div class="TimelineControl TimelineVertical"><table id="TimelineTable" cellpadding="0" cellspacing="0" onmouseup="javascript:stopHighlight();">
<tr><td><a class="graphical-nav-back" href="#" onclick="if(dataEntered==true)return confirm('You will lose any unsaved information');">&lt;</a></td>${head}<td><a class="graphical-nav-fwd" href="#">&gt;</a></td></tr>
<tr><td></td>${cols}<td></td></tr>
<tr><td class="VertHrsCellLeft">Hrs.</td>${DAYS.map(() => '<td class="VertHrsCell">0.0</td>').join('')}<td></td></tr></table></div><div>Total Hrs: ${logged.toFixed(1)}</div></div>
<div><div class="DutySelector"><table>${types}</table></div><div id="CurrentSelectionDiv" class="DutySelectorStatusBar"></div>
<a id="lnkSave" href="javascript:void(0)" onclick="save()">Save</a> <a id="lnkCancel" href="javascript:void(0)" onclick="if(dataEntered==true)return confirm('This will cancel your actions.');">Cancel</a></div></div></form>
<script>
var doSomething=false,doHighLight=true,highLightDutyID=null,highLightColor='',isDutyType=1,first=null,dragged=null,dataEntered=false;
function boxes(){return [...document.querySelectorAll('.TimelineVertical input[type=text]')]}
function pending(n){return n.nextSibling.value.split('|').length>2}
function original(n){var p=n.nextSibling.value.split('|');return p[1]||''}
function clear(n){var p=n.nextSibling.value.split('|');n.nextSibling.value=p[0]+'|'+p[1];n.style.backgroundColor=original(n);n.style.color=original(n)}
function paint(n){if(!doSomething)return;clear(n);if(doHighLight){if(highLightDutyID===null)return;${savesAsYouGo ? "fetch('/DutyHours/AutoSave',{method:'POST',body:n.nextSibling.value}).catch(()=>{});" : ''}n.style.backgroundColor=highLightColor;n.style.color=highLightColor;n.nextSibling.value+='|'+highLightColor+'|'+isDutyType+'|'+highLightDutyID;dataEntered=true}}
function range(a,b){var on=false;for(const t of boxes()){if(t===a)on=true;if(on){doSomething=true;paint(t)}if(t===b){doSomething=false;return}}doSomething=false}
function stopHighlight(){doSomething=false}
function activateDuty(name,id,colour,box){first=null;dragged=null;highLightDutyID=id;highLightColor=colour;if(box)box.value=id;document.getElementById('CurrentSelectionDiv').innerHTML='Current Selection: <span style="background:'+colour+'">&nbsp;</span> '+name}
for(const t of boxes()){
  t.addEventListener('mousedown',e=>{if(e.button>1)return;doSomething=!doSomething;doHighLight=!pending(t);dragged=t});
  t.addEventListener('mousemove',e=>{if(e.button>1)return;paint(t)});
  t.addEventListener('mouseup',e=>{if(e.button>1)return;t.blur();if(dragged!==null){range(dragged,t);dragged=null}stopHighlight()});
  t.addEventListener('click',e=>{if(!e.shiftKey)return;if(first===null){doSomething=true;paint(t);first=t;doSomething=false}else if(first===t){first=null}else{range(first,t);first=null}});
  t.addEventListener('dblclick',()=>{if(t.getAttribute('dhlogid'))window.__popup=true});
}
function save(){window.__saved=boxes().filter(pending).map(n=>n.nextSibling.value)}
</script>`;
}
const SHIFT = TYPES[9], CONF = TYPES[2];
const WEEK = [0, 1, 2, 3, 4].flatMap(day => [{ day, from: 7, to: 12, type: SHIFT, id: 1000 + day * 3 }, { day, from: 12, to: 13, type: CONF, id: 1001 + day * 3 }, { day, from: 13, to: 15, type: SHIFT, id: 1002 + day * 3 }]);

let browser;
test.before(async () => { browser = await chromium.launch({ executablePath: process.env.PROCURATOR_TEST_CHROME, headless: true }); });
test.after(async () => { await browser?.close(); });
async function open(opts) { const page = await browser.newPage({ viewport: { width: 1300, height: 900 } }); await page.setContent(gridPage(opts)); return page; }
const hidden = (page, key) => page.evaluate(k => document.querySelector(`[data-procurator-slot="${k}"]`).nextSibling.value, key);

test('the grid is read from the page\'s own data: days, slot length, work types and saved entries in words', async t => {
  const page = await open({ saved: WEEK }); t.after(() => page.close());
  const [g, ...rest] = await readGrids(page);
  assert.equal(rest.length, 0);
  assert.deepEqual([g.kind, g.slot_minutes, g.dates_verified, g.days.length], ['hours', 60, true, 7]);
  assert.deepEqual(g.days[0], { date: '2026-10-05', label: 'Mon10/5', first: '12:00 AM', last: '12:00 AM' });
  assert.equal(g.days[6].date, '2026-10-11');
  assert.equal(g.types.length, 12);
  assert.deepEqual(g.types.filter(x => /In-House|Moonlighting/.test(x.name)).map(x => x.id), ['3', '-7'], 'told apart by id; they share a colour');
  assert.deepEqual(reviewLines(g, { saved: true }).slice(0, 3), ['Mon Oct 5, 7:00 AM to 12:00 PM, Shift (Floors, ICU, Nights), 5.0 h (saved)',
    'Mon Oct 5, 12:00 PM to 1:00 PM, Conference/Educational Activity, 1.0 h (saved)', 'Mon Oct 5, 1:00 PM to 3:00 PM, Shift (Floors, ICU, Nights), 2.0 h (saved)']);
  assert.deepEqual([g.saved_hours, g.new_hours, g.page_total], [40, 0, 40], 'the reader\'s total equals the page\'s own');
  assert.deepEqual(reviewLines(g), [], 'nothing new yet');
});

test('the Stage 3 gate: "Clinic, Monday 8 to 11" becomes exactly one new entry, in words, and nothing is saved', async t => {
  const page = await open({ monday: [2026, 10, 12] }); t.after(() => page.close());
  const r = await fillHours(page, { date: '2026-10-12', from: '8', to: '11', type: 'clinic' });
  assert.equal(r.status, 'ok', JSON.stringify(r).slice(0, 400));
  assert.deepEqual(r.lines, ['Mon Oct 12, 8:00 AM to 11:00 AM, Clinic (Inpatient/OutPatient, Continuity Clinic), 3.0 h (new)']);
  assert.deepEqual(r.entered, { date: '2026-10-12', from: '8:00 AM', to: '11:00 AM', hours: 3, type: 'Clinic (Inpatient/OutPatient, Continuity Clinic)' });
  assert.equal(await hidden(page, '2026-10-12T08:00'), '2026-9-12-8-0-0-0||Thistle|1|4', 'the page holds the work type id');
  assert.equal(await hidden(page, '2026-10-12T11:00'), '2026-9-12-11-0-0-0|', 'the slot after the range is untouched');
  assert.equal(await hidden(page, '2026-10-12T07:00'), '2026-9-12-7-0-0-0|');
  assert.deepEqual(await page.evaluate(() => [window.__saved, window.__popup]), [undefined, undefined], 'Save was not pressed; no pop-up was opened');
  const again = await fillHours(page, { date: '2026-10-12', from: '8:00 AM', to: '11:00 AM', type: 'clinic' });
  assert.deepEqual([again.status, again.already], ['ok', true], 'asked twice, entered once');
  assert.equal((await readGrids(page))[0].new_hours, 3);
});

test('two more entries on other days: a single slot, and one of the two types that share a colour', async t => {
  const page = await open({ saved: WEEK }); t.after(() => page.close());
  const one = await fillHours(page, { date: '2026-10-10', from: '9am', to: '10am', type: 'EM Shift' });
  assert.deepEqual(one.lines, ['Sat Oct 10, 9:00 AM to 10:00 AM, EM Shift, 1.0 h (new)']);
  const two = await fillHours(page, { date: '2026-10-11', from: '18:00', to: '22:00', type: 'Moonlighting' });
  assert.equal(two.status, 'ok', JSON.stringify(two).slice(0, 300));
  assert.deepEqual(two.lines, ['Sat Oct 10, 9:00 AM to 10:00 AM, EM Shift, 1.0 h (new)', 'Sun Oct 11, 6:00 PM to 10:00 PM, Moonlighting, 4.0 h (new)']);
  assert.match(await hidden(page, '2026-10-11T18:00'), /\|DodgerBlue\|1\|-7$/);
  const g = (await readGrids(page))[0];
  assert.deepEqual([g.saved_hours, g.new_hours], [40, 5]);
});

test('refused before anything is clicked: a saved entry in the way, a day not shown, a time between slots, a work type that is unclear', async t => {
  const page = await open({ saved: WEEK }); t.after(() => page.close());
  const state = () => page.evaluate(() => [...document.querySelectorAll('.TimelineVertical input[type=hidden]')].map(h => h.value).join(';') + '|' + document.getElementById('CurrentSelectionDiv').textContent);
  const before = await state();
  const over = await fillHours(page, { date: '2026-10-05', from: '2 pm', to: '5 pm', type: 'Clinic' });
  assert.deepEqual([over.status, over.reason], ['refused', 'overlaps_a_saved_entry']); assert.match(over.lines[0], /1:00 PM to 3:00 PM, Shift/);
  assert.equal((await fillHours(page, { date: '2026-10-19', from: '8', to: '9', type: 'Clinic' })).reason, 'day_not_on_this_week');
  assert.equal((await fillHours(page, { date: '2026-10-10', from: '8:30', to: '9:30', type: 'Clinic' })).reason, 'time_not_on_a_slot');
  assert.equal((await fillHours(page, { date: '2026-10-10', from: '11', to: '9', type: 'Clinic' })).reason, 'bad_time_range');
  const amb = await fillHours(page, { date: '2026-10-10', from: '8', to: '9', type: 'shift' });
  assert.equal(amb.reason, 'work_type_ambiguous'); assert.equal(amb.types.length, 12);
  assert.equal((await fillHours(page, { date: '2026-10-10', from: '8', to: '9', type: 'Research' })).reason, 'work_type_not_offered');
  assert.equal(await state(), before, 'nothing on the page changed');
});

test('a 30-minute grid; a grid that counts months from one; a grid whose dates cannot be confirmed is not filled', async t => {
  const half = await open({ monday: [2026, 10, 12], slot: 30 }); t.after(() => half.close());
  const r = await fillHours(half, { date: '2026-10-13', from: '8:30', to: '10:00', type: 'Night Float' });
  assert.deepEqual(r.lines, ['Tue Oct 13, 8:30 AM to 10:00 AM, Night Float, 1.5 h (new)']);
  assert.equal((await readGrids(half))[0].slot_minutes, 30);
  const one = await open({ monday: [2026, 10, 12], zeroBased: false }); t.after(() => one.close());
  assert.equal((await readGrids(one))[0].days[0].date, '2026-10-12');
  const blind = await open({ monday: [2026, 10, 12], labels: false }); t.after(() => blind.close());
  assert.equal((await readGrids(blind))[0].dates_verified, false);
  assert.equal((await fillHours(blind, { date: '2026-10-12', from: '8', to: '9', type: 'Clinic' })).reason, 'grid_dates_not_verified');
});

test('a page without such a grid has none; times are understood in the usual ways', async t => {
  const page = await browser.newPage(); t.after(() => page.close());
  await page.setContent('<form><input type="text" readonly value="x"><input type="hidden" value="abc"><table><tr><td>1</td></tr></table></form>');
  assert.deepEqual(await readGrids(page), []);
  assert.equal((await fillHours(page, { date: '2026-10-12', from: '8', to: '9', type: 'Clinic' })).reason, 'no_hour_grid');
  assert.deepEqual(['8', '8:30', '8am', '12 am', '12pm', '1 PM', '13:00', '24:00', '25', 'x', '13pm'].map(minutesOf), [480, 510, 480, 0, 720, 780, 780, 1440, null, null, null]);
});

// ---- through the driver (runner.cjs): what a page read lists, and the grid operation
const { run, snapshot, digest } = require('./runner.cjs');
async function lab(t, opts) {
  const context = await browser.newContext({ viewport: { width: 1300, height: 900 } }); t.after(() => context.close());
  await context.route('https://hours.example-residency.org/**', route => route.fulfill({ contentType: 'text/html', body: gridPage(opts) }));
  const page = await context.newPage(); await page.goto('https://hours.example-residency.org/DutyHours/Host');
  const base = { connectUrl: 'unused', origin: 'https://hours.example-residency.org', site_domain: 'example-residency.org', url: page.url() };
  const connect = async () => ({ contexts: () => [context], close: async () => { } });
  return { page, base, connect };
}
test('a page read lists the grid as one entry with its hours in words; the 168 cells are not controls, and nothing is cut off', async t => {
  const { page } = await lab(t, { saved: WEEK });
  const s = await snapshot(page);
  assert.equal(s.grids.length, 1);
  const g = s.grids[0];
  assert.deepEqual([g.kind, g.slot_minutes, g.days.length, g.work_types.length, g.saved_hours, g.page_total], ['hours', 60, 7, 12, 40, 40]);
  assert.equal(g.entries[0], 'Mon Oct 5, 7:00 AM to 12:00 PM, Shift (Floors, ICU, Nights), 5.0 h (saved)');
  assert.match(g.note, /web_grid_fill/);
  assert.ok(s.controls.length < 40, 'controls: ' + s.controls.length);
  assert.ok(!s.controls_truncated);
  assert.ok(!s.controls.some(c => /myTimeline/.test(String(c.name || '') + String(c.selector || ''))), 'no cell among the controls');
  for (const label of ['Save', 'Cancel', 'Night Float']) assert.ok(s.controls.some(c => c.label === label), label + ' is still a control');
});
test('the grid operation enters a range and says so in words; the page\'s digest changes with it; a refusal changes nothing', async t => {
  const { page, base, connect } = await lab(t, { monday: [2026, 10, 12] });
  const d0 = digest(await snapshot(page));
  const r = await run({ ...base, operation: 'grid', grid_action: 'fill', date: '2026-10-12', from: '8', to: '11', work_type: 'Clinic' }, () => { }, connect);
  assert.equal(r.ok, true, JSON.stringify(r).slice(0, 400));
  assert.deepEqual(r.result.lines, ['Mon Oct 12, 8:00 AM to 11:00 AM, Clinic (Inpatient/OutPatient, Continuity Clinic), 3.0 h (new)']);
  assert.equal(r.result.grid.new_hours, 3);
  const d1 = digest(await snapshot(page));
  assert.notEqual(d1, d0, 'a final step approved on the old page would be stale');
  const no = await run({ ...base, operation: 'grid', grid_action: 'fill', date: '2026-10-12', from: '9', to: '10', work_type: 'Research' }, () => { }, connect);
  assert.deepEqual([no.ok, no.kind, no.result.reason], [false, 'grid_refused', 'work_type_not_offered']);
  assert.equal(digest(await snapshot(page)), d1);
  const read = await run({ ...base, operation: 'grid' }, () => { }, connect);
  assert.equal(read.result.grids[0].entries.length, 1);
  assert.equal(await page.evaluate(() => window.__saved), undefined);
});

test('the tripwire: a grid that sends each change to its server as it is made is reported, not treated as entered', async t => {
  const context = await browser.newContext({ viewport: { width: 1300, height: 900 } }); t.after(() => context.close());
  const posts = [];
  await context.route('https://hours.example-residency.org/**', route => { if (route.request().method() === 'POST') { posts.push(new URL(route.request().url()).pathname); return route.fulfill({ status: 200, body: 'ok' }); } return route.fulfill({ contentType: 'text/html', body: gridPage({ monday: [2026, 10, 12], savesAsYouGo: true }) }); });
  await context.route('https://stats.example-metrics.com/**', route => route.fulfill({ status: 204, body: '' }));
  const page = await context.newPage(); await page.goto('https://hours.example-residency.org/DutyHours/Host');
  const base = { connectUrl: 'unused', origin: 'https://hours.example-residency.org', site_domain: 'example-residency.org', url: page.url() };
  const connect = async () => ({ contexts: () => [context], close: async () => { } });
  const r = await run({ ...base, operation: 'grid', grid_action: 'fill', date: '2026-10-12', from: '8', to: '10', work_type: 'Clinic' }, () => { }, connect);
  assert.deepEqual([r.ok, r.kind, r.result.reason], [false, 'grid_wrote', 'site_saved_during_entry'], JSON.stringify(r).slice(0, 300));
  assert.deepEqual(r.result.wrote, ['POST /DutyHours/AutoSave']);
  assert.ok(posts.length >= 1);
});
test('a request to another website while hours are entered (statistics) does not trip it', async t => {
  const { page, base, connect } = await lab(t, { monday: [2026, 10, 12] });
  await page.context().route('https://stats.example-metrics.com/**', route => route.fulfill({ status: 204, body: '' }));
  await page.evaluate(() => { document.addEventListener('mousedown', () => { fetch('https://stats.example-metrics.com/collect', { method: 'POST', mode: 'no-cors', body: 'x' }).catch(() => { }); }); });
  const r = await run({ ...base, operation: 'grid', grid_action: 'fill', date: '2026-10-12', from: '8', to: '9', work_type: 'Clinic' }, () => { }, connect);
  assert.equal(r.ok, true, JSON.stringify(r).slice(0, 300));
});
test('after a fill the grid is also sent as data (new_entries), so the server can compare it with the entries the task named', async t => {
  const { base, connect } = await lab(t, { monday: [2026, 10, 12] });
  const r = await run({ ...base, operation: 'grid', grid_action: 'fill', date: '2026-10-13', from: '1 pm', to: '5 pm', work_type: 'Night Float' }, () => { }, connect);
  assert.equal(r.ok, true, JSON.stringify(r).slice(0, 300));
  assert.deepEqual(r.result.grid.new_entries, [{ date: '2026-10-13', from: 780, to: 1020, work_type: 'Night Float' }]);
});
