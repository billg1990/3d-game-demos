/** Which event makes which sound, voice limits, variations, distances, river, birds. */
import { describe, expect, it } from 'vitest';
import type { GameEvents, RayHit, SurfaceKind } from '../core/contracts';
import { createRng } from '../sim';
import { BirdClock } from './ambience';
import {
  casingSound,
  createSoundHandlers,
  impactSound,
  type Situation,
  type SoundEventName,
  stepIntensity,
  stepSound,
} from './mapping';
import { SOUND_NAMES, SOUNDS } from './sounds';
import {
  airCutoff,
  distanceGain,
  gust,
  nearestRiverPoint,
  riverGain,
  riverSurround,
  steadyStart,
  travelTime,
} from './space';
import { createVariationSource } from './variation';
import { VOICE_LIMITS, VoicePool } from './voices';

const SURFACES: SurfaceKind[] = ['grass', 'dirt', 'rock', 'sand', 'wood', 'foliage', 'water', 'metal'];
const POINT = { x: 1, y: 2, z: 3 };

const situation = (more: Partial<Situation> = {}): Situation => ({
  time: 10,
  playerSpeed: 4.3,
  waterDepth: 0,
  random: () => 0.9,
  ...more,
});

const hit = (surface: SurfaceKind, kind: RayHit['kind'] = 'collider'): RayHit => ({
  distance: 5,
  point: POINT,
  normal: { x: 0, y: 1, z: 0 },
  surface,
  kind,
  colliderIndex: 0,
});

const shot = (more: Partial<GameEvents['weapon:shot']> = {}): GameEvents['weapon:shot'] => ({
  origin: POINT,
  direction: POINT,
  hit: null,
  targetId: null,
  ammo: 29,
  ...more,
});

/** Reload events of a rifle whose file names the finer moments. */
const FINE = ['mag_out', 'mag_touch', 'mag_in', 'handle_pull', 'handle_back', 'charge', 'bolt_home', 'ready'];

/** One valid payload per event the brief asks a sound for. */
const EXAMPLES: { [K in SoundEventName]: GameEvents[K] } = {
  'weapon:shot': shot(),
  'weapon:dryfire': {},
  'weapon:reload': { stage: 'mag_in', ammo: 0 },
  'weapon:draw': {},
  'weapon:firemode': { automatic: true },
  'weapon:cue': { clip: 'reload', name: 'bolt_home' },
  'weapon:casing': { point: POINT, surface: 'rock' },
  'weapon:magazine': { point: POINT, surface: 'grass' },
  'target:hit': { id: 'target_0', kind: 'gong', point: POINT, energy: 1 },
  'player:footstep': { surface: 'grass', wading: false, foot: 0 },
  'player:jump': {},
  'player:land': { speed: 6 },
  state: { from: 'ready', to: 'playing' },
};

