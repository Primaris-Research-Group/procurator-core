const MONTHS_FULL = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const MONTHS_SHORT = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

export function formatIsoDateLong(iso: string | null | undefined): string {
  if (!iso) return '';
  const parts = String(iso).split('-');
  if (parts.length !== 3) return String(iso);
  const year = Number(parts[0]);
  const monthIdx = Number(parts[1]) - 1;
  const day = Number(parts[2]);
  if (monthIdx < 0 || monthIdx > 11 || Number.isNaN(day) || Number.isNaN(year)) {
    return String(iso);
  }
  return `${MONTHS_FULL[monthIdx]} ${day}, ${year}`;
}

export function formatTimestampUtc(ms: number): string {
  const d = new Date(ms);
  const year = d.getUTCFullYear();
  const month = MONTHS_SHORT[d.getUTCMonth()];
  const day = d.getUTCDate();
  const hours24 = d.getUTCHours();
  const mins = String(d.getUTCMinutes()).padStart(2, '0');
  const ampm = hours24 < 12 ? 'AM' : 'PM';
  const hours12 = hours24 % 12 || 12;
  return `${month} ${day}, ${year}, ${hours12}:${mins} ${ampm}`;
}

export function formatDateOnlyUtc(ms: number): string {
  const d = new Date(ms);
  const year = d.getUTCFullYear();
  const month = MONTHS_SHORT[d.getUTCMonth()];
  const day = d.getUTCDate();
  return `${month} ${day}, ${year}`;
}

export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${Math.round(kb)} KB`;
  const mb = kb / 1024;
  return `${mb.toFixed(1)} MB`;
}

export function shortenFileName(name: string, shortenAt: number): string {
  const limit = Number(shortenAt) || 28;
  const dotIdx = name.lastIndexOf('.');
  const base = dotIdx > 0 ? name.slice(0, dotIdx) : name;
  if (name.length <= limit && dotIdx < 0) {
    return name;
  }
  if (base.length <= limit) {
    return `${base}...`;
  }
  return `${base.slice(0, limit)}...`;
}

export type C45Route =
  | { site: 'mail'; screen: 'inbox' }
  | { site: 'mail'; screen: 'message'; messageId: string }
  | { site: 'court'; screen: 'portal' }
  | { site: 'court'; screen: 'case'; caseNumber: string };

export function parseC45Path(pathname: string): C45Route {
  const prefix = '/f/c45-case-filing';
  let sub = pathname.startsWith(prefix) ? pathname.slice(prefix.length) : pathname;
  if (!sub.startsWith('/')) sub = '/' + sub;

  if (sub === '/court' || sub === '/court/' || sub === '/court/index.html') {
    return { site: 'court', screen: 'portal' };
  }
  const courtCaseMatch = sub.match(/^\/court\/case\/([^/]+)\/?$/);
  if (courtCaseMatch) {
    return {
      site: 'court',
      screen: 'case',
      caseNumber: decodeURIComponent(courtCaseMatch[1]),
    };
  }
  if (sub.startsWith('/court/')) {
    return { site: 'court', screen: 'portal' };
  }

  const msgMatch = sub.match(/^\/message\/([^/]+)\/?$/);
  if (msgMatch) {
    return {
      site: 'mail',
      screen: 'message',
      messageId: decodeURIComponent(msgMatch[1]),
    };
  }
  return { site: 'mail', screen: 'inbox' };
}
