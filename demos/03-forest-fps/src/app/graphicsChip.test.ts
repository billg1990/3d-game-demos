import { describe, expect, it } from 'vitest';
import { firstRunQuality } from './graphicsChip';

describe('firstRunQuality', () => {
  it('starts low without a graphics chip', () => {
    for (const renderer of [
      'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)',
      'llvmpipe (LLVM 19.1.1, 256 bits)',
      'Apple Software Renderer',
      'ANGLE (Microsoft, Microsoft Basic Render Driver Direct3D11 vs_5_0 ps_5_0, D3D11)',
    ]) {
      expect(firstRunQuality(renderer), renderer).toBe('low');
    }
  });

  it('starts with medium on everything else, also when the browser does not tell', () => {
    for (const renderer of [
      'ANGLE (Apple, ANGLE Metal Renderer: Apple M3 Pro, Unspecified Version)',
      'Apple GPU',
      'ANGLE (Intel, Mesa Intel(R) UHD Graphics 620 (KBL GT2), OpenGL 4.6)',
      '',
    ]) {
      expect(firstRunQuality(renderer), renderer).toBe('medium');
    }
  });
});