describe('event to sound', () => {
  it('every listed event has a handler that names existing sounds', () => {
    const handlers = createSoundHandlers();
    expect(Object.keys(handlers).sort()).toEqual(Object.keys(EXAMPLES).sort());
    for (const name of Object.keys(EXAMPLES) as SoundEventName[]) {
      const requests = handlers[name](EXAMPLES[name] as never, situation());
      expect(requests.length, name).toBeGreaterThan(0);
      for (const { sound } of requests) expect(SOUND_NAMES).toContain(sound);
    }
  });

  it('every sound is reachable from some event or the bird clock', () => {
    const heard = new Set<string>(SOUND_NAMES.filter((name) => name.startsWith('bird')));
    const h = createSoundHandlers();
    const now = situation({ random: () => 0, waterDepth: 1 });
    const collect = (requests: Array<{ sound: string }>) => requests.forEach(({ sound }) => heard.add(sound));
    for (const surface of SURFACES) {
      collect(h['weapon:shot'](shot({ hit: hit(surface) }), now));
      collect(h['weapon:casing']({ point: POINT, surface }, now));
      collect(h['weapon:magazine']({ point: POINT, surface }, now));
      collect(h['player:footstep']({ surface, wading: false, foot: 1 }, now));
    }
    for (const stage of ['start', 'mag_out', 'mag_in', 'charge', 'ready'] as const) {
      collect(h['weapon:reload']({ stage, ammo: 0 }, now));
      collect(h['weapon:reload']({ stage, ammo: 0, cues: FINE }, now));
    }
    for (const name of FINE) collect(h['weapon:cue']({ clip: 'reload', name, cues: FINE }, now));
    collect(h['weapon:cue']({ clip: 'draw', name: 'shoulder' }, now));
    collect(h['weapon:cue']({ clip: 'inspect', name: 'selector' }, now));
    for (const kind of ['gong', 'plate', 'spinner']) {
      collect(h['target:hit']({ id: kind, kind, point: POINT, energy: 1 }, now));
    }
    for (const name of ['weapon:dryfire', 'weapon:draw', 'player:jump'] as const) collect(h[name]({}, now));
    collect(h['weapon:firemode']({ automatic: false }, now));
    collect(h['player:land']({ speed: 5 }, now));
    collect(h.state({ from: 'ready', to: 'playing' }, now));
    expect([...heard].sort()).toEqual([...SOUND_NAMES].sort());
  });

  it('finer cues share out the reload; without them it sounds as it always did', () => {
    const h = createSoundHandlers();
    const reload = (events: readonly string[], cues?: readonly string[]) =>
      ['start', ...events].flatMap((name) => {
        const cue = name === 'start' ? [] : h['weapon:cue']({ clip: 'reload', name, cues }, situation());
        const stage = (['start', 'mag_out', 'mag_in', 'charge', 'ready'] as const).find((s) => s === name);
        const own = stage ? h['weapon:reload']({ stage, ammo: 0, cues }, situation()) : [];
        return [...own, ...cue].map(({ sound }) => sound.replace('reload.', ''));
      });
    const coarse = ['mag_out', 'mag_in', 'charge', 'ready'];
    expect(reload(coarse)).toEqual(['start', ...coarse]);
    expect(reload(coarse, coarse)).toEqual(['start', ...coarse]);
    expect(reload(FINE, FINE)).toEqual([
      'start',
      'mag_out',
      'mag_touch',
      'seat',
      'handle_pull',
      'handle_back',
      'release',
      'bolt_home',
      'ready',
    ]);
  });

  it('inspecting is quiet, closes the bolt once, and unknown cues are silent', () => {
    const h = createSoundHandlers();
    const cue = (name: string, cues: string[] = []) =>
      h['weapon:cue']({ clip: 'inspect', name, cues }, situation()).map(({ sound }) => sound);
    expect(cue('charge')).toEqual(['reload.bolt_home']);
    expect(cue('charge', ['charge', 'bolt_home'])).toEqual([]);
    expect(cue('bolt_home', ['charge', 'bolt_home'])).toEqual(['reload.bolt_home']);
    expect(cue('juggle')).toEqual([]);
    expect(h['weapon:cue']({ clip: 'dance', name: 'bolt_home' }, situation())).toEqual([]);
    const [quiet] = h['weapon:cue']({ clip: 'inspect', name: 'handle_back' }, situation());
    expect(quiet!.intensity).toBeLessThan(0.7);
  });

  it('a landing answers with the ground, when it is known', () => {
    const land = (surface?: SurfaceKind, waterDepth = 0) => {
      const h = createSoundHandlers();
      return h['player:land']({ speed: 6, surface }, situation({ waterDepth })).map(({ sound }) => sound);
    };
    expect(land()).toEqual(['land']);
    expect(land('grass')).toEqual(['land']);
    expect(land('wood')).toEqual(['land', 'step.wood']);
    expect(land('rock')).toEqual(['land', 'step.rock']);
    expect(land('rock', 0.4)).toEqual(['land', 'splash']);
  });

  it('unknown surfaces fall back to soil', () => {
    expect(stepSound('lava', false)).toBe('step.dirt');
    expect(impactSound('lava')).toBe('impact.dirt');
    expect(casingSound('lava')).toBe('casing.soft');
    expect(stepSound('rock', true)).toBe('step.wade');
  });

  it('impacts sit at the hit point; targets answer through their own event', () => {
    const h = createSoundHandlers();
    const [, impact, more] = h['weapon:shot'](shot({ hit: hit('wood') }), situation());
    expect(impact).toMatchObject({ sound: 'impact.wood', at: POINT });
    expect(impact!.at).not.toBe(POINT); // a copy, because payloads may be reused
    expect(more).toBeUndefined();
    expect(h['weapon:shot'](shot({ hit: hit('metal'), targetId: 'target_1' }), situation())).toHaveLength(1);
    const wet = h['weapon:shot'](shot({ hit: hit('sand', 'water') }), situation());
    expect(wet[1]).toMatchObject({ sound: 'impact.water' });
  });

  it('a larger gong tells its size to the sound', () => {
    const h = createSoundHandlers();
    const gong = { id: 'a', kind: 'gong', point: POINT, energy: 1 };
    expect(h['target:hit']({ ...gong, scale: 1.7 }, situation())).toMatchObject([
      { sound: 'target.gong', size: 1.7 },
    ]);
    expect(h['target:hit'](gong, situation())).toMatchObject([{ sound: 'target.gong', size: 1 }]);
  });

  it('about one stone hit in four ricochets', () => {
    const h = createSoundHandlers();
    const rng = createRng(3);
    let count = 0;
    for (let i = 0; i < 1000; i++) {
      const sounds = h['weapon:shot'](shot({ hit: hit('rock') }), situation({ random: () => rng.next() }));
      if (sounds.some(({ sound }) => sound === 'ricochet')) count++;
    }
    expect(count).toBeGreaterThan(200);
    expect(count).toBeLessThan(300);
  });

  it('a plate falls once, and again after it has stood up', () => {
    const h = createSoundHandlers();
    const plate = (id: string, time: number) =>
      h['target:hit']({ id, kind: 'plate', point: POINT, energy: 1 }, situation({ time })).map(
        ({ sound, delay }) => [sound, delay],
      );
    expect(plate('a', 1)).toEqual([
      ['target.plate', 0],
      ['target.plate_fall', 0.4],
    ]);
    expect(plate('a', 1.1)).toEqual([['target.plate', 0]]);
    expect(plate('b', 1.2)).toHaveLength(2);
    expect(plate('a', 7)).toHaveLength(2);
  });

  it('steps and landings follow speed; landing in water splashes', () => {
    const h = createSoundHandlers();
    expect(stepIntensity(6.8)).toBeCloseTo(1);
    expect(stepIntensity(4.3)).toBeCloseTo(0.7);
    expect(stepIntensity(2)).toBeLessThan(0.7);
    const soft = h['player:land']({ speed: 3 }, situation());
    const hard = h['player:land']({ speed: 30 }, situation({ waterDepth: 0.4 }));
    expect(soft).toHaveLength(1);
    expect(hard.map(({ sound }) => sound)).toEqual(['land', 'splash']);
    expect(hard[0]!.intensity).toBe(1);
    expect(soft[0]!.intensity).toBeLessThan(0.4);
  });

  it('resuming from pause makes no start sound', () => {
    expect(createSoundHandlers().state({ from: 'paused', to: 'playing' }, situation())).toEqual([]);
  });
});

