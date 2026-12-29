import { describe, expect, it } from 'vitest';
import { isUsableResponse, resolveAssetUrl } from './assetPaths';

describe('resolveAssetUrl', () => {
  it('works from any sub-path', () => {
    const base = new URL('assets/', 'http://host/demo/03/index.html?test=1').href;
    expect(resolveAssetUrl(base, 'forest/map.json')).toBe('http://host/demo/03/assets/forest/map.json');
  });

  it('refuses to leave the asset root', () => {
    const base = 'http://host/assets/';
    for (const path of ['', '../secret', '/etc/passwd', 'http://elsewhere/x', '//elsewhere/x']) {
      expect(() => resolveAssetUrl(base, path)).toThrow(/asset root/);
    }
  });
});

describe('isUsableResponse', () => {
  it('treats errors and HTML fallback pages as missing', () => {
    expect(isUsableResponse('a.glb', true, 'model/gltf-binary')).toBe(true);
    expect(isUsableResponse('a.glb', true, null)).toBe(true);
    expect(isUsableResponse('a.glb', false, 'model/gltf-binary')).toBe(false);
    expect(isUsableResponse('a.glb', true, 'text/html; charset=utf-8')).toBe(false);
    expect(isUsableResponse('page.html', true, 'text/html')).toBe(true);
  });
});
