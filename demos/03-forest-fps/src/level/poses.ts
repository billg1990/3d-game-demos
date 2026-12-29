/**
 * Named camera poses for screenshots and tests. Everything is derived from `LevelData`, so the same
 * names work for the built-in level and for any kit map, and the result is deterministic.
 *
 * The kit's own `views` keep their names. When a view uses one of our standard names (the kit's
 * sample has a top-down view called `overview`), ours is still available as `std_<name>`.
 */
import type { CameraPose, LevelData, Vec3Like } from '../core/contracts';
import { bilinearHeight, closestOnPolyline } from './geometry';
import { clamp } from './noise';

const EYE = 1.7;
const MAX_PITCH = (89 * Math.PI) / 180;

/** A pose at `from` that looks at `to`. */
export function lookAtPose(from: Vec3Like, to: Vec3Like): CameraPose {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const dz = to.z - from.z;
  const flat = Math.hypot(dx, dz);
  return {
    x: from.x,
    y: from.y,
    z: from.z,
    // The camera looks along (-sin yaw, 0, -cos yaw).
    yaw: flat > 1e-6 ? Math.atan2(-dx, -dz) : 0,
    pitch: clamp(Math.atan2(dy, flat), -MAX_PITCH, MAX_PITCH),
  };
}

interface Point {
  x: number;
  z: number;
}

export function getNamedPoses(level: LevelData): Record<string, CameraPose> {
  const field = level.heightfield;
  const waterLevel = level.water?.level ?? -Infinity;
  /** Eye height above whatever carries the player: ground, or the water's surface when wading. */
  const eyeAt = (x: number, z: number, height = EYE): Vec3Like => ({
    x,
    y: Math.max(bilinearHeight(field, x, z), waterLevel - 1) + height,
    z,
  });
  const inPlay = (x: number, z: number): boolean =>
    x > level.bounds.playableMin.x &&
    x < level.bounds.playableMax.x &&
    z > level.bounds.playableMin.z &&
    z < level.bounds.playableMax.z;

  const trunks: Point[] = [];
  const obstacles: Array<Point & { radius: number }> = [];
  const grass: Point[] = [];
  for (const group of level.instances) {
    const model = level.models[group.model];
    if (!model) continue;
    for (let i = 0; i < group.count; i++) {
      const x = group.data[i * 5]!;
      const z = group.data[i * 5 + 2]!;
      const scale = group.data[i * 5 + 4]!;
      if (model.category === 'tree') trunks.push({ x, z });
      if (model.category === 'groundcover') grass.push({ x, z });
      else if (model.category === 'tree') obstacles.push({ x, z, radius: 0.5 });
      else obstacles.push({ x, z, radius: model.category === 'prop' ? 0 : model.bounds.radius * scale });
    }
  }
  const clearance = (x: number, z: number): number => {
    let best = Infinity;
    for (const o of obstacles) best = Math.min(best, Math.hypot(o.x - x, o.z - z) - o.radius);
    return best;
  };

  const spawn = level.spawn;
  // One centimetre off: a ground vertex exactly below a level camera has w = 0, and SwiftShader (the
  // software renderer used for pictures) then draws its triangles in one flat colour.
  const spawnEye = eyeAt(spawn.position.x + 0.01, spawn.position.z + 0.013);
  spawnEye.y = spawn.position.y + EYE;
  const standard: Record<string, CameraPose> = {
    spawn: { ...spawnEye, yaw: spawn.yaw, pitch: 0 },
    overview: {
      x: spawn.position.x,
      y: spawn.position.y + 20,
      z: spawn.position.z,
      yaw: spawn.yaw,
      pitch: (-30 * Math.PI) / 180,
    },
  };

  // 12 m from the first target, on the spawn's side, looking at its middle.
  const target = level.targets[0];
  if (target) {
    const dx = spawn.position.x - target.position.x;
    const dz = spawn.position.z - target.position.z;
    const d = Math.hypot(dx, dz) || 1;
    const eye = eyeAt(target.position.x + (dx / d) * 12, target.position.z + (dz / d) * 12);
    standard.targets = lookAtPose(eye, { ...target.position, y: target.position.y + 1 });
  } else {
    standard.targets = { ...standard.spawn! };
  }

  standard.river = riverPose(level, eyeAt, clearance) ?? { ...standard.spawn! };
  standard.forest = forestPose(level, trunks, eyeAt, clearance, inPlay) ?? { ...standard.spawn! };
  standard.grass_close = grassPose(level, grass, eyeAt, inPlay) ?? { ...standard.spawn! };

  for (const landmark of level.landmarks) {
    // Stand outside the landmark on the spawn's side; when that is the landmark itself (the spawn
    // clearing), stand at its southern rim.
    let dx = spawn.position.x - landmark.position.x;
    let dz = spawn.position.z - landmark.position.z;
    if (Math.hypot(dx, dz) < landmark.radius) {
      dx = 0;
      dz = 1;
    }
    const base = Math.atan2(dx, dz);
    const distance = clamp(landmark.radius * 1.5, 6, 14);
    let best: CameraPose | null = null;
    let bestScore = -Infinity;
    for (let k = -4; k <= 4; k++) {
      const a = base + k * 0.2;
      const x = landmark.position.x + Math.sin(a) * distance;
      const z = landmark.position.z + Math.cos(a) * distance;
      if (!inPlay(x, z)) continue;
      const score = Math.min(clearance(x, z), 3) - Math.abs(k) * 0.3;
      if (score > bestScore) {
        bestScore = score;
        best = lookAtPose(eyeAt(x, z), { ...landmark.position, y: landmark.position.y + 0.6 });
      }
    }
    standard[`landmark_${landmark.name}`] =
      best ?? lookAtPose({ ...landmark.position, y: landmark.position.y + EYE }, landmark.position);
  }

  const poses: Record<string, CameraPose> = {};
  for (const view of level.views) poses[view.name] = lookAtPose(view.position, view.target);
  for (const [name, pose] of Object.entries(standard)) {
    poses[name in poses ? `std_${name}` : name] = pose;
  }
  return poses;
}

