/** Which graphics chip draws the game, and the quality level a first visit starts with. */
import type { QualityName } from '../core/contracts';

export interface GraphicsChip {
  vendor: string;
  renderer: string;
}

/** Reads the chip's names from a WebGL context; empty strings when the browser keeps them to itself. */
export function readGraphicsChip(gl: WebGLRenderingContext | WebGL2RenderingContext): GraphicsChip {
  const extension = gl.getExtension('WEBGL_debug_renderer_info');
  const read = (name: number): string => {
    const value: unknown = gl.getParameter(name);
    return typeof value === 'string' ? value : '';
  };
  return {
    vendor: read(extension ? extension.UNMASKED_VENDOR_WEBGL : gl.VENDOR),
    renderer: read(extension ? extension.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
  };
}

/** Asks with a context of its own, for when the game's context does not exist yet. */
export function probeGraphicsChip(): GraphicsChip {
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    if (!gl) return { vendor: '', renderer: '' };
    const chip = readGraphicsChip(gl);
    gl.getExtension('WEBGL_lose_context')?.loseContext(); // browsers allow only a few contexts
    return chip;
  } catch {
    return { vendor: '', renderer: '' };
  }
}

/** True when the picture is computed by the processor because there is no usable graphics chip. */
export function isSoftwareRenderer(renderer: string): boolean {
  return /swiftshader|llvmpipe|software|basic render/i.test(renderer);
}

/** Nothing more is guessed from the name on purpose: such lists are wrong as soon as they are written. The
 *  player gets a hint when the game runs slowly, and `?bench=1` measures instead of guessing. */
export function firstRunQuality(renderer: string): QualityName {
  return isSoftwareRenderer(renderer) ? 'low' : 'medium';
}
