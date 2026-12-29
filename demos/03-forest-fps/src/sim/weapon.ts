/**
 * The rifle's logic: trigger, rate of fire, ammunition, reload stages, recoil and spread. It knows
 * nothing about models or animation; the weapon system plays clips from the events this emits.
 * Pure and deterministic: random numbers come only from the `rng` argument.
 */
import type { Rng, WeaponEvent, WeaponInput, WeaponState, WeaponTimings } from '../core/contracts';
import { stepSpring, type Spring } from './spring';

export const WEAPON_TUNING = {
  /** An empty rifle clicks once (also while the trigger stays pulled after the last round) and then
   *  reloads by itself, `autoReloadDelay` seconds later. False: it clicks once per press, no more. */
  autoReload: true,
  autoReloadDelay: 0.25,
  /** The burst counter returns to 0 this long after the trigger was released. */
  burstReset: 0.15,

  /** Upward view kick per shot in radians, growing to `1 + kickGrowth` times over `kickGrowthShots`. */
  kickPitch: 0.014,
  kickGrowth: 0.35,
  kickGrowthShots: 5,
  /** Largest sideways kick per shot. `kickDrift` of it follows the burst's side, the rest is random. */
  kickYaw: 0.006,
  kickDrift: 0.6,
  /** Stiffness of the recovery in 1/s: about 10 % of a kick is left after 0.35 s. */
  recovery: 11,
  /** Kick multiplier while aiming. */
  adsKick: 0.7,

  /** Spread cone radii in radians; they add up. */
  spreadHip: 0.006,
  spreadAds: 0.0012,
  /** Added at `spreadMoveSpeed` m/s (sprint), proportionally less when slower. */
  spreadMove: 0.012,
  spreadMoveSpeed: 6.8,
  /** Share of the movement part that is left while aiming. */
  adsMove: 0.3,
  spreadAir: 0.02,
  /** Added from the hip after `spreadBurstShots` shots in one burst. */
  spreadBurst: 0.008,
  spreadBurstShots: 8,
};

export type WeaponTuning = typeof WEAPON_TUNING;

/** What the weapon logic needs to know about the shooter during one step. */
export interface ShooterInfo {
  /** Horizontal speed in m/s. */
  speed: number;
  grounded: boolean;
}

/** What the weapon logic must remember between steps besides the public `WeaponState`. */
export interface WeaponInternals {
  fireHeld: boolean;
  reloadHeld: boolean;
  /** A trigger press that has not produced a shot or a click yet. */
  pressPending: boolean;
  /** True while automatic fire runs without a gap; then leftover time carries to the next shot. */
  streaming: boolean;
  /** Seconds since the trigger was last pulled in the ready phase. */
  idleTime: number;
  /** Seconds until the automatic reload starts, or -1. */
  autoReloadIn: number;
  /** Side the current burst drifts to, -1..1. */
  drift: number;
  pitch: Spring;
  yaw: Spring;
}

/** `WeaponState` plus the memory of the weapon logic. `createWeaponState` returns this. */
export interface WeaponSimState extends WeaponState {
  sim: WeaponInternals;
}

function createInternals(): WeaponInternals {
  return {
    fireHeld: false,
    reloadHeld: false,
    pressPending: false,
    streaming: false,
    idleTime: 0,
    autoReloadIn: -1,
    drift: 0,
    pitch: { value: 0, velocity: 0 },
    yaw: { value: 0, velocity: 0 },
  };
}

/** A loaded weapon, ready to fire. */
export function createWeaponState(timings: WeaponTimings): WeaponSimState {
  return {
    phase: 'ready',
    ammo: timings.magazineSize,
    phaseTime: 0,
    cooldown: 0,
    reloadStage: null,
    recoilPitch: 0,
    recoilYaw: 0,
    burst: 0,
    shotsFired: 0,
    sim: createInternals(),
  };
}

/**
 * Radius of the spread cone in radians for the next shot. The HUD can use it to size the crosshair.
 */