/** On the spawn's bank, close to the river point nearest to the spawn, looking downstream. */
function riverPose(
  level: LevelData,
  eyeAt: (x: number, z: number) => Vec3Like,
  clearance: (x: number, z: number) => number,
): CameraPose | null {
  const path = level.water?.riverPath ?? [];
  if (path.length < 2) return null;
  const spawn = level.spawn.position;
  const hit = closestOnPolyline(path, spawn.x, spawn.z);
  let best: CameraPose | null = null;
  let bestScore = -Infinity;
  // Try the neighbouring river points too, and take the bank with the freest view.
  for (let offset = -3; offset <= 3; offset++) {
    const i = hit.segment + offset;
    const a = path[i];
    const b = path[i + 1];
    if (!a || !b) continue;
    const length = Math.hypot(b.x - a.x, b.z - a.z) || 1;
    const along = { x: (b.x - a.x) / length, z: (b.z - a.z) / length };
    const towardSpawn = -along.z * (spawn.x - a.x) + along.x * (spawn.z - a.z) >= 0 ? 1 : -1;
    const side = { x: -along.z * towardSpawn, z: along.x * towardSpawn };
    const x = a.x + side.x * (a.halfWidth + 0.8);
    const z = a.z + side.z * (a.halfWidth + 0.8);
    const eye = eyeAt(x, z);
    const free = Math.min(
      clearance(x, z),
      clearance(x + along.x * 4, z + along.z * 4),
      clearance(x + along.x * 8, z + along.z * 8),
    );
    const score = Math.min(free, 4) - Math.abs(offset) * 0.4;
    if (score > bestScore) {
      bestScore = score;
      // Aim at the middle of the river some metres downstream, a little below the horizon.
      const ahead = path[Math.min(path.length - 1, i + 4)]!;
      best = lookAtPose(eye, { x: ahead.x, y: level.water!.level - 0.2, z: ahead.z });
    }
  }
  return best;
}

