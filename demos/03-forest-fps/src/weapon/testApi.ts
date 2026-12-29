/** `window.__fps.ext.weapon`: what browser tests and the picture scripts may ask the rifle. */
import { Vector3 } from 'three';
import type { GameContext, RayHit, SurfaceKind, Vec3Like } from '../core/contracts';
import type { Parts } from './index';
import { raycastAll } from '../sim';
import { type PartName, partOffset } from './model';
import { lookDirection } from './poseMath';

const FIXED_STEP = 1 / 60;

export interface LogEntry {
  type: string;
  time: number;
  ammo?: number;
  surface?: SurfaceKind | null;
  target?: string | null;
  clip?: string;
  name?: string;
}

export function createWeaponTestApi(ctx: GameContext, parts: Parts, isAutomatic: () => boolean) {
  const { animator, effects, manifest, model, range, rig } = parts;
  const { player, viewCamera, weapon } = ctx;
  const point = new Vector3();
  const along = new Vector3();

  /** Poses the rifle for the current simulated moment without drawing a frame. */
  function pose(): void {
    animator.update(ctx.time.sim, ctx.time.visual, rig.aimed);
    rig.apply(1);
    viewCamera.updateMatrixWorld(true);
  }

  /** Pixel position (CSS pixels) and depth of a point given in world space of the view scene. */
  function toScreen(world: Vector3): { x: number; y: number; depth: number } {
    const depth = -viewCamera.worldToLocal(point.copy(world)).z;
    point.copy(world).project(viewCamera);
    const { clientWidth, clientHeight } = ctx.canvas;
    return { x: ((point.x + 1) / 2) * clientWidth, y: ((1 - point.y) / 2) * clientHeight, depth };
  }

  /** What happened since the last call of `log()`, with the time at the end of the step it happened in. */
  let log: LogEntry[] = [];
  if (ctx.testMode) {
    const note = (type: string, more: Omit<LogEntry, 'type' | 'time'> = {}) =>
      log.push({ type, time: ctx.time.sim + FIXED_STEP, ...more });
    ctx.events.on('weapon:shot', ({ ammo, hit, targetId }) =>
      note('shot', { ammo, surface: hit?.surface ?? null, target: targetId }),
    );
    ctx.events.on('weapon:dryfire', () => note('dry_fire'));
    ctx.events.on('weapon:reload', ({ stage, ammo }) => note(stage, { ammo }));
    ctx.events.on('weapon:casing', ({ surface }) => note('casing', { surface }));
    ctx.events.on('weapon:magazine', ({ surface }) => note('magazine', { surface }));
    ctx.events.on('weapon:cue', ({ clip, name }) => note('cue', { clip, name }));
    ctx.events.on('weapon:draw', () => note('draw'));
    ctx.events.on('weapon:firemode', () => note('firemode'));
    ctx.events.on('target:hit', ({ id }) => note('target', { target: id }));
  }

  const place = (name: PartName): Vector3 | null => {
    const node = model.parts[name];
    return node ? new Vector3().setFromMatrixPosition(node.matrixWorld) : null;
  };

  return {
    /** What the rifle is doing, in simulated time. */
    state: () => ({
      source: model.source,
      phase: weapon.phase,
      ammo: weapon.ammo,
      ...animator.current(ctx.time.sim),
      aim: rig.aimed,
      fovScale: ctx.view.fovScale,
      lowered: rig.lowered,
      automatic: isAutomatic(),
      manifest: {
        magazineCapacity: manifest.magazineCapacity,
        roundsPerMinute: manifest.roundsPerMinute,
        reloadEvents: manifest.reloadEvents,
        clipDurations: manifest.clipDurations,
        /** Lengths of the clips as they are in the model. */
        modelDurations: Object.fromEntries(
          [...model.clips.keys()].map((clip) => [clip, animator.lengthOf(clip) ?? 0]),
        ),
        cues: manifest.cues,
        fireEvents: manifest.fireEvents,
        drawReady: manifest.draw?.ready ?? 0,
      },
    }),

    /** Turns the player so that the middle of the picture lies on a target's plate or on a point. */
    aimAt: (goal: string | Vec3Like) => {
      if (typeof goal === 'string') {
        const index = range.targets.findIndex((target) => target.id === goal);
        if (index < 0) throw new Error(`no target "${goal}"`);
        range.plateCentre(index, point);
      } else {
        point.set(goal.x, goal.y, goal.z);
      }
      const dx = point.x - player.position.x;
      const dy = point.y - (player.position.y + player.eyeHeight);
      const dz = point.z - player.position.z;
      player.yaw = Math.atan2(-dx, -dz);
      player.pitch = Math.atan2(dy, Math.hypot(dx, dz));
      rig.reset(); // turned from outside: the rifle must not swing
      return { yaw: player.yaw, pitch: player.pitch, distance: Math.hypot(dx, dy, dz) };
    },

    /** What a bullet along the middle of the picture would meet. */
    probe: () => {
      point.set(player.position.x, player.position.y + player.eyeHeight, player.position.z);
      lookDirection(player.yaw, player.pitch, along);
      return raycastAll(ctx.world, range.targets, point, along, 300, { stopAtWater: true })?.hit ?? null;
    },

    /** The nearest place of the given surface that can be seen (and hit) from here. */
    findSurface: (surface: SurfaceKind, minDistance = 1.5, minPitch = -0.6): RayHit | null => {
      const eye = { ...player.position, y: player.position.y + player.eyeHeight };
      let best: RayHit | null = null;
      for (let pitch = minPitch; pitch < 0.25; pitch += 0.025) {
        for (let yaw = 0; yaw < Math.PI * 2; yaw += 0.02) {
          lookDirection(yaw, pitch, along);
          const hit = raycastAll(ctx.world, range.targets, eye, along, 120, { stopAtWater: true })?.hit;
          if (!hit || hit.surface !== surface || hit.distance < minDistance) continue;
          if (!best || hit.distance < best.distance) best = hit;
        }
      }
      return best;
    },

    targets: () =>
      range.targets.map((target, index) => {
        const { x, y, z } = range.plateCentre(index, point);
        const { id, kind, yaw, angle, down, hits } = target;
        return { id, kind, position: { ...target.position }, yaw, centre: { x, y, z }, angle, down, hits };
      }),

    /** Share of the sun, 0..1, that the effects take to reach a point near the player. */
    sunAt: (at: Vec3Like) => effects.sunAt(at, 0),

    counts: () => ({
      marks: effects.marks.count,
      marksOnTargets: range.targets.map((_, index) => effects.marks.countOn(index)),
      particles: effects.particles.alive(ctx.time.sim),
      casings: effects.casings.alive,
      magazines: effects.magazines?.alive ?? null,
    }),

    /** Metres between a part of the rifle and its rest place on the rifle, at this moment. */
    nodeOffset: (name: PartName): number | null => {
      pose();
      const node = model.parts[name];
      return node ? partOffset(model, node) : null;
    },

    /** Where the muzzle is in the picture. */
    muzzleScreen: () => {
      pose();
      const muzzle = place('muzzle');
      return muzzle && toScreen(muzzle);
    },

    /** Where the red dot is in the picture, and whether it is lit. */
    dotScreen: () => {
      pose();
      const { dot } = parts;
      if (!dot) return null;
      dot.update(rig.aimed);
      return { ...toScreen(dot.sprite.getWorldPosition(new Vector3())), visible: dot.sprite.visible };
    },

    log: () => {
      const entries = log;
      log = [];
      return entries;
    },

    /** Number of shader programs: it must not grow while playing. */
    programs: () => ctx.renderer.info.programs?.length ?? 0,
  };
}
