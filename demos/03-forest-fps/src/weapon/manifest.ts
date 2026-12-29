/**
 * Reads `rifle.meta.json` (the art team's description of the rifle) into the shape the game uses.
 * Pure: takes parsed JSON, checks every field it needs, and says exactly what is wrong.
 */
import type { WeaponManifest, WeaponTimings } from '../core/contracts';

/** The contract's manifest plus what only the weapon system needs. */
export interface RifleManifest extends WeaponManifest {
  readonly name: string;
  readonly roundsPerMinute: number;
  /** Raising the rifle at the start of play; `ready` = it can fire. Null when there is no such clip. */
  readonly draw: { readonly clip: string; readonly duration: number; readonly ready: number } | null;
  readonly inspect: { readonly clip: string; readonly duration: number } | null;
  /** Every event of every clip, earliest first, under the names of the file. */
  readonly cues: CueSheet;
  /** Lengths the file states for all its clips, in seconds; the clips in the model should agree. */
  readonly statedDurations: Readonly<Record<string, number>>;
  /** Optional separate files, asset-relative URLs. */
  readonly extras: {
    readonly casing: string | null;
    readonly spareMagazine: { readonly url: string; readonly roundNode: string | null } | null;
    readonly muzzleFlash: FlashSheet | null;
  };
}

export type CueSheet = Readonly<
  Record<string, ReadonlyArray<{ readonly name: string; readonly time: number }>>
>;

/** A picture with two columns of square cells: the flame seen along the barrel, and from the side. */
export interface FlashSheet {
  readonly url: string;
  /** Variants, one per row. Null: as many as fit, since the cells are square. */
  readonly rows: number | null;
  /** Metres covered by one cell, or null for the game's own choice. */
  readonly front: number | null;
  readonly length: number | null;
  readonly width: number | null;
  /** Where the muzzle lies in the side view: share of the cell's width from its left edge. */
  readonly muzzleAt: number;
}

export const RIFLE_FOLDER = 'weapons/';
export const RIFLE_META_URL = `${RIFLE_FOLDER}rifle.meta.json`;

/** Used when the metadata is missing or broken, together with the box rifle built in code. */
export const FALLBACK_MANIFEST: RifleManifest = {
  name: 'box rifle',
  modelUrl: null,
  nodes: {
    root: 'rifle',
    body: 'body',
    magazine: 'magazine',
    bolt: 'bolt',
    chargingHandle: 'charging_handle',
    trigger: 'trigger',
    muzzle: 'muzzle',
    eject: 'eject',
    aim: 'aim',
  },
  clips: { idle: 'idle', fire: 'fire', reload: 'reload' },
  magazineCapacity: 30,
  roundsPerMinute: 600,
  clipDurations: { idle: 4, fire: 0.2, reload: 2.4 },
  fireEvents: { shot: 0, eject: 0.03 },
  reloadEvents: { magOut: 0.4, magIn: 1.4, charge: 1.9, ready: 2.2 },
  draw: null,
  inspect: null,
  cues: {
    fire: [
      { name: 'shot', time: 0 },
      { name: 'eject', time: 0.03 },
    ],
    reload: [
      { name: 'mag_out', time: 0.4 },
      { name: 'mag_in', time: 1.4 },
      { name: 'charge', time: 1.9 },
      { name: 'ready', time: 2.2 },
    ],
  },
  statedDurations: {},
  extras: { casing: null, spareMagazine: null, muzzleFlash: null },
  placeholder: true,
  ejectDirection: [0.86, 0.43, 0.26],
  view: { hipPosition: [0.09, -0.17, -0.22], hipRotationDeg: [1.5, 4, 0], fovDeg: 50, near: 0.01 },
};

type Json = Record<string, unknown>;

const isObject = (value: unknown): value is Json =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

/** Collects what is wrong instead of stopping at the first problem. */
class Reader {
  readonly problems: string[] = [];

  private bad(path: string, wanted: string, value: unknown): void {
    this.problems.push(
      `${path} must be ${wanted}, got ${value === undefined ? 'nothing' : JSON.stringify(value)}`,
    );
  }

