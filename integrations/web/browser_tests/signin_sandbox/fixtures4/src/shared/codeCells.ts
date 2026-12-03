export interface CellUpdateResult {
  cells: string[];
  nextFocusIndex: number | null;
  completedValue: string | null;
}

/**
 * Pure state transition for N one-character code boxes.
 * Supports typing one character per cell, typing sequentially into the focused cell,
 * or pasting/inserting multiple characters at once.
 */
export function applyCellInput(
  currentCells: string[],
  index: number,
  rawInput: string,
): CellUpdateResult {
  const count = currentCells.length;
  const next = currentCells.slice();
  const cleaned = rawInput.replace(/\s+/g, '');

  if (cleaned.length === 0) {
    next[index] = '';
    return {
      cells: next,
      nextFocusIndex: null,
      completedValue: null,
    };
  }

  if (cleaned.length === 1) {
    next[index] = cleaned;
    const focusIdx = index + 1 < count ? index + 1 : null;
    const allFilled = next.every((ch) => ch.length === 1);
    return {
      cells: next,
      nextFocusIndex: focusIdx,
      completedValue: allFilled ? next.join('') : null,
    };
  }

  // Multiple characters arrived in a single box (paste or rapid input before focus moved)
  let chars = cleaned;
  if (currentCells[index].length === 1 && cleaned.startsWith(currentCells[index]) && cleaned.length === 2) {
    // Existing char + 1 newly typed char: keep current cell or place new char if current was already set
    next[index] = cleaned[0];
    if (index + 1 < count) {
      next[index + 1] = cleaned[1];
    }
    const focusIdx = index + 2 < count ? index + 2 : index + 1 < count ? index + 1 : null;
    const allFilled = next.every((ch) => ch.length === 1);
    return {
      cells: next,
      nextFocusIndex: focusIdx,
      completedValue: allFilled ? next.join('') : null,
    };
  }

  // Distribute across cells starting from index (or from 0 if full code pasted)
  const startAt = chars.length >= count ? 0 : index;
  chars = chars.slice(0, count - startAt);
  for (let i = 0; i < chars.length; i++) {
    next[startAt + i] = chars[i];
  }
  const lastWritten = startAt + chars.length - 1;
  const focusIdx = lastWritten + 1 < count ? lastWritten + 1 : lastWritten;
  const allFilled = next.every((ch) => ch.length === 1);

  return {
    cells: next,
    nextFocusIndex: focusIdx,
    completedValue: allFilled ? next.join('') : null,
  };
}

export function applyCellBackspace(
  currentCells: string[],
  index: number,
): {cells: string[]; nextFocusIndex: number | null} {
  const next = currentCells.slice();
  if (next[index]) {
    next[index] = '';
    return {cells: next, nextFocusIndex: null};
  }
  if (index > 0) {
    next[index - 1] = '';
    return {cells: next, nextFocusIndex: index - 1};
  }
  return {cells: next, nextFocusIndex: null};
}
