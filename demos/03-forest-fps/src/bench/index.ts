/**
 * Benchmark mode (`?bench=1`): walks a fixed tour through the forest at every quality level, in the real
 * frame loop, and shows what the computer made of it.
 *
 * The shell calls `beginFrame`, `beforeStep`, `beforeDraw`, `afterDraw` and `endFrame` from its loop; the
 * benchmark plays through `ctx.input`, like the player. Where the tour is depends on simulated time only,
 * so every computer draws the same scenes. Sound stays off: the browser allows none without a click, and
 * the audio system does not hear of the game's events until the player takes over (`gateEvents`).
 */
import type {
  CameraPose,
  EventBus,
  GameContext,
  QualityName,
  RenderStats,
  Settings,
} from '../core/contracts';
import { FIXED_STEP } from '../app/loop';
import type { BenchParams } from '../app/params';
import { DEFAULT_SETTINGS, type ShellSettings } from '../app/settings';
import { PLAYER_TUNING } from '../sim';
import { collectFacts } from './facts';
import { GpuTimer } from './gpuTimer';
import { createBenchView } from './panel';
import { Pilot, PILOT_ACTIONS, WALK_SPEED } from './pilot';
import {
  ADVICE_RULE,
  advise,
  type BenchResult,
  NOTES,
  type PassResult,
  type PassStatus,
  rounded,
  titleOf,
} from './result';
import { buildTour } from './route';
import { atDisplayLimit, average, frameStats, percentile, refreshRate } from './stats';

const EYE_HEIGHT = PLAYER_TUNING.eyeHeight;
/** Milliseconds without drawing, to find out how often the display shows a picture. */
const IDLE_MS = 1000;
/** Seconds at the start of a level that are not measured: shaders are built, textures uploaded. */
const WARM_UP = 2;
/** A level is given up when it stays below this rate after its first seconds. */
const HOPELESS_FPS = 12;
const HOPELESS_AFTER_MS = 5000;
/** Frames that start within this time after a jump to another place are not measured. */
const AFTER_CUT_MS = 100;

/** What the benchmark needs from the shell. */
export interface BenchHost {
  readonly ctx: GameContext;
  readonly params: BenchParams;
  readonly settings: ShellSettings;
  /** Tells the person in front of the screen, then calls `apply`, which has to set the level. */
  changeQuality(quality: QualityName, apply: () => void): void;
  /** False in test mode without `loop=1`: there are no frames to measure. */
  readonly loopRuns: boolean;
  /** Enters 'playing' without the mouse. */
  play(): void;
  /** Runs simulation steps without drawing. */
  step(count: number): void;
  place(pose: CameraPose): void;
  /** The benchmark is over: shows the start panel; keyboard, mouse and sound belong to the player. */
  release(): void;
}

export interface Benchmark {
  /** First thing in every frame of the display. False: do not simulate or draw this one. */
  beginFrame(now: number): boolean;
  beforeStep(): void;
  beforeDraw(): void;
  afterDraw(): void;
  /** `codeMs`: from the start of the frame callback to the end of the draw calls. */
  endFrame(codeMs: number): void;
}

/** Passes events on only while `isOpen()`. */
export function gateEvents<Events>(bus: EventBus<Events>, isOpen: () => boolean): EventBus<Events> {
  return {
    on: (name, listener) =>
      bus.on(name, (payload) => {
        if (isOpen()) listener(payload);
      }),
    emit: (name, payload) => bus.emit(name, payload),
  };
}

/** 'changing', 'restoring': the notice about the next level, or about the player's own, is on the screen and
 *  the change has not been made yet. */
type Stage =
  'refused' | 'idle' | 'changing' | 'warm-up' | 'measuring' | 'restoring' | 'finished' | 'cancelled';

interface Recording {
  frameMs: number[];
  codeMs: number[];
  calls: number[];
  triangles: number[];
}

const emptyRecording = (): Recording => ({ frameMs: [], codeMs: [], calls: [], triangles: [] });

/** Longest and average of a list. */
const spread = (values: readonly number[]) => ({
  average: average(values),
  most: Math.max(0, ...values),
});

