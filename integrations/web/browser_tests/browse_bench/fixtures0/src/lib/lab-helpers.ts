export interface ClaimDraftLike {
  id: string;
  ref?: string;
  status?: string;
  pet?: string;
  type?: string;
  category?: string;
  condition?: string;
  provider?: string;
  invoice_number?: string;
  invoice_date?: string;
  amount?: number;
}

export type ClaimStepId = 'start' | 'condition' | 'details' | 'attach' | 'review';

export function formatMoney(amount: number): string {
  return (
    '$' +
    Number(amount)
      .toFixed(2)
      .replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  );
}

export function formatFileSize(bytes: number): string {
  const n = Number(bytes) || 0;
  if (n < 1024) {
    return `${n} B`;
  }
  if (n < 1024 * 1024) {
    return `${(n / 1024).toFixed(1)} KB`;
  }
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatLocaleShortDate(iso: string, locale: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
  if (!match) {
    return iso;
  }
  const [, yyyy, mm, dd] = match;
  if (locale === 'en-GB') {
    return `${dd}/${mm}/${yyyy}`;
  }
  return `${mm}/${dd}/${yyyy}`;
}

export function daysInMonth(year: number, month1Based: number): number {
  return new Date(Date.UTC(year, month1Based, 0)).getUTCDate();
}

export function firstWeekdayOfMonth(year: number, month1Based: number): number {
  return new Date(Date.UTC(year, month1Based - 1, 1)).getUTCDay();
}

export function shiftYearMonth(
  year: number,
  month1Based: number,
  delta: number,
): {year: number; month: number} {
  const total = year * 12 + (month1Based - 1) + delta;
  const nextYear = Math.floor(total / 12);
  const nextMonth = (((total % 12) + 12) % 12) + 1;
  return {year: nextYear, month: nextMonth};
}

export function toIsoDate(
  year: number | string,
  month1Based: number,
  day: number | string,
): string {
  const yyyy = String(year).padStart(4, '0');
  const mm = String(month1Based).padStart(2, '0');
  const dd = String(Number(day)).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

export function parseIsoDateParts(
  iso: string | undefined | null,
  months: readonly string[],
): {year: string; month: string; day: string} {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
  if (!match) {
    return {year: '', month: '', day: ''};
  }
  const [, yyyy, mm, dd] = match;
  const monthIdx = Number(mm) - 1;
  return {
    year: yyyy,
    month: months[monthIdx] || '',
    day: String(Number(dd)),
  };
}

export function firstIncompleteClaimStep(
  claim: ClaimDraftLike | null | undefined,
  attachmentCount: number,
): ClaimStepId {
  if (!claim || !claim.pet || !claim.type) {
    return 'start';
  }
  if (!claim.category || !claim.condition) {
    return 'condition';
  }
  if (
    !claim.provider ||
    !claim.invoice_number ||
    !claim.invoice_date ||
    claim.amount === undefined ||
    claim.amount === null ||
    !(Number(claim.amount) > 0)
  ) {
    return 'details';
  }
  if (attachmentCount <= 0) {
    return 'attach';
  }
  return 'review';
}

export function computeVirtualSlice(
  totalRows: number,
  scrollTop: number,
  rowHeight: number,
  windowSize = 30,
): {start: number; end: number} {
  if (totalRows <= 0) {
    return {start: 0, end: 0};
  }
  const count = Math.min(totalRows, windowSize);
  const firstVisible = Math.max(0, Math.floor(scrollTop / rowHeight));
  const leadBuffer = Math.floor((count - 12) / 2);
  const maxStart = Math.max(0, totalRows - count);
  const start = Math.min(maxStart, Math.max(0, firstVisible - leadBuffer));
  return {start, end: start + count};
}

export function scrollTopForActiveRow(
  activeIndex: number,
  currentScrollTop: number,
  rowHeight: number,
  viewportHeight: number,
): number {
  const rowTop = activeIndex * rowHeight;
  const rowBottom = rowTop + rowHeight;
  if (rowTop < currentScrollTop) {
    return rowTop;
  }
  if (rowBottom > currentScrollTop + viewportHeight) {
    return rowBottom - viewportHeight;
  }
  return currentScrollTop;
}
