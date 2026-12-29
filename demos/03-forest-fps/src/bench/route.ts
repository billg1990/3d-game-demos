/**
 * Where the benchmark walks. Built from the level at run time, never from fixed coordinates, so it works
 * on every map, the built-in one included. Pure and deterministic.
 *
 * The tour has up to three legs, each a stretch of one of the map's trails:
 *   clearing   from the spawn point, the view a player sees first, targets included
 *   forest     the stretch with the most trees around it
 *   river      over the bridge, or through the ford when there is no bridge
 */
import type { CollisionWorld, Landmark, LevelData } from '../core/contracts';

export interface Point {
  readonly x: number;
  readonly z: number;
}

export type LegName = 'clearing' | 'forest' | 'river';

export interface Leg {
  readonly name: LegName;
  /** The way to walk, with a point every `SPACING` metres. */
  readonly points: readonly Point[];
}

/** Metres between two points of a leg. */
export const SPACING = 1;
/** Trees up to this far from the trail count for "dense forest". */
const TREE_RADIUS = 18;
/** Metres kept to the edge of the playable area. */
const EDGE = 1;
/** The way to the crossing takes this share of the river leg, so that the river is seen coming. */
const BEFORE_CROSSING = 0.6;
/** Metres from the spawn point to a trail that still counts as "at the spawn point". */
const NEAR = 6;

const distance = (a: Point, b: Point): number => Math.hypot(a.x - b.x, a.z - b.z);

/** The same line with a point every `SPACING` metres; the last point stays. */
export function resample(points: readonly Point[]): Point[] {
  const first = points[0];
  if (!first) return [];
  const result: Point[] = [{ x: first.x, z: first.z }];
  let missing = SPACING;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1]!;
    const b = points[i]!;
    const length = distance(a, b);
    let at = missing;
    for (; at <= length; at += SPACING) {
      const t = at / length;
      result.push({ x: a.x + (b.x - a.x) * t, z: a.z + (b.z - a.z) * t });
    }
    missing = at - length;
  }
  return result;
}

function nearestIndex(line: readonly Point[], to: Point): number {
  let best = 0;
  for (let i = 1; i < line.length; i++) if (distance(line[i]!, to) < distance(line[best]!, to)) best = i;
  return best;
}

/** `count` points of the line from index `start` on; at an end the walk turns round. */
export function stretch(line: readonly Point[], start: number, count: number): Point[] {
  const last = line.length - 1;
  if (last <= 0) return line.slice(0, 1);
  return Array.from({ length: count }, (_, i) => {
    const at = (((start + i) % (2 * last)) + 2 * last) % (2 * last);
    return line[at <= last ? at : 2 * last - at]!;
  });
}

function clampToLevel(level: LevelData, { x, z }: Point): Point {
  const { playableMin, playableMax } = level.bounds;
  return {
    x: Math.min(Math.max(x, playableMin.x + EDGE), playableMax.x - EDGE),
    z: Math.min(Math.max(z, playableMin.z + EDGE), playableMax.z - EDGE),
  };
}

/** The trails of the map in both directions, or straight lines when it has none. */
function trails(level: LevelData): Point[][] {
  const spawn = level.spawn.position;
  let lines = level.paths.map(({ points }) => resample(points.map((p) => clampToLevel(level, p))));
  lines = lines.filter((line) => line.length >= 2);
  if (lines.length === 0) {
    const goals = level.landmarks.map(({ position }) => position).filter((p) => distance(p, spawn) > NEAR);
    // 30 m in the direction the player looks at first.
    const { yaw } = level.spawn;
    if (goals.length === 0) {
      goals.push({ x: spawn.x - Math.sin(yaw) * 30, y: 0, z: spawn.z - Math.cos(yaw) * 30 });
    }
    lines = goals.map((goal) => resample([clampToLevel(level, spawn), clampToLevel(level, goal)]));
  }
  return lines.flatMap((line) => [line, [...line].reverse()]);
}

function treePositions(level: LevelData): Point[] {
  const trees: Point[] = [];
  for (const { model, count, data } of level.instances) {
    if (level.models[model]?.category !== 'tree') continue;
    for (let i = 0; i < count; i++) trees.push({ x: data[i * 5]!, z: data[i * 5 + 2]! });
  }
  return trees;
}

