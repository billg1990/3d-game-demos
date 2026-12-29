/**
 * The application shell: starts the page, owns the game state and the frame loop, and connects
 * the systems. It knows nothing about trees, rifles or walking.
 *
 * Order at start-up: settings -> renderer -> level -> collision world -> context -> create all
 * systems -> `init` of each system in order -> state 'ready' (-> benchmark, with `?bench=1`).
 */
import { PerspectiveCamera, Scene, type WebGLRenderer } from 'three';
import { type Benchmark, gateEvents, startBenchmark } from '../bench';
import type {
  GameContext,
  GameEvents,
  GameStateName,
  GameTime,
  InputAction,
  LevelData,
  QualityName,
  Settings,
  WeaponTimings,
} from '../core/contracts';
import { createEventBus } from '../core/events';
import { attachDomInput, InputCore } from '../input';
import { loadLevel } from '../level';
import { createCollisionWorld, createPlayerState, createRng, createWeaponState } from '../sim';
import { isFullscreen, onFullscreenChange } from '../ui/fullscreen';
import { createAssetStore } from './assets';
import { pixelRatioFor } from './canvasSize';
import { DiagnosticsLog, errorText } from './diagnostics';
import { firstRunQuality, probeGraphicsChip } from './graphicsChip';
import { FIXED_STEP, FixedStepClock, FrameAverage } from './loop';
import { type BenchParams, type PageParams, parsePageParams } from './params';
import { createPointerLock, type PointerLock } from './pointerLock';
import { nextQuality, QUALITY_PROFILES } from './quality';
import { QualityChange } from './qualityChange';
import { createRenderer, UnsupportedBrowserError, watchViewport } from './renderer';
import { createSettingsStore, type ShellSettings } from './settings';
import { SlowWatch } from './slowWatch';
import { SystemRunner } from './systemRunner';
import { createSystems } from './systems';
import { teleportPlayer } from './teleport';
import { installTestHook } from './testHook';

/** Good enough until the weapon system has read the rifle's manifest and sets up its own. */
const DEFAULT_WEAPON_TIMINGS: WeaponTimings = {
  magazineSize: 30,
  fireInterval: 0.1,
  automatic: true,
  reloadMagOut: 0.5,
  reloadMagIn: 1.4,
  reloadCharge: 2,
  reloadDuration: 2.5,
};

/** What the loading message says while each system prepares itself. */
const LOADING_TEXT: Readonly<Record<string, string>> = {
  world: 'Growing the forest...',
  weapon: 'Unpacking the rifle...',
  audio: 'Making the sounds...',
};

export type TestExtensions = Record<string, Record<string, (...args: never[]) => unknown>>;

export async function startGame(): Promise<void> {
  const shell = new Shell(parsePageParams(window.location.search));
  if (shell.params.test) installTestHook(shell);
  await shell.load();
}

function element<T extends HTMLElement>(id: string): T {
  const found = document.getElementById(id);
  if (!found) throw new Error(`index.html has no #${id}`);
  return found as T;
}

export class Shell {
  readonly diagnostics = new DiagnosticsLog();
  readonly events = createEventBus<GameEvents>((error, name) =>
    this.diagnostics.error(`listener of event "${name}"`, error),
  );
  readonly input = new InputCore();
  readonly settings: ShellSettings;
  readonly testExtensions: TestExtensions = {};
  readonly time: GameTime = { sim: 0, tick: 0, frame: 0, visual: 0 };
  /** Resolves with 'ready' or 'error' when loading has finished. */
  readonly finishedLoading: Promise<GameStateName>;
  /** Set once the level has loaded. */
  ctx: GameContext | null = null;

