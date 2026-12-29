import { describe, expect, it } from 'vitest';
import type { WeaponEvent, WeaponInput, WeaponTimings } from '../core/contracts';
import { createRng } from './rng';
import { DT, TIMINGS } from './testing/fixtures';
import {
  WEAPON_TUNING,
  createWeaponState,
  spreadRadius,
  stepWeapon,
  type ShooterInfo,
  type WeaponSimState,
} from './weapon';

const STILL: ShooterInfo = { speed: 0, grounded: true };
const NONE: WeaponInput = { fire: false, reload: false, ads: false };
const FIRE: WeaponInput = { ...NONE, fire: true };
const RELOAD: WeaponInput = { ...NONE, reload: true };

interface Logged {
  step: number;
  event: WeaponEvent;
}

/** A weapon with a log of its events and the step at which each happened. */
function rig(timings: WeaponTimings = TIMINGS, seed = 1) {
  const state: WeaponSimState = createWeaponState(timings);
  const rng = createRng(seed);
  const log: Logged[] = [];
  let step = 0;
  const run = (
    input: WeaponInput | ((i: number) => WeaponInput),
    steps: number,
    each?: () => void,
    shooter = STILL,
    dt = DT,
  ): void => {
    for (let i = 0; i < steps; i += 1) {
      const events: WeaponEvent[] = [];
      stepWeapon(state, typeof input === 'function' ? input(i) : input, timings, shooter, dt, rng, events);
      for (const event of events) log.push({ step, event });
      step += 1;
      each?.();
    }
  };
  const count = (type: WeaponEvent['type']): number => log.filter((l) => l.event.type === type).length;
  const stages = (): Array<[string, number]> =>
    log.flatMap(({ step: at, event }): Array<[string, number]> =>
      event.type === 'reload' ? [[event.stage, at]] : [],
    );
  return { state, log, run, count, stages };
}

const ENDLESS: WeaponTimings = { ...TIMINGS, magazineSize: 100000 };

describe('rate of fire', () => {
  it('is exact for 600 and 700 rounds per minute', () => {
    for (const rpm of [600, 700]) {
      const w = rig({ ...ENDLESS, fireInterval: 60 / rpm });
      w.run(FIRE, 600);
      expect(Math.abs(w.count('shot') - rpm / 6)).toBeLessThanOrEqual(1);
      w.run(FIRE, 3000);
      expect(Math.abs(w.count('shot') - rpm)).toBeLessThanOrEqual(1);
      expect(w.state.shotsFired).toBe(w.count('shot'));
    }
  });

  it('fires in the step of the press and every 6 steps at 600 rounds per minute', () => {
    const w = rig(ENDLESS);
    w.run(NONE, 37);
    w.run(FIRE, 20);
    expect(w.log.map((l) => l.step)).toEqual([37, 43, 49, 55]);
  });

  it('does not save up time while the trigger is released', () => {
    const w = rig(ENDLESS);
    // Hammering the trigger every other step must not beat the rate of fire.
    w.run((i) => (i % 2 === 0 ? FIRE : NONE), 600);
    expect(w.count('shot')).toBeLessThanOrEqual(100);
    expect(w.count('shot')).toBeGreaterThan(80);
  });

  it('fires once per press when semi-automatic', () => {
    const w = rig({ ...TIMINGS, automatic: false });
    w.run(FIRE, 60);
    expect(w.count('shot')).toBe(1);
    w.run(NONE, 10);
    w.run(FIRE, 60);
    expect(w.count('shot')).toBe(2);
    // A press that comes a little too early fires as soon as the weapon is ready.
    w.run(NONE, 10);
    w.run(FIRE, 2);
    w.run(NONE, 1);
    w.run(FIRE, 10);
    expect(w.count('shot')).toBe(4);
  });
});

