export function formatDollarsFixed(amount: number): string {
  return '$' + Number(amount).toFixed(2);
}

export function formatFarePrice(amount: number): string {
  const n = Number(amount);
  const rounded = Math.round(n * 100);
  if (rounded % 100 === 0) {
    return '$' + String(Math.round(n));
  }
  return '$' + (rounded / 100).toFixed(2);
}

export interface VirtualWindow {
  startIndex: number;
  endIndex: number;
  topPadding: number;
  bottomPadding: number;
}

export function computeVirtualWindow(
  totalCount: number,
  scrollTop: number,
  viewportHeight: number,
  rowHeight: number,
  overscan = 1,
): VirtualWindow {
  if (totalCount <= 0) {
    return {startIndex: 0, endIndex: 0, topPadding: 0, bottomPadding: 0};
  }
  const safeScroll = Math.max(0, scrollTop);
  const firstVisible = Math.floor(safeScroll / rowHeight);
  const visibleCount = Math.ceil(viewportHeight / rowHeight);
  const startIndex = Math.max(0, firstVisible - overscan);
  const endIndex = Math.min(totalCount, firstVisible + visibleCount + overscan);
  const topPadding = startIndex * rowHeight;
  const bottomPadding = Math.max(0, (totalCount - endIndex) * rowHeight);
  return {startIndex, endIndex, topPadding, bottomPadding};
}

export interface CalendarCell {
  iso: string;
  day: number;
}

export function shiftYearMonth(
  year: number,
  month: number,
  delta: number,
): {year: number; month: number} {
  const total = year * 12 + (month - 1) + delta;
  const nextYear = Math.floor(total / 12);
  const nextMonth = ((total % 12) + 12) % 12 + 1;
  return {year: nextYear, month: nextMonth};
}

export function buildCalendarMonth(
  year: number,
  month: number,
): {leadingBlanks: number; days: CalendarCell[]; monthLabel: string} {
  const firstDate = new Date(Date.UTC(year, month - 1, 1));
  const leadingBlanks = firstDate.getUTCDay();
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const monthNames = [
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
  const pad = (v: number) => (v < 10 ? '0' + v : String(v));
  const days: CalendarCell[] = [];
  for (let d = 1; d <= daysInMonth; d++) {
    days.push({
      iso: `${year}-${pad(month)}-${pad(d)}`,
      day: d,
    });
  }
  return {
    leadingBlanks,
    days,
    monthLabel: `${monthNames[month - 1]} ${year}`,
  };
}

export function isReturnDateDisabled(
  candidateIso: string,
  departIso: string | null,
): boolean {
  if (!departIso) return false;
  return candidateIso < departIso;
}

export function lowestAvailableBaseFare(
  fares: ReadonlyArray<{base: number; available: boolean}>,
): number | null {
  let lowest: number | null = null;
  for (const f of fares) {
    if (f.available && (lowest === null || f.base < lowest)) {
      lowest = f.base;
    }
  }
  return lowest;
}

export function formatWeekdayMonthDay(isoDate: string): string {
  const d = new Date(isoDate + 'T00:00:00Z');
  return d.toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    timeZone: 'UTC',
  });
}

export function formatShortDay(isoDate: string): string {
  const d = new Date(isoDate + 'T00:00:00Z');
  return d.toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  });
}

export function formatTime12h(hhmm: string): string {
  const parts = hhmm.split(':');
  const h = Number(parts[0]);
  const m = parts[1] || '00';
  const period = h < 12 ? 'AM' : 'PM';
  const h12 = h % 12 || 12;
  return `${h12}:${m} ${period}`;
}

export function formatHoursRange(open: string | null, close: string | null): string {
  if (!open || !close) return 'Closed';
  return `${formatTime12h(open)} to ${formatTime12h(close)}`;
}

export function filterBranches<
  T extends {name: string; area: string; address: string; accessible: boolean},
>(branches: ReadonlyArray<T>, query: string, stepFreeOnly: boolean): T[] {
  const q = query.trim().toLowerCase();
  return branches.filter((b) => {
    if (stepFreeOnly && !b.accessible) return false;
    if (!q) return true;
    const hay = `${b.name} ${b.area} ${b.address}`.toLowerCase();
    return hay.includes(q);
  });
}

export interface TimelineFrame {
  at: number;
  kind: string;
  lines: ReadonlyArray<string>;
}

export function findFrameAtSecond(
  frames: ReadonlyArray<TimelineFrame>,
  second: number,
): TimelineFrame | null {
  if (!frames.length) return null;
  let chosen = frames[0];
  for (const frame of frames) {
    if (frame.at <= second) {
      chosen = frame;
    } else {
      break;
    }
  }
  return chosen;
}

export function formatDurationMmSs(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${secs < 10 ? '0' + secs : String(secs)}`;
}
