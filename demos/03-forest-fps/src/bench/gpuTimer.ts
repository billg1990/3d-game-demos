/**
 * How long the graphics chip works on a frame, where the browser offers it (extension
 * EXT_disjoint_timer_query_webgl2; Safari and Firefox usually do not). The answer arrives some frames
 * later, so several measurements are under way at a time.
 *
 * EXPERIMENTAL: the renderer used during development has no such extension, so on a real chip this has
 * never run. It may therefore never disturb the benchmark: whatever goes wrong switches it off.
 */

/** Not in TypeScript's WebGL types. */
interface TimerExtension {
  readonly TIME_ELAPSED_EXT: number;
  readonly GPU_DISJOINT_EXT: number;
}

/** The part of WebGL 2 that is used here, so that a test can bring its own. */
export type TimerGl = Pick<
  WebGL2RenderingContext,
  | 'QUERY_RESULT'
  | 'QUERY_RESULT_AVAILABLE'
  | 'beginQuery'
  | 'createQuery'
  | 'deleteQuery'
  | 'endQuery'
  | 'getExtension'
  | 'getParameter'
  | 'getQueryParameter'
>;

/** With this many unanswered queries no new one is asked until an answer comes. */
export const MOST_PENDING = 12;
/** An answer of zero, or above this many milliseconds for one frame, is a mistake and no measurement. */
const LONGEST_MS = 10_000;

export class GpuTimer {
  /** Null where the browser has no timer, and from the first failure on. */
  private extension: TimerExtension | null = null;
  /** Ended queries, the oldest first. */
  private readonly pending: WebGLQuery[] = [];
  private readonly free: WebGLQuery[] = [];
  /** Begun and not yet ended. */
  private running: WebGLQuery | null = null;
  /** Milliseconds per frame, collected since the last `take()`. */
  private samples: number[] = [];

  constructor(private readonly gl: TimerGl) {
    this.guarded(() => {
      this.extension = gl.getExtension('EXT_disjoint_timer_query_webgl2') as TimerExtension | null;
    });
  }

  /** Before the draw calls of a frame. */
  begin(): void {
    this.guarded(() => {
      const { extension, gl } = this;
      if (!extension || this.running || this.pending.length >= MOST_PENDING) return;
      const query = this.free.pop() ?? gl.createQuery();
      if (!query) return;
      // Known before it begins: if `beginQuery` throws, it is still deleted.
      this.running = query;
      gl.beginQuery(extension.TIME_ELAPSED_EXT, query);
    });
  }

  /** After the draw calls of a frame, also when `begin` was not called: collects the answers. */
  end(): void {
    this.guarded(() => {
      const { extension, gl, running } = this;
      if (!extension) return;
      if (running) {
        gl.endQuery(extension.TIME_ELAPSED_EXT);
        this.running = null;
        this.pending.push(running);
      }
      if (this.pending.length === 0) return;
      // True when something (another program, power saving) made the measurements worthless: those that
      // have arrived and those that are still under way. Reading the flag resets it.
      if (gl.getParameter(extension.GPU_DISJOINT_EXT) === true) {
        this.deletePending();
        return;
      }
      while (this.pending.length > 0) {
        const query = this.pending[0]!;
        if (gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE) !== true) break;
        const ms = Number(gl.getQueryParameter(query, gl.QUERY_RESULT)) / 1e6;
        if (ms > 0 && ms < LONGEST_MS) this.samples.push(ms);
        this.free.push(this.pending.shift()!);
      }
    });
  }

  /**
   * The samples so far; starts a new collection. What is still under way belongs to the old one and is
   * dropped.
   */
  take(): number[] {
    const { samples } = this;
    this.samples = [];
    this.guarded(() => this.deletePending());
    return samples;
  }

  dispose(): void {
    this.switchOff();
  }

  private deletePending(): void {
    for (const query of this.pending.splice(0)) this.gl.deleteQuery(query);
  }

  /** Runs `work`; a failure ends the measuring for good but never reaches the benchmark. */
  private guarded(work: () => void): void {
    try {
      work();
    } catch {
      this.switchOff();
    }
  }

  private switchOff(): void {
    const { extension, gl, running } = this;
    this.extension = null;
    this.running = null;
    // One by one: when one call fails (a lost context), the others still get their chance.
    const attempt = (call: () => void) => {
      try {
        call();
      } catch {
        // Nothing left to rescue.
      }
    };
    if (running && extension) attempt(() => gl.endQuery(extension.TIME_ELAPSED_EXT));
    const queries = [...(running ? [running] : []), ...this.pending.splice(0), ...this.free.splice(0)];
    for (const query of queries) attempt(() => gl.deleteQuery(query));
  }
}