describe('magazine', () => {
  const MANUAL = { ...WEAPON_TUNING, autoReload: false };

  it('holds exactly its size, clicks once when the next shot would have come, then reloads', () => {
    for (const magazineSize of [30, 7]) {
      const w = rig({ ...TIMINGS, magazineSize });
      w.run(FIRE, magazineSize * 6 + 60);
      expect(w.count('shot')).toBe(magazineSize);
      const empty = w.log.slice(magazineSize).map((l) => [l.event.type, l.step]);
      // The last shot comes at step (n - 1) * 6, the click one interval later, the reload 0.25 s on.
      expect(empty).toEqual([
        ['dry_fire', magazineSize * 6],
        ['reload', magazineSize * 6 + 15],
        ['reload', magazineSize * 6 + 15 + 27],
      ]);
    }
  });

  it('reloads after the click whether or not the trigger is still pulled', () => {
    const w = rig({ ...TIMINGS, magazineSize: 1 });
    w.run(FIRE, 7); // shot at 0, click at 6
    w.run(NONE, 200);
    expect(w.count('dry_fire')).toBe(1);
    expect(w.stages()[0]).toEqual(['start', 21]);
    expect(w.state.ammo).toBe(1);
  });

  it('does the same for a fresh press, and never clicks twice', () => {
    const w = rig({ ...TIMINGS, magazineSize: 1 });
    w.run(FIRE, 1);
    w.run(NONE, 29);
    expect(w.count('dry_fire')).toBe(0); // the trigger was let go in time: nothing happens
    w.run(FIRE, 1); // step 30: click
    w.run((i) => (i % 2 ? FIRE : NONE), 14);
    expect(w.count('dry_fire')).toBe(1);
    w.run(NONE, 200);
    expect(w.count('dry_fire')).toBe(1);
    expect(w.stages()[0]).toEqual(['start', 45]);
    expect(w.state.ammo).toBe(1);
  });

  it('needs a fresh press for the click when semi-automatic', () => {
    const w = rig({ ...TIMINGS, magazineSize: 1, automatic: false });
    w.run(FIRE, 60);
    expect(w.count('dry_fire')).toBe(0);
    w.run(NONE, 1);
    w.run(FIRE, 1);
    expect(w.count('dry_fire')).toBe(1);
  });

  it('clicks once per press and stays empty when automatic reloading is off', () => {
    const state = createWeaponState({ ...TIMINGS, magazineSize: 1 });
    state.ammo = 0;
    const events: WeaponEvent[] = [];
    const step = (input: WeaponInput, steps: number) => {
      for (let i = 0; i < steps; i += 1) {
        stepWeapon(state, input, TIMINGS, STILL, DT, createRng(1), events, MANUAL);
      }
    };
    step(FIRE, 100);
    expect(events).toEqual([{ type: 'dry_fire' }]);
    step(NONE, 1);
    step(FIRE, 100);
    expect(events).toHaveLength(2);
    expect(state.phase).toBe('ready');
  });
});