  private readonly canvas = element<HTMLCanvasElement>('game');
  private readonly overlay = element<HTMLElement>('overlay');
  private readonly boot = element<HTMLElement>('boot');
  private readonly scene = new Scene();
  private readonly viewScene = new Scene();
  private readonly camera: PerspectiveCamera;
  private readonly viewCamera = new PerspectiveCamera(50, 1, 0.01, 10);
  private readonly clock = new FixedStepClock();
  private readonly frameTimes = new FrameAverage(60);
  private readonly pointerLock: PointerLock;
  private readonly antialiasAtStart: boolean;
  private readonly slowWatch = new SlowWatch();
  private readonly qualityChange: QualityChange;
  private bench: Benchmark | null = null;
  /** Keyboard and mouse reach the game, and its events reach the sound system. */
  private playerInCharge = false;
  /** Time stamp at which the running stage of the start began. */
  private stageStart = 0;
  private renderer: WebGLRenderer | null = null;
  private systems = new SystemRunner([], () => {});
  private currentState: GameStateName = 'loading';
  private resolveLoading: (state: GameStateName) => void = () => {};
  /** Playing was started by the test hook, without a captured mouse. */
  private virtualPlay = false;
  private contextLost = false;
  private lastFrameTime = -1;

  constructor(readonly params: PageParams) {
    this.diagnostics.listen(window);
    if (params.test) this.diagnostics.captureConsole();
    this.finishedLoading = new Promise((resolve) => (this.resolveLoading = resolve));

    this.settings = createSettingsStore({
      storage: params.test ? null : safeLocalStorage(),
      quality: params.quality,
      // Test pages always start alike.
      firstRunQuality: params.test ? undefined : () => firstRunQuality(probeGraphicsChip().renderer),
      showDebug: params.debug,
      reducedMotion: window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    });
    // Fixed for the life of the page. The benchmark draws several levels: with it if any wants it.
    this.antialiasAtStart = params.bench
      ? params.bench.qualities.some((quality) => QUALITY_PROFILES[quality].antialias)
      : this.settings.profile().antialias;
    this.settings.subscribe((settings, changed) => this.onSettings(settings, changed));
    const changing = document.createElement('div');
    changing.className = 'changing';
    changing.setAttribute('role', 'status');
    this.overlay.append(changing);
    this.qualityChange = new QualityChange({
      loopRuns: params.loop,
      current: () => this.settings.get().quality,
      showNotice: (visible) => (changing.textContent = visible ? 'Changing graphics...' : ''),
    });

    this.camera = new PerspectiveCamera(this.settings.get().fovDeg, 1, 0.1, 600);
    this.camera.rotation.order = 'YXZ';
    this.viewCamera.rotation.order = 'YXZ';
    this.viewScene.add(this.viewCamera);

    this.pointerLock = createPointerLock(this.canvas, {
      onChange: (locked) => this.onPointerLock(locked),
      onRefused: () => {
        this.diagnostics.playRefused = true;
        this.events.emit('play:refused', {});
      },
    });
    this.input.onShellAction = (action) => this.onShellAction(action);
    if (!params.bench) this.putPlayerInCharge();
    // Leaving full screen with Esc gives the mouse back in most browsers, but not in all.
    onFullscreenChange(() => {
      if (!isFullscreen()) this.onAttentionLost();
    });
    window.addEventListener('blur', () => this.onAttentionLost());
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) this.onAttentionLost();
    });
  }

  get state(): GameStateName {
    return this.currentState;
  }

  async load(): Promise<void> {
    try {
      this.stageStart = performance.now();
      this.diagnostics.startup['page and scripts'] = Math.round(this.stageStart);
      const renderer = createRenderer(this.canvas, this.antialiasAtStart);
      this.renderer = renderer;
      this.watchGraphicsContext();
      watchViewport(() => this.applySize());

      const assets = createAssetStore({
        baseUrl: new URL('assets/', document.baseURI).href,
        disabled: this.params.noAssets,
        maxAnisotropy: renderer.capabilities.getMaxAnisotropy(),
        onWarning: (message) => this.diagnostics.warn(message),
        onError: (context, error) => this.diagnostics.error(context, error),
      });
      this.finishStage('graphics');
      await this.showStage('Reading the map...');
      const { level, warnings } = await loadLevel(assets);
      for (const warning of warnings) this.diagnostics.warn(`level: ${warning}`);

      const ctx = this.createContext(renderer, level, assets);
      this.ctx = ctx;
      ctx.registerTestExtension('shell', {
        cameraAspects: () => [this.camera.aspect, this.viewCamera.aspect],
        timings: () => ({ ...this.diagnostics.startup }),
        /** Tells the watch for slow drawing about frames of `seconds`, `count` times. */
        feedFrameTimes: (seconds: number, count: number) => {
          for (let i = 0; i < count; i++) this.watchSpeed(seconds);
        },
      });
      const audioCtx: GameContext = this.params.bench
        ? Object.create(ctx, { events: { value: gateEvents(this.events, () => this.playerInCharge) } })
        : ctx;
      const systems = createSystems(ctx, audioCtx);
      this.systems = new SystemRunner(systems, (context, error) => this.diagnostics.error(context, error));
      this.diagnostics.debugInfoSource = () => this.debugInfo();
      this.applySize();
      this.finishStage('map');
      for (const system of systems) {
        const text = LOADING_TEXT[system.name];
        if (text) await this.showStage(text);
        await system.init?.();
        this.finishStage(system.name);
      }

      if (this.params.loop) {
        // Draw once behind the loading message: the browser compiles the shaders now instead of
        // stalling the first second of play.
        await this.showStage('Drawing the first picture...');
        this.runFrame(FIXED_STEP, 0);
        this.finishStage('first picture');
        requestAnimationFrame(this.onAnimationFrame);
      }
      this.diagnostics.startup['total'] = Math.round(performance.now());
      this.showMessage(null);
      this.setState('ready');
      if (this.params.bench) this.bench = this.createBenchmark(ctx, this.params.bench);
      this.resolveLoading('ready');
    } catch (error) {
      this.diagnostics.error('start-up failed', error);
      this.showMessage(
        error instanceof UnsupportedBrowserError
          ? error.message
          : `Something went wrong while loading the game.\n${errorText(error)}`,
      );
      this.setState('error');
      this.resolveLoading('error');
    }
  }

  /** Shows what the game is doing now, and lets the browser put the text on the screen: the work that
   *  follows may keep it busy for a second. */
  private async showStage(text: string): Promise<void> {
    this.showMessage(text);
    if (!this.params.loop) return;
    await new Promise<void>((resolve) => {
      requestAnimationFrame(() => setTimeout(resolve, 0));
      setTimeout(resolve, 100); // a page in the background gets no animation frames
    });
  }

  /** Books the time since the previous stage ended under `name`. */
  private finishStage(name: string): void {
    const now = performance.now();
    this.diagnostics.startup[name] = Math.round(now - this.stageStart);
    this.stageStart = now;
  }

  private createBenchmark(ctx: GameContext, params: BenchParams): Benchmark {
    return startBenchmark({
      ctx,
      params,
      settings: this.settings,
      changeQuality: (quality, apply) => this.qualityChange.request(quality, apply),
      loopRuns: this.params.loop,
      play: () => this.playVirtually(),
      step: (count) => {
        for (let i = 0; i < count; i++) this.stepOnce();
      },
      place: (pose) => teleportPlayer(ctx, pose),
      release: () => {
        this.bench = null;
        this.pause();
        this.setState('ready');
        this.putPlayerInCharge();
      },
    });
  }

  /* ---- State ------------------------------------------------------------------------------ */

  private putPlayerInCharge(): void {
    if (this.playerInCharge) return;
    this.playerInCharge = true;
    attachDomInput(this.input);
  }

  private onShellAction(action: InputAction): void {
    const { showDebug, muted } = this.settings.get();
    if (action === 'cycleQuality') this.changeQuality(nextQuality(this.qualityChange.target));
    if (action === 'toggleDebug') this.settings.set({ showDebug: !showDebug });
    if (action === 'toggleMute') this.settings.set({ muted: !muted });
  }

  private changeQuality(quality: QualityName): void {
    this.qualityChange.request(quality, () => this.settings.set({ quality }));
  }

  /** Asks the browser for the mouse; play starts when it agrees. Needs a user gesture. */
  requestPlay(): void {
    if (this.currentState !== 'ready' && this.currentState !== 'paused') return;
    if (this.contextLost) return;
    if (this.pointerLock.isLocked()) this.enterPlaying(false);
    else this.pointerLock.request();
  }

  /** Enters 'playing' without the mouse (test hook). */
  playVirtually(): void {
    if (this.currentState === 'ready' || this.currentState === 'paused') this.enterPlaying(true);
  }

  pause(): void {
    if (this.currentState !== 'playing') return;
    this.virtualPlay = false;
    this.input.pointerLocked = false;
    this.input.setActive(false);
    this.clock.reset();
    this.setState('paused');
    this.pointerLock.release();
  }

  private enterPlaying(virtual: boolean): void {
    this.virtualPlay = virtual;
    this.diagnostics.playRefused = false;
    this.input.pointerLocked = true;
    this.input.setActive(true);
    this.clock.reset();
    this.slowWatch.restart();
    this.setState('playing');
  }

  private onPointerLock(locked: boolean): void {
    if (!locked) {
      if (!this.virtualPlay) this.pause();
    } else if ((this.currentState === 'ready' || this.currentState === 'paused') && !this.contextLost) {
      this.enterPlaying(false);
    } else if (this.currentState !== 'playing') {
      this.pointerLock.release();
    }
  }

  private onAttentionLost(): void {
    if (!this.virtualPlay) this.pause();
  }

  private setState(to: GameStateName): void {
    const from = this.currentState;
    if (from === to) return;
    this.currentState = to;
    document.body.dataset.state = to;
    this.events.emit('state', { from, to });
  }

  /** Covers the page with a message; null removes it. */
  private showMessage(text: string | null): void {
    this.boot.hidden = text === null;
    this.boot.textContent = text ?? '';
  }

  /* ---- Loop ------------------------------------------------------------------------------- */

  private readonly onAnimationFrame = (now: number): void => {
    requestAnimationFrame(this.onAnimationFrame);
    const start = performance.now();
    const { bench } = this;
    const measured = this.lastFrameTime < 0 ? FIXED_STEP : (now - this.lastFrameTime) / 1000;
    this.lastFrameTime = now;
    this.frameTimes.add(Math.min(measured, 1)); // the loop stands still while the tab is hidden
    const average = this.frameTimes.average;
    this.diagnostics.fps = average > 0 ? 1 / average : 0;

    if (bench && !bench.beginFrame(now)) return;
    this.qualityChange.beginFrame(now);
    const dt = this.params.test && !bench ? FIXED_STEP : measured;
    if (this.currentState === 'playing') {
      if (!this.params.test && !bench) this.watchSpeed(measured);
      for (let steps = this.clock.advance(dt); steps > 0; steps--) {
        bench?.beforeStep();
        this.stepOnce();
      }
    } else {
      this.clock.reset();
    }
    this.runFrame(Math.min(dt, 0.1), this.clock.alpha);
    bench?.endFrame(performance.now() - start);
  };

  /** Offers the player lower graphics once when real frames keep coming slowly. */
  private watchSpeed(seconds: number): void {
    const fps = this.slowWatch.add(seconds, this.settings.get().quality);
    if (fps !== null) this.events.emit('performance:slow', { fps });
  }

  /** One fixed simulation step; does nothing unless the game is playing. */
  stepOnce(): void {
    if (this.currentState !== 'playing') return;
    this.systems.fixedUpdate(FIXED_STEP);
    this.input.endTick();
    this.time.tick++;
    this.time.sim = this.time.tick * FIXED_STEP;
  }

  /** Updates and draws one frame. With `waitForGpu` the time includes the drawing itself. */
  runFrame(dt: number, alpha: number, waitForGpu = false): number {
    const start = performance.now();
    this.systems.frameUpdate(dt, alpha);
    this.bench?.beforeDraw();
    this.draw(waitForGpu);
    this.bench?.afterDraw();
    this.time.frame++;
    this.time.visual += dt;
    document.body.dataset.frame = String(this.time.frame);
    const ms = performance.now() - start;
    this.diagnostics.render.frameMs = ms;
    return ms;
  }

  private draw(waitForGpu: boolean): void {
    const { renderer, camera, viewCamera } = this;
    if (!renderer || this.contextLost) return;
    viewCamera.position.copy(camera.position);
    viewCamera.quaternion.copy(camera.quaternion);
    try {
      renderer.info.reset();
      renderer.autoClear = true;
      renderer.render(this.scene, camera);
      // Second pass: keep the picture, forget the depth, so the rifle is always in front.
      renderer.autoClear = false;
      renderer.clearDepth();
      renderer.render(this.viewScene, viewCamera);
      if (waitForGpu) {
        const gl = renderer.getContext();
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
      }
    } catch (error) {
      this.diagnostics.error('drawing failed', error);
    }
    const { render } = this.diagnostics;
    render.calls = renderer.info.render.calls;
    render.triangles = renderer.info.render.triangles;
  }

  /* ---- Window, graphics, settings --------------------------------------------------------- */

  private applySize(): void {
    const { renderer } = this;
    if (!renderer) return;
    const width = Math.max(1, window.innerWidth);
    const height = Math.max(1, window.innerHeight);
    const { devicePixelRatio } = window;
    const pixelRatio = pixelRatioFor({ width, height, devicePixelRatio }, this.settings.profile());
    renderer.setPixelRatio(pixelRatio);
    renderer.setSize(width, height, false); // CSS already stretches the canvas over the window
    for (const camera of [this.camera, this.viewCamera]) {
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    }
    this.diagnostics.render.width = renderer.domElement.width;
    this.diagnostics.render.height = renderer.domElement.height;
    this.events.emit('resize', { width, height, pixelRatio });
  }

  private onSettings(settings: Readonly<Settings>, changed: Partial<Settings>): void {
    if (changed.quality) {
      // Antialiasing is fixed when the WebGL context is created. During the benchmark nobody can act on it.
      const { antialias } = this.settings.profile();
      this.diagnostics.antialiasNeedsReload = this.playerInCharge && antialias !== this.antialiasAtStart;
      this.slowWatch.restart();
      this.applySize();
    }
    this.events.emit('settings', { settings, changed });
  }

  private watchGraphicsContext(): void {
    // three.js has its own listeners for these (registered first) and rebuilds its GPU objects.
    this.canvas.addEventListener('webglcontextlost', () => {
      if (this.currentState === 'error') return;
      this.contextLost = true;
      this.diagnostics.warn('the graphics context was lost');
      this.pause();
      this.showMessage('The graphics were interrupted. Waiting for the browser to bring them back...');
      this.events.emit('graphics:lost', {});
    });
    this.canvas.addEventListener('webglcontextrestored', () => {
      if (!this.contextLost) return;
      this.contextLost = false;
      this.showMessage(this.currentState === 'loading' ? 'Loading the forest...' : null);
      this.events.emit('graphics:restored', {});
    });
  }

  private debugInfo(): ReturnType<DiagnosticsLog['debugInfo']> {
    const { antialiasNeedsReload } = this.diagnostics;
    const info: Record<string, string | number> = {
      quality: this.settings.get().quality,
      antialias: `${this.antialiasAtStart ? 'on' : 'off'}${antialiasNeedsReload ? ' (reload the page to change)' : ''}`,
      'start-up': `${((this.diagnostics.startup['total'] ?? 0) / 1000).toFixed(1)} s`,
    };
    return [{ system: 'shell', info }, ...this.systems.debugInfo()];
  }

  private createContext(
    renderer: WebGLRenderer,
    level: LevelData,
    assets: GameContext['assets'],
  ): GameContext {
    const getState = () => this.currentState;
    return {
      canvas: this.canvas,
      overlay: this.overlay,
      renderer,
      scene: this.scene,
      camera: this.camera,
      viewScene: this.viewScene,
      viewCamera: this.viewCamera,
      level,
      world: createCollisionWorld(level),
      assets,
      events: this.events,
      settings: this.settings,
      input: this.input,
      rng: createRng(this.params.seed),
      time: this.time,
      player: createPlayerState(level.spawn),
      weapon: createWeaponState(DEFAULT_WEAPON_TIMINGS),
      view: { kickPitch: 0, kickYaw: 0, fovScale: 1, sensitivityScale: 1, aim: 0 },
      diagnostics: this.diagnostics,
      testMode: this.params.test,
      get state() {
        return getState();
      },
      requestPlay: () => this.requestPlay(),
      pause: () => this.pause(),
      changeQuality: (quality) => this.changeQuality(quality),
      registerTestExtension: (name, api) => {
        if (this.params.test) this.testExtensions[name] = api;
      },
    };
  }
}

/** Reading `localStorage` itself throws when the browser blocks site data. */
function safeLocalStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}
