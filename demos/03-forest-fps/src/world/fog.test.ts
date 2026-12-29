import { ShaderChunk } from 'three';
import { expect, it } from 'vitest';
import { fogAmount, installPlainFog, THREE_FOG_DEPTH_LINE, THREE_FOG_LINE } from './fog';
import { replaceOnce } from './glsl';

it('replaces the squared fog of three.js by the plain formula, once', () => {
  // When one of these fails after an update of three.js, look at its fog chunks and adapt src/world/fog.ts.
  expect(ShaderChunk.fog_fragment.split(THREE_FOG_LINE)).toHaveLength(2);
  expect(ShaderChunk.fog_vertex.split(THREE_FOG_DEPTH_LINE)).toHaveLength(2);

  installPlainFog();
  expect(ShaderChunk.fog_fragment).toContain('exp( - fogDensity * vFogDepth )');
  expect(ShaderChunk.fog_fragment).not.toContain('fogDensity * fogDensity');
  expect(ShaderChunk.fog_vertex).toContain('length( mvPosition.xyz )');

  const patched = ShaderChunk.fog_fragment;
  installPlainFog();
  expect(ShaderChunk.fog_fragment).toBe(patched);
});

it('says so when three.js has changed the line', () => {
  expect(() => replaceOnce('float fogFactor = 0.0;', THREE_FOG_LINE, '')).toThrow(/three\.js changed/);
});

it('fog grows from the first metre and never closes completely', () => {
  expect(fogAmount(0.0065, 0)).toBe(0);
  expect(fogAmount(0.0065, 50)).toBeCloseTo(0.277, 2);
  expect(fogAmount(0.0065, 1000)).toBeLessThan(1);
});