export function spreadRadius(
  burst: number,
  ads: boolean,
  shooter: ShooterInfo,
  tuning: WeaponTuning = WEAPON_TUNING,
): number {
  const speed = Number.isFinite(shooter.speed) ? shooter.speed : 0;
  const movement = tuning.spreadMove * Math.min(Math.max(speed / tuning.spreadMoveSpeed, 0), 1);
  const air = shooter.grounded ? 0 : tuning.spreadAir;
  if (ads) return tuning.spreadAds + movement * tuning.adsMove + air;
  return (
    tuning.spreadHip + movement + air + tuning.spreadBurst * Math.min(burst / tuning.spreadBurstShots, 1)
  );
}

/** Times are compared with this much slack, so sums of 1/60 s do not miss an event by a rounding. */
const TIME_EPSILON = 1e-7;

function shoot(
  state: WeaponState,
  sim: WeaponInternals,
  ads: boolean,
  shooter: ShooterInfo,
  rng: Rng,
  events: WeaponEvent[],
  tuning: WeaponTuning,
): void {
  // A uniform point in a disc: square root of a uniform number for the radius.
  const radius = spreadRadius(state.burst, ads, shooter, tuning) * Math.sqrt(rng.next());
  const angle = rng.next() * Math.PI * 2;

  if (state.burst === 0) sim.drift = rng.next() < 0.5 ? -1 : 1;
  else sim.drift = Math.min(Math.max(sim.drift + rng.range(-0.3, 0.3), -1), 1);
  const scale = ads ? tuning.adsKick : 1;
  const growth = 1 + tuning.kickGrowth * Math.min(state.burst / tuning.kickGrowthShots, 1);
  sim.pitch.value += tuning.kickPitch * growth * scale;
  sim.yaw.value +=
    tuning.kickYaw * scale * (tuning.kickDrift * sim.drift + (1 - tuning.kickDrift) * rng.range(-1, 1));

  state.ammo -= 1;
  state.burst += 1;
  state.shotsFired += 1;
  events.push({
    type: 'shot',
    spreadYaw: Math.cos(angle) * radius,
    spreadPitch: Math.sin(angle) * radius,
    ammo: state.ammo,
  });
}

function startReload(state: WeaponState, sim: WeaponInternals, events: WeaponEvent[]): void {
  state.phase = 'reloading';
  state.phaseTime = 0;
  state.reloadStage = 'start';
  sim.autoReloadIn = -1;
  sim.streaming = false;
  sim.pressPending = false;
  events.push({ type: 'reload', stage: 'start', ammo: state.ammo });
}

/**
 * True in the step nearest to a planned moment: up to half a step before it. Rounding up instead would
 * make a time that was itself rounded (1.4167 for frame 85) cost a whole step.
 */
export function momentReached(elapsed: number, moment: number, dt: number): boolean {
  return elapsed >= moment - dt / 2 - TIME_EPSILON;
}

/** Emits every reload stage whose time has come, in order. */
function advanceReload(state: WeaponState, timings: WeaponTimings, dt: number, events: WeaponEvent[]): void {
  // Nothing may happen after the end, whatever the metadata says.
  const due = (time: number): boolean =>
    momentReached(state.phaseTime, Math.min(time, timings.reloadDuration), dt);

  if (state.reloadStage === 'start' && due(timings.reloadMagOut)) {
    state.reloadStage = 'mag_out';
    state.ammo = 0;
    events.push({ type: 'reload', stage: 'mag_out', ammo: 0 });
  }
  if (state.reloadStage === 'mag_out' && due(timings.reloadMagIn)) {
    state.reloadStage = 'mag_in';
    state.ammo = timings.magazineSize;
    events.push({ type: 'reload', stage: 'mag_in', ammo: state.ammo });
  }
  if (state.reloadStage === 'mag_in' && due(timings.reloadCharge)) {
    state.reloadStage = 'charge';
    events.push({ type: 'reload', stage: 'charge', ammo: state.ammo });
  }
  if (state.reloadStage === 'charge' && due(timings.reloadDuration)) {
    events.push({ type: 'reload', stage: 'ready', ammo: state.ammo });
    state.phase = 'ready';
    state.phaseTime = 0;
    state.reloadStage = null;
  }
}

