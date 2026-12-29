import { describe, expect, it } from 'vitest';
import { readJson } from '../sim/testing/node-files';
import { FALLBACK_MANIFEST, parseRifleMeta, timingsFromManifest } from './manifest';

type Json = Record<string, unknown>;
const realFile = () => readJson('../../../public/assets/weapons/rifle.meta.json') as Json;

/** A copy of the real file with the value at `path` ("clips.fire.duration") replaced or removed. */
function broken(path: string, value: unknown): Json {
  const copy = structuredClone(realFile());
  const keys = path.split('.');
  let at = copy;
  for (const key of keys.slice(0, -1)) at = at[key] as Json;
  const last = keys.at(-1)!;
  if (value === undefined) delete at[last];
  else at[last] = value;
  return copy;
}

describe('parseRifleMeta', () => {
  it('accepts the file the art team ships, whatever its numbers are', () => {
    const file = realFile();
    const rifle = parseRifleMeta(file);
    const clips = file.clips as Record<string, { duration: number; events: Record<string, number> }>;
    expect(rifle.modelUrl).toBe('weapons/rifle.glb');
    expect(rifle.nodes).toEqual(FALLBACK_MANIFEST.nodes);
    expect(rifle.clipDurations.reload).toBe(clips.reload!.duration);
    expect(rifle.reloadEvents.magIn).toBe(clips.reload!.events.mag_in);
    expect(rifle.fireEvents.eject).toBe(clips.fire!.events.eject);
    expect(rifle.draw?.ready).toBe(clips.draw!.events.ready);
    expect(rifle.inspect?.duration).toBe(clips.inspect!.duration);
    expect(rifle.magazineCapacity).toBe(file.magazineCapacity);
    expect(rifle.view.fovDeg).toBe((file.viewModel as Json).fovDeg);
    expect(Math.hypot(...rifle.ejectDirection)).toBeCloseTo(1, 12);
  });

  it('works without the optional fields', () => {
    const file = realFile();
    for (const key of ['magazineCapacity', 'roundsPerMinute', 'extras', 'name']) delete file[key];
    delete (file.clips as Json).draw;
    delete (file.clips as Json).inspect;
    const rifle = parseRifleMeta(file);
    expect(rifle).toMatchObject({ draw: null, inspect: null, magazineCapacity: 30, roundsPerMinute: 600 });
    expect(rifle.extras).toEqual({ casing: null, spareMagazine: null, muzzleFlash: null });
  });

  it('reads extra files as plain names or objects', () => {
    const extras = { casing: 'casing.glb', spareMagazine: { file: 'spare.glb' }, muzzleFlash: 7 };
    expect(parseRifleMeta(broken('extras', extras)).extras).toEqual({
      casing: 'weapons/casing.glb',
      spareMagazine: { url: 'weapons/spare.glb', roundNode: null },
      muzzleFlash: null,
    });
    const flash = { file: 'flash.png', rows: 4, frontSizeM: 0.2, sideLengthM: 0.26, sideMuzzleU: 0.05 };
    expect(parseRifleMeta(broken('extras', { muzzleFlash: flash })).extras.muzzleFlash).toEqual({
      url: 'weapons/flash.png',
      rows: 4,
      front: 0.2,
      length: 0.26,
      width: null,
      muzzleAt: 0.05,
    });
  });

  it('collects every event of every clip under its own name, earliest first', () => {
    const events = { ready: 0.45, new_name: 0.1, wrong: 'soon', before: -1 };
    const { cues, statedDurations } = parseRifleMeta(broken('clips.draw.events', events));
    expect(cues.draw).toEqual([
      { name: 'new_name', time: 0.1 },
      { name: 'ready', time: 0.45 },
    ]);
    const { clips } = realFile() as { clips: Record<string, { duration: number; events?: Json }> };
    for (const [clip, { duration, events: listed = {} }] of Object.entries(clips)) {
      expect(statedDurations[clip]).toBe(duration);
      if (clip === 'draw') continue;
      expect((cues[clip] ?? []).map(({ name }) => name).sort()).toEqual(Object.keys(listed).sort());
    }
  });

  it.each([
    ['nodes', undefined, 'nodes must be an object, got nothing'],
    ['nodes.root', '', 'nodes.root must be a text, got ""'],
    ['clips.reload', undefined, 'clips.reload must be an object'],
    ['clips.fire.duration', 'long', 'clips.fire.duration must be a number from 0.01 to 60, got "long"'],
    ['clips.reload.events.mag_in', undefined, 'clips.reload.events.mag_in must be a number'],
    ['clips.reload.events.mag_out', 2, 'order mag_out, mag_in, charge, ready'],
    ['clips.reload.events.ready', 99, 'clips.reload.events.ready must be a number'],
    ['viewModel.position', [0, 1], 'viewModel.position must be three numbers'],
    ['viewModel.near', 0, 'viewModel.near must be a number'],
    ['ejectDirection', [0, 0, 0], 'ejectDirection must not be zero'],
    ['magazineCapacity', -3, 'magazineCapacity must be a number'],
  ])('explains what is wrong with %s = %j', (path, value, message) => {
    expect(() => parseRifleMeta(broken(path, value))).toThrow(message);
  });

  it('lists several problems at once and refuses things that are no object', () => {
    const file = broken('viewModel.near', 'x');
    file.ejectDirection = 'up';
    expect(() => parseRifleMeta(file)).toThrow(/ejectDirection.*viewModel\.near/);
    for (const value of [null, [], 'text', 3]) expect(() => parseRifleMeta(value)).toThrow('one JSON object');
    expect(() => parseRifleMeta({})).toThrow(/nodes must.*clips must.*viewModel must/);
  });
});

describe('timingsFromManifest', () => {
  it('takes every number from the manifest', () => {
    const rifle = {
      ...FALLBACK_MANIFEST,
      magazineCapacity: 24,
      roundsPerMinute: 750,
      reloadEvents: { magOut: 0.3, magIn: 1.1, charge: 1.6, ready: 1.9 },
    };
    expect(timingsFromManifest(rifle, false)).toEqual({
      magazineSize: 24,
      fireInterval: 0.08,
      automatic: false,
      reloadMagOut: 0.3,
      reloadMagIn: 1.1,
      reloadCharge: 1.6,
      reloadDuration: 1.9,
    });
    expect(timingsFromManifest(rifle).automatic).toBe(true);
  });
});