/** Eye height in the densest 25 m chunk of trees, looking at as many trees as possible. */
function forestPose(
  level: LevelData,
  trunks: readonly Point[],
  eyeAt: (x: number, z: number) => Vec3Like,
  clearance: (x: number, z: number) => number,
  inPlay: (x: number, z: number) => boolean,
): CameraPose | null {
  if (trunks.length === 0) return null;
  const { size, chunkSize } = level.bounds;
  const counts = new Map<string, { n: number; cx: number; cz: number }>();
  for (const t of trunks) {
    const cx = Math.floor((t.x + size / 2) / chunkSize);
    const cz = Math.floor((t.z + size / 2) / chunkSize);
    // Only chunks that lie completely inside the playable area count.
    const x0 = cx * chunkSize - size / 2;
    const z0 = cz * chunkSize - size / 2;
    if (!inPlay(x0, z0) || !inPlay(x0 + chunkSize, z0 + chunkSize)) continue;
    const key = `${cx},${cz}`;
    const entry = counts.get(key) ?? { n: 0, cx, cz };
    entry.n++;
    counts.set(key, entry);
  }
  let chunk: { n: number; cx: number; cz: number } | null = null;
  for (const entry of counts.values()) if (!chunk || entry.n > chunk.n) chunk = entry;
  if (!chunk) return lookAtPose(eyeAt(trunks[0]!.x + 4, trunks[0]!.z + 4), eyeAt(trunks[0]!.x, trunks[0]!.z));

  // The spot in the chunk with the most room around it, but not in the river.
  let spot: Point | null = null;
  let bestRoom = -Infinity;
  for (let j = 1; j < 10; j++) {
    for (let i = 1; i < 10; i++) {
      const x = (chunk.cx + i / 10) * chunkSize - size / 2;
      const z = (chunk.cz + j / 10) * chunkSize - size / 2;
      if (level.water && eyeAt(x, z).y - EYE < level.water.level) continue;
      const room = Math.min(clearance(x, z), 3);
      if (room > bestRoom) {
        bestRoom = room;
        spot = { x, z };
      }
    }
  }
  if (!spot) return null;
  // Of 24 directions, the one that shows the most trees between 4 and 45 m but none right in front.
  let bestYaw = 0;
  let bestScore = -Infinity;
  for (let k = 0; k < 24; k++) {
    const yaw = (k / 24) * Math.PI * 2;
    const fx = -Math.sin(yaw);
    const fz = -Math.cos(yaw);
    let score = 0;
    for (const t of trunks) {
      const dx = t.x - spot.x;
      const dz = t.z - spot.z;
      const d = Math.hypot(dx, dz);
      const cos = (dx * fx + dz * fz) / (d || 1);
      if (cos < 0.8 || d > 45) continue;
      score += d < 4 ? -6 : 1;
    }
    if (score > bestScore) {
      bestScore = score;
      bestYaw = yaw;
    }
  }
  return { ...eyeAt(spot.x, spot.z), yaw: bestYaw, pitch: 0.03 };
}

/** 0.6 m above the ground where the grass is thickest, looking horizontally along it. */
function grassPose(
  level: LevelData,
  grass: readonly Point[],
  eyeAt: (x: number, z: number, height?: number) => Vec3Like,
  inPlay: (x: number, z: number) => boolean,
): CameraPose | null {
  if (grass.length === 0) return null;
  const cell = 4;
  const counts = new Map<string, { n: number; x: number; z: number }>();
  for (const g of grass) {
    const i = Math.floor(g.x / cell);
    const j = Math.floor(g.z / cell);
    const key = `${i},${j}`;
    const entry = counts.get(key) ?? { n: 0, x: (i + 0.5) * cell, z: (j + 0.5) * cell };
    entry.n++;
    counts.set(key, entry);
  }
  const at = (x: number, z: number) => counts.get(`${Math.floor(x / cell)},${Math.floor(z / cell)}`)?.n ?? 0;
  let best: CameraPose | null = null;
  let bestScore = -Infinity;
  for (const entry of counts.values()) {
    if (!inPlay(entry.x, entry.z)) continue;
    // Prefer level ground, so the view is along the grass and not into a slope.
    for (let k = 0; k < 8; k++) {
      const yaw = (k / 8) * Math.PI * 2;
      const fx = -Math.sin(yaw);
      const fz = -Math.cos(yaw);
      let score = entry.n;
      const y0 = eyeAt(entry.x, entry.z, 0).y;
      for (const d of [4, 8, 12]) {
        score += at(entry.x + fx * d, entry.z + fz * d);
        const rise = eyeAt(entry.x + fx * d, entry.z + fz * d, 0).y - y0;
        score -= Math.abs(rise) * 12;
      }
      if (score > bestScore) {
        bestScore = score;
        best = { ...eyeAt(entry.x, entry.z, 0.6), yaw, pitch: 0 };
      }
    }
  }
  return best;
}
