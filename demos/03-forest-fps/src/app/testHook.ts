/**
 * `window.__fps`, present only with `?test=1`: lets a script load, step, draw and inspect the game
 * without waiting for real time. See `TestApi` in the contract.
 */
import type { CameraPose, GameContext, TestApi, TestSnapshot } from '../core/contracts';
import { INPUT_ACTIONS } from '../input';
import { getNamedPoses } from '../level';
import { FIXED_STEP } from './loop';
import { QUALITY_ORDER } from './quality';
import { DEFAULT_SETTINGS } from './settings';
import type { Shell } from './shell';
import { teleportPlayer } from './teleport';

declare global {
  interface Window {
    __fps?: TestApi;
  }
}

/** A misspelt name must not pass silently: the picture would simply show nothing happening. */
function requireKnown(what: string, name: string, known: readonly string[]): void {
  if (!known.includes(name)) throw new Error(`unknown ${what} "${name}"; known: ${known.join(', ')}`);
}

export function installTestHook(shell: Shell): void {
  const context = (): GameContext => {
    if (!shell.ctx) throw new Error('the level has not been loaded; await __fps.whenReady() first');
    return shell.ctx;
  };
  const poses = () => getNamedPoses(context().level);

  function setPose(pose: string | CameraPose): void {
    const ctx = context();
    if (typeof pose !== 'string') return teleportPlayer(ctx, pose);
    const named = poses();
    requireKnown('pose', pose, Object.keys(named));
    teleportPlayer(ctx, named[pose]!);
  }

  function snapshot(): TestSnapshot {
    const { level, player, weapon, camera } = context();
    // A JSON round trip gives a deep copy without live objects.
    return JSON.parse(
      JSON.stringify({
        state: shell.state,
        time: shell.time,
        levelSource: level.source,
        player,
        weapon,
        camera: {
          x: camera.position.x,
          y: camera.position.y,
          z: camera.position.z,
          yaw: camera.rotation.y,
          pitch: camera.rotation.x,
        },
        settings: shell.settings.get(),
        render: shell.diagnostics.render,
        errors: shell.diagnostics.errors,
        warnings: shell.diagnostics.warnings,
      } satisfies TestSnapshot),
    ) as TestSnapshot;
  }

  window.__fps = {
    whenReady: () => shell.finishedLoading,
    play: () => shell.playVirtually(),
    pause: () => shell.pause(),
    step(ticks) {
      shell.playVirtually();
      if (shell.state !== 'playing') throw new Error(`cannot step in state "${shell.state}"`);
      for (let i = 0; i < ticks; i++) shell.stepOnce();
    },
    render: () => shell.runFrame(FIXED_STEP, 0, true),
    setPose,
    poseNames: () => Object.keys(poses()),
    setInput(action, down) {
      requireKnown('action', action, INPUT_ACTIONS);
      shell.input.setVirtual(action, down);
    },
    look: (dx, dy) => shell.input.addVirtualLook(dx, dy),
    setQuality(quality) {
      requireKnown('quality', quality, QUALITY_ORDER);
      shell.settings.set({ quality });
    },
    setSettings(patch) {
      for (const key of Object.keys(patch)) requireKnown('setting', key, Object.keys(DEFAULT_SETTINGS));
      shell.settings.set(patch);
    },
    snapshot,
    problems: () => ({
      errors: [...shell.diagnostics.errors],
      warnings: [...shell.diagnostics.warnings],
    }),
    ext: shell.testExtensions,
  };
}