describe('reload', () => {
  const other: WeaponTimings = {
    magazineSize: 20,
    fireInterval: 0.08,
    automatic: true,
    reloadMagOut: 0.61,
    reloadMagIn: 1.9,
    reloadCharge: 2.37,
    reloadDuration: 3.05,
  };

  it('passes every stage once, in order, at the right step', () => {
    for (const timings of [TIMINGS, other]) {
      const w = rig(timings);
      w.run(FIRE, 1);
      w.run(NONE, 9);
      w.run(RELOAD, 1); // step 10
      w.run(NONE, 300);
      const at = (seconds: number): number => 10 + Math.ceil(seconds * 60 - 0.5 - 1e-6);
      expect(w.stages()).toEqual([
        ['start', 10],
        ['mag_out', at(timings.reloadMagOut)],
        ['mag_in', at(timings.reloadMagIn)],
        ['charge', at(timings.reloadCharge)],
        ['ready', at(timings.reloadDuration)],
      ]);
      expect(w.state).toMatchObject({ phase: 'ready', reloadStage: null, ammo: timings.magazineSize });
    }
  });

  it('takes the nearest step, so a time rounded in the file does not cost one', () => {
    for (const reloadMagIn of [1.4166, 1.41667, 1.4167, 1.42]) {
      const w = rig({ ...TIMINGS, reloadMagIn });
      w.run(FIRE, 1);
      w.run(NONE, 9);
      w.run(RELOAD, 1);
      w.run(NONE, 300);
      expect(w.stages()[2]).toEqual(['mag_in', 10 + 85]);
    }
  });

  it('counts the ammunition with the magazine', () => {
    const w = rig();
    w.run(FIRE, 13); // 3 shots
    expect(w.state.ammo).toBe(27);
    w.run(RELOAD, 1);
    const seen = new Map<string, number>([[w.state.reloadStage ?? 'none', w.state.ammo]]);
    w.run(NONE, 120, () => seen.set(w.state.reloadStage ?? 'none', w.state.ammo));
    expect([...seen]).toEqual([
      ['start', 27],
      ['mag_out', 0],
      ['mag_in', 30],
      ['charge', 30],
    ]);
    const ammo = w.log.flatMap((l) => (l.event.type === 'reload' ? [l.event.ammo] : []));
    expect(ammo).toEqual([27, 0, 30, 30]);
  });

  it('emits all stages in order when one step straddles them or the times are equal', () => {
    const order = ['start', 'mag_out', 'mag_in', 'charge', 'ready'];
    const long = rig();
    long.run(FIRE, 1);
    long.run(RELOAD, 1);
    long.run(NONE, 1, undefined, STILL, 10);
    expect(long.stages().map(([stage]) => stage)).toEqual(order);

    const equal = rig({ ...TIMINGS, reloadMagOut: 1, reloadMagIn: 1, reloadCharge: 1, reloadDuration: 1 });
    equal.run(FIRE, 1);
    equal.run(RELOAD, 100);
    expect(equal.stages().map(([stage]) => stage)).toEqual(order);

    // Events after the end of the clip are pulled forward instead of hanging the weapon.
    const late = rig({ ...TIMINGS, reloadCharge: 9 });
    late.run(FIRE, 1);
    late.run(RELOAD, 200);
    expect(late.stages().map(([stage]) => stage)).toEqual(order);
  });

  it('is refused with a full magazine and needs a new key press', () => {
    const w = rig();
    w.run(RELOAD, 10);
    expect(w.stages()).toEqual([]);
    w.run({ ...RELOAD, fire: true }, 1); // key still held from before
    expect(w.stages()).toEqual([]);
    w.run(NONE, 1);
    w.run(RELOAD, 300);
    expect(w.stages().filter(([stage]) => stage === 'start')).toHaveLength(1);
  });

  it('ignores the trigger, then resumes automatic fire if it is still held', () => {
    const w = rig();
    w.run(FIRE, 7); // 2 shots
    w.run({ ...FIRE, reload: true }, 1);
    const shots = w.count('shot');
    w.run(FIRE, 300);
    const ready = w.stages().find(([stage]) => stage === 'ready')?.[1] ?? -1;
    const start = w.stages()[0][1];
    const duringReload = w.log.filter((l) => l.event.type === 'shot' && l.step >= start && l.step <= ready);
    expect(duringReload).toEqual([]);
    expect(w.log.find((l) => l.event.type === 'shot' && l.step > ready)?.step).toBe(ready + 1);
    expect(w.count('shot')).toBeGreaterThan(shots);
    // A semi-automatic rifle waits for a new press.
    const semi = rig({ ...TIMINGS, automatic: false });
    semi.run(FIRE, 1);
    semi.run({ ...FIRE, reload: true }, 1);
    semi.run(FIRE, 300);
    expect(semi.count('shot')).toBe(1);
  });
});

describe('recoil', () => {
  it('kicks up on every shot and recovers', () => {
    const w = rig();
    w.run(FIRE, 1);
    expect(w.state.recoilPitch).toBeCloseTo(0.014, 6);
    expect(Math.abs(w.state.recoilYaw)).toBeLessThanOrEqual(0.006);
    expect(w.state.recoilYaw).not.toBe(0);
    let last = w.state.recoilPitch;
    w.run(NONE, 21, () => {
      expect(w.state.recoilPitch).toBeLessThan(last);
      last = w.state.recoilPitch;
    });
    expect(w.state.recoilPitch).toBeGreaterThan(0);
    expect(w.state.recoilPitch).toBeLessThan(0.014 * 0.15);
    w.run(NONE, 240);
    expect(w.state.recoilPitch).toBe(0);
    expect(w.state.recoilYaw).toBe(0);
  });

  it('climbs during a burst and then levels off', () => {
    const w = rig(ENDLESS);
    const peaks: number[] = [];
    w.run(FIRE, 180, () => {
      if (w.state.cooldown > 0.099) peaks.push(w.state.recoilPitch);
    });
    expect(peaks.length).toBeGreaterThan(20);
    expect(peaks[3]).toBeGreaterThan(peaks[0] * 1.8);
    expect(Math.abs(peaks[25] - peaks[15])).toBeLessThan(0.002);
    expect(Math.max(...peaks)).toBeLessThan(0.07);
  });

  it('is weaker while aiming', () => {
    const w = rig();
    w.run({ ...FIRE, ads: true }, 1);
    expect(w.state.recoilPitch).toBeCloseTo(0.014 * 0.7, 6);
  });

  it('drifts to one side within a burst instead of averaging out', () => {
    let leaning = 0;
    for (let seed = 0; seed < 40; seed += 1) {
      const w = rig(ENDLESS, seed);
      let sum = 0;
      let magnitude = 0;
      w.run(FIRE, 36, () => {
        sum += w.state.recoilYaw;
        magnitude += Math.abs(w.state.recoilYaw);
      });
      if (Math.abs(sum) > 0.8 * magnitude) leaning += 1;
    }
    expect(leaning).toBeGreaterThan(28);
  });

  it('counts the burst and resets it 0.15 s after the trigger is released', () => {
    const w = rig();
    w.run(FIRE, 13);
    expect(w.state.burst).toBe(3);
    w.run(NONE, 8);
    expect(w.state.burst).toBe(3);
    w.run(NONE, 1);
    expect(w.state.burst).toBe(0);
  });
});