describe('voices', () => {
  it('takes the place of the oldest when a category is full', () => {
    const pool = new VoicePool<number>({ ...VOICE_LIMITS, shot: 2 });
    expect(pool.add('shot', 1)).toBeNull();
    expect(pool.add('shot', 2)).toBeNull();
    expect(pool.add('impact', 9)).toBeNull();
    expect(pool.add('shot', 3)).toBe(1);
    expect(pool.counts()).toEqual({ shot: 2, impact: 1 });
    pool.remove('shot', 1); // already gone
    pool.remove('shot', 2);
    expect(pool.count('shot')).toBe(1);
    expect(pool.add('shot', 4)).toBeNull();
    expect(pool.total()).toBe(3);
  });

  it('every sound belongs to a limited category', () => {
    for (const name of SOUND_NAMES) expect(VOICE_LIMITS[SOUNDS[name].category]).toBeGreaterThan(0);
  });
});

describe('variations', () => {
  it('never repeats a variant directly and stays close to the original', () => {
    const source = createVariationSource(createRng(1));
    let last = -1;
    const seen = new Set<number>();
    for (let i = 0; i < 200; i++) {
      const { index, pitch, tone, timing, level } = source.next('shot');
      expect(index).not.toBe(last);
      last = index;
      seen.add(index);
      for (const factor of [pitch, tone, timing, level]) expect(Math.abs(factor - 1)).toBeLessThan(0.2);
    }
    expect(seen.size).toBe(3);
  });
});