  object(parent: Json, key: string, path: string): Json {
    const value = parent[key];
    if (isObject(value)) return value;
    this.bad(path, 'an object', value);
    return {};
  }

  number(value: unknown, path: string, min: number, max: number): number {
    if (typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max) return value;
    this.bad(path, `a number from ${min} to ${max}`, value);
    return min;
  }

  /** `fallback` for a field that may be left out; a wrong value is still a problem. */
  optionalNumber(value: unknown, path: string, min: number, max: number, fallback: number): number {
    return value === undefined || value === null ? fallback : this.number(value, path, min, max);
  }

  text(value: unknown, path: string): string {
    if (typeof value === 'string' && value !== '') return value;
    this.bad(path, 'a text', value);
    return '';
  }

  triple(value: unknown, path: string, limit: number): readonly [number, number, number] {
    if (
      Array.isArray(value) &&
      value.length === 3 &&
      value.every((n) => typeof n === 'number' && Number.isFinite(n) && Math.abs(n) <= limit)
    ) {
      return [value[0], value[1], value[2]] as [number, number, number];
    }
    this.bad(path, `three numbers within +-${limit}`, value);
    return [0, 0, 0];
  }
}

/** A file named in `extras`: a plain file name, or an object with one. */
function extraFile(value: unknown): string | null {
  const name = isObject(value) ? (value.file ?? value.url) : value;
  return typeof name === 'string' && name !== '' ? `${RIFLE_FOLDER}${name}` : null;
}

const positive = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : null;

function spareMagazine(value: unknown): RifleManifest['extras']['spareMagazine'] {
  const url = extraFile(value);
  if (!url) return null;
  const round = isObject(value) ? value.roundNode : null;
  return { url, roundNode: typeof round === 'string' ? round : null };
}

function flashSheet(value: unknown): FlashSheet | null {
  const url = extraFile(value);
  if (!url) return null;
  const more = isObject(value) ? value : {};
  const rows = positive(more.rows);
  const muzzleAt = positive(more.sideMuzzleU) ?? 0;
  return {
    url,
    rows: rows === null ? null : Math.max(1, Math.round(rows)),
    front: positive(more.frontSizeM),
    length: positive(more.sideLengthM),
    width: positive(more.sideWidthM),
    muzzleAt: muzzleAt < 0.5 ? muzzleAt : 0,
  };
}

/** Everything listed under `events`, whatever its name; entries that are no time are left out. */
function readCues(clips: Json): CueSheet {
  const sheet: Record<string, Array<{ name: string; time: number }>> = {};
  for (const [clip, content] of Object.entries(clips)) {
    if (!isObject(content) || !isObject(content.events)) continue;
    sheet[clip] = Object.entries(content.events)
      .flatMap(([name, time]) =>
        typeof time === 'number' && Number.isFinite(time) && time >= 0 ? [{ name, time }] : [],
      )
      .sort((a, b) => a.time - b.time);
  }
  return sheet;
}

function statedDurations(clips: Json): Record<string, number> {
  const stated: Record<string, number> = {};
  for (const [clip, content] of Object.entries(clips)) {
    const length = isObject(content) ? positive(content.duration) : null;
    if (length !== null) stated[clip] = length;
  }
  return stated;
}

