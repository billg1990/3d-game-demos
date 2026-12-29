/**
 * How long the graphics chip works on a frame, where the browser offers it (extension
 * EXT_disjoint_timer_query_webgl2; Safari and Firefox usually do not). The answer arrives some frames
 * later, so several measurements are under way at a time.
 */

/** Not in TypeScript's WebGL types. */
interface TimerExtension {
  readonly TIME_ELAPSED_EXT: number;
  readonly GPU_DISJOINT_EXT: number;
}

/** More unanswered queries than this mean that the answers do not come; then we stop asking. */
const MOST_PENDING = 12;

export class GpuTimer {
  private readonly extension: TimerExtension | null;
  private readonly pending: WebGLQuery[] = [];
  private readonly free: WebGLQuery[] = [];
  private running = false;
  /** Milliseconds per frame, collected since the last `take()`. */
  private samples: number[] = [];

  constructor(private readonly gl: WebGL2RenderingContext) {
    this.extension = gl.getExtension('EXT_disjoint_timer_query_webgl2') as TimerExtension | null;
  }

  begin(): void {
    const { extension, gl } = this;
    if (!extension || this.pending.length >= MOST_PENDING) return;
    const query = this.free.pop() ?? gl.createQuery();
    if (!query) return;
    gl.beginQuery(extension.TIME_ELAPSED_EXT, query);
    this.pending.push(query);
    this.running = true;
  }

  end(): void {
    const { extension, gl } = this;
    if (!extension) return;
    if (this.running) gl.endQuery(extension.TIME_ELAPSED_EXT);
    this.running = false;
    // True when something (another program, power saving) made the measurements worthless.
    const disjoint = gl.getParameter(extension.GPU_DISJOINT_EXT) === true;
    while (this.pending.length > 0) {
      const query = this.pending[0]!;
      if (gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE) !== true) break;
      if (!disjoint) this.samples.push((gl.getQueryParameter(query, gl.QUERY_RESULT) as number) / 1e6);
      this.free.push(this.pending.shift()!);
    }
  }

  /** The samples so far; starts a new collection. */
  take(): number[] {
    const { samples } = this;
    this.samples = [];
    return samples;
  }

  dispose(): void {
    for (const query of [...this.pending, ...this.free]) this.gl.deleteQuery(query);
    this.pending.length = this.free.length = 0;
  }
}