describe('space', () => {
  const path = [
    { x: 0, z: 0, halfWidth: 2 },
    { x: 100, z: 0, halfWidth: 4 },
  ];
  const at = (x: number, z: number) => {
    const out = { x: 0, z: 0, distance: 0 };
    expect(nearestRiverPoint(path, x, z, out)).toBe(true);
    return out;
  };

  it('finds the nearest point of the river and the distance to its bank', () => {
    expect(at(50, 10)).toEqual({ x: 50, z: 0, distance: 7 });
    expect(at(-6, 8)).toEqual({ x: 0, z: 0, distance: 8 });
    expect(at(100, 1).distance).toBe(0);
    expect(nearestRiverPoint([], 0, 0, { x: 0, z: 0, distance: 0 })).toBe(false);
    const single = { x: 0, z: 0, distance: 0 };
    nearestRiverPoint([{ x: 3, z: 4, halfWidth: 1 }], 0, 0, single);
    expect(single).toEqual({ x: 3, z: 4, distance: 4 });
  });

  it('things get quieter, duller and later with distance', () => {
    expect(distanceGain(1, 8, 0.6)).toBe(1);
    expect(distanceGain(60, 8, 0.6)).toBeGreaterThan(0.15); // a gong at 60 m stays audible
    expect(airCutoff(60)).toBeLessThan(airCutoff(5));
    expect(travelTime(343)).toBe(1);
    expect(riverGain(0)).toBe(1);
    expect(riverGain(10)).toBeLessThan(riverGain(3));
    expect(riverGain(80)).toBe(0);
    expect([riverSurround(0), riverSurround(20)]).toEqual([1, 0]);
    for (let t = 0; t < 100; t += 0.5) {
      expect(gust(t)).toBeGreaterThanOrEqual(0);
      expect(gust(t)).toBeLessThanOrEqual(1);
    }
  });

  it('evens out the shots of a burst without delaying them noticeably', () => {
    expect(steadyStart(null, 5, 1)).toBe(1);
    // 0.1 s of simulation, but the frame came 6 ms early.
    expect(steadyStart({ audio: 1, sim: 5 }, 5.1, 1.094)).toBeCloseTo(1.1);
    // The frame came late: play at once.
    expect(steadyStart({ audio: 1, sim: 5 }, 5.1, 1.13)).toBe(1.13);
    // Never more than 20 ms ahead.
    expect(steadyStart({ audio: 1, sim: 5 }, 5.1, 1.02)).toBeCloseTo(1.04);
    // Separate shots and a restarted clock are not a burst.
    expect(steadyStart({ audio: 1, sim: 5 }, 7, 1.5)).toBe(1.5);
    expect(steadyStart({ audio: 1, sim: 5 }, 0, 1.5)).toBe(1.5);
  });
});

describe('birds', () => {
  it('sing every 4 to 15 seconds from somewhere around the player', () => {
    const clock = new BirdClock(createRng(2));
    const ear = { x: 10, y: 2, z: -5 };
    const times: number[] = [];
    for (let t = 0; t < 300; t += 0.1) {
      const call = clock.advance(0.1, ear);
      if (!call) continue;
      times.push(t);
      expect(SOUND_NAMES).toContain(call.sound);
      const distance = Math.hypot(call.at.x - ear.x, call.at.z - ear.z);
      expect(distance).toBeGreaterThan(13.9);
      expect(distance).toBeLessThan(45.1);
    }
    expect(times.length).toBeGreaterThan(18);
    for (let i = 1; i < times.length; i++) {
      expect(times[i]! - times[i - 1]!).toBeGreaterThan(3.8);
      expect(times[i]! - times[i - 1]!).toBeLessThan(15.3);
    }
  });
});
