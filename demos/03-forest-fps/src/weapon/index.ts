/**
 * The rifle in the player's hands, what it does to the world, and the targets it is for.
 *
 *  - `src/sim/weapon.ts` decides when a shot, a click or a reload stage happens; this system feeds it
 *    the input and turns what it reports into events, animation and effects.
 *  - Everything that belongs to a simulated moment (clips, flash, particles, recoil) is computed from
 *    the simulated time, so the picture after n steps does not depend on which frames were drawn.
 *  - Targets are part of this system: `targets/range.ts`.
 */
import { DirectionalLight, MathUtils, Matrix4, Quaternion, Vector3 } from 'three';
import type {
  GameContext,
  GameSystem,
  RayHit,
  WeaponEvent,
  WeaponInput,
  WeaponTimings,
} from '../core/contracts';
import { createWeaponState, hitTarget, raycastAll, stepWeapon, type ShooterInfo } from '../sim';
import { momentReached } from '../sim/weapon';
import { RifleAnimator } from './animator';
import { Cues } from './cues';
import { Effects } from './effects';
import { RedDot } from './effects/reticle';
import { loadExtras } from './extras';
import { RIFLE_META_URL, type RifleManifest, timingsFromManifest } from './manifest';
import { loadRifle, type RifleModel } from './model';
import { lookDirection, viewPointToWorld, viewToWorldFactor } from './poseMath';
import { RIG_TUNING, RifleRig } from './rig';
import { createSelector, type Selector } from './selector';
import { Range } from './targets/range';
import { createWeaponTestApi } from './testApi';

/** Metres a bullet flies. */
const MAX_RANGE = 300;
/** The rifle counts as aimed for its accuracy once it is this far up. */
const AIMED = 0.7;
/** Shooting has to wait until the rifle is back from the sprint pose or from being inspected. */
const LOWERED_LIMIT = 0.35;
const INSPECT_LIMIT = 0.3;
/** A click on the trigger in that time is not lost: it fires as soon as the rifle is up. */
const TRIGGER_MEMORY = 0.3;
const FIXED_STEP = 1 / 60;
/**
 * Seconds. A shot is stamped with "start of the step plus one step"; the clock at its end is "number of
 * steps times one step". The two sums can differ in the last digit, and what was born a hair later than
 * the drawn moment would be left out of its first picture.
 */
const CLOCK_TOLERANCE = 1e-6;
/** Share of the sun that is left on the rifle in full shade, and how fast (1/s) it adapts on the way. */
const RIFLE_SHADE = 0.22;
const RIFLE_SHADE_SPEED = 7;

/** Before play the rifle waits below the picture; `draw` raises it when play first starts. */
type Entrance = 'waiting' | 'raising' | 'done';

/** Clips whose length in the model is not what the rifle's file says, or null when all agree. */
function lengthMismatch({ statedDurations }: RifleManifest, animator: RifleAnimator): string | null {
  const wrong = Object.entries(statedDurations).flatMap(([clip, stated]) => {
    const actual = animator.lengthOf(clip);
    if (actual === null || Math.abs(actual - stated) <= FIXED_STEP + 1e-3) return [];
    return [`"${clip}" lasts ${stated.toFixed(2)} s there but ${actual.toFixed(2)} s in the model`];
  });
  return wrong.length > 0 ? `${RIFLE_META_URL} does not fit the model: ${wrong.join(', ')}` : null;
}

/** Clip time at which the magazine is farthest from its well: the old one is gone, the new one comes. */
function magazineAway({ clips, parts, manifest }: RifleModel): number {
  const node = parts.magazine;
  const track = clips
    .get(manifest.clips.reload)
    ?.tracks.find(({ name }) => node !== null && name === `${node.name}.position`);
  if (!node || !track) return 0;
  let farthest = 0;
  let at = 0;
  for (let i = 0; i < track.times.length; i += 1) {
    const [x, y, z] = track.values.subarray(i * 3, i * 3 + 3) as unknown as [number, number, number];
    const distance = Math.hypot(x - node.position.x, y - node.position.y, z - node.position.z);
    if (distance > farthest + 1e-5) {
      farthest = distance;
      at = track.times[i]!;
    }
  }
  return at;
}

/** Everything that exists once the files are loaded. */
export interface Parts {
  readonly model: RifleModel;
  readonly manifest: RifleManifest;
  readonly animator: RifleAnimator;
  readonly rig: RifleRig;
  readonly effects: Effects;
  readonly dot: RedDot | null;
  readonly range: Range;
  readonly selector: Selector | null;
  readonly cues: Cues;
}

