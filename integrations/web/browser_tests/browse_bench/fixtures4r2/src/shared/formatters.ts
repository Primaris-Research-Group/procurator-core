export function formatUtcDate(atMs: number, clockNowMs?: number): string {
  const raw = Number(atMs) || 0;
  const resolved = raw <= 0 && typeof clockNowMs === 'number' ? clockNowMs + raw : raw;
  const d = new Date(resolved);
  return d.toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  });
}

export function formatDollars(amount: number, decimals = 2): string {
  const num = Number(amount) || 0;
  return (
    '$' +
    num.toLocaleString('en-US', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    })
  );
}

export function formatWholeDollars(amount: number): string {
  return formatDollars(amount, 0);
}

export function reviewStatusLabel(status: string): string {
  if (status === 'pending') return 'Pending moderation';
  if (status === 'published') return 'Published';
  return status;
}

export function starAccessibleName(n: number): string {
  return n === 1 ? '1 star' : `${n} stars`;
}

export function reviewAddErrorMessage(reason?: string): string {
  if (reason === 'stars_needed') return 'Choose a rating.';
  if (reason === 'empty') return 'Fill in the title and the review.';
  return 'Could not submit your review.';
}

export function buildSaveErrorMessage(reason?: string): string {
  if (reason === 'not_offered_here') {
    return 'One or more chosen options are not offered in your region.';
  }
  if (reason === 'zip_needed') {
    return 'Enter a five-digit ZIP code before saving.';
  }
  return 'Could not save this build.';
}

export function sortBuildsNewestFirst<T extends {id: string; at?: number}>(
  builds: readonly T[],
): T[] {
  return builds
    .map((item, idx) => ({item, idx}))
    .sort((a, b) => {
      const atDiff = (Number(b.item.at) || 0) - (Number(a.item.at) || 0);
      if (atDiff !== 0) return atDiff;
      return b.idx - a.idx;
    })
    .map((entry) => entry.item);
}

export function orderedOptionLabels(
  optionIds: readonly string[],
  canonicalOptions: readonly {id: string; label: string}[],
): string[] {
  const selected = new Set(optionIds);
  const inOrder = canonicalOptions
    .filter((opt) => selected.has(opt.id))
    .map((opt) => opt.label);
  return inOrder;
}
