/**
 * Which game event makes which sound. Pure: events in, a list of sound requests out; the engine
 * plays them. This is the only place that knows both the game's events and the sound names.
 */
import type { GameEvents, ReloadStage, SurfaceKind, Vec3Like } from '../core/contracts';
import type { SoundName } from './sounds';

export interface SoundRequest {
  sound: SoundName;
  /** 0..1, see `SoundParams`. */
  intensity: number;
  foot: 0 | 1;
  /** See `SoundParams`. */
  size?: number;
  /** Extra seconds to wait, on top of the time the sound travels. */
  delay: number;
  /** World position; null means "at the player" (no direction, no distance). */
  at: Vec3Like | null;
}

/** What the mapping needs to know about the moment. */
export interface Situation {
  /** Simulated seconds. */
  readonly time: number;
  /** Horizontal speed of the player in m/s. */
  readonly playerSpeed: number;
  /** Water depth at the player's feet in metres. */
  readonly waterDepth: number;
  /** Uniform in 0..1. */
  random(): number;
}

type Handler<K extends keyof GameEvents> = (payload: GameEvents[K], now: Situation) => SoundRequest[];

const WALK_SPEED = 4.3;
const SPRINT_SPEED = 6.8;
/** A landing this fast (m/s) is as loud as it gets: a fall of about 2.5 m. */
const HARD_LANDING = 10.5;
const RICOCHET_CHANCE = 0.25;
/** From the hit until a knock-down plate reaches its stop. */
const PLATE_FALL_TIME = 0.4;
/** A plate that has just fallen lies on the ground; hits within this time do not drop it again. */
const PLATE_DOWN_TIME = 4;

const clamp01 = (value: number) => Math.min(Math.max(value, 0), 1);

function request(sound: SoundName, more: Partial<SoundRequest> = {}): SoundRequest {
  return { sound, intensity: 1, foot: 0, delay: 0, at: null, ...more };
}

/** A copy: event payloads may be scratch objects that the sender uses again. */
const place = ({ x, y, z }: Vec3Like): Vec3Like => ({ x, y, z });

const STEPS: Partial<Record<SurfaceKind, SoundName>> = {
  grass: 'step.grass',
  foliage: 'step.grass',
  dirt: 'step.dirt',
  rock: 'step.rock',
  metal: 'step.rock',
  sand: 'step.sand',
  wood: 'step.wood',
  water: 'step.wade',
};

const IMPACTS: Partial<Record<SurfaceKind, SoundName>> = {
  wood: 'impact.wood',
  rock: 'impact.rock',
  dirt: 'impact.dirt',
  grass: 'impact.dirt',
  sand: 'impact.dirt',
  water: 'impact.water',
  foliage: 'impact.foliage',
  metal: 'impact.metal',
};

const CASINGS: Partial<Record<SurfaceKind, SoundName>> = {
  rock: 'casing.hard',
  wood: 'casing.hard',
  metal: 'casing.hard',
  water: 'casing.water',
};

/** Unknown surfaces sound like soil. */
export const stepSound = (surface: string, wading: boolean): SoundName =>
  wading ? 'step.wade' : (STEPS[surface as SurfaceKind] ?? 'step.dirt');
export const impactSound = (surface: string): SoundName => IMPACTS[surface as SurfaceKind] ?? 'impact.dirt';
export const casingSound = (surface: string): SoundName => CASINGS[surface as SurfaceKind] ?? 'casing.soft';

const RELOAD: Readonly<Record<ReloadStage, SoundName>> = {
  start: 'reload.start',
  mag_out: 'reload.mag_out',
  mag_in: 'reload.mag_in',
  charge: 'reload.charge',
  ready: 'reload.ready',
};

/** Moments of the clips that have no event of their own. A clip or a name that is not here is silent. */
const RELOAD_CUES: Readonly<Record<string, SoundName>> = {
  mag_touch: 'reload.mag_touch',
  handle_pull: 'reload.handle_pull',
  handle_back: 'reload.handle_back',
  bolt_home: 'reload.bolt_home',
};
const CUES: Readonly<Record<string, Readonly<Record<string, SoundName>>>> = {
  reload: RELOAD_CUES,
  draw: { shoulder: 'draw.shoulder' },
  inspect: { ...RELOAD_CUES, charge: 'reload.bolt_home', selector: 'selector', selector_back: 'selector' },
};
/** Looking at the rifle is unhurried: everything is done gently. */
const INSPECT_FORCE = 0.5;