/** Throws an Error that lists every problem when the file cannot be used. */
export function parseRifleMeta(json: unknown): RifleManifest {
  if (!isObject(json)) throw new Error('rifle.meta.json: the file must hold one JSON object');
  const read = new Reader();
  const nodes = read.object(json, 'nodes', 'nodes');
  const clips = read.object(json, 'clips', 'clips');
  const view = read.object(json, 'viewModel', 'viewModel');

  const duration = (name: string): number =>
    read.number(read.object(clips, name, `clips.${name}`).duration, `clips.${name}.duration`, 0.01, 60);
  const eventsOf = (name: string): Json => {
    const clip = clips[name];
    return read.object(isObject(clip) ? clip : {}, 'events', `clips.${name}.events`);
  };
  /** Event times are rounded in the file, so one may lie a hair after the end of its clip. */
  const time = (events: Json, clip: string, event: string, length: number): number =>
    Math.min(read.number(events[event], `clips.${clip}.events.${event}`, 0, length + 0.01), length);

  const clipDurations = { idle: duration('idle'), fire: duration('fire'), reload: duration('reload') };
  const fire = eventsOf('fire');
  const reload = eventsOf('reload');
  const fireEvents = {
    shot: read.optionalNumber(fire.shot, 'clips.fire.events.shot', 0, clipDurations.fire, 0),
    eject: time(fire, 'fire', 'eject', clipDurations.fire),
  };
  const reloadEvents = {
    magOut: time(reload, 'reload', 'mag_out', clipDurations.reload),
    magIn: time(reload, 'reload', 'mag_in', clipDurations.reload),
    charge: time(reload, 'reload', 'charge', clipDurations.reload),
    ready: time(reload, 'reload', 'ready', clipDurations.reload),
  };
  const { magOut, magIn, charge, ready } = reloadEvents;
  if (!(magOut <= magIn && magIn <= charge && charge <= ready)) {
    read.problems.push('clips.reload.events must be in the order mag_out, mag_in, charge, ready');
  }

  let draw: RifleManifest['draw'] = null;
  if (isObject(clips.draw)) {
    const length = duration('draw');
    const events = isObject(clips.draw.events) ? clips.draw.events : {};
    const readyAt = read.optionalNumber(events.ready, 'clips.draw.events.ready', 0, length, length);
    draw = { clip: 'draw', duration: length, ready: readyAt };
  }
  const inspect = isObject(clips.inspect) ? { clip: 'inspect', duration: duration('inspect') } : null;

  const ejectDirection = read.triple(json.ejectDirection, 'ejectDirection', 1000);
  const length = Math.hypot(...ejectDirection);
  if (length < 1e-6) read.problems.push('ejectDirection must not be zero');
  const extras = isObject(json.extras) ? json.extras : {};

  const manifest: RifleManifest = {
    name: typeof json.name === 'string' ? json.name : 'rifle',
    modelUrl: `${RIFLE_FOLDER}rifle.glb`,
    // The names below `root` are fixed by the art contract; the file repeats them only as lists.
    nodes: { ...FALLBACK_MANIFEST.nodes, root: read.text(nodes.root, 'nodes.root') },
    clips: FALLBACK_MANIFEST.clips,
    magazineCapacity: Math.round(read.optionalNumber(json.magazineCapacity, 'magazineCapacity', 1, 1000, 30)),
    roundsPerMinute: read.optionalNumber(json.roundsPerMinute, 'roundsPerMinute', 10, 3000, 600),
    clipDurations,
    fireEvents,
    reloadEvents,
    draw,
    inspect,
    cues: readCues(clips),
    statedDurations: statedDurations(clips),
    extras: {
      casing: extraFile(extras.casing),
      spareMagazine: spareMagazine(extras.spareMagazine),
      muzzleFlash: flashSheet(extras.muzzleFlash),
    },
    placeholder: json.placeholder === true,
    ejectDirection: [ejectDirection[0] / length, ejectDirection[1] / length, ejectDirection[2] / length],
    view: {
      hipPosition: read.triple(view.position, 'viewModel.position', 5),
      hipRotationDeg: read.triple(view.rotationEulerXYZDeg, 'viewModel.rotationEulerXYZDeg', 360),
      fovDeg: read.number(view.fovDeg, 'viewModel.fovDeg', 10, 120),
      near: read.number(view.near, 'viewModel.near', 0.0001, 0.5),
    },
  };
  if (read.problems.length > 0) throw new Error(`rifle.meta.json: ${read.problems.join('; ')}`);
  return manifest;
}

/** What the weapon logic needs to know about this rifle. */
export function timingsFromManifest(manifest: RifleManifest, automatic = true): WeaponTimings {
  const { magOut, magIn, charge, ready } = manifest.reloadEvents;
  return {
    magazineSize: manifest.magazineCapacity,
    fireInterval: 60 / manifest.roundsPerMinute,
    automatic,
    reloadMagOut: magOut,
    reloadMagIn: magIn,
    reloadCharge: charge,
    reloadDuration: ready,
  };
}
