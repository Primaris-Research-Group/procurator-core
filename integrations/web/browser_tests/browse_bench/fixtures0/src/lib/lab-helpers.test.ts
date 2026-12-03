import assert from 'node:assert/strict';
import test from 'node:test';
import {
  computeVirtualSlice,
  daysInMonth,
  firstIncompleteClaimStep,
  firstWeekdayOfMonth,
  formatFileSize,
  formatLocaleShortDate,
  formatMoney,
  parseIsoDateParts,
  scrollTopForActiveRow,
  shiftYearMonth,
  toIsoDate,
} from './lab-helpers';

const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

test('formatMoney formats dollars and cents with thousands separators', () => {
  assert.equal(formatMoney(0), '$0.00');
  assert.equal(formatMoney(3.5), '$3.50');
  assert.equal(formatMoney(1204.5), '$1,204.50');
});

test('formatFileSize formats bytes, KB, and MB cleanly', () => {
  assert.equal(formatFileSize(512), '512 B');
  assert.equal(formatFileSize(2048), '2.0 KB');
  assert.equal(formatFileSize(2 * 1024 * 1024), '2.00 MB');
});

test('formatLocaleShortDate formats YYYY-MM-DD in en-US and en-GB', () => {
  assert.equal(formatLocaleShortDate('2027-04-09', 'en-US'), '04/09/2027');
  assert.equal(formatLocaleShortDate('2027-04-09', 'en-GB'), '09/04/2027');
});

test('calendar month math handles month boundaries and leap years', () => {
  assert.equal(daysInMonth(2027, 2), 28);
  assert.equal(daysInMonth(2028, 2), 29);
  assert.deepEqual(shiftYearMonth(2027, 1, -1), {year: 2026, month: 12});
  assert.deepEqual(shiftYearMonth(2027, 12, 1), {year: 2028, month: 1});
  assert.equal(toIsoDate(2027, 5, 4), '2027-05-04');
  assert.equal(firstWeekdayOfMonth(2027, 3), 1); // March 1, 2027 is Monday
});

test('parseIsoDateParts extracts month name, non-padded day, and year', () => {
  assert.deepEqual(parseIsoDateParts('2027-03-07', MONTHS), {
    year: '2027',
    month: 'March',
    day: '7',
  });
});

test('firstIncompleteClaimStep resolves exact step for draft claims', () => {
  assert.equal(firstIncompleteClaimStep(null, 0), 'start');
  assert.equal(
    firstIncompleteClaimStep({id: 'c1', pet: 'p1', type: 't1'}, 0),
    'condition',
  );
  assert.equal(
    firstIncompleteClaimStep(
      {id: 'c1', pet: 'p1', type: 't1', category: 'cat1', condition: 'cond1'},
      0,
    ),
    'details',
  );
  assert.equal(
    firstIncompleteClaimStep(
      {
        id: 'c1',
        pet: 'p1',
        type: 't1',
        category: 'cat1',
        condition: 'cond1',
        provider: 'Cedar Hollow Veterinary Clinic',
        invoice_number: 'INV-12345',
        invoice_date: '2027-05-12',
        amount: 145.5,
      },
      0,
    ),
    'attach',
  );
  assert.equal(
    firstIncompleteClaimStep(
      {
        id: 'c1',
        pet: 'p1',
        type: 't1',
        category: 'cat1',
        condition: 'cond1',
        provider: 'Cedar Hollow Veterinary Clinic',
        invoice_number: 'INV-12345',
        invoice_date: '2027-05-12',
        amount: 145.5,
      },
      1,
    ),
    'review',
  );
});

test('computeVirtualSlice and scrollTopForActiveRow bound 30-row window over 400 rows', () => {
  const topSlice = computeVirtualSlice(400, 0, 40, 30);
  assert.deepEqual(topSlice, {start: 0, end: 30});

  const midSlice = computeVirtualSlice(400, 2000, 40, 30);
  assert.equal(midSlice.end - midSlice.start, 30);
  assert.ok(midSlice.start <= 50 && midSlice.end >= 62);

  const endSlice = computeVirtualSlice(400, 16000, 40, 30);
  assert.deepEqual(endSlice, {start: 370, end: 400});

  // Active row 12 with 40px row height and 480px viewport (rows 0..11 visible) scrolls down by 40px
  assert.equal(scrollTopForActiveRow(12, 0, 40, 480), 40);
  // Active row 5 when scrolled to 400px scrolls up to 200px
  assert.equal(scrollTopForActiveRow(5, 400, 40, 480), 200);
});