export function createWeaponSystem(ctx: GameContext): GameSystem {
  const { events, input, player, scene, view, viewCamera, viewScene, weapon } = ctx;
  const rng = ctx.rng.fork('weapon');
  let parts: Parts | null = null;
  let automatic = true;
  let timings: Record<'automatic' | 'single', WeaponTimings> | null = null;

  let entrance: Entrance = 'done';
  /** Simulated times: when the rifle may fire after being raised, and until when a click counts. */
  let readyAt = 0;
  let clickUntil = -Infinity;
  const pull: WeaponInput = { fire: false, reload: false, ads: false };
  const shooter: ShooterInfo = { speed: 0, grounded: true };
  const happened: WeaponEvent[] = [];
  /** Recoil the player saw when the latest step began; shots leave along that view. */
  const kick = { pitch: 0, yaw: 0 };
  /** Simulated times at which a casing is due. */
  const dueCasings: number[] = [];
  /** While a loose magazine falls, the one on the rifle is hidden until this moment of the reload. */
  let magazineBack = 0;
  /** The sun on the rifle: the light that `src/world/lighting.ts` made for it, and what it had at first. */
  let sunOnRifle: { light: DirectionalLight; full: number; share: number } | null = null;
  const unsubscribe: Array<() => void> = [];

  const eye = new Vector3();
  const direction = new Vector3();

  function currentTimings(): WeaponTimings {
    return automatic ? timings!.automatic : timings!.single;
  }

  function raise({ manifest, animator, cues }: Parts): void {
    entrance = 'raising';
    const { draw } = manifest;
    if (!draw || !animator.has(draw.clip)) {
      entrance = 'done';
      return;
    }
    animator.play(draw.clip, ctx.time.sim);
    cues.start(draw.clip, ctx.time.sim);
    readyAt = ctx.time.sim + draw.ready;
    events.emit('weapon:draw', {});
  }

  function shoot(p: Parts, event: Extract<WeaponEvent, { type: 'shot' }>, now: number): void {
    const { manifest, animator, cues, effects, range, rig } = p;
    eye.set(player.position.x, player.position.y + player.eyeHeight, player.position.z);
    lookDirection(
      player.yaw + kick.yaw + event.spreadYaw,
      player.pitch + kick.pitch + event.spreadPitch,
      direction,
    );
    const found = raycastAll(ctx.world, range.targets, eye, direction, MAX_RANGE, { stopAtWater: true });
    const hit: RayHit | null = found?.hit ?? null;
    const struck = found?.target ?? null;

    cut(p, manifest.clips.reload, now);
    if (manifest.inspect) cut(p, manifest.inspect.clip, now);
    animator.play(manifest.clips.fire, now - manifest.fireEvents.shot);
    cues.start(manifest.clips.fire, now - manifest.fireEvents.shot);
    rig.shot(rng);
    const end = hit?.point ?? {
      x: eye.x + direction.x * MAX_RANGE,
      y: eye.y + direction.y * MAX_RANGE,
      z: eye.z + direction.z * MAX_RANGE,
    };
    effects.shoot(end, now, rig.aimed);
    dueCasings.push(now + manifest.fireEvents.eject - manifest.fireEvents.shot);

    const flight = { x: direction.x, y: direction.y, z: direction.z };
    if (hit) {
      const owner = struck ? range.targets.indexOf(struck.target) : -1;
      effects.strike(hit, flight, now, struck, owner, struck ? range.pivots[owner]! : null);
      if (struck) {
        const energy = 1 - 0.4 * Math.min(hit.distance / MAX_RANGE, 1);
        hitTarget(struck.target, struck, flight, energy);
        const { id, kind, scale } = struck.target;
        events.emit('target:hit', { id, kind, point: { ...hit.point }, energy, scale });
      }
    }
    events.emit('weapon:shot', {
      origin: { x: eye.x, y: eye.y, z: eye.z },
      direction: flight,
      hit,
      targetId: struck?.target.id ?? null,
      ammo: event.ammo,
    });
  }

  /** Breaks a clip off: it fades out, and what was still to come from it does not happen. */
  function cut({ animator, cues }: Parts, clip: string, at: number): void {
    animator.cut(clip, at);
    cues.cut(clip);
  }

  function handle(p: Parts, event: WeaponEvent, now: number): void {
    if (event.type === 'shot') {
      shoot(p, event, now);
    } else if (event.type === 'dry_fire') {
      events.emit('weapon:dryfire', {});
    } else {
      const { manifest, animator, cues } = p;
      const { reload } = manifest.clips;
      if (event.stage === 'start') {
        cut(p, manifest.clips.fire, now);
        if (manifest.inspect) cut(p, manifest.inspect.clip, now);
        // From here on clip time and the simulation's reload time are the same number.
        animator.play(reload, now);
        cues.start(reload, now);
      } else if (event.stage === 'mag_out') {
        dropMagazine(p, now);
      }
      events.emit('weapon:reload', { stage: event.stage, ammo: event.ammo, cues: cues.namesOf(reload) });
    }
  }

  const casingMatrix = new Matrix4();
  const casingFrom = new Vector3();
  const casingTurn = new Quaternion();
  const casingDirection = new Vector3();
  const barrel = new Vector3();
  const viewTurn = new Quaternion();
  const yawTurn = new Quaternion();
  const X = new Vector3(1, 0, 0);
  const Y = new Vector3(0, 1, 0);

  /** Throws a casing out of the ejection port, as seen on screen, but computed without the drawn
   *  pose: where it lands (and when it tinkles) must not depend on the frame rate. */
  function ejectCasing({ model, manifest, rig, effects }: Parts): void {
    const { eject } = model.parts;
    if (!eject) return;
    rig.restPose(casingMatrix);
    casingDirection.set(...manifest.ejectDirection).transformDirection(casingMatrix);
    barrel.set(0, 0, -1).transformDirection(casingMatrix);
    casingFrom.setFromMatrixPosition(model.restInRoot.get(eject)!).applyMatrix4(casingMatrix);
    casingTurn.setFromUnitVectors(Y, barrel);
    throwOut(effects.casings);
  }

  /** The old magazine falls from where the clip has taken it. */
  function dropMagazine({ animator, effects, model, rig }: Parts, now: number): void {
    const { magazine } = model.parts;
    if (!effects.magazines || !magazine) return;
    // Posed for exactly this simulated moment, so this too does not depend on the drawn frames.
    animator.update(now, 0, rig.aimed);
    rig.apply(1);
    magazine.updateWorldMatrix(true, false);
    casingMatrix.copy(viewCamera.matrixWorld).invert().multiply(magazine.matrixWorld);
    casingMatrix.decompose(casingFrom, casingTurn, casingDirection);
    casingDirection.set(0, -1, 0).applyQuaternion(casingTurn);
    throwOut(effects.magazines);
  }

  /** Takes `casingFrom`, `casingTurn` and `casingDirection` from the rifle's camera to the world. */
  function throwOut(litter: Effects['casings']): void {
    yawTurn.setFromAxisAngle(Y, player.yaw + weapon.recoilYaw);
    viewTurn.setFromAxisAngle(X, player.pitch + weapon.recoilPitch).premultiply(yawTurn);
    casingDirection.applyQuaternion(viewTurn);
    casingTurn.premultiply(viewTurn);
    const factor = viewToWorldFactor(viewCamera.fov, ctx.settings.get().fovDeg * view.fovScale);
    eye.set(player.position.x, player.position.y + player.eyeHeight, player.position.z);
    viewPointToWorld(casingFrom, factor, eye, viewTurn, casingFrom);
    litter.eject(casingFrom, casingDirection, casingTurn, player.velocity, factor, rng);
  }

  /** The rifle has a pass and a sun of its own that knows no shadows: dim it under the trees. */
  function shadeRifle({ effects }: Parts, dt: number): void {
    if (!sunOnRifle) return;
    eye.set(player.position.x, player.position.y + player.eyeHeight, player.position.z);
    const now = effects.sunAt(eye, 0);
    const ease = 1 - Math.exp(-RIFLE_SHADE_SPEED * dt);
    sunOnRifle.share = dt > 0 ? MathUtils.lerp(sunOnRifle.share, now, ease) : now;
    sunOnRifle.light.intensity = sunOnRifle.full * MathUtils.lerp(RIFLE_SHADE, 1, sunOnRifle.share);
  }

  function writeView(aimed: number, kickPitch: number, kickYaw: number): void {
    view.aim = aimed;
    view.fovScale = 1 + (RIG_TUNING.aimFov - 1) * aimed;
    view.sensitivityScale = 1 + (RIG_TUNING.aimSensitivity - 1) * aimed;
    view.kickPitch = kickPitch;
    view.kickYaw = kickYaw;
  }

  /** Marks on a plate move with it. */
  const followPivot = (index: number, pivot: Matrix4) => parts?.effects.marks.follow(index, pivot);

  const muzzle = new Vector3();

  /** Where the muzzle appears to be in the world, or null when the model has none. */
  function findMuzzle({ model }: Parts): Vector3 | null {
    const node = model.parts.muzzle;
    if (!node) return null;
    // The view camera is moved to the player's eye after this; only its own space matters here.
    viewCamera.updateMatrixWorld(true);
    viewCamera.worldToLocal(muzzle.setFromMatrixPosition(node.matrixWorld));
    const factor = viewToWorldFactor(viewCamera.fov, ctx.camera.fov);
    return viewPointToWorld(muzzle, factor, ctx.camera.position, ctx.camera.quaternion, muzzle);
  }

  return {
    name: 'weapon',

    async init() {
      const warn = (text: string) => {
        const { diagnostics } = ctx;
        if (diagnostics?.warn) diagnostics.warn(`rifle: ${text}`);
        else console.warn(`rifle: ${text}`);
      };
      const model = await loadRifle(ctx.assets, warn);
      const { manifest } = model;
      const extras = await loadExtras(ctx.assets, manifest.extras, warn);
      timings = {
        automatic: timingsFromManifest(manifest, true),
        single: timingsFromManifest(manifest, false),
      };
      Object.assign(weapon, createWeaponState(timings.automatic));

      const rig = new RifleRig(model, player);
      viewCamera.add(rig.top);
      viewCamera.fov = manifest.view.fovDeg;
      viewCamera.near = manifest.view.near;
      viewCamera.updateProjectionMatrix();

      const animator = new RifleAnimator(model.root, model.clips, manifest.clips.idle);
      const mismatch = lengthMismatch(manifest, animator);
      if (mismatch) warn(mismatch);
      const effects = new Effects(ctx, model.parts.muzzle, extras);
      if (effects.magazines) magazineBack = magazineAway(model);
      const range = new Range(
        ctx.level.targets,
        ctx.world,
        ctx.level.spawn.position,
        Math.min(8, ctx.renderer.capabilities.getMaxAnisotropy()),
      );
      const dot = model.parts.aim ? new RedDot(model.parts.aim, model.glass, viewCamera) : null;
      const inspectClip = manifest.inspect ? model.clips.get(manifest.inspect.clip) : undefined;
      const selector = model.parts.selector ? createSelector(model.parts.selector, inspectClip) : null;
      const cues = new Cues(manifest.cues, (clip, name, names) =>
        events.emit('weapon:cue', { clip, name, cues: names }),
      );
      parts = { model, manifest, animator, rig, effects, dot, range, selector, cues };
      const light = viewScene.getObjectByName('view-sun');
      if (light instanceof DirectionalLight) sunOnRifle = { light, full: light.intensity, share: 1 };
      shadeRifle(parts, 0);
      if (manifest.draw && animator.has(manifest.draw.clip)) entrance = 'waiting';

      // Build the shaders and upload the pictures now, or the first shot would stutter. The effects join
      // the scene only afterwards: `compile` counts the lights of both, and one light too many makes
      // different shaders.
      ctx.renderer.compile(effects.group, ctx.camera, scene);
      scene.add(range.group, effects.group);
      ctx.renderer.compile(viewScene, viewCamera);
      for (const texture of effects.textures) ctx.renderer.initTexture(texture);

      unsubscribe.push(
        events.on('state', ({ to }) => {
          if (to === 'playing' && entrance === 'waiting') raise(parts!);
        }),
        events.on('settings', ({ changed }) => {
          if (changed.quality === undefined) return;
          effects.applyProfile(ctx.settings.profile());
          shadeRifle(parts!, 0);
        }),
        events.on('player:teleport', () => {
          rig.reset();
          shadeRifle(parts!, 0);
        }),
        events.on('player:jump', () => rig.jump()),
        events.on('player:land', ({ speed }) => rig.land(speed)),
      );
      ctx.registerTestExtension(
        'weapon',
        createWeaponTestApi(ctx, parts, () => automatic),
      );
    },

    fixedUpdate(dt) {
      if (!parts) return;
      const { animator, cues, effects, manifest, range, rig, selector } = parts;
      const start = ctx.time.sim;
      const now = start + dt; // what this step produces is first seen at its end
      kick.pitch = weapon.recoilPitch;
      kick.yaw = weapon.recoilYaw;
      range.step(dt);

      const reloading = weapon.phase === 'reloading';
      if (entrance === 'raising' && momentReached(start, readyAt, dt)) entrance = 'done';
      const raising = entrance !== 'done';
      const wantAim = input.isDown('ads');
      const wantReload = input.isDown('reload') || input.wasPressed('reload');
      if (input.wasPressed('fire')) clickUntil = start + TRIGGER_MEMORY;
      const trigger = input.isDown('fire') || start <= clickUntil;

      if (input.wasPressed('fireMode') && !reloading) {
        automatic = !automatic;
        selector?.set(automatic);
        events.emit('weapon:firemode', { automatic });
      }

      let inspecting = false;
      if (manifest.inspect) {
        const { clip } = manifest.inspect;
        const busy = trigger || wantReload || wantAim || player.sprinting || reloading || raising;
        if (busy) cut(parts, clip, start);
        else if (input.wasPressed('inspect') && !animator.isPlaying(clip, now)) {
          animator.play(clip, now);
          cues.start(clip, now);
        }
        inspecting = animator.isPlaying(clip, now);
      }
      const free = !reloading && !raising;
      rig.step(dt, wantAim && free && !inspecting && !player.sprinting, player.sprinting && free && !trigger);

      const up =
        !raising &&
        rig.lowered <= LOWERED_LIMIT &&
        (!inspecting || animator.weightAt(manifest.inspect!.clip, now) <= INSPECT_LIMIT);
      pull.fire = trigger && up;
      if (pull.fire) clickUntil = -Infinity;
      pull.reload = wantReload && !raising;
      pull.ads = rig.aimed >= AIMED;
      shooter.speed = player.speed;
      shooter.grounded = player.grounded;
      happened.length = 0;
      stepWeapon(weapon, pull, currentTimings(), shooter, dt, rng, happened);
      for (const event of happened) handle(parts, event, now);

      cues.step(now, dt);
      while (dueCasings.length > 0 && momentReached(now, dueCasings[0]!, dt)) {
        dueCasings.shift();
        ejectCasing(parts);
      }
      effects.step(dt);
      shadeRifle(parts, dt);
      writeView(rig.aimed, weapon.recoilPitch, weapon.recoilYaw);
    },

    frameUpdate(_dt, alpha) {
      if (!parts) return;
      const { animator, dot, effects, manifest, model, range, rig, selector } = parts;
      // In test mode, and while nothing is being simulated, the latest step is the moment to show.
      const live = ctx.state === 'playing' && !ctx.testMode;
      const t = live ? alpha : 1;
      const time = ctx.time.sim + (live ? alpha * FIXED_STEP : 0);
      const aimed = rig.aimedAt(t);

      if (entrance === 'waiting') animator.play(manifest.draw!.clip, time); // holds its first moment
      animator.update(time, ctx.time.visual, aimed);
      if (selector && !(manifest.inspect && animator.isPlaying(manifest.inspect.clip, time))) {
        selector.update(time);
      }
      const { magazine } = model.parts;
      if (magazine && effects.magazines) {
        // The old one is falling; the clip's own appears again when it comes back as the new one.
        const { clip, time: at } = animator.current(time);
        const out = manifest.reloadEvents.magOut - FIXED_STEP / 2;
        magazine.visible = !(clip === manifest.clips.reload && at >= out && at < magazineBack);
      }
      rig.apply(t);
      dot?.update(aimed);
      range.draw(t, followPivot);
      const moment = time + CLOCK_TOLERANCE;
      effects.draw(moment, t, effects.needsMuzzle(moment) ? findMuzzle(parts) : null);
      writeView(
        aimed,
        kick.pitch + (weapon.recoilPitch - kick.pitch) * t,
        kick.yaw + (weapon.recoilYaw - kick.yaw) * t,
      );
    },

    debugInfo(): Record<string, string | number> {
      if (!parts) return { model: 'none' };
      const { animator, effects, model } = parts;
      const clip = animator.current(ctx.time.sim);
      return {
        model: `${model.source}${model.manifest.placeholder ? ' (placeholder)' : ''}`,
        rounds: `${weapon.ammo} / ${model.manifest.magazineCapacity}, ${automatic ? 'automatic' : 'single shots'}`,
        clip: `${clip.clip} ${clip.time.toFixed(2)} s`,
        effects: `${effects.marks.count} marks, ${effects.particles.alive(ctx.time.sim)} particles, ${effects.casings.alive} casings`,
      };
    },

    dispose() {
      for (const stop of unsubscribe) stop();
      if (!parts) return;
      parts.range.group.removeFromParent();
      parts.range.dispose();
      parts.effects.dispose();
      parts.dot?.dispose();
      parts.rig.top.removeFromParent();
    },
  };
}