describe('spread', () => {
  const HIP = WEAPON_TUNING.spreadHip;

  it('adds up by stance', () => {
    const run: ShooterInfo = { speed: 6.8, grounded: true };
    expect(spreadRadius(0, false, STILL)).toBeCloseTo(0.006, 12);
    expect(spreadRadius(0, true, STILL)).toBeCloseTo(0.0012, 12);
    expect(spreadRadius(0, false, run)).toBeCloseTo(HIP + 0.012, 12);
    expect(spreadRadius(0, false, { speed: 3.4, grounded: true })).toBeCloseTo(HIP + 0.006, 12);
    expect(spreadRadius(0, false, { speed: 0, grounded: false })).toBeCloseTo(HIP + 0.02, 12);
    expect(spreadRadius(8, false, STILL)).toBeGreaterThan(spreadRadius(4, false, STILL));
    expect(spreadRadius(20, false, STILL)).toBe(spreadRadius(8, false, STILL));
    expect(spreadRadius(8, true, STILL)).toBe(spreadRadius(0, true, STILL));
    // Aiming keeps most of its accuracy on the move, but not in the air.
    const walk: ShooterInfo = { speed: 4.3, grounded: true };
    expect(spreadRadius(0, true, walk)).toBeCloseTo(0.0012 + 0.012 * (4.3 / 6.8) * 0.3, 12);
    expect(spreadRadius(0, true, { speed: 0, grounded: false })).toBeCloseTo(0.0012 + 0.02, 12);
    expect(spreadRadius(0, false, { speed: NaN, grounded: true })).toBe(HIP);
  });

  it('fills the disc evenly and never leaves it', () => {
    const w = rig(ENDLESS);
    w.run((i) => (i % 16 === 0 ? FIRE : NONE), 16 * 4000); // single shots, burst always reset
    const radii = w.log.flatMap((l) =>
      l.event.type === 'shot' ? [Math.hypot(l.event.spreadYaw, l.event.spreadPitch)] : [],
    );
    expect(radii).toHaveLength(4000);
    expect(Math.max(...radii)).toBeLessThanOrEqual(HIP);
    expect(Math.max(...radii)).toBeGreaterThan(HIP * 0.98);
    // Half of the area lies inside r / sqrt(2).
    const inner = radii.filter((r) => r < HIP * Math.SQRT1_2).length;
    expect(Math.abs(inner / 4000 - 0.5)).toBeLessThan(0.03);
  });
});

describe('determinism and robustness', () => {
  const script = (i: number): WeaponInput => ({
    fire: i % 50 < 33,
    reload: i % 170 === 0,
    ads: i % 90 < 30,
  });

  it('gives the same shots for the same seed and other shots for another', () => {
    const [a, b, c] = [rig(TIMINGS, 5), rig(TIMINGS, 5), rig(TIMINGS, 6)];
    for (const w of [a, b, c]) w.run(script, 2000);
    expect(a.log).toEqual(b.log);
    expect(a.state).toEqual(b.state);
    expect(a.log).not.toEqual(c.log);
  });

  it('keeps its invariants for random input and any dt', () => {
    const rng = createRng(12);
    const w = rig();
    for (let i = 0; i < 5000; i += 1) {
      const dt = [DT, 0, 0.001, 0.5, 3, NaN, -1][Math.floor(rng.next() * 7)];
      const input = { fire: rng.next() < 0.6, reload: rng.next() < 0.05, ads: rng.next() < 0.5 };
      const before = w.log.length;
      const wasReloading = w.state.phase === 'reloading';
      w.run(input, 1, undefined, { speed: 3, grounded: true }, dt);
      const { ammo, cooldown, recoilPitch, recoilYaw, phaseTime } = w.state;
      expect(ammo >= 0 && ammo <= 30 && Number.isInteger(ammo)).toBe(true);
      expect([cooldown, recoilPitch, recoilYaw, phaseTime].every(Number.isFinite)).toBe(true);
      if (wasReloading) expect(w.log.slice(before).some((l) => l.event.type === 'shot')).toBe(false);
    }
    expect(w.count('shot')).toBeGreaterThan(500);
  });
});