/** From the spawn point along the trail that starts there, forwards rather than backwards. */
function clearingLeg(level: LevelData, lines: readonly Point[][], count: number): Point[] {
  const spawn = level.spawn.position;
  const ahead = { x: -Math.sin(level.spawn.yaw), z: -Math.cos(level.spawn.yaw) };
  let best: Point[] | null = null;
  let bestScore = -Infinity;
  for (const line of lines) {
    const start = nearestIndex(line, spawn);
    const points = [...resample([spawn, line[start]!]), ...line.slice(start + 1)];
    if (points.length < 2) continue;
    const goal = points[Math.min(points.length - 1, 10)]!;
    const reach = distance(goal, spawn) || 1;
    const forwards = ((goal.x - spawn.x) * ahead.x + (goal.z - spawn.z) * ahead.z) / reach;
    const away = Math.max(0, distance(line[start]!, spawn) - NEAR);
    const score = forwards - away * 0.1 + Math.min(points.length / count, 1);
    if (score > bestScore) {
      bestScore = score;
      best = points;
    }
  }
  return best ? stretch(best, 0, count) : [];
}

/** The stretch of any trail with the most trees around it; wading does not count as a forest walk. */
function forestLeg(
  level: LevelData,
  world: Pick<CollisionWorld, 'waterDepthAt'>,
  lines: readonly Point[][],
  count: number,
): Point[] {
  const trees = treePositions(level);
  if (trees.length === 0) return [];
  let best: Point[] = [];
  let bestScore = -Infinity;
  for (const line of lines) {
    const around = line.map((point) => {
      if (world.waterDepthAt(point.x, point.z) > 0.3) return -20;
      return trees.reduce((n, tree) => n + (distance(tree, point) < TREE_RADIUS ? 1 : 0), 0);
    });
    for (let start = 0; start < line.length; start += 2) {
      // Rather a whole stretch of trail than one walked up and down.
      const used = around.slice(start, start + count);
      const score = used.reduce((a, b) => a + b, 0) / Math.max(used.length, Math.min(count, line.length));
      if (score > bestScore) {
        bestScore = score;
        best = stretch(line, start, count);
      }
    }
  }
  return best;
}

/** Where a trail crosses the river: the bridge, else the ford, else the river point next to a trail. */
function crossing(level: LevelData, lines: readonly Point[][]): Point | null {
  const landmark = (type: string): Landmark | undefined => level.landmarks.find((l) => l.type === type);
  const known = landmark('bridge') ?? landmark('ford');
  if (known) return known.position;
  const river = level.water?.riverPath ?? [];
  let best: Point | null = null;
  let bestGap = Infinity;
  for (const point of river) {
    for (const line of lines) {
      const gap = distance(point, line[nearestIndex(line, point)]!);
      if (gap < bestGap) {
        bestGap = gap;
        best = point;
      }
    }
  }
  return best;
}

function riverLeg(level: LevelData, lines: readonly Point[][], count: number): Point[] {
  const goal = crossing(level, lines);
  if (!goal) return [];
  const before = Math.round(count * BEFORE_CROSSING);
  let best: Point[] = [];
  let bestScore = -Infinity;
  for (const line of lines) {
    const at = nearestIndex(line, goal);
    // Close to the crossing, with enough trail on both sides.
    const room = Math.min(at, before) + Math.min(line.length - 1 - at, count - before);
    const score = room / count - distance(line[at]!, goal) * 0.5;
    if (score > bestScore) {
      bestScore = score;
      best = stretch(line, Math.max(0, at - before), count);
    }
  }
  return best;
}

/** `legMetres`: how far the walk gets on each leg. */
export function buildTour(
  level: LevelData,
  world: Pick<CollisionWorld, 'waterDepthAt'>,
  legMetres: number,
): Leg[] {
  const lines = trails(level);
  // A few metres more than will be walked: the camera looks ahead along the leg.
  const count = Math.max(8, Math.ceil(legMetres / SPACING) + 12);
  const legs: Leg[] = [
    { name: 'clearing', points: clearingLeg(level, lines, count) },
    { name: 'forest', points: forestLeg(level, world, lines, count) },
    { name: 'river', points: riverLeg(level, lines, count) },
  ];
  return legs.filter(({ points }) => points.length >= 2);
}
