/** The path rules of `scripts/static-server.mjs` (tested here because unit tests live in src). */
import { describe, expect, it } from 'vitest';
import { mimeType, normalizePrefix, resolveInside } from '../../scripts/lib/safe-path.mjs';

describe('resolveInside', () => {
  it('maps URL paths to files below the root', () => {
    expect(resolveInside('/srv/dist', 'index.html')).toBe('/srv/dist/index.html');
    expect(resolveInside('/srv/dist', '/assets/a%20b.png')).toBe('/srv/dist/assets/a b.png');
    expect(resolveInside('/srv/dist', '')).toBe('/srv/dist');
  });

  it('never leaves the root', () => {
    for (const path of ['../x', 'a/../../x', '%2e%2e/x', '..%2fx', '/..', '..\\x', 'a%00b', '%zz']) {
      expect(resolveInside('/srv/dist', path)).toBeNull();
    }
    expect(resolveInside('/srv/dist', '//etc/passwd')).toBe('/srv/dist/etc/passwd');
  });
});

describe('mimeType and normalizePrefix', () => {
  it('knows the file types the game ships', () => {
    expect(mimeType('a/RIFLE.GLB')).toBe('model/gltf-binary');
    expect(mimeType('a.js')).toContain('text/javascript');
    expect(mimeType('height.bin')).toBe('application/octet-stream');
  });

  it('brings prefixes into one form', () => {
    expect(['', '/', 'demo/03', '/demo/03/'].map(normalizePrefix)).toEqual([
      '/',
      '/',
      '/demo/03/',
      '/demo/03/',
    ]);
  });
});
