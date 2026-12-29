import { BoxGeometry, Group, Mesh, MeshBasicMaterial } from 'three';
import { describe, expect, it } from 'vitest';
import type { AssetStore } from '../core/contracts';
import { loadExtras, mergeModel, rowsOf } from './extras';

function magazine(): Group {
  const root = new Group();
  const box = new Mesh(new BoxGeometry(0.03, 0.2, 0.08), new MeshBasicMaterial({ name: 'polymer' }));
  box.position.y = -0.1;
  const round = new Mesh(new BoxGeometry(0.01, 0.01, 0.05), new MeshBasicMaterial({ name: 'brass' }));
  round.name = 'magazine_round';
  box.add(round);
  root.add(box);
  return root;
}

describe('extra files of the rifle', () => {
  it('a model of several parts becomes one geometry with a material per part', () => {
    const whole = mergeModel(magazine(), null);
    expect(whole.geometry.groups).toHaveLength(2);
    expect(whole.material).toHaveLength(2);
    const empty = mergeModel(magazine(), 'magazine_round');
    expect(Array.isArray(empty.material)).toBe(false);
    empty.geometry.computeBoundingBox();
    expect(empty.geometry.boundingBox!.max.y).toBeCloseTo(0);
    expect(empty.geometry.boundingBox!.min.y).toBeCloseTo(-0.2);
    expect(() => mergeModel(new Group(), null)).toThrow('no mesh');
  });

  it('counts the variants in a flash picture', () => {
    expect(rowsOf(512, 1024)).toBe(4);
    expect(rowsOf(256, 128)).toBe(1);
    expect(rowsOf(512, 10)).toBe(1);
  });

  it('missing and unreadable files cost a warning each, nothing more', async () => {
    const assets = {
      bytes: (path: string) =>
        path.includes('casing')
          ? Promise.reject(new Error('HTTP 404'))
          : Promise.resolve(new TextEncoder().encode('this is no model')),
    } as unknown as AssetStore;
    const warnings: string[] = [];
    const loaded = await loadExtras(
      assets,
      {
        casing: 'weapons/casing.glb',
        spareMagazine: { url: 'weapons/magazine.glb', roundNode: null },
        muzzleFlash: null,
      },
      (text) => warnings.push(text),
    );
    expect(loaded.magazine).toBeNull();
    expect(loaded.flash).toBeNull();
    expect(loaded.casing.geometry.getAttribute('position').count).toBeGreaterThan(50);
    expect(warnings.sort()).toEqual([
      expect.stringContaining('weapons/casing.glb cannot be used'),
      expect.stringContaining('weapons/magazine.glb cannot be used'),
    ]);
  });
});