/** With finer cues around it, a stage sounds only of its own moment; without them, of all of it. */
function reloadSound(stage: ReloadStage, cues: readonly string[]): SoundName | undefined {
  if (stage === 'charge' && cues.includes('bolt_home')) return 'reload.release';
  if (stage === 'mag_in' && cues.includes('mag_touch')) return 'reload.seat';
  return RELOAD[stage];
}

/** Ground that answers a landing with a sound of its own; soil is in the landing sound already. */
const HARD_GROUND: ReadonlySet<string> = new Set<SurfaceKind>(['wood', 'rock', 'metal']);

/** Footsteps: 0.45 when creeping, 0.7 at walking speed, 1 at a sprint. */
export function stepIntensity(speed: number): number {
  if (speed <= WALK_SPEED) return 0.45 + 0.25 * clamp01(speed / WALK_SPEED);
  return 0.7 + 0.3 * clamp01((speed - WALK_SPEED) / (SPRINT_SPEED - WALK_SPEED));
}

export type SoundEventName =
  | 'weapon:shot'
  | 'weapon:dryfire'
  | 'weapon:reload'
  | 'weapon:draw'
  | 'weapon:firemode'
  | 'weapon:cue'
  | 'weapon:casing'
  | 'weapon:magazine'
  | 'target:hit'
  | 'player:footstep'
  | 'player:jump'
  | 'player:land'
  | 'state';

export type SoundHandlers = { readonly [K in SoundEventName]: Handler<K> };

/** A new set of handlers; it remembers which plates are down. */
export function createSoundHandlers(): SoundHandlers {
  const plateFell = new Map<string, number>();

  return {
    'weapon:shot': ({ hit, targetId }, { random }) => {
      const sounds = [request('shot')];
      // A struck target answers through 'target:hit'.
      if (!hit || targetId !== null) return sounds;
      const surface = hit.kind === 'water' ? 'water' : hit.surface;
      const at = place(hit.point);
      sounds.push(request(impactSound(surface), { at }));
      if (surface === 'rock' && random() < RICOCHET_CHANCE) {
        sounds.push(request('ricochet', { at, delay: 0.015 }));
      }
      return sounds;
    },
    'weapon:dryfire': () => [request('dryfire')],
    'weapon:reload': ({ stage, cues = [] }) => {
      const sound = reloadSound(stage, cues);
      return sound ? [request(sound)] : [];
    },
    'weapon:draw': () => [request('draw')],
    'weapon:firemode': () => [request('firemode')],
    'weapon:cue': ({ clip, name, cues = [] }) => {
      const sound = CUES[clip]?.[name];
      // In 'inspect' the older 'charge' means "bolt closed", the same as the newer 'bolt_home'.
      if (!sound || (clip === 'inspect' && name === 'charge' && cues.includes('bolt_home'))) return [];
      return [request(sound, { intensity: clip === 'inspect' ? INSPECT_FORCE : 1 })];
    },
    'weapon:magazine': ({ point, surface }) => [
      request(surface === 'water' ? 'magazine.water' : 'magazine.drop', {
        at: place(point),
        intensity: HARD_GROUND.has(surface) ? 1 : 0.5,
      }),
    ],
    'weapon:casing': ({ point, surface }) => [request(casingSound(surface), { at: place(point) })],
    'target:hit': ({ id, kind, point, energy, scale = 1 }, { time }) => {
      const at = place(point);
      const intensity = clamp01(energy);
      if (kind === 'spinner') return [request('target.spinner', { at, intensity })];
      if (kind !== 'plate') return [request('target.gong', { at, intensity, size: scale })];
      const sounds = [request('target.plate', { at, intensity })];
      const last = plateFell.get(id);
      if (last === undefined || time < last || time - last > PLATE_DOWN_TIME) {
        plateFell.set(id, time);
        sounds.push(request('target.plate_fall', { at, delay: PLATE_FALL_TIME }));
      }
      return sounds;
    },
    'player:footstep': ({ surface, wading, foot }, { playerSpeed }) => [
      request(stepSound(surface, wading), { foot, intensity: stepIntensity(playerSpeed) }),
    ],
    'player:jump': () => [request('jump')],
    'player:land': ({ speed, surface }, { waterDepth }) => {
      const intensity = clamp01(speed / HARD_LANDING);
      const sounds = [request('land', { intensity })];
      if (waterDepth > 0.05) sounds.push(request('splash', { intensity }));
      else if (surface && HARD_GROUND.has(surface)) {
        sounds.push(request(stepSound(surface, false), { intensity: 0.5 + 0.5 * intensity }));
      }
      return sounds;
    },
    state: ({ from, to }) => (from === 'ready' && to === 'playing' ? [request('ui.start')] : []),
  };
}