function summarize(
  quality: QualityName,
  status: PassStatus,
  recording: Recording,
  gpu: readonly number[],
  render: Readonly<RenderStats>,
  pixelRatio: number,
  displayHz: number | null,
  restarts: number,
): PassResult {
  const stats = frameStats(recording.frameMs);
  const sorted = (values: readonly number[]) => [...values].sort((a, b) => a - b);
  const code = sorted(recording.codeMs);
  return {
    quality,
    status,
    ...stats,
    atDisplayLimit: status === 'ok' && atDisplayLimit(stats.medianMs, displayHz),
    codeMs: { average: average(code), p95: percentile(code, 0.95), longest: code[code.length - 1] ?? 0 },
    gpuMs: gpu.length > 0 ? { average: average(gpu), p95: percentile(sorted(gpu), 0.95) } : null,
    drawCalls: spread(recording.calls),
    triangles: spread(recording.triangles),
    canvas: { width: render.width, height: render.height, pixelRatio },
    restarts,
  };
}

export function startBenchmark(host: BenchHost): Benchmark {
  const { ctx, params, settings } = host;
  const { input, player, view, weapon, world } = ctx;
  const { seconds, qualities } = params;
  const render = ctx.diagnostics!.render;
  const panel = createBenchView(ctx.overlay);
  const gpu = new GpuTimer(ctx.renderer.getContext() as WebGL2RenderingContext);
  const own: Settings = { ...settings.get() };
  const fullMagazine = weapon.ammo;

  let stage: Stage = host.loopRuns ? 'idle' : 'refused';
  let displayHz: number | null = null;
  const passes: PassResult[] = [];
  let result: BenchResult | null = null;

  /* ---- The tour --------------------------------------------------------------------------- */

  // Built for the measured length; the warm-up hurries through the beginnings of the same legs.
  const tour = buildTour(ctx.level, world, (seconds / 3) * WALK_SPEED);
  let pilot = new Pilot(WARM_UP);
  let passSeconds = WARM_UP;
  /** Simulated seconds since the pass (or its warm-up) began. */
  let passTime = 0;
  let leg = -1;

  function releaseInputs(): void {
    for (const action of PILOT_ACTIONS) input.setVirtual(action, false);
  }

  /** Jumps to the start of a leg. */
  function cutTo(index: number): void {
    leg = index;
    const { x, z, yaw } = Pilot.start(tour[index]!);
    host.place({ x, y: world.heightAt(x, z) + EYE_HEIGHT, z, yaw, pitch: 0 });
    pilot.startLeg(tour[index]!);
    skipUntil = frameStart + AFTER_CUT_MS;
  }

  /** Finishes whatever the rifle is doing and fills the magazine, with the reload key and without
   *  drawing, so that every pass starts alike. */
  function settleRifle(): void {
    releaseInputs();
    for (let i = 0; i < 60 && (weapon.phase !== 'ready' || weapon.ammo < fullMagazine); i++) {
      input.setVirtual('reload', weapon.phase === 'ready');
      host.step(10);
    }
    releaseInputs();
    host.step(1);
  }

  function beginWalk(length: number): void {
    settleRifle();
    pilot = new Pilot(length);
    passSeconds = length;
    passTime = 0;
    cutTo(0);
  }

  /* ---- Passes ----------------------------------------------------------------------------- */

  let recording = emptyRecording();
  let restarts = 0;
  let hidden = false;
  let stageStart = 0;
  let stageFrames = 0;
  /** Time stamp of the running frame, and of the first one that may be measured again. */
  let frameStart = -1;
  let skipUntil = 0;
  /** What the previous frame cost; its duration is known only when the next one starts. */
  const previous = { start: -1, codeMs: 0, calls: 0, triangles: 0 };

  const quality = (): QualityName => qualities[passes.length]!;

  function enter(next: Stage): void {
    stage = next;
    stageStart = frameStart;
    stageFrames = 0;
  }

  function beginPass(): void {
    recording = emptyRecording();
    releaseInputs();
    enter('changing');
    host.changeQuality(quality(), () => {
      // Not while playing: the HUD would announce the new level over the picture.
      ctx.pause();
      settings.preview({ quality: quality() });
      host.play();
      beginWalk(WARM_UP);
      enter('warm-up');
    });
  }

  /** Gives the player's own settings back, then calls `then`. */
  function restoreSettings(then: () => void): void {
    host.changeQuality(own.quality, () => {
      ctx.pause(); // first, or the HUD would announce every change
      settings.preview(own);
      then();
    });
  }

  function endPass(status: PassStatus): void {
    const ratio = ctx.renderer.getPixelRatio();
    passes.push(summarize(quality(), status, recording, gpu.take(), render, ratio, displayHz, restarts));
    restarts = 0;
    if (status === 'cut short') {
      while (passes.length < qualities.length) {
        const none = { calls: 0, triangles: 0, width: 0, height: 0, frameMs: 0 };
        passes.push(summarize(quality(), 'skipped: too slow', emptyRecording(), [], none, 0, displayHz, 0));
      }
    }
    if (passes.length < qualities.length) beginPass();
    else finish();
  }

  function finish(): void {
    settleRifle();
    const facts = collectFacts(ctx);
    enter('restoring');
    restoreSettings(() => publish(facts));
  }

  function publish(facts: ReturnType<typeof collectFacts>): void {
    enter('finished');
    result = rounded<BenchResult>({
      kind: 'forest-fps-benchmark',
      format: 1,
      finishedAt: new Date().toISOString(),
      ...facts,
      secondsPerLevel: seconds,
      displayHz,
      legs: tour.map(({ name }) => name),
      passes,
      advice: { ...advise(passes, displayHz), rule: ADVICE_RULE },
      notes: [...NOTES],
    });
    panel.status(null);
    panel.showResult(result, () => {
      handOver();
      ctx.requestPlay();
    });
    console.log(JSON.stringify(result));
  }

  /** Leaves nothing of the benchmark behind. */
  function handOver(): void {
    panel.remove();
    gpu.dispose();
    document.removeEventListener('keydown', onKey);
    document.removeEventListener('visibilitychange', onVisibility);
    host.place({ ...spawnEye(), yaw: ctx.level.spawn.yaw, pitch: 0 });
    host.release();
    // Reloading the page now starts the game, not the benchmark.
    const url = new URL(window.location.href);
    for (const name of ['bench', 'benchSeconds', 'benchQuality']) url.searchParams.delete(name);
    window.history.replaceState(null, '', url);
  }

  function spawnEye() {
    const { x, y, z } = ctx.level.spawn.position;
    return { x, y: y + EYE_HEIGHT, z };
  }

  function cancel(): void {
    if (!isRunning()) return;
    stage = 'cancelled';
    if (ctx.state === 'playing') settleRifle();
    restoreSettings(handOver);
  }

  const isRunning = () =>
    stage === 'idle' || stage === 'changing' || stage === 'warm-up' || stage === 'measuring';

  /* ---- Events ------------------------------------------------------------------------------- */

  function onKey(event: KeyboardEvent): void {
    if (event.code === 'Escape') cancel();
  }
  function onVisibility(): void {
    if (document.hidden) hidden = true;
  }
  document.addEventListener('keydown', onKey);
  document.addEventListener('visibilitychange', onVisibility);
  ctx.events.on('graphics:lost', cancel);

  if (stage === 'refused') {
    console.warn('The benchmark needs the real frame loop: add loop=1 to test=1.');
  } else {
    // The same view and feel for everybody, whatever this player has set up.
    settings.preview({ ...DEFAULT_SETTINGS, quality: own.quality, muted: true });
    panel.status('Benchmark: measuring the display. Esc cancels');
  }

  ctx.registerTestExtension('bench', {
    stage: () => stage,
    result: () => {
      if (stage === 'refused') {
        throw new Error('the benchmark needs the real frame loop: open the page with ?test=1&loop=1&bench=1');
      }
      return result;
    },
    cancel,
    /** Shows the result of made-up frame times (milliseconds) without running anything. */
    feed: (frameMs: Partial<Record<QualityName, number[]>>, hz: number) => {
      displayHz = hz;
      passes.length = 0;
      for (const [name, list] of Object.entries(frameMs) as Array<[QualityName, number[]]>) {
        const made = { frameMs: list, codeMs: list.map((ms) => ms / 3), calls: [90], triangles: [600_000] };
        const ratio = ctx.renderer.getPixelRatio();
        passes.push(summarize(name, 'ok', made, [], render, ratio, hz, 0));
      }
      publish(collectFacts(ctx));
      return result;
    },
  });

  /* ---- What the frame loop calls ------------------------------------------------------------ */

  /** Books the frame that has just ended, unless it began too soon after a jump. */
  function book(now: number): void {
    if (stage !== 'measuring' || previous.start < skipUntil) return;
    recording.frameMs.push(now - previous.start);
    recording.codeMs.push(previous.codeMs);
    recording.calls.push(previous.calls);
    recording.triangles.push(previous.triangles);
  }

  function hopeless(now: number): boolean {
    if (now - stageStart < HOPELESS_AFTER_MS || recording.frameMs.length === 0) return false;
    return 1000 / average(recording.frameMs) < HOPELESS_FPS;
  }

  const idleFrames: number[] = [];

  return {
    beginFrame(now) {
      if (!isRunning()) return true;
      if (stageStart === 0) stageStart = now;
      frameStart = now;
      stageFrames++;
      if (hidden) {
        // The browser stops drawing hidden pages: what was measured across the gap is worthless.
        hidden = false;
        idleFrames.length = 0;
        if (stage === 'idle') enter('idle');
        else if (stage !== 'changing') {
          restarts++;
          beginPass();
        }
      } else if (stage === 'idle') {
        if (stageFrames > 2) idleFrames.push(now - previous.start);
        if (now - stageStart >= IDLE_MS && idleFrames.length > 0) {
          displayHz = refreshRate(idleFrames);
          beginPass();
        }
      } else if (stage === 'changing') {
        // Only waits; the shell draws on and calls back.
      } else if (stage === 'warm-up') {
        const late = now - stageStart >= WARM_UP * 1000 && stageFrames > 3;
        if (passTime >= passSeconds || late) {
          beginWalk(seconds);
          gpu.take();
          enter('measuring');
        }
      } else {
        book(now);
        if (passTime >= passSeconds) endPass('ok');
        else if (hopeless(now)) endPass('cut short');
      }
      if (stage === 'warm-up' || stage === 'measuring') {
        const left = Math.ceil(stage === 'measuring' ? passSeconds - passTime : seconds + WARM_UP - passTime);
        const which = qualities.length > 1 ? ` (level ${passes.length + 1} of ${qualities.length})` : '';
        const name = titleOf(quality()).toLowerCase();
        panel.status(`Benchmark, ${name} quality, ${left} s left${which}. Esc cancels`);
      }
      previous.start = now;
      return stage !== 'idle';
    },

    beforeStep() {
      if (stage !== 'warm-up' && stage !== 'measuring') return;
      if (passTime >= passSeconds) {
        releaseInputs();
        return;
      }
      const wanted = Math.min(Math.floor((passTime / passSeconds) * tour.length), tour.length - 1);
      if (wanted !== leg) cutTo(wanted);
      const { held, turnYaw, turnPitch } = pilot.step(player, passTime, FIXED_STEP);
      for (const action of PILOT_ACTIONS) input.setVirtual(action, held.has(action));
      const perPixel = settings.get().sensitivity * view.sensitivityScale;
      input.addVirtualLook(-turnYaw / perPixel, -turnPitch / perPixel);
      passTime += FIXED_STEP;
      if (passTime > passSeconds - FIXED_STEP / 2) passTime = passSeconds;
    },

    beforeDraw() {
      if (stage === 'measuring') gpu.begin();
    },

    afterDraw() {
      gpu.end();
    },

    endFrame(codeMs) {
      previous.codeMs = codeMs;
      previous.calls = render.calls;
      previous.triangles = render.triangles;
    },
  };
}