/** Advances the weapon by one fixed step. Mutates `state`; appends what happened to `events`. */
export function stepWeapon(
  state: WeaponState,
  input: WeaponInput,
  timings: WeaponTimings,
  shooter: ShooterInfo,
  dt: number,
  rng: Rng,
  events: WeaponEvent[],
  tuning: WeaponTuning = WEAPON_TUNING,
): void {
  if (!(dt > 0) || !Number.isFinite(dt)) return;
  const holder = state as WeaponSimState;
  holder.sim ??= createInternals();
  const sim = holder.sim;

  stepSpring(sim.pitch, tuning.recovery, dt);
  stepSpring(sim.yaw, tuning.recovery, dt);

  const firePressed = input.fire && !sim.fireHeld;
  const reloadPressed = input.reload && !sim.reloadHeld;
  sim.fireHeld = input.fire;
  sim.reloadHeld = input.reload;

  state.phaseTime += dt;
  state.cooldown -= dt;
  // Only uninterrupted automatic fire may carry time over; otherwise waiting would save up shots.
  if (!sim.streaming || !input.fire) state.cooldown = Math.max(state.cooldown, 0);

  if (state.phase === 'reloading') {
    // The trigger does nothing now. A press is not remembered, but a held trigger keeps firing
    // from the step after `ready` when the weapon is automatic.
    advanceReload(state, timings, dt, events);
    sim.idleTime += dt;
  } else {
    if (firePressed) sim.pressPending = true;
    if (!input.fire) sim.pressPending = false;

    if (sim.autoReloadIn >= 0) sim.autoReloadIn = Math.max(sim.autoReloadIn - dt, 0);
    const autoReloadDue = sim.autoReloadIn >= 0 && sim.autoReloadIn <= TIME_EPSILON;
    if ((reloadPressed || autoReloadDue) && state.ammo < timings.magazineSize) {
      startReload(state, sim, events);
    } else {
      pullTrigger(state, sim, input, timings, shooter, rng, events, tuning);
    }
    sim.idleTime = input.fire ? 0 : sim.idleTime + dt;
  }
  if (sim.idleTime >= tuning.burstReset - TIME_EPSILON) state.burst = 0;

  state.recoilPitch = sim.pitch.value;
  state.recoilYaw = sim.yaw.value;
}

/** The trigger is pulled on an empty magazine: a click when the next shot would have come. */
function dryFire(
  state: WeaponState,
  sim: WeaponInternals,
  timings: WeaponTimings,
  events: WeaponEvent[],
  tuning: WeaponTuning,
): void {
  if (state.cooldown > TIME_EPSILON) return;
  sim.streaming = false;
  if (tuning.autoReload) {
    // One click per empty magazine: a running countdown means that it has already clicked.
    if (sim.autoReloadIn >= 0 || !(timings.automatic || sim.pressPending)) return;
    sim.autoReloadIn = tuning.autoReloadDelay;
  } else if (!sim.pressPending) {
    return;
  }
  sim.pressPending = false;
  events.push({ type: 'dry_fire' });
}

function pullTrigger(
  state: WeaponState,
  sim: WeaponInternals,
  input: WeaponInput,
  timings: WeaponTimings,
  shooter: ShooterInfo,
  rng: Rng,
  events: WeaponEvent[],
  tuning: WeaponTuning,
): void {
  if (!input.fire) {
    sim.streaming = false;
    return;
  }
  if (state.ammo <= 0) {
    dryFire(state, sim, timings, events, tuning);
    return;
  }
  // More than one shot per step happens only when the interval is shorter than the step.
  const interval = Math.max(timings.fireInterval, 1e-3);
  while (state.ammo > 0 && state.cooldown <= TIME_EPSILON && (timings.automatic || sim.pressPending)) {
    shoot(state, sim, input.ads, shooter, rng, events, tuning);
    sim.pressPending = false;
    state.cooldown += interval;
    sim.streaming = timings.automatic;
  }
}
