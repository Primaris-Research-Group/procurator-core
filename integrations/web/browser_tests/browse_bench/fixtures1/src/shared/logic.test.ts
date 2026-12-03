import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildCalendarMonth,
  computeVirtualWindow,
  filterBranches,
  findFrameAtSecond,
  formatDollarsFixed,
  formatDurationMmSs,
  formatFarePrice,
  formatHoursRange,
  formatWeekdayMonthDay,
  isReturnDateDisabled,
  lowestAvailableBaseFare,
  shiftYearMonth,
} from './logic';

test('price formatters format fixed cents and optional cents accurately', () => {
  assert.equal(formatDollarsFixed(24.5), '$24.50');
  assert.equal(formatDollarsFixed(100), '$100.00');
  assert.equal(formatFarePrice(145), '$145');
  assert.equal(formatFarePrice(32.5), '$32.50');
  assert.equal(formatFarePrice(19.08), '$19.08');
});

test('computeVirtualWindow renders around 10 rows and excludes scrolled-away items', () => {
  const top = computeVirtualWindow(60, 0, 576, 72, 1);
  assert.equal(top.startIndex, 0);
  assert.equal(top.endIndex, 9);
  assert.equal(top.topPadding, 0);
  assert.equal(top.bottomPadding, (60 - 9) * 72);

  const mid = computeVirtualWindow(60, 720, 576, 72, 1);
  assert.equal(mid.startIndex, 9);
  assert.equal(mid.endIndex, 19);
  assert.equal(mid.endIndex - mid.startIndex, 10);
  assert.equal(mid.topPadding, 9 * 72);
  assert.equal(mid.bottomPadding, (60 - 19) * 72);
});

test('calendar helpers compute month cells, transitions, and return date constraints', () => {
  const shifted = shiftYearMonth(2027, 1, -1);
  assert.deepEqual(shifted, {year: 2026, month: 12});

  const may2027 = buildCalendarMonth(2027, 5);
  assert.equal(may2027.monthLabel, 'May 2027');
  assert.equal(may2027.days.length, 31);
  assert.equal(may2027.days[0].iso, '2027-05-01');
  assert.equal(may2027.days[30].iso, '2027-05-31');

  assert.equal(isReturnDateDisabled('2027-05-09', '2027-05-10'), true);
  assert.equal(isReturnDateDisabled('2027-05-10', '2027-05-10'), false);
  assert.equal(isReturnDateDisabled('2027-05-12', '2027-05-10'), false);

  assert.equal(
    lowestAvailableBaseFare([
      {base: 120, available: false},
      {base: 158, available: true},
      {base: 210, available: true},
    ]),
    158,
  );
});

test('restaurant and mall date/time and branch filter helpers format and filter properly', () => {
  assert.equal(formatWeekdayMonthDay('2027-05-17'), 'Monday, May 17');
  assert.equal(formatHoursRange('11:30', '22:30'), '11:30 AM to 10:30 PM');
  assert.equal(formatHoursRange(null, null), 'Closed');

  const branches = [
    {name: 'Juniper Table Riverside', area: 'Riverside', address: '12 Mill Lane', accessible: true},
    {name: 'Juniper Table Old Town', area: 'Old Town', address: '44 Canal Street', accessible: false},
  ];
  assert.equal(filterBranches(branches, 'canal', false).length, 1);
  assert.equal(filterBranches(branches, '', true).length, 1);
  assert.equal(filterBranches(branches, 'canal', true).length, 0);
});

test('course timeline frame lookup and duration formatting select exact active frame', () => {
  const frames = [
    {at: 0, kind: 'title', lines: ['Lesson 1', 'Sampling', '2027 edition']},
    {at: 25, kind: 'slide', lines: ['Part 2', 'Key idea', 'Look at the spread']},
    {at: 120, kind: 'example', lines: ['Worked example', 'The mean is', '42.5']},
    {at: 140, kind: 'slide', lines: ['Part 3', 'In practice', 'Check the units']},
  ];
  assert.equal(findFrameAtSecond(frames, 0)?.at, 0);
  assert.equal(findFrameAtSecond(frames, 24)?.at, 0);
  assert.equal(findFrameAtSecond(frames, 25)?.at, 25);
  assert.equal(findFrameAtSecond(frames, 130)?.at, 120);
  assert.equal(findFrameAtSecond(frames, 145)?.at, 140);
  assert.equal(formatDurationMmSs(67), '1:07');
  assert.equal(formatDurationMmSs(780), '13:00');
});
