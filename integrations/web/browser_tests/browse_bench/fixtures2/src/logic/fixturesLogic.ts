export const BATCH_2_FIXTURES = [
  'c44-office-forms',
  'c12-transit',
  'c13-workspace',
  'c14-orgs',
  'c15-checkout',
  'c52-frames',
] as const;

export type Batch2FixtureId = (typeof BATCH_2_FIXTURES)[number];

export function formatMoney(amount: number): string {
  return '$' + Number(amount).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

// ---- c44-office-forms helpers ----
export function c44RefusalMessage(reason?: string): string {
  switch (reason) {
    case 'city_mismatch':
      return 'The city does not match the postcode.';
    case 'bad_phone':
      return 'Enter the phone number as 000-000-0000.';
    case 'unknown_postcode':
      return 'We do not know this postcode.';
    case 'empty':
      return 'Fill in every box.';
    default:
      return 'Fill in every box.';
  }
}

export function isSectionAutosave(autosaveParam: unknown, sectionKey: string): boolean {
  return Array.isArray(autosaveParam) && autosaveParam.includes(sectionKey);
}

// ---- c12-transit helpers ----
export interface DepartureRow {
  id: string;
  time: string;
  to: string;
  via: string;
  platform: number;
  fare: number;
  seats: number;
  chunk: number;
}

export function visibleSortedDepartures(departures: readonly DepartureRow[], maxChunk: number): DepartureRow[] {
  return departures
    .filter((d) => d.chunk <= maxChunk)
    .slice()
    .sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
}

export function computeHoldTotal(fare: number, seats: number): number {
  return Math.round(fare * seats * 100) / 100;
}

export function c12RefusalMessage(reason?: string): string {
  if (reason === 'sold_out') return 'That departure is sold out.';
  return 'Choose 1 to 4 seats.';
}

// ---- c13-workspace helpers ----
export type C13Route =
  | { screen: 'home' }
  | { screen: 'board'; workspaceId: string };

export function parseC13Route(pathname: string): C13Route {
  const match = pathname.match(/\/f\/c13-workspace\/board\/([^/?#]+)/);
  if (match && match[1]) {
    return { screen: 'board', workspaceId: decodeURIComponent(match[1]) };
  }
  return { screen: 'home' };
}

export function formatDoneSummary(tasks: ReadonlyArray<{ done: boolean }>): string {
  const doneCount = tasks.filter((t) => t.done).length;
  return `${doneCount} of ${tasks.length} done`;
}

// ---- c14-orgs helpers ----
export type C14Route =
  | { screen: 'chooser' }
  | { screen: 'news' }
  | { screen: 'console'; orgId: string };

export function parseC14Route(pathname: string): C14Route {
  const consoleMatch = pathname.match(/\/f\/c14-orgs\/console\/([^/?#]+)/);
  if (consoleMatch && consoleMatch[1]) {
    return { screen: 'console', orgId: decodeURIComponent(consoleMatch[1]) };
  }
  if (/\/f\/c14-orgs\/news\/?$/.test(pathname)) {
    return { screen: 'news' };
  }
  return { screen: 'chooser' };
}

export function formatRoleLabel(role: string): string {
  return role === 'editor' ? 'Editor' : 'Viewer';
}

export function c14RefusalMessage(reason: string | undefined, attemptedName: string): string {
  if (reason === 'already_member') {
    return `${attemptedName.trim()} is already a member.`;
  }
  if (reason === 'role_needed') {
    return 'Choose a role.';
  }
  return 'Enter a name.';
}

// ---- c15-checkout helpers ----
export type C15View = 'shop' | 'address' | 'payment';

export function parseC15View(pathname: string): C15View {
  if (/\/f\/c15-checkout\/address\/?$/.test(pathname)) return 'address';
  if (/\/f\/c15-checkout\/payment\/?$/.test(pathname)) return 'payment';
  return 'shop';
}

export function c15RefusalMessage(reason?: string): string {
  if (reason === 'address_needed') return 'Choose a delivery address.';
  return 'Complete the payment details.';
}

// ---- c52-frames helpers ----
export type C52View =
  | { kind: 'desk' }
  | { kind: 'customer' }
  | { kind: 'kb' }
  | { kind: 'article'; articleId: string };

export function parseC52View(pathname: string): C52View {
  const artMatch = pathname.match(/\/f\/c52-frames\/article\/([^/?#]+)/);
  if (artMatch && artMatch[1]) {
    return { kind: 'article', articleId: decodeURIComponent(artMatch[1]) };
  }
  if (/\/f\/c52-frames\/customer\/?$/.test(pathname)) return { kind: 'customer' };
  if (/\/f\/c52-frames\/kb\/?$/.test(pathname)) return { kind: 'kb' };
  return { kind: 'desk' };
}
