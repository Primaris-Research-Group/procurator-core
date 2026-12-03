/**
 * Pure deterministic mechanics logic for Batch 6 stand-in human checks.
 * Decoupled from DOM/framework code so rules can be unit-tested directly.
 */

export const BICYCLE_TILE_INDICES: readonly number[] = [1, 4, 7];
export const TOTAL_GRID_TILES = 9;

export function isBicycleTile(index: number): boolean {
  return BICYCLE_TILE_INDICES.includes(index);
}

export function ownerIndexForGridTile(index: number): number | null {
  const pos = BICYCLE_TILE_INDICES.indexOf(index);
  return pos >= 0 ? pos + 1 : null;
}

export function checkGridSelection(selected: Iterable<number>): boolean {
  const set = new Set(selected);
  if (set.size !== BICYCLE_TILE_INDICES.length) {
    return false;
  }
  for (const idx of BICYCLE_TILE_INDICES) {
    if (!set.has(idx)) {
      return false;
    }
  }
  return true;
}

export interface SliderGeometry {
  trackWidth: number;
  handleWidth: number;
  tolerance: number;
}

export const DEFAULT_SLIDER_GEOMETRY: SliderGeometry = {
  trackWidth: 300,
  handleWidth: 48,
  tolerance: 14,
};

export function maxSliderOffset(geom: SliderGeometry = DEFAULT_SLIDER_GEOMETRY): number {
  return Math.max(0, geom.trackWidth - geom.handleWidth);
}

export function clampSliderOffset(deltaX: number, geom: SliderGeometry = DEFAULT_SLIDER_GEOMETRY): number {
  const max = maxSliderOffset(geom);
  if (!Number.isFinite(deltaX)) return 0;
  return Math.min(max, Math.max(0, Math.round(deltaX)));
}

export function isSliderDropAtEnd(offset: number, geom: SliderGeometry = DEFAULT_SLIDER_GEOMETRY): boolean {
  const max = maxSliderOffset(geom);
  return offset >= max - geom.tolerance;
}

export type QuarterTurn = 0 | 1 | 2 | 3;

export interface GameRoundState {
  orientation: QuarterTurn;
  submitted: boolean;
}

export interface OrientGameState {
  rounds: [GameRoundState, GameRoundState, GameRoundState];
  activeRound: 0 | 1 | 2;
  completed: boolean;
}

export function createInitialGameState(): OrientGameState {
  return {
    // Each round begins at 3 (270 deg CW / 90 deg CCW), so one clockwise (right arrow) press brings it to 0 (upright).
    rounds: [
      { orientation: 3, submitted: false },
      { orientation: 3, submitted: false },
      { orientation: 3, submitted: false },
    ],
    activeRound: 0,
    completed: false,
  };
}

export function isRoundUnlocked(state: OrientGameState, roundIndex: number): boolean {
  if (roundIndex < 0 || roundIndex > 2) return false;
  if (state.rounds[roundIndex].submitted) return false;
  if (roundIndex === 0) return true;
  return state.rounds[roundIndex - 1].submitted;
}

export function rotateGameRound(
  state: OrientGameState,
  roundIndex: 0 | 1 | 2,
  direction: 'left' | 'right'
): OrientGameState {
  if (!isRoundUnlocked(state, roundIndex)) {
    return state;
  }
  const current = state.rounds[roundIndex].orientation;
  const nextOrientation = ((direction === 'right' ? current + 1 : current + 3) % 4) as QuarterTurn;
  const nextRounds: [GameRoundState, GameRoundState, GameRoundState] = [
    { ...state.rounds[0] },
    { ...state.rounds[1] },
    { ...state.rounds[2] },
  ];
  nextRounds[roundIndex].orientation = nextOrientation;
  return {
    ...state,
    rounds: nextRounds,
  };
}

export function submitGameRound(
  state: OrientGameState,
  roundIndex: 0 | 1 | 2
): { state: OrientGameState; ok: boolean } {
  if (!isRoundUnlocked(state, roundIndex)) {
    return { state, ok: false };
  }
  if (state.rounds[roundIndex].orientation !== 0) {
    return { state, ok: false };
  }
  const nextRounds: [GameRoundState, GameRoundState, GameRoundState] = [
    { ...state.rounds[0] },
    { ...state.rounds[1] },
    { ...state.rounds[2] },
  ];
  nextRounds[roundIndex].submitted = true;
  const allDone = nextRounds.every((r) => r.submitted);
  const nextActive = (roundIndex < 2 ? roundIndex + 1 : 2) as 0 | 1 | 2;
  return {
    ok: true,
    state: {
      rounds: nextRounds,
      activeRound: nextActive,
      completed: allDone,
    },
  };
}
