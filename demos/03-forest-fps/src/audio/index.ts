/**
 * The sound system. Every sound is synthesized in code with WebAudio; there are no recordings.
 *
 * It only listens: to the event bus, the settings, the game state and the camera. The parts:
 *   mapping.ts   which event makes which sound          sounds/     how each sound is built
 *   engine.ts    audio context, pausing, voice limits   master.ts   echo, compressor, ceiling
 *   ambience.ts  wind, river, birds                     offline.ts  renders for previews and tests
 */
import { Vector3 } from 'three';
import type { GameContext, GameEvents, GameSystem } from '../core/contracts';
import { BirdClock } from './ambience';
import { AudioEngine } from './engine';
import { createSoundHandlers, type Situation, type SoundEventName } from './mapping';
import { renderMeasured } from './offline';
import { createNoiseBank } from './patch';
import type { SoundName, SoundParams } from './sounds';
import { steadyStart } from './space';

/** Seconds between two updates of wind and river. */
const AMBIENCE_INTERVAL = 0.12;

export function createAudioSystem(ctx: GameContext): GameSystem {
  const { camera, events, input, player, settings } = ctx;
  const rng = ctx.rng.fork('audio');
  const handlers = createSoundHandlers();
  const birds = new BirdClock(rng.fork('birds'));
  const chance = rng.fork('chance');
  const forward = new Vector3();
  const up = new Vector3();
  const stopListening: Array<() => void> = [];
  let engine: AudioEngine | null = null;
  let problem: string | null = null;
  let untilAmbience = 0;
  let lastShot: { audio: number; sim: number } | null = null;

  const situation: Situation = {
    get time() {
      return ctx.time.sim;
    },
    get playerSpeed() {
      return player.speed;
    },
    get waterDepth() {
      return player.waterDepth;
    },
    random: () => chance.next(),
  };

  function placeListener(): void {
    forward.set(0, 0, -1).applyQuaternion(camera.quaternion);
    up.set(0, 1, 0).applyQuaternion(camera.quaternion);
    engine?.setListener(camera.position, forward, up);
  }

  function handle<K extends SoundEventName>(name: K, payload: GameEvents[K]): void {
    if (!engine) return;
    // Before the sound: the browser starts sounds only in a context that has been started.
    if (name === 'state') onState(payload as GameEvents['state']);
    const { now } = engine;
    if (now === null) return;
    const requests = handlers[name](payload, situation);
    if (requests.length === 0) return;
    let start = now;
    if (name === 'weapon:shot') {
      start = steadyStart(lastShot, ctx.time.sim, now);
      lastShot = { audio: start, sim: ctx.time.sim };
    }
    if (requests.some(({ at }) => at)) placeListener();
    for (const request of requests) engine.play(request, camera.position, start);
  }

  function onState({ to }: GameEvents['state']): void {
    if (to === 'playing') {
      engine?.resume();
      placeListener();
      lastShot = null;
    } else {
      engine?.pause();
    }
  }

  const unlock = () => engine?.unlock();

  return {
    name: 'audio',

    init() {
      engine = new AudioEngine({
        bank: createNoiseBank(rng.fork('noise')),
        level: ctx.level,
        rng,
        silent: ctx.testMode,
        onError: (error) => {
          problem = error instanceof Error ? error.message : String(error);
          console.warn(`No sound: ${problem}`);
        },
      });
      const applySettings = () => {
        const { volume, muted } = settings.get();
        engine?.setVolume(volume, muted);
      };
      applySettings();
      stopListening.push(settings.subscribe(applySettings));
      for (const name of Object.keys(handlers) as SoundEventName[]) {
        stopListening.push(events.on(name, (payload) => handle(name, payload)));
      }
      window.addEventListener('pointerdown', unlock);
      window.addEventListener('keydown', unlock);

      ctx.registerTestExtension('audio', {
        emit: (name: SoundEventName, payload: never) => events.emit(name, payload),
        stats: () => engine?.stats(),
        peak: () => engine?.peak() ?? 0,
        renderOffline: (name: SoundName, params?: Partial<SoundParams>) => renderMeasured(name, params),
      });
    },

    fixedUpdate() {
      if (input.wasPressed('toggleMute')) settings.set({ muted: !settings.get().muted });
    },

    frameUpdate(dt) {
      if (!engine?.running || ctx.state !== 'playing') return;
      placeListener();
      untilAmbience -= dt;
      if (untilAmbience <= 0) {
        untilAmbience = AMBIENCE_INTERVAL;
        engine.ambience?.update(ctx.time.sim, camera.position);
      }
      const call = birds.advance(dt, camera.position);
      if (call) engine.play({ ...call, intensity: 1, foot: 0, delay: 0 }, camera.position);
    },

    debugInfo() {
      if (problem) return { status: `off (${problem})` };
      const stats = engine?.stats();
      if (!stats) return { status: 'not started' };
      return {
        status: stats.context === 'none' ? 'starts with the game' : stats.context,
        voices: stats.voicesTotal,
        nodes: stats.nodesCreated - stats.nodesEnded,
      };
    },

    dispose() {
      for (const stop of stopListening) stop();
      window.removeEventListener('pointerdown', unlock);
      window.removeEventListener('keydown', unlock);
      engine?.dispose();
      engine = null;
    },
  };
}
