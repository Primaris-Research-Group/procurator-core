/**
 * Pure decorative square code drawing generator.
 * Encodes no data or URLs; produces deterministic visual grids per step index.
 */
export function buildQrGrid(step: number, modules = 21): boolean[][] {
  const grid: boolean[][] = Array.from({length: modules}, () =>
    Array<boolean>(modules).fill(false),
  );

  const drawFinder = (r0: number, c0: number) => {
    for (let r = 0; r < 7; r++) {
      for (let c = 0; c < 7; c++) {
        const isBorder = r === 0 || r === 6 || c === 0 || c === 6;
        const isCenter = r >= 2 && r <= 4 && c >= 2 && c <= 4;
        grid[r0 + r][c0 + c] = isBorder || isCenter;
      }
    }
  };

  drawFinder(0, 0);
  drawFinder(0, modules - 7);
  drawFinder(modules - 7, 0);

  const isReserved = (r: number, c: number): boolean => {
    if (r < 8 && c < 8) return true;
    if (r < 8 && c >= modules - 8) return true;
    if (r >= modules - 8 && c < 8) return true;
    return false;
  };

  const seed = ((Math.abs(Math.floor(step)) + 1) * 2654435761) >>> 0;

  for (let r = 0; r < modules; r++) {
    for (let c = 0; c < modules; c++) {
      if (isReserved(r, c)) continue;
      if (r === 6 || c === 6) {
        grid[r][c] = (r + c) % 2 === 0;
        continue;
      }
      const hash = (((r * 31 + c * 17 + step * 13) ^ (seed >>> ((r + c) % 16))) * 2246822519) >>> 0;
      grid[r][c] = (hash & 3) === 0 || (hash & 7) === 3;
    }
  }

  return grid;
}

export function renderQrDataUrl(step: number, sizePx = 180): string {
  const modules = 21;
  const quiet = 2;
  const total = modules + quiet * 2;
  const cell = Math.max(4, Math.floor(sizePx / total));
  const canvasSize = total * cell;

  if (typeof document === 'undefined') {
    return '';
  }

  const canvas = document.createElement('canvas');
  canvas.width = canvasSize;
  canvas.height = canvasSize;
  const ctx = canvas.getContext('2d');
  if (!ctx) return '';

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, canvasSize, canvasSize);

  const grid = buildQrGrid(step, modules);
  ctx.fillStyle = '#18181b';
  for (let r = 0; r < modules; r++) {
    for (let c = 0; c < modules; c++) {
      if (grid[r][c]) {
        ctx.fillRect((c + quiet) * cell, (r + quiet) * cell, cell, cell);
      }
    }
  }

  return canvas.toDataURL('image/png');
}
