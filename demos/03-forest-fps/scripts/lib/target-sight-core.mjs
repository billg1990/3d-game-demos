/**
 * The arithmetic of `scripts/target-sight.mjs`: where to stand, how a target is turned, how big it can
 * be on screen, and what to call the result. No browser and no files, so it is unit-tested
 * (src/world/targetSight.test.ts).
 */

export const THRESHOLDS = {
  /** Share of the plate that must be uncovered for "clear". */
  clearShare: 0.6,
  /** Pixels of the plate that must be visible for "clear", at 1280x720. */
  clearPixels: 60,
  /** Below this share the player cannot tell that there is a target. */
  hiddenShare: 0.15,
  /** From this angle between plate face and line of sight on, only the rim shows. */
  edgeOnDeg: 70,
};

const DEG = 180 / Math.PI;

/**
 * Angle between the painted face of a target and the direction to the eye, in degrees: 0 = facing the
 * viewer, 90 = edge on, 180 = seen from behind. `yaw` is the map's facing yaw.
 */
export function faceAngleDeg(target, yaw, eye) {
  const dx = eye.x - target.x;
  const dy = eye.y - target.y;
  const dz = eye.z - target.z;
  const length = Math.hypot(dx, dy, dz) || 1;
  const cos = (dx * Math.sin(yaw) + dz * Math.cos(yaw)) / length;
  return Math.acos(Math.min(1, Math.max(-1, cos))) * DEG;
}

/** Direction to `to` relative to a camera yaw, in degrees: negative = left, positive = right. */
export function bearingDeg(from, cameraYaw, to) {
  const yaw = Math.atan2(-(to.x - from.x), -(to.z - from.z));
  const turn = cameraYaw - yaw;
  return Math.atan2(Math.sin(turn), Math.cos(turn)) * DEG;
}

/** Points at equal distances along a trail, both ends included. Points closer than half a step to one in
 *  `taken` are left out (trails share their junctions); the accepted ones are added to it. */
export function samplePath(points, step, taken = []) {
  const out = [];
  const add = (x, z, at) => {
    if (taken.some((p) => Math.hypot(p.x - x, p.z - z) < step / 2)) return;
    const point = { x, z, at };
    taken.push(point);
    out.push(point);
  };
  let walked = 0;
  let next = 0;
  for (let i = 0; i + 1 < points.length; i++) {
    const a = points[i];
    const b = points[i + 1];
    const length = Math.hypot(b.x - a.x, b.z - a.z);
    while (next <= walked + length && length > 0) {
      const t = (next - walked) / length;
      add(a.x + (b.x - a.x) * t, a.z + (b.z - a.z) * t, next);
      next += step;
    }
    walked += length;
  }
  const end = points.at(-1);
  if (end) add(end.x, end.z, walked);
  return out;
}

export function ringPoints(centre, radius, count) {
  return Array.from({ length: count }, (_, k) => {
    const a = (k / count) * Math.PI * 2;
    return { x: centre.x + Math.sin(a) * radius, z: centre.z - Math.cos(a) * radius, at: a * DEG };
  });
}

/**
 * @param {{ share: number, fullPixels: number, angleDeg: number }} sight `fullPixels` = what the plate
 *   would cover with nothing in front of it
 */
export function verdict({ share, fullPixels, angleDeg }, limits = THRESHOLDS) {
  const visible = share * fullPixels;
  const edgeOn = angleDeg >= limits.edgeOnDeg && angleDeg <= 180 - limits.edgeOnDeg;
  if (fullPixels > 0 && share < limits.hiddenShare) return 'hidden';
  if (edgeOn) return 'edge on';
  if (fullPixels < limits.clearPixels) return 'too small';
  if (share >= limits.clearShare && visible >= limits.clearPixels) return 'clear';
  return 'partly';
}

/** Groups what covers a target into words: [{ name, share }] sorted, from pixel counts per name. */
export function describeCover(counts, total) {
  return Object.entries(counts)
    .map(([name, pixels]) => ({ name, share: pixels / Math.max(1, total) }))
    .filter(({ share }) => share >= 0.05)
    .sort((a, b) => b.share - a.share);
}

/** The lines a level designer reads first. `rows` are the results; `kind` is spawn, ring or path. */
export function summarize(rows, targets) {
  const clearFrom = (kind) =>
    targets.filter((t) => rows.some((r) => r.kind === kind && r.target === t.id && r.verdict === 'clear'));
  const spawnRows = rows.filter((r) => r.kind === 'spawn');
  const fromSpawn = clearFrom('spawn').map((t) => t.id);
  const fromRing = targets
    .filter((t) => fromSpawn.includes(t.id) || clearFrom('ring').includes(t))
    .map((t) => t.id);
  // Big enough or not: how many have nothing in front of them?
  const uncovered = spawnRows.filter((r) => r.share >= THRESHOLDS.clearShare).map((r) => r.target);
  const others = targets
    .filter((t) => !fromRing.includes(t.id))
    .map((t) => {
      const best = rows
        .filter((r) => r.kind === 'path' && r.target === t.id && r.verdict === 'clear')
        .sort((a, b) => a.distance - b.distance);
      const nearestToSpawn = [...best].sort((a, b) => a.fromSpawn - b.fromSpawn)[0];
      return { target: t.id, clearAt: nearestToSpawn?.viewpoint ?? null, distance: nearestToSpawn?.distance };
    });
  return { targets: targets.length, clearFromSpawn: fromSpawn, clearFromRing: fromRing, uncovered, others };
}
